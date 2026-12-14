# ==============================================================================
# 07_us_property_tax_county.R
# Property tax elasticity within metro-year against within county-year,
# AHS Metropolitan files 1998-2011.
# Port of 07_us_property_tax_county.py
#
# Output:
#   out/consequences/05_property_tax_county.csv
# ==============================================================================

source("code/03_consequences/00_consequences_helpers.R")

YEARS <- c(1998L, 2002L, 2004L, 2007L, 2009L, 2011L)
WANT  <- c("CONTROL", "TENURE", "VALUE", "JVALU", "AMTX", "COUNTY", "STATE",
           "SMSA", "TYPE", "NUNITS", "ISTATUS")

d <- rbindlist(
  lapply(YEARS, function(y) ahs_read_flat(y, c("Metropolitan", "Flat"), WANT)),
  use.names = TRUE, fill = TRUE
)

d[, `:=`(
  value  = ahs_num(VALUE),
  tax    = ahs_num(AMTX),
  nunits = ahs_num(NUNITS)
)]
d[, `:=`(
  top_v = max(value, na.rm = TRUE),
  top_t = max(tax,   na.rm = TRUE)
), by = YEAR]

keep <- (d$TENURE == "1") & (d$ISTATUS == "1") & (d$TYPE %in% c("1", "01")) &
        !is.na(d$nunits) & (d$nunits == 1) &
        !is.na(d$value) & (d$value >= 5000) & (d$value < d$top_v * 0.999) &
        !(d$JVALU %in% c("1", "2")) &
        !is.na(d$tax) & (d$tax > 0) & (d$tax < d$top_t)

o <- copy(d[keep])
o[, `:=`(
  lv        = log(value),
  lt        = log(tax),
  fe_metro  = paste0(SMSA, "_", YEAR),
  fe_county = paste0(STATE, "_", COUNTY, "_", YEAR),
  cnty_num  = ahs_num(COUNTY),
  uid       = paste0(SMSA, "_", CONTROL)
)]

o <- o[!(COUNTY %in% c("", ".", "-9", "-6")) & !is.na(cnty_num) & cnty_num < 950]
o[, .n_c := .N, by = fe_county]
o <- o[.n_c > 1L][, .n_c := NULL]

n_homes    <- as.numeric(nrow(o))
n_metros   <- as.numeric(uniqueN(o$SMSA))
n_counties <- as.numeric(uniqueN(o[, .(STATE, COUNTY)]))

rows <- list()
for (fe in c("fe_metro", "fe_county")) {
  m <- feols(as.formula(paste0("lt ~ lv | ", fe)), data = o, cluster = ~uid, notes = FALSE)
  rows[[length(rows) + 1L]] <- data.table(
    estimator     = "OLS",
    fe            = fe,
    coef          = unname(coef(m)["lv"]),
    se            = unname(se(m)["lv"]),
    N             = as.integer(m$nobs),
    owner_homes   = n_homes,
    metros        = n_metros,
    counties      = n_counties,
    units         = NA_real_,
    first_stage_F = NA_real_
  )
}

# Same unit in two metropolitan surveys (CONTROL is unique within SMSA):
# instrument with nearest other survey value of the same dwelling
other <- o[, .(uid, YEAR_w = YEAR, z = lv)]
p <- merge(o, other, by = "uid", allow.cartesian = TRUE, sort = FALSE)
p <- p[YEAR_w != YEAR]
p[, dist := abs(YEAR_w - YEAR) + 0.1 * as.numeric(YEAR_w < YEAR)]
setorder(p, uid, YEAR, dist)
p <- unique(p, by = c("uid", "YEAR"))
p[, .n_c := .N, by = fe_county]
p <- p[.n_c > 1L][, .n_c := NULL]

n_units_p <- as.numeric(uniqueN(p$uid))
for (fe in c("fe_metro", "fe_county")) {
  m  <- feols(as.formula(paste0("lt ~ 1 | ", fe, " | lv ~ z")), data = p, cluster = ~uid, notes = FALSE)
  fs <- feols(as.formula(paste0("lv ~ z | ", fe)), data = p, cluster = ~uid, notes = FALSE)
  rows[[length(rows) + 1L]] <- data.table(
    estimator     = "IV, other survey value",
    fe            = fe,
    coef          = unname(coef(m)["fit_lv"]),
    se            = unname(se(m)["fit_lv"]),
    N             = as.integer(m$nobs),
    owner_homes   = NA_real_,
    metros        = NA_real_,
    counties      = NA_real_,
    units         = n_units_p,
    first_stage_F = unname((coef(fs)["z"] / se(fs)["z"])^2)
  )
}

out <- rbindlist(rows, use.names = TRUE)
write_cons_csv(out, "05_property_tax_county.csv")
print(out)
