# Adapter: germany_rwi_redx (std/SPEC.md sections 2 and 9, Tier 3 area records). Written 14 November 2026.
#
# What it does. Maps the RWI-GEO-REDX public-use file v17 (hedonic regional asking-price and asking-rent levels from
# ImmobilienScout24 listings) to the common area record (one row per area x period x side x segment). Nothing is
# estimated here.
#
# Inputs (read only, D:/Housing Data/worldwide_rent_price_20261113/raw/RP262/extracted, from RWI-GEO-REDX_PUF_v17.zip):
#   RWIGEOREDX_{APRENT,APPURC,HOUPURC}_V17_PUF_{YEAR,QUARTER}_ABS.xlsx   sheets Munic_ (gid2019, AGS 2019, 8 digits),
#       Distr_ (kid2019), LMR_ (lmrid, Breidenbach et al. 2018, code of the core Kreis), Zip_ (zipcodeid)
#       *_RegionEff_abs_{yearly,quarterly}: pindex<period> and NOBS<period>.
#   RWIGEOREDX_GRIDS_V17_PUF_{YEAR,QUARTER}_ABS.parquet   1 km INSPIRE grid cells, housing_type WM / WK / HK.
#   Datenbeschreibung-REDX-v17.pdf (definitions, read as text): one hedonic regression per housing type of ln EUR per m2
#       on demeaned traits plus grid x period fixed effects; pindex = exp(grid effect) with smearing retransformation =
#       nominal EUR per m2 of a property with average characteristics (rents: monthly net cold rent per m2); larger
#       units are NOBS-weighted means of grid values; the PUF publishes only region-periods with 50+ listings; the last
#       row of each sheet is the NOBS-weighted mean (used here as the national row, from the district sheet, with
#       n = sum of district NOBS). 2025 covers January-November (2025Q4 = October-November).
# Mapping: WM apartment rents -> side rent, segment flat, concept asking, value_nominal = 12 x pindex (annual EUR per m2);
#   WK apartment purchase -> side price, segment flat; HK house purchase -> side price, segment house (type house);
#   statistic hedonic_index, unit_of_measure per_m2 (absolute EUR levels, not relative indices), quality_adjustment
#   hedonic, n_underlying = NOBS (listings), n_kind listings. Yearly rows period 'YYYY' (period_kind year); quarterly
#   rows 'YYYYQn' (period_kind quarter). Grid ids 'NA' (unlocated) and 'Weighted Mean' rows of the grid file dropped.
# Geography: grid_1km, zip_code (no admin parents), gemeinde -> kreis (first 5 digits) -> state (first 2), kreis ->
#   state, labour_market_region (core-Kreis code; state from std/geo units), national DE. No state-level index is
#   published (state rows are not built).
# Output: D:/Housing Analysis/STD_20261114/records/germany_rwi_redx.parquet, germany_rwi_redx_meta.json,
#   std/adapters/germany_rwi_redx_REPORT.md. Run from the project root: py std/adapters/germany_rwi_redx.py
import sys, json
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'std'))
try:
    import common
except Exception:
    common = None

SLUG = 'germany_rwi_redx'
ADAPTER_VERSION = '1.0 (2026-11-14)'
ISO3, CURRENCY = 'DEU', 'EUR'
GEO_LEVELS = ['grid_1km', 'zip_code', 'gemeinde', 'kreis', 'labour_market_region', 'state', 'national']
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

# ---- germany_rwi_redx specific ---------------------------------------------------------------------------------
RAW = Path('D:/Housing Data/worldwide_rent_price_20261113/raw/RP262/extracted')
SEGS = {'APRENT': ('WM', 'rent', 'flat'), 'APPURC': ('WK', 'price', 'flat'), 'HOUPURC': ('HK', 'price', 'house')}
SHEETS = {'Munic': ('gid2019', 'gemeinde'), 'Distr': ('kid2019', 'kreis'), 'LMR': ('lmrid', 'labour_market_region'),
          'Zip': ('zipcodeid', 'zip_code')}


def to_long(d, idcol, freq):
    pcols = [c for c in d.columns if str(c).startswith('pindex')]
    out = []
    for c in pcols:
        per = c[len('pindex'):]
        n = 'NOBS' + per
        s = d[[idcol, c] + ([n] if n in d.columns else [])].rename(columns={idcol: 'object_id', c: 'v', n: 'n'})
        s = s[s.v.notna()]
        s['period'] = per if freq == 'year' else per[:4] + 'Q' + str(int(per[5:]))
        out.append(s)
    return pd.concat(out, ignore_index=True)


def build():
    dropped, frames, files = {}, [], []
    for seg, (ht, side, typ) in SEGS.items():
        for freq, tag in [('year', 'YEAR'), ('quarter', 'QUARTER')]:
            f = RAW / f'RWIGEOREDX_{seg}_V17_PUF_{tag}_ABS.xlsx'; files.append(f)
            x = pd.ExcelFile(f)
            for sh, (idc, lvl) in SHEETS.items():
                d = x.parse(f'{sh}_RegionEff_abs_{freq}ly', dtype={idc: str})
                wm = d[idc] == 'Weighted Mean'
                if sh == 'Distr':   # national row = NOBS-weighted mean of the district sheet
                    nat = to_long(d[wm], idc, freq).drop(columns='n')
                    ns = to_long(d[~wm], idc, freq).groupby('period').n.sum()
                    nat['n'] = nat.period.map(ns); nat['object_id'] = 'DE'; nat['area_level'] = 'national'
                    nat['side'], nat['segment'], nat['type'], nat['period_kind'] = side, typ, typ, freq
                    frames.append(nat)
                dropped[f'{seg} {freq} {sh}: odd ids (non-numeric zip ids)'] = 0
                bad = ~d[idc].astype(str).str.fullmatch(r'\d+') & ~wm
                dropped[f'{seg} {freq} {sh}: odd ids (non-numeric zip ids)'] = int(bad.sum())
                L = to_long(d[~wm & ~bad], idc, freq)
                L['area_level'] = lvl; L['side'], L['segment'], L['type'], L['period_kind'] = side, typ, typ, freq
                frames.append(L)
        # grid
    for freq, tag in [('year', 'YEAR'), ('quarter', 'QUARTER')]:
        f = RAW / f'RWIGEOREDX_GRIDS_V17_PUF_{tag}_ABS.parquet'; files.append(f)
        g = pd.read_parquet(f)
        ok = g.grid.astype(str).str.match(r'^\d+_\d+$')
        dropped[f'grid {freq}: rows with grid NA (unlocated) or Weighted Mean (by housing type)'] = int((~ok).sum())
        g = g[ok]
        for seg, (ht, side, typ) in SEGS.items():
            L = to_long(g[g.housing_type == ht], 'grid', freq)
            L['area_level'] = 'grid_1km'; L['side'], L['segment'], L['type'], L['period_kind'] = side, typ, typ, freq
            frames.append(L)
    df = pd.concat(frames, ignore_index=True)
    df = df.rename(columns={'n': 'n_underlying'})
    df['value_nominal'] = np.where(df.side == 'rent', 12 * df.v, df.v)
    df['concept'] = 'asking'
    df['concept_detail'] = np.where(df.side == 'rent', 'ImmoScout24 listings, net cold rent of apartments (hedonic, PUF v17)',
                                    np.where(df.segment == 'house', 'ImmoScout24 listings, houses for sale (hedonic, PUF v17)',
                                             'ImmoScout24 listings, apartments for sale (hedonic, PUF v17)'))
    df['source'] = 'rwi_redx_puf_v17'
    df['statistic'] = 'hedonic_index'; df['unit_of_measure'] = 'per_m2'; df['quality_adjustment'] = 'hedonic'
    df['n_kind'] = 'listings'
    dropped['non-positive index'] = int((df.value_nominal <= 0).sum())
    # geography
    U = pd.read_parquet(ROOT / 'std' / 'geo' / f'{SLUG}_units.parquet')
    for l in GEO_LEVELS: df[f'geo_{l}'] = None
    for l in GEO_LEVELS:
        m = df.area_level == l
        df.loc[m, f'geo_{l}'] = df.loc[m, 'object_id']
    m = df.area_level == 'gemeinde'
    df.loc[m, 'geo_kreis'] = df.loc[m, 'object_id'].str[:5]
    m = df.area_level.isin(['gemeinde', 'kreis'])
    df.loc[m, 'geo_state'] = df.loc[m, 'object_id'].str[:2]
    m = df.area_level == 'labour_market_region'
    lm = U[U.level == 'labour_market_region'].set_index('unit_code').parent_state
    df.loc[m, 'geo_state'] = df.loc[m, 'object_id'].map(lm)
    df['geo_national'] = 'DE'
    cfg = common.load_config(SLUG) if common else json.loads((ROOT / f'std/configs/{SLUG}.json').read_text())
    df = df.drop(columns='v')
    # SPEC 11.12: flats main (flat rent x flat price), annual rows main, quarterly rows an alternative, the incomplete
    # current year 2025 (January-November) and its quarters excluded; house prices separate (11.4: pairing them with flat
    # rents is a mixed-type row, flag_mixed_segment True, x_pair_segment 'flat').
    df = spec11_defaults(df)
    flat = df.segment == 'flat'
    yr = df.period_kind == 'year'
    inc = df.period.astype(str).str[:4] == '2025'
    df.loc[flat & yr & ~inc, ['x_main', 'x_row_role']] = [True, 'main']
    df.loc[flat & ~yr & ~inc, 'x_row_role'] = 'quarterly_alt'
    df.loc[flat & inc, 'x_row_role'] = 'incomplete_period'
    hs = df.segment == 'house'
    df.loc[hs, 'flag_mixed_segment'] = True
    df.loc[hs, 'x_pair_segment'] = 'flat'
    df.loc[hs, 'concept_detail'] = df.loc[hs, 'concept_detail'] + '; other: house prices kept separate (11.12); pairing with flat rents is mixed-type (11.4)'
    df = spec11_order(df)
    df, info = finalize(df, common, cfg, cluster_level='kreis')
    info['units_matched'] = {l: f"{int(df[df.area_level == l].object_id.isin(U[U.level == l].unit_code).mean() * 1000) / 10} percent of rows"
                             for l in GEO_LEVELS if (df.area_level == l).any()}
    sources = {f.name: dict(path=str(f), sha256=sha256(f), bytes=f.stat().st_size) for f in files + [RAW / 'Datenbeschreibung-REDX-v17.pdf']}
    path, meta = write_outputs(df, info, sources, dropped, {})
    yr = df.period_kind == 'year'
    rm = yr & (df.side == 'rent')
    pf = yr & (df.side == 'price') & (df.segment == 'flat')
    ss = sanity_slope(df, 'grid_1km', 'geo_national', rm, pf)[1:] + \
         sanity_slope(df, 'zip_code', 'geo_national', rm, pf)[1:] + \
         sanity_slope(df, 'gemeinde', 'geo_kreis', rm, pf) + sanity_slope(df, 'kreis', 'geo_state', rm, pf) + \
         sanity_slope(df, 'labour_market_region', 'geo_state', rm, pf)
    # flat rents vs house prices (segment differs: relabel)
    d2 = df[yr & (df.area_level.isin(['gemeinde', 'kreis'])) & ((df.side == 'rent') | (df.segment == 'house'))].copy()
    d2['segment'] = 'x'
    sh = sanity_slope(d2, 'gemeinde', 'geo_kreis', d2.side == 'rent', d2.side == 'price') + \
         sanity_slope(d2, 'kreis', 'geo_state', d2.side == 'rent', d2.side == 'price')
    for s_ in sh: s_['comparison'] += ' [flat rent vs HOUSE price]'
    intro = ('RWI-GEO-REDX public-use file v17: hedonic regional levels (EUR per m2) of apartment asking rents, apartment '
             'asking prices and house asking prices from ImmobilienScout24 listings, 2008-2025 (2025 = January-November), '
             'yearly and quarterly, at 1 km grid, zip code, municipality (Gemeinde), district (Kreis), labour-market region '
             'and national level. Asking values on both sides from the same platform.')
    instr = ('- Split halves: impossible in the PUF (no listing microdata; the FDZ Ruhr scientific-use file would allow them, '
             'Data_Access_Blockers / registry needs_user).\n'
             '- Other-period lags of the same area: yes (each listing enters one period, its last month, so sampling noise is '
             'independent across years; the V2 ledger used t-2).\n'
             '- Alternative price measure: house asking prices (segment house) against flat rents (segmentation rows).\n'
             '- Publisher hedonic adjustment only: no raw medians, so C0/C1 rungs cannot be built; one regression per housing '
             'type with coefficients common across space and time.')
    snote = ('Rent = 12 x apartment rent index, price = apartment purchase index (unless marked HOUSE), yearly, same area and '
             'year, no trims, no weights, no instrument. Grid cells and zip codes have no admin parent in std/geo, so only '
             'year-effects rows are shown for them.')
    lnote = ('V2 ledger rows: t-2 own-lag IV, p1/p99 trims within year, harmonic-mean NOBS weights; grid cells were compared '
             'within INSPIRE 10/50/100 km blocks and zip codes within two-digit zip regions (definitions not carried here). Admin-level V2 rows for comparison: '
             'municipalities within Kreis x year OLS 0.380 / 1.470 / 0.558 and IV 0.441 / 1.606 / 0.708 (N 7,998, 2010-2025); '
             'zip codes, year effects only, OLS 0.515 / 1.584 / 0.816 (N 25,032). The sanity rows here (gemeinde within Kreis '
             '0.339, zip codes with year effects 0.504) use all years 2008-2025 untrimmed and unweighted, without the t-2 '
             'availability restriction.')
    write_report(df, meta, info, dropped, intro, instr, ss + sh, snote, lnote, EXTRA_NOTES)
    xm = df.x_main
    r11, p11 = xm & (df.side == 'rent'), xm & (df.side == 'price')
    ss11 = sanity_slope(df, 'zip_code', 'geo_national', r11, p11)[1:] + sanity_slope(df, 'gemeinde', 'geo_kreis', r11, p11) + \
        sanity_slope(df, 'kreis', 'geo_state', r11, p11)
    changed = '\n'.join([
        '- Added SPEC 11 fields to every row: x_main, x_row_role, period_block (all), flag_mixed_segment, x_pair_segment, '
        'flag_exclude_summary (False), tlag_A/B, tlag_method, tlag_n_A/B (null), x_lag_quarters (null; annual main rows).',
        "- x_main True, role 'main': flat rents and flat (apartment) asking prices, yearly rows 2008-2024, every level.",
        "- x_main False: flat quarterly rows 2008Q1-2024Q4 ('quarterly_alt'); flat rows for 2025 (January-November) and "
        "2025Q1-2025Q4 ('incomplete_period', 11.12); all house-price rows ('other', flag_mixed_segment True, x_pair_segment "
        "'flat': a flat-rent x house-price comparison is a mixed-type row, 11.4).",
        '- half_A/half_B remain null; no time halves. Row count unchanged.'])
    with open(ROOT / 'std' / 'adapters' / f'{SLUG}_REPORT.md', 'a', encoding='ascii', errors='replace') as fh:
        fh.write(spec11_section(df, changed, ss11, 'Flat rent on flat price, yearly 2008-2024, untrimmed, unweighted; zip codes have no admin parent (year effects only).'))
    print('wrote', path, len(df))
    return path


EXTRA_NOTES = '''## Problems
- Asking rents and asking prices from the same platform; no transaction prices.
- The PUF suppresses region-periods with fewer than 50 listings, so thin areas (most municipalities) are missing and the
  missingness depends on market activity.
- The values are NOBS-weighted aggregates of grid-level hedonic effects from one regression per housing type
  (coefficients common across space and time); C0/C1 rungs and split halves are impossible.
- 2025 is January-November (2025Q4 is October-November only).
- Zip codes and grid cells have no admin parents in std/geo (no geometry join); zip codes have no population, so no band.
  Labour-market regions have no population (membership key not on disk) and no band; their state is the state of the
  core Kreis code.
- No state-level index is published; state codes are parents only.
- 'Weighted Mean' rows: national rows are the district sheet's NOBS-weighted mean (a location-weighted, not location-
  adjusted, national value).

## Open decisions
- Whether flat rents are compared with flat prices only (main) or also with house prices (segmentation rows).
- Whether quarterly rows are used at all (yearly is the V2 convention), and how the Tier 3 path treats the partial 2025.
- Comparison sets for grid cells and zip codes (V2 used INSPIRE blocks and two-digit zip regions, not admin parents).
'''


if __name__ == '__main__':
    build()
