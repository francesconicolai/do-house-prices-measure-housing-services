# ==============================================================================
# 16_in_nss76_77_structure_land.R
# India NSS 76 (2018 rents) + NSS 77 AIDIS (June 2018 structure & homestead land).
# Port of 16_in_nss76_77_structure_land.py
#
# Output:
#   out/upstream/Z_india_structure_land.csv
# ==============================================================================

source("code/00_config.R")
source("code/lib/helpers.R")
suppressPackageStartupMessages(library(haven))

Z77 <- file.path(PATHS$raw, "in_mospi", "raw", "nss77_aidis", "STATA_DI_77.zip")
Z76 <- file.path(PATHS$raw, "in_mospi", "raw", "nss76", "STATA_DSHH_76.zip")

read_dta_zip <- function(zpath, member, cols = NULL) {
  td <- tempfile("nss_"); dir.create(td)
  on.exit(unlink(td, recursive = TRUE), add = TRUE)
  unzip(zpath, files = member, exdir = td)
  f <- file.path(td, member)
  dt <- if (is.null(cols)) haven::read_dta(f) else haven::read_dta(f, col_select = all_of(cols))
  as.data.table(haven::zap_labels(dt))
}

l77 <- unzip(Z77, list = TRUE)$Name
m05 <- l77[grepl("Level - 05", l77, fixed = TRUE)][1L]
m06 <- l77[grepl("Level - 06", l77, fixed = TRUE)][1L]
m07 <- l77[grepl("Level - 07", l77, fixed = TRUE)][1L]

b51 <- read_dta_zip(Z77, m05, c("HHID", "Sector", "State", "State_District", "b5pt1q1", "b5pt1q5", "MLT"))
b52 <- read_dta_zip(Z77, m06, c("HHID", "Sector", "State", "State_District", "b5pt2q1", "b5pt2q5", "MLT"))
b6  <- read_dta_zip(Z77, m07, c("HHID", "Sector", "State", "State_District", "b6q3", "b6q4", "b6q5", "MLT"))

struct <- b6[trimws(as.character(b6q3)) %in% c("01", "1") & !is.na(b6q5) & b6q5 >= 1000,
             .(val_struct = sum(b6q5, na.rm = TRUE),
               area_sqm   = sum(b6q4, na.rm = TRUE),
               mlt        = MLT[1L]),
             by = .(HHID, State, State_District, Sector)]

h_rur <- b51[trimws(as.character(b5pt1q1)) == "98" & !is.na(b5pt1q5) & b5pt1q5 >= 1000,
             .(HHID, val_land = as.numeric(b5pt1q5))]
h_urb <- b52[trimws(as.character(b5pt2q1)) == "98" & !is.na(b5pt2q5) & b5pt2q5 >= 1000,
             .(HHID, val_land = as.numeric(b5pt2q5))]
land  <- rbindlist(list(h_rur, h_urb))[, .(val_land = sum(val_land, na.rm = TRUE)), by = HHID]

hh77 <- merge(struct, land, by = "HHID", all.x = TRUE)
hh77[, `:=`(
  val_total      = val_struct + ifelse(is.na(val_land), 0, val_land),
  State_District = sprintf("%04s", trimws(as.character(State_District))),
  State          = sprintf("%02s", trimws(as.character(State))),
  Sector         = trimws(as.character(Sector))
)]
hh77[, State_District := gsub(" ", "0", State_District, fixed = TRUE)]
hh77[, State := gsub(" ", "0", State, fixed = TRUE)]

l07 <- read_dta_zip(
  Z76, "STATA_DSHH_76/L07_Particulars_of_dwelling.dta",
  c("HHID", "State", "DistrictCode", "Sector", "montly_rent", "total_area", "Multiplier1")
)
l07 <- l07[!is.na(montly_rent) & montly_rent >= 100]
l07[, `:=`(
  State_District = gsub(" ", "0", sprintf("%04s", trimws(as.character(DistrictCode))), fixed = TRUE),
  State          = gsub(" ", "0", sprintf("%02s", trimws(as.character(State))), fixed = TRUE),
  Sector         = trimws(as.character(Sector)),
  annual_rent    = as.numeric(montly_rent) * 12
)]

u77 <- copy(hh77[Sector == "2"])
set.seed(42L)
u77[, half := sample(0:1, .N, replace = TRUE)]
u76 <- copy(l07[Sector == "2"])

g_r <- u76[, .(ln_r = mean(log(annual_rent)), n_r = .N), by = .(State, State_District)]
g_p <- u77[, .(
  ln_p = mean(log(val_total)),
  ln_s = mean(log(val_struct)),
  ln_l = if (sum(!is.na(val_land)) >= 5L) mean(log(val_land[!is.na(val_land)])) else NA_real_,
  n_p  = .N
), by = .(State, State_District)]

g_pA <- u77[half == 0L, .(
  ln_pA = mean(log(val_total)),
  ln_sA = mean(log(val_struct)),
  ln_lA = if (sum(!is.na(val_land)) >= 3L) mean(log(val_land[!is.na(val_land)])) else NA_real_
), by = State_District]

g_pB <- u77[half == 1L, .(
  ln_pB = mean(log(val_total)),
  ln_sB = mean(log(val_struct)),
  ln_lB = if (sum(!is.na(val_land)) >= 3L) mean(log(val_land[!is.na(val_land)])) else NA_real_
), by = State_District]

df <- merge(g_r, g_p, by = c("State", "State_District"))
df <- merge(df, g_pA, by = "State_District")
df <- merge(df, g_pB, by = "State_District")
df <- df[n_r >= 10L & n_p >= 20L]

rows <- list()
for (fe_spec in list(list(lbl = "National", fe = ""), list(lbl = "State FE", fe = " + factor(State)"))) {
  for (cs in list(list(c = "Total value", a = "ln_pA", b = "ln_pB"),
                  list(c = "Structure",   a = "ln_sA", b = "ln_sB"),
                  list(c = "Homestead land", a = "ln_lA", b = "ln_lB"))) {
    sub <- copy(df[!is.na(ln_r) & !is.na(get(cs$a)) & !is.na(get(cs$b))])
    fs  <- feols(as.formula(paste0(cs$a, " ~ ", cs$b, fe_spec$fe)), data = sub, notes = FALSE)
    sub[, xhat := fitted(fs)]
    ss  <- feols(as.formula(paste0("ln_r ~ xhat", fe_spec$fe)), data = sub, vcov = "HC1", notes = FALSE)
    rows[[length(rows) + 1L]] <- data.table(
      level = "Urban district", fe = fe_spec$lbl, estimator = "Split-half IV",
      component = cs$c,
      beta = round(unname(coef(ss)["xhat"]), 4),
      se   = round(unname(se(ss)["xhat"]), 4),
      fs_t = round(unname(coef(fs)[cs$b] / se(fs)[cs$b]), 1),
      N    = as.integer(nrow(sub))
    )
  }
}

hr <- copy(df[!is.na(ln_r) & !is.na(ln_s) & !is.na(ln_l)])
for (fe_spec in list(list(lbl = "National", fe = ""), list(lbl = "State FE", fe = " + factor(State)"))) {
  m <- feols(as.formula(paste0("ln_r ~ ln_s + ln_l", fe_spec$fe)), data = hr, vcov = "HC1", notes = FALSE)
  for (cs in list(list(c = "Horse race: Structure", col = "ln_s"),
                  list(c = "Horse race: Homestead land", col = "ln_l"))) {
    rows[[length(rows) + 1L]] <- data.table(
      level = "Urban district", fe = fe_spec$lbl, estimator = "OLS horse race",
      component = cs$c,
      beta = round(unname(coef(m)[cs$col]), 4),
      se   = round(unname(se(m)[cs$col]), 4),
      fs_t = NA_real_,
      N    = as.integer(nrow(hr))
    )
  }
}

st_r <- u76[, .(ln_r = mean(log(annual_rent))), by = State]
st_p <- u77[, .(ln_p = mean(log(val_total)),
                ln_s = mean(log(val_struct)),
                ln_l = mean(log(val_land[!is.na(val_land)]))), by = State]
st <- merge(st_r, st_p, by = "State")
for (cs in list(list(c = "Total value", col = "ln_p"),
                list(c = "Structure", col = "ln_s"),
                list(c = "Homestead land", col = "ln_l"))) {
  m <- feols(as.formula(paste0("ln_r ~ ", cs$col)), data = st, vcov = "HC1", notes = FALSE)
  rows[[length(rows) + 1L]] <- data.table(
    level = "Urban state", fe = "National", estimator = "OLS",
    component = cs$c,
    beta = round(unname(coef(m)[cs$col]), 4),
    se   = round(unname(se(m)[cs$col]), 4),
    fs_t = NA_real_,
    N    = as.integer(nrow(st))
  )
}

out_dt <- rbindlist(rows, use.names = TRUE)
out_up <- file.path(PATHS$out, "upstream")
dir.create(out_up, recursive = TRUE, showWarnings = FALSE)
fwrite(out_dt, file.path(out_up, "Z_india_structure_land.csv"))
print(out_dt)
