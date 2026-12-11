# Adapter: no_ssb (std/SPEC.md sections 2, 9, 10; area records per scratch AREA_FORMAT of 2026-11-14). Written 14 November 2026.
#
# What it does. Maps SSB StatBank extracts to area records (one row per area x period x side x source x segment):
#   rent (concept contract_stock, SSB rental market survey of current tenancies):
#     09897 hedonic predicted monthly rent x 12 of a flat with given rooms and floor area, 16 price zones x 25 cells, 2012-2025
#       (statistic model_prediction, per dwelling, segment r<rooms>_<m2>m2);
#     09895 average monthly rent x 12 and average annual rent per m2 by 9 zones x rooms 1-5+, 2012-2025 (statistic mean).
#   price (concept transaction, freeholder sales): average price per m2 and number of sales by municipality, county and
#     national x dwelling type (detached, row, multi-dwelling; total from 2025): 06035 2002-2024 (closed series), 14545
#     annual 2025 and 14310 quarterly 2025Q1-2026Q3 (new series), each its own source tag (never pooled).
# Rents are by rent zone and prices by municipality; rent rows carry x_price_municipality (the city municipality code with a
# published multi-dwelling price in that year; Oslo, Bergen and Trondheim sub-zones share one city price). Municipality codes
# are kept as published (2017-2024 reforms) with x_name. Earlier code: intl/europe_area/ea_norway.py.
# Inputs (read only): D:/Housing Data/nordic_stats/raw/no/{09897,09895,06035,14545,14310}.csv.gz; std/geo/no_ssb_units.parquet
# Output: D:/Housing Analysis/STD_20261114/records/no_ssb.parquet, _meta.json; std/adapters/no_ssb_REPORT.md.
# Run from the project root: py std/adapters/no_ssb.py
# ---- shared area-record helpers (copied verbatim into each Tier 3 adapter; see AREA_FORMAT.md) ----------------
# Paste below the adapter's imports. Requires: ROOT (project root Path), SLUG, ADAPTER_VERSION, ISO3, CURRENCY,
# GEO_LEVELS (list of std/geo level names finest first, as in std/geo/<slug>_levels.csv).
import sys, json, time, hashlib, datetime
from pathlib import Path
import numpy as np, pandas as pd

OUT = Path('D:/Housing Analysis/STD_20261114/records')
BASE_COLS = ['dataset', 'obs_id', 'object_id', 'object_level', 'area_level', 'side', 'concept', 'concept_detail', 'source',
             'segment', 'type', 'period', 'period_kind', 'date', 'statistic', 'unit_of_measure', 'value_nominal',
             'value_log', 'value_log_mean', 'value_log_median', 'value_real', 'currency', 'n_underlying', 'n_kind',
             'quality_adjustment', 'half_A', 'half_B', 'half_method', 'half_n_A', 'half_n_B', 'se_log']
TAIL_COLS = ['band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5', 'cluster', 'weight', 'flag_regulated', 'flag_social',
             'flag_benefit_selected', 'flag_rent_cap', 'wave']


def sha256(p, chunk=1 << 24):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        while True:
            b = f.read(chunk)
            if not b: break
            h.update(b)
    return h.hexdigest()


def period_date(period: pd.Series) -> pd.Series:
    p = period.astype(str)
    y = p.str[:4].astype(int)
    q = p.str.extract(r'Q(\d)')[0].fillna('1').astype(int)
    return pd.to_datetime(dict(year=y, month=(q - 1) * 3 + 1, day=1))


def finalize(df: pd.DataFrame, common, cfg: dict, cluster_level: str):
    """Fill derived columns, order columns, attach bands, dedupe, validate. Returns (df, info)."""
    geo_cols = [f'geo_{l}' for l in GEO_LEVELS]
    for c in BASE_COLS + geo_cols + TAIL_COLS:
        if c not in df.columns: df[c] = None
    df['dataset'] = SLUG; df['object_level'] = 'area'; df['currency'] = CURRENCY
    df['value_nominal'] = pd.to_numeric(df['value_nominal'], errors='coerce')
    df = df[np.isfinite(df.value_nominal) & (df.value_nominal > 0)].copy()
    df['value_log'] = np.log(df.value_nominal)
    df['value_log_mean'] = np.where(df.statistic == 'log_mean', df.value_log, np.nan)
    df['value_log_median'] = np.where(df.statistic == 'median', df.value_log, np.nan)
    df['date'] = period_date(df.period)
    if common is not None:
        vr, note = common.cpi_deflate(df.value_nominal, df.period, ISO3)
        df['value_real'] = vr
    df['weight'] = pd.to_numeric(df.n_underlying, errors='coerce').where(lambda s: s > 0, 1.0).fillna(1.0)
    for f in ['flag_regulated', 'flag_social', 'flag_benefit_selected', 'flag_rent_cap']:
        df[f] = df[f].fillna(False).astype(bool)
    df['obs_id'] = (df.source.astype(str) + '|' + df.side + '|' + df.segment.astype(str) + '|' + df.area_level + '|' +
                    df.object_id.astype(str) + '|' + df.period.astype(str))
    n0 = len(df)
    df = df.drop_duplicates(subset=[c for c in df.columns if c != 'date'])
    info = {'exact_duplicates_dropped': n0 - len(df)}
    dup = df.obs_id.duplicated(keep=False)
    if dup.any():
        raise ValueError(f'obs_id not unique: {df.loc[dup, "obs_id"].head().tolist()}')
    df['cluster'] = df[f'geo_{cluster_level}']
    if common is not None:
        df, binfo = common.attach_bands(df, SLUG, geo_cols)
        info['bands'] = binfo
    df = df[BASE_COLS + geo_cols + TAIL_COLS + [c for c in df.columns if c not in BASE_COLS + geo_cols + TAIL_COLS]]
    if common is not None:
        info['validation'] = common.validate_records(df, cfg)
    return df.reset_index(drop=True), info


def write_outputs(df, info, sources: dict, dropped: dict, extra_meta: dict):
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f'{SLUG}.parquet'
    df.to_parquet(path, index=False)
    meta = dict(slug=SLUG, adapter_version=ADAPTER_VERSION, record_type='area', written=datetime.datetime.now().isoformat(timespec='seconds'),
                rows=len(df), sources=sources, dropped_rows=dropped,
                rows_by=df.groupby(['side', 'source', 'concept', 'segment', 'area_level']).size().reset_index(name='n').to_dict('records'),
                periods={f'{s}|{src}': [str(g.period.min()), str(g.period.max()), int(g.period.nunique())]
                         for (s, src), g in df.groupby(['side', 'source'])},
                info={k: v for k, v in info.items() if k != 'validation'},
                validation_warnings=(info.get('validation') or {}).get('warnings'),
                records_sha256=sha256(path))
    meta.update(extra_meta)
    (OUT / f'{SLUG}_meta.json').write_text(json.dumps(meta, indent=1, default=str), encoding='utf-8')
    return path, meta


def cells_by_level(df):
    """area x period cells per level and side, and cells with both sides (any segment / matching segment)."""
    rows = []
    for lvl, g in df.groupby('area_level'):
        r = g[g.side == 'rent'][['object_id', 'period', 'segment']].drop_duplicates()
        p = g[g.side == 'price'][['object_id', 'period', 'segment']].drop_duplicates()
        both_any = r[['object_id', 'period']].drop_duplicates().merge(p[['object_id', 'period']].drop_duplicates())
        both_seg = r.merge(p)
        rows.append(dict(level=lvl, rent_area_periods=len(r[['object_id', 'period']].drop_duplicates()),
                         price_area_periods=len(p[['object_id', 'period']].drop_duplicates()),
                         both_sides_area_periods=len(both_any), both_sides_segment_cells=len(both_seg),
                         areas_both=both_any.object_id.nunique(),
                         periods_both=f"{both_any.period.min()}-{both_any.period.max()}" if len(both_any) else ''))
    return pd.DataFrame(rows)


def sanity_slope(df, level, parent_field, rent_mask, price_mask, keys=('object_id', 'period', 'segment')):
    """Descriptive OLS of ln rent on ln price across areas at `level` within parent x period x segment cells,
    and with period x segment effects only. Returns list of dicts."""
    keys = list(keys)
    R = df[rent_mask & (df.area_level == level)][keys + ['value_log', parent_field]].rename(columns={'value_log': 'lr'})
    P = df[price_mask & (df.area_level == level)][keys + ['value_log']].rename(columns={'value_log': 'lp'})
    R = R.groupby(keys, as_index=False).agg(lr=('lr', 'mean'), par=(parent_field, 'first'))
    P = P.groupby(keys, as_index=False).agg(lp=('lp', 'mean'))
    M = R.merge(P, on=keys)
    out = []
    for lab, fe in [(f'within {parent_field} x period x segment', ['par', 'period', 'segment']), ('period x segment effects only', ['period', 'segment'])]:
        m = M.dropna(subset=['lr', 'lp'] + (['par'] if 'par' in fe else [])).copy()
        g = m.groupby(fe)
        m['n_c'] = g.lr.transform('size')
        m = m[m.n_c > 1]
        if len(m) < 5:
            out.append(dict(level=level, comparison=lab, N=len(m))); continue
        y = m.lr - m.groupby(fe).lr.transform('mean'); x = m.lp - m.groupby(fe).lp.transform('mean')
        bf = float((x * y).sum() / (x * x).sum()); br = float((x * y).sum() / (y * y).sum())
        out.append(dict(level=level, comparison=lab, beta_f_ols=round(bf, 3), beta_r_ols=round(br, 3), product=round(bf * br, 3),
                        N=len(m), n_areas=m.object_id.nunique(), n_cells=m.groupby(fe).ngroups,
                        periods=f'{m.period.min()}-{m.period.max()}'))
    return out


def ledger_top(slug, n=12):
    f = ROOT / 'results' / 'ledger' / f'{slug}.csv'
    if not f.exists(): return pd.DataFrame()
    d = pd.read_csv(f)
    d = d[pd.to_numeric(d.beta_f, errors='coerce').notna()]
    cols = [c for c in ['level', 'comparison', 'controls', 'noise_correction', 'period', 'beta_f', 'beta_r', 'product', 'N', 'reliability'] if c in d.columns]
    if 'reliability' in d.columns:
        d = d.sort_values('reliability', ascending=False)
    return d[cols].head(n)


def md_table(d: pd.DataFrame) -> str:
    if d is None or not len(d): return '(none)\n'
    d = d.astype(object).where(d.notna(), '')
    s = '| ' + ' | '.join(map(str, d.columns)) + ' |\n|' + '---|' * len(d.columns) + '\n'
    for _, r in d.iterrows():
        s += '| ' + ' | '.join(str(v).replace('|', '/') for v in r.values) + ' |\n'
    return s
# ---- end shared helpers ---------------------------------------------------------------------------------------


# ---- SPEC section 11 conformance fields (rebuild 2026-11-14; scratch SPEC11_FIELDS.md) ---------------------------
S11_COLS = ['x_main', 'x_row_role', 'period_block', 'flag_mixed_segment', 'x_pair_segment', 'flag_exclude_summary',
            'tlag_A', 'tlag_B', 'tlag_method', 'tlag_n_A', 'tlag_n_B', 'x_lag_quarters']


def spec11_finish(df, cfg):
    """Fill defaults for the SPEC 11 fields, place them right after TAIL_COLS, re-validate."""
    d = {'x_main': False, 'x_row_role': 'other', 'period_block': 'all', 'flag_mixed_segment': False, 'x_pair_segment': None,
         'flag_exclude_summary': False, 'tlag_A': np.nan, 'tlag_B': np.nan, 'tlag_method': None, 'tlag_n_A': np.nan,
         'tlag_n_B': np.nan, 'x_lag_quarters': 4}
    for c, v in d.items():
        if c not in df.columns: df[c] = v
        elif v is not None and not isinstance(v, float): df[c] = df[c].fillna(v)
    df['x_pair_segment'] = df.x_pair_segment.fillna(df.segment)
    for c in ['x_main', 'flag_mixed_segment', 'flag_exclude_summary']: df[c] = df[c].astype(bool)
    df['x_lag_quarters'] = df.x_lag_quarters.astype('Int64')
    for c in ['tlag_A', 'tlag_B', 'tlag_n_A', 'tlag_n_B']: df[c] = pd.to_numeric(df[c], errors='coerce')
    df['tlag_method'] = df.tlag_method.astype(object)
    geo_cols = [f'geo_{l}' for l in GEO_LEVELS]
    head = BASE_COLS + geo_cols + TAIL_COLS + S11_COLS
    df = df[head + [c for c in df.columns if c not in head]]
    v = common.validate_records(df, cfg) if common is not None else None
    return df.reset_index(drop=True), v


def s11_section(df, extra=''):
    L = ['\n## SPEC 11 conformance (rebuild 2026-11-14)\n', extra,
         '\nRows by x_row_role x side x x_main:\n',
         md_table(df.groupby(['x_row_role', 'side', 'x_main']).agg(rows=('obs_id', 'size'), areas=('object_id', 'nunique'),
                                                                  first=('period', 'min'), last=('period', 'max')).reset_index()),
         '\nx_main cells by level (area x period; both sides = any x_main rent and x_main price row in the same area-period):\n',
         md_table(cells_by_level(df[df.x_main])),
         '\nPeriod blocks (11.10): ' + ', '.join(f'{k} {v}' for k, v in df.groupby(['side', 'period_block']).size().items()) + '\n']
    return '\n'.join(L)
# ---- end SPEC 11 helpers ------------------------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'std'))
try:
    import common
except Exception:
    common = None

SLUG = 'no_ssb'
ADAPTER_VERSION = '1.1 (2026-11-15)'
ISO3, CURRENCY = 'NOR', 'NOK'
GEO_LEVELS = ['price_zone', 'rent_zone_09895', 'municipality', 'county', 'national']
N = Path('D:/Housing Data/nordic_stats/raw/no')
F = {t: N / f'{t}.csv.gz' for t in ['09897', '09895', '06035', '14545', '14310']}
UNITS = ROOT / 'std' / 'geo' / 'no_ssb_units.parquet'
# rent zone prefix -> candidate municipality codes of the city (newest first is NOT assumed; the first code with a
# published multi-dwelling price in the year is used, in this order, as intl/europe_area/ea_norway.py did)
CITY = {'01': ('Oslo', ['0301']), '03': ('Bergen', ['4601', '1201']), '04': ('Trondheim', ['5001', '1601']),
        '05': ('Stavanger', ['1103']), '06': ('Kristiansand', ['4204', '1001']), '07': ('Tromso', ['5501', '5401', '1902'])}
Z09895_CITY = {'01': None, '03': '03', '04': '04', '05': '05'}   # 09895 zone -> 09897 city prefix (01 = Oslo AND Baerum: no single price)
TYPE = {'00': ('all', None), '01': ('detached', 'house'), '02': ('row', 'house'), '03': ('multi_dwelling', 'flat')}



def spec11_roles(df):
    """SPEC 11.6, 11.7, 11.10 for Norway."""
    df = df.copy()
    df['concept_detail'] = df.concept_detail.astype(str)
    df['x_row_role'] = 'other'
    r97 = df.source == 'ssb_09897'
    r95m = (df.source == 'ssb_09895') & (df.unit_of_measure == 'per_m2')
    r95d = (df.source == 'ssb_09895') & (df.unit_of_measure == 'per_dwelling')
    df.loc[r97, 'x_pair_segment'] = 'multi_dwelling'
    # main rent rows: the city-linked municipality rows (fix pass 2026-11-15); zone rows have no price at their level
    df.loc[r97 & (df.area_level == 'municipality'), 'x_row_role'] = 'main'
    zr = r97 & (df.area_level == 'price_zone')
    df.loc[zr, 'concept_detail'] += '; zone row: no price at this level; city-linked municipality rows are main'
    df.loc[r95m, 'concept_detail'] += '; other: alternative per m2 rent measure (9 zones; zone 01 = Oslo and Baerum has no single price; only Bergen, Trondheim, Stavanger link), not main'
    df.loc[r95m, 'x_pair_segment'] = 'multi_dwelling'
    lk = r95m & df.x_price_municipality.notna()
    df.loc[lk, 'concept_detail'] = 'SPEC 11.15 separate row: 09895 mean rent, linked cities; ' + df.loc[lk, 'concept_detail']
    df.loc[r95d, 'x_row_role'] = 'per_dwelling_alt'
    df.loc[df.side == 'rent', 'period_block'] = 'all'
    pr = df.side == 'price'
    df.loc[pr, 'period_block'] = df.loc[pr, 'source'].str.replace('ssb_', 'ssb', regex=False)
    ann = pr & df.source.isin(['ssb_06035', 'ssb_14545'])
    md = ann & (df.segment == 'multi_dwelling')
    df.loc[md, 'x_row_role'] = 'main'
    hs = ann & df.segment.isin(['detached', 'row'])
    df.loc[hs, 'concept_detail'] += '; other: house prices, no house rents in the survey tables, not main'
    al = ann & (df.segment == 'all')
    df.loc[al, 'x_row_role'] = 'mixed_segment'
    df.loc[al, 'flag_mixed_segment'] = True
    df.loc[al, 'x_pair_segment'] = 'flat rent cells'
    df.loc[al, 'concept_detail'] += '; mixed segment: all dwelling types (2025 total), flagged row (SPEC 11.4)'
    q = pr & (df.source == 'ssb_14310')
    df.loc[q, 'x_row_role'] = 'quarterly_alt'
    df['x_main'] = df.x_row_role == 'main'
    df['x_lag_quarters'] = 4
    return df


def build():
    t0 = time.time()
    dropped = {}
    U = pd.read_parquet(UNITS)
    pz_county = dict(zip(U[U.level == 'price_zone'].unit_code, U[U.level == 'price_zone'].parent_county))
    # ---------------- prices
    P = []
    for t, src, det in [('06035', 'ssb_06035', 'freeholder sales, average price per m2 (closed series 2002-2024)'),
                        ('14545', 'ssb_14545', 'freeholder sales, average price per m2 (new annual series from 2025)'),
                        ('14310', 'ssb_14310', 'freeholder sales, average price per m2 (new quarterly series from 2025Q1)')]:
        d = pd.read_csv(F[t], dtype=str)
        d['v'] = pd.to_numeric(d.value, errors='coerce')
        w = d.pivot_table(index=['Region_code', 'Region_label', 'Boligtype_code', 'Tid_code'], columns='ContentsCode_code', values='v', aggfunc='first').reset_index()
        dropped[f'{t}: price cells missing or suppressed'] = int(w['KvPris'].isna().sum())
        w = w[w.KvPris > 0]
        per = w.Tid_code.str.replace('K', 'Q')
        P.append(pd.DataFrame(dict(object_id=w.Region_code, x_name=w.Region_label, segment=w.Boligtype_code.map(lambda c: TYPE[c][0]),
                                   type=w.Boligtype_code.map(lambda c: TYPE[c][1]), period=per,
                                   period_kind=np.where(per.str.contains('Q'), 'quarter', 'year'),
                                   value_nominal=w.KvPris, n_underlying=w.get('Omsetninger'), source=src, concept_detail=det)))
    P = pd.concat(P, ignore_index=True)
    P['side'] = 'price'; P['concept'] = 'transaction'; P['statistic'] = 'mean'; P['unit_of_measure'] = 'per_m2'
    P['n_kind'] = 'sales'; P['quality_adjustment'] = 'per_m2'
    L = P.object_id.str.len()
    P['area_level'] = np.select([P.object_id == '0', L == 2, L == 4], ['national', 'county', 'municipality'], 'other')
    dropped['price rows with region codes of another length'] = int((P.area_level == 'other').sum())
    P = P[P.area_level != 'other'].copy()
    P['geo_municipality'] = np.where(P.area_level == 'municipality', P.object_id, None)
    P['geo_county'] = np.where(P.area_level == 'municipality', P.object_id.str[:2], np.where(P.area_level == 'county', P.object_id, None))
    # ---------------- rents 09897 (predicted rent of a standard flat by zone x rooms x size)
    r = pd.read_csv(F['09897'], dtype=str)
    r['v'] = pd.to_numeric(r.value, errors='coerce')
    dropped['09897: missing predicted rents'] = int(r.v.isna().sum())
    r = r[r.v > 0]
    rooms = r.AntRomBRA_code.str.split('.').str[0]; size = r.AntRomBRA_code.str.split('.').str[1].astype(int)
    R1 = pd.DataFrame(dict(object_id=r.Soner2_code, x_name=r.Soner2_label, segment='r' + rooms + '_' + size.astype(str) + 'm2',
                           period=r.Tid_code, value_nominal=r.v * 12 / size, statistic='model_prediction', unit_of_measure='per_m2',
                           quality_adjustment='hedonic', source='ssb_09897', area_level='price_zone',
                           concept_detail='SSB rental market survey, hedonic predicted monthly rent x 12 of a flat with the stated rooms and floor area, divided by that floor area (exact per m2 of the model cell; current tenancies)',
                           x_value_per_dwelling_annual=r.v * 12,
                           x_rooms=rooms, x_floor_area_m2=size))
    # ---------------- rents 09895 (average monthly rent and annual rent per m2 by 9 zones x rooms)
    z = pd.read_csv(F['09895'], dtype=str)
    z['v'] = pd.to_numeric(z.value, errors='coerce')
    dropped['09895: missing rent cells'] = int(z.v.isna().sum())
    z = z[z.v > 0]
    per_m2 = z.ContentsCode_code == 'Husleiear'
    R2 = pd.DataFrame(dict(object_id=np.where(z.Soner2_code == '00', '0', '09895:' + z.Soner2_code), x_name=z.Soner2_label,
                           segment=np.where(per_m2, 'rooms_' + z.AntRom_code, 'rooms_' + z.AntRom_code + '_per_dwelling'),
                           period=z.Tid_code, value_nominal=np.where(per_m2, z.v, z.v * 12), statistic='mean',
                           unit_of_measure=np.where(per_m2, 'per_m2', 'per_dwelling'),
                           quality_adjustment=np.where(per_m2, 'per_m2', 'none'), source='ssb_09895',
                           area_level=np.where(z.Soner2_code == '00', 'national', 'rent_zone_09895'),
                           concept_detail=np.where(per_m2, 'SSB rental market survey, average annual rent per m2 (current tenancies)',
                                                   'SSB rental market survey, average monthly rent x 12 (current tenancies)'),
                           x_rooms=z.AntRom_code))
    R = pd.concat([R1, R2], ignore_index=True)
    R['side'] = 'rent'; R['concept'] = 'contract_stock'; R['type'] = 'flat'; R['period_kind'] = 'survey_year'
    R['n_kind'] = 'survey_dwellings'; R['n_underlying'] = np.nan
    R['geo_price_zone'] = np.where(R.area_level == 'price_zone', R.object_id, None)
    R['geo_rent_zone_09895'] = np.where(R.area_level == 'rent_zone_09895', R.object_id, None)
    R['geo_county'] = R.geo_price_zone.map(pz_county)
    # crosswalk to the city's price municipality, year by year (first candidate code with a 06035/14545 multi-dwelling price)
    have = P[(P.segment == 'multi_dwelling') & (P.period_kind == 'year')].groupby('period').object_id.apply(set).to_dict()
    def xw(zcode, per):
        pre = str(zcode)[:2]
        if pre not in CITY: return None
        for c in CITY[pre][1]:
            if c in have.get(per, set()): return c
        return None
    pref = np.where(R.source == 'ssb_09897', R.object_id.str[:2],
                    R.object_id.str.replace('09895:', '', regex=False).map(lambda c: Z09895_CITY.get(c)))
    R['x_city'] = [CITY[p][0] if p in CITY else None for p in pref]
    R['x_price_municipality'] = [xw(p, per) if p else None for p, per in zip(pref, R.period)]
    R['x_shares_city_price'] = R.object_id.str.startswith(('01.', '03.', '04.'))
    # Fix pass 2026-11-15: rents (price zones) and prices (municipalities) never share a level, so the engine formed no
    # pairs. The crosswalk x_price_municipality links each city zone to its city's price municipality in each year; the
    # 09897 cells of the zones of one city are collapsed to that municipality (mean of the zones' logs per rooms x size
    # cell and year) and written as municipality-level rent rows, which the engine pairs with the city price. The zone rows
    # stay in the records as x_row_role 'other' (no price at that level).
    zl = R[(R.source == 'ssb_09897') & R.x_price_municipality.notna()].copy()
    zl['lv'] = np.log(zl.value_nominal)
    C = zl.groupby(['x_price_municipality', 'segment', 'period'], as_index=False).agg(
        lv=('lv', 'mean'), x_n_zones=('object_id', 'nunique'), x_zones=('object_id', lambda s: ','.join(sorted(set(s)))),
        x_city=('x_city', 'first'), x_rooms=('x_rooms', 'first'), x_floor_area_m2=('x_floor_area_m2', 'first'),
        x_value_per_dwelling_annual=('x_value_per_dwelling_annual', lambda s: float(np.exp(np.log(s).mean()))))
    C = C.assign(object_id=C.x_price_municipality, x_name=C.x_city, value_nominal=np.exp(C.lv), statistic='model_prediction',
                 unit_of_measure='per_m2', quality_adjustment='hedonic', source='ssb_09897', area_level='municipality',
                 concept_detail='SSB 09897 predicted rent per m2, zones of the city collapsed to its price municipality (mean of zone logs; crosswalk x_price_municipality)',
                 side='rent', concept='contract_stock', type='flat', period_kind='survey_year', n_kind='survey_dwellings', n_underlying=np.nan,
                 geo_price_zone=None, geo_rent_zone_09895=None, geo_municipality=C.x_price_municipality, geo_county=C.x_price_municipality.str[:2],
                 x_shares_city_price=False, x_city_linked=True).drop(columns='lv')
    R['x_city_linked'] = False
    R = pd.concat([R, C], ignore_index=True)
    df = pd.concat([R, P], ignore_index=True)
    df['geo_national'] = '0'
    df = spec11_roles(df)
    cfg = common.load_config(SLUG) if common else {}
    df, info = finalize(df, common, cfg, 'county')
    df, v = spec11_finish(df, cfg)
    info['validation'] = v
    sources = {str(p): dict(sha256=sha256(p), bytes=p.stat().st_size) for p in [*F.values(), UNITS]}
    path, meta = write_outputs(df, info, sources, dropped, {'run_seconds': round(time.time() - t0, 1)})
    report(df, info, meta, dropped)
    print('wrote', path, len(df))
    return path


def city_panel(df, rent_seg='r2_50m2'):
    """zone rents (09897 segment) with the city multi-dwelling price per m2 (06035 to 2024, 14545 2025)."""
    r = df[(df.source == 'ssb_09897') & ((df.segment == rent_seg) if rent_seg else True) & df.x_price_municipality.notna()][['object_id', 'period', 'segment', 'value_log', 'x_city', 'x_price_municipality']]
    p = df[df.source.isin(['ssb_06035', 'ssb_14545']) & (df.segment == 'multi_dwelling') & (df.area_level == 'municipality')][['object_id', 'period', 'value_log', 'source']]
    p = p.rename(columns={'object_id': 'x_price_municipality', 'value_log': 'lp', 'source': 'block'})
    return r.rename(columns={'value_log': 'lr'}).merge(p, on=['x_price_municipality', 'period'])


def ols_fe(M, fe):
    y = M.lr - M.groupby(fe).lr.transform('mean'); x = M.lp - M.groupby(fe).lp.transform('mean')
    bf = float((x * y).sum() / (x * x).sum()); br = float((x * y).sum() / (y * y).sum())
    return round(bf, 3), round(br, 3), round(bf * br, 3)


def report(df, info, meta, dropped):
    L = [f'# Adapter report: {SLUG} (area records, adapter {ADAPTER_VERSION})\n',
         'Statistics Norway (SSB) StatBank extracts: rental market survey 09897 (hedonic predicted rent of a standard flat by 16 price zones x 25 rooms-size cells, 2012-2025) and 09895 (average monthly rent and annual rent per m2 by 9 zones x rooms, 2012-2025); freeholder price per m2 and number of sales by municipality, county and type, 06035 (2002-2024, closed) and the new series 14545 (annual 2025) and 14310 (quarterly 2025Q1-2026Q3). Record format: scratch AREA_FORMAT (2026-11-14). Description only, not a result.\n',
         '## Sources (sha256)\n',
         md_table(pd.DataFrame([dict(file=k.replace('D:\\Housing Data\\', '').replace('D:/Housing Data/', ''), bytes=v['bytes'], sha256=v['sha256']) for k, v in meta['sources'].items()])),
         f'\nRecords: {len(df):,} rows; records sha256 {meta["records_sha256"]}.\n', '## Rows by side, source, level\n']
    g = df.groupby(['side', 'concept', 'source', 'area_level', 'unit_of_measure']).agg(rows=('obs_id', 'size'), areas=('object_id', 'nunique'), segments=('segment', 'nunique'), first=('period', 'min'), last=('period', 'max')).reset_index()
    L.append(md_table(g))
    L.append('\n## Area x period cells by level\n')
    L.append(md_table(cells_by_level(df)))
    L.append('\nRents and prices never share a level: rents are by rent zone, prices by municipality. The link is x_price_municipality on the rent rows (the city municipality code with a published multi-dwelling price in that year: Oslo 0301; Bergen 1201 to 2019, 4601 from 2020; Trondheim 1601 to 2017, 5001 from 2018; Stavanger 1103; Kristiansand 1001 to 2019, 4204 from 2020; Tromso 1902 to 2019, 5401 2020-2023, 5501 from 2024). Oslo (4 sub-zones), Bergen (2) and Trondheim (2) sub-zones share one city price (x_shares_city_price). Akershus zones and the three settlement-size classes have no price link. In 09895 zone 01 is Oslo and Baerum together, so it has no single municipal price.\n')
    M = city_panel(df)
    L.append(f'\nZone-years linked to a city price (2-room 50 m2 flat): {len(M)} ({M.object_id.nunique()} zones, {M.x_city.nunique()} cities, {M.period.min()}-{M.period.max()}).\n')
    L.append('\n## Dropped rows by reason\n')
    L.append(md_table(pd.DataFrame([dict(reason=k, rows=v) for k, v in dropped.items()] + [dict(reason='exact duplicates (SPEC 10.7)', rows=info.get('exact_duplicates_dropped', 0))])))
    L.append('\n## Instruments\n- Split halves: not possible (published cells only).\n- Other-period lags: yes (rents 2012-2025, prices 2002-2026Q3). The rental survey re-interviews tenancies, so rent lags share dwellings.\n- No counts for rent cells; price cells carry the number of sales.\n')
    L.append('\n## Sanity slope (descriptive OLS, not a result)\nln predicted rent of a 2-room 50 m2 flat (09897) on ln multi-dwelling price per m2 of the linked city (06035 to 2024, 14545 in 2025), year effects only, unweighted, untrimmed.\n')
    rows = []
    for lab, d in [('zones (sub-zones share the city price), 2012-2025', M),
                   ('cities (log mean of sub-zones), 2012-2025', M.groupby(['x_city', 'period'], as_index=False).agg(lr=('lr', 'mean'), lp=('lp', 'first'))),
                   ('cities, 2012-2024 (06035 only)', M[M.period <= '2024'].groupby(['x_city', 'period'], as_index=False).agg(lr=('lr', 'mean'), lp=('lp', 'first')))]:
        bf, br, pr = ols_fe(d, ['period'])
        rows.append(dict(comparison=lab, beta_f_ols=bf, beta_r_ols=br, product=pr, N=len(d), periods=f'{d.period.min()}-{d.period.max()}'))
    L.append(md_table(pd.DataFrame(rows)))
    ext = ("Changes: SPEC 11 fields added. 09897 predicted rents converted to per m2 (annual predicted rent / the cell's floor area; exact, since each model cell fixes the floor area; per-flat value kept in x_value_per_dwelling_annual), "
           "so rents and prices are both per m2 (11.7). All 25 rooms x size cells of 09897 are kept as segments with x_main True (11.6; the engine uses segment x period effects); each pairs with the multi-dwelling (flat) price per m2 of the city (x_pair_segment multi_dwelling; link via x_price_municipality). "
           "09895 rent per m2 rows are x_main False (role other: alternative measure on 9 zones; zone 01 is Oslo plus Baerum without a single price, so only Bergen, Trondheim and Stavanger link); 09895 per-flat rents are per_dwelling_alt. "
           "Prices: period_block ssb06035 / ssb14545 / ssb14310 (11.10, no chaining); annual multi-dwelling rows of 06035 and 14545 are x_main True; detached and row-house prices x_main False (other: no house rents); the 2025 all-type total is mixed_segment; quarterly 14310 rows are quarterly_alt (x_main False, annual is main). No halves, no time halves.\n")
    lk = (df.source == 'ssb_09895') & (df.unit_of_measure == 'per_m2') & df.x_price_municipality.notna()
    ext += (f"\n### SPEC 11.13-11.15 (rebuild 2026-11-14)\nSPEC 11.15 applied: 09895 average rents per m2 of the linked cities (Bergen, Trondheim, Stavanger zones; {int(lk.sum())} rows, "
            f"{df.loc[lk, 'object_id'].nunique()} zones x rooms 1-5+, {df.loc[lk, 'period'].min()}-{df.loc[lk, 'period'].max()}) are a separate row: x_row_role other, concept_detail 'SPEC 11.15 separate row: 09895 mean rent, linked cities', x_price_municipality set, x_main False, never pooled with 09897. "
            "Unlinked 09895 rows (zone 01 Oslo and Baerum, Akershus, settlement classes, national) stay other. Main rows unchanged. 11.13 and 11.14 do not apply.\n")
    L.append(s11_section(df, ext))
    M = df[df.x_main]
    Mp = city_panel(M[M.side.isin(['rent', 'price'])].assign(segment=lambda d: d.segment), rent_seg=None)
    rows = []
    for lab, d in [('zones x rooms-size cells, segment x period x block effects', Mp),
                   ('cities (log mean over sub-zones), segment x period x block effects', Mp.groupby(['x_city', 'period', 'segment', 'block'], as_index=False).agg(lr=('lr', 'mean'), lp=('lp', 'first')))]:
        bf, br, pr = ols_fe(d, ['period', 'segment', 'block'])
        rows.append(dict(comparison=lab, beta_f_ols=bf, beta_r_ols=br, product=pr, N=len(d), periods=f'{d.period.min()}-{d.period.max()}'))
    L.append('\nSanity slope on x_main rows only (all 25 09897 cells as segments, per m2 both sides; descriptive OLS, untrimmed):\n')
    L.append(md_table(pd.DataFrame(rows)))
    L.append('\n## Existing ledger (results/ledger/no_ssb.csv, top rows by reliability)\n')
    L.append(md_table(ledger_top(SLUG)))
    L.append('\nThe ledger uses cities x year 2014-2024 with own values two years earlier as instruments and p1/p99 trims; the OLS above is untrimmed without instruments.\n')
    L.append('\n## Problems\n- Only 6 cities link rents to prices (6 clusters); Oslo, Bergen and Trondheim sub-zones share one price, so sub-zone variation is rent-only.\n- Price series break in 2025: 14545/14310 replace 06035; levels may differ (e.g. Trondheim multi-dwelling 65,756 NOK in 2024 under 06035 and 59,858 in 2025 under 14545). Separate source tags; not pooled.\n- Municipality codes change across the 2017-2024 reforms; codes kept as published with x_name.\n- Rents are survey rents of current tenancies (contract_stock), mostly private landlords; no counts per cell.\n- value_real null (no std/cpi/NOR.csv).\n')
    L.append('\n## Open decisions\n- Whether 2025 prices from the new series (14545) may be chained to 06035 for the city panel, or the panel stops in 2024.\n- None on the rent cell (all 09897 cells are segments, SPEC 11.6); 09895 linked-city rents are a separate non-main row (SPEC 11.15).\n')
    (ROOT / 'std' / 'adapters' / f'{SLUG}_REPORT.md').write_text('\n'.join(L), encoding='ascii', errors='replace')


if __name__ == '__main__':
    build()
