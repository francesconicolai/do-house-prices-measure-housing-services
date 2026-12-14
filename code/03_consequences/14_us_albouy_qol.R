# ==============================================================================
# 14_us_albouy_qol.R
# Albouy-style quality-of-life index for US metros with housing costs measured
# by rents or by values (ACS PUMS 2020-2024 5-year, Section 7.4).
#
# Ported from 14_us_albouy_qol.py.
# Outputs:
#   out/consequences/albouy_qol_metro.csv
#   out/consequences/albouy_qol_summary.csv
#   out/consequences/albouy_qol_top15.csv
# ==============================================================================

source("code/03_consequences/00_consequences_helpers.R")

# ---------- 1. Geography (2020 PUMAs -> 2023 CBSAs) ----------
tract_file <- file.path(PATHS$raw, "boundaries", "us_puma_tract_census", "2020_Census_Tract_to_2020_PUMA.txt")
cbsa_file  <- file.path(PATHS$raw, "boundaries", "us_cbsa_census", "raw", "list1_2023.xlsx")

T_geo <- fread(tract_file, colClasses = "character", encoding = "UTF-8")
setnames(T_geo, 1L, sub("^\ufeff", "", names(T_geo)[1L]))

C_cbsa <- as.data.table(readxl::read_excel(cbsa_file, skip = 2L, col_types = "text"))
C_cbsa <- C_cbsa[!is.na(`FIPS County Code`) & `Metropolitan/Micropolitan Statistical Area` == "Metropolitan Statistical Area"]
C_cbsa[, cty := paste0(`FIPS State Code`, `FIPS County Code`)]

T_geo[, cty  := paste0(STATEFP, COUNTYFP)]
T_geo[, puma := paste0(STATEFP, "_", PUMA5CE)]
T_geo <- merge(T_geo, C_cbsa[, .(cty, cbsa_code = `CBSA Code`, cbsa_title = `CBSA Title`)],
               by = "cty", all.x = TRUE)
T_geo[, area  := ifelse(!is.na(cbsa_code), paste0("M", cbsa_code), paste0("N", STATEFP))]
T_geo[, title := ifelse(!is.na(cbsa_code), cbsa_title, paste0("non-metro ", STATEFP))]

cnt <- T_geo[, .(n = .N), by = .(puma, area, title)]
setorder(cnt, puma, -n, area)
tot <- T_geo[, .(tot_n = .N), by = puma]
PA <- unique(cnt, by = "puma")
PA <- merge(PA, tot, by = "puma", all.x = TRUE)
PA[, share := n / tot_n]

cat(sprintf("PUMAs %d in MSAs %d median plurality share %.3f CT PUMAs %d\n",
            nrow(PA), sum(startsWith(PA$area, "M")), median(PA$share), sum(startsWith(PA$puma, "09"))))

amap <- setNames(PA$area, PA$puma)
area_titles <- unique(PA[, .(area, title)], by = "area")
tmap <- setNames(area_titles$title, area_titles$area)

# ---------- 2. Wages ----------
W <- read_parquet_dt(file.path(PATHS$built, "acs_pums_2020_24_wage_extract.parquet"))
for (col in c("ADJINC", "PWGTP", "AGEP", "WAGP", "WKHP", "WKWN", "SCHL", "RAC1P", "HISP")) {
  set(W, j = col, value = suppressWarnings(as.numeric(W[[col]])))
}
W[, area := unname(amap[paste0(STATE, "_", PUMA)])]
W[, lw   := log(WAGP * ADJINC / 1e6 / (WKHP * WKWN))]
qs_w <- quantile(W$lw, probs = c(0.01, 0.99), na.rm = TRUE, names = FALSE)
W <- W[!is.na(lw) & lw >= qs_w[1L] & lw <= qs_w[2L] & !is.na(area)]

ed_bin <- as.integer(cut(W$SCHL, breaks = c(0, 11, 15, 16, 17, 19, 20, 21, 22, 23, 24), labels = FALSE)) - 1L
W[, ed   := ifelse(is.na(ed_bin), "nan", as.character(ed_bin))]
W[, a    := AGEP - 40]
W[, a2   := a^2]
W[, yr   := substr(as.character(SERIALNO), 1L, 4L)]
W[, hisp := as.integer(HISP > 1)]
W[, eng  := ifelse(is.na(ENG) | !nzchar(as.character(ENG)), "0", as.character(ENG))]
W[, rac  := as.character(as.integer(RAC1P))]

mw <- feols(
  lw ~ factor(ed) + a:factor(SEX) + a2:factor(SEX) + factor(SEX) +
       factor(rac) + hisp + factor(NATIVITY) + factor(eng) + factor(yr) | area,
  data = W, weights = ~PWGTP, notes = FALSE, warn = FALSE
)
wj_vec <- fixef(mw)$area
wj_dt  <- data.table(area = names(wj_vec), w = as.numeric(wj_vec))
cat(sprintf("wage obs %d areas %d\n", nrow(W), nrow(wj_dt)))
rm(W, mw); gc()

# ---------- 3. Housing ----------
X <- read_parquet_dt(file.path(PATHS$built, "acs_pums_2020_24_rent_value_extract.parquet"))
G <- read_parquet_dt(file.path(PATHS$built, "acs_pums_2020_24_grntp.parquet"),
                     col_select = c("SERIALNO", "GRNTP"))
X <- merge(X, G, by = "SERIALNO", all.x = TRUE, sort = FALSE)
rm(G)

for (col in c("ADJHSG", "RNTP", "GRNTP", "VALP", "BDSP", "RMSP", "MV", "TEN", "WGTP")) {
  set(X, j = col, value = suppressWarnings(as.numeric(X[[col]])))
}
X[, adj  := ADJHSG / 1e6]
X[, yr   := substr(as.character(SERIALNO), 1L, 4L)]
X[, area := unname(amap[paste0(STATE, "_", PUMA)])]
X[, bld  := ifelse(is.na(BLD), "na", as.character(BLD))]
X[, acr  := ifelse(is.na(ACR), "b",  as.character(ACR))]
X[, yb   := ifelse(is.na(YRBLT), "na", as.character(YRBLT))]
X[, bd   := pmin(BDSP, 5)]
X[, rm   := pmin(RMSP, 9)]
X <- X[!(bld %in% c("01", "10")) & !is.na(area)]

trim_by_yr <- function(dt, col) {
  d <- copy(dt)
  d[, `:=`(
    .lo = quantile(get(col), 0.01, na.rm = TRUE, names = FALSE),
    .hi = quantile(get(col), 0.99, na.rm = TRUE, names = FALSE)
  ), by = yr]
  d <- d[get(col) >= .lo & get(col) <= .hi]
  d[, c(".lo", ".hi") := NULL]
  d
}

Rg <- copy(X[TEN == 3 & !is.na(RNTP) & RNTP > 0 & !is.na(GRNTP) & GRNTP > 0])
Rg[, y := log(12 * GRNTP * adj)]
Rg <- trim_by_yr(Rg, "y")

Rc <- copy(X[TEN == 3 & !is.na(RNTP) & RNTP > 0 & MV %in% c(1, 2)])
Rc[, y := log(12 * RNTP * adj)]
Rc <- trim_by_yr(Rc, "y")

V <- copy(X[TEN %in% c(1, 2) & !is.na(VALP) & VALP > 0])
V[, .max_valp := max(VALP, na.rm = TRUE), by = STATE]
V <- V[VALP < .max_valp][, .max_valp := NULL]
V[, y := log(0.0785 * VALP * adj)]
V <- trim_by_yr(V, "y")

CT <- "factor(bd) + factor(rm) + factor(bld) + factor(yb) + factor(acr) + factor(yr)"
CT_noacr <- "factor(bd) + factor(rm) + factor(bld) + factor(yb) + factor(yr)"

fit_area_fe <- function(dt, fml_str) {
  m <- feols(as.formula(fml_str), data = dt, weights = ~WGTP, notes = FALSE, warn = FALSE)
  fe <- fixef(m)$area
  data.table(area = names(fe), val = as.numeric(fe))
}

fe_val <- fit_area_fe(V,  paste0("y ~ ", CT, " | area"))
setnames(fe_val, "val", "value")
fe_gr  <- fit_area_fe(Rg, paste0("y ~ ", CT, " | area"))
setnames(fe_gr, "val", "gross")
fe_ct  <- fit_area_fe(Rc, paste0("y ~ ", CT, " | area"))
setnames(fe_ct, "val", "contract")

keep_p <- c("area", "y", "bd", "rm", "bld", "yb", "yr", "WGTP")
Pd <- rbindlist(list(
  Rg[, ..keep_p][, own := 0L],
  V[,  ..keep_p][, own := 1L]
))
fe_pl <- fit_area_fe(Pd, paste0("y ~ ", CT_noacr, " + own | area"))
setnames(fe_pl, "val", "pooled")
rm(Pd); gc()

cat(sprintf("renters (gross) %d recent-mover renters %d owners %d\n", nrow(Rg), nrow(Rc), nrow(V)))

A <- Reduce(function(a, b) merge(a, b, by = "area"), list(fe_val, fe_gr, fe_ct, fe_pl, wj_dt))
hh_dt <- X[, .(hh = sum(WGTP, na.rm = TRUE) / 5), by = area]
nr_dt <- Rc[, .(n_r = .N), by = area]
nv_dt <- V[,  .(n_v = .N), by = area]

A <- merge(A, hh_dt, by = "area", all.x = TRUE)
A <- merge(A, nr_dt, by = "area", all.x = TRUE)
A <- merge(A, nv_dt, by = "area", all.x = TRUE)
A[, title := unname(tmap[area])]
A <- A[!is.na(n_r) & !is.na(n_v) & n_r >= 100L & n_v >= 100L]
A <- na.omit(A)
setorder(A, area)

wt <- A$hh
for (v in c("value", "gross", "contract", "pooled", "w")) {
  A[, (v) := get(v) - weighted.mean(get(v), wt)]
}

wslope <- function(y, x) {
  xm <- weighted.mean(x, wt)
  ym <- weighted.mean(y, wt)
  sum(wt * (x - xm) * (y - ym)) / sum(wt * (x - xm)^2)
}
wsd <- function(x) {
  xm <- weighted.mean(x, wt)
  sqrt(weighted.mean((x - xm)^2, wt))
}

cat(sprintf("areas %d (MSAs %d)\n", nrow(A), sum(startsWith(A$area, "M"))))

rows <- list()
tops <- list()

for (h in c("gross", "contract", "pooled")) {
  rows[[length(rows) + 1L]] <- data.table(
    kind               = "index",
    index              = h,
    slope_on_value     = wslope(A[[h]], A$value),
    sd                 = wsd(A[[h]]),
    sd_value_over_this = wsd(A$value) / wsd(A[[h]]),
    corr_with_value    = cor(A[[h]], A$value),
    areas              = nrow(A)
  )
}
rows[[length(rows) + 1L]] <- data.table(
  kind           = "index",
  index          = "wage",
  slope_on_value = wslope(A$w, A$value),
  sd             = wsd(A$w),
  areas          = nrow(A)
)

for (sh in c(0.18, 0.33)) {
  sh_s <- as.character(sh)
  for (h in c("value", "gross", "contract", "pooled")) {
    qcol <- paste0("q_", h, "_", sh_s)
    rcol <- paste0("rk_", h, "_", sh_s)
    A[, (qcol) := sh * get(h) - 0.51 * w]
    A[, (rcol) := rank(-get(qcol), ties.method = "average")]
  }

  for (h in c("gross", "contract", "pooled")) {
    for (ref in c("value", "pooled")) {
      if (h == ref) next
      q_ref <- A[[paste0("q_", ref, "_", sh_s)]]
      q_h   <- A[[paste0("q_", h, "_", sh_s)]]
      r_ref <- A[[paste0("rk_", ref, "_", sh_s)]]
      r_h   <- A[[paste0("rk_", h, "_", sh_s)]]
      d_rk  <- abs(r_ref - r_h)
      t20a  <- A[order(r_ref)][1:20, area]
      t20b  <- A[order(r_h)][1:20, area]
      gap   <- q_ref - q_h

      rows[[length(rows) + 1L]] <- data.table(
        kind                   = "qol",
        housing_share          = sh,
        index                  = h,
        reference              = ref,
        areas                  = nrow(A),
        spearman               = cor(q_ref, q_h, method = "spearman"),
        median_abs_rank_change = median(d_rk),
        share_moving_50plus    = mean(d_rk >= 50),
        top20_overlap          = length(intersect(t20a, t20b)),
        sd_q_ref               = wsd(q_ref),
        sd_q_this              = wsd(q_h),
        slope_gap_on_value     = wslope(gap, A$value),
        max_abs_gap            = max(abs(gap))
      )
    }
  }

  for (h in c("value", "pooled", "contract")) {
    rcol <- paste0("rk_", h, "_", sh_s)
    qcol <- paste0("q_", h, "_", sh_s)
    t_ord <- A[order(get(rcol))]
    n_tot <- nrow(t_ord)
    for (part_spec in list(list(p = "top", idx = 1:15), list(p = "bottom", idx = (n_tot - 14L):n_tot))) {
      tt <- t_ord[part_spec$idx]
      tops[[length(tops) + 1L]] <- data.table(
        housing_share = sh,
        index         = h,
        part          = part_spec$p,
        rank          = tt[[rcol]],
        area          = tt$title,
        q             = tt[[qcol]],
        rank_value    = tt[[paste0("rk_value_", sh_s)]],
        rank_pooled   = tt[[paste0("rk_pooled_", sh_s)]],
        rank_contract = tt[[paste0("rk_contract_", sh_s)]]
      )
    }
  }
}

S_out  <- rbindlist(rows, use.names = TRUE, fill = TRUE)
TT_out <- rbindlist(tops, use.names = TRUE)

write_cons_csv(A,      "albouy_qol_metro.csv")
write_cons_csv(S_out,  "albouy_qol_summary.csv")
write_cons_csv(TT_out, "albouy_qol_top15.csv")

print(S_out)
print(TT_out[housing_share == 0.33 & part == "top"])
