# Data Acquisition and Documentation Guide

**Paper:** *Do House Prices Measure Housing Services?*  
**Authors:** Francesco Nicolai (BI Norwegian Business School) and Simona Risteska (Warwick Business School)

This document lists every dataset used in the paper, explains how to obtain public files, and specifies the registration-gated or licensed sources whose unit records cannot be redistributed. Place raw files under `HPM_RAW` (default `D:/Housing Data`) and built Parquet files under `HPM_BUILT` and `HPM_STD` as configured in `code/00_config.R` and `code/00_config.py`.

Access categories:

- **Open**: free public download, no account required.
- **Registration**: free user account or click-through terms; microdata may not be redistributed.
- **Licence**: signed safeguarded or educational licence; only aggregate outputs may be published.

---

## 1. England and Wales Core and Auxiliary Sources

### Core Linked Dwelling Sample (Section 3.1 and Appendix Table A.1, Panel A)

| Dataset | Access | How to Obtain / Source | Raw Folder (under `HPM_RAW`) |
|---|---|---|---|
| Zoopla Property Listings (2009-2021Q2, 9.70M rows) | **Licence** (CDRC/UBDC safeguarded) | Apply via https://data.cdrc.ac.uk for release `uk-listings-2013to2021`. Cannot be redistributed. | `Zoopla/Dataset` (139 chunk CSVs) |
| HM Land Registry Price Paid Data (1995-2026) | Open (OGL v3) | Download `pp-complete.csv` from https://www.gov.uk/government/statistical-data-sets/price-paid-data-downloads. | `gb_ppd_publication_vintages` |
| Domestic EPCs (2008-2026, 23.6M certificates) | **Registration** (GOV.UK One Login, OGL v3) | Bulk download from https://get-energy-performance-data.communities.gov.uk/. | `gb_epc_recommendations`, `gb_ubdc_uprn_lookups/derived` |
| UBDC PPD-UPRN and EPC-UPRN Lookups | **Registration** (UBDC, OGL v3) | Download from https://www.ubdc.ac.uk ("Price Paid Data to UPRN Lookup" 2024; "EPC / UPRN Lookup" 2023). | `gb_ubdc_uprn_lookups` |
| ONS Postcode Directory (Nov 2023) | Open (OGL v3) | Download ONSPD from https://geoportal.statistics.gov.uk. | `gb_cdrc_household_churn/derived/housing_postcode_geography.parquet` |

### Auxiliary UK Validation, Mechanism, and Consequences Sources (Appendix Table A.1, Panel B)

| Dataset | Access | How to Obtain / Source | Role |
|---|---|---|---|
| EHCS (1996-2007), EHS (2007-24), MVS 2024 | **Registration** (UKDS EUL) | https://ukdataservice.ac.uk (SN 6101-6106, 6449, 6612, 6804, 7801, 9441, 9442, 9593). | Paid rents on surveyor values; owner income shares |
| Wealth and Assets Survey (Rounds 5-8) | **Registration** (UKDS EUL, SN 7215) | https://ukdataservice.ac.uk (SN 7215). | Actual Council Tax bills, owner wealth, buyer finance, housing returns |
| BHPS and Understanding Society | **Registration** (UKDS EUL, SN 6614) | https://ukdataservice.ac.uk (SN 6614). | Same-household switches, condition, value compression |
| EPLS 2024 and PLS 2010 | **Registration** (UKDS EUL) | https://ukdataservice.ac.uk (SN 9435, SN 7114). | Landlord repairs, arrears, voids, leverage |
| UK Time Use Survey 2014-15 | **Registration** (UKDS EUL, SN 8128) | https://ukdataservice.ac.uk (SN 8128). | Owner vs. renter upkeep time |
| VOA CTSOP 1.1 & Council Tax Bands (21.62M records) | Open (CTSOP); FOI + public lookups | CTSOP 1.1 from https://www.gov.uk/government/collections/valuation-office-agency-council-tax-statistics. Property-level band Parquet (`HPM_CTBANDS`, 10.63M conflict-free UPRNs across all 318 billing authorities) combines local-authority FOI disclosures and public council/VOA lookups; aggregate estimates only, no unit-record redistribution. | Band IV (`04_ctband_iv.R`) and LSOA band validation |
| HM Land Registry Registered Leases | **Registration** (HMLR Direct Use) | https://use-land-property-data.service.gov.uk/ (October 2026 full file, built as `leases.parquet`). Aggregate academic regression estimates only; no unit-record redistribution. | Lease-term IV and segmentation checks (`13_mechanisms_uk.R`) |
| Verisk UKBuildings (Ed. 19, 18.5M UPRNs) | **Licence** (Digimap educational) | Order GeoPackage tiles via EDINA Digimap (31 tiles covering E&W except GB11). No redistribution. | Structural building traits check (`13_mechanisms_uk.R`) |
| HMLR CCOD and OCOD (2014-2026) | **Registration** (HMLR Use Land and Property Data) | https://use-land-property-data.service.gov.uk/. No unit records published. | Corporate and overseas landlord ownership spells |
| Public Lease Extensions (BHM) | Open | Public replication archive of Baecker-Peral, Hazell, and Mian (AER 2026), `experiments_public.csv`. | Ownership-only lease-length shock |
| Census 2021, INSPIRE, Crime, Noise, ASHE | Open (OGL v3) | ONS Nomis (Table 11b, ASHE), HMLR INSPIRE (35 LAs), Police UK, Defra Round 3 noise maps. | Occupation sorting, cadastral plots, local amenities, GB QoL |
| UK HPI, ONS PIPR, ONS National Accounts, FRED | Open (OGL v3 / FRED) | HMLR UK HPI; ONS PIPR and ADFU/YBHA series; FRED (`IRLTLT01GBM156N`, `SPASTT01GBM661N`, `GBRPFCEQDSNAQ`). | Price deflation, rent uprating, duration and risk betas |

---

## 2. Global Standardized Corpus (39 Open-Publication / 48 Built Datasets Across 3 Tiers)

### Tier 1: Unit-Level and Block or Project Microdata (Appendix Table A.2)

| Slug | Market | Access | How to Obtain / Source | Raw Folder |
|---|---|---|---|---|
| `gb_zoopla_lr` | England & Wales | **Licence** (CDRC) + Open (PPD) | See Section 1 above. | `Zoopla/Dataset`, `gb_ppd_publication_vintages` |
| `taiwan` | Taiwan | Open (OGDL v1.0) | Ministry of the Interior PLVR seasonal downloads: https://plvr.land.moi.gov.tw/DownloadSeason_ajax_list | `tw_plvr/`, `tw_plvr_20261114/` |
| `us_nyc_firstmover` | New York City | Open (MIT / NYC Open Data) | Rents: https://github.com/benfwalla/firstmover-open-data-project. Sales: NYC DOF Rolling Sales (`https://www.nyc.gov/assets/finance/downloads/pdf/rolling_sales/`). | `worldwide_rent_price_20261113/raw/RP119_nyc_firstmover/`, `us_nyc_sales/` |
| `korea_seoul` | Seoul | Open (KOGL Type 1) | Leases: Seoul Open Data Plaza OA-21276 (`https://data.seoul.go.kr/dataList/OA-21276/F/1/datasetView.do`). Sales: MOLIT RTMS export (`https://rt.molit.go.kr/pt/xls/xls.do`, 2006-2023) and Seoul RTMS (2024-2026). | `kr_seoul_leases/`, `kr_seoul_rtms/`, `kr_molit_seoul_export/` |
| `sg_hdb` | Singapore (public) | Open (SG ODL v1.0) | https://data.gov.sg (HDB resale prices `d_8b84c4ee58e3cfc0ece0d773c8ca6abc`; renting-out approvals `d_c9f57187485a850908655db0e8cfe651`). | `sg_hdb/raw/`, `sg_hdb_20261114/raw/` |
| `sg_ura` | Singapore (private) | **Registration** (URA API key) | Request free API key at https://eservice.ura.gov.sg/maps/api/ (last 5 years of transactions and stamp-duty rental contracts). | `sg_ura_20261115/raw/` |
| `ae_dubai` | Dubai | Open mirrors | Official DLD open data: https://dubailand.gov.ae/en/open-data/real-estate-data/. | `ae_dubai/raw/ejari_20261115/` |
| `us_ahs` | United States | Open (public domain) | US Census Bureau AHS PUFs (1985-2023): https://www2.census.gov/programs-surveys/ahs/. | `us_census_ahs/raw/` |
| `iceland_hms` | Iceland | Open (HMS attribution; small-area map terms open) | HMS Purchase Register (`https://hms.is/gogn-og-maelabord/grunngogntilnidurhals/kaupskra-fasteigna`) and Registered Leases (`.../leiguskra-thinglystra-leigusamninga-ibudarhusnaedis`). | `is_hms_kaupskra/`, `is_hms_kaupskra_20261114/` |
| `slovenia_gurs_etn` | Slovenia | Open (CC BY 4.0) | GURS ETN real estate register: https://ipi.eprostor.gov.si/jgp/. | `si_gurs_etn/raw/` |
| `hist_paris_amsterdam` | Paris & Amsterdam | Open (Korevaar CC BY 4.0) | Replication archives of Eichholtz et al. (RFS 2021) and Korevaar (JFE 2023, Mendeley DOI 10.17632/db9nz3yhdr.1). | `worldwide_rent_price_20261113/raw/RP258/`, `korevaar_reaching_for_yield/raw/` |

### Tier 2: Household and Landlord Surveys on the Same Dwelling (Appendix Table A.3)

| Slug | Market | Access | How to Obtain / Source | Raw Folder |
|---|---|---|---|---|
| `gb_ehs` | England (2007-08) | **Registration** (UKDS EUL) | https://ukdataservice.ac.uk (EHS stock + MVS 2007-08). | `uk_ukds/raw/ehs_stock/` |
| `gb_mvs2024` | England (2024) | **Registration** (UKDS EUL) | https://ukdataservice.ac.uk (SN 9593 linked to SN 9441). | `uk_ukds/raw/SN9593/`, `SN9441/` |
| `gb_was` | Great Britain | **Registration** (UKDS EUL) | https://ukdataservice.ac.uk (SN 7215, rounds 5-8). | `uk_ukds/raw/was/7215_was_w1-5_r5-8/` |
| `us_ce` | United States | Open (browser download) | BLS Consumer Expenditure PUMD: https://www.bls.gov/cex/pumd_data.htm. | `us_bls_ce/raw/` |
| `us_rhfs2024` | United States | Open (public domain) | US Census Bureau / HUD Rental Housing Finance Survey 2024 PUF. | `us_census_rhfs/raw/` |
| `us_scf_hist` | United States | Open (public domain) | Federal Reserve Board SCF public files (1989-2025): https://www.federalreserve.gov/econres/scfindex.htm. | `us_fed_scf_historical_20261115/raw/` |
| `italy_shiw` | Italy | Open (research use, cite BdE) | Banca d'Italia SHIW historical database v12.2 (1989-2022). | `it_shiw/raw/` |
| `es_bde_eff` | Spain | **Registration** (Banco de Espana) | Request microdata at https://www.bde.es (EFF waves 2002-2022). | `es_bde_eff/raw/` |
| `chile_efh` | Chile | **Registration** (Banco Central de Chile) | Register at https://www.efhweb.cl (waves 2007-2024). | `cl_bcch_efh/raw/` |
| `mexico_envi_enfih` | Mexico | Open (INEGI Libre Uso) | INEGI ENVI 2020 and ENFIH 2019 microdata portals. | `mx_inegi_envi/raw/`, `mx_inegi_enfih/raw/` |
| `indonesia_ifls` | Indonesia | **Registration** (RAND) | Register at https://www.rand.org/well-being/social-and-behavioral-policy/data/FLS/IFLS.html (waves 1-5). | `id_rand_ifls/raw/` |
| `south_africa_nids` | South Africa | **Registration** (DataFirst) | Register at https://www.datafirst.uct.ac.za/dataportal/ (waves 1-5). | `za_datafirst_nids/raw/` |
| `uy_efhu` | Uruguay | Open (INE / COPAB) | ECH 2012 from https://www.gub.uy/instituto-nacional-estadistica linked to EFHU 1 (`copab.org.uy`). | `uy_bcu_efhu_20261115/raw/2012/` |

### Tier 3: Area Aggregates and Spatial Grids (Appendix Table A.4)

All 24 Tier 3 datasets are open public downloads (with publication conditions noted where applicable):

- **Contract/new-bond rents x transactions (11):** `pt_ine` (Portugal INE tax-record medians), `ie_rtb_ppr` (Ireland CSO/RTB `RIH02` x PSRA PPR), `anz_area_nsw` (NSW DCJ Rent & Sales + Fair Trading bonds x Valuer General sales), `anz_area_nz` (NZ MBIE bonds x HUD sales workbook), `anz_area_sa` (South Australia Private Rental Report x VG sales), `anz_area_vic` (Victoria DFFH bonds x VG sales), `fi_statfin` (Statistics Finland `asvu`/`ashi`), `hk_rvd` (Hong Kong RVD tables), `israel_cbs` (CBS Tables 4.9 and 2.2), `no_ssb` (Statistics Norway StatBank), `spain_area` (SERPAVI, INCASOL, MIVAU, INE 69337).
- **Asking/survey rents x transactions (4):** `fr_carte_loyers` (France Carte des loyers x DVF), `lu_observatoire` (Luxembourg Observatoire de l'Habitat, CC0), `ca_cma_statcan_crea` (StatCan 46-10-0092-01 x CREA MLS HPI; requires CREA prior written consent before publishing HPI results), `at_statistik` (Statistik Austria Mikrozensus x deeds).
- **Asking rents x asking prices (4):** `global_grid_liotta` (Liotta et al. 2022 1 km grid, Zenodo 7086267, CC BY 4.0), `germany_rwi_redx` (RWI-GEO-REDX PUF v17, Zenodo 22654875), `latam_listings` (Aptologia CC BY 4.0 and TuLugar), `bg_sofiaplan` (Sofiaplan; excluded from summaries pending licence clarification).
- **US local panels and valuations (5):** `us_sf_rentboard` (DataSF Rent Board `gdc7-dmcn` x Assessor roll `wv5m-vpq2`, ODC PDDL), `us_acs_puma` (US Census ACS PUMS 2000-2024 and decennial PUMS 1980-2000), `national_us_metro` (BLS CPI rent via FRED x FHFA HPI), `us_safmr_uad_zip` (HUD SAFMR x FHFA UAD appraisals), `us_zillow_metro` (Zillow ZORI/ZHVI academic research use with attribution, non-commercial).
