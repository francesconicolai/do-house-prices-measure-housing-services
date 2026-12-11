"""Adapter: Georgia IHS/HIES (Geostat, 2009-2025) -> std/SPEC.md common records."""
from __future__ import annotations

import glob
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pyreadstat

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "std"))
from common import validate_records, load_config, RECORDS_DIR, SCHEMA  # noqa: E402

SLUG = "georgia_ihs"
RAW = Path("D:/Housing Data/ge_geostat_ihs/raw/extracted")
OUT = RECORDS_DIR / f"{SLUG}.parquet"


def _sav(y: int, name: str) -> str:
    g = glob.glob(str(RAW / f"{y} DB/{name}.sav")) + glob.glob(str(RAW / f"{y}/{y} DB/{name}.sav"))
    if not g:
        raise FileNotFoundError(f"{y} {name}")
    return g[0]


def build() -> Path:
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    frames = []
    for y in range(2009, 2026):
        a, _ = pyreadstat.read_sav(_sav(y, "tblshinda01"))
        s, _ = pyreadstat.read_sav(_sav(y, "sysschedule"))
        d = a.merge(s, on="UID", how="left")
        d["file_year"] = y
        keep = [c for c in ["UID", "DiaryID", "RegNo", "UrbanOrRural", "Weights", "OwnerOfHome",
                            "SellingPrice", "Rent", "WholeS", "HowManyRooms", "file_year"] if c in d.columns]
        frames.append(d[keep])
    df = pd.concat(frames, ignore_index=True)
    # One first-interview record per household DiaryID
    df = df.sort_values(["DiaryID", "file_year", "UID"]).drop_duplicates("DiaryID", keep="first")
    df["SellingPrice"] = pd.to_numeric(df["SellingPrice"], errors="coerce")
    df["Rent"] = pd.to_numeric(df["Rent"], errors="coerce")
    df.loc[df["SellingPrice"].isin([998, 999]) | (df["SellingPrice"] <= 0), "SellingPrice"] = np.nan
    df.loc[df["Rent"].isin([998, 999]) | (df["Rent"] <= 0), "Rent"] = np.nan
    own = df[(df["OwnerOfHome"] == 1) & df["SellingPrice"].notna() & df["Rent"].notna()].copy()

    oid = "GE:" + own["DiaryID"].astype("Int64").astype(str)
    per = own["file_year"].astype(int).astype(str)
    dt = pd.to_datetime(per + "-07-01")
    reg = "R" + own["RegNo"].fillna(-1).astype(int).astype(str)
    ur = "U" + own["UrbanOrRural"].fillna(-1).astype(int).astype(str)
    reg_ur = reg + "_" + ur
    w = pd.to_numeric(own["Weights"], errors="coerce").fillna(1.0).clip(lower=1e-6)
    fa = pd.to_numeric(own["WholeS"], errors="coerce").where(lambda s: s > 0)
    rm = pd.to_numeric(own["HowManyRooms"], errors="coerce").where(lambda s: s > 0)

    def make_side(side: str, concept: str, vals: pd.Series) -> pd.DataFrame:
        out = pd.DataFrame({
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
            "currency": "GEL",
            "type": "house",
            "floor_area_m2": fa.astype(float),
            "bedrooms": np.nan,
            "rooms": rm.astype(float),
            "built_year": np.nan,
            "floor_level": np.nan,
            "new_build": False,
            "flag_regulated": False,
            "flag_social": False,
            "flag_nonstandard_let": False,
            "flag_renewal": False,
            "band_B1": None, "band_B2": None, "band_B3": None, "band_B4": None, "band_B5": None,
            "cluster": reg_ur,
            "weight": w.astype(float),
            "wave": per,
            "geo_region_ur": reg_ur,
            "geo_region": reg,
            "geo_national": "GE",
        })
        return out

    rec = pd.concat([
        make_side("rent", "owner_hypothetical", own["Rent"] * 12.0),
        make_side("price", "self_report", own["SellingPrice"]),
    ], ignore_index=True)
    cfg = load_config(SLUG)
    validate_records(rec, cfg)
    rec.to_parquet(OUT, index=False)
    print(f"[{SLUG}] Wrote {len(rec):,} records ({len(own):,} owner dwellings) -> {OUT}")
    return OUT


if __name__ == "__main__":
    build()
