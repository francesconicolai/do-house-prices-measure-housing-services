# Adapter anz_area_sa (std/SPEC.md sections 2, 9, 10): South Australia, area records (Tier 3).
# OUTPUT LAYOUT: std/AREA_FORMAT.md including the SPEC 11 fields. finish() converts the working columns described below (area_id, statistic detail, segment label, subperiod, derived, flag_small_cell) into the standard columns; the old names survive as x_ columns. spec11() sets x_main, x_row_role and the segment-pairing flags.
#   Rents: SA Private Rental Report (bond data, Consumer and Business Services / SA Housing Trust), 40 quarterly workbooks
#     2016Q3-2026Q2 (D:/Housing Data/worldwide_rent_price_20261113/raw/RP141), 'suburb' sheet: count and median weekly rent of
#     bonds lodged in the quarter by suburb x Flats/Units or Houses x bedrooms (1, 2, 3, 4+, unknown) and type totals.
#     Counts 1-5 are shown as '*' (set to 3, flag_small_cell). Parser re-implemented from intl/anz_area/sa_area_v2.py.
#   Prices: SA Valuer-General metropolitan median house sales by suburb x council x quarter, 2015Q1-2026Q3, with sales count
#     (D:/Housing Data/nz_au_more/tables/au_sa_metro_median_house_sales_panel.csv, built from the lsg_stats files).
# Writes D:/Housing Analysis/STD_20261114/records/anz_area_sa.parquet (+ _meta.json) and std/adapters/anz_area_sa_REPORT.md.
#
# Area record fields as in std/adapters/anz_area_vic.py (header there). Definitions:
# - Rent rows: area_level suburb, period YYYYQn (lodgement quarter), median weekly rent x 52 (statistic median), concept
#   contract_new, n_underlying = bonds lodged ('*' -> 3), quality_adjustment mix for type x bedroom cells, none for type totals.
# - Price rows: houses only (type house), statistic median, n_underlying = sales count (null for 18 percent of rows, where the
#   source has no count). A suburb that straddles councils is reported once per council in the source: those rows are kept at
#   area_level suburb_council_part, and a derived suburb row (derived True) is added with the sales-weighted mean of the parts'
#   ln medians (statistic 'sales_weighted_mean_ln_part_median', sales summed). Suburbs in one council are area_level suburb.
# - Geography: geo_suburb = SAL code by name (std/geo units; NAME:<suburb> where no metro SAL matches, e.g. regional rent
#   suburbs), geo_council = LGA code (council of the price row; for rent rows the suburb's parent council in std/geo),
#   geo_metro = 4GADE for metro suburbs, geo_state = '4'.
# Run from the project root: py std/adapters/anz_area_sa.py
from __future__ import annotations
import glob, json, re, sys, time
from pathlib import Path
import numpy as np
import openpyxl
import pandas as pd

H = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(H / 'std'))
from common import validate_records, load_config, file_sha256, attach_bands, RECORDS_DIR, BANDS, drop_singletons, fwl_residuals, ols_slope  # noqa: E402

ADAPTER_VERSION = '1.0 (2026-11-14)'
SLUG = 'anz_area_sa'
RAW = 'D:/Housing Data/worldwide_rent_price_20261113/raw/RP141/'
PRICE = Path('D:/Housing Data/nz_au_more/tables/au_sa_metro_median_house_sales_panel.csv')
GEO = ['geo_suburb', 'geo_council', 'geo_metro', 'geo_state']
COUNCIL_ALIAS = {'PORT ADEL ENFIELD': 'PORT ADELAIDE ENFIELD', 'NORWD PAYNM ST PET': 'NORWOOD PAYNEHAM & ST PETERS'}
T0 = time.time()


def log(*a):
    print(f'[{time.time() - T0:6.0f}s]', *a, flush=True)


def val(v, count=False):
    if v is None:
        return np.nan
    if isinstance(v, (int, float)):
        return float(v)
    t = str(v).strip().replace(',', '')
    if count and t == '*':
        return -3.0   # marker: suppressed count 1-5
    try:
        return float(t)
    except ValueError:
        return np.nan


def parse(fn):
    m = re.search(r'(20\d\d)-(\d\d)', Path(fn).name)
    year, q = int(m.group(1)), (int(m.group(2)) - 1) // 3 + 1
    wb = openpyxl.load_workbook(fn, read_only=True, data_only=True)
    sn = [s for s in wb.sheetnames if 'suburb' in s.lower()][0]
    X = [list(r) for r in wb[sn].iter_rows(values_only=True)]
    h = next(i for i, r in enumerate(X) if sum(str(c).strip() == 'Count' for c in r if c is not None) >= 4)
    ncol = max(len(r) for r in X)
    lab1 = [None] * ncol; lab2 = [None] * ncol
    for lab, row in ((lab1, X[h - 1]), (lab2, X[h - 2])):
        cur = None
        for j in range(ncol):
            c = row[j] if j < len(row) else None
            if c is not None and str(c).strip():
                cur = str(c).strip()
            lab[j] = cur
    namecol = 1 if any(str(X[k][1]).strip() == 'Suburb' for k in (h - 1, h - 2) if len(X[k]) > 1) else 0
    cols = []
    hdr = X[h]
    for j in range(ncol - 1):
        a = str(hdr[j]).strip() if j < len(hdr) and hdr[j] is not None else ''
        b = str(hdr[j + 1]).strip() if j + 1 < len(hdr) and hdr[j + 1] is not None else ''
        raw2 = str(X[h - 2][j]).strip() if j < len(X[h - 2]) and X[h - 2][j] is not None else ''
        if a == 'Count' and b == 'Median':
            Lb = ((lab2[j] or '') + ' ' + (lab1[j] or '')).lower()
        elif raw2.endswith('Count'):
            Lb = raw2.lower() + ' total'
        else:
            continue
        typ = 'F' if ('flat' in Lb or 'unit' in Lb) else ('H' if 'house' in Lb else None)
        if typ is None:
            continue
        mb = re.search(r'(\d)\+?\s*(bedroom|br)', Lb)
        beds = mb.group(1) if mb else ('T' if ('total' in Lb or 'count' in Lb) else ('U' if 'unknown' in Lb else None))
        if beds is None:
            continue
        cols.append((j, typ, beds))
    recs = []
    for r in X[h + 1:]:
        if len(r) <= namecol or r[namecol] is None:
            continue
        name = str(r[namecol]).strip()
        if not name or name.lower() in ('metro', 'rest of state', 'grand total', 'total') or 'total' in name.lower():
            continue
        for j, typ, beds in cols:
            c = val(r[j] if j < len(r) else None, True); md = val(r[j + 1] if j + 1 < len(r) else None)
            if md == md and md > 0:
                recs.append((name.upper(), typ, beds, c, md))
    d = pd.DataFrame(recs, columns=['suburb', 'typ', 'beds', 'n', 'rent'])
    d['year'], d['q'], d['file'] = year, q, Path(fn).name
    return d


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

def qdate(y, q):
    return pd.to_datetime(y.astype(str) + '-' + ((q - 1) * 3 + 1).astype(str).str.zfill(2) + '-01')


def build() -> Path:
    cfg = load_config(SLUG)
    U = pd.read_parquet(H / 'std' / 'geo' / f'{SLUG}_units.parquet')
    sub = U[U.level == 'suburb'].drop_duplicates('unit_name')
    sal = sub.set_index('unit_name').unit_code
    sal_council = sub.drop_duplicates('unit_code').set_index('unit_code').parent_council
    lga = U[U.level == 'council'].set_index('unit_name').unit_code
    files = sorted(glob.glob(RAW + '*.xlsx'))
    r = pd.concat([parse(f) for f in files], ignore_index=True)
    n0 = len(r)
    r = r.drop_duplicates(['suburb', 'typ', 'beds', 'year', 'q'], keep='last')
    drops = {'rent: repeated suburb x type x bedrooms x quarter rows across workbooks (last kept)': n0 - len(r)}
    log('rent rows', len(r), 'suburbs', r.suburb.nunique(), 'quarters', r[['year', 'q']].drop_duplicates().shape[0])
    small = r.n < 0
    n = r.n.abs()
    code = r.suburb.map(sal)
    seg = r.typ.map({'F': 'flats/units', 'H': 'houses'}) + '|' + r.beds.map({'1': '1 bedroom', '2': '2 bedrooms', '3': '3 bedrooms',
                                                                          '4': '4+ bedrooms', 'T': 'all bedrooms', 'U': 'bedrooms unknown'})
    per = r.year.astype(str) + 'Q' + r.q.astype(str)
    R = pd.DataFrame({'obs_id': 'R|' + r.suburb + '|' + r.typ + '|' + r.beds + '|' + per, 'area_level': 'suburb',
                      'area_id': code.fillna('NAME:' + r.suburb), 'side': 'rent', 'concept': 'contract_new', 'period': per,
                      'date': qdate(r.year, r.q), 'subperiod': 'lodgement quarter', 'segment': seg,
                      'type': r.typ.map({'F': 'flat', 'H': 'house'}), 'bedrooms': pd.to_numeric(r.beds, errors='coerce'),
                      'statistic': 'median', 'value_log': np.log(r.rent * 52), 'value_log_median': np.log(r.rent * 52),
                      'value_nominal': r.rent * 52, 'currency': 'AUD', 'n_underlying': n,
                      'n_kind': "bonds lodged in the quarter ('*' = 1-5, set to 3)",
                      'quality_adjustment': np.where(r.beds.isin(['T', 'U']), 'none', 'mix'), 'derived': False,
                      'flag_small_cell': small, 'weight': n.fillna(1).clip(lower=1),
                      'geo_suburb': code.fillna('NAME:' + r.suburb), 'geo_council': code.map(sal_council),
                      'geo_state': '4', 'x_suburb_name': r.suburb, 'x_source_file': r.file})
    R['geo_metro'] = np.where(R.geo_council.notna(), '4GADE', None)
    # prices
    p = pd.read_csv(PRICE)
    n0 = len(p)
    p = p[p.median_price_aud > 0].copy()
    drops['price: median missing or non-positive'] = n0 - len(p)
    p['suburb'] = p.suburb.str.upper().str.strip()
    p['council'] = p.council_city.astype(str).str.upper().str.strip().replace(COUNCIL_ALIAS)
    n0 = len(p)
    p = p.drop_duplicates(['suburb', 'council', 'year', 'quarter'], keep='last')
    drops['price: repeated suburb x council x quarter rows (last kept)'] = n0 - len(p)
    p['nparts'] = p.groupby(['suburb', 'year', 'quarter']).council.transform('nunique')
    p['code'] = p.suburb.map(sal); p['lga'] = p.council.map(lga)
    per = p.year.astype(str) + 'Q' + p.quarter.astype(str)
    multi = p.nparts > 1
    P = pd.DataFrame({'obs_id': 'P|' + p.suburb + '|' + p.council + '|' + per,
                      'area_level': np.where(multi, 'suburb_council_part', 'suburb'),
                      'area_id': np.where(multi, p.code.fillna('NAME:' + p.suburb) + '|' + p.lga.fillna(p.council), p.code.fillna('NAME:' + p.suburb)),
                      'side': 'price', 'concept': 'transaction', 'period': per, 'date': qdate(p.year, p.quarter),
                      'subperiod': 'sale quarter', 'segment': 'houses', 'type': 'house', 'statistic': 'median',
                      'value_log': np.log(p.median_price_aud), 'value_log_median': np.log(p.median_price_aud),
                      'value_nominal': p.median_price_aud.astype(float), 'currency': 'AUD', 'n_underlying': p.sales_count,
                      'n_kind': 'sales in the quarter (null where the source gives none)', 'quality_adjustment': 'none',
                      'derived': False, 'flag_small_cell': p.sales_count < 10, 'weight': p.sales_count.fillna(1).clip(lower=1),
                      'geo_suburb': p.code.fillna('NAME:' + p.suburb), 'geo_council': p.lga, 'geo_metro': '4GADE', 'geo_state': '4',
                      'x_suburb_name': p.suburb, 'x_council_name': p.council, 'x_source_file': p.source_file})
    # derived whole-suburb rows for suburbs split across councils
    m = p[multi].copy()
    m['w'] = m.sales_count.fillna(1).clip(lower=1); m['wl'] = m.w * np.log(m.median_price_aud)
    g = m.groupby(['suburb', 'year', 'quarter']).agg(wl=('wl', 'sum'), w=('w', 'sum'), sales=('sales_count', 'sum'), parts=('council', 'nunique')).reset_index()
    wcouncil = (p.assign(w=p.sales_count.fillna(1)).groupby(['suburb', 'lga']).w.sum().reset_index()
                .sort_values(['suburb', 'w']).drop_duplicates('suburb', keep='last').set_index('suburb').lga)
    g['lp'] = g.wl / g.w; g['code'] = g.suburb.map(sal)
    perg = g.year.astype(str) + 'Q' + g.quarter.astype(str)
    G = pd.DataFrame({'obs_id': 'PD|' + g.suburb + '|' + perg, 'area_level': 'suburb', 'area_id': g.code.fillna('NAME:' + g.suburb),
                      'side': 'price', 'concept': 'transaction', 'period': perg, 'date': qdate(g.year, g.quarter),
                      'subperiod': 'sale quarter', 'segment': 'houses', 'type': 'house',
                      'statistic': 'sales_weighted_mean_ln_part_median', 'value_log': g.lp, 'value_nominal': np.exp(g.lp),
                      'currency': 'AUD', 'n_underlying': g.sales.where(g.sales > 0), 'n_kind': 'sales summed over council parts',
                      'quality_adjustment': 'none', 'derived': True, 'flag_small_cell': g.sales < 10, 'weight': g.w,
                      'geo_suburb': g.code.fillna('NAME:' + g.suburb), 'geo_council': g.suburb.map(wcouncil), 'geo_metro': '4GADE',
                      'geo_state': '4', 'x_suburb_name': g.suburb, 'x_n_parts': g.parts})
    df = pd.concat([R, P, G], ignore_index=True)
    # std/AREA_FORMAT.md working columns
    rent = df.side == 'rent'
    part = df.area_level == 'suburb_council_part'
    df['source'] = np.select([rent, part], ['sa_private_rental_report', 'sa_vg_metro_council_part'], 'sa_vg_metro')
    df['concept_detail'] = np.select(
        [rent, part, df.derived.astype(bool)],
        ['median weekly rent of bonds lodged in the quarter (CBS bond data)',
         'VG median house sale price of the council part of a suburb that straddles councils',
         'sales-weighted mean of ln council-part medians (suburb straddling councils)'],
        'VG metropolitan median house sale price')
    TY = {'flats/units': 'flat', 'houses': 'house'}
    BD = {'1 bedroom': '_b1', '2 bedrooms': '_b2', '3 bedrooms': '_b3', '4+ bedrooms': '_b4p', 'all bedrooms': '', 'bedrooms unknown': '_bunk'}
    sp = df.segment.str.split('|', expand=True)
    df['seg_key'] = np.where(rent, sp[0].map(TY) + sp[1].map(BD).fillna(''), 'house')
    df['period_kind'] = 'quarter'
    df['unit_of_measure'] = 'per_dwelling'
    df['x_lag_quarters'] = 1   # quarterly windows do not overlap; PROTOCOL_V2 used t-4 to avoid seasonality
    df['n_kind_std'] = np.where(rent, 'new_leases', 'sales')
    info = dict(rent_files=len(files), rent_suburbs=int(r.suburb.nunique()), rent_suburbs_with_sal=int(r.suburb[code.notna()].nunique()),
                price_suburbs=int(p.suburb.nunique()), price_suburbs_with_sal=int(p.suburb[p.code.notna()].nunique()),
                price_council_unmatched=sorted(p.council[p.lga.isna()].unique()), split_suburbs=int(m.suburb.nunique()),
                dropped=drops, cpi='no std/cpi/AUS.csv; no value_real field in area records')
    return finish(df, cfg, info, [Path(f) for f in files] + [PRICE])


def report():
    path = RECORDS_DIR / f'{SLUG}.parquet'
    df = pd.read_parquet(path)
    meta = json.loads((RECORDS_DIR / f'{SLUG}_meta.json').read_text(encoding='utf-8'))
    L = []; A = L.append
    A(f'# Adapter report: {SLUG}\n')
    A(f'Adapter version {ADAPTER_VERSION}; built {meta["built"]}. Script `std/adapters/{SLUG}.py`; config `std/configs/{SLUG}.json`. '
      f'Records `{path.as_posix()}` ({len(df):,} rows) in the std/AREA_FORMAT.md layout (SPEC 11). Rents: SA Private Rental Report '
      'suburb sheets 2016Q3-2026Q2 (median weekly rent and bonds lodged by type x bedrooms). Prices: Valuer-General metropolitan '
      'median house sales by suburb x council x quarter 2015Q1-2026Q3. Licence CC BY.\n')
    L.extend(common_report_sections(df, meta))
    A(f'Rent suburbs {meta["rent_suburbs"]}, {meta["rent_suburbs_with_sal"]} matched to a metropolitan SAL in std/geo (others regional, '
      f'NAME: ids, state band only). Price suburbs {meta["price_suburbs"]} ({meta["price_suburbs_with_sal"]} with SAL); '
      f'{meta["split_suburbs"]} straddle councils: their council parts are source sa_vg_metro_council_part and the whole-suburb row '
      f'(sales-weighted mean of ln part medians) is in source sa_vg_metro. Suppressed rent counts (1-5, set to 3): '
      f'{int(df.x_flag_small_cell[df.side == "rent"].sum()):,} rows.\n')
    A('## Instruments\n')
    A('- Split halves: none (published medians). Other-period lags: t-4 quarters (non-overlapping, disjoint bonds and sales).\n')
    A('## Sanity slope (descriptive, not a result)\n')
    A('Suburbs x quarter, OLS, weights 1. Main pair is segment-matched: house (all-bedroom house rents) x house (house prices). The '
      'house_b3 row is a flagged size-mismatched pair (3-bedroom rents on all-size prices, the PROTOCOL_V2 C1 row).\n')
    L.extend(SANITY_HEAD)
    out = {}
    main = df[df.source.isin(['sa_private_rental_report', 'sa_vg_metro'])]
    o = sanity(main[main.segment == 'house'], 'suburb', 'geo_council')
    L.extend(sanity_table(o, 'segment-matched house x house')); out['house'] = o
    o = sanity(main, 'suburb', 'geo_council', 'house_b3', 'house')
    L.extend(sanity_table(o, 'rent house_b3 x price house (size-mismatched)')); out['house_b3'] = o
    A('\nTop rows of `results/ledger/anz_area_sa.csv` (PROTOCOL_V2, t-4 instruments):\n')
    L.extend(ledger_top(10))
    A('\n## Problems\n')
    A('- Prices are metropolitan Adelaide houses only (no flats, no regional SA); flat rent rows have no price counterpart.')
    A('- Suburbs (median about 2,100 people) are below B1: no B1 code. B2 council, B3 Greater Adelaide, B4 state.')
    A('- Sales counts missing for 18 percent of price rows (n_underlying null, weight 1).')
    A('- No CPI file std/cpi/AUS.csv (value_real null).\n')
    A('## Deviations from std/AREA_FORMAT.md\n')
    A('- Whole-suburb rows for suburbs straddling councils use statistic log_mean for a sales-weighted mean of ln part medians '
      '(not a mean of ln prices from micro); x_statistic_detail names it.')
    A('- Extra x_ columns kept (x_segment_label, x_statistic_detail, x_n_detail, x_subperiod, x_derived, x_flag_small_cell, x_suburb_name, '
      'x_council_name, x_n_parts, x_source_file).\n')
    A('## Open decisions\n')
    A('- Whether council-part price rows or only the whole-suburb rows enter suburb comparisons (both stored, different sources).')
    A("- Treatment of suppressed rent counts ('*' = 1-5): set to 3 and flagged.")
    (Path(__file__).with_name(f'{SLUG}_REPORT.md')).write_text('\n'.join(L) + '\n', encoding='utf-8')
    log('report written')
    return out


if __name__ == '__main__':
    build()
    report()
