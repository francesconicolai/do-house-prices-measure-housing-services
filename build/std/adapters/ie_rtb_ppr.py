# Adapter ie_rtb_ppr (std/SPEC.md sections 2, 9, 10): Ireland, area records (Tier 3).
# OUTPUT LAYOUT: std/AREA_FORMAT.md including the SPEC 11 fields. finish() converts the working columns described below (area_id, statistic detail, segment label, subperiod, derived, flag_small_cell) into the standard columns; the old names survive as x_ columns. spec11() sets x_main, x_row_role and the segment-pairing flags.
#   Rents: RTB Average Monthly Rent Report via CSO PxStat (CC BY 4.0, credit CSO and RTB): RIH02 (half-years 2008H1-2025H2) and
#     RIA02 (calendar years 2008-2025), average monthly rent of tenancies registered in the period by 446 RTB locations x property
#     type x bedrooms (D:/Housing Data/ie_ppr/raw/cso_pxstat/rents/). Registrations mix new lettings and renewals, so the
#     concept is contract_mixed; Rent Pressure Zone caps apply from 2017 (nationwide from Dec 2021).
#   Prices: PSRA Residential Property Price Register, D:/Housing Data/ie_ppr/raw/ppr/extracted/PPR-ALL.csv, rebuilt here
#     (SPEC 11.18, no pre-trim; see read_sales below): full market price, VAT-exclusive prices x 1.135, sale years 2010-2025,
#     multi-unit rows dropped; address half = md5(normalised address) mod 2; RTB fine location by address tokens and Dublin
#     district by Eircode routing key or DUBLIN n (rules of intl/ireland/ie_build.py, re-implemented).
# Writes D:/Housing Analysis/STD_20261114/records/ie_rtb_ppr.parquet (+ _meta.json) and std/adapters/ie_rtb_ppr_REPORT.md.
#
# Area record fields as in std/adapters/anz_area_vic.py (header there). Definitions:
# - Rent rows (derived False): value_log = ln(12 x average monthly rent), statistic 'arithmetic_mean' (a log of a mean, so
#   value_log_mean and value_log_median are null); n_underlying not published (null; no weights). RIH02 rows have subperiod H1 or
#   H2, RIA02 rows 'calendar year'. Segments property type x bedrooms as published, incl. totals and the range cells
#   '1 to 2 bed', '1 to 3 bed'. type house (detached, semi-detached, terrace), flat (apartment, other flats), null for totals.
#   quality_adjustment none for 'All property types x All bedrooms', else mix. Location kinds: fine (town or city
#   neighbourhood, 'Name, County' or 'Name, Dublin n'), Dublin postal district ('Dublin n' -> Dnn), county, county town or city
#   ('<County> Town/City'; no std/geo unit). No rent split halves: H1 and H2 are different registrations (an other-wave
#   instrument), recorded as such, not as half_A/half_B.
# - Price rows (derived True: built here from records): mean ln price (statistic 'mean_ln_price', value_log_mean), n_underlying =
#   sales, half_A / half_B = mean ln price in the two address halves (half_kind 'random halves of addresses'), by area x year
#   (subperiod 'calendar year') and area x half-year (subperiod H1/H2). Segments: all sales (quality_adjustment none) and the
#   four new/second-hand x apartment-flag strata (mix). Levels: RTB fine location, Dublin postal district (D01-D24, D06W),
#   county, NUTS3 region (the build's region code), national.
# Run from the project root: py std/adapters/ie_rtb_ppr.py
from __future__ import annotations
import json, re, sys, time
from pathlib import Path
import numpy as np
import pandas as pd

H = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(H / 'std'))
from common import validate_records, load_config, file_sha256, attach_bands, RECORDS_DIR, BANDS, drop_singletons, fwl_residuals, ols_slope  # noqa: E402

ADAPTER_VERSION = '1.0 (2026-11-14)'
SLUG = 'ie_rtb_ppr'
RENTS = Path('D:/Housing Data/ie_ppr/raw/cso_pxstat/rents/')
PPR_RAW = Path('D:/Housing Data/ie_ppr/raw/ppr/extracted/PPR-ALL.csv')
GEO = ['geo_rtb_fine_location', 'geo_dublin_postal_district', 'geo_county', 'geo_nuts3_region', 'geo_national']
REGION = {**{c: 'Border' for c in ['Cavan', 'Donegal', 'Leitrim', 'Monaghan', 'Sligo']}, **{c: 'West' for c in ['Galway', 'Mayo', 'Roscommon']},
          **{c: 'Mid-West' for c in ['Clare', 'Limerick', 'Tipperary']}, **{c: 'South-East' for c in ['Carlow', 'Kilkenny', 'Waterford', 'Wexford']},
          **{c: 'South-West' for c in ['Cork', 'Kerry']}, 'Dublin': 'Dublin', **{c: 'Mid-East' for c in ['Kildare', 'Meath', 'Wicklow', 'Louth']},
          **{c: 'Midland' for c in ['Laois', 'Longford', 'Offaly', 'Westmeath']}}
COUNTIES = sorted(REGION)
VALID_DIST = {f'D{i:02d}' for i in list(range(1, 21)) + [22, 24]} | {'D06W'}
T0 = time.time()


def log(*a):
    print(f'[{time.time() - T0:6.0f}s]', *a, flush=True)


def loc_info(L):
    if L in COUNTIES:
        return dict(kind='county', county=L, dist=None)
    m = re.fullmatch(r'Dublin (\d{1,2})(W?)', L)
    if m:
        return dict(kind='dublin_postal_district', county='Dublin', dist='D' + m.group(1).zfill(2) + m.group(2))
    if ',' in L:
        nm, par = [x.strip() for x in L.rsplit(',', 1)]
        m = re.fullmatch(r'Dublin (\d{1,2})(W?)', par)
        if m:
            return dict(kind='rtb_fine_location', county='Dublin', dist='D' + m.group(1).zfill(2) + m.group(2))
        return dict(kind='rtb_fine_location', county=par, dist=None)
    m = re.fullmatch(r'(.+) (Town|City)', L)
    if m:
        return dict(kind='county_town', county=m.group(1), dist=None)
    return dict(kind='other', county=None, dist=None)


# ---------------------------------------------------------------------------------------------------------------------
# PPR sale records rebuilt from PPR-ALL.csv (SPEC 11.18: no pre-trim). Address parsing and RTB-location matching re-implement
# intl/ireland/ie_build.py (read, not imported). Steps: full market price only; VAT-exclusive (new dwelling) prices x 1.135;
# sale years 2010-2025 (2026 incomplete, 11.12); price > 0; repeated date-price-county-last-token rows (multi-unit and
# pro-rata sales, SPEC 10.16) dropped. No price-range filter and no percentile trim (the engine trims).
# ---------------------------------------------------------------------------------------------------------------------
DIST_RE = re.compile(r'\bDUBLIN\s*(\d{1,2})\s*(W)?\b')


def _norm(x):
    x = str(x).upper().replace('-', ' ')
    x = re.sub(r"[.'\"`]", '', x)
    return re.sub(r'\s+', ' ', x).strip()


def read_sales(LI, drops):
    import hashlib
    d = pd.read_csv(PPR_RAW, encoding='cp1252', dtype=str)
    d.columns = ['date', 'address', 'county', 'eircode', 'price', 'nfmp', 'vatex', 'desc', 'size']
    n0 = len(d)
    n = len(d); d = d.drop_duplicates()
    drops['price: exact duplicate PPR rows (SPEC 10.7)'] = n - len(d)
    d['sale_date'] = pd.to_datetime(d.date, format='%d/%m/%Y', errors='coerce')
    d['price'] = pd.to_numeric(d.price.str.replace(r'[^0-9.]', '', regex=True), errors='coerce')
    n = len(d); d = d[d.nfmp.eq('No')].copy()
    drops['price: flagged Not Full Market Price'] = n - len(d)
    d['newb'] = d.desc.str.contains('New|Nua', regex=True, na=False).astype(int)
    d.loc[d.vatex.eq('Yes'), 'price'] *= 1.135
    n = len(d); d = d[d.sale_date.dt.year.between(2010, 2025) & (d.price > 0)].copy()
    drops['price: sale year outside 2010-2025 (2026 incomplete) or price missing'] = n - len(d)
    toks, dists, apts, pids = [], [], [], []
    for addr, county in zip(d.address.values, d.county.values):
        a = _norm(addr); cu = str(county).upper()
        dist = None
        for m in DIST_RE.finditer(a):
            dist = 'D' + m.group(1).zfill(2) + ('W' if m.group(2) else '')
        a2 = DIST_RE.sub(',', a)
        tk = [t.strip() for t in a2.split(',') if t.strip()]
        drop = {cu, f'CO {cu}', f'COUNTY {cu}', f'CO{cu}', 'IRELAND'}
        tk = [t for t in tk if t not in drop and not re.fullmatch(r'(CO|COUNTY) ' + re.escape(cu), t)]
        toks.append(tk); dists.append(dist); apts.append(int(bool(re.search(r'\b(APT|APARTMENT|APARTMENTS|FLAT|UNIT)\b', a))))
        pids.append(cu + '|' + ' '.join(a.split()))
    d['toks'], d['dist_txt'], d['apt'], d['pid'] = toks, dists, apts, pids
    d['last'] = [t[-1] if t else '~' for t in d.toks]
    g = d.groupby(['sale_date', 'price', 'county', 'last']).pid.transform('size')
    n = len(d); d = d[g.eq(1)].copy()
    drops['price: repeated date-price within county x last address token (multi-unit / pro-rata sales, SPEC 10.16)'] = n - len(d)
    rk = d.eircode.fillna('').str.upper().str.replace(' ', '').str[:3]
    d['dist_rk'] = np.where(rk.str.match(r'^D\d\d$') | rk.eq('D6W'), rk.where(~rk.eq('D6W'), 'D06W'), None)
    d['dist'] = np.where(d.county.eq('Dublin'), pd.Series(d.dist_rk, index=d.index).fillna(pd.Series(d.dist_txt, index=d.index)).values, None)
    fine = LI[LI.kind == 'rtb_fine_location'].copy()
    fine['name'] = fine['loc'].map(lambda L: _norm(L.rsplit(',', 1)[0]))
    byc = {}
    for loc, cty, dst, nm in zip(fine['loc'], fine.county, fine.dist, fine['name']):
        byc.setdefault(cty, {}).setdefault(nm, []).append((loc, dst))
    dub = fine[fine.county == 'Dublin']
    amb = set(dub.groupby('name').filter(lambda z: len(z) > 1)['name'])

    def match(tk, county, dist):
        G = byc.get(county)
        if G is None or not tk:
            return None
        best, bpos = None, -1
        for i, t in enumerate(tk):
            cands = [t]
            if i == len(tk) - 1:
                w = t.split(); cands += [' '.join(w[k:]) for k in range(1, len(w)) if len(' '.join(w[k:])) >= 5]
            for c in cands:
                for loc, ld in G.get(c, []):
                    if county == 'Dublin':
                        if c in amb:
                            if dist is None or ld != dist:
                                continue
                        elif ld is not None and dist is not None and ld != dist:
                            continue
                    if i > bpos:
                        best, bpos = loc, i
        return best
    d['fine'] = [match(t, c, ds) for t, c, ds in zip(d.toks, d.county, d.dist)]
    d['half'] = d.pid.map(lambda x: int(hashlib.md5(x.encode()).hexdigest()[:8], 16) % 2)
    d['region'] = d.county.map(REGION)
    d['yr'] = d.sale_date.dt.year
    d['lp'] = np.log(d.price)
    drops['price: PPR rows read'] = n0
    return d[['pid', 'sale_date', 'yr', 'price', 'lp', 'newb', 'apt', 'county', 'region', 'dist', 'fine', 'half']].reset_index(drop=True)


def read_rents():
    out = []
    for tab, tcol, sub in [('RIH02', 'HalfYear', None), ('RIA02', 'Year', 'calendar year')]:
        R = pd.read_csv(RENTS / f'{tab}.csv', low_memory=False)
        R = R.rename(columns={tcol: 't', 'Number of Bedrooms': 'beds', 'Property Type': 'ptype', 'Location': 'loc'})
        R['loc'] = R['loc'].str.strip().str.replace(r'\s+,', ',', regex=True)
        R['tab'] = tab
        R['yr'] = R.t.astype(str).str[:4].astype(int)
        R['sub'] = sub if sub else R.t.astype(str).str[-2:]
        out.append(R[['tab', 'yr', 'sub', 'beds', 'ptype', 'loc', 'VALUE']])
    return pd.concat(out, ignore_index=True)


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
    drops = {}
    r = read_rents()
    n = len(r); r = r[pd.to_numeric(r.VALUE, errors='coerce') > 0].copy()
    drops['rent: suppressed or missing cells (no value)'] = n - len(r)
    r['VALUE'] = pd.to_numeric(r.VALUE)
    LI = pd.DataFrame([dict(loc=L, **loc_info(L)) for L in r['loc'].unique()])
    assert (LI.kind != 'other').all(), LI[LI.kind == 'other']
    r = r.merge(LI, on='loc')
    r['date'] = pd.to_datetime(r.yr.astype(str) + np.where(r['sub'] == 'H2', '-07-01', '-01-01'))
    r['seg'] = r.ptype + '|' + r.beds
    typ = r.ptype.map({'Detached house': 'house', 'Semi detached house': 'house', 'Terrace house': 'house', 'Apartment': 'flat', 'Other flats': 'flat'})
    beds = r.beds.map({'One bed': 1, 'Two bed': 2, 'Three bed': 3, 'Four plus bed': 4})
    aid = np.where(r.kind == 'dublin_postal_district', r.dist, np.where(r.kind == 'county', r.county, r['loc']))
    R = pd.DataFrame({'obs_id': 'R|' + r.tab + '|' + r['loc'] + '|' + r.yr.astype(str) + r['sub'] + '|' + r.seg, 'area_level': r.kind,
                      'area_id': aid, 'side': 'rent', 'concept': 'contract_mixed', 'period': r.yr.astype(str), 'date': r.date,
                      'subperiod': r['sub'], 'segment': r.seg, 'type': typ, 'bedrooms': beds, 'statistic': 'arithmetic_mean',
                      'value_log': np.log(12 * r.VALUE), 'value_nominal': 12 * r.VALUE, 'currency': 'EUR', 'n_underlying': np.nan,
                      'n_kind': 'not published (tenancies registered in the period; cells suppressed when thin)',
                      'quality_adjustment': np.where((r.ptype == 'All property types') & (r.beds == 'All bedrooms'), 'none', 'mix'),
                      'derived': False, 'flag_small_cell': False, 'weight': 1.0,
                      'geo_rtb_fine_location': np.where(r.kind == 'rtb_fine_location', r['loc'], None),
                      'geo_dublin_postal_district': r.dist, 'geo_county': r.county, 'geo_nuts3_region': r.county.map(REGION),
                      'geo_national': 'IE', 'x_rtb_location': r['loc'], 'x_table': r.tab})
    log('rent rows', len(R), R.area_level.value_counts().to_dict())
    # prices
    S = read_sales(LI, drops)
    S['date'] = pd.to_datetime(S.sale_date)
    S['hy'] = np.where(S.date.dt.month <= 6, 'H1', 'H2')
    S['dist_ok'] = S.dist.where(S.dist.isin(VALID_DIST))
    S['stratum'] = np.where(S.newb == 1, 'new', 'second-hand') + np.where(S.apt == 1, ' apartment-flag', ' no apartment-flag')
    n_dist_bad = int((S.dist.notna() & S.dist_ok.isna()).sum())
    P = []
    levels = [('rtb_fine_location', 'fine'), ('dublin_postal_district', 'dist_ok'), ('county', 'county'), ('nuts3_region', 'region'), ('national', None)]
    for segname, sel in [('all sales', None)] + [(s, s) for s in sorted(S.stratum.unique())]:
        X = S if sel is None else S[S.stratum == sel]
        for lvl, key in levels:
            Y = X if key is None else X[X[key].notna()]
            area = pd.Series('IE', index=Y.index) if key is None else Y[key]
            for subp, tkey in [('calendar year', None), ('half-year', 'hy')]:
                keys = [area.rename('area'), Y.yr] + ([Y[tkey].rename('sub')] if tkey else [])
                g = Y.groupby(keys).lp.agg(['mean', 'size'])
                h = Y.groupby(keys + [Y.half]).lp.agg(['mean', 'size']).unstack('half')
                h.columns = [f'{a}{b}' for a, b in h.columns]
                g = g.join(h).reset_index()
                if 'sub' not in g:
                    g['sub'] = 'calendar year'
                G = pd.DataFrame({'obs_id': 'P|' + lvl + '|' + g.area + '|' + g.yr.astype(str) + g['sub'] + '|' + segname,
                                  'area_level': lvl, 'area_id': g.area, 'side': 'price', 'concept': 'transaction',
                                  'period': g.yr.astype(str),
                                  'date': pd.to_datetime(g.yr.astype(str) + np.where(g['sub'] == 'H2', '-07-01', '-01-01')),
                                  'subperiod': g['sub'], 'segment': segname,
                                  'type': 'flat' if 'apartment-flag' in segname and 'no ' not in segname else (None if sel is None else 'house'),
                                  'statistic': 'mean_ln_price', 'value_log': g['mean'], 'value_log_mean': g['mean'],
                                  'value_nominal': np.exp(g['mean']), 'currency': 'EUR', 'n_underlying': g['size'],
                                  'n_kind': 'market sales (PPR records)', 'quality_adjustment': 'none' if sel is None else 'mix',
                                  'half_A': g.get('mean0'), 'half_B': g.get('mean1'), 'half_kind': 'random halves of addresses (md5 of normalised address mod 2)',
                                  'derived': True, 'flag_small_cell': g['size'] < 10, 'weight': g['size'].astype(float),
                                  'geo_national': 'IE', 'x_n_half_A': g.get('size0'), 'x_n_half_B': g.get('size1')})
                P.append((lvl, G))
    meta_f = pd.DataFrame([dict(loc=L, **loc_info(L)) for L in LI['loc']]).set_index('loc')
    out = []
    for lvl, G in P:
        if lvl == 'rtb_fine_location':
            G['geo_rtb_fine_location'] = G.area_id
            G['geo_county'] = G.area_id.map(meta_f.county); G['geo_dublin_postal_district'] = G.area_id.map(meta_f.dist)
        elif lvl == 'dublin_postal_district':
            G['geo_dublin_postal_district'] = G.area_id; G['geo_county'] = 'Dublin'
        elif lvl == 'county':
            G['geo_county'] = G.area_id
        elif lvl == 'nuts3_region':
            G['geo_nuts3_region'] = G.area_id
        if lvl in ('rtb_fine_location', 'dublin_postal_district', 'county'):
            G['geo_nuts3_region'] = G.geo_county.map(REGION)
        out.append(G)
    Pdf = pd.concat(out, ignore_index=True)
    log('price rows', len(Pdf))
    df = pd.concat([R, Pdf], ignore_index=True)
    # std/AREA_FORMAT.md: half-year values become time halves (tlag_A = H1, tlag_B = H2) of the annual rows (SPEC 11.2); the
    # half-year rows themselves are not kept. Rents: RIA02 annual row <- RIH02 H1/H2 of the same location x segment x year.
    # Prices: annual mean ln price <- Jan-Jun and Jul-Dec means (with counts).
    df['k'] = df.side + '|' + df.area_level + '|' + df.area_id.astype(str) + '|' + df.segment + '|' + df.period
    hy = df[df.subperiod.isin(['H1', 'H2'])]
    for h, col in [('H1', 'tlag_A'), ('H2', 'tlag_B')]:
        x = hy[hy.subperiod == h].drop_duplicates('k').set_index('k')
        df[col] = df.k.map(x.value_log)
        df[col.replace('tlag_', 'tlag_n_')] = df.k.map(x.n_underlying)
    drops['half-year rows folded into tlag_A/tlag_B of the annual rows (RIH02 rents, half-year price means)'] = int(len(hy))
    ann = df.subperiod == 'calendar year'
    drops['half-year rent cells with no annual RIA02 row (lost when folding)'] = int(len(set(hy.loc[hy.side == 'rent', 'k']) - set(df.loc[ann & (df.side == 'rent'), 'k'])))
    df = df[ann].drop(columns='k').reset_index(drop=True)
    rent = df.side == 'rent'
    df['tlag_method'] = np.where(rent, 'RTB RIH02 half-years: H1 (Jan-Jun registrations) vs H2 (Jul-Dec)', 'PPR sales Jan-Jun vs Jul-Dec')
    df.loc[df.tlag_A.isna() & df.tlag_B.isna(), 'tlag_method'] = None
    df['source'] = np.where(rent, 'rtb_ria02', 'ppr_records')
    df['concept_detail'] = np.where(rent, 'renewal status unknown: average agreed rent of tenancies registered in the year (new lettings and renewal registrations mixed); RPZ caps from 2017',
                                    'stamp-duty declared market price (VAT-exclusive new-build prices x 1.135); mean ln price of PPR records rebuilt from PPR-ALL.csv, no pre-trim')
    PT = {'Detached house': 'detached', 'Semi detached house': 'semi', 'Terrace house': 'terrace', 'Apartment': 'apartment',
          'Other flats': 'otherflat', 'All property types': 'all'}
    BD = {'All bedrooms': '', 'One bed': '_b1', 'Two bed': '_b2', 'Three bed': '_b3', 'Four plus bed': '_b4p', '1 to 2 bed': '_b1-2', '1 to 3 bed': '_b1-3'}
    ST = {'all sales': 'all', 'new apartment-flag': 'new_apt', 'new no apartment-flag': 'new_noapt',
          'second-hand apartment-flag': 'sh_apt', 'second-hand no apartment-flag': 'sh_noapt'}
    sp = df.segment.str.split('|', expand=True)
    df['seg_key'] = np.where(rent, sp[0].map(PT) + sp[1].fillna('').map(BD).fillna(''), df.segment.map(ST))
    df['period_kind'] = 'year'
    df['unit_of_measure'] = 'per_dwelling'
    df['n_kind_std'] = np.where(rent, 'unknown', 'sales')
    df['x_half_n_A'] = df.get('x_n_half_A'); df['x_half_n_B'] = df.get('x_n_half_B')
    df['x_lag_quarters'] = 4
    df['flag_rent_cap'] = None   # RPZ status varies by local electoral area and date; not attached (open decision)
    ct = df.area_level == 'county_town'
    df.loc[ct, ['x_main', 'x_row_role']] = [False, 'other']
    df.loc[ct, 'concept_detail'] = df.loc[ct, 'concept_detail'] + '; county town/city RTB location with no std/geo unit and no price counterpart'
    info = dict(rent_locations=int(r['loc'].nunique()), rent_location_kinds=LI.kind.value_counts().to_dict(),
                sales_records=int(len(S)), sales_with_fine=float(S.fine.notna().mean()), sales_dublin_district_not_in_list=n_dist_bad,
                dropped=drops, cpi='no std/cpi/IRL.csv; no value_real field in area records')
    return finish(df, cfg, info, [RENTS / 'RIH02.csv', RENTS / 'RIA02.csv', PPR_RAW])


def report():
    path = RECORDS_DIR / f'{SLUG}.parquet'
    df = pd.read_parquet(path)
    meta = json.loads((RECORDS_DIR / f'{SLUG}_meta.json').read_text(encoding='utf-8'))
    L = []; A = L.append
    A(f'# Adapter report: {SLUG}\n')
    A(f'Adapter version {ADAPTER_VERSION}; built {meta["built"]}. Script `std/adapters/{SLUG}.py`; config `std/configs/{SLUG}.json`. '
      f'Records `{path.as_posix()}` ({len(df):,} rows) in the std/AREA_FORMAT.md layout (SPEC 11). Rents: RTB average monthly rent '
      '(CSO RIA02 annual rows; RIH02 half-years stored as tlag_A/tlag_B), concept contract_mixed (new lettings and renewal '
      'registrations; renewal status unknown). Prices: mean ln price of PSRA Property Price Register records rebuilt from PPR-ALL.csv '
      'cleaning and address matching of intl/ireland/ie_build.py), with random address halves in half_A/half_B and Jan-Jun / Jul-Dec '
      'means in tlag_A/tlag_B. Licences: CSO/RTB CC BY 4.0; PSRA re-use policy.\n')
    L.extend(common_report_sections(df, meta))
    A(f'Rent locations {meta["rent_locations"]} by kind {meta["rent_location_kinds"]}. Sales records {meta["sales_records"]:,}; share with '
      f'an RTB fine location {meta["sales_with_fine"]:.3f}; Dublin routing keys outside D01-D24/D06W kept at county level only: '
      f'{meta["sales_dublin_district_not_in_list"]:,}. Price segments: all sales and new/second-hand x apartment flag (address words); the '
      'register has no floor area, rooms or house type.\n')
    A('## Instruments\n')
    A('- Split halves: prices only (random halves of addresses, half_method). Rents: none; the RIH02 H1/H2 averages are time halves '
      '(tlag_A/tlag_B), an other-period lag instrument for a separately labelled row (SPEC 11.2; the wiki once called them split halves, '
      'see Document_Consistency). x_lag_quarters 4 for annual rows.\n')
    A('## Sanity slope (descriptive, not a result)\n')
    A('Area x year 2010-2025, OLS, weights 1. Main pair (segment-matched): rents all property types x all bedrooms (segment all) on mean ln '
      'price of all sales (segment all). Type-specific rents and price strata have no matching segment on the other side (mixed rows).\n')
    L.extend(SANITY_HEAD)
    out = {}
    for lvl, parent in [('rtb_fine_location', 'geo_county'), ('county', 'geo_nuts3_region')]:
        o = sanity(df[df.segment == 'all'], lvl, parent, lo='2010', hi='2025')
        L.extend(sanity_table(o, f'{lvl}: segment-matched all x all')); out[lvl] = o
    A('\nTop rows of `results/ledger/ie_rtb_ppr.csv` (PROTOCOL_V2: type x bedroom adjusted rents, new/apartment adjusted prices, price '
      'split halves, rent H1/H2):\n')
    L.extend(ledger_top(10))
    A('\n## Problems\n')
    A('- No rent counts: n_underlying null and weight 1 on the rent side.')
    A('- Rent and price geographies are different unit systems; 40 percent of sales have no fine location (they enter county and higher '
      'rows only). County-town and city RTB locations have no std/geo unit (x_main False, role other).')
    A('- Price records are not trimmed before aggregation (SPEC 11.18); no price-range filter either, so area means include extreme '
      'declared prices; the engine trims.')
    A('- 2026 sales are excluded (incomplete year); RTB tables end 2025. RTB Dublin postal district rent cells end in 2021.')
    A('- No segment-matched pair finer than all-dwelling exists (rent types x bedrooms vs price new/apartment strata).')
    A('- No CPI file std/cpi/IRL.csv (value_real null).\n')
    A('## Deviations from std/AREA_FORMAT.md\n')
    A('- Main rent concept is contract_mixed (renewals cannot be separated); allowed as main by SPEC 11.19 and labelled renewal status '
      'unknown in concept_detail.')
    A('- flag_rent_cap left null (RPZ designation varies by local electoral area and date).')
    A('- Extra x_ columns kept (x_segment_label, x_statistic_detail, x_n_detail, x_subperiod, x_derived, x_flag_small_cell, x_rtb_location, '
      'x_table, x_n_half_A, x_n_half_B).\n')
    A('## Open decisions\n')
    A('- Decided (SPEC 11.19): contract_mixed RTB rents may be main, labelled renewal status unknown.')
    A('- Whether to attach RPZ status (flag_rent_cap) by local electoral area and date.')
    A('- Decided (SPEC 11.18): prices rebuilt from PPR-ALL.csv without pre-trim. Open: whether to add RIQ02 quarterly rents.')
    (Path(__file__).with_name(f'{SLUG}_REPORT.md')).write_text('\n'.join(L) + '\n', encoding='utf-8')
    log('report written')
    return out


if __name__ == '__main__':
    build()
    report()
