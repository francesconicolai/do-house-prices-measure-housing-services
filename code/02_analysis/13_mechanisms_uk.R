# 17_mechanisms_uk.R
# High-performance R replication of all England & Wales mechanism tests for
# Section 6 ("Why Rent and Value Diverge") and Appendix C:
#   1. Same-dwelling attribute capitalization (Table 8: houses, flats, 35-LA INSPIRE
#      cadastral plots, Verisk UKBuildings site/garden/fireplace traits)
#   2. Physical condition & omitted micro-amenity battery (Table C1: listing + EPC
#      condition index & covariance share, 23.6M priced EPC works, 18.5M Verisk
#      building traits, INSPIRE plot control)
#   3. Landlord operating costs & corporate wealth (Table C2: DKVN national vs
#      within-sector deciles & net-of-cost IV; CCOD/OCOD corporate-landlord spells)
#   4. Expected appreciation, systematic risk, duration/leases & 6-yr persistence
#      (Table C3 & Figure 4 Panel A: 381,709 three-sale houses, exact graph-Laplacian
#      BMN national & postcode-area indices, OECD equity/consumption betas, 6-yr
#      price-rent gap persistence, HMLR Registered Leases & BHM lease extensions)
#   5. Household sorting & marginal price setting (Table C4 & Figure 4 Panel B:
#      Census 2021 MSOA occupational segmentation + long-lease flats; 723,414
#      repeat-sale purchases buyer-type pass-through; 2016 BTL Stamp Duty surcharge)

source("code/00_config.R")
source("code/lib/helpers.R")

t0_all <- proc.time()
cat("=== 17_mechanisms_uk.R: England & Wales Mechanism Suite ===\n")

pairs_path   <- file.path(PATHS$built, "q1_pairs_365_ext.parquet")
same_lr_path <- file.path(PATHS$built, "q1_same_lr.parquet")
base_path    <- file.path(PATHS$built, "base.parquet")
ppd_path     <- file.path(PATHS$link, "linkage", "ppd_address_transactions.parquet")
plot4_path   <- get_env_path(
  "HPM_PLOT4", NULL,
  if (file.exists(file.path(PATHS$built, "gb_houses_4la.parquet"))) {
    file.path(PATHS$built, "gb_houses_4la.parquet")
  } else {
    "D:/Housing Analysis/TWO_PROBES_20261103/land/data/gb_houses_4la.parquet"
  }
)
plotx_path   <- file.path(PATHS$built, "plot_inspire_extra.parquet")
verisk_path  <- file.path(PATHS$raw, "gb_digimap", "verisk_uprn.parquet")
leases_path  <- file.path(PATHS$built, "leases.parquet")

CTRL_C2 <- "log_fa + sap + i(bedrooms) + i(bathrooms) + i(receptions) + i(floor_g) + i(ageband) + i(built_form) + i(property_type)"

prep_c2_cols <- function(dt) {
  d <- copy(dt)
  med_sap <- collapse::fmedian(d$sap)
  d[is.na(sap), sap := med_sap]
  for (cc in intersect(c("floor_g", "ageband", "built_form", "property_type"), names(d))) {
    d[, (cc) := as.character(get(cc))]
    d[is.na(get(cc)) | get(cc) == "", (cc) := "na"]
  }
  d[, log_fa := log(fa)]
  if ("q" %in% names(d) && !("yq" %in% names(d))) d[, yq := as.character(q)]
  d
}

# ==============================================================================
# PART 1: Same-Dwelling Attribute Capitalization (Main-Text Table 8)
# ==============================================================================
cat("[1/5] Estimating same-dwelling attribute capitalization...\n")

con <- db_connect_fast()
ten_dt <- setDT(DBI::dbGetQuery(con, sprintf("
  SELECT try_cast(direct_uprn AS BIGINT) AS uprn,
         max(CASE WHEN tenure = 'F' THEN 1 ELSE 0 END) AS freehold
  FROM '%s'
  WHERE direct_uprn IS NOT NULL
  GROUP BY 1
", gsub("\\\\", "/", ppd_path))))

# 35-LA INSPIRE single-address cadastral plots (50 to 5,000 sqm)
p_old <- read_parquet_dt(plot4_path, col_select = c("uprn", "plot", "npts", "la"))[!is.na(uprn)]
p_new <- read_parquet_dt(plotx_path, col_select = c("uprn", "plot", "npts", "la"))[!is.na(uprn)]
p_old[, uprn := as.integer64(uprn)]
p_new[, uprn := as.integer64(uprn)]
plot_all <- unique(rbindlist(list(p_new, p_old)), by = "uprn")[npts == 1L & plot >= 50 & plot <= 5000]

s_same <- read_parquet_dt(same_lr_path)
s_same[, uprn := as.integer64(uprn)]
s_same <- merge(s_same, ten_dt, by = "uprn", all.x = TRUE)
s_same <- prep_c2_cols(s_same)
s_same[, `:=`(
  beds  = pmin(as.numeric(bedrooms), 6),
  baths = pmin(fifelse(is.na(bathrooms), 0, as.numeric(bathrooms)), 4),
  recs  = pmin(fifelse(is.na(receptions), 0, as.numeric(receptions)), 4),
  built_form = factor(built_form, levels = unique(c("Detached", "Semi-Detached", "End-Terrace", "Mid-Terrace", s_same$built_form)))
)]

attr_rows <- list()
record_attr <- function(m_lp, m_lr, m_y, sample_lbl, term_map) {
  for (nm in names(term_map)) {
    if (nm %in% names(coef(m_lp)) && nm %in% names(coef(m_lr))) {
      bp <- unname(coef(m_lp)[nm]); sep <- unname(se(m_lp)[nm])
      br <- unname(coef(m_lr)[nm]); ser <- unname(se(m_lr)[nm])
      by <- unname(coef(m_y)[nm]);  sey <- unname(se(m_y)[nm])
      attr_rows[[length(attr_rows) + 1L]] <<- data.table(
        sample     = sample_lbl,
        term_raw   = nm,
        attribute  = term_map[[nm]],
        beta_price = bp,
        se_price   = sep,
        beta_rent  = br,
        se_rent    = ser,
        beta_diff  = by,
        se_diff    = sey,
        rent_share = fifelse(abs(bp) > 1e-6, br / bp, NA_real_),
        N          = nobs(m_lp)
      )
    }
  }
}

tmap_main <- c(
  "log_fa"                    = "Log floor area (sqm)",
  "lplot"                     = "Log cadastral plot area (sqm, 35 LAs)",
  "built_form::Semi-Detached" = "Semi-detached (vs. detached)",
  "built_form::End-Terrace"   = "End-terrace (vs. detached)",
  "built_form::Mid-Terrace"   = "Mid-terrace (vs. detached)",
  "freehold"                  = "Freehold tenure (vs. leasehold)",
  "sap"                       = "EPC energy efficiency score (SAP, per pt)",
  "recs"                      = "Reception rooms (count, at fixed area)",
  "baths"                     = "Bathrooms (count, at fixed area)",
  "beds"                      = "Bedrooms (count, at fixed area)"
)

# 1a. Houses (same dwelling, q1_same_lr)
zh <- s_same[ptype == "house" & !is.na(freehold)]
fml_h_lp <- lp ~ log_fa + beds + baths + recs + sap + i(built_form, ref = "Detached") + i(property_type) + freehold | sector^yq
fml_h_lr <- lr ~ log_fa + beds + baths + recs + sap + i(built_form, ref = "Detached") + i(property_type) + freehold | sector^yq
fml_h_y  <- y  ~ log_fa + beds + baths + recs + sap + i(built_form, ref = "Detached") + i(property_type) + freehold | sector^yq
record_attr(
  feols(fml_h_lp, zh, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE),
  feols(fml_h_lr, zh, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE),
  feols(fml_h_y,  zh, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE),
  "house_same_dwelling", tmap_main
)

# 1b. Flats (same dwelling, q1_same_lr)
zf <- s_same[ptype == "flat"]
fml_f_lp <- lp ~ log_fa + beds + baths + recs + sap + i(built_form) + i(property_type) | sector^yq
fml_f_lr <- lr ~ log_fa + beds + baths + recs + sap + i(built_form) + i(property_type) | sector^yq
fml_f_y  <- y  ~ log_fa + beds + baths + recs + sap + i(built_form) + i(property_type) | sector^yq
record_attr(
  feols(fml_f_lp, zf, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE),
  feols(fml_f_lr, zf, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE),
  feols(fml_f_y,  zf, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE),
  "flat_same_dwelling", tmap_main
)

# 1c. Houses with 35-LA INSPIRE cadastral plot area (q1_pairs_365_ext)
p365_all <- read_parquet_dt(pairs_path)
p365_all[, uprn := as.integer64(uprn)]
hp_plot <- merge(p365_all[ptype == "house"], plot_all[, .(uprn, plot, la)], by = "uprn")
hp_plot <- prep_c2_cols(hp_plot)
hp_plot[, `:=`(
  lplot = log(plot),
  beds  = pmin(as.numeric(bedrooms), 6),
  baths = pmin(fifelse(is.na(bathrooms), 0, as.numeric(bathrooms)), 4),
  recs  = pmin(fifelse(is.na(receptions), 0, as.numeric(receptions)), 4)
)]
record_attr(
  feols(lp ~ log_fa + lplot + beds + baths + recs + sap + i(built_form, ref = "Detached") + i(property_type) | sector^yq,
        hp_plot, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE),
  feols(lr ~ log_fa + lplot + beds + baths + recs + sap + i(built_form, ref = "Detached") + i(property_type) | sector^yq,
        hp_plot, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE),
  feols(y  ~ log_fa + lplot + beds + baths + recs + sap + i(built_form, ref = "Detached") + i(property_type) | sector^yq,
        hp_plot, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE),
  "house_inspire_35la", tmap_main
)

# ==============================================================================
# PART 2: Physical Condition & Micro-Amenity Battery (Appendix Table C1)
# ==============================================================================
cat("[2/5] Running physical condition, EPC priced works, Verisk & INSPIRE battery...\n")
cond_rows <- list()
add_cond <- function(panel, spec, beta, se, N, extra_stat = NA_real_, extra_lbl = "") {
  cond_rows[[length(cond_rows) + 1L]] <<- data.table(
    panel = panel, spec = spec, beta = beta, se = se, N = as.integer(N),
    extra_stat = extra_stat, extra_lbl = extra_lbl
  )
}

# 2a. INSPIRE plot area control on 35-LA house pairs
hp_plot_iv <- hp_plot[!is.na(lprev_x) & !is.na(prev_x_year)]
m_pl0 <- feols(as.formula(paste0("lr ~ ", CTRL_C2, " + i(prev_x_year) | sector^yq | lp ~ lprev_x")),
               hp_plot_iv, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
m_pl1 <- feols(as.formula(paste0("lr ~ ", CTRL_C2, " + lplot + i(prev_x_year) | sector^yq | lp ~ lprev_x")),
               hp_plot_iv, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
add_cond("INSPIRE plot (35 LAs)", "Baseline controls (matched plot sample)",
         coef(m_pl0)[["fit_lp"]], se(m_pl0)[["fit_lp"]], nobs(m_pl0), uniqueN(hp_plot$la), "LAs")
add_cond("INSPIRE plot (35 LAs)", "+ Log cadastral plot area",
         coef(m_pl1)[["fit_lp"]], se(m_pl1)[["fit_lp"]], nobs(m_pl1), uniqueN(hp_plot$la), "LAs")

# 2b. Verisk UKBuildings 15 structural & site traits (via DuckDB join on UPRN)
p_uprns <- unique(p365_all[ptype == "house", .(uprn_chr = as.character(uprn))])
duckdb::duckdb_register(con, "P_verisk_u", p_uprns)
v_dt <- setDT(DBI::dbGetQuery(con, sprintf("
  SELECT CAST(v.uprn AS VARCHAR) AS uprn_chr,
         v.premise_year, v.premise_floor_count, v.height, v.extension_count,
         v.basement, v.listed_grade, v.open_fireplaces, v.roof_type,
         v.wall_construction_type, v.wall_type, v.glazing_type,
         v.site_area, v.site_non_built_area, v.distance_water
  FROM '%s' v
  JOIN P_verisk_u u ON CAST(v.uprn AS VARCHAR) = u.uprn_chr
", gsub("\\\\", "/", verisk_path))))
duckdb::duckdb_unregister(con, "P_verisk_u")

hv <- copy(prep_c2_cols(p365_all[ptype == "house"]))
hv[, uprn_chr := as.character(uprn)]
hv <- merge(hv, v_dt, by = "uprn_chr")
num_s <- function(x) suppressWarnings(as.numeric(x))
hv[, `:=`(
  v_year      = fifelse(is.na(num_s(premise_year)), -1L,
                        as.integer(cut(num_s(premise_year), c(0, 1900, 1919, 1945, 1965, 1980, 2000, 2030), labels = FALSE))),
  v_floors    = fifelse(is.na(num_s(premise_floor_count)), 0L, pmin(as.integer(num_s(premise_floor_count)), 4L)),
  v_lnheight  = fifelse(!is.na(num_s(height)) & num_s(height) > 2, log(num_s(height)), 0),
  v_ext       = fifelse(is.na(num_s(extension_count)), -1L, pmin(as.integer(num_s(extension_count)), 3L)),
  v_basement  = fifelse(is.na(basement) | basement == "", "na", as.character(basement)),
  v_listed    = as.integer(!is.na(listed_grade) & listed_grade != ""),
  v_fire      = as.integer(!is.na(num_s(open_fireplaces)) & num_s(open_fireplaces) > 0),
  v_roof      = fifelse(is.na(roof_type) | roof_type == "", "na", as.character(roof_type)),
  v_wall      = fifelse(!is.na(wall_construction_type) & wall_construction_type != "", as.character(wall_construction_type),
                        fifelse(!is.na(wall_type) & wall_type != "", as.character(wall_type), "na")),
  v_glaz      = fifelse(is.na(glazing_type) | glazing_type == "", "na", as.character(glazing_type)),
  v_lnsite    = fifelse(!is.na(num_s(site_area)) & num_s(site_area) > 10, log(num_s(site_area)), 0),
  v_lngarden  = fifelse(!is.na(num_s(site_non_built_area)), log1p(pmax(num_s(site_non_built_area), 0)), 0),
  v_lnwater   = fifelse(!is.na(num_s(distance_water)), log1p(pmax(num_s(distance_water), 0)), 0)
)]
hv[is.na(v_year), v_year := -1L]
hv[, `:=`(v_height_miss = as.integer(v_lnheight == 0), v_site_miss = as.integer(v_lnsite == 0))]
VC_STR <- "i(v_year) + i(v_floors) + v_lnheight + v_height_miss + i(v_ext) + i(v_basement) + v_listed + v_fire + i(v_roof) + i(v_wall) + i(v_glaz) + v_lnsite + v_site_miss + v_lngarden + v_lnwater"

hv_iv <- hv[!is.na(lprev_x) & !is.na(prev_x_year) & !is.na(lr) & !is.na(lp)]
m_v0 <- feols(as.formula(paste0("lr ~ ", CTRL_C2, " + i(prev_x_year) | sector^yq | lp ~ lprev_x")),
              hv_iv, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
m_v1 <- feols(as.formula(paste0("lr ~ ", CTRL_C2, " + ", VC_STR, " + i(prev_x_year) | sector^yq | lp ~ lprev_x")),
              hv_iv, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
add_cond("Verisk UKBuildings", "Baseline controls (Verisk-matched houses)",
         coef(m_v0)[["fit_lp"]], se(m_v0)[["fit_lp"]], nobs(m_v0))
add_cond("Verisk UKBuildings", "+ 15 Verisk structural, garden & water traits",
         coef(m_v1)[["fit_lp"]], se(m_v1)[["fit_lp"]], nobs(m_v1))

# Also record Verisk garden and fireplace capitalization for Table 8
hv_iv[, y_diff := lr - lp]
mv_lp <- feols(as.formula(paste0("lp ~ ", VC_STR, " + ", CTRL_C2, " | sector^yq")),
               hv_iv, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
mv_lr <- feols(as.formula(paste0("lr ~ ", VC_STR, " + ", CTRL_C2, " | sector^yq")),
               hv_iv, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
mv_y  <- feols(as.formula(paste0("y_diff ~ ", VC_STR, " + ", CTRL_C2, " | sector^yq")),
               hv_iv, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
record_attr(mv_lp, mv_lr, mv_y, "house_verisk", c(
  "v_lngarden" = "Log(1 + non-built garden area, Verisk)",
  "v_fire"     = "Open fireplace indicator (Verisk)"
))
rm(v_dt, hv, hv_iv); gc()

attr_dt <- rbindlist(attr_rows)
fwrite(attr_dt, file.path(PATHS$out, "uk_mech_attributes_R.csv"))

# 2c. Priced EPC recommended works (epc_cert_keys + epc_rec_costs)
ck_path <- gsub("\\\\", "/", file.path(PATHS$built, "epc_cert_keys.parquet"))
rc_path <- gsub("\\\\", "/", file.path(PATHS$built, "epc_rec_costs.parquet"))
p365_keys <- p365_all[, .(rid, uprn_chr = as.character(uprn), sd = as.Date(format(sd, "%Y-%m-%d")))]
duckdb::duckdb_register(con, "S_epc", p365_keys)
epc_m <- setDT(DBI::dbGetQuery(con, sprintf("
  WITH k AS (
    SELECT uprn, certificate_number, lodgement_date
    FROM '%s'
    WHERE uprn IS NOT NULL AND lodgement_date >= DATE '2012-01-01'
  ),
  j AS (
    SELECT S_epc.rid, k.certificate_number, k.lodgement_date,
           abs(date_diff('day', k.lodgement_date, S_epc.sd)) AS gap
    FROM S_epc JOIN k ON CAST(S_epc.uprn_chr AS BIGINT) = k.uprn
    WHERE abs(date_diff('day', k.lodgement_date, S_epc.sd)) <= 1096
  ),
  b1 AS (
    SELECT rid, certificate_number, gap
    FROM j
    QUALIFY row_number() OVER (PARTITION BY rid ORDER BY gap, lodgement_date) = 1
  )
  SELECT b1.rid,
         coalesce(r.cost_total, 0)    AS cost_total,
         coalesce(r.cost_ex_renew, 0) AS cost_ex_renew,
         coalesce(r.cost_fabric, 0)   AS cost_fabric,
         coalesce(r.cost_heating, 0)  AS cost_heating
  FROM b1 LEFT JOIN '%s' r USING (certificate_number)
", ck_path, rc_path)))
duckdb::duckdb_unregister(con, "S_epc")

s_epc <- merge(prep_c2_cols(p365_all), epc_m, by = "rid")
s_epc[, sec_med_p := collapse::fmedian(price), by = sector]
s_epc[, `:=`(ws = cost_ex_renew / sec_med_p, lc = log1p(cost_ex_renew))]
he_iv <- s_epc[ptype == "house" & !is.na(ws) & !is.na(lprev_x) & !is.na(prev_x_year)]
he_iv[, `:=`(
  wsd   = fast_ntile(ws, 10L),
  wst   = fast_ntile(ws, 3L),
  negws = -ws
)]

m_e0 <- feols(as.formula(paste0("lr ~ ", CTRL_C2, " + i(prev_x_year) | sector^yq | lp ~ lprev_x")),
              he_iv, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
m_e1 <- feols(as.formula(paste0("lr ~ ", CTRL_C2, " + lc + i(prev_x_year) | sector^yq | lp ~ lprev_x")),
              he_iv, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
m_e2 <- feols(as.formula(paste0("lr ~ ", CTRL_C2, " + i(wsd) + i(prev_x_year) | sector^yq | lp ~ lprev_x")),
              he_iv, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
m_et1 <- feols(as.formula(paste0("lr ~ ", CTRL_C2, " + i(prev_x_year) | sector^yq | lp ~ lprev_x")),
               he_iv[wst == 1L], cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
fp_e <- feols(as.formula(paste0("lp ~ lprev_x + ", CTRL_C2, " + i(prev_x_year) | sector^yq")),
              he_iv, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
fq_e <- feols(as.formula(paste0("negws ~ lprev_x + ", CTRL_C2, " + i(prev_x_year) | sector^yq")),
              he_iv, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
w_epc_share <- unname(coef(fq_e)[["lprev_x"]] / coef(fp_e)[["lprev_x"]])

add_cond("EPC priced works", "Baseline controls (EPC-cost-matched houses)",
         coef(m_e0)[["fit_lp"]], se(m_e0)[["fit_lp"]], nobs(m_e0), w_epc_share, "works_val_share")
add_cond("EPC priced works", "+ Log(1 + recommended works cost)",
         coef(m_e1)[["fit_lp"]], se(m_e1)[["fit_lp"]], nobs(m_e1))
add_cond("EPC priced works", "+ Deciles of works share of sector price",
         coef(m_e2)[["fit_lp"]], se(m_e2)[["fit_lp"]], nobs(m_e2))
add_cond("EPC priced works", "Fewest-works tercile (mean works 1.4% of price)",
         coef(m_et1)[["fit_lp"]], se(m_et1)[["fit_lp"]], nobs(m_et1),
         mean(he_iv[wst == 1L]$ws), "mean_ws")
rm(s_epc, he_iv, epc_m); gc()

# 2d. Sale & rental listing condition flags + EPC defect elements (06_condition.py)
lc_path <- gsub("\\\\", "/", file.path(PATHS$built, "listing_condition.parquet"))
ec_path <- gsub("\\\\", "/", file.path(PATHS$built, "epc_condition.parquet"))
bs_path <- gsub("\\\\", "/", base_path)

s_c0 <- copy(p365_all)
parts_rid <- tstrsplit(s_c0$rid, ":", fixed = TRUE)
s_c0[, `:=`(
  source_chunk = parts_rid[[1L]],
  source_record_number = as.integer64(parts_rid[[2L]]),
  d_date  = as.Date(format(d, "%Y-%m-%d")),
  sd_date = as.Date(format(sd, "%Y-%m-%d"))
)]
s_c0[, mid_date := d_date + as.integer(floor(as.numeric(sd_date - d_date) / 2))]

s0_reg <- s_c0[, .(rid, source_chunk, srn_chr = as.character(source_record_number),
                   uprn_chr = as.character(uprn), d_date, sd_date, mid_date)]
duckdb::duckdb_register(con, "s0_cond", s0_reg)

rl_c <- setDT(DBI::dbGetQuery(con, sprintf("
  SELECT s0_cond.rid, l.text_len AS r_len, l.need_core::INT AS r_need,
         l.refurb::INT AS r_ref, l.immac::INT AS r_imm, l.wellpres::INT AS r_well
  FROM s0_cond JOIN '%s' l
    ON l.source_chunk = s0_cond.source_chunk
   AND l.source_record_number = CAST(s0_cond.srn_chr AS BIGINT)
", lc_path)))

sl_c <- setDT(DBI::dbGetQuery(con, sprintf("
  SELECT s0_cond.rid, l.text_len AS s_len, l.need_core::INT AS s_need,
         l.need_broad::INT AS s_needb, l.refurb::INT AS s_ref, l.immac::INT AS s_imm,
         l.wellpres::INT AS s_well, l.estate::INT AS s_est, l.auction::INT AS s_auc
  FROM s0_cond
  JOIN (
    SELECT uprn, CAST(d AS DATE) AS bd, source_chunk, source_record_number
    FROM '%s' WHERE market = 'sale' AND uprn IS NOT NULL
  ) b ON b.uprn = CAST(s0_cond.uprn_chr AS BIGINT)
     AND b.bd BETWEEN s0_cond.sd_date - INTERVAL 540 DAY AND s0_cond.sd_date + INTERVAL 30 DAY
  JOIN '%s' l ON l.source_chunk = b.source_chunk AND l.source_record_number = b.source_record_number
  QUALIFY row_number() OVER (PARTITION BY s0_cond.rid ORDER BY b.bd DESC, b.source_chunk, b.source_record_number) = 1
", bs_path, lc_path)))

ep_c <- setDT(DBI::dbGetQuery(con, sprintf("
  SELECT s0_cond.rid, e.sap_pot - e.sap AS sap_gap,
         greatest(least(1.0 - e.cost_pot / nullif(e.cost_cur, 0), 1.0), 0.0) AS save,
         e.n_poor, e.poor_windows, e.poor_heating, e.lel, e.fireplaces,
         abs(datediff('day', e.cd, s0_cond.mid_date)) AS e_gap
  FROM s0_cond JOIN '%s' e
    ON e.uprn = CAST(s0_cond.uprn_chr AS BIGINT)
   AND abs(datediff('day', e.cd, s0_cond.mid_date)) <= 1095
  QUALIFY row_number() OVER (PARTITION BY s0_cond.rid ORDER BY abs(datediff('day', e.cd, s0_cond.mid_date)), e.cd DESC) = 1
", ec_path)))
duckdb::duckdb_unregister(con, "s0_cond")

s_c0 <- merge(merge(merge(prep_c2_cols(s_c0), rl_c, by = "rid", all.x = TRUE),
                    sl_c, by = "rid", all.x = TRUE),
              ep_c, by = "rid", all.x = TRUE)
s_c0[, has_e := !is.na(e_gap)]
s_c0[, `:=`(
  s_needx = as.numeric(!is.na(s_needb) & s_needb == 1L & (is.na(s_need) | s_need == 0L)),
  e_miss  = as.numeric(!has_e),
  fire    = as.numeric(!is.na(fireplaces) & fireplaces > 0)
)]
med_lel  <- median(s_c0$lel, na.rm = TRUE)
med_save <- median(s_c0$save, na.rm = TRUE)
s_c0[, sap_gap_c := pmax(sap_gap, 0)]
med_sgap <- median(s_c0$sap_gap_c, na.rm = TRUE)
s_c0[, `:=`(
  lel     = fifelse(has_e, fifelse(is.na(lel), med_lel, as.numeric(lel)) / 100, 0),
  save    = fifelse(has_e, fifelse(is.na(save), med_save, as.numeric(save)), 0),
  sap_gap = fifelse(has_e, fifelse(is.na(sap_gap_c), med_sgap, as.numeric(sap_gap_c)), 0)
)]
for (kk in c("n_poor", "poor_windows", "poor_heating", "s_need", "s_ref", "s_imm", "s_well",
             "s_est", "s_auc", "r_need", "r_ref", "r_imm", "r_well")) {
  s_c0[is.na(get(kk)), (kk) := 0]
  s_c0[, (kk) := as.numeric(get(kk))]
}
COND_VARS <- c("s_need", "s_needx", "s_ref", "s_imm", "s_well", "s_est", "s_auc",
               "r_need", "r_ref", "r_imm", "r_well",
               "sap_gap", "save", "n_poor", "poor_windows", "poor_heating", "fire", "lel", "e_miss")
COND_RHS  <- paste(COND_VARS, collapse = " + ")

hc <- s_c0[ptype == "house" & !is.na(s_len) & s_len >= 50 & !is.na(r_len) & r_len >= 50]
mc_lp <- feols(as.formula(paste0("lp ~ ", CTRL_C2, " + ", COND_RHS, " | sector^yq")),
               hc, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
c_vec <- coef(mc_lp)[COND_VARS]; c_vec[is.na(c_vec)] <- 0
hc[, cidx := as.numeric(as.matrix(hc[, COND_VARS, with = FALSE]) %*% c_vec)]
mc_lr <- feols(as.formula(paste0("lr ~ ", CTRL_C2, " + cidx | sector^yq")),
               hc, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)

hc_iv <- hc[!is.na(lprev_x) & !is.na(prev_x_year)]
hc_iv[, cell_cq := .GRP, by = .(sector, yq)]
hc_iv[, n_cq := .N, by = cell_cq]
hc_iv_ns <- hc_iv[n_cq > 1L]

fwl_c <- feols(as.formula(paste0("c(lp, cidx, lprev_x) ~ ", CTRL_C2, " + i(prev_x_year) | cell_cq")),
               hc_iv_ns, notes = FALSE, warn = FALSE)
rc_mat <- resid(fwl_c)
w_cond_prev <- sum(rc_mat[, 2L] * rc_mat[, 3L]) / sum(rc_mat[, 1L] * rc_mat[, 3L])

mc_iv0 <- feols(as.formula(paste0("lr ~ ", CTRL_C2, " + i(prev_x_year) | sector^yq | lp ~ lprev_x")),
                hc_iv, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
mc_iv1 <- feols(as.formula(paste0("lr ~ ", CTRL_C2, " + ", COND_RHS, " + i(prev_x_year) | sector^yq | lp ~ lprev_x")),
                hc_iv, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)

add_cond("Condition text & EPC defects", "Baseline controls (dual-text house sample)",
         coef(mc_iv0)[["fit_lp"]], se(mc_iv0)[["fit_lp"]], nobs(mc_iv0), w_cond_prev, "cond_val_share")
add_cond("Condition text & EPC defects", "+ 19 sale/rent condition flags & EPC defects",
         coef(mc_iv1)[["fit_lp"]], se(mc_iv1)[["fit_lp"]], nobs(mc_iv1),
         coef(mc_lr)[["cidx"]], "rent_share_b_c")

rm(s_c0, hc, hc_iv, hc_iv_ns, rl_c, sl_c, ep_c); gc()
cond_dt <- rbindlist(cond_rows)
fwrite(cond_dt, file.path(PATHS$out, "uk_mech_condition_R.csv"))

# ==============================================================================
# PART 3: Landlord Operating Costs (DKVN) & Corporate Landlords (Table C2)
# ==============================================================================
cat("[3/5] Running DKVN cost reconciliation & corporate landlord checks...\n")
s_dk <- prep_c2_cols(p365_all)
s_dk[, `:=`(
  district = sub(" .*$", "", sector),
  Y        = annual_rent / price
)]
y_q <- quantile(s_dk$Y, probs = c(0.01, 0.99), na.rm = TRUE)
s_dk <- s_dk[Y >= y_q[1L] & Y <= y_q[2L]]
s_dk[, `:=`(
  R0 = collapse::fmedian(annual_rent),
  P0 = collapse::fmedian(price)
), by = ptype]
s_dk[, `:=`(
  C_A     = 0.20 * R0 * (price / P0)^0.42 + 0.07 * annual_rent,
  C_B     = 0.20 * R0 + 0.07 * annual_rent
)]
s_dk[, `:=`(
  Ynet_A  = (annual_rent - C_A) / price,
  Ynet_B  = (annual_rent - C_B) / price,
  lrnet_A = log(pmax(annual_rent - C_A, 1)),
  lrnet_B = log(pmax(annual_rent - C_B, 1))
)]

cost_rows <- list()
for (pt in c("house", "flat")) {
  d_pt <- na.omit(s_dk[ptype == pt],
                  cols = c("lr", "log_fa", "bedrooms", "bathrooms", "receptions",
                           "floor_g", "ageband", "sap", "built_form", "property_type", "district", "yq"))
  m_pred <- feols(as.formula(paste0("lr ~ ", CTRL_C2, " | district^yq")),
                  d_pt, fixef.rm = "none", notes = FALSE, warn = FALSE)
  d_pt[, pred := lr - resid(m_pred)]
  m_pres <- feols(pred ~ 1 | sector^yq, d_pt, fixef.rm = "none", notes = FALSE, warn = FALSE)
  d_pt[, pred_res := resid(m_pres)]

  for (st in list(c("National predicted-rent deciles", "pred"),
                  c("Within-sector-quarter predicted-rent deciles", "pred_res"))) {
    d_pt[, dec := fast_ntile(get(st[2L]), 10L)]
    g_dec <- d_pt[, .(gross = mean(Y), net_A = mean(Ynet_A), net_B = mean(Ynet_B)), by = dec][order(dec)]
    gap_g <- g_dec$gross[1L] - g_dec$gross[10L]
    gap_a <- g_dec$net_A[1L] - g_dec$net_A[10L]
    gap_b <- g_dec$net_B[1L] - g_dec$net_B[10L]
    cost_rows[[length(cost_rows) + 1L]] <- data.table(
      ptype = pt, panel = "DKVN yield gap", spec = paste0(st[1L], " (Costs A, scale 0.42)"),
      stat1 = 100 * gap_g, stat2 = 100 * gap_a, stat3 = 1 - gap_a / gap_g, N = nrow(d_pt)
    )
    cost_rows[[length(cost_rows) + 1L]] <- data.table(
      ptype = pt, panel = "DKVN yield gap", spec = paste0(st[1L], " (Costs B, fixed)"),
      stat1 = 100 * gap_g, stat2 = 100 * gap_b, stat3 = 1 - gap_b / gap_g, N = nrow(d_pt)
    )
  }

  d_iv <- d_pt[!is.na(lprev_x) & !is.na(prev_x_year)]
  for (yl in list(c("IV: Log gross rent", "lr"),
                  c("IV: Log net rent (Costs A, scale 0.42)", "lrnet_A"),
                  c("IV: Log net rent (Costs B, fixed)", "lrnet_B"))) {
    m_net <- feols(as.formula(paste0(yl[2L], " ~ ", CTRL_C2, " + i(prev_x_year) | sector^yq | lp ~ lprev_x")),
                   d_iv, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
    cost_rows[[length(cost_rows) + 1L]] <- data.table(
      ptype = pt, panel = "DKVN net-rent IV", spec = yl[1L],
      stat1 = coef(m_net)[["fit_lp"]], stat2 = se(m_net)[["fit_lp"]], stat3 = NA_real_, N = nobs(m_net)
    )
  }
}

# Attach multi-vintage CCOD/OCOD corporate-landlord rematch summary (136 HMLR files)
mok_path <- resolve_upstream("results/Z_newdata_company_moktan.csv")
if (file.exists(mok_path)) {
  mok <- fread(mok_path)[instrument == "previous sale" & sample %in% c("house", "flat")]
  keep_mok <- mok[
    (grepl("^A1 sorting: private company", test)) |
    (grepl("^A2 pooled interacted 2SLS", test)) |
    (grepl("^A3 rent level: company-let", test))
  ]
  for (i in seq_len(nrow(keep_mok))) {
    r <- keep_mok[i]
    lbl <- paste0(r$test, fifelse(!is.na(r$lets) & r$lets != "" & r$lets != "all", " (standard lets)", ""))
    cost_rows[[length(cost_rows) + 1L]] <- data.table(
      ptype = r$sample, panel = "Corporate landlords (CCOD/OCOD)", spec = lbl,
      stat1 = r$beta, stat2 = r$se, stat3 = r$n_firm, N = r$N
    )
  }
}
cost_dt <- rbindlist(cost_rows)
fwrite(cost_dt, file.path(PATHS$out, "uk_mech_costs_R.csv"))
rm(s_dk); gc()

# ==============================================================================
# PART 4: Expected Appreciation, Risk, Duration/Leases & 6-Year Persistence
#         (Appendix Table C3 & Figure 4 Panel A)
# ==============================================================================
cat("[4/5] Running three-sale appreciation & risk, 6-yr persistence, and HMLR lease tests...\n")
uc_rows <- list()
add_uc <- function(panel, ptype, spec, est, se, N, extra = NA_real_) {
  uc_rows[[length(uc_rows) + 1L]] <<- data.table(
    panel = panel, ptype = ptype, spec = spec, est = est, se = se, N = as.integer(N), extra = extra
  )
}

# 4a. Exact fast Graph-Laplacian BMN repeat-sales indices + Three-sale sample (cached)
ts_cache <- file.path(PATHS$out, "uk_three_sale_cache.parquet")
bmn_nat_cache  <- file.path(PATHS$out, "uk_bmn_nat_cache.parquet")
bmn_area_cache <- file.path(PATHS$out, "uk_bmn_area_cache.parquet")

solve_bmn_from_agg <- function(agg_dt, all_periods) {
  i0 <- match(agg_dt$p0, all_periods)
  i1 <- match(agg_dt$p1, all_periods)
  ok <- !is.na(i0) & !is.na(i1) & (i0 != i1)
  i0 <- i0[ok]; i1 <- i1[ok]; cnt <- agg_dt$cnt[ok]; sy <- agg_dt$sy[ok]
  M  <- length(all_periods)

  XtX <- matrix(0.0, nrow = M, ncol = M)
  Xty <- numeric(M)
  for (r in seq_along(i0)) {
    a <- i0[r]; b <- i1[r]; cc <- cnt[r]; s_ <- sy[r]
    XtX[a, a] <- XtX[a, a] + cc
    XtX[b, b] <- XtX[b, b] + cc
    XtX[a, b] <- XtX[a, b] - cc
    XtX[b, a] <- XtX[b, a] - cc
    Xty[b]    <- Xty[b] + s_
    Xty[a]    <- Xty[a] - s_
  }
  active <- which(diag(XtX) > 0)
  active_sub <- setdiff(active, 1L)
  b_full <- rep(NA_real_, M)
  b_full[1L] <- 0.0
  b_full[active_sub] <- qr.solve(XtX[active_sub, active_sub, drop = FALSE], Xty[active_sub])
  data.table(period = all_periods, idx = b_full)
}

fmt_ym_fast <- function(d) sprintf("%04d-%02d", data.table::year(d), data.table::month(d))
fmt_yq_fast <- function(d) sprintf("%04dQ%d",   data.table::year(d), data.table::quarter(d))
fmt_yr_fast <- function(d) as.character(data.table::year(d))

if (all(file.exists(c(ts_cache, bmn_nat_cache, bmn_area_cache)))) {
  X3       <- read_parquet_dt(ts_cache)
  idx_nat  <- read_parquet_dt(bmn_nat_cache)
  idx_area <- read_parquet_dt(bmn_area_cache)
} else {
  ppd_sql <- gsub("\\\\", "/", ppd_path)
  bs_sql  <- gsub("\\\\", "/", base_path)
  ts_sql  <- gsub("\\\\", "/", ts_cache)
  DBI::dbExecute(con, "SET memory_limit = '26GB'")

  cat("  Building BMN national & area repeat-sale indices in DuckDB...\n")
  DBI::dbExecute(con, sprintf("
    CREATE OR REPLACE TEMP TABLE PR_bmn AS
    WITH a AS (
      SELECT address_key, CAST(d AS DATE) AS d, tid, ln(price) AS lp, newbuild,
             regexp_extract(postcode, '^[A-Z]+') AS area
      FROM '%s' WHERE cat = 'A' AND price >= 10000
    ),
    b AS (
      SELECT area, d, lp,
             lag(d) OVER w AS d_prev,
             lag(lp) OVER w AS lp_prev,
             lag(newbuild) OVER w AS nb_prev
      FROM a WINDOW w AS (PARTITION BY address_key ORDER BY d, tid)
    )
    SELECT area, d_prev, d, lp - lp_prev AS dl,
           (lp - lp_prev) / ((d - d_prev) / 365.25) AS g_ann
    FROM b
    WHERE d_prev IS NOT NULL AND (d - d_prev) > 180 AND coalesce(nb_prev, 'N') != 'Y'
  ", ppd_sql))

  q_bounds <- DBI::dbGetQuery(con, "SELECT quantile_cont(g_ann, 0.005) AS qlo, quantile_cont(g_ann, 0.995) AS qhi, min(d_prev) AS mind, max(d) AS maxd FROM PR_bmn")
  min_d <- as.Date(q_bounds$mind[1L]); max_d <- as.Date(q_bounds$maxd[1L])

  agg_nat <- setDT(DBI::dbGetQuery(con, sprintf("
    SELECT strftime(d_prev, '%%Y-%%m') AS p0,
           strftime(d, '%%Y-%%m') AS p1,
           count(*) AS cnt,
           sum(dl) AS sy
    FROM PR_bmn
    WHERE g_ann BETWEEN %.12f AND %.12f
    GROUP BY 1, 2
  ", q_bounds$qlo[1L], q_bounds$qhi[1L])))

  agg_area <- setDT(DBI::dbGetQuery(con, sprintf("
    WITH f AS (
      SELECT area,
             CAST(year(d_prev) AS VARCHAR) || 'Q' || CAST(quarter(d_prev) AS VARCHAR) AS p0,
             CAST(year(d) AS VARCHAR) || 'Q' || CAST(quarter(d) AS VARCHAR) AS p1,
             dl
      FROM PR_bmn
      WHERE g_ann BETWEEN %.12f AND %.12f AND area IS NOT NULL AND area <> ''
    ),
    big AS (
      SELECT area FROM f GROUP BY 1 HAVING count(*) > 20000
    )
    SELECT f.area, f.p0, f.p1, count(*) AS cnt, sum(f.dl) AS sy
    FROM f JOIN big USING (area)
    GROUP BY 1, 2, 3
  ", q_bounds$qlo[1L], q_bounds$qhi[1L])))
  DBI::dbExecute(con, "DROP TABLE IF EXISTS PR_bmn")

  all_m <- unique(fmt_ym_fast(seq(as.Date(format(min_d, "%Y-%m-01")), as.Date(format(max_d, "%Y-%m-01")), by = "month")))
  idx_nat <- solve_bmn_from_agg(agg_nat, all_m)

  q_seq_dates <- seq(as.Date(format(min_d, "%Y-01-01")), as.Date(format(max_d, "%Y-12-01")), by = "quarter")
  all_q <- unique(fmt_yq_fast(q_seq_dates))
  idx_area_list <- lapply(unique(agg_area$area), function(aa) {
    sub_a <- agg_area[area == aa]
    q_used <- all_q[all_q >= min(sub_a$p0, sub_a$p1) & all_q <= max(sub_a$p0, sub_a$p1)]
    out_a <- solve_bmn_from_agg(sub_a, q_used)
    out_a[, area := aa]
    out_a
  })
  idx_area <- rbindlist(idx_area_list)

  cat("  Building three-sale sample cache in DuckDB...\n")
  DBI::dbExecute(con, sprintf("
    CREATE OR REPLACE TEMP TABLE S1_ts AS
    SELECT uprn, ptype, property_type, bedrooms, bathrooms, receptions, fa,
           CASE WHEN floor_level IN ('Ground','0','00','ground floor') THEN 'g'
                WHEN floor_level IN ('Basement','-1') THEN 'b'
                WHEN floor_level IS NULL OR floor_level IN ('NODATA!','') THEN NULL
                ELSE 'u' END AS floor_g,
           ageband, sap, built_form, sector, regexp_extract(pc, '^[A-Z]+') AS area,
           CAST(tx_date AS DATE) AS d1, tx_price AS p1
    FROM '%s'
    WHERE market = 'sale' AND tx_price BETWEEN 20000 AND 10000000 AND fa BETWEEN 15 AND 1000
      AND uprn IS NOT NULL AND ptype IN ('flat','house') AND tx_date IS NOT NULL
    QUALIFY row_number() OVER (PARTITION BY uprn, tx_date ORDER BY d, source_chunk, source_record_number) = 1
  ", bs_sql))
  DBI::dbExecute(con, "CREATE OR REPLACE TEMP TABLE U_ts AS SELECT DISTINCT uprn FROM S1_ts")
  DBI::dbExecute(con, sprintf("
    CREATE OR REPLACE TEMP TABLE K_ts AS
    SELECT DISTINCT try_cast(direct_uprn AS BIGINT) AS uprn, address_key
    FROM '%s'
    WHERE cat = 'A' AND price >= 10000 AND direct_uprn IS NOT NULL AND address_key IS NOT NULL
      AND try_cast(direct_uprn AS BIGINT) IN (SELECT uprn FROM U_ts)
  ", ppd_sql))
  DBI::dbExecute(con, sprintf("
    CREATE OR REPLACE TEMP TABLE P0_ts AS
    SELECT s.uprn, s.d1, arg_max(a.price, struct_pack(d := CAST(a.d AS DATE), t := a.tid)) AS p0,
           max(CAST(a.d AS DATE)) AS d0, arg_max(a.newbuild, struct_pack(d := CAST(a.d AS DATE), t := a.tid)) AS nb0
    FROM S1_ts s
    JOIN '%s' a ON try_cast(a.direct_uprn AS BIGINT) = s.uprn
    WHERE a.cat = 'A' AND a.price >= 10000 AND CAST(a.d AS DATE) < s.d1 - INTERVAL 365 DAY
    GROUP BY s.uprn, s.d1
  ", ppd_sql))
  DBI::dbExecute(con, sprintf("
    CREATE OR REPLACE TEMP TABLE AK_ts AS
    SELECT address_key, CAST(d AS DATE) AS d, tid, price
    FROM '%s'
    WHERE cat = 'A' AND price >= 10000 AND address_key IN (SELECT DISTINCT address_key FROM K_ts)
  ", ppd_sql))
  DBI::dbExecute(con, "
    CREATE OR REPLACE TEMP TABLE N2_ts AS
    SELECT s.uprn, s.d1, arg_min(a.price, struct_pack(d := a.d, t := a.tid)) AS p2, min(a.d) AS d2
    FROM S1_ts s JOIN K_ts k ON k.uprn = s.uprn JOIN AK_ts a ON a.address_key = k.address_key
    WHERE a.d > s.d1 + INTERVAL 365 DAY
    GROUP BY s.uprn, s.d1
  ")
  DBI::dbExecute(con, sprintf("
    COPY (
      SELECT s.*, p.p0, p.d0, p.nb0, n.p2, n.d2
      FROM S1_ts s
      LEFT JOIN P0_ts p USING (uprn, d1)
      LEFT JOIN N2_ts n USING (uprn, d1)
      ORDER BY s.uprn, s.d1
    ) TO '%s' (FORMAT PARQUET)
  ", ts_sql))
  DBI::dbExecute(con, "DROP TABLE IF EXISTS S1_ts; DROP TABLE IF EXISTS U_ts; DROP TABLE IF EXISTS K_ts; DROP TABLE IF EXISTS P0_ts; DROP TABLE IF EXISTS AK_ts; DROP TABLE IF EXISTS N2_ts;")

  X3 <- read_parquet_dt(ts_cache)
  arrow::write_parquet(idx_nat, bmn_nat_cache)
  arrow::write_parquet(idx_area, bmn_area_cache)
}

X3 <- prep_c2_cols(X3)
X3[, `:=`(
  d1  = as.Date(d1),
  d0  = as.Date(d0),
  d2  = as.Date(d2),
  lp1 = log(p1),
  lp0 = log(p0)
)]
X3[, `:=`(
  yq1 = fmt_yq_fast(d1),
  y1  = fmt_yr_fast(d1)
)]

# OECD UK All-Share equity & real private consumption
ec_dir <- file.path(PATHS$raw, "uk_extra", "raw", "equity_consumption_20261109")
eq_dt <- fread(file.path(ec_dir, "SPASTT01GBM661N.csv"))
eq_dt[, `:=`(per = fmt_ym_fast(as.Date(observation_date)), leq = log(as.numeric(SPASTT01GBM661N)))]
cn_dt <- fread(file.path(ec_dir, "GBRPFCEQDSNAQ.csv"))
cn_dt[, `:=`(
  per = fmt_yq_fast(as.Date(observation_date)),
  lcn = log(as.numeric(GBRPFCEQDSNAQ))
)]

GAP_HOUSE <- (1 - 0.4080358) * 0.0538
cbeta_house <- NA_real_

for (pt in c("house", "flat")) {
  Z <- copy(X3[ptype == pt])
  Z[, row_id := .I]
  m_z1 <- feols(as.formula(paste0("lp1 ~ ", CTRL_C2, " | sector^yq1")),
                Z, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
  obs_z1 <- if (length(m_z1$obs_selection) == 0L) seq_len(nrow(Z)) else m_z1$obs_selection[[1L]]
  Z[obs_z1, z1 := resid(m_z1)]

  Z0 <- Z[!is.na(p0) & (is.na(nb0) | nb0 != "Y")]
  Z0[, y0 := fmt_yr_fast(d0)]
  m_z0 <- feols(as.formula(paste0("lp0 ~ ", CTRL_C2, " | sector^y0")),
                Z0, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
  obs_z0 <- if (length(m_z0$obs_selection) == 0L) seq_len(nrow(Z0)) else m_z0$obs_selection[[1L]]
  Z0[obs_z0, z0 := resid(m_z0)]
  Z[Z0[, .(row_id, z0)], z0 := i.z0, on = "row_id"]

  W <- Z[!is.na(z0) & !is.na(z1) & !is.na(p2)]
  W[, `:=`(
    T_hold = as.numeric(d2 - d1) / 365.25,
    dl     = log(p2 / p1)
  )]
  W[, g := dl / T_hold]
  gq_w <- quantile(W$g, probs = c(0.005, 0.995), na.rm = TRUE)
  W <- W[g >= gq_w[1L] & g <= gq_w[2L]]
  W[, `:=`(
    y2  = fmt_yr_fast(d2),
    m1  = fmt_ym_fast(d1),
    m2  = fmt_ym_fast(d2),
    q1  = yq1,
    q2  = fmt_yq_fast(d2),
    dec = fast_ntile(z0, 10L)
  )]

  # Appreciation kill test (IV: g on z1 instrumented by z0)
  m_kill <- feols(as.formula(paste0("g ~ ", CTRL_C2, " | sector + y1^y2 | z1 ~ z0")),
                  W, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
  add_uc("Appreciation kill test", pt, "Annualized repeat-sale growth on instrumented log price",
         coef(m_kill)[["fit_z1"]], se(m_kill)[["fit_z1"]], nobs(m_kill), mean(W$T_hold))

  # Save 20-bin Figure 4 Panel A data for houses
  if (pt == "house") {
    fwl_g <- feols(as.formula(paste0("c(g, z1, z0) ~ ", CTRL_C2, " | sector + y1^y2")),
                   W, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
    rg <- resid(fwl_g)
    ok_rg  <- complete.cases(rg)
    g_res  <- rg[ok_rg, 1L]; z1_res <- rg[ok_rg, 2L]; z0_res <- rg[ok_rg, 3L]
    fs_g   <- sum(z1_res * z0_res) / sum(z0_res^2)
    p_hat  <- fs_g * z0_res
    b20    <- fast_ntile(p_hat, 20L)
    fig4a_bins <- data.table(p_hat = p_hat, g_res = g_res, bin = b20)[
      , .(x = mean(p_hat), y = mean(g_res), se_y = sd(g_res) / sqrt(.N), n = .N), by = bin
    ][order(bin)]
    fig4a_bins[, `:=`(
      beta_iv    = coef(m_kill)[["fit_z1"]],
      se_iv      = se(m_kill)[["fit_z1"]],
      needed_gap = GAP_HOUSE,
      N_total    = nobs(m_kill),
      mean_T     = mean(W$T_hold)
    )]
    fwrite(fig4a_bins, file.path(PATHS$out, "figure4_panelA_growth_bins_R.csv"))
  }

  # Attach national, postcode-area, equity, and consumption window changes
  W[idx_nat, i_nat1 := i.idx, on = .(m1 = period)]
  W[idx_nat, i_nat2 := i.idx, on = .(m2 = period)]
  W[, dm_national := i_nat2 - i_nat1]

  W[idx_area, i_ar1 := i.idx, on = .(area = area, q1 = period)]
  W[idx_area, i_ar2 := i.idx, on = .(area = area, q2 = period)]
  W[, dm_area := i_ar2 - i_ar1]

  W[eq_dt, eq1 := i.leq, on = .(m1 = per)]
  W[eq_dt, eq2 := i.leq, on = .(m2 = per)]
  W[, dE := eq2 - eq1]

  W[cn_dt, cn1 := i.lcn, on = .(q1 = per)]
  W[cn_dt, cn2 := i.lcn, on = .(q2 = per)]
  W[, dC := cn2 - cn1]

  for (lvl in c("national", "area")) {
    col_dm <- paste0("dm_", lvl)
    for (sub_i in list(list("all", W[!is.na(get(col_dm))]),
                       list("ex_top_decile", W[!is.na(get(col_dm)) & dec < 10L]))) {
      V <- copy(sub_i[[2L]])
      V[, dm := get(col_dm)]
      V[, `:=`(z0T = z0 * T_hold, z0dm = z0 * dm)]
      m_rk <- feols(as.formula(paste0("dl ~ T_hold + dm + z0 + z0T + z0dm + ", CTRL_C2, " | sector + y1")),
                    V, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
      m_lm <- feols(as.formula(paste0("z1 ~ z0 + T_hold + dm + z0T + z0dm + ", CTRL_C2, " | sector + y1")),
                    V, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
      lam <- coef(m_lm)[["z0"]]
      add_uc("Housing index beta", pt, paste0(lvl, " housing beta gradient (", sub_i[[1L]], ")"),
             coef(m_rk)[["z0dm"]] / lam, se(m_rk)[["z0dm"]] / lam, nobs(m_rk), coef(m_rk)[["dm"]])
    }
  }

  # Aggregate equity & consumption risk
  m_lam_agg <- feols(as.formula(paste0("z1 ~ z0 + ", CTRL_C2, " | sector + y1")),
                     W, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
  lam_agg <- coef(m_lam_agg)[["z0"]]
  if (pt == "house") {
    qc <- W[!is.na(dE) & !is.na(dC)]
    cbeta_house <- cov(qc$dC, qc$dE) / var(qc$dC)
  }
  for (fc in list(c("dE", "UK equity index"), c("dC", "UK real consumption"))) {
    V_ag <- W[!is.na(get(fc[1L])) & !is.na(dm_area)]
    V_ag[, `:=`(xf = get(fc[1L]), zT = z0 * T_hold, zx = z0 * get(fc[1L]), zm = z0 * dm_area)]
    m_a1 <- feols(as.formula(paste0("dl ~ T_hold + xf + z0 + zT + zx + ", CTRL_C2, " | sector + y1")),
                  V_ag, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
    m_a2 <- feols(as.formula(paste0("dl ~ T_hold + xf + dm_area + z0 + zT + zx + zm + ", CTRL_C2, " | sector + y1")),
                  V_ag, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
    db1 <- coef(m_a1)[["zx"]] / lam_agg
    db2 <- coef(m_a2)[["zx"]] / lam_agg
    sh1 <- if (pt == "house") -(if (fc[1L] == "dE") db1 else db1 / cbeta_house) * 0.05 / GAP_HOUSE else NA_real_
    sh2 <- if (pt == "house") -(if (fc[1L] == "dE") db2 else db2 / cbeta_house) * 0.05 / GAP_HOUSE else NA_real_
    add_uc("Aggregate risk", pt, paste0(fc[2L], " beta gradient (alone)"),
           db1, se(m_a1)[["zx"]] / lam_agg, nobs(m_a1), sh1)
    add_uc("Aggregate risk", pt, paste0(fc[2L], " beta gradient (+ area housing)"),
           db2, se(m_a2)[["zx"]] / lam_agg, nobs(m_a2), sh2)
  }
}
rm(X3); gc()

# 4b. Six-year price-rent gap persistence decomposition (RG_sample_365.parquet)
rg_path <- file.path(PATHS$proj, "intl", "tests", "rent_growth", "RG_sample_365.parquet")
if (file.exists(rg_path)) {
  rg_dt <- read_parquet_dt(rg_path)
  rg_dt[, `:=`(
    yyR  = paste0(format(as.Date(d), "%Y"), "_", format(as.Date(d1), "%Y")),
    yyP  = paste0(format(as.Date(sd), "%Y"), "_", format(as.Date(d_next_x), "%Y")),
    dR   = gR * `T`,
    dP   = gP * TP,
    gap0 = zp - zr
  )]
  zh_rg <- rg_dt[ptype == "house" & !is.na(zp) & !is.na(zprev)]
  m_g0 <- feols(gap0 ~ 1 | zp ~ zprev, zh_rg, cluster = ~sector, notes = FALSE, warn = FALSE)
  m_dR <- feols(dR ~ 1 | sector + yyR | zp ~ zprev, zh_rg[!is.na(dR)],
                cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
  m_dP <- feols(dP ~ 1 | sector + yyP | zp ~ zprev, zh_rg[!is.na(dP)],
                cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
  b_g0 <- coef(m_g0)[["fit_zp"]]; b_dR <- coef(m_dR)[["fit_zp"]]; b_dP <- coef(m_dP)[["fit_zp"]]
  b_lat_imp <- b_g0 + b_dP - b_dR
  add_uc("6-yr gap persistence", "house", "Initial price-rent gap (1 - beta)",
         b_g0, se(m_g0)[["fit_zp"]], nobs(m_g0), 1.0)
  add_uc("6-yr gap persistence", "house", "Subsequent cumulative rent change (mean 2.4 yrs)",
         b_dR, se(m_dR)[["fit_zp"]], nobs(m_dR), mean(zh_rg[!is.na(dR)]$`T`, na.rm = TRUE))
  add_uc("6-yr gap persistence", "house", "Subsequent cumulative price change (mean 5.9 yrs)",
         b_dP, se(m_dP)[["fit_zp"]], nobs(m_dP), mean(zh_rg[!is.na(dP)]$TP, na.rm = TRUE))
  add_uc("6-yr gap persistence", "house", "Implied share of price-rent gap persisting 6 yrs later",
         b_lat_imp / b_g0, NA_real_, nobs(m_dP), b_lat_imp)
  rm(rg_dt, zh_rg); gc()
}

# 4c. HMLR Registered Leases (leases.parquet) & BHM Lease Extensions (hash join)
ls_sql <- gsub("\\\\", "/", leases_path)
s_ls_keys <- p365_all[, .(rid, uprn_chr = as.character(uprn),
                          sd = as.Date(format(sd, "%Y-%m-%d")),
                          dp = as.Date(format(d_prev_x, "%Y-%m-%d")))]
duckdb::duckdb_register(con, "S_ls", s_ls_keys)
lx_dt <- setDT(DBI::dbGetQuery(con, sprintf("
  WITH s AS (
    SELECT rid, CAST(uprn_chr AS BIGINT) AS uprn, sd, dp FROM S_ls
  )
  SELECT s.rid,
         max(L.expiry) FILTER (WHERE L.lease_date <= s.sd) AS exp_sale,
         max(L.expiry) FILTER (WHERE s.dp IS NOT NULL AND L.lease_date <= s.dp) AS exp_prev
  FROM s
  LEFT JOIN '%s' L ON L.uprn = s.uprn
  GROUP BY s.rid
", ls_sql)))
duckdb::duckdb_unregister(con, "S_ls")

s_ls <- merge(prep_c2_cols(p365_all), lx_dt, by = "rid", all.x = TRUE)
s_ls[, `:=`(
  rem_sale = as.numeric(as.Date(exp_sale) - as.Date(format(sd, "%Y-%m-%d"))) / 365.25,
  rem_prev = as.numeric(as.Date(exp_prev) - as.Date(format(d_prev_x, "%Y-%m-%d"))) / 365.25
)]
g_bhm <- function(T_rem, y_star = 0.0343) {
  T_safe <- ifelse(is.na(T_rem) | T_rem <= 0, 1000.0, T_rem)
  ifelse(is.na(T_rem) | T_rem <= 0, 0.0, log1p(-exp(-y_star * T_safe)))
}
s_ls[, `:=`(
  lp_fh    = lp - g_bhm(rem_sale, 0.0343),
  lprev_fh = lprev_x - g_bhm(rem_prev, 0.0343)
)]

for (pt in c("house", "flat")) {
  sub_l <- s_ls[ptype == pt & !is.na(lprev_x) & !is.na(prev_x_year)]
  m_fh <- feols(as.formula(paste0("lr ~ ", CTRL_C2, " + i(prev_x_year) | sector^yq | lp_fh ~ lprev_fh")),
                sub_l, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
  add_uc("HMLR Registered Leases", pt, "Freehold-equivalent price IV (BHM y* = 3.43%)",
         coef(m_fh)[["fit_lp_fh"]], se(m_fh)[["fit_lp_fh"]], nobs(m_fh))
}
sub_fl100 <- s_ls[ptype == "flat" & !is.na(lprev_x) & !is.na(prev_x_year) &
                  !is.na(rem_sale) & rem_sale >= 100 & !is.na(rem_prev) & rem_prev >= 100]
m_fl100 <- feols(as.formula(paste0("lr ~ ", CTRL_C2, " + i(prev_x_year) | sector^yq | lp ~ lprev_x")),
                 sub_fl100, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
add_uc("HMLR Registered Leases", "flat", "Long-lease flats (>= 100 yrs remaining at both sales)",
       coef(m_fl100)[["fit_lp"]], se(m_fl100)[["fit_lp"]], nobs(m_fl100))

# Remaining-term cross-sectional price vs rent on flats with registered lease (ref 150-500 yrs)
fl_has_l <- s_ls[ptype == "flat" & !is.na(rem_sale)]
fl_has_l[, band_sale := as.character(cut(rem_sale, c(-1e9, 60, 80, 100, 150, 500, 1e9),
                                         labels = c("<60", "60-80", "80-100", "100-150", "150-500", "500+")))]
m_blp <- feols(as.formula(paste0("lp ~ i(band_sale, ref = '150-500') + ", CTRL_C2, " | sector^yq")),
               fl_has_l, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
m_blr <- feols(as.formula(paste0("lr ~ i(band_sale, ref = '150-500') + ", CTRL_C2, " | sector^yq")),
               fl_has_l, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
for (bd in c("<60", "60-80", "80-100")) {
  kn <- paste0("band_sale::", bd)
  add_uc("HMLR Registered Leases", "flat", paste0("Log sale price on remaining lease ", bd, " yrs (vs 150-500)"),
         coef(m_blp)[[kn]], se(m_blp)[[kn]], nobs(m_blp))
  add_uc("HMLR Registered Leases", "flat", paste0("Log asking rent on remaining lease ", bd, " yrs (vs 150-500)"),
         coef(m_blr)[[kn]], se(m_blr)[[kn]], nobs(m_blr))
}

# BHM Lease Extension difference-in-differences (522 extended flats linked to Zoopla)
bhm_did_path <- file.path(PATHS$proj, "intl", "gb_lease_ext", "results", "rent_did.csv")
if (file.exists(bhm_did_path)) {
  bdid <- fread(bhm_did_path)
  r_d <- bdid[spec == "district x year pair, all controls"][1L]
  p_d <- bdid[spec == "treated flats: mean did_rsi (price DiD, BHM)"][1L]
  add_uc("BHM lease extensions", "flat", "Repeat-sale price DiD on extended flats (BHM did_rsi)",
         p_d$price_did, NA_real_, p_d$n_treated_used)
  add_uc("BHM lease extensions", "flat", "Repeat-letting asking-rent DiD (district x year-pair FE)",
         r_d$rent_did, r_d$se_cluster_sector, r_d$n_treated_used, r_d$n_obs_in_mixed_cells)
}

uc_dt <- rbindlist(uc_rows)
fwrite(uc_dt, file.path(PATHS$out, "uk_mech_usercost_R.csv"))

# ==============================================================================
# PART 5: Household Sorting (MSOA Segmentation) & Marginal Price Setters
#         (Appendix Table C4, Table 10 & Figure 4 Panel B)
# ==============================================================================
cat("[5/5] Running Census 2021 MSOA segmentation & 723k repeat-sale buyer-type pass-through...\n")
sp_rows <- list()
add_sp <- function(panel, ptype, spec, est, se, N, extra = NA_real_) {
  sp_rows[[length(sp_rows) + 1L]] <<- data.table(
    panel = panel, ptype = ptype, spec = spec, est = est, se = se, N = as.integer(N), extra = extra
  )
}

# 5a. Census 2021 MSOA occupational gap quintiles (including long-lease flats >= 100 yrs!)
suppressPackageStartupMessages(library(readxl))
xl_path <- file.path(PATHS$raw, "uk_extra", "raw", "ons",
                     "householdcharacteristicsbytenureenglandandwalescensus2021", "census2021",
                     "householdcharacteristicsbytenureenglandandwalescensus2021.xlsx")
occ <- as.data.table(readxl::read_excel(xl_path, sheet = "11b", skip = 2))
setnames(occ, c("msoa", "msoa_name", "occ", "own", "soc", "prs"))
occ[, `:=`(
  own = fifelse(is.na(suppressWarnings(as.numeric(own))), 0, suppressWarnings(as.numeric(own))),
  prs = fifelse(is.na(suppressWarnings(as.numeric(prs))), 0, suppressWarnings(as.numeric(prs))),
  top = grepl("^(Managers|Professional|Associate)", occ)
)]
msoa_m <- occ[, .(
  own_n   = sum(own),
  prs_n   = sum(prs),
  own_top = sum(own[top]),
  prs_top = sum(prs[top])
), by = .(msoa, msoa_name)][own_n >= 100 & prs_n >= 100]
msoa_m[, prof_gap := own_top / own_n - prs_top / prs_n]

lso_dt <- as.data.table(readxl::read_excel(xl_path, sheet = "1c", skip = 2))[, 1:2]
setnames(lso_dt, c("lsoa", "lsoa_name"))
lso_dt[, msoa_name := substr(lsoa_name, 1L, nchar(lsoa_name) - 1L)]
lso_dt <- merge(lso_dt, msoa_m[, .(msoa, msoa_name, prof_gap)], by = "msoa_name", all.x = TRUE)

lsoa_map <- setDT(DBI::dbGetQuery(con, sprintf("
  SELECT listing_id, any_value(lsoa21cd) AS lsoa
  FROM '%s' WHERE market = 'rent' GROUP BY 1
", gsub("\\\\", "/", base_path))))

s_seg <- merge(merge(s_ls, lsoa_map, by = "listing_id", all.x = TRUE),
               lso_dt[, .(lsoa, msoa, prof_gap)], by = "lsoa", all.x = TRUE)

for (pt in c("house", "flat")) {
  B <- s_seg[ptype == pt & !is.na(prof_gap) & !is.na(lprev_x) & !is.na(prev_x_year)]
  q_br <- quantile(B$prof_gap, probs = seq(0, 1, by = 0.2), na.rm = TRUE)
  q_br[1L] <- -Inf; q_br[6L] <- Inf
  B[, q_seg := as.integer(cut(prof_gap, breaks = q_br, include.lowest = TRUE, labels = FALSE))]
  for (qq in c(1L, 3L, 5L)) {
    mq <- feols(as.formula(paste0("lr ~ ", CTRL_C2, " + i(prev_x_year) | sector^yq | lp ~ lprev_x")),
                B[q_seg == qq], cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
    add_sp("MSOA clientele segmentation", pt, sprintf("Quintile %d of owner-renter professional gap", qq),
           coef(mq)[["fit_lp"]], se(mq)[["fit_lp"]], nobs(mq), mean(B[q_seg == qq]$prof_gap))
  }
  if (pt == "flat") {
    B100 <- B[!is.na(rem_sale) & rem_sale >= 100 & !is.na(rem_prev) & rem_prev >= 100]
    for (qq in c(1L, 5L)) {
      mq100 <- feols(as.formula(paste0("lr ~ ", CTRL_C2, " + i(prev_x_year) | sector^yq | lp ~ lprev_x")),
                     B100[q_seg == qq], cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
      add_sp("MSOA clientele segmentation (long-lease >=100y)", "flat",
             sprintf("Quintile %d of owner-renter professional gap (>=100y lease)", qq),
             coef(mq100)[["fit_lp"]], se(mq100)[["fit_lp"]], nobs(mq100), mean(B100[q_seg == qq]$prof_gap))
    }
  }
}
rm(s_seg, s_ls); gc()

# 5b. Buyer-type price pass-through on 723,414 repeat-sale purchases (cached)
bt_cache <- file.path(PATHS$out, "uk_buyer_type_cache.parquet")
if (file.exists(bt_cache)) {
  Xbt <- read_parquet_dt(bt_cache)
} else {
  bs_sql  <- gsub("\\\\", "/", base_path)
  ppd_sql <- gsub("\\\\", "/", ppd_path)
  epc_ten <- gsub("\\\\", "/", file.path(PATHS$built, "epc_tenure.parquet"))
  bt_sql  <- gsub("\\\\", "/", bt_cache)

  cat("  Building buyer-type pass-through cache in DuckDB...\n")
  DBI::dbExecute(con, sprintf("
    CREATE OR REPLACE TEMP TABLE S1_bt AS
    SELECT uprn, ptype, property_type, bedrooms, bathrooms, receptions, fa,
           CASE WHEN floor_level IN ('Ground','0','00','ground floor') THEN 'g'
                WHEN floor_level IN ('Basement','-1') THEN 'b'
                WHEN floor_level IS NULL OR floor_level IN ('NODATA!','') THEN NULL
                ELSE 'u' END AS floor_g,
           ageband, sap, built_form, sector, district,
           CAST(tx_date AS DATE) AS d1, tx_price AS p1
    FROM '%s'
    WHERE market = 'sale' AND tx_price BETWEEN 20000 AND 10000000 AND fa BETWEEN 15 AND 1000
      AND uprn IS NOT NULL AND ptype IN ('flat','house') AND tx_date IS NOT NULL
      AND CAST(tx_date AS DATE) BETWEEN DATE '2013-01-01' AND DATE '2018-06-08'
    QUALIFY row_number() OVER (PARTITION BY uprn, tx_date ORDER BY d) = 1
  ", bs_sql))
  DBI::dbExecute(con, sprintf("
    CREATE OR REPLACE TEMP TABLE A_bt AS
    SELECT try_cast(direct_uprn AS BIGINT) AS uprn, CAST(d AS DATE) AS d, price, newbuild
    FROM '%s' WHERE cat = 'A' AND price >= 10000 AND direct_uprn IS NOT NULL
  ", ppd_sql))
  DBI::dbExecute(con, "
    CREATE OR REPLACE TEMP TABLE P0_bt AS
    SELECT s.uprn, s.d1, arg_max(a.price, a.d) AS p0, max(a.d) AS d0, arg_max(a.newbuild, a.d) AS nb0
    FROM S1_bt s JOIN A_bt a ON a.uprn = s.uprn
    WHERE a.d < s.d1 - INTERVAL 365 DAY
    GROUP BY s.uprn, s.d1
  ")
  DBI::dbExecute(con, sprintf("
    CREATE OR REPLACE TEMP TABLE EV_bt AS
    SELECT uprn, CAST(d AS DATE) AS ed, 'rent' AS src,
           CASE WHEN annual_rent BETWEEN 2000 AND 500000 THEN annual_rent END AS annual_rent
    FROM '%s' WHERE market = 'rent' AND uprn IS NOT NULL AND d IS NOT NULL
    UNION ALL
    SELECT uprn, cert_date AS ed, 'epc_private' AS src, NULL AS annual_rent
    FROM '%s' WHERE tenure = 'rented (private)'
    UNION ALL
    SELECT uprn, cert_date AS ed, 'epc_social' AS src, NULL AS annual_rent
    FROM '%s' WHERE tenure = 'rented (social)'
  ", bs_sql, epc_ten, epc_ten))
  DBI::dbExecute(con, "
    CREATE OR REPLACE TEMP TABLE LET_bt AS
    SELECT s.uprn, s.d1,
           min(CASE WHEN e.src <> 'epc_social' AND e.ed > s.d1 THEN datediff('day', s.d1, e.ed) END) AS first_let_days,
           max((e.src = 'epc_social' AND e.ed > s.d1 AND e.ed <= s.d1 + 1095)::INT) AS social3,
           max((e.src <> 'epc_social' AND e.ed <= s.d1 AND e.ed > s.d1 - 730)::INT) AS let_before,
           arg_min(ln(e.annual_rent), e.ed) FILTER (WHERE e.src = 'rent' AND e.ed > s.d1 AND e.ed <= s.d1 + 365 AND e.annual_rent IS NOT NULL) AS lr,
           min(e.ed) FILTER (WHERE e.src = 'rent' AND e.ed > s.d1 AND e.ed <= s.d1 + 365 AND e.annual_rent BETWEEN 2000 AND 500000) AS d_let
    FROM S1_bt s JOIN EV_bt e ON e.uprn = s.uprn
    GROUP BY s.uprn, s.d1
  ")
  DBI::dbExecute(con, sprintf("
    COPY (
      SELECT s.*, p.p0, p.d0, p.nb0, l.first_let_days, l.social3, l.let_before, l.lr, l.d_let
      FROM S1_bt s
      LEFT JOIN P0_bt p USING (uprn, d1)
      LEFT JOIN LET_bt l USING (uprn, d1)
    ) TO '%s' (FORMAT PARQUET)
  ", bt_sql))
  DBI::dbExecute(con, "DROP TABLE IF EXISTS S1_bt; DROP TABLE IF EXISTS A_bt; DROP TABLE IF EXISTS P0_bt; DROP TABLE IF EXISTS EV_bt; DROP TABLE IF EXISTS LET_bt;")
  Xbt <- read_parquet_dt(bt_cache)
}
DBI::dbDisconnect(con, shutdown = TRUE)

Xbt <- prep_c2_cols(Xbt)
Xbt <- na.omit(Xbt, cols = c("bedrooms", "bathrooms", "receptions"))
Xbt[, `:=`(
  d1  = as.Date(d1),
  d0  = as.Date(d0),
  lp1 = log(p1),
  lp0 = log(p0)
)]
Xbt[, `:=`(
  yq1     = fmt_yq_fast(d1),
  y1      = fmt_yr_fast(d1),
  social3 = fifelse(is.na(social3), 0L, as.integer(social3))
)]
Xbt[, buyer := fifelse(!is.na(first_let_days) & first_let_days <= 365, "landlord",
                       fifelse((is.na(first_let_days) | first_let_days > 1095) & social3 == 0L, "owner", "other"))]

Zbt <- copy(Xbt[ptype == "house"])
Zbt[, row_id := .I]
mz1_b <- feols(as.formula(paste0("lp1 ~ ", CTRL_C2, " | sector^yq1")),
               Zbt, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
obs1_b <- if (length(mz1_b$obs_selection) == 0L) seq_len(nrow(Zbt)) else mz1_b$obs_selection[[1L]]
Zbt[obs1_b, z1 := resid(mz1_b)]

Z0bt <- Zbt[!is.na(p0) & (is.na(nb0) | nb0 != "Y")]
Z0bt[, y0 := fmt_yr_fast(d0)]
mz0_b <- feols(as.formula(paste0("lp0 ~ ", CTRL_C2, " | sector^y0")),
               Z0bt, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
obs0_b <- if (length(mz0_b$obs_selection) == 0L) seq_len(nrow(Z0bt)) else mz0_b$obs_selection[[1L]]
Z0bt[obs0_b, z0 := resid(mz0_b)]
Zbt[Z0bt[, .(row_id, z0)], z0 := i.z0, on = "row_id"]

Wbt <- Zbt[!is.na(z0) & buyer %in% c("owner", "landlord")]
Wbt[, `:=`(
  L    = as.numeric(buyer == "landlord"),
  gap  = as.numeric(d1 - d0) / 365.25,
  cell = paste0(sector, "_", yq1)
)]
Wbt[, gapb := as.integer(cut(gap, c(0, 3, 6, 10, 15, 100), labels = FALSE)) - 1L]
for (kk in 1:4) Wbt[, (paste0("z0g", kk)) := z0 * as.numeric(gapb == kk)]
Wbt[, z0L := z0 * L]
Wbt[, n_c := .N, by = cell]
Wbt <- Wbt[n_c > 1L][, n_c := NULL]

GZ_STR <- "z0g1 + z0g2 + z0g3 + z0g4 + i(gapb)"
m_pt <- feols(as.formula(paste0("lp1 ~ z0 + z0L + L + ", GZ_STR, " + ", CTRL_C2, " | sector^yq1")),
              Wbt, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
lo_b <- coef(m_pt)[["z0"]]; dl_b <- coef(m_pt)[["z0L"]]
V_pt <- vcov(m_pt)
se_ll <- sqrt(V_pt["z0", "z0"] + V_pt["z0L", "z0L"] + 2 * V_pt["z0", "z0L"])

m_pt_nogap <- feols(as.formula(paste0("lp1 ~ z0 + z0L + L + ", CTRL_C2, " | sector^yq1")),
                    Wbt, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)

# Rent benchmark on landlord purchases with Zoopla rent within 365 days
Ld <- Wbt[L == 1 & !is.na(lr)]
Ld[, `:=`(yl = format(as.Date(d_let), "%Y"), dcell = paste0(district, "_", y1))]
Ld[, n_dc := .N, by = dcell]
Ld <- Ld[n_dc > 1L]
m_lrent <- feols(as.formula(paste0("lr ~ z0 + ", CTRL_C2, " + i(gapb) | district^y1 + yl")),
                 Ld, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)

add_sp("Buyer-type pass-through", "house", "Owner-occupier price pass-through (ref gap 0-3y)",
       lo_b, se(m_pt)[["z0"]], nrow(Wbt) - sum(Wbt$L))
add_sp("Buyer-type pass-through", "house", "Buy-to-let landlord price pass-through (ref gap 0-3y)",
       lo_b + dl_b, se_ll, sum(Wbt$L), (lo_b + dl_b) / lo_b)
add_sp("Buyer-type pass-through", "house", "Difference: landlord minus owner slope (z0 x L)",
       dl_b, se(m_pt)[["z0L"]], nrow(Wbt))
add_sp("Buyer-type pass-through", "house", "Landlord buyer level shift (log points)",
       coef(m_pt)[["L"]], se(m_pt)[["L"]], nrow(Wbt))
add_sp("Buyer-type pass-through", "house", "Rent response on landlord purchases (z0 -> log rent)",
       coef(m_lrent)[["z0"]], se(m_lrent)[["z0"]], nobs(m_lrent), coef(m_lrent)[["z0"]] / lo_b)

# Build 10-decile Figure 4 Panel B dataset
m_z1r <- feols(as.formula(paste0("lp1 ~ ", CTRL_C2, " + i(gapb) | sector^yq1")),
               Wbt, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
obs_z1r <- if (length(m_z1r$obs_selection) == 0L) seq_len(nrow(Wbt)) else m_z1r$obs_selection[[1L]]
Wbt[obs_z1r, z1r := resid(m_z1r)]
Wbt[, dec := fast_ntile(z0, 10L)]

fig4b_bins <- Wbt[!is.na(z1r), .(
  z0_mean     = mean(z0),
  p_landlord  = mean(L),
  z1r_owner   = mean(z1r[L == 0]),
  se_owner    = sd(z1r[L == 0]) / sqrt(sum(L == 0)),
  n_owner     = sum(L == 0),
  z1r_landlord = mean(z1r[L == 1]),
  se_landlord = sd(z1r[L == 1]) / sqrt(sum(L == 1)),
  n_landlord  = sum(L == 1)
), by = dec][order(dec)]
fig4b_bins[, `:=`(
  slope_owner_nogap    = coef(m_pt_nogap)[["z0"]],
  slope_landlord_nogap = coef(m_pt_nogap)[["z0"]] + coef(m_pt_nogap)[["z0L"]],
  level_landlord_nogap = coef(m_pt_nogap)[["L"]],
  slope_owner_ref      = lo_b,
  slope_landlord_ref   = lo_b + dl_b,
  slope_rent_rf        = coef(m_lrent)[["z0"]],
  N_total              = nrow(Wbt),
  N_landlord           = sum(Wbt$L)
)]
fwrite(fig4b_bins, file.path(PATHS$out, "figure4_panelB_buyer_bins_R.csv"))
rm(Xbt, Zbt, Z0bt, Wbt, Ld); gc()

# 5c. Landlord sorting across residual-yield deciles (cl_rsyn2.parquet)
rsyn_path <- file.path(PATHS$built, "cl_rsyn2.parquet")
if (file.exists(rsyn_path)) {
  rs_dt <- read_parquet_dt(rsyn_path)
  rs_dt <- rs_dt[!is.na(tid) & buyer != "social" & ptype == "house" & is.finite(y_ask)]
  yq_rs <- quantile(rs_dt$y_ask, probs = c(0.01, 0.99), na.rm = TRUE)
  rs_dt <- prep_c2_cols(rs_dt[y_ask >= yq_rs[1L] & y_ask <= yq_rs[2L]])
  rs_dt[, landlord := as.numeric(buyer == "landlord")]
  m_yrs <- feols(as.formula(paste0("y_ask ~ ", CTRL_C2, " | sector^yq")),
                 rs_dt, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
  obs_rs <- if (length(m_yrs$obs_selection) == 0L) seq_len(nrow(rs_dt)) else m_yrs$obs_selection[[1L]]
  rs_dt <- rs_dt[obs_rs]
  rs_dt[, res_y := resid(m_yrs)]
  m_lsort <- feols(landlord ~ res_y + let_before | sector^yq, rs_dt,
                   cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
  rs_dt[, dec_y := fast_ntile(res_y, 10L)]
  d1_sh  <- mean(rs_dt[dec_y == 1L]$landlord)
  d10_sh <- mean(rs_dt[dec_y == 10L]$landlord)
  add_sp("Landlord yield sorting", "house", "Landlord buyer share in lowest vs highest residual-yield decile",
         d1_sh, d10_sh, nobs(m_lsort), coef(m_lsort)[["res_y"]])
  rm(rs_dt); gc()
}

# 5d. Help to Buy London 40% owner-only equity loan boundary check
htb_path <- resolve_upstream("results/Z_mech_htb_london.csv")
if (file.exists(htb_path)) {
  htb <- fread(htb_path)[band_m == 5000 & outcome %in% c("ln sale price", "ln asking rent")]
  for (i in seq_len(nrow(htb))) {
    add_sp("Help to Buy London boundary (5 km)", "all",
           paste0(htb$outcome[i], ": ", htb$term[i]),
           htb$estimate[i], htb$se[i], htb$N[i])
  }
}

sp_dt <- rbindlist(sp_rows)
fwrite(sp_dt, file.path(PATHS$out, "uk_mech_sorting_pricing_R.csv"))

cat(sprintf("=== Finished 17_mechanisms_uk.R cleanly in %.2fs ===\n",
            (proc.time() - t0_all)[["elapsed"]]))
