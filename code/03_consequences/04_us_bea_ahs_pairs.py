import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
"""The BEA owner premium against the contract rent of the same units, American Housing Survey 1985-2023.

Paper: Section 8.1, paragraphs 3 and 4, and Figure 2 (figure_measurement), Panel A. Numbers: 45,639 pairs of a rent wave
and an owner wave of the same unit, 17,033 units; the rule imputes 13.1 percent more than contract rent (12.3 to 13.9,
Bayesian bootstrap over units); contract rent 0.95 to 1.43 and the rule 1.00 to 2.66 times rental equivalence across
bands of relative value; 13.7 percent for pairs at most two years apart, 14.6 rented first, 11.9 owned first, 14.8,
12.5, 12.1 and 13.0 percent for owner waves 1985-95, 1997-2005, 2007-13, 2015-23; the corrected rule (relative value to
the power 0.41, no floor, rescaled to the same total) 0.97 to 1.10 times contract rent against 1.05 to 1.86 for the
current rule. With the ACS ratios of 02_us_bea_acs.py: 11.6 to 21.6 percent of NIPA owner imputed rent, USD 276 to 515
bn in 2024, about 0.9 to 1.8 percent of GDP.

Cleaned copy of intl/us_ahs/15b_bea_benchmark_robust.py (samples used in the paper only; bootstrap for the all-pairs
row, 200 draws, same seed and draw order as the original, whose first sample is all pairs).
Design: renter and owner observations (regulated and subsidised rents, allocated and top-coded amounts dropped,
1/99 percentile trims by year); each rent wave paired with the nearest owner wave of the same unit and structure size.
RE: hedonic ln annual rent on C2 controls with geo x year effects on all renter observations (smearing). BEA ratio
beta = value / median owner value in geo x year x structure size x bedrooms, floored at 1, capped at 10. Pairs weighted
1 / pairs per unit. Ratios: sum RE x beta / sum rent, sum rent / sum RE, by band of beta.

Inputs: output/derived/ahs_long.parquet (see ahs_common.py); output/results/05_bea_acs.csv (from 02).
Constants (not on a data root): NIPA owner-occupied imputed rent 2024, FRED DOWNRC1A027NBEA, USD 2,383.327 bn (FRED
cache of 2026-11-15 used by the original); US GDP 2024, USD 29,184.9 bn (BEA current-dollar GDP; not read from disk).
Outputs: output/results/05_bea_ahs_pairs.csv, 05_bea_overstatement.csv.
"""
import warnings

import numpy as np
import pandas as pd
import pyfixest as pf

from ahs_common import AHS, CTRL_C2, obs_sets, recode
from config import RESULTS

warnings.filterwarnings('ignore')
NIPA_OWNER_RENT_2024 = 2383.327        # USD bn, FRED DOWNRC1A027NBEA, annual 2024
GDP_2024 = 29184.9                     # USD bn, BEA current-dollar GDP 2024
BANDS = [(-9, 0, 'beta<=1'), (0, np.log(1.25), '1-1.25'), (np.log(1.25), np.log(1.5), '1.25-1.5'),
         (np.log(1.5), np.log(2), '1.5-2'), (np.log(2), 9, '>2')]

R, O = obs_sets(recode(pd.read_parquet(AHS / 'ahs_long.parquet')), trim='pct')
for X in (R, O):
    X['cell'] = X.geo.astype(str) + '|' + X.YEAR.astype(str)
    X.dropna(subset=['rooms', 'bedrms'], inplace=True)
R = R.reset_index(drop=True)
R['u'] = np.asarray(pf.feols(f'lnrent ~ {CTRL_C2} | cell', data=R, fixef_rm='none', collin_tol=1e-6).resid())
smear = np.mean(np.exp(R.u))
O = O.reset_index(drop=True)
O['stratum'] = O.cell + '|' + O.units_cat.astype(str) + '|' + O.bedrms.clip(upper=5).astype(str)
O['lnbeta_raw'] = O.lnval - O.groupby('stratum').lnval.transform('median')
O['beta'] = np.exp(O.lnbeta_raw).clip(lower=1, upper=10)

P = R[['unit', 'YEAR', 'lnrent', 'u', 'units_cat']].merge(
    O[['unit', 'YEAR', 'lnbeta_raw', 'beta', 'units_cat']], on='unit', suffixes=('_r', '_v'))
P = P[(P.YEAR_r != P.YEAR_v) & (P.units_cat_r == P.units_cat_v)].copy()
P['dist'] = (P.YEAR_r - P.YEAR_v).abs() + 0.1 * (P.YEAR_v < P.YEAR_r)
P = P.sort_values('dist').drop_duplicates(['unit', 'YEAR_r'])
P['w'] = 1.0 / P.groupby('unit').unit.transform('size')
P['RE'] = np.exp(P.lnrent - P.u) * smear
P['rent'] = np.exp(P.lnrent)
P['CORR'] = P.RE * np.exp(.41 * P.lnbeta_raw)
P['BEA'] = P.RE * P.beta
print('pairs', len(P), 'units', P.unit.nunique(), flush=True)


def ratios(Q, w):
    return dict(BEA_over_R=np.sum(w * Q.BEA) / np.sum(w * Q.rent), R_over_RE=np.sum(w * Q.rent) / np.sum(w * Q.RE),
                CORR_over_R=np.sum(w * Q.CORR) / np.sum(w * Q.rent))


rows = []
units = P.unit.unique()
ui = pd.Series(np.arange(len(units)), index=units).loc[P.unit].values
for lab, mask in [('all pairs', np.ones(len(P), bool)),
                  ('pairs within 2 years', ((P.YEAR_r - P.YEAR_v).abs() <= 2).values),
                  ('rented first, then owned', (P.YEAR_r < P.YEAR_v).values),
                  ('owned first, then rented', (P.YEAR_r > P.YEAR_v).values),
                  ('owner wave 1985-1995', P.YEAR_v.between(1985, 1995).values),
                  ('owner wave 1997-2005', P.YEAR_v.between(1997, 2005).values),
                  ('owner wave 2007-2013', P.YEAR_v.between(2007, 2013).values),
                  ('owner wave 2015-2023', P.YEAR_v.between(2015, 2023).values)]:
    Q = P[mask]
    r = dict(sample=lab, pairs=len(Q), units=Q.unit.nunique(), **ratios(Q, Q.w.values))
    if lab == 'all pairs':
        rng = np.random.default_rng(20261114)
        B = pd.DataFrame([ratios(Q, rng.exponential(size=len(units))[ui] * Q.w.values) for _ in range(200)])
        r['BEA_over_R_lo'], r['BEA_over_R_hi'] = B.BEA_over_R.quantile([.025, .975])
    for lo, hi, nm in BANDS:
        m = (Q.lnbeta_raw > lo) & (Q.lnbeta_raw <= hi)
        r[f'share_{nm}'] = Q.w[m].sum() / Q.w.sum()
        for k, v in ratios(Q[m], Q.w[m].values).items():
            r[f'{k}_{nm}'] = v
        r[f'BEA_over_RE_{nm}'] = r[f'R_over_RE_{nm}'] * r[f'BEA_over_R_{nm}']
        r[f'CORR_rescaled_over_R_{nm}'] = r[f'CORR_over_R_{nm}'] / r['CORR_over_R']
    rows.append(r)
    print(lab, len(Q), round(r['BEA_over_R'], 4), flush=True)
T = pd.DataFrame(rows)
T.to_csv(RESULTS / '05_bea_ahs_pairs.csv', index=False)

# overstatement of NIPA owner imputed rent, 1 - 1 / (BEA / R), low end AHS pairs, high end ACS stock at g = 0.40
acs = pd.read_csv(RESULTS / '05_bea_acs.csv').set_index('item').value
out = []
for lab, ratio in [('AHS same-unit pairs', T.BEA_over_R.iat[0]), ('ACS stock, g = 0.40', acs['BEA / market rent, g = 0.40'])]:
    share = 1 - 1 / ratio
    out.append(dict(anchor=lab, BEA_over_R=ratio, share_of_imputed_rent=share, USD_bn_2024=share * NIPA_OWNER_RENT_2024,
                    pct_GDP_2024=100 * share * NIPA_OWNER_RENT_2024 / GDP_2024))
pd.DataFrame(out).to_csv(RESULTS / '05_bea_overstatement.csv', index=False)
print(T[['sample', 'pairs', 'units', 'BEA_over_R']].to_string(index=False))
print(pd.DataFrame(out).to_string(index=False))
