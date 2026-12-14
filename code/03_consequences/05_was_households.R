# ==============================================================================
# 05_was_households.R
# Owners' housing consumption across households: Wealth and Assets Survey R7.
# Ported from 05_was_households.py.
#
# Outputs (in out/consequences/):
#   Z_was_households.csv
#   Z_was_households_summary.csv
#   Z_was_owner_renter.csv
#   Z_was_finance.csv
# ==============================================================================

source("code/03_consequences/00_consequences_helpers.R")

W_DIR <- file.path(PATHS$raw, "uk_ukds/raw/was/7215_was_w1-5_r5-8/extracted_stata/UKDA-7215-stata/stata/stata13_se")
NUM <- c("hvaluer7_i", "hpricer7", "HMortGR7", "DVTotinc_bhcR7", "DVTotGIRR7",
         "netequincann_BHCR7", "TotWlthR7", "HPropWR7", "R7xshhwgt",
         "dvrentpaidr7_i", "HBedrmr7", "numadultr7")
CAT <- c("ten1r7", "accomr7", "hsetyper7", "flttypr7", "gorr7",
         "hhownr7", "HRPDVAge8r7", "rentexpprr7")

raw_tbl <- haven::read_dta(file.path(W_DIR, "was_round_7_hhold_eul_march_2022.dta"),
                           col_select = c(NUM, CAT))
d <- as.data.table(raw_tbl)
for (col in CAT) {
  v <- as.character(haven::as_factor(d[[col]]))
  v[is.na(v)] <- "nan"
  set(d, j = col, value = v)
}
for (col in NUM) {
  set(d, j = col, value = suppressWarnings(as.numeric(d[[col]])))
}

d <- d[gorr7 != "Scotland"]
d[, `:=`(
  V        = hvaluer7_i,
  w        = R7xshhwgt,
  type4    = ifelse(startsWith(accomr7, "Flat"), "flat", tolower(sub(" .*", "", hsetyper7))),
  beds     = ifelse(is.na(HBedrmr7), "<NA>", as.character(as.integer(pmin(pmax(HBedrmr7, 1), 6)))),
  own_flag = ten1r7 %in% c("Own it outright", "Buying with mortgage"),
  outright = as.numeric(ten1r7 == "Own it outright")
)]
d[!(type4 %in% c("flat", "detached", "semi-detached", "terraced")), type4 := NA_character_]

own <- copy(d[own_flag & !is.na(V) & V > 10000 & !is.na(type4)])
cat(sprintf("owners E&W with value %d weighted %.0f\n", nrow(own), sum(own$w)))

own[, lv := log(V)]
own[, cell_c := paste0(gorr7, "|", type4)]
own[, cell_h := paste0(cell_c, "|", beds)]
own[, lv_c := sum(lv * w) / sum(w), by = cell_c]
own[, lv_h := sum(lv * w) / sum(w), by = cell_h]
own[, resid := lv - lv_h]
cat(sprintf("within-cell SD of ln value: %.3f\n", sqrt(sum(own$resid^2 * own$w) / sum(own$w))))

own[, `:=`(
  W      = V,
  RE_c   = exp(lv_c),
  RE_h   = exp(lv_h),
  R_0.41 = exp(lv_h) * exp(0.41 * resid),
  R_0.6  = exp(lv_h) * exp(0.6  * resid),
  R_0.75 = exp(lv_h) * exp(0.75 * resid)
)]

rules <- c("W", "RE_c", "RE_h", "R_0.41", "R_0.6", "R_0.75")
tot   <- sum(own$W * own$w) / sum(own$w)
for (r in rules) {
  set(own, j = r, value = own[[r]] * tot / (sum(own[[r]] * own$w) / sum(own$w)))
}

w_deciles <- function(x, w) {
  o  <- order(x)
  cw <- cumsum(w[o]) / sum(w)
  qs <- vapply(seq(0.1, 0.9, by = 0.1), function(q) {
    idx <- findInterval(q, cw, left.open = TRUE) + 1L
    x[o[min(idx, length(x))]]
  }, numeric(1L))
  findInterval(x, qs, left.open = TRUE) + 1L
}

sort_specs <- list(
  list(by = "equivalised income (BHC)", col = "netequincann_BHCR7"),
  list(by = "gross income",             col = "DVTotGIRR7"),
  list(by = "total wealth",             col = "TotWlthR7"),
  list(by = "home value",               col = "V")
)

rows_list <- list()
summ_list <- list()

for (sp in sort_specs) {
  z <- copy(own[!is.na(get(sp$col))])
  z[, dec := w_deciles(get(sp$col), w)]
  tot_W <- sum(z$W * z$w)

  t_dt <- z[, {
    res <- list(
      households_w = sum(w),
      mean_sortvar = sum(get(sp$col) * w) / sum(w),
      mean_value   = sum(V * w) / sum(w)
    )
    for (r in rules) res[[paste0("share_", r)]] <- sum(get(r) * w) / tot_W
    res
  }, by = dec]
  setorder(t_dt, dec)

  for (r in c("RE_c", "RE_h", "R_0.41", "R_0.75")) {
    t_dt[, paste0("W_over_", r) := share_W / get(paste0("share_", r))]
  }
  t_dt[, by := sp$by]
  rows_list[[length(rows_list) + 1L]] <- t_dt

  n_dec <- nrow(t_dt)
  s_row <- data.table(
    by                       = sp$by,
    N                        = nrow(z),
    top_over_bottom_W        = t_dt$share_W[n_dec]      / t_dt$share_W[1L],
    top_over_bottom_RE_c     = t_dt$share_RE_c[n_dec]   / t_dt$share_RE_c[1L],
    top_over_bottom_RE_h     = t_dt$share_RE_h[n_dec]   / t_dt$share_RE_h[1L],
    top_over_bottom_R041     = t_dt$share_R_0.41[n_dec] / t_dt$share_R_0.41[1L],
    W_over_REh_top           = t_dt$W_over_RE_h[n_dec],
    W_over_REh_bottom        = t_dt$W_over_RE_h[1L],
    misalloc_W_vs_REh        = 0.5 * sum(abs(z$W - z$RE_h) * z$w) / tot_W,
    misalloc_between_deciles = 0.5 * sum(abs(t_dt$share_W - t_dt$share_RE_h)),
    misalloc_W_vs_REc        = 0.5 * sum(abs(z$W - z$RE_c) * z$w) / tot_W,
    gini_W                   = weighted_gini(z$W,      z$w),
    gini_RE_c                = weighted_gini(z$RE_c,   z$w),
    gini_RE_h                = weighted_gini(z$RE_h,   z$w),
    gini_R041                = weighted_gini(z$R_0.41, z$w)
  )
  summ_list[[length(summ_list) + 1L]] <- s_row
}

R_dt <- rbindlist(rows_list)
S_dt <- rbindlist(summ_list)
write_cons_csv(R_dt, "Z_was_households.csv")
write_cons_csv(S_dt, "Z_was_households_summary.csv")

# Owner-renter comparison by equivalised income decile
rent <- copy(d[ten1r7 == "Rent it" & !is.na(type4)])
rent[, R_paid := dvrentpaidr7_i]
rent <- rent[!is.na(R_paid) & R_paid >= 1000 & R_paid <= 200000]

u_own <- ifelse(own$type4 == "flat", 0.055, 0.045)
all_dt <- rbindlist(list(
  own[, .(w, netequincann_BHCR7, tenure = "owner",
          C_W = W * u_own, C_REh = RE_h * u_own, C_R = R_0.41 * u_own)],
  rent[, .(w, netequincann_BHCR7, tenure = "renter",
           C_W = R_paid, C_REh = R_paid, C_R = R_paid)]
))
all_dt <- all_dt[!is.na(netequincann_BHCR7)]
all_dt[, dec := w_deciles(netequincann_BHCR7, w)]

cmp_dt <- all_dt[, .(
  owner_share_of_households      = sum(w[tenure == "owner"]) / sum(w),
  housing_consumption_W_per_hh   = sum(C_W * w)   / sum(w),
  housing_consumption_REh_per_hh = sum(C_REh * w) / sum(w),
  housing_consumption_R041_per_hh = sum(C_R * w)  / sum(w)
), by = dec]
setorder(cmp_dt, dec)
cmp_dt[, ratio_W_to_REh := housing_consumption_W_per_hh / housing_consumption_REh_per_hh]
write_cons_csv(cmp_dt, "Z_was_owner_renter.csv")

# (B) Buyer finance within market
own[, `:=`(
  ltv              = pmin(pmax(HMortGR7 / V, 0), 1.5),
  linc             = log(pmax(DVTotGIRR7, 1000)),
  higher_rate      = as.numeric(DVTotGIRR7 / pmax(numadultr7, 1) > 50000),
  price_near_value = !is.na(hpricer7) & (hpricer7 / V >= 0.8) & (hpricer7 / V <= 1.25)
)]

fin_list <- list()
for (sp in list(
  list(samp = "all owners",                                              z = own),
  list(samp = "recent-ish buyers (price paid within 20 percent of value)", z = own[price_near_value == TRUE]),
  list(samp = "mortgaged owners",                                        z = own[outright == 0])
)) {
  for (ycol in c("outright", "ltv", "linc", "higher_rate")) {
    if (startsWith(sp$samp, "mortgaged") && ycol == "outright") next
    zsub <- sp$z[!is.na(get(ycol))]
    m <- fixest::feols(as.formula(paste0(ycol, " ~ lv | cell_h")),
                       data = zsub, weights = ~w, vcov = "hetero",
                       notes = FALSE, warn = FALSE)
    fin_list[[length(fin_list) + 1L]] <- data.table(
      sample                        = sp$samp,
      outcome                       = ycol,
      slope_per_log_point_of_value  = unname(coef(m)["lv"]),
      se                            = unname(se(m)["lv"]),
      N                             = as.integer(nobs(m)),
      mean                          = sum(zsub[[ycol]] * zsub$w) / sum(zsub$w)
    )
  }
}
F_dt <- rbindlist(fin_list)
write_cons_csv(F_dt, "Z_was_finance.csv")

print(S_dt)
print(F_dt)
