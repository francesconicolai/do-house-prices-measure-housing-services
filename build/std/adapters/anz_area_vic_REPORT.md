# Adapter report: anz_area_vic

Adapter version 1.0 (2026-11-14); built 2026-11-14 23:59. Script `std/adapters/anz_area_vic.py`; config `std/configs/anz_area_vic.json`. Records `D:/Housing Analysis/STD_20261114/records/anz_area_vic.parquet` (48,828 rows) in the std/AREA_FORMAT.md layout (SPEC 11). Rents: DFFH moving annual median rent of new leases, December columns only (calendar years, non-overlapping). Prices: VPSR annual locality medians 2013-2025 (houses, units, vacant land; no counts); derived suburb-group price rows = mean ln locality median (source vpsr_group_mean).

## Sources and hashes

- `D:\Housing Data\au_vic_dffh_20261114\raw\Moving annual median rent by suburb and town - June Quarter 2026.xlsx` (1,177,003 bytes) sha256 `df3e61a0a865e9fff236c9fe58013b4333d268e223b0258c9d7c22710e5bb997`
- `D:\Housing Data\nz_au_more\raw\au_aggregates\vic_Houses-by-suburb-2013-2023.xlsx` (114,856 bytes) sha256 `af6210f55fb3150f311edf28490ad6fb54fa0935bcee3727320e83eb7317d52e`
- `D:\Housing Data\nz_au_more\raw\au_aggregates\vic_houses-by-suburb-2015-2025.xlsx` (137,891 bytes) sha256 `b6220620f5ac4a586625d0d2adfbab4e82925531b34abfbefb67f926986e6249`
- `D:\Housing Data\nz_au_more\raw\au_aggregates\vic_Units-by-suburb-2013-2023.xlsx` (72,470 bytes) sha256 `29ed4a19faeb772961036de6fcddcbea9852bb558a7feb1d25cb06ba5f25ac8a`
- `D:\Housing Data\nz_au_more\raw\au_aggregates\vic_units-by-suburb-2015-2025.xlsx` (83,164 bytes) sha256 `94bfff96f5845d3a811d0ac03fe638dae4c170a347d4b365b3652cc287b576ee`
- `D:\Housing Data\nz_au_more\raw\au_aggregates\vic_Vacant-land-by-suburb-2013-2023.xlsx` (52,853 bytes) sha256 `91cf929e09ea8be814aae51c4f8d3fcc7f5f11c7bb3d07b72f9e90c82fcf5b81`
- `D:\Housing Data\nz_au_more\raw\au_aggregates\vic_land-by-suburb-2015-2025.xlsx` (46,134 bytes) sha256 `0dccc5e1543812d239971ccc4d270a2e9d4ab9f1ae0ca0316e16055987273136`

## Rows by side x concept x source x level (period range)

| side | concept | source | level | rows | areas | first | last |
|---|---|---|---|---:|---:|---|---|
| price | transaction | vpsr_group_mean | suburb_group | 4,153 | 143 | 2013 | 2025 |
| price | transaction | vpsr_locality | locality | 19,073 | 832 | 2013 | 2025 |
| rent | contract_new | dffh_rental_report | suburb_group | 25,602 | 146 | 2000 | 2025 |

## Segments

price:flat (7,815), price:house (12,113), price:land (3,298), rent:all (3,794), rent:flat_b1 (3,483), rent:flat_b2 (3,761), rent:flat_b3 (3,598), rent:house_b2 (3,631), rent:house_b3 (3,715), rent:house_b4 (3,620)

## SPEC 11 roles (x_row_role, x_main)

| side | x_row_role | x_main | flag_mixed_segment | rows |
|---|---|---|---|---:|
| price | mixed_segment | False | True | 23,226 |
| rent | main | True | False | 3,794 |
| rent | mixed_segment | False | True | 21,808 |

period_block values: ['all']; x_lag_quarters: [4]; rows with time halves (tlag_A/tlag_B): 0.

## Cells (area x period) by level with both sides

| level | rent area-periods | price area-periods | both (any segment) | both, same segment |
|---|---:|---:|---:|---:|
| locality | 0 | 10,445 | 0 | 0 |
| suburb_group | 3,794 | 1,859 | 1,859 | 0 |

Bands: {'field_map': {'locality': 'geo_locality', 'suburb_group': 'geo_suburb_group', 'dffh_region': 'geo_dffh_region', 'state': 'geo_state'}, 'B1': "filled from ['suburb_group']; 0.730 of rows have a code", 'B2': "filled from ['suburb_group']; 0.730 of rows have a code", 'B3': 'no admin level supplies a code', 'B4': "filled from ['locality', 'suburb_group', 'state']; 1.000 of rows have a code", 'B5': 'no admin level supplies a code'}

## Dropped rows by reason

- price localities without a SAL code by name (kept, geo_locality = name): 6
- exact duplicate rows (SPEC 10.7): 0

Rent groups 146 (the June 2026 release has 146 groups plus 13 region total rows, skipped); 143 with a name-matched VPSR locality; unmapped ['Ballarat', 'Newtown', 'Yarra Ranges']. Price localities 832, 207 named in a group. Small VPSR cells (fewer than 10 sales) kept with x_flag_small_cell: 1,236.

## Instruments

- Split halves: none (published medians). Other-period lags: the same group in another calendar year (non-overlapping windows, SPEC 11.11).

## Sanity slope (descriptive, not a result)

Suburb groups x year, demeaned as stated, OLS, weights 1. Segment-matched pairs (SPEC 11.4): none at group level, because rents are published by bedroom stratum (flat_b1..house_b4, all) and prices by type only (house, flat, land). The rows below are therefore flagged size-mismatched pairs (rent stratum on type-level price), as in the PROTOCOL_V2 C1 rows.

| pairing | comparison | N area-periods | areas | FE cells | OLS ln rent on ln price | reverse OLS | product |
|---|---|---:|---:|---:|---:|---:|---:|
| rent house_b3 x price house (size-mismatched) | within dffh_region x period x segment | 1,819 | 140 | 169 | 0.416 | 1.689 | 0.702 |
| rent house_b3 x price house (size-mismatched) | period x segment effects only | 1,819 | 140 | 13 | 0.472 | 1.743 | 0.822 |
| rent flat_b2 x price flat (size-mismatched) | within dffh_region x period x segment | 1,832 | 142 | 169 | 0.314 | 1.435 | 0.450 |
| rent flat_b2 x price flat (size-mismatched) | period x segment effects only | 1,832 | 142 | 13 | 0.529 | 1.361 | 0.719 |
| rent all x price house (size-mismatched; type-mismatched) | within dffh_region x period x segment | 1,820 | 140 | 169 | 0.202 | 1.553 | 0.313 |
| rent all x price house (size-mismatched; type-mismatched) | period x segment effects only | 1,820 | 140 | 13 | 0.264 | 2.720 | 0.717 |

Top rows of `results/ledger/anz_area_vic.csv` (PROTOCOL_V2, September 2025 DFFH file, t-1 instruments):

| level | comparison | controls | noise correction | beta_f | beta_r | product | N |
|---|---|---|---|---:|---:|---:|---:|
| 4 neighbourhood | suburb groups within DFFH region x year | C0 | both-way IV | 0.194 | 1.664 | 0.323 | 1,476 |
| 4 neighbourhood | suburb groups within DFFH region x year | C0 | none | 0.192 | 1.583 | 0.304 | 1,476 |
| 4 neighbourhood | suburb groups statewide, year effects only | C0 | both-way IV | 0.250 | 2.904 | 0.725 | 1,476 |
| 4 neighbourhood | suburb groups statewide, year effects only | C0 | none | 0.250 | 2.814 | 0.704 | 1,476 |
| 4 neighbourhood | suburb groups within DFFH region x year | C1 | both-way IV | 0.443 | 1.645 | 0.728 | 1,481 |
| 4 neighbourhood | suburb groups within DFFH region x year | C1 | none | 0.436 | 1.610 | 0.701 | 1,481 |
| 4 neighbourhood | suburb groups statewide, year effects only | C1 | both-way IV | 0.469 | 1.722 | 0.807 | 1,481 |
| 4 neighbourhood | suburb groups statewide, year effects only | C1 | none | 0.466 | 1.711 | 0.797 | 1,481 |
| 4 neighbourhood | suburb groups within DFFH region x year | C2 | both-way IV | 0.459 | 1.627 | 0.746 | 1,484 |
| 4 neighbourhood | suburb groups within DFFH region x year | C2 | none | 0.451 | 1.606 | 0.725 | 1,484 |

Reading (sanity only): the house_b3 x house OLS slope within region should sit near the ledger C1 OLS row (0.44).

## Problems

- No segment-matched pair exists (rents by bedrooms, prices by type); no size on the price side; unit medians mix flats and townhouses.
- Prices have no counts (n_underlying null, weight 1); group price = unweighted mean of ln locality medians, recorded as statistic log_mean although it is a mean of ln medians, not a mean of ln prices from micro (deviation from SPEC 11.8 wording; named in concept_detail).
- Localities not named in a group (about 600 of 832) carry only the state band.
- No CPI file std/cpi/AUS.csv (value_real null).

## Deviations from std/AREA_FORMAT.md

- Extra x_ columns kept after the standard columns (x_segment_label, x_statistic_detail, x_n_detail, x_n_localities, x_subperiod, x_derived, x_flag_small_cell, x_locality_name).
- Vacant land price rows use segment land with type other; they have no rent counterpart.
- Derived group price rows use statistic log_mean for a mean of ln locality medians (see Problems).

## Open decisions

- Decided by the coordinator: size- and type-mismatched pairs stay flagged; Victoria has no main pair.
- Whether small VPSR cells enter group means (excluded from derived rows here) and whether localities should be assigned to groups by overlay.
