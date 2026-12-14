"""Helpers for the same-home scripts in code/02_same_home (Sections 4 and 5 of the paper)."""
import re
import time
from pathlib import Path

import numpy as np
import pandas as pd

from config import BUILT, PAIRS, PREV, PREV_YEAR, NEXT, NEXT_YEAR, CTRL

T0 = time.time()
KW = dict(vcov={'CRV1': 'sector'}, fixef_rm='singleton')


def log(*a):
    print(f'[{time.time() - T0:6.0f}s]', *a, flush=True)


def region(lad):
    """London / Wales / rest of England from a 2023 local authority code."""
    lad = pd.Series(lad).fillna('')
    return np.where(lad.str.startswith('E09'), 'London', np.where(lad.str.startswith('W'), 'Wales', 'Rest'))


def pairs(columns=None, ptypes=('house', 'flat')):
    """The 365-day letting-sale pairs (config.PAIRS), houses and flats."""
    S = pd.read_parquet(PAIRS, columns=columns)
    return S[S.ptype.isin(ptypes)].reset_index(drop=True)


def with_instrument(S, which='prev'):
    """Pairs with the previous (or next) sale instrument, renamed to zz and its year to zyear."""
    iv, yr = (PREV, PREV_YEAR) if which == 'prev' else (NEXT, NEXT_YEAR)
    return S.dropna(subset=[iv]).rename(columns={iv: 'zz', yr: 'zyear'}).reset_index(drop=True)


def sector_tier(sales):
    """National quintile of a sector x property group's 2013-15 median sale price (sectors with 20+ sales)."""
    s13 = sales[pd.to_datetime(sales.d).dt.year.between(2013, 2015) & sales.ptype.isin(['flat', 'house'])]
    T = s13.groupby(['sector', 'ptype']).price.agg(['median', 'size'])
    T = T[T['size'] >= 20].reset_index()
    T['tier'] = pd.qcut(T['median'], 5, labels=False) + 1
    return T[['sector', 'ptype', 'tier']]


def fwl_residuals(z, vars_, controls=CTRL + ' + C(zyear)', fe='sector^yq'):
    """Residualise each variable on controls and effects (Frisch-Waugh-Lovell) on a sample without singleton cells."""
    import pyfixest as fx
    keep = z.groupby(fe.split('^')).lr.transform('size') > 1
    q = z[keep].reset_index(drop=True)
    res = {v: np.asarray(fx.feols(f'{v} ~ {controls} | {fe}', data=q, fixef_rm='none', collin_tol=1e-6).resid()) for v in vars_}
    return q, res


# ---- LaTeX table tidying (cleaned copy of tables_tidy.py) ----
FE = {'sector^yq': 'Sector $\\times$ quarter FE', 'sector^yqr': 'Sector $\\times$ letting-quarter FE',
      'sector^yqs': 'Sector $\\times$ sale-quarter FE', 'Sector x quarter FE': 'Sector $\\times$ quarter FE'}
ORDER = ['Sector $\\times$ quarter FE', 'Sector $\\times$ letting-quarter FE', 'Sector $\\times$ sale-quarter FE']
FE.update({k: k for k in ORDER})
SPEC = ('Estimator', 'Instrument', 'Hedonic controls', 'Sample', 'Weights')


def tidy(path, note, spec=True):
    """Relabel and order fixed-effect rows of a pyfixest etable, drop R2 and the specification rows when spec=False,
    and replace the default footnote with the table's own note."""
    t = Path(path).read_text(encoding='utf-8')
    fe_rows, out = {}, []
    for ln in t.split('\n'):
        key = ln.split('&')[0].strip()
        if '&' in ln and not spec and (key.startswith(SPEC) or key in FE):
            continue
        if '&' in ln and key in FE:
            cells = [c.strip() for c in ln.split('&', 1)[1].replace('\\\\', '').split('&')]
            cells = ['Yes' if c in ('x', 'Yes') else 'No' if c in ('-', 'No') else c for c in cells]
            fe_rows[FE[key]] = FE[key] + ' & ' + ' & '.join(cells) + ' \\\\'
            out.append('@@FE@@')
            continue
        if ln.startswith('$R^2$'):
            continue
        out.append(ln)
    t = '\n'.join(out)
    block = '\n\\addlinespace[0.5ex]\n'.join(fe_rows[k] for k in ORDER if k in fe_rows)
    t = re.sub(r'@@FE@@(\n\\addlinespace\[0\.5ex\]\n\\addlinespace\[0\.5ex\]\n@@FE@@)*', lambda m: block, t, count=1)
    t = t.replace('@@FE@@\n', '').replace('@@FE@@', '')
    t = re.sub(r'(\\addlinespace\[0\.5ex\]\n){2,}', r'\\addlinespace[0.5ex]\n', t)
    t = re.sub(r'\\midrule\n(\\addlinespace\[[0-9.]+ex\]\n)*(?=\\midrule)', '', t)
    t = re.sub(r'\\noindent\\begin\{minipage\}.*?\\end\{minipage\}',
               lambda m: '\\noindent\\begin{minipage}{\\linewidth}\\smallskip\\footnotesize\n' + note + '\\end{minipage}', t, flags=re.S)
    Path(path).write_text(t, encoding='utf-8')
