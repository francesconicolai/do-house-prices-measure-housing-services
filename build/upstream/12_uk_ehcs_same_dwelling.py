# top_ehcs_same_dwelling.py -- 2026-11-16. Same-dwelling rent on surveyor value, English House Condition Survey 1996-2007
# and English Housing Survey 2007-08 and 2008-09 (UKDS End User Licence, SN 6101-6106, 6449, 6612, 6804).
# Extends the EHS 2007-08 design (intl/gb_surveys/gb_ehs0708_v2.py; referee t11: IV 0.57 C1, 0.66 C2, N 1,869) to every
# round with a surveyor valuation of the same dwelling.
# Data per round: general file (valout: surveyor valuation of the home; tenure; region goregx or gorEHCS), interview file
#   (rentwkx weekly rent; rentflg; tenex; nbedsx; lenres), physical file (dwtype8x, dwage5x, floorx), and from 2003 the
#   market value survey file (mvs*.dta or market_value*.dta: valout without repairs, valwith, council tax band ctb or CTB).
# Rolling samples: the 2003-2007 releases and the 2007-08 and 2008-09 EHS releases each pool two survey years, so a
#   dwelling (aacode) appears in two consecutive releases. Keep each aacode once (its earliest release). 1996 and 2001
#   use their own keys (aacod96, aacod01) and do not overlap.
# Sample: private renters (tenex), rent not imputed (rentflg 0), resident under 19 years, valuation >= 20,000, rent > 0,
#   valid bedrooms; p1-p99 trim of ln rent and ln value within each round (as v2).
# Specification: ln annual rent on ln valuation, region x dwelling type (8) x bedrooms x release cells, plus ln floor area
#   and dwelling age (5 bands, dwage5x, the only age band in every round) (C1). Estimators: OLS; 2SLS with council-tax band dummies (A-H) as instruments where the
#   band exists (2003 on). SEs heteroskedasticity-robust (one observation per dwelling; no PSU in EUL).
# Value source: general-file valout for every round. Where the market value survey exists, the two are compared.
# Output: results/Z_ehcs_same_dwelling.csv, log logs_ehcs_same_dwelling.txt. Aggregates only (EUL).
import glob, os, numpy as np, pandas as pd, pyfixest as pf, warnings
from pathlib import Path
warnings.filterwarnings('ignore'); pd.set_option('display.width', 250)
import config
H = Path(__file__).parent; O = config.RESULTS
LOG = open(H / 'logs_ehcs_same_dwelling.txt', 'w', encoding='utf-8')
def log(*a):
    s = ' '.join(str(x) for x in a); print(s, flush=True); LOG.write(s + '\n'); LOG.flush()
U = (config.RAW / 'uk_ukds/raw').as_posix()
ROUNDS = [('1996', f'{U}/SN6101', 'aacod96'), ('2001', f'{U}/SN6102', 'aacod01'), ('2002-03', f'{U}/SN6103', 'aacode'), ('2003-04', f'{U}/SN6104', 'aacode'),
          ('2004-05', f'{U}/SN6105', 'aacode'), ('2005-06', f'{U}/SN6106', 'aacode'), ('2006-07', f'{U}/SN6449', 'aacode'),
          ('2007-08', f'{U}/ehs_stock/6612_ehs_stock_2007-08', 'aacode'), ('2008-09', f'{U}/SN6804', 'aacode')]
def files(base):
    return {os.path.basename(f)[:-4].lower(): f for f in glob.glob(base + '/**/*.dta', recursive=True)}
def pick(fs, prefix):
    k = sorted([k for k in fs if k.startswith(prefix)]); return fs[k[0]] if k else None
def cols(f): return list(pd.io.stata.StataReader(f).variable_labels())
frames = []
for rnd, base, key in ROUNDS:
    fs = files(base)
    fg, fi, fp, fm = pick(fs, 'general'), pick(fs, 'interview'), pick(fs, 'physical'), (pick(fs, 'mvs') or pick(fs, 'market_value'))
    gc = cols(fg); reg = 'goregx' if 'goregx' in gc else ('gorEHCS' if 'gorEHCS' in gc else 'gorehs')
    g = pd.read_stata(fg, columns=[key, 'valout', reg], convert_categoricals=True).rename(columns={key: 'id', reg: 'reg'})
    ic = cols(fi); bed = 'nbedsx' if 'nbedsx' in ic else 'NBedsX'
    i = pd.read_stata(fi, columns=[key, 'rentwkx', 'rentflg', bed, 'lenres'], convert_categoricals=False).rename(columns={key: 'id', bed: 'beds'})
    il = pd.read_stata(fi, columns=[key, 'tenex'], convert_categoricals=True).rename(columns={key: 'id'})
    pc_ = cols(fp); agev = 'dwage5x' if 'dwage5x' in pc_ else 'dwage6x'
    p = pd.read_stata(fp, columns=[key, 'dwtype8x', agev, 'floorx'], convert_categoricals=True).rename(columns={key: 'id', agev: 'dwage5x'})
    d = g.merge(i, on='id').merge(il, on='id').merge(p, on='id', how='left')
    if fm:
        mc = cols(fm); ctb = 'ctb' if 'ctb' in mc else ('CTB' if 'CTB' in mc else None)
        m = pd.read_stata(fm, columns=[key, 'valout'] + ([ctb] if ctb else []), convert_categoricals=True).rename(columns={key: 'id', 'valout': 'val_mvs', ctb: 'band'} if ctb else {key: 'id', 'valout': 'val_mvs'})
        d = d.merge(m, on='id', how='left')
    for c_ in ['val_mvs', 'band']:
        if c_ not in d: d[c_] = np.nan
    d['round'] = rnd; d['id'] = d['id'].astype(str); frames.append(d)
    log(rnd, 'rows', len(d), 'valout>0', int((pd.to_numeric(d.valout, errors='coerce') > 0).sum()), 'mvs rows', int(pd.to_numeric(d.val_mvs, errors='coerce').notna().sum()),
        'band', int(d.band.notna().sum()), 'files', [os.path.basename(x) if x else None for x in (fg, fi, fp, fm)])
A = pd.concat(frames, ignore_index=True)
# keep each continuous-survey dwelling once (earliest release); 1996 and 2001 keys differ in name but are strings: prefix to avoid clashes
A['uid'] = np.where(A['round'].isin(['1996', '2001']), A['round'] + ':' + A.id, A.id)
A = A.drop_duplicates('uid', keep='first')
t = A.tenex.astype(str).str.lower()
A['private'] = t.str.contains('privately') | t.str.contains('private')
A['V'] = pd.to_numeric(A.valout, errors='coerce'); A['Vm'] = pd.to_numeric(A.val_mvs, errors='coerce')
A['R'] = 52 * pd.to_numeric(A.rentwkx, errors='coerce')
A['lv'] = np.log(A.V.where(A.V >= 20000)); A['lr'] = np.log(A.R.where((A.R > 0) & (A.R < 52 * 5000)))
A['lfl'] = np.log(pd.to_numeric(A.floorx, errors='coerce').where(lambda x: x > 0))
A['bedsn'] = pd.to_numeric(A.beds, errors='coerce').where(lambda x: x > 0).clip(1, 5)
A['band'] = A.band.astype(str).str.strip().str.upper().replace({str(i + 1): L for i, L in enumerate('ABCDEFGH')})
A['band'] = A.band.where(A.band.isin(list('ABCDEFGH')))  # some releases code half the sample 1-8 instead of A-H (frequencies match)
A['len'] = pd.to_numeric(A.lenres, errors='coerce')
A['mk'] = A.private & (pd.to_numeric(A.rentflg, errors='coerce') == 0) & (A.len < 19)
log('tenex values (first round)', A[A['round'] == '1996'].tenex.astype(str).value_counts().head(6).to_dict())
S = A[A.mk & A.lr.notna() & A.lv.notna() & A.bedsn.notna() & A.lfl.notna()].copy()
S = S[S.groupby('round').lr.transform(lambda x: x.between(x.quantile(.01), x.quantile(.99))) & S.groupby('round').lv.transform(lambda x: x.between(x.quantile(.01), x.quantile(.99)))]
S['cell'] = S.reg.astype(str) + '|' + S.dwtype8x.astype(str) + '|' + S.bedsn.astype(int).astype(str) + '|' + S['round']
S['age'] = S.dwage5x.astype(str); S['flat'] = S.dwtype8x.astype(str).str.lower().str.contains('flat')
log('market private renters after trims by round', S.groupby('round').size().to_dict(), 'with band', S[S.band.notna()].groupby('round').size().to_dict())
rows = []
def rec(**k): rows.append(k); log({a: (round(b, 4) if isinstance(b, float) else b) for a, b in k.items()})
kw = dict(vcov='hetero', fixef_rm='singleton')
def run(z, lab):
    z = z.reset_index(drop=True)
    if len(z) < 150: log('skip', lab, len(z)); return
    o = pf.feols('lr ~ lv + lfl + C(age) | cell', data=z, **kw)
    rec(sample=lab, estimator='OLS', estimate=o.coef()['lv'], se=o.se()['lv'], N=o._N)
    zb = z[z.band.notna()].reset_index(drop=True)
    if len(zb) >= 150 and zb.band.nunique() > 2:
        m = pf.feols('lr ~ lfl + C(age) | cell | lv ~ C(band)', data=zb, **kw)
        f = pf.feols('lv ~ C(band) + lfl + C(age) | cell', data=zb, **kw)
        bt = [k for k in f.coef().index if k.startswith('C(band)')]
        F = float(f.wald_test(R=np.eye(len(f.coef()))[[list(f.coef().index).index(k) for k in bt]], q=np.zeros(len(bt)))['statistic']) if bt else np.nan
        o2 = pf.feols('lr ~ lv + lfl + C(age) | cell', data=zb, **kw)
        rec(sample=lab, estimator='2SLS, council tax band dummies', estimate=m.coef()['lv'], se=m.se()['lv'], N=m._N, first_stage_F=F, ols_same_rows=o2.coef()['lv'])
for rnd in S['round'].unique():
    run(S[S['round'] == rnd], f'round {rnd}')
run(S, 'pooled 1996-2009 (cells x release)')
run(S[S['round'].isin(['2002-03', '2003-04', '2004-05', '2005-06', '2006-07', '2007-08', '2008-09'])], 'pooled 2002-2009 (rounds with a band)')
run(S[~S.flat], 'pooled, houses'); run(S[S.flat], 'pooled, flats')
# general-file valout against the market value survey valuation where both exist
b = A[A.V.notna() & A.Vm.notna() & (A.V > 0) & (A.Vm > 0)]
if len(b): log('general valout vs mvs valout: rows', len(b), 'share equal', round(float((b.V == b.Vm).mean()), 3), 'corr logs', round(float(np.corrcoef(np.log(b.V), np.log(b.Vm))[0, 1]), 3))
log('valout rounding: share multiple of 1000', round(float((S.V % 1000 == 0).mean()), 3), 'distinct values', int(S.V.nunique()))
R = pd.DataFrame(rows); R.to_csv(O / 'Z_ehcs_same_dwelling.csv', index=False); txt = R.round(4).to_string(index=False); print(txt); LOG.write(txt + '\n')
