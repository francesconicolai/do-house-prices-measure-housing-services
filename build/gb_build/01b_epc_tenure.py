import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
"""EPC tenure by UPRN and certificate date, used to classify sales as sales to landlords or to owner-occupiers.

Paper: input to the sale classification of 02_build_sales.py (letting-sale pairs, Section 4; landlord sorting, Section 7).
The original file BUILT/epc_tenure.parquet (4 November 2026) has no surviving build script; this step rebuilds it from
the EPC register bulk files with the same columns, and --verify compares the rebuild with the existing file.

Input:  EPC register bulk files certificates-2012.csv ... certificates-2026.csv in WRCB_EPC_BULK (see 06_measurement_stock.py)
Output: BUILT/epc_tenure.parquet (uprn, cert_date, tenure, transaction_type; one row per certificate)
Run:    py replication/code/01_build/01b_epc_tenure.py --rebuild   (or --verify)
"""
import os
from pathlib import Path

from buildutil import connect, log, require_rebuild
from config import BUILT, RAW

mode = require_rebuild('01b_epc_tenure.py', verify=True)
EPC_DIR = Path(os.environ.get('WRCB_EPC_BULK', RAW / 'gb_epc_bulk'))
files = ', '.join(f"'{(EPC_DIR / f'certificates-{y}.csv').as_posix()}'" for y in range(2012, 2027))
c = connect(threads=8, memory='24GB', preserve_order=False)
# certificates with a UPRN; tenure labels lower-cased (the register mixes 'Owner-occupied' and 'owner-occupied')
c.sql(f"""create table T as select try_cast(uprn as bigint) uprn, try_cast(lodgement_date as date) cert_date,
            lower(tenure) tenure, transaction_type
          from read_csv([{files}], all_varchar=true, union_by_name=true, parallel=true)
          where try_cast(uprn as bigint) is not null""")
log('certificates', c.sql('select count(*) from T').fetchone()[0])
if mode == 'rebuild':
    c.sql(f"copy T to '{(BUILT / 'epc_tenure.parquet').as_posix()}' (format parquet)")
    log('written', BUILT / 'epc_tenure.parquet')
else:
    old = (BUILT / 'epc_tenure.parquet').as_posix()
    for lab, q in [('rows', 'select count(*) from {}'), ('distinct uprn', 'select count(distinct uprn) from {}')]:
        log(lab, 'rebuild', c.sql(q.format('T')).fetchone()[0], 'existing', c.sql(q.format(f"'{old}'")).fetchone()[0])
    diff = c.sql(f"""select count(*) from (select uprn, cert_date, tenure, transaction_type from T
                     except all select uprn, cert_date, tenure, transaction_type from '{old}')""").fetchone()[0]
    log('rows in the rebuild not in the existing file', diff)
