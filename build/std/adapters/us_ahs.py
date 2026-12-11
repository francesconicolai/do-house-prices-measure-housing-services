"""Adapter: American Housing Survey public-use files -> common records (std/SPEC.md s.2, s.9).

Sources (read in memory from the PUF zips, never executed; the same files as intl/us_ahs/01_extract.py and
01b_extract_metro_zones.py):
  D:/Housing Data/us_census_ahs/raw/<year>/AHS <year> National PUF*(Flat) CSV.zip      1985-2013 biennial, 2015-2023
  D:/Housing Data/us_census_ahs/raw/<year>/AHS <year> Metropolitan PUF*Flat CSV.zip    2007, 2009, 2011, 2013

Object: survey dwelling = CONTROL within a sample frame ('N8513' national 1985-2013, 'N1523' national 2015-2023,
'M0713' metropolitan 2007-2013; CONTROL does not link across frames). The same unit is observed rented in some
waves and owner-occupied in others, so rent and price of an object always come from different waves.
  rent  = 12 x monthly contract RENT reported by cash-renting tenants (concept tenant_reported); subsidised,
          public-housing and rent-controlled units are kept and flagged (flag_social = subsidised or public,
          flag_regulated = rent control; the three components are also stored separately).
  price = owner-reported market value (VALUE to 2013, MARKETVAL from 2015; concept self_report).
Geography: identified metro (SMSA to 2013, OMB13CBSA from 2015) else region x metro-status (to 2013) or
division x non-identified code (from 2015), as in intl/us_ahs/ahs_v2_common.py; Census region (4); AHS zone in the
2007-2011 metropolitan files only.
Excluded on purpose: 1973-1983 national and 1974-2004 metropolitan files (values are interval codes, separate
frames not linked to the 1985-2013 panel); 2015-2023 metropolitan files (they repeat national-sample units in
those metros plus an oversample; deduplication across files not attempted).

Run from the project root:  py std/adapters/us_ahs.py
"""
from __future__ import annotations

import glob
import hashlib
import json
import sys
import zipfile
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

SLUG = 'us_ahs'
ADAPTER_VERSION = '1.0.1 (2026-11-14, SPEC 10.10 config)'
ROOT = Path(__file__).resolve().parents[2]
RAW = Path('D:/Housing Data/us_census_ahs/raw')
OUT_DIR = Path('D:/Housing Analysis/STD_20261114/records')
OUT = OUT_DIR / f'{SLUG}.parquet'
META = OUT_DIR / f'{SLUG}_meta.json'
CPI_FILE = Path('D:/Housing Data/us_bls_cpi_20261114/raw/cu.data.0.Current')

NAT_YEARS = list(range(1985, 2014, 2)) + list(range(2015, 2024, 2))
METRO_YEARS = [2007, 2009, 2011, 2013]
OLD = ['CONTROL', 'TENURE', 'RENT', 'VALUE', 'SMSA', 'REGION', 'DIVISION', 'METRO', 'METRO3', 'NUNITS', 'TYPE',
       'ROOMS', 'BEDRMS', 'BATHS', 'HALFB', 'BUILT', 'UNITSF', 'CONDO', 'HHMOVE', 'ISTATUS', 'SAMEHH', 'RCNTRL',
       'SUBRNT', 'PROJ', 'WEIGHT', 'PWT', 'WGT90GEO', 'JVALU', 'JRENT', 'ZONE']
NEW = ['CONTROL', 'TENURE', 'RENT', 'MARKETVAL', 'OMB13CBSA', 'DIVISION', 'UNITSIZE', 'BLD', 'TOTROOMS', 'BEDROOMS',
       'BATHROOMS', 'YRBUILT', 'CONDO', 'HHMOVE', 'INTSTATUS', 'WEIGHT', 'HUDSUB', 'RENTSUB', 'RENTCNTRL',
       'JMARKETVAL', 'JRENT']
DIV2REG = {'1': '1', '2': '1', '3': '2', '4': '2', '5': '3', '6': '3', '7': '3', '8': '4', '9': '4'}
BLDMAP = {'02': '1', '03': '1', '04': '2', '05': '3-4', '06': '5-9', '07': '10-19', '08': '20-49', '09': '50+'}
# CPI-U US city average, all items, annual averages (BLS CUUR0000SA0, period M13). 1997-2025 read from the BLS
# flat file on disk; 1985-1995 are BLS published annual averages (not in that file), entered here.
CPI_PRE1997 = {1985: 107.6, 1987: 113.6, 1989: 124.0, 1991: 136.2, 1993: 144.5, 1995: 152.4}

SPEC_FIELDS = ['dataset', 'obs_id', 'object_id', 'object_level', 'side', 'concept', 'date', 'period',
               'value_nominal', 'deposit_nominal', 'value_real', 'currency', 'type', 'floor_area_m2', 'bedrooms',
               'rooms', 'built_year', 'floor_level', 'new_build', 'flag_regulated', 'flag_social',
               'flag_nonstandard_let', 'flag_renewal']
GEO_FIELDS = ['geo_zone', 'geo_metro', 'geo_division', 'geo_region', 'geo_nation']
BAND_FIELDS = ['band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5']
TAIL_FIELDS = ['cluster', 'weight', 'wave']
EXTRA_FIELDS = ['frame', 'metro_identified', 'units_in_structure', 'condo', 'bathrooms', 'built_code',
                'flag_subsidised', 'flag_public', 'flag_rent_control', 'hh_spell', 'hh_spell_broad', 'move_in_year',
                'survey_year', 'source']
ALL_FIELDS = SPEC_FIELDS + GEO_FIELDS + BAND_FIELDS + TAIL_FIELDS + EXTRA_FIELDS
DROPS: dict[str, int] = {}


def drop(reason, n):
    DROPS[reason] = DROPS.get(reason, 0) + int(n)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def num(s):
    return pd.to_numeric(s, errors='coerce')


def cpi_us() -> dict:
    c = pd.read_csv(CPI_FILE, sep='\t', dtype=str)
    c.columns = [x.strip() for x in c.columns]
    c = c[(c['series_id'].str.strip() == 'CUUR0000SA0') & (c['period'].str.strip() == 'M13')]
    out = {int(y): float(v) for y, v in zip(c['year'], c['value'])}
    out.update(CPI_PRE1997)
    base = out[2020]
    return {y: 100 * v / base for y, v in out.items()}


def find_zip(year, kind):
    zs = sorted(glob.glob(str(RAW / str(year) / f'AHS {year} {kind} PUF*Flat CSV.zip')))
    if not zs:
        zs = sorted(glob.glob(str(RAW / str(year) / f'AHS {year} {kind} PUF*CSV.zip')))
    return Path(zs[0])


def read_puf(year, kind):
    path = find_zip(year, kind)
    z = zipfile.ZipFile(path)
    names = [n for n in z.namelist() if n.lower().endswith('.csv')]
    big = max(names, key=lambda n: z.getinfo(n).file_size)
    want = set(OLD if year < 2015 else NEW)
    with z.open(big) as f:
        d = pd.read_csv(f, usecols=lambda c: c.replace("'", '').replace('"', '') in want, dtype=str, low_memory=False)
    d.columns = [c.replace("'", '').replace('"', '') for c in d.columns]
    for c in d.columns:
        d[c] = d[c].str.replace("'", '', regex=False).str.strip()
    d['YEAR'] = year
    d['KIND'] = kind
    d['FRAME'] = ('M0713' if kind == 'Metropolitan' else ('N8513' if year < 2015 else 'N1523'))
    d['_src'] = f'{path.name}:{big}'
    print(year, kind, d.shape, flush=True)
    return d, path


def recode(df: pd.DataFrame) -> pd.DataFrame:
    for c in set(OLD + NEW):
        if c not in df:
            df[c] = np.nan
    old = (df.YEAR < 2015).values
    d = pd.DataFrame({'CONTROL': df.CONTROL, 'YEAR': df.YEAR, 'FRAME': df.FRAME, 'src': df._src})
    # metropolitan PUFs number CONTROL within SMSA (the same CONTROL recurs across SMSAs), so the metro object id
    # carries the SMSA; national CONTROL is unique within its frame
    d['unit'] = np.where(df.KIND == 'Metropolitan', d.FRAME + ':' + df.SMSA.fillna('') + ':' + d.CONTROL,
                         d.FRAME + ':' + d.CONTROL)
    d['tenure'] = df.TENURE
    d['ist'] = np.where(old, df.ISTATUS, df.INTSTATUS)
    d['occ'] = d.ist == '1'
    d['rent_m'] = num(df.RENT)
    d['value'] = np.where(old, num(df.VALUE), num(df.MARKETVAL))
    smsa = df.SMSA.fillna('')
    generic_old = smsa.isin(['', '9999', '-6', '-9']) | smsa.str.startswith('999')
    reg_old = df.REGION.fillna('')
    geo_old = np.where(generic_old, 'R' + reg_old + '_' + smsa + '_M' + df.METRO3.fillna(df.METRO).fillna(''),
                       'S' + smsa)
    cbsa = df.OMB13CBSA.fillna('')
    generic_new = cbsa.isin(['99998', '99999', ''])
    geo_new = np.where(generic_new, 'D' + df.DIVISION.fillna('') + '_' + cbsa, 'C' + cbsa)
    d['geo_metro'] = np.where(old, geo_old, geo_new)
    d['metro_identified'] = np.where(old, ~generic_old, ~generic_new)
    d['region4'] = np.where(old, reg_old, df.DIVISION.fillna('').map(DIV2REG).fillna(''))
    d['division'] = df.DIVISION.fillna('')
    d['zone'] = np.where(df.ZONE.fillna('').isin(['', '-6', '-9']), '', 'S' + smsa + '_Z' + df.ZONE.fillna(''))
    nun = num(df.NUNITS)
    nun_cat = pd.cut(nun, bins=[0, 1, 2, 4, 9, 19, 49, 1e9],
                     labels=['1', '2', '3-4', '5-9', '10-19', '20-49', '50+']).astype(str)
    d['units_cat'] = np.where(old, nun_cat, df.BLD.map(BLDMAP).fillna('nan'))
    d['ok_type'] = np.where(old, df.TYPE == '01', df.BLD.isin(list(BLDMAP))) & (d.units_cat != 'nan')
    d['rooms'] = np.where(old, num(df.ROOMS), num(df.TOTROOMS))
    d['bedrms'] = np.where(old, num(df.BEDRMS), num(df.BEDROOMS))
    baths_old = num(df.BATHS) + 0.5 * num(df.HALFB).clip(lower=0).fillna(0)
    d['baths'] = np.where(old, baths_old, num(df.BATHROOMS))
    built_raw = df.BUILT.where(pd.Series(old, index=df.index), df.YRBUILT).fillna('')
    d['built_code'] = np.where(df.YEAR <= 1995, 'a', np.where(old, 'b', 'c')) + pd.Series(built_raw).astype(str)
    by = num(built_raw)
    d['built_year'] = np.where((df.YEAR >= 1997) & (by >= 1800) & (by <= df.YEAR), by, np.nan)
    usf = num(df.UNITSF)
    usf = usf.where((usf > 100) & (usf < 9990))
    d['floor_area_m2'] = usf * 0.09290304
    d['condo'] = df.CONDO == '1'
    pub_old, sub_old, rc_old = df.PROJ == '1', df.SUBRNT == '1', df.RCNTRL == '1'
    pub_new = df.HUDSUB == '1'
    sub_new = df.HUDSUB.isin(['2']) | df.RENTSUB.isin(['1', '2', '3', '4', '5', '6', '7'])
    rc_new = df.RENTCNTRL == '1'
    d['flag_public'] = np.where(old, pub_old, pub_new).astype(bool)
    d['flag_subsidised'] = np.where(old, sub_old, sub_new).astype(bool)
    d['flag_rent_control'] = np.where(old, rc_old, rc_new).astype(bool)
    d['rent_alloc'] = df.JRENT.isin(['1', '2'])
    d['val_alloc'] = np.where(old, df.JVALU.isin(['1', '2']), df.JMARKETVAL.isin(['1', '2'])).astype(bool)
    d['samehh'] = df.SAMEHH
    d['hhmove'] = num(df.HHMOVE).where(lambda s: s > 1800)
    d['weight'] = num(df.WEIGHT).fillna(num(df.WGT90GEO)).fillna(num(df.PWT))
    for c in ['rent_m', 'value']:
        mx = d.groupby(['FRAME', 'YEAR'])[c].transform('max')
        d[c + '_top'] = d[c] >= mx * 0.999
    d = d.sort_values(['unit', 'YEAR']).reset_index(drop=True)
    prev = d.groupby('unit').shift(1)
    # explicit-evidence household spells (ahs_v2_common.recode, repair 2026-11-14)
    explicit = (prev.YEAR.isna() | (d.samehh == '2') | (prev.ist == '3')
                | (d.hhmove.notna() & prev.hhmove.notna() & (d.hhmove != prev.hhmove))
                | (d.hhmove.notna() & prev.YEAR.notna() & (d.hhmove > prev.YEAR))
                | ((d.tenure != prev.tenure) & d.tenure.isin(['1', '2']) & prev.tenure.isin(['1', '2'])))
    d['hh_spell'] = d.unit + '#' + explicit.groupby(d.unit).cumsum().astype(str)
    # broad spell rule (02_panel_beta.py 'diffHH'): any gap, non-occupied wave, tenure change or SAMEHH 2/4/5
    broad = (prev.YEAR.isna() | (d.YEAR - prev.YEAR > 2) | (~prev.occ.fillna(False).astype(bool)) | (~d.occ)
             | (d.tenure != prev.tenure) | d.samehh.isin(['2', '4', '5'])
             | (d.hhmove.notna() & prev.hhmove.notna() & (d.hhmove != prev.hhmove)))
    d['hh_spell_broad'] = d.unit + '#' + broad.groupby(d.unit).cumsum().astype(str)
    return d


def build() -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    DROPS.clear()
    frames, paths = [], []
    for y in NAT_YEARS:
        d, p = read_puf(y, 'National')
        frames.append(d); paths.append(p)
    for y in METRO_YEARS:
        d, p = read_puf(y, 'Metropolitan')
        frames.append(d); paths.append(p)
    raw = pd.concat(frames, ignore_index=True)
    n_raw = len(raw)
    d = recode(raw)
    # metropolitan frame: region from the national files' SMSA -> region map
    nat = d[d.FRAME == 'N8513']
    smsa_reg = (nat[nat.metro_identified].groupby('geo_metro').region4.agg(lambda s: s.mode().iat[0]))
    m = d.FRAME == 'M0713'
    d.loc[m, 'region4'] = d.loc[m, 'geo_metro'].map(smsa_reg).fillna('')
    drop('not an occupied interview (vacant, usual residence elsewhere, non-interview)', (~d.occ).sum())
    d = d[d.occ]
    drop('mobile home, boat, RV or other non-house/apartment unit, or units-in-structure missing', (~d.ok_type).sum())
    d = d[d.ok_type]
    is_r = d.tenure == '2'
    is_o = d.tenure == '1'
    drop('tenure not owner or cash renter (occupied without cash rent, or missing)', (~is_r & ~is_o).sum())
    R = d[is_r].copy()
    O = d[is_o].copy()
    for X, v, lo, lab in [(R, 'rent_m', 50, 'rent'), (O, 'value', 5000, 'value')]:
        miss = X[v].isna() | (X[v] <= 0)
        drop(f'{lab}: missing or non-positive', miss.sum())
        X.drop(X.index[miss], inplace=True)
        small = X[v] < lo
        drop(f'{lab}: below {lo} (monthly rent USD 50 / value USD 5,000, as in the V2 build)', small.sum())
        X.drop(X.index[small], inplace=True)
        alloc = X['rent_alloc' if lab == 'rent' else 'val_alloc']
        drop(f'{lab}: allocated (imputed) by Census', alloc.sum())
        X.drop(X.index[alloc], inplace=True)
        top = X[v + '_top']
        drop(f'{lab}: at the year top code (top codes are not values)', top.sum())
        X.drop(X.index[top], inplace=True)
    R['side'] = 'rent'; R['concept'] = 'tenant_reported'; R['value_nominal'] = 12 * R.rent_m
    O['side'] = 'price'; O['concept'] = 'self_report'; O['value_nominal'] = O['value']
    for c in ('flag_public', 'flag_subsidised', 'flag_rent_control'):
        O[c] = False
    df = pd.concat([R, O], ignore_index=True)
    cpi = cpi_us()
    DROPS['(kept, not dropped) survey weight missing or <= 0, set to 1'] = int((~(df.weight.astype(float) > 0)).sum())
    out = pd.DataFrame({
        'dataset': SLUG,
        'obs_id': df.unit + ':' + df.YEAR.astype(str) + ':' + df.side,
        'object_id': df.unit,
        'object_level': 'survey_dwelling',
        'side': df.side, 'concept': df.concept,
        'date': pd.to_datetime(df.YEAR.astype(str) + '-01-01'),
        'period': df.YEAR.astype(str),
        'value_nominal': df.value_nominal.astype(float),
        'deposit_nominal': np.nan,
        'currency': 'USD',
        'type': np.where(df.units_cat == '1', 'house', 'flat'),
        'floor_area_m2': df.floor_area_m2.astype(float),
        'bedrooms': df.bedrms.astype(float), 'rooms': df.rooms.astype(float),
        'built_year': df.built_year.astype(float), 'floor_level': np.nan,
        'flag_regulated': df.flag_rent_control.astype(bool),
        'flag_social': (df.flag_public | df.flag_subsidised).astype(bool),
        'flag_nonstandard_let': False,
        'geo_zone': df.zone.replace('', pd.NA),
        'geo_metro': df.geo_metro, 'geo_division': df.division.replace('', pd.NA),
        'geo_region': ('R' + df.region4).where(df.region4 != '', pd.NA), 'geo_nation': 'US',
        'weight': df.weight.astype(float).where(df.weight.astype(float) > 0, 1.0).fillna(1.0),
        'wave': df.YEAR.astype(str),
        'frame': df.FRAME, 'metro_identified': df.metro_identified.astype(bool),
        'units_in_structure': df.units_cat, 'condo': df.condo.astype(bool), 'bathrooms': df.baths.astype(float),
        'built_code': df.built_code, 'flag_subsidised': df.flag_subsidised.astype(bool),
        'flag_public': df.flag_public.astype(bool), 'flag_rent_control': df.flag_rent_control.astype(bool),
        'hh_spell': df.hh_spell, 'hh_spell_broad': df.hh_spell_broad,
        'move_in_year': df.hhmove.astype(float), 'survey_year': df.YEAR.astype(int), 'source': df.src,
    })
    out['value_real'] = out.value_nominal / out.survey_year.map(cpi) * 100
    out['new_build'] = pd.array([pd.NA] * len(out), dtype='boolean')
    out['flag_renewal'] = pd.array([pd.NA] * len(out), dtype='boolean')
    out['cluster'] = out['geo_metro']
    for c in BAND_FIELDS:
        out[c] = pd.NA
    for c in ['obs_id', 'object_id', 'geo_zone', 'geo_metro', 'geo_division', 'geo_region', 'geo_nation', 'cluster',
              'wave', 'hh_spell', 'hh_spell_broad', 'built_code', 'source'] + BAND_FIELDS:
        out[c] = out[c].astype('string')
    out = out[ALL_FIELDS]
    sys.path.insert(0, str(ROOT / 'std/adapters'))
    from korea_seoul import validate as _v  # shared fallback validator (same SPEC checks)
    config = json.loads((ROOT / 'std/configs' / f'{SLUG}.json').read_text(encoding='utf-8'))
    status = _v(out, config)
    out.to_parquet(OUT, index=False)
    meta = {
        'slug': SLUG, 'adapter_version': ADAPTER_VERSION, 'built': datetime.now().isoformat(timespec='seconds'),
        'records': str(OUT), 'records_sha256': sha256(OUT), 'validation': status, 'raw_household_rows': int(n_raw),
        'rows': int(len(out)), 'rows_by_side': out.side.value_counts().to_dict(),
        'rows_by_frame_side_year': {f'{a}|{b}|{c}': int(n) for (a, b, c), n in
                                    out.groupby(['frame', 'side', 'wave']).size().items()},
        'dropped': DROPS,
        'cpi': {'series': 'CPI-U CUUR0000SA0 annual average rebased 2020=100; 1985-1995 entered from BLS published values',
                'values': {k: round(v, 3) for k, v in sorted(cpi.items()) if k in set(NAT_YEARS)}},
        'sources': [{'path': str(p), 'bytes': p.stat().st_size, 'sha256': sha256(p)} for p in paths]
                   + [{'path': str(CPI_FILE), 'bytes': CPI_FILE.stat().st_size, 'sha256': sha256(CPI_FILE)}],
    }
    META.write_text(json.dumps(meta, indent=1, default=str), encoding='utf-8')
    print(status)
    print(f'wrote {OUT} ({len(out):,} rows)')
    return OUT


def sanity(path: Path = OUT) -> dict:
    """Descriptive same-unit OLS within metro x rent year x value year (sanity only, not a result)."""
    df = pd.read_parquet(path, columns=['object_id', 'side', 'survey_year', 'value_nominal', 'flag_social',
                                        'flag_regulated', 'units_in_structure', 'geo_metro', 'geo_region', 'frame',
                                        'hh_spell', 'type'])
    std = df[~(df.side.eq('rent') & (df.flag_social | df.flag_regulated))].copy()
    std['l'] = np.log(std.value_nominal)
    g = std.groupby(['side', 'survey_year'])['l']
    std = std[(std.l >= g.transform(lambda s: s.quantile(.01))) & (std.l <= g.transform(lambda s: s.quantile(.99)))]
    R = std[std.side.eq('rent')]
    O = std[std.side.eq('price')]
    P = R.merge(O, on='object_id', suffixes=('_r', '_v'))
    P = P[(P.survey_year_r != P.survey_year_v) & (P.units_in_structure_r == P.units_in_structure_v)].copy()
    out = {'pairs': len(P), 'units': P.object_id.nunique(),
           'pairs_by_frame': P.groupby('frame_r').size().to_dict(),
           'pairs_by_type': P.groupby('type_r').size().to_dict()}
    # instruments: another owner wave w (w != r, v) and another renter wave w2 (w2 != r, v)
    ow = O.groupby('object_id').survey_year.apply(set)
    rw = R.groupby('object_id').survey_year.apply(set)
    osp = O.groupby('object_id').apply(lambda s: dict(zip(s.survey_year, s.hh_spell)), include_groups=False)
    rsp = R.groupby('object_id').apply(lambda s: dict(zip(s.survey_year, s.hh_spell)), include_groups=False)
    has_zf = [len(ow[u] - {r, v}) > 0 for u, r, v in zip(P.object_id, P.survey_year_r, P.survey_year_v)]
    has_zr = [len(rw[u] - {r, v}) > 0 for u, r, v in zip(P.object_id, P.survey_year_r, P.survey_year_v)]
    has_zfd = [any(w not in (r, v) and sp != osp[u][v] for w, sp in osp[u].items())
               for u, r, v in zip(P.object_id, P.survey_year_r, P.survey_year_v)]
    has_zrd = [any(w not in (r, v) and sp != rsp[u][r] for w, sp in rsp[u].items())
               for u, r, v in zip(P.object_id, P.survey_year_r, P.survey_year_v)]
    P['zf'], P['zr'], P['zfd'], P['zrd'] = has_zf, has_zr, has_zfd, has_zrd
    out['pairs_with_value_instrument'] = int(P.zf.sum())
    out['pairs_with_rent_instrument'] = int(P.zr.sum())
    out['pairs_with_both'] = int((P.zf & P.zr).sum())
    out['pairs_with_both_diff_household'] = int((P.zfd & P.zrd).sum())

    def within(d, fe):
        d = d[d.groupby(fe)[fe].transform('size') > 1]
        y = d.l_r - d.groupby(fe).l_r.transform('mean')
        x = d.l_v - d.groupby(fe).l_v.transform('mean')
        b = float((x * y).sum() / (x * x).sum())
        u = y - b * x
        gs = (x * u).groupby(d.object_id).sum()
        gm = (x * u).groupby(d.geo_metro_r).sum()
        se_unit = float(np.sqrt((gs ** 2).sum()) / (x * x).sum())
        se_metro = float(np.sqrt((gm ** 2).sum()) / (x * x).sum())
        return {'slope': round(b, 4), 'se_unit': round(se_unit, 4), 'se_metro': round(se_metro, 4), 'N': len(d),
                'n_metro_clusters': int(d.geo_metro_r.nunique())}

    P['fe_metro'] = P.geo_metro_r + '_' + P.survey_year_r.astype(str) + '_' + P.survey_year_v.astype(str)
    P['fe_region'] = P.geo_region_r.fillna('') + '_' + P.survey_year_r.astype(str) + '_' + P.survey_year_v.astype(str)
    out['ols_metro_x_years_all_pairs'] = within(P, 'fe_metro')
    out['ols_region_x_years_all_pairs'] = within(P, 'fe_region')
    ivs = P[P.zfd & P.zrd]
    out['ols_metro_x_years_on_diffHH_instrument_sample'] = within(ivs, 'fe_metro')
    n8513 = P[P.frame_r.eq('N8513')]
    out['ols_metro_x_years_N8513'] = within(n8513, 'fe_metro')
    out['ols_metro_x_years_N1523'] = within(P[P.frame_r.eq('N1523')], 'fe_metro')
    out['ols_metro_x_years_M0713'] = within(P[P.frame_r.eq('M0713')], 'fe_metro') if (P.frame_r == 'M0713').sum() > 30 else None
    for k, v in out.items():
        print(k, v, flush=True)
    return out


if __name__ == '__main__':
    if '--sanity' in sys.argv:
        sanity()
    else:
        build()
