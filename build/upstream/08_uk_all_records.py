# top_all_records.py -- 2026-11-16. Designs that use (nearly) every Price Paid sale and every Zoopla rental listing.
# User question: can all Price Paid observations and all Zoopla rents be used, not only homes linked and sold near a letting?
# Without the same home in both files, an instrument defined for every record can only be a function of location, time
#   and listed traits, so these designs estimate slopes on components shared within a location, or moments, not the
#   same-home beta. Three designs:
# D1 postcode level, every record. Sales: all category-A PPD sales 2009-01 to 2021-06 (price 20000-10000000) with a
#   postcode; e = ln price demeaned within sector x quarter x PPD type x new build x tenure (cells of 2+). Each sale goes
#   to a random half by hash(tid). Postcode x group (house = D/S/T, flat = F) means of e in each half. Rents: every Zoopla
#   rental listing in data/base.parquet (house or flat, annual rent 2000-500000, 2009-01 to 2021-06, with postcode and
#   sector), linked or not. ln rent on the half-A postcode mean, instrumented by the half-B mean (split-sample IV removes
#   the attenuation from sampling noise in the mean), sector x quarter FE, controls: listing property type (ctrl T) or
#   type and bedrooms (ctrl TB). SEs by sector. Postcodes need 2+ sales in each half (and 5+ as a check).
#   Benchmarks: the same design on the rents of the 365-day pair houses; the same-home pair 2SLS with type-only controls.
# D2 building level, flats. Building = PPD (postcode_n, paon_n, street_n) of flat sales. Strictly linked flat rents
#   (resolved identity; building from the accepted address key; own unit's sales removed from the building means) and
#   loosely linked flat rents (rejected by the matcher only for 'flat_unit_not_observed', a unique candidate building).
#   ln rent on half-A building mean instrumented by the half-B mean, sector x quarter FE, ctrl TB. Buildings need 2+ sales
#   in each half.
# D3 moments, houses, type-only residuals. var(p*) = cov of residual ln prices at consecutive sales of the same PPD
#   address key at least 365 days apart (all sales 2004-2024); var(r*) = cov of residual ln rents at consecutive lettings
#   of the same listing address (resolved identity, else postcode + normalised full address) at least 180 days apart;
#   cov(r, p) = cov of a letting's residual rent with the residual price of a sale of the same linked home at least 365
#   days away (the nearest such). Residuals: ln price within sector x quarter x PPD type (D/S/T); ln rent within sector x
#   quarter x mapped type (D/S/T/other) from Zoopla listing type. beta = cov(r, p)/var(p*); correlation
#   cov/sqrt(var r* var p*). var(p*) from all sales and from the linked homes' own repeat sales. Bayesian bootstrap by
#   sector (200 draws).
# Output: results/Z_all_records.csv, log logs_all_records.txt.
import duckdb, numpy as np, pandas as pd, pyfixest as pf, warnings, time
from pathlib import Path
from iv_config import PAIRS, PREV, PREV_YEAR, PPD
warnings.filterwarnings('ignore'); pd.set_option('display.width', 250); pd.set_option('display.max_columns', 30)
H = Path(__file__).parent; D = Path('D:/Housing Analysis/HOUSING_YIELDS_20261104/data'); O = H / 'results'
LK = 'D:/Housing Analysis/LISTING_TRANSACTION_MECHANISMS_20261031/linkage/full_v1'
LOG = open(H / 'logs_all_records.txt', 'w', encoding='utf-8'); T0 = time.time()
def log(*a):
    s = ' '.join(str(x) for x in a); line = f'[{time.time()-T0:6.0f}s] {s}'; print(line, flush=True); LOG.write(line + '\n'); LOG.flush()
rows = []
def rec(**k): rows.append(k); log({a: (round(b, 4) if isinstance(b, float) else b) for a, b in k.items()}); pd.DataFrame(rows).to_csv(O / 'Z_all_records.csv', index=False)
kw = dict(vcov={'CRV1': 'sector'}, fixef_rm='singleton')
c = duckdb.connect(); c.sql("set enable_progress_bar=false; set threads=8; set memory_limit='28GB'")

# ---------------- sales ----------------
c.sql(f"""create table PA as select tid, cast(d as date) d, ln(price) lp, ptype ppd_type, newbuild, tenure, replace(postcode,' ','') pc,
     split_part(postcode, ' ', 1) || ' ' || left(split_part(postcode, ' ', 2), 1) sector, address_key, postcode_n, paon_n, unit_n, street_n,
     case when ptype='F' then 'flat' when ptype in ('D','S','T') then 'house' end grp, hash(tid) % 2 h
   from '{PPD}' where cat='A' and price between 20000 and 10000000 and postcode is not null and year(d) between 2004 and 2024""")
c.sql("""create table PE as select *, lp - avg(lp) over (partition by sector, year(d), quarter(d), ppd_type, newbuild, tenure) e,
     count(*) over (partition by sector, year(d), quarter(d), ppd_type, newbuild, tenure) ncell,
     lp - avg(lp) over (partition by sector, year(d), quarter(d), ppd_type) e_t,
     count(*) over (partition by sector, year(d), quarter(d), ppd_type) ncell_t from PA where grp is not null""")
c.sql("""create table PCM as select pc, grp, sum(case when h=0 then e end) sA, sum((h=0)::int) nA, sum(case when h=1 then e end) sB, sum((h=1)::int) nB
   from PE where ncell > 1 and d between '2009-01-01' and '2021-06-30' group by 1, 2""")
log('sales in window', c.sql("select count(*) from PE where ncell>1 and d between '2009-01-01' and '2021-06-30'").fetchone()[0],
    'postcode-group cells', c.sql('select count(*) from PCM').fetchone()[0])

# ---------------- rents ----------------
c.sql(f"""create table RL as select source_chunk||':'||source_record_number zid, uprn, ptype grp, property_type, coalesce(bedrooms,-1) bedrooms, pc, sector,
     cast(d as date) d, ln(annual_rent) lr from '{D}/base.parquet'
   where market='rent' and ptype in ('house','flat') and annual_rent between 2000 and 500000 and d between '2009-01-01' and '2021-06-30'
     and pc is not null and sector is not null""")
log('rent listings', c.sql('select grp, count(*), count(uprn) from RL group by 1').fetchall())
pairu = set(pd.read_parquet(PAIRS, columns=['uprn', 'ptype']).query("ptype=='house'").uprn)

def prep(z):
    z['yq'] = pd.to_datetime(z.d).dt.to_period('Q').astype(str)
    z['bedrooms'] = z.bedrooms.clip(-1, 6).astype(str); z['property_type'] = z.property_type.fillna('na')
    return z.reset_index(drop=True)
def splitiv(z, label, design, ctrls=(('T', 'C(property_type)'), ('TB', 'C(property_type) + C(bedrooms)')), **extra):
    for cn, cf in ctrls:
        for a, b in [('mA', 'mB'), ('mB', 'mA')]:
            m = pf.feols(f'lr ~ {cf} | sector^yq | {a} ~ {b}', data=z, **kw)
            fs = pf.feols(f'{a} ~ {b} + {cf} | sector^yq', data=z, **kw)
            rec(design=design, sample=label, ctrl=cn, endog=a, estimate=float(m.coef()[a]), se=float(m.se()[a]), N=int(m._N),
                clusters=int(z.sector.nunique()), fs=float(fs.coef()[b]), fs_F=float(fs.tstat()[b] ** 2), **extra)

# ---------------- D1 postcode level ----------------
for grp in ['house', 'flat']:
    for nmin in [2, 5]:
        z = c.sql(f"""select r.*, p.sA / p.nA mA, p.sB / p.nB mB, p.nA, p.nB from RL r join PCM p on p.pc = r.pc and p.grp = r.grp
            where r.grp = '{grp}' and p.nA >= {nmin} and p.nB >= {nmin}""").df()
        z = prep(z)
        if nmin == 2:
            log(grp, 'D1 rows', len(z), 'linked share', round(z.uprn.notna().mean(), 3), 'median sales per half', z.nA.median())
        splitiv(z, f'{grp}s, all listings, {nmin}+ sales per half', 'D1 postcode', min_sales_half=nmin)
        if grp == 'house' and nmin == 2:
            splitiv(z[z.uprn.isin(pairu)].reset_index(drop=True), 'houses, pair homes only', 'D1 postcode', min_sales_half=nmin)
            splitiv(z[z.uprn.isna()].reset_index(drop=True), 'houses, unlinked listings only', 'D1 postcode', min_sales_half=nmin)
# same-home pair 2SLS with type-only and type + bedroom controls (benchmark on the estimand)
P = pd.read_parquet(PAIRS); P = P[P.ptype == 'house'].dropna(subset=[PREV]).rename(columns={PREV: 'zz', PREV_YEAR: 'zyear'}).reset_index(drop=True)
P['property_type'] = P.property_type.fillna('na'); P['bedrooms'] = P.bedrooms.fillna(-1).clip(-1, 6).astype(str)
for cn, cf in [('T', 'C(property_type)'), ('TB', 'C(property_type) + C(bedrooms)')]:
    m = pf.feols(f'lr ~ {cf} + C(zyear) | sector^yq | lp ~ zz', data=P, **kw)
    rec(design='benchmark same-home', sample='houses, 365-day pairs, previous-sale IV', ctrl=cn, endog='lp', estimate=float(m.coef()['lp']), se=float(m.se()['lp']), N=int(m._N))

# ---------------- D2 building level, flats ----------------
c.sql(f"""create table LL as select zid, resolved_identity, candidate_rejection_reasons from '{LK}/listing_linkage.parquet' where marketing_market='rent'""")
c.sql(f"create table AC as select zid, address_key, postcode_n, paon_n, street_n, unit_n, candidate_rejection, candidate_identity from '{LK}/all_address_candidates.parquet'")
c.sql("""create table BSTRICT as select a.zid, any_value(a.postcode_n) postcode_n, any_value(a.paon_n) paon_n, any_value(a.street_n) street_n,
     any_value(a.address_key) own_key, count(distinct a.postcode_n||'|'||a.paon_n||'|'||a.street_n) nb
   from AC a join LL l using (zid) where l.resolved_identity is not null and coalesce(a.candidate_rejection,'') = '' group by 1""")
c.sql("""create table BLOOSE as select a.zid, any_value(a.postcode_n) postcode_n, any_value(a.paon_n) paon_n, any_value(a.street_n) street_n,
     null::varchar own_key, count(distinct a.postcode_n||'|'||a.paon_n||'|'||a.street_n) nb
   from AC a join LL l using (zid) where l.resolved_identity is null and a.candidate_rejection = 'flat_unit_not_observed' group by 1""")
c.sql("""create table BM as select postcode_n, paon_n, street_n, sum(case when h=0 then e end) sA, sum((h=0)::int) nA, sum(case when h=1 then e end) sB, sum((h=1)::int) nB
   from PE where grp='flat' and ncell > 1 and d between '2009-01-01' and '2021-06-30' and paon_n is not null group by 1,2,3""")
c.sql("""create table OWNB as select address_key, sum(case when h=0 then e end) oA, sum((h=0)::int) onA, sum(case when h=1 then e end) oB, sum((h=1)::int) onB
   from PE where grp='flat' and ncell > 1 and d between '2009-01-01' and '2021-06-30' group by 1""")
for lab, tb in [('flats, strict link (own unit removed)', 'BSTRICT'), ('flats, loose building link (unit not observed)', 'BLOOSE')]:
    z = c.sql(f"""select r.*, (m.sA - coalesce(o.oA,0)) / (m.nA - coalesce(o.onA,0)) mA, (m.sB - coalesce(o.oB,0)) / (m.nB - coalesce(o.onB,0)) mB,
          m.nA - coalesce(o.onA,0) nA2, m.nB - coalesce(o.onB,0) nB2
        from RL r join {tb} b using (zid) join BM m using (postcode_n, paon_n, street_n) left join OWNB o on o.address_key = b.own_key
        where r.grp = 'flat' and b.nb = 1 and m.nA - coalesce(o.onA,0) >= 2 and m.nB - coalesce(o.onB,0) >= 2""").df()
    z = prep(z)
    log(lab, 'rows', len(z), 'buildings median sales/half', z.nA2.median())
    splitiv(z, lab, 'D2 building', ctrls=(('TB', 'C(property_type) + C(bedrooms)'),))
log('loose candidates', c.sql("select count(*), sum((nb=1)::int) from BLOOSE").fetchall(), 'strict', c.sql("select count(*), sum((nb=1)::int) from BSTRICT").fetchall())

# ---------------- D3 moments, houses ----------------
c.sql("""create table PR as select address_key, sector, d, e_t from PE where grp='house' and ncell_t > 1 and address_key is not null""")
c.sql("""create table RS as select a.address_key, a.sector, a.e_t e1, b.e_t e0 from PR a join PR b on a.address_key = b.address_key and datediff('day', b.d, a.d) >= 365
   qualify row_number() over (partition by a.address_key, a.d order by b.d desc) = 1""")
c.sql(f"""create table RR0 as select r.zid, r.uprn, r.sector, r.d, r.lr,
     case when lower(r.property_type) like '%semi%' then 'S' when lower(r.property_type) like '%terrace%' then 'T'
          when lower(r.property_type) like '%detached%' then 'D' else 'O' end mt,
     coalesce(l.resolved_identity, k.postcode_n || '|' || k.full_n) hkey
   from RL r left join LL l using (zid) left join (select zid, postcode_n, full_n from '{LK}/listing_linkage.parquet' where marketing_market='rent') k using (zid)
   where r.grp='house'""")
c.sql("""create table RR as select *, lr - avg(lr) over (partition by sector, year(d), quarter(d), mt) u, count(*) over (partition by sector, year(d), quarter(d), mt) nc from RR0""")
c.sql("""create table RRS as select a.sector, a.u u1, b.u u0 from RR a join RR b on a.hkey = b.hkey and a.zid <> b.zid and datediff('day', b.d, a.d) >= 180
   where a.nc > 1 and b.nc > 1 and a.hkey is not null qualify row_number() over (partition by a.zid order by b.d desc) = 1""")
# linked homes: UPRN -> address keys -> sales
c.sql(f"create table PK as select distinct try_cast(direct_uprn as bigint) uprn, address_key from '{PPD}' where direct_uprn is not null and address_key is not null")
c.sql("""create table RPX as select r.sector, r.uprn, r.u, p.e_t, p.address_key from RR r join PK k on k.uprn = r.uprn join PR p on p.address_key = k.address_key
   and abs(datediff('day', p.d, r.d)) >= 365 where r.nc > 1 qualify row_number() over (partition by r.zid order by abs(datediff('day', p.d, r.d)), p.d) = 1""")
c.sql("create table RSL as select s.* from RS s where s.address_key in (select address_key from RPX)")
M = {'p_all': c.sql('select sector, e1 a, e0 b from RS').df(), 'p_linked': c.sql('select sector, e1 a, e0 b from RSL').df(),
     'r_all': c.sql('select sector, u1 a, u0 b from RRS').df(), 'rp': c.sql('select sector, u a, e_t b from RPX').df()}
secs = np.unique(np.concatenate([m.sector.values for m in M.values()])); sid = {s: i for i, s in enumerate(secs)}; G = len(secs)
agg = {}
for k, m in M.items():
    ix = m.sector.map(sid).values; a, b = m.a.values - m.a.mean(), m.b.values - m.b.mean()
    agg[k] = (np.bincount(ix, a * b, G), np.bincount(ix, minlength=G).astype(float)); log('D3', k, 'N', len(m), 'cov', round(float((a * b).mean()), 5))
rng = np.random.default_rng(20261116); W = np.vstack([np.ones(G), rng.exponential(size=(200, G))])
cov = {k: (W @ s) / (W @ n) for k, (s, n) in agg.items()}
for lab, num, den in [('beta = cov(r,p) / var(p*) all sales', cov['rp'], cov['p_all']), ('beta = cov(r,p) / var(p*) linked homes', cov['rp'], cov['p_linked'])]:
    v = num / den; rec(design='D3 moments', sample='houses, type-only residuals', ctrl='T', endog=lab, estimate=float(v[0]), se=float(v[1:].std()), N=int(len(M['rp'])))
for lab, vp in [('corr with var(p*) all sales', cov['p_all']), ('corr with var(p*) linked homes', cov['p_linked'])]:
    v = cov['rp'] / np.sqrt(cov['r_all'] * vp); rec(design='D3 moments', sample='houses, type-only residuals', ctrl='T', endog=lab, estimate=float(v[0]), se=float(v[1:].std()))
for k in M:
    rec(design='D3 moments', sample='houses, type-only residuals', ctrl='T', endog=f'moment {k}', estimate=float(cov[k][0]), se=float(cov[k][1:].std()), N=int(len(M[k])))
v = np.sqrt(cov['r_all'] / cov['p_all']); rec(design='D3 moments', sample='houses', ctrl='T', endog='variance bound sqrt(var r*/var p*), all records', estimate=float(v[0]), se=float(v[1:].std()))
R = pd.DataFrame(rows); txt = R.round(4).to_string(index=False); print(txt); LOG.write(txt + '\n'); log('done')
