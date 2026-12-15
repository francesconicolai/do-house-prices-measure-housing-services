"""Adapter: Colombia DANE ECV 2024 -> std/SPEC.md common records."""
from __future__ import annotations

import sys
import zipfile
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "std"))
from common import validate_records, load_config, RECORDS_DIR  # noqa: E402

SLUG = "colombia_ecv"
RAW = Path("D:/Housing Data/co_dane_ecv_2024/raw")
OUT = RECORDS_DIR / f"{SLUG}.parquet"


def _read_zip_csv(zname: str) -> pd.DataFrame:
    with zipfile.ZipFile(RAW / zname) as zf:
        cname = [n for n in zf.namelist() if n.lower().endswith(".csv")][0]
        with zf.open(cname) as f:
            return pd.read_csv(f, sep=None, engine="python")


def build() -> Path:
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    ten = _read_zip_csv("DBF-ENCV-Tenencia_financiacion_vivienda_ocupa_hogar-2024.zip")
    viv = _read_zip_csv("DBF-ENCV-Datos_vivienda-2024.zip")

    viv_cols = [c for c in ["DIRECTORIO", "SECUENCIA_ENCUESTA", "P1_DEPARTAMENTO", "P1_MUNICIPIO", "REGION", "CLASE", "P1070"] if c in viv.columns]
    viv_u = viv[viv_cols].drop_duplicates(subset=["DIRECTORIO"], keep="first")
    df = ten.merge(viv_u, on="DIRECTORIO", how="left", suffixes=("", "_viv"))

    for c in ["P5095", "P5110", "P5130", "FEX_C", "P1070"]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")

    # Owners (P5095 in {1: fully paid, 2: paying mortgage}) with positive sale price P5110 and hypothetical rent P5130
    own = df[df["P5095"].isin([1, 2]) & (df["P5110"] > 0) & (df["P5130"] > 0)].copy()
    # Standard survey protocol trim: monthly rent / value in [0.001, 0.2]
    ratio = own["P5130"] / own["P5110"]
    own = own[ratio.between(0.001, 0.2)].copy()

    oid = "CO:" + own["DIRECTORIO"].astype("Int64").astype(str) + "_" + own["SECUENCIA_ENCUESTA"].astype("Int64").astype(str)
    per = pd.Series("2024", index=own.index)
    dt = pd.to_datetime("2024-07-01")
    dpto = "D" + own["P1_DEPARTAMENTO"].fillna(-1).astype(int).astype(str).str.zfill(2)
    mpio = dpto + "_" + own["P1_MUNICIPIO"].fillna(-1).astype(int).astype(str).str.zfill(3)
    reg = "R" + own["REGION"].fillna(-1).astype(int).astype(str)
    # P1070: 1 house, 2 apartment, else other
    dtype = own["P1070"].map({1: "house", 2: "flat"}).fillna("other")
    w = own["FEX_C"].fillna(1.0).clip(lower=1e-6)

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
            "currency": "COP",
            "type": dtype.astype(str),
            "floor_area_m2": np.nan,
            "bedrooms": np.nan,
            "rooms": np.nan,
            "built_year": np.nan,
            "floor_level": np.nan,
            "new_build": False,
            "flag_regulated": False,
            "flag_social": False,
            "flag_nonstandard_let": False,
            "flag_renewal": False,
            "band_B1": None, "band_B2": mpio, "band_B3": dpto, "band_B4": reg, "band_B5": "CO",
            "cluster": mpio,
            "weight": w.astype(float),
            "wave": per,
            "geo_municipality": mpio,
            "geo_department": dpto,
            "geo_region": reg,
            "geo_national": "CO",
        })

    rec = pd.concat([
        make_side("rent", "owner_hypothetical", own["P5130"] * 12.0),
        make_side("price", "self_report", own["P5110"]),
    ], ignore_index=True)
    cfg = load_config(SLUG)
    validate_records(rec, cfg)
    rec.to_parquet(OUT, index=False)
    print(f"[{SLUG}] Wrote {len(rec):,} records ({len(own):,} owner dwellings) -> {OUT}")
    return OUT


if __name__ == "__main__":
    build()
