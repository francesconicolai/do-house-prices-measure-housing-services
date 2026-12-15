"""Upstream script 24: Fannie Mae DUS Disclose multifamily investor-market benchmark.

Reads D:/Housing Data/us_fanniemae_dus/raw/advanced-search-results-mbs.txt
(Fannie Mae DUS Disclose historical MBS export, 2001-2026) and estimates:
  1. Within ZIP3 x Year OLS elasticities of UW NCF/unit and UW EGI/unit on Value/unit
     (strict market-rate multifamily, latest loan per building address).
  2. Within ZIP3 x Year OLS elasticities of Realized Preceding-Year NCF/unit and EGI/unit
     on Value/unit.
  3. Same-building repeat-loan both-way IV (gap >= 365 days across distinct valuation dates
     on the same normalized street address + ZIP5), with ZIP3-clustered SEs and 500-draw
     ZIP3 cluster Bayesian bootstrap for the product beta_f * beta_r.
  4. Realized Preceding-Year NCF/unit and EGI/unit with repeat-loan valuation IV.

Outputs:
  - replication_package/out/upstream/fanniemae_dus_multifamily.csv
"""
from __future__ import annotations

import os
from pathlib import Path
import numpy as np
import pandas as pd
import pyfixest as pf

RAW_DIR = Path(os.environ.get("HPM_RAW", r"D:\Housing Data"))
RAW_FILE = RAW_DIR / "us_fanniemae_dus" / "raw" / "advanced-search-results-mbs.txt"
OUT_CSV = Path(__file__).resolve().parents[2] / "out" / "upstream" / "fanniemae_dus_multifamily.csv"

USECOLS = [
    "Security Issue Date", "Loan Number", "Property ID", "Property Address",
    "Property Zip Code", "Property State", "Property Value ($)",
    "Property  Value As of Date", "Property Total Units",
    "Property Specific Property Type", "Property Affordable Housing Type",
    "Property Units with Income or Rent Restrictions (%)",
    "Property UW EGI ($)", "Property UW NCF ($)",
    "Property Preceding Year EGI ($)", "Property Preceding Year NCF ($)",
    "Property 2nd Preceding Year EGI ($)", "Property 2nd Preceding Year NCF ($)",
]


def to_num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(
        s.astype(str).str.replace(",", "", regex=False).str.replace("$", "", regex=False).str.strip(),
        errors="coerce",
    )


def trim199(d: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    m = pd.Series(True, index=d.index)
    for c in cols:
        lo, hi = d[c].quantile([0.01, 0.99])
        m &= (d[c] >= lo) & (d[c] <= hi)
    return d[m].copy()


def clean_fe(d: pd.DataFrame, fe_cols: list[str], cluster_col: str) -> pd.DataFrame:
    d = d.dropna(subset=fe_cols + [cluster_col]).copy()
    for _ in range(10):
        n0 = len(d)
        for c in fe_cols:
            cnt = d[c].value_counts()
            d = d[d[c].isin(cnt[cnt >= 2].index)]
        if len(d) == n0:
            break
    return d.reset_index(drop=True)


def residualize_two_way(y: np.ndarray, g1: np.ndarray, g2: np.ndarray, w: np.ndarray) -> np.ndarray:
    """Alternating projections to demean y by (g1, g2) with weights w."""
    r = y.astype(float).copy()
    n1 = int(g1.max()) + 1
    n2 = int(g2.max()) + 1
    w1 = np.bincount(g1, weights=w, minlength=n1)
    w2 = np.bincount(g2, weights=w, minlength=n2)
    for _ in range(25):
        m1 = np.bincount(g1, weights=w * r, minlength=n1) / np.where(w1 > 0, w1, 1.0)
        r -= m1[g1]
        m2 = np.bincount(g2, weights=w * r, minlength=n2) / np.where(w2 > 0, w2, 1.0)
        r -= m2[g2]
    return r


def bootstrap_bothway_iv(
    df: pd.DataFrame,
    y_col: str,
    y_iv_col: str,
    p_col: str,
    p_iv_col: str,
    fe1: str,
    fe2: str,
    cl_col: str,
    n_boot: int = 500,
    seed: int = 20261215,
) -> dict:
    """Point estimates (pyfixest CRV1) + 500-draw cluster Bayesian bootstrap for product."""
    mf = pf.feols(f"{y_col} ~ 1 | {fe1} + {fe2} | {p_col} ~ {p_iv_col}", data=df, vcov={"CRV1": cl_col})
    mr = pf.feols(f"{p_col} ~ 1 | {fe1} + {fe2} | {y_col} ~ {y_iv_col}", data=df, vcov={"CRV1": cl_col})
    bf, sf = float(mf.coef().iloc[0]), float(mf.se().iloc[0])
    br, sr = float(mr.coef().iloc[0]), float(mr.se().iloc[0])
    prod = bf * br

    # Cluster Bayesian bootstrap with Exponential(1) weights
    g1 = pd.Categorical(df[fe1]).codes
    g2 = pd.Categorical(df[fe2]).codes
    cl = pd.Categorical(df[cl_col]).codes
    n_cl = int(cl.max()) + 1
    y = df[y_col].to_numpy(float)
    y_iv = df[y_iv_col].to_numpy(float)
    p = df[p_col].to_numpy(float)
    p_iv = df[p_iv_col].to_numpy(float)

    rng = np.random.default_rng(seed)
    prods = np.empty(n_boot, dtype=float)
    for b in range(n_boot):
        w = rng.exponential(1.0, size=n_cl)[cl]
        ry = residualize_two_way(y, g1, g2, w)
        ry_iv = residualize_two_way(y_iv, g1, g2, w)
        rp = residualize_two_way(p, g1, g2, w)
        rp_iv = residualize_two_way(p_iv, g1, g2, w)
        bf_b = np.sum(w * rp_iv * ry) / np.sum(w * rp_iv * rp)
        br_b = np.sum(w * ry_iv * rp) / np.sum(w * ry_iv * ry)
        prods[b] = bf_b * br_b

    return {
        "beta_f": bf,
        "beta_f_se": sf,
        "beta_r": br,
        "beta_r_se": sr,
        "product": prod,
        "product_se": float(np.std(prods, ddof=1)),
        "product_lo": float(np.quantile(prods, 0.025)),
        "product_hi": float(np.quantile(prods, 0.975)),
        "N": int(mf._N),
        "clusters": int(df[cl_col].nunique()),
    }


def main() -> None:
    df = pd.read_csv(RAW_FILE, sep="|", usecols=USECOLS, dtype=str, low_memory=False)
    for c in [
        "Property Value ($)", "Property Total Units", "Property UW EGI ($)", "Property UW NCF ($)",
        "Property Preceding Year EGI ($)", "Property Preceding Year NCF ($)",
        "Property 2nd Preceding Year EGI ($)", "Property 2nd Preceding Year NCF ($)",
        "Property Units with Income or Rent Restrictions (%)",
    ]:
        df[c] = to_num(df[c])

    df["val_dt"] = pd.to_datetime(df["Property  Value As of Date"], errors="coerce")
    df["issue_dt"] = pd.to_datetime(df["Security Issue Date"], errors="coerce")
    df["val_yr"] = df["val_dt"].dt.year.fillna(df["issue_dt"].dt.year)
    df["zip5"] = df["Property Zip Code"].fillna("").str.strip().str[:5]
    df["zip3"] = df["zip5"].str[:3]
    df["addr_key"] = (
        df["Property Address"].fillna("").str.upper()
        .str.replace(r"[^A-Z0-9 ]", "", regex=True)
        .str.replace(r"\s+", " ", regex=True).str.strip()
        + "|" + df["zip5"]
    )

    mah = df["Property Affordable Housing Type"].fillna("").str.strip()
    strict = df[
        (df["Property Specific Property Type"] == "Multifamily")
        & (mah.isin(["", "Not MAH"]))
        & (df["Property Units with Income or Rent Restrictions (%)"].isna() | (df["Property Units with Income or Rent Restrictions (%)"] == 0))
        & (df["Property Value ($)"] > 0)
        & (df["Property UW NCF ($)"] > 0)
        & (df["Property UW EGI ($)"] > 0)
        & (df["Property Total Units"] > 0)
        & (df["zip3"].str.len() == 3)
        & df["val_yr"].notna()
        & (df["Property Address"].fillna("").str.strip() != "")
    ].copy()

    strict["lp"] = np.log(strict["Property Value ($)"] / strict["Property Total Units"])
    strict["lncf"] = np.log(strict["Property UW NCF ($)"] / strict["Property Total Units"])
    strict["legi"] = np.log(strict["Property UW EGI ($)"] / strict["Property Total Units"])
    strict["lncf_r1"] = np.where(strict["Property Preceding Year NCF ($)"] > 0, np.log(strict["Property Preceding Year NCF ($)"] / strict["Property Total Units"]), np.nan)
    strict["legi_r1"] = np.where(strict["Property Preceding Year EGI ($)"] > 0, np.log(strict["Property Preceding Year EGI ($)"] / strict["Property Total Units"]), np.nan)
    strict["lncf_r2"] = np.where(strict["Property 2nd Preceding Year NCF ($)"] > 0, np.log(strict["Property 2nd Preceding Year NCF ($)"] / strict["Property Total Units"]), np.nan)
    strict["legi_r2"] = np.where(strict["Property 2nd Preceding Year EGI ($)"] > 0, np.log(strict["Property 2nd Preceding Year EGI ($)"] / strict["Property Total Units"]), np.nan)
    strict["cell"] = strict["zip3"] + "_" + strict["val_yr"].astype(int).astype(str)

    rows = []

    # 1. Cross-section OLS (UW NCF and UW EGI)
    cs = strict.sort_values(["val_dt", "issue_dt"]).drop_duplicates("addr_key", keep="last").copy()
    cs = clean_fe(trim199(cs, ["lp", "lncf", "legi"]), ["cell"], "zip3")
    for spec, y in [("uw_ncf_ols", "lncf"), ("uw_egi_ols", "legi")]:
        m = pf.feols(f"{y} ~ lp | cell", data=cs, vcov={"CRV1": "zip3"})
        rows.append({
            "spec": spec,
            "beta_f": float(m.coef().iloc[0]),
            "beta_f_se": float(m.se().iloc[0]),
            "beta_r": np.nan, "beta_r_se": np.nan,
            "product": np.nan, "product_se": np.nan, "product_lo": np.nan, "product_hi": np.nan,
            "N": int(m._N), "clusters": int(cs["zip3"].nunique()),
            "years": f"{int(cs['val_yr'].min())}-{int(cs['val_yr'].max())}",
        })

    # 2. Cross-section OLS (Realized preceding-year NCF and EGI)
    rl = strict.dropna(subset=["lncf_r1", "legi_r1"]).sort_values(["val_dt", "issue_dt"]).drop_duplicates("addr_key", keep="last").copy()
    rl = clean_fe(trim199(rl, ["lp", "lncf_r1", "legi_r1"]), ["cell"], "zip3")
    for spec, y in [("realized_ncf_ols", "lncf_r1"), ("realized_egi_ols", "legi_r1")]:
        m = pf.feols(f"{y} ~ lp | cell", data=rl, vcov={"CRV1": "zip3"})
        rows.append({
            "spec": spec,
            "beta_f": float(m.coef().iloc[0]),
            "beta_f_se": float(m.se().iloc[0]),
            "beta_r": np.nan, "beta_r_se": np.nan,
            "product": np.nan, "product_se": np.nan, "product_lo": np.nan, "product_hi": np.nan,
            "N": int(m._N), "clusters": int(rl["zip3"].nunique()),
            "years": f"{int(rl['val_yr'].min())}-{int(rl['val_yr'].max())}",
        })

    # 3. Repeat-loan same-building both-way IV (gap >= 365 days)
    rep = strict[strict["val_dt"].notna()].sort_values(["addr_key", "val_dt"]).drop_duplicates(["addr_key", "val_dt"], keep="last")
    cnt = rep.groupby("addr_key").size()
    rep2 = rep[rep["addr_key"].isin(cnt[cnt >= 2].index)]
    first = rep2.groupby("addr_key").first().reset_index()
    last = rep2.groupby("addr_key").last().reset_index()
    pairs = last.merge(first[["addr_key", "val_dt", "val_yr", "lp", "lncf", "legi"]], on="addr_key", suffixes=("", "_prev"))
    pairs["gap_days"] = (pairs["val_dt"] - pairs["val_dt_prev"]).dt.days
    pairs = pairs[pairs["gap_days"] >= 365].copy()
    pairs["iv_yr"] = pairs["val_yr_prev"].astype(int).astype(str)
    pairs = clean_fe(trim199(pairs, ["lp", "lp_prev", "lncf", "lncf_prev", "legi", "legi_prev"]), ["cell", "iv_yr"], "zip3")

    for spec, y, y_iv in [("uw_ncf_repeat_iv", "lncf", "lncf_prev"), ("uw_egi_repeat_iv", "legi", "legi_prev")]:
        res = bootstrap_bothway_iv(pairs, y, y_iv, "lp", "lp_prev", "cell", "iv_yr", "zip3")
        res["spec"] = spec
        res["years"] = f"{int(pairs['val_yr'].min())}-{int(pairs['val_yr'].max())}"
        rows.append(res)

    # 4. Realized preceding-year NCF/EGI + repeat-loan price IV & 2nd-preceding-year income IV
    rp = pairs.dropna(subset=["lncf_r1", "lncf_r2", "legi_r1", "legi_r2"]).copy()
    rp = clean_fe(trim199(rp, ["lncf_r1", "lncf_r2", "legi_r1", "legi_r2"]), ["cell", "iv_yr"], "zip3")
    for spec, y, y_iv in [("realized_ncf_repeat_iv", "lncf_r1", "lncf_r2"), ("realized_egi_repeat_iv", "legi_r1", "legi_r2")]:
        res = bootstrap_bothway_iv(rp, y, y_iv, "lp", "lp_prev", "cell", "iv_yr", "zip3")
        res["spec"] = spec
        res["years"] = f"{int(rp['val_yr'].min())}-{int(rp['val_yr'].max())}"
        rows.append(res)

    out = pd.DataFrame(rows)[[
        "spec", "beta_f", "beta_f_se", "beta_r", "beta_r_se",
        "product", "product_se", "product_lo", "product_hi", "N", "clusters", "years"
    ]]
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT_CSV, index=False)
    print(f"Wrote {OUT_CSV}")
    print(out.to_string(index=False))


if __name__ == "__main__":
    main()
