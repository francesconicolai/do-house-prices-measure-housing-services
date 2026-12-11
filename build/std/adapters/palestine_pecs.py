"""Adapter: Palestine PECS 2023 (PCBS / World Bank) -> std/SPEC.md common records."""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pyreadstat

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "std"))
from common import validate_records, load_config, RECORDS_DIR  # noqa: E402

SLUG = "palestine_pecs"
RAW = Path("D:/Housing Data/ps_pcbs_pecs/raw/extracted")
OUT = RECORDS_DIR / f"{SLUG}.parquet"
FX = {1: 1.0, 2: 3.687 / 0.709, 3: 3.687}  # NIS per unit


def build() -> Path:
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    m, _ = pyreadstat.read_dta(str(RAW / "main.dta"))
    w, _ = pyreadstat.read_dta(str(RAW / "hhweight.dta"))
    d = m.merge(w.drop(columns=["id08"], errors="ignore"), on="id00", how="inner")
    for c in ["s4qh3", "s4qh10_1", "s4qh10_1_1", "s4qh10_2", "s4qh10_1_2", "s4qh11"]:
        if c in d.columns:
            d[c] = pd.to_numeric(d[c], errors="coerce")
    d["val"] = d["s4qh10_1_1"] * d["s4qh10_1_2"].map(FX)
    d["rent_ann"] = d["s4qh10_1"] * d["s4qh10_2"].map(FX) * 12.0
    own = d[(d["s4qh3"] == 1) & (d["val"] > 0) & (d["rent_ann"] > 0)].copy()

    oid = "PS:" + own["id00"].astype(str)
    psu_col = next((c for c in ["id04", "psu", "ea"] if c in own.columns), "wbgs")
    psu = "PSU" + own[psu_col].astype("Int64").astype(str)
    reg = "R" + own["wbgs"].fillna(-1).astype(int).astype(str)
    rm = pd.to_numeric(own["s4qh11"], errors="coerce").where(lambda s: s > 0) if "s4qh11" in own.columns else pd.Series(np.nan, index=own.index)
    wcol = next((c for c in ["rw", "hhweight", "weight"] if c in own.columns), None)
    wt = pd.to_numeric(own[wcol], errors="coerce").fillna(1.0).clip(lower=1e-6) if wcol else pd.Series(1.0, index=own.index)

    def make_side(side: str, concept: str, vals: pd.Series) -> pd.DataFrame:
        return pd.DataFrame({
            "dataset": SLUG,
            "obs_id": oid + ":" + side[0],
            "object_id": oid,
            "object_level": "survey_dwelling",
            "side": side,
            "concept": concept,
            "date": pd.Timestamp("2023-07-01"),
            "period": "2023",
            "value_nominal": vals.astype(float),
            "deposit_nominal": np.nan,
            "value_real": np.nan,
            "currency": "ILS",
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
            "cluster": psu,
            "weight": wt.astype(float),
            "wave": "2023",
            "psu": psu,
            "geo_psu": psu,
            "geo_region": reg,
            "geo_national": "PS",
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
