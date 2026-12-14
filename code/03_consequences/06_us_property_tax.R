# ==============================================================================
# 06_us_property_tax.R
# US property tax against value and against the market rent of the same home,
# American Housing Survey 1997-2023.
# Port of 06_us_property_tax.py
#
# Outputs:
#   out/consequences/05_property_tax.csv
#   out/consequences/05_property_tax_deciles.csv
# ==============================================================================

source("code/03_consequences/00_consequences_helpers.R")

owner_sample <- function(O, distinct = FALSE) {
  o <- copy(O[sf == TRUE])
  other <- o[, .(unit, YEAR_w = YEAR, z = lnval, spell_w = spell)]
  a <- merge(o, other, by = "unit", allow.cartesian = TRUE)
  a <- a[YEAR_w != YEAR & abs(YEAR_w - YEAR) <= 4L]
  if (distinct) a <- a[spell_w != spell]
  a[, dist := abs(YEAR_w - YEAR) + 0.1 * as.numeric(YEAR_w < YEAR)]
  setorder(a, unit, YEAR, dist)
  a <- unique(a, by = c("unit", "YEAR"))
  a <- a[!is.na(tax) & tax > 0]
  a[, `:=`(
    lntax  = log(tax),
    x      = lnval,
    fe_geo = paste0(geo, "_", YEAR),
    fe_z   = as.character(YEAR_w)
  )]
  a[, w := 1 / .N, by = unit]
  a
}

switcher_sample <- function(P0, O, distinct = FALSE) {
  ycol <- if (distinct) "YEAR_wd" else "YEAR_wn"
  P <- copy(P0[sf == TRUE & gap <= 4L & !is.na(get(ycol))])
  P[, y_inst := as.integer(get(ycol))]
  P[, x := lnval]

  Oz <- O[, .(unit, y_inst = YEAR, z = log(value))]
  P <- merge(P, Oz, by = c("unit", "y_inst"), all.x = TRUE)
  P <- P[abs(y_inst - YEAR_v) <= 4L & !is.na(z)]

  Ot <- O[, .(unit, YEAR_v = YEAR, tax)]
  P <- merge(P, Ot, by = c("unit", "YEAR_v"), all.x = TRUE)
  P <- P[!is.na(tax) & tax > 0]

  P[, `:=`(
    lntax            = log(tax),
    ln_tax_over_rent = log(tax) - lnrent,
    fe_geo           = fe_metro,
    fe_z             = as.character(y_inst),
    metro_id         = as.logical(metro_id)
  )]
  P[, w := 1 / .N, by = unit]
  P
}

# ---- Load and prepare AHS panel ----------------------------------------------
raw <- read_parquet_dt(find_derived_file("ahs_long.parquet"))
d <- ahs_recode(raw[YEAR >= 1997L])
tax_dt <- ahs_extract_tax()
d <- merge(d, tax_dt, by = c("unit", "YEAR"), all.x = TRUE)

sets <- ahs_obs_sets(d, trim = "none")
R <- sets$R
O <- sets$O
P0 <- ahs_build_pairs(R, O)

# ---- IV & OLS regressions across variants ------------------------------------
variants <- list(
  list(name = "baseline",                   distinct = FALSE, metro_only = FALSE),
  list(name = "identified metros",          distinct = FALSE, metro_only = TRUE),
  list(name = "different-owner instrument", distinct = TRUE,  metro_only = FALSE)
)

rows <- list()
for (v in variants) {
  a <- owner_sample(O, distinct = v$distinct)
  if (v$metro_only) a <- a[metro_id == TRUE]
  a <- keep_identified_dt(a, c("fe_geo", "fe_z"))
  rows[[length(rows) + 1L]] <- cbind(
    data.table(variant = v$name, sample = "owners", outcome = "lntax"),
    ahs_iv("lntax", "fe_geo + fe_z", a)
  )

  P <- switcher_sample(P0, O, distinct = v$distinct)
  if (v$metro_only) P <- P[metro_id == TRUE]
  P <- keep_identified_dt(P, c("fe_geo", "fe_z"))
  for (dep in c("lnrent", "lntax", "ln_tax_over_rent")) {
    rows[[length(rows) + 1L]] <- cbind(
      data.table(variant = v$name, sample = "switchers", outcome = dep),
      ahs_iv(dep, "fe_geo + fe_z", P)
    )
  }

  if (v$name == "baseline") {
    frame_splits <- list(
      list(lbl = "frame_1997_2013", cond = !startsWith(P$unit, "2015")),
      list(lbl = "frame_2015_2023", cond =  startsWith(P$unit, "2015"))
    )
    for (fs in frame_splits) {
      Pf <- keep_identified_dt(P[fs$cond], c("fe_geo", "fe_z"))
      for (dep in c("lnrent", "lntax", "ln_tax_over_rent")) {
        rows[[length(rows) + 1L]] <- cbind(
          data.table(variant = fs$lbl, sample = "switchers", outcome = dep),
          ahs_iv(dep, "fe_geo + fe_z", Pf)
        )
      }
    }
  }
}

res_dt <- rbindlist(rows, use.names = TRUE)
write_cons_csv(res_dt, "05_property_tax.csv")
print(res_dt[, .(variant, sample, outcome, coef = round(coef, 3), se = round(se, 3), units)])

# ---- Schedules by decile of the instrument within metro-year -----------------
a0  <- owner_sample(O, distinct = FALSE)
P0b <- switcher_sample(P0, O, distinct = FALSE)

qcut10 <- function(v) {
  if (length(v) < 10L) return(rep(NA_integer_, length(v)))
  rk <- rank(v, ties.method = "first")
  brks <- quantile(rk, probs = seq(0, 1, by = 0.1), names = FALSE)
  as.integer(cut(rk, breaks = brks, include.lowest = TRUE, labels = FALSE))
}

dec_specs <- list(
  list(name = "owners",    dt = a0,  cols = c("lntax", "x")),
  list(name = "switchers", dt = P0b, cols = c("lntax", "lnrent", "x"))
)

dec_rows <- list()
for (sp in dec_specs) {
  s <- copy(sp$dt)
  s[, dec := qcut10(z), by = fe_geo]
  s <- s[!is.na(dec)]
  for (col in sp$cols) {
    m <- feols(as.formula(paste0(col, " ~ 1 | fe_geo")), data = s, weights = ~w, notes = FALSE)
    s[, paste0(col, "_res") := resid(m)]
  }
  for (d_val in sort(unique(s$dec))) {
    t_sub <- s[dec == d_val]
    row <- data.table(
      sample                = sp$name,
      decile                = as.integer(d_val),
      homes                 = uniqueN(t_sub$unit),
      ln_tax_over_value_res = weighted.mean(t_sub$lntax_res - t_sub$x_res, t_sub$w),
      ln_tax_over_rent_res  = if (sp$name == "switchers") {
        weighted.mean(t_sub$lntax_res - t_sub$lnrent_res, t_sub$w)
      } else {
        NA_real_
      }
    )
    dec_rows[[length(dec_rows) + 1L]] <- row
  }
}

dec_dt <- rbindlist(dec_rows, use.names = TRUE)
write_cons_csv(dec_dt, "05_property_tax_deciles.csv")
print(dec_dt)
