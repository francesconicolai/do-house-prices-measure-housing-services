# The BEA owner premium applied to the US owner-occupied stock, ACS PUMS 2020-2024 5-year (2026-11-14).
# Question: how much does BEA's owner premium raise owners' imputed rent above (a) hedonic rental equivalence and
# (b) a market-rent benchmark in which rent rises with a home's own value at the same-home elasticity?
# BEA rule (SCB May 2021; PCE by State methodology, Nov 2024, paras 3.18-3.23; as recorded in
# literature/top_lit_audit_20261113/REPORT.md section 6.1): imputed rent = rental equivalence (RE, hedonic from ACS tenant
# rents, by PUMA) x beta, beta = value / median owner value in the stratum PUMA x structure type x bedrooms, beta floored at
# 1 and capped at 10. Summed unit by unit.
# Data: D:/Housing Analysis/HOUSING_YIELDS_20261104/data/acs_pums_2020_24_rent_value_extract.parquet (Census public-use file),
#   2020 PUMAs, 2024 dollars (ADJHSG), household weights WGTP. Mobile homes, boats, RVs dropped; state value top codes dropped.
# RE: ln(12 x contract rent) of all cash-paying renters regressed on bedrooms, rooms, units in structure, year-built band,
#   lot-size code, survey year, with PUMA fixed effects; one regression per state (main) or one national regression (check).
#   Predicted for every owner unit (exp of the fitted log, smearing factor = weighted mean of exp(residual) per state).
# Market-rent benchmark R: RE x exp(g x e), e = the owner's log value residual from the same hedonic regression on owner values
#   with PUMA effects (by state); g = same-home rent-value elasticity: 0.40 (US AHS same unit, 0.36-0.46), 0.45 (GB within
#   sector), 0.60 (between), 0.73 (across areas, upper bound). Anchor A: R is normalised so that its weighted mean log equals
#   RE's within each PUMA (RE gets the geometric-mean owner right; in GB R/RE = 1.009). The anchor is an assumption; the AHS
#   same-unit check in intl/us_ahs/15_bea_benchmark.py measures it.
# Owners' valuation benchmark W: RE x exp(e), i.e. g = 1, same anchor.
# Outputs: intl/us_acs/results/bea_owner_premium.csv (national), _state.csv, _quintile.csv. Run: py intl/us_acs/bea_owner_premium.py
import numpy as np, pandas as pd, pyfixest as pf, warnings
from pathlib import Path
warnings.filterwarnings('ignore'); pd.set_option('display.width', 250)
O = Path(__file__).parent / 'results'
X = pd.read_parquet('D:/Housing Analysis/HOUSING_YIELDS_20261104/data/acs_pums_2020_24_rent_value_extract.parquet')
for c in ['ADJHSG', 'RNTP', 'VALP', 'BDSP', 'RMSP', 'MV', 'TEN', 'WGTP']: X[c] = pd.to_numeric(X[c], errors='coerce')
X['adj'] = X.ADJHSG / 1e6; X['yr'] = X.SERIALNO.str[:4]
X['puma'] = X.STATE + '_' + X.PUMA; X['bld'] = X.BLD.fillna('na'); X['acr'] = X.ACR.fillna('b'); X['yb'] = X.YRBLT.fillna('na')
X['bd'] = X.BDSP.clip(upper=5); X['rm'] = X.RMSP.clip(upper=9)
X = X[~X.bld.isin(['01', '10'])]
R = X[(X.TEN == 3) & (X.RNTP > 0)].copy(); R['y'] = np.log(12 * R.RNTP * R.adj)
V = X[X.TEN.isin([1, 2]) & (X.VALP > 0)].copy()
V = V[V.VALP < V.groupby('STATE').VALP.transform('max')].copy()
V['V'] = V.VALP * V.adj; V['lv'] = np.log(V.V)
print('renters', len(R), 'owners', len(V), flush=True)
CT = 'C(bd) + C(rm) + C(bld) + C(yb) + C(acr) + C(yr)'

def fit_predict(train, test, ycol, by_state):
    """Fitted log values for test units from a hedonic regression with PUMA effects estimated on train; smearing factor."""
    out = pd.Series(np.nan, index=test.index); smear = pd.Series(np.nan, index=test.index)
    groups = train.STATE.unique() if by_state else [None]
    for s in groups:
        tr = train if s is None else train[train.STATE == s]
        te = test if s is None else test[test.STATE == s]
        m = pf.feols(f'{ycol} ~ {CT} | puma', data=tr, weights='WGTP', fixef_rm='singleton')
        te2 = te.copy()
        # unseen categories: map to the modal level so predict() does not fail
        for c in ['bd', 'rm', 'bld', 'yb', 'acr', 'yr']:
            seen = set(tr[c].unique()); te2.loc[~te2[c].isin(seen), c] = tr[c].mode().iloc[0]
        te2 = te2[te2.puma.isin(set(tr.puma))]
        p = pd.Series(np.asarray(m.predict(newdata=te2)), index=te2.index)
        sm = np.mean(np.exp(np.asarray(m.resid())))  # Duan smearing, unweighted
        out.loc[p.index] = p.values; smear.loc[p.index] = sm
    return out, smear

rows = []
for by_state, lab in [(True, 'RE by state, PUMA effects'), (False, 'RE national, PUMA effects')]:
    lre, sm = fit_predict(R, V, 'y', by_state)
    lvhat, _ = fit_predict(V, V, 'lv', by_state)
    S = V.assign(lre=lre, sm=sm, lvhat=lvhat).dropna(subset=['lre', 'lvhat']).copy()
    S['RE'] = np.exp(S.lre) * S.sm
    S['e'] = S.lv - S.lvhat
    S['e'] = S.e - S.groupby('puma').e.transform(lambda s: np.average(s, weights=S.loc[s.index, 'WGTP']))  # anchor A
    # BEA stratum and beta (weighted median value in stratum)
    S['stratum'] = S.puma + '|' + S.bld + '|' + S.bd.astype(str)
    def wmed(g):
        o = np.argsort(g.V.values); v = g.V.values[o]; cw = np.cumsum(g.WGTP.values[o]); return v[np.searchsorted(cw, cw[-1] / 2)]
    med = S.groupby('stratum').apply(wmed); S['med'] = S.stratum.map(med)
    S['beta_raw'] = S.V / S.med; S['beta'] = S.beta_raw.clip(lower=1, upper=10)
    S['BEA'] = S.RE * S.beta
    S['nstrat'] = S.groupby('stratum').stratum.transform('size')
    w = S.WGTP
    base = dict(spec=lab, owners=len(S), share_beta_gt1=np.average(S.beta > 1, weights=w),
                BEA_over_RE=(S.BEA * w).sum() / (S.RE * w).sum(),
                BEA_over_RE_no_floor=(S.RE * S.beta_raw.clip(upper=10) * w).sum() / (S.RE * w).sum(),
                BEA_over_RE_strata_n20=((S.BEA * w)[S.nstrat >= 20].sum() / (S.RE * w)[S.nstrat >= 20].sum()),
                sd_e=np.sqrt(np.average(S.e ** 2, weights=w)), RE_total_bn=(S.RE * w).sum() / 5 / 1e9)
    for g in [0.40, 0.45, 0.60, 0.73, 1.00]:
        Rg = S.RE * np.exp(g * S.e)
        r = dict(base, g=g, R_over_RE=(Rg * w).sum() / (S.RE * w).sum(), BEA_over_R=(S.BEA * w).sum() / (Rg * w).sum())
        S['q'] = pd.qcut(S.V.rank(method='first'), 5, labels=False) + 1  # national value quintile (unweighted ranks)
        for q, gq in S.groupby('q'):
            ww = gq.WGTP; r[f'BEA_over_R_q{q}'] = (gq.BEA * ww).sum() / (Rg.loc[gq.index] * ww).sum()
        S['qs'] = S.groupby('puma').V.rank(pct=True).mul(5).clip(upper=4.999).astype(int) + 1  # within-PUMA value quintile
        for q, gq in S.groupby('qs'):
            ww = gq.WGTP; r[f'BEA_over_R_withinPUMA_q{q}'] = (gq.BEA * ww).sum() / (Rg.loc[gq.index] * ww).sum()
        rows.append(r)
        if by_state and g in (0.40, 0.73):
            st = S.assign(Rg=Rg).groupby('STATE').apply(lambda d: pd.Series(dict(
                owners=len(d), BEA_over_RE=(d.BEA * d.WGTP).sum() / (d.RE * d.WGTP).sum(),
                BEA_over_R=(d.BEA * d.WGTP).sum() / (d.Rg * d.WGTP).sum(), sd_e=np.sqrt(np.average(d.e ** 2, weights=d.WGTP)),
                RE_total_bn=(d.RE * d.WGTP).sum() / 5 / 1e9)))
            st['g'] = g; st.reset_index().to_csv(O / f'bea_owner_premium_state_g{int(g*100)}.csv', index=False)
    if by_state:
        S[['SERIALNO', 'STATE', 'puma', 'stratum', 'WGTP', 'V', 'RE', 'e', 'beta', 'BEA', 'bld', 'bd']].to_parquet(
            'D:/Housing Analysis/HOUSING_YIELDS_20261104/data/acs_bea_owner_units.parquet')
T = pd.DataFrame(rows); T.to_csv(O / 'bea_owner_premium.csv', index=False)
print(T.T.to_string())
