# Adapter report: taiwan

Adapter `std/adapters/taiwan.py`, version 1.0 (2026-11-14), built 2026-11-14 23:19. Config `std/configs/taiwan.json`.
Records `D:\Housing Analysis\STD_20261114\records\taiwan.parquet` (sha256 07b7167517aa14210eee1796c14180d750e49e96b01a41f0b292d13ca5132559), 2,521,108 rows. Validation with
`std/common.py validate_records`: errors none; warnings: object_id null in 245459 rows (cannot enter same-object pairs); rent: n 455,233, median value_nominal 194,400; price: n 2,065,875, median value_nominal 7,860,000.
CPI: no CPI file std/cpi/TWN.csv; value_real left null. Bands: {"B1": "no admin level supplies a code", "B2": "filled from ['township']; 0.999 of rows have a code", "B3": "no admin level supplies a code", "B4": "filled from ['township', 'county']; 1.000 of rows have a code", "B5": "filled from ['township', 'county']; 1.000 of rows have a code"}.

Everything below describes the records. The slope is a sanity check, not a result.

## Sources
- D:/Housing Data/tw_plvr/raw/seasons/101S1_lvr_landcsv.zip (367 bytes, sha256 b7cf74d6dba980683e1490d3e89cd242e7e83af9fdd088ae13d8a8025fdceea2)
- D:/Housing Data/tw_plvr/raw/seasons/101S2_lvr_landcsv.zip (2,747 bytes, sha256 7a17cd91ebe3e94b2ef03acb356b35fa1c23d7a79a6afd48e66f1b9aa8d8fddc)
- D:/Housing Data/tw_plvr/raw/seasons/101S3_lvr_landcsv.zip (23,742 bytes, sha256 116818091b6e97da732ca373329cda9a5332b4fdc3606dadfe43db0313154aa6)
- D:/Housing Data/tw_plvr/raw/seasons/101S4_lvr_landcsv.zip (8,019,333 bytes, sha256 5766d1d3553e73f288a18793002a1151eca3108067a0a6c95826db886de429f6)
- D:/Housing Data/tw_plvr/raw/seasons/102S1_lvr_landcsv.zip (10,700,126 bytes, sha256 8da8002cb328540ae34439aafce8325f0ec8a23d113853299687b21e4506a979)
- D:/Housing Data/tw_plvr/raw/seasons/102S2_lvr_landcsv.zip (9,935,093 bytes, sha256 d0934acfc3ead230df552ec7abb6ce1c1926519777f282cc1e557b9622f95bea)
- D:/Housing Data/tw_plvr/raw/seasons/102S3_lvr_landcsv.zip (13,638,599 bytes, sha256 944657ee1c1ce2c6036ebfc2af05f9b2861b5409b3ac9fc1fa519e3ab0aebbe8)
- D:/Housing Data/tw_plvr/raw/seasons/102S4_lvr_landcsv.zip (12,072,799 bytes, sha256 fbc6287e467191a7adb0401e6333810a2796067381511760258d46d114bb311a)
- D:/Housing Data/tw_plvr/raw/seasons/103S1_lvr_landcsv.zip (12,411,047 bytes, sha256 87e0d27957b3676600b1521b42175f4d5de218c22d886aa6275c8d4cbb5afe0b)
- D:/Housing Data/tw_plvr/raw/seasons/103S2_lvr_landcsv.zip (9,902,128 bytes, sha256 bf2c8ecaa55464f0615cade070832a01d888296fb9350968d2e893fe6cc99fc8)
- D:/Housing Data/tw_plvr/raw/seasons/103S3_lvr_landcsv.zip (11,453,171 bytes, sha256 bcc8622b61de5167016100a4b6c657823233596fb252a49a59c2e8349e24652f)
- D:/Housing Data/tw_plvr/raw/seasons/103S4_lvr_landcsv.zip (9,775,168 bytes, sha256 b568d1c916878de1a9f5e80a6faa7ea9cfd969ba7dd38e33556692153675225d)
- D:/Housing Data/tw_plvr/raw/seasons/104S1_lvr_landcsv.zip (10,369,045 bytes, sha256 b2e3ad0d525ef9ea06b6a5b6d063aeeb762deca3f7258fdf9f4b5f63f0c3bc07)
- D:/Housing Data/tw_plvr/raw/seasons/104S2_lvr_landcsv.zip (8,307,937 bytes, sha256 0cace9095cb0e55a28b186b3222cf07d34b7f25a336839b924defbd627b302ea)
- D:/Housing Data/tw_plvr/raw/seasons/104S3_lvr_landcsv.zip (9,542,562 bytes, sha256 06f4c010c5ce9e182c70e0d19fec1fc886e6530da9ed10408fd082e7a8650501)
- D:/Housing Data/tw_plvr/raw/seasons/104S4_lvr_landcsv.zip (8,351,908 bytes, sha256 c2f5b9b5a05f9a59b66c7b708c24fcb13947f203b4cdd9e881226b63555b6ae8)
- D:/Housing Data/tw_plvr/raw/seasons/105S1_lvr_landcsv.zip (10,985,652 bytes, sha256 23c30fe2908dd780fb80bc660251d2691cc25894e6512ac82c20af1d8dcc50d5)
- D:/Housing Data/tw_plvr/raw/seasons/105S2_lvr_landcsv.zip (6,485,993 bytes, sha256 2ddb458fb295356c942a3c342f3ffc1ca1263fc9ba448a22a01de50f2c26a86b)
- D:/Housing Data/tw_plvr/raw/seasons/105S3_lvr_landcsv.zip (9,265,170 bytes, sha256 5740976101e49d46ff5a9b0087271b90c197ddadf1b9cb8e38af03adf79ecc49)
- D:/Housing Data/tw_plvr/raw/seasons/105S4_lvr_landcsv.zip (8,634,397 bytes, sha256 cc8802d7eed2ffb9115296693b77241310362ca481f22cb85e01d39d85217d6d)
- D:/Housing Data/tw_plvr/raw/seasons/106S1_lvr_landcsv.zip (9,311,950 bytes, sha256 62fab60a34bf96f5fb7cda68e093cafd2f8bab6f36f437a94759f12f1591a8a1)
- D:/Housing Data/tw_plvr/raw/seasons/106S2_lvr_landcsv.zip (8,333,532 bytes, sha256 d4bce8a25087430bce1720dfd4b10285f61a99a73caecd36994b210c136c9cf8)
- D:/Housing Data/tw_plvr/raw/seasons/106S3_lvr_landcsv.zip (10,066,972 bytes, sha256 0cb7d7b7bcd55791844b73494d1372d6899db15068316f9ceaddef4607eb3ac4)
- D:/Housing Data/tw_plvr/raw/seasons/106S4_lvr_landcsv.zip (10,412,119 bytes, sha256 acd53d3f3cb15c09b46dbe5f94ad345b98bdc0074641e88b4842ddc2852fb590)
- D:/Housing Data/tw_plvr/raw/seasons/107S1_lvr_landcsv.zip (10,576,946 bytes, sha256 4f14816ba2122030d9371b9eb27bea6e363a2e480f0c4aa46cb13311d6cc7306)
- D:/Housing Data/tw_plvr/raw/seasons/107S2_lvr_landcsv.zip (8,577,066 bytes, sha256 2a1fd6b8c37a879bf7752934666c8a12d6aa0ff40f66b906a197557b8e5003c0)
- D:/Housing Data/tw_plvr/raw/seasons/107S3_lvr_landcsv.zip (10,830,220 bytes, sha256 ec5e909bdc872c273cd6c8698227ff8fbbd4e44ecfc5cd4283d56a90262bd2bc)
- D:/Housing Data/tw_plvr/raw/seasons/107S4_lvr_landcsv.zip (9,710,543 bytes, sha256 de5fd5a5bed52d606956dc1536bc678a27696390a882d1145f25268d31207c1b)
- D:/Housing Data/tw_plvr/raw/seasons/108S1_lvr_landcsv.zip (9,605,214 bytes, sha256 6fc785ca96b32e490c731d99c1731ace7cbe37c4ee09484c9289816365911b23)
- D:/Housing Data/tw_plvr/raw/seasons/108S2_lvr_landcsv.zip (10,192,933 bytes, sha256 4df16dade4825c296f598ae047f58250fe0bce546840b519d9a75cab6a7f803a)
- D:/Housing Data/tw_plvr/raw/seasons/108S3_lvr_landcsv.zip (11,678,920 bytes, sha256 e5265f9a87a3540ccc3ce8a24586f52b3eb9569642a1eea7f8c4c3718e4eedcf)
- D:/Housing Data/tw_plvr/raw/seasons/108S4_lvr_landcsv.zip (10,900,348 bytes, sha256 3e0a35cb4041c512376908601c1190b45ea828ed3a7ad46407b5e7d0b29fb5cd)
- D:/Housing Data/tw_plvr/raw/seasons/109S1_lvr_landcsv.zip (11,069,296 bytes, sha256 88dd8fc77d1e56e128b91dd798a025da259aeecf8a75a6075cfe4f7ce71f4b92)
- D:/Housing Data/tw_plvr/raw/seasons/109S2_lvr_landcsv.zip (10,511,279 bytes, sha256 ddc628274d6e8edbacb3a237682b9d26207acf04b45caf1f4e0d0798b5016283)
- D:/Housing Data/tw_plvr/raw/seasons/109S3_lvr_landcsv.zip (16,689,629 bytes, sha256 d985c426b5deb98f0b3307d47080161dfa1ef15d276170492818a834e4b8d3f7)
- D:/Housing Data/tw_plvr/raw/seasons/109S4_lvr_landcsv.zip (14,072,198 bytes, sha256 e2986aaf442bd72776428427b3ac469e17191deaeee23459066754f8319c6e23)
- D:/Housing Data/tw_plvr/raw/seasons/110S1_lvr_landcsv.zip (12,980,622 bytes, sha256 e9becd8691f317d8a59d8186f2d0f0ddd22d94dc7510fd5f1419c3e98c1a13dc)
- D:/Housing Data/tw_plvr/raw/seasons/110S2_lvr_landcsv.zip (14,640,878 bytes, sha256 71e1d859b48e0b84fdf32d67466e9dc09de33da3c62c0183e9a6501233bf3fca)
- D:/Housing Data/tw_plvr/raw/seasons/110S3_lvr_landcsv.zip (13,150,994 bytes, sha256 a9f7b7df488f615c41377a2229e9787dd10f7195a9e1ab56ed3e48d99d2893f3)
- D:/Housing Data/tw_plvr/raw/seasons/110S4_lvr_landcsv.zip (16,739,145 bytes, sha256 092e4a221bd1e85c41c73a42c08e121e74751527f20a4e116fbee942956dc612)
- D:/Housing Data/tw_plvr/raw/seasons/111S1_lvr_landcsv.zip (15,442,794 bytes, sha256 5c624f4231b64a1735d405f1d0df44e77987e356ba59422cc7e3d208a4ade375)
- D:/Housing Data/tw_plvr/raw/seasons/111S2_lvr_landcsv.zip (15,874,863 bytes, sha256 5840bb8fdb4872a560f318ae52fa698b8232b734104af4ec34ee6c27e31f1e4f)
- D:/Housing Data/tw_plvr/raw/seasons/111S3_lvr_landcsv.zip (13,481,982 bytes, sha256 99d8bc596d64222e900bf1e584e2492455a29fca6cae171496ba3ff7c5dbad5e)
- D:/Housing Data/tw_plvr/raw/seasons/111S4_lvr_landcsv.zip (13,202,293 bytes, sha256 506fd6cffffde253223a531d85bd13f36b857bb729941d694a59f57b5f3862bc)
- D:/Housing Data/tw_plvr/raw/seasons/112S1_lvr_landcsv.zip (11,525,400 bytes, sha256 bfce4e0256476e41bdc7245a8b574a0a9aca4f95c6d6d6e0f667a52a678c555e)
- D:/Housing Data/tw_plvr/raw/seasons/112S2_lvr_landcsv.zip (14,035,621 bytes, sha256 fb02c7ab6969dfbf37c3307037f2b9eb7cb4799d5eab123bfa4d7f335eb38672)
- D:/Housing Data/tw_plvr/raw/seasons/112S3_lvr_landcsv.zip (14,876,099 bytes, sha256 4d9fa7be16bc9aba99e79c0f86ca27b32f46755de04e98e1dd2c8d8297b466c1)
- D:/Housing Data/tw_plvr/raw/seasons/112S4_lvr_landcsv.zip (16,714,295 bytes, sha256 39fe69d8dc89ec905a4427ed3b5abad03e2b0b048fe37257018be67b1bfd6491)
- D:/Housing Data/tw_plvr/raw/seasons/113S1_lvr_landcsv.zip (16,498,147 bytes, sha256 7c010c79421225c5b96bb0607f4d3b40ec99cf51558616589784195519ae7863)
- D:/Housing Data/tw_plvr/raw/seasons/113S2_lvr_landcsv.zip (19,127,935 bytes, sha256 e247d0f20365b790685b5e63a2197d40200e0f436ceb14f3ee88e16ecd095972)
- D:/Housing Data/tw_plvr/raw/seasons/113S3_lvr_landcsv.zip (20,978,409 bytes, sha256 87ffdebbeb59c51b1bb9cbaddeeedac27fbecd57e9024e53615b5ae33b80e5e0)
- D:/Housing Data/tw_plvr/raw/seasons/113S4_lvr_landcsv.zip (16,051,231 bytes, sha256 4bb63c1858d5bc6f821280a7d7dfa81b6daefa610e5dc47cb7f4fb53e330b913)
- D:/Housing Data/tw_plvr/raw/seasons/114S1_lvr_landcsv.zip (13,718,336 bytes, sha256 c541074f34f4c5ecde81e4926823d664a9eb9d09c2b020ba7179604c88bdeb2a)
- D:/Housing Data/tw_plvr/raw/seasons/114S2_lvr_landcsv.zip (14,868,369 bytes, sha256 9562aa1e268bb13698a3118bfaae366edf4499745a637456a953584e5ed2a23c)
- D:/Housing Data/tw_plvr/raw/seasons/114S3_lvr_landcsv.zip (15,018,542 bytes, sha256 a3b3b51c7cdc9b9790a51a78f232fb3875ca5e1ff2f12a32644109dd4ba962bc)
- D:/Housing Data/tw_plvr/raw/seasons/114S4_lvr_landcsv.zip (13,872,186 bytes, sha256 68315c006fa367834eaacf032ceccb22a114fc8798d87b8dac23cf5eb64030ab)
- D:/Housing Data/tw_plvr/raw/seasons/115S1_lvr_landcsv.zip (14,252,348 bytes, sha256 8d0bfbaea4fe56d7aa9876b8d587d51d6f69f3419ba1d4e5bab59ec198fe9fe2)
- D:/Housing Data/tw_plvr/raw/seasons/115S2_lvr_landcsv.zip (14,705,972 bytes, sha256 6b4c148bad106a235dddf214001d605ff9ffa45ac50561f7125c6d7fa795d4da)
- D:/Housing Data/tw_plvr/raw/seasons/115S3_lvr_landcsv.zip (16,508,126 bytes, sha256 f051aa476927cc419689cc0aa3c204748efeb2e870e42069dc7ca31abed7d26a)
- D:/Housing Data/tw_plvr/raw/tenday/20261001_opendata.zip (14,649,768 bytes, sha256 4c73eacffc317c5cc9b8d199bd633b5233d7a76a0699be256f9bba891b2f2319)
- D:/Housing Data/tw_plvr/raw/tenday/20261011_opendata.zip (14,257,734 bytes, sha256 d5ddeaaaf23e950727a6b987955ebc9961f00ef9e41dd00db816ae46aa0e124f)
- D:/Housing Data/tw_plvr/raw/current/20261021_lvr_landcsv.zip (1,581,173 bytes, sha256 8295980ee1a16117dd9fbb76a4242736b9acae5774d8a876363d9e66113aaf5b)
- D:/Housing Data/tw_plvr_20261114/raw/20261101_opendata.zip (15,833,834 bytes, sha256 ed05ea0c6772dc77448dd434387e95afa92e946616b80f4eeaf3082990c65bfe)
- D:/Housing Data/tw_plvr_20261114/raw/current_lvr_landcsv.zip (1,755,479 bytes, sha256 aa7e2accd37fe2d081a116641a12d0d07f1e31e9f354c8cb9e76e95c25601a1b)

Release zips hashed. Seasons, 10-day files of 20261001/20261011 and the 2026-10-21 release are read from their extracted CSV members under tw_plvr/raw/extracted (extracted 2026-10-24); the 2026-11-14 top-up zips are read directly.

Licence: Open Government Data License v1.0 (https://data.gov.tw/license), attribution: Department of Land Administration,
Ministry of the Interior, PLVR Open Data (plvr.land.moi.gov.tw). Microdata are not redistributed.

## Rows by side, concept and type
| side | concept | type | n | objects | median_value |
|---|---|---|---|---|---|
| price | transaction | flat | 1,592,993 | 1,163,385 | 7,520,000 |
| price | transaction | house | 472,882 | 377,542 | 8,700,000 |
| rent | contract_new | flat | 415,324 | 179,485 | 192,000 |
| rent | contract_new | house | 39,909 | 23,601 | 204,000 |

## Rows by year (contract date)
| yr | price | rent |
|---|---|---|
| 2012 | 86,522 | 5,371 |
| 2013 | 239,498 | 11,281 |
| 2014 | 191,683 | 10,881 |
| 2015 | 156,823 | 10,670 |
| 2016 | 149,309 | 12,547 |
| 2017 | 152,562 | 13,208 |
| 2018 | 149,737 | 15,216 |
| 2019 | 160,758 | 16,627 |
| 2020 | 169,743 | 20,956 |
| 2021 | 157,294 | 23,291 |
| 2022 | 111,054 | 31,252 |
| 2023 | 109,714 | 47,473 |
| 2024 | 114,943 | 72,299 |
| 2025 | 68,269 | 87,355 |
| 2026 | 47,966 | 76,806 |

## Flags
| side | n | nonstandard_let | regulated | social | renewal | no_object_id | new_build |
|---|---|---|---|---|---|---|---|
| price | 2,065,875 | 0 | 0 | 0 | 0 | 195,820 | 587,432 |
| rent | 455,233 | 56 | 0 | 212,385 | 63,667 | 49,639 |  |

flag_social = rental housing service field contains social housing (managed or sublet; MOI notes these rents can be
reported after discount). flag_nonstandard_let = rental type shared studio or shared room (SPEC 10.13); independent
studios are standard lets with x_independent_studio = True (robustness row). Both fields exist only in releases from
2023-10-21 on (x_rent_fields_available); earlier contracts are unflagged by construction, not known to be private.
flag_renewal (SPEC 10.12) = True where the remark mentions renewal (any year), False where the release carries the
post-2023-10 fields and the remark does not, null otherwise (x_renewal_status = 'renewal status unknown'; these stay in
the main row, labelled). x_same_rent_as_prev = the contract repeats the previous registered rent of the unit exactly. flag_regulated: none. no_object_id = flats
without a floor in the address and rows whose address could not be parsed into a unit key (kept for area estimands).

## Dropped rows by reason (raw files -> records)
| side | reason | dropped | remaining |
|---|---|---|---|
| price | raw main-table rows over all releases |  | 4,943,551 |
| price | malformed row (more or fewer fields than the header) | 0 | 4,943,551 |
| price | same serial number in several releases (latest release kept) | 49 | 4,943,502 |
| price | object not land+building (land only, building only, parking only) | 1,375,331 | 3,568,171 |
| price | more or fewer than one building in the transaction | 76,450 | 3,491,721 |
| price | building type not residential (office, shop, factory, other) | 79,736 | 3,411,985 |
| price | main use not residential | 362,353 | 3,049,632 |
| price | excluded remark (related parties, presale, government, auction, debt, parking only, shell, building right, joint development, split registration) | 647,361 | 2,402,271 |
| price | excluded sale remark (additions, urgent sale/purchase, defects, haunted, rooftop addition, odd lot, partial share) | 310,686 | 2,091,585 |
| price | transaction or contract date invalid or before 2012-08-01 | 22,534 | 2,069,051 |
| price | price outside 0.3m-300m NTD or net area outside 10-1000 m2 | 2,237 | 2,066,814 |
| rent | raw main-table rows over all releases |  | 863,324 |
| rent | malformed row (more or fewer fields than the header) | 0 | 863,324 |
| rent | same serial number in several releases (latest release kept) | 114 | 863,210 |
| rent | object without a building (land or parking lease) | 15,150 | 848,060 |
| rent | more or fewer than one building in the transaction | 104,203 | 743,857 |
| rent | building type not residential (office, shop, factory, other) | 71,928 | 671,929 |
| rent | main use not residential | 208,187 | 463,742 |
| rent | excluded remark (related parties, presale, government, auction, debt, parking only, shell, building right, joint development, split registration) | 5,990 | 457,752 |
| rent | transaction or contract date invalid or before 2012-08-01 | 61 | 457,691 |
| rent | monthly rent outside 2,000-300,000 NTD or net area outside 10-600 m2 | 627 | 457,064 |
| price | exact duplicate (same unit, date and amount, different serial) | 939 | 2,065,875 |
| rent | exact duplicate (same unit, date and amount, different serial) | 1,831 | 455,233 |

## Same-object pairs and instruments (main samples: standard lets, contract_new rents, transaction prices)
Rent records with a same-object sale within 365 days: 17,763. Objects with at least one main-sample
sale and one main-sample letting (any distance): 50,118. Pairs below keep one letting per sale
(nearest). price_instrument = another sale more than 365 days from both pair dates (prev_sale: before both).
rent_instr_distinct_180d = another main-sample letting of the object at least 180 days from the pair letting that
does not repeat the previous registered rent exactly (SPEC 10.11, x_same_rent_as_prev); 365d and 400d are the
robustness gaps; rent_instr_any_400d (any other letting >= 400 days, repeats allowed) is the old Taiwan ledger rule.
Main samples exclude renewals (flag_renewal True; SPEC 10.12). both_instruments uses the 180-day distinct rule.

| type | pairs_one_per_sale | objects | price_instrument | prev_sale | rent_instr_distinct_180d | rent_instr_distinct_365d | rent_instr_distinct_400d | rent_instr_any_400d | both_instruments | median_gap_days |
|---|---|---|---|---|---|---|---|---|---|---|
| flat | 15,568 | 15,238 | 6,768 | 4,048 | 4,663 | 4,113 | 3,745 | 4,474 | 2,158 | 143 |
| house | 1,170 | 1,165 | 291 | 152 | 179 | 151 | 144 | 185 | 48 | 158 |
|  | 16,738 | 16,403 | 7,059 | 4,200 | 4,842 | 4,264 | 3,889 | 4,659 | 2,206 | 144 |

## Descriptive within-cell OLS slope (sanity check, not a result)
ln(annual rent) on ln(price), one pair per sale, no controls, cell x sale year x type effects, singletons dropped,
1st/99th percentile trim of ln rent and ln price within sale year x type in the pair sample, SE clustered on the record
cluster field (township/district).

| cell | sample | N | cells | clusters | ols_slope | cluster_se |
|---|---|---|---|---|---|---|
| geo_building x sale year | pooled | 2,396 | 940 | 83 | 0.599 | 0.031 |
| geo_building x sale year | flat | 2,396 | 940 | 83 | 0.599 | 0.031 |
| geo_building x sale year | house | 0 |  |  |  |  |
| geo_road x sale year | pooled | 7,846 | 2,476 | 111 | 0.606 | 0.021 |
| geo_road x sale year | flat | 7,768 | 2,438 | 107 | 0.607 | 0.021 |
| geo_road x sale year | house | 78 | 38 | 28 | 0.449 | 0.170 |
| geo_township x sale year | pooled | 15,568 | 1,376 | 130 | 0.615 | 0.012 |
| geo_township x sale year | flat | 14,832 | 1,132 | 123 | 0.616 | 0.012 |
| geo_township x sale year | house | 736 | 244 | 73 | 0.582 | 0.035 |

## Comparison with the existing ledger
Existing V2 ledger (results/ledger/taiwan.csv, taiwan/ladder/tw_ladder_v2.py, repaired 2026-11-14), flats, same unit
within district x quarter: forward IV other sale C0 0.644, C1 0.599, C2 0.573 (N 5,670; the SPEC section 7 validation
target); both-way C2 0.570 / 0.952, product 0.542 (N 1,344; reverse instrument another contract >= 400 days away); OLS on
the both-way sample C2 0.471 / 0.625. Road x year C2 both-way 0.406 / 1.242 (N 726). The descriptive slope above (flats,
township x sale year, no controls, all pairs) is 0.615 (N 14,502), between the ledger's C0 OLS on the IV sample (0.620)
and its C0 forward IV (0.644); the registry counted 17,455 non-flagged contracts with a same-unit sale within 365 days,
here 17,392.

Expected differences from the ledger:
- Releases: the ledger's analysis files stop at 2026-09-03 (sales) and 2026-08-10 (rents); here every release to the
  current one of 2026-11-14 is read (sales registered to 2026-10-31, rents contracted to 2026-09-30).
- Read by column name from the raw CSVs, not from the positional staging parquet; the rental service and type fields come
  from the same rows instead of the separately recovered extra-field file, so the ledger's 'ambiguous' status (10 rows)
  does not arise.
- Dates: the old build clamped the day of month to 1-28; here the true date is used. Pairs within a few days of the
  365-day window edge can change.
- District names: '台' is unified to '臺' before stripping the district from the address, which repairs keys for a few
  districts written with '台'; township codes keep the district as written so they match std/geo/taiwan_units.parquet.
- Renewals (SPEC 10.12): the ledger excluded renewals identified from releases of 2023-10 on (4,341); here
  flag_renewal = True wherever the remark mentions renewal, in any year (63,667 rents, of which 58,425 are social-housing
  contracts), and renewals are out of the main rows. Pre-2023-10 contracts without such a remark are 'renewal status
  unknown' (null) and stay in the main row, as in the ledger, except the 865 pre-2023 contracts whose remark names a
  renewal, which the ledger kept.
- Independent studios (SPEC 10.13) are standard lets here (flagged x_independent_studio); the ledger dropped them as
  room_or_suite. This enlarges the main rent pool relative to the ledger; the engine reproduces the ledger by excluding
  x_independent_studio in the validation row.
- Rent instrument (SPEC 10.11): distinct tenancy, >= 180 days, exact repeats of the previous registered rent excluded;
  Taiwan is validated on the 400-day robustness row (ledger rule: any other non-flagged contract >= 400 days away,
  repeats allowed, shown as rent_instr_any_400d).
- Flats without a floor in the address are dropped by the ledger; here they are kept with object_id null.
- Trims: the ledger trims within rent year x market status on the pair sample; SPEC 3.7 trims within period x type.

## Problems found
- No stable unit identifier: the unit key is parsed from the address (90.3 percent of records have one; 103,727 flat
  sales and 32,829 flat rents have no floor in the address, 48,886 house and 43,207 flat sales have no parsable address).
- Rental service and rental type fields exist only from 2023-10; 198,356 earlier contracts and 32,829 later ones with
  empty fields are 'status unknown'. 212,385 contracts (47 percent of all rents) are social-housing managed or sublet.
- Rents are thin before 2016 (5,000-13,000 a year) and the registered pool is mainly broker and rental-business leases.
- Release windows switch from filing date to contract date for rents (112S4, 113S1); contracts signed before a switch
  may sit in later releases. Serial numbers repeated across releases (49 sales, 114 rents) were resolved to the latest
  release.
- 1,763 sale and 110 rent records sit in district names that std/geo/taiwan_units.parquet does not carry (band codes
  null).
- new_build is set for 28 percent of sales (sale within a year of completion, mostly presale deliveries).

## Decisions for the user to confirm
Settled by the coordinator (SPEC 10.11-10.16) and implemented: distinct-tenancy rent instrument
(x_same_rent_as_prev), renewals out of the main rows with 'renewal status unknown' before 2023-10, independent studios
standard with a flag, unallocable deals dropped and counted in the meta file. Still open:
1. Flats without a floor in the address have object_id null (excluded from same-unit pairs, kept for area means).
   Using the floor field (x_floor_from_field) would add unit keys but can merge two flats on one floor.
2. Presale contracts are not included (no unit address after the 2021 reform).
3. The validation row must reproduce the ledger sample (400-day any-repeat instrument, independent studios and labelled
   renewals excluded, 865 pre-2023 remark renewals kept); the engine needs these as an explicit validation variant.
