# Adapter: US Panel Study of Income Dynamics (PSID) 2017-2023 Owner Hypothetical Rent & House Value (Tier 2, survey_dwelling).
# Run from the project root: py std/adapters/us_psid.py
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

STD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STD))
import common as cm  # noqa: E402
from adapters.us_rhfs2024 import empty_records, finish  # noqa: E402

PANEL = Path(r"D:\Housing Data\us_psid\psid_housing_panel_1999_2023.parquet")


def build():
    df = pd.read_parquet(PANEL)
    dropped = {}
    # Assign a persistent physical dwelling spell ID per household: increments whenever moved == 1
    df = df.dropna(subset=["pid"]).sort_values(["pid", "wave"]).copy()
    df["move_inc"] = (df["moved"] == 1).astype(int)
    df["spell"] = df.groupby("pid")["move_inc"].cumsum()
    df["dwell_id"] = df["pid"].astype(int).astype(str) + "_s" + df["spell"].astype(int).astype(str)

    own = df[df["tenure"] == 1].copy()
    own = own[(own["wave"] >= 2017) & (own["house_val"] >= 10000) & (own["annual_rent_hyp"] >= 1200) & (own["annual_rent_hyp"] <= 250000)].copy()
    own = own[own["state"].notna() & (own["state"] > 0) & (own["state"] < 98)].copy()
    own = own.reset_index(drop=True)

    n = len(own)
    r_rec = empty_records(n)
    p_rec = empty_records(n)

    for rec, side, concept, val_col in [
        (r_rec, "rent", "owner_hypothetical", "annual_rent_hyp"),
        (p_rec, "price", "self_report", "house_val"),
    ]:
        rec["dataset"] = "us_psid"
        rec["obs_id"] = [f"psid_{side[0]}_{i}" for i in range(n)]
        rec["object_id"] = own["dwell_id"].astype(str)
        rec["side"] = side
        rec["concept"] = concept
        rec["type"] = "house"
        rec["period"] = own["wave"].astype(int).astype(str)
        rec["wave"] = own["wave"].astype(int).astype(str)
        rec["date"] = pd.to_datetime(own["wave"].astype(int).astype(str) + "-05-01")
        rec["currency"] = "USD"
        rec["value_nominal"] = own[val_col].astype(float)
        rec["rooms"] = pd.to_numeric(own["rooms"], errors="coerce")
        rec["geo_state"] = own["state"].astype(int).astype(str).str.zfill(2)
        rec["geo_national"] = "USA"
        rec["cluster"] = own["pid"].astype(int).astype(str)
        rec["weight"] = np.where((own["weight"] > 0) & np.isfinite(own["weight"]), own["weight"], 1.0)
        rec["flag_regulated"] = False
        rec["flag_social"] = False
        rec["flag_nonstandard_let"] = False

    out_df = pd.concat([r_rec, p_rec], ignore_index=True)
    out_path, meta = finish(
        out_df,
        slug="us_psid",
        iso3="USA",
        adapter_version="1.0",
        sources={"panel_parquet": str(PANEL), "sha256": cm.file_sha256(PANEL)},
        dropped=dropped,
        extra_meta={"unique_dwellings": int(own["dwell_id"].nunique()), "unique_households": int(own["pid"].nunique())},
    )
    print(f"Wrote {out_path} ({meta['rows']} rows), validation errors={meta['validation']['errors']}")


if __name__ == "__main__":
    build()
