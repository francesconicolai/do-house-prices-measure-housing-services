"""Adapter: Canada, StatCan Quarterly Rent Statistics (46-10-0092-01) x CREA MLS HPI benchmark prices -> area records
(std/SPEC.md s.2 area-aggregate record, s.9; batch area-record convention of 14 November 2026).

Sources (read with pandas only; the CREA workbook is read in memory from the zip):
  D:/Housing Data/worldwide_rent_price_20261113/raw/RP055/46100092-eng.zip    StatCan, Open Licence
  D:/Housing Data/worldwide_rent_price_20261113/raw/RP055/MLS_HPI_Oct_2026.zip  CREA MLS HPI, sheet per board/province
  D:/Housing Data/worldwide_rent_price_20261113/raw/RP055/CREA_TERMS.txt        CREA terms (consent before publication)

Rent rows: CMA x rental unit type x quarter (REF_DATE YYYY-MM is the quarter's first month), annualised CAD (x12).
  'Average asking rent' -> concept asking (main); 'Average paid rent' -> concept contract_stock (sitting tenants; separate
  rows, never pooled with asking). Statistic log_of_published_mean (average of listings or tenant records; n not published).
  'All census metropolitan areas' is kept at geo_national with segment suffix (it is the all-CMA aggregate, not Canada).
Price rows: CREA MLS HPI benchmark price (hedonic price of a fixed typical home), not seasonally adjusted, monthly sheet,
  quarterly means of three months; segments composite, single_family, one_storey, two_storey, townhouse, apartment.
  Boards are mapped to CMAs by the hand dictionary of intl/na_area/canada_cma_v2.py (Abbotsford-Mission -> FRASER_VALLEY
  flagged approximate); province sheets go to geo_province, AGGREGATE to geo_national. Other boards and regional sheets
  are not stored (counted in meta). Concept transaction, quality_adjustment hedonic.
Geography codes as std/geo/_scripts/geo_ca_cma_statcan_crea.py: CMA = DGUID (Ottawa-Gatineau parts separately),
  province = 2-digit code, national 'CA'.
CREA: prior written consent is required before publishing any chart or result based on HPI data, with attribution to CREA.

Run from the project root:  py std/adapters/ca_cma_statcan_crea.py
"""
from __future__ import annotations
import io, json, sys, zipfile
from datetime import datetime
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'std'))
from common import validate_records, load_config, attach_bands, file_sha256  # noqa: E402

SLUG = 'ca_cma_statcan_crea'
ADAPTER_VERSION = '1.1 (2026-11-14, AREA_FORMAT and SPEC 11)'
RP = Path('D:/Housing Data/worldwide_rent_price_20261113/raw/RP055')
OUT_DIR = Path('D:/Housing Analysis/STD_20261114/records')
OUT, META = OUT_DIR / f'{SLUG}.parquet', OUT_DIR / f'{SLUG}_meta.json'
UNITTYPE = {'House - 2 bedrooms': ('house', 'house_2br'), 'House - 3 or more bedrooms': ('house', 'house_3plusbr'),
            'Apartment - No bedroom': ('flat', 'apt_0br'), 'Apartment - 1 bedroom': ('flat', 'apt_1br'),
            'Apartment - 2 bedrooms': ('flat', 'apt_2br'), 'Apartment - 3 or more bedrooms': ('flat', 'apt_3plusbr'),
            'Room': ('other', 'room')}
ESTIM = {'Average asking rent': 'asking', 'Average paid rent': 'contract_stock'}
# CMA name (as cleaned below) -> CREA board sheet; from intl/na_area/canada_cma_v2.py
BOARD = {'Victoria': 'VICTORIA', 'Vancouver': 'GREATER_VANCOUVER', 'Abbotsford - Mission': 'FRASER_VALLEY',
         'Chilliwack': 'CHILLIWACK_AND_DISTRICT', 'Calgary': 'CALGARY', 'Edmonton': 'EDMONTON', 'Regina': 'REGINA',
         'Saskatoon': 'SASKATOON', 'Winnipeg': 'WINNIPEG', 'Barrie': 'BARRIE_AND_DISTRICT',
         'Belleville - Quinte West': 'QUINTE_AND_DISTRICT', 'Brantford': 'BRANTFORD_REGION', 'Greater Sudbury': 'SUDBURY',
         'Guelph': 'GUELPH_AND_DISTRICT', 'Hamilton': 'HAMILTON_BURLINGTON', 'Kingston': 'KINGSTON_AND_AREA',
         'Kitchener - Cambridge - Waterloo': 'KITCHENER_WATERLOO', 'London': 'LONDON_ST_THOMAS',
         'Ottawa - Gatineau (Ontario part)': 'OTTAWA', 'Peterborough': 'PETERBOROUGH_AND_KAWARTHAS',
         'St. Catharines - Niagara': 'NIAGARA_REGION', 'Toronto': 'GREATER_TORONTO', 'Windsor': 'WINDSOR_ESSEX',
         'Fredericton': 'FREDERICTON', 'Moncton': 'GREATER_MONCTON', 'Saint John': 'SAINT_JOHN_NB',
         'Halifax': 'HALIFAX_DARTMOUTH', 'Montreal': 'MONTREAL_CMA', 'Quebec': 'QUEBEC_CMA', "St. John's": 'ST_JOHNS_NL'}
APPROX = {'FRASER_VALLEY': 'Fraser Valley board covers more than the Abbotsford-Mission CMA (approximate match)'}
PROVSHEET = {'NEWFOUNDLAND_AND_LABRADOR': '10', 'PRINCE_EDWARD_ISLAND': '11', 'NOVA_SCOTIA': '12', 'NEW_BRUNSWICK': '13',
             'QUEBEC': '24', 'ONTARIO': '35', 'SASKATCHEWAN': '47', 'ALBERTA': '48', 'BRITISH_COLUMBIA': '59'}
PSEG = {'Composite': (None, 'composite'), 'Single_Family': ('house', 'single_family'), 'One_Storey': ('house', 'one_storey'),
        'Two_Storey': ('house', 'two_storey'), 'Townhouse': ('house', 'townhouse'), 'Apartment': ('flat', 'apartment')}
DROPS: dict[str, int] = {}


def drop(r, n):
    if n: DROPS[r] = DROPS.get(r, 0) + int(n)


def clean_name(g):
    n = g.split(',')[0].strip().replace('\x96', '-').replace('\u2013', '-')
    import unicodedata
    n = unicodedata.normalize('NFKD', n)
    return ''.join(ch for ch in n if ord(ch) < 128)


def rents():
    d = pd.read_csv(zipfile.ZipFile(RP / '46100092-eng.zip').open('46100092.csv'), encoding='utf-8-sig', dtype=str)
    d.columns = [c.replace('\ufeff', '').replace('\xef\xbb\xbf', '').strip('"') for c in d.columns]
    n0 = len(d); d = d.drop_duplicates(); drop('exact duplicate rows (StatCan)', n0 - len(d))
    d['v'] = pd.to_numeric(d.VALUE, errors='coerce')
    drop('StatCan cells with missing or suppressed value', d.v.isna().sum()); d = d[d.v > 0].copy()
    y = d.REF_DATE.str[:4].astype(int); qn = (d.REF_DATE.str[5:7].astype(int) - 1) // 3 + 1
    d['period'] = y.astype(str) + 'Q' + qn.astype(str)
    d['date'] = pd.to_datetime(y.astype(str) + '-' + ((qn - 1) * 3 + 1).astype(str) + '-01')
    d['type'] = d['Rental unit type'].map(lambda s: UNITTYPE[s][0]); d['seg'] = d['Rental unit type'].map(lambda s: UNITTYPE[s][1])
    d['concept'] = d.Estimates.map(ESTIM)
    allc = d.DGUID.isna()
    d['geo_cma'] = d.DGUID.where(~allc); d['code'] = d.DGUID.fillna('CA_allCMA')
    d['seg'] = np.where(allc, d.seg + '_allCMA', d.seg)
    d['name'] = d.GEO.map(clean_name)
    d['x_board'] = d.name.map(BOARD)
    return pd.DataFrame({'side': 'rent', 'concept': d.concept, 'segment': d.seg, 'type': d.type, 'period': d.period,
                         'date': d.date, 'level': d.v * 12, 'statistic': 'log_of_published_mean', 'quality_adjustment': 'mix',
                         'geo_cma': d.geo_cma, 'code': d.code, 'x_name': d.name, 'x_board': d.x_board,
                         'x_vector': d.VECTOR, 'x_source': 'StatCan 46-10-0092-01', 'x_status': d.STATUS})


def prices(cma_of_board):
    z = zipfile.ZipFile(RP / 'MLS_HPI_Oct_2026.zip')
    X = pd.ExcelFile(io.BytesIO(z.read('Not Seasonally Adjusted (M).xlsx')))
    out = []
    for sh in X.sheet_names:
        if sh in cma_of_board: lvl, code = 'cma', cma_of_board[sh]
        elif sh in PROVSHEET: lvl, code = 'province', PROVSHEET[sh]
        elif sh == 'AGGREGATE': lvl, code = 'national', 'CA'
        else:
            drop(f'CREA sheets not mapped to a CMA, province or national ({sh})', 1); continue
        s = X.parse(sh)
        s['Date'] = pd.to_datetime(s.Date); s['period'] = s.Date.dt.year.astype(str) + 'Q' + s.Date.dt.quarter.astype(str)
        for k, (typ, seg) in PSEG.items():
            c = f'{k}_Benchmark'
            if c not in s: continue
            v = pd.to_numeric(s[c], errors='coerce')
            g = pd.DataFrame({'period': s.period, 'v': v}).dropna()
            g = g[g.v > 0].groupby('period').v.agg(['mean', 'size']).reset_index()
            drop('CREA quarters with fewer than 3 monthly values', (g['size'] < 3).sum()); g = g[g['size'] == 3]
            out.append(pd.DataFrame({'period': g.period, 'level': g['mean'], 'segment': seg, 'type': typ, 'lvl': lvl,
                                     'code': code, 'x_board': sh}))
    P = pd.concat(out, ignore_index=True)
    P['date'] = pd.to_datetime(P.period.str[:4] + '-' + ((P.period.str[-1].astype(int) - 1) * 3 + 1).astype(str) + '-01')
    P['side'] = 'price'; P['concept'] = 'transaction'; P['statistic'] = 'log_of_published_level'; P['quality_adjustment'] = 'hedonic'
    P['geo_cma'] = np.where(P.lvl == 'cma', P.code, None); P['geo_province_direct'] = np.where(P.lvl == 'province', P.code, None)
    P['x_source'] = 'CREA MLS HPI benchmark price, NSA monthly, quarterly mean'
    return P


AREA_COLS = ['dataset', 'obs_id', 'object_id', 'object_level', 'area_level', 'side', 'concept', 'concept_detail', 'source',
             'segment', 'type', 'period', 'period_kind', 'date', 'statistic', 'unit_of_measure', 'value_nominal', 'value_log',
             'value_log_mean', 'value_log_median', 'value_real', 'currency', 'n_underlying', 'n_kind', 'quality_adjustment',
             'half_A', 'half_B', 'half_method', 'half_n_A', 'half_n_B', 'se_log']
TAIL_COLS = ['band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5', 'cluster', 'weight', 'flag_regulated', 'flag_social',
             'flag_benefit_selected', 'flag_rent_cap', 'wave']
GEO_COLS = ['geo_cma', 'geo_province', 'geo_national']
S11_COLS = ['x_main', 'x_row_role', 'period_block', 'flag_mixed_segment', 'x_pair_segment', 'flag_exclude_summary',
            'tlag_A', 'tlag_B', 'tlag_method', 'tlag_n_A', 'tlag_n_B', 'x_lag_quarters']
# rent unit type -> (segment, price segment it pairs with, mixed pair?)  SPEC 11.4 / 11.6
RSEG = {'house_2br': ('house_r2', 'house', False), 'house_3plusbr': ('house_r3p', 'house', False),
        'apt_0br': ('flat_r0', 'flat', False), 'apt_1br': ('flat_r1', 'flat', False), 'apt_2br': ('flat_r2', 'flat', False),
        'apt_3plusbr': ('flat_r3p', 'flat', False), 'room': ('room', 'all', True)}
PSEG2 = {'single_family': 'house', 'apartment': 'flat', 'composite': 'all', 'one_storey': 'house_1storey',
         'two_storey': 'house_2storey', 'townhouse': 'townhouse'}
CAP_PROV = {'35', '59', '24', '46', '11', '12'}  # ON, BC, QC, MB, PE, NS: rent-increase guidelines for sitting tenants


def build():
    R = rents()
    U = pd.read_parquet(ROOT / 'std/geo/ca_cma_statcan_crea_units.parquet')
    prov_of_cma = U[U.level == 'cma'].set_index('unit_code').parent_province
    cma_of_board = R.dropna(subset=['x_board', 'geo_cma']).drop_duplicates('x_board').set_index('x_board').geo_cma.to_dict()
    P = prices(cma_of_board)
    base = R.segment.str.replace('_allCMA', '', regex=False)
    R['x_unit_type'] = base
    R['x_match_segment'] = base.map(lambda s: RSEG[s][1]); R['x_mixed_pair'] = base.map(lambda s: RSEG[s][2])
    R['segment'] = base.map(lambda s: RSEG[s][0])
    R['area_level'] = np.where(R.geo_cma.notna(), 'cma', 'national')
    R['source'] = np.where(R.concept == 'asking', 'statcan_46100092_asking', 'statcan_46100092_paid')
    R['n_kind'] = np.where(R.concept == 'asking', 'listings', 'leases_in_force')
    R['statistic'] = 'mean'; R['quality_adjustment'] = 'none'
    R['concept_detail'] = np.where(R.concept == 'asking', 'average asking rent of listings, ', 'average paid rent of sitting tenants, ') + \
        R.x_unit_type + np.where(R.code == 'CA_allCMA', '; all-CMA aggregate (not a national total)', '')
    P['x_unit_type'] = P.segment; P['x_match_segment'] = P.segment.map(PSEG2); P['x_mixed_pair'] = False
    P['segment'] = P.segment.map(PSEG2)
    P['area_level'] = P.lvl; P['source'] = 'crea_mls_hpi'; P['n_kind'] = 'sales'; P['statistic'] = 'hedonic_index'
    P['concept_detail'] = 'CREA MLS HPI benchmark price (hedonic, typical home of fixed attributes), NSA, quarterly mean of 3 months; board ' + P.x_board
    D = pd.concat([R, P], ignore_index=True)
    D['geo_province'] = D.geo_cma.map(prov_of_cma)
    if 'geo_province_direct' in D: D['geo_province'] = D.geo_province.fillna(D.geo_province_direct)
    D['geo_national'] = 'CA'
    lvl = D.level.astype(float)
    df = pd.DataFrame({
        'dataset': SLUG, 'object_id': D.code, 'object_level': 'area', 'area_level': D.area_level, 'side': D.side,
        'concept': D.concept, 'concept_detail': D.concept_detail, 'source': D.source, 'segment': D.segment, 'type': D.type,
        'period': D.period, 'period_kind': 'quarter', 'date': D.date, 'statistic': D.statistic,
        'unit_of_measure': 'per_dwelling', 'value_nominal': lvl, 'value_log': np.log(lvl),
        'value_log_mean': np.nan, 'value_log_median': np.nan, 'value_real': np.nan, 'currency': 'CAD',
        'n_underlying': np.nan, 'n_kind': D.n_kind, 'quality_adjustment': D.quality_adjustment,
        'half_A': np.nan, 'half_B': np.nan, 'half_method': None, 'half_n_A': np.nan, 'half_n_B': np.nan, 'se_log': np.nan,
        'geo_cma': D.geo_cma, 'geo_province': D.geo_province, 'geo_national': D.geo_national,
        'cluster': D.geo_cma.fillna(D.geo_province).fillna('CA'), 'weight': 1.0,
        'flag_regulated': False, 'flag_social': False, 'flag_benefit_selected': False,
        'flag_rent_cap': (D.concept == 'contract_stock') & D.geo_province.isin(CAP_PROV), 'wave': None,
        'x_unit_type': D.x_unit_type, 'x_match_segment': D.x_match_segment, 'x_mixed_pair': D.x_mixed_pair.fillna(False).astype(bool),
        'x_board': D.x_board,
        'x_board_match': np.where(D.x_board.isin(APPROX), 'approximate', np.where(D.x_board.notna(), 'hand map', None)),
        'x_name': D.x_name, 'x_vector': D.x_vector, 'x_status': D.x_status})
    # object_id: CMA DGUID, province code, 'CA' (CREA aggregate) or 'CA_allCMA' (StatCan all-CMA aggregate)
    df['obs_id'] = df.source + '|' + df.side + '|' + df.segment + '|' + df.area_level + '|' + df.object_id + '|' + df.period
    for b in ['band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5']: df[b] = None
    df, binfo = attach_bands(df, SLUG, GEO_COLS)
    n0 = len(df); df = df.drop_duplicates('obs_id'); drop('duplicate obs_id', n0 - len(df))
    # SPEC 11 fields (std/AREA_FORMAT.md)
    df['period_block'] = 'all'  # no publisher break in 46-10-0092 (from 2019Q1) or the MLS HPI (from 2005)
    df['flag_mixed_segment'] = df.x_mixed_pair.astype(bool)
    df['x_pair_segment'] = df.x_match_segment
    df['flag_exclude_summary'] = False
    paid = df.concept.eq('contract_stock')
    allcma = df.object_id.eq('CA_allCMA')
    p_sub = df.side.eq('price') & ~df.segment.isin(['house', 'flat'])
    df['x_main'] = ~paid & ~allcma & ~df.flag_mixed_segment & ~p_sub
    df['x_row_role'] = np.where(df.flag_mixed_segment, 'mixed_segment', np.where(df.x_main, 'main', 'other'))
    for c in ['tlag_A', 'tlag_B', 'tlag_n_A', 'tlag_n_B']: df[c] = np.nan
    df['tlag_method'] = None
    df['x_lag_quarters'] = np.where(df.side.eq('price'), 8, 4)
    df = df.drop(columns=['x_match_segment', 'x_mixed_pair'])
    xcols = [c for c in df.columns if c.startswith('x_') and c not in S11_COLS]
    df = df[AREA_COLS + GEO_COLS + TAIL_COLS + S11_COLS + xcols]
    val = validate_records(df, load_config(SLUG))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df.to_parquet(OUT, index=False)
    srcs = [RP / '46100092-eng.zip', RP / 'MLS_HPI_Oct_2026.zip', RP / 'CREA_TERMS.txt']
    meta = {'slug': SLUG, 'adapter_version': ADAPTER_VERSION, 'built': datetime.now().isoformat(timespec='seconds'),
            'format': 'std/AREA_FORMAT.md (SPEC section 11)', 'records': str(OUT), 'records_sha256': file_sha256(OUT), 'rows': len(df),
            'rows_by_side_source_concept_segment_level': {'|'.join(k): int(n) for k, n in df.groupby(['side', 'source', 'concept', 'segment', 'area_level']).size().items()},
            'period_range_by_source': {s: [g.period.min(), g.period.max()] for s, g in df.groupby('source')},
            'cells': {'cma_rent': int(df[df.side.eq('rent')].geo_cma.nunique()), 'cma_price': int(df[df.side.eq('price')].geo_cma.nunique()),
                      'province_price_sheets': int(df[df.side.eq('price') & df.area_level.eq('province')].object_id.nunique())},
            'flag_rent_cap_rows': int(df.flag_rent_cap.sum()),
            'board_to_cma': cma_of_board, 'dropped': DROPS, 'bands': binfo, 'validation': val,
            'publication_blocker': 'CREA prior written consent required before publishing any chart or result based on HPI data; attribute CREA',
            'sources': [{'path': str(p), 'bytes': p.stat().st_size, 'sha256': file_sha256(p)} for p in srcs]}
    META.write_text(json.dumps(meta, indent=1, default=str), encoding='utf-8')
    print(json.dumps({k: meta[k] for k in ['rows', 'cells', 'flag_rent_cap_rows']}, indent=1, default=str))
    print(val['errors'])
    return OUT


def sanity(path=OUT):
    """AREA_FORMAT recipe (sanity only, not a result): ln rent on ln price across CMAs (finest level with both sides),
    main concepts only (asking, transaction), rent segment paired with its x_pair_segment price segment (same type,
    house or flat; room/composite mixed pairs excluded), same quarter; demeaned within province x quarter x segment and,
    separately, quarter x segment only; OLS, weights 1. Reverse OLS and product for orientation."""
    d = pd.read_parquet(path)
    d = d[d.area_level == 'cma']
    r = d[(d.side == 'rent') & (d.concept == 'asking') & d.x_main]
    p = d[d.side == 'price']
    m = r[['object_id', 'period', 'segment', 'x_pair_segment', 'geo_province', 'value_log']].merge(
        p[p.x_main][['object_id', 'period', 'segment', 'value_log']].rename(columns={'segment': 'x_pair_segment'}),
        on=['object_id', 'period', 'x_pair_segment'], suffixes=('_r', '_p'))
    out = {}
    for lab, keys in [('within province x quarter x segment', ['geo_province', 'period', 'segment']),
                      ('quarter x segment effects only', ['period', 'segment'])]:
        g = m.groupby(keys)
        y = m.value_log_r - g.value_log_r.transform('mean'); x = m.value_log_p - g.value_log_p.transform('mean')
        b = float((x * y).sum() / (x * x).sum()); br = float((x * y).sum() / (y * y).sum())
        out[lab] = dict(beta_f=round(b, 4), beta_r=round(br, 4), product=round(b * br, 4), N=len(m),
                        n_areas=int(m.object_id.nunique()), n_parent_cells=int(g.ngroups))
    # ledger-like cut: house_r3p x house and flat_r2 x flat, quarter x segment effects
    mm = m[m.segment.isin(['house_r3p', 'flat_r2'])]
    g = mm.groupby(['period', 'segment'])
    y = mm.value_log_r - g.value_log_r.transform('mean'); x = mm.value_log_p - g.value_log_p.transform('mean')
    out['ledger-like: house_r3p and flat_r2, quarter x segment effects'] = dict(beta_f=round(float((x * y).sum() / (x * x).sum()), 4),
                                                                              N=len(mm), n_areas=int(mm.object_id.nunique()))
    for k, v in out.items(): print(k, v)
    return out


if __name__ == '__main__':
    sanity() if '--sanity' in sys.argv else build()
