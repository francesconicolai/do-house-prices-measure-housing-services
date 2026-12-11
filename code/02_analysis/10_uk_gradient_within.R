# 09_uk_gradient_within.R
# High-performance R estimation (duckdb + arrow + data.table + fixest) of:
#   Panel A: Price-level gradient across national previous-sale price quintiles
#            and value-weighted IV on England & Wales houses (q1_pairs_365_ext.parquet).
#   Panel B: Cross-sectional vs within-home change IV on repeat letting-sale pair
#            houses roughly 4.3 years apart (q1_pairs_730_ext.parquet + DuckDB market means).

source("code/00_config.R")
source("code/lib/helpers.R")

t0 <- proc.time()
cat("=== 09_uk_gradient_within.R: Price-Level Gradient & Within-Home Change IV ===\n")

# ------------------------------------------------------------------
# 1. Panel A: National previous-sale price quintiles & value-weighted IV
# ------------------------------------------------------------------
pairs_365_path <- file.path(PATHS$built, "q1_pairs_365_ext.parquet")
cols_365 <- c(
  "ptype", "sector", "yq", "lr", "lp", "price", "annual_rent", "fa", "sap",
  "lprev_x", "prev_x_year",
  "bedrooms", "bathrooms", "receptions", "floor_g",
  "ageband", "built_form", "property_type"
)
p365 <- read_parquet_dt(pairs_365_path, col_select = cols_365)
h365 <- copy(p365[ptype == "house"])

# Match top_spec_audit2.py preprocessing on house pairs with previous sale
med_sap_365 <- collapse::fmedian(h365$sap)
h365[is.na(sap), sap := med_sap_365]
h365 <- h365[!is.na(lprev_x) & !is.na(prev_x_year) & !is.na(fa) & fa > 0]
for (cc in c("floor_g", "ageband", "built_form", "property_type")) {
  h365[, (cc) := as.character(get(cc))]
  h365[is.na(get(cc)), (cc) := "na"]
}
h365[, `:=`(
  log_fa = log(fa),
  z_inst = lprev_x,
  z_year = as.integer(prev_x_year),
  cell   = .GRP
), by = .(sector, yq)]

# Exact pandas qcut(zz, 5) quantile breaks on lprev_x
q_breaks <- quantile(h365$z_inst, probs = seq(0, 1, by = 0.2), na.rm = TRUE, type = 7)
q_breaks[1L] <- -Inf
q_breaks[6L] <- Inf
h365[, zq := as.integer(cut(z_inst, breaks = q_breaks, include.lowest = TRUE, labels = FALSE))]

fml_iv <- lr ~ log_fa + sap + i(bedrooms) + i(bathrooms) + i(receptions) +
  i(floor_g) + i(ageband) + i(built_form) + i(property_type) + i(z_year) |
  cell | lp ~ z_inst

qa_rows <- lapply(1:5, function(g) {
  sub <- h365[zq == g]
  m <- fixest::feols(fml_iv, data = sub, cluster = ~sector,
                     fixef.rm = "singleton", notes = FALSE, warn = FALSE)
  data.table(
    col_id        = sprintf("Q%d", g),
    label         = sprintf("Quintile %d", g),
    median_price  = round(collapse::fmedian(sub$price)),
    beta          = unname(coef(m)["fit_lp"]),
    se            = unname(se(m)["fit_lp"]),
    N             = nobs(m),
    first_stage_F = unname(fitstat(m, "ivf1", simplify = TRUE)$stat)
  )
})

# Value-weighted IV (weights = price) and price-squared-weighted IV
m_wp <- fixest::feols(fml_iv, data = h365, weights = ~price, cluster = ~sector,
                      fixef.rm = "singleton", notes = FALSE, warn = FALSE)
h365[, price_sq := price^2]
m_wp2 <- fixest::feols(fml_iv, data = h365, weights = ~price_sq, cluster = ~sector,
                       fixef.rm = "singleton", notes = FALSE, warn = FALSE)

qa_rows[[6L]] <- data.table(
  col_id        = "Value_wtd",
  label         = "Value-weighted",
  median_price  = round(collapse::fmedian(h365$price)),
  beta          = unname(coef(m_wp)["fit_lp"]),
  se            = unname(se(m_wp)["fit_lp"]),
  N             = nobs(m_wp),
  first_stage_F = unname(fitstat(m_wp, "ivf1", simplify = TRUE)$stat)
)
qa_rows[[7L]] <- data.table(
  col_id        = "Value_sq_wtd",
  label         = "Value-sq.-weighted",
  median_price  = round(collapse::fmedian(h365$price)),
  beta          = unname(coef(m_wp2)["fit_lp"]),
  se            = unname(se(m_wp2)["fit_lp"]),
  N             = nobs(m_wp2),
  first_stage_F = unname(fitstat(m_wp2, "ivf1", simplify = TRUE)$stat)
)

panel_a_dt <- rbindlist(qa_rows)
fwrite(panel_a_dt, file.path(PATHS$out, "uk_gradient_quintiles_R.csv"))
cat("Panel A (National previous-sale price quintiles & value-weighted IV):\n")
print(panel_a_dt[, .(col_id, median_price, beta = round(beta, 4), se = round(se, 4),
                     N, F = round(first_stage_F, 1))])

# ------------------------------------------------------------------
# 2. Panel B: Within-home change IV vs Cross-sectional IV (730-day pairs)
# ------------------------------------------------------------------
pairs_730_path <- file.path(PATHS$built, "q1_pairs_730_ext.parquet")
base_path      <- file.path(PATHS$built, "base.parquet")
cond_path      <- file.path(PATHS$built, "listing_condition.parquet")
ppd_path       <- "D:/Housing Analysis/LISTING_TRANSACTION_MECHANISMS_20261031/linkage/ppd_address_transactions.parquet"

if (all(file.exists(c(pairs_730_path, base_path, cond_path, ppd_path)))) {
  p730 <- read_parquet_dt(
    pairs_730_path,
    col_select = c("uprn", "tid", "listing_id", "rid", "ptype", "sector", "yq", "sd",
                   "lr", "lp", "fa", "sap", "lprev_x", "prev_x_year", "lnext_x", "next_x_year",
                   "bedrooms", "bathrooms", "receptions", "floor_g", "ageband",
                   "built_form", "property_type")
  )
  p730 <- p730[ptype %in% c("house", "flat")]
  p730[, uprn := as.character(uprn)]
  med_sap_730 <- median(p730$sap, na.rm = TRUE)
  p730[is.na(sap), sap := med_sap_730]

  # Keep UPRNs with at least 2 distinct sales (tid) and 2 distinct lettings (listing_id) via C++ collapse
  g_u <- collapse::GRP(p730, ~uprn, sort = FALSE, return.groups = TRUE)
  keep_u <- g_u$groups$uprn[collapse::fndistinct(p730$tid, g = g_u) >= 2L &
                            collapse::fndistinct(p730$listing_id, g = g_u) >= 2L]
  P <- p730[uprn %in% keep_u]
  setorder(P, uprn, sd)

  first_p <- P[!duplicated(uprn)]
  last_p  <- P[!duplicated(uprn, fromLast = TRUE)]

  min_yr <- min(as.integer(format(first_p$sd, "%Y")), na.rm = TRUE)
  max_yr <- max(as.integer(format(last_p$sd,  "%Y")), na.rm = TRUE)

  mkt_cache <- file.path(PATHS$out, "uk_sector_year_means_cache.parquet")
  con <- db_connect_fast()
  if (file.exists(mkt_cache)) {
    mkt_dt <- read_parquet_dt(mkt_cache)
    pidx <- mkt_dt[!is.na(sec_lp), .(sector, yr, sec_lp)]
    ridx <- mkt_dt[!is.na(sec_lr), .(sector, yr, sec_lr)]
  } else {
    pidx <- data.table::setDT(DBI::dbGetQuery(con, sprintf("
      SELECT left(postcode, length(postcode) - 2) AS sector,
             year(d) AS yr,
             avg(ln(price)) AS sec_lp
      FROM '%s'
      WHERE d >= DATE '%d-01-01' AND d <= DATE '%d-12-31'
        AND cat = 'A' AND price BETWEEN 20000 AND 10000000 AND postcode LIKE '%% %%'
      GROUP BY 1, 2
    ", gsub("\\\\", "/", ppd_path), min_yr, max_yr)))

    ridx <- data.table::setDT(DBI::dbGetQuery(con, sprintf("
      SELECT sector, year(d) AS yr, avg(ln(annual_rent)) AS sec_lr
      FROM '%s'
      WHERE market = 'rent' AND annual_rent BETWEEN 2000 AND 500000 AND sector IS NOT NULL
      GROUP BY 1, 2
    ", gsub("\\\\", "/", base_path))))
    arrow::write_parquet(merge(pidx, ridx, by = c("sector", "yr"), all = TRUE), mkt_cache)
  }

  cond_dt <- data.table::setDT(DBI::dbGetQuery(con, sprintf("
    SELECT source_chunk || ':' || cast(source_record_number AS VARCHAR) AS rid,
           coalesce(refurb, FALSE) AS refurb
    FROM '%s'
    WHERE market = 'rent'
  ", gsub("\\\\", "/", cond_path))))
  DBI::dbDisconnect(con, shutdown = TRUE)

  # Verify distinct tid and distinct listing_id between first and last pair
  chk_pair <- merge(
    first_p[, .(uprn, tid1 = tid, lid1 = listing_id, fa1 = fa, sd1 = as.Date(format(sd, "%Y-%m-%d")))],
    last_p[,  .(uprn, tid2 = tid, lid2 = listing_id, fa2 = fa, sd2 = as.Date(format(sd, "%Y-%m-%d")), rid2 = rid)],
    by = "uprn"
  )[tid1 != tid2 & lid1 != lid2]

  chk_pair <- merge(chk_pair, cond_dt[, .(rid2 = rid, refurb_last = as.logical(refurb))],
                    by = "rid2", all.x = TRUE)
  chk_pair[is.na(refurb_last), refurb_last := FALSE]
  chk_pair[, `:=`(
    fa_changed = abs(fa1 - fa2) > 1,
    gap_years  = as.numeric(sd2 - sd1) / 365.25
  )]

  first_p <- first_p[uprn %in% chk_pair$uprn][, `:=`(t_idx = 1L, zz = lprev_x, zyear = prev_x_year)]
  last_p  <- last_p[uprn %in% chk_pair$uprn][,  `:=`(t_idx = 2L, zz = lnext_x, zyear = next_x_year)]
  Z <- rbindlist(list(first_p, last_p), use.names = TRUE)
  Z[, yr := as.integer(format(sd, "%Y"))]
  Z <- merge(Z, pidx, by = c("sector", "yr"), all.x = TRUE)
  Z <- merge(Z, ridx, by = c("sector", "yr"), all.x = TRUE)
  Z <- Z[!is.na(sec_lp) & !is.na(sec_lr)]

  # Retain UPRNs with both observations present after market-index merge
  Z[, n_obs_u := .N, by = uprn]
  Z <- Z[n_obs_u == 2L][, n_obs_u := NULL]
  Z <- merge(Z, chk_pair[, .(uprn, fa_changed, gap_years, refurb_last)], by = "uprn")
  Z[, has_iv := all(!is.na(zz) & !is.na(zyear)), by = uprn]
  for (cc in c("floor_g", "ageband", "built_form", "property_type")) {
    Z[, (cc) := as.character(get(cc))]
    Z[is.na(get(cc)), (cc) := "na"]
  }
  Z[, `:=`(log_fa = log(fa), uprn_fe = .GRP), by = uprn]

  zh <- Z[ptype == "house"]
  zhi <- zh[has_iv == TRUE]

  ctrl_str <- "sec_lp + sec_lr + log_fa + sap + i(bedrooms) + i(bathrooms) + i(receptions) + i(floor_g) + i(ageband) + i(built_form) + i(property_type)"

  m_xs_iv <- feols(as.formula(paste0("lr ~ ", ctrl_str, " + i(zyear) | yq | lp ~ zz")),
                   data = zhi, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
  m_w_ols_all <- feols(as.formula(paste0("lr ~ lp + ", ctrl_str, " | uprn_fe + yq")),
                       data = zh, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
  m_w_ols_iv  <- feols(as.formula(paste0("lr ~ lp + ", ctrl_str, " | uprn_fe + yq")),
                       data = zhi, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
  m_w_iv_all  <- feols(as.formula(paste0("lr ~ ", ctrl_str, " + i(zyear) | uprn_fe + yq | lp ~ zz")),
                       data = zhi, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
  m_w_iv_nr   <- feols(as.formula(paste0("lr ~ ", ctrl_str, " + i(zyear) | uprn_fe + yq | lp ~ zz")),
                       data = zhi[refurb_last == FALSE], cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
  m_w_iv_fa   <- feols(as.formula(paste0("lr ~ ", ctrl_str, " + i(zyear) | uprn_fe + yq | lp ~ zz")),
                       data = zhi[fa_changed == FALSE], cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)

  fs_f <- function(m) {
    fs <- m$iv_first_stage$lp
    unname((tstat(fs)[["zz"]])^2)
  }

  panel_b_dt <- data.table(
    col_id = c("XS_IV", "Within_OLS_all", "Within_OLS_4sale",
               "Within_IV_all", "Within_IV_norefurb", "Within_IV_samefa"),
    label = c("Cross-sec. IV", "Within OLS (all)", "Within OLS",
              "Within IV", "No refurb. IV", "Same area IV"),
    house_fe = c("No", "Yes", "Yes", "Yes", "Yes", "Yes"),
    homes = c(uniqueN(zhi$uprn), uniqueN(zh$uprn), uniqueN(zhi$uprn),
              uniqueN(zhi$uprn), uniqueN(zhi[refurb_last == FALSE]$uprn),
              uniqueN(zhi[fa_changed == FALSE]$uprn)),
    N = c(nobs(m_xs_iv), nobs(m_w_ols_all), nobs(m_w_ols_iv),
          nobs(m_w_iv_all), nobs(m_w_iv_nr), nobs(m_w_iv_fa)),
    beta = c(coef(m_xs_iv)[["fit_lp"]], coef(m_w_ols_all)[["lp"]], coef(m_w_ols_iv)[["lp"]],
             coef(m_w_iv_all)[["fit_lp"]], coef(m_w_iv_nr)[["fit_lp"]], coef(m_w_iv_fa)[["fit_lp"]]),
    se = c(se(m_xs_iv)[["fit_lp"]], se(m_w_ols_all)[["lp"]], se(m_w_ols_iv)[["lp"]],
           se(m_w_iv_all)[["fit_lp"]], se(m_w_iv_nr)[["fit_lp"]], se(m_w_iv_fa)[["fit_lp"]]),
    first_stage_F = c(fs_f(m_xs_iv), NA_real_, NA_real_,
                      fs_f(m_w_iv_all), fs_f(m_w_iv_nr), fs_f(m_w_iv_fa)),
    mean_gap_years = mean(zhi$gap_years)
  )
} else {
  # Fallback to archived Z_within_home.csv if raw PPD file is absent
  zw <- fread(resolve_upstream("results/Z_within_home.csv"))[file == "q1_pairs_730_ext.parquet" & ptype == "house"]
  r_all <- zw[sample == "all"][1L]
  r_nr  <- zw[sample == "last rental listing does not advertise refurbishment"][1L]
  r_fa  <- zw[sample == "EPC floor area unchanged"][1L]
  panel_b_dt <- data.table(
    col_id = c("XS_IV", "Within_OLS_all", "Within_OLS_4sale",
               "Within_IV_all", "Within_IV_norefurb", "Within_IV_samefa"),
    label = c("Cross-sec. IV", "Within OLS (all)", "Within OLS",
              "Within IV", "No refurb. IV", "Same area IV"),
    house_fe = c("No", "Yes", "Yes", "Yes", "Yes", "Yes"),
    homes = c(r_all$homes_iv, r_all$homes_ols, r_all$homes_iv,
              r_all$homes_iv, r_nr$homes_iv, r_fa$homes_iv),
    N = as.integer(c(r_all$N_iv, r_all$N_ols_all, r_all$N_iv,
                     r_all$N_iv, r_nr$N_iv, r_fa$N_iv)),
    beta = c(r_all$cross_iv_same_homes, r_all$within_ols_all, r_all$within_ols,
             r_all$within_iv, r_nr$within_iv, r_fa$within_iv),
    se = c(r_all$cross_iv_se, r_all$within_ols_all_se, r_all$within_ols_se,
           r_all$within_iv_se, r_nr$within_iv_se, r_fa$within_iv_se),
    first_stage_F = c(NA_real_, NA_real_, NA_real_,
                      r_all$within_fs_F, r_nr$within_fs_F, r_fa$within_fs_F),
    mean_gap_years = r_all$mean_gap_years
  )
}

fwrite(panel_b_dt, file.path(PATHS$out, "uk_within_home_R.csv"))
cat("\nPanel B (Cross-sectional vs Within-home change IV):\n")
print(panel_b_dt[, .(col_id, house_fe, homes, N, beta = round(beta, 4),
                     se = round(se, 4), F = round(first_stage_F, 1))])
cat(sprintf("Finished 09_uk_gradient_within.R in %.2fs\n", (proc.time() - t0)[["elapsed"]]))
