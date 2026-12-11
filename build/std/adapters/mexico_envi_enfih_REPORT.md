# Adapter report: mexico_envi_enfih (14 November 2026, adapter v1.0)

Adapter `std/adapters/mexico_envi_enfih.py`, config `std/configs/mexico_envi_enfih.json`.
Records `D:/Housing Analysis/STD_20261114/records/mexico_envi_enfih.parquet` (93,488 rows, sha256 5a752ae2...b8230), meta `mexico_envi_enfih_meta.json` (zip hashes, zip members read, rows by wave x role x side x concept, heaping shares, drops by reason, band fill).
Validated with `std/common.py` `validate_records`: no errors. `load_config` accepts the config.
Sanity check: `py std/adapters/mexico_envi_enfih.py --sanity`.

## Sources
Read in memory from the INEGI open-data zips (nothing extracted, nothing executed). Licence: Libre Uso de la Informacion del INEGI.
- ENVI 2020: `D:/Housing Data/mx_inegi_envi/raw/conjunto_de_datos_envi_2020_csv.zip`, 12,742,919 bytes, sha256 100758ab...163cfae (matches SOURCE.md). Tables tvivienda and tseg_viv2.
- ENFIH 2019: `D:/Housing Data/mx_inegi_enfih/raw/conjunto_de_datos_enfih_2019_csv.zip`, 7,428,206 bytes, sha256 b5e418de...6dce304. Tables tvivienda, tmodulo and tpropiedad.
- tvivienda version: the ENVI member is dated 2024-03-27, with the change log `tvivienda_envi_2020_bitacora_de_cambios.csv` dated 2024-04-01. This is the replaced INEGI version (P4_25_6 yes/no corrected). P4_25_6 is not used.
- Codes follow `intl/mexico/mx_rent_value.py` and `intl/survey_ladder_c/mx_ladder.py` (the ledger build).

## Harmonisation
- Object: `survey_dwelling`. Both surveys are single cross-sections, so no dwelling is observed twice. object_id = survey + FOLIO_VIVSEL. Landlord objects carry the household plus the property record (ENVI: household x section 7 or 8; ENFIH: person x sole property).
- Waves: `ENVI2020` (period 2020, date 2020-10-26, the first fieldwork day) and `ENFIH2019` (period 2019, date 2019-10-07).
- Roles and concepts (`respondent_role`, `concept`, `concept_detail`):
  - owner_occupier. ENVI P5_1 = 4 or 5: rent = 12 x P5_8 "rent if let" (owner_hypothetical); price = P5_9 "value if sold now" (self_report). ENFIH P4_1 = 1: rent = 12 x P4_9; price = P4_10 exact answers.
  - tenant. ENVI P5_1 = 1: 12 x P5_2. ENFIH P4_1 = 2: 12 x P4_6. Concept tenant_reported. Neither survey asks renters for a value, so tenant rows have no price partner. `flag_nonstandard_let` = the landlord is a relative or friend (ENVI P5_3 = 1; ENFIH P4_5 = 1, 2): 3,247 ENVI and 989 ENFIH rows. No public or social landlord code exists, so `flag_social` is false.
  - landlord. ENVI let second dwellings in Mexico (tseg_viv2, use P7_28 / P8_20 = 1): 12 x P7_29 / P8_21 (landlord_reported) and value P7_31 / P8_23. ENFIH: persons with property rent (tmodulo P10_1_6 = 1) who own exactly one other property, a wholly owned dwelling used for rent (tpropiedad P5_4 = 1, P5_5 = 4, P5_6 = 1). Rent = P10_2_6_1 x frequency P10_2_6_2; value = P5_10.
- ENFIH bracket follow-up P4_10A is asked when P4_10 is DK/NR (1,106 owners answered it). These answers do not become price rows: bracket 1 has no floor and bracket 6 no ceiling, so there is no defensible midpoint. The code is kept on the owner's rent row (`x_value_bracket_code`, 808 rows with a usable rent). `x_value_bracket` is false on every price row.
- Heaping flags: `x_value_heaped` = value a multiple of MXN 100,000; `x_rent_heaped` = monthly rent a multiple of MXN 500. Owner shares:
  - ENVI: values multiple of 100k 0.749 (of 50k 0.898); monthly rents multiple of 500 0.831 (of 1,000 0.535).
  - ENFIH: values 0.714 (0.869); rents 0.831 (0.543).
- Recalled purchase price and year (bought new or used, old pesos divided by 1,000) are stored on owner rows in `x_purchase_price` and `x_purchase_year`: 9,181 ENVI and 3,473 ENFIH owner price rows. This is the ledger's proxy forward instrument. These are not price rows.
- Type: ENVI P4_3 1-3 and ENFIH P3_0 1, 3 -> house; ENVI P4_3 4, 6 and ENFIH P3_0 2 -> flat; vecindad and non-residential premises -> other. Totals: house 88,295, flat 3,364, other 1,829 (other includes the 619 ENFIH landlord rows of unknown type).
- Traits: `floor_area_m2` (exact answer only), `rooms`, `bedrooms`, and `built_year` = survey year - age. Harmonised string controls carry survey-specific codes with an E or F prefix: `x_floor_area_band` (exact or bracket), `x_age_band`, `x_wall`, `x_roof`, `x_floor_material`, `x_toilet`, `x_drainage`, `x_water`, `x_bathrooms`, plus `x_socio_stratum` for ENFIH. An item absent from one survey is null there.
- Geography (names match `std/geo/mexico_envi_enfih_levels.csv`): `geo_upm` and `geo_design_stratum` (survey-prefixed; ENVI EST_DIS, ENFIH EDIS), `geo_state_x_locality_size` (ENT_TLOC), `geo_state` and `geo_national`. There are 11,371 UPM codes in the records.
  - Bands from `attach_bands`: B3 = state x locality size (0.975 of rows), B4 = state, B5 = national. B1 and B2 are null, because UPM and stratum have no population.
  - Landlord rows: the let dwelling's location is not recorded. So geo_upm, geo_design_stratum and geo_state_x_locality_size are null there, and geo_state is the household's state (`x_geo_household_location` = true).
- Weights: ENVI FACTOR, ENFIH FAC_VIV, ENFIH landlords tpropiedad FACTOR. None is missing. `psu` and `cluster` = survey-prefixed UPM_DIS of the household; `stratum` = design stratum.
- `value_real` is null because there is no `std/cpi/MEX.csv` (SPEC 10.6). Currency is MXN.

## Rows (wave | role | side | concept)
| wave | owner rent (owner_hypothetical) | owner price | tenant rent | landlord rent | landlord price |
|---|---|---|---|---|---|
| ENVI2020 | 32,130 | 28,351 | 8,170 | 908 | 783 |
| ENFIH2019 | 10,312 | 9,482 | 2,733 | 322 | 297 |

Totals: rent 54,575 (median MXN 24,000 a year) and price 38,913 (median MXN 500,000).

## Dropped rows (meta `dropped` has the full list)
- No exact duplicate raw rows in any table.
- Outside the owner and tenant samples:
  - ENVI P5_1 = 6 (intestada or in litigation; asked P5_8 / P5_9 but outside the ledger owner sample): 505.
  - ENVI borrowed or other: 8,064.
  - ENFIH borrowed, litigation or other: 2,931. The P4_7 hypothetical rent of borrowers is not used.
- ENVI owners:
  - rent: DK/NR 6,081, topcode MXN 98,000+ 4, below MXN 100 a month 8;
  - value: DK/NR 9,644, below MXN 20,000 228.
- ENFIH owners:
  - rent: DK/NR 1,369;
  - value: DK/NR 2,141 (1,106 of them gave a bracket), below MXN 20,000 58.
- Tenants: ENVI DK/NR 170, below floor 15 (zero rent); ENFIH DK/NR 41.
- Landlords:
  - ENVI: 3 let dwellings abroad; DK/NR rent 22, value 144; value below floor 3.
  - ENFIH: 146 rent recipients without a property record; 331 whose rent cannot be attributed to one wholly owned let dwelling; 8 missing rent; 31 DK/NR value; 2 below floor.
- Weights set to 1: 0.

## Same-dwelling pairs and instruments
- Pairs are rent and price rows with the same object_id, wave and respondent_role, from the same interview. `pair_window_days` = 0.
- Pairs before trims:
  - ENVI owners 27,078 and landlords 777;
  - ENFIH owners 8,837 and landlords 291;
  - tenants 0.
- After the 1/99 trims: ENVI owners 26,196, ENFIH owners 8,572, landlords 750 and 284.
- Instruments:
  - no other wave, no other sale and no other letting;
  - split halves of dwellings within area cells (UPM, stratum, state);
  - recalled purchase price plus year as a proxy forward instrument (extra fields);
  - no reverse IV.

## Descriptive sanity slope (not a result)
Method:
- OLS of ln annual rent on ln value, C0, within UPM (the finest cell).
- 1/99 percentile trims of ln rent and ln value separately within wave x role x side.
- Non-standard lets are excluded. Singleton UPMs are dropped.
- SE clustered by UPM (CRV1).

| Sample | slope | SE (UPM) | N | UPMs |
|---|---|---|---|---|
| ENVI owners, unweighted | 0.319 | 0.006 | 24,527 | 5,534 |
| ENVI owners, weighted | 0.315 | 0.008 | 24,527 | 5,534 |
| ENVI owners, weighted, value heaped (multiple of 100k) | 0.356 | 0.010 | 17,637 | 4,753 |
| ENVI owners, weighted, value not heaped | 0.260 | 0.016 | 4,791 | 1,370 |
| ENVI owners, weighted, houses | 0.317 | 0.008 | 23,940 | 5,346 |
| ENVI owners, weighted, within state | 0.512 | 0.007 | 26,196 | 7,203 |
| ENFIH owners, unweighted | 0.310 | 0.011 | 7,758 | 1,999 |
| ENFIH owners, weighted | 0.271 | 0.014 | 7,758 | 1,999 |
| ENFIH owners, weighted, value heaped | 0.340 | 0.019 | 5,142 | 1,567 |
| ENFIH owners, weighted, value not heaped | 0.185 | 0.033 | 1,693 | 504 |
| ENFIH owners, weighted, within state | 0.487 | 0.012 | 8,572 | 2,813 |
| ENVI landlords (let second dwellings), weighted, within household state | 0.681 | 0.039 | 750 | 674 |
| ENFIH landlords (sole let dwelling), weighted, within household state | 0.706 | 0.069 | 284 | 264 |

- Exact vs bracket value: bracket answers carry no value, so no bracket row can be estimated.
- Tenants: no value is asked, so no tenant slope exists.

**Comparison with `results/ledger/mexico_envi_enfih.csv`** (C0, percentile trim, WLS):
- Within UPM:
  - ENVI: ledger 0.3155 (N 24,546, 5,541 clusters); here weighted 0.3152 (N 24,527).
  - ENFIH: ledger 0.2710 (N 7,758, 1,999 clusters); here weighted 0.2710 (N 7,758), identical.
- Within state:
  - ENVI: ledger 0.5119 (N 26,210); here 0.5121 (N 26,196).
  - ENFIH: ledger 0.4867 (N 8,572); here 0.4867.
- ENVI landlords within household state: ledger 0.6948 (N 751); here 0.681 (N 750).
- Why ENVI differs slightly: the ledger trims on the paired owner sample, while here each side is trimmed on all owner rows of that side, paired or not. ENVI loses 14 pairs to this. ENFIH happens to coincide.
- The ledger's IV rows (purchase-price instrument, e.g. ENVI C0 0.485 on N 5,784) can be rebuilt from `x_purchase_price` and `x_purchase_year`.

## Problems
1. No B1 or B2 band is assigned. UPMs (about 500 people) sit below B1 and have no population; design strata have no population either. E1 "within B1" can run within UPM (finer) or pooled UPMs within stratum.
2. The heaping is heavy (about 75 percent of values are multiples of 100k). The slope is higher on heaped values (0.34-0.36) than on non-heaped values (0.19-0.26). This is descriptive only.
3. The landlord rows have no dwelling location. ENFIH landlord rent is the person's total property rent; it is restricted to persons owning exactly one let dwelling so that it can be attributed.
4. ENVI P5_1 = 6 owners (505) are excluded to match the ledger sample. They answered the owner questions.
5. Single cross-sections, so no other-wave instrument and no E4. The proxy instrument (recalled purchase price) shares the respondent with the value report.

## Decisions for the user
- Open: whether the SPEC 10.3 main concept for surveys should be private tenant_reported instead of owner_hypothetical. Here it matters little, because tenants are never asked a value and so cannot form pairs.
- Open: whether the engine should treat the recalled purchase price (x_purchase_price with x_purchase_year effects) as the forward instrument for Mexico, as the ledger does. Today the config sets `price_other_sale` to false, because the recalled price is not an observed second sale.
