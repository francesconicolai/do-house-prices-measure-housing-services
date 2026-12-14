# ==============================================================================
# 16b_us_regulation_1980_2023.R
# Regulation capitalisation test (1980-2023): are regulation effects on housing
# supply overstated when estimated from house prices rather than rents?
# (Section 7.4)
#
# Ported from 16b_us_regulation_1980_2023.py.
# Outputs:
#   out/consequences/regulation_capitalisation_reduced.csv
#   out/consequences/regulation_capitalisation_iv.csv
#   out/consequences/regulation_capitalisation_expect.csv
#   out/consequences/regulation_capitalisation_levels.csv
#   out/consequences/regulation_capitalisation_saiz.csv
# ==============================================================================

source("code/03_consequences/00_consequences_helpers.R")

set.seed(20261115L)
NB <- 300L

G_DIR   <- file.path(PATHS$raw, "boundaries", "us_puma_tract_census")
RAW_DEC <- file.path(PATHS$raw, "us_census_decennial_pums", "raw")

cbsa_file <- file.path(PATHS$raw, "boundaries", "us_cbsa_census", "raw", "list1_2023.xlsx")
C_cbsa <- as.data.table(readxl::read_excel(cbsa_file, skip = 2L, col_types = "text"))
C_cbsa <- C_cbsa[!is.na(`FIPS County Code`) & `Metropolitan/Micropolitan Statistical Area` == "Metropolitan Statistical Area"]
C_cbsa[, cty := paste0(`FIPS State Code`, `FIPS County Code`)]

# ---------------- 1. Saiz measures on 2023 MSAs ----------------
S_saiz <- as.data.table(haven::read_dta(file.path(PATHS$raw, "us_saiz_supply", "raw", "saiz_supply.dta")))
S_saiz[, code := sprintf("%04d", as.integer(msanecma))]
S_saiz[, `:=`(
  unaval     = as.numeric(unaval),
  WRLURI     = as.numeric(WRLURI),
  elasticity = as.numeric(elasticity),
  msaname    = as.character(msaname)
)]

c2a <- setNames(paste0("M", C_cbsa$`CBSA Code`), C_cbsa$cty)
pums_dirs <- sort(list.dirs(file.path(RAW_DEC, "2000_5pct"), full.names = TRUE, recursive = FALSE))

row_chunks <- lapply(pums_dirs, function(dpath) {
  dname <- basename(dpath)
  zf <- file.path(dpath, paste0("all_", dname, ".zip"))
  if (!file.exists(zf)) return(NULL)
  zlist <- unzip(zf, list = TRUE)$Name
  target <- zlist[startsWith(toupper(zlist), "PUMEQ5")][1L]
  con_z <- unz(zf, target, open = "rb")
  on.exit(close(con_z), add = TRUE)
  lines <- readLines(con_z, warn = FALSE, encoding = "latin1")
  keep <- (trimws(substr(lines, 1L, 4L)) == "781") & (nchar(lines) > 62L)
  lines <- lines[keep]
  if (length(lines) == 0L) return(NULL)
  J <- trimws(substr(lines, 46L, 49L))
  K <- trimws(substr(lines, 51L, 54L))
  L <- trimws(substr(lines, 55L, 63L))
  data.table(
    cty   = paste0(substr(lines, 6L, 7L), substr(lines, 21L, 23L)),
    msa99 = ifelse(nzchar(K), K, J),
    pop   = ifelse(grepl("^[0-9]+$", L), as.integer(L), 0L)
  )
})
X_saiz <- rbindlist(row_chunks)
X_saiz[cty == "12025", cty := "12086"]
X_saiz[, area := unname(c2a[cty])]
X_saiz <- X_saiz[!is.na(area)]
X_saiz <- merge(X_saiz, S_saiz[, .(code, unaval, WRLURI, elasticity)],
                by.x = "msa99", by.y = "code", all.x = TRUE)
X_saiz[, cov := as.numeric(!is.na(unaval)) * pop]
for (v in c("unaval", "WRLURI", "elasticity")) {
  X_saiz[, (paste0(v, "_p")) := ifelse(is.na(get(v)), 0, get(v)) * pop]
}

A0 <- X_saiz[, .(
  pop          = sum(pop),
  cov          = sum(cov),
  unaval_p     = sum(unaval_p),
  WRLURI_p     = sum(WRLURI_p),
  elasticity_p = sum(elasticity_p)
), by = area]
for (v in c("unaval", "WRLURI", "elasticity")) {
  A0[, (v) := ifelse(cov == 0, NA_real_, get(paste0(v, "_p")) / cov)]
}
A0[, coverage := cov / pop]

NE <- S_saiz[grepl("NECMA", msaname)]
NE[, city := trimws(sub("[-,].*", "", msaname))]
T_cbsa <- unique(C_cbsa[, .(`CBSA Code`, `CBSA Title`)], by = "CBSA Code")
T_cbsa[, city := trimws(sub("[-,].*", "", `CBSA Title`))]
NE_m <- merge(NE[, .(city, unaval, WRLURI, elasticity)], T_cbsa[, .(city, cbsa = `CBSA Code`)], by = "city")
if (nrow(NE_m) > 0L) {
  for (i in seq_len(nrow(NE_m))) {
    ar <- paste0("M", NE_m$cbsa[i])
    if (ar %in% A0$area) {
      A0[area == ar, `:=`(
        unaval = NE_m$unaval[i], WRLURI = NE_m$WRLURI[i],
        elasticity = NE_m$elasticity[i], coverage = 1.0
      )]
    } else {
      A0 <- rbindlist(list(A0, data.table(
        area = ar, pop = NA_real_, cov = NA_real_,
        unaval_p = NA_real_, WRLURI_p = NA_real_, elasticity_p = NA_real_,
        unaval = NE_m$unaval[i], WRLURI = NE_m$WRLURI[i],
        elasticity = NE_m$elasticity[i], coverage = 1.0
      )), use.names = TRUE)
    }
  }
}
SA <- A0[!is.na(coverage) & coverage >= 0.5, .(area, unaval, WRLURI, elasticity)]

# ---------------- 2. Employment by area x sector, all five dates ----------------
pmap <- function(fname) {
  tg <- fread(file.path(G_DIR, fname), colClasses = "character", encoding = "UTF-8")
  setnames(tg, 1L, sub("^\ufeff", "", names(tg)[1L]))
  tg[, cty  := paste0(STATEFP, COUNTYFP)]
  tg[, puma := paste0(STATEFP, "_", PUMA5CE)]
  tg <- merge(tg, C_cbsa[, .(cty, cbsa_code = `CBSA Code`)], by = "cty", all.x = TRUE)
  tg[, area := ifelse(!is.na(cbsa_code), paste0("M", cbsa_code), paste0("N", STATEFP))]
  cnt <- tg[, .(n = .N), by = .(puma, area)]
  setorder(cnt, puma, -n, -area)
  pa <- unique(cnt, by = "puma")
  setNames(pa$area, pa$puma)
}

EMP <- list()
for (y in c(1980L, 1990L, 2000L)) {
  D_ind <- read_parquet_dt(file.path(PATHS$built, sprintf("decennial_industry_%d.parquet", y)))
  D_ind[, `:=`(state = as.character(state), geo = as.character(geo))]
  xw_path <- resolve_upstream(sprintf("intl/us_acs/results/decennial_area_xwalk_%d.csv", y))
  xw <- fread(xw_path, colClasses = list(character = c("state", "geo")))
  xw[, state := sprintf("%02s", state)]
  xw[, state := gsub(" ", "0", state)]
  gw <- if (y == 1980L) 3L else 5L
  xw[, geo := gsub(" ", "0", sprintf(paste0("%0", gw, "s"), geo))]
  m_dt <- merge(D_ind, xw[, .(state, geo, area)], by = c("state", "geo"))
  agg <- m_dt[, .(emp = sum(emp, na.rm = TRUE)), by = .(area, sector)]
  EMP[[as.character(y)]] <- dcast(agg, area ~ sector, value.var = "emp", fill = 0)
}

for (spec_y in list(
  list(y = 2013L, f = "2010_Census_Tract_to_2010_PUMA.txt"),
  list(y = 2023L, f = "2020_Census_Tract_to_2020_PUMA.txt")
)) {
  D_ind <- read_parquet_dt(file.path(PATHS$built, sprintf("acs_industry_%d.parquet", spec_y$y)))
  pm <- pmap(spec_y$f)
  D_ind[, area := unname(pm[as.character(geo)])]
  agg <- D_ind[!is.na(area), .(emp = sum(emp, na.rm = TRUE) * 5), by = .(area, sector)]
  EMP[[as.character(spec_y$y)]] <- dcast(agg, area ~ sector, value.var = "emp", fill = 0)
}

bartik <- function(t0, t1) {
  e0_dt <- EMP[[as.character(t0)]]
  e1_dt <- EMP[[as.character(t1)]]
  areas <- intersect(e0_dt$area, e1_dt$area)
  cols  <- intersect(setdiff(names(e0_dt), "area"), setdiff(names(e1_dt), "area"))
  e0 <- as.matrix(e0_dt[match(areas, e0_dt$area), ..cols])
  e1 <- as.matrix(e1_dt[match(areas, e1_dt$area), ..cols])
  n0 <- colSums(e0)
  n1 <- colSums(e1)
  g  <- log(sweep(-e1, 2L, n1, "+") / sweep(-e0, 2L, n0, "+"))
  tot0 <- rowSums(e0)
  tot1 <- rowSums(e1)
  sh <- e0 / tot0
  data.table(area = areas, B = rowSums(sh * g), dlnN = log(tot1 / tot0), emp0 = tot0)
}

# ---------------- 3. Indices and households ----------------
I_dt <- read_parquet_dt(file.path(PATHS$built, "area_indices_harmonised.parquet"))
D80  <- fread(resolve_upstream("intl/us_acs/results/decadal_1980_2000_areas.csv"))
DM   <- fread(resolve_upstream("intl/us_acs/results/decadal_metro_areas.csv"))

W80_map <- setNames(as.numeric(D80$emp_1980), D80$area)
W80_med <- median(W80_map, na.rm = TRUE)

HH_list <- list(
  "1980" = setNames(as.numeric(D80$hh_1980), D80$area),
  "1990" = setNames(as.numeric(D80$hh_1990), D80$area),
  "2000" = setNames(as.numeric(D80$hh_2000), D80$area),
  "2013" = setNames(as.numeric(DM$hh_0),     DM$area),
  "2023" = setNames(as.numeric(DM$hh_1),     DM$area)
)

YRS <- c(1980L, 1990L, 2000L, 2013L, 2023L)
lev_map <- function(var, y) {
  sub_dt <- I_dt[year == y]
  s <- as.numeric(sub_dt[[var]])
  w <- unname(W80_map[sub_dt$area])
  w[is.na(w)] <- W80_med
  ok <- !is.na(s)
  mu <- weighted.mean(s[ok], w[ok])
  setNames(s - mu, sub_dt$area)
}

L_maps <- list()
for (v in c("h_value_sf", "h_contract", "sf_rent_recent", "sf_rent_all")) {
  for (y in YRS) {
    L_maps[[paste0(v, "_", y)]] <- lev_map(v, y)
  }
}
getL <- function(v, y, areas) unname(L_maps[[paste0(v, "_", y)]][areas])

DEC <- list(c(1980L, 1990L), c(1990L, 2000L), c(2000L, 2013L), c(2013L, 2023L))
P_list <- lapply(DEC, function(pr) {
  t0 <- pr[1L]; t1 <- pr[2L]
  d <- bartik(t0, t1)
  ar <- d$area
  d[, `:=`(
    dv        = getL("h_value_sf",     t1, ar) - getL("h_value_sf",     t0, ar),
    dr        = getL("h_contract",     t1, ar) - getL("h_contract",     t0, ar),
    dsfr      = getL("sf_rent_recent", t1, ar) - getL("sf_rent_recent", t0, ar),
    dsfa      = getL("sf_rent_all",    t1, ar) - getL("sf_rent_all",    t0, ar),
    dlnHH     = log(unname(HH_list[[as.character(t1)]][ar]) / unname(HH_list[[as.character(t0)]][ar])),
    pr0       = getL("h_value_sf",     t0, ar) - getL("h_contract",     t0, ar),
    v0        = getL("h_value_sf",     t0, ar),
    dr_next   = NA_real_,
    dv_next   = NA_real_,
    dsfr_next = NA_real_,
    dr_next2  = NA_real_,
    period    = sprintf("%d-%d", t0, t1),
    w         = unname(W80_map[ar])
  )]
  d[, `:=`(gap = dv - dr, gap_sf = dv - dsfr, gap_sfa = dv - dsfa)]
  idx_t1 <- match(t1, YRS)
  if (idx_t1 + 1L <= length(YRS)) {
    t2 <- YRS[idx_t1 + 1L]
    d[, `:=`(
      dr_next   = getL("h_contract",     t2, ar) - getL("h_contract",     t1, ar),
      dv_next   = getL("h_value_sf",     t2, ar) - getL("h_value_sf",     t1, ar),
      dsfr_next = getL("sf_rent_recent", t2, ar) - getL("sf_rent_recent", t1, ar)
    )]
  }
  if (idx_t1 + 2L <= length(YRS)) {
    t3 <- YRS[idx_t1 + 2L]
    d[, dr_next2 := getL("h_contract", t3, ar) - getL("h_contract", t1, ar)]
  }
  merge(d, SA, by = "area")
})

P <- rbindlist(P_list, use.names = TRUE)
P <- P[!is.na(w) & !is.na(dv) & !is.na(dr) & !is.na(B)]
keep_areas <- P[, .(np = uniqueN(period)), by = area][np == 4L, area]
P <- P[area %in% keep_areas]
setorder(P, period, area)

xw2000 <- fread(resolve_upstream("intl/us_acs/results/decennial_area_xwalk_2000.csv"),
                colClasses = list(character = "state"))
xw2000[, state := gsub(" ", "0", sprintf("%02s", state))]
st_mode <- xw2000[, .(n = .N), by = .(area, state)][order(area, -n, state)][, .SD[1L], by = area]
st_map <- setNames(st_mode$state, st_mode$area)
P[, state := unname(st_map[area])]

DIV_DEF <- list(
  "1" = c("09", "23", "25", "33", "44", "50"),
  "2" = c("34", "36", "42"),
  "3" = c("17", "18", "26", "39", "55"),
  "4" = c("19", "20", "27", "29", "31", "38", "46"),
  "5" = c("10", "11", "12", "13", "24", "37", "45", "51", "54"),
  "6" = c("01", "21", "28", "47"),
  "7" = c("05", "22", "40", "48"),
  "8" = c("04", "08", "16", "30", "32", "35", "49", "56"),
  "9" = c("02", "06", "15", "41", "53")
)
div_map <- unlist(lapply(names(DIV_DEF), function(d_id) setNames(rep(d_id, length(DIV_DEF[[d_id]])), DIV_DEF[[d_id]])))
P[, div := unname(div_map[state])]

b80 <- P[period == "1980-1990"]
for (spec_v in list(c("unaval", "u_z"), c("WRLURI", "W_z"))) {
  v <- spec_v[1L]; zname <- spec_v[2L]
  mu <- weighted.mean(b80[[v]], b80$w)
  sd_w <- sqrt(weighted.mean((b80[[v]] - mu)^2, b80$w))
  P[, (zname) := (get(v) - mu) / sd_w]
}

P[, Bc := B - weighted.mean(B, w), by = period]
P[, `:=`(
  Bu = Bc * u_z, Br = Bc * W_z,
  Bu_raw = B * u_z, Br_raw = B * W_z,
  N_u = dlnN * u_z, N_r = dlnN * W_z
)]
for (p_ in unique(P$period)) {
  P[, (paste0("u_", p_)) := u_z * as.numeric(period == p_)]
  P[, (paste0("W_", p_)) := W_z * as.numeric(period == p_)]
}

cat(sprintf("panel areas %d total rows %d\n", uniqueN(P$area), nrow(P)))

# ---------------- 4. Estimation & bootstrap helpers ----------------
resid_w <- function(M, fe_vec, w) {
  if (is.null(fe_vec)) {
    mu <- colSums(M * w) / sum(w)
    return(sweep(M, 2L, mu, "-"))
  }
  out <- M
  for (g in unique(fe_vec)) {
    idx <- which(fe_vec == g)
    wg <- w[idx]
    mu <- colSums(M[idx, , drop = FALSE] * wg) / sum(wg)
    out[idx, ] <- sweep(M[idx, , drop = FALSE], 2L, mu, "-")
  }
  out
}

wls_est <- function(y, X, w) {
  Xw <- X * w
  as.numeric(solve(crossprod(X, Xw), crossprod(Xw, y)))
}

controls_cols <- function(d, pooled) {
  if (!pooled) return(c("u_z", "W_z"))
  ps <- sort(unique(d$period))
  c(paste0("u_", ps), paste0("W_", ps))
}

red_f <- function(d, y, x, ctl, fe, w) {
  cols <- c(y, x, ctl)
  M <- resid_w(as.matrix(d[, ..cols]), fe, w)
  wls_est(M[, 1L], M[, -1L, drop = FALSE], w)
}

iv_f <- function(d, y, endog, inst, exog, fe, w, want_F = FALSE) {
  cols <- c(y, endog, exog, inst)
  M <- resid_w(as.matrix(d[, ..cols]), fe, w)
  ne <- length(endog)
  nx <- length(exog)
  yy <- M[, 1L]
  Xn <- M[, 2L:(1L + ne), drop = FALSE]
  Xe <- if (nx > 0L) M[, (2L + ne):(1L + ne + nx), drop = FALSE] else NULL
  Z  <- M[, (2L + ne + nx):ncol(M), drop = FALSE]
  XX <- if (nx > 0L) cbind(Xn, Xe) else Xn
  ZZ <- if (nx > 0L) cbind(Z, Xe) else Z
  Zw <- ZZ * w
  Pz <- ZZ %*% solve(crossprod(ZZ, Zw), crossprod(Zw, XX))
  b  <- as.numeric(solve(crossprod(Pz, XX * w), crossprod(Pz, yy * w)))[seq_len(ne)]
  if (!want_F) return(b)
  F_vec <- numeric(ne)
  for (k in seq_len(ne)) {
    xk <- Xn[, k]
    r1 <- xk - as.numeric(ZZ %*% wls_est(xk, ZZ, w))
    rss1 <- sum(w * r1^2)
    r0 <- if (nx > 0L) xk - as.numeric(Xe %*% wls_est(xk, Xe, w)) else xk
    rss0 <- sum(w * r0^2)
    F_vec[k] <- ((rss0 - rss1) / ncol(Z)) / (rss1 / (length(xk) - ncol(ZZ) - 1L))
  }
  list(b = b, F = F_vec)
}

boot_ci <- function(d, fn, k) {
  w <- as.numeric(d$w)
  sts <- as.character(d$state)
  us <- sort(unique(sts))
  si <- match(sts, us)
  est <- fn(d, w)[seq_len(k)]
  B_mat <- matrix(NA_real_, nrow = NB, ncol = k)
  for (i in seq_len(NB)) {
    wb <- w * rexp(length(us), rate = 1)[si]
    B_mat[i, ] <- fn(d, wb)[seq_len(k)]
  }
  list(
    est = est,
    lo  = apply(B_mat, 2L, quantile, probs = 0.025, names = FALSE),
    hi  = apply(B_mat, 2L, quantile, probs = 0.975, names = FALSE)
  )
}

SAMPLES <- list(
  "1980-1990"                          = P$period == "1980-1990",
  "1990-2000"                          = P$period == "1990-2000",
  "2000-2013"                          = P$period == "2000-2013",
  "2013-2023"                          = P$period == "2013-2023",
  "pooled 1980-2013 (decade effects)"  = P$period != "2013-2023",
  "pooled 1980-2023 (decade effects)"  = !is.na(P$period)
)
RC <- c("06", "36", "34", "25", "11", "24")

# ---------------- T1, T3, T4, T6: Reduced forms ----------------
red_rows <- list()
variants <- list(
  list(vname = "baseline",                           drop_rc = FALSE, divfe = FALSE, extra = character(0)),
  list(vname = "excluding rent-control states",      drop_rc = TRUE,  divfe = FALSE, extra = character(0)),
  list(vname = "division x decade effects",          drop_rc = FALSE, divfe = TRUE,  extra = character(0)),
  list(vname = "initial price-rent and price level", drop_rc = FALSE, divfe = FALSE, extra = c("pr0", "v0"))
)
OUT_ALL <- c("dv", "dr", "gap", "dsfr", "gap_sf", "dsfa", "gap_sfa", "dlnHH", "dlnN")
OUT_SUB <- c("dv", "dr", "gap", "gap_sf", "dlnHH")

for (vr in variants) {
  outs <- if (vr$vname == "baseline") OUT_ALL else OUT_SUB
  for (sname in names(SAMPLES)) {
    pooled <- startsWith(sname, "pooled")
    for (y in outs) {
      d <- copy(P[SAMPLES[[sname]]])
      if (vr$drop_rc) d <- d[!(state %in% RC)]
      d <- d[!is.na(get(y))]
      ext <- character(0)
      for (cc in vr$extra) {
        for (p_ in unique(d$period)) {
          cname <- paste0(cc, "_", p_)
          d[, (cname) := get(cc) * as.numeric(period == p_)]
          ext <- c(ext, cname)
        }
      }
      fe <- if (vr$divfe) paste0(d$period, "_", d$div) else if (pooled) d$period else NULL
      x_cols <- c("Bc", "Bu", "Br")
      ctl <- c(controls_cols(d, pooled), ext)
      nk <- if (pooled) 3L else 5L
      res <- boot_ci(d, function(q, w) red_f(q, y, x_cols, ctl, fe, w), nk)
      nms <- if (pooled) c("B", "B x land", "B x regulation") else c("B", "B x land", "B x regulation", "land main", "regulation main")
      for (k in seq_along(nms)) {
        red_rows[[length(red_rows) + 1L]] <- data.table(
          variant = vr$vname, sample = sname, outcome = y, term = nms[k],
          estimate = res$est[k], lo = res$lo[k], hi = res$hi[k], n = nrow(d)
        )
      }
    }
  }
  cat("reduced forms done:", vr$vname, "\n")
}
write_cons_csv(rbindlist(red_rows), "regulation_capitalisation_reduced.csv")

# ---------------- T2: IV inverse supply ----------------
iv_rows <- list()
iv_specs <- c(
  "Diamond-style: uncentred B interactions, no land or regulation main effects",
  "centred B interactions, land and regulation main effects"
)
for (spec in iv_specs) {
  is_diam <- startsWith(spec, "Diamond")
  for (sname in names(SAMPLES)) {
    pooled <- startsWith(sname, "pooled")
    for (y in c("dv", "dr", "dsfr", "gap")) {
      d <- copy(P[SAMPLES[[sname]]])[!is.na(get(y))]
      fe <- if (pooled) d$period else NULL
      inst <- if (is_diam) c("B", "Bu_raw", "Br_raw") else c("Bc", "Bu", "Br")
      exog <- if (is_diam) character(0) else controls_cols(d, pooled)
      endog <- c("dlnN", "N_u", "N_r")
      res <- boot_ci(d, function(q, w) iv_f(q, y, endog, inst, exog, fe, w, FALSE), 3L)
      f_out <- iv_f(d, y, endog, inst, exog, fe, as.numeric(d$w), TRUE)
      nms <- c("g0", "g x land", "g x regulation")
      for (k in 1:3) {
        iv_rows[[length(iv_rows) + 1L]] <- data.table(
          spec = spec, sample = sname, outcome = y, term = nms[k],
          estimate = res$est[k], lo = res$lo[k], hi = res$hi[k],
          first_stage_F = f_out$F[k], n = nrow(d)
        )
      }
    }
  }
  cat("IV done:", substr(spec, 1L, 20L), "\n")
}
write_cons_csv(rbindlist(iv_rows), "regulation_capitalisation_iv.csv")

# ---------------- T5: Expectations ----------------
ex_rows <- list()
for (sname in c("1980-1990", "1990-2000", "2000-2013", "pooled 1980-2013 (decade effects)")) {
  pooled <- startsWith(sname, "pooled")
  for (y in c("dr_next", "dsfr_next", "dv_next", "dr_next2")) {
    d <- copy(P[SAMPLES[[sname]]])[!is.na(get(y))]
    if (nrow(d) < 50L) next
    fe <- if (pooled) d$period else NULL
    ctl <- controls_cols(d, pooled)
    res <- boot_ci(d, function(q, w) red_f(q, y, c("Bc", "Bu", "Br"), ctl, fe, w), 3L)
    nms <- c("B", "B x land", "B x regulation")
    for (k in 1:3) {
      ex_rows[[length(ex_rows) + 1L]] <- data.table(
        sample = sname, outcome = y, term = nms[k],
        estimate = res$est[k], lo = res$lo[k], hi = res$hi[k], n = nrow(d)
      )
    }
    if (y != "dv_next") {
      res_iv <- boot_ci(d, function(q, w) iv_f(q, y, "gap", c("Bc", "Bu", "Br"), ctl, fe, w, FALSE), 1L)
      ex_rows[[length(ex_rows) + 1L]] <- data.table(
        sample = sname, outcome = y,
        term = "IV: later rent growth per unit of this decade value-rent gap",
        estimate = res_iv$est[1L], lo = res_iv$lo[1L], hi = res_iv$hi[1L], n = nrow(d)
      )
      res_ols <- boot_ci(d, function(q, w) red_f(q, y, "gap", ctl, fe, w), 1L)
      ex_rows[[length(ex_rows) + 1L]] <- data.table(
        sample = sname, outcome = y,
        term = "OLS: later rent growth per unit of this decade value-rent gap",
        estimate = res_ols$est[1L], lo = res_ols$lo[1L], hi = res_ols$hi[1L], n = nrow(d)
      )
    }
  }
}
write_cons_csv(rbindlist(ex_rows), "regulation_capitalisation_expect.csv")
cat("expectations done\n")

# ---------------- T7: Levels ----------------
lv_rows <- list()
for (y in YRS) {
  areas_y <- intersect(names(L_maps[[paste0("h_value_sf_", y)]]), names(L_maps[[paste0("h_contract_", y)]]))
  d <- data.table(
    area = areas_y,
    pr   = getL("h_value_sf", y, areas_y) - getL("h_contract", y, areas_y),
    v    = getL("h_value_sf", y, areas_y),
    r    = getL("h_contract", y, areas_y),
    w    = unname(W80_map[areas_y])
  )
  d <- merge(d, SA, by = "area")
  d <- na.omit(d)
  d[, `:=`(
    u_z   = (unaval - mean(unaval)) / sd(unaval),
    W_z   = (WRLURI - mean(WRLURI)) / sd(WRLURI),
    state = unname(st_map[area])
  )]
  for (out_col in c("pr", "v", "r")) {
    res <- boot_ci(d, function(q, w) red_f(q, out_col, c("u_z", "W_z"), character(0), NULL, w), 2L)
    nms <- c("land (per SD)", "regulation (per SD)")
    for (k in 1:2) {
      lv_rows[[length(lv_rows) + 1L]] <- data.table(
        year = y, outcome = out_col, term = nms[k],
        estimate = res$est[k], lo = res$lo[k], hi = res$hi[k], n = nrow(d)
      )
    }
  }
}
write_cons_csv(rbindlist(lv_rows), "regulation_capitalisation_levels.csv")

# ---------------- T8: Implied metro inverse supply elasticities vs Saiz ----------------
sz_rows <- list()
for (pr in list(list(lab = "1980-2000", t0 = 1980L, t1 = 2000L),
                list(lab = "2000-2023", t0 = 2000L, t1 = 2023L))) {
  d <- bartik(pr$t0, pr$t1)
  ar <- d$area
  d[, `:=`(
    dv = getL("h_value_sf", pr$t1, ar) - getL("h_value_sf", pr$t0, ar),
    dr = getL("h_contract", pr$t1, ar) - getL("h_contract", pr$t0, ar),
    w  = unname(W80_map[ar])
  )]
  d <- merge(d, SA, by = "area")
  d <- na.omit(d)
  d[, `:=`(
    u_z = (unaval - weighted.mean(unaval, w)) / sd(unaval),
    W_z = (WRLURI - weighted.mean(WRLURI, w)) / sd(WRLURI)
  )]
  d[, `:=`(
    N_u = dlnN * u_z, N_r = dlnN * W_z,
    Bu_raw = B * u_z, Br_raw = B * W_z,
    Bc = B - weighted.mean(B, w)
  )]
  d[, `:=`(Bu = Bc * u_z, Br = Bc * W_z)]
  w_v <- as.numeric(d$w)
  inv_saiz <- 1.0 / d$elasticity
  for (sp in list(
    list(name = "Diamond-style",          inst = c("B", "Bu_raw", "Br_raw"), exog = character(0)),
    list(name = "centred + main effects", inst = c("Bc", "Bu", "Br"),        exog = c("u_z", "W_z"))
  )) {
    for (y in c("dv", "dr")) {
      res <- iv_f(d, y, c("dlnN", "N_u", "N_r"), sp$inst, sp$exog, NULL, w_v, TRUE)
      g <- res$b
      gj <- g[1L] + g[2L] * d$u_z + g[3L] * d$W_z
      sz_rows[[length(sz_rows) + 1L]] <- data.table(
        period                      = pr$lab,
        spec                        = sp$name,
        series                      = if (y == "dv") "value" else "market rent",
        g0                          = g[1L],
        g_land                      = g[2L],
        g_reg                       = g[3L],
        F_min                       = min(res$F),
        mean_gamma                  = mean(gj),
        sd_gamma                    = sd(gj),
        corr_with_saiz_inverse      = cor(gj, inv_saiz),
        slope_saiz_inverse_on_gamma = cov(gj, inv_saiz) / var(gj),
        mean_saiz_inverse           = mean(inv_saiz),
        sd_saiz_inverse             = sd(inv_saiz),
        n                           = nrow(d)
      )
    }
  }
}
write_cons_csv(rbindlist(sz_rows), "regulation_capitalisation_saiz.csv")
cat("done\n")

# ---- Diamond-exact exp(unaval) / exp(WRLURI) specification on pooled 1980-2023
P_exp <- copy(P)[, `:=`(eu = exp(unaval), er = exp(WRLURI))]
P_exp[, `:=`(x0 = dlnN, x1 = dlnN * eu, x2 = dlnN * er, z0 = B, z1 = B * eu, z2 = B * er)]
exp_rows <- rbindlist(lapply(c("dv", "dr", "dsfr", "gap"), function(nm) {
  m <- feols(as.formula(paste0(nm, " ~ 1 | period | x0 + x1 + x2 ~ z0 + z1 + z2")),
             data = P_exp, weights = ~w, cluster = ~state, notes = FALSE)
  data.table(sample = "pooled 1980-2023", outcome = nm,
             g_reg = unname(coef(m)["fit_x2"]), g_reg_se = unname(se(m)["fit_x2"]),
             N = as.integer(m$nobs))
}))
write_cons_csv(exp_rows, "regulation_capitalisation_exp_iv.csv")
