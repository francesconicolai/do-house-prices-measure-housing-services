"""Adapter: Uruguay Encuesta Financiera de los Hogares Uruguayos, first wave (EFHU 1), linked to the Encuesta Continua de
Hogares 2012 (INE) -> common records (std/SPEC.md sections 2, 9, 10.17).

Source (read in memory with pandas from the publisher ZIP; never executed):
  D:/Housing Data/uy_bcu_efhu_20261115/raw/2012/microdatos.zip -> MICRODATOS/ECH_EFHU1_2012.dta (24,847 person rows,
  9,156 households). Codebooks: documents/diccionario_modulo_financiero_efhu1-ech_2012.xls, diccionario_ech_2012.xls;
  questionnaire documents/cuestionario_efhu1_2012.pdf. SOURCE.md and MANIFEST_20261115.tsv in the same folder.

Object: the surveyed dwelling (object_level survey_dwelling), one record per side; object_id 'UY:<numero>'.
  owners   rent  = d8_3 x 12, pesos ('monto del alquiler (efectivamente pagado o estimado)'; for owners the estimated
           rent of the dwelling; it equals INE's valor locativo ht13 in every owner row): owner_hypothetical
           price = MF6 x 20 (owner's estimated sale value of the main dwelling in US dollars; the questionnaire tells
           interviewers to divide peso answers by 20, so x 20 restores pesos at the survey's own rule): self_report.
           MF6 is the household's share when ownership is shared. No share variable exists in the files (financial
           module mf0-mf28; ECH tenure d8_1), so records are restricted to owners of dwelling and land (d8_1 1-2) in
           single-household dwellings (c6 = 1); building-only owners (d8_1 3-4) and owners in dwellings shared by
           several households are dropped and counted.
  tenants  rent  = d8_3 x 12 (rent paid, d8_1 = 5): tenant_reported, rent-only records (MF6 has 6 tenant answers, 4 positive,
           so no tenant price records and no tenant concept row).
  others   occupants (d8_1 6-9) have no rent concept and are dropped.
Codes: MF6 'no sabe' (mf6_1 = 1), zero and all-9 answers are missing; d8_3 zero is missing. No other floors (SPEC 11.18).
Dates: first day of the interview month (anio, mes: October 2012 - January 2013); period = quarter.
Geography: department (dpto), census section within department (dpto + secc), national. The census segment
(dpto + secc + segm) is the sampling area and is carried as psu and cluster. locagr (grouped locality) is blank for
most rows and is not used.
Weights: pesos_mf (EFHU expansion factor), carried in weight.

Run from the project root:  py std/adapters/uy_efhu.py          (build + REPORT)
"""
from __future__ import annotations

import io
import json
import sys
import zipfile
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'std'))
from common import validate_records, load_config, attach_bands, file_sha256, RECORDS_DIR, SCHEMA  # noqa: E402

SLUG = 'uy_efhu'
ADAPTER_VERSION = '1.0 (2026-11-15)'
BASE = Path('D:/Housing Data/uy_bcu_efhu_20261115')
ZIP = BASE / 'raw/2012/microdatos.zip'
MEMBER = 'MICRODATOS/ECH_EFHU1_2012.dta'
OUT = RECORDS_DIR / f'{SLUG}.parquet'
META = RECORDS_DIR / f'{SLUG}_meta.json'
USD_RULE = 20.0   # questionnaire: 'Si la persona responde en pesos uruguayos dividir la cifra indicada entre 20'
COLS = ['numero', 'nper', 'anio', 'mes', 'dpto', 'nomdpto', 'secc', 'segm', 'region', 'locagr', 'estratog', 'c1', 'c2', 'c3',
        'c4'] + [f'c5_{k}' for k in range(1, 13)] + ['c6', 'd8_1', 'd8_3', 'd8_4', 'd9', 'd10', 'd14', 'ht13', 'mf6', 'mf6_1',
                                                     'pesos_mf']
GEO = ['geo_section', 'geo_department', 'geo_national']
EXTRA = ['respondent_role', 'concept_detail', 'household_id', 'psu', 'stratum', 'survey_year', 'tenure_d8_1', 'dwelling_c1',
         'trait_bathrooms', 'trait_walls', 'trait_roof', 'trait_floor', 'trait_defects', 'trait_irregular',
         'trait_locality_class', 'x_value_usd', 'x_value_heaped', 'x_rent_heaped', 'x_households_in_dwelling', 'source']
STEPS: dict[str, int] = {}
DROPS: dict[str, int] = {}


def step(k, n):
    STEPS[k] = int(n)


def drop(k, n):
    DROPS[k] = DROPS.get(k, 0) + int(n)


def read_raw() -> pd.DataFrame:
    z = zipfile.ZipFile(ZIP)
    b = io.BytesIO(z.read(MEMBER))
    d = pd.read_stata(b, columns=COLS, convert_categoricals=False)
    return d


def all9(x: pd.Series) -> pd.Series:
    s = x.fillna(-1).round().astype('int64').astype(str)
    return s.str.fullmatch(r'9{4,}')


def build() -> Path:
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    STEPS.clear(); DROPS.clear()
    d = read_raw()
    step('person rows in the file', len(d))
    n = len(d); d = d.drop_duplicates()
    drop('exact duplicate raw rows (SPEC 10.7)', n - len(d))
    h = d[d.nper == 1].copy()
    assert not h.numero.duplicated().any()
    step('households (nper 1, one row per dwelling household)', len(h))
    assert (h.c6.notna()).all()
    h['dep'] = h.dpto.astype(int).map(lambda v: f'{v:02d}')
    h['sec'] = h.dep + '_' + h.secc.astype(str).str.strip().str.zfill(2)
    h['seg'] = h.sec + '_' + h.segm.astype(str).str.strip().str.zfill(3)
    h['date'] = pd.to_datetime(h.anio.astype(str).str.strip() + '-' + h.mes.astype(int).astype(str).str.zfill(2) + '-01')
    t = h.d8_1
    own_all = t.isin([1, 2, 3, 4])
    step('owner households (d8_1 1-4)', own_all.sum())
    step('tenant households (d8_1 5)', (t == 5).sum())
    drop('households neither owner nor tenant (occupants d8_1 6-9; no rent concept)', (~t.isin([1, 2, 3, 4, 5])).sum())
    drop('owner households: building only, land not owned (d8_1 3-4; MF6 may exclude the land)', t.isin([3, 4]).sum())
    own = t.isin([1, 2])
    step('owners of dwelling and land (d8_1 1-2)', own.sum())
    shared = own & (h.c6 > 1)
    drop('owner households in a dwelling shared by several households (c6 > 1; ownership share not recorded)', shared.sum())
    own = own & ~shared
    step('owners of dwelling and land in single-household dwellings (main owner sample)', own.sum())
    ten = t == 5

    rent = h.d8_3.astype(float).where(h.d8_3 > 0)
    v = h.mf6.astype(float)
    vok = (v > 0) & (h.mf6_1 != 1) & ~all9(v)
    O = h[own].copy()
    step('main owners with rent d8_3 > 0', rent[own].notna().sum())
    step('main owners with value MF6 > 0 (not no-sabe, not all-9)', vok[own].sum())
    step('main owners with both (same-dwelling pairs before engine trims)', (rent[own].notna() & vok[own]).sum())
    drop('owner rent record: d8_3 zero or missing', rent[own].isna().sum())
    drop('owner value record: MF6 zero, missing, no sabe (mf6_1 = 1) or all-9 code', (~vok[own]).sum())
    T = h[ten].copy()
    drop('tenant rent record: d8_3 zero or missing', rent[ten].isna().sum())
    drop('tenant MF6 positive answers not used (MF6 is addressed to owners; no tenant price records)', (vok & ten).sum())
    recs = []
    for side, X, m in [('rent', O, rent[own].notna()), ('price', O, vok[own]), ('rent', T, rent[ten].notna())]:
        X = X[m.values].copy()
        role = 'owner_occupier' if X.d8_1.isin([1, 2]).all() else 'tenant'
        X['side'] = side
        X['respondent_role'] = role
        if side == 'rent':
            X['value_nominal'] = 12 * X.d8_3.astype(float)
            X['concept'] = 'owner_hypothetical' if role == 'owner_occupier' else 'tenant_reported'
            X['concept_detail'] = ('d8_3 owner estimated monthly rent of the dwelling (alquiler estimado), x12' if role == 'owner_occupier'
                                   else 'd8_3 tenant monthly rent paid, x12')
            X['x_value_usd'] = np.nan
        else:
            X['value_nominal'] = USD_RULE * X.mf6.astype(float)
            X['concept'] = 'self_report'
            X['concept_detail'] = 'MF6 owner estimated sale value of the main dwelling, household share (US$ x 20, questionnaire rule)'
            X['x_value_usd'] = X.mf6.astype(float)
        recs.append(X)
    df = pd.concat(recs, ignore_index=True)
    c1 = df.c1.fillna(-1).astype(int)
    typ = np.select([c1 == 1, c1.isin([2, 3, 4])], ['house', 'flat'], 'other')
    defects = sum((df[f'c5_{k}'] == 1).astype(int) for k in range(1, 13))
    cat = lambda s: s.map(lambda x: str(int(x)) if pd.notna(x) else None)
    out = pd.DataFrame({
        'dataset': SLUG,
        'obs_id': 'UY:' + df.numero.astype(str).str.strip() + ':' + df.side,
        'object_id': 'UY:' + df.numero.astype(str).str.strip(),
        'object_level': 'survey_dwelling',
        'side': df.side, 'concept': df.concept,
        'date': df.date,
        'period': df.date.dt.year.astype(str) + 'Q' + df.date.dt.quarter.astype(str),
        'value_nominal': df.value_nominal.astype(float),
        'deposit_nominal': np.nan, 'value_real': np.nan, 'currency': 'UYU',
        'type': typ,
        'floor_area_m2': np.nan,
        'bedrooms': df.d10.astype(float).where(df.d10 >= 0),
        'rooms': df.d9.astype(float).where(df.d9 > 0).clip(upper=8),
        'built_year': np.nan, 'floor_level': np.nan,
        'flag_regulated': False, 'flag_social': False, 'flag_nonstandard_let': False,
        'geo_section': df.sec, 'geo_department': df.dep, 'geo_national': 'UY',
        'weight': df.pesos_mf.astype(float),
        'wave': 'EFHU1-2012',
        'respondent_role': df.respondent_role, 'concept_detail': df.concept_detail,
        'household_id': df.numero.astype(str).str.strip(),
        'psu': df.seg,
        'stratum': cat(df.estratog),
        'survey_year': 2012,
        'tenure_d8_1': cat(df.d8_1),
        'dwelling_c1': cat(df.c1),
        'trait_bathrooms': df.d14.astype(float).clip(upper=3),
        'trait_walls': cat(df.c2), 'trait_roof': cat(df.c3), 'trait_floor': cat(df.c4),
        'trait_defects': defects.clip(upper=6).astype(float),
        'trait_irregular': cat(df.d8_4),
        'trait_locality_class': df.region.astype(str).str.strip(),
        'x_value_usd': df.x_value_usd.astype(float),
        'x_value_heaped': np.where(df.side == 'price', (df.mf6 % 10000 == 0), False).astype(bool),
        'x_rent_heaped': np.where(df.side == 'rent', (df.d8_3 % 1000 == 0), False).astype(bool),
        'x_households_in_dwelling': df.c6.astype(float),
        'source': MEMBER,
    })
    out['new_build'] = pd.array([pd.NA] * len(out), dtype='boolean')
    out['flag_renewal'] = pd.array([pd.NA] * len(out), dtype='boolean')
    out['cluster'] = out['psu']
    for b in ['band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5']:
        out[b] = None
    n = len(out); out = out.drop_duplicates('obs_id')
    drop('duplicate obs_id after harmonisation', n - len(out))
    cfg = load_config(SLUG)
    out, band_info = attach_bands(out, SLUG, cfg['admin_levels'])
    cols = list(dict.fromkeys(c for c in list(SCHEMA) + GEO + EXTRA if c in out.columns))
    out = out[cols]
    for c in ['obs_id', 'object_id', 'type', 'cluster', 'wave', 'respondent_role', 'concept_detail', 'household_id', 'psu',
              'stratum', 'tenure_d8_1', 'dwelling_c1', 'trait_walls', 'trait_roof', 'trait_floor', 'trait_irregular',
              'trait_locality_class', 'source'] + GEO + [f'band_B{k}' for k in range(1, 6)]:
        out[c] = out[c].astype('string')
    status = validate_records(out, cfg)
    out.to_parquet(OUT, index=False)
    meta = {
        'slug': SLUG, 'adapter_version': ADAPTER_VERSION, 'built': datetime.now().isoformat(timespec='seconds'),
        'records': str(OUT), 'records_sha256': file_sha256(OUT), 'validation': status, 'bands': band_info,
        'rows': int(len(out)),
        'rows_by_side_concept': {f'{a}|{b}': int(k) for (a, b), k in out.groupby(['side', 'concept']).size().items()},
        'filter_steps': STEPS, 'dropped': DROPS,
        'price_conversion': f'MF6 (US$) x {USD_RULE} = pesos, the questionnaire rule; x_value_usd keeps the answer',
        'cpi': 'no std/cpi/URY.csv; value_real null (SPEC 10.6)',
        'sources': [{'path': str(ZIP), 'member': MEMBER, 'bytes': ZIP.stat().st_size, 'sha256': file_sha256(ZIP)}],
    }
    META.write_text(json.dumps(meta, indent=1, default=str), encoding='utf-8')
    print(json.dumps({'steps': STEPS, 'dropped': DROPS}, indent=1))
    print(status['errors'], status['warnings'])
    print(f'wrote {OUT} ({len(out):,} rows)')
    return OUT


# ------------------------------------------------------------------------------------------------ REPORT (not a result)
def _within(y, x, g):
    gi = pd.factorize(g)[0]
    keep = np.bincount(gi)[gi] > 1
    y, x, gi = y[keep], x[keep], pd.factorize(g[keep])[0]
    dm = lambda v: v - (np.bincount(gi, v) / np.bincount(gi))[gi]
    yd, xd = dm(y), dm(x)
    return float((xd * yd).sum() / (xd * xd).sum()), int(keep.sum())


def report(path: Path = OUT):
    r = pd.read_parquet(path)
    meta = json.loads(META.read_text(encoding='utf-8'))
    L = []; A = L.append
    A(f'# Adapter report: {SLUG} ({datetime.now():%d %B %Y}, adapter v{ADAPTER_VERSION})\n')
    A(f'Adapter `std/adapters/{SLUG}.py`, config `std/configs/{SLUG}.json`, registry `data_registry/{SLUG}.yaml`.')
    A(f'Records `{OUT.as_posix()}` ({len(r):,} rows, sha256 {meta["records_sha256"][:12]}...), meta `{SLUG}_meta.json`. '
      f'Validated with `common.validate_records`: errors {meta["validation"]["errors"]}.\n')
    A('## Source\n')
    s = meta['sources'][0]
    A(f'| File | member | bytes | sha256 |\n|---|---|---:|---|\n| {s["path"]} | {s["member"]} | {s["bytes"]:,} | {s["sha256"]} |\n')
    A('Read in memory with pandas.read_stata (no file executed). Hash matches MANIFEST_20261115.tsv in the source folder (verified by the user).\n')
    A('## Definitions\n')
    A('- Rent: d8_3 x 12 (pesos). For owners INE records the estimated rent of the dwelling (dictionary: "Monto del alquiler (efectivamente pagado o estimado)"); d8_3 equals INE\'s imputed-rent field ht13 (valor locativo) in every owner row, so the owner rent is the rent value INE uses in household income. Concept owner_hypothetical. Tenants (d8_1 = 5): rent paid, concept tenant_reported, rent-only.')
    A(f'- Price: MF6 x {USD_RULE:.0f}. MF6 asks "En cuanto cree que podria vender hoy esta vivienda?" in US dollars and, when ownership is shared, only the household\'s share; peso answers were divided by 20 by the interviewer. Concept self_report; x_value_usd keeps the dollar answer. The conversion is a constant and drops out of every within-cell slope.')
    A('- Ownership share: no variable records it (financial module mf0-mf28, ECH tenure d8_1). Main owner records are restricted to owners of dwelling and land (d8_1 1-2) in single-household dwellings (c6 = 1), the closest observable proxy for full owners. Dropped and counted: building-only owners (d8_1 3-4), owners in dwellings with more than one household.')
    A('- Type: c1 1 casa -> house; 2-4 apartments (in a complex, high-rise, one-storey building) -> flat; 5 local not built as a dwelling -> other.')
    A('- Traits: rooms d9 (capped at 8), bedrooms d10, bathrooms d14 (capped at 3), wall, roof and floor materials c2-c4, count of the 12 reported defects c5_1-c5_12 (capped at 6), irregular settlement d8_4, locality class (ECH region: Montevideo, interior 5,000+, interior under 5,000, rural). No floor area exists in the ECH.')
    A('- Dates: first day of the interview month; periods 2012Q4 (October-December 2012) and 2013Q1 (January 2013).')
    A('- Geography: department (dpto, 19), census section within department (dpto + secc), national. Census segment (dpto + secc + segm) is carried as psu and cluster. locagr is blank for most households and is not used.')
    A('- Weights: pesos_mf (EFHU expansion factor), in weight; engine v1 estimates are unweighted, as for every survey.\n')
    A('## Records at each filter step\n')
    A('| step | count |\n|---|---:|')
    for k, v in meta['filter_steps'].items():
        A(f'| {k} | {v:,} |')
    A('\n## Dropped by reason\n')
    for k, v in meta['dropped'].items():
        A(f'- {k}: {v:,}')
    A('\n## Rows by side, concept, type and period\n')
    t = r.groupby(['side', 'concept', 'type', 'period']).size().reset_index(name='n')
    A('| side | concept | type | period | rows |\n|---|---|---|---|---:|')
    for x in t.itertuples():
        A(f'| {x.side} | {x.concept} | {x.type} | {x.period} | {x.n:,} |')
    o = r[r.respondent_role == 'owner_occupier']
    P = o[o.side == 'rent'][['object_id', 'value_nominal', 'type', 'geo_section', 'geo_department', 'period', 'psu']].merge(
        o[o.side == 'price'][['object_id', 'value_nominal']], on='object_id', suffixes=('_r', '_p'))
    A(f'\n## Same-dwelling pairs and instruments\n')
    A(f'- Owner pairs (rent and value of the same dwelling, same interview): {len(P):,}; by type {P.type.value_counts().to_dict()}.')
    A(f'- Sections with pairs: {P.geo_section.nunique()}; departments: {P.geo_department.nunique()}; census segments (clusters): {P.psu.nunique():,}.')
    A('- Instruments: none. One interview per dwelling, no second value or rent of the same dwelling, no recalled purchase price in the EFHU module. E1 and the reverse slope are OLS only; E3 uses split halves of dwellings at area level.')
    A(f'- Heaping: MF6 multiples of US$10,000 {o.loc[o.side == "price", "x_value_heaped"].mean():.2f}; owner rents multiples of 1,000 pesos a month {o.loc[o.side == "rent", "x_rent_heaped"].mean():.2f}.\n')
    A('## Descriptive slope (sanity check only, not a result)\n')
    lr, lp = np.log(P.value_nominal_r.values), np.log(P.value_nominal_p.values)
    A('OLS of ln annual rent on ln value, owner pairs, no trim, no controls:\n')
    A('| comparison | slope | N |\n|---|---:|---:|')
    for lab, g in [('within census section x quarter', P.geo_section + P.period), ('within department x quarter', P.geo_department + P.period),
                   ('within quarter (national)', P.period)]:
        b, nn = _within(lr, lp, g.values)
        A(f'| {lab} | {b:.3f} | {nn:,} |')
    A(f'\nMedian annual rent / value ratio of owner pairs: {np.median(P.value_nominal_r / P.value_nominal_p):.3f}.\n')
    A('## Problems and judgement calls\n')
    A('- No ownership-share variable: the restriction to dwelling-and-land owners in single-household dwellings is a proxy; residual shared ownership (co-owners outside the household) cannot be detected.')
    A('- The wiki acquisition note reports 1,216 owner households with positive MF6 and D8_3 in a basic check; this adapter finds more owner households with both (see the filter table). The difference has not been traced (the earlier check may have used labelled tenure values or another subset); the counts here come from the numeric codes in the dictionary.')
    A('- Single cross-section: no instrument for either side, so measurement error in self-reported values and rents is not corrected (E1 OLS only).')
    A('- Department populations are not on disk (INE census tables): departments take B4 by role; no B1-B3 band; see std/geo/NEEDS_USER_POP.md.')
    A('- Values in US dollars converted at the questionnaire constant; value_real null (no CPI file for Uruguay).')
    (Path(__file__).with_name(f'{SLUG}_REPORT.md')).write_text('\n'.join(L) + '\n', encoding='utf-8')
    print('report written')


if __name__ == '__main__':
    build()
    report()
