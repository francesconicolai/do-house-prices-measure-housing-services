"""Adapter: Malawi IHS3-IHS6 (2010, 2016, 2019, 2024-25) -> std/SPEC.md common records."""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pyreadstat

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "std"))
from common import validate_records, load_config, RECORDS_DIR  # noqa: E402

SLUG = "malawi_ihs"
RAW = Path("D:/Housing Data/mw_wb_ihs/raw/extracted")
OUT = RECORDS_DIR / f"{SLUG}.parquet"

XS = {
    "2010": ("MWI_2010_IHS-III_v01_M_STATA8/MWI_2010_IHS-III_v01_M_STATA8/Full_Sample/Household/hh_mod_f.dta",
             "MWI_2010_IHS-III_v01_M_STATA8/MWI_2010_IHS-III_v01_M_STATA8/Full_Sample/Household/hh_mod_a_filt.dta"),
    "2016": ("MWI_2016_IHS-IV_v04_M_STATA14/MWI_2016_IHS-IV_v04_M_STATA14/household/hh_mod_f.dta",
             "MWI_2016_IHS-IV_v04_M_STATA14/MWI_2016_IHS-IV_v04_M_STATA14/household/hh_mod_a_filt.dta"),
    "2019": ("MWI_2019_IHS-V_v06_M_Stata/HH_MOD_F.dta",
             "MWI_2019_IHS-V_v06_M_Stata/hh_mod_a_filt.dta"),
    "2024": ("MWI_2024-2025_IHS-VI_v01_M_STATA14/hh_mod_f.dta",
             "MWI_2024-2025_IHS-VI_v01_M_STATA14/hh_mod_a_filt.dta"),
}
UNIT = {3: 365.0 / 12.0, 4: 52.0 / 12.0, 5: 1.0, 6: 1.0 / 12.0}


def build() -> Path:
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    frames = []
    for yr, (pf, pa) in XS.items():
        f, _ = pyreadstat.read_dta(str(RAW / pf))
        a, _ = pyreadstat.read_dta(str(RAW / pa))
        acols = [c for c in ["case_id", "ea_id", "hh_wgt", "district", "region"] if c in a.columns]
        d = f.merge(a[acols], on="case_id", how="left", suffixes=("", "_a"))
        if "ea_id_a" in d.columns:
            d["ea_id"] = d["ea_id"].fillna(d["ea_id_a"])
        mult = 1.0 if yr == "2024" else d["hh_f03b"].map(UNIT)
        d["rent_m"] = pd.to_numeric(d["hh_f03a"], errors="coerce") * mult
        d["value"] = pd.to_numeric(d["hh_f02"], errors="coerce")
        d["rooms"] = pd.to_numeric(d["hh_f10"], errors="coerce").where(lambda s: s.between(1, 30)) if "hh_f10" in d.columns else np.nan
        d["yr"] = yr
        own = d[d["hh_f01"].isin([1, 2]) & (d["value"] > 0) & (d["rent_m"] > 0) & d["hh_wgt"].notna() & d["ea_id"].notna()].copy()
        ratio = own["rent_m"] / own["value"]
        own = own[ratio.between(0.001, 0.2)].copy()
        keep = [c for c in ["case_id", "ea_id", "district", "hh_wgt", "rent_m", "value", "rooms", "yr"] if c in own.columns]
        frames.append(own[keep])

    own = pd.concat(frames, ignore_index=True)
    oid = "MW:" + own["yr"].astype(str) + "_" + own["case_id"].astype(str)
    per = own["yr"].astype(str)
    dt = pd.to_datetime(per + "-07-01")
    ea = "EA_" + own["ea_id"].astype(str)
    dist = "D_" + own["district"].fillna(-1).astype(int).astype(str) if "district" in own.columns else ea.str[:6]
    w = pd.to_numeric(own["hh_wgt"], errors="coerce").fillna(1.0).clip(lower=1e-6)

    def make_side(side: str, concept: str, vals: pd.Series) -> pd.DataFrame:
        return pd.DataFrame({
            "dataset": SLUG,
            "obs_id": oid + ":" + side[0],
            "object_id": oid,
            "object_level": "survey_dwelling",
            "side": side,
            "concept": concept,
            "date": dt,
            "period": per,
            "value_nominal": vals.astype(float),
            "deposit_nominal": np.nan,
            "value_real": np.nan,
            "currency": "MWK",
            "type": "house",
            "floor_area_m2": np.nan,
            "bedrooms": np.nan,
            "rooms": own["rooms"].astype(float),
            "built_year": np.nan,
            "floor_level": np.nan,
            "new_build": False,
            "flag_regulated": False,
            "flag_social": False,
            "flag_nonstandard_let": False,
            "flag_renewal": False,
            "band_B1": ea, "band_B2": dist, "band_B3": None, "band_B4": None, "band_B5": "MW",
            "cluster": ea,
            "weight": w.astype(float),
            "wave": per,
            "geo_ea": ea,
            "geo_district": dist,
            "geo_national": "MW",
        })

    rec = pd.concat([
        make_side("rent", "owner_hypothetical", own["rent_m"] * 12.0),
        make_side("price", "self_report", own["value"]),
    ], ignore_index=True)
    rec = rec.drop_duplicates(subset=["obs_id"]).reset_index(drop=True)
    cfg = load_config(SLUG)
    validate_records(rec, cfg)
    rec.to_parquet(OUT, index=False)
    print(f"[{SLUG}] Wrote {len(rec):,} records ({len(own):,} owner dwellings) -> {OUT}")
    return OUT


if __name__ == "__main__":
    build()
