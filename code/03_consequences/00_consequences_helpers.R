# ==============================================================================
# 00_consequences_helpers.R
# Shared configuration, weighted-distribution utilities, and AHS panel helpers
# for Stage 3 (code/03_consequences/) R scripts.
# ==============================================================================

source("code/00_config.R")
source("code/lib/helpers.R")

suppressPackageStartupMessages({
  library(haven)
  library(readxl)
})

CONS_OUT <- file.path(PATHS$out, "consequences")
dir.create(CONS_OUT, recursive = TRUE, showWarnings = FALSE)

# Locate derived intermediate files (e.g., ahs_long.parquet, ms_stock_values.parquet)
find_derived_file <- function(fname) {
  cands <- c(
    file.path(PATHS$out, "derived", fname),
    file.path(PATHS$built, fname),
    file.path(PATHS$pkg, "..", "replication", "output", "derived", fname),
    file.path(PATHS$pkg, "..", "intl", "us_ahs", fname)
  )
  hit <- cands[file.exists(cands)]
  if (length(hit) == 0L) stop("Cannot locate derived file: ", fname)
  normalizePath(hit[1L], winslash = "/", mustWork = TRUE)
}

write_cons_csv <- function(dt, filename) {
  out_path <- file.path(CONS_OUT, filename)
  fwrite(as.data.table(dt), out_path)
  invisible(out_path)
}

# Standard England & Wales baseline hedonic controls (Section 4.2)
UK_CTRL_STR <- paste(
  "log(fa) + factor(bedrooms) + factor(bathrooms) + factor(receptions)",
  "+ factor(floor_g) + factor(ageband) + sap + factor(built_form) + factor(property_type)"
)

# ---- Weighted distribution utilities -----------------------------------------

weighted_decile <- function(x, w, k = 10L) {
  out <- rep(NA_integer_, length(x))
  ok <- !is.na(x) & !is.na(w) & w > 0
  if (!any(ok)) return(out)
  ord <- order(x[ok])
  cw <- cumsum(w[ok][ord]) / sum(w[ok])
  r <- pmin(as.integer(floor(cw * k - 1e-12)) + 1L, as.integer(k))
  res <- integer(sum(ok))
  res[ord] <- r
  out[ok] <- res
  out
}

weighted_gini <- function(x, w) {
  ok <- !is.na(x) & !is.na(w) & w > 0
  x <- as.numeric(x[ok]); w <- as.numeric(w[ok])
  ord <- order(x)
  x <- x[ord]; w <- w[ord]
  W <- sum(w)
  cw <- cumsum(w) / W
  cw_prev <- c(0, cw[-length(cw)])
  mu <- sum(w * x) / W
  if (mu == 0) return(NA_real_)
  sum(w * x * (cw + cw_prev - 1)) / (W * mu)
}

# Iterative singleton-cell drop across multiple fixed-effect columns
keep_identified_dt <- function(dt, fe_cols) {
  d <- copy(as.data.table(dt))
  repeat {
    keep <- rep(TRUE, nrow(d))
    for (col in fe_cols) {
      cnt <- d[, .N, by = col]
      good <- cnt[N > 1L][[col]]
      keep <- keep & (d[[col]] %in% good)
    }
    if (all(keep)) return(d)
    d <- d[keep]
  }
}

# ---- AHS National Panel Helpers (ported from ahs_common.py) ------------------

AHS_RAW_DIR <- file.path(PATHS$raw, "us_census_ahs", "raw")
AHS_TAX_YEARS <- c(seq(1997L, 2013L, by = 2L), seq(2015L, 2023L, by = 2L))

ahs_num <- function(x) suppressWarnings(as.numeric(x))

ahs_recode <- function(df) {
  df <- as.data.table(df)
  old <- df$FRAME == "1985-2013"
  na_chr <- function(v) { v <- as.character(v); v[is.na(v)] <- ""; v }

  d <- data.table(
    CONTROL = as.character(df$CONTROL),
    YEAR    = as.integer(df$YEAR),
    FRAME   = as.character(df$FRAME)
  )
  d[, unit   := paste0(substr(FRAME, 1L, 4L), "_", CONTROL)]
  d[, tenure := as.character(df$TENURE)]
  d[, ist    := ifelse(old, as.character(df$ISTATUS), as.character(df$INTSTATUS))]
  d[, occ    := !is.na(ist) & ist == "1"]
  d[, rent_m := ahs_num(df$RENT)]
  d[, value  := ifelse(old, ahs_num(df$VALUE), ahs_num(df$MARKETVAL))]

  smsa <- na_chr(df$SMSA)
  generic_old <- (smsa %in% c("", "9999", "-6", "-9")) | startsWith(smsa, "999")
  m_old <- ifelse(!is.na(df$METRO3) & nzchar(as.character(df$METRO3)),
                  as.character(df$METRO3), na_chr(df$METRO))
  geo_old <- ifelse(generic_old,
                    paste0("R", na_chr(df$REGION), "_", smsa, "_M", m_old),
                    paste0("S", smsa))

  cbsa <- na_chr(df$OMB13CBSA)
  generic_new <- cbsa %in% c("99998", "99999", "")
  geo_new <- ifelse(generic_new,
                    paste0("D", na_chr(df$DIVISION), "_", cbsa),
                    paste0("C", cbsa))
  d[, geo := ifelse(old, geo_old, geo_new)]
  d[, metro_id := ifelse(old, !generic_old, !generic_new)]

  nun <- ahs_num(df$NUNITS)
  nun_cat <- as.character(cut(
    nun, breaks = c(0, 1, 2, 4, 9, 19, 49, 1e9),
    labels = c("1", "2", "3-4", "5-9", "10-19", "20-49", "50+"),
    right = TRUE
  ))
  nun_cat[is.na(nun_cat)] <- "nan"

  bldmap <- c("02" = "1", "03" = "1", "04" = "2", "05" = "3-4",
              "06" = "5-9", "07" = "10-19", "08" = "20-49", "09" = "50+")
  bld_chr <- as.character(df$BLD)
  bld_cat <- unname(bldmap[bld_chr])
  bld_cat[is.na(bld_cat)] <- "nan"

  d[, units_cat := ifelse(old, nun_cat, bld_cat)]
  d[, ok_type   := ifelse(old, !is.na(df$TYPE) & df$TYPE == "01", bld_chr %in% names(bldmap)) & (units_cat != "nan")]
  d[, sf        := units_cat == "1"]
  d[, rooms     := ifelse(old, ahs_num(df$ROOMS), ahs_num(df$TOTROOMS))]
  d[, bedrms    := ifelse(old, ahs_num(df$BEDRMS), ahs_num(df$BEDROOMS))]

  halfb <- pmax(ahs_num(df$HALFB), 0, na.rm = FALSE)
  halfb[is.na(halfb)] <- 0
  baths_old <- pmin(ahs_num(df$BATHS) + 0.5 * halfb, 4)
  d[, baths_c := ifelse(old, paste0("o", baths_old), paste0("n", na_chr(df$BATHROOMS)))]

  regime <- ifelse(d$YEAR <= 1995L, "a", ifelse(old, "b", "c"))
  b_yr <- ifelse(!is.na(df$BUILT) & nzchar(as.character(df$BUILT)),
                 as.character(df$BUILT), na_chr(df$YRBUILT))
  d[, built_c := paste0(regime, b_yr)]

  usf <- ahs_num(df$UNITSF)
  usf[!(usf > 100 & usf < 9990)] <- NA_real_
  d[, lnsf := log(usf)]
  d[, sf_miss := as.numeric(is.na(lnsf))]
  d[, lnsf0 := ifelse(is.na(lnsf), 0, lnsf)]
  d[, usize_c := ifelse(old, "o", paste0("n", na_chr(df$UNITSIZE)))]
  d[, condo := as.numeric(!is.na(df$CONDO) & df$CONDO == "1")]

  sub_old <- (!is.na(df$SUBRNT) & df$SUBRNT == "1") |
             (!is.na(df$PROJ)   & df$PROJ   == "1") |
             (!is.na(df$RCNTRL) & df$RCNTRL == "1")
  sub_new <- (!is.na(df$HUDSUB)   & df$HUDSUB   %in% c("1", "2")) |
             (!is.na(df$RENTSUB)  & df$RENTSUB  %in% as.character(1:7)) |
             (!is.na(df$RENTCNTRL) & df$RENTCNTRL == "1")
  d[, regulated := as.logical(ifelse(old, sub_old, sub_new))]
  d[, rent_alloc := !is.na(df$JRENT) & df$JRENT %in% c("1", "2")]
  d[, val_alloc := as.logical(ifelse(
    old,
    !is.na(df$JVALU) & df$JVALU %in% c("1", "2"),
    !is.na(df$JMARKETVAL) & df$JMARKETVAL %in% c("1", "2")
  ))]
  d[, samehh := as.character(df$SAMEHH)]
  hm <- ahs_num(df$HHMOVE)
  hm[!(hm > 1800)] <- NA_real_
  d[, hhmove := hm]

  d[, rent_m_top := !is.na(rent_m) & rent_m >= max(rent_m, na.rm = TRUE) * 0.999, by = YEAR]
  d[, value_top  := !is.na(value)  & value  >= max(value,  na.rm = TRUE) * 0.999, by = YEAR]

  setorder(d, unit, YEAR)
  d[, `:=`(
    prev_yr  = shift(YEAR, 1L),
    prev_occ = shift(occ, 1L),
    prev_ten = shift(tenure, 1L),
    prev_hm  = shift(hhmove, 1L)
  ), by = unit]

  d[, newspell := is.na(prev_yr) | (YEAR - prev_yr > 2L) |
                  (!ifelse(is.na(prev_occ), FALSE, prev_occ)) | (!occ) |
                  (tenure != prev_ten) | (!is.na(samehh) & samehh %in% c("2", "4", "5")) |
                  (!is.na(hhmove) & !is.na(prev_hm) & hhmove != prev_hm)]
  d[, spell := cumsum(newspell), by = unit]
  d[, c("prev_yr", "prev_occ", "prev_ten", "prev_hm", "newspell") := NULL]
  d
}

ahs_obs_sets <- function(d, trim = "pct") {
  base <- d$occ & d$ok_type
  R <- copy(d[base & tenure == "2" & !is.na(rent_m) & rent_m >= 50 & !rent_alloc & !rent_m_top & !regulated])
  O <- copy(d[base & tenure == "1" & !is.na(value)  & value  >= 5000 & !val_alloc & !value_top])
  R[, lnrent := log(12 * rent_m)]
  O[, lnval  := log(value)]
  if (identical(trim, "pct")) {
    R[, `:=`(lo = quantile(lnrent, 0.01, na.rm = TRUE),
             hi = quantile(lnrent, 0.99, na.rm = TRUE)), by = YEAR]
    R <- R[lnrent >= lo & lnrent <= hi][, c("lo", "hi") := NULL]
    O[, `:=`(lo = quantile(lnval, 0.01, na.rm = TRUE),
             hi = quantile(lnval, 0.99, na.rm = TRUE)), by = YEAR]
    O <- O[lnval >= lo & lnval <= hi][, c("lo", "hi") := NULL]
  }
  list(R = R, O = O)
}

ahs_build_pairs <- function(R, O) {
  keepR <- c("unit", "YEAR", "geo", "metro_id", "lnrent", "units_cat", "sf", "spell")
  P <- merge(
    R[, ..keepR],
    O[, .(unit, YEAR, geo, lnval, units_cat, spell)],
    by = "unit", suffixes = c("_r", "_v"), allow.cartesian = TRUE
  )
  P <- P[YEAR_r != YEAR_v & units_cat_r == units_cat_v]
  P[, gap := abs(YEAR_r - YEAR_v)]

  W <- O[, .(unit, YEAR_w = YEAR, spell_w = spell)]
  PW <- merge(P[, .(unit, YEAR_r, YEAR_v, spell_v)], W, by = "unit", allow.cartesian = TRUE)
  PW <- PW[YEAR_w != YEAR_v & YEAR_w != YEAR_r]
  PW[, dist := abs(YEAR_w - YEAR_v) + 0.1 * as.numeric(YEAR_w < YEAR_v)]
  setorder(PW, unit, YEAR_r, YEAR_v, dist)

  a <- unique(PW, by = c("unit", "YEAR_r", "YEAR_v"))[, .(unit, YEAR_r, YEAR_v, YEAR_wn = YEAR_w)]
  b <- unique(PW[spell_w != spell_v], by = c("unit", "YEAR_r", "YEAR_v"))[, .(unit, YEAR_r, YEAR_v, YEAR_wd = YEAR_w)]
  P <- merge(P, a, by = c("unit", "YEAR_r", "YEAR_v"), all.x = TRUE)
  P <- merge(P, b, by = c("unit", "YEAR_r", "YEAR_v"), all.x = TRUE)
  P[, fe_metro := paste0(geo_r, "_", YEAR_r, "_", YEAR_v)]
  P
}

ahs_read_flat <- function(year, pattern, want) {
  zips <- list.files(file.path(AHS_RAW_DIR, as.character(year)), pattern = "\\.zip$", full.names = TRUE)
  for (p in pattern) zips <- zips[grepl(p, basename(zips), fixed = TRUE)]
  if (length(zips) == 0L) stop("No flat zip for year ", year)
  zf <- zips[1L]
  info <- unzip(zf, list = TRUE)
  csvs <- info[grepl("\\.csv$", info$Name, ignore.case = TRUE), ]
  target <- csvs$Name[which.max(csvs$Length)]
  td <- tempfile("ahs_"); dir.create(td)
  on.exit(unlink(td, recursive = TRUE), add = TRUE)
  unzip(zf, files = target, exdir = td)
  f <- file.path(td, target)
  hdr <- fread(f, nrows = 0L, showProgress = FALSE)
  clean_names <- gsub("^['\"]|['\"]$", "", names(hdr))
  sel <- which(clean_names %in% want)
  dt <- fread(f, select = sel, colClasses = "character", showProgress = FALSE)
  setnames(dt, clean_names[sel])
  for (j in names(dt)) set(dt, j = j, value = trimws(gsub("'", "", dt[[j]], fixed = TRUE)))
  dt[, YEAR := as.integer(year)]
  dt
}

ahs_extract_tax <- function() {
  rows <- lapply(AHS_TAX_YEARS, function(year) {
    d <- ahs_read_flat(year, c("National", "Flat"), c("CONTROL", "TENURE", "AMTX", "PROTAXAMT", "JPROTAXAMT"))
    if (year <= 2013L) {
      tx <- ahs_num(d$AMTX)
      mx <- max(tx, na.rm = TRUE)
      tx[tx >= mx] <- NA_real_
      frame_yr <- "1985"
    } else {
      tx <- 12 * ahs_num(d$PROTAXAMT)
      if ("JPROTAXAMT" %in% names(d)) tx[d$JPROTAXAMT %in% c("1", "2")] <- NA_real_
      frame_yr <- "2015"
    }
    tx[tx < 0] <- NA_real_
    data.table(unit = paste0(frame_yr, "_", d$CONTROL), YEAR = as.integer(year), tax = tx)
  })
  rbindlist(rows, use.names = TRUE)
}

ahs_iv <- function(dep, fe, dt) {
  d <- as.data.table(dt)
  f_fs  <- as.formula(paste0("x ~ z | ", fe))
  f_iv  <- as.formula(paste0(dep, " ~ 1 | ", fe, " | x ~ z"))
  f_ols <- as.formula(paste0(dep, " ~ x | ", fe))
  first <- feols(f_fs,  data = d, weights = ~w, cluster = ~unit)
  model <- feols(f_iv,  data = d, weights = ~w, cluster = ~unit)
  ols   <- feols(f_ols, data = d, weights = ~w, cluster = ~unit)
  data.table(
    coef          = unname(coef(model)["fit_x"]),
    se            = unname(se(model)["fit_x"]),
    ols           = unname(coef(ols)["x"]),
    ols_se        = unname(se(ols)["x"]),
    N             = as.integer(model$nobs),
    units         = uniqueN(d$unit),
    first_stage_F = unname((coef(first)["z"] / se(first)["z"])^2)
  )
}
