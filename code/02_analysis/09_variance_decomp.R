# 06_variance_decomp.R
# Sequential variance decomposition (R^2, residual variance, residual SD) of
# log sale price (lp) and log asking rent (lr) on the exact England and Wales
# headline estimation sample (34,990 houses; 5,584 flats), plus persistent vs
# transitory residual decomposition and verification of the variance inequality
# Var(r_tilde) < Var(p*).

source("code/00_config.R")
source("code/lib/helpers.R")

cat("=== 06_variance_decomp.R: Sequential R^2 and Residual Variance Decomposition ===\n")

pairs_path <- file.path(PATHS$built, "q1_pairs_365_ext.parquet")
cols_needed <- c(
  "ptype", "sector", "yq", "lr", "lp", "fa", "sap",
  "lprev_x", "prev_x_year",
  "bedrooms", "bathrooms", "receptions", "floor_g",
  "ageband", "built_form", "property_type"
)

pairs <- read_parquet_dt(pairs_path, col_select = cols_needed)

decompose_sample <- function(dt, sample_label) {
  d <- prepare_gb_pair_sample(dt[ptype == sample_label],
                              inst_col = "lprev_x",
                              inst_year_col = "prev_x_year",
                              controls = "C2")

  N <- nrow(d)
  n_cells <- uniqueN(d$cell)
  var_p_raw <- var(d$lp)
  var_r_raw <- var(d$lr)
  sst_p <- sum((d$lp - mean(d$lp))^2)
  sst_r <- sum((d$lr - mean(d$lr))^2)

  # Fit lp and lr jointly in one multi-LHS fixest C++ call per specification
  fit_pair <- function(rhs_fe, has_within = TRUE) {
    mods <- fixest::feols(as.formula(paste0("c(lp, lr) ~ ", rhs_fe)),
                          data = d, notes = FALSE, warn = FALSE)
    mp <- mods[[1L]]
    mr <- mods[[2L]]
    ep <- resid(mp)
    er <- resid(mr)
    df_p <- degrees_freedom(mp, type = "resid")
    df_r <- degrees_freedom(mr, type = "resid")
    list(
      r2_p  = 1 - sum(ep^2) / sst_p,
      ar2_p = unname(fixest::r2(mp, type = "ar2")),
      wr2_p = if (has_within) unname(fixest::r2(mp, type = "wr2")) else NA_real_,
      sd_p  = sqrt(sum(ep^2) / df_p),
      r2_r  = 1 - sum(er^2) / sst_r,
      ar2_r = unname(fixest::r2(mr, type = "ar2")),
      wr2_r = if (has_within) unname(fixest::r2(mr, type = "wr2")) else NA_real_,
      sd_r  = sqrt(sum(er^2) / df_r)
    )
  }

  s_q   <- fit_pair("1 | yq", has_within = FALSE)
  s_c0  <- fit_pair("1 | cell", has_within = FALSE)
  s_fta <- fit_pair("log_fa + i(ageband) + i(built_form) + i(property_type) | cell", has_within = TRUE)
  c2_rhs <- "log_fa + sap + i(bedrooms) + i(bathrooms) + i(receptions) + i(floor_g) + i(ageband) + i(built_form) + i(property_type) | cell"
  s_c2  <- fit_pair(c2_rhs, has_within = TRUE)

  # Persistent price variance on the exact C2 estimation sample via single multi-LHS call
  c2_iv_rhs <- "log_fa + sap + i(bedrooms) + i(bathrooms) + i(receptions) + i(floor_g) + i(ageband) + i(built_form) + i(property_type) + i(z_year) | cell"
  mods_iv <- fixest::feols(as.formula(paste0("c(lp, lr, z_inst) ~ ", c2_iv_rhs)),
                           data = d, notes = FALSE, warn = FALSE)
  res_mat  <- resid(mods_iv)
  p_iv_res <- res_mat[, 1L]
  r_iv_res <- res_mat[, 2L]
  z_iv_res <- res_mat[, 3L]

  df_iv       <- degrees_freedom(mods_iv[[1L]], type = "resid")
  var_p_c2_iv <- sum(p_iv_res^2) / df_iv
  var_r_c2_iv <- sum(r_iv_res^2) / df_iv
  cov_pz      <- sum(p_iv_res * z_iv_res) / df_iv
  cov_rz      <- sum(r_iv_res * z_iv_res) / df_iv
  var_z       <- sum(z_iv_res^2) / df_iv
  fs_slope    <- cov_pz / var_z
  beta_iv     <- cov_rz / cov_pz
  beta_ols    <- sum(p_iv_res * r_iv_res) / sum(p_iv_res^2)

  m_ols_cl      <- fixest::feols(as.formula(paste0("lr ~ lp + ", c2_iv_rhs)),
                                 data = d, cluster = ~sector, notes = FALSE, warn = FALSE)
  se_ols_cl     <- unname(se(m_ols_cl)["lp"])
  m_ols_pure    <- fixest::feols(as.formula(paste0("lr ~ lp + ", c2_rhs)),
                                 data = d, cluster = ~sector, notes = FALSE, warn = FALSE)
  beta_ols_pure <- unname(coef(m_ols_pure)["lp"])
  se_ols_pure   <- unname(se(m_ols_pure)["lp"])

  persist_share_p <- cov_pz / var_p_c2_iv
  noise_share_p   <- 1 - persist_share_p

  seq_dt <- data.table(
    sample    = sample_label,
    N         = N,
    n_cells   = n_cells,
    step      = c("Unconditional",
                  "Quarter FE",
                  "Sector $\\times$ quarter FE",
                  "+ Basic structure (size, form, type, age)",
                  "+ Full controls (+ rooms, floor, energy)"),
    r2_lp     = c(0, s_q$r2_p, s_c0$r2_p, s_fta$r2_p, s_c2$r2_p),
    ar2_lp    = c(0, s_q$ar2_p, s_c0$ar2_p, s_fta$ar2_p, s_c2$ar2_p),
    wr2_lp    = c(NA_real_, NA_real_, 0, s_fta$wr2_p, s_c2$wr2_p),
    sd_lp_res = c(sqrt(var_p_raw), s_q$sd_p, s_c0$sd_p, s_fta$sd_p, s_c2$sd_p),
    r2_lr     = c(0, s_q$r2_r, s_c0$r2_r, s_fta$r2_r, s_c2$r2_r),
    ar2_lr    = c(0, s_q$ar2_r, s_c0$ar2_r, s_fta$ar2_r, s_c2$ar2_r),
    wr2_lr    = c(NA_real_, NA_real_, 0, s_fta$wr2_r, s_c2$wr2_r),
    sd_lr_res = c(sqrt(var_r_raw), s_q$sd_r, s_c0$sd_r, s_fta$sd_r, s_c2$sd_r)
  )

  persist_dt <- data.table(
    sample          = sample_label,
    N               = N,
    n_cells         = n_cells,
    df_resid        = df_iv,
    var_p_c2        = var_p_c2_iv,
    sd_p_c2         = sqrt(var_p_c2_iv),
    var_p_persist   = cov_pz,
    sd_p_persist    = sqrt(pmax(cov_pz, 0)),
    persist_share_p = persist_share_p,
    noise_share_p   = noise_share_p,
    var_r_c2        = var_r_c2_iv,
    sd_r_c2         = sqrt(var_r_c2_iv),
    ratio_var_r_to_p_persist = var_r_c2_iv / cov_pz,
    upper_bound_beta_if_no_r_noise = sqrt(var_r_c2_iv / cov_pz),
    beta_ols        = beta_ols,
    se_ols_cl       = se_ols_cl,
    beta_ols_pure   = beta_ols_pure,
    se_ols_pure     = se_ols_pure,
    beta_iv         = beta_iv,
    fs_slope        = fs_slope
  )

  list(seq = seq_dt, persist = persist_dt)
}

h_res <- decompose_sample(pairs, "house")
f_res <- decompose_sample(pairs, "flat")

seq_all     <- rbindlist(list(h_res$seq, f_res$seq))
persist_all <- rbindlist(list(h_res$persist, f_res$persist))

fwrite(seq_all, file.path(PATHS$out, "variance_decomp_seq_R.csv"))
fwrite(persist_all, file.path(PATHS$out, "variance_decomp_persist_R.csv"))

cat("\nSequential R^2, Adj R^2, Within R^2, and DOF-adjusted Residual SD:\n")
print(seq_all[, .(
  sample, N, n_cells, step,
  r2_lp = round(r2_lp, 4),
  ar2_lp = round(ar2_lp, 4),
  wr2_lp = round(wr2_lp, 4),
  sd_lp = round(sd_lp_res, 4),
  r2_lr = round(r2_lr, 4),
  ar2_lr = round(ar2_lr, 4),
  wr2_lr = round(wr2_lr, 4),
  sd_lr = round(sd_lr_res, 4)
)])

cat("\nPersistent vs Transitory Residual Variance (C2 + z_year, DOF-adjusted):\n")
print(persist_all[, .(
  sample, N, df_resid,
  var_p_c2 = round(var_p_c2, 5),
  var_p_persist = round(var_p_persist, 5),
  sd_p_persist = round(sd_p_persist, 4),
  noise_share_p = round(noise_share_p, 3),
  var_r_c2 = round(var_r_c2, 5),
  sd_r_c2 = round(sd_r_c2, 4),
  beta_ols = round(beta_ols, 4),
  se_ols = round(se_ols_cl, 4),
  beta_ols_pure = round(beta_ols_pure, 4),
  se_ols_pure = round(se_ols_pure, 4),
  beta_iv = round(beta_iv, 4)
)])
