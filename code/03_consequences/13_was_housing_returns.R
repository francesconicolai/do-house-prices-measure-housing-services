# ==============================================================================
# 13_was_housing_returns.R
# Housing returns of owner-occupier households under constant versus market-rent
# yields: Wealth and Assets Survey round 7 (2018-2020), England and Wales.
#
# Ported from 13_was_housing_returns.py (Section 7.3).
# Inputs:
#   PATHS$built/ms_sales.parquet, ms_stock.parquet, ms_stock_values.parquet
#   PATHS$raw/uk_ukds/raw/was/.../was_round_7_hhold_eul_march_2022.dta
#   out/consequences/Z_measurement_levels_beta.csv
# Outputs:
#   out/consequences/Z_was_housing_returns_deciles.csv
#   out/consequences/Z_was_housing_returns_networth.csv
#   out/consequences/Z_was_housing_returns_gradients.csv
#   out/consequences/Z_was_housing_returns_calibration.csv
# ==============================================================================

source("code/03_consequences/00_consequences_helpers.R")

T0 <- proc.time()[["elapsed"]]
log_msg <- function(...) {
  cat(sprintf("[%6.0fs] %s\n", proc.time()[["elapsed"]] - T0, paste(..., collapse = " ")))
  flush.console()
}

B_APP <- c(house = -0.0265, flat = -0.0321)
NBOOT <- 400L
set.seed(20261110L)

# ---------------- 1. GB stock calibration ----------------
con <- db_connect_fast()
DBI::dbExecute(con, "SET preserve_insertion_order = true")
on.exit(DBI::dbDisconnect(con, shutdown = TRUE), add = TRUE)

ms_sales_pq <- normalizePath(file.path(PATHS$built, "ms_sales.parquet"), winslash = "/", mustWork = TRUE)
ms_stock_pq <- normalizePath(file.path(PATHS$built, "ms_stock.parquet"), winslash = "/", mustWork = TRUE)

qry_rep <- sprintf("
  WITH a AS (
    SELECT uprn, d, price, newbuild,
           lag(d) OVER w AS d1,
           lag(price) OVER w AS p1,
           lag(newbuild) OVER w AS nb1
    FROM '%s'
    WHERE price BETWEEN 20000 AND 10000000
    WINDOW w AS (PARTITION BY uprn ORDER BY d)
  )
  SELECT a.d1, a.p1, a.d AS d2, a.price AS p2, s.ptype, s.sector, s.district
  FROM a
  JOIN '%s' s USING (uprn)
  WHERE a.d1 IS NOT NULL
    AND a.d - a.d1 > 365
    AND a.nb1 <> 'Y'
    AND s.ptype IN ('house', 'flat')
    AND year(a.d1) >= 2009
", ms_sales_pq, ms_stock_pq)

X <- setDT(DBI::dbGetQuery(con, qry_rep))
X[, d1_dt := as.Date(d1)]
X[, d2_dt := as.Date(d2)]
X[, T_yrs := as.numeric(difftime(d2_dt, d1_dt, units = "days")) / 365.25]
X[, g     := log(p2 / p1) / T_yrs]
X[, cell  := paste0(ptype, year(d1_dt), year(d2_dt))]

shrink_eb <- function(df, r_col, key_col) {
  gg <- df[, .(mu = mean(get(r_col)), vr = var(get(r_col)), sz = .N), by = key_col]
  s2w <- var(df[[r_col]])
  tau2 <- max(var(gg$mu) - mean(s2w / gg$sz), 1e-8)
  gg[, w := tau2 / (tau2 + s2w / sz)]
  gg
}

GT <- list()
for (pt in c("house", "flat")) {
  z <- copy(X[ptype == pt])
  qs <- quantile(z$g, probs = c(0.005, 0.995), na.rm = TRUE, names = FALSE)
  z <- z[g >= qs[1L] & g <= qs[2L]]
  nat <- sum(log(z$p2 / z$p1)) / sum(z$T_yrs)
  z[, r := g - mean(g), by = cell]

  gd <- shrink_eb(z, "r", "district")
  gd[, eff := w * mu]
  dist_eff <- setNames(gd$eff, gd$district)

  z[, r2 := r - dist_eff[district]]
  gs <- shrink_eb(z, "r2", "sector")
  sec_d <- unique(z[, .(sector, district)], by = "sector")
  gs <- merge(gs, sec_d, by = "sector", all.x = TRUE)
  gs[, eff := w * mu + dist_eff[district]]
  sec_eff <- setNames(gs$eff, gs$sector)

  GT[[pt]] <- list(nat = nat, sec = sec_eff, dist = dist_eff)
  log_msg(pt, "location trend national", round(nat, 4), "pairs", nrow(z))
}
rm(X); gc()

S <- read_parquet_dt(
  file.path(PATHS$built, "ms_stock_values.parquet"),
  col_select = c("tenure", "ptype", "ons_type", "region", "sector", "district", "rooms_c", "V", "R", "phat")
)
S <- S[tenure == "owner" & ptype %in% c("house", "flat")]
y0 <- 100 * sum(S$R) / sum(S$V)

S[, type4 := as.character(ons_type)]
S[type4 == "semi", type4 := "semi-detached"]
S[type4 == "maisonette", type4 := "flat"]
S <- S[type4 %in% c("detached", "semi-detached", "terraced", "flat")]

S[, gl := NA_real_]
for (pt in c("house", "flat")) {
  g <- GT[[pt]]
  idx <- which(S$ptype == pt)
  se_val <- unname(g$sec[S$sector[idx]])
  di_val <- unname(g$dist[S$district[idx]])
  eff <- ifelse(!is.na(se_val), se_val, ifelse(!is.na(di_val), di_val, 0.0))
  set(S, i = idx, j = "gl", value = 100 * (g$nat + eff))
}

S[, lv := log(V)]
S[, cell := paste(region, type4, rooms_c, sep = "|")]
S[, e := lv - mean(lv), by = cell]
S[, yA := 100 * R / V]
S[, appP := 100 * B_APP[ptype] * phat]
S[, lR := log(R)]

within_slope <- function(dt, y_col, x_col = "e", by_col = "cell") {
  g <- collapse::qG(dt[[by_col]], sort = FALSE)
  yd <- collapse::fwithin(dt[[y_col]], g = g)
  xd <- collapse::fwithin(dt[[x_col]], g = g)
  sum(yd * xd) / sum(xd * xd)
}

cal_rows <- lapply(c("house", "flat"), function(pt) {
  z <- S[ptype == pt]
  row <- data.table(
    ptype                = pt,
    N                    = nrow(z),
    sd_e                 = sd(z$e),
    slope_yield          = within_slope(z, "yA"),
    slope_premium_app    = within_slope(z, "appP"),
    slope_location_trend = within_slope(z, "gl"),
    b_eff_lnR            = within_slope(z, "lR"),
    slope_phat           = within_slope(z, "phat")
  )
  log_msg("stock calibration", pt, "N=", row$N, "sd_e=", round(row$sd_e, 4),
          "slope_yield=", round(row$slope_yield, 4), "slope_app=", round(row$slope_premium_app, 4))
  row
})
CAL <- rbindlist(cal_rows)

LOC_RT <- S[, .(gl = mean(gl)), by = .(region, type4)]
rm(S); gc()

# ---------------- 2. WAS round 7 ----------------
was_path <- file.path(
  PATHS$raw, "uk_ukds", "raw", "was", "7215_was_w1-5_r5-8",
  "extracted_stata", "UKDA-7215-stata", "stata", "stata13_se",
  "was_round_7_hhold_eul_march_2022.dta"
)
NUM <- c("hvaluer7_i", "R7xshhwgt", "HBedrmr7", "TotWlthR7", "HPropWR7",
         "HFINWNTR7_Sum", "HFINWR7_SUM", "DVPropertyR7", "netequincann_BHCR7", "HMortGR7")
CAT <- c("ten1r7", "accomr7", "hsetyper7", "gorr7")

d_raw <- haven::read_dta(was_path, col_select = tidyselect::all_of(c(NUM, CAT)))
d <- data.table(row_id = seq_len(nrow(d_raw)))
for (k in NUM) set(d, j = k, value = as.numeric(d_raw[[k]]))
for (k in CAT) set(d, j = k, value = as.character(haven::as_factor(d_raw[[k]])))
rm(d_raw)

d <- d[is.na(gorr7) | gorr7 != "Scotland"]
d[, `:=`(w = R7xshhwgt, V = hvaluer7_i)]
d[, type4 := ifelse(
  !is.na(accomr7) & startsWith(accomr7, "Flat"),
  "flat",
  tolower(sub(" .*", "", hsetyper7))
)]
d[!(type4 %in% c("flat", "detached", "semi-detached", "terraced")), type4 := NA_character_]
d[, beds := ifelse(is.na(HBedrmr7), "<NA>", as.character(as.integer(pmin(pmax(HBedrmr7, 1), 6))))]
d[, own := (ten1r7 %in% c("Own it outright", "Buying with mortgage")) & !is.na(V) & (V > 10000) & !is.na(type4)]
d[, NW := HPropWR7 + HFINWNTR7_Sum]
d[, GW := DVPropertyR7 + HFINWR7_SUM]
d <- d[!is.na(w) & w > 0]

log_msg("E&W households", nrow(d), "owners", sum(d$own), "weighted owners", round(sum(d$w[d$own])))

own_idx <- which(d$own)
o <- copy(d[own_idx])
o[, cell := paste(gorr7, type4, beds, sep = "|")]
cell_g <- collapse::qG(o$cell, sort = FALSE)
o[, ptype := ifelse(type4 == "flat", "flat", "house")]
isflat <- (o$ptype == "flat")
lv <- log(o$V)
V  <- o$V
o_NW <- o$NW
d_GW <- d$GW
NW_all <- d$NW

bq <- fread(file.path(CONS_OUT, "Z_measurement_levels_beta.csv"))[controls == "baseline"]
get_qbetas <- function(pt) {
  t <- bq[ptype == pt]
  pooled <- t[split == "pooled", beta][1L]
  sapply(1:5, function(g) {
    row <- t[split == paste("national quintile", g)]
    if (row$se[1L] < 0.1) row$beta[1L] else pooled
  })
}
BQ_H <- get_qbetas("house")
BQ_F <- get_qbetas("flat")
log_msg("level betas houses", paste(round(BQ_H, 3), collapse = " "),
        "flats", paste(round(BQ_F, 3), collapse = " "))

cal_h <- CAL[ptype == "house"]
cal_f <- CAL[ptype == "flat"]

bapp <- ifelse(isflat, B_APP[["flat"]], B_APP[["house"]])
s_y  <- ifelse(isflat, cal_f$slope_yield, cal_h$slope_yield)
s_p  <- ifelse(isflat, cal_f$slope_premium_app, cal_h$slope_premium_app)
s_g  <- ifelse(isflat, cal_f$slope_location_trend, cal_h$slope_location_trend)
sd_h2 <- cal_h$sd_e^2
sd_f2 <- cal_f$sd_e^2

o_loc <- merge(
  data.table(id = seq_len(nrow(o)), region = o$gorr7, type4 = o$type4),
  LOC_RT, by = c("region", "type4"), all.x = TRUE, sort = FALSE
)[order(id)]
loc_bt <- o_loc$gl

SORTS_OWN <- list(
  "net wealth excl. pensions" = o$NW,
  "total wealth"              = o$TotWlthR7,
  "equivalised income BHC"    = o$netequincann_BHCR7
)

RULES <- c("A", "B1", "B075", "B2", "C2", "B2_shrunk", "C2_shrunk",
           "D", "D_yield_only", "loc_within", "loc_between",
           "A+loc", "B2+loc", "C2_shrunk+loc", "D+loc")
MAIN <- c("A", "B1", "B2", "C2", "D")
NW_RULES <- c(MAIN, "D_yield_only", "C2_shrunk", "B075", "A+loc", "D+loc", "C2_shrunk+loc")

cellmean_w <- function(x, w, g) {
  num <- collapse::fsum(w * x, g = g, TRA = "replace_fill")
  den <- collapse::fsum(w,     g = g, TRA = "replace_fill")
  num / den
}

compute_rules <- function(wo) {
  resid <- lv - cellmean_w(lv, wo, cell_g)
  vq <- weighted_decile(V, wo, 5L)
  b_lev <- ifelse(isflat, BQ_F[vq], BQ_H[vq])

  v_was_h <- weighted.mean(resid[!isflat]^2, wo[!isflat])
  v_was_f <- weighted.mean(resid[isflat]^2,  wo[isflat])
  lam_h <- min(1.0, sd_h2 / v_was_h)
  lam_f <- min(1.0, sd_f2 / v_was_f)
  lam_i <- ifelse(isflat, lam_f, lam_h)

  wV_cell <- collapse::fsum(wo * V, g = cell_g, TRA = "replace_fill")
  myield <- function(b, res) {
    raw <- exp((b - 1.0) * res)
    den <- collapse::fsum(wo * V * raw, g = cell_g, TRA = "replace_fill")
    (y0 * wV_cell / den) * raw
  }

  r <- list(
    A            = rep(y0, length(V)),
    B1           = myield(0.41, resid),
    B075         = myield(0.75, resid),
    B2           = myield(b_lev, resid)
  )
  r[["C2"]]           <- r[["B2"]] + 100 * bapp * resid
  r[["B2_shrunk"]]    <- myield(b_lev, lam_i * resid)
  r[["C2_shrunk"]]    <- r[["B2_shrunk"]] + 100 * bapp * lam_i * resid
  r[["D"]]            <- y0 + lam_i * resid * (s_y + s_p)
  r[["D_yield_only"]] <- y0 + lam_i * resid * s_y
  r[["loc_within"]]   <- lam_i * resid * s_g
  r[["loc_between"]]  <- loc_bt

  loc <- r[["loc_within"]] + r[["loc_between"]]
  for (q in c("A", "B2", "C2_shrunk", "D")) {
    r[[paste0(q, "+loc")]] <- r[[q]] + loc
  }

  list(r = r, resid = resid, b_lev = b_lev, lam = c(house = lam_h, flat = lam_f))
}

build_tables <- function(wo, wall, res_obj) {
  r <- res_obj$r
  resid <- res_obj$resid
  b_lev <- res_obj$b_lev
  woV <- wo * V

  # Owner deciles
  out_list <- list()
  for (sname in names(SORTS_OWN)) {
    dec <- weighted_decile(SORTS_OWN[[sname]], wo, 10L)
    for (k in 1:10) {
      m <- which(dec == k)
      ww <- wo[m]
      wwV <- woV[m]
      sw <- sum(ww)
      swV <- sum(wwV)
      row <- list(
        sort       = sname,
        decile     = k,
        N          = length(m),
        weight     = sw,
        mean_value = swV / sw,
        mean_resid = sum(ww * resid[m]) / sw,
        mean_b_lev = sum(ww * b_lev[m]) / sw,
        V_over_NW  = swV / sum(ww * o_NW[m])
      )
      for (q in RULES) {
        rq <- r[[q]][m]
        row[[q]] <- sum(ww * rq) / sw
        row[[paste0(q, "_vw")]] <- sum(wwV * rq) / swV
      }
      out_list[[length(out_list) + 1L]] <- row
    }
  }
  T_dt <- rbindlist(out_list)

  # All-household net-wealth deciles
  dec_all <- weighted_decile(NW_all, wall, 10L)
  dec_own <- dec_all[own_idx]
  net_list <- list()
  for (k in 1:10) {
    m_all <- which(dec_all == k)
    m <- which(dec_own == k)
    ww <- wo[m]
    wwV <- woV[m]
    sw <- sum(ww)
    swV <- sum(wwV)
    den_nw <- sum(wall[m_all] * NW_all[m_all])
    row <- list(
      decile = k,
      N_households = length(m_all),
      N_owners = length(m),
      owner_share = sw / sum(wall[m_all]),
      housing_share_gross_nonpension_wealth = swV / sum(wall[m_all] * d_GW[m_all]),
      V_over_NW = swV / den_nw
    )
    for (q in NW_RULES) {
      base <- if (endsWith(q, "+loc")) "A+loc" else "A"
      row[[paste0("housing_return_", q)]] <- if (length(m) > 0L) sum(ww * r[[q]][m]) / sw else NA_real_
      row[[paste0("networth_change_vs_A_", q)]] <- sum(wwV * (r[[q]][m] - r[[base]][m])) / den_nw
    }
    net_list[[length(net_list) + 1L]] <- row
  }
  N_dt <- rbindlist(net_list)
  list(T = T_dt, N = N_dt)
}

compute_contrasts <- function(T_dt, N_dt) {
  vals <- numeric()
  keys_sort <- character()
  keys_con  <- character()
  keys_rule <- character()
  idx <- 0L

  add_c <- function(s, c_lbl, q, v) {
    idx <<- idx + 1L
    keys_sort[idx] <<- s
    keys_con[idx]  <<- c_lbl
    keys_rule[idx] <<- q
    vals[idx]      <<- v
  }

  for (sname in names(SORTS_OWN)) {
    t <- T_dt[sort == sname][order(decile)]
    for (q in RULES) {
      qvw <- paste0(q, "_vw")
      add_c(sname, "D10 minus D1", q, t[[q]][10L] - t[[q]][1L])
      add_c(sname, "D9 minus D2",  q, t[[q]][9L]  - t[[q]][2L])
      add_c(sname, "D10 minus D1 (value-weighted)", q, t[[qvw]][10L] - t[[qvw]][1L])
    }
  }

  n <- N_dt[order(decile)]
  for (q in NW_RULES) {
    hcol <- paste0("housing_return_", q)
    ncol <- paste0("networth_change_vs_A_", q)
    add_c("all-household net wealth", "D9 minus D5 (housing-heavy), housing return", q, n[[hcol]][9L] - n[[hcol]][5L])
    add_c("all-household net wealth", "D10 minus D5, housing return", q, n[[hcol]][10L] - n[[hcol]][5L])
    add_c("all-household net wealth", "D9 minus D5, net-worth return change vs A", q, n[[ncol]][9L] - n[[ncol]][5L])
    add_c("all-household net wealth", "D10 minus D5, net-worth return change vs A", q, n[[ncol]][10L] - n[[ncol]][5L])
  }

  list(sort = keys_sort, contrast = keys_con, rule = keys_rule, est = vals)
}

wo0 <- o$w
wall0 <- d$w
res0 <- compute_rules(wo0)
tabs0 <- build_tables(wo0, wall0, res0)
T0_dt <- tabs0$T
N0_dt <- tabs0$N
G0 <- compute_contrasts(T0_dt, N0_dt)

log_msg("reliability lambda house=", round(res0$lam["house"], 3),
        "flat=", round(res0$lam["flat"], 3),
        "WAS resid SD=", round(sqrt(weighted.mean(res0$resid^2, wo0)), 3))

n_con <- length(G0$est)
BS_mat <- matrix(NA_real_, nrow = NBOOT, ncol = n_con)
n_hh <- nrow(d)

for (bdraw in seq_len(NBOOT)) {
  mult <- rexp(n_hh, rate = 1)
  wall_b <- wall0 * mult
  wo_b   <- wall_b[own_idx]
  res_b  <- compute_rules(wo_b)
  tabs_b <- build_tables(wo_b, wall_b, res_b)
  BS_mat[bdraw, ] <- compute_contrasts(tabs_b$T, tabs_b$N)$est
  if (bdraw %% 100L == 0L) log_msg("bootstrap draw", bdraw)
}

pop_sd <- function(x) {
  x <- x[!is.na(x)]
  sqrt(mean((x - mean(x))^2))
}

GR_dt <- data.table(
  sort     = G0$sort,
  contrast = G0$contrast,
  rule     = G0$rule,
  estimate = G0$est,
  boot_lo  = apply(BS_mat, 2L, quantile, probs = 0.025, na.rm = TRUE, names = FALSE),
  boot_hi  = apply(BS_mat, 2L, quantile, probs = 0.975, na.rm = TRUE, names = FALSE),
  boot_sd  = apply(BS_mat, 2L, pop_sd)
)

CALo <- copy(CAL)
CALo[, y0_percent := y0]
CALo[, lambda_WAS := ifelse(ptype == "house", res0$lam[["house"]], res0$lam[["flat"]])]

write_cons_csv(T0_dt, "Z_was_housing_returns_deciles.csv")
write_cons_csv(N0_dt, "Z_was_housing_returns_networth.csv")
write_cons_csv(GR_dt, "Z_was_housing_returns_gradients.csv")
write_cons_csv(CALo,  "Z_was_housing_returns_calibration.csv")

log_msg("y0 (GB owner stock sum R / sum V, percent)", round(y0, 3))
log_msg("done")
