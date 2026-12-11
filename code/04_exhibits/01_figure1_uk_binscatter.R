# 07_figure1_uk_binscatter.R
# Builds Figure 1: Binned scatter of residualized log annual asking rent against
# instrumented residualized log sale price for England and Wales houses and flats,
# alongside the 45-degree benchmark line (beta = 1), using the paper-figures house style.

source("code/00_config.R")
source("code/lib/helpers.R")
source("code/lib/paperfig.R")
suppressPackageStartupMessages(library(patchwork))

cat("=== 07_figure1_uk_binscatter.R: Building Figure 1 (Houses & Flats IV Binscatter) ===\n")

pairs_path <- file.path(PATHS$built, "q1_pairs_365_ext.parquet")
cols_needed <- c(
  "ptype", "sector", "yq", "lr", "lp", "fa", "sap",
  "lprev_x", "prev_x_year",
  "bedrooms", "bathrooms", "receptions", "floor_g",
  "ageband", "built_form", "property_type"
)

pairs <- read_parquet_dt(pairs_path, col_select = cols_needed)

make_binscatter_data <- function(dt, sample_label, n_bins = 20L) {
  d <- prepare_gb_pair_sample(dt[ptype == sample_label],
                              inst_col = "lprev_x",
                              inst_year_col = "prev_x_year",
                              controls = "C2")

  rhs <- "log_fa + sap + i(bedrooms) + i(bathrooms) + i(receptions) + i(floor_g) + i(ageband) + i(built_form) + i(property_type) + i(z_year) | cell"
  fwl_mods <- fixest::feols(as.formula(paste0("c(lr, lp, z_inst) ~ ", rhs)),
                            data = d, notes = FALSE, warn = FALSE)
  res_mat <- resid(fwl_mods)
  r_res <- res_mat[, 1L]
  p_res <- res_mat[, 2L]
  z_res <- res_mat[, 3L]

  # First-stage predicted persistent price residual: p_hat = (cov(p,z)/var(z)) * z_res
  fs_slope <- sum(p_res * z_res) / sum(z_res^2)
  p_hat    <- fs_slope * z_res
  beta_iv  <- sum(r_res * z_res) / sum(p_res * z_res)

  # Cluster-robust SE for the IV slope
  est_iv <- fixest::feols(
    as.formula(paste0("lr ~ ", sub(" \\| cell$", "", rhs), " | cell | lp ~ z_inst")),
    data = d, cluster = ~sector, notes = FALSE, warn = FALSE
  )
  se_iv <- unname(se(est_iv)["fit_lp"])

  # Equal-sized bins on p_hat using pure data.table / collapse (zero dplyr)
  bin_id <- fast_ntile(p_hat, n_bins)
  bdf <- data.table(p_hat = p_hat, r_res = r_res, bin = bin_id)[
    , .(
      x    = collapse::fmean(p_hat),
      y    = collapse::fmean(r_res),
      se_y = collapse::fsd(r_res) / sqrt(.N),
      n    = .N
    ),
    by = bin
  ]
  setorder(bdf, bin)
  list(bins = bdf, beta = beta_iv, se = se_iv, N = nrow(d))
}

h_dat <- make_binscatter_data(pairs, "house", n_bins = 20L)
f_dat <- make_binscatter_data(pairs, "flat",  n_bins = 20L)

# Export underlying bin data for replication transparency
fwrite(
  rbindlist(list(
    h_dat$bins[, sample := "house"],
    f_dat$bins[, sample := "flat"]
  )),
  file.path(PATHS$out, "figure1_binscatter_bins_R.csv")
)

theme_set(theme_paper("full", serif = FALSE, grid = TRUE))

# Signature deep navy & slate palette matching Attentive_Asset_Demand
NAVY  <- "#1B365D"
SLATE <- "#7F8C9B"

build_panel <- function(obj, title_str, show_ylab = TRUE) {
  lims <- c(-0.18, 0.18)
  grid_x <- seq(lims[1], lims[2], length.out = 200)
  fit_df <- data.frame(
    x    = grid_x,
    y    = obj$beta * grid_x,
    ymin = (obj$beta - 1.96 * obj$se) * grid_x,
    ymax = (obj$beta + 1.96 * obj$se) * grid_x
  )
  fit_df$lo <- pmin(fit_df$ymin, fit_df$ymax)
  fit_df$hi <- pmax(fit_df$ymin, fit_df$ymax)

  slope_lbl <- sprintf("Slope = %.2f", obj$beta)
  fmt_pct <- function(z) {
    ifelse(abs(z) < 1e-9, "0%",
           ifelse(z > 0, paste0("+", round(100 * z), "%"), paste0(round(100 * z), "%")))
  }

  ggplot() +
    geom_hline(yintercept = 0, colour = "#D9DEE4", linewidth = lw(0.5)) +
    geom_vline(xintercept = 0, colour = "#D9DEE4", linewidth = lw(0.5)) +
    geom_abline(intercept = 0, slope = 1, colour = SLATE,
                linetype = "42", linewidth = lw(0.85)) +
    geom_ribbon(data = fit_df, aes(x = x, ymin = lo, ymax = hi),
                fill = NAVY, alpha = 0.15) +
    geom_line(data = fit_df, aes(x = x, y = y),
              colour = NAVY, linewidth = lw(1.25)) +
    geom_point(data = obj$bins, aes(x = x, y = y),
               colour = NAVY, fill = NAVY,
               shape = 21, size = 1.85, stroke = 0.25) +
    annotate("text", x = 0.125, y = 0.145, label = "45-degree line",
             hjust = 1, vjust = 0.5, colour = SLATE, size = fs(8.0)) +
    scale_x_continuous(
      limits = lims,
      breaks = seq(-0.15, 0.15, by = 0.05),
      labels = fmt_pct
    ) +
    scale_y_continuous(
      limits = lims,
      breaks = seq(-0.15, 0.15, by = 0.05),
      labels = fmt_pct
    ) +
    coord_fixed(ratio = 1, xlim = lims, ylim = lims, expand = FALSE) +
    labs(
      title = title_str,
      x = "Predicted log sale price residual",
      y = if (show_ylab) "Log rent residual" else NULL
    ) +
    theme(
      panel.grid.major.y = element_line(colour = "#F1F3F5", linewidth = lw(0.4)),
      plot.title = element_text(face = "bold", size = 9.5, hjust = 0, margin = margin(b = 6)),
      axis.title.x = element_text(size = 8.6, margin = margin(t = 5)),
      axis.title.y = element_text(size = 8.6, margin = margin(r = 5)),
      axis.text = element_text(size = 7.9)
    )
}

p_houses <- build_panel(h_dat, "A. Houses", show_ylab = TRUE)
p_flats  <- build_panel(f_dat, "B. Flats",  show_ylab = FALSE)

fig1 <- p_houses + p_flats + plot_layout(ncol = 2, widths = c(1, 1))

out_base <- file.path(PATHS$fig, "figure1_uk_binscatter")
save_fig(fig1, out_base, width = 6.5, height = 3.2)
cat(sprintf("Saved %s.pdf and .png (houses beta=%.4f, flats beta=%.4f)\n",
            out_base, h_dat$beta, f_dat$beta))
