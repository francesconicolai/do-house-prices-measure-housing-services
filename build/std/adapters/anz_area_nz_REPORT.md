# Adapter report: anz_area_nz

Adapter version 1.0 (2026-11-14); built 2026-11-14 23:58. Script `std/adapters/anz_area_nz.py`; config `std/configs/anz_area_nz.json`. Records `D:/Housing Analysis/STD_20261114/records/anz_area_nz.parquet` (1,340,854 rows) in the std/AREA_FORMAT.md layout (SPEC 11). Rents: MBIE bond cells by SA2 x quarter x dwelling type x bedrooms 1993Q1-2026Q3 (geometric mean = exp of mean ln rent, so value_log is a mean of logs), aggregated to TA, Auckland local board, region and nation on the 2026 concordance (source mbie_bonds_sa2_aggregated). Prices: HUD/MBIE 3-month median residential sale price at TA, local board, region and nation, windows ending in quarter-end months (non-overlapping).

Licences: bond data CC BY 3.0 NZ (credit MBIE); Stats NZ geography CC BY 4.0; HUD workbook Crown copyright (terms to confirm before publication).

## Sources and hashes

- `D:\Housing Data\worldwide_rent_price_20261113\raw\RP182\detailed-quarterly-tenancy-93-to-19.zip_a965979e` (13,862,548 bytes) sha256 `0b4b04acf8efa37dd0252484eae5e897474985cb10216bd78d94f921bebe34e5`
- `D:\Housing Data\worldwide_rent_price_20261113\raw\RP182\detailed-quarterly-tenancy-q1-2020q3-november-2026.csv_d8ca8e6e` (12,792,479 bytes) sha256 `5ccb0ec5f632e980c11942c36889889e4ae0213fe8fe0a8b7c6ed75e18cd32f7`
- `D:\Housing Data\worldwide_rent_price_20261113\raw\RP182\Property-and-Sales-data-download-July-2026.xlsx_3ae82753` (27,663,803 bytes) sha256 `a50367b990e0c2e89048398750b4d7c272ce4f3c03abc65a2831cadb8c0ebf1b`
- `D:\Housing Data\nz_statsnz_geog\sa2_2026_to_ta.csv` (213,708 bytes) sha256 `33b406fab91367a626131c548bf3d745725aa19c771b31e947f0c8edd618b47e`
- `D:\Housing Data\nz_statsnz_geog\sa2_2018_names.csv` (75,955 bytes) sha256 `76f52cfde673d67af096d6df2dc93bf22e61aec1c93dbc6f1ec0576481e325d1`

## Rows by side x concept x source x level (period range)

| side | concept | source | level | rows | areas | first | last |
|---|---|---|---|---:|---:|---|---|
| price | transaction | hud_sales_3m | auckland_local_board | 2,793 | 20 | 1980Q3 | 2026Q2 |
| price | transaction | hud_sales_3m | national | 186 | 1 | 1980Q1 | 2026Q2 |
| price | transaction | hud_sales_3m | region | 2,941 | 16 | 1980Q1 | 2026Q2 |
| price | transaction | hud_sales_3m | ta | 8,775 | 64 | 1980Q1 | 2026Q2 |
| rent | contract_new | mbie_bonds_sa2 | sa2 | 1,158,712 | 2,054 | 1993Q1 | 2026Q3 |
| rent | contract_new | mbie_bonds_sa2_aggregated | auckland_local_board | 38,563 | 21 | 1993Q1 | 2026Q3 |
| rent | contract_new | mbie_bonds_sa2_aggregated | national | 3,745 | 1 | 1993Q1 | 2026Q3 |
| rent | contract_new | mbie_bonds_sa2_aggregated | region | 35,250 | 16 | 1993Q1 | 2026Q3 |
| rent | contract_new | mbie_bonds_sa2_aggregated | ta | 89,889 | 66 | 1993Q1 | 2026Q3 |

## Segments

price:all (14,695), rent:all (220,929), rent:all_b1 (47,409), rent:all_b2 (112,149), rent:all_b3 (158,659), rent:all_b4 (37,371), rent:all_b5p (5,600), rent:all_bunk (25,525), rent:apartment (20,153), rent:apartment_b1 (8,945), rent:apartment_b2 (11,790), rent:apartment_b3 (4,050), rent:apartment_b4 (577), rent:apartment_b5p (604), rent:apartment_bunk (2,348), rent:boarding (2,652), rent:boarding_b1 (2,439), rent:boarding_b5p (5), rent:boarding_bunk (253), rent:flat (84,949), rent:flat_b1 (24,319), rent:flat_b2 (56,082), rent:flat_b3 (5,396), rent:flat_b4 (1,210), rent:flat_b5p (970), rent:flat_bunk (969), rent:house (208,044), rent:house_b1 (6,850), rent:house_b2 (47,574), rent:house_b3 (150,368), rent:house_b4 (34,724), rent:house_b5p (4,689), rent:house_bunk (19,694), rent:room (9,391), rent:room_b1 (8,976), rent:room_b2 (5), rent:room_bunk (491)

## SPEC 11 roles (x_row_role, x_main)

| side | x_row_role | x_main | flag_mixed_segment | rows |
|---|---|---|---|---:|
| price | main | True | False | 14,695 |
| rent | main | True | False | 13,887 |
| rent | mixed_segment | False | True | 145,323 |
| rent | other | False | False | 207,042 |
| rent | other | False | True | 959,907 |

period_block values: ['all', 'mbie_bonds_1993_2019', 'mbie_bonds_2020on']; x_lag_quarters: [1]; rows with time halves (tlag_A/tlag_B): 0.

## Cells (area x period) by level with both sides

| level | rent area-periods | price area-periods | both (any segment) | both, same segment |
|---|---:|---:|---:|---:|
| auckland_local_board | 2,701 | 2,793 | 2,331 | 2,331 |
| national | 135 | 186 | 134 | 134 |
| region | 2,160 | 2,941 | 2,142 | 2,142 |
| sa2 | 207,042 | 0 | 0 | 0 |
| ta | 8,891 | 8,775 | 6,723 | 6,723 |

Bands: {'field_map': {'sa2': 'geo_sa2', 'auckland_local_board': 'geo_auckland_local_board', 'ta': 'geo_ta', 'region': 'geo_region', 'national': 'geo_national'}, 'B1': 'no admin level supplies a code', 'B2': "filled from ['sa2', 'auckland_local_board']; 0.320 of rows have a code", 'B3': 'no admin level supplies a code', 'B4': "filled from ['sa2', 'auckland_local_board', 'ta', 'region']; 0.980 of rows have a code", 'B5': "filled from ['sa2', 'auckland_local_board', 'ta', 'region', 'national']; 1.000 of rows have a code"}

## Dropped rows by reason

- rent: exact duplicate cell rows (SPEC 10.7): 0
- rent: location not an SA2 (NULL, -99 = unallocated/total): 7,772
- rent: no geometric mean (suppressed cell) or no bonds: 99
- rent: cells combined after recoding 5, 6, 7 ... bedrooms to 5+ (rows in, rows out): 131 -> 57
- price: 3-month windows not ending in a quarter-end month, or no median (dropped to avoid overlap): 42,098
- price: area not matched to std/geo ([]): 0
- exact duplicate rows (SPEC 10.7): 0

SA2 codes 2,054; share of SA2 rent rows mapped to a TA 0.9799 (537 SA2-2018 codes bridged by name). Window-label check {'median_abs_gap_as_end': 0.0, 'as_start': 104.0, 'shift_months': 0}.

## Instruments

- Split halves (rent side only): half_A/half_B on aggregated rent rows from random halves of SA2s (sub-area halves, allowed by SPEC 11.2; half_method names them; half_n_A/B = bonds). Prices: no halves. Other-period lags: 1 quarter is the shortest non-overlapping lag (x_lag_quarters 1); PROTOCOL_V2 used t-4.

## Sanity slope (descriptive, not a result)

TA x quarter 2000Q1-2026Q2, OLS, weights 1. Main pair (segment-matched): all-dwelling rents (segment all) x all-dwelling prices. The house_b3 row is a flagged mixed-segment pair (3-bedroom house rents on all-dwelling prices; the PROTOCOL_V2 C1 row).

| pairing | comparison | N area-periods | areas | FE cells | OLS ln rent on ln price | reverse OLS | product |
|---|---|---:|---:|---:|---:|---:|---:|
| segment-matched all x all | within region x period x segment | 4,957 | 59 | 1,099 | 0.525 | 1.549 | 0.813 |
| segment-matched all x all | period x segment effects only | 5,524 | 64 | 106 | 0.535 | 1.572 | 0.842 |
| rent house_b3 x price all (mixed segment) | within region x period x segment | 4,905 | 59 | 1,094 | 0.549 | 1.433 | 0.786 |
| rent house_b3 x price all (mixed segment) | period x segment effects only | 5,466 | 64 | 106 | 0.549 | 1.482 | 0.813 |

Top rows of `results/ledger/anz_area_nz.csv` (PROTOCOL_V2, t-4 instruments):

| level | comparison | controls | noise correction | beta_f | beta_r | product | N |
|---|---|---|---|---:|---:|---:|---:|
| 5 city | TAs within region x quarter | C0 | both-way IV | 0.540 | 1.600 | 0.863 | 4,692 |
| 5 city | TAs within region x quarter | C0 | none | 0.524 | 1.546 | 0.810 | 4,692 |
| 5 city | TAs nationally, quarter effects only | C0 | both-way IV | 0.550 | 1.597 | 0.879 | 5,255 |
| 5 city | TAs nationally, quarter effects only | C0 | none | 0.538 | 1.558 | 0.839 | 5,255 |
| 4 neighbourhood | local boards within Auckland x quarter | C0 | both-way IV | 0.378 | 1.740 | 0.658 | 1,982 |
| 4 neighbourhood | local boards within Auckland x quarter | C0 | none | 0.368 | 1.688 | 0.622 | 1,982 |
| 5 city | TAs within region x quarter | C0 | both-way IV | 0.581 | 1.404 | 0.816 | 4,690 |
| 5 city | TAs within region x quarter | C0 | none | 0.564 | 1.377 | 0.777 | 4,690 |
| 5 city | TAs nationally, quarter effects only | C0 | both-way IV | 0.582 | 1.448 | 0.842 | 5,250 |
| 5 city | TAs nationally, quarter effects only | C0 | none | 0.569 | 1.425 | 0.811 | 5,250 |

## Problems

- The price side is all residential dwellings at TA level and above: every type- or size-specific rent row is a mixed-segment row; only the all-dwelling pair is main.
- TAs (median about 37,000) sit between B1 and B2 (std/geo: B2); SA2s are below B1 with no prices. No B1 comparison exists.
- Bond counts randomly rounded to base 3; cells under 5 suppressed; 2020+ figures provisional. Per SPEC 11.20 the 2020 bond-system change starts a new rent period block (mbie_bonds_1993_2019, mbie_bonds_2020on); prices have one block (all).
- No CPI file std/cpi/NZL.csv (value_real null).

## Deviations from std/AREA_FORMAT.md

- SA2 rent rows carry the bond files' SA2 2018/2019 codes (not current boundaries); they are kept with x_main False and role other; comparisons use the aggregated rows built on the 2026 concordance.
- Extra x_ columns kept (x_segment_label, x_statistic_detail, x_n_detail, x_subperiod, x_derived, x_flag_small_cell, x_median_rent_annual, x_log_sd, x_n_sa2, x_nonstandard, x_lower_quartile, x_upper_quartile, x_area_name, x_source_file, x_half_A_bonds, x_half_B_bonds).

## Open decisions

- Whether mixed-segment pairs (type-specific rents on all-dwelling prices) can carry any NZ headline, given that the price side has no type split.
- Decided (SPEC 11.20): new rent period block from 2020Q1. Decided: mixed-segment pairs stay flagged, never main.
