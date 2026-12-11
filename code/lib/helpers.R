# High-performance estimation and journal-table export helpers in R
# Uses arrow/duckdb for Parquet ingestion, data.table + collapse for fast
# panel/grouped operations, and fixest for multi-way FE OLS/2SLS and C++ FWL demeaning.

db_connect_fast <- function(read_only = FALSE) {
  con <- DBI::dbConnect(duckdb::duckdb(), read_only = read_only)
  DBI::dbExecute(con, sprintf("SET threads = %d", DUCKDB_THREADS))
  DBI::dbExecute(con, sprintf("SET memory_limit = '%s'", DUCKDB_MEM))
  DBI::dbExecute(con, "SET preserve_insertion_order = false")
  con
}

read_parquet_dt <- function(path, col_select = NULL) {
  if (!file.exists(path)) {
    stop("Parquet file not found: ", path)
  }
  if (is.null(col_select)) {
    dt <- data.table::setDT(arrow::read_parquet(path))
  } else {
    dt <- data.table::setDT(arrow::read_parquet(path, col_select = tidyselect::all_of(col_select)))
  }
  dt
}

# Separate 1st and 99th percentile trims of ln_r and ln_p within period x type (SPEC 3.7)
trim_separate_pct <- function(dt, r_col = "ln_r", p_col = "ln_p",
                              by_cols = c("period", "type"),
                              lo = 0.01, hi = 0.99) {
  d <- copy(dt)
  d[, `:=`(
    .r_lo = quantile(get(r_col), probs = lo, na.rm = TRUE, names = FALSE),
    .r_hi = quantile(get(r_col), probs = hi, na.rm = TRUE, names = FALSE),
    .p_lo = quantile(get(p_col), probs = lo, na.rm = TRUE, names = FALSE),
    .p_hi = quantile(get(p_col), probs = hi, na.rm = TRUE, names = FALSE)
  ), by = by_cols]
  out <- d[get(r_col) >= .r_lo & get(r_col) <= .r_hi &
           get(p_col) >= .p_lo & get(p_col) <= .p_hi]
  out[, c(".r_lo", ".r_hi", ".p_lo", ".p_hi") := NULL]
  out
}

# Fast equal-sized bin assignment without dplyr
fast_ntile <- function(x, n_bins = 20L) {
  n <- length(x)
  as.integer(ceiling(data.table::frank(x, ties.method = "first", na.last = "keep") * n_bins / n))
}

# Vectorized cluster-level Bayesian bootstrap (Rubin / Andrews-Moon-Shapiro 2026)
# Takes FWL-residualized vectors (y_res, x_res, z_res) and cluster ids.
# Uses collapse::qG + collapse::fsum + BLAS crossprod to compute all B draws at once.
bayes_boot_iv_vec <- function(y_res, x_res, z_res, cluster_id,
                              B = N_BOOT_DEFAULT, seed = WRCB_SEED,
                              base_weights = NULL) {
  set.seed(seed)
  cl_idx <- collapse::qG(cluster_id, sort = TRUE)
  G <- attr(cl_idx, "N.groups")

  if (is.null(base_weights)) {
    num_g <- collapse::fsum(z_res * y_res, g = cl_idx)
    den_g <- collapse::fsum(z_res * x_res, g = cl_idx)
    z2_g  <- collapse::fsum(z_res * z_res, g = cl_idx)
  } else {
    num_g <- collapse::fsum(base_weights * z_res * y_res, g = cl_idx)
    den_g <- collapse::fsum(base_weights * z_res * x_res, g = cl_idx)
    z2_g  <- collapse::fsum(base_weights * z_res * z_res, g = cl_idx)
  }

  W <- matrix(rexp(G * B, rate = 1), nrow = G, ncol = B)
  rf_draws <- as.numeric(crossprod(W, num_g))
  fs_draws <- as.numeric(crossprod(W, den_g))
  z2_draws <- as.numeric(crossprod(W, z2_g))

  beta_draws <- rf_draws / fs_draws

  list(
    beta_point = sum(num_g) / sum(den_g),
    beta_ci_lo = unname(quantile(beta_draws, 0.025, na.rm = TRUE)),
    beta_ci_hi = unname(quantile(beta_draws, 0.975, na.rm = TRUE)),
    beta_sd    = sd(beta_draws, na.rm = TRUE),
    fs_point   = sum(den_g) / sum(z2_g),
    n_clusters = G,
    draws      = beta_draws
  )
}

# Shared high-speed sample preparation for England & Wales pair regressions
# Uses integer .GRP cell IDs and data.table::na.omit instead of string paste0 / base complete.cases
prepare_gb_pair_sample <- function(dt, inst_col = "lprev_x", inst_year_col = "prev_x_year",
                                   controls = "C2") {
  if (controls == "C2") {
    raw_req <- c("sector", "yq", "lr", "lp", "fa", "sap", inst_col, inst_year_col,
                 "bedrooms", "bathrooms", "receptions", "floor_g", "ageband",
                 "built_form", "property_type")
  } else if (controls == "FTA") {
    raw_req <- c("sector", "yq", "lr", "lp", "fa", inst_col, inst_year_col,
                 "ageband", "built_form", "property_type")
  } else if (controls == "C0") {
    raw_req <- c("sector", "yq", "lr", "lp", inst_col, inst_year_col)
  } else {
    stop("Unknown controls specification: ", controls)
  }

  d <- na.omit(dt, cols = raw_req)
  d <- copy(d)
  if ("fa" %in% raw_req) {
    d[, log_fa := log(fa)]
    d <- d[is.finite(log_fa)]
  }
  d[, `:=`(
    z_inst = get(inst_col),
    z_year = as.integer(get(inst_year_col)),
    cell   = .GRP
  ), by = .(sector, yq)]

  # Exact non-singleton cell filter
  d[, .n_cell := .N, by = cell]
  d <- d[.n_cell > 1L]
  d[, .n_cell := NULL]
  d
}

# Fast two-way residualization + IV via fixest::feols with multi-LHS C++ demeaning
run_gb_pair_iv <- function(dt, inst_col, inst_year_col,
                           controls = "C2",
                           cluster_col = "sector",
                           run_boot = TRUE, B = N_BOOT_DEFAULT,
                           return_model = FALSE) {
  d <- prepare_gb_pair_sample(dt, inst_col = inst_col, inst_year_col = inst_year_col,
                              controls = controls)

  rhs_ctrl <- switch(
    controls,
    "C2"  = "log_fa + sap + i(bedrooms) + i(bathrooms) + i(receptions) + i(floor_g) + i(ageband) + i(built_form) + i(property_type) + i(z_year)",
    "FTA" = "log_fa + i(ageband) + i(built_form) + i(property_type) + i(z_year)",
    "C0"  = "i(z_year)"
  )
  fml <- as.formula(paste0("lr ~ ", rhs_ctrl, " | cell | lp ~ z_inst"))

  est <- fixest::feols(fml, data = d, cluster = as.formula(paste0("~", cluster_col)),
                       notes = FALSE, warn = FALSE)
  beta_hat <- unname(coef(est)["fit_lp"])
  se_hat   <- unname(se(est)["fit_lp"])
  fs_mod   <- est$iv_first_stage$lp
  fs_coef  <- unname(coef(fs_mod)["z_inst"])
  fs_f     <- unname(fitstat(est, "ivf1", simplify = TRUE)$stat)

  out <- data.table(
    controls      = controls,
    instrument    = inst_col,
    N             = nobs(est),
    n_clusters    = uniqueN(d[[cluster_col]]),
    beta          = beta_hat,
    se_cluster    = se_hat,
    first_stage   = fs_coef,
    first_stage_F = fs_f,
    boot_se       = NA_real_,
    boot_lo       = NA_real_,
    boot_hi       = NA_real_
  )

  if (run_boot) {
    # Single multi-LHS fixest call: demeans shared X and cell FE once in C++ across lr, lp, z_inst
    fwl_mods <- fixest::feols(
      as.formula(paste0("c(lr, lp, z_inst) ~ ", rhs_ctrl, " | cell")),
      data = d, notes = FALSE, warn = FALSE
    )
    res_mat <- resid(fwl_mods)
    bb <- bayes_boot_iv_vec(res_mat[, 1L], res_mat[, 2L], res_mat[, 3L], d[[cluster_col]], B = B)
    out[, `:=`(boot_se = bb$beta_sd, boot_lo = bb$beta_ci_lo, boot_hi = bb$beta_ci_hi)]
  }

  if (return_model) return(list(summary = out, model = est))
  out
}

# ------------------------------------------------------------------
# Journal-standard LaTeX table formatting & dual-destination writer
# Matches AER / JF / QJE booktabs house style (standard errors in parentheses,
# numbered columns, full-width tabular*, methodology-only bottom caption).
# Writes simultaneously to replication_R/output/tables/ and Paper/V1/tables/.
# ------------------------------------------------------------------
fmt_num <- function(x, digits = 3L) {
  out <- ifelse(is.na(x) | !is.finite(x), "", sprintf(paste0("%.", digits, "f"), x))
  sub("^-", "$-$", out)
}

sig_stars <- function(est, se) {
  z <- ifelse(is.na(est) | is.na(se) | !is.finite(est) | !is.finite(se) | se <= 0, NA_real_, abs(est / se))
  ifelse(is.na(z), "",
         ifelse(z >= 2.575829, "$^{***}$",
                ifelse(z >= 1.959964, "$^{**}$",
                       ifelse(z >= 1.644854, "$^{*}$", ""))))
}

fmt_coef <- function(est, se, digits = 3L) {
  base <- fmt_num(est, digits)
  st   <- sig_stars(est, se)
  ifelse(base == "", "", paste0(base, st))
}

fmt_se <- function(x, digits = 3L) {
  ifelse(is.na(x) | !is.finite(x), "", sprintf(paste0("(%.", digits, "f)"), x))
}

fmt_int <- function(x) {
  ifelse(is.na(x) | !is.finite(x), "", formatC(as.integer(round(x)), format = "d", big.mark = ","))
}

write_journal_table <- function(filename, lines) {
  out1 <- file.path(PATHS$out_tab, filename)
  writeLines(lines, con = out1, useBytes = TRUE)
  invisible(out1)
}


# Resolve an upstream non-confidential aggregate CSV:
# prefers package-local out/upstream/<basename>, falls back to parent workspace.
resolve_upstream <- function(rel_path) {
  local_p <- file.path(PATHS$out, "upstream", basename(rel_path))
  if (file.exists(local_p)) return(local_p)
  alt_p <- file.path(PATHS$proj, rel_path)
  if (file.exists(alt_p)) return(alt_p)
  stop("Upstream aggregate CSV not found: ", rel_path, " (checked ", local_p, " and ", alt_p, ")")
}
