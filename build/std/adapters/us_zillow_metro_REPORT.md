# us_zillow_metro adapter report (v1.2, 2026-11-14)

Adapter: `std/adapters/us_zillow_metro.py`. Config: `std/configs/us_zillow_metro.json`. Records: `D:/Housing Analysis/STD_20261114/records/us_zillow_metro.parquet` (sha256 bfc736c4d85579d7...) and `us_zillow_metro_meta.json`. validate_records: no errors, no warnings.

The record type is area, in the `std/AREA_FORMAT.md` format including its "SPEC 11 fields" section (SPEC section 11).
- Columns follow AREA_FORMAT exactly, in order: dataset ... wave. The SPEC 11 fields come next (x_main, x_row_role, period_block, flag_mixed_segment, x_pair_segment, flag_exclude_summary, tlag_A, tlag_B, tlag_method, tlag_n_A, tlag_n_B, x_lag_quarters). Dataset extras are appended last: x_seasonal_adjustment, x_n_months, x_bedrooms, x_fmr_area, x_fmr_percentile, x_source_file.
- object_level 'area'; area_level 'zip', 'county' or 'metro'; source zillow_zori, zillow_zhvi, hud_fmr or fhfa_uad; unit_of_measure per_dwelling on both sides (11.7).
- Statistics: ZORI hedonic_index; ZHVI model_prediction; UAD median; FMR model_prediction, or log_mean for county rows that average several New England towns and for metro rows that average counties.
- n_kind: listings (ZORI), appraisals (UAD), unknown otherwise.

How SPEC 11 is applied:
- 11.3: there are no transaction or asking prices, so price_concepts_main is EMPTY. ZHVI and UAD rows have x_row_role 'valuation' and x_main False.
- 11.4: ZORI (segment all_incl_mf, which includes multifamily) and ZHVI (sfr_condo) are different stocks. Their pair is a flagged mixed-segment row: flag_mixed_segment True, x_pair_segment set to the other side's segment, ZORI x_row_role 'mixed_segment'. FMR (br0-br4) and UAD (sfr) rows have x_row_role 'other' and 'valuation' and no same-segment partner.
- No row is x_main True.
- 11.10: period_block separates the FMR percentile regimes: fmr_pct45 (FY1983-1995), fmr_pct40, and fmr_pct50 (areas on the 50th percentile). Zillow and UAD rows are 'all'. Values are never chained across blocks.
- 11.11: x_lag_quarters is 4 for Zillow (the series are 3-month smoothed, so annual lags are the safe non-overlapping choice) and for UAD. It is 20 for FMR, because adjacent FMR years share ACS windows.
- 11.2: there are no time halves (tlag_* null) and no split halves.
- flag_exclude_summary is False on all rows.

## Sources (read with pandas; sha256 in the meta file)

| File | Bytes | sha256 (first 12) | Periods |
|---|---|---|---|
| RP114/Metro_zori_uc_sfrcondomfr_sm_month.csv | 1,075,563 | 1397d89685ad | 2015Q1-2026Q3 |
| RP114/Metro_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv | 4,491,441 | f921b1a98ae8 | 2000Q1-2026Q3 |
| us_zillow_20261114/raw/County_zori_uc_sfrcondomfr_sm_sa_month.csv | 1,958,290 | 9390cdcd718b | 2015Q1-2026Q3 |
| us_zillow_20261114/raw/County_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv | 13,632,587 | 12570036eb1a | 2000Q1-2026Q3 |
| us_zillow_20261114/raw/Zip_zori_uc_sfrcondomfr_sm_sa_month.csv | 10,112,515 | 2ce548bd4596 | 2015Q1-2026Q3 |
| us_zillow_20261114/raw/Zip_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv | 124,025,024 | 7aa96670b013 | 2000Q1-2026Q3 |
| us_hud_fmr_history_20261114/raw/FMR_All_1983_2027.csv | 8,455,044 | 550ccaf23872 | FY1983-FY2027 |
| HOUSING_YIELDS_20261104/data/na_area/uad_cbsa_median_value.csv | 1,045,120 | ec881eb424f2 | 2013Q1-2024Q3 |

The four new Zillow files match MANIFEST_20261114.tsv. Other metro files in RP114 (inventory, sales counts, market temperature, forecasts, income needed) are not used.

## What the records hold (3,571,848 rows; count unchanged from v1.0, columns conformed in v1.2)

Note: in the table below, the segment names are the v1.0 names. In v1.2 the segments are zori all_incl_mf, zhvi sfr_condo, fmr br0-br4 and uad sfr.

| Level | Side | Concept | Segment | Rows | Periods |
|---|---|---|---|---|---|
| ZIP | rent | asking | zori_sfrcondomfr | 159,796 | 2015Q1-2026Q3 |
| ZIP | price | appraisal | zhvi_sfrcondo_mid | 2,173,967 | 2000Q1-2026Q3 |
| county | rent | asking | zori_sfrcondomfr | 32,251 | 2015Q1-2026Q3 |
| county | price | appraisal | zhvi_sfrcondo_mid | 238,145 | 2000Q1-2026Q3 |
| county | rent | tenant_reported | fmr_0br ... fmr_4br | 141,585 each | FY1983-FY2027 |
| metro | rent | asking | zori_sfrcondomfr | 18,173 | 2015Q1-2026Q3 |
| metro | price | appraisal | zhvi_sfrcondo_mid | 79,461 | 2000Q1-2026Q3 |
| metro | rent | tenant_reported | fmr_0br ... fmr_4br | 31,768 each | FY1983-FY2027 |
| metro | price | appraisal | uad_median | 3,290 | 2013Q1-2024Q3 |

Definitions:
- Zillow monthly values are averaged to quarters (x_n_months records the months present). Rents are annualised (monthly x 12). value_log_mean = log of the published level; statistic `log_of_published_level` (UAD: `log_of_published_median`; FMR county rows with several New England towns and all FMR metro rows: `mean_log_of_records`).
- ZORI: rent concept asking, quality_adjustment `mix` (repeat-listing index in dollars, single-family, condo and multifamily).
- ZHVI: price concept appraisal with x_source_note "automated valuation model"; quality_adjustment `hedonic` because it is the model value of a home in a fixed value tier (35th-65th percentile), not a mean of transactions. It is not a surveyor valuation.
- HUD FMR: separate rent concept `tenant_reported`, segment fmr_<n>br, period = fiscal year. FMR is modelled from ACS recent-mover gross rents (40th percentile in most years; x_fmr_percentile carries 45 for 1983-1995 and 50 for areas on the 50th percentile). County rows give the FMR of the FMR area containing the county; New England town rows are averaged in logs to the county. Metro rows are equal-weight mean logs over counties mapped to the Zillow metro. FMR is not in rent_concepts_main.
- UAD: price appraisal, segment uad_median, quarterly medians of enterprise single-family purchase appraisals.
- ZORI and ZHVI are dollar levels and are comparable across areas, though both are model outputs (index_only, a v1.0 field, has been dropped).
- value_log_real uses std/cpi/USA.csv (null before 1997).

Cells by level: 26,297 ZIPs, 3,237 counties, 907 metros (727 with both ZORI and ZHVI; these are the std/geo units). FMR covers 3,229 counties, of which 1,586 map to a Zillow metro, and 722 metros. UAD: 70 of 100 metros match a Zillow metro by CBSA code; the other 30 are mostly metro divisions (MSAD codes).

Geography: geo_zip, geo_county (5-digit FIPS), geo_metro (Zillow RegionID = std/geo unit code), geo_state (FIPS), geo_national. ZIP-to-county comes from Zillow's CountyName and State; ZIP- and county-to-metro come from the same principal-city name key as std/geo and zillow_metro_v2.py. 16.5 percent of ZIP rows and 46.8 percent of county rows have no metro (non-metro areas or unmatched names). Bands: B2 = metro (76 percent of rows), B4 = state (99.5 percent), B5 = national. ZIP and county are not levels of the std/geo units table, so there is no B1 and no band for them. Cluster = geo_metro, else 'state<FIPS>'.

## Dropped rows
- Exact duplicates: none in any file.
- Metro files: 1 country row each (RegionType not msa).
- FMR: 5,285 county-row x fiscal year x bedroom cells missing or non-positive (counties entering or leaving the file).
- UAD: 1,410 metro-quarter rows whose metro code is not the CBSA of a Zillow metro.

## Instruments available
- Other wave: yes, from lagged levels of the same area at every level. These share persistent model error, so they correct only transient noise.
- Cross-source: yes. HUD FMR instruments rent at county and metro level for FY1983-2027. UAD instruments price for 70 metros in 2013-2024.
- Split halves: no, because there are no listing records.
- Same-object pairs: none (area data).

## Sanity slopes, AREA_FORMAT recipe (descriptive, not results)
This is the flagged mixed-stock pair, because the dataset has no main pair: ZORI (all_incl_mf) on ZHVI (sfr_condo), matched on area and quarter, OLS with weights 1.

| Level | Demeaning | beta_f | beta_r | product | N area-periods | areas | cells |
|---|---|---|---|---|---|---|---|
| ZIP (finest with both sides) | county x quarter | 0.337 | 1.150 | 0.388 | 151,905 | 7,863 | 15,664 |
| ZIP | quarter only | 0.477 | 1.505 | 0.718 | 159,473 | 8,305 | 47 |
| county | state x quarter | 0.583 | 1.298 | 0.756 | 32,097 | 1,365 | 2,231 |
| county | quarter only | 0.583 | 1.352 | 0.788 | 32,246 | 1,366 | 47 |
| metro | state x quarter | 0.618 | 1.213 | 0.749 | 17,687 | 726 | 2,141 |
| metro | quarter only | 0.580 | 1.333 | 0.774 | 17,875 | 727 | 47 |

## Earlier sanity slopes (v1.0 records, same values; descriptive)
OLS of ln rent on ln price and of ln price on ln rent. Trims are p1/p99 of each side within period.

| Comparison | beta_f | beta_r | N |
|---|---|---|---|
| Metros within state x year, annual means 2015-2025, OLS | 0.605 | 1.191 | 3,869 (594 metros) |
| Metros, year effects only, OLS | 0.561 | 1.298 | 3,911 |
| Metros within state x year, IV with t-3 levels both ways | 0.599 | 1.271 (product 0.761) | 2,298 |
| ZIPs within metro x quarter, 2024 | 0.333 | 1.147 | 20,483 (5,446 ZIPs) |
| ZIPs within county x quarter, 2024 | 0.313 | 1.058 | 20,004 |
| Counties within state x quarter, 2024 | 0.581 | 1.224 | 3,558 (922 counties) |
| Counties within metro x quarter, 2024 | 0.458 | 1.139 | 1,974 |
| FMR 2br FY2024 on ZHVI 2023, counties within state | 0.352 | 1.224 | 2,966 |
| Metros 2023, ZORI on ZHVI (IV UAD); ZHVI on ZORI (IV FMR 2br FY2024) | 0.557 | 1.687 (product 0.939) | 67 |

## Comparison with results/ledger/us_zillow_metro.csv (zillow_metro_v2.py)

| Ledger row | beta_f | beta_r | product | N | Records here |
|---|---|---|---|---|---|
| Metros within state x year, both-way IV (t-3) | 0.602 | 1.280 | 0.770 | 2,296 | 0.599 / 1.271 / 0.761, N 2,298 |
| Metros, year effects only, OLS | 0.561 | 1.350 | 0.757 | 2,338 | OLS 0.561 / 1.298 on N 3,911 (more metros: no IV-sample restriction) |
| 2023 cross-source, ZHVI by UAD, ZORI by FMR | 0.581 | 1.529 | 0.889 | 79 | 0.557 / 1.687 / 0.939, N 67 |
| ZIP and county rungs | impossible | | | | now possible (rows above) |

The main row reproduces to within 0.01. The 2023 cross-source row differs because the metro matching differs. The ledger matched UAD and FMR to Zillow metros by name key (79 metros, FY2026 FMR areas). The records match UAD by CBSA code (67 metros with all four series) and use the FMR history mean over counties (FY2024).

## Problems
1. Terms of use are a publication blocker (config notes). The general Zillow Terms forbid automated copying and derivative works, except that Aggregate Data may be used for market analysis with the citation "Data Provided by Zillow Group". The research-data page says academics may use the data with attribution. The metro files on disk were fetched by script on 2026-11-13; the ZIP and county files were downloaded by browser.
2. Seasonal adjustment differs. Metro ZORI is smoothed only ('sm'), while ZIP and county ZORI are smoothed and seasonally adjusted ('sm_sa'). Within-quarter comparisons are unaffected; mixing levels across those files is not.
3. ZHVI is a model value and ZORI a model index, so both carry model error, and lagged-level instruments share it.
4. Stock differs across the two series. ZORI includes multifamily; ZHVI covers single-family and condo homes only.
5. FMR rows are counties, and every county in an FMR area gets the same FMR, so FMR varies only across FMR areas. FMR geography changes over years (x_fmr_area). Before FY2001, and in 2001-2018 for some areas, the percentile is not 40.
6. The name-key metro match leaves 16.5 percent of ZIP rows and 47 percent of county rows without a metro. The UAD match misses 30 metro divisions.

## Open decisions
- Zillow has no transaction prices (SPEC 11.3). Does the dataset enter summaries only as a valuation-row dataset, with no main row, or is ZHVI accepted as the price side for US metro, county and ZIP comparisons? price_concepts_main is empty pending this.
- The ZORI-ZHVI pair is mixed-stock (11.4). Should it be the only Zillow pair, or should ZORI single-family series be added (Zillow publishes ZORI SFR-only files, not on disk; downloading them needs approval) so that it can pair with ZHVI on a matching segment?
- Whether ZHVI should be coded `appraisal` (as here) or get its own concept for automated valuations. SPEC has no AVM concept.
- How to resolve the Zillow terms before publishing: confirm the coverage, or re-download the metro files by browser.
- Whether FMR metro rows should use HUD area membership instead of the Zillow county name key, and whether to keep the pre-2001 percentiles.
