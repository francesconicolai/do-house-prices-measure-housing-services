# Adapter: England Market Value Survey 2024 (UKDS SN 9593) x EHS 2022-24 paired stock sample (SN 9441). SPEC v1, Tier 2.
#
# Object: the dwelling (serialanon). Rent = 52 x rentwkx (tenant-reported weekly rent payable incl. housing benefit, at the
#   2022-23 or 2023-24 interview), concept tenant_reported. Price = valout (VOA surveyor market value at 1 July 2024),
#   concept surveyor_valuation, for every valued dwelling (owner-occupied dwellings are price-only records).
# Flags: flag_social = rented from a local authority or housing association; flag_nonstandard_let = private renter with a
#   non-market rent (market_rent = 'private rented - non-market rents').
# Dates: the EUL carries no interview date, so rent records are dated 1 January 2023 (middle of the April 2022 - March 2024
#   fieldwork, period 2023); the valuation date is fixed (2024-07-01). The config's pair window is therefore 730 days
#   (SPEC 3.3 robustness window), so every rent pairs with the dwelling's valuation.
# Loader follows intl/gb_surveys/gb_mvs2024_v2.py (unchanged).
# Run from the project root: py std/adapters/gb_mvs2024.py
from __future__ import annotations
import json, sys, warnings
from pathlib import Path
import numpy as np
import pandas as pd
warnings.filterwarnings('ignore')
sys.path.insert(0, str(Path(__file__).resolve().parent))
from us_rhfs2024 import cm, empty_records, finish, pairs, within_ols, standard, md_counts, ledger_rows, sources_sha  # noqa: E402

SLUG = 'gb_mvs2024'
VERSION = '1.0 (2026-11-14)'
U = Path('D:/Housing Data/uk_ukds/raw')
S = U / 'SN9441/extracted/UKDA-9441-stata/stata/stata13'
MV = U / 'SN9593/extracted/UKDA-9593-stata/stata/stata13/mvs_2024_for_archive_17-7-26_1.dta'


def norm(s):
    return ' '.join(str(s).split()).lower()


def build() -> Path:
    Ug = pd.read_parquet(Path(cm.STD) / 'geo' / 'gb_mvs2024_units.parquet')
    r = Ug[Ug.level == 'region']; gmap = {norm(n): c for n, c in zip(r.unit_name, r.unit_code)}
    mv = pd.read_stata(MV)
    ge = pd.read_stata(S / 'general22_plus_23_eul.dta', convert_categoricals=True)[['serialanon', 'aagph2223', 'gorehs']]
    iv = pd.read_stata(S / 'interview_22_plus_23_eul.dta', columns=['serialanon', 'rentwkx', 'nbedsx'], convert_categoricals=False)
    ivl = pd.read_stata(S / 'interview_22_plus_23_eul.dta', columns=['serialanon', 'tenex', 'market_rent', 'lenresb', 'freeLeas'], convert_categoricals=True)
    PHC = ['serialanon', 'dwtype8x', 'dwage6x', 'floorx', 'storeyx', 'parking', 'dblglaz4', 'neivisx', 'dampalf', 'dhomesy', 'lvanyx', 'EPceeb12e', 'cststdcx']
    ph = pd.read_stata(S / 'physical_22_plus_23_eul.dta', columns=PHC, convert_categoricals=True)
    d = mv.merge(ge, on='serialanon', how='left').merge(iv, on='serialanon', how='left').merge(ivl, on='serialanon', how='left').merge(ph, on='serialanon', how='left')
    dropped = {}
    t = d.tenex.astype(str)
    d['ten'] = np.select([t.str.contains('privately'), t.str.contains('housing association|local authority'), t.str.contains('own')],
                         ['private', 'social', 'owner'], 'none')
    n = len(d)
    b = empty_records(n)
    b['dataset'] = SLUG
    b['object_id'] = ('MVS24:' + d.serialanon.astype(str)).values
    b['object_level'] = 'survey_dwelling'
    b['currency'] = 'GBP'
    dt = d.dwtype8x.astype(str)
    b['type'] = np.where(dt.str.contains('flat'), 'flat', np.where(d.dwtype8x.notna(), 'house', None))
    b['floor_area_m2'] = pd.to_numeric(d.floorx, errors='coerce').where(lambda s: s > 0).values
    b['bedrooms'] = pd.to_numeric(d.nbedsx, errors='coerce').where(lambda s: s > 0).clip(upper=5).values
    b['new_build'] = pd.array([pd.NA] * n, dtype='boolean'); b['flag_renewal'] = pd.array([pd.NA] * n, dtype='boolean')
    b['flag_social'] = (d.ten == 'social').values
    b['flag_regulated'] = False
    b['flag_nonstandard_let'] = d.market_rent.astype(str).eq('private rented - non-market rents').values
    b['geo_region'] = d.gorehs.map(lambda s: gmap.get(norm(s))).values
    b['geo_national'] = 'E92000001'
    b['weight'] = pd.to_numeric(d.aagph2223, errors='coerce').where(lambda s: s > 0).fillna(1.0).values
    b['wave'] = '2022-24'
    b['cluster'] = b['object_id']
    b['dwtype8'] = dt.where(d.dwtype8x.notna(), None).values
    for c in ['dwage6x', 'storeyx', 'parking', 'dblglaz4', 'neivisx', 'dampalf', 'dhomesy', 'lvanyx', 'EPceeb12e', 'freeLeas']:
        b[c] = d[c].astype(str).where(d[c].notna(), None).values
    b['ln_repair_cost'] = np.log1p(pd.to_numeric(d.cststdcx, errors='coerce').clip(lower=0)).values
    b['x_tenure'] = d.ten.values
    b['x_market_rent'] = d.market_rent.astype(str).values
    b['x_lenresb'] = d.lenresb.astype(str).values
    b['x_valwith'] = pd.to_numeric(d.valwith, errors='coerce').values
    dropped['valued dwellings not linked to the SN 9441 general file'] = int(d.gorehs.isna().sum())
    rw = pd.to_numeric(d.rentwkx, errors='coerce')
    renter = d.ten.isin(['private', 'social'])
    kr = (renter & (rw > 0)).values
    dropped['renters: rent missing or zero'] = int((renter & ~(rw > 0)).sum())
    R = b[kr].copy()
    R['side'] = 'rent'; R['concept'] = 'tenant_reported'; R['value_nominal'] = 52 * rw[kr].values
    R['date'] = pd.Timestamp('2023-01-01'); R['period'] = '2023'
    R['obs_id'] = 'R_' + d.serialanon[kr].astype(str).values
    R['x_date_note'] = 'interview 2022-04 to 2024-03, exact date not in the EUL; dated at the midpoint'
    v = pd.to_numeric(d.valout, errors='coerce')
    kp = (v >= 20000).values
    dropped['valout below GBP 20,000 (keying errors) or missing'] = int((~kp).sum())
    P = b[kp].copy()
    P['side'] = 'price'; P['concept'] = 'surveyor_valuation'; P['value_nominal'] = v[kp].values
    P['date'] = pd.Timestamp('2024-07-01'); P['period'] = '2024Q3'
    P['obs_id'] = 'P_' + d.serialanon[kp].astype(str).values
    P['x_date_note'] = 'valuation date 1 July 2024'
    for c in ['flag_social', 'flag_nonstandard_let']: P[c] = False
    df = pd.concat([R, P], ignore_index=True)
    out, meta = finish(df, SLUG, 'GBR', VERSION, sources_sha([MV, S / 'general22_plus_23_eul.dta', S / 'interview_22_plus_23_eul.dta', S / 'physical_22_plus_23_eul.dta']),
                       dropped, {'valued_dwellings': n, 'note': 'tenant rents 2022-24 x VOA surveyor value 1 Jul 2024'})
    print('wrote', out, meta['rows'], meta['rows_by_side_concept'])
    report(pd.read_parquet(out), meta)
    return out


def report(df, meta):
    cfg = cm.load_config(SLUG)
    Sp = pairs(df, cfg)
    std = standard(Sp)
    soc = Sp.flag_social.fillna(False).astype(bool); nm = Sp.flag_nonstandard_let.fillna(False).astype(bool)
    res = [('private market-rent lets (standard), within region x 2023', within_ols(Sp[std], 'geo_region')),
           ('standard, houses', within_ols(Sp[std & (Sp.type == 'house')], 'geo_region')),
           ('standard, flats', within_ols(Sp[std & (Sp.type == 'flat')], 'geo_region')),
           ('standard, + C1 (log floor area, bedrooms)', within_ols(Sp[std], 'geo_region', controls=cfg['controls']['C1'])),
           ('standard, + C2', within_ols(Sp[std], 'geo_region', controls=cfg['controls']['C2'])),
           ('standard, national x 2023', within_ols(Sp[std], 'geo_national')),
           ('private non-market rents (flag_nonstandard_let)', within_ols(Sp[nm], 'geo_region')),
           ('social renters (flag_social)', within_ols(Sp[soc], 'geo_region'))]
    led = ledger_rows('gb_mvs2024_rented', lambda L: L[L.noise_correction.eq('none') & ~L.comparison.astype(str).str.contains('MECHANISM')])
    txt = f"""# Adapter report: gb_mvs2024 (14 November 2026, adapter {VERSION})

Adapter `std/adapters/gb_mvs2024.py`, config `std/configs/gb_mvs2024.json`. Records `{meta['records']}` ({meta['rows']:,} rows, sha256 {meta['records_sha256'][:12]}...), meta `gb_mvs2024_meta.json`.
Validated with `std/common.py` `validate_records`: errors {meta['validation']['errors'] or 'none'}. Warnings: {'; '.join(meta['validation']['warnings'])}.

## Sources (UKDS End User Licence; aggregates only)
- SN 9593 `mvs_2024_for_archive_17-7-26_1.dta` (13,288 valued dwellings: serialanon, valout, valwith).
- SN 9441 EHS 2022-23 + 2023-24 paired stock: `general22_plus_23_eul.dta`, `interview_22_plus_23_eul.dta`, `physical_22_plus_23_eul.dta`, linked on serialanon.
- Bytes and SHA-256 in the meta file.

## Harmonisation
- Object: the dwelling (serialanon), wave 2022-24.
- Rent: concept `tenant_reported`, 52 x rentwkx (weekly rent payable incl. housing benefit, tenant report at the interview). The EUL has no interview date and no rent-imputation flag was found in the interview file, so all positive rents are kept; rent records are dated 2023-01-01 (period `2023`), the middle of the fieldwork.
- Price: concept `surveyor_valuation`, valout at 1 July 2024 (period `2024Q3`), at least GBP 20,000 (two keying errors below). Owner-occupied dwellings are price-only records. `x_valwith` (after repairs, same valuer) kept.
- Pair window: 730 days in the config (SPEC 3.3 robustness window), because the valuation date is fixed and the rent was reported up to 27 months earlier; with 365 days about half of the rents would lose their pair depending on an imputed date.
- Flags: `flag_social` = local authority or housing association tenant; `flag_nonstandard_let` = private non-market rent (market_rent). Main rows = private market-rent tenancies.
- Type: dwtype8x flats -> `flat`, else `house`. Controls: C1 = `floor_area_m2`, `bedrooms`; C2 adds `dwtype8`, `dwage6x`, `storeyx`, `parking`, `dblglaz4`, `neivisx`, `dampalf`, `dhomesy`, `lvanyx`, `EPceeb12e`, `ln_repair_cost`, `freeLeas` (the ledger's C2 list).
- Geography: `geo_region` (9 GORs), `geo_national` (England). Bands: B4 region, B5 England.
- Weight: aagph2223. Cluster: the dwelling. value_real: `std/cpi/GBR.csv`.

## Rows
{md_counts(df, ['side', 'concept', 'x_tenure'])}

Rent records by tenancy type and dwelling type:
{md_counts(df[df.side=='rent'], ['x_market_rent', 'type'])}

Dropped: {json.dumps(meta['dropped'], indent=None)}

## Same-object pairs and instruments
- Same-dwelling pairs (tenant rent and surveyor value): {len(Sp):,}; standard (private market rent) {int(std.sum()):,}; private non-market {int(nm.sum()):,}; social {int(soc.sum()):,}.
- Other-wave instruments: none (one valuation, one rent per dwelling; valwith is the same valuer on the same date).

## Sanity check (descriptive OLS of ln rent on ln surveyor value, unweighted, 1/99 percentile trim within period x type on all pairs; not a result)
| sample and cell | N | slope | SE (dwelling-clustered) | cells |
|---|---|---|---|---|
""" + '\n'.join(f"| {k} | {v['N']:,} | {v['slope']} | {v.get('se_object_cluster', '')} | {v.get('cells', '')} |" for k, v in res) + f"""

## Comparison with results/ledger/gb_mvs2024_rented.csv (OLS rows)
{led}

The ledger trims within the analysis sample (market-rent private, all private, social), not within period x type over all pairs, and its "within region" rows are region effects; region x type x bedrooms cells for C1/C2. The wiki quotes 0.437 (region x type x bedrooms, market rents) and the ledger 0.430; `results/Z_mvs2024_rented_value.csv` and the ledger differ in sample (Document_Consistency item 13).

## Problems
- Rent is reported up to two years before the valuation date, with no interview date in the EUL.
- The top private value decile's rent/value ratio (0.163) is unexplained; the wiki says do not cite it.
- Region is the finest geography; no instrument in either direction.

## Decisions applied (SPEC 10.23)
- Pairs are formed within the survey round regardless of the 365-day rule; implemented as `pair_window_days` = 730, which pairs every rent with the dwelling's valuation. The ledger note should say so.
"""
    (Path(__file__).resolve().parent / f'{SLUG}_REPORT.md').write_text(txt, encoding='utf-8')
    for k, v in res: print(k, v)


if __name__ == '__main__':
    build()
