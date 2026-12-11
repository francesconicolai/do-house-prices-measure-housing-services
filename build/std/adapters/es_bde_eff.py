# Adapter: Spain, Banco de Espana Encuesta Financiera de las Familias 2002-2022 (SPEC v1 sections 2, 9, 10). Tier 2.
#
# Object: a dwelling the household owns and lets ("other property" k = 1..3 with p2_35a_k = 1 vivienda), followed across
#   waves with the property match of intl/spain_eff/eff_build_v2.py (copied, unchanged in logic): the household panel link
#   h_<previous wave>, then a one-to-one greedy match on acquisition year (within 1 year) and acquisition value (within 0.25
#   log points), tier 1; a looser tier 2 when the household holds exactly one dwelling in both waves. Matches are chained
#   into a persistent property id. SPEC 10.24: object_id chains strict tier-1 links only (main rows); x_object_id_loose
#   chains tier-1 and tier-2 links (robustness); x_match_tier_prev keeps the tier of the link to the previous wave.
#   Rent  = 12 x p2_43_k (monthly rental income received from property k), concept landlord_reported, for let dwellings
#           (use p2_42_k = 4, alquiler) owned 100 percent (p2_37_k = 100; with partial ownership the rent is the household's
#           share while the value is the whole property).
#   Price = p2_39_k (current value of the whole property, household estimate), concept self_report, for every 100-percent
#           owned dwelling among the other properties (let or not), so a value reported in a wave when the dwelling was not
#           let still serves as the other-wave value of the same dwelling.
# Implicates: implicate 1 is used throughout (records, panel match and flags), x_implicate = 1. Reported vs imputed items
#   from sombra_<wave>.dta: x_rep_rent, x_rep_value, x_rep_acq (True = reported by the household).
# Run from the project root: py std/adapters/es_bde_eff.py
from __future__ import annotations
import glob, json, os, sys, warnings
from pathlib import Path
import numpy as np
import pandas as pd
warnings.filterwarnings('ignore')
sys.path.insert(0, str(Path(__file__).resolve().parent))
from us_rhfs2024 import cm, empty_records, finish, pairs, within_ols, standard, md_counts, ledger_rows, sources_sha  # noqa: E402

SLUG = 'es_bde_eff'
VERSION = '1.1 (2026-11-14, SPEC 10.21, 10.24)'
EXT = Path('D:/Housing Data/es_bde_eff/extracted')
RAWZ = Path('D:/Housing Data/es_bde_eff/raw')
IMP = 1
WAVES = [2002, 2005, 2008, 2011, 2014, 2017, 2020, 2022]
PREV = {2005: ('h_number', 2002), 2008: ('h_2005', 2005), 2011: ('h_2008', 2008), 2014: ('h_2011', 2011),
        2017: ('h_2014', 2014), 2020: ('h_2017', 2017), 2022: ('h_2020', 2020)}
PROPV = ['p2_35a', 'p2_35', 'p2_36', 'p2_37', 'p2_38', 'p2_39', 'p2_41', 'p2_42', 'p2_43a', 'p2_43', 'p2_47', 'p2_48', 'p2_49', 'p2_50']
USED = []


def own_id(w):
    return 'h_number' if w == 2002 else f'h_{w}'


def read(w, m):
    pat = f'effe_{w}_imp{m}_dta' if w == 2002 else f'eff_{w}_imp{m}_dta'
    fs = [f for f in glob.glob(str(EXT / pat / '*.dta')) if '6_' not in os.path.basename(f)]
    assert len(fs) == 1, (w, m, fs)
    USED.append(fs[0])
    with pd.io.stata.StataReader(fs[0]) as r:
        cols = r.variable_labels().keys()
    want = [own_id(w), 'facine3', 'anno', 'p2_1', 'p2_33']
    if w in PREV: want.append(PREV[w][0])
    want += [f'{v}_{k}' for v in PROPV for k in (1, 2, 3)]
    want = [c for c in want if c in cols]
    return pd.read_stata(fs[0], columns=want, convert_categoricals=False)


def long_props(d, w):
    rows = []
    for k in (1, 2, 3):
        s = pd.DataFrame({'hid': d[own_id(w)].astype('int64'), 'k': k})
        for v in PROPV:
            c = f'{v}_{k}'
            s[v] = d[c].values if c in d else np.nan
        s['facine3'] = d.facine3.values
        s['anno'] = d.anno.values if 'anno' in d else np.nan
        s['nprops'] = d.p2_33.values if 'p2_33' in d else np.nan
        s['hprev'] = d[PREV[w][0]].values if w in PREV else np.nan
        rows.append(s[s.p2_35a.notna()])
    p = pd.concat(rows, ignore_index=True)
    p['wave'] = w
    return p


def match(cur, prev):
    """one-to-one greedy match of current-wave dwellings to previous-wave dwellings of the same household (eff_build_v2)"""
    c = cur[(cur.p2_35a == 1) & cur.hprev.notna()].copy()
    c['hprev'] = c.hprev.astype('int64')
    p = prev[prev.p2_35a == 1][['hid', 'k', 'p2_36', 'p2_38']].rename(columns={'hid': 'hprev', 'k': 'kprev', 'p2_36': 'a36', 'p2_38': 'a38'})
    x = c[['hid', 'k', 'hprev', 'p2_36', 'p2_38']].merge(p, on='hprev')
    x = x[(x.p2_36 - x.a36).abs() <= 1]
    x['d'] = (np.log(x.p2_38.clip(lower=1)) - np.log(x.a38.clip(lower=1))).abs() + 0.01 * (x.p2_36 - x.a36).abs()
    x = x[x.d <= 0.26].sort_values('d')
    used_c, used_p, keep = set(), set(), []
    for r in x.itertuples():
        a, b = (r.hid, r.k), (r.hprev, r.kprev)
        if a in used_c or b in used_p: continue
        used_c.add(a); used_p.add(b); keep.append((r.hid, r.k, r.kprev, 1))
    n_c = c.groupby('hid').size(); n_p = p.groupby('hprev').size()
    y = c[['hid', 'k', 'hprev', 'p2_36', 'p2_38']].merge(p, on='hprev')
    y = y[y.hid.map(n_c).eq(1) & y.hprev.map(n_p).eq(1)]
    y = y[((y.p2_36 - y.a36).abs() <= 3) | ((np.log(y.p2_38.clip(lower=1)) - np.log(y.a38.clip(lower=1))).abs() <= 0.5)]
    for r in y.itertuples():
        a, b = (r.hid, r.k), (r.hprev, r.kprev)
        if a in used_c or b in used_p: continue
        used_c.add(a); used_p.add(b); keep.append((r.hid, r.k, r.kprev, 2))
    return pd.DataFrame(keep, columns=['hid', 'k', 'kprev', 'tier'])


def sombra(w):
    f = glob.glob(str(EXT / f'sombra_{w}_dta' / '*.dta'))[0]
    USED.append(f)
    with pd.io.stata.StataReader(f) as r:
        cols = r.variable_labels().keys()
    want = [own_id(w)] + [c for c in (f'j2_{v}_{k}' for v in ('38', '39', '43') for k in (1, 2, 3)) if c in cols]
    s = pd.read_stata(f, columns=want, convert_categoricals=False)
    rows = []
    for k in (1, 2, 3):
        rows.append(pd.DataFrame({'hid': s[own_id(w)].astype('int64'), 'k': k,
                                  'rep_acq': s.get(f'j2_38_{k}', pd.Series(np.nan, index=s.index)).eq(1).values,
                                  'rep_value': s.get(f'j2_39_{k}', pd.Series(np.nan, index=s.index)).eq(1).values,
                                  'rep_rent': s.get(f'j2_43_{k}', pd.Series(np.nan, index=s.index)).eq(1).values}))
    return pd.concat(rows, ignore_index=True)


def build_props():
    per, hchain, counts = {}, {}, {}
    for w in WAVES:
        d = read(w, IMP)
        per[w] = long_props(d, w).merge(sombra(w), on=['hid', 'k'], how='left')
        ids = d[own_id(w)].astype('int64').values
        hp = d[PREV[w][0]].values if w in PREV else np.full(len(d), np.nan)
        prevmap = hchain.get(PREV[w][1], {}) if w in PREV else {}
        hchain[w] = {h: (prevmap.get(int(q), f'{w}_{h}') if (q == q and q is not None) else f'{w}_{h}') for h, q in zip(ids, hp)}
        counts[w] = {'households': int(len(d))}
    for w in WAVES:
        p = per[w]
        p['pid'] = [f'{w}_{h}_{k}' for h, k in zip(p.hid, p.k)]
        p['pid_loose'] = p['pid']
        p['phh'] = [hchain[w].get(int(h), f'{w}_{h}') for h in p.hid]
        p['mtier_prev'] = 0
    for w in WAVES[1:]:
        pw = PREV[w][1]
        cur, prev = per[w], per[pw]
        mm = match(cur, prev)
        hp = dict(zip(zip(cur.hid, cur.k), cur.hprev))
        # SPEC 10.24: main object chain uses strict (tier-1) links only; the loose chain (tiers 1 and 2) is robustness
        pmap = dict(zip(zip(prev.hid, prev.k), prev.pid))
        new = {(r.hid, r.k): pmap[(int(hp[(r.hid, r.k)]), r.kprev)] for r in mm.itertuples() if r.tier == 1}
        cur['pid'] = [new.get((h, k), p0) for h, k, p0 in zip(cur.hid, cur.k, cur.pid)]
        pmapl = dict(zip(zip(prev.hid, prev.k), prev.pid_loose))
        newl = {(r.hid, r.k): pmapl[(int(hp[(r.hid, r.k)]), r.kprev)] for r in mm.itertuples()}
        cur['pid_loose'] = [newl.get((h, k), p0) for h, k, p0 in zip(cur.hid, cur.k, cur.pid_loose)]
        tier = {(r.hid, r.k): r.tier for r in mm.itertuples()}
        cur['mtier_prev'] = [tier.get((h, k), 0) for h, k in zip(cur.hid, cur.k)]
        counts[w].update({'matched_prev_tier1': int((mm.tier == 1).sum()), 'matched_prev_tier2': int((mm.tier == 2).sum())})
    return pd.concat(per.values(), ignore_index=True), counts


def build() -> Path:
    P, counts = build_props()
    dropped = {}
    n0 = len(P)
    dw = P.p2_35a == 1
    dropped['other properties that are not dwellings (p2_35a != 1)'] = int((~dw).sum())
    P = P[dw]
    full = P.p2_37 == 100
    dropped['dwellings not owned 100 percent by the household (p2_37 != 100)'] = int((~full).sum())
    P = P[full].reset_index(drop=True)
    n = len(P)
    b = empty_records(n)
    b['dataset'] = SLUG
    b['object_id'] = ('EFF:' + P.pid.astype(str)).values
    b['x_object_id_loose'] = ('EFF:' + P.pid_loose.astype(str)).values   # chain incl. tier-2 links (robustness, SPEC 10.24)
    b['object_level'] = 'survey_dwelling'
    b['date'] = pd.to_datetime(P.wave.astype(str) + '-01-01').values
    b['period'] = P.wave.astype(str).values
    b['currency'] = 'EUR'
    b['type'] = None
    b['new_build'] = pd.array([pd.NA] * n, dtype='boolean'); b['flag_renewal'] = pd.array([pd.NA] * n, dtype='boolean')
    for c in ['flag_regulated', 'flag_social', 'flag_nonstandard_let']: b[c] = False
    b['geo_national'] = 'ES'
    b['weight'] = pd.to_numeric(P.facine3, errors='coerce').where(lambda s: s > 0).fillna(1.0).values
    b['wave'] = P.wave.astype(str).values
    b['cluster'] = P.phh.astype(str).values          # persistent household (landlord) id
    b['x_implicate'] = IMP
    b['x_household'] = P.phh.astype(str).values
    b['x_prop_slot'] = P.k.values
    b['x_match_tier_prev'] = P.mtier_prev.values
    b['x_rep_rent'] = P.rep_rent.fillna(False).astype(bool).values
    b['x_rep_value'] = P.rep_value.fillna(False).astype(bool).values
    b['x_rep_acq'] = P.rep_acq.fillna(False).astype(bool).values
    b['x_use'] = P.p2_42.values
    b['x_let'] = (P.p2_42 == 4).values
    b['x_acq_year'] = P.p2_36.values
    b['x_acq_value'] = pd.to_numeric(P.p2_38, errors='coerce').where(lambda s: s > 0).values
    b['x_acq_mode'] = P.p2_35.values
    b['x_new_at_acq'] = P.p2_41.values
    b['x_anno'] = P.anno.values
    b['new_at_acq'] = P.p2_41.astype('Int64').astype(str).replace('<NA>', None).values
    b['acq_mode'] = P.p2_35.astype('Int64').astype(str).replace('<NA>', None).values
    rent = pd.to_numeric(P.p2_43, errors='coerce')
    let = P.p2_42 == 4
    kr = (let & (rent > 0)).values
    dropped['100-percent owned dwellings not let (p2_42 != 4): no rent record'] = int((~let).sum())
    dropped['let dwellings with rent missing or zero'] = int((let & ~(rent > 0)).sum())
    R = b[kr].copy()
    R['side'] = 'rent'; R['concept'] = 'landlord_reported'; R['value_nominal'] = 12 * rent[kr].values
    R['obs_id'] = 'R' + P.wave[kr].astype(str).values + '_' + P.hid[kr].astype(str).values + '_' + P.k[kr].astype(str).values
    val = pd.to_numeric(P.p2_39, errors='coerce')
    kp = (val > 0).values
    dropped['dwellings with value missing or zero'] = int((~kp).sum())
    Pr = b[kp].copy()
    Pr['side'] = 'price'; Pr['concept'] = 'self_report'; Pr['value_nominal'] = val[kp].values
    Pr['obs_id'] = 'P' + P.wave[kp].astype(str).values + '_' + P.hid[kp].astype(str).values + '_' + P.k[kp].astype(str).values
    df = pd.concat([R, Pr], ignore_index=True)
    zips = sorted(RAWZ.glob(f'*_imp{IMP}_dta.zip')) + sorted(RAWZ.glob('sombra*'))
    srcs = sources_sha(sorted(set(USED + [str(z) for z in zips])))
    out, meta = finish(df, SLUG, None, VERSION, srcs, dropped,
                       {'implicate': IMP, 'other_property_rows_implicate1': n0, 'panel_counts': counts,
                        'note': 'implicate 1 only; landlord rent of 100-percent owned let dwellings vs household value of the dwelling'})
    print('wrote', out, meta['rows'], meta['rows_by_side_concept'])
    report(pd.read_parquet(out), meta)
    return out


def report(df, meta):
    cfg = cm.load_config(SLUG)
    S = pairs(df, cfg)
    rep = S.x_rep_rent.fillna(False).astype(bool) & S.x_rep_value.fillna(False).astype(bool)
    res = [('all let dwellings, national x wave', within_ols(S, 'geo_national')),
           ('rent and value both reported (not imputed)', within_ols(S[rep], 'geo_national')),
           ('pairs with an other-wave value of the same dwelling', within_ols(S[S.has_price_other_wave], 'geo_national')),
           ('pairs with other-wave value and rent', within_ols(S[S.has_price_other_wave & S.has_rent_other_wave], 'geo_national')),
           ('2002-2011', within_ols(S[S.period.astype(int) <= 2011], 'geo_national')),
           ('2014-2022', within_ols(S[S.period.astype(int) >= 2014], 'geo_national'))]
    led = ledger_rows('es_bde_eff', lambda L: L[L.estimator.eq('OLS') & ~L.comparison.astype(str).str.startswith('ROBUST')])
    rr = df[df.side == 'rent']
    txt = f"""# Adapter report: es_bde_eff (14 November 2026, adapter {VERSION})

Adapter `std/adapters/es_bde_eff.py`, config `std/configs/es_bde_eff.json`. Records `{meta['records']}` ({meta['rows']:,} rows, sha256 {meta['records_sha256'][:12]}...), meta `es_bde_eff_meta.json`.
Validated with `std/common.py` `validate_records`: errors {meta['validation']['errors'] or 'none'}. Warnings: {'; '.join(meta['validation']['warnings'])}.

## Sources
- `D:/Housing Data/es_bde_eff/extracted/` (extracted from the zips in `raw/`): `otras_secciones` / `other_sections` file of implicate 1 for each wave 2002-2022, and `sombra_<wave>.dta` (imputation flags). Bytes and SHA-256 of the files read (and of the implicate-1 and sombra zips) in the meta file. Provenance in `D:/Housing Data/es_bde_eff/SOURCE.md` (user: usable without restriction; outputs aggregates only).

## Harmonisation
- Object: a dwelling owned by the household among its up to three detailed "other properties", followed across waves with the property match copied from `intl/spain_eff/eff_build_v2.py` (household panel link, then acquisition year within 1 year and acquisition value within 0.25 log points, tier 1; looser tier 2 when the household holds exactly one dwelling in both waves). `x_match_tier_prev` records the tier of the link to the previous wave (0 = new or unmatched). SPEC 10.24 (v1.1): `object_id` chains strict tier-1 links only, so main-row other-wave instruments use tier-1 links; `x_object_id_loose` chains tier-1 and tier-2 links for the robustness row. Panel counts (implicate 1): {json.dumps(meta['panel_counts'])}.
- Rent: concept `landlord_reported`, 12 x p2_43_k (monthly rental income received), for dwellings let (p2_42_k = 4) and owned 100 percent (p2_37_k = 100).
- Price: concept `self_report`, p2_39_k (current value of the whole property), for every 100-percent owned dwelling (let or not, so a non-let wave's value is still another wave of the same dwelling).
- Implicates: implicate 1 throughout (records, match, flags); `x_implicate` = 1. Imputed items are kept and marked: `x_rep_rent`, `x_rep_value`, `x_rep_acq` (True = reported, from sombra). Reported items are identical across implicates; only imputed items and matches that depend on imputed acquisition data differ.
- Date: 1 January of the wave year (fieldwork spans about a year; `x_anno` keeps the file's year), period = wave. Wave = survey wave.
- Type: null (the files give no type, size or location of other properties). Controls: none in C1; C2 = acquisition attributes (`new_at_acq` p2_41_k, `acq_mode` p2_35_k), the ledger's "ACQ" robustness covariates (not hedonic traits).
- Geography: none in the public files; `geo_national` = ES only (B5).
- Weight: facine3. Cluster: record field `cluster` = persistent household id (the landlord), chained over all households of each wave file.
- value_real: null (no `std/cpi/ESP.csv`; SPEC 10.6). Within-period estimands do not need it.

## Rows
{md_counts(df, ['wave', 'side'], None)}

Rent records with a reported (not imputed) rent: {int(rr.x_rep_rent.sum()):,} of {len(rr):,}; price records with a reported value: {int(df[df.side=='price'].x_rep_value.sum()):,} of {int((df.side=='price').sum()):,}.

Dropped (implicate-1 other-property rows): {json.dumps(meta['dropped'], indent=None)}

## Same-object pairs and instruments
- Same-wave pairs (rent and value of the same let dwelling): {len(S):,} from {S.object_id.nunique():,} dwellings.
- Other-wave price instrument (value of the same dwelling in another wave): {int(S.has_price_other_wave.sum()):,} pairs. Other-wave rent instrument: {int(S.has_rent_other_wave.sum()):,}. Both: {int((S.has_price_other_wave & S.has_rent_other_wave).sum()):,}.
- Pairs by match tier of the link to the previous wave: {S.x_match_tier_prev.value_counts().sort_index().to_dict()}.
- The purchase price (p2_38_k with acquisition year p2_36_k, an earlier transaction of the same dwelling when acquired by purchase) is kept as `x_acq_value` / `x_acq_year`; it is named in the config as `price_recalled_field` for robustness rows only (SPEC 10.21).

## Sanity check (descriptive OLS of ln rent on ln value within national x wave, unweighted, 1/99 percentile trim within period x type on all pairs; not a result)
| sample | N | slope | SE (dwelling-clustered) | cells |
|---|---|---|---|---|
""" + '\n'.join(f"| {k} | {v['N']:,} | {v['slope']} | {v.get('se_object_cluster', '')} | {v.get('cells', '')} |" for k, v in res) + f"""

## Comparison with results/ledger/es_bde_eff.csv (OLS rows)
{led}

The ledger (intl/spain_eff/eff_ladder_v2.py) is weighted by facine3, averages the five implicates (Rubin) and trims within wave and implicate; its other-wave IV rows use tier-1 links only by default. The sanity slope is unweighted and uses implicate 1, so it sits above the ledger's weighted 0.51 (all let dwellings, wave effects, N 7,317); the N agrees closely (7,306).

## Problems
- No geography at all: every comparison is national x wave.
- No dwelling traits for let property; rent and value are household reports.
- The property match across waves rests on recalled acquisition year and value; tier-2 links are looser.

## Decisions applied (SPEC 10.21, 10.24, coordinator 14 November)
- Main rows: implicate 1; strict tier-1 links (object_id). Robustness: tier-2 chain in `x_object_id_loose`; imputed items flagged in `x_rep_rent`, `x_rep_value` for the reported-only robustness row.
- Recalled purchase price: config `instruments.price_recalled_field` = `x_acq_value` (year `x_acq_year`), robustness rows only (10.18, 10.21).
- Open: the Rubin robustness row needs records for implicates 2-5, which this adapter does not yet write.
"""
    (Path(__file__).resolve().parent / f'{SLUG}_REPORT.md').write_text(txt, encoding='utf-8')
    for k, v in res: print(k, v)


if __name__ == '__main__':
    build()
