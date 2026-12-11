import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
"""US property tax against value and against the market rent of the same home, American Housing Survey 1997-2023.

Paper: Section 8.2 ("Property tax"), paragraph 4, Figure 3 (figure_property_tax_rent) and the US rows of Figure 1
(figure_synthesis). Numbers: elasticity of tax to value 0.921 (0.005) on 66,124 owner homes, 0.804 by OLS; on 4,740
homes observed in both tenures, rent 0.554 (0.016), tax 0.874 (0.026), tax per dollar of rent 0.321 (0.029); by decile
of value within metro-year, tax per dollar of value +4 to -8 percent and per dollar of rent -21 to +25 percent of the
metro-year average; identified metros 0.312 (0.057); different-owner instrument 0.342 (0.054), tax on value 0.951.

Cleaned copy of intl/us_ahs/16_property_tax.py (regressions and deciles; race gaps and the 1997-2013 / 2015-2023
frame split dropped) and 16b_property_tax_robust.py (rows a to c; race rows dropped).
Design: single-family homes; owner-reported tax (zeros dropped from logs); owner-reported value instrumented with the
same home's value in another owner wave at most four years away (nearest). Owners: metro (or region residual) x year
effects and instrument-year effects. Switchers: rent wave x owner wave pairs at most four years apart, metro x rent year
x value year effects and instrument-year effects; tax from the owner wave. Weights one per home, SEs by home.
Variants: identified metros only; instrument from a different household spell.

Inputs: output/derived/ahs_long.parquet; RAW/us_census_ahs/raw national flat files (tax amounts).
Outputs: output/results/05_property_tax.csv, 05_property_tax_deciles.csv.
"""
import warnings

import numpy as np
import pandas as pd
import pyfixest as pf

from ahs_common import AHS, build_pairs, extract_tax, iv, keep_identified, obs_sets, recode
from config import RESULTS

warnings.filterwarnings('ignore')


def owner_sample(O, distinct):
    o = O[O.sf].copy()
    other = o[['unit', 'YEAR', 'lnval', 'spell']].rename(columns={'YEAR': 'YEAR_w', 'lnval': 'z', 'spell': 'spell_w'})
    a = o.merge(other, on='unit')
    a = a[(a.YEAR_w != a.YEAR) & (a.YEAR_w - a.YEAR).abs().le(4)]
    if distinct:
        a = a[a.spell_w != a.spell]
    a['dist'] = (a.YEAR_w - a.YEAR).abs() + .1 * (a.YEAR_w < a.YEAR)
    a = a.sort_values('dist').drop_duplicates(['unit', 'YEAR'])
    a = a[a.tax.gt(0)].copy()
    a['lntax'] = np.log(a.tax)
    a['x'] = a.lnval
    a['fe_geo'] = a.geo + '_' + a.YEAR.astype(str)
    a['fe_z'] = a.YEAR_w.astype(str)
    a['w'] = 1 / a.groupby('unit').unit.transform('size')
    return a


def switcher_sample(P0, O, distinct):
    ycol = 'YEAR_wd' if distinct else 'YEAR_wn'
    P = P0[P0.sf & P0.gap.le(4) & P0[ycol].notna()].copy()
    Ov = O.set_index(['unit', 'YEAR'])
    P['x'] = P.lnval
    P['z'] = np.log(Ov.value.reindex(pd.MultiIndex.from_arrays([P.unit, P[ycol].astype(int)])).to_numpy())
    P = P[(P[ycol] - P.YEAR_v).abs().le(4) & P.z.notna()]
    P['tax'] = Ov.tax.reindex(pd.MultiIndex.from_arrays([P.unit, P.YEAR_v])).to_numpy()
    P = P[P.tax.gt(0)].copy()
    P['lntax'] = np.log(P.tax)
    P['ln_tax_over_rent'] = P.lntax - P.lnrent
    P['fe_geo'] = P.fe_metro
    P['fe_z'] = P[ycol].astype(int).astype(str)
    P['w'] = 1 / P.groupby('unit').unit.transform('size')
    P['metro_id'] = P.metro_id.astype(bool)
    return P


raw = pd.read_parquet(AHS / 'ahs_long.parquet')
d = recode(raw[raw.YEAR.ge(1997)].copy()).merge(extract_tax(), on=['unit', 'YEAR'], how='left', validate='one_to_one')
R, O = obs_sets(d, trim='none')
P0 = build_pairs(R, O)

rows, samples = [], {}
for variant, distinct, metro_only in [('baseline', False, False), ('identified metros', False, True),
                                      ('different-owner instrument', True, False)]:
    a = owner_sample(O, distinct)
    if metro_only:
        a = a[a.metro_id.astype(bool)]
    a = keep_identified(a, ['fe_geo', 'fe_z'])
    rows.append(dict(variant=variant, sample='owners', outcome='lntax', **iv('lntax', 'fe_geo + fe_z', a)))
    P = switcher_sample(P0, O, distinct)
    if metro_only:
        P = P[P.metro_id]
    P = keep_identified(P, ['fe_geo', 'fe_z'])
    for dep in ['lnrent', 'lntax', 'ln_tax_over_rent']:
        rows.append(dict(variant=variant, sample='switchers', outcome=dep, **iv(dep, 'fe_geo + fe_z', P)))
    if variant == 'baseline':
        samples = {'owners': a, 'switchers': P}
    print(pd.DataFrame(rows).tail(4)[['variant', 'sample', 'outcome', 'coef', 'se', 'units']].round(3), flush=True)
pd.DataFrame(rows).to_csv(RESULTS / '05_property_tax.csv', index=False)

# Schedules by decile of the instrument (another report of the home's value) within metro-year, baseline samples.
# As in the original, the decile samples are taken before the singleton drop of the regressions.
a0, P0b = owner_sample(O, False), switcher_sample(P0, O, False)
out = []
for name, s, cols in [('owners', a0, ['lntax', 'x']), ('switchers', P0b, ['lntax', 'lnrent', 'x'])]:
    s = s.copy()
    s['dec'] = s.groupby('fe_geo').z.transform(lambda v: pd.qcut(v.rank(method='first'), 10, labels=False)
                                               if len(v) >= 10 else np.nan)
    s = s[s.dec.notna()]
    for c in cols:
        s[c + '_res'] = pf.feols(f'{c} ~ 1 | fe_geo', s, weights='w').resid()
    for dec, t in s.groupby('dec'):
        row = dict(sample=name, decile=int(dec) + 1, homes=t.unit.nunique(),
                   ln_tax_over_value_res=np.average(t.lntax_res - t.x_res, weights=t.w))
        if name == 'switchers':
            row['ln_tax_over_rent_res'] = np.average(t.lntax_res - t.lnrent_res, weights=t.w)
        out.append(row)
pd.DataFrame(out).to_csv(RESULTS / '05_property_tax_deciles.csv', index=False)
print(pd.DataFrame(out).round(3).to_string(index=False))
