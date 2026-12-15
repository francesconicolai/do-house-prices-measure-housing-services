"""Appendix Figure A.1: Global rent-and-price data coverage by highest available tier.

Precedence rule: Tier 1 > Tier 2 > Tier 3 (countries with multiple tiers are
colored by their highest available tier).

Outputs (controlled by code/00_config.py):
  - out/data_coverage_by_country.csv
  - paper/figures/figureA1_data_coverage_map.pdf
  - paper/figures/figureA1_data_coverage_map.png

Usage (from replication_package/):
  py code/04_exhibits/07_figureA1_data_coverage_map.py
"""

from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
from matplotlib.collections import PatchCollection
from matplotlib.patches import Polygon as MplPolygon
import numpy as np
import pandas as pd

# Import central replication_package config (zero hardcoded user paths)
CODE_DIR = Path(__file__).resolve().parent.parent
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))
import importlib
cfg = importlib.import_module("00_config")


# ---------------------------------------------------------------------------
# 1. Country-by-tier coverage (precedence: Tier 1 > Tier 2 > Tier 3)
# ---------------------------------------------------------------------------
TIER1_COUNTRIES = {
    "GBR": ("United Kingdom", "gb_zoopla_lr; gb_ehs; gb_mvs2024; gb_was; global_grid_liotta"),
    "USA": ("United States", "us_nyc_firstmover; us_ahs; us_sec_absee; us_ce; us_psid; us_rhfs2024; us_scf_hist; us_sf_rentboard; us_acs_puma"),
    "TWN": ("Taiwan", "taiwan"),
    "KOR": ("South Korea", "korea_seoul"),
    "SGP": ("Singapore", "sg_hdb; sg_ura; global_grid_liotta"),
    "ARE": ("United Arab Emirates", "ae_dubai"),
    "SVN": ("Slovenia", "slovenia_gurs_etn"),
    "ISL": ("Iceland", "iceland_hms"),
    "FRA": ("France", "hist_paris_amsterdam (hist.); fr_carte_loyers; global_grid_liotta"),
    "NLD": ("Netherlands", "hist_paris_amsterdam (hist.); global_grid_liotta"),
}

TIER2_COUNTRIES = {
    "ITA": ("Italy", "italy_shiw; global_grid_liotta"),
    "ESP": ("Spain", "es_bde_eff; spain_area; global_grid_liotta"),
    "CHL": ("Chile", "chile_efh; global_grid_liotta"),
    "MEX": ("Mexico", "mexico_envi_enfih; global_grid_liotta"),
    "IDN": ("Indonesia", "indonesia_ifls; global_grid_liotta"),
    "ZAF": ("South Africa", "south_africa_nids; global_grid_liotta"),
    "URY": ("Uruguay", "uy_efhu; global_grid_liotta"),
    "GEO": ("Georgia", "georgia_ihs"),
    "BGR": ("Bulgaria", "bulgaria_ihs; bg_sofiaplan; global_grid_liotta"),
    "GMB": ("Gambia", "gambia_ihs"),
    "PSE": ("Palestine", "palestine_pecs"),
    "TJK": ("Tajikistan", "tajikistan_tlss"),
    "COL": ("Colombia", "colombia_ecv; global_grid_liotta"),
    "KEN": ("Kenya", "kenya_kihbs"),
    "KGZ": ("Kyrgyz Republic", "kyrgyz_kpms"),
    "MWI": ("Malawi", "malawi_ihs"),
    "MMR": ("Myanmar", "myanmar_mplcs"),
    "NGA": ("Nigeria", "nigeria_ghsp"),
    "UGA": ("Uganda", "uganda_unps"),
}

TIER3_COUNTRIES = {
    "PRT": ("Portugal", "pt_ine; global_grid_liotta"),
    "IRL": ("Ireland", "ie_rtb_ppr; global_grid_liotta"),
    "AUS": ("Australia", "anz_area_nsw; anz_area_sa; anz_area_vic; global_grid_liotta"),
    "NZL": ("New Zealand", "anz_area_nz; global_grid_liotta"),
    "FIN": ("Finland", "fi_statfin; global_grid_liotta"),
    "HKG": ("Hong Kong", "hk_rvd; global_grid_liotta"),
    "ISR": ("Israel", "israel_cbs"),
    "NOR": ("Norway", "no_ssb; global_grid_liotta"),
    "LUX": ("Luxembourg", "lu_observatoire"),
    "DEU": ("Germany", "germany_rwi_redx; global_grid_liotta"),
    "ARG": ("Argentina", "latam_listings; global_grid_liotta"),
    "JPN": ("Japan", "jp_mlit_estat"),
    "AUT": ("Austria", "at_statistik"),
    "CAN": ("Canada", "ca_cma_statcan_crea"),
    "SWE": ("Sweden", "se_scb_bo0406_bo0501"),
    "ARM": ("Armenia", "global_grid_liotta"),
    "BEL": ("Belgium", "global_grid_liotta"),
    "BRA": ("Brazil", "global_grid_liotta"),
    "CHN": ("China", "global_grid_liotta"),
    "HRV": ("Croatia", "global_grid_liotta"),
    "CZE": ("Czech Republic", "global_grid_liotta"),
    "GRC": ("Greece", "global_grid_liotta"),
    "HUN": ("Hungary", "global_grid_liotta"),
    "IND": ("India", "in_mospi (NSS 76+77); global_grid_liotta"),
    "IRN": ("Iran", "global_grid_liotta"),
    "LVA": ("Latvia", "global_grid_liotta"),
    "MNG": ("Mongolia", "global_grid_liotta"),
    "MAR": ("Morocco", "global_grid_liotta"),
    "PAK": ("Pakistan", "global_grid_liotta"),
    "PER": ("Peru", "global_grid_liotta"),
    "POL": ("Poland", "global_grid_liotta"),
    "ROU": ("Romania", "global_grid_liotta"),
    "RUS": ("Russia", "global_grid_liotta"),
    "CHE": ("Switzerland", "global_grid_liotta"),
    "THA": ("Thailand", "global_grid_liotta"),
    "TUN": ("Tunisia", "global_grid_liotta"),
}

# Small territories marked with circles so they remain visible at 110m scale
SMALL_MARKERS = [
    ("SGP", 103.82, 1.35, 1, "Singapore"),
    ("HKG", 114.17, 22.32, 3, "Hong Kong"),
    ("LUX", 6.13, 49.82, 3, "Luxembourg"),
    ("PSE", 35.23, 31.95, 2, "Palestine"),
]

NE_URL = (
    "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/"
    "master/geojson/ne_110m_admin_0_countries.geojson"
)

# ---------------------------------------------------------------------------
# 2. Robinson projection (Arthur H. Robinson 1974 table)
# ---------------------------------------------------------------------------
_ROB_LAT = np.arange(0, 95, 5, dtype=float)
_ROB_X = np.array([
    1.0000, 0.9986, 0.9954, 0.9900, 0.9822, 0.9730,
    0.9600, 0.9427, 0.9216, 0.8962, 0.8679, 0.8350,
    0.7986, 0.7597, 0.7186, 0.6732, 0.6213, 0.5722, 0.5322,
])
_ROB_Y = np.array([
    0.0000, 0.0620, 0.1240, 0.1860, 0.2480, 0.3100,
    0.3720, 0.4340, 0.4958, 0.5571, 0.6176, 0.6769,
    0.7346, 0.7903, 0.8435, 0.8936, 0.9394, 0.9761, 1.0000,
])


def robinson_project(lon: np.ndarray, lat: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Project (lon, lat) in degrees to Robinson (x, y)."""
    lon = np.asarray(lon, dtype=float)
    lat = np.asarray(lat, dtype=float)
    abs_lat = np.clip(np.abs(lat), 0.0, 90.0)
    plen = np.interp(abs_lat, _ROB_LAT, _ROB_X)
    pdfe = np.interp(abs_lat, _ROB_LAT, _ROB_Y)
    x = 0.8487 * plen * np.radians(lon)
    y = 1.3523 * np.sign(lat) * pdfe
    return x, y


def build_coverage_table() -> pd.DataFrame:
    """Build country-tier table applying Tier 1 > Tier 2 > Tier 3 precedence."""
    rows = []
    seen: set[str] = set()
    for tier, mapping in [(1, TIER1_COUNTRIES), (2, TIER2_COUNTRIES), (3, TIER3_COUNTRIES)]:
        for iso3, (name, datasets) in sorted(mapping.items(), key=lambda kv: kv[1][0]):
            assert iso3 not in seen, f"Duplicate ISO3 {iso3}"
            seen.add(iso3)
            rows.append({
                "iso3": iso3,
                "country": name,
                "highest_tier": tier,
                "datasets": datasets,
            })
    return pd.DataFrame(rows).sort_values(["highest_tier", "country"]).reset_index(drop=True)


def match_iso3(props: dict) -> str:
    """Extract canonical ISO3 code from Natural Earth 110m feature properties."""
    adm0 = props.get("ADM0_A3", "")
    iso = props.get("ISO_A3", "")
    name = props.get("NAME", "")
    if adm0 == "PSX" or name == "Palestine":
        return "PSE"
    if adm0 == "SDS":
        return "SSD"
    if adm0 == "KOS":
        return "XKX"
    if iso and iso != "-99":
        return iso
    return adm0


def load_world_geojson() -> dict:
    """Load cached Natural Earth 110m countries GeoJSON, downloading if absent."""
    candidates = [
        cfg.RAW_DIR / "boundaries" / "ne_110m_admin_0_countries.geojson",
        cfg.OUT_DIR / "ne_110m_admin_0_countries.geojson",
    ]
    for p in candidates:
        if p.exists():
            with open(p, encoding="utf-8") as f:
                return json.load(f)
    target = candidates[0] if cfg.RAW_DIR.exists() else candidates[1]
    target.parent.mkdir(parents=True, exist_ok=True)
    urllib.request.urlretrieve(NE_URL, target)
    with open(target, encoding="utf-8") as f:
        return json.load(f)


def main() -> None:
    df = build_coverage_table()
    out_csv = cfg.OUT_DIR / "data_coverage_by_country.csv"
    df.to_csv(out_csv, index=False)

    tier_by_iso = dict(zip(df["iso3"], df["highest_tier"]))
    world = load_world_geojson()

    # Colorblind-safe publication palette
    colors = {
        1: "#0B3C5D",  # Deep Navy (Tier 1)
        2: "#D55E00",  # Warm Terracotta (Tier 2)
        3: "#56A3A6",  # Muted Teal (Tier 3)
        0: "#E9ECEF",  # Neutral light grey (Unshaded)
    }

    patches_by_tier: dict[int, list[MplPolygon]] = {0: [], 1: [], 2: [], 3: []}
    matched_isos: set[str] = set()

    for feat in world["features"]:
        props = feat["properties"]
        iso3 = match_iso3(props)
        if iso3 == "ATA" or props.get("NAME") == "Antarctica":
            continue

        tier = tier_by_iso.get(iso3, 0)
        if tier > 0:
            matched_isos.add(iso3)

        geom = feat["geometry"]
        polys = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
        for poly in polys:
            exterior = np.asarray(poly[0], dtype=float)
            x, y = robinson_project(exterior[:, 0], exterior[:, 1])
            patches_by_tier[tier].append(MplPolygon(np.column_stack([x, y]), closed=True))

    unmatched = set(tier_by_iso.keys()) - matched_isos - {m[0] for m in SMALL_MARKERS}
    if unmatched:
        print("WARNING: Unmatched ISO3 codes without markers:", sorted(unmatched))

    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica"],
        "axes.edgecolor": "none",
    })

    fig, ax = plt.subplots(figsize=(13.5, 6.2), dpi=300)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    # Subtle Robinson outline
    lats_edge = np.linspace(-60, 84, 200)
    x_left, y_left = robinson_project(np.full_like(lats_edge, -180.0), lats_edge)
    x_right, y_right = robinson_project(np.full_like(lats_edge, 180.0), lats_edge)
    lons_bot = np.linspace(-180, 180, 200)
    x_bot, y_bot = robinson_project(lons_bot, np.full_like(lons_bot, -60.0))
    x_top, y_top = robinson_project(lons_bot, np.full_like(lons_bot, 84.0))
    frame_x = np.concatenate([x_left, x_top, x_right[::-1], x_bot[::-1]])
    frame_y = np.concatenate([y_left, y_top, y_right[::-1], y_bot[::-1]])
    ax.fill(frame_x, frame_y, facecolor="#F8FAFC", edgecolor="#CBD5E1", linewidth=0.7, zorder=0)

    for tier in [0, 3, 2, 1]:
        if not patches_by_tier[tier]:
            continue
        pc = PatchCollection(
            patches_by_tier[tier],
            facecolor=colors[tier],
            edgecolor="#FFFFFF",
            linewidth=0.45,
            zorder=2 + tier,
        )
        ax.add_collection(pc)

    for iso3, lon, lat, tier, _label in SMALL_MARKERS:
        mx, my = robinson_project(np.array([lon]), np.array([lat]))
        ax.scatter(
            mx, my,
            s=46,
            facecolor=colors[tier],
            edgecolor="#FFFFFF",
            linewidth=0.9,
            zorder=10,
        )

    ax.set_xlim(-2.72, 2.72)
    ax.set_ylim(-1.16, 1.38)
    ax.set_aspect("equal")
    ax.axis("off")

    n1 = int((df["highest_tier"] == 1).sum())
    n2 = int((df["highest_tier"] == 2).sum())
    n3 = int((df["highest_tier"] == 3).sum())

    ax.set_title(
        "Global Data Coverage by Tier",
        fontsize=14,
        fontweight="bold",
        color="#111827",
        pad=10,
    )

    legend_handles = [
        mpatches.Patch(facecolor=colors[1], edgecolor="#FFFFFF", linewidth=0.6,
                       label=f"Tier 1: Unit or building-cell microdata ({n1})"),
        mpatches.Patch(facecolor=colors[2], edgecolor="#FFFFFF", linewidth=0.6,
                       label=f"Tier 2: Same-dwelling surveys ({n2})"),
        mpatches.Patch(facecolor=colors[3], edgecolor="#FFFFFF", linewidth=0.6,
                       label=f"Tier 3: Area aggregates & grids ({n3})"),
    ]
    ax.legend(
        handles=legend_handles,
        loc="lower center",
        bbox_to_anchor=(0.5, -0.055),
        ncol=3,
        frameon=False,
        fontsize=10,
        handlelength=1.5,
        handleheight=1.1,
        columnspacing=1.8,
    )

    plt.subplots_adjust(left=0.01, right=0.99, top=0.92, bottom=0.09)

    out_pdf = cfg.FIG_DIR / "figureA1_data_coverage_map.pdf"
    out_png = cfg.FIG_DIR / "figureA1_data_coverage_map.png"
    fig.savefig(out_pdf)
    fig.savefig(out_png, dpi=300)
    plt.close(fig)

    print(f"Saved {out_csv} ({len(df)} rows: T1={n1}, T2={n2}, T3={n3})")
    print(f"Saved {out_pdf} and {out_png}")


if __name__ == "__main__":
    main()
