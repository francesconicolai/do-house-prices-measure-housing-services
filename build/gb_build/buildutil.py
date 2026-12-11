"""Helpers shared by the build scripts in code/01_build.

Every build script writes to BUILT (config.py) under the names the analysis scripts read. The build takes hours and the
built files already exist, so each script refuses to run unless it is called with --rebuild.
"""
import sys
import time

import duckdb

T0 = time.time()


def require_rebuild(name, verify=False):
    """Exit unless --rebuild (or, for steps that support it, --verify) is on the command line.

    Returns 'rebuild' or 'verify'. In verify mode a step rebuilds its output in memory and compares it with the existing
    file in BUILT without writing anything.
    """
    args = sys.argv[1:]
    if '--rebuild' in args:
        return 'rebuild'
    if verify and '--verify' in args:
        return 'verify'
    print(f'{name}: not run. This build step overwrites files in BUILT and can take hours.\n'
          f'Run `py {name} --rebuild` to rebuild it'
          + (', or `--verify` to rebuild in memory and compare with the file in BUILT.' if verify else '.'))
    sys.exit(0)


def compare(new, old, key, cols, label):
    """Compare a rebuilt frame with the existing built file on key; print and return a one-row summary."""
    import numpy as np
    import pandas as pd
    m = new.merge(old, on=key, how='outer', suffixes=('_new', '_old'), indicator=True)
    out = dict(file=label, rows_new=len(new), rows_old=len(old), only_new=int((m._merge == 'left_only').sum()),
               only_old=int((m._merge == 'right_only').sum()))
    b = m[m._merge == 'both']
    for k in cols:
        a, o = b[f'{k}_new'], b[f'{k}_old']
        if pd.api.types.is_numeric_dtype(a) and pd.api.types.is_numeric_dtype(o):
            same = np.isclose(a.astype(float), o.astype(float), equal_nan=True)
        else:
            same = (a.astype(str) == o.astype(str)).to_numpy()
        out[f'diff_{k}'] = int((~same).sum())
    print(out, flush=True)
    return out


def log(*a):
    print(f'[{time.time() - T0:6.0f}s]', *a, flush=True)


def connect(path=None, threads=8, memory='24GB', preserve_order=True):
    """DuckDB connection with the settings of the original build scripts."""
    c = duckdb.connect(str(path) if path else ':memory:')
    c.sql(f"set enable_progress_bar=false; set threads={threads}; set memory_limit='{memory}'")
    if not preserve_order:
        c.sql('set preserve_insertion_order=false')
    return c


# Floor-level groups used by the pair files (EPC floor_level strings)
FLOOR_G = ("case when floor_level in ('Ground','ground floor','0','00') then 'ground' "
           "when floor_level in ('Basement','-1') then 'basement' "
           "when floor_level is null or floor_level in ('NODATA!','') then null else 'upper' end")


def prep(d):
    """Fill missing categorical traits with 'na' and SAP with its median, add the quarter label (as q1_tests.py)."""
    for k in ['floor_g', 'ageband', 'built_form', 'property_type']:
        d[k] = d[k].fillna('na')
    d['sap'] = d.sap.fillna(d.sap.median())
    d['yq'] = d.q.astype(str)
    return d.reset_index(drop=True)
