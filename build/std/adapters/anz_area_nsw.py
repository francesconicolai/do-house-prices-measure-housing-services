# Adapter anz_area_nsw (std/SPEC.md sections 2, 9 and 10): New South Wales, record-level micro records on both sides.
#   Price side: NSW Valuer General bulk property sales information (PSI), contract dates 2017-01 to 2026-11, one record
#     per residential sale (D:/Housing Data/au_nsw_vg_sales_20261114, yearly zips of weekly zips and 2026 weekly zips,
#     semicolon .DAT files, sale records start 'B;'). Licence CC BY-NC-ND 4.0 (attribute NSW Valuer General); records
#     stay on E:, only aggregates leave.
#   Rent side: NSW Fair Trading rental bond lodgements 2021-01 to 2026-09, one record per new bond (postcode, dwelling
#     type, bedrooms, weekly rent), read from the project's built non-overlapping file
#     D:/Housing Analysis/HOUSING_YIELDS_20261104/data/anz_area/nsw_bond_lodgements.parquet (intl/anz_area/build_nsw_bonds.py,
#     read not imported). Licence CC BY 4.0.
#     Version 1.1 (2026-11-15): monthly lodgement workbooks published after the built file (BONDS_EXTRA: October 2026,
#     D:/Housing Data/au_nsw/raw/rental_bonds/lodgements_monthly/rentalbond_lodgements_october_2026.xlsx) are parsed here
#     with the same rule as build_nsw_bonds.py (header row starting 'Lodgement Date', first five columns, same type
#     coercions and the same filters: date parsed, postcode numeric, weekly rent > 0) and appended to the built file in
#     memory; the built parquet is not modified. Records dated on or before the built file's last date are counted and
#     kept (non-overlapping by file design, as in the build rule). Earlier obs_ids and x_half are unchanged when the
#     appended records sort after every earlier date (checked in the meta file).
# Writes D:/Housing Analysis/STD_20261114/records/anz_area_nsw.parquet, anz_area_nsw_meta.json and
#   std/adapters/anz_area_nsw_REPORT.md.
#
# Definitions
# - SPEC 11.16 (applied 14 Nov): object_id = obs_id, every record its own object; property id in x_property_id, rent cell
#   in x_cell_id, matching key in segment (rent type_bN, price type). Original definition, kept for the fields below:
# - record_type micro. Price objects are VG property ids (object_level 'unit'; repeat sales of the same property share
#   the id). Rent objects are cells, postcode x bond dwelling type x bedrooms (object_level 'cell'), because bond records
#   carry no address or property id. Rent and price objects never coincide, so there are no same-object pairs (E1, E1b,
#   E2 at unit level are impossible); the records serve area estimands (E3, E4) with split halves on both sides.
# - VG B-record fields (current format, 2001 onwards): 1 district, 2 property id, 3 sale counter, 4 download time,
#   5 property name, 6 unit no, 7 house no, 8 street, 9 locality, 10 postcode, 11 land area, 12 area unit (M m2, H ha),
#   13 contract date, 14 settlement date, 15 price, 16 zoning, 17 nature (R residence, V vacant, 3 other), 18 primary
#   purpose, 19 strata lot, 20 component code, 21 sale code, 22 percent interest, 23 dealing number.
# - Price cleaning, in order (counts in the meta file): exact duplicates of the substantive fields (SPEC 10.7); re-issued
#   versions of the same sale (same property id and dealing number) keep the last download; dealings covering more than
#   one property id (multi-property sales, SPEC 10.16); partial-interest sales (interest not 0, 100 or blank);
#   non-blank sale code; non-residential (purpose not RESIDENCE); price below AUD 10,000 (nominal transfers);
#   contract date missing or before 2017-01-01.
# - Price type: strata lot present -> 'flat' (strata title: apartments, also strata townhouses and villas); otherwise
#   'house' (Torrens residence). No floor area, bedrooms or new-build flag in the VG file. Land area (m2) only for
#   non-strata lots, kept as x_log_land_area.
# - Rent: weekly rent x 52. Bond type F -> flat, H -> house, T (terrace/townhouse/semi), O (other) and U (unknown)
#   -> other; malformed type codes dropped. Weekly rent outside 50-20,000 dropped. Bonds are lodged at the start of a
#   tenancy, so concept contract_new and flag_renewal False. Exact duplicate bond rows are kept: the five published
#   fields (date, postcode, type, bedrooms, rent) carry no identifier, so identical rows are expected for distinct
#   tenancies (same block, same day); their count is recorded (an explicit exception to SPEC 10.7, see the REPORT).
# - Controls usable by the engine on both sides: x_bedrooms_cat (string; 'na' on the price side, so it is a categorical
#   with missing as its own level and never drops price rows), x_log_land_area (continuous; null on the rent side and on
#   strata lots, median-filled by the engine's generic rule). bedrooms (numeric) is filled on the rent side only and is
#   deliberately not listed as a control (the engine would drop every price record).
# - Geography: geo_postcode (B1), geo_postcode_district (first three digits, B2), geo_state ('1', B4) as in
#   std/geo/anz_area_nsw_units.parquet. The DCJ ring and LGA levels are not attached: neither file carries an LGA and
#   postcodes do not nest in LGAs.
# Run from the project root: py std/adapters/anz_area_nsw.py
from __future__ import annotations
import io, json, sys, time, zipfile
from pathlib import Path
import numpy as np
import pandas as pd

H = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(H / 'std'))
from common import (validate_records, load_config, file_sha256, cpi_deflate, attach_bands, RECORDS_DIR, SCHEMA,  # noqa: E402
                    stable_half, fwl_residuals, ols_slope, drop_singletons)

ADAPTER_VERSION = '1.1 (2026-11-15, October 2026 bond lodgements added)'
SLUG = 'anz_area_nsw'
VG = Path('D:/Housing Data/au_nsw_vg_sales_20261114/raw')
BONDS = Path('D:/Housing Analysis/HOUSING_YIELDS_20261104/data/anz_area/nsw_bond_lodgements.parquet')
BONDS_EXTRA = [Path('D:/Housing Data/au_nsw/raw/rental_bonds/lodgements_monthly/rentalbond_lodgements_october_2026.xlsx')]
GEO = ['geo_postcode', 'geo_postcode_district', 'geo_state']
VGCOLS = ['district', 'pid', 'counter', 'dl_time', 'pname', 'unit_no', 'house_no', 'street', 'locality', 'postcode',
          'area', 'area_unit', 'contract', 'settlement', 'price', 'zoning', 'nature', 'purpose', 'strata_lot',
          'component', 'sale_code', 'interest', 'dealing']
T0 = time.time()


def log(*a):
    print(f'[{time.time() - T0:6.0f}s]', *a, flush=True)


def vg_files():
    return sorted((VG / 'yearly').glob('*.zip')) + sorted((VG / 'weekly').glob('*.zip'))


def parse_dat(b: bytes, src: str, out: list):
    for ln in b.decode('latin1').splitlines():
        if ln.startswith('B;'):
            f = ln.split(';')
            out.append(f[1:24] + [src])


def read_vg():
    out, n_dat = [], 0
    for zf in vg_files():
        z = zipfile.ZipFile(zf)
        for nm in z.namelist():
            if nm.lower().endswith('.zip'):
                z2 = zipfile.ZipFile(io.BytesIO(z.read(nm)))
                for d in z2.namelist():
                    if d.upper().endswith('.DAT'):
                        parse_dat(z2.read(d), f'{zf.name}/{nm}', out); n_dat += 1
            elif nm.upper().endswith('.DAT'):
                parse_dat(z.read(nm), zf.name, out); n_dat += 1
        log('read', zf.name, f'{len(out):,} B records so far')
    df = pd.DataFrame(out, columns=VGCOLS + ['src'])
    return df, n_dat


def build_prices(drops):
    S, n_dat = read_vg()
    n_read = len(S)
    S['dl'] = pd.to_datetime(S.dl_time, format='%Y%m%d %H:%M', errors='coerce')
    subst = [c for c in VGCOLS if c not in ('counter', 'dl_time')]
    n = len(S); S = S.sort_values(['dl', 'src']).drop_duplicates(subst, keep='last')
    drops['price: exact duplicate of the substantive B-record fields (SPEC 10.7)'] = n - len(S)
    S['dkey'] = S.dealing.where(S.dealing != '', 'nd_' + S.contract + '_' + S.price)
    n = len(S); S = S.drop_duplicates(['pid', 'dkey'], keep='last')
    drops['price: earlier issue of the same sale (property id x dealing number), last download kept'] = n - len(S)
    multi = S[S.dealing != ''].groupby('dealing').pid.transform('nunique')
    n = len(S); S = S[~((S.dealing != '') & (multi.reindex(S.index).fillna(1) > 1))]
    drops['price: dealing covers more than one property (multi-property sale, SPEC 10.16)'] = n - len(S)
    n = len(S); S = S[S.interest.isin(['0', '100', ''])]
    drops['price: partial-interest sale (interest not 0, 100 or blank)'] = n - len(S)
    n = len(S); S = S[S.sale_code == '']
    drops['price: non-blank VG sale code'] = n - len(S)
    n = len(S); S = S[S.purpose.str.upper().str.strip() == 'RESIDENCE']
    drops['price: primary purpose not RESIDENCE (vacant land, commercial, farm, carspace, ...)'] = n - len(S)
    S['price_n'] = pd.to_numeric(S.price, errors='coerce')
    n = len(S); S = S[S.price_n >= 10000]
    drops['price: price missing or below AUD 10,000'] = n - len(S)
    S['date'] = pd.to_datetime(S.contract, format='%Y%m%d', errors='coerce')
    n = len(S); S = S[S.date.notna() & (S.date >= '2017-01-01')]
    drops['price: contract date missing or before 2017-01-01'] = n - len(S)
    pc = pd.to_numeric(S.postcode, errors='coerce')
    n = len(S); S = S[pc.between(2000, 2999)].copy()
    drops['price: postcode missing or outside 2000-2999'] = n - len(S)
    S = S.reset_index(drop=True)
    S['pc'] = pd.to_numeric(S.postcode).astype(int)
    strata = S.strata_lot.str.strip() != ''
    area = pd.to_numeric(S.area, errors='coerce')
    area_m2 = np.where(S.area_unit == 'H', area * 10000, np.where(S.area_unit == 'M', area, np.nan))
    land = np.where(strata | ~(area_m2 > 0), np.nan, np.log(np.where(area_m2 > 0, area_m2, 1)))
    P = pd.DataFrame({'obs_id': 'S|' + S.pid + '|' + S.dkey,
                      'object_id': 'P|' + S.pid, 'object_level': 'unit', 'side': 'price', 'concept': 'transaction',
                      'date': S.date, 'value_nominal': S.price_n.astype(float),
                      'type': np.where(strata, 'flat', 'house'), 'x_bedrooms_cat': 'na', 'x_log_land_area': land,
                      'x_strata': strata.values, 'x_zoning': S.zoning, 'x_vg_district': S.district,
                      'x_settlement_date': pd.to_datetime(S.settlement, format='%Y%m%d', errors='coerce'),
                      'x_source': S.src, 'x_dwelling_detail': np.where(strata, 'strata lot', 'non-strata residence'),
                      'pc': S.pc.values})
    info = dict(vg_zip_files=len(vg_files()), vg_dat_files=n_dat, vg_B_records_read=n_read,
                vg_records_kept=len(P), vg_properties=int(P.object_id.nunique()))
    return P, info


def read_bond_workbook(f: Path):
    """One monthly lodgement workbook, parsed with the rule of intl/anz_area/build_nsw_bonds.py (read only)."""
    import openpyxl
    wb = openpyxl.load_workbook(f, read_only=True, data_only=True)
    ws = wb[wb.sheetnames[0]]
    rows, hdr = [], None
    for row in ws.iter_rows(values_only=True):
        if hdr is None:
            if row and row[0] is not None and str(row[0]).strip().lower().replace('lodgment', 'lodgement').startswith('lodgement date'):
                hdr = [str(c).strip() for c in row[:5]]
            continue
        if not row or row[0] is None:
            continue
        rows.append(row[:5])
    wb.close()
    d = pd.DataFrame(rows, columns=['date', 'pc', 'dtype', 'beds', 'rent'])
    n_raw = len(d)
    d['date'] = pd.to_datetime(d.date, errors='coerce', dayfirst=True)
    d['pc'] = pd.to_numeric(d.pc, errors='coerce')
    d['rent'] = pd.to_numeric(d.rent, errors='coerce')
    d['dtype'] = d.dtype.astype(str).str.strip().str.upper()
    d['beds'] = d.beds.astype(str).str.strip().str.upper()
    d = d[d.date.notna() & d.pc.notna() & (d.rent > 0)].copy()
    d['pc'] = d.pc.astype(int)
    d['q'] = (d.date.dt.year * 10 + d.date.dt.quarter).astype('int32')
    log('bond workbook', f.name, 'header', hdr, 'data rows', n_raw, 'kept by the build rule', len(d), 'dates', d.date.min(), d.date.max())
    return d, n_raw


def build_rents(drops):
    B = pd.read_parquet(BONDS)
    n_built = len(B)
    last = B.date.max()
    extra = {}
    for f in BONDS_EXTRA:
        d, n_raw = read_bond_workbook(f)
        extra[f.name] = dict(rows_in_workbook=n_raw, rows_kept_by_build_rule=len(d), date_min=str(d.date.min().date()),
                             date_max=str(d.date.max().date()), dated_on_or_before_built_last_date=int((d.date <= last).sum()))
        B = pd.concat([B, d[B.columns]], ignore_index=True)
    n_read = len(B)
    B = B.reset_index(drop=True)
    dup = B.duplicated(['date', 'pc', 'dtype', 'beds', 'rent'])
    n_dup = int(dup.sum())
    n = len(B); B = B[B.dtype.isin(['F', 'H', 'T', 'O', 'U'])]
    drops['rent: malformed dwelling type code'] = n - len(B)
    n = len(B); B = B[(B.rent >= 50) & (B.rent <= 20000)]
    drops['rent: weekly rent outside 50-20,000'] = n - len(B)
    n = len(B); B = B[B.pc.between(2000, 2999)].copy()
    drops['rent: postcode outside 2000-2999'] = n - len(B)
    B['dup'] = dup.reindex(B.index).values
    # one positional order for everything below (no index alignment between Series and arrays)
    B = B.sort_values(['date', 'pc', 'dtype', 'beds', 'rent'], kind='mergesort').reset_index(drop=True)
    beds = pd.to_numeric(B.beds, errors='coerce')
    bcat = pd.Series(np.where(beds.isna(), 'na', np.where(beds >= 6, '6+', beds.fillna(-1).astype(int).astype(str))))
    typ = B.dtype.map({'F': 'flat', 'H': 'house', 'T': 'other', 'O': 'other', 'U': 'other'})
    det = B.dtype.map({'F': 'flat/unit', 'H': 'house', 'T': 'terrace/townhouse/semi', 'O': 'other', 'U': 'unknown'})
    R = pd.DataFrame({'obs_id': 'R|' + pd.Series(np.arange(len(B))).astype(str),
                      'object_id': 'C|' + B.pc.astype(str) + '|' + B.dtype + '|' + bcat,
                      'object_level': 'cell', 'side': 'rent', 'concept': 'contract_new', 'date': B.date,
                      'value_nominal': (52 * B.rent).astype(float), 'type': typ, 'bedrooms': beds.where(beds < 30),
                      'x_bedrooms_cat': bcat, 'x_log_land_area': np.nan, 'x_strata': None,
                      'x_dwelling_detail': det, 'x_source': BONDS.name,
                      'x_bond_exact_dup_row': B.dup.values, 'pc': B.pc.values})
    info = dict(bond_records_read=n_read, bond_records_built_file=n_built, bond_extra_workbooks=extra,
                bond_records_kept=len(R), bond_exact_duplicate_rows_kept=n_dup, bond_cells=int(R.object_id.nunique()))
    return R, info


def build() -> Path:
    cfg = load_config(SLUG)
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    out = RECORDS_DIR / f'{SLUG}.parquet'
    drops = {}
    P, pinfo = build_prices(drops)
    log('prices', pinfo)
    R, rinfo = build_rents(drops)
    log('rents', rinfo)
    df = pd.concat([R, P], ignore_index=True)
    del R, P
    df['geo_postcode'] = df.pc.astype(int).astype(str)
    df['geo_postcode_district'] = df.geo_postcode.str[:3]
    df['geo_state'] = '1'
    df = df.drop(columns='pc')
    # SPEC 11.16 (coordinator, 14 Nov): every record is its own object (object_id = obs_id); the property id (price) and the
    # postcode x type x bedrooms cell (rent) are kept in x_property_id / x_cell_id, the matching key in segment.
    df['x_property_id'] = np.where(df.side == 'price', df.object_id, None)
    df['x_cell_id'] = np.where(df.side == 'rent', df.object_id, None)
    df['object_id'] = df.obs_id
    df['segment'] = np.where(df.side == 'rent', df.type + np.where(df.x_bedrooms_cat == 'na', '_bunk', '_b' + df.x_bedrooms_cat.astype(str)), df.type)
    df['dataset'] = SLUG
    df['currency'] = 'AUD'
    df['weight'] = 1.0
    for f in SCHEMA:
        if f not in df.columns:
            df[f] = None
    df['date'] = pd.to_datetime(df.date)
    df['period'] = df.date.dt.year.astype(str) + 'Q' + df.date.dt.quarter.astype(str)
    df['value_real'], cpi_note = cpi_deflate(df.value_nominal, df.period, 'AUS')
    df['flag_regulated'] = False
    df['flag_social'] = False          # bonds lodged with Fair Trading are private tenancies (most social housing excluded)
    df['flag_nonstandard_let'] = False
    df['flag_renewal'] = np.where(df.side == 'rent', False, None)
    for f in ['new_build', 'flag_regulated', 'flag_social', 'flag_nonstandard_let', 'flag_renewal']:
        df[f] = df[f].astype('boolean')
    for f in ['floor_area_m2', 'bedrooms', 'rooms', 'built_year', 'floor_level', 'deposit_nominal', 'value_real', 'x_log_land_area']:
        df[f] = pd.to_numeric(df[f], errors='coerce').astype(float)
    df['x_strata'] = df.x_strata.astype('boolean')
    df['x_bond_exact_dup_row'] = df.x_bond_exact_dup_row.astype('boolean')
    for f in ['wave', 'band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5']:
        df[f] = df[f].astype(object).where(df[f].notna(), None)
    df, band_info = attach_bands(df, SLUG, cfg['admin_levels'])
    df['cluster'] = df[cfg['cluster']]
    df['x_half'] = stable_half(df.obs_id)   # record-level random half (stable), for area split halves by record
    vr = validate_records(df, cfg)
    log('validate', vr['warnings'])
    xcols = sorted(c for c in df.columns if c.startswith('x_'))
    df = df[list(SCHEMA) + GEO + ['segment'] + xcols]
    df.to_parquet(out, index=False)
    src = [{'path': str(f), 'sha256': file_sha256(f)} for f in vg_files()] + [{'path': str(f), 'sha256': file_sha256(f)} for f in BONDS_EXTRA] +           [{'path': str(BONDS), 'sha256': file_sha256(BONDS)}]
    meta = dict(slug=SLUG, adapter_version=ADAPTER_VERSION, built=time.strftime('%Y-%m-%d %H:%M'), source_files=src,
                rows=int(len(df)), rows_by_side={k: int(v) for k, v in df.side.value_counts().items()},
                read=dict(**pinfo, **rinfo), dropped=drops, cpi=cpi_note, bands=band_info, validation=vr)
    (RECORDS_DIR / f'{SLUG}_meta.json').write_text(json.dumps(meta, indent=1, default=str), encoding='utf-8')
    log('wrote', out, len(df))
    return out


# ------------------------------------------------------------------------------------------------------------------
# REPORT: counts, cells, and a descriptive area-level slope (sanity only, not a result)
# ------------------------------------------------------------------------------------------------------------------
def area_slopes(A, unit, parent, half_col=None):
    """A: rows with columns unit, parent, yr, lr, lp (area x year log means). OLS of lr on lp within parent x year and
    with year effects only."""
    out = {}
    for lab, fe in [(f'within {parent} x year', A[parent].astype(str) + '|' + A.yr.astype(str)), ('year effects only', A.yr.astype(str))]:
        d = A.assign(fe=fe.values)
        gi = pd.factorize(d.fe)[0]
        d = d[drop_singletons(gi)]
        gi, u = pd.factorize(d.fe)
        r = fwl_residuals({'y': d.lr.values, 'x': d.lp.values}, np.zeros((len(d), 0)), gi, len(u))
        o = dict(ols=ols_slope(r['y'], r['x']), N=len(d), cells=len(u))
        if half_col:
            r2 = fwl_residuals({'ya': d.lr_a.values, 'yb': d.lr_b.values, 'xa': d.lp_a.values, 'xb': d.lp_b.values},
                               np.zeros((len(d), 0)), gi, len(u))
            o['iv_f'] = float((r2['ya'] * r2['xb']).sum() / (r2['xa'] * r2['xb']).sum())
            o['iv_r'] = float((r2['xa'] * r2['yb']).sum() / (r2['ya'] * r2['yb']).sum())
        out[lab] = o
    return out


def report(path=None):
    path = path or RECORDS_DIR / f'{SLUG}.parquet'
    meta = json.loads((RECORDS_DIR / f'{SLUG}_meta.json').read_text(encoding='utf-8'))
    df = pd.read_parquet(path, columns=['obs_id', 'x_property_id', 'x_cell_id', 'object_level', 'side', 'concept', 'type', 'period', 'date',
                                        'value_nominal', 'geo_postcode', 'geo_postcode_district', 'band_B1', 'band_B2',
                                        'band_B4', 'x_half', 'x_bedrooms_cat'])
    df['yr'] = pd.to_datetime(df.date).dt.year
    L = []; A = L.append
    A(f'# Adapter report: {SLUG}\n')
    A(f'Adapter version {ADAPTER_VERSION}; built {meta["built"]}. Script `std/adapters/{SLUG}.py`; config `std/configs/{SLUG}.json`. '
      f'Records `{path.as_posix()}` ({len(df):,} rows) and `{SLUG}_meta.json`. Record type: micro (price objects = VG property ids, '
      'object_level unit; rent objects = postcode x bond dwelling type x bedrooms cells, object_level cell).\n')
    A('## Sources and hashes\n')
    A(f'- NSW Valuer General bulk PSI: {meta["read"]["vg_zip_files"]} zips (9 yearly 2017-2025, each holding weekly zips, and the '
      f'2026 weekly zips), {meta["read"]["vg_dat_files"]:,} .DAT files, {meta["read"]["vg_B_records_read"]:,} B (sale) records read. '
      'sha256 of every zip is in the meta file; first and last:')
    for f in [meta['source_files'][0], meta['source_files'][-2]]:
        A(f'  - `{f["path"]}` `{f["sha256"]}`')
    A(f'- Bond lodgements (built file): `{meta["source_files"][-1]["path"]}` sha256 `{meta["source_files"][-1]["sha256"]}`; '
      f'{meta["read"].get("bond_records_built_file", meta["read"]["bond_records_read"]):,} records (2021-01-01 to 2026-09-30).')
    for nm, e in (meta['read'].get('bond_extra_workbooks') or {}).items():
        sh = [f['sha256'] for f in meta['source_files'] if f['path'].endswith(nm)]
        A(f'- Bond lodgement workbook added in adapter 1.1: `{nm}` sha256 `{sh[0] if sh else "?"}`; {e["rows_in_workbook"]:,} data rows, '
          f'{e["rows_kept_by_build_rule"]:,} kept by the build rule of `intl/anz_area/build_nsw_bonds.py` (dates {e["date_min"]} to {e["date_max"]}; '
          f'{e["dated_on_or_before_built_last_date"]:,} dated on or before the last date of the built file). Total bond records read: {meta["read"]["bond_records_read"]:,}.')
    A('- Licences: VG CC BY-NC-ND 4.0 (non-commercial; attribute NSW Valuer General; no redistribution of modified records), '
      'bonds CC BY 4.0. Records stay on E:.\n')
    A('## Dropped rows by reason\n')
    for k, v in meta['dropped'].items():
        A(f'- {k}: {v:,}')
    A(f'- Bond rows identical on all five published fields, kept: {meta["read"]["bond_exact_duplicate_rows_kept"]:,} '
      '(no identifier exists, so identical rows are expected for distinct tenancies; flagged x_bond_exact_dup_row). '
      'Kept per coordinator decision (SPEC 11.17).\n')
    A('## Rows by side, concept, type\n')
    t = df.groupby(['side', 'concept', 'type']).size().reset_index(name='n')
    A('| side | concept | type | rows |'); A('|---|---|---|---:|')
    for r in t.itertuples():
        A(f'| {r.side} | {r.concept} | {r.type} | {r.n:,} |')
    A('\n## Rows by side and year\n')
    t = df.groupby(['yr', 'side']).size().unstack(fill_value=0)
    A('| year | ' + ' | '.join(t.columns) + ' |'); A('|---|' + '---:|' * len(t.columns))
    for y, r in t.iterrows():
        A(f'| {y} | ' + ' | '.join(f'{v:,}' for v in r.values) + ' |')
    A('\nContract dates in the last two quarters of 2026 are incomplete (VG files arrive after settlement, typically 4-8 weeks); '
      'bond records end 2026-10-31 (October 2026 workbook added in adapter 1.1).\n')
    A('## Objects, repeats and instruments\n')
    pr = df[df.side == 'price']
    rep = pr.groupby('x_property_id').size()
    A(f'- Price objects (VG property ids): {len(rep):,}; with 2+ sales {int((rep > 1).sum()):,} ({(rep > 1).mean():.1%}). '
      'Repeat sales exist (another sale of the same property is a valid price instrument for unit-level work), but no rent '
      'record carries a property id.')
    rc = df[df.side == 'rent'].groupby('x_cell_id').size()
    A(f'- Rent objects (cells postcode x type x bedrooms): {len(rc):,}; median bonds per cell {int(rc.median())}.')
    A('- Same-object pairs: none (rent and price objects never share an id). E1, E1b and unit-level E2 are not possible.')
    A('- Split halves: possible on both sides. Each record carries x_half = crc32(obs_id) mod 2 (record-level halves). '
      'Since object_id = obs_id (SPEC 11.16), the engine\'s object-based halves are record halves on both sides; repeat sales of '
      'one property can fall in different halves (22.5 percent of properties sell twice or more in 2017-2026).')
    A('- Other wave: area x period panels on both sides (t-4 quarters) remain available as in the PROTOCOL_V2 build.\n')
    A('## Cells by level (records with both sides, all years)\n')
    A('| level | units with rents | units with prices | units with both | B-band |'); A('|---|---:|---:|---:|---|')
    for lv, b in [('geo_postcode', 'B1'), ('geo_postcode_district', 'B2')]:
        ur = set(df.loc[df.side == 'rent', lv]); up = set(df.loc[df.side == 'price', lv])
        A(f'| {lv} | {len(ur):,} | {len(up):,} | {len(ur & up):,} | {b} |')
    A(f'\nBand coverage: B1 {df.band_B1.notna().mean():.3f}, B2 {df.band_B2.notna().mean():.3f}, B4 {df.band_B4.notna().mean():.3f} of rows '
      f'({meta["bands"].get("field_map")}).\n')
    # sanity slope: postcode x year log means, houses (bond H vs non-strata) and flats (bond F vs strata), 2021-2025
    A('## Descriptive area-level slope (sanity check only, not a result)\n')
    A('Postcode x calendar year means of ln annual rent (bond records) and ln price (VG sales, first sale per property in the '
      'year not imposed), 2021-2025 (both sides complete), houses = bond type H vs non-strata sales, flats = bond type F vs '
      'strata sales; cells need 20+ records per side; no hedonic adjustment, no trim. OLS of mean ln rent on mean ln price; '
      'split-half IV uses record-level halves (x_half) on both sides, A instrumented by B.\n')
    d = df[(df.yr >= 2021) & (df.yr <= 2025) & df.type.isin(['house', 'flat'])].copy()
    d['lv'] = np.log(d.value_nominal)
    g = d.groupby(['type', 'geo_postcode', 'geo_postcode_district', 'yr', 'side', 'x_half']).lv.agg(['mean', 'size']).reset_index()
    w = g.pivot_table(index=['type', 'geo_postcode', 'geo_postcode_district', 'yr'], columns=['side', 'x_half'], values=['mean', 'size'])
    w.columns = [f'{a}_{s}_{h}' for a, s, h in w.columns]
    w = w.dropna().reset_index()
    for s in ['rent', 'price']:
        w[f'n_{s}'] = w[f'size_{s}_0'] + w[f'size_{s}_1']
        w[f'l_{s}'] = (w[f'mean_{s}_0'] * w[f'size_{s}_0'] + w[f'mean_{s}_1'] * w[f'size_{s}_1']) / w[f'n_{s}']
    w = w[(w.n_rent >= 20) & (w.n_price >= 20)]
    w = w.rename(columns={'l_rent': 'lr', 'l_price': 'lp', 'mean_rent_0': 'lr_a', 'mean_rent_1': 'lr_b', 'mean_price_0': 'lp_a', 'mean_price_1': 'lp_b'})
    A('| type | comparison | N postcode-years | FE cells | OLS beta_f | split-half IV beta_f | split-half IV beta_r | product |')
    A('|---|---|---:|---:|---:|---:|---:|---:|')
    sl = {}
    for typ in ['house', 'flat']:
        o = area_slopes(w[w.type == typ], 'geo_postcode', 'geo_postcode_district', half_col=True)
        for k, v in o.items():
            A(f'| {typ} | postcodes, {k.replace("geo_postcode_district", "3-digit district")} | {v["N"]:,} | {v["cells"]:,} | {v["ols"]:.3f} | {v["iv_f"]:.3f} | {v["iv_r"]:.3f} | {v["iv_f"] * v["iv_r"]:.3f} |')
            sl[(typ, k)] = v
    A('')
    A('Comparison with the PROTOCOL_V2 ledger (`results/ledger/anz_area_nsw.csv`): the bond split-half rows there use DCJ '
      'postcode sale medians (strata / non-strata) with t-4 price instruments, postcode x type x quarter cells, within 3-digit '
      'district x quarter. Relevant rows:\n')
    try:
        Lg = pd.read_csv(H / 'results' / 'ledger' / f'{SLUG}.csv')
        m = Lg.dataset.astype(str).str.contains('bond lodgement') | Lg.comparison.astype(str).str.startswith('postcodes within 3-digit district x quarter (x type)')
        Lg = Lg[m & Lg.beta_f.notna()]
        A('| controls | comparison | estimator | beta_f | beta_r | product | N | notes (start) |'); A('|---|---|---|---:|---:|---:|---:|---|')
        for r in Lg.head(16).itertuples():
            A(f'| {r.controls} | {r.comparison} | {r.estimator} | {r.beta_f:.3f} | {r.beta_r:.3f} | {r.product:.3f} | {int(r.N):,} | {str(r.notes)[:70]} |')
    except Exception as e:  # pragma: no cover
        A(f'(ledger not read: {e})')
    A('\nReading (sanity only): within 3-digit district the record-based slopes (houses OLS 0.40, split-half IV 0.42, product 0.65; '
      'flats 0.36 / 0.38 / 0.42) sit close to the ledger\'s C0 type rows on DCJ medians (houses OLS 0.46, IV 0.50, product 0.72; flats '
      '0.34 / 0.43 / 0.43). Differences are expected: annual record means instead of quarterly medians, all-bedroom rents, VG records '
      'instead of DCJ medians, and price split halves instead of t-4 lags.\n')
    A('## Problems\n')
    A('- Objects: per SPEC 11.16 every record is its own object (object_id = obs_id), so engine E3 area means and halves use '
      'all records; x_half (crc32(obs_id) mod 2) is the record-level random half. Repeat sales remain identifiable through '
      'x_property_id; rent cells through x_cell_id. Same-object pairs are impossible by construction.')
    A('- Types do not match exactly across sides: strata includes townhouses and villas; bond type T (terrace/townhouse/semi) '
      'is set to other, so house rows compare Torrens houses with detached-house bonds and flat rows compare all strata lots '
      'with flat/unit bonds.')
    A('- No size on the price side (no floor area or bedrooms in VG data); land area only for non-strata lots. Rent side has '
      'bedrooms only. C1 is therefore asymmetric (bedrooms on rents, nothing on prices), as in the PROTOCOL_V2 build.')
    A('- Bond records begin 2021-01 and end 2026-10-31 (October 2026 added in adapter 1.1; 2026Q4 holds October only); common coverage 2021-2026. Bonds before 2021 need an email request (Data_Access_Blockers).')
    A('- No CPI file std/cpi/AUS.csv: value_real is null (within-period estimands do not need it).')
    A('- Bands: no ring/LGA level can be attached from postcodes, so B3 is empty; B1 postcode, B2 3-digit district, B4 state.\n')
    A('## Open decisions\n')
    A('- Decided (SPEC 11.16-11.17): records are their own objects; identical bond rows are kept and counted.')
    A('- Whether bond type T (terrace/townhouse/semi) should count as house (Torrens semis) or be split; set to other.')
    A('- Whether to add the DCJ postcode/LGA median tables as a second, area-record file (they extend prices to 2017 and give LGA '
      'and ring levels); not included in this micro file.')
    (Path(__file__).with_name(f'{SLUG}_REPORT.md')).write_text('\n'.join(L) + '\n', encoding='utf-8')
    log('report written')
    return sl


if __name__ == '__main__':
    build()
    report()
