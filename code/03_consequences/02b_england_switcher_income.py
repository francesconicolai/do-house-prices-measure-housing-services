"""Transport actual English switcher asking rents to EHS households by income.

Run from the project root. Only grouped estimates are written to the project.
"""
from pathlib import Path

import duckdb
import numpy as np
import openpyxl
import pandas as pd
from scipy.sparse import csr_matrix

from england_survey import main as survey
from forecast import BUILT, OUT, ROOT, STD
from uk_close_comparables import common_form
from uk_switcher_stock import prepare_stock_and_donors

INDICES = Path('D:/Housing Data/gb_official_prices_20261114')
INTERVIEW = Path('D:/Housing Data/uk_ukds/raw/SN9441/extracted/UKDA-9441-stata/stata/stata13/interview_22_plus_23_eul.dta')
PREFIX = 'england_switcher_income_'
STEPS = [('form', 1.10), ('form', 1.20), ('type', 1.20)]


def index_ratios():
    regions = {f'E1200000{i}' for i in range(1, 10)}
    wb = openpyxl.load_workbook(INDICES/'pipr_oct2026.xlsx', read_only=True, data_only=True)
    rows = []
    for date, area, _, _, index in wb['Table 1'].iter_rows(min_row=4, max_col=5, values_only=True):
        if area in regions and (date.year == 2019 or (date.year, date.month) in [(2023, 1), (2024, 7)]):
            rows.append((date, area, index))
        if len(rows) == 9*14:
            break
    wb.close()
    rents = pd.DataFrame(rows, columns=['date','region','index'])
    prices = pd.read_csv(INDICES/'ukhpi_average_aug2026.csv', parse_dates=['Date'])
    prices = prices[prices.Area_Code.isin(regions)].rename(columns={'Date':'date','Area_Code':'region','Average_Price':'index'})
    def ratios(frame, date):
        base = frame[frame.date.dt.year.eq(2019)].groupby('region')['index']
        assert (base.count() == 12).all() and len(base.count()) == 9
        return frame[frame.date.eq(date)].set_index('region')['index'] / base.mean()
    return pd.DataFrame({'hpi':ratios(prices,'2024-07-01'), 'pipr':ratios(rents,'2024-07-01'),
                         'pipr_interview':ratios(rents,'2023-01-01')})


def inputs():
    owner, fitted, private = survey(return_inputs=True)
    assert owner.object_id.is_unique and owner.BHCinceqv5.between(1,5).all()
    frame = pd.read_parquet(STD/'gb_mvs2024.parquet')
    paid = frame.loc[frame.side.eq('rent'),['object_id','value_nominal']].rename(columns={'value_nominal':'tenant_paid'})
    frame = frame[frame.side.eq('price') & frame.x_tenure.isin(['owner','private','social'])].copy()
    frame = frame.merge(paid,on='object_id',how='left',validate='1:1')
    frame['serialanon'] = pd.to_numeric(frame.object_id.str.split(':').str[-1])
    income = pd.read_stata(INTERVIEW, columns=['serialanon','BHCinceqv5'],convert_categoricals=False)
    frame = frame.merge(income, on='serialanon', how='left', validate='1:1')
    assert frame.BHCinceqv5.between(1,5).all()
    owner_rules = fitted[['estimated','traits']].copy()
    owner_rules['object_id'] = owner.object_id.to_numpy()
    frame = frame.merge(owner_rules, on='object_id',how='left',validate='1:1')
    frame = frame.merge(private[['object_id','rent','split']],on='object_id',how='left',validate='1:1')
    frame['form'] = common_form(frame)
    frame = frame.rename(columns={'value_nominal':'value','floor_area_m2':'fa','geo_region':'region'})
    frame = frame.join(index_ratios(),on='region')
    assert frame[['hpi','pipr','pipr_interview']].notna().all().all()
    return frame


def switchers():
    con = duckdb.connect()
    prepare_stock_and_donors(con)
    lookup = pd.read_csv(ROOT/'external/ons/lad23_rgn23_lookup.csv')[['LAD23CD','RGN23CD']]
    assert lookup.LAD23CD.is_unique
    con.register('lookup',lookup)
    df = con.sql(f"""select s.uprn, coalesce(l.RGN23CD,m.rgn) region, s.lad, s.V as value, s.fa, s.band,
        s.ptype as type, case when s.ptype='flat' then 'flat' else lower(s.form) end form,
        d.rent,d.yr,d.strict_timing from stock s join donors d using(uprn)
        join '{BUILT}/ms_stock.parquet' m using(uprn) left join lookup l on s.lad=l.LAD23CD
        where starts_with(s.lad,'E') order by s.uprn""").df()
    assert df.uprn.is_unique and df.region.str.startswith('E12').all() and df.rent.gt(0).all()
    # Cut points from the same England/Wales source frame as the donor bands.
    cuts = con.sql('select max(V) from stock group by band order by band').fetchnumpy()
    cuts = next(iter(cuts.values()))[:-1]
    assert np.array_equal(1+np.searchsorted(cuts,df.value),df.band)
    con.close()
    return df,cuts


def matches(frame, donors, cuts, common_indices=False):
    # Use the first qualifying tier. Each distinct switcher has one vote.
    price = frame.value / (frame.hpi.median() if common_indices else frame.hpi)
    band = 1 + np.searchsorted(cuts,price)
    groups = donors.groupby(['region','type','band']).indices
    values, areas, forms = (donors[c].to_numpy() for c in ['value','fa','form'])
    links, pointers, tiers = [], [0], []
    for region, kind, b, form, size, val in zip(frame.region,frame.type,band,frame.form,frame.fa,price):
        ids = groups.get((region,kind,b),np.empty(0,dtype=int))
        chosen = ids[:0]
        tier = 0
        for j,(key,factor) in enumerate(STEPS,1):
            mask = ((values[ids]>=val/factor)&(values[ids]<=val*factor)&
                    (areas[ids]>=size/factor)&(areas[ids]<=size*factor))
            if key == 'form':
                mask &= forms[ids] == form
            if mask.sum() >= 5:
                chosen = ids[mask]
                tier = j
                break
        links.extend(chosen)
        pointers.append(len(links))
        tiers.append(tier)
    M = csr_matrix((np.ones(len(links)), np.array(links,dtype=int),pointers),shape=(len(frame),len(donors)))
    count = M.getnnz(axis=1)
    mean = (M@donors.rent.to_numpy()) / np.where(count>0,count,np.nan)
    uplift = frame.pipr.median() if common_indices else frame.pipr.to_numpy()
    return M, np.array(tiers), mean*uplift


def gini(x,w):
    order = np.argsort(x)
    wx = w[order]*x[order]
    return 1 - np.dot(w[order],2*np.cumsum(wx)-wx)/(w.sum()*wx.sum())


def stats(x,w,q):
    mass = np.bincount(q,weights=w,minlength=6)[1:]
    flow = np.bincount(q,weights=w*x,minlength=6)[1:]
    means = flow/mass
    return 100*flow/flow.sum(), means, means[-1]/means[0], gini(x,w)


def main():
    frame = inputs()
    donors,cuts = switchers()
    w = frame.weight.to_numpy()
    q = frame.BHCinceqv5.to_numpy(dtype=int)
    owner = frame.x_tenure.eq('owner').to_numpy()
    val = frame.value.to_numpy()
    fitted = frame.estimated.to_numpy()
    assert np.isclose(np.average(q[owner]==5,weights=(w*val)[owner]),.3551497100256599)
    rows, metrics, validation, intervals, fill, cash_check, transfer = [], [], [], [], [], [], []
    for scenario, pool, common in [('main',donors,False),('2020 only',donors[donors.yr.eq(2020)],False),
                ('strict owner timing',donors[donors.strict_timing.eq(True)],False),
                ('common regional-index factors',donors,True)]:
        pool = pool.reset_index(drop=True)
        M,tier,direct = matches(frame,pool,cuts,common)
        masks = [('widest',tier>0)]
        if scenario == 'main':
            masks += [('form 1.10',tier==1),('form 1.20',(tier>0)&(tier<=2))]
            # A common yield is estimated on other private tenancies only.
            train = frame.split.lt(8).to_numpy()
            yield_paid = np.average(frame.rent[train],weights=w[train])/np.average(val[train],weights=w[train])
            for sample,valid in [('holdout',frame.split.ge(8)),('all market renters',frame.rent.gt(0))]:
                hold = valid.to_numpy() & (tier>0)
                paid = frame.rent.to_numpy()[hold]
                ask = direct[hold]*frame.pipr_interview[hold].to_numpy()/frame.pipr[hold].to_numpy()
                wh = w[hold]
                for label,amount in [('paid',paid),('direct',ask),('common yield',val[hold]*yield_paid)]:
                    shares,_,ratio,_ = stats(amount,wh,q[hold])
                    validation.append(dict(sample=sample,rule=label,n=hold.sum(),available=valid.sum(),
                        predicted_over_paid=np.average(amount,weights=wh)/np.average(paid,weights=wh),
                        mean_absolute_error=np.average(abs(amount-paid),weights=wh),
                        q5_share_pct=shares[-1],q1_share_pct=shares[0],mean_ratio_q5_q1=ratio,
                        log_rmse=np.sqrt(np.average(np.log(amount/paid)**2,weights=wh))))
                # Sensitivity only: transfer renters' paid-to-predicted ratios by income
                # to owners. The survey does not observe what those owners would pay.
                income_paid = np.bincount(q[hold],weights=wh*paid,minlength=6)
                income_ask = np.bincount(q[hold],weights=wh*ask,minlength=6)
                factor = income_paid[1:]/income_ask[1:]
                mo = owner & (tier>0)
                adjusted = direct[mo]*factor[q[mo]-1]
                adjusted *= (w[mo]@direct[mo])/(w[mo]@adjusted)
                sh,_,ratio,g = stats(adjusted,w[mo],q[mo])
                sv,_,_,_ = stats(val[mo],w[mo],q[mo])
                for i in range(5):
                    transfer.append(dict(sample=sample,quintile=i+1,renter_paid_over_predicted=factor[i],
                        owner_adjusted_share=sh[i],change_vs_common_yield_pp=sh[i]-sv[i],
                        owner_mean_ratio_q5_q1=ratio,owner_gini=g))
            # Only the unsupported owner's rent is filled. Anchor each fallback's level
            # to the matched owner total before combination with the directly assigned rents.
            matched = owner & (tier>0)
            subsidy_check = (tier>0) & (owner | frame.tenant_paid.gt(0).to_numpy())
            paid_july = (frame.tenant_paid*frame.pipr/frame.pipr_interview).to_numpy()
            common_yield = (w[matched]@direct[matched])/(w[matched]@val[matched])
            for label,amount in [('direct',direct),('common yield',val*common_yield)]:
                x = np.where(owner,amount,paid_july)[subsidy_check]
                shares,_,ratio,g = stats(x,w[subsidy_check],q[subsidy_check])
                cash_check.append(dict(rule=label,n=subsidy_check.sum(),q5_share_pct=shares[-1],
                                       q1_share_pct=shares[0],mean_ratio_q5_q1=ratio,gini=g))
            for label,fallback in [('common yield',val),('survey fitted',fitted)]:
                k = (w[matched]@direct[matched])/(w[matched]@fallback[matched])
                whole = np.where(tier[owner]>0,direct[owner],k*fallback[owner])
                shares,_,ratio,g = stats(whole,w[owner],q[owner])
                fill.append(dict(uncovered_rule=label,n=owner.sum(),unsupported=(owner & (tier==0)).sum(),
                                 q5_share_pct=shares[-1],mean_ratio_q5_q1=ratio,gini=g))
        for support, eligible in masks:
            own = eligible & owner
            scale = np.average(direct[own],weights=w[own])/np.average(val[own],weights=w[own])
            for scope, base in [('owners',owner),('all tenures',np.ones(len(q),bool))]:
                selected = eligible & base
                money = w[base]*fitted[base] if scope=='owners' else None
                for label, x in [('common yield',np.where(owner,val*scale,direct)),('direct',direct),
                                 ('survey fitted',fitted),('survey traits',frame.traits.to_numpy())]:
                    if scope=='all tenures' and label.startswith('survey'):
                        continue
                    xx, ww, qq = x[selected],w[selected],q[selected]
                    shares,means,ratio,g = stats(xx,ww,qq)
                    metrics.append(dict(scenario=scenario,support=support,scope=scope,rule=label,
                        n=sum(selected),population=ww.sum(),coverage=ww.sum()/w[base].sum(),
                        money_coverage=(w[selected]@fitted[selected])/money.sum() if money is not None else np.nan,
                        mean_ratio_q5_q1=ratio,gini=g))
                    for i in range(1,6):
                        group = base & (q==i)
                        kept = selected & (q==i)
                        rows.append(dict(scenario=scenario,support=support,scope=scope,rule=label,quintile=i,
                            n=kept.sum(),population=w[kept].sum(),coverage=w[kept].sum()/w[group].sum(),
                            money_coverage=(w[kept]@fitted[kept])/(w[group]@fitted[group]) if money is not None else np.nan,
                            share_pct=shares[i-1],mean_annual=means[i-1]))
            if scenario=='main' and support=='widest':
                # Compress shared-donor links by authority, then reweight authorities and survey households.
                # Support, historical indices, match choices and income cutoffs stay fixed.
                district = pd.factorize(pool.lad)[0]
                cluster = csr_matrix((np.ones(len(pool)),(np.arange(len(pool)),district)))
                counts = (M[eligible]@cluster).tocsr()
                sums = (M[eligible]@cluster.multiply(pool.rent.to_numpy()[:,None])).tocsr()
                oe,qe,we,ve = owner[eligible], q[eligible], w[eligible], val[eligible]
                p = frame.pipr.to_numpy()[eligible]
                rng = np.random.default_rng(82231)
                draws = {'owners':[],'all tenures':[]}
                for _ in range(20):
                    z = rng.exponential(size=(counts.shape[1],25))
                    asks = p[:,None]*(sums@z)/(counts@z)
                    rep = we[:,None]*rng.exponential(size=(len(we),25))
                    for j in range(25):
                        ww,aa = rep[:,j],asks[:,j]
                        k = (ww[oe]@aa[oe])/(ww[oe]@ve[oe])
                        bb = np.where(oe,ve*k,aa)
                        for scope, flag in [('owners',oe),('all tenures',np.ones(len(oe),bool))]:
                            sa,_,ra,ga=stats(aa[flag],ww[flag],qe[flag])
                            sb,_,rb,gb=stats(bb[flag],ww[flag],qe[flag])
                            draws[scope].append(np.r_[sa-sb,ra-rb,ga-gb])
                for scope, tab in draws.items():
                    for label,lo,hi in zip(['Q1','Q2','Q3','Q4','Q5','mean_ratio','gini'],*np.quantile(tab,[.025,.975],axis=0)):
                        intervals.append(dict(scope=scope,stat=label,change_lo=lo,change_hi=hi))
        print(scenario,len(pool),int((tier>0).sum()),flush=True)
    for name,data in [('groups',rows),('summary',metrics),('holdout',validation),('intervals',intervals),
                      ('unmatched',fill),('tenant_payments',cash_check),('renter_bias_transfer',transfer)]:
        pd.DataFrame(data).to_csv(OUT/(PREFIX+name+'.csv'),index=False)


if __name__ == '__main__':
    main()
