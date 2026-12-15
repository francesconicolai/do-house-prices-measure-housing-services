# Adapter: Brazil FipeZAP Residential Sales and Asking Rents by City (Tier 3, area).
# Pairs monthly residential sale price per m2 (Venda, R$/m2) and asking rent per m2
# (Locacao, R$/m2 * 12 annualized) across Brazilian cities from fipezap-serieshistoricas.xlsx.
# Run from project root: py std/adapters/br_fipezap.py
from __future__ import annotations

import os
import sys
from pathlib import Path
import openpyxl
import numpy as np
import pandas as pd

STD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STD))
import common as cm  # noqa: E402
from adapters.us_rhfs2024 import empty_records, finish  # noqa: E402

RAW_DIR = Path(os.environ.get("HPM_RAW", r"D:\Housing Data"))
RAW_XLSX = RAW_DIR / "br_fipezap" / "raw" / "fipezap-serieshistoricas.xlsx"

# Map Brazilian cities in FipeZAP to their state (UF) for regional FE / clustering
CITY_STATE = {
    "São Paulo": "SP", "Barueri": "SP", "Campinas": "SP", "Diadema": "SP",
    "Guarujá": "SP", "Guarulhos": "SP", "Osasco": "SP", "Praia Grande": "SP",
    "Ribeirão Preto": "SP", "Santo André": "SP", "Santos": "SP",
    "São Bernardo do Campo": "SP", "São Caetano do Sul": "SP",
    "São José do Rio Preto": "SP", "São José dos Campos": "SP", "São Vicente": "SP",
    "Rio de Janeiro": "RJ", "Niterói": "RJ",
    "Belo Horizonte": "MG", "Betim": "MG", "Contagem": "MG",
    "Porto Alegre": "RS", "Canoas": "RS", "Caxias do Sul": "RS",
    "Novo Hamburgo": "RS", "Pelotas": "RS", "Santa Maria": "RS", "São Leopoldo": "RS",
    "Curitiba": "PR", "Londrina": "PR", "São José dos Pinhais": "PR",
    "Florianópolis": "SC", "Balneário Camboriú": "SC", "Blumenau": "SC",
    "Itajaí": "SC", "Itapema": "SC", "Joinville": "SC", "São José": "SC",
    "Vitória": "ES", "Vila Velha": "ES",
    "Brasília": "DF", "Goiânia": "GO", "Campo Grande": "MS", "Cuiabá": "MT",
    "Aracaju": "SE", "Fortaleza": "CE", "João Pessoa": "PB", "Maceió": "AL",
    "Natal": "RN", "Recife": "PE", "Salvador": "BA", "São Luís": "MA",
    "Teresina": "PI", "Jaboatão dos Guararapes": "PE",
    "Belém": "PA", "Manaus": "AM",
}


def _to_float(v):
    if v is None or v == "." or v == "":
        return np.nan
    try:
        return float(v)
    except Exception:
        return np.nan


def build():
    wb = openpyxl.load_workbook(RAW_XLSX, data_only=True, read_only=True)
    city_sheets = [s for s in wb.sheetnames if s not in ("Resumo", "Aux", "Índice FipeZAP")]

    rows = []
    for city in city_sheets:
        ws = wb[city]
        state = CITY_STATE.get(city, "OT")
        for i, r in enumerate(ws.iter_rows(values_only=True)):
            if i < 4 or len(r) < 38:
                continue
            dt_val = r[1]
            if dt_val is None:
                continue
            dt = pd.to_datetime(dt_val, errors="coerce")
            if pd.isna(dt):
                continue
            p_m2 = _to_float(r[17])  # Venda Preco medio R$/m2 Total
            r_m2 = _to_float(r[37])  # Locacao Preco medio R$/m2 Total
            if np.isfinite(p_m2) and p_m2 > 0 and np.isfinite(r_m2) and r_m2 > 0:
                rows.append({
                    "city": city,
                    "state": state,
                    "year": int(dt.year),
                    "p_m2": p_m2,
                    "r_m2_ann": r_m2 * 12.0,
                })
    wb.close()

    df = pd.DataFrame(rows)
    # Annual city means (require >= 6 months observed in that year)
    ann = (
        df.groupby(["city", "state", "year"], as_index=False)
        .agg(p_m2=("p_m2", "mean"), r_m2_ann=("r_m2_ann", "mean"), n_months=("p_m2", "size"))
    )
    ann = ann[ann["n_months"] >= 6].reset_index(drop=True)
    # Keep 2019-2025 where broad city coverage exists
    ann = ann[(ann["year"] >= 2019) & (ann["year"] <= 2025)].reset_index(drop=True)

    # Build paired area records with non-overlapping lag IV (t-2 year)
    lag = ann[["city", "year", "p_m2", "r_m2_ann"]].copy()
    lag["year"] = lag["year"] + 2
    lag = lag.rename(columns={"p_m2": "p_lag2", "r_m2_ann": "r_lag2"})
    ann = ann.merge(lag, on=["city", "year"], how="left")

    n = len(ann)
    r_rec = empty_records(n)
    p_rec = empty_records(n)
    for rec, side, concept, val_col, lag_col in [
        (r_rec, "rent", "asking", "r_m2_ann", "r_lag2"),
        (p_rec, "price", "asking", "p_m2", "p_lag2"),
    ]:
        rec["dataset"] = "br_fipezap"
        rec["obs_id"] = [f"brfz_{side[0]}_{i}" for i in range(n)]
        rec["object_id"] = [f"{c}" for c in ann["city"]]
        rec["object_level"] = "cell"
        rec["area_level"] = "city"
        rec["side"] = side
        rec["concept"] = concept
        rec["concept_detail"] = "fipezap_asking_m2"
        rec["source"] = "fipezap"
        rec["segment"] = "all"
        rec["type"] = "all"
        rec["period"] = ann["year"].astype(str)
        rec["period_kind"] = "year"
        rec["wave"] = ann["year"].astype(str)
        rec["date"] = pd.to_datetime(ann["year"].astype(str) + "-07-01")
        rec["unit_of_measure"] = "per_m2"
        rec["statistic"] = "mean"
        rec["currency"] = "BRL"
        rec["value_nominal"] = ann[val_col].astype(float)
        rec["value_log"] = np.log(ann[val_col].astype(float))
        rec["value_log_mean"] = np.log(ann[val_col].astype(float))
        rec["quality_adjustment"] = "none"
        rec["n_underlying"] = ann["n_months"].astype(float)
        rec["n_kind"] = "months"
        rec["geo_city"] = ann["city"]
        rec["geo_state"] = ann["state"]
        rec["geo_national"] = "BRA"
        rec["cluster"] = ann["city"]
        rec["x_main"] = True
        rec["x_row_role"] = "main"
        rec["tlag_A"] = np.log(ann[val_col].astype(float))
        rec["tlag_B"] = np.where(ann[lag_col] > 0, np.log(ann[lag_col].astype(float)), np.nan)
        rec["tlag_method"] = "lag_2yr"
        rec["tlag_n_A"] = ann["n_months"].astype(float)
        rec["tlag_n_B"] = np.where(ann[lag_col] > 0, 12.0, np.nan)
        rec["weight"] = 1.0
        rec["flag_regulated"] = False
        rec["flag_social"] = False
        rec["flag_mixed_segment"] = False
        rec["flag_exclude_summary"] = False
        rec["flag_benefit_selected"] = False
        rec["flag_rent_cap"] = False

    out_df = pd.concat([r_rec, p_rec], ignore_index=True)
    out_path, meta = finish(
        out_df,
        slug="br_fipezap",
        iso3="BRA",
        adapter_version="1.0",
        sources={"raw_xlsx": str(RAW_XLSX), "sha256": cm.file_sha256(RAW_XLSX)},
        dropped={},
        extra_meta={
            "cities_total": int(ann["city"].nunique()),
            "cities_2025": int(ann.loc[ann["year"] == 2025, "city"].nunique()),
            "states": int(ann["state"].nunique()),
            "years": sorted(ann["year"].unique().tolist()),
        },
    )
    print(f"Wrote {out_path} ({meta['rows']} rows), cities={ann['city'].nunique()}, 2025 cities={ann.loc[ann['year']==2025, 'city'].nunique()}, errors={meta['validation']['errors']}")


if __name__ == "__main__":
    build()
