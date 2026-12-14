# ==============================================================================
# 15_gb_qol_rankings.R
# Quality-of-life rankings for GB local authorities with housing costs measured
# by rents versus values (Rosen-Roback / Albouy index, Section 7.4).
#
# Ported from 15_gb_qol_rankings.py.
# Inputs:  PATHS$built/base.parquet, PATHS$raw/uk_nomis_labour/raw/ashe_wp_la.csv
# Outputs: out/consequences/Z_qol_la.csv, Z_qol_summary.csv, Z_qol_top15.csv
# ==============================================================================

source("code/03_consequences/00_consequences_helpers.R")

base_pq <- normalizePath(file.path(PATHS$built, "base.parquet"), winslash = "/", mustWork = TRUE)
ashe_csv <- normalizePath(file.path(PATHS$raw, "uk_nomis_labour", "raw", "ashe_wp_la.csv"),
                          winslash = "/", mustWork = TRUE)

con <- db_connect_fast()
on.exit(DBI::dbDisconnect(con, shutdown = TRUE), add = TRUE)

qry <- sprintf("
  SELECT
    b.market, b.ptype, b.property_type, b.bedrooms, b.bathrooms, b.receptions,
    b.fa, b.sap, b.ageband, b.built_form,
    CASE
      WHEN b.floor_level IN ('Ground','0','00','ground floor') THEN 'g'
      WHEN b.floor_level IN ('Basement','-1') THEN 'b'
      WHEN b.floor_level IS NULL OR b.floor_level IN ('NODATA!','') THEN NULL
      ELSE 'u'
    END AS floor_g,
    b.lad23cd AS lad,
    year(CAST(CASE WHEN b.market = 'rent' THEN b.d ELSE b.tx_date END AS DATE)) AS yr,
    CASE WHEN b.market = 'rent' THEN ln(b.annual_rent) ELSE ln(b.tx_price) END AS lv
  FROM '%s' b
  WHERE b.ptype IN ('house','flat')
    AND b.fa BETWEEN 15 AND 1000
    AND b.lad23cd IS NOT NULL
    AND (
      (b.market = 'rent' AND b.annual_rent BETWEEN 2000 AND 500000)
      OR (b.market = 'sale' AND b.tx_price BETWEEN 20000 AND 10000000 AND b.tx_date IS NOT NULL)
    )
  QUALIFY row_number() OVER (PARTITION BY b.market, b.uprn ORDER BY b.d) = 1
", base_pq)

L <- setDT(DBI::dbGetQuery(con, qry))

for (k in c("ageband", "built_form", "property_type", "floor_g")) {
  vals <- as.character(L[[k]])
  vals[is.na(vals)] <- "na"
  set(L, j = k, value = vals)
}
sap_med <- median(L$sap, na.rm = TRUE)
L[is.na(sap), sap := sap_med]
L <- L[yr >= 2013L & yr <= 2020L]

fml_hed <- as.formula(paste0("lv ~ ", UK_CTRL_STR, " + factor(yr) | lad"))

lev <- list()
for (mk in c("rent", "sale")) {
  z <- L[market == mk]
  m <- feols(fml_hed, data = z, notes = FALSE, warn = FALSE)
  fe <- fixef(m)$lad
  cnt <- z[, .N, by = lad]
  dt_mk <- data.table(lad = names(fe), lev = as.numeric(fe))
  dt_mk <- merge(dt_mk, cnt, by = "lad", all.x = TRUE)
  lev[[mk]] <- dt_mk
}

A <- merge(
  lev[["rent"]][, .(lad, r = lev, nr = N)],
  lev[["sale"]][, .(lad, p = lev, ns = N)],
  by = "lad"
)

W <- fread(ashe_csv)
W <- W[DATE_NAME >= 2013L & DATE_NAME <= 2020L]
W <- W[, .(OBS_VALUE = mean(as.numeric(OBS_VALUE), na.rm = TRUE)),
       by = .(GEOGRAPHY_CODE, GEOGRAPHY_NAME)]
W[, w := log(OBS_VALUE)]

A <- merge(A, W[, .(lad = GEOGRAPHY_CODE, GEOGRAPHY_NAME, w)], by = "lad")
A <- A[nr >= 200L & ns >= 200L & !is.na(r) & !is.na(p) & !is.na(w)]
setorder(A, lad)

# Demean with sales-count weights
wt <- as.numeric(A$ns)
for (v in c("r", "p", "w")) {
  A[, (v) := get(v) - weighted.mean(get(v), wt)]
}

slope_rp <- coef(lm(r ~ p, data = A, weights = wt))[["p"]]
cat(sprintf("LAs: %d; slope of rent level on price level across LAs (OLS, weighted): %.3f\n",
            nrow(A), slope_rp))

rows <- list()
tops <- list()

for (sh in c(0.18, 0.33)) {
  sh_s <- as.character(sh)
  qv_col <- paste0("q_value_", sh_s)
  qr_col <- paste0("q_rent_", sh_s)
  rv_col <- paste0("rk_value_", sh_s)
  rr_col <- paste0("rk_rent_", sh_s)

  A[, (qv_col) := sh * p - 0.51 * w]
  A[, (qr_col) := sh * r - 0.51 * w]
  A[, (rv_col) := rank(-get(qv_col), ties.method = "average")]
  A[, (rr_col) := rank(-get(qr_col), ties.method = "average")]

  qv <- A[[qv_col]]
  qr <- A[[qr_col]]
  rv <- A[[rv_col]]
  rr <- A[[rr_col]]
  d_rk <- abs(rv - rr)

  rho <- cor(qv, qr, method = "spearman")
  top20v <- A[order(get(rv_col))][1:20, lad]
  top20r <- A[order(get(rr_col))][1:20, lad]
  gap <- qv - qr
  is_lon <- startsWith(A$lad, "E09")

  rows[[length(rows) + 1L]] <- data.table(
    housing_share          = sh,
    LAs                    = nrow(A),
    spearman               = rho,
    median_abs_rank_change = median(d_rk),
    share_moving_50plus    = mean(d_rk >= 50),
    top20_overlap          = length(intersect(top20v, top20r)),
    sd_q_value             = sd(qv),
    sd_q_rent              = sd(qr),
    slope_gap_on_price     = cov(A$p, gap) / var(A$p),
    london_mean_q_value    = mean(qv[is_lon]),
    london_mean_q_rent     = mean(qr[is_lon])
  )

  for (spec in list(
    list(lab = "value-based", rcol = rv_col, qcol = qv_col, ocol = rr_col),
    list(lab = "rent-based",  rcol = rr_col, qcol = qr_col, ocol = rv_col)
  )) {
    t15 <- A[order(get(spec$rcol))][1:15]
    tops[[length(tops) + 1L]] <- data.table(
      housing_share = sh,
      method        = spec$lab,
      rank          = t15[[spec$rcol]],
      LA            = t15$GEOGRAPHY_NAME,
      q             = t15[[spec$qcol]],
      other_rank    = t15[[spec$ocol]]
    )
  }
}

R_out <- rbindlist(rows, use.names = TRUE)
T_out <- rbindlist(tops, use.names = TRUE)

write_cons_csv(A, "Z_qol_la.csv")
write_cons_csv(R_out, "Z_qol_summary.csv")
write_cons_csv(T_out, "Z_qol_top15.csv")

print(R_out)
print(T_out[housing_share == 0.33])
