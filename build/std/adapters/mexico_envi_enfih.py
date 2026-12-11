"""Adapter: Mexico ENVI 2020 and ENFIH 2019 (INEGI) -> common records (std/SPEC.md s.2, s.9, s.10).

Sources (read in memory from the INEGI open-data zips, never executed, nothing extracted to disk):
  D:/Housing Data/mx_inegi_envi/raw/conjunto_de_datos_envi_2020_csv.zip    tables tvivienda, tseg_viv2
  D:/Housing Data/mx_inegi_enfih/raw/conjunto_de_datos_enfih_2019_csv.zip  tables tvivienda, tmodulo, tpropiedad
Codes follow intl/mexico/mx_rent_value.py and intl/survey_ladder_c/mx_ladder.py (the ledger build).

Object: survey dwelling (object_level survey_dwelling). Two single cross-sections, no panel, so every rent-value pair
is the same respondent's two answers about the same dwelling in the same survey.
  owner_occupier  ENVI owners (P5_1 = 4 propia pagandose, 5 propia): rent row = 12 x P5_8 ('si se rentara ...
                  cuanto se cobraria al mes', concept owner_hypothetical); price row = P5_9 ('si tuviera que venderse
                  ... en cuanto se daria', self_report). ENFIH owners (P4_1 = 1): rent = 12 x P4_9, price = P4_10.
                  ENFIH bracket follow-up P4_10A (asked when P4_10 is DK/NR) is NOT turned into price rows (bracket 1
                  has no floor and bracket 6 no ceiling, so no defensible midpoint); the code is kept on the owner's
                  rent row in x_value_bracket_code and the households are counted in the meta file.
  tenant          ENVI renters (P5_1 = 1): rent = 12 x P5_2 (tenant_reported); ENFIH renters (P4_1 = 2): 12 x P4_6.
                  Neither survey asks renters for a value, so tenant rows have no price partner.
                  flag_nonstandard_let = landlord is a relative or friend (ENVI P5_3 = 1; ENFIH P4_5 = 1, 2).
  landlord        ENVI let second dwellings (tseg_viv2 sections 7 and 8, use P7_28/P8_20 = 1 'la renta', in
                  Mexico): rent = 12 x P7_29/P8_21 (landlord_reported), price = P7_31/P8_23 (self_report).
                  ENFIH selected persons who received property rent (tmodulo P10_1_6 = 1) and own exactly one other
                  property, a dwelling used for rent, wholly owned (tpropiedad P5_4 = 1, P5_5 = 4, P5_6 = 1):
                  rent = P10_2_6_1 x frequency (P10_2_6_2), price = P5_10. The let dwelling's location is not
                  recorded: geo_upm, geo_design_stratum and geo_state_x_locality_size are null on landlord rows,
                  geo_state is the household's state (x_geo_household_location = True).
Dropped (counted): DK/NR codes, topcodes (rent 98,000+ in ENVI, value 900 million+), rent below MXN 100 a month,
value below MXN 20,000 (the ledger's gross-error floors), ENVI P5_1 = 6 (intestada o en litigio; asked P5_8/P5_9 but
outside the ledger owner sample).
Time: period = survey year; date = first fieldwork day (ENVI 2020-10-26, ENFIH 2019-10-07).
value_real is null: no std/cpi/MEX.csv (SPEC 10.6).

Run from the project root:  py std/adapters/mexico_envi_enfih.py          (build)
                            py std/adapters/mexico_envi_enfih.py --sanity (descriptive sanity slopes)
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

SLUG = 'mexico_envi_enfih'
ADAPTER_VERSION = '1.0 (2026-11-14)'
ZE = Path('D:/Housing Data/mx_inegi_envi/raw/conjunto_de_datos_envi_2020_csv.zip')
ZF = Path('D:/Housing Data/mx_inegi_enfih/raw/conjunto_de_datos_enfih_2019_csv.zip')
OUT = RECORDS_DIR / f'{SLUG}.parquet'
META = RECORDS_DIR / f'{SLUG}_meta.json'
RENT_FLOOR_M, VALUE_FLOOR = 100, 20000
GEO = ['geo_upm', 'geo_design_stratum', 'geo_state_x_locality_size', 'geo_state', 'geo_national']
EXTRA = ['respondent_role', 'concept_detail', 'household_id', 'psu', 'stratum', 'survey_year', 'x_value_heaped',
         'x_rent_heaped', 'x_value_bracket', 'x_value_bracket_code', 'x_purchase_price', 'x_purchase_year',
         'x_tenure_code', 'x_landlord_type', 'x_contract', 'x_geo_household_location', 'x_floor_area_band',
         'x_age_band', 'x_wall', 'x_roof', 'x_floor_material', 'x_toilet', 'x_drainage', 'x_water', 'x_bathrooms',
         'x_socio_stratum', 'x_survey', 'dwelling_rule', 'source']
DROPS: dict[str, int] = {}
MEMBERS: dict[str, str] = {}


def drop(reason, n):
    DROPS[reason] = DROPS.get(reason, 0) + int(n)


def read(zpath: Path, table: str) -> pd.DataFrame:
    z = zipfile.ZipFile(zpath)
    name = [m for m in z.namelist() if m.endswith('.csv') and f'_{table}_' in m and '/conjunto_de_datos/' in m
            and 'bitacora' not in m][0]
    d = pd.read_csv(io.BytesIO(z.read(name)), dtype=str, encoding='utf-8-sig')
    d.columns = d.columns.str.lower()
    n0 = len(d)
    d = d.drop_duplicates()
    drop(f'{zpath.stem}:{table}: exact duplicate raw rows (SPEC 10.7)', n0 - len(d))
    for k in ('folio', 'viv_sel', 'hogar', 'n_ren', 'upm_dis', 'ent', 'tloc', 'edis', 'est_dis', 'consec'):
        if k in d.columns:
            d[k] = pd.to_numeric(d[k]).astype('Int64').astype(str)
    MEMBERS[f'{zpath.name}:{table}'] = name
    d['_src'] = f'{zpath.name}:{name}'
    return d


def num(s, na=()):
    x = pd.to_numeric(s, errors='coerce')
    for c in na:
        x = x.mask(x == c)
    return x


def band(n, cuts, alt, prefix):
    b = pd.cut(n, cuts, labels=[str(i) for i in range(1, len(cuts))]).astype(str)
    return prefix + pd.Series(np.where(n.notna(), 'x' + b, 'b' + alt.fillna('na').astype(str)), index=n.index)


def catp(s, prefix, na=('9',)):
    s = s.fillna('na').astype(str).str.strip()
    s = s.where(~s.isin(list(na) + ['']), 'na')
    return (prefix + s).where(s != 'na', None)


M2_CUTS = [0, 30.5, 45.5, 55.5, 75.5, 100.5, 150.5, 200.5, np.inf]
AGE_CUTS = [-1, 0.5, 5.5, 10.5, 20.5, 30.5, 50.5, np.inf]


def clean_amount(x: pd.Series, codes, top, floor, lab, sel):
    """Return the amount with DK/NR codes, topcodes and floors set to NaN; count drops on rows in sel."""
    x = x.copy()
    c = x.isin(codes) & sel
    drop(f'{lab}: DK/NR code', c.sum())
    t = (x >= top) & ~x.isin(codes) & sel if top is not None else pd.Series(False, index=x.index)
    drop(f'{lab}: topcode ({top:,.0f} or more)' if top is not None else f'{lab}: topcode', t.sum())
    x = x.mask(x.isin(codes))
    if top is not None:
        x = x.mask(x >= top)
    miss = x.isna() & sel & ~c & ~t
    drop(f'{lab}: not answered (blank)', miss.sum())
    lo = (x < floor) & sel
    drop(f'{lab}: below floor {floor:,}', lo.sum())
    return x.mask(x < floor)


def base_frame(n):
    return pd.DataFrame(index=range(n))


# --------------------------------------------------------------------------------------------------------------
def envi() -> list[pd.DataFrame]:
    v = read(ZE, 'tvivienda')
    s = 'ENVI'
    v['hh'] = v.folio + '_' + v.viv_sel
    drop('ENVI: dwellings read (not a drop)', 0)
    own = v.p5_1.isin(['4', '5'])
    drop('ENVI P5_1 = 6 (intestada o en litigio): owner questions answered but outside the owner sample', (v.p5_1 == '6').sum())
    ten = v.p5_1 == '1'
    drop('ENVI P5_1 = 2, 3, 7 (borrowed or other): no rent or value asked', v.p5_1.isin(['2', '3', '7']).sum())
    rent_o = clean_amount(num(v.p5_8), [99888, 99999], 98000, RENT_FLOOR_M, 'ENVI owner rent P5_8', own)
    val_o = clean_amount(num(v.p5_9), [999999888, 999999999], 9e8, VALUE_FLOOR, 'ENVI owner value P5_9', own)
    rent_t = clean_amount(num(v.p5_2), [999999888, 999999999], None, RENT_FLOOR_M, 'ENVI tenant rent P5_2', ten)
    # traits
    m2 = num(v.p4_21_1).where(lambda x: (x >= 9) & (x <= 991))
    age = num(v.p4_19_1, (98, 99))
    pp = num(v.p5_14, (999999888, 999999999)).mask(lambda x: x >= 9e8)
    pp = pp.where(v.p5_14a != '2', pp / 1000.0)
    pyr = num(v.p5_13_1, (9999,))
    bought = v.p5_12.isin(['1', '2']) & pyr.between(1900, 2020) & pp.notna()
    t = pd.DataFrame({
        'hh': v.hh, 'household_id': s + ':' + v.hh, 'psu': s + ':' + v.upm_dis, 'stratum': s + ':' + v.est_dis,
        'geo_upm': s + ':' + v.upm_dis, 'geo_design_stratum': s + ':' + v.est_dis,
        'geo_state_x_locality_size': v.ent.str.zfill(2) + '_' + v.tloc, 'geo_state': v.ent.str.zfill(2),
        'weight': num(v.factor),
        'type': np.select([v.p4_3.isin(['1', '2', '3']), v.p4_3.isin(['4', '6'])], ['house', 'flat'], 'other'),
        'floor_area_m2': m2, 'rooms': num(v.p4_10a), 'bedrooms': num(v.p4_10),
        'built_year': (2020 - age).where(age.notna()),
        'x_floor_area_band': band(m2, M2_CUTS, v.p4_21_2.where(v.p4_21_2 != '9'), 'm'),
        'x_age_band': band(age, AGE_CUTS, v.p4_19_2.where(v.p4_19_2 != '9'), 'a'),
        'x_wall': catp(v.p4_4, 'E'), 'x_roof': catp(v.p4_5, 'E'), 'x_floor_material': catp(v.p4_6, 'E'),
        'x_toilet': catp(v.p4_11, 'E'), 'x_drainage': catp(v.p4_15, 'E'), 'x_water': catp(v.p4_14, 'E'),
        'x_bathrooms': None, 'x_socio_stratum': None,
        'x_purchase_price': pp.where(bought), 'x_purchase_year': pyr.where(bought),
        'x_tenure_code': 'P5_1=' + v.p5_1.fillna(''),
        'x_landlord_type': v.p5_3.map({'1': 'relative_or_friend', '2': 'agency_or_company', '3': 'other'}),
        'x_contract': v.p5_4.map({'1': True, '2': False}),
        'source': v._src})
    t['x_value_bracket_code'] = None
    out = []
    o = t[own].copy()
    o['respondent_role'] = 'owner_occupier'
    o['flag_nonstandard_let'] = False
    o['x_landlord_type'] = None
    o['x_contract'] = None
    out.append(side_rows(o, rent_o[own] * 12, 'rent', 'owner_hypothetical', 'ENVI P5_8 rent if let (monthly x 12)', s))
    out.append(side_rows(o, val_o[own], 'price', 'self_report', 'ENVI P5_9 value if sold now', s))
    tt = t[ten].copy()
    tt['respondent_role'] = 'tenant'
    tt['flag_nonstandard_let'] = (tt.x_landlord_type == 'relative_or_friend').values
    tt['x_purchase_price'] = np.nan
    tt['x_purchase_year'] = np.nan
    out.append(side_rows(tt, rent_t[ten] * 12, 'rent', 'tenant_reported', 'ENVI P5_2 rent paid (monthly x 12)', s))
    # let second dwellings
    s2 = read(ZE, 'tseg_viv2')
    s2['hh'] = s2.folio + '_' + s2.viv_sel
    geo = t.drop_duplicates('hh').set_index('hh')
    for sec, use, rr, vv, typ, rooms, m2b, abroad in (
            ('7', 'p7_28', 'p7_29', 'p7_31', 'p7_33', 'p7_37', 'p7_38_2', 'p7_9'),
            ('8', 'p8_20', 'p8_21', 'p8_23', 'p8_25', 'p8_29', 'p8_30_2', 'p8_1')):
        has = s2[vv].notna() | s2[rr].notna()
        let = has & (s2[use] == '1')
        ab = let & (s2[abroad] == '2')
        drop(f'ENVI second dwelling section {sec}: let but abroad', ab.sum())
        sel = let & ~ab
        r = clean_amount(num(s2[rr]), [99888, 99999], 98000, RENT_FLOOR_M, f'ENVI let second dwelling rent {rr.upper()}', sel)
        val = clean_amount(num(s2[vv]), [999999888, 999999999], 9e8, VALUE_FLOOR, f'ENVI let second dwelling value {vv.upper()}', sel)
        q = s2[sel]
        L = pd.DataFrame({
            'hh': q.hh.values, 'household_id': s + ':' + q.hh.values, 'psu': s + ':' + q.upm_dis.values,
            'stratum': s + ':' + q.est_dis.values, 'geo_upm': None, 'geo_design_stratum': None,
            'geo_state_x_locality_size': None, 'geo_state': q.ent.str.zfill(2).values, 'weight': num(q.factor).values,
            'type': np.select([q[typ].isin(['1', '3']).values, (q[typ] == '2').values], ['house', 'flat'], 'other'),
            'floor_area_m2': np.nan, 'rooms': num(q[rooms], (99,)).values, 'bedrooms': np.nan, 'built_year': np.nan,
            'x_floor_area_band': ('mb' + q[m2b].fillna('na')).where(q[m2b].fillna('9') != '9', 'mbna').values,
            'x_age_band': 'ana', 'x_wall': None, 'x_roof': None, 'x_floor_material': None, 'x_toilet': None,
            'x_drainage': None, 'x_water': None, 'x_bathrooms': None, 'x_socio_stratum': None,
            'x_purchase_price': np.nan, 'x_purchase_year': np.nan, 'x_tenure_code': f'tseg_viv2 section {sec}',
            'x_landlord_type': None, 'x_contract': None, 'x_value_bracket_code': None, 'source': q._src.values,
            'respondent_role': 'landlord', 'flag_nonstandard_let': False})
        L['hh'] = L.hh + ':h' + q.hogar.values + ':sec' + sec
        out.append(side_rows(L, (r[sel] * 12).values, 'rent', 'landlord_reported',
                             f'ENVI P{sec} let second dwelling rent charged (monthly x 12)', s, x_geo=True))
        out.append(side_rows(L, val[sel].values, 'price', 'self_report',
                             f'ENVI P{sec} let second dwelling value if sold now', s, x_geo=True))
    return out


def enfih() -> list[pd.DataFrame]:
    f = read(ZF, 'tvivienda')
    s = 'ENFIH'
    f['hh'] = f.folio + '_' + f.viv_sel
    own = f.p4_1 == '1'
    ten = f.p4_1 == '2'
    drop('ENFIH P4_1 = 3, 4, 5 (borrowed, litigation, other): no owner rent or value (P4_7 hypothetical rent of '
         'borrowers not used)', f.p4_1.isin(['3', '4', '5']).sum())
    rent_o = clean_amount(num(f.p4_9), [999888, 999999], None, RENT_FLOOR_M, 'ENFIH owner rent P4_9', own)
    vraw = num(f.p4_10)
    val_o = clean_amount(vraw, [999999888, 999999999], 9e8, VALUE_FLOOR, 'ENFIH owner value P4_10', own)
    brk = f.p4_10a.where(f.p4_10a.isin(list('123456')))
    drop('ENFIH owner value P4_10 DK/NR with a bracket answer P4_10A (no price row; code kept on the rent row)',
         (own & brk.notna()).sum())
    rent_t = clean_amount(num(f.p4_6), [999888, 999999], None, RENT_FLOOR_M, 'ENFIH tenant rent P4_6', ten)
    m2 = num(f.p3_9_1).where(lambda x: (x >= 9) & (x <= 995))
    age = num(f.p3_7_1, (98, 99))
    pp = num(f.p4_14_1, (999999888, 999999999))
    pp = pp.where(f.p4_14_2 != '1', pp / 1000.0)
    pyr = num(f.p4_11, (9999,))
    bought = f.p4_12.isin(['1', '2']) & pyr.between(1900, 2019) & pp.notna()
    t = pd.DataFrame({
        'hh': f.hh, 'household_id': s + ':' + f.hh, 'psu': s + ':' + f.upm_dis, 'stratum': s + ':' + f.edis,
        'geo_upm': s + ':' + f.upm_dis, 'geo_design_stratum': s + ':' + f.edis,
        'geo_state_x_locality_size': f.ent.str.zfill(2) + '_' + f.tloc, 'geo_state': f.ent.str.zfill(2),
        'weight': num(f.fac_viv),
        'type': np.select([f.p3_0.isin(['1', '3']), f.p3_0 == '2'], ['house', 'flat'], 'other'),
        'floor_area_m2': m2, 'rooms': num(f.p3_2, (99,)), 'bedrooms': num(f.p3_1, (99,)),
        'built_year': (2019 - age).where(age.notna()),
        'x_floor_area_band': band(m2, M2_CUTS, f.p3_9_2.where(f.p3_9_2 != '9'), 'm'),
        'x_age_band': band(age, AGE_CUTS, f.p3_7_2.where(f.p3_7_2 != '9'), 'a'),
        'x_wall': None, 'x_roof': None, 'x_floor_material': None,
        'x_toilet': catp(f.p3_3, 'F'), 'x_drainage': catp(f.p3_5, 'F'), 'x_water': None,
        'x_bathrooms': catp(num(f.p3_4).clip(upper=4).astype('Int64').astype(str), 'F', na=('<NA>',)),
        'x_socio_stratum': 'F' + f.estrato.fillna('na'),
        'x_purchase_price': pp.where(bought), 'x_purchase_year': pyr.where(bought),
        'x_tenure_code': 'P4_1=' + f.p4_1.fillna(''),
        'x_landlord_type': f.p4_5.map({'1': 'relative_or_friend', '2': 'relative_or_friend', '3': 'other_or_agency'}),
        'x_contract': None, 'x_value_bracket_code': brk, 'source': f._src})
    out = []
    o = t[own].copy()
    o['respondent_role'] = 'owner_occupier'
    o['flag_nonstandard_let'] = False
    o['x_landlord_type'] = None
    out.append(side_rows(o, rent_o[own] * 12, 'rent', 'owner_hypothetical', 'ENFIH P4_9 rent if let (monthly x 12)', s))
    o2 = o.copy()
    o2['x_value_bracket_code'] = None
    out.append(side_rows(o2, val_o[own], 'price', 'self_report', 'ENFIH P4_10 current value (exact answer)', s))
    tt = t[ten].copy()
    tt['respondent_role'] = 'tenant'
    tt['flag_nonstandard_let'] = (tt.x_landlord_type == 'relative_or_friend').values
    tt['x_purchase_price'] = np.nan
    tt['x_purchase_year'] = np.nan
    tt['x_value_bracket_code'] = None
    out.append(side_rows(tt, rent_t[ten] * 12, 'rent', 'tenant_reported', 'ENFIH P4_6 rent paid (monthly x 12)', s))
    # landlords: selected person with rent income who owns exactly one other property, a wholly owned dwelling let
    mo = read(ZF, 'tmodulo')
    mo['pkey'] = mo.folio + '_' + mo.viv_sel + '_' + mo.hogar + '_' + mo.n_ren
    rr = num(mo.p10_2_6_1, (9999888, 9999999))
    per = mo.p10_2_6_2.map({'1': 52, '2': 24, '3': 12, '4': 6, '5': 4, '6': 2, '7': 1})
    mo['rent_y'] = rr * per
    tp = read(ZF, 'tpropiedad')
    tp['pkey'] = tp.folio + '_' + tp.viv_sel + '_' + tp.hogar + '_' + tp.n_ren
    cnt = tp.groupby('pkey').agg(nprop=('consec', 'size'), typ=('p5_4', 'first'), use=('p5_5', 'first'),
                                 full=('p5_6', 'first'), val=('p5_10', 'first'), w=('factor', 'first'),
                                 upm=('upm_dis', 'first'), edis=('edis', 'first'), src=('_src', 'first'))
    rec = mo[mo.p10_1_6 == '1'][['pkey', 'rent_y', 'folio', 'viv_sel', 'hogar', 'n_ren']]
    L = rec.merge(cnt, left_on='pkey', right_index=True, how='inner')
    drop('ENFIH persons receiving property rent with no property record', len(rec) - len(L))
    keep = (L.nprop == 1) & (L.typ == '1') & (L.use == '4') & (L.full == '1')
    drop('ENFIH rent recipients not owning exactly one wholly owned let dwelling (rent not attributable)', (~keep).sum())
    L = L[keep].copy()
    L['hh'] = L.folio + '_' + L.viv_sel
    L = L.merge(t[['hh', 'geo_state']], on='hh', how='left')
    r = clean_amount(L.rent_y.reset_index(drop=True), [], None, 12 * RENT_FLOOR_M, 'ENFIH landlord rent received (annual)',
                     pd.Series(True, index=range(len(L))))
    val = clean_amount(num(L.val).reset_index(drop=True), [999999888, 999999999], 9e8, VALUE_FLOOR,
                       'ENFIH landlord property value P5_10', pd.Series(True, index=range(len(L))))
    L = L.reset_index(drop=True)
    LL = pd.DataFrame({
        'hh': L.pkey + ':prop1', 'household_id': s + ':' + L.hh, 'psu': s + ':' + L.upm, 'stratum': s + ':' + L.edis,
        'geo_upm': None, 'geo_design_stratum': None, 'geo_state_x_locality_size': None, 'geo_state': L.geo_state,
        'weight': num(L.w), 'type': 'other', 'floor_area_m2': np.nan, 'rooms': np.nan, 'bedrooms': np.nan,
        'built_year': np.nan, 'x_floor_area_band': 'mbna', 'x_age_band': 'ana', 'x_wall': None, 'x_roof': None,
        'x_floor_material': None, 'x_toilet': None, 'x_drainage': None, 'x_water': None, 'x_bathrooms': None,
        'x_socio_stratum': None, 'x_purchase_price': np.nan, 'x_purchase_year': np.nan,
        'x_tenure_code': 'tpropiedad P5_4=1 P5_5=4 P5_6=1', 'x_landlord_type': None, 'x_contract': None,
        'x_value_bracket_code': None, 'source': L.src, 'respondent_role': 'landlord', 'flag_nonstandard_let': False})
    out.append(side_rows(LL, r.values, 'rent', 'landlord_reported',
                         'ENFIH P10_2_6 rent received x frequency (sole let dwelling)', s, x_geo=True))
    out.append(side_rows(LL, val.values, 'price', 'self_report', 'ENFIH tpropiedad P5_10 value of let dwelling', s,
                         x_geo=True))
    return out


def side_rows(t: pd.DataFrame, value, side: str, concept: str, detail: str, survey: str, x_geo=False) -> pd.DataFrame:
    d = t.copy().reset_index(drop=True)
    d['value_nominal'] = np.asarray(value, dtype=float)
    n0 = len(d)
    d = d[np.isfinite(d.value_nominal) & (d.value_nominal > 0)]
    drop(f'{survey} {d.respondent_role.iloc[0] if len(d) else ""} {side}: no usable amount (row not written)', n0 - len(d))
    d['side'] = side
    d['concept'] = concept
    d['concept_detail'] = detail
    d['x_survey'] = survey
    d['x_geo_household_location'] = bool(x_geo)
    return d


def build() -> Path:
    DROPS.clear()
    parts = envi() + enfih()
    df = pd.concat(parts, ignore_index=True)
    df = df.drop(columns=[c for c in df.columns if c.startswith('drop_')], errors='ignore')
    yr = df.x_survey.map({'ENVI': 2020, 'ENFIH': 2019})
    obj = df.x_survey + ':' + df.hh
    df['object_id'] = obj
    df['obs_id'] = obj + ':' + df.respondent_role + ':' + df.side
    df['dataset'] = SLUG
    df['object_level'] = 'survey_dwelling'
    df['date'] = pd.to_datetime(df.x_survey.map({'ENVI': '2020-10-26', 'ENFIH': '2019-10-07'}))
    df['period'] = yr.astype(str)
    df['wave'] = df.x_survey + yr.astype(str)
    df['survey_year'] = yr.astype(int)
    df['deposit_nominal'] = np.nan
    df['value_real'] = np.nan
    df['currency'] = 'MXN'
    df['floor_level'] = np.nan
    df['new_build'] = pd.array([pd.NA] * len(df), dtype='boolean')
    df['flag_regulated'] = False
    df['flag_social'] = False
    df['flag_renewal'] = pd.array([pd.NA] * len(df), dtype='boolean')
    df['flag_nonstandard_let'] = df.flag_nonstandard_let.astype(bool)
    df['geo_national'] = 'MX'
    df['cluster'] = df.psu
    nw = int((~(df.weight > 0)).sum())
    DROPS['(kept, not dropped) survey weight missing or <= 0, set to 1'] = nw
    df['weight'] = df.weight.where(df.weight > 0, 1.0).fillna(1.0).astype(float)
    v = df.value_nominal
    rent_m = v / 12
    df['x_value_heaped'] = np.where(df.side == 'price', (v % 100000 == 0), False)
    df['x_rent_heaped'] = np.where(df.side == 'rent', (np.round(rent_m, 6) % 500 == 0), False)
    df['x_value_bracket'] = False
    df['dwelling_rule'] = np.where(df.respondent_role == 'landlord',
                                   'let property of the household (one object per property record); cross-section',
                                   'interviewed dwelling (survey prefix + FOLIO_VIVSEL); cross-section, no panel')
    for b in ['band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5']:
        df[b] = None
    if df.obs_id.duplicated().any():
        raise RuntimeError(f'duplicate obs_id: {df.obs_id[df.obs_id.duplicated()].head().tolist()}')
    cfg = load_config(SLUG)
    df, band_info = attach_bands(df, SLUG, cfg['admin_levels'])
    cols = list(SCHEMA) + GEO + EXTRA
    df = df[cols].copy()
    str_cols = ['obs_id', 'object_id', 'household_id', 'psu', 'stratum', 'cluster', 'wave', 'concept_detail',
                'x_value_bracket_code', 'x_tenure_code', 'x_landlord_type', 'x_floor_area_band', 'x_age_band', 'x_wall',
                'x_roof', 'x_floor_material', 'x_toilet', 'x_drainage', 'x_water', 'x_bathrooms', 'x_socio_stratum',
                'dwelling_rule', 'source'] + GEO + [f'band_B{i}' for i in range(1, 6)]
    for c in str_cols:
        df[c] = df[c].astype('string')
    df['x_contract'] = df.x_contract.astype('boolean')
    for c in ['x_value_heaped', 'x_rent_heaped', 'x_value_bracket', 'x_geo_household_location', 'flag_regulated',
              'flag_social']:
        df[c] = df[c].astype(bool)
    for c in ['floor_area_m2', 'rooms', 'bedrooms', 'built_year', 'x_purchase_price', 'x_purchase_year']:
        df[c] = pd.to_numeric(df[c], errors='coerce').astype(float)
    status = validate_records(df, cfg)
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    df.to_parquet(OUT, index=False)
    own = df[df.respondent_role == 'owner_occupier']
    heap = {}
    for s_ in ['ENVI', 'ENFIH']:
        p = own[(own.x_survey == s_) & (own.side == 'price')]
        r = own[(own.x_survey == s_) & (own.side == 'rent')]
        heap[s_] = {'owner values multiple of 100,000': round(float(p.x_value_heaped.mean()), 4),
                    'owner values multiple of 50,000': round(float((p.value_nominal % 50000 == 0).mean()), 4),
                    'owner monthly rents multiple of 500': round(float(r.x_rent_heaped.mean()), 4),
                    'owner monthly rents multiple of 1,000': round(float(((r.value_nominal / 12).round(6) % 1000 == 0).mean()), 4)}
    meta = {
        'slug': SLUG, 'adapter_version': ADAPTER_VERSION, 'built': datetime.now().isoformat(timespec='seconds'),
        'records': str(OUT), 'records_sha256': file_sha256(OUT), 'rows': int(len(df)),
        'validation': status, 'bands': band_info,
        'rows_by_survey_role_side_concept': {f'{a}|{b}|{c}|{d}': int(n) for (a, b, c, d), n in
                                             df.groupby(['wave', 'respondent_role', 'side', 'concept']).size().items()},
        'heaping': heap, 'dropped': DROPS, 'zip_members_read': MEMBERS,
        'tvivienda_version': 'ENVI tvivienda member dated 2024-03-27 with change log dated 2024-04-01 '
                             '(tvivienda_envi_2020_bitacora_de_cambios.csv): the replaced INEGI version (P4_25_6 '
                             'yes/no corrected); P4_25_6 is not used here',
        'sources': [{'path': str(p), 'bytes': p.stat().st_size, 'sha256': file_sha256(p)} for p in (ZE, ZF)],
    }
    META.write_text(json.dumps(meta, indent=1, default=str), encoding='utf-8')
    print(json.dumps({k: meta[k] for k in ['rows', 'rows_by_survey_role_side_concept', 'heaping', 'bands']}, indent=1, default=str))
    print('validation warnings:', status['warnings'])
    print(f'wrote {OUT} ({len(df):,} rows)')
    return OUT


# --------------------------------------------------------------------------------------------------------------
def sanity(path: Path = OUT) -> dict:
    """Descriptive same-dwelling OLS of ln annual rent on ln value within UPM (C0), sanity only, not a result."""
    df = pd.read_parquet(path)
    df = df[~df.flag_nonstandard_let]
    df['l'] = np.log(df.value_nominal)
    g = df.groupby(['wave', 'respondent_role', 'side'])['l']
    lo, hi = g.transform(lambda s: s.quantile(.01)), g.transform(lambda s: s.quantile(.99))
    df = df[(df.l >= lo) & (df.l <= hi)]
    R = df[df.side == 'rent']
    P = df[df.side == 'price']
    keep = ['object_id', 'l', 'weight', 'geo_upm', 'geo_state', 'psu', 'wave', 'respondent_role', 'x_value_heaped',
            'type']
    M = R[keep + ['x_rent_heaped']].merge(P[keep], on=['object_id', 'wave', 'respondent_role'], suffixes=('_r', '_v'))
    res = {'pairs_after_trim': M.groupby(['wave', 'respondent_role']).size().to_dict()}

    def within(d, fe, w=False, cl='psu_r'):
        d = d[d[fe].notna()]
        d = d[d.groupby(fe)[fe].transform('size') > 1]
        if len(d) < 30:
            return None
        ww = d.weight_r if w else pd.Series(1.0, index=d.index)
        gm = lambda c: (d[c] * ww).groupby(d[fe]).transform('sum') / ww.groupby(d[fe]).transform('sum')
        y, x = d.l_r - gm('l_r'), d.l_v - gm('l_v')
        b = float((ww * x * y).sum() / (ww * x * x).sum())
        u = y - b * x
        s = (ww * x * u).groupby(d[cl]).sum()
        G = len(s)
        se = float(np.sqrt((s ** 2).sum() * G / max(G - 1, 1)) / (ww * x * x).sum())
        return {'slope': round(b, 4), 'se_upm': round(se, 4), 'N': int(len(d)), 'clusters': int(G)}

    for wave in ['ENVI2020', 'ENFIH2019']:
        o = M[(M.wave == wave) & (M.respondent_role == 'owner_occupier')]
        res[f'{wave} owners within UPM, unweighted'] = within(o, 'geo_upm_r')
        res[f'{wave} owners within UPM, weighted'] = within(o, 'geo_upm_r', w=True)
        res[f'{wave} owners within UPM, weighted, value heaped (multiple of 100k)'] = within(o[o.x_value_heaped_v], 'geo_upm_r', w=True)
        res[f'{wave} owners within UPM, weighted, value not heaped'] = within(o[~o.x_value_heaped_v], 'geo_upm_r', w=True)
        res[f'{wave} owners within UPM, weighted, houses'] = within(o[o.type_r == 'house'], 'geo_upm_r', w=True)
        res[f'{wave} owners within state, weighted'] = within(o, 'geo_state_r', w=True)
        la = M[(M.wave == wave) & (M.respondent_role == 'landlord')]
        res[f'{wave} landlords within household state, weighted'] = within(la, 'geo_state_r', w=True)
        res[f'{wave} landlords within household state, unweighted'] = within(la, 'geo_state_r')
    for k, v in res.items():
        print(k, v, flush=True)
    return res


if __name__ == '__main__':
    if '--sanity' in sys.argv:
        sanity()
    else:
        build()
