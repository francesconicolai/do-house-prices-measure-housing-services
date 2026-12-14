import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
"""Section 6, the scale gradient in England and Wales (area rungs of the scale ladder): forward and reverse split-half IV
elasticities of quality-adjusted area rent and price levels, and their product, by spatial scale.

Paper: outline note of sec:twomarkets ("Scale: ... from homes to local authorities"); Panel A of figure_scale_product.
User decision (2026-11-15): the area rungs come from referee test t02 in the verifier's independent rebuild with modal
(deterministic) parents, intl/referee/r1/t02_gb_aggregation_ladder/verify_t02_gb_aggregation_ladder.py and
verify_t02_rows.csv (labels "A base ..."). This script is a cleaned port of its baseline ladder (block A) and replaces
the earlier levels ladder of top_scale_product.py (results/Z_scale_product.csv: 0.55 / 0.89 / 0.97). Houses C2 products:
sectors within LA 0.603, districts within LA 0.681, LAs within region 0.876, LAs nationally 0.967, regions 0.989; flats
0.921, 0.966, 0.982 at the top three rungs. The 2013-2020 changes ("areas agree in levels, not in changes") use the old
construction and are in 05b_area_changes.py.

Design (gb_ladder.py Step 4 as documented, verifier's rebuild).
Records: from base.parquet, the first rental listing and the first deed-linked sale of each UPRN (by listing date); houses
and flats with floor area 15-1000 m2, sector and LA known, annual rent 2,000-500,000 or price 20,000-10,000,000; years
2010-2020, bedrooms, bathrooms, receptions, region and postcode district known; ln rent or ln price trimmed at the 1st and
99th percentiles within market x type x year. Hedonic C2 adjustment: one regression per market x type of the log level on
the C2 traits (bedrooms, bathrooms, receptions, floor group, age band, built form, property type as categories; ln floor
area; SAP) with sector x year effects; the adjusted value is the log level minus the trait part. Then 2013-2020 only.
Levels: mean adjusted value by unit x year x market x half, halves of homes duckdb hash(uprn, 7) % 2. A cell needs 10+
rentals and 10+ sales in each half; weight = harmonic count 1/(1/(rentals) + 1/(sales)). Parents (sector -> LA,
district -> LA, LA -> region) are the modal parent over the 2013-2020 records, ties to the alphabetically first.
Comparison effects: parent x year (or year only); groups with one cell are dropped. Forward slope: rent half A on price
half A instrumented by price half B; reverse: price A on rent A instrumented by rent B, both as weighted covariance ratios
after demeaning; product = beta_f x beta_r, the squared correlation of the persistent area components.
Inference: Bayesian bootstrap, exponential(1) weight per cluster with exact re-demeaning, 300 draws, a fresh generator
with seed 7 for every row (the verifier's scheme). Clusters: LA for sector and district rungs, region for the LA and
region rungs, and LA for the extra "LAs within region, LA clusters" row. The verifier bootstrapped only the houses rows
of sectors within LA, districts within LA, LAs within region and LAs nationally (and the LA-cluster row); the intervals of
the houses region rung and of all flats rows are new here, with the same scheme.
Tie-breaking. The verifier ordered on the listing date only, so among records of a UPRN with the same first date duckdb
picked one arbitrarily (14,722 tied UPRN x market groups; in about 2,200 of them the pick changes a used variable). To
reproduce the verified rows exactly, t02_tie_choices.csv (shipped in this folder) freezes the verifier's pick: for each
tied group, the listing_id of a record identical in every variable used here to the verifier's record (or, where the
verifier's record was later dropped, of a record the same filters drop). It was made once from the verifier's cached
record table. With --ties listing_id the script instead breaks ties by the smallest listing_id, a deterministic rule that
does not need the file; the results are then within 0.001 of the verified rows (see output/logs/03_two_markets_check.md).

Run: py replication/code/03_two_markets/05_area_scale.py [--ties frozen|listing_id]   (default frozen; about 90 s)

Inputs:  BUILT/base.parquet; code/lookups/lad23_rgn23_lookup.csv (LAD to region lookup; not under a data root)
Check:   PROJECT/intl/referee/r1/t02_gb_aggregation_ladder/verify_t02_rows.csv (read only for the comparison)
Outputs: results/03_scale_product.csv (ladder rows), 03_scale_product_bootdraws.csv,
         03_scale_product_vs_t02.csv (comparison with the verifier's rows),
         03_area_levels_house.parquet (house cells of the LAs-nationally and sectors-within-LA rungs, read by 10_figure_fits.py)
"""
import argparse, time
import duckdb, numpy as np, pandas as pd
from config import BUILT, PROJECT, RESULTS, LOOKUPS
import warnings; warnings.filterwarnings('ignore')
ap = argparse.ArgumentParser(); ap.add_argument('--ties', choices=['frozen', 'listing_id'], default='frozen')
TIES = ap.parse_args().ties
T0 = time.time()
NB, SEED = 300, 7
HERE = pathlib.Path(__file__).resolve().parent
CAT = ['bedrooms', 'bathrooms', 'receptions', 'floor_g', 'ageband', 'built_form', 'property_type']

# ---------------------------------------------------------------- records
rgn = pd.read_csv(LOOKUPS / 'lad23_rgn23_lookup.csv')[['LAD23CD', 'RGN23NM']]
c = duckdb.connect(); c.sql("set enable_progress_bar=false; set threads=12; set memory_limit='40GB'"); c.register('rgn', rgn)
tie = (pd.read_csv(HERE / 't02_tie_choices.csv', dtype={'market': str, 'uprn': 'int64', 'listing_id': str}) if TIES == 'frozen'
       else pd.DataFrame({'market': pd.Series(dtype=str), 'uprn': pd.Series(dtype='int64'), 'listing_id': pd.Series(dtype=str)}))
c.register('tie', tie)
L = c.sql(f"""select b.uprn, b.market, b.ptype, b.property_type, b.bedrooms, b.bathrooms, b.receptions, b.fa, b.sap, b.ageband,
     b.built_form,
     case when b.floor_level in ('Ground','0','00','ground floor') then 'g' when b.floor_level in ('Basement','-1') then 'b'
        when b.floor_level is null or b.floor_level in ('NODATA!','') then null else 'u' end floor_g,
     b.sector, b.district pcdistrict, b.lad23cd lad, coalesce(rgn.RGN23NM, case when b.lad23cd like 'W%' then 'Wales' end) region,
     year(cast(case when b.market='rent' then b.d else b.tx_date end as date)) yr,
     case when b.market='rent' then ln(b.annual_rent) else ln(b.tx_price) end lv, hash(b.uprn, 7) % 2 half
   from '{BUILT / 'base.parquet'}' b left join rgn on rgn.LAD23CD = b.lad23cd
     left join tie on tie.market = b.market and tie.uprn = b.uprn and tie.listing_id = b.listing_id
   where b.ptype in ('house','flat') and b.fa between 15 and 1000 and b.sector is not null and b.lad23cd is not null
     and ((b.market='rent' and b.annual_rent between 2000 and 500000)
          or (b.market='sale' and b.tx_price between 20000 and 10000000 and b.tx_date is not null))
   qualify row_number() over (partition by b.market, b.uprn order by b.d, tie.listing_id is null, b.listing_id) = 1
   order by b.market, b.uprn""").df()
c.close()
for k in ['ageband', 'built_form', 'property_type', 'floor_g']: L[k] = L[k].fillna('na')
L['sap'] = L.sap.fillna(L.sap.median())
L = L[L.yr.between(2010, 2020)].dropna(subset=['bedrooms', 'bathrooms', 'receptions', 'region', 'pcdistrict']).copy()
q = L.groupby(['market', 'ptype', 'yr']).lv
L = L[L.lv.between(q.transform(lambda s: s.quantile(.01)), q.transform(lambda s: s.quantile(.99)))].reset_index(drop=True)

# hedonic C2 adjustment, one regression per market x type with sector x year effects (within transformation)
L['adj'] = np.nan
for (mk, pt), idx in L.groupby(['market', 'ptype']).groups.items():
    dd = L.loc[idx]
    cell = pd.factorize(dd.sector + '|' + dd.yr.astype(str))[0]; ncell = cell.max() + 1; cnt = np.bincount(cell, minlength=ncell)
    X = pd.get_dummies(dd[CAT].astype(str), drop_first=True, dtype=np.float64)
    X['lfa'] = np.log(dd.fa.values); X['sap'] = dd.sap.values; X = X.values; y = dd.lv.values
    dmc = lambda v: v - (np.bincount(cell, v, ncell) / cnt)[cell]
    Xd = np.column_stack([dmc(X[:, j]) for j in range(X.shape[1])])
    b = np.linalg.lstsq(Xd.T @ Xd, Xd.T @ dmc(y), rcond=None)[0]
    L.loc[idx, 'adj'] = y - X @ b
    del X, Xd
print(f'[{time.time() - T0:4.0f}s] records 2010-2020', L.groupby(['ptype', 'market']).size().to_dict(), flush=True)
L = L[L.yr.between(2013, 2020)].reset_index(drop=True)


def modal(child, parent):
    t = L.groupby([child, parent]).size().reset_index(name='n').sort_values([child, 'n', parent], ascending=[True, False, True])
    return t.drop_duplicates(child).set_index(child)[parent]


PAR = {('sector', 'lad'): modal('sector', 'lad'), ('pcdistrict', 'lad'): modal('pcdistrict', 'lad'),
       ('lad', 'region'): modal('lad', 'region')}


def cells(pt, unit, parent, clu):
    """Unit x year cells with both half-sample levels in both markets, the 10-per-half rule and weights."""
    d = L[L.ptype == pt]
    g = d.groupby([unit, 'yr', 'market', 'half']).adj.agg(['mean', 'size']).reset_index()
    g['k'] = np.where(g.market == 'rent', 'r', 'p') + np.where(g.half == 0, 'a', 'b')
    W = g.pivot_table(index=[unit, 'yr'], columns='k', values=['mean', 'size']).dropna()
    W.columns = [f'{a}_{b}' for a, b in W.columns]; W = W.reset_index()
    for col in {parent, clu} - {None, unit}: W[col] = W[unit].map(PAR[(unit, col)])
    W = W[(W[['size_ra', 'size_rb', 'size_pa', 'size_pb']] >= 10).all(axis=1)].copy()
    W['w'] = 1 / (1 / (W.size_ra + W.size_rb) + 1 / (W.size_pa + W.size_pb))
    W['fe'] = (W[parent].astype(str) + '_' if parent else '') + W.yr.astype(str)
    return W[W.groupby('fe').fe.transform('size') >= 2].reset_index(drop=True)


def estimator(S):
    gi = pd.factorize(S.fe)[0]; ng = gi.max() + 1
    M = {v: S[f'mean_{v}'].values for v in ['ra', 'rb', 'pa', 'pb']}

    def est(w):
        ww = S.w.values * w
        dm = lambda x: x - (np.bincount(gi, ww * x, ng) / np.bincount(gi, ww, ng))[gi]
        ra, rb, pa, pb = (dm(M[v]) for v in ['ra', 'rb', 'pa', 'pb'])
        bf = (ww * ra * pb).sum() / (ww * pa * pb).sum(); br = (ww * pa * rb).sum() / (ww * ra * rb).sum()
        relp = (ww * pa * pb).sum() / np.sqrt((ww * pa ** 2).sum() * (ww * pb ** 2).sum())
        relr = (ww * ra * rb).sum() / np.sqrt((ww * ra ** 2).sum() * (ww * rb ** 2).sum())
        return bf, br, relp, relr
    return est


# (rung, unit, parent, bootstrap cluster, verifier label)
RUNGS = [('sectors within LA', 'sector', 'lad', 'lad', 'A base sector within LA'),
         ('districts within LA', 'pcdistrict', 'lad', 'lad', 'A base district within LA'),
         ('LAs within region', 'lad', 'region', 'region', 'A base LA within region'),
         ('LAs within region, LA clusters', 'lad', 'region', 'lad', 'A LA within region, LA clusters'),
         ('LAs nationally', 'lad', None, 'region', 'A base LA national'),
         ('regions', 'region', None, 'region', 'A base region')]
rows, draws, keep = [], [], {}
for pt in ['house', 'flat']:
    for rung, unit, parent, clu, vlab in RUNGS:
        if pt == 'flat' and 'LA clusters' in rung: continue
        S = cells(pt, unit, parent, clu); est = estimator(S)
        bf, br, relp, relr = est(np.ones(len(S)))
        ci, cu = pd.factorize(S[clu]); rng = np.random.default_rng(SEED)
        dr = np.array([est(rng.exponential(1.0, len(cu))[ci])[:2] for _ in range(NB)])
        pr = dr[:, 0] * dr[:, 1]
        draws.append(pd.DataFrame({'ptype': pt, 'rung': rung, 'draw': np.arange(NB), 'beta_f': dr[:, 0], 'beta_r': dr[:, 1], 'product': pr}))
        rows.append(dict(ptype=pt, rung=rung, unit=unit, effects=(f'{parent} x year' if parent else 'year only'), cells=len(S),
                         units=S[unit].nunique(), cluster=clu, clusters=len(cu), beta_f=bf, beta_r=br, product=bf * br,
                         prod_lo=np.quantile(pr, .025), prod_hi=np.quantile(pr, .975), corr_halves_price=relp,
                         corr_halves_rent=relr, verifier_label=vlab))
        print(f'[{time.time() - T0:4.0f}s] {pt:5s} {rung:32s} N {len(S):5d} bf {bf:.3f} br {br:.3f} prod {bf * br:.3f} '
              f'[{rows[-1]["prod_lo"]:.3f}, {rows[-1]["prod_hi"]:.3f}] {len(cu)} {clu} clusters', flush=True)
        if pt == 'house' and rung in ('LAs nationally', 'sectors within LA'): keep[rung] = S
R = pd.DataFrame(rows)
R.to_csv(RESULTS / '03_scale_product.csv', index=False)
pd.concat(draws).to_csv(RESULTS / '03_scale_product_bootdraws.csv', index=False)

# house cells for the area-levels figure (10_figure_fits.py): columns lad, sector, yr, ra, rb, pa, pb, w, bigyr, level
lv = []
for rung, level in [('LAs nationally', 'lad'), ('sectors within LA', 'sector')]:
    S = keep[rung].rename(columns={f'mean_{v}': v for v in ['ra', 'rb', 'pa', 'pb']})
    if level == 'sector': S['bigyr'] = S.fe
    lv.append(S[[x for x in ['lad', 'sector', 'yr', 'ra', 'rb', 'pa', 'pb', 'w', 'bigyr'] if x in S]].assign(level=level))
pd.concat(lv).to_parquet(RESULTS / '03_area_levels_house.parquet', index=False)

# ---------------------------------------------------------------- comparison with the verifier's rows
V = pd.read_csv(PROJECT / 'intl/referee/r1/t02_gb_aggregation_ladder/verify_t02_rows.csv')
V = V[V.val == 'adj_C2'].rename(columns={'label': 'verifier_label', 'pt': 'ptype'})
C = R.merge(V[['verifier_label', 'ptype', 'N', 'bf', 'br', 'prod', 'lo', 'hi', 'ncl']], on=['verifier_label', 'ptype'], how='left')
C['N_equal'] = C.cells == C.N
for a, b in [('beta_f', 'bf'), ('beta_r', 'br'), ('product', 'prod'), ('prod_lo', 'lo'), ('prod_hi', 'hi')]:
    C[f'absdiff_{a}'] = (C[a] - C[b]).abs()
C.to_csv(RESULTS / '03_scale_product_vs_t02.csv', index=False)
print(C[['ptype', 'rung', 'cells', 'N', 'product', 'prod', 'prod_lo', 'lo', 'prod_hi', 'hi', 'absdiff_product', 'absdiff_prod_lo',
         'absdiff_prod_hi']].round(4).to_string(), flush=True)
print(f'[{time.time() - T0:4.0f}s] done')
