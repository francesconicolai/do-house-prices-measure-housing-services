# Adapter report: hist_paris_amsterdam

Adapter version 1.0 (2026-11-14); built 2026-11-14 22:57. Script `std/adapters/hist_paris_amsterdam.py`. Records `D:/Housing Analysis/STD_20261114/records/hist_paris_amsterdam.parquet` (100,906 rows) and `hist_paris_amsterdam_meta.json`.

## Sources and hashes

- `D:/Housing Data/worldwide_rent_price_20261113/raw/RP258/extracted/ForReplication/data/DataParisAnalysis.csv` sha256 `670c1e45bbe098ffdf02e90571205c49e3278a465e9a80eb52a792390fae3b5f`
- `D:/Housing Data/worldwide_rent_price_20261113/raw/RP258/extracted/ForReplication/data/DataAmsterdamInput.csv` sha256 `7e32f16b8ca9725a69d04103c5b3bbd1e1af39bbd9104505e0e3163dbb400f1e`
- `D:/Housing Data/worldwide_rent_price_20261113/raw/RP258/extracted/ForReplication/data/geocoded.addresses.amsterdam.csv` sha256 `28406de037167d30f07f1d72d64f9ffa048c23f71f0c533a777abe5fcd338273`

Package licence: none stated (registry needs_user: written reuse terms from the authors before publication). Not used: ParisTax18101860/18551926 (cadastral rental values), DataParisSecondary (newspaper offers, no property id), DataAmsRepeatSales (prices only), Korevaar (2023) rawyields (no property id).

## Rows

| city | side | concept | rows | objects | first year | last year |
|---|---|---|---:|---:|---:|---:|
| Amsterdam | price | appraisal | 16,029 | 10,312 | 1900 | 1978 |
| Amsterdam | price | transaction | 12,370 | 10,446 | 1900 | 1979 |
| Amsterdam | rent | assessed_income | 2,927 | 2,620 | 1903 | 1979 |
| Amsterdam | rent | contract_stock | 21,712 | 15,789 | 1900 | 1979 |
| Paris | price | transaction | 38,180 | 17,099 | 1800 | 1943 |
| Paris | rent | contract_new | 4,544 | 2,313 | 1803 | 1897 |
| Paris | rent | landlord_reported | 5,144 | 2,008 | 1807 | 1942 |

Rows by decade:

| decade | Paris price | Paris rent | Amsterdam price | Amsterdam rent |
|---|---:|---:|---:|---:|
| 1800 | 320 | 190 | 0 | 0 |
| 1810 | 2,369 | 1,020 | 0 | 0 |
| 1820 | 2,727 | 1,015 | 0 | 0 |
| 1830 | 2,588 | 953 | 0 | 0 |
| 1840 | 3,191 | 1,107 | 0 | 0 |
| 1850 | 3,570 | 1,572 | 0 | 0 |
| 1860 | 2,987 | 1,131 | 0 | 0 |
| 1870 | 2,652 | 686 | 0 | 0 |
| 1880 | 3,296 | 619 | 0 | 0 |
| 1890 | 3,055 | 574 | 0 | 0 |
| 1900 | 2,364 | 446 | 391 | 315 |
| 1910 | 1,777 | 342 | 2,456 | 2,101 |
| 1920 | 4,537 | 19 | 9,135 | 7,809 |
| 1930 | 2,362 | 11 | 4,976 | 3,567 |
| 1940 | 385 | 3 | 3,208 | 2,826 |
| 1950 | 0 | 0 | 3,613 | 3,518 |
| 1960 | 0 | 0 | 2,737 | 2,702 |
| 1970 | 0 | 0 | 1,883 | 1,801 |

Dates with an imputed day or month: 3.4%.

## Dropped rows by reason

- Paris: empty rows in DataParisAnalysis.csv: 528
- Paris: act year outside 1800-1943: 167
- Paris: non-market or other acts (succession, partage, donation, insuffisance, ...): 58,892
- Paris: price or rent missing or non-positive: 165
- Amsterdam: records for places outside Amsterdam: 1,199
- Amsterdam: double entries: 139
- Amsterdam: year outside 1900-1979: 66
- Amsterdam records without a rent (RentAll missing or 0): no rent record: 7,491
- Amsterdam records withdrawn at auction (Opgehouden, not appraisal) or price missing: no price record: 3,731
- date unparsed: 0

## Geography and bands

- `geo_street`: 100.0% filled, 2,178 units
- `geo_neighbourhood`: 91.8% filled, 122 units
- `geo_paris_arrondissement`: 47.2% filled, 18 units
- `geo_city`: 100.0% filled, 2 units

Bands: {'B1': 'from units of neighbourhood; band level neighbourhood', 'B2': 'from units of neighbourhood; band level paris_arrondissement', 'B3': 'from units of neighbourhood; band level city', 'B4': 'null: no admin level assigned to B4', 'B5': 'null: no admin level assigned to B5'}. value_real: ['no CPI file std\\cpi\\FRA.csv; value_real left null', 'no CPI file std\\cpi\\NLD.csv; value_real left null'].

## Same-object pairs and instruments (counted here; the engine forms its own)

Pairs: each executed sale with the nearest contract or declared rent record of the same property within 365 days (Amsterdam: usually the same catalogue record, gap 0).

| city | pairs | properties | with price instrument (other sale > 365 days from both) | with rent instrument (other rent >= 180 days) | both |
|---|---:|---:|---:|---:|---:|
| Amsterdam | 10,425 | 9,197 | 2,551 | 3,749 | 2,314 |
| Paris | 1,442 | 1,039 | 1,279 | 1,243 | 1,127 |

Amsterdam appraisals (concept appraisal, 16k records) and estimated rental values (assessed_income) are carried but excluded from the counts above; the old ladder used appraisals only as a labelled robustness pool.

## Descriptive OLS slope within cells (sanity check, not a result)

ln rent on ln price of the pair, C0 (Paris rows add the rent-record type, bail or revenu), 1/99 trims of ln rent and ln price within decade, no instrument unless stated. Street x year is the finest cell the period field allows.

| city | cell | estimator | slope | N | cells |
|---|---|---|---:|---:|---:|
| Amsterdam | street x year | OLS | 0.531 | 6,698 | 2,090 |
| Amsterdam | street x decade | OLS | 0.492 | 9,105 | 1,769 |
| Amsterdam | quartier/buurt x decade | OLS | 0.523 | 9,501 | 334 |
| Amsterdam | street x decade | IV other sale (+ instrument-year effects) | 0.675 | 1,823 | 561 |
| Amsterdam | quartier/buurt x decade | IV other sale (+ instrument-year effects) | 0.622 | 2,334 | 257 |
| Paris | street x year | OLS | 0.616 | 551 | 236 |
| Paris | street x decade | OLS | 0.619 | 1,102 | 279 |
| Paris | quartier/buurt x decade | OLS | 0.639 | 1,250 | 206 |
| Paris | street x decade | IV other sale (+ instrument-year effects) | 1.036 | 966 | 245 |
| Paris | quartier/buurt x decade | IV other sale (+ instrument-year effects) | 0.938 | 1,112 | 194 |

## Comparison with the ledger and expected differences

- Ledger (results/ledger/hist_paris_amsterdam.csv, intl/historical/hist_ladder_v2.py): Paris properties within quartier x decade plus sale-year effects, C0, IV other sale 0.92-0.95 (N 570-1,740; both-way product 0.93, N 1,439); Amsterdam properties within street x decade, C1-C2, IV other executed sale 0.70-0.76 (N 569-585), and 0.83-0.85 with appraisals in the instrument pool (N 5,445).
- Expected differences: the ledger pairs Paris sales with rents within 3 years (1,096 days) and the SPEC window is 365 days, so Paris pairs fall; the ledger adds sale-year effects inside decade cells and C1/C2 for Amsterdam; the sanity rows here use C0 and no year effects. Paris rent records mix bail and revenu (the ledger controls for the type, as here).

## Decisions for the user

1. Period = calendar year for the whole dataset (dates are mostly exact, but quarter x street cells are nearly all singletons); the ledger used decades. The engine may want decade cells for this dataset.
2. Pair window: SPEC 365 days against the ledger's 3 years for Paris (registered leases and declared incomes are sparse). 730 days is the SPEC robustness window.
3. Concepts: Paris bail -> contract_new, revenu -> landlord_reported; Amsterdam lease (Huur) -> contract_stock, estimated rental value (HW) -> assessed_income; Amsterdam appraisals -> appraisal. rent_concepts_main is contract_new + contract_stock + landlord_reported (the ledger pooled bail and revenu); please confirm.
4. type = other for all records (whole buildings); trait_type_group carries the Amsterdam catalogue type (w, r, other, NA).
5. value_real is null: no std/cpi/FRA.csv or NLD.csv. Nominal values are old francs (FRF, pre-1960) and guilders (NLG); a 2020-price series needs the package CPI (TimeSeriesParisAnalysis.csv, TimeSeriesAmsAnalysis.csv) chained to JST R6 (RP206, to 2020) and a currency conversion. Within-year comparisons do not need it.
6. Licence of the EKLT package is not stated (registry needs_user: author confirmation before publication).
