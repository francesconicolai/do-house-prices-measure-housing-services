# ==============================================================================
# Do House Prices Measure Housing Services? - Master Replication Script
# Authors: Francesco Nicolai and Simona Risteska
#
# Reproduces all empirical analyses, publication figures, journal tables,
# and the compiled manuscript (paper/Do_House_Prices_Measure_Housing_Services.pdf).
#
# Usage (from replication_package/):
#   Rscript code/run_all.R                     # Run analysis + exhibits + paper
#   Rscript code/run_all.R --stage=analysis    # Stage 2: R analyses (Sections 3-6 & App A-C)
#   Rscript code/run_all.R --stage=consequences # Stage 3: R Section 7 Consequences
#   Rscript code/run_all.R --stage=exhibits    # Stage 4: Figures 1-5 + all LaTeX tables
#   Rscript code/run_all.R --stage=paper       # Stage 5: compile paper PDF + sync check
#   Rscript code/run_all.R --stage=build       # Stage 1: raw-to-built Python pipeline (slow)
#   Rscript code/run_all.R --skip-existing     # Skip steps whose primary output exists
#   Rscript code/run_all.R --dry-run           # Print execution plan without running
#   Rscript code/run_all.R --from=N            # Resume from step N
# ==============================================================================

source("code/00_config.R")

# ---- Parse CLI arguments -----------------------------------------------------
args          <- commandArgs(trailingOnly = TRUE)
stage_arg     <- "default"
skip_existing <- "--skip-existing" %in% args
dry_run       <- "--dry-run" %in% args
from_step     <- 1L

for (a in args) {
  if (grepl("^--stage=", a)) stage_arg <- sub("^--stage=", "", a)
  if (grepl("^--from=",  a)) from_step <- as.integer(sub("^--from=", "", a))
}

valid_stages <- c("default", "all", "build", "analysis", "consequences", "exhibits", "paper")
if (!stage_arg %in% valid_stages) {
  stop("Invalid --stage value: ", stage_arg, ". Choose one of: ", paste(valid_stages, collapse = ", "))
}

run_stages <- switch(
  stage_arg,
  default      = c("analysis", "exhibits", "paper"),
  all          = c("build", "analysis", "consequences", "exhibits", "paper"),
  stage_arg
)

# ---- Pre-flight Environment Check --------------------------------------------
cat("======================================================================\n")
cat("Do House Prices Measure Housing Services? - Replication Package\n")
cat("Authors:    Francesco Nicolai and Simona Risteska\n")
cat("Target:     paper/Do_House_Prices_Measure_Housing_Services.tex\n")
cat("Started:   ", format(Sys.time(), "%Y-%m-%d %H:%M:%S %Z"), "\n")
cat("R version: ", R.version.string, "\n")
cat("PKG_ROOT:  ", PATHS$pkg, "\n")
cat("BUILT_DIR: ", PATHS$built, "\n")
cat("STD_DIR:   ", PATHS$std, "\n")
cat("Stages:    ", paste(run_stages, collapse = ", "), "\n")
cat("======================================================================\n\n")

req_pkgs <- c("arrow", "bit64", "collapse", "data.table", "DBI", "duckdb",
              "fixest", "ggplot2", "jsonlite", "scales")
missing_pkgs <- req_pkgs[!vapply(req_pkgs, requireNamespace, logical(1L), quietly = TRUE)]
if (length(missing_pkgs)) {
  stop("Missing required R packages: ", paste(missing_pkgs, collapse = ", "))
}

# ---- Define Pipeline Steps ---------------------------------------------------
step <- function(stage, runner, script, cli_args = character(0), output = NULL, label = NULL) {
  list(
    stage  = stage,
    runner = runner,
    script = script,
    args   = cli_args,
    output = output,
    label  = if (is.null(label)) basename(script) else label
  )
}

p_out <- function(...) file.path(PATHS$out, ...)
p_fig <- function(...) file.path(PATHS$fig, ...)
p_tab <- function(...) file.path(PATHS$out_tab, ...)

STEPS <- list(
  # ---- Stage 1: Raw-to-built data construction (Python; see build/README.md) -
  step("build", "python", "build/gb_build/01_build_base.py",           output = file.path(PATHS$built, "base.parquet")),
  step("build", "python", "build/gb_build/01b_epc_tenure.py",          output = file.path(PATHS$built, "epc_tenure.parquet")),
  step("build", "python", "build/gb_build/02_build_sales.py",          output = file.path(PATHS$built, "sales.parquet")),
  step("build", "python", "build/gb_build/03_pairs.py",                output = file.path(PATHS$built, "q1_same_lr.parquet")),
  step("build", "python", "build/gb_build/04_extended_instruments.py", output = file.path(PATHS$built, "q1_pairs_365_ext.parquet")),
  step("build", "python", "build/gb_build/05_full_sample.py",          output = file.path(PATHS$built, "q1_pairs_730_ext.parquet")),
  step("build", "python", "build/gb_build/07_check_built.py",          output = NULL),
  step("build", "python", "build/gb_build/08_ahs_long.py",             output = NULL),
  step("build", "python", "build/gb_build/09_ahs_pairs.py",            output = NULL),
  step("build", "python", "build/gb_build/12_rent_text_flags.py",      output = file.path(PATHS$built, "rent_text_flags.parquet")),

  # ---- Stage 2: Core R empirical analyses (Sections 3-6 & Appendices A-C) ----
  step("analysis", "R", "code/02_analysis/01_data_audit.R",               output = p_out("data_availability_audit.csv")),
  step("analysis", "R", "code/02_analysis/02_gb_headline.R",              output = p_out("gb_headline_R.csv")),
  step("analysis", "R", "code/02_analysis/03_std_engine_summary.R",       output = p_out("std_tiers_summary_R.csv")),
  step("analysis", "R", "code/02_analysis/04_ctband_iv.R",                output = p_out("ctband_iv_R.csv")),
  step("analysis", "R", "code/02_analysis/05_summary_stats.R",            output = p_out("uk_summary_stats_R.csv")),
  step("analysis", "R", "code/02_analysis/06_sample_balance.R",           output = p_out("uk_sample_balance_rent_R.csv")),
  step("analysis", "R", "code/02_analysis/07_selection_robustness.R",     output = p_out("uk_selection_robustness_R.csv")),
  step("analysis", "R", "code/02_analysis/08_nonlinear_single_index.R",   output = p_out("uk_nonlinear_single_index_R.csv")),
  step("analysis", "R", "code/02_analysis/09_variance_decomp.R",          output = p_out("uk_variance_decomp_R.csv")),
  step("analysis", "R", "code/02_analysis/10_uk_gradient_within.R",       output = p_out("uk_quintiles_R.csv")),
  step("analysis", "R", "code/02_analysis/11_main_results_global.R",      output = p_out("table1_uk_main_R.csv")),
  step("analysis", "R", "code/02_analysis/12_micro_scale_ladders.R",      output = p_out("micro_scale_ladders_R.csv")),
  step("analysis", "R", "code/02_analysis/13_mechanisms_uk.R",            output = p_out("mech_attributes_R.csv")),
  step("analysis", "R", "code/02_analysis/14_mechanisms_intl_surveys.R",  output = p_out("mech_intl_surveys_R.csv")),
  step("analysis", "R", "code/02_analysis/15_us_psid_incidence_finance.R", output = p_out("upstream", "Z_psid_mortgage_finance.csv")),
  step("analysis", "R", "code/02_analysis/16_in_nss76_77_structure_land.R", output = p_out("upstream", "Z_india_structure_land.csv")),
  step("analysis", "R", "code/02_analysis/17_us_sec_absee_multifamily.R", output = p_out("upstream", "Z_sec_absee_multifamily.csv")),

  # ---- Stage 3: Section 7 Economic Consequences (R) --------------------------
  step("consequences", "R", "code/03_consequences/01_rent_forecast_oos.R",         output = p_out("consequences", "uk_scores.csv")),
  step("consequences", "R", "code/03_consequences/02a_england_survey_paid_rent.R", output = p_out("consequences", "england_paid_rent_holdout.csv")),
  step("consequences", "R", "code/03_consequences/02b_england_switcher_income.R",  output = p_out("consequences", "england_switcher_income_summary.csv")),
  step("consequences", "R", "code/03_consequences/03_us_bea_acs.R",                output = p_out("consequences", "05_bea_acs.csv")),
  step("consequences", "R", "code/03_consequences/04_us_bea_ahs_pairs.R",          output = p_out("consequences", "05_bea_ahs_pairs.csv")),
  step("consequences", "R", "code/03_consequences/05_was_households.R",            output = p_out("consequences", "Z_was_households_summary.csv")),
  step("consequences", "R", "code/03_consequences/06_us_property_tax.R",           output = p_out("consequences", "05_property_tax.csv")),
  step("consequences", "R", "code/03_consequences/07_us_property_tax_county.R",    output = p_out("consequences", "05_property_tax_county.csv")),
  step("consequences", "R", "code/03_consequences/08_gb_council_tax.R",            output = p_out("consequences", "05_gb_council_tax.csv")),
  step("consequences", "R", "code/03_consequences/09_uk_council_tax_was.R",        output = p_out("consequences", "05_uk_ct_elasticities.csv")),
  step("consequences", "R", "code/03_consequences/10_uk_imputed_rent_tax.R",       output = p_out("consequences", "Z_uk_imputed_rent_tax_summary.csv")),
  step("consequences", "R", "code/03_consequences/12_valuation_tiers.R",           output = p_out("consequences", "05_tiers.csv")),
  step("consequences", "R", "code/03_consequences/13_was_housing_returns.R",       output = p_out("consequences", "Z_was_housing_returns_gradients.csv")),
  step("consequences", "R", "code/03_consequences/14_us_albouy_qol.R",             output = p_out("consequences", "albouy_qol_summary.csv")),
  step("consequences", "R", "code/03_consequences/15_gb_qol_rankings.R",           output = p_out("consequences", "Z_qol_summary.csv")),
  step("consequences", "R", "code/03_consequences/16_us_diamond_supply.R",         output = p_out("consequences", "diamond_supply_compare.csv")),
  step("consequences", "R", "code/03_consequences/16b_us_regulation_1980_2023.R",  output = p_out("consequences", "regulation_capitalisation_iv.csv")),

  # ---- Stage 4: Figures 1-5 and LaTeX table fragments (R) --------------------
  step("exhibits", "R", "code/04_exhibits/01_figure1_uk_binscatter.R",     output = p_fig("figure1_uk_binscatter.pdf")),
  step("exhibits", "R", "code/04_exhibits/02_figure2_global_forward.R",    output = p_fig("figure_global_forward.pdf")),
  step("exhibits", "R", "code/04_exhibits/03_figure3_scale_ladder.R",      output = p_fig("figure2_scale_ladder.pdf")),
  step("exhibits", "R", "code/04_exhibits/04_figures4_5_mechanisms.R",     output = c(p_fig("figure4_appreciation.pdf"), p_fig("figure5_passthrough.pdf"))),
  step("exhibits", "R", "code/04_exhibits/05_export_journal_tables.R",     output = p_tab("tab2_uk_main.tex")),
  step("exhibits", "R", "code/04_exhibits/06_export_consequences_tables.R", output = p_tab("tab12_cons_na.tex"))
)

# ---- Execute Selected Steps --------------------------------------------------
t_start  <- Sys.time()
selected <- Filter(function(s) s$stage %in% run_stages, STEPS)
timing   <- list()

for (i in seq_along(selected)) {
  if (i < from_step) next
  st <- selected[[i]]
  if (skip_existing && !is.null(st$output) && all(file.exists(st$output))) {
    cat(sprintf("[%02d/%02d] SKIP  %-44s (exists: %s)\n", i, length(selected), st$label, basename(st$output[1L])))
    next
  }
  if (dry_run) {
    cat(sprintf("[%02d/%02d] PLAN  [%s] %s\n", i, length(selected), st$runner, st$script))
    next
  }

  log_slug <- gsub("[^A-Za-z0-9_]+", "_", paste0(st$stage, "_", sub("\\.(R|py)$", "", st$label)))
  log_file <- file.path(PATHS$logs, paste0(log_slug, ".log"))
  cat(sprintf("[%02d/%02d] RUN   %-44s ... ", i, length(selected), st$label))
  t0 <- Sys.time()
  bin <- if (st$runner == "R") RSCRIPT_BIN else PYTHON_BIN
  status <- system2(bin, args = c(st$script, st$args), stdout = log_file, stderr = log_file)
  dt <- as.numeric(difftime(Sys.time(), t0, units = "secs"))
  timing[[length(timing) + 1L]] <- data.table(step = i, stage = st$stage, script = st$script, seconds = round(dt, 2), exit_code = status)
  if (status != 0L) {
    cat(sprintf("FAILED (exit %d, %.1fs)\n", status, dt))
    cat("--- Last 25 lines of", log_file, "---\n")
    if (file.exists(log_file)) cat(tail(readLines(log_file, warn = FALSE), 25), sep = "\n")
    quit(status = status)
  }
  cat(sprintf("OK (%.1fs)\n", dt))
}

if (length(timing) > 0L && !dry_run) {
  fwrite(rbindlist(timing), file.path(PATHS$logs, "run_all_timing.csv"))
}

# ---- Stage 5: Compile paper PDF ----------------------------------------------
if ("paper" %in% run_stages) {
  tex_stem <- "Do_House_Prices_Measure_Housing_Services"
  tex_file <- paste0(tex_stem, ".tex")
  if (dry_run) {
    cat(sprintf("[PAPER] PLAN  pdflatex -> bibtex -> pdflatex (x2) on %s in paper/\n", tex_file))
  } else {
    cat(sprintf("\n[PAPER] Compiling paper/%s (pdflatex + bibtex + pdflatex x2) ... ", tex_file))
    t0 <- Sys.time()
    old_wd <- setwd(PATHS$paper)
    on.exit(setwd(old_wd), add = TRUE)
    s1 <- system2("pdflatex", c("-interaction=nonstopmode", tex_file), stdout = FALSE, stderr = FALSE)
    sb <- system2("bibtex",   tex_stem,                                stdout = FALSE, stderr = FALSE)
    s2 <- system2("pdflatex", c("-interaction=nonstopmode", tex_file), stdout = FALSE, stderr = FALSE)
    s3 <- system2("pdflatex", c("-interaction=nonstopmode", tex_file), stdout = FALSE, stderr = FALSE)
    setwd(old_wd)
    on.exit(NULL)
    dt <- as.numeric(difftime(Sys.time(), t0, units = "secs"))
    if (s1 != 0L || sb != 0L || s2 != 0L || s3 != 0L) {
      cat(sprintf("FAILED (exit %d/%d/%d/%d, %.1fs)\n", s1, sb, s2, s3, dt))
      quit(status = 1L)
    }
    log_lines <- readLines(file.path(PATHS$paper, paste0(tex_stem, ".log")), warn = FALSE)
    undef <- grep("Warning:.*undefined|Undefined control sequence|Overfull \\\\hbox", log_lines, value = TRUE)
    cat(sprintf("OK (%.1fs; warnings/overfull: %d)\n", dt, length(undef)))
    if (length(undef)) cat(head(undef, 10), sep = "\n")
  }
}

tot_sec <- as.numeric(difftime(Sys.time(), t_start, units = "secs"))
cat(sprintf("\nReplication finished cleanly in %.1f seconds (%.1f minutes).\n", tot_sec, tot_sec / 60))
