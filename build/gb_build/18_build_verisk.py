# build_verisk.py -- 2026-11-18. Verisk UKBuildings (Edition 19, via EDINA Digimap) to one attribute row per UPRN.
# Input: zip orders in D:/Housing Data/gb_digimap/raw/verisk/ (one GeoPackage per 200 km BNG tile; layer UKBuildings_19).
# Each tile is processed once into D:/Housing Data/gb_digimap/tiles/<order>.parquet (attributes only, no geometry) and
# the extracted GeoPackage is deleted to save disk; rerun after new orders arrive and only new tiles are processed.
# Output: D:/Housing Data/gb_digimap/verisk_uprn.parquet, one row per UPRN (largest premise area if several buildings).
# Licence: educational use only, no third-party sharing; do not copy outputs into the replication package.
import glob, os, re, sqlite3, zipfile
import pandas as pd

import config
ROOT = (config.RAW / 'gb_digimap').as_posix()
RAW, TILES, TMP = f'{ROOT}/raw/verisk', f'{ROOT}/tiles', f'{ROOT}/tmp'
os.makedirs(TILES, exist_ok=True); os.makedirs(TMP, exist_ok=True)
KEEP = ['uprn', 'uprn_count', 'verisk_building_id', 'premise_age', 'premise_year', 'premise_use', 'premise_type',
        'premise_floor_count', 'bungalow', 'flat_conversion', 'height', 'premise_area', 'building_area', 'gross_area',
        'basement', 'listed_grade', 'bathroom_count', 'bedroom_count', 'reception_room_count', 'roof_type', 'wall_type',
        'substructure_type', 'energy_efficiency_rating', 'glazing_type', 'wall_construction_type', 'extension_count',
        'habitable_rooms', 'open_fireplaces', 'floor_type', 'main_heating_fuel', 'site_area', 'site_non_built_area',
        'site_building_count', 'distance_water', 'map_simple_use']

for z in sorted(glob.glob(f'{RAW}/*.zip')):
    order = re.search(r'(\d{7})\.zip$', z).group(1)
    out = f'{TILES}/{order}.parquet'
    if os.path.exists(out):
        continue
    with zipfile.ZipFile(z) as zf:
        g = [n for n in zf.namelist() if n.endswith('.gpkg')]
        if not g:
            print('no gpkg in', z); continue
        zf.extract(g[0], TMP)
    path = os.path.join(TMP, g[0])
    con = sqlite3.connect(path)
    layer = con.execute("select table_name from gpkg_contents where data_type='features'").fetchone()[0]
    cols = [r[1] for r in con.execute(f"pragma table_info('{layer}')")]
    use = [c for c in KEEP if c in cols]
    df = pd.read_sql(f"select {', '.join(use)} from '{layer}' where uprn is not null", con)
    con.close(); os.remove(path)
    df['order'] = order
    df.to_parquet(out, index=False)
    print(order, len(df), flush=True)

V = pd.concat([pd.read_parquet(f) for f in glob.glob(f'{TILES}/*.parquet')], ignore_index=True)
V['uprn'] = pd.to_numeric(V.uprn, errors='coerce').astype('Int64')
V = V.dropna(subset=['uprn']).sort_values('premise_area', ascending=False).drop_duplicates('uprn')
V.to_parquet(f'{ROOT}/verisk_uprn.parquet', index=False)
print('UPRNs', len(V), 'tiles', V.order.nunique())
