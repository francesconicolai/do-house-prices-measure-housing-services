# 02_gb_headline.R
# Reproduces the four main England and Wales same-home IV elasticities
# (houses and flats, previous and next sale) plus the controls ladder (C0, FTA, C2)
# directly from the frozen 365-day pair Parquet file using arrow + data.table + fixest,
# and verifies exact agreement with results/W_main_table.csv.

source("code/00_config.R")
source("code/lib/helpers.R")

cat("=== 02_gb_headline.R: England and Wales same-home IV in R (fixest) ===\n")

pairs_path <- file.path(PATHS$built, "q1_pairs_365_ext.parquet")
cols_needed <- c(
  "ptype", "sector", "yq", "lr", "lp", "fa", "sap",
  "lprev_x", "prev_x_year", "lnext_x", "next_x_year",
  "bedrooms", "bathrooms", "receptions", "floor_g",
  "ageband", "built_form", "property_type"
)

t0 <- proc.time()
pairs <- read_parquet_dt(pairs_path, col_select = cols_needed)
cat(sprintf("Loaded %d pair rows in %.2fs\n", nrow(pairs), (proc.time() - t0)[["elapsed"]]))

specs <- CJ(
  sample   = c("house", "flat"),
  controls = c("C2", "FTA", "C0"),
  inst     = c("prev", "next"),
  sorted   = FALSE
)

res_list <- lapply(seq_len(nrow(specs)), function(i) {
  sp <- specs[i]
  sub_dt <- pairs[ptype == sp$sample]
  inst_col <- if (sp$inst == "prev") "lprev_x" else "lnext_x"
  year_col <- if (sp$inst == "prev") "prev_x_year" else "next_x_year"
  ans <- run_gb_pair_iv(
    sub_dt,
    inst_col = inst_col,
    inst_year_col = year_col,
    controls = sp$controls,
    cluster_col = "sector",
    run_boot = (sp$controls == "C2"),
    B = N_BOOT_DEFAULT,
    return_model = TRUE
  )
  r <- ans$summary
  r[, sample := sp$sample]
  setcolorder(r, c("sample", "controls", "instrument", "N", "n_clusters",
                   "beta", "se_cluster", "boot_se", "boot_lo", "boot_hi",
                   "first_stage", "first_stage_F"))
  list(summary = r, model = ans$model, key = paste(sp$sample, sp$controls, sp$inst, sep = "_"))
})

res_dt <- rbindlist(lapply(res_list, `[[`, "summary"))
models_named <- setNames(lapply(res_list, `[[`, "model"), vapply(res_list, `[[`, "", "key"))

# Export direct fixest::etable() AER-style LaTeX diagnostic table across the house & flat IV ladder
fixest::etable(
  models_named[c("house_C0_prev", "house_FTA_prev", "house_C2_prev", "house_C2_next",
                 "flat_C0_prev",  "flat_FTA_prev",  "flat_C2_prev",  "flat_C2_next")],
  keep    = "%fit_lp",
  headers = c("House (1)", "House (2)", "House (3)", "House (4)",
              "Flat (5)",  "Flat (6)",  "Flat (7)",  "Flat (8)"),
  fitstat = ~ n + ivf1,
  tex     = TRUE,
  replace = TRUE,
  file    = file.path(PATHS$out_tab, "etable_gb_headline_fixest.tex")
)

out_path <- file.path(PATHS$out, "gb_headline_R.csv")
fwrite(res_dt, out_path)

print(res_dt[controls == "C2", .(
  sample, instrument, N,
  beta = round(beta, 5),
  se = round(se_cluster, 5),
  boot_lo = round(boot_lo, 4),
  boot_hi = round(boot_hi, 4),
  fs = round(first_stage, 4)
)])

# Verify exact match against archived results/W_main_table.csv (cols 3 and 4)
w_path <- resolve_upstream("results/W_main_table.csv")
if (file.exists(w_path)) {
  w_ref <- fread(w_path)[col %in% c(3L, 4L)]
  w_ref[, instrument := fifelse(col == 3L, "lprev_x", "lnext_x")]
  chk <- merge(
    res_dt[controls == "C2", .(sample, instrument, N_R = N, beta_R = beta)],
    w_ref[, .(sample, instrument, N_ref = N, beta_ref = beta)],
    by = c("sample", "instrument")
  )
  chk[, `:=`(diff_N = N_R - N_ref, diff_beta = abs(beta_R - beta_ref))]
  cat("\nVerification against results/W_main_table.csv:\n")
  print(chk)
  if (any(chk$diff_N != 0L) || any(chk$diff_beta > 1e-6)) {
    stop("Mismatch detected between R fixest estimates and archived W_main_table.csv!")
  }
  cat("PASS: All 4 headline R fixest coefficients and sample counts match W_main_table.csv within 1e-6.\n")
}
cat(sprintf("Wrote %s\n", out_path))
