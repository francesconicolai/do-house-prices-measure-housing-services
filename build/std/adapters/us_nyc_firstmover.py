# Adapter us_nyc_firstmover (std/SPEC.md sections 2 and 9): FirstMover asking rents (StreetEasy-derived listings,
# Feb 2025 - Oct 2026) x NYC Department of Finance condo, co-op and one-family sales (2003 - Oct 2026), same apartment.
# Writes D:/Housing Analysis/STD_20261114/records/us_nyc_firstmover.parquet, us_nyc_firstmover_meta.json and
# std/adapters/us_nyc_firstmover_REPORT.md.
#
# Definitions follow intl/us_nyc/nyc_ladder_v2.py (read, not imported):
# - Object = apartment. Condo unit: borough|block|lot (unit lots >= 1001). Co-op unit: borough|block|lot|apartment, with
#   the apartment from APARTMENT NUMBER or, when blank, the text after the comma in ADDRESS (co-op fix). One-family
#   house: H|borough|block|lot.
# - Price records: every arm's-length unit sale (price >= $50,000, not a multi-unit same-block same-day same-price sale,
#   one distinct price per unit and day), nominal USD, sale date. Sources: DOF annualized workbooks 2003-2015 (parquet
#   cache built by the old script), Socrata w2pb-icbu 2016-2025, DOF rolling sales vintage 2026-11-10
#   (us_nyc_sales_20261114, sale dates 2025-11 to 2026-10; rows duplicating an annualized sale are dropped). The older
#   rolling copy usep-8jbt (to 2026-09) is superseded and not read.
# - Rent records: every NYC FirstMover listing (distinct listing id, first appearance), first asking monthly rent x 12,
#   listing timestamp as date. Listings link to a unit key by borough + house number + street + unit (address keys that
#   map to exactly one unit key); whole-house listings link to one-family sales by address. Unlinked listings are kept
#   with a listing-address object id (they feed area aggregates, not same-object pairs).
# - No pairing and no time adjustment here. The old build paired the first listing with the nearest sale at any
#   distance (median 6.9 years) and adjusted the price to 2025H1 with a borough x tenure repeat-sales index; the engine
#   now forms pairs and time cells from the nominal records and dates.
# Version 1.1 (2026-11-15), unit identity (std/VALIDATION.md, NYC unit-identity fix): 19 percent of E2 pairs had an
#   'other listing' of the same apartment more than 0.5 log points from the pair rent. Causes and rules:
#   - DOF class 17 'CONDO COOPS' (co-op apartments on a condop's single residential lot) was read as condo and keyed by
#     lot only, so every apartment of such a building was one object; now keyed by lot + apartment like co-ops. Condo
#     unit lots whose sales carry 2+ distinct apartment labels are keyed by lot + apartment as well.
#   - Generic unit labels (RES, RENTAL, BUILDING, ...) form no unit key on either side.
#   - Listings of one unit key must agree on bedrooms (strict modal count; others unlinked, all if tied) and on size
#     (listing sqft spread <= 1.5x, else listings with sqft unlinked).
#   - Re-posts: listings of one object within 90 days of the vacancy episode's first listing are dropped.
#   - Non-standard lets (SPEC 10.13): furnished, stated lease under 12 months, room or share in the unit label ->
#     flag_nonstandard_let (kept, flagged).
# Run from the project root: py std/adapters/us_nyc_firstmover.py
from __future__ import annotations
import glob, json, re, sys, time
from pathlib import Path
import numpy as np
import pandas as pd

H = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(H / 'std'))
from common import (validate_records, load_config, file_sha256, cpi_deflate, attach_bands, RECORDS_DIR, SCHEMA,  # noqa: E402
                    fwl_residuals, iv_ratio, ols_slope, control_matrix, drop_singletons)

ADAPTER_VERSION = '1.1 (2026-11-15, unit-identity fix)'
SLUG = 'us_nyc_firstmover'
RENT_GLOB = 'D:/Housing Data/worldwide_rent_price_20261113/raw/RP119_nyc_firstmover/repo/public/data/20*.csv'
OLD_CACHE = 'D:/Housing Data/us_nyc_sales/work/dof_sales_2003_2015.parquet'
OLD_DIR = 'D:/Housing Data/us_nyc_sales/raw/dof_annualized_sales/'
ANN = 'D:/Housing Data/us_nyc_sales/raw/socrata/w2pb-icbu_nyc_citywide_annualized_calendar_sales_update.csv'
ROLL_DIR = 'D:/Housing Data/us_nyc_sales_20261114/raw/dof_rolling_sales/'
MIN_PRICE = 50_000
SQFT_M2 = 0.09290304
BORO = {'Manhattan': 1, 'Bronx': 2, 'Brooklyn': 3, 'Queens': 4, 'Staten Island': 5}
BORO_CD = {1: 'MN', 2: 'BX', 3: 'BK', 4: 'QN', 5: 'SI'}
UNIT_CATS = {'04', '09', '10', '12', '13', '15', '16', '17'}
COOP_CATS = {'09', '10', '17'}   # co-op walk-up, co-op elevator, condo co-op (co-op apartments on a condop's residential lot)
# 1.1: unit labels that name no apartment (the residential portion of a condop, a whole building, a placeholder); they
# cannot form a unit key on either side.
GENERIC_UNITS = {'RES', 'RESI', 'RESIDENTIAL', 'RENTAL', 'RENTALS', 'BLDG', 'BUILDING', 'ENTIRE', 'ENTIREBUILDING', 'WHOLE',
                 'ALL', 'NA', 'NONE', 'TBD', 'X', 'UNIT', 'APT', 'COMM', 'COMMERCIAL', 'STORE', 'RETAIL', 'PARKING', 'PKG'}
REPOST_DAYS = 90      # 1.1: listings of the same object within 90 days of an episode's first listing = one vacancy
SIZE_SPREAD = 1.5     # 1.1: max/min listing sqft of one unit key above this = not one apartment
COLS = ['BOROUGH', 'NEIGHBORHOOD', 'BUILDING CLASS CATEGORY', 'BLOCK', 'LOT', 'ADDRESS', 'APARTMENT NUMBER', 'ZIP CODE',
        'YEAR BUILT', 'SALE PRICE', 'SALE DATE']
GEO_ANN = ['Community Board', 'Census Tract 2020', 'Neighborhood Tabulation Area (NTA) (2020)']
TOK = {'ST': 'STREET', 'STR': 'STREET', 'STREET': 'STREET', 'AVE': 'AVENUE', 'AV': 'AVENUE', 'AVENUE': 'AVENUE',
       'PL': 'PLACE', 'RD': 'ROAD', 'BLVD': 'BOULEVARD', 'BLV': 'BOULEVARD', 'DR': 'DRIVE', 'PKWY': 'PARKWAY',
       'PKY': 'PARKWAY', 'LN': 'LANE', 'TER': 'TERRACE', 'TERR': 'TERRACE', 'CT': 'COURT', 'SQ': 'SQUARE',
       'HWY': 'HIGHWAY', 'EXPY': 'EXPRESSWAY', 'CIR': 'CIRCLE', 'PLZ': 'PLAZA', 'E': 'EAST', 'W': 'WEST', 'N': 'NORTH',
       'S': 'SOUTH'}
GEO = ['geo_building', 'geo_tract', 'geo_nta', 'geo_dof_neighbourhood', 'geo_zip', 'geo_community_district',
       'geo_borough', 'geo_city']
T0 = time.time()


def log(*a):
    print(f'[{time.time() - T0:6.0f}s]', *a, flush=True)


# ------------------------------------------------------------------ text normalisation (as in nyc_ladder_v2.py)
def norm_street(s):
    if not isinstance(s, str):
        return None, None
    s = s.upper().replace('.', ' ').replace('#', ' ')
    s = re.sub(r'\s+', ' ', s).strip()
    m = re.match(r'^(\d+(?:\s*-\s*\d+)?[A-Z]?)\s+(.*)$', s)
    if not m:
        return None, None
    hn = re.sub(r'[\s-]', '', m.group(1))
    rest = re.sub(r'\b(\d+)(ST|ND|RD|TH)\b', r'\1', m.group(2))
    toks = rest.split(' ')
    out = []
    for i, t in enumerate(toks):
        if t == 'ST' and i < len(toks) - 1:
            out.append('SAINT')
        elif t in ('E', 'W', 'N', 'S') and i > 0 and i == len(toks) - 1:
            out.append(t)
        else:
            out.append(TOK.get(t, t))
    return hn, ' '.join(out)


def norm_unit(u):
    if not isinstance(u, str):
        return None
    u = u.upper().strip()
    u = re.sub(r'\b(APT|APARTMENT|UNIT|NO|STE|SUITE)\b', '', u)
    u = re.sub(r'[\s#\-./,]', '', u)
    u = re.sub(r'^0+(?=[0-9A-Z])', '', u)
    if not u or u in GENERIC_UNITS or re.fullmatch(r'0+', u):
        return None
    return u


def parse_floor(u):
    """Floor from a normalised unit label: (floor or nan, penthouse, ground)."""
    if not isinstance(u, str) or not u:
        return np.nan, False, False
    if u.startswith('PH'):
        return np.nan, True, False
    if u in ('G', 'GF', 'GARDEN', 'GRDN', 'BSMT', 'B', 'LL', 'GRD') or u.startswith('GARDEN'):
        return 0.0, False, True
    m = re.match(r'^[A-Z]?(\d+)([A-Z]{1,2})?$', u)
    if not m:
        return np.nan, False, False
    d, suf = m.group(1), m.group(2)
    if suf:
        f = int(d)
    elif len(d) >= 3:
        f = int(d[:-2])
    else:
        return np.nan, False, False
    if f > 100:
        return np.nan, False, False
    return float(f), False, f <= 1


def tract_geoid(boro, ct, lab):
    """DOF 'Census Tract 2020' (e.g. '31', '1901') -> 2020 tract GEOID via the DCP relationship labels."""
    if pd.isna(ct) or pd.isna(boro):
        return None
    c = str(ct).strip()
    g = lab.get((str(int(boro)), c))
    if g is None and len(c) > 2:
        g = lab.get((str(int(boro)), c[:-2] + '.' + c[-2:]))
    return g


# ------------------------------------------------------------------ sales
def read_sales():
    files = []
    old = pd.read_parquet(OLD_CACHE)
    old['src'] = 'old'
    files.append(OLD_CACHE)
    a = pd.read_csv(ANN, dtype=str, usecols=COLS + GEO_ANN)
    a['src'] = 'ann'
    files.append(ANN)
    rl = []
    for f in sorted(glob.glob(ROLL_DIR + 'rollingsales_*.xlsx')):
        x = pd.read_excel(f, header=4, dtype=str)
        x.columns = [re.sub(r'\s+', ' ', str(c)).strip().upper() for c in x.columns]
        x = x[[c for c in COLS if c in x.columns]].copy()
        x['src'] = 'roll'
        rl.append(x)
        files.append(f)
    r = pd.concat(rl, ignore_index=True)
    s = pd.concat([old, a, r], ignore_index=True)
    for c in COLS:
        s[c] = s[c].astype(str).str.strip().replace({'nan': None, '': None, 'None': None})
    s['date'] = pd.to_datetime(s['SALE DATE'], errors='coerce', format='mixed')
    n_read = {k: int(v) for k, v in s.src.value_counts().items()}
    s = s[((s.src == 'old') & (s.date.dt.year <= 2015)) | ((s.src == 'ann') & (s.date.dt.year.between(2016, 2025)))
          | (s.src == 'roll')].copy()
    return s, files, n_read


def prep_sales(s, drops):
    s['cat'] = s['BUILDING CLASS CATEGORY'].fillna('').str.strip().str[:2]
    s['catname'] = s['BUILDING CLASS CATEGORY'].fillna('').str.upper()
    s['price'] = pd.to_numeric(s['SALE PRICE'].fillna('').str.replace(r'[,$]', '', regex=True), errors='coerce')
    for c in ['BOROUGH', 'BLOCK', 'LOT']:
        s[c] = pd.to_numeric(s[c], errors='coerce').astype('Int64')
    n0 = len(s)
    s = s[s.BOROUGH.between(1, 5) & s.BLOCK.notna() & s.LOT.notna() & s.date.notna()].copy()
    drops['sales: invalid borough, block, lot or date'] = n0 - len(s)
    s['yb'] = pd.to_numeric(s['YEAR BUILT'], errors='coerce')
    s.loc[(s.yb < 1700) | (s.yb > 2027), 'yb'] = np.nan
    st = s['ADDRESS'].fillna('').str.split(',', n=1)
    s['addr_street'] = st.str[0]
    s['addr_apt'] = st.str[1].fillna('').str.replace(',', ' ').str.strip()
    s['apt_raw'] = s['APARTMENT NUMBER'].where(s['APARTMENT NUMBER'].fillna('').str.strip() != '', s['addr_apt'])
    s['apt'] = s['apt_raw'].map(norm_unit)
    hs = s['addr_street'].map(norm_street)
    s['hn'] = hs.str[0]
    s['street_n'] = hs.str[1]
    s['nbhd'] = s.BOROUGH.astype(str) + '_' + s.NEIGHBORHOOD.fillna('').str.strip().str.upper()
    s['zip'] = s['ZIP CODE'].fillna('').str[:5]
    pos = s[s.price > 0]
    la = pos['LOT'].astype(str) + '|' + pos['apt'].fillna('')
    g2 = la.groupby([pos.BOROUGH, pos.BLOCK, pos.date, pos.price]).transform('nunique')
    s['multi'] = False
    s.loc[pos.index[g2.values > 1], 'multi'] = True
    return s


def unit_sales(s, drops, link_diag=None):
    u = s[s.cat.isin(UNIT_CATS)].copy()
    # 1.1: tenure by class code. Category 17 'CONDO COOPS' is co-op apartments sold on the single residential lot of a
    # condop building; 1.0 read the name ('CONDO' and 'COOP') as condo and keyed every apartment of the building on that
    # one lot (e.g. 300 East 40th Street: 60+ apartments on lot 1003), so different apartments shared one object.
    u['coop'] = u.cat.isin(COOP_CATS)
    u['condo_lot'] = (~u.coop) & (u.LOT >= 1001)
    key = u.BOROUGH.astype(str) + '|' + u.BLOCK.astype(str) + '|' + u.LOT.astype(str)
    # 1.1: a condo unit lot is one apartment only if its sales carry at most one apartment label; lots whose sales carry
    # two or more distinct labels (billing lots, mis-keyed lots) are keyed by lot and apartment, like co-ops.
    nlab = u[u.condo_lot].groupby(key[u.condo_lot]).apt.nunique()
    multi_lab = u.condo_lot & key.map(nlab).fillna(0).gt(1)
    if link_diag is not None:
        link_diag['condo_lots_with_2plus_apartment_labels'] = int((nlab > 1).sum())
        link_diag['sales_on_condo_lots_with_2plus_labels'] = int(multi_lab.sum())
        link_diag['category17_condo_coop_sales_keyed_by_apartment'] = int((u.cat == '17').sum())
    u.loc[multi_lab, 'condo_lot'] = False
    u['ukey'] = np.where(u.condo_lot, key, key + '|' + u.apt.fillna('NA'))
    n = len(u)
    u = u[~((~u.condo_lot) & u.apt.isna())]
    drops['price: co-op or non-unit-lot condo sale without apartment number'] = n - len(u)
    key = key.loc[u.index]
    u['bldg'] = np.where(u.coop, 'L' + key, 'A' + u.BOROUGH.astype(str) + '|' + u.BLOCK.astype(str) + '|'
                         + u.hn.fillna('') + '|' + u.street_n.fillna(''))
    u['tenure'] = np.where(u.coop, 'coop', 'condo')
    h = s[s.cat == '01'].copy()
    h['coop'] = False
    h['ukey'] = 'H' + h.BOROUGH.astype(str) + '|' + h.BLOCK.astype(str) + '|' + h.LOT.astype(str)
    h['bldg'] = h.ukey
    h['tenure'] = 'house'
    c = pd.concat([u, h], ignore_index=True)
    c['prio'] = c.src.map({'ann': 0, 'roll': 1, 'old': 2})
    c = c.sort_values('prio')
    n = len(c)
    c = c[~c.duplicated(subset=['ukey', 'date', 'price'], keep='first')]
    drops['price: duplicate of the same sale in another DOF source'] = n - len(c)
    n = len(c)
    c = c[c.price >= MIN_PRICE]
    drops[f'price: sale price below ${MIN_PRICE:,} (non-market transfer)'] = n - len(c)
    n = len(c)
    c = c[~c.multi]
    drops['price: multi-unit same-block same-day same-price sale'] = n - len(c)
    g = c.groupby(['ukey', 'date'])['price'].transform('nunique')
    n = len(c)
    c = c[g == 1]
    c = c[~c.duplicated(subset=['ukey', 'date'])]
    drops['price: several prices or rows for one unit and day'] = n - len(c)
    c = c.sort_values(['ukey', 'date'])
    c['nth'] = c.groupby('ukey').cumcount()
    c['sponsor'] = (c.nth == 0) & (c.yb >= 2005) & (c.date.dt.year - c.yb <= 4)
    return c


def address_map(df, key_cols, val):
    """Address key -> val where the key maps to exactly one value."""
    k = df[key_cols[0]].astype(str)
    for c in key_cols[1:]:
        k = k + '|' + df[c].astype(str)
    m = pd.DataFrame({'k': k, 'v': df[val].astype(str)}).drop_duplicates()
    nk = m.groupby('k').v.nunique()
    m = m[m.k.map(nk) == 1].drop_duplicates('k').set_index('k').v
    return m, int((nk > 1).sum())


# ------------------------------------------------------------------ listings
def read_listings(drops):
    use = ['created_at_utc', 'id', 'street', 'unit', 'neighborhood', 'borough', 'zip_code', 'state', 'latitude',
           'longitude', 'building_type', 'bedrooms', 'bathrooms', 'half_baths', 'sqft', 'furnished',
           'is_new_development', 'lease_months', 'months_free', 'price', 'net_effective_price', 'no_fee',
           'source_type', 'has_videos', 'has_3d_tour', 'media_asset_count']
    files = sorted(glob.glob(RENT_GLOB))
    L = pd.concat([pd.read_csv(f, dtype=str, usecols=use) for f in files], ignore_index=True)
    n_rows = len(L)
    L = L.drop_duplicates('id')
    drops['rent: repeated rows of the same listing id across monthly files'] = n_rows - len(L)
    n = len(L)
    L = L[L.borough.isin(BORO)].copy()
    drops['rent: listing outside the five boroughs (mostly New Jersey)'] = n - len(L)
    L['boro'] = L.borough.map(BORO)
    L['rent'] = pd.to_numeric(L.price, errors='coerce')
    L['nep'] = pd.to_numeric(L.net_effective_price, errors='coerce')
    L['date'] = pd.to_datetime(L.created_at_utc, errors='coerce')
    n = len(L)
    L = L[(L.rent >= 500) & L.date.notna()].copy()
    drops['rent: monthly asking rent below $500, missing, or no timestamp'] = n - len(L)
    hs = L.street.map(norm_street)
    L['hn'] = hs.str[0]
    L['street_n'] = hs.str[1]
    L['apt'] = L.unit.map(norm_unit)
    for c in ['bedrooms', 'bathrooms', 'half_baths', 'sqft', 'lease_months', 'months_free', 'media_asset_count']:
        L[c] = pd.to_numeric(L[c], errors='coerce')
    for c in ['furnished', 'is_new_development', 'no_fee', 'has_videos', 'has_3d_tour']:
        L[c] = L[c].astype(str).str.lower() == 'true'
    L['zip'] = L.zip_code.fillna('').str[:5]
    return L, files, n_rows


def boolcol(x):
    return pd.Series(x).astype('boolean')


def finish(df, drops):
    for f in SCHEMA:
        if f not in df.columns:
            df[f] = None
    df['period'] = df.date.dt.year.astype(str) + 'Q' + df.date.dt.quarter.astype(str)
    df['value_real'], cpi_note = cpi_deflate(df.value_nominal, df.date.dt.year, 'USA')
    for f in ['new_build', 'flag_regulated', 'flag_social', 'flag_nonstandard_let', 'flag_renewal']:
        df[f] = df[f].astype('boolean')
    for f in ['floor_area_m2', 'bedrooms', 'rooms', 'built_year', 'floor_level', 'deposit_nominal', 'value_real']:
        df[f] = pd.to_numeric(df[f], errors='coerce').astype(float)
    for f in ['wave', 'band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5'] + GEO:
        df[f] = df[f].astype(object).where(df[f].notna(), None)
    df['date'] = df.date.dt.normalize()
    return df, cpi_note


def build() -> Path:
    cfg = load_config(SLUG)
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    out = RECORDS_DIR / f'{SLUG}.parquet'
    drops = {}
    # ---------------- sales
    s, sale_files, n_read = read_sales()
    log('DOF rows read by source', n_read, 'kept by source-year rule', len(s))
    s = prep_sales(s, drops)
    # geography lookups from the 2016-2025 annualized rows (tract, NTA, community board) and all rows (DOF nbhd)
    rel = pd.read_excel('D:/Housing Data/pop_us_20261114/nyc2020census_tract_nta_cdta_relationships.xlsx', dtype=str)
    lab = {(r.BoroCode, r.CTLabel): r.GEOID for r in rel.itertuples()}
    a = s[s.src == 'ann'].copy()
    a['tract'] = [tract_geoid(b, c, lab) for b, c in zip(a.BOROUGH, a['Census Tract 2020'])]
    a['nta'] = a['Neighborhood Tabulation Area (NTA) (2020)'].where(
        a['Neighborhood Tabulation Area (NTA) (2020)'].fillna('').str.match(r'^[A-Z]{2}\d{2}'))
    cb = pd.to_numeric(a['Community Board'], errors='coerce')
    a['cd'] = [BORO_CD[int(b)] + f'{int(c) % 100:02d}' if pd.notna(c) and int(c) // 100 == int(b) else None
               for b, c in zip(a.BOROUGH, cb)]
    blk = a.BOROUGH.astype(str) + '|' + a.BLOCK.astype(str)

    def modal(key, v):
        d = pd.DataFrame({'k': key, 'v': v}).dropna()
        return d.groupby(['k', 'v']).size().reset_index(name='n').sort_values('n').drop_duplicates('k', keep='last').set_index('k').v
    geo_blk = {g: modal(blk, a[g]) for g in ['tract', 'nta', 'cd']}
    sblk = s.BOROUGH.astype(str) + '|' + s.BLOCK.astype(str)
    nb_ann = modal(blk, a.nbhd)
    nb_all = modal(sblk, s.nbhd)
    geo_blk['nbhd'] = nb_ann.combine_first(nb_all)
    log('block geography: blocks with tract', len(geo_blk['tract']), 'nta', len(geo_blk['nta']), 'cd', len(geo_blk['cd']),
        'dof nbhd', len(geo_blk['nbhd']))
    # address -> block (all building classes), for listings not linked to a unit
    addr_blk, n_amb_blk = address_map(s[s.hn.notna() & s.street_n.notna()], ['BOROUGH', 'hn', 'street_n'], 'BLOCK')
    key_diag = {}
    c = unit_sales(s, drops, key_diag)
    log('clean unit and house sales', len(c), 'objects', c.ukey.nunique(), 'years', c.date.dt.year.min(), c.date.dt.year.max())
    # ---------------- listings and link
    L, rent_files, n_rent_rows = read_listings(drops)
    u_addr = c[c.tenure != 'house']
    amap, n_amb = address_map(u_addr[u_addr.hn.notna() & u_addr.street_n.notna() & u_addr.apt.notna()],
                              ['BOROUGH', 'hn', 'street_n', 'apt'], 'ukey')
    lk = L.boro.astype(str) + '|' + L.hn.fillna('') + '|' + L.street_n.fillna('') + '|' + L.apt.fillna('')
    L['ukey'] = lk.map(amap)
    hs_ = c[c.tenure == 'house']
    hmap, _ = address_map(hs_[hs_.hn.notna() & hs_.street_n.notna()], ['BOROUGH', 'hn', 'street_n'], 'ukey')
    hl = L.building_type.isin(['HOUSE', 'TOWNHOUSE', 'SINGLEFAMILY']) & (L.apt.isna() | (L.apt == 'HOUSE'))
    ak = L.boro.astype(str) + '|' + L.hn.fillna('') + '|' + L.street_n.fillna('')
    L.loc[hl, 'ukey'] = ak[hl].map(hmap)
    n_link_raw = int(L.ukey.notna().sum())
    # 1.1 unit-identity rules on the listing side. A unit key is one apartment only if its listings agree on the
    # bedroom count (listings off the key's strict modal count are unlinked; with no strict mode all are unlinked) and
    # on size (listing sqft of the key spread by at most a factor of SIZE_SPREAD, else all listings with sqft unlinked).
    lk_ = L[L.ukey.notna()]
    bc = lk_.dropna(subset=['bedrooms']).groupby(['ukey', 'bedrooms']).size().rename('n').reset_index()
    bc = bc.sort_values(['ukey', 'n'], ascending=[True, False])
    top = bc.groupby('ukey').head(2).copy()
    top['rk'] = top.groupby('ukey').cumcount()
    t1 = top[top.rk == 0].set_index('ukey')
    t2 = top[top.rk == 1].set_index('ukey').n.reindex(t1.index).fillna(0)
    mode_bed = t1.bedrooms.where(t1.n > t2)            # NaN where the mode is tied
    mb = L.ukey.map(mode_bed)
    tied = L.ukey.notna() & L.ukey.isin(t1.index[t1.n <= t2]) & L.bedrooms.notna()
    off_bed = L.ukey.notna() & L.bedrooms.notna() & mb.notna() & (L.bedrooms != mb)
    L.loc[off_bed | tied, 'ukey'] = None
    sq = L.sqft.where((L.sqft >= 200) & (L.sqft <= 10000))
    spread = sq.groupby(L.ukey).agg(lambda x: x.max() / x.min() if x.notna().sum() >= 2 else 1.0)
    off_size = L.ukey.notna() & sq.notna() & L.ukey.map(spread).gt(SIZE_SPREAD)
    L.loc[off_size, 'ukey'] = None
    bmap, _ = address_map(u_addr[u_addr.hn.notna() & u_addr.street_n.notna()], ['BOROUGH', 'hn', 'street_n'], 'bldg')
    link = dict(listings_nyc=len(L), listings_linked_before_consistency=n_link_raw,
                unlinked_bedrooms_off_mode=int(off_bed.sum()), unlinked_bedrooms_mode_tied=int(tied.sum()),
                unlinked_size_spread=int(off_size.sum()),
                listings_linked=int(L.ukey.notna().sum()), objects_linked=int(L.ukey.nunique()),
                ambiguous_unit_address_keys=n_amb, ambiguous_address_block_keys=n_amb_blk,
                whole_house_listings=int(hl.sum()), whole_house_listings_linked=int(L.ukey[hl].notna().sum()), **key_diag)
    log('link', link)
    # object attributes from sales (mode over the object's sales)
    obj = c.sort_values('date').groupby('ukey').agg(BOROUGH=('BOROUGH', 'last'), BLOCK=('BLOCK', 'last'),
                                                    bldg=('bldg', 'last'), tenure=('tenure', 'last'), yb=('yb', 'median'),
                                                    cat=('cat', 'last'), apt=('apt', 'last'))
    # ---------------- price records
    P = pd.DataFrame({'obs_id': 'S|' + c.ukey + '|' + c.date.dt.strftime('%Y-%m-%d'), 'object_id': c.ukey.values,
                      'side': 'price', 'concept': 'transaction', 'date': c.date.values,
                      'value_nominal': c.price.astype(float).values, 'type': np.where(c.tenure == 'house', 'house', 'flat'),
                      'built_year': c.yb.values, 'new_build': c.sponsor.values,
                      'trait_tenure': c.tenure.values, 'trait_coop': (c.tenure == 'coop').values,
                      'trait_elevator': c.cat.isin(['10', '13']).values, 'trait_dof_class_category': c.cat.values,
                      'trait_source': c.src.map({'old': 'DOF annualized workbook 2003-2015', 'ann': 'DOF annualized (Socrata w2pb-icbu) 2016-2025',
                                                 'roll': 'DOF rolling sales vintage 2026-11-10'}).values,
                      'blk': (c.BOROUGH.astype(str) + '|' + c.BLOCK.astype(str)).values, 'geo_building': c.bldg.values,
                      'geo_zip': c.zip.values, 'geo_borough': c.BOROUGH.astype(str).values})
    fl = c.apt.where(c.tenure != 'house').map(parse_floor)
    P['floor_level'] = fl.str[0].values
    P['trait_penthouse'] = fl.str[1].values
    P['trait_ground'] = fl.str[2].values
    # ---------------- rent records
    lo = L.ukey.map(obj.bldg)
    unl_bldg = 'R' + ak
    L['bldg'] = lo.fillna(ak.map(bmap)).fillna(unl_bldg)
    oblk = L.ukey.map(obj.BOROUGH.astype(str) + '|' + obj.BLOCK.astype(str))
    L['blk'] = oblk.fillna(L.boro.astype(str) + '|' + ak.map(addr_blk).fillna('NA'))
    L.loc[L.blk.str.endswith('|NA'), 'blk'] = None
    unl_obj = np.where(L.hn.notna() & L.street_n.notna(),
                       'L' + ak + '|' + L.apt.fillna(''), 'LID|' + L.id.astype(str))
    fl = L.apt.map(parse_floor)
    has_sqft = (L.sqft >= 200) & (L.sqft <= 10000)
    yb = L.ukey.map(obj.yb)
    ten = L.ukey.map(obj.tenure)
    tenure = ten.fillna('unlinked')
    is_house = (ten == 'house') | (ten.isna() & hl)
    R = pd.DataFrame({'obs_id': 'R|' + L.id.astype(str), 'object_id': L.ukey.fillna(pd.Series(unl_obj, index=L.index)).values,
                      'side': 'rent', 'concept': 'asking', 'date': L.date.values,
                      'value_nominal': (12 * L.rent).astype(float).values,
                      'type': np.where(is_house, 'house', 'flat'),
                      'floor_area_m2': np.where(has_sqft, L.sqft * SQFT_M2, np.nan), 'bedrooms': L.bedrooms.clip(upper=8).values,
                      'built_year': yb.values, 'floor_level': fl.str[0].values, 'new_build': L.is_new_development.values,
                      'trait_tenure': tenure.values, 'trait_coop': (ten == 'coop').values,
                      'trait_elevator': L.ukey.map(obj.cat).isin(['10', '13']).values,
                      'trait_dof_class_category': L.ukey.map(obj.cat).values,
                      'trait_source': 'FirstMover listing (StreetEasy-derived)',
                      'trait_linked_to_dof_unit': L.ukey.notna().values,
                      'trait_bathrooms': L.bathrooms.clip(upper=4).values, 'trait_half_baths': L.half_baths.fillna(0).clip(upper=2).values,
                      'trait_log_sqft': np.where(has_sqft, np.log(L.sqft.where(has_sqft, 1.0)), np.nan),
                      'trait_sqft_missing': (~has_sqft).values,
                      'trait_log_floor': np.log1p(fl.str[0]).values, 'trait_floor_missing': fl.str[0].isna().values,
                      'trait_penthouse': fl.str[1].values, 'trait_ground': fl.str[2].values,
                      'trait_furnished': L.furnished.values, 'trait_no_fee': L.no_fee.values,
                      'trait_months_free_any': (L.months_free.fillna(0) > 0).values,
                      'trait_lease_months': L.lease_months.values, 'trait_log_media': np.log1p(L.media_asset_count.fillna(0)).values,
                      'trait_has_video': L.has_videos.values, 'trait_has_3d': L.has_3d_tour.values,
                      'trait_source_type': L.source_type.fillna('NA').values, 'trait_building_type': L.building_type.fillna('NA').values,
                      'trait_listing_neighbourhood': L.neighborhood.values,
                      'trait_rent_net_effective': np.where(L.nep > 0, 12 * L.nep, 12 * L.rent),
                      'trait_latitude': pd.to_numeric(L.latitude, errors='coerce').values,
                      'trait_longitude': pd.to_numeric(L.longitude, errors='coerce').values,
                      'blk': L.blk.values, 'geo_building': L.bldg.values, 'geo_zip': L.zip.values,
                      'geo_borough': L.boro.astype(str).values})
    # 1.1 non-standard lets (SPEC 10.13, 10.22): furnished listings (corporate and short lets in this market), stated
    # leases under 12 months, and rooms or shares named in the unit label. Kept as records, flagged.
    utxt = L.unit.fillna('').str.upper()
    room = utxt.str.contains(r'\bROOMS?\b|\bRM\b|SHARE|SHARED|\bBEDROOM\b', regex=True)
    short = L.lease_months.notna() & (L.lease_months < 12)
    nonstd = (L.furnished | short | room).values
    R['flag_nonstandard_let'] = nonstd
    R['trait_nonstandard_reason'] = np.select([room.values, short.values, L.furnished.values], ['room or share', 'lease under 12 months', 'furnished'], '')
    link['nonstandard_furnished'] = int(L.furnished.sum())
    link['nonstandard_short_lease'] = int(short.sum())
    link['nonstandard_room_or_share'] = int(room.sum())
    # 1.1 re-posts: listings of one object (unit key, or listing address + unit for unlinked listings) within REPOST_DAYS
    # of the first listing of the same vacancy episode are re-posts (other brokers, relists, price changes) of that
    # vacancy; only the first listing of each episode is a rent record (first asking rent).
    R = R.sort_values(['object_id', 'date', 'obs_id']).reset_index(drop=True)
    ob = R.object_id.values
    dt = R.date.values.astype('datetime64[D]').astype(np.int64)
    keep = np.ones(len(R), dtype=bool)
    start = None
    for i in range(len(R)):
        if i == 0 or ob[i] != ob[i - 1] or str(ob[i]).startswith('LID|'):
            start = dt[i]
            continue
        if dt[i] - start <= REPOST_DAYS:
            keep[i] = False
        else:
            start = dt[i]
    drops[f'rent: re-post of the same vacancy (same object within {REPOST_DAYS} days of the episode\'s first listing)'] = int((~keep).sum())
    link['reposts_dropped_linked'] = int((~keep & R.trait_linked_to_dof_unit.values).sum())
    R = R[keep].copy()
    df = pd.concat([R, P], ignore_index=True)
    del R, P
    # year-built bins and lease dummies (C2 as in the old build)
    yb_ = pd.to_numeric(df.built_year, errors='coerce')
    df['trait_yb_bin'] = np.select([yb_ < 1940, yb_ < 1980, yb_ < 2005, yb_ >= 2005], ['pre1940', '1940-79', '1980-2004', '2005+'], 'NA')
    lm = pd.to_numeric(df.trait_lease_months, errors='coerce')
    df['trait_lease_cat'] = np.select([lm == 12, lm > 12], ['12', 'long'], 'other_or_na')
    df.loc[df.side == 'price', 'trait_lease_cat'] = None
    for g, f in [('tract', 'geo_tract'), ('nta', 'geo_nta'), ('cd', 'geo_community_district'), ('nbhd', 'geo_dof_neighbourhood')]:
        df[f] = df.blk.map(geo_blk[g])
    df['geo_zip'] = df.geo_zip.where(df.geo_zip.fillna('').str.match(r'^1\d{4}$'))
    df['geo_city'] = 'NYC'
    df = df.drop(columns=['blk'])
    df['dataset'] = SLUG
    df['object_level'] = 'unit'
    df['currency'] = 'USD'
    df['weight'] = 1.0
    # rent flags: not observed in FirstMover (no rent-stabilisation field); False = not flagged. Null on sales.
    for f in ['flag_regulated', 'flag_social', 'flag_renewal']:
        df[f] = pd.Series(np.where(df.side == 'rent', False, None), index=df.index).astype('boolean')
    df['flag_nonstandard_let'] = pd.Series(np.where(df.side == 'rent', df.flag_nonstandard_let.fillna(False).astype(bool), None),
                                           index=df.index).astype('boolean')
    for b in ['trait_coop', 'trait_elevator', 'trait_penthouse', 'trait_ground', 'trait_furnished', 'trait_no_fee',
              'trait_months_free_any', 'trait_has_video', 'trait_has_3d', 'trait_sqft_missing', 'trait_floor_missing',
              'trait_linked_to_dof_unit']:
        df[b] = df[b].astype('boolean')
    df.loc[df.side == 'price', ['trait_furnished', 'trait_no_fee', 'trait_months_free_any', 'trait_has_video',
                                'trait_has_3d', 'trait_sqft_missing', 'trait_floor_missing']] = pd.NA
    df, cpi_note = finish(df, drops)
    df, band_info = attach_bands(df, SLUG, cfg['admin_levels'])
    df['cluster'] = df[cfg['cluster']]
    df['date'] = pd.to_datetime(df.date)
    vr = validate_records(df, cfg)
    log('validate', vr['warnings'])
    cols = list(SCHEMA) + GEO + sorted(c for c in df.columns if c.startswith('trait_'))
    df = df[cols]
    df.to_parquet(out, index=False)
    meta = dict(slug=SLUG, adapter_version=ADAPTER_VERSION, built=time.strftime('%Y-%m-%d %H:%M'),
                source_files=[{'path': f, 'sha256': file_sha256(f)} for f in sale_files + rent_files],
                rows=int(len(df)), rows_by_side={k: int(v) for k, v in df.side.value_counts().items()},
                dropped=drops, dof_rows_read=n_read, listing_rows_read=n_rent_rows, link=link, cpi=cpi_note, bands=band_info,
                validation=vr)
    (RECORDS_DIR / f'{SLUG}_meta.json').write_text(json.dumps(meta, indent=1, default=str), encoding='utf-8')
    log('wrote', out, len(df))
    return out


# ------------------------------------------------------------------ report (descriptive sanity only)
def pairs_365(df, window=365):
    """Each rent record of a linked object with the nearest sale of the same object within `window` days."""
    r = df[(df.side == 'rent') & df.trait_linked_to_dof_unit.fillna(False)][['obs_id', 'object_id', 'date', 'value_nominal',
                                                                             'geo_building', 'geo_dof_neighbourhood', 'period', 'type']]
    p = df[df.side == 'price'][['object_id', 'date', 'value_nominal']]
    m = r.merge(p, on='object_id', suffixes=('_r', '_p'))
    m['gap'] = (m.date_p - m.date_r).dt.days
    m['agap'] = m.gap.abs()
    allnear = m.sort_values(['obs_id', 'agap']).drop_duplicates('obs_id')
    m = m[m.agap <= window].sort_values(['obs_id', 'agap']).drop_duplicates('obs_id')
    return m, allnear


def within_ols(d, cell, y='lr', x='lp', ctrl=None):
    d = d.dropna(subset=[cell, y, x]).copy()
    gi = pd.factorize(d[cell])[0]
    keep = drop_singletons(gi)
    d = d[keep]
    gi, u = pd.factorize(d[cell])
    C = control_matrix(d, ctrl) if ctrl else np.zeros((len(d), 0))
    r = fwl_residuals({'y': d[y].values, 'x': d[x].values}, C, gi, len(u))
    return ols_slope(r['y'], r['x']), len(d), len(u)


def report(path=None):
    path = path or RECORDS_DIR / f'{SLUG}.parquet'
    df = pd.read_parquet(path)
    meta = json.loads((RECORDS_DIR / f'{SLUG}_meta.json').read_text(encoding='utf-8'))
    lines = []
    A = lines.append
    A(f'# Adapter report: {SLUG}\n')
    A(f'Adapter version {ADAPTER_VERSION}; built {meta["built"]}. Script `std/adapters/{SLUG}.py`. Records '
      f'`{path.as_posix()}` ({len(df):,} rows) and `{SLUG}_meta.json`.\n')
    A('## Sources and hashes\n')
    for f in meta['source_files']:
        A(f'- `{f["path"]}` sha256 `{f["sha256"]}`')
    A('\nNot read: Socrata rolling copy usep-8jbt (sale dates 2025-10 to 2026-09; superseded by the 2026-11-10 rolling '
      'vintage for 2026 and by the annualized file for 2025), ACRIS, PLUTO.\n')
    A('## Unit-identity rules (adapter 1.1, 2026-11-15)\n')
    A('- DOF class 17 CONDO COOPS keyed by lot + apartment (1.0 keyed them by lot only, merging all apartments of a condop); '
      'condo unit lots with 2+ distinct apartment labels keyed by lot + apartment; generic unit labels (RES, RENTAL, ...) form no key.')
    A(f'- Listings of one unit key must agree on bedrooms (strict mode) and size (sqft spread <= {SIZE_SPREAD}x); others are unlinked.')
    A(f'- Re-posts of one vacancy (same object within {REPOST_DAYS} days of the episode\'s first listing) dropped; first listing kept.')
    A('- flag_nonstandard_let: furnished, stated lease under 12 months, or a room/share in the unit label (SPEC 10.13).')
    A(f'- Non-standard rent records: {int(df[df.side == "rent"].flag_nonstandard_let.fillna(False).sum()):,}. Counts by rule '
      'are in the link diagnostics and dropped-row list below.\n')
    A('## Rows\n')
    A('| side | concept | type | rows | objects |\n|---|---|---|---:|---:|')
    for (s, c, t), g in df.groupby(['side', 'concept', 'type']):
        A(f'| {s} | {c} | {t} | {len(g):,} | {g.object_id.nunique():,} |')
    lk = df[df.side == 'rent'].trait_linked_to_dof_unit.fillna(False)
    A(f'\nRent records linked to a DOF unit key: {int(lk.sum()):,} of {int((df.side == "rent").sum()):,} '
      f'({df.loc[(df.side == "rent") & df.trait_linked_to_dof_unit.fillna(False), "object_id"].nunique():,} objects). '
      'Unlinked listings (rental buildings, unmatched addresses) keep a listing-address object id; they enter area '
      'aggregates only.\n')
    yr = df.assign(y=df.date.dt.year).groupby(['side', 'y']).size().unstack(0).fillna(0).astype(int)
    A('Rows by year (sales back to 2003; rents only 2025-2026):\n')
    A('| year | price | rent |\n|---|---:|---:|')
    for y, r in yr.iterrows():
        A(f'| {y} | {r.get("price", 0):,} | {r.get("rent", 0):,} |')
    A('\nRows by quarter, rent side:\n')
    q = df[df.side == 'rent'].period.value_counts().sort_index()
    A(' '.join(f'{k} {v:,};' for k, v in q.items()))
    A('\n## Dropped rows by reason\n')
    for k, v in meta['dropped'].items():
        A(f'- {k}: {v:,}')
    A(f'\nLink diagnostics: {meta["link"]}\n')
    A('## Geography and bands\n')
    for g in GEO:
        A(f'- `{g}`: {df[g].notna().mean():.1%} filled, {df[g].nunique():,} units')
    A(f'\nBands (common.attach_bands): {meta["bands"]}. Band fill: ' +
      ', '.join(f'{b} {df[b].notna().mean():.1%}' for b in ['band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5']))
    A(f'\nvalue_real: {meta["cpi"]}.\n')
    # pairs and instruments
    df['lv'] = np.log(df.value_nominal)
    m, allnear = pairs_365(df)
    m30, _ = pairs_365(df, 730)
    m = m.merge(df[df.side == 'rent'][['obs_id', 'bedrooms', 'trait_bathrooms', 'trait_coop', 'trait_log_sqft',
                                       'trait_sqft_missing']], on='obs_id')
    p = df[df.side == 'price'][['object_id', 'date', 'lv']]
    z = m[['obs_id', 'object_id', 'date_r', 'date_p']].merge(p, on='object_id')
    z = z[((z.date - z.date_p).dt.days.abs() > 365) & ((z.date - z.date_r).dt.days.abs() > 365)]
    zprev = z[z.date < z.date_p].sort_values('date').groupby('obs_id').tail(1)
    znext = z[z.date > z.date_p].sort_values('date').groupby('obs_id').head(1)
    zz = pd.concat([zprev, znext[~znext.obs_id.isin(zprev.obs_id)]])
    m['lz'] = m.obs_id.map(zz.set_index('obs_id').lv)
    m['zyear'] = m.obs_id.map(zz.set_index('obs_id').date.dt.year)
    rr = df[df.side == 'rent'][['object_id', 'date']]
    r2 = m[['obs_id', 'object_id', 'date_r']].merge(rr, on='object_id')
    r2 = r2[(r2.date - r2.date_r).dt.days.abs() >= 180]
    m['has_r2'] = m.obs_id.isin(r2.obs_id)
    A('## Same-object pairs and instruments (counted here; the engine forms its own)\n')
    A(f'- Rent records of linked objects with a sale of the same apartment within 365 days: {len(m):,} records, '
      f'{m.object_id.nunique():,} apartments (730 days: {len(m30):,} records, {m30.object_id.nunique():,} apartments).')
    A(f'- With any sale of the same apartment at any distance (the old build\'s design, nearest sale): {len(allnear):,} records, '
      f'{allnear.object_id.nunique():,} apartments; median |gap| {allnear.agap.median() / 365.25:.1f} years.')
    A(f'- 365-day pairs with a price instrument (another sale > 365 days from both pair dates; previous, else next): '
      f'{int(m.lz.notna().sum()):,} records, {m[m.lz.notna()].object_id.nunique():,} apartments.')
    A(f'- 365-day pairs with a rent instrument (another listing of the same apartment >= 180 days from the pair listing): '
      f'{int(m.has_r2.sum()):,} records; both instruments: {int((m.has_r2 & m.lz.notna()).sum()):,}.')
    # sanity slopes
    m['lr'] = np.log(m.value_nominal_r)
    m['lp'] = np.log(m.value_nominal_p)
    m['ym'] = m.date_r.dt.to_period('Q').astype(str)
    m['bq'] = m.geo_building + '|' + m.period
    m['nq'] = m.geo_dof_neighbourhood + '|' + m.period
    one = m.sort_values('date_r').drop_duplicates('object_id')
    one = one[one.type == 'flat']
    A('\n## Descriptive OLS slope within the finest cell (sanity check, not a result)\n')
    A('ln annual asking rent on ln nominal sale price, apartments (type flat), one record per apartment (first listing '
      'with a sale within 365 days), no trims, no instrument.\n')
    A('| cell | controls | slope | N | cells |\n|---|---|---:|---:|---:|')
    sl = {}
    for cell, lab in [('bq', 'building x quarter'), ('nq', 'DOF neighbourhood x quarter')]:
        for cn, ctrl in [('C0', None), ('C1', ['bedrooms', 'trait_bathrooms', 'trait_log_sqft', 'trait_sqft_missing', 'trait_coop'])]:
            d = one.copy()
            if ctrl:
                d = d[d.bedrooms.notna()]
            b, n, g = within_ols(d, cell, ctrl=ctrl)
            sl[(cell, cn)] = (b, n)
            A(f'| {lab} | {cn} | {b:.3f} | {n:,} | {g:,} |')
    # old-design analogue: first listing, nearest sale at any distance, instrument by another sale >= 365 days from P
    an = allnear.sort_values('date_r').drop_duplicates('object_id').copy()
    an = an[an.type == 'flat']
    an['lr'] = np.log(an.value_nominal_r)
    an['lp'] = np.log(an.value_nominal_p)
    zz2 = an[['object_id', 'date_p']].merge(p, on='object_id')
    zz2['g'] = (zz2.date - zz2.date_p).dt.days
    zp = zz2[zz2.g <= -365].sort_values('g').groupby('object_id').tail(1)
    zn = zz2[zz2.g >= 365].sort_values('g').groupby('object_id').head(1)
    zall = pd.concat([zp, zn[~zn.object_id.isin(zp.object_id)]]).set_index('object_id')
    an['lz'] = an.object_id.map(zall.lv)
    an['zhy'] = an.object_id.map(zall.date.dt.year.astype(str) + 'H' + np.where(zall.date.dt.month <= 6, '1', '2'))
    an['phy'] = an.date_p.dt.year.astype(str) + 'H' + np.where(an.date_p.dt.month <= 6, '1', '2')
    an['nm'] = an.geo_dof_neighbourhood + '|' + an.date_r.dt.to_period('M').astype(str)
    an['boro'] = an.geo_dof_neighbourhood.str[0]
    iv = an.dropna(subset=['lz', 'nm']).copy()
    iv['pcell'] = iv.boro + '|' + iv.phy
    iv['zcell'] = iv.boro + '|' + iv.zhy
    gi = pd.factorize(iv.nm)[0]
    iv = iv[drop_singletons(gi)]
    gi, u = pd.factorize(iv.nm)
    C = control_matrix(iv, [], extra_cat=['pcell', 'zcell'])
    r = fwl_residuals({'y': iv.lr.values, 'x': iv.lp.values, 'z': iv.lz.values}, C, gi, len(u))
    b_iv = iv_ratio(r['y'], r['x'], r['z'])
    b_ols = ols_slope(r['y'], r['x'])
    A(f'\nOld-design analogue (rough check of the link, not a result): first listing per apartment, nearest sale at any '
      f'distance, other sale >= 365 days from it as instrument, within DOF neighbourhood x listing month, borough x '
      f'sale-half-year dummies for P and for Z in place of the old repeat-sales index, C0, no trims: IV {b_iv:.3f}, '
      f'OLS {b_ols:.3f}, N {len(iv):,}. Ledger (results/ledger/us_nyc_firstmover.csv): DOF neighbourhood x listing month '
      'C0 IV 0.744 (N 8,008), C2 0.570 (N 8,008); building x month C2 0.544 (N 2,382).\n')
    A('## Comparison with the ledger and expected differences\n')
    A('- Ledger headline (validation target, SPEC 7): interacted DOF neighbourhood x listing month, C2, forward IV with '
      'another sale, 0.570, N 8,008. That sample pairs each apartment\'s first listing with its nearest sale at any '
      'distance (median 6.9 years) and deflates prices to 2025H1 with a borough x tenure repeat-sales index. Under the '
      'SPEC 365-day pair window most of those apartments have no pair, so the engine\'s standard rows will have a much '
      f'smaller N ({m.object_id.nunique():,} apartments within 365 days against {allnear.object_id.nunique():,} at any distance).')
    A('- To reproduce 0.570 the engine needs a NYC-specific pair rule (nearest sale at any distance) plus a price time '
      'adjustment (index or sale-period effects). That is a decision for the user (SPEC 3.3 fixes 365 days).')
    A('- Remaining differences from the old build: sales now run to 2026-10 (2026-11-10 rolling vintage) instead of '
      '2026-09; listings without a DOF link are carried (old build dropped them); no trims here (the engine trims by '
      'period x type); the old build\'s ratio-trim and sponsor exclusions are flags or traits here (new_build).')
    A('\n## Decisions for the user\n')
    A('1. Pair window for NYC: SPEC 365 days (small N, recent sales only) or nearest sale at any distance with a price time '
      'adjustment, as in the ledger. The config keeps 365 and records the alternative in notes.')
    A('2. flag_regulated is False for every listing because FirstMover has no rent-stabilisation field (condo and co-op '
      'lets are mostly market lets; unlinked rental-building listings may include stabilised units).')
    A('3. Controls are listing traits (bedrooms, bathrooms, size, floor, listing features); DOF sales carry none except '
      'building class, year built and the floor parsed from the apartment label. The engine should take C1/C2 from the '
      'rent record of each pair, as the old build did.')
    A('4. value_real is null until std/cpi/USA.csv exists (BLS CPI-U CUUR0000SA0 is on disk in '
      'D:/Housing Data/us_bls_cpi_20261114/raw/cu.data.0.Current, 1997-2026).')
    (H / 'std' / 'adapters' / f'{SLUG}_REPORT.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    log('report written; sanity', sl, 'old-design IV', round(b_iv, 3), 'N', len(iv))


if __name__ == '__main__':
    build()
    report()
