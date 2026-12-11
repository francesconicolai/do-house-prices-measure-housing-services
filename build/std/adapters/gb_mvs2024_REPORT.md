# Adapter report: gb_mvs2024 (14 November 2026, adapter 1.0 (2026-11-14))

Adapter `std/adapters/gb_mvs2024.py`, config `std/configs/gb_mvs2024.json`. Records `D:\Housing Analysis\STD_20261114\records\gb_mvs2024.parquet` (19,907 rows, sha256 bf5e320de4c0...), meta `gb_mvs2024_meta.json`.
Validated with `std/common.py` `validate_records`: errors none. Warnings: rent: n 6,621, median value_nominal 6,032; price: n 13,286, median value_nominal 250,000.

## Sources (UKDS End User Licence; aggregates only)
- SN 9593 `mvs_2024_for_archive_17-7-26_1.dta` (13,288 valued dwellings: serialanon, valout, valwith).
- SN 9441 EHS 2022-23 + 2023-24 paired stock: `general22_plus_23_eul.dta`, `interview_22_plus_23_eul.dta`, `physical_22_plus_23_eul.dta`, linked on serialanon.
- Bytes and SHA-256 in the meta file.

## Harmonisation
- Object: the dwelling (serialanon), wave 2022-24.
- Rent: concept `tenant_reported`, 52 x rentwkx (weekly rent payable incl. housing benefit, tenant report at the interview). The EUL has no interview date and no rent-imputation flag was found in the interview file, so all positive rents are kept; rent records are dated 2023-01-01 (period `2023`), the middle of the fieldwork.
- Price: concept `surveyor_valuation`, valout at 1 July 2024 (period `2024Q3`), at least GBP 20,000 (two keying errors below). Owner-occupied dwellings are price-only records. `x_valwith` (after repairs, same valuer) kept.
- Pair window: 730 days in the config (SPEC 3.3 robustness window), because the valuation date is fixed and the rent was reported up to 27 months earlier; with 365 days about half of the rents would lose their pair depending on an imputed date.
- Flags: `flag_social` = local authority or housing association tenant; `flag_nonstandard_let` = private non-market rent (market_rent). Main rows = private market-rent tenancies.
- Type: dwtype8x flats -> `flat`, else `house`. Controls: C1 = `floor_area_m2`, `bedrooms`; C2 adds `dwtype8`, `dwage6x`, `storeyx`, `parking`, `dblglaz4`, `neivisx`, `dampalf`, `dhomesy`, `lvanyx`, `EPceeb12e`, `ln_repair_cost`, `freeLeas` (the ledger's C2 list).
- Geography: `geo_region` (9 GORs), `geo_national` (England). Bands: B4 region, B5 England.
- Weight: aagph2223. Cluster: the dwelling. value_real: `std/cpi/GBR.csv`.

## Rows
| side | concept | x_tenure | n |
|---|---|---|---|
| price | surveyor_valuation | none | 368 |
| price | surveyor_valuation | owner | 6,215 |
| price | surveyor_valuation | private | 2,410 |
| price | surveyor_valuation | social | 4,293 |
| rent | tenant_reported | private | 2,346 |
| rent | tenant_reported | social | 4,275 |

Rent records by tenancy type and dwelling type:
| x_market_rent | type | n |
|---|---|---|
| housing association | flat | 961 |
| housing association | house | 1,608 |
| local authority | flat | 702 |
| local authority | house | 1,004 |
| private rented - market rents | flat | 777 |
| private rented - market rents | house | 1,164 |
| private rented - non-market rents | flat | 96 |
| private rented - non-market rents | house | 167 |
| private rented - rent type unknown | flat | 62 |
| private rented - rent type unknown | house | 80 |

Dropped: {"valued dwellings not linked to the SN 9441 general file": 0, "renters: rent missing or zero": 82, "valout below GBP 20,000 (keying errors) or missing": 2, "exact duplicate records (SPEC 10.7, all fields except obs_id)": 0}

## Same-object pairs and instruments
- Same-dwelling pairs (tenant rent and surveyor value): 6,621; standard (private market rent) 2,083; private non-market 263; social 4,275.
- Other-wave instruments: none (one valuation, one rent per dwelling; valwith is the same valuer on the same date).

## Sanity check (descriptive OLS of ln rent on ln surveyor value, unweighted, 1/99 percentile trim within period x type on all pairs; not a result)
| sample and cell | N | slope | SE (dwelling-clustered) | cells |
|---|---|---|---|---|
| private market-rent lets (standard), within region x 2023 | 1,983 | 0.4598 | 0.0144 | 9 |
| standard, houses | 1,180 | 0.4971 | 0.021 | 9 |
| standard, flats | 803 | 0.4975 | 0.0219 | 9 |
| standard, + C1 (log floor area, bedrooms) | 1,983 | 0.409 | 0.0164 | 9 |
| standard, + C2 | 1,983 | 0.429 | 0.018 | 9 |
| standard, national x 2023 | 1,983 | 0.579 | 0.0119 | 1 |
| private non-market rents (flag_nonstandard_let) | 246 | 0.1706 | 0.0528 | 9 |
| social renters (flag_social) | 4,166 | 0.1534 | 0.0087 | 9 |

## Comparison with results/ledger/gb_mvs2024_rented.csv (OLS rows)
| period | level | comparison | controls | noise_correction | trim | estimator | beta_f | beta_r | N |
|---|---|---|---|---|---|---|---|---|---|
| rent 2022-24 interview; value 1 Jul 2024 | 1b same dwelling (survey) | national, no effects; market-rent private tenancies | C0 | none | p1-p99 of ln rent and ln value separately, within the analysis sample (market-rent / all p | OLS forward and reverse | 0.591 | 1.043 | 1875.000 |
| rent 2022-24 interview; value 1 Jul 2024 | 1b same dwelling (survey) | within region; market-rent private tenancies | C0 | none | p1-p99 of ln rent and ln value separately, within the analysis sample (market-rent / all p | OLS forward and reverse | 0.466 | 0.903 | 1875.000 |
| rent 2022-24 interview; value 1 Jul 2024 | 1b same dwelling (survey) | within region x type8 x bedrooms; market-rent private tenancies | C1 | none | p1-p99 of ln rent and ln value separately, within the analysis sample (market-rent / all p | OLS forward and reverse | 0.430 | 0.656 | 1875.000 |
| rent 2022-24 interview; value 1 Jul 2024 | 1b same dwelling (survey) | within region x type8 x bedrooms; market-rent private tenancies | C2 | none | p1-p99 of ln rent and ln value separately, within the analysis sample (market-rent / all p | OLS forward and reverse | 0.429 | 0.624 | 1875.000 |
| rent 2022-24 interview; value 1 Jul 2024 | 1b same dwelling (survey) | national, no effects; all private renters | C0 | none | p1-p99 of ln rent and ln value separately, within the analysis sample (market-rent / all p | OLS forward and reverse | 0.578 | 0.981 | 2267.000 |
| rent 2022-24 interview; value 1 Jul 2024 | 1b same dwelling (survey) | within region; all private renters | C0 | none | p1-p99 of ln rent and ln value separately, within the analysis sample (market-rent / all p | OLS forward and reverse | 0.449 | 0.817 | 2267.000 |
| rent 2022-24 interview; value 1 Jul 2024 | 1b same dwelling (survey) | within region x type8 x bedrooms; all private renters | C1 | none | p1-p99 of ln rent and ln value separately, within the analysis sample (market-rent / all p | OLS forward and reverse | 0.425 | 0.574 | 2267.000 |
| rent 2022-24 interview; value 1 Jul 2024 | 1b same dwelling (survey) | within region x type8 x bedrooms; all private renters | C2 | none | p1-p99 of ln rent and ln value separately, within the analysis sample (market-rent / all p | OLS forward and reverse | 0.420 | 0.541 | 2267.000 |
| rent 2022-24 interview; value 1 Jul 2024 | 1b same dwelling (survey) | national, no effects; social renters (LA and HA) | C0 | none | p1-p99 of ln rent and ln value separately, within the analysis sample (market-rent / all p | OLS forward and reverse | 0.217 | 1.202 | 4130.000 |
| rent 2022-24 interview; value 1 Jul 2024 | 1b same dwelling (survey) | within region; social renters (LA and HA) | C0 | none | p1-p99 of ln rent and ln value separately, within the analysis sample (market-rent / all p | OLS forward and reverse | 0.147 | 0.553 | 4130.000 |
| rent 2022-24 interview; value 1 Jul 2024 | 1b same dwelling (survey) | within region x type8 x bedrooms; social renters (LA and HA) | C1 | none | p1-p99 of ln rent and ln value separately, within the analysis sample (market-rent / all p | OLS forward and reverse | 0.139 | 0.300 | 4130.000 |
| rent 2022-24 interview; value 1 Jul 2024 | 1b same dwelling (survey) | within region x type8 x bedrooms; social renters (LA and HA) | C2 | none | p1-p99 of ln rent and ln value separately, within the analysis sample (market-rent / all p | OLS forward and reverse | 0.116 | 0.262 | 4130.000 |

The ledger trims within the analysis sample (market-rent private, all private, social), not within period x type over all pairs, and its "within region" rows are region effects; region x type x bedrooms cells for C1/C2. The wiki quotes 0.437 (region x type x bedrooms, market rents) and the ledger 0.430; `results/Z_mvs2024_rented_value.csv` and the ledger differ in sample (Document_Consistency item 13).

## Problems
- Rent is reported up to two years before the valuation date, with no interview date in the EUL.
- The top private value decile's rent/value ratio (0.163) is unexplained; the wiki says do not cite it.
- Region is the finest geography; no instrument in either direction.

## Decisions applied (SPEC 10.23)
- Pairs are formed within the survey round regardless of the 365-day rule; implemented as `pair_window_days` = 730, which pairs every rent with the dwelling's valuation. The ledger note should say so.
