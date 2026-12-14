# Ireland: area-level rent-value elasticity by spatial scale, forward and reverse IV, and the one-factor product (9 November 2026).
#
# Inputs: intl/ireland/work/ie_levels_<geo>.parquet from ie_build.py (see its header for sources, licences and the level
# definitions). Rents are RTB registered contract rents (averages of tenancies registered in each half-year), price levels come
# from PPR transactions; both are quality-adjusted inside each area x year (rent: property type x bedroom cells; price: new vs
# second-hand and an apartment flag from the address).
#
# Design (mirrors top_scale_product.py, which does the same for GB):
#   forward: rent level r (all cells) on price level pa (half A of addresses), pa instrumented by pb (half B);
#   reverse: price level p (all sales) on rent level ra (H1 tenancies), ra instrumented by rb (H2 tenancies).
#   Sampling noise in pa and pb is independent (disjoint addresses), and so is that in ra and rb (tenancies registered in
#   different half-years). The product beta_f x beta_r is the squared correlation of the noise-free rent and price levels
#   within the comparison effects. Variant: adjacent-year instruments (pb replaced by the area's full price level in t-1,
#   rb by its full rent level in t-1).
#   Comparisons: fine RTB locations (towns, neighbourhoods) within county x year and nationally with year effects; Dublin
#   postal districts within Dublin x year; counties within NUTS3 region x year and nationally with year effects.
#   Area-years need >= 10 sales in each price half and >= 2 rent cells in each rent half. Unweighted, and weighted by the
#   number of sales. SEs clustered by county (by district for the Dublin-district rows). Product inference: Bayesian bootstrap,
#   exponential weights on the clusters, exact re-demeaning in every draw, 200 draws.
# Output: intl/ireland/results/ie_scale_product.csv, ie_scale_product_bootdraws.csv. Run: py intl/ireland/ie_estimate.py
import sys, numpy as np, pandas as pd, pyfixest as pf, warnings
from pathlib import Path
warnings.filterwarnings('ignore'); sys.stdout.reconfigure(encoding='utf-8'); pd.set_option('display.width', 250)
import config
H = Path(__file__).parent; W = H / 'work'; O = config.RESULTS
rng = np.random.default_rng(20261109)
NB = 200


def dm(x, g, w):
    return x - (w * x).groupby(g).transform('sum') / w.groupby(g).transform('sum')


def load(tag):
    A = pd.read_parquet(W / f"ie_levels_{tag.replace('_nodublin', '').replace('_dublin', '')}.parquet")
    if tag.endswith('_nodublin'): A = A[A.county != 'Dublin']
    if tag.endswith('_dublin'): A = A[(A.county == 'Dublin') & A['dist'].notna()]
    A = A.sort_values(['area', 'yr'])
    lag = A[['area', 'yr', 'p', 'r']].copy(); lag['yr'] = lag.yr + 1
    A = A.merge(lag.rename(columns={'p': 'p_lag', 'r': 'r_lag'}), on=['area', 'yr'], how='left')
    A = A.dropna(subset=['pa', 'pb', 'ra', 'rb', 'p', 'r'])
    A = A[(A.n_pa >= 10) & (A.n_pb >= 10) & (A.n_ra >= 2) & (A.n_rb >= 2)].copy()
    A['yr_s'] = A.yr.astype(str)
    A['county_yr'] = A.county + '_' + A.yr_s
    A['region_yr'] = A.region + '_' + A.yr_s
    A['dist_yr'] = A['dist'].astype(str) + '_' + A.yr_s
    return A


def estimate(S, fe, cl, wcol, x_f, z_f, x_r, z_r):
    w = np.ones(len(S)) if wcol is None else S[wcol].values.astype(float)
    S = S.assign(_w=w)
    kw = dict(weights='_w', vcov={'CRV1': cl})
    mf = pf.feols(f'r ~ 1 | {fe} | {x_f} ~ {z_f}', data=S, **kw)
    mr = pf.feols(f'p ~ 1 | {fe} | {x_r} ~ {z_r}', data=S, **kw)
    mo = pf.feols(f'r ~ p | {fe}', data=S, **kw)
    fs_f = pf.feols(f'{x_f} ~ {z_f} | {fe}', data=S, **kw); fs_r = pf.feols(f'{x_r} ~ {z_r} | {fe}', data=S, **kw)
    g = S[fe]; uu, inv = np.unique(S[cl].values, return_inverse=True)

    def ratio(ww):
        ww = pd.Series(ww, index=S.index)
        d = {v: dm(S[v], g, ww) for v in ['r', 'p', x_f, z_f, x_r, z_r]}
        f = (ww * d['r'] * d[z_f]).sum() / (ww * d[x_f] * d[z_f]).sum()
        r = (ww * d['p'] * d[z_r]).sum() / (ww * d[x_r] * d[z_r]).sum()
        return f, r
    f0, r0 = ratio(w)
    dr = np.array([(lambda t: (t[0], t[1], t[0] * t[1]))(ratio(w * rng.exponential(1.0, len(uu))[inv])) for _ in range(NB)])
    ww = pd.Series(w, index=S.index)
    d = {v: dm(S[v], g, ww) for v in [x_f, z_f, x_r, z_r]}
    corr = lambda a, b: (ww * d[a] * d[b]).sum() / np.sqrt((ww * d[a] ** 2).sum() * (ww * d[b] ** 2).sum())
    res = dict(area_years=len(S), areas=S.area.nunique(), clusters=len(uu),
               beta_f=mf.coef()[x_f], se_f=mf.se()[x_f], beta_r=mr.coef()[x_r], se_r=mr.se()[x_r],
               product=mf.coef()[x_f] * mr.coef()[x_r], boot_med=np.median(dr[:, 2]), boot_p025=np.quantile(dr[:, 2], .025),
               boot_p975=np.quantile(dr[:, 2], .975), boot_sd_f=dr[:, 0].std(), boot_sd_r=dr[:, 1].std(),
               ols_rp=mo.coef()['p'], ols_se=mo.se()['p'],
               fs_f=fs_f.coef()[z_f], F_f=(fs_f.coef()[z_f] / fs_f.se()[z_f]) ** 2,
               fs_r=fs_r.coef()[z_r], F_r=(fs_r.coef()[z_r] / fs_r.se()[z_r]) ** 2,
               corr_halves_price=corr(x_f, z_f), corr_halves_rent=corr(x_r, z_r), check_f=f0, check_r=r0)
    return res, dr


rows, boots = [], []
SPECS = [  # (levels file, label, comparison FE, cluster)
    ('fine', 'RTB towns and neighbourhoods', 'county x year', 'county_yr', 'county'),
    ('fine', 'RTB towns and neighbourhoods', 'year only', 'yr_s', 'county'),
    ('fine_nodublin', 'RTB towns and neighbourhoods outside Dublin', 'county x year', 'county_yr', 'county'),
    ('fine_dublin', 'Dublin neighbourhoods with a postal district', 'district x year', 'dist_yr', 'dist'),
    ('district', 'Dublin postal districts', 'Dublin x year', 'yr_s', 'area'),
    ('county', 'counties', 'NUTS3 region x year', 'region_yr', 'county'),
    ('county', 'counties', 'year only', 'yr_s', 'county'),
    ('fine_houses', 'RTB towns and neighbourhoods, houses only', 'county x year', 'county_yr', 'county'),
    ('county_houses', 'counties, houses only', 'year only', 'yr_s', 'county'),
]
for tag, lab, within, fe, cl in SPECS:
    A = load(tag)
    for wname, wcol in [('none', None), ('sales', 'n_p')]:
        for iv, xf, zf, xr, zr in [('split halves', 'pa', 'pb', 'ra', 'rb'), ('adjacent year', 'p', 'p_lag', 'r', 'r_lag')]:
            S = A.dropna(subset=[zf, zr]).copy()
            S = S[S.groupby(fe).r.transform('size') >= 2]
            if iv == 'adjacent year':
                # use the split-half level as the regressor so the lag instrument is not mechanically tied to it
                xf, xr = 'pa', 'ra'
            try:
                res, dr = estimate(S, fe, cl, wcol, xf, zf, xr, zr)
            except Exception as e:
                print('FAILED', tag, within, wname, iv, str(e)[:200]); continue
            res = dict(levels=tag, areas_are=lab, within=within, weights=wname, instruments=iv, **res)
            rows.append(res); boots.append(pd.DataFrame(dr, columns=['beta_f', 'beta_r', 'product']).assign(levels=tag, within=within, weights=wname, instruments=iv))
            print({k: (round(v, 3) if isinstance(v, float) else v) for k, v in res.items()}, flush=True)
R = pd.DataFrame(rows); R.to_csv(O / 'ie_scale_product.csv', index=False)
pd.concat(boots).to_csv(O / 'ie_scale_product_bootdraws.csv', index=False)
print(R[['levels', 'within', 'weights', 'instruments', 'area_years', 'areas', 'clusters', 'beta_f', 'se_f', 'beta_r', 'se_r', 'product',
         'boot_p025', 'boot_p975', 'ols_rp', 'F_f', 'F_r', 'corr_halves_price', 'corr_halves_rent']].round(3).to_string(index=False))
