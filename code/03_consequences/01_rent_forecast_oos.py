"""First observed owner-to-rental listings and panel transitions. Run from the project root.

Only features dated by the forecast origin enter the model. A frozen evaluation file
without rent is written outside Dropbox before its outcomes are joined for scoring.
"""
from pathlib import Path
import argparse
import json
import os
import hashlib

import duckdb
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.impute import SimpleImputer
from sklearn.pipeline import make_pipeline
from sklearn.linear_model import Ridge
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
BUILT = Path(os.environ.get('WRCB_BUILT','D:/Housing Analysis/HOUSING_YIELDS_20261104/data'))
STD = Path(os.environ.get('WRCB_STD','D:/Housing Analysis/STD_20261114/records'))
CACHE = BUILT / 'rent_forecast_20261123'
CACHE.mkdir(exist_ok=True)
YEARS = {'uk':(2015,2019,2020), 'us':(1991,2019,2023), 'tw':(2016,2023,2025)}
# 2021 and 2023 are both US tests, 2024 and 2025 both Taiwan tests.
STEP = {'uk':1,'us':2,'tw':1}

def build(c, market):
    if market == 'uk':
        c.sql(f"""create table rents as select uprn::varchar id, cast(d as date) dt, annual_rent amount,
            sector geo, district parent, ptype kind, true eligible
            from '{BUILT}/base.parquet' where market='rent' and uprn is not null and sector is not null
            and ptype in ('house','flat') and d between '2009-01-01' and '2020-12-31'
            and annual_rent between 2000 and 500000
            qualify row_number() over(partition by uprn,listing_id order by d, source_chunk,source_record_number)=1""")
        c.sql(f"""create table owners as select uprn::varchar id, cd, sector geo, district parent, ptype kind,
            ln(fa) size, rooms bedrooms, sap quality, built_form form, age_g vintage, lad region
            from '{BUILT}/ms_stock.parquet' where tenure='owner'""")
        c.sql(f"""create table sales as select p.uprn::varchar id, cast(p.d as date) dt, median(p.price) price,
            s.sector geo,s.district parent,s.ptype kind from '{BUILT}/ms_sales.parquet' p
            join '{BUILT}/ms_stock.parquet' s using(uprn) group by all""")
    else:
        src = STD / ('us_ahs.parquet' if market=='us' else 'taiwan.parquet')
        where = "where starts_with(frame,'N')" if market=='us' else "where type='flat'"
        geo,parent = ('geo_metro','geo_region') if market=='us' else ('geo_township','geo_county')
        c.sql(f"""create view records as select *, coalesce({geo},{parent},'unknown') geo,
                coalesce({parent},'unknown') parent from '{src}' {where}""")
        c.sql("""create table rents as select object_id id,cast(date as date) dt,value_nominal amount,geo,parent,type kind,
              not (coalesce(flag_social,false) or coalesce(flag_regulated,false) or coalesce(flag_nonstandard_let,false)
              or coalesce(flag_renewal,false)) eligible from records where side='rent' and value_nominal>0""")
        attrs = ("rooms, bathrooms quality, units_in_structure form, built_code vintage, weight" if market=='us'
                 else "rooms, trait_baths quality, trait_btype form, trait_age_band vintage, weight")
        c.sql(f"""create table sales as select object_id id,cast(date as date) dt,value_nominal price,
            geo,parent,type kind,ln(nullif(floor_area_m2,0)) size,bedrooms,{attrs},parent region
            from records where side='price' and value_nominal>0
            qualify row_number() over(partition by object_id,date order by obs_id,value_nominal)=1""")

    # First observed rental date of any retained tenure, including nonmarket rents.
    c.sql("""create table targets as with firstday as
        (select id,min(dt) dt from rents where id is not null group by id)
        select f.id,f.dt, median(r.amount) amount from firstday f join rents r using(id,dt)
        group by f.id,f.dt having bool_and(r.eligible)""")
    first,cal,last = YEARS[market]
    step = STEP[market]
    attrs = ("o.size,o.bedrooms,o.quality,o.form,o.vintage,o.region,1.0 weight" if market=='uk' else
             "p.size,p.bedrooms,p.quality,p.form,p.vintage,p.region,p.weight")
    ownerjoin = "join owners o on o.id=t.id and o.cd<=t.origin" if market=='uk' else ""
    dated = "and year(p.dt)=year(t.origin)" if market=='us' else ""
    c.sql(f"""create table pairs as select t.id,t.dt,t.origin,year(t.dt) yr,p.dt sale_date,p.price,p.geo,p.parent,p.kind,{attrs}
        from (select *, make_date(year(dt)-{step},12,31) origin from targets
        where year(dt) between {first} and {last}) t
        asof join (select * from sales where id is not null) p on t.id=p.id and t.origin>=p.dt
        {ownerjoin} where p.price>0 {dated}""")
    # Pre-origin rent levels and contemporaneous-to-sale price medians, using one record per unit-year.
    for table,var,alias in [('rents','amount','rentref'),('sales','price','priceref')]:
        if market=='us' and table=='rents':
            filter_extra='and eligible'
        else:
            filter_extra='and eligible' if table=='rents' else ''
        c.sql(f"""create table {alias}_units as select id,year(dt) y,geo,parent,kind,median({var}) v
                  from {table} where id is not null {filter_extra} group by all""")
        for lev in ['geo','parent','national']:
            keys = '' if lev=='national' else lev+','
            c.sql(f"""create table {alias}_{lev} as select y,{keys} kind,median(v) m,count(*) n from {alias}_units group by all""")
    joins=[]
    for prefix,alias,yr in [('r','rentref','year(p.origin)'),('s','priceref','year(p.sale_date)')]:
        for lev in ['geo','parent','national']:
            cond='' if lev=='national' else f' and p.{lev}={prefix}{lev}.{lev}'
            joins.append(f'left join {alias}_{lev} {prefix}{lev} on {prefix}{lev}.y={yr} and p.kind={prefix}{lev}.kind'+cond)
    def ref(k):
        return f'coalesce(case when {k}geo.n>=10 then {k}geo.m end,case when {k}parent.n>=10 then {k}parent.m end,{k}national.m)'
    w=c.sql(f"""select p.*, {ref('r')} anchor,ln(p.price/{ref('s')}) relprice,
        datediff('day',sale_date,origin)/365.25 elapsed from pairs p {' '.join(joins)}
        where {ref('r')}>0 and {ref('s')}>0 order by p.id""").df()
    assert w.id.is_unique and (w.sale_date<=w.origin).all() and (w.origin<w.dt).all()
    return w

def design(x):
    num=['size','bedrooms','quality','elapsed','log_anchor']
    cat=['kind','geo','parent','vintage','form']
    tx=ColumnTransformer([('continuous',make_pipeline(SimpleImputer(strategy='median',add_indicator=True),StandardScaler()),num),
                          ('categories',OneHotEncoder(handle_unknown='ignore',min_frequency=5),cat)])
    return make_pipeline(tx,Ridge(alpha=10,solver='lsqr',tol=1e-8))

def outcomes(c,ids):
    c.register('requested',pd.DataFrame({'id':ids}))
    o=c.sql('select id,amount from targets join requested using(id)').df().set_index('id').amount.reindex(ids).to_numpy()
    c.unregister('requested')
    assert np.isfinite(o).all() and (o>0).all()
    return o

MODELS=['traits','estimated','proportional','floor_one']
def forecast(c,m,w):
    _,cal,last=YEARS[m]
    w=w.copy()
    w['log_anchor']=np.log(w.anchor)
    for col in ['kind','geo','parent','vintage','form']:
        w[col]=w[col].fillna('missing').astype(str)
    for col in ['size','bedrooms','elapsed','quality']:
        w[col]=pd.to_numeric(w[col],errors='coerce')
    train=w[w.yr<cal].copy(); calibration=w[w.yr==cal].copy(); test=w[w.yr>cal].copy()
    assert len(set(train.id)&set(test.id))==0 and len(set(calibration.id)&set(test.id))==0
    y=outcomes(c,train.id)
    wy=train.weight/train.weight.mean()
    rent=design(train).fit(train,np.log(y/train.anchor),ridge__sample_weight=wy)
    price=design(train).fit(train,train.relprice,ridge__sample_weight=wy)
    def pieces(x):
        baseline=x.anchor.to_numpy()*np.exp(rent.predict(x))
        premium=x.relprice.to_numpy()-price.predict(x)
        return baseline,premium
    b,p=pieces(train)
    g=np.sum(wy*p*np.log(y/b))/np.sum(wy*p*p)
    def predictions(x):
        b,p=pieces(x)
        return np.column_stack([b,b*np.exp(g*p),b*np.exp(p),b*np.exp(np.maximum(0,p))]),p
    pred_cal,_=predictions(calibration)
    yc=outcomes(c,calibration.id)
    scale=np.sum(calibration.weight*yc)/np.sum(pred_cal*calibration.weight.to_numpy()[:,None],axis=0)
    pred,premium=predictions(test)
    pred*=scale
    save=test[['id','yr','geo','parent','kind','price','weight']].copy()
    save['premium']=premium
    cuts=np.quantile(p,[.2,.4,.6,.8])
    save['band']=1+np.searchsorted(cuts,premium)
    for i,model in enumerate(MODELS): save[model]=pred[:,i]
    path=CACHE/f'{m}_predictions.parquet'
    save.to_parquet(path,index=False)
    digest=hashlib.sha256(path.read_bytes()).hexdigest()
    testobs=outcomes(c,save.id)
    scored=pd.read_parquet(path)
    scored['observed']=testobs
    summary=[]
    def score(df,group):
        for model in MODELS:
            actual=df.observed.to_numpy(); forecast=df[model].to_numpy(); weights=df.weight.to_numpy()
            summary.append(dict(group=group,model=model,n=len(df),clusters=df.geo.nunique(),
                ratio=np.average(forecast,weights=weights)/np.average(actual,weights=weights),
                mae=np.average(abs(actual-forecast),weights=weights),
                log_rmse=np.sqrt(np.average(np.log(forecast/actual)**2,weights=weights)),
                actual_share=(df.weight*df.observed).sum()/(scored.weight*scored.observed).sum(),
                predicted_share=(df.weight*df[model]).sum()/(scored.weight*scored[model]).sum()))
    score(scored,'all')
    for name in ['band','yr','kind']:
        for k,df in scored.groupby(name): score(df,f'{name}={k}')
    pd.DataFrame(summary).to_csv(OUT/f'{m}_scores.csv',index=False)
    # Paired cluster-resampling intervals, conditional on fitted models and calibration.
    grp=scored.assign(errdiff=scored.weight*(abs(scored.estimated-scored.observed)-abs(scored.traits-scored.observed)),
                      gap=scored.weight*(scored.estimated-scored.traits), observed_money=scored.weight*scored.observed
                      ).groupby('geo')[['errdiff','gap','weight','observed_money']].sum()
    rng=np.random.default_rng(20261123)
    reps=rng.exponential(size=(1000,len(grp)))@grp.to_numpy()
    meta=dict(train=len(train),calibration=len(calibration),test=len(test),first_train=int(train.yr.min()),last_train=int(train.yr.max()),
              cal_year=cal,test_years=sorted(test.yr.unique().astype(int).tolist()),price_coefficient=float(g),
              calibration_factors=dict(zip(MODELS,scale)),forecast_sha256=digest,
              mae_diff_ci=np.quantile(reps[:,0]/reps[:,2],[.025,.975]).tolist(),
              level_ratio_diff_ci=np.quantile(reps[:,1]/reps[:,3],[.025,.975]).tolist())
    (OUT/f'{m}_design.json').write_text(json.dumps(meta,indent=2))
    # Donors for support: no test rent amount, at most one outcome per dwelling.
    w[['id','yr','kind','parent','geo','bedrooms','relprice','form','price','origin','sale_date']].to_parquet(CACHE/f'{m}_donors.parquet',index=False)
    print(m,meta,flush=True)
    print(pd.DataFrame(summary).head(4).to_string(index=False),flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('market',choices=YEARS)
    a=parser.parse_args()
    c=duckdb.connect(); c.sql("set threads=4"); c.sql("set memory_limit='6GB'")
    with threadpool_limits(limits=2):
        w=build(c,a.market)
        forecast(c,a.market,w)

