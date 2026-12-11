"""Adapter: South Africa NIDS waves 1-5 public release -> common records (std/SPEC.md s.2, s.9, s.10).

Sources (Stata 14 files read in memory with pandas, never executed; the same files as
intl/south_africa/nids_rent_value.py):
  D:/Housing Data/za_datafirst_nids/raw/extracted/w<k>/*/HHQuestionnaire_W<k>_*.dta   section D housing
  .../hhderived_W<k>_*.dta        province, district council (2011), geotype (2011), weights, W1 cluster
  .../HouseholdRoster_W<k>_*.dta  resident head pid (r_relhead == 1)
  .../Adult_W<k>_*.dta            head's migration answers (a_lvevoth, a_moveyr, a_mvsuby)
  .../Link_File_W5_*.dta          original W1 sample cluster of every pid (incl. W5 top-up)

Questions (section D; see the docstring of intl/south_africa/nids_rent_value.py for the question text):
  W1   h_ownd owns; h_ownrnt owners' rent could collect (D9); h_rnt / h_rntpay non-owners pay rent / amount;
       h_rntpot non-owners paying no rent: rent would pay; h_mrkv all households: market value.
  W2-5 h_rnt all households pay rent; h_rntpay amount; h_rntpot all households paying no rent (owners included):
       rent would pay to stay; h_ownd owns; h_mrkv all households: market value.
Records (one row per household-wave x side x role; SPEC concepts):
  owner_occupier  rent  owner_hypothetical, concept_detail 'W1_h_ownrnt_rent_could_collect' (W1) or
                        'W2W5_h_rntpot_rent_would_pay_to_stay' (W2-W5). Never pooled with each other.
                  price self_report (h_mrkv), concept_detail 'h_mrkv_market_value'.
                  W2-W5 owners who pay rent are not asked D7: price row kept, no rent row (x_owner_pays_rent).
  tenant          rent  tenant_reported (h_rntpay), concept_detail 'h_rntpay_rent_paid'; price self_report
                        (tenant's view of the sale value, h_mrkv).
  tenant, rent-free (non-owner, pays no rent): rent tenant_reported with concept_detail
                        'rentfree_h_rntpot_rent_would_pay' and flag_nonstandard_let True (hypothetical; never in
                        main rows); price self_report, also flagged.
  landlords: not recorded. Adults' rental income (a_incrnt_v) cannot be tied to one property and h_mrkvoth is the
             combined value of all other properties (incl. land and commercial), so no same-property pair exists.
Same-dwelling rule (object_id): adjacent waves are linked when the same pid is the resident head in both waves
  (unique head in each wave), the head says in the later wave's adult questionnaire that he never lived elsewhere or
  moved here (W2: to this suburb) before the earlier wave's interview year, the district council and geotype agree,
  and, when both waves are owner households, the owner pid lists overlap (or the head is listed as owner where one
  wave lists none). This is the 'nomove' rule of nids_rent_value.py, applied to all tenures. object_id = first
  household-wave of the chain. x_link_strict marks links that also have the same dwelling type and rooms +-1.
Geography: geo_w1_cluster (original W1 PSU from the Link_File, modal over household members; W1 own cluster),
  geo_dc_x_geotype, geo_district_council (2011 codes as in std/geo), geo_province, geo_national.
Weights: post-stratified household weight w<k>_wgt (W5 including top-up).

Run from the project root:  py std/adapters/south_africa_nids.py      (sanity: --sanity)
"""
from __future__ import annotations

import glob
import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'std'))
from common import validate_records, load_config, attach_bands, file_sha256, RECORDS_DIR, SCHEMA  # noqa: E402

SLUG = 'south_africa_nids'
ADAPTER_VERSION = '1.0 (2026-11-14)'
RAW = 'D:/Housing Data/za_datafirst_nids/raw/extracted'
OUT = RECORDS_DIR / f'{SLUG}.parquet'
META = RECORDS_DIR / f'{SLUG}_meta.json'
WAVES = [1, 2, 3, 4, 5]
GEO_FIELDS = ['geo_w1_cluster', 'geo_dc_x_geotype', 'geo_district_council', 'geo_province', 'geo_national']
EXTRA = ['respondent_role', 'concept_detail', 'household_id', 'head_pid', 'psu', 'stratum', 'survey_year',
         'x_value_heaped', 'x_rent_heaped', 'x_value_bracket', 'dwelling_rule', 'source', 'dwelling_type_code',
         'roof', 'wall', 'floor_mat', 'water', 'toilet', 'electricity', 'dwelling_rating', 'x_link_prev',
         'x_link_strict', 'x_owner_pays_rent', 'x_govt_housing_subsidy', 'x_weight_imputed', 'x_cluster_missing']
DROPS: dict[str, int] = {}
SOURCES: list[Path] = []


def drop(reason, n):
    DROPS[reason] = DROPS.get(reason, 0) + int(n)


def f(w, kind):
    g = glob.glob(f'{RAW}/w{w}/*/{kind}_W{w}_*.dta')
    if not g:
        raise FileNotFoundError(f'W{w} {kind}')
    p = Path(g[0])
    if p not in SOURCES:
        SOURCES.append(p)
    return p


def pos(s):
    s = pd.to_numeric(s, errors='coerce')
    return s.where(s > 0)


def read(path, cols, prefix):
    with pd.io.stata.StataReader(path) as r:
        have = set(r.variable_labels())
    use = [c for c in cols if c in have]
    d = pd.read_stata(path, convert_categoricals=False, columns=use)
    n0 = len(d)
    d = d.drop_duplicates()
    drop(f'exact duplicate rows in {path.name} (SPEC 10.7)', n0 - len(d))
    d.columns = [c[len(prefix):] if c.startswith(prefix) else c for c in d.columns]
    return d


def load() -> pd.DataFrame:
    link = pd.read_stata(f(5, 'Link_File'), convert_categoricals=False, columns=['pid', 'cluster'])
    pid_cl = link.dropna().drop_duplicates('pid').set_index('pid')['cluster']
    frames = []
    for w in WAVES:
        p = f'w{w}_'
        hcols = ['hhid', 'h_ownd', 'h_rnt', 'h_rntpay', 'h_rntpot', 'h_mrkv', 'h_intrv_y', 'h_intrv_m', 'h_dwltyp',
                 'h_dwlrms', 'h_dwlmatroof', 'h_dwlmatrwll', 'h_dwlmatflr', 'h_watsrc', 'h_toi', 'h_enrgelec',
                 'h_dwlrate', 'h_ownrnt', 'h_ownpid1', 'h_ownpid2', 'h_ownpid3', 'h_sub', 'h_grnthse']
        hq = read(f(w, 'HHQuestionnaire'), [p + c for c in hcols], p)
        nd = hq.hhid.duplicated().sum()
        drop(f'W{w} HHQuestionnaire: duplicated hhid (non-identical rows)', nd)
        hq = hq.drop_duplicates('hhid')
        hd = read(f(w, 'hhderived'), [p + c for c in ['hhid', 'prov2011', 'dc2011', 'geo2011', 'wgt', 'cluster']], p)
        hd = hd.drop_duplicates('hhid')
        ro = read(f(w, 'HouseholdRoster'), [p + 'hhid', 'pid', p + 'r_relhead', p + 'r_pres'], p)
        ro.columns = ['hhid', 'pid', 'relhead', 'pres']
        head = (ro[ro.relhead == 1].sort_values(['hhid', 'pres']).drop_duplicates('hhid')[['hhid', 'pid']]
                .rename(columns={'pid': 'head_pid'}))
        ro['cl'] = ro.pid.map(pid_cl)
        hcl = ro.dropna(subset=['cl']).groupby('hhid').cl.agg(lambda s: s.mode().iloc[0]).rename('cl_link')
        ad = read(f(w, 'Adult'), ['pid'] + [p + c for c in ['a_lvevoth', 'a_moveyr', 'a_mvsuby']], p)
        ad = ad.drop_duplicates('pid').rename(columns={'pid': 'head_pid'})
        d = hq.merge(hd, on='hhid', how='left').merge(head, on='hhid', how='left').merge(hcl, on='hhid', how='left')
        d = d.merge(ad, on='head_pid', how='left')
        d['wave'] = w
        d['cl'] = d['cluster'].fillna(d['cl_link']) if w == 1 and 'cluster' in d else d['cl_link']
        d['src'] = f(w, 'HHQuestionnaire').name
        frames.append(d)
        print(f'W{w}: households {len(d)}', flush=True)
    D = pd.concat(frames, ignore_index=True)
    for c in ['h_ownd', 'h_rnt', 'h_dwltyp', 'h_dwlrms', 'dc2011', 'geo2011', 'prov2011', 'h_intrv_y', 'h_intrv_m',
              'a_lvevoth', 'a_moveyr', 'a_mvsuby', 'h_ownpid1', 'h_ownpid2', 'h_ownpid3', 'head_pid', 'wgt']:
        if c not in D:
            D[c] = np.nan
        D[c] = pd.to_numeric(D[c], errors='coerce')
    D['year'] = D.h_intrv_y.where(D.h_intrv_y > 2000)
    D['year_imputed'] = D.year.isna()
    D['year'] = D.year.fillna(D.groupby('wave').year.transform('median')).astype(int)
    D['month'] = D.h_intrv_m.where(D.h_intrv_m.between(1, 12))
    return D


def link_waves(D: pd.DataFrame) -> pd.DataFrame:
    """Adjacent-wave same-dwelling links through the resident head's pid; returns D with object_id."""
    D = D.copy()
    D['own'] = D.h_ownd == 1
    D['hid_w'] = 'W' + D.wave.astype(str) + ':' + D.hhid.astype('Int64').astype(str)
    k = D.dropna(subset=['head_pid'])
    k = k[~k.duplicated(['wave', 'head_pid'], keep=False)]
    cols = ['hid_w', 'head_pid', 'wave', 'year', 'dc2011', 'geo2011', 'own', 'h_dwltyp', 'h_dwlrms',
            'h_ownpid1', 'h_ownpid2', 'h_ownpid3']
    a = k[cols].copy()
    b = k[cols + ['a_lvevoth', 'a_moveyr', 'a_mvsuby']].copy()
    b['wave'] = b.wave - 1
    b = b.rename(columns={c: c + '_n' for c in ['a_lvevoth', 'a_moveyr', 'a_mvsuby']})
    m =a.merge(b, on=['head_pid', 'wave'], suffixes=('', '_n'))
    mv = m.a_moveyr_n.where(m.a_moveyr_n.between(1900, 2030))
    mvs = m.a_mvsuby_n.where(m.a_mvsuby_n.between(1900, 2030))
    stay = (m.a_lvevoth_n == 2) | (m.a_moveyr_n == 7777) | (mv < m.year) | (mvs < m.year)
    same_geo = (m.dc2011 == m.dc2011_n) & (m.geo2011 == m.geo2011_n) & (m.dc2011 > 0) & (m.geo2011 > 0)

    def oset(r, s):
        return {int(v) for v in (r['h_ownpid1' + s], r['h_ownpid2' + s], r['h_ownpid3' + s]) if pd.notna(v) and v > 0}
    ov = []
    for _, r in m.iterrows():
        if not (r.own and r.own_n):
            ov.append(True)
            continue
        s0, s1 = oset(r, ''), oset(r, '_n')
        ov.append(bool(s0 & s1) if (s0 and s1) else int(r.head_pid) in (s0 | s1))
    m['link'] = stay & same_geo & np.array(ov)
    rm, rmn = m.h_dwlrms.where(m.h_dwlrms > 0), m.h_dwlrms_n.where(m.h_dwlrms_n > 0)
    m['strict'] = m.link & (m.h_dwltyp == m.h_dwltyp_n) & ((rm - rmn).abs() <= 1)
    LINKSTATS.update({'same_head_adjacent_pairs': int(len(m)), 'stayed_by_migration_answer': int(stay.sum()),
                      'same_dc_geotype': int(same_geo.sum()), 'linked': int(m.link.sum()),
                      'linked_strict': int(m.strict.sum()),
                      'linked_by_wave_pair': {f'W{w}-W{w + 1}': int(n) for w, n in m[m.link].groupby('wave').size().items()}})
    L = m[m.link]
    nxt = dict(zip(L.hid_w, L.hid_w_n))
    prv = {v: kk for kk, v in nxt.items()}
    strict_prev = dict(zip(L.hid_w_n, L.strict))
    obj = {}
    for h in D.sort_values('wave').hid_w:
        obj[h] = obj[prv[h]] if h in prv else h
    D['object_id'] = 'ZA:' + D.hid_w.map(obj)
    D['x_link_prev'] = D.hid_w.isin(prv)
    D['x_link_strict'] = D.hid_w.map(strict_prev).fillna(False).astype(bool)
    return D


LINKSTATS: dict = {}


def build() -> Path:
    DROPS.clear(); SOURCES.clear(); LINKSTATS.clear()
    D = load()
    n_hh = len(D)
    D = link_waves(D)
    D['ownrent_m'] = np.where(D.wave == 1, pos(D.h_ownrnt), pos(D.h_rntpot))
    owner = D.h_ownd == 1
    renter = (D.h_ownd == 2) & (D.h_rnt == 1)
    rentfree = (D.h_ownd == 2) & (D.h_rnt == 2)
    other = ~(owner | renter | rentfree)
    drop('household: ownership or pays-rent answer missing (not owner, tenant or rent-free)', other.sum())
    o_pays = owner & (D.wave >= 2) & (D.h_rnt == 1)
    D['x_owner_pays_rent'] = o_pays
    rows = []

    def add(mask, side, concept, detail, role, val, nonstd=False):
        X = D[mask].copy()
        v = pos(X[val])
        miss = v.isna()
        drop(f'{role} {side} {detail}: missing, non-positive or coded negative', miss.sum())
        X = X[~miss].copy()
        X['side'], X['concept'], X['concept_detail'], X['respondent_role'] = side, concept, detail, role
        X['value_nominal'] = (12.0 * v[~miss]) if side == 'rent' else v[~miss].astype(float)
        X['flag_nonstandard_let'] = nonstd
        rows.append(X)

    add(owner & (D.wave == 1), 'rent', 'owner_hypothetical', 'W1_h_ownrnt_rent_could_collect', 'owner_occupier', 'h_ownrnt')
    drop('owner_occupier rent: W2-W5 owners who pay rent are not asked D7 (no owner rent)', o_pays.sum())
    add(owner & (D.wave >= 2) & (D.h_rnt == 2), 'rent', 'owner_hypothetical', 'W2W5_h_rntpot_rent_would_pay_to_stay',
        'owner_occupier', 'h_rntpot')
    nr = owner & (D.wave >= 2) & ~D.h_rnt.isin([1, 2])
    drop('owner_occupier rent: W2-W5 owners with pays-rent answer missing', nr.sum())
    add(owner, 'price', 'self_report', 'h_mrkv_market_value', 'owner_occupier', 'h_mrkv')
    add(renter, 'rent', 'tenant_reported', 'h_rntpay_rent_paid', 'tenant', 'h_rntpay')
    add(renter, 'price', 'self_report', 'h_mrkv_market_value_tenant_view', 'tenant', 'h_mrkv')
    add(rentfree, 'rent', 'tenant_reported', 'rentfree_h_rntpot_rent_would_pay', 'tenant', 'h_rntpot', nonstd=True)
    add(rentfree, 'price', 'self_report', 'h_mrkv_market_value_rentfree_view', 'tenant', 'h_mrkv', nonstd=True)
    R = pd.concat(rows, ignore_index=True)
    # geography
    dc = R.dc2011.where(R.dc2011 > 0)
    gt = R.geo2011.where(R.geo2011 > 0)
    pv = R.prov2011.where(R.prov2011.between(1, 9))
    cl = pd.to_numeric(R.cl, errors='coerce')
    w = R.wgt.astype(float)
    wbad = ~(w > 0)
    DROPS['(kept, not dropped) household weight w<k>_wgt missing or <= 0, set to 1'] = int(wbad.sum())
    t = R.h_dwltyp
    typ = np.select([t.isin([1, 4]), t.isin([3, 9])], ['house', 'flat'], 'other')
    rooms = R.h_dwlrms.where(R.h_dwlrms.between(1, 30))

    def cat(c):
        x = pd.to_numeric(R[c], errors='coerce') if c in R else pd.Series(np.nan, index=R.index)
        return x.where(x > 0).astype('Int64').astype(str).replace('<NA>', pd.NA)
    mon = R.month.fillna(1).astype(int)
    vm = R.value_nominal / np.where(R.side == 'rent', 12.0, 1.0)
    sub = pd.Series(np.nan, index=R.index)
    for c in ('h_sub', 'h_grnthse'):
        if c in R:
            sub = sub.fillna(pd.to_numeric(R[c], errors='coerce'))
    out = pd.DataFrame({
        'dataset': SLUG,
        'obs_id': R.hid_w + ':' + R.side + ':' + R.respondent_role,
        'object_id': R.object_id, 'object_level': 'survey_dwelling',
        'side': R.side, 'concept': R.concept,
        'date': pd.to_datetime(dict(year=R.year, month=mon, day=1)),
        'period': R.year.astype(str),
        'value_nominal': R.value_nominal.astype(float), 'deposit_nominal': np.nan, 'value_real': np.nan,
        'currency': 'ZAR', 'type': typ,
        'floor_area_m2': np.nan, 'bedrooms': np.nan, 'rooms': rooms.astype(float), 'built_year': np.nan,
        'floor_level': np.nan,
        'flag_regulated': False, 'flag_social': False,
        'flag_nonstandard_let': R.flag_nonstandard_let.astype(bool),
        'geo_w1_cluster': cl.astype('Int64').astype(str).replace('<NA>', pd.NA),
        'geo_dc_x_geotype': (dc.astype('Int64').astype(str) + '_' + gt.astype('Int64').astype(str)).where(dc.notna() & gt.notna()),
        'geo_district_council': dc.astype('Int64').astype(str).replace('<NA>', pd.NA),
        'geo_province': pv.astype('Int64').astype(str).replace('<NA>', pd.NA),
        'geo_national': 'ZA',
        'weight': w.where(~wbad, 1.0),
        'wave': 'W' + R.wave.astype(str),
        'respondent_role': R.respondent_role, 'concept_detail': R.concept_detail,
        'household_id': R.hid_w, 'head_pid': R.head_pid.astype('Int64').astype(str).replace('<NA>', pd.NA),
        'psu': cl.astype('Int64').astype(str).replace('<NA>', pd.NA), 'stratum': pd.NA,
        'survey_year': R.year.astype(int),
        'x_value_heaped': np.where(R.side == 'price', (vm % 10000 == 0), False),
        'x_rent_heaped': np.where(R.side == 'rent', (vm % 100 == 0), False),
        'x_value_bracket': False,
        'dwelling_rule': 'same resident head pid, head did not move (later-wave migration answer), same DC and '
                         'geotype, owner pid overlap if both owner; adjacent waves only',
        'source': R.src + ':section D', 'dwelling_type_code': cat('h_dwltyp'),
        'roof': cat('h_dwlmatroof'), 'wall': cat('h_dwlmatrwll'), 'floor_mat': cat('h_dwlmatflr'),
        'water': cat('h_watsrc'), 'toilet': cat('h_toi'), 'electricity': cat('h_enrgelec'),
        'dwelling_rating': cat('h_dwlrate'),
        'x_link_prev': R.x_link_prev.astype(bool), 'x_link_strict': R.x_link_strict.astype(bool),
        'x_owner_pays_rent': R.x_owner_pays_rent.astype(bool),
        'x_govt_housing_subsidy': (sub == 1).where(sub.isin([1, 2])).astype('boolean'),
        'x_weight_imputed': wbad.values, 'x_cluster_missing': cl.isna().values,
    })
    # cluster: original W1 PSU; households without any linked pid get their own object as cluster (counted)
    out['cluster'] = out.geo_w1_cluster.fillna('obj:' + out.object_id)
    out['new_build'] = pd.array([pd.NA] * len(out), dtype='boolean')
    out['flag_renewal'] = pd.array([pd.NA] * len(out), dtype='boolean')
    for b in ['band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5']:
        out[b] = pd.NA
    cfg = load_config(SLUG)
    out, band_info = attach_bands(out, SLUG, cfg['admin_levels'])
    for c in ['obs_id', 'object_id', 'cluster', 'wave', 'period'] + GEO_FIELDS + [f'band_B{i}' for i in range(1, 6)] \
            + ['respondent_role', 'concept_detail', 'household_id', 'head_pid', 'psu', 'stratum', 'source',
               'dwelling_type_code', 'roof', 'wall', 'floor_mat', 'water', 'toilet', 'electricity', 'dwelling_rating',
               'dwelling_rule', 'type', 'side', 'concept', 'currency', 'dataset', 'object_level']:
        out[c] = out[c].astype('string')
    for c in ['x_value_heaped', 'x_rent_heaped', 'x_value_bracket', 'x_weight_imputed', 'x_cluster_missing']:
        out[c] = out[c].astype(bool)
    out = out[list(SCHEMA) + GEO_FIELDS + EXTRA]
    status = validate_records(out, cfg)
    out.to_parquet(OUT, index=False)
    meta = {
        'slug': SLUG, 'adapter_version': ADAPTER_VERSION, 'built': datetime.now().isoformat(timespec='seconds'),
        'records': str(OUT), 'records_sha256': file_sha256(OUT), 'validation': status,
        'household_waves_read': int(n_hh), 'rows': int(len(out)),
        'rows_by_side_role_detail_wave': {f'{a}|{b}|{c}|{d}': int(n) for (a, b, c, d), n in
                                          out.groupby(['side', 'respondent_role', 'concept_detail', 'wave']).size().items()},
        'dropped': DROPS, 'links': LINKSTATS, 'bands': band_info,
        'clusters': {'n_w1_clusters': int(out.geo_w1_cluster.nunique()),
                     'rows_without_w1_cluster': int(out.x_cluster_missing.sum())},
        'cpi': 'no std/cpi/ZAF.csv; value_real null (SPEC 10.6)',
        'sources': [{'path': str(p), 'bytes': p.stat().st_size, 'sha256': file_sha256(p)} for p in SOURCES],
    }
    META.write_text(json.dumps(meta, indent=1, default=str), encoding='utf-8')
    print(json.dumps({k: meta[k] for k in ['rows', 'dropped', 'links', 'clusters']}, indent=1, default=str))
    print(status)
    print(f'wrote {OUT} ({len(out):,} rows)')
    return OUT


# ----------------------------------------------------------------------------------------------------------------
# Sanity (descriptive, not a result): OLS ln annual rent on ln value within W1 cluster x wave, C0
# ----------------------------------------------------------------------------------------------------------------
def sanity(path: Path = OUT) -> dict:
    df = pd.read_parquet(path)
    df['l'] = np.log(df.value_nominal)
    df['grp'] = df.respondent_role + '|' + df.flag_nonstandard_let.astype(str)
    g = df.groupby(['wave', 'grp', 'side'])['l']
    keep = (df.l >= g.transform(lambda s: s.quantile(.01))) & (df.l <= g.transform(lambda s: s.quantile(.99)))
    T = df[keep]
    R = T[T.side == 'rent']
    V = T[T.side == 'price']
    P = R.merge(V[['household_id', 'respondent_role', 'l', 'object_id']], on=['household_id', 'respondent_role'],
                suffixes=('_r', '_v'))
    out = {'pairs_by_role_detail': P.groupby(['respondent_role', 'concept_detail']).size().to_dict()}

    def within(d, fe, wcol=None, z=None):
        d = d[d[fe].notna()]
        d = d[d.groupby(fe)[fe].transform('size') > 1]
        w = d[wcol].astype(float) if wcol else pd.Series(1.0, index=d.index)
        def dm(v):
            return v - (v * w).groupby(d[fe]).transform('sum') / w.groupby(d[fe]).transform('sum')
        y, x = dm(d.l_r), dm(d.l_v)
        zz = dm(d[z]) if z else x
        b = float((w * y * zz).sum() / (w * x * zz).sum())
        u = y - b * x
        sc = (w * zz * u).groupby(d.geo_w1_cluster).sum()
        se = float(np.sqrt((sc ** 2).sum()) / abs((w * x * zz).sum()))
        return {'slope': round(b, 4), 'se_cluster': round(se, 4), 'N': int(len(d)),
                'n_clusters': int(d.geo_w1_cluster.nunique())}

    P['fe'] = P.geo_w1_cluster + '_' + P.wave
    P['fe_dg'] = P.geo_dc_x_geotype + '_' + P.wave
    sets = {
        'owners all waves (W1 and W2-W5 pooled, as the ledger)': P[P.respondent_role == 'owner_occupier'],
        'owners W2-W5 (would pay to stay)': P[P.concept_detail == 'W2W5_h_rntpot_rent_would_pay_to_stay'],
        'owners W1 (could collect)': P[P.concept_detail == 'W1_h_ownrnt_rent_could_collect'],
        'tenants paying rent': P[P.concept_detail == 'h_rntpay_rent_paid'],
        'rent-free occupants (nonstandard)': P[P.concept_detail == 'rentfree_h_rntpot_rent_would_pay'],
    }
    for k, d in sets.items():
        d = d[d.geo_w1_cluster.notna()]
        out[k] = {'unweighted': within(d, 'fe'), 'weighted': within(d, 'fe', 'weight'),
                  'dc_x_geotype_unweighted': within(d, 'fe_dg')}
    # other-wave instruments: same object, same role, same concept_detail (rent) / same role (value), other wave
    Pk = P[['object_id_r', 'wave', 'respondent_role', 'concept_detail', 'l_r', 'l_v']].rename(columns={'object_id_r': 'obj'})
    oth = Pk.rename(columns={'wave': 'wave_o', 'l_r': 'l_r_o', 'l_v': 'l_v_o'})
    for k, d in [('owners W2-W5', P[P.concept_detail == 'W2W5_h_rntpot_rent_would_pay_to_stay']),
                 ('owners all waves, value instrument any owner wave', P[P.respondent_role == 'owner_occupier']),
                 ('tenants paying rent', P[P.concept_detail == 'h_rntpay_rent_paid'])]:
        d = d.rename(columns={'object_id_r': 'obj'})
        if k.startswith('owners all'):
            o2 = oth[oth.respondent_role == 'owner_occupier'].drop(columns=['concept_detail'])
            m = d.merge(o2, on=['obj', 'respondent_role'])
        else:
            m = d.merge(oth, on=['obj', 'respondent_role', 'concept_detail'])
        m = m[m.wave != m.wave_o]
        # nearest other wave (previous preferred)
        m['gap'] = (m.wave.str[1].astype(int) - m.wave_o.str[1].astype(int))
        m['ord'] = np.where(m.gap > 0, m.gap, 10 - m.gap)
        m = m.sort_values('ord').drop_duplicates(['obj', 'wave'])
        out[f'IV {k}: pairs with other-wave value/rent'] = int(len(m))
        if len(m) > 100:
            out[f'IV {k} (other-wave value), W1 cluster x wave, unweighted'] = within(m, 'fe', z='l_v_o')
            out[f'OLS {k} same sample'] = within(m, 'fe')
    for kk, v in out.items():
        print(kk, v, flush=True)
    return out


if __name__ == '__main__':
    if '--sanity' in sys.argv:
        sanity()
    else:
        build()
