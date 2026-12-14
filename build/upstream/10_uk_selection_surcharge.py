# top_selection_surcharge.py -- 2026-11-16. Does selection into the let-and-sold sample move beta? Two tests that use the
# April 2016 3 percent stamp-duty surcharge on additional homes as a shifter of which homes landlords buy.
# Background: in sectors with a high 2013-15 landlord-buyer share, landlord purchases fell by about 40 percent after
#   April 2016 while relative prices moved under 1 percent ([[Landlord_Sorting_And_Surcharge]]). Landlords buy high-yield
#   houses, so the surcharge changes which houses enter the rented stock, and the letting-sale pairs, without changing the
#   houses. If the pair sample's beta reflected selection on the rent-price residual, it should move with that shift.
# Exposure E_z: 2013-2015 landlord-buyer share of houses in the postcode sector (data/cl_sales.parquet, sectors with 30+
#   sales), standardised; as in clientele_tests.py. post = date on or after 2016-04-01.
# Test 1 (selection first stage): sales of houses 2013-2020 in cl_sales with a UPRN; outcomes (a) landlord buyer,
#   (b) the sale enters the 365-day pairs. LPM on E_z x post with sector and quarter FE, SEs by sector.
# Test 2 (beta shift): pair 2SLS (houses, paper spec: C2 controls, sector x quarter FE, previous-sale IV with
#   instrument-year effects), lettings 2013-2020, with lp x post, lp x E_z and lp x post x E_z instrumented by the same
#   interactions of the instrument (with post by letting date, post and post x E_z are absorbed by sector x letting-quarter
#   FE; with post by sale date they enter as controls; fixed 2026-11-16 after a first run omitted them). Run on all pairs
#   and on bought-then-let pairs (sale before letting), the margin the surcharge acts on. Post defined by the sale date.
# Test 3 (control function): probit of entering the pairs on E_z x post (excluded), E_z, sale year, LA type (code prefix), EPC traits
#   (ln floor area, age band, built form) on the sale sample of Test 1; inverse Mills ratio added to the pair 2SLS.
#   Second-stage SEs do not account for the estimated first step.
# Output: results/Z_selection_surcharge.csv, log logs_selection_surcharge.txt.
import duckdb, numpy as np, pandas as pd, pyfixest as pf, warnings, time
import statsmodels.api as sm
from scipy.stats import norm
from pathlib import Path
from iv_config import PAIRS, PREV, PREV_YEAR
warnings.filterwarnings('ignore'); pd.set_option('display.width', 250)
H = Path(__file__).parent; D = Path('D:/Housing Analysis/HOUSING_YIELDS_20261104/data'); O = H / 'results'
LOG = open(H / 'logs_selection_surcharge.txt', 'w', encoding='utf-8'); T0 = time.time()
def log(*a):
    s = ' '.join(str(x) for x in a); line = f'[{time.time()-T0:6.0f}s] {s}'; print(line, flush=True); LOG.write(line + '\n'); LOG.flush()
C2 = 'np.log(fa) + C(bedrooms) + C(bathrooms) + C(receptions) + C(floor_g) + C(ageband) + sap + C(built_form) + C(property_type)'
kw = dict(vcov={'CRV1': 'sector'}, fixef_rm='singleton')

def iv_multi(z, ys, xs, zs, ctrl):
    """2SLS with several endogenous regressors on FWL residuals (controls + FE partialled with pyfixest), sector-clustered SEs."""
    z = z.reset_index(drop=True)
    for _ in range(3): z = z[z.groupby(['sector', 'yq']).lr.transform('size') > 1].reset_index(drop=True)
    R = {}
    for v in [ys] + xs + zs:
        m = pf.feols(f'{v} ~ {ctrl} | sector^yq', data=z, fixef_rm='none', vcov='iid'); r = np.asarray(m.resid()); assert len(r) == len(z); R[v] = r
    y = R[ys]; X = np.column_stack([R[v] for v in xs]); Z = np.column_stack([R[v] for v in zs])
    Xh = Z @ np.linalg.lstsq(Z, X, rcond=None)[0]; b = np.linalg.solve(Xh.T @ X, Xh.T @ y); u = y - X @ b
    g = z.sector.values; S = pd.DataFrame(Xh * u[:, None]).groupby(g).sum().values; G = S.shape[0]
    A = np.linalg.inv(Xh.T @ X); V = A @ (S.T @ S) @ A.T * G / (G - 1)
    return dict(zip(xs, b)), dict(zip(xs, np.sqrt(np.diag(V)))), len(z)
rows = []
def rec(**k): rows.append(k); log({a: (round(b, 4) if isinstance(b, float) else b) for a, b in k.items()})
c = duckdb.connect(); c.sql("set enable_progress_bar=false; set threads=8; set memory_limit='24GB'")

# exposure
sa = c.sql(f"select sector, buyer from '{D}/cl_sales.parquet' where ptype='house' and buyer <> 'social' and year(d) between 2013 and 2015").df()
Ex = sa.assign(l=(sa.buyer == 'landlord')).groupby('sector').l.agg(['mean', 'size'])
Ex = Ex[Ex['size'] >= 30]['mean'].rename('E').reset_index(); Ex['E_z'] = (Ex.E - Ex.E.mean()) / Ex.E.std()
log('sectors with exposure', len(Ex), 'mean share', round(Ex.E.mean(), 4), 'sd', round(Ex.E.std(), 4))

P = pd.read_parquet(PAIRS); P = P[P.ptype == 'house'].copy()
pair_tids = set(P.tid)

# ---------- Test 1 ----------
S = c.sql(f"""select s.tid, s.uprn, s.sector, cast(s.d as date) d, s.buyer, s.lad23cd, e.fa, coalesce(e.age_g,'na') age_g, coalesce(e.built_form,'na') built_form
   from '{D}/cl_sales.parquet' s left join '{D}/ms_stock.parquet' e using (uprn)
   where s.ptype='house' and s.buyer <> 'social' and s.uprn is not null and year(s.d) between 2013 and 2020""").df()
S = S.merge(Ex[['sector', 'E_z']], on='sector')
S['post'] = (pd.to_datetime(S.d) >= '2016-04-01').astype(float); S['Epost'] = S.E_z * S.post
S['landlord'] = (S.buyer == 'landlord').astype(float); S['inpair'] = S.tid.isin(pair_tids).astype(float)
S['qt'] = pd.to_datetime(S.d).dt.to_period('Q').astype(str); S['year'] = pd.to_datetime(S.d).dt.year.astype(str)
for yv in ['landlord', 'inpair']:
    m = pf.feols(f'{yv} ~ Epost | sector + qt', data=S, vcov={'CRV1': 'sector'})
    pre = S.loc[S.post == 0, yv].mean()
    rec(test='1 selection first stage', outcome=yv, term='E_z x post', estimate=m.coef()['Epost'], se=m.se()['Epost'], N=m._N, pre_mean=pre,
        note='LPM, sector + quarter FE')
# by year, for a picture of timing (rows, not a plot)
for y in range(2013, 2021):
    if y == 2015: continue
    S[f'E{y}'] = S.E_z * (S.year == str(y))
m = pf.feols('inpair ~ ' + ' + '.join(f'E{y}' for y in range(2013, 2021) if y != 2015) + ' | sector + qt', data=S, vcov={'CRV1': 'sector'})
for y in range(2013, 2021):
    if y == 2015: continue
    rec(test='1 selection by year', outcome='inpair', term=f'E_z x {y} (base 2015)', estimate=m.coef()[f'E{y}'], se=m.se()[f'E{y}'], N=m._N)

# ---------- Test 2 ----------
for k in ['floor_g', 'ageband', 'built_form', 'property_type']: P[k] = P[k].fillna('na')
P['sap'] = P.sap.fillna(P.sap.median())
P = P.merge(Ex[['sector', 'E_z']], on='sector')
P = P[pd.to_datetime(P.d).dt.year.between(2013, 2020)].dropna(subset=[PREV]).rename(columns={PREV: 'zz', PREV_YEAR: 'zyear'}).reset_index(drop=True)
P['bought_then_let'] = pd.to_datetime(P.sd) < pd.to_datetime(P.d)
for timing in ['letting', 'sale']:
    P['post'] = (pd.to_datetime(P.d if timing == 'letting' else P.sd) >= '2016-04-01').astype(float)
    for v, src in [('lp', 'lp'), ('zz', 'zz')]:
        P['pe'] = P.post * P.E_z
        P[f'{v}_p'] = P[src] * P.post; P[f'{v}_e'] = P[src] * P.E_z; P[f'{v}_pe'] = P[src] * P.post * P.E_z
    for samp, z in [('all pairs', P), ('bought then let', P[P.bought_then_let])]:
        z = z.reset_index(drop=True)
        m0 = pf.feols(f'lr ~ {C2} + C(zyear) | sector^yq | lp ~ zz', data=z, **kw)
        if timing == 'letting' and samp == 'all pairs':
            b1, s1, n1 = iv_multi(z, 'lr', ['lp'], ['zz'], f'{C2} + C(zyear)')
            rec(test='check', term='helper vs pyfixest beta', estimate=float(b1['lp']), se=float(s1['lp']), N=n1, note=f'pyfixest {m0.coef()["lp"]:.4f} ({m0.se()["lp"]:.4f})')
        bb, ss, nn = iv_multi(z, 'lr', ['lp', 'lp_p', 'lp_e', 'lp_pe'], ['zz', 'zz_p', 'zz_e', 'zz_pe'], f'{C2} + C(zyear)' + ('' if timing == 'letting' else ' + post + pe'))
        rec(test='2 beta shift', sample=samp, post_by=timing, term='beta (no interactions)', estimate=m0.coef()['lp'], se=m0.se()['lp'], N=m0._N)
        for t_ in ['lp', 'lp_p', 'lp_e', 'lp_pe']:
            rec(test='2 beta shift', sample=samp, post_by=timing, term=t_, estimate=float(bb[t_]), se=float(ss[t_]), N=nn)
        # pre and post betas separately, for reading
        for pv in [0, 1]:
            zz_ = z[z.post == pv].reset_index(drop=True)
            mm = pf.feols(f'lr ~ {C2} + C(zyear) | sector^yq | lp ~ zz', data=zz_, **kw)
            rec(test='2 beta by period', sample=samp, post_by=timing, term=f'post={pv}', estimate=mm.coef()['lp'], se=mm.se()['lp'], N=mm._N)

# ---------- Test 3 ----------
S3 = S.dropna(subset=['fa']).copy(); S3 = S3[S3.fa.between(15, 1000)]
S3['region'] = S3.lad23cd.fillna('na').str[:3]
X = pd.get_dummies(S3[['year', 'age_g', 'built_form', 'region']].astype(str), drop_first=True, dtype=float)
X['lfa'] = np.log(S3.fa.values); X['E_z'] = S3.E_z.values; X['Epost'] = S3.Epost.values
X = sm.add_constant(X)
pr = sm.Probit(S3.inpair.values, X.values).fit(disp=0, maxiter=200)
cols = list(X.columns); j = cols.index('Epost')
rec(test='3 control function', term='probit Epost', estimate=float(pr.params[j]), se=float(pr.bse[j]), N=len(S3), note=f'z = {pr.params[j] / pr.bse[j]:.2f}; pair share {S3.inpair.mean():.4f}')
xb = X.values @ pr.params; S3['imr'] = norm.pdf(xb) / norm.cdf(xb)
P2 = P.merge(S3[['tid', 'imr']], on='tid', how='inner').reset_index(drop=True)
m0 = pf.feols(f'lr ~ {C2} + C(zyear) | sector^yq | lp ~ zz', data=P2, **kw)
m1 = pf.feols(f'lr ~ {C2} + C(zyear) + imr | sector^yq | lp ~ zz', data=P2, **kw)
rec(test='3 control function', term='beta without IMR (same rows)', estimate=m0.coef()['lp'], se=m0.se()['lp'], N=m0._N)
rec(test='3 control function', term='beta with IMR', estimate=m1.coef()['lp'], se=m1.se()['lp'], N=m1._N)
rec(test='3 control function', term='IMR coefficient', estimate=m1.coef()['imr'], se=m1.se()['imr'], N=m1._N, note=f'sd of IMR in pairs {P2.imr.std():.4f}')
# IMR interacted with the price, so selection may change the slope itself
P2['lp_imr'] = P2.lp * (P2.imr - P2.imr.mean()); P2['zz_imr'] = P2.zz * (P2.imr - P2.imr.mean())
bb, ss, nn = iv_multi(P2, 'lr', ['lp', 'lp_imr'], ['zz', 'zz_imr'], f'{C2} + C(zyear) + imr')
rec(test='3 control function', term='beta with IMR and lp x IMR (at mean IMR)', estimate=float(bb['lp']), se=float(ss['lp']), N=nn)
rec(test='3 control function', term='lp x IMR', estimate=float(bb['lp_imr']), se=float(ss['lp_imr']), N=nn)
R = pd.DataFrame(rows); R.to_csv(O / 'Z_selection_surcharge.csv', index=False)
txt = R.round(4).to_string(index=False); print(txt); LOG.write(txt + '\n'); log('done')
