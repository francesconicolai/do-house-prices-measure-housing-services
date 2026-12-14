# 01_data_audit.R
# Verifies on-disk availability and Parquet row counts for core UK built files
# and all 48 standardized engine records using DuckDB metadata pushdown.

source("code/00_config.R")
source("code/lib/helpers.R")

cat("=== 01_data_audit.R: Auditing data availability ===\n")

# 1. Core built UK files
core_files <- c(
  "q1_pairs_365_ext.parquet",
  "q1_same_lr.parquet",
  "ms_stock.parquet",
  "r_full_A.parquet"
)

con <- db_connect_fast(read_only = FALSE)

count_parquet <- function(path) {
  if (!file.exists(path)) return(NA_real_)
  q <- sprintf("SELECT COUNT(*) AS n FROM read_parquet('%s')", gsub("\\\\", "/", path))
  as.numeric(DBI::dbGetQuery(con, q)$n[1])
}

core_audit <- rbindlist(lapply(core_files, function(f) {
  p <- file.path(PATHS$built, f)
  ex <- file.exists(p)
  data.table(
    group = "uk_core_built",
    slug = sub("\\.parquet$", "", f),
    tier = "1",
    access = "licence/open",
    path = paste0("$HPM_BUILT/", f),
    exists = ex,
    size_mb = if (ex) round(file.info(p)$size / 1e6, 2) else NA_real_,
    n_rows = count_parquet(p)
  )
}))

# 1b. Property-level Council Tax Bands (21.2M records across 318 councils)
ex_ct <- file.exists(PATHS$ctbands)
ct_audit <- data.table(
  group = "uk_auxiliary_built",
  slug = "combined_council_tax_bands",
  tier = "1",
  access = "FOI + scraped public lookups",
  path = "$HPM_CTBANDS",
  exists = ex_ct,
  size_mb = if (ex_ct) round(file.info(PATHS$ctbands)$size / 1e6, 2) else NA_real_,
  n_rows = count_parquet(PATHS$ctbands)
)
core_audit <- rbindlist(list(core_audit, ct_audit), use.names = TRUE)

# 2. Standardized engine records across all registered datasets
reg <- fread(PATHS$registry)
std_audit <- rbindlist(lapply(seq_len(nrow(reg)), function(i) {
  sl <- reg$slug[i]
  p_micro <- file.path(PATHS$std, paste0(sl, ".parquet"))
  p_area  <- file.path(PATHS$std, paste0(sl, "_area.parquet"))
  p <- if (file.exists(p_micro)) p_micro else if (file.exists(p_area)) p_area else p_micro
  ex <- file.exists(p)
  data.table(
    group = "standardized_record",
    slug = sl,
    tier = as.character(reg$tier[i]),
    access = as.character(reg$access[i]),
    path = paste0("$HPM_STD/", basename(p)),
    exists = ex,
    size_mb = if (ex) round(file.info(p)$size / 1e6, 2) else NA_real_,
    n_rows = count_parquet(p)
  )
}))

audit_dt <- rbindlist(list(core_audit, std_audit), use.names = TRUE)
out_path <- file.path(PATHS$out, "data_availability_audit.csv")
fwrite(audit_dt, out_path)

cat(sprintf("Core UK built files present: %d / %d\n",
            sum(core_audit$exists), nrow(core_audit)))
cat(sprintf("Standardized records present: %d / %d (total rows: %.2fM)\n",
            sum(std_audit$exists), nrow(std_audit),
            sum(std_audit$n_rows, na.rm = TRUE) / 1e6))
cat(sprintf("Wrote %s\n", out_path))
DBI::dbDisconnect(con, shutdown = TRUE)
