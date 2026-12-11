# Do House Prices Measure Housing Services? - Replication Package

**Authors:** Francesco Nicolai (BI Norwegian Business School) and Simona Risteska (Warwick Business School)  
**Manuscript:** `paper/Do_House_Prices_Measure_Housing_Services.tex` (`paper/Do_House_Prices_Measure_Housing_Services.pdf`, December 2026)

Self-contained replication package for Tables 1-15, Appendix Tables A.1-C.6, Figures 1-5, and all empirical statistics in the paper.

## 1. Quick Start

The core analysis and exhibit pipeline uses R (`data.table`, `fixest`, `arrow`, `duckdb`, `collapse`, `ggplot2`) over built Parquet files and the standardized engine ledger; raw-to-built construction (`Stage 1`) and Section 7 economic-consequences microdata scripts (`Stage 3`) use Python. Run `code/run_all.R` from `replication_package/`:

```bash
Rscript code/run_all.R --dry-run            # Preview execution plan
Rscript code/run_all.R                      # Default: analysis + exhibits + paper PDF
Rscript code/run_all.R --stage=build        # Stage 1: raw-to-built Python pipeline
Rscript code/run_all.R --stage=analysis     # Stage 2: R analyses (Sections 3-6, App A-C)
Rscript code/run_all.R --stage=consequences # Stage 3: Python Section 7 Consequences
Rscript code/run_all.R --stage=exhibits     # Stage 4: Figures 1-5 + all LaTeX tables
Rscript code/run_all.R --stage=paper        # Stage 5: compile paper PDF
python check_paper_sync.py                  # Verify figures & table fragments vs. manuscript
```

Add `--skip-existing` to resume after completed steps, or `--from=N` to start at step `N`. All paths and compute limits are centralized in `code/00_config.R` and `code/00_config.py` and can be overridden via environment variables or `.Rprofile`.

## 2. Data Sources and Included Outputs

See [DATA.md](DATA.md) for download URLs, folder locations, licences, and publication conditions for all England and Wales sources and all 48 standardized global datasets across Tiers 1-3.

- **No restricted unit-record microdata are stored in this package.** Safeguarded or registration-gated files (CDRC/Zoopla, UKDS EUL surveys, Digimap Verisk UKBuildings, HMLR Registered Leases/CCOD/OCOD, property-level Council Tax bands, and gated international surveys) must be obtained under their respective licences and placed in the directories pointed to by `HPM_RAW`, `HPM_BUILT`, `HPM_STD`, and `HPM_CTBANDS`.
- **Included non-confidential aggregate outputs (`out/`):** `out/ALL_STD.csv` (standardized engine aggregate ledger), `out/REGISTRY_TABLE.csv` (dataset metadata), `out/upstream/` (non-confidential aggregate summary CSVs produced by auxiliary Python scripts), and `out/consequences/` (Section 7 aggregate summary CSVs produced by `code/03_consequences/`).

## 3. Computational Environment and Configuration

- **Reference machine:** Windows 11 Enterprise, R 4.5.3 (`2026-03-11 ucrt`), Python 3.12+, MiKTeX (`pdflatex` + `bibtex`).
- **R packages:** `arrow`, `bit64`, `collapse`, `data.table`, `DBI`, `duckdb`, `fixest`, `ggplot2`, `jsonlite`, `scales`.
- **Python packages:** see `requirements.txt` (`duckdb`, `numpy`, `pandas`, `pyarrow`, `pyfixest`, `scipy`, `statsmodels`, `openpyxl`, `pyyaml`).

```r
install.packages(c("arrow", "bit64", "collapse", "data.table", "DBI", "duckdb", "fixest", "ggplot2", "jsonlite", "scales"))
```

| Env Variable (`code/00_config.R` & `00_config.py`) | Default | Purpose |
|---|---|---|
| `HPM_RAW` | `D:/Housing Data` | Raw source downloads |
| `HPM_BUILT` | `D:/Housing Analysis/HOUSING_YIELDS_20261104/data` | Built England and Wales Parquet files |
| `HPM_STD` | `D:/Housing Analysis/STD_20261114/records` | Standardized engine Parquet records |
| `HPM_CTBANDS` | `../council-tax-bands-ew/combined_council_tax_bands.parquet` | Property-level Council Tax bands Parquet |
| `HPM_THREADS` | `min(8, cores - 2)` | `data.table`, `fixest`, and `collapse` threads |
| `HPM_DUCKDB_THREADS` | `min(12, cores)` | DuckDB worker threads |
| `HPM_DUCKDB_MEM` | `16GB` | DuckDB memory limit |
| `HPM_PYTHON` | `py` (Win) / `python3` | Python executable for Stages 1 and 3 |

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
| Table 12 | `tab:cons_na` | Imputed rent accuracy, the US BEA rule, and owner consumption shares | `03_consequences/01..05_*.py` | `04_exhibits/06_export_consequences_tables.R` |
| Table 13 | `tab:cons_tax` | Property tax elasticity with respect to value and market rent | `03_consequences/06..11_*.py` | `04_exhibits/06_export_consequences_tables.R` |
| Table 14 | `tab:cons_returns` | Valuation ratios and pecuniary housing returns across wealth | `03_consequences/12_valuation_tiers.py`, `13_was_housing_returns.py` | `04_exhibits/06_export_consequences_tables.R` |
| Table 15 | `tab:cons_cities` | Cross-city quality-of-life and housing-supply estimates | `03_consequences/14..16_*.py` | `04_exhibits/06_export_consequences_tables.R` |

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
| Table C.6 | `tab:app_qol_cities` | US city quality-of-life rankings under pooled housing costs vs. contract rents | `03_consequences/14_us_albouy_qol.py` -> `04_exhibits/06_export_consequences_tables.R` |

## 5. Directory Layout

```text
replication_package/
|-- README.md                 # This guide
|-- DATA.md                   # Complete global + UK Data Availability table
|-- requirements.txt          # Python dependencies (build/ and Stage 3)
|-- check_paper_sync.py       # Verifies figures and table fragments against the manuscript
|-- build/                    # Stage 1 (Python): data acquisition, linking, and panel construction
|   |-- README.md             # Data Availability Statement (exact Zoopla/PPD/EPC/UKDS versions) & build guide
|   |-- DATA_MANIFEST.md      # Exact row counts, file sizes, and benchmark summary stats
|   |-- LINKING.md            # Dwelling-level UPRN linkage rules and international definitions
|   |-- run_build.py          # Master build driver (--stage=gb|std|all, --dry-run, --force)
|   |-- verify_build.py       # Verifies local HPM_BUILT, HPM_STD, and HPM_CTBANDS vs. DATA_MANIFEST.md
|   |-- gb_build/             # England & Wales raw-to-built builders (01..13)
|   `-- std/                  # Standardized global engine (engine.py, SPEC.md, 48 adapters)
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
    |-- 02_analysis/          # Stage 2 (R): 14 empirical analysis scripts (Sections 3-6 & App A-C)
    |-- 03_consequences/      # Stage 3 (Python): 16 Section 7 Economic Consequences scripts
    `-- 04_exhibits/          # Stage 4 (R): Figures 1-5 and LaTeX table fragment exporters
```
