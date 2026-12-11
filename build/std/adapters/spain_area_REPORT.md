# spain_area adapter report (Tier 3 area records)

Adapter `std/adapters/spain_area.py` version 1.1 (2026-11-14, SPEC 11 conformance); records `D:/Housing Analysis/STD_20261114/records/spain_area.parquet` (1,082,611 rows, sha256 e295f0484041c919...); config `std/configs/spain_area.json`. Record format: SPEC section 2 area record as extended by the coordinator's area format of 14 November 2026 (one row per area x period x side x source x segment x statistic x unit). validate_records passed (area mode).

## Sources (read only) and hashes
| source | file | sha256 |
|---|---|---|
| serpavi | D:\Housing Data\es_serpavi\raw\2026-03_09_bd_SERPAVI_2011-2024_-_DEFINITIVO_WEB_v2.xlsx | f00ca4d7f27d23f811b229d97e65e3854c4563f8a5f3f16afdb023e326226ce9 |
| mivau | D:\Housing Data\es_mivau_valor_tasado\raw\35103500.XLS | e85101b09adf46a382b5a92a7f62f0ef636432c45fc8e4cee700313c5269ad26 |
| incasol | D:\Housing Data\es_catalonia_rents\raw\qww9-bvhh.csv | 65f15b3a7a48680a2bdec81b3172f4ba81907858082c0d58a1993e7db10b3070 |
| ine69337 | D:\Housing Data\worldwide_rent_price_20261113\raw\RP301\69337.csv | cd7563732edc35d2eeac775ecc5d987974f9b76b794322eb5b5b22b88fc08bfe |
| bcn:trimestral_bcn_lloguer_m2.xlsx | D:\Housing Data\worldwide_rent_price_20261113\raw\RP305\trimestral_bcn_lloguer_m2.xlsx | 21b80c74fa7a3ff830e7e397fa35dcd88c70cc12d8cd760d82ad7a2449bcdae8 |
| bcn:Trimestrals_Barcelona_2025.xlsx | D:\Housing Data\worldwide_rent_price_20261113\raw\RP305\Trimestrals_Barcelona_2025.xlsx | 387a5938fe27e887c4ea9cb0dbd00beed648d39c79287113ae4d5e88d6ff6a7e |
| bcn:Trimestrals_Barcelona_2026.xlsx | D:\Housing Data\worldwide_rent_price_20261113\raw\RP305\Trimestrals_Barcelona_2026.xlsx | f1d46a029571c175aed648b9769c70b58a958cfacd6926b4de169e6c727ab630 |

SERPAVI census sections and municipalities are read from the parquet copies of the workbook sheets in `D:/Housing Data/es_serpavi/derived/` (written by `intl/spain_area/es_muni_v2.py`); their hashes are in the meta file. Province and CCAA sheets are read from the workbook. Excluded: RP304 listings (thin-scrape exclusion), INCASOL supramunicipal file hepw-33ik (comarques, no std/geo level), SERPAVI 'Distritos' sheet (census districts, no std/geo level).

## Concepts kept apart (never pooled)
- `serpavi` rent `contract_stock`: IRPF leases in force (individual landlords; social and rent-controlled housing excluded per SERPAVI methodology); medians, flats (collective) and houses (single-family) separately; Basque Country and Navarre absent.
- `incasol` rent `contract_new`: Catalan bond-deposit register, mean rent per contract (no floor area), municipalities, quarterly 2019Q1-2026Q2 and annual 2007-2025 from the publisher's full-year line.
- `incasol_bcn` rent `contract_new`: same register, Barcelona barris, mean rent per m2.
- `mivau` price `appraisal`: bank appraisals, municipalities over 25,000, mean per m2.
- `ine69337_irpf` rent `contract_stock` and `ine69337_notarial` price `transaction` (notarial): sub-city districts of 17 cities (rents for 15; Bilbao and Vitoria-Gasteiz have no IRPF rents) and the cities themselves.
- `registradors_bcn` price `transaction` (registered sales): Barcelona barris, 2025 and Jan-Jun 2026 only.

## Rows by side, source, concept, level, segment
| side | source | concept | area_level | segment | unit_of_measure | statistic | rows | periods |
|---|---|---|---|---|---|---|---|---|
| price | ine69337_notarial | transaction | ine_subcity_district | all | per_dwelling | mean | 6580 | 2011-2025 |
| price | ine69337_notarial | transaction | ine_subcity_district | all | per_m2 | mean | 6580 | 2011-2025 |
| price | ine69337_notarial | transaction | ine_subcity_district | flat | per_dwelling | mean | 6550 | 2011-2025 |
| price | ine69337_notarial | transaction | ine_subcity_district | flat | per_m2 | mean | 6550 | 2011-2025 |
| price | ine69337_notarial | transaction | ine_subcity_district | house | per_dwelling | mean | 1907 | 2011-2025 |
| price | ine69337_notarial | transaction | ine_subcity_district | house | per_m2 | mean | 1907 | 2011-2025 |
| price | ine69337_notarial | transaction | municipality | all | per_dwelling | mean | 272 | 2010-2025 |
| price | ine69337_notarial | transaction | municipality | all | per_m2 | mean | 272 | 2010-2025 |
| price | ine69337_notarial | transaction | municipality | flat | per_dwelling | mean | 272 | 2010-2025 |
| price | ine69337_notarial | transaction | municipality | flat | per_m2 | mean | 272 | 2010-2025 |
| price | ine69337_notarial | transaction | municipality | house | per_dwelling | mean | 266 | 2010-2025 |
| price | ine69337_notarial | transaction | municipality | house | per_m2 | mean | 266 | 2010-2025 |
| price | mivau | appraisal | municipality | all | per_m2 | mean | 31263 | 2005-2026Q2 |
| price | mivau | appraisal | municipality | all_over5y | per_m2 | mean | 24106 | 2010-2026Q2 |
| price | mivau | appraisal | municipality | all_upto5y | per_m2 | mean | 8924 | 2010-2026Q2 |
| price | registradors_bcn | transaction | barcelona_barri | all | per_m2 | mean | 421 | 2025-2026Q2 |
| price | registradors_bcn | transaction | barcelona_barri | new | per_m2 | mean | 210 | 2025-2026Q2 |
| price | registradors_bcn | transaction | barcelona_barri | used | per_m2 | mean | 419 | 2025-2026Q2 |
| rent | incasol | contract_new | municipality | all | per_dwelling | mean | 19491 | 2007-2026Q2 |
| rent | incasol_bcn | contract_new | barcelona_barri | all | per_m2 | mean | 4270 | 2014-2026Q2 |
| rent | ine69337_irpf | contract_stock | ine_subcity_district | all | per_dwelling | mean | 3975 | 2017-2024 |
| rent | ine69337_irpf | contract_stock | ine_subcity_district | all | per_dwelling | median | 3975 | 2017-2024 |
| rent | ine69337_irpf | contract_stock | ine_subcity_district | all | per_m2 | mean | 3975 | 2017-2024 |
| rent | ine69337_irpf | contract_stock | ine_subcity_district | all | per_m2 | median | 3975 | 2017-2024 |
| rent | ine69337_irpf | contract_stock | municipality | all | per_dwelling | mean | 210 | 2011-2024 |
| rent | ine69337_irpf | contract_stock | municipality | all | per_dwelling | median | 210 | 2011-2024 |
| rent | ine69337_irpf | contract_stock | municipality | all | per_m2 | mean | 210 | 2011-2024 |
| rent | ine69337_irpf | contract_stock | municipality | all | per_m2 | median | 210 | 2011-2024 |
| rent | serpavi | contract_stock | autonomous_community | flat | per_dwelling | median | 243 | 2011-2024 |
| rent | serpavi | contract_stock | autonomous_community | flat | per_m2 | median | 243 | 2011-2024 |
| rent | serpavi | contract_stock | autonomous_community | house | per_dwelling | median | 243 | 2011-2024 |
| rent | serpavi | contract_stock | autonomous_community | house | per_m2 | median | 243 | 2011-2024 |
| rent | serpavi | contract_stock | census_section | flat | per_dwelling | median | 317433 | 2011-2024 |
| rent | serpavi | contract_stock | census_section | flat | per_m2 | median | 317433 | 2011-2024 |
| rent | serpavi | contract_stock | census_section | house | per_dwelling | median | 91484 | 2011-2024 |
| rent | serpavi | contract_stock | census_section | house | per_m2 | median | 91484 | 2011-2024 |
| rent | serpavi | contract_stock | municipality | flat | per_dwelling | median | 28716 | 2011-2024 |
| rent | serpavi | contract_stock | municipality | flat | per_m2 | median | 28716 | 2011-2024 |
| rent | serpavi | contract_stock | municipality | house | per_dwelling | median | 33059 | 2011-2024 |
| rent | serpavi | contract_stock | municipality | house | per_m2 | median | 33052 | 2011-2024 |
| rent | serpavi | contract_stock | province | flat | per_dwelling | median | 681 | 2011-2024 |
| rent | serpavi | contract_stock | province | flat | per_m2 | median | 681 | 2011-2024 |
| rent | serpavi | contract_stock | province | house | per_dwelling | median | 681 | 2011-2024 |
| rent | serpavi | contract_stock | province | house | per_m2 | median | 681 | 2011-2024 |

## Cells (area x period) by level and source
| level | source | side | concept | rows | areas | area_periods | periods | n_periods | rows_with_halves |
|---|---|---|---|---|---|---|---|---|---|
| autonomous_community | serpavi | rent | contract_stock | 972 | 19 | 243 | 2011-2024 | 14 | 0 |
| barcelona_barri | incasol_bcn | rent | contract_new | 4270 | 73 | 4270 | 2014-2026Q2 | 62 | 0 |
| barcelona_barri | registradors_bcn | price | transaction | 1050 | 72 | 421 | 2025-2026Q2 | 6 | 0 |
| census_section | serpavi | rent | contract_stock | 817834 | 29184 | 346481 | 2011-2024 | 14 | 0 |
| ine_subcity_district | ine69337_irpf | rent | contract_stock | 15900 | 498 | 3975 | 2017-2024 | 8 | 0 |
| ine_subcity_district | ine69337_notarial | price | transaction | 30074 | 524 | 6580 | 2011-2025 | 13 | 0 |
| municipality | incasol | rent | contract_new | 19491 | 705 | 19491 | 2007-2026Q2 | 49 | 0 |
| municipality | ine69337_irpf | rent | contract_stock | 840 | 15 | 210 | 2011-2024 | 14 | 0 |
| municipality | ine69337_notarial | price | transaction | 1620 | 17 | 272 | 2010-2025 | 16 | 0 |
| municipality | mivau | price | appraisal | 64293 | 306 | 31263 | 2005-2026Q2 | 108 | 0 |
| municipality | serpavi | rent | contract_stock | 123543 | 3486 | 36861 | 2011-2024 | 14 | 37910 |
| province | serpavi | rent | contract_stock | 2724 | 52 | 681 | 2011-2024 | 14 | 0 |

Same-object pairs: none (area aggregates). Rows at several levels coexist (section, municipality, province, CCAA for SERPAVI; district and city for INE 69337); the engine must select one level per comparison.

## Dropped rows by reason
| reason | rows |
|---|---|
| serpavi census_section: suppressed or empty cells | 1214574 |
| serpavi municipality: suppressed or empty cells | 330001 |
| serpavi province: suppressed or empty cells | 188 |
| serpavi autonomous_community: suppressed or empty cells | 148 |
| mivau: rows without a total value (n.r or blank) | 111 |
| mivau: municipality name not matched to an INE code | 0 |
| mivau: duplicate municipality-quarter lines merged (count-weighted) | 0 |
| incasol: exact duplicate rows | 0 |
| incasol: cumulative year-to-date lines (gener-juny, gener-setembre) not used (would double count) | 11920 |
| incasol: suppressed rent (blank) or zero contracts | 16130 |
| ine69337: exact duplicate rows | 0 |
| ine69337: empty cells | 45486 |
| incasol_bcn: suppressed barri cells (< 6 contracts, nd or 0) | 475 |
| registradors_bcn: empty or zero barri cells | 264 |

MIVAU municipality names not matched to an INE code (0): 

## Instruments available
- Split halves (half_A / half_B, ln values; half_method states the construction):
  - serpavi municipality rows: random halves of census sections (crc32(CUSEC) % 2), count-weighted mean of ln section medians. A split by sub-area, not by lease; the full-sample analogue is `x_section_logmean` (the published municipal median is `value_nominal`). Rows with halves: 37,910.
  - No other source has random halves; INE 69337 publishes district aggregates only.
- Time halves (SPEC 11.2: not split halves; stored in tlag_A / tlag_B / tlag_method / tlag_n_A / tlag_n_B, for a separately labelled lag-instrument row):
  - mivau annual rows: quarters 1+3 vs 2+4 (different appraisals). Rows: 12,982.
  - incasol annual rows 2019-2025 and incasol_bcn annual rows: Q1+Q2 vs Q3+Q4 (different contracts). Rows: 2,389 and 803.
  - registradors_bcn 2025: Q1+Q2 vs Q3+Q4. Rows: 168.
- Other-period lags of the same area (config other_wave true): every annual panel. SERPAVI and INE 69337 IRPF rents are stocks of leases in force, so lagged rents share continuing leases (reverse IV biased toward OLS).
- Only the SERPAVI section split is a split of different dwellings at the same date; the time halves assume within-year noise is independent across half-years and that within-year trends are common across areas.

## Bands
| band | info |
|---|---|
| field_map | {'census_section': 'geo_census_section', 'barcelona_barri': 'geo_barcelona_barri', 'ine_subcity_district': 'geo_ine_subcity_district', 'municipality': 'geo_municipality', 'municipality_over_25k': 'geo_municipality_over_25k', 'province': 'geo_province', 'autonomous_community': 'geo_autonomous_community', 'national': 'geo_national'} |
| B1 | filled from ['barcelona_barri']; 0.005 of rows have a code |
| B2 | filled from ['municipality_over_25k']; 0.658 of rows have a code |
| B3 | filled from ['census_section', 'barcelona_barri', 'municipality', 'province']; 0.999 of rows have a code |
| B4 | filled from ['census_section', 'barcelona_barri', 'municipality', 'province', 'autonomous_community']; 1.000 of rows have a code |
| B5 | filled from ['census_section', 'barcelona_barri', 'ine_subcity_district', 'municipality', 'province', 'autonomous_community']; 1.000 of rows have a code |

## Sanity slopes, all annual rows incl. valuation and mixed-segment pairs (descriptive OLS across areas, weights 1; not results; see the SPEC 11 section below for main rows)
| pair | comparison | beta_f_ols | beta_r_ols | product | N | n_areas | n_cells | periods |
|---|---|---|---|---|---|---|---|---|
| serpavi flat rent per m2 x mivau appraisal per m2, municipalities > 25k | within geo_province x period | 0.65 | 1.133 | 0.736 | 3622 | 288 | 424 | 2011-2024 |
| serpavi flat rent per m2 x mivau appraisal per m2, municipalities > 25k | period effects only | 0.778 | 1.062 | 0.826 | 3879 | 306 | 14 | 2011-2024 |
| serpavi house rent per m2 x mivau appraisal per m2, municipalities > 25k | within geo_province x period | 0.711 | 0.761 | 0.541 | 3615 | 284 | 424 | 2011-2024 |
| serpavi house rent per m2 x mivau appraisal per m2, municipalities > 25k | period effects only | 0.752 | 0.907 | 0.682 | 3872 | 302 | 14 | 2011-2024 |
| incasol new-lease rent per contract x mivau appraisal per m2 (C0/C1 mismatch), Catalan municipalities > 25k | within geo_province x period | 0.7 | 1.161 | 0.812 | 885 | 50 | 57 | 2007-2025 |
| incasol new-lease rent per contract x mivau appraisal per m2 (C0/C1 mismatch), Catalan municipalities > 25k | period effects only | 0.733 | 1.179 | 0.864 | 904 | 51 | 19 | 2007-2025 |
| ine69337 IRPF rent per m2 x notarial price per m2, sub-city districts | within geo_municipality x period | 0.417 | 1.78 | 0.743 | 3971 | 497 | 120 | 2017-2024 |
| ine69337 IRPF rent per m2 x notarial price per m2, sub-city districts | period effects only | 0.624 | 1.359 | 0.848 | 3971 | 497 | 8 | 2017-2024 |
| ine69337 IRPF rent per dwelling x notarial price per dwelling (C0), sub-city districts | within geo_municipality x period | 0.41 | 2.201 | 0.903 | 3971 | 497 | 120 | 2017-2024 |
| ine69337 IRPF rent per dwelling x notarial price per dwelling (C0), sub-city districts | period effects only | 0.489 | 1.8 | 0.88 | 3971 | 497 | 8 | 2017-2024 |
| incasol_bcn new-lease rent per m2 x registered used-sale price per m2, Barcelona barris (2025 only) | within geo_bcn x period | 0.486 | 1.512 | 0.736 | 70 | 70 | 1 | 2025-2025 |
| incasol_bcn new-lease rent per m2 x registered used-sale price per m2, Barcelona barris (2025 only) | period effects only | 0.486 | 1.512 | 0.736 | 70 | 70 | 1 | 2025-2025 |

## Comparison with results/ledger/spain_area.csv (top rows by reliability)
| dataset | level | comparison | controls | noise_correction | period | beta_f | beta_r | product | N | reliability |
|---|---|---|---|---|---|---|---|---|---|---|
| INE Indicadores Urbanos 69337: IRPF-declared rents and Notar | 4 neighbourhood | districts within city x year | C1 | IV other wave | 2019-2024 | 0.425 | 1.805 | 0.767 | 2890.0 | 6.0 |
| Barcelona barris: INCASOL bond-deposit contract rents (new l | 4 neighbourhood | barris within district x year | C1 | both-way IV | 2015-2025 | 0.448 | 1.425 | 0.638 | 562.0 | 6.0 |
| Barcelona barris: INCASOL bond-deposit contract rents (new l | 4 neighbourhood | barris within district x year | C1 | both-way IV | 2015-2025 | 0.394 | 1.592 | 0.628 | 542.0 | 6.0 |
| Barcelona barris: INCASOL bond-deposit contract rents (new l | 4 neighbourhood | barris within district x year | C1 | both-way IV | 2015-2025 | 0.394 | 1.588 | 0.626 | 542.0 | 6.0 |
| Barcelona barris: INCASOL bond-deposit contract rents (new l | 4 neighbourhood | barris within district x year | C1 | both-way IV | 2015-2025 | 0.424 | 1.37 | 0.582 | 595.0 | 6.0 |
| Barcelona barris: INCASOL bond-deposit contract rents (new l | 4 neighbourhood | barris within district x year | C1 | both-way IV | 2015-2025 | 0.393 | 1.636 | 0.643 | 530.0 | 6.0 |
| Barcelona barris: INCASOL bond-deposit contract rents (new l | 4 neighbourhood | barris within district x year | C1 | both-way IV | 2018-2025 | 0.377 | 1.667 | 0.629 | 434.0 | 6.0 |
| Barcelona barris: INCASOL bond-deposit contract rents (new l | 4 neighbourhood | barris citywide, year effects only | C1 | both-way IV | 2015-2025 | 0.417 | 1.901 | 0.792 | 542.0 | 6.0 |
| Barcelona barris: INCASOL bond-deposit contract rents (new l | 4 neighbourhood | barris within district x year | C1 | both-way IV | 2015-2025 | 0.397 | 1.661 | 0.659 | 541.0 | 6.0 |
| Barcelona barris: INCASOL bond-deposit contract rents (new l | 4 neighbourhood | barris within district x year | C1 | both-way IV | 2017-2019 | 0.392 | 1.586 | 0.622 | 162.0 | 6.0 |
| Catalonia INCASOL deposit register (new-lease rents per cont | 5 city | Catalan municipalities within province x year | C1 | split-half | 2019-2024 | 0.706 | 1.199 | 0.846 | 282.0 | 6.0 |
| Catalonia INCASOL deposit register (new-lease rents per cont | 5 city | Catalan municipalities x year (Catalonia-wide) | C1 | split-half | 2020-2022 | 0.706 | 1.24 | 0.876 | 146.0 | 6.0 |
| Catalonia INCASOL deposit register (new-lease rents per cont | 5 city | Catalan municipalities x year (Catalonia-wide) | C1 | split-half | 2024-2024 | 0.732 | 1.22 | 0.893 | 49.0 | 6.0 |
| Catalonia INCASOL deposit register (new-lease rents per cont | 5 city | Catalan municipalities x year (Catalonia-wide) | C1 | split-half | 2023-2023 | 0.694 | 1.327 | 0.922 | 49.0 | 6.0 |
| SERPAVI tax-declared contract rents (MIVAU) and MIVAU apprai | 5 city | municipalities within province x year | C1 | split-half | 2011-2024 | 0.703 | 1.151 | 0.809 | 3436.0 | 6.0 |
| Barcelona barris: INCASOL bond-deposit contract rents (new l | 4 neighbourhood | barris within district | C1 | split-half | 2025 | 0.414 | 1.524 | 0.63 | 64.0 | 6.0 |

Reading: the sanity rows are OLS on raw published levels without trims or instruments; the ledger rows use percentile trims, other-wave or split-half IV and Bayesian bootstrap, so only orders of magnitude are comparable. See the agent's summary for the side-by-side reading.

## Problems
- No transaction prices at fine geography outside the 17 INE cities and Barcelona: the municipality ladder pairs IRPF stock rents with bank appraisals (concepts differ on both sides).
- MIVAU names are matched to INE codes by normalised name within province (re-implementation of es_muni_v2.py); unmatched names listed above are dropped.
- SERPAVI section halves at municipality level use the mean of ln section medians, a different statistic from the published municipal median in value_nominal.
- INCASOL municipal rents are per contract (no floor area), so pairing with per-m2 appraisals mixes C0 and C1.
- INE 69337 district labels: Vitoria-Gasteiz districts (13 labels) and a few others are not in std/geo (no 2011 household population there); rows kept, band codes null (`x_district_in_std_geo`). Barcelona INE districts are barri units (some combine barris); no barri code is attached to them.
- flag_rent_cap is a Catalonia-wide period flag; the municipality lists of the Llei 11/2020 and Ley 12/2023 areas are not on disk.
- Registered Barcelona sales exist only for 2025 and Jan-Jun 2026 (2026Q2 row is cumulative Jan-Jun, period_kind ytd_to_quarter).
- value_real is null: no std/cpi/ESP.csv.

## Open decisions
- Which price concept anchors the Spanish municipality ladder (appraisals only exist there); whether appraisal rows enter main summary rows or a separate valuation-price row.
- Whether time halves (MIVAU quarters, INCASOL half-years) count as split-half instruments under SPEC 3.4 ('random split halves of the underlying records, by object'); they are not random object halves.
- Whether SERPAVI single-family rents (house segment) pair with all-dwelling appraisals or are kept out of main rows.

## SPEC 11 conformance (rebuild 2026-11-14)
What changed (adapter 1.1):
- New fields on every row: x_main, x_row_role, period_block ('all': no publisher break), flag_mixed_segment, x_pair_segment, flag_exclude_summary (False), tlag_A/tlag_B/tlag_method/tlag_n_A/tlag_n_B, x_lag_quarters (null: annual and quarterly windows do not overlap).
- 11.2: time halves (MIVAU quarters 1+3 vs 2+4; INCASOL and Barcelona half-years; registradors 2025 half-years) moved from half_* to tlag_*. half_A/half_B now hold only the SERPAVI random census-section halves (37,910 rows); tlag rows 16,342.
- 11.3: MIVAU appraisal rows are x_row_role 'valuation', x_main False. Main price = transactions (ine69337_notarial, registradors_bcn); price_concepts_main = ['transaction'].
- 11.4: SERPAVI single-family (house) rents are main only where a house transaction price per m2 of the same city and year exists (INE 69337 city rows); elsewhere 'mixed_segment' with x_pair_segment 'all'. INE 69337 notarial flat and house prices at district level and registradors used/new prices are 'mixed_segment' (the rents there are all-dwelling). SERPAVI flat rents stay main; their appraisal pairing (MIVAU 'all') is also cross-type, but appraisal rows are never main.
- 11.7: per-dwelling twins of SERPAVI and INE 69337 are 'per_dwelling_alt'. INCASOL municipal rents (per contract only; their only price partner is per-m2 appraisals) are 'other', x_main False. INE 69337 IRPF median rents are 'other' (statistic twin; the notarial price is a mean).
- Quarterly rows are 'quarterly_alt'; registradors Jan-Jun 2026 is 'incomplete_period'. Annual rows are main. Catalan rows keep flag_rent_cap.

### Rows by x_row_role x side x source
| x_row_role | side | source | rows |
|---|---|---|---|
| incomplete_period | price | registradors_bcn | 181 |
| main | price | ine69337_notarial | 7390 |
| main | price | registradors_bcn | 71 |
| main | rent | incasol_bcn | 866 |
| main | rent | ine69337_irpf | 4185 |
| main | rent | serpavi | 347283 |
| mixed_segment | price | ine69337_notarial | 8457 |
| mixed_segment | price | registradors_bcn | 121 |
| mixed_segment | rent | serpavi | 125250 |
| other | rent | incasol | 9665 |
| other | rent | ine69337_irpf | 4185 |
| per_dwelling_alt | price | ine69337_notarial | 15847 |
| per_dwelling_alt | rent | ine69337_irpf | 8370 |
| per_dwelling_alt | rent | serpavi | 472540 |
| quarterly_alt | price | registradors_bcn | 677 |
| quarterly_alt | rent | incasol | 9826 |
| quarterly_alt | rent | incasol_bcn | 3404 |
| valuation | price | mivau | 64293 |

### x_main rows by level and source
| level | source | side | concept | rows | area_periods | areas | periods |
|---|---|---|---|---|---|---|---|
| autonomous_community | serpavi | rent | contract_stock | 243 | 243 | 19 | 2011-2024 |
| barcelona_barri | incasol_bcn | rent | contract_new | 866 | 866 | 73 | 2014-2025 |
| barcelona_barri | registradors_bcn | price | transaction | 71 | 71 | 71 | 2025-2025 |
| census_section | serpavi | rent | contract_stock | 317433 | 317433 | 26356 | 2011-2024 |
| ine_subcity_district | ine69337_irpf | rent | contract_stock | 3975 | 3975 | 498 | 2017-2024 |
| ine_subcity_district | ine69337_notarial | price | transaction | 6580 | 6580 | 524 | 2011-2025 |
| municipality | ine69337_irpf | rent | contract_stock | 210 | 210 | 15 | 2011-2024 |
| municipality | ine69337_notarial | price | transaction | 810 | 272 | 17 | 2010-2025 |
| municipality | serpavi | rent | contract_stock | 28926 | 28716 | 2616 | 2011-2024 |
| province | serpavi | rent | contract_stock | 681 | 681 | 52 | 2011-2024 |

### x_main cells with both sides (same area, period, segment, unit)
| area_level | source_r | source_p | segment | cells | areas | periods |
|---|---|---|---|---|---|---|
| barcelona_barri | incasol_bcn | registradors_bcn | all | 71 | 71 | 2025-2025 |
| ine_subcity_district | ine69337_irpf | ine69337_notarial | all | 3971 | 497 | 2017-2024 |
| municipality | ine69337_irpf | ine69337_notarial | all | 210 | 15 | 2011-2024 |
| municipality | serpavi | ine69337_notarial | flat | 212 | 17 | 2011-2024 |
| municipality | serpavi | ine69337_notarial | house | 210 | 17 | 2011-2024 |

SERPAVI main rows at census sections, non-city municipalities, provinces and CCAA have no main price partner (no transaction prices there); they remain eligible rent rows.

### Sanity slopes on x_main rows only (descriptive OLS, weights 1; not results)
| pair | comparison | beta_f_ols | beta_r_ols | product | N | n_areas | n_cells | periods |
|---|---|---|---|---|---|---|---|---|
| incasol_bcn x registradors_bcn, barcelona_barri, segments all | within city x segment x period | 0.483 | 1.53 | 0.74 | 71 | 71 | 1 | 2025-2025 |
| incasol_bcn x registradors_bcn, barcelona_barri, segments all | segment x period effects only | 0.483 | 1.53 | 0.74 | 71 | 71 | 1 | 2025-2025 |
| ine69337_irpf x ine69337_notarial, ine_subcity_district, segments all | within city x segment x period | 0.417 | 1.78 | 0.743 | 3971 | 497 | 120 | 2017-2024 |
| ine69337_irpf x ine69337_notarial, ine_subcity_district, segments all | segment x period effects only | 0.624 | 1.359 | 0.848 | 3971 | 497 | 8 | 2017-2024 |
| ine69337_irpf x ine69337_notarial, municipality, segments all | segment x period effects (17 cities) | 0.73 | 1.14 | 0.832 | 210 | 15 | 14 | 2011-2024 |
| serpavi x ine69337_notarial, municipality, segments flat/house | segment x period effects (17 cities) | 0.705 | 1.089 | 0.768 | 422 | 17 | 28 | 2011-2024 |

Compare: ledger INE districts within city x year, IV other wave 0.425 / 1.805 / 0.767 (N 2,890); Barcelona barris split-half 2025 0.414 / 1.524 / 0.63 (N 64). The ledger's SERPAVI x MIVAU rows (0.70 / 1.15 / 0.81) are valuation rows under SPEC 11.3.
