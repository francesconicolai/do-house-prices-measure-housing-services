"""US American Housing Survey: same-unit pairs of a renter wave and an owner wave, with the value instrument.

Paper: input to Section 6 (US contract rent 0.40), Section 7 (US costs) and the national-accounts checks.
Port of the pair-building part of intl/us_ahs/02_panel_beta.py, rules unchanged. The estimation part of the original is
not needed by the paper and is left out.

A pair is the same housing unit (CONTROL within a panel frame, 1985-2013 or 2015-2023) observed renter-occupied, paying
an unsubsidised, unallocated, non-topcoded contract rent of at least 50 dollars a month, in one national wave, and
owner-occupied with an owner-reported value of at least 5,000 dollars in another wave, with the same structure type.
The instrument z is the owner value reported in a third owner wave (nearest to the value wave), demeaned within
geography x year; z_dhh uses only owner waves of a different household spell.

Input : replication/output/derived/ahs_long.parquet (01_build/08_ahs_long.py)
Output: replication/output/derived/ahs_pairs.parquet
"""
import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from config import DERIVED

import numpy as np
import pandas as pd

df = pd.read_parquet(DERIVED / 'ahs_long.parquet')


def num(s):
    return pd.to_numeric(s, errors="coerce")

old = df.FRAME == "1985-2013"
d = pd.DataFrame({"CONTROL": df.CONTROL, "YEAR": df.YEAR, "FRAME": df.FRAME})
d["unit"] = d.FRAME.str[:4] + "_" + d.CONTROL
d["tenure"] = df.TENURE
d["occ"] = np.where(old, df.ISTATUS, df.INTSTATUS) == "1"
d["rent_m"] = num(df.RENT)
d["value"] = np.where(old, num(df.VALUE), num(df.MARKETVAL))
# geography: identified metro else region/division x metro status
smsa = df.SMSA.fillna("")
generic_old = smsa.isin(["", "9999", "-6", "-9"]) | smsa.str.startswith("999")
geo_old = np.where(generic_old, "R" + df.REGION.fillna("") + "_" + smsa + "_M" + df.METRO3.fillna(df.METRO).fillna(""), "S" + smsa)
cbsa = df.OMB13CBSA.fillna("")
geo_new = np.where(cbsa.isin(["99998", "99999", ""]), "D" + df.DIVISION.fillna("") + "_" + cbsa, "C" + cbsa)
d["geo"] = np.where(old, geo_old, geo_new)
d["region"] = np.where(old, "R" + df.REGION.fillna(""), "D" + df.DIVISION.fillna(""))
# structure
nun = num(df.NUNITS)
bins = [0, 1, 2, 4, 9, 19, 49, 1e9]
labs = ["1", "2", "3-4", "5-9", "10-19", "20-49", "50+"]
nun_cat = pd.cut(nun, bins=bins, labels=labs).astype(str)
bldmap = {"02": "1", "03": "1", "04": "2", "05": "3-4", "06": "5-9", "07": "10-19", "08": "20-49", "09": "50+"}
d["units_cat"] = np.where(old, nun_cat, df.BLD.map(bldmap).fillna("nan"))
d["ok_type"] = np.where(old, df.TYPE == "01", df.BLD.isin(list(bldmap))) & (d.units_cat != "nan")
d["sf"] = d.units_cat == "1"
d["sf_detached_new"] = (~old) & (df.BLD == "02")
d["rooms"] = np.where(old, num(df.ROOMS), num(df.TOTROOMS))
d["bedrms"] = np.where(old, num(df.BEDRMS), num(df.BEDROOMS))
baths_old = num(df.BATHS) + 0.5 * num(df.HALFB).clip(lower=0).fillna(0)
d["baths_c"] = np.where(old, "o" + baths_old.clip(upper=4).astype(str), "n" + df.BATHROOMS.fillna(""))
regime = np.where(df.YEAR <= 1995, "a", np.where(old, "b", "c"))
d["built_c"] = pd.Series(regime, index=df.index) + df.BUILT.fillna(df.YRBUILT).fillna("")
usf = num(df.UNITSF)
usf = usf.where((usf > 100) & (usf < 9990))
d["lnsf"] = np.log(usf)
d["sf_miss"] = d.lnsf.isna().astype(int)
d["lnsf0"] = d.lnsf.fillna(0)
d["usize_c"] = np.where(old, "o", "n" + df.UNITSIZE.fillna(""))
d["condo"] = (df.CONDO == "1").astype(int)
# regulation / subsidy
sub_old = (df.SUBRNT == "1") | (df.PROJ == "1") | (df.RCNTRL == "1")
sub_new = df.HUDSUB.isin(["1", "2"]) | df.RENTSUB.isin(["1", "2", "3", "4", "5", "6", "7"]) | (df.RENTCNTRL == "1")
d["subsidised"] = np.where(old, sub_old, sub_new)
d["rent_alloc"] = df.JRENT.isin(["1", "2"])
d["val_alloc"] = np.where(old, df.JVALU.isin(["1", "2"]), df.JMARKETVAL.isin(["1", "2"]))
d["samehh"] = df.SAMEHH
d["hhmove"] = num(df.HHMOVE).where(lambda s: s > 1800)

# topcodes: flag yearly maximum values (topcode or swapped topcode means)
for c in ["rent_m", "value"]:
    mx = d.groupby("YEAR")[c].transform("max")
    d[c + "_top"] = d[c] >= mx * 0.999
d = d.sort_values(["unit", "YEAR"]).reset_index(drop=True)

# household spells
prev = d.groupby("unit").shift(1)
newspell = (prev.YEAR.isna() | (d.YEAR - prev.YEAR > 2) | (~prev.occ.fillna(False).astype(bool)) | (~d.occ)
            | (d.tenure != prev.tenure) | d.samehh.isin(["2", "4", "5"])
            | (d.hhmove.notna() & prev.hhmove.notna() & (d.hhmove != prev.hhmove)))
d["spell"] = newspell.groupby(d.unit).cumsum()

base = d.occ & d.ok_type
R = d[base & (d.tenure == "2") & (d.rent_m >= 50) & ~d.subsidised.astype(bool) & ~d.rent_alloc & ~d.rent_m_top].copy()
O = d[base & (d.tenure == "1") & (d.value >= 5000) & ~d.val_alloc.astype(bool) & ~d.value_top].copy()
R["lnrent"] = np.log(12 * R.rent_m)
O["lnval"] = np.log(O.value)
O["lnval_dm"] = O.lnval - O.groupby(["geo", "YEAR"]).lnval.transform("mean")
print("renter obs", len(R), "owner obs", len(O))

keepR = ["unit", "YEAR", "geo", "region", "lnrent", "units_cat", "sf", "sf_detached_new", "rooms", "bedrms", "baths_c",
         "built_c", "lnsf0", "sf_miss", "usize_c", "condo", "spell", "FRAME"]
P = R[keepR].merge(O[["unit", "YEAR", "geo", "region", "lnval", "units_cat", "spell"]], on="unit", suffixes=("_r", "_v"))
P = P[P.YEAR_r != P.YEAR_v]
P["same_struct"] = P.units_cat_r == P.units_cat_v
P = P[P.same_struct].copy()
P["gap"] = (P.YEAR_r - P.YEAR_v).abs()
P["rent_first"] = (P.YEAR_r < P.YEAR_v).astype(int)
print("pairs", len(P), "units", P.unit.nunique())

# instruments: nearest other owner wave (any), and nearest with different household spell
W = O[["unit", "YEAR", "lnval_dm", "lnval", "spell"]].rename(columns={"YEAR": "YEAR_w", "lnval_dm": "z", "lnval": "lnval_w", "spell": "spell_w"})
PW = P[["unit", "YEAR_r", "YEAR_v", "spell_v"]].merge(W, on="unit")
PW = PW[(PW.YEAR_w != PW.YEAR_v) & (PW.YEAR_w != PW.YEAR_r)]
PW["dist"] = (PW.YEAR_w - PW.YEAR_v).abs() + 0.1 * (PW.YEAR_w < PW.YEAR_v)
k = ["unit", "YEAR_r", "YEAR_v"]
z_any = PW.sort_values("dist").drop_duplicates(k)[k + ["z", "YEAR_w", "lnval_w"]]
z_dhh = PW[PW.spell_w != PW.spell_v].sort_values("dist").drop_duplicates(k)[k + ["z", "YEAR_w"]].rename(
    columns={"z": "z_dhh", "YEAR_w": "YEAR_w_dhh"})
P = P.merge(z_any, on=k, how="left").merge(z_dhh, on=k, how="left")
P["diffhh_rv"] = 1  # renter and owner households necessarily differ (tenure change)
P["fe_r"] = P.geo_r + "_" + P.YEAR_r.astype(str)
P["fe_v"] = P.geo_v + "_" + P.YEAR_v.astype(str)
P["fe_rv"] = P.geo_r + "_" + P.YEAR_r.astype(str) + "_" + P.YEAR_v.astype(str)
P["rg_rv"] = P.region_r + "_" + P.YEAR_r.astype(str) + "_" + P.YEAR_v.astype(str)
P["rg_r"] = P.region_r + "_" + P.YEAR_r.astype(str)
P["rg_v"] = P.region_v + "_" + P.YEAR_v.astype(str)
P["yw"] = P.YEAR_w.fillna(0).astype(int).astype(str)
P["yw_dhh"] = P.YEAR_w_dhh.fillna(0).astype(int).astype(str)
P["gapcat"] = pd.cut(P.gap, [0, 2, 4, 8, 100], labels=["2", "4", "6-8", "10+"]).astype(str)
P["npairs"] = P.groupby("unit").unit.transform("size")
P["w_inv"] = 1.0 / P.npairs
P.to_parquet(DERIVED / "ahs_pairs.parquet", index=False)
