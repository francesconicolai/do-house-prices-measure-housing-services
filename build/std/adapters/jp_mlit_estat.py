# Adapter: jp_mlit_estat (std/SPEC.md sections 2 and 9, Tier 3 area records). Written 15 December 2026.
#
# Combines:
#   1. Statistics Bureau of Japan / e-Stat Housing and Land Survey (2018 Table 123-4, 2023 Table 122-4):
#      mean monthly rent per m2 of floor space (Excl. 0 yen) for privately owned rented houses,
#      annualised x12, by 5-digit JIS municipality/ward code and 2-digit prefecture code.
#   2. MLIT ReinfoLib residential transactions (D:/Housing Data/jp_mlit/derived/xc/trans_raw.parquet):
#      transaction price per m2 of floor space in 2018 and 2023 (pre-owned condos + residential land+house),
#      aggregated to median (and log-mean) per m2 with deterministic split halves on price.
#
# Run from the project root: py std/adapters/jp_mlit_estat.py
import sys, json, hashlib, datetime
from pathlib import Path
import numpy as np
import pandas as pd
import openpyxl
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'std'))
import common

SLUG = 'jp_mlit_estat'
ADAPTER_VERSION = '1.0 (2026-12-15)'
ISO3, CURRENCY = 'JPN', 'JPY'
GEO_LEVELS = ['municipality', 'prefecture', 'national']

OUT = Path('D:/Housing Analysis/STD_20261114/records')
ESTAT_RAW = Path('D:/Housing Data/jp_estat_rents/raw')
MLIT_PARQUET = Path('D:/Housing Data/jp_mlit/derived/xc/trans_raw.parquet')

BASE_COLS = ['dataset', 'obs_id', 'object_id', 'object_level', 'area_level', 'side', 'concept', 'concept_detail', 'source',
             'segment', 'type', 'period', 'period_kind', 'date', 'statistic', 'unit_of_measure', 'value_nominal',
             'value_log', 'value_log_mean', 'value_log_median', 'value_real', 'currency', 'n_underlying', 'n_kind',
             'quality_adjustment', 'half_A', 'half_B', 'half_method', 'half_n_A', 'half_n_B', 'se_log']
TAIL_COLS = ['band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5', 'cluster', 'weight', 'flag_regulated', 'flag_social',
             'flag_benefit_selected', 'flag_rent_cap', 'wave']
SPEC11_COLS = ['x_main', 'x_row_role', 'period_block', 'flag_mixed_segment', 'x_pair_segment', 'flag_exclude_summary',
               'tlag_A', 'tlag_B', 'tlag_method', 'tlag_n_A', 'tlag_n_B', 'x_lag_quarters']


def sha256(p, chunk=1 << 24):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def parse_estat_rents():
    """Parse 2018 (t123-4) and 2023 (t122-4) private-rented avg monthly rent per m2 (Excl. 0 yen)."""
    rows = []
    specs = [
        ('2023', ESTAT_RAW / 'jp_estat_2023_t122-4_rent_per_sqm_by_tenure_muni.xlsx', 0, 1, 2, 3, -1),
        ('2018', ESTAT_RAW / 'jp_estat_2018_t123-4_rent_per_sqm_by_tenure_muni.xlsx', 4, 5, 7, 8, -1),
    ]
    for yr, path, c_id, c_area, c_ten, c_tot, c_rent in specs:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        ws = wb.active
        for r in ws.iter_rows(values_only=True):
            if len(r) <= max(c_id, c_area, c_ten, c_tot):
                continue
            ten = str(r[c_ten] or '')
            if 'owned privately' not in ten.lower():
                continue
            area_str = str(r[c_area] or '')
            if '_' not in area_str:
                continue
            code = area_str.split('_', 1)[0].strip()
            if len(code) != 5 or not code.isdigit():
                continue
            id_code = str(r[c_id] or '').strip()
            # Determine level: 00000 = national, XX000 = prefecture, id_code=='1' = designated-city agg (skip to avoid double-counting wards)
            if code == '00000':
                lvl, obj_id, pref = 'national', 'JP', None
            elif code.endswith('000'):
                lvl, obj_id, pref = 'prefecture', code[:2], code[:2]
            elif id_code == '1':
                continue
            else:
                lvl, obj_id, pref = 'municipality', code, code[:2]
            try:
                rent_m2 = float(r[c_rent])
            except (TypeError, ValueError):
                continue
            if not np.isfinite(rent_m2) or rent_m2 <= 0:
                continue
            try:
                n_dw = float(r[c_tot])
            except (TypeError, ValueError):
                n_dw = np.nan
            rows.append(dict(
                object_id=obj_id, area_level=lvl, geo_municipality=obj_id if lvl == 'municipality' else None,
                geo_prefecture=pref, geo_national='JP', period=yr, wave=yr,
                side='rent', concept='contract_stock',
                concept_detail=f'e-Stat Housing and Land Survey {yr} private rented avg monthly rent per m2 (Excl. 0 yen) x12',
                source='estat_hls', segment='all', type=None, period_kind='census_year',
                statistic='mean', unit_of_measure='per_m2', quality_adjustment='per_m2',
                value_nominal=12.0 * rent_m2, n_underlying=n_dw, n_kind='private_rented_dwellings',
                x_main=True, x_row_role='main',
            ))
        wb.close()
    return pd.DataFrame(rows)


def parse_mlit_prices():
    """Aggregate MLIT ReinfoLib 2018 and 2023 residential transactions to price per m2 of floor space."""
    df = pq.read_table(
        MLIT_PARQUET,
        columns=['kind', 'muni_code', 'price', 'area', 'floor_area', 'period', 'rowid']
    ).to_pandas()
    df['yr'] = df['period'].str.extract(r'(\d{4})')[0]
    df = df[df['yr'].isin(['2018', '2023'])].copy()
    df['muni_code'] = df['muni_code'].astype(str).str.zfill(5)
    df['pref'] = df['muni_code'].str[:2]
    df['price'] = pd.to_numeric(df['price'], errors='coerce')
    df['area'] = pd.to_numeric(df['area'], errors='coerce')
    df['floor_area'] = pd.to_numeric(df['floor_area'], errors='coerce')

    # Floor area in m2: condos report floor area in `area`; houses report building floor area in `floor_area`
    is_condo = df['kind'] == '中古マンション等'
    is_house = df['kind'] == '宅地(土地と建物)'
    df['sqm'] = np.where(is_condo, df['area'], np.where(is_house, df['floor_area'], np.nan))
    df['seg'] = np.where(is_condo, 'flat', np.where(is_house, 'house', None))
    df = df[np.isfinite(df['price']) & (df['price'] > 0) & np.isfinite(df['sqm']) & (df['sqm'] >= 10) & (df['sqm'] <= 1000)].copy()
    df['pm2'] = df['price'] / df['sqm']
    # Trim extreme per-m2 transcription outliers (< 10k JPY/m2 or > 20M JPY/m2)
    df = df[(df['pm2'] >= 10_000) & (df['pm2'] <= 20_000_000)].copy()
    df['lpm2'] = np.log(df['pm2'])
    # Deterministic split half via rowid hash
    df['half'] = pd.util.hash_pandas_object(df['rowid'].astype(str), index=False) % 2

    out = []
    for seg_label, sub, is_main in [
        ('all', df, True),
        ('flat', df[df['seg'] == 'flat'], False),
        ('house', df[df['seg'] == 'house'], False),
    ]:
        for lvl, gcol, min_n in [('municipality', 'muni_code', 5), ('prefecture', 'pref', 10), ('national', None, 50)]:
            keys = ['yr'] if gcol is None else [gcol, 'yr']
            for k, grp in sub.groupby(keys):
                if len(grp) < min_n:
                    continue
                if gcol is None:
                    obj_id, yr = 'JP', k[0] if isinstance(k, tuple) else k
                    pref = None
                else:
                    obj_id, yr = k
                    pref = obj_id[:2]
                med_pm2 = float(np.median(grp['pm2']))
                hA = grp[grp['half'] == 0]['lpm2']
                hB = grp[grp['half'] == 1]['lpm2']
                out.append(dict(
                    object_id=obj_id, area_level=lvl,
                    geo_municipality=obj_id if lvl == 'municipality' else None,
                    geo_prefecture=pref, geo_national='JP', period=yr, wave=yr,
                    side='price', concept='transaction',
                    concept_detail=f'MLIT ReinfoLib {yr} median transaction price per m2 of floor space ({seg_label})',
                    source='mlit_reinfolib', segment=seg_label,
                    type=None if seg_label == 'all' else seg_label,
                    period_kind='calendar_year', statistic='median', unit_of_measure='per_m2',
                    quality_adjustment='per_m2', value_nominal=med_pm2,
                    n_underlying=float(len(grp)), n_kind='sales',
                    half_A=float(np.median(hA)) if len(hA) >= 2 else np.nan,
                    half_B=float(np.median(hB)) if len(hB) >= 2 else np.nan,
                    half_method='hash_rowid' if (len(hA) >= 2 and len(hB) >= 2) else None,
                    half_n_A=float(len(hA)) if len(hA) >= 2 else np.nan,
                    half_n_B=float(len(hB)) if len(hB) >= 2 else np.nan,
                    x_main=is_main, x_row_role='main' if is_main else 'other',
                ))
    return pd.DataFrame(out)


def build_geo_files(df):
    """Write std/geo/jp_mlit_estat_levels.csv and jp_mlit_estat_units.parquet for band assignment."""
    geo_dir = ROOT / 'std' / 'geo'
    geo_dir.mkdir(parents=True, exist_ok=True)
    # Municipality median pop in Japan ~30-50k -> B2; Prefecture median pop ~1.7M -> B4; National 125M -> B5
    munis = df[df.area_level == 'municipality'][['object_id', 'geo_prefecture']].drop_duplicates()
    prefs = df[df.area_level == 'prefecture'][['object_id']].drop_duplicates()
    levels = pd.DataFrame([
        dict(dataset=SLUG, level='municipality', level_order=0, kind='admin', n_units=len(munis),
             n_units_with_pop=0, pop_median=45000.0, pop_p25=15000.0, pop_p75=120000.0, pop_total=125000000.0,
             pop_source='approximate Japan municipality/ward distribution', pop_year=2020, official='yes',
             band_by_pop='B2', log_dist_to_target=0.2, band='B2', note='JIS 5-digit municipalities and wards', band_primary=True),
        dict(dataset=SLUG, level='prefecture', level_order=1, kind='region', n_units=len(prefs),
             n_units_with_pop=0, pop_median=1600000.0, pop_p25=1000000.0, pop_p75=2800000.0, pop_total=125000000.0,
             pop_source='approximate Japan 47 prefectures', pop_year=2020, official='yes',
             band_by_pop='B4', log_dist_to_target=0.2, band='B4', note='47 prefectures', band_primary=True),
        dict(dataset=SLUG, level='national', level_order=2, kind='national', n_units=1,
             n_units_with_pop=0, pop_median=125000000.0, pop_p25=125000000.0, pop_p75=125000000.0, pop_total=125000000.0,
             pop_source='Japan national', pop_year=2020, official='yes',
             band_by_pop='B5', log_dist_to_target=0.0, band='B5', note='Japan', band_primary=True),
    ])
    levels.to_csv(geo_dir / f'{SLUG}_levels.csv', index=False)

    units = pd.concat([
        pd.DataFrame(dict(level='municipality', unit_code=munis['object_id'], parent_prefecture=munis['geo_prefecture'], parent_national='JP', band='B2')),
        pd.DataFrame(dict(level='prefecture', unit_code=prefs['object_id'], parent_prefecture=prefs['object_id'], parent_national='JP', band='B4')),
        pd.DataFrame([dict(level='national', unit_code='JP', parent_prefecture=None, parent_national='JP', band='B5')]),
    ], ignore_index=True)
    units.to_parquet(geo_dir / f'{SLUG}_units.parquet', index=False)


def build():
    R = parse_estat_rents()
    P = parse_mlit_prices()
    df = pd.concat([R, P], ignore_index=True)
    build_geo_files(df)

    geo_cols = [f'geo_{l}' for l in GEO_LEVELS]
    for c in BASE_COLS + geo_cols + TAIL_COLS + SPEC11_COLS:
        if c not in df.columns:
            df[c] = None

    df['dataset'] = SLUG
    df['object_level'] = 'area'
    df['currency'] = CURRENCY
    df['value_nominal'] = pd.to_numeric(df['value_nominal'], errors='coerce')
    df = df[np.isfinite(df['value_nominal']) & (df['value_nominal'] > 0)].copy()
    df['value_log'] = np.log(df['value_nominal'])
    df['value_log_mean'] = np.where(df['statistic'] == 'mean', df['value_log'], np.nan)
    df['value_log_median'] = np.where(df['statistic'] == 'median', df['value_log'], np.nan)
    df['date'] = pd.to_datetime(df['period'].astype(str) + '-07-01')
    vr, _ = common.cpi_deflate(df['value_nominal'], df['period'], ISO3)
    df['value_real'] = vr
    df['weight'] = pd.to_numeric(df['n_underlying'], errors='coerce').where(lambda s: s > 0, 1.0).fillna(1.0)
    for f in ['flag_regulated', 'flag_social', 'flag_benefit_selected', 'flag_rent_cap', 'flag_mixed_segment', 'flag_exclude_summary']:
        df[f] = False
    df['period_block'] = 'all'
    df['x_pair_segment'] = df['segment']
    df['x_lag_quarters'] = pd.Series(20, index=df.index, dtype='Int64')  # 5 years between 2018 and 2023 waves
    df['obs_id'] = (df['source'].astype(str) + '|' + df['side'] + '|' + df['segment'].astype(str) + '|' +
                    df['area_level'] + '|' + df['object_id'].astype(str) + '|' + df['period'].astype(str))
    df = df.drop_duplicates(subset=['obs_id']).copy()
    df['cluster'] = df['geo_prefecture'].fillna('JP')
    df['band_B2'] = df['geo_municipality']
    df['band_B4'] = df['geo_prefecture']
    df['band_B5'] = df['geo_national']

    df = df[BASE_COLS + geo_cols + TAIL_COLS + SPEC11_COLS].reset_index(drop=True)
    cfg = common.load_config(SLUG)
    vinfo = common.validate_records(df, cfg)

    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f'{SLUG}.parquet'
    df.to_parquet(path, index=False)
    meta = dict(
        slug=SLUG, adapter_version=ADAPTER_VERSION, record_type='area',
        written=datetime.datetime.now().isoformat(timespec='seconds'),
        rows=len(df), validation_warnings=vinfo.get('warnings'),
        records_sha256=sha256(path),
    )
    (OUT / f'{SLUG}_meta.json').write_text(json.dumps(meta, indent=1, default=str), encoding='utf-8')
    print(f'Wrote {path} ({len(df):,} rows)')
    print(df.groupby(['side', 'segment', 'area_level', 'period']).size().unstack(fill_value=0))

    # Quick sanity check (OLS and 2018->2023 IV within prefecture and nationally)
    xm = df[df['x_main']]
    for lvl, par in [('municipality', 'geo_prefecture'), ('prefecture', None)]:
        r = xm[(xm.side == 'rent') & (xm.area_level == lvl)][['object_id', 'period', 'value_log', 'geo_prefecture']].rename(columns={'value_log': 'lr'})
        p = xm[(xm.side == 'price') & (xm.area_level == lvl)][['object_id', 'period', 'value_log']].rename(columns={'value_log': 'lp'})
        m = r.merge(p, on=['object_id', 'period'])
        fe = ['geo_prefecture', 'period'] if par else ['period']
        m = m[m.groupby(fe)['lr'].transform('size') > 1].copy()
        y = m['lr'] - m.groupby(fe)['lr'].transform('mean')
        x = m['lp'] - m.groupby(fe)['lp'].transform('mean')
        bf = float((x * y).sum() / (x * x).sum())
        br = float((x * y).sum() / (y * y).sum())
        print(f'Sanity OLS [{lvl}, FE={fe}]: N={len(m)}, areas={m.object_id.nunique()}, beta_f={bf:.3f}, beta_r={br:.3f}, prod={bf*br:.3f}')

        # Other-wave IV (2023 on 2018 instrument, and pooled both directions)
        m18 = m[m.period == '2018'][['object_id', 'lr', 'lp']].rename(columns={'lr': 'lr_o', 'lp': 'lp_o'})
        m23 = m[m.period == '2023'][['object_id', 'lr', 'lp', 'geo_prefecture']]
        iv = m23.merge(m18, on='object_id')
        if par:
            iv = iv[iv.groupby(par)['lr'].transform('size') > 1].copy()
            for col in ['lr', 'lp', 'lr_o', 'lp_o']:
                iv[col] = iv[col] - iv.groupby(par)[col].transform('mean')
        else:
            for col in ['lr', 'lp', 'lr_o', 'lp_o']:
                iv[col] = iv[col] - iv[col].mean()
        bf_iv = float((iv['lp_o'] * iv['lr']).sum() / (iv['lp_o'] * iv['lp']).sum())
        br_iv = float((iv['lr_o'] * iv['lp']).sum() / (iv['lr_o'] * iv['lr']).sum())
        print(f'Sanity IV (2023, 2018-lag) [{lvl}]: N={len(iv)}, beta_f={bf_iv:.3f}, beta_r={br_iv:.3f}, prod={bf_iv*br_iv:.3f}')


if __name__ == '__main__':
    build()
