# 16_nonlinear_single_index.R
# Tests whether a curved (nonlinear) invertible function R = f(P) can rescue the
# single-index hypothesis at the individual dwelling level in England and Wales:
#   1. Linear vs. cubic polynomial vs. 20-bin nonparametric step function of the
#      previous-sale instrument (in-sample R^2 and 5-fold sector-clustered cross-fitted R^2)
#   2. Sieve 2SLS (linear p vs. cubic p + p^2 + p^3 instrumented by z + z^2 + z^3)

source("code/00_config.R")
source("code/lib/helpers.R")

cat("=== 16_nonlinear_single_index.R: Nonlinear Single-Index Test ===\n")
t0 <- proc.time()[["elapsed"]]

pairs_path <- file.path(PATHS$built, "q1_pairs_365_ext.parquet")
cols <- c(
  "ptype", "sector", "yq", "lr", "lp", "fa", "sap",
  "lprev_x", "prev_x_year",
  "bedrooms", "bathrooms", "receptions", "floor_g",
  "ageband", "built_form", "property_type"
)
p <- read_parquet_dt(pairs_path, col_select = cols)

res_list <- list()

for (pt in c("house", "flat")) {
  d <- prepare_gb_pair_sample(p[ptype == pt],
                              inst_col = "lprev_x",
                              inst_year_col = "prev_x_year",
                              controls = "C2")
  rhs <- "log_fa + sap + i(bedrooms) + i(bathrooms) + i(receptions) + i(floor_g) + i(ageband) + i(built_form) + i(property_type) + i(z_year) | cell"
  mods <- fixest::feols(as.formula(paste0("c(lp, lr, z_inst) ~ ", rhs)),
                        data = d, notes = FALSE, warn = FALSE)
  rmat <- resid(mods)
  d[, `:=`(p_res = rmat[, 1L], r_res = rmat[, 2L], z_res = rmat[, 3L])]
  d[, `:=`(p2 = p_res^2, p3 = p_res^3, z2 = z_res^2, z3 = z_res^3)]

  # 1. In-sample reduced form: linear vs cubic vs 20-bin step function
  m_lin <- fixest::feols(r_res ~ z_res, data = d, cluster = ~sector, notes = FALSE)
  m_cub <- fixest::feols(r_res ~ z_res + z2 + z3, data = d, cluster = ~sector, notes = FALSE)
  qs <- unique(quantile(d$z_res, probs = seq(0, 1, by = 0.05), names = FALSE))
  d[, z_bin := cut(z_res, breaks = qs, include.lowest = TRUE)]
  m_b20 <- fixest::feols(r_res ~ i(z_bin), data = d, cluster = ~sector, notes = FALSE)

  # 2. 5-fold sector-clustered cross-fitted out-of-sample R^2
  set.seed(20261208L)
  secs <- unique(d$sector)
  sec_fold <- data.table(sector = secs, fold = sample(rep(1:5, length.out = length(secs))))
  d <- merge(d, sec_fold, by = "sector", sort = FALSE)
  pred_lin <- numeric(nrow(d))
  pred_cub <- numeric(nrow(d))
  pred_b20 <- numeric(nrow(d))
  for (k in 1:5) {
    tr <- d[fold != k]
    te <- d[fold == k]
    idx <- which(d$fold == k)
    fl <- lm(r_res ~ z_res, data = tr)
    fc <- lm(r_res ~ z_res + z2 + z3, data = tr)
    fb <- lm(r_res ~ z_bin, data = tr)
    pred_lin[idx] <- predict(fl, newdata = te)
    pred_cub[idx] <- predict(fc, newdata = te)
    pred_b20[idx] <- predict(fb, newdata = te)
  }
  sst <- sum((d$r_res - mean(d$r_res))^2)
  oos_lin <- 1 - sum((d$r_res - pred_lin)^2) / sst
  oos_cub <- 1 - sum((d$r_res - pred_cub)^2) / sst
  oos_b20 <- 1 - sum((d$r_res - pred_b20)^2) / sst

  # 3. Sieve 2SLS: linear vs cubic in p instrumented by z, z^2, z^3
  iv_cub <- fixest::feols(r_res ~ 1 | p_res + p2 + p3 ~ z_res + z2 + z3,
                          data = d, cluster = ~sector, notes = FALSE)
  ct <- summary(iv_cub)$coeftable

  res_list[[pt]] <- data.table(
    ptype       = pt,
    N           = nrow(d),
    rf_r2_lin   = unname(fixest::r2(m_lin, "r2")),
    rf_r2_cub   = unname(fixest::r2(m_cub, "r2")),
    rf_r2_bin20 = unname(fixest::r2(m_b20, "r2")),
    oos_r2_lin  = oos_lin,
    oos_r2_cub  = oos_cub,
    oos_r2_bin20 = oos_b20,
    oos_gain_cub_pp  = 100 * (oos_cub - oos_lin),
    oos_gain_b20_pp  = 100 * (oos_b20 - oos_lin),
    iv_b1       = unname(ct["fit_p_res", 1]),
    iv_b2       = unname(ct["fit_p2", 1]),
    iv_b2_se    = unname(ct["fit_p2", 2]),
    iv_b3       = unname(ct["fit_p3", 1]),
    iv_b3_se    = unname(ct["fit_p3", 2])
  )
}

out <- rbindlist(res_list)
out_path <- file.path(PATHS$out, "uk_nonlinear_single_index_R.csv")
fwrite(out, out_path)
cat(sprintf("Saved %s in %.2fs\n\n", out_path, proc.time()[["elapsed"]] - t0))
print(out[, .(ptype, N,
              rf_lin = round(rf_r2_lin, 4), rf_cub = round(rf_r2_cub, 4), rf_b20 = round(rf_r2_bin20, 4),
              oos_lin = round(oos_r2_lin, 4), oos_cub = round(oos_r2_cub, 4), oos_b20 = round(oos_r2_bin20, 4),
              gain_cub_pp = round(oos_gain_cub_pp, 3), gain_b20_pp = round(oos_gain_b20_pp, 3))])
cat("\nSieve 2SLS cubic terms:\n")
print(out[, .(ptype, b1 = round(iv_b1, 3), b2 = round(iv_b2, 3), b2_se = round(iv_b2_se, 3),
              b3 = round(iv_b3, 3), b3_se = round(iv_b3_se, 3))])
