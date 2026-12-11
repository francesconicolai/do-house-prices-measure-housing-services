import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
"""Extended previous- and next-sale instruments (cleaned copy of step (2) of top_condition_730.py).

Paper: Section 4.1-4.2. The baseline instruments of the main estimate (decision of 5 November 2026):
  lprev_x  log price of the latest category-A sale of the UPRN more than 365 days before both the letting and the pair
           sale, from the full Land Registry file (direct UPRN, 1995-2021);
  lnext_x  log price of the first category-A sale more than 365 days after both, found through the Land Registry address
           key of the UPRN so that resales up to May 2026 count;
  prev_x_year, next_x_year  the years of those sales, which enter the regressions as effects.
The rows of each pair file are unchanged; only these columns (and the prices and dates behind them) are added.

Inputs:  PPD (config), BUILT/q1_same_lr.parquet, BUILT/q1_same_lr_730.parquet (03_pairs.py)
Outputs: BUILT/q1_pairs_365_ext.parquet (config.PAIRS), BUILT/q1_pairs_730_ext.parquet
Run:     py replication/code/01_build/04_extended_instruments.py --rebuild
         py replication/code/01_build/04_extended_instruments.py --verify   (compare with BUILT, write nothing there;
         summary in output/logs/01_verify_04_extended_instruments.csv)
"""
import numpy as np
import pandas as pd
from config import BUILT, PPD, LOGS
from buildutil import require_rebuild, log, connect, compare

MODE = require_rebuild('04_extended_instruments.py', verify=True)
c = connect(threads=8, memory='28GB')
c.sql(f"""create or replace table A as select try_cast(direct_uprn as bigint) uprn, address_key, cast(d as date) d, price
          from '{PPD}' where cat='A' and price between 20000 and 10000000""")
c.sql("create or replace table K as select distinct uprn, address_key from A where uprn is not null and address_key is not null")


def add_ext(st):
    c.register('pp', st[['rid', 'uprn', 'd', 'sd']])
    pv = c.sql("""select p.rid, arg_max(a.price, a.d) p_prev_x, max(a.d) d_prev_x from pp p join A a on a.uprn = p.uprn
                  where a.d < least(cast(p.d as date), cast(p.sd as date)) - interval 365 day group by p.rid""").df()
    nx = c.sql("""select p.rid, arg_min(a.price, a.d) p_next_x, min(a.d) d_next_x
                  from pp p join K k on k.uprn = p.uprn join A a on a.address_key = k.address_key
                  where a.d > greatest(cast(p.d as date), cast(p.sd as date)) + interval 365 day group by p.rid""").df()
    st = st.merge(pv, on='rid', how='left').merge(nx, on='rid', how='left')
    st['lprev_x'] = np.log(st.p_prev_x)
    st['prev_x_year'] = pd.to_datetime(st.d_prev_x).dt.year.astype('Int64').astype(str)
    st['lnext_x'] = np.log(st.p_next_x)
    st['next_x_year'] = pd.to_datetime(st.d_next_x).dt.year.astype('Int64').astype(str)
    return st


rows = []
for W, src in [(365, 'q1_same_lr.parquet'), (730, 'q1_same_lr_730.parquet')]:
    st = add_ext(pd.read_parquet(BUILT / src))
    log(f'W={W}: pairs {len(st):,}; with lprev_x {st.lprev_x.notna().mean():.3f}, lnext_x {st.lnext_x.notna().mean():.3f}')
    name = f'q1_pairs_{W}_ext.parquet'
    if MODE == 'rebuild':
        st.to_parquet(BUILT / name)
    else:
        rows.append(compare(st, pd.read_parquet(BUILT / name), 'rid', ['lprev_x', 'prev_x_year', 'lnext_x', 'next_x_year'], name))
if MODE == 'verify':
    pd.DataFrame(rows).to_csv(LOGS / '01_verify_04_extended_instruments.csv', index=False)
log('done')
