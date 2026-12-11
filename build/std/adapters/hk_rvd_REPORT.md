# Adapter report: hk_rvd

Adapter version 1.0 (2026-11-14); built 2026-11-14 23:59. Script `std/adapters/hk_rvd.py`; config `std/configs/hk_rvd.json`. Records `D:/Housing Analysis/STD_20261114/records/hk_rvd.parquet` (9,923 rows) in the std/AREA_FORMAT.md layout (SPEC 11). RVD Tables 1.1 (average rents) and 1.2 (average prices), HKD per m2 saleable area, monthly 1999-01 to 2026-08, size classes A-E (segments flat_A..flat_E) x regions HKI, KLN, NT. Licence: HKSAR Government copyright, reproduction with acknowledgement, not for re-sale.

## Sources and hashes

- `D:\Housing Data\aggregate_intl\raw\hk_rvd\his_data_1.xls` (482,304 bytes) sha256 `1fd64562c3c87d2453a11c173ddcfc97432c1d4c6bdfbcc00f55dffa3787fafd`
- `D:\Housing Data\aggregate_intl\raw\hk_rvd\his_data_2.xls` (475,648 bytes) sha256 `98adc1e722076e314a944aafebffbd2619230167917e8e456b06246399195fe9`

## Rows by side x concept x source x level (period range)

| side | concept | source | level | rows | areas | first | last |
|---|---|---|---|---:|---:|---|---|
| price | transaction | rvd_table_1_2 | region | 4,950 | 3 | 1999Q1 | 2026Q3 |
| rent | contract_mixed | rvd_table_1_1 | region | 4,973 | 3 | 1999Q1 | 2026Q3 |

## Segments

price:flat_A (996), price:flat_B (996), price:flat_C (996), price:flat_D (996), price:flat_E (966), rent:flat_A (996), rent:flat_B (996), rent:flat_C (996), rent:flat_D (996), rent:flat_E (989)

## SPEC 11 roles (x_row_role, x_main)

| side | x_row_role | x_main | flag_mixed_segment | rows |
|---|---|---|---|---:|
| price | main | True | False | 4,950 |
| rent | main | True | False | 4,973 |

period_block values: ['all']; x_lag_quarters: []; rows with time halves (tlag_A/tlag_B): 0.

## Cells (area x period) by level with both sides

| level | rent area-periods | price area-periods | both (any segment) | both, same segment |
|---|---:|---:|---:|---:|
| region | 333 | 333 | 333 | 333 |

Bands: {'field_map': {'region': 'geo_region', 'territory': 'geo_territory'}, 'B1': 'no admin level supplies a code', 'B2': 'no admin level supplies a code', 'B3': 'no admin level supplies a code', 'B4': "filled from ['region']; 1.000 of rows have a code", 'B5': "filled from ['region']; 1.000 of rows have a code"}

## Dropped rows by reason

- rent: class x region x month cells with no value ("-" = no case): 7
- rent: repeated month rows (last kept): 0
- price: class x region x month cells with no value ("-" = no case): 30
- price: repeated month rows (last kept): 0
- exact duplicate rows (SPEC 10.7): 0

Months 332 (1999-01-01 to 2026-08-01). Small cells (fewer than 20 cases, kept with x_flag_small_cell): 1,350, mostly classes D and E.

## Instruments

- Split halves: none (published averages). Other-period lags: adjacent months t-1 and t+1 (different lettings and transactions).

## Sanity slope (descriptive, not a result)

Class x region x month, OLS, weights 1, per m2 on both sides (SPEC 11.7). Segment-matched (same size class): regions within class x month (the v2 C1 rung). With period x segment effects only the comparison is the same (3 regions per class).

| pairing | comparison | N area-periods | areas | FE cells | OLS ln rent on ln price | reverse OLS | product |
|---|---|---:|---:|---:|---:|---:|---:|
| segment-matched flat_X x flat_X | within territory x period x segment | 4,941 | 3 | 1,658 | 0.709 | 0.953 | 0.676 |
| segment-matched flat_X x flat_X | period x segment effects only | 4,941 | 3 | 1,658 | 0.709 | 0.953 | 0.676 |

Top rows of `results/ledger/hk_rvd.csv` (PROTOCOL_V2, trimmed, adjacent-month instruments):

| level | comparison | controls | noise correction | beta_f | beta_r | product | N |
|---|---|---|---|---:|---:|---:|---:|
| 6 region | regions (HK Island, Kowloon, NT) within size class x month | C1 | IV other wave | 0.778 | 0.977 | 0.760 | 4,708 |
| 6 region | regions (HK Island, Kowloon, NT) within size class x month | C1 | none | 0.753 | 0.938 | 0.707 | 4,708 |
| 6 region | regions (HK Island, Kowloon, NT) within size class x month | C1 | IV other wave | 0.965 | 0.757 | 0.731 | 1,546 |
| 6 region | regions (HK Island, Kowloon, NT) within size class x month | C1 | IV other wave | 0.661 | 1.157 | 0.764 | 1,535 |
| 6 region | regions (HK Island, Kowloon, NT) within size class x month | C1 | IV other wave | 0.828 | 1.032 | 0.855 | 1,627 |
| 6 region | regions (HK Island, Kowloon, NT) within size class x month | C1 | IV other wave | 0.949 | 0.895 | 0.850 | 3,711 |
| 6 region | regions (HK Island, Kowloon, NT) within size class x month | C1 | IV other wave | 0.753 | 1.003 | 0.755 | 4,937 |
| 6 region | class x region cells within month | C0 | IV other wave | 0.643 | 1.099 | 0.707 | 4,736 |
| 6 region | class x region cells within month | C0 | none | 0.625 | 1.046 | 0.654 | 4,736 |
| 6 region | class x region cells within month | C0 | IV other wave | 0.714 | 1.018 | 0.727 | 1,550 |

## Problems

- 15 class x region cells per month: far too few clusters for the band comparison; nothing below B4 (regions; population-implied B3).
- Rents include renewals (contract_mixed); no counts (n_underlying null, weight 1).
- 1982-98 quarterly tables (with New Kowloon) not loaded. No CPI file std/cpi/HKG.csv.

## Deviations from std/AREA_FORMAT.md

- Monthly rows: period_kind month (not in the format list); period is YYYYQn and obs_id carries the month as a suffix (|Mmm).
- x_lag_quarters null: the lag instrument is the adjacent month.
- Main rent concept contract_mixed (only concept published; allowed as main by SPEC 11.19, labelled renewal status unknown).
- Extra x_ columns kept (x_segment_label, x_statistic_detail, x_n_detail, x_subperiod, x_derived, x_flag_small_cell, x_size_class, x_unit).

## Open decisions

- Decided (SPEC 11.19-11.20): hk_rvd enters summaries at B4 only (region rows; no territory rows exist); contract_mixed rents may be main, labelled renewal status unknown.
- Whether to collapse months to quarters (mean of monthly ln averages) to fit the format's period kinds.
