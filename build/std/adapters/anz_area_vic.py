# Adapter anz_area_vic (std/SPEC.md sections 2, 9, 10): Victoria, area records (Tier 3).
# OUTPUT LAYOUT: std/AREA_FORMAT.md including the SPEC 11 fields. finish() converts the working columns described below (area_id, statistic detail, segment label, subperiod, derived, flag_small_cell) into the standard columns; the old names survive as x_ columns. spec11() sets x_main, x_row_role and the segment-pairing flags.
#   Rents: DFFH Rental Report, moving annual median weekly rent and count of new leases (RTBA bonds lodged) by DFFH
#     suburb group x 7 type/bedroom segments, June quarter 2026 release (full history Mar 2000 - Jun 2026),
#     D:/Housing Data/au_vic_dffh_20261114/raw/. Only the year-ending-December columns are used, so each row is one
#     calendar year of new leases (2000-2025) and years do not overlap.
#   Prices: Victorian Property Sales Report (Valuer-General Victoria), annual median sale price by locality for houses,
#     units and vacant land, 2013-2025 (D:/Housing Data/nz_au_more/raw/au_aggregates/vic_*-by-suburb-*.xlsx; 2015-2025
#     file, earlier years from the 2013-2023 file). Cells marked '^' (fewer than 10 sales) are kept with flag_small_cell.
# Writes D:/Housing Analysis/STD_20261114/records/anz_area_vic.parquet (+ _meta.json) and std/adapters/anz_area_vic_REPORT.md.
#
# Area record (SPEC section 2, Tier 3; one row per area x period x side x segment). Fields used by all area adapters of
# this batch: area_level, area_id, side, concept, period ('YYYY' or 'YYYYQn'), subperiod, segment, type, bedrooms,
# statistic (named), value_log (log of the published statistic, annual rent), value_log_mean (only where the statistic is
# a mean of logs), value_log_median (only where it is a median), value_nominal (published value; rent per year),
# n_underlying (records behind the statistic, null if unpublished) and n_kind, quality_adjustment (none / per_m2 / mix /
# hedonic; 'mix' = a type x size stratum), half_A / half_B (null here: no records), derived (True for rows built by this
# adapter from published rows), flag_small_cell, geo_<level>, band_B1..B5, cluster, weight.
# Definitions.
# - Rent: median weekly rent x 52, concept contract_new (bonds lodged for new leases). Segments: '1/2/3 bedroom flat',
#   '2/3/4 bedroom house' (quality_adjustment mix) and 'All properties' (none).
# - Price: locality medians (statistic median), concept transaction; types house, unit (-> flat; units mix flats and
#   townhouses), vacant land (type other, segment 'vacant land'). Localities -> SAL codes by name (std/geo units), and to
#   DFFH suburb groups by splitting the group name on '-' (mapping of intl/anz_area/vic_area_v2.py, re-implemented).
# - Derived group rows (derived True): price level of a suburb group = mean ln median of its matched localities, cells
#   with 10+ sales only (statistic 'mean_ln_locality_median', n_underlying = localities, n_kind 'localities').
# - Geography: geo_locality (SAL code, prices only), geo_suburb_group (group name), geo_dffh_region, geo_state ('2').
# Run from the project root: py std/adapters/anz_area_vic.py
from __future__ import annotations
import json, re, sys, time
from pathlib import Path
import numpy as np
import openpyxl
import pandas as pd

H = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(H / 'std'))
from common import validate_records, load_config, file_sha256, attach_bands, RECORDS_DIR, BANDS, drop_singletons, fwl_residuals, ols_slope  # noqa: E402

ADAPTER_VERSION = '1.0 (2026-11-14)'
SLUG = 'anz_area_vic'
RENT = Path('D:/Housing Data/au_vic_dffh_20261114/raw/Moving annual median rent by suburb and town - June Quarter 2026.xlsx')
AG = Path('D:/Housing Data/nz_au_more/raw/au_aggregates/')
PFILES = {'houses': ['vic_Houses-by-suburb-2013-2023.xlsx', 'vic_houses-by-suburb-2015-2025.xlsx'],
          'units': ['vic_Units-by-suburb-2013-2023.xlsx', 'vic_units-by-suburb-2015-2025.xlsx'],
          'land': ['vic_Vacant-land-by-suburb-2013-2023.xlsx', 'vic_land-by-suburb-2015-2025.xlsx']}
GEO = ['geo_locality', 'geo_suburb_group', 'geo_dffh_region', 'geo_state']
T0 = time.time()


def log(*a):
    print(f'[{time.time() - T0:6.0f}s]', *a, flush=True)


def f(v):
    try:
        return float(str(v).replace(',', '').strip())
    except (ValueError, TypeError):
        return np.nan


def read_rents():
    wb = openpyxl.load_workbook(RENT, read_only=True, data_only=True)
    R = []
    for sn in wb.sheetnames:
        X = [list(r) for r in wb[sn].iter_rows(values_only=True)]
        lab, kind = X[1], X[2]
        reg = None
        for row in X[3:]:
            if row[0]:
                reg = str(row[0]).strip()
            if not row[1] or 'total' in str(row[1]).lower():
                continue
            for j in range(2, len(row) - 1):
                if kind[j] == 'Count' and kind[j + 1] == 'Median' and lab[j] and str(lab[j]).startswith('Dec'):
                    m, c = f(row[j + 1]), f(row[j])
                    if m == m and m > 0:
                        R.append((sn, reg, str(row[1]).strip(), int(str(lab[j])[-4:]), c, m))
    r = pd.DataFrame(R, columns=['sheet', 'region', 'grp', 'year', 'n', 'rent'])
    return r, wb.sheetnames


def vpsr(fn):
    X = [list(x) for x in openpyxl.load_workbook(AG / fn, read_only=True, data_only=True).worksheets[0].iter_rows(values_only=True)]
    hdr = next(x for x in X if x and str(x[0]).strip() == 'Locality')
    yrs = [(j, int(v)) for j, v in enumerate(hdr) if isinstance(v, (int, float)) or (isinstance(v, str) and v.strip().isdigit())]
    out = []
    for x in X:
        if not x or not x[0] or str(x[0]).strip() == 'Locality':
            continue
        for j, y in yrs:
            v = f(x[j]); flag = str(x[j + 1]).strip() if j + 1 < len(x) and x[j + 1] is not None else ''
            if v == v and v > 0:
                out.append((str(x[0]).strip().upper(), y, v, flag == '^'))
    return pd.DataFrame(out, columns=['loc', 'year', 'price', 'small'])


def read_prices():
    P = []
    for k, (old, new) in PFILES.items():
        a, b = vpsr(new), vpsr(old)
        x = pd.concat([b[b.year < 2015], a]).drop_duplicates(['loc', 'year'], keep='last')
        x['kind'] = k
        P.append(x)
    return pd.concat(P, ignore_index=True)


ALIAS = {'WANAGARATTA': 'WANGARATTA', 'CBD': 'MELBOURNE', 'ST KILDA RD': None, 'EAST ST KILDA': 'ST KILDA EAST',
         'EAST HAWTHORN': 'HAWTHORN EAST', 'EAST BRIGHTON': 'BRIGHTON EAST'}


def group_map(groups, locs):
    gmap = []
    for g in groups:
        for part in re.split(r'-', g):
            k = part.strip().upper(); k = ALIAS.get(k, k)
            if k is None:
                continue
            if k not in locs and k.startswith(('EAST ', 'WEST ', 'NORTH ', 'SOUTH ')):
                w = k.split(' ', 1); k2 = w[1] + ' ' + w[0]
                k = k2 if k2 in locs else k
            if k in locs:
                gmap.append((g, k))
    return pd.DataFrame(gmap, columns=['grp', 'loc']).drop_duplicates()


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

def build() -> Path:
    cfg = load_config(SLUG)
    U = pd.read_parquet(H / 'std' / 'geo' / f'{SLUG}_units.parquet')
    sal = U[U.level == 'locality'].drop_duplicates('unit_name').set_index('unit_name').unit_code
    r, sheets = read_rents()
    drops = {}
    log('rent rows', len(r), 'groups', r.grp.nunique(), 'years', r.year.min(), r.year.max())
    p = read_prices()
    log('price rows', len(p), 'localities', p['loc'].nunique(), p.year.min(), p.year.max())
    gm = group_map(r.grp.unique(), set(p['loc']))
    reg = r.drop_duplicates('grp').set_index('grp').region
    # rent rows
    seg = r.sheet
    bed = seg.str.extract(r'^(\d)')[0].astype(float)
    typ = np.where(seg.str.contains('flat'), 'flat', np.where(seg.str.contains('house'), 'house', None))
    R = pd.DataFrame({'obs_id': 'R|' + r.grp + '|' + seg + '|' + r.year.astype(str), 'area_level': 'suburb_group', 'area_id': r.grp,
                      'side': 'rent', 'concept': 'contract_new', 'period': r.year.astype(str),
                      'date': pd.to_datetime(r.year.astype(str) + '-01-01'), 'subperiod': 'moving year ending December',
                      'segment': seg, 'type': typ, 'bedrooms': bed, 'statistic': 'median',
                      'value_log': np.log(r.rent * 52), 'value_log_median': np.log(r.rent * 52), 'value_nominal': r.rent * 52,
                      'currency': 'AUD', 'n_underlying': r.n, 'n_kind': 'new leases (bonds lodged) in the year',
                      'quality_adjustment': np.where(seg == 'All properties', 'none', 'mix'), 'derived': False,
                      'flag_small_cell': False, 'weight': r.n.fillna(1).clip(lower=1),
                      'geo_suburb_group': r.grp, 'geo_dffh_region': r.region, 'geo_state': '2'})
    # locality price rows
    p['sal'] = p['loc'].map(sal)
    drops['price localities without a SAL code by name (kept, geo_locality = name)'] = int(p.drop_duplicates('loc').sal.isna().sum())
    first_grp = gm.drop_duplicates('loc').set_index('loc').grp   # a locality named in two groups: first group
    kind2 = {'houses': ('house', 'houses'), 'units': ('flat', 'units (flats and townhouses)'), 'land': ('other', 'vacant land')}
    P = pd.DataFrame({'obs_id': 'P|' + p['loc'] + '|' + p.kind + '|' + p.year.astype(str), 'area_level': 'locality',
                      'area_id': p.sal.fillna('NAME:' + p['loc']), 'side': 'price', 'concept': 'transaction', 'period': p.year.astype(str),
                      'date': pd.to_datetime(p.year.astype(str) + '-01-01'), 'subperiod': 'calendar year',
                      'segment': p.kind.map(lambda k: kind2[k][1]), 'type': p.kind.map(lambda k: kind2[k][0]), 'statistic': 'median',
                      'value_log': np.log(p.price), 'value_log_median': np.log(p.price), 'value_nominal': p.price, 'currency': 'AUD',
                      'n_underlying': np.nan, 'n_kind': "not published ('^' marks fewer than 10 sales)", 'quality_adjustment': 'none',
                      'derived': False, 'flag_small_cell': p.small, 'weight': 1.0,
                      'geo_locality': p.sal.fillna('NAME:' + p['loc']), 'geo_suburb_group': p['loc'].map(first_grp),
                      'geo_state': '2', 'x_locality_name': p['loc']})
    P['geo_dffh_region'] = P.geo_suburb_group.map(reg)
    # derived suburb-group price rows
    x = p[~p.small].merge(gm, on='loc')
    x['lp'] = np.log(x.price)
    g = x.groupby(['grp', 'kind', 'year']).agg(lp=('lp', 'mean'), nloc=('loc', 'nunique')).reset_index()
    G = pd.DataFrame({'obs_id': 'PG|' + g.grp + '|' + g.kind + '|' + g.year.astype(str), 'area_level': 'suburb_group', 'area_id': g.grp,
                      'side': 'price', 'concept': 'transaction', 'period': g.year.astype(str),
                      'date': pd.to_datetime(g.year.astype(str) + '-01-01'), 'subperiod': 'calendar year',
                      'segment': g.kind.map(lambda k: kind2[k][1]), 'type': g.kind.map(lambda k: kind2[k][0]),
                      'statistic': 'mean_ln_locality_median', 'value_log': g.lp, 'value_nominal': np.exp(g.lp), 'currency': 'AUD',
                      'n_underlying': g.nloc, 'n_kind': 'localities (each with 10+ sales)', 'quality_adjustment': 'none',
                      'derived': True, 'flag_small_cell': False, 'weight': g.nloc.astype(float),
                      'geo_suburb_group': g.grp, 'geo_dffh_region': g.grp.map(reg), 'geo_state': '2'})
    df = pd.concat([R, P, G], ignore_index=True)
    # std/AREA_FORMAT.md working columns
    rent, der = df.side == 'rent', df.derived.astype(bool)
    df['source'] = np.select([rent, der], ['dffh_rental_report', 'vpsr_group_mean'], 'vpsr_locality')
    df['concept_detail'] = np.select([rent, der], ['median weekly rent of new leases (RTBA bonds lodged), moving year ending December',
                                                   'mean of ln VPSR locality medians over the name-matched localities with 10+ sales'],
                                     'VPSR annual median sale price by locality')
    SEG = {'1 bedroom flat': 'flat_b1', '2 bedroom flat': 'flat_b2', '3 bedroom flat': 'flat_b3', '2 bedroom house': 'house_b2',
           '3 bedroom house': 'house_b3', '4 bedroom house': 'house_b4', 'All properties': 'all', 'houses': 'house',
           'units (flats and townhouses)': 'flat', 'vacant land': 'land'}
    df['seg_key'] = df.segment.map(SEG)
    df['period_kind'] = 'year'
    df['unit_of_measure'] = 'per_dwelling'
    df['x_lag_quarters'] = 4   # annual windows: t-1 year is the shortest non-overlapping lag
    df['n_kind_std'] = np.where(rent, 'new_leases', 'unknown')
    df['x_n_localities'] = np.where(der, df.n_underlying, np.nan)
    df.loc[der, 'n_underlying'] = np.nan
    info = dict(rent_sheets=sheets, rent_groups=int(r.grp.nunique()), rent_groups_with_price=int(gm.grp.nunique()),
                rent_groups_unmapped=sorted(set(r.grp) - set(gm.grp)), price_localities=int(p['loc'].nunique()),
                localities_in_groups=int(gm['loc'].nunique()), dropped=drops,
                cpi='no std/cpi/AUS.csv; no value_real field in area records')
    src = [RENT] + [AG / fn for v in PFILES.values() for fn in v]
    return finish(df, cfg, info, src)


# ------------------------------------------------------------------------------------------------------------------
def report():
    path = RECORDS_DIR / f'{SLUG}.parquet'
    df = pd.read_parquet(path)
    meta = json.loads((RECORDS_DIR / f'{SLUG}_meta.json').read_text(encoding='utf-8'))
    L = []; A = L.append
    A(f'# Adapter report: {SLUG}\n')
    A(f'Adapter version {ADAPTER_VERSION}; built {meta["built"]}. Script `std/adapters/{SLUG}.py`; config `std/configs/{SLUG}.json`. '
      f'Records `{path.as_posix()}` ({len(df):,} rows) in the std/AREA_FORMAT.md layout (SPEC 11). Rents: DFFH moving annual median '
      'rent of new leases, December columns only (calendar years, non-overlapping). Prices: VPSR annual locality medians 2013-2025 '
      '(houses, units, vacant land; no counts); derived suburb-group price rows = mean ln locality median (source vpsr_group_mean).\n')
    L.extend(common_report_sections(df, meta))
    A(f'Rent groups {meta["rent_groups"]} (the June 2026 release has 146 groups plus 13 region total rows, skipped); '
      f'{meta["rent_groups_with_price"]} with a name-matched VPSR locality; unmapped {meta["rent_groups_unmapped"]}. Price localities '
      f'{meta["price_localities"]}, {meta["localities_in_groups"]} named in a group. Small VPSR cells (fewer than 10 sales) kept with '
      f'x_flag_small_cell: {int(df.x_flag_small_cell.sum()):,}.\n')
    A('## Instruments\n')
    A('- Split halves: none (published medians). Other-period lags: the same group in another calendar year (non-overlapping windows, SPEC 11.11).\n')
    A('## Sanity slope (descriptive, not a result)\n')
    A('Suburb groups x year, demeaned as stated, OLS, weights 1. Segment-matched pairs (SPEC 11.4): none at group level, because rents '
      'are published by bedroom stratum (flat_b1..house_b4, all) and prices by type only (house, flat, land). The rows below are '
      'therefore flagged size-mismatched pairs (rent stratum on type-level price), as in the PROTOCOL_V2 C1 rows.\n')
    L.extend(SANITY_HEAD)
    out = {}
    for rs, ps in [('house_b3', 'house'), ('flat_b2', 'flat'), ('all', 'house')]:
        o = sanity(df[(df.source != 'vpsr_locality')], 'suburb_group', 'geo_dffh_region', rs, ps)
        L.extend(sanity_table(o, f'rent {rs} x price {ps} (size-mismatched{"; type-mismatched" if rs == "all" else ""})'))
        out[rs] = o
    A('\nTop rows of `results/ledger/anz_area_vic.csv` (PROTOCOL_V2, September 2025 DFFH file, t-1 instruments):\n')
    L.extend(ledger_top(10))
    A('\nReading (sanity only): the house_b3 x house OLS slope within region should sit near the ledger C1 OLS row (0.44).\n')
    A('## Problems\n')
    A('- No segment-matched pair exists (rents by bedrooms, prices by type); no size on the price side; unit medians mix flats and townhouses.')
    A('- Prices have no counts (n_underlying null, weight 1); group price = unweighted mean of ln locality medians, recorded as statistic '
      'log_mean although it is a mean of ln medians, not a mean of ln prices from micro (deviation from SPEC 11.8 wording; named in concept_detail).')
    A('- Localities not named in a group (about 600 of 832) carry only the state band.')
    A('- No CPI file std/cpi/AUS.csv (value_real null).\n')
    A('## Deviations from std/AREA_FORMAT.md\n')
    A('- Extra x_ columns kept after the standard columns (x_segment_label, x_statistic_detail, x_n_detail, x_n_localities, x_subperiod, '
      'x_derived, x_flag_small_cell, x_locality_name).')
    A('- Vacant land price rows use segment land with type other; they have no rent counterpart.')
    A('- Derived group price rows use statistic log_mean for a mean of ln locality medians (see Problems).\n')
    A('## Open decisions\n')
    A('- Decided by the coordinator: size- and type-mismatched pairs stay flagged; Victoria has no main pair.')
    A('- Whether small VPSR cells enter group means (excluded from derived rows here) and whether localities should be assigned to groups by overlay.')
    (Path(__file__).with_name(f'{SLUG}_REPORT.md')).write_text('\n'.join(L) + '\n', encoding='utf-8')
    log('report written')
    return out


if __name__ == '__main__':
    build()
    report()
