# ==============================================================================
# 02a_england_survey_paid_rent.R
# England EHS/MVS cross-sectional paid-rent holdout and owner consumption by income.
# Ported from 02a_england_survey_paid_rent.py.
#
# Outputs (in out/consequences/):
#   england_paid_rent_holdout.csv
#   england_owner_consumption_shares.csv
#   england_survey_coverage.csv
#   england_survey_design.json
# ==============================================================================

source("code/03_consequences/00_consequences_helpers.R")

suppressPackageStartupMessages({
  library(Matrix)
  library(digest)
})

# ---- Helpers matching sklearn ColumnTransformer + weighted Ridge -------------
ehs_fit_ridge <- function(tr_dt, y, alpha = 3.0) {
  n <- nrow(tr_dt)
  # Numeric: log_area with median imputation, missing indicator, population-SD StandardScaler
  v <- suppressWarnings(as.numeric(tr_dt$log_area))
  na_mask <- is.na(v) | !is.finite(v)
  med <- median(v[!na_mask])
  v[na_mask] <- med
  has_na <- any(na_mask)
  num_mat <- if (has_na) cbind(log_area = v, log_area_miss = as.numeric(na_mask)) else cbind(log_area = v)
  mu <- colMeans(num_mat)
  sd_pop <- sqrt(colMeans((sweep(num_mat, 2L, mu, "-"))^2))
  sd_pop[sd_pop == 0] <- 1.0
  num_scaled <- sweep(sweep(num_mat, 2L, mu, "-"), 2L, sd_pop, "/")

  # Categorical: OneHotEncoder(handle_unknown='ignore')
  cats <- c("geo_region", "dwtype8", "dwage6x", "bedcat")
  cat_maps <- list()
  cat_mats <- list()
  for (col in cats) {
    cv <- as.character(tr_dt[[col]])
    lvls <- sort(unique(cv))
    cat_maps[[col]] <- lvls
    idx <- match(cv, lvls)
    cat_mats[[col]] <- sparseMatrix(i = seq_len(n), j = idx, x = 1.0, dims = c(n, length(lvls)))
  }

  X <- do.call(cbind, c(list(Matrix(num_scaled, sparse = TRUE)), cat_mats))
  w <- tr_dt$weight / mean(tr_dt$weight)
  p <- ncol(X)
  A <- cbind(Matrix(1.0, nrow = n, ncol = 1L, sparse = TRUE), X)
  sw <- sqrt(w)
  AW <- Diagonal(x = sw) %*% A
  H <- crossprod(AW)
  diag(H) <- diag(H) + c(0.0, rep(alpha, p))
  rhs <- as.numeric(crossprod(AW, sw * y))
  theta <- as.numeric(solve(H, rhs))

  list(
    intercept = theta[1L],
    coef      = theta[-1L],
    med       = med,
    has_na    = has_na,
    mu        = mu,
    sd_pop    = sd_pop,
    cats      = cats,
    cat_maps  = cat_maps
  )
}

ehs_predict_ridge <- function(mod, dt) {
  n <- nrow(dt)
  v <- suppressWarnings(as.numeric(dt$log_area))
  na_mask <- is.na(v) | !is.finite(v)
  v[na_mask] <- mod$med
  num_mat <- if (mod$has_na) cbind(log_area = v, log_area_miss = as.numeric(na_mask)) else cbind(log_area = v)
  num_scaled <- sweep(sweep(num_mat, 2L, mod$mu, "-"), 2L, mod$sd_pop, "/")

  cat_mats <- lapply(mod$cats, function(col) {
    lvls <- mod$cat_maps[[col]]
    cv <- as.character(dt[[col]])
    idx <- match(cv, lvls)
    ok <- !is.na(idx)
    sparseMatrix(i = which(ok), j = idx[ok], x = 1.0, dims = c(n, length(lvls)))
  })
  X <- do.call(cbind, c(list(Matrix(num_scaled, sparse = TRUE)), cat_mats))
  as.numeric(mod$intercept + X %*% mod$coef)
}

sha256_mod10_vec <- function(ids) {
  vapply(as.character(ids), function(s) {
    b <- as.integer(digest::digest(
      paste0("rent-equivalence-20261123|", s),
      algo = "sha256", serialize = FALSE, raw = TRUE
    )[1:8])
    rem <- 0L
    for (byte in b) rem <- (rem * 256L + byte) %% 10L
    rem
  }, integer(1L), USE.NAMES = FALSE)
}

run_england_survey <- function(return_inputs = FALSE) {
  BUILT <- PATHS$built
  STD   <- PATHS$std
  CACHE <- file.path(BUILT, "rent_forecast_20261123")
  dir.create(CACHE, recursive = TRUE, showWarnings = FALSE)

  records <- read_parquet_dt(file.path(STD, "gb_mvs2024.parquet"))
  stopifnot(!anyDuplicated(records, by = c("object_id", "side")))

  frame <- copy(records[side == "price"])
  setnames(frame, "value_nominal", "value")
  rentable <- records[
    side == "rent" & x_tenure == "private" &
      !(ifelse(is.na(flag_nonstandard_let), FALSE, as.logical(flag_nonstandard_let)))
  ][, .(object_id, rent = value_nominal)]

  data <- merge(frame, rentable, by = "object_id", all.x = TRUE, sort = FALSE)
  data[, log_area := ifelse(!is.na(floor_area_m2) & floor_area_m2 > 0, log(floor_area_m2), NA_real_)]
  data[, bedcat := as.character(ifelse(is.na(bedrooms), -1, bedrooms))]
  for (k in c("geo_region", "dwtype8", "dwage6x")) {
    v <- as.character(data[[k]])
    v[is.na(v)] <- "missing"
    set(data, j = k, value = v)
  }
  data[, split := sha256_mod10_vec(object_id)]

  private <- copy(data[!is.na(rent) & rent > 0])
  tr      <- private[split < 6L]
  cal     <- private[split %in% c(6L, 7L)]
  test    <- private[split >= 8L]
  owner   <- copy(data[x_tenure == "owner"])

  mod_rent <- ehs_fit_ridge(tr, log(tr$rent),  alpha = 3.0)
  mod_val  <- ehs_fit_ridge(tr, log(tr$value), alpha = 3.0)

  pred_base <- function(dt) exp(ehs_predict_ridge(mod_rent, dt))
  pred_prem <- function(dt) log(dt$value) - ehs_predict_ridge(mod_val, dt)

  p_tr <- pred_prem(tr)
  b_tr <- pred_base(tr)
  g <- sum(tr$weight * p_tr * log(tr$rent / b_tr)) / sum(tr$weight * p_tr^2)

  models <- c("traits", "estimated", "proportional", "value_only")
  make_pred_df <- function(dt) {
    b <- pred_base(dt)
    p <- pred_prem(dt)
    data.table(
      traits       = b,
      estimated    = b * exp(g * p),
      proportional = b * exp(p),
      value_only   = dt$value
    )
  }

  cal_pred <- make_pred_df(cal)
  norm_f   <- sum(cal$weight * cal$rent) / vapply(models, function(nm) sum(cal_pred[[nm]] * cal$weight), numeric(1L))

  P <- make_pred_df(test)
  for (nm in models) set(P, j = nm, value = P[[nm]] * norm_f[[nm]])

  if (!return_inputs) {
    arrow::write_parquet(P, file.path(CACHE, "england_mvs_heldout_predictions.parquet"))
    holdout_dt <- rbindlist(lapply(models, function(nm) {
      w_t <- test$weight
      r_t <- test$rent
      p_t <- P[[nm]]
      data.table(
        model    = nm,
        n        = nrow(test),
        ratio    = sum(w_t * p_t) / sum(w_t * r_t),
        mae      = sum(w_t * abs(p_t - r_t)) / sum(w_t),
        log_rmse = sqrt(sum(w_t * (log(p_t / r_t))^2) / sum(w_t))
      )
    }))
    write_cons_csv(holdout_dt, "england_paid_rent_holdout.csv")
  }

  hh_path <- file.path(PATHS$raw, "uk_ukds/raw/SN9441/extracted/UKDA-9441-stata/stata/stata13/interview_22_plus_23_eul.dta")
  inc <- as.data.table(haven::read_dta(hh_path, col_select = c("serialanon", "BHCinceqv5")))
  inc[, `:=`(serialanon = as.numeric(serialanon), BHCinceqv5 = as.numeric(BHCinceqv5))]
  stopifnot(uniqueN(inc$serialanon) == nrow(inc))

  owner[, serialanon := as.numeric(sub(".*:", "", object_id))]
  owner <- merge(owner, inc, by = "serialanon", all.x = TRUE, sort = FALSE)

  op <- make_pred_df(owner)
  for (nm in models) set(op, j = nm, value = op[[nm]] * norm_f[[nm]])

  if (return_inputs) {
    return(list(owner = owner, op = op, private = private))
  }

  w <- owner$weight
  scaled <- copy(op)
  for (nm in models) set(scaled, j = nm, value = scaled[[nm]] * w)

  eligible <- !is.na(owner$BHCinceqv5) & owner$BHCinceqv5 %in% 1:5
  ord <- order(owner$value)
  cw  <- cumsum(w[ord]) / sum(w)
  cuts <- approx(x = cw, y = owner$value[ord], xout = c(0.2, 0.4, 0.6, 0.8), rule = 2, ties = "ordered")$y
  val_bands <- 1L + findInterval(owner$value, cuts, left.open = TRUE)

  out_list <- list()
  for (spec in list(
    list(grp = "income", bands = owner$BHCinceqv5, valid = eligible),
    list(grp = "value",  bands = val_bands,        valid = rep(TRUE, nrow(owner)))
  )) {
    denom <- vapply(models, function(nm) sum(scaled[[nm]][spec$valid]), numeric(1L))
    for (k in 1:5) {
      I <- (!is.na(spec$bands) & spec$bands == k) & spec$valid
      sh <- vapply(models, function(nm) sum(scaled[[nm]][I]) / denom[[nm]], numeric(1L))
      out_list[[length(out_list) + 1L]] <- data.table(
        group        = spec$grp,
        quintile     = k,
        n            = sum(I),
        units        = sum(w[I]),
        traits       = sh[["traits"]],
        estimated    = sh[["estimated"]],
        proportional = sh[["proportional"]],
        value_only   = sh[["value_only"]]
      )
    }
  }
  tab <- rbindlist(out_list)
  write_cons_csv(tab, "england_owner_consumption_shares.csv")

  # National England check at coarsest common geography
  con <- db_connect_fast()
  on.exit(DBI::dbDisconnect(con, shutdown = TRUE), add = TRUE)
  lk_path <- file.path(PATHS$proj, "external/ons/lad23_rgn23_lookup.csv")
  lk <- unique(fread(lk_path, select = c("LAD23CD", "RGN23CD")))
  duckdb::duckdb_register(con, "lookup", as.data.frame(lk))
  ms_val_path <- find_derived_file("ms_stock_values.parquet")
  cases <- as.data.table(DBI::dbGetQuery(con, sprintf("
    WITH s AS (
      SELECT v.uprn, COALESCE(l.RGN23CD, v.rgn) AS geo_region, v.ptype AS kind, v.fa,
             ntile(5) OVER (ORDER BY v.V, v.uprn) AS band
      FROM '%s' v
      LEFT JOIN lookup l ON l.LAD23CD = v.lad
      WHERE v.tenure = 'owner' AND starts_with(v.lad, 'E')
    )
    SELECT s.*, p.yr
    FROM s
    JOIN '%s/uk_donors.parquet' p ON p.id = s.uprn::VARCHAR",
    ms_val_path, CACHE
  )))

  comp <- data.table(
    geo_region = owner$geo_region,
    kind       = owner$type,
    fa         = owner$floor_area_m2,
    value      = owner$value,
    weight     = owner$weight,
    band       = val_bands,
    money      = scaled$estimated
  )
  cases[, area_band := as.integer(cut(fa, breaks = c(-Inf, 65, 100, 140, Inf), right = FALSE, labels = FALSE)) - 1L]
  comp[,  area_band := as.integer(cut(fa, breaks = c(-Inf, 65, 100, 140, Inf), right = FALSE, labels = FALSE)) - 1L]

  keys <- c("geo_region", "kind", "area_band", "band")
  cov_list <- list()
  for (sp in list(list(lab = "test", d = cases[yr == 2020L]), list(lab = "all", d = cases))) {
    n_tab <- sp$d[, .(switchers = .N), by = keys]
    a <- merge(comp, n_tab, by = keys, all.x = TRUE, sort = FALSE)
    a[is.na(switchers), switchers := 0L]
    for (k in 0:5) {
      x <- if (k == 0L) a else a[band == k]
      for (minimum in c(1L, 5L, 10L)) {
        mask <- x$switchers >= minimum
        cov_list[[length(cov_list) + 1L]] <- data.table(
          band           = k,
          donor_period   = sp$lab,
          minimum_donors = minimum,
          sample_rows    = nrow(x),
          money_coverage = sum(x$money[mask]) / sum(x$money),
          unit_coverage  = sum(x$weight[mask]) / sum(x$weight)
        )
      }
    }
  }
  write_cons_csv(rbindlist(cov_list), "england_survey_coverage.csv")

  paired <- test$weight * (abs(P$estimated - test$rent) - abs(P$traits - test$rent))
  set.seed(20261123L)
  draw <- matrix(rexp(1000L * nrow(test), rate = 1), nrow = 1000L, ncol = nrow(test))
  ci <- as.numeric(quantile((draw %*% paired) / (draw %*% test$weight), probs = c(0.025, 0.975)))

  meta <- list(
    training                   = nrow(tr),
    calibration                = nrow(cal),
    test                       = nrow(test),
    owners                     = nrow(owner),
    owners_with_income         = sum(eligible),
    weighted_share_with_income = sum(w[eligible]) / sum(w),
    price_slope                = g,
    mae_diff_individual_ci     = ci
  )
  jsonlite::write_json(meta, file.path(CONS_OUT, "england_survey_design.json"),
                       auto_unbox = TRUE, pretty = TRUE, digits = NA)
  print(holdout_dt)
  print(tab)
  invisible(list(meta = meta, holdout = holdout_dt, shares = tab))
}

if (sys.nframe() == 0L) {
  run_england_survey(return_inputs = FALSE)
}
