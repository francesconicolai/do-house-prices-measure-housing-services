# EPC improvement potential and fabric condition for every certificate of a UPRN that appears in data/base.parquet.
# Sources: the England and Wales domestic EPC full load in $HPM_RAW/gb_epc_bulk/certificates-2012..2026.csv
# (new register, own UPRN) and, for earlier lodgements, the UCL linked file (tranall_link_26122024.csv) with UPRNs from the
# UBDC LMK lookup (as in HEDONIC_AMENITY_DYNAMICS_20261029/link_uk.py). The register's bulk files do not include the
# recommendation-level indicative costs, so needed works are measured by what the assessor's recommended measures would
# achieve: potential minus current SAP points, and the share of modelled heating, hot-water and lighting costs that the
# measures would save; plus element ratings (walls, roof, windows, main heating, heating controls, hot water) rated
# Poor or Very Poor, the multiple-glazing share, the low-energy-lighting share and open fireplaces.
# Output: data/epc_condition.parquet (one row per UPRN x lodgement date).
import duckdb, time
from pathlib import Path
T = time.time(); H = Path(__file__).parent; D = Path('D:/Housing Analysis/HOUSING_YIELDS_20261104/data')
import os
NEW = os.path.join(os.environ.get('HPM_EPC_BULK', os.path.join(os.environ.get('HPM_RAW', 'D:/Housing Data'), 'gb_epc_bulk')), 'certificates-*.csv').replace('\\', '/')
UCL = 'D:/Housing Data/gb_ucl_house_price_per_sqm/raw/extracted/tranall_link_26122024.csv'
LEG = 'D:/Housing Data/gb_ubdc_uprn_lookups/derived/legacy_epc_certificates.parquet'
c = duckdb.connect(); c.sql("set enable_progress_bar=false; set threads=8; set memory_limit='30GB'; set preserve_insertion_order=false")
c.sql(f"create table U as select distinct uprn from '{D}/base.parquet' where uprn is not null")
print('UPRNs', c.sql('select count(*) from U').fetchone()[0], flush=True)
def sel(pfx):
    f = (lambda k: k) if pfx == 'new' else (lambda k: k.upper())
    poor = ' + '.join(f"(coalesce({f(k)},'') in ('Poor','Very Poor'))::int" for k in
                      ['walls_energy_eff', 'roof_energy_eff', 'windows_energy_eff', 'mainheat_energy_eff', 'mainheatc_energy_eff', 'hot_water_energy_eff'])
    num = lambda k: f"try_cast({f(k)} as double)"
    return f"""try_cast({f('lodgement_date')} as date) cd, {num('current_energy_efficiency')} sap, {num('potential_energy_efficiency')} sap_pot,
      {num('heating_cost_current')} + {num('hot_water_cost_current')} + {num('lighting_cost_current')} cost_cur,
      {num('heating_cost_potential')} + {num('hot_water_cost_potential')} + {num('lighting_cost_potential')} cost_pot,
      {poor} n_poor, (coalesce({f('windows_energy_eff')},'') in ('Poor','Very Poor'))::int poor_windows,
      (coalesce({f('walls_energy_eff')},'') in ('Poor','Very Poor'))::int poor_walls, (coalesce({f('roof_energy_eff')},'') in ('Poor','Very Poor'))::int poor_roof,
      (coalesce({f('mainheat_energy_eff')},'') in ('Poor','Very Poor') or coalesce({f('mainheatc_energy_eff')},'') in ('Poor','Very Poor'))::int poor_heating,
      {num('multi_glaze_proportion')} glaze, {num('low_energy_lighting')} lel, {num('number_open_fireplaces')} fireplaces,
      {f('transaction_type')} transaction_type, {num('total_floor_area')} efa"""
c.sql(f"""create table N as select try_cast(uprn as bigint) uprn, {sel('new')}, 1 src
  from read_csv('{NEW}', all_varchar=true, union_by_name=true, parallel=true) where try_cast(uprn as bigint) in (select uprn from U)""")
print('new-register certificates', c.sql('select count(*) from N').fetchone()[0], f'{time.time() - T:.0f}s', flush=True)
c.sql(f"create table LK as select lmk_key, try_cast(coalesce(lookup_uprn, native_uprn) as bigint) uprn from '{LEG}' where coalesce(lookup_uprn, native_uprn) is not null")
c.sql(f"""create table L as select lk.uprn, x.* exclude (lmk), 2 src from (
    select distinct LMK_KEY lmk, {sel('legacy')} from read_csv('{UCL}', all_varchar=true, parallel=true) where LMK_KEY is not null) x
  join LK lk on lk.lmk_key = x.lmk where lk.uprn in (select uprn from U)""")
print('legacy certificates', c.sql('select count(*) from L').fetchone()[0], f'{time.time() - T:.0f}s', flush=True)
c.sql(f"""copy (select * exclude (src) from (select * from N union all by name select * from L) where cd is not null and sap between 1 and 120
   qualify row_number() over (partition by uprn, cd order by src)=1) to '{D}/epc_condition.parquet' (format parquet, compression zstd)""")
print(c.sql(f"""select count(*) n, count(distinct uprn) uprns, min(cd), max(cd), avg(sap_pot - sap) sap_gap, avg(1 - cost_pot / nullif(cost_cur, 0)) save_share,
   avg(n_poor) n_poor, avg(poor_windows) poor_windows from '{D}/epc_condition.parquet'""").df().round(3).T.to_string())
print(f'done in {time.time() - T:.0f}s')
