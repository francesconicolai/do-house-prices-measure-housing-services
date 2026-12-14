# top_mech_htb_london.py -- 2026-11-16. A demand shock that only owner-occupier buyers receive: Help to Buy London.
# From 1 February 2016 the Help to Buy equity loan rose from 20 to 40 percent of the price for new-build purchases in
# Greater London, against 20 percent just outside. Help to Buy buyers must occupy the home (no letting), so the shock
# reaches owner-occupier demand for new builds and not tenants. Owner-set prices predict a relative rise in the price of
# new builds inside London and no relative change in the rents of recently built homes. Prior art: Carozzi, Hilber and Yu
# (2024, JUE) study prices and construction at this boundary; the rent comparison is the addition here.
# Boundary band: Code-Point postcodes in London (admin district E09) and outside, each within 5 km of the nearest
#   postcode on the other side (1 km grid search). Window: 2014-01 to 2018-12 (post = from 2016-02-01).
# Prices: every category-A PPD sale in the band; ln price on newbuild x inside x post, with sector x quarter,
#   new build x quarter and new build x sector effects (sectors lie on one side, so new build x sector absorbs new build x
#   London), PPD type and tenure dummies; SEs by sector. (A first run used new build x quarter x London effects, which
#   absorb the treatment except in February-March 2016; fixed 2026-11-16.)
#   Coverage: new-build sales by side and period.
# Rents: every Zoopla rental listing in the band with a UPRN or an age band; new = EPC age band 2012 onwards, or the UPRN
#   has a new-build category-A sale in 2012-2020 (the homes Help to Buy applied to). ln rent on new x inside x post with sector x quarter, new x quarter x inside and new x sector
#   effects (same structure as prices), listing type and bedrooms; SEs by sector. Listings carry no new-build flag of their own, so the EPC age band
#   is the only marker of a recently built home on the rent side.
# Output: results/Z_mech_htb_london.csv, log logs_mech_htb_london.txt.
import duckdb, numpy as np, pandas as pd, pyfixest as pf, warnings, time
from pathlib import Path
from top_mech_common import build
from iv_config import PPD
warnings.filterwarnings('ignore')
import config
H = Path(__file__).parent; O = config.RESULTS
LOG = open(H / 'logs_mech_htb_london.txt', 'w', encoding='utf-8'); T0 = time.time()
def log(*a):
    s = ' '.join(str(x) for x in a); line = f'[{time.time()-T0:6.0f}s] {s}'; print(line, flush=True); LOG.write(line + '\n'); LOG.flush()
c = duckdb.connect(); build(c); log('built')
c.sql("""create table CPL as select pc, E, N, coalesce(lad,'') like 'E09%' inside, floor(E/1000)::int gx, floor(N/1000)::int gy
   from CP where E between 480000 and 580000 and N between 130000 and 230000""")
c.sql("""create table BD as select a.pc, a.inside, min(sqrt((a.E-b.E)^2 + (a.N-b.N)^2)) dist from CPL a join CPL b
   on b.inside <> a.inside and b.gx between a.gx - 5 and a.gx + 5 and b.gy between a.gy - 5 and a.gy + 5 group by 1, 2 having min(sqrt((a.E-b.E)^2 + (a.N-b.N)^2)) <= 5000""")
log('band postcodes', c.sql('select inside, count(*) from BD group by 1').fetchall())
rows = []
def rec(**k): rows.append(k); log({a: (round(b, 4) if isinstance(b, float) else b) for a, b in k.items()})
P = c.sql("""select x.lp, x.ppd_type, x.tenure, x.newbuild, x.sector, x.d, b.inside, b.dist from PE x join BD b using (pc)
   where x.d between '2014-01-01' and '2018-12-31'""").df()
P['post'] = (pd.to_datetime(P.d) >= '2016-02-01').astype(int); P['nb'] = (P.newbuild == 'Y').astype(int); P['ins'] = P.inside.astype(int)
P['yq'] = pd.to_datetime(P.d).dt.to_period('Q').astype(str); P['nip'] = P.nb * P.ins * P.post; P['ni'] = P.nb * P.ins
log('sales by new build x inside x post', P.groupby(['nb', 'ins', 'post']).size().to_dict())
for band in [5000, 2000]:
    z = P[P.dist <= band].reset_index(drop=True)
    m = pf.feols('lp ~ nip + C(ppd_type) + C(tenure) | sector^yq + nb^yq + nb^sector', data=z, vcov={'CRV1': 'sector'})
    rec(market='price', outcome='ln sale price', band_m=band, term='new build x London x post', estimate=m.coef()['nip'], se=m.se()['nip'], N=m._N,
        n_newbuild_inside_post=int(z.nip.sum()))
R_ = c.sql("""select x.lr, x.property_type, x.bedrooms, x.ageband, x.sector, x.d, x.uprn, b.inside, b.dist from RL x join BD b using (pc)
   where x.d between '2014-01-01' and '2018-12-31'""").df()
NBU = set(c.sql(f"select distinct try_cast(direct_uprn as bigint) u from '{PPD}' where cat='A' and newbuild='Y' and year(d) between 2012 and 2020 and direct_uprn is not null").df().u)
R_['new'] = (R_.ageband.astype(str).str.contains('2012') | R_.uprn.isin(NBU)).astype(int)
R_ = R_[R_.ageband.notna() | R_.uprn.notna()].copy()
R_['post'] = (pd.to_datetime(R_.d) >= '2016-02-01').astype(int); R_['ins'] = R_.inside.astype(int)
R_['yq'] = pd.to_datetime(R_.d).dt.to_period('Q').astype(str); R_['nip'] = R_.new * R_.ins * R_.post
R_['bedrooms'] = R_.bedrooms.clip(-1, 6).astype(str)
log('rents (with age band) by new x inside x post', R_.groupby(['new', 'ins', 'post']).size().to_dict(), 'age band values with 2012', R_[R_.new == 1].ageband.value_counts().head(3).to_dict())
for band in [5000, 2000]:
    z = R_[R_.dist <= band].reset_index(drop=True)
    m = pf.feols('lr ~ nip + C(property_type) + C(bedrooms) | sector^yq + new^yq + new^sector', data=z, vcov={'CRV1': 'sector'})
    rec(market='rent', outcome='ln asking rent', band_m=band, term='built 2012+ x London x post', estimate=m.coef()['nip'], se=m.se()['nip'], N=m._N,
        n_new_inside_post=int(z.nip.sum()))
# same rent comparison for prices of homes built 2012+ is the new-build price row; also an event-time profile by year (prices)
for y in range(2014, 2019):
    P[f'y{y}'] = P.nb * P.ins * (pd.to_datetime(P.d).dt.year == y)
z = P[P.dist <= 5000].reset_index(drop=True)
m = pf.feols('lp ~ ' + ' + '.join(f'y{y}' for y in [2014, 2016, 2017, 2018]) + ' + C(ppd_type) + C(tenure) | sector^yq + nb^yq + nb^sector', data=z, vcov={'CRV1': 'sector'})
for y in [2014, 2016, 2017, 2018]:
    rec(market='price', outcome='ln sale price, by year (base 2015)', band_m=5000, term=f'new build x London x {y}', estimate=m.coef()[f'y{y}'], se=m.se()[f'y{y}'], N=m._N)
for y in range(2014, 2019):
    R_[f'y{y}'] = R_.new * R_.ins * (pd.to_datetime(R_.d).dt.year == y)
z = R_[R_.dist <= 5000].reset_index(drop=True)
m = pf.feols('lr ~ ' + ' + '.join(f'y{y}' for y in [2014, 2016, 2017, 2018]) + ' + C(property_type) + C(bedrooms) | sector^yq + new^yq + new^sector', data=z, vcov={'CRV1': 'sector'})
for y in [2014, 2016, 2017, 2018]:
    rec(market='rent', outcome='ln asking rent, by year (base 2015)', band_m=5000, term=f'built 2012+ x London x {y}', estimate=m.coef()[f'y{y}'], se=m.se()[f'y{y}'], N=m._N)
R = pd.DataFrame(rows); R.to_csv(O / 'Z_mech_htb_london.csv', index=False); txt = R.round(4).to_string(index=False); print(txt); LOG.write(txt + '\n'); log('done')
