# Albouy-style quality-of-life index for US metros with housing costs measured by rents or by values (2026-11-14).
# Question: how much do metro quality-of-life (QoL) estimates depend on converting owner values to rents at a fixed rate
# (Albouy 2016 REStat; Albouy-Stuart 2020; Diamond 2016 uses 7.85 percent), given that across areas rents rise only
# 0.69-0.75 percent per 1 percent of value (intl/na_area/acs_puma_v2.py)?
# Data: ACS PUMS 2020-2024 5-year (Census, public domain): housing extract (contract rent, value, traits; 2020 PUMAs; 2024
#   dollars), gross rent for renters (intl/us_acs/extract_grntp.py), wage earners from the person file (extract_wages.py).
# Geography: 2020 PUMAs assigned to the 2023 CBSA holding most of their 2020 tracts (Census tract-to-PUMA relationship file,
#   downloaded 2026-11-14; tracts are of roughly equal population). Metropolitan statistical areas only; PUMAs outside an
#   MSA form one non-metro area per state, as in Albouy. Connecticut's 2023 planning regions do not match its 2020 county
#   codes, so CT PUMAs fall into the CT non-metro area (logged).
# Wage index w_j: metro effects in ln hourly wage (WAGP x ADJINC / (usual hours x weeks)), ages 25-55, 30+ hours, 26+ weeks,
#   employees; controls: education (13 groups), age and age squared by sex, race (9), Hispanic, nativity, English ability,
#   survey-year effects (from SERIALNO). Person weights. p1/p99 trim of ln wage.
# Housing indices h_j (metro effects, controls bedrooms, rooms, units in structure, year-built band, lot-size code, survey year;
#   household weights; mobile homes, boats dropped; state value top codes dropped; p1/p99 trims):
#   value:     ln owner value (a fixed conversion rate is a constant and drops out after demeaning);
#   gross:     ln gross rent of cash-paying renters (Albouy's rent concept);
#   contract:  ln contract rent of renters who moved in within 23 months (closest to a market rent);
#   pooled:    renters' ln gross rent stacked with owners' ln(0.0785 x value), owner dummy, common metro effects (Albouy's index).
# QoL_j = s_h h_j - 0.51 w_j, s_h in {0.18, 0.33} (Albouy's housing share and his cost-of-living weight on housing), all
#   indices demeaned with household weights. Reported: slope of each index on the value index, SD ratios, Spearman rank
#   correlations, rank changes, top and bottom 15 metros, selected metros.
# Outputs: intl/us_acs/results/albouy_qol_{metro,summary,top15}.csv. Run: py intl/us_acs/albouy_qol.py
import numpy as np, pandas as pd, pyfixest as pf, warnings
from pathlib import Path
from scipy.stats import spearmanr
warnings.filterwarnings('ignore'); pd.set_option('display.width', 250)
O = Path(__file__).parent / 'results'; DD = Path('D:/Housing Analysis/HOUSING_YIELDS_20261104/data')
# ---------- geography
T = pd.read_csv('D:/Housing Data/boundaries/us_puma_tract_census/2020_Census_Tract_to_2020_PUMA.txt', dtype=str, encoding='utf-8-sig')
C = pd.read_excel('D:/Housing Data/boundaries/us_cbsa_census/raw/list1_2023.xlsx', header=2, dtype=str).dropna(subset=['FIPS County Code'])
C = C[C['Metropolitan/Micropolitan Statistical Area'] == 'Metropolitan Statistical Area']
C['cty'] = C['FIPS State Code'] + C['FIPS County Code']
T['cty'] = T.STATEFP + T.COUNTYFP; T['puma'] = T.STATEFP + '_' + T.PUMA5CE
T = T.merge(C[['cty', 'CBSA Code', 'CBSA Title']], on='cty', how='left')
T['area'] = np.where(T['CBSA Code'].notna(), 'M' + T['CBSA Code'].fillna(''), 'N' + T.STATEFP)
T['title'] = np.where(T['CBSA Code'].notna(), T['CBSA Title'].fillna(''), 'non-metro ' + T.STATEFP)
cnt = T.groupby(['puma', 'area', 'title']).size().reset_index(name='n').sort_values('n', ascending=False)
tot = T.groupby('puma').size()
PA = cnt.drop_duplicates('puma').set_index('puma'); PA['share'] = PA.n / tot.reindex(PA.index)
print('PUMAs', len(PA), 'in MSAs', (PA.area.str[0] == 'M').sum(), 'median plurality share', round(PA.share.median(), 3),
      'CT PUMAs (all to non-metro)', PA.index.str.startswith('09').sum(), flush=True)
amap = PA.area; tmap = PA.title
# ---------- wages
W = pd.read_parquet(DD / 'acs_pums_2020_24_wage_extract.parquet')
for c in ['ADJINC', 'PWGTP', 'AGEP', 'WAGP', 'WKHP', 'WKWN', 'SCHL', 'RAC1P', 'HISP']: W[c] = pd.to_numeric(W[c], errors='coerce')
W['area'] = (W.STATE + '_' + W.PUMA).map(amap)
W['lw'] = np.log(W.WAGP * W.ADJINC / 1e6 / (W.WKHP * W.WKWN))
lo, hi = W.lw.quantile([0.01, 0.99]); W = W[W.lw.between(lo, hi) & W.area.notna()].copy()
W['ed'] = pd.cut(W.SCHL, [0, 11, 15, 16, 17, 19, 20, 21, 22, 23, 24], labels=False).astype(str)
W['a'] = W.AGEP - 40; W['a2'] = W.a ** 2; W['yr'] = W.SERIALNO.str[:4]
W['hisp'] = (W.HISP > 1).astype(int); W['eng'] = W.ENG.fillna('0'); W['rac'] = W.RAC1P.astype(int).astype(str)
mw = pf.feols('lw ~ C(ed) + a:C(SEX) + a2:C(SEX) + C(SEX) + C(rac) + hisp + C(NATIVITY) + C(eng) + C(yr) | area', data=W, weights='PWGTP')
wj = pd.Series(mw.fixef()['C(area)']); wj.index = wj.index.astype(str)
print('wage obs', len(W), 'areas', len(wj), flush=True)
# ---------- housing
X = pd.read_parquet(DD / 'acs_pums_2020_24_rent_value_extract.parquet')
G = pd.read_parquet(DD / 'acs_pums_2020_24_grntp.parquet'); X = X.merge(G[['SERIALNO', 'GRNTP']], on='SERIALNO', how='left')
for c in ['ADJHSG', 'RNTP', 'GRNTP', 'VALP', 'BDSP', 'RMSP', 'MV', 'TEN', 'WGTP']: X[c] = pd.to_numeric(X[c], errors='coerce')
X['adj'] = X.ADJHSG / 1e6; X['yr'] = X.SERIALNO.str[:4]
X['area'] = (X.STATE + '_' + X.PUMA).map(amap)
X['bld'] = X.BLD.fillna('na'); X['acr'] = X.ACR.fillna('b'); X['yb'] = X.YRBLT.fillna('na')
X['bd'] = X.BDSP.clip(upper=5); X['rm'] = X.RMSP.clip(upper=9)
X = X[~X.bld.isin(['01', '10']) & X.area.notna()]
def trim(d, c):
    lo, hi = d.groupby('yr')[c].transform(lambda s: s.quantile(0.01)), d.groupby('yr')[c].transform(lambda s: s.quantile(0.99))
    return d[(d[c] >= lo) & (d[c] <= hi)]
Rg = X[(X.TEN == 3) & (X.RNTP > 0) & (X.GRNTP > 0)].copy(); Rg['y'] = np.log(12 * Rg.GRNTP * Rg.adj); Rg = trim(Rg, 'y')
Rc = X[(X.TEN == 3) & (X.RNTP > 0) & X.MV.isin([1, 2])].copy(); Rc['y'] = np.log(12 * Rc.RNTP * Rc.adj); Rc = trim(Rc, 'y')
V = X[X.TEN.isin([1, 2]) & (X.VALP > 0)].copy(); V = V[V.VALP < V.groupby('STATE').VALP.transform('max')]
V['y'] = np.log(0.0785 * V.VALP * V.adj); V = trim(V, 'y')
CT = 'C(bd) + C(rm) + C(bld) + C(yb) + C(acr) + C(yr)'
def fe(d, extra='', ct=None):
    m = pf.feols(f'y ~ {ct or CT}{extra} | area', data=d, weights='WGTP'); s = pd.Series(m.fixef()['C(area)']); s.index = s.index.astype(str); return s
idx = {'value': fe(V), 'gross': fe(Rg), 'contract': fe(Rc)}
Pd = pd.concat([Rg.assign(own=0), V.assign(own=1)]); idx['pooled'] = fe(Pd, ' + own', ct=CT.replace(' + C(acr)', ''))  # lot-size code is blank for most renters: collinear with own
print('renters (gross)', len(Rg), 'recent-mover renters', len(Rc), 'owners', len(V), flush=True)
A = pd.DataFrame(idx).join(wj.rename('w'), how='inner')
A['hh'] = X.groupby('area').WGTP.sum().reindex(A.index) / 5
A['n_r'] = Rc.groupby('area').size().reindex(A.index); A['n_v'] = V.groupby('area').size().reindex(A.index)
A['title'] = A.index.map(lambda a: tmap[amap == a].iloc[0])
A = A[(A.n_r >= 100) & (A.n_v >= 100)].dropna().copy()
wt = A.hh
for v in ['value', 'gross', 'contract', 'pooled', 'w']: A[v] = A[v] - np.average(A[v], weights=wt)
def wslope(y, x): xm = np.average(x, weights=wt); return np.sum(wt * (x - xm) * (y - np.average(y, weights=wt))) / np.sum(wt * (x - xm) ** 2)
def wsd(x): return np.sqrt(np.average((x - np.average(x, weights=wt)) ** 2, weights=wt))
print(f'areas {len(A)} (MSAs {(A.index.str[0] == "M").sum()})', flush=True)
rows, tops = [], []
for h in ['gross', 'contract', 'pooled']:
    rows.append(dict(kind='index', index=h, slope_on_value=wslope(A[h], A.value), sd=wsd(A[h]), sd_value_over_this=wsd(A.value) / wsd(A[h]),
                     corr_with_value=np.corrcoef(A[h], A.value)[0, 1], areas=len(A)))
rows.append(dict(kind='index', index='wage', slope_on_value=wslope(A.w, A.value), sd=wsd(A.w), areas=len(A)))
for sh in [0.18, 0.33]:
    for h in ['value', 'gross', 'contract', 'pooled']:
        A[f'q_{h}_{sh}'] = sh * A[h] - 0.51 * A.w; A[f'rk_{h}_{sh}'] = A[f'q_{h}_{sh}'].rank(ascending=False)
    for h in ['gross', 'contract', 'pooled']:
        for ref in ['value', 'pooled']:
            if h == ref: continue
            d = (A[f'rk_{ref}_{sh}'] - A[f'rk_{h}_{sh}']).abs()
            t20a = set(A.nsmallest(20, f'rk_{ref}_{sh}').index); t20b = set(A.nsmallest(20, f'rk_{h}_{sh}').index)
            gap = A[f'q_{ref}_{sh}'] - A[f'q_{h}_{sh}']
            rows.append(dict(kind='qol', housing_share=sh, index=h, reference=ref, areas=len(A),
                             spearman=spearmanr(A[f'q_{ref}_{sh}'], A[f'q_{h}_{sh}']).correlation,
                             median_abs_rank_change=d.median(), share_moving_50plus=(d >= 50).mean(), top20_overlap=len(t20a & t20b),
                             sd_q_ref=wsd(A[f'q_{ref}_{sh}']), sd_q_this=wsd(A[f'q_{h}_{sh}']),
                             slope_gap_on_value=wslope(gap, A.value), max_abs_gap=gap.abs().max()))
    for h in ['value', 'pooled', 'contract']:
        t = A.sort_values(f'rk_{h}_{sh}')
        for part, tt in [('top', t.head(15)), ('bottom', t.tail(15))]:
            tops.append(pd.DataFrame({'housing_share': sh, 'index': h, 'part': part, 'rank': tt[f'rk_{h}_{sh}'].values, 'area': tt.title.values,
                                      'q': tt[f'q_{h}_{sh}'].values, 'rank_value': tt[f'rk_value_{sh}'].values,
                                      'rank_pooled': tt[f'rk_pooled_{sh}'].values, 'rank_contract': tt[f'rk_contract_{sh}'].values}))
S = pd.DataFrame(rows); TT = pd.concat(tops)
A.reset_index().rename(columns={'index': 'area'}).to_csv(O / 'albouy_qol_metro.csv', index=False)
S.to_csv(O / 'albouy_qol_summary.csv', index=False); TT.to_csv(O / 'albouy_qol_top15.csv', index=False)
print(S.to_string(index=False, float_format=lambda v: f'{v:.3f}'))
sel = ['San Francisco', 'San Jose', 'Honolulu', 'New York', 'Los Angeles', 'Boston', 'Seattle', 'Miami', 'Denver', 'Chicago',
       'Houston', 'Detroit', 'Cleveland', 'Santa Barbara', 'Naples', 'Austin']
K = A[A.title.str.contains('|'.join(sel))]
print(K[['title', 'value', 'pooled', 'gross', 'contract', 'w', 'q_value_0.33', 'q_pooled_0.33', 'q_contract_0.33',
         'rk_value_0.33', 'rk_pooled_0.33', 'rk_contract_0.33']].sort_values('value', ascending=False).to_string(float_format=lambda v: f'{v:.3f}'))
print(TT[(TT.housing_share == 0.33) & (TT.part == 'top')].to_string(index=False, float_format=lambda v: f'{v:.3f}'))
