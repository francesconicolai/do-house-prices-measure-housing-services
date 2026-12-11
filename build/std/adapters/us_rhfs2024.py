# Adapter: US Rental Housing Finance Survey 2024, public-use file (SPEC v1 sections 2, 9, 10). Tier 2, survey_dwelling.
#
# Also hosts the small helper set shared by the Tier 2 survey adapters written on 14 November 2026 (us_ce, us_rhfs2024,
# gb_was, gb_ehs, gb_mvs2024, es_bde_eff): empty_records, finish (dedupe, CPI, bands, validate, write, meta), sanity
# (descriptive within-cell OLS slope on same-object pairs, the same pairing rule as the engine) and md_counts.
#
# RHFS design: one rental property per record pair. Rent = landlord-reported contract rent (concept landlord_reported):
#   single-unit properties RENT x 12; multi-unit properties the mean of the RENTxxx_R band counts at band midpoints (as in
#   the audited Z_rhfs2024_rent_value.py and intl/survey_ladder_c/rhfs_ladder.py). Price = owner-reported market value
#   (self_report): MRKTVAL_R (single unit), MRKTVALPU_R (value per unit, multi-unit). HOWMVAL = 7 (value obtained by
#   capitalising the rent) is dropped (registry). No geography below national; no panel; no second rent.
# Run from the project root: py std/adapters/us_rhfs2024.py
from __future__ import annotations
import json, sys, datetime
from pathlib import Path
import numpy as np
import pandas as pd

STD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STD))
import common as cm  # noqa: E402

H = STD.parent
REC = cm.RECORDS_DIR


# ----------------------------------------------------------------------------------------------------------------------
# Shared helpers (Tier 2 survey adapters)
# ----------------------------------------------------------------------------------------------------------------------
def empty_records(n: int) -> pd.DataFrame:
    df = pd.DataFrame(index=range(n))
    for f, k in cm.SCHEMA.items():
        if k == 'num':
            df[f] = np.nan
        elif k == 'bool':
            df[f] = pd.Series([pd.NA] * n, dtype='boolean')
        elif k == 'date':
            df[f] = pd.NaT
        else:
            df[f] = pd.Series([None] * n, dtype=object)
    return df


def _cast(df: pd.DataFrame) -> pd.DataFrame:
    for f, k in cm.SCHEMA.items():
        if f not in df.columns:
            df[f] = None
        if k == 'num':
            df[f] = pd.to_numeric(df[f], errors='coerce').astype(float)
        elif k == 'bool':
            df[f] = df[f].astype('boolean')
        elif k == 'date':
            df[f] = pd.to_datetime(df[f])
        else:
            df[f] = df[f].astype(object).where(df[f].notna(), None)
            df[f] = df[f].map(lambda v: v if v is None else str(v))
    return df


def finish(df: pd.DataFrame, slug: str, iso3: str | None, adapter_version: str, sources: dict, dropped: dict,
           extra_meta: dict, out_name: str | None = None) -> tuple[Path, dict]:
    """Exact-duplicate drop (SPEC 10.7), CPI deflation (10.6), bands (10.5), validate_records, write parquet + meta."""
    cfg = cm.load_config(slug)
    df = _cast(df.reset_index(drop=True))
    cols = [c for c in df.columns if c != 'obs_id']
    dup = df.duplicated(cols)
    dropped = dict(dropped)
    dropped['exact duplicate records (SPEC 10.7, all fields except obs_id)'] = int(dup.sum())
    df = df[~dup].reset_index(drop=True)
    if iso3:
        df['value_real'], cpi_note = cm.cpi_deflate(df['value_nominal'], df['period'], iso3)
    else:
        cpi_note = 'no CPI file; value_real null'
    df, band_info = cm.attach_bands(df, slug, cfg['admin_levels'])
    df = _cast(df)
    v = cm.validate_records(df, cfg)
    name = out_name or slug
    out = REC / f'{name}.parquet'
    df.to_parquet(out, index=False)
    sha = cm.file_sha256(out)
    meta = {'slug': slug, 'adapter_version': adapter_version, 'built': datetime.datetime.now().isoformat(timespec='seconds'),
            'records': str(out), 'records_sha256': sha, 'rows': int(len(df)),
            'rows_by_side_concept': {f'{a}|{b}': int(n) for (a, b), n in df.groupby(['side', 'concept']).size().items()},
            'rows_by_wave_side': {f'{a}|{b}': int(n) for (a, b), n in df.groupby(['wave', 'side'], dropna=False).size().items()},
            'dropped': dropped, 'cpi': cpi_note, 'bands': {k: str(x) for k, x in band_info.items()},
            'validation': {'errors': v['errors'], 'warnings': v['warnings']}, 'sources': sources}
    meta.update(extra_meta)
    (REC / f'{name}_meta.json').write_text(json.dumps(meta, indent=1, default=str), encoding='utf-8')
    return out, meta


def pairs(df: pd.DataFrame, cfg: dict, concepts_r=None, concepts_p=None) -> pd.DataFrame:
    """Same-object pairs with the engine's rule: each rent record with the nearest price record of the object within
    pair_window_days (ties: lowest obs_id), then one rent per price record. Adds other-wave instrument availability."""
    win = int(cfg.get('pair_window_days') or 365)
    cr = concepts_r or cfg['rent_concepts_main']
    cp = concepts_p or cfg['price_concepts_main']
    R = df[(df.side == 'rent') & df.concept.isin(cr) & df.object_id.notna()].copy()
    P = df[(df.side == 'price') & df.concept.isin(cp) & df.object_id.notna()].copy()
    m = R[['obs_id', 'object_id', 'date', 'wave']].merge(P[['obs_id', 'object_id', 'date', 'wave', 'value_nominal']],
                                                          on='object_id', suffixes=('_r', '_p'))
    m['gap'] = (pd.to_datetime(m.date_p) - pd.to_datetime(m.date_r)).dt.days.abs()
    m = m[m.gap <= win].sort_values(['obs_id_r', 'gap', 'obs_id_p']).drop_duplicates('obs_id_r')
    m = m.sort_values(['obs_id_p', 'gap', 'obs_id_r']).drop_duplicates('obs_id_p')
    S = m.merge(R.drop(columns=['object_id', 'date', 'wave', 'side', 'concept']).rename(columns={'obs_id': 'obs_id_r', 'value_nominal': 'vr'}),
                on='obs_id_r', how='left').rename(columns={'value_nominal': 'vp'})
    # other-wave instruments: another price (rent) record of the object in a wave different from the pair's waves
    pw = P[['object_id', 'wave']].dropna().drop_duplicates()
    rw = R[['object_id', 'wave']].dropna().drop_duplicates()
    def other(src, keys):
        x = S[['obs_id_r', 'object_id', 'wave_r', 'wave_p']].merge(src, on='object_id')
        x = x[(x.wave != x.wave_r) & (x.wave != x.wave_p)]
        return S.obs_id_r.isin(x.obs_id_r)
    S['has_price_other_wave'] = other(pw, None).values
    S['has_rent_other_wave'] = other(rw, None).values
    S['lr'] = np.log(S.vr)
    S['lp'] = np.log(S.vp)
    # SPEC 3.7 trim on all pairs before any sample split, as in the engine
    S['trim_pct'] = cm.pct_trim_mask(S, ['lr', 'lp'], ['period', 'type']) if len(S) else np.array([], bool)
    return S


def within_ols(S: pd.DataFrame, cell: str, trim: bool = True, controls=()) -> dict:
    """Descriptive OLS of ln rent on ln price within cell x period (unweighted), after the SPEC 3.7 percentile trim within
    period x type computed on all pairs (column trim_pct from pairs()). Sanity check only, not a result."""
    z = S.copy()
    if trim and len(z):
        z = z[z.trim_pct] if 'trim_pct' in z else z[cm.pct_trim_mask(z, ['lr', 'lp'], ['period', 'type'])]
    z = z[z[cell].notna()] if cell in z else z.iloc[0:0]
    if controls:
        z = z[cm.control_sample_mask(z, list(controls))]   # the engine's drop rules for controls
    if len(z) < 30:
        return {'N': int(len(z)), 'slope': np.nan, 'cells': 0}
    g = (z[cell].astype(str) + '|' + z['period'].astype(str)).values
    keep = cm.drop_singletons(g)
    z = z[keep]; g = g[keep]
    gi, gu = pd.factorize(g)
    C = cm.control_matrix(z, list(controls)) if controls else np.zeros((len(z), 0))
    r = cm.fwl_residuals({'lr': z.lr.values, 'lp': z.lp.values}, C, gi, len(gu))
    b = cm.ols_slope(r['lr'], r['lp'])
    e = r['lr'] - b * r['lp']
    oi, ou = pd.factorize(z.object_id.astype(str))
    s = np.bincount(oi, r['lp'] * e, len(ou))
    se = float(np.sqrt((s ** 2).sum()) / (r['lp'] ** 2).sum())
    return {'N': int(len(z)), 'slope': round(b, 4), 'se_object_cluster': round(se, 4), 'cells': int(len(gu))}


def standard(S: pd.DataFrame) -> pd.Series:
    f = [c for c in ['flag_regulated', 'flag_social', 'flag_nonstandard_let'] if c in S]
    return ~S[f].fillna(False).astype(bool).any(axis=1)


def md_counts(df: pd.DataFrame, rows, cols=None, max_rows: int = 60) -> str:
    if cols:
        t = df.groupby(rows + [cols], dropna=False).size().unstack(cols, fill_value=0)
    else:
        t = df.groupby(rows, dropna=False).size().to_frame('n')
    t = t.reset_index()
    if len(t) > max_rows:
        t = t.head(max_rows)
    head = '| ' + ' | '.join(str(c) for c in t.columns) + ' |'
    sep = '|' + '---|' * len(t.columns)
    body = ['| ' + ' | '.join(f'{v:,}' if isinstance(v, (int, np.integer)) else str(v) for v in r) + ' |' for r in t.itertuples(index=False)]
    return '\n'.join([head, sep] + body)


def ledger_rows(name: str, query=None, cols=('period', 'level', 'comparison', 'controls', 'noise_correction', 'trim', 'estimator',
                                            'beta_f', 'beta_r', 'N')) -> str:
    f = H / 'results' / 'ledger' / f'{name}.csv'
    if not f.exists():
        return f'(no {f.name})'
    L = pd.read_csv(f)
    if query is not None:
        L = query(L)
    cols = [c for c in cols if c in L.columns]
    L = L[cols].head(12)
    out = ['| ' + ' | '.join(cols) + ' |', '|' + '---|' * len(cols)]
    for r in L.itertuples(index=False):
        out.append('| ' + ' | '.join((f'{v:.3f}' if isinstance(v, float) and not np.isnan(v) else str(v)).replace('|', '/')[:90] for v in r) + ' |')
    return '\n'.join(out)


def sources_sha(paths) -> dict:
    out = {}
    for p in paths:
        p = Path(p)
        out[str(p)] = {'bytes': p.stat().st_size, 'sha256': cm.file_sha256(p)}
    return out


# ----------------------------------------------------------------------------------------------------------------------
# RHFS 2024
# ----------------------------------------------------------------------------------------------------------------------
SLUG = 'us_rhfs2024'
VERSION = '1.1 (2026-11-14, SPEC 10.21, 10.22)'
SRC = Path('D:/Housing Data/us_census_rhfs/raw/rhfspuf2024.csv')
BANDS = {'RENTLT249_R': 200, 'RENT274_R': 262, 'RENT299_R': 287, 'RENT349_R': 325, 'RENT399_R': 375, 'RENT449_R': 425,
         'RENT499_R': 475, 'RENT549_R': 525, 'RENT599_R': 575, 'RENT649_R': 625, 'RENT699_R': 675, 'RENT749_R': 725,
         'RENT799_R': 775, 'RENT899_R': 850, 'RENT999_R': 950, 'RENT1099_R': 1050, 'RENT1249_R': 1175,
         'RENT1499_R': 1375, 'RENT1999_R': 1750, 'RENT2499_R': 2250, 'RENT2999_R': 2750, 'RENT3499_R': 3250,
         'RENT3999_R': 3750, 'RENT4499_R': 4250, 'RENT4999_R': 4750, 'RENT5000_R': 5500}


def build() -> Path:
    d = pd.read_csv(SRC)
    n0 = len(d)
    dropped = {}
    dropped['HOWMVAL = 7 (value from capitalised rent, mechanical)'] = int((d.HOWMVAL == 7).sum())
    d = d[d.HOWMVAL != 7].copy()
    B = d[list(BANDS)].clip(lower=0)
    nb = B.sum(axis=1)
    d['band_rent'] = (B * pd.Series(BANDS)).sum(axis=1) / nb.replace(0, np.nan)
    single = d.NUMUNITS_R == 1
    d['rent_m'] = np.where(single, d.RENT.where(d.RENT > 0), d.band_rent)
    d['value'] = np.where(single, d.MRKTVAL_R.where(d.MRKTVAL_R >= 25000), d.MRKTVALPU_R.where(d.MRKTVALPU_R >= 10000))
    dropped['rent missing (single unit RENT <= 0, or no units in rent bands)'] = int(d.rent_m.isna().sum())
    dropped['value missing or below floor (single unit MRKTVAL_R < 25,000; multi MRKTVALPU_R < 10,000)'] = int(pd.isna(d.value).sum())
    keep_r = d.rent_m.notna()
    keep_p = pd.notna(d.value)
    n = len(d)
    base = empty_records(n)
    base['dataset'] = SLUG
    base['object_id'] = 'RHFS:' + d.CONTROLPUF.astype(str).values
    base['object_level'] = 'survey_dwelling'
    base['date'] = pd.Timestamp('2024-01-01')
    base['period'] = '2024'
    base['currency'] = 'USD'
    base['type'] = np.where(single.values, 'house', 'flat')
    base['bedrooms'] = d.BROOMS.where(d.BROOMS >= 0).values
    base['new_build'] = pd.array([pd.NA] * n, dtype='boolean')
    base['flag_regulated'] = ((d.RCONTROL > 0)).values
    base['flag_social'] = ((d.RSUBSIDY == 1) | (d.LIHTCUNITS > 0)).values
    base['flag_nonstandard_let'] = False
    base['flag_renewal'] = pd.array([pd.NA] * n, dtype='boolean')
    base['geo_national'] = 'US'
    base['weight'] = d.WEIGHT.values
    base['cluster'] = base['object_id']
    base['wave'] = None
    # dataset-specific fields (prefix x_ where not a control)
    base['units_cat'] = d.NUMCAT_R.astype(str).values
    base['built_band'] = d.YRNEWBLG_R.where(d.YRNEWBLG_R > 0).astype('Int64').astype(str).replace('<NA>', None).values
    for c in ['IELEC', 'IGAS', 'IWATER', 'MNGMNT', 'OWNENT']:
        base[c.lower()] = d[c].astype(str).values
    for k in range(4):
        mix = (d[f'BED{k}_R'].clip(lower=0) / d.NUMUNITS_R.clip(lower=1)).where(d[f'BED{k}_R'] >= 0)
        one = (d.BROOMS.clip(upper=3) == k).astype(float).where(d.BROOMS >= 0)   # single unit: BEDk_R is -8, use BROOMS
        base[f'bed_mix_{k}'] = np.where(single, one, mix)
    base['x_multi_property'] = (~single).values   # SPEC 10.22: band-midpoint multi-unit rents, not in main rows
    base['x_numunits'] = d.NUMUNITS_R.values
    base['x_rent_source'] = np.where(single.values, 'RENT x 12 (single unit, rounded)', 'mean of RENTxxx_R band midpoints x 12 (multi-unit)')
    base['x_howmval'] = d.HOWMVAL.values
    base['x_purchase_price_pu'] = np.where(single.values, d.PURPRICE_R, d.PURPRICE_R / d.NUMUNITS_R.clip(lower=1))
    base['x_purchase_price_pu'] = pd.Series(base['x_purchase_price_pu']).where(lambda s: s > 0).values
    base['x_year_acquired_band'] = d.YRPROPACQ_R.values
    base['x_totcoll_annual'] = d.TOTCOLL.where(d.TOTCOLL > 0).values
    base['x_rcontrol'] = d.RCONTROL.values; base['x_rsubsidy'] = d.RSUBSIDY.values; base['x_lihtcunits'] = d.LIHTCUNITS.values
    R = base[keep_r.values].copy()
    R['side'] = 'rent'; R['concept'] = 'landlord_reported'; R['value_nominal'] = 12 * d.rent_m[keep_r].values
    R['obs_id'] = R.object_id + ':R'
    P = base[keep_p.values].copy()
    P['side'] = 'price'; P['concept'] = 'self_report'; P['value_nominal'] = d.value[keep_p].astype(float).values
    P['obs_id'] = P.object_id + ':P'
    for c in ['flag_regulated', 'flag_social', 'flag_nonstandard_let']:
        P[c] = False   # flags describe the letting; price records carry none
    df = pd.concat([R, P], ignore_index=True)
    out, meta = finish(df, SLUG, 'USA', VERSION, sources_sha([SRC]), dropped,
                       {'raw_rows': n0, 'note': 'one cross-section; no geography; value of whole property (single) or per unit (multi)'})
    print('wrote', out, meta['rows'], meta['rows_by_side_concept'])
    report(pd.read_parquet(out), meta)
    return out


def report(df: pd.DataFrame, meta: dict):
    cfg = cm.load_config(SLUG)
    S = pairs(df, cfg)
    std = standard(S) & ~S.x_multi_property.fillna(False).astype(bool)
    res = {k: within_ols(S[m], 'geo_national') for k, m in
           [('main: standard lets, single-unit', std), ('multi-unit band rents (x_multi_property), standard', standard(S) & S.x_multi_property.astype(bool)),
            ('flagged (rent control / subsidy / LIHTC), all sizes', ~standard(S)),
            ('all pairs', pd.Series(True, index=S.index))]}
    resc = within_ols(S[std & (S.type == 'house')], 'geo_national', controls=['units_cat', 'bed_mix_0', 'bed_mix_1', 'bed_mix_2', 'bed_mix_3'])
    led = ledger_rows('us_rhfs2024', lambda L: L[L.estimator.astype(str).str.contains('OLS', na=False)])
    txt = f"""# Adapter report: us_rhfs2024 (14 November 2026, adapter {VERSION})

Adapter `std/adapters/us_rhfs2024.py`, config `std/configs/us_rhfs2024.json`. Records `{meta['records']}` ({meta['rows']:,} rows, sha256 {meta['records_sha256'][:12]}...), meta `us_rhfs2024_meta.json`.
Validated with `std/common.py` `validate_records`: errors {meta['validation']['errors'] or 'none'}. Warnings: {'; '.join(meta['validation']['warnings'])}.

## Source
- `{SRC}` (sha256 {list(meta['sources'].values())[0]['sha256'][:16]}..., {list(meta['sources'].values())[0]['bytes']:,} bytes), 4,425 properties, 410 columns. Census/HUD public-use file; aggregates only leave the machine.

## Harmonisation
- Object: the rental property (`CONTROLPUF`), `object_level` survey_dwelling. One rent and one price record per property, same date (1 January 2024, period `2024`); `wave` null (one cross-section).
- Rent: concept `landlord_reported`. Single-unit properties: 12 x RENT (monthly, rounded by Census). Multi-unit properties: 12 x the mean rent per unit from the counts of units in the RENTxxx_R bands at band midpoints (below USD 250 -> 200, open top band USD 5,000+ -> 5,500), the rule of the audited scripts. Field `x_rent_source` says which.
- Price: concept `self_report` (owner-reported market value): MRKTVAL_R for single-unit properties (floor USD 25,000), MRKTVALPU_R (value per unit) for multi-unit properties (floor USD 10,000). HOWMVAL = 7 (value obtained by capitalising rent) dropped.
- SPEC 10.22 (v1.1): multi-unit properties (band-midpoint rents) carry `x_multi_property` = True and are excluded from main rows; main rows = single-unit standard lets.
- Type: single-unit -> `house` (a single condominium unit is possible; the PUF does not separate them), 2+ units -> `flat`.
- Flags (on rent records): `flag_regulated` = RCONTROL > 0 (rent control or stabilisation in some units); `flag_social` = RSUBSIDY = 1 or LIHTCUNITS > 0. Main rows drop both (SPEC 3.6); flagged rows are separate.
- Controls: C1 = `units_cat` (NUMCAT_R) and the bedroom mix `bed_mix_0`..`bed_mix_3` (share of units with 0, 1, 2, 3+ bedrooms, BEDk_R / NUMUNITS_R; for a single unit a 0/1 indicator); `bedrooms` (BROOMS) is carried for single-unit properties but is not a control because it is missing for every multi-unit property. C2 adds `built_band` (YRNEWBLG_R), utilities included (`ielec`, `igas`, `iwater`), management (`mngmnt`) and owner entity (`ownent`).
- Weight: WEIGHT. The 101 replicate weights are the official variance method and are not carried. Cluster: the property (no PSU or geography in the PUF).
- Kept for later use, not used by the engine: `x_purchase_price_pu` (owner-reported purchase price, per unit), `x_year_acquired_band`, `x_totcoll_annual` (rent collected in 2023), `x_rcontrol`, `x_rsubsidy`, `x_lihtcunits`, `x_howmval`, `x_numunits`.
- value_real: deflated by `std/cpi/USA.csv` (2024).

## Rows
{md_counts(df, ['side', 'concept', 'type'])}

Dropped: {json.dumps(meta['dropped'], indent=None)}

## Same-object pairs and instruments
- Same-property pairs (rent and value of the same property): {len(S):,}; standard lets {int(std.sum()):,}; flagged {int((~std).sum()):,}.
- Other-wave instruments: none (one cross-section). Repeat letting: none. The purchase price (an earlier owner-reported transaction of the same property, {int(pd.notna(df.loc[df.side=='price','x_purchase_price_pu']).sum()):,} price records carry it) is kept as `x_purchase_price_pu`; it is named in the config as `price_recalled_field` for robustness rows only (SPEC 10.21).
- E1 (B1 cells) impossible: no geography. All comparisons are national x 2024.

## Sanity check (descriptive OLS of ln rent on ln value within national x 2024, 1/99 percentile trim within period x type; not a result)
| sample | N | slope | SE (property-clustered) |
|---|---|---|---|
""" + '\n'.join(f"| {k} | {v['N']:,} | {v['slope']} | {v.get('se_object_cluster', '')} |" for k, v in res.items()) + f"""
| main, single-unit, + C1 (bedroom mix) | {resc['N']:,} | {resc['slope']} | {resc.get('se_object_cluster', '')} |

## Comparison with results/ledger/us_rhfs2024.csv (OLS rows)
{led}

The ledger's main rows use the same band rule and floors, the percentile trim within size class and survey weights in some rows; the engine and this sanity slope are unweighted and trim within period x type (house = single unit, flat = 2+ units), so 2-4 and 5+ unit properties are pooled in `flat`. Differences of a few hundredths are expected from that.

## Problems
- No geography at all; the comparison set is the nation. Values are rounded and top/bottom coded (MRKTVAL_R 73 distinct values); RENT takes 44 distinct values.
- Multi-unit rent is a band-midpoint average across units, not a dwelling rent; value is per unit. The pair is per-unit average, not one dwelling.
- 1,420 properties have no positive market value (HOWMVAL = -9 for 1,203).

## Decisions applied (SPEC 10.21, 10.22)
- Multi-unit band-midpoint rents: `x_multi_property`, excluded from main rows.
- Purchase price: config `instruments.price_recalled_field` = `x_purchase_price_pu` (acquisition year band `x_year_acquired_band`), robustness rows only; indexing to the survey date (10.18) is for the engine.
"""
    (Path(__file__).resolve().parent / f'{SLUG}_REPORT.md').write_text(txt, encoding='utf-8')
    print(json.dumps(res, indent=1)); print(resc)


if __name__ == '__main__':
    build()
