# -*- coding: utf-8 -*-
"""
India NSS 76 (2018 rents) + NSS 77 AIDIS (June 2018 structure & homestead land values).
Estimates urban district split-half IV rent elasticities and structure-vs-land horse race.

Run from project root: py intl/in_nss76_77_structure_land.py
Output: results/Z_india_structure_land.csv
"""
import io
import zipfile
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

Z77 = r"D:\Housing Data\in_mospi\raw\nss77_aidis\STATA_DI_77.zip"
Z76 = r"D:\Housing Data\in_mospi\raw\nss76\STATA_DSHH_76.zip"


def read_dta_zip(zpath, member, cols=None):
    with zipfile.ZipFile(zpath) as z:
        with z.open(member) as f:
            return pd.read_stata(io.BytesIO(f.read()), columns=cols, convert_categoricals=False)


def main():
    with zipfile.ZipFile(Z77) as z:
        m05 = [n for n in z.namelist() if "Level - 05" in n][0]
        m06 = [n for n in z.namelist() if "Level - 06" in n][0]
        m07 = [n for n in z.namelist() if "Level - 07" in n][0]

    b51 = read_dta_zip(Z77, m05, ["HHID", "Sector", "State", "State_District", "b5pt1q1", "b5pt1q5", "MLT"])
    b52 = read_dta_zip(Z77, m06, ["HHID", "Sector", "State", "State_District", "b5pt2q1", "b5pt2q5", "MLT"])
    b6 = read_dta_zip(Z77, m07, ["HHID", "Sector", "State", "State_District", "b6q3", "b6q4", "b6q5", "MLT"])

    # Drop <= Rs. 1,000 placeholders (Re. 1 is coded for flats where land is bundled into Block 6)
    struct = b6[b6["b6q3"].astype(str).str.strip().isin(["01", "1"]) & (b6["b6q5"] >= 1000)].groupby(
        ["HHID", "State", "State_District", "Sector"], as_index=False
    ).agg(val_struct=("b6q5", "sum"), area_sqm=("b6q4", "sum"), mlt=("MLT", "first"))

    h_rur = b51[(b51["b5pt1q1"].astype(str).str.strip() == "98") & (b51["b5pt1q5"] >= 1000)][
        ["HHID", "b5pt1q5"]
    ].rename(columns={"b5pt1q5": "val_land"})
    h_urb = b52[(b52["b5pt2q1"].astype(str).str.strip() == "98") & (b52["b5pt2q5"] >= 1000)][
        ["HHID", "b5pt2q5"]
    ].rename(columns={"b5pt2q5": "val_land"})
    land = pd.concat([h_rur, h_urb], ignore_index=True).groupby("HHID", as_index=False)["val_land"].sum()

    hh77 = struct.merge(land, on="HHID", how="left")
    hh77["val_total"] = hh77["val_struct"] + hh77["val_land"].fillna(0.0)
    hh77["State_District"] = hh77["State_District"].astype(str).str.strip().str.zfill(4)
    hh77["State"] = hh77["State"].astype(str).str.strip().str.zfill(2)
    hh77["Sector"] = hh77["Sector"].astype(str).str.strip()

    l07 = read_dta_zip(
        Z76,
        "STATA_DSHH_76/L07_Particulars_of_dwelling.dta",
        ["HHID", "State", "DistrictCode", "Sector", "montly_rent", "total_area", "Multiplier1"],
    )
    l07 = l07[l07["montly_rent"] >= 100].copy()
    l07["State_District"] = l07["DistrictCode"].astype(str).str.strip().str.zfill(4)
    l07["State"] = l07["State"].astype(str).str.strip().str.zfill(2)
    l07["Sector"] = l07["Sector"].astype(str).str.strip()
    l07["annual_rent"] = l07["montly_rent"] * 12.0

    u77 = hh77[hh77["Sector"] == "2"].copy()
    rng = np.random.default_rng(42)
    u77["half"] = rng.integers(0, 2, size=len(u77))
    u76 = l07[l07["Sector"] == "2"].copy()

    g_r = u76.groupby(["State", "State_District"], as_index=False).agg(
        ln_r=("annual_rent", lambda s: np.mean(np.log(s))),
        n_r=("annual_rent", "size"),
    )
    g_p = u77.groupby(["State", "State_District"], as_index=False).agg(
        ln_p=("val_total", lambda s: np.mean(np.log(s))),
        ln_s=("val_struct", lambda s: np.mean(np.log(s))),
        ln_l=("val_land", lambda s: np.mean(np.log(s.dropna())) if s.notna().sum() >= 5 else np.nan),
        n_p=("val_total", "size"),
    )
    g_pA = u77[u77["half"] == 0].groupby("State_District", as_index=False).agg(
        ln_pA=("val_total", lambda s: np.mean(np.log(s))),
        ln_sA=("val_struct", lambda s: np.mean(np.log(s))),
        ln_lA=("val_land", lambda s: np.mean(np.log(s.dropna())) if s.notna().sum() >= 3 else np.nan),
    )
    g_pB = u77[u77["half"] == 1].groupby("State_District", as_index=False).agg(
        ln_pB=("val_total", lambda s: np.mean(np.log(s))),
        ln_sB=("val_struct", lambda s: np.mean(np.log(s))),
        ln_lB=("val_land", lambda s: np.mean(np.log(s.dropna())) if s.notna().sum() >= 3 else np.nan),
    )

    df = g_r.merge(g_p, on=["State", "State_District"]).merge(g_pA, on="State_District").merge(g_pB, on="State_District")
    df = df[(df["n_r"] >= 10) & (df["n_p"] >= 20)].copy()

    rows = []
    for fe_label, fe in [("National", ""), ("State FE", " + C(State)")]:
        for comp, a_col, b_col in [("Total value", "ln_pA", "ln_pB"), ("Structure", "ln_sA", "ln_sB"), ("Homestead land", "ln_lA", "ln_lB")]:
            sub = df.dropna(subset=["ln_r", a_col, b_col]).copy()
            fs = smf.ols(f"{a_col} ~ {b_col}{fe}", data=sub).fit()
            sub["xhat"] = fs.fittedvalues
            ss = smf.ols(f"ln_r ~ xhat{fe}", data=sub).fit(cov_type="HC1")
            rows.append({
                "level": "Urban district", "fe": fe_label, "estimator": "Split-half IV",
                "component": comp, "beta": round(ss.params["xhat"], 4), "se": round(ss.bse["xhat"], 4),
                "fs_t": round(fs.tvalues[b_col], 1), "N": len(sub),
            })

    hr = df.dropna(subset=["ln_r", "ln_s", "ln_l"]).copy()
    for fe_label, fe in [("National", ""), ("State FE", " + C(State)")]:
        m = smf.ols(f"ln_r ~ ln_s + ln_l{fe}", data=hr).fit(cov_type="HC1")
        for comp, col in [("Horse race: Structure", "ln_s"), ("Horse race: Homestead land", "ln_l")]:
            rows.append({
                "level": "Urban district", "fe": fe_label, "estimator": "OLS horse race",
                "component": comp, "beta": round(m.params[col], 4), "se": round(m.bse[col], 4),
                "fs_t": np.nan, "N": len(hr),
            })

    st = u76.groupby("State", as_index=False).agg(ln_r=("annual_rent", lambda s: np.mean(np.log(s)))).merge(
        u77.groupby("State", as_index=False).agg(
            ln_p=("val_total", lambda s: np.mean(np.log(s))),
            ln_s=("val_struct", lambda s: np.mean(np.log(s))),
            ln_l=("val_land", lambda s: np.mean(np.log(s.dropna()))),
        ),
        on="State",
    )
    for comp, col in [("Total value", "ln_p"), ("Structure", "ln_s"), ("Homestead land", "ln_l")]:
        m = smf.ols(f"ln_r ~ {col}", data=st).fit(cov_type="HC1")
        rows.append({
            "level": "Urban state", "fe": "National", "estimator": "OLS",
            "component": comp, "beta": round(m.params[col], 4), "se": round(m.bse[col], 4),
            "fs_t": np.nan, "N": len(st),
        })

    out = pd.DataFrame(rows)
    out.to_csv("results/Z_india_structure_land.csv", index=False)
    print(out.to_string(index=False))


if __name__ == "__main__":
    main()
