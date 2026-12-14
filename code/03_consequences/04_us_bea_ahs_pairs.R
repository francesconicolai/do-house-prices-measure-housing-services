# ==============================================================================
# 04_us_bea_ahs_pairs.R
# The BEA owner premium against contract rent of the same units, AHS 1985-2023.
# Ported from 04_us_bea_ahs_pairs.py.
#
# Outputs (in out/consequences/):
#   05_bea_ahs_pairs.csv
#   05_bea_overstatement.csv
# ==============================================================================

source("code/03_consequences/00_consequences_helpers.R")

NIPA_OWNER_RENT_2024 <- 2383.327   # USD bn, FRED DOWNRC1A027NBEA, annual 2024
GDP_2024             <- 29184.9    # USD bn, BEA current-dollar GDP 2024

BANDS <- list(
  list(lo = -9,        hi = 0,         nm = "beta<=1"),
  list(lo = 0,         hi = log(1.25), nm = "1-1.25"),
  list(lo = log(1.25), hi = log(1.5),  nm = "1.25-1.5"),
  list(lo = log(1.5),  hi = log(2),    nm = "1.5-2"),
  list(lo = log(2),    hi = 9,         nm = ">2")
)

ahs_raw <- read_parquet_dt(find_derived_file("ahs_long.parquet"))
obs     <- ahs_obs_sets(ahs_recode(ahs_raw), trim = "pct")
R       <- copy(obs$R[!is.na(rooms) & !is.na(bedrms)])
O       <- copy(obs$O[!is.na(rooms) & !is.na(bedrms)])

R[, cell := paste0(geo, "|", YEAR)]
O[, cell := paste0(geo, "|", YEAR)]

m_re <- fixest::feols(
  lnrent ~ i(units_cat) + rooms + bedrms + lnsf0 + sf_miss + i(usize_c) + i(baths_c) + i(built_c) + condo | cell,
  data = R, fixef.rm = "none", collin.tol = 1e-6, notes = FALSE, warn = FALSE
)
R[, u := as.numeric(resid(m_re))]
smear <- mean(exp(R$u))

O[, stratum := paste0(cell, "|", units_cat, "|", pmin(bedrms, 5))]
O[, lnbeta_raw := lnval - median(lnval), by = stratum]
O[, beta := pmin(pmax(exp(lnbeta_raw), 1), 10)]

P <- merge(
  R[, .(unit, YEAR, lnrent, u, units_cat)],
  O[, .(unit, YEAR, lnbeta_raw, beta, units_cat)],
  by = "unit", suffixes = c("_r", "_v"), allow.cartesian = TRUE
)
P <- P[YEAR_r != YEAR_v & units_cat_r == units_cat_v]
P[, dist := abs(YEAR_r - YEAR_v) + 0.1 * as.numeric(YEAR_v < YEAR_r)]
setorder(P, dist, unit, YEAR_r, YEAR_v)
P <- unique(P, by = c("unit", "YEAR_r"))

P[, w    := 1.0 / .N, by = unit]
P[, RE   := exp(lnrent - u) * smear]
P[, rent := exp(lnrent)]
P[, CORR := RE * exp(0.41 * lnbeta_raw)]
P[, BEA  := RE * beta]

cat(sprintf("pairs %d units %d\n", nrow(P), uniqueN(P$unit)))

calc_ratios <- function(Q, w) {
  list(
    BEA_over_R  = sum(w * Q$BEA)  / sum(w * Q$rent),
    R_over_RE   = sum(w * Q$rent) / sum(w * Q$RE),
    CORR_over_R = sum(w * Q$CORR) / sum(w * Q$rent)
  )
}

units_vec <- unique(P$unit)
ui <- match(P$unit, units_vec)

samples <- list(
  list(lab = "all pairs",                mask = rep(TRUE, nrow(P))),
  list(lab = "pairs within 2 years",     mask = abs(P$YEAR_r - P$YEAR_v) <= 2L),
  list(lab = "rented first, then owned", mask = P$YEAR_r < P$YEAR_v),
  list(lab = "owned first, then rented", mask = P$YEAR_r > P$YEAR_v),
  list(lab = "owner wave 1985-1995",     mask = P$YEAR_v >= 1985L & P$YEAR_v <= 1995L),
  list(lab = "owner wave 1997-2005",     mask = P$YEAR_v >= 1997L & P$YEAR_v <= 2005L),
  list(lab = "owner wave 2007-2013",     mask = P$YEAR_v >= 2007L & P$YEAR_v <= 2013L),
  list(lab = "owner wave 2015-2023",     mask = P$YEAR_v >= 2015L & P$YEAR_v <= 2023L)
)

rows_list <- list()
for (sp in samples) {
  Q <- P[sp$mask]
  rt <- calc_ratios(Q, Q$w)
  row <- list(
    sample        = sp$lab,
    pairs         = nrow(Q),
    units         = uniqueN(Q$unit),
    BEA_over_R    = rt$BEA_over_R,
    R_over_RE     = rt$R_over_RE,
    CORR_over_R   = rt$CORR_over_R,
    BEA_over_R_lo = NA_real_,
    BEA_over_R_hi = NA_real_
  )
  if (sp$lab == "all pairs") {
    set.seed(20261114L)
    n_u <- length(units_vec)
    b_bea <- numeric(200L)
    for (b in 1:200) {
      bw <- rexp(n_u, rate = 1)[ui] * Q$w
      b_bea[b] <- sum(bw * Q$BEA) / sum(bw * Q$rent)
    }
    qs <- as.numeric(quantile(b_bea, probs = c(0.025, 0.975)))
    row$BEA_over_R_lo <- qs[1L]
    row$BEA_over_R_hi <- qs[2L]
  }
  for (bd in BANDS) {
    m <- Q$lnbeta_raw > bd$lo & Q$lnbeta_raw <= bd$hi
    nm <- bd$nm
    row[[paste0("share_", nm)]] <- sum(Q$w[m]) / sum(Q$w)
    rt_b <- calc_ratios(Q[m], Q$w[m])
    row[[paste0("BEA_over_R_", nm)]]            <- rt_b$BEA_over_R
    row[[paste0("R_over_RE_", nm)]]             <- rt_b$R_over_RE
    row[[paste0("CORR_over_R_", nm)]]           <- rt_b$CORR_over_R
    row[[paste0("BEA_over_RE_", nm)]]           <- rt_b$R_over_RE * rt_b$BEA_over_R
    row[[paste0("CORR_rescaled_over_R_", nm)]]  <- rt_b$CORR_over_R / rt$CORR_over_R
  }
  rows_list[[length(rows_list) + 1L]] <- as.data.table(row)
  cat(sprintf("%s %d %.4f\n", sp$lab, nrow(Q), rt$BEA_over_R))
}

T_dt <- rbindlist(rows_list)
write_cons_csv(T_dt, "05_bea_ahs_pairs.csv")

acs <- fread(file.path(CONS_OUT, "05_bea_acs.csv"))
acs_g040 <- acs[item == "BEA / market rent, g = 0.40", value]

over_dt <- rbindlist(lapply(list(
  list(anchor = "AHS same-unit pairs", ratio = T_dt$BEA_over_R[1L]),
  list(anchor = "ACS stock, g = 0.40", ratio = acs_g040)
), function(sp) {
  sh <- 1 - 1 / sp$ratio
  data.table(
    anchor                = sp$anchor,
    BEA_over_R            = sp$ratio,
    share_of_imputed_rent = sh,
    USD_bn_2024           = sh * NIPA_OWNER_RENT_2024,
    pct_GDP_2024          = 100 * sh * NIPA_OWNER_RENT_2024 / GDP_2024
  )
}))
write_cons_csv(over_dt, "05_bea_overstatement.csv")
print(T_dt[, .(sample, pairs, units, BEA_over_R)])
print(over_dt)
