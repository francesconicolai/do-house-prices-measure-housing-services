# Data Manifest and Verification Benchmarks

**Paper:** *Do House Prices and Rents Measure the Same Housing Services?*  
**Authors:** Francesco Nicolai and Simona Risteska

Generated from the reference data store (`HPM_BUILT`, `HPM_STD`, `HPM_CTBANDS`). After building the datasets with `python run_build.py`, run `python verify_build.py` to check that local row counts, file sizes, and key variable distributions match these benchmarks.

---

## 1. Raw England and Wales Core Inputs

| Input dataset | Exact Release / Vintage | Files | Rows | Size |
|---|---|---:|---:|---:|
| Zoopla Property Listings | UBDC/CDRC safeguarded `uk-listings-2013to2021` ("New Specification", spec dated 2022-12-13, terms 2023-03-06; first marketed 2013 to May 2021) | 139 CSVs | 9,696,022 | 40.02 GB |
| HM Land Registry Price Paid Data | `pp-complete.csv`, July 2026 vintage (deeds 1995-01-01 to 2026-05-29) | 1 | 31,346,259 | 1.58 GB (Parquet) |
| UBDC PPD-to-UPRN Lookup | 2024 release (1995 to January 2022; 0 ambiguous UPRNs) | 1 | 25,921,909 | 498.0 MB |
| Domestic EPCs & Recommendations | GOV.UK bulk download (2008 to 2026) | bulk ZIPs | 23,636,414 | -- |
| Council Tax Bands (E&W) | 318 billing authorities (`combined_council_tax_bands.parquet`, 10.63M conflict-free UPRNs) | 1 | 22,789,509 | 1,159.8 MB |

---

## 2. Core Built England and Wales Parquet Files (`HPM_BUILT`)

| File | Producer | Rows | Size (MB) | Role |
|---|---|---:|---:|---|
| `base.parquet` | `gb_build/01_build_base.py` | 8,726,699 | 379.8 | Linked Zoopla listings + EPC + ONSPD |
| `epc_tenure.parquet` | `gb_build/01b_epc_tenure.py` | 23,274,749 | 128.6 | EPC tenure history by UPRN |
| `q1_same_lr.parquet` | `gb_build/03_pairs.py` | 175,282 | 12.5 | 365-day same-dwelling letting-sale pairs |
| `q1_pairs_365_ext.parquet` | `gb_build/04_extended_instruments.py` | 175,282 | 13.8 | Main estimation sample with 1995-2026 instruments |
| `q1_pairs_730_ext.parquet` | `gb_build/05_full_sample.py` | 279,973 | 21.4 | 730-day robustness & within-home pairs |
| `r_full_A.parquet` | `gb_build/05_full_sample.py` | 1,223,951 | 29.2 | Full-sample two-sale rental stock |
| `ms_stock.parquet` | `gb_build/06_measurement_stock.py` | 10,784,399 | 147.3 | 2012-2019 owner-occupied EPC stock |
| `ms_rents.parquet` | `gb_build/06_measurement_stock.py` | 982,826 | 11.1 | Rental frame for measurement translation |
| `ms_sales.parquet` | `gb_build/06_measurement_stock.py` | 12,151,247 | 86.4 | Sales frame for measurement translation |
| `rent_text_flags.parquet` | `gb_build/12_rent_text_flags.py` | 1,571,814 | 6.1 | Standard-let, student, sharer, bills flags |
| `leases.parquet` | HMLR Registered Leases (Oct 2026) | 5,713,592 | 103.7 | Lease-term IV and segmentation checks |
| `epc_condition.parquet` | EPC condition parser | 5,593,432 | 78.7 | EPC element condition ratings |
| `epc_rec_costs.parquet` | EPC recommendations parser | 23,636,414 | 567.1 | Indicative repair/improvement costs |
| `listing_condition.parquet` | Zoopla text parser | 5,385,029 | 18.6 | Listing-text condition flags |
| `plot_inspire_extra.parquet` | HMLR INSPIRE (35 LAs) | 655,739 | 6.4 | Cadastral plot area by UPRN |
| `gbladder_pairs365_raw.parquet` | `gb_build/13_gbladder_pairs.py` | 178,860 | 14.6 | Untrimmed 365-day pairs for trim checks |
| `acs_bea_owner_units.parquet` | US ACS PUMS 2020-24 builder | 4,302,529 | 172.5 | US owner stock for BEA rule (Table 12) |
| `diamond_supply_panel.parquet` | US decennial/ACS 1980-2023 builder | 759 | 0.1 | MSA supply-elasticity panel (Table 15) |

---

## 3. Key Variable Benchmarks (`q1_pairs_365_ext.parquet`)

| Variable | Description | Non-missing N | Mean | SD | Median |
|---|---|---:|---:|---:|---:|
| `lr` | Log annual asking rent (GBP) | 175,282 | 9.22490 | 0.49745 | 9.10454 |
| `lp` | Log paired sale price (GBP) | 175,282 | 12.06392 | 0.68369 | 12.01370 |
| `lprev_x` | Log previous sale price (>365d before) | 118,213 | 11.73086 | 0.66893 | 11.75194 |
| `lnext_x` | Log next sale price (>365d after) | 48,205 | 12.30508 | 0.65554 | 12.27839 |
| `fa` | EPC floor area (sq m) | 175,282 | 81.09766 | 33.29620 | 76.00000 |
| `sap` | EPC SAP energy score | 175,282 | 63.21093 | 11.81691 | 65.00000 |
| `bedrooms` | Listing bedroom count | 175,282 | 2.60378 | 1.27631 | 3.00000 |

---

## 4. Standardized Global Parquet Files (`HPM_STD`, 55 Files, 73,986,739 Rows)

| File | Rows | Size (MB) | File | Rows | Size (MB) |
|---|---:|---:|---|---:|---:|
| `ae_dubai.parquet` | 5,903,235 | 192.0 | `italy_shiw.parquet` | 237,516 | 7.3 |
| `anz_area_nsw.parquet` | 3,378,058 | 92.5 | `korea_seoul.parquet` | 9,414,946 | 345.7 |
| `anz_area_nz.parquet` | 1,340,854 | 28.9 | `latam_listings.parquet` | 16,321 | 0.9 |
| `anz_area_sa.parquet` | 158,913 | 3.0 | `lu_observatoire.parquet` | 3,258 | 0.1 |
| `anz_area_vic.parquet` | 48,828 | 0.8 | `mexico_envi_enfih.parquet` | 93,488 | 2.8 |
| `at_statistik.parquet` | 6,191 | 0.2 | `national_us_metro.parquet` | 14,581 | 0.4 |
| `bg_sofiaplan.parquet` | 13,190 | 0.4 | `no_ssb.parquet` | 26,649 | 0.7 |
| `bulgaria_ihs.parquet` | 9,138 | 0.2 | `palestine_pecs.parquet` | 7,068 | 0.1 |
| `ca_cma_statcan_crea.parquet` | 27,551 | 0.5 | `pt_ine.parquet` | 55,598 | 1.4 |
| `chile_efh.parquet` | 46,281 | 1.5 | `sg_hdb.parquet` | 1,206,445 | 21.3 |
| `es_bde_eff.parquet` | 33,602 | 1.2 | `sg_ura.parquet` | 583,269 | 12.4 |
| `fi_statfin.parquet` | 97,774 | 1.6 | `slovenia_gurs_etn.parquet` | 422,492 | 12.5 |
| `fr_carte_loyers.parquet` | 1,312,336 | 55.7 | `south_africa_nids.parquet` | 53,782 | 2.0 |
| `gambia_ihs.parquet` | 19,058 | 0.2 | `spain_area.parquet` | 1,082,611 | 36.0 |
| `gb_ehs.parquet` | 33,389 | 1.3 | `taiwan.parquet` | 2,521,108 | 100.8 |
| `gb_mvs2024.parquet` | 19,907 | 0.8 | `tajikistan_tlss.parquet` | 1,690 | 0.0 |
| `gb_was.parquet` | 7,179 | 0.3 | `us_acs_puma.parquet` | 5,843,145 | 136.6 |
| `gb_zoopla_lr.parquet` | 28,607,516 | 1,542.9 | `us_ahs.parquet` | 927,042 | 31.9 |
| `georgia_ihs.parquet` | 24,954 | 0.4 | `us_ce.parquet` | 529,554 | 17.1 |
| `germany_rwi_redx.parquet` | 870,784 | 24.8 | `us_nyc_firstmover.parquet` | 1,257,069 | 34.4 |
| `global_grid_liotta.parquet` | 237,670 | 19.2 | `us_psid.parquet` | 35,646 | 0.6 |
| `hist_paris_amsterdam.parquet` | 100,906 | 2.3 | `us_rhfs2024.parquet` | 6,278 | 0.3 |
| `hk_rvd.parquet` | 9,923 | 0.2 | `us_safmr_uad_zip.parquet` | 2,948,363 | 52.2 |
| `iceland_hms.parquet` | 257,928 | 6.7 | `us_scf_hist.parquet` | 77,099 | 1.6 |
| `ie_rtb_ppr.parquet` | 137,291 | 6.4 | `us_sec_absee.parquet` | 4,954 | 0.2 |
| `indonesia_ifls.parquet` | 77,114 | 1.8 | `us_sf_rentboard.parquet` | 247,632 | 14.9 |
| `israel_cbs.parquet` | 8,406 | 0.3 | `us_zillow_metro.parquet` | 3,571,848 | 92.6 |
| `uy_efhu.parquet` | 9,311 | 0.3 | | | |
