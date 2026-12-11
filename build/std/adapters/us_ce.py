# Adapter: US Consumer Expenditure Interview Survey, public-use microdata (SPEC v1 sections 2, 9, 10). Tier 2.
#
# Object: the consumer unit's home (CU = CUID; object_level survey_dwelling). Up to four quarterly interviews per CU in the
#   PUMD; each interview of an owner CU gives one rent record and one price record:
#   rent  = 12 x RENTEQVX (FMLI; "If someone were to rent your home today, how much do you think it would rent for monthly,
#           unfurnished and without utilities?"), concept owner_hypothetical;
#   price = PROPVALX of the home the CU lives in (OWNYI/OWNYB = 100, ALCNO = 0; OPI from 2007, else OPB), concept
#           self_report ("approximate value property would sell for on today's market").
#   Interviews before 2007Q2 carried the bounding-interview value forward (Garner and Short 2009, fn. 12), so for those
#   interviews only the CU's first PUMD interview keeps a price record (later carried-forward copies are dropped and
#   counted); from 2007Q2 the value is re-asked each interview and every interview keeps its price record.
# Wave = interview number (last digit of NEWID); the engine's other-wave instrument is another interview of the same CU.
# Raw files: D:/Housing Data/us_bls_ce/raw/zips/intrvw05-25.zip, extracted read-only (FMLI, OPB, OPI CSVs only) to
#   D:/Housing Analysis/STD_20261114/raw_extract/us_ce/<zip>/ (step extract()).
# Run from the project root: py std/adapters/us_ce.py
from __future__ import annotations
import json, re, sys, zipfile, warnings
warnings.filterwarnings('ignore', category=FutureWarning)
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from us_rhfs2024 import cm, empty_records, finish, pairs, within_ols, standard, md_counts, ledger_rows, sources_sha  # noqa: E402

SLUG = 'us_ce'
VERSION = '1.0 (2026-11-14)'
ZIPS = Path('D:/Housing Data/us_bls_ce/raw/zips')
EXT = Path('D:/Housing Analysis/STD_20261114/raw_extract/us_ce')
FMLI_KEEP = ['NEWID', 'CUID', 'QINTRVYR', 'QINTRVMO', 'CUTENURE', 'RENTEQVX', 'RENT_QVX', 'FINLWT21', 'REGION', 'STATE', 'PSU',
             'POPSIZE', 'BLS_URBN', 'BUILDING', 'ROOMSQ', 'BEDROOMQ', 'BATHRMQ', 'HLFBATHQ', 'YRBUILT', 'YRBUILT_', 'BUILT',
             'BUILT_', 'UNISTRQ']
BUILDING_TYPE = {'01': 'house', '02': 'house', '03': 'house', '04': 'house', '05': 'flat', '06': 'flat', '07': 'flat', '08': 'flat',
                 '09': 'other', '10': 'other', '11': 'other'}


def extract():
    EXT.mkdir(parents=True, exist_ok=True)
    for z in sorted(ZIPS.glob('intrvw*.zip')):
        zz = zipfile.ZipFile(z)
        for i in zz.infolist():
            n = Path(i.filename).name.lower()
            if re.match(r'^(fmli\d{3}x?|opb\d\d|opi\d\d)\.csv$', n):
                t = EXT / z.stem / n
                if t.exists() and t.stat().st_size == i.file_size:
                    continue
                t.parent.mkdir(exist_ok=True)
                with zz.open(i) as s, open(t, 'wb') as d:
                    d.write(s.read())


def load():
    fm, files_used = [], []
    seen_q = set()
    rel = sorted(p for p in EXT.iterdir() if p.is_dir())
    # non-x quarter files first; an x file is used only for a quarter no release carries without the x (2005Q1)
    nonx = {f.stem: f for r in rel for f in r.glob('fmli*.csv') if not f.stem.endswith('x')}
    xs = {f.stem[:-1]: f for r in rel for f in r.glob('fmli*x.csv')}
    use = dict(nonx)
    for q, f in xs.items():
        if q not in use:
            use[q] = f
    for q in sorted(use):
        f = use[q]
        d = pd.read_csv(f, dtype=str, usecols=lambda c: c.upper() in FMLI_KEEP)
        d.columns = [c.upper() for c in d.columns]
        d['FILE'] = f.parent.name + '/' + f.name
        fm.append(d); files_used.append(f)
    fm = pd.concat(fm, ignore_index=True)
    ndup = int(fm.duplicated('NEWID').sum())
    fm = fm.drop_duplicates('NEWID')
    opb, opi = [], []
    for r in rel:
        for f in r.glob('opb*.csv'):
            b = pd.read_csv(f, dtype=str); b.columns = [c.upper() for c in b.columns]
            b = b[(b.OWNYB == '100') & (b.ALCNO == '0')]
            opb.append(b[[c for c in ['NEWID', 'PROPTYPE', 'PROPVALX', 'PROP_ALX'] if c in b]]); files_used.append(f)
        for f in r.glob('opi*.csv'):
            i = pd.read_csv(f, dtype=str); i.columns = [c.upper() for c in i.columns]
            i = i[(i.OWNYI == '100') & (i.ALCNO == '0')]
            opi.append(i[[c for c in ['NEWID', 'RNTEQVX', 'RNTEQVX_', 'PROPVALX', 'PROP_ALX'] if c in i]]); files_used.append(f)
    opb = pd.concat(opb, ignore_index=True).drop_duplicates('NEWID').rename(columns={'PROPVALX': 'VAL_B', 'PROP_ALX': 'VALF_B'})
    opi = pd.concat(opi, ignore_index=True).drop_duplicates('NEWID').rename(columns={'PROPVALX': 'VAL_I', 'PROP_ALX': 'VALF_I'})
    d = fm.merge(opb, on='NEWID', how='left').merge(opi, on='NEWID', how='left')
    return d, ndup, files_used


def num(s):
    return pd.to_numeric(s, errors='coerce')


def build() -> Path:
    extract()
    d, ndup_newid, files_used = load()
    dropped = {'FMLI rows repeating a NEWID already read (x-file overlap)': ndup_newid}
    n_raw = len(d)
    for c in ['QINTRVYR', 'QINTRVMO', 'CUTENURE', 'RENTEQVX', 'FINLWT21']:
        d[c] = num(d[c])
    d['CUID'] = d['CUID'].fillna(d.NEWID.str[:-1]).astype(str).str.strip()
    d['INT'] = d.NEWID.str[-1]
    d['date'] = pd.to_datetime(dict(year=d.QINTRVYR.astype(int), month=d.QINTRVMO.astype(int), day=1))
    # CU ids are reused across decades: split a CUID whose interviews span more than 15 months
    d = d.sort_values(['CUID', 'date'])
    gap = d.groupby('CUID').date.diff().dt.days.fillna(0)
    d['spell'] = (gap > 460).groupby(d.CUID).cumsum()
    d['obj'] = 'CU' + d.CUID + np.where(d.spell > 0, 's' + d.spell.astype(str), '')
    owners = d.CUTENURE.isin([1, 2, 3])
    dropped['interviews of non-owner CUs (CUTENURE 4-6 or missing; renters have no value)'] = int((~owners).sum())
    d = d[owners].reset_index(drop=True)
    # dwelling traits: fill within CU when blank in an interview
    for c in ['BUILDING', 'ROOMSQ', 'BEDROOMQ', 'BATHRMQ', 'HLFBATHQ', 'UNISTRQ', 'PROPTYPE']:
        if c not in d: d[c] = np.nan
        d[c] = d[c].astype(object).replace({'.': np.nan, '': np.nan})
    yb = pd.Series(np.nan, index=d.index)
    for v in ['YRBUILT', 'BUILT']:
        if v in d:
            yb = yb.fillna(num(d[v]).where(d[v + '_'] == 'D'))
    d['YB'] = yb.where((yb > 1700) & (yb < 2030))
    for c in ['BUILDING', 'ROOMSQ', 'BEDROOMQ', 'BATHRMQ', 'HLFBATHQ', 'UNISTRQ', 'PROPTYPE', 'YB']:
        d[c] = d.groupby('obj')[c].ffill()
        d[c] = d.groupby('obj')[c].bfill()
    for c in ['STATE', 'PSU', 'REGION', 'POPSIZE', 'BLS_URBN']:
        d[c] = d[c].astype(str).str.strip().replace({'': None, 'nan': None, '.': None}) if c in d else None
    # rent and value with flags (D = valid; T topcoded, F imputed, V imputed and topcoded)
    d['rent_flag'] = np.where(d.RENT_QVX.eq('T') | d.RNTEQVX_.isin(['T', 'V']), 'T', np.where(d.RNTEQVX_.isin(['F']), 'F', 'D'))
    use_i = d.VAL_I.notna() & (d.VAL_I.astype(str).str.strip() != '')
    d['VAL'] = num(np.where(use_i, d.VAL_I, d.VAL_B))
    d['VALF'] = np.where(use_i, d.VALF_I, d.VALF_B)
    d['val_src'] = np.where(use_i, 'OPI', np.where(d.VAL_B.notna(), 'OPB', None))
    # carried-forward values before 2007Q2: keep the price record of the CU's first PUMD interview only
    pre = d.date < pd.Timestamp('2007-04-01')
    first = d.groupby('obj').date.transform('min') == d.date
    d['carried'] = pre & ~first
    # traits / geography fields
    n = len(d)
    b = empty_records(n)
    b['dataset'] = SLUG
    b['object_id'] = d.obj.values
    b['object_level'] = 'survey_dwelling'
    b['date'] = d.date.values
    b['period'] = cm.period_from_date(d.date).values
    b['currency'] = 'USD'
    bl = d.BUILDING.astype(str).str.zfill(2)
    b['type'] = bl.map(BUILDING_TYPE).values
    b['bedrooms'] = num(d.BEDROOMQ).clip(upper=5).values
    b['rooms'] = num(d.ROOMSQ).clip(upper=10).values
    b['built_year'] = d.YB.values
    b['new_build'] = pd.array([pd.NA] * n, dtype='boolean')
    for f in ['flag_regulated', 'flag_social', 'flag_nonstandard_let']:
        b[f] = False
    b['flag_renewal'] = pd.array([pd.NA] * n, dtype='boolean')
    b['weight'] = d.FINLWT21.values
    b['wave'] = ('int' + d.INT).values
    b['cluster'] = d.obj.values
    st = d.STATE.where(d.STATE.notna(), None)
    b['geo_state'] = st.map(lambda s: None if s is None else str(int(float(s))).zfill(2)).values
    psu = d.PSU.where(d.PSU.notna(), None)
    b['geo_psu'] = psu.values
    b['geo_psu_2006'] = psu.where(psu.astype(str).str.match(r'^\d{4}$'), None).values
    b['geo_psu_2020'] = psu.where(psu.astype(str).str.match(r'^S\d\d[A-Z]$'), None).values
    reg = d.REGION.where(d.REGION.isin(['1', '2', '3', '4']), None)
    b['geo_census_region'] = reg.values
    b['geo_national'] = 'US'
    fine = np.where(psu.notna(), 'P' + psu.astype(str),
                    np.where(st.notna(), 'S' + b['geo_state'].astype(str) + 'u' + d.BLS_URBN.astype(str),
                             np.where(reg.notna(), 'R' + reg.astype(str) + 'p' + d.POPSIZE.astype(str) + 'u' + d.BLS_URBN.astype(str), None)))
    b['geo_fine'] = fine
    b['x_fine_level'] = np.where(psu.notna(), 'PSU', np.where(st.notna(), 'state x urban', np.where(reg.notna(), 'region x popsize x urban', 'none')))
    b['building'] = bl.where(d.BUILDING.notna(), None).values
    b['rooms_c'] = num(d.ROOMSQ).clip(upper=10).astype('Int64').astype(str).replace('<NA>', None).values
    b['baths_c'] = num(d.BATHRMQ).clip(upper=4).astype('Int64').astype(str).replace('<NA>', None).values
    b['half_c'] = num(d.HLFBATHQ).clip(upper=2).astype('Int64').astype(str).replace('<NA>', None).values
    b['units_in_structure'] = d.UNISTRQ.astype(object).where(d.UNISTRQ.notna(), None).values
    b['built_band'] = pd.cut(d.YB, [0, 1919, 1939, 1959, 1979, 1989, 1999, 2009, 3000],
                             labels=['<1920', '1920-39', '1940-59', '1960-79', '1980-89', '1990-99', '2000-09', '2010+']).astype(str).replace('nan', None).values
    b['condo_coop'] = d.PROPTYPE.astype(object).where(d.PROPTYPE.notna(), None).values
    b['x_newid'] = d.NEWID.values
    b['x_file'] = d.FILE.values
    b['x_popsize'] = d.POPSIZE.values
    b['x_urban'] = d.BLS_URBN.values
    b['x_cutenure'] = d.CUTENURE.values
    # rent records
    rv = d.RENTEQVX
    r_ok = rv.notna() & (rv > 0)
    dropped['owner interviews: RENTEQVX missing or zero'] = int((~r_ok).sum())
    r_flag_bad = r_ok & (d.rent_flag != 'D')
    dropped['rent: topcoded (T/V) or imputed (F), not a reported value'] = int(r_flag_bad.sum())
    r_floor = r_ok & ~r_flag_bad & (rv < 50)
    dropped['rent: below USD 50 a month (gross-error floor of the ledger build)'] = int(r_floor.sum())
    kr = (r_ok & ~r_flag_bad & ~r_floor).values
    R = b[kr].copy()
    R['side'] = 'rent'; R['concept'] = 'owner_hypothetical'; R['value_nominal'] = 12 * rv[kr].values
    R['obs_id'] = 'R' + d.NEWID[kr].values
    R['x_value_source'] = 'FMLI RENTEQVX x 12'
    R['x_value_carried_forward'] = False
    # price records
    pv = d.VAL
    p_ok = pv.notna() & (pv > 0)
    dropped['owner interviews: home value missing or zero'] = int((~p_ok).sum())
    p_flag_bad = p_ok & ~pd.Series(d.VALF, index=d.index).eq('D')
    dropped['value: topcoded (T/V) or imputed (F), not a reported value'] = int(p_flag_bad.sum())
    p_floor = p_ok & ~p_flag_bad & (pv < 5000)
    dropped['value: below USD 5,000 (gross-error floor of the ledger build)'] = int(p_floor.sum())
    p_carr = p_ok & ~p_flag_bad & ~p_floor & d.carried
    dropped['value: carried-forward copy before 2007Q2 (only the first PUMD interview of the CU kept)'] = int(p_carr.sum())
    kp = (p_ok & ~p_flag_bad & ~p_floor & ~d.carried).values
    P = b[kp].copy()
    P['side'] = 'price'; P['concept'] = 'self_report'; P['value_nominal'] = pv[kp].values
    P['obs_id'] = 'P' + d.NEWID[kp].values
    P['x_value_source'] = d.val_src[kp].values
    P['x_value_carried_forward'] = (d.date[kp] < pd.Timestamp('2007-04-01')).values   # value collected at the bounding interview
    df = pd.concat([R, P], ignore_index=True)
    srcs = sources_sha(sorted(ZIPS.glob('intrvw*.zip')))
    out, meta = finish(df, SLUG, 'USA', VERSION, srcs, dropped,
                       {'fmli_rows_read': n_raw, 'files_used': [str(f) for f in files_used],
                        'extract_dir': str(EXT),
                        'note': 'owners only; rent owner_hypothetical, price self_report; interviews 2005Q1-2026Q1'})
    print('wrote', out, meta['rows'], meta['rows_by_side_concept'])
    report(pd.read_parquet(out), meta)
    return out


def report(df: pd.DataFrame, meta: dict):
    cfg = cm.load_config(SLUG)
    S = pairs(df, cfg)
    S['yr'] = pd.to_datetime(S.date_r).dt.year
    eras = {'2005Q1-2007Q1 (value carried forward)': S.yr.lt(2007) | (S.yr.eq(2007) & (pd.to_datetime(S.date_r).dt.month < 4)),
            '2007Q2-2020Q1': (pd.to_datetime(S.date_r) >= '2007-04-01') & (pd.to_datetime(S.date_r) < '2020-04-01'),
            '2020Q2-2026Q1': pd.to_datetime(S.date_r) >= '2020-04-01'}
    res = []
    for cell in ['geo_fine', 'geo_psu', 'geo_state', 'geo_census_region', 'geo_national']:
        res.append((f'all owners, within {cell} x quarter', within_ols(S, cell)))
    for k, m in eras.items():
        res.append((f'{k}, within geo_fine x quarter', within_ols(S[m], 'geo_fine')))
    for t in ['house', 'flat']:
        res.append((f'type {t}, within geo_fine x quarter', within_ols(S[S.type == t], 'geo_fine')))
    res.append(('all owners, within geo_fine x quarter, + C1 (bedrooms, building)', within_ols(S, 'geo_fine', controls=cfg['controls']['C1'])))
    res.append(('all owners, within geo_fine x quarter, + C2', within_ols(S, 'geo_fine', controls=cfg['controls']['C2'])))
    # within-year cells (closer to the ledger, which uses cell x year)
    S2 = S.copy(); S2['period'] = S2.period.str[:4]
    res.append(('all owners, within geo_fine x year (ledger cell)', within_ols(S2, 'geo_fine')))
    res.append(('2020Q2-2026Q1, within geo_fine x year, + C2', within_ols(S2[eras['2020Q2-2026Q1']], 'geo_fine', controls=cfg['controls']['C2'])))
    obj_pairs = S.groupby('object_id').size()
    led = ledger_rows('us_ce', lambda L: L[L.comparison.astype(str).str.contains('within finest cell') & L.noise_correction.eq('none')
                                           & L.trim.astype(str).str.startswith('pct')])
    fine_lv = df[df.side == 'rent'].x_fine_level.value_counts().to_dict()
    txt = f"""# Adapter report: us_ce (14 November 2026, adapter {VERSION})

Adapter `std/adapters/us_ce.py`, config `std/configs/us_ce.json`. Records `{meta['records']}` ({meta['rows']:,} rows, sha256 {meta['records_sha256'][:12]}...), meta `us_ce_meta.json`.
Validated with `std/common.py` `validate_records`: errors {meta['validation']['errors'] or 'none'}. Warnings: {'; '.join(meta['validation']['warnings'])}.

## Sources
- `D:/Housing Data/us_bls_ce/raw/zips/intrvw05.zip` ... `intrvw25.zip` (21 annual Interview PUMD releases; bytes and SHA-256 of each in the meta file, matching `SHA256SUMS.txt`). The FMLI, OPB and OPI CSVs were extracted read-only to `{EXT}` (the zips and `raw/extracted/` were not touched).
- Quarter files used: the non-`x` FMLI file of every quarter 2005Q2-2026Q1, plus `fmli051x` for 2005Q1 (no release carries 2005Q1 without the `x`). {meta['dropped']['FMLI rows repeating a NEWID already read (x-file overlap)']:,} rows repeating an already-read NEWID dropped. FMLI rows read: {meta['fmli_rows_read']:,}.
- Note: `fmli254.csv` (2025Q4) is about a third of the size of the other quarter files (4.5 MB against 14 MB); counts per quarter below show it.

## Harmonisation
- Object: the CU's home, `object_id` = CUID (a CUID whose interviews are more than 15 months apart is split into spells; CU ids recur across decades). Unit of observation: one CU-interview. `wave` = interview number (last digit of NEWID).
- Owners: CUTENURE 1-3. Renters (CUTENURE 4) are not in the records: they have no value, and their rent is a quarterly expenditure, not a dwelling rent question (registry).
- Rent: concept `owner_hypothetical`, 12 x FMLI RENTEQVX. Kept only when reported (FMLI RENT_QVX not T; OPI RNTEQVX_ not T/F/V) and at least USD 50 a month.
- Price: concept `self_report`, PROPVALX of the home (OWNYI or OWNYB = 100, ALCNO = 0), OPI where present (2007 on), else OPB (2005-2007). Kept only with flag D (not topcoded, not imputed) and at least USD 5,000.
- Carried-forward values: before 2007Q2 the value was collected at the bounding interview and carried forward, so only the CU's first PUMD interview before 2007Q2 keeps a price record (`x_value_carried_forward` = True on those records); later carried-forward copies are dropped and counted. Rent records of every interview are kept. Effect: in 2005Q1-2007Q1 the engine forms one pair per CU and the price record cannot serve as another-wave instrument of itself.
- Geography: `geo_psu` (PSU code as published: 4-digit codes 2006-2014 in `geo_psu_2006`, S-codes from 2015 in `geo_psu_2020`), `geo_state` (2-digit FIPS), `geo_census_region`, `geo_national`. `geo_fine` = PSU if identified, else state x urban/rural, else region x population size x urban/rural (the ledger's finest cell; not a geographic unit). Suppressed codes are never a category. Rent records by finest level: {json.dumps(fine_lv)}.
- Bands: from `std/geo/us_ce_units.parquet`: B4 = state, B5 = national. No B1-B3 level (PSUs are metros of 0.4-20 million).
- Type: BUILDING 01-04 `house`, 05-08 `flat`, 09-11 `other`. Between April 2013 and July 2015 code 11 also includes single-family detached houses (dictionary), so `other` is inflated in those quarters.
- Traits: `bedrooms` (BEDROOMQ, top 5), `rooms` (ROOMSQ, top 10; not in the 2024-25 files), `built_year` (YRBUILT to 2010, BUILT from 2011, flag D), filled within CU. Control fields: `building` (BUILDING code), `rooms_c`, `baths_c`, `half_c`, `units_in_structure` (UNISTRQ), `built_band`, `condo_coop` (OPB PROPTYPE), all categorical with a missing category.
- Weight: FINLWT21. Cluster: record field `cluster` = the CU (see Decisions). value_real: `std/cpi/USA.csv`.

## Rows
{md_counts(df, ['side', 'concept', 'type'])}

Rows by year and side:
{md_counts(df.assign(year=df.period.str[:4]), ['year'], 'side')}

Rent records by quarter in 2024-2026 (check of the short 2025Q4 file):
{md_counts(df[(df.side=='rent') & (df.period >= '2024')], ['period'])}

Dropped (counts of owner interviews unless stated): {json.dumps(meta['dropped'], indent=None)}

## Same-object pairs and instruments
- Same-interview pairs (rent and value of the same CU-interview; the engine pairs each rent record with the nearest price record of the CU within 365 days, which is the same interview whenever both are present): {len(S):,} pairs from {S.object_id.nunique():,} CUs (pairs per CU: {obj_pairs.value_counts().sort_index().to_dict()}).
- Other-wave price instrument available (another interview's value of the same CU): {int(S.has_price_other_wave.sum()):,} pairs. Other-wave rent instrument: {int(S.has_rent_other_wave.sum()):,} pairs. Both: {int((S.has_price_other_wave & S.has_rent_other_wave).sum()):,}.
- By era: """ + '; '.join(f"{k}: {int(m.sum()):,} pairs, {int((S.has_price_other_wave & m).sum()):,} with an other-interview value" for k, m in eras.items()) + f""".
- The other interview is the same respondent within about one year (correlated reporting error, heaping); SPEC 3.4 names another wave of the same dwelling as the survey instrument, and it is all the CE offers.

## Sanity check (descriptive OLS of ln rent on ln value within cell x period, unweighted, 1/99 percentile trim within period x type over all pairs; not a result)
| sample and cell | N | slope | SE (CU-clustered) | cells |
|---|---|---|---|---|
""" + '\n'.join(f"| {k} | {v['N']:,} | {v['slope']} | {v.get('se_object_cluster', '')} | {v.get('cells', '')} |" for k, v in res) + f"""

## Comparison with results/ledger/us_ce.csv (within finest cell x year, OLS, percentile trim)
{led}

The ledger (intl/survey_ladder_c/ce_ladder.py) uses the same flags, floors and finest cell, survey weights (WLS), cell x year and periods 2005-06 / 2007-19 / 2020-23 / 2024-25, and keeps every interview in 2005-06 (carried-forward values included). The engine is unweighted, uses cell x quarter and keeps one price record per CU before 2007Q2. The pooled sanity slopes above should sit near the ledger's C0 rows (0.43, 0.48, 0.56).

## Problems
- PSU identified for 0 percent of 2005 interviews and roughly 40-45 percent later; state suppressed for about a tenth (registry, Document_Consistency). "Within PSU" rows are a subsample; `geo_fine` mixes PSU, state x urban and region x size x urban cells.
- No B1-B3 geography; E1 in the SPEC sense (B1 x period) is impossible.
- Topcoded and imputed values are excluded rather than carried with a flag (3-4 percent of values topcoded; 8-14 percent imputed from 2006), which truncates the top of the value distribution.
- Same respondent reports rent and value in the same interview (common reporting style); heaping at multiples of 10,000 and 50,000.

## Decisions for the user
1. Applied (SPEC 10.19, 10.20): cluster = CU, with state-clustered SEs alongside (`geo_state`).
2. Pre-2007Q2 interviews: one price record per CU (implemented) or every interview with the carried-forward value (the ledger's 2005-06 rows). The engine's other-wave instrument would be mechanical under the second choice.
3. Renters' rent (quarterly expenditure, no value) is left out; include it as `tenant_reported` rent-only records only if area estimands (E3) are to compare owners' values with renters' rents.
"""
    (Path(__file__).resolve().parent / f'{SLUG}_REPORT.md').write_text(txt, encoding='utf-8')
    for k, v in res: print(k, v)


if __name__ == '__main__':
    build()
