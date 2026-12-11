# Adapter: israel_cbs (std/SPEC.md sections 2, 9, 10; Tier 3 area records). Written 14 November 2026.
#
# What it does. Parses every edition on disk of two CBS Price Statistics Monthly tables and writes one area record per
# area x quarter x side x room band:
#   Table 4.9  Average monthly rent (NIS) of free-market dwellings, CBS rent survey, with sampling errors (NIS),
#              by residential district, big city and size group (rooms). September editions 2020-2025 + current (7/2026).
#   Table 2.2  Average price of dwellings (NIS thousand), Tax Authority transactions in the Dwellings Price Index, with the
#              number of transactions, by district, big city and rooms. March editions 2019-2025 + current (2026).
# Inputs (read only, text extraction with pypdf; nothing in the download folders is executed):
#   D:/Housing Data/worldwide_rent_price_20261113/raw/RP164/a4_9_e.pdf, aa2_2_e.pdf     (current editions, edition year 2026)
#   D:/Housing Data/il_cbs_price_tables_20261114/raw/<year>/price09a/a4_9_e.pdf         (rent editions 2020-2025)
#   D:/Housing Data/il_cbs_price_tables_20261114/raw/<year>/price03aa/aa2_2_e.pdf       (price editions 2019-2025)
# Column layout (checked against the overlapping Total lines of consecutive editions):
#   rent edition Y : (Y-2)Q4, (Y-2) annual, (Y-1)Q1..Q4, (Y-1) annual, Y Q1, Y Q2      (value, sampling error) pairs
#   price edition Y: (Y-2)Q1..Q4, (Y-2) annual, (Y-1)Q1..Q4                             (value, transactions) pairs
#   Lines with fewer than 9 pairs (cities added mid-table, e.g. Herzliya and Hadera in the 2024 price edition) are aligned
#   to the right-hand columns (verified against the 2025 edition). A pair whose value is suppressed may print only the count;
#   a count token without a preceding value is read as (suppressed, count).
# Rules.
#   - Revisions: each cell (side, area, room band, period) is kept from the LATEST edition that prints it; earlier editions'
#     values are dropped and counted ('superseded by a later edition'); x_edition records the edition kept and
#     x_revision_logdiff the log change from the earliest printed value.
#   - Provisional: the last quarter column of each edition is provisional (table notes); x_provisional = True when the kept
#     value comes from that column.
#   - Annual averages are kept only for an area x band x side whose year has no quarterly value (none qualify in practice).
#   - Rents: concept contract_stock (survey of rents in force of free-market dwellings, includes sitting tenants and imputed
#     dwellings; not new contracts), statistic mean, per dwelling, annual = 12 x monthly; se_log = sampling error / mean.
#   - Prices: concept transaction, statistic mean (no quality adjustment), per dwelling, value = 1000 x NIS thousand,
#     n_underlying = transactions. From 2022Q4 government-subsidised deals are excluded (x_subsidised_excluded).
#   - Room bands. Native labels kept in x_room_band_native. Rents: 1-2, 2.5-3, 3.5-4, 4.5+ (printed '4.5 +', '4.5-6', and
#     '5-4.5' in the 2020 edition, whose values continue the 4.5-6 band). Prices: 1-2, 2.5-3, 3.5-4, 4.5-5, 5.5-6. Matching
#     key = segment: '1-2', '2.5-3', '3.5-4', '4.5+', 'all'. Price rows 4.5-5 and 5.5-6 keep their native segment; an extra
#     price row with segment '4.5+' and source 'cbs_t22_harmonised' is the transaction-weighted mean of the two (exact for
#     arithmetic means when both cells are published; when one is suppressed the harmonised row is not formed).
# Geography: big city (CBS locality code), district (1-6), national ('IL'); codes as std/geo/israel_cbs_units.parquet.
#   Older editions print districts and cities without codes; names are mapped by section (districts vs big cities).
# Output: D:/Housing Analysis/STD_20261114/records/israel_cbs.parquet + _meta.json; std/adapters/israel_cbs_REPORT.md.
# Run from the project root: py std/adapters/israel_cbs.py
import sys, re, glob, json, time, hashlib, datetime
from pathlib import Path
import numpy as np, pandas as pd
import pypdf

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'std'))
import common

SLUG = 'israel_cbs'
ADAPTER_VERSION = '1.0 (2026-11-14)'
ISO3, CURRENCY = 'ISR', 'ILS'
GEO_LEVELS = ['big_city', 'district', 'national']
CUR = Path('D:/Housing Data/worldwide_rent_price_20261113/raw/RP164')
OLD = Path('D:/Housing Data/il_cbs_price_tables_20261114/raw')

# ---- shared area-record helpers (copied verbatim into each Tier 3 adapter; see AREA_FORMAT.md) ----------------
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


# ---- SPEC section 11 conformance (rebuild 2026-11-14) ---------------------------------------------------------
S11_COLS = ['x_main', 'x_row_role', 'period_block', 'flag_mixed_segment', 'x_pair_segment', 'flag_exclude_summary',
            'tlag_A', 'tlag_B', 'tlag_method', 'tlag_n_A', 'tlag_n_B', 'x_lag_quarters']


def spec11_section(df, levels, parent):
    """REPORT section: rows by x_row_role x side, x_main cells by level, sanity slope on x_main rows only."""
    m = df.x_main.astype(bool)
    s = ['\n## SPEC 11 conformance (rebuild 2026-11-14)\n', S11_CHANGES,
         '\nRows by x_row_role x side:\n\n', md_table(df.groupby(['x_row_role', 'side']).size().unstack(1).reset_index()),
         '\nRows by period_block x side:\n\n', md_table(df.groupby(['period_block', 'side']).size().unstack(1).reset_index()),
         '\nx_main cells by level (area x period; segment cells = area x period x segment with both sides):\n\n',
         md_table(cells_by_level(df[m])), '\nSanity slope on x_main rows only (descriptive OLS):\n\n']
    sl = []
    for lvl in levels:
        sl += sanity_slope(df, lvl, parent[lvl], m & (df.side == 'rent'), m & (df.side == 'price'))
    s.append(md_table(pd.DataFrame(sl)))
    return ''.join(s)
S11_CHANGES = ('- Added fields x_main, x_row_role, period_block, flag_mixed_segment, x_pair_segment, flag_exclude_summary, tlag_A/B, tlag_method, '
               'tlag_n_A/B, x_lag_quarters (SPEC 11). No row added or removed; values unchanged.\n'
               '- 11.6: every room-band segment kept; the engine uses segment x period effects. Main matching on the harmonised bands 1-2, 2.5-3, '
               '3.5-4, 4.5+: the 4.5+ price row (source cbs_t22_harmonised, segment 4.5+ = the harmonised band key shared with rents, transaction-weighted '
               '4.5-5 and 5.5-6) is x_main True; the native 4.5-5 and 5.5-6 price rows are x_main False, role other. All-rooms totals and the 9 '
               'annual-only fallback rows are x_main False, role other (reason appended to concept_detail).\n'
               '- 11.7: per dwelling on both sides (CBS publishes no per-m2 rent or price).\n'
               '- 11.10: price rows carry period_block cbs_pre2022Q4 / cbs_2022Q4on (subsidised deals excluded from 2022Q4); rent rows all (no rent break).\n'
               '- 11.2: no halves of any kind (tlag fields null). 11.11: x_lag_quarters 4.\n')
# ---- end SPEC 11 ------------------------------------------------------------------------------------------------

DISTRICTS = {'jerusalem': '1', 'north': '2', 'haifa': '3', 'center': '4', 'tel aviv': '5', 'south': '6'}
DIST_ALIAS = {'northern': 'north', 'southern': 'south', 'centeral': 'center', 'central': 'center'}
CITY_ALIAS = {'beit shemesh': 'bet shemesh', 'herzliya': 'herzlliya', 'petah tikva': 'petah tiqwa', 'tel aviv-yafo': 'tel aviv',
              'tel aviv - yafo': 'tel aviv', 'rishon leziyyon': 'rishon lezion', "be'er sheva": 'beer sheva'}
RENT_BANDS = {'1-2': '1-2', '2.5-3': '2.5-3', '3-2.5': '2.5-3', '3.5-4': '3.5-4', '4-3.5': '3.5-4', '4.5 +': '4.5+',
              '4.5-6': '4.5+', '5-4.5': '4.5+'}
PRICE_BANDS = {'up to 2 rooms': '1-2', '1-2': '1-2', '2.5-3': '2.5-3', '3-2.5': '2.5-3', '3.5-4': '3.5-4', '4-3.5': '3.5-4', '4.5-5': '4.5-5',
               '5-4.5': '4.5-5', '5.5-6': '5.5-6', '6-5.5': '5.5-6'}
NUMTOK = re.compile(r'^(-|[\d,]+(\.\d+)?)$')


def editions():
    E = []
    for f in sorted(OLD.glob('*/price09a/a4_9_e.pdf')): E.append(('rent', int(f.parts[-3]), f))
    E.append(('rent', 2026, CUR / 'a4_9_e.pdf'))
    for f in sorted(OLD.glob('*/price03aa/aa2_2_e.pdf')): E.append(('price', int(f.parts[-3]), f))
    E.append(('price', 2026, CUR / 'aa2_2_e.pdf'))
    return E


def columns(side, Y):
    if side == 'rent':
        return [f'{Y-2}Q4', f'{Y-2}', f'{Y-1}Q1', f'{Y-1}Q2', f'{Y-1}Q3', f'{Y-1}Q4', f'{Y-1}', f'{Y}Q1', f'{Y}Q2']
    return [f'{Y-2}Q1', f'{Y-2}Q2', f'{Y-2}Q3', f'{Y-2}Q4', f'{Y-2}', f'{Y-1}Q1', f'{Y-1}Q2', f'{Y-1}Q3', f'{Y-1}Q4']


def pairs(tokens):
    """(value, second) pairs from numeric tokens; a count without a preceding value is read as (suppressed, count)."""
    out, pend = [], None
    for t in tokens:
        isval = t == '-' or '.' in t
        if pend is None:
            if isval: pend = t
            else: out.append(('-', t))
        else:
            out.append((pend, t)); pend = None
    if pend is not None: out.append((pend, None))
    return out


def num(t):
    if t is None or t == '-': return np.nan
    return float(t.replace(',', ''))


def parse(side, Y, f, city_codes, log):
    bands = RENT_BANDS if side == 'rent' else PRICE_BANDS
    cols = columns(side, Y)
    last_q = [c for c in cols if 'Q' in c][-1]
    rows, cur, section, unknown, short = [], None, 'national', [], 0
    known_codes = set(DISTRICTS.values()) | set(city_codes.values())
    for page in pypdf.PdfReader(str(f)).pages:
        for ln in page.extract_text().split('\n'):
            ln = ln.strip()
            if not ln: continue
            if ln.startswith('Residential Districts'): section = 'district'; continue
            if ln.startswith('Big cities'): section = 'city'; continue
            toks = ln.split()
            # split into leading label and trailing numeric tokens
            k = len(toks)
            while k > 0 and NUMTOK.match(toks[k - 1]): k -= 1
            label, nums = ' '.join(toks[:k]), toks[k:]
            if not nums: continue
            band = None
            for bl in sorted(bands, key=len, reverse=True):
                if ln.startswith(bl + ' '):
                    band = bl; nums = ln[len(bl) + 1:].split(); break
            if band is not None:
                if cur is None: continue
                band_lab = band
            else:
                # area header: 'Total', '<name> - <code>', '<name> -<code>', or '<name>' (older editions)
                code = None
                if label == 'Total':
                    code, lvl = 'IL', 'national'
                elif len(nums) > 1 and nums[0] == '-' and re.match(r'^\d+$', nums[1]) and nums[1] in known_codes:
                    code = nums[1]; nums = nums[2:]
                    lvl = 'district' if len(code) == 1 else 'big_city'
                else:
                    m2 = re.match(r"^(.*?)\s*-(\d+)$", label)
                    if m2 and m2.group(2) in known_codes:
                        code = m2.group(2); lvl = 'district' if len(code) == 1 else 'big_city'
                    else:
                        name = label.replace(' District', '').strip().lower()
                        name = CITY_ALIAS.get(name, name)
                        name = DIST_ALIAS.get(name, name) if section in ('national', 'district') else name
                        if section in ('national', 'district') and name in DISTRICTS:
                            code, lvl = DISTRICTS[name], 'district'
                        elif section == 'city' and name in city_codes:
                            code, lvl = city_codes[name], 'big_city'
                        else:
                            if re.search(r'[A-Za-z]', label) and len(nums) >= 8:
                                unknown.append(label); cur = None
                            continue
                cur = (lvl, code); band_lab = 'all'
            pr = pairs(nums)
            if len(pr) > len(cols) or len(pr) < 4:
                continue
            if len(pr) < len(cols): short += 1
            pr = [(None, None)] * (len(cols) - len(pr)) + pr
            for c, (v, s) in zip(cols, pr):
                if v is None and s is None: continue
                rows.append(dict(side=side, edition=Y, area_level=cur[0], object_id=cur[1], band_native=band_lab, period=c,
                                 value=num(v), second=num(s), provisional=(c == last_q), file=str(f)))
    log(f'{side} edition {Y}: {len(rows)} cells, short lines {short}, unknown labels {sorted(set(unknown))[:8]}')
    return rows, short, sorted(set(unknown))


def build():
    T0 = time.time()
    def log(*a): print(f'[{time.time()-T0:5.0f}s]', *a, flush=True)
    cfg = common.load_config(SLUG)
    U = pd.read_parquet(ROOT / 'std' / 'geo' / f'{SLUG}_units.parquet')
    city = U[U.level == 'big_city']
    city_codes = {n.lower(): c for n, c in zip(city.unit_name, city.unit_code)}
    city_dist = dict(zip(city.unit_code, city.parent_district))
    sources, raw, shorts, unknowns = {}, [], {}, {}
    for side, Y, f in editions():
        sources[str(f)] = dict(sha256=sha256(f), bytes=f.stat().st_size, side=side, edition=Y)
        r, s, u = parse(side, Y, f, city_codes, log)
        raw += r; shorts[f'{side} {Y}'] = s; unknowns[f'{side} {Y}'] = u
    R = pd.DataFrame(raw)
    dropped = {}
    # checks: column map against the anchors used by intl/asia_mena_area/area_snapshots_v2.py
    a1 = R[(R.side == 'rent') & (R.edition == 2026) & (R.object_id == 'IL') & (R.band_native == 'all') & (R.period == '2025')].value
    a2 = R[(R.side == 'price') & (R.edition == 2026) & (R.object_id == 'IL') & (R.band_native == 'all') & (R.period == '2024')].second
    assert abs(a1.iloc[0] - 4919.3) < 0.01 and int(a2.iloc[0]) == 81199, 'column map anchors'
    R['segment'] = np.where(R.band_native == 'all', 'all',
                            np.where(R.side == 'rent', R.band_native.map(RENT_BANDS), R.band_native.map(PRICE_BANDS)))
    assert R.segment.notna().all()
    # revisions: keep latest edition per cell (cells with a printed value, or a printed count for prices)
    R['has'] = R.value.notna()
    key = ['side', 'area_level', 'object_id', 'segment', 'period']
    R = R.sort_values(key + ['edition'])
    R['n_editions'] = R.groupby(key).edition.transform('size')
    first_val = R[R.has].groupby(key).value.first().rename('first_value')
    latest = R.groupby(key).tail(1).merge(first_val, on=key, how='left')
    dropped['superseded by a later edition (revisions and repeats)'] = int(len(R) - len(latest))
    latest['x_revision_logdiff'] = np.log(latest.value / latest.first_value)
    nsup = int(latest.value.isna().sum())
    dropped['suppressed in the latest edition (value not published; counts kept in meta only)'] = nsup
    L = latest[latest.value.notna()].copy()
    # annual averages: keep only where no quarter exists for that year (area x band x side)
    L['is_annual'] = ~L.period.str.contains('Q')
    L['year'] = L.period.str[:4]
    qy = L[~L.is_annual][['side', 'area_level', 'object_id', 'segment', 'year']].drop_duplicates().assign(hasq=True)
    L = L.merge(qy, on=['side', 'area_level', 'object_id', 'segment', 'year'], how='left')
    drop_ann = L.is_annual & L.hasq.notna()
    dropped['annual average where quarters exist'] = int(drop_ann.sum())
    L = L[~drop_ann].copy()
    # harmonised 4.5+ price rows (transaction-weighted mean of 4.5-5 and 5.5-6, both published)
    P = L[(L.side == 'price') & L.segment.isin(['4.5-5', '5.5-6'])]
    H = P.pivot_table(index=['area_level', 'object_id', 'period'], columns='segment', values=['value', 'second'], aggfunc='first')
    H.columns = [f'{a}_{b}' for a, b in H.columns]
    H = H.dropna(subset=['value_4.5-5', 'value_5.5-6', 'second_4.5-5', 'second_5.5-6']).reset_index()
    H['value'] = (H['value_4.5-5'] * H['second_4.5-5'] + H['value_5.5-6'] * H['second_5.5-6']) / (H['second_4.5-5'] + H['second_5.5-6'])
    H['second'] = H['second_4.5-5'] + H['second_5.5-6']
    ed = P.groupby(['area_level', 'object_id', 'period']).agg(edition=('edition', 'max'), provisional=('provisional', 'max')).reset_index()
    H = H.merge(ed, on=['area_level', 'object_id', 'period'])
    H['side'] = 'price'; H['segment'] = '4.5+'; H['band_native'] = '4.5-5 + 5.5-6 (transaction-weighted)'; H['harm'] = True
    L['harm'] = False
    L = pd.concat([L, H[['side', 'area_level', 'object_id', 'segment', 'band_native', 'period', 'value', 'second', 'edition', 'provisional', 'harm']]], ignore_index=True)
    # map to records
    rent = L.side == 'rent'
    df = pd.DataFrame(dict(
        object_id=L.object_id, area_level=L.area_level, side=L.side,
        concept=np.where(rent, 'contract_stock', 'transaction'),
        concept_detail=np.where(rent, 'CBS rent survey of free-market dwellings incl. sitting tenants, imputed (rents in force, not new contracts)',
                                np.where(L.period >= '2022Q4', 'Tax Authority transactions in the Dwellings Price Index; subsidised deals excluded from 2022Q4',
                                         'Tax Authority transactions in the Dwellings Price Index; subsidised deals included (before 2022Q4)')),
        source=np.where(rent, 'cbs_t49', np.where(L.harm, 'cbs_t22_harmonised', 'cbs_t22')),
        segment=L.segment, type=None, period=L.period,
        period_kind=np.where(L.period.str.contains('Q'), 'quarter', 'year'),
        statistic='mean', unit_of_measure='per_dwelling',
        value_nominal=np.where(rent, 12 * L.value, 1000 * L.value),
        n_underlying=np.where(rent, np.nan, L.second),
        n_kind=np.where(rent, 'survey_dwellings', 'sales'),
        quality_adjustment=np.where(L.segment == 'all', 'none', 'mix'),
        se_log=np.where(rent, L.second / L.value, np.nan),
        x_edition=L.edition.astype(int), x_provisional=L.provisional.astype(bool),
        x_room_band_native=L.band_native, x_revision_logdiff=L.get('x_revision_logdiff'),
        x_subsidised_excluded=np.where(rent, None, L.period >= '2022Q4'),
    ))
    df['geo_national'] = 'IL'
    df['geo_district'] = np.where(df.area_level == 'district', df.object_id,
                                  np.where(df.area_level == 'big_city', df.object_id.map(city_dist), None))
    df['geo_big_city'] = np.where(df.area_level == 'big_city', df.object_id, None)
    nomap = df[(df.area_level == 'big_city') & df.geo_district.isna()].object_id.unique()
    assert len(nomap) == 0, f'cities without district: {nomap}'
    # SPEC 11: x_main = quarterly rent rows (room bands) and quarterly price rows of bands 1-2, 2.5-3, 3.5-4 (cbs_t22) and the
    # harmonised 4.5+ row (cbs_t22_harmonised); native price bands 4.5-5 / 5.5-6, all-rooms totals and annual-only fallback
    # rows are x_main False (role 'other'). Per dwelling on both sides (11.7: CBS publishes no per-m2 values).
    q = df.period_kind == 'quarter'
    native_big = (df.side == 'price') & df.segment.isin(['4.5-5', '5.5-6'])
    df['x_main'] = q & (df.segment != 'all') & ~native_big
    df['x_row_role'] = np.where(df.x_main, 'main', 'other')
    why = np.where(native_big, 'native price band (rents publish 4.5+ only; combined into the harmonised 4.5+ price row)',
                   np.where(df.segment == 'all', 'all-rooms total (room bands are the main segments, 11.6)',
                            np.where(~q, 'annual-only fallback (every quarter suppressed; quarterly rows are the main grid)', '')))
    df['concept_detail'] = np.where(df.x_main, df.concept_detail, df.concept_detail + ' | x_main False: ' + why)
    df['period_block'] = np.where(df.side == 'price', np.where(df.period >= '2022Q4', 'cbs_2022Q4on', 'cbs_pre2022Q4'), 'all')
    df['flag_mixed_segment'] = False; df['x_pair_segment'] = df.segment; df['flag_exclude_summary'] = False
    for c in ['tlag_A', 'tlag_B', 'tlag_method', 'tlag_n_A', 'tlag_n_B']: df[c] = None
    df['x_lag_quarters'] = 4
    df, info = finalize(df, common, cfg, 'district')
    info['short_lines_right_aligned'] = shorts; info['unmatched_area_labels'] = unknowns
    path, meta = write_outputs(df, info, sources, dropped, {'notes': cfg['notes']})
    log('wrote', path, len(df))
    report(df, meta, dropped, shorts, unknowns, latest)
    return path


def report(df, meta, dropped, shorts, unknowns, latest):
    s = [f'# israel_cbs adapter report ({ADAPTER_VERSION})\n',
         'Area records (Tier 3) from CBS Price Statistics Monthly Table 4.9 (average rents, rent survey) and Table 2.2 (average dwelling '
         'prices, Tax Authority transactions), every edition on disk. Adapter: `std/adapters/israel_cbs.py`; config `std/configs/israel_cbs.json`; '
         f'records `D:/Housing Analysis/STD_20261114/records/israel_cbs.parquet` (sha256 {meta["records_sha256"][:16]}...).\n',
         '## Sources\n', md_table(pd.DataFrame([dict(file=k.replace('D:/Housing Data/', ''), side=v['side'], edition=v['edition'], bytes=v['bytes'], sha256=v['sha256'][:16] + '...') for k, v in meta['sources'].items()])),
         '\n## Rows\n', f'Total rows: {len(df):,}.\n\n',
         md_table(df.groupby(['side', 'source', 'concept', 'area_level']).agg(rows=('obs_id', 'size'), periods=('period', 'nunique'),
                  first=('period', 'min'), last=('period', 'max'), areas=('object_id', 'nunique')).reset_index()),
         '\nRows by segment:\n\n', md_table(df.groupby(['side', 'segment']).size().unstack(0).reset_index()),
         '\nRows by kept edition:\n\n', md_table(df.groupby(['side', 'x_edition']).size().unstack(0).reset_index()),
         f'\nProvisional values kept (last quarter of the kept edition): {int(df.x_provisional.sum())} rows '
         f'({", ".join(sorted(df[df.x_provisional].period.unique()))}).\n',
         '\n## Cells by level (area x quarter; annual rows none)\n', md_table(cells_by_level(df[df.period_kind == 'quarter'])),
         '\n## Dropped rows by reason\n', md_table(pd.DataFrame([dict(reason=k, rows=v) for k, v in dropped.items()])),
         f'\nShort lines right-aligned (cities added mid-table): {shorts}. Unmatched area labels: {unknowns}.\n',
         '\nRevisions: absolute log change between the earliest and the kept printed value, cells printed in more than one edition:\n\n']
    rv = latest[(latest.n_editions > 1) & latest.x_revision_logdiff.notna()]
    s.append(md_table(rv.assign(a=rv.x_revision_logdiff.abs()).groupby('side').a.describe(percentiles=[.5, .9, .99]).round(4).reset_index()))
    s += ['\n## Instruments\n',
          '- Split halves: not possible (published cell means only; no records).\n',
          '- Other-period lags of the same area x band (e.g. four quarters earlier) are possible on both sides. The rent survey is a panel of '
          'dwellings with imputation, so a lagged rent shares dwellings with the current rent (not an independent repeat). Prices are averages of '
          'different transactions in each quarter (independent repeats, composition varies).\n',
          '- Published rent sampling errors (se_log) allow a reliability correction of the rent side.\n',
          '\n## Sanity slope (descriptive OLS across areas, not a result)\n',
          'ln rent (annual, per dwelling) on ln price (per dwelling), main rows: rents cbs_t49; prices cbs_t22 for bands 1-2, 2.5-3, 3.5-4 and '
          'cbs_t22_harmonised for 4.5+; quarters only; room band = segment (excluding "all").\n\n']
    rm = (df.side == 'rent') & (df.segment != 'all') & (df.period_kind == 'quarter')
    pm = (df.side == 'price') & (df.segment.isin(['1-2', '2.5-3', '3.5-4', '4.5+'])) & (df.period_kind == 'quarter') & (df.source != 'cbs_t22') | \
         ((df.side == 'price') & df.segment.isin(['1-2', '2.5-3', '3.5-4']) & (df.period_kind == 'quarter'))
    sl = sanity_slope(df, 'big_city', 'geo_district', rm, pm) + sanity_slope(df, 'district', 'geo_national', rm, pm)
    q25 = df.period.str.startswith('2025')
    sl += [dict(d, comparison=d['comparison'] + ' [2025 quarters only, ledger window]') for d in sanity_slope(df, 'big_city', 'geo_district', rm & q25, pm & q25)]
    s.append(md_table(pd.DataFrame(sl)))
    s += ['\n## Comparison with results/ledger/israel_cbs.csv (PROTOCOL_V2, 2025Q1-Q4 only, IV with 2024 annual values)\n',
          md_table(ledger_top(SLUG)),
          '\nThe ledger used the current editions only (271 city x band x quarter cells, 2025Q1-Q4). The records now span the earlier editions '
          'as well; the OLS slopes above are descriptive and not comparable to the ledger IV rows.\n',
          '\n## Problems\n',
          '- Rent concept: the rent survey measures rents in force of a dwelling panel (sitting tenants included, imputed dwellings), recorded as contract_stock; '
          'not new-contract rents.\n',
          '- Room bands differ: prices 4.5-5 and 5.5-6 against rents 4.5+; the harmonised 4.5+ price row needs both cells published (suppressed 5.5-6 cells '
          'remove the harmonised row; no imputation).\n',
          '- Price composition: no quality adjustment within band; government-subsidised deals excluded from 2022Q4 (break in the price series at 2022Q4; flag x_subsidised_excluded).\n',
          '- City coverage (all-rooms rows): rents 14 cities 2018Q4-2019Q4, 15 cities 2020Q1-2022Q4, 18 from 2023Q1 (Bet Shemesh, Herzliya, Hadera added); '
          'prices 16 cities 2019Q1-2022Q4, 18 from 2023Q1. The 2020 rent edition does carry city lines (contrary to the download SOURCE.md); the 2019-2020 '
          'price editions carry national and district lines only (district names without codes, matched by name). Matched city quarters: 2019Q1-2025Q4.\n',
          '- A few year rows (period_kind year) remain where every quarter of an area x band was suppressed but the annual average was published '
          '(9 rows, mostly 1-2 and 5.5-6 rooms); they do not match quarterly rents.\n',
          '- Editions are September (rents) and March (prices) issues; quarters printed only in an issue not on disk are missing, and the last quarter of each '
          'edition is provisional (x_provisional). Kept values are from the latest edition printing the cell.\n',
          '- Text extraction: lines with suppressed values may drop the dash; handled by the pairing rule (count without value = suppressed). Lines of cities '
          'added mid-table are right-aligned (checked for Herzliya against the 2025 edition).\n',
          '\n## Open decisions\n',
          '- Whether the 4.5+ match should use the harmonised price row (current) or price 4.5-5 only.\n',
          '- Whether to treat the 2022Q4 subsidised-deal exclusion as a break (period effects absorb level shifts; area-specific shifts remain).\n',
          '- Which other-period lag to use as the price instrument for area IV (4 quarters keeps rolling overlap out; prices are not rolling).\n']
    s.append(spec11_section(df, ['big_city', 'district'], {'big_city': 'geo_district', 'district': 'geo_national'}))
    (ROOT / 'std' / 'adapters' / f'{SLUG}_REPORT.md').write_text(''.join(s), encoding='ascii', errors='replace')


if __name__ == '__main__':
    build()
