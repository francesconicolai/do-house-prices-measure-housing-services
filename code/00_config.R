# ==============================================================================
# Central Configuration for Replication Package
# "Do House Prices and Rents Measure the Same Housing Services?"
# Authors: Francesco Nicolai and Simona Risteska
#
# All external data directories and compute settings are controlled via
# environment variables (or .Rprofile). No analysis script hardcodes local paths.
# ==============================================================================

suppressPackageStartupMessages({
  library(bit64)
  library(data.table)
  library(fixest)
  library(arrow)
  library(duckdb)
  library(DBI)
  library(collapse)
  library(jsonlite)
})

# ---- Helper to read env var with legacy WRCB_* fallback ----------------------
get_env_path <- function(primary, legacy = NULL, default = "") {
  v <- Sys.getenv(primary, unset = "")
  if (nzchar(v)) return(v)
  if (!is.null(legacy)) {
    v2 <- Sys.getenv(legacy, unset = "")
    if (nzchar(v2)) return(v2)
  }
  default
}

# ---- Package Root Detection --------------------------------------------------
# Works whether invoked from replication_package/ or from the parent repo root.
detect_pkg_root <- function() {
  env_root <- Sys.getenv("HPM_PKG", unset = "")
  if (nzchar(env_root) && dir.exists(env_root)) {
    return(normalizePath(env_root, winslash = "/", mustWork = TRUE))
  }
  wd <- normalizePath(".", winslash = "/", mustWork = TRUE)
  if (file.exists(file.path(wd, "code", "00_config.R"))) return(wd)
  if (file.exists(file.path(wd, "replication_package", "code", "00_config.R"))) {
    return(normalizePath(file.path(wd, "replication_package"), winslash = "/", mustWork = TRUE))
  }
  stop("Cannot locate replication_package root. Run from replication_package/ or set HPM_PKG.")
}

PKG_ROOT <- detect_pkg_root()

# ---- Compute & Determinism Settings ------------------------------------------
N_THREADS <- as.integer(get_env_path(
  "HPM_THREADS", NULL,
  as.character(max(1L, min(8L, parallel::detectCores(logical = TRUE) - 2L)))
))
DUCKDB_THREADS <- as.integer(get_env_path(
  "HPM_DUCKDB_THREADS", NULL,
  as.character(max(1L, min(12L, parallel::detectCores(logical = TRUE))))
))
DUCKDB_MEM <- get_env_path("HPM_DUCKDB_MEM", NULL, "16GB")

data.table::setDTthreads(N_THREADS)
fixest::setFixest_nthreads(N_THREADS)
collapse::set_collapse(nthreads = N_THREADS)

# Deterministic seeds for cluster Bayesian bootstraps and split-half draws
WRCB_SEED      <- 20261207L
N_BOOT_DEFAULT <- 500L

# ---- Fixest Journal Defaults -------------------------------------------------
fixest::setFixest_dict(c(
  lr       = "Log annual asking rent",
  lp       = "Log sale price",
  fit_lp   = "Log sale price",
  fit_ln_p = "Log sale price",
  log_fa   = "Log floor area",
  z_inst   = "Instrument",
  zb       = "Log council tax band midpoint",
  sector   = "Postcode sector",
  yq       = "Quarter",
  cell     = "Sector $\\times$ quarter"
))
fixest::setFixest_etable(
  style.tex = fixest::style.tex(
    main         = "aer",
    depvar.title = "Dependent variable:",
    model.title  = "",
    var.title    = "\\midrule",
    stats.title  = "\\midrule",
    yesNo        = c("Yes", "No")
  ),
  digits       = 3,
  digits.stats = 1,
  signif.code  = NA
)

# ---- Centralized Paths -------------------------------------------------------
get_wrcb_paths <- function() {
  parent_repo <- normalizePath(file.path(PKG_ROOT, ".."), winslash = "/", mustWork = FALSE)

  # Standardized ledger and registry: prefer package-local copy if present,
  # otherwise fall back to parent workspace or HPM_STD_LEDGER / HPM_REGISTRY.
  default_ledger <- if (file.exists(file.path(PKG_ROOT, "out", "ALL_STD.csv"))) {
    file.path(PKG_ROOT, "out", "ALL_STD.csv")
  } else {
    file.path(parent_repo, "std", "ledger", "ALL_STD.csv")
  }
  default_registry <- if (file.exists(file.path(PKG_ROOT, "out", "REGISTRY_TABLE.csv"))) {
    file.path(PKG_ROOT, "out", "REGISTRY_TABLE.csv")
  } else {
    file.path(parent_repo, "data_registry", "REGISTRY_TABLE.csv")
  }
  default_ctbands <- normalizePath(
    file.path(parent_repo, "..", "council-tax-bands-ew", "combined_council_tax_bands.parquet"),
    winslash = "/", mustWork = FALSE
  )

  list(
    pkg        = PKG_ROOT,
    proj       = parent_repo,
    raw        = get_env_path("HPM_RAW",        "WRCB_RAW",         "D:/Housing Data"),
    link       = get_env_path("HPM_LINK",       "HPM_LISTINGS_RAW", "D:/Housing Analysis/LISTING_TRANSACTION_MECHANISMS_20261031"),
    built      = get_env_path("HPM_BUILT",      "WRCB_BUILT",       "D:/Housing Analysis/HOUSING_YIELDS_20261104/data"),
    std        = get_env_path("HPM_STD",        "WRCB_STD",     "D:/Housing Analysis/STD_20261114/records"),
    std_ledger = get_env_path("HPM_STD_LEDGER", NULL,           default_ledger),
    registry   = get_env_path("HPM_REGISTRY",   NULL,           default_registry),
    ctbands    = get_env_path("HPM_CTBANDS",    "WRCB_CTBANDS", default_ctbands),
    out        = file.path(PKG_ROOT, "out"),
    out_tab    = file.path(PKG_ROOT, "paper", "tables"),
    fig        = file.path(PKG_ROOT, "paper", "figures"),
    paper      = file.path(PKG_ROOT, "paper"),
    logs       = file.path(PKG_ROOT, "logs")
  )
}

PATHS       <- get_wrcb_paths()
RSCRIPT_BIN <- file.path(R.home("bin"), if (.Platform$OS.type == "windows") "Rscript.exe" else "Rscript")
PYTHON_BIN  <- get_env_path("HPM_PYTHON", NULL, if (.Platform$OS.type == "windows") "py" else "python3")

for (d_ in c(PATHS$out, PATHS$out_tab, PATHS$fig, PATHS$logs)) {
  if (!dir.exists(d_)) dir.create(d_, recursive = TRUE, showWarnings = FALSE)
}
