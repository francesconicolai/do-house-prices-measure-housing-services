# Quality-of-life rankings with housing costs measured by rents or by values (2026-11-08; wiki Papers_Affected,
# Albouy 2016 REStat and Diamond 2016 AER convert owner values to rents at a single 7.85% rate, i.e. an elasticity of one).
# Rosen-Roback / Albouy index for each local authority j (log differences from the national mean):
#   QoL_j = s_h * h_j - s_w * w_j
# h_j: quality-adjusted housing cost; w_j: log median gross weekly pay of full-time workers (ASHE workplace analysis,
# NM_99_1, 2013-2020 mean); s_w = 0.51 (Albouy: labour share 0.75 x (1 - marginal tax 0.32)); s_h in {0.18, 0.33}
# (housing alone; housing plus local goods as in Albouy's cost-of-living share). Two versions of h_j:
#   value-based: LA effect in ln transaction price (deed-linked sales), the fixed-conversion approach;
#   rent-based:  LA effect in ln asking rent (first rental listings).
# LA effects from hedonic regressions with year effects, houses and flats pooled with a property-group interaction in the
# controls, 2013-2020. No skill adjustment of wages (a limitation; Albouy adjusts for worker characteristics).
# Outputs: rank correlation, top and bottom 15 under each, largest rank changes, and the slope of the QoL difference on
# the price level.
import duckdb, numpy as np, pandas as pd, pyfixest as pf, warnings
from pathlib import Path
from scipy.stats import spearmanr
warnings.filterwarnings('ignore'); pd.set_option('display.width', 250)
H = Path(__file__).parent; D = Path('D:/Housing Analysis/HOUSING_YIELDS_20261104/data'); O = H / 'results'
ASHE = 'D:/Housing Data/uk_nomis_labour/raw/ashe_wp_la.csv'
CTRL = 'np.log(fa) + C(bedrooms) + C(bathrooms) + C(receptions) + C(floor_g) + C(ageband) + sap + C(built_form) + C(property_type) + C(yr)'
c = duckdb.connect(); c.sql("set enable_progress_bar=false; set threads=8; set memory_limit='24GB'")
L = c.sql(f"""select b.market, b.ptype, b.property_type, b.bedrooms, b.bathrooms, b.receptions, b.fa, b.sap, b.ageband, b.built_form,
     case when b.floor_level in ('Ground','0','00','ground floor') then 'g' when b.floor_level in ('Basement','-1') then 'b'
        when b.floor_level is null or b.floor_level in ('NODATA!','') then null else 'u' end floor_g,
     b.lad23cd lad, year(cast(case when b.market='rent' then b.d else b.tx_date end as date)) yr,
     case when b.market='rent' then ln(b.annual_rent) else ln(b.tx_price) end lv
   from '{D}/base.parquet' b
   where b.ptype in ('house','flat') and b.fa between 15 and 1000 and b.lad23cd is not null
     and ((b.market='rent' and b.annual_rent between 2000 and 500000) or (b.market='sale' and b.tx_price between 20000 and 10000000 and b.tx_date is not null))
   qualify row_number() over (partition by b.market, b.uprn order by b.d) = 1""").df()
for k in ['ageband', 'built_form', 'property_type', 'floor_g']: L[k] = L[k].fillna('na')
L['sap'] = L.sap.fillna(L.sap.median()); L = L[L.yr.between(2013, 2020)].copy()
lev = {}
for mk in ['rent', 'sale']:
    z = L[L.market == mk].reset_index(drop=True)
    m = pf.feols(f'lv ~ {CTRL} | lad', data=z)
    fe = pd.Series(m.fixef()['C(lad)']); n = z.groupby('lad').size()
    lev[mk] = pd.DataFrame({'lev': fe, 'n': n.reindex(fe.index)})
A = lev['rent'].rename(columns={'lev': 'r', 'n': 'nr'}).join(lev['sale'].rename(columns={'lev': 'p', 'n': 'ns'}), how='inner')
W = pd.read_csv(ASHE); W = W[W.DATE_NAME.between(2013, 2020)]
W = W.groupby(['GEOGRAPHY_CODE', 'GEOGRAPHY_NAME']).OBS_VALUE.mean().reset_index()
W['w'] = np.log(W.OBS_VALUE)
A = A.join(W.set_index('GEOGRAPHY_CODE')[['GEOGRAPHY_NAME', 'w']], how='inner')
A = A[(A.nr >= 200) & (A.ns >= 200)].dropna().copy()
wt = A.ns  # demean with sales-count weights
for v in ['r', 'p', 'w']: A[v] = A[v] - np.average(A[v], weights=wt)
print(f'LAs: {len(A)}; slope of rent level on price level across LAs (OLS, weighted): '
      f'{np.polyfit(A.p, A.r, 1, w=np.sqrt(wt))[0]:.3f}')
rows, tops = [], []
for sh in [0.18, 0.33]:
    A[f'q_value_{sh}'] = sh * A.p - 0.51 * A.w; A[f'q_rent_{sh}'] = sh * A.r - 0.51 * A.w
    rho = spearmanr(A[f'q_value_{sh}'], A[f'q_rent_{sh}']).correlation
    A[f'rk_value_{sh}'] = A[f'q_value_{sh}'].rank(ascending=False); A[f'rk_rent_{sh}'] = A[f'q_rent_{sh}'].rank(ascending=False)
    d = (A[f'rk_value_{sh}'] - A[f'rk_rent_{sh}']).abs()
    top20v = set(A.nsmallest(20, f'rk_value_{sh}').index); top20r = set(A.nsmallest(20, f'rk_rent_{sh}').index)
    gap = A[f'q_value_{sh}'] - A[f'q_rent_{sh}']
    rows.append(dict(housing_share=sh, LAs=len(A), spearman=rho, median_abs_rank_change=d.median(), share_moving_50plus=(d >= 50).mean(),
                     top20_overlap=len(top20v & top20r), sd_q_value=A[f'q_value_{sh}'].std(), sd_q_rent=A[f'q_rent_{sh}'].std(),
                     slope_gap_on_price=np.polyfit(A.p, gap, 1)[0],
                     london_mean_q_value=A.loc[A.index.str.startswith('E09'), f'q_value_{sh}'].mean(),
                     london_mean_q_rent=A.loc[A.index.str.startswith('E09'), f'q_rent_{sh}'].mean()))
    for lab, col in [('value-based', f'rk_value_{sh}'), ('rent-based', f'rk_rent_{sh}')]:
        t = A.sort_values(col).head(15)
        tops.append(pd.DataFrame({'housing_share': sh, 'method': lab, 'rank': t[col].values, 'LA': t.GEOGRAPHY_NAME.values,
                                  'q': t[f"q_{'value' if lab == 'value-based' else 'rent'}_{sh}"].values,
                                  'other_rank': t[f"rk_{'rent' if lab == 'value-based' else 'value'}_{sh}"].values}))
R = pd.DataFrame(rows); T = pd.concat(tops)
A.reset_index().rename(columns={'index': 'lad'}).to_csv(O / 'Z_qol_la.csv', index=False); R.to_csv(O / 'Z_qol_summary.csv', index=False); T.to_csv(O / 'Z_qol_top15.csv', index=False)
print(R.to_string(index=False, float_format=lambda v: f'{v:.3f}'))
print(T[T.housing_share == 0.33].to_string(index=False, float_format=lambda v: f'{v:.3f}'))
mv = A.assign(change=A['rk_value_0.33'] - A['rk_rent_0.33']).sort_values('change')
print('largest falls under rent-based (value-based rank much better):'); print(mv.head(12)[['GEOGRAPHY_NAME', 'rk_value_0.33', 'rk_rent_0.33', 'p', 'r', 'w']].to_string(float_format=lambda v: f'{v:.3f}'))
print('largest rises under rent-based:'); print(mv.tail(12)[['GEOGRAPHY_NAME', 'rk_value_0.33', 'rk_rent_0.33', 'p', 'r', 'w']].to_string(float_format=lambda v: f'{v:.3f}'))
