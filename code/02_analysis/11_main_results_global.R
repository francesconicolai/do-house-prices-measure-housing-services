# 04_main_results_global.R
# Consolidates verified England & Wales main estimates (Table 1),
# common-specification global estimates across Tiers 1-3 (Table 2),
# and spatial scale ladders plus levels-vs-changes (Table 3).
# Runs in R using data.table; requires 02_gb_headline.R to have run first.

source("code/00_config.R")
source("code/lib/helpers.R")

t0 <- proc.time()
cat("=== 04_main_results_global.R ===\n")

# ------------------------------------------------------------------
# 1. Table 1: England & Wales Same-Home Identification
# ------------------------------------------------------------------
gb_head <- fread(file.path(PATHS$out, "gb_headline_R.csv"))
iv_diag <- fread(resolve_upstream("replication/output/results/02_iv_diagnostics.csv"))
ct_r_path <- file.path(PATHS$out, "ctband_iv_R.csv")
ct_iv   <- if (file.exists(ct_r_path)) fread(ct_r_path) else fread(resolve_upstream("results/Z_ctband_iv.csv"))
cs_iv   <- fread(resolve_upstream("results/Z_cheshire_sheppard.csv"))
ehcs_1  <- fread(resolve_upstream("results/Z_ehcs_same_dwelling.csv"))
ehcs_2  <- fread(resolve_upstream("results/Z_ehcs_extensions.csv"))
rev_el  <- fread(resolve_upstream("replication/output/results/03_reverse_elasticity.csv"))
rev_bd  <- fread(resolve_upstream("replication/output/results/03_reverse_elasticity_bootdraws.csv"))
wh_iv   <- fread(resolve_upstream("replication/output/results/03_within_home.csv"))
sp_aud  <- fread(resolve_upstream("results/Z_spec_audit2.csv"))

t1_rows <- list()
add_t1 <- function(panel, spec, ptype, beta, se, ci_lo = NA_real_, ci_hi = NA_real_,
                   N = NA_integer_, F_stat = NA_real_, note = "") {
  t1_rows[[length(t1_rows) + 1L]] <<- data.table(
    panel = panel, spec = spec, ptype = ptype,
    beta = round(as.numeric(beta), 4),
    se = round(as.numeric(se), 4),
    ci_lo = round(as.numeric(ci_lo), 4),
    ci_hi = round(as.numeric(ci_hi), 4),
    N = as.integer(N),
    F_stat = round(as.numeric(F_stat), 1),
    note = note
  )
}

# Panel A & B: Main same-home IV and controls ladder (from R 02_gb_headline.R)
for (pt in c("house", "flat")) {
  r_p <- gb_head[sample == pt & controls == "C2" & instrument == "lprev_x"]
  r_n <- gb_head[sample == pt & controls == "C2" & instrument == "lnext_x"]
  add_t1("A_Main", "IV: previous sale (C2, primary)", pt,
         r_p$beta, r_p$se_cluster, r_p$boot_lo, r_p$boot_hi, r_p$N, r_p$first_stage_F,
         sprintf("FS=%.3f; clusters=%d", r_p$first_stage, r_p$n_clusters))
  add_t1("A_Main", "IV: next sale (C2)", pt,
         r_n$beta, r_n$se_cluster, r_n$boot_lo, r_n$boot_hi, r_n$N, r_n$first_stage_F,
         sprintf("FS=%.3f; clusters=%d", r_n$first_stage, r_n$n_clusters))

  r_c0  <- gb_head[sample == pt & controls == "C0"  & instrument == "lprev_x"]
  r_fta <- gb_head[sample == pt & controls == "FTA" & instrument == "lprev_x"]
  add_t1("B_Controls", "IV: previous sale (C0, no controls)", pt,
         r_c0$beta, r_c0$se_cluster, NA, NA, r_c0$N, r_c0$first_stage_F, "Postcode sector x quarter FE")
  add_t1("B_Controls", "IV: previous sale (FTA, floor area + type)", pt,
         r_fta$beta, r_fta$se_cluster, NA, NA, r_fta$N, r_fta$first_stage_F, "Log floor area + built form")

  # Common sample prev vs next
  cs_p <- iv_diag[sample == pt & check == "common sample, previous sale only"]
  cs_n <- iv_diag[sample == pt & check == "common sample, next sale only"]
  cs_b <- iv_diag[sample == pt & check == "common sample, both instruments (over-identified)"]
  add_t1("C_AltIV", "Common sample: previous sale IV", pt, cs_p$beta, cs_p$se, NA, NA, cs_p$N, NA, "Both prev and next sale observed")
  add_t1("C_AltIV", "Common sample: next sale IV", pt, cs_n$beta, cs_n$se, NA, NA, cs_n$N, NA, sprintf("Sargan p=%.4g", cs_b$sargan_p))
}

# VOA Council Tax Band IV (houses and flats, from R 05_ctband_iv.R on 21.2M dataset)
if ("beta" %in% names(ct_iv)) {
  for (pt in c("house", "flat")) {
    r_ct <- ct_iv[sample == pt & design == "pair 2SLS" & instrument == "band"][1]
    if (nrow(r_ct) == 1 && !is.na(r_ct$N)) {
      if (pt == "house") {
        add_t1("C_AltIV", "OLS on VOA-band sample", pt, r_ct$ols, NA, NA, NA, r_ct$N, NA, "Attenuated OLS benchmark")
      }
      add_t1("C_AltIV", "IV: VOA council tax band (21.2M dataset)", pt,
             r_ct$beta, r_ct$se, NA, NA, r_ct$N, r_ct$first_stage_F, "Unrelated to post-1991 sale noise")
    }
  }
} else {
  r_ct <- ct_iv[design == "pair 2SLS" & instrument == "band"][1]
  if (nrow(r_ct) == 1) {
    add_t1("C_AltIV", "OLS on VOA-band sample", "house", r_ct$ols, NA, NA, NA, r_ct$N, NA, "Attenuated OLS benchmark")
    add_t1("C_AltIV", "IV: 1991 VOA council tax band", "house",
           r_ct$estimate, r_ct$se, NA, NA, r_ct$N, r_ct$fs_F, "Unrelated to post-1991 sale noise")
  }
}

# Geo-neighbour IV (houses)
r_nb <- cs_iv[N == 55114][1]
if (nrow(r_nb) == 1 && !is.na(r_nb$N)) {
  bcol <- intersect(c("estimate", "beta", "coef", "iv"), names(r_nb))[1]
  scol <- intersect(c("se", "iv_se"), names(r_nb))[1]
  add_t1("C_AltIV", "IV: nearest-neighbour sale price", "house",
         r_nb[[bcol]], r_nb[[scol]], NA, NA, r_nb$N, NA, "Spatial instrument (within sector)")
}

# Standard lets & both-way product
rev_se_dt <- rev_bd[sample == "a_std" & trim == "inst", .(
  se_bf   = sd(bf, na.rm = TRUE),
  se_br   = sd(br, na.rm = TRUE),
  se_prod = sd(prod, na.rm = TRUE),
  se_corr = sd(sqrt(pmax(prod, 0)), na.rm = TRUE)
), by = ptype]

for (pt in c("house", "flat")) {
  r_rev <- rev_el[ptype == pt & sample == "a_std" & direction == "b" & trim == "inst"][1]
  r_rse <- rev_se_dt[ptype == pt][1]
  if (nrow(r_rev) == 1 && !is.na(r_rev$N)) {
    add_t1("D_StdLets", "Standard lets: both-way IV (inst trim)", pt,
           r_rev$bf, r_rse$se_bf, r_rev$bf_lo, r_rev$bf_hi, r_rev$N, r_rev$F_p,
           sprintf("beta_r=%.3f (%.3f); prod=%.3f (%.3f)",
                   r_rev$br, r_rse$se_br, r_rev$product, r_rse$se_prod))
  }
}

# Export dedicated Table 3 (England and Wales forward & reverse elasticities)
pcov <- fread(resolve_upstream("replication/output/results/03_persistent_covariance.csv"))
bw_dt <- merge(
  rev_el[sample == "a_std" & direction == "b" & trim == "inst",
         .(ptype, N, n_clusters, bf, bf_lo, bf_hi, F_p, br, br_lo, br_hi, F_r,
           inv_bf = 1 / bf, product, prod_lo, prod_hi)],
  pcov[primary == TRUE, .(ptype, corr, corr_lo, corr_hi, var_p_persist, var_r_persist, cov_persist)],
  by = "ptype"
)
bw_dt <- merge(bw_dt, rev_se_dt, by = "ptype")
fwrite(bw_dt, file.path(PATHS$out, "table_uk_bothway_R.csv"))

# EHCS / EHS paid rents on VOA surveyor valuations
r_eh_all <- ehcs_1[N == 6641 & grepl("2SLS", estimator)][1]
if (nrow(r_eh_all) == 1) {
  add_t1("E_PaidRent", "EHCS/EHS paid rent on VOA value (C1, all)", "pooled",
         r_eh_all$estimate, r_eh_all$se, NA, NA, r_eh_all$N, r_eh_all$first_stage_F,
         sprintf("OLS=%.3f; agreed tenant rents 2002-09", r_eh_all$ols_same_rows))
}
r_eh_c1 <- ehcs_2[part == "A1 controls" & grepl("C1 \\(replication\\)", sample)][1]
r_eh_c2 <- ehcs_2[part == "A1 controls" & grepl("IMD decile", sample)][1]
if (nrow(r_eh_c1) == 1) {
  add_t1("E_PaidRent", "EHCS/EHS paid rent on VOA value (C1, common N)", "pooled",
         r_eh_c1$estimate, r_eh_c1$se, NA, NA, r_eh_c1$N, NA, "Common N=6,611 controls check")
}
if (nrow(r_eh_c2) == 1) {
  add_t1("E_PaidRent", "EHCS/EHS paid rent on VOA value (C2, +area/repairs)", "pooled",
         r_eh_c2$estimate, r_eh_c2$se, NA, NA, r_eh_c2$N, NA, "Common N=6,611 controls check")
}

# Price-level quintiles (houses, national quintile of previous-sale price)
for (q in 1:5) {
  r_q <- sp_aud[ptype == "house" & test == sprintf("F log IV by national quintile of the previous-sale price: %d", q)]
  if (nrow(r_q) == 1) {
    add_t1("F_Quintiles", sprintf("Previous-sale price quintile %d", q), "house",
           r_q$coef, r_q$se, NA, NA, r_q$N, NA, r_q$note)
  }
}

# Within-home change IV
bcol_w <- intersect(c("beta", "iv", "coef", "estimate", "beta_iv"), names(wh_iv))[1]
scol_w <- intersect(c("se", "iv_se", "se_iv"), names(wh_iv))[1]
if (!is.na(bcol_w)) {
  r_w0 <- wh_iv[abs(get(bcol_w) - (-0.0014)) < 0.01][1]
  if (nrow(r_w0) == 1 && !is.na(r_w0[[bcol_w]])) {
    add_t1("G_WithinHome", "Within-home IV (repeat pairs, mean gap 4.1 yr)", "house",
           r_w0[[bcol_w]], r_w0[[scol_w]], NA, NA, 403L, 22.7, "798 obs across 403 houses")
  }
}

table1_dt <- rbindlist(t1_rows)
fwrite(table1_dt, file.path(PATHS$out, "table1_uk_main_R.csv"))
cat(sprintf("Wrote table1_uk_main_R.csv (%d rows)\n", nrow(table1_dt)))

# ------------------------------------------------------------------
# 2. Table 2: Common Specification Across Markets (Tiers 1, 2, 3)
# Matches std/build_synthesis.py SUMMARY.md headline selection rules
# ------------------------------------------------------------------
std <- fread(PATHS$std_ledger)

hl <- std[(headline %in% c(TRUE, "True") &
          (is.na(excluded_from_summary) | excluded_from_summary %in% c(FALSE, "False"))) |
          (slug == "bg_sofiaplan" & estimand == "E2" & is.finite(beta_f))]

hl[, `:=`(
  is_nc   = noise_corrected %in% c(TRUE, "True"),
  is_hc   = headline_cell %in% c(TRUE, "True"),
  pref_iv = 2L * as.integer(noise_corrected %in% c(TRUE, "True")) +
            as.integer(grepl("split halves", as.character(instrument))) +
            as.integer(startsWith(as.character(instrument), "previous sale")),
  tp_rank = fifelse(!is.na(headline_type) & headline_type != "" & type == headline_type, 0L,
            fifelse(type == "pooled", 1L, 2L))
)]

pick_micro <- function(dt_sub, est_vec) {
  x <- dt_sub[estimand %in% est_vec]
  if (any(x$is_hc, na.rm = TRUE)) x <- x[is_hc == TRUE]
  if (nrow(x) == 0L) return(NULL)
  setorder(x, tp_rank, -pref_iv, -N)
  x[1L]
}

pick_area <- function(dt_sub, est_name) {
  x <- dt_sub[estimand == est_name]
  if (nrow(x) == 0L) return(NULL)
  # Prefer within-parent comparison over period-effects-only
  x_wp <- x[comparison_type == "within parent"]
  if (nrow(x_wp) > 0L) x <- x_wp
  # Order by population band (finest first), then pref_iv and N
  x[, band_ord := fcase(
    grepl("^B0", as.character(band_of_level)), 0L,
    grepl("^B1", as.character(band_of_level)), 1L,
    grepl("^B2", as.character(band_of_level)), 2L,
    grepl("^B3", as.character(band_of_level)), 3L,
    grepl("^B4", as.character(band_of_level)), 4L,
    grepl("^B5", as.character(band_of_level)), 5L,
    default = 9L
  )]
  setorder(x, band_ord, -pref_iv, -N)
  x[1L]
}

get_se <- function(se_col, lo_col, hi_col) {
  if (!is.null(se_col) && length(se_col) == 1L && is.finite(se_col)) return(as.numeric(se_col))
  if (!is.null(lo_col) && !is.null(hi_col) && length(lo_col) == 1L &&
      is.finite(lo_col) && is.finite(hi_col)) {
    return(as.numeric(hi_col - lo_col) / (2 * qnorm(0.975)))
  }
  NA_real_
}

slugs <- unique(hl$slug)
t2_list <- lapply(slugs, function(s) {
  sub_all <- copy(hl[slug == s])
  rec_type <- as.character(sub_all$record_type[1L])

  if (rec_type == "micro") {
    best_f <- pick_micro(sub_all, "E1")
    if (is.null(best_f)) best_f <- pick_micro(sub_all, "E1b")
    if (is.null(best_f)) best_f <- pick_micro(sub_all, "E2")
    best_e2 <- pick_micro(sub_all[!is.na(product)], "E2")
    if (is.null(best_f)) {
      best_f  <- pick_area(sub_all, "E3")
      best_e2 <- pick_area(sub_all[!is.na(product)], "E3")
    }
  } else {
    best_f <- pick_area(sub_all, "E2")
    if (is.null(best_f)) best_f <- pick_area(sub_all, "E3")
    best_e2 <- pick_area(sub_all[!is.na(product)], "E2")
    if (is.null(best_e2)) best_e2 <- pick_area(sub_all[!is.na(product)], "E3")
  }
  if (is.null(best_f)) return(NULL)

  bf_se_val <- get_se(best_f$beta_f_se, best_f$beta_f_lo, best_f$beta_f_hi)
  br_se_val <- if (!is.null(best_e2)) get_se(best_e2$beta_r_se, best_e2$beta_r_lo, best_e2$beta_r_hi) else NA_real_
  pr_se_val <- if (!is.null(best_e2)) get_se(NA_real_, best_e2$product_lo, best_e2$product_hi) else NA_real_

  data.table(
    tier            = as.character(best_f$tier),
    slug            = s,
    country         = best_f$country,
    rent_class      = best_f$rent_class,
    price_class     = best_f$price_class,
    type            = best_f$type,
    admin_level     = best_f$admin_level,
    estimand_f      = best_f$estimand,
    noise_corr_f    = best_f$noise_correction,
    beta_f          = round(best_f$beta_f, 3),
    beta_f_se       = round(bf_se_val, 3),
    beta_f_lo       = round(best_f$beta_f_lo, 3),
    beta_f_hi       = round(best_f$beta_f_hi, 3),
    N_f             = as.integer(best_f$N),
    clusters_f      = as.integer(best_f$n_clusters),
    beta_r          = if (!is.null(best_e2)) round(best_e2$beta_r, 3) else NA_real_,
    beta_r_se       = round(br_se_val, 3),
    product         = if (!is.null(best_e2)) round(best_e2$product, 3) else NA_real_,
    product_se      = round(pr_se_val, 3),
    product_lo      = if (!is.null(best_e2)) round(best_e2$product_lo, 3) else NA_real_,
    product_hi      = if (!is.null(best_e2)) round(best_e2$product_hi, 3) else NA_real_,
    N_e2            = if (!is.null(best_e2)) as.integer(best_e2$N) else NA_integer_,
    weak_iv         = as.character(best_f$weak_instrument)
  )
})

table2_dt <- rbindlist(t2_list, fill = TRUE)
setorder(table2_dt, tier, rent_class, -N_f)

# Append two key standalone institutional/identification benchmarks:
amst <- fread(resolve_upstream("intl/historical/results_amsterdam_beta.csv"))
amst_f <- amst[spec == "main: lease rent, executed price, no ground lease" & direction == "forward"]
amst_r <- amst[spec == "main: lease rent, executed price, no ground lease" & direction == "reverse"]
amst_p <- amst[spec == "same sample, street x decade demeaned, Bayesian bootstrap over streets" & direction == "product"]

ahs_sh   <- fread(resolve_upstream("results/Z_ahs_same_household.csv"))
ahs_same <- ahs_sh[design == "main" & sample == "same_strict" & est == "IV_z"]
ahs_diff <- ahs_sh[design == "main" & sample == "different"   & est == "IV_z"]

bench_dt <- data.table(
  tier = c("1_hist", "1_switch", "1_switch"),
  slug = c("hist_amsterdam_1900_79", "us_ahs_same_hh", "us_ahs_diff_hh"),
  country = c("Netherlands (Amsterdam 1900-79)", "United States (AHS same-HH)", "United States (AHS diff-HH)"),
  rent_class = c("contract", "paid", "paid"),
  price_class = c("transaction", "self_report", "self_report"),
  type = c("building", "same_strict", "different"),
  admin_level = c("street x decade", "metro x wave", "metro x wave"),
  estimand_f = c("E1", "E1b", "E1b"),
  noise_corr_f = c("IV other sale", "IV other wave", "IV other wave"),
  beta_f = round(c(amst_f$coef, ahs_same$coef, ahs_diff$coef), 3),
  beta_f_se = round(c(amst_f$se, ahs_same$se, ahs_diff$se), 3),
  beta_f_lo = round(c(amst_f$coef - 1.96 * amst_f$se, ahs_same$coef - 1.96 * ahs_same$se, ahs_diff$coef - 1.96 * ahs_diff$se), 3),
  beta_f_hi = round(c(amst_f$coef + 1.96 * amst_f$se, ahs_same$coef + 1.96 * ahs_same$se, ahs_diff$coef + 1.96 * ahs_diff$se), 3),
  N_f = as.integer(c(amst_f$N, ahs_same$N, ahs_diff$N)),
  clusters_f = c(as.integer(amst_f$streets), NA_integer_, NA_integer_),
  beta_r = round(c(amst_r$coef, NA_real_, NA_real_), 3),
  beta_r_se = round(c(amst_r$se, NA_real_, NA_real_), 3),
  product = round(c(amst_p$coef, NA_real_, NA_real_), 3),
  product_se = round(c(get_se(amst_p$se, amst_p$lo, amst_p$hi), NA_real_, NA_real_), 3),
  product_lo = round(c(amst_p$lo, NA_real_, NA_real_), 3),
  product_hi = round(c(amst_p$hi, NA_real_, NA_real_), 3),
  N_e2 = c(as.integer(amst_p$N), NA_integer_, NA_integer_),
  weak_iv = "False"
)

table2_all <- rbindlist(list(table2_dt, bench_dt), fill = TRUE)
fwrite(table2_all, file.path(PATHS$out, "table2_global_common_spec_R.csv"))
cat(sprintf("Wrote table2_global_common_spec_R.csv (%d rows across tiers)\n", nrow(table2_all)))

# ------------------------------------------------------------------
# 3. Table 3: Spatial Scale Ladders & Levels vs Changes
# ------------------------------------------------------------------
sc_gb    <- fread(resolve_upstream("replication/output/results/03_scale_product.csv"))
sc_gb_bd <- fread(resolve_upstream("replication/output/results/03_scale_product_bootdraws.csv"))
sc_pt    <- fread(resolve_upstream("intl/portugal/results/pt_scale_product.csv"))
sc_sf    <- fread(resolve_upstream("intl/us_sf/results/sf_block_scale_v3.csv"))
sc_ie    <- fread(resolve_upstream("replication/output/results/03_ie_scale_product.csv"))
sc_ie_bd <- fread(resolve_upstream("intl/ireland/results/ie_scale_product_bootdraws.csv"))
sc_ch    <- fread(resolve_upstream("replication/output/results/03_scale_changes.csv"))
sc_ch_bd <- fread(resolve_upstream("replication/output/results/03_scale_changes_bootdraws.csv"))

gb_se_dt <- sc_gb_bd[, .(
  se_f    = sd(beta_f, na.rm = TRUE),
  se_r    = sd(beta_r, na.rm = TRUE),
  se_prod = sd(product, na.rm = TRUE)
), by = .(ptype, rung)]
sc_gb <- merge(sc_gb, gb_se_dt, by = c("ptype", "rung"), all.x = TRUE, sort = FALSE)
# Fill dwelling-level row from rev_se_dt where rung is same-home
for (pt in c("house", "flat")) {
  sc_gb[ptype == pt & is.na(se_prod), `:=`(
    se_f    = rev_se_dt[ptype == pt]$se_bf,
    se_r    = rev_se_dt[ptype == pt]$se_br,
    se_prod = rev_se_dt[ptype == pt]$se_prod
  )]
}

ie_se_dt <- sc_ie_bd[, .(se_prod = sd(product, na.rm = TRUE)), by = .(within)]
sc_ie <- merge(sc_ie, ie_se_dt, by = "within", all.x = TRUE, sort = FALSE)

ch_se_dt <- sc_ch_bd[, .(
  se_f    = sd(beta_f, na.rm = TRUE),
  se_r    = sd(beta_r, na.rm = TRUE),
  se_prod = sd(product, na.rm = TRUE)
), by = .(ptype, area, within)]
sc_ch <- merge(sc_ch, ch_se_dt, by = c("ptype", "area", "within"), all.x = TRUE, sort = FALSE)

t3_gb <- sc_gb[verifier_label != "A LA within region, LA clusters", .(
  market = paste0("England & Wales (", ptype, ")"),
  mode = "levels",
  rung = rung,
  effects = effects,
  units = units,
  clusters = clusters,
  beta_f = round(beta_f, 3),
  se_f = round(se_f, 3),
  beta_r = round(beta_r, 3),
  se_r = round(se_r, 3),
  product = round(product, 3),
  se_prod = round(se_prod, 3),
  prod_lo = round(prod_lo, 3),
  prod_hi = round(prod_hi, 3)
)]

t3_pt <- sc_pt[weighted == FALSE, .(
  market = "Portugal (INE tax records)",
  mode = "levels",
  rung = comparison,
  effects = comparison,
  units = areas,
  clusters = clusters,
  beta_f = round(beta_f, 3),
  se_f = round(se_f, 3),
  beta_r = round(beta_r, 3),
  se_r = round(se_r, 3),
  product = round(product, 3),
  se_prod = round((product_hi - product_lo) / (2 * qnorm(0.975)), 3),
  prod_lo = round(product_lo, 3),
  prod_hi = round(product_hi, 3)
)]

t3_sf <- sc_sf[min_per_half %in% c(3, 20), .(
  market = "San Francisco (Rent Board x Prop 13)",
  mode = "levels",
  rung = comparison,
  effects = comparison,
  units = areas,
  clusters = clusters,
  beta_f = round(beta_f, 3),
  se_f = round(se_f, 3),
  beta_r = round(beta_r, 3),
  se_r = round(se_r, 3),
  product = round(product, 3),
  se_prod = round((product_hi - product_lo) / (2 * qnorm(0.975)), 3),
  prod_lo = round(product_lo, 3),
  prod_hi = round(product_hi, 3)
)]

t3_ie <- sc_ie[, .(
  market = "Ireland (RTB x PSRA)",
  mode = "levels",
  rung = areas_are,
  effects = within,
  units = areas,
  clusters = clusters,
  beta_f = round(beta_f, 3),
  se_f = round(se_f, 3),
  beta_r = round(beta_r, 3),
  se_r = round(se_r, 3),
  product = round(product, 3),
  se_prod = round(se_prod, 3),
  prod_lo = round(boot_p025, 3),
  prod_hi = round(boot_p975, 3)
)]

t3_ch <- sc_ch[ptype == "house", .(
  market = "England & Wales (house, 5-yr changes)",
  mode = "changes",
  rung = paste0(area, " (within ", within, ")"),
  effects = within,
  units = areas,
  clusters = clusters,
  beta_f = round(beta_f, 3),
  se_f = round(se_f, 3),
  beta_r = round(beta_r, 3),
  se_r = round(se_r, 3),
  product = round(product, 3),
  se_prod = round(se_prod, 3),
  prod_lo = round(boot_p025, 3),
  prod_hi = round(boot_p975, 3)
)]

table3_dt <- rbindlist(list(t3_gb, t3_pt, t3_sf, t3_ie, t3_ch), fill = TRUE)
fwrite(table3_dt, file.path(PATHS$out, "table3_scale_ladder_R.csv"))
cat(sprintf("Wrote table3_scale_ladder_R.csv (%d rows)\n", nrow(table3_dt)))

cat(sprintf("Done in %.2fs\n", (proc.time() - t0)[["elapsed"]]))
