import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
"""Full-sample letting-sale file (cleaned copy of the cache step of top_full_sample.py).

Paper: Section 4.2, full-sample columns of the main table (houses 0.384; reweighted to the owner stock 0.396).
Universe: every Zoopla rental listing record of a house or flat with a UPRN, floor area 15-1000 m2 and annual asking
rent GBP 2,000-500,000, let 2009-01-01 to 2021-06-30 (base.parquet); k numbers a home's lettings by date. Sales: every
category-A Land Registry sale of the same home, 1995 to May 2026, through the address key. For each letting, the sale
nearest in time (price, sd, gap) and the nearest other sale at least 365 days from that sale (ip, idt), the instrument.
The trim, fixed effects and reweighting are applied in code/02_same_home/02_main_table.py.

Inputs:  BUILT/base.parquet, PPD (config)
Outputs: BUILT/r_full_A.parquet
Run:     py replication/code/01_build/05_full_sample.py --rebuild
         py replication/code/01_build/05_full_sample.py --verify   (compare with BUILT, write nothing there;
         summary in output/logs/01_verify_05_full_sample.csv)
"""
import pandas as pd
from config import BUILT, PPD, LOGS
from buildutil import require_rebuild, log, connect, compare

MODE = require_rebuild('05_full_sample.py', verify=True)
c = connect(threads=8, memory='24GB')
c.sql(f"""create table R as select uprn, ptype, property_type, coalesce(bedrooms,-1) bedrooms, coalesce(bathrooms,-1) bathrooms,
   coalesce(receptions,-1) receptions, fa,
   case when floor_level in ('Ground','0','00','ground floor') then 'g' when floor_level in ('Basement','-1') then 'b'
        when floor_level is null or floor_level in ('NODATA!','') then 'na' else 'u' end floor_g,
   coalesce(ageband,'na') ageband, sap, coalesce(built_form,'na') built_form, sector, lad23cd, d, annual_rent,
   row_number() over (partition by uprn order by d) k
  from '{BUILT}/base.parquet' where market='rent' and uprn is not null and fa between 15 and 1000 and annual_rent between 2000 and 500000
   and ptype in ('flat','house') and d between '2009-01-01' and '2021-06-30' and sector is not null""")
c.sql(f"""create table PA as select try_cast(direct_uprn as bigint) uprn, address_key, cast(d as date) d, price
  from '{PPD}' where cat='A' and price between 20000 and 10000000""")
c.sql("create table PK as select distinct uprn, address_key from PA where uprn is not null and address_key is not null")
c.sql("create table SA1 as select distinct k.uprn, a.d, a.price from PK k join PA a on a.address_key = k.address_key")
# nearest sale to each letting, then the nearest other sale at least a year from it
c.sql("""create table AP as select r.*, s.price, s.d sd, datediff('day', r.d, s.d) gap from R r join SA1 s on s.uprn = r.uprn
         qualify row_number() over (partition by r.uprn, r.k order by abs(datediff('day', r.d, s.d)), s.d)=1""")
c.sql("""create table INS as select ap.uprn, ap.k, s2.price ip, s2.d idt from AP ap join SA1 s2 on s2.uprn = ap.uprn
         and abs(datediff('day', s2.d, ap.sd)) >= 365
         qualify row_number() over (partition by ap.uprn, ap.k order by abs(datediff('day', s2.d, ap.sd)), s2.d)=1""")
A = c.sql("select ap.*, i.ip, i.idt from AP ap left join INS i using (uprn, k)").df()
log('lettings', len(A), 'homes', A.uprn.nunique(), 'with an instrument sale', A.dropna(subset=['ip']).uprn.nunique())
if MODE == 'rebuild':
    A.to_parquet(BUILT / 'r_full_A.parquet', index=False)
else:
    pd.DataFrame([compare(A, pd.read_parquet(BUILT / 'r_full_A.parquet'), ['uprn', 'k'], ['price', 'sd', 'ip', 'idt', 'annual_rent'],
                          'r_full_A.parquet')]).to_csv(LOGS / '01_verify_05_full_sample.csv', index=False)
