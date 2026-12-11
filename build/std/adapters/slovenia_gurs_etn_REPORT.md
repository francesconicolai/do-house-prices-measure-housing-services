# Adapter report: slovenia_gurs_etn

Adapter `std/adapters/slovenia_gurs_etn.py`, version 1.0 (2026-11-14), built 2026-11-14 23:16. Config `std/configs/slovenia_gurs_etn.json`.
Records `D:\Housing Analysis\STD_20261114\records\slovenia_gurs_etn.parquet` (sha256 d75e51211945e72debd46299791a44a91ef00d78b2c3b929fa6fcc255e7abb08), 422,492 rows. Validation with
`std/common.py validate_records`: errors none; warnings: rent: n 283,788, median value_nominal 2,400; price: n 138,704, median value_nominal 87,000.
CPI: deflated by std/cpi/SVN.csv (quarterly where available, else annual; 2020 = 100). Bands: {"B1": "set by adapter for 422,492 rows; no admin level supplies a code", "B2": "set by adapter for 422,492 rows; no admin level supplies a code", "B3": "no admin level supplies a code", "B4": "set by adapter for 422,492 rows; no admin level supplies a code", "B5": "set by adapter for 422,492 rows; no admin level supplies a code"}.

Everything below describes the records. The slope is a sanity check, not a result.

## Sources
- D:/Housing Data/si_gurs_etn/raw/etn_rents/ETN_SLO_2013_NP_20261018.zip (2,562,289 bytes, sha256 f5f78c41b8149bcb1bfc1a8605c7bdae87c983f679010c1283735b1886808a2a)
- D:/Housing Data/si_gurs_etn/raw/etn_rents/ETN_SLO_2014_NP_20261018.zip (6,419,561 bytes, sha256 150b128bf9864e1c94fb08bf01d0b17f14f13811fa9ac576a8f2a121824d0e95)
- D:/Housing Data/si_gurs_etn/raw/etn_rents/ETN_SLO_2015_NP_20261018.zip (1,993,657 bytes, sha256 32bf89762c5af24865d8b517127a757cf4548967347514d3e038323329605c75)
- D:/Housing Data/si_gurs_etn/raw/etn_rents/ETN_SLO_2016_NP_20261018.zip (1,864,741 bytes, sha256 125318ca237b1001fcb0b4152c105439afafeb445ee051caf4511732e802783e)
- D:/Housing Data/si_gurs_etn/raw/etn_rents/ETN_SLO_2017_NP_20261018.zip (1,672,228 bytes, sha256 1388a84de36fb0a2854f88e356d486a6f502d12a58d15219202107657f84672d)
- D:/Housing Data/si_gurs_etn/raw/etn_rents/ETN_SLO_2018_NP_20261018.zip (1,099,849 bytes, sha256 858ff68e167fe1d332259ac4efa8b9b496f25a3ed364da73ca6d21bae9664f69)
- D:/Housing Data/si_gurs_etn/raw/etn_rents/ETN_SLO_2019_NP_20261018.zip (1,714,999 bytes, sha256 eeaa1f4e64981239987a7bf304429cc39bced92a782f7954e91d4139d31d6505)
- D:/Housing Data/si_gurs_etn/raw/etn_rents/ETN_SLO_2020_NP_20261018.zip (779,211 bytes, sha256 ebd50b1499d58d29f041bad4b298ddbe77b1e7648a8804aba0ea9eda8f214d47)
- D:/Housing Data/si_gurs_etn/raw/etn_rents/ETN_SLO_2021_NP_20261018.zip (3,668,009 bytes, sha256 ac4bd6d2908649442d415741541e40bb0df33a175dc7251ff54502147a8bc9e4)
- D:/Housing Data/si_gurs_etn/raw/etn_rents/ETN_SLO_2022_NP_20261018.zip (608,642 bytes, sha256 6809d1fb2435e96089a3c8becf3263a403143d1fbb29b6fcfed32c6f49f7b2b7)
- D:/Housing Data/si_gurs_etn/raw/etn_rents/ETN_SLO_2023_NP_20261018.zip (5,596,251 bytes, sha256 c70f5da91dbf67b23d2363938af3608910e29a60bf00cf1880e7f3028502b56d)
- D:/Housing Data/si_gurs_etn/raw/etn_rents/ETN_SLO_2024_NP_20261018.zip (3,201,650 bytes, sha256 d2e9c8f9dfc1d25814570e2b4a8eedb8fecda2b906993059769395dbf77fd8ec)
- D:/Housing Data/si_gurs_etn/raw/etn_rents/ETN_SLO_2025_NP_20261018.zip (3,208,211 bytes, sha256 99766da07c3f87824ec8d8730f96e6443dd721de6f7befdeb8a4268943e5156a)
- D:/Housing Data/si_gurs_etn/raw/etn_rents/ETN_SLO_2026_NP_20261018.zip (3,062,174 bytes, sha256 044a847c9d8ee282da5bf97c11c8b42fe483f0a0c8e4d14a8062214ed3afbf24)
- D:/Housing Data/si_gurs_etn/raw/etn_sales/ETN_SLO_2007_KPP_20261018.zip (720,394 bytes, sha256 b0c36371e4bcb00ab31ec9be32f6c766da418cdc30ea7f0be5974b0b5ef8845c)
- D:/Housing Data/si_gurs_etn/raw/etn_sales/ETN_SLO_2008_KPP_20261018.zip (3,348,718 bytes, sha256 16bbb2c41cd6f3c475d75e43a46845f190f11757e2abcc193f7c7059b86e2c99)
- D:/Housing Data/si_gurs_etn/raw/etn_sales/ETN_SLO_2009_KPP_20261018.zip (1,892,399 bytes, sha256 839a27352cd181c241d5c6e7eddfe3be0aecbbade988ebf4f49e4dac3268a041)
- D:/Housing Data/si_gurs_etn/raw/etn_sales/ETN_SLO_2010_KPP_20261018.zip (2,795,323 bytes, sha256 d4ed009eb4dae1736ee903aa958f71ca04299156c19ade3d57db875e25175854)
- D:/Housing Data/si_gurs_etn/raw/etn_sales/ETN_SLO_2011_KPP_20261018.zip (3,035,131 bytes, sha256 7f002a948b320ad53a4a6274be17088932faaa8ad202cbe63941a9f2dfeb6fe9)
- D:/Housing Data/si_gurs_etn/raw/etn_sales/ETN_SLO_2012_KPP_20261018.zip (3,054,608 bytes, sha256 b5a254f8a74415cbfafb18a2f177042dbe573f9018a3e63922bd2381173ffc90)
- D:/Housing Data/si_gurs_etn/raw/etn_sales/ETN_SLO_2013_KPP_20261018.zip (2,493,984 bytes, sha256 db05ed72ccf484bb1c28bc729e3c6214922ad3f613c006deb9aa6b837f63fcc1)
- D:/Housing Data/si_gurs_etn/raw/etn_sales/ETN_SLO_2014_KPP_20261018.zip (3,150,695 bytes, sha256 0f82fd4950a61a51bc6edcba973bd138027c785ed6b6bbe1f8b5bfa5f2d318fd)
- D:/Housing Data/si_gurs_etn/raw/etn_sales/ETN_SLO_2015_KPP_20261018.zip (2,757,741 bytes, sha256 07cd98b941dbb5de1cf52fecf273c674f8bf6673fba693f000777e1e1c621694)
- D:/Housing Data/si_gurs_etn/raw/etn_sales/ETN_SLO_2016_KPP_20261018.zip (3,157,509 bytes, sha256 185cefdc1e165b3e126553079d654339e7b1c1b7e95653ab23b9be89c7ecc6d8)
- D:/Housing Data/si_gurs_etn/raw/etn_sales/ETN_SLO_2017_KPP_20261018.zip (3,406,290 bytes, sha256 d720bad84c4a24a5f93a3f0d0526d765e17ac6ddc722cd432ae73f3e5fc3b7ab)
- D:/Housing Data/si_gurs_etn/raw/etn_sales/ETN_SLO_2018_KPP_20261018.zip (3,257,505 bytes, sha256 21cd2d7ac36e5a9611f54f845d322d3b9be8cb3ed789db725b6f460d396321ab)
- D:/Housing Data/si_gurs_etn/raw/etn_sales/ETN_SLO_2019_KPP_20261018.zip (3,722,108 bytes, sha256 376e69138dc259c69f1dded7e8d5628701513a54b40364f67711d16eae452ab9)
- D:/Housing Data/si_gurs_etn/raw/etn_sales/ETN_SLO_2020_KPP_20261018.zip (3,376,238 bytes, sha256 0efd00f11e5d3c02f5fec29d7f59a321165627421f7ad8cc40cbe3c8e010bfad)
- D:/Housing Data/si_gurs_etn/raw/etn_sales/ETN_SLO_2021_KPP_20261018.zip (3,770,295 bytes, sha256 325d59fc15958bb2ea03f6a95855f25643aca247fac75ba5458c803a54d9fb84)
- D:/Housing Data/si_gurs_etn/raw/etn_sales/ETN_SLO_2022_KPP_20261018.zip (3,811,575 bytes, sha256 d787d330a48264a054d436f66c1dd66acc625bdc4d945f3a35d4cb7cf8671ed1)
- D:/Housing Data/si_gurs_etn/raw/etn_sales/ETN_SLO_2023_KPP_20261018.zip (3,238,671 bytes, sha256 ec4e2497e314f98340e7f398687fa3a70e635b1cb65452b81a747f43fea6bfb0)
- D:/Housing Data/si_gurs_etn/raw/etn_sales/ETN_SLO_2024_KPP_20261018.zip (2,602,081 bytes, sha256 f9d931642e4454ca0925ee9981ef1009d019e34e9cb72a80edc014de5194c3f0)
- D:/Housing Data/si_gurs_etn/raw/etn_sales/ETN_SLO_2025_KPP_20261018.zip (3,182,184 bytes, sha256 734623782ff6f6298e1e9f89b846c930bb91b17a765e2e75f18d51dedc490dbc)
- D:/Housing Data/si_gurs_etn/raw/etn_sales/ETN_SLO_2026_KPP_20261018.zip (2,407,526 bytes, sha256 60d2290209a895d457e1ad6770ad20e252ff31c1ac42e681b23ab21e8d31c498)
- D:/Housing Data/si_gurs_etn/raw/mass_valuation/extracted/EV_SLO_EVIDENCA_VREDNOTENJA_stavba_20261024.csv (132,020,207 bytes, sha256 bbbf46b711db118ffd16adae8bc233492e3bd2c18a34adc2505c6dd0737be83d)
- D:/Housing Data/si_gurs_etn/raw/mass_valuation/extracted/EV_SLO_EVIDENCA_VREDNOTENJA_del_stavbe_20261024.csv (223,223,549 bytes, sha256 5cc87153179daa233b57bdeb5289490d101b32d2d6ce1675be10bfecd0f1abbd)
- D:/Housing Data/si_gurs_etn/raw/mass_valuation/extracted/EV_SLO_EVIDENCA_VREDNOTENJA_del_stavbe_enota_20261024.csv (140,387,484 bytes, sha256 c9b772064c9f19b85ca453bdd549a1726abd89990a29eb31eb0ccc4bd3e1c6d4)
- D:/Housing Data/si_gurs_etn/raw/mass_valuation/extracted/EV_SLO_EVIDENCA_VREDNOTENJA_oseba_20261024.csv (155,662,201 bytes, sha256 8021f80bb747a16803d305ab474f815fac3a4583342bed1ae69ee1b9d173ce9d)
- D:/Housing Data/si_gurs_etn/raw/mass_valuation/extracted/EV_SLO_EVIDENCA_VREDNOTENJA_imetnik_lastnistva_20261024.csv (722,462,300 bytes, sha256 30eaf88e028eb4625f4ed9887649c77a90c30719259d15ce707e8504352cc2c3)
- D:/Housing Data/si_gurs_etn/raw/mass_valuation/extracted/EV_SLO_EVIDENCA_VREDNOTENJA_pravica_lastnistva_20261024.csv (929,078,959 bytes, sha256 3f641805b626fd9ba14ecd65b04ce7de638109ffb47d98417116a98a66aa3bee)
- D:/Housing Data/si_gurs_etn/raw/rpe_spatial_units/extracted/RPE_SLO_PROSTORSKE_ENOTE_kohezijske_regije_20261018/RPE_SLO_PROSTORSKE_ENOTE_KOHEZIJSKE_REGIJE_poligon.dbf (801 bytes, sha256 e326d46b531807fec82dedeaca9ddd0a3f2b475d0dbc852727737682f399a2fb)
- D:/Housing Data/si_gurs_etn/raw/rpe_spatial_units/extracted/RPE_SLO_PROSTORSKE_ENOTE_kohezijske_regije_20261018/RPE_SLO_PROSTORSKE_ENOTE_KOHEZIJSKE_REGIJE_poligon.shp (1,399,724 bytes, sha256 763605d6aa93444a200ec23eeaa926d50efd5fdbc843c869a5a3840f4777714e)
- D:/Housing Data/si_gurs_etn/raw/rpe_spatial_units/extracted/RPE_SLO_PROSTORSKE_ENOTE_naselja_20261018/RPE_SLO_PROSTORSKE_ENOTE_NASELJA_poligon.dbf (4,399,900 bytes, sha256 faf24b93a0259dc483fa93e2e5d885639236548ac289d56964dba6c398770c5d)
- D:/Housing Data/si_gurs_etn/raw/rpe_spatial_units/extracted/RPE_SLO_PROSTORSKE_ENOTE_naselja_20261018/RPE_SLO_PROSTORSKE_ENOTE_NASELJA_poligon.shp (26,660,848 bytes, sha256 4370d28a7f1f82bddd834c1bdcc8200ea8edaf6b1b5d946b8363284fa2799b99)
- D:/Housing Data/si_gurs_etn/raw/rpe_spatial_units/extracted/RPE_SLO_PROSTORSKE_ENOTE_obcine_20261018/RPE_SLO_PROSTORSKE_ENOTE_OBCINE_poligon.dbf (91,841 bytes, sha256 3841fc14f4eabfbb6e8731f7b147e0dfb2d518fdaa399e7c8d8426e2e7511c5d)
- D:/Housing Data/si_gurs_etn/raw/rpe_spatial_units/extracted/RPE_SLO_PROSTORSKE_ENOTE_obcine_20261018/RPE_SLO_PROSTORSKE_ENOTE_OBCINE_poligon.shp (8,062,028 bytes, sha256 00237001715da650c41206531fd00d474cae2988fa9bd83caf85562b28642477)
- D:/Housing Data/si_gurs_etn/raw/rpe_spatial_units/extracted/RPE_SLO_PROSTORSKE_ENOTE_statisticne_regije_20261018/RPE_SLO_PROSTORSKE_ENOTE_STATISTICNE_REGIJE_poligon.dbf (4,001 bytes, sha256 b383dc277933f69b29124b76554062cafdd6f25c55cef1c72913693a9103b7af)
- D:/Housing Data/si_gurs_etn/raw/rpe_spatial_units/extracted/RPE_SLO_PROSTORSKE_ENOTE_statisticne_regije_20261018/RPE_SLO_PROSTORSKE_ENOTE_STATISTICNE_REGIJE_poligon.shp (2,485,660 bytes, sha256 2c06c9897e4cb29ffaa62375278fa8673e17c24df0e7e744c6f55953e6d1e187)

ETN zips hashed (the CSVs read are their extracted members, extract 2026-10-18)

Licence: CC BY 4.0, GURS (Surveying and Mapping Authority of the Republic of Slovenia), ETN/KN/RN/RPE extract 2026-10-18,
EV 2026-10-24. KN/EV ownership tables hold personal data: only a public-owner and a legal-person boolean are derived and
nothing identifying is written. Microdata are not redistributed.

## Rows by side, concept and type
| side | concept | type | n | objects | median_value |
|---|---|---|---|---|---|
| price | transaction | flat | 104,352 | 83,192 | 82,500 |
| price | transaction | house | 34,352 | 31,204 | 110,000 |
| rent | contract_new | flat | 246,698 | 90,828 | 2,520 |
| rent | contract_new | house | 35,061 | 14,014 | 1,800 |
| rent | contract_new | other | 2,029 | 580 | 1,680 |

## Rows by year (contract date)
| yr | price | rent |
|---|---|---|
| 2007 | 2,621 | 2,240 |
| 2008 | 3,819 | 1,802 |
| 2009 | 4,963 | 2,260 |
| 2010 | 7,562 | 4,687 |
| 2011 | 7,473 | 3,856 |
| 2012 | 7,082 | 8,288 |
| 2013 | 5,994 | 19,335 |
| 2014 | 6,552 | 12,625 |
| 2015 | 7,279 | 10,082 |
| 2016 | 8,652 | 9,827 |
| 2017 | 9,329 | 10,151 |
| 2018 | 8,852 | 16,317 |
| 2019 | 9,026 | 20,553 |
| 2020 | 7,531 | 25,179 |
| 2021 | 8,938 | 25,866 |
| 2022 | 8,166 | 28,969 |
| 2023 | 7,129 | 28,564 |
| 2024 | 5,765 | 27,276 |
| 2025 | 7,512 | 24,574 |
| 2026 | 4,459 | 1,337 |

## Flags
| side | n | nonstandard_let | regulated | social | renewal | no_object_id | new_build |
|---|---|---|---|---|---|---|---|
| price | 138,704 | 0 | 0 | 0 | 0 | 0 | 4,316 |
| rent | 283,788 | 72,627 | 25,074 | 24,687 | 0 | 0 |  |

flag_nonstandard_let = letting type 2 (related parties) or 4 (other paid letting), TRZNOST 3, room let (space type 16)
or part of the dwelling let. flag_regulated = type 3 (denationalised) or 5 (rent set by law); flag_social = type 5.
flag_renewal: not observed (null).

## Dropped rows by reason (raw files -> records)
| side | reason | dropped | remaining |
|---|---|---|---|
| price | raw: deals in POSLI / building-part lines in DELISTAVB / lines of houses or flats |  | 622875 / 613760 / 341205 |
| price | deal with more than one building part (price not allocable) | 148,392 | 192,813 |
| price | not an open-market sale (auction, forced, related parties, leasing, building right, expropriation) | 11,691 | 181,122 |
| price | annex, not the basic contract | 0 | 181,122 |
| price | TRZNOST 3 'other deal' | 9,325 | 171,797 |
| price | share sold not 1/1 | 9,693 | 162,104 |
| price | missing key, date outside 2007-2026, no price or area, building not completed | 12,699 | 149,405 |
| price | floor area outside 15-400 m2 (flats) / 30-1000 m2 (houses) | 1,941 | 147,464 |
| price | exact duplicate (dwelling, date, price) | 8,760 | 138,704 |
| rent | raw: contracts in POSLI / rented-space lines in DELISTAVB / lines of houses, flats or rooms |  | 499042 / 549756 / 387084 |
| rent | contract with more than one rented space (rent not allocable) | 12,545 | 374,539 |
| rent | annex, not the basic contract | 14,848 | 359,691 |
| rent | missing key, rent <= 0, contract date outside 2007-2026 | 18,588 | 341,103 |
| rent | exact duplicate (dwelling, date, rent, letting type, space type); content-based choice | 57,315 | 283,788 |

## Same-object pairs and instruments (main samples: standard lets, contract_new rents, transaction prices)
Rent records with a same-object sale within 365 days: 7,358. Objects with at least one main-sample
sale and one main-sample letting (any distance): 17,650. Pairs below keep one letting per sale
(nearest). price_instrument = another sale more than 365 days from both pair dates (prev_sale: before both).
rent_instr_distinct_180d = another main-sample letting of the object at least 180 days from the pair letting that
does not repeat the previous registered rent exactly (SPEC 10.11, x_same_rent_as_prev); 365d and 400d are the
robustness gaps; rent_instr_any_400d (any other letting >= 400 days, repeats allowed) is the old Taiwan ledger rule.
Main samples exclude renewals (flag_renewal True; SPEC 10.12). both_instruments uses the 180-day distinct rule.

| type | pairs_one_per_sale | objects | price_instrument | prev_sale | rent_instr_distinct_180d | rent_instr_distinct_365d | rent_instr_distinct_400d | rent_instr_any_400d | both_instruments | median_gap_days |
|---|---|---|---|---|---|---|---|---|---|---|
| flat | 5,705 | 5,569 | 1,917 | 1,463 | 2,907 | 2,733 | 2,604 | 3,594 | 1,005 | 126 |
| house | 242 | 240 | 40 | 21 | 85 | 82 | 76 | 104 | 16 | 159 |
|  | 5,947 | 5,807 | 1,957 | 1,484 | 2,992 | 2,815 | 2,680 | 3,698 | 1,021 | 127 |

## Descriptive within-cell OLS slope (sanity check, not a result)
ln(annual rent) on ln(price), one pair per sale, no controls, cell x sale year x type effects, singletons dropped,
1st/99th percentile trim of ln rent and ln price within sale year x type in the pair sample, SE clustered on the record
cluster field (municipality).

| cell | sample | N | cells | clusters | ols_slope | cluster_se |
|---|---|---|---|---|---|---|
| geo_grid1k x sale year | pooled | 4,099 | 1,148 | 89 | 0.546 | 0.044 |
| geo_grid1k x sale year | flat | 4,097 | 1,147 | 89 | 0.547 | 0.043 |
| geo_grid1k x sale year | house | 2 |  |  |  |  |
| geo_cadastral_municipality_KO x sale year | pooled | 4,652 | 956 | 94 | 0.547 | 0.037 |
| geo_cadastral_municipality_KO x sale year | flat | 4,646 | 953 | 94 | 0.549 | 0.037 |
| geo_cadastral_municipality_KO x sale year | house | 6 |  |  |  |  |
| geo_municipality x sale year | pooled | 5,150 | 616 | 96 | 0.588 | 0.045 |
| geo_municipality x sale year | flat | 5,102 | 597 | 96 | 0.589 | 0.044 |
| geo_municipality x sale year | house | 48 | 19 | 9 | 0.458 | 0.165 |

## Comparison with the existing ledger
Existing V2 ledger (results/ledger/slovenia_gurs_etn.csv, intl/nordic_si_ladder/ladder_v2.py), flats, same property,
C0 OLS all pairs: 1 km grid x sale year 0.552 (N 4,325); KO x sale year 0.554 (N 4,890); municipality x sale year 0.593
(N 5,415). Forward IV other sale, KO x sale year: C0 0.539, C1 0.264, C2 0.109 (N 1,274). Both-way C2 KO: 0.213 / 0.085
(N 503, other letting with a different rent). The descriptive C0 slopes above are close to the C0 OLS rows (0.547,
0.549, 0.589 on N 4,097, 4,646, 5,102 with rents from 2013-07; 0.547, 0.548, 0.585 on N 4,298, 4,869, 5,385 with all
rent dates, as in the ledger).

Expected differences from the ledger:
- Same raw extract (2026-10-18) and the same sale rules, so the sale universe is identical before trims (138,704 clean
  sales before the trim, as in intl/slovenia/README.md).
- Lettings: the ledger kept open-market (type 1) whole-dwelling lettings only and dropped the rest; here every letting of
  a dwelling or room is kept and the non-market and partial ones are flagged, so the standard-let pool should be close
  (187,935 standard lettings here before trims; the README reports 187,571 after duplicates, before its per-m2 trim).
  The small difference comes from the duplicate rule (here partitioned also by letting and space type).
- Trims: the ledger trimmed ln price and ln rent within year x type on the clean universes; this check trims within the
  pair sample. SPEC 3.7 applies within period x type; the engine decides.
- Rent instrument (SPEC 10.11): other lettings that repeat the previous registered rent of the dwelling exactly
  (x_same_rent_as_prev; 40 percent of standard lettings) are not instruments; the ledger required a different rent from
  the pair rent. Counts are close but not identical.
- Main rent rows start 2013-07 (SPEC 10.14; x_before_complete_reporting flags earlier lettings, which the ledger kept),
  so the pair counts here are below the ledger's.

## Problems found
- 40 percent of standard lettings (75,957 of 187,935) carry exactly the previous letting's monthly rent for the same
  dwelling: likely re-registrations of one tenancy (tax-return channel from 2018). They inflate rent persistence and make
  the SPEC 3.4 rent instrument close to a duplicate of the pair rent.
- 2026 lettings are mostly missing (1,337); 2025 may still be short. Lettings with contract dates 2007-2012 are
  long-running leases first reported in the 2013+ files (back-reported, not new lettings at that date).
- 57,315 duplicate letting records (same dwelling, date, rent and type) were dropped.
- Public landlords coded as open market cannot be identified from ETN; x_public_owner_2026 (current owner is a
  municipality, housing fund or the state) is set on 1,598 standard lettings and 14,184 law-set lettings.
- Houses: only 255 same-dwelling pairs; storey position not reported after 2019; rooms mostly missing.
- Multi-part sale deals (148,392 lines, mostly dwelling plus parking or garage) are dropped because the price is not
  allocable; an extended dwelling-plus-parking variant is not built.
- value_real is null for the 5,796 records dated 2026 (std/cpi/SVN.csv ends in 2025); 0.6 percent of buildings lie in a
  KO that std/geo assigns to a different municipality (bands here use the building's municipality).

## Decisions for the user to confirm
Settled by the coordinator (SPEC 10.11, 10.13, 10.14, 10.16) and implemented: distinct-tenancy rent instrument
(x_same_rent_as_prev); main rent rows from 2013-07 with earlier lettings flagged (x_before_complete_reporting);
x_public_owner_2026 only for a robustness row, never as flag_social; room lets and part-dwelling lets non-standard;
multi-part deals and multi-space contracts dropped and counted in the meta file. Still open:
1. An extended dwelling-plus-parking sale variant (not built).
2. Bands follow std/geo/slovenia_gurs_etn_levels.csv (B1 municipality, B2 statistical region, B4 cohesion region, B5
   national, no B3), set from the building's municipality.
