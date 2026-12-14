# top_ehcs_extensions.py -- 2026-11-16. Further uses of the English House Condition Survey / EHS rounds 2002-03 to
# 2008-09 (SN 6103-6106, 6449, 6612, 6804) and the EHS Private Landlords Survey 2010 (SN 7114). Builds on
# top_ehcs_same_dwelling.py (same loader rules: one row per dwelling across rolling releases; band codes 1-8 mapped to A-H;
# private renters, rent not imputed, resident under 19 years, value >= 20,000, p1-p99 trims within round).
# A1 Richer controls (pooled 2002-09 private lets; band IV): C1 = cells (region x type x bedrooms x release) + ln floor area
#    + age band; C2 = C1 + IMD decile + nature of area (arnatx) + neighbourhood appearance (neivisx) + ln(1 + standard
#    comprehensive repair cost per m2) (as the EHS 2007-08 v2 design); C2 with value after repairs (valwith) as the price;
#    C2 + ln(valwith/valout).
# A2 Social renters (local authority and housing association): the 2002 rent restructuring formula sets target rents as
#    70 percent relative county earnings x bedroom weight plus 30 percent relative 1999 property value, so the elasticity
#    of social rent to value within region, type and bedrooms should be well below one (about 0.3 at the mean if fully
#    converged). A check that the design recovers a known schedule.
# A3 First stage by tenure: ln value on the band (ln band midpoint, one index) for owner-occupied and private rented
#    dwellings, same cells and controls (C1); RF of ln rent on the band for private lets; two-sample ratio RF(private) /
#    FS(owner) against RF(private) / FS(private). Delta-method SEs (independent samples).
# B  Private Landlords Survey 2010 (plswithdwellingweights.dta), linked by aacode to the survey dwelling: landlord-reported
#    gross rent annualised from the stated period (week x 52, fortnight x 26, four weeks x 13, month x 12, quarter x 4,
#    year x 1); excluded: no rent charged, other periods, tenants who are friends, relatives or employees. Surveyor value
#    and dwelling traits from the linked survey files. B1 ln landlord rent on ln value (C1 cells; OLS and band IV), and
#    the tenant-reported rent on the same dwellings for comparison. B2 landlord-cost gradients on ln value: repairs spend
#    (banded midpoints, per GBP of value), any arrears in 12 months, any vacant period in 12 months, outstanding mortgage.
# Output: results/Z_ehcs_extensions.csv, log logs_ehcs_extensions.txt. Aggregates only (EUL).
import glob, os, numpy as np, pandas as pd, pyfixest as pf, warnings
from pathlib import Path
warnings.filterwarnings('ignore'); pd.set_option('display.width', 250)
import config
H = Path(__file__).parent; O = config.RESULTS
LOG = open(H / 'logs_ehcs_extensions.txt', 'w', encoding='utf-8')
def log(*a):
    s = ' '.join(str(x) for x in a); print(s, flush=True); LOG.write(s + '\n'); LOG.flush()
U = (config.RAW / 'uk_ukds/raw').as_posix()
ROUNDS = [('2002-03', f'{U}/SN6103'), ('2003-04', f'{U}/SN6104'), ('2004-05', f'{U}/SN6105'), ('2005-06', f'{U}/SN6106'), ('2006-07', f'{U}/SN6449'),
          ('2007-08', f'{U}/ehs_stock/6612_ehs_stock_2007-08'), ('2008-09', f'{U}/SN6804')]
ENG = {'A': 20000, 'B': 46000, 'C': 60000, 'D': 78000, 'E': 104000, 'F': 140000, 'G': 240000, 'H': 400000}
WANT = {'valout': ['valout'], 'valwith': ['valwith'], 'band': ['ctb', 'CTB'], 'reg': ['goregx', 'gorEHCS', 'gorehs'], 'rentwkx': ['rentwkx'], 'rentflg': ['rentflg'],
        'beds': ['nbedsx', 'NBedsX'], 'lenres': ['lenres'], 'tenex': ['tenex'], 'dwtype8x': ['dwtype8x'], 'dwage5x': ['dwage5x'], 'floorx': ['floorx'],
        'imd': ['imd1007', 'imd1004', 'imd1001'], 'arnatx': ['arnatx'], 'neivisx': ['neivisx'], 'cststdcx': ['cststdcx']}
CAT = {'band', 'reg', 'tenex', 'dwtype8x', 'dwage5x', 'imd', 'arnatx', 'neivisx'}
def load(base):
    fs = {os.path.basename(f)[:-4].lower(): f for f in glob.glob(base + '/**/*.dta', recursive=True)}
    core = [fs[k] for k in sorted(fs) if k.startswith(('general', 'interview', 'physical', 'mvs', 'market_value'))]
    out = None
    for f in core:
        cl = list(pd.io.stata.StataReader(f).variable_labels())
        take = {}
        for tgt, cands in WANT.items():
            if out is not None and tgt in out: continue
            for cnd in cands:
                if cnd in cl: take[cnd] = tgt; break
        if not take or 'aacode' not in cl: continue
        cats = [c for c, t in take.items() if t in CAT]; nums = [c for c, t in take.items() if t not in CAT]
        parts = []
        if cats: parts.append(pd.read_stata(f, columns=['aacode'] + cats, convert_categoricals=True).set_index('aacode'))
        if nums: parts.append(pd.read_stata(f, columns=['aacode'] + nums, convert_categoricals=False).set_index('aacode'))
        d = pd.concat(parts, axis=1).rename(columns=take); d.index = d.index.astype(str)
        out = d if out is None else out.join(d, how='outer')
    return out.reset_index().rename(columns={'index': 'aacode'})
frames = []
for rnd, base in ROUNDS:
    d = load(base); d['round'] = rnd; frames.append(d); log(rnd, len(d), sorted(c for c in WANT if c in d))
A = pd.concat(frames, ignore_index=True).drop_duplicates('aacode', keep='first')
A['band'] = A.band.astype(str).str.strip().str.upper().replace({str(i + 1): L for i, L in enumerate('ABCDEFGH')}); A['band'] = A.band.where(A.band.isin(list('ABCDEFGH')))
t = A.tenex.astype(str).str.lower()
A['ten'] = np.select([t.str.contains('privately|private'), t.str.contains('local authority|rsl|housing association|council'), t.str.contains('own')], ['private', 'social', 'owner'], 'other')
for c in ['valout', 'valwith', 'rentwkx', 'rentflg', 'beds', 'lenres', 'floorx', 'cststdcx']: A[c] = pd.to_numeric(A[c], errors='coerce')
A['lv'] = np.log(A.valout.where(A.valout >= 20000)); A['lvw'] = np.log(A.valwith.where(A.valwith >= 20000))
A['lr'] = np.log((52 * A.rentwkx).where((A.rentwkx > 0) & (A.rentwkx < 5000)))
A['lfl'] = np.log(A.floorx.where(A.floorx > 0)); A['bedsn'] = A.beds.where(A.beds > 0).clip(1, 5)
A['lrep'] = np.log1p((A.cststdcx / A.floorx).where(A.floorx > 0).fillna(0).clip(0))
A['zb'] = np.log(A.band.map(ENG)); A['repgap'] = A.lvw - A.lv
for c in ['imd', 'arnatx', 'neivisx', 'dwage5x', 'reg', 'dwtype8x']: A[c] = A[c].astype(str)
A['cell'] = A.reg + '|' + A.dwtype8x + '|' + A.bedsn.fillna(0).astype(int).astype(str) + '|' + A['round']
A['flat'] = A.dwtype8x.str.lower().str.contains('flat')
def trim(z, cols):
    for c in cols: z = z[z.groupby('round')[c].transform(lambda x: x.between(x.quantile(.01), x.quantile(.99)))]
    return z
base_ok = A.lv.notna() & A.bedsn.notna() & A.lfl.notna()
P = trim(A[base_ok & (A.ten == 'private') & (A.rentflg == 0) & (A.lenres < 19) & A.lr.notna()].copy(), ['lr', 'lv'])
SOC = trim(A[base_ok & (A.ten == 'social') & (A.rentflg == 0) & A.lr.notna()].copy(), ['lr', 'lv'])
OWN = trim(A[base_ok & (A.ten == 'owner')].copy(), ['lv'])
log('private lets', len(P), 'social lets', len(SOC), 'owner-occupied', len(OWN))
rows = []
def rec(**k): rows.append(k); log({a: (round(b, 4) if isinstance(b, float) else b) for a, b in k.items()})
kw = dict(vcov='hetero', fixef_rm='singleton')
C1 = 'lfl + C(dwage5x)'; C2 = C1 + ' + C(imd) + C(arnatx) + C(neivisx) + lrep'
def iv(z, ctrl, lab, part, price='lv'):
    z = z[z.band.notna()].dropna(subset=[price]).reset_index(drop=True)
    m = pf.feols(f'lr ~ {ctrl} | cell | {price} ~ C(band)', data=z, **kw); o = pf.feols(f'lr ~ {price} + {ctrl} | cell', data=z, **kw)
    rec(part=part, sample=lab, estimator='2SLS band dummies', estimate=m.coef()[price], se=m.se()[price], N=m._N, ols_same_rows=o.coef()[price])
# A1
iv(P, C1, 'private lets, C1 (replication)', 'A1 controls')
iv(P, C2, 'private lets, C2 (+ IMD decile, nature of area, appearance, repair cost per m2)', 'A1 controls')
iv(P, C2, 'private lets, C2, price = value after repairs (valwith)', 'A1 controls', price='lvw')
iv(P.dropna(subset=['repgap']), C2 + ' + repgap', 'private lets, C2 + ln(valwith/valout)', 'A1 controls')
for nm, m_ in [('houses', ~P.flat), ('flats', P.flat)]: iv(P[m_], C2, f'private lets, {nm}, C2', 'A1 controls')
# A2
iv(SOC, C1, 'social lets, C1', 'A2 social rent formula check'); iv(SOC, C2, 'social lets, C2', 'A2 social rent formula check')
# A3
def slope(z, y, ctrl):
    z = z.dropna(subset=['zb', y]).reset_index(drop=True); m = pf.feols(f'{y} ~ zb + {ctrl} | cell', data=z, **kw); return m.coef()['zb'], m.se()['zb'], m._N
rf, rfs, rfn = slope(P, 'lr', C1); fp_, fps, fpn = slope(P, 'lv', C1); fo, fos, fon = slope(OWN, 'lv', C1)
for lab, e, s, n in [('RF ln rent on band, private lets', rf, rfs, rfn), ('FS ln value on band, private lets', fp_, fps, fpn), ('FS ln value on band, owner-occupied', fo, fos, fon)]:
    rec(part='A3 first stage by tenure', sample=lab, estimator='OLS on ln band midpoint', estimate=e, se=s, N=n)
for lab, f, fs in [('RF private / FS private', fp_, fps), ('RF private / FS owner-occupied', fo, fos)]:
    r = rf / f; se = abs(r) * np.sqrt((rfs / rf) ** 2 + (fs / f) ** 2)
    rec(part='A3 first stage by tenure', sample=lab, estimator='ratio (delta-method SE)', estimate=r, se=se)
rec(part='A3 first stage by tenure', sample='FS owner minus FS private', estimator='difference', estimate=fo - fp_, se=np.sqrt(fos ** 2 + fps ** 2))
# B
f7 = glob.glob(f'{U}/SN7114/**/plswithdwellingweights.dta', recursive=True)[0]
L = pd.read_stata(f7, columns=['aacode', 'RSampYea', 'FnGRent', 'FnRPd', 'RePSnd', 'FNArr12a', 'FNVac', 'AcqOutmg', 'CLFrnd', 'CLEmp', 'RPropTyp'], convert_categoricals=False)
L['aacode'] = L.aacode.astype(str)
per = {1: 52, 2: 26, 3: 13, 4: 12, 5: 4, 6: 1}
L['rent_ll'] = L.FnGRent.where(L.FnGRent > 0) * L.FnRPd.map(per)
L = L[(L.CLFrnd != 1) & (L.CLEmp != 1)]
L['rep'] = L.RePSnd.map({1: 125, 2: 625, 3: 3000, 4: 7500})
L['arr'] = L.FNArr12a.map({1: 1.0, 2: 0.0}); L['vac'] = L.FNVac.map({1: 1.0, 2: 0.0}); L['mort'] = L.AcqOutmg.map({1: 1.0, 2: 0.0})
B = L.merge(A, on='aacode', how='inner')
B = B[B.lv.notna() & B.bedsn.notna() & B.lfl.notna()].copy()
B['lrl'] = np.log(B.rent_ll.where((B.rent_ll >= 1000) & (B.rent_ll <= 200000)))
log('PLS rows', len(L), 'linked to survey dwellings with value', len(B), 'with landlord rent', int(B.lrl.notna().sum()), 'with tenant rent too', int((B.lrl.notna() & B.lr.notna()).sum()))
Bc = B.copy(); Bc['cell'] = Bc.reg + '|' + Bc.dwtype8x.str.contains('flat').map({True: 'flat', False: 'house'}) + '|' + Bc.bedsn.astype(int).clip(1, 4).astype(str)
def bfit(z, y, lab, part):
    z = z.dropna(subset=[y, 'lv']).reset_index(drop=True)
    o = pf.feols(f'{y} ~ lv + {C1} | cell', data=z, **kw)
    rec(part=part, sample=lab, estimator='OLS', estimate=o.coef()['lv'], se=o.se()['lv'], N=o._N, mean=float(z[y].mean()))
    zb = z[z.band.notna()].reset_index(drop=True)
    if len(zb) > 150 and zb.band.nunique() > 2 and y in ('lrl', 'lr'):
        m = pf.feols(f'{y} ~ {C1} | cell | lv ~ C(band)', data=zb, **kw)
        rec(part=part, sample=lab, estimator='2SLS band dummies', estimate=m.coef()['lv'], se=m.se()['lv'], N=m._N)
bfit(Bc, 'lrl', 'landlord-reported gross rent, PLS 2010', 'B1 landlord rent')
both = Bc[Bc.lrl.notna() & Bc.lr.notna()]
if len(both) > 150:
    bfit(both, 'lrl', 'landlord-reported rent, dwellings with both reports', 'B1 landlord rent'); bfit(both, 'lr', 'tenant-reported rent, same dwellings', 'B1 landlord rent')
    rec(part='B1 landlord rent', sample='landlord minus tenant ln rent, same dwellings', estimator='mean (SD)', estimate=float((both.lrl - both.lr).mean()), se=float((both.lrl - both.lr).std()), N=len(both))
Bc['rep_share'] = Bc.rep / Bc.valout
for y, lab in [('rep_share', 'repairs spend per GBP of value'), ('arr', 'any arrears in 12 months'), ('vac', 'any vacant period in 12 months'), ('mort', 'outstanding mortgage')]:
    bfit(Bc, y, lab, 'B2 landlord costs on ln value')
R = pd.DataFrame(rows); R.to_csv(O / 'Z_ehcs_extensions.csv', index=False); txt = R.round(4).to_string(index=False); print(txt); LOG.write(txt + '\n')
