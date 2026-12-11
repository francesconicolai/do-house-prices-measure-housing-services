"""Adapter: Indonesia Family Life Survey (IFLS1-IFLS5; 1993, 1997, 2000, 2007, 2014) -> common records
(std/SPEC.md sections 2, 9, 10). Written 14 November 2026.

Sources (zips read in memory with zipfile; nothing extracted to disk, nothing executed):
  D:/Housing Data/id_rand_ifls/raw/ifls1/hh93b1.zip : buk1kr1.dta  IFLS1 Book 1 section KR (NEW; 1993 tenure, rent, owner
                                                       rental value, rooms and materials)
  D:/Housing Data/id_rand_ifls/raw/hh93b2.zip       : buk2hr1.dta  1993 assets (house occupied, other house/building)
  D:/Housing Data/id_rand_ifls/raw/hh93bk.zip       : bukksc1.dta.gz 1993 location
  D:/Housing Data/id_rand_ifls/raw/hh97b2.zip, hh00_b2_dta.zip, hh07_b2_dta.zip, hh14_b2_dta.zip : b2_kr, b2_hr1
  D:/Housing Data/id_rand_ifls/raw/hh97bk.zip, hh00_bk_dta.zip, hh07_bk_dta.zip, hh14_bk_dta.zip : bk_sc(1), bk_krk
  D:/Housing Data/id_rand_ifls/raw/htrack/hh14_trk_dta.zip : htrack.dta (NEW; household ids, community ids, move codes
                                                       and household weights of all five waves)

Variables (codes as in intl/indonesia/ifls_rent_value.py; 1993 KR from the IFLS1 Book 1 questionnaire DRU1195.2):
  KR03 tenure. 1993: 1 self-owned, 2 occupying, 3 occupying illegally without rent, 4 occupying illegally with rent,
       5 rented/contracted. 1997-2014: 1 self-owned, 2 occupying rent-free, 5 rented/contracted, other codes.
  KR04 tenants' rent. 1993 KR04R1 monthly; 1997/2000 KR04 monthly (KR04X = 1); 2007/2014 KR04A with KR04AX 1 year, 2 month.
  KR05 owners' hypothetical rent ("how much monthly rent would you pay if you were renting this house").
       1993 KR05R1 monthly; 1997/2000 KR05 monthly (KR05X = 1); 2007/2014 KR05A with KR05AX 1 year, 2 month.
       1993 amounts 999,995-999,999 are missing codes; later waves 999,999,990-999,999,999.
  HR asset A (house occupied): HR01 owns, HR06 entirely owned by household, HR02 present value (exact answer flag
       HR02X / HR02A = 1; 1993 HR02R1). Unfolding-bracket answers (HR02P, 2007/2014) are not used: brackets are not values.
  HR asset B (other house/building): value HR02 and HR05 income from rent/lease/profit sharing in the last 12 months
       (1993 HR05R1), kept as landlord_reported rent with the asset's value, where both are exact and B entirely owned.
  Location: Book K SC province SC01, kabupaten SC02, kecamatan SC03 (BPS codes of the wave year), urban SC05.
  Community (EA): htrack COMMID93/97/00/07/14 of the wave.
  Traits: KRK01 dwelling type, KRK05A floor area m2, KRK06 rooms, KRK08 floor, KRK09 wall, KRK10 roof (interviewer
       observation, 1997-2014); 1993 from Book 1 KR01, KR06, KR08-KR10. KR11 electricity, KR13 water, KR20 toilet.
  Weights: htrack (2014 release) cross-section household weights HWT93 (1993), HWT97X (1997), HWT00XA (2000, "w/o found
       in 97 in logit"), HWT07X_ (2007, without attrition adjustment), HWT14X_ (2014, without attrition adjustment).

Same-dwelling rule (object_id = <hhid>#<spell>): a household (IFLS hhid, stable across waves for the origin household;
split-offs carry new hhids and start new objects) keeps its object across two consecutive IFLS waves only if it was
interviewed in the previous wave and the htrack move code of the current wave (MOVER97/00/07/14) is 0 "did not move".
Any gap, move (even within the village) or first appearance starts a new spell. Owners, tenants and landlords of
the same dwelling share the object; other-wave instruments use the same respondent_role.

Run from the project root:  py std/adapters/indonesia_ifls.py            (build)
                            py std/adapters/indonesia_ifls.py --sanity   (descriptive sanity slopes)
"""
from __future__ import annotations

import gzip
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

SLUG = 'indonesia_ifls'
ADAPTER_VERSION = '1.0 (2026-11-14)'
RAW = Path('D:/Housing Data/id_rand_ifls/raw')
OUT = RECORDS_DIR / f'{SLUG}.parquet'
META = RECORDS_DIR / f'{SLUG}_meta.json'
WAVES = [1993, 1997, 2000, 2007, 2014]
PREV = {1997: 1993, 2000: 1997, 2007: 2000, 2014: 2007}
B2 = {1997: 'hh97b2.zip', 2000: 'hh00_b2_dta.zip', 2007: 'hh07_b2_dta.zip', 2014: 'hh14_b2_dta.zip'}
BK = {1997: 'hh97bk.zip', 2000: 'hh00_bk_dta.zip', 2007: 'hh07_bk_dta.zip', 2014: 'hh14_bk_dta.zip'}
HTRACK = 'htrack/hh14_trk_dta.zip'
WGT = {1993: 'hwt93', 1997: 'hwt97x', 2000: 'hwt00xa', 2007: 'hwt07x_', 2014: 'hwt14x_'}
GEO_FIELDS = ['geo_community_ea', 'geo_kecamatan', 'geo_kabupaten', 'geo_province', 'geo_national']
EXTRA = ['respondent_role', 'concept_detail', 'household_id', 'psu', 'stratum', 'survey_year', 'x_urban',
         'x_value_heaped', 'x_rent_heaped', 'x_value_bracket', 'x_weight_missing', 'x_moved_since_prev',
         'x_dwelling_type', 'x_floor_mat', 'x_wall_mat', 'x_roof_mat', 'x_electricity', 'x_water', 'x_toilet',
         'x_kr03', 'x_reported_amount', 'x_reported_period', 'dwelling_rule', 'source']
DWELLING_RULE = 'hhid kept across consecutive waves only if interviewed in previous wave and htrack mover = 0'
DROPS: dict[str, int] = {}
SOURCES: set = set()


def drop(reason, n):
    DROPS[reason] = DROPS.get(reason, 0) + int(n)


def rd(zname, member, cols=None):
    """Read a Stata member of a zip in memory; drop exact duplicate rows (SPEC 10.7)."""
    p = RAW / zname
    SOURCES.add(str(p))
    with zipfile.ZipFile(p) as z:
        b = z.read(member)
    if member.endswith('.gz'):
        b = gzip.decompress(b)
    d = pd.read_stata(io.BytesIO(b), convert_categoricals=False, columns=cols)
    nd = int(d.duplicated().sum())
    if nd:
        d = d.drop_duplicates()
    drop(f'exact duplicate rows in {zname}:{member}', nd)
    d.attrs['src'] = f'{p.name}:{member}'
    return d


def amt(s, lo=999999990, hi=999999999):
    s = pd.to_numeric(s, errors='coerce').astype(float)
    return s.where(~s.between(lo, hi))


def code(s, prefix):
    s = pd.to_numeric(s, errors='coerce')
    return (prefix + s.astype('Int64').astype(str)).where(s.notna(), None)


def sigdig(x: pd.Series) -> pd.Series:
    """Number of significant digits of a positive amount (rounded to the rupiah)."""
    out = pd.Series(np.nan, index=x.index)
    m = x.notna() & (x > 0)
    out[m] = np.round(x[m]).astype('int64').astype(str).str.rstrip('0').str.len()
    return out


TYPE_MAP = {1: 'house', 2: 'house', 3: 'house', 4: 'house', 8: 'house', 5: 'flat', 6: 'flat', 9: 'flat',
            10: 'other', 95: 'other', 7: 'other'}


# ----------------------------------------------------------------------------------------------------------------
# loaders: one frame per wave with household-level fields
# ----------------------------------------------------------------------------------------------------------------
def load_1993():
    sc = rd('hh93bk.zip', 'bukksc1.dta.gz')[['hhid93', 'sc01', 'sc02', 'sc03', 'sc05']].rename(columns={'hhid93': 'hhid'})
    kr = rd('ifls1/hh93b1.zip', 'buk1kr1.dta')
    src_kr = kr.attrs['src']
    kr = kr.drop(columns=['hhid']).rename(columns={'hhid93': 'hhid'})   # file hhid = case number
    hh = sc.merge(kr[['hhid', 'kr01', 'kr03', 'kr04r1', 'kr05r1', 'kr06', 'kr08', 'kr09', 'kr10', 'kr11', 'kr13', 'kr20']],
                  on='hhid', how='outer')
    hh['rent_hyp_m'] = amt(hh.kr05r1, 999995, 999999)
    hh['rent_paid_m'] = amt(hh.kr04r1, 999995, 999999)
    hh['rent_hyp_rep'] = hh.rent_hyp_m
    hh['rent_paid_rep'] = hh.rent_paid_m
    hh['rent_hyp_per'] = 'month'
    hh['rent_paid_per'] = 'month'
    hh['dtype'] = pd.to_numeric(hh.kr01, errors='coerce')
    hh['area'] = np.nan
    hh['rooms'] = pd.to_numeric(hh.kr06, errors='coerce')
    for a, b in [('floor', 'kr08'), ('wall', 'kr09'), ('roof', 'kr10')]:
        hh[a] = hh[b]
    hr = rd('hh93b2.zip', 'buk2hr1.dta')
    src_hr = hr.attrs['src']
    hr = hr.drop(columns=['hhid']).rename(columns={'hhid93': 'hhid'})
    A = hr[hr.assettyp == 1].drop_duplicates('hhid').set_index('hhid')
    B = hr[hr.assettyp == 2].drop_duplicates('hhid').set_index('hhid')
    a = pd.DataFrame(index=A.index)
    a['hrA_owned'] = (A.hr01 == 1) & (A.hr06 == 1)
    a['valA_raw'] = amt(A.hr02r1)
    a['valA_exact'] = A.hr02a == 1
    b = pd.DataFrame(index=B.index)
    b['hrB_owned'] = (B.hr01 == 1) & (B.hr06 == 1)
    b['valB_raw'] = amt(B.hr02r1)
    b['valB_exact'] = B.hr02a == 1
    b['incB_raw'] = amt(B.hr05r1)
    b['incB_exact'] = B.hr05a == 1
    hh = hh.merge(a.reset_index(), on='hhid', how='left').merge(b.reset_index(), on='hhid', how='left')
    hh['src_kr'], hh['src_hr'] = src_kr, src_hr
    hh['valA_bracket_only'] = False
    return hh


def load_wave(w):
    yy = str(w)[2:]
    hid = f'hhid{yy}'
    scf = 'bk_sc1.dta' if w == 2014 else 'bk_sc.dta'
    sc = rd(BK[w], scf).rename(columns={hid: 'hhid'})
    if w == 2007:
        sc = sc.rename(columns={'sc010707': 'sc01', 'sc020707': 'sc02', 'sc030707': 'sc03'})
    if w == 2014:
        sc = sc.rename(columns={'sc01_14_14': 'sc01', 'sc02_14_14': 'sc02', 'sc03_14_14': 'sc03'})
    sc = sc[['hhid', 'sc01', 'sc02', 'sc03', 'sc05']]
    kr = rd(B2[w], 'b2_kr.dta')
    src_kr = kr.attrs['src']
    kr = kr.rename(columns={hid: 'hhid'})
    if w in (1997, 2000):
        kr['rent_hyp_m'] = amt(kr.kr05).where(kr.kr05x == 1)
        kr['rent_paid_m'] = amt(kr.kr04).where(kr.kr04x == 1)
        kr['rent_hyp_rep'], kr['rent_paid_rep'] = kr.rent_hyp_m, kr.rent_paid_m
        kr['rent_hyp_per'] = np.where(kr.kr05x == 1, 'month', None)
        kr['rent_paid_per'] = np.where(kr.kr04x == 1, 'month', None)
    else:
        a = amt(kr.kr05a)
        kr['rent_hyp_m'] = np.select([kr.kr05ax == 2, kr.kr05ax == 1], [a, a / 12], np.nan)
        kr['rent_hyp_rep'] = a.where(kr.kr05ax.isin([1, 2]))
        kr['rent_hyp_per'] = np.select([kr.kr05ax == 2, kr.kr05ax == 1], ['month', 'year'], None)
        p = amt(kr.kr04a)
        kr['rent_paid_m'] = np.select([kr.kr04ax == 2, kr.kr04ax == 1], [p, p / 12], np.nan)
        kr['rent_paid_rep'] = p.where(kr.kr04ax.isin([1, 2]))
        kr['rent_paid_per'] = np.select([kr.kr04ax == 2, kr.kr04ax == 1], ['month', 'year'], None)
    kr = kr[['hhid', 'kr03', 'rent_hyp_m', 'rent_paid_m', 'rent_hyp_rep', 'rent_paid_rep', 'rent_hyp_per',
             'rent_paid_per', 'kr11', 'kr13', 'kr20']]
    k = rd(BK[w], 'bk_krk.dta').rename(columns={hid: 'hhid'})
    if w == 2014:
        k['krk05a'] = pd.to_numeric(k.krk05a.astype(str).str.replace('_', '').str.replace('.', ''), errors='coerce')
    if w == 1997:
        k['krk05a'] = k.krk05a.where(k.krk05ax == 1)
    k = k[['hhid', 'krk01', 'krk05a', 'krk06', 'krk08', 'krk09', 'krk10']].rename(
        columns={'krk01': 'dtype', 'krk05a': 'area', 'krk06': 'rooms', 'krk08': 'floor', 'krk09': 'wall', 'krk10': 'roof'})
    hr = rd(B2[w], 'b2_hr1.dta')
    src_hr = hr.attrs['src']
    hr = hr.rename(columns={hid: 'hhid'})

    def asset(t):
        h = hr[hr.hrtype == t].drop_duplicates('hhid').set_index('hhid')
        if w == 2014:
            v, vx = h[f'hr02_{t.lower()}'], h[f'hr02x_{t.lower()}']
            vp = h.get(f'hr02p_{t.lower()}')
        else:
            v, vx = h.hr02, h.hr02x
            vp = h.get('hr02p1', h.get('hr02p'))   # 2007 first bracket question HR02P1
        return h, amt(v), vx, vp

    A, vA, vxA, vpA = asset('A')
    a = pd.DataFrame(index=A.index)
    a['hrA_owned'] = (A.hr01 == 1) & (A.hr06 == 1)
    a['valA_raw'] = vA
    a['valA_exact'] = vxA == 1
    a['valA_bracket_only'] = (vxA != 1) & (pd.to_numeric(vpA, errors='coerce').notna() if vpA is not None else False)
    B, vB, vxB, _ = asset('B')
    b = pd.DataFrame(index=B.index)
    b['hrB_owned'] = (B.hr01 == 1) & (B.hr06 == 1)
    b['valB_raw'] = vB
    b['valB_exact'] = vxB == 1
    b['incB_raw'] = amt(B.hr05)
    b['incB_exact'] = B.hr05x == 1
    hh = sc.merge(kr, on='hhid', how='outer').merge(k, on='hhid', how='left')
    hh = hh.merge(a.reset_index(), on='hhid', how='left').merge(b.reset_index(), on='hhid', how='left')
    hh['src_kr'], hh['src_hr'] = src_kr, src_hr
    return hh


# ----------------------------------------------------------------------------------------------------------------
# tracking: community ids, move codes, weights, dwelling spells
# ----------------------------------------------------------------------------------------------------------------
def tracking():
    h = rd(HTRACK, 'htrack.dta')
    out = {}
    for w in WAVES:
        yy = str(w)[2:]
        cols = {f'hhid{yy}': 'hhid', f'commid{yy}': 'commid', WGT[w]: 'weight'}
        if w > 1993:
            cols[f'mover{yy}'] = 'mover'
        t = h[list(cols)].rename(columns=cols)
        t = t[t.hhid.astype(str).str.len() == 7].copy()
        t['commid'] = t.commid.astype(str).where(t.commid.astype(str).str.len() == 4)
        t['weight'] = pd.to_numeric(t.weight, errors='coerce').where(lambda s: s > 0)
        # htrack has one row per latest-wave household, so a wave's hhid recurs on its split-offs' rows, often with
        # the weight and community left blank: take the first non-missing value per hhid
        t = t.groupby('hhid', as_index=False).first()
        out[w] = t
    return out, h


def spells(present: dict, trk: dict) -> pd.DataFrame:
    """present[w] = set of hhids interviewed (Book K SC) in wave w. Returns hhid, wave, object_id, moved flag."""
    rows = []
    spell_no: dict[str, int] = {}
    for w in WAVES:
        mv = trk[w].set_index('hhid')['mover'] if w > 1993 else None
        for hh in sorted(present[w]):
            cont = False
            m = np.nan
            if w > 1993:
                m = mv.get(hh, np.nan)
                cont = (hh in present[PREV[w]]) and (m == 0)
            if not cont:
                spell_no[hh] = spell_no.get(hh, 0) + 1
            rows.append((hh, w, f'{hh}#{spell_no[hh]}', m, cont))
    return pd.DataFrame(rows, columns=['hhid', 'wave', 'object_id', 'mover', 'continued'])


# ----------------------------------------------------------------------------------------------------------------
def build() -> Path:
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    DROPS.clear()
    SOURCES.clear()
    cfg = load_config(SLUG)
    trk, htr = tracking()
    H = {}
    for w in WAVES:
        hh = load_1993() if w == 1993 else load_wave(w)
        hh['hhid'] = hh.hhid.astype(str)
        n0 = len(hh)
        hh = hh.drop_duplicates('hhid')
        drop(f'{w}: duplicate household id after merge', n0 - len(hh))
        hh = hh.merge(trk[w][['hhid', 'commid', 'weight']], on='hhid', how='left')
        hh['wave'] = w
        H[w] = hh
        print(w, len(hh), flush=True)
    present = {w: set(H[w].loc[H[w].sc01.notna(), 'hhid']) for w in WAVES}
    sp = spells(present, trk)
    recs = []
    for w in WAVES:
        hh = H[w].merge(sp[sp.wave == w][['hhid', 'object_id', 'mover', 'continued']], on='hhid', how='left')
        nobk = hh.object_id.isna()
        drop(f'{w}: household without Book K location record (no geography, no spell)', nobk.sum())
        hh = hh[~nobk].copy()
        kr03 = pd.to_numeric(hh.kr03, errors='coerce')
        # owners: hypothetical rent (KR03 = 1) and value of house A (owned entirely, exact answer)
        own = hh[kr03 == 1]
        r = own[own.rent_hyp_m > 0]
        drop(f'{w}: owner (KR03=1) without positive hypothetical rent (missing, DK, period flag absent or zero)',
             len(own) - len(r))
        recs.append(r.assign(side='rent', concept='owner_hypothetical', role='owner_occupier',
                             value_nominal=12 * r.rent_hyp_m, rep=r.rent_hyp_rep, per=r.rent_hyp_per,
                             detail='KR05 rent would pay if renting this house (owner)', src=r.src_kr,
                             nonstd=False, bracket=False))
        v_ok = own.hrA_owned.eq(True) & own.valA_exact.eq(True) & (own.valA_raw > 0)
        drop(f'{w}: owner value: house A not entirely owned, value not exact or not positive', (~v_ok).sum())
        drop(f'{w}: (subset of previous) owner value given only as unfolding bracket (not used)',
             (own.valA_bracket_only.eq(True) & ~v_ok).sum())
        v = own[v_ok]
        recs.append(v.assign(side='price', concept='self_report', role='owner_occupier', value_nominal=v.valA_raw,
                             rep=v.valA_raw, per=None, detail='HR02 present value of house occupied (asset A)',
                             src=v.src_hr, nonstd=False, bracket=False))
        # tenants: rent paid (KR03 = 5 standard; 1993 KR03 = 4 occupying illegally with rent -> non-standard)
        ten_mask = (kr03 == 5) | ((w == 1993) & (kr03 == 4))
        ten = hh[ten_mask]
        t = ten[ten.rent_paid_m > 0]
        drop(f'{w}: tenant without positive rent paid (missing, DK, period flag absent)', len(ten) - len(t))
        recs.append(t.assign(side='rent', concept='tenant_reported', role='tenant', value_nominal=12 * t.rent_paid_m,
                             rep=t.rent_paid_rep, per=t.rent_paid_per,
                             detail='KR04 rent paid for this house (tenant)', src=t.src_kr,
                             nonstd=(pd.to_numeric(t.kr03, errors='coerce') == 4), bracket=False))
        drop(f'{w}: occupying rent-free or other tenure (KR03 not 1, 4, 5; no rent concept recorded)',
             (~((kr03 == 1) | ten_mask)).sum())
        # landlords: other house/building (asset B) entirely owned with exact value and positive rent income
        lmask = hh.hrB_owned.eq(True) & hh.valB_exact.eq(True) & hh.incB_exact.eq(True) \
            & (hh.valB_raw > 0) & (hh.incB_raw > 0)
        drop(f'{w}: asset B owners without exact positive value and rent income (not landlord rows)',
             (hh.hrB_owned.eq(True) & ~lmask).sum())
        L = hh[lmask]
        lr = L.assign(side='rent', concept='landlord_reported', role='landlord', value_nominal=L.incB_raw,
                      rep=L.incB_raw, per='year',
                      detail='HR05 income from rent/lease/profit sharing of other house/building, 12 months',
                      src=L.src_hr, nonstd=False, bracket=False)
        lp = L.assign(side='price', concept='self_report', role='landlord', value_nominal=L.valB_raw, rep=L.valB_raw,
                      per=None, detail='HR02 present value of other house/building (asset B)', src=L.src_hr,
                      nonstd=False, bracket=False)
        for X in (lr, lp):
            # landlord holdings are not chained across waves (the asset may change); object = household x wave
            X['object_id'] = X.hhid + '#B' + str(w)
            recs.append(X)
    d = pd.concat(recs, ignore_index=True)
    w = d.wave
    prov = pd.to_numeric(d.sc01, errors='coerce')
    kab = pd.to_numeric(d.sc02, errors='coerce')
    kec = pd.to_numeric(d.sc03, errors='coerce')
    okp = prov.between(1, 98)
    okk = okp & kab.between(0, 98)
    okc = okk & kec.between(0, 998)
    k4 = (prov * 100 + kab).astype('Int64').astype(str).str.zfill(4)
    out = pd.DataFrame({
        'dataset': SLUG,
        'obs_id': d.object_id + ':' + w.astype(str) + ':' + d.side + ':' + d.role,
        'object_id': d.object_id,
        'object_level': 'survey_dwelling',
        'side': d.side, 'concept': d.concept,
        'date': pd.to_datetime(w.astype(str) + '-01-01'),
        'period': w.astype(str),
        'value_nominal': d.value_nominal.astype(float),
        'deposit_nominal': np.nan, 'value_real': np.nan, 'currency': 'IDR',
        'type': pd.to_numeric(d.dtype, errors='coerce').map(TYPE_MAP),
        'floor_area_m2': pd.to_numeric(d.area, errors='coerce').where(lambda s: s.between(5, 2000)),
        'bedrooms': np.nan,
        'rooms': pd.to_numeric(d.rooms, errors='coerce').where(lambda s: s.between(1, 30)),
        'built_year': np.nan, 'floor_level': np.nan,
        'flag_regulated': False, 'flag_social': False,
        'flag_nonstandard_let': d.nonstd.astype(bool),
        'geo_community_ea': d.commid.astype(str).where(d.commid.astype(str).str.len() == 4, None),
        'geo_kecamatan': (k4 + kec.astype('Int64').astype(str).str.zfill(3)).where(okc, None),
        'geo_kabupaten': k4.where(okk, None),
        'geo_province': prov.astype('Int64').astype(str).str.zfill(2).where(okp, None),
        'geo_national': 'ID',
        'weight': pd.to_numeric(d.weight, errors='coerce'),
        'wave': w.astype(str),
        'respondent_role': d.role, 'concept_detail': d.detail, 'household_id': d.hhid,
        'psu': 'EA93_' + d.hhid.str[:3], 'stratum': None, 'survey_year': w.astype(int),
        'x_urban': pd.to_numeric(d.sc05, errors='coerce').map({1: 'urban', 2: 'rural'}),
        'x_value_bracket': d.bracket.astype(bool),
        'x_moved_since_prev': pd.to_numeric(d.mover, errors='coerce'),
        'x_dwelling_type': code(d.dtype, ''),
        'x_floor_mat': code(d.floor, w.astype(str) + '_'), 'x_wall_mat': code(d.wall, w.astype(str) + '_'),
        'x_roof_mat': code(d.roof, w.astype(str) + '_'), 'x_electricity': code(d.kr11, w.astype(str) + '_'),
        'x_water': code(d.kr13, w.astype(str) + '_'), 'x_toilet': code(d.kr20, w.astype(str) + '_'),
        'x_kr03': pd.to_numeric(d.kr03, errors='coerce'),
        'x_reported_amount': pd.to_numeric(d.rep, errors='coerce'), 'x_reported_period': d.per,
        'dwelling_rule': np.where(d.role == 'landlord', 'landlord asset B: household x wave, not chained', DWELLING_RULE),
        'source': d.src,
    })
    # code() with a Series prefix: rebuild where the prefix is a Series (wave-specific code schemes)
    for f, s in [('x_floor_mat', d.floor), ('x_wall_mat', d.wall), ('x_roof_mat', d.roof), ('x_electricity', d.kr11),
                 ('x_water', d.kr13), ('x_toilet', d.kr20)]:
        s = pd.to_numeric(s, errors='coerce')
        out[f] = (w.astype(str) + '_' + s.astype('Int64').astype(str)).where(s.notna(), None)
    sd = sigdig(out.x_reported_amount)
    out['x_value_heaped'] = np.where(out.side == 'price', sd <= 1, False).astype(bool)
    out['x_rent_heaped'] = np.where(out.side == 'rent', sd <= 1, False).astype(bool)
    out['x_weight_missing'] = ~(out.weight > 0)
    DROPS['(kept, not dropped) household weight missing or zero in htrack, set to 1'] = int(out.x_weight_missing.sum())
    out['weight'] = out.weight.where(out.weight > 0, 1.0)
    out['cluster'] = out.geo_community_ea
    out['new_build'] = pd.array([pd.NA] * len(out), dtype='boolean')
    out['flag_renewal'] = pd.array([pd.NA] * len(out), dtype='boolean')
    for b in ['band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5']:
        out[b] = None
    out, band_info = attach_bands(out, SLUG, cfg['admin_levels'])
    n_dup = int(out.obs_id.duplicated().sum())
    drop('duplicate obs_id (should be 0)', n_dup)
    out = out[~out.obs_id.duplicated()]
    strcols = ['obs_id', 'object_id', 'concept_detail', 'household_id', 'psu', 'stratum', 'cluster', 'wave',
               'x_urban', 'x_dwelling_type', 'x_floor_mat', 'x_wall_mat', 'x_roof_mat', 'x_electricity', 'x_water',
               'x_toilet', 'x_reported_period', 'dwelling_rule', 'source', 'type'] + GEO_FIELDS + \
              ['band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5']
    for c in strcols:
        out[c] = out[c].astype('string')
    cols = list(SCHEMA) + GEO_FIELDS + EXTRA
    out = out[[c for c in dict.fromkeys(cols)]].reset_index(drop=True)
    status = validate_records(out, cfg)
    out.to_parquet(OUT, index=False)
    # weights check: 2000 and 2007 htrack releases against the 2014 htrack
    wchk = {}
    for wv, zn in [(2000, 'htrack/hh00_trk_dta.zip'), (2007, 'htrack/hh07_trk_dta.zip')]:
        t = rd(zn, 'htrack.dta', cols=[f'hhid{str(wv)[2:]}', WGT[wv]])
        t.columns = ['hhid', 'w_own']
        m = t.merge(trk[wv][['hhid', 'weight']], on='hhid')
        m = m[(m.w_own > 0) | (m.weight > 0)]
        wchk[str(wv)] = {'n': int(len(m)), 'max_abs_diff': float((m.w_own - m.weight).abs().max())}
    meta = {
        'slug': SLUG, 'adapter_version': ADAPTER_VERSION, 'built': datetime.now().isoformat(timespec='seconds'),
        'records': str(OUT), 'records_sha256': file_sha256(OUT), 'rows': int(len(out)),
        'validation': status, 'band_info': band_info,
        'rows_by_side_concept_role_wave': {f'{a}|{b}|{c}|{e}': int(n) for (a, b, c, e), n in
                                           out.groupby(['side', 'concept', 'respondent_role', 'wave']).size().items()},
        'spells': {'households_by_wave': {str(k): len(v) for k, v in present.items()},
                   'continued_same_dwelling_by_wave': sp.groupby('wave').continued.sum().astype(int).astype(str).to_dict()},
        'weights': {str(k): v for k, v in WGT.items()}, 'weights_check_vs_wave_htrack': wchk,
        'dropped': DROPS,
        'sources': [{'path': p, 'bytes': Path(p).stat().st_size, 'sha256': file_sha256(p)} for p in sorted(SOURCES)],
    }
    META.write_text(json.dumps(meta, indent=1, default=str), encoding='utf-8')
    print(json.dumps(status, indent=1, default=str))
    print(f'wrote {OUT} ({len(out):,} rows)')
    return OUT


# ----------------------------------------------------------------------------------------------------------------
# descriptive sanity check (not a result)
# ----------------------------------------------------------------------------------------------------------------
def sanity(path: Path = OUT) -> dict:
    df = pd.read_parquet(path)
    df = df[~df.flag_nonstandard_let & ~df.flag_social]
    df['l'] = np.log(df.value_nominal)
    g = df.groupby(['wave', 'respondent_role', 'side'])['l']
    df = df[(df.l >= g.transform(lambda s: s.quantile(.01))) & (df.l <= g.transform(lambda s: s.quantile(.99)))]
    res = {}
    for role in ['owner_occupier', 'landlord']:
        R = df[(df.respondent_role == role) & (df.side == 'rent')]
        V = df[(df.respondent_role == role) & (df.side == 'price')]
        P = R.merge(V[['object_id', 'wave', 'l']], on=['object_id', 'wave'], suffixes=('_r', '_v'))
        res[f'{role}_pairs_by_wave'] = P.groupby('wave').size().to_dict()
        # other-wave instruments (same object, same role, different wave)
        vw = V.groupby('object_id').wave.apply(set)
        rw = R.groupby('object_id').wave.apply(set)
        P['zv'] = [len(vw.get(o, set()) - {wv}) > 0 for o, wv in zip(P.object_id, P.wave)]
        P['zr'] = [len(rw.get(o, set()) - {wv}) > 0 for o, wv in zip(P.object_id, P.wave)]
        res[f'{role}_pairs_with_value_instrument'] = int(P.zv.sum())
        res[f'{role}_pairs_with_rent_instrument'] = int(P.zr.sum())
        res[f'{role}_pairs_with_both'] = int((P.zv & P.zr).sum())

        def within(d, weighted=False):
            d = d[d.geo_community_ea.notna()].copy()
            d['fe'] = d.geo_community_ea + '_' + d.wave
            d = d[d.groupby('fe').fe.transform('size') > 1]
            wt = d.weight.values if weighted else np.ones(len(d))
            sw = pd.Series(wt, index=d.index)
            mr = (d.l_r * sw).groupby(d.fe).transform('sum') / sw.groupby(d.fe).transform('sum')
            mv = (d.l_v * sw).groupby(d.fe).transform('sum') / sw.groupby(d.fe).transform('sum')
            y, x = d.l_r - mr, d.l_v - mv
            b = float((wt * x * y).sum() / (wt * x * x).sum())
            u = y - b * x
            s = (wt * x * u).groupby(d.geo_community_ea).sum()
            se = float(np.sqrt((s ** 2).sum()) / (wt * x * x).sum())
            br = float((wt * x * y).sum() / (wt * y * y).sum())
            return {'slope': round(b, 4), 'se_ea': round(se, 4), 'reverse': round(br, 4),
                    'N': int(len(d)), 'clusters': int(d.geo_community_ea.nunique())}

        res[f'{role}_ols_1997_2014'] = within(P[P.wave != '1993'])
        res[f'{role}_ols_1997_2014_weighted'] = within(P[P.wave != '1993'], True)
        res[f'{role}_ols_1993'] = within(P[P.wave == '1993'])
        res[f'{role}_ols_1993_weighted'] = within(P[P.wave == '1993'], True)
        res[f'{role}_ols_all_waves'] = within(P)
        if role == 'owner_occupier':
            # cheap other-wave IV: nearest other wave's ln value of the same object
            Vw = V[['object_id', 'wave', 'l']].copy()
            Vw['wy'] = Vw.wave.astype(int)
            P['wy'] = P.wave.astype(int)
            M = P[['obs_id', 'object_id', 'wy']].merge(Vw[['object_id', 'wy', 'l']], on='object_id', suffixes=('', '_z'))
            M = M[M.wy != M.wy_z]
            M['gap'] = (M.wy - M.wy_z).abs() + 0.1 * (M.wy_z > M.wy)   # nearest, previous preferred
            M = M.sort_values(['obs_id', 'gap']).drop_duplicates('obs_id')
            Q = P.merge(M[['obs_id', 'l']].rename(columns={'l': 'z'}), on='obs_id')
            Q = Q[Q.geo_community_ea.notna()].copy()
            Q['fe'] = Q.geo_community_ea + '_' + Q.wave
            Q = Q[Q.groupby('fe').fe.transform('size') > 1]
            dm = lambda s: s - s.groupby(Q.fe).transform('mean')
            y, x, z = dm(Q.l_r), dm(Q.l_v), dm(Q.z)
            res['owner_iv_other_wave_value'] = {'slope': round(float((z * y).sum() / (z * x).sum()), 4),
                                                'first_stage': round(float((z * x).sum() / (z * z).sum()), 4),
                                                'N': int(len(Q)), 'ols_same_sample': round(float((x * y).sum() / (x * x).sum()), 4),
                                                'identical_value_share': round(float((Q.z == Q.l_v).mean()), 4)}
    T = df[(df.respondent_role == 'tenant') & (df.side == 'rent')]
    res['tenant_rent_rows_by_wave'] = T.groupby('wave').size().to_dict()
    for k, v in res.items():
        print(k, v, flush=True)
    return res


if __name__ == '__main__':
    if '--sanity' in sys.argv:
        sanity()
    else:
        build()
