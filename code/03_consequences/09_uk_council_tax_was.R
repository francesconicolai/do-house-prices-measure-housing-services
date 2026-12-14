# ==============================================================================
# 09_uk_council_tax_was.R
# Actual council tax bills against value, market rent and income:
# owner households, England and Wales (WAS round 7).
# Port of 09_uk_council_tax_was.py
#
# Outputs:
#   out/consequences/05_uk_ct_elasticities.csv
#   out/consequences/05_uk_ct_deciles.csv
#   out/consequences/05_uk_ct_surcharge.csv
# ==============================================================================

source("code/03_consequences/00_consequences_helpers.R")

W_DIR <- file.path(PATHS$raw, "uk_ukds", "raw", "was", "7215_was_w1-5_r5-8",
                   "extracted_stata", "UKDA-7215-stata", "stata", "stata13_se")
HVCTS <- list(
  c(2000000, 2500),
  c(2500000, 3500),
  c(3500000, 5000),
  c(5000000, 7500)
)

# Exact Python-matching weighted deciles (ties assigned by cutoff interval)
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

# ---- Load WAS Round 7 & Round 6 ----------------------------------------------
f7 <- file.path(W_DIR, "was_round_7_hhold_eul_march_2022.dta")
cols7 <- c("CASER7", "CASER6", "hvaluer7_i", "R7xshhwgt", "HBedrmr7",
           "netequincann_BHCR7", "dvctaxamtannualr7",
           "ten1r7", "accomr7", "hsetyper7", "gorr7")
d <- as.data.table(haven::read_dta(f7, col_select = tidyselect::all_of(cols7)))

for (cc in c("ten1r7", "accomr7", "hsetyper7", "gorr7")) {
  set(d, j = cc, value = as.character(haven::as_factor(d[[cc]])))
}

d <- d[gorr7 != "Scotland" & ten1r7 %in% c("Own it outright", "Buying with mortgage")]
d[, `:=`(
  V     = as.numeric(hvaluer7_i),
  w     = as.numeric(R7xshhwgt),
  type4 = ifelse(
    startsWith(as.character(accomr7), "Flat"),
    "flat",
    tolower(sub(" .*$", "", as.character(hsetyper7)))
  )
)]
d <- d[!is.na(V) & V > 10000 & type4 %in% c("detached", "semi-detached", "terraced", "flat")]

beds_clip <- pmin(pmax(as.integer(d$HBedrmr7), 1L), 6L)
d[, cell := paste0(gorr7, "|", type4, "|", ifelse(is.na(beds_clip), "<NA>", as.character(beds_clip)))]
d[, lv := log(V)]
d[, lv_h := weighted.mean(lv, w), by = cell]
d[, house := ifelse(type4 == "flat", "flat", "house")]
d[, W := V * ifelse(type4 == "flat", 0.055, 0.045)]

lv_h_bar <- weighted.mean(d$lv_h, d$w)
d[, shape := exp(0.75 * (lv_h - lv_h_bar) + 0.41 * (lv - lv_h))]
d[, scale := weighted.mean(W, w) / weighted.mean(shape, w), by = house]
d[, R_mix := shape * scale]
d[, `:=`(
  ct      = as.numeric(dvctaxamtannualr7),
  eqinc   = as.numeric(netequincann_BHCR7),
  england = gorr7 != "Wales",
  CASER6  = as.numeric(CASER6)
)]

f6 <- file.path(W_DIR, "was_round_6_hhold_eul_april_2022.dta")
r6 <- as.data.table(haven::read_dta(f6, col_select = tidyselect::all_of(c("CASER6", "DVhvalueR6", "Ten1R6_i"))))
r6[, Ten1R6_i := as.character(haven::as_factor(Ten1R6_i))]
r6 <- r6[Ten1R6_i %in% c("Own it outright", "Buying with mortgage"),
         .(CASER6 = as.numeric(CASER6), V6 = as.numeric(DVhvalueR6))]

d <- merge(d, r6, by = "CASER6", all.x = TRUE, sort = FALSE)
d <- d[!is.na(ct)]
cat(sprintf("owner households %d weighted %.0f\n", nrow(d), sum(d$w)))

# ---- (1) IV elasticity of bill to value within cells -------------------------
z <- d[ct > 0 & !is.na(V6) & V6 > 10000]
z[, `:=`(lct = log(ct), lv6 = log(V6))]
z <- z[abs(lv - lv6) < log(2.5)]

m  <- feols(lct ~ 1 | cell | lv ~ lv6, data = z, weights = ~w, vcov = "hetero", notes = FALSE)
fs <- feols(lv ~ lv6 | cell,           data = z, weights = ~w, vcov = "hetero", notes = FALSE)

el_dt <- data.table(
  spec                 = "IV, round 6 value",
  households_in_sample = as.integer(nrow(d)),
  N                    = as.integer(m$nobs),
  alpha                = unname(coef(m)["fit_lv"]),
  se                   = unname(se(m)["fit_lv"]),
  first_stage          = unname(coef(fs)["lv6"])
)
write_cons_csv(el_dt, "05_uk_ct_elasticities.csv")
print(el_dt)

# ---- (2) Revenue-neutral alternatives and burdens by decile ------------------
total_ct <- sum(d$ct * d$w)
d[, `:=`(
  t_actual     = ct,
  t_value      = total_ct * V     / sum(V * w),
  t_rental_mix = total_ct * R_mix / sum(R_mix * w)
)]

scen <- c("t_actual", "t_value", "t_rental_mix")
dec_rows <- list()
for (spec in list(c("home value", "V"), c("equivalised income (BHC)", "eqinc"))) {
  by_lbl <- spec[1L]
  col    <- spec[2L]
  s <- copy(d[!is.na(get(col))])
  s[, dec := was_deciles(get(col), w)]
  tot_scen <- vapply(scen, function(sc) sum(s[[sc]] * s$w), numeric(1L))
  for (dv in sort(unique(s$dec))) {
    g <- s[dec == dv]
    rmix_sum <- sum(g$R_mix * g$w)
    row <- data.table(by = by_lbl, decile = as.integer(dv), households_w = sum(g$w))
    for (sc in scen) {
      tot_g <- sum(g[[sc]] * g$w)
      row[, paste0(sc, "_share")    := tot_g / tot_scen[sc]]
      row[, paste0(sc, "_per_Rmix") := tot_g / rmix_sum]
    }
    dec_rows[[length(dec_rows) + 1L]] <- row
  }
}

D <- rbindlist(dec_rows, use.names = TRUE)
write_cons_csv(D, "05_uk_ct_deciles.csv")
print(D[, .(by, decile,
            t_actual_per_Rmix = round(t_actual_per_Rmix, 4),
            t_value_per_Rmix = round(t_value_per_Rmix, 4),
            t_rental_mix_per_Rmix = round(t_rental_mix_per_Rmix, 4))])

# ---- (3) High Value Council Tax Surcharge at 2018-20 values ------------------
sur <- rep(0, nrow(d))
for (tier in HVCTS) {
  sur <- ifelse(d$V >= tier[1L], tier[2L], sur)
}
sur <- ifelse(d$england, sur, 0)
hit <- sur > 0
S_dt <- data.table(
  households_in_sample      = as.integer(sum(hit)),
  share_of_owner_households = sum(d$w[hit]) / sum(d$w),
  revenue_GBP_m             = sum(sur * d$w) / 1e6
)
write_cons_csv(S_dt, "05_uk_ct_surcharge.csv")
print(S_dt)
