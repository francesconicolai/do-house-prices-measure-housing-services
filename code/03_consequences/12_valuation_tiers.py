import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
"""Rent-based valuation: does rent-implied overvaluation within a sector reverse at the next sale, and what does it earn?

Paper: Section 8.4 ("Rent-based valuation") and Figure 5 (figure_valuation_returns). Numbers: 8,153 houses, next sale on
average 5.9 years later; later relative price change per unit of rent-implied overvaluation -0.002 (0.012); decile means
of overvaluation from about -30 to +30 percent and later changes between -0.3 and +0.6 percent; positive control built
from the pair sale -0.234 (0.018), flats -0.453 (0.052); price premium over traits -0.035 (0.012); horizons 1-4 years
-0.054 (0.024), 4-8 years +0.041 (0.021); gross yield 6.3 to 5.7 percent across deciles, -0.025 (0.001) per unit;
annual appreciation -0.003 (0.003); yield plus appreciation about 0.6 points a year lower in the top decile.

Cleaned copy of top_impl_wedge_tiers.py (test 4 only; the landlord-wedge tests 3a-3c are not in Section 8) and
top_tier_power.py.
Sample: the 365-day letting-sale pairs bought by a landlord or an owner-occupier, with a previous sale and a next sale
more than a year after the pair sale; annual growth trimmed at the 0.5 and 99.5 percentiles.
Sorting variables, residuals on the baseline controls with sector x quarter and previous-sale-year effects:
  ov_rent = ln P_prev - ln R; ov_pair = ln P_pair - ln R; prem_prev = ln P_prev.
Outcome dnext = ln P_next - ln P_pair, on controls with sector + sale-year x next-year effects, SEs by sector.

Input: config.PAIRS. Outputs: output/results/05_tiers.csv, 05_tiers_deciles.csv.
"""
import warnings

import numpy as np
import pandas as pd
import pyfixest as pf

from config import CTRL, PAIRS, PREV, PREV_YEAR, RESULTS

warnings.filterwarnings('ignore')
KW = dict(vcov={'CRV1': 'sector'}, fixef_rm='singleton')

S = pd.read_parquet(PAIRS)
for k in ['floor_g', 'ageband', 'built_form', 'property_type']:
    S[k] = S[k].fillna('na')
S['sap'] = S.sap.fillna(S.sap.median())
S = S[S.buyer.isin(['landlord', 'owner'])].copy()
S['sy'] = pd.to_datetime(S.sd).dt.year.astype(str)
S['ny'] = pd.to_datetime(S.d_next_x).dt.year.astype('Int64').astype(str)
S['yrs'] = (pd.to_datetime(S.d_next_x) - pd.to_datetime(S.sd)).dt.days / 365.25
S['dnext'] = np.log(S.p_next_x) - S.lp
S['gnext'] = S.dnext / S.yrs

rows, dec = [], []


def add(pt, model, m, k, **extra):
    rows.append(dict(ptype=pt, model=model, term=k, coef=float(m.coef()[k]), se=float(m.se()[k]), N=int(m._N), **extra))


for pt in ('house', 'flat'):
    v = S[S.ptype == pt].dropna(subset=[PREV]).rename(columns={PREV: 'lpv', PREV_YEAR: 'pyear'}).reset_index(drop=True)
    v['cell'] = v.sector + '_' + v.yq.astype(str)
    v = v[v.groupby('cell').lr.transform('size') >= 2].reset_index(drop=True)
    for name, raw in [('ov_rent', v.lpv - v.lr), ('ov_pair', v.lp - v.lr), ('prem_prev', v.lpv)]:
        v['raw'] = raw
        v[name] = pf.feols(f'raw ~ {CTRL} + C(pyear) | sector^yq', data=v, fixef_rm='none').resid()
    w = v[(v.yrs > 1) & v.dnext.notna()].copy()
    lo, hi = w.gnext.quantile([.005, .995])
    w = w[w.gnext.between(lo, hi)].reset_index(drop=True)
    for rhs in ['ov_rent', 'ov_pair', 'prem_prev']:
        add(pt, f'dnext on {rhs}', pf.feols(f'dnext ~ {rhs} + {CTRL} | sector + sy^ny', data=w, **KW), rhs,
            sd_term=float(w[rhs].std()), mean_yrs=float(w.yrs.mean()))
    for lo_, hi_ in [(1, 4), (4, 8)]:
        ww = w[(w.yrs >= lo_) & (w.yrs < hi_)]
        add(pt, f'dnext on ov_rent, {lo_}-{hi_} years', pf.feols(f'dnext ~ ov_rent + {CTRL} | sector + sy^ny', data=ww, **KW),
            'ov_rent')
    # returns: gross yield at the pair sale and annual appreciation to the next sale
    w['gross_yield'] = np.exp(w.lr - w.lp)
    add(pt, 'gross yield on ov_rent', pf.feols(f'gross_yield ~ ov_rent + {CTRL} | sector + sy^ny', data=w, **KW), 'ov_rent')
    add(pt, 'annual appreciation on ov_rent', pf.feols(f'gnext ~ ov_rent + {CTRL} | sector + sy^ny', data=w, **KW), 'ov_rent')
    # decile table: residualised later change (Panel A) and residualised returns (Panel B)
    w['d_res'] = pf.feols(f'dnext ~ {CTRL} | sector + sy^ny', data=w, fixef_rm='none').resid()
    w['g_res'] = pf.feols(f'gnext ~ {CTRL} | sector + sy^ny', data=w, fixef_rm='none').resid() + w.gnext.mean()
    w['y_res'] = pf.feols(f'gross_yield ~ {CTRL} | sector^yq', data=w, fixef_rm='none').resid() + w.gross_yield.mean()
    w['dec'] = pd.qcut(w.ov_rent, 10, labels=False) + 1
    for dname, g in w.groupby('dec'):
        dec.append(dict(ptype=pt, decile=int(dname), n=len(g), ov_rent=g.ov_rent.mean(), dnext_res=g.d_res.mean(),
                        yrs=g.yrs.mean(), gross_yield=g.y_res.mean(), appreciation=g.g_res.mean(),
                        total=g.y_res.mean() + g.g_res.mean()))
    print(pt, 'done', flush=True)
R = pd.DataFrame(rows)
R.to_csv(RESULTS / '05_tiers.csv', index=False)
pd.DataFrame(dec).to_csv(RESULTS / '05_tiers_deciles.csv', index=False)
print(R.round(4).to_string(index=False))
print(pd.DataFrame(dec).round(4).to_string(index=False))
