# pt_ine adapter report (Tier 3 area records, 14 November 2026)
Portugal INE local-level statistics from tax records: median rent per m2 of new lease agreements (0014696) with lease counts (0014707), and median value per m2 of dwelling sales (0012234; total, new, existing). Adapter `std/adapters/pt_ine.py` version 1.0 (2026-11-14); records `D:/Housing Analysis/STD_20261114/records/pt_ine.parquet` (sha256 130a52e0e2479e7d...). Format: coordinator area-record format (SPEC section 2 area record, extended: value_log canonical, statistic named, n_underlying, half_A/half_B, geo_ and band codes).
## Sources
| file | bytes | sha256 |
|---|---|---|
| series_0014696.json | 1800537 | ab179cdee9de544a... |
| series_0014707.json | 1784506 | 92e1639c0dda648d... |
| series_0012234.json | 11640497 | 28064d05192f6a24... |
| meta_0012234.json | 228347 | 63a7513717d4439b... |
| meta_0014696.json | 155747 | 831bf983fbfae4d4... |
| meta_0014707.json | 155696 | 5d02d3671cb235d6... |

## Rows
| side | concept | source | segment | area_level | rows | periods | first | last | areas |
|---|---|---|---|---|---|---|---|---|---|
| price | transaction | ine_0012234 | all | municipality | 8025 | 27 | 2019Q4 | 2026Q2 | 306 |
| price | transaction | ine_0012234 | all | national | 27 | 27 | 2019Q4 | 2026Q2 | 1 |
| price | transaction | ine_0012234 | all | nuts2 | 243 | 27 | 2019Q4 | 2026Q2 | 9 |
| price | transaction | ine_0012234 | all | nuts3 | 702 | 27 | 2019Q4 | 2026Q2 | 26 |
| price | transaction | ine_0012234 | all | parish | 8875 | 27 | 2019Q4 | 2026Q2 | 399 |
| price | transaction | ine_0012234 | existing | municipality | 7853 | 27 | 2019Q4 | 2026Q2 | 305 |
| price | transaction | ine_0012234 | existing | national | 27 | 27 | 2019Q4 | 2026Q2 | 1 |
| price | transaction | ine_0012234 | existing | nuts2 | 243 | 27 | 2019Q4 | 2026Q2 | 9 |
| price | transaction | ine_0012234 | existing | nuts3 | 702 | 27 | 2019Q4 | 2026Q2 | 26 |
| price | transaction | ine_0012234 | existing | parish | 7977 | 27 | 2019Q4 | 2026Q2 | 354 |
| price | transaction | ine_0012234 | new | municipality | 3980 | 27 | 2019Q4 | 2026Q2 | 186 |
| price | transaction | ine_0012234 | new | national | 27 | 27 | 2019Q4 | 2026Q2 | 1 |
| price | transaction | ine_0012234 | new | nuts2 | 243 | 27 | 2019Q4 | 2026Q2 | 9 |
| price | transaction | ine_0012234 | new | nuts3 | 702 | 27 | 2019Q4 | 2026Q2 | 26 |
| price | transaction | ine_0012234 | new | parish | 3860 | 27 | 2019Q4 | 2026Q2 | 232 |
| rent | contract_new | ine_0014696 | all | municipality | 6103 | 26 | 2020Q1 | 2026Q2 | 262 |
| rent | contract_new | ine_0014696 | all | national | 26 | 26 | 2020Q1 | 2026Q2 | 1 |
| rent | contract_new | ine_0014696 | all | nuts2 | 234 | 26 | 2020Q1 | 2026Q2 | 9 |
| rent | contract_new | ine_0014696 | all | nuts3 | 676 | 26 | 2020Q1 | 2026Q2 | 26 |
| rent | contract_new | ine_0014696 | all | parish | 5073 | 26 | 2020Q1 | 2026Q2 | 212 |

Total rows 55,598. Exact duplicates dropped: 0.

## Dropped rows by reason
| reason | rows |
|---|---|
| 0014696: cells without a value (suppressed or not applicable) | 4398 |
| 0014707: cells without a value (suppressed or not applicable) | 4608 |
| 0012234: cells without a value (suppressed or not applicable) | 31682 |
| geography code not in INE metadata | 0 |
| NUTS1 rows (continent, Azores, Madeira; not a std/geo level) | 321 |
| non-positive value | 0 |

## Area x period cells by level
| level | rent_area_periods | price_area_periods | both_sides_area_periods | both_sides_segment_cells | areas_both | periods_both |
|---|---|---|---|---|---|---|
| municipality | 6103 | 8025 | 6096 | 6096 | 262 | 2020Q1-2026Q2 |
| national | 26 | 27 | 26 | 26 | 1 | 2020Q1-2026Q2 |
| nuts2 | 234 | 243 | 234 | 234 | 9 | 2020Q1-2026Q2 |
| nuts3 | 676 | 702 | 676 | 676 | 26 | 2020Q1-2026Q2 |
| parish | 5073 | 8875 | 4846 | 4846 | 205 | 2020Q1-2026Q2 |

Both-sides counts use rents (segment all) against any price segment; segment-matched cells pair rents with the total-dwelling price (segment all is set on both sides).

## Bands
| band | how |
|---|---|
| field_map | {'parish': 'geo_parish', 'municipality': 'geo_municipality', 'nuts3': 'geo_nuts3', 'nuts2': 'geo_nuts2', 'national': 'geo_national'} |
| B1 | filled from ['parish', 'municipality']; 0.931 of rows have a code |
| B2 | filled from ['parish', 'municipality', 'nuts3']; 0.981 of rows have a code |
| B3 | no admin level supplies a code |
| B4 | filled from ['parish', 'municipality', 'nuts3', 'nuts2']; 0.998 of rows have a code |
| B5 | filled from ['parish', 'municipality', 'nuts3', 'nuts2', 'national']; 1.000 of rows have a code |

## Instruments
- Split halves: impossible (published medians only, no microdata).
- Other-period lags of the same area: yes. Windows are rolling 12 months ending in the quarter, so lags of 4 quarters or more are non-overlapping (the V2 ladder used 8 quarters); rents start 2020Q1, so an 8-quarter rent lag exists from 2022Q1.
- Alternative price measures: new-dwelling (H11) and existing-dwelling (H12) medians.

## Sanity slope (descriptive OLS, not a result)
| level | comparison | beta_f_ols | beta_r_ols | product | N | n_areas | n_cells | periods |
|---|---|---|---|---|---|---|---|---|
| parish | within geo_municipality x period x segment | 0.63 | 0.763 | 0.481 | 4796 | 203 | 847 | 2020Q1-2026Q2 |
| parish | period x segment effects only | 0.792 | 1.106 | 0.876 | 4846 | 205 | 26 | 2020Q1-2026Q2 |
| municipality | within geo_nuts3 x period x segment | 0.557 | 1.167 | 0.65 | 6096 | 262 | 676 | 2020Q1-2026Q2 |
| municipality | period x segment effects only | 0.634 | 1.318 | 0.835 | 6096 | 262 | 26 | 2020Q1-2026Q2 |
| nuts3 | within geo_nuts2 x period x segment | 0.644 | 1.272 | 0.819 | 546 | 21 | 104 | 2020Q1-2026Q2 |
| nuts3 | period x segment effects only | 0.696 | 1.241 | 0.863 | 676 | 26 | 26 | 2020Q1-2026Q2 |

Rent = median rent per m2 of new leases (12 x monthly), price = median sale value per m2, all dwellings, same quarter-ending 12-month window, no trims, no weights, no instrument.

## Comparison with results/ledger/pt_ine.csv (PROTOCOL_V2, 8-quarter own-lag IV, p1/p99 trims)
| level | comparison | controls | noise_correction | period | beta_f | beta_r | product | N | reliability |
|---|---|---|---|---|---|---|---|---|---|
| 4 neighbourhood | parishes within municipality x quarter | C1 | IV other wave | 2022Q1-2026Q2 | 0.756 | 0.79 | 0.597 | 3062 | 6 |
| 5 city | municipalities within NUTS3 x quarter | C1 | IV other wave | 2022Q1-2026Q2 | 0.611 | 1.21 | 0.739 | 3946 | 6 |
| 4 neighbourhood | parishes, quarter effects only | C1 | IV other wave | 2022Q1-2026Q2 | 0.821 | 1.101 | 0.904 | 3108 | 5 |
| 4 neighbourhood | parishes within municipality x quarter | C1 | none | 2022Q1-2026Q2 | 0.709 | 0.731 | 0.518 | 3062 | 5 |
| 5 city | municipalities, quarter effects only | C1 | IV other wave | 2022Q1-2026Q2 | 0.64 | 1.345 | 0.86 | 3946 | 5 |
| 5 city | municipalities within NUTS3 x quarter | C1 | none | 2022Q1-2026Q2 | 0.571 | 1.156 | 0.66 | 3946 | 5 |
| 4 neighbourhood | parishes within municipality x quarter | C1 | IV other wave | 2022Q1-2026Q2 | 0.742 | 0.863 | 0.641 | 3062 | 5 |
| 6 region | NUTS3 regions, quarter effects only | C1 | IV other wave | 2022Q1-2026Q2 | 0.635 | 1.344 | 0.853 | 414 | 5 |
| 4 neighbourhood | parishes within municipality x quarter | C1 | IV other wave | 2022Q1-2022Q2 | 0.625 | 0.831 | 0.519 | 340 | 5 |
| 5 city | municipalities within NUTS3 x quarter | C1 | IV other wave | 2022Q1-2022Q2 | 0.63 | 1.139 | 0.718 | 419 | 5 |
| 5 city | municipalities within NUTS3 x quarter | C1 | IV other wave | 2022Q1-2026Q2 | 0.785 | 1.095 | 0.86 | 3946 | 5 |
| 4 neighbourhood | parishes, quarter effects only | C1 | IV other wave | 2022Q1-2026Q2 | 0.733 | 1.235 | 0.905 | 3108 | 5 |

The ledger rows use 2022Q1-2026Q2 (8-quarter lag sample) and p1/p99 trims; the sanity rows use all quarters untrimmed, so the OLS rows differ by up to 0.08 (ledger OLS parishes within municipality 0.71, sanity 0.63; municipalities within NUTS3 0.57 vs 0.56).

## Problems
- Medians per m2 are not quality-adjusted beyond floor area; no dwelling type on either side (type null; segment 'all').
- Rolling 12-month windows: adjacent quarters overlap by 9 months, so area-quarter rows are not independent observations.
- Parishes are a selected subset (Lisbon and Porto metro areas, Algarve, Setubal peninsula, large municipalities); rents
  are published for fewer parishes than sale values.
- No sale counts are published; price rows carry n_underlying null and weight 1. Rent rows carry the number of new leases.
- NUTS versions: both series on disk are coded in NUTS-2024 only (INE metadata), so no old/new NUTS mapping was needed;
  the registry's 'NUTS2 10 codes incl. old/new versions' was the 3 NUTS1 codes plus 9 NUTS2 codes. NUTS1 rows dropped.
- Only the current-methodology series are on disk (rents from 2020Q1, values from 2019Q4); earlier methodologies are not comparable.

## Open decisions
- Which lag (4 or 8 quarters) the Tier 3 engine path uses as the other-period instrument for 12-month rolling windows.
- Whether the parish rung (selected parishes, median population about 4,000) is used as B1 or the municipality
  (median about 14,000, assigned band B1 and band_primary) only.

## SPEC 11 conformance (rebuild 2026-11-14)

- Added SPEC 11 fields to every row: x_main, x_row_role, period_block (all), flag_mixed_segment (False), x_pair_segment (= segment), flag_exclude_summary (False), tlag_A/B and tlag_method/n (null: no time halves), x_lag_quarters = 4 on every row (11.11: 12-month windows ending in the quarter; lags of 4+ quarters do not overlap).
- x_main True: rents (segment all) and prices segment all (H1, all dwellings), every level; role main.
- x_main False, role 'other': new-dwelling (H11) and existing-dwelling (H12) price segments (alternative price measures; rents have no type or vintage split, so no same-segment rent partner, 11.4).
- half_A/half_B remain null (no microdata). Row count unchanged.

Rows by x_row_role x side x x_main:

| x_row_role | side | x_main | rows |
|---|---|---|---|
| main | price | True | 17872 |
| main | rent | True | 12112 |
| other | price | False | 25614 |

x_main cells (area x period) by level:

| level | rent_area_periods | price_area_periods | both_sides_area_periods | both_sides_segment_cells | areas_both | periods_both |
|---|---|---|---|---|---|---|
| municipality | 6103 | 8025 | 6096 | 6096 | 262 | 2020Q1-2026Q2 |
| national | 26 | 27 | 26 | 26 | 1 | 2020Q1-2026Q2 |
| nuts2 | 234 | 243 | 234 | 234 | 9 | 2020Q1-2026Q2 |
| nuts3 | 676 | 702 | 676 | 676 | 26 | 2020Q1-2026Q2 |
| parish | 5073 | 8875 | 4846 | 4846 | 205 | 2020Q1-2026Q2 |

Sanity slope on x_main rows only (descriptive OLS, not a result):

| level | comparison | beta_f_ols | beta_r_ols | product | N | n_areas | n_cells | periods |
|---|---|---|---|---|---|---|---|---|
| parish | within geo_municipality x period x segment | 0.63 | 0.763 | 0.481 | 4796 | 203 | 847 | 2020Q1-2026Q2 |
| parish | period x segment effects only | 0.792 | 1.106 | 0.876 | 4846 | 205 | 26 | 2020Q1-2026Q2 |
| municipality | within geo_nuts3 x period x segment | 0.557 | 1.167 | 0.65 | 6096 | 262 | 676 | 2020Q1-2026Q2 |
| municipality | period x segment effects only | 0.634 | 1.318 | 0.835 | 6096 | 262 | 26 | 2020Q1-2026Q2 |

Same definitions as the sanity table above, restricted to x_main rows.
