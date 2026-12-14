# ==============================================================================
# 16_us_diamond_supply.R
# Compare Bartik inverse housing supply estimates across housing series in
# Diamond's (2013/2016) functional form (Section 7.4).
#
# Ported from 16_us_diamond_supply.py.
# Input:  PATHS$built/diamond_supply_panel.parquet
# Output: out/consequences/diamond_supply_compare.csv
# ==============================================================================

source("code/03_consequences/00_consequences_helpers.R")

set.seed(1306L)

P <- read_parquet_dt(file.path(PATHS$built, "diamond_supply_panel.parquet"))
P[, `:=`(eu = exp(unaval), er = exp(WRLURI))]

SER <- c("value", "diamond", "contract", "gross", "hm_median", "hm_value")
D_G <- 0.021; D_GEO <- 0.024; D_REG <- 0.062

partial_fe <- function(M, fe_vec, w) {
  if (is.null(fe_vec)) return(M)
  grps <- unique(fe_vec)
  out <- M
  for (g in grps) {
    idx <- which(fe_vec == g)
    wg <- w[idx]
    sw <- sum(wg)
    mu <- colSums(M[idx, , drop = FALSE] * wg) / sw
    out[idx, ] <- sweep(M[idx, , drop = FALSE], 2L, mu, "-")
  }
  out
}

tsls_est <- function(d, y_col, fe_vec, w) {
  x <- d$dlnN
  B <- d$B
  Xn <- cbind(x, x * d$eu, x * d$er)
  Z  <- cbind(B, B * d$eu, B * d$er)
  M  <- partial_fe(cbind(d[[y_col]], Xn, Z), fe_vec, w)
  yy <- M[, 1L]
  Xn <- M[, 2:4, drop = FALSE]
  Z  <- M[, 5:7, drop = FALSE]
  Zw <- Z * w
  Pz <- Z %*% solve(crossprod(Z, Zw), crossprod(Zw, Xn))
  as.numeric(solve(crossprod(Pz, Xn * w), crossprod(Pz, yy * w)))
}

specs <- list(
  list(lab = "1980-1990",                 d = P[period == "1980-1990"], fe = NULL),
  list(lab = "long difference 1980-2000", d = P[period == "1980-2000"], fe = NULL),
  list(lab = "stacked decades",           d = P[period != "1980-2000"], fe = "period")
)

base <- P[period == "1980-1990"]
gam_d <- D_G + D_GEO * base$eu + D_REG * base$er
wE <- as.numeric(base$w)

rows <- list(data.table(
  spec              = "Diamond (2013/2016) formula on our 253 areas",
  series            = "diamond published",
  g                 = D_G,
  g_geo             = D_GEO,
  g_reg             = D_REG,
  mean_gamma        = mean(gam_d),
  mean_gamma_empw   = weighted.mean(gam_d, wE),
  sd_gamma          = sd(gam_d),
  corr_with_diamond = 1.0,
  g_lo              = NA_real_,
  g_hi              = NA_real_,
  g_geo_lo          = NA_real_,
  g_geo_hi          = NA_real_,
  g_reg_lo          = NA_real_,
  g_reg_hi          = NA_real_,
  g_reg_se          = NA_real_,
  mean_gamma_lo     = NA_real_,
  mean_gamma_hi     = NA_real_
))

NBOOT <- 300L
for (sp in specs) {
  d <- sp$d
  w <- as.numeric(d$w)
  fev <- if (!is.null(sp$fe)) d[[sp$fe]] else NULL
  sts <- as.character(d$state)
  us <- sort(unique(sts))
  si <- match(sts, us)
  draws <- lapply(seq_len(NBOOT), function(i) rexp(length(us), rate = 1)[si])

  for (h in SER) {
    ycol <- paste0("y_", h)
    b <- tsls_est(d, ycol, fev, w)
    g_vec <- b[1L] + b[2L] * base$eu + b[3L] * base$er
    dt_f <- copy(d)[, `:=`(x0 = dlnN, x1 = dlnN * eu, x2 = dlnN * er, z0 = B, z1 = B * eu, z2 = B * er)]
    fmla <- if (is.null(sp$fe)) paste0(ycol, " ~ 0 | x0 + x1 + x2 ~ z0 + z1 + z2") else paste0(ycol, " ~ 1 | ", sp$fe, " | x0 + x1 + x2 ~ z0 + z1 + z2")
    m_se <- feols(as.formula(fmla), data = dt_f, weights = ~w, cluster = ~state, notes = FALSE)
    g_reg_se_val <- unname(se(m_se)["fit_x2"])

    bb <- matrix(NA_real_, nrow = NBOOT, ncol = 3L)
    gm <- numeric(NBOOT)
    for (i in seq_len(NBOOT)) {
      bi <- tsls_est(d, ycol, fev, w * draws[[i]])
      bb[i, ] <- bi
      gm[i] <- mean(bi[1L] + bi[2L] * base$eu + bi[3L] * base$er)
    }

    rows[[length(rows) + 1L]] <- data.table(
      spec              = sp$lab,
      series            = h,
      g                 = b[1L],
      g_geo             = b[2L],
      g_reg             = b[3L],
      mean_gamma        = mean(g_vec),
      mean_gamma_empw   = weighted.mean(g_vec, wE),
      sd_gamma          = sd(g_vec),
      corr_with_diamond = cor(g_vec, gam_d),
      g_lo              = unname(quantile(bb[, 1L], 0.025)),
      g_hi              = unname(quantile(bb[, 1L], 0.975)),
      g_geo_lo          = unname(quantile(bb[, 2L], 0.025)),
      g_geo_hi          = unname(quantile(bb[, 2L], 0.975)),
      g_reg_lo          = unname(quantile(bb[, 3L], 0.025)),
      g_reg_hi          = unname(quantile(bb[, 3L], 0.975)),
      g_reg_se          = g_reg_se_val,
      mean_gamma_lo     = unname(quantile(gm, 0.025)),
      mean_gamma_hi     = unname(quantile(gm, 0.975))
    )
  }
}

R_out <- rbindlist(rows, use.names = TRUE)
write_cons_csv(R_out, "diamond_supply_compare.csv")
print(R_out[, .(spec, series, g = round(g, 3), g_geo = round(g_geo, 3), g_reg = round(g_reg, 3),
                mean_gamma = round(mean_gamma, 3), sd_gamma = round(sd_gamma, 3),
                corr = round(corr_with_diamond, 3))])
cat(sprintf("Saiz measures on the 253 areas: mean exp(unaval) %.3f mean exp(WRLURI) %.3f\n",
            mean(base$eu), mean(base$er)))
