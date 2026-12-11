# global_grid_liotta adapter report (v1.2, 2026-11-14)

The records follow the area-record standard in `std/AREA_FORMAT.md` (SPEC section 11), including the SPEC 11 fields.
- Records: `D:/Housing Analysis/STD_20261114/records/global_grid_liotta.parquet` (sha256 180691491431310f4543b00a0ee15bd347f752bfe721cf6741e5261bcf15e198), meta file `global_grid_liotta_meta.json`.
- Code: `std/adapters/global_grid_liotta.py`. Config: `std/configs/global_grid_liotta.json`.
- `validate_records` passes with no errors.

## Sources (Liotta et al. 2022, Zenodo 7086267, CC BY 4.0)
| file | bytes | sha256 |
|---|---|---|
| RP219/RealEstateData.csv | 713,115,981 | e80f37b826ae3a7c72103cf5fef0338399edb5a4a37f118954f77b674fcc4fda |
| RP219/PopulationDensityData.csv (GHSL 2015 density, C2) | 755,505,076 | 82b114ad62ca1e688b100f928ddd9e313d02e6508dea5b2fdd1b680467829634 |
| RP219/LandCoverData.csv (ESA CCI 190 built-up share, C2) | 727,143,532 | 44aaa08b58b117e9a744698279cf1f690de0b4d691b7bd57f65875b1c15adf76 |

The files are under `D:/Housing Data/worldwide_rent_price_20261113/raw/`. Values stay in the local currency. The World Bank FX files in `D:/Housing Data/global_grid/raw` are not applied.

## Record construction (AREA_FORMAT)
- **One row per cell, side and scrape wave.** Each row has:
  - object_level 'area', area_level 'cell_1km', object_id = geo_cell_1km;
  - concept 'asking' on both sides, concept_detail naming the scrape role and the website;
  - statistic 'median', unit_of_measure and quality_adjustment 'per_m2' on both sides (11.7);
  - value_nominal = the published median per m2, with rents (monthly in the file) multiplied by 12;
  - value_log = value_log_median = ln(value_nominal), and value_log_mean null;
  - n_underlying = the listing count, n_kind 'listings', weight = n_underlying;
  - period = scrape year and quarter, period_kind 'quarter', date = the first day of the scrape month;
  - segment 'all' and type null (the file has no dwelling type).
  - half_A and half_B are null: there is no listing microdata. se_log is null.
- **Scrape wave in `source`.** The format's `wave` column is null, so the scrape wave is carried in `source`. The pairing rule is the one in `grid_beta_v2.py`.

  | source | content | rows |
  |---|---|---|
  | liotta_w1 | the city's only sale scrape, plus the rent scrape closest to it in date (ties: more listings) | 186,416 (114,054 price, 72,362 rent) |
  | liotta_w2 | the second rent scrape, used as the rent instrument; in 8 of the 30 cities it comes from another website | 15,791 |
  | liotta_rent_only | rent rows of the 23 cities with no sale data | 35,463 |

  - The raw wave label is kept in x_wave.
  - Further extras are x_wave_role, x_website, x_rent_sale_gap_months, x_median_size, x_log_median_size, x_log_dcenter, x_lpop_density, x_built_share, x_X, x_Y, x_continent, x_unit_audit_drop, x_unit_audit_reason, x_flag_span and x_both_sides_w1.
- **SPEC 11 fields:**
  - x_main is True for liotta_w1 rows in cities kept by the unit audit (181,358 rows).
  - x_row_role is 'main' for those rows and 'other' for the rest (56,312 rows): w2 instrument rents, rent-only cities, and the w1 rows of audit-excluded cities. The reason is in concept_detail.
  - period_block 'all', flag_mixed_segment False, x_pair_segment = segment, flag_exclude_summary False.
  - tlag_* are null and x_lag_quarters is null, because each city has a single sale scrape.
- **Geography.** Codes follow `geo_global_grid_liotta.py`: geo_cell_1km, geo_block_3km, geo_block_5km, geo_city and geo_country.
  - Bands are B1 = 3 km block, B3 = city and B5 = country. B1 is set on 0.696 of rows and B3 and B5 on 0.851.
- **Real values.** value_real is filled only where a std/cpi file exists (USA, UK, Singapore and Slovenia rows).

## Unit audit (reproduced; flag and keep)
The audit of `grid_beta_v2.py` is recomputed. A city is excluded if its implied gross yield (12 x rent / price per m2) lies outside 1-20 percent, or if its median rent or price per m2 is below 0.4 x the other cities of the country. The excluded list is identical to `intl/global_grid/results/grid_v2_unit_audit.csv`:

| city | reason |
|---|---|
| Tehran, Mashhad | yield 0.14 / 0.23 percent (deposit contracts) |
| Rosario, Cordoba, Mar del Plata | yield 148 / 162 / 207 percent (USD sale prices under an ARS label) |
| Rabat, Casablanca | yield about 1,100 percent |
| Perth | rents 0.24 x other Australian cities |
| Medan | rents 0.28 x other Indonesian cities, 5 cells |

The excluded cities are kept with x_unit_audit_drop True and x_main False, so the no-exclusion robustness row can be reproduced. x_flag_span marks the span robustness exclusion. It covers Concepcion, Helsinki, Moscow, Riga, Santiago, St Petersburg, Tampere and Ulan Bator, plus Rabat and Rosario, which the audit already excludes.

## City count: 160, not 166 (rechecked)
| count | value |
|---|---|
| cities with any value | 192 |
| cities with a sale scrape | 170 |
| cities with 1 km cells observed on both sides (w1) | 169 |
| after the nine-city audit | 160 |
| with a cell holding 3+ listings each side | 157 |
| in the ledger-style trimmed sample | 156 |

169 - 9 = 160, so the "166 after the unit audit" in the brief, the registry and the wiki (with 28,053 cells) is not reproduced by these files. It matches no stage of the current pipeline. The current ledger agrees with these records: 156 clusters and N 27,415, and 163 clusters for the no-exclusion row (163 = 169 minus the 6 excluded cities that still have a 3+ listing cell). The 166 figure probably comes from an earlier audit version, before Medan, Perth and the Moroccan cities were added. It should be corrected in Document_Consistency; the wiki was not edited.

## Rows, cells and drops
- **Rows:** 237,670. The period range is 2017Q3-2020Q1.
- **Cells with both sides in w1:** 56,514 cells, 19,066 3 km blocks, 11,176 5 km blocks, 169 cities and 43 countries. After the audit: 54,968 cells, 18,577 blocks, 10,906 5 km blocks, 160 cities and 42 countries. Thirty cities have a w2 rent scrape.
- **Dropped:**
  - 135,198 exact duplicate rows (the six Chinese cities carry every row twice);
  - 2,966,498 empty cell rows with no listings or no median.

## Instruments
| instrument | available | detail |
|---|---|---|
| other wave | yes | liotta_w2 rents against w1, in 30 cities |
| listing-count noise model | yes | uses n_underlying |
| neighbour cells | yes | built from x_X and x_Y |
| split halves | not at 1 km | split halves of cells are possible at 3 km and above, built by the engine from the cell records |
| time lags | no | |

## Sanity slope (AREA_FORMAT recipe, descriptive only, not a result)
The recipe is applied to x_main rows at cell_1km, OLS with weight 1 and no trims.

One deviation: rows are matched on cell and source (the w1 pairing), not on period. The rent and sale scrapes of a city usually fall in different quarters. Since each city has exactly one w1 pair, city x segment cells equal city x period pair cells.

| comparison | beta_f | beta_r | product | N | parent cells |
|---|---|---|---|---|---|
| cells within city x segment (all cells) | 0.382 | 0.596 | 0.227 | 54,966 | 158 cities |
| cells within 3 km block x segment | 0.101 | 0.157 | 0.016 | 47,292 | 10,901 |
| segment effects only (pooled across currencies; orientation only) | 0.929 | 0.939 | 0.873 | 54,968 | 1 |
| ledger-style: within city, 3+ listings each side, 1/99 trims | 0.512 | 0.797 | 0.408 | 27,415 | 156 |

Comparison with `results/ledger/global_grid_liotta.csv`:
- The ledger rows for 1 km cells within city x scrape wave (3+ listings each side) are:

  | controls | estimator | beta_f / beta_r / product | N | clusters |
  |---|---|---|---|---|
  | C0 | OLS | 0.512 / 0.797 / 0.408 | 27,415 | 156 |
  | C1 | OLS | 0.517 / 0.880 / 0.455 | 27,415 | 156 |
  | C1 | noise model | 0.558 / 1.004 / 0.560 | | |

- The ledger-style row reproduces the ledger C0 row exactly.
- The untrimmed recipe slopes on all cells are lower, at 0.38. Cells with one or two listings carry large sampling noise, which attenuates the slope.
- The within-block slope (0.10) is mostly noise: about 4 cells per block.
- The noise-model, other-wave and split-half rows need the engine.

## Deviations from AREA_FORMAT
- The scrape wave is carried in source, and the pairing is on cell and source rather than on period, as explained above.
- Extra x_ columns are appended after the SPEC 11 fields.
- Cluster is geo_city, not the SPEC default geo_block_3km (see open decisions).

## Problems
- Currencies are local, so pooled cross-country rows need country effects or FX conversion.
- Rent and sale medians come from the same website in each city.
- C1 sizes come from the same listings as the medians.
- There is one sale scrape per city, so E4 is not possible.

## Open decisions
- Cluster: geo_city (ledger; the city-level website and unit audit) or geo_block_3km (SPEC section 2 default at B1).
- Whether to keep the 23 rent-only cities (liotta_rent_only rows) in the records.
