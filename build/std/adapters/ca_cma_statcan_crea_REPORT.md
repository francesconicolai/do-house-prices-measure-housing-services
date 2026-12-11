# Adapter report: ca_cma_statcan_crea (v1.1, 2026-11-14; std/AREA_FORMAT.md and SPEC section 11)

Adapter `std/adapters/ca_cma_statcan_crea.py`; config `std/configs/ca_cma_statcan_crea.json`; records
`D:/Housing Analysis/STD_20261114/records/ca_cma_statcan_crea.parquet` (sha256 05858be87a346bb0...; full hashes in
`ca_cma_statcan_crea_meta.json`). Record type: area. The records use object_level 'area' and the config uses 'cell'.
Columns follow AREA_FORMAT in its order, then the SPEC 11 fields, then x_ extras. validate_records: no errors.

## PUBLICATION BLOCKER
The CREA Terms of Use (RP055/CREA_TERMS.txt, saved 2026-11-14 from crea.ca/legal) allow downloading the data for
analysis. MLS HPI content must not be published or displayed in any analysis, chart, result or conclusion without CREA's
prior written consent. CREA must be attributed, and resale or commercial use is not allowed. No row that uses the price
side may be published until consent is obtained, and no request has been made. StatCan data are under the Statistics
Canada Open Licence.

## Sources
| file | bytes | sha256 (first 16) |
|---|---|---|
| D:/Housing Data/worldwide_rent_price_20261113/raw/RP055/46100092-eng.zip | 128,839 | 0f2d46318e248732 |
| D:/Housing Data/worldwide_rent_price_20261113/raw/RP055/MLS_HPI_Oct_2026.zip | 3,235,272 | 1bedc0f913e14b7a |
| D:/Housing Data/worldwide_rent_price_20261113/raw/RP055/CREA_TERMS.txt | 8,346 | 8b8d9ad3e5e26865 |

## Coding
- **Sources.**
  - statcan_46100092_asking: average asking rent, concept asking. This is the main rent row (11.5).
  - statcan_46100092_paid: average paid rent of sitting tenants, concept contract_stock, kept as a separate row.
    flag_rent_cap is True for paid rows in provinces with sitting-tenant rent-increase guidelines (ON, BC, QC, MB, PE,
    NS): 600 of 720 rows.
  - crea_mls_hpi: benchmark price, statistic hedonic_index, concept transaction, NSA monthly values averaged to quarters
    (3 months required).
- **Units.** Rents have statistic 'mean' and are annual CAD (monthly x 12). unit_of_measure is per_dwelling on both
  sides.
- **Segments (11.4, 11.6).**
  - Rent segments: house_r2, house_r3p, flat_r0, flat_r1, flat_r2, flat_r3p, room.
  - Price segments: house (single family), flat (apartment), all (composite), house_1storey, house_2storey, townhouse.
  - The rent bedroom classes have no counterpart on the price side, so x_pair_segment pairs each with the house or flat
    benchmark of the same type. Room rents pair with composite and are flag_mixed_segment rows.
- **SPEC 11 fields.**
  - period_block is 'all' (no publisher break).
  - x_main is True for asking rents at CMA level in house and flat bedroom classes (5,390 rows) and for house and flat
    benchmark prices (6,612).
  - x_row_role mixed_segment covers the room rents (1,194).
  - x_row_role other covers paid rents, the all-CMA aggregates and the composite, one-storey, two-storey and townhouse
    prices (870 rent and 13,485 price rows).
  - flag_exclude_summary False; tlag fields null.
  - x_lag_quarters is 4 for rents and 8 for prices (the ledger's lag).
- **Geography.**
  - area_level is cma (object_id = DGUID; Ottawa-Gatineau parts separately), province (the CREA province sheets; PEI
    '11' has no std/geo unit) or national. National holds the CREA AGGREGATE 'CA' and the StatCan all-CMA aggregate
    'CA_allCMA', which is not a national total.
  - Boards are mapped to CMAs by the hand dictionary of intl/na_area/canada_cma_v2.py, giving 30 CMAs.
    FRASER_VALLEY to Abbotsford-Mission is flagged approximate in x_board_match.

## Rows (27,551)
| side | source | area_level | rows | periods |
|---|---|---|---|---|
| rent | statcan_46100092_asking | cma | 6,584 | 2019Q1-2026Q2 |
| rent | statcan_46100092_asking | national (all-CMA) | 150 | 2019Q1-2026Q2 |
| rent | statcan_46100092_paid | cma | 720 | 2019Q1-2026Q2 |
| price | crea_mls_hpi | cma | 15,051 | 2005Q1-2026Q3 |
| price | crea_mls_hpi | province | 4,524 | 2005Q1-2026Q3 |
| price | crea_mls_hpi | national | 522 | 2005Q1-2026Q3 |

Rent rows by segment: flat_r0 655, flat_r1 1,375, flat_r2 1,736, flat_r3p 1,013, house_r2 530, house_r3p 951, room 1,194.
Price rows by segment: all 3,480, house 3,480, house_1storey 3,480, house_2storey 3,480, townhouse 3,045, flat 3,132.

Cells: rents cover 42 CMA units; prices cover 30 CMAs plus 9 provinces and the national aggregate. Bands are B2 (CMA),
B4 (province) and B5.

## Dropped
- 2,192 StatCan cells with missing or suppressed values.
- 21 CREA sheets not mapped to a CMA, province or national level (listed in meta).
- No exact duplicates.

## Instruments
- Price: own benchmark 8 quarters earlier (other period, non-overlapping quarterly points, 11.11). It shares persistent
  benchmark-model error.
- Rent: the paid-rent measurement of the same cell (other measure, different concept).
- No split halves and no time halves.

## Sanity slope (AREA_FORMAT recipe; descriptive, not a result)
CMAs, x_main rows only (asking rent, house or flat benchmark), rent segment paired with its x_pair_segment price, same
quarter, OLS with weights 1:
| demeaning | beta_f | beta_r | product | N area-periods | CMAs | parent cells |
|---|---|---|---|---|---|---|
| province x quarter x segment | 0.567 | 1.23 | 0.70 | 3,998 | 29 | 1,438 |
| quarter x segment only | 0.521 | 1.58 | 0.82 | 3,998 | 29 | 180 |
| ledger-like cut (house_r3p and flat_r2 only, quarter x segment) | 0.491 | | | 1,522 | 29 | |

Ledger comparison (`results/ledger/ca_cma_statcan_crea.csv`):
| comparison | controls | noise correction | beta_f | beta_r | product | N |
|---|---|---|---|---|---|---|
| CMAs within quarter, pooled | C0 | IV other wave | 0.537 | 1.61 | 0.86 | 1,285 |
| CMAs within type x quarter (house 3+br, apartment 2br) | C1 | IV other wave | 0.472 | 1.59 | 0.75 | 1,285 |
| same | C1 | none | 0.469 | 1.59 | 0.75 | 1,285 |

The ledger-like cut gives 0.491 on N 1,522. The gap to 0.469 has two sources:
- No percentile trims are applied here.
- Montreal and Quebec City are included. The StatCan CSV is UTF-8, and the ledger script reads it as latin-1. In this
  adapter the latin-1 read lost both cities. Under latin-1, the ledger's own name rule probably still matches Montreal
  but not Quebec City; this was not verified in the ledger script.

The recipe rows pool all bedroom classes and are higher (0.52-0.57).

## Problems
- CREA consent is a publication blocker (above).
- The board-to-CMA map is by hand; the Fraser Valley match is approximate, and Mississauga and Oakville are separate
  boards inside the Toronto CMA.
- Paid rents are sitting-tenant rents under provincial guidelines.
- No std/cpi/CAN.csv exists, so value_real is null. Rent counts are not published.

## Deviations from AREA_FORMAT
- segment is not by itself the cross-side matching key. Rent bedroom classes pair with the same-type benchmark through
  x_pair_segment (house or flat). Only room rents are treated as mixed-segment rows.

## Open decisions
- Whether pairing every bedroom class with the same-type benchmark counts as same-segment (11.4) or should be flagged
  mixed.
- Whether to extend the board map: ESTRIE to Sherbrooke, MAURICIE to Trois-Rivieres, CENTRE_DU_QUEBEC to Drummondville.
- Whether the asking-against-paid rent instrument is acceptable, given the different concepts.
- The CREA consent request is for the user to make.
