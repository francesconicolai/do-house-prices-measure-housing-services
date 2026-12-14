# Shared inputs for the 2026-11-16 mechanism tests (top_mech_postcode_ranking.py, top_mech_school_shock.py,
# top_mech_htb_london.py): postcode coordinates from Code-Point Open and residualised sale prices and asking rents for
# every record, with no linkage required.
#   sales  every category-A PPD sale (price 20000-10000000) with a postcode, 2004-2024; e = ln price demeaned within
#          sector x quarter x PPD type x new build x tenure (cells of 2+ sales).
#   rents  every Zoopla rental listing in data/base.parquet (house or flat, annual rent 2000-500000), 2009 to mid-2021;
#          u = ln rent demeaned within sector x quarter x listing property type x bedrooms (cells of 2+), uT within
#          sector x quarter x listing property type.
import zipfile, io, duckdb, pandas as pd
from pathlib import Path
from iv_config import PPD
D = Path('D:/Housing Analysis/HOUSING_YIELDS_20261104/data')
CODEPO = 'D:/Housing Data/gb_ofsted_schools/raw/codepo_gb.zip'

def codepo():
    cols = ['pcs', 'pqi', 'E', 'N', 'country', 'nhs_r', 'nhs_ha', 'county', 'lad', 'ward']
    out = []
    with zipfile.ZipFile(CODEPO) as z:
        for n in z.namelist():
            if n.startswith('Data/CSV/') and n.endswith('.csv'):
                out.append(pd.read_csv(io.BytesIO(z.read(n)), header=None, names=cols, usecols=['pcs', 'pqi', 'E', 'N', 'lad'], dtype={'lad': str}))
    d = pd.concat(out, ignore_index=True); d['pc'] = d.pcs.str.replace(' ', '', regex=False)
    return d[['pc', 'E', 'N', 'lad', 'pqi']]

def build(c):
    c.sql("set enable_progress_bar=false; set threads=8; set memory_limit='28GB'")
    cp = codepo(); c.register('cp_df', cp); c.sql('create table CP as select * from cp_df where E > 0 and N > 0'); c.unregister('cp_df')
    c.sql(f"""create table PA as select tid, cast(d as date) d, ln(price) lp, ptype ppd_type, newbuild, tenure, replace(postcode,' ','') pc,
         split_part(postcode, ' ', 1) || ' ' || left(split_part(postcode, ' ', 2), 1) sector, hash(tid) % 2 h,
         case when ptype='F' then 'flat' when ptype in ('D','S','T') then 'house' end grp
       from '{PPD}' where cat='A' and price between 20000 and 10000000 and postcode is not null and year(d) between 2004 and 2024""")
    c.sql("""create table PE as select * exclude (ncell) from (select *, lp - avg(lp) over (partition by sector, year(d), quarter(d), ppd_type, newbuild, tenure) e,
         count(*) over (partition by sector, year(d), quarter(d), ppd_type, newbuild, tenure) ncell from PA where grp is not null) where ncell > 1""")
    c.sql(f"""create table RL as select source_chunk||':'||source_record_number zid, uprn, ptype grp, coalesce(property_type,'na') property_type,
         coalesce(bedrooms,-1) bedrooms, ageband, pc, sector, cast(d as date) d, ln(annual_rent) lr, hash(source_chunk||':'||source_record_number) % 2 h
       from '{D}/base.parquet' where market='rent' and ptype in ('house','flat') and annual_rent between 2000 and 500000
         and d between '2009-01-01' and '2021-06-30' and pc is not null and sector is not null""")
    c.sql("""create table RU as select * exclude (nc, ncT) from (select *, lr - avg(lr) over (partition by sector, year(d), quarter(d), property_type, bedrooms) u,
         count(*) over (partition by sector, year(d), quarter(d), property_type, bedrooms) nc,
         lr - avg(lr) over (partition by sector, year(d), quarter(d), property_type) uT,
         count(*) over (partition by sector, year(d), quarter(d), property_type) ncT from RL) where nc > 1 and ncT > 1""")
