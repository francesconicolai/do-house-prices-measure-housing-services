#!/usr/bin/env python
"""
verify_build.py -- Verify local built Parquet files against build/DATA_MANIFEST.md.

Usage (from replication_package/build/):
    python verify_build.py
"""
from __future__ import annotations

import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
import duckdb

BUILD_DIR = Path(__file__).resolve().parent
PKG_ROOT = BUILD_DIR.parent
cfg = SourceFileLoader("pkg_cfg", str(PKG_ROOT / "code" / "00_config.py")).load_module()

EXPECTED_BUILT = {
    "base.parquet": 8_726_699,
    "epc_tenure.parquet": 23_274_749,
    "q1_same_lr.parquet": 175_282,
    "q1_pairs_365_ext.parquet": 175_282,
    "q1_pairs_730_ext.parquet": 279_973,
    "r_full_A.parquet": 1_223_951,
    "ms_stock.parquet": 10_784_399,
    "ms_rents.parquet": 982_826,
    "ms_sales.parquet": 12_151_247,
    "rent_text_flags.parquet": 1_571_814,
    "leases.parquet": 5_713_592,
    "epc_condition.parquet": 5_593_432,
    "epc_rec_costs.parquet": 23_636_414,
    "listing_condition.parquet": 5_385_029,
    "plot_inspire_extra.parquet": 655_739,
    "acs_bea_owner_units.parquet": 4_302_529,
    "diamond_supply_panel.parquet": 759,
}

EXPECTED_P365_MEANS = {
    "lr": 9.22490,
    "lp": 12.06392,
    "lprev_x": 11.73086,
    "lnext_x": 12.30508,
    "fa": 81.09766,
    "sap": 63.21093,
    "bedrooms": 2.60378,
}


def main() -> int:
    con = duckdb.connect()
    ok = True

    print(f"Checking HPM_BUILT: {cfg.BUILT_DIR}")
    for fn, exp_n in EXPECTED_BUILT.items():
        p = cfg.BUILT_DIR / fn
        if not p.exists():
            print(f"  [MISS] {fn}")
            ok = False
            continue
        n = con.execute(f"SELECT COUNT(*) FROM read_parquet('{p.as_posix()}')").fetchone()[0]
        status = "OK  " if n == exp_n else "DIFF"
        if n != exp_n:
            ok = False
        print(f"  [{status}] {fn:<30s} rows={n:>12,d} (expected {exp_n:>12,d})")

    p365 = cfg.BUILT_DIR / "q1_pairs_365_ext.parquet"
    if p365.exists():
        print("\nChecking q1_pairs_365_ext.parquet benchmark means:")
        for col, exp_m in EXPECTED_P365_MEANS.items():
            m = con.execute(f"SELECT AVG({col}) FROM read_parquet('{p365.as_posix()}')").fetchone()[0]
            diff = abs(m - exp_m)
            status = "OK  " if diff < 1e-4 else "DIFF"
            if diff >= 1e-4:
                ok = False
            print(f"  [{status}] {col:<10s} mean={m:.5f} (expected {exp_m:.5f})")

    std_files = sorted(cfg.STD_DIR.glob("*.parquet")) if cfg.STD_DIR.exists() else []
    tot_std = sum(
        con.execute(f"SELECT COUNT(*) FROM read_parquet('{p.as_posix()}')").fetchone()[0]
        for p in std_files
    )
    std_ok = (len(std_files) == 48 and tot_std == 73_884_231)
    if not std_ok:
        ok = False
    print(f"\nChecking HPM_STD: {len(std_files)}/48 files, {tot_std:,d} rows (expected 73,884,231) -> {'OK' if std_ok else 'DIFF'}")

    if cfg.CTBANDS_PARQUET.exists():
        n_ct = con.execute(f"SELECT COUNT(*) FROM read_parquet('{cfg.CTBANDS_PARQUET.as_posix()}')").fetchone()[0]
        print(f"Checking HPM_CTBANDS: {n_ct:,d} rows -> {'OK' if n_ct == 22_296_172 else 'DIFF'}")
    else:
        print(f"Checking HPM_CTBANDS: MISSING ({cfg.CTBANDS_PARQUET})")
        ok = False

    print("\nOverall verification:", "PASSED" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
