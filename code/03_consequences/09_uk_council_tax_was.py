import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
"""Actual council tax bills against value, market rent and income: owner households, England and Wales (WAS round 7).

Paper: Section 8.3, paragraph 4, Figure 4 (figure_uk_tax) and the "Council tax, actual bills" row of Figure 1.
Numbers: 12,061 owner households; elasticity of the bill to value within region x type x bedrooms cells 0.334 (0.021),
IV with the round 6 value (7,962 households); bill 13.7 to 7.1 percent of market rent from the cheapest to the dearest
tenth of homes; proportional value tax 5.6 to 14.0; rental-value tax 9.7 for every home; by income decile 10.6 (fourth),
8.9 (bottom), 8.5 (top); value tax 9.0 to 12.0; top income decile's share 12.7 (actual) and 17.8 (value tax); High Value
Council Tax Surcharge 0.5 percent of owner households, about GBP 250 million.

Cleaned copy of top_uk_council_tax.py (scenarios and decile groupings not in the paper are dropped).
Households: owner-occupiers in England and Wales with a self-reported value above GBP 10,000 and a recorded bill
(dvctaxamtannualr7, net of discounts and support); survey weights R7xshhwgt.
Market rent R_mix = exp(0.75 (cell mean ln value - centre) + 0.41 x within-cell residual), scaled within houses and
flats to the total of owners' valuation W (gross yield 4.5 percent houses, 5.5 percent flats).
Revenue-neutral alternatives raise the same total as actual bills: proportional to value; proportional to R_mix.
Surcharge: England, value at least GBP 2m; GBP 2,500 / 3,500 / 5,000 / 7,500 for 2-2.5m / 2.5-3.5m / 3.5-5m / 5m+,
applied to 2018-20 values.

Input: RAW/uk_ukds/raw/was/7215_was_w1-5_r5-8/extracted_stata/UKDA-7215-stata/stata/stata13_se/
  was_round_7_hhold_eul_march_2022.dta and was_round_6_hhold_eul_april_2022.dta (UK Data Service SN 7215, EUL).
Outputs (aggregates): output/results/05_uk_ct_elasticities.csv, 05_uk_ct_deciles.csv, 05_uk_ct_surcharge.csv.
"""
import warnings

import numpy as np
import pandas as pd
import pyfixest as pf

from config import RAW, RESULTS

warnings.filterwarnings('ignore')
W_DIR = RAW / 'uk_ukds/raw/was/7215_was_w1-5_r5-8/extracted_stata/UKDA-7215-stata/stata/stata13_se'
HVCTS = [(2_000_000, 2_500), (2_500_000, 3_500), (3_500_000, 5_000), (5_000_000, 7_500)]


def deciles(x, w):
    """Weighted decile of each household."""
    i = np.argsort(x)
    cw = np.cumsum(w[i]) / w.sum()
    cuts = [x[i][np.searchsorted(cw, q)] for q in np.arange(.1, 1, .1)]
    return np.searchsorted(cuts, x, side='right') + 1


f7 = W_DIR / 'was_round_7_hhold_eul_march_2022.dta'
d = pd.read_stata(f7, columns=['CASER7', 'CASER6', 'hvaluer7_i', 'R7xshhwgt', 'HBedrmr7', 'netequincann_BHCR7',
                               'dvctaxamtannualr7'], convert_categoricals=False)
cat = ['ten1r7', 'accomr7', 'hsetyper7', 'gorr7']
d[cat] = pd.read_stata(f7, columns=cat, convert_categoricals=True)
d = d[~d.gorr7.eq('Scotland') & d.ten1r7.isin(['Own it outright', 'Buying with mortgage'])].copy()
d['V'] = pd.to_numeric(d.hvaluer7_i, errors='coerce')
d['w'] = d.R7xshhwgt
d['type4'] = np.where(d.accomr7.astype(str).str.startswith('Flat'), 'flat',
                      d.hsetyper7.astype(str).str.split(' ').str[0].str.lower())
d = d[(d.V > 10_000) & d.type4.isin(['detached', 'semi-detached', 'terraced', 'flat'])].copy()
d['cell'] = d.gorr7.astype(str) + '|' + d.type4 + '|' + d.HBedrmr7.clip(1, 6).astype('Int64').astype(str)
d['lv'] = np.log(d.V)
d['lv_h'] = d.groupby('cell').apply(lambda g: np.average(g.lv, weights=g.w)).reindex(d.cell).to_numpy()
d['house'] = np.where(d.type4.eq('flat'), 'flat', 'house')
d['W'] = d.V * np.where(d.type4.eq('flat'), .055, .045)
shape = np.exp(.75 * (d.lv_h - np.average(d.lv_h, weights=d.w)) + .41 * (d.lv - d.lv_h))
scale = d.groupby('house').apply(lambda g: np.average(g.W, weights=g.w) / np.average(shape[g.index], weights=g.w))
d['R_mix'] = shape * d.house.map(scale)
d['ct'] = pd.to_numeric(d.dvctaxamtannualr7, errors='coerce')
d['eqinc'] = pd.to_numeric(d.netequincann_BHCR7, errors='coerce')
d['england'] = ~d.gorr7.eq('Wales')
r6 = pd.read_stata(W_DIR / 'was_round_6_hhold_eul_april_2022.dta', columns=['CASER6', 'DVhvalueR6', 'Ten1R6_i'],
                   convert_categoricals=True)
r6 = r6[r6.Ten1R6_i.astype(str).isin(['Own it outright', 'Buying with mortgage'])]
d = d.merge(r6[['CASER6', 'DVhvalueR6']], on='CASER6', how='left')
d['V6'] = pd.to_numeric(d.DVhvalueR6, errors='coerce')
d = d[d.ct.notna()].copy()
print('owner households', len(d), 'weighted', round(d.w.sum()), flush=True)

# (1) elasticity of the bill to value within cells, IV with the same household's round 6 value
z = d[(d.ct > 0) & d.V6.gt(10_000)].copy()
z['lct'] = np.log(z.ct)
z['lv6'] = np.log(z.V6)
z = z[(z.lv - z.lv6).abs().lt(np.log(2.5))]
m = pf.feols('lct ~ 1 | cell | lv ~ lv6', z, weights='w', vcov='hetero')
fs = pf.feols('lv ~ lv6 | cell', z, weights='w', vcov='hetero')
pd.DataFrame([dict(spec='IV, round 6 value', households_in_sample=len(d), N=int(m._N), alpha=float(m.coef()['lv']),
                   se=float(m.se()['lv']), first_stage=float(fs.coef()['lv6']))]).to_csv(
    RESULTS / '05_uk_ct_elasticities.csv', index=False)
print('IV', round(m.coef()['lv'], 3), round(m.se()['lv'], 3), m._N, flush=True)

# (2) revenue-neutral alternatives and burdens by decile
total = np.sum(d.ct * d.w)
d['t_actual'] = d.ct
d['t_value'] = total * d.V / np.sum(d.V * d.w)
d['t_rental_mix'] = total * d.R_mix / np.sum(d.R_mix * d.w)
scen = ['t_actual', 't_value', 't_rental_mix']
out = []
for by, col in [('home value', 'V'), ('equivalised income (BHC)', 'eqinc')]:
    s = d.dropna(subset=[col]).copy()
    s['dec'] = deciles(s[col].to_numpy(), s.w.to_numpy())
    for dec, g in s.groupby('dec'):
        row = dict(by=by, decile=int(dec), households_w=g.w.sum())
        for sc in scen:
            tot = (g[sc] * g.w).sum()
            row[f'{sc}_share'] = tot / (s[sc] * s.w).sum()
            row[f'{sc}_per_Rmix'] = tot / (g.R_mix * g.w).sum()
        out.append(row)
D = pd.DataFrame(out)
D.to_csv(RESULTS / '05_uk_ct_deciles.csv', index=False)
print(D[['by', 'decile'] + [f'{s}_per_Rmix' for s in scen]].round(4).to_string(index=False))

# (3) High Value Council Tax Surcharge at 2018-20 values
sur = np.zeros(len(d))
for floor, charge in HVCTS:
    sur = np.where(d.V >= floor, charge, sur)
sur = np.where(d.england, sur, 0.)
hit = sur > 0
S = dict(households_in_sample=int(hit.sum()), share_of_owner_households=d.w[hit].sum() / d.w.sum(),
         revenue_GBP_m=float(np.sum(sur * d.w)) / 1e6)
pd.DataFrame([S]).to_csv(RESULTS / '05_uk_ct_surcharge.csv', index=False)
print(S)
