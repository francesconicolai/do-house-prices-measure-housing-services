# bg_sofiaplan adapter report (1.0 (2026-11-14))
Area records (Tier 3) from the Sofiaplan file of average flat, office and shop rents and prices by urban-planning unit and kvartal, 2002-2020 (RP238). Adapter `std/adapters/bg_sofiaplan.py`; config `std/configs/bg_sofiaplan.json`; records `D:/Housing Analysis/STD_20261114/records/bg_sofiaplan.parquet` (sha256 c2ed911f235343a4...).

## Source
| file | bytes | sha256 |
|---|---|---|
| D:\Housing Data\worldwide_rent_price_20261113\raw\RP238\imoti_ceni_ge_26_com_20200705.geojson | 9866822 | 1f462be08f3a725c503d59e82cb4c5c98feb4179e1eb0a3b2e6f4844863c08ff |

Features: 2,830 planning-unit polygon-years, 148 planning-unit names, 83 kvartals, years 2002-2020.

## Rows
Total rows: 13,190.

| side | segment | type | unit_of_measure | area_level | rows | areas | first | last |
|---|---|---|---|---|---|---|---|---|
| price | flat | flat | per_m2 | kvartal | 1459 | 82 | 2002 | 2020 |
| price | flat_unit | flat | per_dwelling | kvartal | 1459 | 82 | 2002 | 2020 |
| price | office | other | per_m2 | kvartal | 1229 | 82 | 2002 | 2020 |
| price | office_unit | other | per_dwelling | kvartal | 1229 | 82 | 2002 | 2020 |
| rent | flat | flat | per_m2 | kvartal | 1459 | 82 | 2002 | 2020 |
| rent | flat_unit | flat | per_dwelling | kvartal | 1459 | 82 | 2002 | 2020 |
| rent | office | other | per_m2 | kvartal | 1328 | 83 | 2002 | 2020 |
| rent | office_unit | other | per_dwelling | kvartal | 1328 | 83 | 2002 | 2020 |
| rent | shop | other | per_m2 | kvartal | 1120 | 82 | 2002 | 2020 |
| rent | shop_unit | other | per_dwelling | kvartal | 1120 | 82 | 2002 | 2020 |

Kvartal-years with both a flat rent and a flat price per m2: 1,451 (82 kvartals). The wiki and registry figure is 1,451; the PROTOCOL_V2 ledger N (1,216-1,245) is after trims and the t-2 instrument.

## Cells by level (area x year, all segments)
| level | rent_area_periods | price_area_periods | both_sides_area_periods | both_sides_segment_cells | areas_both | periods_both |
|---|---|---|---|---|---|---|
| kvartal | 1471 | 1467 | 1463 | 5252 | 83 | 2002-2020 |

## Copies, conflicts and dropped rows
- Kvartal x year x field cells whose planning-unit copies disagree: 0.
- Planning-unit rows differing from their kvartal value (emitted at level planning_unit): 0.

| reason | rows |
|---|---|
| exact duplicate features (all properties except ids) | 0 |
| planning-unit copies identical to their kvartal value (not emitted) | 22212 |

## Instruments
- Split halves: not possible (averages only, no records or counts).
- Other-period lags of the same kvartal (t-2 used by the V2 ledger) on both sides; whether listings span years is unknown.
- Office rents and prices in the same kvartals are a mechanism benchmark (type other), not an instrument.

## Sanity slope (descriptive OLS across kvartals, not a result)
ln rent on ln price by segment: flat (per m2, C1), flat_unit (per flat, C0), office (per m2); kvartals; "within geo_city x period x segment" = kvartals within year. No trims.

| level | comparison | beta_f_ols | beta_r_ols | product | N | n_areas | n_cells | periods | segment |
|---|---|---|---|---|---|---|---|---|---|
| kvartal | within geo_city x period x segment | 0.748 | 0.588 | 0.44 | 1451 | 82 | 19 | 2002-2020 | flat |
| kvartal | within geo_city x period x segment | 0.793 | 0.706 | 0.56 | 1451 | 82 | 19 | 2002-2020 | flat_unit |
| kvartal | within geo_city x period x segment | 0.248 | 0.293 | 0.073 | 1175 | 82 | 19 | 2002-2020 | office |

## Comparison with results/ledger/bg_sofiaplan.csv (PROTOCOL_V2, kvartals within year, t-2 IV)
| level | comparison | controls | noise_correction | period | beta_f | beta_r | product | N | reliability |
|---|---|---|---|---|---|---|---|---|---|
| 4 neighbourhood | kvartals within year (city) | C1 | IV other wave | 2002-2020 | 0.8059933550700251 | 0.9530964373210492 | 0.7681893952216804 | 1216 | 5 |
| 4 neighbourhood | kvartals within year (city) | C0 | IV other wave | 2002-2020 | 0.8424057689570309 | 1.015608648968262 | 0.8555545848935201 | 1221 | 4 |
| 4 neighbourhood | kvartals within year (city) | C1 | IV other wave | 2002-2020 | 0.8578545119663172 | 0.9481907837173916 | 0.8134097420168429 | 1245 | 4 |
| 4 neighbourhood | kvartals within year (city) | C2 | IV other wave | 2002-2020 | 0.7012786805221669 | 1.0135933770336163 | 0.7108114260321419 | 1216 | 4 |
| 4 neighbourhood | kvartals within year (city) | C1 | IV other wave | 2013-2020 | 0.7461084748758132 | 1.0022867847304415 | 0.7478146643434124 | 601 | 4 |
| 4 neighbourhood | kvartals within year (city) | C1 | IV other wave | 2002-2020 | 0.6646029437283277 | 0.7076564278225228 | 0.4703105450791215 | 907 | 4 |
| 4 neighbourhood | kvartals within year (city) | C1 | IV other wave | 2008-2012 | 0.7326921865365194 | 1.000919984154551 | 0.7333662517382963 | 365 | 4 |
| 4 neighbourhood | kvartals within year (city) | C1 | IV other wave | 2004-2007 | 1.0845211118361449 | 0.8173944649767356 | 0.8864815539652801 | 250 | 4 |
| 4 neighbourhood | kvartals within year (city) | C1 | none | 2002-2020 | 0.7709967251100689 | 0.7483893509692794 | 0.5770057387045644 | 1245 | 2 |
| 4 neighbourhood | kvartals within year (city) | C2 | none | 2002-2020 | 0.6251130792240468 | 0.6855745977521165 | 0.4285616478386128 | 1216 | 2 |
| 4 neighbourhood | kvartals within year (city) | C0 | none | 2002-2020 | 0.7907864661005823 | 0.8110863906239667 | 0.6413961405438031 | 1221 | 2 |
| 4 neighbourhood | kvartals within year (city) | C1 | none | 2002-2020 | 0.7213332941883536 | 0.7190682899213189 | 0.518687898315331 | 1216 | 2 |

The OLS rows above use all kvartal-years without trims; the ledger IV rows use p1/p99 trims and the t-2 own-value instrument.

## Problems
- Rent and price concepts are undocumented (recorded as asking, assumed); no counts behind the averages; licence not specified (registry needs_user).
- Currency not stated; EUR inferred from magnitudes (2008 median flat price 1,080 per m2). If the values were BGN, within-year slopes are unchanged (a constant factor), but levels and any cross-country comparison of levels would be off by 1.956.
- The planning-unit rung is not real (copies of kvartal values); kvartal populations are an equal split of the city total (std/geo), so the B1 assignment is approximate.
- No district (rayon) code: no within-district comparison; city is the only parent (B3/B4).
- Series ends in 2020.

## Open decisions
- Currency confirmation (EUR vs BGN) and asking vs transaction concept: both wait on the Sofiaplan reply (registry needs_user).
- Whether per-m2 (C1) or per-flat (C0) rows are the main Sofia rows (V2 ledger: C1 per m2 main; SPEC 11.7 now fixes per m2 as main).

## SPEC 11 conformance (rebuild 2026-11-14)
- Added fields x_main, x_row_role, period_block, flag_mixed_segment, x_pair_segment, flag_exclude_summary, tlag_A/B, tlag_method, tlag_n_A/B, x_lag_quarters (SPEC 11). No row added or removed; values unchanged.
- 11.12: flag_exclude_summary True on every row (concepts and currency undocumented until the publisher replies); concept_detail keeps "assumed; undocumented".
- 11.7: x_main True only for segment flat (per m2 on both sides); flat_unit rows role per_dwelling_alt; office and shop rows role other.
- 11.10: period_block all (no documented break). 11.2: no halves (tlag fields null). 11.11: x_lag_quarters 8 (two years, as the V2 t-2 instrument).

Rows by x_row_role x side:

| x_row_role | price | rent |
|---|---|---|
| main | 1459 | 1459 |
| other | 2458 | 4896 |
| per_dwelling_alt | 1459 | 1459 |

Rows by period_block x side:

| period_block | price | rent |
|---|---|---|
| all | 5376 | 7814 |

x_main cells by level (area x period; segment cells = area x period x segment with both sides):

| level | rent_area_periods | price_area_periods | both_sides_area_periods | both_sides_segment_cells | areas_both | periods_both |
|---|---|---|---|---|---|---|
| kvartal | 1459 | 1459 | 1451 | 1451 | 82 | 2002-2020 |

Sanity slope on x_main rows only (descriptive OLS):

| level | comparison | beta_f_ols | beta_r_ols | product | N | n_areas | n_cells | periods |
|---|---|---|---|---|---|---|---|---|
| kvartal | within geo_city x period x segment | 0.748 | 0.588 | 0.44 | 1451 | 82 | 19 | 2002-2020 |
| kvartal | period x segment effects only | 0.748 | 0.588 | 0.44 | 1451 | 82 | 19 | 2002-2020 |
