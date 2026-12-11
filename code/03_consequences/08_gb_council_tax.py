import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
"""Council tax against the value and the market rent of the same home, England and Wales letting-sale pairs.

Paper: Section 8.3 ("Council tax"), paragraphs 1 and 2, and the GB rows of Figure 1 (figure_synthesis). Numbers: on
34,990 houses, bill 0.328 (0.013) and rent 0.408 (0.012) per unit of value; tax per pound of rent -0.080 (0.017); with
the band from the previous sale and the next sale as instrument -0.088 (0.031); flats -0.072 (0.035). Band check
against the VOA counts: 33,167 LSOAs, correlation of the mean band 0.91 (slope 1.01), share in band E or above 0.86.
Rank-matched bands: tax 0.424 (0.011), per pound of rent 0.018 (0.016).

Cleaned copy of top_gb_council_tax_samehome.py (the decile table is dropped) and top_gb_council_tax_lsoa.py.
Design: the main estimate's design (sector x quarter effects, baseline hedonic controls, previous sale as instrument with
instrument-year effects, SEs by sector). The band is approximated by deflating a sale price to the valuation date
(1 April 1991 England, 1 April 2003 Wales) with the UK HPI (vintage 2019-12; the LA index from January 1995, chained to
the regional or England index before 1995); the bill is the band's ratio to band D.
  (a) band from the pair sale price; (b) band from the previous sale's price and date, next-sale instrument.
Validation: deflation bands of the 2019 owner and private rented stock (values from 01) against the VOA CTSOP 1.1
(31 March 2019) band counts of all dwellings, LSOAs with at least 20 of our homes. Rank-matched bands: within each LSOA,
homes ranked by 2019 value get bands matching the VOA shares (a bound, since VOA counts include cheaper rented homes).

Inputs: config.PAIRS; BUILT/ms_stock.parquet (LAD of each sector), BUILT/base.parquet (LSOA 2021 of each UPRN);
  RAW/gb_ukhpi_realtime_vintages/raw/Indices-2019-12.csv; RAW/uk_extra/raw/voa_ctsop/release_2024/
  CTSOP1-1-1993-2024/CTSOP1_1_2019_03_31.csv; output/derived/ms_stock_values.parquet (from 01).
Outputs: output/results/05_gb_council_tax.csv, 05_gb_council_tax_lsoa_validation.csv.
"""
import warnings

import duckdb
import numpy as np
import pandas as pd
import pyfixest as pf

from config import BUILT, CTRL, NEXT, NEXT_YEAR, PAIRS, PREV, PREV_YEAR, RAW, RESULTS, DERIVED

warnings.filterwarnings('ignore')
HPI = RAW / 'gb_ukhpi_realtime_vintages/raw/Indices-2019-12.csv'
CTSOP = RAW / 'uk_extra/raw/voa_ctsop/release_2024/CTSOP1-1-1993-2024/CTSOP1_1_2019_03_31.csv'
EN_T = [40000, 52000, 68000, 88000, 120000, 160000, 320000]
WA_T = [44000, 65000, 91000, 123000, 162000, 223000, 324000, 424000]
RATIO = np.array([6, 7, 8, 9, 11, 13, 15, 18, 21]) / 9
BANDS = ['band_a', 'band_b', 'band_c', 'band_d', 'band_e', 'band_f', 'band_g', 'band_h', 'band_i']
KW = dict(vcov={'CRV1': 'sector'}, fixef_rm='singleton')


def deflator(H, lad, rgn, dates):
    """Ratio of the valuation-date index to the index at the sale month, per home."""
    month = pd.to_datetime(dates).values.astype('datetime64[M]')
    wales = lad.fillna('').str.startswith('W').to_numpy()
    out = np.full(len(lad), np.nan)

    def idx(code, m):
        return H[code].reindex(pd.to_datetime(m)).to_numpy() if code in H.columns else np.full(len(m), np.nan)
    df = pd.DataFrame({'lad': lad.values, 'rgn': rgn.values, 'm': month, 'wales': wales})
    for (l, r, w), g in df.groupby(['lad', 'rgn', 'wales'], dropna=False):
        m = g.m.values
        if w:
            base = H[l].get(pd.Timestamp('2003-04-01'), np.nan) if l in H.columns else np.nan
            f = base / idx(l, m)
            if np.isnan(f).all():
                f = H['W92000004'][pd.Timestamp('2003-04-01')] / idx('W92000004', m)
        else:
            reg = r if (isinstance(r, str) and r in H.columns
                        and not np.isnan(H[r].get(pd.Timestamp('1991-04-01'), np.nan))) else 'E92000001'
            chain = H[reg][pd.Timestamp('1991-04-01')] / H[reg][pd.Timestamp('1995-01-01')]
            if l in H.columns and not np.isnan(H[l].get(pd.Timestamp('1995-01-01'), np.nan)):
                f = chain * H[l][pd.Timestamp('1995-01-01')] / idx(l, m)
            else:
                f = np.full(len(m), np.nan)
            pre = pd.to_datetime(m) < pd.Timestamp('1995-01-01')
            fr = H[reg][pd.Timestamp('1991-04-01')] / idx(reg, m)
            f = np.where(np.isnan(f) | pre, fr, f)
        out[g.index] = f
    return out


def band(value91, wales):
    return np.where(wales, np.searchsorted(WA_T, value91, side='left'), np.searchsorted(EN_T, value91, side='left'))


def iv(dep, data, z, zyear):
    s = data.dropna(subset=[z, dep]).rename(columns={z: 'zz', zyear: 'zyear'}).reset_index(drop=True)
    m = pf.feols(f'{dep} ~ {CTRL} + C(zyear) | sector^yq | lp ~ zz', data=s, **KW)
    return dict(coef=float(m.coef()['lp']), se=float(m.se()['lp']), N=int(m._N))


H = pd.read_csv(HPI, parse_dates=['Date']).pivot_table(index='Date', columns='Area_Code', values='Index')
STV = pd.read_parquet(DERIVED / 'ms_stock_values.parquet', columns=['uprn', 'tenure', 'lad', 'rgn', 'V'])
rg = STV[['lad', 'rgn']].dropna().drop_duplicates('lad').set_index('lad').rgn
lad_of = pd.read_parquet(BUILT / 'ms_stock.parquet', columns=['sector', 'lad']).dropna().groupby('sector').lad.agg(
    lambda s: s.mode().iat[0])

S = pd.read_parquet(PAIRS)
S['lad'] = S.sector.map(lad_of)
S['rgn'] = S.lad.map(rg)
S = S[S.lad.notna()].reset_index(drop=True)
wales = S.lad.str.startswith('W').to_numpy()
S['ct_a'] = RATIO[band(S.price.to_numpy() * deflator(H, S.lad, S.rgn, S.sd), wales)]
has_prev = S.p_prev_x.notna() & S.d_prev_x.notna()
S['ct_b'] = np.nan
S.loc[has_prev, 'ct_b'] = RATIO[band(S.loc[has_prev, 'p_prev_x'].to_numpy() * deflator(
    H, S.loc[has_prev, 'lad'].reset_index(drop=True), S.loc[has_prev, 'rgn'].reset_index(drop=True),
    S.loc[has_prev, 'd_prev_x'].reset_index(drop=True)), wales[has_prev.to_numpy()])]

# rank-matched bands within LSOA, on the 2019 stock plus the pair homes
c = duckdb.connect()
lsoa = c.sql(f"select uprn, any_value(lsoa21cd) lsoa from '{BUILT / 'base.parquet'}' "
             "where lsoa21cd is not null group by uprn").df()
st = STV[['uprn', 'lad', 'rgn', 'V']].merge(lsoa, on='uprn')
S = S.merge(lsoa, on='uprn', how='left')
h19 = H[H.index.year == 2019].mean()
month = pd.to_datetime(S.sd).values.astype('datetime64[M]')
at_sale = np.array([H[l].get(pd.Timestamp(m), np.nan) if l in H.columns else np.nan for l, m in zip(S.lad, month)])
S['V19'] = S.price * S.lad.map(h19).to_numpy() / at_sale
ct = pd.read_csv(CTSOP, encoding='utf-8-sig')
ct = ct[ct.geography == 'LSOA'].set_index('ecode')
for b in BANDS:
    ct[b] = pd.to_numeric(ct[b], errors='coerce').fillna(0)
tot = ct[BANDS].sum(axis=1)
pool = pd.concat([st[['uprn', 'lsoa', 'V']].rename(columns={'V': 'V19'}).assign(src='stock'),
                  S[['uprn', 'lsoa', 'V19']].dropna().assign(src='pair')], ignore_index=True)
pool = pool[pool.lsoa.isin(ct.index)]
pool['r'] = pool.groupby('lsoa').V19.rank(pct=True, method='average')
cuts = ct[BANDS].cumsum(axis=1).div(tot, axis=0).reindex(pool.lsoa).to_numpy()
pool['band_rank'] = (pool.r.to_numpy()[:, None] > cuts[:, :-1]).sum(axis=1)
pr = pool[pool.src == 'pair'].drop_duplicates('uprn').set_index('uprn').band_rank
S['ct_rank'] = np.where(S.uprn.isin(pr.index), RATIO[S.uprn.map(pr).fillna(-1).astype(int).clip(lower=0)], np.nan)

for v in ('a', 'b', 'rank'):
    S[f'lct_{v}'] = np.log(S[f'ct_{v}'])
    S[f'lct_rent_{v}'] = S[f'lct_{v}'] - S.lr
rows = []
for pt in ('house', 'flat'):
    b = S[S.ptype == pt]
    for label, dep, z, zy in [('ln rent', 'lr', PREV, PREV_YEAR),
                              ('ln council tax (a)', 'lct_a', PREV, PREV_YEAR),
                              ('ln council tax per rent (a)', 'lct_rent_a', PREV, PREV_YEAR),
                              ('ln council tax per rent (b), next-sale IV', 'lct_rent_b', NEXT, NEXT_YEAR),
                              ('ln council tax, LSOA rank-matched', 'lct_rank', PREV, PREV_YEAR),
                              ('ln council tax per rent, LSOA rank-matched', 'lct_rent_rank', PREV, PREV_YEAR)]:
        r = iv(dep, b, z, zy)
        rows.append(dict(ptype=pt, outcome=label, **r))
        print(pt, label, round(r['coef'], 3), '(', round(r['se'], 3), ')', r['N'], flush=True)
pd.DataFrame(rows).to_csv(RESULTS / '05_gb_council_tax.csv', index=False)

# validation of the deflation bands against the VOA counts
wst = st.lad.str.startswith('W').to_numpy()
f = deflator(H, st.lad.reset_index(drop=True), st.rgn.reset_index(drop=True), pd.Series(['2019-07-01'] * len(st)))
st['band_def'] = band(st.V.to_numpy() * f, wst)
ct['mean_band'] = (ct[BANDS] * np.arange(9)).sum(axis=1) / tot
ct['share_EplusH'] = ct[BANDS[4:]].sum(axis=1) / tot
g = st.groupby('lsoa').agg(n=('band_def', 'size'), mean_band=('band_def', 'mean'),
                           share_E=('band_def', lambda s: (s >= 4).mean()))
g = g[g.n >= 20].join(ct[['mean_band', 'share_EplusH']], rsuffix='_voa').dropna()
val = dict(lsoas=len(g), corr_mean_band=g.mean_band.corr(g.mean_band_voa), corr_share_E=g.share_E.corr(g.share_EplusH),
           mean_band_ours=g.mean_band.mean(), mean_band_voa=g.mean_band_voa.mean(),
           slope_ours_on_voa=np.polyfit(g.mean_band_voa, g.mean_band, 1)[0])
pd.DataFrame([val]).to_csv(RESULTS / '05_gb_council_tax_lsoa_validation.csv', index=False)
print(val)
