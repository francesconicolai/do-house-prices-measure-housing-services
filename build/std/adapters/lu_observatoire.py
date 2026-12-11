# Adapter: lu_observatoire (std/SPEC.md sections 2, 9, 10; area records per scratch AREA_FORMAT of 2026-11-14). Written 14 November 2026.
#
# What it does. Maps the Observatoire de l'Habitat commune tables to area records (one row per commune x period x side x
# segment): asking rents of flats 2009-2025 (calendar years) plus the 12 months July 2025 - June 2026 for flats and houses, and
# deed-registered prices per m2 of existing flats and of off-plan (VEFA) flats 2007-2025 plus the 12 months to 2026Q2. The full
# 2007-2020 price top-up (D:/Housing Data/lu_observatoire_20261114, SOURCE.md) is used. Nothing is pooled, trimmed or merged.
#
# Inputs (read only):
#   D:/Housing Data/worldwide_rent_price_20261113/raw/RP278/loyers-annonces-apparts-2009-2025.xls (one sheet per year)
#   D:/Housing Data/worldwide_rent_price_20261113/raw/RP278/location-appartement-2025-26.xls, location-maison-2025-26.xls
#   D:/Housing Data/worldwide_rent_price_20261113/raw/RP278/prix-moyen-au-metre-carre-enregistre-par-commune-{2021..2025,2026t2}.xls
#   D:/Housing Data/lu_observatoire_20261114/raw/prix-moyen-au-metre-carre-enregistre-par-commune-{2007..2020}.xls
#   std/geo/lu_observatoire_units.parquet (commune codes, pre-merger codes 'pre:<name>' with successor_commune, cantons)
# Definitions:
#   rent: mean advertised monthly rent per m2 x 12 (EUR per m2 per year), statistic 'mean', n = offers; communes with fewer than
#     30 offers are suppressed by the publisher ('*'); also the mean rent per flat x 12 (segment flat_per_dwelling).
#   price: mean registered price per m2 (stock), statistic 'mean', n = deeds; suppressed below 10 sales. Existing flats segment
#     'flat'; VEFA off-plan flats segment 'flat_vefa' (concept_detail says so). Group sales of several flats excluded by the publisher.
#   commune names are matched to std/geo codes with the normalisation of std/geo/_scripts/geo_lu_observatoire.py; pre-merger
#     communes keep their own code and carry x_successor_commune (no merged aggregates are built here).
#   publisher national means ('Moyenne nationale') are kept as area_level 'national' rows (n = national total).
# Output: D:/Housing Analysis/STD_20261114/records/lu_observatoire.parquet, _meta.json; std/adapters/lu_observatoire_REPORT.md.
# Run from the project root: py std/adapters/lu_observatoire.py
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
import re, unicodedata
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'std'))
try:
    import common
except Exception:
    common = None

SLUG = 'lu_observatoire'
ADAPTER_VERSION = '1.0 (2026-11-14)'
ISO3, CURRENCY = 'LUX', 'EUR'
GEO_LEVELS = ['commune', 'canton', 'national']
RP = Path('D:/Housing Data/worldwide_rent_price_20261113/raw/RP278')
TOP = Path('D:/Housing Data/lu_observatoire_20261114/raw')
RENT_FILE = RP / 'loyers-annonces-apparts-2009-2025.xls'
RENT12 = {'flat': RP / 'location-appartement-2025-26.xls', 'house': RP / 'location-maison-2025-26.xls'}
PRICE_FILES = {str(y): TOP / f'prix-moyen-au-metre-carre-enregistre-par-commune-{y}.xls' for y in range(2007, 2021)}
PRICE_FILES.update({str(y): RP / f'prix-moyen-au-metre-carre-enregistre-par-commune-{y}.xls' for y in range(2021, 2026)})
PRICE_FILES['2026Q2'] = RP / 'prix-moyen-au-metre-carre-enregistre-par-commune-2026t2.xls'
UNITS = ROOT / 'std' / 'geo' / 'lu_observatoire_units.parquet'
JUNK = 'Total|Source|retrouver|Moyenne'


def norm(s):
    s = unicodedata.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z]', '', s)


def canon(n):
    """name key as in std/geo/_scripts/geo_lu_observatoire.py"""
    k = norm(n)
    if k.startswith('luxembourg'): k = 'luxembourg'
    return {'erpeldange': 'erpeldangesursure', 'redange': 'redangeattert', 'redangesurattert': 'redangeattert',
            'grosbuswal': 'groussbuswal'}.get(k, k)


def num(v):
    try: return float(v)
    except (TypeError, ValueError): return np.nan


def code_map():
    U = pd.read_parquet(UNITS)
    c = U[U.level == 'commune'].copy()
    nm = c.unit_name.astype(str).str.replace(r' \(pre-merger\)$', '', regex=True)
    m = {canon(n): code for code, n in zip(c.unit_code, nm)}
    return m, dict(zip(c.unit_code, c.successor_commune)), dict(zip(c.unit_code, c.parent_canton))


def read_block(s, col0, ncol, names):
    hdr = s.index[s.iloc[:, col0].astype(str).str.strip() == 'Commune'][0]
    b = s.iloc[hdr + 1:, col0:col0 + ncol].copy(); b.columns = names
    b = b[b.commune.notna()]
    nat = b[b.commune.astype(str).str.contains('Moyenne nationale')]
    tot = b[b.commune.astype(str).str.contains('Total')]
    b = b[~b.commune.astype(str).str.contains(JUNK)]
    b = b[pd.to_numeric(b[names[1]], errors='coerce').notna()]
    return b, nat, tot


LISTN = {}    # (side, segment, period) -> {code: count listed (published or suppressed)}
LISTED = {}   # (side, file segment, period) -> std/geo codes of every commune listed in that table (published or suppressed)


def successor_aggregates(df, succ):
    """SPEC 11.9: aggregate pre-merger communes to their successor at current boundaries.
    A table (side x file x period) is pre-merger for successor S when any pre-merger component of S is listed in it
    (published or suppressed). In such a table the components are every listed pre-merger code of S plus S's own code if
    listed (an absorbing commune that kept its code, e.g. Clervaux, Schengen, Wiltz, Esch-sur-Sure, or a merged commune
    listed for part of the year beside its components, e.g. Bous-Waldbredimus 2023). The successor row is the count-weighted
    mean of the published per m2 (or per flat) means of all published components (weights = offers for rents, sales for
    prices; counts summed). Components keep their rows with area_level 'commune_pre_merger', x_row_role
    'pre_merger_component'. An aggregate is complete (x_agg_complete) only if every listed component is published; incomplete
    aggregates are kept with x_main False."""
    comps = {}
    for c, s in succ.items():
        if isinstance(s, str) and s: comps.setdefault(s, []).append(c)
    df = df.copy()
    df['x_aggregated'] = False; df['x_agg_complete'] = None; df['x_agg_count_coverage'] = np.nan; df['x_agg_components'] = None
    new, n_tables, n_inc = [], 0, 0
    for S, pre in comps.items():
        for (side, fseg, per), lst in LISTED.items():
            pre_l = [c for c in pre if c in lst]
            if not pre_l: continue
            members = pre_l + ([S] if S in lst else [])
            segs = [g for g in df.loc[(df.side == side) & (df.period == per), 'segment'].unique() if g.split('_')[0] == fseg.split('_')[0]]
            for seg in segs:
                m = (df.side == side) & (df.period == per) & (df.segment == seg) & df.object_id.isin(members) & (df.area_level == 'commune')
                if not m.any(): continue
                g = df[m]
                df.loc[m, 'area_level'] = 'commune_pre_merger'
                w = g.n_underlying.astype(float)
                r = g.iloc[0].to_dict()
                complete = set(g.object_id) == set(members)
                ln = LISTN.get((side, seg, per), {})
                tot_n = np.nansum([ln.get(c, np.nan) for c in members])
                cov = float(w.sum() / tot_n) if tot_n > 0 else np.nan
                r.update(object_id=S, area_level='commune', value_nominal=float((w * g.value_nominal).sum() / w.sum()),
                         n_underlying=float(w.sum()), x_name='successor aggregate of ' + '+'.join(sorted(g.x_name.astype(str))),
                         x_successor_commune=None, x_pre_merger=False, x_aggregated=True, x_agg_complete=complete, x_agg_count_coverage=cov,
                         x_agg_components='+'.join(members), geo_commune=S, geo_canton=df.loc[m, 'geo_canton'].dropna().iloc[0])
                new.append(r); n_tables += 1; n_inc += (not complete)
    df.loc[df.area_level == 'commune_pre_merger', 'geo_commune'] = df.loc[df.area_level == 'commune_pre_merger', 'object_id']
    out = pd.concat([df, pd.DataFrame(new)], ignore_index=True)
    info = dict(successor_rows=len(new), incomplete=int(n_inc),
                component_rows=int((out.area_level == 'commune_pre_merger').sum()))
    return out, info


def spec11_roles(df):
    df = df.copy()
    df['x_row_role'] = 'main'
    df['concept_detail'] = df.concept_detail.astype(str)
    comp = df.area_level == 'commune_pre_merger'
    inc = df.x_aggregated.fillna(False).astype(bool) & ~(pd.to_numeric(df.x_agg_count_coverage, errors='coerce') >= 0.90)
    q = df.period_kind == '12m_to_quarter'
    vefa = df.segment == 'flat_vefa'
    pdw = df.unit_of_measure == 'per_dwelling'
    df.loc[pdw, 'x_row_role'] = 'per_dwelling_alt'
    df.loc[vefa, 'x_row_role'] = 'other'
    df.loc[vefa, 'concept_detail'] += '; other: alternative price measure (off-plan), not main'
    df.loc[q, 'x_row_role'] = 'other'
    df.loc[q, 'concept_detail'] += '; other: 12-month window July 2025 - June 2026 overlaps calendar 2025, not main'
    df.loc[inc, 'x_row_role'] = 'other'
    df.loc[inc, 'concept_detail'] += '; other: successor aggregate with count coverage below 0.90 (SPEC 11.14), not main'
    df.loc[comp, 'x_row_role'] = 'pre_merger_component'
    df['x_main'] = df.x_row_role == 'main'
    df['period_block'] = 'all'
    df['x_lag_quarters'] = 4
    return df


def build():
    t0 = time.time()
    cmap, succ, cant = code_map()
    rows, dropped = [], {}
    def add_drop(k, n): dropped[k] = dropped.get(k, 0) + int(n)
    # ---- rents: calendar years 2009-2025, and 12 months July 2025 - June 2026 (period 2026Q2)
    sheets = [(yr, s, 'year', 'flat') for yr, s in pd.read_excel(RENT_FILE, sheet_name=None, header=None).items()]
    for seg, f in RENT12.items():
        sheets.append(('2026Q2', pd.read_excel(f, header=None), '12m_to_quarter', seg))
    for per, s, pk, seg in sheets:
        b, nat, tot = read_block(s, 2, 4, ['commune', 'n', 'rent', 'rent_m2'])
        LISTED[('rent', seg, per)] = {cmap.get(canon(c)) for c in b.commune.astype(str).str.strip()}
        for sg in [seg, seg + '_per_dwelling']:
            LISTN[('rent', sg, per)] = {cmap.get(canon(c)): num(n) for c, n in zip(b.commune.astype(str).str.strip(), b.n)}
        for c in ['n', 'rent', 'rent_m2']: b[c] = b[c].map(num)
        add_drop(f'rent {seg}: commune rows suppressed by the publisher (<30 offers)', b.rent_m2.isna().sum())
        b = b[b.rent_m2 > 0]
        ntot = num(tot.iloc[0, 1]) if len(tot) else np.nan
        if len(nat):
            nn = nat.iloc[0]
            b = pd.concat([b, pd.DataFrame([dict(commune='__national__', n=ntot, rent=num(nn.iloc[2]), rent_m2=num(nn.iloc[3]))])])
        for _, r in b.iterrows():
            for useg, val, uom in [(seg, r.rent_m2, 'per_m2'), (seg + '_per_dwelling', r.rent, 'per_dwelling')]:
                rows.append(dict(commune=str(r.commune).strip(), side='rent', concept='asking', segment=useg, type=seg,
                                 concept_detail=f"mean advertised rent of {seg} listings (Observatoire de l'Habitat)",
                                 source='observatoire_annonces', period=per, period_kind=pk, statistic='mean',
                                 unit_of_measure=uom, value_nominal=val * 12, n_underlying=r.n, n_kind='listings',
                                 quality_adjustment='per_m2' if uom == 'per_m2' else 'none'))
    # ---- prices: 2007-2025 calendar years and 12 months July 2025 - June 2026
    for per, f in PRICE_FILES.items():
        s = pd.read_excel(f, header=None)
        b, nat, tot = read_block(s, 1, 7, ['commune', 'n_sale', 'pm2', 'rng', 'n_vefa', 'vefa_m2', 'rng2'])
        LISTED[('price', 'flat', per)] = {cmap.get(canon(c)) for c in b.commune.astype(str).str.strip()}
        LISTN[('price', 'flat', per)] = {cmap.get(canon(c)): num(n) for c, n in zip(b.commune.astype(str).str.strip(), b.n_sale)}
        LISTN[('price', 'flat_vefa', per)] = {cmap.get(canon(c)): num(n) for c, n in zip(b.commune.astype(str).str.strip(), b.n_vefa)}
        for c in ['n_sale', 'pm2', 'n_vefa', 'vefa_m2']: b[c] = b[c].map(num)
        pk = '12m_to_quarter' if 'Q' in per else 'year'
        if len(nat):
            nn = nat.iloc[0]
            nt = tot.iloc[0] if len(tot) else None
            b = pd.concat([b, pd.DataFrame([dict(commune='__national__', n_sale=num(nt.iloc[1]) if nt is not None else np.nan,
                                                 pm2=num(nn.iloc[2]), n_vefa=num(nt.iloc[4]) if nt is not None else np.nan,
                                                 vefa_m2=num(nn.iloc[5]))])])
        for seg, vc, nc, det in [('flat', 'pm2', 'n_sale', 'deed-registered sales of existing flats, mean price per m2'),
                                 ('flat_vefa', 'vefa_m2', 'n_vefa', 'deed-registered off-plan (VEFA) flat sales, mean price per m2')]:
            add_drop(f'price {seg}: commune rows suppressed by the publisher (<10 sales)', (b[vc].isna() & (b.commune != '__national__')).sum())
            for _, r in b[b[vc] > 0].iterrows():
                rows.append(dict(commune=str(r.commune).strip(), side='price', concept='transaction', segment=seg, type='flat',
                                 concept_detail=det, source='observatoire_prix_enregistres', period=per, period_kind=pk,
                                 statistic='mean', unit_of_measure='per_m2', value_nominal=r[vc], n_underlying=r[nc],
                                 n_kind='sales', quality_adjustment='per_m2'))
    df = pd.DataFrame(rows)
    df['object_id'] = [('LU' if c == '__national__' else cmap.get(canon(c))) for c in df.commune]
    unm = sorted(df.loc[df.object_id.isna(), 'commune'].unique())
    add_drop(f'commune name not matched to std/geo: {unm}', df.object_id.isna().sum())
    df = df[df.object_id.notna()].copy()
    df['area_level'] = np.where(df.object_id == 'LU', 'national', 'commune')
    df['geo_commune'] = np.where(df.area_level == 'commune', df.object_id, None)
    df['geo_canton'] = df.object_id.map(cant)
    df['geo_national'] = 'LU'
    df['x_name'] = df.commune
    df['x_successor_commune'] = df.object_id.map(succ)
    df['x_pre_merger'] = df.object_id.astype(str).str.startswith('pre:')
    df = df.drop(columns='commune')
    df, agg_info = successor_aggregates(df, succ)
    df = spec11_roles(df)
    cfg = common.load_config(SLUG) if common else {}
    df, info = finalize(df, common, cfg, 'canton')
    df, v = spec11_finish(df, cfg)
    info['validation'] = v
    sources = {str(p): dict(sha256=sha256(p), bytes=p.stat().st_size) for p in [RENT_FILE, *RENT12.values(), *PRICE_FILES.values(), UNITS]}
    path, meta = write_outputs(df, info, sources, dropped, {'run_seconds': round(time.time() - t0, 1), 'successor_aggregation': agg_info})
    report(df, info, meta, dropped, agg_info)
    print('wrote', path, len(df))
    return path


def report(df, info, meta, dropped, agg_info):
    L = [f'# Adapter report: {SLUG} (area records, adapter {ADAPTER_VERSION})\n',
         "Observatoire de l'Habitat commune tables (data.public.lu, CC0): asking rents of flats 2009-2025 and the 12 months July 2025 - June 2026 (flats and houses); deed-registered prices per m2 of existing and off-plan (VEFA) flats 2007-2025 and the 12 months to 2026Q2 (2007-2020 from the 2026-11-14 top-up). Record format: scratch AREA_FORMAT (2026-11-14), one row per commune x period x side x segment. Description only, not a result.\n",
         '## Sources (sha256)\n',
         md_table(pd.DataFrame([dict(file=k.replace('D:/Housing Data/', '').replace('D:\\Housing Data\\', ''), bytes=v['bytes'], sha256=v['sha256']) for k, v in meta['sources'].items()])),
         f'\nRecords: {len(df):,} rows; records sha256 {meta["records_sha256"]}.\n',
         '## Rows by side, concept, segment, level\n']
    g = df.groupby(['side', 'concept', 'segment', 'area_level', 'period_kind']).agg(rows=('obs_id', 'size'), areas=('object_id', 'nunique'), first=('period', 'min'), last=('period', 'max')).reset_index()
    L.append(md_table(g))
    L.append('\n## Area x period cells by level (both sides = any rent and any price row in the same commune-period)\n')
    L.append(md_table(cells_by_level(df)))
    m = df[(df.area_level == 'commune')]
    r = m[(m.side == 'rent') & (m.segment == 'flat') & (m.period_kind == 'year')][['object_id', 'period']]
    p = m[(m.side == 'price') & (m.segment == 'flat') & (m.period_kind == 'year')][['object_id', 'period']]
    both = r.merge(p)
    by = both.groupby('period').size()
    L.append('\nCommune-years with both a flat asking rent per m2 and an existing-flat price per m2, by year: ' +
             ', '.join(f'{k} {v}' for k, v in by.items()) + f'. Total 2009-2025: {len(both)} commune-years ({both.object_id.nunique()} communes). '
             f'2021-2025 only: {int(by[by.index >= "2021"].sum())} (the earlier ledger used 2021-2025, N 83-127 after trims and lags).\n')
    pre = df[df.x_pre_merger.fillna(False).astype(bool)]
    L.append(f'\nPre-merger communes: {pre.object_id.nunique()} codes, {len(pre)} rows (periods {pre.period.min()}-{pre.period.max()}); each carries x_successor_commune and its rows are area_level commune_pre_merger; successor aggregates are in the SPEC 11 section.\n')
    L.append('\n## Dropped rows by reason\n')
    L.append(md_table(pd.DataFrame([dict(reason=k, rows=v) for k, v in dropped.items()] + [dict(reason='exact duplicates (SPEC 10.7)', rows=info.get('exact_duplicates_dropped', 0))])))
    L.append('\n## Instruments\n- Split halves: not possible (published commune means only).\n- Other-period lags of the same commune: yes on both sides (prices 2007-2026Q2, rents 2009-2026Q2). Listings may span the turn of the year, so adjacent-year rent lags share noise; two-year lags are safer.\n- Alternative price measure: VEFA off-plan price per m2 in the same commune-year (different deeds and buildings).\n')
    L.append('\n## Sanity slope (descriptive OLS, not a result)\nln asking rent per m2 of flats on ln existing-flat price per m2, commune x calendar year, unweighted, untrimmed, no instrument.\n')
    rm = (df.side == 'rent') & (df.segment == 'flat') & (df.period_kind == 'year')
    pm = (df.side == 'price') & (df.segment == 'flat') & (df.period_kind == 'year')
    s = pd.DataFrame(sanity_slope(df, 'commune', 'geo_canton', rm, pm)).assign(sample='2009-2025')
    d2 = df[df.period >= '2021']
    s2 = pd.DataFrame(sanity_slope(d2, 'commune', 'geo_canton', rm[d2.index], pm[d2.index])).assign(sample='2021-2025')
    L.append(md_table(pd.concat([s, s2])))
    ext = ("Changes: SPEC 11 fields added (x_main, x_row_role, period_block, flag_mixed_segment, x_pair_segment, flag_exclude_summary, tlag_*, x_lag_quarters = 4). "
           f"Pre-merger communes aggregated to successors (11.9): {agg_info['successor_rows']} successor rows built from {agg_info['component_rows']} component rows "
           f"({agg_info['incomplete']} incomplete because a listed component was suppressed; kept with x_main False). A table is pre-merger for a successor when any of its components is listed in it (published or suppressed); "
           "then every listed component, including the successor's own code if listed (absorbing communes that kept their code, or a merged commune listed for part of a year beside its components, e.g. Bous-Waldbredimus 2023), "
           "is combined by the count-weighted mean of the published means (offers for rents, sales for prices), counts summed. Components keep their rows (area_level commune_pre_merger, x_row_role pre_merger_component, x_main False). "
           "x_main rules: rent segment flat per m2 and price segment flat (existing flats) per m2, calendar years, current-boundary communes and national rows. Not main: per-flat rents (per_dwelling_alt), VEFA prices (other: alternative price measure), "
           "the July 2025 - June 2026 window rows incl. house rents (other: overlaps 2025), successor aggregates with count coverage below 0.90 (other; SPEC 11.14). No time halves (tlag null), no random halves.\n")
    A = df[df.x_aggregated.fillna(False).astype(bool)]
    ext += (f"\nSuccessor aggregates by count coverage (published component counts / listed component counts, suppressed cells keep their counts): "
            f"complete {int((A.x_agg_complete == True).sum())} of {len(A)}; coverage >= 0.9: {int((A.x_agg_count_coverage >= 0.9).sum())}; >= 0.8: {int((A.x_agg_count_coverage >= 0.8).sum())}; "
            f"median coverage {A.x_agg_count_coverage.median():.3f}. SPEC 11.14 (rebuild 2026-11-14): aggregates are x_main when count coverage >= 0.90; the others stay non-main (role other).\n"
            f"\n### SPEC 11.13-11.15 (rebuild 2026-11-14)\nSPEC 11.14 applied: successor aggregates with x_agg_count_coverage >= 0.90 are x_main ({int((A.x_agg_count_coverage >= 0.9).sum())} of {len(A)}); the coverage column is kept. 11.13 and 11.15 do not apply (both sides typed flats; no second measure of a side is published).\n")
    L.append(s11_section(df, ext))
    M = df[df.x_main]
    rm = (M.side == 'rent'); pm = (M.side == 'price')
    L.append('\nSanity slope on x_main rows only (descriptive OLS, untrimmed, no instrument; current boundaries):\n')
    L.append(md_table(pd.DataFrame(sanity_slope(M, 'commune', 'geo_canton', rm, pm))))
    by = M[M.area_level == 'commune'].groupby(['object_id', 'period']).side.nunique()
    by = by[by == 2].groupby(level='period').size()
    L.append('\nx_main commune-years with both sides by year: ' + ', '.join(f'{k} {v}' for k, v in by.items()) + f'; total {int(by.sum())}.\n')
    L.append('\n## Existing ledger (results/ledger/lu_observatoire.csv, top rows by reliability)\n')
    L.append(md_table(ledger_top(SLUG)))
    L.append('\nThe ledger rows use 2021-2025 only, p1/p99 trims and previous-year IV; the sanity OLS above uses all commune-years without instruments, so the two are not the same estimator.\n')
    L.append('\n## Problems\n- Suppression (30 offers, 10 sales) leaves fewer than half the communes with both sides each year; the panel is unbalanced and selected toward larger communes.\n- Commune mergers 2011-2023 (116 to 100 communes): aggregated to current boundaries (SPEC 11.9, conformance section); successor aggregates are means of published component means, and a suppressed component makes an aggregate incomplete.\n- Prices per m2 only; house rents only for the 12 months to 2026Q2; no house prices.\n- The July 2025 - June 2026 windows (period 2026Q2) overlap calendar 2025.\n- value_real null (no std/cpi/LUX.csv).\n')
    L.append('\n## Open decisions\n- Settled by SPEC 11.14 (coverage threshold 0.90).\n- Whether VEFA prices enter only as an alternative instrument or also as a separate price row.\n')
    (ROOT / 'std' / 'adapters' / f'{SLUG}_REPORT.md').write_text('\n'.join(L), encoding='ascii', errors='replace')


if __name__ == '__main__':
    build()
