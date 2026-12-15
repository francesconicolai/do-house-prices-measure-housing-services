"""Upstream script 25: US FHFA ZIP-code land-share heterogeneity check on NYC apartments.

Links FHFA Cross-Section ZIP Codes land shares (Land-Prices_2024_20_June.xlsx) to
same-apartment NYC rental listings and DOF sales (us_nyc_firstmover.parquet) to test
whether the within-neighborhood rent-to-value elasticity falls in higher-land-share ZIPs.

Output:
  - replication_package/out/upstream/us_fhfa_landshare_nyc.csv
"""
from __future__ import annotations

import os
from pathlib import Path
import numpy as np
import pandas as pd
import pyfixest as pf

RAW_DIR = Path(os.environ.get("HPM_RAW", r"D:\Housing Data"))
STD_DIR = Path(os.environ.get("HPM_STD", r"D:\Housing Analysis\STD_20261114\records"))
FHFA_XLSX = RAW_DIR / "us_fhfa_land_prices" / "raw" / "Land-Prices_2024_20_June.xlsx"
NYC_PARQUET = STD_DIR / "us_nyc_firstmover.parquet"
OUT_CSV = Path(__file__).resolve().parents[2] / "out" / "upstream" / "us_fhfa_landshare_nyc.csv"


def main() -> None:
    fhfa = pd.read_excel(FHFA_XLSX, sheet_name="Cross-Section ZIP Codes", header=1)
    fhfa["zip5"] = fhfa["ZIP Code"].astype(str).str.replace(".0", "", regex=False).str.zfill(5)
    fhfa["land_share"] = pd.to_numeric(fhfa["Land Share of Property Value"], errors="coerce")
    fhfa = fhfa[["zip5", "land_share"]].dropna().drop_duplicates("zip5")

    nyc = pd.read_parquet(NYC_PARQUET)
    r = nyc[(nyc["side"] == "rent") & (nyc["value_nominal"] > 0)].copy()
    p = nyc[(nyc["side"] == "price") & (nyc["value_nominal"] > 0)].copy()
    r["lr"] = np.log(r["value_nominal"].astype(float))
    p["lp"] = np.log(p["value_nominal"].astype(float))
    r = r.sort_values("date").drop_duplicates("object_id", keep="last")
    p = p.sort_values("date").drop_duplicates("object_id", keep="last")

    m = r[["object_id", "lr", "geo_zip", "geo_nta", "type"]].merge(
        p[["object_id", "lp"]], on="object_id", how="inner"
    )
    m["zip5"] = m["geo_zip"].astype(str).str.replace(".0", "", regex=False).str.strip().str.zfill(5)
    m = m.merge(fhfa, on="zip5", how="inner")
    m = m.dropna(subset=["lr", "lp", "geo_nta", "type", "land_share"]).copy()
    m["cell"] = m["geo_nta"].astype(str) + "_" + m["type"].astype(str)
    m["ls_std"] = (m["land_share"] - m["land_share"].mean()) / m["land_share"].std()

    rows = []
    res_int = pf.feols("lr ~ lp + lp:ls_std | cell", data=m, vcov={"CRV1": "zip5"})
    rows.append({
        "spec": "interaction_std_landshare",
        "mean_land_share": float(m["land_share"].mean()),
        "beta": float(res_int.coef().iloc[1]),
        "se": float(res_int.se().iloc[1]),
        "p_value": float(res_int.pvalue().iloc[1]),
        "N": int(res_int._N),
        "n_zips": int(m["zip5"].nunique()),
    })

    m["ls_tercile"] = pd.qcut(m["land_share"], 3, labels=["T1_low_land_share", "T2_mid_land_share", "T3_high_land_share"])
    for q in ["T1_low_land_share", "T2_mid_land_share", "T3_high_land_share"]:
        sub = m[m["ls_tercile"] == q]
        rq = pf.feols("lr ~ lp | cell", data=sub, vcov={"CRV1": "zip5"})
        rows.append({
            "spec": q,
            "mean_land_share": float(sub["land_share"].mean()),
            "beta": float(rq.coef().iloc[0]),
            "se": float(rq.se().iloc[0]),
            "p_value": float(rq.pvalue().iloc[0]),
            "N": int(rq._N),
            "n_zips": int(sub["zip5"].nunique()),
        })

    out = pd.DataFrame(rows)
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT_CSV, index=False)
    print(f"Wrote {OUT_CSV}")
    print(out.to_string(index=False))


if __name__ == "__main__":
    main()
