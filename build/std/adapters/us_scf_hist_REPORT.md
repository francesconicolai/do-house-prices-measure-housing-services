# Adapter report: us_scf_hist (15 November 2026, adapter v1.0 (2026-11-15))

Adapter `std/adapters/us_scf_hist.py`, config `std/configs/us_scf_hist.json`, registry `data_registry/us_scf_hist.yaml`. Records `D:/Housing Analysis/STD_20261114/records/us_scf_hist.parquet` (77,099 rows over five implicates; 10,411 in implicate 1), sha256 21d589fd0dbd... Validation errors: [].

## Sources and the income question by wave

| year | file | bytes | sha256 | X1730 wording | rent concept |
|---|---|---:|---|---|---|
| 1989 | scf89s.zip | 2,920,287 | 73603adf88a83c78... | How much gross income did ... (X1730, codebk89.txt) | landlord_reported (gross) |
| 1992 | scf92s.zip | 5,270,840 | ff47037df682f3c8... | How much gross income did ... (X1730, codebk92.txt) | landlord_reported (gross) |
| 1995 | scf95s.zip | 6,690,176 | 7cf5ed872335135d... | How much gross income did ... (X1730, codebk95.txt) | landlord_reported (gross) |
| 1998 | scf98s.zip | 7,109,677 | 256f9206be4c44c4... | How much gross income did ... (X1730, codebk98.txt) | landlord_reported (gross) |
| 2001 | scf01s.zip | 7,439,123 | 015a98ffc480eade... | How much gross income did ... (X1730, codebk2001.txt) | landlord_reported (gross) |
| 2004 | scf2004s.zip | 8,158,025 | 234c2f24689c762b... | How much gross income did ... (X1730, codebk2004.txt) | landlord_reported (gross) |
| 2007 | scf2007s.zip | 8,130,672 | 7542b6feb77fcecf... | How much gross income did ... (X1730, codebk2007.txt) | landlord_reported (gross) |
| 2010 | scf2010s.zip | 10,663,712 | 6b606052c345d477... | How much gross income did ... (X1730, codebk2010.txt) | landlord_reported (gross) |
| 2013 | scf2013s.zip | 10,904,941 | 4f723236077b3123... | How much net income did ... (X1730, codebk2013.txt) | landlord_net_income (net) |
| 2016 | scf2016s.zip | 11,405,252 | 79cff2a84b40fb1d... | How much net income did ... (X1730, codebk2016.txt) | landlord_net_income (net) |
| 2019 | scf2019s.zip | 10,676,360 | 09557c46bd5f7ab4... | How much net income did ... (X1730, codebk2019.txt) | landlord_net_income (net) |
| 2022 | scf2022s.zip | 8,856,125 | 409e6811df895766... | How much net income did ... (X1730, codebk2022.txt) | landlord_net_income (net) |
| 2025 | p25i6.dta | 221,016,795 | 38926275dfb8f00e... | How much net income did (you/your family) receive? (codebk2025.txt) | landlord_net_income (net) |

The 1989-2010 codebooks ask gross income from the property ("INCOME BEFORE ANY DEDUCTIONS FOR LOANS, TAXES, OR OTHER EXPENSES" printed under the question in 2007 and 2010; the 1989 and 1992 question texts say "gross income"); 2013-2025 ask net income. The two are separate concepts (SPEC 12.10).

## Records (implicate 1) by year, side and concept

| year | price self_report | rent landlord_reported | rent landlord_net_income |
|---|---:|---:|---:|
| 1989 | 598 | 285 | 0 |
| 1992 | 716 | 382 | 0 |
| 1995 | 632 | 298 | 0 |
| 1998 | 597 | 261 | 0 |
| 2001 | 461 | 199 | 0 |
| 2004 | 541 | 216 | 0 |
| 2007 | 640 | 211 | 0 |
| 2010 | 482 | 190 | 0 |
| 2013 | 511 | 0 | 198 |
| 2016 | 513 | 0 | 185 |
| 2019 | 606 | 0 | 222 |
| 2022 | 517 | 0 | 199 |
| 2025 | 543 | 0 | 208 |

## Records by type (implicate 1)

| X1703 type | price | rent |
|---|---:|---:|
| 40 one single-family house | 3,976 | 1,374 |
| 41 multiple single-family houses | 68 | 40 |
| 42 duplex to fourplex (public grouping) | 426 | 328 |
| 43 triplex | 9 | 8 |
| 44 fourplex | 24 | 18 |
| 45 five or more units (public grouping) | 832 | 557 |
| 46 apartment house, units unknown | 234 | 160 |
| 49 condominium or co-op | 1,788 | 569 |

## Dropped (implicate rows, all five implicates)

- grid property not a residential rental type (land, farm, vacation, commercial, other): 82,466
- no income received in the reference year (X1729 != 1): 21,346
- income received but amount zero or nothing (X1730 <= 0): 808
- value missing or zero: 5
- no income received in the reference year (X1829 != 1): 9,560
- income received but amount zero or nothing (X1830 <= 0): 326
- duplicate obs_id after harmonisation: 0

## Same-property pairs (implicate 1)

| concept | type | multi-property | pairs | median rent/value |
|---|---|---|---:|---:|
| landlord_net_income | flat | False | 189 | 0.035 |
| landlord_net_income | house | False | 535 | 0.035 |
| landlord_net_income | other | False | 117 | 0.040 |
| landlord_net_income | other | True | 171 | 0.040 |
| landlord_reported | flat | False | 380 | 0.065 |
| landlord_reported | house | False | 839 | 0.061 |
| landlord_reported | other | False | 237 | 0.074 |
| landlord_reported | other | True | 586 | 0.067 |

Instruments: none of the same property (each property observed once; no panel used). The recalled purchase price of purchased properties (x_acq_value, unindexed) is a robustness instrument only (SPEC 10.18).

## Descriptive slope (sanity check only, not a result)

OLS of ln annual income on ln value within year, implicate 1, single-property types (house, flat, 2-4 units), no trim:

| concept | type | slope | N |
|---|---|---:|---:|
| landlord_reported | house | 0.562 | 839 |
| landlord_reported | flat | 0.772 | 380 |
| landlord_reported | other | 0.686 | 237 |
| landlord_reported | all | 0.644 | 1,456 |
| landlord_net_income | house | 0.549 | 535 |
| landlord_net_income | flat | 0.863 | 189 |
| landlord_net_income | other | 0.519 | 117 |
| landlord_net_income | all | 0.647 | 841 |

## Problems and judgement calls

- The coordinator brief described SCF property income as net. The codebooks show gross income for 1989-2010 and net income for 2013-2025, so the 1989-2010 rows are a gross landlord-income concept (landlord_reported, comparable in kind to EFF and WAS landlord rents) and 2013-2025 rows are landlord_net_income, estimated only as separate concept rows.
- Gross income is the family's receipt in the previous calendar year and may reflect vacancy, part-year letting or a share of the property; it is scaled to the whole property by the ownership share. Properties without income or with zero income are excluded (selection).
- The public file groups unit counts (from 1995: 42 = 2-4 units, 45 = 5+); multi-unit buildings (41, 45, 46) are flagged x_multi_property and excluded from main rows (SPEC 10.22).
- No geography in the public file: all comparisons are within year (national x period), clustered by household; no B1-B4 band; E3 and E4 impossible.
- Single observation of each property: E1 is OLS only; the reverse slope is OLS; the recalled purchase price gives a robustness IV only.
- 1983 and 1986 files and the panels are not used in v1.
