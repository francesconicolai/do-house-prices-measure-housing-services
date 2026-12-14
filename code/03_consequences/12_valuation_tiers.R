# ==============================================================================
# 12_valuation_tiers.R
# Rent-based valuation: does rent-implied overvaluation within a sector reverse
# at the next sale, and what does it earn? (Section 7.3 / 8.4)
#
# Ported from 12_valuation_tiers.py.
# Input:  PATHS$built/q1_pairs_365_ext.parquet
# Output: out/consequences/05_tiers.csv, out/consequences/05_tiers_deciles.csv
# ==============================================================================

source("code/03_consequences/00_consequences_helpers.R")

S <- read_parquet_dt(file.path(PATHS$built, "q1_pairs_365_ext.parquet"))

for (k in c("floor_g", "ageband", "built_form", "property_type")) {
  vals <- as.character(S[[k]])
  vals[is.na(vals)] <- "na"
  set(S, j = k, value = vals)
}
sap_med <- median(S$sap, na.rm = TRUE)
S[is.na(sap), sap := sap_med]

S <- S[buyer %in% c("landlord", "owner")]
S[, sd_dt     := as.Date(sd)]
S[, d_next_dt := as.Date(d_next_x)]
S[, sy        := as.character(year(sd_dt))]
S[, ny        := ifelse(is.na(d_next_dt), NA_character_, as.character(year(d_next_dt)))]
S[, yrs       := as.numeric(difftime(d_next_dt, sd_dt, units = "days")) / 365.25]
S[, dnext     := log(p_next_x) - lp]
S[, gnext     := dnext / yrs]

rows <- list()
dec  <- list()

add_row <- function(pt, model_name, m, term, sd_term = NA_real_, mean_yrs = NA_real_) {
  rows[[length(rows) + 1L]] <<- data.table(
    ptype    = pt,
    model    = model_name,
    term     = term,
    coef     = unname(coef(m)[term]),
    se       = unname(se(m)[term]),
    N        = as.integer(nobs(m)),
    sd_term  = sd_term,
    mean_yrs = mean_yrs
  )
}

for (pt in c("house", "flat")) {
  v <- copy(S[ptype == pt & !is.na(lprev_x)])
  setnames(v, c("lprev_x", "prev_x_year"), c("lpv", "pyear"))
  v[, cell := paste0(sector, "_", yq)]
  v[, .ncell := .N, by = cell]
  v <- v[.ncell >= 2L][, .ncell := NULL]

  raw_specs <- list(
    ov_rent   = v$lpv - v$lr,
    ov_pair   = v$lp - v$lr,
    prem_prev = v$lpv
  )
  fml_resid <- as.formula(paste0("raw ~ ", UK_CTRL_STR, " + factor(pyear) | sector^yq"))
  for (nm in names(raw_specs)) {
    v[, raw := raw_specs[[nm]]]
    m_res <- feols(fml_resid, data = v, fixef.rm = "none", notes = FALSE, warn = FALSE)
    v[, (nm) := resid(m_res)]
  }
  v[, raw := NULL]

  w <- copy(v[!is.na(yrs) & yrs > 1 & !is.na(dnext)])
  qs <- quantile(w$gnext, probs = c(0.005, 0.995), na.rm = TRUE, names = FALSE)
  w <- w[gnext >= qs[1L] & gnext <= qs[2L]]

  for (rhs in c("ov_rent", "ov_pair", "prem_prev")) {
    fml <- as.formula(paste0("dnext ~ ", rhs, " + ", UK_CTRL_STR, " | sector + sy^ny"))
    m <- feols(fml, data = w, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
    add_row(pt, paste0("dnext on ", rhs), m, rhs, sd_term = sd(w[[rhs]]), mean_yrs = mean(w$yrs))
  }

  for (band in list(c(1, 4), c(4, 8))) {
    ww <- w[yrs >= band[1L] & yrs < band[2L]]
    fml <- as.formula(paste0("dnext ~ ov_rent + ", UK_CTRL_STR, " | sector + sy^ny"))
    m <- feols(fml, data = ww, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
    add_row(pt, sprintf("dnext on ov_rent, %d-%d years", band[1L], band[2L]), m, "ov_rent")
  }

  # Returns: gross yield at the pair sale and annual appreciation to the next sale
  w[, gross_yield := exp(lr - lp)]
  m_gy <- feols(
    as.formula(paste0("gross_yield ~ ov_rent + ", UK_CTRL_STR, " | sector + sy^ny")),
    data = w, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE
  )
  add_row(pt, "gross yield on ov_rent", m_gy, "ov_rent")

  m_ap <- feols(
    as.formula(paste0("gnext ~ ov_rent + ", UK_CTRL_STR, " | sector + sy^ny")),
    data = w, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE
  )
  add_row(pt, "annual appreciation on ov_rent", m_ap, "ov_rent")

  # Decile table: residualised later change (Panel A) and residualised returns (Panel B)
  m_dres <- feols(as.formula(paste0("dnext ~ ", UK_CTRL_STR, " | sector + sy^ny")),
                  data = w, fixef.rm = "none", notes = FALSE, warn = FALSE)
  m_gres <- feols(as.formula(paste0("gnext ~ ", UK_CTRL_STR, " | sector + sy^ny")),
                  data = w, fixef.rm = "none", notes = FALSE, warn = FALSE)
  m_yres <- feols(as.formula(paste0("gross_yield ~ ", UK_CTRL_STR, " | sector^yq")),
                  data = w, fixef.rm = "none", notes = FALSE, warn = FALSE)

  w[, d_res := resid(m_dres)]
  w[, g_res := resid(m_gres) + mean(gnext)]
  w[, y_res := resid(m_yres) + mean(gross_yield)]

  brks <- quantile(w$ov_rent, probs = seq(0, 1, by = 0.1), na.rm = TRUE, names = FALSE)
  w[, decile := as.integer(cut(ov_rent, breaks = brks, include.lowest = TRUE, labels = FALSE))]

  dec_pt <- w[, .(
    ptype        = pt,
    n            = .N,
    ov_rent      = mean(ov_rent),
    dnext_res    = mean(d_res),
    yrs          = mean(yrs),
    gross_yield  = mean(y_res),
    appreciation = mean(g_res),
    total        = mean(y_res) + mean(g_res)
  ), by = decile][order(decile)]
  setcolorder(dec_pt, c("ptype", "decile", "n", "ov_rent", "dnext_res", "yrs", "gross_yield", "appreciation", "total"))
  dec[[length(dec) + 1L]] <- dec_pt

  cat(pt, "done\n")
}

R_out   <- rbindlist(rows, use.names = TRUE)
Dec_out <- rbindlist(dec, use.names = TRUE)

write_cons_csv(R_out, "05_tiers.csv")
write_cons_csv(Dec_out, "05_tiers_deciles.csv")

print(R_out)
print(Dec_out)
