# ==============================================================================
# 08_gb_council_tax.R
# Council tax against the value and the market rent of the same home,
# England and Wales letting-sale pairs + VOA LSOA validation.
# Port of 08_gb_council_tax.py
#
# Outputs:
#   out/consequences/05_gb_council_tax.csv
#   out/consequences/05_gb_council_tax_lsoa_validation.csv
# ==============================================================================

source("code/03_consequences/00_consequences_helpers.R")

HPI_PATH   <- file.path(PATHS$raw, "gb_ukhpi_realtime_vintages", "raw", "Indices-2019-12.csv")
CTSOP_PATH <- file.path(PATHS$raw, "uk_extra", "raw", "voa_ctsop", "release_2024",
                        "CTSOP1-1-1993-2024", "CTSOP1_1_2019_03_31.csv")
PAIRS_PATH <- file.path(PATHS$built, "q1_pairs_365_ext.parquet")

EN_T  <- c(40000, 52000, 68000, 88000, 120000, 160000, 320000)
WA_T  <- c(44000, 65000, 91000, 123000, 162000, 223000, 324000, 424000)
RATIO <- c(6, 7, 8, 9, 11, 13, 15, 18, 21) / 9
BANDS <- paste0("band_", letters[1:9])

# ---- Load UK HPI lookup table ------------------------------------------------
hpi_raw <- fread(HPI_PATH, select = c("Date", "Area_Code", "Index"))
hpi_raw[, Date := as.Date(Date)]
hpi_dt <- hpi_raw[, .(Index = mean(Index, na.rm = TRUE)), by = .(Area_Code, Date)]
setkey(hpi_dt, Area_Code, Date)

hpi_lookup <- function(codes, dates) {
  q <- data.table(Area_Code = as.character(codes), Date = as.Date(dates))
  hpi_dt[q, on = .(Area_Code, Date)]$Index
}

deflator <- function(lad, rgn, dates) {
  d_parsed <- as.Date(dates)
  m_date   <- as.Date(format(d_parsed, "%Y-%m-01"))
  lad_chr  <- ifelse(is.na(lad), "", as.character(lad))
  rgn_chr  <- ifelse(is.na(rgn), "", as.character(rgn))
  wales    <- startsWith(lad_chr, "W")

  out <- rep(NA_real_, length(lad_chr))

  # Wales: deflate to 2003-04-01 using LA index, fallback W92000004
  if (any(wales)) {
    iw <- which(wales)
    base_la <- hpi_lookup(lad_chr[iw], rep(as.Date("2003-04-01"), length(iw)))
    idx_la  <- hpi_lookup(lad_chr[iw], m_date[iw])
    f_w <- base_la / idx_la

    # Fallback when LA series has all NAs for a group
    tmp_w <- data.table(i = iw, lad = lad_chr[iw], m = m_date[iw], f = f_w)
    tmp_w[, all_na := all(is.na(f)), by = lad]
    if (any(tmp_w$all_na)) {
      fb <- tmp_w$all_na
      base_w <- hpi_lookup(rep("W92000004", sum(fb)), rep(as.Date("2003-04-01"), sum(fb)))
      idx_w  <- hpi_lookup(rep("W92000004", sum(fb)), tmp_w$m[fb])
      tmp_w[fb, f := base_w / idx_w]
    }
    out[tmp_w$i] <- tmp_w$f
  }

  # England: deflate to 1991-04-01 (chain LA from 1995-01-01 to region/England)
  if (any(!wales)) {
    ie <- which(!wales)
    r91 <- hpi_lookup(rgn_chr[ie], rep(as.Date("1991-04-01"), length(ie)))
    reg <- ifelse(nzchar(rgn_chr[ie]) & !is.na(r91), rgn_chr[ie], "E92000001")

    reg_91 <- hpi_lookup(reg, rep(as.Date("1991-04-01"), length(ie)))
    reg_95 <- hpi_lookup(reg, rep(as.Date("1995-01-01"), length(ie)))
    chain  <- reg_91 / reg_95

    la_95 <- hpi_lookup(lad_chr[ie], rep(as.Date("1995-01-01"), length(ie)))
    la_m  <- hpi_lookup(lad_chr[ie], m_date[ie])
    f_la  <- ifelse(!is.na(la_95), chain * la_95 / la_m, NA_real_)

    reg_m <- hpi_lookup(reg, m_date[ie])
    f_reg <- reg_91 / reg_m
    pre   <- m_date[ie] < as.Date("1995-01-01")

    out[ie] <- ifelse(is.na(f_la) | pre, f_reg, f_la)
  }
  out
}

# 0-indexed band matching np.searchsorted(..., side = "left")
# Note: np.searchsorted maps NaN to len(thresholds) (top band).
calc_band <- function(value91, wales) {
  b_en <- findInterval(value91, EN_T, left.open = TRUE)
  b_en[is.na(b_en)] <- length(EN_T)
  b_wa <- findInterval(value91, WA_T, left.open = TRUE)
  b_wa[is.na(b_wa)] <- length(WA_T)
  ifelse(wales, b_wa, b_en)
}

run_iv <- function(dep, data, z_col, zy_col) {
  s <- copy(data[!is.na(get(z_col)) & !is.na(get(dep))])
  s[, `:=`(zz = get(z_col), zyear = get(zy_col))]
  fml <- as.formula(paste0(dep, " ~ ", UK_CTRL_STR, " + factor(zyear) | sector^yq | lp ~ zz"))
  m <- feols(fml, data = s, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
  data.table(
    coef = unname(coef(m)["fit_lp"]),
    se   = unname(se(m)["fit_lp"]),
    N    = as.integer(m$nobs)
  )
}

# ---- Load stock values, LAD map, pairs, and LSOA lookup ----------------------
STV <- read_parquet_dt(find_derived_file("ms_stock_values.parquet"),
                       col_select = c("uprn", "tenure", "lad", "rgn", "V"))
rg_dt <- unique(STV[!is.na(lad) & !is.na(rgn), .(lad, rgn)], by = "lad")

ms_sec <- read_parquet_dt(file.path(PATHS$built, "ms_stock.parquet"),
                          col_select = c("sector", "lad"))
ms_sec <- ms_sec[!is.na(sector) & !is.na(lad)]
lad_cnt <- ms_sec[, .N, by = .(sector, lad)]
setorder(lad_cnt, sector, -N, lad)
lad_of <- unique(lad_cnt, by = "sector")[, .(sector, lad)]

S <- read_parquet_dt(PAIRS_PATH)
S <- merge(S, lad_of, by = "sector", all.x = TRUE)
S <- merge(S, rg_dt,  by = "lad",    all.x = TRUE)
S <- S[!is.na(lad)]

wales_s <- startsWith(S$lad, "W")
b_a <- calc_band(S$price * deflator(S$lad, S$rgn, S$sd), wales_s)
S[, ct_a := RATIO[b_a + 1L]]

has_prev <- !is.na(S$p_prev_x) & !is.na(S$d_prev_x)
S[, ct_b := NA_real_]
if (any(has_prev)) {
  b_b <- calc_band(
    S$p_prev_x[has_prev] * deflator(S$lad[has_prev], S$rgn[has_prev], S$d_prev_x[has_prev]),
    wales_s[has_prev]
  )
  S[has_prev, ct_b := RATIO[b_b + 1L]]
}

# ---- LSOA rank-matched bands -------------------------------------------------
con <- db_connect_fast(read_only = TRUE)
base_pq <- normalizePath(file.path(PATHS$built, "base.parquet"), winslash = "/", mustWork = TRUE)
lsoa <- as.data.table(DBI::dbGetQuery(con, sprintf(
  "SELECT uprn, any_value(lsoa21cd) AS lsoa FROM '%s' WHERE lsoa21cd IS NOT NULL GROUP BY uprn",
  base_pq
)))
DBI::dbDisconnect(con, shutdown = TRUE)

st <- merge(STV[, .(uprn, lad, rgn, V)], lsoa, by = "uprn")
S  <- merge(S, lsoa, by = "uprn", all.x = TRUE)

h19_dt <- hpi_dt[format(Date, "%Y") == "2019", .(h19 = mean(Index, na.rm = TRUE)), by = Area_Code]
S[, m_sd := as.Date(format(as.Date(sd), "%Y-%m-01"))]
at_sale <- hpi_lookup(S$lad, S$m_sd)
h19_s   <- h19_dt[.(S$lad), on = .(Area_Code = V1)]$h19
S[, V19 := price * h19_s / at_sale]

ct <- fread(CTSOP_PATH, encoding = "UTF-8")
ct <- ct[geography == "LSOA"]
for (b in BANDS) {
  v <- suppressWarnings(as.numeric(ct[[b]]))
  v[is.na(v)] <- 0
  set(ct, j = b, value = v)
}
ct[, tot := rowSums(.SD), .SDcols = BANDS]

pool <- rbindlist(list(
  st[, .(uprn, lsoa, V19 = V, src = "stock")],
  S[!is.na(lsoa) & !is.na(V19), .(uprn, lsoa, V19, src = "pair")]
))
pool <- pool[lsoa %in% ct$ecode]
pool[, r := frank(V19, ties.method = "average") / .N, by = lsoa]

# Cumulative band cutoffs per LSOA
ct_mat  <- as.matrix(ct[, ..BANDS])
ct_cuts <- t(apply(ct_mat, 1L, cumsum)) / ct$tot
idx_lsoa <- match(pool$lsoa, ct$ecode)
pool_cuts <- ct_cuts[idx_lsoa, 1:8, drop = FALSE]
pool[, band_rank := rowSums(r > pool_cuts)]

pr <- unique(pool[src == "pair", .(uprn, band_rank)], by = "uprn")
S <- merge(S, pr, by = "uprn", all.x = TRUE)
S[, ct_rank := ifelse(!is.na(band_rank), RATIO[band_rank + 1L], NA_real_)]

for (v in c("a", "b", "rank")) {
  S[, paste0("lct_", v)      := log(get(paste0("ct_", v)))]
  S[, paste0("lct_rent_", v) := get(paste0("lct_", v)) - lr]
}

# ---- Run IV specifications ---------------------------------------------------
rows <- list()
for (pt in c("house", "flat")) {
  b_sub  <- S[ptype == pt]
  b_next <- b_sub[!is.na(lct_b)]
  specs <- list(
    list(lbl = "ln rent",                                    dep = "lr",            dt = b_sub,  z = "lprev_x", zy = "prev_x_year"),
    list(lbl = "ln council tax (a)",                         dep = "lct_a",         dt = b_sub,  z = "lprev_x", zy = "prev_x_year"),
    list(lbl = "ln council tax per rent (a)",                dep = "lct_rent_a",    dt = b_sub,  z = "lprev_x", zy = "prev_x_year"),
    list(lbl = "ln rent (b), next-sale IV",                  dep = "lr",            dt = b_next, z = "lnext_x", zy = "next_x_year"),
    list(lbl = "ln council tax (b), next-sale IV",           dep = "lct_b",         dt = b_next, z = "lnext_x", zy = "next_x_year"),
    list(lbl = "ln council tax per rent (b), next-sale IV",  dep = "lct_rent_b",    dt = b_next, z = "lnext_x", zy = "next_x_year"),
    list(lbl = "ln council tax, LSOA rank-matched",          dep = "lct_rank",      dt = b_sub,  z = "lprev_x", zy = "prev_x_year"),
    list(lbl = "ln council tax per rent, LSOA rank-matched", dep = "lct_rent_rank", dt = b_sub,  z = "lprev_x", zy = "prev_x_year")
  )
  for (sp in specs) {
    r <- run_iv(sp$dep, sp$dt, sp$z, sp$zy)
    rows[[length(rows) + 1L]] <- cbind(data.table(ptype = pt, outcome = sp$lbl), r)
    cat(sprintf("%s | %s: %.3f (%.3f) N=%d\n", pt, sp$lbl, r$coef, r$se, r$N))
  }
}

res_dt <- rbindlist(rows, use.names = TRUE)
write_cons_csv(res_dt, "05_gb_council_tax.csv")

# ---- LSOA validation of deflation bands against VOA counts -------------------
wst <- startsWith(st$lad, "W")
f_st <- deflator(st$lad, st$rgn, rep("2019-07-01", nrow(st)))
st[, band_def := calc_band(V * f_st, wst)]

ct[, mean_band_voa := as.numeric(ct_mat %*% (0:8)) / tot]
ct[, share_EplusH  := rowSums(ct_mat[, 5:9, drop = FALSE]) / tot]

g <- st[, .(
  n         = .N,
  mean_band = mean(band_def, na.rm = TRUE),
  share_E   = mean(band_def >= 4L, na.rm = TRUE)
), by = lsoa][n >= 20L]

g <- merge(g, ct[, .(lsoa = ecode, mean_band_voa, share_EplusH)], by = "lsoa")
g <- na.omit(g)

val_dt <- data.table(
  lsoas             = as.integer(nrow(g)),
  corr_mean_band    = cor(g$mean_band, g$mean_band_voa),
  corr_share_E      = cor(g$share_E,   g$share_EplusH),
  mean_band_ours    = mean(g$mean_band),
  mean_band_voa     = mean(g$mean_band_voa),
  slope_ours_on_voa = unname(coef(lm(mean_band ~ mean_band_voa, data = g))[2L])
)
write_cons_csv(val_dt, "05_gb_council_tax_lsoa_validation.csv")
print(val_dt)
