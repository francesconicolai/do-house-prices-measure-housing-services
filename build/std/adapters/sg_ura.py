# Adapter sg_ura (std/SPEC.md sections 2, 9, 10.4): URA private residential transactions (PMI_Resi_Transaction) and
# rental contracts (PMI_Resi_Rental), URA Data Service API pull of 2026-11-15 (Singapore Open Data Licence v1.0 and
# URA API Terms of Service; D:/Housing Data/sg_ura_20261115/SOURCE.md). The API serves the last 5 years only.
# Writes D:/Housing Analysis/STD_20261114/records/sg_ura.parquet, sg_ura_meta.json and std/adapters/sg_ura_REPORT.md.
#
# Definitions
# - Object = project + street + property class + floor-area band (object_level 'cell'). Rental contracts report area
#   ranges only: 10 m2 bands 20-300 and '>300' for non-landed and executive condominiums; '<=100', 50 m2 bands and
#   '>800' for houses. Each sale's exact strata area is put into the band of its class (lower bound inclusive:
#   area 50.0 -> '50-60'). Rented and sold units are different units of the same project, class and band in general.
# - Classes: nonlanded (sale Apartment/Condominium; rent 'Non-landed Properties'), ec, terrace, semid, detached
#   (strata and land-titled merged). type: flat for nonlanded and ec, house otherwise.
# - Landed sales with typeOfArea 'Land' report land area: object_id = obs_id (never paired, SPEC 11.16),
#   floor_area_m2 null, land area in trait_land_area_m2.
# - Price: transaction price (new-sale nettPrice where given), contract month (option exercise for resales and sub
#   sales). Multi-unit caveats (noOfUnits > 1) dropped (SPEC 10.16). trait_sale_type new/sub/resale; new_build = new sale.
# - Rent: monthly rent x 12, lease commencement month; concept contract_mixed (IRAS stamp-duty contracts, renewals
#   not labelled; SPEC 10.12, 11.19).
# - Exact duplicate rows: the API has no record identifier and identical contracts are legitimate (SPEC 11.17), so
#   they are kept and counted; a project returned in two transaction batches is a file artefact and its second copy
#   is dropped.
# - Geography: geo_project, geo_street, geo_district (postal district), geo_town (approximate planning area, modal
#   HDB town of the 7 nearest HDB blocks; std/geo/sg_ura_project_town.csv), geo_segment (CCR/RCR/OCR), geo_region,
#   geo_national.
# Run from the project root: py std/adapters/sg_ura.py
from __future__ import annotations
import glob, json, re, sys, time
from collections import Counter
from pathlib import Path
import numpy as np
import pandas as pd

H = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(H / 'std'))
from common import (validate_records, load_config, file_sha256, cpi_deflate, attach_bands, RECORDS_DIR, SCHEMA,  # noqa: E402
                    fwl_residuals, ols_slope, control_matrix, drop_singletons)

ADAPTER_VERSION = '1.0 (2026-11-15)'
SLUG = 'sg_ura'
RAW = 'D:/Housing Data/sg_ura_20261115/raw/'
XWALK = H / 'std' / 'geo' / 'sg_ura_project_town.csv'
GEO = ['geo_project', 'geo_street', 'geo_district', 'geo_town', 'geo_segment', 'geo_region', 'geo_national']
SALE_CLASS = {'Apartment': 'nonlanded', 'Condominium': 'nonlanded', 'Executive Condominium': 'ec',
              'Terrace': 'terrace', 'Strata Terrace': 'terrace', 'Semi-detached': 'semid', 'Strata Semi-detached': 'semid',
              'Detached': 'detached', 'Strata Detached': 'detached'}
RENT_CLASS = {'Non-landed Properties': 'nonlanded', 'Executive Condominium': 'ec', 'Terrace House': 'terrace',
              'Semi-Detached House': 'semid', 'Detached House': 'detached'}
TYPE = {'nonlanded': 'flat', 'ec': 'flat', 'terrace': 'house', 'semid': 'house', 'detached': 'house'}
SALE_TYPE = {'1': 'new', '2': 'sub', '3': 'resale'}
T0 = time.time()


def log(*a):
    print(f'[{time.time() - T0:6.0f}s]', *a, flush=True)


def load_json(f):
    b = open(f, 'rb').read()
    try:
        s = b.decode('utf-8')
    except UnicodeDecodeError:
        s = b.decode('cp1252')    # batches 2 and 3 carry cp1252 project names
    return json.loads(s)


def band_of(area, cls):
    """Rental area band label for an exact area (m2) of a class."""
    a = float(area)
    if cls in ('nonlanded', 'ec'):
        if a > 300: return '>300'
        if a < 20: return '<20'
        lo = int(a // 10) * 10
        return f'{lo}-{lo + 10}' if lo < 300 else '>300'
    if a <= 100: return '<=100'
    if a > 800: return '>800'
    lo = int(a // 50) * 50
    return f'{lo}-{lo + 50}' if lo < 800 else '>800'


def band_mid(label):
    if label.startswith('>'): return float(label[1:]) * 1.1
    if label.startswith('<='): return float(label[2:]) * 0.9
    if label.startswith('<'): return float(label[1:]) * 0.9
    lo, hi = label.split('-')
    return (float(lo) + float(hi)) / 2


def mmyy(s):
    s = str(s).strip()
    return pd.Timestamp(year=2000 + int(s[2:]), month=int(s[:2]), day=1)


TEN_RE = re.compile(r'(\d+)\s*(?:yrs|years)', re.I)
START_RE = re.compile(r'from\s*(\d{4})', re.I)


def tenure(t):
    t = str(t or '').strip()
    if t.lower() == 'freehold': return 'freehold', None, None
    m = TEN_RE.search(t)
    if not m: return 'unknown', None, None
    yrs = int(m.group(1))
    s = START_RE.search(t)
    start = int(s.group(1)) if s else None
    cls = 'freehold' if yrs >= 900 else ('lease99' if 90 <= yrs <= 110 else 'lease_other')
    return cls, yrs, start


def build() -> Path:
    cfg = load_config(SLUG)
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    out = RECORDS_DIR / f'{SLUG}.parquet'
    drops, counts = {}, {}
    # ---------------- transactions ----------------
    rows, seen = [], set()
    n_dup_proj = 0
    for f in sorted(glob.glob(RAW + 'PMI_Resi_Transaction_batch*.json')):
        b = re.search(r'batch(\d)', f).group(1)
        for pi, p in enumerate(load_json(f)['Result']):
            key = json.dumps(p, sort_keys=True)
            if key in seen:
                n_dup_proj += 1; continue
            seen.add(key)
            for ti, t in enumerate(p.get('transaction') or []):
                rows.append(dict(obs_id=f'S|b{b}|{pi}|{ti}', project=p.get('project'), street=p.get('street'),
                                 segment=p.get('marketSegment'), **t))
    S = pd.DataFrame(rows)
    drops['price: project block returned in two transaction batches (second copy)'] = n_dup_proj
    counts['price_rows_read'] = len(S)
    for c in ['project', 'street']:
        S[c] = S[c].astype(str).str.upper().str.strip()
    S['units'] = pd.to_numeric(S.noOfUnits, errors='coerce')
    n = len(S); S = S[S.units == 1].copy()
    drops['price: multi-unit caveat (noOfUnits > 1; SPEC 10.16)'] = n - len(S)
    S['gross'] = pd.to_numeric(S.price, errors='coerce')
    S['net'] = pd.to_numeric(S.get('nettPrice'), errors='coerce')
    S['value'] = S.net.where(S.net > 0, S.gross)
    S['area'] = pd.to_numeric(S.area, errors='coerce')
    S['date'] = S.contractDate.map(mmyy)
    S['cls'] = S.propertyType.map(SALE_CLASS)
    n = len(S); S = S[(S.value > 0) & (S.area > 0) & S.cls.notna()].copy()
    drops['price: price or area missing/non-positive or property type unmapped'] = n - len(S)
    counts['price_exact_duplicate_rows_kept'] = int(S.drop(columns=['obs_id']).duplicated().sum())
    ten = S.tenure.map(tenure)
    S['ten_cls'] = [x[0] for x in ten]; S['ten_yrs'] = [x[1] for x in ten]; S['ten_start'] = [x[2] for x in ten]
    S['land'] = S.typeOfArea.eq('Land')
    S['band'] = [band_of(a, c) if not l else None for a, c, l in zip(S.area, S.cls, S.land)]
    fr = S.floorRange.astype(str).str.upper()
    lo = pd.to_numeric(fr.str.extract(r'^(\d+)-')[0], errors='coerce')
    hi = pd.to_numeric(fr.str.extract(r'-(\d+)$')[0], errors='coerce')
    S['storey'] = np.where(fr.str.startswith('B'), -3.0, (lo + hi) / 2)
    S['proj'] = S.project + '|' + S.street
    # ---------------- rentals ----------------
    rows = []
    for f in sorted(glob.glob(RAW + 'PMI_Resi_Rental_*.json')):
        rp = re.search(r'_(\d\dq\d)\.json', f).group(1)
        for pi, p in enumerate(load_json(f)['Result']):
            for ri, r in enumerate(p.get('rental') or []):
                rows.append(dict(obs_id=f'R|{rp}|{pi}|{ri}', refPeriod=rp, project=p.get('project'), street=p.get('street'), **r))
    R = pd.DataFrame(rows)
    counts['rent_rows_read'] = len(R)
    for c in ['project', 'street']:
        R[c] = R[c].astype(str).str.upper().str.strip()
    R['rent'] = pd.to_numeric(R.rent, errors='coerce')
    R['date'] = R.leaseDate.map(mmyy)
    R['cls'] = R.propertyType.map(RENT_CLASS)
    R['band'] = R.areaSqm.astype(str).str.strip()
    n = len(R); R = R[(R.rent > 0) & R.cls.notna() & R.band.ne('') & R.band.ne('None')].copy()
    drops['rent: rent missing/non-positive, property type unmapped or area band missing'] = n - len(R)
    counts['rent_exact_duplicate_rows_kept'] = int(R.drop(columns=['obs_id']).duplicated().sum())
    R['proj'] = R.project + '|' + R.street
    bd = R.noOfBedRoom.astype(str).str.strip().str.lstrip('0')
    R['beds'] = pd.to_numeric(bd, errors='coerce')
    R['beds_lab'] = np.where(R.beds.isna() | (R.beds <= 0), 'NA', np.where(R.beds >= 5, '5+', R.beds.fillna(0).astype(int).astype(str)))
    # band schemes: check every rent band label belongs to its class scheme
    lab_ok = {c: set(R.loc[R.cls == c, 'band']) for c in R.cls.unique()}
    sale_bands = {c: set(S.loc[(S.cls == c) & S.band.notna(), 'band']) for c in S.cls.unique()}
    counts['sale_bands_not_in_rent_scheme'] = {c: sorted(sale_bands[c] - lab_ok.get(c, set()))[:20] for c in sale_bands}
    # project tenure carried to rent records (modal over sales of the project and class)
    tk = S.groupby(['proj', 'cls']).agg(ten_cls=('ten_cls', lambda s: s.mode().iloc[0]),
                                       ten_yrs=('ten_yrs', lambda s: s.dropna().mode().iloc[0] if s.notna().any() else np.nan),
                                       ten_start=('ten_start', lambda s: s.dropna().mode().iloc[0] if s.notna().any() else np.nan))
    R = R.join(tk, on=['proj', 'cls'])
    counts['rent_rows_with_project_tenure'] = float(R.ten_cls.notna().mean())
    for X in (S, R):
        yrs_el = X.date.dt.year + (X.date.dt.month - 1) / 12 - pd.to_numeric(X.ten_start, errors='coerce')
        rem = pd.to_numeric(X.ten_yrs, errors='coerce') - yrs_el
        X['rem'] = np.where(X.ten_cls.eq('freehold'), 0.0, rem)
        X['obj'] = X.proj + '|' + X.cls + '|' + X.band.astype(str)
    S.loc[S.land, 'obj'] = S.loc[S.land, 'obs_id']
    # ---------------- geography ----------------
    xw = pd.read_csv(XWALK, dtype={'district': str})
    xw = xw.set_index('proj')
    P = pd.DataFrame({'obs_id': S.obs_id, 'object_id': S.obj, 'side': 'price', 'concept': 'transaction', 'date': S.date,
                      'value_nominal': S.value.astype(float), 'floor_area_m2': np.where(S.land, np.nan, S.area),
                      'floor_level': S.storey, 'new_build': S.typeOfSale.astype(str).eq('1'),
                      'type': S.cls.map(TYPE), 'trait_property_class': S.cls, 'trait_property_type_raw': S.propertyType,
                      'trait_area_band': S.band, 'trait_land_area_m2': np.where(S.land, S.area, np.nan),
                      'trait_type_of_area': S.typeOfArea, 'trait_sale_type': S.typeOfSale.astype(str).map(SALE_TYPE),
                      'trait_tenure_class': S.ten_cls, 'trait_lease_years': pd.to_numeric(S.ten_yrs, errors='coerce'),
                      'trait_lease_start': pd.to_numeric(S.ten_start, errors='coerce'), 'trait_remaining_lease': S.rem,
                      'trait_floor_range': S.floorRange, 'trait_price_gross': S.gross, 'trait_bedrooms': None,
                      'geo_project': S.proj, 'geo_street': S.street, 'geo_district': S.district.astype(str).str.zfill(2),
                      'geo_segment': S.segment})
    Rr = pd.DataFrame({'obs_id': R.obs_id, 'object_id': R.obj, 'side': 'rent', 'concept': 'contract_mixed', 'date': R.date,
                       'value_nominal': (12 * R.rent).astype(float), 'floor_area_m2': R.band.map(band_mid),
                       'bedrooms': R.beds.where(R.beds > 0), 'type': R.cls.map(TYPE), 'trait_property_class': R.cls,
                       'trait_property_type_raw': R.propertyType, 'trait_area_band': R.band, 'trait_bedrooms': R.beds_lab,
                       'trait_tenure_class': R.ten_cls, 'trait_lease_years': pd.to_numeric(R.ten_yrs, errors='coerce'),
                       'trait_lease_start': pd.to_numeric(R.ten_start, errors='coerce'), 'trait_remaining_lease': R.rem,
                       'trait_ref_period': R.refPeriod, 'geo_project': R.proj, 'geo_street': R.street,
                       'geo_district': R.district.astype(str).str.zfill(2), 'geo_segment': R.proj.map(xw.segment)})
    df = pd.concat([Rr, P], ignore_index=True)
    df['geo_segment'] = df.geo_segment.fillna(df.geo_project.map(xw.segment))
    df['geo_town'] = df.geo_project.map(xw.town)
    df['geo_region'] = df.geo_project.map(xw.region)
    df['geo_national'] = 'SG'
    df['trait_town_source'] = df.geo_project.map(xw.town_source)
    df['trait_dist_nearest_hdb_m'] = df.geo_project.map(xw.dist_nearest_hdb_m)
    df['dataset'] = SLUG
    df['object_level'] = 'cell'
    df['currency'] = 'SGD'
    df['weight'] = 1.0
    for f in SCHEMA:
        if f not in df.columns:
            df[f] = None
    df['period'] = df.date.dt.year.astype(str) + 'Q' + df.date.dt.quarter.astype(str)
    df['value_real'], cpi_note = cpi_deflate(df.value_nominal, df.period, 'SGP')
    df['flag_regulated'] = False
    df['flag_social'] = False
    df['flag_nonstandard_let'] = False
    df['flag_renewal'] = None      # stamp-duty contracts mix new lettings and renewals; not labelled
    df.loc[df.side == 'rent', 'new_build'] = None
    for f in ['new_build', 'flag_regulated', 'flag_social', 'flag_nonstandard_let', 'flag_renewal']:
        df[f] = df[f].astype('boolean')
    for f in ['floor_area_m2', 'bedrooms', 'rooms', 'built_year', 'floor_level', 'deposit_nominal', 'value_real']:
        df[f] = pd.to_numeric(df[f], errors='coerce').astype(float)
    for f in ['wave', 'band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5']:
        df[f] = df[f].astype(object).where(df[f].notna(), None)
    for f in [c for c in df.columns if c.startswith('trait_')]:
        if df[f].dtype == object:
            df[f] = df[f].astype(object).where(df[f].notna(), None)
    df, band_info = attach_bands(df, SLUG, cfg['admin_levels'])
    df['cluster'] = df[cfg['cluster']]
    vr = validate_records(df, cfg)
    log('validate', vr['warnings'])
    df = df[list(SCHEMA) + GEO + sorted(c for c in df.columns if c.startswith('trait_'))]
    df.to_parquet(out, index=False)
    raw_files = sorted(glob.glob(RAW + '*.json'))
    meta = dict(slug=SLUG, adapter_version=ADAPTER_VERSION, built=time.strftime('%Y-%m-%d %H:%M'),
                source_files=[{'path': f.replace('\\', '/'), 'sha256': file_sha256(f)} for f in raw_files if not f.endswith('_fetch_log.json')]
                + [{'path': XWALK.as_posix(), 'sha256': file_sha256(XWALK)}],
                rows=int(len(df)), rows_by_side={k: int(v) for k, v in df.side.value_counts().items()},
                counts=counts, dropped=drops, cpi=cpi_note, bands=band_info, validation=vr)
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
    df = pd.read_parquet(path)
    meta = json.loads((RECORDS_DIR / f'{SLUG}_meta.json').read_text(encoding='utf-8'))
    L = []
    A = L.append
    A(f'# Adapter report: {SLUG}\n')
    A(f'Adapter version {ADAPTER_VERSION}; built {meta["built"]}. Script `std/adapters/{SLUG}.py`. Records '
      f'`{path.as_posix()}` ({len(df):,} rows) and `{SLUG}_meta.json`. Raw API responses and terms: '
      '`D:/Housing Data/sg_ura_20261115/SOURCE.md`.\n')
    A('## Sources and hashes\n')
    for f in meta['source_files']:
        A(f'- `{f["path"]}` sha256 `{f["sha256"]}`')
    A('\n## Rows\n')
    A('| side | concept | type | rows | objects | first | last |\n|---|---|---|---:|---:|---|---|')
    for (s, c, t), g in df.groupby(['side', 'concept', 'type']):
        A(f'| {s} | {c} | {t} | {len(g):,} | {g.object_id.nunique():,} | {g.date.min():%Y-%m} | {g.date.max():%Y-%m} |')
    A('\nRows by property class:\n')
    A('| class | price | rent |\n|---|---:|---:|')
    for t, r in df.groupby(['trait_property_class', 'side']).size().unstack(1).fillna(0).astype(int).iterrows():
        A(f'| {t} | {r.get("price", 0):,} | {r.get("rent", 0):,} |')
    A('\nPrice rows by sale type: ' + ', '.join(f'{k} {v:,}' for k, v in df[df.side == 'price'].trait_sale_type.value_counts().items()) + '.')
    A('\nRows by period:\n')
    A('| period | price | rent |\n|---|---:|---:|')
    for p_, r in df.groupby(['period', 'side']).size().unstack(1).fillna(0).astype(int).iterrows():
        A(f'| {p_} | {r.get("price", 0):,} | {r.get("rent", 0):,} |')
    A('\n## Dropped and kept rows\n')
    for k, v in meta['dropped'].items():
        A(f'- dropped, {k}: {v:,}')
    for k, v in meta['counts'].items():
        A(f'- {k}: {v}')
    A('\n## Geography and bands\n')
    for g in GEO:
        A(f'- `{g}`: {df[g].notna().mean():.1%} filled, {df[g].nunique():,} units')
    A(f'\nBands: {meta["bands"]}. value_real: {meta["cpi"]}.\n')
    # pairs within 365 days on the object, nearest-date sale per rent (ties: lowest obs_id)
    r = df[df.side == 'rent'][['obs_id', 'object_id', 'date', 'value_nominal', 'geo_town', 'geo_street', 'period', 'type',
                               'trait_property_class', 'floor_area_m2', 'trait_bedrooms']]
    p = df[df.side == 'price'][['obs_id', 'object_id', 'date', 'value_nominal', 'trait_remaining_lease', 'floor_level',
                                'trait_sale_type', 'trait_tenure_class']]
    m = r.merge(p, on='object_id', suffixes=('_r', '_p'))
    m['agap'] = (m.date_p - m.date_r).dt.days.abs()
    m = m[m.agap <= 365].sort_values(['obs_id_r', 'agap', 'obs_id_p']).drop_duplicates('obs_id_r')
    pp = p[['obs_id', 'object_id', 'date']]
    z = m[['obs_id_r', 'obs_id_p', 'object_id', 'date_r', 'date_p']].merge(pp, on='object_id')
    z = z[(z.obs_id != z.obs_id_p) & ((z.date - z.date_p).dt.days.abs() > 365) & ((z.date - z.date_r).dt.days.abs() > 365)]
    rr = r[['obs_id', 'object_id', 'date']]
    r2 = m[['obs_id_r', 'object_id', 'date_r']].merge(rr, on='object_id')
    r2 = r2[(r2.obs_id != r2.obs_id_r) & ((r2.date - r2.date_r).dt.days.abs() >= 180)]
    hz = m.obs_id_r.isin(z.obs_id_r)
    hr = m.obs_id_r.isin(r2.obs_id_r)
    A('## Same-object pairs and instruments (counted here; the engine forms its own)\n')
    A(f'- Rent records with a sale of the same project x class x area band within 365 days: {len(m):,} records '
      f'({(m.type == "flat").sum():,} flat, {(m.type == "house").sum():,} house), {m.object_id.nunique():,} objects, '
      f'{m.obs_id_p.nunique():,} distinct sales. The engine then keeps one rent per sale (the nearest), so its pair count is lower.')
    A(f'- With a price instrument (another sale of the object > 365 days from both pair dates): {int(hz.sum()):,}; '
      f'with a rent instrument (another contract of the object >= 180 days from the pair contract): {int(hr.sum()):,}; '
      f'both: {int((hz & hr).sum()):,}.')
    A('- Instruments are other units of the same project, class and floor-area band (no unit identifier on either side).\n')
    m['lr'] = np.log(m.value_nominal_r)
    m['lp'] = np.log(m.value_nominal_p)
    m['tq'] = m.geo_town.astype(str) + '|' + m.period
    m['sq'] = m.geo_street.astype(str) + '|' + m.period
    m['lsqm'] = np.log(m.floor_area_m2)
    A('## Descriptive OLS slope within cells (sanity check, not a result)\n')
    A('ln annual rent on ln price of the nearest-date same-cell sale within 365 days, rent-record level, no trims, no instrument.\n')
    A('| cell | sample | controls | slope | N | cells |\n|---|---|---|---:|---:|---:|')
    sl = {}
    for cell, lab_ in [('tq', 'town x quarter'), ('sq', 'street x quarter')]:
        for smp, mm in [('pooled', m), ('flat', m[m.type == 'flat'])]:
            for cn, ctrl in [('C0', None), ('C1', ['trait_property_class', 'lsqm']),
                             ('C2', ['trait_property_class', 'lsqm', 'trait_tenure_class', 'trait_remaining_lease', 'floor_level',
                                     'trait_sale_type', 'trait_bedrooms'])]:
                if cn == 'C2' and cell == 'sq': continue
                mm2 = mm.copy()
                if ctrl:
                    for c in ctrl:
                        if mm2[c].dtype == object: mm2[c] = mm2[c].fillna('NA')
                    mm2['trait_remaining_lease'] = mm2.trait_remaining_lease.fillna(mm2.trait_remaining_lease.median())
                    mm2['floor_level'] = mm2.floor_level.fillna(mm2.floor_level.median())
                try:
                    b, n, g = within_ols(mm2, cell, ctrl)
                except Exception as e:  # report, do not hide
                    A(f'| {lab_} | {smp} | {cn} | error {type(e).__name__} | | |'); continue
                sl[(cell, smp, cn)] = round(b, 3)
                A(f'| {lab_} | {smp} | {cn} | {b:.3f} | {n:,} | {g:,} |')
    A('\n## Notes and decisions\n')
    A('1. Object = project x property class x floor-area band (the registry link, a matched cell). Rented and sold units '
      'are in general different units of the same cell; same-object pairs and instruments are cell-level, not unit-level.')
    A('2. Rent concept contract_mixed (stamp-duty contracts include renewals, unlabelled): main row labelled renewal status unknown.')
    A('3. Landed sales with land area (typeOfArea Land) do not enter pairs (rental bands are floor areas).')
    A('4. Towns are an approximate planning-area assignment by nearest HDB blocks (std/geo/_scripts/geo_sg_ura.py).')
    A('5. API window: last 5 years only (rents 2021-10 to 2026-09, sales 2021-11 to 2026-11), so the price instrument '
      '(another sale > 365 days from both pair dates) and E4 changes are limited to that window.')
    (H / 'std' / 'adapters' / f'{SLUG}_REPORT.md').write_text('\n'.join(L) + '\n', encoding='utf-8')
    log('report written; sanity', sl, 'pairs (rent records)', len(m))


if __name__ == '__main__':
    build()
    report()
