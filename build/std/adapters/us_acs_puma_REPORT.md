# Adapter report: us_acs_puma (adapter 1.0, 2026-11-14)

Record type: micro (SPEC section 2 micro schema), object_level `cell`. These are not area records, so std/AREA_FORMAT.md and SPEC 11 do not apply to the rows. The engine builds the area levels itself, as mean logs of the micro records (11.8 names ACS as such a case).

## Source
| file | bytes | sha256 |
|---|---|---|
| D:/Housing Analysis/HOUSING_YIELDS_20261104/data/acs_pums_2020_24_rent_value_extract.parquet | see meta | 789103ae1e23b3b287956e0f89e5044bb9fbfc64ab136233e49df80eeae2de11 |

The extract was built by intl/us_acs/acs_puma_scale.py from the Census ACS PUMS 2020-2024 5-year csv_hus files (public domain). It has 6,191,151 housing records and uses 2020 PUMAs. The ledger script is intl/na_area/acs_puma_v2.py (Document_Consistency).

## Records (D:/Housing Analysis/STD_20261114/records/us_acs_puma.parquet)
- 5,843,145 rows.
  - Rent, 1,540,616 rows (12 x monthly contract rent RNTP, cash renters, survey-year USD):
    - concept tenant_reported (main): 578,471 renters who moved in within 23 months (MV 1-2).
    - concept contract_stock (separate row): 962,145 longer-tenure renters.
  - Price, 4,302,529 rows: owner self-reported value VALP, concept self_report.
    - x_recent_mover True (main price sample, recent buyers): 437,747.
    - All other owners: 3,864,782.
- By type:
  - Rent: house 528,185, flat 1,012,431.
  - Price: house 4,091,825, flat 210,704.
  - Coding: house = BLD 02-03 (one-family detached or attached), flat = BLD 04-09.
- Periods: survey years 2020-2024 (period 'YYYY', from SERIALNO). One 5-year window.
- Objects: 43,681 cells of PUMA x type x rooms (rooms capped at 9).
- Geography: 2,462 PUMAs, 51 states, 9 divisions, 4 regions, national. Bands: B2 = PUMA, B4 = state, B5 = US, each on 100 percent of rows. No B1 or B3.
- Weights: WGTP. value_real is from std/cpi/USA.csv.
- The rent and value counts match the wiki (578,471 recent-mover renters; 437,747 recent buyers after top codes).

## Dropped rows
- Exact duplicates: 0.
- Group quarters: 0 (the extract already excludes them).
- Mobile homes and boats/RVs (BLD 01, 10): 338,932.
- Owner values at the state top code: 9,074 (as in the v2 script).
- Kept and marked:
  - Rents at the state x year top code: 23,937 rows, x_topcoded True. The v2 script also kept them.
  - Every other record is either a cash renter or an owner with a value. Vacant units and no-cash renters are not in the extract.

## Pairs and instruments
- Same-object pairs: none in the dwelling sense. A rent and a value never come from the same dwelling. The cell object exists for area comparisons and must not enter E1.
- Split halves: yes. x_half = crc32(SERIALNO) % 2 is a random half of households in every cell and area (SPEC 3.4, 11.2).
- Other instruments: none. There is no other wave and no repeat sale or letting. E4 needs earlier windows with PUMA crosswalks, which are not adapted in v1.

## Sanity slope (descriptive, not a result)
- Sample: main samples only (recent-mover renters, recent-buyer owners), p1/p99 trims of ln value within side x survey year.
- PUMA levels are built per household half: C0 means, and C1 hedonic levels with bedrooms, rooms and units-in-structure dummies. Harmonic count weights; 20+ households per side and half.

| comparison | controls | OLS fwd | IV fwd | IV rev | product | N | ledger (same comparison) |
|---|---|---|---|---|---|---|---|
| PUMAs within state | C0 | 0.787 | 0.824 | 0.961 | 0.792 | 2,393 | 0.822 / 0.973 / 0.800, N 2,399 |
| PUMAs national | C0 | 0.727 | 0.741 | 1.122 | 0.831 | 2,393 | 0.741 / 1.126 / 0.834, N 2,399 |
| PUMAs within state | C1 | 0.776 | 0.807 | 0.966 | 0.780 | 2,393 | 0.817 / 0.967 / 0.790, N 2,395 |
| PUMAs national | C1 | 0.703 | 0.714 | 1.159 | 0.827 | 2,393 | 0.716 / 1.160 / 0.831, N 2,395 |

The records reproduce results/ledger/us_acs_puma.csv to within 0.01 on every row. The small differences come from the random halves: v2 uses rng draws, here a crc32 of the household id. The wiki headline (C2, PUMAs within state, 0.75 / 1.07 / 0.80) comes from the older script intl/us_acs/acs_puma_scale.py and was not recomputed here.

## Problems
- Renters and owners occupy different stock within a PUMA. The cell object (PUMA x type x rooms) holds type and size fixed, but not quality.
- Values are owner self-reports.
- A recent buyer's value is a self-report and not the price paid; the ACS does not collect prices.
- No SPEC price concept separates recent buyers from all owners. The engine must filter on x_recent_mover on the price side; this is stated in the config notes.
- The v2 ledger clusters by state (51), below the 100-cluster floor of SPEC 10.2. The config cluster is geo_puma.
- built_year carries the ACS YRBLT code: single years since 2000, decade codes before, and 1939 = 1939 or earlier. It is approximate as a number; C2 uses the categorical x_yrblt.

## Open decisions
1. Rent concept labels. This adapter uses tenant_reported (main, recent movers) and contract_stock (longer-tenure renters). The alternative is contract_new and contract_stock with a self-report tag; us_ahs uses tenant_reported for all renters.
2. Recent buyers as the main price sample, applied through x_recent_mover, or a dedicated concept in SPEC.
3. Main inference cluster for PUMA-within-state comparisons: PUMA (10.2) or state (as in the ledger, 51 clusters).
4. E4: whether to adapt the 2010-14 and 2015-19 windows (2010 PUMAs) and the decennial files. This needs a PUMA crosswalk, or metro aggregation as in intl/us_acs/decadal_metro.py.
