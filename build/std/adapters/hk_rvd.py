# Adapter hk_rvd (std/SPEC.md sections 2, 9, 10): Hong Kong RVD Property Market Statistics, area records (Tier 3).
# OUTPUT LAYOUT: std/AREA_FORMAT.md including the SPEC 11 fields. finish() converts the working columns described below (area_id, statistic detail, segment label, subperiod, derived, flag_small_cell) into the standard columns; the old names survive as x_ columns. spec11() sets x_main, x_row_role and the segment-pairing flags.
#   D:/Housing Data/aggregate_intl/raw/hk_rvd/his_data_1.xls (Table 1.1: average rents of private domestic units, HKD per m2
#   saleable area per month) and his_data_2.xls (Table 1.2: average prices, HKD per m2 saleable area), sheet 'Monthly',
#   1999-01 to 2026-08, size classes A (<40 m2), B (40-69.9), C (70-99.9), D (100-159.9), E (160+) x regions Hong Kong Island,
#   Kowloon, New Territories. Rents: lettings of the month (new lettings and renewals); prices: stamp-duty transactions of the
#   month, first sales excluded. '( )' marks fewer than 20 cases. Parser re-implemented from
#   intl/asia_mena_area/hk_rvd_ladder_v2.py (column positions asserted).
# Writes D:/Housing Analysis/STD_20261114/records/hk_rvd.parquet (+ _meta.json) and std/adapters/hk_rvd_REPORT.md.
#
# Area record fields as in std/adapters/anz_area_vic.py (header there). Definitions:
# - One row per class x region x month x side. period = YYYYQn of the month, subperiod = 'M01'..'M12', date = first of month.
# - value_nominal: rent per m2 per year (monthly x 12) and price per m2; value_log = ln of that; statistic 'arithmetic_mean_per_m2'
#   (value_log_mean and value_log_median null); quality_adjustment per_m2 (and the size class is the segment).
# - Rent concept contract_mixed (lettings of the month incl. renewals); price concept transaction.
# - n_underlying not published (null); flag_small_cell for '( )' (fewer than 20 cases).
# - Geography: geo_region (HKI, KLN, NT as in std/geo), geo_territory 'HK'. The 1982-98 quarterly tables (RP158; New Kowloon
#   separate) are not loaded in v1.
# Run from the project root: py std/adapters/hk_rvd.py
from __future__ import annotations
import json, sys, time
from pathlib import Path
import numpy as np
import pandas as pd

H = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(H / 'std'))
from common import validate_records, load_config, file_sha256, attach_bands, RECORDS_DIR, BANDS, drop_singletons, fwl_residuals, ols_slope  # noqa: E402

ADAPTER_VERSION = '1.0 (2026-11-14)'
SLUG = 'hk_rvd'
HK = Path('D:/Housing Data/aggregate_intl/raw/hk_rvd/')
GEO = ['geo_region', 'geo_territory']
VCOL = {'A': (8, 11, 14), 'B': (17, 20, 23), 'C': (26, 29, 32), 'D': (35, 38, 41), 'E': (44, 47, 50)}
REG = ['HKI', 'KLN', 'NT']
CLASS = {'A': 'class A (<40 m2)', 'B': 'class B (40-69.9 m2)', 'C': 'class C (70-99.9 m2)', 'D': 'class D (100-159.9 m2)', 'E': 'class E (160+ m2)'}
T0 = time.time()


def log(*a):
    print(f'[{time.time() - T0:6.0f}s]', *a, flush=True)


def parse_monthly(f):
    v = pd.read_excel(HK / f, sheet_name=0, header=None)
    assert [str(v.iat[4, c]).strip() for c in (7, 16, 25, 34, 43)] == list('ABCDE'), 'layout changed'
    out, year = [], None
    for i in range(10, len(v)):
        y = v.iat[i, 1]
        if pd.notna(y) and str(y).strip().isdigit():
            year = int(str(y).strip())
        m = v.iat[i, 5]
        if year is None or pd.isna(m):
            continue
        try:
            m = int(float(m))
        except ValueError:
            continue
        for cls, cols in VCOL.items():
            for reg, c in zip(REG, cols):
                out.append(dict(year=year, month=m, cls=cls, reg=reg, val=pd.to_numeric(v.iat[i, c], errors='coerce'),
                                small=str(v.iat[i, c - 1]).strip() == '('))
    return pd.DataFrame(out)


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
    parts, drops = [], {}
    for f, side in [('his_data_1.xls', 'rent'), ('his_data_2.xls', 'price')]:
        x = parse_monthly(f)
        n = len(x); x = x[x.val > 0].copy()
        drops[f'{side}: class x region x month cells with no value ("-" = no case)'] = n - len(x)
        n = len(x); x = x.drop_duplicates(['year', 'month', 'cls', 'reg'], keep='last')
        drops[f'{side}: repeated month rows (last kept)'] = n - len(x)
        x['side'] = side
        parts.append(x)
    x = pd.concat(parts, ignore_index=True)
    x['date'] = pd.to_datetime(dict(year=x.year, month=x.month, day=1))
    vnom = np.where(x.side == 'rent', 12 * x.val, x.val)
    df = pd.DataFrame({'obs_id': x.side.str[0].str.upper() + '|' + x.cls + '|' + x.reg + '|' + x.date.dt.strftime('%Y-%m'),
                       'area_level': 'region', 'area_id': x.reg, 'side': x.side,
                       'concept': np.where(x.side == 'rent', 'contract_mixed', 'transaction'),
                       'period': x.year.astype(str) + 'Q' + ((x.month - 1) // 3 + 1).astype(str), 'date': x.date,
                       'subperiod': 'M' + x.month.astype(str).str.zfill(2), 'segment': x.cls.map(CLASS), 'type': 'flat',
                       'statistic': 'arithmetic_mean_per_m2', 'value_log': np.log(vnom), 'value_nominal': vnom, 'currency': 'HKD',
                       'n_underlying': np.nan, 'n_kind': "not published ('( )' = fewer than 20 cases)", 'quality_adjustment': 'per_m2',
                       'derived': False, 'flag_small_cell': x.small, 'weight': 1.0, 'geo_region': x.reg, 'geo_territory': 'HK',
                       'x_size_class': x.cls, 'x_unit': np.where(x.side == 'rent', 'HKD per m2 saleable area per year', 'HKD per m2 saleable area')})
    info = dict(months=int(x.date.nunique()), first=str(x.date.min().date()), last=str(x.date.max().date()), dropped=drops,
                cpi='no std/cpi/HKG.csv; no value_real field in area records')
    info = dict(months=int(x.date.nunique()), first=str(x.date.min().date()), last=str(x.date.max().date()), dropped=drops,
                cpi='no std/cpi/HKG.csv; value_real null')
    rent = df.side == 'rent'
    df['source'] = np.where(rent, 'rvd_table_1_1', 'rvd_table_1_2')
    df['concept_detail'] = np.where(rent, 'renewal status unknown: average rent of private domestic lettings of the month (new lettings and renewals), per m2 saleable area',
                                    'average price of stamp-duty transactions of the month (first sales excluded), per m2 saleable area')
    df['seg_key'] = 'flat_' + df.x_size_class
    df['period_kind'] = 'month'          # deviation: AREA_FORMAT lists no monthly kind; period = YYYYQn, month in obs_id suffix
    df['x_obs_suffix'] = df.subperiod
    df['unit_of_measure'] = 'per_m2'
    df['n_kind_std'] = 'unknown'
    df['x_lag_quarters'] = None          # adjacent months (t-1, t+1) are non-overlapping; no quarter lag needed
    return finish(df, cfg, info, [HK / 'his_data_1.xls', HK / 'his_data_2.xls'])


def report():
    path = RECORDS_DIR / f'{SLUG}.parquet'
    df = pd.read_parquet(path)
    meta = json.loads((RECORDS_DIR / f'{SLUG}_meta.json').read_text(encoding='utf-8'))
    L = []; A = L.append
    A(f'# Adapter report: {SLUG}\n')
    A(f'Adapter version {ADAPTER_VERSION}; built {meta["built"]}. Script `std/adapters/{SLUG}.py`; config `std/configs/{SLUG}.json`. '
      f'Records `{path.as_posix()}` ({len(df):,} rows) in the std/AREA_FORMAT.md layout (SPEC 11). RVD Tables 1.1 (average rents) and 1.2 '
      '(average prices), HKD per m2 saleable area, monthly 1999-01 to 2026-08, size classes A-E (segments flat_A..flat_E) x regions '
      'HKI, KLN, NT. Licence: HKSAR Government copyright, reproduction with acknowledgement, not for re-sale.\n')
    L.extend(common_report_sections(df, meta))
    A(f'Months {meta["months"]} ({meta["first"]} to {meta["last"]}). Small cells (fewer than 20 cases, kept with x_flag_small_cell): '
      f'{int(df.x_flag_small_cell.sum()):,}, mostly classes D and E.\n')
    A('## Instruments\n')
    A('- Split halves: none (published averages). Other-period lags: adjacent months t-1 and t+1 (different lettings and transactions).\n')
    A('## Sanity slope (descriptive, not a result)\n')
    A('Class x region x month, OLS, weights 1, per m2 on both sides (SPEC 11.7). Segment-matched (same size class): regions within class x '
      'month (the v2 C1 rung). With period x segment effects only the comparison is the same (3 regions per class).\n')
    L.extend(SANITY_HEAD)
    D = df.copy(); D['period'] = D.date.dt.strftime('%Y-%m')   # month as the period for this fit
    o = sanity(D, 'region', 'geo_territory')
    L.extend(sanity_table(o, 'segment-matched flat_X x flat_X')); out = {'region': o}
    A('\nTop rows of `results/ledger/hk_rvd.csv` (PROTOCOL_V2, trimmed, adjacent-month instruments):\n')
    L.extend(ledger_top(10))
    A('\n## Problems\n')
    A('- 15 class x region cells per month: far too few clusters for the band comparison; nothing below B4 (regions; population-implied B3).')
    A('- Rents include renewals (contract_mixed); no counts (n_underlying null, weight 1).')
    A('- 1982-98 quarterly tables (with New Kowloon) not loaded. No CPI file std/cpi/HKG.csv.\n')
    A('## Deviations from std/AREA_FORMAT.md\n')
    A('- Monthly rows: period_kind month (not in the format list); period is YYYYQn and obs_id carries the month as a suffix (|Mmm).')
    A('- x_lag_quarters null: the lag instrument is the adjacent month.')
    A('- Main rent concept contract_mixed (only concept published; allowed as main by SPEC 11.19, labelled renewal status unknown).')
    A('- Extra x_ columns kept (x_segment_label, x_statistic_detail, x_n_detail, x_subperiod, x_derived, x_flag_small_cell, x_size_class, x_unit).\n')
    A('## Open decisions\n')
    A('- Decided (SPEC 11.19-11.20): hk_rvd enters summaries at B4 only (region rows; no territory rows exist); contract_mixed rents '
      'may be main, labelled renewal status unknown.')
    A('- Whether to collapse months to quarters (mean of monthly ln averages) to fit the format\'s period kinds.')
    (Path(__file__).with_name(f'{SLUG}_REPORT.md')).write_text('\n'.join(L) + '\n', encoding='utf-8')
    log('report written')
    return out


if __name__ == '__main__':
    build()
    report()
