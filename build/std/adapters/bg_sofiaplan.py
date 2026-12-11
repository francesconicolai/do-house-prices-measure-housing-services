# Adapter: bg_sofiaplan (std/SPEC.md sections 2, 9, 10; Tier 3 area records). Written 14 November 2026.
#
# What it does. Reads the Sofiaplan open-data file of average flat, office and shop rents and prices by urban-planning unit
# and year (2002-2020) and writes one area record per area x year x side x segment.
# Input (read only): D:/Housing Data/worldwide_rent_price_20261113/raw/RP238/imoti_ceni_ge_26_com_20200705.geojson
#   (2,830 planning-unit polygon-years; properties only, geometry not used). Fields: naem_ap / naem_ap_kv_m (average monthly
#   flat rent per flat / per m2), cena_ap / cena_ap_kv_m (average flat price per flat / per m2), naem_ofis(_kv_m),
#   cena_ofis(_kv_m) (office), naem_mag(_kv_m) (shop rent), kvartal (neighbourhood name), regname (planning unit), godina (year).
# Rules.
#   - Values are kvartal x year averages copied to planning-unit polygons (intl/europe_area/ea_sofia.py finding). Kvartal rows are
#     emitted once per kvartal x year after checking that every planning-unit copy carries the same value (conflicts reported);
#     planning-unit rows are kept only where a unit's value differs from its kvartal value (count reported; none expected).
#   - Concept: asking (assumed; the file does not say whether values are asking or transaction averages, nor how many records
#     underlie them): concept 'asking', concept_detail 'assumed; undocumented'. n_underlying null; weight 1.
#   - Currency: not stated in the file. Recorded as EUR by inference from magnitudes: the median flat price per m2 is 238 in 2002,
#     1,080 at the 2008 peak and 1,138 in 2020, and the median flat rent is 1.9-5.6 per m2 a month; in BGN (1.95583 per EUR)
#     these would imply about EUR 120 per m2 in 2002 and EUR 550 at the 2008 peak, far below published Sofia asking prices.
#     The inference is an open item (Sofiaplan contact, registry needs_user).
#   - Segments (matching key): 'flat' (per m2, C1 main), 'flat_unit' (per flat, C0), 'office' and 'office_unit' (type other,
#     mechanism rows), 'shop' and 'shop_unit' (rent only). Rents annual = 12 x monthly.
# Geography: kvartal (83 neighbourhood names, the B1 unit), planning_unit (regname; copies), city (BG001C). Codes as
#   std/geo/bg_sofiaplan_units.parquet (names in Cyrillic). No district (rayon) code exists in the file.
# Output: D:/Housing Analysis/STD_20261114/records/bg_sofiaplan.parquet + _meta.json; std/adapters/bg_sofiaplan_REPORT.md.
# Run from the project root: py std/adapters/bg_sofiaplan.py
import sys, json, time, hashlib, datetime
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'std'))
import common

SLUG = 'bg_sofiaplan'
ADAPTER_VERSION = '1.0 (2026-11-14)'
ISO3, CURRENCY = 'BGR', 'EUR'
GEO_LEVELS = ['planning_unit', 'kvartal', 'city']
SRC = Path('D:/Housing Data/worldwide_rent_price_20261113/raw/RP238/imoti_ceni_ge_26_com_20200705.geojson')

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
               '- 11.12: flag_exclude_summary True on every row (concepts and currency undocumented until the publisher replies); concept_detail keeps '
               '"assumed; undocumented".\n'
               '- 11.7: x_main True only for segment flat (per m2 on both sides); flat_unit rows role per_dwelling_alt; office and shop rows role other.\n'
               '- 11.10: period_block all (no documented break). 11.2: no halves (tlag fields null). 11.11: x_lag_quarters 8 (two years, as the V2 t-2 instrument).\n')
# ---- end SPEC 11 ------------------------------------------------------------------------------------------------

FIELDS = [  # (field, side, segment, type, unit_of_measure, monthly)
    ('naem_ap_kv_m', 'rent', 'flat', 'flat', 'per_m2', True), ('cena_ap_kv_m', 'price', 'flat', 'flat', 'per_m2', False),
    ('naem_ap', 'rent', 'flat_unit', 'flat', 'per_dwelling', True), ('cena_ap', 'price', 'flat_unit', 'flat', 'per_dwelling', False),
    ('naem_ofis_kv_m', 'rent', 'office', 'other', 'per_m2', True), ('cena_ofis_kv_m', 'price', 'office', 'other', 'per_m2', False),
    ('naem_ofis', 'rent', 'office_unit', 'other', 'per_dwelling', True), ('cena_ofis', 'price', 'office_unit', 'other', 'per_dwelling', False),
    ('naem_mag_kv_m', 'rent', 'shop', 'other', 'per_m2', True), ('naem_mag', 'rent', 'shop_unit', 'other', 'per_dwelling', True)]


def build():
    T0 = time.time()
    def log(*a): print(f'[{time.time()-T0:5.0f}s]', *a, flush=True)
    cfg = common.load_config(SLUG)
    d = pd.DataFrame([f['properties'] for f in json.load(open(SRC, encoding='utf-8'))['features']])
    n_raw = len(d)
    dropped = {}
    vals = [f[0] for f in FIELDS]
    n0 = len(d); d = d.drop_duplicates(subset=[c for c in d.columns if c not in ('object_id', 'id')])
    dropped['exact duplicate features (all properties except ids)'] = n0 - len(d)
    d['kv'] = d.kvartal.astype(str); d['pu'] = d.regname.astype(str); d['year'] = d.godina.astype(int)
    L = d.melt(id_vars=['kv', 'pu', 'year', 'ge_id'], value_vars=vals, var_name='field', value_name='v')
    L = L[L.v.notna() & (L.v > 0)].copy()
    L['vr'] = L.v.round(6)
    conf = L.groupby(['kv', 'year', 'field']).vr.nunique()
    n_conf = int((conf > 1).sum())
    K = L.groupby(['kv', 'year', 'field']).agg(v=('v', 'median'), n_units=('pu', 'nunique')).reset_index()
    PU = L.merge(K[['kv', 'year', 'field', 'v']].rename(columns={'v': 'vk'}), on=['kv', 'year', 'field'])
    PU = PU[(PU.v - PU.vk).abs() > 1e-6 * PU.vk.abs()]
    pu_diff = PU.drop_duplicates(['pu', 'year', 'field'])
    dropped['planning-unit copies identical to their kvartal value (not emitted)'] = int(len(L.drop_duplicates(['pu', 'year', 'field'])) - len(pu_diff))
    log('kvartal-year-field cells', len(K), 'conflicts', n_conf, 'planning-unit rows differing', len(pu_diff))
    meta_f = {f[0]: f[1:] for f in FIELDS}

    def recs(X, level, oid):
        g = lambda i: X.field.map(lambda f: meta_f[f][i]).values
        side, seg, typ, um, mon = g(0), g(1), g(2), g(3), g(4).astype(bool)
        return pd.DataFrame(dict(object_id=X[oid].values, area_level=level, side=side, concept='asking',
                                 concept_detail='assumed; undocumented (Sofiaplan averages; asking or transaction not stated)',
                                 source='sofiaplan_rp238', segment=seg, type=typ, period=X.year.astype(str).values,
                                 period_kind='year', statistic='mean', unit_of_measure=um,
                                 value_nominal=np.where(mon, 12 * X.v.values, X.v.values), n_underlying=np.nan, n_kind='unknown',
                                 quality_adjustment=np.where(um == 'per_m2', 'per_m2', 'none'),
                                 geo_kvartal=X.kv.values, geo_city='BG001C',
                                 geo_planning_unit=(X.pu.values if level == 'planning_unit' else None),
                                 x_field=X.field.values))
    df = recs(K, 'kvartal', 'kv')
    if len(pu_diff): df = pd.concat([df, recs(pu_diff, 'planning_unit', 'pu')], ignore_index=True)
    # SPEC 11.12: undocumented concepts and currency -> flag_exclude_summary on every row; 11.7: per m2 both sides is main.
    df['x_main'] = df.segment == 'flat'
    df['x_row_role'] = np.where(df.segment == 'flat', 'main', np.where(df.segment == 'flat_unit', 'per_dwelling_alt', 'other'))
    df['concept_detail'] = np.where(df.type == 'other', df.concept_detail + ' | x_main False: office or shop space (commercial benchmark)', df.concept_detail)
    df['period_block'] = 'all'
    df['flag_mixed_segment'] = False; df['x_pair_segment'] = df.segment; df['flag_exclude_summary'] = True
    for c in ['tlag_A', 'tlag_B', 'tlag_method', 'tlag_n_A', 'tlag_n_B']: df[c] = None
    df['x_lag_quarters'] = 8
    df, info = finalize(df, common, cfg, 'kvartal')
    info.update(kvartal_value_conflicts=n_conf, planning_unit_rows_differing=int(len(pu_diff)), raw_features=n_raw)
    sources = {str(SRC): dict(sha256=sha256(SRC), bytes=SRC.stat().st_size)}
    path, meta = write_outputs(df, info, sources, dropped, {'notes': cfg['notes'], 'currency_note': 'EUR by inference from magnitudes (see adapter header)'})
    log('wrote', path, len(df))
    report(df, meta, dropped, n_conf, len(pu_diff), d)
    return path


def report(df, meta, dropped, n_conf, n_pu, d):
    both = df[(df.segment == 'flat') & (df.area_level == 'kvartal')].pivot_table(index=['object_id', 'period'], columns='side', values='value_log').dropna()
    s = [f'# bg_sofiaplan adapter report ({ADAPTER_VERSION})\n',
         'Area records (Tier 3) from the Sofiaplan file of average flat, office and shop rents and prices by urban-planning unit and kvartal, '
         '2002-2020 (RP238). Adapter `std/adapters/bg_sofiaplan.py`; config `std/configs/bg_sofiaplan.json`; records '
         f'`D:/Housing Analysis/STD_20261114/records/bg_sofiaplan.parquet` (sha256 {meta["records_sha256"][:16]}...).\n',
         '\n## Source\n', md_table(pd.DataFrame([dict(file=k, bytes=v['bytes'], sha256=v['sha256']) for k, v in meta['sources'].items()])),
         f'\nFeatures: {len(d):,} planning-unit polygon-years, {d.pu.nunique()} planning-unit names, {d.kv.nunique()} kvartals, years {d.year.min()}-{d.year.max()}.\n',
         '\n## Rows\n', f'Total rows: {len(df):,}.\n\n',
         md_table(df.groupby(['side', 'segment', 'type', 'unit_of_measure', 'area_level']).agg(rows=('obs_id', 'size'), areas=('object_id', 'nunique'),
                  first=('period', 'min'), last=('period', 'max')).reset_index()),
         f'\nKvartal-years with both a flat rent and a flat price per m2: {len(both):,} ({both.index.get_level_values(0).nunique()} kvartals). '
         'The wiki and registry figure is 1,451; the PROTOCOL_V2 ledger N (1,216-1,245) is after trims and the t-2 instrument.\n',
         '\n## Cells by level (area x year, all segments)\n', md_table(cells_by_level(df)),
         '\n## Copies, conflicts and dropped rows\n',
         f'- Kvartal x year x field cells whose planning-unit copies disagree: {n_conf}.\n',
         f'- Planning-unit rows differing from their kvartal value (emitted at level planning_unit): {n_pu}.\n\n',
         md_table(pd.DataFrame([dict(reason=k, rows=v) for k, v in dropped.items()])),
         '\n## Instruments\n',
         '- Split halves: not possible (averages only, no records or counts).\n',
         '- Other-period lags of the same kvartal (t-2 used by the V2 ledger) on both sides; whether listings span years is unknown.\n',
         '- Office rents and prices in the same kvartals are a mechanism benchmark (type other), not an instrument.\n',
         '\n## Sanity slope (descriptive OLS across kvartals, not a result)\n',
         'ln rent on ln price by segment: flat (per m2, C1), flat_unit (per flat, C0), office (per m2); kvartals; "within geo_city x period x segment" = kvartals within year. No trims.\n\n']
    sl = []
    for seg in ['flat', 'flat_unit', 'office']:
        m = df.segment == seg
        sl += [dict(r, segment=seg) for r in sanity_slope(df, 'kvartal', 'geo_city', m & (df.side == 'rent'), m & (df.side == 'price'))[:1]]
    s.append(md_table(pd.DataFrame(sl)))
    s += ['\n## Comparison with results/ledger/bg_sofiaplan.csv (PROTOCOL_V2, kvartals within year, t-2 IV)\n', md_table(ledger_top(SLUG)),
          '\nThe OLS rows above use all kvartal-years without trims; the ledger IV rows use p1/p99 trims and the t-2 own-value instrument.\n',
          '\n## Problems\n',
          '- Rent and price concepts are undocumented (recorded as asking, assumed); no counts behind the averages; licence not specified (registry needs_user).\n',
          '- Currency not stated; EUR inferred from magnitudes (2008 median flat price 1,080 per m2). If the values were BGN, within-year slopes are unchanged '
          '(a constant factor), but levels and any cross-country comparison of levels would be off by 1.956.\n',
          '- The planning-unit rung is not real (copies of kvartal values); kvartal populations are an equal split of the city total (std/geo), so the B1 '
          'assignment is approximate.\n',
          '- No district (rayon) code: no within-district comparison; city is the only parent (B3/B4).\n',
          '- Series ends in 2020.\n',
          '\n## Open decisions\n',
          '- Currency confirmation (EUR vs BGN) and asking vs transaction concept: both wait on the Sofiaplan reply (registry needs_user).\n',
          '- Whether per-m2 (C1) or per-flat (C0) rows are the main Sofia rows (V2 ledger: C1 per m2 main; SPEC 11.7 now fixes per m2 as main).\n']
    s.append(spec11_section(df, ['kvartal'], {'kvartal': 'geo_city'}))
    (ROOT / 'std' / 'adapters' / f'{SLUG}_REPORT.md').write_text(''.join(s), encoding='ascii', errors='replace')


if __name__ == '__main__':
    build()
