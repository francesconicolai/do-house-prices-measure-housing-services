# 12_figure_global_forward.R
# Builds Figure 2 (Section 4.3): Rent-to-value elasticity across global markets
# and rent measures under the standardized engine:
#   Panel A: Microdata estimates (unit-level, building-cell, and same-dwelling surveys; 95% CIs)
#   Panel B: All 45 open-publication standardized datasets grouped by rent measure
#            (individual datasets + median & interquartile range)

source("code/00_config.R")
source("code/lib/helpers.R")
source("code/lib/paperfig.R")
suppressPackageStartupMessages(library(patchwork))

t0 <- proc.time()
cat("=== 12_figure_global_forward.R: Building Global Rent-to-Value Elasticity Figure ===\n")

glob <- fread(file.path(PATHS$out, "table2_global_common_spec_R.csv"))

# Exclude standalone mechanism rows (1_hist, 1_switch -> Section 6) and CREA (consent blocker)
g_std <- copy(glob[tier %in% c("1", "2", "3")])

# Map clean 5-way rent measures
g_std[, concept_grp := fcase(
  grepl("^contract", rent_class),          "Registered contracts",
  rent_class == "asking",                  "Asking rents",
  rent_class == "tenant_reported",         "Tenant paid rents",
  rent_class == "landlord_reported",       "Landlord receipts",
  rent_class == "owner_hypothetical",      "Owner equivalence",
  default = "Other"
)]

# ------------------------------------------------------------------
# 1. Panel A: Microdata estimates (Tiers 1-2) with plain market labels
#    Matches all 15 rows of Table 4 Panels A and B
# ------------------------------------------------------------------
pa_spec <- data.table(
  slug = c(
    "ae_dubai", "sg_ura", "taiwan", "korea_seoul", "sg_hdb",
    "us_nyc_firstmover", "gb_zoopla_lr",
    "gb_mvs2024", "us_ahs",
    "gb_was", "es_bde_eff", "us_scf_hist", "us_psid", "italy_shiw", "us_ce"
  ),
  lbl = c(
    "Dubai",
    "Singapore (private)",
    "Taiwan",
    "Seoul",
    "Singapore (public)",
    "New York City",
    "England & Wales",
    "England (surveyor)",
    "United States (paid)",
    "Great Britain (landlords)",
    "Spain (landlords)",
    "United States (landlords)",
    "United States (PSID)",
    "Italy (owners)",
    "United States (CE)"
  ),
  grp_short = c(
    rep("Contract", 5),
    rep("Asking", 2),
    rep("Paid", 2),
    rep("Survey", 6)
  )
)

pa <- merge(pa_spec, g_std, by = "slug", sort = FALSE)
y_pos <- c(16.7, 15.7, 14.7, 13.7, 12.7,
           11.2, 10.2,
           8.7,  7.7,
           6.2,  5.2,  4.2,  3.2,  2.2,  1.2)
pa[, y := y_pos]
pa[, `:=`(
  ci_lo = fifelse(is.finite(beta_f_lo), beta_f_lo, beta_f - 1.96 * beta_f_se),
  ci_hi = fifelse(is.finite(beta_f_hi), beta_f_hi, beta_f + 1.96 * beta_f_se)
)]

# ------------------------------------------------------------------
# 2. Panel B: All 45 open-publication datasets by rent measure
#    Excludes: iceland_hms, slovenia_gurs_etn (non-core Tier 1),
#              us_sec_absee (commercial CMBS, Section 6.4),
#              ca_cma_statcan_crea (CREA consent blocker),
#              bg_sofiaplan (licence confirmation pending)
# ------------------------------------------------------------------
pb <- copy(g_std[concept_grp != "Other" & !slug %in% c(
  "iceland_hms", "slovenia_gurs_etn", "us_sec_absee",
  "ca_cma_statcan_crea", "bg_sofiaplan"
)])
concept_levels <- c(
  "Owner equivalence",
  "Landlord receipts",
  "Tenant paid rents",
  "Asking rents",
  "Registered contracts"
)
pb[, concept_f := factor(concept_grp, levels = concept_levels)]
pb[, y_num := as.numeric(concept_f)]

# Small alternating vertical stagger so close points don't collide, without diagonal tilt
setorder(pb, y_num, beta_f)
pb[, idx_in_grp := seq_len(.N), by = y_num]
pb[, y_dot := y_num + 0.14 + fifelse(idx_in_grp %% 2L == 1L, 0.045, -0.045)]

pb_sum <- pb[, .(
  n_ds   = .N,
  med_bf = median(beta_f, na.rm = TRUE),
  p25_bf = as.numeric(quantile(beta_f, 0.25, na.rm = TRUE)),
  p75_bf = as.numeric(quantile(beta_f, 0.75, na.rm = TRUE)),
  min_bf = min(beta_f, na.rm = TRUE),
  max_bf = max(beta_f, na.rm = TRUE)
), by = .(concept_f, y_num)][order(y_num)]

fwrite(pa,     file.path(PATHS$out, "figure_global_panelA_R.csv"))
fwrite(pb_sum, file.path(PATHS$out, "figure_global_panelB_summary_R.csv"))

# ------------------------------------------------------------------
# 3. Clean, uncluttered publication styling
# ------------------------------------------------------------------
theme_set(theme_paper("full", serif = FALSE, grid = TRUE))

NAVY  <- "#1B365D"
TEAL  <- "#2E6F7E"
SLATE <- "#6E7F8D"
REF   <- "#4A5568"

pA <- ggplot(pa, aes(x = beta_f, y = y)) +
  # Alternating subtle group bands for immediate visual separation
  annotate("rect", xmin = 0.10, xmax = 1.05, ymin = 11.95, ymax = 17.45, fill = "#F4F6F9", alpha = 1) +
  annotate("rect", xmin = 0.10, xmax = 1.05, ymin = 6.95,  ymax = 9.45,  fill = "#F4F6F9", alpha = 1) +
  geom_hline(yintercept = c(11.95, 9.45, 6.95), colour = "#CBD5E1", linewidth = lw(0.55)) +
  geom_vline(xintercept = 1.0, colour = REF, linetype = "dashed", linewidth = lw(0.75)) +
  # Clean right-aligned category headers inside open right margin
  annotate("text", x = 0.96, y = 14.7, label = "Contracts", hjust = 1, vjust = 0.5,
           colour = NAVY, fontface = "bold.italic", size = fs(7.0)) +
  annotate("text", x = 0.96, y = 10.7, label = "Asking",    hjust = 1, vjust = 0.5,
           colour = TEAL, fontface = "bold.italic", size = fs(7.0)) +
  annotate("text", x = 0.96, y = 8.2,  label = "Paid",      hjust = 1, vjust = 0.5,
           colour = "#3B5B8C", fontface = "bold.italic", size = fs(7.0)) +
  annotate("text", x = 0.96, y = 3.2,  label = "Surveys",   hjust = 1, vjust = 0.5,
           colour = "#4B5C6B", fontface = "bold.italic", size = fs(7.0)) +
  geom_errorbar(aes(xmin = ci_lo, xmax = ci_hi, colour = grp_short),
                orientation = "y", width = 0, linewidth = lw(0.7), show.legend = FALSE) +
  geom_point(aes(colour = grp_short, fill = grp_short),
             shape = 21, size = 2.05, stroke = 0.35, show.legend = FALSE) +
  scale_colour_manual(values = c("Contract" = NAVY, "Asking" = TEAL,
                                 "Paid" = "#3B5B8C", "Survey" = SLATE)) +
  scale_fill_manual(values = c("Contract" = NAVY, "Asking" = TEAL,
                               "Paid" = "#3B5B8C", "Survey" = SLATE)) +
  scale_x_continuous(
    limits = c(0.10, 1.05),
    breaks = seq(0.2, 1.0, by = 0.2),
    labels = function(z) sprintf("%.1f", z),
    expand = c(0, 0)
  ) +
  scale_y_continuous(
    breaks = pa$y,
    labels = pa$lbl,
    limits = c(0.45, 17.55),
    expand = c(0, 0)
  ) +
  labs(
    title = "A. Microdata estimates",
    x = "Rent-to-value elasticity",
    y = NULL
  ) +
  theme(
    legend.position = "none",
    panel.grid.major.x = element_line(colour = "#F1F3F5", linewidth = lw(0.4)),
    panel.grid.major.y = element_blank(),
    plot.title = element_text(face = "bold", size = 9.2, hjust = 0, margin = margin(b = 6)),
    axis.title.x = element_text(size = 8.4, margin = margin(t = 5)),
    axis.text.y = element_text(size = 7.6, colour = "#222B35"),
    axis.text.x = element_text(size = 7.8)
  )

pb_labels <- sprintf("%s\n(%d datasets)", as.character(pb_sum$concept_f), pb_sum$n_ds)

pb[, dot_type := fifelse(tier == "1", "Tier 1 microdata", "Tiers 2-3 surveys & areas")]
pb_sum[, dot_type := "Median & IQR"]

pB <- ggplot() +
  # Alternating subtle group lanes + crisp dividers between the 5 rent measures
  annotate("rect", xmin = 0.10, xmax = 1.05, ymin = 4.5, ymax = 5.5, fill = "#F4F6F9", alpha = 1) +
  annotate("rect", xmin = 0.10, xmax = 1.05, ymin = 2.5, ymax = 3.5, fill = "#F4F6F9", alpha = 1) +
  annotate("rect", xmin = 0.10, xmax = 1.05, ymin = 0.5, ymax = 1.5, fill = "#F4F6F9", alpha = 1) +
  geom_hline(yintercept = c(1.5, 2.5, 3.5, 4.5), colour = "#CBD5E1", linewidth = lw(0.55)) +
  geom_vline(xintercept = 1.0, colour = REF, linetype = "dashed", linewidth = lw(0.75)) +
  # Interquartile range bar per rent measure
  geom_segment(data = pb_sum,
               aes(x = p25_bf, xend = p75_bf, y = y_num - 0.16, yend = y_num - 0.16),
               colour = NAVY, linewidth = lw(2.0), alpha = 0.26) +
  # Median diamond
  geom_point(data = pb_sum,
             aes(x = med_bf, y = y_num - 0.16, shape = dot_type, fill = dot_type, colour = dot_type),
             size = 2.55, stroke = 0.55) +
  # Individual dataset dots
  geom_point(data = pb,
             aes(x = beta_f, y = y_dot, shape = dot_type, fill = dot_type, colour = dot_type),
             size = 1.9, stroke = 0.55, alpha = 0.9) +
  scale_shape_manual(
    name = NULL,
    breaks = c("Tier 1 microdata", "Tiers 2-3 surveys & areas", "Median & IQR"),
    values = c("Tier 1 microdata" = 21, "Tiers 2-3 surveys & areas" = 21, "Median & IQR" = 23)
  ) +
  scale_colour_manual(
    name = NULL,
    breaks = c("Tier 1 microdata", "Tiers 2-3 surveys & areas", "Median & IQR"),
    values = c("Tier 1 microdata" = NAVY, "Tiers 2-3 surveys & areas" = TEAL, "Median & IQR" = "white")
  ) +
  scale_fill_manual(
    name = NULL,
    breaks = c("Tier 1 microdata", "Tiers 2-3 surveys & areas", "Median & IQR"),
    values = c("Tier 1 microdata" = NAVY, "Tiers 2-3 surveys & areas" = "white", "Median & IQR" = NAVY)
  ) +
  scale_x_continuous(
    limits = c(0.10, 1.05),
    breaks = seq(0.2, 1.0, by = 0.2),
    labels = function(z) sprintf("%.1f", z),
    expand = c(0, 0)
  ) +
  scale_y_continuous(
    breaks = 1:5,
    labels = pb_labels,
    limits = c(0.45, 5.55),
    expand = c(0, 0)
  ) +
  labs(
    title = sprintf("B. All %d datasets by rent measure", nrow(pb)),
    x = "Rent-to-value elasticity",
    y = NULL
  ) +
  theme(
    legend.position = "bottom",
    legend.text = element_text(size = 7.5, colour = "#222B35"),
    legend.key.size = unit(0.32, "cm"),
    panel.grid.major.x = element_line(colour = "#F1F3F5", linewidth = lw(0.4)),
    panel.grid.major.y = element_blank(),
    plot.title = element_text(face = "bold", size = 9.2, hjust = 0, margin = margin(b = 6)),
    axis.title.x = element_text(size = 8.4, margin = margin(t = 5)),
    axis.text.y = element_text(size = 7.5, lineheight = 0.94, colour = "#222B35"),
    axis.text.x = element_text(size = 7.8)
  )

fig_g <- (pA + pB) +
  plot_layout(ncol = 2, widths = c(1.02, 1), guides = "collect") &
  theme(legend.position = "bottom", legend.box.margin = margin(t = -2, b = 0))
out_base <- file.path(PATHS$fig, "figure_global_forward")
save_fig(fig_g, out_base, width = 6.5, height = 3.75)
cat(sprintf("Saved %s.pdf and .png in %.2fs\n", out_base, (proc.time() - t0)[["elapsed"]]))
