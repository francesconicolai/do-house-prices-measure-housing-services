# Adapter report: at_statistik (area records, adapter 1.0 (2026-11-14))

Statistik Austria: Mikrozensus net rent per m2 of main tenancies by province (Tabelle 3, 2005-2025; Tabellenband 2025 Tab. 1.24 by tenure 2015-2025) and median transaction prices per m2 of flats, houses and building plots by province, district and selected municipalities (special evaluation, 2015-2025). Record format: scratch AREA_FORMAT (2026-11-14). Description only, not a result.

## Sources (sha256)

| file | bytes | sha256 |
|---|---|---|
| at_mikrozensus\raw\ergebnisse_im_ueberblick_wohnkosten_Mikrozensus.ods | 41324 | 39aa331a0b4210dac145ac206dc2e5249ae06a0f2c0efd4ac8937df9b8425786 |
| at_mikrozensus\raw\Tabellenband_2025.ods | 385869 | 8ecd06e225d8cb623179d3453223373af7ae26c06ab738a3f6355ad92880f1a3 |
| worldwide_rent_price_20261113\raw\RP233\SpecialEvaluation.ods | 88476 | 158a5fc87300ac9dbbc5cadd895282974d9a5926e612dca424815553f2f45c3b |
| C:\Users\A2110141\Dropbox\Work\Research\Projects\Owning_Is_Not_Renting\std\geo\at_statistik_units.parquet | 13905 | 2bccf60c5def2c16ea6e8981acf45b7b026d447a45bb9ade5f91c135b44ad704 |


Records: 6,191 rows; records sha256 7857cba93e194e4c569b0130a74c3fedccec8f89ed6293cc5be944c18cdfc215.

## Rows by side, source, segment, level

| side | concept | source | segment | area_level | rows | areas | first | last |
|---|---|---|---|---|---|---|---|---|
| price | transaction | land | land_plot | district | 955 | 95 | 2015 | 2025 |
| price | transaction | land | land_plot | national | 11 | 1 | 2015 | 2025 |
| price | transaction | land | land_plot | province | 99 | 9 | 2015 | 2025 |
| price | transaction | land | land_plot_excl_public | national | 11 | 1 | 2015 | 2025 |
| price | transaction | land | land_plot_excl_public | province | 99 | 9 | 2015 | 2025 |
| price | transaction | special_evaluation | flat | district | 1209 | 115 | 2015 | 2025 |
| price | transaction | special_evaluation | flat | municipality | 1005 | 99 | 2015 | 2025 |
| price | transaction | special_evaluation | flat | national | 11 | 1 | 2015 | 2025 |
| price | transaction | special_evaluation | flat | province | 99 | 9 | 2015 | 2025 |
| price | transaction | special_evaluation | house | district | 1103 | 104 | 2015 | 2025 |
| price | transaction | special_evaluation | house | municipality | 940 | 96 | 2015 | 2025 |
| price | transaction | special_evaluation | house | national | 11 | 1 | 2015 | 2025 |
| price | transaction | special_evaluation | house | province | 99 | 9 | 2015 | 2025 |
| rent | tenant_reported | mikrozensus_t3 | all_main_tenancies | national | 21 | 1 | 2005 | 2025 |
| rent | tenant_reported | mikrozensus_t3 | all_main_tenancies | province | 189 | 9 | 2005 | 2025 |
| rent | tenant_reported | mikrozensus_tab1_24 | cooperative | national | 11 | 1 | 2015 | 2025 |
| rent | tenant_reported | mikrozensus_tab1_24 | cooperative | province | 99 | 9 | 2015 | 2025 |
| rent | tenant_reported | mikrozensus_tab1_24 | municipal | national | 11 | 1 | 2015 | 2025 |
| rent | tenant_reported | mikrozensus_tab1_24 | municipal | province | 98 | 9 | 2015 | 2025 |
| rent | tenant_reported | mikrozensus_tab1_24 | other_main_tenancy | national | 11 | 1 | 2015 | 2025 |
| rent | tenant_reported | mikrozensus_tab1_24 | other_main_tenancy | province | 99 | 9 | 2015 | 2025 |


## Area x period cells by level

| level | rent_area_periods | price_area_periods | both_sides_area_periods | both_sides_segment_cells | areas_both | periods_both |
|---|---|---|---|---|---|---|
| district | 0 | 1263 | 0 | 0 | 0 |  |
| municipality | 0 | 1096 | 0 | 0 | 0 |  |
| national | 21 | 11 | 11 | 0 | 1 | 2015-2025 |
| province | 189 | 99 | 99 | 0 | 9 | 2015-2025 |


Rents exist only for the 9 provinces (and Austria); district and municipal prices have no rent counterpart.


Check: Tab. 1.24 total main tenancies against Tabelle 3, 2015-2025, max absolute difference 0.050 EUR per m2 per month (same survey, different releases).


## Tenure split (checked as asked)
Tab. 1.24 of the Tabellenband 2025 gives net rent per m2 by province for municipal (Gemeinde), cooperative (Genossenschaft) and other main tenancies, 2015-2025, with weighted counts. Emitted as segments municipal, cooperative (flag_social True) and other_main_tenancy (flag_social False). other_main_tenancy is the closest to market rents but still includes MRG-regulated old-building tenancies (Richtwert/Kategorie rents); no contract-new split by province is published (Tabelle 4 splits by contract duration nationally, 2025 only, not ingested).


## Dropped rows by reason

| reason | rows |
|---|---|
| Tab1_24 tenure cells not published ((X) or blank) | 1 |
| price cells not published (<10 observations or blank) | 816 |
| district or municipality code not in std/geo units | 0 |
| exact duplicates (SPEC 10.7) | 0 |


## Instruments
- Split halves: not possible (published cells only).
- Other-period lags of the same province: yes (rents 2005-2025, prices 2015-2025); rent lags share survey dwellings (rotating panel) and the series breaks in 2021.
- n_underlying for rents is the weighted number of main tenancies (population estimate), not the sample size; no counts for prices (cells need 10 or more sales).


## Sanity slope (descriptive OLS, not a result)
ln net rent per m2 on ln median price per m2, province x year 2015-2025, unweighted, untrimmed, no instrument; year effects only (9 provinces; no parent level below national).

| rent | price | level | comparison | beta_f_ols | beta_r_ols | product | N | n_areas | n_cells | periods |
|---|---|---|---|---|---|---|---|---|---|---|
| all_main_tenancies | flat | province | period x segment effects only | 0.434 | 1.509 | 0.656 | 99 | 9 | 11 | 2015-2025 |
| all_main_tenancies | house | province | period x segment effects only | 0.374 | 1.999 | 0.748 | 99 | 9 | 11 | 2015-2025 |
| other_main_tenancy | flat | province | period x segment effects only | 0.481 | 1.638 | 0.788 | 99 | 9 | 11 | 2015-2025 |
| other_main_tenancy | house | province | period x segment effects only | 0.403 | 2.107 | 0.848 | 99 | 9 | 11 | 2015-2025 |


## SPEC 11 conformance (rebuild 2026-11-14)

Changes: SPEC 11 fields added. Main rent (11.5) = other main tenancies (Tab. 1.24, 2015-2025 only; x_main True); all main tenancies (Tabelle 3, the earlier main row) x_main False role other; municipal and cooperative rows x_main False role flagged_social (flag_social True). Rent rows carry period_block mz_pre2021 / mz_2021on (11.10; no chaining across the 2021 survey redesign). Prices: flats per m2 x_main True (all levels; only provinces meet rents); house prices x_main False, role mixed_segment, flag_mixed_segment True (no house rents; 11.4 flagged row); land x_main False role other. Pairing within segment (11.4) is impossible in the strict sense: Mikrozensus rents have no dwelling type. Decision: the main pair is other-main-tenancy rents with flat prices, treated as same-segment (x_pair_segment flat, flag_mixed_segment False) because Tabellenband 2025 Tab. 1.3a/1.3b (national, 2025): 1,685.5 thousand main tenancies in buildings with 3+ dwellings against 114.9 thousand in buildings with 1-2 dwellings (94 percent in multi-dwelling buildings); for other main tenancies at least 86 percent (733.6 thousand in 3+ buildings; at most 114.9 thousand in 1-2 dwelling buildings). This is a judgement; the alternative is to treat Austria as having no main pair. Per m2 on both sides (11.7). No halves, no time halves.

### SPEC 11.13-11.15 (rebuild 2026-11-14)
SPEC 11.13 applied: RP233 (SpecialEvaluation and the yearly price files) publishes no type-pooled (all dwellings) price per m2 by province, only flats, houses and building plots (checked sheet by sheet). So the other-main-tenancy rent x flat price pair is a flagged row: rent rows x_row_role dominant_type_pair (new role value, to be added to std/AREA_FORMAT.md), x_main False, x_pair_segment flat, concept_detail with the share Tabellenband 2025 Tab. 1.3a/1.3b (national, 2025): 1,685.5 thousand main tenancies in buildings with 3+ dwellings against 114.9 thousand in buildings with 1-2 dwellings (94 percent in multi-dwelling buildings); for other main tenancies at least 86 percent (733.6 thousand in 3+ buildings; at most 114.9 thousand in 1-2 dwelling buildings). Austria has no main pair: no rent row is x_main; flat prices stay x_main as the price side only.


Rows by x_row_role x side x x_main:

| x_row_role | side | x_main | rows | areas | first | last |
|---|---|---|---|---|---|---|
| dominant_type_pair | rent | False | 110 | 10 | 2015 | 2025 |
| flagged_social | rent | False | 219 | 10 | 2015 | 2025 |
| main | price | True | 2324 | 224 | 2015 | 2025 |
| mixed_segment | price | False | 2153 | 210 | 2015 | 2025 |
| other | price | False | 1175 | 105 | 2015 | 2025 |
| other | rent | False | 210 | 10 | 2005 | 2025 |


x_main cells by level (area x period; both sides = any x_main rent and x_main price row in the same area-period):

| level | rent_area_periods | price_area_periods | both_sides_area_periods | both_sides_segment_cells | areas_both | periods_both |
|---|---|---|---|---|---|---|
| district | 0 | 1209 | 0 | 0 | 0 |  |
| municipality | 0 | 1005 | 0 | 0 | 0 |  |
| national | 0 | 11 | 0 | 0 | 0 |  |
| province | 0 | 99 | 0 | 0 | 0 |  |


Period blocks (11.10): ('price', 'all') 5652, ('rent', 'mz_2021on') 199, ('rent', 'mz_pre2021') 340


Sanity slope on the flagged dominant_type_pair row (other main tenancies vs flat prices, provinces 2015-2025; descriptive OLS; not a main row):

| level | comparison | beta_f_ols | beta_r_ols | product | N | n_areas | n_cells | periods |
|---|---|---|---|---|---|---|---|---|
| province | period x segment effects only | 0.481 | 1.638 | 0.788 | 99 | 9 | 11 | 2015-2025 |


## Existing ledger (results/ledger/at_statistik.csv, top rows by reliability)

| level | comparison | controls | noise_correction | period | beta_f | beta_r | product | N | reliability |
|---|---|---|---|---|---|---|---|---|---|
| 6 region | provinces (9), year effects only | C1 | IV other wave | 2017-2025 | 0.5540640406669235 | 1.1887203693150374 | 0.6586272110457673 | 52 | 4 |
| 6 region | provinces (9), year effects only | C1 | IV other wave | 2017-2025 | 0.4373806549829312 | 1.523940306835283 | 0.6665420095585053 | 81 | 4 |
| 6 region | provinces (9), year effects only | C1 | IV other wave | 2017-2025 | 0.6627746358898451 | 0.7985561920570564 | 0.5292627894281968 | 81 | 4 |
| 6 region | provinces (9), year effects only | C1 | IV other wave | 2017-2025 | 0.3769828236716314 | 2.0185059313789018 | 0.7609420656091546 | 81 | 4 |
| 6 region | provinces (9), year effects only | C1 | none | 2017-2025 | 0.4333792023329734 | 1.5225676248604822 | 0.6598491427600457 | 81 | 3 |
| 6 region | provinces (9), year effects only | C1 | none | 2017-2025 | 0.5595661441871425 | 1.1736309472266602 | 0.6567241438383259 | 52 | 3 |
| 6 region | provinces (9), year effects only | C1 | none | 2017-2025 | 0.3769066484947702 | 2.0134290633984784 | 0.7588748002674848 | 81 | 3 |
| 6 region | provinces (9), year effects only | C1 | none | 2017-2025 | 0.6331917128551272 | 0.7947207040204546 | 0.5032105638201442 | 81 | 3 |


The ledger uses own value two years earlier as instrument (2017-2025) with p1/p99 trims; the OLS above is untrimmed 2015-2025, so they differ in estimator.


## Problems
- Rents are household-reported paid rents of all main tenancies (largely regulated); concept tenant_reported, not market contract rents (SPEC 10.3: separate rows, never the main market-rent row).
- Mikrozensus series break in 2021 (x_series_break).
- Prices are medians without counts; district and municipal prices cannot be matched to rents.
- Only 9 provinces with rents: any province comparison has 9 clusters.
- The yearly RP233 files PricesForFlats/LandAreaCategoriesAndHousePrices 2015-2025 hold model price grids by size and construction period (hedonic-type tables); not ingested.
- value_real null (no std/cpi/AUT.csv).


## Open decisions
- Settled by SPEC 11.13: Austria has no main pair (other main tenancies x flat prices is a flagged dominant_type_pair row).
- Whether to ingest the model price grids (size x construction period) as a hedonic price concept.
