"""AHS reverse elasticity and the one-factor product (elevation Path A kill test, 2026-11-09).

Same pairs as 02_panel_beta.py (ahs_pairs.parquet): rent wave r and owner-value wave v of the same unit.
Forward: ln rent_r on ln value_v, value instrumented by another owner wave w of the unit (z, or z_dhh from a
different household spell than v), as in 02. Reverse: ln value_v on ln rent_r, rent instrumented by another
renter wave of the unit (zr: nearest other rent wave; zr_dhh: nearest other rent wave with a different renter
household spell than r), demeaned by its geo x year mean among renters. Both on the same sample (pairs with both
instruments), same controls (rent wave) and FE (geo x rent year x value year), SE clustered by unit.
Product beta_f x beta_r = squared correlation of the persistent parts of ln rent and ln value within cells,
if instrument noise is independent of the regressor's noise.
Inference: Bayesian bootstrap with unit-level exponential weights on FWL residuals (controls and FE partialled
out once, unweighted; an approximation that ignores re-partialling under the weights). 200 draws.
"""
import numpy as np, pandas as pd, pyfixest as pf, warnings
warnings.filterwarnings("ignore")
import os
from pathlib import Path
D = str(Path(os.environ.get("HPM_BUILT", "D:/Housing Analysis/HOUSING_YIELDS_20261104/data")) / "us_ahs") + "/"
exec(open(D + "_prep_long.py").read())   # defines d, R, O

P = pd.read_parquet(D + "ahs_pairs.parquet")
R["zr_all"] = R.lnrent - R.groupby(["geo", "YEAR"]).lnrent.transform("mean")
W = R[["unit", "YEAR", "zr_all", "spell"]].rename(columns={"YEAR": "YEAR_w2", "zr_all": "zr", "spell": "spell_w2"})
k = ["unit", "YEAR_r", "YEAR_v"]
PW = P[k + ["spell_r"]].merge(W, on="unit")
PW = PW[(PW.YEAR_w2 != PW.YEAR_r) & (PW.YEAR_w2 != PW.YEAR_v)]
PW["dist"] = (PW.YEAR_w2 - PW.YEAR_r).abs() + 0.1 * (PW.YEAR_w2 < PW.YEAR_r)
zr_any = PW.sort_values("dist").drop_duplicates(k)[k + ["zr", "YEAR_w2"]]
zr_dhh = PW[PW.spell_w2 != PW.spell_r].sort_values("dist").drop_duplicates(k)[k + ["zr", "YEAR_w2"]].rename(
    columns={"zr": "zr_dhh", "YEAR_w2": "YEAR_w2_dhh"})
P = P.merge(zr_any, on=k, how="left").merge(zr_dhh, on=k, how="left")
print("pairs", len(P), "with other rent wave", P.zr.notna().sum(), "diff renter hh", P.zr_dhh.notna().sum(), flush=True)

CTRL = "C(units_cat_r) + rooms + bedrms + C(baths_c) + C(built_c) + lnsf0 + sf_miss + C(usize_c) + condo"
FE = "fe_rv"
rng = np.random.default_rng(20261109)


def fs_F(s, x, z):
    fs = pf.feols(f"{x} ~ {z} + {CTRL} | {FE}", data=s, vcov={"CRV1": "unit"}, fixef_rm="singleton")
    return fs.coef()[z], fs.se()[z], float((fs.coef()[z] / fs.se()[z]) ** 2)


def resid(s, v):
    m = pf.feols(f"{v} ~ {CTRL} | {FE}", data=s, fixef_rm="none")
    return pd.Series(m.resid(), index=s.index)


rows, boots = [], []
designs = [("nearest other waves", "z", "zr"), ("different-household waves (preferred)", "z_dhh", "zr_dhh")]
types = {"all": lambda s: s.index == s.index, "single_family_1unit": lambda s: s.sf.astype(bool),
         "multi_unit_2plus": lambda s: ~s.sf.astype(bool)}
for dlab, zv, zr in designs:
    for tname, tf in types.items():
        s = P[tf(P)].dropna(subset=["lnrent", "lnval", "rooms", "bedrms", zv, zr]).copy()
        # drop FE singletons once so every regression uses the same rows
        s = s[s.groupby(FE).unit.transform("size") >= 2]
        if len(s) < 200:
            print("skip", dlab, tname, len(s)); continue
        mf = pf.feols(f"lnrent ~ {CTRL} | {FE} | lnval ~ {zv}", data=s, vcov={"CRV1": "unit"}, fixef_rm="none")
        mr = pf.feols(f"lnval ~ {CTRL} | {FE} | lnrent ~ {zr}", data=s, vcov={"CRV1": "unit"}, fixef_rm="none")
        of = pf.feols(f"lnrent ~ lnval + {CTRL} | {FE}", data=s, vcov={"CRV1": "unit"}, fixef_rm="none")
        orr = pf.feols(f"lnval ~ lnrent + {CTRL} | {FE}", data=s, vcov={"CRV1": "unit"}, fixef_rm="none")
        fpc, fpse, fpF = fs_F(s, "lnval", zv)
        frc, frse, frF = fs_F(s, "lnrent", zr)
        bf, br = mf.coef()["lnval"], mr.coef()["lnrent"]
        # FWL residuals for the bootstrap
        ey, ex, ez, ezr = (resid(s, v) for v in ["lnrent", "lnval", zv, zr])
        chk_f = (ey * ez).sum() / (ex * ez).sum(); chk_r = (ex * ezr).sum() / (ey * ezr).sum()
        units = s.unit.values; uu, inv = np.unique(units, return_inverse=True)
        draws = []
        for b in range(200):
            wu = rng.exponential(1.0, len(uu)); w = wu[inv]
            f = (w * ey * ez).sum() / (w * ex * ez).sum(); r_ = (w * ex * ezr).sum() / (w * ey * ezr).sum()
            draws.append((f, r_, f * r_))
        dr = np.array(draws)
        boots.append(pd.DataFrame(dr, columns=["beta_f", "beta_r", "product"]).assign(design=dlab, ptype=tname))
        rows.append(dict(design=dlab, ptype=tname, N=len(s), units=len(uu),
                         beta_f=bf, se_f=mf.se()["lnval"], beta_r=br, se_r=mr.se()["lnrent"], product=bf * br,
                         boot_med=np.median(dr[:, 2]), boot_p025=np.quantile(dr[:, 2], 0.025),
                         boot_p975=np.quantile(dr[:, 2], 0.975), boot_sd=dr[:, 2].std(),
                         share_draws_below_0_6=(dr[:, 2] < 0.6).mean(),
                         one_factor_beta_r=1 / bf, fwl_check_f=chk_f, fwl_check_r=chk_r,
                         fs_value=fpc, fs_value_F=fpF, fs_rent=frc, fs_rent_F=frF,
                         ols_f=of.coef()["lnval"], ols_r=orr.coef()["lnrent"]))
        print(dlab, tname, len(s), f"bf {bf:.3f} br {br:.3f} prod {bf*br:.3f} [{rows[-1]['boot_p025']:.3f},{rows[-1]['boot_p975']:.3f}]"
              f" fsF {fpF:.0f}/{frF:.0f} fwl {chk_f:.3f}/{chk_r:.3f}", flush=True)

out = pd.DataFrame(rows)
out.to_csv(D + "results_us_reverse_elasticity.csv", index=False)
pd.concat(boots).to_csv(D + "results_us_reverse_elasticity_bootdraws.csv", index=False)
pd.set_option("display.width", 250)
print(out.round(3).to_string(index=False))
