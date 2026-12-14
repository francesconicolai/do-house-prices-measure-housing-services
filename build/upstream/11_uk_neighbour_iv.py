# top_cheshire_sheppard_admiss.py -- 2026-11-14 (Handbook check follow-up; literal Cheshire-Sheppard admissibility test)
# Question: do nearest-neighbour price instruments, in the form Cheshire and Sheppard (1998) use and Sheppard (1999, Handbook
#   of Regional and Urban Economics vol. 3 ch. 41, pp. 21-22, eq. 3.6; test from Gourieroux and Monfort 1995) describes, pass
#   the admissibility test T x R^2 for the same-home rent-on-price IV, alone and together with the previous- and next-sale
#   instruments? top_handbook_admiss.py used one postcode-mean neighbour instrument and a cluster-robust Hansen J; this
#   script runs the literal homoskedastic statistic with several neighbour instruments so that K > J with neighbours alone.
# Data: data/q1_pairs_365_ext.parquet (pairs, PREV/NEXT from iv_config.py). Preferred sample (Same_Home_IV_Design,
#   referee t05 sample (a)): drop pairs with a sharers, students, short-let, company-let or bills-included flag
#   (rent_text_flags.parquet) at the pair letting or at the other letting of the same UPRN (previous letting at least 180
#   days before, else next at least 180 days after; rule copied from intl/referee/r1/t05_.../t05_main.py).
#   Neighbour pool: all Land Registry category-A sales 2004-2024 (ppd_address_transactions.parquet), ln price demeaned
#   within sector x quarter x PPD type x new build x tenure cells (cells of 2+ sales), as pool (P) in top_handbook_admiss.py.
#   Coordinates: OS Open UPRN 2026-10 (D:/Housing Data/gb_os_open_uprn, OGL), British National Grid metres, for the pair's
#   UPRN and the neighbour's direct UPRN (about 80 percent of PPD sales carry one).
# Neighbour instruments (same property group, same postcode sector, sold within 730 days of the pair's sale, own UPRN,
#   own address key and own transaction excluded):
#   geo  ranked by straight-line distance between UPRN points (ties by days apart): nb1 nearest, nb2 second nearest,
#        nbw inverse-distance weighted mean of up to 5 nearest, weight 1/max(dist, 25 m). Pairs and neighbours without
#        coordinates are not ranked.
#   pct  ranked by same unit postcode first, then sector, then days apart: nb1, nb2, nbw weight 1/max(days, 30).
# Design: lr on lp | baseline controls + instrument-year effects + sector x quarter FE, SEs clustered by sector. Every
#   statistic is computed on FWL residuals (controls, year effects and FE partialled out with pyfixest, numpy afterwards).
#   Instrument sets: N = {nb1, nb2, nbw} (K 3), N + prev (4), N + next (4), prev + next (2), all (5); J = 1 endogenous.
#   (a) own sample of each set (only the year effects of the instruments in the set); (b) common sample with prev, next
#   and all three neighbour instruments, all year effects in every set. For each: 2SLS beta and cluster SE (G/(G-1)
#   factor), first-stage F (homoskedastic with absorbed dof, and cluster-robust Wald/K), Sheppard's T R^2 = T times the R^2
#   of the 2SLS residuals on the partialled instruments (equal to the R^2 on instruments plus exogenous regressors, since
#   the residuals are orthogonal to the latter), chi2(K-J) p-value, and the two-step cluster-robust Hansen J.
#   Cluster bootstrap of T R^2 under the null: Bayesian bootstrap by sector (exp(1) weight per sector, 500 draws) with
#   Hall-Horowitz re-centring (bootstrap moments minus the full-sample moment Z'u/N), weighted 2SLS on the fixed FWL
#   residuals; bootstrap p = share of draws with T R^2* >= T R^2. Independent check: houses, common sample, set "all",
#   T R^2 recomputed from the pyfixest overidentified IV residual regressed on instruments + controls + FE.
# Limits: T R^2 assumes iid homoskedastic errors; with sector clustering it is oversized (chi2 critical values too small),
#   which the bootstrap addresses. The bootstrap keeps the FWL partialling fixed (weights not re-applied to the FE step).
#   Over-identification tests whether the instruments identify the same beta; it cannot separate an exclusion violation
#   from heterogeneous effects (neighbours load on the postcode-shared part of value, own other sales on the home-specific
#   part; if rent responds differently to the two, the test rejects with every instrument valid).
# Output: results/Z_cheshire_sheppard.csv, results/Z_cheshire_sheppard_bootdraws.csv; log logs_cheshire_sheppard.txt.
import duckdb, numpy as np, pandas as pd, pyfixest as pf, warnings, time, sys
from pathlib import Path
from scipy import stats
from iv_config import PAIRS, PREV, PREV_YEAR, NEXT, NEXT_YEAR, PPD
warnings.filterwarnings('ignore'); pd.set_option('display.width', 250); pd.set_option('display.max_columns', 40)
H = Path(__file__).parent; D = Path('D:/Housing Analysis/HOUSING_YIELDS_20261104/data'); O = H / 'results'
UPRN_XY = 'D:/Housing Data/gb_os_open_uprn/extracted/osopenuprn_202610.csv'
LOG = open(H / 'logs_cheshire_sheppard.txt', 'w', encoding='utf-8')
T0 = time.time()
def log(*a):
    s = ' '.join(str(x) for x in a); line = f'[{time.time()-T0:6.0f}s] {s}'; print(line, flush=True); LOG.write(line + '\n'); LOG.flush()
CTRL = 'np.log(fa) + C(bedrooms) + C(bathrooms) + C(receptions) + C(floor_g) + C(ageband) + sap + C(built_form) + C(property_type)'
COLS = ['fa', 'bedrooms', 'bathrooms', 'receptions', 'floor_g', 'ageband', 'sap', 'built_form', 'property_type', 'sector', 'yq', 'lr', 'lp']
FLC = ['sharers', 'students', 'short_let', 'company_let', 'bills_inc']
NBOOT = 500
c = duckdb.connect(); c.sql("set enable_progress_bar=false; set threads=8; set memory_limit='24GB'")
rows = []
def rec(**k):
    rows.append(k); log({a: (round(b, 4) if isinstance(b, float) else b) for a, b in k.items()})

# ---------- 1. pairs and the preferred-sample flag (t05 sample (a)) ----------
c.sql(f"create table PR as select p.*, replace(x.postcode, ' ', '') pc, x.address_key from '{PAIRS}' p left join '{PPD}' x using (tid)")
c.sql(f"""create table RL as select source_chunk||':'||source_record_number orid, uprn, listing_id, cast(d as date) d
   from '{D}/base.parquet' where market='rent' and uprn is not null and fa between 15 and 1000 and annual_rent between 2000 and 500000
   qualify row_number() over (partition by uprn, listing_id order by d) = 1""")
oth = c.sql("""with pv as (select p.rid, r.orid o from PR p join RL r on r.uprn = p.uprn and r.listing_id <> p.listing_id
                 and datediff('day', r.d, cast(p.d as date)) >= 180 qualify row_number() over (partition by p.rid order by r.d desc, r.listing_id) = 1),
               nx as (select p.rid, r.orid o from PR p join RL r on r.uprn = p.uprn and r.listing_id <> p.listing_id
                 and datediff('day', cast(p.d as date), r.d) >= 180 qualify row_number() over (partition by p.rid order by r.d asc, r.listing_id) = 1)
               select p.rid, coalesce(pv.o, nx.o) orid_oth from PR p left join pv using (rid) left join nx using (rid)""").df()
FL = c.sql(f"select source_chunk||':'||source_record_number fid, {', '.join(FLC)} from '{D}/rent_text_flags.parquet'").df().drop_duplicates('fid').set_index('fid')
FL['ns'] = FL[FLC].fillna(False).astype(bool).any(axis=1)
oth['ns_pair'] = oth.rid.map(FL.ns).fillna(False).astype(bool); oth['ns_oth'] = oth.orid_oth.map(FL.ns).fillna(False).astype(bool)
oth['preferred'] = ~(oth.ns_pair | oth.ns_oth)
log('flag coverage pair', round(oth.rid.isin(FL.index).mean(), 4), 'other letting found', round(oth.orid_oth.notna().mean(), 4),
    'preferred share', round(oth.preferred.mean(), 4))

# ---------- 2. neighbour pool with coordinates ----------
c.sql(f"""create table NP0 as select tid, try_cast(direct_uprn as bigint) uprn, address_key, replace(postcode, ' ', '') pc, cast(d as date) d,
     case when ptype = 'F' then 'flat' when ptype in ('D','S','T') then 'house' end grp, ptype, newbuild, tenure, ln(price) lp,
     split_part(postcode, ' ', 1) || ' ' || left(split_part(postcode, ' ', 2), 1) sector
   from '{PPD}' where cat = 'A' and price between 20000 and 10000000 and postcode is not null and year(d) between 2004 and 2024""")
c.sql("""create table NPr as select *, lp - avg(lp) over (partition by sector, year(d), quarter(d), ptype, newbuild, tenure) e,
     count(*) over (partition by sector, year(d), quarter(d), ptype, newbuild, tenure) ncell from NP0 where grp is not null""")
c.sql("create table NEED as select distinct uprn from (select uprn from NPr where uprn is not null union all select uprn from PR)")
c.sql(f"""create table XY as select x.UPRN uprn, x.X_COORDINATE X, x.Y_COORDINATE Y
   from read_csv('{UPRN_XY}', header=true, columns={{'UPRN':'BIGINT','X_COORDINATE':'DOUBLE','Y_COORDINATE':'DOUBLE','LATITUDE':'DOUBLE','LONGITUDE':'DOUBLE'}})
   x semi join NEED n on n.uprn = x.UPRN""")
c.sql("create table NP as select n.*, xy.X, xy.Y from NPr n left join XY xy using (uprn) where n.ncell > 1")
c.sql("create table PRX as select p.rid, p.uprn, p.address_key, p.pc, p.sector, p.ptype, p.tid, cast(p.sd as date) sd, xy.X X0, xy.Y Y0 from PR p left join XY xy using (uprn)")
log('pool sales', c.sql('select count(*) from NP').fetchone()[0], 'with xy', c.sql('select count(X) from NP').fetchone()[0],
    'pairs with xy', c.sql('select avg((X0 is not null)::int) from PRX').fetchone()[0])
c.sql("""create table CAND as select p.rid, n.e, abs(datediff('day', n.d, p.sd)) dt, (n.pc = p.pc) samepc, n.tid ntid,
     sqrt((n.X - p.X0) * (n.X - p.X0) + (n.Y - p.Y0) * (n.Y - p.Y0)) dist
   from PRX p join NP n on n.sector = p.sector and n.grp = p.ptype and n.d between p.sd - interval 730 day and p.sd + interval 730 day
     and n.tid <> p.tid and coalesce(n.uprn, -1) <> p.uprn and coalesce(n.address_key, '') <> coalesce(p.address_key, '#')""")
log('candidate rows', c.sql('select count(*) from CAND').fetchone()[0])
geo = c.sql("""with r as (select rid, e, dist, dt, row_number() over (partition by rid order by dist, dt, ntid) k from CAND where dist is not null
                 qualify k <= 5)
   select rid, max(case when k = 1 then e end) g_nb1, max(case when k = 2 then e end) g_nb2,
          sum(e / greatest(dist, 25)) / sum(1 / greatest(dist, 25)) g_nbw, count(*) g_n, max(case when k = 1 then dist end) g_d1,
          max(case when k = 2 then dist end) g_d2, max(case when k = 1 then dt end) g_t1 from r group by 1""").df()
pct = c.sql("""with r as (select rid, e, dt, samepc, row_number() over (partition by rid order by (not samepc), dt, ntid) k from CAND qualify k <= 5)
   select rid, max(case when k = 1 then e end) p_nb1, max(case when k = 2 then e end) p_nb2,
          sum(e / greatest(dt, 30)) / sum(1 / greatest(dt, 30)) p_nbw, count(*) p_n, max(case when k = 1 then samepc::int end) p_pc1,
          max(case when k = 2 then samepc::int end) p_pc2, max(case when k = 1 then dt end) p_t1 from r group by 1""").df()
S = c.sql('select * from PR').df().merge(oth[['rid', 'preferred']], on='rid', how='left').merge(geo, on='rid', how='left').merge(pct, on='rid', how='left')
for k in ['floor_g', 'ageband', 'built_form', 'property_type']: S[k] = S[k].fillna('na')
S['sap'] = S.sap.fillna(S.sap.median())
for pt in ['house', 'flat']:
    z = S[(S.ptype == pt) & S.preferred]
    log(pt, 'preferred pairs', len(z), 'geo 2+ nb', int(z.g_nb2.notna().sum()), 'median d1/d2 m', z.g_d1.median(), z.g_d2.median(),
        'median days nb1', z.g_t1.median(), '| pct 2+ nb', int(z.p_nb2.notna().sum()), 'nb1/nb2 same postcode', round(z.p_pc1.mean(), 3), round(z.p_pc2.mean(), 3))
S = S[S.preferred.fillna(False).astype(bool)].reset_index(drop=True)

# ---------- 3. estimators on FWL residuals ----------
def prep(z, need):
    z = z.dropna(subset=COLS + need)
    for _ in range(3):
        z = z[z.groupby(['sector', 'yq']).lp.transform('size') > 1]
    return z.reset_index(drop=True)

def resid(z, vars_, extra):
    out = {}; kabs = None
    for v in vars_:
        m = pf.feols(f'{v} ~ {CTRL}{extra} | sector^yq', data=z, fixef_rm='none', vcov='iid')
        r = np.asarray(m.resid()); assert len(r) == len(z); out[v] = r
        if kabs is None: kabs = len(m.coef()) + z.groupby(['sector', 'yq']).ngroups
    return out, kabs

def tsls(y, x, Z):
    x2 = x[:, None]; ZZi = np.linalg.inv(Z.T @ Z); xh = Z @ (ZZi @ (Z.T @ x2))
    b = float((xh[:, 0] @ y) / (xh[:, 0] @ x)); return b, y - x * b, xh[:, 0]

def sheppard_tr2(u, Z):
    """T R^2 of u on [1, Z] (Sheppard 1999 eq. 3.6)."""
    Zc = np.column_stack([np.ones(len(u)), Z]); coef = np.linalg.lstsq(Zc, u, rcond=None)[0]
    e = u - Zc @ coef; r2 = 1 - (e @ e) / np.sum((u - u.mean()) ** 2); return len(u) * r2, r2

def hansen(y, x, Z, g):
    x2 = x[:, None]; b1, u, _ = tsls(y, x, Z)
    ug = pd.DataFrame(Z * u[:, None]).groupby(g).sum().values; Wm = np.linalg.pinv(ug.T @ ug); xZ = x2.T @ Z
    b2 = float(np.linalg.solve(xZ @ Wm @ xZ.T, xZ @ Wm @ (Z.T @ y))); u2 = y - x * b2
    gbar = Z.T @ u2; ug2 = pd.DataFrame(Z * u2[:, None]).groupby(g).sum().values; S2 = np.linalg.pinv(ug2.T @ ug2)
    J = float(gbar @ S2 @ gbar); se2 = float(np.sqrt(1 / (xZ @ S2 @ xZ.T)))
    return b2, se2, J

def first_stage(x, Z, g, kabs):
    N, K = Z.shape; pi = np.linalg.lstsq(Z, x, rcond=None)[0]; v = x - Z @ pi
    ess = np.sum((Z @ pi) ** 2); F_h = (ess / K) / ((v @ v) / (N - K - kabs))
    ZZi = np.linalg.inv(Z.T @ Z); sg = pd.DataFrame(Z * v[:, None]).groupby(g).sum().values; G = sg.shape[0]
    V = ZZi @ (sg.T @ sg) @ ZZi * G / (G - 1); F_c = float(pi @ np.linalg.solve(V, pi)) / K
    return F_h, F_c

def boot_tr2(y, x, Z, g, rng, nb):
    """Bayesian bootstrap by sector of T R^2 with Hall-Horowitz re-centred moments; fixed FWL residuals."""
    N, K = Z.shape; secs, inv = np.unique(g, return_inverse=True); G = len(secs)
    b0, u0, _ = tsls(y, x, Z); m0 = Z.T @ u0 / N
    # sector sums of cross-products
    def ssum(a): return np.stack([np.bincount(inv, weights=a[:, j], minlength=G) for j in range(a.shape[1])], 1)
    Szz = np.zeros((G, K, K))
    for i in range(K):
        for j in range(i, K):
            s = np.bincount(inv, weights=Z[:, i] * Z[:, j], minlength=G); Szz[:, i, j] = s; Szz[:, j, i] = s
    Szy, Szx = ssum(Z * y[:, None]), ssum(Z * x[:, None])
    syy, sxy, sxx = [np.bincount(inv, weights=a, minlength=G) for a in (y * y, x * y, x * x)]
    ns = np.bincount(inv, minlength=G).astype(float)
    out = np.empty(nb)
    for r in range(nb):
        w = rng.exponential(size=G); W = w @ ns
        A = np.linalg.inv(np.einsum('g,gij->ij', w, Szz) / W)
        gy = w @ Szy / W - m0; gx = w @ Szx / W
        b = float((gx @ A @ gy) / (gx @ A @ gx)); gs = gy - gx * b
        uu = (w @ syy - 2 * b * (w @ sxy) + b * b * (w @ sxx)) / W
        # residual variance of the re-centred problem: E_w[u^2] minus the squared mean moment is negligible; use E_w[u^2]
        out[r] = N * float(gs @ A @ gs) / uu
    return out

SETS = {'N': ['nb1', 'nb2', 'nbw'], 'N+prev': ['nb1', 'nb2', 'nbw', 'prev'], 'N+next': ['nb1', 'nb2', 'nbw', 'next'],
        'prev+next': ['prev', 'next'], 'all': ['nb1', 'nb2', 'nbw', 'prev', 'next']}
SINGLES = {'prev': ['prev'], 'next': ['next'], 'nb1': ['nb1'], 'nb2': ['nb2'], 'nbw': ['nbw']}
rng = np.random.default_rng(20261114)
draws = []
def run(z, R, kabs, ivmap, sets, pt, nbdef, block, boot=True):
    g = z.sector.values; y, x = R['lr'], R['lp']; G = len(np.unique(g))
    for name, ivs in sets.items():
        Z = np.column_stack([R[ivmap[k]] for k in ivs]); K = Z.shape[1]
        b, u, xh = tsls(y, x, Z)
        sg = pd.Series(xh * u).groupby(g).sum().values; se = float(np.sqrt(sg @ sg * G / (G - 1)) / (xh @ x))
        F_h, F_c = first_stage(x, Z, g, kabs)
        row = dict(ptype=pt, nb_def=nbdef, block=block, set=name, instruments='+'.join(ivs), N=len(z), clusters=G, K=K, J_endog=1,
                   beta=b, se=se, fs_F_homosk=F_h, fs_F_cluster=F_c)
        if K > 1:
            tr2, r2 = sheppard_tr2(u, Z); df = K - 1
            b2, se2, J = hansen(y, x, Z, g)
            row.update(R2=r2, TR2=tr2, TR2_df=df, TR2_p_chi2=stats.chi2.sf(tr2, df), chi2_crit95=stats.chi2.ppf(.95, df),
                       beta_gmm2=b2, se_gmm2=se2, hansenJ=J, hansenJ_p=stats.chi2.sf(J, df))
            if boot:
                bd = boot_tr2(y, x, Z, g, rng, NBOOT)
                row.update(TR2_boot_p=float(np.mean(bd >= tr2)), TR2_boot_q50=np.quantile(bd, .5), TR2_boot_q90=np.quantile(bd, .9),
                           TR2_boot_q95=np.quantile(bd, .95), TR2_boot_q99=np.quantile(bd, .99), TR2_boot_mean=bd.mean())
                draws.append(pd.DataFrame(dict(ptype=pt, nb_def=nbdef, block=block, set=name, draw=np.arange(NBOOT), TR2_star=bd)))
        rec(**row)

for pt in ['house', 'flat']:
    for nbdef, pre in [('geo', 'g_'), ('pct', 'p_')]:
        b = S[S.ptype == pt].copy()
        for k in ['nb1', 'nb2', 'nbw']: b[k] = b[pre + k]
        ivmap = {'prev': PREV, 'next': NEXT, 'nb1': 'nb1', 'nb2': 'nb2', 'nbw': 'nbw'}
        # (a) own sample of each set
        for name, ivs in {**SETS, **SINGLES}.items():
            if nbdef == 'pct' and not any(k.startswith('nb') for k in ivs): continue   # own-sample prev/next rows do not depend on nbdef
            cols = [ivmap[k] for k in ivs]; yrs = ([PREV_YEAR] if 'prev' in ivs else []) + ([NEXT_YEAR] if 'next' in ivs else [])
            z = prep(b, cols + yrs + (['nb2'] if any(k.startswith('nb') for k in ivs) else []))
            extra = ''.join(f' + C({v})' for v in yrs)
            R, kabs = resid(z, ['lr', 'lp'] + cols, extra)
            run(z, R, kabs, ivmap, {name: ivs}, pt, nbdef, 'own sample', boot=(name in SETS))
        # (b) common sample
        z = prep(b, [PREV, NEXT, PREV_YEAR, NEXT_YEAR, 'nb1', 'nb2', 'nbw'])
        if len(z) < 300: log('skip common', pt, nbdef, len(z)); continue
        R, kabs = resid(z, ['lr', 'lp', PREV, NEXT, 'nb1', 'nb2', 'nbw'], f' + C({PREV_YEAR}) + C({NEXT_YEAR})')
        run(z, R, kabs, ivmap, {**SETS, **SINGLES}, pt, nbdef, 'common sample')
        # ---------- independent check: houses, geo, common sample, set "all" ----------
        if pt == 'house' and nbdef == 'geo':
            ivs = [PREV, NEXT, 'nb1', 'nb2', 'nbw']; ex = f' + C({PREV_YEAR}) + C({NEXT_YEAR})'
            m = pf.feols(f'lr ~ {CTRL}{ex} | sector^yq | lp ~ {" + ".join(ivs)}', data=z, fixef_rm='none', vcov={'CRV1': 'sector'})
            u = np.asarray(m.resid())
            a = pf.feols(f'u ~ {" + ".join(ivs)} + {CTRL}{ex} | sector^yq', data=z.assign(u=u), fixef_rm='none', vcov='iid')
            e = np.asarray(a.resid()); r2 = 1 - (e @ e) / np.sum((u - u.mean()) ** 2)
            # explicit Sargan form u'Pz u / (u'u/T) on FWL residuals, by hand
            Zf = np.column_stack([R[v] for v in ivs]); b_h, u_h, _ = tsls(R['lr'], R['lp'], Zf)
            sarg = (u_h @ Zf @ np.linalg.solve(Zf.T @ Zf, Zf.T @ u_h)) / ((u_h @ u_h) / len(u_h))
            mine = [r for r in rows if r['ptype'] == 'house' and r['nb_def'] == 'geo' and r['block'] == 'common sample' and r['set'] == 'all'][0]
            rec(ptype=pt, nb_def=nbdef, block='CHECK', set='all', instruments='pyfixest IV resid on Z + controls | FE', N=len(z),
                beta=m.coef()['lp'], se=m.se()['lp'], R2=r2, TR2=len(z) * r2, check_sargan_form=sarg, check_main_TR2=mine['TR2'],
                check_main_beta=mine['beta'], check_absdiff=abs(len(z) * r2 - mine['TR2']))
        pd.DataFrame(rows).to_csv(O / 'Z_cheshire_sheppard.csv', index=False)
        if draws: pd.concat(draws).to_csv(O / 'Z_cheshire_sheppard_bootdraws.csv', index=False)

R_ = pd.DataFrame(rows); R_.to_csv(O / 'Z_cheshire_sheppard.csv', index=False)
pd.concat(draws).to_csv(O / 'Z_cheshire_sheppard_bootdraws.csv', index=False)
show = ['ptype', 'nb_def', 'block', 'set', 'N', 'K', 'beta', 'se', 'fs_F_homosk', 'fs_F_cluster', 'TR2', 'TR2_df', 'TR2_p_chi2', 'TR2_boot_p',
        'TR2_boot_q95', 'chi2_crit95', 'hansenJ', 'hansenJ_p']
txt = R_[[c_ for c_ in show if c_ in R_]].round(4).to_string(index=False); print(txt); LOG.write(txt + '\n')
log('done')
