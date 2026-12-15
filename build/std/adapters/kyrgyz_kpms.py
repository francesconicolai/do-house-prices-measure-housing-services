"""Adapter: Kyrgyz Poverty Monitoring Survey (KPMS) 1997-1998 -> std/SPEC.md common records."""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pyreadstat

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "std"))
from common import validate_records, load_config, RECORDS_DIR  # noqa: E402

SLUG = "kyrgyz_kpms"
RAW = Path("D:/Housing Data/kg_wb_kpms/raw/extracted")
OUT = RECORDS_DIR / f"{SLUG}.parquet"
UNIT = {3: 30.0, 4: 4.0, 5: 1.0, 6: 1.0 / 3.0, 7: 1.0 / 6.0, 8: 1.0 / 12.0}
FX = {1997: 17.4, 1998: 20.8}


def _rd(rel: str, **kw) -> pd.DataFrame:
    df, _ = pyreadstat.read_dta(str(RAW / rel), encoding="cp866", **kw)
    num = df.select_dtypes("number").columns
    df[num] = df[num].mask(df[num] > 1e90)
    return df


def _is_nines(x: pd.Series) -> pd.Series:
    s = x.dropna().astype("int64").astype(str)
    out = pd.Series(False, index=x.index)
    out[s.index] = s.str.fullmatch(r"9{4,}")
    return out


def build() -> Path:
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    frames = []
    for year in (1997, 1998):
        if year == 1997:
            h = _rd("1997/SEC02AB1.DTA")
            m = {"v02b01": "own_q1", "v02b11": "value", "v02b12a": "r_amt", "v02b12b": "r_cur", "v02b12c": "r_unit",
                 "v02a02": "rooms", "v02a05": "area", "v02a06": "built"}
            w = _rd("1997/EXPEND97.DTA", usecols=["fprimary", "expfact"]).drop_duplicates("fprimary")
        else:
            h = _rd("1998/SECT02AB.DTA")
            m = {"b0201": "own_q1", "b0211": "value", "b0212a": "r_amt", "b0212b": "r_cur", "b0212c": "r_unit",
                 "a0202": "rooms", "a0205": "area", "a0206": "built"}
            w = _rd("1998/EXPEND98.DTA", usecols=["fprimary", "expfact"]).drop_duplicates("fprimary")
        d = h[["fprimary"] + list(m)].rename(columns=m)
        for c in m.values():
            d[c] = pd.to_numeric(d[c], errors="coerce")
        d = d.merge(w, on="fprimary", how="left")
        d["year"] = year
        fp = d["fprimary"].astype("int64").astype(str)
        d["oblast"] = "OB_" + fp.str[0]
        d["psu"] = f"{year}_" + (fp.str[:4] if year == 1997 else fp.str[:7])
        frames.append(d)

    d = pd.concat(frames, ignore_index=True)
    for c in ["value", "r_amt"]:
        d.loc[_is_nines(d[c]) | (d[c] <= 0), c] = np.nan
    d["rent_m"] = d["r_amt"] * d["r_unit"].map(UNIT) * np.where(d["r_cur"] == 2, d["year"].map(FX), 1.0)
    own = d[(d["own_q1"] == 1) & (d["value"] > 0) & (d["rent_m"] > 0)].copy()
    ratio = own["rent_m"] / own["value"]
    own = own[ratio.between(0.001, 0.2)].copy()

    oid = "KG:" + own["year"].astype(str) + "_" + own["fprimary"].astype("int64").astype(str)
    per = own["year"].astype(str)
    dt = pd.to_datetime(per + "-10-01")
    fa = own["area"].where(lambda s: s.between(5, 1000))
    rm = own["rooms"].where(lambda s: s.between(1, 30))
    yb = own["built"].where(lambda s: s.between(1850, 1999))
    w = pd.to_numeric(own["expfact"], errors="coerce").fillna(1.0).clip(lower=1e-6)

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
            "currency": "KGS",
            "type": "house",
            "floor_area_m2": fa.astype(float),
            "bedrooms": np.nan,
            "rooms": rm.astype(float),
            "built_year": yb.astype(float),
            "floor_level": np.nan,
            "new_build": False,
            "flag_regulated": False,
            "flag_social": False,
            "flag_nonstandard_let": False,
            "flag_renewal": False,
            "band_B1": own["psu"], "band_B2": None, "band_B3": own["oblast"], "band_B4": None, "band_B5": "KG",
            "cluster": own["psu"],
            "weight": w.astype(float),
            "wave": per,
            "geo_psu": own["psu"],
            "geo_oblast": own["oblast"],
            "geo_national": "KG",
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
