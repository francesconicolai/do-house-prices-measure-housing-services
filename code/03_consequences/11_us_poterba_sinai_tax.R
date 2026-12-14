# ==============================================================================
# 11_us_poterba_sinai_tax.R
# Poterba-Sinai Table 1 housing-income sensitivity, 2004 SCF, tax year 2003.
# Port of 11_us_poterba_sinai_tax.py
#
# The archived Federal Reserve public SCF is linked to Kevin Moore's public
# TAXSIM input supplement. NBER's executable receives data only on local stdin.
# Only aggregate tables are written.
#
# Output:
#   out/consequences/scf2004_tax_sensitivity.csv
# ==============================================================================

source("code/03_consequences/00_consequences_helpers.R")

get_temp_root <- function() {
  t <- Sys.getenv("TEMP", unset = Sys.getenv("TMP", unset = dirname(tempdir())))
  normalizePath(t, winslash = "/", mustWork = FALSE)
}

TOOLS_DIR <- file.path(get_temp_root(), "owning_taxsim_20261115")
POTERBA_DIR <- file.path(PATHS$proj, "intl", "tests", "published_implications_20261115", "poterba")
DEFAULT_SCF <- file.path(PATHS$raw, "us_fed_scf_historical_20261115", "raw", "2004", "scf2004s.zip")
DEFAULT_TAXSIM <- file.path(TOOLS_DIR, "taxsim35.exe")
DEFAULT_TAX_UNITS <- file.path(TOOLS_DIR, "txpydata04.dta")
DEFAULT_AHS <- file.path(POTERBA_DIR, "ahs_era_schedule.csv")

PUBLISHED <- matrix(
  c(
    655,  718, 1849, 2992,  6417, 1271,
    650,  922, 1870, 3881,  9529, 2054,
    561, 1253, 2000, 3885, 11163, 2420,
    418, 1812, 2083, 4206,  9976, 1299,
    511, 1146, 1935, 3861, 10293, 1879
  ),
  nrow = 5L, ncol = 6L, byrow = TRUE
)
AGE_BINS    <- c("25-34", "35-49", "50-64", "65+", "all")
INCOME_BINS <- c("<40k", "40-75k", "75-125k", "125-250k", "250k+", "all")

load_scf <- function(path) {
  cols_want <- c("Y1", "YY1", "X14", "X501", "X701", "X716", "X7133", "X7134",
                 "X5729", "X42001", "X5823", "X805", "X905", "X1005",
                 "X816", "X916", "X1016")
  td <- tempfile("scf04_")
  dir.create(td)
  on.exit(unlink(td, recursive = TRUE), add = TRUE)
  zf_list <- unzip(path, list = TRUE)
  member <- zf_list$Name[grepl("\\.dta$", zf_list$Name, ignore.case = TRUE)][1L]
  unzip(path, files = member, exdir = td)
  dta_path <- file.path(td, member)

  hdr <- names(haven::read_dta(dta_path, n_max = 0L))
  hdr_map <- setNames(hdr, tolower(hdr))
  sel <- unname(hdr_map[tolower(cols_want)])
  dt <- as.data.table(haven::read_dta(dta_path, col_select = tidyselect::all_of(sel)))
  setnames(dt, tolower(names(dt)))
  for (j in names(dt)) set(dt, j = j, value = as.numeric(dt[[j]]))

  dt[, value := x716]
  partial <- (dt$x701 == -7) & (dt$x7133 == 1)
  dt[partial, value := value * pmin(pmax(x7134, 0), 10000) / 10000]

  bal <- pmax(dt$x805, 0) + pmax(dt$x905, 0) + pmax(dt$x1005, 0)
  keep <- (dt$x501 == 3) & (dt$x14 >= 25) & (dt$value > 0) & (bal <= 1.5 * dt$value)
  dt <- copy(dt[keep])
  setnames(dt, c("x14", "x5729", "x42001", "x5823"), c("age", "income", "w", "charity"))
  dt[, `:=`(
    y1      = as.numeric(y1),
    yy1     = as.numeric(yy1),
    w       = w / 5,
    charity = pmax(charity, 0),
    mortgage_interest_proxy =
      pmax(x805, 0)  * (pmax(x816, 0)  / 10000) +
      pmax(x905, 0)  * (pmax(x916, 0)  / 10000) +
      pmax(x1005, 0) * (pmax(x1016, 0) / 10000),
    implicate = as.integer(round(y1) %% 10)
  )]
  dt[, age_bin := as.character(cut(
    age, breaks = c(24, 34, 49, 64, Inf), labels = AGE_BINS[-5L], right = TRUE
  ))]
  dt[, income_bin := as.character(cut(
    income, breaks = c(-Inf, 40000, 75000, 125000, 250000, Inf),
    labels = INCOME_BINS[-6L], right = FALSE
  ))]
  setorder(dt, y1)
  dt
}

load_units <- function(path, owners) {
  src <- as.data.table(haven::read_dta(path))
  setnames(src, tolower(names(src)))
  for (drop_col in intersect(c("rep", "y1", "x42001", "idtl"), names(src))) {
    src[, (drop_col) := NULL]
  }
  for (j in names(src)) set(src, j = j, value = as.numeric(src[[j]]))
  src[, `:=`(
    y1      = floor(taxsimid / 100),
    taxunit = round(taxsimid - 100 * floor(taxsimid / 100))
  )]
  src <- src[y1 %in% owners$y1 & taxunit <= 2]
  stopifnot(anyDuplicated(src$taxsimid) == 0L, all(src$year == 2003))

  src[, .pt := pmax(proptax, 0)]
  src[, .denom := sum(.pt), by = y1]
  src[, .first := as.numeric(taxunit == min(taxunit)), by = y1]
  src[, share := ifelse(.denom > 0, .pt / .denom, .first)]
  chk <- src[, .(s = sum(share)), by = y1]
  stopifnot(all(abs(chk$s - 1) < 1e-8))
  src[, c(".pt", ".denom", ".first") := NULL]
  src
}

run_taxsim <- function(exe, cases) {
  exe_norm <- normalizePath(exe, winslash = "/", mustWork = TRUE)
  base <- copy(cases)
  for (dc in intersect(c("y1", "taxunit", "share"), names(base))) base[, (dc) := NULL]
  for (j in names(base)) {
    v <- as.numeric(base[[j]])
    v[is.na(v)] <- 0
    set(base, j = j, value = v)
  }
  base[, taxsimid := seq_len(.N)]
  base[, idtl := 0]
  base[.N, idtl := 10]

  tf_in  <- tempfile("taxsim_in_",  fileext = ".csv")
  tf_out <- tempfile("taxsim_out_", fileext = ".csv")
  on.exit(unlink(c(tf_in, tf_out)), add = TRUE)

  # Format numeric columns to 4 decimals matching Python float_format='%.4f'
  fmt <- copy(base)
  for (j in names(fmt)) set(fmt, j = j, value = sprintf("%.4f", fmt[[j]]))
  fwrite(fmt, tf_in, quote = FALSE)

  old_wd <- getwd()
  on.exit(setwd(old_wd), add = TRUE)
  setwd(dirname(exe_norm))
  status <- system2(exe_norm, stdin = tf_in, stdout = tf_out, stderr = FALSE)
  if (!identical(status, 0L)) stop("TAXSIM failed with exit code ", status)

  lines <- readLines(tf_out, warn = FALSE)
  hdr_idx <- which(startsWith(tolower(trimws(lines)), "taxsimid,"))[1L]
  if (is.na(hdr_idx)) stop("TAXSIM returned no CSV header")
  out <- fread(text = paste(lines[hdr_idx:length(lines)], collapse = "\n"), showProgress = FALSE)
  stopifnot(nrow(out) == nrow(cases), all(out$taxsimid == base$taxsimid))
  out
}

rent_fixed_gross <- function(owners, beta, tail_beta = NULL) {
  val <- owners$value
  w   <- owners$w
  shape <- (val / 200000)^beta
  if (!is.null(tail_beta)) {
    ord <- order(val)
    cw  <- cumsum(w[ord])
    idx <- which(cw >= 0.90 * sum(w))[1L]
    pivot <- val[ord][idx]
    shape <- shape * (pmax(val / pivot, 1)^(tail_beta - beta))
  }
  gross <- shape * (0.06 * weighted.mean(val, w) / weighted.mean(shape, w))
  stopifnot(abs(weighted.mean(gross, w) - 0.06 * weighted.mean(val, w)) < 1e-6)
  gross
}

simulate_tax <- function(exe, owners, units, beta_values) {
  baseline <- run_taxsim(exe, units)
  base_by_hh <- data.table(y1 = units$y1, fiitax = baseline$fiitax)[, .(baseline_income_tax = sum(fiitax)), by = y1]
  owners <- merge(owners, base_by_hh, by = "y1", all.x = TRUE, sort = TRUE)

  results <- list()
  for (beta_tag in names(beta_values)) {
    beta <- beta_values[[beta_tag]]
    gross <- rent_fixed_gross(owners, beta, tail_beta = if (beta_tag == "ahs_tail_unit") 1.0 else NULL)

    for (cost_tag in c("share_of_value", "share_of_rent", "share_of_value_floor")) {
      if (beta_tag == "proportional" && cost_tag != "share_of_value") next
      cost <- if (cost_tag == "share_of_rent") (0.025 / 0.06) * gross else 0.025 * owners$value
      raw_net <- gross - cost
      net <- if (cost_tag == "share_of_value_floor") pmax(raw_net, 0) else raw_net

      defs <- c("add_net_rent")
      if (beta_tag %in% c("proportional", "ahs_1997_2009", "ahs_tail_unit")) {
        defs <- c(defs, "landlord_deductions")
      }

      idx_hh <- match(units$y1, owners$y1)
      for (def in defs) {
        cases <- copy(units)
        extra <- net[idx_hh] * cases$share
        if (def == "landlord_deductions") {
          ded_max <- pmax(cases$mortgage - owners$charity[idx_hh] * cases$share, 0)
          interest <- pmin(ded_max, owners$mortgage_interest_proxy[idx_hh] * cases$share)
          prop_tax <- pmax(cases$proptax, 0)
          cases[, mortgage := mortgage - interest]
          cases[, proptax  := proptax  - prop_tax]
          extra <- extra - interest - prop_tax
        }
        cases[, otherprop := ifelse(is.na(otherprop), 0, otherprop) + extra]
        fitted <- run_taxsim(exe, cases)
        chg_dt <- data.table(y1 = cases$y1, dtax = fitted$fiitax - baseline$fiitax)[, .(tax_change = sum(dtax)), by = y1]

        fr <- copy(owners)
        fr[, `:=`(gross = gross, expense = cost, taxable_net = net, unfloored = raw_net)]
        fr <- merge(fr, chg_dt, by = "y1", all.x = TRUE, sort = TRUE)
        label <- paste(beta_tag, cost_tag, def, sep = "__")
        results[[label]] <- fr
      }
    }
  }
  results
}

summarize_tax <- function(results, beta_values) {
  out <- list()
  for (label in names(results)) {
    parts <- strsplit(label, "__", fixed = TRUE)[[1L]]
    beta_tag <- parts[1L]; costs <- parts[2L]; def <- parts[3L]
    base_fr <- results[[paste("proportional", "share_of_value", def, sep = "__")]]
    fr <- copy(results[[label]])
    fr[, diff_to_proportional := tax_change - base_fr$tax_change]
    total_rev <- sum(fr$tax_change * fr$w)

    for (ai in seq_along(AGE_BINS)) {
      age_lbl <- AGE_BINS[ai]
      for (ii in seq_along(INCOME_BINS)) {
        inc_lbl <- INCOME_BINS[ii]
        d <- if (age_lbl == "all") fr else fr[age_bin == age_lbl]
        if (inc_lbl != "all") d <- d[income_bin == inc_lbl]
        if (nrow(d) == 0L) next
        w <- d$w
        tot_inc_tax <- sum(d$tax_change * w)
        out[[length(out) + 1L]] <- data.table(
          spec                  = label,
          rate_schedule         = beta_tag,
          beta                  = beta_values[[beta_tag]],
          costs                 = costs,
          definition            = def,
          age                   = age_lbl,
          income                = inc_lbl,
          families              = uniqueN(d$yy1),
          implicate_rows        = nrow(d),
          weighted_households   = sum(w),
          share_negative_net    = weighted.mean(as.numeric(d$unfloored < 0), w),
          share_incremental_tax = tot_inc_tax / total_rev,
          total_incremental_tax = tot_inc_tax,
          original_poterba_sinai = PUBLISHED[ai, ii],
          value                 = weighted.mean(d$value, w),
          gross                 = weighted.mean(d$gross, w),
          expense               = weighted.mean(d$expense, w),
          taxable_net           = weighted.mean(d$taxable_net, w),
          tax_change            = weighted.mean(d$tax_change, w),
          diff_to_proportional  = weighted.mean(d$diff_to_proportional, w)
        )
      }
    }
  }
  rbindlist(out, use.names = TRUE)
}

main <- function() {
  args <- commandArgs(trailingOnly = TRUE)
  get_arg <- function(flag, default) {
    i <- which(args == flag)
    if (length(i) > 0L && i[1L] < length(args)) args[i[1L] + 1L] else default
  }

  scf_path  <- get_arg("--scf",       DEFAULT_SCF)
  exe_path  <- get_arg("--taxsim",    DEFAULT_TAXSIM)
  unit_path <- get_arg("--tax-units", DEFAULT_TAX_UNITS)
  ahs_path  <- get_arg("--ahs",       DEFAULT_AHS)

  if (!file.exists(exe_path))  stop("Local NBER TAXSIM executable not found: ", exe_path)
  if (!file.exists(scf_path))  stop("2004 SCF zip not found: ", scf_path)
  if (!file.exists(unit_path)) stop("Moore 2004 TAXSIM units file not found: ", unit_path)
  if (!file.exists(ahs_path))  stop("AHS era schedule not found: ", ahs_path)

  ahs <- fread(ahs_path)[start == 1997L & end == 2009L & max_gap == 4L &
                         sample == "one unit" & scale == "national" & method == "iv"]
  beta_ahs <- as.numeric(ahs$beta[1L])
  beta_values <- list(
    proportional  = 1.0,
    ahs_1997_2009 = beta_ahs,
    low_408       = 0.408,
    high_750      = 0.75,
    ahs_tail_unit = beta_ahs
  )

  owners <- load_scf(scf_path)
  units  <- load_units(unit_path, owners)
  owners <- owners[y1 %in% units$y1]
  cat(sprintf("Owner families: %d | implicate rows: %d | matched primary-unit returns: %d\n",
              uniqueN(owners$yy1), nrow(owners), nrow(units)))

  results   <- simulate_tax(exe_path, owners, units, beta_values)
  summaries <- summarize_tax(results, beta_values)
  write_cons_csv(summaries, "scf2004_tax_sensitivity.csv")
  print(summaries[age == "all" & income %in% c("all", "250k+", "<40k"),
                  .(spec, income, tax_change = round(tax_change, 2),
                    diff_to_proportional = round(diff_to_proportional, 2),
                    share_incremental_tax = round(share_incremental_tax, 4))])
}

if (sys.nframe() == 0L) main()
