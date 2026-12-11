# israel_cbs adapter report (1.0 (2026-11-14))
Area records (Tier 3) from CBS Price Statistics Monthly Table 4.9 (average rents, rent survey) and Table 2.2 (average dwelling prices, Tax Authority transactions), every edition on disk. Adapter: `std/adapters/israel_cbs.py`; config `std/configs/israel_cbs.json`; records `D:/Housing Analysis/STD_20261114/records/israel_cbs.parquet` (sha256 5569e180a6d7b206...).
## Sources
| file | side | edition | bytes | sha256 |
|---|---|---|---|---|
| D:\Housing Data\il_cbs_price_tables_20261114\raw\2020\price09a\a4_9_e.pdf | rent | 2020 | 183112 | e748c3760591cf49... |
| D:\Housing Data\il_cbs_price_tables_20261114\raw\2021\price09a\a4_9_e.pdf | rent | 2021 | 184698 | 37030dfc2e266a5a... |
| D:\Housing Data\il_cbs_price_tables_20261114\raw\2022\price09a\a4_9_e.pdf | rent | 2022 | 189163 | 91a9b2a6544dc49b... |
| D:\Housing Data\il_cbs_price_tables_20261114\raw\2023\price09a\a4_9_e.pdf | rent | 2023 | 197364 | e85bcc4d461c646e... |
| D:\Housing Data\il_cbs_price_tables_20261114\raw\2024\price09a\a4_9_e.pdf | rent | 2024 | 214570 | f3eaa3f25ab45905... |
| D:\Housing Data\il_cbs_price_tables_20261114\raw\2025\price09a\a4_9_e.pdf | rent | 2025 | 214687 | f270375a92f891e1... |
| D:\Housing Data\worldwide_rent_price_20261113\raw\RP164\a4_9_e.pdf | rent | 2026 | 309279 | fdfc4045f953435e... |
| D:\Housing Data\il_cbs_price_tables_20261114\raw\2019\price03aa\aa2_2_e.pdf | price | 2019 | 16019 | e9224e70c7cbf187... |
| D:\Housing Data\il_cbs_price_tables_20261114\raw\2020\price03aa\aa2_2_e.pdf | price | 2020 | 76874 | 7a956c522fb2d2ab... |
| D:\Housing Data\il_cbs_price_tables_20261114\raw\2021\price03aa\aa2_2_e.pdf | price | 2021 | 237177 | bdbaa11c0ac4db42... |
| D:\Housing Data\il_cbs_price_tables_20261114\raw\2022\price03aa\aa2_2_e.pdf | price | 2022 | 233715 | cce3d960ee02bd44... |
| D:\Housing Data\il_cbs_price_tables_20261114\raw\2023\price03aa\aa2_2_e.pdf | price | 2023 | 238543 | f33c3ddca25f7bf6... |
| D:\Housing Data\il_cbs_price_tables_20261114\raw\2024\price03aa\aa2_2_e.pdf | price | 2024 | 247030 | 71bab8c5c88ff1f5... |
| D:\Housing Data\il_cbs_price_tables_20261114\raw\2025\price03aa\aa2_2_e.pdf | price | 2025 | 258146 | fe22c7dbc2476cf5... |
| D:\Housing Data\worldwide_rent_price_20261113\raw\RP164\aa2_2_e.pdf | price | 2026 | 257887 | a8b3f4f6379b8fd1... |

## Rows
Total rows: 8,406.

| side | source | concept | area_level | rows | periods | first | last | areas |
|---|---|---|---|---|---|---|---|---|
| price | cbs_t22 | transaction | big_city | 2702 | 33 | 2019 | 2025Q4 | 18 |
| price | cbs_t22 | transaction | district | 1296 | 36 | 2017Q1 | 2025Q4 | 6 |
| price | cbs_t22 | transaction | national | 216 | 36 | 2017Q1 | 2025Q4 | 1 |
| price | cbs_t22_harmonised | transaction | big_city | 387 | 28 | 2019Q1 | 2025Q4 | 18 |
| price | cbs_t22_harmonised | transaction | district | 216 | 36 | 2017Q1 | 2025Q4 | 6 |
| price | cbs_t22_harmonised | transaction | national | 36 | 36 | 2017Q1 | 2025Q4 | 1 |
| rent | cbs_t49 | contract_stock | big_city | 2468 | 32 | 2018 | 2026Q2 | 18 |
| rent | cbs_t49 | contract_stock | district | 930 | 31 | 2018Q4 | 2026Q2 | 6 |
| rent | cbs_t49 | contract_stock | national | 155 | 31 | 2018Q4 | 2026Q2 | 1 |

Rows by segment:

| segment | price | rent |
|---|---|---|
| 1-2 | 674.0 | 683.0 |
| 2.5-3 | 724.0 | 719.0 |
| 3.5-4 | 724.0 | 719.0 |
| 4.5+ | 639.0 | 713.0 |
| 4.5-5 | 724.0 |  |
| 5.5-6 | 644.0 |  |
| all | 724.0 | 719.0 |

Rows by kept edition:

| x_edition | price | rent |
|---|---|---|
| 2019 | 196.0 |  |
| 2020 | 196.0 | 416.0 |
| 2021 | 617.0 | 430.0 |
| 2022 | 615.0 | 440.0 |
| 2023 | 625.0 | 436.0 |
| 2024 | 617.0 | 478.0 |
| 2025 | 659.0 | 492.0 |
| 2026 | 1328.0 | 861.0 |

Provisional values kept (last quarter of the kept edition): 288 rows (2025Q4, 2026Q2).

## Cells by level (area x quarter; annual rows none)
| level | rent_area_periods | price_area_periods | both_sides_area_periods | both_sides_segment_cells | areas_both | periods_both |
|---|---|---|---|---|---|---|
| big_city | 502 | 472 | 452 | 2126 | 18 | 2019Q1-2025Q4 |
| district | 186 | 216 | 174 | 870 | 6 | 2018Q4-2025Q4 |
| national | 31 | 36 | 29 | 145 | 1 | 2018Q4-2025Q4 |

## Dropped rows by reason
| reason | rows |
|---|---|
| superseded by a later edition (revisions and repeats) | 5952 |
| suppressed in the latest edition (value not published; counts kept in meta only) | 257 |
| annual average where quarters exist | 1831 |

Short lines right-aligned (cities added mid-table): {'rent 2020': 0, 'rent 2021': 0, 'rent 2022': 0, 'rent 2023': 0, 'rent 2024': 0, 'rent 2025': 0, 'rent 2026': 0, 'price 2019': 0, 'price 2020': 0, 'price 2021': 0, 'price 2022': 0, 'price 2023': 0, 'price 2024': 12, 'price 2025': 0, 'price 2026': 0}. Unmatched area labels: {'rent 2020': [], 'rent 2021': [], 'rent 2022': [], 'rent 2023': [], 'rent 2024': [], 'rent 2025': [], 'rent 2026': [], 'price 2019': [], 'price 2020': [], 'price 2021': [], 'price 2022': [], 'price 2023': [], 'price 2024': [], 'price 2025': [], 'price 2026': []}.

Revisions: absolute log change between the earliest and the kept printed value, cells printed in more than one edition:

| side | count | mean | std | min | 50% | 90% | 99% | max |
|---|---|---|---|---|---|---|---|---|
| price | 3091.0 | 0.0048 | 0.0147 | 0.0 | 0.0 | 0.0161 | 0.0642 | 0.2551 |
| rent | 2721.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |

## Instruments
- Split halves: not possible (published cell means only; no records).
- Other-period lags of the same area x band (e.g. four quarters earlier) are possible on both sides. The rent survey is a panel of dwellings with imputation, so a lagged rent shares dwellings with the current rent (not an independent repeat). Prices are averages of different transactions in each quarter (independent repeats, composition varies).
- Published rent sampling errors (se_log) allow a reliability correction of the rent side.

## Sanity slope (descriptive OLS across areas, not a result)
ln rent (annual, per dwelling) on ln price (per dwelling), main rows: rents cbs_t49; prices cbs_t22 for bands 1-2, 2.5-3, 3.5-4 and cbs_t22_harmonised for 4.5+; quarters only; room band = segment (excluding "all").

| level | comparison | beta_f_ols | beta_r_ols | product | N | n_areas | n_cells | periods |
|---|---|---|---|---|---|---|---|---|
| big_city | within geo_district x period x segment | 0.633 | 1.334 | 0.844 | 1529 | 18 | 415 | 2019Q1-2025Q4 |
| big_city | period x segment effects only | 0.638 | 1.426 | 0.909 | 1674 | 18 | 112 | 2019Q1-2025Q4 |
| district | within geo_national x period x segment | 0.687 | 1.381 | 0.948 | 696 | 6 | 116 | 2018Q4-2025Q4 |
| district | period x segment effects only | 0.687 | 1.381 | 0.948 | 696 | 6 | 116 | 2018Q4-2025Q4 |
| big_city | within geo_district x period x segment [2025 quarters only, ledger window] | 0.603 | 1.368 | 0.825 | 260 | 18 | 75 | 2025Q1-2025Q4 |
| big_city | period x segment effects only [2025 quarters only, ledger window] | 0.629 | 1.407 | 0.886 | 265 | 18 | 16 | 2025Q1-2025Q4 |

## Comparison with results/ledger/israel_cbs.csv (PROTOCOL_V2, 2025Q1-Q4 only, IV with 2024 annual values)
| level | comparison | controls | noise_correction | period | beta_f | beta_r | product | N | reliability |
|---|---|---|---|---|---|---|---|---|---|
| 5 city | big cities within room band x quarter | C1 | IV other wave | 2025Q1-2025Q4 (instrument: 2024 annual averages; 2025Q4 prices provisional) | 0.6807 | 1.348 | 0.9175 | 271.0 | 4.0 |
| 5 city | big cities within room band x quarter | C1 | IV other wave | 2025Q1-2025Q4 (instrument: 2024 annual averages; 2025Q4 prices provisional) | 0.6758 | 1.3973 | 0.9443 | 271.0 | 4.0 |
| 5 city | big cities within CBS district x room band x quarter | C1 | IV other wave | 2025Q1-2025Q4 (instrument: 2024 annual averages; 2025Q4 prices provisional) | 0.6685 | 1.3261 | 0.8866 | 267.0 | 4.0 |
| 5 city | big cities within room band x quarter | C1 | IV other wave | 2025Q1-2025Q4 (instrument: 2024 annual averages; 2025Q4 prices provisional) | 0.6795 | 1.3587 | 0.9233 | 243.0 | 4.0 |
| 5 city | room bands within big city x quarter | C0 | IV other wave | 2025Q1-2025Q4 (instrument: 2024 annual averages; 2025Q4 prices provisional) | 0.8026 | 1.2159 | 0.9759 | 271.0 | 4.0 |
| 5 city | big cities within room band | C1 | IV other wave | 2025Q1 | 0.6761 | 1.3483 | 0.9116 | 68.0 | 4.0 |
| 5 city | big cities within quarter | C0 | IV other wave | 2025Q1-2025Q4 (instrument: 2024 annual averages; 2025Q4 prices provisional) | 0.7545 | 1.24 | 0.9356 | 72.0 | 4.0 |
| 6 region | CBS residential districts within room band x quarter | C1 | IV other wave | 2025Q1-2025Q4 (instrument: 2024 annual averages; 2025Q4 prices provisional) | 0.7211 | 1.3338 | 0.9618 | 92.0 | 4.0 |
| 5 city | big cities within room band x quarter | C1 | IV other wave | 2025Q1-2025Q4 (instrument: 2024 annual averages; 2025Q4 prices provisional) | 0.6993 | 1.324 | 0.9259 | 265.0 | 4.0 |
| 5 city | big cities within room band | C1 | IV other wave | 2025Q3 | 0.6876 | 1.3293 | 0.9141 | 68.0 | 4.0 |
| 5 city | big cities within room band | C1 | IV other wave | 2025Q2 | 0.7035 | 1.3188 | 0.9278 | 67.0 | 4.0 |
| 5 city | big cities within room band | C1 | IV other wave | 2025Q4 | 0.657 | 1.3961 | 0.9172 | 68.0 | 4.0 |

The ledger used the current editions only (271 city x band x quarter cells, 2025Q1-Q4). The records now span the earlier editions as well; the OLS slopes above are descriptive and not comparable to the ledger IV rows.

## Problems
- Rent concept: the rent survey measures rents in force of a dwelling panel (sitting tenants included, imputed dwellings), recorded as contract_stock; not new-contract rents.
- Room bands differ: prices 4.5-5 and 5.5-6 against rents 4.5+; the harmonised 4.5+ price row needs both cells published (suppressed 5.5-6 cells remove the harmonised row; no imputation).
- Price composition: no quality adjustment within band; government-subsidised deals excluded from 2022Q4 (break in the price series at 2022Q4; flag x_subsidised_excluded).
- City coverage (all-rooms rows): rents 14 cities 2018Q4-2019Q4, 15 cities 2020Q1-2022Q4, 18 from 2023Q1 (Bet Shemesh, Herzliya, Hadera added); prices 16 cities 2019Q1-2022Q4, 18 from 2023Q1. The 2020 rent edition does carry city lines (contrary to the download SOURCE.md); the 2019-2020 price editions carry national and district lines only (district names without codes, matched by name). Matched city quarters: 2019Q1-2025Q4.
- A few year rows (period_kind year) remain where every quarter of an area x band was suppressed but the annual average was published (9 rows, mostly 1-2 and 5.5-6 rooms); they do not match quarterly rents.
- Editions are September (rents) and March (prices) issues; quarters printed only in an issue not on disk are missing, and the last quarter of each edition is provisional (x_provisional). Kept values are from the latest edition printing the cell.
- Text extraction: lines with suppressed values may drop the dash; handled by the pairing rule (count without value = suppressed). Lines of cities added mid-table are right-aligned (checked for Herzliya against the 2025 edition).

## Open decisions
- Whether the 4.5+ match should use the harmonised price row (current) or price 4.5-5 only.
- Whether to treat the 2022Q4 subsidised-deal exclusion as a break (period effects absorb level shifts; area-specific shifts remain).
- Which other-period lag to use as the price instrument for area IV (4 quarters keeps rolling overlap out; prices are not rolling).

## SPEC 11 conformance (rebuild 2026-11-14)
- Added fields x_main, x_row_role, period_block, flag_mixed_segment, x_pair_segment, flag_exclude_summary, tlag_A/B, tlag_method, tlag_n_A/B, x_lag_quarters (SPEC 11). No row added or removed; values unchanged.
- 11.6: every room-band segment kept; the engine uses segment x period effects. Main matching on the harmonised bands 1-2, 2.5-3, 3.5-4, 4.5+: the 4.5+ price row (source cbs_t22_harmonised, segment 4.5+ = the harmonised band key shared with rents, transaction-weighted 4.5-5 and 5.5-6) is x_main True; the native 4.5-5 and 5.5-6 price rows are x_main False, role other. All-rooms totals and the 9 annual-only fallback rows are x_main False, role other (reason appended to concept_detail).
- 11.7: per dwelling on both sides (CBS publishes no per-m2 rent or price).
- 11.10: price rows carry period_block cbs_pre2022Q4 / cbs_2022Q4on (subsidised deals excluded from 2022Q4); rent rows all (no rent break).
- 11.2: no halves of any kind (tlag fields null). 11.11: x_lag_quarters 4.

Rows by x_row_role x side:

| x_row_role | price | rent |
|---|---|---|
| main | 2758 | 2833 |
| other | 2095 | 720 |

Rows by period_block x side:

| period_block | price | rent |
|---|---|---|
| all |  | 3553.0 |
| cbs_2022Q4on | 2138.0 |  |
| cbs_pre2022Q4 | 2715.0 |  |

x_main cells by level (area x period; segment cells = area x period x segment with both sides):

| level | rent_area_periods | price_area_periods | both_sides_area_periods | both_sides_segment_cells | areas_both | periods_both |
|---|---|---|---|---|---|---|
| big_city | 502 | 472 | 452 | 1674 | 18 | 2019Q1-2025Q4 |
| district | 186 | 216 | 174 | 696 | 6 | 2018Q4-2025Q4 |
| national | 31 | 36 | 29 | 116 | 1 | 2018Q4-2025Q4 |

Sanity slope on x_main rows only (descriptive OLS):

| level | comparison | beta_f_ols | beta_r_ols | product | N | n_areas | n_cells | periods |
|---|---|---|---|---|---|---|---|---|
| big_city | within geo_district x period x segment | 0.633 | 1.334 | 0.844 | 1529 | 18 | 415 | 2019Q1-2025Q4 |
| big_city | period x segment effects only | 0.638 | 1.426 | 0.909 | 1674 | 18 | 112 | 2019Q1-2025Q4 |
| district | within geo_national x period x segment | 0.687 | 1.381 | 0.948 | 696 | 6 | 116 | 2018Q4-2025Q4 |
| district | period x segment effects only | 0.687 | 1.381 | 0.948 | 696 | 6 | 116 | 2018Q4-2025Q4 |
