import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1])); sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
"""Section 6 ("Two markets for one home"): forward and reverse elasticity of the same home and their product, on
standard lets (user decision 2026-11-15: the package reports the verified referee values, not the all-let draft values).

Numbers (referee test t05, intl/referee/r1/t05_gb_nonstandard_lets_bothway/t05_rows.csv; wiki Reverse_Elasticity_One_Factor,
correction of 2026-11-14). Primary row: standard lets (a_std), instrument-only trim, C2, sector x quarter:
houses beta_f 0.418, beta_r 1.279, product 0.535 (0.46 to 0.61), N 5,733; flats 0.418, 1.138, 0.475, N 1,109.
Robustness rows: trims none, ratio (the paper's), pct (PROTOCOL_V2); the full sample (all lets, which gives the draft's
houses 0.43 / 0.79 / 0.34 under the ratio trim); the forward-only rows; and, on standard lets, the split by whether the
home was sold between the two lettings.

This is a cleaned port of the core of t05_main.py restricted to what Section 6 needs. Design as there:
- Pairs: the pre-trim 365-day letting-sale pairs (BUILT/gbladder_pairs365_raw.parquet). Other letting: the latest listing
  of the same UPRN at least 180 days before the pair letting, else the first at least 180 days after (ties by listing_id).
  Other sale: forward rows use the previous category-A sale (more than 365 days before both); two-way rows use the
  previous sale, else the next one.
- Standard lets (a_std): neither the pair letting nor the other letting (where one exists) carries a sharers, students,
  short-let, company-let or bills-included text flag (BUILT/rent_text_flags.parquet).
- Trims, defined once on all pairs before any sample restriction: none; ratio = 1st/99th percentile of ln(rent/price),
  pooled; pct = 1st/99th percentile of ln rent and of ln price within type x letting year; inst = 1st/99th percentile of
  the year-adjusted instrument(s) within type (previous sale for forward rows; other sale and other letting for two-way
  rows). inst is the primary trim because it never selects on the pair's own rent or price (t05 header rule).
- Estimator: 2SLS by Frisch-Waugh-Lovell. ln rent, ln price and the instrument(s) are residualised on the C2 hedonic
  controls, instrument-year effects and sector x quarter effects (singleton cells dropped); forward = ln rent on ln price
  instrumented by the other sale; reverse = ln price on ln rent instrumented by the other letting; both on one sample.
  First-stage F: squared sector-clustered t of the instrument in the residualised first stage.
- Bayesian bootstrap: t05core.py (500 draws, sector weights from seed 20261114 over t05's sector order).
- Owner change: a category-A Land Registry sale of the UPRN strictly between the two letting dates.

Inputs:  BUILT/gbladder_pairs365_raw.parquet (01_build/13_gbladder_pairs.py), BUILT/rent_text_flags.parquet
         (01_build/12_rent_text_flags.py), BUILT/base.parquet, PPD (config); bb_sector_order.csv (this folder)
Outputs: results/03_reverse_elasticity.csv (all rows), results/03_reverse_elasticity_bootdraws.csv (draws of every
         two-way row; the primary rows are sample a_std, trim inst), results/03_home_residuals.parquet (FWL residuals
         of the two-way standard-let rows, read by 02 and 10), results/03_reverse_elasticity_vs_t05.csv (check)
"""
import time
import duckdb, numpy as np, pandas as pd, pyfixest as pf
from config import BUILT, PPD, PROJECT, RESULTS
from t05core import NB, sector_weights, weights_for, moments
import warnings; warnings.filterwarnings('ignore')

T0 = time.time()
def log(*a): print(f'[{time.time() - T0:6.0f}s]', *a, flush=True)
C2 = 'np.log(fa) + C(bedrooms) + C(bathrooms) + C(receptions) + C(floor_g) + C(ageband) + sap + C(built_form) + C(property_type)'
FLC = ['sharers', 'students', 'short_let', 'company_let', 'bills_inc']
NEED = ['fa', 'bedrooms', 'bathrooms', 'receptions', 'floor_g', 'ageband', 'sap', 'built_form', 'property_type', 'lr', 'lp']
c = duckdb.connect(); c.sql("set enable_progress_bar=false; set threads=8; set memory_limit='16GB'")

# ---- 1. pairs, the other letting's record id, text flags, owner change ----
P = pd.read_parquet(BUILT / 'gbladder_pairs365_raw.parquet')
c.sql(f"""create table R as select source_chunk||':'||source_record_number orid, uprn, listing_id, cast(d as date) d, annual_rent
  from '{BUILT / 'base.parquet'}' where market='rent' and uprn is not null and fa between 15 and 1000 and annual_rent between 2000 and 500000
  qualify row_number() over (partition by uprn, listing_id order by d)=1""")
c.register('Pv', P[['rid', 'uprn', 'listing_id', 'd']].assign(d=pd.to_datetime(P.d).dt.date))
prl = c.sql("""select p.rid, r.orid orid_prev, r.annual_rent r_prev_chk from Pv p join R r
               on r.uprn = p.uprn and r.listing_id <> p.listing_id and datediff('day', r.d, p.d) >= 180
               qualify row_number() over (partition by p.rid order by r.d desc, r.listing_id) = 1""").df()
nxl = c.sql("""select p.rid, r.orid orid_next, r.annual_rent r_next_chk from Pv p join R r
               on r.uprn = p.uprn and r.listing_id <> p.listing_id and datediff('day', p.d, r.d) >= 180
               qualify row_number() over (partition by p.rid order by r.d asc, r.listing_id) = 1""").df()
P = P.merge(prl, on='rid', how='left').merge(nxl, on='rid', how='left')
for k in ['prev', 'next']:   # the record ids must point at the other lettings stored in the pair file
    assert np.mean(np.isclose(P[f'r_{k}'], P[f'r_{k}_chk']) | (P[f'r_{k}'].isna() & P[f'r_{k}_chk'].isna())) == 1, k
FL = c.sql(f"select source_chunk||':'||source_record_number fid, {', '.join(FLC)} from '{BUILT / 'rent_text_flags.parquet'}'").df()
FL = FL.drop_duplicates('fid').set_index('fid'); FL['ns'] = FL[FLC].fillna(False).astype(bool).any(axis=1)
for k, col in [('pair', 'rid'), ('prev', 'orid_prev'), ('next', 'orid_next')]:
    P[f'ns_{k}'] = P[col].map(FL.ns)

d = P
for k in ['floor_g', 'ageband', 'built_form', 'property_type']: d[k] = d[k].fillna('na')
d['sap'] = d.sap.fillna(d.sap.median()); d['yq'] = d.q.astype(str)
d['lr'] = np.log(d.annual_rent); d['lp'] = np.log(d.price); d['ly'] = pd.to_datetime(d.d).dt.year
yr = lambda s: pd.to_datetime(s).dt.year.astype('Int64').astype(str)
d['lprev_x'], d['prev_x_year'] = np.log(d.p_prev_x), yr(d.d_prev_x)
d['lnext_x'], d['next_x_year'] = np.log(d.p_next_x), yr(d.d_next_x)
usep = d.r_prev.notna()
d['rz_any'] = np.log(d.r_prev).fillna(np.log(d.r_next)); d['ry_any'] = np.where(usep, yr(d.d_prevlet), yr(d.d_nextlet))
d['pz_any'] = d.lprev_x.fillna(d.lnext_x); d['py_any'] = np.where(d.lprev_x.notna(), d.prev_x_year, d.next_x_year)
d['d_oth'] = pd.to_datetime(np.where(usep, d.d_prevlet, d.d_nextlet))
d['has_oth'] = d.rz_any.notna()
ns_oth = pd.Series(np.where(usep, d.ns_prev, d.ns_next), index=d.index).fillna(False).astype(bool) & d.has_oth
d['S_a'] = ~(d.ns_pair.fillna(False).astype(bool) | ns_oth)
c.sql(f"create table SALES as select try_cast(direct_uprn as bigint) uprn, cast(d as date) d from '{PPD}' where cat='A' and direct_uprn is not null")
c.register('OV', d.loc[d.has_oth, ['rid', 'uprn', 'd', 'd_oth']].assign(d=lambda x: pd.to_datetime(x.d).dt.date, d_oth=lambda x: x.d_oth.dt.date))
oc = c.sql("""select v.rid, max(case when s.d > least(v.d_oth, v.d) and s.d < greatest(v.d_oth, v.d) then 1 else 0 end) oc
              from OV v left join SALES s using (uprn) group by 1""").df()
PR = d.merge(oc, on='rid', how='left'); PR['owner_changed'] = PR.oc.fillna(0).astype(int).astype(bool) & PR.has_oth
log('pairs', len(PR), 'houses standard-let share', round(PR[PR.ptype == 'house'].S_a.mean(), 3))

# ---- 2. trims, defined once on all pairs ----
def pct_keep(v, by):
    g = PR.groupby(by)[v]; return PR[v].between(g.transform(lambda s: s.quantile(.01)), g.transform(lambda s: s.quantile(.99))) | PR[v].isna()
ratio = np.log(100 * PR.annual_rent / PR.price); lo, hi = ratio.quantile([.01, .99])
PR['zadj_prev'] = PR.lprev_x - PR.groupby('prev_x_year').lprev_x.transform('mean')
PR['zadj_pany'] = PR.pz_any - PR.groupby('py_any').pz_any.transform('mean')
PR['zadj_rany'] = PR.rz_any - PR.groupby('ry_any').rz_any.transform('mean')
TR = {'none': np.ones(len(PR), bool), 'ratio': ratio.between(lo, hi).values,
      'pct': (pct_keep('lr', ['ptype', 'ly']) & pct_keep('lp', ['ptype', 'ly'])).values,
      'inst_f': pct_keep('zadj_prev', ['ptype']).values,
      'inst_b': (pct_keep('zadj_pany', ['ptype']) & pct_keep('zadj_rany', ['ptype'])).values}
tmask = lambda trim, dirn: TR[('inst_f' if dirn == 'f' else 'inst_b') if trim == 'inst' else trim]

# ---- 3. estimation ----
SEC, WSEC = sector_weights()
ROWS, DRAWS, RES = [], [], []


def fit(z, dirn, key):
    pz, pyear, rz, ryear = ('lprev_x', 'prev_x_year', None, None) if dirn == 'f' else ('pz_any', 'py_any', 'rz_any', 'ry_any')
    z = z.dropna(subset=list(dict.fromkeys(NEED + ['sector', 'yq'] + [x for x in [pz, pyear, rz, ryear] if x]))).copy()
    z['g'] = z.sector.astype(str) + '|' + z.yq.astype(str)
    for _ in range(5):
        n = z.groupby('g').g.transform('size')
        if (n > 1).all(): break
        z = z[n > 1]
    z = z.reset_index(drop=True)
    rhs = ' + '.join([C2, f'C({pyear})'] + ([f'C({ryear})'] if ryear else []))
    vs = ['lr', 'lp', pz] + ([rz] if rz else [])
    m = pf.feols(f"{' + '.join(vs)} ~ {rhs} | g", data=z, fixef_rm='none', vcov='iid')
    res = {v: np.asarray(m.fetch_model(i, print_fml=False).resid()) for i, v in enumerate(vs)}
    assert all(len(r) == len(z) for r in res.values())
    res = {'lr': res['lr'], 'lp': res['lp'], 'pz': res[pz], 'rz': res.get(rz)}
    gi = pd.factorize(z.g)[0]; ng = gi.max() + 1
    o = moments(res, gi, ng, np.ones(len(z)))
    cl, nc = pd.factorize(z.sector)[0], z.sector.nunique()

    def fstat(endo, inst):
        b = (inst * endo).sum() / (inst * inst).sum(); e = endo - b * inst
        v = (np.bincount(cl, inst * e, nc) ** 2).sum() / (inst * inst).sum() ** 2 * nc / (nc - 1)
        return b, b ** 2 / v
    row = dict(key, N=len(z), n_clusters=nc, **o)
    row['fs_p'], row['F_p'] = fstat(res['lp'], res['pz'])
    if rz: row['fs_r'], row['F_r'] = fstat(res['lr'], res['rz'])
    Wz = weights_for(z.sector.values, SEC, WSEC)
    dr = pd.DataFrame([moments(res, gi, ng, Wz[b]) for b in range(NB)])
    for k in ['bf', 'br', 'ols_f', 'ols_r']:
        if k in dr: row[k + '_lo'], row[k + '_hi'] = np.quantile(dr[k], [.025, .975])
    if rz:
        dr['prod'] = dr.bf * dr.br
        row['product'] = row['bf'] * row['br']; row['prod_lo'], row['prod_hi'] = np.quantile(dr['prod'], [.025, .975])
        row['prod_med'], row['p_br_ge1'] = dr['prod'].median(), (dr.br >= 1).mean()
        DRAWS.append(dr.assign(**key, draw=np.arange(NB)))
        if key['sample'] in ('a_std', 'full'):
            RES.append(pd.DataFrame({**{k: v for k, v in res.items()}, 'g': z.g, 'sector': z.sector, 'owner_changed': z.owner_changed}).assign(**key))
    ROWS.append(row)
    log(key, {k: round(row[k], 3) for k in ['bf', 'br', 'product'] if k in row}, 'N', len(z))


SAMPLES = {'full': lambda x: x, 'a_std': lambda x: x[x.S_a],
           'a|e2 owner changed between lettings': lambda x: x[x.S_a & x.owner_changed],
           'a|e2 no owner change': lambda x: x[x.S_a & ~x.owner_changed]}
for pt in ['house', 'flat']:
    Z = PR[PR.ptype == pt]
    for sname, f in SAMPLES.items():
        for trim in ['none', 'ratio', 'pct', 'inst']:
            for dirn in (['f', 'b'] if sname in ('full', 'a_std') else ['b']):
                zs = f(Z); fit(zs[tmask(trim, dirn)[zs.index.values]], dirn, dict(ptype=pt, sample=sname, direction=dirn, trim=trim))

T = pd.DataFrame(ROWS)
T['primary'] = (T['sample'] == 'a_std') & (T.trim == 'inst') & (T.direction == 'b')
T.to_csv(RESULTS / '03_reverse_elasticity.csv', index=False)
pd.concat(DRAWS).to_csv(RESULTS / '03_reverse_elasticity_bootdraws.csv', index=False)
pd.concat(RES).to_parquet(RESULTS / '03_home_residuals.parquet', index=False)

# ---- 4. check against the t05 rows ----
t5 = pd.read_csv(PROJECT / 'intl/referee/r1/t05_gb_nonstandard_lets_bothway/t05_rows.csv')
t5 = t5[(t5.controls == 'C2') & (t5.fe == 'sector x quarter') & t5.tag.isna()]
cols = ['N', 'n_clusters', 'bf', 'br', 'product', 'prod_lo', 'prod_hi', 'bf_lo', 'bf_hi', 'br_lo', 'br_hi', 'vp', 'vr', 'c_rp', 'c_pr', 'F_p', 'F_r']
M = T.merge(t5, on=['ptype', 'sample', 'direction', 'trim'], how='left', suffixes=('', '_t05'))
chk = M[['ptype', 'sample', 'direction', 'trim', 'primary']].copy()
for k in cols:
    chk[k] = M[k]; chk[k + '_t05'] = M[k + '_t05']
chk['max_abs_diff'] = np.nanmax(np.column_stack([np.abs(M[k] - M[k + '_t05']) for k in cols if k not in ('N', 'n_clusters', 'F_p', 'F_r')]), axis=1)
chk['N_equal'] = M.N == M.N_t05
chk.to_csv(RESULTS / '03_reverse_elasticity_vs_t05.csv', index=False)
log('largest difference from t05 over all rows', chk.max_abs_diff.max(), 'N equal in all rows', bool(chk.N_equal.all()))
print(T[['ptype', 'sample', 'direction', 'trim', 'N', 'bf', 'br', 'product', 'prod_lo', 'prod_hi', 'F_p', 'F_r']].round(3).to_string())
