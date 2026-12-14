# top_full_stock_ts2sls.py -- 2026-11-16. Does the let-and-sold sample select beta? Two-sample IV on the full stock.
# Question (user, 2026-11-16): the GB same-home design uses homes both let and sold within 365 days. Is that sample selected,
#   and can the wider stock be used? The rent of a never-let home is never observed, so its beta cannot be estimated
#   without a model. What the wider stock can do: (i) estimate the reduced form on every let home, not only those sold
#   near the letting; (ii) estimate the first stage on every sold home, including homes never let; (iii) compare the pieces
#   across subsets. beta = RF / FS (two-sample IV; Angrist-Krueger 1992, Inoue-Solon 2010) is valid when the first stage is
#   the same in the rent and price samples, which is testable across subsets.
# Instruments (both enter with the same definition in every sample):
#   prev  ln price of the latest category-A sale of the same home at least 365 days before the observation date t
#         (letting date for rents, sale date for prices), with instrument-year effects. Sales 1995-2026 linked to the UPRN
#         through the address key, as in top_full_sample.py.
#   nbpc  leave-own-home-out mean, within the home's unit postcode, of demeaned ln prices of other houses' category-A
#         sales 2004-2024 (demeaned within sector x quarter x PPD type x new build x tenure cells of 2+ sales, as in
#         top_cheshire_sheppard_admiss.py). Needs no sale of the home itself, so it reaches never-sold rentals. At least 2
#         other sales. Own sales are excluded by direct UPRN and by every address key linked to the home.
# Samples, houses (England and Wales), t from 2009-01-01 to 2021-06-30, EPC traits from data/ms_stock.parquet:
#   rent side (L): the first Zoopla rental listing of each house with a UPRN (annual rent 2000-500000, floor area 15-1000).
#     L_pair    houses in the 365-day letting-sale pairs (data/q1_pairs_365_ext.parquet)
#     L_sold    other lets of houses with any category-A sale 1995-2026
#     L_never   lets of houses with no category-A sale linked (nbpc only)
#   price side (S): one category-A sale per house (first in window), price 20000-10000000.
#     S_pair    the pair sales
#     S_let     other sales of houses ever let (any Zoopla rental listing, or an EPC certificate with rented tenure)
#     S_never   sales of houses never let (no Zoopla rental listing and no rented EPC certificate); 40 percent sample
# Controls (E): ln floor area, EPC habitable rooms (capped 8), age band, SAP, built form, EPC property type, all from EPC,
#   so identical in every sample. Not the paper's C2 (which adds rental-listing bedrooms, bathrooms, receptions, floor);
#   the pair 2SLS is reported under both. FE sector x quarter of t. Each subset is residualised separately (FWL with
#   pyfixest, singletons dropped), then RF = sum(ry rz)/sum(rz^2), FS = sum(rp rz)/sum(rz^2), beta_ij = RF_i / FS_j.
# Inference: Bayesian bootstrap over postcode sectors, the same exponential weight for a sector in every sample (500
#   draws), FWL residuals held fixed (convention of top_cheshire_sheppard_admiss.py).
# Trims: ln rent and ln price residual p0.5/p99.5 within each subset after residualisation on the controls; the pair
#   2SLS uses the pair file's own trim.
# Output: results/Z_full_stock_ts2sls.csv (pieces and ratios), results/Z_full_stock_ts2sls_samples.csv (sample
#   descriptives), log logs_full_stock_ts2sls.txt.
import duckdb, numpy as np, pandas as pd, pyfixest as pf, warnings, time
from pathlib import Path
from iv_config import PAIRS, PREV, PREV_YEAR, PPD
warnings.filterwarnings('ignore'); pd.set_option('display.width', 250); pd.set_option('display.max_columns', 40)
H = Path(__file__).parent; D = Path('D:/Housing Analysis/HOUSING_YIELDS_20261104/data'); O = H / 'results'
LOG = open(H / 'logs_full_stock_ts2sls.txt', 'w', encoding='utf-8'); T0 = time.time()
def log(*a):
    s = ' '.join(str(x) for x in a); line = f'[{time.time()-T0:6.0f}s] {s}'; print(line, flush=True); LOG.write(line + '\n'); LOG.flush()
E = 'np.log(fa) + C(rooms_g) + C(age_g) + sap + C(built_form) + C(property_type)'
C2 = 'np.log(fa) + C(bedrooms) + C(bathrooms) + C(receptions) + C(floor_g) + C(ageband) + sap + C(built_form) + C(property_type)'
NBOOT = 500; rng = np.random.default_rng(20261116)
c = duckdb.connect(); c.sql("set enable_progress_bar=false; set threads=8; set memory_limit='28GB'")

# ---------- 1. sales linked to homes, EPC traits, let-ever flag ----------
c.sql(f"""create table PA as select tid, try_cast(direct_uprn as bigint) uprn, address_key, cast(d as date) d, price, ptype ppd_type,
   newbuild, tenure, replace(postcode, ' ', '') pc, split_part(postcode, ' ', 1) || ' ' || left(split_part(postcode, ' ', 2), 1) sector
   from '{PPD}' where cat='A' and price between 20000 and 10000000""")
c.sql("create table PK as select distinct uprn, address_key from PA where uprn is not null and address_key is not null")
c.sql("""create table SA1 as select distinct uprn, d, price from (
           select k.uprn, a.d, a.price from PK k join PA a on a.address_key = k.address_key
           union all select uprn, d, price from PA where uprn is not null)""")
c.sql(f"""create table EPC as select uprn, ptype, property_type, coalesce(built_form,'na') built_form, fa,
   coalesce(cast(least(rooms, 8) as varchar), 'na') rooms_g, coalesce(age_g,'na') age_g, sap
   from '{D}/ms_stock.parquet' where ptype='house' and fa between 15 and 1000""")
c.sql(f"""create table LETEVER as select distinct uprn from (
   select uprn from '{D}/base.parquet' where market='rent' and uprn is not null
   union all select uprn from '{D}/epc_tenure.parquet' where tenure in ('rented (private)','rented (social)'))""")
c.sql(f"create table PAIRU as select distinct uprn from '{PAIRS}' where ptype='house'")
c.sql(f"create table PAIRT as select distinct tid from '{PAIRS}' where ptype='house'")

# ---------- 2. rent side ----------
c.sql(f"""create table L0 as select uprn, sector, cast(d as date) t, annual_rent from '{D}/base.parquet'
   where market='rent' and ptype='house' and uprn is not null and fa between 15 and 1000 and annual_rent between 2000 and 500000
     and d between '2009-01-01' and '2021-06-30' and sector is not null
   qualify row_number() over (partition by uprn order by d) = 1""")
c.sql("""create table L as select l.*, e.* exclude (uprn), ln(annual_rent) y,
   case when l.uprn in (select uprn from PAIRU) then 'L_pair'
        when l.uprn in (select uprn from SA1) then 'L_sold' else 'L_never' end grp
   from L0 l join EPC e using (uprn)""")
# ---------- 3. price side ----------
c.sql("""create table S0 as select a.tid, e.uprn, a.sector, a.d t, a.price from PA a join EPC e on e.uprn = a.uprn
   where a.d between '2009-01-01' and '2021-06-30' and a.ppd_type in ('D','S','T') and a.sector is not null
   qualify row_number() over (partition by e.uprn order by a.d, a.tid) = 1""")
c.sql("""create table S as select s.*, e.* exclude (uprn), ln(price) y,
   case when s.tid in (select tid from PAIRT) then 'S_pair'
        when s.uprn in (select uprn from LETEVER) then 'S_let' else 'S_never' end grp
   from S0 s join EPC e using (uprn)
   where s.tid in (select tid from PAIRT) or s.uprn in (select uprn from LETEVER) or hash(s.uprn) % 5 < 2""")
for t in ['L', 'S']:
    log(t, c.sql(f"select grp, count(*) from {t} group by 1 order by 1").fetchall())

# ---------- 4. instruments ----------
for t in ['L', 'S']:
    c.sql(f"""create table {t}P as select x.uprn, ln(s.price) prev, year(s.d) prev_year from {t} x join SA1 s on s.uprn = x.uprn
       and datediff('day', s.d, x.t) >= 365 qualify row_number() over (partition by x.uprn order by s.d desc) = 1""")
c.sql("""create table NPr as select tid, uprn, address_key, pc, lp - avg(lp) over (partition by sector, year(d), quarter(d), ppd_type, newbuild, tenure) e,
     count(*) over (partition by sector, year(d), quarter(d), ppd_type, newbuild, tenure) ncell
   from (select *, ln(price) lp from PA where ppd_type in ('D','S','T') and year(d) between 2004 and 2024 and pc is not null)""")
c.sql("create table NP as select * from NPr where ncell > 1")
c.sql("create table PCS as select pc, sum(e) se, count(*) n from NP group by 1")
c.sql("create table HOMES as select distinct uprn from (select uprn from L union all select uprn from S)")
c.sql("create table HPC as select h.uprn, coalesce(e.pc, '') pc0 from HOMES h left join (select distinct uprn, pc from NP where uprn is not null) e using (uprn)")
# own sales of each home: by direct UPRN or by any address key linked to it
c.sql("""create table OWN as select h.uprn, n.pc, sum(n.e) se_own, count(*) n_own from HOMES h join (
           select distinct h2.uprn, n2.tid from HOMES h2 join NP n2 on n2.uprn = h2.uprn
           union select distinct k.uprn, n3.tid from HOMES h3 join PK k on k.uprn = h3.uprn join NP n3 on n3.address_key = k.address_key) o
         on o.uprn = h.uprn join NP n on n.tid = o.tid group by 1, 2""")
c.sql(f"""create table HPC2 as select distinct uprn, pc from (
   select l.uprn, b.pc from L l join (select uprn, any_value(pc) pc from '{D}/base.parquet' where market='rent' and uprn is not null group by 1) b using (uprn)
   union all select s.uprn, a.pc from S s join PA a on a.tid = s.tid)""")
c.sql("""create table NB as select h.uprn, (p.se - coalesce(o.se_own, 0)) / (p.n - coalesce(o.n_own, 0)) nbpc, p.n - coalesce(o.n_own, 0) nb_n
   from (select uprn, any_value(pc) pc from HPC2 group by 1) h join PCS p using (pc) left join OWN o on o.uprn = h.uprn and o.pc = h.pc
   where p.n - coalesce(o.n_own, 0) >= 2""")
log('NB homes', c.sql('select count(*), avg(nb_n) from NB').fetchall())

LD = c.sql("select x.*, p.prev, p.prev_year, n.nbpc, n.nb_n from L x left join LP p using (uprn) left join NB n using (uprn)").df()
SD = c.sql("select x.*, p.prev, p.prev_year, n.nbpc, n.nb_n from S x left join SP p using (uprn) left join NB n using (uprn)").df()
for d in (LD, SD):
    d['sap'] = d.sap.fillna(d.sap.median()); d['yq'] = pd.to_datetime(d.t).dt.to_period('Q').astype(str)
    d['prev_year'] = d.prev_year.astype('Int64').astype(str)

# ---------- 5. FWL pieces ----------
def fwl(z, iv, extra):
    z = z.dropna(subset=['y', iv]).reset_index(drop=True)
    for _ in range(3): z = z[z.groupby(['sector', 'yq']).y.transform('size') > 1].reset_index(drop=True)
    out = {}
    for v in ['y', iv]:
        m = pf.feols(f'{v} ~ {E}{extra} | sector^yq', data=z, fixef_rm='none', vcov='iid')
        r = np.asarray(m.resid()); assert len(r) == len(z); out[v] = r
    keep = (out['y'] > np.quantile(out['y'], .005)) & (out['y'] < np.quantile(out['y'], .995))
    return pd.DataFrame(dict(sector=z.sector.values[keep], ry=out['y'][keep], rz=out[iv][keep]))

pieces = {}
desc = []
for iv, extra, Lg, Sg in [('prev', ' + C(prev_year)', ['L_pair', 'L_sold'], ['S_pair', 'S_let', 'S_never']),
                          ('nbpc', '', ['L_pair', 'L_sold', 'L_never'], ['S_pair', 'S_let', 'S_never'])]:
    sets = {g: LD[LD.grp == g] for g in Lg} | {'L_all': LD[LD.grp.isin(Lg)]} | {g: SD[SD.grp == g] for g in Sg} | {'S_all': SD}
    for nm, z in sets.items():
        r = fwl(z, iv, extra); pieces[(iv, nm)] = r
        zz = z.dropna(subset=[iv])
        desc.append(dict(instrument=iv, sample=nm, N=len(r), sectors=r.sector.nunique(), median_value_or_rent=float(np.exp(zz.y).median()),
                         mean_fa=zz.fa.mean(), share_detached=(zz.built_form == 'Detached').mean(), mean_sap=zz.sap.mean()))
        log(iv, nm, 'N', len(r), 'slope', round(float(r.ry @ r.rz / (r.rz @ r.rz)), 4))

# ---------- 6. ratios and joint Bayesian bootstrap over sectors ----------
secs = np.unique(np.concatenate([p.sector.values for p in pieces.values()])); sid = {s: i for i, s in enumerate(secs)}; G = len(secs)
agg = {}
for k, p in pieces.items():
    ix = p.sector.map(sid).values
    agg[k] = (np.bincount(ix, p.ry * p.rz, G), np.bincount(ix, p.rz * p.rz, G))
W = rng.exponential(size=(NBOOT, G))
def slope(k, w=None):
    a, b = agg[k]; return (a.sum() / b.sum()) if w is None else (w @ a) / (w @ b)
rows = []
for k in pieces:
    bd = slope(k, W); rows.append(dict(kind='piece', instrument=k[0], rent_sample=k[1] if k[1].startswith('L') else '', price_sample=k[1] if k[1].startswith('S') else '',
                                       estimate=slope(k), boot_se=bd.std(), lo95=np.quantile(bd, .025), hi95=np.quantile(bd, .975), N=len(pieces[k])))
for iv in ['prev', 'nbpc']:
    Ls = [k[1] for k in pieces if k[0] == iv and k[1].startswith('L')]; Ss = [k[1] for k in pieces if k[0] == iv and k[1].startswith('S')]
    for l in Ls:
        for s in Ss:
            bd = slope((iv, l), W) / slope((iv, s), W); est = slope((iv, l)) / slope((iv, s))
            rows.append(dict(kind='ratio RF/FS', instrument=iv, rent_sample=l, price_sample=s, estimate=est, boot_se=bd.std(),
                             lo95=np.quantile(bd, .025), hi95=np.quantile(bd, .975), N=len(pieces[(iv, l)]) + len(pieces[(iv, s)])))
    # differences that test the two-sample assumption: FS of never-let vs pair sales; RF of other lets vs pair lets
    for a_, b_ in [('S_never', 'S_pair'), ('S_let', 'S_pair'), ('S_never', 'S_let'), ('L_sold', 'L_pair'), ('L_never', 'L_pair'), ('L_never', 'L_sold')]:
        if (iv, a_) in pieces and (iv, b_) in pieces:
            bd = slope((iv, a_), W) - slope((iv, b_), W)
            rows.append(dict(kind='difference', instrument=iv, rent_sample=a_ if a_.startswith('L') else '', price_sample=a_ if a_.startswith('S') else '',
                             note=f'{a_} minus {b_}', estimate=slope((iv, a_)) - slope((iv, b_)), boot_se=bd.std(), lo95=np.quantile(bd, .025), hi95=np.quantile(bd, .975)))
    # beta on the full stock relative to the pair-sample ratio
    if (iv, 'S_all') in pieces:
        bd = slope((iv, 'L_all'), W) / slope((iv, 'S_all'), W) - slope((iv, 'L_pair'), W) / slope((iv, 'S_pair'), W)
        rows.append(dict(kind='difference', instrument=iv, note='L_all/S_all minus L_pair/S_pair', estimate=slope((iv, 'L_all')) / slope((iv, 'S_all')) - slope((iv, 'L_pair')) / slope((iv, 'S_pair')),
                         boot_se=bd.std(), lo95=np.quantile(bd, .025), hi95=np.quantile(bd, .975)))

# ---------- 7. benchmark: same-home 2SLS on the pairs, C2 and E controls ----------
P = pd.read_parquet(PAIRS); P = P[P.ptype == 'house']
P = P.merge(c.sql("select uprn, rooms_g, age_g, property_type ept, built_form ebf from EPC").df(), on='uprn', how='left')
for k in ['floor_g', 'ageband', 'built_form', 'property_type']: P[k] = P[k].fillna('na')
P['sap'] = P.sap.fillna(P.sap.median())
nb = c.sql("select uprn, nbpc from NB").df(); P = P.merge(nb, on='uprn', how='left')
kw = dict(vcov={'CRV1': 'sector'}, fixef_rm='singleton')
for ctrl_nm, ctrl, zc, zy in [('C2', C2, PREV, f' + C({PREV_YEAR})'), ('E', E.replace('C(property_type)', 'C(ept)').replace('C(built_form)', 'C(ebf)'), PREV, f' + C({PREV_YEAR})'),
                              ('C2', C2, 'nbpc', ''), ('E', E.replace('C(property_type)', 'C(ept)').replace('C(built_form)', 'C(ebf)'), 'nbpc', '')]:
    z = P.dropna(subset=[zc, 'rooms_g']).rename(columns={zc: 'zz'}).reset_index(drop=True)
    m = pf.feols(f'lr ~ {ctrl}{zy} | sector^yq | lp ~ zz', data=z, **kw)
    fs = pf.feols(f'lp ~ zz + {ctrl}{zy} | sector^yq', data=z, **kw)
    rows.append(dict(kind='pair 2SLS', instrument='prev' if zc == PREV else 'nbpc', note=f'controls {ctrl_nm}', estimate=m.coef()['lp'], boot_se=m.se()['lp'],
                     N=m._N, fs=fs.coef()['zz'], fs_F=fs.tstat()['zz'] ** 2))
R = pd.DataFrame(rows); R.to_csv(O / 'Z_full_stock_ts2sls.csv', index=False)
pd.DataFrame(desc).to_csv(O / 'Z_full_stock_ts2sls_samples.csv', index=False)
txt = R.round(4).to_string(index=False); print(txt); LOG.write(txt + '\n')
txt = pd.DataFrame(desc).round(3).to_string(index=False); print(txt); LOG.write(txt + '\n')
log('done')
