"""Adapter: US ACS PUMS 2020-2024 5-year housing records -> common micro records (std/SPEC.md s.2, s.9, s.10).

Source (read only; built by intl/us_acs/acs_puma_scale.py from the Census public-use csv_hus files, public domain):
  D:/Housing Analysis/HOUSING_YIELDS_20261104/data/acs_pums_2020_24_rent_value_extract.parquet  (6,191,151 housing records)

Design (brief of 2026-11-14): record_type micro, object_level 'cell'. ACS asks renters their rent and owners their value,
so no dwelling has both. The object is a matched cell PUMA x dwelling type x rooms (object_id = state+PUMA|type|rooms),
used only for area comparisons and split halves by household (x_half = crc32(SERIALNO) % 2), never as a same-dwelling pair.
  rent  = 12 x monthly contract rent RNTP of renter households paying cash rent (TEN 3), in survey-year dollars
          (concept tenant_reported for households that moved in within 23 months, MV 1-2 = main;
           contract_stock for longer-tenure renters, a separate row).
  price = owner-reported value VALP (TEN 1-2), concept self_report; x_recent_mover marks owners who moved in within 23
          months (recent buyers = main price sample, as in intl/na_area/acs_puma_v2.py).
Exclusions: group quarters (TYPEHUGQ != 1), mobile homes (BLD 01) and boats/RVs (BLD 10); values at the state top code
  (VALP equal to the state maximum, as in the v2 ledger script); rents at the state top code (RNTP equal to the state
  maximum within survey year) are kept and marked x_topcoded (the v2 script kept them).
Survey year = first four characters of SERIALNO (2020-2024); period 'YYYY'; date = 1 January of the survey year.
value_real = value_nominal deflated by std/cpi/USA.csv (2020 = 100). ADJHSG (adjustment to 2024 dollars) kept as x_adjhsg.

Run from the project root:  py std/adapters/us_acs_puma.py      (py std/adapters/us_acs_puma.py --sanity for the slope only)
"""
from __future__ import annotations

import json
import sys
import zlib
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'std'))
from common import (validate_records, load_config, attach_bands, cpi_deflate, file_sha256, SCHEMA)  # noqa: E402

SLUG = 'us_acs_puma'
ADAPTER_VERSION = '1.1 (2026-11-15, object_id per record, SPEC 11.16)'
SRC = Path('D:/Housing Analysis/HOUSING_YIELDS_20261104/data/acs_pums_2020_24_rent_value_extract.parquet')
OUT_DIR = Path('D:/Housing Analysis/STD_20261114/records')
OUT = OUT_DIR / f'{SLUG}.parquet'
META = OUT_DIR / f'{SLUG}_meta.json'
GEO_FIELDS = ['geo_puma', 'geo_state', 'geo_division', 'geo_census_region', 'geo_national']
DROPS: dict[str, int] = {}


def drop(reason, n):
    DROPS[reason] = DROPS.get(reason, 0) + int(n)


def load() -> pd.DataFrame:
    X = pd.read_parquet(SRC)
    n0 = len(X)
    X = X.drop_duplicates()
    drop('exact duplicate records (SPEC 10.7)', n0 - len(X))
    for c in ['ADJHSG', 'WGTP', 'TYPEHUGQ', 'BDSP', 'RMSP', 'RNTP', 'TEN', 'VALP', 'MV']:
        X[c] = pd.to_numeric(X[c], errors='coerce')
    m = X.TYPEHUGQ != 1
    drop('group quarters (TYPEHUGQ != 1)', m.sum()); X = X[~m]
    m = X.BLD.isin(['01', '10'])
    drop('mobile home or boat/RV (BLD 01, 10)', m.sum()); X = X[~m]
    return X, n0


def build() -> Path:
    X, n0 = load()
    X['yr'] = X.SERIALNO.str[:4]
    R = X[(X.TEN == 3) & (X.RNTP > 0)].copy(); R['side'] = 'rent'
    V = X[X.TEN.isin([1, 2]) & (X.VALP > 0)].copy(); V['side'] = 'price'
    drop('not a cash renter or owner with a value (vacant records, TEN 4 no cash rent, missing values)', len(X) - len(R) - len(V))
    top = V.VALP >= V.groupby('STATE').VALP.transform('max')
    drop('owner value at the state top code (as in acs_puma_v2.py)', top.sum()); V = V[~top]
    R['x_topcoded'] = R.RNTP >= R.groupby(['STATE', 'yr']).RNTP.transform('max')
    V['x_topcoded'] = False
    R['value_nominal'] = 12 * R.RNTP
    V['value_nominal'] = V.VALP
    R['concept'] = np.where(R.MV.isin([1, 2]), 'tenant_reported', 'contract_stock')
    V['concept'] = 'self_report'
    D = pd.concat([R, V], ignore_index=True)
    del R, V, X
    D['type'] = np.where(D.BLD.isin(['02', '03']), 'house', np.where(D.BLD.isin(['04', '05', '06', '07', '08', '09']), 'flat', 'other'))
    D['rooms'] = D.RMSP.clip(upper=9)
    D['geo_puma'] = D.STATE + D.PUMA
    U = pd.read_parquet(ROOT / 'std/geo/us_acs_puma_units.parquet')
    st = U[U.level == 'state'].set_index('unit_code')
    D['geo_state'] = D.STATE
    D['geo_division'] = D.DIVISION.astype(str)
    D['geo_census_region'] = D.STATE.map(st.parent_census_region).astype('string')
    D['geo_national'] = 'US'
    yb = pd.to_numeric(D.YRBLT, errors='coerce')
    out = pd.DataFrame({
        'dataset': SLUG,
        'obs_id': D.SERIALNO + ':' + D.side,
        'object_id': D.SERIALNO + ':' + D.side,   # fix pass 2026-11-15, SPEC 11.16: each record is its own object (no pairs)
        'object_level': 'cell',
        'side': D.side, 'concept': D.concept,
        'date': pd.to_datetime(D.yr + '-01-01'),
        'period': D.yr,
        'value_nominal': D.value_nominal.astype(float),
        'deposit_nominal': np.nan,
        'currency': 'USD',
        'type': D.type,
        'floor_area_m2': np.nan,
        'bedrooms': D.BDSP.clip(upper=5).astype(float),
        'rooms': D.rooms.astype(float),
        'built_year': yb.astype(float),
        'floor_level': np.nan,
        'new_build': pd.array([pd.NA] * len(D), dtype='boolean'),
        'flag_regulated': pd.array([pd.NA] * len(D), dtype='boolean'),
        'flag_social': pd.array([pd.NA] * len(D), dtype='boolean'),
        'flag_nonstandard_let': False,
        'flag_renewal': pd.array([pd.NA] * len(D), dtype='boolean'),
        'cluster': D.geo_puma,
        'weight': D.WGTP.where(D.WGTP > 0, 1.0).fillna(1.0).astype(float),
        'wave': D.yr,
    })
    for g in GEO_FIELDS:
        out[g] = D[g].astype('string')
    out['x_bld'] = D.BLD.fillna('na').astype('string')
    out['x_yrblt'] = D.YRBLT.fillna('na').astype('string')
    out['x_acr'] = D.ACR.fillna('na').astype('string')
    out['x_survey_year'] = D.yr.astype('string')
    out['x_recent_mover'] = D.MV.isin([1, 2]).values
    out['x_mv'] = D.MV.astype(float)
    out['x_topcoded'] = D.x_topcoded.astype(bool)
    out['x_adjhsg'] = (D.ADJHSG / 1e6).astype(float)
    out['x_cell_object'] = (D.geo_puma + '|' + D.type + '|' + D.rooms.astype('Int64').astype(str)).astype('string').values
    out['x_half'] = np.array([zlib.crc32(s.encode()) % 2 for s in D.SERIALNO], dtype=np.int8)
    for b in ['band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5']:
        out[b] = pd.Series(pd.NA, index=out.index, dtype='string')
    out, band_info = attach_bands(out, SLUG, GEO_FIELDS)
    out['value_real'], cpi_note = cpi_deflate(out.value_nominal, out.period, 'USA')
    cols = list(SCHEMA) + GEO_FIELDS + [c for c in out.columns if c.startswith('x_')]
    out = out[cols]
    cfg = load_config(SLUG)
    status = validate_records(out, cfg)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out.to_parquet(OUT, index=False)
    meta = {
        'slug': SLUG, 'adapter_version': ADAPTER_VERSION, 'built': datetime.now().isoformat(timespec='seconds'),
        'records': str(OUT), 'records_sha256': file_sha256(OUT), 'raw_rows': int(n0), 'rows': int(len(out)),
        'rows_by_side_concept': {f'{a}|{b}': int(n) for (a, b), n in out.groupby(['side', 'concept']).size().items()},
        'rows_by_side_recent_mover': {f'{a}|{b}': int(n) for (a, b), n in out.groupby(['side', 'x_recent_mover']).size().items()},
        'rows_by_side_type': {f'{a}|{b}': int(n) for (a, b), n in out.groupby(['side', 'type']).size().items()},
        'rows_by_side_period': {f'{a}|{b}': int(n) for (a, b), n in out.groupby(['side', 'period']).size().items()},
        'rent_topcoded_kept': int(out.x_topcoded.sum()),
        'objects': int(out.object_id.nunique()), 'pumas': int(out.geo_puma.nunique()),
        'dropped': DROPS, 'bands': band_info, 'cpi': cpi_note, 'validation': status,
        'sources': [{'path': str(SRC), 'bytes': SRC.stat().st_size, 'sha256': file_sha256(SRC)}],
    }
    META.write_text(json.dumps(meta, indent=1, default=str), encoding='utf-8')
    print(json.dumps({k: meta[k] for k in ['rows', 'rows_by_side_concept', 'dropped', 'bands']}, indent=1, default=str))
    print(f'wrote {OUT} ({len(out):,} rows)')
    return OUT


def sanity(path: Path = OUT) -> dict:
    """Descriptive split-half PUMA comparison (sanity only, not a result): main samples (recent-mover renters, recent-buyer
    owners), p1/p99 trims of ln value within side x survey year, PUMA levels per household half (C0 means and C1 hedonic
    levels with bedrooms, rooms and units-in-structure dummies), harmonic count weights, 20+ per side and half."""
    import pyfixest as pf
    d = pd.read_parquet(path, columns=['side', 'concept', 'period', 'value_nominal', 'geo_puma', 'geo_state', 'bedrooms',
                                       'rooms', 'x_bld', 'x_recent_mover', 'x_half'])
    d = d[d.x_recent_mover & d.concept.isin(['tenant_reported', 'self_report'])].copy()
    d['y'] = np.log(d.value_nominal)
    g = d.groupby(['side', 'period']).y
    d = d[d.y.between(g.transform(lambda s: s.quantile(.01)), g.transform(lambda s: s.quantile(.99)))]
    res = {}
    for ctl in ['C0', 'C1']:
        L = {}
        for s in ['rent', 'price']:
            for h in [0, 1]:
                x = d[(d.side == s) & (d.x_half == h)].copy()
                n = x.groupby('geo_puma').size()
                if ctl == 'C0':
                    fe = x.groupby('geo_puma').y.mean()
                else:
                    m = pf.feols('y ~ C(bedrooms) + C(rooms) + C(x_bld) | geo_puma', data=x, fixef_rm='singleton')
                    fe = pd.Series(m.fixef()['C(geo_puma)']); fe.index = fe.index.astype(str)
                L[(s, h)] = pd.DataFrame({'l': fe, 'n': n.reindex(fe.index)})
        W = pd.concat({f'{s[0]}{h}': L[(s, h)] for s, h in L}, axis=1)
        W.columns = [f'{a}_{b}' for a, b in W.columns]
        W = W.dropna()
        W = W[(W[[c for c in W.columns if c.endswith('_n')]] >= 20).all(axis=1)].copy()
        W['state'] = W.index.str[:2]
        W['w'] = 2 / (1 / (W.r0_n + W.r1_n) + 1 / (W.p0_n + W.p1_n))

        def dm(v, fe):
            return v - (v * W.w).groupby(W[fe]).transform('sum') / W.w.groupby(W[fe]).transform('sum') if fe else v - np.average(v, weights=W.w)
        out = {}
        for fe, lab in [('state', 'PUMAs within state'), (None, 'PUMAs national')]:
            ra, pa, rb, pb = dm(W.r0_l, fe), dm(W.p0_l, fe), dm(W.r1_l, fe), dm(W.p1_l, fe)
            w = W.w
            ols_f = float((w * ra * pa).sum() / (w * pa * pa).sum())
            ols_r = float((w * ra * pa).sum() / (w * ra * ra).sum())
            iv_f = float((w * ra * pb).sum() / (w * pa * pb).sum())
            iv_r = float((w * pa * rb).sum() / (w * ra * rb).sum())
            out[lab] = dict(ols_f=round(ols_f, 3), ols_r=round(ols_r, 3), iv_f=round(iv_f, 3), iv_r=round(iv_r, 3),
                            iv_prod=round(iv_f * iv_r, 3), N=len(W), states=int(W.state.nunique()))
        res[ctl] = out
    print(json.dumps(res, indent=1))
    return res


if __name__ == '__main__':
    if '--sanity' in sys.argv:
        sanity()
    else:
        build()
        sanity()
