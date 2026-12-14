"""
Central Python configuration for Replication Package
"Do House Prices and Rents Measure the Same Housing Services?"
Authors: Francesco Nicolai and Simona Risteska

All external data paths are controlled by environment variables (HPM_* with
legacy WRCB_* fallback). No script hardcodes local paths outside defaults.
"""
from __future__ import annotations

import os
from pathlib import Path


def _env(primary: str, legacy: str | None = None, default: str = "") -> str:
    val = os.environ.get(primary, "").strip()
    if val:
        return val
    if legacy:
        val2 = os.environ.get(legacy, "").strip()
        if val2:
            return val2
    return default


PKG_ROOT = Path(__file__).resolve().parent.parent
PARENT_REPO = PKG_ROOT.parent

RAW_DIR = Path(_env("HPM_RAW", "WRCB_RAW", "D:/Housing Data"))
BUILT_DIR = Path(_env("HPM_BUILT", "WRCB_BUILT", "D:/Housing Analysis/HOUSING_YIELDS_20261104/data"))
STD_DIR = Path(_env("HPM_STD", "WRCB_STD", "D:/Housing Analysis/STD_20261114/records"))
LINK_DIR = Path(_env(
    "HPM_LINK",
    "HPM_LISTINGS_RAW",
    "D:/Housing Analysis/LISTING_TRANSACTION_MECHANISMS_20261031",
))
LISTINGS_DIR = LINK_DIR
ZOOPLA_RAW_DIR = Path(_env(
    "HPM_ZOOPLA_RAW",
    None,
    "Dropbox/Work/Datasets/Zoopla/Dataset",
))
CTBANDS_PARQUET = Path(_env(
    "HPM_CTBANDS",
    "WRCB_CTBANDS",
    str(PARENT_REPO.parent / "council-tax-bands-ew" / "combined_council_tax_bands.parquet"),
))

OUT_DIR = PKG_ROOT / "out"
PAPER_DIR = PKG_ROOT / "paper"
TAB_DIR = PAPER_DIR / "tables"
FIG_DIR = PAPER_DIR / "figures"
LOG_DIR = PKG_ROOT / "logs"

for _d in (OUT_DIR, TAB_DIR, FIG_DIR, LOG_DIR):
    _d.mkdir(parents=True, exist_ok=True)

SEED = 20261207
