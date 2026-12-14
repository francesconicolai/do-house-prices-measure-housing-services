"""Portable config shim for build/gb_build/ scripts, delegating to code/00_config.py."""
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
for _p in (RESULTS, FIGURES, TABLES, LOGS):
    _p.mkdir(parents=True, exist_ok=True)

RAW = _cfg.RAW_DIR
LINK = _cfg.LINK_DIR
BUILT = _cfg.BUILT_DIR
STD = _cfg.STD_DIR
ZOOPLA_RAW = _cfg.ZOOPLA_RAW_DIR
CTBANDS = _cfg.CTBANDS_PARQUET

PPD = LINK / "linkage" / "ppd_address_transactions.parquet"
PAIRS = BUILT / "q1_pairs_365_ext.parquet"
SEED = _cfg.SEED
