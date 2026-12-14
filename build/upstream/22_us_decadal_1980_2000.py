# Diamond (2016) and Hsieh-Moretti (2019) objects on the decennial Census, 1980-1990-2000, with housing costs measured by
# rents or by values (2026-11-14). Companion to intl/us_acs/decadal_metro.py (ACS 2013-2023).
# Question: over Diamond's own period, do rent-based and value-based housing-cost changes across metros agree, and how do the
# objects built from them move: Diamond's real college wage gap net of local housing costs, housing absorption of wage growth,
# the inverse supply slope, college sorting; Hsieh-Moretti's housing-cost dispersion, housing's share of nominal wage dispersion,
# implied amenities?
# Data: decennial PUMS 1980 A, 1990 A, 2000 5 percent (extract_decennial.py; Census, public domain). Areas: 2023 MSAs (fixed
#   county definitions) built from 1980 county groups, 1990 and 2000 PUMAs by population plurality; one non-metro area per state.
#   Areas kept if every date has >= 100 recent-mover cash renters and >= 100 single-family owners.
# Housing indices at each date (area effects, household weights; controls units in structure, rooms, bedrooms, building age
#   band; p1/p99 trims by date): value = ln value of owner-occupied one-family houses (detached or attached; the 1980 and 1990
#   value universe); contract = ln contract rent of cash renters who moved in within about 15 months; gross = ln gross rent of all
#   cash renters; diamond = renters' ln gross rent stacked with owners' ln(0.0785 value + yearly utilities), owner dummy (Diamond's
#   index); hm_median = ln median contract rent of cash renters, no controls (Hsieh-Moretti); hm_value = ln median value.
#   Value and contract rent are interval midpoints in 1980 and 1990 (as in IPUMS-based work, including Diamond's).
# Wages: residual ln hourly wage by date and area (ages 25-55, 30+ hours, 27+ weeks, employees), controls education (5), age and
#   age squared by sex, race, Hispanic, foreign born; also separately for college (BA+) and non-college workers.
# Diamond real wage gap: for each date, the employment-weighted mean across areas of (w_skill - 0.32 h) for college minus
#   non-college; the housing part is -0.32 x (mean h faced by college - mean h faced by non-college). Reported change 1980-2000.
# Split-half noise correction as in decadal_metro.py; Bayesian bootstrap over states (300 draws).
# Outputs: intl/us_acs/results/decadal_1980_2000_{summary,ranks,areas}.csv. Run: py intl/us_acs/decadal_1980_2000.py
import numpy as np, pandas as pd, pyfixest as pf, warnings
from pathlib import Path
from scipy.stats import spearmanr
warnings.filterwarnings('ignore'); pd.set_option('display.width', 250)
O = Path(__file__).parent / 'results'; DD = Path('D:/Housing Analysis/HOUSING_YIELDS_20261104/data')
rng = np.random.default_rng(19802000)
YRS = [1980, 1990, 2000]
C = pd.read_excel('D:/Housing Data/boundaries/us_cbsa_census/raw/list1_2023.xlsx', header=2, dtype=str).dropna(subset=['FIPS County Code'])
TITLE = C.drop_duplicates('CBSA Code').set_index('CBSA Code')['CBSA Title']

def load(y):
    xw = pd.read_csv(O / f'decennial_area_xwalk_{y}.csv', dtype={'state': str, 'geo': str})
    xw['state'] = xw.state.str.zfill(2); xw['geo'] = xw.geo.str.zfill(3 if y == 1980 else 5)
    m = xw.set_index(['state', 'geo']).area
    H = pd.read_parquet(DD / f'decennial_housing_{y}.parquet'); W = pd.read_parquet(DD / f'decennial_workers_{y}.parquet')
    for d in (H, W):
        d['area'] = pd.MultiIndex.from_arrays([d.state, d.geo]).map(m)
    H = H[H.area.notna() & (H.wt > 0)].copy(); W = W[W.area.notna() & (W.wt > 0)].copy()
    H['half'] = rng.integers(0, 2, len(H)); H['date'] = y; W['date'] = y
    print(y, 'housing', len(H), 'workers', len(W), 'areas', H.area.nunique(), flush=True)
    return H, W

def trim(d, c):
    lo, hi = d[c].quantile([0.01, 0.99]); return d[(d[c] >= lo) & (d[c] <= hi)]
CT = 'C(units) + C(rooms) + C(bd) + C(ageband)'
def fe(d, ct=CT, extra=''):
    m = pf.feols(f'y ~ {ct}{extra} | area', data=d, weights='wt'); s = pd.Series(m.fixef()['C(area)']); s.index = s.index.astype(str); return s
def wmedian(d):
    def one(g):
        o = np.argsort(g.y.values); cw = np.cumsum(g.wt.values[o]); return g.y.values[o][np.searchsorted(cw, cw[-1] / 2)]
    return d.groupby('area').apply(one)

IDX, WG = {}, {}
for y in YRS:
    H, W = load(y)
    H['units'] = H.units.fillna('o')
    Rg = trim(H[(H.tenure == 'rent') & H.rent_g.notna()].assign(y=lambda d: np.log(12 * d.rent_g)), 'y')
    Rc = trim(H[(H.tenure == 'rent') & H.rent_c.notna() & H.recent].assign(y=lambda d: np.log(12 * d.rent_c)), 'y')
    Ra = H[(H.tenure == 'rent') & H.rent_c.notna()].assign(y=lambda d: np.log(12 * d.rent_c))
    V = trim(H[(H.tenure == 'own') & H.value.notna() & H.units.isin(['d', 'a'])].assign(y=lambda d: np.log(d.value)), 'y')
    Vd = V.assign(y=np.log(0.0785 * V.value + V.util))
    Pd = pd.concat([Rg.assign(own=0), Vd.assign(own=1)])
    I = pd.DataFrame({'value': fe(V), 'contract': fe(Rc), 'gross': fe(Rg), 'hm_median': wmedian(Ra), 'hm_value': wmedian(V),
                      'diamond': fe(Pd, extra=' + own'), 'n_rc': Rc.groupby('area').size(), 'n_v': V.groupby('area').size(),
                      'hh': H.groupby('area').wt.sum()})
    for h in [0, 1]:
        I[f'value_{h}'] = fe(V[V.half == h]); I[f'contract_{h}'] = fe(Rc[Rc.half == h]); I[f'gross_{h}'] = fe(Rg[Rg.half == h])
    IDX[y] = I
    W = W[W.lw.between(*W.lw.quantile([0.01, 0.99]))].copy()
    W['a'] = W.age - 40; W['a2'] = W.a ** 2; W['col'] = (W.educ >= 3).astype(int)
    f = 'lw ~ C(educ) + a:C(female) + a2:C(female) + C(female) + C(race) + hisp + foreign | area'
    m = pf.feols(f, data=W, weights='wt'); w = pd.Series(m.fixef()['C(area)']); w.index = w.index.astype(str)
    out = {'w': w, 'college': W.groupby('area').apply(lambda g: np.average(g.col, weights=g.wt)), 'emp': W.groupby('area').wt.sum(),
           'emp_col': W[W.col == 1].groupby('area').wt.sum(), 'emp_non': W[W.col == 0].groupby('area').wt.sum()}
    for k, sub in [('w_col', W[W.col == 1]), ('w_non', W[W.col == 0])]:
        mm = pf.feols(f.replace('C(educ)', 'C(educ)' if k == 'w_col' else 'C(educ)'), data=sub, weights='wt')
        s = pd.Series(mm.fixef()['C(area)']); s.index = s.index.astype(str); out[k] = s
    # national college premium (same controls, no area effects) for the nominal gap
    out_prem = pf.feols('lw ~ col + a:C(female) + a2:C(female) + C(female) + C(race) + hisp + foreign', data=W, weights='wt').coef()['col']
    WG[y] = (pd.DataFrame(out), out_prem); print(y, 'national college premium', round(out_prem, 3), flush=True)

# ---------------- panel
A = None
for y in YRS:
    t = IDX[y].join(WG[y][0]).add_suffix(f'_{y}')
    A = t if A is None else A.join(t, how='inner')
for y in YRS: A = A[(A[f'n_rc_{y}'] >= 100) & (A[f'n_v_{y}'] >= 100)]
A = A.dropna(subset=[c for c in A.columns if not c.startswith(('w_col', 'w_non', 'emp_col', 'emp_non'))]).copy()
A['title'] = [TITLE.get(a[1:], 'non-metro ' + a[1:]) if a[0] == 'M' else 'non-metro ' + a[1:] for a in A.index]
# cluster: state of the area (first state in the CBSA title's state list is not reliable; use the modal state of its PUMAs in 2000)
xw = pd.read_csv(O / 'decennial_area_xwalk_2000.csv', dtype={'state': str}); st = xw.groupby('area').state.agg(lambda s: s.mode().iloc[0])
A['state'] = A.index.map(st).fillna('00')
wt = A.emp_1980
def dm(x): return x - np.average(x, weights=wt)
IX = ['value', 'contract', 'gross', 'hm_median', 'hm_value', 'diamond']
for y in YRS:
    for v in IX + ['w']: A[f'{v}_{y}'] = dm(A[f'{v}_{y}'])
    for v in ['value', 'contract', 'gross']:
        for h in '01': A[f'{v}_{h}_{y}'] = dm(A[f'{v}_{h}_{y}'])
PER = [(1980, 2000), (1980, 1990), (1990, 2000)]
for a, b in PER:
    for v in IX + ['w']: A[f'd{a}{b}_{v}'] = A[f'{v}_{b}'] - A[f'{v}_{a}']
    for v in ['value', 'contract', 'gross']:
        for h in '01': A[f'd{a}{b}_{v}_{h}'] = A[f'{v}_{h}_{b}'] - A[f'{v}_{h}_{a}']
    A[f'd{a}{b}_college'] = A[f'college_{b}'] - A[f'college_{a}']; A[f'd{a}{b}_lemp'] = dm(np.log(A[f'emp_{b}'] / A[f'emp_{a}']))
    A[f'd{a}{b}_lhh'] = dm(np.log(A[f'hh_{b}'] / A[f'hh_{a}']))
print('areas', len(A), 'MSAs', (A.index.str[0] == 'M').sum(), flush=True)

def W_(x, y, w): xm = np.average(x, weights=w); return np.sum(w * (x - xm) * (y - np.average(y, weights=w))) / np.sum(w * (x - xm) ** 2)
def IV(y, x, z, w):
    xm, ym, zm = (np.average(v, weights=w) for v in (x, y, z)); return np.sum(w * (z - zm) * (y - ym)) / np.sum(w * (z - zm) * (x - xm))
def wsd(x, w): return np.sqrt(np.average((x - np.average(x, weights=w)) ** 2, weights=w))
def wcov(x, y, w): return np.average((x - np.average(x, weights=w)) * (y - np.average(y, weights=w)), weights=w)

def diamond_gap(D, h, y, w0):
    """Housing part of the college minus non-college real wage gap at date y: -0.32 x (mean h faced by college - non-college)."""
    ec, en = D[f'emp_col_{y}'].fillna(0).values * w0, D[f'emp_non_{y}'].fillna(0).values * w0
    hh = D[f'{h}_{y}'].values
    return -0.32 * (np.sum(ec * hh) / ec.sum() - np.sum(en * hh) / en.sum())

def stats(D, w):
    o = {}; r = w / wt.values  # bootstrap reweighting factor (1 at the point estimate)
    for a, b in PER:
        p = f'd{a}{b}'
        for rr in ['contract', 'gross']:
            f_ = IV(D[f'{p}_{rr}_0'].values, D[f'{p}_value_0'].values, D[f'{p}_value_1'].values, w)
            b_ = IV(D[f'{p}_value_0'].values, D[f'{p}_{rr}_0'].values, D[f'{p}_{rr}_1'].values, w)
            o[f'{p}_{rr}_beta_f'], o[f'{p}_{rr}_beta_r'], o[f'{p}_{rr}_product'] = f_, b_, f_ * b_
        if (a, b) != (1980, 2000): continue
        for h in IX:
            d = D[f'{p}_{h}'].values
            o[f'sd_d_{h}'] = wsd(d, w); o[f'slope_d_{h}_on_d_value'] = W_(D[f'{p}_value'].values, d, w)
            o[f'absorb_{h}'] = W_(D[f'{p}_w'].values, 0.32 * d, w)
            o[f'supply_slope_{h}'] = W_(D[f'{p}_lhh'].values, d, w)
            o[f'college_slope_{h}'] = W_(D[f'{p}_college'].values, d, w)
            o[f'sd_realwage_{h}'] = wsd(D[f'{p}_w'].values - 0.32 * d, w)
            o[f'hm_share_chg_{h}'] = wcov(0.52 * D[f'{p}_w'].values, 0.32 * d, w) / wcov(0.52 * D[f'{p}_w'].values, 0.52 * D[f'{p}_w'].values, w)
            o[f'sd_d_amenity_{h}'] = wsd(0.32 * d - 0.52 * D[f'{p}_w'].values, w)
            o[f'diamond_gap_housing_change_{h}'] = diamond_gap(D, h, 2000, r) - diamond_gap(D, h, 1980, r)
            for y in YRS:
                o[f'sd_lvl{y}_{h}'] = wsd(D[f'{h}_{y}'].values, w)
                o[f'hm_share_lvl{y}_{h}'] = wcov(0.52 * D[f'w_{y}'].values, 0.32 * D[f'{h}_{y}'].values, w) / wcov(0.52 * D[f'w_{y}'].values, 0.52 * D[f'w_{y}'].values, w)
    for y in YRS:
        for rr in ['contract', 'gross']:
            f_ = IV(D[f'{rr}_0_{y}'].values, D[f'value_0_{y}'].values, D[f'value_1_{y}'].values, w)
            b_ = IV(D[f'value_0_{y}'].values, D[f'{rr}_0_{y}'].values, D[f'{rr}_1_{y}'].values, w)
            o[f'lvl{y}_{rr}_beta_f'], o[f'lvl{y}_{rr}_product'] = f_, f_ * b_
    o['sd_d_w'] = wsd(D.d19802000_w.values, w)
    return o

est = stats(A, wt.values)
states = A.state.values; us = np.unique(states); si = pd.Series(np.arange(len(us)), index=us).loc[states].values
B = pd.DataFrame([stats(A, wt.values * rng.exponential(size=len(us))[si]) for _ in range(300)])
S = pd.DataFrame({'estimate': pd.Series(est), 'lo': B.quantile(0.025), 'hi': B.quantile(0.975)}); S.index.name = 'statistic'
S.loc['national_college_premium_1980', 'estimate'] = WG[1980][1]; S.loc['national_college_premium_2000', 'estimate'] = WG[2000][1]
S.to_csv(O / 'decadal_1980_2000_summary.csv')
rk = []
for h in ['contract', 'gross', 'hm_median', 'diamond', 'hm_value']:
    for kind, fn in [('real wage change', lambda x: A.d19802000_w - 0.32 * A[f'd19802000_{x}']),
                     ('amenity change', lambda x: 0.32 * A[f'd19802000_{x}'] - 0.52 * A.d19802000_w),
                     ('housing cost change', lambda x: A[f'd19802000_{x}'])]:
        rk.append(dict(kind=kind, measure=h, spearman_vs_value=spearmanr(fn(h), fn('value')).correlation,
                       spearman_vs_diamond=spearmanr(fn(h), fn('diamond')).correlation, spearman_vs_contract=spearmanr(fn(h), fn('contract')).correlation))
RK = pd.DataFrame(rk); RK.to_csv(O / 'decadal_1980_2000_ranks.csv', index=False)
A.reset_index().rename(columns={'index': 'area'}).to_csv(O / 'decadal_1980_2000_areas.csv', index=False)
print(S.round(3).to_string()); print(RK.round(3).to_string(index=False))
big3 = A.title.str.contains('New York-Newark|San Francisco-Oakland|San Jose-Sunnyvale')
for h in IX: print(h, 'NY+SF+SJ change 1980-2000 rel. to mean', round(np.average(A.loc[big3, f'd19802000_{h}'], weights=wt[big3]), 3))
print(A.sort_values('emp_1980', ascending=False).head(25)[['title', 'd19802000_value', 'd19802000_diamond', 'd19802000_contract', 'd19802000_gross',
      'd19802000_hm_median', 'd19802000_w', 'd19802000_college']].to_string(float_format=lambda v: f'{v:.3f}'))
