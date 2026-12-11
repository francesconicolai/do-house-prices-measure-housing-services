# Compare our Bartik inverse housing supply estimates with Diamond's own, in her functional form (2026-11-14).
# Diamond's estimates (dissertation version of the AER paper: Diamond 2013, Essays in Local Labor Economics, Harvard DASH,
#   ch. 1, Table 1.3 panel B, full model; text p. 55-56): inverse supply elasticity of city j
#   gamma_j = g + g_geo exp(unaval_j) + g_reg exp(WRLURI_j), g = 0.021 (0.082), g_geo = 0.024 (0.008), g_reg = 0.062 (0.010);
#   mean gamma_j 0.17 (SD 0.16), min 0.04, max 1.3. No-spillover model: 0.003, 0.019, 0.063. Robustness (Table 1.5): g_reg
#   0.036-0.080, g_geo 0.016-0.036, g -0.211 to 0.197. Her y is her pooled rent index (renters' gross rents with owners' values
#   at 7.85 percent plus utilities), N = college plus non-college workers, decades 1980-90 and 1990-2000, joint two-step GMM
#   with wage-Bartik instruments (about 3-digit industries) and their interactions. The published AER table was not read
#   (paywalled); the dissertation version may differ from it.
# Ours: same functional form (regressors d ln N, d ln N x exp(unaval), d ln N x exp(WRLURI); instruments B, B x exp(unaval),
#   B x exp(WRLURI)), single-equation 2SLS on the panel from diamond_supply.py (employment Bartik, 13 sectors), by housing
#   series; specs 1980-90, long difference 1980-2000, stacked decades. Implied gamma_j on the 253 areas, compared with Diamond's
#   formula applied to the same areas. Bayesian bootstrap over states (300).
# Output: intl/us_acs/results/diamond_supply_compare.csv. Run: py intl/us_acs/diamond_supply_compare.py
import numpy as np, pandas as pd
from pathlib import Path
O = Path(__file__).parent / 'results'; DD = Path('D:/Housing Analysis/HOUSING_YIELDS_20261104/data')
rng = np.random.default_rng(1306)
P = pd.read_parquet(DD / 'diamond_supply_panel.parquet')
P['eu'] = np.exp(P.unaval); P['er'] = np.exp(P.WRLURI)
SER = ['value', 'diamond', 'contract', 'gross', 'hm_median', 'hm_value']
D_G, D_GEO, D_REG = 0.021, 0.024, 0.062
def partial(M, F, w):
    if F is None: return M
    D = pd.get_dummies(F).values.astype(float); beta = np.linalg.lstsq(D.T @ (D * w[:, None]), D.T @ (M * w[:, None]), rcond=None)[0]
    return M - D @ beta
def tsls(d, y, fe, w):
    x = d.dlnN.values; B = d.B.values
    Xn = np.column_stack([x, x * d.eu, x * d.er]); Z = np.column_stack([B, B * d.eu, B * d.er])
    M = partial(np.column_stack([d[y].values, Xn, Z]), fe, w); yy, Xn, Z = M[:, 0], M[:, 1:4], M[:, 4:7]
    Zw = Z * w[:, None]; Pz = Z @ np.linalg.solve(Z.T @ Zw, Zw.T @ Xn)
    return np.linalg.solve(Pz.T @ (Xn * w[:, None]), Pz.T @ (yy * w))
specs = [('1980-1990', P[P.period == '1980-1990'], None), ('long difference 1980-2000', P[P.period == '1980-2000'], None),
         ('stacked decades', P[P.period != '1980-2000'], 'period')]
base = P[P.period == '1980-1990'].reset_index(drop=True)
gam_d = D_G + D_GEO * base.eu + D_REG * base.er
wE = base.w.values
rows = [dict(spec='Diamond (2013/2016) formula on our 253 areas', series='diamond published', g=D_G, g_geo=D_GEO, g_reg=D_REG,
             mean_gamma=gam_d.mean(), mean_gamma_empw=np.average(gam_d, weights=wE), sd_gamma=gam_d.std(), corr_with_diamond=1.0)]
for lab, d, fe in specs:
    d = d.reset_index(drop=True); w = d.w.values.astype(float); fev = d[fe].values if fe else None
    sts = d.state.values; us = np.unique(sts); si = pd.Series(np.arange(len(us)), index=us).loc[sts].values
    draws = [rng.exponential(size=len(us))[si] for _ in range(300)]
    for h in SER:
        b = tsls(d, f'y_{h}', fev, w)
        # long difference spans two decades; gamma is an elasticity in levels, so no rescaling is needed
        g = b[0] + b[1] * base.eu + b[2] * base.er
        bb = np.array([tsls(d, f'y_{h}', fev, w * dr) for dr in draws])
        gm = np.array([(x[0] + x[1] * base.eu + x[2] * base.er).mean() for x in bb])
        rows.append(dict(spec=lab, series=h, g=b[0], g_lo=np.percentile(bb[:, 0], 2.5), g_hi=np.percentile(bb[:, 0], 97.5),
                         g_geo=b[1], g_geo_lo=np.percentile(bb[:, 1], 2.5), g_geo_hi=np.percentile(bb[:, 1], 97.5),
                         g_reg=b[2], g_reg_lo=np.percentile(bb[:, 2], 2.5), g_reg_hi=np.percentile(bb[:, 2], 97.5),
                         mean_gamma=g.mean(), mean_gamma_lo=np.percentile(gm, 2.5), mean_gamma_hi=np.percentile(gm, 97.5),
                         mean_gamma_empw=np.average(g, weights=wE), sd_gamma=g.std(), corr_with_diamond=np.corrcoef(g, gam_d)[0, 1]))
R = pd.DataFrame(rows); R.to_csv(O / 'diamond_supply_compare.csv', index=False)
pd.set_option('display.width', 250)
print(R[['spec', 'series', 'g', 'g_lo', 'g_hi', 'g_geo', 'g_geo_lo', 'g_geo_hi', 'g_reg', 'g_reg_lo', 'g_reg_hi', 'mean_gamma', 'mean_gamma_lo',
         'mean_gamma_hi', 'sd_gamma', 'corr_with_diamond']].round(3).to_string(index=False))
print('Saiz measures on the 253 areas: mean exp(unaval)', round(base.eu.mean(), 3), 'mean exp(WRLURI)', round(base.er.mean(), 3))
