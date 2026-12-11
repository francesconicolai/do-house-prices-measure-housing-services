"""Adapter: Zillow ZORI and ZHVI (ZIP, county, metro), HUD Fair Market Rents and FHFA UAD metro appraisals ->
common area records (std/SPEC.md s.2 area record, s.9; area-record convention of the 14 November Tier-3 batch).

Sources (read with pandas only; never executed):
  D:/Housing Data/worldwide_rent_price_20261113/raw/RP114/Metro_zori_uc_sfrcondomfr_sm_month.csv     metro ZORI (smoothed, NOT seasonally adjusted)
  D:/Housing Data/worldwide_rent_price_20261113/raw/RP114/Metro_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv
  D:/Housing Data/us_zillow_20261114/raw/{Zip,County}_zori_uc_sfrcondomfr_sm_sa_month.csv            ZIP/county ZORI (smoothed, seasonally adjusted)
  D:/Housing Data/us_zillow_20261114/raw/{Zip,County}_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv
  D:/Housing Data/us_hud_fmr_history_20261114/raw/FMR_All_1983_2027.csv                                HUD FMR by county (town in New England), FY1983-FY2027
  D:/Housing Analysis/HOUSING_YIELDS_20261104/data/na_area/uad_cbsa_median_value.csv                   FHFA UAD median purchase appraisal by metro (extract)

Records: one row per area x period x side x concept x segment.
  rent  asking            ZORI (repeat-listing asking-rent index in dollars; quality_adjustment 'mix'), monthly -> quarterly mean, x 12
  rent  tenant_reported   HUD FMR, segment fmr_<n>br (40th/45th/50th percentile gross rent of recent movers, ACS-based,
                          modelled; fiscal year as period 'YYYY'); NOT a main rent concept
  price appraisal         ZHVI middle tier (automated valuation model; quality_adjustment 'hedonic'), monthly -> quarterly mean
  price appraisal         UAD median purchase appraisal, segment uad_median (enterprise single-family; quarterly)
Geography: geo_zip, geo_county (5-digit FIPS), geo_metro (Zillow metro RegionID, the std/geo unit code), geo_state (FIPS),
geo_national. ZIP and county are not levels in std/geo/us_zillow_metro_units.parquet; bands come from metro (B2) and
state (B4) and national (B5).

Run from the project root:  py std/adapters/us_zillow_metro.py
"""
from __future__ import annotations
import json, re, sys
from datetime import datetime
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'std'))
from common import validate_records, load_config, attach_bands, cpi_deflate, file_sha256  # noqa: E402

SLUG = 'us_zillow_metro'
ADAPTER_VERSION = '1.2 (2026-11-14, AREA_FORMAT incl. SPEC 11 fields)'
RP = Path('D:/Housing Data/worldwide_rent_price_20261113/raw/RP114')
ZN = Path('D:/Housing Data/us_zillow_20261114/raw')
FMR = Path('D:/Housing Data/us_hud_fmr_history_20261114/raw/FMR_All_1983_2027.csv')
UAD = Path('D:/Housing Analysis/HOUSING_YIELDS_20261104/data/na_area/uad_cbsa_median_value.csv')
OUT_DIR = Path('D:/Housing Analysis/STD_20261114/records')
OUT, META = OUT_DIR / f'{SLUG}.parquet', OUT_DIR / f'{SLUG}_meta.json'
FILES = {
    'metro_zori': RP / 'Metro_zori_uc_sfrcondomfr_sm_month.csv',
    'metro_zhvi': RP / 'Metro_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv',
    'county_zori': ZN / 'County_zori_uc_sfrcondomfr_sm_sa_month.csv',
    'county_zhvi': ZN / 'County_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv',
    'zip_zori': ZN / 'Zip_zori_uc_sfrcondomfr_sm_sa_month.csv',
    'zip_zhvi': ZN / 'Zip_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv',
    'hud_fmr': FMR, 'uad_metro': UAD}
GEO = ['geo_zip', 'geo_county', 'geo_metro', 'geo_state', 'geo_national']
BANDS = ['band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5']
STD_FIELDS = (['dataset', 'obs_id', 'object_id', 'object_level', 'area_level', 'side', 'concept', 'concept_detail', 'source',
               'segment', 'type', 'period', 'period_kind', 'date', 'statistic', 'unit_of_measure', 'value_nominal', 'value_log',
               'value_log_mean', 'value_log_median', 'value_real', 'currency', 'n_underlying', 'n_kind', 'quality_adjustment',
               'half_A', 'half_B', 'half_method', 'half_n_A', 'half_n_B', 'se_log'] + GEO + BANDS +
              ['cluster', 'weight', 'flag_regulated', 'flag_social', 'flag_benefit_selected', 'flag_rent_cap', 'wave'])
# extras after the standard columns (AREA_FORMAT lists no x_ fields; appended, documented in the REPORT)
# SPEC 11 fields (std/AREA_FORMAT.md section 'SPEC 11 fields'), appended after the tail columns
SPEC11_FIELDS = ['x_main', 'x_row_role', 'period_block', 'flag_mixed_segment', 'x_pair_segment', 'flag_exclude_summary',
                 'tlag_A', 'tlag_B', 'tlag_method', 'tlag_n_A', 'tlag_n_B', 'x_lag_quarters']
# dataset-specific extras after those
X_FIELDS = SPEC11_FIELDS + ['x_seasonal_adjustment', 'x_n_months', 'x_bedrooms', 'x_fmr_area', 'x_fmr_percentile', 'x_source_file']
DROPS: dict = {}


def drop(reason, n):
    if n: DROPS[reason] = DROPS.get(reason, 0) + int(n)


def key(n):  # same name key as intl/na_area/zillow_metro_v2.py and std/geo/_scripts/geo_us_zillow_metro.py
    n = re.sub(r'\s+(MSA|HUD Metro FMR Area|Metro Area|Micro Area|MetroDiv|Metropolitan Division).*$', '', str(n))
    if ',' not in n: return None
    city, st = n.rsplit(',', 1)
    return city.split('-')[0].split('/')[0].strip().lower() + '|' + st.strip().split('-')[0][:2].upper()


def geo_tables():
    U = pd.read_parquet(ROOT / 'std/geo' / f'{SLUG}_units.parquet')
    M = U[U.level == 'metro'].copy()
    M['name'] = M.unit_name.str.split(' | CBSA', regex=False).str[0]
    M['cbsa'] = M.unit_name.str.extract(r'CBSA (\d{5})')[0]
    M['key'] = M.name.map(key)
    return M


def quarterly(path, idcols):
    d = pd.read_csv(path, dtype={c: str for c in idcols})
    n0 = len(d)
    d = d.drop_duplicates()
    drop(f'{path.name}: exact duplicate rows', n0 - len(d))
    dc = [c for c in d.columns if re.match(r'^\d{4}-\d{2}-\d{2}$', c)]
    m = d.melt(id_vars=idcols, value_vars=dc, var_name='d', value_name='v').dropna(subset=['v'])
    m = m[m.v > 0]
    dt = pd.to_datetime(m.d)
    m['period'] = dt.dt.year.astype(str) + 'Q' + dt.dt.quarter.astype(str)
    q = m.groupby(idcols + ['period'], dropna=False).v.agg(['mean', 'size']).reset_index()
    return q.rename(columns={'mean': 'level', 'size': 'n_months'})


def frame(q, side, concept, segment, level_name, src, seasonal, note, qa, annualise):
    lv = q.level * (12 if annualise else 1)
    f = pd.DataFrame({'side': side, 'concept': concept, 'segment': segment, 'period': q.period.values,
                      'value_level_nominal': lv.values, 'x_n_months': q.n_months.values, 'x_level': level_name,
                      'x_source_file': src, 'x_seasonal_adjustment': seasonal, 'x_source_note': note,
                      'quality_adjustment': qa, 'statistic': 'log_of_published_level'})
    return f


def zillow(M, postal):
    out = []
    key2rid = M.dropna(subset=['key']).drop_duplicates('key').set_index('key').unit_code
    rid2state = M.set_index('unit_code').parent_state
    specs = [('zori', 'rent', 'asking', 'zori_sfrcondomfr', 'mix', True,
              'ZORI: repeat-listing asking-rent index in dollars (single-family, condo and multifamily), smoothed'),
             ('zhvi', 'price', 'appraisal', 'zhvi_sfrcondo_mid', 'hedonic', False,
              'ZHVI: automated valuation model (Zestimate-based) typical value, middle tier 35th-65th pct, single-family and condo')]
    # county
    for nm, side, concept, seg, qa, ann, note in specs:
        f = FILES[f'county_{nm}']
        q = quarterly(f, ['RegionID', 'RegionName', 'State', 'Metro', 'StateCodeFIPS', 'MunicipalCodeFIPS'])
        r = frame(q, side, concept, seg, 'county', f.name, 'sm_sa', note, qa, ann)
        r['geo_county'] = (q.StateCodeFIPS.str.zfill(2) + q.MunicipalCodeFIPS.str.zfill(3)).values
        r['geo_metro'] = q.Metro.map(key).map(key2rid).values
        r['geo_state'] = q.StateCodeFIPS.str.zfill(2).values
        r['area'] = r.geo_county
        out.append(r)
    cty = pd.read_csv(FILES['county_zhvi'], usecols=['RegionName', 'State', 'StateCodeFIPS', 'MunicipalCodeFIPS', 'Metro'], dtype=str)
    cty['fips'] = cty.StateCodeFIPS.str.zfill(2) + cty.MunicipalCodeFIPS.str.zfill(3)
    cname = cty.drop_duplicates(['RegionName', 'State']).set_index(['RegionName', 'State']).fips
    # zip
    for nm, side, concept, seg, qa, ann, note in specs:
        f = FILES[f'zip_{nm}']
        q = quarterly(f, ['RegionID', 'RegionName', 'State', 'Metro', 'CountyName'])
        r = frame(q, side, concept, seg, 'zip', f.name, 'sm_sa', note, qa, ann)
        r['geo_zip'] = q.RegionName.str.zfill(5).values
        r['geo_county'] = pd.Series(list(zip(q.CountyName, q.State))).map(cname).values
        r['geo_metro'] = q.Metro.map(key).map(key2rid).values
        r['geo_state'] = q.State.map(postal).values
        r['area'] = r.geo_zip
        out.append(r)
    # metro
    for nm, side, concept, seg, qa, ann, note in specs:
        f = FILES[f'metro_{nm}']
        d = pd.read_csv(f, dtype={'RegionID': str})
        n0 = len(d); d = d[d.RegionType == 'msa']; drop(f'{f.name}: non-msa rows (country)', n0 - len(d))
        q = quarterly_df(d, ['RegionID', 'RegionName', 'StateName'], f.name)
        seas = 'sm' if nm == 'zori' else 'sm_sa'
        r = frame(q, side, concept, seg, 'metro', f.name, seas, note, qa, ann)
        r['geo_metro'] = q.RegionID.values
        r['geo_state'] = q.RegionID.map(rid2state).fillna(q.StateName.map(postal)).values
        r['area'] = r.geo_metro
        out.append(r)
    return pd.concat(out, ignore_index=True), cty


def quarterly_df(d, idcols, name):
    n0 = len(d); d = d.drop_duplicates(); drop(f'{name}: exact duplicate rows', n0 - len(d))
    dc = [c for c in d.columns if re.match(r'^\d{4}-\d{2}-\d{2}$', c)]
    m = d.melt(id_vars=idcols, value_vars=dc, var_name='d', value_name='v').dropna(subset=['v'])
    m = m[m.v > 0]
    dt = pd.to_datetime(m.d)
    m['period'] = dt.dt.year.astype(str) + 'Q' + dt.dt.quarter.astype(str)
    q = m.groupby(idcols + ['period'], dropna=False).v.agg(['mean', 'size']).reset_index()
    return q.rename(columns={'mean': 'level', 'size': 'n_months'})


def fmr_rows(cty, M):
    f = pd.read_csv(FMR, dtype=str, encoding='latin1')
    n0 = len(f); f = f.drop_duplicates(); drop('FMR_All: exact duplicate rows', n0 - len(f))
    f['fips'] = f.state.str.zfill(2) + f.county.str.zfill(3)
    key2rid = M.dropna(subset=['key']).drop_duplicates('key').set_index('key').unit_code
    fips2metro = cty.drop_duplicates('fips').set_index('fips').Metro.map(key).map(key2rid)
    yy = sorted({int(c[3:5]) for c in f.columns if re.match(r'^fmr\d{2}_\d$', c)})
    rows = []
    for y in yy:
        fy = 1900 + y if y >= 83 else 2000 + y
        msa = f[f'msa{y:02d}'] if f'msa{y:02d}' in f else pd.Series(np.nan, index=f.index)
        pct = f[f'fmr{y:02d}'] if f'fmr{y:02d}' in f else pd.Series(np.nan, index=f.index)
        for b in range(5):
            v = pd.to_numeric(f[f'fmr{y:02d}_{b}'], errors='coerce')
            d = pd.DataFrame({'fips': f.fips, 'v': v, 'msa': msa, 'pct': pct, 'town': f.cousub != '99999'})
            bad = ~(d.v > 0); drop('FMR: county-row x FY x bedrooms missing or non-positive (county not yet or no longer in the file)', bad.sum()); d = d[~bad]
            d['lv'] = np.log(d.v * 12)
            g = d.groupby('fips').agg(lv=('lv', 'mean'), n=('lv', 'size'), msa=('msa', 'first'), pct=('pct', 'first'))
            g['fy'] = fy; g['b'] = b
            rows.append(g.reset_index())
    C = pd.concat(rows, ignore_index=True)
    C['geo_metro'] = C.fips.map(fips2metro)
    r = pd.DataFrame({'side': 'rent', 'concept': 'tenant_reported', 'segment': 'fmr_' + C.b.astype(str) + 'br',
                      'period': C.fy.astype(str), 'value_log_mean': C.lv, 'n_underlying': C.n,
                      'statistic': np.where(C.n > 1, 'mean_log_of_records', 'log_of_published_level'),
                      'x_level': 'county', 'x_source_file': FMR.name, 'x_seasonal_adjustment': None,
                      'x_source_note': 'HUD Fair Market Rent of the FMR area containing the county (New England: mean log over towns); fiscal year',
                      'quality_adjustment': 'mix', 'x_bedrooms': C.b, 'x_fmr_area': C.msa, 'x_fmr_percentile': pd.to_numeric(C.pct, errors='coerce'),
                      'x_rent_measure': 'HUD FMR (40th pct gross rent of recent movers in most years; 45th 1983-1995, 50th in some areas)',
                      'geo_county': C.fips, 'geo_metro': C.geo_metro, 'geo_state': C.fips.str[:2], 'area': C.fips})
    # metro aggregate: mean log over counties mapped to the Zillow metro
    Mm = C.dropna(subset=['geo_metro']).groupby(['geo_metro', 'fy', 'b']).agg(lv=('lv', 'mean'), n=('lv', 'size')).reset_index()
    rid2state = M.set_index('unit_code').parent_state
    rm = pd.DataFrame({'side': 'rent', 'concept': 'tenant_reported', 'segment': 'fmr_' + Mm.b.astype(str) + 'br',
                       'period': Mm.fy.astype(str), 'value_log_mean': Mm.lv, 'n_underlying': Mm.n, 'statistic': 'mean_log_of_records',
                       'x_level': 'metro', 'x_source_file': FMR.name, 'x_seasonal_adjustment': None,
                       'x_source_note': 'HUD FMR: equal-weight mean log over counties (Zillow county file Metro name key) in the metro; fiscal year',
                       'quality_adjustment': 'mix', 'x_bedrooms': Mm.b, 'x_rent_measure': 'HUD FMR (see county rows)',
                       'geo_metro': Mm.geo_metro, 'geo_state': Mm.geo_metro.map(rid2state), 'area': Mm.geo_metro})
    info = {'fmr_counties': int(C.fips.nunique()), 'fmr_counties_with_zillow_metro': int(C.dropna(subset=['geo_metro']).fips.nunique()),
            'fmr_fiscal_years': f'{int(C.fy.min())}-{int(C.fy.max())}', 'fmr_metros': int(Mm.geo_metro.nunique())}
    return pd.concat([r, rm], ignore_index=True), info


def uad_rows(M):
    u = pd.read_csv(UAD, dtype=str)
    n0 = len(u); u = u.drop_duplicates(); drop('UAD metro: exact duplicate rows', n0 - len(u))
    u = u[u.SUPPRESSED == '0']
    q = u[u.QUARTER.isin(['1', '2', '3', '4'])].copy()
    cb2rid = M.dropna(subset=['cbsa']).drop_duplicates('cbsa').set_index('cbsa').unit_code
    q['rid'] = q.METRO.map(cb2rid)
    unm = q[q.rid.isna()].METRO.nunique()
    drop('UAD metro: metro code not a CBSA of a Zillow metro (mostly metro divisions)', q.rid.isna().sum())
    q = q.dropna(subset=['rid'])
    rid2state = M.set_index('unit_code').parent_state
    v = pd.to_numeric(q.VALUE, errors='coerce')
    r = pd.DataFrame({'side': 'price', 'concept': 'appraisal', 'segment': 'uad_median', 'period': q.YEAR + 'Q' + q.QUARTER,
                      'value_level_nominal': v.values, 'statistic': 'log_of_published_median', 'x_level': 'metro',
                      'x_source_file': UAD.name, 'x_source_note': 'FHFA UAD median appraised value, enterprise single-family purchase appraisals',
                      'quality_adjustment': 'none', 'geo_metro': q.rid.values, 'geo_state': q.rid.map(rid2state).values, 'area': q.rid.values})
    return r, {'uad_metros_in_file': int(u.METRO.nunique()), 'uad_metros_matched': int(q.rid.nunique()), 'uad_metros_unmatched': int(unm)}


def build() -> Path:
    M = geo_tables()
    cty0 = pd.read_csv(FILES['county_zhvi'], usecols=['State', 'StateCodeFIPS'], dtype=str).drop_duplicates()
    postal = dict(zip(cty0.State, cty0.StateCodeFIPS.str.zfill(2)))
    Z, cty = zillow(M, postal)
    F, finfo = fmr_rows(cty, M)
    Uq, uinfo = uad_rows(M)
    df = pd.concat([Z, F, Uq], ignore_index=True)
    lv = df.value_level_nominal
    vlog = df.value_log_mean.where(df.value_log_mean.notna(), np.log(lv))
    df = df.drop(columns=['value_log_mean', 'statistic'])
    df['value_log'] = vlog
    df['value_nominal'] = lv.where(lv.notna(), np.exp(vlog))
    src = df.x_source_file
    is_zori = src.str.contains('zori'); is_zhvi = src.str.contains('zhvi'); is_fmr = src.eq(FMR.name); is_uad = src.eq(UAD.name)
    df['source'] = np.select([is_zori, is_zhvi, is_fmr, is_uad], ['zillow_zori', 'zillow_zhvi', 'hud_fmr', 'fhfa_uad'], 'other')
    df['area_level'] = df.x_level
    df['object_id'] = df.area.astype(str)
    df['object_level'] = 'area'
    # segments are matching keys across sides (SPEC 11.4). ZORI covers single-family, condo and multifamily rentals and
    # ZHVI single-family and condo homes, so they do not share a segment; x_pair_segment 'mixed_all' marks the flagged
    # mixed-stock pair (x_mixed_stock_pair True). FMR segments br0-br4 and UAD 'sfr' have no same-segment partner.
    df['segment'] = np.select([is_zori, is_zhvi, is_uad], ['all_incl_mf', 'sfr_condo', 'sfr'],
                              'br' + df.x_bedrooms.astype('Int64').astype(str))
    # SPEC 11: ZORI and ZHVI rows exist only as a mixed-stock pair (11.4); ZHVI and UAD are valuation rows (11.3); FMR
    # is a separate modelled rent concept. No row of this dataset is eligible for main comparisons (no transaction prices).
    df['flag_mixed_segment'] = (is_zori | is_zhvi).values
    df['x_pair_segment'] = np.select([is_zori, is_zhvi], ['sfr_condo', 'all_incl_mf'], df.segment)
    df['x_row_role'] = np.select([is_zhvi | is_uad, is_zori], ['valuation', 'mixed_segment'], 'other')
    df['x_main'] = False
    df['flag_exclude_summary'] = False
    df['x_lag_quarters'] = pd.array(np.select([is_fmr, is_uad], [20, 4], 4), dtype='Int64')
    for c in ['tlag_A', 'tlag_B', 'tlag_n_A', 'tlag_n_B']: df[c] = np.nan
    df['tlag_method'] = None
    df['concept_detail'] = np.select(
        [is_zori, is_zhvi, is_fmr, is_uad],
        ['ZORI repeat-listing asking-rent index in dollars, single-family + condo + multifamily, smoothed',
         'ZHVI automated valuation model (valuation row, not a transaction price), middle tier 35th-65th pct, single-family + condo',
         'HUD Fair Market Rent: modelled percentile (40th; 45th FY1983-1995; 50th some areas) gross rent of recent movers, ACS-based; fiscal year',
         'FHFA UAD median appraised value, enterprise single-family purchase appraisals (valuation row)'], '')
    df['period_kind'] = np.where(is_fmr, 'year', 'quarter')
    nund = pd.to_numeric(df.n_underlying, errors='coerce')
    df['statistic'] = np.select([is_zori, is_zhvi, is_uad, is_fmr & (nund.fillna(1) > 1)],
                                ['hedonic_index', 'model_prediction', 'median', 'log_mean'], 'model_prediction')
    df['unit_of_measure'] = 'per_dwelling'
    df['value_log_mean'] = df.value_log.where(df.statistic.eq('log_mean'))
    df['value_log_median'] = df.value_log.where(df.statistic.eq('median'))
    df['n_underlying'] = nund
    df['n_kind'] = np.select([is_zori, is_uad], ['listings', 'appraisals'], 'unknown')
    df['quality_adjustment'] = np.select([is_zori, is_zhvi], ['mix', 'hedonic'], 'none')
    # series blocks (SPEC 11.10): FMR percentile changes start new blocks; Zillow and UAD are one block each
    pct = pd.to_numeric(df.x_fmr_percentile, errors='coerce')
    df['period_block'] = np.select([is_fmr & pct.eq(45), is_fmr & pct.eq(50), is_fmr], ['fmr_pct45', 'fmr_pct50', 'fmr_pct40'], 'all')
    df['dataset'] = SLUG
    df['type'] = None
    df['currency'] = 'USD'
    df['geo_national'] = 'US'
    df['date'] = pd.PeriodIndex(df.period.str.replace(r'^(\d{4})$', r'\1Q1', regex=True), freq='Q').start_time
    for c in ['half_A', 'half_B', 'half_n_A', 'half_n_B', 'se_log']: df[c] = np.nan
    df['half_method'] = None
    df['weight'] = df.n_underlying.fillna(1.0)
    for c in ['flag_regulated', 'flag_social', 'flag_benefit_selected', 'flag_rent_cap']: df[c] = False
    df['wave'] = None
    df['obs_id'] = df.source + '|' + df.side + '|' + df.segment + '|' + df.area_level + '|' + df.object_id + '|' + df.period
    n0 = len(df); df = df.drop_duplicates('obs_id'); drop('duplicate obs_id after aggregation', n0 - len(df))
    real, cpinote = cpi_deflate(df.value_nominal, df.period, 'USA')
    df['value_real'] = real
    df['cluster'] = df.geo_metro.where(df.geo_metro.notna(), 'state' + df.geo_state.astype(str))
    for c in BANDS: df[c] = None
    for c in STD_FIELDS + X_FIELDS:
        if c not in df: df[c] = None
    df = df[STD_FIELDS + X_FIELDS]
    for c in GEO + ['type', 'wave', 'half_method', 'x_fmr_area', 'x_seasonal_adjustment', 'x_pair_segment', 'x_row_role', 'period_block', 'tlag_method']:
        df[c] = df[c].astype('string')
    cfg = load_config(SLUG)
    df, binfo = attach_bands(df, SLUG, cfg['admin_levels'])
    for c in BANDS: df[c] = df[c].astype('string')
    val = validate_records(df, cfg)
    df.to_parquet(OUT, index=False)
    both = df.groupby(['area_level', 'object_id', 'period']).side.nunique()
    meta = {'slug': SLUG, 'adapter_version': ADAPTER_VERSION, 'format': 'std/AREA_FORMAT.md + SPEC section 11',
            'built': datetime.now().isoformat(timespec='seconds'),
            'records': str(OUT), 'records_sha256': file_sha256(OUT), 'rows': int(len(df)), 'validation': val,
            'rows_by_side_source_concept_segment_level': {f'{a}|{b}|{c}|{d}|{e}': int(n) for (a, b, c, d, e), n in
                                                          df.groupby(['side', 'source', 'concept', 'segment', 'area_level']).size().items()},
            'period_range_by_source_level': {f'{a}|{b}': [str(g.period.min()), str(g.period.max())] for (a, b), g in df.groupby(['source', 'area_level'])},
            'areas_by_level': {k: int(g.object_id.nunique()) for k, g in df.groupby('area_level')},
            'area_periods_with_both_sides_by_level': {k: int((g == 2).sum()) for k, g in both.groupby(level=0)},
            'dropped': DROPS, 'fmr': finfo, 'uad': uinfo, 'bands': binfo, 'cpi': cpinote,
            'sources': [{'path': str(p), 'bytes': p.stat().st_size, 'sha256': file_sha256(p)} for p in FILES.values()]}
    META.write_text(json.dumps(meta, indent=1, default=str), encoding='utf-8')
    print(json.dumps({k: meta[k] for k in ['rows', 'areas_by_level', 'area_periods_with_both_sides_by_level', 'fmr', 'uad', 'dropped']}, indent=1, default=str))
    print('bands', binfo)
    print('validation warnings', val['warnings'])
    return OUT


if __name__ == '__main__':
    build()
