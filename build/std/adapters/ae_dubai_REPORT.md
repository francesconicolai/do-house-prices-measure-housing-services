# Adapter report: ae_dubai

Adapter version 1.0 (2026-11-15); built 2026-11-15 08:11. Script `std/adapters/ae_dubai.py`. Records `D:/Housing Analysis/STD_20261114/records/ae_dubai.parquet` (5,903,235 rows) and `ae_dubai_meta.json`. Raw files and provenance: `D:/Housing Data/ae_dubai/raw/ejari_20261115/SOURCE.md`, `MANIFEST_20261115.tsv`. Overlap checks: `data_registry/_scripts/ae_dubai_overlap.py` (run with `py -I`).

## Sources, provenance and licences

- `D:/Housing Data/ae_dubai/raw/ejari_20261115/github_bulk/rent_contracts_20260226.parquet` sha256 `72d347b23f123166b622bc88406d3b2dda8e973ac8e5440e94f61161d47c7715`
- `D:/Housing Data/ae_dubai/raw/ejari_20261115/historical_sales/dld_sales_transactions.parquet` sha256 `8294c3dd83dde2e16e64eaf1ef155a1ad14ec16b6b39384561777afb8425417e`

- Rents: Ejari contract snapshot of 2026-02-26 republished on GitHub (dataengineergaurav/rental-market-dynamics-dubai, release-2026-02-26). A third-party mirror of DLD Ejari open data; the mirror states no licence of its own. DLD open data were published on Dubai Pulse under CC BY 4.0.
- Sales: Hugging Face dataset dubairealestatedata/dubai-real-estate-sales-transactions (export of 2026-11-02, methodology 2.1), CC BY 4.0; attribution "Dubai Real Estate Data (dubairealestatedata.com), based on Dubai Land Department open data". Not affiliated with DLD.
- Not used: github_monthly (2026 JSONL, 913,083 rows) and github_daily (60 CSVs, overlapping windows): no contract number, no property count, no tenant type (SPEC 12.7). huggingface/Rent_Contracts.csv (archived 2023-2025 subset of the same register). kaggle_2024/dld_2024.zip (Kaggle licence "Other"; transactions truncated at 1,048,575 rows ending 2022-09; 786,475 sales rows, 780,751 of whose ids are in the historical sales file). dld_transactions_2026-01-01_2026-10-25.csv and dld_browser_20261113/transactions-2026-11-14.csv (DLD 2026 vintages; monthly sale counts within 1 percent of the historical file except the first days of November; transaction numbers use a different format, so no id-level join). See SPEC 12.8.

## Rows

| side | concept | type | rows | objects | rows in cell objects | first | last |
|---|---|---|---:|---:|---:|---|---|
| price | transaction | flat | 381,372 | 157,818 | 235,462 | 2007-04 | 2026-11 |
| price | transaction | house | 82,150 | 53,555 | 29,819 | 1993-01 | 2026-11 |
| rent | contract_new | flat | 2,236,517 | 1,615,417 | 632,528 | 2010-01 | 2027-01 |
| rent | contract_new | house | 294,945 | 181,123 | 116,371 | 2010-01 | 2026-07 |
| rent | contract_stock | flat | 2,580,169 | 2,232,344 | 356,419 | 2010-03 | 2027-02 |
| rent | contract_stock | house | 328,082 | 243,859 | 86,232 | 2010-06 | 2027-02 |

Rent rows by flag (main concept contract_new):

| company tenant | lease < 330 days | rows |
|---|---|---:|
| False | False | 1,908,716 |
| False | True | 41,880 |
| True | False | 571,244 |
| True | True | 9,622 |

Rows by year:

| year | price | rent new | rent renewal |
|---|---:|---:|---:|
| 1993 | 1 | 0 | 0 |
| 1997 | 4 | 0 | 0 |
| 1998 | 354 | 0 | 0 |
| 1999 | 319 | 0 | 0 |
| 2000 | 397 | 0 | 0 |
| 2001 | 716 | 0 | 0 |
| 2002 | 1,030 | 0 | 0 |
| 2003 | 1,063 | 0 | 0 |
| 2004 | 1,308 | 0 | 0 |
| 2005 | 1,021 | 0 | 0 |
| 2006 | 779 | 0 | 0 |
| 2007 | 4,375 | 0 | 0 |
| 2008 | 14,775 | 0 | 0 |
| 2009 | 22,473 | 0 | 0 |
| 2010 | 16,680 | 6,707 | 198 |
| 2011 | 17,418 | 33,962 | 4,668 |
| 2012 | 21,317 | 80,905 | 25,946 |
| 2013 | 34,428 | 136,027 | 74,855 |
| 2014 | 25,988 | 131,920 | 127,342 |
| 2015 | 16,558 | 115,427 | 161,318 |
| 2016 | 13,765 | 111,993 | 177,287 |
| 2017 | 13,927 | 144,566 | 174,507 |
| 2018 | 9,922 | 173,067 | 177,608 |
| 2019 | 11,015 | 184,933 | 188,990 |
| 2020 | 12,457 | 199,741 | 193,443 |
| 2021 | 23,506 | 257,816 | 204,407 |
| 2022 | 32,385 | 240,786 | 274,281 |
| 2023 | 41,143 | 222,735 | 331,460 |
| 2024 | 46,891 | 223,730 | 364,942 |
| 2025 | 48,706 | 233,703 | 370,807 |
| 2026 | 28,801 | 33,443 | 56,159 |
| 2027 | 0 | 1 | 33 |

## Dropped and kept rows (in order of application)

- dropped, rent: duplicate contract_id + line_number (SPEC 10.7): 0
- dropped, rent: usage not Residential: 2,852,659
- dropped, rent: property type not a dwelling (Flat, Studio, Penthouse, Villa, Complex Villas): 1,221,826
- dropped, rent: contract covers more than one property (no_of_prop != 1; SPEC 10.16): 284,394
- dropped, rent: start date missing or before 2010 (sparse): 21
- dropped, rent: start date more than a year after the 2026-02-26 snapshot (erroneous future date): 40
- dropped, rent: end date missing or not after start: 0
- dropped, rent: annual amount missing or non-positive: 32
- dropped, rent: registration type not New/Renew: 0
- dropped, price: duplicate transaction_id (SPEC 10.7): 0
- dropped, price: off-plan (pre-registration) sale (SPEC 12.8): 645,909
- dropped, price: usage not Residential: 154,384
- dropped, price: not a flat or villa (land, whole building, hotel unit, office, other sub-types; SPEC 10.16): 71,949
- dropped, price: procedure not an outright sale (lease to own, development registration, adding land, ...): 46,792
- dropped, price: publisher quality flag (price floor, area range, missing core, bad date): 292
- dropped, price: price, area or date missing/non-positive: 0
- rent_rows_read: 9798685
- rent_annual_vs_prorated_contract_within_5pct: 0.9585996540626316
- rent_annual_equals_contract_amount: 0.9224874547609405
- rent_lease_days_quantiles_1_25_50_75_99: [99.0, 364.0, 364.0, 365.0, 578.0]
- rent_rows_by_reg_type: {'Renew': 2908251, 'New': 2531462}
- rent_company_tenant_share: 0.2003633279917525
- rent_tenant_type_missing_share: 0.02423344761019561
- rent_short_lease_share: 0.03181877426253922
- rent_with_project_name_share: 0.21918270320511396
- rent_in_cell_objects_share: 0.21904648278319094
- rent_start_after_snapshot_kept: 6858
- price_rows_read: 1382848
- price_with_project_name_share: 0.6141132459732224
- price_in_cell_objects_share: 0.5723158771320455
- price_psf_outlier_bit_kept: 7181
- price_rows_by_procedure: {'Sell': 372200, 'Delayed Sell': 68329, 'none (2026 ready)': 20776, 'Sale On Payment Plan': 2217}

## Geography and bands

- `geo_project`: 25.0% filled, 1,612 units
- `geo_area`: 100.0% filled, 188 units
- `geo_emirate`: 100.0% filled, 1 units
- DLD areas with both rent and price records: 121

Bands: {'field_map': {'project': 'geo_project', 'area': 'geo_area', 'emirate': 'geo_emirate'}, 'B1': 'no admin level supplies a code', 'B2': 'no admin level supplies a code', 'B3': 'no admin level supplies a code', 'B4': "filled from ['project', 'area', 'emirate']; 1.000 of rows have a code", 'B5': 'no admin level supplies a code'}. value_real: no CPI file std/cpi/ARE.csv; value_real left null.

## Same-object pairs and instruments (counted here; the engine forms its own)

- New-lease rent records with a ready sale of the same cell (area x project x class x rooms x band) within 365 days: 580,700 records (523,383 flat, 57,317 house; 359,619 standard, 221,081 company or short), 9,173 cells, 131,136 distinct sales. Keeping one rent per sale (the nearest, engine rule) leaves 131,136 pairs.
- With a price instrument (another sale of the cell > 365 days from both pair dates): 561,671; with a rent instrument (another standard new lease of the cell >= 180 days away): 568,734.
- Instruments are other units of the same cell (no unit identifier on either side).

## Descriptive OLS slope within cells (sanity check, not a result)

ln annual rent on ln price of the nearest-date same-cell sale within 365 days, rent-record level, standard new leases, no trims, no instrument.

| cell | sample | controls | slope | N | cells |
|---|---|---|---:|---:|---:|
| area x quarter | pooled | C0 | 0.629 | 359,542 | 2,149 |
| area x quarter | pooled | C1 | 0.324 | 359,542 | 2,149 |
| area x quarter | pooled | C2 | 0.290 | 359,542 | 2,149 |
| area x quarter | flat | C0 | 0.606 | 326,571 | 1,942 |
| area x quarter | flat | C1 | 0.313 | 326,571 | 1,942 |
| area x quarter | flat | C2 | 0.285 | 326,571 | 1,942 |
| area x quarter | house | C0 | 0.399 | 32,901 | 587 |
| area x quarter | house | C1 | 0.247 | 32,901 | 587 |
| area x quarter | house | C2 | 0.161 | 32,901 | 587 |

## Comparison with earlier ledgers

No earlier Dubai ledger or script exists (`results/ledger/`, `intl/` searched for Dubai, Ejari, DLD on 2026-11-15): no comparison.

## Notes and decisions

1. Object = DLD area x project x class x rooms x floor-area band (a matched cell). Rented and sold units are in general different units of the cell; pairs and instruments are cell-level, not unit-level. Exact floor areas exist on both sides (Ejari actual_area, DLD procedure area); flat medians agree by rooms (1 bedroom 73 m2 on both sides; studio 42 vs 40; 2 bedrooms 112 vs 120).
2. Only about a quarter of new leases carry a project name, so most rents are area-only records (object = record; SPEC 11.16) that enter E3/E4 but never same-object pairs. Rent-side villa areas include plot-like values (5th percentile 1 m2), so villa cells are noisier than flat cells.
3. Main rent concept contract_new (Ejari New). Renewals (Renew) are contract_stock with flag_renewal and enter only the separate renewal rows from `std/engine_concept_rows.py` (SPEC 10.12, 12.7).
4. Company tenants (Ejari tenant type Authority, about a fifth of residential leases) are company lets and leases under 330 days are short lets: both flag_nonstandard_let (SPEC 10.13, 12.9), so they form the flagged group, not the main row.
5. Off-plan sales are excluded entirely (SPEC 12.8): an off-plan price is for future delivery of a unit not yet built. An off-plan sensitivity would need its own records set; not run.
6. Rent annual_amount equals contract_amount pro-rated to a year in almost all leases (see counts); it is the rent used.
7. No area populations and no AED CPI file: E1/E2/E3 are by admin level only and value_real is null (std/geo/NEEDS_USER_POP.md, std/cpi/SOURCES.md).
8. Multi-unit sales: the historical sales file keeps one row per transaction_id; in the 2026 DLD vintage only 26 of 139,465 sale transactions span two rows, so multi-unit sales cannot be screened by count but are rare.

## Note added 2026-11-15 (after the engine run; not regenerated by the adapter)
- Engine (std/ledger/ae_dubai.csv, 276 engine rows + 162 renewal rows from `std/engine_concept_rows.py ae_dubai contract_stock`): 131,136 same-object pairs (one rent per sale). Headline type flat, standard new leases, C2, DLD area x quarter: E1 previous-sale IV 0.661 [0.584, 0.717], N 53,257, 49 clusters, F 137; E2 forward 0.670, reverse 1.156, product 0.775 [0.675, 0.852], N 68,008, 50 clusters, F 104 / 66; E1b 0.605 (previous sale, N 260,818). Independent check (`std/checks/check_ae_dubai.py`): 15 of 15 statistics agree to 4 decimals with identical N.
- Fewer than 100 area clusters (49-54): the engine adds object-clustered SEs in the notes (SPEC 10.2). Emirate-level E1/E2 rows have one cluster and degenerate intervals; do not quote them.
- House rows are weak: first-stage F 0.9-1.5 (E1 IV 1.10, OLS 0.13). Rent-side villa areas are unreliable (note 2), so villa cells mix sizes. Do not quote house IV rows.
- E3 and E4 are not estimable: the only level above the DLD area is the emirate (one unit), and the micro E3/E4 code clusters on the parent (or the next level up for year-effects-only rows), so every comparison has a single cluster and is skipped as 'too few cells'. The area-record path already falls back to the unit itself when the cluster level has one unit (fix pass 2026-11-15); the micro path does not. Needs either that fallback in `std/engine.py` (run_e3_e4_sample and the E4 block) or an official intermediate level (Dubai Municipality sectors) mapped to DLD areas.
