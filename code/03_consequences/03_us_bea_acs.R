# ==============================================================================
# 03_us_bea_acs.R
# The BEA owner premium applied to the US owner-occupied stock, ACS PUMS 2020-2024.
# Ported from 03_us_bea_acs.py.
#
# Output (in out/consequences/):
#   05_bea_acs.csv
# ==============================================================================

source("code/03_consequences/00_consequences_helpers.R")

X <- read_parquet_dt(file.path(PATHS$built, "acs_pums_2020_24_rent_value_extract.parquet"))
for (col in c("ADJHSG", "RNTP", "VALP", "BDSP", "RMSP", "TEN", "WGTP")) {
  set(X, j = col, value = suppressWarnings(as.numeric(X[[col]])))
}

X[, `:=`(
  adj  = ADJHSG / 1e6,
  yr   = substr(as.character(SERIALNO), 1L, 4L),
  puma = paste0(as.character(STATE), "_", as.character(PUMA)),
  bld  = ifelse(is.na(BLD),   "na", as.character(BLD)),
  acr  = ifelse(is.na(ACR),   "b",  as.character(ACR)),
  yb   = ifelse(is.na(YRBLT), "na", as.character(YRBLT)),
  bd   = pmin(BDSP, 5),
  rm   = pmin(RMSP, 9)
)]
X <- X[!(bld %in% c("01", "10"))]

R <- copy(X[TEN == 3 & !is.na(RNTP) & RNTP > 0])
R[, y := log(12 * RNTP * adj)]

V <- copy(X[TEN %in% c(1, 2) & !is.na(VALP) & VALP > 0])
V[, max_val := max(VALP), by = STATE]
V <- V[VALP < max_val][, max_val := NULL]
V[, `:=`(V = VALP * adj, lv = log(VALP * adj))]

cat(sprintf("renters %d owners %d\n", nrow(R), nrow(V)))

fit_predict_by_state <- function(train_dt, test_dt, ycol, self_predict = FALSE) {
  n_te   <- nrow(test_dt)
  out    <- rep(NA_real_, n_te)
  smear  <- rep(NA_real_, n_te)
  fml    <- as.formula(paste0(ycol, " ~ i(bd) + i(rm) + i(bld) + i(yb) + i(acr) + i(yr) | puma"))
  cat_cs <- c("bd", "rm", "bld", "yb", "acr", "yr")

  tr_idx_list <- split(seq_len(nrow(train_dt)), train_dt$STATE)
  te_idx_list <- split(seq_len(n_te), test_dt$STATE)

  for (s in names(tr_idx_list)) {
    te_idx <- te_idx_list[[s]]
    if (is.null(te_idx) || length(te_idx) == 0L) next
    tr <- train_dt[tr_idx_list[[s]]]

    m <- fixest::feols(fml, data = tr, weights = ~WGTP, fixef.rm = "singleton",
                       notes = FALSE, warn = FALSE)
    sm_val <- mean(exp(as.numeric(resid(m))))

    if (self_predict) {
      obs_kept <- seq_len(nrow(tr))
      if (!is.null(m$obs_selection$obsRemoved)) {
        obs_kept <- obs_kept[m$obs_selection$obsRemoved]
      }
      out[te_idx[obs_kept]]   <- as.numeric(fitted(m))
      smear[te_idx[obs_kept]] <- sm_val
    } else {
      te <- copy(test_dt[te_idx])
      fe_pumas <- names(fixef(m)$puma)

      for (cc in cat_cs) {
        tr_vals <- tr[[cc]]
        tr_vals <- tr_vals[!is.na(tr_vals)]
        if (length(tr_vals) == 0L) next
        tab <- table(tr_vals)
        modal_str <- names(tab)[which.max(tab)]
        modal_val <- if (is.numeric(tr_vals)) as.numeric(modal_str) else modal_str
        te_vals <- te[[cc]]
        bad <- !(te_vals %in% unique(tr_vals))
        if (any(bad)) {
          te_vals[bad] <- modal_val
          set(te, j = cc, value = te_vals)
        }
      }

      keep <- te$puma %in% fe_pumas
      if (!any(keep)) next
      p <- as.numeric(predict(m, newdata = te[keep]))
      out[te_idx[keep]]   <- p
      smear[te_idx[keep]] <- sm_val
    }
  }
  list(pred = out, smear = smear)
}

res_re <- fit_predict_by_state(R, V, "y",  self_predict = FALSE)
res_lv <- fit_predict_by_state(V, V, "lv", self_predict = TRUE)

V[, `:=`(lre = res_re$pred, sm = res_re$smear, lvhat = res_lv$pred)]
S <- copy(V[!is.na(lre) & !is.na(lvhat)])
S[, RE := exp(lre) * sm]
S[, e := lv - lvhat]
S[, e := e - sum(e * WGTP) / sum(WGTP), by = puma]
S[, stratum := paste0(puma, "|", bld, "|", bd)]

# Vectorized weighted median by stratum (matching np.searchsorted(cw, cw[-1]/2))
setorder(S, stratum, V)
g_str <- collapse::qG(S$stratum, sort = FALSE)
cw    <- collapse::fcumsum(S$WGTP, g = g_str)
half  <- collapse::fsum(S$WGTP, g = g_str, TRA = "replace_fill") / 2
hit   <- cw >= half
med_dt <- S[hit, .(med = V[1L]), by = stratum]
S <- merge(S, med_dt, by = "stratum", all.x = TRUE, sort = FALSE)

S[, beta_raw := V / med]
S[, BEA := RE * pmin(pmax(beta_raw, 1), 10)]

w <- S$WGTP
rows <- list(
  data.table(item = "owner units (unweighted records)", value = as.numeric(nrow(S))),
  data.table(item = "share of owners with beta > 1",    value = sum((S$beta_raw > 1) * w) / sum(w)),
  data.table(item = "BEA / RE",                         value = sum(S$BEA * w) / sum(S$RE * w)),
  data.table(item = "BEA / RE, no floor",               value = sum(S$RE * pmin(S$beta_raw, 10) * w) / sum(S$RE * w))
)
for (g in c(0.40, 0.73)) {
  Rg <- S$RE * exp(g * S$e)
  rows[[length(rows) + 1L]] <- data.table(
    item  = sprintf("BEA / market rent, g = %.2f", g),
    value = sum(S$BEA * w) / sum(Rg * w)
  )
}

T_dt <- rbindlist(rows)
write_cons_csv(T_dt, "05_bea_acs.csv")
print(T_dt)
