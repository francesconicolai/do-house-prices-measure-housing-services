# Adapter report: gb_zoopla_lr

Adapter version 1.0 (2026-11-14); built 2026-11-14T23:17:13. Records: `D:\Housing Analysis\STD_20261114\records\gb_zoopla_lr.parquet` (sha256 e39ac37e77e1b665d3a5f0943d0dd1277e614cae2f5a9f26bc3b7d98999fa175), 28,607,516 rows.

## Sources

- `D:\Housing Analysis\HOUSING_YIELDS_20261104\data\base.parquet`: 398,267,419 bytes, sha256 b3901e850b8fd7f0150120e0068f77f0c7477b129972fadc320494df86d39cf3
- `D:\Housing Analysis\HOUSING_YIELDS_20261104\data\rent_text_flags.parquet`: 6,425,737 bytes, sha256 585e0145fc337f21e3e36d84a78902a00279db9daaafc4c7a56bf0542782f183
- `D:\Housing Analysis\LISTING_TRANSACTION_MECHANISMS_20261031\linkage\ppd_address_transactions.parquet`: 2,127,026,576 bytes, sha256 302e7a542fef4eb6a4d4c126db291094c89d91ca8f0ca3436623951967b4d6dd
- `D:\Housing Data\gb_cdrc_household_churn\derived\housing_postcode_geography.parquet`: 8,594,379 bytes, sha256 3d9bdbebae2f35c31c2e8cb4b333d588208e8853cb5f36a4c685edc195e9e5d7
- `C:\Users\A2110141\Dropbox\Work\Research\Projects\Owning_Is_Not_Renting\external\ons\lad23_rgn23_lookup.csv`: 13,581 bytes, sha256 bb320011f88e2c1931ded56c9edf193cce05ffbbb1e052181c80273e36a6f1f0

## Rows by side, concept and type

| side | concept | type | n |
|---|---|---|---|
| price | transaction | flat | 4,695,691 |
| price | transaction | house | 22,269,911 |
| price | transaction | other | 107,571 |
| rent | asking | flat | 245,144 |
| rent | asking | house | 1,018,829 |
| rent | asking | other | 270,370 |

## Rows by side and year

| side | year | n |
|---|---|---|
| price | 1995 | 744,469 |
| price | 1996 | 904,541 |
| price | 1997 | 1,030,696 |
| price | 1998 | 991,657 |
| price | 1999 | 1,134,068 |
| price | 2000 | 1,068,619 |
| price | 2001 | 1,182,033 |
| price | 2002 | 1,285,124 |
| price | 2003 | 1,180,893 |
| price | 2004 | 1,182,952 |
| price | 2005 | 1,023,476 |
| price | 2006 | 1,281,666 |
| price | 2007 | 1,227,977 |
| price | 2008 | 621,521 |
| price | 2009 | 604,653 |
| price | 2010 | 641,096 |
| price | 2011 | 640,293 |
| price | 2012 | 650,186 |
| price | 2013 | 770,800 |
| price | 2014 | 895,964 |
| price | 2015 | 897,038 |
| price | 2016 | 901,832 |
| price | 2017 | 888,775 |
| price | 2018 | 857,823 |
| price | 2019 | 823,172 |
| price | 2020 | 699,654 |
| price | 2021 | 869,723 |
| price | 2022 | 551,244 |
| price | 2023 | 421,098 |
| price | 2024 | 462,737 |
| price | 2025 | 503,652 |
| price | 2026 | 133,741 |
| rent | 2008 | 818 |
| rent | 2009 | 21,435 |
| rent | 2010 | 30,282 |
| rent | 2011 | 25,335 |
| rent | 2012 | 1,941 |
| rent | 2013 | 175,258 |
| rent | 2014 | 207,848 |
| rent | 2015 | 159,293 |
| rent | 2016 | 174,878 |
| rent | 2017 | 173,806 |
| rent | 2018 | 204,637 |
| rent | 2019 | 225,182 |
| rent | 2020 | 121,708 |
| rent | 2021 | 11,922 |

## Dropped rows by reason

| reason | n |
|---|---|
| rent: base rental rows | 3,576,980 |
| rent: dropped, no UPRN | 2,005,166 |
| rent: dropped, repeat record of the same UPRN x listing | 0 |
| rent: dropped, annual rent outside 2,000-500,000 | 977 |
| rent: dropped, EPC floor area missing or outside 15-1,000 (rent in range) | 20,952 |
| rent: dropped, no date | 15,542 |
| price: PPD rows | 31,346,259 |
| price: dropped, category B | 1,795,392 |
| price: dropped, category A but price outside 20,000-10,000,000 | 245,883 |
| price: dropped, no UPRN (no direct UPRN and address key unmatched) | 2,231,561 |
| price: dropped, address key maps to several UPRNs | 250 |

## Same-object availability (descriptive)

- obj_rent: 1,002,582
- obj_rent_and_price: 971,875
- rent_records_with_sale_365: 199,375
- obj_2plus_lets: 318,524
- obj_2plus_sales: 639,444
- price records with floor area and bedrooms (deed-linked sale listings, usable for the area ladder): 2,144,476
- Instruments available: price by another sale of the same UPRN (1995-2026, previous and next), rent by another letting of the same UPRN; split halves by UPRN for the area ladder.

## Sanity check (not a result)

Descriptive OLS of ln rent on ln price, houses, nearest sale within 365 days, within sector x letting quarter, no controls: 0.480 (N 138,037).

## Notes

- CPI: deflated by std/cpi/GBR.csv (quarterly where available, else annual; 2020 = 100).
- Rent records: Zoopla rental listings with a UPRN and EPC floor area (first record per UPRN x listing), 2008-11 to 2021-06; asking rent x 52. Price records: HM Land Registry category-A sales 1995-2026 linked to a UPRN directly or through a unique address key; traits only where the sale is deed-linked to a Zoopla sale listing. C2 is the paper's hedonic set (rental-listing bedrooms, bathrooms, receptions; EPC floor area, floor level, age band, SAP, built form; property type); new build, EPC rooms and listing text flags are carried but not in C2. C1 = property type and log floor area (SPEC 3.5; the old ladder's C1 also held bedrooms). flag_nonstandard_let = sharers, students, short let, company let or bills included in the rental listing text. value_real is null until std/cpi/GBR.csv (ONS D7BT) exists. Bands come from std/geo/gb_zoopla_lr_units.parquet when that file exists.
- Floor level: the old pair builds coded the raw value "NO DATA!" as an upper floor; here it is missing (trait_floor_g null).
- Validation warnings: rent: n 1,534,343, median value_nominal 9,620; price (2M-row sample): price: n 2,000,000, median value_nominal 152,000
