"""Helpers for the same-home two-way estimates of Section 6 (port of the estimation core of referee test t05,
intl/referee/r1/t05_gb_nonstandard_lets_bothway/t05_main.py). Not a step of its own; imported by 01, 02 and 10.

Bayesian bootstrap: 500 draws, one exponential(1) weight per postcode sector, from numpy default_rng(20261114) over the
sector order of t05 (first appearance in BUILT/gbladder_pairs365_raw.parquet, shipped as bb_sector_order.csv). The same
weight matrix is shared by every row, so differences between rows can be taken draw by draw. In each draw the residuals
are re-demeaned by the comparison cell with the weights; control and year slopes stay at their full-sample values (the
approximation used by t05 and gb_ladder.py).
"""
import pathlib
import numpy as np
import pandas as pd

HERE = pathlib.Path(__file__).resolve().parent
NB, SEED = 500, 20261114


def sector_weights():
    """(sector index, NB x n weight matrix) exactly as t05: WSEC = default_rng(20261114).exponential(1, (NB, n))."""
    sec = pd.Index(pd.read_csv(HERE / 'bb_sector_order.csv').sector)
    return sec, np.random.default_rng(SEED).exponential(1.0, (NB, len(sec)))


def weights_for(sectors, sec_index, W):
    """NB x N weights for observations in `sectors`; sectors missing from the shipped order (only after a rebuild of the
    pair file) get their own draws from a separate generator, so the shipped sectors keep their t05 weights."""
    ci = sec_index.get_indexer(sectors)
    if (ci < 0).any():
        new = pd.Index(sorted(set(np.asarray(sectors)[ci < 0])))
        W = np.hstack([W, np.random.default_rng(SEED + 1).exponential(1.0, (W.shape[0], len(new)))])
        ci = np.where(ci < 0, len(sec_index) + new.get_indexer(sectors), ci)
    return W[:, ci]


def demean(v, gi, ng, w):
    return v - (np.bincount(gi, w * v, ng) / np.bincount(gi, w, ng))[gi]


def moments(res, gi, ng, w):
    """Weighted moments of the FWL residuals (lr, lp and the instruments pz, rz) after weighted re-demeaning by cell.
    Returns the t05 estimates (bf, br, vp, vr, c_rp, c_pr, ols_f, ols_r) and the total variances of lr and lp."""
    y, x = demean(res['lr'], gi, ng, w), demean(res['lp'], gi, ng, w); sw = w.sum(); o = {}
    o['ols_f'] = (w * y * x).sum() / (w * x * x).sum(); o['ols_r'] = (w * y * x).sum() / (w * y * y).sum()
    o['var_lr'] = (w * y * y).sum() / sw; o['var_lp'] = (w * x * x).sum() / sw
    if res.get('pz') is not None:
        zp = demean(res['pz'], gi, ng, w)
        o['bf'] = (w * y * zp).sum() / (w * x * zp).sum(); o['vp'] = (w * x * zp).sum() / sw; o['c_rp'] = (w * y * zp).sum() / sw
    if res.get('rz') is not None:
        zr = demean(res['rz'], gi, ng, w)
        o['br'] = (w * x * zr).sum() / (w * y * zr).sum(); o['vr'] = (w * y * zr).sum() / sw; o['c_pr'] = (w * x * zr).sum() / sw
    return o
