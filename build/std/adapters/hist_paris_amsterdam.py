# Adapter hist_paris_amsterdam (std/SPEC.md sections 2 and 9): historical same-property rents and sale prices from the
# Eichholtz, Korevaar, Lindenthal and Tallec (2021 RFS) replication package (RP258): Paris sommier foncier registers
# 1800-1943 and Amsterdam auction catalogues 1900-1979. Object = whole property (building).
# Writes D:/Housing Analysis/STD_20261114/records/hist_paris_amsterdam.parquet, hist_paris_amsterdam_meta.json and
# std/adapters/hist_paris_amsterdam_REPORT.md.
#
# Definitions (from the registry and intl/historical/hist_ladder_v2.py, read, not imported):
# - Paris: DataParisAnalysis.csv (deduplicated DataParisInput; Price = PriceMod2, corrected for under-registration).
#   Price records: sale acts vente, adjudication (auction), licitation, liquidation. Rent records: bail (registered
#   lease, concept contract_new) and revenu (rental income declared to the registry, concept landlord_reported).
#   Non-market acts (succession, partage, donation, insuffisance, ...) are dropped. Years 1800-1943 (the paper's span).
# - Amsterdam: DataAmsterdamInput.csv, Plaats == Amsterdam, double entries dropped, years 1900-1979. Each catalogue
#   record can give a rent record (RentAll > 0: lease rent Huur when HW == 0, concept contract_stock (sitting lease);
#   estimated rental value when HW == 1, concept assessed_income) and a price record (executed auction or private sale
#   when Taxatie == 0 and Opgehouden == 0, concept transaction; catalogue appraisal when Taxatie == 1, concept
#   appraisal). Withdrawn lots (Opgehouden == 1, not appraisals) give no price record. Rent and price of the same
#   record share the date, so the engine pairs them at gap 0.
# - Dates: Day/Month/Year with the ladder's fill rule (missing or invalid month -> 1 July; missing day -> the 15th; day
#   past month end -> last day); trait_date_imputed marks filled dates.
# - Period: calendar year (YYYY). Most dates are exact, but observations are sparse (whole buildings over 80-140 years)
#   and quarter x street cells would be almost all singletons; the old ladder used decades.
# - Not used: Paris cadastral tax files (ParisTax*), Paris newspaper offers (DataParisSecondary), Amsterdam repeat-sales
#   file (prices only), Korevaar (2023) rawyields (no property identifier).
# - Geography codes follow std/geo/hist_paris_amsterdam_units.parquet: geo_neighbourhood P_q<quartier> / A_b<buurt>,
#   geo_paris_arrondissement P_a<Arr1>, geo_city Paris / Amsterdam; geo_street P|<street> / A|<street>.
# Run from the project root: py std/adapters/hist_paris_amsterdam.py
from __future__ import annotations
import json, sys, time
from pathlib import Path
import numpy as np
import pandas as pd

H = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(H / 'std'))
from common import (validate_records, load_config, file_sha256, cpi_deflate, attach_bands, RECORDS_DIR, SCHEMA,  # noqa: E402
                    fwl_residuals, ols_slope, iv_ratio, control_matrix, drop_singletons)

ADAPTER_VERSION = '1.0 (2026-11-14)'
SLUG = 'hist_paris_amsterdam'
D = 'D:/Housing Data/worldwide_rent_price_20261113/raw/RP258/extracted/ForReplication/data/'
PARIS = D + 'DataParisAnalysis.csv'
AMS = D + 'DataAmsterdamInput.csv'
GEOC = D + 'geocoded.addresses.amsterdam.csv'
P_SALES = {'vente': 'private sale', 'adjudication': 'auction', 'licitation': 'licitation', 'liquidation': 'liquidation'}
P_RENTS = {'bail': 'contract_new', 'revenu': 'landlord_reported'}
GEO = ['geo_street', 'geo_neighbourhood', 'geo_paris_arrondissement', 'geo_city']
T0 = time.time()


def log(*a):
    print(f'[{time.time() - T0:6.0f}s]', *a, flush=True)


def real_date(Y, M, Dd):
    """Date from year, month, day columns with the ladder's fill rule. Returns (datetime Series, imputed bool array)."""
    Y = pd.to_numeric(Y, errors='coerce')
    M = pd.to_numeric(M, errors='coerce')
    Dd = pd.to_numeric(Dd, errors='coerce')
    M = M.where((M >= 1) & (M <= 12) & (M == M.round()))
    Dd = Dd.where((Dd >= 1) & (Dd <= 31) & (Dd == Dd.round()))
    imputed = (M.isna() | Dd.isna()).to_numpy()
    Dm = Dd.where(M.notna(), 1.0).fillna(15.0)
    Mm = M.fillna(7.0)
    first = pd.to_datetime(pd.DataFrame(dict(year=Y.fillna(1900).astype(int), month=Mm.astype(int), day=1)), errors='coerce')
    Dm = np.minimum(Dm.to_numpy(), first.dt.days_in_month.to_numpy())
    out = first + pd.to_timedelta(Dm - 1, unit='D')
    out[Y.isna().to_numpy()] = pd.NaT
    return out, imputed


def paris(drops):
    q = pd.read_csv(PARIS, low_memory=False)
    n = len(q)
    q = q[q.EntryID.notna()].copy()
    drops['Paris: empty rows in DataParisAnalysis.csv'] = n - len(q)
    n = len(q)
    q = q[q.Year.between(1800, 1943)].copy()
    drops['Paris: act year outside 1800-1943'] = n - len(q)
    n = len(q)
    q = q[q.SaleType.isin(list(P_SALES) + list(P_RENTS))].copy()
    drops['Paris: non-market or other acts (succession, partage, donation, insuffisance, ...)'] = n - len(q)
    n = len(q)
    q = q[q.Price > 0].copy()
    drops['Paris: price or rent missing or non-positive'] = n - len(q)
    q['date'], q['imp'] = real_date(q.Year, q.Month, q.Day)
    isr = q.SaleType.isin(list(P_RENTS))
    out = pd.DataFrame({
        'obs_id': 'P|' + q.EntryID.astype(int).astype(str), 'object_id': 'P|' + q.PropID.astype(int).astype(str),
        'side': np.where(isr, 'rent', 'price'),
        'concept': np.where(isr, q.SaleType.map(P_RENTS), 'transaction'), 'date': q.date,
        'value_nominal': q.Price.astype(float), 'currency': 'FRF',
        'trait_city': 'Paris', 'trait_date_imputed': q.imp,
        'trait_sale_type': np.where(isr, None, q.SaleType.map(P_SALES)),
        'trait_rent_record_type': np.where(isr, q.SaleType, None),
        'geo_street': 'P|' + q.Street.astype(str),
        'geo_neighbourhood': np.where(q.Quartier.notna(), 'P_q' + q.Quartier.astype('Int64').astype(str), None),
        'geo_paris_arrondissement': np.where(q.Arr1.notna(), 'P_a' + q.Arr1.astype('Int64').astype(str), None),
        'geo_city': 'Paris'})
    return out, len(q)


def amsterdam(drops):
    a = pd.read_csv(AMS, encoding='utf-8-sig', low_memory=False)
    n = len(a)
    a = a[a.Plaats == 'Amsterdam'].copy()
    drops['Amsterdam: records for places outside Amsterdam'] = n - len(a)
    n = len(a)
    a = a[a['Dubbele invoer'].isna()].copy()
    drops['Amsterdam: double entries'] = n - len(a)
    n = len(a)
    a = a[a.Y.between(1900, 1979)].copy()
    drops['Amsterdam: year outside 1900-1979'] = n - len(a)
    num = lambda s: pd.to_numeric(s.astype(str).str.replace(',', '.', regex=False), errors='coerce')  # noqa: E731
    a['P'] = num(a.Price)
    a['R'] = num(a.RentAll)
    a['date'], a['imp'] = real_date(a.Y, a.M, a.D)
    g = pd.read_csv(GEOC).drop_duplicates('full.addr')[['full.addr', 'neigh.code']]
    a['addr'] = a.StraatMod.astype(str) + ' ' + a.No.astype(str) + ', Amsterdam, Netherlands'
    a = a.merge(g, left_on='addr', right_on='full.addr', how='left')
    t = a.Type.fillna('NA').astype(str).str.strip()
    a['tgrp'] = np.select([t.isin(['w', 'w+']), t.isin(['r', 'r+']), t == 'NA'], ['w', 'r', 'NA'], 'other')
    a['nn'] = a.No.astype(str).str.count('_') + 1
    tr = (a.Taxatie == 0) & (a.Opgehouden == 0)
    ap = a.Taxatie == 1
    base = {'object_id': 'A|' + a.PropID2.astype(int).astype(str), 'date': a.date, 'currency': 'NLG',
            'trait_city': 'Amsterdam', 'trait_date_imputed': a.imp, 'trait_type_group': a.tgrp,
            'trait_n_house_numbers': a.nn.astype(float), 'trait_erfpacht': a.Erfpacht.astype(float),
            'trait_veilextra': a.Veilextra.astype(float), 'trait_onderhands': a.Onderhands.astype(float),
            'trait_taks': num(a.Taks), 'trait_record_id': 'A|' + a.EntryID.astype(int).astype(str),
            'geo_street': 'A|' + a.StraatMod.astype(str),
            'geo_neighbourhood': np.where(a['neigh.code'].notna(), 'A_b' + a['neigh.code'].astype('Int64').astype(str), None),
            'geo_paris_arrondissement': None, 'geo_city': 'Amsterdam'}
    base = {k: (pd.Series(v, index=a.index) if isinstance(v, np.ndarray) else v) for k, v in base.items()}
    rk = a.R > 0
    R = pd.DataFrame({**{k: (v[rk] if isinstance(v, pd.Series) else v) for k, v in base.items()},
                      'obs_id': 'AR|' + a.EntryID[rk].astype(int).astype(str), 'side': 'rent',
                      'concept': np.where(a.HW[rk] == 1, 'assessed_income', 'contract_stock'),
                      'value_nominal': a.R[rk].astype(float)})
    pk = (a.P > 0) & (tr | ap)
    Pp = pd.DataFrame({**{k: (v[pk] if isinstance(v, pd.Series) else v) for k, v in base.items()},
                       'obs_id': 'AP|' + a.EntryID[pk].astype(int).astype(str), 'side': 'price',
                       'concept': np.where(ap[pk], 'appraisal', 'transaction'),
                       'trait_sale_type': np.where(ap[pk], 'appraisal', np.where(a.Onderhands[pk] == 1, 'private sale', 'auction')),
                       'value_nominal': a.P[pk].astype(float)})
    drops['Amsterdam records without a rent (RentAll missing or 0): no rent record'] = int((~rk).sum())
    drops['Amsterdam records withdrawn at auction (Opgehouden, not appraisal) or price missing: no price record'] = int((~pk).sum())
    log('Amsterdam records', len(a), 'geocoded buurt', round(a['neigh.code'].notna().mean(), 3))
    return pd.concat([R, Pp], ignore_index=True), len(a)


def build() -> Path:
    cfg = load_config(SLUG)
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    out = RECORDS_DIR / f'{SLUG}.parquet'
    drops = {}
    p, n_p = paris(drops)
    a, n_a = amsterdam(drops)
    df = pd.concat([p, a], ignore_index=True)
    n = len(df)
    df = df[df.date.notna()].copy()
    drops['date unparsed'] = n - len(df)
    df['dataset'] = SLUG
    df['object_level'] = 'unit'
    df['type'] = 'other'   # whole buildings, mostly multi-dwelling investment property
    df['weight'] = 1.0
    for f in SCHEMA:
        if f not in df.columns:
            df[f] = None
    df['period'] = df.date.dt.year.astype(str)
    vr_ = []
    for iso, cur in [('FRA', 'FRF'), ('NLD', 'NLG')]:
        m = df.currency == cur
        v, note = cpi_deflate(df.value_nominal[m], df.date.dt.year[m], iso)
        df.loc[m, 'value_real'] = v
        vr_.append(note)
    for f in ['new_build', 'flag_regulated', 'flag_social', 'flag_nonstandard_let', 'flag_renewal']:
        df[f] = pd.Series(np.where(df.side == 'rent', False, None) if f.startswith('flag') else None, index=df.index).astype('boolean')
    for f in ['floor_area_m2', 'bedrooms', 'rooms', 'built_year', 'floor_level', 'deposit_nominal', 'value_real']:
        df[f] = pd.to_numeric(df[f], errors='coerce').astype(float)
    for f in ['wave', 'band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5'] + GEO:
        df[f] = df[f].astype(object).where(df[f].notna(), None)
    df['trait_date_imputed'] = df.trait_date_imputed.astype('boolean')
    df, band_info = attach_bands(df, SLUG, cfg['admin_levels'])
    df['cluster'] = df[cfg['cluster']]
    vr = validate_records(df, cfg)
    log('validate', vr['warnings'])
    df = df[list(SCHEMA) + GEO + sorted(c for c in df.columns if c.startswith('trait_'))]
    df.to_parquet(out, index=False)
    meta = dict(slug=SLUG, adapter_version=ADAPTER_VERSION, built=time.strftime('%Y-%m-%d %H:%M'),
                source_files=[{'path': f, 'sha256': file_sha256(f)} for f in [PARIS, AMS, GEOC]],
                rows=int(len(df)), rows_by_side={k: int(v) for k, v in df.side.value_counts().items()},
                rows_kept=dict(paris_acts=n_p, amsterdam_records=n_a), dropped=drops, cpi=vr_, bands=band_info,
                validation=vr)
    (RECORDS_DIR / f'{SLUG}_meta.json').write_text(json.dumps(meta, indent=1, default=str), encoding='utf-8')
    log('wrote', out, len(df))
    return out


def within(d, cell, ctrl=None, z=None):
    d = d.dropna(subset=[cell, 'lr', 'lp'] + ([z] if z else [])).copy()
    gi = pd.factorize(d[cell])[0]
    d = d[drop_singletons(gi)]
    gi, u = pd.factorize(d[cell])
    C = control_matrix(d, ctrl or [], extra_cat=['zyear'] if z else [])
    V = {'y': d.lr.values, 'x': d.lp.values}
    if z:
        V['z'] = d[z].values
    r = fwl_residuals(V, C, gi, len(u))
    b = iv_ratio(r['y'], r['x'], r['z']) if z else ols_slope(r['y'], r['x'])
    return b, len(d), len(u)


def trim(d):
    k = np.ones(len(d), bool)
    for v in ['lr', 'lp']:
        g = d.groupby('dec')[v]
        k &= (d[v] >= g.transform(lambda s: s.quantile(0.01))).values & (d[v] <= g.transform(lambda s: s.quantile(0.99))).values
    return d[k]


def report(path=None):
    path = path or RECORDS_DIR / f'{SLUG}.parquet'
    df = pd.read_parquet(path)
    meta = json.loads((RECORDS_DIR / f'{SLUG}_meta.json').read_text(encoding='utf-8'))
    L = []
    A = L.append
    A(f'# Adapter report: {SLUG}\n')
    A(f'Adapter version {ADAPTER_VERSION}; built {meta["built"]}. Script `std/adapters/{SLUG}.py`. Records '
      f'`{path.as_posix()}` ({len(df):,} rows) and `{SLUG}_meta.json`.\n')
    A('## Sources and hashes\n')
    for f in meta['source_files']:
        A(f'- `{f["path"]}` sha256 `{f["sha256"]}`')
    A('\nPackage licence: none stated (registry needs_user: written reuse terms from the authors before publication). '
      'Not used: ParisTax18101860/18551926 (cadastral rental values), DataParisSecondary (newspaper offers, no property id), '
      'DataAmsRepeatSales (prices only), Korevaar (2023) rawyields (no property id).\n')
    A('## Rows\n')
    A('| city | side | concept | rows | objects | first year | last year |\n|---|---|---|---:|---:|---:|---:|')
    for (c, s, k), g in df.groupby(['trait_city', 'side', 'concept']):
        A(f'| {c} | {s} | {k} | {len(g):,} | {g.object_id.nunique():,} | {g.date.dt.year.min()} | {g.date.dt.year.max()} |')
    A('\nRows by decade:\n')
    t = df.assign(dec=df.date.dt.year // 10 * 10).groupby(['dec', 'trait_city', 'side']).size().unstack([1, 2]).fillna(0).astype(int)
    A('| decade | ' + ' | '.join(f'{c} {s}' for c, s in t.columns) + ' |\n|---|' + '---:|' * len(t.columns))
    for d, r in t.iterrows():
        A(f'| {d} | ' + ' | '.join(f'{v:,}' for v in r.values) + ' |')
    A(f'\nDates with an imputed day or month: {df.trait_date_imputed.mean():.1%}.\n')
    A('## Dropped rows by reason\n')
    for k, v in meta['dropped'].items():
        A(f'- {k}: {v:,}')
    A('\n## Geography and bands\n')
    for g in GEO:
        A(f'- `{g}`: {df[g].notna().mean():.1%} filled, {df[g].nunique():,} units')
    A(f'\nBands: {meta["bands"]}. value_real: {meta["cpi"]}.\n')
    # pairs
    df['lv'] = np.log(df.value_nominal)
    r = df[(df.side == 'rent') & df.concept.isin(['contract_new', 'contract_stock', 'landlord_reported'])]
    p = df[(df.side == 'price') & (df.concept == 'transaction')]
    m = p[['obs_id', 'object_id', 'date', 'lv', 'geo_street', 'geo_neighbourhood', 'trait_city']].merge(
        r[['obs_id', 'object_id', 'date', 'lv', 'concept']], on='object_id', suffixes=('_p', '_r'))
    m['agap'] = (m.date_r - m.date_p).dt.days.abs()
    m = m[m.agap <= 365].sort_values(['obs_id_p', 'agap']).drop_duplicates('obs_id_p')
    allp = df[(df.side == 'price') & (df.concept == 'transaction')][['obs_id', 'object_id', 'date', 'lv']]
    z = m[['obs_id_p', 'object_id', 'date_p', 'date_r']].merge(allp, on='object_id')
    z = z[(z.obs_id != z.obs_id_p) & ((z.date - z.date_p).dt.days.abs() > 365) & ((z.date - z.date_r).dt.days.abs() > 365)]
    z['ad'] = (z.date - z.date_p).dt.days.abs()
    zn = z.sort_values(['obs_id_p', 'ad', 'date']).drop_duplicates('obs_id_p').set_index('obs_id_p')
    m['lz'] = m.obs_id_p.map(zn.lv)
    m['zyear'] = m.obs_id_p.map(zn.date.dt.year).astype('Int64').astype(str)
    allr = r[['obs_id', 'object_id', 'date']]
    r2 = m[['obs_id_p', 'obs_id_r', 'object_id', 'date_r']].merge(allr, on='object_id')
    r2 = r2[(r2.obs_id != r2.obs_id_r) & ((r2.date - r2.date_r).dt.days.abs() >= 180)]
    m['has_r2'] = m.obs_id_p.isin(r2.obs_id_p)
    A('## Same-object pairs and instruments (counted here; the engine forms its own)\n')
    A('Pairs: each executed sale with the nearest contract or declared rent record of the same property within 365 days '
      '(Amsterdam: usually the same catalogue record, gap 0).\n')
    A('| city | pairs | properties | with price instrument (other sale > 365 days from both) | with rent instrument (other rent >= 180 days) | both |\n|---|---:|---:|---:|---:|---:|')
    for c, g in m.groupby('trait_city'):
        A(f'| {c} | {len(g):,} | {g.object_id.nunique():,} | {int(g.lz.notna().sum()):,} | {int(g.has_r2.sum()):,} | '
          f'{int((g.lz.notna() & g.has_r2).sum()):,} |')
    A('\nAmsterdam appraisals (concept appraisal, 16k records) and estimated rental values (assessed_income) are carried '
      'but excluded from the counts above; the old ladder used appraisals only as a labelled robustness pool.\n')
    m['lr'] = m.lv_r
    m['lp'] = m.lv_p
    m['dec'] = m.date_p.dt.year // 10 * 10
    m['sy'] = m.geo_street + '|' + m.date_p.dt.year.astype(str)
    m['sd'] = m.geo_street + '|' + m.dec.astype(str)
    m['nd'] = m.geo_neighbourhood + '|' + m.dec.astype(str)
    m['yr'] = m.date_p.dt.year.astype(str)
    m['rtype'] = m.concept
    A('## Descriptive OLS slope within cells (sanity check, not a result)\n')
    A('ln rent on ln price of the pair, C0 (Paris rows add the rent-record type, bail or revenu), 1/99 trims of ln rent '
      'and ln price within decade, no instrument unless stated. Street x year is the finest cell the period field allows.\n')
    A('| city | cell | estimator | slope | N | cells |\n|---|---|---|---:|---:|---:|')
    sl = {}
    for c, g in m.groupby('trait_city'):
        g = trim(g)
        ctrl = ['rtype'] if c == 'Paris' else None
        for cell, lab in [('sy', 'street x year'), ('sd', 'street x decade'), ('nd', 'quartier/buurt x decade')]:
            b, n, k = within(g, cell, ctrl)
            sl[(c, cell)] = round(b, 3)
            A(f'| {c} | {lab} | OLS | {b:.3f} | {n:,} | {k:,} |')
        for cell, lab in [('sd', 'street x decade'), ('nd', 'quartier/buurt x decade')]:
            try:
                b, n, k = within(g, cell, ctrl, z='lz')
                A(f'| {c} | {lab} | IV other sale (+ instrument-year effects) | {b:.3f} | {n:,} | {k:,} |')
                sl[(c, cell, 'iv')] = round(b, 3)
            except Exception as e:  # small samples
                A(f'| {c} | {lab} | IV other sale | n.a. ({e}) | | |')
    A('\n## Comparison with the ledger and expected differences\n')
    A('- Ledger (results/ledger/hist_paris_amsterdam.csv, intl/historical/hist_ladder_v2.py): Paris properties within '
      'quartier x decade plus sale-year effects, C0, IV other sale 0.92-0.95 (N 570-1,740; both-way product 0.93, N 1,439); '
      'Amsterdam properties within street x decade, C1-C2, IV other executed sale 0.70-0.76 (N 569-585), and 0.83-0.85 '
      'with appraisals in the instrument pool (N 5,445).')
    A('- Expected differences: the ledger pairs Paris sales with rents within 3 years (1,096 days) and the SPEC window is '
      '365 days, so Paris pairs fall; the ledger adds sale-year effects inside decade cells and C1/C2 for Amsterdam; '
      'the sanity rows here use C0 and no year effects. Paris rent records mix bail and revenu (the ledger controls for '
      'the type, as here).')
    A('\n## Decisions for the user\n')
    A('1. Period = calendar year for the whole dataset (dates are mostly exact, but quarter x street cells are nearly all '
      'singletons); the ledger used decades. The engine may want decade cells for this dataset.')
    A('2. Pair window: SPEC 365 days against the ledger\'s 3 years for Paris (registered leases and declared incomes are '
      'sparse). 730 days is the SPEC robustness window.')
    A('3. Concepts: Paris bail -> contract_new, revenu -> landlord_reported; Amsterdam lease (Huur) -> contract_stock, '
      'estimated rental value (HW) -> assessed_income; Amsterdam appraisals -> appraisal. rent_concepts_main is '
      'contract_new + contract_stock + landlord_reported (the ledger pooled bail and revenu); please confirm.')
    A('4. type = other for all records (whole buildings); trait_type_group carries the Amsterdam catalogue type (w, r, '
      'other, NA).')
    A('5. value_real is null: no std/cpi/FRA.csv or NLD.csv. Nominal values are old francs (FRF, pre-1960) and guilders '
      '(NLG); a 2020-price series needs the package CPI (TimeSeriesParisAnalysis.csv, TimeSeriesAmsAnalysis.csv) chained '
      'to JST R6 (RP206, to 2020) and a currency conversion. Within-year comparisons do not need it.')
    A('6. Licence of the EKLT package is not stated (registry needs_user: author confirmation before publication).')
    (H / 'std' / 'adapters' / f'{SLUG}_REPORT.md').write_text('\n'.join(L) + '\n', encoding='utf-8')
    log('report written; sanity', sl, 'pairs', len(m))


if __name__ == '__main__':
    build()
    report()
