"""Adapter: Bulgaria Integrated Household Survey (World Bank, 1995/1997/2001) -> std/SPEC.md."""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pyreadstat

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "std"))
from common import validate_records, load_config, RECORDS_DIR  # noqa: E402

SLUG = "bulgaria_ihs"
RAW = Path("D:/Housing Data/bg_wb_ihs/raw/extracted")
OUT = RECORDS_DIR / f"{SLUG}.parquet"


def _rd(p: Path) -> pd.DataFrame:
    d = pyreadstat.read_dta(str(p))[0].drop_duplicates()
    dup = d["hhnumber"].duplicated(keep=False)
    return d[~dup].copy()


def _load_9597(y: int) -> pd.DataFrame:
    f = RAW / str(y)
    d = _rd(f / "FILE07V0.dta").merge(_rd(f / "FILE08V0.dta"), on="hhnumber", how="left")
    s = _rd(f / "STRATA.dta")
    ucol = "loc_type" if "loc_type" in s.columns else "loc_ty"
    s["urban"] = (s[ucol] == 1).astype(int)
    d = d.merge(s[["hhnumber", "urban"]], on="hhnumber", how="left")
    hh = d["hhnumber"].astype("Int64")
    d["wave_year"] = y
    d["dwell_id"] = "BG9597:" + (hh // 10).astype(str)
    d["psu_id"] = f"{y}_" + (hh // 1000).astype(str)
    d["prov_ur"] = "P" + (hh // 100000).astype(str) + "_U" + d["urban"].fillna(0).astype(int).astype(str)
    return d


def _load_01() -> pd.DataFrame:
    f = RAW / "2001/BGR_2001_IHS_v01_M_STATA8"
    d = _rd(f / "R4.dta")
    s = _rd(f / "Strata.dta")
    ucol = "loc_type" if "loc_type" in s.columns else ("urban" if "urban" in s.columns else None)
    if ucol:
        s["urban"] = (s[ucol] == 1).astype(int)
    else:
        s["urban"] = 0
    keep_s = ["hhnumber", "urban"] + [c for c in ["clust", "region", "oversample"] if c in s.columns]
    d = d.merge(s[keep_s], on="hhnumber", how="left")
    if "oversample" in d.columns:
        d = d[d["oversample"].fillna(0) == 0].copy()
    hh = d["hhnumber"].astype("Int64")
    d["wave_year"] = 2001
    d["dwell_id"] = "BG01:" + hh.astype(str)
    c_id = d["clust"].fillna(-1).astype(int).astype(str) if "clust" in d.columns else (hh // 100).astype(str)
    d["psu_id"] = "2001_" + c_id
    r_id = d["region"].fillna(-1).astype(int).astype(str) if "region" in d.columns else "0"
    d["prov_ur"] = "P" + r_id + "_U" + d["urban"].fillna(0).astype(int).astype(str)
    return d


def build() -> Path:
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.concat([_load_9597(1995), _load_9597(1997), _load_01()], ignore_index=True)
    for c in ["val_dwng", "val_rent", "area_dw", "n_rooms", "age_dwng", "rent_sta", "typ_dwng"]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    own = df[(df["rent_sta"] == 1) & (df["val_dwng"] > 0) & (df["val_rent"] > 0)].copy()
    per = own["wave_year"].astype(int).astype(str)
    dt = pd.to_datetime(per + "-07-01")
    ptype = np.where(own.get("typ_dwng", pd.Series(np.nan, index=own.index)) == 1, "house",
            np.where(own.get("typ_dwng", pd.Series(np.nan, index=own.index)) == 2, "flat", "other"))
    fa = own["area_dw"].where(own["area_dw"] > 0)
    rm = own["n_rooms"].where(own["n_rooms"] > 0)
    byr = (own["wave_year"] - own["age_dwng"]).where(own["age_dwng"].between(0, 200))

    def make_side(side: str, concept: str, vals: pd.Series) -> pd.DataFrame:
        return pd.DataFrame({
            "dataset": SLUG,
            "obs_id": own["dwell_id"] + ":" + per + ":" + side[0],
            "object_id": own["dwell_id"],
            "object_level": "survey_dwelling",
            "side": side,
            "concept": concept,
            "date": dt,
            "period": per,
            "value_nominal": vals.astype(float),
            "deposit_nominal": np.nan,
            "value_real": np.nan,
            "currency": "BGN",
            "type": ptype,
            "floor_area_m2": fa.astype(float),
            "bedrooms": np.nan,
            "rooms": rm.astype(float),
            "built_year": byr.astype(float),
            "floor_level": np.nan,
            "new_build": False,
            "flag_regulated": False,
            "flag_social": False,
            "flag_nonstandard_let": False,
            "flag_renewal": False,
            "band_B1": None, "band_B2": None, "band_B3": None, "band_B4": None, "band_B5": None,
            "cluster": own["psu_id"].astype(str),
            "weight": 1.0,
            "wave": per,
            "psu": own["psu_id"].astype(str),
            "geo_psu": own["psu_id"].astype(str),
            "geo_province_ur": own["prov_ur"].astype(str),
            "geo_national": "BG",
        })

    rec = pd.concat([
        make_side("rent", "owner_hypothetical", own["val_rent"] * 12.0),
        make_side("price", "self_report", own["val_dwng"]),
    ], ignore_index=True)
    cfg = load_config(SLUG)
    validate_records(rec, cfg)
    rec.to_parquet(OUT, index=False)
    print(f"[{SLUG}] Wrote {len(rec):,} records ({len(own):,} owner-waves) -> {OUT}")
    return OUT


if __name__ == "__main__":
    build()
