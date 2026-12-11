"""Poterba–Sinai Table 1 housing-income sensitivity, 2004 SCF, tax year 2003.

The archived Federal Reserve public SCF is linked to Kevin Moore's public
TAXSIM input supplement. NBER's executable receives data only on local stdin.
Only aggregate tables are written. See SOURCES.md for the archived inputs.
"""
from __future__ import annotations

import argparse
import io
import subprocess
import tempfile
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
SCF = Path('D:/Housing Data/us_fed_scf_historical_20261115/raw/2004/scf2004s.zip')
TOOLS = Path(tempfile.gettempdir()) / 'owning_taxsim_20261115'
PUBLISHED = np.array([
    [655, 718, 1849, 2992, 6417, 1271],
    [650, 922, 1870, 3881, 9529, 2054],
    [561, 1253, 2000, 3885, 11163, 2420],
    [418, 1812, 2083, 4206, 9976, 1299],
    [511, 1146, 1935, 3861, 10293, 1879],
])
AGE = ['25-34','35-49','50-64','65+','all']
INCOME = ['<40k','40-75k','75-125k','125-250k','250k+','all']


def load_scf(path: Path) -> pd.DataFrame:
    columns = ['Y1','YY1','X14','X501','X701','X716','X7133','X7134','X5729','X42001','X5823',
               'X805','X905','X1005','X816','X916','X1016']
    with zipfile.ZipFile(path) as archive:
        member = next(n for n in archive.namelist() if n.lower().endswith('.dta'))
        data = pd.read_stata(io.BytesIO(archive.read(member)), columns=columns, convert_categoricals=False)
    data.columns = data.columns.str.lower()
    data['value'] = data.x716.astype(float)
    partial = data.x701.eq(-7) & data.x7133.eq(1)
    data.loc[partial, 'value'] *= data.loc[partial, 'x7134'].clip(0, 10_000) / 10_000
    balance = data[['x805','x905','x1005']].clip(lower=0).astype(float).sum(axis=1)
    sample = data.x501.eq(3) & data.x14.ge(25) & data.value.gt(0) & (balance <= 1.5*data.value)
    data = data.loc[sample].rename(columns={'x14':'age','x5729':'income','x42001':'w','x5823':'charity'}).copy()
    data['w'] /= 5
    data['charity'] = data.charity.clip(lower=0)
    balance = data[['x805','x905','x1005']].clip(lower=0).to_numpy(float)
    rates = data[['x816','x916','x1016']].clip(lower=0).to_numpy(float) / 10_000
    data['mortgage_interest_proxy'] = (balance*rates).sum(axis=1)
    data['implicate'] = (data.y1 % 10).astype(int)
    data['age_bin'] = pd.cut(data.age, [24,34,49,64,np.inf], labels=AGE[:-1]).astype(str)
    data['income_bin'] = pd.cut(data.income, [-np.inf,40_000,75_000,125_000,250_000,np.inf],
                                labels=INCOME[:-1], right=False).astype(str)
    return data.set_index('y1', verify_integrity=True).sort_index()


def load_units(path: Path, owners: pd.DataFrame) -> tuple[pd.DataFrame,pd.Series]:
    source = pd.read_stata(path, convert_categoricals=False).drop(columns=['rep','y1','x42001','idtl'])
    reference_id = source.taxsimid.astype(np.int64)
    source['y1'] = reference_id // 100
    source['taxunit'] = reference_id % 100
    source = source[source.y1.isin(owners.index) & source.taxunit.le(2)].copy()
    assert source.taxsimid.is_unique and source.year.eq(2003).all()
    # Only the principal survey family is assigned housing income. If it is split
    # across two tax returns, allocate by the mapping's property tax, then to the
    # first return when that amount is zero on both.
    pt = source.proptax.clip(lower=0)
    denom = pt.groupby(source.y1).transform('sum')
    first = source.taxunit.eq(source.groupby('y1').taxunit.transform('min'))
    share = pt.div(denom.where(denom>0)).fillna(first.astype(float))
    assert np.allclose(share.groupby(source.y1).sum(),1)
    return source.reset_index(drop=True),share.reset_index(drop=True)


def tax(exe: Path, cases: pd.DataFrame) -> pd.DataFrame:
    base = cases.drop(columns=['y1','taxunit']).astype(float).fillna(0)
    base['taxsimid'] = np.arange(1,len(base)+1)
    base['idtl'] = 0
    base.loc[base.index[-1], 'idtl'] = 10
    proc = subprocess.run([str(exe.resolve())], input=base.to_csv(index=False, float_format='%.4f'),
                          cwd=str(exe.parent), capture_output=True, encoding='ascii', check=True, timeout=120)
    if not proc.stdout.startswith('taxsimid,'):
        raise RuntimeError(f'TAXSIM returned no CSV (exit {proc.returncode})')
    out = pd.read_csv(io.StringIO(proc.stdout))
    assert len(out)==len(cases) and np.array_equal(out.taxsimid.to_numpy(),base.taxsimid.to_numpy())
    return out


def rent_fixed_gross(owners: pd.DataFrame, beta: float, tail_beta: float | None = None) -> np.ndarray:
    value = owners.value.to_numpy()
    shape = np.power(value/200_000,beta)
    if tail_beta is not None:
        ix = np.argsort(value)
        w = owners.w.to_numpy()[ix]
        pivot = value[ix][np.searchsorted(np.cumsum(w),.90*w.sum())]
        # Let rent become more value-sensitive above the SCF's value p90.
        shape *= np.power(np.maximum(value/pivot, 1),tail_beta-beta)
    gross = shape * (.06 * np.average(owners.value,weights=owners.w) / np.average(shape,weights=owners.w))
    assert np.isclose(np.average(gross,weights=owners.w), .06*np.average(owners.value,weights=owners.w))
    return gross


def simulate(exe: Path, owners: pd.DataFrame, units: pd.DataFrame, share: pd.Series, beta_values: dict[str,float]):
    baseline = tax(exe, units)
    owners['baseline_income_tax'] = pd.Series(baseline.fiitax.values,index=units.y1).groupby(level=0).sum()
    results = {}
    for beta_tag, beta in beta_values.items():
        gross = rent_fixed_gross(owners, beta,tail_beta=1. if beta_tag=='ahs_tail_unit' else None)
        for cost_tag in ['share_of_value','share_of_rent','share_of_value_floor']:
            if beta_tag=='proportional' and cost_tag!='share_of_value':
                continue
            cost = (.025/.06)*gross if cost_tag=='share_of_rent' else .025*owners.value.to_numpy()
            raw_net = gross-cost
            net = np.maximum(raw_net,0) if cost_tag=='share_of_value_floor' else raw_net
            definitions = ['add_net_rent']
            if beta_tag in ('proportional','ahs_1997_2009','ahs_tail_unit'):
                definitions.append('landlord_deductions')
            for definition in definitions:
                cases = units.copy()
                extra = cases.y1.map(pd.Series(net,index=owners.index))*share
                if definition == 'landlord_deductions':
                    # Move estimated primary-home MRI and property taxes out of Schedule
                    # A into rental expenses. Cap interest by eligible noncharitable
                    # deductions in Moore's current-law input. Other items stay put.
                    deductible_max = (cases.mortgage-cases.y1.map(owners.charity)*share).clip(lower=0)
                    interest = np.minimum(deductible_max,cases.y1.map(owners.mortgage_interest_proxy)*share)
                    property_tax = cases.proptax.clip(lower=0)
                    cases['mortgage'] -= interest
                    cases['proptax'] -= property_tax
                    extra = extra-interest-property_tax
                cases['otherprop'] = cases.otherprop.fillna(0)+extra
                fitted = tax(exe,cases)
                change = pd.Series(fitted.fiitax.values-baseline.fiitax.values,index=cases.y1).groupby(level=0).sum()
                label = f'{beta_tag}__{cost_tag}__{definition}'
                results[label] = owners.assign(gross=gross,expense=cost,taxable_net=net,unfloored=raw_net,
                                               tax_change=change).copy()
    return results


def summarize(results, beta_values):
    out=[]
    for label, frame in results.items():
        beta_tag, costs, definition = label.split('__')
        base = results[f'proportional__share_of_value__{definition}'].tax_change
        frame = frame.assign(diff_to_proportional=frame.tax_change-base)
        total_revenue = np.dot(frame.tax_change,frame.w)
        for ai, age in enumerate(AGE):
            for ii, income in enumerate(INCOME):
                d = frame if age=='all' else frame[frame.age_bin==age]
                if income!='all':
                    d = d[d.income_bin==income]
                w = d.w.to_numpy()
                if not len(w):
                    continue
                means = {c:float(np.average(d[c],weights=w)) for c in
                         ['value','gross','expense','taxable_net','tax_change','diff_to_proportional']}
                out.append(dict(spec=label, rate_schedule=beta_tag, beta=beta_values[beta_tag],
                                costs=costs, definition=definition,age=age,income=income,
                                families=d.yy1.nunique(),implicate_rows=len(d),weighted_households=w.sum(),
                                share_negative_net=np.average(d.unfloored.lt(0),weights=w),
                                share_incremental_tax=np.dot(d.tax_change,w)/total_revenue,
                                total_incremental_tax=np.dot(d.tax_change,w),
                                original_poterba_sinai=PUBLISHED[ai,ii], **means))
    return pd.DataFrame(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scf',type=Path,default=SCF)
    parser.add_argument('--taxsim',type=Path,default=TOOLS/'taxsim35.exe')
    parser.add_argument('--tax-units',type=Path,default=TOOLS/'txpydata04.dta')
    args=parser.parse_args()
    ahs = pd.read_csv(HERE/'ahs_era_schedule.csv').query(
        "start==1997 and end==2009 and max_gap==4 and sample=='one unit' and scale=='national' and method=='iv'")
    beta_values = dict(proportional=1.0, ahs_1997_2009=float(ahs.beta.item()), low_408=.408, high_750=.75,
                       ahs_tail_unit=float(ahs.beta.item()))
    owners = load_scf(args.scf)
    units,share = load_units(args.tax_units,owners)
    owners = owners.loc[owners.index.isin(units.y1)].copy()
    print('Owner families:',owners.yy1.nunique(),'implicate rows:',len(owners),
          'matched primary-unit returns:',len(units), flush=True)
    results = simulate(args.taxsim,owners,units,share,beta_values)
    summaries = summarize(results,beta_values)
    summaries.to_csv(HERE/'scf2004_tax_sensitivity.csv',index=False)
    print(summaries.query("age=='all' and income in ['all','250k+','<40k']")[[
        'spec','income','tax_change','diff_to_proportional','share_incremental_tax']].to_string(index=False))


if __name__=='__main__':
    main()
