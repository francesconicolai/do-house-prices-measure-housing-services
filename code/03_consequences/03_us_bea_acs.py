import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
"""The BEA owner premium applied to the US owner-occupied stock, ACS PUMS 2020-2024 (5-year file).

Paper: Section 8.1, third paragraph. Numbers: 4.30 million owner units; the BEA rule imputes 1.322 times hedonic
rental equivalence (1.175 without its floor at one); 1.18 to 1.28 times market rent when market rent rises with value
at 0.73 to 0.40. With the AHS same-unit ratio from 03_us_bea_ahs_pairs.py (1.131), the overstatement 1 - 1/(BEA/R) is
11.6 to 21.6 percent of NIPA owner imputed rent (USD 2,383 bn in 2024), USD 276 to 515 bn, about 0.9 to 1.8 percent
of GDP. That last step is done in 03 (it needs both ratios).

Cleaned copy of intl/us_acs/bea_owner_premium.py, main specification only (rental equivalence by state with PUMA
effects; g = 0.40 and 0.73).
BEA rule (PCE by State methodology, November 2024, paras 3.18-3.23): imputed rent = RE x beta, beta = value / weighted
median owner value in the stratum PUMA x structure type x bedrooms, floored at 1 and capped at 10.
RE: ln(12 x contract rent) of cash renters on bedrooms, rooms, units in structure, year-built band, lot-size code and
survey year with PUMA effects, one regression per state, household weights, Duan smearing.
Market rent R_g = RE x exp(g e), e the owner's log value residual from the same hedonic on owner values, centred within
PUMA (anchor: R and RE have the same weighted mean log within each PUMA).

Input (BUILT): acs_pums_2020_24_rent_value_extract.parquet (Census ACS PUMS public-use file).
Output: output/results/05_bea_acs.csv.
"""
import warnings

import numpy as np
import pandas as pd
import pyfixest as pf

from config import BUILT, RESULTS

warnings.filterwarnings('ignore')
CT = 'C(bd) + C(rm) + C(bld) + C(yb) + C(acr) + C(yr)'

X = pd.read_parquet(BUILT / 'acs_pums_2020_24_rent_value_extract.parquet')
for c in ['ADJHSG', 'RNTP', 'VALP', 'BDSP', 'RMSP', 'TEN', 'WGTP']:
    X[c] = pd.to_numeric(X[c], errors='coerce')
X['adj'] = X.ADJHSG / 1e6
X['yr'] = X.SERIALNO.str[:4]
X['puma'] = X.STATE + '_' + X.PUMA
X['bld'] = X.BLD.fillna('na')
X['acr'] = X.ACR.fillna('b')
X['yb'] = X.YRBLT.fillna('na')
X['bd'] = X.BDSP.clip(upper=5)
X['rm'] = X.RMSP.clip(upper=9)
X = X[~X.bld.isin(['01', '10'])]                              # mobile homes, boats, RVs
R = X[(X.TEN == 3) & (X.RNTP > 0)].copy()
R['y'] = np.log(12 * R.RNTP * R.adj)
V = X[X.TEN.isin([1, 2]) & (X.VALP > 0)].copy()
V = V[V.VALP < V.groupby('STATE').VALP.transform('max')].copy()  # state value top codes
V['V'] = V.VALP * V.adj
V['lv'] = np.log(V.V)
print('renters', len(R), 'owners', len(V), flush=True)


def fit_predict(train, test, ycol):
    """Fitted log values for test units from a hedonic with PUMA effects estimated on train, by state; smearing."""
    out = pd.Series(np.nan, index=test.index)
    smear = pd.Series(np.nan, index=test.index)
    for s in train.STATE.unique():
        tr, te = train[train.STATE == s], test[test.STATE == s].copy()
        m = pf.feols(f'{ycol} ~ {CT} | puma', data=tr, weights='WGTP', fixef_rm='singleton')
        for c in ['bd', 'rm', 'bld', 'yb', 'acr', 'yr']:          # unseen categories -> modal level
            te.loc[~te[c].isin(set(tr[c].unique())), c] = tr[c].mode().iloc[0]
        te = te[te.puma.isin(set(tr.puma))]
        p = pd.Series(np.asarray(m.predict(newdata=te)), index=te.index)
        out.loc[p.index] = p.values
        smear.loc[p.index] = np.mean(np.exp(np.asarray(m.resid())))
    return out, smear


lre, sm = fit_predict(R, V, 'y')
lvhat, _ = fit_predict(V, V, 'lv')
S = V.assign(lre=lre, sm=sm, lvhat=lvhat).dropna(subset=['lre', 'lvhat']).copy()
S['RE'] = np.exp(S.lre) * S.sm
S['e'] = S.lv - S.lvhat
S['e'] = S.e - S.groupby('puma').e.transform(lambda s: np.average(s, weights=S.loc[s.index, 'WGTP']))
S['stratum'] = S.puma + '|' + S.bld + '|' + S.bd.astype(str)


def wmed(g):
    o = np.argsort(g.V.values)
    v, cw = g.V.values[o], np.cumsum(g.WGTP.values[o])
    return v[np.searchsorted(cw, cw[-1] / 2)]


S['med'] = S.stratum.map(S.groupby('stratum').apply(wmed))
S['beta_raw'] = S.V / S.med
S['BEA'] = S.RE * S.beta_raw.clip(lower=1, upper=10)
w = S.WGTP
rows = [dict(item='owner units (unweighted records)', value=len(S)),
        dict(item='share of owners with beta > 1', value=np.average(S.beta_raw > 1, weights=w)),
        dict(item='BEA / RE', value=(S.BEA * w).sum() / (S.RE * w).sum()),
        dict(item='BEA / RE, no floor', value=(S.RE * S.beta_raw.clip(upper=10) * w).sum() / (S.RE * w).sum())]
for g in (0.40, 0.73):
    Rg = S.RE * np.exp(g * S.e)
    rows.append(dict(item=f'BEA / market rent, g = {g:.2f}', value=(S.BEA * w).sum() / (Rg * w).sum()))
T = pd.DataFrame(rows)
T.to_csv(RESULTS / '05_bea_acs.csv', index=False)
print(T.to_string(index=False))
