"""Adapter: Italy SHIW historical database v12.2 (Banca d'Italia) -> common records (std/SPEC.md s.2, s.9, s.10).

Sources (Stata files read in memory, never executed; the same files as intl/survey_ladder_c/shiw_ladder.py):
  D:/Housing Data/it_shiw/raw/extracted/storico_stata/STATA/{comp,peso,immp,imma}.dta
Waves 1989-2022 (1989, 1991, 1993, 1995, 1998, then biennial to 2016, 2020, 2022). The 1977-1987 waves are on disk
but excluded (registry: unused by the ledger; ANPOS and ANABIT coverage and the property modules differ).
All amounts in the historical database are in euro (lire years converted at 1,936.27 lire per euro by the Bank;
e.g. 100 million lire = EUR 51,645.69 appears as a modal 1989 value). Rents are stored as annual amounts.

Three respondent roles, kept as separate concepts (SPEC 10.3), each with rent and value of the same dwelling:
  owner_occupier  IMMP RESID=1, TIPOIMM=1 (main residence, a dwelling): rent = AFFIMP (owner's estimate of the annual
                  rent the home would fetch; concept owner_hypothetical); price = VALABIT (owner's value; self_report).
  tenant          IMMA RESID=1, TIPOUSO=1 (rent paid): rent = AFFPAG (annual rent actually paid; tenant_reported);
                  price = IMMA VALABIT (tenant's guess of the dwelling's value; self_report). Usufruct / free use
                  (TIPOUSO=2) is dropped (no rent). Landlord type from PROPRIET (1989-2022), PROPRIEN (1993-2016),
                  PROPRIEN2 (2020-2022); contract type TIPOAFF (1993-2010), TIPOAFFN (2012-2016), TIPOAFF2 (2020-22).
  landlord        IMMP RESID=0, TIPOIMM=1, USOIMM=4 (let all year to a person or household), AFFEFF>0, QPRO=100:
                  rent = AFFEFF (annual rent received; landlord_reported); price = VALABIT (self_report).
Same-dwelling rule (shiw_ladder.py): household NQUEST plus the same year of acquisition ANPOS (owners, landlords) or
the same year of moving in ANABIT (tenants). object_id = NQUEST|role|year. Where the year is missing, or where a
household reports two let dwellings with the same ANPOS in a wave, the object is wave-specific (cannot persist).
Geography: head's region IREG (20, B4), municipality-size class ACOM5 (5 classes, not geographic), AREA3, Italy;
geo_region_x_size = region x size class (finest cell, non-administrative; default cluster). No PSU or stratum in the
public file. Weight: PESO (historical-database sampling weight, raked to ISTAT margins).

Run from the project root:  py std/adapters/italy_shiw.py   (add --sanity for the report statistics)
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'std'))
from common import validate_records, load_config, attach_bands, file_sha256, RECORDS_DIR, SCHEMA  # noqa: E402

SLUG = 'italy_shiw'
ADAPTER_VERSION = '1.0 (2026-11-14)'
RAW = Path('D:/Housing Data/it_shiw/raw/extracted/storico_stata/STATA')
FILES = ['comp', 'peso', 'immp', 'imma']
OUT = RECORDS_DIR / f'{SLUG}.parquet'
META = RECORDS_DIR / f'{SLUG}_meta.json'
WAVES = [1989, 1991, 1993, 1995, 1998, 2000, 2002, 2004, 2006, 2008, 2010, 2012, 2014, 2016, 2020, 2022]
LIRE = 1936.27
VALUE_FLOOR, RENT_FLOOR = 5000.0, 120.0   # gross-error floors of shiw_ladder.py (EUR value, EUR annual rent)

GEO = ['geo_region_x_size', 'geo_municipality_size_class', 'geo_region', 'geo_macro_area', 'geo_national']
EXTRA = ['respondent_role', 'concept_detail', 'household_id', 'psu', 'stratum', 'survey_year', 'x_value_heaped',
         'x_rent_heaped', 'x_value_bracket', 'dwelling_rule', 'source', 'year_key', 'landlord_type', 'contract_type',
         'ownership_share', 'two_plus_bathrooms', 'rating', 'loc_ubic', 'loc_ubic2', 'built_bin', 'object_persistent']
DROPS: dict[str, int] = {}


def drop(reason, n):
    DROPS[reason] = DROPS.get(reason, 0) + int(n)


def rd(n):
    return pd.read_stata(RAW / f'{n}.dta', convert_categoricals=False)


def heaped(eur: pd.Series, year: pd.Series, unit_eur: float, unit_lire: float) -> pd.Series:
    """Round-number flag: multiple of unit_eur (euro answers, 2002+) or of unit_lire lire (pre-2002 answers,
    converted back to lire), within half a currency unit."""
    lire = eur * LIRE
    e = (np.abs(eur / unit_eur - np.round(eur / unit_eur)) * unit_eur) < 0.5
    li = (np.abs(lire / unit_lire - np.round(lire / unit_lire)) * unit_lire) < LIRE * 0.5
    return pd.Series(np.where(year >= 2002, e, li), index=eur.index).astype(bool)


def traits(d: pd.DataFrame) -> pd.DataFrame:
    sup = d['supab'].where((d['supab'] >= 10) & (d['supab'] <= 1500))
    yb = d['ancostr'].where((d['ancostr'] >= 1000) & (d['ancostr'] <= d['anno']))
    t = pd.DataFrame(index=d.index)
    t['floor_area_m2'] = sup.astype(float)
    t['built_year'] = yb.astype(float)
    t['built_bin'] = pd.cut(yb, [0, 1918, 1945, 1960, 1970, 1980, 1990, 2000, 2010, 3000], labels=False).map(
        lambda x: f'b{int(x)}' if pd.notna(x) else None)
    t['two_plus_bathrooms'] = d['bagni'].map(lambda x: f'{int(x)}' if pd.notna(x) else None)
    # rating: CATABIT (8 codes, to 2008) and CATABITN (6 codes, from 2010) kept as distinct codings
    cat = d['catabit'].map(lambda x: f'a{int(x)}' if pd.notna(x) else None)
    catn = d['catabitn'].map(lambda x: f'n{int(x)}' if pd.notna(x) else None)
    t['rating'] = cat.fillna(catn)
    ub = d['ubic'].map(lambda x: f'u{int(x)}' if pd.notna(x) else None) if 'ubic' in d else None
    ub1 = d['ubic1'].map(lambda x: f'v{int(x)}' if pd.notna(x) else None)
    t['loc_ubic'] = ub.fillna(ub1) if ub is not None else ub1
    t['loc_ubic2'] = d['ubic2'].map(lambda x: f'w{int(x)}' if pd.notna(x) else None)
    return t


def build() -> Path:
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    DROPS.clear()
    raw = {n: rd(n) for n in FILES}
    for n in ['immp', 'imma']:
        dup = raw[n].duplicated()
        drop(f'{n}: exact duplicate rows, all waves (SPEC 10.7)', dup.sum())
        raw[n] = raw[n][~dup]
    comp = raw['comp']
    head = comp.sort_values('nord').groupby(['anno', 'nquest'], as_index=False).first()[
        ['anno', 'nquest', 'ireg', 'acom5', 'area3']]
    hh = head.merge(raw['peso'][['anno', 'nquest', 'peso']], on=['anno', 'nquest'], how='left')
    immp, imma = raw['immp'], raw['imma']
    immp = immp[immp.anno.isin(WAVES)]
    imma = imma[imma.anno.isin(WAVES)]

    # ---- owners, main residence
    own = immp[(immp.resid == 1) & (immp.tipoimm == 1)].copy()
    own['role'], own['rent'], own['ykey'] = 'owner_occupier', own['affimp'], own['anpos']
    # ---- tenants paying rent
    ten = imma[imma.resid == 1].copy()
    drop('tenant: usufruct or free use (TIPOUSO=2), no rent paid', (ten.tipouso != 1).sum())
    ten = ten[ten.tipouso == 1].copy()
    ten['role'], ten['rent'], ten['ykey'] = 'tenant', ten['affpag'], ten['anabit']
    # ---- landlords: dwellings let all year to a household, wholly owned
    lan0 = immp[(immp.resid == 0) & (immp.tipoimm == 1) & immp.usoimm.isin([4, 5, 6, 7])]
    drop('landlord: let part of year or to a firm/organisation (USOIMM 5, 6, 7)', (lan0.usoimm != 4).sum())
    lan0 = lan0[lan0.usoimm == 4]
    drop('landlord: AFFEFF missing or zero', (~(lan0.affeff > 0)).sum())
    lan0 = lan0[lan0.affeff > 0]
    drop('landlord: household owns less than 100 percent (QPRO<100; rent and value shares may differ)', (lan0.qpro != 100).sum())
    lan = lan0[lan0.qpro == 100].copy()
    lan['role'], lan['rent'], lan['ykey'] = 'landlord', lan['affeff'], lan['anpos']

    d = pd.concat([own, ten, lan], ignore_index=True, sort=False)
    d = d.merge(hh, on=['anno', 'nquest'], how='left')
    nogeo = d.ireg.isna() | d.acom5.isna()
    drop('no household region or size class in COMP', nogeo.sum())
    d = d[~nogeo].copy()
    for c, lab in [('valabit', 'value'), ('rent', 'rent')]:
        bad = ~(d[c] > 0)
        drop(f'{lab}: missing or non-positive (whole dwelling-wave dropped for that side)', bad.sum())
    d['ok_v'] = d.valabit >= VALUE_FLOOR
    d['ok_r'] = d.rent >= RENT_FLOOR
    drop('value: positive but below EUR 5,000 (gross-error floor, shiw_ladder.py)', ((d.valabit > 0) & ~d.ok_v).sum())
    drop('rent: positive but below EUR 120 a year (gross-error floor, shiw_ladder.py)', ((d.rent > 0) & ~d.ok_r).sum())

    # ---- object ids (same-dwelling rule)
    rk = d.role.map({'owner_occupier': 'O', 'tenant': 'T', 'landlord': 'L'})
    nq = d.nquest.astype('int64').astype(str)
    yk = d.ykey.map(lambda x: str(int(x)) if pd.notna(x) else '')
    base = nq + '|' + rk + '|' + yk
    seq = d.groupby(['anno', 'nquest', 'role', 'ykey'], dropna=False).cumcount()
    amb = d.groupby(['anno', 'nquest', 'role', 'ykey'], dropna=False)['nquest'].transform('size') > 1
    persist = (yk != '') & ~amb
    d['object_id'] = np.where(persist, base, base + '|w' + d.anno.astype(int).astype(str) + '_' + seq.astype(str))
    d['object_persistent'] = persist
    d['dwelling_rule'] = np.where(d.role == 'tenant', 'NQUEST + same year of moving in (ANABIT)',
                                  'NQUEST + same year of acquisition (ANPOS)')
    d.loc[~persist, 'dwelling_rule'] = d.loc[~persist, 'dwelling_rule'] + '; key missing or not unique in wave: wave-specific object'

    # ---- tenant landlord and contract type, flags
    pn = d.get('proprien')
    pn2 = d.get('proprien2')
    lt = pd.Series(None, index=d.index, dtype=object)
    lt[d.propriet == 1] = 'private_individual'
    lt[d.propriet == 2] = 'other_unknown'
    lt[pn.isin([2])] = 'private_firm'
    lt[pn.isin([3])] = 'pension_fund'
    lt[pn.isin([4, 5])] = 'public'
    lt[pn.isin([6])] = 'other'
    lt[pn2.isin([1])] = 'relatives'
    lt[pn2.isin([2])] = 'private_individual'
    lt[pn2.isin([3])] = 'private_firm'
    lt[pn2.isin([4])] = 'public'
    lt[pn2.isin([5])] = 'other'
    lt[d.role != 'tenant'] = None
    d['landlord_type'] = lt
    ct = pd.Series(None, index=d.index, dtype=object)
    ct[d.tipoaff.notna()] = 'TIPOAFF' + d.tipoaff[d.tipoaff.notna()].astype(int).astype(str)
    ct[d.tipoaffn.notna()] = 'TIPOAFFN' + d.tipoaffn[d.tipoaffn.notna()].astype(int).astype(str)
    ct[d.tipoaff2.notna()] = 'TIPOAFF2' + d.tipoaff2[d.tipoaff2.notna()].astype(int).astype(str)
    ct[d.role != 'tenant'] = None
    d['contract_type'] = ct
    is_t = d.role == 'tenant'
    social_contract = d.tipoaff.isin([5, 6]) | d.tipoaffn.isin([5, 6]) | d.tipoaff2.isin([4])
    d['flag_social'] = is_t & (lt.isin(['public', 'pension_fund']) | social_contract)
    d['flag_regulated'] = is_t & d.tipoaff.isin([1])          # equo canone (1993-2010)
    d['flag_nonstandard_let'] = is_t & (d.tipoaff.isin([3, 4]) | d.tipoaffn.isin([3, 4]) | d.tipoaff2.isin([3])
                                        | lt.isin(['relatives']))
    # landlord type unknown ('other', 1989-1991 and PROPRIET=2 without detail) stays standard; the main tenant row
    # in the ledger uses private individuals only, so landlord_type is carried for that cut
    t = traits(d)
    d = pd.concat([d, t], axis=1)

    # ---- long records
    rows = []
    for side in ['rent', 'price']:
        x = d[d.ok_r if side == 'rent' else d.ok_v].copy()
        x['side'] = side
        if side == 'rent':
            x['concept'] = x.role.map({'owner_occupier': 'owner_hypothetical', 'tenant': 'tenant_reported',
                                       'landlord': 'landlord_reported'})
            x['concept_detail'] = x.role.map({'owner_occupier': 'IMMP AFFIMP owner estimate of annual rent of own home',
                                              'tenant': 'IMMA AFFPAG annual rent actually paid',
                                              'landlord': 'IMMP AFFEFF annual rent received, dwelling let all year'})
            x['value_nominal'] = x['rent'].astype(float)
        else:
            x['concept'] = 'self_report'
            x['concept_detail'] = x.role.map({'owner_occupier': 'IMMP VALABIT owner value of own home',
                                              'tenant': 'IMMA VALABIT tenant guess of dwelling value',
                                              'landlord': 'IMMP VALABIT owner value of let dwelling'})
            x['value_nominal'] = x['valabit'].astype(float)
        rows.append(x)
    df = pd.concat(rows, ignore_index=True)
    yr = df.anno.astype(int)
    out = pd.DataFrame({
        'dataset': SLUG,
        'obs_id': df.object_id + '|' + yr.astype(str) + '|' + df.side,
        'object_id': df.object_id, 'object_level': 'survey_dwelling', 'side': df.side, 'concept': df.concept,
        'date': pd.to_datetime(yr.astype(str) + '-01-01'), 'period': yr.astype(str),
        'value_nominal': df.value_nominal, 'deposit_nominal': np.nan, 'value_real': np.nan, 'currency': 'EUR',
        'type': None, 'floor_area_m2': df.floor_area_m2, 'bedrooms': np.nan, 'rooms': np.nan,
        'built_year': df.built_year, 'floor_level': np.nan,
        'new_build': pd.array([pd.NA] * len(df), dtype='boolean'),
        'flag_regulated': df.flag_regulated.astype(bool), 'flag_social': df.flag_social.astype(bool),
        'flag_nonstandard_let': df.flag_nonstandard_let.astype(bool),
        'flag_renewal': pd.array([pd.NA] * len(df), dtype='boolean'),
        'geo_region_x_size': df.ireg.astype(int).astype(str) + '_' + df.acom5.astype(int).astype(str),
        'geo_municipality_size_class': 'acom5_' + df.acom5.astype(int).astype(str),
        'geo_region': df.ireg.astype(int).astype(str),
        'geo_macro_area': df.area3.map(lambda x: str(int(x)) if pd.notna(x) else None),
        'geo_national': 'IT',
        'weight': df.peso.astype(float),
        'wave': yr.astype(str),
        'respondent_role': df.role, 'concept_detail': df.concept_detail,
        'household_id': df.nquest.astype('int64').astype(str), 'psu': None, 'stratum': None, 'survey_year': yr,
        'x_value_heaped': np.where(df.side == 'price', heaped(df.value_nominal, yr, 10000, 1e7), False),
        'x_rent_heaped': np.where(df.side == 'rent', heaped(df.value_nominal / 12, yr, 100, 1e5), False),
        'x_value_bracket': False, 'dwelling_rule': df.dwelling_rule,
        'source': np.where(df.role == 'tenant', 'storico_stata/STATA/imma.dta', 'storico_stata/STATA/immp.dta'),
        'year_key': df.ykey.astype(float), 'landlord_type': df.landlord_type, 'contract_type': df.contract_type,
        'ownership_share': df.qpro.astype(float), 'two_plus_bathrooms': df.two_plus_bathrooms, 'rating': df.rating,
        'loc_ubic': df.loc_ubic, 'loc_ubic2': df.loc_ubic2, 'built_bin': df.built_bin,
        'object_persistent': df.object_persistent.astype(bool),
    })
    nw = out.weight.isna() | (out.weight <= 0)
    DROPS['(kept, not dropped) PESO missing or <= 0, set to 1'] = int(nw.sum())
    out.loc[nw, 'weight'] = 1.0
    out['cluster'] = out['geo_region_x_size']
    for b in ['band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5']:
        out[b] = None
    cfg = load_config(SLUG)
    out, band_info = attach_bands(out, SLUG, cfg['admin_levels'])
    cols = list(SCHEMA) + GEO + EXTRA
    out = out[cols]
    for c in ['obs_id', 'object_id', 'object_level', 'side', 'concept', 'period', 'currency', 'type', 'cluster', 'wave',
              'band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5', 'respondent_role', 'concept_detail',
              'household_id', 'psu', 'stratum', 'dwelling_rule', 'source', 'landlord_type', 'contract_type',
              'two_plus_bathrooms', 'rating', 'loc_ubic', 'loc_ubic2', 'built_bin'] + GEO:
        out[c] = out[c].astype('string')
    if out.duplicated().any():
        raise ValueError('duplicate records after build')
    status = validate_records(out, cfg)
    out.to_parquet(OUT, index=False)
    meta = {
        'slug': SLUG, 'adapter_version': ADAPTER_VERSION, 'built': datetime.now().isoformat(timespec='seconds'),
        'records': str(OUT), 'records_sha256': file_sha256(OUT), 'validation': status, 'band_info': band_info,
        'rows': int(len(out)), 'rows_by_side': out.side.value_counts().to_dict(),
        'rows_by_role_side_wave': {f'{a}|{b}|{c}': int(n) for (a, b, c), n in
                                   out.groupby(['respondent_role', 'side', 'wave']).size().items()},
        'dropped': DROPS,
        'currency_note': 'historical database amounts are in euro; lire waves converted by the Bank at 1,936.27',
        'cpi': 'no std/cpi/ITA.csv; value_real null (SPEC 10.6)',
        'sources': [{'path': str(RAW / f'{n}.dta'), 'bytes': (RAW / f'{n}.dta').stat().st_size,
                     'sha256': file_sha256(RAW / f'{n}.dta')} for n in FILES],
    }
    META.write_text(json.dumps(meta, indent=1, default=str), encoding='utf-8')
    print(json.dumps(status, indent=1))
    print(f'wrote {OUT} ({len(out):,} rows)')
    return OUT


# --------------------------------------------------------------------------------------------------------------
# Sanity statistics for the REPORT (descriptive only, not results)
# --------------------------------------------------------------------------------------------------------------
def _within(P, fe, w=None):
    P = P[P.groupby(fe)[fe].transform('size') > 1]
    ww = np.ones(len(P)) if w is None else P[w].values
    g = P[fe]
    def dm(v):
        s = pd.Series(v * ww, index=P.index).groupby(g).transform('sum') / pd.Series(ww, index=P.index).groupby(g).transform('sum')
        return v - s.values
    y, x = dm(P.lr.values), dm(P.lv.values)
    b = (ww * x * y).sum() / (ww * x * x).sum()
    u = y - b * x
    sc = pd.Series(ww * x * u, index=P.index).groupby(P.object_id).sum()
    se = np.sqrt((sc ** 2).sum()) / (ww * x * x).sum()
    sc2 = pd.Series(ww * x * u, index=P.index).groupby(P.cl).sum()
    se2 = np.sqrt((sc2 ** 2).sum()) / (ww * x * x).sum()
    return {'slope': round(float(b), 4), 'se_object': round(float(se), 4), 'se_cell': round(float(se2), 4),
            'N': int(len(P)), 'n_cells_cluster': int(P.cl.nunique())}


def sanity(path: Path = OUT) -> dict:
    r = pd.read_parquet(path)
    r['l'] = np.log(r.value_nominal)
    R = r[r.side == 'rent']
    V = r[r.side == 'price']
    P = R.merge(V[['object_id', 'wave', 'respondent_role', 'l']], on=['object_id', 'wave', 'respondent_role'],
                suffixes=('_r', '_v'))
    P = P.rename(columns={'l_r': 'lr', 'l_v': 'lv'})
    out = {'pairs_same_wave_by_role': P.groupby('respondent_role').size().to_dict()}
    # trims 1/99 of ln rent and ln value separately within wave x role (on pairs)
    g = P.groupby(['wave', 'respondent_role'])
    keep = np.ones(len(P), bool)
    for v in ['lr', 'lv']:
        lo, hi = g[v].transform(lambda s: s.quantile(.01)), g[v].transform(lambda s: s.quantile(.99))
        keep &= P[v].between(lo, hi).values
    T = P[keep].copy()
    T['fe'] = T.geo_region_x_size + '_' + T.wave
    T['cl'] = T.geo_region_x_size
    # other-wave instruments of the same object and role
    ow = T.groupby('object_id').wave.apply(set)
    T['has_other_wave'] = [len(ow[o]) > 1 for o in T.object_id]
    out['pairs_after_trim_by_role'] = T.groupby('respondent_role').size().to_dict()
    out['pairs_with_other_wave_pair_by_role'] = T[T.has_other_wave].groupby('respondent_role').size().to_dict()
    vw = V.groupby('object_id').wave.apply(set)
    rw = R.groupby('object_id').wave.apply(set)
    P['zv'] = [len(vw.get(o, set()) - {w}) > 0 for o, w in zip(P.object_id, P.wave)]
    P['zr'] = [len(rw.get(o, set()) - {w}) > 0 for o, w in zip(P.object_id, P.wave)]
    out['pairs_with_other_wave_value_by_role'] = P[P.zv].groupby('respondent_role').size().to_dict()
    out['pairs_with_other_wave_rent_by_role'] = P[P.zr].groupby('respondent_role').size().to_dict()
    res = {}
    samples = {
        'owners': T[T.respondent_role == 'owner_occupier'],
        'tenants_all_standard': T[(T.respondent_role == 'tenant') & ~T.flag_social & ~T.flag_regulated & ~T.flag_nonstandard_let],
        'tenants_private_individual_landlord_all_contracts': T[(T.respondent_role == 'tenant') & (T.landlord_type == 'private_individual')],
        'tenants_social': T[(T.respondent_role == 'tenant') & T.flag_social],
        'landlords': T[T.respondent_role == 'landlord'],
    }
    for k, s in samples.items():
        res[k] = {'unweighted': _within(s, 'fe'), 'weighted': _within(s, 'fe', 'weight'),
                  'region_x_wave_unweighted': _within(s.assign(fe=s.geo_region + '_' + s.wave), 'fe')}
    out['ols_within_region_x_size_x_wave'] = res
    # cheap other-wave IV sanity for owners: instrument ln value by the object's previous-wave ln value (or next)
    O = T[T.respondent_role == 'owner_occupier'].copy()
    O['wi'] = O.wave.astype(int).map({w: i for i, w in enumerate(WAVES)})
    prev = O[['object_id', 'wi', 'lv']].assign(wi=lambda x: x.wi + 1).rename(columns={'lv': 'z'})
    M = O.merge(prev, on=['object_id', 'wi'], how='inner')
    M = M[M.groupby('fe').fe.transform('size') > 1]
    g = M.fe
    def dm(v):
        return v - pd.Series(v, index=M.index).groupby(g).transform('mean').values
    y, x, z = dm(M.lr.values), dm(M.lv.values), dm(M.z.values)
    b_iv = (y * z).sum() / (x * z).sum()
    b_ols = (y * x).sum() / (x * x).sum()
    out['owners_prev_adjacent_wave_iv'] = {'iv': round(float(b_iv), 4), 'ols_same_sample': round(float(b_ols), 4),
                                           'N': int(len(M)),
                                           'identical_value_share': round(float((np.abs(M.lv - M.z) < 1e-9).mean()), 4)}
    hp = r.groupby(['side', r.survey_year >= 2002]).agg(value_heaped=('x_value_heaped', 'mean'),
                                                       rent_heaped=('x_rent_heaped', 'mean'))
    out['heaping'] = {f'{a}|{"2002+" if b else "pre2002"}': {k: round(float(v), 3) for k, v in row.items()}
                      for (a, b), row in hp.iterrows()}
    out['n_cluster_cells'] = int(r.cluster.nunique())
    print(json.dumps(out, indent=1, default=str))
    return out


if __name__ == '__main__':
    if '--sanity' in sys.argv:
        sanity()
    else:
        build()
