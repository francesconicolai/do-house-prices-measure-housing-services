"""England EHS/MVS cross-sectional paid-rent holdout and owner consumption by income.

The 2024 surveyor value postdates rent interviews. This tests imputation with
masked dwellings, separately from the forward-dated listing and panel forecasts.
"""
from pathlib import Path
import hashlib
import json
import duckdb
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from forecast import STD, OUT, CACHE, BUILT, ROOT

def fit(x,y):
    cats=['geo_region','dwtype8','dwage6x','bedcat']
    tx=ColumnTransformer([('numeric',make_pipeline(SimpleImputer(strategy='median',add_indicator=True),
                         StandardScaler()),['log_area']),
                         ('categories',OneHotEncoder(handle_unknown='ignore'),cats)])
    model=make_pipeline(tx,Ridge(solver='lsqr',alpha=3,tol=1e-9))
    return model.fit(x,y,ridge__sample_weight=x.weight/x.weight.mean())

def main(return_inputs=False):
    records=pd.read_parquet(STD/'gb_mvs2024.parquet')
    assert not records.duplicated(['object_id','side']).any()
    frame=records[records.side=='price'].rename(columns={'value_nominal':'value'}).copy()
    rentable=records[(records.side=='rent')&(records.x_tenure=='private')&~records.flag_nonstandard_let.fillna(False)]
    data=frame.merge(rentable[['object_id','value_nominal']].rename(columns={'value_nominal':'rent'}),how='left')
    data['log_area']=np.log(data.floor_area_m2.where(data.floor_area_m2>0))
    data['bedcat']=data.bedrooms.fillna(-1).astype(str)
    for k in ['geo_region','dwtype8','dwage6x']:
        data[k]=data[k].astype('string').fillna('missing').astype(str)
    data['split']=data.object_id.map(lambda s:int.from_bytes(hashlib.sha256(('rent-equivalence-20261123|'+s).encode()).digest()[:8],'big')%10)
    private=data[data.rent.gt(0)].copy()
    tr=private[private.split<6];cal=private[private.split.isin([6,7])]
    test=private[private.split>=8]
    owner=data[data.x_tenure=='owner'].copy()
    rent=fit(tr,np.log(tr.rent));val=fit(tr,np.log(tr.value))
    def base(x):return np.exp(rent.predict(x))
    def premium(x):return np.log(x.value)-val.predict(x)
    p=premium(tr);g=np.sum(tr.weight*p*np.log(tr.rent/base(tr)))/np.sum(tr.weight*p**2)
    models=['traits','estimated','proportional','value_only']
    def pred(x):
        b=base(x);p=premium(x)
        return pd.DataFrame({'traits':b,'estimated':b*np.exp(g*p),'proportional':b*np.exp(p),'value_only':x.value},index=x.index)
    norm=cal.weight.dot(cal.rent)/pred(cal).mul(cal.weight,axis=0).sum()
    P=pred(test)*norm
    if not return_inputs:
        P.to_parquet(CACHE/'england_mvs_heldout_predictions.parquet',index=True)
    rows=[]
    for name in models:
        rows.append(dict(model=name,n=len(test),ratio=test.weight.dot(P[name])/test.weight.dot(test.rent),
                      mae=np.average(abs(P[name]-test.rent),weights=test.weight),
                      log_rmse=np.sqrt(np.average(np.log(P[name]/test.rent)**2,weights=test.weight))))
    if not return_inputs:
        pd.DataFrame(rows).to_csv(OUT/'england_paid_rent_holdout.csv',index=False)
    hh=Path('D:/Housing Data/uk_ukds/raw/SN9441/extracted/UKDA-9441-stata/stata/stata13/interview_22_plus_23_eul.dta')
    inc=pd.read_stata(hh,columns=['serialanon','BHCinceqv5'],convert_categoricals=False)
    owner['serialanon']=pd.to_numeric(owner.object_id.str.split(':').str[-1])
    assert inc.serialanon.is_unique
    owner=owner.merge(inc,on='serialanon',how='left',validate='1:1')
    op=pred(owner)*norm
    if return_inputs:
        return owner, op, private
    # Fixed aggregate; distribution comparisons do not depend on the units of the flow.
    w=owner.weight
    scaled=op.mul(w,axis=0)
    out=[]; eligible=owner.BHCinceqv5.isin(range(1,6))
    cuts=np.interp([.2,.4,.6,.8],np.cumsum(w.loc[owner.value.sort_values().index])/w.sum(),owner.value.sort_values())
    for group,bands,valid in [('income',owner.BHCinceqv5,eligible),('value',np.searchsorted(cuts,owner.value)+1,np.ones(len(owner),bool))]:
        for k in range(1,6):
            I=(bands==k)&valid
            shares=scaled.loc[I].sum()/scaled.loc[valid].sum()
            out.append(dict(group=group,quintile=k,n=int(I.sum()),units=w[I].sum(),**shares.to_dict()))
    tab=pd.DataFrame(out)
    tab.to_csv(OUT/'england_owner_consumption_shares.csv',index=False)
    # National England check at the coarsest common geography. Value fifths are
    # relative to each frame's own year, avoiding a comparison of nominal 2019 and 2024 values.
    c=duckdb.connect(); c.sql('set threads=4')
    lk=pd.read_csv(ROOT/'external/ons/lad23_rgn23_lookup.csv')[['LAD23CD','RGN23CD']].drop_duplicates()
    c.register('lookup',lk)
    cases=c.sql(f"""with s as (select v.uprn,coalesce(l.RGN23CD,v.rgn) geo_region, v.ptype kind,v.fa,
        ntile(5) over(order by v.V,v.uprn) band from '{BUILT}/ms_stock_values.parquet' v left join lookup l
        on l.LAD23CD=v.lad where v.tenure='owner' and starts_with(v.lad,'E'))
        select s.*,p.yr from s join '{CACHE}/uk_donors.parquet' p on p.id=s.uprn::varchar""").df()
    comp=owner[['geo_region','type','floor_area_m2','value','weight']].rename(columns={'type':'kind','floor_area_m2':'fa'}).copy()
    comp['band']=1+np.searchsorted(cuts,owner.value)
    comp['money']=scaled.estimated
    for df in [cases,comp]:
        df['area_band']=pd.cut(df.fa,[-np.inf,65,100,140,np.inf],right=False,labels=False)
    keys=['geo_region','kind','area_band','band']
    coverage=[]
    for label,donors in [('test',cases[cases.yr==2020]),('all',cases)]:
        n=donors.groupby(keys).size().rename('switchers')
        a=comp.join(n,on=keys)
        for k in [0,1,2,3,4,5]:
            x=a if k==0 else a[a.band==k]
            for minimum in [1,5,10]:
                mask=x.switchers.fillna(0)>=minimum
                coverage.append(dict(band=k,donor_period=label,minimum_donors=minimum,
                    sample_rows=len(x),money_coverage=x.loc[mask,'money'].sum()/x.money.sum(),
                    unit_coverage=x.loc[mask,'weight'].sum()/x.weight.sum()))
    pd.DataFrame(coverage).to_csv(OUT/'england_survey_coverage.csv',index=False)
    paired=test.weight*(abs(P.estimated-test.rent)-abs(P.traits-test.rent))
    rng=np.random.default_rng(20261123); draw=rng.exponential(size=(1000,len(test)))
    ci=np.quantile((draw@paired)/(draw@test.weight),[.025,.975])
    meta=dict(training=len(tr),calibration=len(cal),test=len(test),owners=len(owner),owners_with_income=int(eligible.sum()),
              weighted_share_with_income=w[eligible].sum()/w.sum(),price_slope=g,mae_diff_individual_ci=ci.tolist())
    (OUT/'england_survey_design.json').write_text(json.dumps(meta,indent=2))
    print(meta); print(tab.to_string(index=False))
if __name__=='__main__':main()

