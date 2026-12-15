"""Adapter: Nigeria GHS-Panel W1-W3 (2010-2016) -> std/SPEC.md common records."""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pyreadstat

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "std"))
from common import validate_records, load_config, RECORDS_DIR  # noqa: E402

SLUG = "nigeria_ghsp"
RAW = Path("D:/Housing Data/ng_wb_ghsp/raw/extracted")
NUPD = RAW / "NGA_2010-2019_NUPD_v01_M_Stata"
OUT = RECORDS_DIR / f"{SLUG}.parquet"


def build() -> Path:
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    ph, _ = pyreadstat.read_dta(str(NUPD / "nup_ph_mod_v.dta"))
    pp, _ = pyreadstat.read_dta(str(NUPD / "nup_pp_mod_v.dta"))
    V = pd.concat([ph, pp], ignore_index=True)
    V = V[V["wave"].isin([1, 2, 3])].copy()
    tr, _ = pyreadstat.read_dta(str(RAW / "NGA_2015_GHSP-W3_v02_M_Stata/HHTrack.dta"))

    wcols = ["wt_w1v2", "wt_w2v2", "wt_w3v1"]
    V = V.merge(tr[["hhid", "moved_w2v2", "moved_w3v1", "tracking_w2v2", "tracking_w3v1"] + wcols], on="hhid", how="left")
    V["w"] = np.where(V["wave"] == 1, V["wt_w1v2"], np.where(V["wave"] == 2, V["wt_w2v2"], V["wt_w3v1"]))
    V["mult"] = V["hv_04b"].map({1: 1.0, 2: 1.0 / 12.0})
    V["rent_m"] = pd.to_numeric(V["hv_04a"], errors="coerce") * V["mult"]
    V["value"] = pd.to_numeric(V["hv_03"], errors="coerce")

    own = V[(V["hv_02"] == 1) & (V["value"] > 0) & (V["rent_m"] > 0) & V["w"].notna()].copy()
    ratio = own["rent_m"] / own["value"]
    own = own[ratio.between(0.001, 0.2)].copy()

    # Non-movers share object_id across waves; moved/tracked households get a wave-specific suffix
    moved_w2 = (own["wave"] >= 2) & ((own["moved_w2v2"] != 0) | (own["tracking_w2v2"] != 0))
    moved_w3 = (own["wave"] == 3) & ((own["moved_w3v1"] != 0) | (own["tracking_w3v1"] != 0))
    suffix = np.where(moved_w3, "_m3", np.where(moved_w2, "_m2", ""))
    oid = "NG:" + own["hhid"].astype("Int64").astype(str) + suffix
    wave_yr = own["wave"].map({1: "2010", 2: "2012", 3: "2015"}).astype(str)
    dt = pd.to_datetime(wave_yr + "-07-01")
    st = "S" + own["state"].fillna(-1).astype(int).astype(str).str.zfill(2)
    lga = st + "_" + own["lga"].fillna(-1).astype(int).astype(str).str.zfill(3)
    ea = lga + "_" + own["ea"].fillna(-1).astype(int).astype(str)
    rm = pd.to_numeric(own["hv_13"], errors="coerce").where(lambda s: s.between(1, 30))
    yb = pd.to_numeric(own["hv_09"], errors="coerce").where(lambda s: s.between(1850, 2016))
    w = pd.to_numeric(own["w"], errors="coerce").fillna(1.0).clip(lower=1e-6)

    def make_side(side: str, concept: str, vals: pd.Series) -> pd.DataFrame:
        return pd.DataFrame({
            "dataset": SLUG,
            "obs_id": oid + ":" + wave_yr + ":" + side[0],
            "object_id": oid,
            "object_level": "survey_dwelling",
            "side": side,
            "concept": concept,
            "date": dt,
            "period": wave_yr,
            "value_nominal": vals.astype(float),
            "deposit_nominal": np.nan,
            "value_real": np.nan,
            "currency": "NGN",
            "type": "house",
            "floor_area_m2": np.nan,
            "bedrooms": np.nan,
            "rooms": rm.astype(float),
            "built_year": yb.astype(float),
            "floor_level": np.nan,
            "new_build": False,
            "flag_regulated": False,
            "flag_social": False,
            "flag_nonstandard_let": False,
            "flag_renewal": False,
            "band_B1": ea, "band_B2": lga, "band_B3": None, "band_B4": st, "band_B5": "NG",
            "cluster": ea,
            "weight": w.astype(float),
            "wave": wave_yr,
            "geo_ea": ea,
            "geo_lga": lga,
            "geo_state": st,
            "geo_national": "NG",
        })

    rec = pd.concat([
        make_side("rent", "owner_hypothetical", own["rent_m"] * 12.0),
        make_side("price", "self_report", own["value"]),
    ], ignore_index=True)
    rec = rec.drop_duplicates(subset=["obs_id"]).reset_index(drop=True)
    cfg = load_config(SLUG)
    validate_records(rec, cfg)
    rec.to_parquet(OUT, index=False)
    print(f"[{SLUG}] Wrote {len(rec):,} records ({len(own):,} owner-waves, {own['hhid'].nunique():,} hhids) -> {OUT}")
    return OUT


if __name__ == "__main__":
    build()
