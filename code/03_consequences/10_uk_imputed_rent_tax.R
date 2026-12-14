# ==============================================================================
# 10_uk_imputed_rent_tax.R
# Taxing owners' imputed rent in the UK (Schedule A, abolished 1963):
# who would pay, by base. WAS round 7.
# Port of 10_uk_imputed_rent_tax.py (incorporating top_uk_council_tax.load())
#
# Outputs:
#   out/consequences/Z_uk_imputed_rent_tax_deciles.csv
#   out/consequences/Z_uk_imputed_rent_tax_summary.csv
# ==============================================================================

source("code/03_consequences/00_consequences_helpers.R")

W_DIR <- file.path(PATHS$raw, "uk_ukds", "raw", "was", "7215_was_w1-5_r5-8",
                   "extracted_stata", "UKDA-7215-stata", "stata", "stata13_se")
INCOME_COLS <- c("DVGIEmpR7", "DVGISER7", "DVGiPPenR7", "dvnipenamtannualr7_i",
                 "DVGrsRentAmtAnnualR7", "DVGIINVR7")

# Exact Python-matching weighted deciles
was_deciles <- function(x, w) {
  ord <- order(x)
  cw  <- cumsum(w[ord]) / sum(w)
  qs  <- seq(0.1, 0.9, by = 0.1)
  cuts <- vapply(qs, function(q) {
    idx <- which(cw >= q)[1L]
    if (is.na(idx)) idx <- length(ord)
    x[ord][idx]
  }, numeric(1L))
  findInterval(x, cuts) + 1L
}

# Rest-of-UK 2019-20 income tax schedule
income_tax <- function(y) {
  y <- as.numeric(y)
  allowance <- pmax(12500 - pmax(y - 100000, 0) / 2, 0)
  t <- pmax(y - allowance, 0)
  0.20 * pmin(t, 37500) +
    0.40 * pmax(pmin(t, 150000) - 37500, 0) +
    0.45 * pmax(t - 150000, 0)
}

# ---- Load WAS Round 7 households (matching top_uk_council_tax.load()) --------
f7 <- file.path(W_DIR, "was_round_7_hhold_eul_march_2022.dta")
cols7 <- c("CASER7", "CASER6", "hvaluer7_i", "R7xshhwgt", "HBedrmr7",
           "netequincann_BHCR7", "DVTotGIRR7", "dvctaxamtannualr7", "numadultr7",
           "ten1r7", "accomr7", "hsetyper7", "gorr7")
d <- as.data.table(haven::read_dta(f7, col_select = tidyselect::all_of(cols7)))

for (cc in c("ten1r7", "accomr7", "hsetyper7", "gorr7")) {
  set(d, j = cc, value = as.character(haven::as_factor(d[[cc]])))
}

d <- d[gorr7 != "Scotland" & ten1r7 %in% c("Own it outright", "Buying with mortgage")]
d[, `:=`(
  CASER7 = as.numeric(CASER7),
  V      = as.numeric(hvaluer7_i),
  w      = as.numeric(R7xshhwgt),
  type4  = ifelse(
    startsWith(as.character(accomr7), "Flat"),
    "flat",
    tolower(sub(" .*$", "", as.character(hsetyper7)))
  )
)]
d <- d[!is.na(V) & V > 10000 & type4 %in% c("detached", "semi-detached", "terraced", "flat")]

beds_clip <- pmin(pmax(as.integer(d$HBedrmr7), 1L), 6L)
d[, cell  := paste0(gorr7, "|", type4, "|", ifelse(is.na(beds_clip), "<NA>", as.character(beds_clip)))]
d[, lv    := log(V)]
d[, lv_h  := weighted.mean(lv, w), by = cell]
d[, resid := lv - lv_h]
d[, house := ifelse(type4 == "flat", "flat", "house")]
d[, W     := V * ifelse(type4 == "flat", 0.055, 0.045)]

centre <- weighted.mean(d$lv_h, d$w)
shapes <- list(
  "R_0.41" = exp(d$lv_h + 0.41 * d$resid),
  "R_0.75" = exp(d$lv_h + 0.75 * d$resid),
  "R_mix"  = exp(0.75 * (d$lv_h - centre) + 0.41 * d$resid)
)
for (nm in names(shapes)) {
  d[, .sh := shapes[[nm]]]
  d[, .sc := weighted.mean(W, w) / weighted.mean(.sh, w), by = house]
  d[, (nm) := .sh * .sc]
}
d[, c(".sh", ".sc") := NULL]

d[, `:=`(
  income = as.numeric(DVTotGIRR7),
  eqinc  = as.numeric(netequincann_BHCR7)
)]

# ---- Load WAS Round 7 person-level income for HRP and partner ----------------
fp7 <- file.path(W_DIR, "was_round_7_person_eul_june_2022.dta")
p <- as.data.table(haven::read_dta(
  fp7,
  col_select = tidyselect::all_of(c("CASER7", "personr7", "dvhrpnumr7", "partnor7", INCOME_COLS))
))
for (cc in c("CASER7", "personr7", "dvhrpnumr7", "partnor7")) {
  set(p, j = cc, value = as.numeric(p[[cc]]))
}
for (cc in INCOME_COLS) {
  v <- as.numeric(p[[cc]])
  v[is.na(v) | v < 0] <- 0
  set(p, j = cc, value = v)
}
p[, inc := rowSums(.SD), .SDcols = INCOME_COLS]

hrp <- p[personr7 == dvhrpnumr7, .(CASER7, personr7, partnor7, inc_hrp = inc)]
partner <- p[, .(CASER7, partnor7 = personr7, inc_partner = inc)]
hrp <- merge(hrp, partner, by = c("CASER7", "partnor7"), all.x = TRUE, sort = FALSE)

d <- merge(d, hrp[, .(CASER7, inc_hrp, inc_partner)], by = "CASER7", all.x = TRUE, sort = FALSE)
d <- d[!is.na(inc_hrp)]
couple <- !is.na(d$inc_partner)
cat(sprintf("owner households %d couples %.3f\n", nrow(d), mean(couple)))

# ---- Simulate Schedule A extra tax -------------------------------------------
rules <- c("W", "R_0.41", "R_0.75", "R_mix")
cost_specs <- list(
  list(label = "20% of rent",   keep = 0.8),
  list(label = "2.5/6 of rent", keep = 1 - 2.5 / 6)
)

dec_rows  <- list()
summ_rows <- list()

inc_partner_0 <- ifelse(is.na(d$inc_partner), 0, d$inc_partner)
share_hrp     <- ifelse(couple, 0.5, 1.0)
base_tax_hrp  <- income_tax(d$inc_hrp)
base_tax_prt  <- income_tax(inc_partner_0)

for (cs in cost_specs) {
  for (nm in rules) {
    net <- cs$keep * d[[nm]]
    extra <- (income_tax(d$inc_hrp + share_hrp * net) - base_tax_hrp) +
             ifelse(couple, income_tax(inc_partner_0 + 0.5 * net) - base_tax_prt, 0)
    d[, .extra := extra]
    total_rev <- sum(extra * d$w)

    for (by_spec in list(c("equivalised income (BHC)", "eqinc"), c("home value", "V"))) {
      by_lbl  <- by_spec[1L]
      sortcol <- by_spec[2L]
      z <- copy(d[!is.na(get(sortcol))])
      z[, dec := was_deciles(get(sortcol), w)]
      tot_z <- sum(z$.extra * z$w)

      agg <- z[, .(
        mean_extra_tax       = weighted.mean(.extra, w),
        share                = sum(.extra * w) / tot_z,
        extra_tax_per_income = sum(.extra * w) / sum(pmax(income, 1) * w)
      ), by = dec][order(dec)]

      for (i in seq_len(nrow(agg))) {
        dec_rows[[length(dec_rows) + 1L]] <- data.table(
          costs                = cs$label,
          rule                 = nm,
          by                   = by_lbl,
          decile               = as.integer(agg$dec[i]),
          mean_extra_tax       = agg$mean_extra_tax[i],
          share                = agg$share[i],
          extra_tax_per_income = agg$extra_tax_per_income[i]
        )
      }

      summ_rows[[length(summ_rows) + 1L]] <- data.table(
        costs             = cs$label,
        rule              = nm,
        by                = by_lbl,
        revenue_gbp_bn    = total_rev / 1e9,
        mean_extra_tax    = total_rev / sum(d$w),
        top_decile_share  = agg$share[nrow(agg)],
        bottom_half_share = sum(agg$share[1:5]),
        top_mean          = agg$mean_extra_tax[nrow(agg)],
        bottom_mean       = agg$mean_extra_tax[1L],
        top_over_bottom   = agg$mean_extra_tax[nrow(agg)] / agg$mean_extra_tax[1L]
      )
    }
  }
}

dec_dt  <- rbindlist(dec_rows,  use.names = TRUE)
summ_dt <- rbindlist(summ_rows, use.names = TRUE)
write_cons_csv(dec_dt,  "Z_uk_imputed_rent_tax_deciles.csv")
write_cons_csv(summ_dt, "Z_uk_imputed_rent_tax_summary.csv")
print(summ_dt[, .(costs, rule, by, rev = round(revenue_gbp_bn, 3),
                  top_sh = round(top_decile_share, 3), bot50_sh = round(bottom_half_share, 3))])
