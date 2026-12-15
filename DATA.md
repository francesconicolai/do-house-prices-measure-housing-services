# Data Acquisition and Documentation Guide

**Paper:** *Do House Prices and Rents Measure the Same Housing Services?*  
**Authors:** Francesco Nicolai (BI Norwegian Business School) and Simona Risteska (Warwick Business School)

This document lists every dataset used in the paper, with official download links, release vintages, access categories, and raw folder paths under `HPM_RAW` (default `D:/Housing Data`). It also documents why 10 of the 55 standardized datasets in `out/ALL_STD.csv` are excluded from the 45-dataset headline global corpus (Section 2.4). For step-by-step build instructions, exact Zoopla specification details, and row-count verification benchmarks, see [build/README.md](build/README.md) and [build/DATA_MANIFEST.md](build/DATA_MANIFEST.md).

Access categories:

- **Open**: free public download, no account required.
- **Registration**: free user account or click-through terms; microdata may not be redistributed.
- **Licence**: signed safeguarded or educational licence; only aggregate outputs may be published.

---

## 1. England and Wales Core and Auxiliary Sources

### Core Linked Dwelling Sample (Section 3.1 and Appendix Table A.1, Panel A)

| Dataset | Access | How to Obtain / Source | Raw Folder (under `HPM_RAW`) |
|---|---|---|---|
| Zoopla Property Listings (Generation 1, `uk-listings-2013to2021`, 9,696,022 rows) | **Licence** (CDRC/UBDC safeguarded) | Apply via https://data.cdrc.ac.uk or https://www.ubdc.ac.uk for `uk-listings-2013to2021` ("New Specification", spec 2022-12-13, terms 2023-03-06). No redistribution. | `HPM_ZOOPLA_RAW` (139 CSV chunks) |
| HM Land Registry Price Paid Data (1995-2026, July 2026 vintage) | Open (OGL v3) | https://www.gov.uk/government/statistical-data-sets/price-paid-data-downloads (`pp-complete.csv`) | `gb_ppd_publication_vintages/` |
| Domestic EPCs & Recommendations (2008-2026, 23.6M rows) | **Registration** (GOV.UK One Login, OGL v3) | https://get-energy-performance-data.communities.gov.uk/ | `gb_epc_recommendations/`, `gb_ubdc_uprn_lookups/derived/` |
| UBDC PPD-UPRN (2024) and EPC-UPRN (2023) Lookups | **Registration** (UBDC, OGL v3) | https://www.ubdc.ac.uk ("Price Paid Data to UPRN Lookup"; "EPC / UPRN Lookup Data") | `gb_ubdc_uprn_lookups/` |
| ONS Postcode Directory (Nov 2023) | Open (OGL v3) | https://geoportal.statistics.gov.uk (ONSPD) | `gb_cdrc_household_churn/derived/housing_postcode_geography.parquet` |

### Auxiliary UK Validation, Mechanism, and Consequences Sources (Appendix Table A.1, Panel B)

| Dataset | Access | How to Obtain / Source | Role |
|---|---|---|---|
| EHCS (1996-2007), EHS (2007-24), MVS 2024 | **Registration** (UKDS EUL) | https://ukdataservice.ac.uk (`SN 6101-6106`, `6449`, `6612`, `6804`, `7801`, `8009`, `8669`, `9314`, `9315`, `9441`, `9442`, `9593`) | Paid rents on surveyor values; owner income shares |
| Wealth and Assets Survey (Rounds 5-8) | **Registration** (UKDS EUL) | https://ukdataservice.ac.uk (`SN 7215`) | Actual Council Tax bills, owner wealth, buyer finance, housing returns |
| BHPS and Understanding Society | **Registration** (UKDS EUL) | https://ukdataservice.ac.uk (`SN 6614`) | Same-household switches, condition, value compression |
| EPLS 2024, PLS 2010, UKTUS 2014-15 | **Registration** (UKDS EUL) | https://ukdataservice.ac.uk (`SN 9435`, `SN 7114`, `SN 8128`) | Landlord repairs, arrears, voids, leverage, upkeep time |
| VOA CTSOP 1.1 & Council Tax Bands (318 councils) | Open (CTSOP); FOI + public lookups | https://www.gov.uk/government/collections/valuation-office-agency-council-tax-statistics (`HPM_CTBANDS` for property bands; aggregate estimates only) | Band IV (`04_ctband_iv.R`) and LSOA band validation |
| HMLR Registered Leases (Oct 2026) | **Registration** (HMLR Direct Use) | https://use-land-property-data.service.gov.uk/ (aggregate academic estimates only; no unit-record redistribution) | Lease-term IV and segmentation checks (`13_mechanisms_uk.R`) |
| Verisk UKBuildings (Ed. 19, 18.5M UPRNs) | **Licence** (EDINA Digimap) | https://digimap.edina.ac.uk (31 BNG tiles covering E&W except GB11; no redistribution) | Structural building traits check (`13_mechanisms_uk.R`) |
| HMLR CCOD and OCOD (2014-2026) | **Registration** (HMLR) | https://use-land-property-data.service.gov.uk/ (no unit records published) | Corporate and overseas landlord ownership spells |
| Public Lease Extensions (BHM) | Open | Public AER replication archive of Baecker-Peral, Hazell, and Mian (AER 2026), `experiments_public.csv` | Ownership-only lease-length shock |
| First-tier Tribunal (Property Chamber) Rents | Open (OGL v3) | https://www.gov.uk/residential-property-tribunal-decisions (6,754 rent determinations linked to addresses) | Agreed-rent check on linked addresses (Table B.1) |
| Census 2021, INSPIRE, Crime, Noise, ASHE | Open (OGL v3) | https://www.nomisweb.co.uk (Table 11b, ASHE); https://use-land-property-data.service.gov.uk/ (INSPIRE); https://data.police.uk; Defra Round 3 noise maps | Occupation sorting, cadastral plots, local amenities, GB QoL |
| UK HPI, ONS PIPR, ONS National Accounts, FRED | Open (OGL v3 / FRED) | https://www.gov.uk/government/statistical-data-sets/uk-house-price-index-data-downloads; https://www.ons.gov.uk; https://fred.stlouisfed.org (`IRLTLT01GBM156N`, `SPASTT01GBM661N`, `GBRPFCEQDSNAQ`) | Price deflation, rent uprating, duration and risk betas |

---

## 2. Global Standardized Corpus (62 Standardized Datasets Across 3 Tiers; 52 in Headline Corpus)

All 62 datasets below have adapters in `build/std/adapters/`. Derived standardized estimates for the 59 datasets cleared for public sharing appear in `out/ALL_STD.csv` (estimates for `ca_cma_statcan_crea`, `bg_sofiaplan`, and `iceland_hms` are omitted from public outputs due to unconfirmed or consent-gated publication terms). The paper's headline global corpus (Figure 2, Table 4, Appendix Tables A.2-A.4, and Appendix Table B.3) comprises **52 datasets across 64 countries**: **9** Tier 1 datasets, **25** Tier 2 datasets, and **18** Tier 3 datasets. The remaining **10** standardized datasets are marked `[Non-headline]` in the tables below and documented individually in Section 2.4.

### 2.1 Tier 1: Unit-Level and Block or Project Microdata (12 Standardized; 9 Headline, Appendix Table A.2)

| Slug | Market | Corpus Role | Access | Official Download / Portal Link(s) | Raw Folder |
|---|---|---|---|---|---|
| `gb_zoopla_lr` | England & Wales | Headline | **Licence** (CDRC) + Open (PPD) | https://data.cdrc.ac.uk (`uk-listings-2013to2021`); https://www.gov.uk/government/statistical-data-sets/price-paid-data-downloads; https://get-energy-performance-data.communities.gov.uk/ | `HPM_ZOOPLA_RAW`, `gb_ppd_publication_vintages/` |
| `taiwan` | Taiwan | Headline | Open (OGDL v1.0) | https://plvr.land.moi.gov.tw/DownloadSeason_ajax_list | `tw_plvr/`, `tw_plvr_20261114/` |
| `us_nyc_firstmover` | New York City | Headline | Open (MIT / NYC Open Data) | Rents: https://github.com/benfwalla/firstmover-open-data-project ; Sales: https://www.nyc.gov/assets/finance/downloads/pdf/rolling_sales/ and https://data.cityofnewyork.us/d/usep-8jbt | `worldwide_rent_price_20261113/raw/RP119_nyc_firstmover/`, `us_nyc_sales/` |
| `korea_seoul` | Seoul | Headline | Open (KOGL Type 1) | Leases: https://data.seoul.go.kr/dataList/OA-21276/F/1/datasetView.do ; Sales: https://rt.molit.go.kr/pt/xls/xls.do (2006-2023) and Seoul RTMS OA-21275 | `kr_seoul_leases/`, `kr_seoul_rtms/`, `kr_molit_seoul_export/` |
| `sg_hdb` | Singapore (public) | Headline | Open (SG ODL v1.0) | https://data.gov.sg (resale prices `d_8b84c4ee58e3cfc0ece0d773c8ca6abc`; renting-out approvals `d_c9f57187485a850908655db0e8cfe651`) | `sg_hdb/raw/`, `sg_hdb_20261114/raw/` |
| `sg_ura` | Singapore (private) | Headline | **Registration** (URA API key) | https://eservice.ura.gov.sg/maps/api/ | `sg_ura_20261115/raw/` |
| `ae_dubai` | Dubai | Headline | Open (DLD / public mirrors) | Official portal: https://dubailand.gov.ae/en/open-data/real-estate-data/ ; Public mirrors: https://huggingface.co/datasets/dubairealestatedata/dubai-real-estate-sales-transactions and https://github.com/dataengineergaurav/rental-market-dynamics-dubai | `ae_dubai/raw/ejari_20261115/` |
| `us_ahs` | United States | Headline | Open (public domain) | https://www2.census.gov/programs-surveys/ahs/ (1985-2023 National PUFs & case histories; 1998-2011 Metropolitan PUFs for Section 7.2) | `us_census_ahs/raw/` |
| `hist_paris_amsterdam` | Paris & Amsterdam | Headline (and Sec. 6.4) | Open (Korevaar CC BY 4.0) | https://sites.google.com/view/matthijskorevaar/data ; Mendeley Data https://doi.org/10.17632/db9nz3yhdr.1 | `worldwide_rent_price_20261113/raw/RP258/`, `korevaar_reaching_for_yield/raw/` |
| `us_sec_absee` | United States (CMBS Multifamily) | Non-headline (Sec. 6.4 only) | Open (SEC EDGAR, contact `User-Agent` required) | https://efts.sec.gov/LATEST/search-index (`ABS-EE`, `EX-102` XML asset tapes across all 327 CMBS trusts, 2016-2026) | `us_sec_absee/raw/` |
| `us_fanniemae_dus` | United States (Fannie Mae DUS Multifamily) | Non-headline (Sec. 6.4 only) | **Registration** (free DUS Disclose account) | https://mfdusdisclose.fanniemae.com/ (historical MBS property disclosures, 2001-2026; `build/upstream/24_fanniemae_dus_multifamily.py`) | `us_fanniemae_dus/raw/` |
| `iceland_hms` | Iceland | Non-headline (excluded; Sec. 2.4) | Open (HMS attribution; LMI map terms open) | Purchases: https://hms.is/gogn-og-maelabord/grunngogntilnidurhals/kaupskra-fasteigna ; Leases: https://hms.is/gogn-og-maelabord/grunngogntilnidurhals/leiguskra-thinglystra-leigusamninga-ibudarhusnaedis | `is_hms_kaupskra/`, `is_hms_kaupskra_20261114/` |
| `slovenia_gurs_etn` | Slovenia | Non-headline (excluded; Sec. 2.4) | Open (CC BY 4.0) | https://ipi.eprostor.gov.si/jgp/ | `si_gurs_etn/raw/` |

### 2.2 Tier 2: Household and Landlord Surveys on the Same Dwelling (25 Standardized; all 25 Headline, Appendix Table A.3)

| Slug | Market | Access | Official Download / Portal Link(s) | Raw Folder |
|---|---|---|---|---|
| `gb_ehs` | England (2007-08) | **Registration** (UKDS EUL) | https://ukdataservice.ac.uk (EHS stock + MVS 2007-08) | `uk_ukds/raw/ehs_stock/` |
| `gb_mvs2024` | England (2024) | **Registration** (UKDS EUL) | https://ukdataservice.ac.uk (`SN 9593` linked to `SN 9441`) | `uk_ukds/raw/SN9593/`, `SN9441/` |
| `gb_was` | Great Britain | **Registration** (UKDS EUL) | https://ukdataservice.ac.uk (`SN 7215`, rounds 5-8) | `uk_ukds/raw/was/7215_was_w1-5_r5-8/` |
| `us_ce` | United States | Open (browser download) | https://www.bls.gov/cex/pumd_data.htm | `us_bls_ce/raw/` |
| `us_rhfs2024` | United States | Open (public domain) | https://www.census.gov/data-tools/demo/rhfs/ and https://www.census.gov/programs-surveys/rhfs/data/puf.html | `us_census_rhfs/raw/` |
| `us_scf_hist` | United States | Open (public domain) | https://www.federalreserve.gov/econres/scfindex.htm (1989-2025 public files) | `us_fed_scf_historical_20261115/raw/` |
| `us_psid` | United States (PSID) | **Registration** (University of Michigan ISR) | https://simba.isr.umich.edu/Zips/ZipMain.aspx (`ind2023er.zip` + `fam1999er.zip`..`fam2023er.zip`; 2017-2023 same-dwelling owner hypothetical rent `A20A1` + 1999-2023 tenure switchers) | `us_psid/raw/` |
| `italy_shiw` | Italy | Open (research use, cite BdI) | https://www.bancaditalia.it/statistiche/tematiche/indagini-famiglie-imprese/bilanci-famiglie/distribuzione-microdati/index.html (v12.2, 1989-2022) | `it_shiw/raw/` |
| `es_bde_eff` | Spain | **Registration** (Banco de Espana) | https://www.bde.es/wbe/en/estadisticas/encuestas/encuesta-financiera-de-las-familias/ (waves 2002-2022) | `es_bde_eff/raw/` |
| `chile_efh` | Chile | **Registration** (Banco Central de Chile) | https://www.efhweb.cl (waves 2007-2024) | `cl_bcch_efh/raw/` |
| `mexico_envi_enfih` | Mexico | Open (INEGI Libre Uso) | ENVI 2020: https://www.inegi.org.mx/programas/envi/2020/ ; ENFIH 2019: https://www.inegi.org.mx/programas/enfih/2019/ | `mx_inegi_envi/raw/`, `mx_inegi_enfih/raw/` |
| `indonesia_ifls` | Indonesia | **Registration** (RAND) | https://www.rand.org/well-being/social-and-behavioral-policy/data/FLS/IFLS.html (waves 1-5) | `id_rand_ifls/raw/` |
| `south_africa_nids` | South Africa | **Registration** (DataFirst) | https://www.datafirst.uct.ac.za/dataportal/ (waves 1-5) | `za_datafirst_nids/raw/` |
| `uy_efhu` | Uruguay | Open (INE / COPAB) | ECH 2012: https://www.gub.uy/instituto-nacional-estadistica ; EFHU 1: https://copab.org.uy | `uy_bcu_efhu_20261115/raw/2012/` |
| `georgia_ihs` | Georgia | Open (GeoStat) | https://www.geostat.ge/en/modules/categories/128/databases-of-2009-2016-integrated-household-survey | `ge_ihs/raw/` |
| `bulgaria_ihs` | Bulgaria | **Registration** (World Bank Microdata) | https://microdata.worldbank.org (BIHS 1995-2007 panel) | `bg_ihs/raw/` |
| `gambia_ihs` | Gambia | **Registration** (World Bank Microdata) | https://microdata.worldbank.org (IHS 2020-21) | `gm_ihs/raw/` |
| `palestine_pecs` | Palestine | **Registration** (PCBS / World Bank) | https://microdata.worldbank.org (PECS 2016-17) | `ps_pecs/raw/` |
| `tajikistan_tlss` | Tajikistan | **Registration** (World Bank Microdata) | https://microdata.worldbank.org (TLSS 2007-09) | `tj_tlss/raw/` |
| `colombia_ecv` | Colombia | Open (DANE microdata) | https://microdatos.dane.gov.co/index.php/catalog/867 (ECV 2024) | `co_dane_ecv_2024/raw/` |
| `nigeria_ghsp` | Nigeria | **Registration** (World Bank Microdata) | https://microdata.worldbank.org (GHS-Panel W1-W3, 2010-16) | `ng_wb_ghsp/raw/` |
| `malawi_ihs` | Malawi | **Registration** (World Bank Microdata) | https://microdata.worldbank.org (IHS3-IHS6, 2010-25) | `mw_wb_ihs/raw/` |
| `kenya_kihbs` | Kenya | **Registration** (World Bank Microdata) | https://microdata.worldbank.org (KIHBS 2015-16) | `ke_knbs_kihbs/raw/` |
| `kyrgyz_kpms` | Kyrgyz Republic | **Registration** (World Bank Microdata) | https://microdata.worldbank.org (KPMS 1997-98) | `kg_wb_kpms/raw/` |
| `myanmar_mplcs` | Myanmar | **Registration** (World Bank Microdata) | https://microdata.worldbank.org (MPLCS 2015) | `mm_wb_mplcs/raw/` |
| `uganda_unps` | Uganda | **Registration** (World Bank Microdata) | https://microdata.worldbank.org (UNPS 6 waves, 2010-20) | `ug_wb_unps/raw/` |

### 2.3 Tier 3: Area Aggregates and Spatial Grids (25 Standardized; 18 Headline, Appendix Table A.4)

| Slug | Market | Corpus Role | Access & Conditions | Official Download / Portal Link(s) | Raw Folder |
|---|---|---|---|---|---|
| `anz_area_nsw` | Australia (NSW) | Headline | Open (CC BY 4.0 / VG CC BY-NC-ND 4.0) | Bonds: https://www.nsw.gov.au/housing-and-construction/rental-forms-surveys-and-data/rental-bond-data ; Sales: https://valuation.property.nsw.gov.au/embed/propertySalesInformation | `au_nsw/raw/` |
| `anz_area_nz` | New Zealand | Headline | Open (CC BY 3.0 NZ; confirm HUD sales terms) | Bonds: https://www.tenancy.govt.nz/about-tenancy-services/data-and-statistics/rental-bond-data/ ; Sales: https://www.hud.govt.nz/stats-and-insights/property-and-sales-statistics/about-the-dashboard | `nz_tenancy_bonds/raw/`, `worldwide_rent_price_20261113/raw/RP182/` |
| `anz_area_sa` | Australia (SA) | Headline | Open (CC BY) | https://data.sa.gov.au/data/dataset/private-rental-report (Private Rental Report & Valuer-General sales) | `worldwide_rent_price_20261113/raw/RP141/`, `nz_au_more/raw/au_aggregates/` |
| `fi_statfin` | Finland | Headline | Open (CC BY 4.0, cite Statistics Finland) | StatFin PxWeb (`asvu` 13eb & `ashi` 13mu) & Paavo: https://pxdata.stat.fi | `nordic_stats/raw/fi/` |
| `fr_carte_loyers` | France | Headline | Open (Licence Ouverte 2.0) | Carte des loyers: https://www.data.gouv.fr/datasets/carte-des-loyers-indicateurs-de-loyers-dannonce-par-commune-en-2024/ ; DVF: https://www.data.gouv.fr/datasets/demandes-de-valeurs-foncieres/ | `fr_dvf/raw/` |
| `germany_rwi_redx` | Germany | Headline | Open (RWI-GEO-REDX PUF v17) | Zenodo: https://zenodo.org/records/22654875 ; FDZ Ruhr info: https://www.rwi-essen.de/en/research-advice/further/research-data-center-ruhr-fdz/data-sets/rwi-geo-red | `worldwide_rent_price_20261113/raw/RP262/` |
| `global_grid_liotta` | Worldwide (49 countries) | Headline | Open (CC BY 4.0) | Liotta et al. (2022) 1 km grid on Zenodo: https://zenodo.org/records/7086267 | `worldwide_rent_price_20261113/raw/RP219/`, `global_grid/raw/` |
| `hk_rvd` | Hong Kong | Headline | Open (non-commercial govt. copyright) | https://www.rvd.gov.hk/en/publications/property_market_statistics.html | `aggregate_intl/raw/hk_rvd/`, `worldwide_rent_price_20261113/raw/RP158/` |
| `ie_rtb_ppr` | Ireland | Headline | Open (CC BY 4.0 / PSRA acknowledgement) | RTB/CSO `RIH02`: https://rtb.ie/data-insights/rtb-data-hub/rtb-esri-rent-index-data-set/ ; PSRA PPR: https://www.propertypriceregister.ie/website/npsra/pprweb.nsf/PPRDownloads?OpenForm | `ie_ppr/raw/` |
| `israel_cbs` | Israel | Headline | Open (cite CBS) | https://www.cbs.gov.il/en/subjects/Pages/Prices-Indices.aspx (Tables 4.9 and 2.2) | `worldwide_rent_price_20261113/raw/RP164/`, `il_cbs_price_tables_20261114/raw/` |
| `jp_mlit_estat` | Japan | Headline | **Registration** (MLIT API key) + Open (e-Stat) | Transactions: https://www.reinfolib.mlit.go.jp/ ; Rents: https://www.e-stat.go.jp/ (Housing and Land Survey 2018 & 2023) | `jp_mlit/raw/`, `jp_estat_rents/raw/` |
| `latam_listings` | Argentina / LatAm | Headline | Open (Aptologia CC BY 4.0 / TuLugar attribution) | https://aptologia.com/ar/datos-abiertos ; https://tulugar.com/es/datos | `worldwide_rent_price_20261113/raw/RP041/`, `RP038/` |
| `br_fipezap` | Brazil (36 cities) | Headline | Open (FipeZAP public time series) | https://www.fipe.org.br/pt-br/indices/fipezap/ (`fipezap-serieshistoricas.xlsx`) | `br_fipezap/raw/` |
| `lu_observatoire` | Luxembourg | Headline | Open (CC0) | https://data.public.lu/en/datasets/prix-de-vente-des-appartements-par-commune/ and Observatoire de l'Habitat rental tables on https://data.public.lu | `worldwide_rent_price_20261113/raw/RP278/`, `lu_observatoire_20261114/raw/` |
| `no_ssb` | Norway | Headline | Open (CC BY 4.0) | Statistics Norway StatBank (rental market survey & dwelling prices): https://www.ssb.no/en/statbank | `nordic_stats/raw/no/` |
| `pt_ine` | Portugal | Headline | Open (INE attribution) | INE Portugal (median rent and sale price per m2 by parish/municipality): https://www.ine.pt/xportal/xmain?xpgid=ine_main&xpid=INE | `pt_ine_local/raw/` |
| `spain_area` | Spain | Headline | Open (cite MIVAU / INE / INCASOL) | SERPAVI: https://www.mivau.gob.es/vivienda/alquila-bien-es-tu-derecho/serpavi ; MIVAU Valor Tasado: https://apps.fomento.gob.es/BoletinOnline2/sedal/35103500.XLS ; INE: https://www.ine.es | `es_serpavi/raw/`, `es_catalonia_rents/raw/`, `es_mivau_valor_tasado/raw/` |
| `us_acs_puma` | United States (PUMAs) | Headline | Open (public domain) | ACS PUMS (2000-2024): https://www2.census.gov/programs-surveys/acs/data/pums/ ; Decennial PUMS (1980-2000): https://www.census.gov/programs-surveys/acs/microdata/access.html | `us_census_acs_pums/raw/`, `us_census_decennial_pums/raw/` |
| `us_sf_rentboard` | San Francisco | Headline | Open (ODC PDDL) | DataSF Rent Board Inventory: https://data.sf.gov/d/gdc7-dmcn ; Assessor Secured Roll: https://data.sf.gov/d/wv5m-vpq2 | `us_sf_rentboard_inventory/raw/`, `us_ca_sf_assessor_roll/raw/` |
| `anz_area_vic` | Australia (Victoria) | Non-headline (excluded; Sec. 2.4) | Open (CC BY; browser download) | https://discover.data.vic.gov.au/dataset/rental-report-quarterly-moving-annual-rents-by-suburb-and-town and https://www.dffh.vic.gov.au/moving-annual-median-rent-suburb-and-town-june-quarter-2026 | `au_vic_dffh/raw/`, `au_vic_dffh_20261114/raw/` |
| `at_statistik` | Austria | Non-headline (excluded; Sec. 2.4) | Open (CC BY 4.0) | https://www.statistik.at/statistiken/bevoelkerung-und-soziales/wohnen/wohnkosten (Mikrozensus & Immobilienpreisstatistik) | `at_mikrozensus/raw/`, `worldwide_rent_price_20261113/raw/RP233/` |
| `bg_sofiaplan` | Bulgaria (Sofia) | Non-headline (excluded; Sec. 2.4) | Open (licence confirmation pending) | https://urbandata.sofia.bg/dataset/property-rental-and-purchase-prices-by-urban-planning-units | `worldwide_rent_price_20261113/raw/RP238/` |
| `ca_cma_statcan_crea` | Canada | Non-headline (excluded; Sec. 2.4) | Open (StatCan); **CREA consent required to publish HPI results** | StatCan Table 46-10-0092-01: https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=4610009201 ; CREA MLS HPI: https://www.crea.ca/housing-market-stats/mls-home-price-index/hpi-tool/ | `worldwide_rent_price_20261113/raw/RP055/` |
| `national_us_metro` | United States (metros) | Non-headline (excluded; Sec. 2.4) | Open (public domain) | BLS CPI rent: https://download.bls.gov/pub/time.series/cu/ and https://fred.stlouisfed.org ; FHFA HPI: https://www.fhfa.gov/data/hpi/datasets | `us_cpi_rent_metro/raw/`, `worldwide_rent_price_20261113/raw/RP106/` |
| `us_safmr_uad_zip` | United States (ZCTAs) | Non-headline (excluded; Sec. 2.4) | Open (public domain; history via browser) | HUD SAFMR: https://www.huduser.gov/portal/datasets/fmr/smallarea/index.html ; FHFA UAD: https://www.fhfa.gov/data/uad-aggregate-statistics | `us_indices/raw/hud_safmr/`, `us_indices/raw/fhfa_uad_aggregates/` |
| `us_zillow_metro` | United States (metros) | Non-headline (excluded; Sec. 2.4) | Open (academic non-commercial, cite Zillow) | Zillow ZORI & ZHVI: https://www.zillow.com/research/data/ ; HUD FMR: https://www.huduser.gov/portal/datasets/fmr.html | `us_zillow_20261114/raw/`, `worldwide_rent_price_20261113/raw/RP114/` |

### 2.4 Why 10 of the 62 Standardized Datasets Are Excluded from the 52-Dataset Headline Corpus

All 62 datasets are retained as adapter code in `build/std/adapters/` for transparency, and the 59 datasets cleared for public sharing are published in `out/ALL_STD.csv` (derived estimates for `ca_cma_statcan_crea`, `bg_sofiaplan`, and `iceland_hms` are omitted from public outputs). Ten are excluded from the 52-dataset residential headline corpus (Figure 2, Table 4, Appendix Tables A.2-A.4, and Appendix Table B.3) for documented data-quality, scope, or publication-licence reasons:

| Slug | Tier | Reason Excluded from the 52-Dataset Headline Corpus |
|---|---|---|
| `iceland_hms` | 1 | Registered leases in Iceland's HMS register are filed primarily for housing-benefit eligibility, so the rental sample is heavily selected toward non-market/subsidized leases (yielding an anomalous flat elasticity of 0.154 and persistent product of 0.049, with floor area correlating 0.79 with price versus 0.53 with rent). In addition, ancillary LMI small-area boundary terms remain unconfirmed for publication. |
| `slovenia_gurs_etn` | 1 | Registered private rents in Slovenia's GURS ETN suffer from documented under-reporting and sparse repeat-sale matches, producing imprecise forward estimates (0.324) and no strong price or rent instrument at the municipality-by-quarter level (weak reverse IV; product 0.03). |
| `us_sec_absee` | 1 | Commercial investor-owned multifamily apartment buildings securitized in CMBS trusts, rather than owner-occupied residential housing. Excluded from the residential headline corpus and used directly in **Section 6.4 (Table 9 and Appendix Table C.5)** as the modern investor-dominated market benchmark (`0.886` NOI on appraised value; `0.881` re-appraisal IV). |
| `us_fanniemae_dus` | 1 | Commercial investor-owned market-rate multifamily apartment buildings securitized in Fannie Mae DUS MBS trusts (2001-2026). Excluded from the residential headline corpus and used directly in **Section 6.4 (Table 9 and Appendix Table C.5)** alongside CMBS (`0.886` UW NCF OLS, `N = 33,962`; `0.865` repeat-loan IV with product `0.972`, `N = 3,317`; `0.813` realized NCF with repeat-loan IV, `N = 3,082`). |
| `ca_cma_statcan_crea` | 3 | CREA MLS Home Price Index terms require prior written consent before publishing derived HPI results. Excluded from all published tables and figures; adapter retained for local replication by users who obtain CREA consent. |
| `bg_sofiaplan` | 3 | Excluded (`excluded_from_summary = TRUE`) pending licence confirmation on SofiaPlan urban planning unit tables, and rent/price concepts are undocumented. Bulgaria is represented at the dwelling level by `bulgaria_ihs` in Tier 2. |
| `national_us_metro` | 3 | BLS CPI rent and FHFA HPI are base-year normalized indices with no comparable cross-sectional levels across cities, and only 19 metros have both series at both endpoints (below the engine's 20-cell minimum for `E4` long differences). |
| `anz_area_vic` | 3 | Suburb medians mix dwelling stocks and segments across separate DFFH rent and Valuer-General sale releases (`headline = FALSE`). Australia is represented by New South Wales (`anz_area_nsw`) and South Australia (`anz_area_sa`). |
| `at_statistik` | 3 | Coarse 9-state (`Bundeslaender`) aggregates pairing Mikrozensus net rents (including regulated stock) with purchase-deed medians (`headline = FALSE`). |
| `us_safmr_uad_zip` | 3 | HUD Small Area Fair Market Rents are 40th-percentile administrative voucher caps rather than transacted or listed market rents (`headline = FALSE`). |
| `us_zillow_metro` | 3 | Modelled and smoothed commercial indices (`ZORI`/`ZHVI`) aggregated across mixed dwelling stocks (`headline = FALSE`). The United States is represented by unit-level AHS, CE, PSID, RHFS, SCF, NYC, San Francisco, and ACS PUMS. |

*Note on `out/REGISTRY_TABLE.csv`:* Two additional exploratory entries (`gb_boe_nmg` for the Bank of England NMG survey, which added rent-expectation questions only in 2025-26, and `lu_bcl_hfcs` for the access-blocked Luxembourg HFCS) appear in `REGISTRY_TABLE.csv` as auxiliary/blocked records and are not standardized or used in any paper exhibit.

---

## 3. Additional Mechanism and Section 7 Consequences Sources (Used in the Paper)

| Dataset | Market | Access | Official Download / Portal Link(s) | Role in Paper / Raw Folder |
|---|---|---|---|---|
| India MoSPI NSS 76 (2018) & NSS 77 AIDIS (2018) | India (~650 districts) | **Registration** (MoSPI NADA) | https://microdata.gov.in/NADA/index.php/catalog (`catalog/153` NSS 76 rents; `catalog/156` NSS 77 AIDIS structure + homestead land values) | Appendix Table C.5 Panel D structure-versus-land split (`in_mospi/raw/`) |
| US BEA NIPA Table 7.12 / FRED `DOWNRC1A027NBEA` | United States | Open (public domain) | https://apps.bea.gov and https://fred.stlouisfed.org/series/DOWNRC1A027NBEA | 2024 aggregate owner-occupied imputed rent (\$2,383.3 bn) for Section 7.1 Table 12 (`04_us_bea_ahs_pairs.R`) |
| NBER TAXSIM 35 & Federal Reserve SCF TAXSIM Supplements (2004-2022) | United States | Open (public domain / NBER) | https://taxsim.nber.org/taxsim35/ and https://taxsim.nber.org/to-taxsim/scf-2022/dta/ | Section 7.2 Table 13 Panel C imputed-rent tax simulation (`11_us_poterba_sinai_tax.R`, `11b_us_poterba_sinai_7waves.R`) |
| Saiz (2010) Land Unavailability & WRLURI | United States (253 MSAs) | Open (published replication archive) | Public replication archive of Saiz (2010, QJE) & Gyourko, Saiz, and Summers (2008) | Section 7.4 Table 15 Panel B housing-supply regulation regressions (`us_saiz_supply/raw/saiz_supply.dta`) |
