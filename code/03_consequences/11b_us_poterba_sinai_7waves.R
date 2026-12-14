# ==============================================================================
# 11b_us_poterba_sinai_7waves.R
# Annual Poterba-Sinai Table 1 sensitivity across 7 linked SCF waves (2003-2021)
# using local NBER TAXSIM executable and AHS contract rents.
# Port of 11b_us_poterba_sinai_7waves.py + prepare.py + summarize_annual.py
#
# Output:
#   out/consequences/us_poterba_sinai_annual_summary.csv
# ==============================================================================

source("code/03_consequences/00_consequences_helpers.R")

get_temp_root <- function() {
  t <- Sys.getenv("TEMP", unset = Sys.getenv("TMP", unset = dirname(tempdir())))
  normalizePath(t, winslash = "/", mustWork = FALSE)
}

CACHE_DIR   <- file.path(get_temp_root(), "owning_taxsim_20261115")
HIST_DIR    <- file.path(PATHS$raw, "us_fed_scf_historical_20261115", "raw")
ANNUAL_DIR  <- file.path(PATHS$proj, "intl", "tests", "published_implications_20261115", "poterba", "annual")
WAVES       <- c(2004L, 2007L, 2010L, 2013L, 2016L, 2019L, 2022L)

FRED_URL    <- "https://fred.stlouisfed.org/graph/fredgraph.csv?id=USSTHPI,CPIAUCSL,DOWNRC1A027NBEA,A2217C1A027NBEA"
MERGED_URL  <- "https://taxsim.nber.org/to-taxsim/scf-2022/dta/"

INCOME_LABELS     <- c("under_40k", "40_to_75k", "75_to_125k", "125_to_250k", "250k_plus")
AGE_LABELS        <- c("25_to_34", "35_to_49", "50_to_64", "65_plus")
STATE_BAND_EDGES  <- c(-Inf, 40000, 75000, 125000, 250000, 500000, Inf)
STATE_BAND_LABELS <- c("under_40k", "40_to_75k", "75_to_125k", "125_to_250k", "250_to_500k", "500k_plus")

MONEY_COLUMNS <- c(
  "pwages", "swages", "psemp", "ssemp", "dividends", "intrec", "stcg", "ltcg", "otherprop",
  "nonprop", "pensions", "gssi", "pui", "sui", "transfers", "rentpaid", "proptax",
  "otheritem", "childcare", "mortgage", "scorp", "pbusinc", "sbusinc", "pprofinc", "sprofinc"
)

CONTROL_COLUMNS <- c(
  "y1", "yy1", "x14", "x501", "x701", "x716", "x7133", "x7134", "x5729", "x42001",
  "x5823", "x805", "x905", "x1005", "x816", "x916", "x1016"
)

MOORE_INPUT_FIELDS <- c(
  taxunitid = "taxsimid", year = "year", state = "state", tuage = "page",
  spage = "sage", kids = "depx", kidsu13 = "dep13", kidsu17 = "dep17",
  kidsu18 = "dep18", wsincome = "pwages", wsincsp = "swages",
  tbusinc = "psemp", tbusincsp = "ssemp", divinc = "dividends", intinc = "intrec",
  stcapinc = "stcg", ltcapinc = "ltcg", rentinc = "otherprop",
  nonpropinc = "nonprop", peninc = "pensions", gssinc = "gssi",
  unempinc = "pui", unempincsp = "sui", afdcinc = "transfers",
  rent = "rentpaid", restaxm1 = "proptax", chcarexp = "childcare"
)

TAXSIM_COLUMNS <- strsplit(
  paste(
    "taxsimid year state statefip mstat page sage depx dep13 dep17 dep18 pwages swages psemp ssemp",
    "dividends intrec stcg ltcg otherprop nonprop pensions gssi pui sui transfers rentpaid proptax",
    "otheritem childcare mortgage scorp pbusinc sbusinc pprofinc sprofinc idtl mtr",
    "age1 age2 age3 age4 age5 age6 age7 age8"
  ),
  " +"
)[[1L]]

# ---- Caching & Input Loaders (ported from inputs/prepare.py) -----------------

cache_url <- function(url, path) {
  if (file.exists(path)) return(invisible(path))
  dir.create(dirname(path), recursive = TRUE, showWarnings = FALSE)
  tmp <- paste0(path, ".", Sys.getpid(), ".part")
  on.exit(if (file.exists(tmp)) unlink(tmp), add = TRUE)
  res <- tryCatch(
    download.file(url, destfile = tmp, mode = "wb", quiet = TRUE),
    error = function(e) stop("Failed to download ", url, ": ", conditionMessage(e))
  )
  if (!identical(res, 0L) || !file.exists(tmp) || file.info(tmp)$size < 1000) {
    stop("Download did not return a valid file: ", url)
  }
  file.rename(tmp, path)
  invisible(path)
}

annual_series <- function(cache_dir) {
  path <- file.path(cache_dir, "annual_price_index.csv")
  cache_url(FRED_URL, path)
  td <- tempfile("fred_")
  dir.create(td)
  on.exit(unlink(td, recursive = TRUE), add = TRUE)

  # FRED multi-series endpoint returns a zip containing quarterly/monthly/annual CSVs
  is_zip <- tryCatch({
    con <- file(path, "rb"); on.exit(close(con), add = TRUE)
    sig <- readBin(con, "raw", n = 2L)
    identical(sig, as.raw(c(0x50, 0x4b)))
  }, error = function(e) FALSE)

  if (is_zip) {
    unzip(path, exdir = td)
    tables <- lapply(c("quarterly.csv", "monthly.csv", "annual.csv"), function(nm) {
      f <- file.path(td, nm)
      if (!file.exists(f)) return(NULL)
      dt <- fread(f, showProgress = FALSE)
      dt[, year := as.integer(substr(as.character(observation_date), 1L, 4L))]
      dt[, observation_date := NULL]
      val_cols <- setdiff(names(dt), "year")
      for (vc in val_cols) set(dt, j = vc, value = suppressWarnings(as.numeric(dt[[vc]])))
      dt[, lapply(.SD, mean, na.rm = TRUE), by = year, .SDcols = val_cols]
    })
    tables <- Filter(Negate(is.null), tables)
    out <- Reduce(function(a, b) merge(a, b, by = "year", all = TRUE), tables)
  } else {
    dt <- fread(path, showProgress = FALSE)
    dt[, year := as.integer(substr(as.character(observation_date), 1L, 4L))]
    dt[, observation_date := NULL]
    val_cols <- setdiff(names(dt), "year")
    for (vc in val_cols) set(dt, j = vc, value = suppressWarnings(as.numeric(dt[[vc]])))
    out <- dt[, lapply(.SD, mean, na.rm = TRUE), by = year, .SDcols = val_cols]
  }
  setkey(out, year)
  out
}

fetch_wave <- function(wave, cache_dir) {
  csv_p <- file.path(cache_dir, sprintf("scf%02dpubtaxtu.csv", wave %% 100L))
  if (file.exists(csv_p)) return(csv_p)
  nm <- sprintf("ftax%02dptu.dta", wave %% 100L)
  dta_p <- file.path(cache_dir, nm)
  cache_url(paste0(MERGED_URL, nm), dta_p)
  dta_p
}

load_scf_wave <- function(wave) {
  zip_p <- file.path(HIST_DIR, as.character(wave), sprintf("scf%ds.zip", wave))
  if (!file.exists(zip_p)) stop("SCF zip not found: ", zip_p)
  td <- tempfile(sprintf("scf%d_", wave))
  dir.create(td)
  on.exit(unlink(td, recursive = TRUE), add = TRUE)
  zf <- unzip(zip_p, list = TRUE)
  member <- zf$Name[grepl("\\.dta$", zf$Name, ignore.case = TRUE)][1L]
  unzip(zip_p, files = member, exdir = td)
  dta_p <- file.path(td, member)

  hdr <- names(haven::read_dta(dta_p, n_max = 0L))
  hdr_map <- setNames(hdr, tolower(hdr))
  sel <- unname(hdr_map[CONTROL_COLUMNS])
  dt <- as.data.table(haven::read_dta(dta_p, col_select = tidyselect::all_of(sel)))
  setnames(dt, tolower(names(dt)))
  for (j in names(dt)) set(dt, j = j, value = as.numeric(dt[[j]]))
  dt[, w := x42001 / 5]
  setorder(dt, y1)
  dt
}

filter_owners <- function(data) {
  fr <- copy(data)
  fr[, value := x716]
  shared <- (fr$x701 == -7) & (fr$x7133 == 1)
  fr[shared, value := value * pmin(pmax(x7134, 0), 10000) / 10000]
  bal <- pmax(fr$x805, 0) + pmax(fr$x905, 0) + pmax(fr$x1005, 0)
  keep <- (fr$x501 == 3) & (fr$x14 >= 25) & (fr$value > 0) & (bal <= 1.5 * fr$value) & (fr$w > 0)
  fr <- copy(fr[keep])
  setnames(fr, c("x14", "x5729", "x5823"), c("age", "income", "charity"))
  fr[, `:=`(
    charity = pmax(charity, 0),
    mortgage_interest_proxy =
      pmax(x805, 0)  * (pmax(x816, 0)  / 10000) +
      pmax(x905, 0)  * (pmax(x916, 0)  / 10000) +
      pmax(x1005, 0) * (pmax(x1016, 0) / 10000)
  )]
  fr
}

reconstruct_moore <- function(path) {
  src <- as.data.table(haven::read_dta(path))
  setnames(src, tolower(names(src)))
  for (j in names(src)) set(src, j = j, value = as.numeric(src[[j]]))
  src <- src[!is.na(filestat) & filestat > 0]

  mstat_map <- c("1" = 1, "2" = 2, "3" = 6, "4" = 1, "5" = 2)
  mstat_val <- unname(mstat_map[as.character(as.integer(src$filestat))])
  if (any(is.na(mstat_val))) stop(basename(path), " contains unrecognized filing status")

  fr <- copy(src[, names(MOORE_INPUT_FIELDS), with = FALSE])
  setnames(fr, names(MOORE_INPUT_FIELDS), unname(MOORE_INPUT_FIELDS))
  fr[, `:=`(
    mstat     = mstat_val,
    otheritem = src$totinvex + src$totpinex,
    mortgage  = src$adjdedct + src$x5823,
    scorp     = 0, pbusinc = 0, pprofinc = 0, sbusinc = 0, sprofinc = 0,
    idtl      = 2
  )]
  fr[is.na(pui), pui := 0]
  fr[is.na(sui), sui := 0]
  fr
}

load_recode <- function(path, wave) {
  bn <- basename(path)
  if (startsWith(bn, "ftax") && grepl("\\.dta$", bn, ignore.case = TRUE)) {
    fr <- reconstruct_moore(path)
  } else if (grepl("\\.dta$", bn, ignore.case = TRUE)) {
    fr <- as.data.table(haven::read_dta(path))
    setnames(fr, tolower(trimws(names(fr))))
    for (j in names(fr)) set(fr, j = j, value = as.numeric(fr[[j]]))
  } else {
    fr <- fread(path, showProgress = FALSE)
    setnames(fr, tolower(trimws(names(fr))))
    for (j in names(fr)) set(fr, j = j, value = as.numeric(fr[[j]]))
  }
  fr[, `:=`(
    y1      = floor(taxsimid / 100),
    taxunit = round(taxsimid - 100 * floor(taxsimid / 100))
  )]
  stopifnot(anyDuplicated(fr$taxsimid) == 0L, all(fr$year == (wave - 1L)))
  fr
}

primary_units <- function(fr, owners_dt) {
  fields <- intersect(names(fr), c(TAXSIM_COLUMNS, "y1", "taxunit"))
  pri <- copy(fr[taxunit %in% c(0, 1, 2) & y1 %in% owners_dt$y1, ..fields])
  pri[, state := 0]
  if ("statefip" %in% names(pri)) pri[, statefip := NULL]
  pri[, .pt := pmax(proptax, 0)]
  pri[, .denom := sum(.pt), by = y1]
  pri[, .first := as.numeric(taxunit == min(taxunit)), by = y1]
  pri[, share := ifelse(.denom > 0, .pt / .denom, .first)]
  pri[, c(".pt", ".denom", ".first") := NULL]
  pri
}

read_anchor <- function(wave, cache_dir) {
  own <- filter_owners(load_scf_wave(wave))
  rec <- load_recode(fetch_wave(wave, cache_dir), wave)
  pri <- primary_units(rec, own)
  matched <- own$y1 %in% pri$y1
  mr <- sum(own$w[matched]) / sum(own$w)
  if (mr < 0.99) stop(sprintf("%d weighted merge rate %.3f", wave, mr))
  own <- copy(own[matched, .(y1, w, yy1, income, age, value, charity, mortgage_interest_proxy)])
  cat(sprintf("%d SCF: %d owner families, %d tax-unit implicate rows\n",
              wave, uniqueN(own$yy1), nrow(pri)))
  list(owners = own, units = pri)
}

# ---- TAXSIM runner & state-tax helpers ---------------------------------------

salt_cap <- function(year, mstat) {
  if (year < 2018L || year > 2024L) return(NULL)
  ifelse(mstat == 6, 5000, 10000)
}

run_taxsim <- function(exe, returns, column = "fiitax", itemized = FALSE) {
  exe_norm <- normalizePath(exe, winslash = "/", mustWork = TRUE)
  cases <- copy(returns)
  for (dc in intersect(c("y1", "taxunit", "share"), names(cases))) cases[, (dc) := NULL]
  for (j in names(cases)) {
    v <- as.numeric(cases[[j]])
    v[is.na(v)] <- 0
    set(cases, j = j, value = v)
  }

  state_piece <- if ("state_tax_deduction" %in% names(cases)) {
    sp <- cases$state_tax_deduction
    cases[, state_tax_deduction := NULL]
    sp
  } else {
    0
  }

  yr0 <- as.integer(cases$year[1L])
  cap <- salt_cap(yr0, cases$mstat)
  if (!is.null(cap) && all(cases$state == 0)) {
    pt <- pmax(cases$proptax, 0)
    allowed <- pmin(pt + state_piece, cap)
    cases[, proptax := pmin(pt, allowed)]
    cases[, otheritem := otheritem - state_piece + (allowed - proptax)]
  }

  cases[, taxsimid := seq_len(.N)]
  cases[, idtl := if (itemized) 2 else 0]
  if (yr0 >= 2024L) {
    losses <- pmin(cases$otherprop, 0)
    cases[, intrec := intrec + losses]
    cases[, otherprop := otherprop - losses]
  }

  tf_in  <- tempfile("tx7_in_",  fileext = ".csv")
  tf_out <- tempfile("tx7_out_", fileext = ".csv")
  on.exit(unlink(c(tf_in, tf_out)), add = TRUE)

  fmt <- copy(cases)
  for (j in names(fmt)) set(fmt, j = j, value = sprintf("%.4f", fmt[[j]]))
  fwrite(fmt, tf_in, quote = FALSE)

  old_wd <- getwd()
  on.exit(setwd(old_wd), add = TRUE)
  setwd(dirname(exe_norm))
  status <- system2(exe_norm, stdin = tf_in, stdout = tf_out, stderr = FALSE)
  if (!identical(status, 0L)) stop(sprintf("%s failed for %d (exit %d)", basename(exe_norm), yr0, status))

  lines <- readLines(tf_out, warn = FALSE)
  hdr_idx <- which(startsWith(tolower(trimws(lines)), "taxsimid,"))[1L]
  if (is.na(hdr_idx)) stop(sprintf("%s returned no CSV for %d", basename(exe_norm), yr0))
  fr <- fread(text = paste(lines[hdr_idx:length(lines)], collapse = "\n"), showProgress = FALSE)
  setnames(fr, tolower(trimws(names(fr))))
  stopifnot(nrow(fr) == nrow(cases), all(fr$taxsimid == cases$taxsimid), all(fr$year == yr0))

  if (itemized) return(list(fiitax = as.numeric(fr$fiitax), v17 = as.numeric(fr$v17)))
  as.numeric(fr[[column]])
}

robust_state_tax <- function(exe, cases) {
  tryCatch(
    run_taxsim(exe, cases, column = "siitax"),
    error = function(e) {
      if (nrow(cases) == 1L) return(NA_real_)
      mid <- nrow(cases) %/% 2L
      c(robust_state_tax(exe, cases[1:mid]),
        robust_state_tax(exe, cases[(mid + 1L):nrow(cases)]))
    }
  )
}

load_state_weights <- function(path) {
  dt <- fread(path, showProgress = FALSE)
  yrs <- sort(unique(dt$acs_year))
  res <- list()
  for (y in yrs) {
    sub <- dt[acs_year == y]
    wide <- dcast(sub, band ~ taxsim_state, value.var = "share", fill = 0)
    res[[as.character(y)]] <- wide
  }
  res
}

state_weights_for <- function(year, weights) {
  y_chr <- as.character(year)
  if (y_chr %in% names(weights)) return(weights[[y_chr]])
  yrs <- sort(as.integer(names(weights)))
  if (year > yrs[1L] && year < yrs[length(yrs)]) {
    below <- max(yrs[yrs < year])
    above <- min(yrs[yrs > year])
    wb <- copy(weights[[as.character(below)]])
    wa <- copy(weights[[as.character(above)]])
    st_cols <- union(setdiff(names(wb), "band"), setdiff(names(wa), "band"))
    m <- merge(wb, wa, by = "band", all = TRUE, suffixes = c("_b", "_a"))
    out <- data.table(band = m$band)
    for (sc in st_cols) {
      vb <- if (paste0(sc, "_b") %in% names(m)) m[[paste0(sc, "_b")]] else if (sc %in% names(wb)) m[[sc]] else 0
      va <- if (paste0(sc, "_a") %in% names(m)) m[[paste0(sc, "_a")]] else if (sc %in% names(wa)) m[[sc]] else 0
      vb[is.na(vb)] <- 0; va[is.na(va)] <- 0
      out[, (sc) := 0.5 * (vb + va)]
    }
    rs <- rowSums(out[, ..st_cols])
    for (sc in st_cols) set(out, j = sc, value = out[[sc]] / rs)
    return(out)
  }
  weights[[as.character(if (year < yrs[1L]) yrs[1L] else yrs[length(yrs)])]]
}

expected_state_tax <- function(exe, units, hh_y1, hh_band, shares_dt, fallback = NULL) {
  n <- nrow(units)
  expected <- numeric(n)
  covered  <- numeric(n)
  unit_band <- as.character(hh_band[match(units$y1, hh_y1)])
  st_cols <- setdiff(names(shares_dt), "band")

  for (sc in st_cols) {
    sh_vec <- shares_dt[[sc]][match(unit_band, shares_dt$band)]
    sh_vec[is.na(sh_vec)] <- 0
    if (sum(sh_vec) == 0) next
    cases <- copy(units)
    cases[, state := as.integer(sc)]
    liab <- tryCatch(
      run_taxsim(exe, cases, column = "siitax"),
      error = function(e) {
        eng <- if (!is.null(fallback)) fallback else exe
        robust_state_tax(eng, cases)
      }
    )
    valid <- !is.na(liab)
    expected[valid] <- expected[valid] + sh_vec[valid] * pmax(liab[valid], 0)
    covered[valid]  <- covered[valid]  + sh_vec[valid]
  }
  expected / ifelse(covered > 0, covered, 1)
}

weighted_quantile <- function(values, weights, q) {
  ord <- order(values)
  cw  <- cumsum(weights[ord])
  idx <- which(cw >= q * sum(weights))[1L]
  if (is.na(idx)) idx <- length(ord)
  values[ord][idx]
}

rent_shape <- function(price, w, beta, tail = NULL) {
  sh <- (price / 200000)^beta
  if (!is.null(tail)) {
    pivot <- weighted_quantile(price, w, 0.90)
    sh <- sh * (pmax(price / pivot, 1)^(tail - beta))
  }
  sh / weighted.mean(sh, w)
}

mix_anchors <- function(year, anchors, macro) {
  ayrs <- sort(as.integer(names(anchors)))
  past   <- if (any(ayrs <= year)) max(ayrs[ayrs <= year]) else ayrs[1L]
  future <- if (any(ayrs >= year)) min(ayrs[ayrs >= year]) else ayrs[length(ayrs)]
  if (past == future) {
    mix <- list(c(past, 1.0))
    vintage <- if (past == year) "linked_scf" else "projected_last_linked_scf"
  } else {
    f_sh <- (year - past) / (future - past)
    mix <- list(c(past, 1.0 - f_sh), c(future, f_sh))
    vintage <- "between_linked_scf_waves"
  }

  own_list <- list(); uni_list <- list()
  for (m_pair in mix) {
    anc <- as.integer(m_pair[1L]); wt <- m_pair[2L]
    hh  <- copy(anchors[[as.character(anc)]]$owners)
    ret <- copy(anchors[[as.character(anc)]]$units)
    infl <- macro[.(year)]$CPIAUCSL / macro[.(anc)]$CPIAUCSL
    h_yr <- min(year + 1L, 2025L)
    hpi  <- macro[.(h_yr)]$USSTHPI / macro[.(anc + 1L)]$USSTHPI

    hh[, `:=`(
      value                   = value * hpi,
      income                  = income * infl,
      charity                 = charity * infl,
      mortgage_interest_proxy = mortgage_interest_proxy * infl,
      w                       = w * wt,
      y1                      = y1 + anc * 1e8,
      family                  = yy1 + anc * 1e8
    )]
    ret[, y1 := y1 + anc * 1e8]
    for (mc in intersect(MONEY_COLUMNS, names(ret))) {
      set(ret, j = mc, value = as.numeric(ret[[mc]]) * infl)
    }
    ret[, year := as.numeric(year)]
    own_list[[length(own_list) + 1L]] <- hh
    uni_list[[length(uni_list) + 1L]] <- ret
  }
  hh_all  <- rbindlist(own_list, use.names = TRUE)
  ret_all <- rbindlist(uni_list, use.names = TRUE, fill = TRUE)
  for (j in names(ret_all)) {
    if (is.numeric(ret_all[[j]])) set(ret_all, which(is.na(ret_all[[j]])), j, 0)
  }
  list(households = hh_all, units = ret_all, vintage = vintage, mix = mix)
}

summarize_year <- function(fr, masks, real_factor, min_families) {
  total_tax <- sum(fr$incremental_tax * fr$w)
  rows <- list()
  for (nm in names(masks)) {
    sub <- fr[masks[[nm]]]
    n_fam <- uniqueN(sub$family)
    if (n_fam < min_families) next
    w <- sub$w
    inc_tax_m <- weighted.mean(sub$incremental_tax, w)
    tot_inc   <- inc_tax_m * sum(w)
    rows[[length(rows) + 1L]] <- data.table(
      group                        = nm,
      distinct_scf_families        = as.integer(n_fam),
      households                   = sum(w),
      value                        = weighted.mean(sub$value, w),
      gross_rent                   = weighted.mean(sub$gross_rent, w),
      maintenance_depreciation     = weighted.mean(sub$maintenance_depreciation, w),
      taxable_rent                 = weighted.mean(sub$taxable_rent, w),
      incremental_tax              = inc_tax_m,
      itemizer                     = weighted.mean(sub$itemizer, w),
      state_income_tax             = weighted.mean(sub$state_income_tax, w),
      incremental_tax_2024_dollars = inc_tax_m * real_factor,
      total_incremental_tax        = tot_inc,
      share_of_incremental_tax     = if (total_tax != 0) tot_inc / total_tax else NA_real_
    )
  }
  rbindlist(rows, use.names = TRUE)
}

run_year <- function(year, anchors, macro, rent_dt, exe, min_families,
                     state_weights = NULL, state_fallback = NULL) {
  mx <- mix_anchors(year, anchors, macro)
  hh  <- mx$households
  uni <- mx$units
  price <- hh$value
  w     <- hh$w

  cpi <- macro[.(year)]$CPIAUCSL
  real_inc <- hh$income * (macro[.(2003L)]$CPIAUCSL / cpi)
  inc_band <- as.character(cut(real_inc, c(-Inf, 40000, 75000, 125000, 250000, Inf),
                               labels = INCOME_LABELS, right = FALSE))
  age_band <- as.character(cut(hh$age, c(24, 34, 49, 64, Inf), labels = AGE_LABELS, right = TRUE))

  masks <- list(
    all               = rep(TRUE, nrow(hh)),
    top_income_10pct  = hh$income >= weighted_quantile(hh$income, w, 0.90),
    bottom_income_50pct = hh$income <= weighted_quantile(hh$income, w, 0.50)
  )
  for (il in INCOME_LABELS) masks[[paste0("income_", il)]] <- (!is.na(inc_band) & inc_band == il)
  for (al in AGE_LABELS)    masks[[paste0("age_", al)]]    <- (!is.na(age_band) & age_band == al)
  for (il in INCOME_LABELS) {
    for (al in AGE_LABELS) {
      masks[[paste0(il, "__", al)]] <- (!is.na(inc_band) & inc_band == il & !is.na(age_band) & age_band == al)
    }
  }

  src_r <- rent_dt[tax_year == year]
  beta  <- as.numeric(src_r$beta[1L])
  shapes <- list(
    linear          = rent_shape(price, w, 1.0),
    ahs             = rent_shape(price, w, beta),
    ahs_tail_linear = rent_shape(price, w, beta, 1.0)
  )
  avg_val <- weighted.mean(price, w)

  state_treatment <- "none"
  unit_state_tax  <- numeric(nrow(uni))
  if (!is.null(state_weights)) {
    st_band <- as.character(cut(real_inc, STATE_BAND_EDGES, labels = STATE_BAND_LABELS, right = FALSE))
    unit_state_tax <- expected_state_tax(
      exe, uni, hh$y1, st_band, state_weights_for(year, state_weights), state_fallback
    )
    uni[, `:=`(otheritem = otheritem + unit_state_tax, state_tax_deduction = unit_state_tax)]
    state_treatment <- "expected_state_income_tax_deducted"
  }

  base_res <- run_taxsim(exe, uni, itemized = TRUE)
  base_tax <- base_res$fiitax
  hh_item  <- data.table(y1 = uni$y1, it = as.numeric(base_res$v17 > 0))[, .(itemizer = max(it)), by = y1]
  hh_st    <- data.table(y1 = uni$y1, st = unit_state_tax)[, .(state_income_tax = sum(st)), by = y1]
  hh <- merge(hh, hh_item, by = "y1", all.x = TRUE, sort = FALSE)
  hh <- merge(hh, hh_st,   by = "y1", all.x = TRUE, sort = FALSE)

  real_factor <- macro[.(2024L)]$CPIAUCSL / cpi
  idx_hh <- match(uni$y1, hh$y1)

  tagged <- data.table(
    tax_year                 = as.integer(year),
    scf_vintage              = mx$vintage,
    scf_income_year_low      = as.integer(mx$mix[[1L]][1L]),
    scf_income_year_high     = as.integer(mx$mix[[length(mx$mix)]][1L]),
    scf_income_year_high_mix = as.numeric(mx$mix[[length(mx$mix)]][2L]),
    ahs_elasticity           = beta,
    ahs_home_count           = as.integer(src_r$homes[1L]),
    ahs_period_first         = as.integer(src_r$start[1L]),
    ahs_period_last          = as.integer(src_r$end[1L]),
    housing_index_year       = as.integer(min(year + 1L, 2025L)),
    tax_executable           = basename(exe),
    state_tax_treatment      = state_treatment
  )

  all_rows <- list()
  collect <- function(policy, target, costs, gross, expense, extra, cases) {
    liab <- run_taxsim(exe, cases) - base_tax
    eff  <- data.table(y1 = uni$y1, d = liab)[, .(incremental_tax = sum(d)), by = y1]
    fr   <- copy(hh)
    fr[, `:=`(gross_rent = gross, maintenance_depreciation = expense, taxable_rent = extra)]
    fr   <- merge(fr, eff, by = "y1", all.x = TRUE, sort = FALSE)
    sm   <- summarize_year(fr, masks, real_factor, min_families)
    if (nrow(sm) > 0L) {
      sm[, `:=`(policy = policy, gross_anchor = target, expense_rule = costs)]
      all_rows[[length(all_rows) + 1L]] <<- cbind(tagged[rep(1L, nrow(sm))], sm)
    }
  }

  ded_m <- pmax(uni$mortgage - hh$charity[idx_hh] * uni$share, 0)
  intr  <- pmin(ded_m, hh$mortgage_interest_proxy[idx_hh] * uni$share)
  c_mri <- copy(uni); c_mri[, mortgage := mortgage - intr]
  collect("repeal_mortgage_interest", "none", "none", 0, 0, 0, c_mri)

  c_pt  <- copy(uni); c_pt[, proptax := 0]
  collect("repeal_property_tax", "none", "none", 0, 0, 0, c_pt)

  for (nm in names(shapes)) {
    gross <- shapes[[nm]] * 0.06 * avg_val
    cost_specs <- "proportional_to_rent"
    if (nm != "linear") {
      cost_specs <- c(cost_specs, "proportional_to_value_floor", "proportional_to_value_unrestricted")
    }
    for (cs in cost_specs) {
      expense <- if (cs == "proportional_to_rent") (0.025 / 0.06) * gross else 0.025 * price
      extra   <- gross - expense
      if (cs == "proportional_to_value_floor") extra <- pmax(extra, 0)
      extra_u <- extra[idx_hh] * uni$share
      c_sim   <- copy(uni); c_sim[, otherprop := otherprop + extra_u]
      collect(nm, "original_6pct", cs, gross, expense, extra, c_sim)
    }
  }
  res <- rbindlist(all_rows, use.names = TRUE)
  cat(sprintf("%d: %s, beta = %.3f, %d published aggregate cells\n", year, mx$vintage, beta, nrow(res)))
  res
}

# ---- Build concise annual summary matching us_poterba_sinai_annual_summary.csv
build_annual_summary <- function(results) {
  sched_map <- c(linear = "proportional", ahs = "ahs", ahs_tail_linear = "ahs_tail_linear")
  amounts   <- c("incremental_tax", "incremental_tax_2024_dollars", "share_of_incremental_tax")
  tag_cols  <- c("tax_year", "scf_vintage", "scf_income_year_low", "scf_income_year_high",
                 "ahs_elasticity", "ahs_home_count")

  main_dt <- results[gross_anchor == "original_6pct" & expense_rule == "proportional_to_rent" &
                     group %in% c("all", "top_income_10pct", "bottom_income_50pct")]
  main_dt[, sched := unname(sched_map[policy])]

  piv <- unique(main_dt[, ..tag_cols])
  setorder(piv, tax_year)

  for (amt in amounts) {
    for (grp in c("all", "top_income_10pct", "bottom_income_50pct")) {
      for (pol in c("proportional", "ahs", "ahs_tail_linear")) {
        sub <- main_dt[group == grp & sched == pol, .(tax_year, val = get(amt))]
        cname <- paste(grp, pol, amt, sep = "__")
        setnames(sub, "val", cname)
        piv <- merge(piv, sub, by = "tax_year", all.x = TRUE, sort = TRUE)
      }
    }
  }

  rep_dt <- dcast(results[group == "all" & gross_anchor == "none"],
                  tax_year ~ policy, value.var = "incremental_tax")
  piv <- merge(piv, rep_dt, by = "tax_year", all.x = TRUE, sort = TRUE)

  sens_dt <- results[group == "top_income_10pct" & gross_anchor == "original_6pct" &
                     policy != "linear" & expense_rule != "proportional_to_rent"]
  sens_dt[, col := paste0(policy, "__", expense_rule, "__top_income_10pct_tax_share")]
  sens_w <- dcast(sens_dt, tax_year ~ col, value.var = "share_of_incremental_tax")
  piv <- merge(piv, sens_w, by = "tax_year", all.x = TRUE, sort = TRUE)

  base_dt <- results[group == "all" & gross_anchor == "none" & policy == "repeal_mortgage_interest",
                     .(tax_year,
                       owner_itemizer_share           = itemizer,
                       mean_expected_state_income_tax = state_income_tax,
                       mean_home_value                = value)]
  piv <- merge(piv, base_dt, by = "tax_year", all.x = TRUE, sort = TRUE)
  piv[, exclusion_share_of_three_benefits := all__proportional__incremental_tax /
        (all__proportional__incremental_tax + repeal_mortgage_interest + repeal_property_tax)]
  piv
}

main <- function() {
  args <- commandArgs(trailingOnly = TRUE)
  get_arg <- function(flag, default) {
    i <- which(args == flag)
    if (length(i) > 0L && i[1L] < length(args)) args[i[1L] + 1L] else default
  }
  has_flag <- function(flag) flag %in% args

  cache_dir <- get_arg("--cache", CACHE_DIR)
  exe_path  <- get_arg("--exe",   file.path(cache_dir, "taxsim35.exe"))
  rent_path <- get_arg("--rent",  file.path(ANNUAL_DIR, "rent", "annual_rent_schedule.csv"))
  sw_path   <- get_arg("--state-weights", file.path(ANNUAL_DIR, "acs", "state_weights.csv"))
  start_yr  <- as.integer(get_arg("--start", "2003"))
  end_yr    <- as.integer(get_arg("--end",   "2021"))
  min_fam   <- as.integer(get_arg("--min-families", "500"))
  linked_only <- !has_flag("--all-years")
  no_state    <- has_flag("--no-state-tax")

  if (!file.exists(exe_path)) stop("Local NBER TAXSIM executable not found: ", exe_path)

  macro <- annual_series(cache_dir)
  rent_dt <- fread(rent_path, showProgress = FALSE)
  state_weights <- if (no_state) NULL else load_state_weights(sw_path)

  years <- seq(start_yr, end_yr)
  if (linked_only) years <- years[(years + 1L) %in% WAVES]

  before <- max(WAVES[WAVES - 1L <= start_yr], WAVES[1L])
  after  <- min(WAVES[WAVES - 1L >= end_yr],   WAVES[length(WAVES)])
  avail_waves <- WAVES[WAVES >= before & WAVES <= after]

  anchors <- list()
  for (w in avail_waves) {
    anchors[[as.character(w - 1L)]] <- read_anchor(w, cache_dir)
  }

  res_list <- lapply(years, function(yr) {
    run_year(yr, anchors, macro, rent_dt, exe_path, min_fam, state_weights)
  })
  full_res <- rbindlist(res_list, use.names = TRUE)
  summ_dt  <- build_annual_summary(full_res)
  write_cons_csv(summ_dt, "us_poterba_sinai_annual_summary.csv")
  print(summ_dt[, .(tax_year, ahs_elasticity = round(ahs_elasticity, 3),
                    all_prop = round(all__proportional__incremental_tax, 1),
                    all_ahs  = round(all__ahs__incremental_tax, 1),
                    top10_prop = round(top_income_10pct__proportional__share_of_incremental_tax, 3),
                    top10_ahs  = round(top_income_10pct__ahs__share_of_incremental_tax, 3))])
}

if (sys.nframe() == 0L) main()
