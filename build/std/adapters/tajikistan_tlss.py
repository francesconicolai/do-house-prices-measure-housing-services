"""Adapter: Tajikistan LSMS 1999 (World Bank) -> std/SPEC.md common records."""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pyreadstat

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "std"))
from common import validate_records, load_config, RECORDS_DIR  # noqa: E402

SLUG = "tajikistan_tlss"
RAW = Path("D:/Housing Data/tj_wb_tlss/raw/extracted/1999")
OUT = RECORDS_DIR / f"{SLUG}.parquet"
TO_MONTH = {3: 30.0, 4: 52.0 / 12.0, 5: 1.0, 6: 1.0 / 3.0, 7: 1.0 / 6.0, 8: 1.0 / 12.0}


def build() -> Path:
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    d, _ = pyreadstat.read_dta(str(RAW / "SSEC2.DTA"))
    h, _ = pyreadstat.read_dta(str(RAW / "SHLDDTA.DTA"), usecols=["hhid", "region", "settlm"])
    d = d.merge(h, on="hhid", how="left")
    d["val"] = pd.to_numeric(d["s2bq7"], errors="coerce").where(lambda s: s > 0)
    fac = d["s2bq8_1"].map(TO_MONTH)
    d["rent_ann"] = (pd.to_numeric(d["s2bq8"], errors="coerce") * fac * 12.0).where(lambda s: s > 0)
    own = d[(d["s2bq1"] == 1) & d["val"].notna() & d["rent_ann"].notna()].copy()

    oid = "TJ:" + own["hhid"].astype("Int64").astype(str)
    psu = "PSU" + own["pop_pt"].astype("Int64").astype(str)
    reg = "R" + own["region"].fillna(-1).astype(int).astype(str)
    rm_col = next((c for c in ["s2aq3", "s2aq4", "rooms"] if c in own.columns), None)
    rm = pd.to_numeric(own[rm_col], errors="coerce").where(lambda s: s > 0) if rm_col else pd.Series(np.nan, index=own.index)

    def make_side(side: str, concept: str, vals: pd.Series) -> pd.DataFrame:
        return pd.DataFrame({
            "dataset": SLUG,
            "obs_id": oid + ":" + side[0],
            "object_id": oid,
            "object_level": "survey_dwelling",
            "side": side,
            "concept": concept,
            "date": pd.Timestamp("1999-05-01"),
            "period": "1999",
            "value_nominal": vals.astype(float),
            "deposit_nominal": np.nan,
            "value_real": np.nan,
            "currency": "TJR",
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
            "weight": 1.0,
            "wave": "1999",
            "psu": psu,
            "geo_psu": psu,
            "geo_region": reg,
            "geo_national": "TJ",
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
