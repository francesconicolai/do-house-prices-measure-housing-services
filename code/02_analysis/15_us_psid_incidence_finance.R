# ==============================================================================
# 15_us_psid_incidence_finance.R
# US Household-Level Wealth/Income Incidence and Mortgage-Finance Check
# (PSID 2017-2023).
# Port of 15_us_psid_incidence_finance.py
#
# Inputs:
#   D:/Housing Data/us_psid/psid_wealth_finance_2017_2023.parquet
# Outputs:
#   out/upstream/Z_psid_mortgage_finance.csv
#   out/upstream/Z_psid_household_incidence.csv
# ==============================================================================

source("code/00_config.R")
source("code/lib/helpers.R")

pq_path <- file.path(PATHS$raw, "us_psid", "psid_wealth_finance_2017_2023.parquet")
if (!file.exists(pq_path)) stop("Missing PSID panel parquet: ", pq_path)

p <- as.data.table(arrow::read_parquet(pq_path))

weighted_quantiles_np <- function(values, weights, q_probs) {
  m <- is.finite(values) & is.finite(weights) & (weights > 0)
  v <- values[m]; w <- weights[m]
  ord <- order(v)
  v <- v[ord]; w <- w[ord]
  cdf <- cumsum(w) / sum(w)
  approx(x = cdf, y = v, xout = q_probs, rule = 2, ties = "ordered")$y
}

# ==============================================================================
# PART A: Mortgage-Finance, Carrying Costs, & Buyer-Sorting Gradients
# ==============================================================================
own <- copy(p[
  tenure == 1 & house_val >= 10000 &
  annual_rent_hyp >= 1200 & annual_rent_hyp <= 250000 &
  !is.na(state) & state > 0 & state < 98
])
setorder(own, pid, wave)

own[, `:=`(
  lag_wave    = shift(wave, 1L),
  lag_val     = shift(house_val, 1L),
  ln_p        = log(house_val),
  ln_r        = log(annual_rent_hyp),
  ln_yield    = log(annual_rent_hyp) - log(house_val),
  ln_inc      = ifelse(!is.na(fam_inc) & fam_inc > 0, log(fam_inc), NA_real_),
  asinh_w1    = asinh(wealth1 / 1e5),
  asinh_w2    = asinh(wealth2 / 1e5),
  tax_rate_pp = tax_rate * 100,
  ins_rate_pp = ins_rate * 100,
  cell        = paste0(as.integer(state), "_", as.integer(wave))
), by = pid]

own[, ln_p_lag := ifelse(!is.na(lag_wave) & (wave - lag_wave == 2L) & !is.na(moved) & moved == 5,
                         log(lag_val), NA_real_)]

own[, .nc := .N, by = cell]
own <- own[.nc >= 2L][, .nc := NULL]

outcomes <- list(
  list(label = "log(Rent) [headline beta]",           ycol = "ln_r",        df = own),
  list(label = "log(Rent/Price yield)",               ycol = "ln_yield",    df = own),
  list(label = "Outright owner (no mortgage)",        ycol = "outright",    df = own),
  list(label = "LTV (all owners)",                    ycol = "ltv",         df = own),
  list(label = "LTV (mortgaged owners only)",         ycol = "ltv",         df = own[mortgaged == 1]),
  list(label = "Mortgage interest rate (pp)",         ycol = "mort1_rate",  df = own[mortgaged == 1]),
  list(label = "Property tax rate (tax/P, pp)",       ycol = "tax_rate_pp", df = own),
  list(label = "Insurance rate (ins/P, pp)",          ycol = "ins_rate_pp", df = own),
  list(label = "log(Family income)",                  ycol = "ln_inc",      df = own),
  list(label = "asinh(Non-housing wealth / $100k)",   ycol = "asinh_w1",    df = own),
  list(label = "Reference person age (years)",        ycol = "age",         df = own)
)

fin_rows <- list()
for (oc in outcomes) {
  sub <- copy(oc$df[!is.na(get(oc$ycol)) & !is.na(ln_p) & !is.na(cell) & !is.na(pid)])
  sub[, `:=`(y_dm = get(oc$ycol) - mean(get(oc$ycol)),
             x_dm = ln_p - mean(ln_p)), by = cell]
  m_ols <- feols(y_dm ~ x_dm - 1, data = sub, cluster = ~pid, notes = FALSE)

  sub_iv <- copy(sub[!is.na(ln_p_lag)])
  sub_iv[, .nc := .N, by = cell]
  sub_iv <- sub_iv[.nc >= 2L][, .nc := NULL]
  sub_iv[, `:=`(y_dm = get(oc$ycol) - mean(get(oc$ycol)),
                x_dm = ln_p - mean(ln_p),
                z_dm = ln_p_lag - mean(ln_p_lag)), by = cell]
  fs <- feols(x_dm ~ z_dm - 1, data = sub_iv, cluster = ~pid, notes = FALSE)
  sub_iv[, x_hat := fitted(fs)]
  iv <- feols(y_dm ~ x_hat - 1, data = sub_iv, cluster = ~pid, notes = FALSE)

  fin_rows[[length(fin_rows) + 1L]] <- data.table(
    outcome  = oc$label,
    mean     = round(mean(sub[[oc$ycol]]), 4),
    ols_coef = round(unname(coef(m_ols)["x_dm"]), 4),
    ols_se   = round(unname(se(m_ols)["x_dm"]), 4),
    ols_N    = as.integer(nrow(sub)),
    iv_coef  = round(unname(coef(iv)["x_hat"]), 4),
    iv_se    = round(unname(se(iv)["x_hat"]), 4),
    iv_N     = as.integer(nrow(sub_iv))
  )
}

# Horse race: rooms only vs. full finance + carrying costs + income + wealth + age
ctrl_cols <- c("rooms", "outright", "ltv", "tax_rate", "ins_rate", "ln_inc", "asinh_w1", "age")
need_hr   <- c("ln_r", "ln_p", "ln_p_lag", ctrl_cols)
hr <- copy(own[complete.cases(own[, ..need_hr])])
hr[, .nc := .N, by = cell]
hr <- hr[.nc >= 2L][, .nc := NULL]
for (cc in need_hr) hr[, paste0(cc, "_dm") := get(cc) - mean(get(cc)), by = cell]

fs0 <- feols(ln_p_dm ~ ln_p_lag_dm + rooms_dm - 1, data = hr, cluster = ~pid, notes = FALSE)
hr[, xhat0 := fitted(fs0)]
iv0 <- feols(ln_r_dm ~ xhat0 + rooms_dm - 1, data = hr, cluster = ~pid, notes = FALSE)

rhs_ctrl <- paste(paste0(ctrl_cols, "_dm"), collapse = " + ")
fs1 <- feols(as.formula(paste0("ln_p_dm ~ ln_p_lag_dm + ", rhs_ctrl, " - 1")),
             data = hr, cluster = ~pid, notes = FALSE)
hr[, xhat1 := fitted(fs1)]
iv1 <- feols(as.formula(paste0("ln_r_dm ~ xhat1 + ", rhs_ctrl, " - 1")),
             data = hr, cluster = ~pid, notes = FALSE)

fin_rows[[length(fin_rows) + 1L]] <- data.table(
  outcome = "Common-sample IV: rooms only", mean = NA_real_,
  ols_coef = NA_real_, ols_se = NA_real_, ols_N = as.integer(nrow(hr)),
  iv_coef = round(unname(coef(iv0)["xhat0"]), 4),
  iv_se   = round(unname(se(iv0)["xhat0"]), 4),
  iv_N    = as.integer(nrow(hr))
)
fin_rows[[length(fin_rows) + 1L]] <- data.table(
  outcome = "Common-sample IV: +finance, tax/ins, inc, wealth, age", mean = NA_real_,
  ols_coef = NA_real_, ols_se = NA_real_, ols_N = as.integer(nrow(hr)),
  iv_coef = round(unname(coef(iv1)["xhat1"]), 4),
  iv_se   = round(unname(se(iv1)["xhat1"]), 4),
  iv_N    = as.integer(nrow(hr))
)

fin_dt <- rbindlist(fin_rows, use.names = TRUE)
out_up <- file.path(PATHS$out, "upstream")
dir.create(out_up, recursive = TRUE, showWarnings = FALSE)
fwrite(fin_dt, file.path(out_up, "Z_psid_mortgage_finance.csv"))

# ==============================================================================
# PART B: US Household Housing-Consumption Incidence by Income & Wealth Deciles
# ==============================================================================
rent_df <- copy(p[
  tenure == 5 & annual_rent_paid >= 1200 & annual_rent_paid <= 200000 &
  !is.na(rooms) & !is.na(state) & state > 0 & state < 98
])
rent_df[, `:=`(
  ln_rp     = log(annual_rent_paid),
  rooms_cap = factor(as.integer(pmin(pmax(rooms, 1), 10))),
  state_str = factor(as.character(as.integer(state))),
  wave_str  = factor(as.character(as.integer(wave)))
)]
hed_fit <- lm(ln_rp ~ rooms_cap + state_str + wave_str, data = rent_df)

inc_df <- copy(own[!is.na(weight) & weight > 0])
med_rooms <- median(own$rooms, na.rm = TRUE)
inc_df[, `:=`(
  rooms_cap = factor(as.integer(pmin(pmax(ifelse(is.na(rooms), med_rooms, rooms), 1), 10)),
                     levels = levels(rent_df$rooms_cap)),
  state_str = factor(as.character(as.integer(state)), levels = levels(rent_df$state_str)),
  wave_str  = factor(as.character(as.integer(wave)),  levels = levels(rent_df$wave_str))
)]
inc_df <- inc_df[!is.na(state_str)]
inc_df[, hed_rent := exp(predict(hed_fit, newdata = inc_df))]

for (col in c("house_val", "annual_rent_hyp", "hed_rent")) {
  inc_df[, paste0("norm_", col) := get(col) / weighted.mean(get(col), weight), by = wave]
}

inc_rows <- list()
for (spec in list(list(lbl = "Income decile (fam_inc)", col = "fam_inc"),
                  list(lbl = "Net worth decile (WEALTH2)", col = "wealth2"))) {
  sub <- copy(inc_df[!is.na(get(spec$col)) & !is.na(weight) &
                     !is.na(norm_house_val) & !is.na(norm_annual_rent_hyp) & !is.na(norm_hed_rent)])
  sub[, decile := {
    edges <- weighted_quantiles_np(get(spec$col), weight, seq(0, 1, length.out = 11L))
    edges[1L] <- edges[1L] - 1.0
    edges[length(edges)] <- edges[length(edges)] + 1.0
    findInterval(get(spec$col), edges[-c(1L, length(edges))], left.open = FALSE) + 1L
  }, by = wave]

  tot_val <- sum(sub$norm_house_val * sub$weight)
  tot_re  <- sum(sub$norm_annual_rent_hyp * sub$weight)
  tot_hed <- sum(sub$norm_hed_rent * sub$weight)

  for (dec in 1:10) {
    g <- sub[decile == dec]
    s_val <- 100 * sum(g$norm_house_val * g$weight) / tot_val
    s_re  <- 100 * sum(g$norm_annual_rent_hyp * g$weight) / tot_re
    s_hed <- 100 * sum(g$norm_hed_rent * g$weight) / tot_hed
    inc_rows[[length(inc_rows) + 1L]] <- data.table(
      ranking              = spec$lbl,
      decile               = as.integer(dec),
      N                    = as.integer(nrow(g)),
      share_value_prop_pct = round(s_val, 3),
      share_owner_re_pct   = round(s_re, 3),
      share_hedonic_pct    = round(s_hed, 3),
      diff_re_minus_val_pp = round(s_re - s_val, 3),
      diff_hed_minus_val_pp = round(s_hed - s_val, 3)
    )
  }
}

inc_dt <- rbindlist(inc_rows, use.names = TRUE)
fwrite(inc_dt, file.path(out_up, "Z_psid_household_incidence.csv"))
print(fin_dt)
print(inc_dt[decile %in% c(1L, 10L)])
