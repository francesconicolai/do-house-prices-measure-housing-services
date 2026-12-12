# -*- coding: utf-8 -*-
"""
SEC EDGAR Form ABS-EE CMBS Multifamily Institutional Benchmark (327 trusts, 2016-2026).
Estimates gross revenue/unit and NOI/unit elasticities on appraised valuation/unit.

Run from project root: py intl/us_sec_absee_multifamily.py
Output: results/Z_sec_absee_multifamily.csv
"""
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

RAW = r"D:\Housing Data\us_sec_absee\raw\cmbs_mf_properties.parquet"


def main():
    df = pd.read_parquet(RAW)
    mf = df[(df["property_type"] == "MF") & (df["val_sec"] > 0) & (df["rev_sec"] > 0) & (df["units"] > 0)].copy()
    mf["val_year"] = mf["val_sec_date"].astype(str).str.extract(r"(\d{4})")[0].fillna(mf["file_date"].astype(str).str[:4])
    mf["addr_key"] = mf["address"].fillna("").str.upper().str.strip() + "|" + mf["zip"].fillna("").str.strip().str[:5]
    mf = mf.sort_values("file_date", ascending=False).drop_duplicates("addr_key").copy()

    mf["ln_rev_u"] = np.log(mf["rev_sec"] / mf["units"])
    mf["ln_val_u"] = np.log(mf["val_sec"] / mf["units"])
    mf["ln_noi_u"] = np.where(mf["noi_sec"] > 0, np.log(mf["noi_sec"] / mf["units"]), np.nan)
    mf["ln_units"] = np.log(mf["units"])
    mf["zip3"] = mf["zip"].fillna("").str.strip().str[:3]
    mf["cell_st"] = mf["state"].fillna("") + "_" + mf["val_year"].fillna("")
    mf["cell_z3"] = mf["zip3"].fillna("") + "_" + mf["val_year"].fillna("")

    rows = []
    for label, ycol, fecol in [
        ("Gross revenue per unit", "ln_rev_u", "cell_st"),
        ("Gross revenue per unit", "ln_rev_u", "cell_z3"),
        ("NOI per unit", "ln_noi_u", "cell_st"),
        ("NOI per unit", "ln_noi_u", "cell_z3"),
    ]:
        sub = mf.dropna(subset=[ycol, "ln_val_u", "ln_units", fecol]).copy()
        vc = sub[fecol].value_counts()
        sub = sub[sub[fecol].isin(vc[vc >= 2].index)]
        m = smf.ols(f"{ycol} ~ ln_val_u + ln_units + C({fecol})", data=sub).fit(cov_type="HC1")
        rows.append({
            "outcome": label, "fe": "State x Year" if fecol == "cell_st" else "ZIP3 x Year",
            "estimator": "OLS", "beta": round(m.params["ln_val_u"], 4), "se": round(m.bse["ln_val_u"], 4),
            "fs_F": np.nan, "N": int(m.nobs),
        })

    iv_sub = mf[(mf["val_recent"] > 0) & (mf["val_recent"] != mf["val_sec"])].copy()
    iv_sub["ln_val_rec_u"] = np.log(iv_sub["val_recent"] / iv_sub["units"])
    vc = iv_sub["cell_st"].value_counts()
    iv_sub = iv_sub[iv_sub["cell_st"].isin(vc[vc >= 2].index)].copy()
    for col in ["ln_rev_u", "ln_noi_u", "ln_val_u", "ln_val_rec_u", "ln_units"]:
        iv_sub[col + "_dm"] = iv_sub[col] - iv_sub.groupby("cell_st")[col].transform("mean")

    for label, ycol in [("Gross revenue per unit", "ln_rev_u_dm"), ("NOI per unit", "ln_noi_u_dm")]:
        sub = iv_sub.dropna(subset=[ycol, "ln_val_u_dm", "ln_val_rec_u_dm", "ln_units_dm"]).copy()
        fs = smf.ols("ln_val_u_dm ~ ln_val_rec_u_dm + ln_units_dm - 1", data=sub).fit(cov_type="HC1")
        sub["ln_val_hat"] = fs.fittedvalues
        ss = smf.ols(f"{ycol} ~ ln_val_hat + ln_units_dm - 1", data=sub).fit(cov_type="HC1")
        rows.append({
            "outcome": label, "fe": "State x Year", "estimator": "IV (recent valuation)",
            "beta": round(ss.params["ln_val_hat"], 4), "se": round(ss.bse["ln_val_hat"], 4),
            "fs_F": round(float(fs.tvalues["ln_val_rec_u_dm"] ** 2), 1), "N": len(sub),
        })

    out = pd.DataFrame(rows)
    out.to_csv("results/Z_sec_absee_multifamily.csv", index=False)
    print(out.to_string(index=False))


if __name__ == "__main__":
    main()
