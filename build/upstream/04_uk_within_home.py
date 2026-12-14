import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
"""Section 6: the within-home elasticity is about zero (403 houses).

Paper number (outline note of sec:twomarkets): within-home elasticity about zero, 403 houses. Wiki (Beta_England_Wales,
Project_State 2026-11-08 evening): -0.00 (SE 0.18), Bayesian bootstrap 95 percent interval -0.47 to 0.29, every draw
below 0.4; first stage 0.17 (F 23); cross-sectional IV on the same homes 0.48.

Original: top_within_home.py, row "q1_pairs_730_ext.parquet, house, all" of results/Z_within_home.csv and
results/Z_within_home_bootdraws_house_730.csv. The splits (refurbishment, floor area, gap, landlord buyers), flats and the
365-day check are not in the draft and are dropped.
Design: houses with two let-and-sold pairs (730-day pairs, first and last pair, distinct sales and lettings), stacked with
home effects and national quarter effects plus the sector x year mean log sale price (all category-A deeds) and mean log
asking rent (all rental listings) as market controls; ln P instrumented by an outer sale (previous sale for the first pair,
next sale for the last pair) with instrument-year effects; baseline hedonic controls; SEs clustered by sector. Bayesian
bootstrap with sector weights, 200 draws (seed 5 as the original).

Inputs:  BUILT/q1_pairs_730_ext.parquet, BUILT/base.parquet, LINK/linkage/ppd_address_transactions.parquet (config.PPD)
Outputs: results/03_within_home.csv, results/03_within_home_bootdraws.csv
"""
import duckdb, numpy as np, pandas as pd, pyfixest as pf
from config import BUILT, PPD, CTRL, RESULTS
import warnings; warnings.filterwarnings('ignore')

KW = dict(vcov={'CRV1': 'sector'}, fixef_rm='singleton', collin_tol=1e-6)
MKT = 'sec_lp + sec_lr'
c = duckdb.connect(); c.sql("set enable_progress_bar=false; set threads=4; set memory_limit='6GB'")
pidx = c.sql(f"""select left(postcode, length(postcode) - 2) sector, year(d) yr, avg(ln(price)) sec_lp
                from '{PPD}' where cat = 'A' and price between 20000 and 10000000 and postcode like '% %' group by 1, 2""").df()
ridx = c.sql(f"""select sector, year(d) yr, avg(ln(annual_rent)) sec_lr from '{BUILT / 'base.parquet'}'
                where market = 'rent' and annual_rent between 2000 and 500000 and sector is not null group by 1, 2""").df()

P = pd.read_parquet(BUILT / 'q1_pairs_730_ext.parquet')
P = P[P.ptype.isin(['house', 'flat'])].copy()
P['sap'] = P.sap.fillna(P.sap.median())          # median over houses and flats, as the original
P = P[P.ptype == 'house']
g = P.groupby('uprn').agg(n_t=('tid', 'nunique'), n_l=('listing_id', 'nunique'))
P = P[P.uprn.isin(g[(g.n_t >= 2) & (g.n_l >= 2)].index)].sort_values(['uprn', 'sd'])
first, last = P.groupby('uprn').head(1).copy(), P.groupby('uprn').tail(1).copy()
last = last[last.set_index('uprn').tid.ne(first.set_index('uprn').tid).reindex(last.uprn).values]
last = last[last.listing_id.ne(first.set_index('uprn').listing_id.reindex(last.uprn).values)]
first = first[first.uprn.isin(last.uprn)]
first['zz'], first['zyear'] = first.lprev_x, first.prev_x_year
last['zz'], last['zyear'] = last.lnext_x, last.next_x_year
Z = pd.concat([first, last], ignore_index=True)
Z['yr'] = pd.to_datetime(Z.sd).dt.year
Z = Z.merge(pidx, on=['sector', 'yr'], how='left').merge(ridx, on=['sector', 'yr'], how='left').dropna(subset=['sec_lp', 'sec_lr'])
Z = Z[Z.uprn.isin(Z.groupby('uprn').size().pipe(lambda n: n[n == 2].index))]
ok = Z.groupby('uprn').zz.apply(lambda s: s.notna().all())
zi = Z[Z.uprn.isin(ok[ok].index)].reset_index(drop=True); zi['uprn_s'] = zi.uprn.astype(str)
print('houses with two pairs', Z.uprn.nunique(), 'with both outer sales', zi.uprn.nunique(), flush=True)

f_iv = f'lr ~ {MKT} + {CTRL} + C(zyear) | uprn_s + yq | lp ~ zz'
iv = pf.feols(f_iv, data=zi, **KW)
fs = pf.feols(f'lp ~ zz + {MKT} + {CTRL} + C(zyear) | uprn_s + yq', data=zi, **KW)
xs = pf.feols(f'lr ~ {MKT} + {CTRL} + C(zyear) | yq | lp ~ zz', data=zi, **KW)
rng = np.random.default_rng(5); secs = zi.sector.unique(); dr = []
for _ in range(200):
    zi['w'] = zi.sector.map(pd.Series(rng.exponential(size=len(secs)), index=secs)).values
    dr.append(pf.feols(f_iv, data=zi, weights='w', fixef_rm='singleton', vcov='iid', collin_tol=1e-6).coef()['lp'])
dr = np.array(dr); q = np.quantile(dr, [.025, .5, .975])
out = dict(sample='houses, 730-day pairs, two pairs per home', homes_iv=zi.uprn.nunique(), N_iv=iv._N,
           mean_gap_years=((pd.to_datetime(zi.groupby('uprn').sd.max()) - pd.to_datetime(zi.groupby('uprn').sd.min())).dt.days / 365.25).mean(),
           within_iv=iv.coef()['lp'], within_iv_se=iv.se()['lp'], within_fs=fs.coef()['zz'], within_fs_F=fs.tstat()['zz'] ** 2,
           cross_iv_same_homes=xs.coef()['lp'], cross_iv_se=xs.se()['lp'],
           bb_B=len(dr), bb_p025=q[0], bb_p50=q[1], bb_p975=q[2], bb_share_below_0_4=(dr < 0.4).mean())
pd.DataFrame([out]).to_csv(RESULTS / '03_within_home.csv', index=False)
pd.DataFrame(dict(draw=dr)).to_csv(RESULTS / '03_within_home_bootdraws.csv', index=False)
print(pd.Series(out).to_string())
