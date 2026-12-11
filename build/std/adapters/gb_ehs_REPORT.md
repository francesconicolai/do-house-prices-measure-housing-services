# Adapter report: gb_ehs (14 November 2026, adapter 1.1 (2026-11-14, SPEC 10.21))

Adapter `std/adapters/gb_ehs.py`, config `std/configs/gb_ehs.json`. Records `D:\Housing Analysis\STD_20261114\records\gb_ehs.parquet` (33,389 rows, sha256 2fa91aa3ad46...), meta `gb_ehs_meta.json`.
Validated with `std/common.py` `validate_records`: errors none. Warnings: rent: n 6,978, median value_nominal 3,900; price: n 26,411, median value_nominal 170,000.

## Sources (UKDS End User Licence; aggregates only)
- SN 6612 EHS 2007-08 stock: `mvs07_08`, `general_07_08`, `physical_07_08`, `interview_07_08_rev_sep_2015_1` (`D:\Housing Data\uk_ukds\raw\ehs_stock\6612_ehs_stock_2007-08\extracted_stata`).
- SN 7511 (stock 2011-12), SN 7802 (stock 2012-13), SN 7801 (household 2013-14): `interview/owner.dta` and the general file of each.
- Bytes and SHA-256 of every file read are in the meta file.

## Harmonisation
Part A, 2007-08 (same-dwelling pairs):
- Object: the dwelling (`aacode`), `wave` 2007-08. Date: fieldwork year and month (fyear, fmonth) for both sides.
- Rent: concept `tenant_reported`, 52 x rentwkx (weekly rent payable including housing benefit). Only reported rents (rentflg "raw rent/HB data used"); imputed or overwritten rents dropped. Private and social renters.
- Price: concept `surveyor_valuation`, valout (VOA surveyor), at least GBP 20,000, for every valued dwelling (owners too, price-only). The file labels it "market value as at 1/10/04"; following the 2026-11-13 entry in wiki Document_Consistency (values track the 2008 price fall in fieldwork order), it is dated at the fieldwork month. `x_valwith` (value after repairs, same valuer) kept.
- Flags: `flag_social` = rented from LA or RSL; `flag_regulated` = private renter resident 19 years or more (pre-1989 Rent Act proxy, the ledger's market filter). Main rows = private renters resident under 19 years with a reported rent.
- Type: dwtype8x flats (converted, purpose-built low or high rise) -> `flat`, else `house`; `dwtype8` keeps the 8 classes.
- Controls: C1 = `floor_area_m2` (floorx), `bedrooms` (NBedsX); C2 adds `dwtype8`, `dwage6x`, `storeyx`, `parking`, `dblglaz4`, `neivisx`, `arnatx`, `rumorph`, `imd1007`, `dhomesy`, `lvanyx`, `EPceeb05e`, `ln_repair_cost` (the ledger's C2 list).
- Geography: `geo_region` (9 GORs, ONS codes), `geo_national` (England). `geo_region_locband` = region x the surveyor's locality price band (tpropval; non-geographic, as in the ledger's "finer location" rows).
- Council-tax band (`x_ctb`, VOA 1991 band A-H) is named in the config as `instruments.price_band_field` (SPEC 10.21, robustness rows only).
- Weight: aagph78. Cluster: the dwelling.

Part B, owner self-reported values 2011-14 (price-only records):
- Concept `self_report` (PrptVal2, householder's view on property value), owners only, no rent, so no same-dwelling pairs. Releases overlap: {"s1112": {"owner_rows": 5184, "value_positive": 4169}, "s1213": {"owner_rows": 4859, "value_positive": 3883}, "h1314": {"owner_rows": 7769, "value_positive": 6095}, "duplicate_interviews_across_releases_dropped": 3883, "aacodes_with_conflicting_values": 0, "date_imputed_from_prefix": 0, "at_cap": 127}. Each interview (aacode) kept once (values identical across releases in every overlap; conflicting values: 0).
- GBP 1,000,000 cap recorded as `x_value_capped` (127 records at the cap). The professional valuation PrptVal1 ("property valued at", valued in the last 12 months) is kept as `x_prptval1_professional`.
- Wave from the aacode prefix, checked against the fieldwork dates in the general files (J = April 2011-March 2012, K = 2012-13, L = 2013-14 fieldwork; the 2011-12 stock release pairs J and K, the 2012-13 stock release K and L, the 2013-14 household release is L); date from the general file's fieldwork year/month where present, else the prefix (`x_date_imputed`).
- type null (no physical survey link for the household release); weight from the release's general file.

value_real: `std/cpi/GBR.csv`. Bands from `std/geo`: B4 region, B5 England.

## Rows
| wave | side | concept | n |
|---|---|---|---|
| 2007-08 | price | surveyor_valuation | 16,147 |
| 2007-08 | rent | tenant_reported | 6,978 |
| 2011-12 | price | self_report | 2,123 |
| 2012-13 | price | self_report | 2,046 |
| 2013-14 | price | self_report | 6,095 |

Part A rent records by tenure and type:
| x_tenure | type | n |
|---|---|---|
| private | flat | 707 |
| private | house | 1,333 |
| social | flat | 1,875 |
| social | house | 3,063 |

Dropped: {"2007-08: valued dwellings with no interview record": 627, "2007-08 renters: rent missing or zero": 200, "2007-08 renters: rent imputed or overwritten (rentflg not raw)": 555, "2007-08: valout below GBP 20,000 or missing": 3, "exact duplicate records (SPEC 10.7, all fields except obs_id)": 0}

## Same-object pairs and instruments
- 2007-08 same-dwelling pairs (tenant rent and surveyor value): 6,978; standard (private, under 19 years) 1,942; regulated proxy 98; social 4,938.
- Other-wave instruments: none (one valuation and one rent per dwelling; no dwelling link across EHS releases in the EUL). Part B has no rents and no repeat value of the same dwelling (the overlapping releases repeat the same interview, not a new report).

## Sanity check (descriptive OLS of ln rent on ln surveyor value, unweighted, 1/99 percentile trim within period x type on all pairs; not a result)
| sample and cell | N | slope | SE (dwelling-clustered) | cells |
|---|---|---|---|---|
| private standard lets, within region x quarter | 1,799 | 0.4205 | 0.0229 | 72 |
| private standard lets, within region x locality price band x quarter | 1,749 | 0.3769 | 0.0295 | 184 |
| private standard lets, houses, within region x quarter | 1,166 | 0.3902 | 0.0319 | 72 |
| private standard lets, flats, within region x quarter | 630 | 0.5887 | 0.0376 | 67 |
| private standard lets, within region x quarter, + C1 (log floor area, bedrooms) | 1,796 | 0.3729 | 0.0255 | 72 |
| private standard lets, within region x quarter, + C2 | 1,796 | 0.4182 | 0.0338 | 72 |
| private, resident 19+ years (flag_regulated) | 65 | 0.0652 | 0.1202 | 24 |
| social renters (flag_social) | 4,815 | 0.2401 | 0.011 | 72 |

## Comparison with results/ledger/gb_ehs0708_mvs_rented.csv (OLS rows)
| period | level | comparison | controls | noise_correction | trim | estimator | beta_f | beta_r | N |
|---|---|---|---|---|---|---|---|---|---|
| rent 2007-09 interview; value labelled 1 Oct 2004 | 1b same dwelling (survey) | national, quarter effects only; private, market proxy (not imputed, resident < 19 years) | C0 | none | p1-p99 of ln rent and ln value separately, within the analysis sample (market proxy / all  | OLS forward and reverse | 0.577 | 0.601 | 1869.000 |
| rent 2007-09 interview; value labelled 1 Oct 2004 | 1b same dwelling (survey) | within region x quarter; private, market proxy (not imputed, resident < 19 years) | C0 | none | p1-p99 of ln rent and ln value separately, within the analysis sample (market proxy / all  | OLS forward and reverse on the IV sample | 0.443 | 0.437 | 1869.000 |
| rent 2007-09 interview; value labelled 1 Oct 2004 | 1b same dwelling (survey) | within region x type8 x bedrooms, quarter; private, market proxy (not imputed, resident <  | C1 | none | p1-p99 of ln rent and ln value separately, within the analysis sample (market proxy / all  | OLS forward and reverse on the IV sample | 0.398 | 0.252 | 1869.000 |
| rent 2007-09 interview; value labelled 1 Oct 2004 | 1b same dwelling (survey) | within region x type8 x bedrooms, quarter; private, market proxy (not imputed, resident <  | C2 | none | p1-p99 of ln rent and ln value separately, within the analysis sample (market proxy / all  | OLS forward and reverse on the IV sample | 0.413 | 0.201 | 1869.000 |
| rent 2007-09 interview; value labelled 1 Oct 2004 | 1b same dwelling (survey) | within region x surveyor locality price band, type x beds, quarter; private, market proxy  | C1 | none | p1-p99 of ln rent and ln value separately, within the analysis sample (market proxy / all  | OLS forward and reverse on the IV sample | 0.353 | 0.148 | 1869.000 |
| rent 2007-09 interview; value labelled 1 Oct 2004 | 1b same dwelling (survey) | national, quarter effects only; all private renters | C0 | none | p1-p99 of ln rent and ln value separately, within the analysis sample (market proxy / all  | OLS forward and reverse | 0.538 | 0.534 | 2072.000 |
| rent 2007-09 interview; value labelled 1 Oct 2004 | 1b same dwelling (survey) | within region x quarter; all private renters | C0 | none | p1-p99 of ln rent and ln value separately, within the analysis sample (market proxy / all  | OLS forward and reverse on the IV sample | 0.389 | 0.358 | 2072.000 |
| rent 2007-09 interview; value labelled 1 Oct 2004 | 1b same dwelling (survey) | within region x type8 x bedrooms, quarter; all private renters | C1 | none | p1-p99 of ln rent and ln value separately, within the analysis sample (market proxy / all  | OLS forward and reverse on the IV sample | 0.351 | 0.197 | 2072.000 |
| rent 2007-09 interview; value labelled 1 Oct 2004 | 1b same dwelling (survey) | within region x type8 x bedrooms, quarter; all private renters | C2 | none | p1-p99 of ln rent and ln value separately, within the analysis sample (market proxy / all  | OLS forward and reverse on the IV sample | 0.381 | 0.162 | 2072.000 |
| rent 2007-09 interview; value labelled 1 Oct 2004 | 1b same dwelling (survey) | within region x surveyor locality price band, type x beds, quarter; all private renters | C1 | none | p1-p99 of ln rent and ln value separately, within the analysis sample (market proxy / all  | OLS forward and reverse on the IV sample | 0.286 | 0.108 | 2072.000 |
| rent 2007-09 interview; value labelled 1 Oct 2004 | 1b same dwelling (survey) | within region x type8 x bedrooms, quarter; market proxy, ratio trim (robustness) | C1 | none | p1-p99 of ln(rent/value) (robustness only) | OLS forward and reverse on the IV sample | 0.472 | 0.301 | 1898.000 |
| rent 2007-09 interview; value labelled 1 Oct 2004 | 1b same dwelling (survey) | within region x type8 x bedrooms, quarter; market proxy, trim percentiles over all private | C1 | none | p1-p99 of ln rent and ln value over all private renters, then market filter (earlier rule; | OLS forward and reverse on the IV sample | 0.401 | 0.242 | 1871.000 |

The ledger's main private-rent sample also requires a non-imputed rent and residence under 19 years, trims within the analysis sample, and uses region x quarter (C0) or region x type x bedrooms (C1, C2) cells; its 'within region x quarter' rows are additive region and quarter effects. The sanity rows use interacted region x quarter cells with the controls as regressors, so C1/C2 differ from the ledger's cell definition (region x type8 x bedrooms).

## Problems
- Valuation date label (1/10/04) vs fieldwork 2007-09: treated as current at fieldwork on the wiki's inference; not settled from the EHCS technical report.
- Housing benefit is included in rentwkx; social rents are administered (flagged, separate rows).
- Part B values are capped at GBP 1m and heaped (multiples of 10,000: 0.73).
- No PSU or strata in the EUL; region is the finest geography (E1 at B1 impossible).

## Decisions
- Applied (SPEC 10.21): council-tax band = `price_band_field` (robustness only; exclusion caveat: the tenant pays council tax by band). Cluster = dwelling with region SEs alongside (10.20).
- Open: part B 2011-14 owner values enter only as price-only records; the EHS household releases 2008-09 to 2012-13 not held might add more owner years (registry download item).
