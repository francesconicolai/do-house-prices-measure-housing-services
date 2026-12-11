"""Adapter: global_grid_liotta -> area records in std/AREA_FORMAT.md (SPEC sections 2, 9, 10, 11).

Format (v1.1): object_level 'area', area_level 'cell_1km', object_id = geo_cell_1km, statistic 'median',
unit_of_measure and quality_adjustment 'per_m2', n_kind 'listings', period_kind 'quarter' (scrape month -> quarter),
segment 'all', wave null. The scrape wave is carried in source: 'liotta_w1' = the sale scrape and the rent scrape
paired with it (closest in date), 'liotta_w2' = second rent scrape (instrument), 'liotta_rent_only' = rent rows of
cities without sale data; x_wave keeps the raw wave label. Pairs only within source liotta_w1 (and w2 rent against
w1 price as the instrument row).

Source (read with pandas only; never executed): Liotta, Viguie, Lepetit et al. (2022), Zenodo 7086267, CC BY 4.0,
  D:/Housing Data/worldwide_rent_price_20261113/raw/RP219/RealEstateData.csv  one row per 1 km cell x Rent/Sale x
      scrape (TransactionSource = website, TransactionMonth, TransactionYear): median asking price or rent per m2
      (medPriceSqm, local currency; rents are monthly), median listing size (medSize, m2), listing count.
  RP219/PopulationDensityData.csv (GHSL 2015 density) and RP219/LandCoverData.csv (ESA CCI class 190 urban share):
      location covariates for C2, merged as in intl/global_grid/grid_beta_v2.py.

Rows: every cell x side x scrape wave with a positive median and at least one listing (exact duplicates dropped
first: six Chinese cities carry every row twice). Rents x 12 (annual per m2). concept 'asking' both sides,
quality_adjustment 'per_m2', statistic 'log_of_published_median', n_underlying = listing count, x_median_size and
x_log_median_size (C1). Rent waves are labelled x_wave_role: 'main' = closest in date to the city's only sale wave
(ties: more listings), 'other' = the remaining rent wave with most listings, 'extra' = any further wave; the sale wave
is 'main'. Same rule as grid_beta_v2.py.

Unit audit (grid_beta_v2.py, repair 2026-11-14), recomputed here on main-wave cells observed on both sides: a city is
flagged x_unit_audit_drop when the implied gross yield 12 x median rent / median price per m2 lies outside 1-20 percent,
or (countries with 2+ cities) its median rent or price per m2 is below 0.4 x the median of the other cities' medians.
Flagged cities are KEPT in the records with the flag and reason, so the engine reproduces the audit (and the
no-exclusion robustness row). x_flag_span marks cities with a p5-p95 span of cell ln rent or ln price above 2.5 on
cells with 3+ listings each side (a robustness exclusion, not part of the audit).

Geography (codes exactly as std/geo/_scripts/geo_global_grid_liotta.py): geo_cell_1km 'City:ID'; geo_block_3km and
geo_block_5km 'City:<X//km*1000>_<Y//km*1000>'; geo_city; geo_country. Currency local, as in the file (World Bank
official FX in D:/Housing Data/global_grid/raw is not applied). value_log_real only where std/cpi/<ISO3>.csv exists.

Run from the project root:  py std/adapters/global_grid_liotta.py   (sanity:  ... --sanity)
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'std'))
from common import validate_records, load_config, attach_bands, file_sha256, cpi_deflate, RECORDS_DIR  # noqa: E402

SLUG = 'global_grid_liotta'
ADAPTER_VERSION = '1.2 (2026-11-14, AREA_FORMAT incl. SPEC 11 fields)'
RAW = Path('D:/Housing Data/worldwide_rent_price_20261113/raw/RP219')
F_RE, F_POP, F_LC = RAW / 'RealEstateData.csv', RAW / 'PopulationDensityData.csv', RAW / 'LandCoverData.csv'
OUT = RECORDS_DIR / f'{SLUG}.parquet'
META = RECORDS_DIR / f'{SLUG}_meta.json'
AUDIT_CSV = ROOT / 'intl/global_grid/results/grid_v2_unit_audit.csv'
MON = {m: i for i, m in enumerate(['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'], 1)}
GEO = ['geo_cell_1km', 'geo_block_3km', 'geo_block_5km', 'geo_city', 'geo_country']
ISO3 = {'UK': 'GBR', 'USA': 'USA', 'South_Korea': 'KOR', 'Singapore': 'SGP', 'Slovenia': 'SVN', 'Iceland': 'ISL'}
DROPS: dict[str, int] = {}


def drop(reason, n):
    if n:
        DROPS[reason] = DROPS.get(reason, 0) + int(n)


def load():
    cols = ['ID', 'X', 'Y', 'City', 'Country', 'Continent', 'Currency', 'dCenter', 'TransactionType', 'TransactionSource',
            'TransactionMonth', 'TransactionYear', 'medSize', 'medPriceSqm', 'nRealEstateData']
    d = pd.read_csv(F_RE, usecols=cols)
    n0 = len(d)
    d = d.drop_duplicates(); drop('exact duplicate rows', n0 - len(d))
    m = ~((d.nRealEstateData > 0) & (d.medPriceSqm > 0)); drop('no listings or no median (empty cell rows)', m.sum())
    d = d[~m].copy()
    assert not d.duplicated(['City', 'ID', 'TransactionType', 'TransactionSource', 'TransactionYear', 'TransactionMonth']).any()
    d['mnum'] = d.TransactionMonth.map(MON)
    d['date_m'] = d.TransactionYear * 12 + d.mnum
    d['wave'] = d.TransactionSource + '_' + d.TransactionYear.astype(str) + d.TransactionMonth
    return d


def wave_roles(d):
    S = d[d.TransactionType == 'Sale']
    assert (S.groupby('City').wave.nunique() == 1).all()
    sale_date = S.groupby('City').date_m.first()
    W = d[d.TransactionType == 'Rent'].groupby(['City', 'wave']).agg(date=('date_m', 'first'), nl=('nRealEstateData', 'sum')).reset_index()
    W['gap'] = (W.date - W.City.map(sale_date)).abs()
    Wp = W[W.City.isin(sale_date.index)].sort_values(['City', 'gap', 'nl'], ascending=[True, True, False])
    main = Wp.groupby('City').head(1)
    rest = Wp[~Wp.set_index(['City', 'wave']).index.isin(main.set_index(['City', 'wave']).index)]
    other = rest.sort_values(['City', 'nl'], ascending=[True, False]).groupby('City').head(1)
    role = {(c, w): 'main' for c, w in zip(main.City, main.wave)}
    role.update({(c, w): 'other' for c, w in zip(other.City, other.wave)})
    r = [role.get((c, w), 'extra' if c in sale_date.index else 'no_sale_wave')
         for c, w in zip(d.City, d.wave)]
    r = np.where(d.TransactionType.values == 'Sale', 'main', r)
    gap = d.City.map(main.set_index('City').gap)
    return r, gap


def audit(d):
    """City-level unit audit of grid_beta_v2.py on main-wave cells observed on both sides."""
    S = d[(d.TransactionType == 'Sale')]
    R = d[(d.TransactionType == 'Rent') & (d.x_wave_role == 'main')]
    P = S[['City', 'ID', 'Country', 'Currency', 'medPriceSqm', 'nRealEstateData']].rename(columns={'medPriceSqm': 'Ps', 'nRealEstateData': 'ns'}).merge(
        R[['City', 'ID', 'medPriceSqm', 'nRealEstateData']].rename(columns={'medPriceSqm': 'Pr', 'nRealEstateData': 'nr'}), on=['City', 'ID'])
    P['r'], P['s'] = np.log(P.Pr), np.log(P.Ps)
    AU = P.groupby('City').agg(Country=('Country', 'first'), Currency=('Currency', 'first'), cells=('r', 'size'),
                               med_rent=('Pr', 'median'), med_price=('Ps', 'median')).reset_index()
    AU['gross_yield_pct'] = 1200 * AU.med_rent / AU.med_price
    for side in ('rent', 'price'):
        rel = []
        for _, a in AU.iterrows():
            o = AU[(AU.Country == a.Country) & (AU.City != a.City)][f'med_{side}']
            rel.append(a[f'med_{side}'] / o.median() if len(o) else np.nan)
        AU[f'{side}_rel_country'] = rel
    B3 = P[(P.nr >= 3) & (P.ns >= 3)]
    for v, lab in (('r', 'rent'), ('s', 'price')):
        AU[f'span_{lab}'] = AU.City.map(B3.groupby('City')[v].apply(lambda x: x.quantile(.95) - x.quantile(.05)))
    AU['flag_yield'] = ~AU.gross_yield_pct.between(1, 20)
    AU['flag_level'] = (AU.rent_rel_country < 0.4) | (AU.price_rel_country < 0.4)
    AU['flag_span'] = (AU.span_rent > 2.5) | (AU.span_price > 2.5)
    AU['excluded'] = AU.flag_yield | AU.flag_level
    AU['reason'] = np.where(AU.flag_yield, 'gross yield outside 1-20 pct (' + AU.gross_yield_pct.round(2).astype(str) + ')',
                            np.where(AU.flag_level, 'rent or price level below 0.4 x other cities of the country', ''))
    return AU


def covariates():
    k = ['City', 'ID']
    pop = pd.read_csv(F_POP, usecols=['ID', 'City', 'PopDensityYear', 'PopDensity'])
    pop = pop[pop.PopDensityYear == 2015].drop_duplicates(k)[k + ['PopDensity']]
    lc = pd.read_csv(F_LC, usecols=['ID', 'City', 'Area', 'ESACCI190'])
    lc['built'] = lc.ESACCI190 / lc.Area
    lc = lc.groupby(k).built.mean().reset_index()
    return pop.merge(lc, on=k, how='outer')


BASE_COLS = ['dataset', 'obs_id', 'object_id', 'object_level', 'area_level', 'side', 'concept', 'concept_detail', 'source',
             'segment', 'type', 'period', 'period_kind', 'date', 'statistic', 'unit_of_measure', 'value_nominal',
             'value_log', 'value_log_mean', 'value_log_median', 'value_real', 'currency', 'n_underlying', 'n_kind',
             'quality_adjustment', 'half_A', 'half_B', 'half_method', 'half_n_A', 'half_n_B', 'se_log']
TAIL_COLS = ['band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5', 'cluster', 'weight', 'flag_regulated', 'flag_social',
             'flag_benefit_selected', 'flag_rent_cap', 'wave']
SPEC11 = ['x_main', 'x_row_role', 'period_block', 'flag_mixed_segment', 'x_pair_segment', 'flag_exclude_summary', 'tlag_A',
          'tlag_B', 'tlag_method', 'tlag_n_A', 'tlag_n_B', 'x_lag_quarters']
SOURCE_OF_ROLE = {'main': 'liotta_w1', 'other': 'liotta_w2', 'extra': 'liotta_w3', 'no_sale_wave': 'liotta_rent_only'}


def build() -> Path:
    d = load()
    d['x_wave_role'], d['x_rent_sale_gap_months'] = wave_roles(d)
    AU = audit(d)
    try:
        old = pd.read_csv(AUDIT_CSV)
        audit_match = {'excluded_here': sorted(AU.City[AU.excluded]), 'excluded_in_grid_v2_unit_audit_csv': sorted(old.City[old.excluded]),
                       'identical': sorted(AU.City[AU.excluded]) == sorted(old.City[old.excluded])}
    except Exception as e:  # file is a result of the old script; comparison only
        audit_match = {'error': str(e)}
    d = d.merge(covariates(), on=['City', 'ID'], how='left')
    side = np.where(d.TransactionType == 'Rent', 'rent', 'price')
    mult = np.where(side == 'rent', 12.0, 1.0)
    lvl = d.medPriceSqm.values * mult
    b3 = d.City + ':' + (d.X // 3000).astype(int).astype(str) + '_' + (d.Y // 3000).astype(int).astype(str)
    b5 = d.City + ':' + (d.X // 5000).astype(int).astype(str) + '_' + (d.Y // 5000).astype(int).astype(str)
    period = d.TransactionYear.astype(str) + 'Q' + ((d.mnum - 1) // 3 + 1).astype(str)
    cell = d.City + ':' + d.ID.astype(str)
    source = d.x_wave_role.map(SOURCE_OF_ROLE)
    detail = np.where(side == 'price', 'median asking sale price per m2 (only sale scrape of the city)',
                      'median asking rent per m2 x 12, ' + d.x_wave_role.map(
                          {'main': 'rent scrape closest to the sale scrape', 'other': 'second rent scrape (instrument)',
                           'extra': 'further rent scrape', 'no_sale_wave': 'city without sale data'}) + ', site ' + d.TransactionSource)
    df = pd.DataFrame({
        'dataset': SLUG, 'object_id': cell, 'object_level': 'area', 'area_level': 'cell_1km', 'side': side,
        'concept': 'asking', 'concept_detail': detail, 'source': source, 'segment': 'all', 'type': None,
        'period': period, 'period_kind': 'quarter',
        'date': pd.to_datetime(dict(year=d.TransactionYear, month=d.mnum, day=1)),
        'statistic': 'median', 'unit_of_measure': 'per_m2', 'value_nominal': lvl, 'value_log': np.log(lvl),
        'value_log_mean': np.nan, 'value_log_median': np.log(lvl), 'value_real': np.nan, 'currency': d.Currency,
        'n_underlying': d.nRealEstateData.astype(float), 'n_kind': 'listings', 'quality_adjustment': 'per_m2',
        'half_A': np.nan, 'half_B': np.nan, 'half_method': None, 'half_n_A': np.nan, 'half_n_B': np.nan, 'se_log': np.nan,
        'geo_cell_1km': cell, 'geo_block_3km': b3, 'geo_block_5km': b5, 'geo_city': d.City, 'geo_country': d.Country,
        'weight': d.nRealEstateData.astype(float), 'wave': None,
        'x_wave': d.wave, 'x_wave_role': d.x_wave_role, 'x_website': d.TransactionSource,
        'x_rent_sale_gap_months': d.x_rent_sale_gap_months,
        'x_median_size': d.medSize, 'x_log_median_size': np.log(d.medSize.where(d.medSize > 0)),
        'x_dcenter_m': d.dCenter, 'x_log_dcenter': np.log(d.dCenter.clip(lower=100)),
        'x_lpop_density': np.log1p(d.PopDensity.fillna(0)), 'x_built_share': d.built.fillna(0),
        'x_X': d.X, 'x_Y': d.Y, 'x_continent': d.Continent,
    })
    for f in ['flag_regulated', 'flag_social', 'flag_benefit_selected', 'flag_rent_cap']:
        df[f] = False
    ex = AU.set_index('City')
    df['x_unit_audit_drop'] = df.geo_city.map(ex.excluded.astype(bool)).astype('boolean').fillna(False).astype(bool)
    df['x_unit_audit_reason'] = df.geo_city.map(ex.reason).fillna('city not observed on both sides (not audited)')
    df['x_flag_span'] = df.geo_city.map(ex.flag_span.astype(bool)).astype('boolean').fillna(False).astype(bool)
    both = set(df[df.source == 'liotta_w1'].groupby('object_id').side.nunique().loc[lambda s: s == 2].index)
    df['x_both_sides_w1'] = df.object_id.isin(both) & df.source.isin(['liotta_w1', 'liotta_w2'])
    for ctry, iso in ISO3.items():
        m = df.geo_country == ctry
        if m.any():
            v, _ = cpi_deflate(df.loc[m, 'value_nominal'], df.loc[m, 'period'], iso)
            df.loc[m, 'value_real'] = v.values
    df['obs_id'] = (df.source + '|' + df.side + '|' + df.segment + '|' + df.area_level + '|' + df.object_id + '|' + df.period)
    dup = df.obs_id.duplicated(keep=False)
    if dup.any():
        raise ValueError(f'obs_id not unique: {df.loc[dup, "obs_id"].head().tolist()}')
    df['cluster'] = df.geo_city
    for b in ['band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5']:
        df[b] = None
    cfg = load_config(SLUG)
    df, binfo = attach_bands(df, SLUG, cfg['admin_levels'])
    # SPEC 11 fields. x_main: source liotta_w1 (sale scrape and the rent scrape paired with it), city kept by the unit
    # audit. liotta_w2 rents (other-wave instrument), rent-only cities and audit-excluded cities are role 'other' with
    # the reason in concept_detail. One scrape per city per source: period_block 'all', no time halves, no lag.
    df['x_main'] = (df.source == 'liotta_w1') & ~df.x_unit_audit_drop
    df['x_row_role'] = np.where(df.x_main, 'main', 'other')
    df['concept_detail'] = np.where((df.source == 'liotta_w1') & df.x_unit_audit_drop,
                                    df.concept_detail + '; city excluded by the unit audit (' + df.x_unit_audit_reason + ')',
                                    df.concept_detail)
    df['period_block'] = 'all'
    df['flag_mixed_segment'] = False
    df['x_pair_segment'] = df.segment
    df['flag_exclude_summary'] = False
    for c in ['tlag_A', 'tlag_B', 'tlag_n_A', 'tlag_n_B']:
        df[c] = np.nan
    df['tlag_method'] = None
    df['x_lag_quarters'] = pd.array([pd.NA] * len(df), dtype='Int64')
    for c in ['x_row_role', 'period_block', 'x_pair_segment', 'tlag_method']:
        df[c] = df[c].astype('string')
    extra = [c for c in df.columns if c not in BASE_COLS + GEO + TAIL_COLS + SPEC11]
    df = df[BASE_COLS + GEO + TAIL_COLS + SPEC11 + extra]
    for c in ['obs_id', 'object_id', 'object_level', 'area_level', 'concept_detail', 'source', 'segment', 'type', 'period',
              'currency', 'half_method', 'wave', 'cluster', 'x_wave', 'x_wave_role', 'x_website', 'x_unit_audit_reason',
              'x_continent'] + GEO + ['band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5']:
        df[c] = df[c].astype('string')
    status = validate_records(df, cfg)
    df.to_parquet(OUT, index=False)
    kept = df[~df.x_unit_audit_drop]
    k3 = kept[(kept.source == 'liotta_w1')]
    c3 = k3.pivot_table(index='object_id', columns='side', values='n_underlying', aggfunc='first').dropna()
    c3 = c3[(c3.rent >= 3) & (c3.price >= 3)]
    city_counts = {
        'cities_any_value': int(df.geo_city.nunique()),
        'cities_with_a_sale_wave': int(df[df.side == 'price'].geo_city.nunique()),
        'cities_with_both_sides_w1': int(df[df.x_both_sides_w1].geo_city.nunique()),
        'cities_with_both_sides_w1_after_audit': int(kept[kept.x_both_sides_w1].geo_city.nunique()),
        'cities_with_3plus_listings_cell_after_audit': int(pd.Series(c3.index).str.split(':').str[0].nunique()),
        'cells_3plus_listings_each_side_after_audit_untrimmed': int(len(c3))}
    meta = {'slug': SLUG, 'adapter_version': ADAPTER_VERSION, 'built': datetime.now().isoformat(timespec='seconds'),
            'records': str(OUT), 'records_sha256': file_sha256(OUT), 'format': 'std/AREA_FORMAT.md', 'rows': int(len(df)),
            'rows_by_side_source_concept_segment_level': {'|'.join(map(str, k)): int(n) for k, n in df.groupby(
                ['side', 'source', 'concept', 'segment', 'area_level']).size().items()},
            'rows_by_source_role_main': {f'{a}|{b}|{c}': int(n) for (a, b, c), n in df.groupby(['source', 'x_row_role', 'x_main']).size().items()},
            'period_range': [str(df.period.min()), str(df.period.max())],
            'city_counts': city_counts,
            'cells_by_level_both_sides_w1': {g: int(df[df.x_both_sides_w1][g].nunique()) for g in GEO},
            'cells_by_level_both_sides_w1_after_audit': {g: int(kept[kept.x_both_sides_w1][g].nunique()) for g in GEO},
            'cities_with_w2_rent_wave': int(df[df.source == 'liotta_w2'].geo_city.nunique()),
            'unit_audit': AU[AU.excluded | AU.flag_span][['City', 'Country', 'Currency', 'cells', 'gross_yield_pct', 'rent_rel_country',
                                                          'price_rel_country', 'excluded', 'flag_span', 'reason']].round(3).to_dict('records'),
            'unit_audit_vs_grid_v2_csv': audit_match, 'dropped': DROPS, 'bands': binfo, 'validation': status,
            'sanity': sanity_rows(df),
            'fx_note': 'local currency as in the file; World Bank official FX (D:/Housing Data/global_grid/raw) not applied',
            'sources': [{'path': str(p), 'bytes': p.stat().st_size, 'sha256': file_sha256(p)} for p in (F_RE, F_POP, F_LC)]}
    META.write_text(json.dumps(meta, indent=1, default=str), encoding='utf-8')
    print(json.dumps({k: meta[k] for k in ['rows', 'rows_by_source_role_main', 'rows_by_side_source_concept_segment_level', 'period_range', 'city_counts',
                                           'cells_by_level_both_sides_w1_after_audit', 'cities_with_w2_rent_wave',
                                           'unit_audit_vs_grid_v2_csv', 'dropped', 'sanity']}, indent=1, default=str))
    print(status['errors'], binfo)
    return OUT


def sanity_rows(df) -> list:
    """AREA_FORMAT recipe at the finest level with both sides (cell_1km), main concepts (asking), source liotta_w1,
    after the unit audit, OLS weights 1, no trims; demeaned within parent x segment cells and with segment effects only.
    Deviation: rent and sale scrapes of a city usually fall in different quarters, so rows are matched on cell and
    source (the w1 pairing), not on period; each city has one w1 pair, so city x segment cells equal city x period
    pair cells. Parent = city (the ledger comparison) and, as a check, the 3 km block. The last row repeats the
    ledger-style sample (3+ listings each side, separate 1/99 trims of city-demeaned values) for comparison.
    Descriptive, not a result."""
    a = df[df.x_main & (df.area_level == 'cell_1km')]
    k = ['object_id', 'segment']
    M = a[a.side == 'rent'][k + ['value_log', 'n_underlying', 'geo_city', 'geo_block_3km']].rename(
        columns={'value_log': 'lr', 'n_underlying': 'nr'}).merge(
        a[a.side == 'price'][k + ['value_log', 'n_underlying']].rename(columns={'value_log': 'lp', 'n_underlying': 'np_'}), on=k)

    def ols(m, fe, lab):
        m = m[m.groupby(fe).lr.transform('size') > 1]
        y = m.lr - m.groupby(fe).lr.transform('mean'); x = m.lp - m.groupby(fe).lp.transform('mean')
        bf = float((x * y).sum() / (x * x).sum()); br = float((x * y).sum() / (y * y).sum())
        return dict(comparison=lab, beta_f_ols=round(bf, 3), beta_r_ols=round(br, 3), product=round(bf * br, 3),
                    N=int(len(m)), n_areas=int(m.object_id.nunique()), n_cities=int(m.geo_city.nunique()),
                    n_parent_cells=int(m.groupby(fe).ngroups))
    out = [ols(M, ['geo_city', 'segment'], 'cells within city x segment (all cells with both sides)'),
           ols(M, ['geo_block_3km', 'segment'], 'cells within 3 km block x segment'),
           ols(M, ['segment'], 'segment effects only (pooled across currencies; orientation only)')]
    full = M.copy()
    keep = np.ones(len(full), bool)
    for v in ('lr', 'lp'):
        x = full[v] - full.groupby('geo_city')[v].transform('mean'); keep &= x.between(*x.quantile([.01, .99])).values
    L = full[keep & (full.nr >= 3).values & (full.np_ >= 3).values]
    out.append(ols(L, ['geo_city', 'segment'], 'ledger-style: within city, 3+ listings each side, 1/99 trims of city-demeaned values'))
    return out


def sanity(path: Path = OUT):
    out = sanity_rows(pd.read_parquet(path, columns=['object_id', 'segment', 'side', 'source', 'area_level', 'value_log',
                                                     'n_underlying', 'geo_city', 'geo_block_3km', 'x_main']))
    print(json.dumps(out, indent=1))
    return out


if __name__ == '__main__':
    if '--sanity' in sys.argv:
        sanity()
    else:
        build()
