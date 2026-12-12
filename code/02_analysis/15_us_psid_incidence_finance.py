# -*- coding: utf-8 -*-
"""
US Household-Level Wealth/Income Incidence and Mortgage-Finance Check (PSID 2017-2023).
Parallels UK WAS/EHS Section 6 buyer-finance checks and Section 7.1 household incidence checks.

Run from project root: py intl/us_psid_incidence_finance.py
Outputs:
  - D:/Housing Data/us_psid/psid_wealth_finance_2017_2023.parquet
  - results/Z_psid_mortgage_finance.csv
  - results/Z_psid_household_incidence.csv
"""
import os
import re
import zipfile
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

RAW_DIR = r"D:\Housing Data\us_psid\raw"
WAVES = [2017, 2019, 2021, 2023]


def parse_do(zpath, do_name):
    txt = zipfile.ZipFile(zpath).read(do_name).decode("latin-1", errors="replace")
    specs = {}
    for m in re.finditer(r"(?:long|int|byte|float|double|str\d+)?\s*(ER\w+)\s+(\d+)\s*-\s*(\d+)", txt):
        specs[m.group(1)] = (int(m.group(2)) - 1, int(m.group(3)))
    labs = {}
    for m in re.finditer(r'label\s+variable\s+(ER\w+)\s+"([^"]+)"', txt):
        labs[m.group(1)] = m.group(2).strip()
    return specs, labs


def find_var(labs, patterns):
    for pat in patterns:
        rx = re.compile(pat, re.I)
        for v, lab in labs.items():
            if rx.search(lab):
                return v
    return None


def read_fwf_cols(zpath, txt_name, col_slices):
    out = {k: [] for k in col_slices}
    with zipfile.ZipFile(zpath) as z:
        with z.open(txt_name) as f:
            for line in f:
                s = line.decode("latin-1")
                for k, (a, b) in col_slices.items():
                    out[k].append(s[a:b].strip())
    return pd.DataFrame(out)


def build_panel():
    # Map (wave, fam_id) -> Reference Person pid from ind2023er.zip
    ind_zip = os.path.join(RAW_DIR, "ind2023er.zip")
    ind_specs, ind_labs = parse_do(ind_zip, "IND2023ER.do")
    ind_cols = {"id68": ind_specs["ER30001"], "pnum": ind_specs["ER30002"]}
    for yr in WAVES:
        yy = str(yr)[2:]
        v_iw = find_var(ind_labs, [rf"^{yr}\s+INTERVIEW\s+NUMBER$"])
        v_rel = find_var(ind_labs, [rf"RELATION\s+TO\s+(HEAD|REFERENCE\s+PERSON)\s+{yy}$"])
        ind_cols[f"iw_{yr}"] = ind_specs[v_iw]
        ind_cols[f"rel_{yr}"] = ind_specs[v_rel]

    ind_df = read_fwf_cols(ind_zip, "IND2023ER.txt", ind_cols)
    ind_df["pid"] = pd.to_numeric(ind_df["id68"], errors="coerce") * 1000 + pd.to_numeric(ind_df["pnum"], errors="coerce")

    rp_maps = {}
    for yr in WAVES:
        iw = pd.to_numeric(ind_df[f"iw_{yr}"], errors="coerce")
        rel = pd.to_numeric(ind_df[f"rel_{yr}"], errors="coerce")
        sub = ind_df[(iw > 0) & (rel == 10)][["pid"]].copy()
        sub["fam_id"] = iw[(iw > 0) & (rel == 10)].astype(int).values
        rp_maps[yr] = sub.drop_duplicates("fam_id").set_index("fam_id")["pid"].to_dict()

    frames = []
    for yr in WAVES:
        zpath = os.path.join(RAW_DIR, f"fam{yr}er.zip")
        specs, labs = parse_do(zpath, f"FAM{yr}ER.do")
        vmap = {
            "fam_id": find_var(labs, [rf"^{yr}\s+FAMILY\s+INTERVIEW\s+\(ID\)\s+NUMBER$"]),
            "state": find_var(labs, [r"^CURRENT\s+STATE$"]),
            "age": find_var(labs, [r"^AGE\s+OF\s+(REFERENCE\s+PERSON|HEAD)$"]),
            "rooms": find_var(labs, [r"ACTUAL\s+#\s+ROOMS$"]),
            "tenure": find_var(labs, [r"A19\s+OWN/RENT\s+OR\s+WHAT$"]),
            "house_val": find_var(labs, [r"A20\s+HOUSE\s+VALUE$"]),
            "rent_val": find_var(labs, [r"A20A1\s+RENTAL\s+VALUE\s+AMOUNT$"]),
            "rent_val_per": find_var(labs, [r"A20A1\s+RENTAL\s+VALUE\s+PER$"]),
            "prop_tax": find_var(labs, [r"A21\s+ANNUAL\s+PROPERTY\s+TAX$"]),
            "insur": find_var(labs, [r"A22\s+ANNUAL\s+OWNR\s+INSURANC"]),
            "has_mort": find_var(labs, [r"A23\s+HAVE\s+MORTGAGE\?"]),
            "mort1_bal": find_var(labs, [r"A24\s+REM\s+PRINCIPAL\s+MOR\s+1$"]),
            "mort2_bal": find_var(labs, [r"A24\s+REM\s+PRINCIPAL\s+MOR\s+2$"]),
            "mort1_pmt": find_var(labs, [r"A25\s+MNTHLY\s+PMTS\s+MOR\s+1$"]),
            "mort1_rate_w": find_var(labs, [r"A25A4\s+CURR\s+INTEREST\s+RATE\s+WHOLE\s+PRCNT\s+#1"]),
            "mort1_rate_d": find_var(labs, [r"A25A4\s+CURR\s+INT\s+RATE\s+DECIMAL\s+FRACTION\s+#1"]),
            "rent_paid": find_var(labs, [r"A31\s+DOLLARS\s+RENT$"]),
            "moved": find_var(labs, [r"A49\s+WTR\s+MOVED"]),
            "fam_inc": find_var(labs, [r"^TOTAL\s+FAMILY\s+INCOME"]),
            "wealth1": find_var(labs, [rf"IMP\s+WEALTH\s+W/O\s+EQUITY\s+\(WEALTH1\)\s+{yr}"]),
            "wealth2": find_var(labs, [rf"IMP\s+WEALTH\s+W/\s+EQUITY\s+\(WEALTH2\)\s+{yr}"]),
            "weight": find_var(labs, [rf"{yr}\s+CORE/IMMIGRANT\s+FAM\s+WEIGHT\s+NUMBER\s+1"]),
        }
        # rent_paid_per immediately follows rent_paid
        if vmap["rent_paid"]:
            keys = list(labs.keys())
            idx = keys.index(vmap["rent_paid"])
            if idx + 1 < len(keys) and "PER" in labs[keys[idx + 1]].upper():
                vmap["rent_paid_per"] = keys[idx + 1]

        col_slices = {k: specs[v] for k, v in vmap.items() if v and v in specs}
        df = read_fwf_cols(zpath, f"FAM{yr}ER.txt", col_slices)
        for k in vmap:
            if k not in df.columns:
                df[k] = np.nan
            df[k] = pd.to_numeric(df[k], errors="coerce")
        df["wave"] = yr
        df["pid"] = df["fam_id"].map(rp_maps[yr])
        frames.append(df)

    p = pd.concat(frames, ignore_index=True)

    # Clean PSID top/missing codes
    p.loc[(p["house_val"] <= 0) | (p["house_val"] >= 9999998), "house_val"] = np.nan
    p.loc[(p["rent_val"] <= 0) | (p["rent_val"] >= 99998), "rent_val"] = np.nan
    p.loc[(p["rent_paid"] <= 0) | (p["rent_paid"] >= 99998), "rent_paid"] = np.nan
    p.loc[(p["rooms"] <= 0) | (p["rooms"] >= 98), "rooms"] = np.nan
    p.loc[(p["age"] <= 0) | (p["age"] >= 999), "age"] = np.nan
    p.loc[(p["prop_tax"] < 0) | (p["prop_tax"] >= 99998), "prop_tax"] = np.nan
    p.loc[(p["insur"] < 0) | (p["insur"] >= 99998), "insur"] = np.nan
    p.loc[(p["mort1_bal"] < 0) | (p["mort1_bal"] >= 9999998), "mort1_bal"] = np.nan
    p.loc[(p["mort2_bal"] < 0) | (p["mort2_bal"] >= 9999998), "mort2_bal"] = np.nan
    rw = p["mort1_rate_w"].where((p["mort1_rate_w"] > 0) & (p["mort1_rate_w"] < 30), np.nan)
    rd = p["mort1_rate_d"].where((p["mort1_rate_d"] >= 0) & (p["mort1_rate_d"] < 998), 0.0)
    # PSID A25A4 decimal fraction is 3 digits (thousandths, e.g., 500 -> 0.500%)
    p["mort1_rate"] = rw + np.where(rd >= 100, rd / 1000.0, rd / 100.0)

    def annualize(val, per):
        mult = np.where(per == 5, 12.0,
               np.where(per == 6, 1.0,
               np.where(per == 3, 52.0,
               np.where(per == 4, 26.0, 12.0))))
        return val * mult

    p["annual_rent_hyp"] = annualize(p["rent_val"], p["rent_val_per"])
    p["annual_rent_paid"] = annualize(p["rent_paid"], p["rent_paid_per"])

    # Mortgage & LTV construction for owners (tenure == 1)
    # has_mort: 1 = Yes, 5 = No
    p["mortgaged"] = np.where(p["has_mort"] == 1, 1.0, np.where(p["has_mort"] == 5, 0.0, np.nan))
    p["outright"] = 1.0 - p["mortgaged"]
    p["tot_mort"] = np.where(
        p["mortgaged"] == 0, 0.0,
        p["mort1_bal"].fillna(0.0) + p["mort2_bal"].fillna(0.0)
    )
    # If mortgaged == 1 but mort1_bal is missing, set tot_mort to NaN
    p.loc[(p["mortgaged"] == 1) & p["mort1_bal"].isna(), "tot_mort"] = np.nan
    p["ltv"] = np.where(p["house_val"] > 0, p["tot_mort"] / p["house_val"], np.nan)
    p.loc[p["ltv"] > 2.0, "ltv"] = np.nan  # trim extreme reporting errors

    p["tax_rate"] = np.where(p["house_val"] > 0, p["prop_tax"] / p["house_val"], np.nan)
    p.loc[p["tax_rate"] > 0.15, "tax_rate"] = np.nan
    p["ins_rate"] = np.where(p["house_val"] > 0, p["insur"] / p["house_val"], np.nan)
    p.loc[p["ins_rate"] > 0.10, "ins_rate"] = np.nan

    out_pq = r"D:\Housing Data\us_psid\psid_wealth_finance_2017_2023.parquet"
    p.to_parquet(out_pq, index=False)
    print(f"Saved {out_pq}: {len(p):,} household-waves")
    return p


def weighted_quantiles(values, weights, q_probs):
    m = np.isfinite(values) & np.isfinite(weights) & (weights > 0)
    v, w = values[m], weights[m]
    order = np.argsort(v)
    v, w = v[order], w[order]
    cdf = np.cumsum(w) / np.sum(w)
    return np.interp(q_probs, cdf, v)


def run_checks(p):
    # =========================================================================
    # PART A: Mortgage-Finance, Carrying Costs, & Buyer-Sorting Gradients
    # =========================================================================
    own = p[
        (p["tenure"] == 1)
        & (p["house_val"] >= 10000)
        & (p["annual_rent_hyp"] >= 1200)
        & (p["annual_rent_hyp"] <= 250000)
        & p["state"].notna() & (p["state"] > 0) & (p["state"] < 98)
    ].sort_values(["pid", "wave"]).copy()

    # Lagged house value IV for non-movers in same dwelling
    own["lag_wave"] = own.groupby("pid")["wave"].shift(1)
    own["lag_val"] = own.groupby("pid")["house_val"].shift(1)
    own["ln_p"] = np.log(own["house_val"])
    own["ln_r"] = np.log(own["annual_rent_hyp"])
    own["ln_yield"] = own["ln_r"] - own["ln_p"]
    own["ln_p_lag"] = np.where((own["wave"] - own["lag_wave"] == 2) & (own["moved"] == 5),
                               np.log(own["lag_val"]), np.nan)
    own["ln_inc"] = np.where(own["fam_inc"] > 0, np.log(own["fam_inc"]), np.nan)
    own["asinh_w1"] = np.arcsinh(own["wealth1"] / 1e5)
    own["asinh_w2"] = np.arcsinh(own["wealth2"] / 1e5)
    own["cell"] = own["state"].astype(int).astype(str) + "_" + own["wave"].astype(int).astype(str)

    # Filter to cells with >= 2 obs
    vc = own["cell"].value_counts()
    own = own[own["cell"].isin(vc[vc >= 2].index)].copy()

    print("\n=== PART A: US PSID Mortgage-Finance, Carrying Cost & Buyer-Sorting Gradients (State x Wave FE) ===")
    fin_rows = []
    outcomes = [
        ("log(Rent) [headline beta]", "ln_r", own),
        ("log(Rent/Price yield)", "ln_yield", own),
        ("Outright owner (no mortgage)", "outright", own),
        ("LTV (all owners)", "ltv", own),
        ("LTV (mortgaged owners only)", "ltv", own[own["mortgaged"] == 1]),
        ("Mortgage interest rate (pp)", "mort1_rate", own[own["mortgaged"] == 1]),
        ("Property tax rate (tax/P, pp)", "tax_rate_pp", own.assign(tax_rate_pp=own["tax_rate"] * 100)),
        ("Insurance rate (ins/P, pp)", "ins_rate_pp", own.assign(ins_rate_pp=own["ins_rate"] * 100)),
        ("log(Family income)", "ln_inc", own),
        ("asinh(Non-housing wealth / $100k)", "asinh_w1", own),
        ("Reference person age (years)", "age", own),
    ]

    for label, ycol, df_use in outcomes:
        sub = df_use.dropna(subset=[ycol, "ln_p", "cell", "pid"]).copy()
        # Demean within cell for fast exact FE
        sub["y_dm"] = sub[ycol] - sub.groupby("cell")[ycol].transform("mean")
        sub["x_dm"] = sub["ln_p"] - sub.groupby("cell")["ln_p"].transform("mean")
        m_ols = smf.ols("y_dm ~ x_dm - 1", data=sub).fit(cov_type="cluster", cov_kwds={"groups": sub["pid"]})

        # Non-mover lag-wave IV
        sub_iv = sub.dropna(subset=["ln_p_lag"]).copy()
        vc_iv = sub_iv["cell"].value_counts()
        sub_iv = sub_iv[sub_iv["cell"].isin(vc_iv[vc_iv >= 2].index)].copy()
        sub_iv["y_dm"] = sub_iv[ycol] - sub_iv.groupby("cell")[ycol].transform("mean")
        sub_iv["x_dm"] = sub_iv["ln_p"] - sub_iv.groupby("cell")["ln_p"].transform("mean")
        sub_iv["z_dm"] = sub_iv["ln_p_lag"] - sub_iv.groupby("cell")["ln_p_lag"].transform("mean")
        fs = smf.ols("x_dm ~ z_dm - 1", data=sub_iv).fit(cov_type="cluster", cov_kwds={"groups": sub_iv["pid"]})
        sub_iv["x_hat"] = fs.fittedvalues
        iv = smf.ols("y_dm ~ x_hat - 1", data=sub_iv).fit(cov_type="cluster", cov_kwds={"groups": sub_iv["pid"]})

        mean_y = sub[ycol].mean()
        print(f"  {label:35s}: mean={mean_y:7.3f} | OLS={m_ols.params['x_dm']:7.4f} ({m_ols.bse['x_dm']:.4f}) | IV={iv.params['x_hat']:7.4f} ({iv.bse['x_hat']:.4f}), N_iv={len(sub_iv):5d}")
        fin_rows.append({
            "outcome": label, "mean": round(mean_y, 4),
            "ols_coef": round(m_ols.params["x_dm"], 4), "ols_se": round(m_ols.bse["x_dm"], 4), "ols_N": len(sub),
            "iv_coef": round(iv.params["x_hat"], 4), "iv_se": round(iv.bse["x_hat"], 4), "iv_N": len(sub_iv),
        })

    # Horse race: Does controlling for mortgage finance, carrying costs, income, wealth, and age change beta?
    ctrl_cols = ["rooms", "outright", "ltv", "tax_rate", "ins_rate", "ln_inc", "asinh_w1", "age"]
    hr = own.dropna(subset=["ln_r", "ln_p", "ln_p_lag"] + ctrl_cols).copy()
    vc_hr = hr["cell"].value_counts()
    hr = hr[hr["cell"].isin(vc_hr[vc_hr >= 2].index)].copy()
    for c in ["ln_r", "ln_p", "ln_p_lag"] + ctrl_cols:
        hr[c + "_dm"] = hr[c] - hr.groupby("cell")[c].transform("mean")

    # Baseline IV on exact same common sample
    fs0 = smf.ols("ln_p_dm ~ ln_p_lag_dm + rooms_dm - 1", data=hr).fit(cov_type="cluster", cov_kwds={"groups": hr["pid"]})
    hr["xhat0"] = fs0.fittedvalues
    iv0 = smf.ols("ln_r_dm ~ xhat0 + rooms_dm - 1", data=hr).fit(cov_type="cluster", cov_kwds={"groups": hr["pid"]})

    # Full controls IV (finance + carrying costs + income + wealth + age)
    rhs_ctrl = " + ".join(c + "_dm" for c in ctrl_cols)
    fs1 = smf.ols(f"ln_p_dm ~ ln_p_lag_dm + {rhs_ctrl} - 1", data=hr).fit(cov_type="cluster", cov_kwds={"groups": hr["pid"]})
    hr["xhat1"] = fs1.fittedvalues
    iv1 = smf.ols(f"ln_r_dm ~ xhat1 + {rhs_ctrl} - 1", data=hr).fit(cov_type="cluster", cov_kwds={"groups": hr["pid"]})

    print(f"\n  Common-sample IV (rooms only, N={len(hr)}): beta={iv0.params['xhat0']:.4f} (SE={iv0.bse['xhat0']:.4f})")
    print(f"  Common-sample IV (+LTV, outright, tax/ins rates, income, non-housing wealth, age): beta={iv1.params['xhat1']:.4f} (SE={iv1.bse['xhat1']:.4f})")
    fin_rows.append({"outcome": "Common-sample IV: rooms only", "mean": np.nan, "ols_coef": np.nan, "ols_se": np.nan, "ols_N": len(hr),
                     "iv_coef": round(iv0.params["xhat0"], 4), "iv_se": round(iv0.bse["xhat0"], 4), "iv_N": len(hr)})
    fin_rows.append({"outcome": "Common-sample IV: +finance, tax/ins, inc, wealth, age", "mean": np.nan, "ols_coef": np.nan, "ols_se": np.nan, "ols_N": len(hr),
                     "iv_coef": round(iv1.params["xhat1"], 4), "iv_se": round(iv1.bse["xhat1"], 4), "iv_N": len(hr)})
    pd.DataFrame(fin_rows).to_csv("results/Z_psid_mortgage_finance.csv", index=False)

    # =========================================================================
    # PART B: US Household Housing-Consumption Incidence by Income & Wealth Deciles
    # =========================================================================
    # Build hedonic market-rent benchmark from PSID renters (paid rent ~ State x Wave + Rooms)
    rent_df = p[
        (p["tenure"] == 5)
        & (p["annual_rent_paid"] >= 1200)
        & (p["annual_rent_paid"] <= 200000)
        & p["rooms"].notna()
        & p["state"].notna() & (p["state"] > 0) & (p["state"] < 98)
    ].copy()
    rent_df["ln_rp"] = np.log(rent_df["annual_rent_paid"])
    rent_df["rooms_cap"] = rent_df["rooms"].clip(1, 10).astype(int)
    rent_df["state_str"] = rent_df["state"].astype(int).astype(str)
    rent_df["wave_str"] = rent_df["wave"].astype(int).astype(str)
    hed_fit = smf.ols("ln_rp ~ C(rooms_cap) + C(state_str) + C(wave_str)", data=rent_df).fit()

    inc_df = own[own["weight"] > 0].copy()
    inc_df["rooms_cap"] = inc_df["rooms"].fillna(own["rooms"].median()).clip(1, 10).astype(int)
    inc_df["state_str"] = inc_df["state"].astype(int).astype(str)
    inc_df["wave_str"] = inc_df["wave"].astype(int).astype(str)
    valid_st = set(rent_df["state_str"].unique())
    inc_df = inc_df[inc_df["state_str"].isin(valid_st)].copy()
    inc_df["hed_rent"] = np.exp(hed_fit.predict(inc_df))

    # Normalize all three service flows to the same weighted aggregate total per wave (so shares are directly comparable!)
    for col in ["house_val", "annual_rent_hyp", "hed_rent"]:
        inc_df[f"norm_{col}"] = inc_df[col] / inc_df.groupby("wave").apply(
            lambda g: np.average(g[col], weights=g["weight"])
        ).reindex(inc_df["wave"]).values

    inc_rows = []
    print("\n=== PART B: US Owner-Occupier Housing Consumption Incidence (PSID 2017-2023, Survey-Weighted) ===")
    for rank_label, rank_col in [("Income decile (fam_inc)", "fam_inc"), ("Net worth decile (WEALTH2)", "wealth2")]:
        sub = inc_df.dropna(subset=[rank_col, "weight", "norm_house_val", "norm_annual_rent_hyp", "norm_hed_rent"]).copy()
        # Assign weighted deciles within each wave
        dec_list = []
        for wv, g in sub.groupby("wave"):
            edges = weighted_quantiles(g[rank_col].values, g["weight"].values, np.linspace(0, 1, 11))
            edges[0] -= 1.0; edges[-1] += 1.0
            d = np.digitize(g[rank_col].values, edges[1:-1]) + 1
            dec_list.append(pd.Series(d, index=g.index))
        sub["decile"] = pd.concat(dec_list)

        tot_val = np.sum(sub["norm_house_val"] * sub["weight"])
        tot_re  = np.sum(sub["norm_annual_rent_hyp"] * sub["weight"])
        tot_hed = np.sum(sub["norm_hed_rent"] * sub["weight"])

        print(f"\n--- Ranked by {rank_label} (N={len(sub):,} owner-waves) ---")
        print(f"  {'Decile':>6s} | {'Val-prop %':>10s} | {'Owner RE %':>10s} | {'Hedonic %':>10s} | {'RE vs Val':>10s} | {'Hed vs Val':>10s}")
        d_shares = {}
        for dec in range(1, 11):
            g = sub[sub["decile"] == dec]
            s_val = 100.0 * np.sum(g["norm_house_val"] * g["weight"]) / tot_val
            s_re  = 100.0 * np.sum(g["norm_annual_rent_hyp"] * g["weight"]) / tot_re
            s_hed = 100.0 * np.sum(g["norm_hed_rent"] * g["weight"]) / tot_hed
            d_shares[dec] = (s_val, s_re, s_hed)
            if dec in (1, 2, 5, 9, 10):
                print(f"  D{dec:02d}    | {s_val:9.2f}% | {s_re:9.2f}% | {s_hed:9.2f}% | {s_re-s_val:+9.2f}pp | {s_hed-s_val:+9.2f}pp")
            inc_rows.append({
                "ranking": rank_label, "decile": dec, "N": len(g),
                "share_value_prop_pct": round(s_val, 3),
                "share_owner_re_pct": round(s_re, 3),
                "share_hedonic_pct": round(s_hed, 3),
                "diff_re_minus_val_pp": round(s_re - s_val, 3),
                "diff_hed_minus_val_pp": round(s_hed - s_val, 3),
            })
        r_val = d_shares[10][0] / d_shares[1][0]
        r_re  = d_shares[10][1] / d_shares[1][1]
        r_hed = d_shares[10][2] / d_shares[1][2]
        print(f"  D10/D1 ratio: Value-prop = {r_val:.2f} | Owner RE (A20A1) = {r_re:.2f} | Hedonic Market Rent = {r_hed:.2f}")

    pd.DataFrame(inc_rows).to_csv("results/Z_psid_household_incidence.csv", index=False)
    print("\nWrote results/Z_psid_mortgage_finance.csv and results/Z_psid_household_incidence.csv")


if __name__ == "__main__":
    panel = build_panel()
    run_checks(panel)
