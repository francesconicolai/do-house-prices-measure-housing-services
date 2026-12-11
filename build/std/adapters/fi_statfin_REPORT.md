# fi_statfin adapter report (Tier 3 area records, 14 November 2026)

Statistics Finland postal-code rents of non-subsidised rental flats (asvu 13eb, stock rents, benefit-selected) and prices of old flats in housing companies (ashi 13mu), plus the 2025 successor rent tables 15fa and 15fc. Adapter `std/adapters/fi_statfin.py` version 1.0 (2026-11-14); records `D:/Housing Analysis/STD_20261114/records/fi_statfin.parquet` (sha256 ee4d6b0f584be23f...). Format: coordinator area-record format (SPEC section 2 area record, extended: value_log canonical, statistic named, n_underlying, half_A/half_B, geo_ and band codes).

## Sources

| file | bytes | sha256 |
|---|---|---|
| statfinpas_asvu_pxt_13eb_2025q4.csv.gz | 1091242 | 1e5f0909182e30eb... |
| 13mu.csv.gz | 1479923 | 7304a490ca02d425... |
| 15fa.csv.gz | 248822 | 0902a56ae3f13e12... |
| 15fc.csv.gz | 20664 | da81875ebfe43505... |
| kunta_maakunta_2024.json | 476245 | 3194603e67dde8ad... |
| statfin_11ra_population_2015_2025.json | 61867 | 83017c2901a5261c... |

## Rows

| side | concept | source | segment | area_level | rows | periods | first | last | areas |
|---|---|---|---|---|---|---|---|---|---|
| price | transaction | ashi13mu | flat_r1 | postal_code | 5951 | 17 | 2009 | 2025 | 564 |
| price | transaction | ashi13mu | flat_r2 | postal_code | 8492 | 17 | 2009 | 2025 | 667 |
| price | transaction | ashi13mu | flat_r3p | postal_code | 7268 | 17 | 2009 | 2025 | 598 |
| price | transaction | ashi13mu | terraced | postal_code | 12253 | 17 | 2009 | 2025 | 1006 |
| rent | contract_new | asvu15fa_new | flat_all | municipality | 189 | 7 | 2025Q1 | 2026Q3 | 27 |
| rent | contract_new | asvu15fa_new | flat_all | municipality_subarea | 252 | 7 | 2025Q1 | 2026Q3 | 36 |
| rent | contract_new | asvu15fa_new | flat_all | national | 7 | 7 | 2025Q1 | 2026Q3 | 1 |
| rent | contract_new | asvu15fa_new | flat_all | region | 126 | 7 | 2025Q1 | 2026Q3 | 18 |
| rent | contract_new | asvu15fa_new | flat_r1 | municipality | 182 | 7 | 2025Q1 | 2026Q3 | 26 |
| rent | contract_new | asvu15fa_new | flat_r1 | municipality_subarea | 248 | 7 | 2025Q1 | 2026Q3 | 36 |
| rent | contract_new | asvu15fa_new | flat_r1 | national | 7 | 7 | 2025Q1 | 2026Q3 | 1 |
| rent | contract_new | asvu15fa_new | flat_r1 | region | 119 | 7 | 2025Q1 | 2026Q3 | 17 |
| rent | contract_new | asvu15fa_new | flat_r2 | municipality | 188 | 7 | 2025Q1 | 2026Q3 | 27 |
| rent | contract_new | asvu15fa_new | flat_r2 | municipality_subarea | 251 | 7 | 2025Q1 | 2026Q3 | 36 |
| rent | contract_new | asvu15fa_new | flat_r2 | national | 7 | 7 | 2025Q1 | 2026Q3 | 1 |
| rent | contract_new | asvu15fa_new | flat_r2 | region | 125 | 7 | 2025Q1 | 2026Q3 | 18 |
| rent | contract_new | asvu15fa_new | flat_r3p | municipality | 173 | 7 | 2025Q1 | 2026Q3 | 26 |
| rent | contract_new | asvu15fa_new | flat_r3p | municipality_subarea | 217 | 7 | 2025Q1 | 2026Q3 | 33 |
| rent | contract_new | asvu15fa_new | flat_r3p | national | 7 | 7 | 2025Q1 | 2026Q3 | 1 |
| rent | contract_new | asvu15fa_new | flat_r3p | region | 116 | 7 | 2025Q1 | 2026Q3 | 17 |
| rent | contract_stock | asvu13eb | flat_r1 | postal_code | 18565 | 44 | 2015Q1 | 2025Q4 | 517 |
| rent | contract_stock | asvu13eb | flat_r2 | postal_code | 18227 | 44 | 2015Q1 | 2025Q4 | 547 |
| rent | contract_stock | asvu13eb | flat_r3p | postal_code | 7139 | 44 | 2015Q1 | 2025Q4 | 313 |
| rent | contract_stock | asvu13eb_annual | flat_r1 | postal_code | 4945 | 11 | 2015 | 2025 | 517 |
| rent | contract_stock | asvu13eb_annual | flat_r2 | postal_code | 4964 | 11 | 2015 | 2025 | 547 |
| rent | contract_stock | asvu13eb_annual | flat_r3p | postal_code | 2150 | 11 | 2015 | 2025 | 313 |
| rent | contract_stock | asvu15fa | flat_all | municipality | 189 | 7 | 2025Q1 | 2026Q3 | 27 |
| rent | contract_stock | asvu15fa | flat_all | municipality_subarea | 252 | 7 | 2025Q1 | 2026Q3 | 36 |
| rent | contract_stock | asvu15fa | flat_all | national | 7 | 7 | 2025Q1 | 2026Q3 | 1 |
| rent | contract_stock | asvu15fa | flat_all | region | 126 | 7 | 2025Q1 | 2026Q3 | 18 |
| rent | contract_stock | asvu15fa | flat_r1 | municipality | 189 | 7 | 2025Q1 | 2026Q3 | 27 |
| rent | contract_stock | asvu15fa | flat_r1 | municipality_subarea | 252 | 7 | 2025Q1 | 2026Q3 | 36 |
| rent | contract_stock | asvu15fa | flat_r1 | national | 7 | 7 | 2025Q1 | 2026Q3 | 1 |
| rent | contract_stock | asvu15fa | flat_r1 | region | 126 | 7 | 2025Q1 | 2026Q3 | 18 |
| rent | contract_stock | asvu15fa | flat_r2 | municipality | 189 | 7 | 2025Q1 | 2026Q3 | 27 |
| rent | contract_stock | asvu15fa | flat_r2 | municipality_subarea | 252 | 7 | 2025Q1 | 2026Q3 | 36 |
| rent | contract_stock | asvu15fa | flat_r2 | national | 7 | 7 | 2025Q1 | 2026Q3 | 1 |
| rent | contract_stock | asvu15fa | flat_r2 | region | 126 | 7 | 2025Q1 | 2026Q3 | 18 |
| rent | contract_stock | asvu15fa | flat_r3p | municipality | 189 | 7 | 2025Q1 | 2026Q3 | 27 |
| rent | contract_stock | asvu15fa | flat_r3p | municipality_subarea | 252 | 7 | 2025Q1 | 2026Q3 | 36 |
| rent | contract_stock | asvu15fa | flat_r3p | national | 7 | 7 | 2025Q1 | 2026Q3 | 1 |
| rent | contract_stock | asvu15fa | flat_r3p | region | 126 | 7 | 2025Q1 | 2026Q3 | 18 |
| rent | contract_stock | asvu15fa_subsidised | flat_all | municipality | 189 | 7 | 2025Q1 | 2026Q3 | 27 |
| rent | contract_stock | asvu15fa_subsidised | flat_all | municipality_subarea | 252 | 7 | 2025Q1 | 2026Q3 | 36 |
| rent | contract_stock | asvu15fa_subsidised | flat_all | national | 7 | 7 | 2025Q1 | 2026Q3 | 1 |
| rent | contract_stock | asvu15fa_subsidised | flat_all | region | 126 | 7 | 2025Q1 | 2026Q3 | 18 |
| rent | contract_stock | asvu15fa_subsidised | flat_r1 | municipality | 189 | 7 | 2025Q1 | 2026Q3 | 27 |
| rent | contract_stock | asvu15fa_subsidised | flat_r1 | municipality_subarea | 252 | 7 | 2025Q1 | 2026Q3 | 36 |
| rent | contract_stock | asvu15fa_subsidised | flat_r1 | national | 7 | 7 | 2025Q1 | 2026Q3 | 1 |
| rent | contract_stock | asvu15fa_subsidised | flat_r1 | region | 126 | 7 | 2025Q1 | 2026Q3 | 18 |
| rent | contract_stock | asvu15fa_subsidised | flat_r2 | municipality | 189 | 7 | 2025Q1 | 2026Q3 | 27 |
| rent | contract_stock | asvu15fa_subsidised | flat_r2 | municipality_subarea | 252 | 7 | 2025Q1 | 2026Q3 | 36 |
| rent | contract_stock | asvu15fa_subsidised | flat_r2 | national | 7 | 7 | 2025Q1 | 2026Q3 | 1 |
| rent | contract_stock | asvu15fa_subsidised | flat_r2 | region | 126 | 7 | 2025Q1 | 2026Q3 | 18 |
| rent | contract_stock | asvu15fa_subsidised | flat_r3p | municipality | 189 | 7 | 2025Q1 | 2026Q3 | 27 |
| rent | contract_stock | asvu15fa_subsidised | flat_r3p | municipality_subarea | 238 | 7 | 2025Q1 | 2026Q3 | 34 |
| rent | contract_stock | asvu15fa_subsidised | flat_r3p | national | 7 | 7 | 2025Q1 | 2026Q3 | 1 |
| rent | contract_stock | asvu15fa_subsidised | flat_r3p | region | 126 | 7 | 2025Q1 | 2026Q3 | 18 |
| rent | contract_stock | asvu15fc | flat_r1 | municipality | 105 | 7 | 2025Q1 | 2026Q3 | 15 |
| rent | contract_stock | asvu15fc | flat_r1 | municipality_subarea | 238 | 7 | 2025Q1 | 2026Q3 | 34 |
| rent | contract_stock | asvu15fc | flat_r2 | municipality | 105 | 7 | 2025Q1 | 2026Q3 | 15 |
| rent | contract_stock | asvu15fc | flat_r2 | municipality_subarea | 238 | 7 | 2025Q1 | 2026Q3 | 34 |
| rent | contract_stock | asvu15fc | flat_r3p | municipality | 105 | 7 | 2025Q1 | 2026Q3 | 15 |
| rent | contract_stock | asvu15fc | flat_r3p | municipality_subarea | 237 | 7 | 2025Q1 | 2026Q3 | 34 |

Total rows 97,774. Exact duplicates dropped: 0.

## Dropped rows by reason

| reason | rows |
|---|---|
| 13eb postal code x rooms x quarter cells without a rent | 0 |
| 13mu postal code x type x year cells without a price (suppressed or no sales) | 26128 |
| 15fa funding total rows (mix of non-subsidised and subsidised) | 2380 |
| 15fa area-groups (Greater Helsinki, rest of country, satellite municipalities) area x funding x rooms x quarter | 168 |
| 15fa asvu_keskineliovuokra cells without a value | 0 |
| 15fa asvu_keskineliovuokra_u cells without a value | 2364 |
| 15fc cells without a median | 0 |
| (kept) postal-code rows whose municipality name has no KU code | 39 |

## Area x period cells by level (all sources)

| level | rent_area_periods | price_area_periods | both_sides_area_periods | both_sides_segment_cells | areas_both | periods_both |
|---|---|---|---|---|---|---|
| municipality | 189 | 0 | 0 | 0 | 0 |  |
| municipality_subarea | 252 | 0 | 0 | 0 | 0 |  |
| national | 7 | 0 | 0 | 0 | 0 |  |
| postal_code | 26411 | 14315 | 5452 | 9698 | 575 | 2015-2025 |
| region | 126 | 0 | 0 | 0 | 0 |  |

## Bands

| band | how |
|---|---|
| field_map | {'postal_code': 'geo_postal_code', 'municipality': 'geo_municipality', 'region': 'geo_region', 'national': 'geo_national'} |
| B1 | filled from ['postal_code', 'municipality']; 0.962 of rows have a code |
| B2 | no admin level supplies a code |
| B3 | no admin level supplies a code |
| B4 | filled from ['postal_code', 'municipality', 'region']; 0.999 of rows have a code |
| B5 | filled from ['postal_code', 'municipality', 'region', 'national']; 1.000 of rows have a code |

## Instruments

- Split halves: impossible (published cell means only; no microdata).
- Other-period lags of the same postal code x rooms: yes (V2 ledger used t-2 and t-4 years). Stock rents: continuing tenancies enter several years, so lagged rents share tenancies and the rent-side lag is not an independent measurement (beta_r biased down, as the registry notes).
- No alternative price measure at postal-code level other than terraced houses (different segment).

## Sanity slope (descriptive OLS, not a result)

| level | comparison | beta_f_ols | beta_r_ols | product | N | n_areas | n_cells | periods |
|---|---|---|---|---|---|---|---|---|
| postal_code | within geo_municipality x period x segment | 0.206 | 2.747 | 0.566 | 8243 | 444 | 1337 | 2015-2025 |
| postal_code | period x segment effects only | 0.347 | 2.311 | 0.803 | 9698 | 519 | 33 | 2015-2025 |
| postal_code | within geo_municipality x period x segment (rooms pooled into one segment; mean of room cells) | 0.198 | 2.163 | 0.429 | 4236 | 453 | 614 | 2015-2025 |
| postal_code | period x segment effects only (rooms pooled into one segment; mean of room cells) | 0.371 | 2.087 | 0.774 | 4861 | 529 | 11 | 2015-2025 |

Rent = asvu13eb_annual (12 x mean rent per m2, n-weighted over quarters), price = 13mu mean price per m2 of old flats, matched on postal code x rooms (1, 2, 3+) x year, 2015-2025, no trims, no weights, no instrument.

## Comparison with results/ledger/fi_statfin.csv

| level | comparison | controls | noise_correction | period | beta_f | beta_r | product | N | reliability |
|---|---|---|---|---|---|---|---|---|---|
| 3 small area | postal codes within municipality x year x rooms | C2 | IV other wave | 2017-2025 | 0.22 | 3.002 | 0.661 | 5699 | 6 |
| 3 small area | postal codes within municipality x year x rooms | C2 | none | 2017-2025 | 0.208 | 2.969 | 0.616 | 5699 | 5 |
| 3 small area | postal codes within municipality x year x rooms | C2 | IV other wave | 2017-2025 | 0.226 | 2.965 | 0.669 | 5699 | 5 |
| 3 small area | postal codes within municipality x year x rooms | C2 | IV other wave | 2017-2025 | 0.22 | 3.179 | 0.7 | 4318 | 5 |
| 3 small area | postal codes within municipality x year (rooms pooled) | C1 | IV other wave | 2017-2025 | 0.331 | 1.2 | 0.398 | 6594 | 5 |
| 3 small area | postal codes within municipality x year, 2 rooms | C2 | IV other wave | 2017-2025 | 0.234 | 2.94 | 0.689 | 2617 | 5 |
| 3 small area | postal codes within municipality x year x rooms | C2 | IV other wave | 2017-2025 | 0.229 | 2.991 | 0.685 | 5770 | 5 |
| 3 small area | postal codes, year x rooms effects only (national) | C2 | IV other wave | 2017-2025 | 0.359 | 2.285 | 0.82 | 6766 | 5 |
| 3 small area | postal codes within municipality x year x rooms | C2 | IV other wave | 2022-2025 | 0.216 | 3.303 | 0.713 | 2478 | 5 |
| 5 city | municipalities, year x rooms effects only (national) | C2 | IV other wave | 2017-2025 | 0.356 | 2.112 | 0.753 | 1986 | 5 |
| 3 small area | postal codes within municipality x year x rooms | C2 | IV other wave | 2017-2021 | 0.224 | 2.744 | 0.615 | 3221 | 5 |
| 3 small area | postal codes within municipality x year, 1 rooms | C2 | IV other wave | 2017-2025 | 0.235 | 3.088 | 0.726 | 2062 | 5 |

The V2 ledger rows use fi_matched_panel.csv (same 13eb and 13mu inputs, same annual weighting), p1/p99 trims and t-2 own-lag instruments; the sanity OLS rows here use all matched cells untrimmed.

## Problems
- Benefit-selected stock rents (13eb): rents of privately owned flats come from the Kela general housing-allowance
  register plus the largest rental companies; flag_benefit_selected = True and concept_detail 'benefit-selected'.
  These rows must not be pooled with market contract rents in summary rows (SPEC 10.15 by analogy).
- 13eb counts are numbers of flats in each quarter; continuing tenancies are counted every quarter, so summing over
  quarters overstates distinct tenancies. Annual rows carry the mean quarterly count.
- Prices are means per m2 (not medians), old flats in housing companies only; no detached houses at postal-code level.
- 13eb ends 2025Q4. The successor tables (15fa, 15fc) cover 44 areas (municipalities, city sub-areas, regions,
  national) from 2025Q1 and do not overlap 13mu geography (postal codes), so they have no price partner in this
  dataset; they are kept as separate sources. 15fa new-contract rents (contract_new) are the only new-lease rents.
- 15fa/15fc '049' is Espoo-Kauniainen combined and is coded to Espoo's KU049; city sub-areas ('091_1') have no
  std/geo level, population or band.
- Postal-code parents: units table first, else the municipality name in the table label mapped through the
  Statistics Finland 2024 correspondence (current municipalities; earlier mergers follow the 2022 postal labels).

## Open decisions
- Whether the 15fa rent tables (from 2025) carry the same benefit selection as 13eb (Statistics Finland documentation
  not read in this step); they are not flagged benefit-selected here.
- Whether the Tier 3 path uses quarterly 13eb rows or the annual means (prices are annual only).
- Whether terraced-house prices (segment terraced) enter any comparison (no rent partner).

## SPEC 11 conformance (rebuild 2026-11-14)

- Added SPEC 11 fields to every row: x_main, x_row_role, period_block (all), flag_mixed_segment (False), x_pair_segment (= segment), flag_exclude_summary (False), tlag_A/B, tlag_method, tlag_n_A/B (null), x_lag_quarters (null; annual data).
- x_main True, role 'main': asvu13eb_annual rents (flag_benefit_selected True, concept_detail benefit-selected; the reliability cap is applied downstream, 11.5) and ashi13mu flat prices (segments flat_r1, flat_r2, flat_r3p, kept as segments, 11.6).
- x_main False: asvu13eb quarterly rows ('quarterly_alt'; prices are annual, 11.12); 15fa stock, 15fa new-contract and 15fc rows ('successor_tables_separate', 11.12, until their selection is documented); 15fa government-subsidised rows ('flagged_social', flag_social True); terraced-house prices ('other', no rent partner).
- half_A/half_B remain null; no time halves. Row count unchanged.

Rows by x_row_role x side x x_main:

| x_row_role | side | x_main | rows |
|---|---|---|---|
| flagged_social | rent | False | 2282 |
| main | price | True | 21711 |
| main | rent | True | 12059 |
| other | price | False | 12253 |
| quarterly_alt | rent | False | 43931 |
| successor_tables_separate | rent | False | 5538 |

x_main cells (area x period) by level:

| level | rent_area_periods | price_area_periods | both_sides_area_periods | both_sides_segment_cells | areas_both | periods_both |
|---|---|---|---|---|---|---|
| postal_code | 5556 | 8989 | 4861 | 9698 | 529 | 2015-2025 |

Sanity slope on x_main rows only (descriptive OLS, not a result):

| level | comparison | beta_f_ols | beta_r_ols | product | N | n_areas | n_cells | periods |
|---|---|---|---|---|---|---|---|---|
| postal_code | within geo_municipality x period x segment | 0.206 | 2.747 | 0.566 | 8243 | 444 | 1337 | 2015-2025 |
| postal_code | period x segment effects only | 0.347 | 2.311 | 0.803 | 9698 | 519 | 33 | 2015-2025 |

Rent = asvu13eb_annual, price = 13mu flats, postal code x rooms x year; same definitions as above.
