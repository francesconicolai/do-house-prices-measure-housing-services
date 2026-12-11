# Adapter report: es_bde_eff (14 November 2026, adapter 1.1 (2026-11-14, SPEC 10.21, 10.24))

Adapter `std/adapters/es_bde_eff.py`, config `std/configs/es_bde_eff.json`. Records `D:\Housing Analysis\STD_20261114\records\es_bde_eff.parquet` (33,602 rows, sha256 247f6a7cfca6...), meta `es_bde_eff_meta.json`.
Validated with `std/common.py` `validate_records`: errors none. Warnings: rent: n 7,569, median value_nominal 7,200; price: n 26,033, median value_nominal 175,000.

## Sources
- `D:/Housing Data/es_bde_eff/extracted/` (extracted from the zips in `raw/`): `otras_secciones` / `other_sections` file of implicate 1 for each wave 2002-2022, and `sombra_<wave>.dta` (imputation flags). Bytes and SHA-256 of the files read (and of the implicate-1 and sombra zips) in the meta file. Provenance in `D:/Housing Data/es_bde_eff/SOURCE.md` (user: usable without restriction; outputs aggregates only).

## Harmonisation
- Object: a dwelling owned by the household among its up to three detailed "other properties", followed across waves with the property match copied from `intl/spain_eff/eff_build_v2.py` (household panel link, then acquisition year within 1 year and acquisition value within 0.25 log points, tier 1; looser tier 2 when the household holds exactly one dwelling in both waves). `x_match_tier_prev` records the tier of the link to the previous wave (0 = new or unmatched). SPEC 10.24 (v1.1): `object_id` chains strict tier-1 links only, so main-row other-wave instruments use tier-1 links; `x_object_id_loose` chains tier-1 and tier-2 links for the robustness row. Panel counts (implicate 1): {"2002": {"households": 5143}, "2005": {"households": 5962, "matched_prev_tier1": 252, "matched_prev_tier2": 172}, "2008": {"households": 6197, "matched_prev_tier1": 412, "matched_prev_tier2": 270}, "2011": {"households": 6106, "matched_prev_tier1": 519, "matched_prev_tier2": 270}, "2014": {"households": 6120, "matched_prev_tier1": 535, "matched_prev_tier2": 246}, "2017": {"households": 6413, "matched_prev_tier1": 692, "matched_prev_tier2": 283}, "2020": {"households": 6313, "matched_prev_tier1": 829, "matched_prev_tier2": 330}, "2022": {"households": 6385, "matched_prev_tier1": 866, "matched_prev_tier2": 288}}.
- Rent: concept `landlord_reported`, 12 x p2_43_k (monthly rental income received), for dwellings let (p2_42_k = 4) and owned 100 percent (p2_37_k = 100).
- Price: concept `self_report`, p2_39_k (current value of the whole property), for every 100-percent owned dwelling (let or not, so a non-let wave's value is still another wave of the same dwelling).
- Implicates: implicate 1 throughout (records, match, flags); `x_implicate` = 1. Imputed items are kept and marked: `x_rep_rent`, `x_rep_value`, `x_rep_acq` (True = reported, from sombra). Reported items are identical across implicates; only imputed items and matches that depend on imputed acquisition data differ.
- Date: 1 January of the wave year (fieldwork spans about a year; `x_anno` keeps the file's year), period = wave. Wave = survey wave.
- Type: null (the files give no type, size or location of other properties). Controls: none in C1; C2 = acquisition attributes (`new_at_acq` p2_41_k, `acq_mode` p2_35_k), the ledger's "ACQ" robustness covariates (not hedonic traits).
- Geography: none in the public files; `geo_national` = ES only (B5).
- Weight: facine3. Cluster: record field `cluster` = persistent household id (the landlord), chained over all households of each wave file.
- value_real: null (no `std/cpi/ESP.csv`; SPEC 10.6). Within-period estimands do not need it.

## Rows
| wave | side | n |
|---|---|---|
| 2002 | price | 1,959 |
| 2002 | rent | 454 |
| 2005 | price | 2,738 |
| 2005 | rent | 607 |
| 2008 | price | 3,084 |
| 2008 | rent | 703 |
| 2011 | price | 3,523 |
| 2011 | rent | 873 |
| 2014 | price | 3,589 |
| 2014 | rent | 987 |
| 2017 | price | 3,985 |
| 2017 | rent | 1,286 |
| 2020 | price | 3,656 |
| 2020 | rent | 1,316 |
| 2022 | price | 3,499 |
| 2022 | rent | 1,343 |

Rent records with a reported (not imputed) rent: 7,322 of 7,569; price records with a reported value: 23,119 of 26,033.

Dropped (implicate-1 other-property rows): {"other properties that are not dwellings (p2_35a != 1)": 18048, "dwellings not owned 100 percent by the household (p2_37 != 100)": 4755, "100-percent owned dwellings not let (p2_42 != 4): no rent record": 18415, "let dwellings with rent missing or zero": 59, "dwellings with value missing or zero": 10, "exact duplicate records (SPEC 10.7, all fields except obs_id)": 0}

## Same-object pairs and instruments
- Same-wave pairs (rent and value of the same let dwelling): 7,568 from 6,679 dwellings.
- Other-wave price instrument (value of the same dwelling in another wave): 1,842 pairs. Other-wave rent instrument: 1,581. Both: 1,581.
- Pairs by match tier of the link to the previous wave: {0: 6224, 1: 1098, 2: 246}.
- The purchase price (p2_38_k with acquisition year p2_36_k, an earlier transaction of the same dwelling when acquired by purchase) is kept as `x_acq_value` / `x_acq_year`; it is named in the config as `price_recalled_field` for robustness rows only (SPEC 10.21).

## Sanity check (descriptive OLS of ln rent on ln value within national x wave, unweighted, 1/99 percentile trim within period x type on all pairs; not a result)
| sample | N | slope | SE (dwelling-clustered) | cells |
|---|---|---|---|---|
| all let dwellings, national x wave | 7,306 | 0.5532 | 0.0081 | 8 |
| rent and value both reported (not imputed) | 6,444 | 0.5822 | 0.0083 | 8 |
| pairs with an other-wave value of the same dwelling | 1,819 | 0.6064 | 0.0169 | 8 |
| pairs with other-wave value and rent | 1,563 | 0.6121 | 0.0188 | 8 |
| 2002-2011 | 2,539 | 0.5532 | 0.0172 | 4 |
| 2014-2022 | 4,767 | 0.5532 | 0.0087 | 4 |

## Comparison with results/ledger/es_bde_eff.csv (OLS rows)
| period | level | comparison | controls | noise_correction | trim | estimator | beta_f | beta_r | N |
|---|---|---|---|---|---|---|---|---|---|
| 2002-2022 | 1b same dwelling (survey) | let dwellings nationally, wave effects | C0 | none | pct 1/99 ln rent and ln value within wave | OLS | 0.511 | 0.888 | 7317 |
| 2002-2022 | 1b same dwelling (survey) | let dwellings nationally, wave x instrument-wave effects | C0 | none | pct 1/99 ln rent and ln value within wave | OLS | 0.586 | 0.874 | 1850 |
| 2002-2022 | 1b same dwelling (survey) | let dwellings nationally, wave x instrument-wave effects | C0 | none | pct 1/99 ln rent and ln value within wave | OLS | 0.615 | 0.955 | 1554 |
| 2002-2022 | 1b same dwelling (survey) | let dwellings nationally, wave x acquisition-year effects | C0 | none | pct 1/99 ln rent and ln value within wave | OLS | 0.540 | 0.957 | 4862 |
| 2002-2008 | 1b same dwelling (survey) | BY PERIOD 2002-2008: let dwellings nationally, wave effects | C0 | none | pct 1/99 ln rent and ln value within wave | OLS | 0.513 | 0.618 | 1693 |
| 2011-2014 | 1b same dwelling (survey) | BY PERIOD 2011-2014: let dwellings nationally, wave effects | C0 | none | pct 1/99 ln rent and ln value within wave | OLS | 0.436 | 0.778 | 1800 |
| 2017-2022 | 1b same dwelling (survey) | BY PERIOD 2017-2022: let dwellings nationally, wave effects | C0 | none | pct 1/99 ln rent and ln value within wave | OLS | 0.541 | 1.040 | 3823 |
| 2002-2022 | 1b same dwelling (survey) | MECH segmentation: purchased: let dwellings nationally, wave effects | C0 | none | pct 1/99 ln rent and ln value within wave | OLS | 0.517 | 0.912 | 5344 |
| 2002-2022 | 1b same dwelling (survey) | MECH segmentation: inherited or gift: let dwellings nationally, wave effects | C0 | none | pct 1/99 ln rent and ln value within wave | OLS | 0.491 | 0.825 | 1937 |
| 2002-2022 | 1b same dwelling (survey) | MECH segmentation: household holds 1 other property: let dwellings nationally, wave effect | C0 | none | pct 1/99 ln rent and ln value within wave | OLS | 0.458 | 0.849 | 1043 |
| 2002-2022 | 1b same dwelling (survey) | MECH segmentation: household holds 3+ other properties: let dwellings nationally, wave eff | C0 | none | pct 1/99 ln rent and ln value within wave | OLS | 0.518 | 0.902 | 4972 |
| 2002-2022 | 1b same dwelling (survey) | MECH user cost: loan outstanding on the property: let dwellings nationally, wave effects | C0 | none | pct 1/99 ln rent and ln value within wave | OLS | 0.517 | 0.822 | 1138 |

The ledger (intl/spain_eff/eff_ladder_v2.py) is weighted by facine3, averages the five implicates (Rubin) and trims within wave and implicate; its other-wave IV rows use tier-1 links only by default. The sanity slope is unweighted and uses implicate 1, so it sits above the ledger's weighted 0.51 (all let dwellings, wave effects, N 7,317); the N agrees closely (7,306).

## Problems
- No geography at all: every comparison is national x wave.
- No dwelling traits for let property; rent and value are household reports.
- The property match across waves rests on recalled acquisition year and value; tier-2 links are looser.

## Decisions applied (SPEC 10.21, 10.24, coordinator 14 November)
- Main rows: implicate 1; strict tier-1 links (object_id). Robustness: tier-2 chain in `x_object_id_loose`; imputed items flagged in `x_rep_rent`, `x_rep_value` for the reported-only robustness row.
- Recalled purchase price: config `instruments.price_recalled_field` = `x_acq_value` (year `x_acq_year`), robustness rows only (10.18, 10.21).
- Open: the Rubin robustness row needs records for implicates 2-5, which this adapter does not yet write.
