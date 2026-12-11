# 13_summary_stats.R
# Compute compact (main-text) and detailed (Appendix A) summary statistics for
# the England and Wales linked letting-sale sample and baseline repeat-sale IV sample.

source("code/00_config.R")
source("code/lib/helpers.R")

cat("=== 13_summary_stats.R: England and Wales Summary Statistics ===\n")
t0 <- proc.time()[["elapsed"]]

pairs_path <- file.path(PATHS$built, "q1_pairs_365_ext.parquet")
cols_needed <- c(
  "uprn", "ptype", "sector", "yq", "price", "annual_rent", "y",
  "lr", "lp", "fa", "sap", "bedrooms", "bathrooms", "receptions",
  "floor_g", "ageband", "built_form", "property_type",
  "gap", "n_lets", "d", "sd", "p_prev_x", "d_prev_x",
  "lprev_x", "prev_x_year"
)

dt <- read_parquet_dt(pairs_path, col_select = cols_needed)
dt[, price_num     := as.numeric(price)]
dt[, rent_num      := as.numeric(annual_rent)]
dt[, yield_pct     := 100 * rent_num / price_num]
dt[, abs_gap_days  := abs(as.numeric(gap))]
dt[, prev_lag_yrs  := as.numeric(difftime(sd, d_prev_x, units = "days")) / 365.25]
dt[, n_lets_num    := as.numeric(n_lets)]

cat("Full parquet rows:", nrow(dt), "\n")
print(dt[, .(N = .N, unique_uprn = uniqueN(uprn), unique_sector = uniqueN(sector)), by = ptype])

# Construct exact baseline repeat-sale IV samples (matching 02_gb_headline.R and 06_variance_decomp.R)
h_full <- dt[ptype == "house"]
f_full <- dt[ptype == "flat"]

h_iv <- prepare_gb_pair_sample(h_full, inst_col = "lprev_x", inst_year_col = "prev_x_year", controls = "C2")
f_iv <- prepare_gb_pair_sample(f_full, inst_col = "lprev_x", inst_year_col = "prev_x_year", controls = "C2")

cat(sprintf("Baseline repeat-sale IV samples: Houses N = %d (UPRNs = %d, sectors = %d); Flats N = %d (UPRNs = %d, sectors = %d)\n",
            nrow(h_iv), uniqueN(h_iv$uprn), uniqueN(h_iv$sector),
            nrow(f_iv), uniqueN(f_iv$uprn), uniqueN(f_iv$sector)))

# Also check rental listing year range
cat("House IV letting years:", format(min(h_iv$d, na.rm = TRUE), "%Y-%m"), "to", format(max(h_iv$d, na.rm = TRUE), "%Y-%m"), "\n")
cat("House IV sale years:   ", format(min(h_iv$sd, na.rm = TRUE), "%Y-%m"), "to", format(max(h_iv$sd, na.rm = TRUE), "%Y-%m"), "\n")
cat("House IV prev years:   ", format(min(h_iv$d_prev_x, na.rm = TRUE), "%Y-%m"), "to", format(max(h_iv$d_prev_x, na.rm = TRUE), "%Y-%m"), "\n")

summarize_vars <- function(d, sample_name) {
  vars <- list(
    list(col = "price_num",    label = "Sale price (GBP)"),
    list(col = "rent_num",     label = "Annual asking rent (GBP)"),
    list(col = "yield_pct",    label = "Gross rental yield (%)"),
    list(col = "lp",           label = "Log sale price"),
    list(col = "lr",           label = "Log annual asking rent"),
    list(col = "fa",           label = "Floor area (sq. m)"),
    list(col = "bedrooms",     label = "Bedrooms"),
    list(col = "bathrooms",    label = "Bathrooms"),
    list(col = "receptions",   label = "Reception rooms"),
    list(col = "sap",          label = "EPC energy score (1-100)"),
    list(col = "abs_gap_days", label = "Sale-to-letting gap (days)"),
    list(col = "p_prev_x",     label = "Previous sale price (GBP)"),
    list(col = "prev_lag_yrs", label = "Years since previous sale"),
    list(col = "n_lets_num",   label = "Number of lettings observed")
  )
  rbindlist(lapply(vars, function(v) {
    x <- as.numeric(d[[v$col]])
    x <- x[is.finite(x)]
    qs <- quantile(x, probs = c(0.10, 0.25, 0.50, 0.75, 0.90), names = FALSE)
    data.table(
      sample   = sample_name,
      variable = v$label,
      col      = v$col,
      N_nonmiss = length(x),
      mean     = mean(x),
      sd       = sd(x),
      p10      = qs[1L],
      p25      = qs[2L],
      median   = qs[3L],
      p75      = qs[4L],
      p90      = qs[5L]
    )
  }))
}

# Untabulated check: houses restricted to the same postcode sectors as flats
flat_sectors <- unique(f_iv$sector)
h_iv_fsec <- h_iv[sector %in% flat_sectors]
f_iv_hsec <- f_iv[sector %in% unique(h_iv$sector)]
cat(sprintf("Houses in flat postcode sectors: N = %d across %d common sectors (flats in common sectors: N = %d)\n",
            nrow(h_iv_fsec), uniqueN(h_iv_fsec$sector), nrow(f_iv_hsec)))

out <- rbindlist(list(
  summarize_vars(h_iv,      "house_iv"),
  summarize_vars(f_iv,      "flat_iv"),
  summarize_vars(h_iv_fsec, "house_iv_flat_sectors"),
  summarize_vars(f_iv_hsec, "flat_iv_common_sectors"),
  summarize_vars(h_full,    "house_full"),
  summarize_vars(f_full,    "flat_full")
))

out_path <- file.path(PATHS$out, "uk_summary_stats_R.csv")
fwrite(out, out_path)
cat(sprintf("Saved %d rows to %s in %.2fs\n\n", nrow(out), out_path, proc.time()[["elapsed"]] - t0))

print(out[sample %in% c("house_iv_flat_sectors", "flat_iv_common_sectors") &
          col %in% c("price_num", "rent_num", "yield_pct", "fa", "bedrooms"),
          .(sample, variable, N = N_nonmiss, mean = round(mean, 2), median = round(median, 2))])
