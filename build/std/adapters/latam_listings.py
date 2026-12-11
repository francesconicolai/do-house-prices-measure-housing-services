"""Adapter: latam_listings (Argentina only, as registered) -> area records in std/AREA_FORMAT.md (SPEC sections 2, 9, 10, 11).

Sources (read with pandas only; never executed):
  D:/Housing Data/worldwide_rent_price_20261113/raw/RP041/ar-alquiler-por-barrio-2026-11.csv
      Aptologia ciudad x zona x operacion (venta / alquiler) x tipo (casa / departamento / todos): listing count
      (avisos), median asking price (mediana), p25, p75, median price per m2 (mediana_m2), median floor area
      (mediana_area_m2), moneda ARS, fecha_corte 2026-11-13. CC BY 4.0, attribution "Datos: Aptologia".
  D:/Housing Data/worldwide_rent_price_20261113/raw/RP038/tulugar-snapshot-argentina.csv
      TuLugar city medians (USD): sale price, sale price per m2, monthly rent; active listing counts. Free CSV with
      attribution (full terms not read).

Rows (AREA_FORMAT): one per area x period x side x source x segment x unit_of_measure. source 'aptologia' or 'tulugar'
(never pooled); concept 'asking' both sides; statistic 'median'; value_nominal = published median (rents monthly x 12);
value_log = ln(value_nominal) = value_log_median. unit_of_measure 'per_dwelling' (total medians, quality_adjustment
'none') and 'per_m2' (per-m2 medians, quality_adjustment 'per_m2') are separate rows on both sides (SPEC 11.7); the
obs_id carries the unit as a suffix because the AREA_FORMAT key has no unit field. Segments 'house' (casa), 'flat'
(departamento), 'all' (todos, type null); pairs only within segment (11.4). period '2026Q4', period_kind 'edition'.

Geography: area_level 'zona' with object_id = geo_zona = 'ciudad | zona', or area_level 'ciudad' with object_id =
geo_ciudad = ciudad (std/geo keys of std/geo/_scripts/geo_latam_listings.py). Aptologia rows with zona == ciudad hold
the city's listings without a zona (a remainder, not the whole city): area_level 'ciudad', concept_detail
'city remainder: listings without a zona', x_city_remainder True. TuLugar rows are city level, matched to Aptologia
ciudades by the normalised name of intl/latam_listings/latam_common_v2.norm; unmatched or ambiguous names get
object_id 'tulugar:<slug>' and null geo_ciudad. geo_province from the std/geo ciudad parent; geo_national 'AR'.

Currency: Aptologia labels both sides ARS; the implied ARS/USD ratios against TuLugar (meta, REPORT) confirm ARS
(no city near 1). No conversion. No std/cpi/ARG.csv, so value_real is null.

Run from the project root:  py std/adapters/latam_listings.py   (sanity only:  ... --sanity)
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'std'))
from common import validate_records, load_config, attach_bands, file_sha256, RECORDS_DIR  # noqa: E402

SLUG = 'latam_listings'
ADAPTER_VERSION = '1.2 (2026-11-14, AREA_FORMAT incl. SPEC 11 fields)'
RAW = Path('D:/Housing Data/worldwide_rent_price_20261113/raw')
F_APT = RAW / 'RP041/ar-alquiler-por-barrio-2026-11.csv'
F_API = RAW / 'RP041/openapi.json'
F_TUL = RAW / 'RP038/tulugar-snapshot-argentina.csv'
OUT = RECORDS_DIR / f'{SLUG}.parquet'
META = RECORDS_DIR / f'{SLUG}_meta.json'
PERIOD, DATE = '2026Q4', pd.Timestamp('2026-11-13')
TIPO = {'casa': ('house', 'house'), 'departamento': ('flat', 'flat'), 'todos': ('all', None)}
SIDE = {'alquiler': 'rent', 'venta': 'price'}
GEO = ['geo_zona', 'geo_ciudad', 'geo_province', 'geo_national']
BASE_COLS = ['dataset', 'obs_id', 'object_id', 'object_level', 'area_level', 'side', 'concept', 'concept_detail', 'source',
             'segment', 'type', 'period', 'period_kind', 'date', 'statistic', 'unit_of_measure', 'value_nominal',
             'value_log', 'value_log_mean', 'value_log_median', 'value_real', 'currency', 'n_underlying', 'n_kind',
             'quality_adjustment', 'half_A', 'half_B', 'half_method', 'half_n_A', 'half_n_B', 'se_log']
TAIL_COLS = ['band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5', 'cluster', 'weight', 'flag_regulated', 'flag_social',
             'flag_benefit_selected', 'flag_rent_cap', 'wave']
SPEC11 = ['x_main', 'x_row_role', 'period_block', 'flag_mixed_segment', 'x_pair_segment', 'flag_exclude_summary', 'tlag_A',
          'tlag_B', 'tlag_method', 'tlag_n_A', 'tlag_n_B', 'x_lag_quarters']
EXTRA = ['x_city_remainder', 'x_log_p25', 'x_log_p75', 'x_median_area_m2', 'x_log_median_area_m2', 'x_name', 'x_snapshot',
         'x_tulugar_slug', 'x_name_dup_rank']
DROPS: dict[str, int] = {}


def drop(reason, n):
    if n:
        DROPS[reason] = DROPS.get(reason, 0) + int(n)


def norm(s):
    """Same as intl/latam_listings/latam_common_v2.norm."""
    if s is None or (isinstance(s, float) and np.isnan(s)):
        return ''
    s = unicodedata.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode().lower()
    s = re.sub(r'\(.*?\)', ' ', s)
    s = re.sub(r'[^a-z0-9 ]', ' ', s)
    return ' '.join(s.split())


def aptologia():
    a = pd.read_csv(F_APT, encoding='utf-8-sig')
    n0 = len(a)
    a = a.drop_duplicates(); drop('exact duplicate rows (Aptologia)', n0 - len(a))
    m = a['ciudad'].astype(str) == '0'; drop('Aptologia ciudad coded 0', m.sum()); a = a[~m]
    m = ~(a['mediana'] > 0); drop('Aptologia median not positive', m.sum()); a = a[~m]
    a = a[a.pais == 'ar'].copy()
    rows = []
    for uom, col in (('per_dwelling', 'mediana'), ('per_m2', 'mediana_m2')):
        d = a[a[col] > 0].copy()
        if uom == 'per_m2':
            drop('Aptologia per-m2 median missing (per-dwelling row kept)', (~(a[col] > 0)).sum())
        side = d.operacion.map(SIDE)
        mult = np.where(side == 'rent', 12.0, 1.0)
        rem = (d.zona == d.ciudad).values
        lvl = d[col].astype(float).values * mult
        pq = lambda c: (np.log(d[c].where(d[c] > 0).astype(float).values * mult) if uom == 'per_dwelling' else np.nan)
        rows.append(pd.DataFrame({
            'object_id': np.where(rem, d.ciudad, d.ciudad + ' | ' + d.zona),
            'area_level': np.where(rem, 'ciudad', 'zona'),
            'side': side.values, 'concept_detail': np.where(rem, 'city remainder: listings without a zona', 'zona median'),
            'source': 'aptologia', 'segment': d.tipo.map(lambda t: TIPO[t][0]).values,
            'type': d.tipo.map(lambda t: TIPO[t][1]).values, 'unit_of_measure': uom, 'value_nominal': lvl,
            'currency': d.moneda.values, 'n_underlying': d.avisos.astype(float).values,
            'quality_adjustment': 'per_m2' if uom == 'per_m2' else 'none',
            'geo_zona': np.where(rem, None, d.ciudad + ' | ' + d.zona), 'geo_ciudad': d.ciudad.values,
            'x_city_remainder': rem, 'x_log_p25': pq('p25'), 'x_log_p75': pq('p75'),
            'x_median_area_m2': d.mediana_area_m2.where(d.mediana_area_m2 > 0).astype(float).values,
            'x_name': d.zona.values, 'x_snapshot': d.fecha_corte.values}))
    return pd.concat(rows, ignore_index=True), a


def tulugar(apt_raw):
    t = pd.read_csv(F_TUL)
    n0 = len(t)
    t = t.drop_duplicates(); drop('exact duplicate rows (TuLugar)', n0 - len(t))
    t['cn'] = t.city_name.map(norm)
    ac = pd.DataFrame({'ciudad': apt_raw.ciudad.unique()}); ac['cn'] = ac.ciudad.map(norm)
    cnt = ac.cn.value_counts(); uniq = ac[ac.cn.map(cnt) == 1].set_index('cn').ciudad
    t = t.sort_values('active_listings_total', ascending=False)
    t['x_name_dup_rank'] = t.groupby('cn').cumcount()
    t['geo_ciudad'] = np.where(t.x_name_dup_rank == 0, t.cn.map(uniq), None)
    rows = []
    spec = [('rent', 'per_dwelling', 'median_rent_price_usd', 12.0, 'active_listings_rent'),
            ('price', 'per_dwelling', 'median_sale_price_usd', 1.0, 'active_listings_sale'),
            ('price', 'per_m2', 'median_sale_price_per_sqm_usd', 1.0, 'active_listings_sale')]
    for side, uom, col, mult, ncol in spec:
        d = t[t[col] > 0]
        drop(f'TuLugar {col} missing or zero', (~(t[col] > 0)).sum())
        rows.append(pd.DataFrame({
            'object_id': np.where(d.geo_ciudad.notna(), d.geo_ciudad, 'tulugar:' + d.city_slug),
            'area_level': 'ciudad', 'side': side,
            'concept_detail': np.where(d.geo_ciudad.notna(), 'TuLugar city median', 'TuLugar city median, no Aptologia ciudad match'),
            'source': 'tulugar', 'segment': 'all', 'type': None, 'unit_of_measure': uom,
            'value_nominal': d[col].astype(float).values * mult, 'currency': 'USD',
            'n_underlying': d[ncol].astype(float).values, 'quality_adjustment': 'per_m2' if uom == 'per_m2' else 'none',
            'geo_zona': None, 'geo_ciudad': d.geo_ciudad.values, 'x_city_remainder': False,
            'x_name': d.city_name.values, 'x_snapshot': d.stats_date.values,
            'x_tulugar_slug': d.city_slug.values, 'x_name_dup_rank': d.x_name_dup_rank.values}))
    info = {'tulugar_cities': int(t.city_slug.nunique()),
            'tulugar_cities_with_rent': int((t.median_rent_price_usd > 0).sum()),
            'matched_to_aptologia_ciudad': int(t.geo_ciudad.notna().sum()),
            'matched_with_rent': int((t.geo_ciudad.notna() & (t.median_rent_price_usd > 0)).sum()),
            'duplicate_names_not_matched': int((t.x_name_dup_rank > 0).sum()),
            'aptologia_ciudades_ambiguous_names': int((cnt > 1).sum())}
    return pd.concat(rows, ignore_index=True), info


def fx_check(df):
    """Implied ARS per USD: Aptologia city 'all' medians (listing-weighted log means over zona and remainder rows of
    the ciudad) against matched TuLugar city medians."""
    a = df[(df.source == 'aptologia') & (df.segment == 'all')]
    t = df[(df.source == 'tulugar') & df.geo_ciudad.notna()]
    out = {}
    for side, uom in (('price', 'per_m2'), ('price', 'per_dwelling'), ('rent', 'per_dwelling')):
        s = a[(a.side == side) & (a.unit_of_measure == uom)]
        g = s.groupby('geo_ciudad').apply(lambda x: np.average(x.value_log, weights=x.n_underlying), include_groups=False)
        tt = t[(t.side == side) & (t.unit_of_measure == uom)].set_index('geo_ciudad').value_log
        j = pd.concat([g.rename('a'), tt.rename('t')], axis=1, join='inner')
        if len(j):
            r = np.exp(j.a - j.t)
            out[f'{side}_{uom}'] = {'n_cities': int(len(j)), 'median_ARS_per_USD': round(float(r.median()), 1),
                                    'p25': round(float(r.quantile(.25)), 1), 'p75': round(float(r.quantile(.75)), 1),
                                    'min': round(float(r.min()), 1)}
    return out


def build() -> Path:
    A, araw = aptologia()
    T, tinfo = tulugar(araw)
    df = pd.concat([A, T], ignore_index=True)
    U = pd.read_parquet(ROOT / 'std/geo/latam_listings_units.parquet')
    prov = U[U.level == 'ciudad'].drop_duplicates('unit_code').set_index('unit_code').parent_province
    df['geo_province'] = df.geo_ciudad.map(prov)
    df['geo_national'] = 'AR'
    df['dataset'] = SLUG
    df['object_level'] = 'area'
    df['concept'] = 'asking'
    df['period'] = PERIOD
    df['period_kind'] = 'edition'
    df['date'] = DATE
    df['statistic'] = 'median'
    df['value_log'] = np.log(df.value_nominal)
    df['value_log_mean'] = np.nan
    df['value_log_median'] = df.value_log
    df['value_real'] = np.nan
    df['n_kind'] = 'listings'
    for c in ['half_A', 'half_B', 'half_n_A', 'half_n_B', 'se_log']:
        df[c] = np.nan
    df['half_method'] = None
    df['x_log_median_area_m2'] = np.log(df.x_median_area_m2)
    df['cluster'] = df.geo_ciudad
    df['weight'] = df.n_underlying.where(df.n_underlying > 0, 1.0).fillna(1.0)
    for f in ['flag_regulated', 'flag_social', 'flag_benefit_selected', 'flag_rent_cap']:
        df[f] = False
    df['wave'] = None
    df['obs_id'] = (df.source + '|' + df.side + '|' + df.segment + '|' + df.area_level + '|' + df.object_id + '|' + df.period
                    + '|' + df.unit_of_measure)
    dup = df.obs_id.duplicated(keep=False)
    if dup.any():
        raise ValueError(f'obs_id not unique: {df.loc[dup, "obs_id"].head().tolist()}')
    for b in ['band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5']:
        df[b] = None
    cfg = load_config(SLUG)
    df, binfo = attach_bands(df, SLUG, cfg['admin_levels'])
    df = spec11(df)
    df = df[BASE_COLS + GEO + TAIL_COLS + SPEC11 + EXTRA]
    for c in ['obs_id', 'object_id', 'area_level', 'concept_detail', 'source', 'segment', 'type', 'half_method', 'wave', 'cluster'] \
            + GEO + ['band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5', 'x_tulugar_slug', 'x_name', 'x_snapshot']:
        df[c] = df[c].astype('string')
    status = validate_records(df, cfg)
    df.to_parquet(OUT, index=False)
    fx = fx_check(df)
    meta = {'slug': SLUG, 'adapter_version': ADAPTER_VERSION, 'built': datetime.now().isoformat(timespec='seconds'),
            'records': str(OUT), 'records_sha256': file_sha256(OUT), 'format': 'std/AREA_FORMAT.md', 'rows': int(len(df)),
            'rows_by_side_source_concept_segment_level_unit': {'|'.join(map(str, k)): int(v) for k, v in df.groupby(
                ['side', 'source', 'concept', 'segment', 'area_level', 'unit_of_measure']).size().items()},
            'period_range': [PERIOD, PERIOD],
            'cells_by_level_with_both_sides': both_sides(df),
            'dropped': DROPS, 'tulugar_match': tinfo, 'implied_ARS_per_USD': fx, 'bands': binfo, 'validation': status,
            'rows_by_role': {f'{a}|{b}|{c}': int(n) for (a, b, c), n in df.groupby(['source', 'x_row_role', 'x_main']).size().items()},
            'sanity': sanity_rows(df),
            'sources': [{'path': str(p), 'bytes': p.stat().st_size, 'sha256': file_sha256(p)} for p in (F_APT, F_API, F_TUL)]}
    META.write_text(json.dumps(meta, indent=1, default=str), encoding='utf-8')
    print(json.dumps({k: meta[k] for k in ['rows', 'rows_by_role', 'cells_by_level_with_both_sides', 'dropped', 'tulugar_match',
                                           'implied_ARS_per_USD', 'sanity']}, indent=1, default=str))
    print(status['errors'])
    return OUT


def spec11(df):
    """SPEC 11 fields (AREA_FORMAT section 'SPEC 11 fields').
    Unit of measure (11.7), per source x area x segment x period: per_m2 when per-m2 rows exist on both sides, else
    per_dwelling; per-dwelling twins of a per-m2 pair get x_row_role 'per_dwelling_alt'; a per-m2 row whose key has no
    per-m2 pair (one side only, e.g. TuLugar sale per m2) gets 'other'. x_main also requires: Aptologia segment house or
    flat (11.6: tipo todos is a total where type cells exist), not a city remainder (listings without a zona). TuLugar has
    segment 'all' only (no type cells), so its per-dwelling rows are x_main True. One snapshot: period_block 'all', no
    time halves, no lag."""
    k = ['source', 'object_id', 'segment', 'period']
    g = df.groupby(k + ['unit_of_measure']).side.nunique().unstack('unit_of_measure')
    m2_both = (g.get('per_m2') == 2)
    main_uom = pd.Series(np.where(m2_both, 'per_m2', 'per_dwelling'), index=g.index, name='main_uom')
    df = df.merge(main_uom.reset_index(), on=k, how='left')
    role = np.where(df.unit_of_measure == df.main_uom, 'main',
                    np.where(df.unit_of_measure == 'per_dwelling', 'per_dwelling_alt', 'other'))
    role = np.where((role == 'main') & df.x_city_remainder.astype(bool), 'other', role)
    df['x_row_role'] = role
    seg_ok = (df.source == 'tulugar') | df.segment.isin(['house', 'flat'])
    df['x_main'] = (df.x_row_role == 'main') & seg_ok
    df['concept_detail'] = np.where((df.x_row_role == 'other') & (df.unit_of_measure == 'per_m2') & ~df.x_city_remainder.astype(bool),
                                    df.concept_detail + '; per-m2 row without a per-m2 counterpart on the other side',
                                    df.concept_detail)
    df['period_block'] = 'all'
    df['flag_mixed_segment'] = False
    df['x_pair_segment'] = df.segment
    df['flag_exclude_summary'] = False
    for c in ['tlag_A', 'tlag_B', 'tlag_n_A', 'tlag_n_B']:
        df[c] = np.nan
    df['tlag_method'] = None
    df['x_lag_quarters'] = pd.array([pd.NA] * len(df), dtype='Int64')
    for c in ['x_row_role', 'period_block', 'x_pair_segment', 'tlag_method', 'concept_detail']:
        df[c] = df[c].astype('string')
    return df.drop(columns='main_uom')


def both_sides(df):
    out = {}
    for (src, lvl, uom), g in df.groupby(['source', 'area_level', 'unit_of_measure']):
        k = ['object_id', 'period', 'segment']
        r = g[g.side == 'rent'][k].drop_duplicates(); p = g[g.side == 'price'][k].drop_duplicates()
        m = r.merge(p, on=k)
        out[f'{src}|{lvl}|{uom}'] = {'area_period_segment_cells': int(len(m)), 'areas': int(m.object_id.nunique())}
    return out


def sanity_rows(df):
    """AREA_FORMAT recipe: ln rent on ln price across areas at the finest level with both sides (zona), matched on
    segment and period, main concepts (asking), source aptologia, separately by unit_of_measure; demeaned within parent
    (ciudad) x period x segment, and with period x segment effects only; OLS, weights 1. Descriptive, not a result."""
    out = []
    a = df[(df.source == 'aptologia') & (df.area_level == 'zona')]
    for uom, sel in (('per_m2 (x_main rows)', a.x_main & (a.unit_of_measure == 'per_m2')),
                     ('per_dwelling (per_dwelling_alt twins plus main per-dwelling rows; house and flat)',
                      a.segment.isin(['house', 'flat']) & (a.unit_of_measure == 'per_dwelling'))):
        s = a[sel]
        k = ['object_id', 'period', 'segment']
        M = s[s.side == 'rent'][k + ['value_log', 'geo_ciudad']].rename(columns={'value_log': 'lr'}).merge(
            s[s.side == 'price'][k + ['value_log']].rename(columns={'value_log': 'lp'}), on=k)
        for lab, fe in (('within ciudad x period x segment', ['geo_ciudad', 'period', 'segment']),
                        ('period x segment effects only', ['period', 'segment'])):
            m = M[M.groupby(fe).lr.transform('size') > 1]
            y = m.lr - m.groupby(fe).lr.transform('mean'); x = m.lp - m.groupby(fe).lp.transform('mean')
            bf = float((x * y).sum() / (x * x).sum()); br = float((x * y).sum() / (y * y).sum())
            out.append(dict(unit_of_measure=uom, comparison=lab, beta_f_ols=round(bf, 3), beta_r_ols=round(br, 3),
                            product=round(bf * br, 3), N=int(len(m)), n_areas=int(m.object_id.nunique()),
                            n_parent_cells=int(m.groupby(fe).ngroups)))
    return out


def sanity(path: Path = OUT):
    out = sanity_rows(pd.read_parquet(path))
    print(json.dumps(out, indent=1))
    return out


if __name__ == '__main__':
    if '--sanity' in sys.argv:
        sanity()
    else:
        build()
