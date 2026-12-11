"""Adapter: HUD Small Area Fair Market Rents FY2011-FY2027 (ZIP) and FHFA UAD median purchase appraisals (census tract,
2013-2023) -> common area records (std/SPEC.md s.2 area record, s.9; area-record convention of the 14 November Tier-3 batch).

Sources (read with pandas only; never executed):
  D:/Housing Data/us_hud_safmr_history_20261114/raw/*   one SAFMR file per fiscal year (revised version preferred)
  D:/Housing Data/us_indices/raw/hud_safmr/safmr_fy2026_table.csv, safmr_fy2026_zcta_attributes.csv   FY2026 cross-check, ZCTA centroids
  D:/Housing Data/us_census_gazetteer/raw/Gaz_tracts_national.zip                                     tract centroids (2010 gazetteer)
  D:/Housing Analysis/HOUSING_YIELDS_20261104/data/na_area/uad_tract_median_value.csv                  UAD tract extract (annual rows QUARTER 5)

Records: one row per area x period x side x concept x segment.
  rent  tenant_reported  SAFMR, ZIP x fiscal year x bedrooms (segment safmr_<n>br; main 2br). HUD models SAFMRs from ACS
                         5-year recent-mover gross rents of the ZIP relative to the metro, scaled to the metro FMR
                         (40th percentile); small ZIPs default to county or metro ratios. FY2011 'equivalent ZIP rents',
                         FY2016/FY2017 hypothetical, FY2018 advisory (x_vintage).
  price appraisal        UAD median appraised value of enterprise single-family purchase appraisals, tract x calendar year.
Geography: geo_tract (price rows), geo_zcta (ZIP; tracts placed in the ZCTA with the nearest centroid within 10 km, as in
intl/na_area/safmr_uad_zip_v2.py), geo_hud_fmr_area (HUD area code; parent from std/geo units = FY2026 assignment),
geo_state, geo_national.

Run from the project root:  py std/adapters/us_safmr_uad_zip.py
"""
from __future__ import annotations
import io, json, re, sys, zipfile
from datetime import datetime
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'std'))
from common import validate_records, load_config, attach_bands, cpi_deflate, file_sha256  # noqa: E402

SLUG = 'us_safmr_uad_zip'
ADAPTER_VERSION = '1.2 (2026-11-14, AREA_FORMAT incl. SPEC 11 fields)'
H = Path('D:/Housing Data/us_hud_safmr_history_20261114/raw')
OLD = Path('D:/Housing Data/us_indices/raw/hud_safmr')
GAZ = Path('D:/Housing Data/us_census_gazetteer/raw/Gaz_tracts_national.zip')
UAD = Path('D:/Housing Analysis/HOUSING_YIELDS_20261104/data/na_area/uad_tract_median_value.csv')
OUT_DIR = Path('D:/Housing Analysis/STD_20261114/records')
OUT, META = OUT_DIR / f'{SLUG}.parquet', OUT_DIR / f'{SLUG}_meta.json'
# fiscal year -> (file, vintage, revised)
YEARS = {
    2011: ('fy2011_equiv_zc_rents_acs.xls', 'equivalent ZIP rents (ACS)', False),
    2012: ('small_area_fmrs_fy2012.xls', 'final', False),
    2013: ('small_area_fmrs_fy2013.xls', 'final', False),
    2014: ('small_area_fmrs_fy2014.xls', 'final', False),
    2015: ('small_area_fmrs_fy2015f.xls', 'final', False),
    2016: ('final_fy2016_hypothetical_safmrs.xlsx', 'hypothetical', False),
    2017: ('FY2017_hypothetical_safmrs.xlsx', 'hypothetical', False),
    2018: ('fy2018_advisory_safmrs_revised_feb_2018.xlsx', 'advisory', True),
    2019: ('fy2019_safmrs_rev.xlsx', 'final', True),
    2020: ('fy2020_safmrs_rev.xlsx', 'final', True),
    2021: ('fy2021_safmrs_revised.xlsx', 'final', True),
    2022: ('fy2022_safmrs_revised.xlsx', 'final', True),
    2023: ('fy2023_safmrs_revised.xlsx', 'final', True),
    2024: ('fy2024_safmrs_revised.xlsx', 'final', True),
    2025: ('fy2025_safmrs_revised.xlsx', 'final', True),
    2026: ('fy2026_safmrs_revised.xlsx', 'final', True),
    2027: ('FY27_safmrs.xlsx', 'final', False)}
EXTRA = {2024: 'fy2024_safmrs_nonmetro.xlsx'}  # non-metro SAFMRs (ZIPs absent from the metro file are added)
ORIGINALS = {2019: 'fy2019_safmrs.xlsx', 2020: 'fy2020_safmrs.xlsx', 2021: 'fy2021-safmrs.xlsx', 2022: 'fy2022_safmrs.xlsx',
             2023: 'fy2023_safmrs.xlsx', 2024: 'fy2024_safmrs.xlsx', 2025: 'fy2025_safmrs.xlsx', 2026: 'fy2026_safmrs.xlsx'}
GEO = ['geo_tract', 'geo_zcta', 'geo_hud_fmr_area', 'geo_state', 'geo_national']
BANDS = ['band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5']
STD_FIELDS = (['dataset', 'obs_id', 'object_id', 'object_level', 'area_level', 'side', 'concept', 'concept_detail', 'source',
               'segment', 'type', 'period', 'period_kind', 'date', 'statistic', 'unit_of_measure', 'value_nominal', 'value_log',
               'value_log_mean', 'value_log_median', 'value_real', 'currency', 'n_underlying', 'n_kind', 'quality_adjustment',
               'half_A', 'half_B', 'half_method', 'half_n_A', 'half_n_B', 'se_log'] + GEO + BANDS +
              ['cluster', 'weight', 'flag_regulated', 'flag_social', 'flag_benefit_selected', 'flag_rent_cap', 'wave'])
SPEC11_FIELDS = ['x_main', 'x_row_role', 'period_block', 'flag_mixed_segment', 'x_pair_segment', 'flag_exclude_summary',
                 'tlag_A', 'tlag_B', 'tlag_method', 'tlag_n_A', 'tlag_n_B', 'x_lag_quarters']
X_FIELDS = SPEC11_FIELDS + ['x_source_file', 'x_vintage', 'x_revised', 'x_bedrooms', 'x_hud_area_own', 'x_hud_area_source',
                            'x_zcta_dist_km', 'x_tract_centroid', 'x_parity']
BLOCKS = {2011: 'safmr_equiv_2011', 2012: 'safmr_final_2012_2015', 2013: 'safmr_final_2012_2015', 2014: 'safmr_final_2012_2015',
          2015: 'safmr_final_2012_2015', 2016: 'safmr_hypothetical_2016_2017', 2017: 'safmr_hypothetical_2016_2017',
          2018: 'safmr_advisory_2018'}
DROPS: dict = {}


def drop(reason, n):
    if n: DROPS[reason] = DROPS.get(reason, 0) + int(n)


def read_any(path: Path) -> pd.DataFrame:
    if path.suffix == '.xls':
        return pd.read_excel(path, dtype=str)
    try:
        return pd.read_excel(path, dtype=str)
    except Exception:  # openpyxl rejects some SAS-written styles/core properties: drop them in memory
        zin = zipfile.ZipFile(path); out = io.BytesIO()
        with zipfile.ZipFile(out, 'w') as z:
            for i in zin.infolist():
                if i.filename in ('xl/styles.xml', 'docProps/core.xml'): continue
                z.writestr(i, zin.read(i.filename))
        return pd.read_excel(io.BytesIO(out.getvalue()), dtype=str)


def norm(c):
    return re.sub(r'[^a-z0-9]', '', str(c).lower())


def parse_safmr(path: Path) -> pd.DataFrame:
    d = read_any(path)
    cols = {norm(c): c for c in d.columns}
    zc = next(cols[k] for k in cols if k in ('zipcode', 'zip', 'zcta'))
    ac = next((cols[k] for k in cols if k in ('hudareacode', 'cbsasub20', 'metrocode', 'cbsamet', 'cbsa')), None)
    sc = next((cols[k] for k in cols if k in ('state', 'fipsstatecode')), None)
    out = pd.DataFrame({'zip': d[zc].astype(str).str.strip().str.split('.').str[0].str.zfill(5),
                        'area': d[ac].astype(str).str.strip() if ac else None,
                        'state': d[sc].astype(str).str.strip().str.zfill(2) if sc else None})
    for b in range(5):
        rc = next(cols[k] for k in cols if k in (f'arearentbr{b}', f'safmr{b}br'))
        out[f'r{b}'] = pd.to_numeric(d[rc], errors='coerce')
    return out


def rents(U):
    zpar = U[U.level == 'zcta'].drop_duplicates('unit_code').set_index('unit_code')
    rows, info = [], {}
    for fy, (fn, vint, rev) in YEARS.items():
        d = parse_safmr(H / fn); d['src'] = fn
        n0 = len(d); d = d.drop_duplicates(); drop(f'FY{fy}: exact duplicate rows', n0 - len(d))
        if fy in EXTRA:
            e = parse_safmr(H / EXTRA[fy]); e['src'] = EXTRA[fy]
            e = e[~e.zip.isin(d.zip)]
            d = pd.concat([d, e], ignore_index=True)
        info[fy] = {'file': fn, 'vintage': vint, 'revised': rev, 'rows': int(len(d)), 'zips': int(d.zip.nunique())}
        for b in range(5):
            x = d[['zip', 'area', 'state', 'src', f'r{b}']].rename(columns={f'r{b}': 'v'})
            bad = ~(x.v > 0); drop('SAFMR value missing or non-positive (ZIP x FY x bedrooms)', bad.sum()); x = x[~bad]
            x['lv'] = np.log(x.v * 12)
            g = x.groupby('zip').agg(lv=('lv', 'mean'), n=('lv', 'size'), area=('area', 'first'), state=('state', 'first'),
                                     src=('src', 'first'))
            g['fy'] = fy; g['b'] = b; g['vint'] = vint; g['rev'] = rev
            rows.append(g.reset_index())
    R = pd.concat(rows, ignore_index=True)
    own = R.area.fillna('')
    own_hud = own.where(own.str.match(r'^(METRO|NCNTY)'), None)
    cons = own.where(own.str.match(r'^\d{5}$')).map(lambda c: f'METRO{c}M{c}' if isinstance(c, str) else None)
    par = R.zip.map(zpar.parent_hud_fmr_area)
    R['hud'] = par.fillna(own_hud).fillna(cons)
    R['hud_src'] = np.where(par.notna(), 'std/geo FY2026 parent', np.where(own_hud.notna(), 'own-year HUD code',
                            np.where(cons.notna(), 'constructed METRO<cbsa>M<cbsa> from own-year CBSA', 'none')))
    R['st'] = R.zip.map(zpar.parent_state).fillna(R.state)
    df = pd.DataFrame({'side': 'rent', 'concept': 'tenant_reported', 'segment': 'safmr_' + R.b.astype(str) + 'br',
                       'period': R.fy.astype(str), 'value_log_mean': R.lv, 'n_underlying': np.nan,
                       'statistic': np.where(R.n > 1, 'mean_log_of_records', 'log_of_published_level'),
                       'quality_adjustment': 'mix', 'x_source_file': R.src,
                       'x_source_note': 'HUD SAFMR: modelled 40th pct gross rent of recent movers (ACS 5-year ZIP ratio to metro x metro FMR); fiscal year; ZIPs listed in several areas averaged in logs',
                       'x_vintage': R.vint, 'x_revised': R.rev, 'x_bedrooms': R.b, 'x_hud_area_own': R.area,
                       'x_hud_area_source': R.hud_src, 'geo_zcta': R.zip, 'geo_hud_fmr_area': R.hud, 'geo_state': R.st,
                       'area': 'zcta:' + R.zip})
    return df, info


def crosscheck(R):
    S = pd.read_csv(OLD / 'safmr_fy2026_table.csv', dtype={'ID': str})
    S['zip'] = S.ID.str.zfill(5); S = S.drop_duplicates('zip')
    r = R[(R.period == '2026') & (R.segment == 'safmr_2br')].set_index('geo_zcta').value_log_mean
    m = S.set_index('zip').SAFMR_2BR.pipe(lambda s: np.log(pd.to_numeric(s, errors='coerce') * 12)).to_frame('a').join(r.rename('b'), how='inner')
    out = {'fy2026_table_zips': int(len(S)), 'matched': int(len(m)), 'share_equal_2br': round(float((np.abs(m.a - m.b) < 1e-9).mean()), 4),
           'max_abs_log_diff': round(float(np.abs(m.a - m.b).max()), 4)}
    rv = {}
    for fy, fn in ORIGINALS.items():
        o = parse_safmr(H / fn).drop_duplicates('zip').set_index('zip').r2
        n = R[(R.period == str(fy)) & (R.segment == 'safmr_2br')].set_index('geo_zcta').value_log_mean
        j = np.log(o * 12).to_frame('o').join(n.rename('n'), how='inner')
        rv[fy] = {'zips': int(len(j)), 'share_changed_by_revision': round(float((np.abs(j.o - j.n) > 1e-9).mean()), 4)}
    out['revised_vs_original_2br'] = rv
    return out


def prices(U):
    S = pd.read_csv(OLD / 'safmr_fy2026_table.csv', dtype={'ID': str})
    S['zcta'] = S.ID.str.zfill(5); S = S.drop_duplicates('zcta')
    A = pd.read_csv(OLD / 'safmr_fy2026_zcta_attributes.csv', dtype={'ZCTA5CE20': str}); A['zcta'] = A.ZCTA5CE20.str.zfill(5)
    S = S.merge(A[['zcta', 'INTPTLAT20', 'INTPTLON20']], on='zcta')

    def xyz(lat, lon):
        la, lo = np.radians(lat.astype(float)), np.radians(lon.astype(float))
        return np.column_stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)])
    T = pd.read_csv(zipfile.ZipFile(GAZ).open('Gaz_tracts_national.txt'), sep='\t', dtype={'GEOID': str})
    T.columns = [c.strip() for c in T.columns]
    dist, ix = cKDTree(xyz(S.INTPTLAT20, S.INTPTLON20)).query(xyz(T.INTPTLAT, T.INTPTLONG))
    T['zcta'] = S.zcta.values[ix]; T['km'] = dist * 6371
    T.loc[T.km >= 10, 'zcta'] = None
    u = pd.read_csv(UAD, dtype=str)
    n0 = len(u); u = u.drop_duplicates(); drop('UAD tract: exact duplicate rows', n0 - len(u))
    n1 = len(u); u = u[u.QUARTER == '5']; drop('UAD tract: quarterly rows (annual QUARTER 5 used)', n1 - len(u))
    n2 = len(u); u = u[u.SUPPRESSED == '0']; drop('UAD tract: suppressed cells', n2 - len(u))
    v = pd.to_numeric(u.VALUE, errors='coerce'); bad = ~(v > 0); drop('UAD tract: value missing', bad.sum())
    u = u[~bad]; u['v'] = v[~bad]
    # 2010 gazetteer: exact GEOID first; 2020 tracts split from a 2010 tract fall back to the centroid of the 2010
    # tracts sharing state + county + 4-digit tract base (approximate; x_tract_centroid records which)
    T['k4'] = T.GEOID.str[:9]
    K = T.groupby('k4')[['INTPTLAT', 'INTPTLONG']].mean()
    dk, ik = cKDTree(xyz(S.INTPTLAT20, S.INTPTLON20)).query(xyz(K.INTPTLAT, K.INTPTLONG))
    K['zcta'] = S.zcta.values[ik]; K['km'] = dk * 6371
    K.loc[K.km >= 10, 'zcta'] = None
    u = u.merge(T[['GEOID', 'zcta', 'km']], left_on='TRACT', right_on='GEOID', how='left')
    u['x_tract_centroid'] = np.where(u.GEOID.notna(), '2010 gazetteer exact', None)
    miss = u.GEOID.isna() & u.TRACT.str[:9].isin(K.index)
    u.loc[miss, 'zcta'] = u.loc[miss, 'TRACT'].str[:9].map(K.zcta)
    u.loc[miss, 'km'] = u.loc[miss, 'TRACT'].str[:9].map(K.km)
    u.loc[miss, 'x_tract_centroid'] = '2010 tracts with the same 4-digit base (split tract)'
    zpar = U[U.level == 'zcta'].drop_duplicates('unit_code').set_index('unit_code')
    info = {'tract_years': int(len(u)), 'tracts': int(u.TRACT.nunique()),
            'tract_years_exact_gazetteer': int((u.x_tract_centroid == '2010 gazetteer exact').sum()),
            'tract_years_split_base_centroid': int(miss.sum()), 'tract_years_without_centroid': int(u.km.isna().sum()),
            'tract_years_beyond_10km': int((u.km >= 10).sum()), 'tract_years_with_zcta': int(u.zcta.notna().sum())}
    df = pd.DataFrame({'side': 'price', 'concept': 'appraisal', 'segment': 'uad_median_purchase', 'period': u.YEAR.values,
                       'value_level_nominal': u.v.values, 'statistic': 'log_of_published_median', 'quality_adjustment': 'none',
                       'x_source_file': UAD.name, 'x_source_note': 'FHFA UAD median appraised value, enterprise single-family purchase appraisals; calendar year',
                       'x_vintage': 'UAD v3.3', 'x_revised': False, 'geo_tract': u.TRACT.values, 'geo_zcta': u.zcta.values,
                       'geo_hud_fmr_area': u.zcta.map(zpar.parent_hud_fmr_area).values, 'geo_state': u.TRACT.str[:2].values,
                       'x_zcta_dist_km': u.km.values, 'x_tract_centroid': u.x_tract_centroid.values, 'x_parity': np.where(u.YEAR.astype(int) % 2 == 1, 'odd', 'even'),
                       'area': 'tract:' + u.TRACT.values})
    return df, info


def zcta_prices(P):
    """ZCTA x year valuation rows: mean of ln tract medians over the ZCTA's tracts (statistic log_mean, n_underlying =
    tracts). Time halves (SPEC 11.2, stored in tlag_A/tlag_B, never half_A/half_B): ZCTA mean of year-demeaned ln tract
    medians in odd years 2015-2023 (A) and even years 2014-2022 (B), as in safmr_uad_zip_v2.py; the same values on every
    year row of the ZCTA."""
    t = P[P.geo_zcta.notna()].copy()
    t['lv'] = np.log(t.value_level_nominal)
    t['y'] = t.period.astype(int)
    g = t.groupby(['geo_zcta', 'period']).agg(lv=('lv', 'mean'), n=('lv', 'size'), hud=('geo_hud_fmr_area', 'first'),
                                              st=('geo_state', 'first')).reset_index()
    u = t[t.y >= 2014].copy()
    u['d'] = u.lv - u.groupby('y').lv.transform('mean')
    u['h'] = np.where(u.y % 2 == 1, 'A', 'B')
    tl = u.groupby(['geo_zcta', 'h']).d.agg(['mean', 'size']).unstack('h')
    tl.columns = [f'{a}_{b}' for a, b in tl.columns]
    g = g.join(tl, on='geo_zcta')
    return pd.DataFrame({'side': 'price', 'concept': 'appraisal', 'segment': 'sfr', 'period': g.period, 'value_log': g.lv,
                         'n_underlying': g.n.astype(float), 'source': 'fhfa_uad', 'area_level': 'zcta', 'object_id': g.geo_zcta,
                         'geo_zcta': g.geo_zcta, 'geo_hud_fmr_area': g.hud, 'geo_state': g.st, 'statistic': 'log_mean',
                         'n_kind': 'unknown', 'x_source_file': UAD.name, 'x_vintage': 'UAD v3.3', 'x_revised': False,
                         'concept_detail': 'mean of ln tract median purchase appraisals (enterprise single-family) over the tracts placed in the ZCTA; n_underlying = tracts; valuation row',
                         'tlag_A': g.get('mean_A'), 'tlag_B': g.get('mean_B'), 'tlag_n_A': g.get('size_A'), 'tlag_n_B': g.get('size_B'),
                         'tlag_method': 'ZCTA mean of year-demeaned ln tract medians: odd years 2015-2023 (A) vs even years 2014-2022 (B); same on every year row; time halves, not split halves',
                         'x_parity': np.where(g.period.astype(int) % 2 == 1, 'odd', 'even')})


def build() -> Path:
    U = pd.read_parquet(ROOT / 'std/geo' / f'{SLUG}_units.parquet')
    R, rinfo = rents(U)
    P, pinfo = prices(U)
    xc = crosscheck(R)
    Pz = zcta_prices(P)
    # conform rent and tract rows
    R = R.rename(columns={'area': 'x_area'})
    R['value_log'] = R.value_log_mean
    R['source'] = 'hud_safmr'; R['area_level'] = 'zcta'; R['object_id'] = R.geo_zcta
    R['segment'] = 'br' + R.x_bedrooms.astype(str)
    R['statistic'] = 'model_prediction'
    R['n_kind'] = 'unknown'
    R['concept_detail'] = ('HUD SAFMR, modelled 40th pct gross rent of recent movers (ACS 5-year ZIP ratio to metro x metro FMR; small ZIPs '
                           'default to county or metro ratios); fiscal year; ZIPs listed in several areas averaged in logs; vintage ') + R.x_vintage
    P = P.rename(columns={'area': 'x_area'})
    P['value_log'] = np.log(P.value_level_nominal)
    P['source'] = 'fhfa_uad'; P['area_level'] = 'tract'; P['object_id'] = P.geo_tract; P['segment'] = 'sfr'
    P['statistic'] = 'median'; P['n_kind'] = 'appraisals'
    P['concept_detail'] = 'FHFA UAD median appraised value, enterprise single-family purchase appraisals; calendar year; valuation row'
    df = pd.concat([R, P, Pz], ignore_index=True)
    df = df.drop(columns=['value_log_mean', 'value_level_nominal'], errors='ignore')
    df['value_nominal'] = np.exp(df.value_log)
    df['value_log_mean'] = df.value_log.where(df.statistic.eq('log_mean'))
    df['value_log_median'] = df.value_log.where(df.statistic.eq('median'))
    is_r = df.side.eq('rent')
    df['dataset'] = SLUG; df['type'] = None; df['currency'] = 'USD'; df['geo_national'] = 'US'
    df['object_level'] = 'area'
    df['period_kind'] = 'year'
    df['date'] = pd.to_datetime(df.period + '-01-01')
    df['unit_of_measure'] = 'per_dwelling'
    df['quality_adjustment'] = np.where(is_r, 'mix', 'none')
    for c in ['half_A', 'half_B', 'half_n_A', 'half_n_B', 'se_log']: df[c] = np.nan
    df['half_method'] = None
    df['n_underlying'] = pd.to_numeric(df.n_underlying, errors='coerce')
    df['weight'] = df.n_underlying.fillna(1.0)
    for c in ['flag_regulated', 'flag_social', 'flag_benefit_selected', 'flag_rent_cap']: df[c] = False
    df['wave'] = None
    # SPEC 11: UAD rows are valuation rows (11.3); SAFMR rent segments (bedrooms) never match the UAD single-family
    # segment, so every pair is a mixed-segment pair (11.4); no row is eligible for main comparisons.
    df['x_main'] = False
    df['x_row_role'] = np.where(is_r, 'mixed_segment', 'valuation')
    df['flag_mixed_segment'] = True
    df['x_pair_segment'] = np.where(is_r, 'sfr', 'br2')
    df['flag_exclude_summary'] = False
    df['period_block'] = np.where(is_r, df.period.astype(int).map(BLOCKS).fillna('safmr_final_2019on'), 'all')
    df['x_lag_quarters'] = pd.array(np.where(is_r, 20, 4), dtype='Int64')
    df['obs_id'] = df.source + '|' + df.side + '|' + df.segment + '|' + df.area_level + '|' + df.object_id + '|' + df.period
    n0 = len(df); df = df.drop_duplicates('obs_id'); drop('duplicate obs_id', n0 - len(df))
    real, cpinote = cpi_deflate(df.value_nominal, df.period, 'USA')
    df['value_real'] = real
    df['cluster'] = df.geo_hud_fmr_area.where(df.geo_hud_fmr_area.notna(), 'state' + df.geo_state.astype(str))
    for c in BANDS: df[c] = None
    for c in STD_FIELDS + X_FIELDS:
        if c not in df: df[c] = None
    df = df[STD_FIELDS + X_FIELDS]
    for c in GEO + ['type', 'wave', 'half_method', 'x_row_role', 'period_block', 'x_pair_segment', 'tlag_method',
                    'x_hud_area_own', 'x_vintage', 'x_parity', 'x_tract_centroid', 'x_hud_area_source']:
        df[c] = df[c].astype('string')
    cfg = load_config(SLUG)
    df, binfo = attach_bands(df, SLUG, cfg['admin_levels'])
    for c in BANDS: df[c] = df[c].astype('string')
    val = validate_records(df, cfg)
    df.to_parquet(OUT, index=False)
    srcs = [H / f for f, _, _ in YEARS.values()] + [H / f for f in EXTRA.values()] + [H / f for f in ORIGINALS.values()] + \
           [OLD / 'safmr_fy2026_table.csv', OLD / 'safmr_fy2026_zcta_attributes.csv', GAZ, UAD]
    both = df.groupby(['area_level', 'object_id', 'period']).side.nunique()
    meta = {'slug': SLUG, 'adapter_version': ADAPTER_VERSION, 'format': 'std/AREA_FORMAT.md incl. SPEC 11 fields',
            'built': datetime.now().isoformat(timespec='seconds'),
            'records': str(OUT), 'records_sha256': file_sha256(OUT), 'rows': int(len(df)), 'validation': val,
            'rows_by_side_source_concept_segment_level': {f'{a}|{b}|{c}|{d}|{e}': int(n) for (a, b, c, d, e), n in
                                                          df.groupby(['side', 'source', 'concept', 'segment', 'area_level']).size().items()},
            'period_range_by_source_level': {f'{a}|{b}': [str(g.period.min()), str(g.period.max())] for (a, b), g in df.groupby(['source', 'area_level'])},
            'areas_by_level': {k: int(g.object_id.nunique()) for k, g in df.groupby('area_level')},
            'area_periods_with_both_sides_by_level': {k: int((g == 2).sum()) for k, g in both.groupby(level=0)},
            'rows_by_period_block': df.period_block.value_counts().to_dict(),
            'rent_files_by_fy': rinfo, 'price': pinfo, 'crosscheck': xc, 'dropped': DROPS, 'bands': binfo, 'cpi': cpinote,
            'hud_area_source_rent_rows': df[df.side == 'rent'].x_hud_area_source.value_counts().to_dict(),
            'sources': [{'path': str(p), 'bytes': p.stat().st_size, 'sha256': file_sha256(p)} for p in srcs]}
    META.write_text(json.dumps(meta, indent=1, default=str), encoding='utf-8')
    print(json.dumps({k: meta[k] for k in ['rows', 'areas_by_level', 'area_periods_with_both_sides_by_level', 'rows_by_period_block',
                                           'rows_by_side_source_concept_segment_level', 'dropped']}, indent=1, default=str))
    print('bands', binfo); print('warnings', val['warnings'])
    return OUT


if __name__ == '__main__':
    build()
