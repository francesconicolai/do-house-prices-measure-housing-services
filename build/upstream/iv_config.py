"""Portable IV config shim for build/upstream/ scripts, delegating to code/00_config.py."""
import os
from importlib.machinery import SourceFileLoader
from pathlib import Path

_PKG_ROOT = Path(__file__).resolve().parents[2]
_cfg = SourceFileLoader("pkg_cfg", str(_PKG_ROOT / "code" / "00_config.py")).load_module()

D = _cfg.BUILT_DIR
ORIG = os.environ.get("IV_SET", "ext") == "orig"
PAIRS = D / ("q1_same_lr.parquet" if ORIG else "q1_pairs_365_ext.parquet")
PREV, PREV_YEAR, NEXT, NEXT_YEAR = (
    ("lprev", "prev_year", "lnext", "next_year")
    if ORIG
    else ("lprev_x", "prev_x_year", "lnext_x", "next_x_year")
)
SUFFIX = "" if ORIG else "_ext"
PPD = str(_cfg.LINK_DIR / "linkage" / "ppd_address_transactions.parquet").replace("\\", "/")
