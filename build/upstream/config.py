"""Portable config shim for build/upstream/ scripts, delegating to code/00_config.py."""
import os
from importlib.machinery import SourceFileLoader
from pathlib import Path

CODE = Path(__file__).resolve().parent
PKG_ROOT = CODE.parents[1]
_cfg = SourceFileLoader("pkg_cfg", str(PKG_ROOT / "code" / "00_config.py")).load_module()

ROOT = PKG_ROOT
PROJECT = PKG_ROOT
OUT = PKG_ROOT / "out"
RESULTS = OUT / "upstream"
FIGURES = PKG_ROOT / "paper" / "figures"
TABLES = PKG_ROOT / "paper" / "tables"
LOGS = PKG_ROOT / "logs"
DERIVED = _cfg.BUILT_DIR
LOOKUPS = CODE / "lookups"
for _p in (RESULTS, FIGURES, TABLES, LOGS):
    _p.mkdir(parents=True, exist_ok=True)

RAW = _cfg.RAW_DIR
LINK = _cfg.LINK_DIR
BUILT = _cfg.BUILT_DIR
STD = _cfg.STD_DIR
CTBANDS = _cfg.CTBANDS_PARQUET

PPD = LINK / "linkage" / "ppd_address_transactions.parquet"
PAIRS = BUILT / "q1_pairs_365_ext.parquet"
PREV, PREV_YEAR, NEXT, NEXT_YEAR = "lprev_x", "prev_x_year", "lnext_x", "next_x_year"

CTRL = (
    "np.log(fa) + C(bedrooms) + C(bathrooms) + C(receptions) + C(floor_g) + C(ageband) + sap"
    " + C(built_form) + C(property_type)"
)
SEED = 20261115
