# fr_carte_loyers: area records (Tier 3), adapter report

Adapter `std/adapters/fr_carte_loyers.py` version 1.1 (2026-11-14, SPEC 11 conformance); written 2026-11-14T23:47:02. Records: `D:/Housing Analysis/STD_20261114/records/fr_carte_loyers.parquet` (1,312,336 rows, sha256 6afc5a399519e824...). Area-record format: one row per area x year x side x source x segment (coordinator format of 14 November; SPEC section 2 area record extended with value_log, statistic, half_A/half_B and x_ fields). Descriptive checks only, not results.

## Sources (read only)

| file | bytes | sha256 |
|---|---|---|
| carte_des_loyers/2018/indicateurs-loyers-appartements.csv | 3600417 | c4b74690d29ff920... |
| carte_des_loyers/2018/indicateurs-loyers-maisons.csv | 3570356 | df3fe805b447adce... |
| carte_des_loyers/2022/pred-app-mef-dhup.csv | 4780034 | 3d8ab1f561c35e6a... |
| carte_des_loyers/2022/pred-app12-mef-dhup.csv | 4759897 | f9f50084d8dc41aa... |
| carte_des_loyers/2022/pred-app3-mef-dhup.csv | 4764073 | 8abc215d54209f11... |
| carte_des_loyers/2022/pred-mai-mef-dhup.csv | 4768542 | 1a51ed63accbc6ea... |
| carte_des_loyers/2023/pred-app-mef-dhup.csv | 4781973 | 23e445e507128bb7... |
| carte_des_loyers/2023/pred-app12-mef-dhup.csv | 4761305 | a6624afab4fadb82... |
| carte_des_loyers/2023/pred-app3-mef-dhup.csv | 4765662 | 5af4724608c2f199... |
| carte_des_loyers/2023/pred-mai-mef-dhup.csv | 4771387 | fc65c03f84aa15bf... |
| carte_des_loyers/2024/pred-app-mef-dhup.csv | 4784475 | cefd1aab1d293852... |
| carte_des_loyers/2024/pred-app12-mef-dhup.csv | 4763223 | aa693eadbddc6eeb... |
| carte_des_loyers/2024/pred-app3-mef-dhup.csv | 4769052 | 1ae10b2f268956eb... |
| carte_des_loyers/2024/pred-mai-mef-dhup.csv | 4774721 | 6a02852be80799c8... |
| carte_des_loyers/2025/pred-app-mef-dhup.csv | 4774352 | eda84e03a269faff... |
| carte_des_loyers/2025/pred-app12-mef-dhup.csv | 4754556 | 363baef0ce893ad9... |
| carte_des_loyers/2025/pred-app3-mef-dhup.csv | 4757613 | fb35d4238de2e6a7... |
| carte_des_loyers/2025/pred-mai-mef-dhup.csv | 4763456 | fd4f5e33ec1d7c8d... |
| dgfip_dvf_archive_cquest/201910/valeursfoncieres-2014.txt.gz | 46196726 | cd3191149607ca25... |
| dgfip_dvf_archive_cquest/202004/valeursfoncieres-2015.txt | 365320080 | c09475dff32c0e98... |
| dgfip_dvf_archive_cquest/202104/valeursfoncieres-2016.txt | 391545490 | 20a41e2e98d17042... |
| dgfip_dvf_archive_cquest/202204/valeursfoncieres-2017.txt | 452821362 | 683b9b434fd7f2a4... |
| dgfip_dvf_archive_cquest/202304/valeursfoncieres-2018.txt | 446046887 | cf3a666087a740e8... |
| dgfip_dvf_archive_cquest/202404/valeursfoncieres-2019.txt | 485330780 | aaa3c680a58f5a5f... |
| dgfip_dvf_archive_cquest/202504/valeursfoncieres-2020.txt.zip | 68539642 | 34125399846513d3... |
| dgfip_dvf_archive_cquest/202504/valeursfoncieres-2021.txt.zip | 86795661 | 451a2e692ceeece2... |
| dgfip_dvf_2026-10/valeursfoncieres-2022.txt.zip | 87224222 | ee51701abce709e8... |
| dgfip_dvf_2026-10/valeursfoncieres-2023.txt.zip | 71698391 | cc2e1de3ba44a7b8... |
| dgfip_dvf_2026-10/valeursfoncieres-2024.txt.zip | 65417590 | eb01387607144851... |
| dgfip_dvf_2026-10/valeursfoncieres-2025.txt.zip | 71037343 | 86ee8bfb32372daf... |
| dgfip_dvf_2026-10/valeursfoncieres-2026-s1.txt.zip | 31913761 | 79387dcae02dd0e1... |

Root: `D:/Housing Data/fr_dvf/raw/`. DGFiP publishes no checksums; sha256 computed here.

## Definitions

- Rent: Carte des loyers predicted asking rent per m2 (loypredm2, charges included, Q3 of the edition year; ANIL 2022-2025, CESAER 2018), x 12 = EUR per m2 per year; concept asking; statistic model_prediction; quality_adjustment hedonic (publisher model). Main rows: x_typpred = commune (x_own_estimate True). Communes whose value is smoothed over a maille or EPCI carry the zone value and are kept as separate rows (concept_detail says SMOOTHED); they must not enter main rows. n_underlying = listings in the commune (nbobs_com); x_nbobs_maille, prediction-interval bounds (monthly per m2), x_r2_adj and x_id_zone kept.
- Price: DVF single-dwelling arm-length sales, mean of ln price per m2 (value_log; statistic log_mean), median in x_median_pm2, n_underlying = sales; half_A/half_B = log-mean in random halves of objects (crc32 of dep+commune+section prefix+section+plan+first lot, mod 2). Rows at commune, EPCI (2023), departement, region and national level, recomputed from the sales (not averaged over communes). 2026 = January-June (period_kind half_year_H1).
- Segments: flat, flat_r12 (1-2 rooms), flat_r3p (3+ rooms), house; the 2018 rent edition has flat and house only.
- value_real null: no std/cpi/FRA.csv (std/cpi/SOURCES.md leaves French series for later).
- Bands: common.attach_bands. B1 = EPCI code (std/geo assigns B1 to EPCIs and to communes with an own rent estimate, coded by their EPCI); B3 = departement; B4 = region; B5 = FR. Communes without an own estimate get B1 from their EPCI field as well.

## Rows

| side | source | concept | area_level | segment | rows | first | last |
|---|---|---|---|---|---|---|---|
| price | dvf | transaction | commune | flat | 88586 | 2014 | 2026 |
| price | dvf | transaction | commune | flat_r12 | 63066 | 2014 | 2026 |
| price | dvf | transaction | commune | flat_r3p | 76739 | 2014 | 2026 |
| price | dvf | transaction | commune | house | 393478 | 2014 | 2026 |
| price | dvf | transaction | departement | flat | 1209 | 2014 | 2026 |
| price | dvf | transaction | departement | flat_r12 | 1209 | 2014 | 2026 |
| price | dvf | transaction | departement | flat_r3p | 1209 | 2014 | 2026 |
| price | dvf | transaction | departement | house | 1209 | 2014 | 2026 |
| price | dvf | transaction | epci | flat | 13850 | 2014 | 2026 |
| price | dvf | transaction | epci | flat_r12 | 12398 | 2014 | 2026 |
| price | dvf | transaction | epci | flat_r3p | 13297 | 2014 | 2026 |
| price | dvf | transaction | epci | house | 15236 | 2014 | 2026 |
| price | dvf | transaction | national | flat | 13 | 2014 | 2026 |
| price | dvf | transaction | national | flat_r12 | 13 | 2014 | 2026 |
| price | dvf | transaction | national | flat_r3p | 13 | 2014 | 2026 |
| price | dvf | transaction | national | house | 13 | 2014 | 2026 |
| price | dvf | transaction | region | flat | 169 | 2014 | 2026 |
| price | dvf | transaction | region | flat_r12 | 169 | 2014 | 2026 |
| price | dvf | transaction | region | flat_r3p | 169 | 2014 | 2026 |
| price | dvf | transaction | region | house | 169 | 2014 | 2026 |
| rent | carte_des_loyers | asking | commune | flat | 175251 | 2018 | 2025 |
| rent | carte_des_loyers | asking | commune | flat_r12 | 139810 | 2022 | 2025 |
| rent | carte_des_loyers | asking | commune | flat_r3p | 139810 | 2022 | 2025 |
| rent | carte_des_loyers | asking | commune | house | 175251 | 2018 | 2025 |

Rent rows by edition and estimate type (TYPPRED):

| period | segment | commune | epci | maille |
|---|---|---|---|---|
| 2018 | flat | 3959 | 8769 | 22713 |
| 2018 | house | 3002 | 9334 | 23105 |
| 2022 | flat | 4412 | 0 | 30568 |
| 2022 | flat_r12 | 2766 | 60 | 32154 |
| 2022 | flat_r3p | 3020 | 178 | 31782 |
| 2022 | house | 3062 | 1002 | 30916 |
| 2023 | flat | 4749 | 43 | 30178 |
| 2023 | flat_r12 | 3035 | 0 | 31935 |
| 2023 | flat_r3p | 3323 | 27 | 31620 |
| 2023 | house | 3576 | 662 | 30732 |
| 2024 | flat | 5042 | 59 | 29859 |
| 2024 | flat_r12 | 3237 | 64 | 31659 |
| 2024 | flat_r3p | 3575 | 52 | 31333 |
| 2024 | house | 4015 | 446 | 30499 |
| 2025 | flat | 4871 | 0 | 30029 |
| 2025 | flat_r12 | 3139 | 0 | 31761 |
| 2025 | flat_r3p | 3378 | 63 | 31459 |
| 2025 | house | 3619 | 608 | 30673 |

## Cells (area x year) by level

All rent rows (incl. smoothed):

| level | rent_area_periods | price_area_periods | both_sides_area_periods | both_sides_segment_cells | areas_both | periods_both |
|---|---|---|---|---|---|---|
| commune | 175251 | 394816 | 152569 | 233588 | 33395 | 2018-2025 |
| departement | 0 | 1209 | 0 | 0 | 0 |  |
| epci | 0 | 15236 | 0 | 0 | 0 |  |
| national | 0 | 13 | 0 | 0 | 0 |  |
| region | 0 | 169 | 0 | 0 | 0 |  |

Rent rows restricted to commune-level estimates:

| level | rent_area_periods | price_area_periods | both_sides_area_periods | both_sides_segment_cells | areas_both | periods_both |
|---|---|---|---|---|---|---|
| commune | 27075 | 394816 | 25170 | 57395 | 5854 | 2018-2025 |
| departement | 0 | 1209 | 0 | 0 | 0 |  |
| epci | 0 | 15236 | 0 | 0 | 0 |  |
| national | 0 | 13 | 0 | 0 | 0 |  |
| region | 0 | 169 | 0 | 0 | 0 |  |

Commune x edition x segment cells with an own rent estimate and >= 5 DVF sales: 47,628 (5,300 communes); by segment {'house': 16713, 'flat': 14485, 'flat_r3p': 8498, 'flat_r12': 7932}.

## Dropped rows by reason

Carte des loyers:

(none)
(All other Carte des loyers drop reasons, i.e. exact duplicate lines, missing loypredm2 and repeated commune codes in each of the 18 files, are zero.)

DVF by year (raw lines after exact-duplicate removal to kept single-dwelling sales):

| year | raw_lines_after_exact_duplicates | vente_metropolitan_lines | dwelling_keys_with_commercial_premises_dropped | multi_dwelling_mutations_dropped_SPEC_10_16 | dwellings_in_multi_dwelling_mutations | single_dwelling_mutations | dropped_area_or_price_floor | dropped_pm2_outside_100_30000 | kept_sales |
|---|---|---|---|---|---|---|---|---|---|
| 2014 | 2426380 | 2189979 | 16584 | 35329 | 97065 | 596451 | 4398 | 859 | 591194 |
| 2015 | 2636985 | 2366618 | 17213 | 39448 | 107495 | 676982 | 4051 | 888 | 672043 |
| 2016 | 2827455 | 2512602 | 18793 | 42093 | 111922 | 721659 | 3866 | 962 | 716831 |
| 2017 | 3244102 | 2871905 | 24065 | 47168 | 137166 | 821391 | 4242 | 1009 | 816140 |
| 2018 | 3215082 | 2860065 | 25254 | 47506 | 128484 | 819668 | 4189 | 1051 | 814428 |
| 2019 | 3484603 | 3122909 | 28207 | 53589 | 146424 | 905942 | 4481 | 1321 | 900140 |
| 2020 | 3377617 | 3037953 | 26868 | 50808 | 135301 | 883153 | 4149 | 1164 | 877840 |
| 2021 | 4330729 | 3953468 | 32581 | 61440 | 161949 | 1024553 | 4712 | 1331 | 1018510 |
| 2022 | 4327998 | 3942245 | 31038 | 58535 | 155736 | 979927 | 4390 | 1340 | 974197 |
| 2023 | 3540669 | 3262283 | 23845 | 44776 | 118863 | 777068 | 4217 | 1217 | 771634 |
| 2024 | 3241081 | 2976808 | 20622 | 39236 | 104459 | 706840 | 3738 | 1108 | 701994 |
| 2025 | 3491670 | 3259194 | 22291 | 43363 | 114310 | 809129 | 3750 | 1154 | 804225 |
| 2026 | 1556511 | 1467450 | 9948 | 19444 | 52903 | 360262 | 1639 | 522 | 358101 |

Exact duplicate record rows dropped at the end: 0.

## Instruments available

- Split halves: prices yes (496,551 price rows have both halves; 8,453,084 DVF objects, sales per object {1: 7046791, 2: 1258573, 3: 138043, 4: 9224, 5: 419, 6: 25, 7: 6, 8: 1, 9: 1, 11: 1}). Correlation of half_A and half_B, demeaned within departement x year x segment, commune rows with >= 10 sales per half: 0.927 (N 103,564).
- Rents: no split halves (model output; one prediction per commune and edition; smoothing shared across communes). Other-edition lags exist (2018, 2022-2025), but editions use overlapping listing windows and the same model family, so their errors are not independent. Prices: other-year lags of the same commune are also available (DVF 2014-2026H1).
- No same-object pairs (area data).

## Sanity slope (descriptive OLS, not a result)

ln rent (commune-level estimate) on ln DVF price (log-mean per m2) of the same commune, segment and year (edition year = DVF year), communes with >= 5 sales, weights 1, no trims. Reverse OLS and the product are for orientation only.

| level | comparison | beta_f_ols | beta_r_ols | product | N | n_areas | n_cells | periods | segment |
|---|---|---|---|---|---|---|---|---|---|
| commune | within geo_departement x period x segment | 0.343 | 1.842 | 0.631 | 47618 | 5300 | 1659 | 2018-2025 | all four segments |
| commune | period x segment effects only | 0.464 | 1.637 | 0.759 | 47628 | 5300 | 18 | 2018-2025 | all four segments |
| commune | within geo_departement x period x segment | 0.305 | 1.954 | 0.595 | 14485 | 3526 | 465 | 2018-2025 | flat |
| commune | period x segment effects only | 0.43 | 1.664 | 0.716 | 14485 | 3526 | 5 | 2018-2025 | flat |
| commune | within geo_departement x period x segment | 0.408 | 1.712 | 0.698 | 16704 | 4170 | 451 | 2018-2025 | house |
| commune | period x segment effects only | 0.5 | 1.656 | 0.829 | 16713 | 4170 | 5 | 2018-2025 | house |
| commune | within geo_departement x period x segment | 0.276 | 1.588 | 0.438 | 128256 | 24152 | 1673 | 2018-2025 | all segments, incl. smoothed rents |
| commune | period x segment effects only | 0.409 | 1.627 | 0.665 | 128257 | 24152 | 18 | 2018-2025 | all segments, incl. smoothed rents |

## Comparison with results/ledger/fr_carte_loyers.csv (PROTOCOL_V2 ledger, intl/europe_area/ea_tier3_v2.py)

| level | comparison | controls | noise_correction | period | beta_f | beta_r | product | N | reliability |
|---|---|---|---|---|---|---|---|---|---|
| 5 city | communes within departement x year x type | C2 | IV other wave | 2018, 2022-2025 | 0.3895624317628913 |  |  | 29157 | 5 |
| 5 city | communes within departement x year x type | C2 | IV other wave | 2018, 2022-2025 | 0.3598390024232941 |  |  | 29157 | 4 |
| 5 city | communes, year x type effects only (national) | C2 | IV other wave | 2018, 2022-2025 | 0.4895296045478019 |  |  | 29170 | 4 |
| 5 city | communes within departement x year (types pooled) | C1 | IV other wave | 2018, 2022-2025 | 0.3630598825130297 |  |  | 29170 | 4 |
| 5 city | communes within departement x year, houses | C2 | IV other wave | 2018, 2022-2025 | 0.4596530128800922 |  |  | 16164 | 4 |
| 6 region | departements, year x type effects only (national) | C2 | IV other wave | 2018, 2022-2025 | 0.5080252036393149 |  |  | 891 | 4 |
| 5 city | communes within departement x year, apartments | C2 | IV other wave | 2018, 2022-2025 | 0.3225450848835409 |  |  | 13047 | 4 |
| 5 city | communes within departement x year x type | C2 | IV other wave | 2018, 2022-2025 | 0.4109696585339108 |  |  | 29523 | 4 |
| 5 city | communes, year x type effects only (national) | C2 | none | 2018, 2022-2025 | 0.4654971986334738 | 1.5878211582058976 | 0.7391263010758032 | 29170 | 3 |
| 5 city | communes within departement x year (types pooled) | C1 | none | 2018, 2022-2025 | 0.3397305043223999 | 1.2800072264568532 | 0.4348575005805031 | 29170 | 3 |
| 5 city | communes within departement x year x type | C2 | none | 2018, 2022-2025 | 0.3589603352432705 | 1.7355973983460475 | 0.6230106239576453 | 29157 | 3 |
| 5 city | communes within departement x year x type | C2 | none | 2018, 2022-2025 | 0.3445396592034717 | 1.872107893392808 | 0.6450154155816872 | 29157 | 3 |
| 5 city | communes within departement x year, apartments | C2 | none | 2018, 2022-2025 | 0.2969768691992044 | 1.9441655849053885 | 0.5773722086100422 | 13047 | 3 |
| 5 city | communes within departement x year x type | C2 | none | 2018, 2022-2025 | 0.3799178489199928 | 1.6972208170164844 | 0.6448044819431354 | 29523 | 3 |

Reading: the sanity OLS (commune-level rent estimates, >= 5 sales, no trims, unweighted) is close to the ledger OLS rows (within departement x year x type about 0.34-0.36 with reverse 1.7-1.9; year x type effects only about 0.46-0.47 with reverse 1.59); the ledger IV rows use the DVF price two years earlier (0.36-0.41 within departement). Differences come from trims, the price statistic (ledger: median; here: log-mean) and N (ledger 29,157 on 2018 and 2022-2025 with four types; here 47,618 with >= 5 sales).

## Problems

- Rents are model predictions from asking-rent listings, smoothed across communes and estimated on overlapping windows across editions; no rent instrument with independent noise exists, so any reverse slope is OLS only (as in the registry).
- Concepts differ across sides: modelled asking rents (charges included) against transaction prices.
- Price rows at EPCI and above have no matching rent rows (no published rent at those levels).
- DVF 2014-2021 are the latest full-year vintages in the cquest archive; DGFiP revises files, so counts can differ from other vintages. 2021S2 also appears in the October 2026 release and is not used.
- The half object id uses parcel and first lot; distinct houses on one parcel without lot numbers stay together in one half, which is harmless for independence of the halves.
- Communes merged before the 2022 geography keep their old code with no EPCI (price rows only, mostly early years).

## Open decisions

- Whether to build rent rows at EPCI, departement and region (e.g. listing-weighted mean of ln commune predictions). Not done, because it would be a constructed statistic from model output.
- Whether smoothed (maille/EPCI) rent communes may enter any robustness row; kept as separate rows only.
- Main price statistic for the engine: log_mean in value_log (chosen, because the halves use it) or the median in x_median_pm2.

## SPEC 11 conformance (rebuild 2026-11-14)

What changed: added the SPEC 11 fields x_main, x_row_role, period_block, flag_mixed_segment, x_pair_segment, flag_exclude_summary, tlag_A/tlag_B/tlag_method/tlag_n_A/tlag_n_B, x_lag_quarters. No rows dropped or changed in value. Rules: rents x_main only for commune-level estimates (x_typpred commune); smoothed maille/EPCI rows kept with x_row_role smoothed_excluded and x_main False (11.12); no rent rows above commune (no model-built aggregates). Prices: mean of logs stays the main statistic (11.8; median in x_median_pm2); 2026 (January-June) has x_row_role incomplete_period and x_main False. Per m2 on both sides (11.7). Pairing within segment only (11.4): rent segments flat, flat_r12, flat_r3p, house all have the same DVF segment (flats split 1-2 vs 3+ main rooms), so no mixed-segment rows; 2018 rents have flat and house only. half_A/half_B stay (random by object, 11.2); tlag fields null. period_block: cdl2018_cesaer, cdl2022on_anil (rent model change between editions, 11.10), dvf_all. x_lag_quarters 4 for prices (calendar years do not overlap), null for rents (no lag with independent noise).

Rows by x_row_role x side:

| x_row_role | side | x_main | rows |
|---|---|---|---|
| incomplete_period | price | False | 44997 |
| main | price | True | 637217 |
| main | rent | True | 65780 |
| smoothed_excluded | rent | False | 564342 |

Smoothed rent rows kept and flagged: 564,342; incomplete-period price rows: 44,997.

x_main cells by level (area x year; segment cells = area x year x segment with both sides):

| level | rent_area_periods | price_area_periods | both_sides_area_periods | both_sides_segment_cells | areas_both | periods_both |
|---|---|---|---|---|---|---|
| commune | 27075 | 368722 | 25170 | 57395 | 5854 | 2018-2025 |
| departement | 0 | 1116 | 0 | 0 | 0 |  |
| epci | 0 | 14064 | 0 | 0 | 0 |  |
| national | 0 | 12 | 0 | 0 | 0 |  |
| region | 0 | 156 | 0 | 0 | 0 |  |

Sanity slope on x_main rows only (descriptive OLS; prices with >= 5 sales):

| level | comparison | beta_f_ols | beta_r_ols | product | N | n_areas | n_cells | periods | segment |
|---|---|---|---|---|---|---|---|---|---|
| commune | within geo_departement x period x segment | 0.343 | 1.842 | 0.631 | 47618 | 5300 | 1659 | 2018-2025 | all four segments |
| commune | period x segment effects only | 0.464 | 1.637 | 0.759 | 47628 | 5300 | 18 | 2018-2025 | all four segments |
| commune | within geo_departement x period x segment | 0.305 | 1.954 | 0.595 | 14485 | 3526 | 465 | 2018-2025 | flat |
| commune | period x segment effects only | 0.43 | 1.664 | 0.716 | 14485 | 3526 | 5 | 2018-2025 | flat |
| commune | within geo_departement x period x segment | 0.296 | 2.085 | 0.616 | 7932 | 2340 | 372 | 2022-2025 | flat_r12 |
| commune | period x segment effects only | 0.43 | 1.705 | 0.733 | 7932 | 2340 | 4 | 2022-2025 | flat_r12 |
| commune | within geo_departement x period x segment | 0.346 | 1.786 | 0.619 | 8497 | 2509 | 371 | 2022-2025 | flat_r3p |
| commune | period x segment effects only | 0.485 | 1.526 | 0.741 | 8498 | 2509 | 4 | 2022-2025 | flat_r3p |
| commune | within geo_departement x period x segment | 0.408 | 1.712 | 0.698 | 16704 | 4170 | 451 | 2018-2025 | house |
| commune | period x segment effects only | 0.5 | 1.656 | 0.829 | 16713 | 4170 | 5 | 2018-2025 | house |
