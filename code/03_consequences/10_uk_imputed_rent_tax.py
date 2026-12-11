"""Taxing owners' imputed rent in the UK (Schedule A, abolished 1963): who would pay, by base. WAS round 7.

Run from the project root:  py top_uk_imputed_rent_tax.py

A UK analogue of Poterba and Sinai (2008). Households and housing-service rules as in top_uk_council_tax.py
(owner-occupiers, England and Wales, WAS round 7, 2018-2020; UK Data Service SN 7215, EUL; unit records on E:):
  W      owners' valuation, gross imputed rent proportional to value (4.5 percent houses, 5.5 percent flats);
  R_b    market rent, RE_h x (V / V_hat)^b within region x type x bedrooms, b = 0.41 and 0.75, same totals as W;
  R_mix  market rent with elasticity 0.75 between cells (across-LA estimate) and 0.41 within them (main).
Net imputed rent = gross less running costs proportional to rent (20 percent, the landlord fixed-type cost share in
wiki What_Owners_Buy; variant 2.5/6 as in Poterba and Sinai). It is added to the income of the household reference
person, split equally with a partner in the household (joint ownership presumed for couples).

Income tax: rest-of-UK 2019-20 schedule (personal allowance GBP 12,500 withdrawn at 50p per pound above GBP 100,000;
20 percent on the first GBP 37,500 of taxable income, 40 percent to GBP 150,000, 45 percent above). Taxable income
before imputed rent: employment, self-employment, private and state pensions, rental and investment income (WAS
person-level gross amounts). Savings and dividend allowances, reliefs and the Welsh rates (identical to rUK in
2019-20) are not modelled. Extra tax = tax(income + imputed rent share) - tax(income), summed within household.

Outputs: results/Z_uk_imputed_rent_tax_deciles.csv, results/Z_uk_imputed_rent_tax_summary.csv.
"""
from pathlib import Path

import numpy as np
import pandas as pd

import top_uk_council_tax as base

W = base.W
O = Path('results')
INCOME = ['DVGIEmpR7', 'DVGISER7', 'DVGiPPenR7', 'dvnipenamtannualr7_i', 'DVGrsRentAmtAnnualR7', 'DVGIINVR7']


def income_tax(y):
    y = np.asarray(y, float)
    allowance = np.clip(12_500 - np.clip(y - 100_000, 0, None) / 2, 0, None)
    t = np.clip(y - allowance, 0, None)
    return .2 * np.minimum(t, 37_500) + .4 * np.clip(np.minimum(t, 150_000) - 37_500, 0, None) + .45 * np.clip(t - 150_000, 0, None)


def main():
    d = base.load()
    p = pd.read_stata(W / 'was_round_7_person_eul_june_2022.dta',
                      columns=['CASER7', 'personr7', 'dvhrpnumr7', 'partnor7'] + INCOME, convert_categoricals=False)
    for c in INCOME:
        p[c] = pd.to_numeric(p[c], errors='coerce').fillna(0).clip(lower=0)
    p['inc'] = p[INCOME].sum(axis=1)
    hrp = p[p.personr7 == p.dvhrpnumr7][['CASER7', 'personr7', 'partnor7', 'inc']].rename(columns={'inc': 'inc_hrp'})
    partner = p[['CASER7', 'personr7', 'inc']].rename(columns={'personr7': 'partnor7', 'inc': 'inc_partner'})
    hrp = hrp.merge(partner, on=['CASER7', 'partnor7'], how='left')
    d = d.merge(hrp[['CASER7', 'inc_hrp', 'inc_partner']], on='CASER7', how='left')
    d = d[d.inc_hrp.notna()].copy()
    couple = d.inc_partner.notna()
    print('owner households', len(d), 'couples', round(couple.mean(), 3))

    rules = {'W': 'W', 'R_0.41': 'R_0.41', 'R_0.75': 'R_0.75', 'R_mix': 'R_mix'}
    out, summ = [], []
    for costs, keep in [('20% of rent', .8), ('2.5/6 of rent', 1 - 2.5 / 6)]:
        for name, col in rules.items():
            net = keep * d[col].to_numpy()
            share_hrp = np.where(couple, .5, 1.)
            extra = (income_tax(d.inc_hrp + share_hrp * net) - income_tax(d.inc_hrp)
                     + np.where(couple, income_tax(d.inc_partner.fillna(0) + .5 * net) - income_tax(d.inc_partner.fillna(0)), 0))
            d[f'x_{name}_{keep:.2f}'] = extra
            total = np.sum(extra * d.w)
            for by, sortcol in [('equivalised income (BHC)', 'eqinc'), ('home value', 'V')]:
                z = d.dropna(subset=[sortcol]).copy()
                z['dec'] = base.deciles(z[sortcol].to_numpy(), z.w.to_numpy())
                g = z.groupby('dec')
                shares = g.apply(lambda q: np.sum(q[f'x_{name}_{keep:.2f}'] * q.w)) / np.sum(z[f'x_{name}_{keep:.2f}'] * z.w)
                means = g.apply(lambda q: np.average(q[f'x_{name}_{keep:.2f}'], weights=q.w))
                per_inc = g.apply(lambda q: np.sum(q[f'x_{name}_{keep:.2f}'] * q.w) / np.sum(q.income.clip(lower=1) * q.w))
                for dec in shares.index:
                    out.append(dict(costs=costs, rule=name, by=by, decile=int(dec), mean_extra_tax=means[dec],
                                    share=shares[dec], extra_tax_per_income=per_inc[dec]))
                summ.append(dict(costs=costs, rule=name, by=by, revenue_gbp_bn=total / 1e9, mean_extra_tax=total / d.w.sum(),
                                 top_decile_share=shares.iloc[-1], bottom_half_share=shares.iloc[:5].sum(),
                                 top_mean=means.iloc[-1], bottom_mean=means.iloc[0], top_over_bottom=means.iloc[-1] / means.iloc[0]))
    pd.DataFrame(out).to_csv(O / 'Z_uk_imputed_rent_tax_deciles.csv', index=False)
    S = pd.DataFrame(summ)
    S.to_csv(O / 'Z_uk_imputed_rent_tax_summary.csv', index=False)
    print(S.round(3).to_string())


if __name__ == '__main__':
    main()
