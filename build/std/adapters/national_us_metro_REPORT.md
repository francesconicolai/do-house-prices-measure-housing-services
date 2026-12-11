# Adapter report: national_us_metro (v1.1, 2026-11-14; std/AREA_FORMAT.md and SPEC section 11)

Adapter `std/adapters/national_us_metro.py`; config `std/configs/national_us_metro.json`; records
`D:/Housing Analysis/STD_20261114/records/national_us_metro.parquet` (sha256 f950d1c713d44097...; full hashes in
`national_us_metro_meta.json`). Record type: area. The records use object_level 'area' and the config uses 'cell'.
Columns follow AREA_FORMAT in its order, then the SPEC 11 fields, then x_ extras. validate_records: no errors.

## INDEX LEVELS ONLY
Every row has unit_of_measure 'index'. Only changes are meaningful (E4). Levels are not comparable across metros, so
there is no level cross-section and no E1, E2 or E3 in levels.

## Sources
| file | bytes | sha256 (first 16) |
|---|---|---|
| D:/Housing Data/us_bls_cpi_20261114/raw/cu.data.0.Current | 49,295,740 | 36641dfc4bd037e6 |
| D:/Housing Data/us_bls_cpi_20261114/raw/cu.series | 1,339,447 | 7085e772dc0b773e |
| D:/Housing Data/us_bls_cpi_20261114/raw/cu.area | 2,185 | f4d0442e38dd4c49 |
| D:/Housing Data/worldwide_rent_price_20261113/raw/RP106/hpi_at_metro.csv | 4,186,906 | 07e3e98998806df8 |
| D:/Housing Data/worldwide_rent_price_20261113/raw/RP106/hpi_at_us_and_census.csv | 43,679 | 580d761c3488f3e9 |
| D:/Housing Data/us_cpi_rent_metro/raw/CUUR*SEHA.csv (15 FRED files; years before 1997) | see meta | see meta |

The BLS flat file starts in 1997. On the 1997-2026 overlap, every FRED A-area series is identical to the BLS series
under its 2018-design S id (maximum absolute difference 0.0; meta `fred_overlap_check`). Following SPEC 11.10 nothing is
chained. FRED years before 1997 form their own blocks, and old A-code series are blocks separate from their S-code
successors.

## Coding
- **Rent.** BLS CPI-U rent of primary residence (SEHA), not seasonally adjusted. Concept contract_stock (a sitting-tenant
  six-month panel). Source `cpi_<area>_bls` or `cpi_<area>_fred`.
- **Price.** FHFA all-transactions index (repeat sales, including refinance appraisals). Concept transaction. Source
  `fhfa_all_transactions`.
- **Statistic.** 'hedonic_index' on both sides, with unit_of_measure 'index'. This is the closest AREA_FORMAT code; neither
  index is hedonic, as noted in the deviations below.
- **Segment and type.** Segment 'all' on both sides; type null; quality_adjustment 'mix'; n_kind unknown.
- **Periods.** Quarterly rows (period_kind quarter) are means of the available months; x_n_months records how many.
  Annual rows (year) are the BLS M13 average, else the CUUS S03 annual, else (FRED years) a mean of 12 monthly or 6
  bimonthly values.
- **SPEC 11 fields.**
  - period_block takes four forms: fred_<id> (15 blocks), bls_scode_<id> (23), bls_acode_<id> (8, including Washington-
    Baltimore and LA-Riverside-Orange County), and 'all' for FHFA. That gives 48 labels including bls_scode_0000 for the
    US.
  - x_main is True for annual rows (rent 1,139; price 1,479).
  - Quarterly rows have x_row_role quarterly_alt.
  - A311 and A421 (old-design areas whose metro has an S-code successor) are x_row_role other, 532 rows.
  - flag_mixed_segment False; x_pair_segment = segment; flag_exclude_summary False; tlag fields null.
  - x_lag_quarters 8, because annual CPI averages rest on six-month panels that overlap adjacent years.

## Rows (14,581)
| side | area_level | source type | rows | blocks | periods |
|---|---|---|---|---|---|
| rent | metro | BLS | 3,032 | 31 | 1997-2026Q4 |
| rent | metro | FRED | 3,551 | 14 | 1914Q4-1996Q4 |
| rent | national | BLS / FRED | 149 / 344 | 1 / 1 | 1997-2026Q4 / 1914Q4-1996Q4 |
| price | metro | FHFA | 7,248 | 1 | 1975-2026Q2 |
| price | national | FHFA | 257 | 1 | 1975-2026Q2 |
By period_kind: rent 5,851 quarter and 1,225 year; price 6,026 quarter and 1,479 year.

Cells by level: geo_metro has 29 FHFA codes on each side, 27 of them in std/geo plus Baltimore 12580 and Riverside 40140,
whose bands are null. geo_national is US. Bands are B3 for metros and B5 for all rows.

## Dropped
| reason | rows |
|---|---|
| BLS regions, divisions and size classes | 8,843 |
| BLS missing values | 24 |
| CUUS S03 where M13 exists | 535 |
| semiannual S01/S02 values | 1,627 |
| FHFA metros not matched to a CPI area | 78,486 |
| FHFA census divisions | 1,854 |
| FHFA missing values | 154 |
No exact duplicates.

## Instruments
None. There are no split halves or time halves, and the config sets every instrument flag to false. Any lag must use
non-overlapping windows (11.11; x_lag_quarters 8).

## Sanity slope (descriptive, not a result)
This deviates from the AREA_FORMAT recipe, because a level slope across metros is not interpretable for index levels.
Instead: OLS of the 5-year log change in rent on the 5-year log change in price. It uses annual rows, keeps each change
within one period_block, demeans within year (the national parent; one parent cell per year), and is unweighted.

| sample | beta_f | beta_r | product | N | blocks | metros | year cells |
|---|---|---|---|---|---|---|---|
| all CPI-area blocks | 0.306 | 1.70 | 0.52 | 782 | 44 | 29 | 41 |
| the ledger's 14 metros | 0.294 | 1.77 | 0.52 | 476 | 27 | 14 | 41 |

Ledger comparison (`results/ledger/national_us_metro.csv`, "across metros in 5-year log changes over the same window (year
effects)", C0, no noise correction): beta_f 0.276, beta_r 1.66, product 0.46, N 517, 14 clusters, 1976-2025. The
differences come from three sources:
- The ledger trims the 1/99 percentiles within decade and builds annual means from months; here the BLS M13 is used
  untrimmed.
- FHFA starts in 1975, so the first 5-year change here ends in 1980.
- Changes that span the FRED/BLS block break are not formed. This removes end years 1997-2001 for the FRED-history
  metros, so N is lower than in v1.0 (531).

## Problems
- A311 and S35A share geo_metro 47764, and A421 and S49A share 31084. They are separate blocks and the old-design rows are
  x_main False, but they are not independent if both enter a regression.
- CPI areas are CSA-type while FHFA codes are core metros or divisions, so the match is approximate.
- CPI rent is a smooth, lagging sitting-tenant index. FHFA includes refinance appraisals.
- Quarterly rows before 1997 can rest on one month.
- value_real is null before 1997, because std/cpi/USA.csv starts in 1997.
- std/geo has no units for Baltimore or Riverside, so their bands are null.

## Deviations from AREA_FORMAT
- 'hedonic_index' is used for non-hedonic indices; concept_detail names the actual method.
- The sanity slope is computed in changes rather than levels.
- Splitting FRED and BLS into separate blocks breaks identical series (zero difference on the overlap). This follows
  11.10 literally and costs the change windows that cross 1996-97.

## Open decisions
- Whether to treat the FRED and BLS blocks as one block, given the identical values on the overlap. That would need a
  coordinator ruling on 11.10.
- Whether the old A-code series without a successor (Pittsburgh, Cleveland, Milwaukee, Cincinnati, Kansas City,
  Portland; x_main True) should stay in E4.
- Whether quarterly rows are used at all.
