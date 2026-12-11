# Adapter: SEC EDGAR Form ABS-EE CMBS Multifamily Asset-Level Loan Tapes (Tier 1, dwelling/building).
# Run from the project root: py std/adapters/us_sec_absee.py
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

STD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STD))
import common as cm  # noqa: E402
from adapters.us_rhfs2024 import empty_records, finish  # noqa: E402

RAW = Path(r"D:\Housing Data\us_sec_absee\raw\cmbs_mf_properties.parquet")


def build():
    df = pd.read_parquet(RAW)
    dropped = {}
    n0 = len(df)
    mf = df[df["property_type"] == "MF"].copy()
    dropped["non_MF (MH)"] = int(n0 - len(mf))

    ok = (mf["val_sec"] > 0) & (mf["rev_sec"] > 0) & (mf["units"] > 0)
    dropped["missing_or_nonpos_val_rev_units"] = int((~ok).sum())
    mf = mf[ok].copy()

    mf["val_year"] = mf["val_sec_date"].astype(str).str.extract(r"(\d{4})")[0]
    mf["val_year"] = mf["val_year"].fillna(mf["file_date"].astype(str).str[:4])
    mf["addr_key"] = (
        mf["address"].fillna("").str.upper().str.strip()
        + "|"
        + mf["zip"].fillna("").str.strip().str[:5]
    )
    n_pre_dedup = len(mf)
    mf = mf.sort_values("file_date", ascending=False).drop_duplicates("addr_key").reset_index(drop=True)
    dropped["duplicate_property_across_trusts"] = int(n_pre_dedup - len(mf))

    mf["rev_pu"] = mf["rev_sec"] / mf["units"]
    mf["val_pu"] = mf["val_sec"] / mf["units"]
    mf["zip3"] = mf["zip"].fillna("").str.strip().str[:3]
    mf.loc[mf["zip3"].str.len() < 3, "zip3"] = None
    mf["state_clean"] = mf["state"].fillna("").str.strip().str.upper()
    mf.loc[mf["state_clean"] == "", "state_clean"] = None

    n = len(mf)
    r_rec = empty_records(n)
    p_rec = empty_records(n)

    for rec, side, concept, val_col in [
        (r_rec, "rent", "landlord_reported", "rev_pu"),
        (p_rec, "price", "appraisal", "val_pu"),
    ]:
        rec["dataset"] = "us_sec_absee"
        rec["obs_id"] = [f"absee_{side[0]}_{i}" for i in range(n)]
        rec["object_id"] = [f"mf_{i}" for i in range(n)]
        rec["side"] = side
        rec["concept"] = concept
        rec["type"] = "flat"
        rec["period"] = mf["val_year"].astype(str)
        rec["wave"] = mf["val_year"].astype(str)
        rec["date"] = pd.to_datetime(mf["val_year"].astype(str) + "-07-01", errors="coerce")
        rec["currency"] = "USD"
        rec["value_nominal"] = mf[val_col].astype(float)
        rec["year_built"] = pd.to_numeric(mf["year_built"], errors="coerce")
        rec["geo_zip3"] = mf["zip3"]
        rec["geo_state"] = mf["state_clean"]
        rec["cluster"] = mf["zip3"].fillna(mf["state_clean"])
        rec["x_log_units"] = np.log(mf["units"].astype(float))
        rec["x_occ_sec"] = pd.to_numeric(mf["occ_sec"], errors="coerce")
        rec["x_noi_pu"] = np.where(mf["noi_sec"] > 0, mf["noi_sec"] / mf["units"], np.nan)
        rec["flag_regulated"] = False
        rec["flag_social"] = False
        rec["flag_nonstandard_let"] = False
        rec["weight"] = 1.0

    out_df = pd.concat([r_rec, p_rec], ignore_index=True)
    out_path, meta = finish(
        out_df,
        slug="us_sec_absee",
        iso3="USA",
        adapter_version="1.0",
        sources={"raw_parquet": str(RAW), "sha256": cm.file_sha256(RAW)},
        dropped=dropped,
        extra_meta={"unique_mf_properties": int(n), "states": int(mf["state_clean"].nunique())},
    )
    print(f"Wrote {out_path} ({meta['rows']} rows), validation errors={meta['validation']['errors']}")


if __name__ == "__main__":
    build()
