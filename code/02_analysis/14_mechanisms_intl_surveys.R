# 18_mechanisms_intl_surveys.R
# High-performance R replication of international & survey mechanism tests for
# Section 6 ("Why Rent and Value Diverge") and Appendix C:
#   1. US American Housing Survey (2015-2023) directly measured unit-level
#      operating costs (insurance, routine maintenance, HOA, property tax)
#   2. US American Housing Survey (1985-2023) exact-same-household tenure
#      switchers vs different-household transitions on the same dwelling
#   3. Historical Amsterdam (1900-1979) investor-dominated whole-building
#      auctions: forward IV, reverse IV, and 500-draw common-sample product
#   4. UK English Housing Survey (2013-14) & Wealth and Assets Survey (Round 7)
#      buyer-finance gradients (LTV, cash buyers, higher-rate tax) & calibration

source("code/00_config.R")
source("code/lib/helpers.R")
suppressPackageStartupMessages(library(haven))

t0_all <- proc.time()
cat("=== 18_mechanisms_intl_surveys.R: International & Survey Mechanism Suite ===\n")

out_rows <- list()
add_row <- function(module, sample, spec, est, se = NA_real_, N = NA_integer_,
                    ci_lo = NA_real_, ci_hi = NA_real_, extra = NA_real_) {
  out_rows[[length(out_rows) + 1L]] <<- data.table(
    module = module, sample = sample, spec = spec,
    est = est, se = se, N = as.integer(N),
    ci_lo = ci_lo, ci_hi = ci_hi, extra = extra
  )
}

# ==============================================================================
# PART 1: US AHS (2015-2023) Measured Same-Unit Operating Costs
# ==============================================================================
cat("[1/4] Replicating US AHS (2015-2023) same-unit measured operating costs...\n")
ahs_pairs_path <- file.path(PATHS$proj, "replication", "output", "derived", "ahs_pairs.parquet")
ahs_cost_cache <- file.path(PATHS$out, "us_ahs_owner_costs_cache.parquet")

if (!file.exists(ahs_cost_cache)) {
  req_cols <- c("CONTROL", "INSURAMT", "PROTAXAMT", "HOAAMT", "MAINTAMT",
                "JINSURAMT", "JPROTAXAMT", "JHOAAMT", "JMAINTAMT", "TENURE", "RENT")
  strip_q <- function(x) gsub("^['\" ]+|['\" ]+$", "", as.character(x))
  waves_list <- list()
  tmp_dir <- file.path(tempdir(), "ahs_puf_extract")
  dir.create(tmp_dir, showWarnings = FALSE, recursive = TRUE)

  for (yy in seq(2015L, 2023L, by = 2L)) {
    ydir <- file.path(PATHS$raw, "us_census_ahs", "raw", as.character(yy))
    zfiles <- list.files(ydir, pattern = "National PUF.*Flat CSV\\.zip$", full.names = TRUE)
    if (length(zfiles) == 0L) zfiles <- list.files(ydir, pattern = "National PUF.*CSV\\.zip$", full.names = TRUE)
    zf <- zfiles[1L]
    zinfo <- unzip(zf, list = TRUE)
    csv_entry <- zinfo[grepl("\\.csv$", zinfo$Name, ignore.case = TRUE), ]
    big_name <- csv_entry$Name[which.max(csv_entry$Length)]
    ex_file <- unzip(zf, files = big_name, exdir = tmp_dir, overwrite = TRUE)

    hdr <- names(fread(ex_file, nrows = 0L))
    clean_hdr <- strip_q(hdr)
    keep_idx <- which(clean_hdr %in% req_cols)
    dt_y <- fread(ex_file, select = keep_idx, colClasses = "character", showProgress = FALSE)
    setnames(dt_y, clean_hdr[keep_idx])
    for (cc in names(dt_y)) set(dt_y, j = cc, value = strip_q(dt_y[[cc]]))
    dt_y[, YEAR := yy]
    unlink(ex_file)
    waves_list[[length(waves_list) + 1L]] <- dt_y
  }
  X_ahs <- rbindlist(waves_list, use.names = TRUE, fill = TRUE)
  X_ahs[, `:=`(
    unit   = paste0("2015_", CONTROL),
    rent_n = suppressWarnings(as.numeric(RENT))
  )]
  med_r <- X_ahs[TENURE == "2" & !is.na(rent_n) & rent_n > 0,
                 .(med_rent = median(rent_n)), by = YEAR]

  clean_amt <- function(v_chr, j_chr, mult, cap_maint = FALSE) {
    v <- suppressWarnings(as.numeric(v_chr))
    v[!is.na(v) & v < 0] <- NA_real_
    if (cap_maint) v[!is.na(v) & v >= 9998] <- NA_real_
    v[j_chr %in% c("1", "2")] <- NA_real_
    mult * v
  }
  X_ahs[, `:=`(
    ins = clean_amt(INSURAMT,  JINSURAMT,  12),
    tax = clean_amt(PROTAXAMT, JPROTAXAMT, 12),
    hoa = clean_amt(HOAAMT,    JHOAAMT,    12),
    mnt = clean_amt(MAINTAMT,  JMAINTAMT,   1, cap_maint = TRUE)
  )]
  X_ahs <- merge(X_ahs[, .(unit, YEAR_v = YEAR, ins, tax, hoa, mnt)],
                 med_r[, .(YEAR_v = YEAR, med_v = med_rent)], by = "YEAR_v", all.x = TRUE)
  arrow::write_parquet(list(costs = X_ahs, med = med_r)$costs, ahs_cost_cache)
  fwrite(med_r, file.path(PATHS$out, "us_ahs_med_rent_cache.csv"))
}

X_ahs <- read_parquet_dt(ahs_cost_cache)
med_r <- fread(file.path(PATHS$out, "us_ahs_med_rent_cache.csv"))

P_cost <- read_parquet_dt(ahs_pairs_path)[FRAME == "2015-2023"]
P_cost <- merge(P_cost, X_ahs, by = c("unit", "YEAR_v"), all.x = TRUE)
P_cost <- merge(P_cost, med_r[, .(YEAR_r = YEAR, med_r_yr = med_rent)], by = "YEAR_r", all.x = TRUE)
P_cost[, scale_r := med_r_yr / med_v]
for (kk in c("ins", "tax", "hoa", "mnt")) P_cost[, (kk) := get(kk) * scale_r]
P_cost[, `:=`(
  R_gross = exp(lnrent),
  fixed_c = ins + hoa + mnt,
  all_c   = ins + tax + hoa + mnt
)]
P_cost <- na.omit(P_cost, cols = c("all_c", "z", "lnval", "lnrent", "rooms", "bedrms"))

CTRL_AHS_COST <- "i(units_cat_r) + rooms + bedrms + i(baths_c) + i(built_c) + lnsf0 + sf_miss + i(usize_c) + condo"
run_ahs_cost_iv <- function(dt, y_col) {
  sub <- dt[is.finite(get(y_col))]
  m <- feols(as.formula(paste0(y_col, " ~ ", CTRL_AHS_COST, " | fe_rv | lnval ~ z")),
             sub, cluster = ~unit, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
  list(b = coef(m)[["fit_lnval"]], se = se(m)[["fit_lnval"]], N = nobs(m))
}

r_gross <- run_ahs_cost_iv(P_cost, "lnrent")
add_row("US AHS operating costs", "2015-2023 same-unit pairs", "Gross contract rent IV",
        r_gross$b, r_gross$se, r_gross$N)

sh_v <- numeric(4); pos_v <- numeric(4); eps_v <- numeric(4)
names(sh_v) <- names(pos_v) <- names(eps_v) <- c("ins", "tax", "hoa", "mnt")
for (kk in c("ins", "tax", "hoa", "mnt")) {
  sh_v[kk]  <- median(P_cost[[kk]] / P_cost$R_gross, na.rm = TRUE)
  pos_v[kk] <- mean(P_cost[[kk]] > 0, na.rm = TRUE)
  P_cost[, l_tmp := fifelse(get(kk) > 0, log(get(kk)), NA_real_)]
  rk <- run_ahs_cost_iv(P_cost, "l_tmp")
  eps_v[kk] <- rk$b
  add_row("US AHS operating costs", "2015-2023 same-unit pairs", paste0("Cost elasticity: ", kk),
          rk$b, rk$se, rk$N, extra = sh_v[kk])
}

beta_imp_all <- 1 - sum(sh_v * (1 - eps_v) * pos_v)
beta_imp_fix <- 1 - sum(sh_v[c("ins", "hoa", "mnt")] * (1 - eps_v[c("ins", "hoa", "mnt")]) * pos_v[c("ins", "hoa", "mnt")])
add_row("US AHS operating costs", "2015-2023 same-unit pairs", "Implied beta from all 4 measured costs alone",
        beta_imp_all, NA_real_, nrow(P_cost), extra = 1 - beta_imp_all)
add_row("US AHS operating costs", "2015-2023 same-unit pairs", "Implied beta from non-tax running costs alone",
        beta_imp_fix, NA_real_, nrow(P_cost), extra = 1 - beta_imp_fix)

P_cost[, `:=`(
  ln_net_fixed = fifelse(R_gross - fixed_c > 0.2 * R_gross, log(pmax(R_gross - fixed_c, 1)), NA_real_),
  ln_net_all   = fifelse(R_gross - all_c   > 0.2 * R_gross, log(pmax(R_gross - all_c,   1)), NA_real_)
)]
r_nfix <- run_ahs_cost_iv(P_cost, "ln_net_fixed")
r_nall <- run_ahs_cost_iv(P_cost, "ln_net_all")
add_row("US AHS operating costs", "2015-2023 same-unit pairs", "Net rent IV (ex insurance, HOA & maintenance)",
        r_nfix$b, r_nfix$se, r_nfix$N)
add_row("US AHS operating costs", "2015-2023 same-unit pairs", "Net rent IV (ex all 4 costs incl. property tax)",
        r_nall$b, r_nall$se, r_nall$N)
rm(P_cost, X_ahs); gc()

# ==============================================================================
# PART 2: US AHS (1985-2023) Exact-Same-Household Tenure Switchers
# ==============================================================================
cat("[2/4] Replicating US AHS (1985-2023) same-household vs different-household flips...\n")
flips_path <- file.path(PATHS$proj, "intl", "us_ahs", "ahs_same_household_flips.parquet")
T_fl <- read_parquet_dt(flips_path)
CTRL_FL <- "i(units_cat) + rooms + bedrms + i(baths_c) + i(built_c) + lnsf0 + sf_miss + i(usize_c) + condo"

run_flip_spec <- function(dt, sample_lbl, spec_lbl, z_col = "z", extra_ctrl = "") {
  s <- na.omit(dt, cols = c("lnrent", "lnval", "rooms", "bedrms", z_col))
  rhs <- paste0(CTRL_FL, extra_ctrl)
  m_iv <- feols(as.formula(paste0("lnrent ~ ", rhs, " | fe_rv | lnval ~ ", z_col)),
                s, cluster = ~unit, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
  m_fs <- feols(as.formula(paste0("lnval ~ ", z_col, " + ", rhs, " | fe_rv")),
                s, cluster = ~unit, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
  f_st <- (coef(m_fs)[[z_col]] / se(m_fs)[[z_col]])^2
  add_row("US AHS same-household flips", sample_lbl, spec_lbl,
          coef(m_iv)[["fit_lnval"]], se(m_iv)[["fit_lnval"]], nobs(m_iv), extra = f_st)
}

run_flip_spec(T_fl[grp == "same_strict"], "Exact same household (strict)", "Baseline panel IV")
run_flip_spec(T_fl[grp == "same_strict"], "Exact same household (strict)", "Panel IV + residence-duration controls",
              extra_ctrl = " + i(res_c)")
run_flip_spec(T_fl[grp == "same_strict" & sf == TRUE], "Exact same household (strict)", "Single-family homes only")
run_flip_spec(T_fl[same_l == 1L], "Same household (loose)", "Baseline panel IV")
run_flip_spec(T_fl[grp == "different"], "Different household (same unit)", "Baseline panel IV")
run_flip_spec(T_fl[grp == "different" & sf == TRUE], "Different household (same unit)", "Single-family homes only")
rm(T_fl); gc()

# ==============================================================================
# PART 3: Historical Amsterdam (1900-1979) Investor-Dominated Building Auctions
# ==============================================================================
cat("[3/4] Replicating 1900-1979 Amsterdam investor-dominated building auctions...\n")
ams_dir <- file.path(PATHS$raw, "worldwide_rent_price_20261113", "raw", "RP258",
                     "extracted", "ForReplication", "data")
a_ams <- fread(file.path(ams_dir, "DataAmsterdamInput.csv"), showProgress = FALSE)
setnames(a_ams, make.unique(names(a_ams)))
a_ams <- a_ams[Plaats == "Amsterdam" & Y >= 1900 & Y <= 1979 &
               (is.na(`Dubbele invoer`) | `Dubbele invoer` == "") &
               !is.na(PropID2) & PropID2 != ""]
a_ams[, `:=`(
  year     = as.integer(Y),
  street   = fifelse(!is.na(StraatMod) & StraatMod != "", as.character(StraatMod), as.character(Straat)),
  type_cl  = trimws(as.character(Type)),
  p_raw    = suppressWarnings(as.numeric(Price)),
  r_raw    = suppressWarnings(as.numeric(Huur)),
  erfpacht = (!is.na(suppressWarnings(as.numeric(Erfpacht))) & suppressWarnings(as.numeric(Erfpacht)) == 1),
  priv     = (!is.na(suppressWarnings(as.numeric(Onderhands))) & suppressWarnings(as.numeric(Onderhands)) == 1),
  row_id   = .I
)]
a_ams[, `:=`(
  use   = fifelse(type_cl %in% c("w", "w+"), "w", fifelse(type_cl %in% c("r", "r+"), "r", "unknown")),
  price = fifelse(Taxatie == 0 & Opgehouden == 0 & !is.na(p_raw) & p_raw > 0, p_raw, NA_real_),
  rent  = fifelse(HW == 0 & !is.na(r_raw) & r_raw > 0, r_raw, NA_real_)
)]
a_ams <- a_ams[, .(row_id, PropID2, year, street, use, erfpacht, priv, price, rent)]

sales_pool  <- a_ams[!is.na(price), .(row_z = row_id, PropID2, year_z = year, lpz = log(price))]
leases_pool <- a_ams[!is.na(rent),  .(row_z = row_id, PropID2, year_z = year, lrz = log(rent))]

both_ams <- a_ams[!is.na(price) & !is.na(rent)]
both_ams[, `:=`(lp = log(price), lr = log(rent), dec = year %/% 10L)]
both_ams[, y_yld := lr - lp]
both_ams[, `:=`(
  q_lo = quantile(y_yld, 0.01, na.rm = TRUE),
  q_hi = quantile(y_yld, 0.99, na.rm = TRUE)
), by = dec]
both_ams <- both_ams[y_yld >= q_lo & y_yld <= q_hi]
base_ams <- both_ams[erfpacht == FALSE]

nearest_ams <- function(base_dt, pool_dt, val_col) {
  m <- merge(base_dt[, .(row_id, PropID2, year)], pool_dt, by = "PropID2", allow.cartesian = TRUE)
  m <- m[row_z != row_id & year_z != year]
  m[, gap := abs(year_z - year)]
  setorder(m, row_id, gap, year_z)
  m <- m[!duplicated(row_id)]
  setnames(m, val_col, "z")
  m[, .(row_id, z, year_z, gap)]
}

fit_ams_iv <- function(d_in, dep, x_endog, lbl) {
  d <- copy(d_in[!is.na(get(dep)) & !is.na(get(x_endog)) & !is.na(z)])
  d[, `:=`(
    cell  = paste0(street, "_", year %/% 10L),
    zyear = as.character(as.integer(year_z)),
    yr    = as.character(year)
  )]
  for (it in 1:5) {
    d[, nc := .N, by = cell]
    d[, nz := .N, by = zyear]
    d <- d[nc > 1L & nz > 1L][, c("nc", "nz") := NULL]
  }
  m_iv <- feols(as.formula(paste0(dep, " ~ 1 | cell + yr + zyear | ", x_endog, " ~ z")),
                d, cluster = ~street, notes = FALSE, warn = FALSE)
  ename <- paste0("fit_", x_endog)
  fs_m <- m_iv$iv_first_stage[[x_endog]]
  f_st <- (coef(fs_m)[["z"]] / se(fs_m)[["z"]])^2
  add_row("Amsterdam 1900-1979", "No ground lease", lbl,
          coef(m_iv)[[ename]], se(m_iv)[[ename]], nobs(m_iv), extra = f_st)
}

zp_ams <- nearest_ams(base_ams, sales_pool, "lpz")
zr_ams <- nearest_ams(base_ams, leases_pool, "lrz")

fit_ams_iv(merge(base_ams, zp_ams, by = "row_id"), "lr", "lp", "Forward IV (all properties)")
fit_ams_iv(merge(base_ams[use == "w"], zp_ams, by = "row_id"), "lr", "lp", "Forward IV (residential dwellings only)")
fit_ams_iv(merge(base_ams[priv == FALSE], zp_ams, by = "row_id"), "lr", "lp", "Forward IV (public auctions only)")
fit_ams_iv(merge(base_ams, zr_ams, by = "row_id"), "lp", "lr", "Reverse IV (all properties)")

# Common-sample street x decade 500-draw street-cluster Bayesian bootstrap product
s_comm <- merge(merge(base_ams,
                      zp_ams[, .(row_id, zp = z)], by = "row_id"),
                zr_ams[, .(row_id, zr = z)], by = "row_id")
s_comm[, cell := paste0(street, "_", year %/% 10L)]
s_comm[, nc := .N, by = cell]
s_comm <- s_comm[nc > 1L][, nc := NULL]

fwl_ams <- feols(c(lr, lp, zp, zr) ~ 1 | cell, s_comm, notes = FALSE, warn = FALSE)
ra <- resid(fwl_ams)
lr_r <- ra[, 1L]; lp_r <- ra[, 2L]; zp_r <- ra[, 3L]; zr_r <- ra[, 4L]

# Note: cells are nested inside streets, so street-level exponential weights are constant within cell!
set.seed(20261115L)
st_idx <- collapse::qG(s_comm$street, sort = TRUE)
G_st   <- attr(st_idx, "N.groups")
W_st   <- matrix(rexp(G_st * 500L, rate = 1), nrow = G_st, ncol = 500L)

f_num <- collapse::fsum(zp_r * lr_r, g = st_idx)
f_den <- collapse::fsum(zp_r * lp_r, g = st_idx)
r_num <- collapse::fsum(zr_r * lp_r, g = st_idx)
r_den <- collapse::fsum(zr_r * lr_r, g = st_idx)

bf_draws   <- as.numeric(crossprod(W_st, f_num)) / as.numeric(crossprod(W_st, f_den))
br_draws   <- as.numeric(crossprod(W_st, r_num)) / as.numeric(crossprod(W_st, r_den))
prod_draws <- bf_draws * br_draws

bf0 <- sum(f_num) / sum(f_den)
br0 <- sum(r_num) / sum(r_den)
add_row("Amsterdam 1900-1979", "Common sample (street x decade)", "Forward IV",
        bf0, sd(bf_draws), nrow(s_comm), quantile(bf_draws, 0.025), quantile(bf_draws, 0.975))
add_row("Amsterdam 1900-1979", "Common sample (street x decade)", "Reverse IV",
        br0, sd(br_draws), nrow(s_comm), quantile(br_draws, 0.025), quantile(br_draws, 0.975))
add_row("Amsterdam 1900-1979", "Common sample (street x decade)", "Shared permanent variance (beta_f * beta_r)",
        bf0 * br0, sd(prod_draws), nrow(s_comm), quantile(prod_draws, 0.025), quantile(prod_draws, 0.975),
        extra = uniqueN(s_comm$PropID2))

# ==============================================================================
# PART 4: UK EHS (2013-14) & WAS (Round 7) Buyer-Finance Gradients & Calibration
# ==============================================================================
cat("[4/4] Replicating UK EHS 2013-14 & WAS Round 7 buyer-finance gradients...\n")
ehs_dir <- file.path(PATHS$raw, "uk_ukds", "raw", "ehs_household", "7801_ehs_household_2013-14")
dta_all <- list.files(ehs_dir, pattern = "\\.dta$", recursive = TRUE, full.names = TRUE)
find_dta <- function(stem) dta_all[tolower(tools::file_path_sans_ext(basename(dta_all))) == stem][1L]

ow_dt <- as.data.table(haven::read_dta(find_dta("owner")))
iv_dt <- as.data.table(haven::read_dta(find_dta("interviewfs13")))
ge_dt <- as.data.table(haven::read_dta(find_dta("generalfs13")))

d_ehs <- merge(merge(ge_dt, iv_dt, by = "aacode", suffixes = c("", "_iv")),
               ow_dt, by = "aacode", all.x = TRUE, suffixes = c("", "_own"))
d_ehs[, `:=`(
  ten_lbl = as.character(haven::as_factor(tenure4x)),
  acc_lbl = tolower(as.character(haven::as_factor(accomhh))),
  gor_lbl = as.character(haven::as_factor(GorEHS))
)]
own_e <- d_ehs[grepl("owner", ten_lbl, ignore.case = TRUE)]
own_e[, V := suppressWarnings(as.numeric(PrptVal2))]
own_e <- own_e[!is.na(V) & V >= 20000 & V <= 5e6]
own_e[, `:=`(
  w     = as.numeric(aagfh13),
  lv    = log(V),
  type4 = fifelse(grepl("detached", acc_lbl) & !grepl("semi", acc_lbl), "detached",
          fifelse(grepl("semi", acc_lbl), "semi-detached",
          fifelse(grepl("terrace", acc_lbl), "terraced",
          fifelse(grepl("flat|maisonette|convert|purpose", acc_lbl), "flat", "other"))))
)]
own_e <- own_e[type4 != "other"]
own_e[, beds := as.character(pmin(pmax(fifelse(is.na(as.numeric(NBedsX)), 3, as.numeric(NBedsX)), 1), 6))]
own_e[, cell_h := paste0(gor_lbl, "|", type4, "|", beds)]
own_e[, `:=`(
  cash        = as.numeric(!is.na(OnPaid) & as.numeric(OnPaid) == 1),
  buyyear     = suppressWarnings(as.numeric(Onbyyear)),
  price       = suppressWarnings(as.numeric(Onpurpc)),
  dep_pct     = suppressWarnings(as.numeric(Ondepper)),
  dep_pnd     = suppressWarnings(as.numeric(Ondeppnd)),
  org_mrg     = suppressWarnings(as.numeric(Onorgmrg)),
  higher_rate = as.numeric(!is.na(JOINTINCx) & as.numeric(JOINTINCx) > 2 * 41450)
)]
own_e[is.na(dep_pct) & !is.na(dep_pnd) & !is.na(price) & price > 0, dep_pct := 100 * dep_pnd / price]
own_e[cash == 1, dep_pct := 100]
own_e[!is.na(dep_pct), dep_pct := pmin(pmax(dep_pct, 0), 100)]
own_e[, ltv0 := fifelse(!is.na(price) & price > 0, pmin(pmax(org_mrg / price, 0), 1.2), NA_real_)]
own_e[cash == 1, ltv0 := 0]

for (yv in c("ltv0", "cash", "higher_rate")) {
  sub_e <- own_e[!is.na(get(yv)) & !is.na(lv) & !is.na(w) & w > 0]
  me <- feols(as.formula(paste0(yv, " ~ lv | cell_h")), sub_e, weights = ~w, vcov = "hetero", notes = FALSE, warn = FALSE)
  add_row("UK buyer finance", "EHS 2013-14 (all owners)", paste0("Gradient of ", yv, " on log value"),
          coef(me)[["lv"]], se(me)[["lv"]], nobs(me), extra = weighted.mean(sub_e[[yv]], sub_e$w))
}

# WAS Round 7 recent buyers
was_path <- file.path(PATHS$raw, "uk_ukds", "raw", "was", "7215_was_w1-5_r5-8",
                      "extracted_stata", "UKDA-7215-stata", "stata", "stata13_se",
                      "was_round_7_hhold_eul_march_2022.dta")
w_dt <- as.data.table(haven::read_dta(
  was_path,
  col_select = c("hvaluer7_i", "hpricer7", "HMortGR7", "DVTotGIRR7", "R7xshhwgt",
                 "HBedrmr7", "numadultr7", "ten1r7", "accomr7", "hsetyper7", "gorr7")
))
w_dt[, `:=`(
  gor_lbl  = as.character(haven::as_factor(gorr7)),
  ten_lbl  = as.character(haven::as_factor(ten1r7)),
  acc_lbl  = as.character(haven::as_factor(accomr7)),
  hse_lbl  = as.character(haven::as_factor(hsetyper7))
)]
w_dt <- w_dt[gor_lbl != "Scotland"]
w_dt[, `:=`(
  V     = suppressWarnings(as.numeric(hvaluer7_i)),
  P_paid = suppressWarnings(as.numeric(hpricer7)),
  w     = as.numeric(R7xshhwgt),
  type4 = fifelse(grepl("^Flat", acc_lbl), "flat", tolower(sub(" .*$", "", hse_lbl)))
)]
w_dt <- w_dt[ten_lbl %in% c("Own it outright", "Buying with mortgage") & !is.na(V) & V > 10000 &
             type4 %in% c("flat", "detached", "semi-detached", "terraced")]
w_dt[, `:=`(
  beds        = as.character(pmin(pmax(as.integer(HBedrmr7), 1L), 6L)),
  lv          = log(V),
  outright    = as.numeric(ten_lbl == "Own it outright"),
  ltv         = pmin(pmax(suppressWarnings(as.numeric(HMortGR7)) / V, 0), 1.5),
  higher_rate = as.numeric(as.numeric(DVTotGIRR7) / pmax(as.numeric(numadultr7), 1) > 50000)
)]
w_dt[, cell_h := paste0(gor_lbl, "|", type4, "|", beds)]
w_rec <- w_dt[!is.na(P_paid) & (P_paid / V >= 0.8) & (P_paid / V <= 1.25)]
for (yv in c("ltv", "outright", "higher_rate")) {
  sub_w <- w_rec[!is.na(get(yv)) & !is.na(lv) & !is.na(w) & w > 0]
  mw <- feols(as.formula(paste0(yv, " ~ lv | cell_h")), sub_w, weights = ~w, vcov = "hetero", notes = FALSE, warn = FALSE)
  add_row("UK buyer finance", "WAS Round 7 (recent buyers)", paste0("Gradient of ", yv, " on log value"),
          coef(mw)[["lv"]], se(mw)[["lv"]], nobs(mw), extra = weighted.mean(sub_w[[yv]], sub_w$w))
}

# Cost-of-capital calibration at u = 5%, d_ltv = -0.16, d_high = 0.10
r_m <- 0.025; LTV_bar <- 0.45; tau_bar <- 0.20; d_ltv <- -0.16; d_high <- 0.10; u_bar <- 0.05
for (re_item in list(list(0.01, "1.0% savings benchmark"),
                     list(0.025, "2.5% gilt benchmark"),
                     list(0.045, "4.5% portfolio benchmark"))) {
  re <- re_item[[1L]]
  d_cost <- d_ltv * (r_m - re * (1 - tau_bar)) + LTV_bar * 0.03 * d_ltv + (1 - LTV_bar) * re * (-0.2) * d_high
  dlu <- log((u_bar + d_cost) / u_bar)
  add_row("UK buyer finance calibration", "u = 5%, dLTV = -0.16", re_item[[2L]],
          dlu / -0.592, NA_real_, NA_integer_, extra = 100 * d_cost)
}

intl_dt <- rbindlist(out_rows)
fwrite(intl_dt, file.path(PATHS$out, "intl_survey_mechanisms_R.csv"))
cat(sprintf("=== Finished 18_mechanisms_intl_surveys.R cleanly in %.2fs ===\n",
            (proc.time() - t0_all)[["elapsed"]]))
