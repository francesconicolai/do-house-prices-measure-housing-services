"""Adapter: San Francisco Rent Board Housing Inventory x Assessor secured roll -> common micro records (SPEC s.2, s.9, s.10).

Sources (read only, PDDL; same files and rules as intl/na_area/sf_block_v2.py, the ledger script):
  D:/Housing Data/us_sf_rentboard_inventory/raw/rentboard_housing_inventory_20261113.csv  (561,625 unit-year reports)
  D:/Housing Data/us_ca_sf_assessor_roll/raw/sf_secured_roll_2011..2025.csv            (closed rolls)

record_type micro, object_level 'cell': object_id = assessor block | type. Rents carry the block only (no lot, no unit
address), so no rent links to a parcel; a rent and a sale in the same block are different dwellings. Objects serve area
comparisons (block, neighbourhood) and split halves by unit or parcel (x_half), never same-dwelling pairs (E1).

Rents (side rent): units 'Occupied by non-owner' with a rent band; value = 12 x midpoint of the USD 250 monthly band; open
  top band dropped. One row per tenancy: unique_id is a report id (one per unit-year), so a tenancy is keyed by block,
  block address, year built, bedrooms, bathrooms, floor-area band (labels normalised) and move-in date (x_tenancy_key;
  1.3: building unit count dropped from the key, same key as intl/us_sf/sf_block_scale_v3.py); the latest report of
  the tenancy is used.
  - concept contract_new: some report falls 0-24 months after move-in (agreed move-in rent; Costa-Hawkins vacancy
    decontrol), date = move-in date; the latest such report is used (as the v2 script; the v2 script keeps one row per unit,
    here distinct tenancies of a unit are distinct rows).
  - concept contract_stock: tenancies never reported within 24 months of move-in (sitting tenants), date = report date;
    flag_regulated True in pre-1980 buildings (rent control on increases), separate rows.
  Traits: bedrooms, x_bathrooms, floor area band midpoint (sq ft x 0.092903 -> floor_area_m2), year built, building-size
  band (x_units_band), utilities included (x_util, count of Y). type 'house' if the building has 1 unit, else 'flat'.
Prices (side price, concept assessed): Prop 13 base value reset at a recorded sale. A sale event is a change in
  current_sales_date between rolls a-1 and a; value = land + improvement value in roll a+1, kept if it exceeds the roll a-1
  value by more than 5 percent; rolls a in 2012-2023 except 2017 (stale roll); residential SRES or MRES or condo classes
  (Z, ZBM, CO); property_area > 300 sq ft. date = current_sales_date (recorded sale date), value as of roll a+1 (lien date
  1 January a+1, x_value_roll_year). type: condo classes -> flat; SRES with <= 1 unit -> house; MRES or 2+ units -> other
  (whole multi-unit building sold as one parcel; floor area = building area).
Geography: geo_assessor_block (4-char block code, zfill 4), geo_analysis_neighbourhood (DataSF names), geo_supervisor_district,
  geo_city 'SF'. Bands from std/geo/us_sf_rentboard_units.parquet: B1 neighbourhood, B2 supervisor district, B3 city.

Run from the project root:  py std/adapters/us_sf_rentboard.py
"""
from __future__ import annotations

import json
import re
import sys
import zlib
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'std'))
from common import validate_records, load_config, attach_bands, cpi_deflate, file_sha256, period_from_date, SCHEMA  # noqa: E402

SLUG = 'us_sf_rentboard'
ADAPTER_VERSION = '1.3 (2026-11-15, tenancy key shared with sf_block_scale_v3.py)'
NREP = None
H = Path('D:/Housing Data')
RB_FILE = H / 'us_sf_rentboard_inventory/raw/rentboard_housing_inventory_20261113.csv'
ROLLS = {y: H / f'us_ca_sf_assessor_roll/raw/sf_secured_roll_{y}.csv' for y in range(2011, 2026)}
OUT_DIR = Path('D:/Housing Analysis/STD_20261114/records')
OUT = OUT_DIR / f'{SLUG}.parquet'
META = OUT_DIR / f'{SLUG}_meta.json'
GEO_FIELDS = ['geo_assessor_block', 'geo_analysis_neighbourhood', 'geo_supervisor_district', 'geo_city']
SQFT_M2 = 0.092903
DROPS: dict[str, int] = {}


def drop(reason, n):
    DROPS[reason] = DROPS.get(reason, 0) + int(n)


def band_mid(s):
    n = s.fillna('').str.replace(',', '').str.findall(r'\d+')
    return n.map(lambda v: (float(v[0]) + float(v[1])) / 2 if len(v) >= 2 else np.nan)


def norm_bed(s):
    s = s.fillna('').str.strip().str.lower()
    return pd.Series(np.select([s.str.contains('studio') | (s == '0'), s.str.contains(r'one|^1'), s.str.contains(r'two|^2'),
                                s.str.contains(r'three|^3'), s.str.contains(r'four|^4'), s.str.contains(r'5|five|six|more')],
                               ['0', '1', '2', '3', '4', '5+'], 'na'), index=s.index)


def norm_bath(s):
    s = s.fillna('').str.strip().str.lower()
    return pd.Series(np.select([s.str.contains('shared'), s.str.contains(r'one and a half|^1\.5'), s.str.contains(r'two and a half|^2\.5'),
                                s.str.contains(r'three|four|more|^3|^4'), s.str.contains(r'two|^2'), s.str.contains(r'one|^1'), s.str.match(r'^0')],
                               ['shared', '1.5', '2.5', '3+', '2', '1', '0'], 'na'), index=s.index)


def tenancy_key(R):
    """Tenancy key shared with intl/us_sf/sf_block_scale_v3.py: block | block address | year built | bedrooms |
    bathrooms | floor-area band (normalised labels) | move-in date."""
    sq = R.square_footage.fillna('').str.lower().str.replace(r'\s+', '', regex=True)
    return (R.block_num.fillna('').str.strip() + '|' + R.block_address.fillna('').str.strip().str.upper() + '|' +
            R.year_property_built.fillna('').str.strip() + '|' + norm_bed(R.bedroom_count) + '|' + norm_bath(R.bathroom_count) + '|' +
            sq + '|' + R.movein.dt.strftime('%Y-%m-%d').fillna('na'))


def units_band(n):
    return pd.cut(pd.to_numeric(n, errors='coerce'), [0, 1, 4, 9, 19, 49, 99, 1e6],
                  labels=['1', '2-4', '5-9', '10-19', '20-49', '50-99', '100+']).astype(str).replace('nan', 'na')


def rents() -> pd.DataFrame:
    RB = pd.read_csv(RB_FILE, dtype=str)
    RB.columns = [re.sub(r'\W+', '_', c.strip().lower()) for c in RB.columns]
    n0 = len(RB)
    RB = RB.drop_duplicates()
    drop('rent: exact duplicate reports (SPEC 10.7)', n0 - len(RB))
    m = RB.occupancy_type.fillna('').str.contains('non-owner', case=False)
    drop('rent: not occupied by a non-owner (owner, vacant, other)', (~m).sum()); R = RB[m].copy()
    R['rent_m'] = band_mid(R.monthly_rent)
    top = R.monthly_rent.fillna('').str.contains(r'\+|more|over', case=False)
    R.loc[top, 'rent_m'] = np.nan
    drop('rent: open top rent band', top.sum())
    drop('rent: no rent band reported', (R.rent_m.isna() & ~top).sum())
    R = R[R.rent_m > 0]
    R['movein'] = pd.to_datetime(R.occupancy_or_vacancy_date, format='%Y/%m/%d', errors='coerce')
    R['rep'] = pd.to_datetime(R.signature_date, format='%Y/%m/%d', errors='coerce').fillna(
        pd.to_datetime(R.submission_year + '-03-01', errors='coerce'))
    bad = R.movein.isna() | (R.movein.dt.year < 1950) | (R.movein > R.rep + pd.Timedelta(days=31))
    drop('rent: move-in date missing, before 1950 or after the report', bad.sum()); R = R[~bad].copy()
    R['age_m'] = (R.rep - R.movein).dt.days / 30.4
    # unique_id identifies a report (unit-year), not a unit: 561,625 reports, 561,625 ids. A tenancy is identified by
    # block, block address, building traits, unit traits and the move-in date (collisions of two units with identical
    # traits and move-in day in one building are merged; counted in the meta file).
    # 1.3 (2026-11-15): the key of intl/us_sf/sf_block_scale_v3.py. Building unit count is dropped (the same tenancy is
    # reported with different unit counts in different years, which left about 19,000 cross-year repeats undeduplicated
    # under 1.2) and the 2022 label formats of bedrooms, bathrooms and floor-area band are normalised.
    R['tenancy'] = tenancy_key(R)
    same_sub = R.duplicated(['tenancy', 'submission_year'], keep=False)
    DROPS['rent: info - reports sharing a tenancy key within one submission year (possible distinct units merged)'] = int(same_sub.sum())
    R['new_rep'] = R.age_m.between(0, 24)
    global NREP
    NREP = R.tenancy.value_counts()
    is_new = R.groupby('tenancy').new_rep.transform('any')
    Rn = R[is_new & R.new_rep].sort_values('rep').drop_duplicates('tenancy', keep='last')
    Rs = R[~is_new].sort_values('rep').drop_duplicates('tenancy', keep='last')
    drop('rent: earlier reports of the same tenancy (one row per tenancy key)', len(R) - len(Rn) - len(Rs))
    Rn = Rn.assign(concept='contract_new', date=Rn.movein)
    Rs = Rs.assign(concept='contract_stock', date=Rs.rep)
    R = pd.concat([Rn, Rs], ignore_index=True)
    ybn = pd.to_numeric(R.year_property_built, errors='coerce')
    nunits = pd.to_numeric(R.unit_count, errors='coerce')
    util = (R[[c for c in R.columns if c.startswith('base_rent_includes')]] == 'Y').sum(axis=1)
    bed = R.bedroom_count.fillna('').str.lower()
    bedn = np.select([bed.str.contains('studio'), bed.str.startswith('one'), bed.str.startswith('two'),
                      bed.str.startswith('three'), bed.str.startswith('four'), bed.str.contains('five|six|more')],
                     [0, 1, 2, 3, 4, 5], np.nan)
    bath = R.bathroom_count.fillna('').str.lower()
    bathn = np.select([bath.str.startswith('one'), bath.str.startswith('two'), bath.str.startswith('three'),
                       bath.str.contains('four|more'), bath.str.contains('no ')], [1, 2, 3, 4, 0], np.nan)
    out = pd.DataFrame({
        'obs_id': 'R:' + R.unique_id, 'side': 'rent', 'concept': R.concept, 'date': R.date,
        'value_nominal': 12 * R.rent_m, 'type': np.where(nunits == 1, 'house', 'flat'),
        'floor_area_m2': band_mid(R.square_footage) * SQFT_M2, 'bedrooms': bedn, 'x_bathrooms': bathn,
        'built_year': ybn, 'flag_regulated': (R.concept == 'contract_stock') & (ybn < 1980),
        'x_units_band': units_band(R.unit_count), 'x_util': util.astype(str), 'x_property_class': 'rentboard',
        'block': R.block_num.str.strip().str.zfill(4), 'nbhd': R.analysis_neighborhood,
        'sup': R.supervisor_district, 'x_rent_band': R.monthly_rent, 'x_report_date': R.rep, 'x_movein_date': R.movein,
        'x_rent_control_building': ybn < 1980, 'x_half_key': R.tenancy, 'x_tenancy_key': R.tenancy, 'x_n_reports': R.tenancy.map(NREP), 'x_value_roll_year': np.nan,
        'x_source': 'rentboard'})
    return out, n0


def sales() -> pd.DataFrame:
    cols = ['closed_roll_year', 'parcel_number', 'block', 'use_code', 'property_class_code', 'year_property_built',
            'number_of_bathrooms', 'number_of_bedrooms', 'number_of_units', 'property_area', 'current_sales_date',
            'assessed_improvement_value', 'assessed_land_value', 'analysis_neighborhood', 'supervisor_district']
    A = pd.concat([pd.read_csv(f, usecols=cols, dtype=str) for f in ROLLS.values()])
    n0 = len(A)
    A = A.drop_duplicates()
    drop('price: exact duplicate roll rows (SPEC 10.7)', n0 - len(A))
    A['yr'] = A.closed_roll_year.astype(int)
    A['v'] = pd.to_numeric(A.assessed_land_value, errors='coerce').fillna(0) + pd.to_numeric(A.assessed_improvement_value, errors='coerce').fillna(0)
    A = A.sort_values(['parcel_number', 'yr']).drop_duplicates(['parcel_number', 'yr'], keep='last')
    g = A.groupby('parcel_number')
    A['sd_prev'] = g.current_sales_date.shift(1); A['v_prev'] = g.v.shift(1)
    A['v_next'] = g.v.shift(-1); A['y_next'] = g.yr.shift(-1)
    ev = (A.current_sales_date != A.sd_prev) & A.sd_prev.notna() & A.current_sales_date.notna()
    S = A[ev].copy()
    drop('price: roll rows that are not a sale event (no change in current_sales_date)', len(A) - len(S))
    m = S.yr.between(2012, 2023) & (S.yr != 2017)
    drop('price: sale event outside rolls 2012-2023 or in the stale 2017 roll', (~m).sum()); S = S[m]
    m = (S.y_next == S.yr + 1) & (S.v_next > 1.05 * S.v_prev)
    drop('price: no next roll or value not reset (<= 5 percent above the previous roll)', (~m).sum()); S = S[m]
    m = S.use_code.isin(['SRES', 'MRES']) | S.property_class_code.isin(['Z', 'ZBM', 'CO'])
    drop('price: not residential (SRES, MRES) or condo class', (~m).sum()); S = S[m]
    S['area'] = pd.to_numeric(S.property_area, errors='coerce')
    m = S.area > 300
    drop('price: property area <= 300 sq ft or missing', (~m).sum()); S = S[m].copy()
    S['sdate'] = pd.to_datetime(S.current_sales_date, errors='coerce')
    m = S.sdate.notna() & (S.sdate.dt.year >= 2010)
    drop('price: recorded sale date unparsable or before 2010', (~m).sum()); S = S[m].copy()
    nu = pd.to_numeric(S.number_of_units, errors='coerce').fillna(0)
    condo = S.property_class_code.isin(['Z', 'ZBM', 'CO'])
    typ = np.where(condo, 'flat', np.where(S.use_code.eq('SRES') & (nu <= 1), 'house', 'other'))
    out = pd.DataFrame({
        'obs_id': 'S:' + S.parcel_number + ':' + S.yr.astype(str), 'side': 'price', 'concept': 'assessed',
        'date': S.sdate, 'value_nominal': S.v_next.astype(float), 'type': typ, 'floor_area_m2': S.area * SQFT_M2,
        'bedrooms': pd.to_numeric(S.number_of_bedrooms, errors='coerce').clip(upper=10).round(),
        'x_bathrooms': pd.to_numeric(S.number_of_bathrooms, errors='coerce').clip(upper=10).round(),
        'built_year': pd.to_numeric(S.year_property_built, errors='coerce').where(lambda x: x > 1800),
        'flag_regulated': False, 'x_units_band': units_band(nu.where(nu > 0, 1)), 'x_util': 'na',
        'x_property_class': S.property_class_code.fillna('na'), 'block': S.block.str.strip().str.zfill(4),
        'nbhd': S.analysis_neighborhood, 'sup': S.supervisor_district, 'x_rent_band': None, 'x_report_date': pd.NaT,
        'x_movein_date': pd.NaT, 'x_rent_control_building': pd.NA, 'x_half_key': S.parcel_number,
        'x_value_roll_year': (S.yr + 1).astype(float), 'x_source': 'assessor_roll', 'x_tenancy_key': None,
        'x_n_reports': np.nan})
    out['x_parcel'] = S.parcel_number.values
    out['x_units'] = nu.values
    return out, n0


def build() -> Path:
    R, nr0 = rents()
    S, ns0 = sales()
    D = pd.concat([R, S], ignore_index=True)
    m = D.block.isna() | D.nbhd.isna()
    drop('both sides: no block or neighbourhood', m.sum()); D = D[~m].copy()
    D['date'] = pd.to_datetime(D.date).dt.normalize()
    D['period'] = period_from_date(D.date)
    out = pd.DataFrame({
        'dataset': SLUG, 'obs_id': D.obs_id, 'object_id': D.obs_id, 'object_level': 'cell',
        'side': D.side, 'concept': D.concept, 'date': D.date, 'period': D.period,
        'value_nominal': D.value_nominal.astype(float), 'deposit_nominal': np.nan, 'currency': 'USD', 'type': D.type,
        'floor_area_m2': D.floor_area_m2.astype(float), 'bedrooms': pd.to_numeric(D.bedrooms, errors='coerce').astype(float),
        'rooms': np.nan, 'built_year': pd.to_numeric(D.built_year, errors='coerce').astype(float), 'floor_level': np.nan,
        'new_build': pd.array([pd.NA] * len(D), dtype='boolean'),
        'flag_regulated': D.flag_regulated.astype(bool), 'flag_social': False, 'flag_nonstandard_let': False,
        'flag_renewal': pd.array([pd.NA] * len(D), dtype='boolean'),
        'weight': 1.0, 'wave': pd.Series(pd.NA, index=D.index, dtype='string')})
    out['geo_assessor_block'] = D.block.astype('string')
    out['geo_analysis_neighbourhood'] = D.nbhd.astype('string')
    out['geo_supervisor_district'] = D.sup.astype('string')
    out['geo_city'] = 'SF'
    out['cluster'] = out.geo_analysis_neighbourhood
    for c in ['x_bathrooms', 'x_units_band', 'x_util', 'x_property_class', 'x_rent_band', 'x_report_date', 'x_movein_date',
              'x_rent_control_building', 'x_value_roll_year', 'x_source', 'x_parcel', 'x_units', 'x_tenancy_key', 'x_n_reports']:
        out[c] = D[c].values
    out['x_bathrooms'] = pd.to_numeric(out.x_bathrooms, errors='coerce').astype(float)
    out['x_rent_control_building'] = out.x_rent_control_building.astype('boolean')
    out['x_half'] = np.array([zlib.crc32(str(s).encode()) % 2 for s in D.x_half_key], dtype=np.int8)
    for c in ['x_units_band', 'x_util', 'x_property_class', 'x_rent_band', 'x_source', 'x_parcel', 'x_tenancy_key']:
        out[c] = out[c].astype('string')
    for b in ['band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5']:
        out[b] = pd.Series(pd.NA, index=out.index, dtype='string')
    out, band_info = attach_bands(out, SLUG, GEO_FIELDS)
    out['value_real'], cpi_note = cpi_deflate(out.value_nominal, out.period, 'USA')
    # Fix pass 2026-11-15 (SPEC 11.16): rents carry no lot or unit, so each record is its own object (object_id = obs_id)
    # and never forms a same-object pair; the block x type cell is kept in x_cell_object; halves stay x_half (by tenancy
    # or parcel). SPEC 11.21: Prop 13 values reset at a recorded sale count as transaction class (concept_detail).
    out['x_cell_object'] = (D.block + '|' + D.type).astype('string').values
    out = out[list(SCHEMA) + GEO_FIELDS + [c for c in out.columns if c.startswith('x_')]]
    out['concept_detail'] = np.where(out.side == 'price', 'prop13_sale_reset', None)
    n1 = len(out)
    out = out.drop_duplicates('obs_id')
    drop('duplicate obs_id after construction', n1 - len(out))
    cfg = load_config(SLUG)
    status = validate_records(out, cfg)
    out.to_parquet(OUT, index=False)
    srcs = [RB_FILE] + list(ROLLS.values())
    meta = {
        'slug': SLUG, 'adapter_version': ADAPTER_VERSION, 'built': datetime.now().isoformat(timespec='seconds'),
        'records': str(OUT), 'records_sha256': file_sha256(OUT), 'raw_rent_reports': int(nr0), 'raw_roll_rows': int(ns0),
        'rows': int(len(out)),
        'rows_by_side_concept_type': {f'{a}|{b}|{c}': int(n) for (a, b, c), n in out.groupby(['side', 'concept', 'type']).size().items()},
        'period_range_by_side_concept': {f'{a}|{b}': [g.period.min(), g.period.max()] for (a, b), g in out.groupby(['side', 'concept'])},
        'rows_by_side_year': {f'{a}|{b}': int(n) for (a, b), n in out.groupby([out.side, out.date.dt.year]).size().items()},
        'blocks': int(out.geo_assessor_block.nunique()), 'neighbourhoods': int(out.geo_analysis_neighbourhood.nunique()),
        'dropped': DROPS, 'bands': band_info, 'cpi': cpi_note, 'validation': status,
        'sources': [{'path': str(p), 'bytes': p.stat().st_size, 'sha256': file_sha256(p)} for p in srcs],
    }
    META.write_text(json.dumps(meta, indent=1, default=str), encoding='utf-8')
    print(json.dumps({k: meta[k] for k in ['rows', 'rows_by_side_concept_type', 'period_range_by_side_concept', 'dropped', 'bands']}, indent=1, default=str))
    print(f'wrote {OUT} ({len(out):,} rows)')
    return OUT


def sanity(path: Path = OUT) -> dict:
    """Descriptive split-half block comparison (sanity only, not a result), mirroring the v2 ledger design: main rows
    (contract_new move-ins 2021-2025; assessed sale events), p1/p99 trims of ln value within side x year, block levels per
    half from hedonic regressions (C1: rents bedrooms, bathrooms, floor-area band, building-size band; sales ln area,
    bedrooms, bathrooms, units band, property class), 3+ per side and half, harmonic count weights."""
    import pyfixest as pf
    d = pd.read_parquet(path)
    d = d[(d.concept.isin(['contract_new', 'assessed']))].copy()
    d = d[~((d.side == 'rent') & ~d.date.dt.year.between(2021, 2025))]
    d['y'] = np.log(d.value_nominal); d['yr'] = d.date.dt.year
    g = d.groupby(['side', 'yr']).y
    d = d[d.y.between(g.transform(lambda s: s.quantile(.01)), g.transform(lambda s: s.quantile(.99)))].copy()
    d['la'] = np.log(d.floor_area_m2.fillna(d.groupby('side').floor_area_m2.transform('median')))
    d['bd'] = d.bedrooms.fillna(-1); d['bt'] = d.x_bathrooms.fillna(-1)
    f = {'rent': 'y ~ C(bd) + C(bt) + C(la) + C(x_units_band)', 'price': 'y ~ la + C(bd) + C(bt) + C(x_units_band) + C(x_property_class)'}
    res = {}
    for ctl in ['C0', 'C1']:
        L = {}
        for s in ['rent', 'price']:
            for h in [0, 1]:
                x = d[(d.side == s) & (d.x_half == h)].copy()
                n = x.groupby('geo_assessor_block').size()
                if ctl == 'C0':
                    fe = x.groupby('geo_assessor_block').y.mean()
                else:
                    m = pf.feols(f[s] + ' | geo_assessor_block', data=x, fixef_rm='singleton')
                    fe = pd.Series(m.fixef()['C(geo_assessor_block)']); fe.index = fe.index.astype(str)
                L[f'{s[0]}{h}'] = pd.DataFrame({'l': fe, 'n': n.reindex(fe.index)})
        W = pd.concat(L, axis=1); W.columns = [f'{a}_{b}' for a, b in W.columns]; W = W.dropna()
        W = W[(W[[c for c in W.columns if c.endswith('_n')]] >= 3).all(axis=1)].copy()
        nb = d.drop_duplicates('geo_assessor_block').set_index('geo_assessor_block').geo_analysis_neighbourhood
        W['nb'] = W.index.map(nb)
        W['w'] = 2 / (1 / (W.r0_n + W.r1_n) + 1 / (W.p0_n + W.p1_n))
        out = {}
        for fe, lab in [('nb', 'blocks within neighbourhood'), (None, 'blocks citywide')]:
            def dm(v):
                if fe is None: return v - np.average(v, weights=W.w)
                return v - (v * W.w).groupby(W[fe]).transform('sum') / W.w.groupby(W[fe]).transform('sum')
            ra, pa, rb, pb, w = dm(W.r0_l), dm(W.p0_l), dm(W.r1_l), dm(W.p1_l), W.w
            iv_f = float((w * ra * pb).sum() / (w * pa * pb).sum()); iv_r = float((w * pa * rb).sum() / (w * ra * rb).sum())
            out[lab] = dict(ols_f=round(float((w * ra * pa).sum() / (w * pa * pa).sum()), 3), iv_f=round(iv_f, 3),
                            iv_r=round(iv_r, 3), iv_prod=round(iv_f * iv_r, 3), N=len(W), nbhds=int(W.nb.nunique()))
        res[ctl] = out
    print(json.dumps(res, indent=1))
    return res


if __name__ == '__main__':
    if '--sanity' in sys.argv:
        sanity()
    else:
        build()
        sanity()
