# Data Acquisition and Documentation Guide

**Paper:** *Do House Prices Measure Housing Services?*  
**Authors:** Francesco Nicolai (BI Norwegian Business School) and Simona Risteska (Warwick Business School)

This document lists every dataset used in the paper, with official download links, release vintages, access categories, and raw folder paths under `HPM_RAW` (default `D:/Housing Data`). For step-by-step build instructions, exact Zoopla specification details, and row-count verification benchmarks, see [build/README.md](build/README.md) and [build/DATA_MANIFEST.md](build/DATA_MANIFEST.md).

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
| Census 2021, INSPIRE, Crime, Noise, ASHE | Open (OGL v3) | https://www.nomisweb.co.uk (Table 11b, ASHE); https://use-land-property-data.service.gov.uk/ (INSPIRE); https://data.police.uk; Defra Round 3 noise maps | Occupation sorting, cadastral plots, local amenities, GB QoL |
| UK HPI, ONS PIPR, ONS National Accounts, FRED | Open (OGL v3 / FRED) | https://www.gov.uk/government/statistical-data-sets/uk-house-price-index-data-downloads; https://www.ons.gov.uk; https://fred.stlouisfed.org (`IRLTLT01GBM156N`, `SPASTT01GBM661N`, `GBRPFCEQDSNAQ`) | Price deflation, rent uprating, duration and risk betas |

---

## 2. Global Standardized Corpus (54 Datasets Across 3 Tiers)

### Tier 1: Unit-Level and Block or Project Microdata (12 Datasets, Appendix Table A.2)

| Slug | Market | Access | Official Download / Portal Link(s) | Raw Folder |
|---|---|---|---|---|
| `gb_zoopla_lr` | England & Wales | **Licence** (CDRC) + Open (PPD) | https://data.cdrc.ac.uk (`uk-listings-2013to2021`); https://www.gov.uk/government/statistical-data-sets/price-paid-data-downloads; https://get-energy-performance-data.communities.gov.uk/ | `HPM_ZOOPLA_RAW`, `gb_ppd_publication_vintages/` |
| `taiwan` | Taiwan | Open (OGDL v1.0) | https://plvr.land.moi.gov.tw/DownloadSeason_ajax_list | `tw_plvr/`, `tw_plvr_20261114/` |
| `us_nyc_firstmover` | New York City | Open (MIT / NYC Open Data) | Rents: https://github.com/benfwalla/firstmover-open-data-project ; Sales: https://www.nyc.gov/assets/finance/downloads/pdf/rolling_sales/ and https://data.cityofnewyork.us/d/usep-8jbt | `worldwide_rent_price_20261113/raw/RP119_nyc_firstmover/`, `us_nyc_sales/` |
| `korea_seoul` | Seoul | Open (KOGL Type 1) | Leases: https://data.seoul.go.kr/dataList/OA-21276/F/1/datasetView.do ; Sales: https://rt.molit.go.kr/pt/xls/xls.do (2006-2023) and Seoul RTMS OA-21275 | `kr_seoul_leases/`, `kr_seoul_rtms/`, `kr_molit_seoul_export/` |
| `sg_hdb` | Singapore (public) | Open (SG ODL v1.0) | https://data.gov.sg (resale prices `d_8b84c4ee58e3cfc0ece0d773c8ca6abc`; renting-out approvals `d_c9f57187485a850908655db0e8cfe651`) | `sg_hdb/raw/`, `sg_hdb_20261114/raw/` |
| `sg_ura` | Singapore (private) | **Registration** (URA API key) | https://eservice.ura.gov.sg/maps/api/ | `sg_ura_20261115/raw/` |
| `ae_dubai` | Dubai | Open (DLD / public mirrors) | Official portal: https://dubailand.gov.ae/en/open-data/real-estate-data/ ; Public mirrors: https://huggingface.co/datasets/dubairealestatedata/dubai-real-estate-sales-transactions and https://github.com/dataengineergaurav/rental-market-dynamics-dubai | `ae_dubai/raw/ejari_20261115/` |
| `us_ahs` | United States | Open (public domain) | https://www2.census.gov/programs-surveys/ahs/ (1985-2023 PUFs and case histories) | `us_census_ahs/raw/` |
| `iceland_hms` | Iceland | Open (HMS attribution; LMI map terms open) | Purchases: https://hms.is/gogn-og-maelabord/grunngogntilnidurhals/kaupskra-fasteigna ; Leases: https://hms.is/gogn-og-maelabord/grunngogntilnidurhals/leiguskra-thinglystra-leigusamninga-ibudarhusnaedis | `is_hms_kaupskra/`, `is_hms_kaupskra_20261114/` |
| `slovenia_gurs_etn` | Slovenia | Open (CC BY 4.0) | https://ipi.eprostor.gov.si/jgp/ | `si_gurs_etn/raw/` |
| `hist_paris_amsterdam` | Paris & Amsterdam | Open (Korevaar CC BY 4.0) | https://sites.google.com/view/matthijskorevaar/data ; Mendeley Data https://doi.org/10.17632/db9nz3yhdr.1 | `worldwide_rent_price_20261113/raw/RP258/`, `korevaar_reaching_for_yield/raw/` |
| `us_sec_absee` | United States (CMBS Multifamily) | Open (SEC EDGAR, contact `User-Agent` required) | https://efts.sec.gov/LATEST/search-index (`ABS-EE`, `EX-102` XML asset tapes across all 327 CMBS trusts, 2016-2026) | `us_sec_absee/raw/` |

### Tier 2: Household and Landlord Surveys on the Same Dwelling (19 Datasets, Appendix Table A.3)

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

### Tier 3: Area Aggregates and Spatial Grids (24 Datasets, Appendix Table A.4)

| Slug | Market | Access & Conditions | Official Download / Portal Link(s) | Raw Folder |
|---|---|---|---|---|
| `anz_area_nsw` | Australia (NSW) | Open (CC BY 4.0 / VG CC BY-NC-ND 4.0) | Bonds: https://www.nsw.gov.au/housing-and-construction/rental-forms-surveys-and-data/rental-bond-data ; Sales: https://valuation.property.nsw.gov.au/embed/propertySalesInformation | `au_nsw/raw/` |
| `anz_area_nz` | New Zealand | Open (CC BY 3.0 NZ; confirm HUD sales terms) | Bonds: https://www.tenancy.govt.nz/about-tenancy-services/data-and-statistics/rental-bond-data/ ; Sales: https://www.hud.govt.nz/stats-and-insights/property-and-sales-statistics/about-the-dashboard | `nz_tenancy_bonds/raw/`, `worldwide_rent_price_20261113/raw/RP182/` |
| `anz_area_sa` | Australia (SA) | Open (CC BY) | https://data.sa.gov.au/data/dataset/private-rental-report (Private Rental Report & Valuer-General sales) | `worldwide_rent_price_20261113/raw/RP141/`, `nz_au_more/raw/au_aggregates/` |
| `anz_area_vic` | Australia (Victoria) | Open (CC BY; browser download) | https://discover.data.vic.gov.au/dataset/rental-report-quarterly-moving-annual-rents-by-suburb-and-town and https://www.dffh.vic.gov.au/moving-annual-median-rent-suburb-and-town-june-quarter-2026 | `au_vic_dffh/raw/`, `au_vic_dffh_20261114/raw/` |
| `at_statistik` | Austria | Open (CC BY 4.0) | https://www.statistik.at/statistiken/bevoelkerung-und-soziales/wohnen/wohnkosten (Mikrozensus & Immobilienpreisstatistik) | `at_mikrozensus/raw/`, `worldwide_rent_price_20261113/raw/RP233/` |
| `bg_sofiaplan` | Bulgaria (Sofia) | Open (excluded pending licence confirmation) | https://urbandata.sofia.bg/dataset/property-rental-and-purchase-prices-by-urban-planning-units | `worldwide_rent_price_20261113/raw/RP238/` |
| `ca_cma_statcan_crea` | Canada | Open (StatCan); **CREA consent required to publish HPI results** | StatCan Table 46-10-0092-01: https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=4610009201 ; CREA MLS HPI: https://www.crea.ca/housing-market-stats/mls-home-price-index/hpi-tool/ | `worldwide_rent_price_20261113/raw/RP055/` |
| `fi_statfin` | Finland | Open (CC BY 4.0, cite Statistics Finland) | StatFin PxWeb (`asvu` 13eb & `ashi` 13mu) & Paavo: https://pxdata.stat.fi | `nordic_stats/raw/fi/` |
| `fr_carte_loyers` | France | Open (Licence Ouverte 2.0) | Carte des loyers: https://www.data.gouv.fr/datasets/carte-des-loyers-indicateurs-de-loyers-dannonce-par-commune-en-2024/ ; DVF: https://www.data.gouv.fr/datasets/demandes-de-valeurs-foncieres/ | `fr_dvf/raw/` |
| `germany_rwi_redx` | Germany | Open (RWI-GEO-REDX PUF v17) | Zenodo: https://zenodo.org/records/22654875 ; FDZ Ruhr info: https://www.rwi-essen.de/en/research-advice/further/research-data-center-ruhr-fdz/data-sets/rwi-geo-red | `worldwide_rent_price_20261113/raw/RP262/` |
| `global_grid_liotta` | Worldwide (49 countries) | Open (CC BY 4.0) | Liotta et al. (2022) 1 km grid on Zenodo: https://zenodo.org/records/7086267 | `worldwide_rent_price_20261113/raw/RP219/`, `global_grid/raw/` |
| `hk_rvd` | Hong Kong | Open (non-commercial govt. copyright) | https://www.rvd.gov.hk/en/publications/property_market_statistics.html | `aggregate_intl/raw/hk_rvd/`, `worldwide_rent_price_20261113/raw/RP158/` |
| `ie_rtb_ppr` | Ireland | Open (CC BY 4.0 / PSRA acknowledgement) | RTB/CSO `RIH02`: https://rtb.ie/data-insights/rtb-data-hub/rtb-esri-rent-index-data-set/ ; PSRA PPR: https://www.propertypriceregister.ie/website/npsra/pprweb.nsf/PPRDownloads?OpenForm | `ie_ppr/raw/` |
| `israel_cbs` | Israel | Open (cite CBS) | https://www.cbs.gov.il/en/subjects/Pages/Prices-Indices.aspx (Tables 4.9 and 2.2) | `worldwide_rent_price_20261113/raw/RP164/`, `il_cbs_price_tables_20261114/raw/` |
| `latam_listings` | Argentina / LatAm | Open (Aptologia CC BY 4.0 / TuLugar attribution) | https://aptologia.com/ar/datos-abiertos ; https://tulugar.com/es/datos | `worldwide_rent_price_20261113/raw/RP041/`, `RP038/` |
| `lu_observatoire` | Luxembourg | Open (CC0) | https://data.public.lu/en/datasets/prix-de-vente-des-appartements-par-commune/ and Observatoire de l'Habitat rental tables on https://data.public.lu | `worldwide_rent_price_20261113/raw/RP278/`, `lu_observatoire_20261114/raw/` |
| `national_us_metro` | United States (metros) | Open (public domain) | BLS CPI rent: https://download.bls.gov/pub/time.series/cu/ and https://fred.stlouisfed.org ; FHFA HPI: https://www.fhfa.gov/data/hpi/datasets | `us_cpi_rent_metro/raw/`, `worldwide_rent_price_20261113/raw/RP106/` |
| `no_ssb` | Norway | Open (CC BY 4.0) | Statistics Norway StatBank (rental market survey & dwelling prices): https://www.ssb.no/en/statbank | `nordic_stats/raw/no/` |
| `pt_ine` | Portugal | Open (INE attribution) | INE Portugal (median rent and sale price per m2 by parish/municipality): https://www.ine.pt/xportal/xmain?xpgid=ine_main&xpid=INE | `pt_ine_local/raw/` |
| `spain_area` | Spain | Open (cite MIVAU / INE / INCASOL) | SERPAVI: https://www.mivau.gob.es/vivienda/alquila-bien-es-tu-derecho/serpavi ; MIVAU Valor Tasado: https://apps.fomento.gob.es/BoletinOnline2/sedal/35103500.XLS ; INE: https://www.ine.es | `es_serpavi/raw/`, `es_catalonia_rents/raw/`, `es_mivau_valor_tasado/raw/` |
| `us_acs_puma` | United States (PUMAs) | Open (public domain) | ACS PUMS (2000-2024): https://www2.census.gov/programs-surveys/acs/data/pums/ ; Decennial PUMS (1980-2000): https://www.census.gov/programs-surveys/acs/microdata/access.html | `us_census_acs_pums/raw/`, `us_census_decennial_pums/raw/` |
| `us_safmr_uad_zip` | United States (ZCTAs) | Open (public domain; history via browser) | HUD SAFMR: https://www.huduser.gov/portal/datasets/fmr/smallarea/index.html ; FHFA UAD: https://www.fhfa.gov/data/uad-aggregate-statistics | `us_indices/raw/hud_safmr/`, `us_indices/raw/fhfa_uad_aggregates/` |
| `us_sf_rentboard` | United States (San Francisco) | Open (ODC PDDL) | DataSF Rent Board Inventory: https://data.sf.gov/d/gdc7-dmcn ; Assessor Secured Roll: https://data.sf.gov/d/wv5m-vpq2 | `us_sf_rentboard_inventory/raw/`, `us_ca_sf_assessor_roll/raw/` |
| `us_zillow_metro` | United States (metros) | Open (academic non-commercial, cite Zillow) | Zillow ZORI & ZHVI: https://www.zillow.com/research/data/ ; HUD FMR: https://www.huduser.gov/portal/datasets/fmr.html | `us_zillow_20261114/raw/`, `worldwide_rent_price_20261113/raw/RP114/` |

---

## 3. Auxiliary Open Downloads (Mechanism & Robustness Supplements)

| Dataset | Market | Access | Official Download / Portal Link(s) | Raw Folder |
|---|---|---|---|---|
| NYCHVS 2021 & 2023 PUFs | New York City | Open (NYC HPD) | https://www.nyc.gov/assets/hpd/data/ (`{allunits,occupied,vacant}_puf_{21,23}.csv`; rents, owner costs, rent regulation, physical condition; no self-reported value column in 2021+ redesign) | `nyc_hvs/raw/` |
| US HUD LIHTC Public Database | United States | Open (public domain) | https://lihtc.huduser.gov/ (`lihtcpub.zip`) | `us_hud_lihtc/raw/` |
| Statistics Denmark StatBank | Denmark | Open (StatBank API) | https://api.statbank.dk/v1/data (`EJEN5`, `HUS1`, `EJEN77`, `EJEN88`; regional rent and sale-price indices 2021Q1-2026Q3) | `dk_statbank/raw/` |
| German BORIS Land Values | Germany (Berlin & NRW) | Open (dl-zero-de/2.0) | Berlin WFS 2025: https://gdi.berlin.de/services/wfs/brw2025 ; NRW OpenGeodata: https://www.opengeodata.nrw.de/produkte/infrastruktur_bauen_wohnen/boris/BRW/BRW_EPSG25832_Shape.zip | `de_boris/raw/` |
| India MoSPI NSS 76, HCES 2023-24 & NSS 77 AIDIS | India (~650 districts) | **Registration** (MoSPI NADA) | https://microdata.gov.in/NADA/index.php/catalog (`catalog/153` NSS 76 2018 rents; `catalog/237` HCES 2023-24; `catalog/156` NSS 77 AIDIS June 2018 structure + homestead land values) | `in_mospi/raw/` |
