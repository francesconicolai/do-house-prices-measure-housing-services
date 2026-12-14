# 10_figure2_scale_ladder.R
# Builds Figure 3: Shared permanent variance (beta_f * beta_r = Corr(r*, p*)^2)
# across spatial scales from the individual dwelling up to regions:
#   Panel A: England & Wales houses and flats in cross-sectional levels
#   Panel B: Micro-to-aggregate spatial ladders across all 17 multi-level market
#            micro series (muted individual trajectories + bold cross-dataset median & IQR)

source("code/00_config.R")
source("code/lib/helpers.R")
source("code/lib/paperfig.R")
suppressPackageStartupMessages(library(patchwork))

t0 <- proc.time()
cat("=== 10_figure2_scale_ladder.R: Building Figure 3 (Spatial Scale Ladder) ===\n")

t_bw   <- fread(file.path(PATHS$out, "table_uk_bothway_R.csv"))
t_sc   <- fread(file.path(PATHS$out, "table3_scale_ladder_R.csv"))
pb_all <- fread(file.path(PATHS$out, "micro_scale_panelB_R.csv"))

bh <- t_bw[ptype == "house"][1L]
bf <- t_bw[ptype == "flat"][1L]

# ------------------------------------------------------------------
# 1. Panel A data: England & Wales Houses and Flats (Levels)
# ------------------------------------------------------------------
build_gb_ladder <- function(mkt_str, b0, lbl) {
  rbindlist(list(
    data.table(x = 1, rung_lbl = "Same\nhome",    prod = b0$product, se = b0$se_prod),
    t_sc[market == mkt_str & mode == "levels" & rung == "sectors within LA",
         .(x = 2, rung_lbl = "Sector\n(in LA)",   prod = product, se = se_prod)],
    t_sc[market == mkt_str & mode == "levels" & rung == "districts within LA",
         .(x = 3, rung_lbl = "District\n(in LA)", prod = product, se = se_prod)],
    t_sc[market == mkt_str & mode == "levels" & rung == "LAs within region",
         .(x = 4, rung_lbl = "LA\n(in reg.)",     prod = product, se = se_prod)],
    t_sc[market == mkt_str & mode == "levels" & rung == "LAs nationally",
         .(x = 5, rung_lbl = "LA\n(nat.)",        prod = product, se = se_prod)],
    t_sc[market == mkt_str & mode == "levels" & rung == "regions",
         .(x = 6, rung_lbl = "Region",            prod = product, se = se_prod)]
  ))[, series := lbl]
}

gb_h <- build_gb_ladder("England & Wales (house)", bh, "Houses")
gb_f <- build_gb_ladder("England & Wales (flat)",  bf, "Flats")

pa_dt <- rbindlist(list(gb_h, gb_f))
pa_dt[, `:=`(
  lo = pmax(0, prod - 1.96 * se),
  hi = pmin(1.02, prod + 1.96 * se),
  x_plot = x + fifelse(series == "Houses", -0.06, 0.06)
)]

# ------------------------------------------------------------------
# 2. Panel B data: All 17 multi-level micro series across 4 stages
# ------------------------------------------------------------------
med_dt <- pb_all[, .(
  med_prod = median(product, na.rm = TRUE),
  p25_prod = as.numeric(quantile(product, 0.25, na.rm = TRUE)),
  p75_prod = as.numeric(quantile(product, 0.75, na.rm = TRUE)),
  n_series = .N
), by = stage_id][order(stage_id)]
med_dt[, med_lbl := sprintf("%.0f%%", 100 * med_prod)]

pb_ind <- copy(pb_all[slug != "gb_house"])

fwrite(pa_dt,  file.path(PATHS$out, "figure2_panelA_gb_scale_R.csv"))
fwrite(pb_ind, file.path(PATHS$out, "figure2_panelB_intl_scale_R.csv"))
fwrite(med_dt, file.path(PATHS$out, "figure2_panelB_median_R.csv"))

# ------------------------------------------------------------------
# 3. Clean, uncluttered publication styling
# ------------------------------------------------------------------
theme_set(theme_paper("full", serif = FALSE, grid = TRUE))

NAVY  <- "#1B365D"
TEAL  <- "#2E6F7E"
STRAND <- "#A8B5C2"
REF   <- "#4A5568"

fmt_pct_y <- function(z) paste0(round(100 * z), "%")

gb_h_lbl <- copy(pa_dt[series == "Houses"])
gb_h_lbl[, `:=`(
  pct_lbl = sprintf("%.0f%%", 100 * prod),
  y_lbl   = prod - c(0.115, 0.115, 0.105, 0.105, 0.095, 0.085)
)]

pA <- ggplot() +
  geom_hline(yintercept = 1.0, colour = REF, linetype = "dashed", linewidth = lw(0.7)) +
  # Flats (dashed teal + open circles)
  geom_errorbar(data = pa_dt[series == "Flats"],
                aes(x = x_plot, ymin = lo, ymax = hi),
                width = 0.09, colour = TEAL, linewidth = lw(0.55), alpha = 0.55) +
  geom_line(data = pa_dt[series == "Flats"],
            aes(x = x_plot, y = prod, colour = series, linetype = series),
            linewidth = lw(0.95)) +
  geom_point(data = pa_dt[series == "Flats"],
             aes(x = x_plot, y = prod, colour = series, fill = series),
             shape = 21, size = 2.0, stroke = 0.75) +
  # Houses (solid navy + filled circles)
  geom_errorbar(data = pa_dt[series == "Houses"],
                aes(x = x_plot, ymin = lo, ymax = hi),
                width = 0.09, colour = NAVY, linewidth = lw(0.65), alpha = 0.75) +
  geom_line(data = pa_dt[series == "Houses"],
            aes(x = x_plot, y = prod, colour = series, linetype = series),
            linewidth = lw(1.25)) +
  geom_point(data = pa_dt[series == "Houses"],
             aes(x = x_plot, y = prod, colour = series, fill = series),
             shape = 21, size = 2.35, stroke = 0.4) +
  # Clean house percentage labels directly below the solid navy line
  geom_text(data = gb_h_lbl,
            aes(x = x_plot, y = y_lbl, label = pct_lbl),
            colour = NAVY, fontface = "bold", size = fs(6.8)) +
  scale_colour_manual(name = NULL, breaks = c("Houses", "Flats"), values = c("Houses" = NAVY, "Flats" = TEAL)) +
  scale_fill_manual(name = NULL, breaks = c("Houses", "Flats"), values = c("Houses" = NAVY, "Flats" = "white")) +
  scale_linetype_manual(name = NULL, breaks = c("Houses", "Flats"), values = c("Houses" = "solid", "Flats" = "dashed")) +
  scale_x_continuous(
    breaks = 1:6,
    labels = c("Same\nhome", "Sector\n(in LA)", "District\n(in LA)",
               "LA\n(in reg.)", "LA\n(nat.)", "Region"),
    limits = c(0.72, 6.32)
  ) +
  scale_y_continuous(
    limits = c(0.0, 1.07),
    breaks = seq(0, 1, by = 0.25),
    labels = fmt_pct_y,
    expand = c(0, 0)
  ) +
  labs(
    title = "A. England & Wales",
    x = "Spatial comparison unit",
    y = "Shared permanent variance"
  ) +
  theme(
    legend.position = "bottom",
    legend.text = element_text(size = 7.6, colour = "#222B35"),
    legend.key.width = unit(0.65, "cm"),
    legend.box.margin = margin(t = -2, b = 0),
    panel.grid.major.y = element_line(colour = "#F1F3F5", linewidth = lw(0.4)),
    panel.grid.major.x = element_blank(),
    plot.title = element_text(face = "bold", size = 9.3, hjust = 0, margin = margin(b = 6)),
    axis.title.x = element_text(size = 8.4, margin = margin(t = 5)),
    axis.title.y = element_text(size = 8.4, margin = margin(r = 5)),
    axis.text.x = element_text(size = 7.2, lineheight = 0.92),
    axis.text.y = element_text(size = 7.8)
  )

# Panel B: muted light-grey background strands + bold navy median & shaded IQR
pb_ind[, leg := "Individual markets"]
med_dt[, leg := "Median (IQR shaded)"]
med_dt[, y_lbl := med_prod - c(0.085, 0.085, 0.085, 0.085)]

pB <- ggplot() +
  geom_hline(yintercept = 1.0, colour = REF, linetype = "dashed", linewidth = lw(0.7)) +
  # Interquartile range ribbon across all 17 multi-level series
  geom_ribbon(data = med_dt,
              aes(x = stage_id, ymin = p25_prod, ymax = p75_prod),
              fill = NAVY, alpha = 0.14) +
  # Muted individual market trajectories (light strands, no competing dots)
  geom_line(data = pb_ind,
            aes(x = stage_id, y = product, group = slug, colour = leg, linewidth = leg),
            alpha = 0.55) +
  # Bold Cross-Dataset Median trajectory
  geom_line(data = med_dt,
            aes(x = stage_id, y = med_prod, colour = leg, linewidth = leg)) +
  geom_point(data = med_dt,
             aes(x = stage_id, y = med_prod),
             colour = "white", fill = NAVY, shape = 21, size = 2.9, stroke = 0.8) +
  # Direct percentage labels on the 4 median points
  geom_text(data = med_dt,
            aes(x = stage_id, y = y_lbl, label = med_lbl),
            colour = NAVY, fontface = "bold", size = fs(7.1)) +
  scale_colour_manual(
    name = NULL,
    breaks = c("Median (IQR shaded)", "Individual markets"),
    values = c("Median (IQR shaded)" = NAVY, "Individual markets" = STRAND)
  ) +
  scale_linewidth_manual(
    name = NULL,
    breaks = c("Median (IQR shaded)", "Individual markets"),
    values = c("Median (IQR shaded)" = lw(1.55), "Individual markets" = lw(0.55))
  ) +
  scale_x_continuous(
    breaks = 1:4,
    labels = c("Dwelling\nor cell", "Fine local\n(in city/dist.)",
               "City, town,\nor district", "Region or\ncoarse area"),
    limits = c(0.80, 4.20)
  ) +
  scale_y_continuous(
    limits = c(0.0, 1.07),
    breaks = seq(0, 1, by = 0.25),
    labels = fmt_pct_y,
    expand = c(0, 0)
  ) +
  labs(
    title = sprintf("B. Global microdata (%d series)", uniqueN(pb_all$slug)),
    x = "Spatial comparison unit",
    y = NULL
  ) +
  theme(
    legend.position = "bottom",
    legend.text = element_text(size = 7.4, colour = "#222B35"),
    legend.key.width = unit(0.55, "cm"),
    legend.box.margin = margin(t = -2, b = 0),
    panel.grid.major.y = element_line(colour = "#F1F3F5", linewidth = lw(0.4)),
    panel.grid.major.x = element_blank(),
    plot.title = element_text(face = "bold", size = 9.3, hjust = 0, margin = margin(b = 6)),
    axis.title.x = element_text(size = 8.4, margin = margin(t = 5)),
    axis.text.x = element_text(size = 7.2, lineheight = 0.92),
    axis.text.y = element_text(size = 7.8)
  )

fig2 <- pA + pB + plot_layout(ncol = 2, widths = c(1.06, 1))
out_base <- file.path(PATHS$fig, "figure2_scale_ladder")
save_fig(fig2, out_base, width = 6.5, height = 3.55)
cat(sprintf("Saved %s.pdf and .png in %.2fs\n", out_base, (proc.time() - t0)[["elapsed"]]))
