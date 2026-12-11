# Adapter: GB Wealth and Assets Survey rounds 5-8 (UKDS SN 7215, EUL), landlord households (SPEC v1 sections 2, 9, 10).
#
# Object: a landlord household's buy-to-let holding, followed across rounds through the CASE ids the round-k household file
#   carries for round k-1 (chained over rounds 5-8), split whenever the number of BTL properties changes
#   (object_id = chain | n<number of properties>), so the other-round instrument always refers to a holding of the same size.
#   Rent  = gross annual rent received (DVGrsRentAmtAnnualR<k>, summed over household members), concept landlord_reported.
#   Price = owner's estimate of the value of the BTL holding (DVBltValR<k>, summed over members), concept self_report.
#   Sample = "clean" BTL households as in intl/gb_surveys/gb_was_landlords_v2.py: no second homes, other buildings, land or
#   overseas property, no lodger rent (R7-R8), at least one BTL property, region known. Single-property landlords give one
#   dwelling; multi-property households give a portfolio total (x_multi_property = True, SPEC 10.22: not in main rows).
# Loader copied from intl/gb_surveys/gb_was_landlords_v2.py (left unchanged).
# Run from the project root: py std/adapters/gb_was.py
from __future__ import annotations
import json, sys, warnings
from pathlib import Path
import numpy as np
import pandas as pd
warnings.filterwarnings('ignore')
sys.path.insert(0, str(Path(__file__).resolve().parent))
from us_rhfs2024 import cm, empty_records, finish, pairs, within_ols, standard, md_counts, ledger_rows, sources_sha  # noqa: E402

SLUG = 'gb_was'
VERSION = '1.1 (2026-11-14, SPEC 10.22)'
D = Path('D:/Housing Data/uk_ukds/raw/was/7215_was_w1-5_r5-8/extracted_stata/UKDA-7215-stata/stata/stata13_se')
FILES = {5: ('was_round_5_person_eul_oct_2020.dta', 'was_round_5_hhold_eul_feb_20.dta'),
         6: ('was_round_6_person_eul_april_2022.dta', 'was_round_6_hhold_eul_april_2022.dta'),
         7: ('was_round_7_person_eul_june_2022.dta', 'was_round_7_hhold_eul_march_2022.dta'),
         8: ('was_round_8_person_eul_may_2025_230525.dta', 'was_round_8_hhold_eul_may_2025_230525.dta')}
PV = {5: dict(n='UBuyLetw5_i', flag='Ubuytol1W5', rent='DVGrsRentAmtAnnualR5', rentty=None),
      6: dict(n='UBuyLetw6_i', flag='UBuyToL101W6', rent='DVGrsRentAmtAnnualR6', rentty=None),
      7: dict(n='ubuyletr7_i', flag='ubuytol101r7', rent='DVGrsRentAmtAnnualR7', rentty='rentinctyr7_i'),
      8: dict(n='ubuyletr8_i', flag='UBuyToL101R8', rent='DVGrsRentAmtAnnualR8', rentty='rentinctyr8_i')}


def cols_of(f):
    with pd.io.stata.StataReader(D / f) as r:
        return list(r.variable_labels().keys())


def resolve(names, want):
    low = {c.lower(): c for c in names}
    return low.get(want.lower())


def load_round(k):
    pf_, hf = FILES[k]; pc, hc = cols_of(pf_), cols_of(hf)
    m = PV[k]; R = f'R{k}'
    want = {'case': f'CASE{R}', 'n': m['n'], 'flag': m['flag'], 'rent': m['rent'], 'blt': f'DVBltVal{R}', 'bltdebt': f'DVBltDebt{R}',
            'hse': f'DVHseVal{R}', 'bld': f'DVBldVal{R}', 'luk': f'DVLUKVal{R}', 'los': f'DVLOSVal{R}', 'opr': f'DVOPrVal{R}',
            'netrent': f'DVNetRentAmtAnnual{R}'}
    if m['rentty']: want['rentty'] = m['rentty']
    got = {a: resolve(pc, b) for a, b in want.items()}
    p = pd.read_stata(D / pf_, columns=[b for b in got.values() if b], convert_categoricals=False)
    p = p.rename(columns={b: a for a, b in got.items() if b})
    for c in ['n', 'rent', 'blt', 'bltdebt', 'hse', 'bld', 'luk', 'los', 'opr', 'netrent']:
        if c in p: p[c] = pd.to_numeric(p[c], errors='coerce').where(lambda s: s >= 0)
    for c in ['bltdebt', 'hse', 'bld', 'luk', 'los', 'opr', 'rent', 'netrent']:
        if c in p: p[c] = p[c].fillna(0)
    if 'rentty' not in p: p['rentty'] = np.nan
    p['lodger'] = p.rentty.isin([1, 3]).astype(int)
    p['n'] = p.n.where(p.blt > 0)
    p['own_only'] = p['flag'].eq(1) if 'flag' in p else False
    b = p[p.blt > 0]
    n_hh = b.groupby('case').apply(lambda q: q.n[q.own_only].sum() + (q.n[~q.own_only].max() if (~q.own_only).any() else 0))
    g = p.groupby('case')
    hh = pd.DataFrame({'blt': g.blt.sum(), 'bltdebt': g.bltdebt.sum(), 'rent': g.rent.sum(), 'netrent': g.netrent.sum(), 'lodger': g.lodger.max(),
                       'oth_nonblt': g.hse.sum() + g.bld.sum() + g.luk.sum() + g.los.sum() + g.opr.sum()})
    hh['nprop'] = n_hh.reindex(hh.index)
    want_h = {'case': f'CASE{R}', 'w': f'{R}xshhwgt', 'gor': f'GOR{R}', 'year': f'Year{R}', 'month': f'Month{R}',
              'prev': f'CASER{k-1}' if k > 5 else 'CASEW5'}
    hg = {a: resolve(hc, b) for a, b in want_h.items()}
    h = pd.read_stata(D / hf, columns=[v for v in hg.values() if v], convert_categoricals=False)
    h = h.rename(columns={v: a for a, v in hg.items() if v})
    hh = hh.join(h.set_index('case'), how='right')   # every household (also those without BTL) for the chain
    hh['round'] = k
    hh = hh.reset_index().rename(columns={'index': 'case'})
    if 'case' not in hh: hh = hh.rename(columns={hh.columns[0]: 'case'})
    return hh


def chain_ids(HH: dict) -> dict:
    """Union-find over (round, case) nodes linked by CASER<k-1> in the round-k household file."""
    parent = {}
    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)   # root = earliest round
    nlinks = {}
    for k, hh in HH.items():
        for c in hh.case: find((k, int(c)))
        if k > 5:
            v = pd.to_numeric(hh['prev'], errors='coerce')
            ok = v > 0
            prev_cases = set(HH[k - 1].case.astype(int))
            cnt = 0
            for c, pv in zip(hh.case[ok], v[ok]):
                if int(pv) in prev_cases:
                    union((k - 1, int(pv)), (k, int(c))); cnt += 1
            nlinks[k] = cnt
    return {node: f'R{find(node)[0]}_{find(node)[1]}' for node in parent}, nlinks


def build() -> Path:
    HH = {k: load_round(k) for k in FILES}
    ids, nlinks = chain_ids(HH)
    U = pd.read_parquet(Path(cm.STD) / 'geo' / 'gb_was_units.parquet')
    gmap = U[U.level == 'region'].set_index(U[U.level == 'region'].survey_code.astype(int))['unit_code'].to_dict()
    A = pd.concat(HH.values(), ignore_index=True)
    A['chain'] = [ids[(int(k), int(c))] for k, c in zip(A['round'], A.case)]
    dropped = {}
    n_hh = len(A)
    btl = A.blt > 0
    dropped['households without a BTL holding (value 0 or missing)'] = int((~btl).sum())
    A = A[btl].copy()
    oth = (A.oth_nonblt > 0) | (A.lodger > 0)
    dropped['BTL households with other property types (second home, buildings, land, overseas) or lodger rent'] = int(oth.sum())
    A = A[~oth]
    nn = A.nprop.isna() | (A.nprop < 1)
    dropped['BTL households with no positive number of BTL properties'] = int(nn.sum())
    A = A[~nn]
    ng = A.gor.isna()
    dropped['region missing'] = int(ng.sum())
    A = A[~ng].reset_index(drop=True)
    A['nprop'] = A.nprop.astype(int)
    n = len(A)
    b = empty_records(n)
    b['dataset'] = SLUG
    b['object_id'] = (A.chain + '|n' + A.nprop.astype(str)).values
    b['object_level'] = 'survey_dwelling'
    yr = pd.to_numeric(A.year, errors='coerce'); mo = pd.to_numeric(A.month, errors='coerce')
    ok = yr.between(2000, 2030) & mo.between(1, 12)
    b['date'] = pd.to_datetime(dict(year=yr.where(ok, 2000 + A['round'] * 2 + 4).astype(int), month=mo.where(ok, 7).astype(int), day=1)).values
    b['period'] = cm.period_from_date(pd.Series(b['date'])).values
    b['currency'] = 'GBP'
    b['type'] = None
    for f in ['flag_regulated', 'flag_social']:
        b[f] = False
    b['flag_nonstandard_let'] = False
    b['x_multi_property'] = (A.nprop > 1).values   # SPEC 10.22: portfolios excluded from main rows
    b['new_build'] = pd.array([pd.NA] * n, dtype='boolean'); b['flag_renewal'] = pd.array([pd.NA] * n, dtype='boolean')
    b['geo_region'] = pd.to_numeric(A.gor, errors='coerce').astype(int).map(gmap).values
    b['geo_national'] = 'K03000001'
    b['weight'] = pd.to_numeric(A.w, errors='coerce').where(lambda s: s > 0).fillna(1.0).values
    b['wave'] = ('R' + A['round'].astype(str)).values
    b['cluster'] = A.chain.values
    b['x_nprop'] = A.nprop.values
    b['x_single_property'] = (A.nprop == 1).values
    b['x_household_chain'] = A.chain.values
    b['x_case'] = A.case.astype(int).values
    b['x_btl_debt'] = A.bltdebt.values
    b['x_net_rent_annual'] = A.netrent.where(A.netrent > 0).values
    b['x_date_imputed'] = (~ok).values
    dropped['weight missing or zero (set to 1)'] = int((pd.to_numeric(A.w, errors='coerce').fillna(0) <= 0).sum())
    kr = (A.rent > 0).values
    R = b[kr].copy()
    R['side'] = 'rent'; R['concept'] = 'landlord_reported'; R['value_nominal'] = A.rent[kr].values
    R['obs_id'] = 'R' + A['round'][kr].astype(str).values + '_' + A.case[kr].astype(int).astype(str).values
    P = b.copy()
    P['side'] = 'price'; P['concept'] = 'self_report'; P['value_nominal'] = A.blt.values
    P['obs_id'] = 'P' + A['round'].astype(str).values + '_' + A.case.astype(int).astype(str).values
    dropped['clean BTL households with value but no rent received (price record only)'] = int((~kr).sum())
    df = pd.concat([R, P], ignore_index=True)
    srcs = sources_sha([D / f for pair in FILES.values() for f in pair])
    out, meta = finish(df, SLUG, 'GBR', VERSION, srcs, dropped,
                       {'households_rounds_5_8': n_hh, 'panel_links_found': nlinks,
                        'note': 'clean BTL landlord households; object = household chain x number of BTL properties'})
    print('wrote', out, meta['rows'], meta['rows_by_side_concept'])
    report(pd.read_parquet(out), meta)
    return out


def report(df, meta):
    cfg = cm.load_config(SLUG)
    S = pairs(df, cfg)
    std = ~S.x_multi_property.fillna(False).astype(bool)
    res = [('single-property landlords (standard), within region x quarter', within_ols(S[std], 'geo_region')),
           ('single-property landlords, within region x round (period = wave)', within_ols(S[std].assign(period=S[std].wave_r), 'geo_region')),
           ('portfolios (2+ properties, x_multi_property), within region x quarter', within_ols(S[~std], 'geo_region')),
           ('all clean BTL households, within region x round', within_ols(S.assign(period=S.wave_r), 'geo_region')),
           ('single-property landlords, national x quarter', within_ols(S[std], 'geo_national'))]
    led = ledger_rows('gb_was_landlords', lambda L: L[L.estimator.astype(str).str.startswith('OLS') & L.period.eq('R5-R8')])
    txt = f"""# Adapter report: gb_was (14 November 2026, adapter {VERSION})

Adapter `std/adapters/gb_was.py`, config `std/configs/gb_was.json`. Records `{meta['records']}` ({meta['rows']:,} rows, sha256 {meta['records_sha256'][:12]}...), meta `gb_was_meta.json`.
Validated with `std/common.py` `validate_records`: errors {meta['validation']['errors'] or 'none'}. Warnings: {'; '.join(meta['validation']['warnings'])}.

## Sources
- UKDS SN 7215 (20th release), Stata files in `{D}`: person and household files of rounds 5-8 (bytes and SHA-256 in the meta file). End User Licence: microdata stay on E:, aggregates only.
- Loader logic copied from `intl/gb_surveys/gb_was_landlords_v2.py` (unchanged): household BTL value DVBltVal and gross rent DVGrsRentAmtAnnual are person sums; the number of BTL properties adds own-name holdings and takes the maximum over joint holders.

## Harmonisation
- Object: a landlord household's BTL holding. Households are chained across rounds by union-find over the round-k file's CASE id for round k-1 (links found: {json.dumps(meta['panel_links_found'])}), and the object is split when the number of BTL properties changes: `object_id` = chain | n<properties>. So another wave of the same object is the same household with a holding of the same size (the ledger's IV rule).
- Rent: concept `landlord_reported`, gross annual rent received (same concept in R5-R8, corrected 14 November in the ledger code). Net rent kept as `x_net_rent_annual`.
- Price: concept `self_report`, owner's estimate of the value of the BTL holding.
- Sample: clean BTL households (no other property types, no lodger rent), at least one BTL property, region known. Households with a value but no rent keep a price record only.
- Single dwelling vs portfolio: single-property landlords are one dwelling; for 2+ properties rent and value are portfolio totals. SPEC 10.22 (v1.1): portfolio records carry `x_multi_property` = True (stored as `x_` until common.py lists `flag_multi_property`) and are excluded from main rows, which are the single-property landlords; `flag_nonstandard_let` is False throughout. `x_nprop` and `x_single_property` give the count.
- Type: null (no dwelling type or size for BTL property in the EUL). Controls: none (C1 and C2 impossible; the config lists empty control sets).
- Geography: `geo_region` (Government Office Region of the main home, ONS codes; 11 regions incl. Wales and Scotland), `geo_national` (GB). Bands from `std/geo`: B4 region, B5 GB.
- Date: interview year and month (YearR<k>, MonthR<k>); period = quarter. Wave = round (R5-R8).
- Weight: R<k>xshhwgt (cross-sectional household weight). Cluster: the household chain (no PSU or strata in the EUL).
- value_real: `std/cpi/GBR.csv`.

## Rows
{md_counts(df, ['side', 'concept', 'wave'])}

Rent records by number of BTL properties (1 = main rows; 2+ = x_multi_property):
{md_counts(df[df.side=='rent'].assign(nprop=df.x_nprop.clip(upper=5)), ['nprop'], 'wave')}

Dropped (household-rounds): {json.dumps(meta['dropped'], indent=None)}

## Same-object pairs and instruments
- Same-round pairs (rent and value of the same holding): {len(S):,}; single-property (standard) {int(std.sum()):,}; portfolios {int((~std).sum()):,}.
- Other-wave price instrument (value of the same holding in another round): {int(S.has_price_other_wave.sum()):,} pairs ({int((S.has_price_other_wave & std).sum()):,} single-property). Other-wave rent instrument: {int(S.has_rent_other_wave.sum()):,} ({int((S.has_rent_other_wave & std).sum()):,} single-property; the engine admits only standard rent records as rent instruments). Both: {int((S.has_price_other_wave & S.has_rent_other_wave).sum()):,}.
- The ledger's lag-linked counts were 517 single-property landlords and 798 portfolios (adjacent rounds, equal property count); the engine uses any other round (previous, else next).

## Sanity check (descriptive OLS of ln rent on ln value, unweighted, 1/99 percentile trim within period x type; not a result)
| sample and cell | N | slope | SE (household-clustered) | cells |
|---|---|---|---|---|
""" + '\n'.join(f"| {k} | {v['N']:,} | {v['slope']} | {v.get('se_object_cluster', '')} | {v.get('cells', '')} |" for k, v in res) + f"""

## Comparison with results/ledger/gb_was_landlords.csv (OLS rows, R5-R8)
{led}

The ledger trims within round over all clean holdings, uses region x round cells and Bayesian bootstrap over households; the records use region x quarter cells by default (the engine's period), so a region x round row is shown as well.

## Problems
- EUL geography is the region of the main home, not of the let property.
- No dwelling traits for BTL property; the value is the owner's estimate and the rent is an annual total, so vacancy and part-year letting enter the rent.
- Portfolio totals are not one dwelling; equal property counts across rounds do not guarantee the same properties.

## Decisions
- Applied (SPEC 10.20, 10.22): portfolios marked `x_multi_property` and excluded from main rows; cluster = household chain with region SEs alongside.
- Open: waves 1-4 (2006-2014) are on disk and unused (brief: rounds 5-8). Their rent variable and concept would need checking before adding them.
"""
    (Path(__file__).resolve().parent / f'{SLUG}_REPORT.md').write_text(txt, encoding='utf-8')
    for k, v in res: print(k, v)


if __name__ == '__main__':
    build()
