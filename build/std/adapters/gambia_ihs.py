"""Adapter: Gambia IHS 2015-16 (GBoS / World Bank) -> std/SPEC.md common records."""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pyreadstat

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "std"))
from common import validate_records, load_config, RECORDS_DIR  # noqa: E402

SLUG = "gambia_ihs"
RAW = Path("D:/Housing Data/gm_wb_ihs/raw/extracted")
OUT = RECORDS_DIR / f"{SLUG}.parquet"
PER = {1: 1.0, 2: 3.0, 3: 6.0, 4: 12.0}


def build() -> Path:
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    h, _ = pyreadstat.read_dta(str(RAW / "Part A Section 8-Housing.dta"))
    w, _ = pyreadstat.read_dta(str(RAW / "Household adjusted_weight.dta"))
    d = h.merge(w, on="eanum", how="left")
    d["rent_ann"] = (pd.to_numeric(d["s8bq3a"], errors="coerce").where(lambda s: s > 0)
                     / d["s8bq3b"].map(PER).astype(float)) * 12.0
    d["val"] = pd.to_numeric(d["s8bq2"], errors="coerce").where(lambda s: s > 0)
    own = d[(d["s8aq2"] == 1) & d["hhweight"].notna() & d["rent_ann"].notna() & d["val"].notna()].copy()

    oid = "GM:" + own["hid"].astype(str)
    ea = "EA" + own["eanum"].astype("Int64").astype(str)
    rm_col = next((c for c in ["s8aq5", "s8aq4", "rooms"] if c in own.columns), None)
    rm = pd.to_numeric(own[rm_col], errors="coerce").where(lambda s: s > 0) if rm_col else pd.Series(np.nan, index=own.index)

    def make_side(side: str, concept: str, vals: pd.Series) -> pd.DataFrame:
        return pd.DataFrame({
            "dataset": SLUG,
            "obs_id": oid + ":" + side[0],
            "object_id": oid,
            "object_level": "survey_dwelling",
            "side": side,
            "concept": concept,
            "date": pd.Timestamp("2015-07-01"),
            "period": "2015",
            "value_nominal": vals.astype(float),
            "deposit_nominal": np.nan,
            "value_real": np.nan,
            "currency": "GMD",
            "type": "house",
            "floor_area_m2": np.nan,
            "bedrooms": np.nan,
            "rooms": rm.astype(float),
            "built_year": np.nan,
            "floor_level": np.nan,
            "new_build": False,
            "flag_regulated": False,
            "flag_social": False,
            "flag_nonstandard_let": False,
            "flag_renewal": False,
            "band_B1": None, "band_B2": None, "band_B3": None, "band_B4": None, "band_B5": None,
            "cluster": ea,
            "weight": pd.to_numeric(own["hhweight"], errors="coerce").astype(float),
            "wave": "2015",
            "psu": ea,
            "geo_ea": ea,
            "geo_national": "GM",
        })

    rec = pd.concat([
        make_side("rent", "owner_hypothetical", own["rent_ann"]),
        make_side("price", "self_report", own["val"]),
    ], ignore_index=True)
    cfg = load_config(SLUG)
    validate_records(rec, cfg)
    rec.to_parquet(OUT, index=False)
    print(f"[{SLUG}] Wrote {len(rec):,} records ({len(own):,} owner dwellings) -> {OUT}")
    return OUT


if __name__ == "__main__":
    build()
