"""Historical Amsterdam: the rent-price elasticity of the same property, 1900-1979.

Run from the project root:  py intl/historical/amsterdam_beta.py

Data: replication archive of Eichholtz, Korevaar, Lindenthal and Tallec (RFS 2021), DataAmsterdamInput.csv (realtor
archive transactions, already on disk under D:/Housing Data/worldwide_rent_price_20261113/raw/RP258/). Concepts follow
intl/tests/equal_price_external/amsterdam.py:
  price  executed sale price (auction or private), excluding appraisals (Taxatie) and withdrawn auctions (Opgehouden);
  rent   annual lease rent recorded on the row (Huur), excluding rows that report an estimated rental value (HW);
Amsterdam only, 1900-1979, rows flagged as multi-unit duplicates dropped. Neighbourhood codes from the archive's
geocoded addresses. Prices and rents are nominal guilders; time effects absorb inflation.

Design, as in the paper's main estimate: ln rent on ln price of the same row, with the price instrumented by another
executed sale of the same property (nearest in time, at least one year apart), effects for street x decade, the year
of the row and the year of the instrument sale, standard errors clustered by street. Reverse: ln price on ln rent,
rent instrumented by the lease rent recorded at another row of the same property. The product of the two slopes is
the squared correlation of the persistent components (one factor gives one).
Output: intl/historical/results_amsterdam_beta.csv.
"""
from pathlib import Path

import numpy as np
import pandas as pd
import pyfixest as pf

import config
RAW = config.RAW / 'worldwide_rent_price_20261113/raw/RP258/extracted/ForReplication/data'
OUT = Path(__file__).resolve().parent


def read():
    a = pd.read_csv(RAW / 'DataAmsterdamInput.csv', low_memory=False)
    geo = pd.read_csv(RAW / 'geocoded.addresses.amsterdam.csv', usecols=['full.addr', 'neigh.code'])
    neigh = geo.dropna().drop_duplicates('full.addr').set_index('full.addr')['neigh.code']
    a = a[(a.Plaats == 'Amsterdam') & a.Y.between(1900, 1979) & a['Dubbele invoer'].isna() & a.PropID2.notna()].copy()
    a['year'] = a.Y.astype(int)
    a['street'] = a.StraatMod.fillna(a.Straat).astype(str)
    a['area'] = (a.street + ' ' + a.No.astype(str) + ', Amsterdam, Netherlands').map(neigh)
    t = a.Type.fillna('').astype(str).str.strip()
    a['use'] = np.select([t.isin(['w', 'w+']), t.isin(['r', 'r+'])], ['w', 'r'], default='unknown')
    price = pd.to_numeric(a.Price, errors='coerce')
    rent = pd.to_numeric(a.Huur, errors='coerce')
    a['price'] = price.where((a.Taxatie == 0) & (a.Opgehouden == 0) & (price > 0))
    a['rent'] = rent.where((a.HW == 0) & (rent > 0))
    a['erfpacht'] = pd.to_numeric(a.Erfpacht, errors='coerce').fillna(0).eq(1)
    a['private'] = pd.to_numeric(a.Onderhands, errors='coerce').fillna(0).eq(1)
    a['row'] = np.arange(len(a))
    return a


def nearest(base, pool, value, max_gap=None, direction=None):
    """For each base row, the value at the nearest other row of the same property (different year)."""
    m = base[['row', 'PropID2', 'year']].merge(pool[['row', 'PropID2', 'year', value]].rename(
        columns={'row': 'row_z', 'year': 'year_z', value: 'z'}), on='PropID2')
    m = m[(m.row_z != m.row) & (m.year_z != m.year)]
    if direction == 'previous':
        m = m[m.year_z < m.year]
    if direction == 'next':
        m = m[m.year_z > m.year]
    m['gap'] = (m.year_z - m.year).abs()
    if max_gap:
        m = m[m.gap <= max_gap]
    m = m.sort_values(['gap', 'year_z']).drop_duplicates('row')
    return m.set_index('row')[['z', 'year_z', 'gap']]


def fit(d, dep, x, fe, cluster='street', label='', kind='forward'):
    d = d.dropna(subset=[dep, x, 'z']).copy()
    d['cell'] = d[fe.split('|')[0]].astype(str) + '_' + (d.year // 10).astype(str)
    d['zyear'] = d.year_z.astype(int).astype(str)
    d['yr'] = d.year.astype(str)
    for _ in range(5):
        keep = d.groupby('cell').cell.transform('size').gt(1) & d.groupby('zyear').zyear.transform('size').gt(1)
        d = d[keep]
    d = d.reset_index(drop=True)
    iv = pf.feols(f'{dep} ~ 1 | cell + yr + zyear | {x} ~ z', d, vcov={'CRV1': cluster})
    ols = pf.feols(f'{dep} ~ {x} | cell + yr', d, vcov={'CRV1': cluster})
    fs = pf.feols(f'{x} ~ z | cell + yr + zyear', d, vcov={'CRV1': cluster})
    return dict(spec=label, direction=kind, coef=float(iv.coef()[x]), se=float(iv.se()[x]), ols=float(ols.coef()[x]),
                first_stage=float(fs.coef()['z']), F=float((fs.coef()['z'] / fs.se()['z']) ** 2), N=int(iv._N),
                properties=int(d.PropID2.nunique()), streets=int(d.street.nunique()), median_gap=float(d.gap.median()))


def main():
    a = read()
    sales = a[a.price.notna()]
    leases = a[a.rent.notna()]
    both = a[a.price.notna() & a.rent.notna()].copy()
    both['lp'], both['lr'] = np.log(both.price), np.log(both.rent)
    y = both.lr - both.lp
    lo = y.groupby(both.year // 10).transform(lambda s: s.quantile(.01))
    hi = y.groupby(both.year // 10).transform(lambda s: s.quantile(.99))
    both = both[y.between(lo, hi)].copy()
    sales_log = sales.assign(lpz=np.log(sales.price))
    leases_log = leases.assign(lrz=np.log(leases.rent))
    print('rows with executed price and lease rent', len(both), 'properties', both.PropID2.nunique(), flush=True)

    def with_price_iv(d, **k):
        z = nearest(d, sales_log, 'lpz', **k)
        return d.join(z, on='row', how='inner')

    def with_rent_iv(d, **k):
        z = nearest(d, leases_log, 'lrz', **k)
        return d.join(z, on='row', how='inner')

    base = both[~both.erfpacht]
    rows = []
    specs = [
        ('main: lease rent, executed price, no ground lease', base, {}, 'street'),
        ('ground-lease properties included', both, {}, 'street'),
        ('dwellings only (type w)', base[base.use == 'w'], {}, 'street'),
        ('auction sales only', base[~base.private], {}, 'street'),
        ('neighbourhood x decade', base[base.area.notna()], {}, 'area'),
        ('previous sale as instrument', base, {'direction': 'previous'}, 'street'),
        ('next sale as instrument', base, {'direction': 'next'}, 'street'),
        ('instrument within 10 years', base, {'max_gap': 10}, 'street'),
        ('1900-1939', base[base.year.between(1900, 1939)], {}, 'street'),
        ('1946-1979', base[base.year.between(1946, 1979)], {}, 'street'),
    ]
    for label, d, k, geo in specs:
        r = fit(with_price_iv(d, **k), 'lr', 'lp', geo, cluster='street', label=label)
        rows.append(r)
        print(label, round(r['coef'], 3), '(', round(r['se'], 3), ') OLS', round(r['ols'], 3), 'N', r['N'], 'F', round(r['F']), flush=True)
    r = fit(with_price_iv(base), 'lr', 'lp', 'street', cluster='PropID2', label='main, clustered by property')
    rows.append(r)
    # reverse elasticity and the product
    for label, d in [('main: lease rent, executed price, no ground lease', base), ('dwellings only (type w)', base[base.use == 'w'])]:
        rv = fit(with_rent_iv(d), 'lp', 'lr', 'street', label=label, kind='reverse')
        rows.append(rv)
        fw = next(x for x in rows if x['spec'] == label and x['direction'] == 'forward')
        rows.append(dict(spec=label, direction='product', coef=fw['coef'] * rv['coef']))
        print(label, 'reverse', round(rv['coef'], 3), '(', round(rv['se'], 3), ') N', rv['N'], 'product', round(fw['coef'] * rv['coef'], 3), flush=True)
    # same-sample product with a Bayesian bootstrap over streets
    zp = nearest(base, sales_log, 'lpz').rename(columns={'z': 'zp', 'year_z': 'yzp', 'gap': 'gp'})
    zr = nearest(base, leases_log, 'lrz').rename(columns={'z': 'zr', 'year_z': 'yzr', 'gap': 'gr'})
    s = base.join(zp, on='row', how='inner').join(zr, on='row', how='inner').copy()
    s['cell'] = s.street + '_' + (s.year // 10).astype(str)
    s = s[s.groupby('cell').cell.transform('size').gt(1)].reset_index(drop=True)
    def demean(df, w):
        out = {}
        for c in ['lr', 'lp', 'zp', 'zr']:
            m1 = (df[c] * w).groupby(df.cell).transform('sum') / w.groupby(df.cell).transform('sum')
            out[c] = df[c] - m1
        return pd.DataFrame(out)
    def slopes(w):
        r = demean(s, w)
        fwd = np.sum(w * r.zp * r.lr) / np.sum(w * r.zp * r.lp)
        rev = np.sum(w * r.zr * r.lp) / np.sum(w * r.zr * r.lr)
        return fwd, rev
    f0, r0 = slopes(pd.Series(1.0, index=s.index))
    rng = np.random.default_rng(20261115)
    streets = s.street.unique()
    draws = []
    for _ in range(500):
        g = pd.Series(rng.exponential(size=len(streets)), index=streets)
        draws.append(slopes(s.street.map(g)))
    D = np.array(draws)
    prod = D[:, 0] * D[:, 1]
    rows.append(dict(spec='same sample, street x decade demeaned, Bayesian bootstrap over streets', direction='forward',
                     coef=f0, lo=np.quantile(D[:, 0], .025), hi=np.quantile(D[:, 0], .975), N=len(s), properties=s.PropID2.nunique()))
    rows.append(dict(spec='same sample, street x decade demeaned, Bayesian bootstrap over streets', direction='reverse',
                     coef=r0, lo=np.quantile(D[:, 1], .025), hi=np.quantile(D[:, 1], .975), N=len(s)))
    rows.append(dict(spec='same sample, street x decade demeaned, Bayesian bootstrap over streets', direction='product',
                     coef=f0 * r0, lo=np.quantile(prod, .025), hi=np.quantile(prod, .975), N=len(s)))
    print('same sample N', len(s), 'forward', round(f0, 3), 'reverse', round(r0, 3), 'product', round(f0 * r0, 3),
          'interval', np.round(np.quantile(prod, [.025, .975]), 3), flush=True)
    pd.DataFrame(rows).to_csv(OUT / 'results_amsterdam_beta.csv', index=False)


if __name__ == '__main__':
    main()
