# Build Layer (Python): Data Acquisition, Linking, and Panel Construction

**Paper:** *Do House Prices and Rents Measure the Same Housing Services?*  
**Authors:** Francesco Nicolai (BI Norwegian Business School) and Simona Risteska (Warwick Business School)

This folder documents how to obtain every raw dataset used in the paper (exact release versions, study numbers, download URLs, and licence conditions), explains how dwellings are linked across sources, and constructs the analysis Parquet files consumed by the R replication layer (`../code/run_all.R`).

---

## 1. Environment Variables and Directory Layout

Set these environment variables before running any build or verification script (no local paths or credentials are hardcoded):

| Variable | Default | Purpose |
|---|---|---|
| `HPM_RAW` | `D:/Housing Data` | Root folder containing downloaded raw datasets |
| `HPM_ZOOPLA_RAW` | `Dropbox/Work/Datasets/Zoopla/Dataset` | Raw Zoopla 139 CSV chunks (safeguarded) |
| `HPM_LINK` | `D:/Housing Analysis/LISTING_TRANSACTION_MECHANISMS_20261031` | Frozen listing-to-UPRN linkage directory |
| `HPM_BUILT` | `D:/Housing Analysis/HOUSING_YIELDS_20261104/data` | Output folder for built England and Wales Parquet files |
| `HPM_STD` | `D:/Housing Analysis/STD_20261114/records` | Output folder for the 62 standardized global Parquet files |
| `HPM_CTBANDS` | `../council-tax-bands-ew/combined_council_tax_bands.parquet` | Property-level England and Wales Council Tax bands Parquet |

Python requirements (Python >= 3.11): `pip install -r ../requirements.txt` (`duckdb`, `numpy`, `pandas`, `pyarrow`, `pyfixest`, `scipy`, `statsmodels`, `openpyxl`, `pyyaml`).

---

## 2. How to Obtain the England and Wales Core Data

### 2.1 Zoopla Property Listings (Exact Version Used)

- **Provider and release:** Urban Big Data Centre (UBDC), University of Glasgow / Consumer Data Research Centre (CDRC), safeguarded release **`uk-listings-2013to2021`** ("Zoopla Property Listings", Generation 1).
- **Specification and terms:** UBDC "New Specification" end-user extract documented in `Zoopla_New_Specification_All_2018-2021_End_User_13122022.xlsx` (dated 13 December 2022) under the Zoopla End-User Terms dated 6 March 2023. This is distinct from the later Zoopla Generation 2 release (`researchdata.gla.ac.uk/1914/`).
- **Exact raw footprint:** **139 CSV chunks** (`_1.csv` through `_139.csv`, 40.02 GB uncompressed, 40,018,892,010 bytes) containing **9,696,022 listing records** across England, Wales, and Scotland (42 native fields retained; no native UPRN column). Listings are first marketed from **2013 through May 2021**, with historical price-change quote dates back to 2008.
- **How to apply:** Apply for safeguarded academic access through the CDRC portal (https://data.cdrc.ac.uk) or UBDC (https://www.ubdc.ac.uk) requesting the `uk-listings-2013to2021` Zoopla Property Listings dataset. Unit records cannot be redistributed; only aggregate outputs may be published, and outputs must acknowledge CDRC/UBDC and Zoopla.
- **Where to place:** Place the 139 CSV files in `HPM_ZOOPLA_RAW`.

### 2.2 HM Land Registry Price Paid Data (PPD)

- **Version used:** Full historical single file `pp-complete.csv`, **July 2026 vintage**, covering **31,346,259 registered deeds** from **1995-01-01 to 2026-05-29**.
- **Licence:** Open Government Licence v3.0 (address data carry OS and Royal Mail conditions).
- **How to obtain:** Free direct download from https://www.gov.uk/government/statistical-data-sets/price-paid-data-downloads (`pp-complete.csv`).
- **Where to place:** `HPM_RAW/gb_ppd_publication_vintages/`.

### 2.3 Domestic Energy Performance Certificates (EPCs) and Recommendations

- **Version used:** Bulk domestic EPC register for England and Wales (**2008 to 2026**, **23,274,749** certificates in `epc_tenure.parquet` and **23,636,414** recommendation-cost records in `epc_rec_costs.parquet`).
- **Licence:** Open Government Licence v3.0; free registration via GOV.UK One Login required (addresses not to be republished).
- **How to obtain:** Sign in at https://get-energy-performance-data.communities.gov.uk/ and download the domestic certificates and recommendations bulk ZIPs.
- **Where to place:** `HPM_RAW/gb_epc_recommendations/` and `HPM_RAW/gb_ubdc_uprn_lookups/derived/`.

### 2.4 UBDC UPRN Lookups and ONS Postcode Directory

- **UBDC PPD-to-UPRN Lookup (2024 release):** Links Land Registry `transactionid` to dwelling `uprn` from 1995 through January 2022 (**25,921,909** direct UPRN rows, 0 ambiguous). Free registration at https://www.ubdc.ac.uk ("Price Paid Data to UPRN Lookup", OGL v3 with UBDC/ESRC attribution).
- **UBDC EPC-to-UPRN Lookup (2023 release):** Links EPC `lmk_key` to `uprn`. Free registration at https://www.ubdc.ac.uk ("Energy Performance Certificate / UPRN Lookup Data").
- **ONS Postcode Directory (ONSPD, November 2023 vintage):** Maps postcodes to postcode sector, Local Authority District (`LAD23`), MSOA, and LSOA (2021). Open download (OGL v3) from https://geoportal.statistics.gov.uk.
- **Where to place:** `HPM_RAW/gb_ubdc_uprn_lookups/` and `HPM_RAW/gb_cdrc_household_churn/derived/housing_postcode_geography.parquet`.

### 2.5 England and Wales Auxiliary Sources (Validation, Mechanisms, and Consequences)

| Dataset | Exact Version / Study Number | Access & Licence | How to Obtain | Raw Folder (`HPM_RAW/...`) |
|---|---|---|---|---|
| English Housing Survey (EHS) & EHCS | EHCS 1996-2007 (`SN 6101-6106`, `6449`); EHS stock (`SN 6612`, `6804`, `9314`, `9441`); EHS household (`SN 7801`, `8009`, `8669`, `9315`, `9442`); MVS 2024 (`SN 9593`) | **Registration** (UKDS End User Licence; no redistribution, aggregates only) | Register at https://ukdataservice.ac.uk and download each study number | `uk_ukds/raw/SN<number>/` |
| Wealth and Assets Survey (WAS) | Waves 1-5 & Rounds 5-8 (`SN 7215`) | **Registration** (UKDS EUL) | https://ukdataservice.ac.uk (`SN 7215`) | `uk_ukds/raw/was/7215_was_w1-5_r5-8/` |
| Understanding Society & BHPS | UKHLS waves a-o & BHPS ba-br (`SN 6614`) | **Registration** (UKDS EUL) | https://ukdataservice.ac.uk (`SN 6614`) | `uk_ukds/raw/SN6614/` |
| Private Landlord Surveys & Time Use | EPLS 2024 (`SN 9435`), PLS 2010 (`SN 7114`), UKTUS 2014-15 (`SN 8128`) | **Registration** (UKDS EUL) | https://ukdataservice.ac.uk (`SN 9435`, `7114`, `8128`) | `uk_ukds/raw/SN<number>/` |
| Council Tax Bands (England & Wales) | Combined collection across all 318 billing authorities (22.30M rows, 21.62M banded, 10.63M conflict-free UPRNs) + VOA CTSOP 1.1 (2019) | Open (CTSOP 1.1); FOI disclosures & public lookups (aggregate estimates only, no unit-record redistribution) | CTSOP 1.1: https://www.gov.uk/government/collections/valuation-office-agency-council-tax-statistics | `HPM_CTBANDS` and `uk_extra/raw/voa_ctsop/` |
| HMLR Registered Leases | October 2026 full dataset (`leases.parquet`, 5,713,592 rows) | **Registration** (HMLR Direct Use; academic aggregate estimates only, no unit-record redistribution) | https://use-land-property-data.service.gov.uk/ | Built to `HPM_BUILT/leases.parquet` |
| HMLR CCOD & OCOD | Quarterly vintages 2014-17, change files 2017-26, full 2021-01 & 2026-07, monthly OCOD 2017-11 to 2026-11 | **Registration** (HMLR Use Land and Property Data; no unit records published) | https://use-land-property-data.service.gov.uk/ | `gb_ccod/`, `gb_ocod/` |
| Verisk UKBuildings | Edition 19 (data version October 2025, 31 BNG tiles covering E&W except GB11, 18.5M UPRNs) | **Licence** (EDINA Digimap educational; no sharing, destroy when access ends) | Order GeoPackage tiles via EDINA Digimap | `gb_digimap/raw/verisk/` |
| Public Lease Extensions (BHM) | `experiments_public.csv` from Baecker-Peral, Hazell, and Mian (AER 2026) | Open | Public AER replication archive | `gb_lease_extensions/` |
| First-tier Tribunal (Property Chamber) Rents | 6,754 rent determinations linked to addresses | Open (OGL v3) | https://www.gov.uk/residential-property-tribunal-decisions | `uk_extra/raw/tribunal_rents/` |
| Census 2021, INSPIRE, ASHE, UK HPI, FRED | Census Table 11b (Nomis), INSPIRE 35 LAs, ASHE wages, UK HPI, FRED (`IRLTLT01GBM156N`, `SPASTT01GBM661N`, `GBRPFCEQDSNAQ`) | Open (OGL v3 / FRED) | ONS Nomis, HMLR, FRED | `uk_extra/raw/`, `gb_ukhpi_realtime_vintages/` |

---

## 3. Global Standardized Corpus (62 Datasets Across Tiers 1-3; 52 Headline)

All 62 international datasets (52 datasets across 64 countries in the paper's headline global corpus plus 10 non-headline/excluded datasets retained for transparency) are ingested by the adapters in `build/std/adapters/<slug>.py` into a common Parquet schema (`HPM_STD/<slug>.parquet`) and estimated by `build/std/engine.py` under the protocol in `build/std/SPEC.md`.

See `../DATA.md` (including Section 2.4 on the 10 excluded datasets) for the complete table of download URLs, licences, and raw folders for all 12 Tier 1 unit/block registers (9 headline), 25 Tier 2 household surveys (all 25 headline), and 25 Tier 3 area aggregates (18 headline). Key exclusions and publication conditions to note:
- **Iceland (`iceland_hms`):** Excluded from the headline corpus because HMS lease registrations are heavily selected toward housing-benefit eligibility (yielding anomalous non-market estimates) and ancillary LMI small-area boundary terms remain unconfirmed.
- **Slovenia (`slovenia_gurs_etn`):** Excluded from the headline corpus due to documented under-reporting of registered private rents, sparse repeat-sale matches, and weak municipality-by-quarter instruments.
- **US CMBS Multifamily (`us_sec_absee`):** Commercial institutional apartment buildings; excluded from the residential headline corpus and used directly in Section 6.4 (Table 9 and Appendix Table C.5).
- **Canada (`ca_cma_statcan_crea`):** CREA requires prior written consent before publishing results derived from the MLS Home Price Index; excluded from all published exhibits.
- **Bulgaria SofiaPlan (`bg_sofiaplan`):** Excluded pending licence confirmation and concept documentation; Bulgaria is represented at the dwelling level by `bulgaria_ihs` in Tier 2.
- **Registration-gated international sources:** US PSID (`us_psid`), Singapore URA API (`sg_ura`), Spain EFF (`es_bde_eff`), Chile EFH (`chile_efh`), Indonesia IFLS (`indonesia_ifls`), South Africa NIDS (`south_africa_nids`), India MoSPI NSS 76/77, and World Bank Microdata surveys (`bulgaria_ihs`, `gambia_ihs`, `palestine_pecs`, `tajikistan_tlss`) require free user registration and forbid redistribution of unit records.
- **Browser-only open downloads:** US BLS Consumer Expenditure PUMD (`us_ce`), Victoria DFFH (`anz_area_vic`), and HUD FMR/SAFMR history block automated scripts and must be downloaded in a browser.

---

## 4. Running the Build and Verifying Outputs

Run all commands from `replication_package/build/`:

```bash
python run_build.py --dry-run          # preview all build steps
python run_build.py --stage=gb         # build England & Wales + auxiliary Parquets (HPM_BUILT, 20 scripts)
python run_build.py --stage=std        # run standardized engine across all 62 datasets (HPM_STD)
python run_build.py --stage=upstream   # regenerate all 23 upstream intermediate CSVs (out/upstream/)
python run_build.py --stage=all        # run all build stages end-to-end
python verify_build.py                 # verify local Parquets against DATA_MANIFEST.md
```

### England and Wales Build Steps (`gb_build/`)

| Step | Script | Output (in `HPM_BUILT`) | Description |
|---|---|---|---|
| 1 | `gb_build/01_build_base.py` | `base.parquet` | Combines frozen Zoopla linkage, EPC attributes, and ONSPD geography (8,726,699 rows) |
| 2 | `gb_build/01b_epc_tenure.py` | `epc_tenure.parquet` | Extracts EPC tenure history by UPRN (23,274,749 rows) |
| 3 | `gb_build/02_build_sales.py` | `sales.parquet` | Cleans Category A Land Registry deeds and attaches UPRNs |
| 4 | `gb_build/03_pairs.py` | `q1_same_lr.parquet` | Builds 365-day same-dwelling letting-sale pairs with 1/99 yield trim (175,282 pairs) |
| 5 | `gb_build/04_extended_instruments.py` | `q1_pairs_365_ext.parquet` | Attaches previous-sale (`lprev_x`) and next-sale (`lnext_x`) instruments from 1995-2026 PPD |
| 6 | `gb_build/05_full_sample.py` | `q1_pairs_730_ext.parquet`, `r_full_A.parquet` | Builds 730-day pairs (279,973) and full-sample two-sale rental stock (1,223,951) |
| 7 | `gb_build/06_measurement_stock.py` | `ms_stock.parquet`, `ms_rents.parquet`, `ms_sales.parquet` | Builds 2012-2019 owner-occupied EPC stock (10,784,399) and valuation frames |
| 8 | `gb_build/07_check_built.py` | (verification) | Checks row counts and key invariants on built GB files |
| 9 | `gb_build/08_ahs_long.py` | AHS longitudinal panel | Harmonizes US AHS 1985-2023 PUFs |
| 10 | `gb_build/09_ahs_pairs.py` | AHS tenure-switcher pairs | Builds same-unit US rent-value pairs |
| 11 | `gb_build/12_rent_text_flags.py` | `rent_text_flags.parquet` | Parses standard-let, student, sharer, bills, and furnishing flags (1,571,814 rows) |
| 12 | `gb_build/13_gbladder_pairs.py` | `gbladder_pairs365_raw.parquet` | Builds untrimmed 365-day pairs for trim checks (178,860 rows) |
| 13 | `gb_build/14_build_leases.py` | `leases.parquet` | Parses HMLR Registered Leases (5,713,592 rows) |
| 14 | `gb_build/15_build_condition_epc.py` | `epc_condition.parquet` | Extracts EPC element condition ratings (5,593,432 rows) |
| 15 | `gb_build/16_build_epc_costs.py` | `epc_rec_costs.parquet` | Parses EPC indicative repair/improvement costs (23,636,414 rows) |
| 16 | `gb_build/17_build_condition_text.py` | `listing_condition.parquet` | Extracts Zoopla listing-text condition flags (5,385,029 rows) |
| 17 | `gb_build/18_build_verisk.py` | Verisk UKBuildings Parquet | Processes 31 BNG GeoPackage tiles of Verisk UKBuildings Ed. 19 |
| 18 | `gb_build/19_build_plot_inspire.py` | `plot_inspire_extra.parquet` | Builds HMLR INSPIRE cadastral plot areas for 35 LAs (655,739 rows) |
| 19 | `gb_build/20_build_acs_bea_owner_units.py` | `acs_bea_owner_units.parquet` | Builds 2020-24 US ACS owner stock for Section 7.1 BEA scaling (4,302,529 rows) |
| 20 | `gb_build/21_build_diamond_supply_panel.py` | `diamond_supply_panel.parquet` | Builds 1980-2023 US MSA supply-elasticity panel for Section 7.4 (759 rows) |

### Upstream Intermediate Producers (`upstream/`, 23 Scripts)

Running `python run_build.py --stage=upstream` regenerates every intermediate CSV stored in `out/upstream/` from raw/built inputs: UK IV diagnostics, two-way reverse elasticities and persistent covariance, within-home IV, UK/Ireland/Portugal/San Francisco/US AHS spatial and reverse ladders, UK selection/EHCS/Help-to-Buy/company-landlord checks, historical Amsterdam 1900-1979 IV, US AHS same-household switches, and US 1980-2000 decennial MSA area panels.

See [LINKING.md](LINKING.md) for the exact dwelling-linkage rules and [DATA_MANIFEST.md](DATA_MANIFEST.md) for benchmark row counts and summary statistics.
