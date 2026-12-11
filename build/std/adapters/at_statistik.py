# Adapter: at_statistik (std/SPEC.md sections 2, 9, 10; area records per scratch AREA_FORMAT of 2026-11-14). Written 14 November 2026.
#
# What it does. Maps Statistik Austria tables to area records (one row per area x year x side x source x segment):
#   rent: Mikrozensus mean net rent (excluding running costs) per m2 of main tenancies x 12, by province and Austria,
#     2005-2025 (Tabelle 3; series break 2021), and by tenure (municipal, cooperative, other main tenancies) 2015-2025
#     (Tabellenband 2025, Tab. 1.24). Concept tenant_reported (household-reported paid rents, regulated stock included).
#   price: median transaction price per m2 of living area (purchase deeds) of flats and houses by province, district and
#     selected municipalities 2015-2025; building-plot prices per m2 as source 'land' (segment land_plot, type other).
# The code that parsed these tables before is intl/europe_area/ea_misc.py (Austria block; the SOURCE.md name ea_austria.py
# does not exist). Nothing is pooled, trimmed or instrumented here.
# Inputs (read only):
#   D:/Housing Data/at_mikrozensus/raw/ergebnisse_im_ueberblick_wohnkosten_Mikrozensus.ods (Tabelle_3)
#   D:/Housing Data/at_mikrozensus/raw/Tabellenband_2025.ods (Tab1_24)
#   D:/Housing Data/worldwide_rent_price_20261113/raw/RP233/SpecialEvaluation.ods
#   std/geo/at_statistik_units.parquet
# Output: D:/Housing Analysis/STD_20261114/records/at_statistik.parquet, _meta.json; std/adapters/at_statistik_REPORT.md.
# Run from the project root: py std/adapters/at_statistik.py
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

SLUG = 'at_statistik'
ADAPTER_VERSION = '1.0 (2026-11-14)'
ISO3, CURRENCY = 'AUT', 'EUR'
GEO_LEVELS = ['municipality', 'district', 'province', 'national']
MZ = Path('D:/Housing Data/at_mikrozensus/raw/ergebnisse_im_ueberblick_wohnkosten_Mikrozensus.ods')
TB = Path('D:/Housing Data/at_mikrozensus/raw/Tabellenband_2025.ods')
SE = Path('D:/Housing Data/worldwide_rent_price_20261113/raw/RP233/SpecialEvaluation.ods')
UNITS = ROOT / 'std' / 'geo' / 'at_statistik_units.parquet'
PROV_ORDER = ['AT', '1', '2', '3', '4', '5', '6', '7', '8', '9']   # column order of the Mikrozensus tables
PROV_EN = {'Austria': 'AT', 'Burgenland': '1', 'Carinthia': '2', 'Lower Austria': '3', 'Upper Austria': '4', 'Salzburg': '5',
           'Styria': '6', 'Tyrol': '7', 'Vorarlberg': '8', 'Vienna': '9'}
TENURE = {'Gemeindewohnung': ('municipal', 'municipal (Gemeinde) main tenancies', True),
          'Genossenschaftswohnung': ('cooperative', 'limited-profit cooperative (Genossenschaft) main tenancies', True),
          'andere Hauptmiete': ('other_main_tenancy', 'other main tenancies (private and other landlords; includes MRG-regulated old stock)', False)}


def code(v):
    s = str(v).strip()
    return s[:-2] if s.endswith('.0') else s


def year_of(v):
    return int(str(v).strip()[:4])


def rents_t3():
    v = pd.read_excel(MZ, sheet_name='Tabelle_3', header=None, engine='odf')
    lab = v.iloc[:, 1].astype(str)
    i_n = v.index[lab.str.startswith('Anzahl der Hauptmietwohnungen')][0]
    i_r = v.index[lab.str.startswith('Miete ohne Betriebskosten pro m2')][0]
    out = []
    for k in range(1, 22):
        rr, nn = v.iloc[i_r + k], v.iloc[i_n + k]
        if pd.isna(rr.iloc[0]): continue
        yr = year_of(rr.iloc[0])
        for j, pc in enumerate(PROV_ORDER):
            out.append(dict(object_id=pc, period=str(yr), value=pd.to_numeric(rr.iloc[j + 1], errors='coerce'),
                            n=pd.to_numeric(nn.iloc[j + 1], errors='coerce') * 1000, segment='all_main_tenancies',
                            source='mikrozensus_t3', flag_social=False,
                            concept_detail='Mikrozensus net rent (excl. running costs) per m2, all main tenancies incl. regulated municipal and cooperative stock' +
                                           ('; series break 2021 (survey redesign)' if yr >= 2021 else '')))
    return pd.DataFrame(out)


def rents_tenure():
    v = pd.read_excel(TB, sheet_name='Tab1_24', header=None, engine='odf')
    lab = v.iloc[:, 1].astype(str)
    i_r = v.index[lab.str.startswith('Miete ohne Betriebskosten pro Quadratmeter')][0]
    i_n = v.index[lab.str.startswith('Hauptmietwohnungen mit g')][0]
    def block(i0, i1):
        out, yr = [], None
        for i in range(i0 + 1, i1):
            a, b = v.iloc[i, 0], v.iloc[i, 1]
            if pd.isna(a) and not pd.isna(b) and str(b).strip()[:4].isdigit():
                yr = int(str(b).strip()[:4]); continue
            if isinstance(a, str) and yr:
                for j, pc in enumerate(PROV_ORDER):
                    out.append(dict(ten=a.strip(), period=str(yr), object_id=pc, x=pd.to_numeric(v.iloc[i, j + 1], errors='coerce')))
        return pd.DataFrame(out)
    nxt = v.index[lab.str.startswith('Betriebskosten pro Wohnung')][0]
    R = block(i_r, nxt)
    N = block(i_n, len(v) - 1).rename(columns={'x': 'n'})
    D = R.merge(N, on=['ten', 'period', 'object_id'], how='left')
    D['n'] = D.n * 1000
    return D


def prices():
    x = pd.read_excel(SE, sheet_name=None, header=None, engine='odf')
    out = []
    # provinces: four blocks
    v = x['Federal_Provinces']
    c0 = v.iloc[:, 0].astype(str)
    for title, seg, typ, src in [('Average house prices per province', 'house', 'house', 'special_evaluation'),
                                 ('Average apartment prices per province', 'flat', 'flat', 'special_evaluation'),
                                 ('Average building plot prices per province in 2015-2025, without', 'land_plot_excl_public', 'other', 'land'),
                                 ('Average building plot prices per province in 2015-2025', 'land_plot', 'other', 'land')]:
        cand = v.index[c0.str.startswith(title)]
        i = cand[0] if 'without' in title else [k for k in cand if 'without' not in c0[k]][0]
        yrs = [year_of(y) for y in v.iloc[i + 2, 1:12]]
        for k in range(i + 3, i + 13):
            pc = PROV_EN.get(str(v.iloc[k, 0]).strip())
            if pc is None: continue
            for j, yr in enumerate(yrs):
                out.append(dict(area_level='province' if pc != 'AT' else 'national', object_id=pc, period=str(yr), segment=seg, type=typ,
                                source=src, value=pd.to_numeric(v.iloc[k, j + 1], errors='coerce')))
    # districts and municipalities
    for sheet, lvl, seg, typ, src in [('Apartment_Prices', 'district', 'flat', 'flat', 'special_evaluation'),
                                      ('House_Prices', 'district', 'house', 'house', 'special_evaluation'),
                                      ('Building_Plots', 'district', 'land_plot', 'other', 'land'),
                                      ('Apartment_Prices_municipalities', 'municipality', 'flat', 'flat', 'special_evaluation'),
                                      ('House_Prices_municipalities', 'municipality', 'house', 'house', 'special_evaluation')]:
        v = x[sheet]
        yrs = [year_of(y) for y in v.iloc[1, 2:13]]
        for k in range(2, len(v)):
            cd = code(v.iloc[k, 0])
            if not cd.isdigit(): continue
            for j, yr in enumerate(yrs):
                out.append(dict(area_level=lvl, object_id=cd, period=str(yr), segment=seg, type=typ, source=src,
                                value=pd.to_numeric(v.iloc[k, j + 2], errors='coerce'), x_name=str(v.iloc[k, 1])))
    return pd.DataFrame(out)


MULTI_SHARE_NOTE = ('Tabellenband 2025 Tab. 1.3a/1.3b (national, 2025): 1,685.5 thousand main tenancies in buildings with 3+ dwellings '
                    'against 114.9 thousand in buildings with 1-2 dwellings (94 percent in multi-dwelling buildings); for other main tenancies '
                    'at least 86 percent (733.6 thousand in 3+ buildings; at most 114.9 thousand in 1-2 dwelling buildings)')


def spec11_roles(df):
    """SPEC 11.4, 11.5, 11.10 for Austria."""
    df = df.copy()
    df['concept_detail'] = df.concept_detail.astype(str)
    df['x_row_role'] = 'other'
    r = df.side == 'rent'
    oth = r & (df.segment == 'other_main_tenancy')
    soc = r & df.segment.isin(['municipal', 'cooperative'])
    allt = r & (df.segment == 'all_main_tenancies')
    df.loc[oth, 'x_row_role'] = 'dominant_type_pair'
    df.loc[oth, 'x_pair_segment'] = 'flat'
    df.loc[oth, 'concept_detail'] += ('; market-tenancy rent (SPEC 11.5) without dwelling type; SPEC 11.13: no type-pooled price is published in RP233 '
                                      '(only flats, houses, building plots), so it pairs with flat prices (dominant type) as a flagged row, never main; ' + MULTI_SHARE_NOTE)
    df.loc[soc, 'x_row_role'] = 'flagged_social'
    df.loc[allt, 'concept_detail'] += '; other: all main tenancies incl. municipal and cooperative (pre-SPEC-11 main row), not main'
    df.loc[r, 'period_block'] = np.where(df.loc[r, 'period'].astype(int) >= 2021, 'mz_2021on', 'mz_pre2021')
    p = df.side == 'price'
    fl = p & (df.source == 'special_evaluation') & (df.segment == 'flat')
    ho = p & (df.source == 'special_evaluation') & (df.segment == 'house')
    land = p & (df.source == 'land')
    df.loc[fl, 'x_row_role'] = 'main'
    df.loc[ho, 'x_row_role'] = 'mixed_segment'
    df.loc[ho, 'flag_mixed_segment'] = True
    df.loc[ho, 'x_pair_segment'] = 'other_main_tenancy'
    df.loc[ho, 'concept_detail'] += '; mixed segment: no house rents exist, so house prices pair only with all-type main-tenancy rents (SPEC 11.4 flagged row)'
    df.loc[land, 'concept_detail'] += '; other: land, not dwellings'
    df.loc[p, 'period_block'] = 'all'
    df['x_main'] = df.x_row_role == 'main'
    df['x_lag_quarters'] = 4
    return df


def build():
    t0 = time.time()
    dropped = {}
    U = pd.read_parquet(UNITS)
    par_d = dict(zip(U.unit_code, U.parent_district)); par_p = dict(zip(U.unit_code, U.parent_province))
    R = rents_t3()
    R['area_level'] = np.where(R.object_id == 'AT', 'national', 'province')
    T = rents_tenure()
    tot = T[T.ten.str.startswith('Hauptmietwohnungen')]
    chk = tot.merge(R[['object_id', 'period', 'value']], on=['object_id', 'period'])
    max_diff = float((chk.x - chk.value).abs().max()) if len(chk) else np.nan
    T = T[T.ten.isin(TENURE)].copy()
    dropped['Tab1_24 tenure cells not published ((X) or blank)'] = int(T.x.isna().sum())
    T['segment'] = T.ten.map(lambda t: TENURE[t][0])
    T['concept_detail'] = T.apply(lambda r: 'Mikrozensus net rent per m2, ' + TENURE[r.ten][1] + ('; series break 2021' if int(r.period) >= 2021 else ''), axis=1)
    T['flag_social'] = T.ten.map(lambda t: TENURE[t][2])
    T = T.rename(columns={'x': 'value'}).drop(columns='ten')
    T['source'] = 'mikrozensus_tab1_24'
    T['area_level'] = np.where(T.object_id == 'AT', 'national', 'province')
    rent = pd.concat([R, T], ignore_index=True)
    rent['side'] = 'rent'; rent['concept'] = 'tenant_reported'; rent['type'] = None
    rent['statistic'] = 'mean'; rent['unit_of_measure'] = 'per_m2'; rent['n_kind'] = 'survey_dwellings'
    rent['quality_adjustment'] = 'per_m2'; rent['period_kind'] = 'survey_year'
    rent['value_nominal'] = rent.value * 12
    rent['n_underlying'] = rent.n
    rent['x_series_break'] = rent.period.astype(int) >= 2021
    rent['x_n_is_weighted_population'] = True
    P = prices()
    dropped['price cells not published (<10 observations or blank)'] = int(P.value.isna().sum())
    P['side'] = 'price'; P['concept'] = 'transaction'; P['statistic'] = 'median'; P['unit_of_measure'] = 'per_m2'
    P['n_kind'] = 'sales'; P['n_underlying'] = np.nan; P['quality_adjustment'] = 'per_m2'; P['period_kind'] = 'year'
    P['value_nominal'] = P.value
    P['concept_detail'] = np.where(P.source == 'land', 'median transaction price per m2 of building plots (land, not dwellings)',
                                   'median transaction price per m2 of living area (purchase deeds, Statistik Austria special evaluation)')
    P.loc[P.segment == 'land_plot_excl_public', 'concept_detail'] += '; excluding sales by municipalities and other state entities'
    P['x_series_break'] = False
    df = pd.concat([rent, P], ignore_index=True).drop(columns=['value', 'n'], errors='ignore')
    df['geo_municipality'] = np.where(df.area_level == 'municipality', df.object_id, None)
    df['geo_district'] = np.where(df.area_level == 'district', df.object_id, np.where(df.area_level == 'municipality', df.object_id.map(par_d), None))
    df['geo_province'] = np.where(df.area_level == 'province', df.object_id,
                                  np.where(df.area_level.isin(['district', 'municipality']), df.object_id.map(par_p), None))
    df['geo_national'] = 'AT'
    unm = df[(df.area_level.isin(['district', 'municipality'])) & df.geo_province.isna()]
    dropped['district or municipality code not in std/geo units'] = int(len(unm))
    df = df.drop(unm.index)
    df = spec11_roles(df)
    cfg = common.load_config(SLUG) if common else {}
    df, info = finalize(df, common, cfg, 'province')
    df, v = spec11_finish(df, cfg)
    info['validation'] = v
    sources = {str(p): dict(sha256=sha256(p), bytes=p.stat().st_size) for p in [MZ, TB, SE, UNITS]}
    path, meta = write_outputs(df, info, sources, dropped, {'run_seconds': round(time.time() - t0, 1),
                                                           'check_tab1_24_total_vs_tabelle3_max_abs_diff_eur_m2_month': max_diff})
    report(df, info, meta, dropped, max_diff)
    print('wrote', path, len(df))
    return path


def report(df, info, meta, dropped, max_diff):
    L = [f'# Adapter report: {SLUG} (area records, adapter {ADAPTER_VERSION})\n',
         'Statistik Austria: Mikrozensus net rent per m2 of main tenancies by province (Tabelle 3, 2005-2025; Tabellenband 2025 Tab. 1.24 by tenure 2015-2025) and median transaction prices per m2 of flats, houses and building plots by province, district and selected municipalities (special evaluation, 2015-2025). Record format: scratch AREA_FORMAT (2026-11-14). Description only, not a result.\n',
         '## Sources (sha256)\n',
         md_table(pd.DataFrame([dict(file=k.replace('D:\\Housing Data\\', '').replace('D:/Housing Data/', ''), bytes=v['bytes'], sha256=v['sha256']) for k, v in meta['sources'].items()])),
         f'\nRecords: {len(df):,} rows; records sha256 {meta["records_sha256"]}.\n',
         '## Rows by side, source, segment, level\n']
    g = df.groupby(['side', 'concept', 'source', 'segment', 'area_level']).agg(rows=('obs_id', 'size'), areas=('object_id', 'nunique'), first=('period', 'min'), last=('period', 'max')).reset_index()
    L.append(md_table(g))
    L.append('\n## Area x period cells by level\n')
    L.append(md_table(cells_by_level(df)))
    L.append('\nRents exist only for the 9 provinces (and Austria); district and municipal prices have no rent counterpart.\n')
    L.append(f'\nCheck: Tab. 1.24 total main tenancies against Tabelle 3, 2015-2025, max absolute difference {max_diff:.3f} EUR per m2 per month (same survey, different releases).\n')
    L.append('\n## Tenure split (checked as asked)\nTab. 1.24 of the Tabellenband 2025 gives net rent per m2 by province for municipal (Gemeinde), cooperative (Genossenschaft) and other main tenancies, 2015-2025, with weighted counts. Emitted as segments municipal, cooperative (flag_social True) and other_main_tenancy (flag_social False). other_main_tenancy is the closest to market rents but still includes MRG-regulated old-building tenancies (Richtwert/Kategorie rents); no contract-new split by province is published (Tabelle 4 splits by contract duration nationally, 2025 only, not ingested).\n')
    L.append('\n## Dropped rows by reason\n')
    L.append(md_table(pd.DataFrame([dict(reason=k, rows=v) for k, v in dropped.items()] + [dict(reason='exact duplicates (SPEC 10.7)', rows=info.get('exact_duplicates_dropped', 0))])))
    L.append('\n## Instruments\n- Split halves: not possible (published cells only).\n- Other-period lags of the same province: yes (rents 2005-2025, prices 2015-2025); rent lags share survey dwellings (rotating panel) and the series breaks in 2021.\n- n_underlying for rents is the weighted number of main tenancies (population estimate), not the sample size; no counts for prices (cells need 10 or more sales).\n')
    L.append('\n## Sanity slope (descriptive OLS, not a result)\nln net rent per m2 on ln median price per m2, province x year 2015-2025, unweighted, untrimmed, no instrument; year effects only (9 provinces; no parent level below national).\n')
    out = []
    for rseg in ['all_main_tenancies', 'other_main_tenancy']:
        for pseg in ['flat', 'house']:
            d = df.copy()
            d.loc[(d.side == 'rent') & (d.segment == rseg), 'segment'] = 'm'
            d.loc[(d.side == 'price') & (d.segment == pseg) & (d.source == 'special_evaluation'), 'segment'] = 'm'
            rm = (d.side == 'rent') & (d.segment == 'm'); pm = (d.side == 'price') & (d.segment == 'm')
            for r in sanity_slope(d, 'province', 'geo_national', rm, pm):
                if r['comparison'].startswith('period'):
                    out.append(dict(rent=rseg, price=pseg, **r))
    L.append(md_table(pd.DataFrame(out)))
    ext = ("Changes: SPEC 11 fields added. Main rent (11.5) = other main tenancies (Tab. 1.24, 2015-2025 only; x_main True); all main tenancies (Tabelle 3, the earlier main row) x_main False role other; "
           "municipal and cooperative rows x_main False role flagged_social (flag_social True). Rent rows carry period_block mz_pre2021 / mz_2021on (11.10; no chaining across the 2021 survey redesign). "
           "Prices: flats per m2 x_main True (all levels; only provinces meet rents); house prices x_main False, role mixed_segment, flag_mixed_segment True (no house rents; 11.4 flagged row); land x_main False role other. "
           "Pairing within segment (11.4) is impossible in the strict sense: Mikrozensus rents have no dwelling type. Decision: the main pair is other-main-tenancy rents with flat prices, treated as same-segment (x_pair_segment flat, flag_mixed_segment False) because "
           + MULTI_SHARE_NOTE + ". This is a judgement; the alternative is to treat Austria as having no main pair. Per m2 on both sides (11.7). No halves, no time halves.\n")
    ext += ('\n### SPEC 11.13-11.15 (rebuild 2026-11-14)\nSPEC 11.13 applied: RP233 (SpecialEvaluation and the yearly price files) publishes no type-pooled (all dwellings) price per m2 by province, only flats, houses and building plots (checked sheet by sheet). '
            'So the other-main-tenancy rent x flat price pair is a flagged row: rent rows x_row_role dominant_type_pair (new role value, to be added to std/AREA_FORMAT.md), x_main False, x_pair_segment flat, concept_detail with the share ' + MULTI_SHARE_NOTE + '. '
            'Austria has no main pair: no rent row is x_main; flat prices stay x_main as the price side only.\n')
    L.append(s11_section(df, ext))
    M = df[(df.x_row_role == 'dominant_type_pair') | (df.x_main & (df.side == 'price'))].copy()
    M.loc[M.side == 'rent', 'segment'] = 'flat'
    L.append('\nSanity slope on the flagged dominant_type_pair row (other main tenancies vs flat prices, provinces 2015-2025; descriptive OLS; not a main row):\n')
    L.append(md_table(pd.DataFrame([r for r in sanity_slope(M, 'province', 'geo_national', M.side == 'rent', M.side == 'price') if r['comparison'].startswith('period')])))
    L.append('\n## Existing ledger (results/ledger/at_statistik.csv, top rows by reliability)\n')
    L.append(md_table(ledger_top(SLUG)))
    L.append('\nThe ledger uses own value two years earlier as instrument (2017-2025) with p1/p99 trims; the OLS above is untrimmed 2015-2025, so they differ in estimator.\n')
    L.append('\n## Problems\n- Rents are household-reported paid rents of all main tenancies (largely regulated); concept tenant_reported, not market contract rents (SPEC 10.3: separate rows, never the main market-rent row).\n- Mikrozensus series break in 2021 (x_series_break).\n- Prices are medians without counts; district and municipal prices cannot be matched to rents.\n- Only 9 provinces with rents: any province comparison has 9 clusters.\n- The yearly RP233 files PricesForFlats/LandAreaCategoriesAndHousePrices 2015-2025 hold model price grids by size and construction period (hedonic-type tables); not ingested.\n- value_real null (no std/cpi/AUT.csv).\n')
    L.append('\n## Open decisions\n- Settled by SPEC 11.13: Austria has no main pair (other main tenancies x flat prices is a flagged dominant_type_pair row).\n- Whether to ingest the model price grids (size x construction period) as a hedonic price concept.\n')
    (ROOT / 'std' / 'adapters' / f'{SLUG}_REPORT.md').write_text('\n'.join(L), encoding='ascii', errors='replace')


if __name__ == '__main__':
    build()
