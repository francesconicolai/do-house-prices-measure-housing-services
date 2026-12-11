# Adapter: fi_statfin (std/SPEC.md sections 2 and 9, Tier 3 area records). Written 14 November 2026.
#
# What it does. Maps Statistics Finland postal-code rent and price tables (and the 2025 successor rent tables) to the
# common area record (one row per area x period x side x source x segment). Nothing is estimated here.
#
# Inputs (read only, D:/Housing Data/nordic_stats/raw/fi; CC BY 4.0, "Source: Statistics Finland"):
#   StatFin_Passiivi/asvu/statfinpas_asvu_pxt_13eb_2025q4.csv.gz   rents of non-subsidised rental flats, postal code x
#       rooms (1, 2, 3+) x quarter 2015Q1-2025Q4: mean rent per m2 per month (keskivuokra) and number of flats (lkm_ptno).
#       Stock rents of continuing tenancies (the same tenancy is counted in every quarter). For privately owned flats
#       the source is the Kela general housing-allowance register, plus the largest rental companies: the rents are
#       benefit-selected (SPEC 10.15 analogue; wiki Document_Consistency). -> source 'asvu13eb' (quarterly rows), concept
#       contract_stock, concept_detail 'benefit-selected', flag_benefit_selected True.
#       Annual rows -> source 'asvu13eb_annual': n-weighted mean of the quarterly means within the year (weights = the
#       quarterly number of flats, 1 where the number is missing, as intl/tier3/finland/fi_tier3.py); n_underlying = mean
#       quarterly number of flats (an approximate count of distinct tenancies, not a sum).
#   StatFin/ashi/13mu.csv.gz   prices of old flats in housing companies, postal code x building type/rooms x year
#       2009-2025: arithmetic mean price per m2 (keskihinta_aritm_nw) and number of sales (lkm_julk20; asset-transfer-tax
#       data from 2020). Blocks of flats 1 room, 2 rooms, 3+ rooms -> segments flat_r1, flat_r2, flat_r3p; terraced
#       houses total -> segment terraced (type house). -> source 'ashi13mu', concept transaction.
#   StatFin/asvu/15fa.csv.gz   successor rent statistics from 2025Q1 (44 areas: municipalities, sub-municipal areas,
#       regions, national): average rent per m2 of all tenancies (keskineliovuokra, -> source 'asvu15fa', contract_stock)
#       and of new rental contracts (keskineliovuokra_u, -> 'asvu15fa_new', contract_new), with observation counts;
#       non-subsidised (main) and government-subsidised (source suffix '_subsidised', flag_social True). Index rows skipped.
#       Funding total rows skipped (mix of the two). Greater Helsinki, rest of country, satellite municipalities dropped.
#   StatFin/asvu/15fc.csv.gz   median total monthly rent per dwelling of non-subsidised rental dwellings in large cities
#       (2025Q1-2026Q3), with counts -> source 'asvu15fc', statistic median, per_dwelling, contract_stock.
#   D:/Housing Data/pop_fi_20261114/kunta_maakunta_2024.json and statfin_11ra_population_2015_2025.json: municipality
#       names -> KU codes -> MK region codes for postal codes not in std/geo/fi_statfin_units.parquet (same rule as
#       std/geo/_scripts/geo_fi_statfin.py: municipality = the label in parentheses, modal over files).
# Rents are annualised (monthly x 12). 15fa/15fc area codes '091' map to KU091; '049' is Espoo-Kauniainen (two
# municipalities) and is coded KU049 (Espoo) with x_note; sub-areas ('091_1') get area_level 'municipality_subarea'
# (not a std/geo level; no population band).
# Output: D:/Housing Analysis/STD_20261114/records/fi_statfin.parquet, fi_statfin_meta.json,
#   std/adapters/fi_statfin_REPORT.md. Run from the project root: py std/adapters/fi_statfin.py
import sys, json
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'std'))
try:
    import common
except Exception:
    common = None

SLUG = 'fi_statfin'
ADAPTER_VERSION = '1.0 (2026-11-14)'
ISO3, CURRENCY = 'FIN', 'EUR'
GEO_LEVELS = ['postal_code', 'municipality_subarea', 'municipality', 'region', 'national']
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


def write_report(df, meta, info, dropped, intro, instruments, sanity_rows, sanity_note, ledger_note, extra):
    L = []
    A = L.append
    A(f'# {SLUG} adapter report (Tier 3 area records, 14 November 2026)\n\n')
    A(intro + f' Adapter `std/adapters/{SLUG}.py` version {ADAPTER_VERSION}; records '
      f'`D:/Housing Analysis/STD_20261114/records/{SLUG}.parquet` (sha256 {meta["records_sha256"][:16]}...). Format: '
      'coordinator area-record format (SPEC section 2 area record, extended: value_log canonical, statistic named, '
      'n_underlying, half_A/half_B, geo_ and band codes).\n')
    A('\n## Sources\n\n')
    A(md_table(pd.DataFrame([dict(file=k, bytes=v['bytes'], sha256=v['sha256'][:16] + '...') for k, v in meta['sources'].items()])))
    A('\n## Rows\n\n')
    t = df.groupby(['side', 'concept', 'source', 'segment', 'area_level']).agg(rows=('obs_id', 'size'), periods=('period', 'nunique'),
        first=('period', 'min'), last=('period', 'max'), areas=('object_id', 'nunique')).reset_index()
    A(md_table(t))
    A(f'\nTotal rows {len(df):,}. Exact duplicates dropped: {info["exact_duplicates_dropped"]}.\n')
    A('\n## Dropped rows by reason\n\n')
    A(md_table(pd.DataFrame([dict(reason=k, rows=v) for k, v in dropped.items()])))
    A('\n## Area x period cells by level (all sources)\n\n')
    A(md_table(cells_by_level(df)))
    A('\n## Bands\n\n')
    A(md_table(pd.DataFrame([dict(band=k, how=str(v)) for k, v in info.get('bands', {}).items()])))
    A('\n## Instruments\n\n' + instruments + '\n')
    A('\n## Sanity slope (descriptive OLS, not a result)\n\n')
    A(md_table(pd.DataFrame(sanity_rows)))
    A('\n' + sanity_note + '\n')
    A(f'\n## Comparison with results/ledger/{SLUG}.csv\n\n')
    lt = ledger_top(SLUG)
    for c in ['beta_f', 'beta_r', 'product']:
        if c in lt: lt[c] = pd.to_numeric(lt[c], errors='coerce').round(3)
    A(md_table(lt))
    A('\n' + ledger_note + '\n')
    A('\n' + extra)
    (ROOT / 'std' / 'adapters' / f'{SLUG}_REPORT.md').write_text(''.join(L), encoding='ascii', errors='replace')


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

# ---- fi_statfin specific ---------------------------------------------------------------------------------------
RAW = Path('D:/Housing Data/nordic_stats/raw/fi')
F_RENT = RAW / 'StatFin_Passiivi/asvu/statfinpas_asvu_pxt_13eb_2025q4.csv.gz'
F_PRICE = RAW / 'StatFin/ashi/13mu.csv.gz'
F_15FA = RAW / 'StatFin/asvu/15fa.csv.gz'
F_15FC = RAW / 'StatFin/asvu/15fc.csv.gz'
F_CORR = Path('D:/Housing Data/pop_fi_20261114/kunta_maakunta_2024.json')
F_11RA = Path('D:/Housing Data/pop_fi_20261114/statfin_11ra_population_2015_2025.json')
ROOMSEG = {'01': 'flat_r1', '02': 'flat_r2', '03': 'flat_r3p', '1': 'flat_r1', '2': 'flat_r2', '3': 'flat_r3p'}
PTYPE = {'1': ('flat_r1', 'flat'), '2': ('flat_r2', 'flat'), '3': ('flat_r3p', 'flat'), '5': ('terraced', 'house')}


def muni_name(lab):
    return lab.str.extract(r'\(([^)]*)\)\s*$')[0].str.strip()


def name_maps():
    corr = json.load(open(F_CORR, encoding='utf-8'))
    k2m = {('KU' + c['sourceItem']['code']): ('MK' + c['targetItem']['code']) for c in corr}
    ku = {}
    for c in corr:
        for n in c['sourceItem']['classificationItemNames']:
            ku[n['name']] = 'KU' + c['sourceItem']['code']
    j = json.load(open(F_11RA, encoding='utf-8'))
    for d in j['id']:
        if d.startswith('alue'):
            for code, lab in j['dimension'][d]['category'].get('label', {}).items():
                if code.startswith('KU'): ku.setdefault(lab, code)
    if 'Raseborg' in ku: ku['Raasepori'] = ku['Raseborg']
    return ku, k2m


def build():
    dropped = {}
    ku, k2m = name_maps()
    U = pd.read_parquet(ROOT / 'std' / 'geo' / f'{SLUG}_units.parquet')
    upc = U[U.level == 'postal_code'].set_index('unit_code')
    umu = U[U.level == 'municipality'].set_index('unit_code')
    frames = []
    # --- 13eb rents (quarterly)
    r = pd.read_csv(F_RENT, dtype=str)
    r.columns = ['q', 'ql', 'pc', 'pcl', 'rooms', 'rl', 'stat', 'statl', 'value', 'status']
    r['value'] = pd.to_numeric(r.value, errors='coerce')
    lab = r.groupby('pc').pcl.first()
    r = r.pivot_table(index=['pc', 'rooms', 'q'], columns='stat', values='value', aggfunc='first').reset_index()
    dropped['13eb postal code x rooms x quarter cells without a rent'] = int(r.keskivuokra.isna().sum())
    r = r[r.keskivuokra > 0].copy()
    frames.append(pd.DataFrame(dict(object_id=r.pc, period=r.q, value_nominal=12 * r.keskivuokra, n_underlying=r.lkm_ptno,
        side='rent', concept='contract_stock', concept_detail='benefit-selected', source='asvu13eb', segment=r.rooms.map(ROOMSEG),
        type='flat', period_kind='quarter', statistic='mean', n_kind='leases_in_force', area_level='postal_code',
        flag_benefit_selected=True, x_muni_label=r.pc.map(muni_name(lab)))))
    # annual: n-weighted mean of quarterly means
    r['year'] = r.q.str[:4]
    r['wq'] = r.lkm_ptno.fillna(1.0)
    r['rw'] = r.keskivuokra * r.wq
    a = r.groupby(['pc', 'rooms', 'year']).agg(rw=('rw', 'sum'), wq=('wq', 'sum'), n=('lkm_ptno', 'mean'), nq=('q', 'size')).reset_index()
    frames.append(pd.DataFrame(dict(object_id=a.pc, period=a.year, value_nominal=12 * a.rw / a.wq, n_underlying=a.n,
        side='rent', concept='contract_stock', concept_detail='benefit-selected; annual = n-weighted mean of quarterly means',
        source='asvu13eb_annual', segment=a.rooms.map(ROOMSEG), type='flat', period_kind='year', statistic='mean',
        n_kind='leases_in_force', area_level='postal_code', flag_benefit_selected=True, x_quarters=a.nq,
        x_muni_label=a.pc.map(muni_name(lab)))))
    # --- 13mu prices
    p = pd.read_csv(F_PRICE, dtype=str)
    p.columns = ['year', 'yl', 'pc', 'pcl', 'tt', 'ttl', 'stat', 'statl', 'value', 'status']
    p['value'] = pd.to_numeric(p.value, errors='coerce')
    plab = p.groupby('pc').pcl.first()
    p = p.pivot_table(index=['pc', 'tt', 'year'], columns='stat', values='value', aggfunc='first').reset_index()
    dropped['13mu postal code x type x year cells without a price (suppressed or no sales)'] = int(p.keskihinta_aritm_nw.isna().sum())
    p = p[p.keskihinta_aritm_nw > 0].copy()
    frames.append(pd.DataFrame(dict(object_id=p.pc, period=p.year, value_nominal=p.keskihinta_aritm_nw, n_underlying=p.lkm_julk20,
        side='price', concept='transaction', concept_detail='old flats in housing companies (terraced: total); asset-transfer-tax data from 2020',
        source='ashi13mu', segment=p.tt.map(lambda t: PTYPE[t][0]), type=p.tt.map(lambda t: PTYPE[t][1]), period_kind='year',
        statistic='mean', n_kind='sales', area_level='postal_code', x_muni_label=p.pc.map(muni_name(plab)))))
    # --- 15fa successor rents
    f = pd.read_csv(F_15FA, dtype=str)
    f.columns = ['area', 'areal', 'fund', 'fundl', 'rooms', 'rl', 'q', 'ql', 'stat', 'statl', 'value', 'status']
    f['value'] = pd.to_numeric(f.value, errors='coerce')
    f = f[f.stat.isin(['asvu_keskineliovuokra', 'asvu_keskineliovuokra_lkm', 'asvu_keskineliovuokra_u', 'asvu_keskineliovuokra_u_lkm'])]
    dropped['15fa funding total rows (mix of non-subsidised and subsidised)'] = int((f.fund == 'SSS').sum() // 4)
    f = f[f.fund != 'SSS']
    w = f.pivot_table(index=['area', 'areal', 'fund', 'rooms', 'q'], columns='stat', values='value', aggfunc='first').reset_index()
    agg_areas = {'pks', 'msu', 'keh'}
    dropped['15fa area-groups (Greater Helsinki, rest of country, satellite municipalities) area x funding x rooms x quarter'] = int(w.area.isin(agg_areas).sum())
    w = w[~w.area.isin(agg_areas)]
    for stat, cnt, src, conc in [('asvu_keskineliovuokra', 'asvu_keskineliovuokra_lkm', 'asvu15fa', 'contract_stock'),
                                  ('asvu_keskineliovuokra_u', 'asvu_keskineliovuokra_u_lkm', 'asvu15fa_new', 'contract_new')]:
        g = w[w[stat] > 0]
        dropped[f'15fa {stat} cells without a value'] = int((~(w[stat] > 0)).sum())
        frames.append(pd.DataFrame(dict(x_area15=g.area, x_area15_label=g.areal, period=g.q, value_nominal=12 * g[stat],
            n_underlying=g[cnt], side='rent', concept=conc,
            concept_detail='StatFin rent statistics from 2025 (15fa); ' + np.where(g.fund == '2', 'government-subsidised', 'non-subsidised'),
            source=np.where(g.fund == '2', src + '_subsidised', src), segment=g.rooms.map(ROOMSEG).fillna('flat_all'), type='flat',
            period_kind='quarter', statistic='mean', n_kind=('new_leases' if conc == 'contract_new' else 'leases_in_force'),
            flag_social=(g.fund == '2'))))
    c = pd.read_csv(F_15FC, dtype=str)
    c.columns = ['area', 'areal', 'rooms', 'rl', 'q', 'ql', 'stat', 'statl', 'value', 'status']
    c['value'] = pd.to_numeric(c.value, errors='coerce')
    c = c.pivot_table(index=['area', 'areal', 'rooms', 'q'], columns='stat', values='value', aggfunc='first').reset_index()
    dropped['15fc cells without a median'] = int((~(c.asvu_mediaani > 0)).sum())
    c = c[c.asvu_mediaani > 0]
    frames.append(pd.DataFrame(dict(x_area15=c.area, x_area15_label=c.areal, period=c.q, value_nominal=12 * c.asvu_mediaani,
        n_underlying=c.asvu_jakauma_lkm, side='rent', concept='contract_stock',
        concept_detail='StatFin 15fc: total monthly rent per dwelling, non-subsidised, large cities', source='asvu15fc',
        segment=c.rooms.map(ROOMSEG), type='flat', period_kind='quarter', statistic='median', n_kind='leases_in_force',
        unit_of_measure='per_dwelling')))
    df = pd.concat(frames, ignore_index=True)
    df['unit_of_measure'] = df.unit_of_measure.fillna('per_m2') if 'unit_of_measure' in df else 'per_m2'
    df['quality_adjustment'] = np.where(df.unit_of_measure == 'per_m2', 'per_m2', 'none')
    # 15fa/15fc area codes -> levels
    m15 = df.x_area15.notna()
    a15 = df.loc[m15, 'x_area15']
    lvl15 = np.select([a15 == 'SSS', a15.str.startswith('MK'), a15.str.contains('_')], ['national', 'region', 'municipality_subarea'], 'municipality')
    df.loc[m15, 'area_level'] = lvl15
    df.loc[m15, 'object_id'] = np.where(lvl15 == 'national', 'SSS', np.where(lvl15 == 'region', a15,
                                        np.where(lvl15 == 'municipality', 'KU' + a15, a15)))
    df.loc[m15 & (a15.str.split('_').str[0] == '049'), 'x_note'] = 'Espoo-Kauniainen (two municipalities) coded KU049'
    # geography columns
    for l in GEO_LEVELS: df[f'geo_{l}'] = None
    pcm = df.area_level == 'postal_code'
    df.loc[pcm, 'geo_postal_code'] = df.loc[pcm, 'object_id']
    # modal municipality label per postal code across files
    lab_mode = df[pcm].groupby('object_id').x_muni_label.agg(lambda s: s.mode().iloc[0] if s.notna().any() else None)
    ku_pc = df.loc[pcm, 'object_id'].map(upc.parent_municipality)
    ku_pc = ku_pc.fillna(df.loc[pcm, 'object_id'].map(lab_mode).map(ku))
    df.loc[pcm, 'geo_municipality'] = ku_pc
    dropped['(kept) postal-code rows whose municipality name has no KU code'] = int(ku_pc.isna().sum())
    sub = df.area_level == 'municipality_subarea'
    df.loc[sub, 'geo_municipality_subarea'] = df.loc[sub, 'object_id']
    df.loc[sub, 'geo_municipality'] = 'KU' + df.loc[sub, 'object_id'].str.split('_').str[0]
    mm = df.area_level == 'municipality'
    df.loc[mm, 'geo_municipality'] = df.loc[mm, 'object_id']
    rg = df.area_level == 'region'
    df.loc[rg, 'geo_region'] = df.loc[rg, 'object_id']
    nomr = df.geo_region.isna() & df.geo_municipality.notna()
    df.loc[nomr, 'geo_region'] = df.loc[nomr, 'geo_municipality'].map(umu.parent_region).fillna(df.loc[nomr, 'geo_municipality'].map(k2m))
    df['geo_national'] = 'SSS'
    # SPEC 11 (11.5, 11.6, 11.12): annual 13eb rows main (benefit-selected, capped downstream); quarterly 13eb rows
    # are an alternative; 15fa/15fc separate until their selection is documented; subsidised rows flagged; terraced-house
    # prices have no rent partner; room segments kept (engine uses segment x period effects).
    df = spec11_defaults(df)
    src = df.source
    ann = src == 'asvu13eb_annual'
    df.loc[ann, ['x_main', 'x_row_role']] = [True, 'main']
    df.loc[src == 'asvu13eb', 'x_row_role'] = 'quarterly_alt'
    df.loc[src.isin(['asvu15fa', 'asvu15fa_new', 'asvu15fc']), 'x_row_role'] = 'successor_tables_separate'
    df.loc[src == 'asvu15fa_subsidised', 'x_row_role'] = 'flagged_social'
    flatp = (src == 'ashi13mu') & df.segment.str.startswith('flat_r')
    df.loc[flatp, ['x_main', 'x_row_role']] = [True, 'main']
    terr = (src == 'ashi13mu') & (df.segment == 'terraced')
    df.loc[terr, 'concept_detail'] = df.loc[terr, 'concept_detail'] + '; other: terraced-house prices, no rent partner'
    df = spec11_order(df)
    cfg = common.load_config(SLUG) if common else json.loads((ROOT / f'std/configs/{SLUG}.json').read_text())
    df, info = finalize(df, common, cfg, cluster_level='municipality')
    sources = {f.name: dict(path=str(f), sha256=sha256(f), bytes=f.stat().st_size)
               for f in [F_RENT, F_PRICE, F_15FA, F_15FC, F_CORR, F_11RA]}
    path, meta = write_outputs(df, info, sources, dropped, {})
    # sanity
    rm = (df.source == 'asvu13eb_annual')
    pm = (df.source == 'ashi13mu') & df.segment.str.startswith('flat_r')
    ss = sanity_slope(df, 'postal_code', 'geo_municipality', rm, pm)
    d2 = df[rm | pm].copy(); d2['segment'] = 'flat_pooled'
    ss_p = sanity_slope(d2, 'postal_code', 'geo_municipality', d2.side == 'rent', d2.side == 'price')
    # rooms pooled: mean over rooms of matched cells is not the same; report separately
    for s_ in ss_p: s_['comparison'] += ' (rooms pooled into one segment; mean of room cells)'
    intro = ('Statistics Finland postal-code rents of non-subsidised rental flats (asvu 13eb, stock rents, benefit-selected) '
             'and prices of old flats in housing companies (ashi 13mu), plus the 2025 successor rent tables 15fa and 15fc.')
    instr = ('- Split halves: impossible (published cell means only; no microdata).\n'
             '- Other-period lags of the same postal code x rooms: yes (V2 ledger used t-2 and t-4 years). Stock rents: '
             'continuing tenancies enter several years, so lagged rents share tenancies and the rent-side lag is not an '
             'independent measurement (beta_r biased down, as the registry notes).\n'
             '- No alternative price measure at postal-code level other than terraced houses (different segment).')
    snote = ('Rent = asvu13eb_annual (12 x mean rent per m2, n-weighted over quarters), price = 13mu mean price per m2 of old '
             'flats, matched on postal code x rooms (1, 2, 3+) x year, 2015-2025, no trims, no weights, no instrument.')
    lnote = ('The V2 ledger rows use fi_matched_panel.csv (same 13eb and 13mu inputs, same annual weighting), p1/p99 trims '
             'and t-2 own-lag instruments; the sanity OLS rows here use all matched cells untrimmed.')
    write_report(df, meta, info, dropped, intro, instr, ss + ss_p, snote, lnote, EXTRA_NOTES)
    xm = df.x_main
    ss11 = sanity_slope(df, 'postal_code', 'geo_municipality', xm & (df.side == 'rent'), xm & (df.side == 'price'))
    changed = '\n'.join([
        '- Added SPEC 11 fields to every row: x_main, x_row_role, period_block (all), flag_mixed_segment (False), '
        'x_pair_segment (= segment), flag_exclude_summary (False), tlag_A/B, tlag_method, tlag_n_A/B (null), x_lag_quarters (null; annual data).',
        "- x_main True, role 'main': asvu13eb_annual rents (flag_benefit_selected True, concept_detail benefit-selected; "
        'the reliability cap is applied downstream, 11.5) and ashi13mu flat prices (segments flat_r1, flat_r2, flat_r3p, kept as segments, 11.6).',
        "- x_main False: asvu13eb quarterly rows ('quarterly_alt'; prices are annual, 11.12); 15fa stock, 15fa new-contract and "
        "15fc rows ('successor_tables_separate', 11.12, until their selection is documented); 15fa government-subsidised rows "
        "('flagged_social', flag_social True); terraced-house prices ('other', no rent partner).",
        '- half_A/half_B remain null; no time halves. Row count unchanged.'])
    with open(ROOT / 'std' / 'adapters' / f'{SLUG}_REPORT.md', 'a', encoding='ascii', errors='replace') as fh:
        fh.write(spec11_section(df, changed, ss11, 'Rent = asvu13eb_annual, price = 13mu flats, postal code x rooms x year; same definitions as above.'))
    print('wrote', path, len(df))
    return path


EXTRA_NOTES = '''## Problems
- Benefit-selected stock rents (13eb): rents of privately owned flats come from the Kela general housing-allowance
  register plus the largest rental companies; flag_benefit_selected = True and concept_detail 'benefit-selected'.
  These rows must not be pooled with market contract rents in summary rows (SPEC 10.15 by analogy).
- 13eb counts are numbers of flats in each quarter; continuing tenancies are counted every quarter, so summing over
  quarters overstates distinct tenancies. Annual rows carry the mean quarterly count.
- Prices are means per m2 (not medians), old flats in housing companies only; no detached houses at postal-code level.
- 13eb ends 2025Q4. The successor tables (15fa, 15fc) cover 44 areas (municipalities, city sub-areas, regions,
  national) from 2025Q1 and do not overlap 13mu geography (postal codes), so they have no price partner in this
  dataset; they are kept as separate sources. 15fa new-contract rents (contract_new) are the only new-lease rents.
- 15fa/15fc '049' is Espoo-Kauniainen combined and is coded to Espoo's KU049; city sub-areas ('091_1') have no
  std/geo level, population or band.
- Postal-code parents: units table first, else the municipality name in the table label mapped through the
  Statistics Finland 2024 correspondence (current municipalities; earlier mergers follow the 2022 postal labels).

## Open decisions
- Whether the 15fa rent tables (from 2025) carry the same benefit selection as 13eb (Statistics Finland documentation
  not read in this step); they are not flagged benefit-selected here.
- Whether the Tier 3 path uses quarterly 13eb rows or the annual means (prices are annual only).
- Whether terraced-house prices (segment terraced) enter any comparison (no rent partner).
'''


if __name__ == '__main__':
    build()
