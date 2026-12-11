# Adapter report: anz_area_nsw

Adapter version 1.1 (2026-11-15, October 2026 bond lodgements added); built 2026-11-15 08:36. Script `std/adapters/anz_area_nsw.py`; config `std/configs/anz_area_nsw.json`. Records `D:/Housing Analysis/STD_20261114/records/anz_area_nsw.parquet` (3,378,058 rows) and `anz_area_nsw_meta.json`. Record type: micro (price objects = VG property ids, object_level unit; rent objects = postcode x bond dwelling type x bedrooms cells, object_level cell).

## Sources and hashes

- NSW Valuer General bulk PSI: 54 zips (9 yearly 2017-2025, each holding weekly zips, and the 2026 weekly zips), 64,695 .DAT files, 2,118,621 B (sale) records read. sha256 of every zip is in the meta file; first and last:
  - `D:\Housing Data\au_nsw_vg_sales_20261114\raw\yearly\2017.zip` `45cbdabdca55832edccc09767dc2ffe5518841684f85645bdb6373a95fa56927`
  - `D:\Housing Data\au_nsw\raw\rental_bonds\lodgements_monthly\rentalbond_lodgements_october_2026.xlsx` `d12c052269540d1695dde3e4ff462dfddddb6c433a9ce0dcab5ad0cc149a1d11`
- Bond lodgements (built file): `D:\Housing Analysis\HOUSING_YIELDS_20261104\data\anz_area\nsw_bond_lodgements.parquet` sha256 `d811d6c572f5b5800e72b996709ab4d5d888121989f1bf40d069e1155d7db188`; 1,855,179 records (2021-01-01 to 2026-09-30).
- Bond lodgement workbook added in adapter 1.1: `rentalbond_lodgements_october_2026.xlsx` sha256 `d12c052269540d1695dde3e4ff462dfddddb6c433a9ce0dcab5ad0cc149a1d11`; 24,703 data rows, 24,517 kept by the build rule of `intl/anz_area/build_nsw_bonds.py` (dates 2026-10-01 to 2026-10-31; 0 dated on or before the last date of the built file). Total bond records read: 1,879,696.
- Licences: VG CC BY-NC-ND 4.0 (non-commercial; attribute NSW Valuer General; no redistribution of modified records), bonds CC BY 4.0. Records stay on E:.

## Dropped rows by reason

- price: exact duplicate of the substantive B-record fields (SPEC 10.7): 98,432
- price: earlier issue of the same sale (property id x dealing number), last download kept: 65,510
- price: dealing covers more than one property (multi-property sale, SPEC 10.16): 34,425
- price: partial-interest sale (interest not 0, 100 or blank): 7,507
- price: non-blank VG sale code: 34,723
- price: primary purpose not RESIDENCE (vacant land, commercial, farm, carspace, ...): 287,613
- price: price missing or below AUD 10,000: 1,260
- price: contract date missing or before 2017-01-01: 87,136
- price: postcode missing or outside 2000-2999: 2,884
- rent: malformed dwelling type code: 64
- rent: weekly rent outside 50-20,000: 705
- rent: postcode outside 2000-2999: 0
- Bond rows identical on all five published fields, kept: 103,860 (no identifier exists, so identical rows are expected for distinct tenancies; flagged x_bond_exact_dup_row). Kept per coordinator decision (SPEC 11.17).

## Rows by side, concept, type

| side | concept | type | rows |
|---|---|---|---:|
| price | transaction | flat | 535,092 |
| price | transaction | house | 964,039 |
| rent | contract_new | flat | 948,954 |
| rent | contract_new | house | 716,708 |
| rent | contract_new | other | 213,265 |

## Rows by side and year

| year | price | rent |
|---|---:|---:|
| 2017 | 160,774 | 0 |
| 2018 | 130,308 | 0 |
| 2019 | 133,183 | 0 |
| 2020 | 155,797 | 0 |
| 2021 | 205,343 | 328,618 |
| 2022 | 148,535 | 324,486 |
| 2023 | 150,175 | 321,319 |
| 2024 | 164,764 | 323,760 |
| 2025 | 149,203 | 318,283 |
| 2026 | 101,049 | 262,461 |

Contract dates in the last two quarters of 2026 are incomplete (VG files arrive after settlement, typically 4-8 weeks); bond records end 2026-10-31 (October 2026 workbook added in adapter 1.1).

## Objects, repeats and instruments

- Price objects (VG property ids): 875,866; with 2+ sales 197,166 (22.5%). Repeat sales exist (another sale of the same property is a valid price instrument for unit-level work), but no rent record carries a property id.
- Rent objects (cells postcode x type x bedrooms): 13,436; median bonds per cell 12.
- Same-object pairs: none (rent and price objects never share an id). E1, E1b and unit-level E2 are not possible.
- Split halves: possible on both sides. Each record carries x_half = crc32(obs_id) mod 2 (record-level halves). Since object_id = obs_id (SPEC 11.16), the engine's object-based halves are record halves on both sides; repeat sales of one property can fall in different halves (22.5 percent of properties sell twice or more in 2017-2026).
- Other wave: area x period panels on both sides (t-4 quarters) remain available as in the PROTOCOL_V2 build.

## Cells by level (records with both sides, all years)

| level | units with rents | units with prices | units with both | B-band |
|---|---:|---:|---:|---|
| geo_postcode | 614 | 608 | 604 | B1 |
| geo_postcode_district | 86 | 85 | 85 | B2 |

Band coverage: B1 1.000, B2 1.000, B4 1.000 of rows ({'postcode': 'geo_postcode', 'postcode_district': 'geo_postcode_district', 'state': 'geo_state'}).

## Descriptive area-level slope (sanity check only, not a result)

Postcode x calendar year means of ln annual rent (bond records) and ln price (VG sales, first sale per property in the year not imposed), 2021-2025 (both sides complete), houses = bond type H vs non-strata sales, flats = bond type F vs strata sales; cells need 20+ records per side; no hedonic adjustment, no trim. OLS of mean ln rent on mean ln price; split-half IV uses record-level halves (x_half) on both sides, A instrumented by B.

| type | comparison | N postcode-years | FE cells | OLS beta_f | split-half IV beta_f | split-half IV beta_r | product |
|---|---|---:|---:|---:|---:|---:|---:|
| house | postcodes, within 3-digit district x year | 2,304 | 369 | 0.404 | 0.417 | 1.560 | 0.651 |
| house | postcodes, year effects only | 2,346 | 5 | 0.480 | 0.482 | 1.885 | 0.909 |
| flat | postcodes, within 3-digit district x year | 1,408 | 248 | 0.364 | 0.382 | 1.098 | 0.420 |
| flat | postcodes, year effects only | 1,478 | 5 | 0.582 | 0.589 | 1.275 | 0.752 |

Comparison with the PROTOCOL_V2 ledger (`results/ledger/anz_area_nsw.csv`): the bond split-half rows there use DCJ postcode sale medians (strata / non-strata) with t-4 price instruments, postcode x type x quarter cells, within 3-digit district x quarter. Relevant rows:

| controls | comparison | estimator | beta_f | beta_r | product | N | notes (start) |
|---|---|---|---:|---:|---:|---:|---|
| C0 | postcodes within 3-digit district x quarter (x type) | 2SLS both ways (forward and reverse) | 0.364 | 1.446 | 0.527 | 11,139 | SE_f 0.028, SE_r 0.102; first stage fwd 0.85, rev 0.88; FE cells 1952; |
| C0 | postcodes within 3-digit district x quarter (x type) | OLS both ways on the IV sample | 0.316 | 1.272 | 0.402 | 11,139 | OLS product = squared within correlation of observed levels; all dwell |
| C0 | postcodes within 3-digit district x quarter (x type) | 2SLS both ways (forward and reverse) | 0.468 | 1.333 | 0.624 | 15,120 | SE_f 0.022, SE_r 0.071; first stage fwd 0.81, rev 0.86; FE cells 2989; |
| C0 | postcodes within 3-digit district x quarter (x type) | OLS both ways on the IV sample | 0.409 | 1.137 | 0.465 | 15,120 | OLS product = squared within correlation of observed levels; flats and |
| C0 | postcodes within 3-digit district x quarter (x type) | 2SLS both ways (forward and reverse) | 0.495 | 1.459 | 0.722 | 9,790 | SE_f 0.025, SE_r 0.071; first stage fwd 0.89, rev 0.84; FE cells 1888; |
| C0 | postcodes within 3-digit district x quarter (x type) | OLS both ways on the IV sample | 0.456 | 1.228 | 0.559 | 9,790 | OLS product = squared within correlation of observed levels; houses (n |
| C0 | postcodes within 3-digit district x quarter (x type) | 2SLS both ways (forward and reverse) | 0.425 | 1.018 | 0.432 | 5,292 | SE_f 0.040, SE_r 0.108; first stage fwd 0.64, rev 0.88; FE cells 1102; |
| C0 | postcodes within 3-digit district x quarter (x type) | OLS both ways on the IV sample | 0.338 | 0.898 | 0.304 | 5,292 | OLS product = squared within correlation of observed levels; flats/uni |
| C1 | postcodes within 3-digit district x quarter (x type) | 2SLS both ways (forward and reverse) | 0.454 | 1.731 | 0.786 | 7,180 | SE_f 0.019, SE_r 0.084; first stage fwd 0.92, rev 0.87; FE cells 1637; |
| C1 | postcodes within 3-digit district x quarter (x type) | OLS both ways on the IV sample | 0.421 | 1.527 | 0.643 | 7,180 | OLS product = squared within correlation of observed levels; houses, 3 |
| C1 | postcodes within 3-digit district x quarter (x type) | 2SLS both ways (forward and reverse) | 0.408 | 0.944 | 0.385 | 4,931 | SE_f 0.062, SE_r 0.098; first stage fwd 0.63, rev 0.90; FE cells 1035; |
| C1 | postcodes within 3-digit district x quarter (x type) | OLS both ways on the IV sample | 0.317 | 0.839 | 0.266 | 4,931 | OLS product = squared within correlation of observed levels; flats, 2- |
| C2 | postcodes within 3-digit district x quarter (x type) | 2SLS both ways (forward and reverse) | 0.471 | 1.744 | 0.822 | 8,165 | SE_f 0.019, SE_r 0.067; first stage fwd 0.90, rev 0.87; FE cells 1706; |
| C2 | postcodes within 3-digit district x quarter (x type) | OLS both ways on the IV sample | 0.438 | 1.523 | 0.667 | 8,165 | OLS product = squared within correlation of observed levels; houses, b |
| C2 | postcodes within 3-digit district x quarter (x type) | 2SLS both ways (forward and reverse) | 0.415 | 0.962 | 0.399 | 4,963 | SE_f 0.060, SE_r 0.102; first stage fwd 0.63, rev 0.90; FE cells 1040; |
| C2 | postcodes within 3-digit district x quarter (x type) | OLS both ways on the IV sample | 0.325 | 0.847 | 0.275 | 4,963 | OLS product = squared within correlation of observed levels; flats, be |

Reading (sanity only): within 3-digit district the record-based slopes (houses OLS 0.40, split-half IV 0.42, product 0.65; flats 0.36 / 0.38 / 0.42) sit close to the ledger's C0 type rows on DCJ medians (houses OLS 0.46, IV 0.50, product 0.72; flats 0.34 / 0.43 / 0.43). Differences are expected: annual record means instead of quarterly medians, all-bedroom rents, VG records instead of DCJ medians, and price split halves instead of t-4 lags.

## Problems

- Objects: per SPEC 11.16 every record is its own object (object_id = obs_id), so engine E3 area means and halves use all records; x_half (crc32(obs_id) mod 2) is the record-level random half. Repeat sales remain identifiable through x_property_id; rent cells through x_cell_id. Same-object pairs are impossible by construction.
- Types do not match exactly across sides: strata includes townhouses and villas; bond type T (terrace/townhouse/semi) is set to other, so house rows compare Torrens houses with detached-house bonds and flat rows compare all strata lots with flat/unit bonds.
- No size on the price side (no floor area or bedrooms in VG data); land area only for non-strata lots. Rent side has bedrooms only. C1 is therefore asymmetric (bedrooms on rents, nothing on prices), as in the PROTOCOL_V2 build.
- Bond records begin 2021-01 and end 2026-10-31 (October 2026 added in adapter 1.1; 2026Q4 holds October only); common coverage 2021-2026. Bonds before 2021 need an email request (Data_Access_Blockers).
- No CPI file std/cpi/AUS.csv: value_real is null (within-period estimands do not need it).
- Bands: no ring/LGA level can be attached from postcodes, so B3 is empty; B1 postcode, B2 3-digit district, B4 state.

## Open decisions

- Decided (SPEC 11.16-11.17): records are their own objects; identical bond rows are kept and counted.
- Whether bond type T (terrace/townhouse/semi) should count as house (Torrens semis) or be split; set to other.
- Whether to add the DCJ postcode/LGA median tables as a second, area-record file (they extend prices to 2017 and give LGA and ring levels); not included in this micro file.
