# Adapter report: sg_hdb

Adapter version 1.0 (2026-11-14); built 2026-11-14 22:57. Script `std/adapters/sg_hdb.py`. Records `D:/Housing Analysis/STD_20261114/records/sg_hdb.parquet` (1,206,445 rows) and `sg_hdb_meta.json`.

## Sources and hashes

- `D:/Housing Data/sg_hdb/raw/hdb_resale_1990_1999.csv` sha256 `2e064923f41cc96536db04c978901695aa0191022829895cf4ce177e42afad57`
- `D:/Housing Data/sg_hdb/raw/hdb_resale_2000_2012feb.csv` sha256 `5f6a72bd7b9120281863beb1fc4c89aa5f4923f00b0f6c52494c4347363f2c36`
- `D:/Housing Data/sg_hdb/raw/hdb_resale_2012mar_2014.csv` sha256 `6a16e2dc78f70048ec1a522b59a9727581c36e45e02022641c53e755a7657c72`
- `D:/Housing Data/sg_hdb/raw/hdb_resale_2015_2016.csv` sha256 `4ff7ce4a4f642fb384d2b75a42e75b0477e50005f4aaa9989591a7a92507d185`
- `D:/Housing Data/sg_hdb_20261114/raw/hdb_resale_2017_onwards.csv` sha256 `caa81191b9d770b808570986599be6d45ef968bc92035e4785331b2ae48ab802`
- `D:/Housing Data/sg_hdb_20261114/raw/hdb_renting_out_2021_onwards.csv` sha256 `b6e2905f6698a715ba1af7fd38ffaad61758ca8aa937ad1c9e9788dad2068ac2`
- `D:/Housing Data/sg_hdb/raw/hdb_property_information.csv` sha256 `d528ea2d6fc3f57ab4c8199ed15ea5eaac0109fe659e09ef91910dfe417af2eb`

The October copies of hdb_resale_2017_onwards.csv and hdb_renting_out_2021_onwards.csv in D:/Housing Data/sg_hdb/raw are superseded by the 2026-11-14 refresh and not read.

## Label harmonisation

- Flat types after recoding: rent ['1 ROOM', '2 ROOM', '3 ROOM', '4 ROOM', '5 ROOM', 'EXECUTIVE']; resale ['1 ROOM', '2 ROOM', '3 ROOM', '4 ROOM', '5 ROOM', 'EXECUTIVE', 'MULTI-GENERATION'] (rent '3-ROOM' -> '3 ROOM'; resale 'MULTI GENERATION' -> 'MULTI-GENERATION').
- Towns: rent 'CENTRAL' -> 'CENTRAL AREA'. Towns only in rents after recoding: ['TENGAH']; only in resales: ['LIM CHU KANG'] (Tengah is new, with no resale yet; Lim Chu Kang only in 1990s resales).
- Rent blocks 9,739, of which 9,535 have a resale; rent objects (block x flat type) 15,546, of which 15,243 have a resale of the same type. Unmatched rent blocks are mostly new blocks still inside the minimum occupation period.
- Block attributes (hdb_property_information.csv) found for 98.4% of resales and 99.9% of rents.

## Rows

| side | concept | rows | objects | first | last |
|---|---|---:|---:|---|---|
| price | transaction | 990,976 | 17,932 | 1990-01 | 2026-11 |
| rent | contract_mixed | 215,469 | 15,546 | 2021-01 | 2026-10 |

Rows by flat type:

| flat type | price | rent |
|---|---:|---:|
| 1 ROOM | 1,325 | 64 |
| 2 ROOM | 13,786 | 5,026 |
| 3 ROOM | 311,184 | 70,382 |
| 4 ROOM | 380,020 | 77,811 |
| 5 ROOM | 210,426 | 50,542 |
| EXECUTIVE | 73,677 | 11,644 |
| MULTI-GENERATION | 558 | 0 |

Rows by year:

| year | price | rent |
|---|---:|---:|
| 1990 | 12,505 | 0 |
| 1991 | 12,855 | 0 |
| 1992 | 14,503 | 0 |
| 1993 | 18,116 | 0 |
| 1994 | 26,373 | 0 |
| 1995 | 27,289 | 0 |
| 1996 | 34,919 | 0 |
| 1997 | 31,759 | 0 |
| 1998 | 51,095 | 0 |
| 1999 | 57,782 | 0 |
| 2000 | 34,862 | 0 |
| 2001 | 38,055 | 0 |
| 2002 | 36,098 | 0 |
| 2003 | 29,003 | 0 |
| 2004 | 29,112 | 0 |
| 2005 | 30,045 | 0 |
| 2006 | 27,427 | 0 |
| 2007 | 26,982 | 0 |
| 2008 | 27,262 | 0 |
| 2009 | 30,482 | 0 |
| 2010 | 34,854 | 0 |
| 2011 | 22,281 | 0 |
| 2012 | 23,198 | 0 |
| 2013 | 16,097 | 0 |
| 2014 | 16,096 | 0 |
| 2015 | 17,780 | 0 |
| 2016 | 19,373 | 0 |
| 2017 | 20,509 | 0 |
| 2018 | 21,561 | 0 |
| 2019 | 22,186 | 0 |
| 2020 | 23,333 | 0 |
| 2021 | 29,087 | 38,882 |
| 2022 | 26,720 | 33,612 |
| 2023 | 25,754 | 36,855 |
| 2024 | 27,832 | 36,508 |
| 2025 | 25,084 | 39,099 |
| 2026 | 22,707 | 30,513 |

## Dropped rows by reason

- price: resale price or floor area missing or non-positive, or month unparsed: 0
- rent: monthly rent missing or non-positive, or month unparsed: 0

Rows read: {'resale': 990976, 'rent': 215469}.

## Geography and bands

- `geo_block`: 100.0% filled, 10,237 units
- `geo_street`: 100.0% filled, 627 units
- `geo_town`: 100.0% filled, 28 units
- `geo_region`: 100.0% filled, 5 units
- `geo_national`: 100.0% filled, 1 units

Bands: {'B1': 'null: no admin level assigned to B1', 'B2': 'from units of block; band level town', 'B3': 'null: no admin level assigned to B3', 'B4': 'from units of block; band level region', 'B5': 'from units of block; band level national'}. value_real: no CPI file std\cpi\SGP.csv; value_real left null.

## Same-object pairs and instruments (counted here; the engine forms its own)

- Rent records with a resale of the same block x flat type within 365 days: 198,000 records, 14,521 objects, 9,334 blocks. Each record can pair with several resales; counts use the nearest one.
- With a price instrument (another resale of the object > 365 days from both pair dates): 197,570; with a rent instrument (another approval of the object >= 180 days from the pair approval): 197,386; both: 197,058.
- Instruments here are other flats of the same type in the same block (no unit identifier), not the same flat. Split halves of records within block x flat type x period are also possible (instruments.split_half).

## Descriptive OLS slope within cells (sanity check, not a result)

ln annual rent on ln nominal resale price of the nearest same-block same-type resale within 365 days, record level, no trims, no instrument. Controls come from the resale record.

| cell | controls | slope | N | cells |
|---|---|---:|---:|---:|
| street x quarter | C0 | 0.418 | 197,227 | 12,118 |
| street x quarter | C1 | 0.215 | 197,227 | 12,118 |
| town x flat type x quarter | C0 | 0.268 | 197,903 | 2,834 |
| town x flat type x quarter | C1 | 0.280 | 197,903 | 2,834 |
| town x flat type x quarter | C2 | 0.275 | 197,903 | 2,834 |

## Comparison with the ledger and expected differences

- Ledger (results/ledger/sg_hdb.csv, intl/asia_mena_area/sg_hdb_ladder_v2.py): blocks within town x flat type x year, C2, split-half IV both ways 0.392 / 1.026 / product 0.403 (N 22,941 block x type x year cells); OLS on the same cells and other-wave rows 0.38-0.39. Wiki ([[Beta_Other_Countries]]): 0.41-0.43 at N 50,331 (older build, intl/singapore/01_block_beta.py).
- Expected differences: the ledger averages records into block x flat type x year cells and instruments with split halves; the sanity slope above uses record-level pairs (rent record with its nearest resale), so measurement error in a single resale price attenuates it more. The ledger used resales 2015-2026 and rents to 2026-09; the records carry resales from 1990 and rents to 2026-10 (resales to 2026-11).

## Decisions for the user

1. Object: block x flat type (the registry link) rather than block alone, so the engine never pairs a 3-room rent with a 5-room sale. geo_block carries the block for block-level cells.
2. Cluster: geo_town (SPEC: finest admin level at or above B1; std/geo gives no B1 level for Singapore, streets and blocks have no population). That gives 27 clusters; the ledger clustered by block. E1 "within B1 x period" is undefined here; street x period is the finest cell (config cell_levels).
3. Pair multiplicity: each block x type has many rents and resales per year; the engine needs a rule (nearest sale per rent record, or cell means) because pairs are not one-to-one.
4. Concept contract_mixed: approvals mix new and renewed tenancies (flag_renewal null). flag_social is False (HDB resale and letting are market transactions in a regulated public segment).
5. value_real is null until std/cpi/SGP.csv exists (SingStat CPI all items, quarterly from 1961, is on disk at D:/Housing Data/sg_hdb/raw/singstat_cpi/sg_cpi_quarterly_allitems.csv).
