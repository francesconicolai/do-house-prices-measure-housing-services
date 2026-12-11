# us_safmr_uad_zip adapter report (v1.2, 2026-11-14)

Adapter: `std/adapters/us_safmr_uad_zip.py`. Config: `std/configs/us_safmr_uad_zip.json`. Records: `D:/Housing Analysis/STD_20261114/records/us_safmr_uad_zip.parquet` and `us_safmr_uad_zip_meta.json`. The meta file holds every source sha256 and the records sha256. Records sha256: 03458a4c31f9072e... validate_records: no errors, no warnings.

The record type is area, in the `std/AREA_FORMAT.md` format including its "SPEC 11 fields" section.
- Columns follow AREA_FORMAT exactly, in order. The SPEC 11 fields come next. Dataset extras are appended last: x_source_file, x_vintage, x_revised, x_bedrooms, x_hud_area_own, x_hud_area_source, x_zcta_dist_km, x_tract_centroid, x_parity.
- object_level 'area'; area_level 'zcta' (rent and price) or 'tract' (price); source hud_safmr or fhfa_uad; unit_of_measure per_dwelling on both sides (11.7).
- Rent segments are br0-br4 (SAFMR bedroom sizes); the price segment is sfr.
- Statistics: SAFMR model_prediction; UAD tract median; UAD ZCTA log_mean.

New in v1.2: ZCTA-level UAD rows (168,267). Each is the mean of ln tract medians over the tracts placed in the ZCTA, with n_underlying = tracts, so both sides now exist at the ZCTA level (135,834 ZCTA-years with both sides).

How SPEC 11 is applied:
- 11.3: price_concepts_main is EMPTY. All UAD rows have x_row_role 'valuation' and x_main False.
- 11.4: SAFMR bedroom segments never match the UAD single-family segment. Every row therefore has flag_mixed_segment True, with x_pair_segment 'sfr' on rent rows and 'br2' on price rows (br2 is the v2 main pairing). SAFMR rows have x_row_role 'mixed_segment'. No row is x_main True.
- 11.10: period_block separates the SAFMR vintages: safmr_equiv_2011, safmr_final_2012_2015, safmr_hypothetical_2016_2017, safmr_advisory_2018, safmr_final_2019on. UAD rows are 'all'.
- 11.2: the UAD odd and even years are time halves. They are stored in tlag_A and tlag_B on the ZCTA price rows: the ZCTA mean of year-demeaned ln tract medians, odd years 2015-2023 against even years 2014-2022, repeated on every year row of the ZCTA, with tract counts in tlag_n_A/B. half_A/half_B stay null and split_half is false.
- Deviation: these time halves span the whole 2014-2023 panel, not halves within one period, because that is the v2 instrument.
- 11.11: x_lag_quarters is 20 for SAFMR, because adjacent SAFMR years share 4 of 5 ACS years, so a rent lag needs at least 5 years. It is 4 for UAD (annual, non-overlapping).
- flag_exclude_summary is False on all rows.

## Sources

The SAFMR files are listed below with the fiscal year each is used for. The revised file is preferred where HUD issued one. The sha256 values agree with MANIFEST_20261114.tsv.

| FY | File | Vintage | Rows | ZIPs |
|---|---|---|---|---|
| 2011 | fy2011_equiv_zc_rents_acs.xls | equivalent ZIP rents (ACS) | 19,864 | 18,728 |
| 2012 | small_area_fmrs_fy2012.xls | final | 20,981 | 19,733 |
| 2013 | small_area_fmrs_fy2013.xls | final | 22,980 | 21,860 |
| 2014 | small_area_fmrs_fy2014.xls | final | 22,942 | 21,808 |
| 2015 | small_area_fmrs_fy2015f.xls | final | 21,592 | 20,536 |
| 2016 | final_fy2016_hypothetical_safmrs.xlsx | hypothetical | 24,758 | 23,501 |
| 2017 | FY2017_hypothetical_safmrs.xlsx | hypothetical | 24,766 | 23,510 |
| 2018 | fy2018_advisory_safmrs_revised_feb_2018.xlsx | advisory (revised) | 25,838 | 23,596 |
| 2019-2023 | fy20xx_safmrs_rev(ised).xlsx | final, revised | 26,019-27,331 | 23,687-24,861 |
| 2024 | fy2024_safmrs_revised.xlsx + fy2024_safmrs_nonmetro.xlsx | final, revised; non-metro ZIPs added | 47,008 | 38,619 |
| 2025-2026 | fy2025/2026_safmrs_revised.xlsx | final, revised | 51,899 / 51,895 | 38,642 / 38,601 |
| 2027 | FY27_safmrs.xlsx | final | 51,871 | 38,601 |

Other inputs:
- The original (unrevised) files for FY2019-2026 are read only to count how many values the revisions changed.
- us_indices/raw/hud_safmr/safmr_fy2026_table.csv is a cross-check; safmr_fy2026_zcta_attributes.csv gives the ZCTA centroids.
- us_census_gazetteer/raw/Gaz_tracts_national.zip gives 2010 tract centroids.
- uad_tract_median_value.csv is the UAD v3.3 extract, 135,625,298 bytes, sha256 c9817ddfbefd...
- FY2018 and the unrevised FY2021 xlsx fail in openpyxl because of their SAS-written properties. The adapter reads them after dropping styles.xml and docProps/core.xml in memory; no file on disk is modified.

## What the records hold (v1.2: 2,948,363 rows = 2,780,096 v1.0 rows + 168,267 ZCTA-level UAD rows)

In the table below, segment names are those of v1.0. In v1.2: rent br0-br4, price sfr.

| Side | Concept | Segment | Rows | Periods |
|---|---|---|---|---|
| rent | tenant_reported | safmr_0br ... safmr_4br | 449,635 each | FY2011-FY2027 |
| price | appraisal | uad_median_purchase | 531,921 | 2013-2023 |

**Rent rows: ZIP x fiscal year x bedrooms, annualised (x 12).**
- The concept is tenant_reported because SAFMR is HUD's modelled 40th-percentile gross rent of recent movers. HUD builds it as the ZIP's ACS 5-year rent ratio to the metro, times the metro FMR; small ZIPs take county or metro defaults.
- A ZIP listed in several areas or counties in one file (older files list ZIP x county) is averaged in logs, with statistic mean_log_of_records.
- x_vintage, x_revised and x_source_file record where each value comes from.
- geo_hud_fmr_area takes the FY2026 parent from std/geo for 2,241,705 rent rows. Otherwise it takes the row's own HUD code (3,525 rows) or a code constructed as METRO<cbsa>M<cbsa> from an old file's CBSA (2,945 rows); x_hud_area_source says which.
- Fiscal year t runs from October t-1 and uses ACS data ending about three years earlier.

**Price rows: tract x calendar year.**
- The value is the UAD median purchase appraisal of enterprise single-family loans, concept appraisal, statistic log_of_published_median.
- Each tract is placed in a ZCTA by nearest ZCTA centroid within 10 km, as in safmr_uad_zip_v2.py.
- Centroids come from the exact 2010 GEOID for 386,423 tract-years. For 143,123 tract-years (2020 tracts split from a 2010 tract) the centroid is the mean centroid of the 2010 tracts with the same state + county + 4-digit base. This fallback is new: v2 dropped these tracts. x_tract_centroid records which rule applied.
- 2,375 tract-years have no centroid and 13,638 lie beyond 10 km, so geo_zcta is null for them.
- x_parity marks odd and even years. They form the price other-wave instrument and are not stored as half_A/half_B, because they are different years, not random halves.

**Cells and bands.**
- Cells: rents cover 38,941 ZIPs; prices cover 66,411 tracts in 19,202 ZCTAs; there are 2,553 HUD areas in all.
- Bands: B1 comes from the zcta level (its HUD-area band code) and from hud_fmr_area (the primary B1 level), on 94.4 percent of rows. B4 is the state and B5 the nation. There is no B2 or B3.
- Cluster: geo_hud_fmr_area.

## Dropped rows
- Exact duplicate rows (all in the ZIP x county-style files FY2011-2016): 1,244 / 2,710 / 1,167 / 1,218 / 1,192 / 2,242.
- UAD suppressed tract-years: 333,603. Quarterly UAD rows are not in the tract extract's annual filter (only QUARTER 5 is used).
- No SAFMR value was missing.

## Checks
- FY2026 revised file against the FY2026 table already on disk: all 38,601 ZIPs match, and the 2-bedroom values are equal for 98.5 percent of them. The rest differ by up to 0.18 log. That table is the original release, and the revision changed 1.5 percent of 2-bedroom values.
- Share of 2-bedroom values changed by revision: FY2019 3.3, FY2020 0.9, FY2021 1.1, FY2022 4.3, FY2023 0.8, FY2024 0.2, FY2025 2.5, FY2026 1.5 percent.

## Instruments available
- Price, other wave: yes. Odd and even UAD years give independent appraisal samples, though they share persistent tract effects.
- Rent, other wave: possible now, using another SAFMR fiscal year. Adjacent years share four of five ACS years and HUD's model, so the instrument needs years at least five apart.
- Split halves: no.
- Cross-source: none inside this dataset. The HUD FMR and Zillow ZIP files are in us_zillow_metro.

## Sanity slopes, AREA_FORMAT recipe (descriptive, not results)
This is the flagged mixed pair, because no main pair exists: SAFMR br2 against the UAD ZCTA log_mean, matched on area and period label. SAFMR fiscal year t is set against UAD calendar year t, as the recipe matches on period. OLS, weights 1.

| Level | Demeaning | beta_f | beta_r | product | N area-years | areas | cells |
|---|---|---|---|---|---|---|---|
| ZCTA | HUD area x year | 0.188 | 0.993 | 0.187 | 135,019 | 14,757 | 5,986 |
| ZCTA | year only | 0.458 | 1.325 | 0.607 | 135,834 | 14,869 | 11 |

## Earlier sanity slopes (v1.0, descriptive; rebuild of the v2 design)
These are weighted by the harmonic mean of tract counts; trims are p1/p99. The first four rows rebuild the v2 design: ln 2-bedroom SAFMR FY2026 against the ZIP mean of year-demeaned ln tract medians, with odd years 2015-2023 as A and even years 2014-2022 as B.

| Comparison | OLS fwd | IV fwd (B for A) | OLS rev | N | Clusters |
|---|---|---|---|---|---|
| ZIPs within HUD area, exact-gazetteer tracts only (v2 sample) | 0.254 | 0.256 | 1.075 | 15,269 | 1,264 |
| ZIPs within HUD area, all tracts (split-tract fallback) | 0.278 | 0.280 | 1.007 | 16,978 | 1,359 |
| ZIPs national, v2 sample | 0.566 | 0.567 | 1.220 | 15,722 | |
| ZIPs national, all tracts | 0.586 | 0.587 | 1.149 | 17,422 | |
| Panel: SAFMR 2br FY t on UAD year t-1, ZIPs within HUD area x year, 2013-2022 | 0.206 | | 0.960 | 120,762 | |

The panel slope by year is 0.185 (FY2016), 0.223 (FY2020) and 0.227 (FY2024).

## Comparison with results/ledger/us_safmr_uad_zip.csv (safmr_uad_zip_v2.py)

| Ledger row | beta_f | beta_r | product | N | Records here |
|---|---|---|---|---|---|
| ZIPs within HUD metro area, 2br, IV other wave | 0.255 | 1.093 (OLS) | 0.279 | 15,264 (1,263 clusters) | 0.256 / 1.075, N 15,269 (1,264) |
| same, OLS | 0.253 | 1.093 | 0.277 | 15,264 | 0.254 |
| ZIPs national, IV other wave | 0.531 | 1.248 | 0.663 | 15,717 | 0.567 / 1.220, N 15,722 |

The within-HUD-area row reproduces. The reverse slope differs in the second decimal (1.075 against 1.093), probably because the weights or trim order differ slightly. The national row is 0.04 higher here on almost the same sample. The cause was not traced; the ledger script may weight or trim the national row differently. With the split-tract fallback, 1,700 more ZIPs enter and the within-area slope rises to 0.28.

## Problems
1. SAFMR is modelled. It is HUD's ACS-based 40th percentile with defaults for small ZIPs, not a market rent observation. About a quarter of ZIPs sit at their metro's modal value (v2 ledger).
2. Coverage changes over time. The vintages differ: FY2011 equivalent rents, FY2012-2015 final files, FY2016-2017 hypothetical, FY2018 advisory. The FY2024+ files cover all ZIPs, including non-metro ones (38.6k), while earlier files cover metro ZIPs only (19k-25k).
3. FY2011-2015 files carry CBSA codes, not HUD area codes. Their ZIPs take the FY2026 parent where possible. HUD area definitions changed over the period (2023 delineation in FY2025).
4. The tract-ZCTA crosswalk is approximate (nearest centroid, 2010 gazetteer), and the split-tract centroids are approximations.
5. UAD covers enterprise purchase appraisals only, and suppression rises in 2023.

## Open decisions
- No transaction prices (SPEC 11.3). Does the dataset enter summaries as a valuation-row dataset only, with no main row, or is UAD accepted as the price side? price_concepts_main is empty pending this.
- Every pair is mixed-segment (11.4): bedroom-sized SAFMR rents against single-family purchase appraisals. Which rent segment should be the flagged headline pairing (br2 as in v2, or br3, which is closer to single-family stock)?
- Should the time halves be per period (e.g. two years per block) instead of the whole-panel odd/even means stored now?
- Whether to keep the split-tract centroid fallback (more ZIPs, slope 0.28) or the v2 exact-match sample (0.256) as the main crosswalk. A 2020 tract gazetteer would remove the approximation; it is not on disk and would be a download needing approval.
- Which fiscal-year lag to pair with a UAD calendar year (t-1 here, as a sanity choice), and how far apart SAFMR years must be for the rent instrument.
- Whether the hypothetical (FY2016-2017) and advisory (FY2018) vintages enter the main panel.
