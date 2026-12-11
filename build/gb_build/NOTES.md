# Build steps (code/01_build)

These scripts make the analysis files that the rest of the package reads from `BUILT` (set in `config.py`), and steps
08-09 make the US inputs in `output/derived`, which are fast and run by default. The built
files already exist, so every step refuses to run unless it is called with `--rebuild`. Steps 03 to 05, 12 and 13 also accept
`--verify`, which rebuilds the file in memory and compares it with the copy in `BUILT` without writing there. Run them
in the order below from the project root, for example `py replication/code/01_build/03_pairs.py --rebuild`.

| Step | What it does | Inputs | Outputs (in `BUILT`) |
|---|---|---|---|
| `01_build_base.py` | One row per Zoopla listing record in England and Wales (rent and sale markets). Adds the dwelling's UPRN from the frozen listing linkage, EPC traits from the certificate nearest in time, local authority and LSOA from the postcode, and, for sale listings linked to exactly one deed, the Land Registry price. Annual rent is the weekly asking rent times 52. The linkage gives a UPRN to 74 percent of house and 15 percent of flat rental listing records. About an hour. | `LINK/listings/market_records.parquet`; `LINK/linkage/full_v1/listing_linkage.parquet` and `unique_listing_deed_links.parquet`; `RAW/gb_ubdc_uprn_lookups/derived/{native,legacy}_epc_certificates.parquet`; `RAW/gb_cdrc_household_churn/derived/housing_postcode_geography.parquet` | `base.parquet`, `base_coverage.csv` |
| `01b_epc_tenure.py` | EPC tenure (owner-occupied, rented private or social, unknown) of every certificate with a UPRN, by lodgement date. Supports `--verify`; the rebuild matches the existing file row for row (23,274,749 certificates). | EPC register bulk files `certificates-2012.csv` to `certificates-2026.csv` (`WRCB_EPC_BULK`) | `epc_tenure.parquet` |
| `02_build_sales.py` | Category-A Price Paid sales with a UPRN, 2009 to June 2021, with local authority, LSOA and a buyer type (landlord if the home is advertised for rent or has a privately rented EPC within two years after the sale). | `PPD`; `base.parquet`; `epc_tenure.parquet` (step 01b); postcode geography | `cl_sales.parquet` |
| `03_pairs.py` | Letting-sale pairs: the first record of each rental listing matched to the nearest sale of the same UPRN within 365 (and 730) days, one letting per sale, log rent-to-price ratio trimmed at its 1st and 99th percentiles. 175,282 pairs within 365 days (122,132 houses, 24,455 flats). About a minute. | `base.parquet`, `cl_sales.parquet` | `q1_same_lr.parquet`, `q1_same_lr_730.parquet` |
| `04_extended_instruments.py` | Adds the baseline instruments: the latest category-A sale more than a year before both the letting and the sale (full Land Registry record from 1995) and the first such sale more than a year after both (through the address key, to May 2026), with their years. About two minutes. | `PPD`, the step-03 files | `q1_pairs_365_ext.parquet` (the main sample), `q1_pairs_730_ext.parquet` |
| `05_full_sample.py` | Every rental listing record of a house or flat with a UPRN, 2009 to June 2021, with the nearest sale of the same home at any distance and the nearest other sale at least a year from it (the instrument). Used by the full-sample columns of the main table. About two minutes. | `base.parquet`, `PPD` | `r_full_A.parquet` |
| `06_measurement_stock.py` | The 2019 dwelling stock: the latest 2012-2019 EPC of every UPRN, with tenure and traits; its Land Registry sales and its Zoopla rental listings. Used to reweight to the owner-occupied stock and by the consequences section. | EPC register bulk files `certificates-2012.csv` to `certificates-2019.csv` (folder in `WRCB_EPC_BULK`, default `RAW/gb_epc_bulk`); `PPD`; `base.parquet` | `ms_stock.parquet`, `ms_sales.parquet`, `ms_rents.parquet` |
| `07_check_built.py` | Reads the built files and reports the counts the paper quotes. Writes nothing to `BUILT`. | the files above | `output/results/01_built_counts.csv` |
| `08_ahs_long.py` | American Housing Survey national public-use files 1985-2023 stacked into one unit x wave table (the variables the paper uses, as strings). Identical to the project's `intl/us_ahs/ahs_long.parquet`. | `RAW/us_census_ahs/raw/<year>/` PUF zips | `output/derived/ahs_long.parquet` |
| `09_ahs_pairs.py` | Same-unit pairs of a renter wave and an owner wave of the AHS, with the value instrument from a third owner wave. Identical to `intl/us_ahs/ahs_pairs.parquet` (190,309 pairs, 17,550 units). | `ahs_long.parquet` | `output/derived/ahs_pairs.parquet` |
| `12_rent_text_flags.py` | Seventeen regular-expression flags (furnished, bills included, sharers, students, short let, company let, pets, parking, garden, en suite and others) on the lower-cased text of every rental listing record with a UPRN, with the text length. Port of step 1 of the project script `top_rent_specific_content.py`, which wrote the file. Supports `--verify`. Its five non-standard-let flags define the standard-let sample of Section 6. | `base.parquet`; `LINK/listings/native_chunks/*.parquet` | `rent_text_flags.parquet` |
| `13_gbladder_pairs.py` | Pre-trim 365-day letting-sale pairs (178,860) with the previous and next sale and the previous and next other letting of the same UPRN, and the number of listings of the UPRN. Port of Step 1 of `intl/gb_ladder/gb_ladder.py`, which wrote the file. Supports `--verify`. Read by `03_two_markets/01_home_reverse.py` (Section 6, standard-let two-way estimates). | `base.parquet`, `cl_sales.parquet`, `rent_text_flags.parquet` (step 12), `PPD`; `leases.parquet` and `listing_condition.parquet` (project scripts `build_leases.py` and `build_condition_text.py`, not ported; they only add columns Section 6 does not use) | `gbladder_pairs365_raw.parquet` |

Notes for the package README.

- `epc_tenure.parquet` had no surviving build script. Step 01b rebuilds it from the EPC bulk files, and `--verify`
  shows the rebuild is identical to the file the paper used.
- The EPC register bulk files used by step 06 are on the authors' machine in a user folder outside `RAW`. Copy them to
  `RAW/gb_epc_bulk` or set `WRCB_EPC_BULK`.
- `ms_stock_values.parquet`, which the consequences section and the Aten-Heston comparison read, is built from
  `ms_stock.parquet` by `top_measurement.py` (Section 8), not here.
- Rebuilding is not bit-for-bit. The original SQL breaks ties arbitrarily: equally distant sales of the same home,
  several sales on the same date, and lettings on the same date. A rebuild on 15 November 2026 (`--verify`) changed
  about 0.4 percent of the 365-day pairs and a few dozen instrument prices; see `output/logs/02_same_home_check.md`
  and `output/logs/01_verify_*.csv`. The tie-breaking was left as in the original so that the code is the code that
  made the files the paper uses.
- Rental listings from `market_records.parquet` start effectively in 2013 even though the window is written as 2009 to
  mid-2021.

- Taiwan and Iceland builders (formerly steps 10 and 11) were removed on 2026-11-15: their Section 6 rows now come from the standardized engine's E2 rows (`std/adapters/taiwan.py`, `iceland_hms.py`), the one verified version.
