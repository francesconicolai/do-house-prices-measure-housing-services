# Adapter report: chile_efh (14 November 2026, adapter v1.0)

Adapter `std/adapters/chile_efh.py` (version 1.0), config `std/configs/chile_efh.json`.
Records `D:/Housing Analysis/STD_20261114/records/chile_efh.parquet` (46,281 rows, sha256 de4e2be5...42814), meta `chile_efh_meta.json` (bytes and SHA-256 of the 12 source files, row counts, drops, UF values, band fill).
Validated with `std/common.py` `validate_records`: no errors. `load_config` accepts the config. Bands: B4 (macrozona) and B5 filled for every row; B1-B3 null (no level fits).
Sanity check: `py std/adapters/chile_efh.py --sanity`.

## Sources
Read in memory with pyreadstat (variable codes as in `intl/chile/efh_rent_value.py`, checked there against the questionnaires).

| File | bytes | sha256 |
|---|---|---|
| Base no imputada EFH 2007.dta | 48,549,933 | 300f87aa0ffc20751aa76f83f3b59d921929faa149e2fed9dab44da22f08ac87 |
| Base no imputada EFH 2008.dta | 15,271,063 | 3cec249ba097167fd01e171aa3e16f97ca10c3e74a38cbde82c45847398bc44c |
| Base no imputada EFH 2009.dta | 11,052,686 | b34fc44fecb46984bd5b468e3bb1727ae1d0374c9dbed911f35689a8fcc1e2f5 |
| Base no imputada EFH 2010.dta | 36,148,518 | 8a32e4f574af49c32d139cceaba6a578a75266c1c18f78debd5cd86e0f5bb307 |
| Base no imputada EFH 2011.dta | 85,167,244 | e82752588e9bb4a4ea644efaf734a7fc36d6051ff4d2b5ba4a2b823a5cded1b3 |
| Base no imputada EFH 2014.dta | 104,249,021 | 4e9435434d3da8affa3332932ddb30c04371a93c381f78731904f773a596dab9 |
| Base no imputada EFH 2017.dta | 293,827,847 | b7373e0e172e078fd1a8b5c34101aa7a6bea95302c5e4db517fc09104cc8b255 |
| Base no imputada EFH 2021.dta | 55,586,693 | 8313b286d0b2fc8e5072665a2ced9bd9adb245c0e4ec12f42b4854d673646645 |
| Base no imputada EFH 2024.dta | 36,528,121 | cab595e9b95c007f1bbf207a3eb593379d5f511850b36ba591f78f995c95352d |
| Base imputada EFH 2011.dta (macrozona only) | 39,368,448 | abd74f8c202a8ac6cda9efeee77c8a169239c76eaf6883f7f3ff6dc6542c0d1a |
| Base imputada EFH 2014.dta (macrozona only) | 69,386,813 | fcbb6cb370f5074c42063bbd20c255c31e6a45a7d486352afe2d44a8c59c904b |
| Llave panel EFH.dta | 332,057 | f6df10cd240513dab49d2b961f2e02bbac82a69a861bd4ed3b94e4d97f988600 |

Not used: the imputed bases beyond macrozona (30 implicates, include bracket answers and imputed non-responses), replicate weights (Base Factores Replicados 2017, 2021, 2024).

## Harmonisation
- Object: `object_level` = `survey_dwelling`.
  - Owners: `CL:p<pos>:o<k>` for panel households (Llave panel `pos`). A new object starts unless the strict no-move rule of `efh_rent_value.py` holds against the nearest previous owner wave of the same household: acquisition year of the later wave not after the earlier interview (+1 if the earlier wave is 2011), both acquisition years known and within 2 years, same dwelling type e1. Links are chained. 3,100 owner household-waves are linked to an earlier wave. Other owners: `CL:<wave>_<id>:o`.
  - Tenants: one object per household-wave (`:t`); no move-in year exists to link tenant spells.
  - Landlords: one object per household-wave-slot (`:l<slot>`); other properties are not linked across waves.
- Concepts (never pooled; `respondent_role` and `concept_detail` keep them apart):
  - `owner_hypothetical`: owner's monthly rent estimate x 12 (2007-2011 e3 "cuanto paga (o tendria que pagar)", 2014 e7, 2017-2024 e6). Price: owner's sale value of the main home, land + building (`self_report`).
  - `tenant_reported`: tenant's monthly rent paid x 12 (2007-2011 e3, 2014-17 e5, 2021-24 e4). Price: the tenant's value guess, 2024 only (e5).
  - `landlord_reported`: other dwellings with use = arriendo, monthly rent x 12. Wording changes: 2007 "genera o generaria", 2010-11 "real o estimado", 2014-24 "si Ud. arrendara esta propiedad" (hypothetical even for let properties). Price: the owner's value of that property.
- Amounts: codes 8.../9... and amounts below 1,000 pesos (rent) or 10,000 pesos (value) set missing, as in the existing build. UF answers converted at the UF implied by BCCh's derived variables (2010 21,445; 2011 22,260; 2014 24,578; 2017 26,780; 2021 31,670; 2024 38,261); 1,487 price rows came in UF (`value_in_uf`, raw number in `value_reported`). Bracket (tramo) answers are not used, so `x_value_bracket` is False everywhere.
- Heaping flags: `x_value_heaped` = peso value a multiple of 10,000,000 (UF answers: multiple of 1,000 UF), 0.604 of price rows; `x_rent_heaped` = monthly rent a multiple of 50,000 pesos, 0.678 of rent rows.
- Type: e1 casa / casa en cite / casa en condominio -> house, departamento -> flat, rooms and mediagua -> other; landlord properties have no type (null). Tenants in rooms (pieza, conventillo) are `flag_nonstandard_let` (95 rows). No social-rent or rent-control information exists, so `flag_social` and `flag_regulated` are False. `tenant_no_contract` (2007-2011, e2 = 6) is carried for tenants (544 rows).
- Traits as asked: `floor_area_m2` (built m2, 2007-2014), `land_m2`, `bedrooms`, `bathrooms` (2007, 2011, 2014), `built_year` (2007, 2011), `furnished` (2007-2010), `mixed_use` (2014-2024), `dwelling_type_e1`, `acq_year`.
- Geography: `geo_macrozona` (1 Norte, 2 Centro, 3 Sur, 4 RM; 2007 'zona' has the same codes; 2011 and 2014 merged by id from the imputed base, imp = 0; 2008-2010 Santiago only, code 4), `geo_national` = CL. No missing macrozona.
- Time: `period` = wave label year (2011 for the 2011-12 fieldwork), `date` = 1 January, `wave` = '2007' ... '2011-12' ... '2024'.
- Weight: household expansion factor (`factor`) of the wave; none missing. `psu` null (not released); `stratum` = BCCh income stratum `estrato` (not geography).
- `cluster` = `panel_household` (panel pos, else household-wave), 18,594 values; macrozona gives only 4 clusters.
- `value_real` null: no `std/cpi/CHL.csv` (SPEC 10.6).

## Rows by side, concept, role and wave (records)

| Wave | owner rent | owner value | tenant rent | tenant value | landlord rent | landlord value |
|---|---|---|---|---|---|---|
| 2007 | 2,347 | 2,450 | 810 | - | 415 | 408 |
| 2008 (RM) | 713 | 719 | 211 | - | - | - |
| 2009 (RM) | 744 | 730 | 210 | - | - | - |
| 2010 (RM) | 1,166 | 1,078 | 500 | - | 93 | 79 |
| 2011-12 | 2,638 | 2,446 | 692 | - | 327 | 279 |
| 2014 | 2,573 | 2,187 | 847 | - | 452 | 361 |
| 2017 | 2,572 | 2,357 | 1,081 | - | 639 | 585 |
| 2021 | 2,750 | 2,551 | 891 | - | - | - |
| 2024 | 2,404 | 2,120 | 1,201 | 802 | 441 | 412 |
| Total | 17,907 | 16,638 | 6,443 | 802 | 2,367 | 2,124 |

By type: owners house 14,576 rent / 13,549 value, flat 3,279 / 3,058, other 52 / 31; tenants house 3,782, flat 2,549, other 112 rent rows.

## Dropped rows
- Raw files are person-level. Exact duplicate rows (household variables repeated over persons) dropped first: 2007 5,562; 2008 3,117; 2009 2,093; 2010 2,982; 2011 6,366; 2014 6,318; 2017 5,871. 2021 and 2024 keep the reference person (ord/orden = 1): 9,160 and 8,011 other rows. Rows without dwelling type e1 (not household records): 17,665 in total. One further 2010 row repeating a household id.
- Households neither owner nor cash tenant (cedida, usufructo, other): 4,323.
- Owner rent missing, coded or below 1,000 pesos: 1,443. Owner value missing, coded or below 10,000 pesos (bracket answers not used): 2,712.
- Tenant rent missing or coded: 251. Tenant value not asked (before 2024) or missing: 5,892.
- Other properties: 2021 records 1,134 (no type or use released, so let dwellings cannot be identified); not a dwelling let out 2,726; landlord rent missing 26, value missing 269.

## Same-dwelling pairs and instruments
- Pairs: rent and value of the same object_id, same wave, same respondent_role (one respondent, one interview; `pair_window_days` 0).
  - Owners: 15,988 (2007 2,318; 2008 694; 2009 716; 2010 1,030; 2011 2,414; 2014 2,026; 2017 2,238; 2021 2,503; 2024 2,049).
  - Tenants: 795 (2024 only).
  - Landlords: 2,098 (2007 402; 2010 78; 2011 267; 2014 359; 2017 580; 2024 412).
- Other-wave instruments (owners only; tenants and landlords have none):
  - before trims, 4,561 owner pairs have another-wave value row of the same object and 4,816 another-wave rent row;
  - after the 1/99 trims, 4,237 have another-wave value and rent (previous or next); 2,207 have the previous wave (the ledger's one-direction IV sample).
  - Identical value with the previous wave in 8.9 percent of these pairs, identical rent in 14.6 percent.

## Descriptive sanity slope (not a result)
OLS of ln monthly rent on ln value within macrozona x wave, C0, 1/99 trims of ln rent and ln value separately within wave x role on the pair sample, singleton cells dropped. SE clustered by object (owner rows also by panel household: identical to 4 decimals).

| Role / concept | unweighted | weighted (factor) | N |
|---|---|---|---|
| Owners, owner_hypothetical | 0.527 (0.006) | 0.489 (0.007) | 15,470 |
| Tenants 2024, tenant_reported vs value guess | 0.174 (0.026) | 0.219 (0.031) | 768 |
| Landlords, landlord_reported | 0.583 (0.019) | 0.572 (0.021) | 2,022 |
| Owners, IV sample, OLS | | 0.452 (0.021) | 2,207 |
| Owners, IV with previous-wave value of the same object | 0.633 (0.013) | 0.606 (0.020) | 2,207 |

**Comparison with `results/ledger/chile_efh.csv`.**
- Owners, C0, pct trim, within macrozona x round, weighted OLS: ledger 0.4894, N 15,470, 11,763 clusters. This build: 0.4894, N 15,470, 11,763 panel-household clusters. Exact match.
- Tenants 2024 (self-report paid), C0 weighted OLS: ledger 0.2194, N 768. Exact match.
- Owner panel IV, C0, previous-wave value: ledger 0.597 (OLS on its sample 0.449), N 2,215; this build 0.606 (OLS 0.452), N 2,207. The ledger links each owner wave to the nearest previous owner wave of the household and then applies the strict rule pairwise; here objects are chained, so a household whose nearest previous wave fails the rule starts a new object and cannot link to an older wave, and singleton macrozona x wave cells are dropped after pairing. The difference (8 pairs, 0.009 in the slope) is within the SE.
- Landlords: the ledger has no landlord row; `efh_rent_value.py` (ratio screen) reported OLS for the same group, which is not comparable under the percentile trim.

## Problems
1. Finest geography is macrozona (4 units, B4). E1 within B1 is impossible; within-macrozona rows are descriptive survey rows. Clusters are panel households (object-level SEs), as SPEC 10.2 requires when fewer than 100 geographic clusters exist.
2. 2008-2010 are Santiago-only and outside the panel key; their objects never repeat.
3. Tenants give a value only in 2024, so tenant pairs are one wave; tenant and landlord objects have no other-wave instruments.
4. The landlord rent wording becomes hypothetical from 2014 ("si Ud. arrendara"); `concept_detail` records the wording by wave. 2021 other properties cannot be classified and are dropped.
5. Heaping is heavy (owner peso values: 0.97 multiples of 1M, 0.60 of 10M; rents: 0.75 multiples of 50k). Identical values across waves (8.9 percent) are kept; the IV with and without them is an engine row.
6. 2021 was a telephone survey; the 2024 value question allows UF answers. UF values are inferred from BCCh derived variables, not from an official UF series on disk.
7. Replicate weights (2017-2024) and the stratum design are not carried; bootstrap over panel households is the inference route.

## Open decisions
- Whether survey datasets take private `tenant_reported` as the SPEC 10.3 main rent concept instead of `owner_hypothetical` (coordinator decision; for Chile tenant pairs exist only in 2024, N 768).
