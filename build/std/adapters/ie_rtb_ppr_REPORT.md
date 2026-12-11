# Adapter report: ie_rtb_ppr

Adapter version 1.0 (2026-11-14); built 2026-11-14 23:57. Script `std/adapters/ie_rtb_ppr.py`; config `std/configs/ie_rtb_ppr.json`. Records `D:/Housing Analysis/STD_20261114/records/ie_rtb_ppr.parquet` (137,291 rows) in the std/AREA_FORMAT.md layout (SPEC 11). Rents: RTB average monthly rent (CSO RIA02 annual rows; RIH02 half-years stored as tlag_A/tlag_B), concept contract_mixed (new lettings and renewal registrations; renewal status unknown). Prices: mean ln price of PSRA Property Price Register records rebuilt from PPR-ALL.csv cleaning and address matching of intl/ireland/ie_build.py), with random address halves in half_A/half_B and Jan-Jun / Jul-Dec means in tlag_A/tlag_B. Licences: CSO/RTB CC BY 4.0; PSRA re-use policy.

## Sources and hashes

- `D:\Housing Data\ie_ppr\raw\cso_pxstat\rents\RIH02.csv` (94,461,807 bytes) sha256 `e098fc53200a832e7ec0f3abef9da1fdf9173022b74fb327c2bd5743fa041c63`
- `D:\Housing Data\ie_ppr\raw\cso_pxstat\rents\RIA02.csv` (46,299,955 bytes) sha256 `2a8a789deda5642c442aed75b3fb77970b4157fa2e859717c18d4dcf3c53658a`
- `D:\Housing Data\ie_ppr\raw\ppr\extracted\PPR-ALL.csv` (111,295,744 bytes) sha256 `769d3c0679ff162a5c499974e3babb2543947704df0d7c4d18c7727903ebd7e6`

## Rows by side x concept x source x level (period range)

| side | concept | source | level | rows | areas | first | last |
|---|---|---|---|---:|---:|---|---|
| price | transaction | ppr_records | county | 1,960 | 26 | 2010 | 2025 |
| price | transaction | ppr_records | dublin_postal_district | 1,427 | 23 | 2010 | 2025 |
| price | transaction | ppr_records | national | 80 | 1 | 2010 | 2025 |
| price | transaction | ppr_records | nuts3_region | 638 | 8 | 2010 | 2025 |
| price | transaction | ppr_records | rtb_fine_location | 19,507 | 375 | 2010 | 2025 |
| rent | contract_mixed | rtb_ria02 | county | 16,187 | 26 | 2008 | 2025 |
| rent | contract_mixed | rtb_ria02 | county_town | 6,001 | 15 | 2008 | 2025 |
| rent | contract_mixed | rtb_ria02 | dublin_postal_district | 7,972 | 21 | 2008 | 2021 |
| rent | contract_mixed | rtb_ria02 | rtb_fine_location | 83,519 | 376 | 2008 | 2025 |

## Segments

price:all (6,782), price:new_apt (1,315), price:new_noapt (4,636), price:sh_apt (4,145), price:sh_noapt (6,734), rent:all (7,422), rent:all_b1 (3,474), rent:all_b1-2 (6,339), rent:all_b1-3 (7,323), rent:all_b2 (5,811), rent:all_b3 (5,857), rent:all_b4p (3,869), rent:apartment (5,739), rent:apartment_b1 (2,976), rent:apartment_b1-2 (5,456), rent:apartment_b1-3 (5,715), rent:apartment_b2 (4,856), rent:apartment_b3 (1,691), rent:apartment_b4p (244), rent:detached (2,877), rent:detached_b1 (79), rent:detached_b1-2 (548), rent:detached_b1-3 (1,629), rent:detached_b2 (472), rent:detached_b3 (1,198), rent:detached_b4p (1,620), rent:otherflat (1,376), rent:otherflat_b1 (1,089), rent:otherflat_b1-2 (1,324), rent:otherflat_b1-3 (1,369), rent:otherflat_b2 (493), rent:otherflat_b3 (55), rent:otherflat_b4p (17), rent:semi (5,104), rent:semi_b1 (129), rent:semi_b1-2 (1,140), rent:semi_b1-3 (4,380), rent:semi_b2 (1,010), rent:semi_b3 (3,898), rent:semi_b4p (2,329), rent:terrace (3,797), rent:terrace_b1 (188), rent:terrace_b1-2 (2,053), rent:terrace_b1-3 (3,569), rent:terrace_b2 (1,913), rent:terrace_b3 (2,564), rent:terrace_b4p (687)

## SPEC 11 roles (x_row_role, x_main)

| side | x_row_role | x_main | flag_mixed_segment | rows |
|---|---|---|---|---:|
| price | main | True | False | 6,782 |
| price | mixed_segment | False | True | 16,830 |
| rent | main | True | False | 7,156 |
| rent | mixed_segment | False | True | 100,522 |
| rent | other | False | False | 266 |
| rent | other | False | True | 5,735 |

period_block values: ['all']; x_lag_quarters: [4]; rows with time halves (tlag_A/tlag_B): 118,216.

## Cells (area x period) by level with both sides

| level | rent area-periods | price area-periods | both (any segment) | both, same segment |
|---|---:|---:|---:|---:|
| county | 468 | 416 | 416 | 416 |
| county_town | 266 | 0 | 0 | 0 |
| dublin_postal_district | 294 | 356 | 252 | 252 |
| national | 0 | 16 | 0 | 0 |
| nuts3_region | 0 | 128 | 0 | 0 |
| rtb_fine_location | 6,394 | 5,866 | 5,550 | 5,550 |

Bands: {'field_map': {'rtb_fine_location': 'geo_rtb_fine_location', 'dublin_postal_district': 'geo_dublin_postal_district', 'county': 'geo_county', 'nuts3_region': 'geo_nuts3_region', 'national': 'geo_national'}, 'B1': "filled from ['rtb_fine_location']; 0.750 of rows have a code", 'B2': "filled from ['rtb_fine_location', 'dublin_postal_district', 'county']; 0.995 of rows have a code", 'B3': 'no admin level supplies a code', 'B4': "filled from ['rtb_fine_location', 'dublin_postal_district', 'county', 'nuts3_region']; 0.999 of rows have a code", 'B5': "filled from ['rtb_fine_location', 'dublin_postal_district', 'county', 'nuts3_region', 'national']; 1.000 of rows have a code"}

## Dropped rows by reason

- rent: suppressed or missing cells (no value): 695,937
- price: exact duplicate PPR rows (SPEC 10.7): 1,088
- price: flagged Not Full Market Price: 41,190
- price: sale year outside 2010-2025 (2026 incomplete) or price missing: 42,587
- price: repeated date-price within county x last address token (multi-unit / pro-rata sales, SPEC 10.16): 37,310
- price: PPR rows read: 813,106
- half-year rows folded into tlag_A/tlag_B of the annual rows (RIH02 rents, half-year price means): 244,598
- half-year rent cells with no annual RIA02 row (lost when folding): 337
- exact duplicate rows (SPEC 10.7): 0

Rent locations 438 by kind {'rtb_fine_location': 376, 'county': 26, 'dublin_postal_district': 21, 'county_town': 15}. Sales records 690,931; share with an RTB fine location 0.602; Dublin routing keys outside D01-D24/D06W kept at county level only: 10. Price segments: all sales and new/second-hand x apartment flag (address words); the register has no floor area, rooms or house type.

## Instruments

- Split halves: prices only (random halves of addresses, half_method). Rents: none; the RIH02 H1/H2 averages are time halves (tlag_A/tlag_B), an other-period lag instrument for a separately labelled row (SPEC 11.2; the wiki once called them split halves, see Document_Consistency). x_lag_quarters 4 for annual rows.

## Sanity slope (descriptive, not a result)

Area x year 2010-2025, OLS, weights 1. Main pair (segment-matched): rents all property types x all bedrooms (segment all) on mean ln price of all sales (segment all). Type-specific rents and price strata have no matching segment on the other side (mixed rows).

| pairing | comparison | N area-periods | areas | FE cells | OLS ln rent on ln price | reverse OLS | product |
|---|---|---:|---:|---:|---:|---:|---:|
| rtb_fine_location: segment-matched all x all | within county x period x segment | 5,545 | 374 | 411 | 0.320 | 1.393 | 0.445 |
| rtb_fine_location: segment-matched all x all | period x segment effects only | 5,550 | 374 | 16 | 0.595 | 1.285 | 0.764 |
| county: segment-matched all x all | within nuts3_region x period x segment | 400 | 25 | 112 | 0.667 | 1.134 | 0.756 |
| county: segment-matched all x all | period x segment effects only | 416 | 26 | 16 | 0.697 | 1.297 | 0.904 |

Top rows of `results/ledger/ie_rtb_ppr.csv` (PROTOCOL_V2: type x bedroom adjusted rents, new/apartment adjusted prices, price split halves, rent H1/H2):

| level | comparison | controls | noise correction | beta_f | beta_r | product | N |
|---|---|---|---|---:|---:|---:|---:|
| 4 neighbourhood | RTB towns and neighbourhoods within county x year | C1 | both-way IV | 0.419 | 1.555 | 0.651 | 1,955 |
| 4 neighbourhood | RTB towns and neighbourhoods within county x year | C1 | none | 0.400 | 1.529 | 0.612 | 1,955 |
| 4 neighbourhood | RTB towns and neighbourhoods within county x year | C1 | both-way IV | 0.442 | 1.635 | 0.722 | 1,955 |
| 4 neighbourhood | RTB towns and neighbourhoods within county x year | C1 | none | 0.429 | 1.612 | 0.692 | 1,955 |
| 4 neighbourhood | RTB towns and neighbourhoods within county x year | C1 | IV other wave | 0.426 | 1.557 | 0.663 | 1,845 |
| 4 neighbourhood | RTB towns and neighbourhoods within county x year | C1 | none | 0.401 | 1.526 | 0.613 | 1,845 |
| 4 neighbourhood | RTB towns and neighbourhoods within county x year | C1 | both-way IV | 0.464 | 1.525 | 0.708 | 1,993 |
| 4 neighbourhood | RTB towns and neighbourhoods within county x year | C1 | none | 0.440 | 1.505 | 0.662 | 1,993 |
| 4 neighbourhood | RTB towns and neighbourhoods, year effects only | C1 | both-way IV | 0.739 | 1.124 | 0.831 | 2,015 |
| 4 neighbourhood | RTB towns and neighbourhoods, year effects only | C1 | none | 0.723 | 1.119 | 0.809 | 2,015 |

## Problems

- No rent counts: n_underlying null and weight 1 on the rent side.
- Rent and price geographies are different unit systems; 40 percent of sales have no fine location (they enter county and higher rows only). County-town and city RTB locations have no std/geo unit (x_main False, role other).
- Price records are not trimmed before aggregation (SPEC 11.18); no price-range filter either, so area means include extreme declared prices; the engine trims.
- 2026 sales are excluded (incomplete year); RTB tables end 2025. RTB Dublin postal district rent cells end in 2021.
- No segment-matched pair finer than all-dwelling exists (rent types x bedrooms vs price new/apartment strata).
- No CPI file std/cpi/IRL.csv (value_real null).

## Deviations from std/AREA_FORMAT.md

- Main rent concept is contract_mixed (renewals cannot be separated); allowed as main by SPEC 11.19 and labelled renewal status unknown in concept_detail.
- flag_rent_cap left null (RPZ designation varies by local electoral area and date).
- Extra x_ columns kept (x_segment_label, x_statistic_detail, x_n_detail, x_subperiod, x_derived, x_flag_small_cell, x_rtb_location, x_table, x_n_half_A, x_n_half_B).

## Open decisions

- Decided (SPEC 11.19): contract_mixed RTB rents may be main, labelled renewal status unknown.
- Whether to attach RPZ status (flag_rent_cap) by local electoral area and date.
- Decided (SPEC 11.18): prices rebuilt from PPR-ALL.csv without pre-trim. Open: whether to add RIQ02 quarterly rents.
