# ==============================================================================
# 17_us_sec_absee_multifamily.R
# SEC EDGAR Form ABS-EE CMBS Multifamily Institutional Benchmark
# (327 trusts, 2016-2026).
# Port of 17_us_sec_absee_multifamily.py
#
# Output:
#   out/upstream/Z_sec_absee_multifamily.csv
# ==============================================================================

source("code/00_config.R")
source("code/lib/helpers.R")

raw_pq <- file.path(PATHS$raw, "us_sec_absee", "raw", "cmbs_mf_properties.parquet")
df <- as.data.table(arrow::read_parquet(raw_pq))

mf <- copy(df[property_type == "MF" & !is.na(val_sec) & val_sec > 0 &
              !is.na(rev_sec) & rev_sec > 0 & !is.na(units) & units > 0])

extract_yr <- function(v) {
  s <- as.character(v)
  m <- regexpr("[0-9]{4}", s)
  out <- rep(NA_character_, length(s))
  hit <- m > 0L
  out[hit] <- regmatches(s, m)
  out
}

vy <- extract_yr(mf$val_sec_date)
fy <- substr(as.character(mf$file_date), 1L, 4L)
mf[, val_year := ifelse(is.na(vy), fy, vy)]

na_chr <- function(v) { v <- as.character(v); v[is.na(v)] <- ""; v }
mf[, addr_key := paste0(toupper(trimws(na_chr(address))), "|", substr(trimws(na_chr(zip)), 1L, 5L))]
setorder(mf, -file_date)
mf <- unique(mf, by = "addr_key")

mf[, `:=`(
  ln_rev_u = log(rev_sec / units),
  ln_val_u = log(val_sec / units),
  ln_noi_u = ifelse(!is.na(noi_sec) & noi_sec > 0, log(noi_sec / units), NA_real_),
  ln_units = log(units),
  zip3     = substr(trimws(na_chr(zip)), 1L, 3L)
)]
mf[, `:=`(
  cell_st = paste0(na_chr(state), "_", na_chr(val_year)),
  cell_z3 = paste0(na_chr(zip3),  "_", na_chr(val_year))
)]

rows <- list()
for (sp in list(
  list(lbl = "Gross revenue per unit", y = "ln_rev_u", fe = "cell_st"),
  list(lbl = "Gross revenue per unit", y = "ln_rev_u", fe = "cell_z3"),
  list(lbl = "NOI per unit",           y = "ln_noi_u", fe = "cell_st"),
  list(lbl = "NOI per unit",           y = "ln_noi_u", fe = "cell_z3")
)) {
  sub <- copy(mf[!is.na(get(sp$y)) & !is.na(ln_val_u) & !is.na(ln_units) & !is.na(get(sp$fe))])
  sub[, .nc := .N, by = c(sp$fe)]
  sub <- sub[.nc >= 2L][, .nc := NULL]
  m <- feols(as.formula(paste0(sp$y, " ~ ln_val_u + ln_units | ", sp$fe)),
             data = sub, vcov = "HC1", notes = FALSE)
  rows[[length(rows) + 1L]] <- data.table(
    outcome   = sp$lbl,
    fe        = if (sp$fe == "cell_st") "State x Year" else "ZIP3 x Year",
    estimator = "OLS",
    beta      = round(unname(coef(m)["ln_val_u"]), 4),
    se        = round(unname(se(m)["ln_val_u"]), 4),
    fs_F      = NA_real_,
    N         = as.integer(m$nobs)
  )
}

iv_sub <- copy(mf[!is.na(val_recent) & val_recent > 0 & val_recent != val_sec])
iv_sub[, ln_val_rec_u := log(val_recent / units)]
iv_sub[, .nc := .N, by = cell_st]
iv_sub <- iv_sub[.nc >= 2L][, .nc := NULL]

for (col in c("ln_rev_u", "ln_noi_u", "ln_val_u", "ln_val_rec_u", "ln_units")) {
  iv_sub[, paste0(col, "_dm") := get(col) - mean(get(col), na.rm = TRUE), by = cell_st]
}

for (sp in list(
  list(lbl = "Gross revenue per unit", y = "ln_rev_u_dm"),
  list(lbl = "NOI per unit",           y = "ln_noi_u_dm")
)) {
  sub <- copy(iv_sub[!is.na(get(sp$y)) & !is.na(ln_val_u_dm) & !is.na(ln_val_rec_u_dm) & !is.na(ln_units_dm)])
  fs <- feols(ln_val_u_dm ~ ln_val_rec_u_dm + ln_units_dm - 1, data = sub, vcov = "HC1", notes = FALSE)
  sub[, ln_val_hat := fitted(fs)]
  ss <- feols(as.formula(paste0(sp$y, " ~ ln_val_hat + ln_units_dm - 1")), data = sub, vcov = "HC1", notes = FALSE)
  rows[[length(rows) + 1L]] <- data.table(
    outcome   = sp$lbl,
    fe        = "State x Year",
    estimator = "IV (recent valuation)",
    beta      = round(unname(coef(ss)["ln_val_hat"]), 4),
    se        = round(unname(se(ss)["ln_val_hat"]), 4),
    fs_F      = round(unname((coef(fs)["ln_val_rec_u_dm"] / se(fs)["ln_val_rec_u_dm"])^2), 1),
    N         = as.integer(nrow(sub))
  )
}

out_dt <- rbindlist(rows, use.names = TRUE)
out_up <- file.path(PATHS$out, "upstream")
dir.create(out_up, recursive = TRUE, showWarnings = FALSE)
fwrite(out_dt, file.path(out_up, "Z_sec_absee_multifamily.csv"))
print(out_dt)
