# Decadal metro changes in housing costs measured by rents or by values: what Diamond (2016 AER) and Hsieh-Moretti
# (2019 AEJ: Macro) objects look like under each (2026-11-14).
# Question: across US metros, do rent-based and value-based housing-cost changes over a decade agree, and do the objects that
# Diamond and Hsieh-Moretti build from them (real wage changes, housing-cost absorption of wage growth, the inverse housing
# supply slope, the dispersion of housing costs and its role in nominal wage dispersion, amenities) change with the measure?
# What the papers use (checked 2026-11-14): Diamond (2016) pools renters' gross rents with owners' values converted at 7.85
#   percent plus utilities (online appendix data table; literature/top_lit_audit_20261113 verification). Hsieh-Moretti (NBER
#   w21154 data appendix): "Data on housing costs are measured as median annual rent" (1960/1970 Census, 2008-09 ACS); they
#   report results "essentially unchanged" with average housing prices. beta = 0.32, wages multiplied by 0.52 (Albouy 2008).
# Data: ACS PUMS (Census, public domain). Start: 2010-2014 5-year file, survey years 2012-2014 (2010 PUMAs). End: 2020-2024
#   5-year file, survey years 2022-2024 (2020 PUMAs). 2024 dollars (ADJHSG, ADJINC). The window is 2013 to 2023, not 1980-2000
#   (Diamond) or 1964-2009 (Hsieh-Moretti): this measures how the choice of series matters over a recent decade only.
# Geography: PUMAs to 2023 CBSAs (MSAs) by plurality of tracts (Census 2010 and 2020 tract-to-PUMA files); PUMAs outside MSAs
#   form one non-metro area per state. Areas observed at both dates with >= 100 recent-mover renters and >= 100 owners each.
# Housing indices at each date (area effects, household weights; harmonised controls: bedrooms, rooms, units in structure,
#   year-built band (<1940, decades to 2000s, 2010+), lot-size code, survey year; p1/p99 trims by year; mobile homes dropped;
#   state value top codes dropped):
#   value      ln owner value (all owners)
#   contract   ln contract rent of renters who moved in within 23 months (closest to market rent)
#   gross      ln gross rent of all cash renters
#   hm_median  ln median contract rent of all cash renters, no controls (Hsieh-Moretti's measure)
#   hm_value   ln median owner value, no controls (Hsieh-Moretti's "average housing prices" robustness)
#   diamond    renters' ln gross rent stacked with owners' ln(0.0785 value + yearly utilities), owner dummy, lot size dropped
# Wages: residual ln hourly wage by date (ages 25-55, 30+ hours, 27+ weeks, employees; weeks harmonised to the 2010-14
#   categories' midpoints), controls education, age and age squared by sex, race, Hispanic, nativity, English, survey year;
#   area effects; person weights. College share: share of these workers with a bachelor's degree or more (SCHL >= 21).
#   Employment weights: weighted count of these workers at the start date.
# Split-half: each index is also estimated on two random halves of households at each date; changes from independent halves
#   give noise-corrected elasticities in changes (forward: d contract on d value instrumented by the other half's d value;
#   reverse: d value on d contract instrumented by the other half's d contract; product). Inference: Bayesian bootstrap over
#   states, 300 draws, 95 percent percentile intervals.
# Outputs: intl/us_acs/results/decadal_metro_{areas,summary}.csv. Run: py intl/us_acs/decadal_metro.py
import numpy as np, pandas as pd, pyfixest as pf, warnings
from pathlib import Path
from scipy.stats import spearmanr
warnings.filterwarnings('ignore'); pd.set_option('display.width', 250)
O = Path(__file__).parent / 'results'; DD = Path('D:/Housing Analysis/HOUSING_YIELDS_20261104/data')
G = Path('D:/Housing Data/boundaries/us_puma_tract_census')
rng = np.random.default_rng(20261115)
# ---------------- geography
C = pd.read_excel('D:/Housing Data/boundaries/us_cbsa_census/raw/list1_2023.xlsx', header=2, dtype=str).dropna(subset=['FIPS County Code'])
C = C[C['Metropolitan/Micropolitan Statistical Area'] == 'Metropolitan Statistical Area']
C['cty'] = C['FIPS State Code'] + C['FIPS County Code']
def puma_map(f):
    T = pd.read_csv(G / f, dtype=str, encoding='utf-8-sig')
    T['cty'] = T.STATEFP + T.COUNTYFP; T['puma'] = T.STATEFP + '_' + T.PUMA5CE
    T = T.merge(C[['cty', 'CBSA Code', 'CBSA Title']], on='cty', how='left')
    T['area'] = np.where(T['CBSA Code'].notna(), 'M' + T['CBSA Code'].fillna(''), 'N' + T.STATEFP)
    T['title'] = np.where(T['CBSA Code'].notna(), T['CBSA Title'].fillna(''), 'non-metro ' + T.STATEFP)
    cnt = T.groupby(['puma', 'area', 'title']).size().reset_index(name='n').sort_values('n', ascending=False)
    P = cnt.drop_duplicates('puma').set_index('puma'); P['share'] = P.n / T.groupby('puma').size().reindex(P.index)
    return P
P10 = puma_map('2010_Census_Tract_to_2010_PUMA.txt'); P20 = puma_map('2020_Census_Tract_to_2020_PUMA.txt')
TITLE = pd.concat([P10.set_index('area').title, P20.set_index('area').title]); TITLE = TITLE[~TITLE.index.duplicated(keep='last')]
print('PUMA10', len(P10), 'plurality share median', round(P10.share.median(), 3), '| PUMA20', len(P20), round(P20.share.median(), 3), flush=True)

def ybband(y):  # harmonised year-built band from a 4-digit start year
    return pd.cut(y, [0, 1939, 1949, 1959, 1969, 1979, 1989, 1999, 2009, 3000], labels=['a', 'b', 'c', 'd', 'e', 'f', 'g', 'h', 'i']).astype(str)
YBL = {'01': 1939, '02': 1940, '03': 1950, '04': 1960, '05': 1970, '06': 1980, '07': 1990, **{f'{k:02d}': 2000 for k in range(8, 14)},
       **{f'{k:02d}': 2010 for k in range(14, 19)}}
# ---------------- housing, both dates, common format
def util(d, adj):
    z = 0
    for c, thr, mult in [('ELEP', 3, 12), ('GASP', 4, 12), ('WATP', 3, 1), ('FULP', 3, 1)]:
        v = pd.to_numeric(d[c], errors='coerce'); z = z + np.where(v >= thr, v, 0) * mult
    return z * adj
H0 = pd.read_parquet(DD / 'acs_pums_2010_14_housing_extract.parquet')
H0 = H0.rename(columns={'serialno': 'SERIALNO', 'ST': 'STATE'}); H0['puma'] = H0.STATE + '_' + H0.PUMA10.str.zfill(5)
H0['yb'] = ybband(H0.YBL.map(YBL)); H0['date'] = 2013
H1 = pd.read_parquet(DD / 'acs_pums_2020_24_rent_value_extract.parquet')
H1 = H1[H1.SERIALNO.str[:4].isin(['2022', '2023', '2024'])]
H1 = H1.merge(pd.read_parquet(DD / 'acs_pums_2020_24_grntp.parquet')[['SERIALNO', 'GRNTP']], on='SERIALNO', how='left')
H1 = H1.merge(pd.read_parquet(DD / 'acs_pums_2020_24_utilities.parquet'), on='SERIALNO', how='left')
H1['puma'] = H1.STATE + '_' + H1.PUMA; H1['yb'] = ybband(pd.to_numeric(H1.YRBLT, errors='coerce')); H1['date'] = 2023
cols = ['SERIALNO', 'STATE', 'puma', 'date', 'ADJHSG', 'WGTP', 'TEN', 'VALP', 'RNTP', 'GRNTP', 'BDSP', 'RMSP', 'BLD', 'yb', 'ACR', 'MV',
        'ELEP', 'GASP', 'WATP', 'FULP']
H = pd.concat([H0[cols], H1[cols]], ignore_index=True)
for c in ['ADJHSG', 'WGTP', 'TEN', 'VALP', 'RNTP', 'GRNTP', 'BDSP', 'RMSP', 'MV']: H[c] = pd.to_numeric(H[c], errors='coerce')
H['area'] = np.where(H.date == 2013, H.puma.map(P10.area), H.puma.map(P20.area))
H['adj'] = H.ADJHSG / 1e6; H['yr'] = H.SERIALNO.str[:4]
H['bld'] = H.BLD.fillna('na'); H['acr'] = H.ACR.fillna('b'); H['bd'] = H.BDSP.clip(upper=5); H['rm'] = H.RMSP.clip(upper=9)
H = H[~H.bld.isin(['01', '10']) & H.area.notna()].copy()
H['util'] = util(H, H.adj); H['half'] = rng.integers(0, 2, len(H))
def trim(d, c):
    q = d.groupby('yr')[c].transform
    return d[(d[c] >= q(lambda s: s.quantile(0.01))) & (d[c] <= q(lambda s: s.quantile(0.99)))]
Rg = H[(H.TEN == 3) & (H.RNTP > 0) & (H.GRNTP > 0)].copy(); Rg['y'] = np.log(12 * Rg.GRNTP * Rg.adj); Rg = trim(Rg, 'y')
Rc = H[(H.TEN == 3) & (H.RNTP > 0) & H.MV.isin([1, 2])].copy(); Rc['y'] = np.log(12 * Rc.RNTP * Rc.adj); Rc = trim(Rc, 'y')
Ra = H[(H.TEN == 3) & (H.RNTP > 0)].copy(); Ra['y'] = np.log(12 * Ra.RNTP * Ra.adj)
V = H[H.TEN.isin([1, 2]) & (H.VALP > 0)].copy()
V = V[V.VALP < V.groupby(['date', 'STATE']).VALP.transform('max')]
V['y'] = np.log(V.VALP * V.adj); V = trim(V, 'y')
Vd = V.copy(); Vd['y'] = np.log(0.0785 * Vd.VALP * Vd.adj + Vd.util)
print('renters gross', len(Rg), 'recent movers', len(Rc), 'owners', len(V), flush=True)
CT = 'C(bd) + C(rm) + C(bld) + C(yb) + C(acr) + C(yr)'
def fe(d, ct=CT, extra=''):
    m = pf.feols(f'y ~ {ct}{extra} | area', data=d, weights='WGTP'); s = pd.Series(m.fixef()['C(area)']); s.index = s.index.astype(str); return s
def wmedian(d):  # log of the household-weighted median of exp(y) by area
    def one(g):
        o = np.argsort(g.y.values); cw = np.cumsum(g.WGTP.values[o]); return g.y.values[o][np.searchsorted(cw, cw[-1] / 2)]
    return d.groupby('area').apply(one)
IDX = {}
for t in [2013, 2023]:
    s = lambda d: d[d.date == t]
    Pd = pd.concat([s(Rg).assign(own=0), s(Vd).assign(own=1)])
    IDX[t] = pd.DataFrame({'value': fe(s(V)), 'contract': fe(s(Rc)), 'gross': fe(s(Rg)), 'hm_median': wmedian(s(Ra)), 'hm_value': wmedian(s(V)),
                           'diamond': fe(Pd, ct=CT.replace(' + C(acr)', ''), extra=' + own'),
                           'n_rc': s(Rc).groupby('area').size(), 'n_v': s(V).groupby('area').size(), 'hh': s(H).groupby('area').WGTP.sum() / 3})
    for h in [0, 1]:
        IDX[t][f'value_{h}'] = fe(s(V)[s(V).half == h]); IDX[t][f'contract_{h}'] = fe(s(Rc)[s(Rc).half == h])
        IDX[t][f'gross_{h}'] = fe(s(Rg)[s(Rg).half == h])
    print('housing indices', t, len(IDX[t]), flush=True)
# ---------------- wages
def wages(f, t):
    W = pd.read_parquet(DD / f)
    if t == 2013:
        W = W.rename(columns={'serialno': 'SERIALNO', 'ST': 'STATE'}); W['puma'] = W.STATE + '_' + W.PUMA10.str.zfill(5); W['area'] = W.puma.map(P10.area)
        wk = W.WKW.map({'1': 51, '2': 48.5, '3': 43.5, '4': 33})
    else:
        W = W[W.SERIALNO.str[:4].isin(['2022', '2023', '2024'])].copy()
        W['puma'] = W.STATE + '_' + W.PUMA; W['area'] = W.puma.map(P20.area)
        n = pd.to_numeric(W.WKWN, errors='coerce'); W = W[n >= 27].copy(); n = n[n >= 27]
        wk = pd.cut(n, [26, 39, 47, 49, 52], labels=[33, 43.5, 48.5, 51]).astype(float)
    for c in ['ADJINC', 'PWGTP', 'AGEP', 'WAGP', 'WKHP', 'SCHL', 'RAC1P', 'HISP']: W[c] = pd.to_numeric(W[c], errors='coerce')
    W['lw'] = np.log(W.WAGP * W.ADJINC / 1e6 / (W.WKHP * wk))
    lo, hi = W.lw.quantile([0.01, 0.99]); W = W[W.lw.between(lo, hi) & W.area.notna()].copy()
    W['ed'] = pd.cut(W.SCHL, [0, 11, 15, 16, 17, 19, 20, 21, 22, 23, 24], labels=False).astype(str)
    W['a'] = W.AGEP - 40; W['a2'] = W.a ** 2; W['yr'] = W.SERIALNO.str[:4]
    W['hisp'] = (W.HISP > 1).astype(int); W['eng'] = W.ENG.fillna('0'); W['rac'] = W.RAC1P.astype(int).astype(str)
    m = pf.feols('lw ~ C(ed) + a:C(SEX) + a2:C(SEX) + C(SEX) + C(rac) + hisp + C(NATIVITY) + C(eng) + C(yr) | area', data=W, weights='PWGTP')
    w = pd.Series(m.fixef()['C(area)']); w.index = w.index.astype(str)
    out = pd.DataFrame({'w': w, 'w_raw': W.groupby('area').apply(lambda g: np.average(g.lw, weights=g.PWGTP)),
                        'college': W.groupby('area').apply(lambda g: np.average(g.SCHL >= 21, weights=g.PWGTP)),
                        'emp': W.groupby('area').PWGTP.sum() / 3})
    print('wages', t, len(W), flush=True); return out
WG = {2013: wages('acs_pums_2010_14_wage_extract.parquet', 2013), 2023: wages('acs_pums_2020_24_wage_extract.parquet', 2023)}
# ---------------- area panel
A0 = IDX[2013].join(WG[2013]); A1 = IDX[2023].join(WG[2023])
A = A0.add_suffix('_0').join(A1.add_suffix('_1'), how='inner')
A = A[(A.n_rc_0 >= 100) & (A.n_v_0 >= 100) & (A.n_rc_1 >= 100) & (A.n_v_1 >= 100)].dropna().copy()
A['title'] = A.index.map(TITLE); A['state'] = np.where(A.index.str[0] == 'N', A.index.str[1:], 'M')
# state for clustering: most common state of the area's PUMAs (2020)
st = P20.reset_index().assign(st=lambda d: d.puma.str[:2]).groupby('area').st.agg(lambda s: s.mode().iloc[0])
A['state'] = A.index.map(st)
wt = A.emp_0
def dm(x): return x - np.average(x, weights=wt)
IX = ['value', 'contract', 'gross', 'hm_median', 'hm_value', 'diamond']
for v in IX + ['w', 'w_raw']:
    for t in '01': A[f'{v}_{t}'] = dm(A[f'{v}_{t}'])
    A[f'd_{v}'] = A[f'{v}_1'] - A[f'{v}_0']
for v in ['value', 'contract', 'gross']:
    for h in '01':
        A[f'd_{v}_{h}'] = (A[f'{v}_{h}_1'] - np.average(A[f'{v}_{h}_1'], weights=wt)) - (A[f'{v}_{h}_0'] - np.average(A[f'{v}_{h}_0'], weights=wt))
A['d_college'] = A.college_1 - A.college_0; A['d_lemp'] = np.log(A.emp_1 / A.emp_0); A['d_lhh'] = np.log(A.hh_1 / A.hh_0)
A['d_lemp'] = dm(A.d_lemp); A['d_lhh'] = dm(A.d_lhh)
print('areas', len(A), 'MSAs', (A.index.str[0] == 'M').sum(), flush=True)

def W_(x, y, w): xm = np.average(x, weights=w); return np.sum(w * (x - xm) * (y - np.average(y, weights=w))) / np.sum(w * (x - xm) ** 2)
def IV(y, x, z, w):
    xm, ym, zm = (np.average(v, weights=w) for v in (x, y, z)); return np.sum(w * (z - zm) * (y - ym)) / np.sum(w * (z - zm) * (x - xm))
def wsd(x, w): return np.sqrt(np.average((x - np.average(x, weights=w)) ** 2, weights=w))
def wcov(x, y, w): return np.average((x - np.average(x, weights=w)) * (y - np.average(y, weights=w)), weights=w)

def stats(D, w):
    o = {}
    # split-half elasticities in changes and in levels (end date), contract and gross vs value
    for r in ['contract', 'gross']:
        f = IV(D[f'd_{r}_0'].values, D['d_value_0'].values, D['d_value_1'].values, w)
        b = IV(D['d_value_0'].values, D[f'd_{r}_0'].values, D[f'd_{r}_1'].values, w)
        o[f'chg_{r}_beta_f'], o[f'chg_{r}_beta_r'], o[f'chg_{r}_product'] = f, b, f * b
        for t in '01':
            lr = lambda v, h: D[f'{v}_{h}_{t}'].values
            f = IV(lr(r, 0), lr('value', 0), lr('value', 1), w); b = IV(lr('value', 0), lr(r, 0), lr(r, 1), w)
            o[f'lvl{t}_{r}_beta_f'], o[f'lvl{t}_{r}_product'] = f, f * b
    for h in IX:
        d = D[f'd_{h}'].values
        o[f'sd_d_{h}'] = wsd(d, w); o[f'slope_d_{h}_on_d_value'] = W_(D.d_value.values, d, w)
        o[f'sd_lvl0_{h}'] = wsd(D[f'{h}_0'].values, w); o[f'sd_lvl1_{h}'] = wsd(D[f'{h}_1'].values, w)
        # Diamond: housing-cost absorption of wage growth, inverse supply slope (OLS on household growth), college sorting, real wage
        o[f'absorb_{h}'] = W_(D.d_w.values, 0.32 * d, w)
        o[f'supply_slope_{h}'] = W_(D.d_lhh.values, d, w)
        o[f'college_slope_{h}'] = W_(D.d_college.values, d, w)
        o[f'sd_realwage_{h}'] = wsd(D.d_w.values - 0.32 * d, w)
        # Hsieh-Moretti: share of the dispersion of (tax-adjusted) nominal wages accounted for by housing prices, in levels at the
        # end date and in changes; amenity term ln Z = 0.32 ln P - 0.52 ln W (net of a constant)
        for nm, ww, pp in [('lvl1', D.w_1.values, D[f'{h}_1'].values), ('chg', D.d_w.values, d)]:
            o[f'hm_share_{nm}_{h}'] = wcov(0.52 * ww, 0.32 * pp, w) / wcov(0.52 * ww, 0.52 * ww, w)
        o[f'sd_d_amenity_{h}'] = wsd(0.32 * d - 0.52 * D.d_w.values, w)
    o['sd_d_w'] = wsd(D.d_w.values, w)
    return o

est = stats(A, wt.values)
states = A.state.values; us = np.unique(states); si = pd.Series(np.arange(len(us)), index=us).loc[states].values
B = pd.DataFrame([stats(A, wt.values * rng.exponential(size=len(us))[si]) for _ in range(300)])
S = pd.DataFrame({'estimate': pd.Series(est), 'lo': B.quantile(0.025), 'hi': B.quantile(0.975)})
S.index.name = 'statistic'; S.to_csv(O / 'decadal_metro_summary.csv')
# rank agreement of real wage and amenity changes across measures (Diamond / Hsieh-Moretti style)
rk = []
for h in ['contract', 'gross', 'hm_median', 'diamond', 'hm_value']:
    for kind, f in [('real wage change', lambda x: A.d_w - 0.32 * A[f'd_{x}']), ('amenity change', lambda x: 0.32 * A[f'd_{x}'] - 0.52 * A.d_w),
                    ('housing cost change', lambda x: A[f'd_{x}'])]:
        rk.append(dict(kind=kind, measure=h, spearman_vs_value=spearmanr(f(h), f('value')).correlation,
                       spearman_vs_diamond=spearmanr(f(h), f('diamond')).correlation, pearson_vs_value=np.corrcoef(f(h), f('value'))[0, 1]))
RK = pd.DataFrame(rk); RK.to_csv(O / 'decadal_metro_ranks.csv', index=False)
A.reset_index().rename(columns={'index': 'area'}).to_csv(O / 'decadal_metro_areas.csv', index=False)
print(S.round(3).to_string()); print(RK.round(3).to_string(index=False))
big3 = A.title.str.contains('New York-Newark|San Francisco-Oakland|San Jose-Sunnyvale')
for h in IX:
    print(h, 'NY+SF+SJ employment-weighted change relative to mean:', round(np.average(A.loc[big3, f'd_{h}'], weights=wt[big3]), 3))
print('NY+SF+SJ d_w', round(np.average(A.loc[big3, 'd_w'], weights=wt[big3]), 3))
show = A.sort_values('emp_0', ascending=False).head(25)
print(show[['title', 'd_value', 'd_diamond', 'd_contract', 'd_gross', 'd_hm_median', 'd_w', 'd_college']].to_string(float_format=lambda v: f'{v:.3f}'))
