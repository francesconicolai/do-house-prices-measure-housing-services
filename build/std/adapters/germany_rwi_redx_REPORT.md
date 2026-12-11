# germany_rwi_redx adapter report (Tier 3 area records, 14 November 2026)

RWI-GEO-REDX public-use file v17: hedonic regional levels (EUR per m2) of apartment asking rents, apartment asking prices and house asking prices from ImmobilienScout24 listings, 2008-2025 (2025 = January-November), yearly and quarterly, at 1 km grid, zip code, municipality (Gemeinde), district (Kreis), labour-market region and national level. Asking values on both sides from the same platform. Adapter `std/adapters/germany_rwi_redx.py` version 1.0 (2026-11-14); records `D:/Housing Analysis/STD_20261114/records/germany_rwi_redx.parquet` (sha256 3d71508b2a31de9f...). Format: coordinator area-record format (SPEC section 2 area record, extended: value_log canonical, statistic named, n_underlying, half_A/half_B, geo_ and band codes).

## Sources

| file | bytes | sha256 |
|---|---|---|
| RWIGEOREDX_APRENT_V17_PUF_YEAR_ABS.xlsx | 3207639 | 32cd0c0c8ad6bd3c... |
| RWIGEOREDX_APRENT_V17_PUF_QUARTER_ABS.xlsx | 8328785 | d3caffd3cf6c2c72... |
| RWIGEOREDX_APPURC_V17_PUF_YEAR_ABS.xlsx | 2626723 | 8e0a35795009eecc... |
| RWIGEOREDX_APPURC_V17_PUF_QUARTER_ABS.xlsx | 6112441 | d4b2ee8cd99629a0... |
| RWIGEOREDX_HOUPURC_V17_PUF_YEAR_ABS.xlsx | 3674090 | 969d10a11719cf27... |
| RWIGEOREDX_HOUPURC_V17_PUF_QUARTER_ABS.xlsx | 7832192 | b2ff9e6d835cb6d7... |
| RWIGEOREDX_GRIDS_V17_PUF_YEAR_ABS.parquet | 3311141 | 3c1651d3bdb8d994... |
| RWIGEOREDX_GRIDS_V17_PUF_QUARTER_ABS.parquet | 2635911 | 8f5e8d3f7365d1ff... |
| Datenbeschreibung-REDX-v17.pdf | 345422 | 925d16101ed98e17... |

## Rows

| side | concept | source | segment | area_level | rows | periods | first | last | areas |
|---|---|---|---|---|---|---|---|---|---|
| price | asking | rwi_redx_puf_v17 | flat | gemeinde | 36699 | 90 | 2008 | 2025Q4 | 2090 |
| price | asking | rwi_redx_puf_v17 | flat | grid_1km | 38129 | 90 | 2008 | 2025Q4 | 5912 |
| price | asking | rwi_redx_puf_v17 | flat | kreis | 27559 | 90 | 2008 | 2025Q4 | 400 |
| price | asking | rwi_redx_puf_v17 | flat | labour_market_region | 12527 | 90 | 2008 | 2025Q4 | 181 |
| price | asking | rwi_redx_puf_v17 | flat | national | 90 | 90 | 2008 | 2025Q4 | 1 |
| price | asking | rwi_redx_puf_v17 | flat | zip_code | 68586 | 90 | 2008 | 2025Q4 | 3551 |
| price | asking | rwi_redx_puf_v17 | house | gemeinde | 88743 | 90 | 2008 | 2025Q4 | 5880 |
| price | asking | rwi_redx_puf_v17 | house | grid_1km | 31960 | 90 | 2008 | 2025Q4 | 12422 |
| price | asking | rwi_redx_puf_v17 | house | kreis | 34042 | 90 | 2008 | 2025Q4 | 401 |
| price | asking | rwi_redx_puf_v17 | house | labour_market_region | 16164 | 90 | 2008 | 2025Q4 | 182 |
| price | asking | rwi_redx_puf_v17 | house | national | 90 | 90 | 2008 | 2025Q4 | 1 |
| price | asking | rwi_redx_puf_v17 | house | zip_code | 106830 | 90 | 2008 | 2025Q4 | 6440 |
| rent | asking | rwi_redx_puf_v17 | flat | gemeinde | 66402 | 90 | 2008 | 2025Q4 | 2714 |
| rent | asking | rwi_redx_puf_v17 | flat | grid_1km | 133080 | 90 | 2008 | 2025Q4 | 9538 |
| rent | asking | rwi_redx_puf_v17 | flat | kreis | 32965 | 90 | 2008 | 2025Q4 | 401 |
| rent | asking | rwi_redx_puf_v17 | flat | labour_market_region | 15145 | 90 | 2008 | 2025Q4 | 182 |
| rent | asking | rwi_redx_puf_v17 | flat | national | 90 | 90 | 2008 | 2025Q4 | 1 |
| rent | asking | rwi_redx_puf_v17 | flat | zip_code | 161683 | 90 | 2008 | 2025Q4 | 4296 |

Total rows 870,784. Exact duplicates dropped: 0.

## Dropped rows by reason

| reason | rows |
|---|---|
| APRENT year Munic: odd ids (non-numeric zip ids) | 0 |
| APRENT year Distr: odd ids (non-numeric zip ids) | 0 |
| APRENT year LMR: odd ids (non-numeric zip ids) | 0 |
| APRENT year Zip: odd ids (non-numeric zip ids) | 0 |
| APRENT quarter Munic: odd ids (non-numeric zip ids) | 0 |
| APRENT quarter Distr: odd ids (non-numeric zip ids) | 0 |
| APRENT quarter LMR: odd ids (non-numeric zip ids) | 0 |
| APRENT quarter Zip: odd ids (non-numeric zip ids) | 0 |
| APPURC year Munic: odd ids (non-numeric zip ids) | 0 |
| APPURC year Distr: odd ids (non-numeric zip ids) | 0 |
| APPURC year LMR: odd ids (non-numeric zip ids) | 0 |
| APPURC year Zip: odd ids (non-numeric zip ids) | 0 |
| APPURC quarter Munic: odd ids (non-numeric zip ids) | 0 |
| APPURC quarter Distr: odd ids (non-numeric zip ids) | 0 |
| APPURC quarter LMR: odd ids (non-numeric zip ids) | 0 |
| APPURC quarter Zip: odd ids (non-numeric zip ids) | 0 |
| HOUPURC year Munic: odd ids (non-numeric zip ids) | 0 |
| HOUPURC year Distr: odd ids (non-numeric zip ids) | 0 |
| HOUPURC year LMR: odd ids (non-numeric zip ids) | 0 |
| HOUPURC year Zip: odd ids (non-numeric zip ids) | 0 |
| HOUPURC quarter Munic: odd ids (non-numeric zip ids) | 0 |
| HOUPURC quarter Distr: odd ids (non-numeric zip ids) | 0 |
| HOUPURC quarter LMR: odd ids (non-numeric zip ids) | 0 |
| HOUPURC quarter Zip: odd ids (non-numeric zip ids) | 0 |
| grid year: rows with grid NA (unlocated) or Weighted Mean (by housing type) | 6 |
| grid quarter: rows with grid NA (unlocated) or Weighted Mean (by housing type) | 6 |
| non-positive index | 0 |

## Area x period cells by level (all sources)

| level | rent_area_periods | price_area_periods | both_sides_area_periods | both_sides_segment_cells | areas_both | periods_both |
|---|---|---|---|---|---|---|
| gemeinde | 66402 | 96444 | 50267 | 32385 | 2331 | 2008-2025Q4 |
| grid_1km | 133080 | 67352 | 31739 | 28072 | 4638 | 2008-2025Q4 |
| kreis | 32965 | 34995 | 32276 | 27161 | 401 | 2008-2025Q4 |
| labour_market_region | 15145 | 16231 | 15078 | 12403 | 182 | 2008-2025Q4 |
| national | 90 | 90 | 90 | 90 | 1 | 2008-2025Q4 |
| zip_code | 161683 | 143533 | 87274 | 62222 | 3943 | 2008-2025Q4 |

## Bands

| band | how |
|---|---|
| field_map | {'grid_1km': 'geo_grid_1km', 'zip_code': 'geo_zip_code', 'gemeinde': 'geo_gemeinde', 'kreis': 'geo_kreis', 'labour_market_region': 'geo_labour_market_region', 'state': 'geo_state', 'national': 'geo_national'} |
| B1 | filled from ['gemeinde']; 0.220 of rows have a code |
| B2 | filled from ['gemeinde', 'kreis']; 0.329 of rows have a code |
| B3 | no admin level supplies a code |
| B4 | filled from ['gemeinde', 'kreis', 'labour_market_region']; 0.379 of rows have a code |
| B5 | filled from ['gemeinde', 'kreis', 'labour_market_region', 'national']; 1.000 of rows have a code |

## Instruments

- Split halves: impossible in the PUF (no listing microdata; the FDZ Ruhr scientific-use file would allow them, Data_Access_Blockers / registry needs_user).
- Other-period lags of the same area: yes (each listing enters one period, its last month, so sampling noise is independent across years; the V2 ledger used t-2).
- Alternative price measure: house asking prices (segment house) against flat rents (segmentation rows).
- Publisher hedonic adjustment only: no raw medians, so C0/C1 rungs cannot be built; one regression per housing type with coefficients common across space and time.

## Sanity slope (descriptive OLS, not a result)

| level | comparison | beta_f_ols | beta_r_ols | product | N | n_areas | n_cells | periods |
|---|---|---|---|---|---|---|---|---|
| grid_1km | period x segment effects only | 0.475 | 1.619 | 0.768 | 20517 | 3613 | 18 | 2008-2025 |
| zip_code | period x segment effects only | 0.504 | 1.602 | 0.807 | 34580 | 3020 | 18 | 2008-2025 |
| gemeinde | within geo_kreis x period x segment | 0.339 | 1.324 | 0.449 | 12150 | 1370 | 2524 | 2008-2025 |
| gemeinde | period x segment effects only | 0.48 | 1.618 | 0.776 | 15306 | 1555 | 18 | 2008-2025 |
| kreis | within geo_state x period x segment | 0.441 | 1.589 | 0.701 | 6782 | 398 | 252 | 2008-2025 |
| kreis | period x segment effects only | 0.426 | 1.735 | 0.739 | 6818 | 400 | 18 | 2008-2025 |
| labour_market_region | within geo_state x period x segment | 0.392 | 1.651 | 0.648 | 2977 | 178 | 233 | 2008-2025 |
| labour_market_region | period x segment effects only | 0.377 | 1.844 | 0.696 | 3032 | 181 | 18 | 2008-2025 |
| gemeinde | within geo_kreis x period x segment [flat rent vs HOUSE price] | 0.373 | 1.321 | 0.493 | 19766 | 2135 | 3502 | 2008-2025 |
| gemeinde | period x segment effects only [flat rent vs HOUSE price] | 0.474 | 1.722 | 0.816 | 22715 | 2283 | 18 | 2008-2025 |
| kreis | within geo_state x period x segment [flat rent vs HOUSE price] | 0.46 | 1.734 | 0.798 | 7148 | 399 | 252 | 2008-2025 |
| kreis | period x segment effects only [flat rent vs HOUSE price] | 0.449 | 1.814 | 0.814 | 7184 | 401 | 18 | 2008-2025 |

Rent = 12 x apartment rent index, price = apartment purchase index (unless marked HOUSE), yearly, same area and year, no trims, no weights, no instrument. Grid cells and zip codes have no admin parent in std/geo, so only year-effects rows are shown for them.

## Comparison with results/ledger/germany_rwi_redx.csv

| level | comparison | controls | noise_correction | period | beta_f | beta_r | product | N | reliability |
|---|---|---|---|---|---|---|---|---|---|
| 3 small area | 1 km grids within 10 km block x year | C2 | IV other wave | 2010-2025 | 0.433 | 1.648 | 0.713 | 9812 | 7 |
| 3 small area | 1 km grids within 10 km block x year | C2 | IV other wave | 2011-2025 | 0.492 |  |  | 2285 | 7 |
| 3 small area | 1 km grids within 10 km block x year | C2 | IV other wave | 2011-2025 | 0.315 |  |  | 2079 | 7 |
| 3 small area | 1 km grids within 10 km block x year | C2 | IV other wave | 2011-2025 | 0.394 |  |  | 2665 | 7 |
| 3 small area | 1 km grids within 10 km block x year | C2 | IV other wave | 2015-2021 | 0.412 | 1.833 | 0.755 | 3302 | 6 |
| 3 small area | 1 km grids within 10 km block x year | C2 | IV other wave | 2010-2014 | 0.428 | 1.856 | 0.794 | 4739 | 6 |
| 3 small area | 1 km grids within 10 km block x year | C2 | IV other wave | 2010-2025 | 0.416 | 1.658 | 0.69 | 10168 | 6 |
| 3 small area | 1 km grids within 10 km block x year | C2 | IV other wave | 2010-2025 | 0.414 | 1.686 | 0.697 | 9812 | 6 |
| 3 small area | 1 km grids within 10 km block x year | C2 | IV other wave | 2010-2025 | 0.448 | 1.606 | 0.72 | 9980 | 6 |
| 3 small area | 1 km grids within 10 km block x year | C2 | IV other wave | 2008-2023 | 0.457 | 1.594 | 0.729 | 9804 | 6 |
| 3 small area | 1 km grids within 10 km block x year | C2 | IV other wave | 2011-2025 | 0.442 | 1.726 | 0.762 | 8401 | 6 |
| 3 small area | 1 km grids within 10 km block x year | C2 | IV other wave | 2009-2025 | 0.401 | 1.493 | 0.599 | 11956 | 6 |

V2 ledger rows: t-2 own-lag IV, p1/p99 trims within year, harmonic-mean NOBS weights; grid cells were compared within INSPIRE 10/50/100 km blocks and zip codes within two-digit zip regions (definitions not carried here). Admin-level V2 rows for comparison: municipalities within Kreis x year OLS 0.380 / 1.470 / 0.558 and IV 0.441 / 1.606 / 0.708 (N 7,998, 2010-2025); zip codes, year effects only, OLS 0.515 / 1.584 / 0.816 (N 25,032). The sanity rows here (gemeinde within Kreis 0.339, zip codes with year effects 0.504) use all years 2008-2025 untrimmed and unweighted, without the t-2 availability restriction.

## Problems
- Asking rents and asking prices from the same platform; no transaction prices.
- The PUF suppresses region-periods with fewer than 50 listings, so thin areas (most municipalities) are missing and the
  missingness depends on market activity.
- The values are NOBS-weighted aggregates of grid-level hedonic effects from one regression per housing type
  (coefficients common across space and time); C0/C1 rungs and split halves are impossible.
- 2025 is January-November (2025Q4 is October-November only).
- Zip codes and grid cells have no admin parents in std/geo (no geometry join); zip codes have no population, so no band.
  Labour-market regions have no population (membership key not on disk) and no band; their state is the state of the
  core Kreis code.
- No state-level index is published; state codes are parents only.
- 'Weighted Mean' rows: national rows are the district sheet's NOBS-weighted mean (a location-weighted, not location-
  adjusted, national value).

## Open decisions
- Whether flat rents are compared with flat prices only (main) or also with house prices (segmentation rows).
- Whether quarterly rows are used at all (yearly is the V2 convention), and how the Tier 3 path treats the partial 2025.
- Comparison sets for grid cells and zip codes (V2 used INSPIRE blocks and two-digit zip regions, not admin parents).

## SPEC 11 conformance (rebuild 2026-11-14)

- Added SPEC 11 fields to every row: x_main, x_row_role, period_block (all), flag_mixed_segment, x_pair_segment, flag_exclude_summary (False), tlag_A/B, tlag_method, tlag_n_A/B (null), x_lag_quarters (null; annual main rows).
- x_main True, role 'main': flat rents and flat (apartment) asking prices, yearly rows 2008-2024, every level.
- x_main False: flat quarterly rows 2008Q1-2024Q4 ('quarterly_alt'); flat rows for 2025 (January-November) and 2025Q1-2025Q4 ('incomplete_period', 11.12); all house-price rows ('other', flag_mixed_segment True, x_pair_segment 'flat': a flat-rent x house-price comparison is a mixed-type row, 11.4).
- half_A/half_B remain null; no time halves. Row count unchanged.

Rows by x_row_role x side x x_main:

| x_row_role | side | x_main | rows |
|---|---|---|---|
| incomplete_period | price | False | 10032 |
| incomplete_period | rent | False | 24673 |
| main | price | True | 85581 |
| main | rent | True | 159060 |
| other | price | False | 277829 |
| quarterly_alt | price | False | 87977 |
| quarterly_alt | rent | False | 225632 |

x_main cells (area x period) by level:

| level | rent_area_periods | price_area_periods | both_sides_area_periods | both_sides_segment_cells | areas_both | periods_both |
|---|---|---|---|---|---|---|
| gemeinde | 25652 | 16483 | 14424 | 14424 | 1539 | 2008-2024 |
| grid_1km | 72321 | 24915 | 19308 | 19308 | 3564 | 2008-2024 |
| kreis | 6797 | 6450 | 6438 | 6438 | 400 | 2008-2024 |
| labour_market_region | 3084 | 2865 | 2862 | 2862 | 181 | 2008-2024 |
| national | 17 | 17 | 17 | 17 | 1 | 2008-2024 |
| zip_code | 51189 | 34851 | 32566 | 32566 | 2997 | 2008-2024 |

Sanity slope on x_main rows only (descriptive OLS, not a result):

| level | comparison | beta_f_ols | beta_r_ols | product | N | n_areas | n_cells | periods |
|---|---|---|---|---|---|---|---|---|
| zip_code | period x segment effects only | 0.503 | 1.607 | 0.808 | 32566 | 2997 | 17 | 2008-2024 |
| gemeinde | within geo_kreis x period x segment | 0.338 | 1.332 | 0.45 | 11425 | 1350 | 2366 | 2008-2024 |
| gemeinde | period x segment effects only | 0.479 | 1.621 | 0.776 | 14424 | 1539 | 17 | 2008-2024 |
| kreis | within geo_state x period x segment | 0.442 | 1.589 | 0.702 | 6404 | 398 | 238 | 2008-2024 |
| kreis | period x segment effects only | 0.425 | 1.737 | 0.738 | 6438 | 400 | 17 | 2008-2024 |

Flat rent on flat price, yearly 2008-2024, untrimmed, unweighted; zip codes have no admin parent (year effects only).
