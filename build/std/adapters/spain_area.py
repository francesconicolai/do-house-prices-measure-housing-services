# Adapter: spain_area (std/SPEC.md section 9; Tier 3 area-aggregate records). Written 14 November 2026.
#
# What it does. Maps the published Spanish area aggregates to the common area record (SPEC section 2, area record, as
# extended in the coordinator's AREA_FORMAT of 14 November 2026): one row per area x period x side x source x segment x
# statistic. Sources with different concepts are kept as separate `source` values and are never pooled into one row:
#   serpavi            rent, contract_stock: MIVAU SERPAVI, leases in force declared in personal income tax (IRPF, modelo
#                      100), median monthly rent per m2 and per dwelling, collective (flat) and single-family (house)
#                      dwellings, 2011-2024; census section, municipality, province and autonomous-community sheets as
#                      published. n = let dwellings. Municipality rows carry split halves (see below).
#   incasol            rent, contract_new: Generalitat de Catalunya INCASOL bond-deposit register (qww9-bvhh), mean monthly
#                      rent per contract of new leases by municipality; quarterly rows (2019Q1-2026Q2) and annual rows from
#                      the publisher's full-year ('gener-desembre') line (2007-2025). The cumulative year-to-date lines
#                      (gener-juny, gener-setembre) are dropped, so no contract is counted twice.
#   incasol_bcn        rent, contract_new: same register, Barcelona barri file (trimestral_bcn_lloguer_m2.xlsx), mean
#                      monthly rent per m2, quarterly and full-year (cumulative Q1-Q4 column), 2014-2026Q2.
#   mivau              price, appraisal: MIVAU 'valor tasado de vivienda libre', mean appraised value per m2, municipalities
#                      over 25,000, quarterly 2005Q1-2026Q2; annual rows = appraisal-count-weighted mean of the quarters.
#                      Segments: all; up to 5 years old; over 5 years old (from 2014 sheets with the age split).
#   ine69337_irpf      rent, contract_stock: INE Indicadores Urbanos 69337, IRPF-declared rents of leases in force by
#                      sub-city district and city, 2017-2024 (mean and median, per m2 annual and per dwelling monthly).
#   ine69337_notarial  price, transaction (concept_detail notarial): same table, Notariado mean price per dwelling and per m2,
#                      all dwellings, flats (piso) and single-family (unifamiliar), 2011, 2013, 2015-2025.
#   registradors_bcn   price, transaction (concept_detail registered sales, Generalitat/Registradors): Barcelona barri
#                      mean price per built m2 of used, new and all free-market sales, 2025 quarters and year, 2026 Jan-Jun.
# Excluded: RP304 listings (542 rows; thin-scrape exclusion of STANDARDIZATION_PLAN Step 1); INCASOL supramunicipal file
# hepw-33ik (comarques, not a std/geo level); SERPAVI 'Distritos' sheet (census districts, not a std/geo level).
#
# Split halves (half_A, half_B; ln values):
#   serpavi municipality rows: count-weighted mean of ln section medians over the municipality's census sections with
#     crc32(CUSEC) % 2 == 0 (A) or 1 (B). This is a split by sub-area (sections), not by lease. The full-sample analogue
#     (count-weighted mean of ln section medians over all sections) is in x_section_logmean, so instrument and regressor
#     use the same statistic; value_nominal is the published municipal median.
#   mivau annual rows: ln of the count-weighted mean over quarters 1+3 (A) and 2+4 (B). Time halves of appraisals (different
#     appraisals), not random object halves.
#   incasol annual rows (2019-2025) and incasol_bcn annual rows: half-years Q1+Q2 (A) vs Q3+Q4 (B) (time halves; incasol:
#     ln of contract-weighted mean; incasol_bcn: mean of ln quarterly values, counts not published).
#   registradors_bcn 2025 rows: Q1+Q2 vs Q3+Q4, count-weighted (time halves).
#   No halves elsewhere (INE 69337 publishes district aggregates only).
#
# Geography (std/geo/spain_area_units.parquet levels): census_section (CUSEC, 10 digits), barcelona_barri (1-73),
# ine_subcity_district (INE label, e.g. 'Abrantes (Madrid)'), municipality (5-digit INE code; also geo_municipality_over_25k
# where the code is in that universe), province (2 digits), autonomous_community (2 digits), national ('ES').
# Rent caps: flag_rent_cap = Catalan row in a cap period (Llei 11/2020: 2020Q4-2022Q1, annual 2020-2022; Ley 12/2023
# tensioned areas: 2024Q2 on, annual 2024 on). This is a Catalonia-wide period flag: the lists of capped municipalities are
# not on disk, so it does not say whether the municipality itself was capped.
# Output: D:/Housing Analysis/STD_20261114/records/spain_area.parquet and spain_area_meta.json; std/adapters/spain_area_REPORT.md.
# Run from the project root: py std/adapters/spain_area.py
import sys, re, json, time, zlib, hashlib, datetime, unicodedata, difflib
from pathlib import Path
import numpy as np, pandas as pd, xlrd, openpyxl

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'std'))
import common

SLUG = 'spain_area'
ADAPTER_VERSION = '1.1 (2026-11-14, SPEC 11 conformance)'
ISO3, CURRENCY = 'ESP', 'EUR'
GEO_LEVELS = ['census_section', 'barcelona_barri', 'ine_subcity_district', 'municipality', 'municipality_over_25k',
              'province', 'autonomous_community', 'national']
SERP_X = Path('D:/Housing Data/es_serpavi/raw/2026-03_09_bd_SERPAVI_2011-2024_-_DEFINITIVO_WEB_v2.xlsx')
SERP_SEC = Path('D:/Housing Data/es_serpavi/derived/serpavi_Secciones_censales.parquet')   # parsed sheets of SERP_X
SERP_MUN = Path('D:/Housing Data/es_serpavi/derived/serpavi_Municipios.parquet')           # (cache from es_muni_v2.py)
MIV = Path('D:/Housing Data/es_mivau_valor_tasado/raw/35103500.XLS')
CAT = Path('D:/Housing Data/es_catalonia_rents/raw/qww9-bvhh.csv')
RAW = Path('D:/Housing Data/worldwide_rent_price_20261113/raw')
INE = RAW / 'RP301/69337.csv'
BCN_R = RAW / 'RP305/trimestral_bcn_lloguer_m2.xlsx'
BCN_S25, BCN_S26 = RAW / 'RP305/Trimestrals_Barcelona_2025.xlsx', RAW / 'RP305/Trimestrals_Barcelona_2026.xlsx'
T0 = time.time()
def log(*a): print(f'[{time.time()-T0:5.0f}s]', *a, flush=True)

# ---- shared area-record helpers (from the coordinator template; obs_id extended with statistic and unit) -------------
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


def finalize(df: pd.DataFrame, cfg: dict):
    geo_cols = [f'geo_{l}' for l in GEO_LEVELS]
    for c in BASE_COLS + geo_cols + TAIL_COLS:
        if c not in df.columns: df[c] = None
    df['dataset'] = SLUG; df['object_level'] = 'area'; df['currency'] = CURRENCY
    df['value_nominal'] = pd.to_numeric(df['value_nominal'], errors='coerce')
    n_in = len(df)
    df = df[np.isfinite(df.value_nominal) & (df.value_nominal > 0)].copy()
    info = {'nonpositive_or_missing_value_dropped': n_in - len(df)}
    df['value_log'] = np.log(df.value_nominal)
    df['value_log_mean'] = np.where(df.statistic == 'log_mean', df.value_log, np.nan)
    df['value_log_median'] = np.where(df.statistic == 'median', df.value_log, np.nan)
    df['date'] = period_date(df.period)
    vr, note = common.cpi_deflate(df.value_nominal, df.period, ISO3)
    df['value_real'] = vr; info['cpi'] = note
    df['weight'] = pd.to_numeric(df.n_underlying, errors='coerce').where(lambda s: s > 0).fillna(1.0)
    for f in ['flag_regulated', 'flag_social', 'flag_benefit_selected', 'flag_rent_cap']:
        df[f] = df[f].astype(object).where(df[f].notna(), False).astype(bool)
    df['obs_id'] = (df.source.astype(str) + '|' + df.side + '|' + df.segment.astype(str) + '|' + df.statistic + '|' +
                    df.unit_of_measure + '|' + df.area_level + '|' + df.object_id.astype(str) + '|' + df.period.astype(str))
    n0 = len(df)
    df = df.drop_duplicates(subset=[c for c in df.columns if c not in ('date',)])
    info['exact_duplicates_dropped'] = n0 - len(df)
    dup = df.obs_id.duplicated(keep=False)
    if dup.any():
        raise ValueError(f'obs_id not unique: {df.loc[dup, "obs_id"].head().tolist()}')
    # cluster: province for municipality and coarser-than-section rows; municipality (city) for sections, districts, barris
    df['cluster'] = np.where(df.area_level.isin(['census_section', 'barcelona_barri', 'ine_subcity_district']),
                             df.geo_municipality, np.where(df.area_level == 'municipality', df.geo_province,
                             np.where(df.area_level == 'province', df.geo_autonomous_community, df.geo_national)))
    df, binfo = common.attach_bands(df, SLUG, geo_cols)
    info['bands'] = binfo
    df = df[BASE_COLS + geo_cols + TAIL_COLS + [c for c in df.columns if c not in BASE_COLS + geo_cols + TAIL_COLS]]
    info['validation'] = common.validate_records(df, cfg)
    return df.reset_index(drop=True), info


def md_table(d: pd.DataFrame) -> str:
    if d is None or not len(d): return '(none)\n'
    d = d.astype(object).where(d.notna(), '')
    s = '| ' + ' | '.join(map(str, d.columns)) + ' |\n|' + '---|' * len(d.columns) + '\n'
    for _, r in d.iterrows():
        s += '| ' + ' | '.join(str(v).replace('|', '/') for v in r.values) + ' |\n'
    return s
# ---- end shared helpers ---------------------------------------------------------------------------------------------

PROV2CCAA = {'04': '01', '11': '01', '14': '01', '18': '01', '21': '01', '23': '01', '29': '01', '41': '01', '22': '02', '44': '02',
             '50': '02', '33': '03', '07': '04', '35': '05', '38': '05', '39': '06', '05': '07', '09': '07', '24': '07', '34': '07',
             '37': '07', '40': '07', '42': '07', '47': '07', '49': '07', '02': '08', '13': '08', '16': '08', '19': '08', '45': '08',
             '08': '09', '17': '09', '25': '09', '43': '09', '03': '10', '12': '10', '46': '10', '06': '11', '10': '11', '15': '12',
             '27': '12', '32': '12', '36': '12', '28': '13', '30': '14', '31': '15', '01': '16', '20': '16', '48': '16', '26': '17',
             '51': '18', '52': '19'}
# INE 69337 city names -> INE municipality codes (standard INE codes; checked against the SERPAVI municipality names below)
CITY = {'Madrid': '28079', 'Barcelona': '08019', 'Val\u00e8ncia': '46250', 'Sevilla': '41091', 'Zaragoza': '50297',
        'C\u00f3rdoba': '14021', 'Vigo': '36057', 'M\u00e1laga': '29067', 'Palmas de Gran Canaria, Las': '35016',
        'Alacant/Alicante': '03014', 'Valladolid': '47186', 'Palma de Mallorca': '07040', 'Murcia': '30030',
        'Gij\u00f3n': '33024', 'Bilbao': '48020', "Hospitalet de Llobregat, L'": '08101', 'Vitoria-Gasteiz': '01059'}
CATALAN = {'08', '17', '25', '43'}
DROPPED = {}
SOURCES = {}


def drop(reason, n):
    DROPPED[reason] = DROPPED.get(reason, 0) + int(n)


def cap_flag(prov: pd.Series, period: pd.Series) -> pd.Series:
    p = period.astype(str); y = p.str[:4].astype(int)
    q = p.str.extract(r'Q(\d)')[0].astype(float)
    ann = q.isna()
    llei = np.where(ann, y.between(2020, 2022), ((y == 2020) & (q == 4)) | (y == 2021) | ((y == 2022) & (q == 1)))
    ley = np.where(ann, y >= 2024, (y > 2024) | ((y == 2024) & (q >= 2)))
    return pd.Series(prov.isin(CATALAN).values & (llei | ley), index=prov.index)


def geo_from_muni(df, code_col='geo_municipality'):
    df['geo_province'] = df[code_col].str[:2]
    df['geo_autonomous_community'] = df.geo_province.map(PROV2CCAA)
    df['geo_national'] = 'ES'
    return df


# ------------------------------------------------------------------------------------------------ SERPAVI
def serpavi(units):
    log('SERPAVI')
    sec = pd.read_parquet(SERP_SEC); mun = pd.read_parquet(SERP_MUN)
    out = []
    TYP = {'vc': ('flat', 'collective dwellings (VC)'), 'vu': ('house', 'single-family or rural dwellings (VU)')}

    def melt(df, idcol, level):
        rows = []
        for yy in range(11, 25):
            for t, (typ, lab) in TYP.items():
                n = pd.to_numeric(df.get(f'BI_ALVHEPCO_T{t.upper()}_{yy}'), errors='coerce')
                for var, unit in [(f'ALQM2_LV_M_{t.upper()}_{yy}', 'per_m2'), (f'ALQTBID12_M_{t.upper()}_{yy}', 'per_dwelling')]:
                    if var not in df.columns: continue
                    v = pd.to_numeric(df[var], errors='coerce')
                    x = pd.DataFrame({'object_id': df[idcol].astype(str), 'value_nominal': v * 12, 'n_underlying': n,
                                      'x_median_floor_area_m2': pd.to_numeric(df.get(f'SLVM2_M_{t.upper()}_{yy}'), errors='coerce')})
                    x['period'] = str(2000 + yy); x['segment'] = typ; x['type'] = typ; x['unit_of_measure'] = unit
                    x['concept_detail'] = f'serpavi_irpf_leases_in_force; {lab}; median of the {"monthly rent per m2" if unit == "per_m2" else "monthly rent per dwelling"} x 12'
                    rows.append(x)
        R = pd.concat(rows, ignore_index=True)
        drop(f'serpavi {level}: suppressed or empty cells', int(R.value_nominal.isna().sum()))
        R = R[R.value_nominal > 0].copy()
        R['area_level'] = level
        return R
    # census sections
    S = melt(sec, 'CUSEC', 'census_section')
    S['object_id'] = S.object_id.str.zfill(10)
    S['geo_census_section'] = S.object_id; S['geo_municipality'] = S.object_id.str[:5]
    # municipalities (published municipal medians) + split halves over sections
    M = melt(mun, 'CUMUN', 'municipality')
    M['object_id'] = M.object_id.str.zfill(5); M['geo_municipality'] = M.object_id
    # halves: n-weighted mean of ln section medians, sections split by crc32(CUSEC) % 2
    Sx = S[(S.n_underlying > 0)].copy()
    Sx['h'] = [zlib.crc32(c.encode()) % 2 for c in Sx.object_id]
    Sx['wl'] = np.log(Sx.value_nominal) * Sx.n_underlying
    key = ['geo_municipality', 'period', 'segment', 'unit_of_measure']
    full = Sx.groupby(key)[['wl', 'n_underlying']].sum()
    hh = Sx.groupby(key + ['h'])[['wl', 'n_underlying']].sum()
    H = pd.DataFrame({'x_section_logmean': full.wl / full.n_underlying, 'x_section_n': full.n_underlying})
    for h, s in [(0, 'A'), (1, 'B')]:
        g = hh.xs(h, level='h')
        H[f'half_{s}'] = g.wl / g.n_underlying; H[f'half_n_{s}'] = g.n_underlying
    H = H.reset_index()
    M = M.merge(H, on=key, how='left')
    M['half_method'] = np.where(M.half_A.notna() & M.half_B.notna(),
                                'serpavi: count-weighted mean of ln census-section medians over sections with crc32(CUSEC)%2==0 (A) / ==1 (B); split by sub-area, not by lease; full-sample analogue in x_section_logmean', None)
    M.loc[M.half_method.isna(), ['half_A', 'half_B']] = np.nan
    # province and autonomous community sheets (published)
    P_ = pd.read_excel(SERP_X, sheet_name='Provincias', dtype={'CPRO': str}); C_ = pd.read_excel(SERP_X, sheet_name='CCAA', dtype={'CCAA': str})
    P = melt(P_, 'CPRO', 'province'); P['object_id'] = P.object_id.str.zfill(2); P['geo_province'] = P.object_id
    P['geo_autonomous_community'] = P.geo_province.map(PROV2CCAA); P['geo_national'] = 'ES'
    C = melt(C_, 'CCAA', 'autonomous_community'); C['object_id'] = C.object_id.str.zfill(2); C['geo_autonomous_community'] = C.object_id; C['geo_national'] = 'ES'
    S = geo_from_muni(S); M = geo_from_muni(M)
    over = set(units.loc[units.level == 'municipality_over_25k', 'unit_code'])
    for d in (S, M):
        d['geo_municipality_over_25k'] = d.geo_municipality.where(d.geo_municipality.isin(over))
    R = pd.concat([S, M, P, C], ignore_index=True)
    R['source'] = 'serpavi'; R['side'] = 'rent'; R['concept'] = 'contract_stock'; R['period_kind'] = 'year'
    R['statistic'] = 'median'; R['n_kind'] = 'leases_in_force'
    R['quality_adjustment'] = np.where(R.unit_of_measure == 'per_m2', 'per_m2', 'none')
    R['flag_rent_cap'] = cap_flag(R.geo_province.fillna(''), R.period)
    SOURCES['serpavi'] = dict(file=str(SERP_X), note='sections and municipalities read from the parsed parquet copies of this workbook (D:/Housing Data/es_serpavi/derived, written by intl/spain_area/es_muni_v2.py); province and CCAA sheets read from the workbook',
                              sha256_xlsx=sha256(SERP_X), sha256_sections_parquet=sha256(SERP_SEC), sha256_municipalities_parquet=sha256(SERP_MUN))
    log('SERPAVI rows', len(R))
    return R, mun


# ------------------------------------------------------------------------------------------------ MIVAU
def nrm(s):
    s = unicodedata.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode().lower()
    s = re.sub(r'\(([^)]*)\)', r' \1 ', s); s = s.replace('/', ' ')
    s = re.sub(r"\b(el|la|los|las|l|els|les|o|a|as|os|de|del|d|i|y)\b", ' ', s.replace("'", ' '))
    return ' '.join(sorted(re.sub(r'[^a-z0-9 ]', ' ', s).split()))


def mivau(mun):
    """Parse the MIVAU appraisal workbook; match municipalities to INE codes by name within province (rules of
    intl/spain_area/es_muni_v2.py, re-implemented)."""
    log('MIVAU')
    wb = xlrd.open_workbook(MIV); mv = []
    def fl(v):
        try: return float(v)
        except (TypeError, ValueError): return np.nan
    for sn in wb.sheet_names():
        m_ = re.match(r'T(\d)A(\d{4})', sn.strip()); q, yr = int(m_.group(1)), int(m_.group(2))
        sh = wb.sheet_by_name(sn); new = sh.ncols >= 10; prov = None; start = False
        for i in range(sh.nrows):
            r = sh.row_values(i)
            if str(r[1]).strip() == 'Provincia': start = True; continue
            if not start: continue
            if str(r[1]).strip(): prov = str(r[1]).strip()
            name = str(r[2]).strip()
            if not name or prov is None: continue
            if new:
                mv.append(dict(prov=prov, muni=name, year=yr, q=q, v=fl(r[5]), n=fl(r[9]), v_new=fl(r[3]), n_new=fl(r[7]), v_old=fl(r[4]), n_old=fl(r[8])))
            else:
                mv.append(dict(prov=prov, muni=name, year=yr, q=q, v=fl(r[3]), n=fl(r[5]), v_new=np.nan, n_new=np.nan, v_old=np.nan, n_old=np.nan))
    MV = pd.DataFrame(mv)
    drop('mivau: rows without a total value (n.r or blank)', int((~(MV.v > 0)).sum()))
    MV = MV[MV.v > 0]
    PROV = mun[['CPRO', 'NPRO']].drop_duplicates()
    pmap = {}
    for p in MV.prov.unique():
        k = nrm(p); cands = {nrm(n): c for c, n in zip(PROV.CPRO, PROV.NPRO)}
        for n_, c in zip(PROV.NPRO, PROV.CPRO):
            for part in re.split(r'[/]', n_): cands[nrm(part)] = c
        g = difflib.get_close_matches(k, list(cands), n=1, cutoff=0.6)
        pmap[p] = cands.get(k) or (cands[g[0]] if g else ('38' if 'tenerife' in k else None))
    MV['CPRO'] = MV.prov.map(pmap)
    ALIAS = {'mahon': 'mao', 'mallorca palma': 'palma', 'vitoria': 'gasteiz vitoria', 'cruz detenerife santa': 'cruz santa tenerife'}
    allnames = {}
    for c, n_ in zip(mun.CUMUN, mun.NMUN):
        for k_ in [nrm(n_)] + [nrm(part) for part in n_.split('/')]: allnames.setdefault(k_, set()).add(c)
    mm = {}
    for (cp, mu) in MV[['CPRO', 'muni']].drop_duplicates().itertuples(index=False):
        cand = mun[mun.CPRO == cp] if cp is not None else mun.iloc[0:0]; names = {}
        for c, n_ in zip(cand.CUMUN, cand.NMUN):
            names[nrm(n_)] = c
            for part in n_.split('/'): names[nrm(part)] = c
        keys = [ALIAS.get(k_, k_) for k_ in [nrm(mu)] + [nrm(part) for part in mu.split('/')]]
        hit = next((names[k_] for k_ in keys if k_ in names), None)
        if hit is None:
            hit = next((list(allnames[k_])[0] for k_ in keys if k_ in allnames and len(allnames[k_]) == 1), None)
        if hit is None and names:
            g = difflib.get_close_matches(keys[0], list(names), n=1, cutoff=0.85); hit = names[g[0]] if g else None
        mm[(cp, mu)] = hit
    unmatched = sorted(f'{a}/{b}' for (a, b), v in mm.items() if v is None)
    MV['CUMUN'] = [mm.get((a, b)) for a, b in zip(MV.CPRO, MV.muni)]
    drop('mivau: municipality name not matched to an INE code', int(MV.CUMUN.isna().sum()))
    MV = MV.dropna(subset=['CUMUN'])
    MV['CUMUN'] = MV.CUMUN.astype(str).str.zfill(5)
    # a municipality listed twice in a quarter (province-label shifts) -> count-weighted mean
    def wmean(x, v, n):
        ok = (x[v] > 0) & (x[n] > 0)
        return pd.Series({v: np.average(x.loc[ok, v], weights=x.loc[ok, n]) if ok.any() else x[v].mean(), n: x.loc[ok, n].sum() if ok.any() else np.nan})
    ndup = int(MV.duplicated(['CUMUN', 'year', 'q']).sum())
    drop('mivau: duplicate municipality-quarter lines merged (count-weighted)', ndup)
    G = MV.groupby(['CUMUN', 'year', 'q'])
    Q = pd.concat([G.apply(wmean, v=v, n=n, include_groups=False) for v, n in [('v', 'n'), ('v_new', 'n_new'), ('v_old', 'n_old')]], axis=1).reset_index()
    rows = []
    SEG = [('v', 'n', 'all', 'all free-market dwellings'), ('v_new', 'n_new', 'all_upto5y', 'dwellings up to 5 years old'),
           ('v_old', 'n_old', 'all_over5y', 'dwellings over 5 years old')]
    for v, n, seg, lab in SEG:
        x = Q[Q[v] > 0][['CUMUN', 'year', 'q', v, n]].rename(columns={v: 'value_nominal', n: 'n_underlying'})
        x['period'] = x.year.astype(str) + 'Q' + x.q.astype(str); x['period_kind'] = 'quarter'; x['segment'] = seg
        x['concept_detail'] = f'mivau_valor_tasado_vivienda_libre; {lab}; mean appraised value per m2 in the quarter'
        rows.append(x)
        # annual: count-weighted mean over quarters; halves quarters 1+3 vs 2+4
        a = []
        for (cm, yr), z in Q[(Q[v] > 0)].groupby(['CUMUN', 'year']):
            def wm(qs):
                zz = z[z.q.isin(qs) & (z[n] > 0)]
                return (np.average(zz[v], weights=zz[n]), zz[n].sum(), len(zz)) if len(zz) else (np.nan, 0.0, 0)
            f, nf, kq = wm([1, 2, 3, 4]); A, nA, kA = wm([1, 3]); B, nB, kB = wm([2, 4])
            if not np.isfinite(f):
                f = z[v].mean(); nf = np.nan
            a.append(dict(CUMUN=cm, year=yr, value_nominal=f, n_underlying=nf, x_quarters=len(z),
                          half_A=np.log(A) if np.isfinite(A) else np.nan, half_B=np.log(B) if np.isfinite(B) else np.nan,
                          half_n_A=nA, half_n_B=nB))
        a = pd.DataFrame(a)
        a['period'] = a.year.astype(str); a['period_kind'] = 'year'; a['segment'] = seg
        a['half_method'] = np.where(a.half_A.notna() & a.half_B.notna(), 'mivau: ln count-weighted mean appraised value per m2 over quarters 1+3 (A) vs 2+4 (B); time halves of appraisals (different appraisals), not random object halves', None)
        a.loc[a.half_method.isna(), ['half_A', 'half_B']] = np.nan
        a['concept_detail'] = f'mivau_valor_tasado_vivienda_libre; {lab}; appraisal-count-weighted mean of the quarterly means per m2'
        rows.append(a)
    R = pd.concat(rows, ignore_index=True)
    R['object_id'] = R.CUMUN; R['geo_municipality'] = R.CUMUN; R['geo_municipality_over_25k'] = R.CUMUN
    R = geo_from_muni(R)
    R['area_level'] = 'municipality'; R['source'] = 'mivau'; R['side'] = 'price'; R['concept'] = 'appraisal'
    R['statistic'] = 'mean'; R['unit_of_measure'] = 'per_m2'; R['n_kind'] = 'appraisals'; R['quality_adjustment'] = 'per_m2'
    R['type'] = None
    R = R.drop(columns=['CUMUN', 'year', 'q'], errors='ignore')
    SOURCES['mivau'] = dict(file=str(MIV), sha256=sha256(MIV), municipalities_matched=int(MV.CUMUN.nunique()),
                            unmatched_names=unmatched)
    log('MIVAU rows', len(R), 'unmatched names', len(unmatched))
    return R


# ------------------------------------------------------------------------------------------------ INCASOL
QM = {'gener-mar': 1, 'abril-juny': 2, 'juliol-setembre': 3, 'octubre-desembre': 4}


def incasol():
    log('INCASOL')
    C = pd.read_csv(CAT, dtype={'Codi territorial': str}); C.columns = ['ambit', 'code', 'name', 'year', 'period', 'n', 'rent', 'band']
    n0 = len(C)
    C = C.drop_duplicates(); drop('incasol: exact duplicate rows', n0 - len(C))
    C = C[C.ambit.str.startswith('Municipi')].copy()
    C['CUMUN'] = C.code.astype(str).str.replace(r'\.0$', '', regex=True).str.zfill(5)
    C['q'] = C.period.map(lambda s: next((v for k, v in QM.items() if str(s).startswith(k)), np.nan))
    full = C.period.astype(str).str.startswith('gener-desembre')
    cum = C.q.isna() & ~full
    drop('incasol: cumulative year-to-date lines (gener-juny, gener-setembre) not used (would double count)', int(cum.sum()))
    C = C[~cum]
    bad = ~((C.rent > 0) & (C.n > 0))
    drop('incasol: suppressed rent (blank) or zero contracts', int(bad.sum()))
    C = C[~bad]
    full = C.period.astype(str).str.startswith('gener-desembre')
    Qr = C[C.q.notna()].copy()
    Qr['period'] = Qr.year.astype(str) + 'Q' + Qr.q.astype(int).astype(str); Qr['period_kind'] = 'quarter'
    Ar = C[full].copy(); Ar['period'] = Ar.year.astype(str); Ar['period_kind'] = 'year'
    # half-year halves for annual rows from the quarterly lines (2019 on)
    def hv(qs):
        z = Qr[Qr.q.isin(qs)]
        g = z.assign(w=z.rent * z.n).groupby(['CUMUN', 'year'])[['w', 'n']].sum()
        return pd.DataFrame({'l': np.log(g.w / g.n), 'n': g.n})
    A, B = hv([1, 2]), hv([3, 4])
    H = A.join(B, lsuffix='_A', rsuffix='_B', how='inner').reset_index()
    H = H.rename(columns={'l_A': 'half_A', 'l_B': 'half_B', 'n_A': 'half_n_A', 'n_B': 'half_n_B'})
    Ar = Ar.merge(H, on=['CUMUN', 'year'], how='left')
    Ar['half_method'] = np.where(Ar.half_A.notna(), 'incasol: ln contract-weighted mean rent of Q1+Q2 (A) vs Q3+Q4 (B) new leases; time halves (different contracts), not random halves', None)
    R = pd.concat([Qr, Ar], ignore_index=True)
    R['value_nominal'] = R.rent * 12; R['n_underlying'] = R.n
    R['object_id'] = R.CUMUN; R['geo_municipality'] = R.CUMUN
    R = geo_from_muni(R)
    R['area_level'] = 'municipality'; R['source'] = 'incasol'; R['side'] = 'rent'; R['concept'] = 'contract_new'
    R['concept_detail'] = 'incasol_bond_deposit_register; new leases; mean monthly rent per contract x 12; all dwelling types'
    R['segment'] = 'all'; R['type'] = None; R['statistic'] = 'mean'; R['unit_of_measure'] = 'per_dwelling'
    R['n_kind'] = 'new_leases'; R['quality_adjustment'] = 'none'
    R['x_rent_band'] = R.band
    R['flag_rent_cap'] = cap_flag(R.geo_province, R.period)
    R = R[[c for c in R.columns if c not in ('ambit', 'code', 'name', 'year', 'n', 'rent', 'band', 'q', 'CUMUN')]]
    SOURCES['incasol'] = dict(file=str(CAT), sha256=sha256(CAT))
    log('INCASOL rows', len(R))
    return R


# ------------------------------------------------------------------------------------------------ INE 69337
def ine69337(units):
    log('INE 69337')
    d = pd.read_csv(INE, sep=';', dtype=str, encoding='utf-8-sig')
    n0 = len(d); d = d.drop_duplicates(); drop('ine69337: exact duplicate rows', n0 - len(d))
    d = d[d.Municipios.notna()].copy()
    d['val'] = pd.to_numeric(d.Total.str.replace('.', '', regex=False).str.replace(',', '.', regex=False), errors='coerce')
    SPEC = [  # indicator prefix, side, source, segment, type, statistic, unit, annualise factor
        ('Alquiler anual medio por metro cuadrado', 'rent', 'mean', 'per_m2', 1, 'all', None),
        ('Mediana del alquiler anual por metro cuadrado', 'rent', 'median', 'per_m2', 1, 'all', None),
        ('Alquiler mensual medio', 'rent', 'mean', 'per_dwelling', 12, 'all', None),
        ('Mediana del alquiler mensual', 'rent', 'median', 'per_dwelling', 12, 'all', None),
        ('Precio medio de la vivienda (', 'price', 'mean', 'per_dwelling', 1, 'all', None),
        ('Precio medio de la vivienda tipo piso (', 'price', 'mean', 'per_dwelling', 1, 'flat', 'flat'),
        ('Precio medio de la vivienda tipo unifamiliar (', 'price', 'mean', 'per_dwelling', 1, 'house', 'house'),
        ('Precio medio por metro cuadrado de la vivienda (', 'price', 'mean', 'per_m2', 1, 'all', None),
        ('Precio medio por metro cuadrado de la vivienda tipo piso', 'price', 'mean', 'per_m2', 1, 'flat', 'flat'),
        ('Precio medio por metro cuadrado de la vivienda tipo unifamiliar', 'price', 'mean', 'per_m2', 1, 'house', 'house')]
    def which(s):
        best = None
        for sp in SPEC:
            if s.startswith(sp[0]) and (best is None or len(sp[0]) > len(best[0])): best = sp
        return best
    d['sp'] = d.Indicadores.map(which)
    d = d[d.sp.notna()]
    rows = []
    for sp, g in d.groupby(d.sp.map(lambda t: t[0])):
        _, side, stat, unit, fac, seg, typ = which(sp)
        x = pd.DataFrame({'value_nominal': g.val * fac, 'period': g.Periodo.astype(str), 'city': g.Municipios.values,
                          'district': g.Subciudad.values})
        x['side'] = side; x['statistic'] = stat; x['unit_of_measure'] = unit; x['segment'] = seg; x['type'] = typ
        rows.append(x)
    R = pd.concat(rows, ignore_index=True)
    drop('ine69337: empty cells', int(R.value_nominal.isna().sum()))
    R = R[R.value_nominal > 0].copy()
    R['geo_municipality'] = R.city.map(CITY)
    if R.geo_municipality.isna().any():
        raise ValueError(f'unmapped INE cities {R.loc[R.geo_municipality.isna(), "city"].unique()}')
    isd = R.district.notna()
    R['area_level'] = np.where(isd, 'ine_subcity_district', 'municipality')
    R['object_id'] = np.where(isd, R.district, R.geo_municipality)
    R['geo_ine_subcity_district'] = R.district
    R = geo_from_muni(R)
    over = set(units.loc[units.level == 'municipality_over_25k', 'unit_code'])
    R['geo_municipality_over_25k'] = R.geo_municipality.where(R.geo_municipality.isin(over))
    known = set(units.loc[units.level == 'ine_subcity_district', 'unit_code'])
    R['x_district_in_std_geo'] = np.where(isd, R.district.isin(known), np.nan)
    R['source'] = np.where(R.side == 'rent', 'ine69337_irpf', 'ine69337_notarial')
    R['concept'] = np.where(R.side == 'rent', 'contract_stock', 'transaction')
    R['concept_detail'] = np.where(R.side == 'rent', 'ine69337 IRPF-declared rents of leases in force linked to the Cadastre (per m2 published as annual; per dwelling monthly x 12)',
                                   'notarial (Consejo General del Notariado) mean transaction price, via INE 69337')
    R['period_kind'] = 'year'; R['n_kind'] = np.where(R.side == 'rent', 'leases_in_force', 'sales')
    R['quality_adjustment'] = np.where(R.unit_of_measure == 'per_m2', 'per_m2', 'none')
    R = R.drop(columns=['city', 'district'])
    SOURCES['ine69337'] = dict(file=str(INE), sha256=sha256(INE))
    log('INE 69337 rows', len(R))
    return R


# ------------------------------------------------------------------------------------------------ Barcelona barris
def num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else np.nan


def bcn():
    log('Barcelona')
    wb = openpyxl.load_workbook(BCN_R, read_only=True, data_only=True); rr = []
    for sn in wb.sheetnames:
        yr = int(sn); inb = False
        for r in wb[sn].iter_rows(values_only=True):
            if r[1] is not None and str(r[1]).strip().startswith('Barris'): inb = True; continue
            if inb and isinstance(r[0], (int, float)) and 1 <= r[0] <= 73:
                q = [num(x) for x in r[2:6]]; a4 = num(r[10])
                rr.append(dict(barri=int(r[0]), year=yr, q1=q[0], q2=q[1], q3=q[2], q4=q[3], full=a4))
    B = pd.DataFrame(rr)
    for c in ['q1', 'q2', 'q3', 'q4', 'full']:
        B[c] = B[c].where(B[c] > 0)   # suppressed cells are 'nd' or 0
    rows = []
    for i in range(1, 5):
        x = B[['barri', 'year', f'q{i}']].rename(columns={f'q{i}': 'm'}); x['period'] = x.year.astype(str) + f'Q{i}'; x['period_kind'] = 'quarter'
        rows.append(x)
    x = B[['barri', 'year', 'full', 'q1', 'q2', 'q3', 'q4']].rename(columns={'full': 'm'}); x['period'] = x.year.astype(str); x['period_kind'] = 'year'
    x['half_A'] = np.log(x[['q1', 'q2']]).mean(axis=1, skipna=False); x['half_B'] = np.log(x[['q3', 'q4']]).mean(axis=1, skipna=False)
    x['half_method'] = np.where(x.half_A.notna() & x.half_B.notna(), 'incasol_bcn: mean of ln Q1 and ln Q2 (A) vs ln Q3 and ln Q4 (B) rent per m2 of new leases; time halves, counts not published', None)
    x.loc[x.half_method.isna(), ['half_A', 'half_B']] = np.nan
    rows.append(x.drop(columns=['q1', 'q2', 'q3', 'q4']))
    R = pd.concat(rows, ignore_index=True)
    drop('incasol_bcn: suppressed barri cells (< 6 contracts, nd or 0)', int(R.m.isna().sum()))
    R = R[R.m > 0].copy()
    R['value_nominal'] = R.m * 12
    R['source'] = 'incasol_bcn'; R['side'] = 'rent'; R['concept'] = 'contract_new'
    R['concept_detail'] = 'incasol bond-deposit register, Barcelona barri file; mean monthly rent per m2 of new leases x 12'
    R['statistic'] = 'mean'; R['unit_of_measure'] = 'per_m2'; R['segment'] = 'all'; R['type'] = None; R['n_kind'] = 'new_leases'
    R['quality_adjustment'] = 'per_m2'
    # registered sales
    def read_sales(fn, sheet):
        wb = openpyxl.load_workbook(fn, read_only=True, data_only=True); out = []; inb = False
        for r in wb[sheet].iter_rows(values_only=True):
            if r[1] is not None and str(r[1]).strip().startswith('Barris'): inb = True; continue
            if inb and isinstance(r[0], (int, float)) and 1 <= r[0] <= 73:
                out.append(dict(barri=int(r[0]), n_new=num(r[2]), n_used=num(r[4]), n_tot=num(r[5]),
                                pm2_new=num(r[16]), pm2_used=num(r[17]), pm2_tot=num(r[18])))
        return pd.DataFrame(out)
    S = {k: read_sales(BCN_S25, k) for k in ['2025', '1t25', '2t25', '3t25', '4t25']}
    S['2t26acum'] = read_sales(BCN_S26, '2t26acum')
    sr = []
    for k, per, kind in [('2025', '2025', 'year'), ('1t25', '2025Q1', 'quarter'), ('2t25', '2025Q2', 'quarter'), ('3t25', '2025Q3', 'quarter'),
                         ('4t25', '2025Q4', 'quarter'), ('2t26acum', '2026Q2', 'ytd_to_quarter')]:
        for seg, v, n in [('all', 'pm2_tot', 'n_tot'), ('used', 'pm2_used', 'n_used'), ('new', 'pm2_new', 'n_new')]:
            z = S[k][['barri', v, n]].rename(columns={v: 'value_nominal', n: 'n_underlying'})
            z['period'] = per; z['period_kind'] = kind; z['segment'] = seg
            if k == '2025':
                def hv(a, b):
                    m = S[a][['barri', v, n]].merge(S[b][['barri', v, n]], on='barri', suffixes=('a', 'b'))
                    wa = m[n + 'a'].where(m[v + 'a'] > 0, 0).fillna(0); wb_ = m[n + 'b'].where(m[v + 'b'] > 0, 0).fillna(0)
                    val = (m[v + 'a'].where(m[v + 'a'] > 0, 0).fillna(0) * wa + m[v + 'b'].where(m[v + 'b'] > 0, 0).fillna(0) * wb_) / (wa + wb_)
                    return pd.DataFrame({'barri': m.barri, 'l': np.log(val.where(wa + wb_ > 0)), 'n': wa + wb_})
                A, B_ = hv('1t25', '2t25'), hv('3t25', '4t25')
                z = z.merge(A.rename(columns={'l': 'half_A', 'n': 'half_n_A'}), on='barri', how='left').merge(B_.rename(columns={'l': 'half_B', 'n': 'half_n_B'}), on='barri', how='left')
                z['half_method'] = np.where(z.half_A.notna() & z.half_B.notna(), 'registradors_bcn: ln count-weighted mean price per built m2 of Q1+Q2 (A) vs Q3+Q4 (B) sales; time halves (different sales)', None)
                z.loc[z.half_method.isna(), ['half_A', 'half_B']] = np.nan
            sr.append(z)
    Sx = pd.concat(sr, ignore_index=True)
    drop('registradors_bcn: empty or zero barri cells', int((~(Sx.value_nominal > 0)).sum()))
    Sx = Sx[Sx.value_nominal > 0].copy()
    Sx['source'] = 'registradors_bcn'; Sx['side'] = 'price'; Sx['concept'] = 'transaction'
    Sx['concept_detail'] = 'registered sales (Generalitat de Catalunya / Registradors), free-market; mean price per built m2; 2026Q2 = Jan-Jun 2026 cumulative'
    Sx['statistic'] = 'mean'; Sx['unit_of_measure'] = 'per_m2'; Sx['type'] = None; Sx['n_kind'] = 'sales'; Sx['quality_adjustment'] = 'per_m2'
    R = pd.concat([R, Sx], ignore_index=True)
    R['object_id'] = R.barri.astype(int).astype(str); R['geo_barcelona_barri'] = R.object_id
    R['geo_municipality'] = '08019'; R = geo_from_muni(R)
    R['geo_municipality_over_25k'] = '08019'; R['area_level'] = 'barcelona_barri'
    R['flag_rent_cap'] = np.where(R.side == 'rent', cap_flag(R.geo_province, R.period), False)
    R = R.drop(columns=['barri', 'year', 'm'], errors='ignore')
    for f in (BCN_R, BCN_S25, BCN_S26):
        SOURCES[f'bcn:{f.name}'] = dict(file=str(f), sha256=sha256(f))
    log('Barcelona rows', len(R))
    return R


# ------------------------------------------------------------------------------------------------ report pieces
def cells_by_level_source(df):
    rows = []
    for (lvl, src), g in df.groupby(['area_level', 'source']):
        rows.append(dict(level=lvl, source=src, side=g.side.iloc[0], concept=g.concept.iloc[0], rows=len(g),
                         areas=g.object_id.nunique(), area_periods=len(g[['object_id', 'period']].drop_duplicates()),
                         periods=f'{g.period.min()}-{g.period.max()}', n_periods=g.period.nunique(),
                         rows_with_halves=int(g.half_A.notna().sum())))
    return pd.DataFrame(rows)


def slope(R, P, keys, fe_par, label):
    """Descriptive OLS across areas: ln rent on ln price within parent x period (fe_par) and with period effects only."""
    M = R.merge(P, on=keys)
    out = []
    for lab, fe in [(f'within {fe_par} x period', [fe_par, 'period']), ('period effects only', ['period'])]:
        m = M.dropna(subset=['lr', 'lp']).copy()
        m = m[m.groupby(fe).lr.transform('size') > 1]
        if len(m) < 5:
            out.append(dict(pair=label, comparison=lab, N=len(m))); continue
        y = m.lr - m.groupby(fe).lr.transform('mean'); x = m.lp - m.groupby(fe).lp.transform('mean')
        bf = float((x * y).sum() / (x * x).sum()); br = float((x * y).sum() / (y * y).sum())
        out.append(dict(pair=label, comparison=lab, beta_f_ols=round(bf, 3), beta_r_ols=round(br, 3), product=round(bf * br, 3),
                        N=len(m), n_areas=m.object_id.nunique(), n_cells=m.groupby(fe).ngroups, periods=f'{m.period.min()}-{m.period.max()}'))
    return out


def sanity(df):
    yr = df.period.str.len() == 4
    def pick(src, side, seg, unit, stat, lvl, extra=None):
        m = (df.source == src) & (df.side == side) & (df.segment == seg) & (df.unit_of_measure == unit) & (df.statistic == stat) & (df.area_level == lvl) & yr
        if extra is not None: m &= extra
        x = df[m][['object_id', 'period', 'value_log', 'geo_province', 'geo_municipality']]
        return x
    out = []
    mv = pick('mivau', 'price', 'all', 'per_m2', 'mean', 'municipality').rename(columns={'value_log': 'lp'})[['object_id', 'period', 'lp']]
    for seg in ['flat', 'house']:
        r = pick('serpavi', 'rent', seg, 'per_m2', 'median', 'municipality').rename(columns={'value_log': 'lr'})
        out += slope(r, mv, ['object_id', 'period'], 'geo_province', f'serpavi {seg} rent per m2 x mivau appraisal per m2, municipalities > 25k')
    r = pick('incasol', 'rent', 'all', 'per_dwelling', 'mean', 'municipality').rename(columns={'value_log': 'lr'})
    out += slope(r, mv, ['object_id', 'period'], 'geo_province', 'incasol new-lease rent per contract x mivau appraisal per m2 (C0/C1 mismatch), Catalan municipalities > 25k')
    d = df.area_level == 'ine_subcity_district'
    r = pick('ine69337_irpf', 'rent', 'all', 'per_m2', 'mean', 'ine_subcity_district').rename(columns={'value_log': 'lr'})
    p = pick('ine69337_notarial', 'price', 'all', 'per_m2', 'mean', 'ine_subcity_district').rename(columns={'value_log': 'lp'})[['object_id', 'period', 'lp']]
    out += slope(r, p, ['object_id', 'period'], 'geo_municipality', 'ine69337 IRPF rent per m2 x notarial price per m2, sub-city districts')
    r = pick('ine69337_irpf', 'rent', 'all', 'per_dwelling', 'mean', 'ine_subcity_district').rename(columns={'value_log': 'lr'})
    p = pick('ine69337_notarial', 'price', 'all', 'per_dwelling', 'mean', 'ine_subcity_district').rename(columns={'value_log': 'lp'})[['object_id', 'period', 'lp']]
    out += slope(r, p, ['object_id', 'period'], 'geo_municipality', 'ine69337 IRPF rent per dwelling x notarial price per dwelling (C0), sub-city districts')
    # Barcelona: incasol_bcn x registradors 2025 (barri), and incasol_bcn x INE notarial via barri names is not built here
    r = pick('incasol_bcn', 'rent', 'all', 'per_m2', 'mean', 'barcelona_barri').rename(columns={'value_log': 'lr'})
    p = pick('registradors_bcn', 'price', 'used', 'per_m2', 'mean', 'barcelona_barri').rename(columns={'value_log': 'lp'})[['object_id', 'period', 'lp']]
    r = r.assign(geo_bcn='08019')
    out += slope(r, p, ['object_id', 'period'], 'geo_bcn', 'incasol_bcn new-lease rent per m2 x registered used-sale price per m2, Barcelona barris (2025 only)')
    return pd.DataFrame(out)


def ledger_top():
    f = ROOT / 'results' / 'ledger' / f'{SLUG}.csv'
    d = pd.read_csv(f)
    d = d[pd.to_numeric(d.beta_f, errors='coerce').notna()].copy()
    d['dataset'] = d.dataset.str.slice(0, 60)
    cols = ['dataset', 'level', 'comparison', 'controls', 'noise_correction', 'period', 'beta_f', 'beta_r', 'product', 'N', 'reliability']
    for c in ['beta_f', 'beta_r', 'product']:
        d[c] = pd.to_numeric(d[c], errors='coerce').round(3)
    return d.sort_values('reliability', ascending=False)[cols].head(16)



# ------------------------------------------------------------------------------------------------ SPEC 11 conformance
def spec11(df: pd.DataFrame) -> pd.DataFrame:
    """SPEC section 11 fields (coordinator field list of 2026-11-14). Rules for x_main / x_row_role:
    11.2 time halves (every source except serpavi) move from half_* to tlag_*; half_* keep only the SERPAVI section halves.
    11.3 mivau appraisals -> 'valuation', never main. Main price = transactions (ine69337_notarial, registradors_bcn).
    11.7 per m2 on both sides where both exist: serpavi and ine69337 per-dwelling twins -> 'per_dwelling_alt'. incasol
         municipal rents exist per contract only and those municipalities have no per-dwelling transaction price (only
         per-m2 appraisals) -> 'other', not main.
    11.4 same-segment pairs only: serpavi house rents are main only where a same-area, same-year house transaction price
         per m2 exists (INE 69337 city rows); elsewhere 'mixed_segment' (pair segment 'all'). ine69337_notarial flat and
         house prices at district level (IRPF district rents are all-dwelling) and registradors_bcn used/new prices
         (barri rents are all-dwelling) -> 'mixed_segment' (pair 'all').
    Statistic twins: ine69337_irpf medians -> 'other' (the notarial price is a mean; the mean rent is the main twin).
    Periods: annual rows main; quarterly rows 'quarterly_alt'; registradors Jan-Jun 2026 cumulative 'incomplete_period'.
    11.9: current boundaries (census sections Censo 2021, current municipal codes). 11.10: no break -> period_block 'all'."""
    df = df.copy()
    for c in ['half_A', 'half_B', 'half_method', 'half_n_A', 'half_n_B']:
        if c not in df.columns: df[c] = np.nan
    t = df.source != 'serpavi'
    df['tlag_A'] = df.half_A.where(t); df['tlag_B'] = df.half_B.where(t); df['tlag_method'] = df.half_method.where(t)
    df['tlag_n_A'] = df.half_n_A.where(t); df['tlag_n_B'] = df.half_n_B.where(t)
    for c in ['half_A', 'half_B', 'half_method', 'half_n_A', 'half_n_B']:
        df[c] = df[c].where(~t)
    df['x_lag_quarters'] = np.nan
    df['period_block'] = 'all'; df['flag_exclude_summary'] = False
    df['flag_mixed_segment'] = False; df['x_pair_segment'] = df.segment
    role = pd.Series('main', index=df.index, dtype=object)
    ann = df.period.astype(str).str.len() == 4
    role[~ann] = 'quarterly_alt'
    role[(df.source == 'registradors_bcn') & (df.period_kind == 'ytd_to_quarter')] = 'incomplete_period'
    role[ann & df.source.isin(['serpavi', 'ine69337_irpf', 'ine69337_notarial']) & (df.unit_of_measure == 'per_dwelling')] = 'per_dwelling_alt'
    role[ann & (df.source == 'ine69337_irpf') & (df.statistic == 'median') & (df.unit_of_measure == 'per_m2')] = 'other'
    inc = ann & (df.source == 'incasol')
    role[inc] = 'other'
    df.loc[inc, 'concept_detail'] = df.loc[inc, 'concept_detail'] + '; SPEC 11.7: per-contract rents, and these municipalities have no per-dwelling transaction price (only per-m2 appraisals), so any pairing would mix units; not main'
    role[df.source == 'mivau'] = 'valuation'
    hp = df[(df.source == 'ine69337_notarial') & (df.segment == 'house') & (df.unit_of_measure == 'per_m2') & (df.area_level == 'municipality') & ann]
    hkeys = set(zip(hp.object_id, hp.period))
    has = pd.Series([(o, p) in hkeys for o, p in zip(df.object_id, df.period)], index=df.index)
    sh = ann & (df.source == 'serpavi') & (df.segment == 'house') & (role == 'main') & (df.area_level == 'municipality') & has
    mix = (ann & (df.source == 'serpavi') & (df.segment == 'house') & (role == 'main') & ~sh) \
        | (ann & (df.source == 'ine69337_notarial') & df.segment.isin(['flat', 'house']) & (df.area_level == 'ine_subcity_district') & (role == 'main')) \
        | (ann & (df.source == 'registradors_bcn') & df.segment.isin(['used', 'new']) & (role == 'main'))
    role[mix] = 'mixed_segment'
    df.loc[mix, 'flag_mixed_segment'] = True; df.loc[mix, 'x_pair_segment'] = 'all'
    df['x_row_role'] = role
    df['x_main'] = role.eq('main')
    return df


def _ols(g, fe, label, lab):
    z = g[g.groupby(fe).lr.transform('size') > 1]
    if len(z) < 5: return dict(pair=label, comparison=lab, N=len(z))
    y = z.lr - z.groupby(fe).lr.transform('mean'); x = z.lp - z.groupby(fe).lp.transform('mean')
    bf = float((x * y).sum() / (x * x).sum()); br = float((x * y).sum() / (y * y).sum())
    return dict(pair=label, comparison=lab, beta_f_ols=round(bf, 3), beta_r_ols=round(br, 3), product=round(bf * br, 3), N=len(z),
                n_areas=z.object_id.nunique(), n_cells=z.groupby(fe).ngroups, periods=f'{z.period.min()}-{z.period.max()}')


def append_spec11_report(df):
    roles = df.groupby(['x_row_role', 'side', 'source']).size().reset_index(name='rows')
    m = df[df.x_main]
    cells = []
    for (lvl, src), g in m.groupby(['area_level', 'source']):
        cells.append(dict(level=lvl, source=src, side=g.side.iloc[0], concept=g.concept.iloc[0], rows=len(g),
                          area_periods=len(g[['object_id', 'period']].drop_duplicates()), areas=g.object_id.nunique(),
                          periods=f'{g.period.min()}-{g.period.max()}'))
    cells = pd.DataFrame(cells)
    k = ['area_level', 'object_id', 'period', 'segment', 'unit_of_measure']
    R = m[m.side == 'rent'][k + ['source', 'value_log', 'geo_municipality']].rename(columns={'value_log': 'lr', 'source': 'source_r'})
    P = m[m.side == 'price'][k + ['source', 'value_log']].rename(columns={'value_log': 'lp', 'source': 'source_p'})
    B = R.merge(P, on=k)
    both = B.groupby(['area_level', 'source_r', 'source_p', 'segment']).agg(cells=('object_id', 'size'), areas=('object_id', 'nunique'),
                                                                        periods=('period', lambda s: f'{s.min()}-{s.max()}')).reset_index()
    out = []
    for (lvl, sr, sp), g in B.groupby(['area_level', 'source_r', 'source_p']):
        g = g.copy()
        g['par'] = g.geo_municipality if lvl in ('ine_subcity_district', 'barcelona_barri') else 'ES'
        label = f'{sr} x {sp}, {lvl}, segments {"/".join(sorted(g.segment.unique()))}'
        out.append(_ols(g, ['par', 'segment', 'period'], label, 'within city x segment x period' if lvl != 'municipality' else 'segment x period effects (17 cities)'))
        if lvl != 'municipality': out.append(_ols(g, ['segment', 'period'], label, 'segment x period effects only'))
    san = pd.DataFrame(out)
    txt = f"""
## SPEC 11 conformance (rebuild 2026-11-14)
What changed (adapter 1.1):
- New fields on every row: x_main, x_row_role, period_block ('all': no publisher break), flag_mixed_segment, x_pair_segment, flag_exclude_summary (False), tlag_A/tlag_B/tlag_method/tlag_n_A/tlag_n_B, x_lag_quarters (null: annual and quarterly windows do not overlap).
- 11.2: time halves (MIVAU quarters 1+3 vs 2+4; INCASOL and Barcelona half-years; registradors 2025 half-years) moved from half_* to tlag_*. half_A/half_B now hold only the SERPAVI random census-section halves ({int(df.half_A.notna().sum()):,} rows); tlag rows {int(df.tlag_A.notna().sum()):,}.
- 11.3: MIVAU appraisal rows are x_row_role 'valuation', x_main False. Main price = transactions (ine69337_notarial, registradors_bcn); price_concepts_main = ['transaction'].
- 11.4: SERPAVI single-family (house) rents are main only where a house transaction price per m2 of the same city and year exists (INE 69337 city rows); elsewhere 'mixed_segment' with x_pair_segment 'all'. INE 69337 notarial flat and house prices at district level and registradors used/new prices are 'mixed_segment' (the rents there are all-dwelling). SERPAVI flat rents stay main; their appraisal pairing (MIVAU 'all') is also cross-type, but appraisal rows are never main.
- 11.7: per-dwelling twins of SERPAVI and INE 69337 are 'per_dwelling_alt'. INCASOL municipal rents (per contract only; their only price partner is per-m2 appraisals) are 'other', x_main False. INE 69337 IRPF median rents are 'other' (statistic twin; the notarial price is a mean).
- Quarterly rows are 'quarterly_alt'; registradors Jan-Jun 2026 is 'incomplete_period'. Annual rows are main. Catalan rows keep flag_rent_cap.

### Rows by x_row_role x side x source
{md_table(roles)}
### x_main rows by level and source
{md_table(cells)}
### x_main cells with both sides (same area, period, segment, unit)
{md_table(both)}
SERPAVI main rows at census sections, non-city municipalities, provinces and CCAA have no main price partner (no transaction prices there); they remain eligible rent rows.

### Sanity slopes on x_main rows only (descriptive OLS, weights 1; not results)
{md_table(san)}
Compare: ledger INE districts within city x year, IV other wave 0.425 / 1.805 / 0.767 (N 2,890); Barcelona barris split-half 2025 0.414 / 1.524 / 0.63 (N 64). The ledger's SERPAVI x MIVAU rows (0.70 / 1.15 / 0.81) are valuation rows under SPEC 11.3.
"""
    f = ROOT / 'std' / 'adapters' / f'{SLUG}_REPORT.md'
    f.write_text(f.read_text(encoding='ascii') + txt.encode('ascii', 'replace').decode('ascii'), encoding='ascii')

# ------------------------------------------------------------------------------------------------ build
def build():
    cfg = common.load_config(SLUG)
    units = pd.read_parquet(ROOT / 'std' / 'geo' / f'{SLUG}_units.parquet')
    S, mun = serpavi(units)
    parts = [S, mivau(mun), incasol(), ine69337(units), bcn()]
    df = pd.concat(parts, ignore_index=True)
    df = spec11(df)
    df, info = finalize(df, cfg)
    log('rows', len(df))
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f'{SLUG}.parquet'
    df.to_parquet(path, index=False)
    cbl = cells_by_level_source(df)
    san = sanity(df)
    meta = dict(slug=SLUG, adapter_version=ADAPTER_VERSION, record_type='area', written=datetime.datetime.now().isoformat(timespec='seconds'),
                rows=len(df), sources=SOURCES, dropped_rows=DROPPED,
                rows_by=df.groupby(['side', 'source', 'concept', 'segment', 'area_level', 'unit_of_measure', 'statistic']).size().reset_index(name='n').to_dict('records'),
                periods={f'{s}|{src}': [str(g.period.min()), str(g.period.max()), int(g.period.nunique())] for (s, src), g in df.groupby(['side', 'source'])},
                info={k: v for k, v in info.items() if k != 'validation'}, validation_warnings=info['validation']['warnings'],
                records_sha256=sha256(path))
    (OUT / f'{SLUG}_meta.json').write_text(json.dumps(meta, indent=1, default=str), encoding='utf-8')
    write_report(df, info, cbl, san, meta)
    append_spec11_report(df)
    log('done', path)
    return path


def write_report(df, info, cbl, san, meta):
    rb = df.groupby(['side', 'source', 'concept', 'area_level', 'segment', 'unit_of_measure', 'statistic']).agg(
        rows=('obs_id', 'size'), periods=('period', lambda s: f'{s.min()}-{s.max()}')).reset_index()
    src = pd.DataFrame([dict(source=k, file=v.get('file', ''), sha256=v.get('sha256', v.get('sha256_xlsx', ''))) for k, v in SOURCES.items()])
    drp = pd.DataFrame(list(DROPPED.items()), columns=['reason', 'rows'])
    led = ledger_top()
    bands = info.get('bands', {})
    unm = SOURCES['mivau']['unmatched_names']
    txt = f"""# spain_area adapter report (Tier 3 area records)

Adapter `std/adapters/spain_area.py` version {ADAPTER_VERSION}; records `D:/Housing Analysis/STD_20261114/records/spain_area.parquet` ({meta['rows']:,} rows, sha256 {meta['records_sha256'][:16]}...); config `std/configs/spain_area.json`. Record format: SPEC section 2 area record as extended by the coordinator's area format of 14 November 2026 (one row per area x period x side x source x segment x statistic x unit). validate_records passed (area mode).

## Sources (read only) and hashes
{md_table(src)}
SERPAVI census sections and municipalities are read from the parquet copies of the workbook sheets in `D:/Housing Data/es_serpavi/derived/` (written by `intl/spain_area/es_muni_v2.py`); their hashes are in the meta file. Province and CCAA sheets are read from the workbook. Excluded: RP304 listings (thin-scrape exclusion), INCASOL supramunicipal file hepw-33ik (comarques, no std/geo level), SERPAVI 'Distritos' sheet (census districts, no std/geo level).

## Concepts kept apart (never pooled)
- `serpavi` rent `contract_stock`: IRPF leases in force (individual landlords; social and rent-controlled housing excluded per SERPAVI methodology); medians, flats (collective) and houses (single-family) separately; Basque Country and Navarre absent.
- `incasol` rent `contract_new`: Catalan bond-deposit register, mean rent per contract (no floor area), municipalities, quarterly 2019Q1-2026Q2 and annual 2007-2025 from the publisher's full-year line.
- `incasol_bcn` rent `contract_new`: same register, Barcelona barris, mean rent per m2.
- `mivau` price `appraisal`: bank appraisals, municipalities over 25,000, mean per m2.
- `ine69337_irpf` rent `contract_stock` and `ine69337_notarial` price `transaction` (notarial): sub-city districts of 17 cities (rents for 15; Bilbao and Vitoria-Gasteiz have no IRPF rents) and the cities themselves.
- `registradors_bcn` price `transaction` (registered sales): Barcelona barris, 2025 and Jan-Jun 2026 only.

## Rows by side, source, concept, level, segment
{md_table(rb)}
## Cells (area x period) by level and source
{md_table(cbl)}
Same-object pairs: none (area aggregates). Rows at several levels coexist (section, municipality, province, CCAA for SERPAVI; district and city for INE 69337); the engine must select one level per comparison.

## Dropped rows by reason
{md_table(drp)}
MIVAU municipality names not matched to an INE code ({len(unm)}): {', '.join(unm[:40])}{' ...' if len(unm) > 40 else ''}

## Instruments available
- Split halves (half_A / half_B, ln values; half_method states the construction):
  - serpavi municipality rows: random halves of census sections (crc32(CUSEC) % 2), count-weighted mean of ln section medians. A split by sub-area, not by lease; the full-sample analogue is `x_section_logmean` (the published municipal median is `value_nominal`). Rows with halves: {int(((df.source == 'serpavi') & df.half_A.notna()).sum()):,}.
  - No other source has random halves; INE 69337 publishes district aggregates only.
- Time halves (SPEC 11.2: not split halves; stored in tlag_A / tlag_B / tlag_method / tlag_n_A / tlag_n_B, for a separately labelled lag-instrument row):
  - mivau annual rows: quarters 1+3 vs 2+4 (different appraisals). Rows: {int(((df.source == 'mivau') & df.tlag_A.notna()).sum()):,}.
  - incasol annual rows 2019-2025 and incasol_bcn annual rows: Q1+Q2 vs Q3+Q4 (different contracts). Rows: {int(((df.source == 'incasol') & df.tlag_A.notna()).sum()):,} and {int(((df.source == 'incasol_bcn') & df.tlag_A.notna()).sum()):,}.
  - registradors_bcn 2025: Q1+Q2 vs Q3+Q4. Rows: {int(((df.source == 'registradors_bcn') & df.tlag_A.notna()).sum()):,}.
- Other-period lags of the same area (config other_wave true): every annual panel. SERPAVI and INE 69337 IRPF rents are stocks of leases in force, so lagged rents share continuing leases (reverse IV biased toward OLS).
- Only the SERPAVI section split is a split of different dwellings at the same date; the time halves assume within-year noise is independent across half-years and that within-year trends are common across areas.

## Bands
{md_table(pd.DataFrame([dict(band=k, info=str(v)) for k, v in bands.items()]))}
## Sanity slopes, all annual rows incl. valuation and mixed-segment pairs (descriptive OLS across areas, weights 1; not results; see the SPEC 11 section below for main rows)
{md_table(san)}
## Comparison with results/ledger/spain_area.csv (top rows by reliability)
{md_table(led)}
Reading: the sanity rows are OLS on raw published levels without trims or instruments; the ledger rows use percentile trims, other-wave or split-half IV and Bayesian bootstrap, so only orders of magnitude are comparable. See the agent's summary for the side-by-side reading.

## Problems
- No transaction prices at fine geography outside the 17 INE cities and Barcelona: the municipality ladder pairs IRPF stock rents with bank appraisals (concepts differ on both sides).
- MIVAU names are matched to INE codes by normalised name within province (re-implementation of es_muni_v2.py); unmatched names listed above are dropped.
- SERPAVI section halves at municipality level use the mean of ln section medians, a different statistic from the published municipal median in value_nominal.
- INCASOL municipal rents are per contract (no floor area), so pairing with per-m2 appraisals mixes C0 and C1.
- INE 69337 district labels: Vitoria-Gasteiz districts (13 labels) and a few others are not in std/geo (no 2011 household population there); rows kept, band codes null (`x_district_in_std_geo`). Barcelona INE districts are barri units (some combine barris); no barri code is attached to them.
- flag_rent_cap is a Catalonia-wide period flag; the municipality lists of the Llei 11/2020 and Ley 12/2023 areas are not on disk.
- Registered Barcelona sales exist only for 2025 and Jan-Jun 2026 (2026Q2 row is cumulative Jan-Jun, period_kind ytd_to_quarter).
- value_real is null: no std/cpi/ESP.csv.

## Open decisions
- Which price concept anchors the Spanish municipality ladder (appraisals only exist there); whether appraisal rows enter main summary rows or a separate valuation-price row.
- Whether time halves (MIVAU quarters, INCASOL half-years) count as split-half instruments under SPEC 3.4 ('random split halves of the underlying records, by object'); they are not random object halves.
- Whether SERPAVI single-family rents (house segment) pair with all-dwelling appraisals or are kept out of main rows.
"""
    (ROOT / 'std' / 'adapters' / f'{SLUG}_REPORT.md').write_text(txt.encode('ascii', 'replace').decode('ascii'), encoding='ascii')


if __name__ == '__main__':
    build()
