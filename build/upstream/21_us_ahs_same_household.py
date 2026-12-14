"""Same household, same home, both tenures: AHS units rented in one wave and owned in the next by the SAME household.

Question. Does the rent-value elasticity hold within a household that both rented and owned the same dwelling?
If the gap between rent and value reflects sorting (owners and tenants are different people with different
valuations), a household observed in both tenures should show an elasticity near one. If it reflects value that
only ownership delivers, the same-household elasticity should be close to the different-household one.

Sample. Consecutive AHS waves of one unit (same panel frame, 1985-2013 or 2015-2023): renter-occupied in wave r
(contract rent, unsubsidised, not allocated, not topcoded), owner-occupied in the next wave v (owner value, not
allocated, not topcoded), same structure category. Filters as in 02_panel_beta.py.
Household classification of the r -> v transition:
  same_strict: move-in year (HHMOVE) observed in both waves and equal, and SAMEHH = 1 where SAMEHH exists (old frame);
  same_loose : old frame SAMEHH = 1 regardless of HHMOVE, or new frame equal HHMOVE;
  different  : SAMEHH in (2, 4, 5), or HHMOVE observed in both waves and different.
y = ln(12 x monthly contract rent) in wave r; x = ln(owner value) in wave v.
Instruments: z = ln owner value in another owner wave of the unit (nearest to v), demeaned by geo x year;
z_dhh = the same from a wave with a different household spell.
FE: geo x year_r x year_v. Controls as in 02 plus years in residence at the rent wave (bins).
SE clustered by unit; Bayesian bootstrap (exponential weights by geo cluster, 299 draws) for the
same-minus-different difference in the IV and OLS slopes.
"""
import numpy as np, pandas as pd, pyfixest as pf, warnings
warnings.filterwarnings("ignore")
import os
from pathlib import Path
D = str(Path(os.environ.get("HPM_BUILT", "D:/Housing Analysis/HOUSING_YIELDS_20261104/data")) / "us_ahs") + "/"
R_OUT = str(Path(__file__).resolve().parents[2] / "out" / "upstream") + "/"
df = pd.read_parquet(D + "ahs_long.parquet")


def num(s):
    return pd.to_numeric(s, errors="coerce")


old = df.FRAME == "1985-2013"
d = pd.DataFrame({"CONTROL": df.CONTROL, "YEAR": num(df.YEAR), "FRAME": df.FRAME})
d["unit"] = d.FRAME.str[:4] + "_" + d.CONTROL
d["tenure"] = df.TENURE
d["occ"] = np.where(old, df.ISTATUS, df.INTSTATUS) == "1"
d["rent_m"] = num(df.RENT)
d["value"] = np.where(old, num(df.VALUE), num(df.MARKETVAL))
smsa = df.SMSA.fillna("")
generic_old = smsa.isin(["", "9999", "-6", "-9"]) | smsa.str.startswith("999")
geo_old = np.where(generic_old, "R" + df.REGION.fillna("") + "_" + smsa + "_M" + df.METRO3.fillna(df.METRO).fillna(""), "S" + smsa)
cbsa = df.OMB13CBSA.fillna("")
geo_new = np.where(cbsa.isin(["99998", "99999", ""]), "D" + df.DIVISION.fillna("") + "_" + cbsa, "C" + cbsa)
d["geo"] = np.where(old, geo_old, geo_new)
nun = num(df.NUNITS)
bins = [0, 1, 2, 4, 9, 19, 49, 1e9]
labs = ["1", "2", "3-4", "5-9", "10-19", "20-49", "50+"]
nun_cat = pd.cut(nun, bins=bins, labels=labs).astype(str)
bldmap = {"02": "1", "03": "1", "04": "2", "05": "3-4", "06": "5-9", "07": "10-19", "08": "20-49", "09": "50+"}
d["units_cat"] = np.where(old, nun_cat, df.BLD.map(bldmap).fillna("nan"))
d["ok_type"] = np.where(old, df.TYPE == "01", df.BLD.isin(list(bldmap))) & (d.units_cat != "nan")
d["sf"] = d.units_cat == "1"
d["rooms"] = np.where(old, num(df.ROOMS), num(df.TOTROOMS))
d["bedrms"] = np.where(old, num(df.BEDRMS), num(df.BEDROOMS))
baths_old = num(df.BATHS) + 0.5 * num(df.HALFB).clip(lower=0).fillna(0)
d["baths_c"] = np.where(old, "o" + baths_old.clip(upper=4).astype(str), "n" + df.BATHROOMS.fillna(""))
regime = np.where(d.YEAR <= 1995, "a", np.where(old, "b", "c"))
d["built_c"] = pd.Series(regime, index=df.index) + df.BUILT.fillna(df.YRBUILT).fillna("")
usf = num(df.UNITSF)
usf = usf.where((usf > 100) & (usf < 9990))
d["lnsf0"] = np.log(usf).fillna(0)
d["sf_miss"] = usf.isna().astype(int)
d["usize_c"] = np.where(old, "o", "n" + df.UNITSIZE.fillna(""))
d["condo"] = (df.CONDO == "1").astype(int)
sub_old = (df.SUBRNT == "1") | (df.PROJ == "1") | (df.RCNTRL == "1")
sub_new = df.HUDSUB.isin(["1", "2"]) | df.RENTSUB.isin(["1", "2", "3", "4", "5", "6", "7"]) | (df.RENTCNTRL == "1")
d["subsidised"] = np.where(old, sub_old, sub_new)
d["rent_alloc"] = df.JRENT.isin(["1", "2"])
d["val_alloc"] = np.where(old, df.JVALU.isin(["1", "2"]), df.JMARKETVAL.isin(["1", "2"]))
d["hhm_alloc"] = df.JHHMOVE.isin(["1", "2"]) if "JHHMOVE" in df else False
d["samehh"] = df.SAMEHH
d["hhmove"] = num(df.HHMOVE).where(lambda s: s > 1800)
d.loc[d.hhm_alloc.astype(bool), "hhmove"] = np.nan
for c in ["rent_m", "value"]:
    mx = d.groupby("YEAR")[c].transform("max")
    d[c + "_top"] = d[c] >= mx * 0.999
d = d.sort_values(["unit", "YEAR"]).reset_index(drop=True)

# household spells (as in 02)
prev = d.groupby("unit").shift(1)
newspell = (prev.YEAR.isna() | (d.YEAR - prev.YEAR > 2) | (~prev.occ.fillna(False).astype(bool)) | (~d.occ)
            | (d.tenure != prev.tenure) | d.samehh.isin(["2", "4", "5"])
            | (d.hhmove.notna() & prev.hhmove.notna() & (d.hhmove != prev.hhmove)))
d["spell"] = newspell.groupby(d.unit).cumsum()

base = d.occ & d.ok_type
d["is_R"] = base & (d.tenure == "2") & (d.rent_m >= 50) & ~d.subsidised.astype(bool) & ~d.rent_alloc & ~d.rent_m_top
d["is_O"] = base & (d.tenure == "1") & (d.value >= 5000) & ~d.val_alloc.astype(bool) & ~d.value_top
d["lnrent"] = np.log(12 * d.rent_m.where(d.is_R))
d["lnval"] = np.log(d.value.where(d.is_O))
d["lnval_dm"] = d.lnval - d.groupby(["geo", "YEAR"]).lnval.transform("mean")

# consecutive r -> v transitions
nx = d.groupby("unit").shift(-1)
T = d[d.is_R & nx.is_O.fillna(False).astype(bool) & ((nx.YEAR - d.YEAR) <= 2)].copy()
nxT = nx.loc[T.index]
T["YEAR_r"] = T.YEAR
T["YEAR_v"] = nxT.YEAR
T["lnval"] = nxT.lnval
T["spell_v"] = nxT.spell
T["geo_v"] = nxT.geo
T["same_struct"] = T.units_cat == nxT.units_cat
T = T[T.same_struct].copy()
hh_eq = T.hhmove.notna() & nxT.loc[T.index].hhmove.notna() & (T.hhmove == nxT.loc[T.index].hhmove)
hh_ne = T.hhmove.notna() & nxT.loc[T.index].hhmove.notna() & (T.hhmove != nxT.loc[T.index].hhmove)
s_v = nxT.loc[T.index].samehh
is_old = T.FRAME == "1985-2013"
T["same_strict"] = hh_eq & (~is_old | (s_v == "1"))
T["same_loose"] = np.where(is_old, s_v == "1", hh_eq)
T["different"] = s_v.isin(["2", "4", "5"]) | hh_ne
T.loc[T.same_loose & T.different, ["same_loose", "same_strict"]] = False  # conflicting codes -> drop from same
T["grp"] = np.select([T.same_strict, T.same_loose, T.different], ["same_strict", "same_loose_only", "different"], "unknown")
T["res_yrs"] = (T.YEAR_r - T.hhmove).where(T.hhmove.notna())
T["res_c"] = pd.cut(T.res_yrs, [-1, 1, 3, 6, 10, 200], labels=["0-1", "2-3", "4-6", "7-10", "11+"]).astype(str)
print(T.grp.value_counts(), flush=True)

# instruments: other owner waves of the unit
O = d[d.is_O][["unit", "YEAR", "lnval_dm", "spell"]].rename(columns={"YEAR": "YEAR_w", "lnval_dm": "z", "spell": "spell_w"})
k = ["unit", "YEAR_r", "YEAR_v"]
PW = T[k + ["spell_v"]].merge(O, on="unit")
PW = PW[(PW.YEAR_w != PW.YEAR_v) & (PW.YEAR_w != PW.YEAR_r)]
PW["dist"] = (PW.YEAR_w - PW.YEAR_v).abs() + 0.1 * (PW.YEAR_w < PW.YEAR_v)
z_any = PW.sort_values("dist").drop_duplicates(k)[k + ["z", "YEAR_w"]]
z_dhh = PW[PW.spell_w != PW.spell_v].sort_values("dist").drop_duplicates(k)[k + ["z", "YEAR_w"]].rename(
    columns={"z": "z_dhh", "YEAR_w": "YEAR_w_dhh"})
T = T.merge(z_any, on=k, how="left").merge(z_dhh, on=k, how="left")
T["fe_rv"] = T.geo + "_" + T.YEAR_r.astype(int).astype(str) + "_" + T.YEAR_v.astype(int).astype(str)
T["same"] = T.grp.isin(["same_strict"]).astype(int)
T["same_l"] = T.grp.isin(["same_strict", "same_loose_only"]).astype(int)

# rent level diagnostic: residual of ln rent on controls within geo x year among all renters
Rall = d[d.is_R].copy()
# residual against the mean of renters in the same geo x year x structure x rooms cell
Rall["rent_resid"] = Rall.lnrent - Rall.groupby(["geo", "YEAR", "units_cat", "rooms"]).lnrent.transform("mean")
Rall.loc[Rall.groupby(["geo", "YEAR", "units_cat", "rooms"]).lnrent.transform("size") < 5, "rent_resid"] = np.nan
T = T.merge(Rall[["unit", "YEAR", "rent_resid"]].rename(columns={"YEAR": "YEAR_r"}), on=["unit", "YEAR_r"], how="left")
T.to_parquet(D + "ahs_same_household_flips.parquet", index=False)

CTRL = "C(units_cat) + rooms + bedrms + C(baths_c) + C(built_c) + lnsf0 + sf_miss + C(usize_c) + condo"
rows = []


def fit(s, label, sample, z="z", ctrl=CTRL, weights=None, keep=True):
    s = s.dropna(subset=["lnrent", "lnval", "rooms", "bedrms"]).copy()
    out = {}
    if len(s) < 40:
        return out
    mo = pf.feols(f"lnrent ~ lnval + {ctrl} | fe_rv", data=s, vcov={"CRV1": "unit"}, fixef_rm="singleton",
                  collin_tol=1e-6, weights=weights)
    out["OLS"] = mo.coef()["lnval"]
    if keep:
        rows.append(dict(design=label, sample=sample, est="OLS", N=int(mo._N), coef=mo.coef()["lnval"], se=mo.se()["lnval"], F1=np.nan))
    si = s.dropna(subset=[z])
    if len(si) >= 40:
        mi = pf.feols(f"lnrent ~ {ctrl} | fe_rv | lnval ~ {z}", data=si, vcov={"CRV1": "unit"}, fixef_rm="singleton",
                      collin_tol=1e-6, weights=weights)
        out["IV"] = mi.coef()["lnval"]
        if keep:
            fs = pf.feols(f"lnval ~ {z} + {ctrl} | fe_rv", data=si, vcov={"CRV1": "unit"}, fixef_rm="singleton", collin_tol=1e-6)
            mo2 = pf.feols(f"lnrent ~ lnval + {ctrl} | fe_rv", data=si, vcov={"CRV1": "unit"}, fixef_rm="singleton", collin_tol=1e-6)
            rows.append(dict(design=label, sample=sample, est="OLS_IVsample", N=int(mo2._N), coef=mo2.coef()["lnval"], se=mo2.se()["lnval"], F1=np.nan))
            rows.append(dict(design=label, sample=sample, est="IV_" + z, N=int(mi._N), coef=mi.coef()["lnval"], se=mi.se()["lnval"],
                             F1=float((fs.coef()[z] / fs.se()[z]) ** 2)))
    return out


groups = {"same_strict": T.grp == "same_strict", "same_loose": T.same_l == 1, "different": T.grp == "different",
          "all_flips": T.grp != "unknown"}
for gname, gm in groups.items():
    S = T[gm]
    fit(S, "main", gname)
    fit(S, "main", gname, z="z_dhh")
    fit(S, "residence controls", gname, ctrl=CTRL + " + C(res_c)")
    fit(S[S.res_yrs <= 3], "resident <= 3 years at rent wave", gname)
    fit(S[S.sf], "single-family", gname)
    for fr in ["1985-2013", "2015-2023"]:
        fit(S[S.FRAME == fr], "frame " + fr, gname)
    print(gname, "done", flush=True)

# pooled interaction: same vs different within one regression (common FE)
P = T[T.grp.isin(["same_strict", "different"])].dropna(subset=["lnrent", "lnval", "rooms", "bedrms"]).copy()
P["lnval_x_same"] = P.lnval * P.same
mo = pf.feols(f"lnrent ~ lnval + lnval_x_same + same + {CTRL} | fe_rv", data=P, vcov={"CRV1": "unit"}, fixef_rm="singleton", collin_tol=1e-6)
rows.append(dict(design="pooled interaction", sample="same_strict vs different", est="OLS lnval x same", N=int(mo._N),
                 coef=mo.coef()["lnval_x_same"], se=mo.se()["lnval_x_same"], F1=np.nan))
# (pooled IV with two endogenous regressors is not supported by pyfixest; the IV gap comes from the bootstrap below)

# diagnostics
for gname, gm in groups.items():
    S = T[gm]
    rows.append(dict(design="diagnostic", sample=gname, est="mean rent residual (log points vs similar renters)", N=int(S.rent_resid.notna().sum()),
                     coef=S.rent_resid.mean(), se=S.rent_resid.std() / np.sqrt(S.rent_resid.notna().sum()), F1=np.nan))
    rows.append(dict(design="diagnostic", sample=gname, est="median years in residence at rent wave", N=int(S.res_yrs.notna().sum()),
                     coef=S.res_yrs.median(), se=np.nan, F1=np.nan))
    rows.append(dict(design="diagnostic", sample=gname, est="share single-family", N=len(S), coef=S.sf.mean(), se=np.nan, F1=np.nan))
# tenure flip-back: same household owner in v, renter again in the wave after v
nx2 = d.groupby("unit").shift(-2)
sameT = T[T.grp == "same_strict"][["unit", "YEAR_r"]]
dd = d[["unit", "YEAR"]].assign(t2=nx2.tenure.values, y2=nx2.YEAR.values)
fb = sameT.merge(dd.rename(columns={"YEAR": "YEAR_r"}), on=["unit", "YEAR_r"], how="left")
fb = fb[fb.y2.notna()]
rows.append(dict(design="diagnostic", sample="same_strict", est="share renter again two waves later", N=len(fb),
                 coef=(fb.t2 == "2").mean(), se=np.nan, F1=np.nan))

out = pd.DataFrame(rows)
out.to_csv(R_OUT + "Z_ahs_same_household.csv", index=False)
pd.set_option("display.width", 250); pd.set_option("display.max_rows", 500)
print(out.round(4).to_string(), flush=True)

# Bayesian bootstrap of same - different (strict), weights by geo cluster
rng = np.random.default_rng(20261117)
geos = T.geo.unique()
draws = []
for b in range(299):
    w = pd.Series(rng.exponential(1.0, len(geos)), index=geos)
    Tb = T.assign(wb=T.geo.map(w))
    a = fit(Tb[Tb.grp == "same_strict"], "", "", weights="wb", keep=False)
    c = fit(Tb[Tb.grp == "different"], "", "", weights="wb", keep=False)
    draws.append(dict(draw=b, ols_same=a.get("OLS"), ols_diff=c.get("OLS"), iv_same=a.get("IV"), iv_diff=c.get("IV")))
B = pd.DataFrame(draws)
B["ols_gap"] = B.ols_same - B.ols_diff
B["iv_gap"] = B.iv_same - B.iv_diff
B.to_csv(R_OUT + "Z_ahs_same_household_bootdraws.csv", index=False)
print(B[["ols_same", "ols_diff", "ols_gap", "iv_same", "iv_diff", "iv_gap"]].quantile([0.025, 0.05, 0.5, 0.95, 0.975]).round(3).to_string())
