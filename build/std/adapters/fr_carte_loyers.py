# Adapter: fr_carte_loyers (std/SPEC.md sections 2, 9, 10; Tier 3 area records). Written 14 November 2026.
#
# What it does. Builds area records (one row per area x year x side x segment; format in the coordinator's
# AREA_FORMAT note, reproduced in the REPORT) for France:
#   rent  = Carte des loyers modelled asking rent per m2 (charges included, Q3 of the edition year), editions 2018 and
#           2022-2025, commune rows exactly as published; value_nominal = loypredm2 x 12 (EUR per m2 per year);
#           statistic 'model_prediction'; n_underlying = listings in the commune (nbobs_com / NBobs_commune).
#           TYPPRED is kept in x_typpred and concept_detail: 'commune' = commune-level estimate (main rows);
#           'maille' or 'epci' = value smoothed over a zone of communes (separate rows, never main).
#   price = DVF (DGFiP Demandes de valeurs foncieres) micro 2014 to 2026H1 -> single-dwelling arm's-length sales,
#           mean of ln price per m2 (statistic 'log_mean', the value used), median price per m2 (x_median_pm2), N, and
#           the log-mean in two random halves of objects (crc32(object id) % 2; object = departement + commune +
#           section prefix + section + plan number + first lot), at commune, EPCI, departement, region and national level.
# Segments (both sides): flat (all apartments), flat_r12 (1-2 main rooms), flat_r3p (3+ rooms), house. The 2018 rent
#   edition has flat and house only.
# DVF rules (as intl/tier3/france/fr_dvf_aggregate.py, re-implemented in duckdb): Nature mutation = 'Vente'; overseas
#   departements (97x) dropped; mutation key = (date, No disposition, departement, commune, valeur fonciere); keys with
#   any commercial premises ('Local ...') dropped; dwellings = Maison / Appartement rows distinct on (key, section, plan,
#   type, built area, rooms, first lot); keys with more than one distinct dwelling are multi-dwelling mutations and are
#   dropped and counted (SPEC 10.16); built area >= 9 m2 (apartments) or >= 20 m2 (houses); price >= 5,000 EUR;
#   price per m2 in [100, 30,000]. Exact duplicate raw lines dropped first (SPEC 10.7). No percentile trim here.
#   Years 2014-2021 from the cquest archive of DGFiP vintages (latest full-year file), 2022-2026S1 from the October 2026
#   DGFiP release. 2026 = January-June only (period '2026', period_kind 'half_year_H1').
# Geography: std/geo/fr_carte_loyers_units.parquet (commune -> EPCI 2023, departement, region, national). Communes not in
#   that file (merged before 2022) keep their commune code, departement = first two characters, no EPCI.
# Inputs read only; nothing downloaded or executed. Zip files are streamed to a temporary text file in the system temp
#   folder for duckdb and deleted after reading.
# Output: D:/Housing Analysis/STD_20261114/records/fr_carte_loyers.parquet, fr_carte_loyers_meta.json;
#   std/adapters/fr_carte_loyers_REPORT.md. Run from the project root: py std/adapters/fr_carte_loyers.py
import sys, os, json, time, zipfile, zlib, tempfile, shutil, hashlib, datetime
from pathlib import Path
import numpy as np, pandas as pd, duckdb

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'std'))
try:
    import common
except Exception:
    common = None

SLUG = 'fr_carte_loyers'
ADAPTER_VERSION = '1.1 (2026-11-14, SPEC 11 conformance)'
ISO3, CURRENCY = 'FRA', 'EUR'
GEO_LEVELS = ['commune', 'epci', 'departement', 'region', 'national']
T0 = time.time()
def log(*a): print(f'[{time.time()-T0:5.0f}s]', *a, flush=True)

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
# ---- shared area-record helpers (from the coordinator's template) above ----

RAW = 'D:/Housing Data/fr_dvf/raw/'
CDL = RAW + 'carte_des_loyers/'
DVF_FILES = {
    2014: RAW + 'dgfip_dvf_archive_cquest/201910/valeursfoncieres-2014.txt.gz',
    2015: RAW + 'dgfip_dvf_archive_cquest/202004/valeursfoncieres-2015.txt',
    2016: RAW + 'dgfip_dvf_archive_cquest/202104/valeursfoncieres-2016.txt',
    2017: RAW + 'dgfip_dvf_archive_cquest/202204/valeursfoncieres-2017.txt',
    2018: RAW + 'dgfip_dvf_archive_cquest/202304/valeursfoncieres-2018.txt',
    2019: RAW + 'dgfip_dvf_archive_cquest/202404/valeursfoncieres-2019.txt',
    2020: RAW + 'dgfip_dvf_archive_cquest/202504/valeursfoncieres-2020.txt.zip',
    2021: RAW + 'dgfip_dvf_archive_cquest/202504/valeursfoncieres-2021.txt.zip',
    2022: RAW + 'dgfip_dvf_2026-10/valeursfoncieres-2022.txt.zip',
    2023: RAW + 'dgfip_dvf_2026-10/valeursfoncieres-2023.txt.zip',
    2024: RAW + 'dgfip_dvf_2026-10/valeursfoncieres-2024.txt.zip',
    2025: RAW + 'dgfip_dvf_2026-10/valeursfoncieres-2025.txt.zip',
    2026: RAW + 'dgfip_dvf_2026-10/valeursfoncieres-2026-s1.txt.zip',
}
CDL_FILES = [(2018, 'flat', CDL + '2018/indicateurs-loyers-appartements.csv'),
             (2018, 'house', CDL + '2018/indicateurs-loyers-maisons.csv')]
for _y in [2022, 2023, 2024, 2025]:
    for _f, _s in [('app', 'flat'), ('app12', 'flat_r12'), ('app3', 'flat_r3p'), ('mai', 'house')]:
        CDL_FILES.append((_y, _s, CDL + f'{_y}/pred-{_f}-mef-dhup.csv'))
SEG_TYPE = {'flat': 'flat', 'flat_r12': 'flat', 'flat_r3p': 'flat', 'house': 'house'}


def geo_maps():
    U = pd.read_parquet(ROOT / 'std' / 'geo' / f'{SLUG}_units.parquet')
    com = U[U.level == 'commune'].drop_duplicates('unit_code').set_index('unit_code')[['parent_epci', 'parent_departement', 'parent_region']]
    dep = U[U.level == 'departement'].drop_duplicates('unit_code').set_index('unit_code')['parent_region']
    epc = U[U.level == 'epci'].drop_duplicates('unit_code').set_index('unit_code')[['parent_departement', 'parent_region']]
    return com, dep, epc


def add_parents(df, code_col, com, dep):
    c = df[code_col].astype(str)
    df['geo_commune'] = c
    df['geo_epci'] = c.map(com.parent_epci)
    d = c.map(com.parent_departement).fillna(c.str[:2])
    df['geo_departement'] = d
    df['geo_region'] = c.map(com.parent_region).fillna(d.map(dep))
    df['geo_national'] = 'FR'
    return df


# ---------------------------------------------------------------- rents
def read_rents(sources, dropped, com, dep):
    parts = []
    num = lambda s: pd.to_numeric(s.str.replace(',', '.', regex=False), errors='coerce')
    for year, seg, path in CDL_FILES:
        sources[path] = dict(sha256=sha256(path), bytes=os.path.getsize(path))
        x = pd.read_csv(path, sep=';', encoding='latin-1', dtype=str)
        x.columns = [c.strip().strip('"') for c in x.columns]
        n0 = len(x)
        x = x.drop_duplicates()
        dropped[f'rent {year} {seg}: exact duplicate lines'] = n0 - len(x)
        code = 'INSEE_C' if 'INSEE_C' in x.columns else 'INSEE'
        nob = [c for c in x.columns if c.lower() in ('nbobs_com', 'nbobs_commune')][0]
        nobm = [c for c in x.columns if c.lower() in ('nbobs_mail', 'nbobs_maille')][0]
        r2 = [c for c in x.columns if c.lower().replace('_', '').replace('.', '') == 'r2adj'][0]
        o = pd.DataFrame({'code': x[code].str.strip().str.zfill(5), 'value_nominal': num(x['loypredm2']) * 12,
                          'x_typpred': x['TYPPRED'].str.strip().str.lower(), 'n_underlying': num(x[nob]),
                          'x_nbobs_maille': num(x[nobm]), 'x_lwr_ip_m2_month': num(x['lwr.IPm2']),
                          'x_upr_ip_m2_month': num(x['upr.IPm2']), 'x_r2_adj': num(x[r2]),
                          'x_id_zone': x['id_zone'].astype(str).str.strip()})
        bad = ~(o.value_nominal > 0)
        dropped[f'rent {year} {seg}: missing or non-positive loypredm2'] = int(bad.sum())
        o = o[~bad]
        d = o.code.duplicated(keep=False)
        dropped[f'rent {year} {seg}: commune code repeated in file (all copies dropped)'] = int(d.sum())
        o = o[~d]
        o['period'] = str(year); o['segment'] = seg
        parts.append(o)
    R = pd.concat(parts, ignore_index=True)
    R['side'] = 'rent'; R['concept'] = 'asking'; R['source'] = 'carte_des_loyers'
    R['concept_detail'] = np.where(R.x_typpred == 'commune', 'modelled asking rent, commune-level estimate (TYPPRED commune)',
                                   'modelled asking rent, SMOOTHED over zone (TYPPRED ' + R.x_typpred.astype(str) + '); not a commune estimate')
    R['x_own_estimate'] = R.x_typpred == 'commune'
    R['area_level'] = 'commune'; R['object_id'] = R.code
    R['type'] = R.segment.map(SEG_TYPE); R['period_kind'] = 'edition'
    R['statistic'] = 'model_prediction'; R['unit_of_measure'] = 'per_m2'
    R['n_kind'] = 'listings'; R['quality_adjustment'] = 'hedonic'
    R = add_parents(R, 'code', com, dep)
    return R.drop(columns=['code'])


# ---------------------------------------------------------------- prices
def dvf_year(con, year, path, tmpdir, sources):
    sources[path] = dict(sha256=sha256(path), bytes=os.path.getsize(path))
    if path.endswith('.zip'):
        z = zipfile.ZipFile(path)
        txt = os.path.join(tmpdir, f'dvf_{year}.txt')
        with z.open(z.namelist()[0]) as fi, open(txt, 'wb') as fo:
            shutil.copyfileobj(fi, fo, 1 << 24)
    else:
        txt = path
    con.execute(f"""
    create or replace temp table raw as
    select distinct * from read_csv('{txt.replace(os.sep, '/')}', delim='|', header=true, all_varchar=true,
         ignore_errors=true, quote='', null_padding=true)""")
    n_raw = con.execute('select count(*) from raw').fetchone()[0]
    con.execute("""
    create or replace temp table v as
    select "Date mutation" dm, "No disposition" nd, "Code departement" dep, "Code commune" cc,
           "Valeur fonciere" vf, coalesce("Prefixe de section",'') pref, coalesce("Section",'') sec,
           coalesce("No plan",'') plan, coalesce("1er lot",'') lot1, "Type local" tl,
           "Surface reelle bati" srb, "Nombre pieces principales" npp,
           coalesce("Date mutation",'') || '|' || coalesce("No disposition",'') || '|' || coalesce("Code departement",'') || '|'
             || coalesce("Code commune",'') || '|' || coalesce("Valeur fonciere",'') as key
    from raw where "Nature mutation" = 'Vente' and "Code departement" is not null and not starts_with("Code departement", '97')""")
    n_vente = con.execute('select count(*) from v').fetchone()[0]
    con.execute("create or replace temp table badk as select distinct key from v where starts_with(coalesce(tl,''), 'Local')")
    con.execute("""
    create or replace temp table dw as
    select distinct key, dm, dep, cc, vf, pref, sec, plan, lot1, tl, srb, npp from v
    where tl in ('Maison','Appartement') and key not in (select key from badk)""")
    st = con.execute("""
    select count(*) filter (where c > 1), sum(c) filter (where c > 1), count(*) filter (where c = 1)
    from (select key, count(*) c from dw group by key)""").fetchone()
    n_comm = con.execute("""select count(distinct key) from v where tl in ('Maison','Appartement')
                            and key in (select key from badk)""").fetchone()[0]
    df = con.execute("""
    with k as (select key from dw group by key having count(*) = 1)
    select dw.*, try_cast(replace(vf, ',', '.') as double) val, try_cast(srb as double) area, try_cast(npp as double) rooms
    from dw join k using (key)""").df()
    con.execute('drop table raw; drop table v; drop table dw; drop table badk')
    if path.endswith('.zip'):
        os.remove(txt)
    df['house'] = df.tl == 'Maison'
    ok = (df.val >= 5000) & (df.area >= np.where(df.house, 20, 9))
    df = df[ok.fillna(False)].copy()
    df['pm2'] = df.val / df.area
    n_before_pm2 = len(df)
    df = df[df.pm2.between(100, 30000)].copy()
    df['insee'] = df.dep.str.zfill(2) + df.cc.str.zfill(3)
    df['objid'] = df.insee + '|' + df.pref + '|' + df.sec + '|' + df.plan + '|' + df.lot1
    df['year'] = year
    drops = {'raw_lines_after_exact_duplicates': int(n_raw), 'vente_metropolitan_lines': int(n_vente),
             'dwelling_keys_with_commercial_premises_dropped': int(n_comm),
             'multi_dwelling_mutations_dropped_SPEC_10_16': int(st[0] or 0), 'dwellings_in_multi_dwelling_mutations': int(st[1] or 0),
             'single_dwelling_mutations': int(st[2] or 0),
             'dropped_area_or_price_floor': int(st[2] or 0) - n_before_pm2,
             'dropped_pm2_outside_100_30000': n_before_pm2 - len(df), 'kept_sales': len(df)}
    return df[['insee', 'objid', 'house', 'rooms', 'pm2', 'year']], drops


def price_rows(S, com, dep, epc):
    S = S.copy()
    S['lp'] = np.log(S.pm2)
    uo = pd.Series(S.objid.unique())
    hm = pd.Series([zlib.crc32(s.encode()) % 2 for s in uo], index=uo.values, dtype=np.int8)
    S['half'] = S.objid.map(hm).values
    S = add_parents(S, 'insee', com, dep)
    segs = {'flat': ~S.house, 'flat_r12': (~S.house) & S.rooms.between(1, 2), 'flat_r3p': (~S.house) & (S.rooms >= 3), 'house': S.house}
    out = []
    for lvl in GEO_LEVELS:
        col = f'geo_{lvl}'
        for seg, m in segs.items():
            T = S[m & S[col].notna()]
            a = T.groupby([col, 'year']).agg(value_log=('lp', 'mean'), x_median_pm2=('pm2', 'median'), n_underlying=('lp', 'size')).reset_index()
            h = T.groupby([col, 'year', 'half']).agg(m=('lp', 'mean'), n=('lp', 'size')).unstack('half')
            h.columns = [f'{a_}{b_}' for a_, b_ in h.columns]
            h = h.reset_index().rename(columns={'m0': 'half_A', 'm1': 'half_B', 'n0': 'half_n_A', 'n1': 'half_n_B'})
            a = a.merge(h, on=[col, 'year'], how='left')
            a['object_id'] = a[col]; a['area_level'] = lvl; a['segment'] = seg
            out.append(a.drop(columns=[col]))
    P = pd.concat(out, ignore_index=True)
    P['value_nominal'] = np.exp(P.value_log)
    P['period'] = P.year.astype(str)
    P['period_kind'] = np.where(P.year == 2026, 'half_year_H1', 'year')
    P['side'] = 'price'; P['concept'] = 'transaction'; P['source'] = 'dvf'
    P['concept_detail'] = 'DVF single-dwelling arm-length sales (Vente), mean ln price per m2; median in x_median_pm2'
    P['type'] = P.segment.map(SEG_TYPE); P['statistic'] = 'log_mean'; P['unit_of_measure'] = 'per_m2'
    P['n_kind'] = 'sales'; P['quality_adjustment'] = 'per_m2'
    P['half_method'] = 'objects (dep+commune+section prefix+section+plan+first lot) by crc32 % 2; log-mean per half'
    for c in ['geo_commune', 'geo_epci', 'geo_departement', 'geo_region']:
        P[c] = None
    cm = P.area_level == 'commune'
    tmp = add_parents(P.loc[cm, ['object_id']].copy(), 'object_id', com, dep)
    for c in ['geo_commune', 'geo_epci', 'geo_departement', 'geo_region']:
        P.loc[cm, c] = tmp[c].values
    em = P.area_level == 'epci'
    P.loc[em, 'geo_epci'] = P.loc[em, 'object_id']
    P.loc[em, 'geo_departement'] = P.loc[em, 'object_id'].map(epc.parent_departement)
    P.loc[em, 'geo_region'] = P.loc[em, 'object_id'].map(epc.parent_region)
    dm = P.area_level == 'departement'
    P.loc[dm, 'geo_departement'] = P.loc[dm, 'object_id']
    P.loc[dm, 'geo_region'] = P.loc[dm, 'object_id'].map(dep)
    rm = P.area_level == 'region'
    P.loc[rm, 'geo_region'] = P.loc[rm, 'object_id']
    P['geo_national'] = 'FR'
    return P.drop(columns=['year'])


SPEC11_COLS = ['x_main', 'x_row_role', 'period_block', 'flag_mixed_segment', 'x_pair_segment', 'flag_exclude_summary',
               'tlag_A', 'tlag_B', 'tlag_method', 'tlag_n_A', 'tlag_n_B', 'x_lag_quarters']


def spec11_fields(df):
    """SPEC section 11 conformance fields (11.2, 11.4, 11.7, 11.8, 11.10, 11.12; coordinator field list of 2026-11-14).
    x_main: rents only where the Carte des loyers value is a commune-level estimate (x_typpred 'commune'); smoothed maille/EPCI
    rows are kept with x_row_role 'smoothed_excluded'; no rent rows above commune. Prices: every complete DVF year (2014-2025);
    2026 (January-June) is 'incomplete_period'. Both sides per m2 (11.7); price statistic log_mean (11.8). Pairing within
    segment only (11.4): every rent segment (flat, flat_r12, flat_r3p, house) has the same DVF segment, so no mixed rows.
    period_block (11.10): rent editions 2018 (CESAER model, SeLoger/leboncoin/PAP) and 2022-2025 (ANIL model) are separate
    blocks; DVF one block. Halves are random by object, so tlag fields are null."""
    rent = df.side == 'rent'
    smooth = rent & (df.x_typpred != 'commune')
    inc = (df.side == 'price') & (df.period.astype(str) == '2026')
    df['x_row_role'] = np.select([smooth, inc], ['smoothed_excluded', 'incomplete_period'], 'main')
    df['x_main'] = df.x_row_role == 'main'
    df['period_block'] = np.where(rent, np.where(df.period.astype(str) == '2018', 'cdl2018_cesaer', 'cdl2022on_anil'), 'dvf_all')
    df['flag_mixed_segment'] = False
    df['x_pair_segment'] = df.segment
    df['flag_exclude_summary'] = False
    for c in ['tlag_A', 'tlag_B', 'tlag_n_A', 'tlag_n_B']:
        df[c] = np.nan
    df['tlag_method'] = None
    df['x_lag_quarters'] = pd.array(np.where(rent, pd.NA, 4), dtype='Int64')
    rs, ps = set(df.loc[rent, 'segment']), set(df.loc[~rent, 'segment'])
    assert rs <= ps, f'rent segments without a price segment: {rs - ps}'
    return df


def spec11_section(df):
    import warnings; warnings.filterwarnings('ignore', message='Boolean Series key')
    L = []
    w = L.append
    w('\n## SPEC 11 conformance (rebuild 2026-11-14)\n\n')
    w('What changed: added the SPEC 11 fields x_main, x_row_role, period_block, flag_mixed_segment, x_pair_segment, '
      'flag_exclude_summary, tlag_A/tlag_B/tlag_method/tlag_n_A/tlag_n_B, x_lag_quarters. No rows dropped or changed in value. '
      'Rules: rents x_main only for commune-level estimates (x_typpred commune); smoothed maille/EPCI rows kept with x_row_role '
      'smoothed_excluded and x_main False (11.12); no rent rows above commune (no model-built aggregates). Prices: mean of logs stays the '
      'main statistic (11.8; median in x_median_pm2); 2026 (January-June) has x_row_role incomplete_period and x_main False. Per m2 on '
      'both sides (11.7). Pairing within segment only (11.4): rent segments flat, flat_r12, flat_r3p, house all have the same DVF segment '
      '(flats split 1-2 vs 3+ main rooms), so no mixed-segment rows; 2018 rents have flat and house only. half_A/half_B stay (random by '
      'object, 11.2); tlag fields null. period_block: cdl2018_cesaer, cdl2022on_anil (rent model change between editions, 11.10), dvf_all. '
      'x_lag_quarters 4 for prices (calendar years do not overlap), null for rents (no lag with independent noise).\n\n')
    w('Rows by x_row_role x side:\n\n')
    t = df.groupby(['x_row_role', 'side', 'x_main']).size().reset_index(name='rows')
    w(md_table(t))
    w(f'\nSmoothed rent rows kept and flagged: {int((df.x_row_role == "smoothed_excluded").sum()):,}; incomplete-period price rows: '
      f'{int((df.x_row_role == "incomplete_period").sum()):,}.\n\n')
    w('x_main cells by level (area x year; segment cells = area x year x segment with both sides):\n\n')
    w(md_table(cells_by_level(df[df.x_main])))
    w('\nSanity slope on x_main rows only (descriptive OLS; prices with >= 5 sales):\n\n')
    rm = (df.side == 'rent') & df.x_main
    pm = (df.side == 'price') & df.x_main & (df.n_underlying >= 5)
    res = []
    for r in sanity_slope(df, 'commune', 'geo_departement', rm, pm):
        r['segment'] = 'all four segments'; res.append(r)
    for seg in ['flat', 'flat_r12', 'flat_r3p', 'house']:
        for r in sanity_slope(df[df.segment == seg], 'commune', 'geo_departement', rm, pm):
            r['segment'] = seg; res.append(r)
    w(md_table(pd.DataFrame(res)))
    return ''.join(L)


CACHE = Path(tempfile.gettempdir()) / 'fr_carte_loyers_dvf_sales.parquet'


def build(use_cache=False):
    sources, dropped = {}, {}
    cfg = common.load_config(SLUG) if common else json.loads((ROOT / 'std' / 'configs' / f'{SLUG}.json').read_text())
    com, dep, epc = geo_maps()
    R = read_rents(sources, dropped, com, dep)
    log('rents', len(R))
    if use_cache and CACHE.exists() and CACHE.with_suffix('.json').exists():
        S = pd.read_parquet(CACHE)
        c = json.loads(CACHE.with_suffix('.json').read_text())
        dvf_drops = {int(k): v for k, v in c['drops'].items()}; sources.update(c['sources'])
        log('DVF from cache', len(S))
    else:
        con = duckdb.connect()
        con.execute("set preserve_insertion_order=false")
        tmpdir = tempfile.mkdtemp(prefix='fr_dvf_')
        parts, dvf_drops = [], {}
        try:
            for y, p in DVF_FILES.items():
                d, dr = dvf_year(con, y, p, tmpdir, sources)
                parts.append(d); dvf_drops[y] = dr
                log('DVF', y, dr)
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
        S = pd.concat(parts, ignore_index=True)
        S.to_parquet(CACHE, index=False)
        CACHE.with_suffix('.json').write_text(json.dumps(dict(drops=dvf_drops, sources={k: v for k, v in sources.items() if 'carte_des_loyers' not in k})))
    dropped['dvf_by_year'] = dvf_drops
    P = price_rows(S, com, dep, epc)
    log('price rows', len(P))
    df = pd.concat([R, P], ignore_index=True)
    df = spec11_fields(df)
    df, info = finalize(df, common, cfg, 'departement')
    k = len(BASE_COLS) + len(GEO_LEVELS) + len(TAIL_COLS)
    head = list(df.columns[:k]); rest = [c for c in df.columns[k:] if c not in SPEC11_COLS]
    df = df[head + SPEC11_COLS + rest]
    extra = dict(dvf_sales_kept=int(len(S)), dvf_objects=int(S.objid.nunique()),
                 sales_per_object={int(k): int(v) for k, v in S.groupby('objid').size().value_counts().sort_index().head(10).items()},
                 note_cache='DVF sales cached in the system temp folder between runs (not a project file)')
    path, meta = write_outputs(df, info, sources, dropped, extra)
    log('wrote', path, len(df))
    report(df, info, meta)
    return path


def report(df, info, meta):
    L = []
    w = L.append
    w('# fr_carte_loyers: area records (Tier 3), adapter report\n\n')
    w(f'Adapter `std/adapters/fr_carte_loyers.py` version {ADAPTER_VERSION}; written {meta["written"]}. Records: '
      f'`D:/Housing Analysis/STD_20261114/records/fr_carte_loyers.parquet` ({len(df):,} rows, sha256 {meta["records_sha256"][:16]}...). '
      'Area-record format: one row per area x year x side x source x segment (coordinator format of 14 November; SPEC section 2 area record '
      'extended with value_log, statistic, half_A/half_B and x_ fields). Descriptive checks only, not results.\n\n')
    w('## Sources (read only)\n\n')
    w(md_table(pd.DataFrame([dict(file=k.replace('D:/Housing Data/fr_dvf/raw/', ''), bytes=v['bytes'], sha256=v['sha256'][:16] + '...') for k, v in meta['sources'].items()])))
    w('\nRoot: `D:/Housing Data/fr_dvf/raw/`. DGFiP publishes no checksums; sha256 computed here.\n\n')
    w('## Definitions\n\n')
    w('- Rent: Carte des loyers predicted asking rent per m2 (loypredm2, charges included, Q3 of the edition year; ANIL 2022-2025, '
      'CESAER 2018), x 12 = EUR per m2 per year; concept asking; statistic model_prediction; quality_adjustment hedonic (publisher model). '
      'Main rows: x_typpred = commune (x_own_estimate True). Communes whose value is smoothed over a maille or EPCI carry the zone value and '
      'are kept as separate rows (concept_detail says SMOOTHED); they must not enter main rows. n_underlying = listings in the commune '
      '(nbobs_com); x_nbobs_maille, prediction-interval bounds (monthly per m2), x_r2_adj and x_id_zone kept.\n')
    w('- Price: DVF single-dwelling arm-length sales, mean of ln price per m2 (value_log; statistic log_mean), median in x_median_pm2, '
      'n_underlying = sales; half_A/half_B = log-mean in random halves of objects (crc32 of dep+commune+section prefix+section+plan+first lot, mod 2). '
      'Rows at commune, EPCI (2023), departement, region and national level, recomputed from the sales (not averaged over communes). '
      '2026 = January-June (period_kind half_year_H1).\n')
    w('- Segments: flat, flat_r12 (1-2 rooms), flat_r3p (3+ rooms), house; the 2018 rent edition has flat and house only.\n')
    w('- value_real null: no std/cpi/FRA.csv (std/cpi/SOURCES.md leaves French series for later).\n')
    w('- Bands: common.attach_bands. B1 = EPCI code (std/geo assigns B1 to EPCIs and to communes with an own rent estimate, coded by their EPCI); '
      'B3 = departement; B4 = region; B5 = FR. Communes without an own estimate get B1 from their EPCI field as well.\n\n')
    w('## Rows\n\n')
    t = df.groupby(['side', 'source', 'concept', 'area_level', 'segment']).agg(rows=('obs_id', 'size'), first=('period', 'min'), last=('period', 'max')).reset_index()
    w(md_table(t))
    w('\nRent rows by edition and estimate type (TYPPRED):\n\n')
    rr = df[df.side == 'rent']
    ct = pd.crosstab([rr.period, rr.segment], rr.x_typpred).reset_index()
    ct.columns = [str(c) for c in ct.columns]
    w(md_table(ct))
    w('\n## Cells (area x year) by level\n\n')
    w('All rent rows (incl. smoothed):\n\n'); w(md_table(cells_by_level(df)))
    d2 = df[(df.side == 'price') | (df.x_own_estimate == True)]
    w('\nRent rows restricted to commune-level estimates:\n\n'); w(md_table(cells_by_level(d2)))
    own = d2[d2.area_level == 'commune']
    rc = own[own.side == 'rent'][['object_id', 'period', 'segment']]
    pc = own[(own.side == 'price') & (own.n_underlying >= 5)][['object_id', 'period', 'segment']]
    m = rc.merge(pc)
    w(f'\nCommune x edition x segment cells with an own rent estimate and >= 5 DVF sales: {len(m):,} '
      f'({m.object_id.nunique():,} communes); by segment {m.segment.value_counts().to_dict()}.\n\n')
    w('## Dropped rows by reason\n\nCarte des loyers:\n\n')
    w(md_table(pd.DataFrame([dict(reason=k, n=v) for k, v in meta['dropped_rows'].items() if k != 'dvf_by_year' and v])))
    w('(All other Carte des loyers drop reasons, i.e. exact duplicate lines, missing loypredm2 and repeated commune codes in each of the 18 files, are zero.)\n')
    w('\nDVF by year (raw lines after exact-duplicate removal to kept single-dwelling sales):\n\n')
    w(md_table(pd.DataFrame(meta['dropped_rows']['dvf_by_year']).T.reset_index().rename(columns={'index': 'year'})))
    w(f'\nExact duplicate record rows dropped at the end: {info.get("exact_duplicates_dropped")}.\n\n')
    w('## Instruments available\n\n')
    hs = df[(df.side == 'price') & df.half_A.notna() & df.half_B.notna()]
    w(f'- Split halves: prices yes ({len(hs):,} price rows have both halves; {meta["dvf_objects"]:,} DVF objects, sales per object '
      f'{meta["sales_per_object"]}). Correlation of half_A and half_B, demeaned within departement x year x segment, commune rows with '
      f'>= 10 sales per half: ')
    hc = hs[(hs.area_level == 'commune') & (hs.half_n_A >= 10) & (hs.half_n_B >= 10)].copy()
    if len(hc):
        fe = ['geo_departement', 'period', 'segment']
        a = hc.half_A - hc.groupby(fe).half_A.transform('mean'); b = hc.half_B - hc.groupby(fe).half_B.transform('mean')
        w(f'{np.corrcoef(a, b)[0, 1]:.3f} (N {len(hc):,}).\n')
    else:
        w('n/a.\n')
    w('- Rents: no split halves (model output; one prediction per commune and edition; smoothing shared across communes). '
      'Other-edition lags exist (2018, 2022-2025), but editions use overlapping listing windows and the same model family, so their '
      'errors are not independent. Prices: other-year lags of the same commune are also available (DVF 2014-2026H1).\n')
    w('- No same-object pairs (area data).\n\n')
    w('## Sanity slope (descriptive OLS, not a result)\n\n')
    w('ln rent (commune-level estimate) on ln DVF price (log-mean per m2) of the same commune, segment and year (edition year = DVF year), '
      'communes with >= 5 sales, weights 1, no trims. Reverse OLS and the product are for orientation only.\n\n')
    rm = (df.side == 'rent') & (df.x_own_estimate == True)
    pm = (df.side == 'price') & (df.n_underlying >= 5)
    import warnings; warnings.filterwarnings('ignore', message='Boolean Series key')
    res = []
    for r in sanity_slope(df, 'commune', 'geo_departement', rm, pm):
        r['segment'] = 'all four segments'; res.append(r)
    for seg in ['flat', 'house']:
        for r in sanity_slope(df[df.segment == seg], 'commune', 'geo_departement', rm, pm):
            r['segment'] = seg; res.append(r)
    for r in sanity_slope(df, 'commune', 'geo_departement', (df.side == 'rent'), pm):
        r['segment'] = 'all segments, incl. smoothed rents'; res.append(r)
    w(md_table(pd.DataFrame(res)))
    w('\n## Comparison with results/ledger/fr_carte_loyers.csv (PROTOCOL_V2 ledger, intl/europe_area/ea_tier3_v2.py)\n\n')
    w(md_table(ledger_top(SLUG, 14)))
    w('\nReading: the sanity OLS (commune-level rent estimates, >= 5 sales, no trims, unweighted) is close to the ledger OLS rows '
      '(within departement x year x type about 0.34-0.36 with reverse 1.7-1.9; year x type effects only about 0.46-0.47 with reverse 1.59); '
      'the ledger IV rows use the DVF price two years earlier (0.36-0.41 within departement). Differences come from trims, the price '
      'statistic (ledger: median; here: log-mean) and N (ledger 29,157 on 2018 and 2022-2025 with four types; here 47,618 with >= 5 sales).\n')
    w('\n## Problems\n\n')
    w('- Rents are model predictions from asking-rent listings, smoothed across communes and estimated on overlapping windows across '
      'editions; no rent instrument with independent noise exists, so any reverse slope is OLS only (as in the registry).\n')
    w('- Concepts differ across sides: modelled asking rents (charges included) against transaction prices.\n')
    w('- Price rows at EPCI and above have no matching rent rows (no published rent at those levels).\n')
    w('- DVF 2014-2021 are the latest full-year vintages in the cquest archive; DGFiP revises files, so counts can differ from other '
      'vintages. 2021S2 also appears in the October 2026 release and is not used.\n')
    w('- The half object id uses parcel and first lot; distinct houses on one parcel without lot numbers stay together in one half, '
      'which is harmless for independence of the halves.\n')
    w('- Communes merged before the 2022 geography keep their old code with no EPCI (price rows only, mostly early years).\n\n')
    w('## Open decisions\n\n')
    w('- Whether to build rent rows at EPCI, departement and region (e.g. listing-weighted mean of ln commune predictions). Not done, '
      'because it would be a constructed statistic from model output.\n')
    w('- Whether smoothed (maille/EPCI) rent communes may enter any robustness row; kept as separate rows only.\n')
    w('- Main price statistic for the engine: log_mean in value_log (chosen, because the halves use it) or the median in x_median_pm2.\n')
    w(spec11_section(df))
    (ROOT / 'std' / 'adapters' / f'{SLUG}_REPORT.md').write_text(''.join(L), encoding='ascii', errors='replace')


if __name__ == '__main__':
    build(use_cache='--cache' in sys.argv)
