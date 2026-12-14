# Portugal: rent-price elasticities and the one-factor product by spatial scale (13 November 2026; Research_Agenda Path A,
# Reverse_Elasticity_One_Factor "product by spatial scale"), with contract rents from tax records.
# Data (D:/Housing Data/pt_ine_local/raw, SOURCE.md): INE house rental statistics at local level, 0014696 median rent per m2 of
# new lease agreements in the last 12 months (2026 methodology), quarterly 2020Q1-2026Q2; 0014707 number of new leases in the
# last 12 months; INE house price statistics at local level, 0012234 median value per m2 of dwelling sales in the last 12 months
# (2022 methodology, all dwellings), quarterly 2019Q4-2026Q2. Geography: NUTS3 (26), municipalities (308), parishes (INE
# publishes parishes only in the Lisbon and Porto metro areas, Algarve, Setubal peninsula and municipalities over 100,000).
# Design: area x quarter levels. Forward: ln rent on ln price, price instrumented by the same area's ln price 8 quarters
# earlier (non-overlapping 12-month windows, so the sampling noise of the medians is independent). Reverse: ln price on
# ln rent, rent instrumented by its own 8-quarter lag. Product = beta_f x beta_r = squared correlation of the persistent parts.
# Comparisons: parishes within municipality x quarter; municipalities within NUTS3 x quarter; municipalities with quarter
# effects only; NUTS3 with quarter effects only. Unweighted and weighted by the number of new leases.
# Inference: Bayesian bootstrap with exponential weights on clusters (municipality for parishes, NUTS3 for municipalities,
# NUTS2 for NUTS3), 300 draws, on residuals partialled once (an approximation, as in the AHS script); SEs from pyfixest CRV1.
# Limits: medians per m2 are not quality-adjusted beyond floor area; rents are new leases only; parishes cover selected areas.
# Output: intl/portugal/results/pt_scale_product.csv. Run from the project root: py intl/portugal/pt_scale_product.py
import json, numpy as np, pandas as pd, pyfixest as pf, warnings
from pathlib import Path
warnings.filterwarnings('ignore')
R = Path('D:/Housing Data/pt_ine_local/raw'); O = Path(__file__).parent / 'results'; O.mkdir(exist_ok=True)
QN = {'1st': 1, '2nd': 2, '3rd': 3, '4th': 4}

def load(v, val, cat=None):
    d = json.load(open(R / f'series_{v}.json', encoding='utf-8')); rows = []
    for per, recs in d.items():
        w = per.split(); q = int(w[-1]) * 4 + QN[w[0]] - 1
        for r in recs:
            if cat and r.get('dim_3') != cat: continue
            try: x = float(r['valor'])
            except (KeyError, ValueError, TypeError): continue
            rows.append((r['geocod'], q, x))
    return pd.DataFrame(rows, columns=['geo', 't', val])

meta = json.load(open(R / 'meta_0012234.json', encoding='utf-8'))[0]
lev = {c['cat_id']: int(c['categ_nivel']) for k, v in meta['Dimensoes']['Categoria_Dim'][0].items() for c in v if c['dim_num'] == '2'}
P = load('0012234', 'price', 'H1'); Rn = load('0014696', 'rent'); N = load('0014707', 'n_leases')
X = P.merge(Rn, on=['geo', 't']).merge(N, on=['geo', 't'], how='left')
X['level'] = X.geo.map(lev); X = X[X.level.isin([4, 5, 6]) & (X.price > 0) & (X.rent > 0)].copy()
X['lp'], X['lr'] = np.log(X.price), np.log(X.rent)
X['nuts3'] = X.geo.str[:3]; X['muni'] = X.geo.str[:7]; X['nuts2'] = X.geo.str[:2]
L = X[['geo', 't', 'lp', 'lr']].copy(); L['t'] += 8; L = L.rename(columns={'lp': 'lp_lag', 'lr': 'lr_lag'})
X = X.merge(L, on=['geo', 't'], how='inner')
X['w'] = X.n_leases.fillna(X.n_leases.median()).clip(lower=1)
print(X.groupby('level').agg(areas=('geo', 'nunique'), cells=('geo', 'size')), flush=True)

rng = np.random.default_rng(20261113); rows = []
def run(name, d, fe, cl, weighted):
    d = d.dropna(subset=['lp', 'lr', 'lp_lag', 'lr_lag']).reset_index(drop=True)
    kw = dict(vcov={'CRV1': cl}, fixef_rm='singleton')
    if weighted: kw['weights'] = 'w'
    f = pf.feols(f'lr ~ 1 | {fe} | lp ~ lp_lag', data=d, **kw); r = pf.feols(f'lp ~ 1 | {fe} | lr ~ lr_lag', data=d, **kw)
    fs_p = pf.feols(f'lp ~ lp_lag | {fe}', data=d, **kw); fs_r = pf.feols(f'lr ~ lr_lag | {fe}', data=d, **kw)
    # Bayesian bootstrap on FWL residuals
    m = pf.feols(f'sw(lr, lp, lp_lag, lr_lag) ~ 1 | {fe}', data=d, fixef_rm='singleton', vcov='iid', **({'weights': 'w'} if weighted else {}))
    res = {mm._depvar: mm.resid() for mm in m.all_fitted_models.values()}; idx = list(m.all_fitted_models.values())[0]._data.index
    c = d.loc[idx, cl].to_numpy(); u, inv = np.unique(c, return_inverse=True); w0 = d.loc[idx, 'w'].to_numpy() if weighted else np.ones(len(idx))
    draws = []
    for _ in range(300):
        g = rng.exponential(size=len(u))[inv] * w0
        bf = np.sum(g * res['lp_lag'] * res['lr']) / np.sum(g * res['lp_lag'] * res['lp'])
        br = np.sum(g * res['lr_lag'] * res['lp']) / np.sum(g * res['lr_lag'] * res['lr'])
        draws.append(bf * br)
    bf, br = f.coef()['lp'], r.coef()['lr']
    rows.append(dict(comparison=name, weighted=weighted, cells=f._N, areas=d.geo.nunique(), clusters=len(u),
                     beta_f=bf, se_f=f.se()['lp'], beta_r=br, se_r=r.se()['lr'], product=bf * br,
                     product_lo=np.percentile(draws, 2.5), product_hi=np.percentile(draws, 97.5),
                     persist_price=fs_p.coef()['lp_lag'], persist_rent=fs_r.coef()['lr_lag'],
                     ols_rent_on_price=pf.feols(f'lr ~ lp | {fe}', data=d, **kw).coef()['lp']))
    print({k: (round(v, 3) if isinstance(v, float) else v) for k, v in rows[-1].items()}, flush=True)

for wtd in [False, True]:
    run('parishes within municipality x quarter', X[X.level == 6], 'muni^t', 'muni', wtd)
    run('parishes, quarter effects only', X[X.level == 6], 't', 'muni', wtd)
    run('municipalities within NUTS3 x quarter', X[X.level == 5], 'nuts3^t', 'nuts3', wtd)
    run('municipalities, quarter effects only', X[X.level == 5], 't', 'nuts3', wtd)
    run('NUTS3, quarter effects only', X[X.level == 4], 't', 'nuts2', wtd)
pd.DataFrame(rows).to_csv(O / 'pt_scale_product.csv', index=False)
print(pd.DataFrame(rows).round(3).to_string(index=False))
