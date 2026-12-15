"""Adapter: Myanmar MPLCS 2015 (CSO / World Bank / UNDP) -> std/SPEC.md common records."""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pyreadstat

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "std"))
from common import validate_records, load_config, RECORDS_DIR  # noqa: E402

SLUG = "myanmar_mplcs"
RAW = Path("D:/Housing Data/mm_wb_mplcs/raw/extracted/01_world_bank_mplcs-hh_all_data_set.dta")
OUT = RECORDS_DIR / f"{SLUG}.parquet"


def build() -> Path:
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    cols = ["questionnaire_no", "id1", "id6_ea_code", "hh_wt", "q6_7", "q6_10", "q6_12c", "q6_12d", "q6_14", "q6_16"]
    d, _ = pyreadstat.read_dta(str(RAW), encoding="latin1", usecols=cols)
    for c in cols:
        d[c] = pd.to_numeric(d[c], errors="coerce")

    d["value"] = np.where(d["q6_12c"] == 1, d["q6_12d"], d["q6_14"])
    d["rent_m"] = d["q6_16"].where(~d["q6_16"].isin([9999, 99999, 999999, 9999999]))
    own = d[(d["q6_10"] == 1) & (d["value"] > 0) & (d["rent_m"] > 0)].copy()
    ratio = own["rent_m"] / own["value"]
    own = own[ratio.between(0.001, 0.2)].copy()

    oid = "MM:" + own["questionnaire_no"].astype("Int64").astype(str)
    per = pd.Series("2015", index=own.index)
    dt = pd.to_datetime("2015-02-01")
    ea = "EA_" + own["id6_ea_code"].fillna(-1).astype(int).astype(str)
    reg = "R_" + own["id1"].fillna(-1).astype(int).astype(str)
    dtype = np.where(own["q6_12c"] == 1, "flat", "house")
    rm = own["q6_7"].where(lambda s: s.between(1, 30))
    w = own["hh_wt"].fillna(1.0).clip(lower=1e-6)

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
            "currency": "MMK",
            "type": dtype,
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
            "band_B1": ea, "band_B2": None, "band_B3": None, "band_B4": reg, "band_B5": "MM",
            "cluster": ea,
            "weight": w.astype(float),
            "wave": per,
            "geo_ea": ea,
            "geo_region": reg,
            "geo_national": "MM",
        })

    rec = pd.concat([
        make_side("rent", "owner_hypothetical", own["rent_m"] * 12.0),
        make_side("price", "self_report", own["value"]),
    ], ignore_index=True)
    rec = rec.drop_duplicates(subset=["obs_id"]).reset_index(drop=True)
    cfg = load_config(SLUG)
    validate_records(rec, cfg)
    rec.to_parquet(OUT, index=False)
    print(f"[{SLUG}] Wrote {len(rec):,} records ({len(own):,} owner dwellings) -> {OUT}")
    return OUT


if __name__ == "__main__":
    build()
