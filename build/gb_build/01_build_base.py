import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
"""Listing base table (cleaned copy of build_base.py).

Paper: Section 3 (Data). One row per Zoopla listing record in England and Wales (rent and sale markets), with the
dwelling identity (UPRN) from the frozen listing linkage, EPC traits from the certificate nearest in time, geography
(local authority, LSOA) and, for sale listings uniquely linked to a deed, the Land Registry price. The linkage is strict
by design: 74 percent of house and 15 percent of flat rental listing records carry a UPRN.

Inputs:  LINK/listings/market_records.parquet, LINK/linkage/full_v1/listing_linkage.parquet,
         LINK/linkage/full_v1/unique_listing_deed_links.parquet,
         RAW/gb_ubdc_uprn_lookups/derived/{native,legacy}_epc_certificates.parquet,
         RAW/gb_cdrc_household_churn/derived/housing_postcode_geography.parquet
Outputs: BUILT/base.parquet, BUILT/base_coverage.csv (work database BUILT/work.duckdb)
Run:     py replication/code/01_build/01_build_base.py --rebuild   (about an hour)
"""
from config import BUILT, LINK, RAW
from buildutil import require_rebuild, log, connect

require_rebuild('01_build_base.py')
EPC = RAW / 'gb_ubdc_uprn_lookups' / 'derived'
GEO = RAW / 'gb_cdrc_household_churn' / 'derived' / 'housing_postcode_geography.parquet'
BUILT.mkdir(exist_ok=True)
c = connect(BUILT / 'work.duckdb', threads=6, memory='24GB', preserve_order=False)

log('listings + identity')
c.sql(f"""create or replace table listings as
select m.source_chunk, m.source_record_number, m.listing_id, m.property_id, m.market,
       m.property_type, case when m.property_type in ('Flat','Maisonette','Studio','Penthouse') then 'flat'
                             when m.property_type ilike '%house%' or m.property_type ilike '%bungalow%'
                               or m.property_type in ('Cottage','Villa') then 'house' else 'other' end ptype,
       m.bedrooms, m.bathrooms, m.receptions,
       replace(m.postcode,' ','') pc, m.outcode district, m.outcode || ' ' || left(m.incode,1) sector,
       m.postal_area area, m.ttwa11nm ttwa,
       cast(coalesce(m.entry_ts, m.first_marketed_ts) as date) d,
       cast(date_trunc('quarter', coalesce(m.entry_ts, m.first_marketed_ts)) as date) q,
       coalesce(m.initial_ask, m.current_ask) ask0, m.current_ask ask_last, m.history_price_count n_price,
       datediff('day', cast(m.first_marketed_ts as date), cast(m.last_marketed_ts as date)) tom_days,
       l.zid, l.linkage_status,
       case when l.resolved_identity like 'UPRN:%' then try_cast(split_part(l.resolved_identity,':',2) as bigint) end uprn,
       l.resolved_identity
from '{LINK}/listings/market_records.parquet' m
join '{LINK}/linkage/full_v1/listing_linkage.parquet' l using (source_chunk, source_record_number)
where m.market in ('rent','sale') and m.postcode_syntax_valid and not coalesce(m.listing_id_conflict,false)""")
log(c.sql('select count(*) from listings').fetchone())

log('EPC certificates by UPRN')
c.sql(f"""create or replace table epc as
select try_cast(uprn as bigint) uprn, cert_date, fa, rooms, sap, ageband, built_form, floor_level, epctype
from '{EPC}/native_epc_certificates.parquet' where fa between 10 and 1000
union all
select try_cast(coalesce(lookup_uprn,native_uprn) as bigint), cert_date, fa, rooms, sap, ageband, built_form, floor_level, epctype
from '{EPC}/legacy_epc_certificates.parquet' where fa between 10 and 1000""")
c.sql("""create or replace table epc_u as select uprn, min(fa) fa_min, max(fa) fa_max, count(*) n_cert
         from epc where uprn is not null group by 1""")

log('nearest certificate per listing')
c.sql("""create or replace table lep as
select l.source_chunk, l.source_record_number, e.fa, e.rooms epc_rooms, e.sap, e.ageband, e.built_form,
       e.floor_level, e.epctype, e.cert_date, abs(datediff('day', e.cert_date, l.d)) cert_gap_days
from listings l join epc e on e.uprn = l.uprn
qualify row_number() over (partition by l.source_chunk, l.source_record_number
                           order by abs(datediff('day', e.cert_date, l.d)), e.cert_date desc) = 1""")

log('Land Registry price for uniquely linked sale listings')
c.sql(f"""create or replace table deeds as
select zid, any_value(transaction_price) tx_price, any_value(completion_date) tx_date, count(*) n
from '{LINK}/linkage/full_v1/unique_listing_deed_links.parquet'
where linkage_status = 'unique_address_identity_and_deed' and eligible_365 group by 1 having count(*)=1""")

log('assemble')
c.sql(f"""create or replace table base as
select l.*, g.lad23cd, g.lsoa21cd, e.fa, e.epc_rooms, e.sap, e.ageband, e.built_form, e.floor_level,
       e.epctype, e.cert_gap_days, u.fa_max/u.fa_min fa_spread, u.n_cert,
       d.tx_price, d.tx_date,
       case when l.market='rent' then l.ask0*52 end annual_rent,
       row_number() over (partition by l.property_id, l.market order by l.d, l.source_record_number) = 1 first_in_market
from listings l
join '{GEO}' g on g.postcode = l.pc
left join lep e using (source_chunk, source_record_number)
left join epc_u u on u.uprn = l.uprn
left join deeds d on d.zid = l.zid""")
c.sql(f"copy base to '{BUILT}/base.parquet' (format parquet, compression zstd)")
summ = c.sql("""select market, ptype, count(*) n, count(uprn) with_uprn, count(fa) with_fa, count(tx_price) with_tx,
                       sum(first_in_market::int) first_n, min(d) dmin, max(d) dmax from base group by all order by all""").df()
print(summ.to_string())
summ.to_csv(BUILT / 'base_coverage.csv', index=False)
log('done')
