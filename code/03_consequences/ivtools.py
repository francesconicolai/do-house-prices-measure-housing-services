"""Estimation helpers shared by the analysis scripts.

The paper's main design is two-stage least squares of a log outcome on the log price of the same home, with the price
instrumented by another sale of that home, effects for the comparison cell (sector x quarter in England and Wales) and
for the year of the instrument sale, and standard errors clustered by the comparison area.
"""
import warnings

import numpy as np
import pandas as pd
import pyfixest as pf

warnings.filterwarnings('ignore')


def iv(df, y, x, z, fe, controls='1', zyear=None, cluster='sector', weights=None, **kw):
    """2SLS of y on x instrumented by z. Returns a dict with the slope, its SE, N, and the first stage.

    df       data frame (rows with a missing instrument are dropped)
    fe       fixed effects in pyfixest syntax, e.g. 'sector^yq'
    controls exogenous regressors in formula syntax
    zyear    column with the year of the instrument sale; enters as effects when given
    """
    d = df.dropna(subset=[y, x, z]).rename(columns={z: '_z'}).reset_index(drop=True)
    exo = controls + (f' + C({zyear})' if zyear else '')
    opts = dict(vcov={'CRV1': cluster}, fixef_rm='singleton', **kw)
    if weights:
        opts['weights'] = weights
    m = pf.feols(f'{y} ~ {exo} | {fe} | {x} ~ _z', data=d, **opts)
    fs = pf.feols(f'{x} ~ _z + {exo} | {fe}', data=d, **opts)
    return dict(beta=float(m.coef()[x]), se=float(m.se()[x]), N=int(m._N),
                fs=float(fs.coef()['_z']), fs_se=float(fs.se()['_z']), F=float(fs.tstat()['_z'] ** 2), model=m)


def ols(df, y, x, fe, controls='1', cluster='sector', weights=None, **kw):
    d = df.dropna(subset=[y, x]).reset_index(drop=True)
    opts = dict(vcov={'CRV1': cluster}, fixef_rm='singleton', **kw)
    if weights:
        opts['weights'] = weights
    m = pf.feols(f'{y} ~ {x} + {controls} | {fe}', data=d, **opts)
    return dict(beta=float(m.coef()[x]), se=float(m.se()[x]), N=int(m._N), model=m)


def trim(df, col, by=None, q=(0.01, 0.99)):
    """Drop rows outside the q quantiles of col, within groups when by is given."""
    if by is None:
        lo, hi = df[col].quantile(list(q))
        return df[df[col].between(lo, hi)]
    g = df.groupby(by)[col]
    return df[df[col].between(g.transform('quantile', q[0]), g.transform('quantile', q[1]))]


def demean(df, cols, by, w=None):
    """Within-group deviations (weighted when w is given), for moment-based estimators and bootstraps."""
    if w is None:
        return df[cols] - df.groupby(by)[cols].transform('mean')
    ww = pd.Series(w, index=df.index)
    num = df[cols].mul(ww, axis=0).groupby(df[by]).transform('sum')
    return df[cols] - num.div(ww.groupby(df[by]).transform('sum'), axis=0)


def bayes_bootstrap(clusters, stat, draws=500, seed=20261115):
    """Bayesian bootstrap over clusters: stat(weights_by_cluster) -> float or tuple, with exponential weights."""
    rng = np.random.default_rng(seed)
    u = pd.unique(clusters)
    out = []
    for _ in range(draws):
        g = pd.Series(rng.exponential(size=len(u)), index=u)
        out.append(stat(pd.Series(clusters).map(g).to_numpy()))
    return np.asarray(out)


def row(label, r, **extra):
    """Flatten an iv()/ols() result for a results CSV."""
    d = {k: v for k, v in r.items() if k != 'model'}
    d['spec'] = label
    d.update(extra)
    return d
