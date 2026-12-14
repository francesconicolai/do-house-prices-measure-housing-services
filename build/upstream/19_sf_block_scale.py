# San Francisco block and neighbourhood scale test, version 3 (15 November 2026): the design of sf_block_scale.py
# (13 November 2026) with one change, the rent sample is one row per TENANCY instead of one row per Rent Board report.
#
# Why. The Rent Board Housing Inventory field unique_id is one per report (561,625 rows, 561,625 ids), not one per unit,
# so sf_block_scale.py's drop_duplicates('unique_id') removed nothing: a tenancy reported in two or three annual
# inventories within 24 months of move-in entered the rent sample once per report, and the copies could fall in both
# random halves (wiki Open_Questions/Document_Consistency, 2026-11-14 item on the SF unique_id).
#
# Tenancy key (no unit number is published): assessor block | block address (100-block face) | year built |
#   bedrooms | bathrooms | floor-area band (all three normalised across the 2022 label formats, e.g. '1', 'One Bedroom'
#   and 'One-Bedroom' are one value) | move-in date. Building unit count is NOT in the key: the same tenancy is reported
#   with different unit counts in different years (for 18,948 block-face x unit-trait x move-in groups seen in 2+ years
#   the unit count changes, almost always across years and not within a year), so keying on it (as the std adapter 1.2
#   did) leaves those tenancies double counted. Year built varies across years far less (827 groups) and separates
#   buildings on a block face, so it stays.
#   Within one submission year, several reports can share a key. Across years the multiplicity of such keys mostly
#   varies (e.g. 2 reports in 2022, 1 in later years), so they are mainly duplicate or amended filings and are collapsed;
#   keys with the same multiplicity (2+) in every year they appear (likely distinct identical units with the same
#   move-in day) are the documented collisions, counted in sf_block_scale_v3_key.csv. The latest report of each tenancy
#   within 0-24 months of move-in is kept (as sf_block_scale.py kept the latest report per unique_id).
# Everything else is unchanged from sf_block_scale.py: rent and price samples, hedonic levels on random halves (drawn
#   per row, i.e. now per tenancy), harmonic count weights, comparisons, minimum counts, bootstrap on neighbourhoods
#   (300 draws), seed 20261113 and the order of random draws.
# Check: with --key unique_id this script reproduces intl/us_sf/results/sf_block_scale.csv exactly.
# Outputs (old outputs kept): intl/us_sf/results/sf_block_scale_v3.csv (main), sf_block_scale_v3_key.csv (key
#   diagnostics and collisions), sf_block_scale_v3_seeds.csv (point estimates for 20 seeds of the random halves, old and
#   new rent samples, to separate the deduplication from half-draw noise), sf_block_scale_v3.log.
# Run from the project root: py intl/us_sf/sf_block_scale_v3.py [--key unique_id] [--no-seeds]
import re, sys, numpy as np, pandas as pd, pyfixest as pf, warnings
from pathlib import Path
warnings.filterwarnings('ignore')
H = Path('D:/Housing Data'); O = Path(__file__).parent / 'results'; O.mkdir(exist_ok=True)
SEED = 20261113
KEY_MODE = sys.argv[sys.argv.index('--key') + 1] if '--key' in sys.argv else 'tenancy'
SEEDS = '--no-seeds' not in sys.argv


def band_mid(s, cap):
    n = s.fillna('').str.replace(',', '').str.findall(r'\d+')
    return n.map(lambda v: (float(v[0]) + float(v[1])) / 2 if len(v) >= 2 else (cap if len(v) == 1 else np.nan))


def norm_bed(s):
    s = s.fillna('').str.strip().str.lower()
    return pd.Series(np.select([s.str.contains('studio') | (s == '0'), s.str.contains(r'one|^1'), s.str.contains(r'two|^2'),
                                s.str.contains(r'three|^3'), s.str.contains(r'four|^4'), s.str.contains(r'5|five|six|more')],
                               ['0', '1', '2', '3', '4', '5+'], 'na'), index=s.index)


def norm_bath(s):
    s = s.fillna('').str.strip().str.lower()
    return pd.Series(np.select([s.str.contains('shared'), s.str.contains(r'one and a half|^1\.5'), s.str.contains(r'two and a half|^2\.5'),
                                s.str.contains(r'three|four|more|^3|^4'), s.str.contains(r'two|^2'), s.str.contains(r'one|^1'), s.str.match(r'^0')],
                               ['shared', '1.5', '2.5', '3+', '2', '1', '0'], 'na'), index=s.index)


def tenancy_key(R):
    sq = R.square_footage.fillna('').str.lower().str.replace(r'\s+', '', regex=True)
    return (R.block_num.fillna('').str.strip() + '|' + R.block_address.fillna('').str.strip().str.upper() + '|' +
            R.year_property_built.fillna('').str.strip() + '|' + norm_bed(R.bedroom_count) + '|' + norm_bath(R.bathroom_count) + '|' +
            sq + '|' + R.movein.dt.strftime('%Y-%m-%d').fillna('na'))


# ---- rents (as sf_block_scale.py, except the dedupe key)
RB = pd.read_csv(H / 'us_sf_rentboard_inventory/raw/rentboard_housing_inventory_20261113.csv', dtype=str)
RB.columns = [re.sub(r'\W+', '_', c.strip().lower()) for c in RB.columns]
print(RB.shape, flush=True)
R = RB[RB.occupancy_type.fillna('').str.contains('non-owner', case=False)].copy()
R['rent'] = band_mid(R.monthly_rent, np.nan)
R.loc[R.monthly_rent.fillna('').str.contains(r'\+|more|over', case=False), 'rent'] = np.nan  # open top band: drop
R['sqft'] = band_mid(R.square_footage, np.nan)
R['movein'] = pd.to_datetime(R.occupancy_or_vacancy_date, errors='coerce')
R['rep'] = pd.to_datetime(R.signature_date, errors='coerce').fillna(pd.to_datetime(R.submission_year + '-03-01', errors='coerce'))
R['age_m'] = (R.rep - R.movein).dt.days / 30.4
R['tenancy'] = tenancy_key(R)
# key diagnostics on all non-owner reports with a move-in date
kd = R[R.movein.notna()]
cnt = kd.groupby(['tenancy', 'submission_year']).size().unstack(fill_value=0)
mx = cnt.max(axis=1); mn = cnt.where(cnt > 0).min(axis=1); ny = (cnt > 0).sum(axis=1)
diag = {'non-owner reports with a move-in date': len(kd), 'distinct unique_id among them': kd.unique_id.nunique(),
        'distinct tenancy keys': len(cnt), 'tenancy keys reported in 2+ submission years': int((ny >= 2).sum()),
        'key-years with 2+ reports (same submission year)': int((cnt > 1).sum().sum()),
        'keys with 2+ reports in some year, multiplicity varying across years (duplicate or amended filings, collapsed)': int(((mx > 1) & (mn < mx)).sum()),
        'keys with the same multiplicity 2+ in every year (likely distinct identical units: collisions, merged)': int(((mx > 1) & (mn == mx) & (ny >= 2)).sum()),
        'keys with 2+ reports seen in one year only (undetermined, merged)': int(((mx > 1) & (ny == 1)).sum())}
Rs = R[(R.rent > 0) & R.age_m.between(0, 24)]
diag['reports in the rent sample (non-owner, rent band, 0-24 months after move-in)'] = len(Rs)
diag['tenancies in the rent sample'] = Rs.tenancy.nunique()
diag['reports per tenancy in the rent sample, mean'] = round(len(Rs) / max(Rs.tenancy.nunique(), 1), 4)
coll_units = (((mx > 1) & (mn == mx) & (ny >= 2)) * (mx - 1)).reindex(Rs.tenancy.unique()).fillna(0).sum()
diag['rent-sample tenancies on collision keys: extra units merged (upper bound of lost distinct units)'] = int(coll_units)
DEDUP = 'unique_id' if KEY_MODE == 'unique_id' else 'tenancy'
R = Rs.sort_values('rep').drop_duplicates(DEDUP, keep='last')
R['block'] = R.block_num.str.strip().str.zfill(4)
R['nbhd'] = R.analysis_neighborhood
R['util'] = (R[[c for c in R.columns if c.startswith('base_rent_includes')]] == 'Y').sum(axis=1)
R['yb'] = (pd.to_numeric(R.year_property_built, errors='coerce') // 10 * 10).fillna(0)
R['bsize'] = pd.cut(pd.to_numeric(R.unit_count, errors='coerce'), [0, 4, 9, 19, 49, 99, 1e6]).astype(str)
R['lr'] = np.log(R.rent); R['my'] = R.movein.dt.year
R = R.dropna(subset=['lr', 'block', 'nbhd'])
diag[f'rents after dedupe on {DEDUP} and dropping missing block/nbhd'] = len(R)
print('rents', len(R), 'blocks', R.block.nunique(), 'dedupe key', DEDUP, flush=True)
for k, v in diag.items(): print(f'  {k}: {v}', flush=True)

# ---- prices (unchanged)
cols = ['closed_roll_year', 'parcel_number', 'block', 'use_code', 'property_class_code', 'year_property_built', 'number_of_bathrooms',
        'number_of_bedrooms', 'number_of_units', 'property_area', 'current_sales_date', 'assessed_improvement_value',
        'assessed_land_value', 'analysis_neighborhood']
A = pd.concat([pd.read_csv(H / f'us_ca_sf_assessor_roll/raw/sf_secured_roll_{y}.csv', usecols=cols, dtype=str) for y in range(2011, 2026)])
A['y'] = A.closed_roll_year.astype(int); A['v'] = pd.to_numeric(A.assessed_land_value, errors='coerce').fillna(0) + pd.to_numeric(A.assessed_improvement_value, errors='coerce').fillna(0)
A = A.sort_values(['parcel_number', 'y'])
g = A.groupby('parcel_number')
A['sd_prev'] = g.current_sales_date.shift(1); A['v_prev'] = g.v.shift(1); A['v_next'] = g.v.shift(-1); A['y_next'] = g.y.shift(-1)
S = A[(A.current_sales_date != A.sd_prev) & A.sd_prev.notna() & A.current_sales_date.notna() & A.y.between(2012, 2023) & (A.y != 2017)
      & (A.y_next == A.y + 1) & (A.v_next > 1.05 * A.v_prev)].copy()
S = S[S.use_code.isin(['SRES', 'MRES']) | S.property_class_code.isin(['Z', 'ZBM', 'CO'])]
S['area'] = pd.to_numeric(S.property_area, errors='coerce'); S = S[S.area > 300]
S['lp'] = np.log(S.v_next); S['la'] = np.log(S.area)
for c in ['number_of_bathrooms', 'number_of_bedrooms', 'number_of_units']: S[c] = pd.to_numeric(S[c], errors='coerce').fillna(0).clip(upper=10).round()
S['yb'] = (pd.to_numeric(S.year_property_built, errors='coerce') // 10 * 10).fillna(0)
S['block'] = S.block.str.strip().str.zfill(4); S['nbhd'] = S.analysis_neighborhood
S = S.dropna(subset=['lp', 'nbhd'])
print('sales', len(S), 'blocks', S.block.nunique(), flush=True)

XR = 'C(bedroom_count) + C(bathroom_count) + np.log(sqft.fillna(sqft.median())) + C(bsize) + C(yb) + util + C(my)'
XS = 'la + C(number_of_bedrooms) + C(number_of_bathrooms) + C(number_of_units) + C(property_class_code) + C(yb) + C(y)'
COMPS = [('blocks within neighbourhood', 'block', 'nbhd', 'nbhd', 3),
         ('blocks within neighbourhood, 5+ per half', 'block', 'nbhd', 'nbhd', 5),
         ('blocks, citywide', 'block', None, 'nbhd', 3),
         ('neighbourhoods, citywide', 'nbhd', None, 'area', 20)]


def run(R, S, seed, boot=True):
    rng = np.random.default_rng(seed)

    def levels(df, area, formula_x, dep):
        out = []
        df = df.copy(); df['half'] = rng.integers(0, 2, len(df))
        for h in [0, 1]:
            d = df[df.half == h].copy(); d['cell'] = d[area]
            m = pf.feols(f'{dep} ~ {formula_x} | cell', data=d, fixef_rm='singleton')
            fe = pd.Series(m.fixef()['C(cell)']); fe.index = fe.index.astype(str)
            cnt = d.groupby('cell').size()
            out.append(pd.DataFrame({'lvl': fe, 'n': cnt.reindex(fe.index).values}).rename(columns=lambda c: f'{c}{h}'))
        return out[0].join(out[1], how='inner')
    rows = []
    for name, area, fe_area, cl, min_n in COMPS:
        LR = levels(R, area, XR, 'lr'); LP = levels(S, area, XS, 'lp')
        D = LR.rename(columns={'lvl0': 'rA', 'lvl1': 'rB', 'n0': 'nrA', 'n1': 'nrB'}).join(LP.rename(columns={'lvl0': 'pA', 'lvl1': 'pB', 'n0': 'npA', 'n1': 'npB'}), how='inner')
        D = D[(D[['nrA', 'nrB', 'npA', 'npB']] >= min_n).all(axis=1)].reset_index().rename(columns={'index': 'area'})
        key = R.drop_duplicates(area).set_index(area)
        D['nbhd'] = D.area.map(key.nbhd) if area != 'nbhd' else D.area
        D['w'] = 2 / (1 / (D.nrA + D.nrB) + 1 / (D.npA + D.npB)); D['one'] = 1
        if D.nbhd.isna().any(): D = D.dropna(subset=['nbhd'])
        fe = f'| {fe_area}' if fe_area else '| one'
        kw = dict(vcov={'CRV1': cl}, weights='w')
        f = pf.feols(f'rA ~ 1 {fe} | pA ~ pB', data=D, **kw); r = pf.feols(f'pA ~ 1 {fe} | rA ~ rB', data=D, **kw)
        bf, br = f.coef()['pA'], r.coef()['rA']
        row = dict(comparison=name, min_per_half=min_n, areas=len(D), beta_f=bf, se_f=f.se()['pA'], beta_r=br, se_r=r.se()['rA'],
                   product=bf * br, splithalf_corr_rent=np.corrcoef(D.rA, D.rB)[0, 1], splithalf_corr_price=np.corrcoef(D.pA, D.pB)[0, 1],
                   rent_records=int(D.nrA.sum() + D.nrB.sum()), price_records=int(D.npA.sum() + D.npB.sum()))
        if boot:
            m = pf.feols(f'sw(rA, pA, pB, rB) ~ 1 {fe}', data=D, weights='w', vcov='iid')
            res = {mm._depvar: mm.resid() for mm in m.all_fitted_models.values()}; idx = list(m.all_fitted_models.values())[0]._data.index
            c = D.loc[idx, cl].to_numpy(); u, inv = np.unique(c, return_inverse=True); w0 = D.loc[idx, 'w'].to_numpy()
            dr = []
            for _ in range(300):
                gg = rng.exponential(size=len(u))[inv] * w0
                dr.append(np.sum(gg * res['pB'] * res['rA']) / np.sum(gg * res['pB'] * res['pA']) * np.sum(gg * res['rB'] * res['pA']) / np.sum(gg * res['rB'] * res['rA']))
            row.update(clusters=len(u), product_lo=np.percentile(dr, 2.5), product_hi=np.percentile(dr, 97.5))
        rows.append(row)
    return pd.DataFrame(rows)


main = run(R, S, SEED, boot=True)
main.insert(1, 'rent_sample', f'one row per {DEDUP}')
order = ['comparison', 'rent_sample', 'min_per_half', 'areas', 'clusters', 'beta_f', 'se_f', 'beta_r', 'se_r', 'product', 'product_lo', 'product_hi',
         'splithalf_corr_rent', 'splithalf_corr_price', 'rent_records', 'price_records']
main = main[order]
print(main.round(3).to_string(index=False), flush=True)
if KEY_MODE == 'unique_id':
    main.to_csv(O / 'sf_block_scale_v3_check_unique_id.csv', index=False)
    old = pd.read_csv(O / 'sf_block_scale.csv')
    for c in ['areas', 'beta_f', 'beta_r', 'product', 'product_lo', 'product_hi']:
        print('reproduces sf_block_scale.csv', c, np.allclose(old[c].values, main[c].values, rtol=0, atol=1e-10), flush=True)
    sys.exit(0)
main.to_csv(O / 'sf_block_scale_v3.csv', index=False)
pd.DataFrame({'item': list(diag), 'value': list(diag.values())}).to_csv(O / 'sf_block_scale_v3_key.csv', index=False)

if SEEDS:
    Rold = Rs.sort_values('rep').drop_duplicates('unique_id', keep='last').copy()
    for c_, f_ in [('block', lambda x: x.block_num.str.strip().str.zfill(4)), ('nbhd', lambda x: x.analysis_neighborhood)]:
        Rold[c_] = f_(Rold)
    Rold['util'] = (Rold[[c for c in Rold.columns if c.startswith('base_rent_includes')]] == 'Y').sum(axis=1)
    Rold['yb'] = (pd.to_numeric(Rold.year_property_built, errors='coerce') // 10 * 10).fillna(0)
    Rold['bsize'] = pd.cut(pd.to_numeric(Rold.unit_count, errors='coerce'), [0, 4, 9, 19, 49, 99, 1e6]).astype(str)
    Rold['lr'] = np.log(Rold.rent); Rold['my'] = Rold.movein.dt.year
    Rold = Rold.dropna(subset=['lr', 'block', 'nbhd'])
    out = []
    for s_ in range(1, 21):
        for lab, RR in [('one row per unique_id (old)', Rold), ('one row per tenancy (v3)', R)]:
            d = run(RR, S, SEED + s_, boot=False); d.insert(0, 'seed', SEED + s_); d.insert(1, 'rent_sample', lab); out.append(d)
        print('seed', s_, flush=True)
    sd = pd.concat(out, ignore_index=True)
    sd.to_csv(O / 'sf_block_scale_v3_seeds.csv', index=False)
    print(sd.groupby(['rent_sample', 'comparison'])[['areas', 'beta_f', 'beta_r', 'product', 'splithalf_corr_rent']].agg(['mean', 'std']).round(3).to_string(), flush=True)
