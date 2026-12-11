"""Adapter: Chile Encuesta Financiera de Hogares (EFH, Banco Central de Chile) -> common records (std/SPEC.md s.2, s.9).

Sources (read in memory with pyreadstat, never executed; same files and variable codes as intl/chile/efh_rent_value.py):
  D:/Housing Data/cl_bcch_efh/raw/Base no imputada EFH <year>.dta   main answers, waves 2007-2024
  D:/Housing Data/cl_bcch_efh/raw/Base imputada EFH 2011.dta, 2014.dta   macrozona only (imp == 0 rows, by id)
  D:/Housing Data/cl_bcch_efh/raw/Llave panel EFH.dta                panel key (pos, id_2007 ... id_2024)

Object: survey dwelling (object_level survey_dwelling).
  owners   rent  = owner's own estimate of the monthly rent of the main home x 12 (owner_hypothetical)
           price = owner's sale value of the main home, land + building (self_report)
           object persists across panel waves only under the strict no-move rule of efh_rent_value.py: nearest
           previous owner appearance of the same panel household (Llave panel pos), acquisition year of the later
           wave not after the earlier interview (+1 year if the earlier wave is 2011), both acquisition years known
           and within 2 years, same dwelling type e1. Links are chained.
  tenants  rent  = monthly rent paid x 12 (tenant_reported); price = tenant's value guess, 2024 only (self_report).
           One object per household-wave (no move-in year to link tenant spells).
  landlords other properties of type dwelling with use = arriendo (2007, 2010, 2011, 2014, 2017, 2024): monthly rent
           x 12 (landlord_reported; wording 'genera o generaria' 2007, 'real o estimado' 2010-11, 'si Ud. arrendara'
           2014-24) and the owner's value of that property (self_report). One object per household-wave-slot.
           2021 releases no type or use, so its other properties cannot be classified as let and are dropped.
UF answers converted at the UF implied by BCCh's derived variables (efh_rent_value.py): 2010 21,445; 2011 22,260;
2014 24,578; 2017 26,780; 2021 31,670; 2024 38,261. Bracket (tramo) answers are not used (x_value_bracket False).
Geography: macrozona (1 Norte, 2 Centro, 3 Sur, 4 RM); 2007 'zona' (same codes); 2011 and 2014 from the imputed base;
2008-2010 are urban Region Metropolitana only (code 4). No region, comuna or PSU is released.

Run from the project root:  py std/adapters/chile_efh.py          (build)
                            py std/adapters/chile_efh.py --sanity (descriptive sanity slopes for the REPORT)
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pyreadstat

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'std'))
from common import validate_records, load_config, attach_bands, file_sha256, RECORDS_DIR, SCHEMA  # noqa: E402

SLUG = 'chile_efh'
ADAPTER_VERSION = '1.0 (2026-11-14)'
RAW = Path('D:/Housing Data/cl_bcch_efh/raw')
OUT = RECORDS_DIR / f'{SLUG}.parquet'
META = RECORDS_DIR / f'{SLUG}_meta.json'
WAVES = [2007, 2008, 2009, 2010, 2011, 2014, 2017, 2021, 2024]
PANEL_WAVES = [2007, 2011, 2014, 2017, 2021, 2024]
UF = {2010: 21445.0, 2011: 22260.0, 2014: 24578.0, 2017: 26780.0, 2021: 31670.0, 2024: 38261.0}
WAVE_LABEL = {2011: '2011-12'}
SPEC_W = {
    2007: dict(idv='id', ten='e2', rent='e3', val=('e10', None), acq='e6', geo='zona', m2='e12', land='e11',
               bed='e13a', bath='e13g', byr='e7', furn='e4'),
    2008: dict(idv='hogar', ten='e2', rent='e3', val=('e5', None), m2='e7', land='e6', furn='e4'),
    2009: dict(idv='hogar', ten='e2', rent='e3', val=('e5', None), m2='e7', land='e6', furn='e4'),
    2010: dict(idv='hogar', ten='e2', rent='e3', val=('e8_p', 'e8_uf'), acq='e5', m2='e10', land='e9', furn='e4'),
    2011: dict(idv='id', ten='e2', rent='e3', val=('e8_p', 'e8_uf'), acq='e4', geo='imp', m2='e10', land='e9',
               bed='e11_1', bath='e11_7', byr='e5'),
    2014: dict(idv='id', ten='e3', rent='e7', trent='e5', val=('e13_pesos', 'e13_uf'), acq='e8', geo='imp',
               m2='e10', land='e11', bed='e12_2', bath='e12_4', mixed='e2'),
    2017: dict(idv='id', ten='e3', rent='e6', trent='e5', val=('e8_pesos', 'e8_uf'), acq='e7_ano', geo='macrozona',
               mixed='e2'),
    2021: dict(idv='id', ten='e3', rent='e6', trent='e4', val=('e9_pesos', 'e9_uf'), acq='e8_a?o', geo='macrozona',
               mixed='e2', ordv='ord'),
    2024: dict(idv='id', ten='e3', rent='e6', trent='e4', val=('e9_pesos', 'e9_uf'), acq='e8_a?o', geo='macrozona',
               mixed='e2', ordv='orden', tval=('e5_pesos', 'e5_uf')),
}
OTHER = {  # (slots, type, use, value pesos, value uf, monthly rent)
    2010: (3, 'e33_{k}', 'e34_{k}', 'e37_p_{k}', 'e37_uf_{k}', 'e38_{k}'),
    2011: (3, 'e32_{k}', 'e33_{k}', 'e36_p_{k}', 'e36_uf_{k}', 'e37_{k}'),
    2014: (3, 'e47_{k}', 'e48_{k}', 'e50_pesos_{k}', 'e50_uf_{k}', 'e51_{k}'),
    2017: (3, 'e47_{k}', 'e48_{k}', 'e50_pesos_{k}', 'e50_uf_{k}', 'e51_{k}'),
    2021: (3, None, None, 'e51_pesos_{k}', 'e51_uf_{k}', 'e52_{k}'),
    2024: (3, 'e48_{k}', 'e49_{k}', 'e51_pesos_{k}', 'e51_uf_{k}', 'e52_{k}'),
}
RENT_Q = {2007: 'e3', 2008: 'e3', 2009: 'e3', 2010: 'e3', 2011: 'e3', 2014: 'e7', 2017: 'e6', 2021: 'e6', 2024: 'e6'}
LL_WORDING = {2007: "e37 'genera o generaria'", 2010: "e38 'real o estimado'", 2011: "e37 'real o estimado'",
              2014: "e51 'si Ud. arrendara'", 2017: "e51 'si Ud. arrendara'", 2024: "e52 'si Ud. arrendara'"}
EXTRA = ['respondent_role', 'concept_detail', 'household_id', 'psu', 'stratum', 'survey_year', 'x_value_heaped',
         'x_rent_heaped', 'x_value_bracket', 'dwelling_rule', 'source', 'panel_household', 'panel_pos', 'value_in_uf',
         'value_reported', 'acq_year', 'land_m2', 'bathrooms', 'dwelling_type_e1', 'furnished', 'mixed_use',
         'tenant_no_contract', 'property_slot']
GEO = ['geo_macrozona', 'geo_national']
DROPS: dict[str, int] = {}
RULE_OWNER = ('panel pos + strict no-move (acq. years within 2, same e1 type, acq. not after earlier interview), '
              'chained; else household-wave')


def drop(reason, n):
    DROPS[reason] = DROPS.get(reason, 0) + int(n)


def _fix(c):
    try:
        return c.encode('latin1').decode('utf-8')
    except (UnicodeEncodeError, UnicodeDecodeError):
        return c


def rd(name, cols=None):
    try:
        d, _ = pyreadstat.read_dta(str(RAW / name), usecols=cols)
    except UnicodeDecodeError:
        lat = [c.encode('utf-8').decode('latin1') for c in cols] if cols else None
        d, _ = pyreadstat.read_dta(str(RAW / name), usecols=lat, encoding='latin1')
        d.columns = [_fix(c) for c in d.columns]
    for c in d.columns:
        if d[c].dtype == object:
            d[c] = pd.to_numeric(d[c], errors='coerce')
    return d


def avail(name):
    try:
        _, m = pyreadstat.read_dta(str(RAW / name), metadataonly=True)
        return set(m.column_names)
    except UnicodeDecodeError:
        _, m = pyreadstat.read_dta(str(RAW / name), metadataonly=True, encoding='latin1')
        return {_fix(c) for c in m.column_names}


def code9(x):
    s = x.fillna(-1).astype('int64').astype(str)
    return s.str.fullmatch(r'8+|9+')


def amount(p, u=None, uf=None, minp=1000.0):
    p = p.astype(float)
    p = p.where((p >= minp) & ~code9(p))
    val, flag, raw = p.copy(), pd.Series(False, index=p.index), p.copy()
    if u is not None:
        u = u.astype(float)
        u = u.where((u > 99) & ~code9(u))
        use = val.isna() & u.notna()
        val[use] = u[use] * uf
        flag[use] = True
        raw[use] = u[use]
    return val, flag, raw


def load_wave(y):
    s = dict(SPEC_W[y])
    fn = f'Base no imputada EFH {y}.dta'
    have = avail(fn)
    if s.get('acq') and '?' in s['acq']:
        s['acq'] = [c for c in have if re.fullmatch(s['acq'].replace('?', '.'), c)][0]
    cols = [s['idv'], 'factor', 'estrato', 'e1']
    for k in ['ten', 'rent', 'trent', 'acq', 'm2', 'land', 'bed', 'bath', 'byr', 'furn', 'mixed', 'ordv']:
        if s.get(k):
            cols.append(s[k])
    for k in ['val', 'tval']:
        if s.get(k):
            cols += [c for c in s[k] if c]
    if s.get('geo') and s['geo'] != 'imp':
        cols.append(s['geo'])
    oth = []
    if y == 2007:
        for k in range(1, 4):
            oth += [f'e31_tp{k}', f'e36_tp{k}', f'e37_tp{k}']
    elif y in OTHER:
        n, tv, uv, vp, vu, rv = OTHER[y]
        for k in range(1, n + 1):
            oth += [t.format(k=k) for t in (tv, uv, vp, vu, rv) if t]
    oth = [c for c in oth if c in have]
    cols = list(dict.fromkeys(cols + oth))
    d = rd(fn, cols)
    n0 = len(d)
    dup = d.duplicated()
    drop(f'{y}: exact duplicate raw rows (person rows repeating household variables)', dup.sum())
    d = d[~dup]
    if s.get('ordv'):
        drop(f'{y}: non-reference person rows (ord/orden != 1)', (d[s['ordv']] != 1).sum())
        d = d[d[s['ordv']] == 1]
    drop(f'{y}: rows without dwelling type e1 (not a household record)', d['e1'].isna().sum())
    d = d[d['e1'].notna()]
    dd = d.duplicated(s['idv'])
    drop(f'{y}: further rows of an already-kept household id (first kept)', dd.sum())
    d = d[~dd].copy().rename(columns={s['idv']: 'hid'})
    d['wave'] = y
    d['src'] = fn
    if s.get('geo') == 'imp':
        g = rd(f'Base imputada EFH {y}.dta', ['id', 'imp', 'macrozona'])
        g = g[g.imp == 0].drop_duplicates('id').rename(columns={'id': 'hid'})[['hid', 'macrozona']]
        d = d.merge(g, on='hid', how='left')
        d['geo'] = d['macrozona']
        d['src'] = fn + f' + Base imputada EFH {y}.dta:macrozona'
    elif s.get('geo'):
        d['geo'] = d[s['geo']]
    else:
        d['geo'] = 4.0
    t = d[s['ten']]
    d['owner'] = t.isin([1, 2, 3, 4]) if y <= 2011 else (t == 1)
    d['tenant'] = t.isin([5, 6]) if y <= 2011 else (t == 2)
    d['no_contract'] = ((t == 6).astype('boolean') if y <= 2011 else pd.Series(pd.NA, index=d.index, dtype='boolean')).where(d['tenant'])
    r = d[s['rent']].astype(float)
    d['rent_o'] = r.where((r >= 1000) & ~code9(r))
    tr = d[s.get('trent') or s['rent']].astype(float)
    d['rent_t'] = tr.where((tr >= 1000) & ~code9(tr))
    v, f, raw = amount(d[s['val'][0]], d[s['val'][1]] if s['val'][1] else None, UF.get(y), minp=10000)
    d['val'], d['val_uf'], d['val_raw'] = v, f, raw
    if s.get('tval'):
        v, f, raw = amount(d[s['tval'][0]], d[s['tval'][1]], UF[y], minp=10000)
        d['tval'], d['tval_uf'], d['tval_raw'] = v, f, raw
    else:
        d['tval'], d['tval_uf'], d['tval_raw'] = np.nan, False, np.nan
    a = d[s['acq']].astype(float) if s.get('acq') else pd.Series(np.nan, index=d.index)
    d['acq'] = a.where((a >= 1900) & (a <= y + 1))
    d['dtype'] = d['e1'].fillna(-1).astype(int)
    m2 = d[s['m2']].astype(float) if s.get('m2') else pd.Series(np.nan, index=d.index)
    d['m2'] = m2.where((m2 >= 10) & (m2 <= 2000) & ~code9(m2))
    la = d[s['land']].astype(float) if s.get('land') else pd.Series(np.nan, index=d.index)
    d['land'] = la.where((la >= 10) & (la <= 100000) & ~code9(la))
    for k, cap in [('bed', 6), ('bath', 4)]:
        x = d[s[k]].astype(float) if s.get(k) else pd.Series(np.nan, index=d.index)
        d[k] = x.where((x >= 0) & (x <= 20)).clip(upper=cap)
    by = d[s['byr']].astype(float) if s.get('byr') else pd.Series(np.nan, index=d.index)
    d['byr'] = by.where((by >= 1850) & (by <= y + 1))
    d['furn'] = (d[s['furn']] == 1) if s.get('furn') else pd.Series(pd.NA, index=d.index)
    d['mixed'] = (d[s['mixed']] == 2) if s.get('mixed') else pd.Series(pd.NA, index=d.index)
    d['w'] = d['factor'].astype(float)
    props = []
    if y == 2007:
        for k in range(1, 4):
            v = d[f'e36_tp{k}'].astype(float)
            r = d[f'e37_tp{k}'].astype(float)
            props.append(pd.DataFrame({'hid': d.hid, 'slot': k, 'ptype': 1.0, 'use': d[f'e31_tp{k}'],
                                       'pval': v.where((v >= 10000) & ~code9(v)), 'pval_uf': False,
                                       'pval_raw': v.where((v >= 10000) & ~code9(v)),
                                       'prent': r.where((r >= 1000) & ~code9(r))}))
    elif y in OTHER:
        n, tv, uv, vp, vu, rv = OTHER[y]
        for k in range(1, n + 1):
            if vp.format(k=k) not in d:
                continue
            v, f, raw = amount(d[vp.format(k=k)], d[vu.format(k=k)] if vu.format(k=k) in d else None, UF[y], minp=10000)
            r = d[rv.format(k=k)].astype(float)
            props.append(pd.DataFrame({'hid': d.hid, 'slot': k,
                                       'ptype': d[tv.format(k=k)] if tv else np.nan,
                                       'use': d[uv.format(k=k)] if uv else np.nan,
                                       'pval': v, 'pval_uf': f, 'pval_raw': raw,
                                       'prent': r.where((r >= 1000) & ~code9(r))}))
    P = pd.concat(props, ignore_index=True) if props else pd.DataFrame()
    if len(P):
        P = P[P.pval.notna() | P.prent.notna()].copy()
        P['wave'] = y
    print(y, 'raw rows', n0, 'households', len(d), 'other-property records', len(P), flush=True)
    return d, P


def owner_objects(H):
    """object id for owner household-waves: chained strict no-move links over panel waves."""
    O = H[H.owner & H.pos.notna() & H.wave.isin(PANEL_WAVES)].copy()
    O['wi'] = O.wave.map({y: i for i, y in enumerate(PANEL_WAVES)})
    O = O.sort_values(['pos', 'wi'])
    prev = O.groupby('pos').shift(1)
    early = prev.wave
    loose = O.acq.notna() & early.notna() & (O.acq <= early + (early == 2011))
    strict = loose & prev.acq.notna() & ((O.acq - prev.acq).abs() <= 2) & (O.dtype == prev.dtype)
    newobj = ~strict
    O['k'] = newobj.groupby(O.pos).cumsum()
    O['oid'] = 'CL:p' + O.pos.astype(int).astype(str) + ':o' + O.k.astype(int).astype(str)
    O['linked'] = strict.values
    return O.set_index(['wave', 'hid'])[['oid', 'linked']]


def build() -> Path:
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    DROPS.clear()
    H, P = [], []
    for y in WAVES:
        h, p = load_wave(y)
        H.append(h)
        P.append(p)
    H = pd.concat(H, ignore_index=True).copy()
    P = pd.concat([p for p in P if len(p)], ignore_index=True)
    assert H.w.notna().all() and (H.w > 0).all()
    key = rd('Llave panel EFH.dta')
    H['pos'] = np.nan
    for y in PANEL_WAVES:
        mp = key.dropna(subset=[f'id_{y}']).set_index(f'id_{y}')['pos']
        sel = H.wave == y
        H.loc[sel, 'pos'] = H.loc[sel, 'hid'].map(mp)
    H['household_id'] = H.wave.astype(str) + '_' + H.hid.astype(int).astype(str)
    H['panel_household'] = np.where(H.pos.notna(), 'p' + H.pos.fillna(0).astype(int).astype(str), H.household_id)
    oo = owner_objects(H)
    H = H.set_index(['wave', 'hid'])
    H['oid'] = oo.oid.reindex(H.index)
    H['linked'] = oo.linked.reindex(H.index)
    H = H.reset_index()
    drop('households neither owner nor cash tenant (cedida, usufructo, other; no rent concept)', (~H.owner & ~H.tenant).sum())

    recs = []
    # owners
    O = H[H.owner].copy()
    O['object_id'] = O.oid.fillna('CL:' + O.household_id + ':o')
    O['dwelling_rule'] = np.where(O.oid.notna(), RULE_OWNER, 'household-wave (not in panel key or not a panel wave)')
    drop('owner rent row: monthly rent missing, coded (8.../9...) or below 1,000 pesos', O.rent_o.isna().sum())
    drop('owner value row: value missing, coded or below 10,000 pesos (bracket answers not used)', O.val.isna().sum())
    for side, m in [('rent', O.rent_o.notna()), ('price', O.val.notna())]:
        X = O[m].copy()
        X['side'] = side
        X['concept'] = 'owner_hypothetical' if side == 'rent' else 'self_report'
        X['respondent_role'] = 'owner_occupier'
        X['value_nominal'] = 12 * X.rent_o if side == 'rent' else X.val
        X['concept_detail'] = (X.wave.map(RENT_Q) + ' owner monthly rent estimate (cuanto paga o tendria que pagar / '
                               'cuanto tendria que pagar), x12') if side == 'rent' else \
            'owner sale value of main home, land + building (pesos or UF)'
        X['vin_uf'] = X.val_uf if side == 'price' else False
        X['vraw'] = X.val_raw if side == 'price' else X.rent_o
        recs.append(X)
    # tenants
    T = H[H.tenant].copy()
    T['object_id'] = 'CL:' + T.household_id + ':t'
    T['dwelling_rule'] = 'household-wave (tenant spells not linked: no move-in year)'
    drop('tenant rent row: rent paid missing, coded or below 1,000 pesos', T.rent_t.isna().sum())
    drop('tenant value row: value guess missing (asked in 2024 only) or coded', T.tval.isna().sum())
    for side, m in [('rent', T.rent_t.notna()), ('price', T.tval.notna())]:
        X = T[m].copy()
        X['side'] = side
        X['concept'] = 'tenant_reported' if side == 'rent' else 'self_report'
        X['respondent_role'] = 'tenant'
        X['value_nominal'] = 12 * X.rent_t if side == 'rent' else X.tval
        X['concept_detail'] = 'tenant monthly rent paid, x12' if side == 'rent' else \
            "tenant guess of the rented dwelling's sale value (2024 e5)"
        X['vin_uf'] = X.tval_uf if side == 'price' else False
        X['vraw'] = X.tval_raw if side == 'price' else X.rent_t
        recs.append(X)
    # landlords (other properties: dwellings let)
    P = P.merge(H[['hid', 'wave', 'geo', 'w', 'estrato', 'household_id', 'panel_household', 'pos', 'src']],
                on=['hid', 'wave'], how='left')
    drop('other-property records 2021 (no type or use released; cannot tell let dwellings)', (P.wave == 2021).sum())
    P = P[P.wave != 2021]
    let = (P.ptype == 1) & (P.use == 4)
    drop('other-property records not a dwelling let out (type != dwelling or use != arriendo)', (~let).sum())
    L = P[let].copy()
    L['object_id'] = 'CL:' + L.household_id + ':l' + L.slot.astype(int).astype(str)
    L['dwelling_rule'] = 'household-wave-slot (other properties not linked across waves)'
    drop('landlord rent row: rent missing or coded', L.prent.isna().sum())
    drop('landlord value row: value missing or coded', L.pval.isna().sum())
    for c in ['dtype', 'm2', 'land', 'bed', 'bath', 'byr', 'acq']:
        L[c] = np.nan
    L['dtype'] = -1
    L['furn'] = pd.NA
    L['mixed'] = pd.NA
    L['no_contract'] = pd.NA
    for side, m in [('rent', L.prent.notna()), ('price', L.pval.notna())]:
        X = L[m].copy()
        X['side'] = side
        X['concept'] = 'landlord_reported' if side == 'rent' else 'self_report'
        X['respondent_role'] = 'landlord'
        X['value_nominal'] = 12 * X.prent if side == 'rent' else X.pval
        X['concept_detail'] = ('other dwelling let, monthly rent ' + X.wave.map(LL_WORDING) + ', x12') if side == 'rent' \
            else 'owner value of the other dwelling (pesos or UF)'
        X['vin_uf'] = X.pval_uf if side == 'price' else False
        X['vraw'] = X.pval_raw if side == 'price' else X.prent
        recs.append(X)
    df = pd.concat(recs, ignore_index=True)

    dt = df.dtype.fillna(-1).astype(int)
    typ = np.select([dt.isin([1, 2, 3]), dt == 4, dt == -1], ['house', 'flat', None], 'other')
    pieza = np.where(df.wave == 2024, dt.isin([6, 7]), dt.isin([5, 6]))
    vr = df.vraw.astype(float)
    heap_v = np.where(df.vin_uf.astype(bool), vr % 1000 == 0, vr % 1e7 == 0)
    out = pd.DataFrame({
        'dataset': SLUG,
        'obs_id': df.object_id + ':' + df.wave.astype(str) + ':' + df.side,
        'object_id': df.object_id,
        'object_level': 'survey_dwelling',
        'side': df.side, 'concept': df.concept,
        'date': pd.to_datetime(df.wave.astype(str) + '-01-01'),
        'period': df.wave.astype(str),
        'value_nominal': df.value_nominal.astype(float),
        'deposit_nominal': np.nan, 'value_real': np.nan, 'currency': 'CLP',
        'type': pd.Series(typ, index=df.index).replace({'None': None}),
        'floor_area_m2': df.m2.astype(float), 'bedrooms': df.bed.astype(float), 'rooms': np.nan,
        'built_year': df.byr.astype(float), 'floor_level': np.nan,
        'flag_regulated': False, 'flag_social': False,
        'flag_nonstandard_let': (pieza & (df.respondent_role == 'tenant')).astype(bool),
        'geo_macrozona': df.geo.map(lambda g: str(int(g)) if pd.notna(g) else None),
        'geo_national': 'CL',
        'weight': df.w.astype(float),
        'wave': df.wave.map(lambda y: WAVE_LABEL.get(y, str(y))),
        'respondent_role': df.respondent_role, 'concept_detail': df.concept_detail,
        'household_id': df.household_id, 'psu': None,
        'stratum': df.estrato.map(lambda e: f'estrato{int(e)}' if pd.notna(e) else None),
        'survey_year': df.wave.astype(int),
        'x_value_heaped': np.where(df.side == 'price', heap_v, False).astype(bool),
        'x_rent_heaped': np.where(df.side == 'rent', vr % 50000 == 0, False).astype(bool),
        'x_value_bracket': False,
        'dwelling_rule': df.dwelling_rule, 'source': df.src,
        'panel_household': df.panel_household,
        'panel_pos': df.pos.astype(float),
        'value_in_uf': df.vin_uf.astype(bool),
        'value_reported': vr,
        'acq_year': df.acq.astype(float), 'land_m2': df.land.astype(float), 'bathrooms': df.bath.astype(float),
        'dwelling_type_e1': df.dtype.astype(float).where(df.dtype >= 0),
        'furnished': df.furn.astype('boolean'), 'mixed_use': df.mixed.astype('boolean'),
        'tenant_no_contract': df.no_contract.astype('boolean'),
        'property_slot': df.slot.astype(float) if 'slot' in df else np.nan,
    })
    out['new_build'] = pd.array([pd.NA] * len(out), dtype='boolean')
    out['flag_renewal'] = pd.array([pd.NA] * len(out), dtype='boolean')
    out['cluster'] = out['panel_household']
    for b in ['band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5']:
        out[b] = None
    n_before = len(out)
    out = out.drop_duplicates('obs_id')
    drop('duplicate obs_id after harmonisation', n_before - len(out))
    cfg = load_config(SLUG)
    out, band_info = attach_bands(out, SLUG, cfg['admin_levels'])
    cols = list(SCHEMA) + GEO + EXTRA
    cols = list(dict.fromkeys(c for c in cols if c in out.columns))
    out = out[cols]
    for c in ['obs_id', 'object_id', 'type', 'geo_macrozona', 'geo_national', 'cluster', 'wave', 'respondent_role',
              'concept_detail', 'household_id', 'psu', 'stratum', 'dwelling_rule', 'source', 'panel_household',
              'band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5']:
        out[c] = out[c].astype('string')
    status = validate_records(out, cfg)
    out.to_parquet(OUT, index=False)
    srcs = sorted({RAW / f'Base no imputada EFH {y}.dta' for y in WAVES}
                  | {RAW / 'Base imputada EFH 2011.dta', RAW / 'Base imputada EFH 2014.dta', RAW / 'Llave panel EFH.dta'})
    meta = {
        'slug': SLUG, 'adapter_version': ADAPTER_VERSION, 'built': datetime.now().isoformat(timespec='seconds'),
        'records': str(OUT), 'records_sha256': file_sha256(OUT), 'validation': status, 'bands': band_info,
        'rows': int(len(out)),
        'rows_by_side_concept_role_wave': {f'{a}|{b}|{c}|{d}': int(n) for (a, b, c, d), n in
                                           out.groupby(['side', 'concept', 'respondent_role', 'wave']).size().items()},
        'owner_links_strict_no_move': int((H.linked == True).sum()),
        'dropped': DROPS,
        'uf_values_used': UF,
        'cpi': 'no std/cpi/CHL.csv; value_real null (SPEC 10.6)',
        'sources': [{'path': str(p), 'bytes': p.stat().st_size, 'sha256': file_sha256(p)} for p in srcs],
    }
    META.write_text(json.dumps(meta, indent=1, default=str), encoding='utf-8')
    print(status)
    print(f'wrote {OUT} ({len(out):,} rows)')
    return OUT


# ------------------------------------------------------------------------------------------------ sanity (not a result)
def _within(d, fe, w=None, cl='object_id'):
    d = d[d.groupby(fe)[fe].transform('size') > 1]
    ww = np.ones(len(d)) if w is None else d[w].to_numpy(float)
    g = pd.factorize(d[fe])[0]
    sw = np.bincount(g, ww)
    y = d.lr.to_numpy() - (np.bincount(g, ww * d.lr.to_numpy()) / sw)[g]
    x = d.lv.to_numpy() - (np.bincount(g, ww * d.lv.to_numpy()) / sw)[g]
    b = (ww * x * y).sum() / (ww * x * x).sum()
    u = y - b * x
    s = pd.Series(ww * x * u).groupby(d[cl].to_numpy()).sum()
    se = np.sqrt((s ** 2).sum()) / (ww * x * x).sum()
    return dict(slope=round(float(b), 4), se_obj=round(float(se), 4), N=len(d), clusters=int(d[cl].nunique()))


def _iv(d, fe, w=None, cl='object_id'):
    d = d[d.groupby(fe)[fe].transform('size') > 1]
    ww = np.ones(len(d)) if w is None else d[w].to_numpy(float)
    g = pd.factorize(d[fe])[0]
    sw = np.bincount(g, ww)
    dm = lambda v: v - (np.bincount(g, ww * v) / sw)[g]
    y, x, z = dm(d.lr.to_numpy()), dm(d.lv.to_numpy()), dm(d.lz.to_numpy())
    b = (ww * y * z).sum() / (ww * x * z).sum()
    u = y - b * x
    s = pd.Series(ww * z * u).groupby(d[cl].to_numpy()).sum()
    se = np.sqrt((s ** 2).sum()) / abs((ww * x * z).sum())
    return dict(slope=round(float(b), 4), se_obj=round(float(se), 4), N=len(d))


def sanity(path: Path = OUT) -> dict:
    r = pd.read_parquet(path)
    keyc = ['object_id', 'survey_year', 'respondent_role']
    R = r[r.side == 'rent'][keyc + ['value_nominal', 'geo_macrozona', 'weight', 'household_id', 'panel_household',
                                    'flag_nonstandard_let', 'type', 'concept']].rename(columns={'value_nominal': 'rent'})
    V = r[r.side == 'price'][keyc + ['value_nominal', 'value_reported', 'value_in_uf']].rename(columns={'value_nominal': 'val'})
    Pr = R.merge(V, on=keyc)
    out = {'same_wave_pairs_by_role': Pr.groupby('respondent_role').size().to_dict(),
           'same_wave_pairs_by_role_wave': {f'{a}|{b}': int(n) for (a, b), n in
                                            Pr.groupby(['respondent_role', 'survey_year']).size().items()}}
    Pr['lr'], Pr['lv'] = np.log(Pr.rent / 12), np.log(Pr.val)
    # trims within wave x role, separately for ln rent and ln value (on the pair sample)
    g = Pr.groupby(['respondent_role', 'survey_year'])
    keep = np.ones(len(Pr), bool)
    for v in ['lr', 'lv']:
        lo, hi = g[v].transform(lambda s: s.quantile(.01)), g[v].transform(lambda s: s.quantile(.99))
        keep &= Pr[v].between(lo, hi).to_numpy()
    T = Pr[keep].copy()
    T['fe'] = T.geo_macrozona.fillna('na') + '_' + T.survey_year.astype(str)
    for role in ['owner_occupier', 'tenant', 'landlord']:
        d = T[T.respondent_role == role]
        out[f'{role}: OLS macrozona x wave, unweighted'] = _within(d, 'fe')
        out[f'{role}: OLS macrozona x wave, weighted'] = _within(d, 'fe', 'weight')
        out[f'{role}: OLS macrozona x wave, weighted, cluster panel household'] = _within(d, 'fe', 'weight', 'panel_household')
    d = T[(T.respondent_role == 'tenant') & ~T.flag_nonstandard_let]
    out['tenant (excl. rooms/pieza): OLS weighted'] = _within(d, 'fe', 'weight')
    # other-wave instruments for owners: nearest previous wave of the same object surviving the same trim
    o = T[T.respondent_role == 'owner_occupier'].copy()
    o = o.sort_values(['object_id', 'survey_year'])
    pv = o.groupby('object_id')[['lv', 'lr', 'survey_year', 'value_reported', 'rent']].shift(1)
    nx = o.groupby('object_id')[['lv', 'lr']].shift(-1)
    o['lz'], o['lrz'] = pv.lv, pv.lr
    o['same_val'] = (pv.value_reported == o.value_reported)
    o['same_rent'] = (pv.rent == o.rent)
    out['owner pairs with previous-wave value of same object (after trim)'] = int(o.lz.notna().sum())
    out['owner pairs with any other-wave value of same object (after trim)'] = int((pv.lv.notna() | nx.lv.notna()).sum())
    out['owner pairs with any other-wave rent of same object (after trim)'] = int((pv.lr.notna() | nx.lr.notna()).sum())
    iv = o[o.lz.notna()]
    out['owner IV sample: share identical value / identical rent vs previous wave'] = (
        round(float(iv.same_val.mean()), 3), round(float(iv.same_rent.mean()), 3))
    out['owner: OLS on IV sample, weighted'] = _within(iv, 'fe', 'weight')
    out['owner: IV previous-wave value, weighted'] = _iv(iv, 'fe', 'weight')
    out['owner: IV previous-wave value, unweighted'] = _iv(iv, 'fe')
    # raw-sample counts (before trim) of other-wave availability
    own = Pr[Pr.respondent_role == 'owner_occupier']
    nw = own.groupby('object_id').survey_year.transform('nunique')
    out['owner same-wave pairs whose object has another owner pair wave (before trim)'] = int((nw > 1).sum())
    vr = r[(r.side == 'price') & (r.respondent_role == 'owner_occupier')].groupby('object_id').survey_year.nunique()
    rr = r[(r.side == 'rent') & (r.respondent_role == 'owner_occupier')].groupby('object_id').survey_year.nunique()
    out['owner same-wave pairs with another-wave value row (before trim)'] = int(own.object_id.map(vr).gt(1).sum())
    out['owner same-wave pairs with another-wave rent row (before trim)'] = int(own.object_id.map(rr).gt(1).sum())
    # heaping
    ov = r[(r.side == 'price') & (r.respondent_role == 'owner_occupier') & ~r.value_in_uf].value_nominal
    orr = r[(r.side == 'rent') & (r.respondent_role == 'owner_occupier')].value_nominal / 12
    out['heaping owners (peso value answers): value mult 1M / 10M; rent mult 10k / 50k / 100k'] = (
        round(float((ov % 1e6 == 0).mean()), 3), round(float((ov % 1e7 == 0).mean()), 3),
        round(float((orr % 1e4 == 0).mean()), 3), round(float((orr % 5e4 == 0).mean()), 3),
        round(float((orr % 1e5 == 0).mean()), 3))
    out['x_value_heaped share (price rows) / x_rent_heaped share (rent rows)'] = (
        round(float(r[r.side == 'price'].x_value_heaped.mean()), 3), round(float(r[r.side == 'rent'].x_rent_heaped.mean()), 3))
    for k, v in out.items():
        print(k, v, flush=True)
    return out


if __name__ == '__main__':
    if '--sanity' in sys.argv:
        sanity()
    else:
        build()
