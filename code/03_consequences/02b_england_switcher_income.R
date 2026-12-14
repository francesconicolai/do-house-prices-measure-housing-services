# ==============================================================================
# 02b_england_switcher_income.R
# Transport actual English switcher asking rents to EHS households by income.
# Ported from 02b_england_switcher_income.py (with prepare_stock_and_donors and
# common_form inlined from uk_switcher_stock.py and uk_close_comparables.py).
#
# Outputs (in out/consequences/):
#   england_switcher_income_groups.csv
#   england_switcher_income_summary.csv
#   england_switcher_income_holdout.csv
#   england_switcher_income_intervals.csv
#   england_switcher_income_unmatched.csv
#   england_switcher_income_tenant_payments.csv
#   england_switcher_income_renter_bias_transfer.csv
# ==============================================================================

source("code/03_consequences/00_consequences_helpers.R")
source("code/03_consequences/02a_england_survey_paid_rent.R")

suppressPackageStartupMessages({
  library(Matrix)
})

BUILT     <- PATHS$built
STD       <- PATHS$std
CACHE     <- file.path(BUILT, "rent_forecast_20261123")
INDICES   <- file.path(PATHS$raw, "gb_official_prices_20261114")
INTERVIEW <- file.path(PATHS$raw, "uk_ukds/raw/SN9441/extracted/UKDA-9441-stata/stata/stata13/interview_22_plus_23_eul.dta")
PREFIX    <- "england_switcher_income_"

STEPS <- list(
  list(key = "form", factor = 1.10),
  list(key = "form", factor = 1.20),
  list(key = "type", factor = 1.20)
)

common_form <- function(dt) {
  f <- as.character(dt$dwtype8)
  f[f %in% c("small terraced house", "medium/large terraced house")] <- "terraced"
  f[f == "semi-detached house"] <- "semi"
  f[f == "detached house"]      <- "detached"
  ifelse(dt$type == "house", f, "flat")
}

index_ratios <- function() {
  regions <- paste0("E1200000", 1:9)
  pipr_raw <- as.data.table(readxl::read_excel(
    file.path(INDICES, "pipr_oct2026.xlsx"),
    sheet = "Table 1", skip = 3, col_names = FALSE
  ))
  rents <- data.table(
    date   = as.Date(pipr_raw[[1L]]),
    region = as.character(pipr_raw[[2L]]),
    index  = suppressWarnings(as.numeric(pipr_raw[[5L]]))
  )
  rents <- rents[region %in% regions & !is.na(date) & (
    year(date) == 2019L |
      (year(date) == 2023L & month(date) == 1L) |
      (year(date) == 2024L & month(date) == 7L)
  )]

  prices <- fread(file.path(INDICES, "ukhpi_average_aug2026.csv"))
  prices <- prices[Area_Code %in% regions, .(
    date   = as.Date(Date),
    region = as.character(Area_Code),
    index  = as.numeric(Average_Price)
  )]

  calc_ratio <- function(dt, target_date) {
    base <- dt[year(date) == 2019L, .(base = mean(index), cnt = .N), by = region]
    stopifnot(nrow(base) == 9L, all(base$cnt == 12L))
    cur <- dt[date == as.Date(target_date), .(region, cur = index)]
    m <- merge(base, cur, by = "region")
    setNames(m$cur / m$base, m$region)
  }

  r_hpi  <- calc_ratio(prices, "2024-07-01")
  r_pipr <- calc_ratio(rents,  "2024-07-01")
  r_int  <- calc_ratio(rents,  "2023-01-01")
  data.table(
    region         = regions,
    hpi            = unname(r_hpi[regions]),
    pipr           = unname(r_pipr[regions]),
    pipr_interview = unname(r_int[regions])
  )
}

build_inputs <- function() {
  surv <- run_england_survey(return_inputs = TRUE)
  owner   <- surv$owner
  fitted  <- surv$op
  private <- surv$private
  stopifnot(uniqueN(owner$object_id) == nrow(owner), all(owner$BHCinceqv5 %in% 1:5))

  raw_mvs <- read_parquet_dt(file.path(STD, "gb_mvs2024.parquet"))
  paid    <- raw_mvs[side == "rent", .(object_id, tenant_paid = value_nominal)]
  frame   <- copy(raw_mvs[side == "price" & x_tenure %in% c("owner", "private", "social")])
  frame   <- merge(frame, paid, by = "object_id", all.x = TRUE, sort = FALSE)
  frame[, serialanon := as.numeric(sub(".*:", "", object_id))]

  inc <- as.data.table(haven::read_dta(INTERVIEW, col_select = c("serialanon", "BHCinceqv5")))
  inc[, `:=`(serialanon = as.numeric(serialanon), BHCinceqv5 = as.numeric(BHCinceqv5))]
  frame <- merge(frame, inc, by = "serialanon", all.x = TRUE, sort = FALSE)
  stopifnot(all(frame$BHCinceqv5 %in% 1:5))

  owner_rules <- data.table(
    object_id = owner$object_id,
    estimated = fitted$estimated,
    traits    = fitted$traits
  )
  frame <- merge(frame, owner_rules, by = "object_id", all.x = TRUE, sort = FALSE)
  frame <- merge(frame, private[, .(object_id, rent, split)], by = "object_id", all.x = TRUE, sort = FALSE)
  frame[, form := common_form(frame)]
  setnames(frame, c("value_nominal", "floor_area_m2", "geo_region"), c("value", "fa", "region"))

  ir <- index_ratios()
  frame <- merge(frame, ir, by = "region", all.x = TRUE, sort = FALSE)
  stopifnot(!anyNA(frame$hpi), !anyNA(frame$pipr), !anyNA(frame$pipr_interview))
  frame
}

prepare_switchers <- function() {
  con <- db_connect_fast()
  on.exit(DBI::dbDisconnect(con, shutdown = TRUE), add = TRUE)

  ms_val_path <- find_derived_file("ms_stock_values.parquet")

  DBI::dbExecute(con, sprintf("
    CREATE TEMP TABLE stock AS
    SELECT uprn, V, RE, fa, district, sector, lad, region, ptype, cd, transaction_type,
           CASE WHEN property_type IN ('Flat', 'Maisonette', 'Bungalow') THEN property_type
                WHEN ons_type IN ('terraced', 'semi', 'detached') THEN ons_type END AS form,
           ntile(5) OVER (ORDER BY V, uprn) AS band
    FROM '%s' WHERE tenure = 'owner'", ms_val_path))

  DBI::dbExecute(con, sprintf("
    CREATE TEMP TABLE ids AS
    SELECT CAST(id AS BIGINT) AS uprn, yr FROM '%s/uk_donors.parquet'", CACHE))

  DBI::dbExecute(con, sprintf("
    CREATE TEMP TABLE first_asks AS
    WITH listings AS (
      SELECT b.uprn, b.listing_id, CAST(b.d AS DATE) AS d, b.annual_rent
      FROM '%s/base.parquet' b
      SEMI JOIN ids USING (uprn)
      WHERE market = 'rent' AND b.sector IS NOT NULL AND b.ptype IN ('house', 'flat')
        AND d BETWEEN '2009-01-01' AND '2020-12-31' AND annual_rent BETWEEN 2000 AND 500000
      QUALIFY row_number() OVER (
        PARTITION BY b.uprn, listing_id ORDER BY d, source_chunk, source_record_number
      ) = 1
    )
    SELECT uprn, d, median(annual_rent) AS ask
    FROM listings GROUP BY uprn, d
    QUALIFY row_number() OVER (PARTITION BY uprn ORDER BY d) = 1", BUILT))

  n_bad <- DBI::dbGetQuery(con, "SELECT count(*) AS n FROM ids LEFT JOIN first_asks USING (uprn) WHERE d IS NULL OR year(d) <> yr")$n
  stopifnot(n_bad == 0L)

  DBI::dbExecute(con, sprintf("
    CREATE TEMP TABLE unit_year AS
    SELECT r.uprn, year(r.d) AS yr, median(r.annual_rent) AS ask
    FROM '%s/ms_rents.parquet' r
    ANTI JOIN ids USING (uprn)
    WHERE year(r.d) BETWEEN 2015 AND 2020
    GROUP BY ALL", BUILT))

  DBI::dbExecute(con, sprintf("
    CREATE TEMP TABLE price_changes AS
    SELECT a.yr, s.ptype, s.lad, s.rgn, ln(ref.ask / a.ask) AS adjustment
    FROM unit_year a
    JOIN unit_year ref USING (uprn)
    JOIN '%s/ms_stock.parquet' s USING (uprn)
    WHERE ref.yr = 2019 AND a.yr <> 2019", BUILT))

  for (sp in list(
    list(nm = "la",      keys = "lad,"),
    list(nm = "reg",     keys = "rgn,"),
    list(nm = "country", keys = "")
  )) {
    DBI::dbExecute(con, sprintf("
      CREATE TEMP TABLE index_%s AS
      SELECT yr, ptype, %s count(*) AS n, median(adjustment) AS adj
      FROM price_changes GROUP BY ALL", sp$nm, sp$keys))
  }

  DBI::dbExecute(con, sprintf("
    CREATE TEMP TABLE donors AS
    WITH last_sale AS (
      SELECT a.uprn, max(p.d) AS last_sale_date
      FROM first_asks a
      JOIN '%s/ms_sales.parquet' p ON p.uprn = a.uprn AND p.d <= a.d
      GROUP BY a.uprn
    ),
    input AS (
      SELECT s.*, m.rgn, i.yr, a.ask, a.d, last_sale_date
      FROM stock s
      JOIN ids i USING (uprn)
      JOIN first_asks a USING (uprn)
      JOIN last_sale USING (uprn)
      JOIN '%s/ms_stock.parquet' m USING (uprn)
    )
    SELECT x.uprn, x.yr, x.ask, x.d, x.last_sale_date,
           x.cd >= x.last_sale_date AND lower(COALESCE(x.transaction_type, '')) NOT LIKE '%%rental%%' AS strict_timing,
           CASE WHEN x.yr = 2019 THEN 'same year' WHEN l.n >= 30 THEN 'authority'
                WHEN r.n >= 30 THEN 'region' ELSE 'national' END AS index_source,
           x.ask * exp(CASE WHEN x.yr = 2019 THEN 0 WHEN l.n >= 30 THEN l.adj
                            WHEN r.n >= 30 THEN r.adj WHEN n.n >= 30 THEN n.adj END) AS rent
    FROM input x
    LEFT JOIN index_la l USING (yr, ptype, lad)
    LEFT JOIN index_reg r USING (yr, ptype, rgn)
    LEFT JOIN index_country n USING (yr, ptype)", BUILT, BUILT))

  lk_path <- file.path(PATHS$proj, "external/ons/lad23_rgn23_lookup.csv")
  lookup  <- fread(lk_path, select = c("LAD23CD", "RGN23CD"))
  stopifnot(uniqueN(lookup$LAD23CD) == nrow(lookup))
  duckdb::duckdb_register(con, "lookup", as.data.frame(lookup))

  df <- as.data.table(DBI::dbGetQuery(con, sprintf("
    SELECT s.uprn, COALESCE(l.RGN23CD, m.rgn) AS region, s.lad, s.V AS value, s.fa, s.band,
           s.ptype AS type,
           CASE WHEN s.ptype = 'flat' THEN 'flat' ELSE lower(s.form) END AS form,
           d.rent, d.yr, d.strict_timing
    FROM stock s
    JOIN donors d USING (uprn)
    JOIN '%s/ms_stock.parquet' m USING (uprn)
    LEFT JOIN lookup l ON s.lad = l.LAD23CD
    WHERE starts_with(s.lad, 'E')
    ORDER BY s.uprn", BUILT)))

  stopifnot(uniqueN(df$uprn) == nrow(df), all(startsWith(df$region, "E12")), all(df$rent > 0))
  cuts <- DBI::dbGetQuery(con, "SELECT max(V) AS mv FROM stock GROUP BY band ORDER BY band")$mv
  cuts <- as.numeric(cuts[-length(cuts)])
  stopifnot(all(1L + findInterval(df$value, cuts, left.open = TRUE) == df$band))
  list(donors = df, cuts = cuts)
}

run_matches <- function(frame, donors, cuts, common_indices = FALSE) {
  n_f <- nrow(frame)
  n_d <- nrow(donors)
  price <- frame$value / (if (common_indices) median(frame$hpi) else frame$hpi)
  band  <- 1L + findInterval(price, cuts, left.open = TRUE)

  d_keys <- paste(donors$region, donors$type, donors$band, sep = "|")
  grp_list <- split(seq_len(n_d), d_keys)

  f_keys <- paste(frame$region, frame$type, band, sep = "|")
  d_val  <- donors$value
  d_fa   <- donors$fa
  d_form <- donors$form
  f_form <- frame$form
  f_fa   <- frame$fa

  row_ids <- vector("list", n_f)
  col_ids <- vector("list", n_f)
  tiers   <- integer(n_f)

  for (i in seq_len(n_f)) {
    ids <- grp_list[[f_keys[i]]]
    if (is.null(ids)) next
    val_i  <- price[i]
    size_i <- f_fa[i]
    form_i <- f_form[i]
    if (is.na(val_i) || is.na(size_i)) next
    v_sub <- d_val[ids]
    a_sub <- d_fa[ids]
    fm_sub <- d_form[ids]
    for (j in seq_along(STEPS)) {
      fac <- STEPS[[j]]$factor
      mask <- (v_sub >= val_i / fac) & (v_sub <= val_i * fac) &
              (a_sub >= size_i / fac) & (a_sub <= size_i * fac)
      if (STEPS[[j]]$key == "form") {
        mask <- mask & !is.na(fm_sub) & (fm_sub == form_i)
      }
      if (sum(mask, na.rm = TRUE) >= 5L) {
        chosen <- ids[which(mask)]
        row_ids[[i]] <- rep.int(i, length(chosen))
        col_ids[[i]] <- chosen
        tiers[i] <- j
        break
      }
    }
  }

  ri <- unlist(row_ids, use.names = FALSE)
  ci <- unlist(col_ids, use.names = FALSE)
  M <- sparseMatrix(i = ri, j = ci, x = rep(1.0, length(ri)), dims = c(n_f, n_d))
  cnt <- Matrix::rowSums(M)
  mean_rent <- ifelse(cnt > 0, as.numeric(M %*% donors$rent) / cnt, NA_real_)
  uplift <- if (common_indices) median(frame$pipr) else frame$pipr
  list(M = M, tier = tiers, direct = mean_rent * uplift)
}

calc_stats <- function(x, w, q) {
  mass <- vapply(1:5, function(k) sum(w[q == k]), numeric(1L))
  flow <- vapply(1:5, function(k) sum((w * x)[q == k]), numeric(1L))
  means <- flow / mass
  list(
    shares = 100 * flow / sum(flow),
    means  = means,
    ratio  = means[5L] / means[1L],
    gini   = weighted_gini(x, w)
  )
}

# ---- Main --------------------------------------------------------------------
frame <- build_inputs()
sw    <- prepare_switchers()
donors <- sw$donors
cuts   <- sw$cuts

w      <- frame$weight
q      <- as.integer(frame$BHCinceqv5)
owner  <- frame$x_tenure == "owner"
val    <- frame$value
fitted <- frame$estimated
traits <- frame$traits

# Sanity check matching Python assert
chk_q5 <- sum((w * val)[owner & q == 5L]) / sum((w * val)[owner])
stopifnot(abs(chk_q5 - 0.3551497100256599) < 1e-6)

rows_list       <- list()
metrics_list    <- list()
validation_list <- list()
intervals_list  <- list()
fill_list       <- list()
cash_list       <- list()
transfer_list   <- list()

scenarios <- list(
  list(name = "main",                          pool = donors,                        common = FALSE),
  list(name = "2020 only",                     pool = donors[yr == 2020L],           common = FALSE),
  list(name = "strict owner timing",           pool = donors[strict_timing == TRUE], common = FALSE),
  list(name = "common regional-index factors", pool = donors,                        common = TRUE)
)

for (sc in scenarios) {
  pool <- sc$pool
  res_m <- run_matches(frame, pool, cuts, common_indices = sc$common)
  M      <- res_m$M
  tier   <- res_m$tier
  direct <- res_m$direct

  masks <- list(list(name = "widest", elig = tier > 0L))
  if (sc$name == "main") {
    masks[[2L]] <- list(name = "form 1.10", elig = tier == 1L)
    masks[[3L]] <- list(name = "form 1.20", elig = (tier > 0L) & (tier <= 2L))

    train_m <- !is.na(frame$split) & frame$split < 8L
    yield_paid <- sum(w[train_m] * frame$rent[train_m]) / sum(w[train_m] * val[train_m])

    for (sp in list(
      list(name = "holdout",            valid = !is.na(frame$split) & frame$split >= 8L),
      list(name = "all market renters", valid = !is.na(frame$rent) & frame$rent > 0)
    )) {
      hold <- sp$valid & (tier > 0L)
      paid <- frame$rent[hold]
      ask  <- direct[hold] * frame$pipr_interview[hold] / frame$pipr[hold]
      wh   <- w[hold]
      for (rl in list(
        list(lab = "paid",         amt = paid),
        list(lab = "direct",       amt = ask),
        list(lab = "common yield", amt = val[hold] * yield_paid)
      )) {
        st <- calc_stats(rl$amt, wh, q[hold])
        validation_list[[length(validation_list) + 1L]] <- data.table(
          sample              = sp$name,
          rule                = rl$lab,
          n                   = sum(hold),
          available           = sum(sp$valid),
          predicted_over_paid = sum(wh * rl$amt) / sum(wh * paid),
          mean_absolute_error = sum(wh * abs(rl$amt - paid)) / sum(wh),
          q5_share_pct        = st$shares[5L],
          q1_share_pct        = st$shares[1L],
          mean_ratio_q5_q1    = st$ratio,
          log_rmse            = sqrt(sum(wh * (log(rl$amt / paid))^2) / sum(wh))
        )
      }
      inc_paid <- vapply(1:5, function(k) sum((wh * paid)[q[hold] == k]), numeric(1L))
      inc_ask  <- vapply(1:5, function(k) sum((wh * ask)[q[hold] == k]),  numeric(1L))
      fac_q    <- inc_paid / inc_ask
      mo       <- owner & (tier > 0L)
      adj      <- direct[mo] * fac_q[q[mo]]
      adj      <- adj * (sum(w[mo] * direct[mo]) / sum(w[mo] * adj))
      st_a     <- calc_stats(adj, w[mo], q[mo])
      st_v     <- calc_stats(val[mo], w[mo], q[mo])
      for (k in 1:5) {
        transfer_list[[length(transfer_list) + 1L]] <- data.table(
          sample                     = sp$name,
          quintile                   = k,
          renter_paid_over_predicted = fac_q[k],
          owner_adjusted_share       = st_a$shares[k],
          change_vs_common_yield_pp  = st_a$shares[k] - st_v$shares[k],
          owner_mean_ratio_q5_q1     = st_a$ratio,
          owner_gini                 = st_a$gini
        )
      }
    }

    matched <- owner & (tier > 0L)
    subsidy_check <- (tier > 0L) & (owner | (!is.na(frame$tenant_paid) & frame$tenant_paid > 0))
    paid_july <- frame$tenant_paid * frame$pipr / frame$pipr_interview
    common_y  <- sum(w[matched] * direct[matched]) / sum(w[matched] * val[matched])
    for (rl in list(
      list(lab = "direct",       amt = direct),
      list(lab = "common yield", amt = val * common_y)
    )) {
      x_c <- ifelse(owner, rl$amt, paid_july)[subsidy_check]
      st  <- calc_stats(x_c, w[subsidy_check], q[subsidy_check])
      cash_list[[length(cash_list) + 1L]] <- data.table(
        rule             = rl$lab,
        n                = sum(subsidy_check),
        q5_share_pct     = st$shares[5L],
        q1_share_pct     = st$shares[1L],
        mean_ratio_q5_q1 = st$ratio,
        gini             = st$gini
      )
    }

    for (fb in list(
      list(lab = "common yield",  v = val),
      list(lab = "survey fitted", v = fitted)
    )) {
      k_f   <- sum(w[matched] * direct[matched]) / sum(w[matched] * fb$v[matched])
      whole <- ifelse(tier[owner] > 0L, direct[owner], k_f * fb$v[owner])
      st    <- calc_stats(whole, w[owner], q[owner])
      fill_list[[length(fill_list) + 1L]] <- data.table(
        uncovered_rule   = fb$lab,
        n                = sum(owner),
        unsupported      = sum(owner & (tier == 0L)),
        q5_share_pct     = st$shares[5L],
        mean_ratio_q5_q1 = st$ratio,
        gini             = st$gini
      )
    }
  }

  for (mk in masks) {
    elig  <- mk$elig
    own_e <- elig & owner
    sc_v  <- (sum(w[own_e] * direct[own_e]) / sum(w[own_e])) /
             (sum(w[own_e] * val[own_e])    / sum(w[own_e]))

    for (scp in list(
      list(name = "owners",      base = owner),
      list(name = "all tenures", base = rep(TRUE, length(q)))
    )) {
      sel <- elig & scp$base
      money_tot <- if (scp$name == "owners") sum(w[scp$base] * fitted[scp$base]) else NA_real_

      rule_specs <- list(
        list(lab = "common yield",  x = ifelse(owner, val * sc_v, direct)),
        list(lab = "direct",        x = direct),
        list(lab = "survey fitted", x = fitted),
        list(lab = "survey traits", x = traits)
      )
      for (rl in rule_specs) {
        if (scp$name == "all tenures" && startsWith(rl$lab, "survey")) next
        xx <- rl$x[sel]; ww <- w[sel]; qq <- q[sel]
        st <- calc_stats(xx, ww, qq)
        metrics_list[[length(metrics_list) + 1L]] <- data.table(
          scenario         = sc$name,
          support          = mk$name,
          scope            = scp$name,
          rule             = rl$lab,
          n                = sum(sel),
          population       = sum(ww),
          coverage         = sum(ww) / sum(w[scp$base]),
          money_coverage   = if (!is.na(money_tot)) sum(w[sel] * fitted[sel]) / money_tot else NA_real_,
          mean_ratio_q5_q1 = st$ratio,
          gini             = st$gini
        )
        for (k in 1:5) {
          grp_k  <- scp$base & (q == k)
          kept_k <- sel & (q == k)
          rows_list[[length(rows_list) + 1L]] <- data.table(
            scenario       = sc$name,
            support        = mk$name,
            scope          = scp$name,
            rule           = rl$lab,
            quintile       = k,
            n              = sum(kept_k),
            population     = sum(w[kept_k]),
            coverage       = sum(w[kept_k]) / sum(w[grp_k]),
            money_coverage = if (!is.na(money_tot)) sum(w[kept_k] * fitted[kept_k]) / sum(w[grp_k] * fitted[grp_k]) else NA_real_,
            share_pct      = st$shares[k],
            mean_annual    = st$means[k]
          )
        }
      }
    }

    if (sc$name == "main" && mk$name == "widest") {
      dist_f <- as.integer(factor(pool$lad))
      n_cl   <- max(dist_f)
      C_mat  <- sparseMatrix(i = seq_len(nrow(pool)), j = dist_f, x = 1.0, dims = c(nrow(pool), n_cl))
      M_el   <- M[elig, , drop = FALSE]
      counts <- M_el %*% C_mat
      sums   <- M_el %*% (Diagonal(x = pool$rent) %*% C_mat)

      oe <- owner[elig]; qe <- q[elig]; we <- w[elig]; ve <- val[elig]; pe <- frame$pipr[elig]
      set.seed(82231L)
      n_draws <- 500L
      draws_own <- matrix(NA_real_, nrow = n_draws, ncol = 7L)
      draws_all <- matrix(NA_real_, nrow = n_draws, ncol = 7L)
      idx_d <- 0L
      for (b in 1:20) {
        z    <- matrix(rexp(n_cl * 25L, rate = 1), nrow = n_cl, ncol = 25L)
        asks <- as.matrix((sums %*% z) / (counts %*% z)) * pe
        repw <- matrix(rexp(length(we) * 25L, rate = 1), nrow = length(we), ncol = 25L) * we
        for (j in 1:25) {
          idx_d <- idx_d + 1L
          ww <- repw[, j]; aa <- asks[, j]
          k_b <- sum(ww[oe] * aa[oe]) / sum(ww[oe] * ve[oe])
          bb <- ifelse(oe, ve * k_b, aa)

          sa <- calc_stats(aa[oe], ww[oe], qe[oe])
          sb <- calc_stats(bb[oe], ww[oe], qe[oe])
          draws_own[idx_d, ] <- c(sa$shares - sb$shares, sa$ratio - sb$ratio, sa$gini - sb$gini)

          sa2 <- calc_stats(aa, ww, qe)
          sb2 <- calc_stats(bb, ww, qe)
          draws_all[idx_d, ] <- c(sa2$shares - sb2$shares, sa2$ratio - sb2$ratio, sa2$gini - sb2$gini)
        }
      }
      stat_labs <- c("Q1", "Q2", "Q3", "Q4", "Q5", "mean_ratio", "gini")
      for (sp in list(list(nm = "owners", mat = draws_own), list(nm = "all tenures", mat = draws_all))) {
        for (j in seq_along(stat_labs)) {
          qs <- as.numeric(quantile(sp$mat[, j], probs = c(0.025, 0.975)))
          intervals_list[[length(intervals_list) + 1L]] <- data.table(
            scope     = sp$nm,
            stat      = stat_labs[j],
            change_lo = qs[1L],
            change_hi = qs[2L]
          )
        }
      }
    }
  }
  cat(sprintf("[%s] pool=%d matched=%d\n", sc$name, nrow(pool), sum(tier > 0L)))
}

write_cons_csv(rbindlist(rows_list),       paste0(PREFIX, "groups.csv"))
write_cons_csv(rbindlist(metrics_list),    paste0(PREFIX, "summary.csv"))
write_cons_csv(rbindlist(validation_list), paste0(PREFIX, "holdout.csv"))
write_cons_csv(rbindlist(intervals_list),  paste0(PREFIX, "intervals.csv"))
write_cons_csv(rbindlist(fill_list),       paste0(PREFIX, "unmatched.csv"))
write_cons_csv(rbindlist(cash_list),       paste0(PREFIX, "tenant_payments.csv"))
write_cons_csv(rbindlist(transfer_list),   paste0(PREFIX, "renter_bias_transfer.csv"))
