# Adapter gb_zoopla_lr (std/SPEC.md sections 2 and 9): Zoopla rental listings x HM Land Registry sales x EPC traits,
# England and Wales, same home (UPRN). Writes D:/Housing Analysis/STD_20261114/records/gb_zoopla_lr.parquet,
# gb_zoopla_lr_meta.json and std/adapters/gb_zoopla_lr_REPORT.md.
#
# Rent records (side rent, concept asking): base.parquet rental listings with a UPRN, first record per UPRN x listing
#   (as the existing pair builds), annual rent = initial weekly ask x 52 as built (annual_rent). Validity screens taken
#   from the existing builds: annual rent GBP 2,000-500,000; EPC floor area 15-1,000 m2 (records failing it have no
#   usable EPC link). Traits: rental-listing bedrooms, bathrooms, receptions, property type; EPC floor area, habitable
#   rooms, SAP, age band, built form, floor level. flag_nonstandard_let from rent_text_flags.parquet (sharers, students,
#   short let, company let, bills included). Geography from base (postcode, sector, district, area, LSOA21, LAD23) and
#   the ONS LAD23 -> region lookup (Wales for W LADs).
# Price records (side price, concept transaction): ppd_address_transactions.parquet (the Land Registry file referenced in
#   iv_config.py), category A, price GBP 20,000-10,000,000. object_id = direct UPRN, else the UPRN of the address key
#   when the key maps to exactly one UPRN (keys mapping to several UPRNs are dropped and counted). All such sales are
#   kept, so the engine can form the pair sale and both the previous- and next-sale instruments itself. Traits only
#   where the sale is deed-linked to a Zoopla sale listing (base.parquet market sale, same UPRN, tx_date and tx_price;
#   first listing by date): these are the records the area ladder can quality-adjust. Geography from the PPD postcode
#   (sector, district, area) and housing_postcode_geography.parquet (LAD23, LSOA21).
# Run from the project root: py std/adapters/gb_zoopla_lr.py
from __future__ import annotations
import json, sys, time, datetime
from pathlib import Path
import duckdb, numpy as np, pandas as pd
H = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(H / 'std'))
from common import validate_records, load_config, file_sha256, cpi_deflate, cpi_table, RECORDS_DIR, SCHEMA

ADAPTER_VERSION = '1.0 (2026-11-14)'
SLUG = 'gb_zoopla_lr'
D = Path('D:/Housing Analysis/HOUSING_YIELDS_20261104/data')
BASE = D / 'base.parquet'
FLAGS = D / 'rent_text_flags.parquet'
PPD = Path('D:/Housing Analysis/LISTING_TRANSACTION_MECHANISMS_20261031/linkage/ppd_address_transactions.parquet')
PCGEO = Path('D:/Housing Data/gb_cdrc_household_churn/derived/housing_postcode_geography.parquet')
RGN = H / 'external/ons/lad23_rgn23_lookup.csv'
NS_FLAGS = ['sharers', 'students', 'short_let', 'company_let', 'bills_inc']
T0 = time.time()


def log(*a):
    print(f'[{time.time() - T0:6.0f}s]', *a, flush=True)


FLOOR_NUM = """case when floor_level in ('Ground','ground floor','0','00') then 0
     when floor_level in ('Basement','-1') then -1
     when regexp_matches(floor_level, '^[0-9]{1,2}$') then cast(floor_level as integer)
     when regexp_matches(floor_level, '^[0-9]{1,2}(st|nd|rd|th)$') then cast(regexp_extract(floor_level, '^([0-9]{1,2})', 1) as integer)
     when floor_level = '21st or above' then 21 else null end"""
FLOOR_G = """case when floor_level in ('Ground','ground floor','0','00') then 'ground' when floor_level in ('Basement','-1') then 'basement'
     when floor_level is null or floor_level in ('NODATA!','NO DATA!','') then null else 'upper' end"""


def build() -> Path:
    cfg = load_config(SLUG)
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    out = RECORDS_DIR / f'{SLUG}.parquet'
    c = duckdb.connect()
    c.sql("set enable_progress_bar=false; set threads=8; set memory_limit='20GB'; set preserve_insertion_order=false")
    c.sql(f"create table rgn as select LAD23CD lad, RGN23NM region from read_csv_auto('{RGN.as_posix()}')")
    drops = {}

    # ---------------- rent records ----------------
    c.sql(f"""create table R0 as select * from '{BASE.as_posix()}' where market = 'rent'""")
    drops['rent: base rental rows'] = c.sql('select count(*) from R0').fetchone()[0]
    drops['rent: dropped, no UPRN'] = c.sql('select count(*) from R0 where uprn is null').fetchone()[0]
    c.sql("create table R1 as select * from R0 where uprn is not null qualify row_number() over (partition by uprn, listing_id order by d, source_chunk, source_record_number) = 1")
    n1 = c.sql('select count(*) from R1').fetchone()[0]
    drops['rent: dropped, repeat record of the same UPRN x listing'] = drops['rent: base rental rows'] - drops['rent: dropped, no UPRN'] - n1
    drops['rent: dropped, annual rent outside 2,000-500,000'] = c.sql('select count(*) from R1 where not coalesce(annual_rent between 2000 and 500000, false)').fetchone()[0]
    drops['rent: dropped, EPC floor area missing or outside 15-1,000 (rent in range)'] = c.sql(
        'select count(*) from R1 where coalesce(annual_rent between 2000 and 500000, false) and not coalesce(fa between 15 and 1000, false)').fetchone()[0]
    drops['rent: dropped, no date'] = c.sql('select count(*) from R1 where d is null and coalesce(annual_rent between 2000 and 500000, false) and coalesce(fa between 15 and 1000, false)').fetchone()[0]
    c.sql(f"""create table FL as select source_chunk||':'||source_record_number fid,
        bool_or({' or '.join(f'coalesce({k}, false)' for k in NS_FLAGS)}) ns, bool_or(coalesce(new_build, false)) nb, count(*) n
        from '{FLAGS.as_posix()}' group by 1""")
    c.sql(f"""create table RENT as select
        '{SLUG}' dataset, 'r:' || r.source_chunk || ':' || r.source_record_number obs_id, cast(r.uprn as varchar) object_id,
        'unit' object_level, 'rent' side, 'asking' concept, cast(r.d as date) as "date",
        cast(year(r.d) as varchar) || 'Q' || cast(quarter(r.d) as varchar) period,
        cast(r.annual_rent as double) value_nominal, cast(null as double) deposit_nominal, cast(null as double) value_real, 'GBP' currency,
        r.ptype as "type", cast(r.fa as double) floor_area_m2, cast(r.bedrooms as double) bedrooms, cast(r.epc_rooms as double) rooms,
        cast(null as double) built_year, cast({FLOOR_NUM.replace('floor_level', 'r.floor_level')} as double) floor_level,
        fl.nb new_build, false flag_regulated, false flag_social, fl.ns flag_nonstandard_let, false flag_renewal,
        r.pc geo_postcode, r.lsoa21cd geo_lsoa21, r.sector geo_sector, r.district geo_district, r.lad23cd geo_lad, r.area geo_area,
        coalesce(g.region, case when r.lad23cd like 'W%' then 'Wales' end) geo_region, 'EW' geo_national,
        cast(null as varchar) band_B1, cast(null as varchar) band_B2, cast(null as varchar) band_B3, cast(null as varchar) band_B4,
        cast(null as varchar) band_B5, r.sector as "cluster", 1.0 as "weight", cast(null as varchar) as "wave",
        cast(r.bathrooms as double) trait_bathrooms, cast(r.receptions as double) trait_receptions, cast(r.sap as double) trait_sap,
        r.ageband trait_ageband, r.built_form trait_built_form, r.property_type trait_property_type,
        {FLOOR_G.replace('floor_level', 'r.floor_level')} trait_floor_g, cast(null as varchar) trait_lr_tenure,
        r.listing_id x_listing_id, cast(null as varchar) x_tid, cast(null as varchar) x_link
      from R1 r left join FL fl on fl.fid = r.source_chunk || ':' || r.source_record_number left join rgn g on g.lad = r.lad23cd
      where r.annual_rent between 2000 and 500000 and r.fa between 15 and 1000 and r.d is not null""")
    nr = c.sql('select count(*), count(flag_nonstandard_let), sum(flag_nonstandard_let::int) from RENT').fetchone()
    log('rent records', nr)
    c.sql('drop table R0')

    # ---------------- price records ----------------
    c.sql(f"""create table A as select tid, price, cast(d as date) d, postcode, ptype ppd_ptype, newbuild, tenure,
              try_cast(direct_uprn as bigint) duprn, address_key, cat from '{PPD.as_posix()}'""")
    drops['price: PPD rows'] = c.sql('select count(*) from A').fetchone()[0]
    drops['price: dropped, category B'] = c.sql("select count(*) from A where cat <> 'A'").fetchone()[0]
    drops['price: dropped, category A but price outside 20,000-10,000,000'] = c.sql("select count(*) from A where cat = 'A' and not coalesce(price between 20000 and 10000000, false)").fetchone()[0]
    c.sql("delete from A where cat <> 'A' or not coalesce(price between 20000 and 10000000, false)")
    c.sql("create table K as select address_key, min(duprn) uprn, count(distinct duprn) nu from A where duprn is not null and address_key is not null group by 1")
    c.sql("""create table A2 as select a.*, coalesce(a.duprn, case when k.nu = 1 then k.uprn end) uprn,
             case when a.duprn is not null then 'direct' when k.nu = 1 then 'address_key' end link
             from A a left join K k on k.address_key = a.address_key""")
    drops['price: dropped, no UPRN (no direct UPRN and address key unmatched)'] = c.sql("select count(*) from A2 where uprn is null and not coalesce(address_key in (select address_key from K where nu > 1), false)").fetchone()[0]
    drops['price: dropped, address key maps to several UPRNs'] = c.sql("select count(*) from A2 where uprn is null and coalesce(address_key in (select address_key from K where nu > 1), false)").fetchone()[0]
    c.sql('delete from A2 where uprn is null'); c.sql('drop table A')
    # traits from the deed-linked Zoopla sale listing (first listing by date per transaction)
    c.sql(f"""create table SL as select uprn, tx_date, tx_price, ptype, property_type, bedrooms, bathrooms, receptions, fa, epc_rooms, sap, ageband,
              built_form, floor_level from '{BASE.as_posix()}' where market = 'sale' and uprn is not null and tx_price is not null and tx_date is not null
              qualify row_number() over (partition by uprn, tx_date, tx_price order by d, source_chunk, source_record_number) = 1""")
    c.sql(f"create table PG as select postcode pc, lad23cd, lsoa21cd from '{PCGEO.as_posix()}' qualify row_number() over (partition by postcode order by lad23cd) = 1")
    c.sql(f"""create table PRICE as select
        '{SLUG}' dataset, 'p:' || a.tid obs_id, cast(a.uprn as varchar) object_id, 'unit' object_level, 'price' side, 'transaction' concept,
        a.d as "date", cast(year(a.d) as varchar) || 'Q' || cast(quarter(a.d) as varchar) period,
        cast(a.price as double) value_nominal, cast(null as double) deposit_nominal, cast(null as double) value_real, 'GBP' currency,
        coalesce(s.ptype, case when a.ppd_ptype = 'F' then 'flat' when a.ppd_ptype in ('D','S','T') then 'house' else 'other' end) as "type",
        case when s.fa between 15 and 1000 then cast(s.fa as double) end floor_area_m2, cast(s.bedrooms as double) bedrooms,
        cast(s.epc_rooms as double) rooms, cast(null as double) built_year, cast({FLOOR_NUM.replace('floor_level', 's.floor_level')} as double) floor_level,
        a.newbuild = 'Y' new_build, false flag_regulated, false flag_social, cast(null as boolean) flag_nonstandard_let, false flag_renewal,
        replace(a.postcode, ' ', '') geo_postcode, pg.lsoa21cd geo_lsoa21,
        case when a.postcode like '% %' then split_part(a.postcode, ' ', 1) || ' ' || substr(split_part(a.postcode, ' ', 2), 1, 1) end geo_sector,
        case when a.postcode like '% %' then split_part(a.postcode, ' ', 1) end geo_district,
        nullif(regexp_extract(a.postcode, '^([A-Z]+)', 1), '') geo_area, pg.lad23cd geo_lad,
        coalesce(g.region, case when pg.lad23cd like 'W%' then 'Wales' end) geo_region, 'EW' geo_national,
        cast(null as varchar) band_B1, cast(null as varchar) band_B2, cast(null as varchar) band_B3, cast(null as varchar) band_B4,
        cast(null as varchar) band_B5,
        case when a.postcode like '% %' then split_part(a.postcode, ' ', 1) || ' ' || substr(split_part(a.postcode, ' ', 2), 1, 1) end as "cluster",
        1.0 as "weight", cast(null as varchar) as "wave",
        cast(s.bathrooms as double) trait_bathrooms, cast(s.receptions as double) trait_receptions, cast(s.sap as double) trait_sap,
        s.ageband trait_ageband, s.built_form trait_built_form, s.property_type trait_property_type,
        {FLOOR_G.replace('floor_level', 's.floor_level')} trait_floor_g, a.tenure trait_lr_tenure,
        cast(null as varchar) x_listing_id, a.tid x_tid, a.link x_link
      from A2 a left join SL s on s.uprn = a.uprn and s.tx_date = a.d and s.tx_price = a.price
      left join PG pg on pg.pc = replace(a.postcode, ' ', '') left join rgn g on g.lad = pg.lad23cd""")
    np_ = c.sql("select count(*), count(floor_area_m2), sum((x_link='direct')::int) from PRICE").fetchone()
    log('price records', np_)
    c.sql('drop table A2'); c.sql('drop table SL')

    cols = list(SCHEMA) + ['geo_postcode', 'geo_lsoa21', 'geo_sector', 'geo_district', 'geo_lad', 'geo_area', 'geo_region', 'geo_national',
                           'trait_bathrooms', 'trait_receptions', 'trait_sap', 'trait_ageband', 'trait_built_form', 'trait_property_type',
                           'trait_floor_g', 'trait_lr_tenure', 'x_listing_id', 'x_tid', 'x_link']
    cols = list(dict.fromkeys(cols))
    sel = ', '.join(f'"{k}"' for k in cols)
    # ---------------- real values: national CPI (std/cpi/GBR.csv), quarterly where available, else annual ----------------
    qq, ann = cpi_table('GBR')
    if qq is not None:
        c.register('CPIQ', qq.rename('cpi').reset_index().rename(columns={'index': 'period'}).astype({'period': str}))
        c.register('CPIA', ann.rename('cpia').reset_index().rename(columns={'index': 'yr', 'year': 'yr'}))
        for t in ['RENT', 'PRICE']:
            c.sql(f"""update {t} set value_real = value_nominal / coalesce(
                      (select cpi from CPIQ where CPIQ.period = {t}.period),
                      (select cpia from CPIA where CPIA.yr = cast(substr({t}.period, 1, 4) as integer))) * 100""")
        log('value_real set', c.sql("select count(value_real), count(*) from PRICE").fetchone())
    # ---------------- validate: full-table checks in duckdb, pandas validator on all rent rows and a price sample ----------------
    dup = c.sql("select count(*) - count(distinct obs_id) from (select obs_id from RENT union all select obs_id from PRICE)").fetchone()[0]
    assert dup == 0, f'duplicate obs_id {dup}'
    full = c.sql("""select sum((value_nominal is null or value_nominal <= 0)::int) badv, sum((period is null)::int) badp,
                    sum(("type" not in ('house','flat','other') or "type" is null)::int) badt, sum((obs_id is null)::int) badid from PRICE""").fetchone()
    assert sum(x or 0 for x in full) == 0, f'price full-table checks failed {full}'
    rep = validate_records(c.sql(f'select {sel} from RENT').df(), cfg)
    warns = list(rep['warnings'])
    r = validate_records(c.sql(f'select {sel} from PRICE using sample 2000000 rows (reservoir, 7)').df(), cfg)
    warns += ['price (2M-row sample): ' + w for w in r['warnings']]
    log('validated')
    c.sql(f"copy (select {sel} from RENT union all select {sel} from PRICE) to '{out.as_posix()}' (format parquet, compression zstd, row_group_size 500000)")
    log('written', out)

    # ---------------- meta and report ----------------
    sh = file_sha256(out)
    src = {}
    for p in [BASE, FLAGS, PPD, PCGEO, RGN]:
        src[str(p)] = dict(bytes=p.stat().st_size, sha256=file_sha256(p), mtime=datetime.datetime.fromtimestamp(p.stat().st_mtime).isoformat())
    _, cpi_note = cpi_deflate(pd.Series([1.0]), pd.Series([2020]), 'GBR')
    counts = c.sql(f"select side, concept, \"type\", count(*) n from '{out.as_posix()}' group by all order by all").df()
    byyear = c.sql(f"select side, substr(period, 1, 4) yr, count(*) n from '{out.as_posix()}' group by all order by all").df()
    traits_price = c.sql(f"select count(*) from '{out.as_posix()}' where side = 'price' and floor_area_m2 is not null and bedrooms is not null").fetchone()[0]
    # same-object availability (descriptive)
    c.sql(f"create table RR as select object_id, \"date\", value_nominal, \"type\", geo_sector, period, flag_nonstandard_let from '{out.as_posix()}' where side = 'rent'")
    c.sql(f"create table PP as select object_id, \"date\", value_nominal from '{out.as_posix()}' where side = 'price' and object_id in (select object_id from RR)")
    avail = c.sql("""select (select count(distinct object_id) from RR) obj_rent,
        (select count(distinct object_id) from PP) obj_rent_and_price,
        (select count(*) from (select r.object_id from RR r join PP p on p.object_id = r.object_id and abs(datediff('day', r.date, p.date)) <= 365 group by r.object_id, r.date)) rent_records_with_sale_365,
        (select count(*) from (select object_id from RR group by 1 having count(*) >= 2)) obj_2plus_lets,
        (select count(*) from (select object_id from PP group by 1 having count(*) >= 2)) obj_2plus_sales""").df().iloc[0].to_dict()
    # descriptive OLS slope within sector x quarter: nearest sale within 365 days, houses, no controls (sanity only)
    sp = c.sql("""select r.object_id, ln(r.value_nominal) lr, ln(p.value_nominal) lp, r.geo_sector || '|' || r.period g from RR r join PP p
                  on p.object_id = r.object_id and abs(datediff('day', r.date, p.date)) <= 365 where r.type = 'house'
                  qualify row_number() over (partition by r.object_id, r.date order by abs(datediff('day', r.date, p.date))) = 1""").df()
    gi = pd.factorize(sp.g)[0]; ng = gi.max() + 1
    dm = lambda v: v - (np.bincount(gi, v, ng) / np.bincount(gi, None, ng))[gi]
    ols = float((dm(sp.lr.values) * dm(sp.lp.values)).sum() / (dm(sp.lp.values) ** 2).sum())
    meta = dict(slug=SLUG, adapter_version=ADAPTER_VERSION, built=datetime.datetime.now().isoformat(timespec='seconds'), records=str(out),
                records_sha256=sh, n_rows=int(counts.n.sum()), counts=counts.to_dict('records'), dropped=drops, sources=src,
                cpi=cpi_note, validation_warnings=warns, same_object=avail, descriptive_ols_house_sector_quarter_C0=ols)
    (RECORDS_DIR / f'{SLUG}_meta.json').write_text(json.dumps(meta, indent=1, default=str), encoding='utf-8')
    L = [f'# Adapter report: {SLUG}', '', f'Adapter version {ADAPTER_VERSION}; built {meta["built"]}. Records: `{out}` (sha256 {sh}), {meta["n_rows"]:,} rows.', '',
         '## Sources', '']
    for p, v in src.items(): L.append(f'- `{p}`: {v["bytes"]:,} bytes, sha256 {v["sha256"]}')
    L += ['', '## Rows by side, concept and type', '', '| side | concept | type | n |', '|---|---|---|---|']
    L += [f'| {r.side} | {r.concept} | {r.type} | {r.n:,} |' for r in counts.itertuples()]
    L += ['', '## Rows by side and year', '', '| side | year | n |', '|---|---|---|']
    L += [f'| {r.side} | {r.yr} | {r.n:,} |' for r in byyear.itertuples()]
    L += ['', '## Dropped rows by reason', '', '| reason | n |', '|---|---|']
    L += [f'| {k} | {v:,} |' for k, v in drops.items()]
    L += ['', '## Same-object availability (descriptive)', '']
    L += [f'- {k}: {int(v):,}' for k, v in avail.items()]
    L += [f'- price records with floor area and bedrooms (deed-linked sale listings, usable for the area ladder): {traits_price:,}',
          '- Instruments available: price by another sale of the same UPRN (1995-2026, previous and next), rent by another letting of the same UPRN; split halves by UPRN for the area ladder.',
          '', '## Sanity check (not a result)', '',
          f'Descriptive OLS of ln rent on ln price, houses, nearest sale within 365 days, within sector x letting quarter, no controls: {ols:.3f} (N {len(sp):,}).',
          '', '## Notes', '', f'- CPI: {cpi_note}.', '- ' + cfg['notes'],
          '- Floor level: the old pair builds coded the raw value "NO DATA!" as an upper floor; here it is missing (trait_floor_g null).',
          '- Validation warnings: ' + '; '.join(warns)]
    (H / 'std' / 'adapters' / f'{SLUG}_REPORT.md').write_text('\n'.join(L) + '\n', encoding='utf-8')
    log('meta and report written')
    return out


if __name__ == '__main__':
    build()
