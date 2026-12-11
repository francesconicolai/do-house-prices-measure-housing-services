# Adapter report: italy_shiw (14 November 2026, adapter v1.0)

Adapter `std/adapters/italy_shiw.py` (version 1.0), config `std/configs/italy_shiw.json`.
Records `D:/Housing Analysis/STD_20261114/records/italy_shiw.parquet` (237,516 rows, sha256 c541b5d7...4a59), meta `italy_shiw_meta.json` (bytes and SHA-256 of the four source files, row counts by role x side x wave, drops, band info).
Validated with `std/common.py` `validate_records`: no errors. `load_config` accepts the config.
Sanity statistics: `py std/adapters/italy_shiw.py --sanity`.

## Sources
- SHIW historical database v12.2 (Banca d'Italia, published 27 Oct 2025), Stata files in `D:/Housing Data/it_shiw/raw/extracted/storico_stata/STATA/`, read in memory:
  - `comp.dta` (head's region IREG, size class ACOM5, AREA3; head = lowest NORD);
  - `peso.dta` (PESO, the historical-database sampling weight);
  - `immp.dta` (owned property: AFFIMP, AFFEFF, VALABIT, ANPOS, QPRO, USOIMM, traits);
  - `imma.dta` (rented dwelling: AFFPAG, VALABIT, ANABIT, PROPRIET, PROPRIEN, PROPRIEN2, TIPOUSO, TIPOAFF*, traits).
  - SHA-256 of each file is in the meta file.
- Codes checked against `raw/docs/Shiw_Historical_Database2022_12.2.xlsx` (Variables sheet).
- Waves used: 1989, 1991, 1993, 1995, 1998, 2000-2016 biennial, 2020, 2022 (16 waves; no 2018 wave exists). The 1977-1987 waves are on disk but excluded: unused by the ledger, and ANPOS is missing in 1977-1986, so no same-dwelling rule there. 1987 has ANPOS and could be added later; it was left out for comparability with the ledger.
- Currency: the historical database stores every amount in euro; lire waves were converted by the Bank at 1,936.27 lire per euro (the modal 1989 value EUR 51,645.69 = 100 million lire). Rents are stored as annual amounts (AFFIMP, AFFPAG, AFFEFF are annual).

## Harmonisation
- Object: `survey_dwelling`, `object_id` = NQUEST|role|year key.
  - Owners and landlords: NQUEST plus the year of acquisition ANPOS. Tenants: NQUEST plus the year of moving in ANABIT. This is the shiw_ladder.py rule.
  - Where the key is missing (owners 1989-1995 partly, tenants 1989-1993 partly) or where a household reports two let dwellings with the same ANPOS in a wave, the object is wave-specific (`object_persistent` false). Shares persistent: owners 0.995, tenants 0.982, landlords 0.577.
  - Owner and tenant objects never coincide, so a dwelling that changes tenure is not linked.
- Roles and concepts (separate rows, SPEC 10.3), each with rent and value of the same dwelling and wave:
  - `owner_occupier`: IMMP RESID=1, TIPOIMM=1. Rent `owner_hypothetical` = AFFIMP (owner's estimate of the annual rent of the home). Price `self_report` = VALABIT.
  - `tenant`: IMMA RESID=1, TIPOUSO=1 (rent paid). Rent `tenant_reported` = AFFPAG (annual rent paid). Price `self_report` = tenant's guess of the dwelling value (IMMA VALABIT).
  - `landlord`: IMMP RESID=0, TIPOIMM=1, USOIMM=4 (let all year to a person or household), AFFEFF>0, QPRO=100. Rent `landlord_reported` = AFFEFF (annual rent received). Price `self_report` = VALABIT.
  - `concept_detail` names the variable for each row.
- Tenant flags and cuts:
  - `landlord_type` from PROPRIET (1989-2022), PROPRIEN (1993-2016), PROPRIEN2 (2020-2022): private_individual 36,561 rows, public 11,462, private_firm 1,478, pension_fund 666, relatives 150, other 337, other_unknown 2,152 (PROPRIET=2 without detail, mostly 1989-1991).
  - `flag_social` (12,706 tenant rows): public or pension-fund landlord, or social/government contract (TIPOAFF 5-6, TIPOAFFN 5-6, TIPOAFF2 4).
  - `flag_regulated` (13,234): equo canone (TIPOAFF 1, 1993-2010).
  - `flag_nonstandard_let` (7,881): non-resident/office or informal/friendship contracts, or relatives as landlord.
  - `contract_type` keeps the raw TIPOAFF/TIPOAFFN/TIPOAFF2 code.
- Traits: `floor_area_m2` = SUPAB (10-1,500 m2); `built_year` = ANCOSTR (1000 to survey year) and `built_bin` (the ladder's bins); `two_plus_bathrooms` (BAGNI); `rating` (CATABIT to 2008 as aN, CATABITN from 2010 as nN; distinct codings); `loc_ubic` (UBIC 1989-1991, UBIC1 from 1993) and `loc_ubic2` (UBIC2; absent 2008 and 2010). No rooms, bedrooms or house/flat type; `type` is null.
- Geography: `geo_region_x_size` (region x ACOM5, 89 occupied cells, finest cell and default `cluster`), `geo_municipality_size_class` (acom5_1..5), `geo_region` (IREG 1-20), `geo_macro_area` (AREA3), `geo_national` (IT). `attach_bands` fills band_B4 from region and band_B5 (IT) for every row; B1-B3 are null. No PSU or stratum in the public file (`psu`, `stratum` null).
- Time: `period` = `wave` = survey year; `date` = 1 January of the survey year.
- `weight` = PESO (no missing or zero values).
- `value_real` null: no `std/cpi/ITA.csv` (SPEC 10.6).
- Heaping flags: `x_value_heaped` = value a multiple of EUR 10,000 (2002+) or of 10 million lire (before 2002, converted back to lire); `x_rent_heaped` = monthly rent a multiple of EUR 100 (2002+) or 100,000 lire. Shares: values 0.954 (pre-2002), 0.934 (2002+); rents 0.72 and 0.71. `x_value_bracket` is false everywhere (no bracket follow-ups).
- Records keep the shiw_ladder.py gross-error floors: value at least EUR 5,000, annual rent at least EUR 120. Each side is kept or dropped separately, so a dwelling-wave can have one side only.

## Rows by role, side and wave (records)
| Wave | owner rent | owner value | tenant rent | tenant value | landlord rent | landlord value |
|---|---|---|---|---|---|---|
| 1989 | 4,402 | 4,000 | 2,558 | 1,851 | 180 | 166 |
| 1991 | 4,867 | 4,968 | 2,308 | 2,150 | 249 | 241 |
| 1993 | 4,879 | 4,940 | 2,171 | 2,066 | 398 | 400 |
| 1995 | 5,124 | 5,138 | 1,991 | 1,897 | 420 | 416 |
| 1998 | 4,728 | 4,831 | 1,587 | 1,573 | 241 | 244 |
| 2000 | 5,555 | 5,553 | 1,681 | 1,682 | 316 | 315 |
| 2002 | 5,592 | 5,589 | 1,664 | 1,662 | 239 | 239 |
| 2004 | 5,618 | 5,618 | 1,679 | 1,679 | 238 | 239 |
| 2006 | 5,460 | 5,460 | 1,614 | 1,616 | 227 | 230 |
| 2008 | 5,678 | 5,672 | 1,617 | 1,620 | 269 | 269 |
| 2010 | 5,636 | 5,633 | 1,601 | 1,601 | 300 | 300 |
| 2012 | 5,831 | 5,818 | 1,580 | 1,572 | 318 | 315 |
| 2014 | 5,875 | 5,875 | 1,534 | 1,534 | 245 | 245 |
| 2016 | 5,337 | 5,336 | 1,343 | 1,343 | 161 | 161 |
| 2020 | 5,038 | 5,038 | 782 | 784 | 511 | 511 |
| 2022 | 7,654 | 7,654 | 1,353 | 1,352 | 734 | 737 |
| Total | 87,274 | 87,123 | 27,063 | 25,982 | 5,046 | 5,028 |

Totals: rent 119,383, price 118,133.

## Dropped rows
- `immp.dta`: 2,336 exact duplicate rows (all waves and property types; SPEC 10.7). `imma.dta`: none.
- Tenants: 11,117 usufruct or free-use dwellings (TIPOUSO=2, no rent).
- Landlord dwellings: 1,118 let part of the year or to a firm (USOIMM 5-7); 403 with AFFEFF missing or zero; 932 owned less than 100 percent (QPRO<100).
- Value side: 2,931 missing or non-positive; 58 below EUR 5,000. Rent side: 1,622 missing or non-positive; 117 below EUR 120 a year.
- No household lacks region or size class.

## Same-dwelling pairs and instruments
- Pairs: rent and value of the same object, same wave, same role (one respondent answers both, so `pair_window_days` = 0).
  - Before trims: owners 86,274, tenants 25,846, landlords 4,998.
  - After the 1/99 trims (within wave x role): owners 84,122, tenants 25,059, landlords 4,827.
- Pairs whose object has another wave (before trims):
  - with another-wave value: owners 32,334, tenants 8,622, landlords 675;
  - with another-wave rent: owners 32,305, tenants 8,699, landlords 674.
- Owners with the adjacent previous-wave pair (the ledger's IV sample): 16,044. The value is identical to the previous wave's in 19.3 percent of them.

## Descriptive sanity slope (not a result)
Method: OLS of ln annual rent on ln value within region x size class x wave, C0. Trims: 1/99 percentiles of ln rent and ln value separately within wave x role. Singleton cells dropped. SEs clustered by object; SEs by region x size cell (89) shown too.

| Sample | slope, unweighted | slope, PESO-weighted | SE object (weighted) | SE cell (weighted) | N pairs |
|---|---|---|---|---|---|
| Owners (owner_hypothetical) | 0.514 | 0.511 | 0.004 | 0.008 | 84,116 |
| Tenants, standard lets (no social, regulated or non-standard flag) | 0.437 | 0.421 | 0.012 | 0.014 | 9,835 |
| Tenants of private individuals, all contracts | 0.402 | 0.388 | 0.008 | 0.012 | 17,352 |
| Tenants, social (separate row) | 0.380 | 0.413 | 0.026 | 0.050 | 5,794 |
| Landlords (landlord_reported) | 0.472 | 0.449 | 0.027 | 0.028 | 4,590 |

- Within region x wave, unweighted: owners 0.554 (N 84,122), private-individual tenants 0.416, landlords 0.483.
- Other-wave IV sanity, owners: ln value instrumented by the previous adjacent wave's ln value of the same object, region x size x wave effects, unweighted. IV 0.583 against OLS 0.505 on the same 16,044 pairs.

**Comparison with `results/ledger/italy_shiw.csv`.**
- Owners match exactly. Ledger C0 WLS within region x size x year, pct trim: 0.5107, N 84,116. Here: 0.5107 weighted, N 84,116. The ledger's region x year row is 0.561 weighted; the unweighted 0.554 here is consistent with it.
- Owner IV: ledger both-way IV row 0.586 (weighted, N 16,044). Here: 0.583 unweighted on the same N.
- Tenants of private individuals: ledger 0.371 (N 17,302). Here: 0.388 weighted (N 17,352). The trims differ: the ledger trims within the private-tenant sample, while here trims run within wave x all tenants.
- Landlords: ledger 0.433 (N 4,934). Here: 0.449 (N 4,590). The records drop 2,336 exact duplicate IMMP rows (the ledger kept them), and the trim samples differ.

## Problems
1. No geography below region; the size class is not a place. E1 within B1 is impossible. The finest cell, region x size class, has 89 cells. That is below the SPEC 10.2 floor of 100, so object- or household-level SEs are needed alongside cell-clustered ones. The ledger clustered by household.
2. The same respondent reports rent and value in every wave, so other-wave instruments remove transitory reporting noise but not a persistent household bias. Owner values are identical across adjacent waves in 19 percent of IV pairs.
3. Heavy heaping: 93-95 percent of values are on EUR 10,000 or 10 million lire multiples, and about 71 percent of monthly rents are on EUR 100 or 100,000 lire multiples.
4. Landlord objects: 42 percent are wave-specific, because households often let two dwellings acquired in the same year and nothing else in the public file tells them apart.
5. The 2,336 exact IMMP duplicates may be genuinely identical properties (two identical plots or garages) rather than duplicate records. SPEC 10.7 drops them; 932 landlord rows with partial ownership are also dropped.
6. Tenant value guesses (IMMA VALABIT) are a weaker price concept than owners' values. They are kept as `self_report` with `respondent_role` = tenant.

## Decisions for the user or coordinator
- Open: the SPEC 10.3 main rent concept for surveys. The config takes `owner_hypothetical` (the ledger headline). The alternative is private-landlord `tenant_reported` rents, the closest to market contract rents here.
