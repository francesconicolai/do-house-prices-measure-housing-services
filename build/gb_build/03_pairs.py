import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
"""Letting-sale pairs of the same home within 365 and 730 days (cleaned copy of the pair build in q1_tests.py, Part A,
and of step (1) of top_condition_730.py, which repeats the same SQL with a 730-day window).

Paper: Section 3 (Data) and Section 4. The 365-day pairs are the main sample: 175,282 letting-sale pairs (122,132
houses, 24,455 flats, the rest of other property types). The 730-day pairs enter the specification curve.
Construction: the first record of each rental listing with a UPRN, floor area 15-1000 m2 and annual asking rent GBP
2,000-500,000 (base.parquet); matched to the nearest category-A Land Registry sale of the same UPRN within W days
(cl_sales.parquet, price GBP 20,000-10m); one letting per sale (the nearest); the log rent-to-price ratio is trimmed at
its 1st and 99th percentiles over all pairs. Previous and next sales from cl_sales (2009 to mid-2021) are kept as the
original instruments (lprev, lnext); 04_extended_instruments.py adds the baseline instruments.

Inputs:  BUILT/base.parquet, BUILT/cl_sales.parquet
Outputs: BUILT/q1_same_lr.parquet (365 days), BUILT/q1_same_lr_730.parquet (730 days)
Run:     py replication/code/01_build/03_pairs.py --rebuild
         py replication/code/01_build/03_pairs.py --verify   (rebuild in memory, compare with BUILT, write nothing
         there; summary in output/logs/01_verify_03_pairs.csv)
"""
import numpy as np
import pandas as pd
from config import BUILT, LOGS
from buildutil import require_rebuild, log, connect, prep, compare, FLOOR_G

MODE = require_rebuild('03_pairs.py', verify=True)
c = connect(threads=6, memory='24GB')
c.sql(f"""create table R as select source_chunk||':'||source_record_number rid, uprn, listing_id, ptype, property_type,
       bedrooms, bathrooms, receptions, fa, {FLOOR_G} floor_g, ageband, sap, built_form, sector, q, d, annual_rent
      from '{BUILT}/base.parquet' where market='rent' and uprn is not null and fa between 15 and 1000
       and annual_rent between 2000 and 500000
      qualify row_number() over (partition by uprn, listing_id order by d)=1""")
c.sql("create table nlet as select uprn, count(*) n_lets from R group by 1")
c.sql(f"""create table S as select tid, uprn, price, d, buyer, let_before from '{BUILT}/cl_sales.parquet'
          where uprn is not null and price between 20000 and 10000000""")


def inst(name, side, offset=0):
    """Correlated subquery for the log price (or year) of the previous (side='prev') or next sale more than a year away."""
    cond = 's.d < least(p.d, p.sd) - 365 order by s.d desc' if side == 'prev' else 's.d > greatest(p.d, p.sd) + 365 order by s.d'
    off = f' offset {offset}' if offset else ''
    return (f'(select ln(s.price) from S s where s.uprn=p.uprn and {cond} limit 1{off}) l{name},\n'
            f'(select year(s.d) from S s where s.uprn=p.uprn and {cond} limit 1{off}) {name}_year')


def build(W, second_previous):
    c.sql(f"""create or replace table P as select r.*, s.tid, s.price, s.d sd, s.buyer, datediff('day', r.d, s.d) gap
      from R r join S s on s.uprn = r.uprn and abs(datediff('day', r.d, s.d)) <= {W}
      qualify row_number() over (partition by r.rid order by abs(datediff('day', r.d, s.d)))=1""")
    c.sql("create or replace table P1 as select * from P qualify row_number() over (partition by tid order by abs(gap))=1")
    cols = [inst('prev', 'prev')] + ([inst('prev2', 'prev', 1)] if second_previous else []) + [inst('next', 'next')]
    st = c.sql('select p.*, n.n_lets,\n' + ',\n'.join(cols) + '\nfrom P1 p join nlet n using (uprn)').df()
    st['y'] = np.log(100 * st.annual_rent / st.price)
    lo, hi = st.y.quantile([.01, .99])
    st = prep(st[st.y.between(lo, hi)].copy())
    st['lr'] = np.log(st.annual_rent)
    st['lp'] = np.log(st.price)
    for k in ['prev_year', 'prev2_year', 'next_year']:
        if k in st:
            st[k] = st[k].astype('Int64').astype(str)
    log(f'W={W}: pairs {len(st):,}', st.ptype.value_counts().to_dict())
    return st


rows = []
for W, second, name in [(365, True, 'q1_same_lr.parquet'), (730, False, 'q1_same_lr_730.parquet')]:
    st = build(W, second)
    if MODE == 'rebuild':
        st.to_parquet(BUILT / name)
    else:
        old = pd.read_parquet(BUILT / name)
        rows.append(compare(st, old, 'rid', ['tid', 'ptype', 'lr', 'lp', 'lprev', 'lnext', 'sap', 'floor_g'], name))
if MODE == 'verify':
    pd.DataFrame(rows).to_csv(LOGS / '01_verify_03_pairs.csv', index=False)
log('done')
