"""Adapter: US Survey of Consumer Finances (Federal Reserve Board), full public files 1989-2025, landlords' residential
investment properties -> common records (std/SPEC.md sections 2, 9, 10.17, 10.22, 10.24 and 12.10).

Sources (read in memory with pandas.read_stata; never executed):
  D:/Housing Data/us_fed_scf_historical_20261115/raw/<year>/*.zip   full public Stata files 1989-2022 (p89i6 ... p22i6),
                                                                   codebooks codebk<yy>.txt; MANIFEST_20261115.tsv
  D:/Housing Data/worldwide_rent_price_20261113/raw/RP113/extracted_s/p25i6.dta   2025 full public file (codebk2025.txt)
Not used: 1983 and 1986 files (different variable scheme), the 1962-63, 1983-89 and 2007-09 panels (other schemas; the
2007-09 panel could give a second observation of the same property and is left for a later version), replicate weights.

Object: a residential investment property in the real-estate grid, slots #1 and #2 (X17xx, X18xx; slot #3 is an
aggregate of the remaining properties and is not used). object_id 'US:<year>:<YY1>:p<slot>' (cross-sections only, so
an object is observed once); the five implicates are stacked with x_implicate (SPEC 10.24: main rows implicate 1).
  price = X1706 'How much in total is this property worth?' (whole property): self_report.
  rent  = X1730 x 10000 / X1705: the family's income from the property scaled to the whole property (X1705 = family's
          share, percent x 100). The questionnaire concept changes between waves (codebooks):
            1989-2010  'How much gross income did (you/your family) receive?', 'INCOME BEFORE ANY DEDUCTIONS FOR LOANS,
                       TAXES, OR OTHER EXPENSES'  -> concept landlord_reported (gross rent received)
            2013-2025  'How much net income did (you/your family) receive?'  -> concept landlord_net_income (SPEC 12.10:
                       net of operating and often financing costs; never pooled with gross rents; estimated only as
                       separate concept rows by std/engine_concept_rows.py)
          Only properties with income received in the reference year (X1729 = 1) and X1730 > 0; zero or negative net
          incomes cannot enter logs (selection, recorded in the meta file). Income refers to the calendar year before
          the survey; the value is at the interview.
Types (X1703, public-file grouping): 40 one single-family house -> house; 49 condominium or co-op -> flat; 42-44 duplex
  to fourplex -> other (one small multi-unit building); 41 multiple single-family houses, 45 five or more units, 46
  apartment house of unknown size -> other with x_multi_property true (SPEC 10.22: excluded from main rows). Other
  property types (land, farms, vacation homes, commercial) are not residential lets and are dropped.
Recalled purchase price: X1709 for purchased properties (X1710 = 5) -> x_acq_value, acquisition year X1708 ->
  x_acq_year (SPEC 10.18/10.21 robustness instrument; unindexed, as in es_bde_eff).
Controls: C1 type; C2 type + any loan on the property (X1711 = 1) + acquisition-year band.
Geography: none in the public file (national only); cluster = household (YY1 within the survey year).
Weights: X42001 (revised Fed weight) / 5 per implicate row, carried in weight.

Run from the project root:  py std/adapters/us_scf_hist.py   (build + REPORT)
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

SLUG = 'us_scf_hist'
ADAPTER_VERSION = '1.0 (2026-11-15)'
HIST = Path('D:/Housing Data/us_fed_scf_historical_20261115/raw')
F25 = Path('D:/Housing Data/worldwide_rent_price_20261113/raw/RP113/extracted_s/p25i6.dta')
FILES = {1989: 'scf89s.zip', 1992: 'scf92s.zip', 1995: 'scf95s.zip', 1998: 'scf98s.zip', 2001: 'scf01s.zip',
         2004: 'scf2004s.zip', 2007: 'scf2007s.zip', 2010: 'scf2010s.zip', 2013: 'scf2013s.zip', 2016: 'scf2016s.zip',
         2019: 'scf2019s.zip', 2022: 'scf2022s.zip', 2025: None}
CODEBOOK = {1989: 'codebk89.txt', 1992: 'codebk92.txt', 1995: 'codebk95.txt', 1998: 'codebk98.txt', 2001: 'codebk2001.txt',
            2004: 'codebk2004.txt', 2007: 'codebk2007.txt', 2010: 'codebk2010.txt', 2013: 'codebk2013.txt',
            2016: 'codebk2016.txt', 2019: 'codebk2019.txt', 2022: 'codebk2022.txt', 2025: None}
GROSS_YEARS = {1989, 1992, 1995, 1998, 2001, 2004, 2007, 2010}
SLOTS = {1: '17', 2: '18'}
FIELDS = {'typ': '03', 'share': '05', 'val': '06', 'yr': '08', 'pp': '09', 'gift': '10', 'loan': '11', 'inc_y': '29', 'inc': '30'}
TYPE_MAP = {40: 'house', 49: 'flat', 42: 'other', 43: 'other', 44: 'other', 41: 'other', 45: 'other', 46: 'other'}
MULTI = {41, 45, 46}
TYPE_LABEL = {40: 'one single-family house', 49: 'condominium or co-op', 42: 'duplex to fourplex (public grouping)', 43: 'triplex',
              44: 'fourplex', 41: 'multiple single-family houses', 45: 'five or more units (public grouping)',
              46: 'apartment house, units unknown'}
GEO = ['geo_national']
EXTRA = ['concept_detail', 'respondent_role', 'household_id', 'survey_year', 'x_implicate', 'x_multi_property', 'x_scf_type',
         'x_share_pct', 'x_income_family_share', 'x_acq_value', 'x_acq_year', 'trait_loan', 'trait_acq_band', 'property_slot',
         'source']
DROPS: dict[str, int] = {}
STEPS: dict[str, dict] = {}


def drop(k, n):
    DROPS[k] = DROPS.get(k, 0) + int(n)


def src_path(y):
    return F25 if y == 2025 else HIST / str(y) / FILES[y]


def read_year(y) -> pd.DataFrame:
    p = src_path(y)
    if p.suffix == '.zip':
        z = zipfile.ZipFile(p)
        b = io.BytesIO(z.read(z.namelist()[0]))
    else:
        b = open(p, 'rb')
    with pd.read_stata(b, iterator=True) as it:
        have = {c.lower(): c for c in it.variable_labels().keys()}
    b.seek(0)
    idv = [have[k] for k in (('y1', 'yy1') if 'y1' in have else ('x1', 'xx1'))]
    want = idv + [have['x42001']] + [have[f'x{s}{f}'] for s in SLOTS.values() for f in FIELDS.values()]
    d = pd.read_stata(b, columns=want, convert_categoricals=False)
    d.columns = [c.lower() for c in d.columns]
    d = d.rename(columns={'x1': 'y1', 'xx1': 'yy1'})
    return d


def wording(y):
    if CODEBOOK[y] is None:
        return 'How much net income did (you/your family) receive? (codebk2025.txt)'
    t = (HIST / str(y) / CODEBOOK[y]).read_text(encoding='latin1')
    for key in ['How much gross income did', 'How much net income did']:
        if key in t:
            return key + ' ... (X1730, ' + CODEBOOK[y] + ')'
    return 'not found'


def build() -> Path:
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    DROPS.clear(); STEPS.clear()
    recs, srcs, words = [], [], {}
    for y in FILES:
        d = read_year(y)
        words[y] = wording(y)
        assert ('gross' in words[y]) == (y in GROSS_YEARS), (y, words[y])
        d['imp'] = (d.y1 - 10 * d.yy1).round().astype(int)
        st = {'households': int(d.yy1.nunique()), 'implicate_rows': len(d)}
        for k, s in SLOTS.items():
            g = {n: d[f'x{s}{c}'].astype(float) for n, c in FIELDS.items()}   # float: int32 products overflow
            t = g['typ'].fillna(0).astype(int)
            res = t.isin(list(TYPE_MAP))
            st[f'slot{k}: residential rental types (implicate rows)'] = int(res.sum())
            drop(f'{y} slot {k}: grid property not a residential rental type (land, farm, vacation, commercial, other)', ((t != 0) & ~res).sum())
            X = pd.DataFrame({'yy1': d.yy1.astype(int), 'imp': d.imp, 'w': d.x42001 / 5, 'typ': t, 'share': g['share'],
                              'val': g['val'], 'acq_y': g['yr'], 'pp': g['pp'], 'gift': g['gift'], 'loan': g['loan'],
                              'inc_y': g['inc_y'], 'inc': g['inc']})[res.values]
            X['slot'] = k
            okshare = X.share > 0
            inc_ok = (X.inc_y == 1) & (X.inc > 0) & okshare
            val_ok = X.val > 0
            st[f'slot{k}: income received and positive'] = int(inc_ok.sum())
            st[f'slot{k}: value positive'] = int(val_ok.sum())
            st[f'slot{k}: both'] = int((inc_ok & val_ok).sum())
            drop(f'{y} slot {k}: no income received in the reference year (X{s}29 != 1)', (X.inc_y != 1).sum())
            drop(f'{y} slot {k}: income received but amount zero or nothing (X{s}30 <= 0)', ((X.inc_y == 1) & (X.inc <= 0)).sum())
            drop(f'{y} slot {k}: value missing or zero', (~val_ok).sum())
            for side, m in [('rent', inc_ok), ('price', val_ok)]:
                Z = X[m.values].copy()
                Z['side'] = side
                Z['year'] = y
                recs.append(Z)
        STEPS[str(y)] = st
        srcs.append({'year': y, 'path': str(src_path(y)), 'bytes': src_path(y).stat().st_size, 'sha256': file_sha256(src_path(y)),
                     'x1730_wording': words[y]})
        print(y, st, flush=True)
    df = pd.concat(recs, ignore_index=True)
    gross = df.year.isin(GROSS_YEARS)
    rent = df.side == 'rent'
    concept = np.where(rent, np.where(gross, 'landlord_reported', 'landlord_net_income'), 'self_report')
    detail = np.where(rent, np.where(gross, 'X1730 gross income from the property before deductions (1989-2010 wording), x 10000 / X1705',
                                     'X1730 net income from the property (2013-2025 wording), x 10000 / X1705'),
                      'X1706 value of the whole property (what it would bring if sold today)')
    value = np.where(rent, df.inc * 10000 / df.share, df.val).astype(float)
    acq = df.acq_y.where(df.acq_y > 1900)
    band = pd.cut(acq, [0, 1969, 1979, 1989, 1999, 2009, 2100], labels=['<1970', '1970s', '1980s', '1990s', '2000s', '2010+']).astype(object)
    out = pd.DataFrame({
        'dataset': SLUG,
        'obs_id': 'US:' + df.year.astype(str) + ':' + df.yy1.astype(str) + ':p' + df.slot.astype(str) + ':i' + df.imp.astype(str) + ':' + df.side,
        'object_id': 'US:' + df.year.astype(str) + ':' + df.yy1.astype(str) + ':p' + df.slot.astype(str),
        'object_level': 'survey_dwelling',
        'side': df.side, 'concept': concept,
        'date': pd.to_datetime(df.year.astype(str) + '-01-01'),
        'period': df.year.astype(str),
        'value_nominal': value,
        'deposit_nominal': np.nan, 'value_real': np.nan, 'currency': 'USD',
        'type': df.typ.map(TYPE_MAP),
        'floor_area_m2': np.nan, 'bedrooms': np.nan, 'rooms': np.nan, 'built_year': np.nan, 'floor_level': np.nan,
        'flag_regulated': False, 'flag_social': False, 'flag_nonstandard_let': False,
        'geo_national': 'US',
        'weight': df.w.astype(float),
        'wave': df.year.astype(str),
        'concept_detail': detail,
        'respondent_role': 'landlord',
        'household_id': df.year.astype(str) + ':' + df.yy1.astype(str),
        'survey_year': df.year.astype(int),
        'x_implicate': df.imp.astype(int),
        'x_multi_property': df.typ.isin(MULTI).values,
        'x_scf_type': df.typ.map(lambda c: f'{c} {TYPE_LABEL.get(c, "")}'),
        'x_share_pct': df.share / 100.0,
        'x_income_family_share': np.where(rent, df.inc, np.nan),
        'x_acq_value': np.where(~rent & (df.gift == 5) & (df.pp > 0), df.pp, np.nan),
        'x_acq_year': acq.values,
        'trait_loan': np.where(df.loan == 1, 'loan', 'no loan'),
        'trait_acq_band': pd.Series(band).fillna('na').values,
        'property_slot': df.slot.astype(float),
        'source': df.year.map(lambda y: src_path(y).name),
    })
    out['new_build'] = pd.array([pd.NA] * len(out), dtype='boolean')
    out['flag_renewal'] = pd.array([pd.NA] * len(out), dtype='boolean')
    out['cluster'] = out.household_id
    for b in ['band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5']:
        out[b] = None
    n = len(out); out = out.drop_duplicates('obs_id')
    drop('duplicate obs_id after harmonisation', n - len(out))
    cfg = load_config(SLUG)
    out, band_info = attach_bands(out, SLUG, cfg['admin_levels'])
    cols = list(dict.fromkeys(c for c in list(SCHEMA) + GEO + EXTRA if c in out.columns))
    out = out[cols]
    for c in ['obs_id', 'object_id', 'type', 'cluster', 'wave', 'concept_detail', 'respondent_role', 'household_id', 'x_scf_type',
              'trait_loan', 'trait_acq_band', 'source'] + GEO + [f'band_B{k}' for k in range(1, 6)]:
        out[c] = out[c].astype('string')
    status = validate_records(out, cfg)
    out.to_parquet(RECORDS_DIR / f'{SLUG}.parquet', index=False)
    p = RECORDS_DIR / f'{SLUG}.parquet'
    meta = {'slug': SLUG, 'adapter_version': ADAPTER_VERSION, 'built': datetime.now().isoformat(timespec='seconds'),
            'records': str(p), 'records_sha256': file_sha256(p), 'validation': status, 'bands': band_info, 'rows': int(len(out)),
            'rows_by_side_concept_year_implicate1': {f'{a}|{b}|{c}': int(k) for (a, b, c), k in
                                                     out[out.x_implicate == 1].groupby(['side', 'concept', 'period']).size().items()},
            'steps_by_year_implicate_rows': STEPS, 'dropped_implicate_rows': DROPS, 'x1730_wording': words, 'sources': srcs,
            'cpi': 'std/cpi/USA.csv exists but value_real is left null: within-year estimands do not need it'}
    (RECORDS_DIR / f'{SLUG}_meta.json').write_text(json.dumps(meta, indent=1, default=str), encoding='utf-8')
    print(status['errors'], status['warnings'][:4])
    print(f'wrote {p} ({len(out):,} rows)')
    return p


def report():
    p = RECORDS_DIR / f'{SLUG}.parquet'
    r = pd.read_parquet(p)
    meta = json.loads((RECORDS_DIR / f'{SLUG}_meta.json').read_text(encoding='utf-8'))
    r1 = r[r.x_implicate == 1]
    L = []; A = L.append
    A(f'# Adapter report: {SLUG} ({datetime.now():%d %B %Y}, adapter v{ADAPTER_VERSION})\n')
    A(f'Adapter `std/adapters/{SLUG}.py`, config `std/configs/{SLUG}.json`, registry `data_registry/{SLUG}.yaml`. Records `{p.as_posix()}` '
      f'({len(r):,} rows over five implicates; {len(r1):,} in implicate 1), sha256 {meta["records_sha256"][:12]}... Validation errors: {meta["validation"]["errors"]}.\n')
    A('## Sources and the income question by wave\n')
    A('| year | file | bytes | sha256 | X1730 wording | rent concept |\n|---|---|---:|---|---|---|')
    for s in meta['sources']:
        A(f'| {s["year"]} | {Path(s["path"]).name} | {s["bytes"]:,} | {s["sha256"][:16]}... | {s["x1730_wording"]} | '
          f'{"landlord_reported (gross)" if s["year"] in GROSS_YEARS else "landlord_net_income (net)"} |')
    A('\nThe 1989-2010 codebooks ask gross income from the property ("INCOME BEFORE ANY DEDUCTIONS FOR LOANS, TAXES, OR OTHER EXPENSES" printed under the question in 2007 and 2010; the 1989 and 1992 question texts say "gross income"); 2013-2025 ask net income. The two are separate concepts (SPEC 12.10).\n')
    A('## Records (implicate 1) by year, side and concept\n')
    t = r1.groupby(['period', 'side', 'concept']).size().unstack(['side', 'concept']).fillna(0).astype(int)
    A('| year | ' + ' | '.join(f'{a} {b}' for a, b in t.columns) + ' |\n|---|' + '---:|' * t.shape[1])
    for y, row in t.iterrows():
        A(f'| {y} | ' + ' | '.join(f'{v:,}' for v in row.values) + ' |')
    A('\n## Records by type (implicate 1)\n')
    t = r1.groupby(['side', 'x_scf_type']).size().unstack(0).fillna(0).astype(int)
    A('| X1703 type | ' + ' | '.join(t.columns) + ' |\n|---|' + '---:|' * t.shape[1])
    for k, row in t.iterrows():
        A(f'| {k} | ' + ' | '.join(f'{v:,}' for v in row.values) + ' |')
    A('\n## Dropped (implicate rows, all five implicates)\n')
    agg = {}
    for k, v in meta['dropped_implicate_rows'].items():
        key = k.split(': ', 1)[-1] if ': ' in k else k
        agg[key] = agg.get(key, 0) + v
    for k, v in agg.items():
        A(f'- {k}: {v:,}')
    A('\n## Same-property pairs (implicate 1)\n')
    R = r1[r1.side == 'rent'][['object_id', 'concept', 'type', 'value_nominal', 'period', 'x_multi_property']]
    P = r1[r1.side == 'price'][['object_id', 'value_nominal']]
    M = R.merge(P, on='object_id', suffixes=('_r', '_p'))
    A('| concept | type | multi-property | pairs | median rent/value |\n|---|---|---|---:|---:|')
    for (c, ty, mp), g in M.groupby(['concept', 'type', 'x_multi_property']):
        A(f'| {c} | {ty} | {mp} | {len(g):,} | {np.median(g.value_nominal_r / g.value_nominal_p):.3f} |')
    A('\nInstruments: none of the same property (each property observed once; no panel used). The recalled purchase price of purchased '
      'properties (x_acq_value, unindexed) is a robustness instrument only (SPEC 10.18).\n')
    A('## Descriptive slope (sanity check only, not a result)\n')
    A('OLS of ln annual income on ln value within year, implicate 1, single-property types (house, flat, 2-4 units), no trim:\n')
    A('| concept | type | slope | N |\n|---|---|---:|---:|')
    for c in ['landlord_reported', 'landlord_net_income']:
        for ty in ['house', 'flat', 'other', 'all']:
            g = M[(M.concept == c) & ~M.x_multi_property & ((M.type == ty) if ty != 'all' else True)]
            if len(g) < 30: continue
            y = np.log(g.value_nominal_r.values); x = np.log(g.value_nominal_p.values)
            gi = pd.factorize(g.period)[0]
            dm = lambda v: v - (np.bincount(gi, v) / np.bincount(gi))[gi]
            yd, xd = dm(y), dm(x)
            A(f'| {c} | {ty} | {(xd * yd).sum() / (xd * xd).sum():.3f} | {len(g):,} |')
    A('\n## Problems and judgement calls\n')
    A('- The coordinator brief described SCF property income as net. The codebooks show gross income for 1989-2010 and net income for 2013-2025, so the 1989-2010 rows are a gross landlord-income concept (landlord_reported, comparable in kind to EFF and WAS landlord rents) and 2013-2025 rows are landlord_net_income, estimated only as separate concept rows.')
    A('- Gross income is the family\'s receipt in the previous calendar year and may reflect vacancy, part-year letting or a share of the property; it is scaled to the whole property by the ownership share. Properties without income or with zero income are excluded (selection).')
    A('- The public file groups unit counts (from 1995: 42 = 2-4 units, 45 = 5+); multi-unit buildings (41, 45, 46) are flagged x_multi_property and excluded from main rows (SPEC 10.22).')
    A('- No geography in the public file: all comparisons are within year (national x period), clustered by household; no B1-B4 band; E3 and E4 impossible.')
    A('- Single observation of each property: E1 is OLS only; the reverse slope is OLS; the recalled purchase price gives a robustness IV only.')
    A('- 1983 and 1986 files and the panels are not used in v1.')
    (Path(__file__).with_name(f'{SLUG}_REPORT.md')).write_text('\n'.join(L) + '\n', encoding='utf-8')
    print('report written')


if __name__ == '__main__':
    build()
    report()
