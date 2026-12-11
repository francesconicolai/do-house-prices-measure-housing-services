# Adapter report: indonesia_ifls (14 November 2026, adapter v1.0)

Adapter `std/adapters/indonesia_ifls.py`, config `std/configs/indonesia_ifls.json`.
Records `D:/Housing Analysis/STD_20261114/records/indonesia_ifls.parquet` (77,114 rows, sha256 cff269cc...0aa12), meta `indonesia_ifls_meta.json` (source hashes, rows, drops, spell counts, band attachment, weight check).
Validated with `std/common.py` `validate_records`: no errors. `load_config` accepts the config.
Sanity check: `py std/adapters/indonesia_ifls.py --sanity`.

## Sources
All zips are read in memory with `zipfile`; nothing is extracted to disk.

| File (D:/Housing Data/id_rand_ifls/raw/) | Members used | bytes | sha256 |
|---|---|---|---|
| ifls1/hh93b1.zip (NEW) | buk1kr1.dta | 2,410,252 | 761d16d9fbb7cc84575d1d7a00ce8b3e73b59d134930b16c6cf0818fc1a6b7bc |
| hh93b2.zip | buk2hr1.dta | 2,059,813 | de7f88935ac06a4ccdc3091a7c1d55c3f53e0d0b71624ddb89dee9023df2c467 |
| hh93bk.zip | bukksc1.dta.gz | 1,400,680 | 008fb69eed15f9ac668ef5df431834dd58ff058d62ac2205af26850cf17b9abe |
| hh97b2.zip | b2_kr, b2_hr1 | 1,398,923 | 2708ab131eeb835e9212a5827d1cd25ed9fe1831bd1828b5f5313660741dd57c |
| hh97bk.zip | bk_sc, bk_krk | 2,344,348 | f333a144a4d4635ad5594fa7914e426127889326eb30835e151160fed572f5d5 |
| hh00_b2_dta.zip | b2_kr, b2_hr1 | 1,846,926 | 8c0f9ffb5e19011e5407b1c415156d7656631e33df848c827c0e87be8c497edf |
| hh00_bk_dta.zip | bk_sc, bk_krk | 1,392,708 | 8e878769fe16c9655c784aa48c53514cc01e4d9a488ab0a1beaf5e5e55845bee |
| hh07_b2_dta.zip | b2_kr, b2_hr1 | 4,180,218 | 10a82f7ff6ebad014a88f8437b2bf9f3c947bfba2d4126021780f785ca70bddc |
| hh07_bk_dta.zip | bk_sc, bk_krk | 3,806,988 | 32c2c417ce1f32866b284714ee16e649ce13cc49deb529e1083e0a017ab82ce9 |
| hh14_b2_dta.zip | b2_kr, b2_hr1 | 5,817,812 | 313dc618443415d823263cb899ac228a7aa9b3bc3df3caac2de8b5ace3d7a52c |
| hh14_bk_dta.zip | bk_sc1, bk_krk | 3,704,278 | be7eccda61153c3971a513d000e659db560c505d1d0d634abce9be9b40958001 |
| htrack/hh14_trk_dta.zip (NEW) | htrack.dta (ids, community ids, move codes, weights of all five waves) | 10,317,803 | 3b58633719091d73722baa64d7af27caad2d3f5aa67035b593cb78e222300713 |
| htrack/hh00_trk_dta.zip, hh07_trk_dta.zip (NEW) | htrack.dta, check only | 2,677,858 / 7,411,742 | 2899b768... / 3b633fc2... |

The 2000 and 2007 htrack releases give exactly the same hwt00xa and hwt07x_ as the 2014 htrack (max absolute difference 0 on 10,540 and 13,818 households), so the 2014 file is the single tracking source.

## Harmonisation
- Object (`survey_dwelling`): `object_id = <hhid>#<spell>`. The IFLS hhid of the origin household is stable across waves; split-offs carry new hhids and start new objects. A household keeps its object into the next wave only if it was interviewed (Book K) in the previous wave and the htrack move code of the current wave (MOVER97/00/07/14) is 0, "did not move". Any gap, any move (even within the village) or a first appearance starts a new spell. Continued spells: 6,131 households in 1997, 6,706 in 2000, 6,560 in 2007, 8,462 in 2014.
- Owners (KR03 = 1, `respondent_role` owner_occupier):
  - rent: `owner_hypothetical` = 12 x KR05 ("monthly rent you would pay if renting this house"). 1993 from the new Book 1 KR05R1 (monthly); 1997/2000 KR05 with KR05X = 1 (monthly); 2007/2014 KR05A with KR05AX (1 year, 2 month).
  - price: `self_report` = HR02 present value of house A (house occupied), only if house A is owned entirely by the household (HR01 = 1, HR06 = 1) and the amount is exact (HR02X / HR02A = 1).
- Tenants (`tenant_reported`, role tenant): 12 x KR04 rent paid (1993 KR04R1; 2007/2014 KR04A with period flag). Tenants report no value, so tenant rows are rent-only (area estimands). 1993 KR03 = 4 "occupying illegally with rent" is kept with `flag_nonstandard_let`. IFLS has no public-landlord or subsidy item, so `flag_social` is false.
- Landlords (`landlord_reported`, role landlord): HR asset B (other house/building) entirely owned, exact value, exact positive HR05 income "from rent/lease/profit sharing" in the past 12 months (annual as reported), paired with the asset B value. Asset B can bundle several buildings and the income can include profit sharing. Landlord objects are household x wave and are never chained across waves.
- Missing codes: 999,995-999,999 in the 1993 KR amounts; 999,999,990-999,999,999 in later waves and in HR.
- Unfolding brackets (HR02P, 2007 HR02P1) are not values and are not used; `x_value_bracket` is false everywhere.
- Heaping: `x_value_heaped` / `x_rent_heaped` = the amount as reported (rents before annualising) has at most 1 significant digit. Shares: values 0.73, rents 0.70.
- `type`: KRK01 / 1993 KR01 dwelling type (1-4 and 8 stilt house -> house; 5, 6, 9 multi-unit or high rise -> flat; 10 house-store, 95 -> other). House 73,437, flat 3,598, other 52, null 27.
- Traits: `rooms` (KRK06; 1993 KR06), `floor_area_m2` (KRK05A, 1997-2014 only, kept within 5-2000), wave-prefixed codes `x_floor_mat`, `x_wall_mat`, `x_roof_mat` (KRK08-10; 1993 KR08-10), `x_electricity` KR11, `x_water` KR13, `x_toilet` KR20.
- Geography: `geo_province`, `geo_kabupaten` (4-digit), `geo_kecamatan` (7-digit) from Book K SC of each wave (BPS codes of the wave year, as in std/geo/_scripts/ifls_units.py); `geo_community_ea` = the htrack community id of the wave (equals the origin EA for non-movers). `psu` = 1993 origin EA (321 values); `x_urban` from SC05. Bands via `attach_bands`: B3 kabupaten, B4 province, B5 national (100 percent of rows); B1 and B2 are null because neither community nor kecamatan has a population in std/geo.
- Weights: htrack cross-section household weights HWT93, HWT97X, HWT00XA, HWT07X_ and HWT14X_ (the last two without attrition adjustment). 1,367 rows, all 1993 (13.4 percent of 1993 rows), have no HWT93 and are set to 1 (`x_weight_missing`).
- Time: `period` = `wave` = wave label year; `date` = 1 January of that year (fieldwork ran into 1998, 2008 and 2015 in some waves). `value_real` is null because there is no std/cpi/IDN.csv. Currency IDR.

## Rows by side, concept, role and wave (records)

| side / concept / role | 1993 | 1997 | 2000 | 2007 | 2014 |
|---|---|---|---|---|---|
| rent / owner_hypothetical / owner_occupier | 4,482 | 4,747 | 7,073 | 8,581 | 9,771 |
| price / self_report / owner_occupier | 4,889 | 5,470 | 7,133 | 8,157 | 9,234 |
| rent / tenant_reported / tenant | 635 | 530 | 1,112 | 1,451 | 1,839 |
| rent / landlord_reported / landlord | 113 | 134 | 216 | 193 | 349 |
| price / self_report / landlord | 113 | 134 | 216 | 193 | 349 |

Totals: rent 41,226 (median 1.0 million IDR a year), price 35,888 (median 20 million IDR).

## Dropped rows (by wave, 1993 / 1997 / 2000 / 2007 / 2014)
- No exact duplicate rows in any file read for records. The 2000 and 2007 htrack files, which are used only for the weight check, have 96 and 1,327.
- Owners without a positive hypothetical rent (missing, DK, no period flag): 1,111 / 1,252 / 560 / 498 / 709.
- Owner values not usable (house A not entirely owned, not exact or not positive): 704 / 529 / 500 / 922 / 1,246; of these, bracket-only answers: 0 / 0 / 0 / 598 / 662.
- Tenants without a positive rent: 13 / 7 / 10 / 11 / 16.
- Rent-free and other tenures (no rent concept recorded): 1,489 / 1,101 / 1,680 / 2,995 / 3,586.
- Asset B owners without exact value and rent income: 451 / 738 / 836 / 1,084 / 1,216.
- Households without a Book K location record: 0.

## Same-dwelling pairs and instruments
Pairs are rent and value rows of the same object, wave and role (the same interview). Counts are on standard rows after 1/99 trims by wave x role x side.
- Owners: 3,915 (1993), 4,348 (1997), 6,522 (2000), 7,603 (2007), 8,583 (2014); 30,971 in total.
  - 23,751 pairs have a value in another wave of the same dwelling (value instrument).
  - 23,799 have another-wave owner rent (rent instrument).
  - 23,291 have both.
- Landlords: 959 pairs, with no other-wave instruments by construction.
- Tenants: rent-only, so no pairs.

## Descriptive sanity slope (not a result)
OLS of ln annual rent on ln value within community x wave, C0, with 1/99 percentile trims of ln rent and ln value separately within wave x role x side. SE clustered by community; singleton cells dropped.

| Sample | slope | SE | reverse | N | clusters |
|---|---|---|---|---|---|
| Owners 1997-2014, unweighted | 0.265 | 0.011 | 0.435 | 25,543 | 1,014 |
| Owners 1997-2014, weighted | 0.260 | 0.011 | 0.415 | 25,543 | 1,014 |
| Owners 1993 (new Book 1), unweighted | 0.268 | 0.014 | 0.452 | 3,913 | 301 |
| Owners 1993, weighted | 0.263 | 0.015 | 0.430 | 3,913 | 301 |
| Owners, all five waves | 0.266 | 0.010 | 0.438 | 29,456 | 1,015 |
| Owners, IV with the nearest other wave's ln value (previous preferred) | 0.417 (first stage 0.37; OLS same sample 0.256) | | | 22,622 | |
| Landlords (asset B) 1997-2014 | 0.368 | 0.054 | 0.480 | 353 | 99 |
| Landlords 1993 | 0.368 | 0.113 | 0.788 | 46 | 18 |

On the IV sample, 6.5 percent of instrument values are identical to the same dwelling's value in the pair wave.

**Comparison with `results/ledger/indonesia_ifls.csv`.**
- Ledger C0 percentile-trim OLS, owners 1997-2014, within community (origin EA if still there, else kecamatan) x round: 0.263 / reverse 0.435, N 25,197, 319 clusters. Sanity here: 0.265 / 0.435, N 25,543.
- Ledger forward IV with the other-wave value, C0: 0.416, N 14,926 (OLS on that sample 0.240). Sanity here: 0.417, N 22,622 (OLS 0.256).
- Why the samples differ:
  - the cell here is the current htrack community of the wave, not origin EA else kecamatan;
  - the IV here includes the 1993 rents now available from Book 1 and takes the nearest other wave in either direction under the stricter spell rule (any move breaks the spell), while the ledger uses adjacent-wave pairs with 1993 values only as instruments;
  - the ledger applies its sample screens before trimming.
- 1993 owners, new in this build, give the same slope as 1997-2014 (0.27). The ledger has no 1993 owner rows and no landlord rows to compare.

## Problems
1. B1 and B2 bands are null. Communities have no population; kecamatan populations need the BPS tables in std/geo/NEEDS_USER_POP.md. E1 uses `geo_community_ea` as an unbanded admin cell.
2. Kecamatan and kabupaten codes are in each wave's BPS vintage. Kabupaten split after 1993-2007 are not harmonised, so the same place can carry different codes across waves. This does not affect same-wave pairs.
3. Values and rents are heavily heaped (about 70 percent at one significant digit), and only 6.5 percent of instrument values are identical.
4. 13 percent of 1993 rows have no HWT93 (Book K has 7,730 households; htrack weights 7,224) and carry weight 1.
5. Landlord income (HR05) includes profit sharing and can cover several buildings, so it is a loose landlord_reported concept.
6. `date` is 1 January of the wave label year; interview months are not carried.

## Open decisions
- Whether surveys take private tenant_reported as the SPEC 10.3 main rent concept (coordinator). This config uses owner_hypothetical, the ledger headline; IFLS tenants have no value, so tenant rows could serve area estimands only.
