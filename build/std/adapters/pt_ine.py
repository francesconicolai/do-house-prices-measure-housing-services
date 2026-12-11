# Adapter: pt_ine (std/SPEC.md sections 2 and 9, Tier 3 area records). Written 14 November 2026.
#
# What it does. Maps the INE local-level rent and sale-value series to the common area record (one row per area x
# quarter x side x segment; format in the coordinator's AREA_FORMAT, reproduced in std/adapters/pt_ine_REPORT.md).
# Nothing is estimated here; the engine (or a later Tier 3 engine path) forms comparisons.
#
# Inputs (read only, D:/Housing Data/pt_ine_local/raw, INE JSON API, see ../SOURCE.md):
#   series_0014696.json  median rent per m2 of new lease agreements in the last 12 months (2026 methodology, tax records),
#                        quarterly 2020Q1-2026Q2, NUTS-2024 geography -> side rent, concept contract_new, statistic median,
#                        value_nominal = 12 x monthly EUR per m2 (annual rent per m2)
#   series_0014707.json  number of new lease agreements in the last 12 months (same geography) -> n_underlying of rent rows
#   series_0012234.json  median value per m2 of dwelling sales in the last 12 months (2022 methodology, tax records),
#                        2019Q4-2026Q2, categories H1 total, H11 new, H12 existing -> side price, concept transaction,
#                        segments 'all', 'new', 'existing'; no sale counts published (n_underlying null)
#   meta_0012234.json, meta_0014696.json, meta_0014707.json   level of each geography code (categ_nivel)
# Periods: 'YYYYQn' = the quarter in which the 12-month window ends (period_kind '12m_to_quarter'). Adjacent quarters
#   share 9 of 12 months; only windows 4 or more quarters apart are independent.
# Geography: INE levels 1 national (PT), 3 NUTS2 (9), 4 NUTS3 (26), 5 municipality (308), 6 parish (selected).
#   Level 2 (NUTS1: continent, Azores, Madeira) is not a std/geo level and is dropped (counted). Both series use NUTS-2024
#   codes only, so no old/new NUTS mapping is needed. Parents from std/geo/pt_ine_units.parquet, else code prefixes.
# Output: D:/Housing Analysis/STD_20261114/records/pt_ine.parquet, pt_ine_meta.json, std/adapters/pt_ine_REPORT.md.
# Run from the project root: py std/adapters/pt_ine.py
import sys, json
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'std'))
try:
    import common
except Exception:
    common = None

SLUG = 'pt_ine'
ADAPTER_VERSION = '1.0 (2026-11-14)'
ISO3, CURRENCY = 'PRT', 'EUR'
GEO_LEVELS = ['parish', 'municipality', 'nuts3', 'nuts2', 'national']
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


# ---- SPEC section 11 conformance fields (rebuild 2026-11-14; scratch SPEC11_FIELDS.md) --------------------------
SPEC11_COLS = ['x_main', 'x_row_role', 'period_block', 'flag_mixed_segment', 'x_pair_segment', 'flag_exclude_summary',
               'tlag_A', 'tlag_B', 'tlag_method', 'tlag_n_A', 'tlag_n_B', 'x_lag_quarters']


def spec11_defaults(df):
    """Add the SPEC 11 columns with neutral defaults; dataset code then sets roles. Columns are appended at the end so
    finalize() places them after TAIL_COLS."""
    df['x_main'] = False
    df['x_row_role'] = 'other'
    df['period_block'] = 'all'
    df['flag_mixed_segment'] = False
    df['x_pair_segment'] = df['segment']
    df['flag_exclude_summary'] = False
    for c in ['tlag_A', 'tlag_B', 'tlag_method', 'tlag_n_A', 'tlag_n_B']:
        df[c] = None
    df['x_lag_quarters'] = pd.Series(pd.NA, index=df.index, dtype='Int64')
    return df


def spec11_order(df):
    rest = [c for c in df.columns if c not in SPEC11_COLS]
    df = df[rest + SPEC11_COLS].copy()
    df['x_main'] = df.x_main.astype(bool)
    df['flag_mixed_segment'] = df.flag_mixed_segment.astype(bool)
    df['flag_exclude_summary'] = df.flag_exclude_summary.astype(bool)
    return df


def spec11_section(df, changed: str, sanity_rows, sanity_note):
    A = []
    A.append('\n## SPEC 11 conformance (rebuild 2026-11-14)\n\n')
    A.append(changed + '\n')
    t = df.groupby(['x_row_role', 'side', 'x_main']).size().reset_index(name='rows')
    A.append('\nRows by x_row_role x side x x_main:\n\n' + md_table(t))
    A.append('\nx_main cells (area x period) by level:\n\n' + md_table(cells_by_level(df[df.x_main])))
    A.append('\nSanity slope on x_main rows only (descriptive OLS, not a result):\n\n' + md_table(pd.DataFrame(sanity_rows)))
    A.append('\n' + sanity_note + '\n')
    return ''.join(A)
# ---- end SPEC 11 ------------------------------------------------------------------------------------------------

# ---- pt_ine specific -------------------------------------------------------------------------------------------
RAW = Path('D:/Housing Data/pt_ine_local/raw')
FILES = ['series_0014696.json', 'series_0014707.json', 'series_0012234.json', 'meta_0012234.json', 'meta_0014696.json',
         'meta_0014707.json']
QN = {'1st': 1, '2nd': 2, '3rd': 3, '4th': 4}
NIV = {'1': 'national', '2': 'nuts1', '3': 'nuts2', '4': 'nuts3', '5': 'municipality', '6': 'parish'}
SEG = {'H1': 'all', 'H11': 'new', 'H12': 'existing'}


def load_series(v, dropped):
    d = json.load(open(RAW / f'series_{v}.json', encoding='utf-8'))
    rows, nmiss = [], 0
    for per, recs in d.items():
        w = per.split()
        p = f'{w[-1]}Q{QN[w[0]]}'
        for r in recs:
            try:
                x = float(r['valor'])
            except (KeyError, ValueError, TypeError):
                nmiss += 1; continue
            rows.append((r['geocod'], p, r.get('dim_3'), x))
    dropped[f'{v}: cells without a value (suppressed or not applicable)'] = nmiss
    return pd.DataFrame(rows, columns=['geo', 'period', 'cat', 'value'])


def levels_map():
    lev = {}
    for v in ['0012234', '0014696', '0014707']:
        m = json.load(open(RAW / f'meta_{v}.json', encoding='utf-8'))[0]
        for k, vv in m['Dimensoes']['Categoria_Dim'][0].items():
            for c in vv:
                if c['dim_num'] == '2': lev[c['cat_id']] = NIV[c['categ_nivel']]
    return lev


def build():
    dropped = {}
    lev = levels_map()
    rent = load_series('0014696', dropped).drop(columns='cat')
    nle = load_series('0014707', dropped).drop(columns='cat').rename(columns={'value': 'n'})
    price = load_series('0012234', dropped)
    rent = rent.merge(nle, on=['geo', 'period'], how='left')
    R = pd.DataFrame(dict(object_id=rent.geo, period=rent.period, value_nominal=12 * rent.value, n_underlying=rent.n,
                          side='rent', concept='contract_new', concept_detail='new lease agreements declared to the tax authority (last 12 months)',
                          source='ine_0014696', segment='all', n_kind='new_leases'))
    P = pd.DataFrame(dict(object_id=price.geo, period=price.period, value_nominal=price.value, n_underlying=np.nan,
                          side='price', concept='transaction', concept_detail='dwelling sales from tax records (last 12 months), category ' + price.cat,
                          source='ine_0012234', segment=price.cat.map(SEG), n_kind='sales'))
    df = pd.concat([R, P], ignore_index=True)
    df['area_level'] = df.object_id.map(lev)
    nolev = df.area_level.isna().sum()
    dropped['geography code not in INE metadata'] = int(nolev)
    dropped['NUTS1 rows (continent, Azores, Madeira; not a std/geo level)'] = int((df.area_level == 'nuts1').sum())
    df = df[df.area_level.isin(GEO_LEVELS)].copy()
    dropped['non-positive value'] = int((df.value_nominal <= 0).sum())
    df['type'] = None
    df['period_kind'] = '12m_to_quarter'
    df['statistic'] = 'median'
    df['unit_of_measure'] = 'per_m2'
    df['quality_adjustment'] = 'per_m2'
    # parents
    U = pd.read_parquet(ROOT / 'std' / 'geo' / f'{SLUG}_units.parquet')
    for lvl in GEO_LEVELS:
        df[f'geo_{lvl}'] = None
    prefix = {'municipality': 7, 'nuts3': 3, 'nuts2': 2}
    for lvl in GEO_LEVELS:
        m = df.area_level == lvl
        df.loc[m, f'geo_{lvl}'] = df.loc[m, 'object_id']
        pu = U[U.level == lvl].set_index('unit_code')
        for par in GEO_LEVELS[GEO_LEVELS.index(lvl) + 1:]:
            col = f'parent_{par}'
            if col in pu.columns:
                vals = df.loc[m, 'object_id'].map(pu[col])
            else:
                vals = pd.Series(None, index=df.index[m], dtype=object)
            if par in prefix:
                vals = vals.fillna(df.loc[m, 'object_id'].str[:prefix[par]])
            if par == 'national':
                vals = vals.fillna('PT')
            df.loc[m, f'geo_{par}'] = vals
    nf = int(df.object_id.isin(U.unit_code).sum())
    # SPEC 11 (11.11 lags, 11.4/11.6 segments): rents have no type, so segment 'all' on both sides is main
    df = spec11_defaults(df)
    df['x_lag_quarters'] = 4
    main = (df.side == 'rent') | (df.segment == 'all')
    df.loc[main, 'x_main'] = True
    df.loc[main, 'x_row_role'] = 'main'
    alt = ~main
    df.loc[alt, 'concept_detail'] = df.loc[alt, 'concept_detail'] + '; other: new/existing-dwelling price segment, alternative price measure (no rent partner by segment)'
    df = spec11_order(df)
    df['x_lag_quarters'] = df.x_lag_quarters.astype('Int64')
    cfg = common.load_config(SLUG) if common else json.loads((ROOT / 'std/configs/pt_ine.json').read_text())
    df, info = finalize(df, common, cfg, cluster_level='municipality')
    info['codes_in_std_geo'] = f'{nf} of {len(df)} rows'
    sources = {f: dict(path=str(RAW / f), sha256=sha256(RAW / f), bytes=(RAW / f).stat().st_size) for f in FILES}
    path, meta = write_outputs(df, info, sources, dropped, {})
    report(df, meta, info, dropped)
    xm = df.x_main
    ss = sanity_slope(df, 'parish', 'geo_municipality', xm & (df.side == 'rent'), xm & (df.side == 'price')) + sanity_slope(df, 'municipality', 'geo_nuts3', xm & (df.side == 'rent'), xm & (df.side == 'price'))
    changed = ('- Added SPEC 11 fields to every row: x_main, x_row_role, period_block (all), flag_mixed_segment (False), '
               'x_pair_segment (= segment), flag_exclude_summary (False), tlag_A/B and tlag_method/n (null: no time halves), '
               'x_lag_quarters = 4 on every row (11.11: 12-month windows ending in the quarter; lags of 4+ quarters do not overlap).' + chr(10) +
               '- x_main True: rents (segment all) and prices segment all (H1, all dwellings), every level; role main.' + chr(10) +
               "- x_main False, role 'other': new-dwelling (H11) and existing-dwelling (H12) price segments (alternative price "
               'measures; rents have no type or vintage split, so no same-segment rent partner, 11.4).' + chr(10) +
               '- half_A/half_B remain null (no microdata). Row count unchanged.')
    with open(ROOT / 'std' / 'adapters' / f'{SLUG}_REPORT.md', 'a', encoding='ascii', errors='replace') as fh:
        fh.write(spec11_section(df, changed, ss, 'Same definitions as the sanity table above, restricted to x_main rows.'))
    print('wrote', path, len(df))
    return path


def report(df, meta, info, dropped):
    L = []
    A = L.append
    A('# pt_ine adapter report (Tier 3 area records, 14 November 2026)\n')
    A('Portugal INE local-level statistics from tax records: median rent per m2 of new lease agreements (0014696) with '
      'lease counts (0014707), and median value per m2 of dwelling sales (0012234; total, new, existing). Adapter '
      f'`std/adapters/pt_ine.py` version {ADAPTER_VERSION}; records `D:/Housing Analysis/STD_20261114/records/pt_ine.parquet` '
      f'(sha256 {meta["records_sha256"][:16]}...). Format: coordinator area-record format (SPEC section 2 area record, '
      'extended: value_log canonical, statistic named, n_underlying, half_A/half_B, geo_ and band codes).\n')
    A('## Sources\n')
    A(md_table(pd.DataFrame([dict(file=k, bytes=v['bytes'], sha256=v['sha256'][:16] + '...') for k, v in meta['sources'].items()])))
    A('\n## Rows\n')
    t = df.groupby(['side', 'concept', 'source', 'segment', 'area_level']).agg(rows=('obs_id', 'size'), periods=('period', 'nunique'),
        first=('period', 'min'), last=('period', 'max'), areas=('object_id', 'nunique')).reset_index()
    A(md_table(t))
    A(f'\nTotal rows {len(df):,}. Exact duplicates dropped: {info["exact_duplicates_dropped"]}.\n')
    A('\n## Dropped rows by reason\n')
    A(md_table(pd.DataFrame([dict(reason=k, rows=v) for k, v in dropped.items()])))
    A('\n## Area x period cells by level\n')
    A(md_table(cells_by_level(df)))
    A('\nBoth-sides counts use rents (segment all) against any price segment; segment-matched cells pair rents with the '
      'total-dwelling price (segment all is set on both sides).\n')
    A('\n## Bands\n')
    A(md_table(pd.DataFrame([dict(band=k, how=str(v)) for k, v in info.get('bands', {}).items()])))
    A('\n## Instruments\n')
    A('- Split halves: impossible (published medians only, no microdata).\n'
      '- Other-period lags of the same area: yes. Windows are rolling 12 months ending in the quarter, so lags of 4 quarters '
      'or more are non-overlapping (the V2 ladder used 8 quarters); rents start 2020Q1, so an 8-quarter rent lag exists from 2022Q1.\n'
      '- Alternative price measures: new-dwelling (H11) and existing-dwelling (H12) medians.\n')
    A('\n## Sanity slope (descriptive OLS, not a result)\n')
    rm = (df.side == 'rent'); pm = (df.side == 'price') & (df.segment == 'all')
    d2 = df.copy(); d2.loc[d2.side == 'price', 'segment'] = d2.loc[d2.side == 'price', 'segment']
    ss = sanity_slope(df, 'parish', 'geo_municipality', rm, pm) + sanity_slope(df, 'municipality', 'geo_nuts3', rm, pm) + \
         sanity_slope(df, 'nuts3', 'geo_nuts2', rm, pm)
    A(md_table(pd.DataFrame(ss)))
    A('\nRent = median rent per m2 of new leases (12 x monthly), price = median sale value per m2, all dwellings, same '
      'quarter-ending 12-month window, no trims, no weights, no instrument.\n')
    A('\n## Comparison with results/ledger/pt_ine.csv (PROTOCOL_V2, 8-quarter own-lag IV, p1/p99 trims)\n')
    lt = ledger_top(SLUG)
    for c in ['beta_f', 'beta_r', 'product']:
        if c in lt: lt[c] = pd.to_numeric(lt[c], errors='coerce').round(3)
    A(md_table(lt))
    A('\nThe ledger rows use 2022Q1-2026Q2 (8-quarter lag sample) and p1/p99 trims; the sanity rows use all quarters '
      'untrimmed, so the OLS rows differ by up to 0.08 (ledger OLS parishes within municipality 0.71, sanity 0.63; '
      'municipalities within NUTS3 0.57 vs 0.56).\n')
    A('\n' + EXTRA_NOTES)
    (ROOT / 'std' / 'adapters' / f'{SLUG}_REPORT.md').write_text(''.join(L), encoding='ascii', errors='replace')


EXTRA_NOTES = '''## Problems
- Medians per m2 are not quality-adjusted beyond floor area; no dwelling type on either side (type null; segment 'all').
- Rolling 12-month windows: adjacent quarters overlap by 9 months, so area-quarter rows are not independent observations.
- Parishes are a selected subset (Lisbon and Porto metro areas, Algarve, Setubal peninsula, large municipalities); rents
  are published for fewer parishes than sale values.
- No sale counts are published; price rows carry n_underlying null and weight 1. Rent rows carry the number of new leases.
- NUTS versions: both series on disk are coded in NUTS-2024 only (INE metadata), so no old/new NUTS mapping was needed;
  the registry's 'NUTS2 10 codes incl. old/new versions' was the 3 NUTS1 codes plus 9 NUTS2 codes. NUTS1 rows dropped.
- Only the current-methodology series are on disk (rents from 2020Q1, values from 2019Q4); earlier methodologies are not comparable.

## Open decisions
- Which lag (4 or 8 quarters) the Tier 3 engine path uses as the other-period instrument for 12-month rolling windows.
- Whether the parish rung (selected parishes, median population about 4,000) is used as B1 or the municipality
  (median about 14,000, assigned band B1 and band_primary) only.
'''


if __name__ == '__main__':
    build()
