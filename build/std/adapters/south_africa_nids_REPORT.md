# Adapter report: south_africa_nids (14 November 2026, adapter v1.0)

Adapter `std/adapters/south_africa_nids.py`, config `std/configs/south_africa_nids.json`.
Records `D:/Housing Analysis/STD_20261114/records/south_africa_nids.parquet` (53,782 rows, sha256 17871a51...73806), meta `south_africa_nids_meta.json` (bytes and full SHA-256 of every source file, row counts, drops, link counts, band info).
Validated with `std/common.py` `validate_records`: no errors. `load_config` accepts the config.
Sanity check: `py std/adapters/south_africa_nids.py --sanity`.

## Sources
NIDS public (anonymised) release, SALDRU / DataFirst, Stata 14 files under `D:/Housing Data/za_datafirst_nids/raw/extracted/`, read in memory (same files as `intl/south_africa/nids_rent_value.py`). SHA-256 prefixes (full hashes in the meta file):
- W1 v7.0.0: HHQuestionnaire 9bfc3fb3d8055886, hhderived 7d901c2f05fce1bb, HouseholdRoster 0de2217dab7d4b08, Adult 001d9e872e5e9728.
- W2 v4.0.0: 68a047ea37f8fa56, a556ab557baa5a04, 08afc44ffb10b57b, f184d44bd5233329 (same order).
- W3 v3.0.0: 6d29e5c7be831e94, 3de28dbf733b3d09, a4073e45ac2c9c85, 0ec5d8aa35721d7d.
- W4 v2.0.0: 638ee85e0dfb427f, 431521ab76c3b605, ac78c70e9f4d40c8, 7188fab8c76938c7.
- W5 v1.0.0: 82f2bd1e6b31aa80, 7c683b19e3f04545, a57de093798f901a, 983059cbcf9e5fb6; Link_File_W5 bb4991750c987285.

## Harmonisation
- Object: `survey_dwelling`. `object_id` chains adjacent waves when (i) the same pid is resident head in both waves (heads of two households in one wave are not linked), (ii) the head, in the later wave's adult questionnaire, never lived elsewhere or moved here (W2: to this suburb) before the earlier interview year, (iii) DC and geotype agree, and (iv) owner pid lists overlap when both waves are owner households. This is the `nomove` rule of `nids_rent_value.py`, applied to all tenures. `x_link_strict` adds same dwelling type and rooms +-1. Of 18,739 same-head adjacent pairs, 15,184 are linked (W1-W2 3,663; W2-W3 3,457; W3-W4 3,637; W4-W5 4,427); 6,376 also pass the strict rule. 23,008 objects from 33,090 household-waves with a record.
- Rows and concepts (SPEC concepts; `concept_detail` names the question):
  - owner_occupier rent `owner_hypothetical`: W1 `W1_h_ownrnt_rent_could_collect` (D9, rent the owner could collect); W2-W5 `W2W5_h_rntpot_rent_would_pay_to_stay` (D7). Different questions: never pooled, never instrument each other.
  - owner_occupier price `self_report` (h_mrkv).
  - tenant rent `tenant_reported` (`h_rntpay_rent_paid`) and the tenant's own view of the sale value (`self_report`).
  - rent-free non-owners: rent `tenant_reported` with `rentfree_h_rntpot_rent_would_pay` (hypothetical) and their value view; both rows `flag_nonstandard_let` True.
  - No landlord rows: adults' rental income (a_incrnt_v) is not tied to a property and h_mrkvoth is the combined value of all other properties incl. land and commercial.
- Annual rent = 12 x monthly; values are stocks; ZAR. `value_real` null (no `std/cpi/ZAF.csv`).
- Flags: landlord type is not asked of tenants, so `flag_social` and `flag_regulated` are False throughout. `x_govt_housing_subsidy` (h_sub / h_grnthse) is carried for information only (it concerns the household, not the rent).
- Type: house = d2 codes 1, 4; flat = 3, 9; other = traditional, retirement unit, backyard, informal, caravan, other (`dwelling_type_code` keeps the code). Traits: rooms; C2 categories roof, wall, floor (W2+), water, toilet, electricity, dwelling rating (W2+).
- Geography: `geo_w1_cluster` (original W1 PSU from the Link_File, modal over household members; 539 codes), `geo_dc_x_geotype`, `geo_district_council` (2011 codes, match `std/geo` exactly), `geo_province` (1-9; code 10 left null), `geo_national`. Bands via `attach_bands`: B3 from DC (0.999 of rows), B4 and B5 complete; B1 and B2 null (no level fits).
- Time: `period` = interview year (W2 2010/2011, W4 2014/2015 split), `wave` W1..W5, `date` = first of interview month.
- Weight: post-stratified household weight `w<k>_wgt` (W5 incl. top-up); 116 rows missing, set to 1 (`x_weight_imputed`). `cluster` = W1 cluster for every row (none missing). `psu` = same; `stratum` null (not released).
- Heaping: `x_value_heaped` = value multiple of ZAR 10,000; `x_rent_heaped` = monthly rent multiple of ZAR 100. `x_value_bracket` False (no bracket follow-ups for these items).

## Rows by side, role, concept_detail and wave
| side | role | concept_detail | W1 | W2 | W3 | W4 | W5 | all |
|---|---|---|---|---|---|---|---|---|
| rent | owner | W1 could collect | 2,321 | | | | | 2,321 |
| rent | owner | W2-W5 would pay to stay | | 2,957 | 4,090 | 5,051 | 5,286 | 17,384 |
| rent | tenant | rent paid | 978 | 720 | 1,041 | 1,446 | 1,804 | 5,989 |
| rent | tenant (rent-free, nonstandard) | would pay | 306 | 544 | 850 | 1,009 | 1,433 | 4,142 |
| price | owner | market value | 2,290 | 2,902 | 3,870 | 4,700 | 4,997 | 18,759 |
| price | tenant | value view | 299 | 282 | 479 | 635 | 774 | 2,469 |
| price | tenant (rent-free) | value view | 186 | 366 | 566 | 657 | 943 | 2,718 |

Types: house 36,757, other 14,380, flat 2,645 rows.

## Dropped rows
From 52,247 household-waves: no exact duplicate rows or duplicate hhids in any file; ownership or pays-rent answer missing 9,795. Owner rent: W1 missing or non-positive 3,062; W2-W5 owners who pay rent and are not asked D7 1,501 (price row kept, `x_owner_pays_rent`); W2-W5 pays-rent answer missing 53; W2-W5 missing or non-positive 5,742. Owner value missing 11,304. Tenant rent 186, tenant value 3,706. Rent-free rent 2,072, rent-free value 3,496. No ratio screen (SPEC 3.7: trims are the engine's).

## Same-dwelling pairs and instruments
- Pairs = rent and value rows of the same household-wave and role (same wave by construction; `pair_window_days` null). After 1/99 percentile trims within wave x role x side: owners W2-W5 13,553; owners W1 1,724; tenants 2,326; rent-free 2,407.
- Other-wave instruments (another wave of the same object_id and role with both rent and value; for rents the same concept_detail): owners W2-W5 5,073 pairs; owners with any other owner wave as value instrument (W1 values may instrument W2 values; rents never cross the W1 / W2-W5 line) 6,026; tenants 435 (151 in non-singleton cells).

## Descriptive sanity slope (not a result)
OLS of ln annual rent on ln value within W1 cluster x wave, C0, trims above, SE clustered by W1 cluster.

| Sample | unweighted (SE) | weighted (SE) | N | clusters |
|---|---|---|---|---|
| Owners, W1 and W2-W5 pooled (ledger definition) | 0.290 (0.009) | 0.293 (0.010) | 15,085 | 490 |
| Owners W2-W5 (main owner row) | 0.294 (0.010) | 0.295 (0.011) | 13,413 | 488 |
| Owners W1 (separate row) | 0.249 (0.021) | 0.274 (0.028) | 1,672 | 274 |
| Tenants paying rent | 0.172 (0.015) | 0.136 (0.019) | 1,779 | 301 |
| Rent-free occupants (nonstandard) | 0.254 (0.018) | 0.237 (0.027) | 1,908 | 308 |

Within DC x geotype x wave (unweighted): owners pooled 0.388, W2-W5 0.383, W1 0.426, tenants 0.303.
Other-wave value IV (unweighted, W1 cluster x wave): owners W2-W5 0.510 (0.029), N 4,816, OLS on the same sample 0.290; owners with any other owner wave 0.500 (0.030), N 5,715, OLS 0.281; tenants 0.31 (0.13), N 151 (too thin).

**Comparison with `results/ledger/south_africa_nids.csv`.**
- Ledger C0 OLS, percentile trim, within original W1 cluster x round, owners pooled W1-W5 (weighted): 0.289, N 15,074, 492 clusters. Sanity pooled weighted row: 0.293, N 15,085. The small N difference comes from the trim groups (here wave x role x side on all owner rows before pairing; the ledger trims the paired owner sample within wave) and from the ledger's requirement of DC, geotype, weight and cluster.
- Ledger C0 other-wave IV within W1 cluster x round: 0.497 (N 5,435), 0.526 (N 2,556) and 0.500 (N 2,232) for its pair variants. Sanity IV 0.500-0.510 on 4,816-5,715. The ledger takes the previous wave as the current-later record with the nomove rule on owner samples; here any linked other wave (previous preferred) is used and the chain rule covers all tenures.
- Ledger tenant C0 OLS: 0.134 (N 1,792, 306 clusters). Sanity weighted tenant row 0.136 (N 1,779).
- The ledger pooled W1 ("could collect") and W2-W5 ("would pay to stay") owner rents. The standardized main owner row is W2-W5 only; its OLS (0.295) is almost the same as the pooled one because W1 is 11 percent of owner pairs.
- The wiki survey table (OLS 0.55 to 0.44) is within DC x geotype with the ratio screen and percentile trim respectively, a coarser cell than the ledger W1-cluster rows; within DC x geotype the sanity gives 0.39 (no ratio screen, trims by role).

## Problems
1. The W1 cluster is the 2008 sample location. Movers are cut from the object chain, but a household that moves within a suburb is not detected (migration questions are at suburb or village level), and the cell for a household first sampled later (W5 top-up) is its own top-up cluster.
2. Tenants' landlord type is not asked: social or subsidised tenancies cannot be flagged, so the tenant row mixes market and non-market rents. No B1 or B2 geography in the public release.
3. Owner response is low in W1 (2,290 owner values for 5,383 owners) and 1,501 W2-W5 owners paying rent have no owner rent.
4. Heaping: most values are round thousands; `x_value_heaped` and `x_rent_heaped` allow robustness rows.
5. No CPI file for ZAF; real values null (within-period estimands unaffected).

## Open decisions
- Whether surveys take private `tenant_reported` as the SPEC 10.3 main concept instead of `owner_hypothetical` (coordinator; config uses owner_hypothetical W2-W5 as in the ledger headline concept, W1 separate).
