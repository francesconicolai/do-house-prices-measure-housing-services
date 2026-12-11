# Adapter report: us_sf_rentboard (adapter 1.1, 2026-11-14)

Record type: micro (SPEC section 2 micro schema), object_level `cell` (object = assessor block | type). The underlying data are unit rents and parcel sale events, so the engine can build the block and neighbourhood levels and random halves by object itself. Area-record rules therefore do not apply row by row, but the SPEC 11 substance is followed:
- halves are by object (11.2);
- move-in market tenancies are main and sitting tenants are flagged (11.5);
- every value is per dwelling (11.7).

## Sources (PDDL)
| file | bytes | sha256 |
|---|---|---|
| D:/Housing Data/us_sf_rentboard_inventory/raw/rentboard_housing_inventory_20261113.csv | 183,994,674 | 6f3a9e3cb1413cc704b423c44abc4fbe07ed0282d5ba08b23287746b47ddfbd3 |
| D:/Housing Data/us_ca_sf_assessor_roll/raw/sf_secured_roll_2011..2025.csv (15 rolls) | see meta | listed in us_sf_rentboard_meta.json (e.g. 2011: 18b06a8e...) |

## Records (D:/Housing Analysis/STD_20261114/records/us_sf_rentboard.parquet)
- 266,116 rows.
- Rent, 224,449 rows (12 x midpoint of the USD 250 monthly band; one row per tenancy, latest report):
  - contract_new (main): 125,759 rows (flat 116,506, house 9,253). Tenancies reported within 24 months of move-in; date = move-in date; periods 2020Q2-2026Q4. 118,856 have a move-in in 2021-2025.
  - contract_stock: 98,690 rows (flat 91,596, house 7,094). Sitting tenants; date = report date, 2022Q2-2026Q4. flag_regulated is True in pre-1980 buildings.
- Price, 41,667 rows (concept assessed: Prop 13 value reset at a recorded sale; date = recorded sale date, 2010Q1-2023Q2, mostly 2012-2023):
  - flat (condo classes): 19,415.
  - house (SRES single units): 17,503.
  - other (whole multi-unit buildings, MRES or 2+ units): 4,749.
- Geography: 4,359 assessor blocks, 41 analysis neighbourhoods, 11 supervisor districts, the city.
- Bands:
  - B1 = neighbourhood, B2 = supervisor district, B3 = city, each on 100 percent of rows.
  - attach_bands reports B1 and B3 as "filled from assessor_block" because the units table carries the parent codes on block rows.
  - B4 and B5 are null (one city).
- Weights: 1.

## Dropped rows
| reason | rows |
|---|---|
| rent: exact duplicates | 0 |
| rent: not occupied by a non-owner | 69,002 |
| rent: open top band | 4,304 |
| rent: no rent band | 5,009 |
| rent: move-in date missing, before 1950 or after the report | 36,952 |
| rent: earlier reports of the same tenancy (tenancy key) | 221,902 |
| info only (not dropped): reports sharing a tenancy key within one submission year, i.e. possible distinct units merged | 58,834 |
| price: roll rows that are not a sale event | 3,073,556 |
| price: sale event outside rolls 2012-2023 or in the 2017 roll | 6,019 |
| price: no next roll, or value not reset by more than 5 percent | 8,779 |
| price: not SRES, MRES or condo class | 2,107 |
| price: area <= 300 sq ft | 384 |
| price: sale date unparsable or before 2010 | 40 |
| both sides: no block or neighbourhood | 8 |

## Main finding from building the records: unique_id is a report id, not a unit id
- The inventory has 561,625 reports and 561,625 distinct unique_id values, so the same tenancy reappears under a new id in each annual report.
- intl/na_area/sf_block_v2.py (ledger) and intl/us_sf/sf_block_scale.py (wiki, paper Panel C) both deduplicate on unique_id, which removes nothing.
- A tenancy reported within 24 months of move-in in two report years therefore enters their rent samples twice. Of the 125,759 move-in tenancies here, 58,839 have more than one report. The wiki's 175,624 units against 125,759 distinct tenancies here suggests about 50,000 duplicate rows.
- Duplicates can fall in both random halves. That inflates the split-half rent correlation and biases the block levels toward multi-report buildings.
- This adapter keys tenancies by block, block address, building units, year built, bedrooms, bathrooms, floor-area band and move-in date (x_tenancy_key). The key may merge distinct identical units with the same move-in day: 58,834 reports share a key within one submission year.
- This mismatch belongs in wiki/Open_Questions/Document_Consistency.md. The wiki was not edited.

## Pairs and instruments
- Same-object pairs: none in the dwelling sense, since rents carry no lot. The block x type object is a matched cell for area comparisons, not E1.
- Split halves: yes. x_half = crc32(tenancy key) % 2 for rents and crc32(parcel_number) % 2 for sales, both by object.
- Other instruments:
  - Repeat sales of a parcel exist on the roll but are not used at block level.
  - Repeat lettings of a unit cannot be identified, since there is no unit id.

## Sanity slope (descriptive, not a result)
- Sample: main rows (contract_new with move-in 2021-2025; assessed sale events), p1/p99 trims within side x year.
- Block levels per half: C0 means; C1 hedonic levels (rents: bedrooms, bathrooms, floor-area band, building-size band; sales: ln area, bedrooms, bathrooms, units band, class). 3+ per side and half; harmonic weights.

| comparison | controls | OLS fwd | IV fwd | IV rev | product | N | ledger (sf_block_v2.py) |
|---|---|---|---|---|---|---|---|
| blocks within neighbourhood | C0 | 0.039 | 0.100 | 0.164 | 0.016 | 942 | 0.068 / 0.160 / 0.011, N 1,066 |
| blocks citywide | C0 | 0.089 | 0.136 | 0.337 | 0.046 | 942 | 0.115 / 0.309 / 0.035, N 1,066 |
| blocks within neighbourhood | C1 | 0.226 | 0.347 | 0.513 | 0.178 | 942 | 0.300 / 0.472 / 0.142, N 1,082 |
| blocks citywide | C1 | 0.370 | 0.455 | 0.907 | 0.413 | 942 | 0.422 / 0.873 / 0.369, N 1,082 |

- Before the tenancy deduplication (adapter 1.0, unique_id as in the ledger), the same code gave C1 within neighbourhood 0.309 / 0.546 / 0.169 on N 1,008. So most of the gap to the ledger is the random halves and the date filters, and the deduplication moves the slopes by about 0.04.
- The wiki/paper script (sf_block_scale.py) gives 0.35 / 0.38 / 0.13 on 1,073 blocks. The deduplicated forward slope (0.35) agrees; the reverse slope is between the two script versions.
- N is lower here (942) because there are fewer rent rows per block after deduplication and the invalid move-in dates are dropped.

## Problems
- Rents come from rental buildings and prices mostly from owner homes and condos, so block levels mix stock (wiki caveat). Type 'other' sales are whole buildings.
- Prices are assessed values (a transaction proxy). Under 11.3 assessed values form valuation rows, but they are the only prices here.
- Rents are USD 250 bands with an open top band (dropped). Move-in dates have entry errors.
- 41 neighbourhood clusters is fewer than 100 (SPEC 10.2), so block-level SEs must be reported alongside.
- Supervisor districts (B2) are not nested in neighbourhoods.
- The tenancy key is heuristic (see above).

## Open decisions
1. Whether the assessed sale proxy may be the main price row (11.3) for a dataset with no transaction prices, or whether every SF row is a valuation row.
2. Tenancy key versus another deduplication rule, for example one report per block address x move-in date x rent band. This also bears on whether the ledger and paper Panel C rows should be rerun.
3. Whether 'other' (whole-building) sales enter the main price side or only a composition row (the v2 ledger pooled them with controls for units).
4. Cluster: neighbourhood (41) with block-clustered SEs alongside, or block.

## Adapter 1.3 (2026-11-15): tenancy key shared with intl/us_sf/sf_block_scale_v3.py
- Key: block | block address | year built | bedrooms | bathrooms | floor-area band | move-in date. The bedroom, bathroom and floor-area labels are normalised across the 2022 formats ('1', 'One Bedroom', 'One-Bedroom').
- Building unit count is no longer in the key. The same tenancy is reported with different unit counts in different years: 18,948 block-face x unit-trait x move-in groups seen in 2+ years change unit count, almost never within one year. Under 1.2 those repeats stayed in the records.
- Rows: contract_new 121,784 (flat 112,752, house 9,032; 1.2: 125,759); contract_stock 84,181 (1.2: 98,690). Earlier reports of the same tenancy dropped: 240,386 (1.2: 221,902). Reports sharing a key within one submission year: 59,386 (information only).
- Collisions (distinct identical units with the same move-in day merged into one tenancy): keys with the same multiplicity (2+) in every year they appear number 1,587 of 210,272 keys; in the rent sample of sf_block_scale_v3.py they merge at most 1,141 units. Keys whose same-year multiplicity varies across years (13,086) are treated as duplicate or amended filings.
- Sanity slopes (C1, 3+ per side and half, N 938 blocks): within neighbourhood OLS 0.217, IV 0.346 / 0.575, product 0.199; citywide 0.372, 0.463 / 0.922, product 0.427 (1.2: 0.347 / 0.513 / 0.178 and 0.455 / 0.907 / 0.413 on N 942).
- Engine (std/ledger/us_sf_rentboard.csv), flats, neighbourhoods within supervisor district x year, C2: 0.691 / 0.978 / 0.676, N 60 (1.2: 0.665 / 0.997 / 0.663). Block rows remain not estimable (block x year cells never reach 10 records per side and half).
