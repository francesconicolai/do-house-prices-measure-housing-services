# Adapter anz_area_nz (std/SPEC.md sections 2, 9, 10): New Zealand, area records (Tier 3).
# OUTPUT LAYOUT: std/AREA_FORMAT.md including the SPEC 11 fields. finish() converts the working columns described below (area_id, statistic detail, segment label, subperiod, derived, flag_small_cell) into the standard columns; the old names survive as x_ columns. spec11() sets x_main, x_row_role and the segment-pairing flags.
#   Rents: MBIE Tenancy Services bond data (CC BY 3.0 NZ), quarterly by SA2 (2018/2019 codes) x dwelling type x bedrooms,
#     1993Q1-2026Q3: D:/Housing Data/worldwide_rent_price_20261113/raw/RP182/detailed-quarterly-tenancy-93-to-19.zip_a965979e and
#     detailed-quarterly-tenancy-q1-2020q3-november-2026.csv_d8ca8e6e. Per cell: bonds lodged (Total Bonds, randomly rounded to
#     base 3), geometric mean weekly rent, median, quartiles, log standard deviation.
#   SA2 -> TA, Auckland local board, region: Stats NZ 2026 concordance (D:/Housing Data/nz_statsnz_geog/sa2_2026_to_ta.csv) plus a
#     name-based bridge for SA2-2018 codes absent from the 2026 list (sa2_2018_names.csv; rule of intl/anz_area/nz_area_v2.py,
#     re-implemented): map to 2026 SA2s with the same name, else the same leading name; keep only when the TA is unique.
#   Prices: MBIE/HUD Property and Sales Statistics, July 2026 extract, sheet 'Sales': 3-month rolling median residential sale
#     price and sales count by TA, Auckland local board, region and nation; only windows ending in a quarter-end month are kept,
#     so windows do not overlap (the window-label check against monthly counts is logged).
# Writes D:/Housing Analysis/STD_20261114/records/anz_area_nz.parquet (+ _meta.json) and std/adapters/anz_area_nz_REPORT.md.
#
# Area record fields as in std/adapters/anz_area_vic.py (header there). Definitions:
# - Rent rows (area_level sa2, derived False): geometric mean weekly rent x 52; ln of a geometric mean is the mean of ln rents,
#   so value_log_mean is exact (statistic 'geometric_mean'); value_nominal = geometric mean x 52; n_underlying = bonds lodged;
#   concept contract_new (bonds lodged at the start of a tenancy; private landlords). Segments dwelling type x bedrooms,
#   including 'ALL' totals; Room and Boarding House segments are type other with x_nonstandard True. Cells without a geometric
#   mean (suppressed, fewer than 5 bonds) are dropped.
# - Derived rent rows (area_level ta, auckland_local_board, region, national; derived True): bond-weighted mean of the SA2 ln
#   geometric means = the exact mean ln rent of the bonds in the area; half_A / half_B = the same computed on two random halves
#   of SA2s (crc32 of the SA2 code mod 2; half_kind 'SA2 halves'): geographic halves, not record halves.
# - Price rows: statistic median, n_underlying = residential sales in the 3-month window, all residential dwellings (no type or
#   size: type null, segment 'all residential'), quality_adjustment none. HUD area names matched to std/geo codes by a
#   normalised name (diacritics, 'District', 'City', 'Region', 'Territory', 'Local Board Area' removed).
# - Geography: geo_sa2 (rent rows only), geo_ta, geo_auckland_local_board (Auckland only), geo_region, geo_national ('NZ').
# Run from the project root: py std/adapters/anz_area_nz.py
from __future__ import annotations
import json, sys, time, unicodedata, zipfile, zlib
from pathlib import Path
import numpy as np
import pandas as pd

H = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(H / 'std'))
from common import validate_records, load_config, file_sha256, attach_bands, RECORDS_DIR, BANDS, drop_singletons, fwl_residuals, ols_slope  # noqa: E402

ADAPTER_VERSION = '1.0 (2026-11-14)'
SLUG = 'anz_area_nz'
RAW = Path('D:/Housing Data/worldwide_rent_price_20261113/raw/RP182/')
OLD = RAW / 'detailed-quarterly-tenancy-93-to-19.zip_a965979e'
NEW = RAW / 'detailed-quarterly-tenancy-q1-2020q3-november-2026.csv_d8ca8e6e'
SALES = RAW / 'Property-and-Sales-data-download-July-2026.xlsx_3ae82753'
CONC = Path('D:/Housing Data/nz_statsnz_geog/sa2_2026_to_ta.csv')
O18 = Path('D:/Housing Data/nz_statsnz_geog/sa2_2018_names.csv')
GEO = ['geo_sa2', 'geo_auckland_local_board', 'geo_ta', 'geo_region', 'geo_national']
T0 = time.time()
sys.stdout.reconfigure(encoding='utf-8')


def log(*a):
    print(f'[{time.time() - T0:6.0f}s]', *a, flush=True)


def norm(s):
    s = unicodedata.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode().lower()
    for w in (' local board area', ' district', ' city', ' region', ' territory'):
        s = s.replace(w, '')
    return s.replace('aotea/great barrier', 'great barrier').replace('wanganui', 'whanganui').strip()


def stem(nm):
    nm = nm.split(' (')[0]
    w = [x for x in nm.replace('-', ' ').split() if x not in ('north', 'south', 'east', 'west', 'central', 'upper', 'lower')]
    return ' '.join(w[:2]) if w else nm


def concordance():
    c = pd.read_csv(CONC)
    c['sa2'] = c.SA22026_V1_00.astype(int)
    c['nm'] = c.name.str.lower()
    o18 = pd.read_csv(O18)
    o18['nm'] = o18.SA22018_V1_NAME.map(lambda s: unicodedata.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode().lower())
    have = set(c.sa2)
    extra = []
    for code, nm in zip(o18.SA22018_V1_00, o18.nm):
        if code in have:
            continue
        cand = c[c.nm == nm]
        if cand.empty:
            cand = c[c.nm.str.startswith(nm)]
        if cand.empty:
            cand = c[c.nm.map(stem).str.startswith(stem(nm))]
        if cand.ta.nunique() == 1:
            extra.append(dict(sa2=int(code), ta=cand.ta.iloc[0], talb=cand.talb.iloc[0] if cand.talb.nunique() == 1 else None,
                              regc=cand.regc.iloc[0] if cand.regc.nunique() == 1 else None))
    c = pd.concat([c[['sa2', 'ta', 'talb', 'regc']], pd.DataFrame(extra)], ignore_index=True)
    return c, len(extra)


def read_bonds():
    z = zipfile.ZipFile(OLD)
    old = pd.read_csv(z.open(z.namelist()[0]))
    new = pd.read_csv(NEW, encoding='utf-8-sig')
    b = pd.concat([old.assign(src=OLD.name), new.assign(src=NEW.name)], ignore_index=True)
    b.columns = [c.strip() for c in b.columns]
    return b


STD_COLS = ['dataset', 'obs_id', 'object_id', 'object_level', 'area_level', 'side', 'concept', 'concept_detail', 'source', 'segment',
            'type', 'period', 'period_kind', 'date', 'statistic', 'unit_of_measure', 'value_nominal', 'value_log', 'value_log_mean',
            'value_log_median', 'value_real', 'currency', 'n_underlying', 'n_kind', 'quality_adjustment', 'half_A', 'half_B',
            'half_method', 'half_n_A', 'half_n_B', 'se_log']
TAIL_COLS = [f'band_{b}' for b in BANDS] + ['cluster', 'weight', 'flag_regulated', 'flag_social', 'flag_benefit_selected', 'flag_rent_cap', 'wave']
SPEC11_COLS = ['x_main', 'x_row_role', 'period_block', 'flag_mixed_segment', 'x_pair_segment', 'flag_exclude_summary', 'tlag_A', 'tlag_B',
               'tlag_method', 'tlag_n_A', 'tlag_n_B', 'x_lag_quarters']
STAT_MAP = {'median': 'median', 'arithmetic_mean': 'mean', 'arithmetic_mean_per_m2': 'mean', 'geometric_mean': 'log_mean',
            'mean_ln_price': 'log_mean', 'mean_ln_locality_median': 'log_mean', 'sales_weighted_mean_ln_part_median': 'log_mean'}


def spec11(df):
    """SPEC 11 fields (std/AREA_FORMAT.md). Pairing rule: a row whose segment exists on the other side is segment-matched; a row
    whose segment does not, but whose type-level segment (prefix before '_') or 'all' does, is a mixed-segment row (flagged,
    x_main False, x_pair_segment = that segment); otherwise it has no counterpart (x_main as set by the adapter). Totals ('all')
    are x_main False where finer segment cells pair across sides (11.6). Adapter-set values (x_main False, roles) are kept."""
    for c, d in [('x_main', True), ('x_row_role', 'main'), ('period_block', 'all'), ('flag_exclude_summary', False), ('tlag_A', np.nan),
                 ('tlag_B', np.nan), ('tlag_method', None), ('tlag_n_A', np.nan), ('tlag_n_B', np.nan), ('x_lag_quarters', np.nan)]:
        if c not in df.columns:
            df[c] = d
    df['x_main'] = df.x_main.fillna(True).astype(bool)
    df['x_row_role'] = df.x_row_role.fillna('main')
    segs = {s: set(df.loc[df.side == s, 'segment']) for s in ['rent', 'price']}
    other = np.where(df.side == 'rent', 'price', 'rent')
    pair, mixed = [], []
    for seg, o in zip(df.segment, other):
        if seg in segs[o]:
            pair.append(seg); mixed.append(False); continue
        cand = [c for c in [seg.split('_')[0], 'all'] if c != seg and c in segs[o]]
        if cand:
            pair.append(cand[0]); mixed.append(True)
        else:
            pair.append(seg); mixed.append(False)
    df['x_pair_segment'] = pair
    df['flag_mixed_segment'] = mixed
    m = df.flag_mixed_segment
    df.loc[m, 'x_main'] = False
    df.loc[m & (df.x_row_role == 'main'), 'x_row_role'] = 'mixed_segment'
    matched_fine = any(x != 'all' for x in segs['rent'] & segs['price'])   # finer segment cells pair across sides
    tot = (df.segment == 'all') & matched_fine & ~df.flag_mixed_segment
    df.loc[tot, 'x_main'] = False
    df.loc[tot & (df.x_row_role == 'main'), 'x_row_role'] = 'other'
    for c in ['x_main', 'flag_mixed_segment', 'flag_exclude_summary']:
        df[c] = df[c].astype('boolean')
    for c in ['tlag_A', 'tlag_B', 'tlag_n_A', 'tlag_n_B']:
        df[c] = pd.to_numeric(df[c], errors='coerce').astype(float)
    df['x_lag_quarters'] = pd.to_numeric(df.x_lag_quarters, errors='coerce').astype('Int64')
    for c in ['tlag_method', 'x_row_role', 'period_block', 'x_pair_segment']:
        df[c] = df[c].astype(object).where(df[c].notna(), None)
    return df


def finish(df, cfg, extra_meta, sources):
    """Convert the adapter's working columns to std/AREA_FORMAT.md (SPEC 11.1), attach bands, validate, write records and meta.
    Working columns expected: area_id, source, concept_detail, seg_key, period_kind, unit_of_measure, n_kind_std, statistic (detail),
    segment (label), optional subperiod, half_kind, x_half_n_A/B, x_obs_suffix, derived, flag_small_cell, flag_rent_cap."""
    df = df.copy()
    df['dataset'] = SLUG
    for c in ['x_obs_suffix', 'half_kind', 'derived', 'flag_small_cell', 'flag_rent_cap', 'subperiod', 'x_half_n_A', 'x_half_n_B',
              'half_A', 'half_B', 'value_real', 'se_log', 'wave']:
        if c not in df.columns:
            df[c] = None
    df['x_statistic_detail'] = df.statistic
    df['statistic'] = df.statistic.map(lambda s: STAT_MAP.get(s, 'log_mean' if str(s).startswith('bond_weighted_mean_ln') else s))
    df['x_segment_label'] = df.segment
    df['segment'] = df.seg_key
    df['x_n_detail'] = df.n_kind
    df['n_kind'] = df.n_kind_std
    df['x_subperiod'] = df.subperiod
    df['x_derived'] = df.derived
    df['x_flag_small_cell'] = df.flag_small_cell
    df['object_id'] = df.area_id.astype(str)
    df['object_level'] = 'area'
    df['value_log_mean'] = np.where(df.statistic == 'log_mean', df.value_log, np.nan)
    df['value_log_median'] = np.where(df.statistic == 'median', df.value_log, np.nan)
    df['half_method'] = df.half_kind
    df['half_n_A'] = df.x_half_n_A
    df['half_n_B'] = df.x_half_n_B
    df['weight'] = pd.to_numeric(df.n_underlying, errors='coerce').fillna(1.0)
    df.loc[df.weight <= 0, 'weight'] = 1.0
    df['flag_regulated'] = False
    df['flag_social'] = False
    df['flag_benefit_selected'] = False
    suf = df.x_obs_suffix.fillna('').astype(str)
    df['obs_id'] = (df.source + '|' + df.side + '|' + df.segment + '|' + df.area_level + '|' + df.object_id + '|' + df.period
                    + np.where(suf != '', '|' + suf, ''))
    n = len(df); df = df.drop_duplicates()
    extra_meta.setdefault('dropped', {})['exact duplicate rows (SPEC 10.7)'] = n - len(df)
    dup = df.obs_id.duplicated(keep=False)
    if dup.any():
        raise ValueError(f'obs_id not unique: {df.loc[dup, "obs_id"].head(5).tolist()}')
    for c in GEO + TAIL_COLS:
        if c not in df.columns:
            df[c] = None
    df = spec11(df)
    df, band_info = attach_bands(df, SLUG, cfg['admin_levels'])
    df['cluster'] = df[cfg['cluster']]
    for c in ['flag_regulated', 'flag_social', 'flag_benefit_selected', 'flag_rent_cap', 'x_derived', 'x_flag_small_cell']:
        df[c] = df[c].astype('boolean')
    for c in ['value_log', 'value_log_mean', 'value_log_median', 'value_nominal', 'value_real', 'n_underlying', 'half_A', 'half_B',
              'half_n_A', 'half_n_B', 'se_log', 'weight']:
        df[c] = pd.to_numeric(df[c], errors='coerce').astype(float)
    for c in ['half_method', 'type', 'cluster', 'wave', 'concept_detail', 'x_subperiod'] + [f'band_{b}' for b in BANDS] + GEO:
        df[c] = df[c].astype(object).where(df[c].notna(), None)
    df['date'] = pd.to_datetime(df.date)
    vr = validate_records(df, cfg)
    log('validate', vr)
    xcols = sorted(c for c in df.columns if c.startswith('x_') and c not in ('x_obs_suffix', 'x_half_n_A', 'x_half_n_B'))
    xcols = [c for c in xcols if c not in SPEC11_COLS]
    df = df[STD_COLS + GEO + TAIL_COLS + SPEC11_COLS + xcols]
    out = RECORDS_DIR / f'{SLUG}.parquet'
    df.to_parquet(out, index=False)
    cnt = lambda keys: {'|'.join(map(str, k)) if isinstance(k, tuple) else str(k): int(v) for k, v in df.groupby(keys).size().items()}
    meta = dict(slug=SLUG, adapter_version=ADAPTER_VERSION, record_type='area', format='std/AREA_FORMAT.md (SPEC 11)',
                built=time.strftime('%Y-%m-%d %H:%M'),
                source_files=[{'path': str(p), 'bytes': Path(p).stat().st_size, 'sha256': file_sha256(p)} for p in sources],
                rows=int(len(df)), rows_by_side=cnt('side'), rows_by_side_source_concept=cnt(['side', 'source', 'concept']),
                rows_by_level=cnt(['side', 'area_level']), rows_by_segment=cnt(['side', 'segment']), rows_by_role=cnt(['side', 'x_row_role', 'x_main']),
                period_ranges={f'{s}|{src}': [str(g.period.min()), str(g.period.max())] for (s, src), g in df.groupby(['side', 'source'])},
                bands=band_info, validation=vr, **extra_meta)
    (RECORDS_DIR / f'{SLUG}_meta.json').write_text(json.dumps(meta, indent=1, default=str), encoding='utf-8')
    log('wrote', out, len(df))
    return out


def sanity(df, level, parent, rent_seg=None, price_seg=None, lo=None, hi=None):
    """AREA_FORMAT sanity slope: ln rent on ln price at `level`, matched on segment and period (or on the given segment pair),
    main concepts, demeaned within parent x period x segment and, separately, period x segment effects only. OLS, weights 1."""
    a = df[(df.side == 'rent') & (df.area_level == level)]
    b = df[(df.side == 'price') & (df.area_level == level)]
    if rent_seg:
        a = a[a.segment == rent_seg].assign(segment='pair'); b = b[b.segment == price_seg].assign(segment='pair')
    keys = ['object_id', 'period', 'segment']
    W = a[keys + ['value_log', parent]].rename(columns={'value_log': 'lr'}).merge(
        b[keys + ['value_log']].rename(columns={'value_log': 'lp'}), on=keys).dropna(subset=['lr', 'lp', parent])
    if lo: W = W[(W.period >= lo) & (W.period <= hi)]
    out = {}
    for lab, fe in [(f'within {parent[4:]} x period x segment', W[parent].astype(str) + '|' + W.period + '|' + W.segment),
                    ('period x segment effects only', W.period + '|' + W.segment)]:
        d = W.assign(fe=fe.values)
        d = d[drop_singletons(pd.factorize(d.fe)[0])]
        gi, u = pd.factorize(d.fe)
        if len(d) < 5:
            continue
        rr = fwl_residuals({'y': d.lr.values, 'x': d.lp.values}, np.zeros((len(d), 0)), gi, len(u))
        bf, br = ols_slope(rr['y'], rr['x']), ols_slope(rr['x'], rr['y'])
        out[lab] = dict(bf=bf, br=br, prod=bf * br, N=len(d), areas=d.object_id.nunique(), cells=len(u))
    return out


def sanity_table(res, label):
    L = []
    for k, v in res.items():
        L.append(f'| {label} | {k} | {v["N"]:,} | {v["areas"]:,} | {v["cells"]:,} | {v["bf"]:.3f} | {v["br"]:.3f} | {v["prod"]:.3f} |')
    return L


SANITY_HEAD = ['| pairing | comparison | N area-periods | areas | FE cells | OLS ln rent on ln price | reverse OLS | product |',
               '|---|---|---:|---:|---:|---:|---:|---:|']


def ledger_top(n=10):
    try:
        Lg = pd.read_csv(H / 'results' / 'ledger' / f'{SLUG}.csv')
        Lg = Lg[Lg.beta_f.notna()]
        out = ['| level | comparison | controls | noise correction | beta_f | beta_r | product | N |', '|---|---|---|---|---:|---:|---:|---:|']
        for r in Lg.head(n).itertuples():
            out.append(f'| {r.level} | {r.comparison} | {r.controls} | {r.noise_correction} | {r.beta_f:.3f} | {r.beta_r:.3f} | {r.product:.3f} | {int(r.N):,} |')
        return out
    except Exception as e:
        return [f'(ledger not read: {e})']


def common_report_sections(df, meta):
    L = []; A = L.append
    A('## Sources and hashes\n')
    for s in meta['source_files']:
        A(f'- `{s["path"]}` ({s["bytes"]:,} bytes) sha256 `{s["sha256"]}`')
    A('\n## Rows by side x concept x source x level (period range)\n')
    t = df.groupby(['side', 'concept', 'source', 'area_level']).agg(rows=('obs_id', 'size'), areas=('object_id', 'nunique'),
                                                                   p0=('period', 'min'), p1=('period', 'max')).reset_index()
    A('| side | concept | source | level | rows | areas | first | last |'); A('|---|---|---|---|---:|---:|---|---|')
    for r in t.itertuples():
        A(f'| {r.side} | {r.concept} | {r.source} | {r.area_level} | {r.rows:,} | {r.areas:,} | {r.p0} | {r.p1} |')
    A('\n## Segments\n')
    t = df.groupby(['side', 'segment']).size().reset_index(name='n')
    A(', '.join(f'{r.side}:{r.segment} ({r.n:,})' for r in t.itertuples()) + '\n')
    A('## SPEC 11 roles (x_row_role, x_main)\n')
    t = df.groupby(['side', 'x_row_role', 'x_main', 'flag_mixed_segment']).size().reset_index(name='n')
    A('| side | x_row_role | x_main | flag_mixed_segment | rows |'); A('|---|---|---|---|---:|')
    for r in t.itertuples():
        A(f'| {r.side} | {r.x_row_role} | {r.x_main} | {r.flag_mixed_segment} | {r.n:,} |')
    A(f'\nperiod_block values: {sorted(df.period_block.dropna().unique())}; x_lag_quarters: {sorted(df.x_lag_quarters.dropna().unique().tolist())}; '
      f'rows with time halves (tlag_A/tlag_B): {int(df.tlag_A.notna().sum()):,}.\n')
    A('## Cells (area x period) by level with both sides\n')
    A('| level | rent area-periods | price area-periods | both (any segment) | both, same segment |'); A('|---|---:|---:|---:|---:|')
    for lv in sorted(df.area_level.unique()):
        r = df[(df.side == 'rent') & (df.area_level == lv)]; p = df[(df.side == 'price') & (df.area_level == lv)]
        rk = set(zip(r.object_id, r.period)); pk = set(zip(p.object_id, p.period))
        rs = set(zip(r.object_id, r.period, r.segment)); ps = set(zip(p.object_id, p.period, p.segment))
        A(f'| {lv} | {len(rk):,} | {len(pk):,} | {len(rk & pk):,} | {len({k[:2] for k in rs & ps}):,} |')
    A(f'\nBands: {meta["bands"]}\n')
    A('## Dropped rows by reason\n')
    for k, v in meta.get('dropped', {}).items():
        A(f'- {k}: {v:,}' if isinstance(v, (int, np.integer)) else f'- {k}: {v}')
    A('')
    return L

def qper(d):
    return d.dt.year.astype(str) + 'Q' + d.dt.quarter.astype(str)


def build() -> Path:
    cfg = load_config(SLUG)
    drops = {}
    b = read_bonds()
    n0 = len(b)
    n = len(b); b = b.drop_duplicates()
    drops['rent: exact duplicate cell rows (SPEC 10.7)'] = n - len(b)
    b['sa2'] = pd.to_numeric(b['Location Id'], errors='coerce')
    b['date'] = pd.to_datetime(b.TimeFrame, dayfirst=True, errors='coerce')
    for c in ('Total Bonds', 'Geometric Mean Rent', 'Median Rent', 'Log Std Dev Weekly Rent'):
        b[c] = pd.to_numeric(b[c], errors='coerce')
    n = len(b); b = b[b.sa2 > 0]
    drops['rent: location not an SA2 (NULL, -99 = unallocated/total)'] = n - len(b)
    n = len(b); b = b[(b['Geometric Mean Rent'] > 0) & (b['Total Bonds'] > 0) & b.date.notna()].copy()
    drops['rent: no geometric mean (suppressed cell) or no bonds'] = n - len(b)
    # bedrooms: missing = not recorded ('unknown', a separate small cell next to the 'ALL' total); 5, 6, ... -> '5+'
    b['beds'] = b['Number Of Beds'].astype(str).str.strip().replace({'nan': 'unknown', 'NULL': 'unknown', '5': '5+', '6': '5+',
                                                                        '7': '5+', '8': '5+', '9': '5+', '15': '5+'})
    b['dt'] = b['Dwelling Type'].astype(str).str.strip()
    # cells that coincide after recoding (5, 6, 7 ... bedrooms in the same SA2 x quarter x type) are combined: bonds summed,
    # ln geometric mean bond-weighted (exact), median and log s.d. set to null
    key = ['sa2', 'date', 'dt', 'beds']
    dupm = b.duplicated(key, keep=False)
    if dupm.any():
        x = b[dupm].copy()
        x['wl'] = x['Total Bonds'] * np.log(x['Geometric Mean Rent'])
        g = x.groupby(key).agg(n=('Total Bonds', 'sum'), wl=('wl', 'sum'), src=('src', 'last'), TimeFrame=('TimeFrame', 'first')).reset_index()
        g['Total Bonds'] = g.n; g['Geometric Mean Rent'] = np.exp(g.wl / g.n); g['Median Rent'] = np.nan; g['Log Std Dev Weekly Rent'] = np.nan
        drops['rent: cells combined after recoding 5, 6, 7 ... bedrooms to 5+ (rows in, rows out)'] = f'{int(dupm.sum())} -> {len(g)}'
        b = pd.concat([b[~dupm], g[[c for c in g.columns if c in b.columns]]], ignore_index=True)
    c, n_extra = concordance()
    b['sa2'] = b.sa2.astype(int)
    b = b.merge(c, on='sa2', how='left')
    match_rate = float(b.ta.notna().mean())
    b['lr'] = np.log(b['Geometric Mean Rent'] * 52)
    b['typ'] = b.dt.map({'House': 'house', 'Flat': 'flat', 'Apartment': 'flat', 'Room': 'other', 'Boarding House': 'other'})
    b['seg'] = b.dt + '|' + b.beds.replace({'ALL': 'all bedrooms'})
    b['per'] = qper(b.date)
    b['lb'] = np.where(b.ta == 'Auckland', b.talb, None)
    nonstd = b.dt.isin(['Room', 'Boarding House'])
    R = pd.DataFrame({'obs_id': 'R|' + b.sa2.astype(str) + '|' + b.per + '|' + b.seg, 'area_level': 'sa2', 'area_id': b.sa2.astype(str),
                      'side': 'rent', 'concept': 'contract_new', 'period': b.per, 'date': b.date, 'subperiod': 'lodgement quarter',
                      'segment': b.seg, 'type': b.typ, 'bedrooms': pd.to_numeric(b.beds.str.replace('+', '', regex=False), errors='coerce'),
                      'statistic': 'geometric_mean', 'value_log': b.lr, 'value_log_mean': b.lr,
                      'value_nominal': b['Geometric Mean Rent'] * 52, 'currency': 'NZD', 'n_underlying': b['Total Bonds'],
                      'n_kind': 'bonds lodged in the quarter (random rounding to base 3)',
                      'quality_adjustment': np.where(b.dt.eq('ALL') & b.beds.eq('ALL'), 'none', 'mix'), 'derived': False,
                      'flag_small_cell': b['Total Bonds'] < 10, 'weight': b['Total Bonds'].astype(float),
                      'geo_sa2': b.sa2.astype(str), 'geo_ta': b.ta, 'geo_auckland_local_board': b.lb, 'geo_region': b.regc,
                      'geo_national': 'NZ', 'x_median_rent_annual': b['Median Rent'] * 52, 'x_log_sd': b['Log Std Dev Weekly Rent'],
                      'x_nonstandard': nonstd.values, 'x_source_file': b.src})
    log('SA2 rent rows', len(R), 'match rate', round(match_rate, 4))
    # derived area rows from SA2 cells: exact bond-weighted mean ln rent, halves of SA2s
    m = b[b.ta.notna()].copy()
    m['half'] = [zlib.crc32(str(s).encode()) % 2 for s in m.sa2]
    m['w'] = m['Total Bonds'].astype(float)
    m['wl'] = m.w * m.lr
    D = []
    for lvl, key in [('ta', 'ta'), ('auckland_local_board', 'lb'), ('region', 'regc'), ('national', None)]:
        x = m if key is None else m[m[key].notna()]
        k = ['NZ'] * len(x) if key is None else x[key]
        x = x.assign(area=k)
        g = x.groupby(['area', 'per', 'date', 'seg', 'dt', 'beds', 'typ'], dropna=False).agg(wl=('wl', 'sum'), w=('w', 'sum'), nsa2=('sa2', 'nunique')).reset_index()
        h = x.groupby(['area', 'per', 'seg', 'half']).agg(wl=('wl', 'sum'), w=('w', 'sum')).reset_index()
        h['l'] = h.wl / h.w
        hh = h.pivot_table(index=['area', 'per', 'seg'], columns='half', values=['l', 'w'])
        hh.columns = [f'{a}{b_}' for a, b_ in hh.columns]
        g = g.merge(hh.reset_index(), on=['area', 'per', 'seg'], how='left')
        g['lr'] = g.wl / g.w
        G = pd.DataFrame({'obs_id': 'RD|' + lvl + '|' + g.area + '|' + g.per + '|' + g.seg, 'area_level': lvl, 'area_id': g.area,
                          'side': 'rent', 'concept': 'contract_new', 'period': g.per, 'date': g.date, 'subperiod': 'lodgement quarter',
                          'segment': g.seg, 'type': g.typ, 'bedrooms': pd.to_numeric(g.beds.str.replace('+', '', regex=False), errors='coerce'),
                          'statistic': 'bond_weighted_mean_ln_rent (from SA2 geometric means)', 'value_log': g.lr, 'value_log_mean': g.lr,
                          'value_nominal': np.exp(g.lr), 'currency': 'NZD', 'n_underlying': g.w,
                          'n_kind': 'bonds lodged in the quarter, summed over SA2 cells with a geometric mean',
                          'quality_adjustment': np.where(g.dt.eq('ALL') & g.beds.eq('ALL'), 'none', 'mix'),
                          'half_A': g.get('l0'), 'half_B': g.get('l1'), 'half_kind': 'SA2 halves (crc32 of SA2 code mod 2; geographic, not record halves)',
                          'derived': True, 'flag_small_cell': g.w < 30, 'weight': g.w, 'geo_national': 'NZ',
                          'x_n_sa2': g.nsa2, 'x_half_A_bonds': g.get('w0'), 'x_half_B_bonds': g.get('w1'),
                          'x_nonstandard': g.dt.isin(['Room', 'Boarding House']).values})
        if lvl == 'ta':
            G['geo_ta'] = g.area
        elif lvl == 'auckland_local_board':
            G['geo_auckland_local_board'] = g.area; G['geo_ta'] = 'Auckland'
        elif lvl == 'region':
            G['geo_region'] = g.area
        D.append(G)
        log('derived', lvl, len(G))
    # TA -> region (modal over SA2s) for derived TA rows; local board -> region Auckland
    ta_reg = m.groupby(['ta', 'regc']).w.sum().reset_index().sort_values(['ta', 'w']).drop_duplicates('ta', keep='last').set_index('ta').regc
    D[0]['geo_region'] = D[0].geo_ta.map(ta_reg)
    D[1]['geo_region'] = 'Auckland'
    # prices
    s = pd.read_excel(SALES, sheet_name='Sales')
    s['period_d'] = pd.to_datetime(s.period)
    mo = s[s.stat_type == 'Monthly']; t3 = s[s.stat_type == '3-Month rolling'].copy()
    ck = mo[mo.area == 'Wellington City'].set_index('period_d').residential_sales
    r3 = t3[t3.area == 'Wellington City'].set_index('period_d').residential_sales
    end_gap = float((r3 - ck.rolling(3).sum().reindex(r3.index)).abs().median())
    start_gap = float((r3 - ck[::-1].rolling(3).sum()[::-1].reindex(r3.index)).abs().median())
    shift = 0 if end_gap <= start_gap else 2
    t3['end'] = t3.period_d + pd.DateOffset(months=shift)
    n = len(t3); t3 = t3[t3.end.dt.month.isin([3, 6, 9, 12]) & (t3.median_sale_price > 0)].copy()
    drops['price: 3-month windows not ending in a quarter-end month, or no median (dropped to avoid overlap)'] = n - len(t3)
    U = pd.read_parquet(H / 'std' / 'geo' / f'{SLUG}_units.parquet')
    lvmap = {'Territorial Authority': 'ta', 'Auckland Local Board': 'auckland_local_board', 'Region': 'region', 'National': 'national'}
    codes = {lv: {norm(u): u for u in U[U.level == lv].unit_code} for lv in lvmap.values()}
    codes['national']['new zealand'] = 'NZ'
    codes['ta']['auckland'] = 'Auckland'
    t3['lvl'] = t3.area_type.map(lvmap)
    t3['code'] = [codes.get(lv, {}).get(norm(a)) for lv, a in zip(t3.lvl, t3.area)]
    unmatched = sorted(t3.loc[t3.code.isna(), 'area'].unique())
    n = len(t3); t3 = t3[t3.code.notna()].copy()
    drops[f'price: area not matched to std/geo ({unmatched})'] = n - len(t3)
    t3['per'] = qper(t3.end)
    P = pd.DataFrame({'obs_id': 'P|' + t3.lvl + '|' + t3.code + '|' + t3.per, 'area_level': t3.lvl, 'area_id': t3.code, 'side': 'price',
                      'concept': 'transaction', 'period': t3.per, 'date': (t3.end - pd.DateOffset(months=2)).dt.to_period('M').dt.to_timestamp(),
                      'subperiod': '3-month window ending in the quarter-end month', 'segment': 'all residential', 'type': None,
                      'statistic': 'median', 'value_log': np.log(t3.median_sale_price), 'value_log_median': np.log(t3.median_sale_price),
                      'value_nominal': t3.median_sale_price.astype(float), 'currency': 'NZD', 'n_underlying': t3.residential_sales,
                      'n_kind': 'residential sales in the 3-month window', 'quality_adjustment': 'none', 'derived': False,
                      'flag_small_cell': t3.residential_sales < 10, 'weight': t3.residential_sales.fillna(1).clip(lower=1).astype(float),
                      'geo_national': 'NZ', 'x_lower_quartile': t3.lower_quartile_sale_price, 'x_upper_quartile': t3.upper_quartile_sale_price,
                      'x_area_name': t3.area})
    for lv, col in [('ta', 'geo_ta'), ('auckland_local_board', 'geo_auckland_local_board'), ('region', 'geo_region')]:
        P.loc[P.area_level == lv, col] = P.loc[P.area_level == lv, 'area_id']
    P.loc[P.area_level == 'auckland_local_board', 'geo_ta'] = 'Auckland'
    P.loc[P.area_level == 'auckland_local_board', 'geo_region'] = 'Auckland'
    tar = U[U.level == 'ta'].set_index('unit_code').parent_region
    P.loc[P.area_level == 'ta', 'geo_region'] = P.loc[P.area_level == 'ta', 'geo_ta'].map(tar)
    df = pd.concat([R] + D + [P], ignore_index=True)
    # std/AREA_FORMAT.md working columns and SPEC 11 roles
    rent = df.side == 'rent'
    sa2 = df.area_level == 'sa2'
    df['source'] = np.select([rent & sa2, rent], ['mbie_bonds_sa2', 'mbie_bonds_sa2_aggregated'], 'hud_sales_3m')
    df['concept_detail'] = np.select(
        [rent & sa2, rent],
        ['bonds lodged by private landlords in the quarter; geometric mean weekly rent (SA2 2018/2019 codes)',
         'bond-weighted mean of SA2 ln geometric means = mean ln rent of the bonds (current 2026 SA2 concordance)'],
        'median residential sale price, 3-month window ending in the quarter-end month (all dwelling types)')
    DT = {'House': 'house', 'Flat': 'flat', 'Apartment': 'apartment', 'Room': 'room', 'Boarding House': 'boarding', 'ALL': 'all'}
    BD = {'all bedrooms': '', '1': '_b1', '2': '_b2', '3': '_b3', '4': '_b4', '5+': '_b5p', 'unknown': '_bunk'}
    sp = df.segment.str.split('|', expand=True)
    df['seg_key'] = np.where(rent, sp[0].map(DT) + sp[1].map(BD).fillna('_b?'), 'all')
    df['period_kind'] = 'quarter'
    df['unit_of_measure'] = 'per_dwelling'
    df['n_kind_std'] = np.where(rent, 'new_leases', 'sales')
    df['x_half_n_A'] = df.get('x_half_A_bonds'); df['x_half_n_B'] = df.get('x_half_B_bonds')
    df['x_lag_quarters'] = 1
    # SPEC 11.20: the 2020 bond-system change starts a new period block on the rent side (no chaining across it)
    df['period_block'] = np.where(rent, np.where(pd.to_datetime(df.date) < '2020-01-01', 'mbie_bonds_1993_2019', 'mbie_bonds_2020on'), 'all')
    df['x_main'] = True; df['x_row_role'] = 'main'
    nonstd = df.x_nonstandard.fillna(False).astype(bool)
    df.loc[nonstd, ['x_main', 'x_row_role']] = [False, 'other']
    df.loc[nonstd, 'concept_detail'] = df.loc[nonstd, 'concept_detail'] + '; non-standard let (room or boarding house), not main'
    df.loc[sa2, ['x_main', 'x_row_role']] = [False, 'other']
    df.loc[sa2, 'concept_detail'] = df.loc[sa2, 'concept_detail'] + '; SA2 rows superseded for comparisons by the aggregated rows on current boundaries (11.9)'
    info = dict(bond_rows_read=n0, sa2_codes=int(b.sa2.nunique()), sa2_matched_rows=match_rate, sa2_2018_bridged=n_extra,
                window_label_check=dict(median_abs_gap_as_end=end_gap, as_start=start_gap, shift_months=shift),
                price_areas_unmatched=unmatched, dropped=drops, cpi='no std/cpi/NZL.csv; no value_real field in area records')
    return finish(df, cfg, info, [OLD, NEW, SALES, CONC, O18])


def report():
    path = RECORDS_DIR / f'{SLUG}.parquet'
    df = pd.read_parquet(path)
    meta = json.loads((RECORDS_DIR / f'{SLUG}_meta.json').read_text(encoding='utf-8'))
    L = []; A = L.append
    A(f'# Adapter report: {SLUG}\n')
    A(f'Adapter version {ADAPTER_VERSION}; built {meta["built"]}. Script `std/adapters/{SLUG}.py`; config `std/configs/{SLUG}.json`. '
      f'Records `{path.as_posix()}` ({len(df):,} rows) in the std/AREA_FORMAT.md layout (SPEC 11). Rents: MBIE bond cells by SA2 x '
      'quarter x dwelling type x bedrooms 1993Q1-2026Q3 (geometric mean = exp of mean ln rent, so value_log is a mean of logs), '
      'aggregated to TA, Auckland local board, region and nation on the 2026 concordance (source mbie_bonds_sa2_aggregated). '
      'Prices: HUD/MBIE 3-month median residential sale price at TA, local board, region and nation, windows ending in quarter-end '
      'months (non-overlapping).\n')
    A('Licences: bond data CC BY 3.0 NZ (credit MBIE); Stats NZ geography CC BY 4.0; HUD workbook Crown copyright (terms to confirm '
      'before publication).\n')
    L.extend(common_report_sections(df, meta))
    A(f'SA2 codes {meta["sa2_codes"]:,}; share of SA2 rent rows mapped to a TA {meta["sa2_matched_rows"]:.4f} '
      f'({meta["sa2_2018_bridged"]} SA2-2018 codes bridged by name). Window-label check {meta["window_label_check"]}.\n')
    A('## Instruments\n')
    A('- Split halves (rent side only): half_A/half_B on aggregated rent rows from random halves of SA2s (sub-area halves, allowed by '
      'SPEC 11.2; half_method names them; half_n_A/B = bonds). Prices: no halves. Other-period lags: 1 quarter is the shortest '
      'non-overlapping lag (x_lag_quarters 1); PROTOCOL_V2 used t-4.\n')
    A('## Sanity slope (descriptive, not a result)\n')
    A('TA x quarter 2000Q1-2026Q2, OLS, weights 1. Main pair (segment-matched): all-dwelling rents (segment all) x all-dwelling prices. '
      'The house_b3 row is a flagged mixed-segment pair (3-bedroom house rents on all-dwelling prices; the PROTOCOL_V2 C1 row).\n')
    L.extend(SANITY_HEAD)
    out = {}
    ag = df[df.source != 'mbie_bonds_sa2']
    o = sanity(ag[ag.segment == 'all'], 'ta', 'geo_region', lo='2000Q1', hi='2026Q2')
    L.extend(sanity_table(o, 'segment-matched all x all')); out['all'] = o
    o = sanity(ag, 'ta', 'geo_region', 'house_b3', 'all', lo='2000Q1', hi='2026Q2')
    L.extend(sanity_table(o, 'rent house_b3 x price all (mixed segment)')); out['house_b3'] = o
    A('\nTop rows of `results/ledger/anz_area_nz.csv` (PROTOCOL_V2, t-4 instruments):\n')
    L.extend(ledger_top(10))
    A('\n## Problems\n')
    A('- The price side is all residential dwellings at TA level and above: every type- or size-specific rent row is a mixed-segment '
      'row; only the all-dwelling pair is main.')
    A('- TAs (median about 37,000) sit between B1 and B2 (std/geo: B2); SA2s are below B1 with no prices. No B1 comparison exists.')
    A('- Bond counts randomly rounded to base 3; cells under 5 suppressed; 2020+ figures provisional. Per SPEC 11.20 the 2020 '
      'bond-system change starts a new rent period block (mbie_bonds_1993_2019, mbie_bonds_2020on); prices have one block (all).')
    A('- No CPI file std/cpi/NZL.csv (value_real null).\n')
    A('## Deviations from std/AREA_FORMAT.md\n')
    A('- SA2 rent rows carry the bond files\' SA2 2018/2019 codes (not current boundaries); they are kept with x_main False and '
      'role other; comparisons use the aggregated rows built on the 2026 concordance.')
    A('- Extra x_ columns kept (x_segment_label, x_statistic_detail, x_n_detail, x_subperiod, x_derived, x_flag_small_cell, '
      'x_median_rent_annual, x_log_sd, x_n_sa2, x_nonstandard, x_lower_quartile, x_upper_quartile, x_area_name, x_source_file, '
      'x_half_A_bonds, x_half_B_bonds).\n')
    A('## Open decisions\n')
    A('- Whether mixed-segment pairs (type-specific rents on all-dwelling prices) can carry any NZ headline, given that the price side has no type split.')
    A('- Decided (SPEC 11.20): new rent period block from 2020Q1. Decided: mixed-segment pairs stay flagged, never main.')
    (Path(__file__).with_name(f'{SLUG}_REPORT.md')).write_text('\n'.join(L) + '\n', encoding='utf-8')
    log('report written')
    return out


if __name__ == '__main__':
    build()
    report()
