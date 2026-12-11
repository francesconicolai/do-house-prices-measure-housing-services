import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
"""Counts of the built analysis files against the paper (reads BUILT only; writes nothing there).

Paper, Section 3 (Data): the linkage gives a UPRN to 74 percent of house and 15 percent of flat rental listings;
175,282 letting-sale pairs within 365 days (122,132 houses, 24,455 flats). Also reported for the record: the 730-day
pairs, instrument coverage of the 365-day pairs (decision of 5 November 2026: previous sale 67 percent, next sale 28
percent of pairs), the full-sample file and the EPC stock.

Inputs:  BUILT/base.parquet, q1_same_lr.parquet, q1_pairs_365_ext.parquet, q1_pairs_730_ext.parquet, r_full_A.parquet,
         ms_stock.parquet, cl_sales.parquet
Outputs: output/results/01_built_counts.csv
Run:     py replication/code/01_build/07_check_built.py   (under a minute)
"""
import duckdb
import pandas as pd
from config import BUILT, RESULTS

c = duckdb.connect()
c.sql('set enable_progress_bar=false')
q = lambda s: c.sql(s).fetchall()
rows = []
def add(item, value, paper=None):
    rows.append(dict(item=item, value=value, paper=paper))
    print(f'{item:70s} {value!s:>14} {"" if paper is None else "paper " + str(paper)}')

for pt, n, share in q(f"""select ptype, count(*), avg((uprn is not null)::double) from '{BUILT}/base.parquet'
                         where market='rent' group by 1 order by 1"""):
    add(f'rental listing records, {pt}', n)
    add(f'share of rental listing records with a UPRN, {pt}', round(share, 4), {'house': 0.74, 'flat': 0.15}.get(pt))
P = f"'{BUILT}/q1_pairs_365_ext.parquet'"
add('365-day pairs, all property types', q(f'select count(*) from {P}')[0][0], 175282)
for pt, n in q(f'select ptype, count(*) from {P} group by 1 order by 1'):
    add(f'365-day pairs, {pt}', n, {'house': 122132, 'flat': 24455}.get(pt))
same = q(f"""select count(*) from {P} a full join '{BUILT}/q1_same_lr.parquet' b using (rid) where a.rid is null or b.rid is null""")[0][0]
add('365-day pairs: rids in q1_pairs_365_ext but not in q1_same_lr, or the reverse', same, 0)
cov = q(f'select avg((lprev_x is not null)::double), avg((lnext_x is not null)::double), avg((lprev is not null)::double), avg((lnext is not null)::double) from {P}')[0]
add('365-day pairs with the extended previous-sale instrument (share)', round(cov[0], 3), 0.67)
add('365-day pairs with the extended next-sale instrument (share)', round(cov[1], 3), 0.28)
add('365-day pairs with the original previous-sale instrument (share)', round(cov[2], 3), 0.22)
add('365-day pairs with the original next-sale instrument (share)', round(cov[3], 3), 0.13)
for pt, n in q(f"select ptype, count(*) from {P} where lprev_x is not null and ptype in ('house','flat') group by 1 order by 1"):
    add(f'365-day pairs with a previous-sale instrument, {pt} (before singleton drops)', n)
add('730-day pairs, all property types', q(f"select count(*) from '{BUILT}/q1_pairs_730_ext.parquet'")[0][0])
add('full-sample lettings (r_full_A)', q(f"select count(*) from '{BUILT}/r_full_A.parquet'")[0][0])
for t, pt, n in q(f"select tenure, ptype, count(*) from '{BUILT}/ms_stock.parquet' group by 1, 2 order by 1, 2"):
    add(f'EPC stock (ms_stock), {t} {pt}', n)
add('Land Registry sales with UPRN 2009-2021 (cl_sales)', q(f"select count(*) from '{BUILT}/cl_sales.parquet'")[0][0])
pd.DataFrame(rows).to_csv(RESULTS / '01_built_counts.csv', index=False)
