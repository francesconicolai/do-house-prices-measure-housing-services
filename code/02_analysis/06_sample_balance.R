# 14_sample_balance.R
# Compute sample balance comparing:
#   Panel A (Rental side, Zoopla 2009-2021):
#     (1) All Zoopla rental listings (base.parquet, market = 'rent')
#     (2) UPRN-linked Zoopla rental listings (uprn IS NOT NULL)
#     (3) 365-day sale-matched letting-sale pairs (q1_pairs_365_ext.parquet)
#     (4) Baseline repeat-sale IV estimation sample (34,990 houses; 5,584 flats)
#   Panel B (Sales side, HM Land Registry Price Paid 2009-2021):
#     (1) All HMLR residential sales 2009-01 to 2021-06 (ms_sales.parquet)
#     (2) 365-day rent-matched letting-sale pairs
#     (3) Baseline repeat-sale IV estimation sample
# Reports means, SDs, medians, and Imbens-Rubin normalized differences vs. full universe.

source("code/00_config.R")
source("code/lib/helpers.R")

cat("=== 14_sample_balance.R: Sample Balance (Matched vs. Full Market Universes) ===\n")
t0 <- proc.time()[["elapsed"]]

con <- db_connect_fast()
on.exit(DBI::dbDisconnect(con, shutdown = TRUE), add = TRUE)

base_path  <- file.path(PATHS$built, "base.parquet")
sales_path <- file.path(PATHS$built, "ms_sales.parquet")
pairs_path <- file.path(PATHS$built, "q1_pairs_365_ext.parquet")

# ------------------------------------------------------------------
# 1. Rental universe & UPRN-linked rentals from base.parquet (DuckDB)
# ------------------------------------------------------------------
sql_rent <- sprintf("
  WITH r AS (
    SELECT
      ptype,
      uprn IS NOT NULL AS linked,
      CAST(annual_rent AS DOUBLE) AS rent,
      CASE WHEN annual_rent > 0 THEN LN(CAST(annual_rent AS DOUBLE)) ELSE NULL END AS lr,
      CASE WHEN bedrooms > 0 AND bedrooms <= 20 THEN CAST(bedrooms AS DOUBLE) ELSE NULL END AS beds,
      CASE WHEN fa > 0 AND fa <= 2000 THEN CAST(fa AS DOUBLE) ELSE NULL END AS fa,
      CASE WHEN sap > 0 AND sap <= 100 THEN CAST(sap AS DOUBLE) ELSE NULL END AS sap,
      CASE WHEN area IN ('E','EC','N','NW','SE','SW','W','WC','BR','CR','DA','EN','HA','IG','KT','RM','SM','TW','UB')
           THEN 1.0 ELSE 0.0 END AS london_pc
    FROM read_parquet('%s')
    WHERE market = 'rent' AND ptype IN ('house', 'flat') AND annual_rent > 0
  )
  SELECT
    ptype,
    'all_zoopla_rent' AS stage,
    COUNT(*) AS N,
    AVG(rent) AS mean_rent, STDDEV_SAMP(rent) AS sd_rent, MEDIAN(rent) AS med_rent,
    AVG(lr) AS mean_lr, STDDEV_SAMP(lr) AS sd_lr,
    AVG(beds) AS mean_beds, STDDEV_SAMP(beds) AS sd_beds,
    AVG(fa) AS mean_fa, STDDEV_SAMP(fa) AS sd_fa,
    AVG(sap) AS mean_sap, STDDEV_SAMP(sap) AS sd_sap,
    AVG(london_pc) AS mean_london
  FROM r
  GROUP BY ptype
  UNION ALL
  SELECT
    ptype,
    'uprn_linked_rent' AS stage,
    COUNT(*) AS N,
    AVG(rent) AS mean_rent, STDDEV_SAMP(rent) AS sd_rent, MEDIAN(rent) AS med_rent,
    AVG(lr) AS mean_lr, STDDEV_SAMP(lr) AS sd_lr,
    AVG(beds) AS mean_beds, STDDEV_SAMP(beds) AS sd_beds,
    AVG(fa) AS mean_fa, STDDEV_SAMP(fa) AS sd_fa,
    AVG(sap) AS mean_sap, STDDEV_SAMP(sap) AS sd_sap,
    AVG(london_pc) AS mean_london
  FROM r
  WHERE linked
  GROUP BY ptype
", base_path)

rent_univ <- as.data.table(DBI::dbGetQuery(con, sql_rent))

# ------------------------------------------------------------------
# 2. Sales universe (2009-01-01 to 2021-06-30) from ms_sales.parquet
# ------------------------------------------------------------------
sql_sales <- sprintf("
  WITH s AS (
    SELECT
      CASE WHEN ppd_type IN ('D','S','T') THEN 'house'
           WHEN ppd_type = 'F' THEN 'flat' END AS ptype,
      CAST(price AS DOUBLE) AS price,
      CASE WHEN price > 0 THEN LN(CAST(price AS DOUBLE)) ELSE NULL END AS lp
    FROM read_parquet('%s')
    WHERE d >= TIMESTAMP '2009-01-01' AND d <= TIMESTAMP '2021-06-30'
      AND price > 0
      AND ppd_type IN ('D','S','T','F')
  )
  SELECT
    ptype,
    'all_hmlr_sales' AS stage,
    COUNT(*) AS N,
    AVG(price) AS mean_price, STDDEV_SAMP(price) AS sd_price, MEDIAN(price) AS med_price,
    AVG(lp) AS mean_lp, STDDEV_SAMP(lp) AS sd_lp
  FROM s
  GROUP BY ptype
", sales_path)

sales_univ <- as.data.table(DBI::dbGetQuery(con, sql_sales))

# ------------------------------------------------------------------
# 3. Matched 365-day sample & baseline repeat-sale IV sample
# ------------------------------------------------------------------
cols_needed <- c(
  "uprn", "ptype", "sector", "yq", "price", "annual_rent",
  "lr", "lp", "fa", "sap", "bedrooms", "bathrooms", "receptions",
  "floor_g", "ageband", "built_form", "property_type",
  "lprev_x", "prev_x_year"
)
pairs <- read_parquet_dt(pairs_path, col_select = cols_needed)
pairs[, price_num := as.numeric(price)]
pairs[, rent_num  := as.numeric(annual_rent)]
pairs[, area_code := sub("^([A-Za-z]+).*", "\\1", sector)]
london_areas <- c("E","EC","N","NW","SE","SW","W","WC","BR","CR","DA","EN","HA","IG","KT","RM","SM","TW","UB")
pairs[, london_pc := as.numeric(area_code %in% london_areas)]

summ_pairs_rent <- function(d, pt, stg) {
  beds_clean <- fifelse(d$bedrooms > 0 & d$bedrooms <= 20, as.numeric(d$bedrooms), NA_real_)
  fa_clean   <- fifelse(d$fa > 0 & d$fa <= 2000, as.numeric(d$fa), NA_real_)
  sap_clean  <- fifelse(d$sap > 0 & d$sap <= 100, as.numeric(d$sap), NA_real_)
  data.table(
    ptype       = pt,
    stage       = stg,
    N           = nrow(d),
    mean_rent   = mean(d$rent_num, na.rm = TRUE),
    sd_rent     = sd(d$rent_num, na.rm = TRUE),
    med_rent    = median(d$rent_num, na.rm = TRUE),
    mean_lr     = mean(d$lr, na.rm = TRUE),
    sd_lr       = sd(d$lr, na.rm = TRUE),
    mean_beds   = mean(beds_clean, na.rm = TRUE),
    sd_beds     = sd(beds_clean, na.rm = TRUE),
    mean_fa     = mean(fa_clean, na.rm = TRUE),
    sd_fa       = sd(fa_clean, na.rm = TRUE),
    mean_sap    = mean(sap_clean, na.rm = TRUE),
    sd_sap      = sd(sap_clean, na.rm = TRUE),
    mean_london = mean(d$london_pc, na.rm = TRUE)
  )
}

summ_pairs_sales <- function(d, pt, stg) {
  data.table(
    ptype      = pt,
    stage      = stg,
    N          = nrow(d),
    mean_price = mean(d$price_num, na.rm = TRUE),
    sd_price   = sd(d$price_num, na.rm = TRUE),
    med_price  = median(d$price_num, na.rm = TRUE),
    mean_lp    = mean(d$lp, na.rm = TRUE),
    sd_lp      = sd(d$lp, na.rm = TRUE)
  )
}

h_full <- pairs[ptype == "house"]
f_full <- pairs[ptype == "flat"]
h_iv   <- prepare_gb_pair_sample(h_full, inst_col = "lprev_x", inst_year_col = "prev_x_year", controls = "C2")
f_iv   <- prepare_gb_pair_sample(f_full, inst_col = "lprev_x", inst_year_col = "prev_x_year", controls = "C2")

rent_bal <- rbindlist(list(
  rent_univ,
  summ_pairs_rent(h_full, "house", "matched_365"),
  summ_pairs_rent(h_iv,   "house", "repeat_sale_iv"),
  summ_pairs_rent(f_full, "flat",  "matched_365"),
  summ_pairs_rent(f_iv,   "flat",  "repeat_sale_iv")
))

sales_bal <- rbindlist(list(
  sales_univ,
  summ_pairs_sales(h_full, "house", "matched_365"),
  summ_pairs_sales(h_iv,   "house", "repeat_sale_iv"),
  summ_pairs_sales(f_full, "flat",  "matched_365"),
  summ_pairs_sales(f_iv,   "flat",  "repeat_sale_iv")
))

# Compute Imbens-Rubin normalized differences:
# - log rent and bedrooms vs. full Zoopla rental universe
# - EPC floor area and SAP score vs. UPRN-linked rental universe (EPC joins via UPRN)
# - log sale price vs. full 2009-2021 HM Land Registry sales universe
norm_diff <- function(m1, s1, m0, s0) (m1 - m0) / sqrt(0.5 * (s1^2 + s0^2))

rent_bal[stage == "all_zoopla_rent", `:=`(mean_fa = NA_real_, sd_fa = NA_real_, mean_sap = NA_real_, sd_sap = NA_real_)]

for (pt in c("house", "flat")) {
  u  <- rent_bal[ptype == pt & stage == "all_zoopla_rent"]
  ul <- rent_bal[ptype == pt & stage == "uprn_linked_rent"]
  rent_bal[ptype == pt, `:=`(
    nd_lr   = norm_diff(mean_lr,   sd_lr,   u$mean_lr,    u$sd_lr),
    nd_beds = norm_diff(mean_beds, sd_beds, u$mean_beds,  u$sd_beds),
    nd_fa   = norm_diff(mean_fa,   sd_fa,   ul$mean_fa,   ul$sd_fa),
    nd_sap  = norm_diff(mean_sap,  sd_sap,  ul$mean_sap,  ul$sd_sap)
  )]
  us <- sales_bal[ptype == pt & stage == "all_hmlr_sales"]
  sales_bal[ptype == pt, `:=`(
    nd_lp = norm_diff(mean_lp, sd_lp, us$mean_lp, us$sd_lp)
  )]
}

fwrite(rent_bal,  file.path(PATHS$out, "uk_balance_rent_R.csv"))
fwrite(sales_bal, file.path(PATHS$out, "uk_balance_sales_R.csv"))

cat(sprintf("Saved rental and sales balance tables in %.2fs\n\n", proc.time()[["elapsed"]] - t0))
cat("--- RENTAL BALANCE ---\n")
print(rent_bal[, .(ptype, stage, N,
                   med_rent = round(med_rent, 0),
                   mean_lr = round(mean_lr, 3), sd_lr = round(sd_lr, 3), nd_lr = round(nd_lr, 2),
                   mean_beds = round(mean_beds, 2), nd_beds = round(nd_beds, 2),
                   mean_fa = round(mean_fa, 1), nd_fa = round(nd_fa, 2),
                   mean_sap = round(mean_sap, 1), nd_sap = round(nd_sap, 2),
                   london_pct = round(100 * mean_london, 1))])

cat("\n--- SALES BALANCE ---\n")
print(sales_bal[, .(ptype, stage, N,
                    med_price = round(med_price, 0),
                    mean_lp = round(mean_lp, 3), sd_lp = round(sd_lp, 3), nd_lp = round(nd_lp, 2))])
