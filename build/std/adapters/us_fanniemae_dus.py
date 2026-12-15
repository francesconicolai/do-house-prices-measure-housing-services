# Adapter: Fannie Mae DUS Disclose Multifamily MBS Property Disclosures (Tier 1, commercial investor benchmark).
# Run from the project root: py std/adapters/us_fanniemae_dus.py
from __future__ import annotations
import os
import sys
from pathlib import Path
import numpy as np
import pandas as pd

STD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STD))
import common as cm  # noqa: E402
from adapters.us_rhfs2024 import empty_records, finish  # noqa: E402

RAW_DIR = Path(os.environ.get("HPM_RAW", r"D:\Housing Data"))
RAW = RAW_DIR / "us_fanniemae_dus" / "raw" / "advanced-search-results-mbs.txt"

USECOLS = [
    "Security Issue Date", "Property ID", "Property Address", "Property Zip Code",
    "Property State", "Property Value ($)", "Property  Value As of Date",
    "Property Year Built", "Property Total Units", "Property Specific Property Type",
    "Property Affordable Housing Type", "Property Units with Income or Rent Restrictions (%)",
    "Property UW EGI ($)", "Property UW NCF ($)", "Property UW Physical Occupancy (%)",
    "Property Preceding Year EGI ($)", "Property Preceding Year NCF ($)",
]


def _to_num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(
        s.astype(str).str.replace(",", "", regex=False).str.replace("$", "", regex=False).str.strip(),
        errors="coerce",
    )


def build():
    df = pd.read_csv(RAW, sep="|", usecols=USECOLS, dtype=str, low_memory=False)
    dropped = {}
    n0 = len(df)
    for col in [
        "Property Value ($)", "Property Total Units", "Property Year Built",
        "Property UW EGI ($)", "Property UW NCF ($)", "Property UW Physical Occupancy (%)",
        "Property Preceding Year EGI ($)", "Property Preceding Year NCF ($)",
        "Property Units with Income or Rent Restrictions (%)",
    ]:
        df[col] = _to_num(df[col])

    mah = df["Property Affordable Housing Type"].fillna("").str.strip()
    mf = df[
        (df["Property Specific Property Type"] == "Multifamily")
        & (mah.isin(["", "Not MAH"]))
        & (df["Property Units with Income or Rent Restrictions (%)"].isna() | (df["Property Units with Income or Rent Restrictions (%)"] == 0))
    ].copy()
    dropped["non_market_rate_multifamily"] = int(n0 - len(mf))

    ok = (
        (mf["Property Value ($)"] > 0)
        & (mf["Property UW EGI ($)"] > 0)
        & (mf["Property UW NCF ($)"] > 0)
        & (mf["Property Total Units"] > 0)
        & (mf["Property Address"].fillna("").str.strip() != "")
    )
    dropped["missing_or_nonpos_val_egi_ncf_units"] = int((~ok).sum())
    mf = mf[ok].copy()

    mf["val_dt"] = pd.to_datetime(mf["Property  Value As of Date"], errors="coerce")
    mf["issue_dt"] = pd.to_datetime(mf["Security Issue Date"], errors="coerce")
    mf["val_year"] = mf["val_dt"].dt.year.fillna(mf["issue_dt"].dt.year).astype("Int64").astype(str)
    mf["zip5"] = mf["Property Zip Code"].fillna("").str.strip().str[:5]
    mf["zip3"] = mf["zip5"].str[:3]
    mf.loc[mf["zip3"].str.len() < 3, "zip3"] = None
    mf["state_clean"] = mf["Property State"].fillna("").str.strip().str.upper()
    mf.loc[mf["state_clean"] == "", "state_clean"] = None
    mf["addr_key"] = (
        mf["Property Address"].fillna("").str.upper()
        .str.replace(r"[^A-Z0-9 ]", "", regex=True)
        .str.replace(r"\s+", " ", regex=True).str.strip()
        + "|" + mf["zip5"]
    )

    n_pre_dedup = len(mf)
    mf = mf.sort_values(["val_dt", "issue_dt"]).drop_duplicates("addr_key", keep="last").reset_index(drop=True)
    dropped["earlier_repeat_loan_on_same_address"] = int(n_pre_dedup - len(mf))

    mf["egi_pu"] = mf["Property UW EGI ($)"] / mf["Property Total Units"]
    mf["val_pu"] = mf["Property Value ($)"] / mf["Property Total Units"]
    mf["ncf_pu"] = mf["Property UW NCF ($)"] / mf["Property Total Units"]

    n = len(mf)
    r_rec = empty_records(n)
    p_rec = empty_records(n)

    for rec, side, concept, val_col in [
        (r_rec, "rent", "landlord_reported", "egi_pu"),
        (p_rec, "price", "appraisal", "val_pu"),
    ]:
        rec["dataset"] = "us_fanniemae_dus"
        rec["obs_id"] = [f"dus_{side[0]}_{i}" for i in range(n)]
        rec["object_id"] = [f"dus_mf_{i}" for i in range(n)]
        rec["side"] = side
        rec["concept"] = concept
        rec["type"] = "flat"
        rec["period"] = mf["val_year"]
        rec["wave"] = mf["val_year"]
        rec["date"] = mf["val_dt"].fillna(mf["issue_dt"])
        rec["currency"] = "USD"
        rec["value_nominal"] = mf[val_col].astype(float)
        rec["year_built"] = mf["Property Year Built"]
        rec["geo_zip3"] = mf["zip3"]
        rec["geo_state"] = mf["state_clean"]
        rec["cluster"] = mf["zip3"].fillna(mf["state_clean"])
        rec["x_log_units"] = np.log(mf["Property Total Units"].astype(float))
        rec["x_occ_uw"] = mf["Property UW Physical Occupancy (%)"]
        rec["x_ncf_pu"] = mf["ncf_pu"]
        rec["flag_regulated"] = False
        rec["flag_social"] = False
        rec["flag_nonstandard_let"] = False
        rec["weight"] = 1.0

    out_df = pd.concat([r_rec, p_rec], ignore_index=True)
    out_path, meta = finish(
        out_df,
        slug="us_fanniemae_dus",
        iso3="USA",
        adapter_version="1.0",
        sources={"raw_txt": str(RAW), "sha256": cm.file_sha256(RAW)},
        dropped=dropped,
        extra_meta={"unique_market_rate_mf_properties": int(n), "states": int(mf["state_clean"].nunique())},
    )
    print(f"Wrote {out_path} ({meta['rows']} rows), validation errors={meta['validation']['errors']}")


if __name__ == "__main__":
    build()
