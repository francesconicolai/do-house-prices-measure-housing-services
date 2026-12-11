# Owners' housing consumption across households: Wealth and Assets Survey, round 7 (2018-2020), with round 6 as a check.
# 8 November 2026. Data: UK Data Service SN 7215 (End User Licence), D:/Housing Data/uk_ukds/raw/was/. Unit records stay on E:.
# Two questions the paper could not answer with home-level data (wiki Research_Agenda item 2 and Untested_Alternatives item 2):
# (A) Which households does rental equivalence under- or over-credit? For owner-occupiers in England and Wales, housing
#     consumption is imputed three ways and compared across deciles of equivalised income and of total wealth:
#       W      owners' valuation, proportional to the self-reported value of the main residence (u common within a cell);
#       RE_c   ONS Blue Book 2016-2025 style: the cell mean within region x dwelling type (4 types), so no variation within cell;
#       RE_h   hedonic rental equivalence: the fitted value from ln value on region x type x bedrooms (the Blue Book 2026 style);
#       R_b    market rent: RE_h x (V / V_hat)^b, with b = 0.41 (the within-sector elasticity), 0.6 and 0.75 (across LAs).
#     W, RE and R are scaled to the same total, so only the allocation across households differs. Outputs: decile shares,
#     W/RE_h by decile, Gini across owner households, and the owner-renter comparison by income decile (renters at the rent paid).
# (B) Does buyer finance vary with the home's value within a market? Among owners, within region x type x bedrooms: the
#     outright-ownership share, the mortgage-to-value ratio, log income and a higher-rate-taxpayer proxy against the log value
#     residual; and among recent buyers (hpricer7 within 10 percent of value), the same. The slopes feed the tax and equity
#     wedge bound in wiki Untested_Alternatives item 2.
# Survey weights (R7xshhwgt) throughout. Output: results/Z_was_households.csv, results/Z_was_households_summary.csv,
# results/Z_was_finance.csv. Run from the project root with `py top_was_households.py`.
import numpy as np, pandas as pd, pyfixest as pf, warnings, time
from pathlib import Path
warnings.filterwarnings('ignore'); pd.set_option('display.width', 300)
T0 = time.time()
def log(*a): print(f'[{time.time()-T0:6.0f}s]', *a, flush=True)
H = Path(__file__).parent; O = H / 'results'
W = Path('D:/Housing Data/uk_ukds/raw/was/7215_was_w1-5_r5-8/extracted_stata/UKDA-7215-stata/stata/stata13_se')
NUM = ['hvaluer7_i', 'hpricer7', 'HMortGR7', 'DVTotinc_bhcR7', 'DVTotGIRR7', 'netequincann_BHCR7', 'TotWlthR7', 'HPropWR7', 'R7xshhwgt', 'dvrentpaidr7_i', 'HBedrmr7', 'numadultr7']
CAT = ['ten1r7', 'accomr7', 'hsetyper7', 'flttypr7', 'gorr7', 'hhownr7', 'HRPDVAge8r7', 'rentexpprr7']
d = pd.read_stata(W / 'was_round_7_hhold_eul_march_2022.dta', columns=NUM + CAT, convert_categoricals=False)
labs = pd.read_stata(W / 'was_round_7_hhold_eul_march_2022.dta', columns=CAT, convert_categoricals=True)
for c in CAT: d[c] = labs[c].astype(str)
d = d[~d.gorr7.isin(['Scotland'])].copy()      # England and Wales, as in the paper
d['V'] = pd.to_numeric(d.hvaluer7_i, errors='coerce'); d['w'] = d.R7xshhwgt
d['type4'] = np.where(d.accomr7.str.startswith('Flat'), 'flat', d.hsetyper7.str.split(' ').str[0].str.lower())
d.loc[~d.type4.isin(['flat', 'detached', 'semi-detached', 'terraced']), 'type4'] = np.nan
d['beds'] = d.HBedrmr7.clip(1, 6).astype('Int64').astype(str)
d['own'] = d.ten1r7.isin(['Own it outright', 'Buying with mortgage'])
d['outright'] = d.ten1r7.eq('Own it outright').astype(float)
own = d[d.own & (d.V > 10000) & d.type4.notna()].copy()
log('owners E&W with value', len(own), 'weighted', round(own.w.sum()))
own['lv'] = np.log(own.V)
# hedonic prediction: region x type x bedrooms cell means of ln value (weighted)
own['cell_c'] = own.gorr7 + '|' + own.type4; own['cell_h'] = own.cell_c + '|' + own.beds
wm = lambda g, col: np.average(g[col], weights=g.w)
own['lv_c'] = own.groupby('cell_c').apply(lambda g: wm(g, 'lv')).reindex(own.cell_c).values
own['lv_h'] = own.groupby('cell_h').apply(lambda g: wm(g, 'lv')).reindex(own.cell_h).values
own['resid'] = own.lv - own.lv_h
log('within-cell SD of ln value:', round(np.sqrt(np.average(own.resid ** 2, weights=own.w)), 3))
# the four rules, all scaled to the same weighted total (W)
own['W'] = own.V
own['RE_c'] = np.exp(own.lv_c); own['RE_h'] = np.exp(own.lv_h)
for b in [0.41, 0.6, 0.75]: own[f'R_{b}'] = own.RE_h * np.exp(b * own.resid)
rules = ['W', 'RE_c', 'RE_h', 'R_0.41', 'R_0.6', 'R_0.75']
tot = np.average(own.W, weights=own.w)
for r in rules: own[r] = own[r] * tot / np.average(own[r], weights=own.w)

def wq(x, w, q):
    i = np.argsort(x); cw = np.cumsum(w[i]) / w.sum(); return x[i][np.searchsorted(cw, q)]
def deciles(df, col):
    qs = [wq(df[col].values, df.w.values, q) for q in np.arange(0.1, 1.0, 0.1)]
    return np.searchsorted(qs, df[col].values) + 1
def gini(x, w):
    i = np.argsort(x); x, w = x[i], w[i]; cw = np.cumsum(w); cx = np.cumsum(x * w)
    return 1 - 2 * np.sum((cx - x * w / 2) * w) / (cw[-1] * cx[-1])
rows, summ = [], []
for by, col in [('equivalised income (BHC)', 'netequincann_BHCR7'), ('gross income', 'DVTotGIRR7'), ('total wealth', 'TotWlthR7'), ('home value', 'V')]:
    z = own.dropna(subset=[col]).copy(); z['dec'] = deciles(z, col)
    g = z.groupby('dec')
    t = pd.DataFrame({'households_w': g.w.sum(), 'mean_' + 'sortvar': g.apply(lambda q: wm(q, col)), 'mean_value': g.apply(lambda q: wm(q, 'V'))})
    for r in rules: t['share_' + r] = g.apply(lambda q: (q[r] * q.w).sum()) / (z[rules[0]] * z.w).sum()
    for r in ['RE_c', 'RE_h', 'R_0.41', 'R_0.75']: t['W_over_' + r] = t['share_W'] / t['share_' + r]
    t['by'] = by; rows.append(t.reset_index())
    s = dict(by=by, N=len(z), top_over_bottom_W=t.share_W.iloc[-1] / t.share_W.iloc[0], top_over_bottom_RE_c=t.share_RE_c.iloc[-1] / t.share_RE_c.iloc[0],
             top_over_bottom_RE_h=t.share_RE_h.iloc[-1] / t.share_RE_h.iloc[0], top_over_bottom_R041=t['share_R_0.41'].iloc[-1] / t['share_R_0.41'].iloc[0],
             W_over_REh_top=t.W_over_RE_h.iloc[-1], W_over_REh_bottom=t.W_over_RE_h.iloc[0],
             misalloc_W_vs_REh=0.5 * np.sum(np.abs(z.W - z.RE_h) * z.w) / np.sum(z.W * z.w),
             misalloc_between_deciles=0.5 * np.abs(t.share_W - t.share_RE_h).sum(),
             misalloc_W_vs_REc=0.5 * np.sum(np.abs(z.W - z.RE_c) * z.w) / np.sum(z.W * z.w),
             gini_W=gini(z.W.values, z.w.values), gini_RE_c=gini(z.RE_c.values, z.w.values), gini_RE_h=gini(z.RE_h.values, z.w.values), gini_R041=gini(z['R_0.41'].values, z.w.values))
    summ.append(s); log({k: (round(v, 3) if isinstance(v, float) else v) for k, v in s.items()})
R = pd.concat(rows); R.to_csv(O / 'Z_was_households.csv', index=False); S = pd.DataFrame(summ); S.to_csv(O / 'Z_was_households_summary.csv', index=False)

# owner-renter comparison by equivalised income decile: renters at rent paid (annualised), owners imputed
rent = d[d.ten1r7.eq('Rent it') & d.type4.notna()].copy()
per = {'One week': 52, 'Two weeks': 26, 'Four weeks': 13, 'One month': 12, 'Two months': 6, 'Three months': 4, 'Six months / 26 weeks': 2, 'One year / 12 months / 52 weeks': 1}
# fix 2026-11-13: dvrentpaidr7_i is already annual (checked against rentexpamr7 x periods); the period multiplier was removed
rent['R_paid'] = pd.to_numeric(rent.dvrentpaidr7_i, errors='coerce')
rent = rent[rent.R_paid.between(1000, 200000)]
# convert owners' consumption to annual pounds with the owner-stock rent-to-value ratio implied by renters of the same cells: u = median(R_paid / V-equivalent) is unknown
# for renters, so use the paper's 2019 ratio: market rent / value = 0.045 for houses, 0.055 for flats (TOP_PAPER_SETUP section 3.6 stock figures)
u = np.where(own.type4 == 'flat', 0.055, 0.045)
all_ = pd.concat([own.assign(tenure='owner', C_W=own.W * u, C_REh=own.RE_h * u, C_R=own['R_0.41'] * u), rent.assign(tenure='renter', C_W=rent.R_paid, C_REh=rent.R_paid, C_R=rent.R_paid)])
all_ = all_.dropna(subset=['netequincann_BHCR7']); all_['dec'] = deciles(all_, 'netequincann_BHCR7')
g = all_.groupby('dec')
cmp_ = pd.DataFrame({'owner_share_of_households': g.apply(lambda q: q.w[q.tenure == 'owner'].sum() / q.w.sum()),
                     'housing_consumption_W_per_hh': g.apply(lambda q: wm(q, 'C_W')), 'housing_consumption_REh_per_hh': g.apply(lambda q: wm(q, 'C_REh')), 'housing_consumption_R041_per_hh': g.apply(lambda q: wm(q, 'C_R'))})
cmp_['ratio_W_to_REh'] = cmp_.housing_consumption_W_per_hh / cmp_.housing_consumption_REh_per_hh
cmp_.to_csv(O / 'Z_was_owner_renter.csv'); print(cmp_.round(3).to_string())

# (B) buyer finance within market
own['ltv'] = (pd.to_numeric(own.HMortGR7, errors='coerce') / own.V).clip(0, 1.5)
own['linc'] = np.log(own.DVTotGIRR7.clip(lower=1000)); own['higher_rate'] = (own.DVTotGIRR7 / own.numadultr7.clip(lower=1) > 50000).astype(float)
own['price_near_value'] = (pd.to_numeric(own.hpricer7, errors='coerce') / own.V).between(0.8, 1.25)
fin = []
for samp, z in [('all owners', own), ('recent-ish buyers (price paid within 20 percent of value)', own[own.price_near_value]), ('mortgaged owners', own[own.outright == 0])]:
    for y in ['outright', 'ltv', 'linc', 'higher_rate']:
        if samp.startswith('mortgaged') and y == 'outright': continue
        try:
            m = pf.feols(f'{y} ~ lv | cell_h', data=z.dropna(subset=[y]), weights='w', vcov='hetero')
            fin.append(dict(sample=samp, outcome=y, slope_per_log_point_of_value=m.coef()['lv'], se=m.se()['lv'], N=m._N, mean=np.average(z.dropna(subset=[y])[y], weights=z.dropna(subset=[y]).w)))
        except Exception as e: fin.append(dict(sample=samp, outcome=y, error=str(e)[:100]))
F = pd.DataFrame(fin); F.to_csv(O / 'Z_was_finance.csv', index=False)
print(S.round(3).to_string()); print(R[R.by == 'equivalised income (BHC)'][['dec', 'mean_value', 'share_W', 'share_RE_c', 'share_RE_h', 'share_R_0.41', 'W_over_RE_h', 'W_over_R_0.41']].round(3).to_string()); print(F.round(3).to_string())
