"""Adapter: US metros, BLS CPI-U rent of primary residence (SEHA) x FHFA all-transactions metro HPI -> area records
(std/SPEC.md s.2 area-aggregate record, s.9; batch area-record convention of 14 November 2026).

Sources (read with pandas only):
  D:/Housing Data/us_bls_cpi_20261114/raw/cu.data.0.Current, cu.series, cu.area   BLS flat files, 1997-2026 (user download)
  D:/Housing Data/us_cpi_rent_metro/raw/CUUR<area>SEHA.csv                        FRED monthly, used for years before 1997
  D:/Housing Data/worldwide_rent_price_20261113/raw/RP106/hpi_at_metro.csv          FHFA all-transactions, metro/division
  D:/Housing Data/worldwide_rent_price_20261113/raw/RP106/hpi_at_us_and_census.csv  FHFA all-transactions, US

Rent rows: CPI-U, not seasonally adjusted (CUUR monthly or bimonthly; CUUS S03 annual average where no monthly series),
  item SEHA, concept contract_stock (sitting-tenant six-month panel). Quarterly rows = mean of the available months in the
  quarter (x_n_months); annual rows = M13 (else CUUS S03, else not built). Semiannual S01/S02 values are not stored
  (periods are YYYY or YYYYQn). Before 1997 the FRED CSVs supply the same series: FRED A-area ids equal the BLS 2018-design
  S-area ids (checked on the overlap; meta 'fred_overlap_check'). Per SPEC 11.10 nothing is chained: FRED years before
  1997 are a separate source block ('cpi_<S id>_fred') from the BLS file ('cpi_<id>_bls'), and old A-code series are
  separate blocks from their S-code successors. Format: std/AREA_FORMAT.md (SPEC 11.1); statistic 'hedonic_index' with
  unit_of_measure 'index' is the closest AREA_FORMAT code for these constant-quality panel / repeat-sales indices.
Price rows: FHFA all-transactions index (repeat sales incl. refinance appraisals), concept transaction, quarterly plus
  annual means of four quarters, only for the FHFA codes matched to CPI areas, and the US index.
Every row is an index level: index_only True, statistic log_of_index_level. Only changes are meaningful (E4); levels are
  not comparable across metros, so no level cross-section (E1/E2/E3 in levels) is possible.
Geography: geo_metro = FHFA code of the CPI area's core metro or division, as std/geo/_scripts/geo_national_us_metro.py.
  Old and new CPI ids of the same metro share a geo_metro and are kept apart by segment ('cpi_<area>'); Washington-
  Baltimore (A311, old design) shares 47764 with Washington (S35A). Baltimore (S35E, 12580) and Riverside (S49C, 40140)
  have no std/geo unit (no FRED file when the geo table was built): geo_metro is set, bands are null.

Run from the project root:  py std/adapters/national_us_metro.py
"""
from __future__ import annotations
import json, sys
from datetime import datetime
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'std'))
from common import validate_records, load_config, attach_bands, cpi_deflate, file_sha256  # noqa: E402

SLUG = 'national_us_metro'
ADAPTER_VERSION = '1.2 (2026-11-15, source = provider; series design in period_block)'
BLS = Path('D:/Housing Data/us_bls_cpi_20261114/raw')
FRED = Path('D:/Housing Data/us_cpi_rent_metro/raw')
FH = Path('D:/Housing Data/worldwide_rent_price_20261113/raw/RP106')
OUT_DIR = Path('D:/Housing Analysis/STD_20261114/records')
OUT, META = OUT_DIR / f'{SLUG}.parquet', OUT_DIR / f'{SLUG}_meta.json'

# CPI area -> (name, FHFA code). A-codes and FHFA codes as std/geo/_scripts/geo_national_us_metro.py; S-codes (2018
# design) mapped to the same FHFA codes by metro name; S35E and S49C added (not in std/geo).
AREA = {'S12A': ('New York', '35614'), 'S12B': ('Philadelphia', '37964'), 'S11A': ('Boston', '14454'),
        'S23A': ('Chicago', '16984'), 'S23B': ('Detroit', '19804'), 'S24A': ('Minneapolis', '33460'),
        'S24B': ('St. Louis', '41180'), 'S35A': ('Washington', '47764'), 'S35B': ('Miami', '33124'),
        'S35C': ('Atlanta', '12054'), 'S35D': ('Tampa', '45294'), 'S35E': ('Baltimore', '12580'),
        'S37A': ('Dallas', '19124'), 'S37B': ('Houston', '26420'), 'S48A': ('Phoenix', '38060'),
        'S48B': ('Denver', '19740'), 'S49A': ('Los Angeles', '31084'), 'S49B': ('San Francisco', '41884'),
        'S49C': ('Riverside', '40140'), 'S49D': ('Seattle', '42644'), 'S49E': ('San Diego', '41740'),
        'S49F': ('Honolulu', '46520'), 'S49G': ('Anchorage', '11260'),
        'A104': ('Pittsburgh', '38300'), 'A210': ('Cleveland', '17410'), 'A212': ('Milwaukee', '33340'),
        'A213': ('Cincinnati', '17140'), 'A214': ('Kansas City', '28140'), 'A311': ('Washington-Baltimore', '47764'),
        'A421': ('Los Angeles-Riverside-Orange County', '31084'), 'A425': ('Portland', '38900'),
        '0000': ('U.S. city average', 'US')}
FRED_TO_S = {'A101': 'S12A', 'A102': 'S12B', 'A103': 'S11A', 'A207': 'S23A', 'A208': 'S23B', 'A316': 'S37A',
             'A318': 'S37B', 'A319': 'S35C', 'A320': 'S35B', 'A422': 'S49B', 'A423': 'S49D',
             'A210': 'A210', 'A311': 'A311', 'A421': 'A421', '0000': '0000'}
DROPS: dict[str, int] = {}


def drop(r, n):
    if n: DROPS[r] = DROPS.get(r, 0) + int(n)


def read_tsv(p):
    d = pd.read_csv(p, sep='\t', dtype=str)
    d.columns = [c.strip() for c in d.columns]
    for c in d.columns: d[c] = d[c].str.strip()
    return d


def cpi_rows():
    d = read_tsv(BLS / 'cu.data.0.Current')
    n0 = len(d); d = d.drop_duplicates(); drop('exact duplicate rows (BLS data file)', n0 - len(d))
    d = d[d.series_id.str.endswith('SEHA') & (d.series_id.str[:4].isin(['CUUR', 'CUUS']))].copy()
    d['area'] = d.series_id.str[4:8]
    nonmetro = ~d.area.isin(AREA)
    drop('BLS SEHA rows of regions, divisions and size classes (not metros)', nonmetro.sum())
    d = d[~nonmetro]
    d['value'] = pd.to_numeric(d.value, errors='coerce'); d['year'] = d.year.astype(int)
    drop('BLS rows with missing value', d.value.isna().sum()); d = d[d.value.notna()]
    d['src'] = 'BLS'
    # FRED before 1997
    fr, chk = [], {}
    for a, s in FRED_TO_S.items():
        f = FRED / f'CUUR{a}SEHA.csv'
        if not f.exists(): continue
        x = pd.read_csv(f); x.columns = ['date', 'value']; x = x.dropna()
        x['year'] = x.date.str[:4].astype(int); x['period'] = 'M' + x.date.str[5:7]
        b = d[(d.series_id == f'CUUR{s}SEHA')].merge(x, on=['year', 'period'], suffixes=('', '_f'))
        chk[f'{a}->{s}'] = {'overlap_months': int(len(b)), 'max_abs_diff': float((b.value - b.value_f).abs().max()) if len(b) else None}
        x = x[x.year < 1997]
        x['series_id'] = f'CUUR{s}SEHA'; x['area'] = s; x['src'] = 'FRED'
        fr.append(x[['series_id', 'year', 'period', 'value', 'area', 'src']])
    d = pd.concat([d[['series_id', 'year', 'period', 'value', 'area', 'src']]] + fr, ignore_index=True)
    rows = []
    m = d[d.series_id.str.startswith('CUUR') & d.period.str.match(r'^M(0[1-9]|1[0-2])$')].copy()
    m['q'] = (m.period.str[1:].astype(int) - 1) // 3 + 1
    q = m.groupby(['area', 'year', 'q']).agg(v=('value', 'mean'), n=('value', 'size'), src=('src', 'first')).reset_index()
    q['period'] = q.year.astype(str) + 'Q' + q.q.astype(str); q['date'] = pd.to_datetime(q.year.astype(str) + '-' + ((q.q - 1) * 3 + 1).astype(str) + '-01')
    q['freq'] = 'quarter_mean_of_months'
    rows.append(q)
    a13 = d[d.series_id.str.startswith('CUUR') & (d.period == 'M13')][['area', 'year', 'value', 'src']].assign(freq='annual_M13')
    s03 = d[d.series_id.str.startswith('CUUS') & (d.period == 'S03')][['area', 'year', 'value', 'src']].assign(freq='annual_S03')
    s03 = s03.merge(a13[['area', 'year']], how='left', indicator=True)
    drop('CUUS S03 annual values where a CUUR M13 annual exists', (s03._merge == 'both').sum())
    s03 = s03[s03._merge == 'left_only'].drop(columns='_merge')
    an = pd.concat([a13, s03]).rename(columns={'value': 'v'})
    # FRED years before 1997 have no M13: annual mean when 12 monthly or 6 bimonthly values exist
    pre = m[m.src.eq('FRED')].groupby(['area', 'year']).value.agg(['mean', 'size']).reset_index()
    pre = pre[pre['size'].isin([6, 12])].rename(columns={'mean': 'v'}).assign(src='FRED', freq='annual_mean_of_months')
    an = pd.concat([an, pre[['area', 'year', 'v', 'src', 'freq']]])
    an['n'] = np.nan; an['period'] = an.year.astype(str); an['date'] = pd.to_datetime(an.year.astype(str) + '-01-01')
    rows.append(an)
    drop('semiannual S01/S02 values (period grid is YYYY or YYYYQn)', d.period.isin(['S01', 'S02']).sum())
    R = pd.concat(rows, ignore_index=True)
    R['code'] = R.area.map(lambda a: AREA[a][1]); R['name'] = R.area.map(lambda a: AREA[a][0])
    R['side'] = 'rent'; R['concept'] = 'contract_stock'; R['segment'] = 'cpi_' + R.area
    R['x_series'] = np.where(R.freq.eq('annual_S03'), 'CUUS', 'CUUR') + R.area + 'SEHA'
    R['x_index_base'] = '1982-84=100'
    return R, chk


def fhfa_rows(codes):
    h = pd.read_csv(FH / 'hpi_at_metro.csv', header=None, names=['name', 'code', 'year', 'q', 'v', 'se'], dtype=str)
    n0 = len(h); h = h.drop_duplicates(); drop('exact duplicate rows (FHFA metro)', n0 - len(h))
    keep = h.code.isin(codes); drop('FHFA metros not matched to a CPI area', (~keep).sum()); h = h[keep].copy()
    u = pd.read_csv(FH / 'hpi_at_us_and_census.csv', header=None, names=['name', 'year', 'q', 'v'], dtype=str)
    drop('FHFA census-division rows (not used)', (u.name != 'USA').sum())
    u = u[u.name == 'USA'].assign(code='US', se=None)
    h = pd.concat([h, u], ignore_index=True)
    h['v'] = pd.to_numeric(h.v, errors='coerce'); drop('FHFA rows with missing index', h.v.isna().sum()); h = h.dropna(subset=['v'])
    h['year'] = h.year.astype(int); h['q'] = h.q.astype(int)
    q = h.assign(period=h.year.astype(str) + 'Q' + h.q.astype(str),
                 date=pd.to_datetime(h.year.astype(str) + '-' + ((h.q - 1) * 3 + 1).astype(str) + '-01'), freq='quarter', n=np.nan)
    a = h.groupby(['code', 'name', 'year']).v.agg(['mean', 'size']).reset_index()
    a = a[a['size'] == 4].rename(columns={'mean': 'v'})
    a = a.assign(period=a.year.astype(str), date=pd.to_datetime(a.year.astype(str) + '-01-01'), freq='annual_mean_of_quarters', n=np.nan)
    P = pd.concat([q[['code', 'name', 'year', 'period', 'date', 'v', 'freq', 'n']], a[['code', 'name', 'year', 'period', 'date', 'v', 'freq', 'n']]])
    P['side'] = 'price'; P['concept'] = 'transaction'; P['segment'] = 'fhfa_all_transactions'; P['src'] = 'FHFA'
    P['x_series'] = 'FHFA HPI_AT ' + P.code; P['x_index_base'] = 'FHFA all-transactions, 1995Q1=100 (metro) / 1980Q1=100 (US)'
    return P


AREA_COLS = ['dataset', 'obs_id', 'object_id', 'object_level', 'area_level', 'side', 'concept', 'concept_detail', 'source',
             'segment', 'type', 'period', 'period_kind', 'date', 'statistic', 'unit_of_measure', 'value_nominal', 'value_log',
             'value_log_mean', 'value_log_median', 'value_real', 'currency', 'n_underlying', 'n_kind', 'quality_adjustment',
             'half_A', 'half_B', 'half_method', 'half_n_A', 'half_n_B', 'se_log']
TAIL_COLS = ['band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5', 'cluster', 'weight', 'flag_regulated', 'flag_social',
             'flag_benefit_selected', 'flag_rent_cap', 'wave']
GEO_COLS = ['geo_metro', 'geo_national']
S11_COLS = ['x_main', 'x_row_role', 'period_block', 'flag_mixed_segment', 'x_pair_segment', 'flag_exclude_summary',
            'tlag_A', 'tlag_B', 'tlag_method', 'tlag_n_A', 'tlag_n_B', 'x_lag_quarters']


def build():
    R, chk = cpi_rows()
    codes = sorted({c for a, (n, c) in AREA.items() if c != 'US'})
    P = fhfa_rows(codes)
    D = pd.concat([R, P], ignore_index=True)
    nat = D.code.eq('US')
    # source = one block per publisher series: CPI area x provider (SPEC 11.10: no chaining of FRED history onto the BLS
    # file, nor of an old A-code series onto its S-code successor); FHFA is one block.
    # Fix pass 2026-11-15: one source per provider ('cpi_bls', 'cpi_fred'); the old per-area sources put every metro in its
    # own source, and sources are never pooled, so no comparison across metros could form. Series designs stay apart through
    # period_block (fred / bls A-code / bls S-code) and object_id, so nothing is chained across a break.
    src = np.where(D.side.eq('rent'), 'cpi_' + D.src.str.lower(), 'fhfa_all_transactions')
    df = pd.DataFrame({
        'dataset': SLUG, 'object_id': D.code, 'object_level': 'area',
        'area_level': np.where(nat, 'national', 'metro'), 'side': D.side, 'concept': D.concept,
        'concept_detail': np.where(D.side.eq('rent'), 'CPI-U rent of primary residence (SEHA), NSA; sitting-tenant six-month panel index; ' + D.x_series,
                                   'FHFA all-transactions repeat-sales index (incl. refinance appraisals)'),
        'source': src, 'segment': 'all', 'type': None, 'period': D.period,
        'period_kind': np.where(D.period.str.contains('Q'), 'quarter', 'year'), 'date': D.date,
        'statistic': 'hedonic_index', 'unit_of_measure': 'index', 'value_nominal': D.v.astype(float),
        'value_log': np.log(D.v.astype(float)), 'value_log_mean': np.nan, 'value_log_median': np.nan,
        'currency': None, 'n_underlying': np.nan, 'n_kind': 'unknown', 'quality_adjustment': 'mix',
        'half_A': np.nan, 'half_B': np.nan, 'half_method': None, 'half_n_A': np.nan, 'half_n_B': np.nan, 'se_log': np.nan,
        'geo_metro': np.where(nat, None, D.code), 'geo_national': 'US',
        'cluster': D.code, 'weight': 1.0, 'flag_regulated': False, 'flag_social': False, 'flag_benefit_selected': False,
        'flag_rent_cap': False, 'wave': None,
        'x_freq': D.freq, 'x_n_months': D.n, 'x_series': D.x_series, 'x_index_base': D.x_index_base, 'x_area_name': D.name,
        'x_cpi_area': D.area.where(D.side.eq('rent')),
    })
    df['obs_id'] = df.source + '|' + df.x_cpi_area.fillna('') + '|' + df.side + '|' + df.segment + '|' + df.area_level + '|' + df.object_id + '|' + df.period
    rv, note = cpi_deflate(df.value_nominal, df.period, 'USA')
    df['value_real'] = rv
    df['x_in_std_geo'] = df.geo_metro.isin(pd.read_parquet(ROOT / 'std/geo/national_us_metro_units.parquet').unit_code) | df.geo_metro.isna()
    for b in ['band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5']: df[b] = None
    df, binfo = attach_bands(df, SLUG, GEO_COLS)
    n0 = len(df); df = df.drop_duplicates('obs_id'); drop('duplicate obs_id', n0 - len(df))
    # SPEC 11 fields (std/AREA_FORMAT.md). Blocks: FRED history, BLS S-code (2018 design) and BLS A-code series are
    # separate publisher-series blocks; never chained (11.10).
    area = df.x_cpi_area.fillna('')
    blk = np.where(df.side.eq('price'), 'all',
                   np.where(df.source.str.endswith('_fred'), 'fred',
                            np.where(area.str.startswith('A'), 'bls_acode', 'bls_scode')))
    df['period_block'] = blk
    superseded = area.isin(['A311', 'A421'])  # old-design areas whose metro has an S-code successor series
    annual = df.period_kind.eq('year')
    df['x_main'] = annual & ~superseded
    df['x_row_role'] = np.where(superseded, 'other', np.where(annual, 'main', 'quarterly_alt'))
    df['flag_mixed_segment'] = False
    df['x_pair_segment'] = df.segment
    df['flag_exclude_summary'] = False
    for c in ['tlag_A', 'tlag_B', 'tlag_n_A', 'tlag_n_B']: df[c] = np.nan
    df['tlag_method'] = None
    # CPI annual averages rest on six-month panels that overlap across adjacent years, so the shortest clean lag is 2 years
    df['x_lag_quarters'] = 8
    xcols = [c for c in df.columns if c.startswith('x_') and c not in S11_COLS]
    df = df[AREA_COLS + GEO_COLS + TAIL_COLS + S11_COLS + xcols]
    cfg = load_config(SLUG)
    val = validate_records(df, cfg)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df.to_parquet(OUT, index=False)
    srcs = [BLS / 'cu.data.0.Current', BLS / 'cu.series', BLS / 'cu.area', FH / 'hpi_at_metro.csv', FH / 'hpi_at_us_and_census.csv'] + \
           sorted(FRED.glob('CUUR*SEHA.csv'))
    meta = {'slug': SLUG, 'adapter_version': ADAPTER_VERSION, 'built': datetime.now().isoformat(timespec='seconds'),
            'format': 'std/AREA_FORMAT.md (SPEC section 11)', 'records': str(OUT), 'records_sha256': file_sha256(OUT), 'rows': len(df),
            'rows_by_side_source_concept_segment_level': {'|'.join(k): int(n) for k, n in df.groupby(['side', 'source', 'concept', 'segment', 'area_level']).size().items()},
            'rows_by_side_period_kind': {'|'.join(k): int(n) for k, n in df.groupby(['side', 'period_kind']).size().items()},
            'period_range_by_source': {s: [g.period.min(), g.period.max()] for s, g in df.groupby('source')},
            'dropped': DROPS, 'fred_overlap_check': chk, 'cpi_note': note, 'bands': binfo, 'validation': val,
            'sources': [{'path': str(p), 'bytes': p.stat().st_size, 'sha256': file_sha256(p)} for p in srcs]}
    META.write_text(json.dumps(meta, indent=1, default=str), encoding='utf-8')
    print(json.dumps({k: meta[k] for k in ['rows', 'dropped', 'rows_by_side_period_kind']}, indent=1, default=str))
    print(val['errors'])
    return OUT


def sanity(path=OUT):
    """Sanity only, not a result. Deviation from the AREA_FORMAT recipe: the series are index levels, so a level slope
    across metros is not interpretable; the slope is computed on 5-year log changes (annual rows, end year t vs t-5) within
    one source block (no change spans the FRED/BLS or A/S-code break), matched on segment 'all' and year, demeaned within
    year (national is the parent; one parent cell per year). Reverse OLS and product for orientation."""
    d = pd.read_parquet(path)
    a = d[(d.period_kind == 'year') & (d.area_level == 'metro')]
    r = a[a.side == 'rent'][['source', 'object_id', 'period', 'value_log']].rename(columns={'value_log': 'lr'})
    p = a[a.side == 'price'][['object_id', 'period', 'value_log']].rename(columns={'value_log': 'lp'})
    m = r.merge(p, on=['object_id', 'period']); m['y'] = m.period.astype(int)
    l5 = m[['source', 'y', 'lr', 'lp']].assign(y=m.y + 5)
    z = m.merge(l5, on=['source', 'y'], suffixes=('', '_5')).dropna()
    z['dr'] = z.lr - z.lr_5; z['dp'] = z.lp - z.lp_5
    out = {}
    led14 = ['S12A', 'S12B', 'S11A', 'S23A', 'S23B', 'A210', 'A311', 'S37A', 'S37B', 'S35C', 'S35B', 'A421', 'S49B', 'S49D']
    for lab, s in [('all CPI-area series', z), ('the ledger 14 metros', z[z.source.str[4:8].isin(led14)])]:
        dr = s.dr - s.groupby('y').dr.transform('mean'); dp = s.dp - s.groupby('y').dp.transform('mean')
        b = float((dr * dp).sum() / (dp * dp).sum()); br = float((dr * dp).sum() / (dr * dr).sum())
        out[lab] = dict(beta_f=round(b, 4), beta_r=round(br, 4), product=round(b * br, 4), N=len(s),
                        series=int(s.source.nunique()), metros=int(s.object_id.nunique()), parent_cells=int(s.y.nunique()),
                        years=f'{s.y.min()}-{s.y.max()}')
    for k, v in out.items(): print(k, v)
    return out


if __name__ == '__main__':
    sanity() if '--sanity' in sys.argv else build()
