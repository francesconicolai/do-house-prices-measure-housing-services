# Adapter sg_hdb (std/SPEC.md sections 2 and 9): HDB resale transactions 1990-2026 and HDB renting-out approvals
# 2021-2026 (data.gov.sg, Singapore Open Data Licence v1.0). Same block x flat type (no unit identifier on the rent side).
# Writes D:/Housing Analysis/STD_20261114/records/sg_hdb.parquet, sg_hdb_meta.json and std/adapters/sg_hdb_REPORT.md.
#
# Definitions (from the registry and intl/asia_mena_area/sg_hdb_ladder_v2.py, read, not imported):
# - Object = block x flat type (object_level 'block'): town + block number + street name + flat type. Rented and sold
#   flats are different flats of the same type in the same block. geo_block = 'block street' (the std/geo unit code),
#   geo_region = URA region name, both as in std/geo/sg_hdb_units.parquet.
# - Label harmonisation so resale and rent files match: flat type '3-ROOM' (rent) -> '3 ROOM' (resale), 'MULTI
#   GENERATION' -> 'MULTI-GENERATION'; town 'CENTRAL' (rent) -> 'CENTRAL AREA' (resale); block and street upper-cased
#   and stripped.
# - Price records: every resale (resale_price > 0, floor area > 0), nominal SGD, month (first day). Date basis: approval
#   month to 2012-02, registration month from 2012-03 (trait_date_basis).
# - Rent records: every approval, monthly_rent x 12, approval month (first day). Whole-flat lettings, owner-declared,
#   new and renewed tenancies not distinguished -> concept contract_mixed.
# - Traits: resale side floor area, storey band midpoint (floor_level), lease commencement year (built_year), remaining
#   lease, flat model; block attributes (max floor, year completed, dwelling units) from hdb_property_information.csv
#   on both sides. Rooms from flat type (1-5; executive and multi-generation null, flat type kept as trait_flat_type).
# Run from the project root: py std/adapters/sg_hdb.py
from __future__ import annotations
import json, sys, time
from pathlib import Path
import numpy as np
import pandas as pd

H = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(H / 'std'))
from common import (validate_records, load_config, file_sha256, cpi_deflate, attach_bands, RECORDS_DIR, SCHEMA,  # noqa: E402
                    fwl_residuals, ols_slope, control_matrix, drop_singletons)

ADAPTER_VERSION = '1.0 (2026-11-14)'
SLUG = 'sg_hdb'
RAW = 'D:/Housing Data/sg_hdb/raw/'
NEW = 'D:/Housing Data/sg_hdb_20261114/raw/'
RESALE = [RAW + 'hdb_resale_1990_1999.csv', RAW + 'hdb_resale_2000_2012feb.csv', RAW + 'hdb_resale_2012mar_2014.csv',
          RAW + 'hdb_resale_2015_2016.csv', NEW + 'hdb_resale_2017_onwards.csv']
RENT = NEW + 'hdb_renting_out_2021_onwards.csv'
PROPINFO = RAW + 'hdb_property_information.csv'
REGION = {'BISHAN': 'Central', 'BUKIT MERAH': 'Central', 'BUKIT TIMAH': 'Central', 'CENTRAL AREA': 'Central', 'GEYLANG': 'Central',
          'KALLANG/WHAMPOA': 'Central', 'MARINE PARADE': 'Central', 'QUEENSTOWN': 'Central', 'TOA PAYOH': 'Central',
          'BEDOK': 'East', 'PASIR RIS': 'East', 'TAMPINES': 'East', 'SEMBAWANG': 'North', 'WOODLANDS': 'North', 'YISHUN': 'North',
          'LIM CHU KANG': 'North', 'ANG MO KIO': 'North-East', 'HOUGANG': 'North-East', 'PUNGGOL': 'North-East', 'SENGKANG': 'North-East', 'SERANGOON': 'North-East',
          'BUKIT BATOK': 'West', 'BUKIT PANJANG': 'West', 'CHOA CHU KANG': 'West', 'CLEMENTI': 'West', 'JURONG EAST': 'West',
          'JURONG WEST': 'West', 'TENGAH': 'West'}
ROOMS = {'1 ROOM': 1, '2 ROOM': 2, '3 ROOM': 3, '4 ROOM': 4, '5 ROOM': 5}
GEO = ['geo_block', 'geo_street', 'geo_town', 'geo_region', 'geo_national']
T0 = time.time()


def log(*a):
    print(f'[{time.time() - T0:6.0f}s]', *a, flush=True)


def flat_type(s):
    s = s.astype(str).str.upper().str.strip().str.replace('-', ' ', regex=False)
    return s.replace({'MULTI GENERATION': 'MULTI-GENERATION'})


def town(s):
    return s.astype(str).str.upper().str.strip().replace({'CENTRAL': 'CENTRAL AREA'})


def build() -> Path:
    cfg = load_config(SLUG)
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    out = RECORDS_DIR / f'{SLUG}.parquet'
    drops = {}
    parts = []
    for f in RESALE:
        x = pd.read_csv(f, dtype=str)
        x['file'] = Path(f).stem
        x['row'] = np.arange(len(x))
        parts.append(x)
    S = pd.concat(parts, ignore_index=True)
    n_resale = len(S)
    S['flat_type'] = flat_type(S.flat_type)
    S['town'] = town(S.town)
    S['price'] = pd.to_numeric(S.resale_price, errors='coerce')
    S['sqm'] = pd.to_numeric(S.floor_area_sqm, errors='coerce')
    S['date'] = pd.to_datetime(S.month + '-01', errors='coerce')
    n = len(S)
    S = S[(S.price > 0) & (S.sqm > 0) & S.date.notna()].copy()
    drops['price: resale price or floor area missing or non-positive, or month unparsed'] = n - len(S)
    S['lease0'] = pd.to_numeric(S.lease_commence_date, errors='coerce')
    sr = S.storey_range.str.upper().str.split(' TO ', expand=True)
    S['st_lo'] = pd.to_numeric(sr[0], errors='coerce')
    S['st_hi'] = pd.to_numeric(sr[1], errors='coerce')
    S['storey'] = (S.st_lo + S.st_hi) / 2
    S['rem_lease'] = 99 - (S.date.dt.year + (S.date.dt.month - 1) / 12 - S.lease0)
    R = pd.read_csv(RENT, dtype=str)
    n_rent = len(R)
    R['row'] = np.arange(len(R))
    R['flat_type'] = flat_type(R.flat_type)
    R['town'] = town(R.town)
    R['rent'] = pd.to_numeric(R.monthly_rent, errors='coerce')
    R['date'] = pd.to_datetime(R.rent_approval_date + '-01', errors='coerce')
    n = len(R)
    R = R[(R.rent > 0) & R.date.notna()].copy()
    drops['rent: monthly rent missing or non-positive, or month unparsed'] = n - len(R)
    for X in (S, R):
        X['block'] = X.block.astype(str).str.upper().str.strip()
        X['street'] = X.street_name.astype(str).str.upper().str.strip()
        X['blk'] = X.block + ' ' + X.street          # std/geo/sg_hdb_units.parquet block code
        X['obj'] = X.town + '|' + X.block + '|' + X.street + '|' + X.flat_type
    # block attributes (current snapshot)
    pi = pd.read_csv(PROPINFO, dtype=str)
    pi['k'] = pi.blk_no.str.upper().str.strip() + '|' + pi.street.str.upper().str.strip()
    pi = pi.drop_duplicates('k').set_index('k')
    bk = {'trait_block_max_floor': 'max_floor_lvl', 'trait_block_year_completed': 'year_completed',
          'trait_block_dwelling_units': 'total_dwelling_units'}
    for X in (S, R):
        k = X.block + '|' + X.street
        for t, c in bk.items():
            X[t] = pd.to_numeric(k.map(pi[c]), errors='coerce')
    lab = dict(rent_flat_types=sorted(R.flat_type.unique()), resale_flat_types=sorted(S.flat_type.unique()),
               towns_rent_only=sorted(set(R.town) - set(S.town)), towns_resale_only=sorted(set(S.town) - set(R.town)),
               rent_blocks=int(R.blk.nunique()), rent_blocks_with_a_resale=int(R.blk[R.blk.isin(set(S.blk))].nunique()),
               rent_objects=int(R.obj.nunique()), rent_objects_with_a_resale=int(R.obj[R.obj.isin(set(S.obj))].nunique()),
               propinfo_match_resale=float(S.trait_block_max_floor.notna().mean()),
               propinfo_match_rent=float(R.trait_block_max_floor.notna().mean()))
    log('labels', lab)
    P = pd.DataFrame({'obs_id': 'S|' + S.file + '|' + S.row.astype(str), 'object_id': S.obj, 'side': 'price',
                      'concept': 'transaction', 'date': S.date, 'value_nominal': S.price.astype(float),
                      'floor_area_m2': S.sqm, 'rooms': S.flat_type.map(ROOMS), 'built_year': S.lease0,
                      'floor_level': S.storey, 'trait_flat_type': S.flat_type,
                      'trait_flat_model': S.flat_model.astype(str).str.upper().str.strip(),
                      'trait_storey_band': S.storey_range, 'trait_storey_band_width': S.st_hi - S.st_lo + 1,
                      'trait_remaining_lease': S.rem_lease,
                      'trait_date_basis': np.where(S.date < '2012-03-01', 'approval month', 'registration month'),
                      'trait_source_file': S.file, 'geo_block': S.blk, 'geo_street': S.street, 'geo_town': S.town,
                      **{t: S[t] for t in bk}})
    Rr = pd.DataFrame({'obs_id': 'R|' + R.row.astype(str), 'object_id': R.obj, 'side': 'rent', 'concept': 'contract_mixed',
                       'date': R.date, 'value_nominal': (12 * R.rent).astype(float), 'rooms': R.flat_type.map(ROOMS),
                       'trait_flat_type': R.flat_type, 'trait_date_basis': 'approval month',
                       'trait_source_file': Path(RENT).stem, 'geo_block': R.blk, 'geo_street': R.street,
                       'geo_town': R.town, **{t: R[t] for t in bk}})
    df = pd.concat([Rr, P], ignore_index=True)
    df['geo_region'] = df.geo_town.map(REGION)
    df['geo_national'] = 'SG'
    df['dataset'] = SLUG
    df['object_level'] = 'block'
    df['type'] = 'flat'
    df['currency'] = 'SGD'
    df['weight'] = 1.0
    for f in SCHEMA:
        if f not in df.columns:
            df[f] = None
    df['period'] = df.date.dt.year.astype(str) + 'Q' + df.date.dt.quarter.astype(str)
    df['value_real'], cpi_note = cpi_deflate(df.value_nominal, df.date.dt.year, 'SGP')
    df['flag_regulated'] = False   # rent levels not regulated (HDB eligibility and quota rules apply to all)
    df['flag_social'] = False      # public housing sold on 99-year leases; resale and letting are market transactions
    df['flag_nonstandard_let'] = False
    df['flag_renewal'] = None      # approvals mix new and renewed tenancies; not observed
    df['new_build'] = None
    for f in ['new_build', 'flag_regulated', 'flag_social', 'flag_nonstandard_let', 'flag_renewal']:
        df[f] = df[f].astype('boolean')
    for f in ['floor_area_m2', 'bedrooms', 'rooms', 'built_year', 'floor_level', 'deposit_nominal', 'value_real']:
        df[f] = pd.to_numeric(df[f], errors='coerce').astype(float)
    for f in ['wave', 'band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5']:
        df[f] = df[f].astype(object).where(df[f].notna(), None)
    df, band_info = attach_bands(df, SLUG, cfg['admin_levels'])
    df['cluster'] = df[cfg['cluster']]
    vr = validate_records(df, cfg)
    log('validate', vr['warnings'])
    df = df[list(SCHEMA) + GEO + sorted(c for c in df.columns if c.startswith('trait_'))]
    df.to_parquet(out, index=False)
    meta = dict(slug=SLUG, adapter_version=ADAPTER_VERSION, built=time.strftime('%Y-%m-%d %H:%M'),
                source_files=[{'path': f, 'sha256': file_sha256(f)} for f in RESALE + [RENT, PROPINFO]],
                rows=int(len(df)), rows_by_side={k: int(v) for k, v in df.side.value_counts().items()},
                rows_read=dict(resale=n_resale, rent=n_rent), dropped=drops, labels=lab, cpi=cpi_note, bands=band_info,
                validation=vr)
    (RECORDS_DIR / f'{SLUG}_meta.json').write_text(json.dumps(meta, indent=1, default=str), encoding='utf-8')
    log('wrote', out, len(df))
    return out


def within_ols(d, cell, ctrl=None):
    d = d.dropna(subset=[cell, 'lr', 'lp']).copy()
    gi = pd.factorize(d[cell])[0]
    d = d[drop_singletons(gi)]
    gi, u = pd.factorize(d[cell])
    C = control_matrix(d, ctrl) if ctrl else np.zeros((len(d), 0))
    r = fwl_residuals({'y': d.lr.values, 'x': d.lp.values}, C, gi, len(u))
    return ols_slope(r['y'], r['x']), len(d), len(u)


def report(path=None):
    path = path or RECORDS_DIR / f'{SLUG}.parquet'
    df = pd.read_parquet(path)
    meta = json.loads((RECORDS_DIR / f'{SLUG}_meta.json').read_text(encoding='utf-8'))
    L = []
    A = L.append
    A(f'# Adapter report: {SLUG}\n')
    A(f'Adapter version {ADAPTER_VERSION}; built {meta["built"]}. Script `std/adapters/{SLUG}.py`. Records '
      f'`{path.as_posix()}` ({len(df):,} rows) and `{SLUG}_meta.json`.\n')
    A('## Sources and hashes\n')
    for f in meta['source_files']:
        A(f'- `{f["path"]}` sha256 `{f["sha256"]}`')
    A('\nThe October copies of hdb_resale_2017_onwards.csv and hdb_renting_out_2021_onwards.csv in D:/Housing Data/sg_hdb/raw '
      'are superseded by the 2026-11-14 refresh and not read.\n')
    A('## Label harmonisation\n')
    lab = meta['labels']
    A(f'- Flat types after recoding: rent {lab["rent_flat_types"]}; resale {lab["resale_flat_types"]} '
      "(rent '3-ROOM' -> '3 ROOM'; resale 'MULTI GENERATION' -> 'MULTI-GENERATION').")
    A(f"- Towns: rent 'CENTRAL' -> 'CENTRAL AREA'. Towns only in rents after recoding: {lab['towns_rent_only']}; only in "
      f"resales: {lab['towns_resale_only']} (Tengah is new, with no resale yet; Lim Chu Kang only in 1990s resales).")
    A(f'- Rent blocks {lab["rent_blocks"]:,}, of which {lab["rent_blocks_with_a_resale"]:,} have a resale; rent objects '
      f'(block x flat type) {lab["rent_objects"]:,}, of which {lab["rent_objects_with_a_resale"]:,} have a resale of the same type. '
      'Unmatched rent blocks are mostly new blocks still inside the minimum occupation period.')
    A(f'- Block attributes (hdb_property_information.csv) found for {lab["propinfo_match_resale"]:.1%} of resales and '
      f'{lab["propinfo_match_rent"]:.1%} of rents.\n')
    A('## Rows\n')
    A('| side | concept | rows | objects | first | last |\n|---|---|---:|---:|---|---|')
    for (s, c), g in df.groupby(['side', 'concept']):
        A(f'| {s} | {c} | {len(g):,} | {g.object_id.nunique():,} | {g.date.min():%Y-%m} | {g.date.max():%Y-%m} |')
    A('\nRows by flat type:\n')
    A('| flat type | price | rent |\n|---|---:|---:|')
    for t, r in df.groupby(['trait_flat_type', 'side']).size().unstack(1).fillna(0).astype(int).iterrows():
        A(f'| {t} | {r.get("price", 0):,} | {r.get("rent", 0):,} |')
    yr = df.assign(y=df.date.dt.year).groupby(['side', 'y']).size().unstack(0).fillna(0).astype(int)
    A('\nRows by year:\n')
    A('| year | price | rent |\n|---|---:|---:|')
    for y, r in yr.iterrows():
        A(f'| {y} | {r.get("price", 0):,} | {r.get("rent", 0):,} |')
    A('\n## Dropped rows by reason\n')
    for k, v in meta['dropped'].items():
        A(f'- {k}: {v:,}')
    A(f'\nRows read: {meta["rows_read"]}.\n')
    A('## Geography and bands\n')
    for g in GEO:
        A(f'- `{g}`: {df[g].notna().mean():.1%} filled, {df[g].nunique():,} units')
    A(f'\nBands: {meta["bands"]}. value_real: {meta["cpi"]}.\n')
    # pairs within 365 days on the object (block x flat type)
    r = df[df.side == 'rent'][['obs_id', 'object_id', 'date', 'value_nominal', 'geo_block', 'geo_street', 'geo_town',
                               'period', 'trait_flat_type']]
    p = df[(df.side == 'price') & (df.date >= '2019-01-01')][['obs_id', 'object_id', 'date', 'value_nominal', 'floor_area_m2',
                                                              'trait_remaining_lease', 'floor_level']]
    m = r.merge(p, on='object_id', suffixes=('_r', '_p'))
    m['agap'] = (m.date_p - m.date_r).dt.days.abs()
    m = m[m.agap <= 365].sort_values(['obs_id_r', 'agap', 'date_p']).drop_duplicates('obs_id_r')
    pp = df[df.side == 'price'][['obs_id', 'object_id', 'date']]
    z = m[['obs_id_r', 'obs_id_p', 'object_id', 'date_r', 'date_p']].merge(pp, on='object_id')
    z = z[(z.obs_id != z.obs_id_p) & ((z.date - z.date_p).dt.days.abs() > 365) & ((z.date - z.date_r).dt.days.abs() > 365)]
    rr = df[df.side == 'rent'][['obs_id', 'object_id', 'date']]
    r2 = m[['obs_id_r', 'object_id', 'date_r']].merge(rr, on='object_id')
    r2 = r2[(r2.obs_id != r2.obs_id_r) & ((r2.date - r2.date_r).dt.days.abs() >= 180)]
    hz = m.obs_id_r.isin(z.obs_id_r)
    hr = m.obs_id_r.isin(r2.obs_id_r)
    A('## Same-object pairs and instruments (counted here; the engine forms its own)\n')
    A(f'- Rent records with a resale of the same block x flat type within 365 days: {len(m):,} records, '
      f'{m.object_id.nunique():,} objects, {m.geo_block.nunique():,} blocks. Each record can pair with several resales; '
      'counts use the nearest one.')
    A(f'- With a price instrument (another resale of the object > 365 days from both pair dates): {int(hz.sum()):,}; '
      f'with a rent instrument (another approval of the object >= 180 days from the pair approval): {int(hr.sum()):,}; '
      f'both: {int((hz & hr).sum()):,}.')
    A('- Instruments here are other flats of the same type in the same block (no unit identifier), not the same flat. '
      'Split halves of records within block x flat type x period are also possible (instruments.split_half).\n')
    m['lr'] = np.log(m.value_nominal_r)
    m['lp'] = np.log(m.value_nominal_p)
    m['tfq'] = m.geo_town + '|' + m.trait_flat_type + '|' + m.period
    m['sq'] = m.geo_street + '|' + m.period
    m['lsqm'] = np.log(m.floor_area_m2)
    m['rl2'] = m.trait_remaining_lease ** 2
    A('## Descriptive OLS slope within cells (sanity check, not a result)\n')
    A('ln annual rent on ln nominal resale price of the nearest same-block same-type resale within 365 days, record level, '
      'no trims, no instrument. Controls come from the resale record.\n')
    A('| cell | controls | slope | N | cells |\n|---|---|---:|---:|---:|')
    sl = {}
    for cell, lab_, ctrls in [('sq', 'street x quarter', [('C0', None), ('C1', ['trait_flat_type', 'lsqm'])]),
                              ('tfq', 'town x flat type x quarter', [('C0', None), ('C1', ['lsqm']),
                                                                    ('C2', ['lsqm', 'trait_remaining_lease', 'rl2', 'floor_level'])])]:
        for cn, ctrl in ctrls:
            b, n, g = within_ols(m, cell, ctrl)
            sl[(cell, cn)] = round(b, 3)
            A(f'| {lab_} | {cn} | {b:.3f} | {n:,} | {g:,} |')
    A('\n## Comparison with the ledger and expected differences\n')
    A('- Ledger (results/ledger/sg_hdb.csv, intl/asia_mena_area/sg_hdb_ladder_v2.py): blocks within town x flat type x '
      'year, C2, split-half IV both ways 0.392 / 1.026 / product 0.403 (N 22,941 block x type x year cells); OLS on the same '
      'cells and other-wave rows 0.38-0.39. Wiki ([[Beta_Other_Countries]]): 0.41-0.43 at N 50,331 (older build, '
      'intl/singapore/01_block_beta.py).')
    A('- Expected differences: the ledger averages records into block x flat type x year cells and instruments with split '
      'halves; the sanity slope above uses record-level pairs (rent record with its nearest resale), so measurement error '
      'in a single resale price attenuates it more. The ledger used resales 2015-2026 and rents to 2026-09; the records '
      'carry resales from 1990 and rents to 2026-10 (resales to 2026-11).')
    A('\n## Decisions for the user\n')
    A('1. Object: block x flat type (the registry link) rather than block alone, so the engine never pairs a 3-room rent '
      'with a 5-room sale. geo_block carries the block for block-level cells.')
    A('2. Cluster: geo_town (SPEC: finest admin level at or above B1; std/geo gives no B1 level for Singapore, streets '
      'and blocks have no population). That gives 27 clusters; the ledger clustered by block. E1 "within B1 x period" '
      'is undefined here; street x period is the finest cell (config cell_levels).')
    A('3. Pair multiplicity: each block x type has many rents and resales per year; the engine needs a rule (nearest sale '
      'per rent record, or cell means) because pairs are not one-to-one.')
    A('4. Concept contract_mixed: approvals mix new and renewed tenancies (flag_renewal null). flag_social is False '
      '(HDB resale and letting are market transactions in a regulated public segment).')
    A('5. value_real is null until std/cpi/SGP.csv exists (SingStat CPI all items, quarterly from 1961, is on disk at '
      'D:/Housing Data/sg_hdb/raw/singstat_cpi/sg_cpi_quarterly_allitems.csv).')
    (H / 'std' / 'adapters' / f'{SLUG}_REPORT.md').write_text('\n'.join(L) + '\n', encoding='utf-8')
    log('report written; sanity', sl, 'pairs', len(m))


if __name__ == '__main__':
    build()
    report()
