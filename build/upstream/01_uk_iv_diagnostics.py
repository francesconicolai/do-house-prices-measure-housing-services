import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
"""Specification curve, clustering and the two instruments on a common sample (cleaned copy of top_spec_curve.py).

Paper: Section 4.3, "96 specifications, 0.36 to 0.43 for houses" and "works (over-identification, next sale 0.39)";
appendix C (specification curve, clustering, IV diagnostics).
  Curve: 2SLS of log rent on log price for houses and flats, every combination of instrument (previous, next sale) x
  fixed effects (sector x quarter, sector x year, LSOA x year, district x quarter) x controls (full hedonic, no SAP,
  ln floor area + bedrooms) x pair window (365, 730 days): 48 per property type. SEs clustered by sector.
  Clustering of the baseline: sector, local authority, LSOA, two-way sector and letting quarter.
  Common sample with both instruments: each instrument alone and both (over-identified), Sargan statistic (N x
  within-R2 of the 2SLS residual on instruments and controls) and the cluster-robust t of the next sale in that
  residual regression.

Inputs:  BUILT/q1_pairs_365_ext.parquet, BUILT/q1_pairs_730_ext.parquet, BUILT/base.parquet
Outputs: output/results/02_spec_curve.csv, output/results/02_iv_diagnostics.csv
"""
import itertools
import duckdb
import numpy as np
import pandas as pd
import pyfixest as fx
from scipy import stats
from config import BUILT, RESULTS, CTRL, PREV, PREV_YEAR, NEXT, NEXT_YEAR
from samehome import log

c = duckdb.connect(); c.sql('set enable_progress_bar=false')
GEO = c.sql(f"select listing_id, any_value(lad23cd) lad, any_value(lsoa21cd) lsoa from '{BUILT}/base.parquet' where market='rent' group by 1").df()
CT = {'full': CTRL,
      'no SAP': CTRL.replace(' + sap', ''),
      'minimal': 'np.log(fa) + C(bedrooms)'}
FE = {'sector x quarter': 'sector^yq', 'sector x year': 'sector^yy', 'LSOA x year': 'lsoa^yy', 'district x quarter': 'district^yq'}


def load(name):
    S = pd.read_parquet(BUILT / name).merge(GEO, on='listing_id', how='left')
    S['yy'] = S.yq.astype(str).str[:4]; S['district'] = S.sector.str.split(' ').str[0]
    return S


P = {'365': load('q1_pairs_365_ext.parquet'), '730': load('q1_pairs_730_ext.parquet')}
rows = []
for pt, win, (inl, (iv_, yr)), (fel, fe), (ctl, ct) in itertools.product(
        ['house', 'flat'], ['365', '730'], [('previous sale', (PREV, PREV_YEAR)), ('next sale', (NEXT, NEXT_YEAR))], FE.items(), CT.items()):
    b = P[win][P[win].ptype == pt].dropna(subset=[iv_, 'lsoa'] if 'lsoa' in fe else [iv_]).rename(columns={iv_: 'zz', yr: 'zyear'}).reset_index(drop=True)
    m = fx.feols(f'lr ~ {ct} + C(zyear) | {fe} | lp ~ zz', data=b, vcov={'CRV1': 'sector'}, fixef_rm='singleton')
    rows.append(dict(sample=pt, window=win, instrument=inl, fe=fel, controls=ctl, beta=m.coef()['lp'], se=m.se()['lp'], N=m._N))
SC = pd.DataFrame(rows)
SC['ci_excludes_1'] = SC.beta + 1.96 * SC.se < 1
SC.to_csv(RESULTS / '02_spec_curve.csv', index=False)
log('spec curve done')
print(SC.groupby('sample').agg(n=('beta', 'size'), min=('beta', 'min'), median=('beta', 'median'), max=('beta', 'max'),
                               share_ci_excludes_1=('ci_excludes_1', 'mean')).round(3).to_string())

rows = []
for pt in ['house', 'flat']:
    b = P['365'][P['365'].ptype == pt]
    z = b.dropna(subset=[PREV, 'lad', 'lsoa']).rename(columns={PREV: 'zz', PREV_YEAR: 'zyear'}).reset_index(drop=True)
    for lab, vc in [('sector', {'CRV1': 'sector'}), ('local authority', {'CRV1': 'lad'}), ('LSOA', {'CRV1': 'lsoa'}),
                    ('two-way sector and letting quarter', {'CRV1': 'sector+yq'})]:
        m = fx.feols(f'lr ~ {CTRL} + C(zyear) | sector^yq | lp ~ zz', data=z, vcov=vc, fixef_rm='singleton')
        rows.append(dict(sample=pt, check=f'clustering: {lab}', beta=m.coef()['lp'], se=m.se()['lp'], N=m._N))
    z = b.dropna(subset=[PREV, NEXT]).rename(columns={PREV: 'zp', PREV_YEAR: 'yp', NEXT: 'zn', NEXT_YEAR: 'yn'}).reset_index(drop=True)
    for lab, rhs in [('common sample, previous sale only', 'lp ~ zp'), ('common sample, next sale only', 'lp ~ zn'),
                     ('common sample, both instruments (over-identified)', 'lp ~ zp + zn')]:
        m = fx.feols(f'lr ~ {CTRL} + C(yp) + C(yn) | sector^yq | {rhs}', data=z, vcov={'CRV1': 'sector'}, fixef_rm='singleton')
        r = dict(sample=pt, check=lab, beta=m.coef()['lp'], se=m.se()['lp'], N=m._N)
        if 'both' in lab:
            keep = np.setdiff1d(np.arange(len(z)), np.asarray(sorted(m._na_index), dtype=int))
            zz = z.iloc[keep].reset_index(drop=True); zz['u'] = m.resid()
            a = fx.feols(f'u ~ zp + zn + {CTRL} + C(yp) + C(yn) | sector^yq', data=zz, fixef_rm='singleton')
            J = a._N * a._r2_within
            a2 = fx.feols(f'u ~ zp + zn + {CTRL} + C(yp) + C(yn) | sector^yq', data=zz, vcov={'CRV1': 'sector'}, fixef_rm='singleton')
            r.update(sargan=J, sargan_p=1 - stats.chi2.cdf(J, 1), resid_on_zn=a2.coef()['zn'], resid_on_zn_t=a2.tstat()['zn'])
        rows.append(r)
IV = pd.DataFrame(rows)
IV.to_csv(RESULTS / '02_iv_diagnostics.csv', index=False)
print(IV.to_string(index=False, float_format=lambda v: f'{v:.4f}'))
