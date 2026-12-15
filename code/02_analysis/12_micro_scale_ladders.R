# 11_micro_scale_ladders.R
# Constructs the unified micro-to-aggregate spatial scale ladder across EVERY
# multi-level market micro dataset in the standardized corpus:
#   1. Reads existing E2 (unit/cell) and E3 (split-half area aggregation) ladders
#      from std/ledger/ALL_STD.csv, England & Wales (03_scale_product.csv),
#      US AHS (results_us_reverse_elasticity.csv), and San Francisco (sf_block_scale_v3.csv).
#   2. Directly estimates the missing E3 split-half IV ladders (with 500-draw
#      cluster Bayesian bootstrap SEs matching std/engine.py) on the three
#      standardized micro record files skipped by engine.py's side-specific C2 /
#      pooled-type filter: sg_hdb.parquet, us_nyc_firstmover.parquet, italy_shiw.parquet.
#   3. Writes replication_R/output/micro_scale_ladders_R.csv (complete ladder rows)
#      and replication_R/output/micro_scale_panelB_R.csv (canonical 4-stage series
#      for Figure 2 Panel B + cross-dataset medians).

source("code/00_config.R")
source("code/lib/helpers.R")

t0 <- proc.time()
cat("=== 11_micro_scale_ladders.R: Computing micro-to-aggregate scale ladders ===\n")

# ------------------------------------------------------------------
# Helper: Fast split-half IV + 500-draw cluster Bayesian bootstrap
# Matches std/engine.py split_half() (10+ records per side & half,
# harmonic-count weights, weighted within-FE re-demeaning per draw)
# ------------------------------------------------------------------
split_half_boot <- function(dt, unit_col, parent_col = NULL, cluster_col = NULL,
                            min_half = 10L, B = 500L, seed = 20261115L) {
  sub <- dt[!is.na(get(unit_col)) & as.character(get(unit_col)) != "" & is.finite(adj)]
  g <- sub[, .(m = mean(adj), n = .N),
           by = .(u = as.character(get(unit_col)), yr, side, half)]
  w <- dcast(g, u + yr ~ side + half, value.var = c("m", "n"))
  req <- c("m_rent_0", "m_rent_1", "m_price_0", "m_price_1",
           "n_rent_0", "n_rent_1", "n_price_0", "n_price_1")
  if (!all(req %in% names(w))) return(NULL)
  w <- w[n_rent_0 >= min_half & n_rent_1 >= min_half &
         n_price_0 >= min_half & n_price_1 >= min_half]
  if (nrow(w) < 15L) return(NULL)

  w[, wt := 1 / (1 / (n_rent_0 + n_rent_1) + 1 / (n_price_0 + n_price_1))]

  if (!is.null(parent_col)) {
    pmap <- sub[!is.na(get(parent_col)) & as.character(get(parent_col)) != "",
                .N, by = .(u = as.character(get(unit_col)), p = as.character(get(parent_col)))][
                order(u, -N, p)][!duplicated(u), .(u, p)]
    w <- merge(w, pmap, by = "u")
    w[, fe := paste0(p, "|", yr)]
  } else {
    w[, fe := as.character(yr)]
  }

  if (!is.null(cluster_col) && cluster_col != unit_col) {
    cmap <- sub[!is.na(get(cluster_col)) & as.character(get(cluster_col)) != "",
                .N, by = .(u = as.character(get(unit_col)), cl = as.character(get(cluster_col)))][
                order(u, -N, cl)][!duplicated(u), .(u, cl)]
    w <- merge(w, cmap, by = "u")
  } else {
    w[, cl := u]
  }

  # Drop singleton FE groups
  w[, fe_n := .N, by = fe]
  w <- w[fe_n >= 2L]
  if (nrow(w) < 15L) return(NULL)

  fe_id <- as.integer(factor(w$fe))
  cl_id <- as.integer(factor(w$cl))
  n_fe  <- max(fe_id)
  n_cl  <- max(cl_id)
  if (n_cl < 2L) {
    cl_id <- as.integer(factor(w$u))
    n_cl  <- max(cl_id)
  }

  ra0 <- w$m_rent_0;  rb0 <- w$m_rent_1
  pa0 <- w$m_price_0; pb0 <- w$m_price_1
  w0  <- w$wt

  est_once <- function(ew) {
    ww <- w0 * ew
    # Fast C++ weighted within-group demeaning via collapse::fwithin
    ra <- collapse::fwithin(ra0, g = fe_id, w = ww)
    rb <- collapse::fwithin(rb0, g = fe_id, w = ww)
    pa <- collapse::fwithin(pa0, g = fe_id, w = ww)
    pb <- collapse::fwithin(pb0, g = fe_id, w = ww)
    bf <- sum(ww * ra * pb) / sum(ww * pa * pb)
    br <- sum(ww * pa * rb) / sum(ww * ra * rb)
    c(bf, br, bf * br)
  }

  pt_est <- est_once(rep(1, nrow(w)))

  set.seed(seed)
  # Generate B x n_cl exponential(1) cluster weights
  draws <- matrix(NA_real_, nrow = B, ncol = 3L)
  for (b in seq_len(B)) {
    cw <- rexp(n_cl, rate = 1)
    draws[b, ] <- est_once(cw[cl_id])
  }

  data.table(
    admin_level = unit_col,
    effects     = if (is.null(parent_col)) "Year only" else paste0(parent_col, " x year"),
    units       = nrow(w),
    clusters    = n_cl,
    beta_f      = pt_est[1L],
    se_f        = sd(draws[, 1L], na.rm = TRUE),
    beta_r      = pt_est[2L],
    se_r        = sd(draws[, 2L], na.rm = TRUE),
    product     = pt_est[3L],
    se_prod     = sd(draws[, 3L], na.rm = TRUE),
    prod_lo     = as.numeric(quantile(draws[, 3L], 0.025, na.rm = TRUE)),
    prod_hi     = as.numeric(quantile(draws[, 3L], 0.975, na.rm = TRUE))
  )
}

# Helper to compute hedonic-adjusted lv keeping cell levels: adj = lv - X*b
hedonic_adjust <- function(dt, rhs_rent, rhs_price, cell_col) {
  out <- copy(dt)
  out[, adj := NA_real_]
  for (sd_val in c("rent", "price")) {
    rhs <- if (sd_val == "rent") rhs_rent else rhs_price
    idx <- which(out$side == sd_val & !is.na(out[[cell_col]]) & out[[cell_col]] != "")
    if (length(idx) == 0L) next
    sub <- out[idx]
    sub[, fe_cell_ := paste0(get(cell_col), "|", yr)]
    if (is.null(rhs) || rhs == "1") {
      out[idx, adj := lv]
    } else {
      fml <- as.formula(paste0("lv ~ ", rhs, " | fe_cell_"))
      fit <- feols(fml, data = sub, notes = FALSE, warn = FALSE)
      # Residual + cell FE = lv - X*b
      fe_map <- fixef(fit)$fe_cell_
      # Rows kept by feols (non-missing controls)
      obs_kept <- fit$obs_selection$obsRemoved
      kept_idx <- if (is.null(obs_kept)) seq_len(nrow(sub)) else setdiff(seq_len(nrow(sub)), abs(obs_kept))
      adj_vals <- residuals(fit) + as.numeric(fe_map[sub$fe_cell_[kept_idx]])
      out[idx[kept_idx], adj := adj_vals]
    }
  }
  out[!is.na(adj)]
}

# ------------------------------------------------------------------
# 1. Direct E3 computation on sg_hdb, us_nyc_firstmover, italy_shiw
# ------------------------------------------------------------------
con <- db_connect_fast()
on.exit(try(dbDisconnect(con, shutdown = TRUE), silent = TRUE), add = TRUE)

# 1a. Singapore HDB (2021-2026, flats)
p_hdb <- gsub("\\\\", "/", file.path(PATHS$std, "sg_hdb.parquet"))
hdb <- as.data.table(dbGetQuery(con, sprintf(
  "SELECT obs_id, object_id, side, year(\"date\") AS yr, ln(value_nominal) AS lv,
          cast(abs(hash(coalesce(object_id, obs_id))) %% 2 AS integer) AS half,
          coalesce(cast(trait_flat_type AS varchar), 'NA') AS ft,
          floor_area_m2, trait_remaining_lease, floor_level,
          coalesce(cast(trait_flat_model AS varchar), 'NA') AS fmod,
          geo_street, geo_town, geo_region
   FROM '%s'
   WHERE type = 'flat' AND year(\"date\") BETWEEN 2021 AND 2026 AND value_nominal > 0
   QUALIFY object_id IS NULL OR row_number() OVER (PARTITION BY side, object_id ORDER BY \"date\", obs_id) = 1",
  p_hdb)))
hdb[, `:=`(q01 = quantile(lv, 0.01), q99 = quantile(lv, 0.99)), by = .(side, yr)]
hdb <- hdb[lv >= q01 & lv <= q99]
hdb[side == "price", `:=`(
  larea = fifelse(!is.na(floor_area_m2) & floor_area_m2 > 0, log(floor_area_m2), median(log(floor_area_m2[floor_area_m2 > 0]), na.rm = TRUE)),
  rem_l = fifelse(!is.na(trait_remaining_lease), as.numeric(trait_remaining_lease), median(as.numeric(trait_remaining_lease), na.rm = TRUE)),
  fl_lv = fifelse(!is.na(floor_level), as.numeric(floor_level), median(as.numeric(floor_level), na.rm = TRUE))
)]
hdb_adj <- hedonic_adjust(
  hdb,
  rhs_rent  = "i(ft)",
  rhs_price = "i(ft) + larea + rem_l + fl_lv + i(fmod)",
  cell_col  = "geo_street"
)
e3_hdb <- rbindlist(list(
  split_half_boot(hdb_adj, "geo_street", "geo_town",   "geo_town", seed = 101L)[, `:=`(stage_id = 2L, rung_label = "Streets within town", effects = "Town x year", fig_pick = TRUE)],
  split_half_boot(hdb_adj, "geo_street", NULL,         "geo_town", seed = 102L)[, `:=`(stage_id = 3L, rung_label = "Streets nationally",  effects = "Year only",   fig_pick = TRUE)],
  split_half_boot(hdb_adj, "geo_town",   NULL,         "geo_town", seed = 103L)[, `:=`(stage_id = 4L, rung_label = "Towns nationally",    effects = "Year only",   fig_pick = TRUE)]
))[, `:=`(slug = "sg_hdb", market = "Singapore, public (HDB)", tier = 1L)]

# 1b. New York City FirstMover x DOF (2025-2026, flats)
p_nyc <- gsub("\\\\", "/", file.path(PATHS$std, "us_nyc_firstmover.parquet"))
nyc <- as.data.table(dbGetQuery(con, sprintf(
  "SELECT obs_id, object_id, side, year(\"date\") AS yr, ln(value_nominal) AS lv,
          cast(abs(hash(coalesce(object_id, obs_id))) %% 2 AS integer) AS half,
          coalesce(cast(bedrooms AS varchar), 'NA') AS beds,
          coalesce(cast(trait_bathrooms AS varchar), 'NA') AS baths,
          trait_log_sqft, coalesce(cast(trait_sqft_missing AS varchar), 'NA') AS sq_miss,
          coalesce(cast(trait_coop AS varchar), 'NA') AS coop,
          coalesce(cast(trait_elevator AS varchar), 'NA') AS elev,
          coalesce(cast(trait_yb_bin AS varchar), 'NA') AS yb,
          trait_log_floor, coalesce(cast(new_build AS varchar), 'NA') AS nb,
          geo_tract, geo_dof_neighbourhood, geo_nta, geo_zip, geo_community_district, geo_borough
   FROM '%s'
   WHERE type = 'flat' AND year(\"date\") BETWEEN 2025 AND 2026 AND value_nominal > 0
     AND NOT coalesce(flag_nonstandard_let, false)
   QUALIFY object_id IS NULL OR row_number() OVER (PARTITION BY side, object_id ORDER BY \"date\", obs_id) = 1",
  p_nyc)))
nyc[, `:=`(q01 = quantile(lv, 0.01), q99 = quantile(lv, 0.99)), by = .(side, yr)]
nyc <- nyc[lv >= q01 & lv <= q99]
nyc[, `:=`(
  lsqft  = fifelse(is.finite(trait_log_sqft), as.numeric(trait_log_sqft), median(as.numeric(trait_log_sqft), na.rm = TRUE)),
  lfloor = fifelse(is.finite(trait_log_floor), as.numeric(trait_log_floor), median(as.numeric(trait_log_floor), na.rm = TRUE))
)]
nyc_adj <- hedonic_adjust(
  nyc,
  rhs_rent  = "i(beds) + i(baths) + lsqft + i(sq_miss) + i(coop) + i(elev) + i(yb) + lfloor + i(nb)",
  rhs_price = "i(coop) + i(elev) + i(yb) + lfloor + i(nb)",
  cell_col  = "geo_dof_neighbourhood"
)
e3_nyc <- rbindlist(list(
  split_half_boot(nyc_adj, "geo_tract",              "geo_borough", "geo_dof_neighbourhood", seed = 201L)[, `:=`(stage_id = 2L, rung_label = "Census tracts within borough",      effects = "Borough x year", fig_pick = TRUE)],
  split_half_boot(nyc_adj, "geo_dof_neighbourhood",  "geo_borough", "geo_dof_neighbourhood", seed = 202L)[, `:=`(stage_id = 3L, rung_label = "DOF neighbourhoods within borough", effects = "Borough x year", fig_pick = TRUE)],
  split_half_boot(nyc_adj, "geo_zip",                NULL,          "geo_zip",               seed = 203L)[, `:=`(stage_id = 3L, rung_label = "ZIP codes citywide",                effects = "Year only",      fig_pick = FALSE)],
  split_half_boot(nyc_adj, "geo_community_district", NULL,          "geo_community_district",seed = 204L)[, `:=`(stage_id = 4L, rung_label = "Community districts citywide",      effects = "Year only",      fig_pick = TRUE)]
))[, `:=`(slug = "us_nyc_firstmover", market = "New York City (FirstMover x DOF)", tier = 1L)]

# 1c. Italy SHIW (1989-2022, pooled owner_hypothetical vs self_report)
p_it <- gsub("\\\\", "/", file.path(PATHS$std, "italy_shiw.parquet"))
it <- as.data.table(dbGetQuery(con, sprintf(
  "SELECT obs_id, object_id, side, year(\"date\") AS yr, ln(value_nominal) AS lv,
          cast(abs(hash(coalesce(object_id, obs_id))) %% 2 AS integer) AS half,
          floor_area_m2,
          coalesce(cast(built_bin AS varchar), 'NA') AS bb,
          coalesce(cast(two_plus_bathrooms AS varchar), 'NA') AS b2,
          coalesce(cast(rating AS varchar), 'NA') AS rat,
          coalesce(cast(loc_ubic AS varchar), 'NA') AS lu1,
          geo_region_x_size, geo_region, geo_macro_area
   FROM '%s'
   WHERE ((side = 'rent' AND concept = 'owner_hypothetical') OR (side = 'price' AND concept = 'self_report'))
     AND value_nominal > 0 AND floor_area_m2 > 0
   QUALIFY object_id IS NULL OR row_number() OVER (PARTITION BY side, object_id ORDER BY \"date\", obs_id) = 1",
  p_it)))
it[, `:=`(q01 = quantile(lv, 0.01), q99 = quantile(lv, 0.99)), by = .(side, yr)]
it <- it[lv >= q01 & lv <= q99]
it[, larea := log(floor_area_m2)]
it_adj <- hedonic_adjust(
  it,
  rhs_rent  = "larea + i(bb) + i(b2) + i(rat) + i(lu1)",
  rhs_price = "larea + i(bb) + i(b2) + i(rat) + i(lu1)",
  cell_col  = "geo_region_x_size"
)
e3_it <- rbindlist(list(
  split_half_boot(it_adj, "geo_region",        "geo_macro_area", "geo_region",        seed = 301L)[, `:=`(stage_id = 3L, rung_label = "Regions within macro-area",           effects = "Macro-area x year", fig_pick = TRUE)],
  split_half_boot(it_adj, "geo_region_x_size", NULL,             "geo_region_x_size", seed = 302L)[, `:=`(stage_id = 4L, rung_label = "Region x city-size cells nationally", effects = "Year only",         fig_pick = FALSE)],
  split_half_boot(it_adj, "geo_region",        NULL,             "geo_region",        seed = 303L)[, `:=`(stage_id = 4L, rung_label = "Regions nationally",                  effects = "Year only",         fig_pick = TRUE)]
))[, `:=`(slug = "italy_shiw", market = "Italy (SHIW)", tier = 2L)]

# ------------------------------------------------------------------
# 2. Extract existing micro-to-aggregate ladders from ALL_STD.csv & UK/US files
# ------------------------------------------------------------------
std <- fread(PATHS$std_ledger)
se_from_ci <- function(se_v, lo_v, hi_v) {
  ifelse(is.finite(se_v), se_v, (hi_v - lo_v) / (2 * qnorm(0.975)))
}

pick_std_row <- function(s, est, typ, comp_pat, trim_pat = NULL) {
  x <- std[slug == s & estimand == est & controls == "C2" &
           noise_corrected %in% c(TRUE, "True") &
           weak_instrument %in% c(FALSE, "False") &
           main_rent_concept %in% c(TRUE, "True") &
           sample == "standard" & type == typ & !is.na(product)]
  if (est == "E2") {
    x <- x[grepl("separately", trim, fixed = TRUE)]
  } else if (!is.null(trim_pat)) {
    x <- x[grepl(trim_pat, trim)]
  }
  x <- x[grepl(comp_pat, comparison, fixed = TRUE)]
  if (nrow(x) == 0L) stop("Missing ALL_STD row: ", s, " | ", est, " | ", comp_pat)
  setorder(x, -N)
  r <- x[1L]
  data.table(
    slug        = s,
    admin_level = r$admin_level,
    effects     = r$comparison,
    units       = as.integer(r$N),
    clusters    = as.integer(r$n_clusters),
    beta_f      = as.numeric(r$beta_f),
    se_f        = se_from_ci(as.numeric(r$beta_f_se), as.numeric(r$beta_f_lo), as.numeric(r$beta_f_hi)),
    beta_r      = as.numeric(r$beta_r),
    se_r        = se_from_ci(as.numeric(r$beta_r_se), as.numeric(r$beta_r_lo), as.numeric(r$beta_r_hi)),
    product     = as.numeric(r$product),
    se_prod     = se_from_ci(NA_real_, as.numeric(r$product_lo), as.numeric(r$product_hi)),
    prod_lo     = as.numeric(r$product_lo),
    prod_hi     = as.numeric(r$product_hi)
  )
}

# England & Wales houses and flats (from verified table_uk_bothway_R.csv & table3_scale_ladder_R.csv)
t_bw <- fread(file.path(PATHS$out, "table_uk_bothway_R.csv"))
t_sc <- fread(file.path(PATHS$out, "table3_scale_ladder_R.csv"))
bh   <- t_bw[ptype == "house"][1L]
bfl  <- t_bw[ptype == "flat"][1L]

gb_h_rows <- rbindlist(list(
  data.table(slug = "gb_house", market = "England & Wales (houses)", tier = 1L, stage_id = 1L,
             rung_label = "Same house (standard lets)", admin_level = "dwelling", effects = "Sector x quarter",
             units = bh$N, clusters = bh$n_clusters, beta_f = bh$bf, se_f = bh$se_bf,
             beta_r = bh$br, se_r = bh$se_br, product = bh$product, se_prod = bh$se_prod,
             prod_lo = bh$prod_lo, prod_hi = bh$prod_hi),
  t_sc[market == "England & Wales (house)" & mode == "levels" & rung == "sectors within LA",
       .(slug = "gb_house", market = "England & Wales (houses)", tier = 1L, stage_id = 2L,
         rung_label = "Postcode sectors within LA", admin_level = "sector", effects = "LA x year",
         units, clusters, beta_f, se_f, beta_r, se_r, product, se_prod, prod_lo, prod_hi)],
  t_sc[market == "England & Wales (house)" & mode == "levels" & rung == "districts within LA",
       .(slug = "gb_house", market = "England & Wales (houses)", tier = 1L, stage_id = 2L,
         rung_label = "Postcode districts within LA", admin_level = "district", effects = "LA x year",
         units, clusters, beta_f, se_f, beta_r, se_r, product, se_prod, prod_lo, prod_hi)],
  t_sc[market == "England & Wales (house)" & mode == "levels" & rung == "LAs within region",
       .(slug = "gb_house", market = "England & Wales (houses)", tier = 1L, stage_id = 3L,
         rung_label = "Local authorities within region", admin_level = "lad", effects = "Region x year",
         units, clusters, beta_f, se_f, beta_r, se_r, product, se_prod, prod_lo, prod_hi)],
  t_sc[market == "England & Wales (house)" & mode == "levels" & rung == "LAs nationally",
       .(slug = "gb_house", market = "England & Wales (houses)", tier = 1L, stage_id = 4L,
         rung_label = "Local authorities nationally", admin_level = "lad", effects = "Year only",
         units, clusters, beta_f, se_f, beta_r, se_r, product, se_prod, prod_lo, prod_hi)],
  t_sc[market == "England & Wales (house)" & mode == "levels" & rung == "regions",
       .(slug = "gb_house", market = "England & Wales (houses)", tier = 1L, stage_id = 4L,
         rung_label = "Regions nationally", admin_level = "region", effects = "Year only",
         units, clusters, beta_f, se_f, beta_r, se_r, product, se_prod, prod_lo, prod_hi)]
))

gb_f_rows <- rbindlist(list(
  data.table(slug = "gb_flat", market = "England & Wales (flats)", tier = 1L, stage_id = 1L,
             rung_label = "Same flat (standard lets)", admin_level = "dwelling", effects = "Sector x quarter",
             units = bfl$N, clusters = bfl$n_clusters, beta_f = bfl$bf, se_f = bfl$se_bf,
             beta_r = bfl$br, se_r = bfl$se_br, product = bfl$product, se_prod = bfl$se_prod,
             prod_lo = bfl$prod_lo, prod_hi = bfl$prod_hi),
  t_sc[market == "England & Wales (flat)" & mode == "levels" & rung == "sectors within LA",
       .(slug = "gb_flat", market = "England & Wales (flats)", tier = 1L, stage_id = 2L,
         rung_label = "Postcode sectors within LA", admin_level = "sector", effects = "LA x year",
         units, clusters, beta_f, se_f, beta_r, se_r, product, se_prod, prod_lo, prod_hi)],
  t_sc[market == "England & Wales (flat)" & mode == "levels" & rung == "LAs within region",
       .(slug = "gb_flat", market = "England & Wales (flats)", tier = 1L, stage_id = 3L,
         rung_label = "Local authorities within region", admin_level = "lad", effects = "Region x year",
         units, clusters, beta_f, se_f, beta_r, se_r, product, se_prod, prod_lo, prod_hi)],
  t_sc[market == "England & Wales (flat)" & mode == "levels" & rung == "regions",
       .(slug = "gb_flat", market = "England & Wales (flats)", tier = 1L, stage_id = 4L,
         rung_label = "Regions nationally", admin_level = "region", effects = "Year only",
         units, clusters, beta_f, se_f, beta_r, se_r, product, se_prod, prod_lo, prod_hi)]
))

# Taiwan (MOI PLVR flats)
tw_rows <- rbindlist(list(
  pick_std_row("taiwan", "E2", "flat", "within geo_township x period", "^1/99")[, `:=`(stage_id = 1L, rung_label = "Same flat", effects = "Township x quarter")],
  pick_std_row("taiwan", "E3", "flat", "geo_road within geo_township x year")[, `:=`(stage_id = 2L, rung_label = "Roads within township", effects = "Township x year")],
  pick_std_row("taiwan", "E3", "flat", "geo_township within geo_county x year")[, `:=`(stage_id = 3L, rung_label = "Townships within county", effects = "County x year")],
  pick_std_row("taiwan", "E3", "flat", "geo_township, year effects only")[, `:=`(stage_id = 4L, rung_label = "Townships nationally", effects = "Year only")],
  pick_std_row("taiwan", "E3", "flat", "geo_county, year effects only")[, `:=`(stage_id = 4L, rung_label = "Counties nationally", effects = "Year only")]
))[, `:=`(market = "Taiwan (MOI PLVR)", tier = 1L)]

# South Korea, Seoul (RTMS flats)
kr_rows <- rbindlist(list(
  pick_std_row("korea_seoul", "E2", "flat", "within geo_dong x period", "^1/99")[, `:=`(stage_id = 1L, rung_label = "Parcel-floor-area cell", effects = "Dong x quarter")],
  pick_std_row("korea_seoul", "E3", "flat", "geo_dong within geo_city x year")[, `:=`(stage_id = 2L, rung_label = "Legal neighbourhoods (dong)", effects = "City x year")],
  pick_std_row("korea_seoul", "E3", "flat", "geo_gu within geo_city x year")[, `:=`(stage_id = 3L, rung_label = "Districts (gu)", effects = "City x year")]
))[, `:=`(market = "South Korea, Seoul (RTMS)", tier = 1L)]

# Singapore Private (URA flats)
ura_rows <- rbindlist(list(
  pick_std_row("sg_ura", "E2", "flat", "within geo_town x period", "^1/99")[, `:=`(stage_id = 1L, rung_label = "Project-area cell", effects = "Town x quarter")],
  pick_std_row("sg_ura", "E3", "flat", "geo_town within geo_region x year")[, `:=`(stage_id = 3L, rung_label = "Towns within region", effects = "Region x year")],
  pick_std_row("sg_ura", "E3", "flat", "geo_town, year effects only")[, `:=`(stage_id = 4L, rung_label = "Towns nationally", effects = "Year only")],
  pick_std_row("sg_ura", "E3", "flat", "geo_region, year effects only")[, `:=`(stage_id = 4L, rung_label = "Regions nationally", effects = "Year only")]
))[, `:=`(market = "Singapore, private (URA)", tier = 1L)]

# Singapore Public (HDB flats): combine E2 cell row + direct E3 rows
hdb_e2 <- pick_std_row("sg_hdb", "E2", "flat", "within geo_town x period", "^1/99")[, `:=`(
  stage_id = 1L, rung_label = "Block-type cell", effects = "Town x quarter",
  market = "Singapore, public (HDB)", tier = 1L)]
hdb_rows <- rbindlist(list(hdb_e2, e3_hdb), use.names = TRUE, fill = TRUE)

# NYC FirstMover x DOF: E3 tracts -> neighbourhoods -> ZIPs -> Community districts
# (Same-apartment E2 has 78 pairs < 100 after the Category-17 co-op unit-key fix)
nyc_rows <- e3_nyc

# Dubai (Ejari x DLD flats)
ae_rows <- rbindlist(list(
  pick_std_row("ae_dubai", "E2", "flat", "within geo_area x period", "^1/99")[, `:=`(stage_id = 1L, rung_label = "Project-room-area cell", effects = "DLD area x quarter")],
  pick_std_row("ae_dubai", "E3", "flat", "geo_area, year effects only")[, `:=`(stage_id = 3L, rung_label = "DLD areas across emirate", effects = "Year only")]
))[, `:=`(market = "Dubai (Ejari x DLD)", tier = 1L)]

# United States AHS (same house -> metro in region -> metro national)
ahs_rev <- fread(resolve_upstream("intl/us_ahs/results_us_reverse_elasticity.csv"))[
  design == "different-household waves (preferred)" & ptype == "single_family_1unit"][1L]
ahs_rows <- rbindlist(list(
  data.table(slug = "us_ahs", admin_level = "dwelling", effects = "Metro x wave",
             units = as.integer(ahs_rev$units), clusters = as.integer(ahs_rev$units),
             beta_f = ahs_rev$beta_f, se_f = ahs_rev$se_f,
             beta_r = ahs_rev$beta_r, se_r = ahs_rev$se_r,
             product = ahs_rev$product, se_prod = ahs_rev$boot_sd,
             prod_lo = ahs_rev$boot_p025, prod_hi = ahs_rev$boot_p975,
             stage_id = 1L, rung_label = "Same house (different-HH waves)"),
  pick_std_row("us_ahs", "E3", "house", "geo_metro within geo_region x year")[, `:=`(stage_id = 3L, rung_label = "Metros within Census region", effects = "Region x year")],
  pick_std_row("us_ahs", "E3", "house", "geo_metro, year effects only")[, `:=`(stage_id = 4L, rung_label = "Metros nationally", effects = "Year only")]
))[, `:=`(market = "United States (AHS)", tier = 1L)]

# United States CE (Tier 2 survey microdata)
ce_rows <- rbindlist(list(
  pick_std_row("us_ce", "E2", "house", "within geo_psu x period", "^1/99")[, `:=`(stage_id = 1L, rung_label = "Same dwelling", effects = "PSU x wave")],
  pick_std_row("us_ce", "E3", "house", "geo_state within geo_census_region x year")[, `:=`(stage_id = 3L, rung_label = "States within Census region", effects = "Region x year")],
  pick_std_row("us_ce", "E3", "house", "geo_psu, year effects only")[, `:=`(stage_id = 4L, rung_label = "PSUs nationally", effects = "Year only")],
  pick_std_row("us_ce", "E3", "house", "geo_census_region, year effects only")[, `:=`(stage_id = 4L, rung_label = "Census regions nationally", effects = "Year only")]
))[, `:=`(market = "United States (CE survey)", tier = 2L)]

# United States PSID (Tier 2 survey microdata)
psid_rows <- rbindlist(list(
  pick_std_row("us_psid", "E2", "house", "within geo_state x period", "^1/99")[, `:=`(stage_id = 1L, rung_label = "Same dwelling", effects = "State x wave")],
  pick_std_row("us_psid", "E3", "house", "geo_state, year effects only")[, `:=`(stage_id = 4L, rung_label = "States nationally", effects = "Year only")]
))[, `:=`(market = "United States (PSID)", tier = 2L)]

# Georgia IHS (Tier 2 survey microdata)
ge_rows <- rbindlist(list(
  pick_std_row("georgia_ihs", "E3", "house", "geo_region_ur within geo_region x year")[, `:=`(stage_id = 3L, rung_label = "Urban/rural within region", effects = "Region x year")],
  pick_std_row("georgia_ihs", "E3", "house", "geo_region, year effects only")[, `:=`(stage_id = 4L, rung_label = "Regions nationally", effects = "Year only")]
))[, `:=`(market = "Georgia (IHS)", tier = 2L)]

# Nigeria GHS-Panel (Tier 2 survey panel)
ng_rows <- rbindlist(list(
  pick_std_row("nigeria_ghsp", "E2", "house", "within geo_ea x period", "^1/99")[, `:=`(stage_id = 1L, rung_label = "Same dwelling", effects = "EA x wave")],
  pick_std_row("nigeria_ghsp", "E3", "house", "geo_state, year effects only")[, `:=`(stage_id = 4L, rung_label = "States nationally", effects = "Year only")]
))[, `:=`(market = "Nigeria (GHS-Panel)", tier = 2L)]

# Colombia ECV (Tier 2 survey microdata)
co_rows <- rbindlist(list(
  pick_std_row("colombia_ecv", "E3", "house", "geo_municipality within geo_department x year")[, `:=`(stage_id = 3L, rung_label = "Municipalities within department", effects = "Department x year")],
  pick_std_row("colombia_ecv", "E3", "house", "geo_department, year effects only")[, `:=`(stage_id = 4L, rung_label = "Departments nationally", effects = "Year only")]
))[, `:=`(market = "Colombia (ECV)", tier = 2L)]

# Italy SHIW (Tier 2 survey microdata): combine E2 same-dwelling + direct E3 rows
it_e2 <- pick_std_row("italy_shiw", "E2", "pooled", "within geo_region_x_size x period", "^1/99")[, `:=`(
  stage_id = 1L, rung_label = "Same dwelling", effects = "Region x size x wave",
  market = "Italy (SHIW)", tier = 2L, fig_pick = TRUE)]
it_rows <- rbindlist(list(it_e2, e3_it), use.names = TRUE, fill = TRUE)

# Indonesia IFLS (Tier 2 survey microdata)
id_rows <- rbindlist(list(
  pick_std_row("indonesia_ifls", "E2", "house", "within geo_community_ea x period", "^1/99")[, `:=`(stage_id = 1L, rung_label = "Same dwelling", effects = "Community EA x wave")],
  pick_std_row("indonesia_ifls", "E3", "house", "geo_kabupaten, year effects only")[, `:=`(stage_id = 4L, rung_label = "Kabupaten nationally", effects = "Year only")]
))[, `:=`(market = "Indonesia (IFLS)", tier = 2L)]

# Micro-backed fine-to-coarse record datasets (NSW, US ACS, San Francisco)
nsw_f_rows <- rbindlist(list(
  pick_std_row("anz_area_nsw", "E3", "flat", "geo_postcode within geo_postcode_district x year")[, `:=`(stage_id = 2L, rung_label = "Postcodes within district (flats)", effects = "District x year")],
  pick_std_row("anz_area_nsw", "E3", "flat", "geo_postcode, year effects only")[, `:=`(stage_id = 3L, rung_label = "Postcodes statewide (flats)", effects = "Year only")],
  pick_std_row("anz_area_nsw", "E3", "flat", "geo_postcode_district, year effects only")[, `:=`(stage_id = 4L, rung_label = "Postcode districts statewide (flats)", effects = "Year only")]
))[, `:=`(slug = "anz_nsw_flat", market = "Australia, NSW (flats)", tier = 3L)]

nsw_h_rows <- rbindlist(list(
  pick_std_row("anz_area_nsw", "E3", "house", "geo_postcode within geo_postcode_district x year")[, `:=`(stage_id = 2L, rung_label = "Postcodes within district (houses)", effects = "District x year")],
  pick_std_row("anz_area_nsw", "E3", "house", "geo_postcode, year effects only")[, `:=`(stage_id = 4L, rung_label = "Postcodes statewide (houses)", effects = "Year only")]
))[, `:=`(slug = "anz_nsw_house", market = "Australia, NSW (houses)", tier = 3L)]

acs_f_rows <- rbindlist(list(
  pick_std_row("us_acs_puma", "E3", "flat", "geo_puma within geo_state x year")[, `:=`(stage_id = 3L, rung_label = "PUMAs within state (flats)", effects = "State x year")],
  pick_std_row("us_acs_puma", "E3", "flat", "geo_state, year effects only")[, `:=`(stage_id = 4L, rung_label = "States nationally (flats)", effects = "Year only")]
))[, `:=`(slug = "us_acs_flat", market = "United States (ACS flats)", tier = 3L)]

acs_h_rows <- rbindlist(list(
  pick_std_row("us_acs_puma", "E3", "house", "geo_puma within geo_state x year")[, `:=`(stage_id = 3L, rung_label = "PUMAs within state (houses)", effects = "State x year")],
  pick_std_row("us_acs_puma", "E3", "house", "geo_state, year effects only")[, `:=`(stage_id = 4L, rung_label = "States nationally (houses)", effects = "Year only")]
))[, `:=`(slug = "us_acs_house", market = "United States (ACS houses)", tier = 3L)]

sf_rows <- t_sc[market == "San Francisco (Rent Board x Prop 13)", .(
  slug        = "us_sf_rentboard",
  market      = "San Francisco (Rent Board)",
  tier        = 3L,
  stage_id    = fcase(grepl("within neighbourhood", rung), 2L, grepl("blocks, citywide", rung), 3L, default = 4L),
  rung_label  = fcase(grepl("within neighbourhood", rung), "Blocks within neighbourhood",
                      grepl("blocks, citywide", rung), "Blocks citywide",
                      default = "Neighbourhoods citywide"),
  admin_level = rung,
  effects     = fcase(grepl("within neighbourhood", rung), "Neighbourhood", default = "Citywide"),
  units, clusters, beta_f, se_f, beta_r, se_r, product, se_prod, prod_lo, prod_hi
)]

all_ladders <- rbindlist(list(
  gb_h_rows, gb_f_rows, tw_rows, kr_rows, ura_rows, hdb_rows,
  nyc_rows, ae_rows, ahs_rows, ce_rows, psid_rows, it_rows, id_rows, ge_rows, ng_rows, co_rows,
  nsw_f_rows, nsw_h_rows, acs_f_rows, acs_h_rows, sf_rows
), use.names = TRUE, fill = TRUE)
all_ladders[is.na(fig_pick), fig_pick := TRUE]

fwrite(all_ladders, file.path(PATHS$out, "micro_scale_ladders_R.csv"))
cat(sprintf("Wrote micro_scale_ladders_R.csv (%d rows across %d series)\n",
            nrow(all_ladders), uniqueN(all_ladders$slug)))

# Canonical 4-stage series for Figure 2 Panel B
panel_b <- all_ladders[fig_pick == TRUE, .(
  product    = product[.N],
  se_prod    = se_prod[.N],
  beta_f     = beta_f[.N],
  rung_label = rung_label[.N]
), by = .(tier, slug, market, stage_id)]
setorder(panel_b, tier, slug, stage_id)

cat("\n--- Canonical 4-Stage Micro-to-Aggregate Trajectories ---\n")
print(dcast(panel_b, tier + slug + market ~ stage_id, value.var = "product"))
cat("\n--- Cross-dataset median product by stage (Tiers 1-2 microdata) ---\n")
print(panel_b[tier %in% c(1L, 2L), .(
  n_series = .N,
  med_prod = round(median(product), 3),
  p25_prod = round(quantile(product, 0.25), 3),
  p75_prod = round(quantile(product, 0.75), 3),
  med_bf   = round(median(beta_f), 3)
), by = stage_id][order(stage_id)])

fwrite(panel_b, file.path(PATHS$out, "micro_scale_panelB_R.csv"))
cat(sprintf("Completed 11_micro_scale_ladders.R in %.2fs\n", (proc.time() - t0)[["elapsed"]]))
