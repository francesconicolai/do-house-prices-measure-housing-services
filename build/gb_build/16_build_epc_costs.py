# Build per-certificate priced works from the EPC bulk download (Research_Agenda item 1; wiki Open_Questions/Unrecorded_Condition).
# Input: D:/Housing Data/gb_epc_recommendations/raw/domestic-csv.zip (see SOURCE.md there). Years 2011-2026 (costs exist from 2011).
# Each member is extracted on its own into a new work folder (name checked), aggregated with duckdb, then deleted.
# Output (D:/Housing Analysis/HOUSING_YIELDS_20261104/data/):
#   epc_rec_costs.parquet: certificate_number, n_rec, cost_total (sum of midpoints of indicative_cost, GBP), cost_ex_renew
#     (excluding solar PV, solar water heating and wind turbines), cost_fabric (insulation, glazing, draught proofing),
#     cost_heating (boilers, heating, controls, cylinders, heat pumps), cost_lighting, n_costed.
#   epc_cert_keys.parquet: certificate_number, uprn, lodgement_date, inspection_date, tenure, transaction_type,
#     total_floor_area, current_energy_efficiency, potential_energy_efficiency, property_type, built_form, postcode.
import zipfile, os, re, sys, duckdb, time
from pathlib import Path
Z = Path('D:/Housing Data/gb_epc_recommendations/raw/domestic-csv.zip')
W = Path('D:/Housing Data/gb_epc_recommendations/work'); W.mkdir(exist_ok=True)
OUT = Path('D:/Housing Analysis/HOUSING_YIELDS_20261104/data')
c = duckdb.connect(str(W / 'build.duckdb')); c.sql("set threads=8; set memory_limit='24GB'; set preserve_insertion_order=false")
z = zipfile.ZipFile(Z)
names = {i.filename for i in z.infolist()}
assert all(re.fullmatch(r'(certificates|recommendations)-\d{4}\.csv', n) for n in names), names
import codecs
def extract(member):
    # transcode to UTF-8 on the way out: the files mix cp1252 bytes (pound sign) with UTF-8
    t = W / member; dec = codecs.getincrementaldecoder('cp1252')(errors='replace')
    with z.open(member) as src, open(t, 'w', encoding='utf-8', newline='') as dst:
        while True:
            b = src.read(1 << 24)
            if not b: dst.write(dec.decode(b'', final=True)); break
            dst.write(dec.decode(b))
    return t
c.sql("""create or replace table REC (certificate_number varchar, n_rec bigint, n_costed bigint, cost_total double,
  cost_ex_renew double, cost_fabric double, cost_heating double, cost_lighting double, yr int)""")
c.sql("""create or replace table CERT (certificate_number varchar, uprn varchar, lodgement_date varchar, inspection_date varchar,
  tenure varchar, transaction_type varchar, total_floor_area varchar, current_energy_efficiency varchar,
  potential_energy_efficiency varchar, property_type varchar, built_form varchar, postcode varchar, yr int)""")
for y in range(2011, 2027):
    t0 = time.time()
    f = extract(f'recommendations-{y}.csv')
    c.sql(f"""insert into REC with r as (
        select certificate_number, lower(improvement_summary_text) s,
          list_avg(list_transform(regexp_extract_all(replace(coalesce(indicative_cost,''), ',', ''), '[0-9]+'), x -> cast(x as double))) m
        from read_csv('{f.as_posix()}', header=true, all_varchar=true, ignore_errors=true, parallel=true))
      select certificate_number, count(*), count(m), sum(m),
        sum(case when s like '%solar%' or s like '%photovoltaic%' or s like '%wind turbine%' then 0 else m end),
        sum(case when s like '%insulation%' or s like '%glazing%' or s like '%draught%' then m else 0 end),
        sum(case when s like '%boiler%' or s like '%heating%' or s like '%heat pump%' or s like '%controls%' or s like '%cylinder%' or s like '%storage heater%' then m else 0 end),
        sum(case when s like '%lighting%' then m else 0 end), {y}
      from r group by certificate_number""")
    os.remove(f)
    g = extract(f'certificates-{y}.csv')
    c.sql(f"""insert into CERT select certificate_number, uprn, lodgement_date, inspection_date, tenure, transaction_type,
        total_floor_area, current_energy_efficiency, potential_energy_efficiency, property_type, built_form, postcode, {y}
      from read_csv('{g.as_posix()}', header=true, all_varchar=true, ignore_errors=true, parallel=true)""")
    os.remove(g)
    n1 = c.sql(f'select count(*) from REC where yr={y}').fetchone()[0]; n2 = c.sql(f'select count(*) from CERT where yr={y}').fetchone()[0]
    print(y, 'certs with recs', n1, 'certificates', n2, f'{time.time()-t0:.0f}s', flush=True)
c.sql(f"copy (select * exclude (yr) from REC) to '{(OUT / 'epc_rec_costs.parquet').as_posix()}' (format parquet)")
c.sql(f"""copy (select certificate_number, try_cast(uprn as bigint) uprn, try_cast(lodgement_date as date) lodgement_date,
   try_cast(inspection_date as date) inspection_date, tenure, transaction_type, try_cast(total_floor_area as double) total_floor_area,
   try_cast(current_energy_efficiency as int) current_energy_efficiency, try_cast(potential_energy_efficiency as int) potential_energy_efficiency,
   property_type, built_form, postcode from CERT) to '{(OUT / 'epc_cert_keys.parquet').as_posix()}' (format parquet)""")
print(c.sql("select count(*) n, avg(cost_total) mean_total, median(cost_total) med_total, avg(n_costed*1.0/n_rec) costed_share from REC").df())
