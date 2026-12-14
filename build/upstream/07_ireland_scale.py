import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
"""Section 6, "Ireland": the scale gradient with registered contract rents (RTB) and transaction prices (PSRA register).

Paper: the outline note of sec:twomarkets cites "Ireland" without numbers. Wiki (Beta_Other_Countries, Project_State
2026-11-09): elasticity 0.43 across RTB towns and neighbourhoods within counties, 0.75 across them nationally and 0.89
across counties; product 0.67, 0.85, 0.81 (counties within NUTS3 region) and 0.92 (counties nationally).

Originals: intl/ireland/ie_build.py and ie_estimate.py (intl/ireland/results/ie_scale_product.csv). Only the four
unweighted split-half comparisons above are reported. The original drew all bootstrap weights from one generator across
36 specifications; the draws of the specifications that come earlier in that sequence and are not reported are generated
and discarded, so the reported intervals reproduce the original exactly. Level files are kept in memory.
Design: PPR cleaning (full market price, VAT-exclusive new dwellings x 1.135, 30,000-3,000,000 EUR, 2010-2025, repeated
date-price rows dropped, 1-99 percent log-price trim by year); sales matched by address tokens to RTB sub-county locations.
Levels: area x year effects; price on new and apartment flags in two random halves of addresses (md5 hash), rent on
property type x bedroom cells in H1 and H2 registrations. Forward = rent level (all cells) on price half A instrumented by
price half B; reverse = price level (all sales) on rent H1 instrumented by rent H2. Area-years need 10+ sales per half and
2+ rent cells per half; SEs clustered by county; Bayesian bootstrap on counties, 200 draws (seed 20261109).

Inputs:  RAW/ie_ppr/raw/ppr/extracted/PPR-ALL.csv; RAW/ie_ppr/raw/cso_pxstat/rents/RIH02.csv
Outputs: results/03_ie_scale_product.csv
"""
import re, hashlib, numpy as np, pandas as pd, pyfixest as pf
from config import RAW, RESULTS
import warnings; warnings.filterwarnings('ignore')
SRC = RAW / 'ie_ppr'

# ---------------- prices ----------------
d = pd.read_csv(SRC / 'raw/ppr/extracted/PPR-ALL.csv', encoding='cp1252', dtype=str)
d.columns = ['date', 'address', 'county', 'eircode', 'price', 'nfmp', 'vatex', 'desc', 'size']
d['sale_date'] = pd.to_datetime(d.date, format='%d/%m/%Y', errors='coerce')
d['price'] = pd.to_numeric(d.price.str.replace(r'[^0-9.]', '', regex=True), errors='coerce')
d = d[d.nfmp.eq('No')].copy()
d['newb'] = d.desc.str.contains('New|Nua', regex=True).astype(int)
d.loc[d.vatex.eq('Yes'), 'price'] *= 1.135
d = d[d.sale_date.dt.year.between(2010, 2025) & d.price.between(30000, 3000000)].copy()

DIST = re.compile(r'\bDUBLIN\s*(\d{1,2})\s*(W)?\b')
def norm(s):
    s = str(s).upper().replace('-', ' '); s = re.sub(r"[.'\"`]", '', s); return re.sub(r'\s+', ' ', s).strip()
def parse(addr, county):
    a = norm(addr); cu = county.upper(); dist = None
    for m in DIST.finditer(a): dist = 'D' + m.group(1).zfill(2) + ('W' if m.group(2) else '')
    toks = [t.strip() for t in DIST.sub(',', a).split(',') if t.strip()]
    drop = {cu, f'CO {cu}', f'COUNTY {cu}', f'CO{cu}', 'IRELAND'}
    toks = [t for t in toks if t not in drop and not re.fullmatch(r'(CO|COUNTY) ' + cu, t)]
    return toks, dist, int(bool(re.search(r'\b(APT|APARTMENT|APARTMENTS|FLAT|UNIT)\b', a))), ' '.join(a.split())
Pp = [parse(a, c) for a, c in zip(d.address.values, d.county.values)]
d['toks'] = [p[0] for p in Pp]; d['dist_txt'] = [p[1] for p in Pp]; d['apt'] = [p[2] for p in Pp]
d['pid'] = d.county.str.upper() + '|' + pd.Series([p[3] for p in Pp], index=d.index)
d['last'] = [t[-1] if t else '~' for t in d.toks]
d = d[d.groupby(['sale_date', 'price', 'county', 'last']).pid.transform('size').eq(1)].copy()
d['lp'] = np.log(d.price); d['yr'] = d.sale_date.dt.year
q = d.groupby('yr').lp.quantile([.01, .99]).unstack()
d = d[d.lp.between(q.loc[d.yr, .01].values, q.loc[d.yr, .99].values)].copy()
rk = d.eircode.fillna('').str.upper().str.replace(' ', '').str[:3]
d['dist_rk'] = np.where(rk.str.match(r'^D\d\d$') | rk.eq('D6W'), rk.where(~rk.eq('D6W'), 'D06W'), None)
d['dist'] = np.where(d.county.eq('Dublin'), pd.Series(d.dist_rk).fillna(pd.Series(d.dist_txt)).values, None)
print('clean sales', len(d), flush=True)

# ---------------- RTB locations and matching ----------------
R = pd.read_csv(SRC / 'raw/cso_pxstat/rents/RIH02.csv', low_memory=False)
R = R.rename(columns={'HalfYear': 'hy', 'Number of Bedrooms': 'beds', 'Property Type': 'ptype', 'Location': 'loc'})
R['loc'] = R['loc'].str.strip().str.replace(r'\s+,', ',', regex=True)
COUNTIES = sorted(d.county.unique())
def loc_info(L):
    if L in COUNTIES: return dict(kind='county', county=L, dist=None, name=None)
    m = re.fullmatch(r'Dublin (\d{1,2})(W?)', L)
    if m: return dict(kind='district', county='Dublin', dist='D' + m.group(1).zfill(2) + m.group(2), name=None)
    if ',' in L:
        nm, par = [x.strip() for x in L.rsplit(',', 1)]
        m = re.fullmatch(r'Dublin (\d{1,2})(W?)', par)
        if m: return dict(kind='fine', county='Dublin', dist='D' + m.group(1).zfill(2) + m.group(2), name=norm(nm))
        return dict(kind='fine', county=par, dist=None, name=norm(nm))
    m = re.fullmatch(r'(.+) (Town|City)', L)
    if m: return dict(kind='countytown', county=m.group(1), dist=None, name=norm(m.group(1)))
    return dict(kind='other', county=None, dist=None, name=None)
LI = pd.DataFrame([dict(loc=L, **loc_info(L)) for L in pd.Series(R['loc'].unique())])
assert LI.loc[LI.kind == 'other'].empty
fine = LI[LI.kind == 'fine'].copy()
byc = {}
for _, r in fine.iterrows(): byc.setdefault(r.county, {}).setdefault(r['name'], []).append((r['loc'], r.dist))
amb = set(fine[fine.county == 'Dublin'].groupby('name').filter(lambda z: len(z) > 1).name)
def match(toks, county, dist):
    G = byc.get(county)
    if G is None or not toks: return None
    best, bpos, n = None, -1, len(toks)
    for i, t in enumerate(toks):
        cands = [t]
        if i == n - 1:
            w = t.split(); cands += [' '.join(w[k:]) for k in range(1, len(w)) if len(' '.join(w[k:])) >= 5]
        for c in cands:
            for loc, ld in G.get(c, []):
                if county == 'Dublin':
                    if c in amb:
                        if dist is None or ld != dist: continue
                    elif ld is not None and dist is not None and ld != dist: continue
                if i > bpos: best, bpos = loc, i
    return best
d['fine'] = [match(t, c, ds) for t, c, ds in zip(d.toks, d.county, d.dist)]
d['half'] = d.pid.map(lambda s: int(hashlib.md5(s.encode()).hexdigest()[:8], 16) % 2).values
REG = {**{c: 'Border' for c in ['Cavan', 'Donegal', 'Leitrim', 'Monaghan', 'Sligo']}, **{c: 'West' for c in ['Galway', 'Mayo', 'Roscommon']},
       **{c: 'Mid-West' for c in ['Clare', 'Limerick', 'Tipperary']}, **{c: 'South-East' for c in ['Carlow', 'Kilkenny', 'Waterford', 'Wexford']},
       **{c: 'South-West' for c in ['Cork', 'Kerry']}, 'Dublin': 'Dublin', **{c: 'Mid-East' for c in ['Kildare', 'Meath', 'Wicklow', 'Louth']},
       **{c: 'Midland' for c in ['Laois', 'Longford', 'Offaly', 'Westmeath']}}
d['region'] = d.county.map(REG); assert d.region.notna().all()
S = d[['yr', 'lp', 'newb', 'apt', 'county', 'region', 'dist', 'fine', 'half']].copy()
S['fine_loc'], S['county_loc'], S['dist_loc'] = S.fine, S.county, S.dist
print('sales matched to a fine RTB location', round(S.fine.notna().mean(), 3), flush=True)

# ---------------- rent cells and area x year levels ----------------
R = R[R.beds.isin(['One bed', 'Two bed', 'Three bed', 'Four plus bed']) & (R.ptype != 'All property types') & (R.VALUE > 0)].copy()
R['yr'] = R.hy.str[:4].astype(int); R['h'] = R.hy.str[-1].astype(int); R['lr'] = np.log(R.VALUE * 12)
R['cell'] = R.ptype + '|' + R.beds
R = R.merge(LI[['loc', 'kind', 'county', 'dist']], on='loc'); R = R[R.yr.between(2010, 2025)]
R['fine_loc'] = np.where(R.kind == 'fine', R['loc'], None)
R['county_loc'] = np.where(R.kind == 'county', R['loc'], None)
R['dist_loc'] = np.where(R.kind == 'district', R['dist'], None)


def fe_levels(df, y, ctrl, key):
    df = df.dropna(subset=[key]).copy(); df['cellid'] = df[key].astype(str) + '#' + df.yr.astype(str)
    fe = pd.Series(pf.feols(f'{y} ~ {ctrl} | cellid', data=df).fixef()['C(cellid)'])
    out = pd.DataFrame({'lev': fe, 'n': df.groupby('cellid').size().reindex(fe.index)}).reset_index().rename(columns={'index': 'cellid'})
    out[[key, 'yr']] = out.cellid.str.rsplit('#', n=1, expand=True); out['yr'] = out.yr.astype(int)
    return out.drop(columns='cellid')


PC = 'newb + apt + newb:apt'
def build(key):
    sp, rr = S[S[key].notna()], R[R[key].notna()]
    parts = [fe_levels(df, 'lp', PC, key).rename(columns={'lev': nm, 'n': 'n_' + nm})
             for nm, df in [('p', sp), ('pa', sp[sp.half == 0]), ('pb', sp[sp.half == 1])]]
    parts += [fe_levels(df, 'lr', 'C(cell)', key).rename(columns={'lev': nm, 'n': 'n_' + nm})
              for nm, df in [('ra', rr[rr.h == 1]), ('rb', rr[rr.h == 2]), ('r', rr)]]
    A = parts[0]
    for p_ in parts[1:]: A = A.merge(p_, on=[key, 'yr'], how='outer')
    return A.rename(columns={key: 'area'})

LEV = {}
A = build('fine_loc'); mf = fine.set_index('loc'); A['county'] = A.area.map(mf.county); A['dist'] = A.area.map(mf.dist); LEV['fine'] = A
A = build('county_loc'); A['county'] = A.area; A['dist'] = None; LEV['county'] = A
A = build('dist_loc'); A['county'] = 'Dublin'; A['dist'] = A.area; LEV['district'] = A
for A in LEV.values(): A['region'] = A.county.map(REG)


def load(tag):
    A = LEV[tag.replace('_nodublin', '').replace('_dublin', '')].copy()
    if tag.endswith('_nodublin'): A = A[A.county != 'Dublin']
    if tag.endswith('_dublin'): A = A[(A.county == 'Dublin') & A['dist'].notna()]
    A = A.sort_values(['area', 'yr'])
    lag = A[['area', 'yr', 'p', 'r']].copy(); lag['yr'] = lag.yr + 1
    A = A.merge(lag.rename(columns={'p': 'p_lag', 'r': 'r_lag'}), on=['area', 'yr'], how='left')
    A = A.dropna(subset=['pa', 'pb', 'ra', 'rb', 'p', 'r'])
    A = A[(A.n_pa >= 10) & (A.n_pb >= 10) & (A.n_ra >= 2) & (A.n_rb >= 2)].copy()
    A['yr_s'] = A.yr.astype(str); A['county_yr'] = A.county + '_' + A.yr_s
    A['region_yr'] = A.region + '_' + A.yr_s; A['dist_yr'] = A['dist'].astype(str) + '_' + A.yr_s
    return A


def dm(x, g, w):
    return x - (w * x).groupby(g).transform('sum') / w.groupby(g).transform('sum')


rng = np.random.default_rng(20261109); rows = []
SPECS = [('fine', 'RTB towns and neighbourhoods', 'county x year', 'county_yr', 'county', True),
         ('fine', 'RTB towns and neighbourhoods', 'year only', 'yr_s', 'county', True),
         ('fine_nodublin', '', 'county x year', 'county_yr', 'county', False),
         ('fine_dublin', '', 'district x year', 'dist_yr', 'dist', False),
         ('district', '', 'Dublin x year', 'yr_s', 'area', False),
         ('county', 'counties', 'NUTS3 region x year', 'region_yr', 'county', True),
         ('county', 'counties', 'year only', 'yr_s', 'county', True)]
for tag, lab, within, fe, cl, report in SPECS:
    A = load(tag)
    for wname in ['none', 'sales']:
        for ivname, zf, zr in [('split halves', 'pb', 'rb'), ('adjacent year', 'p_lag', 'r_lag')]:
            Sx = A.dropna(subset=[zf, zr]).copy(); Sx = Sx[Sx.groupby(fe).r.transform('size') >= 2]
            uu, inv = np.unique(Sx[cl].values, return_inverse=True)
            if not (report and wname == 'none' and ivname == 'split halves'):
                for _ in range(200): rng.exponential(1.0, len(uu))   # draws of the unreported specification, discarded
                continue
            kw = dict(vcov={'CRV1': cl})
            m_f = pf.feols(f'r ~ 1 | {fe} | pa ~ pb', data=Sx, **kw); m_r = pf.feols(f'p ~ 1 | {fe} | ra ~ rb', data=Sx, **kw)
            g = Sx[fe]
            def ratio(ww):
                ww = pd.Series(ww, index=Sx.index); dd = {v: dm(Sx[v], g, ww) for v in ['r', 'p', 'pa', 'pb', 'ra', 'rb']}
                return ((ww * dd['r'] * dd['pb']).sum() / (ww * dd['pa'] * dd['pb']).sum(),
                        (ww * dd['p'] * dd['rb']).sum() / (ww * dd['ra'] * dd['rb']).sum())
            dr = np.array([(lambda t: t[0] * t[1])(ratio(rng.exponential(1.0, len(uu))[inv])) for _ in range(200)])
            bf, br = m_f.coef()['pa'], m_r.coef()['ra']
            rows.append(dict(areas_are=lab, within=within, area_years=len(Sx), areas=Sx.area.nunique(), clusters=len(uu),
                             beta_f=bf, se_f=m_f.se()['pa'], beta_r=br, se_r=m_r.se()['ra'], product=bf * br,
                             boot_p025=np.quantile(dr, .025), boot_p975=np.quantile(dr, .975)))
            print({k: (round(v, 3) if isinstance(v, float) else v) for k, v in rows[-1].items()}, flush=True)
pd.DataFrame(rows).to_csv(RESULTS / '03_ie_scale_product.csv', index=False)
