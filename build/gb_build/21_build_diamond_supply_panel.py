# Diamond (2016)-style inverse housing supply with Bartik instruments, housing costs measured by rents or by values (2026-11-14).
# Equation (Diamond 2016, as summarised in her 2022 NBER slides): d ln r_jt = a_t + (g0 + g1 unaval_j + g2 WRLURI_j) d ln N_jt + e_jt,
#   with d ln N instrumented by a Bartik labour-demand shock B_jt and its interactions with unaval and WRLURI.
# Here: decades 1980-90 and 1990-2000 stacked with decade effects (main), plus each decade and the 1980-2000 long difference.
#   y: change in a metro housing-cost index (value, Diamond pooled, recent-mover contract rent, gross rent, Hsieh-Moretti
#      median rent, median value), from intl/us_acs/decadal_1980_2000.py (areas file; indices demeaned each year).
#   N: employed civilians aged 16+ (decennial PUMS; extract_industry.py). B: sum over 13 sectors of the area's base-year sector
#      share times national sector employment growth excluding the area (leave-one-out).
#   unaval (share of land within 50 km unavailable) and WRLURI from Saiz (2010), MIT Urban Economics Lab file (269 MSAs/NECMAs,
#      1999 definitions), mapped to 2023 MSAs: counties carry their 1999 MSA/PMSA code in the 2000 PUMEQ5 files; New England
#      NECMAs are matched by principal-city name; area values are 2000-population-weighted means; areas kept if Saiz covers >= 50
#      percent of their 2000 population. unaval and WRLURI are standardised (mean 0, SD 1 across kept areas, employment weights).
# Weights: area employment in 1980. Inference: Bayesian bootstrap over states (300 draws); first-stage partial F per endogenous
#   regressor (conventional). Robustness: Census-division x decade effects; households instead of employment for N.
# Outputs: intl/us_acs/results/diamond_supply.csv. Run: py intl/us_acs/diamond_supply.py
import re, zipfile, numpy as np, pandas as pd
from pathlib import Path
O = Path(__file__).parent / 'results'; DD = Path('D:/Housing Analysis/HOUSING_YIELDS_20261104/data')
RAW = Path('D:/Housing Data/us_census_decennial_pums/raw')
rng = np.random.default_rng(2016)
# ---------------- Saiz -> 2023 MSA
S = pd.read_stata('D:/Housing Data/us_saiz_supply/raw/saiz_supply.dta'); S['code'] = S.msanecma.astype(int).astype(str).str.zfill(4)
C = pd.read_excel('D:/Housing Data/boundaries/us_cbsa_census/raw/list1_2023.xlsx', header=2, dtype=str).dropna(subset=['FIPS County Code'])
C = C[C['Metropolitan/Micropolitan Statistical Area'] == 'Metropolitan Statistical Area']; C['cty'] = C['FIPS State Code'] + C['FIPS County Code']
c2a = dict(zip(C.cty, 'M' + C['CBSA Code']))
rows = []
for d in sorted((RAW / '2000_5pct').iterdir()):
    if not d.is_dir(): continue
    with zipfile.ZipFile(d / f'all_{d.name}.zip') as z:
        n = [x for x in z.namelist() if x.upper().startswith('PUMEQ5')][0]
        for line in z.open(n).read().decode('latin-1').splitlines():
            if line[:4].strip() == '781' and len(line) > 62:
                J, K, L = line[45:49].strip(), line[50:54].strip(), line[54:63].strip()
                rows.append((line[5:7] + line[20:23], K if K else J, int(L) if L.isdigit() else 0))
X = pd.DataFrame(rows, columns=['cty', 'msa99', 'pop'])
X['cty'] = X.cty.replace({'12025': '12086'}); X['area'] = X.cty.map(c2a)
X = X[X.area.notna()]
X = X.merge(S[['code', 'unaval', 'WRLURI']], left_on='msa99', right_on='code', how='left')
# New England NECMAs (codes ending in 3 in Saiz): match by first principal city to 2023 CBSA titles
NE = S[S.msaname.str.contains('NECMA')].copy(); NE['city'] = NE.msaname.str.split(r'[-,]').str[0].str.strip()
T = C.drop_duplicates('CBSA Code'); T['city'] = T['CBSA Title'].str.split(r'[-,]').str[0].str.strip()
nem = NE.merge(T[['city', 'CBSA Code']], on='city', how='inner'); nem['area'] = 'M' + nem['CBSA Code']
print('NECMA rows', len(NE), 'matched by city', len(nem), flush=True)
A0 = X.assign(cov=X.unaval.notna() * X['pop'], u=X.unaval.fillna(0) * X['pop'], w=X.WRLURI.fillna(0) * X['pop']).groupby('area')[['pop', 'cov', 'u', 'w']].sum()
A0['unaval'] = A0.u / A0['cov'].replace(0, np.nan); A0['WRLURI'] = A0.w / A0['cov'].replace(0, np.nan); A0['coverage'] = A0['cov'] / A0['pop']
for _, r in nem.iterrows():  # NECMA areas: override with the NECMA values, full coverage
    A0.loc[r.area, ['unaval', 'WRLURI', 'coverage']] = [r.unaval, r.WRLURI, 1.0]
SA = A0[A0.coverage >= 0.5][['unaval', 'WRLURI', 'coverage']]
print('2023 MSAs with Saiz measures', len(SA), flush=True)
# ---------------- Bartik
def load_ind(y):
    D = pd.read_parquet(DD / f'decennial_industry_{y}.parquet')
    xw = pd.read_csv(O / f'decennial_area_xwalk_{y}.csv', dtype={'state': str, 'geo': str})
    xw['state'] = xw.state.str.zfill(2); xw['geo'] = xw.geo.str.zfill(3 if y == 1980 else 5)
    D = D.merge(xw[['state', 'geo', 'area']], on=['state', 'geo'], how='inner')
    return D.groupby(['area', 'sector'])[['emp', 'emp_col']].sum()
IND = {y: load_ind(y) for y in (1980, 1990, 2000)}
def bartik(t0, t1):
    e0 = IND[t0].emp.unstack(fill_value=0); e1 = IND[t1].emp.unstack(fill_value=0)
    idx = e0.index.intersection(e1.index); e0, e1 = e0.loc[idx], e1.loc[idx]
    n0, n1 = e0.sum(), e1.sum()
    g = np.log((n1 - e1) / (n0 - e0))  # leave-one-out national sector growth, area x sector
    sh = e0.div(e0.sum(axis=1), axis=0)
    return pd.DataFrame({'B': (sh * g).sum(axis=1), 'dlnN': np.log(e1.sum(axis=1) / e0.sum(axis=1)), 'emp0': e0.sum(axis=1)})
# ---------------- panel
A = pd.read_csv(O / 'decadal_1980_2000_areas.csv').set_index('area')
SER = ['value', 'diamond', 'contract', 'gross', 'hm_median', 'hm_value']
st = A.state.astype(str).str.zfill(2)
DIV = {s: d for d, ss in {1: '09 23 25 33 44 50', 2: '34 36 42', 3: '17 18 26 39 55', 4: '19 20 27 29 31 38 46', 5: '10 11 12 13 24 37 45 51 54',
                          6: '01 21 28 47', 7: '05 22 40 48', 8: '04 08 16 30 32 35 49 56', 9: '02 06 15 41 53'}.items() for s in ss.split()}
P = []
for t0, t1 in [(1980, 1990), (1990, 2000), (1980, 2000)]:
    b = bartik(t0, t1)
    d = pd.DataFrame({f'y_{h}': A[f'd{t0}{t1}_{h}'] for h in SER}).join(b, how='inner')
    d['dlnHH'] = np.log(A[f'hh_{t1}'] / A[f'hh_{t0}'])
    d['period'] = f'{t0}-{t1}'; d['state'] = st; d['div'] = st.map(DIV).astype(str); d['w'] = A.emp_1980
    P.append(d.join(SA, how='inner'))
P = pd.concat(P).reset_index().rename(columns={'index': 'area'})
for v in ['unaval', 'WRLURI']:
    m0 = P[P.period == '1980-1990']; mu = np.average(m0[v], weights=m0.w); sd = np.sqrt(np.average((m0[v] - mu) ** 2, weights=m0.w))
    P[v + '_z'] = (P[v] - mu) / sd
print('panel rows', P.groupby('period').size().to_dict(), flush=True)
P.to_parquet(DD / 'diamond_supply_panel.parquet')

def partial(M, F, w):  # residualise columns of M on fixed-effect dummies F (weighted)
    if F is None: return M
    D = pd.get_dummies(F).values.astype(float); Wd = D * w[:, None]
    beta = np.linalg.lstsq(D.T @ Wd, D.T @ (M * w[:, None]), rcond=None)[0]
    return M - D @ beta
def tsls(d, ycol, ncol, fe, w):
    x = d[ncol].values; B = d.B.values; u, r = d.unaval_z.values, d.WRLURI_z.values
    Xn = np.column_stack([x, x * u, x * r]); Z = np.column_stack([B, B * u, B * r]); y = d[ycol].values
    Y = partial(np.column_stack([y, Xn, Z]), fe, w); y, Xn, Z = Y[:, 0], Y[:, 1:4], Y[:, 4:7]
    W = np.diag(w) if len(w) < 0 else None
    Zw = Z * w[:, None]; Pz = Z @ np.linalg.solve(Z.T @ Zw, Zw.T @ Xn)
    b = np.linalg.solve(Pz.T @ (Xn * w[:, None]), Pz.T @ (y * w))
    F = []
    for k in range(3):  # conventional first-stage F of each endogenous regressor on the three instruments
        pi = np.linalg.lstsq(Z * np.sqrt(w)[:, None], Xn[:, k] * np.sqrt(w), rcond=None)[0]; res = Xn[:, k] - Z @ pi
        rss1 = np.sum(w * res ** 2); rss0 = np.sum(w * Xn[:, k] ** 2); F.append(((rss0 - rss1) / 3) / (rss1 / (len(y) - 6)))
    return b, F

def run(d, ncol, fe_kind):
    out = {}
    w = d.w.values.astype(float)
    fe = d.period.values if fe_kind == 'decade' else (d.period + '_' + d['div']).values if fe_kind == 'division x decade' else None
    for h in SER:
        b, F = tsls(d, f'y_{h}', ncol, fe, w)
        out[h] = b; out[h + '_F'] = F
    return out

res = []
specs = [('stacked 1980-90 and 1990-2000', P[P.period != '1980-2000'], 'dlnN', 'decade'),
         ('stacked, division x decade effects', P[P.period != '1980-2000'], 'dlnN', 'division x decade'),
         ('stacked, households as N', P[P.period != '1980-2000'], 'dlnHH', 'decade'),
         ('1980-1990 only', P[P.period == '1980-1990'], 'dlnN', None),
         ('1990-2000 only', P[P.period == '1990-2000'], 'dlnN', None),
         ('long difference 1980-2000', P[P.period == '1980-2000'], 'dlnN', None)]
for lab, d, ncol, fe_kind in specs:
    d = d.reset_index(drop=True); est = run(d, ncol, fe_kind)
    sts = d.state.values; us = np.unique(sts); si = pd.Series(np.arange(len(us)), index=us).loc[sts].values
    boots = []
    for _ in range(300):
        dd = d.copy(); dd['w'] = d.w.values * rng.exponential(size=len(us))[si]
        try: boots.append(run(dd, ncol, fe_kind))
        except np.linalg.LinAlgError: pass
    for h in SER:
        bb = np.array([x[h] for x in boots]); dv = np.array([x[h] - x['contract'] for x in boots])
        for k, nm in enumerate(['g0 (at mean land, mean regulation)', 'g1 x unaval (per SD)', 'g2 x WRLURI (per SD)']):
            res.append(dict(spec=lab, series=h, term=nm, estimate=est[h][k], lo=np.percentile(bb[:, k], 2.5), hi=np.percentile(bb[:, k], 97.5),
                            diff_vs_contract=est[h][k] - est['contract'][k], diff_lo=np.percentile(dv[:, k], 2.5), diff_hi=np.percentile(dv[:, k], 97.5),
                            first_stage_F=est[h + '_F'][k], n_obs=len(d), n_areas=d.area.nunique()))
R = pd.DataFrame(res); R.to_csv(O / 'diamond_supply.csv', index=False)
pd.set_option('display.width', 250)
print(R.round(3).to_string(index=False))
# implied inverse supply elasticity for selected metros (main spec): g0 + g1 z_unaval + g2 z_WRLURI
m = R[R.spec == 'stacked 1980-90 and 1990-2000'].pivot(index='series', columns='term', values='estimate')
sel = P[P.period == '1980-1990'].set_index('area')
TT = pd.read_excel('D:/Housing Data/boundaries/us_cbsa_census/raw/list1_2023.xlsx', header=2, dtype=str).drop_duplicates('CBSA Code').set_index('CBSA Code')['CBSA Title']
names = {a: TT.get(a[1:], a) for a in sel.index}
for a in sel.index:
    if re.search(r'San Francisco-Oakland|San Jose|New York-Newark|Los Angeles|Houston|Atlanta|Boston-Cambridge|Detroit|Dallas', names[a]):
        z = sel.loc[a]; print(names[a], {h: round(m.loc[h].iloc[0] + m.loc[h].iloc[1] * z.unaval_z + m.loc[h].iloc[2] * z.WRLURI_z, 3) for h in SER})
