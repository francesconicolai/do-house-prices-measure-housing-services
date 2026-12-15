# Adapter: Uganda National Panel Survey (UNPS, World Bank LSMS-ISA, 6 waves 2010-2020; Tier 2 panel).
# Pairs owner-occupied house estimated current value (GSEC14 asset code 1, h14q5/h14q05)
# with owner-imputed monthly rent (GSEC15C item code 302, h15cq7/h15cq5/CEC07 * 12) on the same household.
# Run from project root: py std/adapters/uganda_unps.py
from __future__ import annotations

import io
import os
import sys
import zipfile
from pathlib import Path
import numpy as np
import pandas as pd

STD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STD))
import common as cm  # noqa: E402
from adapters.us_rhfs2024 import empty_records, finish  # noqa: E402

RAW_DIR = Path(os.environ.get("HPM_RAW", r"D:\Housing Data"))
UG_DIR = RAW_DIR / "ug_wb_unps" / "raw"

WAVES = [
    {
        "wave": "2010", "date": "2010-12-01",
        "zip": "UGA_2010_UNPS_v03_M_STATA12.zip",
        "g1": "GSEC1.dta", "g14": "GSEC14.dta", "g15c": "GSEC15c.dta",
        "id1": "HHID", "id14": "HHID", "id15": "hh",
        "dist": "h1aq1", "reg": "region", "wgt": "wgt10",
        "ac": "h14q2", "vc": "h14q5", "ic": "h15cq2", "rc": ["h15cq7", "h15cq5"],
    },
    {
        "wave": "2011", "date": "2011-12-01",
        "zip": "UGA_2011_UNPS_v02_M_Stata.zip",
        "g1": "GSEC1.dta", "g14": "GSEC14.dta", "g15c": "GSEC15C.dta",
        "id1": "HHID", "id14": "HHID", "id15": "HHID",
        "dist": "h1aq1", "reg": "region", "wgt": "mult",
        "ac": "h14q2", "vc": "h14q5", "ic": "h15cq2", "rc": ["h15cq7", "h15cq5"],
    },
    {
        "wave": "2013", "date": "2014-01-01",
        "zip": "UGA_2013_UNPS_v02_M_STATA14.zip",
        "g1": "Stata/GSEC1.dta", "g14": "Stata/GSEC14A.dta", "g15c": "Stata/GSEC15C.dta",
        "id1": "hhid", "id14": "hhid", "id15": "hhid",
        "dist": "h1aq1a", "reg": "region", "wgt": "wgt",
        "ac": "h14q2", "vc": "h14q5", "ic": "itmcd", "rc": ["h15cq7", "h15cq5"],
    },
    {
        "wave": "2015", "date": "2015-12-01",
        "zip": "UGA_2015_UNPS_v02_M_STATA14.zip",
        "g1": "household/gsec1.dta", "g14": "household/gsec14.dta", "g15c": "household/gsec15c.dta",
        "id1": "hhid", "id14": "hhid", "id15": "hhid",
        "dist": "district", "reg": "region", "wgt": "hwgt_W5",
        "ac": "h14q2", "vc": "h14q5", "ic": "itmcd", "rc": ["h15cq7", "h15cq5"],
    },
    {
        "wave": "2018", "date": "2018-12-01",
        "zip": "UGA_2018_UNPS_v02_M_STATA14.zip",
        "g1": "HH/GSEC1.dta", "g14": "HH/GSEC14.dta", "g15c": "HH/GSEC15C.dta",
        "id1": "hhid", "id14": "hhid", "id15": "hhid",
        "dist": "district_code", "reg": "region", "wgt": "wgt",
        "ac": "h14q02", "vc": "h14q05", "ic": "CEC02", "rc": ["CEC07"],
    },
    {
        "wave": "2019", "date": "2019-12-01",
        "zip": "UGA_2019_UNPS_v03_M_STATA14.zip",
        "g1": "UGA_2019_UNPS_v03_M_STATA14/HH/gsec1.dta",
        "g14": "UGA_2019_UNPS_v03_M_STATA14/HH/gsec14.dta",
        "g15c": "UGA_2019_UNPS_v03_M_STATA14/HH/gsec15c.dta",
        "id1": "hhid", "id14": "hhid", "id15": "hhid",
        "dist": "dc_2018", "reg": "region", "wgt": "wgt",
        "ac": "h14q02", "vc": "h14q05", "ic": "CEC02", "rc": ["CEC07"],
    },
]


def _clean_id(s: pd.Series) -> pd.Series:
    return s.astype(str).str.strip().str.replace(r"\.0$", "", regex=True)


def build():
    # Build crosswalk from old numeric HHID (2010/2011) -> canonical H-code (2013/2015/2018/2019)
    old_to_h = {}
    with zipfile.ZipFile(UG_DIR / "UGA_2013_UNPS_v02_M_STATA14.zip") as zf:
        d13 = pd.read_stata(io.BytesIO(zf.read("Stata/GSEC1.dta")), convert_categoricals=False)
        for old_id, new_id in zip(_clean_id(d13["HHID_old"]), _clean_id(d13["hhid"])):
            if old_id not in ("", "nan") and "-" in new_id:
                parts = new_id.split("-")
                canon = f"{parts[0]}{parts[-1]}"  # e.g. H00101-04-01 -> H0010101
                old_to_h[old_id] = canon

    frames = []
    sources = {}
    for w in WAVES:
        zp = UG_DIR / w["zip"]
        sources[w["wave"]] = str(zp)
        with zipfile.ZipFile(zp) as zf:
            d1 = pd.read_stata(io.BytesIO(zf.read(w["g1"])), convert_categoricals=False)
            d14 = pd.read_stata(io.BytesIO(zf.read(w["g14"])), convert_categoricals=False)
            d15 = pd.read_stata(io.BytesIO(zf.read(w["g15c"])), convert_categoricals=False)

        d1["key"] = _clean_id(d1[w["id1"]])
        # Determine canonical panel ID
        if w["wave"] in ("2010", "2011"):
            d1["panel_id"] = d1["key"].map(lambda x: old_to_h.get(x, f"OLD_{x}"))
        elif w["wave"] == "2013":
            d1["panel_id"] = d1["key"].map(lambda x: f"{x.split('-')[0]}{x.split('-')[-1]}" if "-" in x else x)
        elif w["wave"] == "2015":
            d1["panel_id"] = d1["key"]
        elif w["wave"] == "2018":
            t0 = _clean_id(d1["t0_hhid"]) if "t0_hhid" in d1.columns else pd.Series("", index=d1.index)
            d1["panel_id"] = np.where((t0 != "") & (t0 != "nan"), t0, "W18_" + d1["key"])
        else:  # 2019
            t0 = _clean_id(d1["t0_hhid"]) if "t0_hhid" in d1.columns else (
                _clean_id(d1["hhidold"]) if "hhidold" in d1.columns else pd.Series("", index=d1.index)
            )
            d1["panel_id"] = np.where((t0 != "") & (t0 != "nan"), t0, "W19_" + d1["key"])

        dist_col = w["dist"] if w["dist"] in d1.columns else None
        reg_col = w["reg"] if w["reg"] in d1.columns else None
        wgt_col = w["wgt"] if w["wgt"] in d1.columns else None
        geo = pd.DataFrame({
            "key": d1["key"],
            "panel_id": d1["panel_id"],
            "district": _clean_id(d1[dist_col]) if dist_col else None,
            "region": _clean_id(d1[reg_col]) if reg_col else None,
            "urban": pd.to_numeric(d1["urban"], errors="coerce") if "urban" in d1.columns else np.nan,
            "weight": pd.to_numeric(d1[wgt_col], errors="coerce") if wgt_col else 1.0,
        }).drop_duplicates("key")

        # House value (asset code == 1)
        h14 = d14[pd.to_numeric(d14[w["ac"]], errors="coerce") == 1].copy()
        h14["key"] = _clean_id(h14[w["id14"]])
        h14["val"] = pd.to_numeric(h14[w["vc"]], errors="coerce")
        h14 = h14[h14["val"] > 0].groupby("key", as_index=False)["val"].first()

        # Imputed rent of owner-occupied house (item code == 302)
        h15 = d15[pd.to_numeric(d15[w["ic"]], errors="coerce") == 302].copy()
        h15["key"] = _clean_id(h15[w["id15"]])
        rent_m = pd.Series(np.nan, index=h15.index, dtype=float)
        for rc in w["rc"]:
            if rc in h15.columns:
                cand = pd.to_numeric(h15[rc], errors="coerce")
                cand = cand.where(cand > 0)
                rent_m = rent_m.fillna(cand)
        h15["rent_ann"] = rent_m * 12.0
        h15 = h15[h15["rent_ann"] > 0].groupby("key", as_index=False)["rent_ann"].first()

        m = geo.merge(h14, on="key", how="inner").merge(h15, on="key", how="inner")
        m["wave"] = w["wave"]
        m["date"] = w["date"]
        m = m.drop_duplicates("panel_id")
        frames.append(m)

    df = pd.concat(frames, ignore_index=True)
    df.loc[df["district"].isin(["", "nan", "None"]), "district"] = None
    df.loc[df["region"].isin(["", "nan", "None"]), "region"] = None
    df["weight"] = df["weight"].where(df["weight"] > 0, 1.0).fillna(1.0)

    n_multi = int((df.groupby("panel_id").size() >= 2).sum())
    n = len(df)
    r_rec = empty_records(n)
    p_rec = empty_records(n)

    for rec, side, concept, val_col in [
        (r_rec, "rent", "owner_hypothetical", "rent_ann"),
        (p_rec, "price", "self_report", "val"),
    ]:
        rec["dataset"] = "uganda_unps"
        rec["obs_id"] = [f"ug_{side[0]}_{i}" for i in range(n)]
        rec["object_id"] = df["panel_id"].astype(str).values
        rec["side"] = side
        rec["concept"] = concept
        rec["type"] = "house"
        rec["period"] = df["wave"].astype(str).values
        rec["wave"] = df["wave"].astype(str).values
        rec["date"] = pd.to_datetime(df["date"]).values
        rec["currency"] = "UGX"
        rec["value_nominal"] = df[val_col].astype(float).values
        rec["geo_district"] = df["district"].values
        rec["geo_region"] = df["region"].values
        rec["geo_national"] = "UGA"
        rec["cluster"] = df["panel_id"].astype(str).values
        rec["x_urban"] = df["urban"].values
        rec["flag_regulated"] = False
        rec["flag_social"] = False
        rec["flag_nonstandard_let"] = False
        rec["weight"] = df["weight"].astype(float).values

    out_df = pd.concat([r_rec, p_rec], ignore_index=True)
    out_path, meta = finish(
        out_df,
        slug="uganda_unps",
        iso3="UGA",
        adapter_version="1.0",
        sources=sources,
        dropped={},
        extra_meta={
            "paired_hh_waves": int(n),
            "unique_panel_hhs": int(df["panel_id"].nunique()),
            "multi_wave_panel_hhs": n_multi,
            "districts": int(df["district"].nunique()),
            "waves": sorted(df["wave"].unique().tolist()),
        },
    )
    print(f"Wrote {out_path} ({meta['rows']} rows), paired={n}, unique_hhs={df['panel_id'].nunique()}, multi_wave_hhs={n_multi}, districts={df['district'].nunique()}, errors={meta['validation']['errors']}")


if __name__ == "__main__":
    build()
