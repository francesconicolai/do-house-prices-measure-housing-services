import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
"""Land Registry sales with UPRN, 2009 to mid-2021 (cleaned copy of the `sales` part of clientele_build.py).

Paper: Section 3 (Data). The sales from which the 365-day letting-sale pairs take their pair sale (03_pairs_365.py);
also used for geography (local authority, LSOA, unit postcode) and sector price tiers in later scripts.
Category-A Price Paid sales with a direct UPRN, England and Wales, completed 2009-01-01 to 2021-06-30, price GBP 10,000
to 20m, property types F, D, S, T. Buyer type: landlord if the home is advertised for rent on Zoopla or gets an EPC with
tenure 'rented (private)' within 730 days after completion; social if 'rented (social)' in that window and no landlord
evidence; owner otherwise. let_before marks the same evidence within 730 days before completion.

Inputs:  PPD (config), BUILT/base.parquet (01_build_base.py), BUILT/epc_tenure.parquet (EPC tenure by UPRN and
         certificate date; its builder is not among the project scripts, see NOTES.md),
         RAW/gb_cdrc_household_churn/derived/housing_postcode_geography.parquet
Outputs: BUILT/cl_sales.parquet (work database BUILT/clientele.duckdb)
Run:     py replication/code/01_build/02_build_sales.py --rebuild
"""
from config import BUILT, PPD, RAW
from buildutil import require_rebuild, log, connect

require_rebuild('02_build_sales.py')
GEO = RAW / 'gb_cdrc_household_churn' / 'derived' / 'housing_postcode_geography.parquet'
c = connect(BUILT / 'clientele.duckdb', threads=6, memory='24GB', preserve_order=False)
c.sql(f"""create or replace table ppd as
select tid, try_cast(direct_uprn as bigint) uprn, price, cast(d as date) d, replace(postcode,' ','') pc,
       split_part(postcode,' ',1) || ' ' || left(split_part(postcode,' ',2),1) sector, ptype ppd_type,
       case when ptype='F' then 'flat' when ptype in ('D','S','T') then 'house' end ptype, newbuild, tenure
from '{PPD}' where cat='A' and direct_uprn is not null and price between 10000 and 20000000
  and cast(d as date) between '1995-01-01' and '2021-12-31' and ptype in ('F','D','S','T')""")
log('ppd', c.sql('select count(*) from ppd').fetchone())
# letting evidence by UPRN and date
c.sql(f"""create or replace table letev as
select uprn, d ev_date, 'zoopla_rent' src from '{BUILT}/base.parquet' where market='rent' and uprn is not null
union all select uprn, cert_date, 'epc_private' from '{BUILT}/epc_tenure.parquet' where tenure='rented (private)'
union all select uprn, cert_date, 'epc_social' from '{BUILT}/epc_tenure.parquet' where tenure='rented (social)'""")
c.sql(f"""create or replace table sales as
with s as (select * from ppd where d between '2009-01-01' and '2021-06-30'),
ev as (select s.tid,
   max((e.src<>'epc_social' and e.ev_date > s.d and e.ev_date <= s.d + 730)::int) let_after,
   max((e.src='epc_social' and e.ev_date > s.d and e.ev_date <= s.d + 730)::int) social_after,
   max((e.src<>'epc_social' and e.ev_date <= s.d and e.ev_date > s.d - 730)::int) let_before
 from s join letev e using (uprn) group by 1)
select s.*, g.lad23cd, g.lsoa21cd, coalesce(ev.let_after,0) let_after, coalesce(ev.social_after,0) social_after,
       coalesce(ev.let_before,0) let_before,
       case when coalesce(ev.let_after,0)=1 then 'landlord' when coalesce(ev.social_after,0)=1 then 'social' else 'owner' end buyer
from s left join ev using (tid) left join '{GEO}' g on g.postcode = s.pc""")
log('sales', c.sql("select year(d) y, count(*), avg(let_after), avg(let_before) from sales group by 1 order by 1").fetchall())
c.sql(f"copy sales to '{BUILT}/cl_sales.parquet' (format parquet, compression zstd)")
log('done')
