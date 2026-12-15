"""Adapter: Kenya KIHBS 2015-16 (KNBS) -> std/SPEC.md common records."""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pyreadstat

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "std"))
from common import validate_records, load_config, RECORDS_DIR  # noqa: E402

SLUG = "kenya_kihbs"
RAW = Path("D:/Housing Data/ke_knbs_kihbs/raw/HH_Information.dta")
OUT = RECORDS_DIR / f"{SLUG}.parquet"


def build() -> Path:
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    cols = ["county", "resid", "clid", "hhid", "weight", "i02", "i07", "i08", "i12_1"]
    d, _ = pyreadstat.read_dta(str(RAW), usecols=cols)
    for c in ["i02", "i07", "i08", "i12_1", "weight"]:
        d[c] = pd.to_numeric(d[c], errors="coerce")

    own = d[(d["i02"] == 1) & (d["i07"] > 0) & (d["i08"] > 0)].copy()
    ratio = own["i08"] / own["i07"]
    own = own[ratio.between(0.001, 0.2)].copy()

    oid = "KE:" + own["clid"].astype("Int64").astype(str) + "_" + own["hhid"].astype("Int64").astype(str)
    per = pd.Series("2015", index=own.index)
    dt = pd.to_datetime("2015-10-01")
    clu = "CL_" + own["clid"].fillna(-1).astype(int).astype(str)
    cty = "CTY_" + own["county"].fillna(-1).astype(int).astype(str)
    rm = own["i12_1"].where(lambda s: s.between(1, 30))
    w = own["weight"].fillna(1.0).clip(lower=1e-6)

    def make_side(side: str, concept: str, vals: pd.Series) -> pd.DataFrame:
        return pd.DataFrame({
            "dataset": SLUG,
            "obs_id": oid + ":" + side[0],
            "object_id": oid,
            "object_level": "survey_dwelling",
            "side": side,
            "concept": concept,
            "date": dt,
            "period": per,
            "value_nominal": vals.astype(float),
            "deposit_nominal": np.nan,
            "value_real": np.nan,
            "currency": "KES",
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
            "band_B1": clu, "band_B2": None, "band_B3": cty, "band_B4": None, "band_B5": "KE",
            "cluster": clu,
            "weight": w.astype(float),
            "wave": per,
            "geo_cluster": clu,
            "geo_county": cty,
            "geo_national": "KE",
        })

    rec = pd.concat([
        make_side("rent", "owner_hypothetical", own["i08"] * 12.0),
        make_side("price", "self_report", own["i07"]),
    ], ignore_index=True)
    rec = rec.drop_duplicates(subset=["obs_id"]).reset_index(drop=True)
    cfg = load_config(SLUG)
    validate_records(rec, cfg)
    rec.to_parquet(OUT, index=False)
    print(f"[{SLUG}] Wrote {len(rec):,} records ({len(own):,} owner dwellings) -> {OUT}")
    return OUT


if __name__ == "__main__":
    build()
