# 19_figure_mechanisms.R
# Builds Figure 4: Two-panel mechanism test figure in the paper-figures house style:
#   Panel A ("A. Subsequent capital gains"): Binned scatter (20 equal-sized bins)
#     of FWL-residualized annualized repeat-sale price appreciation (%/year)
#     against instrumented permanent log sale price residual (%) across 381,709
#     three-sale houses in England & Wales, alongside the IV fit (-2.66%/yr)
#     and the user-cost benchmark slope required to close the rent gap (+3.18%/yr).
#   Panel B ("B. Purchase price by buyer type"): Decile binscatter of within-sector
#     log purchase price residual (%) against previous-sale log price residual (%)
#     separately for owner-occupier buyers (N = 693,339) and buy-to-let landlord
#     buyers (N = 30,075), alongside the rent response on landlord purchases.

source("code/00_config.R")
source("code/lib/helpers.R")
source("code/lib/paperfig.R")
suppressPackageStartupMessages(library(patchwork))

t0 <- proc.time()
cat("=== 19_figure_mechanisms.R: Building Figure 4 (Mechanisms) ===\n")

fa <- fread(file.path(PATHS$out, "figure4_panelA_growth_bins_R.csv"))
fb <- fread(file.path(PATHS$out, "figure4_panelB_buyer_bins_R.csv"))

theme_set(theme_paper("full", serif = FALSE, grid = TRUE))

NAVY  <- "#1B365D"
TEAL  <- "#2E6F7E"
VERM  <- "#B84A27"
SLATE <- "#6E7B8B"

fmt_pct_x <- function(z) {
  ifelse(abs(z) < 1e-9, "0%",
         ifelse(z > 0, paste0("+", round(100 * z), "%"), paste0(round(100 * z), "%")))
}
fmt_pct_rate <- function(z) {
  ifelse(abs(z) < 1e-9, "0.0%",
         ifelse(z > 0, sprintf("+%.1f%%", 100 * z), sprintf("%.1f%%", 100 * z)))
}

# ------------------------------------------------------------------
# Panel A: Subsequent Annualized Repeat-Sale Appreciation vs Permanent Value
# ------------------------------------------------------------------
b_iv   <- fa$beta_iv[1L]
se_iv  <- fa$se_iv[1L]
b_need <- fa$needed_gap[1L]

xmax_a <- max(0.18, ceiling(max(abs(fa$x), na.rm = TRUE) * 100 + 1.5) / 100)
xlim_a <- c(-xmax_a, xmax_a)
ymax_a <- max(0.0085, max(abs(c(fa$y, b_need * xmax_a * 0.95)), na.rm = TRUE) * 1.12)
ylim_a <- c(-ymax_a, ymax_a)
gx_a   <- seq(min(fa$x) * 1.03, max(fa$x) * 1.03, length.out = 200L)

fit_a <- data.frame(
  x  = gx_a,
  y  = b_iv * gx_a,
  lo = pmin((b_iv - 1.96 * se_iv) * gx_a, (b_iv + 1.96 * se_iv) * gx_a),
  hi = pmax((b_iv - 1.96 * se_iv) * gx_a, (b_iv + 1.96 * se_iv) * gx_a)
)

pA <- ggplot() +
  geom_hline(yintercept = 0, colour = "#D9DEE4", linewidth = lw(0.5)) +
  geom_vline(xintercept = 0, colour = "#D9DEE4", linewidth = lw(0.5)) +
  geom_abline(intercept = 0, slope = b_need, colour = SLATE,
              linetype = "42", linewidth = lw(0.9)) +
  geom_ribbon(data = fit_a, aes(x = x, ymin = lo, ymax = hi),
              fill = NAVY, alpha = 0.16) +
  geom_line(data = fit_a, aes(x = x, y = y),
            colour = NAVY, linewidth = lw(1.25)) +
  geom_point(data = fa, aes(x = x, y = y),
             colour = NAVY, fill = NAVY,
             shape = 21, size = 1.9, stroke = 0.25) +
  scale_x_continuous(
    limits = xlim_a,
    breaks = seq(-0.20, 0.20, by = 0.10),
    labels = fmt_pct_x,
    expand = c(0, 0)
  ) +
  scale_y_continuous(
    limits = ylim_a,
    breaks = seq(-0.006, 0.006, by = 0.003),
    labels = fmt_pct_rate,
    expand = c(0, 0)
  ) +
  labs(
    x = "Instrumented log sale price residual",
    y = "Annualized price growth residual"
  ) +
  theme(
    panel.grid.major.y = element_line(colour = "#F1F3F5", linewidth = lw(0.4)),
    panel.grid.major.x = element_blank(),
    plot.title = element_text(face = "bold", size = 9.3, hjust = 0, margin = margin(b = 6)),
    axis.title.x = element_text(size = 8.4, margin = margin(t = 5)),
    axis.title.y = element_text(size = 8.4, margin = margin(r = 5)),
    axis.text = element_text(size = 7.8)
  )

# ------------------------------------------------------------------
# Panel B: Purchase Price Pass-Through by Buyer Type (Owner vs Landlord)
# ------------------------------------------------------------------
sl_o  <- fb$slope_owner_nogap[1L]
sl_l  <- fb$slope_landlord_nogap[1L]
lvl_l <- fb$level_landlord_nogap[1L]
sl_r  <- fb$slope_rent_rf[1L]

xlim_b <- c(-0.44, 0.39)
ylim_b <- c(-0.26, 0.21)
gx_b   <- seq(-0.405, 0.345, length.out = 200L)

fit_b_own <- data.frame(x = gx_b, y = sl_o * gx_b, grp = "Owner-occupier buyer")
fit_b_ll  <- data.frame(x = gx_b, y = lvl_l + sl_l * gx_b, grp = "Landlord buyer")
fit_b_rnt <- data.frame(x = gx_b, y = lvl_l + sl_r * gx_b)

pts_b <- rbindlist(list(
  fb[, .(x = z0_mean, y = z1r_owner,    grp = "Owner-occupier buyer")],
  fb[, .(x = z0_mean, y = z1r_landlord, grp = "Landlord buyer")]
))

pB <- ggplot() +
  geom_hline(yintercept = 0, colour = "#D9DEE4", linewidth = lw(0.5)) +
  geom_vline(xintercept = 0, colour = "#D9DEE4", linewidth = lw(0.5)) +
  # Dotted rent-response benchmark line anchored at landlord intercept
  geom_line(data = fit_b_rnt, aes(x = x, y = y),
            colour = SLATE, linetype = "22", linewidth = lw(0.85)) +
  # Fitted pass-through schedules
  geom_line(data = fit_b_own, aes(x = x, y = y, colour = grp, linetype = grp),
            linewidth = lw(1.2)) +
  geom_line(data = fit_b_ll, aes(x = x, y = y, colour = grp, linetype = grp),
            linewidth = lw(1.1)) +
  # Decile means
  geom_point(data = pts_b[grp == "Owner-occupier buyer"],
             aes(x = x, y = y, colour = grp, fill = grp, shape = grp),
             size = 2.05, stroke = 0.45) +
  geom_point(data = pts_b[grp == "Landlord buyer"],
             aes(x = x, y = y, colour = grp, fill = grp, shape = grp),
             size = 2.05, stroke = 0.75) +
  scale_colour_manual(
    name = NULL,
    breaks = c("Owner-occupier buyer", "Landlord buyer"),
    values = c("Owner-occupier buyer" = NAVY, "Landlord buyer" = VERM)
  ) +
  scale_fill_manual(
    name = NULL,
    breaks = c("Owner-occupier buyer", "Landlord buyer"),
    values = c("Owner-occupier buyer" = NAVY, "Landlord buyer" = "white")
  ) +
  scale_shape_manual(
    name = NULL,
    breaks = c("Owner-occupier buyer", "Landlord buyer"),
    values = c("Owner-occupier buyer" = 21, "Landlord buyer" = 24)
  ) +
  scale_linetype_manual(
    name = NULL,
    breaks = c("Owner-occupier buyer", "Landlord buyer"),
    values = c("Owner-occupier buyer" = "solid", "Landlord buyer" = "dashed")
  ) +
  scale_x_continuous(
    limits = xlim_b,
    breaks = seq(-0.40, 0.30, by = 0.20),
    labels = fmt_pct_x,
    expand = c(0, 0)
  ) +
  scale_y_continuous(
    limits = ylim_b,
    breaks = seq(-0.20, 0.20, by = 0.10),
    labels = fmt_pct_x,
    expand = c(0, 0)
  ) +
  labs(
    x = "Previous-sale log price residual",
    y = "Purchase log price residual"
  ) +
  theme(
    legend.position = "bottom",
    legend.text = element_text(size = 7.4, colour = "#222B35"),
    legend.key.width = unit(0.60, "cm"),
    legend.box.margin = margin(t = -3, b = 0),
    panel.grid.major.y = element_line(colour = "#F1F3F5", linewidth = lw(0.4)),
    panel.grid.major.x = element_blank(),
    plot.title = element_text(face = "bold", size = 9.3, hjust = 0, margin = margin(b = 6)),
    axis.title.x = element_text(size = 8.4, margin = margin(t = 5)),
    axis.title.y = element_text(size = 8.4, margin = margin(r = 4)),
    axis.text = element_text(size = 7.8)
  )

out_a <- file.path(PATHS$fig, "figure4_appreciation")
out_b <- file.path(PATHS$fig, "figure5_passthrough")
save_fig(pA, out_a, width = 5.2, height = 3.35)
save_fig(pB, out_b, width = 5.2, height = 3.55)
cat(sprintf("Saved %s and %s (.pdf/.png) in %.2fs\n", out_a, out_b, (proc.time() - t0)[["elapsed"]]))
