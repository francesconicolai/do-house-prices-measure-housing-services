# Adapter report: korea_seoul (14 November 2026, adapter v1.1.0, SPEC 10.7-10.9)

**Files**
- Adapter: `std/adapters/korea_seoul.py`
- Config: `std/configs/korea_seoul.json`
- Records: `D:/Housing Analysis/STD_20261114/records/korea_seoul.parquet` (9,414,946 rows; sha256 2da93fd4...fa59aea).
- Meta: `korea_seoul_meta.json`. It holds the bytes and SHA-256 of all 90 source files, row counts and drops.

**Checks**
- `validate_records` from `std/common.py` reports no errors. The one warning is expected: 2,220,014 rows have a null object_id because they are area-only (SPEC 10.8).
- `load_config` accepts the config.
- The sanity slopes rerun with `py std/adapters/korea_seoul.py --sanity`.

**Changes in v1.1 (coordinator, SPEC 10.7-10.9)**
1. Exact duplicate source rows are dropped before anything else. RTMS deduplication now also comes first.
2. The receipt-2024 lease ZIP is treated as complete. `flag_incomplete_source` has been removed.
3. Records without unit identity are area-only: `object_grain` 'area_only', `object_id` null, `object_level` 'cell', `geo_dong` kept. These are detached and multi-household houses, plus any record without a lot or floor. They enter only E3 and E4 (area estimands), never same-object pairs.
4. Main rent rows are `contract_new` (labelled new, 2021-2025). `contract_mixed` (unlabelled, 2011-2025) and `contract_stock` (renewals) are separate concepts. Officetels are type `other`.

## Sources
- Leases: `D:/Housing Data/kr_seoul_leases/raw/seoul_leases_2011.zip` .. `_2025.zip`, Seoul Open Data OA-21276, by receipt year. Encoding is CP949, except 2023 which is UTF-8-sig. The hashes agree with `SOURCE.md`.
- Sales 2006-2023: `D:/Housing Data/kr_molit_seoul_export/raw/<type>/<year>.csv`. These are 72 MOLIT contract-year exports in CP949, with 15 note lines skipped.
- Sales 2024-2026: `D:/Housing Data/kr_seoul_rtms/raw/seoul_rtms_rcpt_2024..2026.csv`, OA-21275 by receipt year. Rows with contract dates before 2024 are dropped because the MOLIT export covers them.

## Harmonisation

**Object and geography**
- Object: a matched cell, defined as gu x legal dong x land type x main lot x sub lot x floor x exclusive area to 0.01 m2. This follows `intl/seoul/seoul_rent_price.py`. A cell can hold several flats.
- Same-object designs use only `object_grain == 'parcel_floor_area'`.
- MOLIT files carry place names, not codes. Names were mapped to the Seoul codes through the modal code pair in the lease and RTMS files. 49 rows remain unmatched and are stored as `geo_dong` = `NAME:...`.
- MOLIT land type is set to 2 (mountain lot) when the lot number starts with the mountain-lot prefix, otherwise to 1.
- Geography fields: `geo_parcel`, `geo_dong` (also the cluster), `geo_gu`, `geo_city`.
- Bands are null because there are no geo or population files for Seoul.

**Area**
- MOLIT areas carry 4 decimals. They are rounded half-up to 0.01 m2.
- On 2023 apartments with odd decimals, half-up rounding matched lease cells 66 percent of the time, against 29 percent for truncation.
- 2024+ RTMS apartment parcels: 97.5 percent appear in the MOLIT 2019-23 sales, and 97.3 percent of their parcel x area keys do.
- For row houses and officetels the same figures are 66 to 93 percent.

**Rent and price values**
- Prices are in KRW.
- `value_nominal` = 12 x monthly cash rent + 0.04 x deposit (SPEC 3.2).
- `value_nominal_r025` and `_r060` give the same at 2.5 and 6 percent.
- `rent_cash_annual_nominal` is the cash rent alone.
- `deposit_nominal` is the deposit alone.
- `value_real` uses PROVISIONAL Korean CPI constants written into the adapter.

**Payment form and contract labels**
- `payment_form`: jeonse 3.73m, monthly 3.00m, unlabelled 10.
- `flag_nonstandard_let` marks rows whose payment label contradicts the amounts (763 rows).
- `flag_renewal` comes with `renewal_right_used`, the previous deposit and the previous rent.
- 1,278 rows in the 2024 file carry numeric status codes. They are treated as unlabelled because the codes are unverified.

**Type**
- Apartment and row/multi-family: `flat`.
- Officetel: `other`.
- Detached: `house`, area-only.
- The four-way `use_type` is kept.

## Lease rows by contract year (rent side, after deduplication)

| year | total | new (main) | renewal | unlabelled | apartment | row/multi | officetel | detached (area-only) |
|---|---|---|---|---|---|---|---|---|
| 2011 | 361,583 | 0 | 0 | 361,583 | 149,759 | 70,947 | 10,451 | 130,426 |
| 2012 | 357,405 | 0 | 0 | 357,405 | 154,118 | 72,068 | 12,512 | 118,707 |
| 2013 | 359,613 | 0 | 0 | 359,613 | 149,061 | 74,849 | 16,180 | 119,523 |
| 2014 | 389,160 | 0 | 0 | 389,160 | 165,534 | 76,762 | 20,744 | 126,120 |
| 2015 | 399,839 | 0 | 0 | 399,839 | 157,095 | 79,149 | 24,113 | 139,482 |
| 2016 | 389,016 | 0 | 0 | 389,016 | 155,644 | 78,752 | 27,419 | 127,201 |
| 2017 | 397,570 | 0 | 0 | 397,570 | 156,170 | 81,496 | 34,481 | 125,423 |
| 2018 | 426,779 | 0 | 0 | 426,779 | 166,386 | 87,855 | 39,791 | 132,747 |
| 2019 | 452,541 | 0 | 0 | 452,541 | 174,978 | 96,676 | 48,067 | 132,820 |
| 2020 | 478,919 | 0 | 0 | 478,919 | 186,097 | 105,975 | 53,630 | 133,217 |
| 2021 | 464,824 | 133,840 | 48,448 | 282,536 | 176,762 | 103,873 | 49,729 | 134,460 |
| 2022 | 569,963 | 293,568 | 133,485 | 142,910 | 223,403 | 122,977 | 62,801 | 160,782 |
| 2023 | 550,337 | 351,795 | 107,707 | 90,835 | 235,519 | 117,077 | 63,147 | 134,594 |
| 2024 | 544,023 | 394,565 | 125,734 | 23,724 | 210,189 | 125,107 | 78,398 | 130,329 |
| 2025 | 594,216 | 397,785 | 168,334 | 28,097 | 247,468 | 120,740 | 86,643 | 139,365 |
| 2026 | 59 | 46 | 13 | 0 | 29 | 18 | 6 | 6 |
| all | 6,735,847 | 1,571,599 | 583,721 | 4,580,527 | | | | |

**How the volumes compare across years**
- Contract years 2024 (544k) and 2025 (594k) are now in line with 2022-23 (550k-570k).
- The supposed 2024 shortfall came from the doubled 2025 ZIP.

**Rows by grain**
- Rent: parcel_floor_area 4,729,075; area_only 2,006,772.
- Price: parcel_floor_area 2,465,857; area_only 213,242.

## Sale rows by contract year

| year | apartment | row/multi | officetel | detached (area-only) |
|---|---|---|---|---|
| 2006 | 111,174 | 60,873 | 7,427 | 24,472 |
| 2007 | 53,019 | 52,123 | 13,292 | 15,371 |
| 2008 | 47,937 | 45,572 | 14,729 | 13,096 |
| 2009 | 72,961 | 36,517 | 12,581 | 10,990 |
| 2010 | 44,094 | 24,750 | 11,772 | 6,967 |
| 2011 | 54,222 | 29,242 | 10,353 | 8,312 |
| 2012 | 40,751 | 23,751 | 6,670 | 5,916 |
| 2013 | 67,760 | 27,936 | 6,345 | 6,935 |
| 2014 | 85,011 | 33,402 | 8,151 | 10,017 |
| 2015 | 119,660 | 53,050 | 11,802 | 18,047 |
| 2016 | 109,813 | 55,249 | 12,002 | 18,783 |
| 2017 | 104,660 | 49,104 | 10,731 | 15,395 |
| 2018 | 81,293 | 47,492 | 10,543 | 13,672 |
| 2019 | 74,606 | 41,691 | 10,104 | 10,009 |
| 2020 | 80,462 | 57,989 | 13,771 | 10,950 |
| 2021 | 41,639 | 57,082 | 17,932 | 8,799 |
| 2022 | 11,568 | 29,182 | 13,338 | 3,913 |
| 2023 | 33,642 | 21,329 | 7,741 | 2,333 |
| 2024 | 51,008 | 24,571 | 8,498 | 2,754 |
| 2025 | 69,803 | 31,498 | 10,708 | 3,511 |
| 2026 | 51,390 | 29,638 | 8,861 | 2,992 |

Total: 2,679,099 sale rows.

## Dropped rows

**Leases**
- 488,114 exact duplicates on all fields except receipt year.
  - 447,878 of them are found in the 2025 ZIP.
  - 446,382 are duplicates within the same ZIP. The coordinator counts 446,244 within the 2025 ZIP; the gap of 138 probably comes from ignoring the receipt-year field.
  - The other duplicates are spread over 2012-2024 at 0.1-1.6 percent per file. These are mostly late re-reports across receipt years.
- 1 row with a missing date.
- 2 rows with both amounts zero.

**MOLIT sales**
- 29,885 exact duplicates.
- 21,660 cancelled deals.

**RTMS sales**
- 6,003 exact duplicates, removed first.
- 18,187 cancelled deals.
- 12,627 rows with the same deal key as a cancelled record.
- 2,698 purchase-right sales.
- 1,492 rows with a contract date before 2024.

**Any source**
- 36 rows with no legal dong or area on unit-identified records.

## Same-object pairs and instruments (parcel_floor_area, standard lets)
- Pairs: 1,927,992 leases have a sale of the same cell within 365 days. They cover 316,332 cells.
  - By type: apartment 1.49m, row/multi 0.22m, officetel 0.22m.
  - By payment form: jeonse 1.31m, monthly 0.62m.
  - By year: between 98k and 167k a year, 2011-2025.
- Price instrument: among paired cells, 222,211 have two sales more than 365 days apart.
- Rent instrument: among paired cells, 269,924 have two lettings at least 180 days apart.
- These instrument counts are approximate. The exact SPEC 3.4 rule is applied by the engine.
- Split halves are also possible.

## Descriptive sanity slope (not a result)

**Method**
- Sample: apartments, parcel_floor_area grain.
- Trims: 1/99 log trims by contract year, applied to each side and each rent measure separately.
- Unit: cell-year means.
- Estimator: OLS within legal dong x year.
- C1 controls: ln area and its square.
- Standard errors: clustered by legal dong.
- The v1.1 changes leave every number unchanged. The area-only and duplicate rows never entered these samples.

| Sample | C0 | C1 | C1, cells with 2+ dates on each side |
|---|---|---|---|
| **New monthly cash, 2024-25 (main concept)** | 0.596 (N 20,919) | 0.471 (0.037) | **0.444 (0.077), N 3,287** |
| New monthly cash + 4% deposit, 2024-25 | 0.747 | 0.560 | 0.467, N 3,288 |
| New jeonse deposit, 2024-25 | 0.821 (34,528) | 0.633 | 0.563, N 6,713 |
| Monthly, unlabelled + labelled, cash + 4%, 2011-2023 | 0.728 (147,272) | 0.493 | 0.335, N 29,084 |
| Jeonse, all labels, 2011-2023 | 0.829 (302,802) | 0.589 | 0.519, N 74,941 |

## Comparison with the existing ledger (`results/ledger/korea_seoul_rtms.csv`)

**New monthly, 2024-25**
- Ledger: split-date IV 0.475 on 3,281 cell-years (C2). OLS on that sample 0.442.
- The repeat-date sanity sample here has 3,287 cells and gives 0.444, close to the ledger.
- The ledger N is counted after the singleton drop; the count before the drop was 3,357.
- Expected sources of difference:
  - controls: C1 here, C2 there (C2 adds floor and building age);
  - same-day averaging in the ledger build;
  - the ledger excluded leases with blank or unverified labels; here those are `contract_mixed`.

**New jeonse, 2024-25**
- Ledger OLS: 0.498 on 6,710 cells.
- Here: 0.563 on 6,713 cells, with C1 controls.

**2011-2023 rows**
- These are new. They use the MOLIT sales and fall under `contract_mixed`, a separate concept from the main rows.

## Problems
1. Detached and multi-household houses are area-only on both sides. They have no lot or a masked lot, and no floor. Their sale area is gross floor area while their lease area is the rented area.
2. 2011-2020 leases cannot be split into new and renewed contracts. The main concept therefore covers 2021-2025 only.
3. CPI constants are provisional. Bands are null.
4. Row houses and officetels match MOLIT areas less well, so their matched samples are thinner.
5. The OpenAPI record counts (2024: 1,114,387) probably include the same duplication. They were not rechecked because the key is blocked.

## Decisions for the user
- Supply `std/cpi/KOR.csv` to replace the provisional CPI constants.
- The registry note and the wiki statements on "2024 leases incomplete" need correcting by the coordinator or wiki maintainer. They were not edited here.
