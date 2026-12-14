# ==============================================================================
# 01_rent_forecast_oos.R
# First observed owner-to-rental listings and panel transitions (UK, US, Taiwan).
# Out-of-sample rent forecast comparison: traits, estimated, proportional, floor_one.
# Ported from 01_rent_forecast_oos.py.
#
# Outputs (in out/consequences/):
#   uk_scores.csv, us_scores.csv, tw_scores.csv
#   uk_design.json, us_design.json, tw_design.json
# ==============================================================================

source("code/03_consequences/00_consequences_helpers.R")

suppressPackageStartupMessages({
  library(Matrix)
  library(digest)
})

BUILT <- PATHS$built
STD   <- PATHS$std
CACHE <- file.path(BUILT, "rent_forecast_20261123")
dir.create(CACHE, recursive = TRUE, showWarnings = FALSE)

YEARS <- list(
  uk = c(2015L, 2019L, 2020L),
  us = c(1991L, 2019L, 2023L),
  tw = c(2016L, 2023L, 2025L)
)
STEP   <- c(uk = 1L, us = 2L, tw = 1L)
MODELS <- c("traits", "estimated", "proportional", "floor_one")

# ---- Build market panel in DuckDB --------------------------------------------
build_market <- function(con, market) {
  for (tbl in c("rents", "owners", "sales", "targets", "pairs",
                "rentref_units", "rentref_geo", "rentref_parent", "rentref_national",
                "priceref_units", "priceref_geo", "priceref_parent", "priceref_national")) {
    DBI::dbExecute(con, sprintf("DROP TABLE IF EXISTS %s", tbl))
  }
  DBI::dbExecute(con, "DROP VIEW IF EXISTS records")

  if (market == "uk") {
    DBI::dbExecute(con, sprintf("
      CREATE TABLE rents AS
      SELECT uprn::VARCHAR AS id, CAST(d AS DATE) AS dt, annual_rent AS amount,
             sector AS geo, district AS parent, ptype AS kind, TRUE AS eligible
      FROM '%s/base.parquet'
      WHERE market = 'rent' AND uprn IS NOT NULL AND sector IS NOT NULL
        AND ptype IN ('house', 'flat') AND d BETWEEN '2009-01-01' AND '2020-12-31'
        AND annual_rent BETWEEN 2000 AND 500000
      QUALIFY row_number() OVER (
        PARTITION BY uprn, listing_id ORDER BY d, source_chunk, source_record_number
      ) = 1", BUILT))

    DBI::dbExecute(con, sprintf("
      CREATE TABLE owners AS
      SELECT uprn::VARCHAR AS id, cd, sector AS geo, district AS parent, ptype AS kind,
             ln(fa) AS size, rooms AS bedrooms, sap AS quality, built_form AS form,
             age_g AS vintage, lad AS region
      FROM '%s/ms_stock.parquet' WHERE tenure = 'owner'", BUILT))

    DBI::dbExecute(con, sprintf("
      CREATE TABLE sales AS
      SELECT p.uprn::VARCHAR AS id, CAST(p.d AS DATE) AS dt, median(p.price) AS price,
             s.sector AS geo, s.district AS parent, s.ptype AS kind
      FROM '%s/ms_sales.parquet' p
      JOIN '%s/ms_stock.parquet' s USING (uprn)
      GROUP BY ALL", BUILT, BUILT))
  } else {
    src    <- file.path(STD, if (market == "us") "us_ahs.parquet" else "taiwan.parquet")
    where  <- if (market == "us") "WHERE starts_with(frame, 'N')" else "WHERE type = 'flat'"
    geo    <- if (market == "us") "geo_metro" else "geo_township"
    parent <- if (market == "us") "geo_region" else "geo_county"

    DBI::dbExecute(con, sprintf("
      CREATE VIEW records AS
      SELECT *, COALESCE(%s, %s, 'unknown') AS geo,
             COALESCE(%s, 'unknown') AS parent
      FROM '%s' %s", geo, parent, parent, src, where))

    DBI::dbExecute(con, "
      CREATE TABLE rents AS
      SELECT object_id AS id, CAST(date AS DATE) AS dt, value_nominal AS amount,
             geo, parent, type AS kind,
             NOT (COALESCE(flag_social, FALSE) OR COALESCE(flag_regulated, FALSE)
                  OR COALESCE(flag_nonstandard_let, FALSE) OR COALESCE(flag_renewal, FALSE)) AS eligible
      FROM records WHERE side = 'rent' AND value_nominal > 0")

    attrs <- if (market == "us") {
      "rooms, bathrooms AS quality, units_in_structure AS form, built_code AS vintage, weight"
    } else {
      "rooms, trait_baths AS quality, trait_btype AS form, trait_age_band AS vintage, weight"
    }

    DBI::dbExecute(con, sprintf("
      CREATE TABLE sales AS
      SELECT object_id AS id, CAST(date AS DATE) AS dt, value_nominal AS price,
             geo, parent, type AS kind, ln(NULLIF(floor_area_m2, 0)) AS size,
             bedrooms, %s, parent AS region
      FROM records WHERE side = 'price' AND value_nominal > 0
      QUALIFY row_number() OVER (
        PARTITION BY object_id, date ORDER BY obs_id, value_nominal
      ) = 1", attrs))
  }

  DBI::dbExecute(con, "
    CREATE TABLE targets AS
    WITH firstday AS (
      SELECT id, min(dt) AS dt FROM rents WHERE id IS NOT NULL GROUP BY id
    )
    SELECT f.id, f.dt, median(r.amount) AS amount
    FROM firstday f JOIN rents r USING (id, dt)
    GROUP BY f.id, f.dt
    HAVING bool_and(r.eligible)")

  yr_cfg    <- YEARS[[market]]
  first_yr  <- yr_cfg[1L]
  last_yr   <- yr_cfg[3L]
  step      <- STEP[[market]]
  attrs_sel <- if (market == "uk") {
    "o.size, o.bedrooms, o.quality, o.form, o.vintage, o.region, 1.0 AS weight"
  } else {
    "p.size, p.bedrooms, p.quality, p.form, p.vintage, p.region, p.weight"
  }
  ownerjoin <- if (market == "uk") "JOIN owners o ON o.id = t.id AND o.cd <= t.origin" else ""
  dated     <- if (market == "us") "AND year(p.dt) = year(t.origin)" else ""

  DBI::dbExecute(con, sprintf("
    CREATE TABLE pairs AS
    SELECT t.id, t.dt, t.origin, year(t.dt) AS yr, p.dt AS sale_date,
           p.price, p.geo, p.parent, p.kind, %s
    FROM (
      SELECT *, make_date(year(dt) - %d, 12, 31) AS origin
      FROM targets
      WHERE year(dt) BETWEEN %d AND %d
    ) t
    ASOF JOIN (SELECT * FROM sales WHERE id IS NOT NULL) p
      ON t.id = p.id AND t.origin >= p.dt
    %s
    WHERE p.price > 0 %s", attrs_sel, step, first_yr, last_yr, ownerjoin, dated))

  for (spec in list(
    list(tbl = "rents", var = "amount", alias = "rentref", extra = "AND eligible"),
    list(tbl = "sales", var = "price",  alias = "priceref", extra = "")
  )) {
    DBI::dbExecute(con, sprintf("
      CREATE TABLE %s_units AS
      SELECT id, year(dt) AS y, geo, parent, kind, median(%s) AS v
      FROM %s WHERE id IS NOT NULL %s
      GROUP BY ALL", spec$alias, spec$var, spec$tbl, spec$extra))
    for (lev in c("geo", "parent", "national")) {
      keys <- if (lev == "national") "" else paste0(lev, ",")
      DBI::dbExecute(con, sprintf("
        CREATE TABLE %s_%s AS
        SELECT y, %s kind, median(v) AS m, count(*) AS n
        FROM %s_units GROUP BY ALL", spec$alias, lev, keys, spec$alias))
    }
  }

  joins <- character()
  for (sp in list(
    list(prefix = "r", alias = "rentref",  yr = "year(p.origin)"),
    list(prefix = "s", alias = "priceref", yr = "year(p.sale_date)")
  )) {
    for (lev in c("geo", "parent", "national")) {
      cond <- if (lev == "national") "" else sprintf(" AND p.%s = %s%s.%s", lev, sp$prefix, lev, lev)
      joins <- c(joins, sprintf(
        "LEFT JOIN %s_%s %s%s ON %s%s.y = %s AND p.kind = %s%s.kind%s",
        sp$alias, lev, sp$prefix, lev, sp$prefix, lev, sp$yr, sp$prefix, lev, cond
      ))
    }
  }
  ref_expr <- function(k) {
    sprintf("COALESCE(CASE WHEN %sgeo.n >= 10 THEN %sgeo.m END, CASE WHEN %sparent.n >= 10 THEN %sparent.m END, %snational.m)",
            k, k, k, k, k)
  }

  w <- as.data.table(DBI::dbGetQuery(con, sprintf("
    SELECT p.*, %s AS anchor, ln(p.price / %s) AS relprice,
           datediff('day', sale_date, origin) / 365.25 AS elapsed
    FROM pairs p %s
    WHERE %s > 0 AND %s > 0
    ORDER BY p.id",
    ref_expr("r"), ref_expr("s"), paste(joins, collapse = " "),
    ref_expr("r"), ref_expr("s")
  )))

  stopifnot(uniqueN(w$id) == nrow(w), all(w$sale_date <= w$origin), all(w$origin < w$dt))
  w
}

# ---- Sparse feature preprocessor + exact weighted Ridge (matching sklearn) ---
fit_design_matrix <- function(train_dt, num_cols, cat_cols, min_freq = 5L) {
  n <- nrow(train_dt)
  # 1. Numeric: median imputation + missing indicator + population-SD StandardScaler
  num_list <- list()
  medians  <- list()
  has_na   <- list()
  for (col in num_cols) {
    v <- suppressWarnings(as.numeric(train_dt[[col]]))
    na_mask <- is.na(v) | !is.finite(v)
    if (all(na_mask)) {
      medians[[col]] <- NA_real_
      has_na[[col]]  <- FALSE
      next
    }
    med <- median(v[!na_mask])
    medians[[col]] <- med
    v[na_mask] <- med
    num_list[[col]] <- v
    if (any(na_mask)) {
      has_na[[col]] <- TRUE
      num_list[[paste0(col, "_miss")]] <- as.numeric(na_mask)
    } else {
      has_na[[col]] <- FALSE
    }
  }
  num_mat <- do.call(cbind, num_list)
  mu <- colMeans(num_mat)
  sd_pop <- sqrt(colMeans((sweep(num_mat, 2L, mu, "-"))^2))
  sd_pop[sd_pop == 0] <- 1.0
  num_scaled <- sweep(sweep(num_mat, 2L, mu, "-"), 2L, sd_pop, "/")

  # 2. Categorical: OneHotEncoder(handle_unknown='ignore', min_frequency=min_freq)
  cat_maps <- list()
  cat_mats <- list()
  for (col in cat_cols) {
    v <- as.character(train_dt[[col]])
    v[is.na(v)] <- "missing"
    tab <- table(v)
    freq_lvls <- sort(names(tab[tab >= min_freq]))
    infreq_lvls <- names(tab[tab < min_freq])
    has_infreq <- length(infreq_lvls) > 0L
    n_cols <- length(freq_lvls) + as.integer(has_infreq)
    cat_maps[[col]] <- list(freq = freq_lvls, infreq = infreq_lvls, has_infreq = has_infreq, n_cols = n_cols)

    idx <- match(v, freq_lvls)
    if (has_infreq) {
      is_inf <- is.na(idx) & (v %in% infreq_lvls)
      idx[is_inf] <- length(freq_lvls) + 1L
    }
    ok <- !is.na(idx)
    cat_mats[[col]] <- sparseMatrix(i = which(ok), j = idx[ok], x = 1.0, dims = c(n, n_cols))
  }

  X <- do.call(cbind, c(list(Matrix(num_scaled, sparse = TRUE)), cat_mats))
  list(
    X = X,
    spec = list(
      num_cols = num_cols, cat_cols = cat_cols,
      medians = medians, has_na = has_na, mu = mu, sd_pop = sd_pop,
      cat_maps = cat_maps
    )
  )
}

transform_design_matrix <- function(dt, spec) {
  n <- nrow(dt)
  num_list <- list()
  for (col in spec$num_cols) {
    med <- spec$medians[[col]]
    if (is.na(med)) next
    v <- suppressWarnings(as.numeric(dt[[col]]))
    na_mask <- is.na(v) | !is.finite(v)
    v[na_mask] <- med
    num_list[[col]] <- v
    if (isTRUE(spec$has_na[[col]])) {
      num_list[[paste0(col, "_miss")]] <- as.numeric(na_mask)
    }
  }
  num_mat <- do.call(cbind, num_list)
  num_scaled <- sweep(sweep(num_mat, 2L, spec$mu, "-"), 2L, spec$sd_pop, "/")

  cat_mats <- list()
  for (col in spec$cat_cols) {
    cm <- spec$cat_maps[[col]]
    v <- as.character(dt[[col]])
    v[is.na(v)] <- "missing"
    idx <- match(v, cm$freq)
    if (cm$has_infreq) {
      is_inf <- is.na(idx) & (v %in% cm$infreq)
      idx[is_inf] <- length(cm$freq) + 1L
    }
    ok <- !is.na(idx)
    cat_mats[[col]] <- sparseMatrix(i = which(ok), j = idx[ok], x = 1.0, dims = c(n, cm$n_cols))
  }
  do.call(cbind, c(list(Matrix(num_scaled, sparse = TRUE)), cat_mats))
}

fit_ridge_weighted <- function(X, y, w, alpha = 10.0) {
  # Solves min_{b0, b} sum_i w_i (y_i - b0 - x_i' b)^2 + alpha * ||b||^2
  n <- nrow(X)
  p <- ncol(X)
  A <- cbind(Matrix(1.0, nrow = n, ncol = 1L, sparse = TRUE), X)
  sw <- sqrt(w)
  AW <- Diagonal(x = sw) %*% A
  H <- crossprod(AW)
  diag(H) <- diag(H) + c(0.0, rep(alpha, p))
  rhs <- as.numeric(crossprod(AW, sw * y))
  theta <- as.numeric(solve(H, rhs))
  list(intercept = theta[1L], coef = theta[-1L])
}

predict_ridge <- function(mod, X) {
  as.numeric(mod$intercept + X %*% mod$coef)
}

get_outcomes <- function(con, ids) {
  req <- data.frame(id = as.character(ids), stringsAsFactors = FALSE)
  duckdb::duckdb_register(con, "requested", req)
  on.exit(duckdb::duckdb_unregister(con, "requested"), add = TRUE)
  res <- DBI::dbGetQuery(con, "SELECT id, amount FROM targets JOIN requested USING (id)")
  idx <- match(as.character(ids), res$id)
  o <- as.numeric(res$amount[idx])
  stopifnot(all(is.finite(o)), all(o > 0))
  o
}

# ---- Run forecast for one market ---------------------------------------------
run_forecast <- function(con, m, w) {
  yr_cfg <- YEARS[[m]]
  cal_yr <- yr_cfg[2L]
  w <- copy(w)
  w[, log_anchor := log(anchor)]
  for (col in c("kind", "geo", "parent", "vintage", "form")) {
    v <- as.character(w[[col]])
    v[is.na(v)] <- "missing"
    set(w, j = col, value = v)
  }
  for (col in c("size", "bedrooms", "elapsed", "quality")) {
    set(w, j = col, value = suppressWarnings(as.numeric(w[[col]])))
  }

  train <- w[yr < cal_yr]
  cal   <- w[yr == cal_yr]
  test  <- w[yr > cal_yr]
  stopifnot(length(intersect(train$id, test$id)) == 0L,
            length(intersect(cal$id, test$id)) == 0L)

  y  <- get_outcomes(con, train$id)
  wy <- train$weight / mean(train$weight)

  num_cols <- c("size", "bedrooms", "quality", "elapsed", "log_anchor")
  cat_cols <- c("kind", "geo", "parent", "vintage", "form")

  des       <- fit_design_matrix(train, num_cols, cat_cols, min_freq = 5L)
  X_train   <- des$X
  X_cal     <- transform_design_matrix(cal, des$spec)
  X_test    <- transform_design_matrix(test, des$spec)

  mod_rent  <- fit_ridge_weighted(X_train, log(y / train$anchor), wy, alpha = 10.0)
  mod_price <- fit_ridge_weighted(X_train, train$relprice,        wy, alpha = 10.0)

  pieces <- function(dt, Xmat) {
    baseline <- dt$anchor * exp(predict_ridge(mod_rent, Xmat))
    premium  <- dt$relprice - predict_ridge(mod_price, Xmat)
    list(b = baseline, p = premium)
  }

  tr_pc <- pieces(train, X_train)
  g <- sum(wy * tr_pc$p * log(y / tr_pc$b)) / sum(wy * tr_pc$p^2)

  make_preds <- function(dt, Xmat) {
    pc <- pieces(dt, Xmat)
    mat <- cbind(
      traits       = pc$b,
      estimated    = pc$b * exp(g * pc$p),
      proportional = pc$b * exp(pc$p),
      floor_one    = pc$b * exp(pmax(0, pc$p))
    )
    list(mat = mat, p = pc$p)
  }

  cal_pr <- make_preds(cal, X_cal)
  yc     <- get_outcomes(con, cal$id)
  scale_f <- sum(cal$weight * yc) / colSums(cal_pr$mat * cal$weight)

  test_pr <- make_preds(test, X_test)
  pred    <- sweep(test_pr$mat, 2L, scale_f, "*")
  premium <- test_pr$p

  save_dt <- test[, .(id, yr, geo, parent, kind, price, weight)]
  save_dt[, premium := premium]
  cuts <- as.numeric(quantile(tr_pc$p, probs = c(0.2, 0.4, 0.6, 0.8), type = 7))
  save_dt[, band := 1L + findInterval(premium, cuts, left.open = TRUE)]
  for (nm in MODELS) save_dt[, (nm) := pred[, nm]]

  pred_path <- file.path(CACHE, paste0(m, "_predictions.parquet"))
  arrow::write_parquet(save_dt, pred_path)
  digest_hex <- digest::digest(file = pred_path, algo = "sha256")

  testobs <- get_outcomes(con, save_dt$id)
  scored  <- as.data.table(arrow::read_parquet(pred_path))
  scored[, observed := testobs]

  tot_obs <- sum(scored$weight * scored$observed)
  tot_mod <- sapply(MODELS, function(nm) sum(scored$weight * scored[[nm]]))

  score_grp <- function(df, grp_label) {
    w_v <- df$weight
    act <- df$observed
    w_sum <- sum(w_v)
    rbindlist(lapply(MODELS, function(nm) {
      fc <- df[[nm]]
      data.table(
        group           = grp_label,
        model           = nm,
        n               = nrow(df),
        clusters        = uniqueN(df$geo),
        ratio           = (sum(w_v * fc) / w_sum) / (sum(w_v * act) / w_sum),
        mae             = sum(w_v * abs(act - fc)) / w_sum,
        log_rmse        = sqrt(sum(w_v * (log(fc / act))^2) / w_sum),
        actual_share    = sum(w_v * act) / tot_obs,
        predicted_share = sum(w_v * fc) / tot_mod[[nm]]
      )
    }))
  }

  summary_list <- list(score_grp(scored, "all"))
  for (col in c("band", "yr", "kind")) {
    vals <- sort(unique(scored[[col]]))
    for (k in vals) {
      summary_list[[length(summary_list) + 1L]] <- score_grp(scored[get(col) == k], paste0(col, "=", k))
    }
  }
  summary_dt <- rbindlist(summary_list)
  write_cons_csv(summary_dt, paste0(m, "_scores.csv"))

  # Paired cluster-resampling intervals
  grp <- scored[, .(
    errdiff        = sum(weight * (abs(estimated - observed) - abs(traits - observed))),
    gap            = sum(weight * (estimated - traits)),
    weight         = sum(weight),
    observed_money = sum(weight * observed)
  ), by = geo]
  setorder(grp, geo)
  set.seed(20261123L)
  G <- nrow(grp)
  E_mat <- matrix(rexp(1000L * G, rate = 1), nrow = 1000L, ncol = G)
  reps  <- E_mat %*% as.matrix(grp[, .(errdiff, gap, weight, observed_money)])

  meta <- list(
    train               = nrow(train),
    calibration         = nrow(cal),
    test                = nrow(test),
    first_train         = min(train$yr),
    last_train          = max(train$yr),
    cal_year            = cal_yr,
    test_years          = sort(unique(as.integer(test$yr))),
    price_coefficient   = g,
    calibration_factors = as.list(scale_f),
    forecast_sha256     = digest_hex,
    mae_diff_ci         = as.numeric(quantile(reps[, 1L] / reps[, 3L], probs = c(0.025, 0.975))),
    level_ratio_diff_ci = as.numeric(quantile(reps[, 2L] / reps[, 4L], probs = c(0.025, 0.975)))
  )
  jsonlite::write_json(meta, file.path(CONS_OUT, paste0(m, "_design.json")),
                       auto_unbox = TRUE, pretty = TRUE, digits = NA)

  donors_dt <- w[, .(id, yr, kind, parent, geo, bedrooms, relprice, form, price, origin, sale_date)]
  arrow::write_parquet(donors_dt, file.path(CACHE, paste0(m, "_donors.parquet")))

  cat(sprintf("[%s] train=%d cal=%d test=%d g=%.6f\n", m, nrow(train), nrow(cal), nrow(test), g))
  print(summary_dt[1:4])
}

# ---- Main --------------------------------------------------------------------
args <- commandArgs(trailingOnly = TRUE)
markets <- if (length(args) > 0L) args else names(YEARS)
stopifnot(all(markets %in% names(YEARS)))

con <- db_connect_fast()
on.exit(DBI::dbDisconnect(con, shutdown = TRUE), add = TRUE)

for (m in markets) {
  t0 <- proc.time()[3L]
  w <- build_market(con, m)
  run_forecast(con, m, w)
  cat(sprintf("[%s] done in %.1fs\n", m, proc.time()[3L] - t0))
}
