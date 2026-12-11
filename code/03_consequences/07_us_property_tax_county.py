import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
"""Property tax elasticity within metro-year against within county-year, AHS Metropolitan files 1998-2011.

Paper: Section 8.2, paragraph 5, and the "US property tax, within county" row of Figure 1 (figure_synthesis).
Numbers: 74,367 owner homes in 102 counties; OLS 0.830 within metro and year, 0.837 within county and year; among the
23,442 homes surveyed twice, IV with the other survey's value 0.933 (0.026) and 0.962 (0.027).

Cleaned copy of intl/us_ahs/16d_property_tax_county.py (the repeat-sample OLS rows are dropped).
Design: Metropolitan PUFs 1998, 2002, 2004, 2007, 2009, 2011; owner-occupied single-family homes; owner-reported value
(allocated and top-coded values dropped); AMTX bin midpoints (open top bin and zeros dropped); county codes 950 and
above (suppressed or residual) dropped; SEs clustered by unit (CONTROL).

Input: RAW/us_census_ahs/raw/<year>/*Metropolitan*Flat*.zip.
Output: output/results/05_property_tax_county.csv.
"""
import warnings

import numpy as np
import pandas as pd
import pyfixest as pf

from ahs_common import read_flat
from config import RESULTS

warnings.filterwarnings('ignore')
YEARS = [1998, 2002, 2004, 2007, 2009, 2011]
WANT = {'CONTROL', 'TENURE', 'VALUE', 'JVALU', 'AMTX', 'COUNTY', 'STATE', 'SMSA', 'TYPE', 'NUNITS', 'ISTATUS'}

d = pd.concat([read_flat(y, ('Metropolitan', 'Flat'), WANT) for y in YEARS], ignore_index=True)
num = lambda c: pd.to_numeric(d[c], errors='coerce')  # noqa: E731
d['value'], d['tax'], d['nunits'] = num('VALUE'), num('AMTX'), num('NUNITS')
top_v, top_t = d.groupby('YEAR').value.transform('max'), d.groupby('YEAR').tax.transform('max')
keep = (d.TENURE.eq('1') & d.ISTATUS.eq('1') & d.TYPE.isin(['1', '01']) & d.nunits.eq(1) & d.value.ge(5000)
        & d.value.lt(top_v * .999) & ~d.JVALU.isin(['1', '2']) & d.tax.gt(0) & d.tax.lt(top_t))
o = d[keep].copy()
o['lv'], o['lt'] = np.log(o.value), np.log(o.tax)
o['fe_metro'] = o.SMSA + '_' + o.YEAR.astype(str)
o['fe_county'] = o.STATE + '_' + o.COUNTY + '_' + o.YEAR.astype(str)
o = o[~o.COUNTY.isin(['', '.', '-9', '-6']) & pd.to_numeric(o.COUNTY, errors='coerce').lt(950)]
o = o[o.groupby('fe_county').lt.transform('size').gt(1)]
info = dict(owner_homes=len(o), metros=o.SMSA.nunique(), counties=o.groupby(['STATE', 'COUNTY']).ngroups)
rows = []
for fe in ['fe_metro', 'fe_county']:
    m = pf.feols(f'lt ~ lv | {fe}', o, vcov={'CRV1': 'CONTROL'})
    rows.append(dict(estimator='OLS', fe=fe, coef=float(m.coef()['lv']), se=float(m.se()['lv']), N=int(m._N), **info))
# the same unit in two metropolitan surveys: instrument with the other survey's value (nearest)
p = o.merge(o[['CONTROL', 'YEAR', 'lv']].rename(columns={'YEAR': 'YEAR_w', 'lv': 'z'}), on='CONTROL')
p = p[p.YEAR_w != p.YEAR]
p['dist'] = (p.YEAR_w - p.YEAR).abs()
p = p.sort_values('dist').drop_duplicates(['CONTROL', 'YEAR'])
p = p[p.groupby('fe_county').lt.transform('size').gt(1)]
for fe in ['fe_metro', 'fe_county']:
    m = pf.feols(f'lt ~ 1 | {fe} | lv ~ z', p, vcov={'CRV1': 'CONTROL'})
    fs = pf.feols(f'lv ~ z | {fe}', p, vcov={'CRV1': 'CONTROL'})
    rows.append(dict(estimator='IV, other survey value', fe=fe, coef=float(m.coef()['lv']), se=float(m.se()['lv']),
                     N=int(m._N), units=p.CONTROL.nunique(), first_stage_F=float((fs.coef()['z'] / fs.se()['z']) ** 2)))
out = pd.DataFrame(rows)
out.to_csv(RESULTS / '05_property_tax_county.csv', index=False)
print(out.round(3).to_string(index=False))
