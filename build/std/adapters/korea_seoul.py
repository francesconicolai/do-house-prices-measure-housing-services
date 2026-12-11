"""Adapter: Seoul registered leases 2011-2025 and registered sales 2006-2026 -> common records (std/SPEC.md s.2, s.9).

Sources (read only, never executed):
  leases  D:/Housing Data/kr_seoul_leases/raw/seoul_leases_<receipt year>.zip  (Seoul Open Data OA-21276;
          CP949 except 2023, which is UTF-8 with BOM)
  sales   D:/Housing Data/kr_molit_seoul_export/raw/<type>/<contract year>.csv  (MOLIT rt.molit.go.kr manual
          export, contract years 2006-2023, CP949, 15 note lines before the header)
          D:/Housing Data/kr_seoul_rtms/raw/seoul_rtms_rcpt_<receipt year>.csv    (Seoul Open Data OA-21275,
          receipt years 2024-2026, CP949; only rows with contract date >= 2024-01-01 are used, earlier contract
          dates are covered by the MOLIT export)

Object: matched cell = cadastral parcel (gu, legal dong, land type, main lot, sub lot) x floor x exclusive area
rounded to 0.01 m2, as in intl/seoul/seoul_rent_price.py (definitions re-implemented here, not imported).
MOLIT areas carry four decimals; they are rounded half-up to 0.01 m2, which matches the lease file's two-decimal
areas about twice as often as truncation (checked on 2023 apartments).
Detached / multi-household houses (dandok-dagagu) have no floor in any file, no lot number in the leases (99.8
percent blank) and a masked lot in the MOLIT sales ('2**'); they are kept with object_grain 'dong_area' or
'dong_maskedlot_area', i.e. NOT parcel-level objects, and cannot be matched to the same dwelling.

Rents: annual rent equivalent = 12 x monthly cash rent + r x deposit, r = 0.04 (main, SPEC 3.2), with r = 0.025
and 0.06 in extra columns. Payment form (jeonse / monthly) is kept in `payment_form`; cash rent alone in
`rent_cash_annual_nominal`; the deposit in `deposit_nominal`. New / renewal labels exist from receipt 2021:
'new' -> concept contract_new, 'renewal' -> contract_stock with flag_renewal True, unlabeled -> contract_mixed.
SPEC 10.7: exact duplicate source rows are dropped first (the 2025 lease ZIP repeats Nov 2024 - Sep 2025
contracts twice); the receipt-2024 ZIP is treated as complete (no incompleteness flag, v1.1).
SPEC 10.8: records without unit identity (detached / multi-household houses, and any record without lot or floor)
keep object_level 'cell' with geo_dong, but object_id is null and object_grain 'area_only', so they enter only area
estimands (E3, E4), never same-object pairs.

Run from the project root:  py std/adapters/korea_seoul.py
"""
from __future__ import annotations

import hashlib
import json
import sys
import zipfile
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

SLUG = 'korea_seoul'
ADAPTER_VERSION = '1.1.0 (2026-11-14, SPEC 10.7-10.9)'
ROOT = Path(__file__).resolve().parents[2]
RAW = Path('D:/Housing Data')
LEASE_DIR = RAW / 'kr_seoul_leases/raw'
MOLIT_DIR = RAW / 'kr_molit_seoul_export/raw'
RTMS_DIR = RAW / 'kr_seoul_rtms/raw'
OUT_DIR = Path('D:/Housing Analysis/STD_20261114/records')
OUT = OUT_DIR / f'{SLUG}.parquet'
META = OUT_DIR / f'{SLUG}_meta.json'

LEASE_YEARS = range(2011, 2026)
MOLIT_YEARS = range(2006, 2024)
RTMS_YEARS = (2024, 2025, 2026)
MOLIT_TYPES = {'apartment': '아파트', 'row_multi': '연립다세대', 'officetel': '오피스텔', 'detached_multi': '단독다가구'}
USE_CODE = {'아파트': 'apartment', '연립다세대': 'row_multi', '오피스텔': 'officetel', '단독다가구': 'detached_multi'}
TYPE_OF_USE = {'apartment': 'flat', 'row_multi': 'flat', 'officetel': 'other', 'detached_multi': 'house'}
R_MAIN, R_LO, R_HI = 0.04, 0.025, 0.06

# Korean CPI, all items, 2020 = 100, annual averages. PROVISIONAL: no Statistics Korea CPI file is on disk;
# levels are chained from published annual inflation rates (Statistics Korea), 2021-2024 levels agree with KOSIS
# to 0.05. 2025 and 2026 are approximate. Replace with an on-disk KOSIS series before any real-value result.
# Within-period comparisons do not depend on the deflator (SPEC 3.1).
CPI_KR = {2006: 76.10, 2007: 78.00, 2008: 81.66, 2009: 83.94, 2010: 86.38, 2011: 89.84, 2012: 91.82,
          2013: 93.01, 2014: 94.22, 2015: 94.88, 2016: 95.83, 2017: 97.65, 2018: 99.10, 2019: 99.50,
          2020: 100.00, 2021: 102.50, 2022: 107.72, 2023: 111.59, 2024: 114.18, 2025: 116.6, 2026: 118.9}

SPEC_FIELDS = ['dataset', 'obs_id', 'object_id', 'object_level', 'side', 'concept', 'date', 'period',
               'value_nominal', 'deposit_nominal', 'value_real', 'currency', 'type', 'floor_area_m2', 'bedrooms',
               'rooms', 'built_year', 'floor_level', 'new_build', 'flag_regulated', 'flag_social',
               'flag_nonstandard_let', 'flag_renewal']
GEO_FIELDS = ['geo_parcel', 'geo_dong', 'geo_gu', 'geo_city']
BAND_FIELDS = ['band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5']
TAIL_FIELDS = ['cluster', 'weight', 'wave']
EXTRA_FIELDS = ['use_type', 'object_grain', 'payment_form', 'rent_cash_annual_nominal', 'value_nominal_r025',
                'value_nominal_r060', 'value_real_r025', 'value_real_r060', 'contract_term', 'renewal_right_used',
                'prev_deposit_nominal', 'prev_cash_annual_nominal', 'status_label_raw', 'receipt_year', 'source',
                'deal_channel', 'buyer_type', 'seller_type', 'land_area_m2',
                'building_name', 'contract_year']
ALL_FIELDS = SPEC_FIELDS + GEO_FIELDS + BAND_FIELDS + TAIL_FIELDS + EXTRA_FIELDS

DROPS: dict[str, int] = {}


def drop(reason: str, n: int) -> None:
    DROPS[reason] = DROPS.get(reason, 0) + int(n)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s.astype('string').str.replace(',', '', regex=False).str.strip(), errors='coerce')


def area_cents(s: pd.Series) -> pd.Series:
    """Area string in m2 -> integer 0.01 m2, rounded half-up from the decimal string (no float rounding)."""
    t = s.astype('string').str.strip()
    parts = t.str.extract(r'^(\d+)(?:\.(\d*))?$')
    whole = pd.to_numeric(parts[0], errors='coerce')
    frac = parts[1].fillna('').str.ljust(4, '0').str[:4]
    frac = pd.to_numeric(frac.where(frac.str.len() > 0, '0000'), errors='coerce')
    tenk = whole * 10000 + frac
    return ((tenk + 50) // 100).astype('Int64')


# ---------------------------------------------------------------------------------------------------- leases
def read_leases() -> pd.DataFrame:
    frames = []
    for y in LEASE_YEARS:
        path = LEASE_DIR / f'seoul_leases_{y}.zip'
        z = zipfile.ZipFile(path)
        name = z.namelist()[0]
        enc = 'utf-8-sig' if y == 2023 else 'cp949'
        d = pd.read_csv(z.open(name), encoding=enc, dtype=str, keep_default_na=True)
        d['_file'] = path.name
        d['_row'] = np.arange(len(d))
        frames.append(d)
        print(f'lease {y}: {len(d):,}', flush=True)
    return pd.concat(frames, ignore_index=True)


def leases(names: dict) -> pd.DataFrame:
    raw = read_leases()
    n0 = len(raw)
    raw_cols = [c for c in raw.columns if c not in ('_file', '_row', '접수년도')]
    dup = raw.duplicated(subset=raw_cols, keep='first')
    drop('lease: exact duplicate of another record (all fields except receipt year)', dup.sum())
    for f, n in raw.loc[dup, '_file'].value_counts().sort_index().items():
        drop(f'lease: of which duplicates found in {f}', n)
    within = raw.duplicated(subset=raw_cols + ['_file'], keep='first')
    drop('lease: of which duplicates within the same ZIP', within.sum())
    d = raw.loc[~dup].copy()
    d['use_type'] = d['건물용도'].map(USE_CODE)
    bad = d['use_type'].isna()
    drop('lease: building use missing or not one of the four housing types', bad.sum())
    d = d.loc[~bad]
    d['date'] = pd.to_datetime(d['계약일'], format='%Y%m%d', errors='coerce')
    bad = d['date'].isna()
    drop('lease: contract date missing or invalid', bad.sum())
    d = d.loc[~bad]
    dep = num(d['보증금(만원)'])
    cash = num(d['임대료(만원)'])
    label = d['전월세구분']
    bad = dep.isna() | cash.isna() | (dep < 0) | (cash < 0) | ((dep <= 0) & (cash <= 0))
    drop('lease: deposit or cash rent missing, negative, or both zero', bad.sum())
    d, dep, cash, label = d.loc[~bad], dep[~bad], cash[~bad], label[~bad]
    out = pd.DataFrame(index=d.index)
    out['side'] = 'rent'
    out['date'] = d['date']
    out['use_type'] = d['use_type']
    out['payment_form'] = np.select([label.eq('전세'), label.eq('월세')], ['jeonse', 'monthly'], 'unlabeled')
    consistent = ((out['payment_form'].eq('jeonse') & cash.eq(0) & dep.gt(0))
                  | (out['payment_form'].eq('monthly') & cash.gt(0)))
    out['flag_nonstandard_let'] = ~consistent
    out['deposit_nominal'] = dep * 1e4
    out['rent_cash_annual_nominal'] = 12 * cash * 1e4
    out['value_nominal'] = out['rent_cash_annual_nominal'] + R_MAIN * out['deposit_nominal']
    out['value_nominal_r025'] = out['rent_cash_annual_nominal'] + R_LO * out['deposit_nominal']
    out['value_nominal_r060'] = out['rent_cash_annual_nominal'] + R_HI * out['deposit_nominal']
    status = d['신규계약구분'].astype('string').str.strip()
    out['status_label_raw'] = status
    is_new = status.eq('신규').fillna(False).to_numpy(bool)
    is_ren = status.eq('갱신').fillna(False).to_numpy(bool)
    out['concept'] = np.select([is_new, is_ren], ['contract_new', 'contract_stock'], 'contract_mixed')
    out['flag_renewal'] = pd.array(np.where(is_ren, True, np.where(is_new, False, None)), dtype='boolean')
    used = d['갱신청구권사용'].notna().to_numpy(bool)
    out['renewal_right_used'] = pd.array(np.where(used, True, np.where(is_new | is_ren, False, None)),
                                         dtype='boolean')
    out['contract_term'] = d['계약기간'].astype('string')
    out['prev_deposit_nominal'] = num(d['종전보증금']) * 1e4
    out['prev_cash_annual_nominal'] = num(d['종전임대료']) * 12e4
    out['receipt_year'] = pd.to_numeric(d['접수년도'], errors='coerce').astype('Int64')
    out['source'] = 'OA-21276:' + d['_file']
    out['obs_id'] = 'L' + d['_file'].str[13:17] + '_' + d['_row'].astype(str)
    out['gu_code'] = d['자치구코드'].astype('string').str.strip()
    out['dong_code'] = d['법정동코드'].astype('string').str.strip()
    out['land_type'] = pd.to_numeric(d['지번구분코드'], errors='coerce').astype('Int64')
    out['lot'] = pd.to_numeric(d['본번'], errors='coerce').astype('Int64')
    out['sublot'] = pd.to_numeric(d['부번'], errors='coerce').astype('Int64')
    out['floor_level'] = pd.to_numeric(d['층'], errors='coerce')
    out['area_c'] = area_cents(d['임대면적'])
    out['built_year'] = pd.to_numeric(d['건축년도'], errors='coerce')
    out['building_name'] = d['건물명'].astype('string').str.replace('\t', '', regex=False).str.strip()
    out['land_area_m2'] = np.nan
    for c in ('deal_channel', 'buyer_type', 'seller_type'):
        out[c] = pd.NA
    print(f'leases kept {len(out):,} of {n0:,}', flush=True)
    return out


# ----------------------------------------------------------------------------------------------------- sales
def molit_sales(names: dict) -> pd.DataFrame:
    frames = []
    for t, use in MOLIT_TYPES.items():
        for y in MOLIT_YEARS:
            path = MOLIT_DIR / t / f'{y}.csv'
            d = pd.read_csv(path, encoding='cp949', skiprows=15, dtype=str, keep_default_na=False)
            d['_file'] = f'{t}/{y}.csv'
            d['_type'] = t
            frames.append(d)
        print(f'molit {t}: done', flush=True)
    raw = pd.concat(frames, ignore_index=True).fillna('')
    n0 = len(raw)
    raw = raw.replace({'-': ''})
    cols = [c for c in raw.columns if c not in ('NO', '_file')]
    dup = raw.duplicated(subset=cols, keep='first')
    drop('sale MOLIT: exact duplicate (all fields except row number)', dup.sum())
    raw = raw.loc[~dup]
    cancelled = raw['해제사유발생일'].str.strip().ne('')
    drop('sale MOLIT: cancelled deal (cancellation date present)', cancelled.sum())
    d = raw.loc[~cancelled].copy()
    ym = d['계약년월'].str.strip()
    day = d['계약일'].str.strip().str.zfill(2)
    d['date'] = pd.to_datetime(ym + day, format='%Y%m%d', errors='coerce')
    price = num(d['거래금액(만원)'])
    bad = d['date'].isna() | price.isna() | (price <= 0)
    drop('sale MOLIT: contract date or price missing / non-positive', bad.sum())
    d, price = d.loc[~bad], price[~bad]
    parts = d['시군구'].str.split()
    gu_name = parts.str[1]
    dong_name = parts.str[2:].str.join(' ')
    out = pd.DataFrame(index=d.index)
    out['side'] = 'price'
    out['concept'] = 'transaction'
    out['date'] = d['date']
    out['use_type'] = d['_type']
    out['value_nominal'] = price * 1e4
    key = list(zip(gu_name, dong_name))
    codes = pd.Series(key, index=d.index).map(names)
    gu_fallback = gu_name.map(lambda g: names.get(('#gu', g), (None, None))[0])
    out['gu_code'] = codes.map(lambda v: v[0] if isinstance(v, tuple) else None).fillna(gu_fallback).astype('string')
    out['dong_code'] = codes.map(lambda v: v[1] if isinstance(v, tuple) else None).astype('string')
    out['dong_name_unmatched'] = np.where(codes.isna(), gu_name + ' ' + dong_name, None)
    bunji = d['번지'].str.strip()
    out['land_type'] = pd.array(np.where(bunji.str.startswith('산'), 2, 1), dtype='Int64')
    masked = bunji.str.contains(r'\*', regex=True) | d['본번'].str.strip().eq('')
    out['lot'] = pd.to_numeric(d['본번'], errors='coerce').astype('Int64').mask(masked)
    out['sublot'] = pd.to_numeric(d['부번'], errors='coerce').astype('Int64').mask(masked)
    out['masked_lot'] = np.where(masked, bunji, None)
    out['floor_level'] = pd.to_numeric(d.get('층', pd.Series('', index=d.index)), errors='coerce')
    area_col = np.where(d['_type'].eq('detached_multi'), d.get('연면적(㎡)', ''), d.get('전용면적(㎡)', ''))
    out['area_c'] = area_cents(pd.Series(area_col, index=d.index))
    land = np.where(d['_type'].eq('row_multi'), d.get('대지권면적(㎡)', ''),
                    np.where(d['_type'].eq('detached_multi'), d.get('대지면적(㎡)', ''), ''))
    out['land_area_m2'] = pd.to_numeric(pd.Series(land, index=d.index), errors='coerce')
    out['built_year'] = pd.to_numeric(d['건축년도'], errors='coerce')
    bname = d.get('단지명', pd.Series('', index=d.index)).where(d['_type'].isin(['apartment', 'officetel']),
                                                              d.get('건물명', pd.Series('', index=d.index)))
    out['building_name'] = bname.astype('string')
    out['deal_channel'] = d['거래유형'].replace('', pd.NA)
    buyer = d['매수자'].where(d['매수자'].ne(''), d.get('매수', pd.Series('', index=d.index)))
    seller = d['매도자'].where(d['매도자'].ne(''), d.get('매도', pd.Series('', index=d.index)))
    out['buyer_type'] = buyer.replace('', pd.NA)
    out['seller_type'] = seller.replace('', pd.NA)
    out['source'] = 'MOLIT-export:' + d['_file']
    out['obs_id'] = 'M_' + d['_type'] + '_' + d['_file'].str[-8:-4] + '_' + d['NO'].str.strip()
    out['receipt_year'] = pd.NA
    print(f'molit kept {len(out):,} of {n0:,}', flush=True)
    return out


def rtms_sales() -> pd.DataFrame:
    frames = []
    for y in RTMS_YEARS:
        path = RTMS_DIR / f'seoul_rtms_rcpt_{y}.csv'
        d = pd.read_csv(path, encoding='cp949', dtype=str)
        d['_file'] = path.name
        d['_row'] = np.arange(len(d))
        frames.append(d)
    raw = pd.concat(frames, ignore_index=True)
    n0 = len(raw)
    # SPEC 10.7: exact duplicates first
    cols = [c for c in raw.columns if c not in ('_file', '_row', '접수연도')]
    dup = raw.duplicated(subset=cols, keep='first')
    drop('sale RTMS: exact duplicate (all fields except receipt year)', dup.sum())
    raw = raw.loc[~dup].copy()
    raw['date'] = pd.to_datetime(raw['계약일'], format='%Y%m%d', errors='coerce')
    raw['price'] = num(raw['물건금액(만원)'])
    raw['area_c'] = area_cents(raw['건물면적(㎡)'])
    key = ['자치구코드', '법정동코드', '지번구분', '본번', '부번', '층', 'area_c', 'date', 'price', '건물용도']
    canc = raw['취소일'].notna()
    cancelled_keys = pd.MultiIndex.from_frame(raw.loc[canc, key].astype(str))
    same_key = pd.MultiIndex.from_frame(raw[key].astype(str)).isin(cancelled_keys)
    drop('sale RTMS: cancelled deal (cancellation date present)', canc.sum())
    drop('sale RTMS: same deal key as a cancelled record', (same_key & ~canc).sum())
    d = raw.loc[~same_key & ~canc].copy()
    rights = d['권리구분'].notna()
    drop('sale RTMS: purchase-right sale (bunyanggwon / ipjugwon), not in the MOLIT sale exports', rights.sum())
    d = d.loc[~rights]
    early = d['date'] < pd.Timestamp('2024-01-01')
    drop('sale RTMS: contract date before 2024, covered by the MOLIT contract-year export', early.sum())
    d = d.loc[~early]
    bad = d['date'].isna() | d['price'].isna() | (d['price'] <= 0) | d['건물용도'].map(USE_CODE).isna()
    drop('sale RTMS: date, price or housing type missing', bad.sum())
    d = d.loc[~bad]
    out = pd.DataFrame(index=d.index)
    out['side'] = 'price'
    out['concept'] = 'transaction'
    out['date'] = d['date']
    out['use_type'] = d['건물용도'].map(USE_CODE)
    out['value_nominal'] = d['price'] * 1e4
    out['gu_code'] = d['자치구코드'].astype('string').str.strip()
    out['dong_code'] = d['법정동코드'].astype('string').str.strip()
    out['land_type'] = pd.to_numeric(d['지번구분'], errors='coerce').astype('Int64')
    out['lot'] = pd.to_numeric(d['본번'], errors='coerce').astype('Int64')
    out['sublot'] = pd.to_numeric(d['부번'], errors='coerce').astype('Int64')
    out['masked_lot'] = None
    out['floor_level'] = pd.to_numeric(d['층'], errors='coerce')
    out['area_c'] = d['area_c']
    out['land_area_m2'] = pd.to_numeric(d['토지면적(㎡)'], errors='coerce')
    out['built_year'] = pd.to_numeric(d['건축년도'], errors='coerce')
    out['building_name'] = d['건물명'].astype('string')
    out['deal_channel'] = d['신고구분'].astype('string')
    out['buyer_type'] = pd.NA
    out['seller_type'] = pd.NA
    out['source'] = 'OA-21275:' + d['_file']
    out['obs_id'] = 'S' + d['_file'].str[16:20] + '_' + d['_row'].astype(str)
    out['receipt_year'] = pd.to_numeric(d['접수연도'], errors='coerce').astype('Int64')
    print(f'rtms kept {len(out):,} of {n0:,}', flush=True)
    return out


def name_map() -> dict:
    """(gu name, dong name) -> (gu code, dong code) from the Seoul lease and sale files (modal code pair)."""
    pairs = []
    for y in LEASE_YEARS:
        z = zipfile.ZipFile(LEASE_DIR / f'seoul_leases_{y}.zip')
        enc = 'utf-8-sig' if y == 2023 else 'cp949'
        pairs.append(pd.read_csv(z.open(z.namelist()[0]), encoding=enc, dtype=str,
                                 usecols=['자치구코드', '자치구명', '법정동코드', '법정동명']))
    for y in RTMS_YEARS:
        pairs.append(pd.read_csv(RTMS_DIR / f'seoul_rtms_rcpt_{y}.csv', encoding='cp949', dtype=str,
                                 usecols=['자치구코드', '자치구명', '법정동코드', '법정동명']))
    p = pd.concat(pairs).dropna()
    p = p.groupby(['자치구명', '법정동명', '자치구코드', '법정동코드']).size().reset_index(name='n')
    p = p.sort_values('n', ascending=False).drop_duplicates(['자치구명', '법정동명'])
    m = {(r.자치구명, r.법정동명): (r.자치구코드, r.법정동코드) for r in p.itertuples()}
    gu = p.drop_duplicates('자치구명')
    for r in gu.itertuples():
        m[('#gu', r.자치구명)] = (r.자치구코드, None)
    return m


# ---------------------------------------------------------------------------------------------- assemble
def assemble(df: pd.DataFrame) -> pd.DataFrame:
    df = df.reset_index(drop=True)
    df['dataset'] = SLUG
    df['object_level'] = 'cell'
    df['currency'] = 'KRW'
    df['type'] = df['use_type'].map(TYPE_OF_USE)
    df['contract_year'] = df['date'].dt.year.astype('Int64')
    df['period'] = df['date'].dt.year.astype(str) + 'Q' + df['date'].dt.quarter.astype(str)
    cpi = df['contract_year'].map(CPI_KR).astype(float)
    df['value_real'] = df['value_nominal'] / cpi * 100
    for r in ('r025', 'r060'):
        df[f'value_real_{r}'] = df[f'value_nominal_{r}'] / cpi * 100 if f'value_nominal_{r}' in df else np.nan
    df['floor_area_m2'] = df['area_c'].astype(float) / 100
    gu = df['gu_code'].astype('string')
    dong = df['dong_code'].astype('string')
    df['geo_gu'] = gu
    df['geo_dong'] = (gu + dong).where(dong.notna(), pd.NA)
    if 'dong_name_unmatched' in df:
        unm = df['dong_name_unmatched'].notna() & df['geo_dong'].isna()
        df.loc[unm, 'geo_dong'] = 'NAME:' + df.loc[unm, 'dong_name_unmatched'].astype(str)
    df['geo_city'] = '11'
    lt = df['land_type'].astype('Int64').astype('string').fillna('1')
    has_lot = df['lot'].notna() & df['lot'].gt(0) & df['geo_dong'].notna()
    df['geo_parcel'] = pd.Series(pd.NA, index=df.index, dtype='string')
    df.loc[has_lot, 'geo_parcel'] = (df.loc[has_lot, 'geo_dong'] + '-' + lt[has_lot] + '-'
                                     + df.loc[has_lot, 'lot'].astype(str) + '-'
                                     + df.loc[has_lot, 'sublot'].fillna(0).astype(str))
    detached = df['use_type'].eq('detached_multi')
    has_floor = df['floor_level'].notna()
    area_s = df['area_c'].astype('string')
    grain = np.select([has_lot & has_floor & ~detached, has_lot, df['masked_lot'].notna() if 'masked_lot' in df else False],
                      ['parcel_floor_area', 'parcel_area', 'dong_maskedlot_area'], 'dong_area')
    df['object_grain'] = grain
    fl = df['floor_level'].astype('Int64').astype('string').fillna('NA')
    oid = np.where(df['object_grain'].eq('parcel_floor_area'),
                   df['geo_parcel'] + '|F' + fl + '|A' + area_s,
                   np.where(df['object_grain'].eq('parcel_area'), df['geo_parcel'] + '|A' + area_s,
                            np.where(df['object_grain'].eq('dong_maskedlot_area'),
                                     df['geo_dong'].astype(str) + '|L' + df.get('masked_lot', '').astype(str) + '|A' + area_s,
                                     df['geo_dong'].astype(str) + '|A' + area_s)))
    df['object_id'] = pd.Series(oid, index=df.index).astype('string')
    df['object_id'] = df['use_type'].str[:3] + ':' + df['object_id']
    # SPEC 10.8: no unit identity -> area-only record (object_id null)
    area_only = ~df['object_grain'].eq('parcel_floor_area')
    df.loc[area_only, 'object_grain'] = 'area_only'
    df.loc[area_only, 'object_id'] = pd.NA
    bad = df['geo_dong'].isna() | (df['area_c'].isna() & ~area_only)
    drop('any: area, legal dong or object key missing', bad.sum())
    df = df.loc[~bad].copy()
    df['cluster'] = df['geo_dong']
    df['weight'] = 1.0
    df['wave'] = pd.NA
    df['bedrooms'] = np.nan
    df['rooms'] = np.nan
    df['new_build'] = pd.array([pd.NA] * len(df), dtype='boolean')
    df['flag_regulated'] = False
    df['flag_social'] = False
    for c in BAND_FIELDS:
        df[c] = pd.NA
    for c in ALL_FIELDS:
        if c not in df:
            df[c] = pd.NA
    sale = df['side'].eq('price')
    df.loc[sale, 'flag_nonstandard_let'] = False
    df['flag_nonstandard_let'] = df['flag_nonstandard_let'].astype(bool)
    df['flag_renewal'] = df['flag_renewal'].astype('boolean')
    df['renewal_right_used'] = df['renewal_right_used'].astype('boolean')
    df['date'] = pd.to_datetime(df['date']).dt.normalize()
    for c in ('obs_id', 'object_id', 'geo_parcel', 'geo_dong', 'geo_gu', 'geo_city', 'cluster', 'wave', 'source',
              'status_label_raw', 'contract_term', 'deal_channel', 'buyer_type', 'seller_type', 'building_name',
              'payment_form') + tuple(BAND_FIELDS):
        df[c] = df[c].astype('string')
    for c in ('deposit_nominal', 'rent_cash_annual_nominal', 'value_nominal_r025', 'value_nominal_r060',
              'value_real_r025', 'value_real_r060', 'prev_deposit_nominal', 'prev_cash_annual_nominal',
              'land_area_m2', 'bedrooms', 'rooms', 'built_year', 'floor_level', 'floor_area_m2', 'value_real',
              'value_nominal', 'weight'):
        df[c] = pd.to_numeric(df[c], errors='coerce').astype(float)
    df['receipt_year'] = pd.to_numeric(df['receipt_year'], errors='coerce').astype('Int64')
    df['contract_year'] = df['contract_year'].astype('Int64')
    return df[ALL_FIELDS]


# -------------------------------------------------------------------------------------------- validation
RENT_CONCEPTS = {'asking', 'contract_new', 'contract_stock', 'contract_mixed', 'tenant_reported', 'owner_hypothetical',
                 'landlord_reported', 'assessed_income'}
PRICE_CONCEPTS = {'transaction', 'asking', 'surveyor_valuation', 'appraisal', 'assessed', 'self_report'}


def validate_local(df: pd.DataFrame, config: dict) -> list[str]:
    """Fallback check against SPEC section 2 (used only if std/common.py is absent)."""
    problems = []
    need = SPEC_FIELDS + BAND_FIELDS + TAIL_FIELDS + config['admin_levels']
    miss = [c for c in need if c not in df]
    if miss:
        problems.append(f'missing fields {miss}')
    if not df['obs_id'].is_unique:
        problems.append('obs_id not unique')
    if df['object_id'].isna().any():
        problems.append('object_id null')
    if not df['side'].isin(['rent', 'price']).all():
        problems.append('side outside rent/price')
    r = df['side'].eq('rent')
    if not df.loc[r, 'concept'].isin(RENT_CONCEPTS).all() or not df.loc[~r, 'concept'].isin(PRICE_CONCEPTS).all():
        problems.append('concept outside SPEC vocabulary')
    if not (df['value_nominal'] > 0).all():
        problems.append('value_nominal not positive')
    if df['date'].isna().any():
        problems.append('date null')
    if not df['type'].isin(['house', 'flat', 'other']).all():
        problems.append('type outside house/flat/other')
    if not df['object_level'].isin(['unit', 'block', 'cell', 'survey_dwelling']).all():
        problems.append('object_level outside vocabulary')
    if df[config['cluster']].isna().any():
        problems.append('cluster null')
    return problems


def validate(df: pd.DataFrame, config: dict) -> str:
    sys.path.insert(0, str(ROOT / 'std'))
    try:
        from common import validate_records  # type: ignore
    except Exception:
        problems = validate_local(df, config)
        if problems:
            raise ValueError('; '.join(problems))
        return 'validated locally against SPEC section 2 (std/common.py not available)'
    res = validate_records(df, config)
    return f'validated with std/common.py validate_records: {res!r}'[:2000]


def build() -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    DROPS.clear()
    names = name_map()
    L = leases(names)
    M = molit_sales(names)
    S = rtms_sales()
    df = assemble(pd.concat([L, M, S], ignore_index=True))
    config = json.loads((ROOT / 'std/configs' / f'{SLUG}.json').read_text(encoding='utf-8'))
    status = validate(df, config)
    df.to_parquet(OUT, index=False)
    sources = ([LEASE_DIR / f'seoul_leases_{y}.zip' for y in LEASE_YEARS]
               + [MOLIT_DIR / t / f'{y}.csv' for t in MOLIT_TYPES for y in MOLIT_YEARS]
               + [RTMS_DIR / f'seoul_rtms_rcpt_{y}.csv' for y in RTMS_YEARS])
    meta = {
        'slug': SLUG, 'adapter_version': ADAPTER_VERSION, 'built': datetime.now().isoformat(timespec='seconds'),
        'records': str(OUT), 'records_sha256': sha256(OUT), 'validation': status,
        'rows': int(len(df)),
        'rows_by_side': df['side'].value_counts().to_dict(),
        'rows_by_side_concept': {f'{a}|{b}': int(n) for (a, b), n in df.groupby(['side', 'concept']).size().items()},
        'rows_by_side_use': {f'{a}|{b}': int(n) for (a, b), n in df.groupby(['side', 'use_type']).size().items()},
        'rows_by_side_year': {f'{a}|{b}': int(n) for (a, b), n in df.groupby(['side', 'contract_year']).size().items()},
        'dropped': DROPS,
        'cpi': {'series': 'Korea CPI all items 2020=100, PROVISIONAL constants in adapter (no file on disk)',
                'values': CPI_KR},
        'deposit_rate': {'main': R_MAIN, 'sensitivity': [R_LO, R_HI]},
        'sources': [{'path': str(p), 'bytes': p.stat().st_size, 'sha256': sha256(p)} for p in sources],
    }
    META.write_text(json.dumps(meta, indent=1, ensure_ascii=False, default=str), encoding='utf-8')
    print(status)
    print(f'wrote {OUT} ({len(df):,} rows)')
    return OUT


# ------------------------------------------------------------------------------- descriptive sanity checks
def _within_ols(df, y, x, group, ctrl=()):
    """OLS slope of y on x within groups (singleton groups dropped), optional controls partialled (FWL)."""
    d = df.dropna(subset=[y, x, *ctrl]).copy()
    d = d[d.groupby(group)[x].transform('size') > 1]
    cols = [y, x, *ctrl]
    dm = d[cols] - d.groupby(group)[cols].transform('mean')
    Y, X = dm[y].to_numpy(), dm[x].to_numpy()
    if ctrl:
        C = dm[list(ctrl)].to_numpy()
        b = np.linalg.lstsq(C, np.column_stack([Y, X]), rcond=None)[0]
        Y, X = Y - C @ b[:, 0], X - C @ b[:, 1]
    beta = float((X * Y).sum() / (X * X).sum())
    # cluster-robust SE by legal dong
    u = Y - beta * X
    g = pd.Series(X * u).groupby(d['geo_dong'].to_numpy()).sum().to_numpy()
    se = float(np.sqrt((g ** 2).sum()) / (X * X).sum())
    return beta, se, len(d), d[group].nunique() if isinstance(group, str) else d.groupby(group).ngroups


def sanity(path: Path = OUT) -> dict:
    """Descriptive within-legal-dong x year OLS on object-year means (sanity only, not a result)."""
    df = pd.read_parquet(path, columns=['side', 'concept', 'use_type', 'object_grain', 'object_id', 'date',
                                        'contract_year', 'value_nominal', 'rent_cash_annual_nominal',
                                        'deposit_nominal', 'payment_form', 'flag_nonstandard_let',
                                        'geo_dong', 'floor_area_m2', 'type'])
    out = {}
    base = df[df.object_grain.eq('parcel_floor_area') & df.use_type.eq('apartment') & ~df.flag_nonstandard_let]
    P = base[base.side.eq('price')].copy()
    R = base[base.side.eq('rent')].copy()
    R['amt_cash'] = R.rent_cash_annual_nominal.where(R.payment_form.eq('monthly'))
    R['amt_eq4'] = R.value_nominal
    R['amt_dep'] = R.deposit_nominal.where(R.payment_form.eq('jeonse'))

    def trim(X, amt, by):
        X = X[X[amt] > 0].copy()
        X['l'] = np.log(X[amt])
        lo = X.groupby(by)['l'].transform(lambda s: s.quantile(.01))
        hi = X.groupby(by)['l'].transform(lambda s: s.quantile(.99))
        return X[(X.l >= lo) & (X.l <= hi)]

    Pt = trim(P, 'value_nominal', ['contract_year'])
    pm = Pt.groupby(['object_id', 'contract_year']).agg(lp=('l', 'mean'), p_dates=('date', 'nunique'),
                                                        geo_dong=('geo_dong', 'first'),
                                                        area=('floor_area_m2', 'first')).reset_index()
    specs = {
        'A new monthly cash, 2024-25 (all lease files)': (R.concept.eq('contract_new'), 'amt_cash', (2024, 2025), True),
        'B new monthly cash + 4% deposit, 2024-25': (R.concept.eq('contract_new') & R.payment_form.eq('monthly'), 'amt_eq4', (2024, 2025), True),
        'C new jeonse deposit, 2024-25': (R.concept.eq('contract_new'), 'amt_dep', (2024, 2025), True),
        'D monthly (any label) cash + 4% deposit, 2011-2023': (R.payment_form.eq('monthly'), 'amt_eq4', tuple(range(2011, 2024)), False),
        'E jeonse deposit (any label), 2011-2023': (R.payment_form.eq('jeonse'), 'amt_dep', tuple(range(2011, 2024)), False),
    }
    for name, (mask, amt, years, _) in specs.items():
        X = R[mask & R.contract_year.isin(years)]
        X = trim(X, amt, ['contract_year'])
        rm = X.groupby(['object_id', 'contract_year']).agg(lr=('l', 'mean'), r_dates=('date', 'nunique')).reset_index()
        m = pm.merge(rm, on=['object_id', 'contract_year'])
        m['cell'] = m.geo_dong + '_' + m.contract_year.astype(str)
        m['ln_area'] = np.log(m.area)
        m['ln_area2'] = m.ln_area ** 2
        r0 = _within_ols(m, 'lr', 'lp', 'cell')
        r1 = _within_ols(m, 'lr', 'lp', 'cell', ('ln_area', 'ln_area2'))
        mr = m[(m.p_dates >= 2) & (m.r_dates >= 2)]
        r2 = _within_ols(mr, 'lr', 'lp', 'cell', ('ln_area', 'ln_area2')) if len(mr) > 30 else (np.nan, np.nan, len(mr), 0)
        out[name] = {'C0': r0, 'C1': r1, 'C1_repeat2each': r2, 'object_years': len(m)}
        print(name, {k: (tuple(round(float(v), 4) if isinstance(v, float) else v for v in val) if isinstance(val, tuple) else val)
                     for k, val in out[name].items()}, flush=True)
    # same-object pairs within 365 days and instrument availability (all use types with parcel_floor_area grain)
    b2 = df[df.object_grain.eq('parcel_floor_area') & ~df.flag_nonstandard_let]
    Pa = b2[b2.side.eq('price')][['object_id', 'date']].sort_values('date')
    Ra = b2[b2.side.eq('rent')][['object_id', 'date', 'use_type', 'payment_form']].sort_values('date')
    near = pd.merge_asof(Ra, Pa.rename(columns={'date': 'sdate'}), left_on='date', right_on='sdate',
                         by='object_id', direction='nearest')
    near['paired'] = (near.date - near.sdate).abs().dt.days <= 365
    pr = near[near.paired]
    out['pairs'] = {'rent_records_with_sale_within_365d': int(len(pr)),
                    'objects_with_pair': int(pr.object_id.nunique()),
                    'by_use': pr.groupby('use_type').size().to_dict(),
                    'by_payment': pr.groupby('payment_form').size().to_dict(),
                    'by_year': pr.groupby(pr.date.dt.year).size().to_dict()}
    sale_span = Pa.groupby('object_id').date.agg(lambda s: (s.max() - s.min()).days)
    let_span = Ra.groupby('object_id').date.agg(lambda s: (s.max() - s.min()).days)
    po = pr.object_id.unique()
    out['instruments'] = {
        'paired_objects_with_two_sales_more_than_365d_apart': int((sale_span.reindex(po) > 365).sum()),
        'paired_objects_with_two_lettings_at_least_180d_apart': int((let_span.reindex(po) >= 180).sum()),
        'objects_with_repeat_sales_gt365d_all': int((sale_span > 365).sum()),
        'objects_with_repeat_lettings_ge180d_all': int((let_span >= 180).sum())}
    print(out['pairs']); print(out['instruments'])
    return out


if __name__ == '__main__':
    if '--sanity' in sys.argv:
        sanity()
    else:
        build()
