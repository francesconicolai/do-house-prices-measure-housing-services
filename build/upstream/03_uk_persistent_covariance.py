import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1])); sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
"""Section 3.3 ("One index or two"), table of the persistent covariance structure of price and rent among neighbouring
homes, on standard lets (user decision 2026-11-15; the draft's table, houses squared correlation 0.33, is the all-let
sample of top_persistent_covariance.py and is superseded).

Sample and residuals: exactly those of the two-way standard-let rows of 01_home_reverse.py (sample a_std, C2, sector x
quarter, read from results/03_home_residuals.parquet). The primary row uses the instrument-only trim; the trims none,
ratio and pct are robustness rows. ln rent (r), ln price (p), the other sale's ln price (p_z) and the other letting's ln
rent (r_z) are residualised once on the controls, other-sale-year and other-letting-year effects and sector x quarter
effects. Under independent noise across the four measurements:
  var(p*) = Cov(p, p_z); var(r*) = Cov(r, r_z); Cov(p*, r*) from Cov(r, p_z) and from Cov(p, r_z), and their average;
  correlation = Cov / sqrt(var p* var r*), and its square; noise share of observed price = 1 - var(p*) / Var(p), of rent
  = 1 - var(r*) / Var(r); rent-specific variance under a unit loading of rent on the shared factor = var(r*) - Cov;
  bounds on that loading b: [beta_f, 1/beta_r] with beta_f = Cov(r, p_z) / var(p*), beta_r = Cov(p, r_z) / var(r*),
  the 2SLS slopes of 01.
Note that beta_f x beta_r (01's product) uses the two covariance estimates separately, Cov(r,p_z) Cov(p,r_z) / (var p*
var r*), and the squared correlation uses their average, so the two differ slightly.
Uncertainty: the Bayesian bootstrap of 01 (t05core.py: 500 draws, sector weights from seed 20261114 over t05's sector
order), weighted moments of the fixed residuals after weighted re-demeaning by cell. 95 percent intervals are the 2.5
and 97.5 percent quantiles. The residual moments match t05_decomp.csv (group 'all'), checked below.

Inputs:  results/03_home_residuals.parquet (01)
Outputs: results/03_persistent_covariance.csv, results/03_persistent_covariance_draws.csv,
         tables/03_persistent_covariance.tex (primary trim, houses and flats)
"""
import numpy as np, pandas as pd
from config import PROJECT, RESULTS, TABLES
from t05core import NB, sector_weights, weights_for, moments

E = pd.read_parquet(RESULTS / '03_home_residuals.parquet')
E = E[E['sample'] == 'a_std']
SEC, WSEC = sector_weights()


def table(o):
    cv = 0.5 * (o['c_rp'] + o['c_pr'])
    return dict(var_p_persist=o['vp'], var_r_persist=o['vr'], cov_lr_pz=o['c_rp'], cov_lp_rz=o['c_pr'], cov_persist=cv,
                corr=cv / np.sqrt(o['vp'] * o['vr']), corr2=cv ** 2 / (o['vp'] * o['vr']),
                noise_share_p=1 - o['vp'] / o['var_lp'], noise_share_r=1 - o['vr'] / o['var_lr'],
                var_B_b1=o['vr'] - cv, var_A_b1=o['vp'] - cv, beta_f=o['bf'], beta_r=o['br'], product=o['bf'] * o['br'],
                b_lo=o['bf'], b_hi=1 / o['br'])


rows, draws = [], []
for (pt, trim), z in E.groupby(['ptype', 'trim'], sort=False):
    z = z.reset_index(drop=True)
    res = {k: z[k].to_numpy() for k in ['lr', 'lp', 'pz', 'rz']}
    gi = pd.factorize(z.g)[0]; ng = gi.max() + 1
    est = table(moments(res, gi, ng, np.ones(len(z))))
    Wz = weights_for(z.sector.values, SEC, WSEC)
    dr = pd.DataFrame([table(moments(res, gi, ng, Wz[b])) for b in range(NB)])
    row = dict(ptype=pt, sample='a_std (standard lets)', trim=trim, primary=trim == 'inst', N=len(z), sectors=z.sector.nunique(), **est)
    for k in ['var_p_persist', 'var_r_persist', 'cov_lr_pz', 'cov_lp_rz', 'cov_persist', 'corr', 'corr2', 'noise_share_p',
              'noise_share_r', 'var_B_b1', 'product']:
        row[k + '_lo'], row[k + '_hi'] = np.quantile(dr[k], [.025, .975])
    rows.append(row); draws.append(dr.assign(ptype=pt, trim=trim, draw=np.arange(NB)))
    print(pt, trim, {k: round(v, 4) for k, v in est.items()}, flush=True)
R = pd.DataFrame(rows).sort_values(['ptype', 'primary'], ascending=[False, False]).reset_index(drop=True)
R.to_csv(RESULTS / '03_persistent_covariance.csv', index=False)
pd.concat(draws).to_csv(RESULTS / '03_persistent_covariance_draws.csv', index=False)

# check against the moment decomposition of t05 (same residuals and draws; group 'all')
dc = pd.read_csv(PROJECT / 'intl/referee/r1/t05_gb_nonstandard_lets_bothway/t05_decomp.csv')
dc = dc[(dc['sample'] == 'a_std') & (dc.group == 'all')].set_index(['ptype', 'trim'])
for r in R.itertuples():
    t = dc.loc[(r.ptype, r.trim)]
    print('t05_decomp', r.ptype, r.trim, 'N', r.N, int(t.N), 'var_r', round(r.var_r_persist - t.var_r, 8), 'var_p', round(r.var_p_persist - t.var_p, 8),
          'cov', round(r.cov_persist - t.cov_pr, 8), 'eta interval', round(r.var_B_b1_lo - t.eta_unit_lo, 8), round(r.var_B_b1_hi - t.eta_unit_hi, 8))

# LaTeX table body, primary trim (caption in the paper)
P_ = R[R.primary].set_index('ptype'); h, f = P_.loc['house'], P_.loc['flat']
iv = lambda r, c, d=2: f'({r[c + "_lo"]:.{d}f} to {r[c + "_hi"]:.{d}f})'
lines = [r'\begin{tabular}{lcc}', r'\toprule', r' & Houses & Flats \\', r'\midrule',
         rf'$\Var(p^*)$ & {h.var_p_persist:.4f} & {f.var_p_persist:.4f} \\',
         rf'$\Var(r^*)$ & {h.var_r_persist:.4f} & {f.var_r_persist:.4f} \\',
         rf'$\Cov(p^*, r^*)$ & {h.cov_persist:.4f} & {f.cov_persist:.4f} \\',
         rf'\quad from $\Cov(r, p_z)$ / $\Cov(p, r_z)$ & {h.cov_lr_pz:.4f} / {h.cov_lp_rz:.4f} & {f.cov_lr_pz:.4f} / {f.cov_lp_rz:.4f} \\',
         rf'$\Corr(p^*, r^*)$ & {h["corr"]:.2f} {iv(h, "corr")} & {f["corr"]:.2f} {iv(f, "corr")} \\',
         rf'$\Corr^2$ & {h.corr2:.2f} {iv(h, "corr2")} & {f.corr2:.2f} {iv(f, "corr2")} \\',
         rf'Noise share of observed price / rent & {h.noise_share_p:.2f} / {h.noise_share_r:.2f} & {f.noise_share_p:.2f} / {f.noise_share_r:.2f} \\',
         rf'Rent-specific variance if $b=1$ & {h.var_B_b1:.4f} {iv(h, "var_B_b1", 4)} & {f.var_B_b1:.4f} {iv(f, "var_B_b1", 4)} \\',
         rf'Bounds on $b$, $[\beta_f, 1/\beta_r]$ & [{h.b_lo:.2f}, {h.b_hi:.2f}] & [{f.b_lo:.2f}, {f.b_hi:.2f}] \\',
         rf'Pairs (sectors) & {int(h.N):,} ({int(h.sectors):,}) & {int(f.N):,} ({int(f.sectors):,}) \\',
         r'\bottomrule', r'\end{tabular}']
(TABLES / '03_persistent_covariance.tex').write_text('\n'.join(lines) + '\n')
print(R.set_index(['ptype', 'trim']).T.to_string())
