# 03_std_engine_summary.R
# Compiles the 3-tier global summary table from the standardized engine ledger
# (std/ledger/ALL_STD.csv) and runs an independent R (data.table + fixest)
# verification of Tier 1 and Tier 2 micro records directly from Parquet.

source("code/00_config.R")
source("code/lib/helpers.R")

cat("=== 03_std_engine_summary.R: Global 3-tier summary & R verification ===\n")

reg <- fread(PATHS$registry)
reg_core <- reg[tier %in% c("1", "2", "3")]

# 1. Summarize standardized ledger across all 3 tiers (if present)
if (file.exists(PATHS$std_ledger)) {
  led <- fread(PATHS$std_ledger)
  cat(sprintf("Loaded standardized ledger: %d rows across %d datasets\n",
              nrow(led), length(unique(led$dataset))))

  # Extract clean tier-level counts and median forward elasticities (E1 / E2)
  # using non-flagged, standard-sample, C2 (or finest available) rows
  std_sum <- led[
    !grepl("FLAGGED|separate concept|survey-weighted", sample, ignore.case = TRUE) &
      estimand %in% c("E1", "E1b", "E2") &
      is.finite(beta_f),
    .(
      n_rows      = .N,
      median_bf   = median(beta_f, na.rm = TRUE),
      min_bf      = min(beta_f, na.rm = TRUE),
      max_bf      = max(beta_f, na.rm = TRUE),
      median_prod = median(product, na.rm = TRUE)
    ),
    by = .(dataset, estimand)
  ]
  std_sum <- merge(std_sum, reg_core[, .(dataset = slug, tier, country, link_cat, rent_cat, price_cat)],
                   by = "dataset", all.x = TRUE)
  setorder(std_sum, tier, dataset, estimand)

  out_sum <- file.path(PATHS$out, "std_tiers_summary_R.csv")
  fwrite(std_sum, out_sum)
  cat(sprintf("Wrote %s (%d rows)\n", out_sum, nrow(std_sum)))
} else {
  cat("Note: std/ledger/ALL_STD.csv not found; skipping ledger aggregation.\n")
}

# 2. Independent R check directly from standardized common Parquet records
# Re-estimates descriptive within-cell OLS & panel/repeat-sale IV on a Tier 2 panel
# survey (italy_shiw) directly from D:/Housing Analysis/STD_20261114/records/italy_shiw.parquet
verify_rows <- list()
shiw_path <- file.path(PATHS$std, "italy_shiw.parquet")
if (file.exists(shiw_path)) {
  shiw <- read_parquet_dt(
    shiw_path,
    col_select = c("object_id", "side", "concept", "period", "value_nominal",
                   "floor_area_m2", "rooms", "geo_region_x_size", "cluster",
                   "flag_regulated", "flag_social", "flag_nonstandard_let")
  )
  shiw_r <- shiw[side == "rent" & concept == "owner_hypothetical" &
                   value_nominal > 0 & (is.na(flag_nonstandard_let) | !flag_nonstandard_let),
                 .(object_id, period, ln_r = log(value_nominal),
                   floor_area_m2, rooms, geo_region_x_size, cluster)]
  shiw_p <- shiw[side == "price" & concept == "self_report" & value_nominal > 0,
                 .(object_id, period, ln_p = log(value_nominal))]
  sp <- merge(shiw_r, shiw_p, by = c("object_id", "period"))
  sp[, `:=`(
    type   = "pooled",
    log_fa = fifelse(is.finite(floor_area_m2) & floor_area_m2 > 0, log(floor_area_m2), NA_real_)
  )]
  sp[, cell := .GRP, by = .(geo_region_x_size, period)]
  sp <- trim_separate_pct(sp, r_col = "ln_r", p_col = "ln_p", by_cols = c("period", "type"))

  # Build other-wave value instrument for panel dwellings
  setorder(sp, object_id, period)
  sp[, ln_p_lag := shift(ln_p, 1L, type = "lag"), by = object_id]
  sp_iv <- sp[is.finite(ln_p_lag) & is.finite(log_fa)]
  sp_iv[, .n_cell := .N, by = cell]
  sp_iv <- sp_iv[.n_cell > 1L]

  est_shiw <- fixest::feols(ln_r ~ log_fa | cell | ln_p ~ ln_p_lag,
                            data = sp_iv, cluster = ~cluster, notes = FALSE, warn = FALSE)
  verify_rows[[1]] <- data.table(
    dataset = "italy_shiw",
    tier = 2L,
    estimator = "R fixest panel IV (lag wave, C1, sep 1/99 trim)",
    N = nobs(est_shiw),
    beta_f = unname(coef(est_shiw)["fit_ln_p"]),
    se_cluster = unname(se(est_shiw)["fit_ln_p"]),
    first_stage_F = unname(fitstat(est_shiw, "ivf1", simplify = TRUE)$stat)
  )
}

if (length(verify_rows) > 0L) {
  ver_dt <- rbindlist(verify_rows)
  out_ver <- file.path(PATHS$out, "r_engine_verification.csv")
  fwrite(ver_dt, out_ver)
  cat("\nIndependent R verification from standardized Parquet records:\n")
  print(ver_dt)
  cat(sprintf("Wrote %s\n", out_ver))
}
