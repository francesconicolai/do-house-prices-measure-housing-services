import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
"""Dwelling stock of England and Wales, reference year 2019 (cleaned copy of build_measurement_stock.py).

Paper: Section 4.2 (reweighting of the full sample to the owner-occupied stock, 0.396) and Section 8 (Consequences:
the 4.11 million owner-occupied homes of 2019).
EPC: for each UPRN the latest certificate lodged 2012-2019 in the domestic EPC register bulk files; tenure, property
type, built form, floor area, habitable rooms, age band, SAP, postcode sector, local authority and region from that
certificate; homes without a type, sector, floor area 15-1000 m2 or SAP 1-120 are dropped.
Land Registry: every category-A sale of these UPRNs 1995-2021 (direct UPRN), price GBP 20,000-10m.
Zoopla: rental listings of these UPRNs first advertised 2013-2020, first record per listing.

Inputs:  EPC register bulk files certificates-2012.csv ... certificates-2019.csv in the folder given by the environment
         variable WRCB_EPC_BULK (default RAW/gb_epc_bulk; on the authors' machine the files are in a user folder outside
         RAW, see NOTES.md), PPD (config), BUILT/base.parquet
Outputs: BUILT/ms_stock.parquet (one row per UPRN), BUILT/ms_sales.parquet (one row per sale),
         BUILT/ms_rents.parquet (one row per rental listing)
Run:     py replication/code/01_build/06_measurement_stock.py --rebuild
"""
import os
from pathlib import Path
from config import BUILT, PPD, RAW
from buildutil import require_rebuild, log, connect

require_rebuild('06_measurement_stock.py')
EPC_DIR = Path(os.environ.get('WRCB_EPC_BULK', RAW / 'gb_epc_bulk'))
files = ', '.join(f"'{EPC_DIR / f'certificates-{y}.csv'}'" for y in range(2012, 2020))
c = connect(threads=8, memory='30GB', preserve_order=False)
c.sql(f"""create table E0 as select try_cast(uprn as bigint) uprn, try_cast(lodgement_date as date) cd, certificate_number cn,
     lower(coalesce(tenure, '')) tenure_raw, property_type, built_form, try_cast(total_floor_area as double) fa,
     try_cast(number_habitable_rooms as double) rooms, construction_age_band age_raw, try_cast(current_energy_efficiency as double) sap,
     upper(replace(postcode, ' ', '')) pcn, local_authority lad, region rgn, lower(transaction_type) transaction_type
   from read_csv([{files}], all_varchar=true, union_by_name=true, parallel=true)
   where try_cast(uprn as bigint) is not null and try_cast(lodgement_date as date) between date '2012-01-01' and date '2019-12-31'""")
log('certificates 2012-2019 with UPRN', c.sql('select count(*) from E0').fetchone()[0])
# construction age band: the register records bands ("England and Wales: 1930-1949") or, for new dwellings, a year
BANDS = [('before 1900', 1500, 1899, 'a<1900'), ('1900-1929', 1900, 1929, 'b1900'), ('1930-1949', 1930, 1949, 'c1930'),
         ('1950-1966', 1950, 1966, 'd1950'), ('1967-1975', 1967, 1975, 'e1967'), ('1976-1982', 1976, 1982, 'f1976'),
         ('1983-1990', 1983, 1990, 'g1983'), ('1991-1995', 1991, 1995, 'h1991'), ('1996-2002', 1996, 2002, 'i1996'),
         ('2003-2006', 2003, 2006, 'j2003'), ('2007-2011', 2007, 2011, 'k2007'), ('2012 onwards', 2012, 2030, 'l2012')]
AGE = ('case ' + ' '.join(f"when age_raw ilike '%{t}%' then '{g}'" for t, _, _, g in BANDS) + ' '
       + ' '.join(f"when try_cast(age_raw as int) between {a} and {b} then '{g}'" for _, a, b, g in BANDS) + " else 'na' end")
c.sql(f"""create table S as select uprn, cd,
     case when tenure_raw like 'owner%' then 'owner' when tenure_raw like '%private%' then 'private' when tenure_raw like '%social%' then 'social' else 'other' end tenure,
     case when property_type in ('House', 'Bungalow') then 'house' when property_type in ('Flat', 'Maisonette') then 'flat' end ptype,
     property_type, coalesce(nullif(built_form, ''), 'na') built_form, fa, rooms, {AGE} age_g, sap,
     pcn, case when length(pcn) between 5 and 7 then substr(pcn, 1, length(pcn) - 3) || ' ' || substr(pcn, length(pcn) - 2, 1) end sector,
     case when length(pcn) between 5 and 7 then substr(pcn, 1, length(pcn) - 3) end district, lad, rgn, transaction_type
   from E0 qualify row_number() over (partition by uprn order by cd desc, cn desc) = 1""")
c.sql("delete from S where ptype is null or sector is null or fa is null or fa not between 15 and 1000 or sap is null or sap not between 1 and 120")
print(c.sql("select tenure, ptype, count(*) n, avg(fa) fa, avg(sap) sap from S group by all order by 1, 2").df().round(1).to_string(), flush=True)
c.sql(f"copy S to '{BUILT}/ms_stock.parquet' (format parquet, compression zstd)")
c.sql(f"""create table P as select try_cast(direct_uprn as bigint) uprn, cast(d as date) d, price, newbuild, ptype ppd_type, tenure ppd_tenure
   from '{PPD}' where cat = 'A' and price between 20000 and 10000000 and try_cast(direct_uprn as bigint) in (select uprn from S)""")
c.sql(f"copy P to '{BUILT}/ms_sales.parquet' (format parquet, compression zstd)")
log('sales of stock UPRNs', c.sql('select count(*), count(distinct uprn) from P').fetchone())
c.sql(f"""create table R as select uprn, listing_id, d, annual_rent, bedrooms from '{BUILT}/base.parquet'
   where market = 'rent' and uprn is not null and annual_rent between 2000 and 500000 and d between date '2013-01-01' and date '2020-12-31'
     and uprn in (select uprn from S)
   qualify row_number() over (partition by uprn, listing_id order by d) = 1""")
c.sql(f"copy R to '{BUILT}/ms_rents.parquet' (format parquet, compression zstd)")
log('rental listings of stock UPRNs', c.sql('select count(*), count(distinct uprn) from R').fetchone())
print(c.sql("""select s.tenure, s.ptype, count(*) n, count(p.uprn) with_sale
               from S s left join (select distinct uprn from P) p using (uprn) group by all order by 1, 2""").df().to_string())
log('done')
