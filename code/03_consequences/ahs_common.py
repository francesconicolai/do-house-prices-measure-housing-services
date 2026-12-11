"""AHS helpers for 03, 04 and 05 of this folder: recoding, observation sets, same-unit pairs and the tax extract.

Copied from intl/us_ahs/ahs_v2_common.py (recode, obs_sets, the value-instrument part of build_pairs) and
intl/us_ahs/16_property_tax.py (tax extract, 2SLS helper). Logic unchanged; unused columns and the rent instruments of
build_pairs are dropped (they were left joins and do not change the rows).

Inputs:
  AHS / 'ahs_long.parquet'    AHS national panel 1985-2013 and 2015-2023, built by 01_build/08_ahs_long.py from the
                              public-use files; it is in output/derived (AHS below);
  AHS_RAW / <year> / *.zip    AHS public-use flat files (RAW/us_census_ahs/raw), read for the tax amounts and county.
"""
import glob
import zipfile

import numpy as np
import pandas as pd
import pyfixest as pf

from config import DERIVED, RAW

AHS = DERIVED
AHS_RAW = RAW / 'us_census_ahs' / 'raw'
CTRL_C2 = 'C(units_cat) + rooms + bedrms + lnsf0 + sf_miss + C(usize_c) + C(baths_c) + C(built_c) + condo'


def num(s):
    return pd.to_numeric(s, errors='coerce')


def recode(df):
    old = (df.FRAME == '1985-2013').values
    d = pd.DataFrame({'CONTROL': df.CONTROL, 'YEAR': df.YEAR, 'FRAME': df.FRAME})
    d['unit'] = d.FRAME.str[:4] + '_' + d.CONTROL
    d['tenure'] = df.TENURE
    d['ist'] = np.where(old, df.ISTATUS, df.INTSTATUS)
    d['occ'] = d.ist == '1'
    d['rent_m'] = num(df.RENT)
    d['value'] = np.where(old, num(df.VALUE), num(df.MARKETVAL))
    smsa = df.SMSA.fillna('')
    generic_old = smsa.isin(['', '9999', '-6', '-9']) | smsa.str.startswith('999')
    geo_old = np.where(generic_old, 'R' + df.REGION.fillna('') + '_' + smsa + '_M' + df.METRO3.fillna(df.METRO).fillna(''),
                       'S' + smsa)
    cbsa = df.OMB13CBSA.fillna('')
    generic_new = cbsa.isin(['99998', '99999', ''])
    geo_new = np.where(generic_new, 'D' + df.DIVISION.fillna('') + '_' + cbsa, 'C' + cbsa)
    d['geo'] = np.where(old, geo_old, geo_new)
    d['metro_id'] = np.where(old, ~generic_old, ~generic_new)
    nun = num(df.NUNITS)
    nun_cat = pd.cut(nun, bins=[0, 1, 2, 4, 9, 19, 49, 1e9], labels=['1', '2', '3-4', '5-9', '10-19', '20-49', '50+']).astype(str)
    bldmap = {'02': '1', '03': '1', '04': '2', '05': '3-4', '06': '5-9', '07': '10-19', '08': '20-49', '09': '50+'}
    d['units_cat'] = np.where(old, nun_cat, df.BLD.map(bldmap).fillna('nan'))
    d['ok_type'] = np.where(old, df.TYPE == '01', df.BLD.isin(list(bldmap))) & (d.units_cat != 'nan')
    d['sf'] = d.units_cat == '1'
    d['rooms'] = np.where(old, num(df.ROOMS), num(df.TOTROOMS))
    d['bedrms'] = np.where(old, num(df.BEDRMS), num(df.BEDROOMS))
    baths_old = num(df.BATHS) + 0.5 * num(df.HALFB).clip(lower=0).fillna(0)
    d['baths_c'] = np.where(old, 'o' + baths_old.clip(upper=4).astype(str), 'n' + df.BATHROOMS.fillna(''))
    regime = np.where(df.YEAR <= 1995, 'a', np.where(old, 'b', 'c'))
    d['built_c'] = pd.Series(regime, index=df.index) + df.BUILT.fillna(df.YRBUILT).fillna('')
    usf = num(df.UNITSF)
    usf = usf.where((usf > 100) & (usf < 9990))
    d['lnsf'] = np.log(usf)
    d['sf_miss'] = d.lnsf.isna().astype(float)
    d['lnsf0'] = d.lnsf.fillna(0)
    d['usize_c'] = np.where(old, 'o', 'n' + df.UNITSIZE.fillna(''))
    d['condo'] = (df.CONDO == '1').astype(float)
    sub_old = (df.SUBRNT == '1') | (df.PROJ == '1') | (df.RCNTRL == '1')
    sub_new = df.HUDSUB.isin(['1', '2']) | df.RENTSUB.isin(['1', '2', '3', '4', '5', '6', '7']) | (df.RENTCNTRL == '1')
    d['regulated'] = np.where(old, sub_old, sub_new).astype(bool)
    d['rent_alloc'] = df.JRENT.isin(['1', '2'])
    d['val_alloc'] = np.where(old, df.JVALU.isin(['1', '2']), df.JMARKETVAL.isin(['1', '2'])).astype(bool)
    d['samehh'] = df.SAMEHH
    d['hhmove'] = num(df.HHMOVE).where(lambda s: s > 1800)
    for c in ['rent_m', 'value']:
        mx = d.groupby('YEAR')[c].transform('max')
        d[c + '_top'] = d[c] >= mx * 0.999
    d = d.sort_values(['unit', 'YEAR']).reset_index(drop=True)
    prev = d.groupby('unit').shift(1)
    newspell = (prev.YEAR.isna() | (d.YEAR - prev.YEAR > 2) | (~prev.occ.fillna(False).astype(bool)) | (~d.occ)
                | (d.tenure != prev.tenure) | d.samehh.isin(['2', '4', '5'])
                | (d.hhmove.notna() & prev.hhmove.notna() & (d.hhmove != prev.hhmove)))
    d['spell'] = newspell.groupby(d.unit).cumsum()
    return d


def obs_sets(d, trim='pct'):
    """Renter and owner observation sets; trim 'pct' (1/99 pct of ln rent and ln value by year) or 'none'."""
    base = d.occ & d.ok_type
    R = d[base & (d.tenure == '2') & (d.rent_m >= 50) & ~d.rent_alloc & ~d.rent_m_top & ~d.regulated].copy()
    O = d[base & (d.tenure == '1') & (d.value >= 5000) & ~d.val_alloc & ~d.value_top].copy()
    R['lnrent'] = np.log(12 * R.rent_m)
    O['lnval'] = np.log(O.value)
    if trim == 'pct':
        for X, v in [(R, 'lnrent'), (O, 'lnval')]:
            lo = X.groupby('YEAR')[v].transform(lambda s: s.quantile(0.01))
            hi = X.groupby('YEAR')[v].transform(lambda s: s.quantile(0.99))
            X.drop(X.index[(X[v] < lo) | (X[v] > hi)], inplace=True)
    return R, O


def build_pairs(R, O):
    """Rent wave x owner wave of the same unit (same structure size), with the nearest other owner wave (YEAR_wn) and
    the nearest other owner wave of a different household spell (YEAR_wd) as value-instrument years."""
    keepR = ['unit', 'YEAR', 'geo', 'metro_id', 'lnrent', 'units_cat', 'sf', 'spell']
    P = R[keepR].merge(O[['unit', 'YEAR', 'geo', 'lnval', 'units_cat', 'spell']], on='unit', suffixes=('_r', '_v'))
    P = P[(P.YEAR_r != P.YEAR_v) & (P.units_cat_r == P.units_cat_v)].copy()
    P['gap'] = (P.YEAR_r - P.YEAR_v).abs()
    k = ['unit', 'YEAR_r', 'YEAR_v']
    W = O[['unit', 'YEAR', 'spell']].rename(columns={'YEAR': 'YEAR_w', 'spell': 'spell_w'})
    PW = P[k + ['spell_v']].merge(W, on='unit')
    PW = PW[(PW.YEAR_w != PW.YEAR_v) & (PW.YEAR_w != PW.YEAR_r)]
    PW['dist'] = (PW.YEAR_w - PW.YEAR_v).abs() + 0.1 * (PW.YEAR_w < PW.YEAR_v)
    PW = PW.sort_values('dist')
    a = PW.drop_duplicates(k)[k + ['YEAR_w']].rename(columns={'YEAR_w': 'YEAR_wn'})
    b = PW[PW.spell_w != PW.spell_v].drop_duplicates(k)[k + ['YEAR_w']].rename(columns={'YEAR_w': 'YEAR_wd'})
    P = P.merge(a, on=k, how='left').merge(b, on=k, how='left')
    P['fe_metro'] = P.geo_r + '_' + P.YEAR_r.astype(str) + '_' + P.YEAR_v.astype(str)
    return P.reset_index(drop=True)


# ---------------- property tax (from 16_property_tax.py) ----------------
TAX_YEARS = list(range(1997, 2014, 2)) + list(range(2015, 2024, 2))


def read_flat(year, pattern, want):
    paths = [p for p in glob.glob(str(AHS_RAW / str(year) / '*.zip')) if all(s in p for s in pattern)]
    if not paths:
        raise FileNotFoundError(f'No {pattern} flat file for {year}')
    z = zipfile.ZipFile(paths[0])
    name = max((n for n in z.namelist() if n.lower().endswith('.csv')), key=lambda n: z.getinfo(n).file_size)
    d = pd.read_csv(z.open(name), usecols=lambda c: c.strip("'\"") in want, dtype=str, low_memory=False)
    d.columns = [c.strip("'\"") for c in d.columns]
    for c in d.columns:
        d[c] = d[c].str.strip("' ")
    d['YEAR'] = year
    return d


def extract_tax():
    """Owner-reported annual real estate tax: AMTX bin midpoints 1997-2013 (open top bin dropped);
    12 x PROTAXAMT 2015-2023 (allocated amounts dropped)."""
    rows = []
    for year in TAX_YEARS:
        d = read_flat(year, ('National', 'Flat'), {'CONTROL', 'TENURE', 'AMTX', 'PROTAXAMT', 'JPROTAXAMT'})
        if year <= 2013:
            tax = num(d.get('AMTX'))
            tax = tax.where(tax < tax.max())
            frame = '1985-2013'
        else:
            tax = 12 * num(d.get('PROTAXAMT'))
            tax = tax.where(~d.get('JPROTAXAMT', pd.Series('0', index=d.index)).isin(['1', '2']))
            frame = '2015-2023'
        rows.append(pd.DataFrame({'unit': frame[:4] + '_' + d.CONTROL, 'YEAR': year, 'tax': tax.where(tax >= 0)}))
    return pd.concat(rows, ignore_index=True)


def iv(dep, fe, data):
    """2SLS of dep on x instrumented by z, weights w, clustered by unit; OLS alongside; first-stage F."""
    kw = dict(weights='w', vcov={'CRV1': 'unit'})
    first = pf.feols(f'x ~ z + 1 | {fe}', data, **kw)
    model = pf.feols(f'{dep} ~ 1 | {fe} | x ~ z', data, **kw)
    ols = pf.feols(f'{dep} ~ x + 1 | {fe}', data, **kw)
    return dict(coef=float(model.coef()['x']), se=float(model.se()['x']), ols=float(ols.coef()['x']),
                ols_se=float(ols.se()['x']), N=int(model._N), units=int(data.unit.nunique()),
                first_stage_F=float((first.coef()['z'] / first.se()['z']) ** 2))


def keep_identified(d, fe_cols):
    """Drop singleton cells of every fixed effect, repeatedly."""
    while True:
        keep = np.ones(len(d), bool)
        for col in fe_cols:
            keep &= d.groupby(col)[col].transform('size').to_numpy() > 1
        if keep.all():
            return d
        d = d[keep].copy()
