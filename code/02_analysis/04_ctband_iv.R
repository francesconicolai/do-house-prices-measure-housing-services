# 05_ctband_iv.R
# High-performance R estimation of the VOA Council Tax Band IV
# using the 21.21M-property collection (PATHS$ctbands) paired with
# q1_pairs_365_ext.parquet via DuckDB + fixest + data.table.
# Outputs:
#   - replication_R/output/ctband_sources_R.csv (acquisition channel summary)
#   - replication_R/output/ctband_iv_R.csv (pair 2SLS & common-sample IV, houses and flats)

source("code/00_config.R")
source("code/lib/helpers.R")

t0 <- proc.time()
cat("=== 05_ctband_iv.R: Council Tax Band IV (21.2M dataset) ===\n")

ct_path    <- PATHS$ctbands
pairs_path <- file.path(PATHS$built, "q1_pairs_365_ext.parquet")

if (!file.exists(ct_path) || !file.exists(pairs_path)) {
  cat("Skipping 05_ctband_iv.R: council tax band or pairs Parquet not present on this machine.\n")
} else {
  con <- db_connect_fast()

  # 1. Acquisition channel breakdown across all 21.21M records
  src_dt <- data.table::setDT(DBI::dbGetQuery(con, sprintf("
    SELECT
      CASE
        WHEN band_source_id ILIKE '%%foi%%' THEN 'FOI disclosure'
        WHEN band_source_id ILIKE '%%hmrc%%' OR band_source_id ILIKE '%%gov%%'
             OR band_source_url ILIKE '%%tax.service.gov.uk%%' THEN 'GOV.UK / VOA lookup scrape'
        WHEN band_source_id ILIKE '%%map%%' OR band_source_id ILIKE '%%gis%%' THEN 'Council GIS / map layer'
        WHEN band_status = 'live_lookup' THEN 'Council portal lookup scrape'
        ELSE 'Council open / FOI extract'
      END AS channel,
      count(*) AS total_rows,
      count(*) FILTER (WHERE band IS NOT NULL) AS banded_rows,
      count(DISTINCT uprn) FILTER (WHERE uprn IS NOT NULL AND band IS NOT NULL) AS distinct_uprns,
      count(DISTINCT area_code) AS distinct_councils
    FROM '%s'
    GROUP BY 1
    ORDER BY 2 DESC
  ", ct_path)))
  fwrite(src_dt, file.path(PATHS$out, "ctband_sources_R.csv"))

  summary_ct <- DBI::dbGetQuery(con, sprintf("
    SELECT
      count(*) AS total_rows,
      count(*) FILTER (WHERE band IS NOT NULL) AS rows_with_band,
      count(DISTINCT uprn) FILTER (WHERE uprn IS NOT NULL AND band IS NOT NULL) AS distinct_uprn_with_band,
      count(DISTINCT area_code) AS distinct_councils
    FROM '%s'
  ", ct_path))

  # 2. Conflict-free single-band UPRN table joined directly to 365-day pairs in DuckDB on BIGINT UPRN
  DBI::dbExecute(con, sprintf("
    CREATE TEMP TABLE ctb AS
    SELECT
      try_cast(uprn AS BIGINT) AS uprn,
      any_value(band) AS band,
      any_value(left(area_code, 1) = 'W') AS wales
    FROM '%s'
    WHERE uprn IS NOT NULL
      AND band IS NOT NULL
      AND NOT coalesce(band_disagreement, FALSE)
      AND NOT coalesce(ambiguous_uprn_evidence, FALSE)
      AND NOT coalesce(shared_uprn, FALSE)
      AND band_status <> 'conflicting_latest_evidence'
    GROUP BY 1
    HAVING count(DISTINCT band) = 1
  ", ct_path))

  usable_ct <- DBI::dbGetQuery(con, "
    SELECT count(*) AS usable_uprns, sum(cast(wales AS INT)) AS wales_uprns FROM ctb
  ")
  cat(sprintf("Council tax bands: %.2fM banded rows (%d councils), %.2fM usable unique UPRNs\n",
              summary_ct$rows_with_band / 1e6, summary_ct$distinct_councils,
              usable_ct$usable_uprns / 1e6))

  # Valuation midpoints: England 1 April 1991 (Bands A-H), Wales 1 April 2003 (Bands A-I)
  bm <- data.table(
    band  = c(LETTERS[1:8], LETTERS[1:9]),
    wales = c(rep(FALSE, 8), rep(TRUE, 9)),
    zb    = log(c(20000, 46000, 60000, 78000, 104000, 140000, 240000, 400000,
                  22000, 54500, 78000, 107000, 142500, 192500, 273500, 374000, 530000))
  )
  duckdb::duckdb_register(con, "bm", bm)

  # Direct SQL hash-join against required columns of q1_pairs_365_ext.parquet
  m_dt <- data.table::setDT(DBI::dbGetQuery(con, sprintf("
    SELECT
      p.ptype, p.sector, p.yq, p.lr, p.lp, p.fa, p.sap,
      p.lprev_x, p.prev_x_year,
      p.bedrooms, p.bathrooms, p.receptions,
      coalesce(cast(p.floor_g AS VARCHAR), 'na') AS floor_g,
      coalesce(cast(p.ageband AS VARCHAR), 'na') AS ageband,
      coalesce(cast(p.built_form AS VARCHAR), 'na') AS built_form,
      coalesce(cast(p.property_type AS VARCHAR), 'na') AS property_type,
      m.zb
    FROM read_parquet('%s') p
    INNER JOIN ctb t ON try_cast(p.uprn AS BIGINT) = t.uprn
    INNER JOIN bm m ON t.band = m.band AND t.wales = m.wales
    WHERE p.lr IS NOT NULL AND p.lp IS NOT NULL AND p.fa IS NOT NULL AND p.fa > 0
  ", gsub("\\\\", "/", pairs_path))))
  DBI::dbDisconnect(con, shutdown = TRUE)

  m_dt[, log_fa := log(fa)]
  c2_rhs <- "log_fa + i(bedrooms) + i(bathrooms) + i(receptions) + i(floor_g) + i(ageband) + sap + i(built_form) + i(property_type)"

  out_rows <- list()
  for (pt in c("house", "flat")) {
    sub <- copy(m_dt[ptype == pt])
    med_sap <- collapse::fmedian(sub$sap)
    sub[is.na(sap), sap := med_sap]
    sub[, cell := .GRP, by = .(sector, yq)]

    f_ols <- as.formula(paste0("lr ~ lp + ", c2_rhs, " | cell"))
    f_iv  <- as.formula(paste0("lr ~ ", c2_rhs, " | cell | lp ~ zb"))

    est_ols <- feols(f_ols, data = sub, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
    est_iv  <- feols(f_iv,  data = sub, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
    fs_est  <- est_iv$iv_first_stage$lp

    out_rows[[length(out_rows) + 1L]] <- data.table(
      sample          = pt,
      design          = "pair 2SLS",
      instrument      = "band",
      N               = nobs(est_iv),
      beta            = coef(est_iv)[["fit_lp"]],
      se              = se(est_iv)[["fit_lp"]],
      first_stage     = coef(fs_est)[["zb"]],
      first_stage_F   = (tstat(fs_est)[["zb"]])^2,
      ols             = coef(est_ols)[["lp"]],
      ols_se          = se(est_ols)[["lp"]],
      total_band_rows = summary_ct$rows_with_band,
      usable_uprns    = usable_ct$usable_uprns
    )

    # Common-sample check against previous-sale IV
    sub_cs <- sub[!is.na(lprev_x) & !is.na(prev_x_year)]
    for (spec_info in list(
      list(inst = "band",                 rhs_iv = "zb"),
      list(inst = "previous sale",        rhs_iv = "lprev_x"),
      list(inst = "band + previous sale", rhs_iv = "zb + lprev_x")
    )) {
      f_cs <- as.formula(paste0("lr ~ ", c2_rhs, " + i(prev_x_year) | cell | lp ~ ", spec_info$rhs_iv))
      est_cs <- feols(f_cs, data = sub_cs, cluster = ~sector, fixef.rm = "singleton", notes = FALSE, warn = FALSE)
      out_rows[[length(out_rows) + 1L]] <- data.table(
        sample          = pt,
        design          = "pair 2SLS, common sample",
        instrument      = spec_info$inst,
        N               = nobs(est_cs),
        beta            = coef(est_cs)[["fit_lp"]],
        se              = se(est_cs)[["fit_lp"]],
        first_stage     = NA_real_,
        first_stage_F   = NA_real_,
        ols             = NA_real_,
        ols_se          = NA_real_,
        total_band_rows = summary_ct$rows_with_band,
        usable_uprns    = usable_ct$usable_uprns
      )
    }
  }

  ct_res <- rbindlist(out_rows)
  print(ct_res[, .(sample, design, instrument, N,
                   beta = round(beta, 4), se = round(se, 4),
                   F = round(first_stage_F, 1), ols = round(ols, 4))])
  fwrite(ct_res, file.path(PATHS$out, "ctband_iv_R.csv"))
  cat(sprintf("Wrote ctband_iv_R.csv and ctband_sources_R.csv in %.2fs\n",
              (proc.time() - t0)[["elapsed"]]))
}
