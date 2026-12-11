# Adapter: taiwan (std/SPEC.md section 9). MOI actual price registration (PLVR) open data: registered sales of existing
# buildings and registered rental contracts, same unit (address + floor key). Written 14 November 2026.
#
# What it does. Reads the main tables of every PLVR release on disk (59 seasons 101S1-115S3, the 10-day releases
# 20261001, 20261011, 20261101, the current releases of 2026-10-21 and 2026-11-14) and maps every residential building
# sale and every residential rental contract to the common record of SPEC section 2, so that the engine forms same-unit
# pairs and both instruments itself. Nothing is paired or trimmed here.
#
# Inputs (read only; Open Government Data License v1.0, attribution MOI Department of Land Administration):
#   D:/Housing Data/tw_plvr/raw/extracted/{seasons/*,tenday/*,current/20261021}/{c}_lvr_land_{a,c}.csv
#   D:/Housing Data/tw_plvr_20261114/raw/20261101_opendata.zip, current_lvr_landcsv.zip (members read in memory)
# Definitions follow the project build (Housing_Bundle_Transmission/.../XC/tw_plvr/s0_stage.py, taiwan/code/tw_build.py,
# taiwan/ladder/tw_ladder_v2.py), re-implemented here from the raw CSVs and read by column name (not position):
#   both sides: one building in the transaction (筆棟數 '建物1車位'); building type high-rise, mansion block, walk-up,
#   studio or townhouse (透天厝 = house, others = flat); residential main use (or empty use for townhouses); no excluded
#   remark (related parties, presale, government, auction, debt, parking only, shell, building right, joint development,
#   reserved land, split registration); date from 2012-08-01; parking price and area removed from price, rent and area.
#   sales: object '房地(土地+建物)' (+車位); extra remark exclusions of tw_build (additions, urgent sale or purchase, defects,
#   haunted, rooftop addition, odd lot, partial share); price 0.3m-300m NTD; net area 10-1000 m2.
#   rents: object contains 建物 or starts with 租賃房屋; monthly rent 2,000-300,000 NTD; net area 10-600 m2.
#   Exact duplicates (same serial number across releases: latest release kept; same unit, date and amount under different
#   serials: lowest serial kept) are dropped.
#   Rent flags (fields exist only in releases from 2023-10-21, season 112S4 on): flag_social = rental housing service is
#   social housing (社會住宅包租轉租 / 社會住宅代管); flag_nonstandard_let = rental type independent studio, shared studio
#   or shared room (獨立套房, 分租套房, 分租雅房); flag_renewal = remark mentions 續租 or 續約 (all years).
# Unit key: building key (county | district | address up to the door number) + floor + sub-unit parsed from the address
#   suffix (tw_build.py rule). Flats without a floor in the address have no unit key (object_id null) but are kept for
#   area-level estimands; townhouses use the door-number address.
# Geography: unit; building (door-number address); road (non-admin); township/district (鄉鎮市區, code = county letter |
#   district as written, the convention of std/geo/taiwan_units.parquet); county or city (letter); national.
# Output: D:/Housing Analysis/STD_20261114/records/taiwan.parquet and taiwan_meta.json; std/adapters/taiwan_REPORT.md.
#   Run from the project root: py -X utf8 std/adapters/taiwan.py
import sys, json, glob, time, hashlib, io, re, zipfile, csv
from pathlib import Path
import numpy as np, pandas as pd, duckdb

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'std'))
try:
    import common
except Exception:
    common = None

SLUG = 'taiwan'
ADAPTER_VERSION = '1.0 (2026-11-14)'
OUT = Path('D:/Housing Analysis/STD_20261114/records')
X = 'D:/Housing Data/tw_plvr/raw'
TOPUP = 'D:/Housing Data/tw_plvr_20261114/raw'
GEO = ['geo_building', 'geo_road', 'geo_township', 'geo_county', 'geo_national']
SCHEMA = ['dataset', 'obs_id', 'object_id', 'object_level', 'side', 'concept', 'date', 'period', 'value_nominal',
          'deposit_nominal', 'value_real', 'currency', 'type', 'floor_area_m2', 'bedrooms', 'rooms', 'built_year',
          'floor_level', 'new_build', 'flag_regulated', 'flag_social', 'flag_nonstandard_let', 'flag_renewal',
          'band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5', 'cluster', 'weight', 'wave']
T0 = time.time()
def log(*a): print(f'[{time.time()-T0:5.0f}s]', *a, flush=True)


def sha256(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 24), b''): h.update(b)
    return h.hexdigest()


# column names by side -> internal names
COLS = {
    'sale': {'鄉鎮市區': 'dist', '交易標的': 'obj', '土地位置建物門牌': 'addr', '交易年月日': 'd7', '交易筆棟數': 'cnt',
             '移轉層次': 'flr_f', '總樓層數': 'tot_f', '建物型態': 'btype_raw', '主要用途': 'use', '主要建材': 'material',
             '建築完成年月': 'c7', '建物移轉總面積平方公尺': 'area', '建物現況格局-房': 'rooms', '建物現況格局-廳': 'living',
             '建物現況格局-衛': 'baths', '有無管理組織': 'mgmt', '總價元': 'price', '車位移轉總面積平方公尺': 'parea',
             '車位移轉總面積(平方公尺)': 'parea', '車位總價元': 'pprice', '備註': 'rem', '編號': 'ser', '電梯': 'elev'},
    'rent': {'鄉鎮市區': 'dist', '交易標的': 'obj', '土地位置建物門牌': 'addr', '租賃年月日': 'd7', '租賃筆棟數': 'cnt',
             '租賃層次': 'flr_f', '總樓層數': 'tot_f', '建物型態': 'btype_raw', '主要用途': 'use', '主要建材': 'material',
             '建築完成年月': 'c7', '建物總面積平方公尺': 'area', '建物現況格局-房': 'rooms', '建物現況格局-廳': 'living',
             '建物現況格局-衛': 'baths', '有無管理組織': 'mgmt', '有無附傢俱': 'furn', '總額元': 'price',
             '車位面積平方公尺': 'parea', '車位總額元': 'pprice', '備註': 'rem', '編號': 'ser', '出租型態': 'rtype',
             '租賃期間': 'lease_period', '有無電梯': 'elev', '租賃住宅服務': 'svc'}}
TYPES = {"住宅大樓(11層含以上有電梯)": "hr", "華廈(10層含以下有電梯)": "man", "公寓(5樓含以下無電梯)": "walk",
         "套房(1房1廳1衛)": "studio", "透天厝": "house"}
USES = ["住家用", "見其他登記事項", "見其它登記事項", "國民住宅"]
BAD = ["親友", "特殊關係", "二親等", "二等親", "預售屋", "分件登記", "分次登記", "政府", "債權債務", "車位交易", "毛胚", "地上權",
       "合建", "公共設施保留地", "拍賣"]
BAD_SALE_EXTRA = ['增建', '急售', '急買', '瑕疵', '債權', '凶宅', '頂樓加蓋', '畸零', '持分']
ROOMLET = ['分租套房', '分租雅房']   # shared studio, shared room (SPEC 10.13)
STUDIO = '獨立套房'                # independent studio: standard let with a flag (SPEC 10.13)


def releases():
    """(label, order, list of (county letter, kind, opener)) for every release, oldest first."""
    out = []
    def season_key(s):
        m = re.match(r'(\d+)S(\d)', s); return int(m.group(1)) * 10 + int(m.group(2))
    for d in sorted(glob.glob(f'{X}/extracted/seasons/*'), key=lambda p: season_key(Path(p).name)):
        out.append(('seasons/' + Path(d).name, d))
    for d in sorted(glob.glob(f'{X}/extracted/tenday/*')) + sorted(glob.glob(f'{X}/extracted/current/*')):
        out.append((Path(d).parent.name + '/' + Path(d).name, d))
    out.sort(key=lambda t: (0, season_key(t[0].split('/')[1])) if t[0].startswith('seasons') else (1, t[0].split('/')[1]))
    out.append(('tenday/20261101', f'{TOPUP}/20261101_opendata.zip'))
    out.append(('current/20261114', f'{TOPUP}/current_lvr_landcsv.zip'))
    return out


def read_main(src, kind):
    """All county main tables of one release for kind 'sale' (_a) or 'rent' (_c). Returns (frame, raw rows, skipped rows)."""
    suf = 'a' if kind == 'sale' else 'c'
    frames, nraw, nbad = [], 0, 0
    if src.endswith('.zip'):
        z = zipfile.ZipFile(src)
        members = [(m, lambda m=m: io.TextIOWrapper(z.open(m), encoding='utf-8-sig')) for m in z.namelist()
                   if re.fullmatch(rf'[a-z]_lvr_land_{suf}\.csv', m)]
    else:
        members = [(Path(f).name, lambda f=f: open(f, encoding='utf-8-sig')) for f in sorted(glob.glob(f'{src}/?_lvr_land_{suf}.csv'))]
    for name, opener in members:
        with opener() as fh:
            lines = fh.read().splitlines()
        if len(lines) <= 2: continue
        hdr = lines[0].split(',')
        body = lines[2:]
        nraw += len(body)
        rows = [r.split(',') for r in body]
        ok = [r for r in rows if len(r) == len(hdr)]
        nbad += len(rows) - len(ok)
        if not ok: continue
        d = pd.DataFrame(ok, columns=hdr)
        keep = {k: v for k, v in COLS[kind].items() if k in d.columns}
        d = d[list(keep)].rename(columns=keep)
        d['cty'] = name[0]
        frames.append(d)
    f = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    return f, nraw, nbad


CN = {'零': 0, '一': 1, '二': 2, '兩': 2, '三': 3, '四': 4, '五': 5, '六': 6, '七': 7, '八': 8, '九': 9}
def cn2int(s):
    if s is None: return None
    if s.isdigit(): return int(s)
    if not s or any(ch not in CN and ch not in '十百' for ch in s): return None
    n, cur = 0, 0
    for ch in s:
        if ch in CN: cur = CN[ch]
        elif ch == '十': n += (cur or 1) * 10; cur = 0
        elif ch == '百': n += (cur or 1) * 100; cur = 0
    return n + cur
FL = re.compile(r'^([0-9零一二兩三四五六七八九十百]+)(?:樓|F|f)(?:之([0-9零一二兩三四五六七八九十]+))?$')
def ukey(pid, bldk):
    if pid is None or bldk is None or not pid.startswith(bldk): return (None, None)
    suf = pid[len(bldk):].strip()
    if suf == '': return (bldk, None)
    m = FL.match(suf)
    if not m: return (None, None)
    f = cn2int(m.group(1)); s = cn2int(m.group(2)) if m.group(2) else 0
    if f is None or s is None: return (None, None)
    return (f'{bldk}|{f}|{s}', f)
LAYER = re.compile(r'^([零一二兩三四五六七八九十百]+)層$')
def layer(s):
    m = LAYER.match(s or ''); return cn2int(m.group(1)) if m else (int(s) if (s or '').isdigit() else None)


def roc_date(s):
    """ROC yyyMMdd (or yyMMdd) -> Timestamp; NaT if invalid."""
    s = s.str.strip()
    y = pd.to_numeric(s.str[:-4], errors='coerce') + 1911
    m = pd.to_numeric(s.str[-4:-2], errors='coerce'); d = pd.to_numeric(s.str[-2:], errors='coerce')
    return pd.to_datetime(dict(year=y, month=m, day=d), errors='coerce')


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    drops = []
    side_frames = {}
    rel = releases()
    log('releases', len(rel), rel[0][0], '...', rel[-1][0])
    for kind in ['sale', 'rent']:
        parts, nraw, nbad = [], 0, 0
        for order, (label, src) in enumerate(rel):
            f, r_, b_ = read_main(src, kind)
            nraw += r_; nbad += b_
            if len(f): f['release'] = label; f['rel_order'] = order; parts.append(f)
        D = pd.concat(parts, ignore_index=True)
        side = 'price' if kind == 'sale' else 'rent'
        drops.append(dict(side=side, reason='raw main-table rows over all releases', dropped=None, remaining=nraw))
        drops.append(dict(side=side, reason='malformed row (more or fewer fields than the header)', dropped=nbad, remaining=len(D)))
        log(kind, 'raw', nraw, 'parsed', len(D))
        def step(mask, reason):
            nonlocal D
            n0 = len(D); D = D[mask].copy()
            drops.append(dict(side=side, reason=reason, dropped=n0 - len(D), remaining=len(D))); log(kind, reason, n0 - len(D), len(D))
        D = D.sort_values('rel_order')
        step(~D.duplicated('ser', keep='last'), 'same serial number in several releases (latest release kept)')
        if kind == 'sale':
            step(D.obj.isin(['房地(土地+建物)', '房地(土地+建物)+車位']), 'object not land+building (land only, building only, parking only)')
        else:
            step(D.obj.str.contains('建物') | D.obj.str.startswith('租賃房屋'), 'object without a building (land or parking lease)')
        step(D.cnt.str.contains('建物1車位', regex=False), 'more or fewer than one building in the transaction')
        step(D.btype_raw.isin(list(TYPES)), 'building type not residential (office, shop, factory, other)')
        step(D.use.isin(USES) | ((D.use == '') & (D.btype_raw == '透天厝')), 'main use not residential')
        rem = D.rem.fillna('')
        step(~rem.str.contains('|'.join(BAD)), 'excluded remark (related parties, presale, government, auction, debt, parking only, shell, building right, joint development, split registration)')
        if kind == 'sale':
            rem = D.rem.fillna('')
            step(~rem.str.contains('|'.join(BAD_SALE_EXTRA)), 'excluded sale remark (additions, urgent sale/purchase, defects, haunted, rooftop addition, odd lot, partial share)')
        num = lambda c: pd.to_numeric(D[c], errors='coerce')
        D['val'] = num('price') - num('pprice').fillna(0)
        D['area_n'] = num('area') - num('parea').fillna(0)
        D['date'] = roc_date(D.d7)
        step(D.date.notna() & (D.date >= '2012-08-01') & (D.date <= '2026-11-14'), 'transaction or contract date invalid or before 2012-08-01')
        if kind == 'sale':
            step(D.val.between(3e5, 3e8) & D.area_n.between(10, 1000), 'price outside 0.3m-300m NTD or net area outside 10-1000 m2')
        else:
            step(D.val.between(2000, 300000) & D.area_n.between(10, 600), 'monthly rent outside 2,000-300,000 NTD or net area outside 10-600 m2')
        D['side'] = side
        side_frames[kind] = D
    D = pd.concat(side_frames.values(), ignore_index=True)
    del side_frames

    # ------------------------------------------------------------------ address keys (s0_stage.py rules)
    FW = str.maketrans('０１２３４５６７８９', '0123456789')
    a1 = D.addr.fillna('').str.translate(FW).str.replace(r'\s', '', regex=True).str.replace('台', '臺').str.replace('巿', '市').str.replace('－', '-')
    distn = D.dist.fillna('').str.replace('台', '臺')
    c = duckdb.connect(); c.sql("set enable_progress_bar=false; set threads=8; set memory_limit='24GB'")
    A = pd.DataFrame({'i': np.arange(len(D)), 'a1': a1.values, 'distn': distn.values, 'dist': D.dist.values, 'cty': D.cty.values})
    c.register('A', A)
    K = c.sql(r"""with a as (select i, cty, dist, regexp_replace(regexp_replace(a1, '^.*?' || distn, ''), '^[^0-9路街]{1,5}[里村][0-9]+鄰', '') a3 from A),
        b as (select *, nullif(regexp_extract(a3, '^(.*?(路|街|大道)([一二三四五六七八九十]+段)?)', 1), '') road0,
                         nullif(regexp_extract(a3, '^(.*?[0-9]+(之[0-9]+)?號)', 1), '') bld0 from a)
        select i, case when road0 is not null then cty || '|' || dist || '|' || road0 end roadk,
               case when road0 is not null and bld0 is not null and starts_with(bld0, road0) then cty || '|' || dist || '|' || bld0 end bldk,
               case when bld0 is not null then cty || '|' || dist || '|' || a3 end pid from b order by i""").df()
    D['geo_road'] = K.roadk.values; D['geo_building'] = K.bldk.values; pid = K.pid.values
    u = pd.DataFrame({'pid': pid, 'bldk': D.geo_building.values}).drop_duplicates()
    kk = [ukey(p, b) for p, b in zip(u.pid, u.bldk)]
    u['ukey'] = [a for a, _ in kk]; u['floor_k'] = [b for _, b in kk]
    D = D.reset_index(drop=True)
    D['pid'] = pid
    D = D.merge(u.rename(columns={'bldk': 'geo_building'}), on=['pid', 'geo_building'], how='left')
    D['btype'] = D.btype_raw.map(TYPES)
    D['type'] = np.where(D.btype == 'house', 'house', 'flat')
    # flats need a floor in the address to identify the unit (taiwan/ladder/tw_ladder_v2.py repair of 2026-11-14)
    D['object_id'] = D.ukey.where((D['type'] == 'house') | D.floor_k.notna())
    # exact duplicates: same unit, date and amount under different serial numbers
    D = D.sort_values(['side', 'object_id', 'date', 'val', 'ser'])
    isdup = D.object_id.notna() & D.duplicated(['side', 'object_id', 'date', 'val'], keep='first')
    for side in ['price', 'rent']:
        m = isdup & (D.side == side)
        drops.append(dict(side=side, reason='exact duplicate (same unit, date and amount, different serial)', dropped=int(m.sum()), remaining=int(((D.side == side) & ~isdup).sum())))
    D = D[~isdup].copy()
    log('records', len(D), 'with unit key', D.object_id.notna().mean().round(4))

    # ------------------------------------------------------------------ fields
    D['floor_field'] = [layer(s) for s in D.flr_f.fillna('')]
    D['tot'] = [layer(s) for s in D.tot_f.fillna('')]
    c7 = D.c7.fillna('').str.strip()
    D['built_year'] = (pd.to_numeric(c7.str[:-4], errors='coerce') + 1911).where(c7.str.len() >= 6)
    bm = pd.to_numeric(c7.str[-4:-2], errors='coerce').where(c7.str.len() >= 6)
    D.loc[~D.built_year.between(1900, 2027), 'built_year'] = np.nan
    age = D.date.dt.year + (D.date.dt.month - 0.5) / 12 - (D.built_year + (bm.fillna(6) - 0.5) / 12)
    D['trait_age_years'] = age.where(age > -5)
    rec = pd.DataFrame({
        'dataset': SLUG, 'obs_id': np.where(D.side == 'price', 'S', 'L') + D.ser, 'object_id': D.object_id, 'object_level': 'unit',
        'side': D.side, 'concept': np.where(D.side == 'price', 'transaction', 'contract_new'), 'date': D.date,
        'value_nominal': np.where(D.side == 'price', D.val, 12 * D.val), 'currency': 'TWD', 'type': D['type'],
        'floor_area_m2': D.area_n, 'bedrooms': pd.to_numeric(D.rooms, errors='coerce'), 'rooms': np.nan,
        'built_year': D.built_year, 'floor_level': D.floor_k.fillna(D.floor_field),
        'geo_building': D.geo_building, 'geo_road': D.geo_road, 'geo_township': D.cty + '|' + D.dist, 'geo_county': D.cty, 'geo_national': 'TW'})
    rec['new_build'] = pd.array(np.where(rec.side == 'price', D.trait_age_years.values < 1, None), dtype='boolean')
    rec.loc[D.trait_age_years.isna().values, 'new_build'] = pd.NA
    svc = D.svc.fillna('') if 'svc' in D else pd.Series('', index=D.index)
    rtype = D.rtype.fillna('') if 'rtype' in D else pd.Series('', index=D.index)
    isrent = (D.side == 'rent').values
    rec['flag_social'] = isrent & svc.str.contains('社會住宅').values
    rec['flag_nonstandard_let'] = isrent & rtype.isin(ROOMLET).values
    rec['flag_regulated'] = False
    # SPEC 10.12: renewal True where the remark says so; False only where the release carries the post-2023-10 rental
    # fields (seasons 112S4 on, 10-day and current releases); otherwise null = renewal status unknown
    def lab(r):
        if not r.startswith('seasons/'): return True
        m = re.match(r'seasons/(\d+)S(\d)', r); return int(m.group(1)) * 10 + int(m.group(2)) >= 1124
    labelled = D.release.map(lab).values
    renew = D.rem.fillna('').str.contains('續租|續約|续租|续约').values
    rec['flag_renewal'] = pd.array(np.where(~isrent, None, np.where(renew, True, np.where(labelled, False, None))), dtype='boolean')
    rec['x_renewal_status'] = np.where(~isrent, None, np.where(renew, 'renewal', np.where(labelled, 'labelled not renewal', 'renewal status unknown')))
    rec['x_independent_studio'] = isrent & (rtype.values == STUDIO)
    rec['trait_btype'] = D.btype.values
    rec['trait_living_rooms'] = pd.to_numeric(D.living, errors='coerce').clip(0, 5).astype('Int64').astype(str).replace('<NA>', 'na').values
    rec['trait_baths'] = pd.to_numeric(D.baths, errors='coerce').clip(0, 4).astype('Int64').astype(str).replace('<NA>', 'na').values
    rec['trait_bedrooms_cat'] = rec.bedrooms.clip(0, 6).astype('Int64').astype(str).replace('<NA>', 'na')
    rec['trait_floor_cat'] = pd.cut(rec.floor_level.fillna(-1).clip(-1, 199), [-2, 0, 1, 3, 6, 10, 20, 200],
                                    labels=['na', '1', '2-3', '4-6', '7-10', '11-20', '21+']).astype(str).values
    rec['trait_total_floors_cat'] = pd.cut(pd.Series(D.tot.values).fillna(-1).clip(-1, 199), [-2, 0, 3, 5, 10, 15, 25, 200],
                                           labels=['na', '1-3', '4-5', '6-10', '11-15', '16-25', '26+']).astype(str).values
    rec['trait_age_band'] = pd.cut(D.trait_age_years.values, [-5, 5, 10, 20, 30, 40, 200],
                                   labels=['0-5', '5-10', '10-20', '20-30', '30-40', '40+']).astype(str)
    rec['trait_age_band'] = rec.trait_age_band.replace('nan', 'na')
    rec['trait_mgmt'] = D.mgmt.fillna('').map({'有': 'yes', '無': 'no'}).fillna('na').values
    rec['trait_furnished'] = (D.furn.fillna('') if 'furn' in D else pd.Series('', index=D.index)).map({'有': 'yes', '無': 'no'}).fillna('na').values
    rec['trait_elevator'] = D.elev.fillna('').map({'有': 'yes', '無': 'no'}).fillna('na').values
    rec['trait_material_brick'] = D.material.fillna('').str.contains('磚').values
    rec['trait_age_years'] = D.trait_age_years.values
    rec['x_total_floors'] = D.tot.values
    rec['x_floor_from_field'] = D.floor_field.values
    rec['x_rent_service'] = np.where(isrent, svc.values, None)
    rec['x_rent_type'] = np.where(isrent, rtype.values, None)
    rec['x_rent_fields_available'] = isrent & (rtype.values != '')
    rec['x_lease_period'] = np.where(isrent, (D.lease_period.fillna('') if 'lease_period' in D else pd.Series('', index=D.index)).values, None)
    rec['x_parking_unpriced'] = (D.cnt.str.contains(r'車位[1-9]') & (pd.to_numeric(D.pprice, errors='coerce').fillna(0) == 0)).values
    rec['x_release'] = D.release.values
    rec['x_serial'] = D.ser.values
    rec['x_unit_key_status'] = np.where(D.ukey.isna(), 'no key parsed', np.where((D['type'] == 'flat') & D.floor_k.isna(), 'flat without floor in address', 'unit'))
    rec['date'] = pd.to_datetime(rec.date)
    rr = rec[(rec.side == 'rent') & rec.object_id.notna()].sort_values(['object_id', 'date', 'obs_id'])
    prev = rr.groupby('object_id').value_nominal.shift()
    rec['x_same_rent_as_prev'] = pd.array([pd.NA] * len(rec), dtype='boolean')
    rec.loc[rr.index, 'x_same_rent_as_prev'] = ((rr.value_nominal == prev) & prev.notna()).values
    rec['period'] = rec.date.dt.year.astype(str) + 'Q' + rec.date.dt.quarter.astype(str)
    rec['deposit_nominal'] = np.nan; rec['weight'] = 1.0; rec['wave'] = None
    rec['cluster'] = rec.geo_township
    if common is not None:
        rec['value_real'], cpi_note = common.cpi_deflate(rec.value_nominal, rec.period, 'TWN')
        for b in ['B1', 'B2', 'B3', 'B4', 'B5']: rec[f'band_{b}'] = None
        rec, band_info = common.attach_bands(rec, SLUG, GEO)
    else:
        rec['value_real'] = np.nan; cpi_note = 'common.py missing'; band_info = {}
        for b in ['B1', 'B2', 'B3', 'B4', 'B5']: rec[f'band_{b}'] = None
    for f_ in ['flag_social', 'flag_nonstandard_let', 'flag_regulated']: rec[f_] = rec[f_].astype(bool)
    dupid = rec.obs_id.duplicated(keep=False)
    if dupid.any():  # a serial reused across sides or counties: make obs_id unique without losing rows
        rec.loc[dupid, 'obs_id'] = rec.loc[dupid, 'obs_id'] + '_' + rec.loc[dupid, 'geo_county'] + '_' + rec.loc[dupid].groupby('obs_id').cumcount().astype(str)
    extra = sorted(c_ for c_ in rec.columns if c_.startswith(('trait_', 'x_')))
    rec = rec[SCHEMA + GEO + extra].sort_values(['side', 'object_id', 'date', 'obs_id']).reset_index(drop=True)
    return finish(rec, drops, cpi_note, band_info, rel)


def finish(df, drops, cpi_note, band_info, rel):
    cfg = json.loads((ROOT / 'std' / 'configs' / f'{SLUG}.json').read_text(encoding='utf-8'))
    val = common.validate_records(df, cfg, raise_on_error=True) if common is not None else {'errors': [], 'warnings': ['common.py not found'], 'n': len(df)}
    f = OUT / f'{SLUG}.parquet'
    df.to_parquet(f, index=False)
    zips = sorted(glob.glob(f'{X}/seasons/*.zip')) + sorted(glob.glob(f'{X}/tenday/*.zip')) + sorted(glob.glob(f'{X}/current/*.zip')) + sorted(glob.glob(f'{TOPUP}/*.zip'))
    src = {p.replace('\\', '/'): dict(bytes=Path(p).stat().st_size, sha256=sha256(p)) for p in zips}
    meta = dict(dataset=SLUG, adapter=f'std/adapters/{SLUG}.py', adapter_version=ADAPTER_VERSION, built=time.strftime('%Y-%m-%d %H:%M'),
                records=str(f), records_sha256=sha256(f), rows=len(df), rows_by_side=df.side.value_counts().to_dict(),
                releases=[r[0] for r in rel], sources=src,
                source_note='Release zips hashed. Seasons, 10-day files of 20261001/20261011 and the 2026-10-21 release are read from their extracted CSV members under tw_plvr/raw/extracted (extracted 2026-10-24); the 2026-11-14 top-up zips are read directly.',
                dropped=drops, validation=val, cpi=cpi_note, bands=band_info)
    (OUT / f'{SLUG}_meta.json').write_text(json.dumps(meta, indent=1, default=str, ensure_ascii=False), encoding='utf-8')
    log('wrote', f, len(df), df.side.value_counts().to_dict())
    return str(f)


# ---------------------------------------------------------------------- diagnostics for the REPORT (not results)
STDLET = "not (coalesce(flag_nonstandard_let, false) or coalesce(flag_regulated, false) or coalesce(flag_social, false))"


def diagnostics(path, cells, rent_concepts, price_concepts, rent_extra='true'):
    """Counts, same-object pairs, instrument availability and a descriptive within-cell OLS slope (sanity check only)."""
    c = duckdb.connect(); c.sql("set enable_progress_bar=false; set threads=8; set memory_limit='24GB'")
    c.sql(f"create table D as select * from '{path}'")
    o = {}
    o['by_side_concept_type'] = c.sql("""select side, concept, "type", count(*) n, count(distinct object_id) objects,
        round(median(value_nominal)) median_value from D group by all order by all""").df()
    o['by_side_year'] = c.sql("select year(date)::varchar yr, side, count(*) n from D group by all order by all").df().pivot(index='yr', columns='side', values='n').fillna(0).astype(int).reset_index()
    o['flags'] = c.sql("""select side, count(*) n, sum(flag_nonstandard_let::int) nonstandard_let, sum(flag_regulated::int) regulated,
        sum(flag_social::int) social, sum(coalesce(flag_renewal, false)::int) renewal, sum((object_id is null)::int) no_object_id,
        sum((new_build)::int) new_build from D group by 1 order by 1""").df()
    rc = ', '.join(f"'{x}'" for x in rent_concepts); pc = ', '.join(f"'{x}'" for x in price_concepts)
    c.sql(f"create table R as select * from D where side = 'rent' and object_id is not null and concept in ({rc}) and {STDLET} and not coalesce(flag_renewal, false) and ({rent_extra})")
    c.sql(f"create table S as select * from D where side = 'price' and object_id is not null and concept in ({pc})")
    cs = ', '.join(f's.{x}' for x in cells)
    c.sql(f"""create table P0 as select r.obs_id rid, r.object_id, r.date rd, r.value_nominal rent, s."type", s.obs_id sid, s.date sd,
        s.value_nominal price, s.cluster, {cs}, abs(datediff('day', r.date, s.date)) agap
        from R r join S s on s.object_id = r.object_id and abs(datediff('day', r.date, s.date)) <= 365
        qualify row_number() over (partition by r.obs_id order by agap, s.date, s.obs_id) = 1""")
    c.sql("create table P as select * from P0 qualify row_number() over (partition by sid order by agap, rd, rid) = 1")
    c.sql("""create table PI as select p.sid, bool_or(o.date < least(p.rd, p.sd) - interval 365 day) prev_sale,
        bool_or(o.date > greatest(p.rd, p.sd) + interval 365 day) next_sale from P p join S o on o.object_id = p.object_id and o.obs_id <> p.sid group by 1""")
    # SPEC 10.11: the other letting must be a distinct tenancy (not an exact repeat of the previous registered rent)
    G = "abs(datediff('day', o.date, p.rd))"
    c.sql(f"""create table RI as select p.sid, bool_or({G} >= 180 and not coalesce(o.x_same_rent_as_prev, false)) d180,
        bool_or({G} >= 365 and not coalesce(o.x_same_rent_as_prev, false)) d365, bool_or({G} >= 400 and not coalesce(o.x_same_rent_as_prev, false)) d400,
        bool_or({G} >= 400) any400 from P p join R o on o.object_id = p.object_id and o.obs_id <> p.rid group by 1""")
    o['pairs'] = c.sql("""select p."type", count(*) pairs_one_per_sale, count(distinct p.object_id) objects,
        sum(coalesce(pi.prev_sale or pi.next_sale, false)::int) price_instrument, sum(coalesce(pi.prev_sale, false)::int) prev_sale,
        sum(coalesce(ri.d180, false)::int) rent_instr_distinct_180d, sum(coalesce(ri.d365, false)::int) rent_instr_distinct_365d,
        sum(coalesce(ri.d400, false)::int) rent_instr_distinct_400d, sum(coalesce(ri.any400, false)::int) rent_instr_any_400d,
        sum(coalesce((pi.prev_sale or pi.next_sale) and ri.d180, false)::int) both_instruments,
        round(median(p.agap)) median_gap_days from P p left join PI pi using (sid) left join RI ri using (sid) group by rollup (1) order by 1""").df()
    o['pairs_rent_records'] = c.sql('select count(*) from P0').fetchone()[0]
    o['objects_both_sides'] = c.sql('select count(*) from (select object_id from R intersect select object_id from S)').fetchone()[0]
    P = c.sql('select * from P').df()
    P['lr'] = np.log(P.rent); P['lp'] = np.log(P.price); P['yr'] = pd.to_datetime(P.sd).dt.year
    keep = np.ones(len(P), bool)
    for v in ['lr', 'lp']:
        g = P.groupby(['yr', 'type'])[v]
        keep &= P[v].between(g.transform(lambda s: s.quantile(.01)), g.transform(lambda s: s.quantile(.99))).values
    P = P[keep]
    rows = []
    for cell in cells:
        for t in ['pooled'] + sorted(P['type'].dropna().unique()):
            z = P if t == 'pooled' else P[P['type'] == t]
            z = z.dropna(subset=[cell]).copy()
            z['g'] = z[cell].astype(str) + '|' + z.yr.astype(str) + '|' + z['type'].astype(str)
            z = z[z.groupby('g').g.transform('size') > 1]
            if len(z) < 30: rows.append(dict(cell=f'{cell} x sale year', sample=t, N=len(z))); continue
            x = z.lp - z.groupby('g').lp.transform('mean'); y = z.lr - z.groupby('g').lr.transform('mean')
            b = (x * y).sum() / (x * x).sum(); e = y - b * x
            cl = z.cluster.fillna('na'); G = cl.nunique()
            s = (x * e).groupby(cl).sum()
            se = np.sqrt((s ** 2).sum() * G / max(G - 1, 1)) / (x * x).sum()
            rows.append(dict(cell=f'{cell} x sale year', sample=t, N=len(z), cells=z.g.nunique(), clusters=G, ols_slope=round(b, 3), cluster_se=round(se, 3)))
    o['sanity'] = pd.DataFrame(rows)
    return o


def fmt(v):
    if v is None or (isinstance(v, float) and np.isnan(v)): return ''
    if isinstance(v, (int, np.integer)): return f'{v:,}'
    if isinstance(v, (float, np.floating)): return f'{int(v):,}' if float(v).is_integer() else f'{v:.3f}'
    return str(v)


def md_table(d):
    d = d.copy()
    cols = [str(x) for x in d.columns]
    lines = ['| ' + ' | '.join(cols) + ' |', '|' + '---|' * len(cols)]
    for _, r in d.iterrows():
        lines.append('| ' + ' | '.join(fmt(v) for v in r.values) + ' |')
    return '\n'.join(lines)


RENT_EXTRA = 'true'
LICENCE = """Open Government Data License v1.0 (https://data.gov.tw/license), attribution: Department of Land Administration,
Ministry of the Interior, PLVR Open Data (plvr.land.moi.gov.tw). Microdata are not redistributed."""
FLAGTEXT = """flag_social = rental housing service field contains social housing (managed or sublet; MOI notes these rents can be
reported after discount). flag_nonstandard_let = rental type shared studio or shared room (SPEC 10.13); independent
studios are standard lets with x_independent_studio = True (robustness row). Both fields exist only in releases from
2023-10-21 on (x_rent_fields_available); earlier contracts are unflagged by construction, not known to be private.
flag_renewal (SPEC 10.12) = True where the remark mentions renewal (any year), False where the release carries the
post-2023-10 fields and the remark does not, null otherwise (x_renewal_status = 'renewal status unknown'; these stay in
the main row, labelled). x_same_rent_as_prev = the contract repeats the previous registered rent of the unit exactly. flag_regulated: none. no_object_id = flats
without a floor in the address and rows whose address could not be parsed into a unit key (kept for area estimands)."""
CELLS = ['geo_building', 'geo_road', 'geo_township']
CLUSTERTEXT = 'township/district'
LEDGER_TEXT = """Existing V2 ledger (results/ledger/taiwan.csv, taiwan/ladder/tw_ladder_v2.py, repaired 2026-11-14), flats, same unit
within district x quarter: forward IV other sale C0 0.644, C1 0.599, C2 0.573 (N 5,670; the SPEC section 7 validation
target); both-way C2 0.570 / 0.952, product 0.542 (N 1,344; reverse instrument another contract >= 400 days away); OLS on
the both-way sample C2 0.471 / 0.625. Road x year C2 both-way 0.406 / 1.242 (N 726). The descriptive slope above (flats,
township x sale year, no controls, all pairs) is 0.615 (N 14,502), between the ledger's C0 OLS on the IV sample (0.620)
and its C0 forward IV (0.644); the registry counted 17,455 non-flagged contracts with a same-unit sale within 365 days,
here 17,392.

Expected differences from the ledger:
- Releases: the ledger's analysis files stop at 2026-09-03 (sales) and 2026-08-10 (rents); here every release to the
  current one of 2026-11-14 is read (sales registered to 2026-10-31, rents contracted to 2026-09-30).
- Read by column name from the raw CSVs, not from the positional staging parquet; the rental service and type fields come
  from the same rows instead of the separately recovered extra-field file, so the ledger's 'ambiguous' status (10 rows)
  does not arise.
- Dates: the old build clamped the day of month to 1-28; here the true date is used. Pairs within a few days of the
  365-day window edge can change.
- District names: '台' is unified to '臺' before stripping the district from the address, which repairs keys for a few
  districts written with '台'; township codes keep the district as written so they match std/geo/taiwan_units.parquet.
- Renewals (SPEC 10.12): the ledger excluded renewals identified from releases of 2023-10 on (4,341); here
  flag_renewal = True wherever the remark mentions renewal, in any year (63,667 rents, of which 58,425 are social-housing
  contracts), and renewals are out of the main rows. Pre-2023-10 contracts without such a remark are 'renewal status
  unknown' (null) and stay in the main row, as in the ledger, except the 865 pre-2023 contracts whose remark names a
  renewal, which the ledger kept.
- Independent studios (SPEC 10.13) are standard lets here (flagged x_independent_studio); the ledger dropped them as
  room_or_suite. This enlarges the main rent pool relative to the ledger; the engine reproduces the ledger by excluding
  x_independent_studio in the validation row.
- Rent instrument (SPEC 10.11): distinct tenancy, >= 180 days, exact repeats of the previous registered rent excluded;
  Taiwan is validated on the 400-day robustness row (ledger rule: any other non-flagged contract >= 400 days away,
  repeats allowed, shown as rent_instr_any_400d).
- Flats without a floor in the address are dropped by the ledger; here they are kept with object_id null.
- Trims: the ledger trims within rent year x market status on the pair sample; SPEC 3.7 trims within period x type."""
PROBLEMS = """- No stable unit identifier: the unit key is parsed from the address (90.3 percent of records have one; 103,727 flat
  sales and 32,829 flat rents have no floor in the address, 48,886 house and 43,207 flat sales have no parsable address).
- Rental service and rental type fields exist only from 2023-10; 198,356 earlier contracts and 32,829 later ones with
  empty fields are 'status unknown'. 212,385 contracts (47 percent of all rents) are social-housing managed or sublet.
- Rents are thin before 2016 (5,000-13,000 a year) and the registered pool is mainly broker and rental-business leases.
- Release windows switch from filing date to contract date for rents (112S4, 113S1); contracts signed before a switch
  may sit in later releases. Serial numbers repeated across releases (49 sales, 114 rents) were resolved to the latest
  release.
- 1,763 sale and 110 rent records sit in district names that std/geo/taiwan_units.parquet does not carry (band codes
  null).
- new_build is set for 28 percent of sales (sale within a year of completion, mostly presale deliveries)."""
DECISIONS = """Settled by the coordinator (SPEC 10.11-10.16) and implemented: distinct-tenancy rent instrument
(x_same_rent_as_prev), renewals out of the main rows with 'renewal status unknown' before 2023-10, independent studios
standard with a flag, unallocable deals dropped and counted in the meta file. Still open:
1. Flats without a floor in the address have object_id null (excluded from same-unit pairs, kept for area means).
   Using the floor field (x_floor_from_field) would add unit keys but can merge two flats on one floor.
2. Presale contracts are not included (no unit address after the 2021 reform).
3. The validation row must reproduce the ledger sample (400-day any-repeat instrument, independent studios and labelled
   renewals excluded, 865 pre-2023 remark renewals kept); the engine needs these as an explicit validation variant."""


def report(path=None):
    path = path or str(OUT / f'{SLUG}.parquet')
    meta = json.loads((OUT / f'{SLUG}_meta.json').read_text(encoding='utf-8'))
    cfg = json.loads((ROOT / 'std' / 'configs' / f'{SLUG}.json').read_text(encoding='utf-8'))
    o = diagnostics(path, CELLS, cfg['rent_concepts_main'], cfg['price_concepts_main'], RENT_EXTRA)
    src = '\n'.join(f"- {k} ({v['bytes']:,} bytes, sha256 {v['sha256']})" for k, v in meta['sources'].items())
    dr = md_table(pd.DataFrame(meta['dropped']))
    val = meta['validation']
    txt = f"""# Adapter report: {SLUG}

Adapter `std/adapters/{SLUG}.py`, version {meta['adapter_version']}, built {meta['built']}. Config `std/configs/{SLUG}.json`.
Records `{meta['records']}` (sha256 {meta['records_sha256']}), {meta['rows']:,} rows. Validation with
`std/common.py validate_records`: errors {val['errors'] or 'none'}; warnings: {'; '.join(val['warnings'])}.
CPI: {meta['cpi']}. Bands: {json.dumps(meta['bands'])}.

Everything below describes the records. The slope is a sanity check, not a result.

## Sources
{src}

{meta.get('source_note', '')}

Licence: {LICENCE}

## Rows by side, concept and type
{md_table(o['by_side_concept_type'])}

## Rows by year (contract date)
{md_table(o['by_side_year'])}

## Flags
{md_table(o['flags'])}

{FLAGTEXT}

## Dropped rows by reason (raw files -> records)
{dr}

## Same-object pairs and instruments (main samples: standard lets, {', '.join(cfg['rent_concepts_main'])} rents, {', '.join(cfg['price_concepts_main'])} prices)
Rent records with a same-object sale within 365 days: {o['pairs_rent_records']:,}. Objects with at least one main-sample
sale and one main-sample letting (any distance): {o['objects_both_sides']:,}. Pairs below keep one letting per sale
(nearest). price_instrument = another sale more than 365 days from both pair dates (prev_sale: before both).
rent_instr_distinct_180d = another main-sample letting of the object at least 180 days from the pair letting that
does not repeat the previous registered rent exactly (SPEC 10.11, x_same_rent_as_prev); 365d and 400d are the
robustness gaps; rent_instr_any_400d (any other letting >= 400 days, repeats allowed) is the old Taiwan ledger rule.
Main samples exclude renewals (flag_renewal True; SPEC 10.12). both_instruments uses the 180-day distinct rule.

{md_table(o['pairs'])}

## Descriptive within-cell OLS slope (sanity check, not a result)
ln(annual rent) on ln(price), one pair per sale, no controls, cell x sale year x type effects, singletons dropped,
1st/99th percentile trim of ln rent and ln price within sale year x type in the pair sample, SE clustered on the record
cluster field ({CLUSTERTEXT}).

{md_table(o['sanity'])}

## Comparison with the existing ledger
{LEDGER_TEXT}

## Problems found
{PROBLEMS}

## Decisions for the user to confirm
{DECISIONS}
"""
    (ROOT / 'std' / 'adapters' / f'{SLUG}_REPORT.md').write_text(txt, encoding='utf-8')
    log('report written')
    return o


if __name__ == '__main__':
    if '--report' not in sys.argv:
        build()
    report()
