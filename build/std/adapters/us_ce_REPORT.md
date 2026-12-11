# Adapter report: us_ce (14 November 2026, adapter 1.0 (2026-11-14))

Adapter `std/adapters/us_ce.py`, config `std/configs/us_ce.json`. Records `D:\Housing Analysis\STD_20261114\records\us_ce.parquet` (529,554 rows, sha256 586aef9689e1...), meta `us_ce_meta.json`.
Validated with `std/common.py` `validate_records`: errors none. Warnings: rent: n 271,478, median value_nominal 15,600; price: n 258,076, median value_nominal 225,000.

## Sources
- `D:/Housing Data/us_bls_ce/raw/zips/intrvw05.zip` ... `intrvw25.zip` (21 annual Interview PUMD releases; bytes and SHA-256 of each in the meta file, matching `SHA256SUMS.txt`). The FMLI, OPB and OPI CSVs were extracted read-only to `D:\Housing Analysis\STD_20261114\raw_extract\us_ce` (the zips and `raw/extracted/` were not touched).
- Quarter files used: the non-`x` FMLI file of every quarter 2005Q2-2026Q1, plus `fmli051x` for 2005Q1 (no release carries 2005Q1 without the `x`). 0 rows repeating an already-read NEWID dropped. FMLI rows read: 510,860.
- Note: `fmli254.csv` (2025Q4) is about a third of the size of the other quarter files (4.5 MB against 14 MB); counts per quarter below show it.

## Harmonisation
- Object: the CU's home, `object_id` = CUID (a CUID whose interviews are more than 15 months apart is split into spells; CU ids recur across decades). Unit of observation: one CU-interview. `wave` = interview number (last digit of NEWID).
- Owners: CUTENURE 1-3. Renters (CUTENURE 4) are not in the records: they have no value, and their rent is a quarterly expenditure, not a dwelling rent question (registry).
- Rent: concept `owner_hypothetical`, 12 x FMLI RENTEQVX. Kept only when reported (FMLI RENT_QVX not T; OPI RNTEQVX_ not T/F/V) and at least USD 50 a month.
- Price: concept `self_report`, PROPVALX of the home (OWNYI or OWNYB = 100, ALCNO = 0), OPI where present (2007 on), else OPB (2005-2007). Kept only with flag D (not topcoded, not imputed) and at least USD 5,000.
- Carried-forward values: before 2007Q2 the value was collected at the bounding interview and carried forward, so only the CU's first PUMD interview before 2007Q2 keeps a price record (`x_value_carried_forward` = True on those records); later carried-forward copies are dropped and counted. Rent records of every interview are kept. Effect: in 2005Q1-2007Q1 the engine forms one pair per CU and the price record cannot serve as another-wave instrument of itself.
- Geography: `geo_psu` (PSU code as published: 4-digit codes 2006-2014 in `geo_psu_2006`, S-codes from 2015 in `geo_psu_2020`), `geo_state` (2-digit FIPS), `geo_census_region`, `geo_national`. `geo_fine` = PSU if identified, else state x urban/rural, else region x population size x urban/rural (the ledger's finest cell; not a geographic unit). Suppressed codes are never a category. Rent records by finest level: {"state x urban": 140375, "PSU": 96491, "region x popsize x urban": 29275, "none": 5337}.
- Bands: from `std/geo/us_ce_units.parquet`: B4 = state, B5 = national. No B1-B3 level (PSUs are metros of 0.4-20 million).
- Type: BUILDING 01-04 `house`, 05-08 `flat`, 09-11 `other`. Between April 2013 and July 2015 code 11 also includes single-family detached houses (dictionary), so `other` is inflated in those quarters.
- Traits: `bedrooms` (BEDROOMQ, top 5), `rooms` (ROOMSQ, top 10; not in the 2024-25 files), `built_year` (YRBUILT to 2010, BUILT from 2011, flag D), filled within CU. Control fields: `building` (BUILDING code), `rooms_c`, `baths_c`, `half_c`, `units_in_structure` (UNISTRQ), `built_band`, `condo_coop` (OPB PROPTYPE), all categorical with a missing category.
- Weight: FINLWT21. Cluster: record field `cluster` = the CU (see Decisions). value_real: `std/cpi/USA.csv`.

## Rows
| side | concept | type | n |
|---|---|---|---|
| price | self_report | flat | 8,864 |
| price | self_report | house | 217,752 |
| price | self_report | other | 31,454 |
| price | self_report | nan | 6 |
| rent | owner_hypothetical | flat | 9,536 |
| rent | owner_hypothetical | house | 228,774 |
| rent | owner_hypothetical | other | 33,157 |
| rent | owner_hypothetical | nan | 11 |

Rows by year and side:
| year | price | rent |
|---|---|---|
| 2005 | 9,168 | 18,318 |
| 2006 | 4,859 | 16,154 |
| 2007 | 11,879 | 14,121 |
| 2008 | 14,837 | 14,454 |
| 2009 | 14,745 | 14,630 |
| 2010 | 14,679 | 14,439 |
| 2011 | 13,877 | 13,638 |
| 2012 | 13,790 | 13,497 |
| 2013 | 13,460 | 13,210 |
| 2014 | 13,260 | 12,961 |
| 2015 | 13,326 | 12,900 |
| 2016 | 13,311 | 12,888 |
| 2017 | 13,341 | 12,863 |
| 2018 | 12,970 | 12,353 |
| 2019 | 12,353 | 11,774 |
| 2020 | 11,969 | 11,396 |
| 2021 | 11,483 | 10,821 |
| 2022 | 11,407 | 10,685 |
| 2023 | 11,185 | 10,293 |
| 2024 | 11,081 | 9,910 |
| 2025 | 8,674 | 7,950 |
| 2026 | 2,422 | 2,223 |

Rent records by quarter in 2024-2026 (check of the short 2025Q4 file):
| period | n |
|---|---|
| 2024Q1 | 2,496 |
| 2024Q2 | 2,487 |
| 2024Q3 | 2,472 |
| 2024Q4 | 2,455 |
| 2025Q1 | 2,590 |
| 2025Q2 | 2,270 |
| 2025Q3 | 2,380 |
| 2025Q4 | 710 |
| 2026Q1 | 2,223 |

Dropped (counts of owner interviews unless stated): {"FMLI rows repeating a NEWID already read (x-file overlap)": 0, "interviews of non-owner CUs (CUTENURE 4-6 or missing; renters have no value)": 179985, "owner interviews: RENTEQVX missing or zero": 43, "rent: topcoded (T/V) or imputed (F), not a reported value": 58991, "rent: below USD 50 a month (gross-error floor of the ledger build)": 363, "owner interviews: home value missing or zero": 866, "value: topcoded (T/V) or imputed (F), not a reported value": 46779, "value: below USD 5,000 (gross-error floor of the ledger build)": 1482, "value: carried-forward copy before 2007Q2 (only the first PUMD interview of the CU kept)": 23672, "exact duplicate records (SPEC 10.7, all fields except obs_id)": 0}

## Same-object pairs and instruments
- Same-interview pairs (rent and value of the same CU-interview; the engine pairs each rent record with the nearest price record of the CU within 365 days, which is the same interview whenever both are present): 234,435 pairs from 95,145 CUs (pairs per CU: {1: 33077, 2: 15223, 3: 16468, 4: 30377}).
- Other-wave price instrument available (another interview's value of the same CU): 204,811 pairs. Other-wave rent instrument: 212,714 pairs. Both: 201,592.
- By era: 2005Q1-2007Q1 (value carried forward): 14,513 pairs, 2,289 with an other-interview value; 2007Q2-2020Q1: 162,006 pairs, 151,758 with an other-interview value; 2020Q2-2026Q1: 57,916 pairs, 50,764 with an other-interview value.
- The other interview is the same respondent within about one year (correlated reporting error, heaping); SPEC 3.4 names another wave of the same dwelling as the survey instrument, and it is all the CE offers.

## Sanity check (descriptive OLS of ln rent on ln value within cell x period, unweighted, 1/99 percentile trim within period x type over all pairs; not a result)
| sample and cell | N | slope | SE (CU-clustered) | cells |
|---|---|---|---|---|
| all owners, within geo_fine x quarter | 223,834 | 0.478 | 0.0021 | 5081 |
| all owners, within geo_psu x quarter | 84,118 | 0.4692 | 0.0036 | 1768 |
| all owners, within geo_state x quarter | 200,142 | 0.5043 | 0.0022 | 3358 |
| all owners, within geo_census_region x quarter | 223,856 | 0.5283 | 0.002 | 340 |
| all owners, within geo_national x quarter | 228,704 | 0.5349 | 0.0018 | 85 |
| 2005Q1-2007Q1 (value carried forward), within geo_fine x quarter | 14,109 | 0.4216 | 0.0056 | 507 |
| 2007Q2-2020Q1, within geo_fine x quarter | 154,626 | 0.4678 | 0.0025 | 3109 |
| 2020Q2-2026Q1, within geo_fine x quarter | 55,099 | 0.5404 | 0.0039 | 1465 |
| type house, within geo_fine x quarter | 188,935 | 0.5494 | 0.002 | 4981 |
| type flat, within geo_fine x quarter | 6,643 | 0.3697 | 0.0122 | 1424 |
| all owners, within geo_fine x quarter, + C1 (bedrooms, building) | 223,247 | 0.4622 | 0.0021 | 5081 |
| all owners, within geo_fine x quarter, + C2 | 223,247 | 0.4039 | 0.0023 | 5081 |
| all owners, within geo_fine x year (ledger cell) | 223,850 | 0.4777 | 0.0021 | 1374 |
| 2020Q2-2026Q1, within geo_fine x year, + C2 | 55,045 | 0.468 | 0.0045 | 432 |

## Comparison with results/ledger/us_ce.csv (within finest cell x year, OLS, percentile trim)
| period | level | comparison | controls | noise_correction | trim | estimator | beta_f | beta_r | N |
|---|---|---|---|---|---|---|---|---|---|
| 2005-06 | 1b same dwelling (survey) | owners; within finest cell (PSU, else state x urban, else region x size x urban) x year | C0 | none | pct 1/99 of ln rent and ln price separately within period | WLS OLS both directions | 0.427 | 1.010 | 31787.000 |
| 2005-06 | 1b same dwelling (survey) | owners; within finest cell (PSU, else state x urban, else region x size x urban) x year | C1 | none | pct 1/99 of ln rent and ln price separately within period | WLS OLS both directions | 0.381 | 0.800 | 31787.000 |
| 2005-06 | 1b same dwelling (survey) | owners; within finest cell (PSU, else state x urban, else region x size x urban) x year | C2 | none | pct 1/99 of ln rent and ln price separately within period | WLS OLS both directions | 0.323 | 0.680 | 31787.000 |
| 2005-06 | 1b same dwelling (survey) | owners; MECHANISM omitted characteristics: Oster bound, within finest cell x year | C2 | none | pct 1/99 of ln rent and ln price separately within period | Oster (2019) bias-adjusted beta_f, delta 1, Rmax 0.638 | 0.065 | nan | 31787.000 |
| 2005-06 | 1b same dwelling (survey) | owners, houses (BUILDING 01-04); within finest cell x year | C2 | none | pct 1/99 of ln rent and ln price separately within period | WLS OLS both directions | 0.365 | 0.673 | 28704.000 |
| 2005-06 | 1b same dwelling (survey) | owners, multi-unit (BUILDING 05-08); within finest cell x year | C2 | none | pct 1/99 of ln rent and ln price separately within period | WLS OLS both directions | 0.177 | 0.484 | 1163.000 |
| 2005-06 | 1b same dwelling (survey) | owners incl. imputed and topcoded reports; within finest cell x year | C2 | none | pct 1/99 of ln rent and ln price separately within period | WLS OLS both directions | 0.275 | 0.601 | 38469.000 |
| 2007-19 | 1b same dwelling (survey) | owners; within finest cell (PSU, else state x urban, else region x size x urban) x year | C0 | none | pct 1/99 of ln rent and ln price separately within period | WLS OLS both directions | 0.481 | 1.135 | 154329.000 |
| 2007-19 | 1b same dwelling (survey) | owners; within finest cell (PSU, else state x urban, else region x size x urban) x year | C1 | none | pct 1/99 of ln rent and ln price separately within period | WLS OLS both directions | 0.444 | 0.976 | 154329.000 |
| 2007-19 | 1b same dwelling (survey) | owners; within finest cell (PSU, else state x urban, else region x size x urban) x year | C2 | none | pct 1/99 of ln rent and ln price separately within period | WLS OLS both directions | 0.400 | 0.865 | 154329.000 |
| 2007-19 | 1b same dwelling (survey) | owners; MECHANISM omitted characteristics: Oster bound, within finest cell x year | C2 | none | pct 1/99 of ln rent and ln price separately within period | Oster (2019) bias-adjusted beta_f, delta 1, Rmax 0.762 | 0.050 | nan | 154329.000 |
| 2007-19 | 1b same dwelling (survey) | owners, houses (BUILDING 01-04); within finest cell x year | C2 | none | pct 1/99 of ln rent and ln price separately within period | WLS OLS both directions | 0.432 | 0.837 | 125618.000 |

The ledger (intl/survey_ladder_c/ce_ladder.py) uses the same flags, floors and finest cell, survey weights (WLS), cell x year and periods 2005-06 / 2007-19 / 2020-23 / 2024-25, and keeps every interview in 2005-06 (carried-forward values included). The engine is unweighted, uses cell x quarter and keeps one price record per CU before 2007Q2. The pooled sanity slopes above should sit near the ledger's C0 rows (0.43, 0.48, 0.56).

## Problems
- PSU identified for 0 percent of 2005 interviews and roughly 40-45 percent later; state suppressed for about a tenth (registry, Document_Consistency). "Within PSU" rows are a subsample; `geo_fine` mixes PSU, state x urban and region x size x urban cells.
- No B1-B3 geography; E1 in the SPEC sense (B1 x period) is impossible.
- Topcoded and imputed values are excluded rather than carried with a flag (3-4 percent of values topcoded; 8-14 percent imputed from 2006), which truncates the top of the value distribution.
- Same respondent reports rent and value in the same interview (common reporting style); heaping at multiples of 10,000 and 50,000.

## Decisions for the user
1. Applied (SPEC 10.19, 10.20): cluster = CU, with state-clustered SEs alongside (`geo_state`).
2. Pre-2007Q2 interviews: one price record per CU (implemented) or every interview with the carried-forward value (the ledger's 2005-06 rows). The engine's other-wave instrument would be mechanical under the second choice.
3. Renters' rent (quarterly expenditure, no value) is left out; include it as `tenant_reported` rent-only records only if area estimands (E3) are to compare owners' values with renters' rents.
