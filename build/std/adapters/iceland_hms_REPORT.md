# Adapter report: iceland_hms

Adapter `std/adapters/iceland_hms.py`, version 1.1 (2026-11-15), built 2026-11-15 02:25. Config `std/configs/iceland_hms.json`.
Records `D:\Housing Analysis\STD_20261114\records\iceland_hms.parquet` (sha256 7f217df33bc746f732f3ac36ad2b47b7fcf630f0cfb68730497c1b73037a9e18), 257,928 rows. Validation with
`std/common.py validate_records`: errors none; warnings: rent: n 100,463, median value_nominal 1,800,000; price: n 157,465, median value_nominal 40,000,000.
CPI: deflated by std/cpi/ISL.csv (quarterly where available, else annual; 2020 = 100). Bands: {"field_map": {"small_area_smsv_2021": "geo_small_area_smsv_2021", "larger_area_tlsv": "geo_larger_area_tlsv", "postcode": "geo_postcode", "municipality": "geo_municipality", "region_landshluti": "geo_region_landshluti", "national": "geo_national"}, "B1": "filled from ['small_area_smsv_2021']; 0.997 of rows have a code", "B2": "no admin level supplies a code", "B3": "no admin level supplies a code", "B4": "filled from ['region_landshluti']; 1.000 of rows have a code", "B5": "filled from ['small_area_smsv_2021', 'postcode']; 1.000 of rows have a code"}.

Everything below is a description of the records. The slope is a sanity check, not a result.

## Sources
- D:/Housing Data/is_hms_kaupskra_20261114/kaupskra.csv (48,846,458 bytes, sha256 c13ba28bf065559d33debe7e32113663cd8267f06ab6059432650e9dd050b64b)
- D:/Housing Data/is_hms_kaupskra/raw/leiguskra.csv (30,126,573 bytes, sha256 936e93ef070fe6b2320726c45b833610e1e2d01ca0f2b96db7923294bd835442)
- D:/Housing Data/is_hms_stadfangaskra_20261114/raw/Stadfangaskra.csv (38,308,146 bytes, sha256 2e6e10525a11fd64874d6127ef7c5151d87afa387adaa989a01cf9977ac18c58)
- D:/Housing Data/is_hms_kaupskra/raw/stadfangaskra_mirror_flother/stadfangaskra.csv (26,305,241 bytes, sha256 26384f1c7d0fad797378d9898d439d37d283052abe2301a06cdd248f933795a8)
- D:/Housing Data/is_hms_kaupskra/raw/lmi_wfs_Hagstofan__smasvaedi_2021\page_0000000.geojson (6,274,141 bytes, sha256 5e87707cfc21771e401bb6274dd55cd6c84b03e8c25c15b09d373d2c40c05995)
- D:/Housing Data/is_hms_kaupskra/raw/lmi_wfs_Hagstofan__smasvaedi_2021\page_0000200.geojson (1,124,931 bytes, sha256 5e55eb616bd57e7353a9910361082b72ce733ee770a9a57dc2682372e344e607)

Licence: HMS open data (reuse with attribution to HMS); Stadfangaskra snapshot 2022 CC BY 4.0; LMI small-area boundary
terms unconfirmed. Microdata are not redistributed.

## Rows by side, concept and type
| side | concept | type | n | objects | median_value |
|---|---|---|---|---|---|
| price | transaction | flat | 116,701 | 64,220 | 38,100,000 |
| price | transaction | house | 40,764 | 27,902 | 48,000,000 |
| rent | contract_stock | flat | 83,495 | 28,059 | 1,800,000 |
| rent | contract_stock | house | 16,968 | 6,475 | 1,608,000 |

## Rows by year (contract or issue date)
| yr | price | rent |
|---|---|---|
| 2006 | 4,294 | 0 |
| 2007 | 10,645 | 0 |
| 2008 | 3,387 | 0 |
| 2009 | 1,452 | 0 |
| 2010 | 2,413 | 0 |
| 2011 | 4,099 | 8,715 |
| 2012 | 4,952 | 7,803 |
| 2013 | 5,855 | 8,160 |
| 2014 | 6,509 | 8,213 |
| 2015 | 8,128 | 7,828 |
| 2016 | 9,073 | 7,343 |
| 2017 | 8,848 | 6,737 |
| 2018 | 9,588 | 7,048 |
| 2019 | 9,239 | 8,430 |
| 2020 | 11,743 | 9,585 |
| 2021 | 12,970 | 9,031 |
| 2022 | 9,305 | 8,166 |
| 2023 | 8,066 | 3,404 |
| 2024 | 10,754 | 0 |
| 2025 | 9,614 | 0 |
| 2026 | 6,531 | 0 |

## Flags
| side | n | nonstandard_let | regulated | social | renewal | no_object_id | new_build |
|---|---|---|---|---|---|---|---|
| price | 157,465 | 0 | 0 | 0 | 0 | 0 | 15,884 |
| rent | 100,463 | 13,667 | 0 | 0 | 0 | 0 |  |

flag_nonstandard_let = part of a unit let (leased area below 80 percent of the registered unit area). flag_social,
flag_regulated: not observable (False). flag_renewal: not observed (null).

## Dropped rows by reason (raw file -> records)
| side | reason | dropped | remaining |
|---|---|---|---|
| price | not a residential unit (TEGUND not Fjolbyli/Einbyli/Serbyli) | 30,874 | 203,422 |
| price | HMS unusable for statistics (family, part share, multi-unit, other non-market) | 40,769 | 162,653 |
| price | unit not completed (FULLBUID = 0) | 5,055 | 157,598 |
| price | multi-unit deed (EMNR + SKJALANUMER on several rows) | 18 | 157,580 |
| price | missing price, date or FASTNUM | 0 | 157,580 |
| price | floor area outside 15-400 m2 (flats) / 30-1000 m2 (houses) | 66 | 157,514 |
| price | exact duplicate (unit, date, price) | 49 | 157,465 |
| rent | not a residential unit (TEGUND) | 39 | 120,519 |
| rent | HMS unusable for statistics | 6,320 | 114,199 |
| rent | multi-unit lease document (EMNR + SKJALNR) | 12,550 | 101,649 |
| rent | missing rent, date or FASTNUM | 0 | 101,649 |
| rent | exact duplicate (type, unit, date, rent); content-based choice | 1,186 | 100,463 |

## Same-object pairs and instruments (main samples: standard lets, contract_new rents, transaction prices)
Rent records with a same-unit sale within 365 days: 12,318. Units with at least one main-sample sale
and one main-sample lease (any distance): 19,644. Pairs below keep one lease per sale (nearest), as
in the V2 ladder. price_instrument = another sale more than 365 days from both pair dates (prev_sale: before both).
rent_instr_distinct_180d = another main-sample letting of the object at least 180 days from the pair letting that
does not repeat the previous registered rent exactly (SPEC 10.11, x_same_rent_as_prev); 365d and 400d are the
robustness gaps; rent_instr_any_400d (any other letting >= 400 days, repeats allowed) is the old Taiwan ledger rule.
Main samples exclude renewals (flag_renewal True; SPEC 10.12). both_instruments uses the 180-day distinct rule.

| type | pairs_one_per_sale | objects | price_instrument | prev_sale | rent_instr_distinct_180d | rent_instr_distinct_365d | rent_instr_distinct_400d | rent_instr_any_400d | both_instruments | median_gap_days |
|---|---|---|---|---|---|---|---|---|---|---|
| flat | 9,697 | 8,592 | 7,530 | 4,905 | 6,177 | 5,648 | 5,368 | 5,685 | 4,938 | 98 |
| house | 881 | 847 | 569 | 325 | 373 | 328 | 306 | 321 | 242 | 151 |
|  | 10,578 | 9,438 | 8,099 | 5,230 | 6,550 | 5,976 | 5,674 | 6,006 | 5,180 | 102 |

## Descriptive within-cell OLS slope (sanity check, not a result)
ln(12 x monthly rent) on ln(price), one pair per sale, no controls, cell x sale year x type effects, singletons dropped,
1st/99th percentile trim of ln rent and ln price within sale year x type in the pair sample, SE clustered on the
record cluster field (tlsv, else postcode).

| cell | sample | N | cells | clusters | ols_slope | cluster_se |
|---|---|---|---|---|---|---|
| geo_small_area_smsv_2021 x sale year | pooled | 9,309 | 1,802 | 42 | 0.511 | 0.012 |
| geo_small_area_smsv_2021 x sale year | flat | 8,852 | 1,630 | 42 | 0.512 | 0.013 |
| geo_small_area_smsv_2021 x sale year | house | 457 | 172 | 25 | 0.494 | 0.048 |
| geo_larger_area_tlsv x sale year | pooled | 9,964 | 710 | 42 | 0.499 | 0.011 |
| geo_larger_area_tlsv x sale year | flat | 9,273 | 533 | 42 | 0.504 | 0.011 |
| geo_larger_area_tlsv x sale year | house | 691 | 177 | 34 | 0.461 | 0.016 |
| geo_postcode x sale year | pooled | 9,793 | 677 | 52 | 0.504 | 0.012 |
| geo_postcode x sale year | flat | 9,240 | 489 | 52 | 0.506 | 0.012 |
| geo_postcode x sale year | house | 553 | 188 | 36 | 0.468 | 0.042 |

## Comparison with the existing ledger
Existing V2 ledger (results/ledger/iceland_hms.csv, intl/nordic_si_ladder/ladder_v2.py), flats, same property,
small area (smsv 2021) x sale year: C0 OLS all pairs 0.505 (N 8,838); C0 forward IV other sale 0.550 (N 6,744); C1 forward
IV 0.195; C2 forward IV 0.136 (N 6,744); C2 both-way IV 0.167 / 0.399, product 0.067 (N 3,843, other lease with a different
rent). Postcode x sale year C0 OLS 0.496 (N 9,263). The descriptive C0 slope above (flats, small area x sale year) is
comparable to the C0 OLS all-pairs row: 0.516 vs 0.505.

Expected differences from the ledger:
- Sales come from the 2026-11-14 kaupskra copy (the ledger used 2026-10-24); 897 more contracts, none relevant to the
  2011-2023 lease overlap except a few late-registered ones.
- Part-unit leases (leased area below 80 percent of the unit) were dropped by the ledger build; here they are kept and
  flagged (flag_nonstandard_let). The main sample of the engine drops them, so pairs should match.
- No trim here; the ledger trimmed ln price and ln rent within year x type on the clean universes (sales and leases),
  whereas this check trims within the pair sample by sale year x type. SPEC 3.7 says period x type; the engine decides.
- Small areas: the ledger used the January 2022 address snapshot (units with later addresses had no small area); here the
  current register (2026-11-14) assigns them, so the small-area samples are slightly larger.
- Pairs here: one per sale, nearest lease within 365 days; the ledger's pair rule is the same.
- Rent instrument: the ledger required a different rent from the pair rent; SPEC 10.11 excludes other leases that repeat
  the previous registered rent of the unit exactly (x_same_rent_as_prev; 16,890 of 100,463 leases). The two rules differ
  only when a repeat sits elsewhere in the unit's sequence, so counts are close but not identical.
- Rent concept (SPEC 10.15): common.py does not accept 'contract_registered_partial', so rents carry concept
  'contract_stock' with x_concept_detail = 'contract_registered_partial' (coordinator instruction).

## Problems found
- Leases end in 2023 (2023 partial: 3,404 records); no public lease microdata after 2023.
- 12,550 lease rows are on multi-unit lease documents and cannot be allocated (dropped).
- 23,874 leases (24 percent) let part of a unit (flagged). Most are rooms or parts of large units.
- 16,890 leases repeat the previous lease's rent of the same unit (possible re-registrations of one tenancy).
- 710 sales and 2 leases have no small area (address not in either register or outside the polygons).
- The registry's 'rooms' field is missing for about 13 percent; categorical trait columns keep 'na' as a category.

## Decisions
Decisions:
Settled by the coordinator (SPEC 10.11, 10.15, 10.16) and implemented: Iceland stays Tier 1 with a reliability cap and is
not pooled with market contract rents; rent concept recorded as contract_stock + x_concept_detail
'contract_registered_partial' because common.py's concept list lacks the new value (common.py should add it, then the
adapter switches back); distinct-tenancy rent instrument via x_same_rent_as_prev; multi-unit lease documents and deeds
dropped and counted. Small-area results are not published until the LMI boundary licence is confirmed.
Still open for the user:
1. HMS 'unusable' sales (40,769 residential rows: family transfers, part shares, other non-market) are dropped, not
   flagged, because SPEC has no price-side flag.
2. Traits are current register values for both sides (not at the transaction date); new_build is derived (sale year -
   year built <= 1).
