# Adapter report: no_ssb (area records, adapter 1.1 (2026-11-15))

Statistics Norway (SSB) StatBank extracts: rental market survey 09897 (hedonic predicted rent of a standard flat by 16 price zones x 25 rooms-size cells, 2012-2025) and 09895 (average monthly rent and annual rent per m2 by 9 zones x rooms, 2012-2025); freeholder price per m2 and number of sales by municipality, county and type, 06035 (2002-2024, closed) and the new series 14545 (annual 2025) and 14310 (quarterly 2025Q1-2026Q3). Record format: scratch AREA_FORMAT (2026-11-14). Description only, not a result.

## Sources (sha256)

| file | bytes | sha256 |
|---|---|---|
| nordic_stats\raw\no\09897.csv.gz | 31457 | a17ab0523bcd7750ee8ab051dfa15a183ea5a175149b38bbc3c394b5d6a5b80e |
| nordic_stats\raw\no\09895.csv.gz | 7503 | 930cdd9b566a9621a375260cf8e1101d1eff6956965c4d405bbe31555405e0a8 |
| nordic_stats\raw\no\06035.csv.gz | 570620 | d564e4f9b5cebda1ca4d1690fd47c534e7adf3877e4ea903b800a1b20117a642 |
| nordic_stats\raw\no\14545.csv.gz | 19145 | f6967c0388098be146496b15e3e58246faf25525c1971a13b55666541195113e |
| nordic_stats\raw\no\14310.csv.gz | 104370 | 72a449bf342a3a1336de554875f6a13453f0ff3c5ce115e73665e147557909ee |
| C:\Users\A2110141\Dropbox\Work\Research\Projects\Owning_Is_Not_Renting\std\geo\no_ssb_units.parquet | 36012 | 2a788916070f2baf02ef4d0b4ffa5fbd45d71e9250629d2a301c4c4b2634aa1a |


Records: 26,649 rows; records sha256 4768452ca05b9295497b3e4d4ec5253e96221e47fd740c9cc44724ba26899ecd.

## Rows by side, source, level

| side | concept | source | area_level | unit_of_measure | rows | areas | segments | first | last |
|---|---|---|---|---|---|---|---|---|---|
| price | transaction | ssb_06035 | county | per_m2 | 1190 | 33 | 3 | 2002 | 2024 |
| price | transaction | ssb_06035 | municipality | per_m2 | 11483 | 669 | 3 | 2002 | 2024 |
| price | transaction | ssb_06035 | national | per_m2 | 69 | 1 | 3 | 2002 | 2024 |
| price | transaction | ssb_14310 | county | per_m2 | 420 | 15 | 4 | 2025Q1 | 2026Q3 |
| price | transaction | ssb_14310 | municipality | per_m2 | 3764 | 227 | 4 | 2025Q1 | 2026Q3 |
| price | transaction | ssb_14310 | national | per_m2 | 28 | 1 | 4 | 2025Q1 | 2026Q3 |
| price | transaction | ssb_14545 | county | per_m2 | 60 | 15 | 4 | 2025 | 2025 |
| price | transaction | ssb_14545 | municipality | per_m2 | 868 | 278 | 4 | 2025 | 2025 |
| price | transaction | ssb_14545 | national | per_m2 | 4 | 1 | 4 | 2025 | 2025 |
| rent | contract_stock | ssb_09895 | national | per_dwelling | 70 | 1 | 5 | 2012 | 2025 |
| rent | contract_stock | ssb_09895 | national | per_m2 | 70 | 1 | 5 | 2012 | 2025 |
| rent | contract_stock | ssb_09895 | rent_zone_09895 | per_dwelling | 478 | 8 | 5 | 2012 | 2025 |
| rent | contract_stock | ssb_09895 | rent_zone_09895 | per_m2 | 445 | 8 | 5 | 2012 | 2025 |
| rent | contract_stock | ssb_09897 | municipality | per_m2 | 2100 | 11 | 25 | 2012 | 2025 |
| rent | contract_stock | ssb_09897 | price_zone | per_m2 | 5600 | 16 | 25 | 2012 | 2025 |


## Area x period cells by level

| level | rent_area_periods | price_area_periods | both_sides_area_periods | both_sides_segment_cells | areas_both | periods_both |
|---|---|---|---|---|---|---|
| county | 0 | 518 | 0 | 0 | 0 |  |
| municipality | 84 | 7543 | 84 | 0 | 11 | 2012-2025 |
| national | 14 | 31 | 14 | 0 | 1 | 2012-2025 |
| price_zone | 224 | 0 | 0 | 0 | 0 |  |
| rent_zone_09895 | 112 | 0 | 0 | 0 | 0 |  |


Rents and prices never share a level: rents are by rent zone, prices by municipality. The link is x_price_municipality on the rent rows (the city municipality code with a published multi-dwelling price in that year: Oslo 0301; Bergen 1201 to 2019, 4601 from 2020; Trondheim 1601 to 2017, 5001 from 2018; Stavanger 1103; Kristiansand 1001 to 2019, 4204 from 2020; Tromso 1902 to 2019, 5401 2020-2023, 5501 from 2024). Oslo (4 sub-zones), Bergen (2) and Trondheim (2) sub-zones share one city price (x_shares_city_price). Akershus zones and the three settlement-size classes have no price link. In 09895 zone 01 is Oslo and Baerum together, so it has no single municipal price.


Zone-years linked to a city price (2-room 50 m2 flat): 238 (22 zones, 6 cities, 2012-2025).


## Dropped rows by reason

| reason | rows |
|---|---|
| 06035: price cells missing or suppressed | 47117 |
| 14545: price cells missing or suppressed | 374 |
| 14310: price cells missing or suppressed | 3824 |
| price rows with region codes of another length | 0 |
| 09897: missing predicted rents | 0 |
| 09895: missing rent cells | 197 |
| exact duplicates (SPEC 10.7) | 0 |


## Instruments
- Split halves: not possible (published cells only).
- Other-period lags: yes (rents 2012-2025, prices 2002-2026Q3). The rental survey re-interviews tenancies, so rent lags share dwellings.
- No counts for rent cells; price cells carry the number of sales.


## Sanity slope (descriptive OLS, not a result)
ln predicted rent of a 2-room 50 m2 flat (09897) on ln multi-dwelling price per m2 of the linked city (06035 to 2024, 14545 in 2025), year effects only, unweighted, untrimmed.

| comparison | beta_f_ols | beta_r_ols | product | N | periods |
|---|---|---|---|---|---|
| zones (sub-zones share the city price), 2012-2025 | 0.515 | 1.635 | 0.842 | 238 | 2012-2025 |
| cities (log mean of sub-zones), 2012-2025 | 0.545 | 1.67 | 0.911 | 84 | 2012-2025 |
| cities, 2012-2024 (06035 only) | 0.548 | 1.662 | 0.911 | 78 | 2012-2024 |


## SPEC 11 conformance (rebuild 2026-11-14)

Changes: SPEC 11 fields added. 09897 predicted rents converted to per m2 (annual predicted rent / the cell's floor area; exact, since each model cell fixes the floor area; per-flat value kept in x_value_per_dwelling_annual), so rents and prices are both per m2 (11.7). All 25 rooms x size cells of 09897 are kept as segments with x_main True (11.6; the engine uses segment x period effects); each pairs with the multi-dwelling (flat) price per m2 of the city (x_pair_segment multi_dwelling; link via x_price_municipality). 09895 rent per m2 rows are x_main False (role other: alternative measure on 9 zones; zone 01 is Oslo plus Baerum without a single price, so only Bergen, Trondheim and Stavanger link); 09895 per-flat rents are per_dwelling_alt. Prices: period_block ssb06035 / ssb14545 / ssb14310 (11.10, no chaining); annual multi-dwelling rows of 06035 and 14545 are x_main True; detached and row-house prices x_main False (other: no house rents); the 2025 all-type total is mixed_segment; quarterly 14310 rows are quarterly_alt (x_main False, annual is main). No halves, no time halves.

### SPEC 11.13-11.15 (rebuild 2026-11-14)
SPEC 11.15 applied: 09895 average rents per m2 of the linked cities (Bergen, Trondheim, Stavanger zones; 148 rows, 3 zones x rooms 1-5+, 2012-2025) are a separate row: x_row_role other, concept_detail 'SPEC 11.15 separate row: 09895 mean rent, linked cities', x_price_municipality set, x_main False, never pooled with 09897. Unlinked 09895 rows (zone 01 Oslo and Baerum, Akershus, settlement classes, national) stay other. Main rows unchanged. 11.13 and 11.14 do not apply.


Rows by x_row_role x side x x_main:

| x_row_role | side | x_main | rows | areas | first | last |
|---|---|---|---|---|---|---|
| main | price | True | 3530 | 429 | 2002 | 2025 |
| main | rent | True | 2100 | 11 | 2012 | 2025 |
| mixed_segment | price | False | 294 | 294 | 2025 | 2025 |
| other | price | False | 9850 | 704 | 2002 | 2025 |
| other | rent | False | 6115 | 25 | 2012 | 2025 |
| per_dwelling_alt | rent | False | 548 | 9 | 2012 | 2025 |
| quarterly_alt | price | False | 4212 | 243 | 2025Q1 | 2026Q3 |


x_main cells by level (area x period; both sides = any x_main rent and x_main price row in the same area-period):

| level | rent_area_periods | price_area_periods | both_sides_area_periods | both_sides_segment_cells | areas_both | periods_both |
|---|---|---|---|---|---|---|
| county | 0 | 411 | 0 | 0 | 0 |  |
| municipality | 84 | 3095 | 84 | 0 | 11 | 2012-2025 |
| national | 0 | 24 | 0 | 0 | 0 |  |


Period blocks (11.10): ('price', 'ssb06035') 12742, ('price', 'ssb14310') 4212, ('price', 'ssb14545') 932, ('rent', 'all') 8763


Sanity slope on x_main rows only (all 25 09897 cells as segments, per m2 both sides; descriptive OLS, untrimmed):

| comparison | beta_f_ols | beta_r_ols | product | N | periods |
|---|---|---|---|---|---|
| zones x rooms-size cells, segment x period x block effects | 0.545 | 1.674 | 0.913 | 2100 | 2012-2025 |
| cities (log mean over sub-zones), segment x period x block effects | 0.545 | 1.674 | 0.913 | 2100 | 2012-2025 |


## Existing ledger (results/ledger/no_ssb.csv, top rows by reliability)

| level | comparison | controls | noise_correction | period | beta_f | beta_r | product | N | reliability |
|---|---|---|---|---|---|---|---|---|---|
| 5 city | cities, year effects only (national) | C1 | IV other wave | 2014-2024 | 0.8070812156009549 | 1.0996988216436194 | 0.8875462617670701 | 44 | 4 |
| 5 city | cities, year effects only (national) | C1 | IV other wave | 2014-2024 | 0.568028402524646 | 1.6711323499515691 | 0.9492506391502477 | 66 | 4 |
| 5 city | cities, year effects only (national) | C1 | IV other wave | 2014-2024 | 0.7027763868333202 | 1.3767059077537602 | 0.9675164035832738 | 44 | 4 |
| 5 city | cities, year effects only (national) | C1 | none | 2014-2024 | 0.5408500635222614 | 1.675236698618081 | 0.9060518748624128 | 66 | 3 |
| 5 city | cities, year effects only (national) | C1 | none | 2014-2024 | 0.7061411636575005 | 1.242909546970148 | 0.8776695938185171 | 44 | 3 |
| 5 city | cities, year effects only (national) | C1 | none | 2014-2024 | 0.6242153486834507 | 1.16529838028969 | 0.7273971347727892 | 44 | 2 |


The ledger uses cities x year 2014-2024 with own values two years earlier as instruments and p1/p99 trims; the OLS above is untrimmed without instruments.


## Problems
- Only 6 cities link rents to prices (6 clusters); Oslo, Bergen and Trondheim sub-zones share one price, so sub-zone variation is rent-only.
- Price series break in 2025: 14545/14310 replace 06035; levels may differ (e.g. Trondheim multi-dwelling 65,756 NOK in 2024 under 06035 and 59,858 in 2025 under 14545). Separate source tags; not pooled.
- Municipality codes change across the 2017-2024 reforms; codes kept as published with x_name.
- Rents are survey rents of current tenancies (contract_stock), mostly private landlords; no counts per cell.
- value_real null (no std/cpi/NOR.csv).


## Open decisions
- Whether 2025 prices from the new series (14545) may be chained to 06035 for the city panel, or the panel stops in 2024.
- None on the rent cell (all 09897 cells are segments, SPEC 11.6); 09895 linked-city rents are a separate non-main row (SPEC 11.15).
