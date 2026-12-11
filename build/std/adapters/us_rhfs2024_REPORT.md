# Adapter report: us_rhfs2024 (14 November 2026, adapter 1.1 (2026-11-14, SPEC 10.21, 10.22))

Adapter `std/adapters/us_rhfs2024.py`, config `std/configs/us_rhfs2024.json`. Records `D:\Housing Analysis\STD_20261114\records\us_rhfs2024.parquet` (6,278 rows, sha256 3f572499f893...), meta `us_rhfs2024_meta.json`.
Validated with `std/common.py` `validate_records`: errors none. Warnings: rent: n 3,434, median value_nominal 16,599; price: n 2,844, median value_nominal 121,212.

## Source
- `D:\Housing Data\us_census_rhfs\raw\rhfspuf2024.csv` (sha256 dcc7c2331337bf10..., 9,678,277 bytes), 4,425 properties, 410 columns. Census/HUD public-use file; aggregates only leave the machine.

## Harmonisation
- Object: the rental property (`CONTROLPUF`), `object_level` survey_dwelling. One rent and one price record per property, same date (1 January 2024, period `2024`); `wave` null (one cross-section).
- Rent: concept `landlord_reported`. Single-unit properties: 12 x RENT (monthly, rounded by Census). Multi-unit properties: 12 x the mean rent per unit from the counts of units in the RENTxxx_R bands at band midpoints (below USD 250 -> 200, open top band USD 5,000+ -> 5,500), the rule of the audited scripts. Field `x_rent_source` says which.
- Price: concept `self_report` (owner-reported market value): MRKTVAL_R for single-unit properties (floor USD 25,000), MRKTVALPU_R (value per unit) for multi-unit properties (floor USD 10,000). HOWMVAL = 7 (value obtained by capitalising rent) dropped.
- SPEC 10.22 (v1.1): multi-unit properties (band-midpoint rents) carry `x_multi_property` = True and are excluded from main rows; main rows = single-unit standard lets.
- Type: single-unit -> `house` (a single condominium unit is possible; the PUF does not separate them), 2+ units -> `flat`.
- Flags (on rent records): `flag_regulated` = RCONTROL > 0 (rent control or stabilisation in some units); `flag_social` = RSUBSIDY = 1 or LIHTCUNITS > 0. Main rows drop both (SPEC 3.6); flagged rows are separate.
- Controls: C1 = `units_cat` (NUMCAT_R) and the bedroom mix `bed_mix_0`..`bed_mix_3` (share of units with 0, 1, 2, 3+ bedrooms, BEDk_R / NUMUNITS_R; for a single unit a 0/1 indicator); `bedrooms` (BROOMS) is carried for single-unit properties but is not a control because it is missing for every multi-unit property. C2 adds `built_band` (YRNEWBLG_R), utilities included (`ielec`, `igas`, `iwater`), management (`mngmnt`) and owner entity (`ownent`).
- Weight: WEIGHT. The 101 replicate weights are the official variance method and are not carried. Cluster: the property (no PSU or geography in the PUF).
- Kept for later use, not used by the engine: `x_purchase_price_pu` (owner-reported purchase price, per unit), `x_year_acquired_band`, `x_totcoll_annual` (rent collected in 2023), `x_rcontrol`, `x_rsubsidy`, `x_lihtcunits`, `x_howmval`, `x_numunits`.
- value_real: deflated by `std/cpi/USA.csv` (2024).

## Rows
| side | concept | type | n |
|---|---|---|---|
| price | self_report | flat | 2,507 |
| price | self_report | house | 337 |
| rent | landlord_reported | flat | 3,104 |
| rent | landlord_reported | house | 330 |

Dropped: {"HOWMVAL = 7 (value from capitalised rent, mechanical)": 86, "rent missing (single unit RENT <= 0, or no units in rent bands)": 905, "value missing or below floor (single unit MRKTVAL_R < 25,000; multi MRKTVALPU_R < 10,000)": 1495, "exact duplicate records (SPEC 10.7, all fields except obs_id)": 0}

## Same-object pairs and instruments
- Same-property pairs (rent and value of the same property): 2,563; standard lets 309; flagged 2,254.
- Other-wave instruments: none (one cross-section). Repeat letting: none. The purchase price (an earlier owner-reported transaction of the same property, 1,444 price records carry it) is kept as `x_purchase_price_pu`; it is named in the config as `price_recalled_field` for robustness rows only (SPEC 10.21).
- E1 (B1 cells) impossible: no geography. All comparisons are national x 2024.

## Sanity check (descriptive OLS of ln rent on ln value within national x 2024, 1/99 percentile trim within period x type; not a result)
| sample | N | slope | SE (property-clustered) |
|---|---|---|---|
| main: standard lets, single-unit | 305 | 0.3702 | 0.0318 |
| multi-unit band rents (x_multi_property), standard | 1,513 | 0.255 | 0.0139 |
| flagged (rent control / subsidy / LIHTC), all sizes | 654 | 0.259 | 0.0157 |
| all pairs | 2,472 | 0.2685 | 0.0097 |
| main, single-unit, + C1 (bedroom mix) | 305 | 0.3796 | 0.0346 |

## Comparison with results/ledger/us_rhfs2024.csv (OLS rows)
| period | level | comparison | controls | noise_correction | trim | estimator | beta_f | beta_r | N |
|---|---|---|---|---|---|---|---|---|---|
| 2024 | 1b same dwelling (survey) | single-unit properties; across the US | C0 | none | pct 1/99 of ln rent and ln price separately within period | WLS OLS both directions | 0.394 | 1.273 | 305.000 |
| 2024 | 1b same dwelling (survey) | single-unit properties; across the US | C1 | none | pct 1/99 of ln rent and ln price separately within period | WLS OLS both directions | 0.382 | 1.243 | 305.000 |
| 2024 | 1b same dwelling (survey) | single-unit properties; across the US | C2 | none | pct 1/99 of ln rent and ln price separately within period | WLS OLS both directions | 0.368 | 1.222 | 305.000 |
| 2024 | 1b same dwelling (survey) | single-unit properties; MECHANISM rent regulation: excluding rent-controlled, subsidised o | C2 | none | pct 1/99 of ln rent and ln price separately within period | WLS OLS both directions | 0.368 | 1.222 | 305.000 |
| 2024 | 1b same dwelling (survey) | single-unit properties; MECHANISM rent regulation: only rent-controlled, subsidised or LIH | C2 | none | pct 1/99 of ln rent and ln price separately within period | WLS OLS both directions | nan | nan | nan |
| 2024 | 1b same dwelling (survey) | single-unit properties; across the US | C2 | none | ratio trim annual rent/value in (0.005, 0.5) (robustness only) | WLS OLS both directions | 0.413 | 1.217 | 306.000 |
| 2024 | 1b same dwelling (survey) | single-unit properties; IV sample; across the US | C0 | none | pct 1/99 of ln rent and ln price separately within period | WLS OLS both directions on the IV sample (acquisition-period effects) | 0.384 | 1.221 | 233.000 |
| 2024 | 1b same dwelling (survey) | single-unit properties; IV sample; across the US | C2 | none | pct 1/99 of ln rent and ln price separately within period | WLS OLS both directions on the IV sample (acquisition-period effects) | 0.406 | 1.210 | 233.000 |
| 2024 | 1b same dwelling (survey) | 2-4 unit properties; across the US | C0 | none | pct 1/99 of ln rent and ln price separately within period | WLS OLS both directions | 0.411 | 0.993 | 377.000 |
| 2024 | 1b same dwelling (survey) | 2-4 unit properties; across the US | C1 | none | pct 1/99 of ln rent and ln price separately within period | WLS OLS both directions | 0.383 | 0.967 | 377.000 |
| 2024 | 1b same dwelling (survey) | 2-4 unit properties; across the US | C2 | none | pct 1/99 of ln rent and ln price separately within period | WLS OLS both directions | 0.368 | 0.940 | 377.000 |
| 2024 | 1b same dwelling (survey) | 2-4 unit properties; MECHANISM rent regulation: excluding rent-controlled, subsidised or L | C2 | none | pct 1/99 of ln rent and ln price separately within period | WLS OLS both directions | 0.361 | 0.910 | 334.000 |

The ledger's main rows use the same band rule and floors, the percentile trim within size class and survey weights in some rows; the engine and this sanity slope are unweighted and trim within period x type (house = single unit, flat = 2+ units), so 2-4 and 5+ unit properties are pooled in `flat`. Differences of a few hundredths are expected from that.

## Problems
- No geography at all; the comparison set is the nation. Values are rounded and top/bottom coded (MRKTVAL_R 73 distinct values); RENT takes 44 distinct values.
- Multi-unit rent is a band-midpoint average across units, not a dwelling rent; value is per unit. The pair is per-unit average, not one dwelling.
- 1,420 properties have no positive market value (HOWMVAL = -9 for 1,203).

## Decisions applied (SPEC 10.21, 10.22)
- Multi-unit band-midpoint rents: `x_multi_property`, excluded from main rows.
- Purchase price: config `instruments.price_recalled_field` = `x_purchase_price_pu` (acquisition year band `x_year_acquired_band`), robustness rows only; indexing to the survey date (10.18) is for the engine.
