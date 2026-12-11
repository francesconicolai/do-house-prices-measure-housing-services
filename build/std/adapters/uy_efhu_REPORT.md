# Adapter report: uy_efhu (15 November 2026, adapter v1.0 (2026-11-15))

Adapter `std/adapters/uy_efhu.py`, config `std/configs/uy_efhu.json`, registry `data_registry/uy_efhu.yaml`.
Records `D:/Housing Analysis/STD_20261114/records/uy_efhu.parquet` (9,311 rows, sha256 8439785219c4...), meta `uy_efhu_meta.json`. Validated with `common.validate_records`: errors [].

## Source

| File | member | bytes | sha256 |
|---|---|---:|---|
| D:\Housing Data\uy_bcu_efhu_20261115\raw\2012\microdatos.zip | MICRODATOS/ECH_EFHU1_2012.dta | 8,087,819 | 7596f4b0331111c2491c265028d5d28ad94580321151d89119141543e5660d3a |

Read in memory with pandas.read_stata (no file executed). Hash matches MANIFEST_20261115.tsv in the source folder (verified by the user).

## Definitions

- Rent: d8_3 x 12 (pesos). For owners INE records the estimated rent of the dwelling (dictionary: "Monto del alquiler (efectivamente pagado o estimado)"); d8_3 equals INE's imputed-rent field ht13 (valor locativo) in every owner row, so the owner rent is the rent value INE uses in household income. Concept owner_hypothetical. Tenants (d8_1 = 5): rent paid, concept tenant_reported, rent-only.
- Price: MF6 x 20. MF6 asks "En cuanto cree que podria vender hoy esta vivienda?" in US dollars and, when ownership is shared, only the household's share; peso answers were divided by 20 by the interviewer. Concept self_report; x_value_usd keeps the dollar answer. The conversion is a constant and drops out of every within-cell slope.
- Ownership share: no variable records it (financial module mf0-mf28, ECH tenure d8_1). Main owner records are restricted to owners of dwelling and land (d8_1 1-2) in single-household dwellings (c6 = 1), the closest observable proxy for full owners. Dropped and counted: building-only owners (d8_1 3-4), owners in dwellings with more than one household.
- Type: c1 1 casa -> house; 2-4 apartments (in a complex, high-rise, one-storey building) -> flat; 5 local not built as a dwelling -> other.
- Traits: rooms d9 (capped at 8), bedrooms d10, bathrooms d14 (capped at 3), wall, roof and floor materials c2-c4, count of the 12 reported defects c5_1-c5_12 (capped at 6), irregular settlement d8_4, locality class (ECH region: Montevideo, interior 5,000+, interior under 5,000, rural). No floor area exists in the ECH.
- Dates: first day of the interview month; periods 2012Q4 (October-December 2012) and 2013Q1 (January 2013).
- Geography: department (dpto, 19), census section within department (dpto + secc), national. Census segment (dpto + secc + segm) is carried as psu and cluster. locagr is blank for most households and is not used.
- Weights: pesos_mf (EFHU expansion factor), in weight; engine v1 estimates are unweighted, as for every survey.

## Records at each filter step

| step | count |
|---|---:|
| person rows in the file | 24,847 |
| households (nper 1, one row per dwelling household) | 9,156 |
| owner households (d8_1 1-4) | 5,410 |
| tenant households (d8_1 5) | 1,662 |
| owners of dwelling and land (d8_1 1-2) | 4,774 |
| owners of dwelling and land in single-household dwellings (main owner sample) | 4,723 |
| main owners with rent d8_3 > 0 | 4,500 |
| main owners with value MF6 > 0 (not no-sabe, not all-9) | 3,179 |
| main owners with both (same-dwelling pairs before engine trims) | 3,056 |

## Dropped by reason

- exact duplicate raw rows (SPEC 10.7): 0
- households neither owner nor tenant (occupants d8_1 6-9; no rent concept): 2,084
- owner households: building only, land not owned (d8_1 3-4; MF6 may exclude the land): 636
- owner households in a dwelling shared by several households (c6 > 1; ownership share not recorded): 51
- owner rent record: d8_3 zero or missing: 223
- owner value record: MF6 zero, missing, no sabe (mf6_1 = 1) or all-9 code: 1,544
- tenant rent record: d8_3 zero or missing: 30
- tenant MF6 positive answers not used (MF6 is addressed to owners; no tenant price records): 4
- duplicate obs_id after harmonisation: 0

## Rows by side, concept, type and period

| side | concept | type | period | rows |
|---|---|---|---|---:|
| price | self_report | flat | 2012Q4 | 702 |
| price | self_report | flat | 2013Q1 | 92 |
| price | self_report | house | 2012Q4 | 2,122 |
| price | self_report | house | 2013Q1 | 262 |
| price | self_report | other | 2012Q4 | 1 |
| rent | owner_hypothetical | flat | 2012Q4 | 1,054 |
| rent | owner_hypothetical | flat | 2013Q1 | 131 |
| rent | owner_hypothetical | house | 2012Q4 | 2,969 |
| rent | owner_hypothetical | house | 2013Q1 | 345 |
| rent | owner_hypothetical | other | 2012Q4 | 1 |
| rent | tenant_reported | flat | 2012Q4 | 619 |
| rent | tenant_reported | flat | 2013Q1 | 72 |
| rent | tenant_reported | house | 2012Q4 | 851 |
| rent | tenant_reported | house | 2013Q1 | 89 |
| rent | tenant_reported | other | 2012Q4 | 1 |

## Same-dwelling pairs and instruments

- Owner pairs (rent and value of the same dwelling, same interview): 3,056; by type {'house': 2262, 'flat': 793, 'other': 1}.
- Sections with pairs: 43; departments: 19; census segments (clusters): 423.
- Instruments: none. One interview per dwelling, no second value or rent of the same dwelling, no recalled purchase price in the EFHU module. E1 and the reverse slope are OLS only; E3 uses split halves of dwellings at area level.
- Heaping: MF6 multiples of US$10,000 0.74; owner rents multiples of 1,000 pesos a month 0.90.

## Descriptive slope (sanity check only, not a result)

OLS of ln annual rent on ln value, owner pairs, no trim, no controls:

| comparison | slope | N |
|---|---:|---:|
| within census section x quarter | 0.421 | 3,053 |
| within department x quarter | 0.451 | 3,056 |
| within quarter (national) | 0.518 | 3,056 |

Median annual rent / value ratio of owner pairs: 0.084.

## Problems and judgement calls

- No ownership-share variable: the restriction to dwelling-and-land owners in single-household dwellings is a proxy; residual shared ownership (co-owners outside the household) cannot be detected.
- The wiki acquisition note reports 1,216 owner households with positive MF6 and D8_3 in a basic check; this adapter finds more owner households with both (see the filter table). The difference has not been traced (the earlier check may have used labelled tenure values or another subset); the counts here come from the numeric codes in the dictionary.
- Single cross-section: no instrument for either side, so measurement error in self-reported values and rents is not corrected (E1 OLS only).
- Department populations are not on disk (INE census tables): departments take B4 by role; no B1-B3 band; see std/geo/NEEDS_USER_POP.md.
- Values in US dollars converted at the questionnaire constant; value_real null (no CPI file for Uruguay).
