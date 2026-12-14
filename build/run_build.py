#!/usr/bin/env python
"""
run_build.py -- Master Python driver for Stage 1 (raw-to-built panels).

Paper:   Do House Prices and Rents Measure the Same Housing Services?
Authors: Francesco Nicolai and Simona Risteska

Usage (from replication_package/build/):
    python run_build.py --dry-run
    python run_build.py --stage=gb
    python run_build.py --stage=std
    python run_build.py --stage=upstream
    python run_build.py --stage=all
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

BUILD_DIR = Path(__file__).resolve().parent
PKG_ROOT = BUILD_DIR.parent

GB_STEPS = [
    ("gb_build/01_build_base.py", "base.parquet"),
    ("gb_build/01b_epc_tenure.py", "epc_tenure.parquet"),
    ("gb_build/02_build_sales.py", "sales.parquet"),
    ("gb_build/03_pairs.py", "q1_same_lr.parquet"),
    ("gb_build/04_extended_instruments.py", "q1_pairs_365_ext.parquet"),
    ("gb_build/05_full_sample.py", "q1_pairs_730_ext.parquet"),
    ("gb_build/06_measurement_stock.py", "ms_stock.parquet"),
    ("gb_build/07_check_built.py", None),
    ("gb_build/08_ahs_long.py", None),
    ("gb_build/09_ahs_pairs.py", None),
    ("gb_build/12_rent_text_flags.py", "rent_text_flags.parquet"),
    ("gb_build/13_gbladder_pairs.py", "gbladder_pairs365_raw.parquet"),
    ("gb_build/14_build_leases.py", "leases.parquet"),
    ("gb_build/15_build_condition_epc.py", "epc_condition.parquet"),
    ("gb_build/16_build_epc_costs.py", "epc_rec_costs.parquet"),
    ("gb_build/17_build_condition_text.py", "listing_condition.parquet"),
    ("gb_build/18_build_verisk.py", None),
    ("gb_build/19_build_plot_inspire.py", "plot_inspire_extra.parquet"),
    ("gb_build/20_build_acs_bea_owner_units.py", "acs_bea_owner_units.parquet"),
    ("gb_build/21_build_diamond_supply_panel.py", "diamond_supply_panel.parquet"),
]

UPSTREAM_STEPS = [
    ("upstream/01_uk_iv_diagnostics.py", "02_iv_diagnostics.csv"),
    ("upstream/02_uk_home_reverse.py", "03_reverse_elasticity.csv"),
    ("upstream/03_uk_persistent_covariance.py", "03_persistent_covariance.csv"),
    ("upstream/04_uk_within_home.py", "03_within_home.csv"),
    ("upstream/05_uk_area_scale.py", "03_scale_product.csv"),
    ("upstream/06_uk_area_changes.py", "03_scale_changes.csv"),
    ("upstream/07_ireland_scale.py", "03_ie_scale_product.csv"),
    ("upstream/08_uk_all_records.py", "Z_all_records.csv"),
    ("upstream/09_uk_full_stock_ts2sls.py", "Z_full_stock_ts2sls.csv"),
    ("upstream/10_uk_selection_surcharge.py", "Z_selection_surcharge.csv"),
    ("upstream/11_uk_neighbour_iv.py", "Z_cheshire_sheppard.csv"),
    ("upstream/12_uk_ehcs_same_dwelling.py", "Z_ehcs_same_dwelling.csv"),
    ("upstream/13_uk_ehcs_extensions.py", "Z_ehcs_extensions.csv"),
    ("upstream/14_uk_htb_london.py", "Z_mech_htb_london.csv"),
    ("upstream/15_uk_company_landlords.py", "Z_newdata_company_moktan.csv"),
    ("upstream/16_hist_amsterdam_beta.py", "results_amsterdam_beta.csv"),
    ("upstream/17_ie_scale_estimate.py", "ie_scale_product_bootdraws.csv"),
    ("upstream/18_pt_scale_product.py", "pt_scale_product.csv"),
    ("upstream/19_sf_block_scale.py", "sf_block_scale_v3.csv"),
    ("upstream/20_us_ahs_reverse.py", "results_us_reverse_elasticity.csv"),
    ("upstream/21_us_ahs_same_household.py", "Z_ahs_same_household.csv"),
    ("upstream/22_us_decadal_1980_2000.py", "decadal_1980_2000_areas.csv"),
    ("upstream/23_us_decadal_metro.py", "decadal_metro_areas.csv"),
]


def main() -> int:
    ap = argparse.ArgumentParser(description="Build raw-to-analysis panels and upstream CSVs.")
    ap.add_argument("--stage", choices=["gb", "std", "upstream", "all"], default="gb")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    from importlib.machinery import SourceFileLoader
    cfg = SourceFileLoader("pkg_cfg", str(PKG_ROOT / "code" / "00_config.py")).load_module()

    print("=" * 68)
    print("Do House Prices and Rents Measure the Same Housing Services? - Build Driver")
    print(f"HPM_RAW:   {cfg.RAW_DIR}")
    print(f"HPM_BUILT: {cfg.BUILT_DIR}")
    print(f"HPM_STD:   {cfg.STD_DIR}")
    print(f"Stage:     {args.stage}")
    print("=" * 68)

    steps = []
    if args.stage in ("gb", "all"):
        for script, out_name in GB_STEPS:
            out_path = (cfg.BUILT_DIR / out_name) if out_name else None
            steps.append((BUILD_DIR / script, out_path))
    if args.stage in ("std", "all"):
        steps.append((BUILD_DIR / "std" / "engine.py", None))
    if args.stage in ("upstream", "all"):
        up_out = PKG_ROOT / "out" / "upstream"
        for script, out_name in UPSTREAM_STEPS:
            out_path = (up_out / out_name) if out_name else None
            steps.append((BUILD_DIR / script, out_path))

    env = os.environ.copy()
    up_dir = str(BUILD_DIR / "upstream")
    env["PYTHONPATH"] = up_dir + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")

    for i, (script_path, out_path) in enumerate(steps, 1):
        rel = script_path.relative_to(BUILD_DIR)
        if not args.force and out_path is not None and out_path.exists():
            print(f"[{i:02d}/{len(steps):02d}] SKIP  {rel} (exists: {out_path.name})")
            continue
        if args.dry_run:
            print(f"[{i:02d}/{len(steps):02d}] PLAN  {rel}")
            continue
        print(f"[{i:02d}/{len(steps):02d}] RUN   {rel} ... ", end="", flush=True)
        t0 = time.time()
        res = subprocess.run([sys.executable, str(script_path)], cwd=str(PKG_ROOT), env=env)
        dt = time.time() - t0
        if res.returncode != 0:
            print(f"FAILED (exit {res.returncode}, {dt:.1f}s)")
            return res.returncode
        print(f"OK ({dt:.1f}s)")

    print("\nBuild stage finished cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
