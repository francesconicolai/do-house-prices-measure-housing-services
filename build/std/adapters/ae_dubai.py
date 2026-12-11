# Adapter ae_dubai (std/SPEC.md sections 2, 9, 10.4, 10.12, 10.13, 10.16, 12.7-12.9): Dubai Ejari rent contracts and DLD
# sale transactions, from third-party public mirrors of Dubai Land Department open data (Dubai Pulse timed out from this
# network). D:/Housing Data/ae_dubai/raw/ejari_20261115/SOURCE.md and MANIFEST_20261115.tsv document every file.
# Writes D:/Housing Analysis/STD_20261114/records/ae_dubai.parquet, ae_dubai_meta.json and std/adapters/ae_dubai_REPORT.md.
#
# Sources used
# - Rents: github_bulk/rent_contracts_20260226.parquet (Ejari snapshot of 2026-02-26, 9,798,685 contract lines; GitHub
#   release dataengineergaurav/rental-market-dynamics-dubai). The 2026 monthly JSONL and daily CSV extracts are not used
#   (SPEC 12.7): they carry no contract number, no property count and no tenant type, so single-property and company-let
#   screens and deduplication against the snapshot are impossible.
# - Sales: historical_sales/dld_sales_transactions.parquet (1,382,848 DLD sales to 2026-11-02; Hugging Face
#   dubairealestatedata, CC BY 4.0; transaction_id unique). Kaggle dld_2024.zip (transactions to 2022-09, truncated at
#   1,048,575 rows, mixes mortgages and gifts) and the two DLD 2026 CSVs (same monthly counts as the historical file
#   for 2026) are overlap checks only (data_registry/_scripts/ae_dubai_overlap.py), not sources (SPEC 12.8).
#
# Definitions
# - Object = DLD area_id + normalised project name + class (flat, villa) + rooms (0 = studio, 1-4, 5+) + floor-area band
#   (object_level 'cell'). Bands: the sg_ura scheme, 10 m2 bands 20-300 with '<20' and '>300' for flats; '<=100', 50 m2
#   bands and '>800' for villas (lower bound inclusive). Rented and sold units are in general different units of the
#   cell. Records without a project name, rooms or a positive floor area keep object_id = obs_id (area estimands only,
#   SPEC 10.8/11.16). The rent side has no building name, so buildings are not used.
# - Rent: annual_amount (the contract's annualised rent; contract_amount pro-rated to 365 days) by contract start date.
#   Ejari 'New' -> contract_new (main); 'Renew' -> contract_stock with flag_renewal True (separate rows, SPEC 10.12).
#   flag_nonstandard_let: company tenant (tenant_type 'Authority') or lease shorter than 330 days (SPEC 10.13, 12.9).
# - Price: ready residential sales (Unit/Flat -> flat, Villa -> house); procedures Sell, Delayed Sell, Sale On Payment
#   Plan, and 2026 ready sales with no procedure label (gateway imports; these code villas as Building/Villa, kept as house). Off-plan, lease-to-own, development registrations, land and
#   whole buildings dropped (SPEC 12.8). Publisher quality bits 1, 2, 8, 16 (price floor, area range, missing core,
#   bad date) dropped; the price-per-area outlier bit 4 is kept (trimming is the engine's job, SPEC 11.18).
# - Geography: geo_project (area_id|project, object-like), geo_area (DLD area_id), geo_emirate ('DXB').
# Run from the project root: py std/adapters/ae_dubai.py
from __future__ import annotations
import json, sys, time
from pathlib import Path
import duckdb
import numpy as np
import pandas as pd

H = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(H / 'std'))
from common import (validate_records, load_config, file_sha256, cpi_deflate, attach_bands, RECORDS_DIR, SCHEMA,  # noqa: E402
                    fwl_residuals, ols_slope, control_matrix, drop_singletons)

ADAPTER_VERSION = '1.0 (2026-11-15)'
SLUG = 'ae_dubai'
RAW = 'D:/Housing Data/ae_dubai/raw/ejari_20261115/'
RENT = RAW + 'github_bulk/rent_contracts_20260226.parquet'
SALE = RAW + 'historical_sales/dld_sales_transactions.parquet'
SNAPSHOT = pd.Timestamp('2026-02-26')
RENT_START_MIN = pd.Timestamp('2010-01-01')
RENT_START_MAX = SNAPSHOT + pd.Timedelta(days=365)   # later starts are erroneous future dates
SHORT_DAYS = 330
GEO = ['geo_project', 'geo_area', 'geo_emirate']
RENT_TYPE = {'Flat': 'flat', 'Studio': 'flat', 'Penthouse': 'flat', 'Villa': 'house', 'Complex Villas': 'house'}
SALE_PROC = ['Sell', 'Delayed Sell', 'Sale On Payment Plan']
BAD_QF = 1 | 2 | 8 | 16
T0 = time.time()


def log(*a):
    print(f'[{time.time() - T0:6.0f}s]', *a, flush=True)


def band_of(area, cls):
    """Floor-area band label (sg_ura scheme): 10 m2 bands for flats, 50 m2 bands for villas."""
    if not np.isfinite(area) or area <= 0: return None
    a = float(area)
    if cls == 'flat':
        if a > 300: return '>300'
        if a < 20: return '<20'
        lo = int(a // 10) * 10
        return f'{lo}-{lo + 10}' if lo < 300 else '>300'
    if a <= 100: return '<=100'
    if a > 800: return '>800'
    lo = int(a // 50) * 50
    return f'{lo}-{lo + 50}' if lo < 800 else '>800'


def norm(s: pd.Series) -> pd.Series:
    s = s.astype('string').str.upper().str.strip().str.replace(r'\s+', ' ', regex=True)
    return s.where(s.str.len() > 0)


def rooms_lab(n: pd.Series) -> pd.Series:
    n = pd.to_numeric(n, errors="coerce").astype("float64")
    return pd.Series(np.where(n.isna(), None, np.where(n >= 5, '5+', n.fillna(0).astype(int).astype(str))), index=n.index, dtype=object)


def objects(df, cls_col='cls'):
    band = [band_of(a, c) for a, c in zip(df.area.values.astype(float), df[cls_col].values)]
    df['band'] = band
    ok = df.proj.notna() & df.rooms.notna() & pd.Series(band, index=df.index).notna() & df.area_id.notna()
    key = df.area_id.astype('Int64').astype(str) + '|' + df.proj.fillna('') + '|' + df[cls_col] + '|r' + df.rooms.fillna('') + '|' + df.band.fillna('')
    df['obj'] = np.where(ok, key, df.obs_id)
    df['obj_kind'] = np.where(ok, 'cell', 'record')
    return df


def build() -> Path:
    cfg = load_config(SLUG)
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    out = RECORDS_DIR / f'{SLUG}.parquet'
    con = duckdb.connect()
    con.sql("set memory_limit='16GB'; set threads=8")
    drops, counts = {}, {}
    # ---------------- rents ----------------
    counts['rent_rows_read'] = con.sql(f"select count(*) from '{RENT}'").fetchone()[0]
    nk = con.sql(f"select count(distinct (contract_id, line_number)) from '{RENT}'").fetchone()[0]
    drops['rent: duplicate contract_id + line_number (SPEC 10.7)'] = counts['rent_rows_read'] - nk
    steps = [("property_usage_en is distinct from 'Residential'", 'rent: usage not Residential'),
             (f"ejari_property_type_en is null or ejari_property_type_en not in ({', '.join(repr(k) for k in RENT_TYPE)})",
              'rent: property type not a dwelling (Flat, Studio, Penthouse, Villa, Complex Villas)'),
             ('no_of_prop is distinct from 1', 'rent: contract covers more than one property (no_of_prop != 1; SPEC 10.16)'),
             (f"contract_start_date is null or contract_start_date < date '{RENT_START_MIN.date()}'", 'rent: start date missing or before 2010 (sparse)'),
             (f"contract_start_date > date '{RENT_START_MAX.date()}'", 'rent: start date more than a year after the 2026-02-26 snapshot (erroneous future date)'),
             ('contract_end_date is null or contract_end_date <= contract_start_date', 'rent: end date missing or not after start'),
             ('annual_amount is null or annual_amount <= 0', 'rent: annual amount missing or non-positive'),
             ("contract_reg_type_en is null or contract_reg_type_en not in ('New', 'Renew')", 'rent: registration type not New/Renew')]
    where = []
    base = f"(select * from '{RENT}' qualify row_number() over (partition by contract_id, line_number order by contract_id) = 1)"
    for cond, lab in steps:
        n = con.sql(f"select count(*) from {base} where {' and '.join(['true'] + [f'not coalesce(({c}), true)' for c in where])} and coalesce(({cond}), true)").fetchone()[0]
        drops[lab] = int(n); where.append(cond)
    W = ' and '.join(f'not coalesce(({c}), true)' for c in where)
    R = con.sql(f"""select contract_id, line_number, contract_reg_type_en reg, contract_start_date "start", contract_end_date "end",
                    contract_amount, annual_amount, is_free_hold, ejari_property_type_en ptype, ejari_property_sub_type_en psub,
                    project_number, project_name_en, master_project_en, area_id, area_name_en, actual_area, tenant_type_en
                    from {base} where {W}""").df()
    log('rent rows kept', len(R))
    assert counts['rent_rows_read'] - sum(v for k, v in drops.items() if k.startswith('rent')) == len(R), 'rent drop counts do not reconcile'
    R['obs_id'] = 'R|' + R.contract_id.astype(str) + '|' + R.line_number.astype(str)
    R['cls'] = R.ptype.map(RENT_TYPE).map({'flat': 'flat', 'house': 'villa'})
    R['type'] = R.ptype.map(RENT_TYPE)
    sub = R.psub.astype('string')
    nb = pd.to_numeric(sub.str.extract(r'^(\d+)\s*bed', expand=False), errors='coerce')
    nb = nb.where(~sub.str.contains('Maid', na=False))   # '2 bed rooms+hall+Maids Room': not a standard room count
    nb = nb.where(~sub.eq('Studio'), 0).where(~R.ptype.eq('Studio'), 0)
    R['rooms'] = rooms_lab(nb)
    R['proj'] = norm(R.project_name_en)
    R['area'] = pd.to_numeric(R.actual_area, errors='coerce')
    R = objects(R)
    R['start'] = pd.to_datetime(R.start); R['end'] = pd.to_datetime(R['end'])
    R['lease_days'] = (R['end'] - R.start).dt.days
    R['company'] = R.tenant_type_en.eq('Authority')
    R['short'] = R.lease_days < SHORT_DAYS
    pr = R.annual_amount / (R.contract_amount * 365.0 / R.lease_days.clip(lower=1))
    counts['rent_annual_vs_prorated_contract_within_5pct'] = float(((pr - 1).abs() <= 0.05).mean())
    counts['rent_annual_equals_contract_amount'] = float(((R.annual_amount - R.contract_amount).abs() < 1).mean())
    counts['rent_lease_days_quantiles_1_25_50_75_99'] = [float(x) for x in R.lease_days.quantile([.01, .25, .5, .75, .99])]
    counts['rent_rows_by_reg_type'] = R.reg.value_counts().to_dict()
    counts['rent_company_tenant_share'] = float(R.company.mean())
    counts['rent_tenant_type_missing_share'] = float(R.tenant_type_en.isna().mean())
    counts['rent_short_lease_share'] = float(R.short.mean())
    counts['rent_with_project_name_share'] = float(R.proj.notna().mean())
    counts['rent_in_cell_objects_share'] = float(R.obj_kind.eq('cell').mean())
    counts['rent_start_after_snapshot_kept'] = int((R.start > SNAPSHOT).sum())
    # ---------------- sales ----------------
    counts['price_rows_read'] = con.sql(f"select count(*) from '{SALE}'").fetchone()[0]
    nk = con.sql(f"select count(distinct transaction_id) from '{SALE}'").fetchone()[0]
    drops['price: duplicate transaction_id (SPEC 10.7)'] = counts['price_rows_read'] - nk
    ssteps = [("reg_type_label is distinct from 'Ready' or coalesce(is_pre_registration, false)", 'price: off-plan (pre-registration) sale (SPEC 12.8)'),
              ("usage_label is distinct from 'Residential'", 'price: usage not Residential'),
              ("not ((property_type_label = 'Unit' and property_sub_type = 'Flat') or property_type_label = 'Villa' or (property_type_label = 'Building' and property_sub_type = 'Villa'))",
               'price: not a flat or villa (land, whole building, hotel unit, office, other sub-types; SPEC 10.16)'),
              (f"not (procedure_name_en in ({', '.join(repr(p) for p in SALE_PROC)}) or (procedure_name_en is null and year(instance_date) >= 2026))",
               'price: procedure not an outright sale (lease to own, development registration, adding land, ...)'),
              (f"(quality_flags & {BAD_QF}) <> 0", 'price: publisher quality flag (price floor, area range, missing core, bad date)'),
              ('price_aed is null or price_aed <= 0 or area_sqm is null or area_sqm <= 0 or instance_date is null', 'price: price, area or date missing/non-positive')]
    where = []
    for cond, lab in ssteps:
        n = con.sql(f"select count(*) from '{SALE}' where {' and '.join(['true'] + [f'not coalesce(({c}), true)' for c in where])} and coalesce(({cond}), true)").fetchone()[0]
        drops[lab] = int(n); where.append(cond)
    W = ' and '.join(f'not coalesce(({c}), true)' for c in where)
    S = con.sql(f"""select transaction_id, instance_date, area_id, area_name_en, project_name, master_project_name, building_name,
                    property_type_label, property_sub_type, rooms_bucket, has_parking, area_sqm, price_aed, procedure_name_en, quality_flags
                    from '{SALE}' where {W}""").df()
    log('price rows kept', len(S))
    assert counts['price_rows_read'] - sum(v for k, v in drops.items() if k.startswith('price')) == len(S), 'price drop counts do not reconcile'
    S['obs_id'] = 'S|' + S.transaction_id.astype(str)
    S['type'] = np.where(S.property_sub_type.eq('Villa') | S.property_type_label.eq('Villa'), 'house', 'flat')
    S['cls'] = np.where(S.type == 'house', 'villa', 'flat')
    S['rooms'] = rooms_lab(S.rooms_bucket)
    S['proj'] = norm(S.project_name)
    S['area'] = pd.to_numeric(S.area_sqm, errors='coerce')
    S = objects(S)
    counts['price_with_project_name_share'] = float(S.proj.notna().mean())
    counts['price_in_cell_objects_share'] = float(S.obj_kind.eq('cell').mean())
    counts['price_psf_outlier_bit_kept'] = int(((S.quality_flags & 4) != 0).sum())
    counts['price_rows_by_procedure'] = S.procedure_name_en.fillna('none (2026 ready)').value_counts().to_dict()
    # ---------------- common records ----------------
    Rr = pd.DataFrame({'obs_id': R.obs_id, 'object_id': R.obj, 'side': 'rent',
                       'concept': np.where(R.reg.eq('New'), 'contract_new', 'contract_stock'), 'date': R.start,
                       'value_nominal': R.annual_amount.astype(float), 'floor_area_m2': R.area.where(R.area > 0),
                       'bedrooms': pd.to_numeric(R.rooms.str.replace('+', '', regex=False), errors='coerce'),
                       'type': R.type, 'flag_nonstandard_let': (R.company | R.short), 'flag_renewal': R.reg.eq('Renew'),
                       'trait_property_class': R.cls, 'trait_property_type_raw': R.ptype, 'trait_property_sub_type_raw': R.psub,
                       'trait_area_band': R.band, 'trait_rooms': R.rooms,
                       'trait_freehold': pd.to_numeric(R.is_free_hold, errors='coerce').map({1: 'freehold', 0: 'non-freehold'}),
                       'trait_parking': None, 'trait_lease_days': R.lease_days.astype(float),
                       'trait_contract_amount': pd.to_numeric(R.contract_amount, errors='coerce').astype(float),
                       'trait_tenant_type': R.tenant_type_en.fillna('unknown'), 'trait_company_let': R.company, 'trait_short_lease': R.short,
                       'trait_project_number': pd.to_numeric(R.project_number, errors='coerce').astype(float),
                       'trait_master_project': norm(R.master_project_en), 'trait_object_kind': R.obj_kind, 'trait_procedure': None,
                       'trait_building_name': None, 'area_id': R.area_id, 'area_name': R.area_name_en, 'proj': R.proj})
    P = pd.DataFrame({'obs_id': S.obs_id, 'object_id': S.obj, 'side': 'price', 'concept': 'transaction',
                      'date': pd.to_datetime(S.instance_date), 'value_nominal': S.price_aed.astype(float),
                      'floor_area_m2': S.area, 'bedrooms': pd.to_numeric(S.rooms.str.replace('+', '', regex=False), errors='coerce'),
                      'type': S.type, 'flag_nonstandard_let': False, 'flag_renewal': None,
                      'trait_property_class': S.cls, 'trait_property_type_raw': S.property_type_label,
                      'trait_property_sub_type_raw': S.property_sub_type, 'trait_area_band': S.band, 'trait_rooms': S.rooms,
                      'trait_freehold': None, 'trait_parking': S.has_parking.map({True: 'parking', False: 'no parking'}),
                      'trait_lease_days': np.nan, 'trait_contract_amount': np.nan, 'trait_tenant_type': None,
                      'trait_company_let': None, 'trait_short_lease': None, 'trait_project_number': np.nan,
                      'trait_master_project': norm(S.master_project_name), 'trait_object_kind': S.obj_kind,
                      'trait_procedure': S.procedure_name_en.fillna('none (2026 ready)'), 'trait_building_name': norm(S.building_name),
                      'area_id': S.area_id, 'area_name': S.area_name_en, 'proj': S.proj})
    df = pd.concat([Rr, P], ignore_index=True)
    del R, S, Rr, P
    aid = pd.to_numeric(df.pop('area_id'), errors='coerce').astype('Int64').astype(str)
    df['geo_area'] = aid.where(aid != '<NA>')
    pj = df.pop('proj')
    df['geo_project'] = (df.geo_area + '|' + pj).where(pj.notna() & df.geo_area.notna())
    df['geo_emirate'] = 'DXB'
    df['trait_area_name'] = df.pop('area_name')
    df['dataset'] = SLUG
    df['object_level'] = 'cell'
    df['currency'] = 'AED'
    df['weight'] = 1.0
    for f in SCHEMA:
        if f not in df.columns:
            df[f] = None
    df['period'] = df.date.dt.year.astype(str) + 'Q' + df.date.dt.quarter.astype(str)
    df['value_real'], cpi_note = cpi_deflate(df.value_nominal, df.period, 'ARE')
    df['flag_regulated'] = False
    df['flag_social'] = False
    for f in ['new_build', 'flag_regulated', 'flag_social', 'flag_nonstandard_let', 'flag_renewal']:
        df[f] = df[f].astype('boolean')
    for f in ['floor_area_m2', 'bedrooms', 'rooms', 'built_year', 'floor_level', 'deposit_nominal', 'value_real']:
        df[f] = pd.to_numeric(df[f], errors='coerce').astype(float)
    for f in ['wave', 'band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5']:
        df[f] = df[f].astype(object).where(df[f].notna(), None)
    for f in [c for c in df.columns if c.startswith('trait_') or c.startswith('geo_')]:
        if df[f].dtype == object or str(df[f].dtype) == 'string':
            df[f] = df[f].astype(object).where(df[f].notna(), None)
    df, band_info = attach_bands(df, SLUG, cfg['admin_levels'])
    df['cluster'] = df[cfg['cluster']]
    vr = validate_records(df, cfg)
    log('validate', vr['warnings'])
    df = df[list(SCHEMA) + GEO + sorted(c for c in df.columns if c.startswith('trait_'))]
    df.to_parquet(out, index=False)
    meta = dict(slug=SLUG, adapter_version=ADAPTER_VERSION, built=time.strftime('%Y-%m-%d %H:%M'),
                source_files=[{'path': p, 'sha256': file_sha256(p)} for p in [RENT, SALE]],
                provenance=('Third-party mirrors of Dubai Land Department open data, not Dubai Pulse. Rents: GitHub release '
                            'dataengineergaurav/rental-market-dynamics-dubai release-2026-02-26 (no licence stated by the mirror; '
                            'DLD open data originally CC BY 4.0 on Dubai Pulse). Sales: Hugging Face dubairealestatedata/'
                            'dubai-real-estate-sales-transactions, CC BY 4.0 (attribution: Dubai Real Estate Data, based on DLD open data).'),
                rows=int(len(df)), rows_by_side={k: int(v) for k, v in df.side.value_counts().items()},
                rows_by_side_concept={f'{a}|{b}': int(v) for (a, b), v in df.groupby(['side', 'concept']).size().items()},
                counts=counts, dropped=drops, cpi=cpi_note, bands=band_info, validation=vr,
                period_range={s: [str(g.date.min().date()), str(g.date.max().date())] for s, g in df.groupby('side')})
    (RECORDS_DIR / f'{SLUG}_meta.json').write_text(json.dumps(meta, indent=1, default=str), encoding='utf-8')
    log('wrote', out, len(df))
    return out


def within_ols(d, cell, ctrl=None):
    d = d.dropna(subset=[cell, 'lr', 'lp']).copy()
    gi = pd.factorize(d[cell])[0]
    d = d[drop_singletons(gi)]
    gi, u = pd.factorize(d[cell])
    C = control_matrix(d, ctrl) if ctrl else np.zeros((len(d), 0))
    r = fwl_residuals({'y': d.lr.values, 'x': d.lp.values}, C, gi, len(u))
    return ols_slope(r['y'], r['x']), len(d), len(u)


def report(path=None):
    path = path or RECORDS_DIR / f'{SLUG}.parquet'
    meta = json.loads((RECORDS_DIR / f'{SLUG}_meta.json').read_text(encoding='utf-8'))
    con = duckdb.connect()
    con.sql("set memory_limit='16GB'; set threads=8")
    rp = path.as_posix()
    q = lambda s: con.sql(s).df()
    L = []
    A = L.append
    A(f'# Adapter report: {SLUG}\n')
    A(f'Adapter version {ADAPTER_VERSION}; built {meta["built"]}. Script `std/adapters/{SLUG}.py`. Records `{rp}` '
      f'({meta["rows"]:,} rows) and `{SLUG}_meta.json`. Raw files and provenance: `D:/Housing Data/ae_dubai/raw/ejari_20261115/SOURCE.md`, '
      '`MANIFEST_20261115.tsv`. Overlap checks: `data_registry/_scripts/ae_dubai_overlap.py` (run with `py -I`).\n')
    A('## Sources, provenance and licences\n')
    for f in meta['source_files']:
        A(f'- `{f["path"]}` sha256 `{f["sha256"]}`')
    A('\n- Rents: Ejari contract snapshot of 2026-02-26 republished on GitHub (dataengineergaurav/rental-market-dynamics-dubai, '
      'release-2026-02-26). A third-party mirror of DLD Ejari open data; the mirror states no licence of its own. DLD open data were '
      'published on Dubai Pulse under CC BY 4.0.')
    A('- Sales: Hugging Face dataset dubairealestatedata/dubai-real-estate-sales-transactions (export of 2026-11-02, '
      'methodology 2.1), CC BY 4.0; attribution "Dubai Real Estate Data (dubairealestatedata.com), based on Dubai Land Department open data". '
      'Not affiliated with DLD.')
    A('- Not used: github_monthly (2026 JSONL, 913,083 rows) and github_daily (60 CSVs, overlapping windows): no contract number, no '
      'property count, no tenant type (SPEC 12.7). huggingface/Rent_Contracts.csv (archived 2023-2025 subset of the same register). '
      'kaggle_2024/dld_2024.zip (Kaggle licence "Other"; transactions truncated at 1,048,575 rows ending 2022-09; 786,475 sales rows, '
      '780,751 of whose ids are in the historical sales file). dld_transactions_2026-01-01_2026-10-25.csv and '
      'dld_browser_20261113/transactions-2026-11-14.csv (DLD 2026 vintages; monthly sale counts within 1 percent of the historical '
      'file except the first days of November; transaction numbers use a different format, so no id-level join). See SPEC 12.8.\n')
    A('## Rows\n')
    A('| side | concept | type | rows | objects | rows in cell objects | first | last |\n|---|---|---|---:|---:|---:|---|---|')
    t = q(f"""select side, concept, type, count(*) n, count(distinct object_id) o, sum((trait_object_kind='cell')::int) c,
               min(date) a, max(date) b from '{rp}' group by all order by 1, 2, 3""")
    for r in t.itertuples():
        A(f'| {r.side} | {r.concept} | {r.type} | {r.n:,} | {r.o:,} | {int(r.c):,} | {r.a:%Y-%m} | {r.b:%Y-%m} |')
    A('\nRent rows by flag (main concept contract_new):\n')
    t = q(f"""select trait_company_let company, trait_short_lease short, count(*) n from '{rp}' where side='rent' and concept='contract_new' group by all order by all""")
    A('| company tenant | lease < 330 days | rows |\n|---|---|---:|')
    for r in t.itertuples():
        A(f'| {r.company} | {r.short} | {r.n:,} |')
    A('\nRows by year:\n')
    t = q(f"""select year(date) y, sum((side='price')::int) p, sum((side='rent' and concept='contract_new')::int) rn,
               sum((side='rent' and concept='contract_stock')::int) rr from '{rp}' group by 1 order by 1""")
    A('| year | price | rent new | rent renewal |\n|---|---:|---:|---:|')
    for r in t.itertuples():
        A(f'| {r.y} | {int(r.p):,} | {int(r.rn):,} | {int(r.rr):,} |')
    A('\n## Dropped and kept rows (in order of application)\n')
    for k, v in meta['dropped'].items():
        A(f'- dropped, {k}: {v:,}')
    for k, v in meta['counts'].items():
        A(f'- {k}: {v}')
    A('\n## Geography and bands\n')
    t = q(f"select " + ', '.join(f"avg(({g} is not null)::int) f_{g}, count(distinct {g}) n_{g}" for g in GEO) + f" from '{rp}'")
    for g in GEO:
        A(f'- `{g}`: {t[f"f_{g}"].iloc[0]:.1%} filled, {int(t[f"n_{g}"].iloc[0]):,} units')
    both = q(f"""select count(*) n from (select geo_area from '{rp}' group by 1 having sum((side='rent')::int) > 0 and sum((side='price')::int) > 0)""").n.iloc[0]
    A(f'- DLD areas with both rent and price records: {both:,}')
    A(f'\nBands: {meta["bands"]}. value_real: {meta["cpi"]}.\n')
    # pairs: each main-concept standard rent with the nearest-date sale of the same cell within 365 days
    con.sql(f"""create table r as select obs_id rid, object_id, date dr, value_nominal vr, type, period, geo_area, floor_area_m2, trait_rooms,
                trait_freehold, coalesce(flag_nonstandard_let, false) fl from '{rp}' where side='rent' and concept='contract_new' and trait_object_kind='cell'""")
    con.sql(f"""create table p as select obs_id pid, object_id, date dp, value_nominal vp, trait_parking from '{rp}'
                where side='price' and trait_object_kind='cell' and object_id in (select object_id from r)""")
    con.sql("""create table m as select r.*, p.pid, p.dp, p.vp, p.trait_parking from r join p using (object_id)
               where abs(datediff('day', r.dr, p.dp)) <= 365
               qualify row_number() over (partition by r.rid order by abs(datediff('day', r.dr, p.dp)), p.pid) = 1""")
    m = con.sql('select * from m').df()
    z = con.sql("""select count(distinct m.rid) n from m join p on p.object_id = m.object_id and p.pid <> m.pid
                   and abs(datediff('day', p.dp, m.dp)) > 365 and abs(datediff('day', p.dp, m.dr)) > 365""").fetchone()[0]
    r2 = con.sql("""select count(distinct m.rid) n from m join r on r.object_id = m.object_id and r.rid <> m.rid
                    and abs(datediff('day', r.dr, m.dr)) >= 180 and not r.fl""").fetchone()[0]
    one = con.sql("select count(*) from (select * from m qualify row_number() over (partition by pid order by abs(datediff('day', dr, dp)), rid) = 1)").fetchone()[0]
    A('## Same-object pairs and instruments (counted here; the engine forms its own)\n')
    A(f'- New-lease rent records with a ready sale of the same cell (area x project x class x rooms x band) within 365 days: '
      f'{len(m):,} records ({(m.type == "flat").sum():,} flat, {(m.type == "house").sum():,} house; {int((~m.fl).sum()):,} standard, '
      f'{int(m.fl.sum()):,} company or short), {m.object_id.nunique():,} cells, {m.pid.nunique():,} distinct sales. '
      f'Keeping one rent per sale (the nearest, engine rule) leaves {one:,} pairs.')
    A(f'- With a price instrument (another sale of the cell > 365 days from both pair dates): {z:,}; with a rent instrument '
      f'(another standard new lease of the cell >= 180 days away): {r2:,}.')
    A('- Instruments are other units of the same cell (no unit identifier on either side).\n')
    m['lr'] = np.log(m.vr); m['lp'] = np.log(m.vp)
    m['aq'] = m.geo_area.astype(str) + '|' + m.period
    m['lsqm'] = np.log(m.floor_area_m2)
    A('## Descriptive OLS slope within cells (sanity check, not a result)\n')
    A('ln annual rent on ln price of the nearest-date same-cell sale within 365 days, rent-record level, standard new leases, no trims, no instrument.\n')
    A('| cell | sample | controls | slope | N | cells |\n|---|---|---|---:|---:|---:|')
    sl = {}
    ms = m[~m.fl]
    for smp, mm in [('pooled', ms), ('flat', ms[ms.type == 'flat']), ('house', ms[ms.type == 'house'])]:
        for cn, ctrl in [('C0', None), ('C1', ['type', 'lsqm']), ('C2', ['type', 'lsqm', 'trait_rooms', 'trait_freehold', 'trait_parking'])]:
            mm2 = mm.copy()
            if ctrl:
                for c in ctrl:
                    if mm2[c].dtype == object: mm2[c] = mm2[c].fillna('NA')
            try:
                b, n, g = within_ols(mm2, 'aq', ctrl)
            except Exception as e:  # report, do not hide
                A(f'| area x quarter | {smp} | {cn} | error {type(e).__name__} | | |'); continue
            sl[(smp, cn)] = round(b, 3)
            A(f'| area x quarter | {smp} | {cn} | {b:.3f} | {n:,} | {g:,} |')
    A('\n## Comparison with earlier ledgers\n')
    A('No earlier Dubai ledger or script exists (`results/ledger/`, `intl/` searched for Dubai, Ejari, DLD on 2026-11-15): no comparison.\n')
    A('## Notes and decisions\n')
    A('1. Object = DLD area x project x class x rooms x floor-area band (a matched cell). Rented and sold units are in general different '
      'units of the cell; pairs and instruments are cell-level, not unit-level. Exact floor areas exist on both sides (Ejari actual_area, '
      'DLD procedure area); flat medians agree by rooms (1 bedroom 73 m2 on both sides; studio 42 vs 40; 2 bedrooms 112 vs 120).')
    A('2. Only about a quarter of new leases carry a project name, so most rents are area-only records (object = record; SPEC 11.16) '
      'that enter E3/E4 but never same-object pairs. Rent-side villa areas include plot-like values (5th percentile 1 m2), so villa '
      'cells are noisier than flat cells.')
    A('3. Main rent concept contract_new (Ejari New). Renewals (Renew) are contract_stock with flag_renewal and enter only the separate '
      'renewal rows from `std/engine_concept_rows.py` (SPEC 10.12, 12.7).')
    A('4. Company tenants (Ejari tenant type Authority, about a fifth of residential leases) are company lets and leases under 330 days '
      'are short lets: both flag_nonstandard_let (SPEC 10.13, 12.9), so they form the flagged group, not the main row.')
    A('5. Off-plan sales are excluded entirely (SPEC 12.8): an off-plan price is for future delivery of a unit not yet built. '
      'An off-plan sensitivity would need its own records set; not run.')
    A('6. Rent annual_amount equals contract_amount pro-rated to a year in almost all leases (see counts); it is the rent used.')
    A('7. No area populations and no AED CPI file: E1/E2/E3 are by admin level only and value_real is null (std/geo/NEEDS_USER_POP.md, std/cpi/SOURCES.md).')
    A('8. Multi-unit sales: the historical sales file keeps one row per transaction_id; in the 2026 DLD vintage only 26 of 139,465 sale '
      'transactions span two rows, so multi-unit sales cannot be screened by count but are rare.')
    (H / 'std' / 'adapters' / f'{SLUG}_REPORT.md').write_text('\n'.join(L) + '\n', encoding='utf-8')
    log('report written; sanity', sl, 'pairs (rent records)', len(m))


if __name__ == '__main__':
    build()
    report()
