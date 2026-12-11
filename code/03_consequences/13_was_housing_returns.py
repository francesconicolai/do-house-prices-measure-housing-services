# Housing returns of owner-occupier households under constant versus market-rent yields: Wealth and Assets Survey round 7
# (2018-2020), England and Wales. 10 November 2026. Question: studies of the return-wealth gradient (Fagereng, Guiso,
# Malacrino and Pistaferri 2020, Econometrica) impute one net rent yield to every owner-occupied home. Within similar
# homes rent rises only about 0.4 percent per 1 percent of value and dearer homes appreciate more slowly. How does the
# HOUSEHOLD housing return, and its gradient across deciles of net wealth and income, change between the rules?
#
# Design.
#  Sample: WAS round 7 households in England and Wales (UKDS SN 7215, EUL, D:/Housing Data/uk_ukds/; unit records stay
#   on E:, outputs are weighted aggregates only). Owners = 'Own it outright' or 'Buying with mortgage', self-reported value
#   of the main residence above GBP 10,000, dwelling type known. Weights R7xshhwgt throughout.
#  Cell: region x type (detached, semi, terraced, flat) x bedrooms (1..6+), as in top_was_households.py. resid = ln V minus
#   the weighted cell mean of ln V. The EUL stops at region, so resid mixes location within the region with home quality.
#  Housing return, percent a year, gross of costs, excluding the location trend (common to every rule, see below):
#   A   constant yield: y0 for every home, y0 = sum R / sum V over the GB owner stock (2019, market-rent construction of
#       top_measurement.py, about 4.35 percent gross; FGMP use 2.88 net). Return = y0.
#   B1  market-rent yield, b = 0.41: y = k_cell exp((b - 1) resid), k_cell set so the value-weighted cell yield is y0
#       (so A and B differ only within cells). B075 the same with b = 0.75 (across-LA elasticity, upper bracket).
#   B2  level-specific b: houses by the household's weighted value quintile among WAS owners, baseline-control national
#       quintile IV betas from results/Z_measurement_levels_beta.csv (0.33, 0.33, 0.38, 0.45, 0.58); flats the pooled
#       0.47 because their quintile SEs exceed 0.1 (same fallback as top_measurement_levels.py).
#   C2  B2 plus the appreciation gradient: + 100 b_app resid, b_app = -0.0265 houses, -0.0321 flats (slope of annual log
#       growth on the persistent within-sector premium). Applied to the whole WAS residual, which also contains location
#       and reporting noise, so it overstates the appreciation gradient (upper bound in size).
#   D   GB-stock-calibrated version of C for the WAS geography. On the 4.11M owner homes of the 2019 stock
#       (data/ms_stock_values.parquet) the same kind of residual is built (ln V minus the mean within region x type x
#       habitable rooms), and within those cells the market-rent yield 100 R/V and the premium appreciation
#       100 b_app phat are regressed on it, by houses/flats. D = y0 + lambda resid (s_yield + s_app), with
#       lambda = var(stock residual) / var(WAS residual) (classical-error reliability of the self-reported value, capped
#       at 1). D therefore uses what a region-cell residual actually implies for yields and appreciation in GB data, not
#       the within-sector elasticity applied to a coarser residual.
#  Location trend: realised 2009-2021 repeat-sales trend by sector (replicates intl/tests/fagereng/fgmp_housing_returns.py),
#   its within-cell slope on the stock residual and its region x type means are reported as a separate component. FGMP's
#   hedonic capital gain contains location, so this component is common to all rules; it changes levels, not the
#   differences between rules. Rules X+loc add it (within-cell slope x lambda resid, plus the region x type mean).
#   The trend is realised 2009-2021 growth, a proxy for expected appreciation, and London-driven between regions.
#  Sorts: deciles among owners of (i) net wealth excluding pensions (net property + net financial wealth, the closest WAS
#   analogue of FGMP net worth), (ii) total wealth (WAS, includes pensions and physical wealth), (iii) equivalised net
#   income BHC. Also deciles among ALL households of net wealth excluding pensions, with the change in the net-worth
#   return implied by each rule relative to A: sum(w V (r_rule - r_A)) / sum(w NW) by decile (other returns held fixed;
#   renters contribute zero; rules with +loc are compared with A+loc), and the housing share of gross non-pension wealth.
#  Inference: Bayesian bootstrap over households (Dirichlet(1) multipliers on the survey weights, 400 draws), redoing cell
#   means, quintiles, normalisation and deciles in each draw; stock calibration held fixed. The EUL has no PSU or strata,
#   so the intervals ignore the clustered design and are too narrow.
# Outputs: results/Z_was_housing_returns_deciles.csv (decile means by rule and sort), results/Z_was_housing_returns_gradients.csv
#  (top minus bottom and housing-heavy contrasts with bootstrap intervals), results/Z_was_housing_returns_networth.csv
#  (all-household net-wealth deciles), results/Z_was_housing_returns_calibration.csv (stock slopes, lambda, y0).
#  Log: logs_was_housing_returns.txt. Run from the project root with `py top_was_housing_returns.py`.
import numpy as np, pandas as pd, duckdb, warnings, time, sys
from pathlib import Path
warnings.filterwarnings('ignore'); pd.set_option('display.width', 300); pd.set_option('display.max_columns', 60)
H = Path(__file__).parent; O = H / 'results'; D = Path('D:/Housing Analysis/HOUSING_YIELDS_20261104/data')
LOGF = open(H / 'logs_was_housing_returns.txt', 'w', encoding='utf-8')
T0 = time.time()
def log(*a):
    s = f'[{time.time()-T0:6.0f}s] ' + ' '.join(str(x) for x in a); print(s, flush=True); LOGF.write(s + '\n'); LOGF.flush()
assert Path('D:/Housing Data/uk_ukds').exists() and D.exists(), 'E: not mounted'
B_APP = {'house': -0.0265, 'flat': -0.0321}
NBOOT = 400; rng = np.random.default_rng(20261110)

# ---------------- 1. GB stock calibration ----------------
c = duckdb.connect(); c.sql("set enable_progress_bar=false; set threads=8; set memory_limit='24GB'")
X = c.sql(f"""with a as (select uprn, d, price, newbuild, lag(d) over w d1, lag(price) over w p1, lag(newbuild) over w nb1
               from '{D}/ms_sales.parquet' where price between 20000 and 10000000 window w as (partition by uprn order by d))
   select a.d1, a.p1, a.d d2, a.price p2, s.ptype, s.sector, s.district
   from a join '{D}/ms_stock.parquet' s using (uprn)
   where a.d1 is not null and a.d - a.d1 > 365 and a.nb1 <> 'Y' and s.ptype in ('house', 'flat') and year(a.d1) >= 2009""").df()
X['T'] = (pd.to_datetime(X.d2) - pd.to_datetime(X.d1)).dt.days / 365.25; X['g'] = np.log(X.p2 / X.p1) / X['T']
X['cell'] = X.ptype + pd.to_datetime(X.d1).dt.year.astype(str) + pd.to_datetime(X.d2).dt.year.astype(str)
GT = {}
for pt in ['house', 'flat']:
    z = X[X.ptype == pt].copy(); lo, hi = z.g.quantile([.005, .995]); z = z[z.g.between(lo, hi)]
    nat = np.log(z.p2 / z.p1).sum() / z['T'].sum(); z['r'] = z.g - z.groupby('cell').g.transform('mean')
    def shrink(df, key):
        gg = df.groupby(key).r.agg(['mean', 'var', 'size']); s2w = df.r.var()
        tau2 = max(gg['mean'].var() - (s2w / gg['size']).mean(), 1e-8); gg['w'] = tau2 / (tau2 + s2w / gg['size']); return gg
    gd = shrink(z, 'district'); gd['eff'] = gd.w * gd['mean']
    gs = shrink(z.assign(r=z.r - z.district.map(gd.eff)), 'sector')
    sec_d = z.drop_duplicates('sector').set_index('sector').district
    gs['eff'] = gs.w * gs['mean'] + sec_d.reindex(gs.index).map(gd.eff).to_numpy()
    GT[pt] = dict(nat=nat, sec=gs.eff, dist=gd.eff); log(pt, 'location trend national', round(nat, 4), 'pairs', len(z))
del X
S = pd.read_parquet(D / 'ms_stock_values.parquet', columns=['tenure', 'ptype', 'ons_type', 'region', 'sector', 'district', 'rooms_c', 'V', 'R', 'phat'])
S = S[(S.tenure == 'owner') & S.ptype.isin(['house', 'flat'])].reset_index(drop=True)
y0 = 100 * S.R.sum() / S.V.sum()
S['type4'] = S.ons_type.replace({'semi': 'semi-detached', 'maisonette': 'flat'}); S = S[S.type4.isin(['detached', 'semi-detached', 'terraced', 'flat'])].copy()
S['gl'] = np.nan
for pt in ['house', 'flat']:
    m = S.ptype == pt; g = GT[pt]
    S.loc[m, 'gl'] = 100 * (g['nat'] + S.loc[m, 'sector'].map(g['sec']).fillna(S.loc[m, 'district'].map(g['dist'])).fillna(0.0))
S['lv'] = np.log(S.V); S['cell'] = S.region + '|' + S.type4 + '|' + S.rooms_c.astype(str)
S['e'] = S.lv - S.groupby('cell').lv.transform('mean')
S['yA'] = 100 * S.R / S.V; S['appP'] = 100 * S.ptype.map(B_APP) * S.phat; S['lR'] = np.log(S.R)
def within_slope(df, y, x='e', by='cell'):
    yd = df[y] - df.groupby(by)[y].transform('mean'); xd = df[x] - df.groupby(by)[x].transform('mean')
    return float((yd * xd).sum() / (xd ** 2).sum())
CAL = []
for pt in ['house', 'flat']:
    z = S[S.ptype == pt]
    row = dict(ptype=pt, N=len(z), sd_e=float(z.e.std()), slope_yield=within_slope(z, 'yA'), slope_premium_app=within_slope(z, 'appP'),
               slope_location_trend=within_slope(z, 'gl'), b_eff_lnR=within_slope(z, 'lR'), slope_phat=within_slope(z, 'phat'))
    CAL.append(row); log('stock calibration', {k: (round(v, 4) if isinstance(v, float) else v) for k, v in row.items()})
CAL = pd.DataFrame(CAL).set_index('ptype')
LOC_RT = S.groupby(['region', 'type4']).gl.mean()      # between-cell location trend, region x type
# stock decile table of the within-cell residual (shape check of linearity)
S['edec'] = pd.qcut(S.e.rank(method='first'), 10, labels=False) + 1
SD = S.groupby(['ptype', 'edec']).agg(e=('e', 'mean'), yA_dev=('yA', 'mean'), appP=('appP', 'mean'), gl=('gl', 'mean')).reset_index()
SD['yA_dev'] -= S.yA.mean(); log('stock within-cell residual deciles (houses)\n' + SD[SD.ptype == 'house'].round(3).to_string())
del S

# ---------------- 2. WAS round 7 ----------------
WD = Path('D:/Housing Data/uk_ukds/raw/was/7215_was_w1-5_r5-8/extracted_stata/UKDA-7215-stata/stata/stata13_se')
F = WD / 'was_round_7_hhold_eul_march_2022.dta'
NUM = ['hvaluer7_i', 'R7xshhwgt', 'HBedrmr7', 'TotWlthR7', 'HPropWR7', 'HFINWNTR7_Sum', 'HFINWR7_SUM', 'DVPropertyR7', 'netequincann_BHCR7', 'HMortGR7']
CAT = ['ten1r7', 'accomr7', 'hsetyper7', 'gorr7']
d = pd.read_stata(F, columns=NUM + CAT, convert_categoricals=False); lab = pd.read_stata(F, columns=CAT, convert_categoricals=True)
for k in CAT: d[k] = lab[k].astype(str)
d = d[d.gorr7 != 'Scotland'].reset_index(drop=True)
for k in NUM: d[k] = pd.to_numeric(d[k], errors='coerce')
d['w'] = d.R7xshhwgt; d['V'] = d.hvaluer7_i
d['type4'] = np.where(d.accomr7.str.startswith('Flat'), 'flat', d.hsetyper7.str.split(' ').str[0].str.lower())
d.loc[~d.type4.isin(['flat', 'detached', 'semi-detached', 'terraced']), 'type4'] = np.nan
d['beds'] = d.HBedrmr7.clip(1, 6).astype('Int64').astype(str)
d['own'] = d.ten1r7.isin(['Own it outright', 'Buying with mortgage']) & (d.V > 10000) & d.type4.notna()
d['NW'] = d.HPropWR7 + d.HFINWNTR7_Sum                       # net wealth excluding pensions and physical wealth
d['GW'] = d.DVPropertyR7 + d.HFINWR7_SUM                     # gross non-pension wealth (property + gross financial)
d = d[d.w > 0].reset_index(drop=True)
log('E&W households', len(d), 'owners', int(d.own.sum()), 'weighted owners', round(d.w[d.own].sum()))
own_idx = np.where(d.own)[0]
o = d.loc[own_idx].reset_index(drop=True)
o['cell'] = o.gorr7 + '|' + o.type4 + '|' + o.beds.astype(str); cell_code = pd.factorize(o.cell)[0]
o['ptype'] = np.where(o.type4 == 'flat', 'flat', 'house'); isflat = (o.ptype == 'flat').to_numpy()
lv = np.log(o.V.to_numpy()); V = o.V.to_numpy()
bq = pd.read_csv(O / 'Z_measurement_levels_beta.csv'); bq = bq[bq.controls == 'baseline']
def qbetas(pt):
    t = bq[bq.ptype == pt].set_index('split'); pooled = t.loc['pooled', 'beta']
    return np.array([t.loc[f'national quintile {g}', 'beta'] if t.loc[f'national quintile {g}', 'se'] < 0.1 else pooled for g in range(1, 6)])
BQ_H, BQ_F = qbetas('house'), qbetas('flat'); log('level betas houses', BQ_H.round(3), 'flats', BQ_F.round(3))
bapp = np.where(isflat, B_APP['flat'], B_APP['house'])
s_y = np.where(isflat, CAL.loc['flat', 'slope_yield'], CAL.loc['house', 'slope_yield'])
s_p = np.where(isflat, CAL.loc['flat', 'slope_premium_app'], CAL.loc['house', 'slope_premium_app'])
s_g = np.where(isflat, CAL.loc['flat', 'slope_location_trend'], CAL.loc['house', 'slope_location_trend'])
sd_stock = np.where(isflat, CAL.loc['flat', 'sd_e'], CAL.loc['house', 'sd_e'])
loc_bt = np.array([LOC_RT.get((r, t), np.nan) for r, t in zip(o.gorr7, o.type4)])
SORTS_OWN = {'net wealth excl. pensions': o.NW.to_numpy(), 'total wealth': o.TotWlthR7.to_numpy(), 'equivalised income BHC': o.netequincann_BHCR7.to_numpy()}
NW_all = d.NW.to_numpy()

def wdec(x, w, k=10):
    ok = ~np.isnan(x); out = np.full(len(x), np.nan); i = np.argsort(x[ok]); cw = np.cumsum(w[ok][i]) / w[ok].sum()
    r = np.empty(ok.sum()); r[i] = np.minimum(np.floor(cw * k - 1e-12) + 1, k); out[ok] = r; return out
def cellmean(x, w, code):
    return (np.bincount(code, weights=w * x) / np.bincount(code, weights=w))[code]

def compute(wo, wall, detail=False):
    """wo: weights of owners; wall: weights of all households. Returns dict of rule arrays and decile tables."""
    resid = lv - cellmean(lv, wo, cell_code)
    vq = wdec(V, wo, 5).astype(int) - 1
    b_lev = np.where(isflat, BQ_F[vq], BQ_H[vq])
    lam = {}
    for pt, m in [('house', ~isflat), ('flat', isflat)]:
        v_was = np.average(resid[m] ** 2, weights=wo[m]); lam[pt] = min(1.0, CAL.loc[pt, 'sd_e'] ** 2 / v_was)
    lam_i = np.where(isflat, lam['flat'], lam['house'])
    def myield(b, res):
        raw = np.exp((b - 1) * res); k = y0 * np.bincount(cell_code, weights=wo * V)[cell_code] / np.bincount(cell_code, weights=wo * V * raw)[cell_code]
        return k * raw
    r = {'A': np.full(len(V), y0), 'B1': myield(0.41, resid), 'B075': myield(0.75, resid), 'B2': myield(b_lev, resid)}
    r['C2'] = r['B2'] + 100 * bapp * resid
    r['B2_shrunk'] = myield(b_lev, lam_i * resid); r['C2_shrunk'] = r['B2_shrunk'] + 100 * bapp * lam_i * resid
    r['D'] = y0 + lam_i * resid * (s_y + s_p)
    r['D_yield_only'] = y0 + lam_i * resid * s_y
    r['loc_within'] = lam_i * resid * s_g; r['loc_between'] = loc_bt
    loc = r['loc_within'] + r['loc_between']          # common location trend, added to each rule
    for q in ['A', 'B2', 'C2_shrunk', 'D']: r[q + '+loc'] = r[q] + loc
    aux = dict(resid=resid, b_lev=b_lev, lam=lam)
    return r, aux

RULES = ['A', 'B1', 'B075', 'B2', 'C2', 'B2_shrunk', 'C2_shrunk', 'D', 'D_yield_only', 'loc_within', 'loc_between', 'A+loc', 'B2+loc', 'C2_shrunk+loc', 'D+loc']
MAIN = ['A', 'B1', 'B2', 'C2', 'D']
def tables(wo, wall, r, aux, keep=False):
    out, net = [], []
    for sname, x in SORTS_OWN.items():
        dec = wdec(x, wo)
        for k in range(1, 11):
            m = dec == k; ww = wo[m]
            row = dict(sort=sname, decile=k, N=int(m.sum()), weight=ww.sum(), mean_value=np.average(V[m], weights=ww), mean_resid=np.average(aux['resid'][m], weights=ww),
                       mean_b_lev=np.average(aux['b_lev'][m], weights=ww), V_over_NW=(ww * V[m]).sum() / (ww * o.NW.to_numpy()[m]).sum())
            for q in RULES: row[q] = np.average(r[q][m], weights=ww); row[q + '_vw'] = np.average(r[q][m], weights=ww * V[m])
            out.append(row)
    # all-household net-wealth deciles
    dec_all = wdec(NW_all, wall); dec_own = dec_all[own_idx]
    for k in range(1, 11):
        m_all = dec_all == k; m = dec_own == k; ww = wo[m]
        row = dict(decile=k, N_households=int(m_all.sum()), N_owners=int(m.sum()), owner_share=wo[m].sum() / wall[m_all].sum(),
                   housing_share_gross_nonpension_wealth=(ww * V[m]).sum() / (wall[m_all] * d.GW.to_numpy()[m_all]).sum(),
                   V_over_NW=(ww * V[m]).sum() / (wall[m_all] * NW_all[m_all]).sum())
        for q in MAIN + ['C2_shrunk', 'B075', 'A+loc', 'D+loc', 'C2_shrunk+loc']:
            row['housing_return_' + q] = np.average(r[q][m], weights=ww) if m.sum() else np.nan
            base = 'A+loc' if q.endswith('+loc') else 'A'      # +loc rules are compared with A+loc
            row['networth_change_vs_A_' + q] = (ww * V[m] * (r[q][m] - r[base][m])).sum() / (wall[m_all] * NW_all[m_all]).sum()
        net.append(row)
    return pd.DataFrame(out), pd.DataFrame(net)

wo0 = o.w.to_numpy(); wall0 = d.w.to_numpy()
r0, aux0 = compute(wo0, wall0); T, N = tables(wo0, wall0, r0, aux0)
log('reliability lambda (stock var / WAS var of the cell residual)', {k: round(v, 3) for k, v in aux0['lam'].items()},
    'WAS resid SD', round(np.sqrt(np.average(aux0['resid'] ** 2, weights=wo0)), 3))
log('mean level beta by WAS value quintile', pd.Series(aux0['b_lev']).groupby(wdec(V, wo0, 5)).mean().round(3).to_dict())

def contrasts(T, N):
    g = {}
    for sname in SORTS_OWN:
        t = T[T['sort'] == sname].set_index('decile')
        for q in RULES:
            g[(sname, 'D10 minus D1', q)] = t.loc[10, q] - t.loc[1, q]
            g[(sname, 'D9 minus D2', q)] = t.loc[9, q] - t.loc[2, q]
            g[(sname, 'D10 minus D1 (value-weighted)', q)] = t.loc[10, q + '_vw'] - t.loc[1, q + '_vw']
    n = N.set_index('decile')
    for q in MAIN + ['C2_shrunk', 'B075', 'A+loc', 'D+loc', 'C2_shrunk+loc']:
        g[('all-household net wealth', 'D9 minus D5 (housing-heavy), housing return', q)] = n.loc[9, 'housing_return_' + q] - n.loc[5, 'housing_return_' + q]
        g[('all-household net wealth', 'D10 minus D5, housing return', q)] = n.loc[10, 'housing_return_' + q] - n.loc[5, 'housing_return_' + q]
        g[('all-household net wealth', 'D9 minus D5, net-worth return change vs A', q)] = n.loc[9, 'networth_change_vs_A_' + q] - n.loc[5, 'networth_change_vs_A_' + q]
        g[('all-household net wealth', 'D10 minus D5, net-worth return change vs A', q)] = n.loc[10, 'networth_change_vs_A_' + q] - n.loc[5, 'networth_change_vs_A_' + q]
    return g
G0 = contrasts(T, N)
BS = []
for bdraw in range(NBOOT):
    m = rng.exponential(size=len(d)); wall = wall0 * m; wo = wall[own_idx]
    r, aux = compute(wo, wall); Tb, Nb = tables(wo, wall, r, aux); BS.append(contrasts(Tb, Nb))
    if bdraw % 100 == 0: log('bootstrap draw', bdraw)
BSd = pd.DataFrame(BS)
GR = []
for key, est in G0.items():
    # rule A is constant, so every other rule's contrast is also its difference from A
    v = BSd[key].to_numpy(); GR.append(dict(sort=key[0], contrast=key[1], rule=key[2], estimate=est, boot_lo=np.nanpercentile(v, 2.5), boot_hi=np.nanpercentile(v, 97.5), boot_sd=np.nanstd(v)))
GR = pd.DataFrame(GR)
T.to_csv(O / 'Z_was_housing_returns_deciles.csv', index=False); N.to_csv(O / 'Z_was_housing_returns_networth.csv', index=False)
GR.to_csv(O / 'Z_was_housing_returns_gradients.csv', index=False)
CALo = CAL.reset_index(); CALo['y0_percent'] = y0
for pt in ['house', 'flat']: CALo.loc[CALo.ptype == pt, 'lambda_WAS'] = aux0['lam'][pt]
CALo.to_csv(O / 'Z_was_housing_returns_calibration.csv', index=False)
log('y0 (GB owner stock sum R / sum V, percent)', round(y0, 3))
for sname in SORTS_OWN:
    log(f'\nOwners by decile of {sname}: housing return, percent a year (ex location trend)\n' +
        T[T['sort'] == sname][['decile', 'N', 'mean_value', 'mean_resid', 'mean_b_lev', 'V_over_NW'] + RULES].round(3).to_string(index=False))
log('\nAll households by decile of net wealth excl. pensions\n' + N.round(3).to_string(index=False))
log('\nContrasts with Bayesian-bootstrap 95 percent intervals\n' + GR[GR.rule.isin(MAIN + ['B075', 'C2_shrunk', 'loc_within', 'loc_between', 'A+loc', 'D+loc', 'C2_shrunk+loc'])].round(3).to_string(index=False))
log('done'); LOGF.close()
