# Adapter report: gb_was (14 November 2026, adapter 1.1 (2026-11-14, SPEC 10.22))

Adapter `std/adapters/gb_was.py`, config `std/configs/gb_was.json`. Records `D:\Housing Analysis\STD_20261114\records\gb_was.parquet` (7,179 rows, sha256 201219a57626...), meta `gb_was_meta.json`.
Validated with `std/common.py` `validate_records`: errors none. Warnings: rent: n 3,306, median value_nominal 9,470; price: n 3,873, median value_nominal 230,000.

## Sources
- UKDS SN 7215 (20th release), Stata files in `D:\Housing Data\uk_ukds\raw\was\7215_was_w1-5_r5-8\extracted_stata\UKDA-7215-stata\stata\stata13_se`: person and household files of rounds 5-8 (bytes and SHA-256 in the meta file). End User Licence: microdata stay on E:, aggregates only.
- Loader logic copied from `intl/gb_surveys/gb_was_landlords_v2.py` (unchanged): household BTL value DVBltVal and gross rent DVGrsRentAmtAnnual are person sums; the number of BTL properties adds own-name holdings and takes the maximum over joint holders.

## Harmonisation
- Object: a landlord household's BTL holding. Households are chained across rounds by union-find over the round-k file's CASE id for round k-1 (links found: {"6": 13062, "7": 11669, "8": 10074}), and the object is split when the number of BTL properties changes: `object_id` = chain | n<properties>. So another wave of the same object is the same household with a holding of the same size (the ledger's IV rule).
- Rent: concept `landlord_reported`, gross annual rent received (same concept in R5-R8, corrected 14 November in the ledger code). Net rent kept as `x_net_rent_annual`.
- Price: concept `self_report`, owner's estimate of the value of the BTL holding.
- Sample: clean BTL households (no other property types, no lodger rent), at least one BTL property, region known. Households with a value but no rent keep a price record only.
- Single dwelling vs portfolio: single-property landlords are one dwelling; for 2+ properties rent and value are portfolio totals. SPEC 10.22 (v1.1): portfolio records carry `x_multi_property` = True (stored as `x_` until common.py lists `flag_multi_property`) and are excluded from main rows, which are the single-property landlords; `flag_nonstandard_let` is False throughout. `x_nprop` and `x_single_property` give the count.
- Type: null (no dwelling type or size for BTL property in the EUL). Controls: none (C1 and C2 impossible; the config lists empty control sets).
- Geography: `geo_region` (Government Office Region of the main home, ONS codes; 11 regions incl. Wales and Scotland), `geo_national` (GB). Bands from `std/geo`: B4 region, B5 GB.
- Date: interview year and month (YearR<k>, MonthR<k>); period = quarter. Wave = round (R5-R8).
- Weight: R<k>xshhwgt (cross-sectional household weight). Cluster: the household chain (no PSU or strata in the EUL).
- value_real: `std/cpi/GBR.csv`.

## Rows
| side | concept | wave | n |
|---|---|---|---|
| price | self_report | R5 | 877 |
| price | self_report | R6 | 959 |
| price | self_report | R7 | 1,039 |
| price | self_report | R8 | 998 |
| rent | landlord_reported | R5 | 745 |
| rent | landlord_reported | R6 | 833 |
| rent | landlord_reported | R7 | 893 |
| rent | landlord_reported | R8 | 835 |

Rent records by number of BTL properties (1 = main rows; 2+ = x_multi_property):
| nprop | R5 | R6 | R7 | R8 |
|---|---|---|---|---|
| 1 | 511 | 529 | 535 | 481 |
| 2 | 108 | 151 | 170 | 185 |
| 3 | 51 | 69 | 74 | 71 |
| 4 | 23 | 31 | 37 | 33 |
| 5 | 52 | 53 | 77 | 65 |

Dropped (household-rounds): {"households without a BTL holding (value 0 or missing)": 64138, "BTL households with other property types (second home, buildings, land, overseas) or lodger rent": 1403, "BTL households with no positive number of BTL properties": 265, "region missing": 0, "weight missing or zero (set to 1)": 0, "clean BTL households with value but no rent received (price record only)": 567, "exact duplicate records (SPEC 10.7, all fields except obs_id)": 0}

## Same-object pairs and instruments
- Same-round pairs (rent and value of the same holding): 3,306; single-property (standard) 2,056; portfolios 1,250.
- Other-wave price instrument (value of the same holding in another round): 1,547 pairs (1,030 single-property). Other-wave rent instrument: 1,441 (952 single-property; the engine admits only standard rent records as rent instruments). Both: 1,441.
- The ledger's lag-linked counts were 517 single-property landlords and 798 portfolios (adjacent rounds, equal property count); the engine uses any other round (previous, else next).

## Sanity check (descriptive OLS of ln rent on ln value, unweighted, 1/99 percentile trim within period x type; not a result)
| sample and cell | N | slope | SE (household-clustered) | cells |
|---|---|---|---|---|
| single-property landlords (standard), within region x quarter | 1,941 | 0.5396 | 0.0262 | 296 |
| single-property landlords, within region x round (period = wave) | 1,966 | 0.5492 | 0.026 | 44 |
| portfolios (2+ properties, x_multi_property), within region x quarter | 1,108 | 0.5857 | 0.0291 | 243 |
| all clean BTL households, within region x round | 3,132 | 0.7105 | 0.0157 | 44 |
| single-property landlords, national x quarter | 1,966 | 0.5907 | 0.0223 | 30 |

## Comparison with results/ledger/gb_was_landlords.csv (OLS rows, R5-R8)
| period | level | comparison | controls | noise_correction | trim | estimator | beta_f | beta_r | N |
|---|---|---|---|---|---|---|---|---|---|
| R5-R8 | nan | within region x round; household portfolio aggregate: all clean BTL holdings | C0 | none | p1-p99 of ln rent and ln value separately within round | OLS forward and reverse | 0.710 | 0.686 | 3190.000 |
| R5-R8 | nan | within region x round; household portfolio aggregate: all clean BTL holdings, + number-of- | C0 | none | p1-p99 of ln rent and ln value separately within round | OLS forward and reverse | 0.500 | 0.490 | 3190.000 |
| R5-R8 | 1b same dwelling (survey) | within region x round; single-property landlords (one dwelling) | C0 | none | p1-p99 of ln rent and ln value separately within round | OLS forward and reverse | 0.534 | 0.556 | 1992.000 |
| R5-R8 | nan | within region x round; household portfolio aggregate: all clean BTL holdings, + property-c | C0 | none | p1-p99 of ln rent and ln value separately within round | OLS forward and reverse on the IV sample | 0.489 | 0.460 | 798.000 |
| R5-R8 | 1b same dwelling (survey) | within region x round; single-property landlords, lag-linked | C0 | none | p1-p99 of ln rent and ln value separately within round | OLS forward and reverse on the IV sample | 0.580 | 0.549 | 517.000 |
| R5-R8 | nan | within region x round; household portfolio aggregate: all clean BTL holdings, + property-c | C0 | none | p1-p99 of ln rent and ln value separately within round | OLS forward and reverse on the IV sample | 0.453 | 0.572 | 805.000 |
| R5-R8 | 1b same dwelling (survey) | within region x round; single-property landlords, lead-linked | C0 | none | p1-p99 of ln rent and ln value separately within round | OLS forward and reverse on the IV sample | 0.506 | 0.666 | 522.000 |
| R5-R8 | nan | national x round; household portfolio aggregate: national, round effects only, + count dum | C0 | none | p1-p99 of ln rent and ln value separately within round | OLS forward and reverse | 0.536 | 0.581 | 3190.000 |
| R5-R8 | nan | national x round; household portfolio aggregate: national, round effects only, + count dum | C0 | none | p1-p99 of ln rent and ln value separately within round | OLS forward and reverse on the IV sample | 0.531 | 0.552 | 798.000 |
| R5-R8 | nan | within region x round; household portfolio aggregate: ratio trim (p1-p99 of ln yield), + c | C0 | none | p1-p99 of ln(rent/value) (robustness only) | OLS forward and reverse on the IV sample | 0.581 | 0.536 | 806.000 |
| R5-R8 | nan | within region x round; household portfolio aggregate: old rule: yield 0.5-30 percent, + co | C0 | none | yield 0.5-30 percent (old rule; robustness) | OLS forward and reverse on the IV sample | 0.571 | 0.548 | 805.000 |
| R5-R8 | nan | within region x round; household portfolio aggregate: survey-weighted, + count dummies | C0 | none | p1-p99 of ln rent and ln value separately within round | OLS forward and reverse (survey-weighted) | 0.489 | 0.481 | 3190.000 |

The ledger trims within round over all clean holdings, uses region x round cells and Bayesian bootstrap over households; the records use region x quarter cells by default (the engine's period), so a region x round row is shown as well.

## Problems
- EUL geography is the region of the main home, not of the let property.
- No dwelling traits for BTL property; the value is the owner's estimate and the rent is an annual total, so vacancy and part-year letting enter the rent.
- Portfolio totals are not one dwelling; equal property counts across rounds do not guarantee the same properties.

## Decisions
- Applied (SPEC 10.20, 10.22): portfolios marked `x_multi_property` and excluded from main rows; cluster = household chain with region SEs alongside.
- Open: waves 1-4 (2006-2014) are on disk and unused (brief: rounds 5-8). Their rent variable and concept would need checking before adding them.
