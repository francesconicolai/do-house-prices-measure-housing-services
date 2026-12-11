# Adapter: English Housing Survey EUL (SPEC v1 sections 2, 9, 10). Tier 2, survey_dwelling.
#
# Part A, EHS 2007-08 stock data (UKDS SN 6612) with the market value survey mvs07_08:
#   rent  = 52 x rentwkx (weekly rent payable incl. housing benefit, tenant report), concept tenant_reported; reported values
#           only (rentflg 'raw rent/HB data used'); private and social renters;
#   price = valout (VOA surveyor market value), concept surveyor_valuation, for every valued dwelling (renters and owners);
#           labelled 'as at 1/10/04' but tracks the 2007-09 fieldwork (wiki Document_Consistency, 2026-11-13), so it is dated
#           at the interview month like the rent.
#   flag_social = rented from LA or RSL; flag_regulated = private renter resident 19+ years (pre-1989 Rent Act tenancy proxy,
#   the ledger's market filter).
# Part B, owner self-reported values 2011-14 (owner-side records only, no rent): owner.dta PrptVal2 ("householder's view on
#   property value") from the stock releases 2011-12 (SN 7511) and 2012-13 (SN 7802) and the household release 2013-14
#   (SN 7801). The releases overlap (paired samples): 2,046 owner interviews are in both stock files and 1,837 in the 2012-13
#   stock and 2013-14 household files, always with the same value, so each interview (aacode) is kept once. Values are
#   capped at GBP 1,000,000 in the EUL: x_value_capped marks the cap (registry, Document_Consistency).
# Run from the project root: py std/adapters/gb_ehs.py
from __future__ import annotations
import glob, json, sys, warnings
from pathlib import Path
import numpy as np
import pandas as pd
warnings.filterwarnings('ignore')
sys.path.insert(0, str(Path(__file__).resolve().parent))
from us_rhfs2024 import cm, empty_records, finish, pairs, within_ols, standard, md_counts, ledger_rows, sources_sha  # noqa: E402

SLUG = 'gb_ehs'
VERSION = '1.1 (2026-11-14, SPEC 10.21)'
RAW = Path('D:/Housing Data/uk_ukds/raw')
S0708 = next((RAW / 'ehs_stock').glob('6612*/extracted_stata'))
OWNER_RELEASES = [('s1112', 'ehs_stock/7511*', 'aagph1112'), ('s1213', 'ehs_stock/7802*', 'aagph1213'), ('h1314', 'ehs_household/7801*', 'aagfh13')]
CAP = 1_000_000


def norm(s):
    return ' '.join(str(s).split()).lower()


def region_map():
    U = pd.read_parquet(Path(cm.STD) / 'geo' / 'gb_ehs_units.parquet')
    r = U[U.level == 'region']
    return {norm(n): c for n, c in zip(r.unit_name, r.unit_code)}


def part_a(gmap, used):
    f = {p.stem: p for p in S0708.rglob('*.dta')}
    used += [f[k] for k in ['mvs07_08', 'general_07_08', 'physical_07_08', 'interview_07_08_rev_sep_2015_1']]
    mv = pd.read_stata(f['mvs07_08'], convert_categoricals=True)[['aacode', 'valout', 'valwith', 'ctb', 'ctbtype', 'tpropval']]
    ge = pd.read_stata(f['general_07_08'], convert_categoricals=True)[['aacode', 'aagph78', 'gorehs', 'rumorph', 'imd1007', 'fyear', 'fmonth']]
    ph = pd.read_stata(f['physical_07_08'], convert_categoricals=True)[['aacode', 'dwtype8x', 'dwage6x', 'floorx', 'storeyx', 'parking', 'dblglaz4',
                                                                        'neivisx', 'arnatx', 'dhomesy', 'lvanyx', 'EPceeb05e', 'cststdcx']]
    iv = pd.read_stata(f['interview_07_08_rev_sep_2015_1'], convert_categoricals=False)[['aacode', 'rentwkx', 'NBedsX', 'lenres', 'amthbenx']]
    ivl = pd.read_stata(f['interview_07_08_rev_sep_2015_1'], convert_categoricals=True)[['aacode', 'tenex', 'rentflg']]
    d = mv.merge(ge, on='aacode', how='left').merge(ph, on='aacode', how='left').merge(iv, on='aacode', how='left').merge(ivl, on='aacode', how='left')
    dropped = {}
    t = d.tenex.astype(str)
    d['ten'] = np.select([t.str.contains('privately'), t.str.contains('LA|RSL'), t.str.contains('own')], ['private', 'social', 'owner'], 'none')
    n = len(d)
    b = empty_records(n)
    b['dataset'] = SLUG
    b['object_id'] = ('EHS0708:' + d.aacode.astype(str)).values
    b['object_level'] = 'survey_dwelling'
    yr = pd.to_numeric(d.fyear, errors='coerce'); mo = pd.to_numeric(d.fmonth, errors='coerce')
    ok = yr.between(2006, 2010) & mo.between(1, 12)
    b['date'] = pd.to_datetime(dict(year=yr.where(ok, 2008).astype(int), month=mo.where(ok, 1).astype(int), day=1)).values
    b['period'] = cm.period_from_date(pd.Series(b['date'])).values
    b['currency'] = 'GBP'
    dt = d.dwtype8x.astype(str)
    b['type'] = np.where(dt.str.contains('flat'), 'flat', np.where(d.dwtype8x.notna(), 'house', None))
    b['floor_area_m2'] = pd.to_numeric(d.floorx, errors='coerce').where(lambda s: s > 0).values
    b['bedrooms'] = pd.to_numeric(d.NBedsX, errors='coerce').where(lambda s: s > 0).clip(upper=5).values
    b['new_build'] = pd.array([pd.NA] * n, dtype='boolean'); b['flag_renewal'] = pd.array([pd.NA] * n, dtype='boolean')
    b['flag_social'] = (d.ten == 'social').values
    b['flag_regulated'] = ((d.ten == 'private') & (pd.to_numeric(d.lenres, errors='coerce') >= 19)).values
    b['flag_nonstandard_let'] = False
    b['geo_region'] = d.gorehs.map(lambda s: gmap.get(norm(s))).values
    b['geo_national'] = 'E92000001'
    b['geo_region_locband'] = (pd.Series(b['geo_region']).astype(str) + '|' + d.tpropval.astype(str).values).where(d.tpropval.notna().values & pd.Series(b['geo_region']).notna().values, None).values
    b['weight'] = pd.to_numeric(d.aagph78, errors='coerce').where(lambda s: s > 0).fillna(1.0).values
    b['wave'] = '2007-08'
    b['cluster'] = b['object_id']
    b['dwtype8'] = dt.where(d.dwtype8x.notna(), None).values
    for c in ['dwage6x', 'storeyx', 'parking', 'dblglaz4', 'neivisx', 'arnatx', 'rumorph', 'imd1007', 'dhomesy', 'lvanyx', 'EPceeb05e']:
        b[c] = d[c].astype(str).where(d[c].notna(), None).values
    b['ln_repair_cost'] = np.log1p(pd.to_numeric(d.cststdcx, errors='coerce').clip(lower=0)).values
    b['x_tenure'] = d.ten.values
    b['x_ctb'] = d.ctb.astype(str).values; b['x_ctbtype'] = d.ctbtype.astype(str).values
    b['x_tpropval'] = d.tpropval.astype(str).values
    b['x_valwith'] = pd.to_numeric(d.valwith, errors='coerce').values
    b['x_lenres'] = pd.to_numeric(d.lenres, errors='coerce').values
    b['x_housing_benefit'] = (pd.to_numeric(d.amthbenx, errors='coerce').fillna(0) > 0).values
    b['x_value_label'] = 'valout labelled market value as at 1/10/04; dated at fieldwork (wiki Document_Consistency)'
    b['x_value_capped'] = False
    b['x_release'] = 'SN6612'
    dropped['2007-08: valued dwellings with no interview record'] = int(d.tenex.isna().sum())
    # rent records
    rw = pd.to_numeric(d.rentwkx, errors='coerce')
    renter = d.ten.isin(['private', 'social'])
    raw_rent = d.rentflg.astype(str).str.startswith('raw')
    kr = renter & (rw > 0) & raw_rent
    dropped['2007-08 renters: rent missing or zero'] = int((renter & ~(rw > 0)).sum())
    dropped['2007-08 renters: rent imputed or overwritten (rentflg not raw)'] = int((renter & (rw > 0) & ~raw_rent).sum())
    R = b[kr.values].copy()
    R['side'] = 'rent'; R['concept'] = 'tenant_reported'; R['value_nominal'] = 52 * rw[kr].values
    R['obs_id'] = 'R0708_' + d.aacode[kr].astype(str).values
    # price records (all valued dwellings with value >= 20,000)
    v = pd.to_numeric(d.valout, errors='coerce')
    kp = v >= 20000
    dropped['2007-08: valout below GBP 20,000 or missing'] = int((~kp).sum())
    P = b[kp.values].copy()
    P['side'] = 'price'; P['concept'] = 'surveyor_valuation'; P['value_nominal'] = v[kp].values
    P['obs_id'] = 'P0708_' + d.aacode[kp].astype(str).values
    for c in ['flag_social', 'flag_regulated']: P[c] = False
    return pd.concat([R, P], ignore_index=True), dropped, {'date_imputed_0708': int((~ok).sum())}


def part_b(gmap, used):
    parts = []
    info = {}
    for tag, sn, wcol in OWNER_RELEASES:
        root = glob.glob(str(RAW / sn))[0]
        fs = {Path(p).stem.lower(): p for p in glob.glob(root + '/**/*.dta', recursive=True)}
        gk = [k for k in fs if k.startswith('general')][0]
        used += [fs['owner'], fs[gk]]
        o = pd.read_stata(fs['owner'], convert_categoricals=False)[['aacode', 'PrptVal1', 'PrptVal2', 'Valued']]
        g = pd.read_stata(fs[gk], convert_categoricals=False)
        gl = pd.read_stata(fs[gk], convert_categoricals=True, columns=[c for c in g.columns if c.lower() == 'gorehs'])
        g['region_label'] = gl.iloc[:, 0].astype(str).values
        cy = [c for c in g.columns if c.lower() == 'fyear']; cm_ = [c for c in g.columns if c.lower() == 'fmonth']; cq = [c for c in g.columns if c.lower() == 'fqtr']
        g['yr'] = pd.to_numeric(g[cy[0]], errors='coerce') if cy else np.nan
        g['mo'] = pd.to_numeric(g[cm_[0]], errors='coerce') if cm_ else (pd.to_numeric(g[cq[0]], errors='coerce') * 3 - 2 if cq else np.nan)
        g['w'] = pd.to_numeric(g[wcol], errors='coerce') if wcol in g else np.nan
        x = o.merge(g[['aacode', 'region_label', 'yr', 'mo', 'w']], on='aacode', how='left')
        x['release'] = tag
        parts.append(x)
        info[tag] = {'owner_rows': int(len(o)), 'value_positive': int((pd.to_numeric(o.PrptVal2, errors='coerce') > 0).sum())}
    X = pd.concat(parts, ignore_index=True)
    X['PrptVal2'] = pd.to_numeric(X.PrptVal2, errors='coerce'); X['PrptVal1'] = pd.to_numeric(X.PrptVal1, errors='coerce')
    X = X[X.PrptVal2 > 0]
    # same interview in two releases: identical value (checked); keep one record per aacode, taking date/weight where known
    X['has_date'] = X.yr.notna()
    conflicts = int(X.groupby('aacode').PrptVal2.nunique().gt(1).sum())
    X = X.sort_values(['aacode', 'has_date', 'release'], ascending=[True, False, True])
    dup = int(X.duplicated('aacode').sum())
    X = X.drop_duplicates('aacode').reset_index(drop=True)
    info['duplicate_interviews_across_releases_dropped'] = dup
    info['aacodes_with_conflicting_values'] = conflicts
    n = len(X)
    b = empty_records(n)
    b['dataset'] = SLUG
    b['object_id'] = ('EHS1014:' + X.aacode.astype(str)).values
    b['object_level'] = 'survey_dwelling'
    pref_year = X.aacode.str[0].map({'J': 2011, 'K': 2012, 'L': 2013})
    yr = X.yr.where(X.yr.between(2009, 2015), pref_year + 1)   # fallback: second calendar year of the fieldwork year (prefix)
    mo = X.mo.where(X.mo.between(1, 12), 1)
    b['date'] = pd.to_datetime(dict(year=yr.astype(int), month=mo.astype(int), day=1)).values
    b['period'] = cm.period_from_date(pd.Series(b['date'])).values
    b['currency'] = 'GBP'
    b['type'] = None
    b['new_build'] = pd.array([pd.NA] * n, dtype='boolean'); b['flag_renewal'] = pd.array([pd.NA] * n, dtype='boolean')
    for c in ['flag_social', 'flag_regulated', 'flag_nonstandard_let']: b[c] = False
    b['geo_region'] = X.region_label.map(lambda s: gmap.get(norm(s))).values
    b['geo_national'] = 'E92000001'
    b['weight'] = X.w.where(X.w > 0).fillna(1.0).values
    b['wave'] = X.aacode.str[0].map({'J': '2011-12', 'K': '2012-13', 'L': '2013-14'}).fillna('2011-14').values
    b['cluster'] = b['object_id']
    b['x_tenure'] = 'owner'
    b['x_release'] = X.release.map({'s1112': 'SN7511', 's1213': 'SN7802', 'h1314': 'SN7801'}).values
    b['x_value_capped'] = (X.PrptVal2 >= CAP).values
    b['x_prptval1_professional'] = X.PrptVal1.where(X.PrptVal1 > 0).values
    b['x_date_imputed'] = (~X.yr.between(2009, 2015)).values
    b['x_value_label'] = "PrptVal2 householder's view on property value (EUL cap GBP 1,000,000)"
    b['side'] = 'price'; b['concept'] = 'self_report'; b['value_nominal'] = X.PrptVal2.values
    b['obs_id'] = 'P1014_' + X.aacode.astype(str).values
    info['date_imputed_from_prefix'] = int(b['x_date_imputed'].sum())
    info['at_cap'] = int(b['x_value_capped'].sum())
    return b, info


def build() -> Path:
    gmap = region_map()
    used = []
    A, dropped, ia = part_a(gmap, used)
    B, ib = part_b(gmap, used)
    df = pd.concat([A, B], ignore_index=True)
    out, meta = finish(df, SLUG, 'GBR', VERSION, sources_sha(sorted(set(str(u) for u in used))), dropped,
                       {'part_a_info': ia, 'part_b_info': ib,
                        'note': 'A: 2007-08 tenant rents x surveyor values (+ owner-occupied surveyor values); B: owner self-reported values 2011-14, price only'})
    print('wrote', out, meta['rows'], meta['rows_by_side_concept'])
    report(pd.read_parquet(out), meta)
    return out


def report(df, meta):
    cfg = cm.load_config(SLUG)
    S = pairs(df, cfg)
    std = standard(S)
    reg = S.flag_regulated.fillna(False).astype(bool); soc = S.flag_social.fillna(False).astype(bool)
    res = [('private standard lets, within region x quarter', within_ols(S[std], 'geo_region')),
           ('private standard lets, within region x locality price band x quarter', within_ols(S[std], 'geo_region_locband')),
           ('private standard lets, houses, within region x quarter', within_ols(S[std & (S.type == 'house')], 'geo_region')),
           ('private standard lets, flats, within region x quarter', within_ols(S[std & (S.type == 'flat')], 'geo_region')),
           ('private standard lets, within region x quarter, + C1 (log floor area, bedrooms)', within_ols(S[std], 'geo_region', controls=cfg['controls']['C1'])),
           ('private standard lets, within region x quarter, + C2', within_ols(S[std], 'geo_region', controls=cfg['controls']['C2'])),
           ('private, resident 19+ years (flag_regulated)', within_ols(S[reg], 'geo_region')),
           ('social renters (flag_social)', within_ols(S[soc], 'geo_region'))]
    led = ledger_rows('gb_ehs0708_mvs_rented', lambda L: L[L.noise_correction.eq('none') & L.comparison.astype(str).str.contains('private|market proxy') & ~L.comparison.astype(str).str.contains('MECHANISM')])
    B = df[df.concept == 'self_report']
    txt = f"""# Adapter report: gb_ehs (14 November 2026, adapter {VERSION})

Adapter `std/adapters/gb_ehs.py`, config `std/configs/gb_ehs.json`. Records `{meta['records']}` ({meta['rows']:,} rows, sha256 {meta['records_sha256'][:12]}...), meta `gb_ehs_meta.json`.
Validated with `std/common.py` `validate_records`: errors {meta['validation']['errors'] or 'none'}. Warnings: {'; '.join(meta['validation']['warnings'])}.

## Sources (UKDS End User Licence; aggregates only)
- SN 6612 EHS 2007-08 stock: `mvs07_08`, `general_07_08`, `physical_07_08`, `interview_07_08_rev_sep_2015_1` (`{S0708}`).
- SN 7511 (stock 2011-12), SN 7802 (stock 2012-13), SN 7801 (household 2013-14): `interview/owner.dta` and the general file of each.
- Bytes and SHA-256 of every file read are in the meta file.

## Harmonisation
Part A, 2007-08 (same-dwelling pairs):
- Object: the dwelling (`aacode`), `wave` 2007-08. Date: fieldwork year and month (fyear, fmonth) for both sides.
- Rent: concept `tenant_reported`, 52 x rentwkx (weekly rent payable including housing benefit). Only reported rents (rentflg "raw rent/HB data used"); imputed or overwritten rents dropped. Private and social renters.
- Price: concept `surveyor_valuation`, valout (VOA surveyor), at least GBP 20,000, for every valued dwelling (owners too, price-only). The file labels it "market value as at 1/10/04"; following the 2026-11-13 entry in wiki Document_Consistency (values track the 2008 price fall in fieldwork order), it is dated at the fieldwork month. `x_valwith` (value after repairs, same valuer) kept.
- Flags: `flag_social` = rented from LA or RSL; `flag_regulated` = private renter resident 19 years or more (pre-1989 Rent Act proxy, the ledger's market filter). Main rows = private renters resident under 19 years with a reported rent.
- Type: dwtype8x flats (converted, purpose-built low or high rise) -> `flat`, else `house`; `dwtype8` keeps the 8 classes.
- Controls: C1 = `floor_area_m2` (floorx), `bedrooms` (NBedsX); C2 adds `dwtype8`, `dwage6x`, `storeyx`, `parking`, `dblglaz4`, `neivisx`, `arnatx`, `rumorph`, `imd1007`, `dhomesy`, `lvanyx`, `EPceeb05e`, `ln_repair_cost` (the ledger's C2 list).
- Geography: `geo_region` (9 GORs, ONS codes), `geo_national` (England). `geo_region_locband` = region x the surveyor's locality price band (tpropval; non-geographic, as in the ledger's "finer location" rows).
- Council-tax band (`x_ctb`, VOA 1991 band A-H) is named in the config as `instruments.price_band_field` (SPEC 10.21, robustness rows only).
- Weight: aagph78. Cluster: the dwelling.

Part B, owner self-reported values 2011-14 (price-only records):
- Concept `self_report` (PrptVal2, householder's view on property value), owners only, no rent, so no same-dwelling pairs. Releases overlap: {json.dumps(meta['part_b_info'])}. Each interview (aacode) kept once (values identical across releases in every overlap; conflicting values: {meta['part_b_info'].get('aacodes_with_conflicting_values')}).
- GBP 1,000,000 cap recorded as `x_value_capped` ({meta['part_b_info'].get('at_cap')} records at the cap). The professional valuation PrptVal1 ("property valued at", valued in the last 12 months) is kept as `x_prptval1_professional`.
- Wave from the aacode prefix, checked against the fieldwork dates in the general files (J = April 2011-March 2012, K = 2012-13, L = 2013-14 fieldwork; the 2011-12 stock release pairs J and K, the 2012-13 stock release K and L, the 2013-14 household release is L); date from the general file's fieldwork year/month where present, else the prefix (`x_date_imputed`).
- type null (no physical survey link for the household release); weight from the release's general file.

value_real: `std/cpi/GBR.csv`. Bands from `std/geo`: B4 region, B5 England.

## Rows
{md_counts(df, ['wave', 'side', 'concept'])}

Part A rent records by tenure and type:
{md_counts(df[df.side=='rent'], ['x_tenure', 'type'])}

Dropped: {json.dumps(meta['dropped'], indent=None)}

## Same-object pairs and instruments
- 2007-08 same-dwelling pairs (tenant rent and surveyor value): {len(S):,}; standard (private, under 19 years) {int(std.sum()):,}; regulated proxy {int(reg.sum()):,}; social {int(soc.sum()):,}.
- Other-wave instruments: none (one valuation and one rent per dwelling; no dwelling link across EHS releases in the EUL). Part B has no rents and no repeat value of the same dwelling (the overlapping releases repeat the same interview, not a new report).

## Sanity check (descriptive OLS of ln rent on ln surveyor value, unweighted, 1/99 percentile trim within period x type on all pairs; not a result)
| sample and cell | N | slope | SE (dwelling-clustered) | cells |
|---|---|---|---|---|
""" + '\n'.join(f"| {k} | {v['N']:,} | {v['slope']} | {v.get('se_object_cluster', '')} | {v.get('cells', '')} |" for k, v in res) + f"""

## Comparison with results/ledger/gb_ehs0708_mvs_rented.csv (OLS rows)
{led}

The ledger's main private-rent sample also requires a non-imputed rent and residence under 19 years, trims within the analysis sample, and uses region x quarter (C0) or region x type x bedrooms (C1, C2) cells; its 'within region x quarter' rows are additive region and quarter effects. The sanity rows use interacted region x quarter cells with the controls as regressors, so C1/C2 differ from the ledger's cell definition (region x type8 x bedrooms).

## Problems
- Valuation date label (1/10/04) vs fieldwork 2007-09: treated as current at fieldwork on the wiki's inference; not settled from the EHCS technical report.
- Housing benefit is included in rentwkx; social rents are administered (flagged, separate rows).
- Part B values are capped at GBP 1m and heaped (multiples of 10,000: 0.73).
- No PSU or strata in the EUL; region is the finest geography (E1 at B1 impossible).

## Decisions
- Applied (SPEC 10.21): council-tax band = `price_band_field` (robustness only; exclusion caveat: the tenant pays council tax by band). Cluster = dwelling with region SEs alongside (10.20).
- Open: part B 2011-14 owner values enter only as price-only records; the EHS household releases 2008-09 to 2012-13 not held might add more owner years (registry download item).
"""
    (Path(__file__).resolve().parent / f'{SLUG}_REPORT.md').write_text(txt, encoding='utf-8')
    for k, v in res: print(k, v)


if __name__ == '__main__':
    build()
