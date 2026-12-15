# Do House Prices and Rents Measure the Same Housing Services? - Replication Package

**Authors:** Francesco Nicolai (BI Norwegian Business School) and Simona Risteska (Warwick Business School)  
**Manuscript:** `paper/Do_House_Prices_Measure_Housing_Services.tex` (`paper/Do_House_Prices_Measure_Housing_Services.pdf`, December 2026)

Self-contained replication package for Tables 1-15, Appendix Tables A.1-C.6, Figures 1-5, Appendix Figure A.1, and all empirical statistics in the paper. All analysis, consequences, and exhibit scripts outside Stage 1 (`build/`) and Figure A.1 are written in **R**.

![Global Data Coverage by Tier](paper/figures/figureA1_data_coverage_map.png)

If you know of additional rent-and-price datasets (especially unit-level registers, household surveys, or sub-national area panels) that you would suggest adding to this database, please email [Francesco Nicolai](mailto:francesco.nicolai@bi.no) (`francesco.nicolai@bi.no`) or [Simona Risteska](mailto:simona.risteska@wbs.ac.uk) (`simona.risteska@wbs.ac.uk`).

---

## 1. How to Obtain the Data

**No confidential or restricted microdata are stored in this repository.** Every dataset falls into one of three access categories: **Open** (direct public download, no account), **Registration** (free academic/public account; microdata may not be redistributed), or **Licence** (signed safeguarded or institutional licence; only aggregate outputs may be published). Full URLs, release vintages, and exact folder names under `HPM_RAW` for all datasets are listed in [DATA.md](DATA.md) and [build/README.md](build/README.md).

### A. What Runs Immediately Without External Downloads

The repository ships all non-confidential aggregate outputs in `out/` (`ALL_STD.csv`, `REGISTRY_TABLE.csv`, `out/upstream/`, and `out/consequences/`). Without downloading any raw microdata, you can immediately regenerate the global and Section 7 LaTeX tables, Figures 2--3, and compile the full manuscript PDF:

```bash
Rscript code/04_exhibits/02_figure2_global_forward.R
Rscript code/04_exhibits/03_figure3_scale_ladder.R
Rscript code/04_exhibits/05_export_journal_tables.R
Rscript code/04_exhibits/06_export_consequences_tables.R
Rscript code/run_all.R --stage=paper
python check_paper_sync.py
```

### B. England and Wales Core and Auxiliary Data (Sections 3--6 & 7)

| Dataset | Access | Where and How to Obtain | Target Directory / Env Var |
|---|---|---|---|
| **Zoopla Property Listings** (`uk-listings-2013to2021`, 9.7M rows) | **Licence** (CDRC / UBDC safeguarded) | Apply for academic access via https://data.cdrc.ac.uk or https://www.ubdc.ac.uk (request the `uk-listings-2013to2021` "New Specification" release). Redistribution is prohibited. | `HPM_ZOOPLA_RAW` (139 CSV chunks) |
| **HM Land Registry Price Paid Data** (1995--2026) | **Open** (OGL v3) | Direct download of `pp-complete.csv` at https://www.gov.uk/government/statistical-data-sets/price-paid-data-downloads. | `$HPM_RAW/gb_ppd_publication_vintages/` |
| **Domestic EPCs & Recommendations** (2008--2026) | **Registration** (free GOV.UK account, OGL v3) | Bulk download via https://get-energy-performance-data.communities.gov.uk/. | `$HPM_RAW/gb_epc_bulk/` |
| **UBDC PPD-UPRN & EPC-UPRN Lookups** | **Registration** (free UBDC account, OGL v3) | Download "Price Paid Data to UPRN Lookup" and "EPC / UPRN Lookup Data" at https://www.ubdc.ac.uk. | `$HPM_RAW/gb_ubdc_uprn_lookups/` |
| **UK Household Surveys** (WAS, EHS/EHCS/MVS, BHPS/UKHLS, EPLS, PLS, UKTUS) | **Registration** (free UK Data Service EUL) | Register at https://ukdataservice.ac.uk and download End User Licence studies: `SN 7215` (WAS), `SN 6614` (Understanding Society/BHPS), `SN 9435` (EPLS 2024), `SN 7114` (PLS 2010), `SN 8128` (UKTUS), and EHS/EHCS/MVS (`SN 6101-6106`, `6449`, `6612`, `6804`, `7801`, `8009`, `8669`, `9314`, `9315`, `9441`, `9442`, `9593`). | `$HPM_RAW/uk_ukds/raw/` |
| **HMLR Registered Leases, CCOD & OCOD** | **Registration** (free HMLR Direct Use account) | Register at https://use-land-property-data.service.gov.uk/ for Registered Leases, Commercial & Corporate Ownership (CCOD), and Overseas Companies Ownership (OCOD). | `$HPM_RAW/uk_extra/raw/` |
| **Verisk UKBuildings** (Ed. 19) | **Licence** (EDINA Digimap) | Academic subscribers download 31 BNG tiles covering England and Wales via https://digimap.edina.ac.uk. | `$HPM_RAW/gb_verisk_ukbuildings/` |
| **Property-Level Council Tax Bands** (318 councils) | **Public lookups / FOI** | Compiled from official VOA/council public band lookups and FOI disclosures; aggregate VOA CTSOP 1.1 band counts are open at https://www.gov.uk/government/collections/valuation-office-agency-council-tax-statistics. | `HPM_CTBANDS` |
| **Open UK Geography & Macro Series** (ONSPD, Census 2021, ASHE, INSPIRE, UK HPI, ONS PIPR) | **Open** (OGL v3) | https://geoportal.statistics.gov.uk, https://www.nomisweb.co.uk, https://use-land-property-data.service.gov.uk/, https://www.gov.uk/government/statistical-data-sets/uk-house-price-index-data-downloads. | See [DATA.md](DATA.md#1-england-and-wales-core-and-auxiliary-sources) |

### C. Global 52-Dataset Corpus (64 Countries, Sections 4.3, 5 & 6)

- **Open public portals (no account required):** Taiwan PLVR (`plvr.land.moi.gov.tw`), NYC FirstMover + DOF Rolling Sales, Seoul RTMS (`data.seoul.go.kr`, `rt.molit.go.kr`), Singapore HDB (`data.gov.sg`), Dubai DLD/Ejari, US AHS (`www2.census.gov/programs-surveys/ahs/`), US BLS CE, US Census RHFS, US Federal Reserve SCF, US SEC EDGAR ABS-EE CMBS (`efts.sec.gov`), Italy SHIW (`bancaditalia.it`), Mexico ENVI/ENFIH (`inegi.org.mx`), Colombia DANE ECV (`microdatos.dane.gov.co`), Uruguay ECH/EFHU, Georgia IHS (`geostat.ge`), historical Paris & Amsterdam (Korevaar CC BY 4.0), and open national registers/grids in Australia (NSW/SA/Vic), New Zealand, Finland, France, Germany, Hong Kong, Ireland, Israel, Japan (MLIT ReinfoLib + e-Stat HLS), Luxembourg, Norway, Portugal, Spain, and the 160-city global grid.
- **Free registration portals:** US PSID (`simba.isr.umich.edu`), Singapore URA API (`eservice.ura.gov.sg`), Spain EFF (`bde.es`), Chile EFH (`efhweb.cl`), Indonesia IFLS (`rand.org`), South Africa NIDS (`datafirst.uct.ac.za`), India MoSPI NSS 76 & NSS 77 AIDIS (`microdata.gov.in`), and World Bank Microdata surveys for Bulgaria, Gambia, Kenya, Kyrgyz Republic, Malawi, Myanmar, Nigeria, Palestine, and Tajikistan (`microdata.worldbank.org`).
- **Standardized corpus scope (52 headline vs. 62 adapters; 59 in public `ALL_STD.csv`):** The standardized engine has 62 adapters (`build/std/adapters/`). Ten are excluded from the 52-dataset residential headline corpus for documented data-quality, scope, or licence reasons (`iceland_hms` benefit-selected leases and unconfirmed LMI boundary terms; `slovenia_gurs_etn` under-reported rents and weak IV; `us_sec_absee` commercial CMBS used in Section 6.4 only; `ca_cma_statcan_crea` CREA consent requirement; `bg_sofiaplan` pending licence confirmation; and five flagged/index-only area series `national_us_metro`, `anz_area_vic`, `at_statistik`, `us_safmr_uad_zip`, `us_zillow_metro`). Derived estimates for the three licence-restricted or unconfirmed datasets (`ca_cma_statcan_crea`, `bg_sofiaplan`, and `iceland_hms`) are omitted from all public output CSVs in `out/` (59 datasets published in `out/ALL_STD.csv`). See [DATA.md Section 2.4](DATA.md#24-why-10-of-the-62-standardized-datasets-are-excluded-from-the-52-dataset-headline-corpus) for full details.
- **Exact URLs, dataset slugs, and folder paths for every single source** are documented in [DATA.md](DATA.md).

### D. Section 7 US Consequences Data

- **US Census AHS (1985--2023 National & 1998--2011 Metropolitan PUFs):** Open at https://www2.census.gov/programs-surveys/ahs/ (`$HPM_RAW/us_census_ahs/raw/`).
- **US Census ACS 5-year PUMS (2010--14, 2020--24) & Decennial Census PUMS (1980, 1990, 2000):** Open at https://www2.census.gov/programs-surveys/acs/data/pums/ and IPUMS/Census (`$HPM_RAW/us_census_acs/`, `$HPM_RAW/us_census_decennial_pums/`).
- **US BEA NIPA Table 7.12 (Owner-Occupied Imputed Rent):** Open at https://apps.bea.gov and https://fred.stlouisfed.org/series/DOWNRC1A027NBEA.
- **Federal Reserve SCF (2004--2022) & NBER TAXSIM 35:** Open at https://www.federalreserve.gov/econres/scfindex.htm and https://taxsim.nber.org/taxsim35/.
- **Saiz (2010) Land Unavailability & WRLURI:** Open replication archive (`$HPM_RAW/us_saiz_supply/raw/saiz_supply.dta`).

---

## 2. Quick Start and Environment Setup

All scripts read external data directories from environment variables so no local paths or credentials are hardcoded. Set these variables in your shell (or in a local `.Rprofile` inside `replication_package/`) before running.

### macOS / Linux (`bash` / `zsh`)

```bash
export HPM_RAW="/path/to/Housing_Data"
export HPM_ZOOPLA_RAW="/path/to/Zoopla/Dataset"
export HPM_LINK="/path/to/LISTING_TRANSACTION_MECHANISMS_20261031"
export HPM_BUILT="/path/to/HOUSING_YIELDS_20261104/data"
export HPM_STD="/path/to/STD_20261114/records"
export HPM_CTBANDS="/path/to/combined_council_tax_bands.parquet"

# Optional compute overrides (defaults work out of the box)
export HPM_THREADS=8
export HPM_DUCKDB_THREADS=12
export HPM_DUCKDB_MEM="16GB"
export HPM_PYTHON="python3"
```

### Windows (`PowerShell`)

```powershell
$env:HPM_RAW        = "D:\Housing Data"
$env:HPM_ZOOPLA_RAW = "C:\Path\To\Zoopla\Dataset"
$env:HPM_LINK       = "D:\Housing Analysis\LISTING_TRANSACTION_MECHANISMS_20261031"
$env:HPM_BUILT      = "D:\Housing Analysis\HOUSING_YIELDS_20261104\data"
$env:HPM_STD        = "D:\Housing Analysis\STD_20261114\records"
$env:HPM_CTBANDS    = "C:\Path\To\council-tax-bands-ew\combined_council_tax_bands.parquet"

# Optional compute overrides
$env:HPM_THREADS        = "8"
$env:HPM_DUCKDB_THREADS = "12"
$env:HPM_DUCKDB_MEM     = "16GB"
$env:HPM_PYTHON         = "py"
```

### Execution Order

Run all commands from the `replication_package/` root directory:

1. **Obtain raw data and build analysis Parquet panels (Python).** Follow [build/README.md](build/README.md) for exact release versions (including the UBDC/CDRC Zoopla `uk-listings-2013to2021` release) and [DATA.md](DATA.md) for download URLs across all 62 standardized global datasets (52 in the headline corpus). Then build and verify:
   ```bash
   python build/run_build.py --dry-run      # preview raw-to-built steps
   python build/run_build.py --stage=all    # build England & Wales + 62 standardized datasets
   python build/verify_build.py             # verify row counts & means against build/DATA_MANIFEST.md
   ```
2. **Run core empirical analyses, generate all figures and tables, and compile the PDF (R + LaTeX).**
   ```bash
   Rscript code/run_all.R --dry-run            # preview execution plan
   Rscript code/run_all.R                      # default: analysis + exhibits + paper PDF (~5 min)
   Rscript code/run_all.R --stage=analysis     # Stage 2: 17 R scripts (Sections 3-6, App A-C)
   Rscript code/run_all.R --stage=consequences # Stage 3: 17 R Section 7 scripts (plus 2 TAXSIM scripts)
   Rscript code/run_all.R --stage=exhibits     # Stage 4: Figures 1-5 + all LaTeX tables
   Rscript code/run_all.R --stage=paper        # Stage 5: compile paper PDF (pdflatex + bibtex)
   ```
   Add `--skip-existing` to resume after completed steps, or `--from=N` to start at step `N`. Each step executes in a fresh process and logs to `logs/<stage>_<script>.log`.
3. **Verify synchronization with the manuscript.**
   ```bash
   python check_paper_sync.py
   ```

---

## 3. Computational Environment, Hardware, and Runtimes

- **Reference machine:** Microsoft Windows 11 Enterprise (`10.0.26200`), 13th Gen Intel Core i9-13900H (14 cores, 20 threads), 96 GB RAM (configurable down to 16-32 GB via `HPM_DUCKDB_MEM`), ~35 GB disk space for built Parquet stores (`HPM_BUILT` ~10 GB, `HPM_STD` ~2.9 GB, `HPM_CTBANDS` ~1.2 GB, plus DuckDB spill space).
- **R version:** R 4.5.3 (`2026-03-11 ucrt`). Verified package versions:
  `arrow` (26.0.1), `bit64` (4.6.0.1), `collapse` (2.1.7), `data.table` (1.18.2.1), `DBI` (1.3.0), `digest`, `duckdb` (1.5.4.2), `fixest` (0.14.0), `ggplot2` (4.0.2), `haven`, `jsonlite` (2.0.0), `patchwork`, `readxl`, `scales` (1.4.0).
  ```r
  install.packages(c("arrow", "bit64", "collapse", "data.table", "DBI", "digest", "duckdb", "fixest", "ggplot2", "haven", "jsonlite", "patchwork", "readxl", "scales"))
  ```
- **Python version:** Python 3.12.8 (Python >= 3.11 required for Stage 1 `build/` only). Install dependencies with `pip install -r requirements.txt`.
- **LaTeX:** MiKTeX 24.1 (`pdflatex` 4.18 + `bibtex`); TeX Live 2024+ on macOS/Linux works identically.
- **Verified runtimes (reference machine):**
  - Default `Rscript code/run_all.R` (Stage 2 `analysis` 17 R scripts + Stage 4 `exhibits` 6 R scripts + Stage 5 `paper` PDF): **4.3 minutes** (`257s`, 0 warnings, 0 overfull boxes).
  - Stage 3 (`consequences`, 17 R scripts): ~15 minutes total from raw/built inputs.
  - Stage 1 (`build`, Python raw-to-built pipeline): ~30-60 minutes from raw CSVs.

### Environment Variable Reference (`code/00_config.R` and `code/00_config.py`)

| Variable | Default | Purpose |
|---|---|---|
| `HPM_RAW` | `D:/Housing Data` | Raw source downloads |
| `HPM_ZOOPLA_RAW` | `Dropbox/Work/Datasets/Zoopla/Dataset` | Raw Zoopla 139 CSV chunks (safeguarded) |
| `HPM_LINK` | `D:/Housing Analysis/LISTING_TRANSACTION_MECHANISMS_20261031` | Frozen listing-to-UPRN linkage directory |
| `HPM_BUILT` | `D:/Housing Analysis/HOUSING_YIELDS_20261104/data` | Built England and Wales Parquet files |
| `HPM_STD` | `D:/Housing Analysis/STD_20261114/records` | Standardized engine Parquet records (62 files) |
| `HPM_CTBANDS` | `../council-tax-bands-ew/combined_council_tax_bands.parquet` | Property-level England and Wales Council Tax bands |
| `HPM_THREADS` | `min(8, cores - 2)` | `data.table`, `fixest`, and `collapse` threads |
| `HPM_DUCKDB_THREADS` | `min(12, cores)` | DuckDB worker threads |
| `HPM_DUCKDB_MEM` | `16GB` | DuckDB memory limit |
| `HPM_PYTHON` | `py` (Win) / `python3` | Python executable for Stage 1 (`build/`) |

---

## 4. Exhibit-to-Script Mapping

### Main Paper (15 Tables, 5 Figures)

| Exhibit | Label | Title | Analysis Script(s) | Exhibit Script |
|---|---|---|---|---|
| Table 1 | `tab:uk_sumstats` | Summary statistics for England and Wales | `02_analysis/05_summary_stats.R` | `04_exhibits/05_export_journal_tables.R` |
| Table 2 | `tab:uk_var_decomp` | Variance decomposition of log prices and log rents | `02_analysis/09_variance_decomp.R` | `04_exhibits/05_export_journal_tables.R` |
| Figure 1 | `fig:uk_binscatter` | Residualised log asking rent and permanent log sale price | `04_exhibits/01_figure1_uk_binscatter.R` | `paper/figures/figure1_uk_binscatter.pdf` |
| Table 3 | `tab:uk_main` | Same-home rent-to-value elasticity in England and Wales | `02_analysis/02_gb_headline.R`, `04_ctband_iv.R`, `11_main_results_global.R` | `04_exhibits/05_export_journal_tables.R` |
| Figure 2 | `fig:global_forward` | Rent-to-value elasticity across global markets and rent concepts | `02_analysis/03_std_engine_summary.R`, `11_main_results_global.R` | `04_exhibits/02_figure2_global_forward.R` |
| Table 4 | `tab:global_common` | Forward rent-to-value elasticity across global markets and rent concepts | `02_analysis/03_std_engine_summary.R`, `11_main_results_global.R` | `04_exhibits/05_export_journal_tables.R` |
| Table 5 | `tab:uk_bothway` | Dwelling-level forward and reverse IV elasticities | `02_analysis/02_gb_headline.R`, `11_main_results_global.R` | `04_exhibits/05_export_journal_tables.R` |
| Figure 3 | `fig:scale_ladder` | Shared permanent variance across spatial scales | `02_analysis/12_micro_scale_ladders.R` | `04_exhibits/03_figure3_scale_ladder.R` |
| Table 6 | `tab:scale_ladder` | Shared permanent variance across spatial scales | `02_analysis/11_main_results_global.R`, `12_micro_scale_ladders.R` | `04_exhibits/05_export_journal_tables.R` |
| Table 7 | `tab:dynamics` | Cross-sectional levels versus multi-year changes | `02_analysis/10_uk_gradient_within.R`, `11_main_results_global.R` | `04_exhibits/05_export_journal_tables.R` |
| Figure 4 | `fig:appreciation` | Post-purchase price appreciation and permanent sale price | `02_analysis/13_mechanisms_uk.R` | `04_exhibits/04_figures4_5_mechanisms.R` |
| Table 8 | `tab:mech_usercost` | User-cost channels: appreciation, duration, risk, and buyer finance | `02_analysis/13_mechanisms_uk.R`, `14_mechanisms_intl_surveys.R` | `04_exhibits/05_export_journal_tables.R` |
| Table 9 | `tab:mech_sorting` | Household sorting, clientele segmentation, and marginal price setting | `02_analysis/13_mechanisms_uk.R`, `14_mechanisms_intl_surveys.R` | `04_exhibits/05_export_journal_tables.R` |
| Figure 5 | `fig:passthrough` | Repeat-sale purchase price pass-through by buyer type | `02_analysis/13_mechanisms_uk.R` | `04_exhibits/04_figures4_5_mechanisms.R` |
| Table 10 | `tab:mech_attributes` | Capitalisation of physical attributes into prices and rents | `02_analysis/13_mechanisms_uk.R` | `04_exhibits/05_export_journal_tables.R` |
| Table 11 | `tab:mech_summary` | Accounting for the within-neighbourhood rent-to-value wedge | `02_analysis/13_mechanisms_uk.R`, `14_mechanisms_intl_surveys.R` | Summary of Section 6 |
| Table 12 | `tab:cons_na` | Imputed rent accuracy, the US BEA rule, and owner consumption shares | `03_consequences/01..05_*.R` | `04_exhibits/06_export_consequences_tables.R` |
| Table 13 | `tab:cons_tax` | Property tax elasticity with respect to value and market rent | `03_consequences/06..11b_*.R` | `04_exhibits/06_export_consequences_tables.R` |
| Table 14 | `tab:cons_returns` | Valuation ratios and pecuniary housing returns across wealth | `03_consequences/12_valuation_tiers.R`, `13_was_housing_returns.R` | `04_exhibits/06_export_consequences_tables.R` |
| Table 15 | `tab:cons_cities` | Cross-city quality-of-life and housing-supply estimates | `03_consequences/14..16b_*.R` | `04_exhibits/06_export_consequences_tables.R` |

### Appendix (17 Tables)

| Exhibit | Label | Title | Script(s) |
|---|---|---|---|
| Tables A.1-A.4 | `tab:app_uk`, `tab:app_tier1..3` | Data source inventories (UK and global Tiers 1-3) | `02_analysis/01_data_audit.R`, `DATA.md` |
| Table A.5 | `tab:app_sumstats` | Detailed summary statistics for England and Wales | `02_analysis/05_summary_stats.R` |
| Table A.6 | `tab:app_balance` | Sample balance across England and Wales linkage stages | `02_analysis/06_sample_balance.R` |
| Table B.1 | `tab:app_uk_val` | Validation on common samples, standard lets, and paid rents | `02_analysis/02_gb_headline.R`, `04_ctband_iv.R`, `08_nonlinear_single_index.R`, `11_main_results_global.R` |
| Table B.2 | `tab:app_selection` | Sample selection robustness in England and Wales | `02_analysis/07_selection_robustness.R` |
| Table B.3 | `tab:app_global_full` | Tier 2 survey and Tier 3 area headline estimates | `02_analysis/03_std_engine_summary.R`, `11_main_results_global.R` |
| Table B.4 | `tab:app_scale_full` | Micro-to-aggregate spatial scale ladders (Tier 1 and Tier 2) | `02_analysis/12_micro_scale_ladders.R` |
| Table B.5 | `tab:app_area_scale` | Spatial scale ladders in micro-backed and contract-rent area panels | `02_analysis/11_main_results_global.R` |
| Table C.1 | `tab:app_condition` | Physical condition, repair works, building traits, and cadastral plot controls | `02_analysis/13_mechanisms_uk.R` |
| Table C.2 | `tab:uk_quintiles` | Rent-to-value elasticity across the house-price distribution | `02_analysis/10_uk_gradient_within.R` |
| Table C.3 | `tab:app_costs_landlords` | Landlord operating costs and corporate landlord tests | `02_analysis/13_mechanisms_uk.R`, `14_mechanisms_intl_surveys.R` |
| Table C.4 | `tab:app_usercost` | Appreciation, systematic risk, lease horizon, and buyer finance tests | `02_analysis/13_mechanisms_uk.R`, `14_mechanisms_intl_surveys.R` |
| Table C.5 | `tab:app_sorting_pricing` | Household sorting, clientele segmentation, and marginal price setting | `02_analysis/13_mechanisms_uk.R`, `14_mechanisms_intl_surveys.R` |
| Table C.6 | `tab:app_qol_cities` | US city quality-of-life rankings under pooled housing costs vs. contract rents | `03_consequences/14_us_albouy_qol.R` -> `04_exhibits/06_export_consequences_tables.R` |

---

## 5. Directory Layout

```text
replication_package/
|-- README.md                 # This guide
|-- DATA.md                   # Complete UK and global (Tiers 1-3) Data Availability table with URLs
|-- requirements.txt          # Python dependencies (Stage 1 build/ only)
|-- check_paper_sync.py       # Verifies figures and table fragments against the manuscript
|-- build/                    # Stage 1 (Python): data acquisition, linking, and panel construction
|   |-- README.md             # Data Availability Statement (exact Zoopla/PPD/EPC/UKDS versions) & build guide
|   |-- DATA_MANIFEST.md      # Exact row counts, file sizes, and benchmark summary stats
|   |-- LINKING.md            # Dwelling-level UPRN linkage rules and international definitions
|   |-- run_build.py          # Master build driver (--stage=gb|std|all, --dry-run, --force)
|   |-- verify_build.py       # Verifies local HPM_BUILT, HPM_STD, and HPM_CTBANDS vs. DATA_MANIFEST.md
|   |-- gb_build/             # England & Wales + auxiliary Parquet builders (01..21)
|   |-- std/                  # Standardized global engine (engine.py, SPEC.md, 62 adapters)
|   `-- upstream/             # Upstream intermediate CSV producers (01..23 -> out/upstream/)
|-- paper/
|   |-- Do_House_Prices_Measure_Housing_Services.{tex,pdf}
|   |-- refs.bib, chadstyle.sty, aernobold.{bst,sty}
|   |-- figures/              # Generated Figures 1-5 (.pdf, .png)
|   `-- tables/               # Generated LaTeX table fragments (.tex)
|-- out/                      # Non-confidential aggregate summary CSVs
|-- logs/                     # Per-step execution logs + run_all_timing.csv
`-- code/
    |-- 00_config.R           # Central R paths, thread/memory settings, deterministic seed
    |-- 00_config.py          # Central Python paths and seed
    |-- run_all.R             # Staged master driver (--stage=build|analysis|consequences|exhibits|paper|all)
    |-- lib/                  # helpers.R (IV, Bayesian bootstrap, LaTeX writer), paperfig.R (Okabe-Ito theme)
    |-- 02_analysis/          # Stage 2 (R): 17 empirical analysis scripts (Sections 3-6 & App A-C)
    |-- 03_consequences/      # Stage 3 (R): Section 7 Economic Consequences scripts + helpers
    `-- 04_exhibits/          # Stage 4 (R): Figures 1-5 and LaTeX table fragment exporters
```
