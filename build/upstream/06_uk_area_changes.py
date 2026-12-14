import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
"""Section 6, "areas agree in levels and not in 2013 to 2020 changes": forward and reverse split-half IV elasticities of
area rent and price changes between 2013-14 and 2019-20, and their product.

Paper (outline note of sec:twomarkets; wiki Two_Market_Implications item 7): products in changes 0.03 (sectors within
LA), 0.40 / 0.46 (LAs). Original: top_scale_changes.py (results/Z_scale_changes.csv).

This part was in 05_area_scale.py until 2026-11-15. It uses the construction of the original levels ladder
(top_scale_product.py: no 1/99 trim, hedonic area x period effects estimated separately in each half and market), not the
referee t02 ladder that 05_area_scale.py now reports, so it is kept here unchanged as a separate script.

Design. Records: first rental listing and first deed-linked sale of each home (2013, 2014, 2019, 2020), split into random
halves of homes (duckdb hash(uprn, 7) % 2). Area levels in 2013-14 (E) and 2019-20 (L) from a hedonic regression with
area x period effects in each half and market; an area needs 10+ records in each period; change = L minus E, with weight
1/(1/n_E + 1/n_L). Forward: rent change half A on price change half A instrumented by price change half B; reverse:
price A on rent A instrumented by rent B; product = beta_f x beta_r. Comparison effects: the larger area (LA or region)
or none. Bayesian bootstrap with exponential weights on the larger area and exact re-demeaning, 200 draws (seed 20261109
as the original). Tie-breaking: the first listing of a home is chosen by date with listing_id as tie-breaker.
Parent map (changed 2026-11-15): a sector's LA (and an LA's region) is its modal parent in the records. The original and
the earlier package version took the parent of the first record in an unordered duckdb result, so for sectors that
straddle LAs the map, the sample and the estimate changed from run to run (three runs of the old code on 2026-11-15 gave
1,671 / 1,672 / 1,667 sectors and products 0.030 / 0.036 / 0.033 for sectors within LA; Z_scale_changes.csv has 0.034).

Inputs:  BUILT/base.parquet; code/lookups/lad23_rgn23_lookup.csv
Outputs: results/03_scale_changes.csv, 03_scale_changes_bootdraws.csv
"""
import duckdb, numpy as np, pandas as pd, pyfixest as pf
from config import BUILT, CTRL, RESULTS, LOOKUPS
import warnings; warnings.filterwarnings('ignore')

rgn = pd.read_csv(LOOKUPS / 'lad23_rgn23_lookup.csv')[['LAD23CD', 'RGN23NM']]
c = duckdb.connect(); c.sql("set enable_progress_bar=false; set threads=4; set memory_limit='6GB'"); c.register('rgn', rgn)
L = c.sql(f"""select b.market, b.ptype, b.property_type, b.bedrooms, b.bathrooms, b.receptions, b.fa, b.sap, b.ageband, b.built_form,
     case when b.floor_level in ('Ground','0','00','ground floor') then 'g' when b.floor_level in ('Basement','-1') then 'b'
        when b.floor_level is null or b.floor_level in ('NODATA!','') then null else 'u' end floor_g,
     b.sector, b.lad23cd lad, coalesce(rgn.RGN23NM, case when b.lad23cd like 'W%' then 'Wales' end) region,
     year(cast(case when b.market='rent' then b.d else b.tx_date end as date)) yr,
     case when b.market='rent' then ln(b.annual_rent) else ln(b.tx_price) end lv, hash(b.uprn, 7) % 2 half
   from '{BUILT / 'base.parquet'}' b left join rgn on rgn.LAD23CD = b.lad23cd
   where b.ptype in ('house','flat') and b.fa between 15 and 1000 and b.sector is not null and b.lad23cd is not null
     and ((b.market='rent' and b.annual_rent between 2000 and 500000) or (b.market='sale' and b.tx_price between 20000 and 10000000 and b.tx_date is not null))
   qualify row_number() over (partition by b.market, b.uprn order by b.d, b.listing_id, b.source_chunk, b.source_record_number) = 1
   order by b.market, b.uprn""").df()
for k in ['ageband', 'built_form', 'property_type', 'floor_g']: L[k] = L[k].fillna('na')
L['sap'] = L.sap.fillna(L.sap.median()); L = L[L.yr.between(2013, 2020)].copy()


def levels(df, area, per):
    """Hedonic (area x period) effects and counts."""
    df = df.copy(); df['cell'] = df[area].astype(str) + '|' + df[per].astype(str)
    df = df[df.groupby('cell').lv.transform('size') >= 2]
    fe = pd.Series(pf.feols(f'lv ~ {CTRL} | cell', data=df).fixef()['C(cell)'])
    return pd.DataFrame({'lev': fe, 'n': df.groupby('cell').size().reindex(fe.index)})


def modal(P, child, parent):
    """Modal parent of each child unit (ties to the alphabetically first), so the map does not depend on row order."""
    t = P.groupby([child, parent]).size().reset_index(name='n').sort_values([child, 'n', parent], ascending=[True, False, True])
    return t.drop_duplicates(child).set_index(child)[parent]


def dm(x, g, w):
    return x - (w * x).groupby(g).transform('sum') / w.groupby(g).transform('sum')


def ratios(S, g, w):
    """Split-half IV slopes as weighted covariance ratios after demeaning within g, and split-half correlations."""
    ww = pd.Series(w, index=S.index); d = {v: dm(S[v], g, ww) for v in ['ra', 'rb', 'pa', 'pb']}
    f = (ww * d['ra'] * d['pb']).sum() / (ww * d['pa'] * d['pb']).sum()
    r = (ww * d['pa'] * d['rb']).sum() / (ww * d['ra'] * d['rb']).sum()
    corr = lambda a, b: (ww * d[a] * d[b]).sum() / np.sqrt((ww * d[a] ** 2).sum() * (ww * d[b] ** 2).sum())
    return f, r, corr('pa', 'pb'), corr('ra', 'rb')


def boot(S, fe, big, rng):
    uu, inv = np.unique(S[big].values, return_inverse=True)
    dr = np.array([(lambda t: (t[0], t[1], t[0] * t[1]))(ratios(S, S[fe], S.w.values * rng.exponential(1.0, len(uu))[inv]))
                   for _ in range(200)])
    return dr, len(uu)


C = L[L.yr.isin([2013, 2014, 2019, 2020])].copy(); C['per'] = np.where(C.yr <= 2014, 'E', 'L')
rng = np.random.default_rng(20261109); rows, boots = [], []
for pt in ['house', 'flat']:
    P = C[C.ptype == pt]
    for area, big in [('sector', 'lad'), ('lad', 'region')]:
        parts = {}
        for mk, hf, nm in [('rent', 0, 'ra'), ('rent', 1, 'rb'), ('sale', 0, 'pa'), ('sale', 1, 'pb')]:
            lv = levels(P[(P.market == mk) & (P.half == hf)], area, 'per').reset_index().rename(columns={'index': 'cell'})
            lv[[area, 'per']] = lv.cell.str.split('|', expand=True)
            w = lv.pivot(index=area, columns='per', values=['lev', 'n']).dropna()
            w = w[(w[('n', 'E')] >= 10) & (w[('n', 'L')] >= 10)]
            parts[nm] = pd.DataFrame({nm: w[('lev', 'L')] - w[('lev', 'E')], 'n_' + nm: 1 / (1 / w[('n', 'E')] + 1 / w[('n', 'L')])})
        A = parts['ra'].join(parts['rb'], how='inner').join(parts['pa'], how='inner').join(parts['pb'], how='inner').reset_index()
        A[big] = A[area].map(modal(P, area, big)); A = A.dropna(subset=[big])
        A['w'] = 1 / (1 / (A.n_ra + A.n_rb) + 1 / (A.n_pa + A.n_pb)); A['one'] = 'all'
        for within, fe in [(big, big), ('none', 'one')]:
            S = A[A.groupby(fe).ra.transform('size') >= 2].copy()
            if len(S) < 30: continue
            f0, r0, relp, relr = ratios(S, S[fe], S.w.values)
            dr, ncl = boot(S, fe, big, rng)
            boots.append(pd.DataFrame(dr, columns=['beta_f', 'beta_r', 'product']).assign(ptype=pt, area=area, within=within))
            rows.append(dict(ptype=pt, area=area, within=within, areas=len(S), clusters=ncl, beta_f=f0, beta_r=r0, product=f0 * r0,
                             boot_med=np.median(dr[:, 2]), boot_p025=np.quantile(dr[:, 2], .025), boot_p975=np.quantile(dr[:, 2], .975),
                             corr_halves_price_change=relp, corr_halves_rent_change=relr))
            print({k: (round(v, 3) if isinstance(v, float) else v) for k, v in rows[-1].items()}, flush=True)
pd.DataFrame(rows).to_csv(RESULTS / '03_scale_changes.csv', index=False)
pd.concat(boots).to_csv(RESULTS / '03_scale_changes_bootdraws.csv', index=False)
