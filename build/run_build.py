#!/usr/bin/env python
"""
run_build.py -- Master Python driver for Stage 1 (raw-to-built panels).

Paper:   Do House Prices and Rents Measure the Same Housing Services?
Authors: Francesco Nicolai and Simona Risteska

Usage (from replication_package/build/):
    python run_build.py --dry-run
    python run_build.py --stage=gb
    python run_build.py --stage=std
    python run_build.py --stage=all
"""
from __future__ import annotations

import argparse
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
]


def main() -> int:
    ap = argparse.ArgumentParser(description="Build raw-to-analysis panels.")
    ap.add_argument("--stage", choices=["gb", "std", "all"], default="gb")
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
        res = subprocess.run([sys.executable, str(script_path)], cwd=str(PKG_ROOT))
        dt = time.time() - t0
        if res.returncode != 0:
            print(f"FAILED (exit {res.returncode}, {dt:.1f}s)")
            return res.returncode
        print(f"OK ({dt:.1f}s)")

    print("\nBuild stage finished cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
