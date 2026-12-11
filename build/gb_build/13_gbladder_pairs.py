import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
"""Pre-trim 365-day letting-sale pairs with both other sales and both other lettings (cleaned copy of Step 1 of
intl/gb_ladder/gb_ladder.py, which wrote this file; referee test t05 reads it).

Paper: Section 6 (reverse elasticity, product, persistent covariance table, same-home rung of the scale figure), through
03_two_markets/01_home_reverse.py.

Pairs: the first record of each rental listing (UPRN, floor area 15-1000 m2, annual rent 2,000-500,000) matched to the
nearest category-A sale of the same UPRN within 365 days (cl_sales, price 20,000-10m), one letting per sale. No trim.
Instruments: previous category-A sale more than 365 days before both the letting and the sale (direct UPRN); next sale
more than 365 days after both (through the address key). Other lettings: the latest listing of the same UPRN at least
180 days before the pair letting and the first at least 180 days after, ties broken by listing_id. n_lets is the number
of listings of the UPRN. The lease-expiry, text-flag and condition columns are carried as in the original; Section 6 uses
none of them (the text flags are read again from rent_text_flags.parquet).
As in the original, the nearest-sale and one-letting-per-sale choices break ties arbitrarily, so a rebuild can differ
from the file in a few pairs. 03_two_markets/01_home_reverse.py does not depend on the row order of this file (its
bootstrap sector order is shipped as 03_two_markets/bb_sector_order.csv).

Inputs:  BUILT/base.parquet, cl_sales.parquet (01_build), BUILT/rent_text_flags.parquet (12_rent_text_flags.py),
         PPD (config); BUILT/leases.parquet (project script build_leases.py) and BUILT/listing_condition.parquet (project
         script build_condition_text.py), which only supply columns Section 6 does not use and are not rebuilt here
Outputs: BUILT/gbladder_pairs365_raw.parquet
Run:     py replication/code/01_build/13_gbladder_pairs.py --rebuild
         py replication/code/01_build/13_gbladder_pairs.py --verify   (compare with BUILT, write nothing there;
         summary in output/logs/01_verify_13_gbladder_pairs.csv)
"""
import pandas as pd
from config import BUILT, PPD, LOGS
from buildutil import require_rebuild, log, connect, compare, FLOOR_G

MODE = require_rebuild('13_gbladder_pairs.py', verify=True)
D = BUILT
c = connect(threads=12, memory='32GB')
c.sql(f"""create table R as select source_chunk||':'||source_record_number rid, source_chunk, source_record_number, uprn, listing_id,
   ptype, property_type, bedrooms, bathrooms, receptions, fa, {FLOOR_G} floor_g,
   ageband, sap, built_form, sector, district pcdistrict, lad23cd lad, lsoa21cd lsoa, q, d, annual_rent, ask0, ask_last, tom_days
  from '{D}/base.parquet' where market='rent' and uprn is not null and fa between 15 and 1000 and annual_rent between 2000 and 500000
  qualify row_number() over (partition by uprn, listing_id order by d)=1""")
c.sql("create table nlet as select uprn, count(*) n_lets from R group by 1")
c.sql(f"create table S as select tid, uprn, price, d, buyer, let_before, newbuild, tenure from '{D}/cl_sales.parquet' where uprn is not null and price between 20000 and 10000000")
c.sql("""create table P as select r.*, s.tid, s.price, s.d sd, s.buyer, s.newbuild, s.tenure lr_tenure, datediff('day', r.d, s.d) gap
  from R r join S s on s.uprn = r.uprn and abs(datediff('day', r.d, s.d)) <= 365
  qualify row_number() over (partition by r.rid order by abs(datediff('day', r.d, s.d)))=1""")
c.sql("create table P1 as select p.*, n.n_lets from P p join nlet n using (uprn) qualify row_number() over (partition by tid order by abs(gap))=1")
c.sql(f"create table A as select try_cast(direct_uprn as bigint) uprn, address_key, cast(d as date) d, price, tid, district ppd_la from '{PPD}' where cat='A' and price between 20000 and 10000000")
c.sql("create table K as select distinct uprn, address_key from A where uprn is not null and address_key is not null")
pv = c.sql("""select p.rid, arg_max(a.price, a.d) p_prev_x, max(a.d) d_prev_x from P1 p join A a on a.uprn = p.uprn
              where a.d < least(p.d, p.sd) - interval 365 day group by p.rid""").df()
nx = c.sql("""select p.rid, arg_min(a.price, a.d) p_next_x, min(a.d) d_next_x from P1 p join K k on k.uprn = p.uprn join A a on a.address_key = k.address_key
              where a.d > greatest(p.d, p.sd) + interval 365 day group by p.rid""").df()
prl = c.sql("""select p.rid, r.annual_rent r_prev, r.d d_prevlet, r.bedrooms bed_prevlet from P1 p join R r
               on r.uprn = p.uprn and r.listing_id <> p.listing_id and datediff('day', r.d, p.d) >= 180
               qualify row_number() over (partition by p.rid order by r.d desc, r.listing_id) = 1""").df()
nxl = c.sql("""select p.rid, r.annual_rent r_next, r.d d_nextlet, r.bedrooms bed_nextlet from P1 p join R r
               on r.uprn = p.uprn and r.listing_id <> p.listing_id and datediff('day', p.d, r.d) >= 180
               qualify row_number() over (partition by p.rid order by r.d asc, r.listing_id) = 1""").df()
la = c.sql("select p.rid, a.ppd_la from P1 p left join (select tid, any_value(ppd_la) ppd_la from A group by 1) a using (tid)").df()
c.sql(f"create table L as select uprn, lease_date, expiry from '{D}/leases.parquet'")
c.sql("create table PX as select p.rid, p.uprn, p.sd, v.d_prev_x from P1 p left join pv v using (rid)")
lz = c.sql("""select s.rid,
    (select max(expiry) from L where L.uprn = s.uprn and L.lease_date <= s.sd) exp_sale,
    (select max(expiry) from L where L.uprn = s.uprn and L.lease_date <= s.d_prev_x) exp_prev
    from PX s""").df()
fl = c.sql(f"""select source_chunk||':'||source_record_number rid, furnished, unfurnished, bills_inc, sharers, students, short_let, company_let, no_dss
               from '{D}/rent_text_flags.parquet'""").df()
cd = c.sql(f"""select source_chunk||':'||source_record_number rid, need_core, need_broad, refurb, immac, wellpres
               from '{D}/listing_condition.parquet' where market = 'rent'""").df()
P = c.sql('select * exclude (source_chunk, source_record_number) from P1').df()
for t in [pv, nx, prl, nxl, la, lz]:
    P = P.merge(t, on='rid', how='left')
P = P.merge(fl.drop_duplicates('rid'), on='rid', how='left').merge(cd.drop_duplicates('rid'), on='rid', how='left')
P = P.sort_values('rid').reset_index(drop=True)
log('pairs', len(P), P.ptype.value_counts().to_dict())
if MODE == 'rebuild':
    P.to_parquet(BUILT / 'gbladder_pairs365_raw.parquet'); log('written')
else:
    old = pd.read_parquet(BUILT / 'gbladder_pairs365_raw.parquet')
    cols = ['tid', 'price', 'sd', 'n_lets', 'p_prev_x', 'd_prev_x', 'p_next_x', 'd_next_x', 'r_prev', 'd_prevlet', 'bed_prevlet',
            'r_next', 'd_nextlet', 'bed_nextlet', 'sector', 'q', 'annual_rent', 'sharers', 'students']
    pd.DataFrame([compare(P, old, 'rid', cols, 'gbladder_pairs365_raw.parquet')]).to_csv(LOGS / '01_verify_13_gbladder_pairs.csv', index=False)
log('done')
