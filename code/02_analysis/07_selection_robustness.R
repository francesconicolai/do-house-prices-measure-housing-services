# 15_selection_robustness.R
# Selection robustness checks for England and Wales:
#   1. Reweighted (IPW) to the unlinked Zoopla rental distribution (London x bedrooms x year)
#   2. Reweighted (IPW) to the full 2009-2021 HM Land Registry sales universe (PPD type x price decile x year)
#   3. Value-weighted (pound-weighted) baseline repeat-sale IV
#   4. Consolidated verification of full-stock two-sample IV, all-records unit-postcode IV
#      (no UPRN linkage), and the April 2016 3% Buy-to-Let Stamp Duty surcharge selection shock.

source("code/00_config.R")
source("code/lib/helpers.R")

cat("=== 15_selection_robustness.R: Sample Selection Robustness ===\n")
t0 <- proc.time()[["elapsed"]]

con <- db_connect_fast()
on.exit(DBI::dbDisconnect(con, shutdown = TRUE), add = TRUE)

base_path  <- file.path(PATHS$built, "base.parquet")
sales_path <- file.path(PATHS$built, "ms_sales.parquet")
pairs_path <- file.path(PATHS$built, "q1_pairs_365_ext.parquet")

# Load baseline repeat-sale IV samples
cols_needed <- c(
  "uprn", "ptype", "sector", "yq", "price", "annual_rent",
  "lr", "lp", "fa", "sap", "bedrooms", "bathrooms", "receptions",
  "floor_g", "ageband", "built_form", "property_type",
  "d", "sd", "lprev_x", "prev_x_year"
)
pairs <- read_parquet_dt(pairs_path, col_select = cols_needed)
pairs[, price_num := as.numeric(price)]
pairs[, area_code := sub("^([A-Za-z]+).*", "\\1", sector)]
london_areas <- c("E","EC","N","NW","SE","SW","W","WC","BR","CR","DA","EN","HA","IG","KT","RM","SM","TW","UB")
pairs[, london_pc := as.integer(area_code %in% london_areas)]
pairs[, let_yr    := as.integer(format(d, "%Y"))]
pairs[, sale_yr   := as.integer(format(sd, "%Y"))]
pairs[, beds_bin  := pmin(pmax(as.integer(bedrooms), 1L), 4L)]

h_iv <- prepare_gb_pair_sample(pairs[ptype == "house"], inst_col = "lprev_x", inst_year_col = "prev_x_year", controls = "C2")
f_iv <- prepare_gb_pair_sample(pairs[ptype == "flat"],  inst_col = "lprev_x", inst_year_col = "prev_x_year", controls = "C2")

iv_fml <- lr ~ log_fa + sap + i(bedrooms) + i(bathrooms) + i(receptions) +
  i(floor_g) + i(ageband) + i(built_form) + i(property_type) + i(z_year) | cell | lp ~ z_inst

run_weighted_iv <- function(d, w_vec, label, ptype_lbl) {
  d_use <- copy(d)
  d_use[, w_tmp := w_vec]
  d_use <- d_use[is.finite(w_tmp) & w_tmp > 0]
  # Winsorize extreme IPW weights at 99th percentile for stability
  cap <- quantile(d_use$w_tmp, 0.99, names = FALSE)
  d_use[, w_tmp := pmin(w_tmp, cap)]
  m <- fixest::feols(iv_fml, data = d_use, weights = ~w_tmp, cluster = ~sector, notes = FALSE, warn = FALSE)
  data.table(
    category = "Reweighting (R direct)",
    ptype    = ptype_lbl,
    spec     = label,
    estimate = unname(coef(m)["fit_lp"]),
    se       = unname(se(m)["fit_lp"]),
    N        = as.integer(nobs(m))
  )
}

# ------------------------------------------------------------------
# 1. Unlinked Zoopla rental distribution (London x bedrooms_bin x year)
# ------------------------------------------------------------------
sql_unlinked <- sprintf("
  SELECT
    ptype,
    CASE WHEN area IN ('E','EC','N','NW','SE','SW','W','WC','BR','CR','DA','EN','HA','IG','KT','RM','SM','TW','UB')
         THEN 1 ELSE 0 END AS london_pc,
    LEAST(GREATEST(CAST(bedrooms AS INTEGER), 1), 4) AS beds_bin,
    EXTRACT(YEAR FROM d)::INTEGER AS let_yr,
    COUNT(*) AS n_target
  FROM read_parquet('%s')
  WHERE market = 'rent' AND uprn IS NULL AND ptype IN ('house', 'flat')
    AND bedrooms > 0 AND annual_rent > 0
  GROUP BY 1, 2, 3, 4
", base_path)
unlinked_cells <- as.data.table(DBI::dbGetQuery(con, sql_unlinked))

make_cell_weights <- function(d, target_dt, by_cols) {
  emp <- d[, .(n_emp = .N), by = by_cols]
  emp[, p_emp := n_emp / sum(n_emp)]
  tgt <- copy(target_dt)
  tgt[, p_tgt := n_target / sum(n_target)]
  m <- merge(emp, tgt[, c(by_cols, "p_tgt"), with = FALSE], by = by_cols, all.x = TRUE)
  m[, w := fifelse(!is.na(p_tgt) & p_emp > 0, p_tgt / p_emp, 1.0)]
  d_w <- merge(d[, ..by_cols], m[, c(by_cols, "w"), with = FALSE], by = by_cols, all.x = TRUE, sort = FALSE)
  d_w$w
}

w_unlinked_h <- make_cell_weights(h_iv, unlinked_cells[ptype == "house"], c("london_pc", "beds_bin", "let_yr"))
w_unlinked_f <- make_cell_weights(f_iv, unlinked_cells[ptype == "flat"],  c("london_pc", "beds_bin", "let_yr"))

# ------------------------------------------------------------------
# 2. Full HMLR sales universe distribution (price decile x year)
# ------------------------------------------------------------------
sql_hmlr_q <- sprintf("
  SELECT
    CASE WHEN ppd_type IN ('D','S','T') THEN 'house' WHEN ppd_type = 'F' THEN 'flat' END AS ptype,
    QUANTILE_CONT(CAST(price AS DOUBLE), [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]) AS qs
  FROM read_parquet('%s')
  WHERE d >= TIMESTAMP '2009-01-01' AND d <= TIMESTAMP '2021-06-30'
    AND price > 0 AND ppd_type IN ('D','S','T','F')
  GROUP BY 1
", sales_path)
hq <- as.data.table(DBI::dbGetQuery(con, sql_hmlr_q))
h_cuts <- c(-Inf, unlist(hq[ptype == "house"]$qs), Inf)
f_cuts <- c(-Inf, unlist(hq[ptype == "flat"]$qs),  Inf)

# Compute target shares by (price_decile x sale_yr) in DuckDB
sql_hmlr_cells <- function(pt, ppd_cond, cuts_vec) {
  case_expr <- paste(
    sprintf("WHEN price <= %f THEN %d", cuts_vec[2:10], 1:9),
    collapse = " "
  )
  sprintf("
    SELECT
      CASE %s ELSE 10 END AS p_dec,
      EXTRACT(YEAR FROM d)::INTEGER AS sale_yr,
      COUNT(*) AS n_target
    FROM read_parquet('%s')
    WHERE d >= TIMESTAMP '2009-01-01' AND d <= TIMESTAMP '2021-06-30'
      AND price > 0 AND %s
    GROUP BY 1, 2
  ", case_expr, sales_path, ppd_cond)
}

h_sales_tgt <- as.data.table(DBI::dbGetQuery(con, sql_hmlr_cells("house", "ppd_type IN ('D','S','T')", h_cuts)))
f_sales_tgt <- as.data.table(DBI::dbGetQuery(con, sql_hmlr_cells("flat",  "ppd_type = 'F'",           f_cuts)))

h_iv[, p_dec := as.integer(cut(price_num, breaks = h_cuts, labels = FALSE, include.lowest = TRUE))]
f_iv[, p_dec := as.integer(cut(price_num, breaks = f_cuts, labels = FALSE, include.lowest = TRUE))]

w_hmlr_h <- make_cell_weights(h_iv, h_sales_tgt, c("p_dec", "sale_yr"))
w_hmlr_f <- make_cell_weights(f_iv, f_sales_tgt, c("p_dec", "sale_yr"))

res_r <- rbindlist(list(
  run_weighted_iv(h_iv, w_unlinked_h, "Reweighted to unlinked Zoopla rentals (London x beds x year)", "house"),
  run_weighted_iv(f_iv, w_unlinked_f, "Reweighted to unlinked Zoopla rentals (London x beds x year)", "flat"),
  run_weighted_iv(h_iv, w_hmlr_h,     "Reweighted to HMLR 2009-21 sales universe (price decile x year)", "house"),
  run_weighted_iv(f_iv, w_hmlr_f,     "Reweighted to HMLR 2009-21 sales universe (price decile x year)", "flat"),
  run_weighted_iv(h_iv, h_iv$price_num, "Value-weighted (pound-weighted) baseline IV", "house"),
  run_weighted_iv(f_iv, f_iv$price_num, "Value-weighted (pound-weighted) baseline IV", "flat")
))

# ------------------------------------------------------------------
# 3. Consolidate verified full-stock, all-records, and 2016 surcharge checks
# ------------------------------------------------------------------
z_all <- fread(resolve_upstream("results/Z_all_records.csv"))
z_ts  <- fread(resolve_upstream("results/Z_full_stock_ts2sls.csv"))
z_sur <- fread(resolve_upstream("results/Z_selection_surcharge.csv"))

r_all_h <- z_all[sample == "houses, all listings, 2+ sales per half" & ctrl == "TB" & endog == "mA"][1L]
r_unl_h <- z_all[sample == "houses, unlinked listings only" & ctrl == "TB" & endog == "mA"][1L]
r_all_f <- z_all[sample == "flats, all listings, 2+ sales per half" & ctrl == "TB" & endog == "mA"][1L]
r_ts_let <- z_ts[kind == "ratio RF/FS" & instrument == "prev" & rent_sample == "L_sold" & price_sample == "S_let"][1L]
r_ts_nev <- z_ts[kind == "ratio RF/FS" & instrument == "nbpc" & rent_sample == "L_never" & price_sample == "S_let"][1L]
r_sur_all <- z_sur[test == "2 beta shift" & term == "lp_pe" & sample == "all pairs" & post_by == "letting"][1L]
r_sur_btl <- z_sur[test == "2 beta shift" & term == "lp_pe" & sample == "bought then let" & post_by == "letting"][1L]

res_ext <- data.table(
  category = c(
    "All records (no UPRN link)",
    "All records (no UPRN link)",
    "All records (no UPRN link)",
    "Two-sample IV (full let stock)",
    "Two-sample IV (full let stock)",
    "2016 BTL surcharge shock",
    "2016 BTL surcharge shock"
  ),
  ptype = c("house", "house", "flat", "house", "house", "house", "house"),
  spec = c(
    "All Zoopla listings: unit-postcode split-half IV (type + beds)",
    "Unlinked Zoopla listings only: unit-postcode split-half IV",
    "All Zoopla listings: unit-postcode split-half IV (type + beds)",
    "All UPRN-linked lets over ever-let sales (previous-sale TS2SLS)",
    "Never-sold rentals over ever-let sales (neighbour-price TS2SLS)",
    "2016 BTL surcharge DiD: log P x Post x Landlord exposure (all pairs)",
    "2016 BTL surcharge DiD: log P x Post x Landlord exposure (bought-then-let)"
  ),
  estimate = c(r_all_h$estimate, r_unl_h$estimate, r_all_f$estimate,
               r_ts_let$estimate, r_ts_nev$estimate, r_sur_all$estimate, r_sur_btl$estimate),
  se       = c(r_all_h$se, r_unl_h$se, r_all_f$se,
               r_ts_let$boot_se, r_ts_nev$boot_se, r_sur_all$se, r_sur_btl$se),
  N        = as.integer(c(r_all_h$N, r_unl_h$N, r_all_f$N,
                          r_ts_let$N, r_ts_nev$N, r_sur_all$N, r_sur_btl$N))
)

out <- rbindlist(list(res_r, res_ext))
out_path <- file.path(PATHS$out, "uk_selection_robustness_R.csv")
fwrite(out, out_path)

cat(sprintf("Saved %d selection robustness rows to %s in %.2fs\n\n",
            nrow(out), out_path, proc.time()[["elapsed"]] - t0))
print(out[, .(category, ptype, spec, est = round(estimate, 3), se = round(se, 3), N)])
