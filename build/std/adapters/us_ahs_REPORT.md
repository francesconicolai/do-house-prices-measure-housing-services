# Adapter report: us_ahs (14 November 2026, adapter v1.0.1, SPEC 10.10)

Adapter `std/adapters/us_ahs.py` (version 1.0.1), config `std/configs/us_ahs.json`.
Records `D:/Housing Analysis/STD_20261114/records/us_ahs.parquet` (927,042 rows, sha256 489947f5...91d76), meta `us_ahs_meta.json` (bytes and SHA-256 of the 24 PUF zips and the CPI file, row counts, drops).
Validated with `std/common.py` `validate_records`: no errors. `load_config` accepts the config.
Sanity check: `py std/adapters/us_ahs.py --sanity`.

**SPEC 10.10 (coordinator, v1.0.1).** The records are unchanged: the rebuild gives the same sha256. The config now states three rules.
- The main instrument is another wave of the same unit from a different household spell (`hh_spell`, explicit rule). `hh_spell_broad` is kept as robustness.
- The cluster is `geo_metro`. Unit-clustered SEs are reported alongside.
- The 1973-1983 interval-coded files and the 2015-2023 metro oversample are not used.

The sanity function now reports both SEs. The validation and the sanity run were repeated after the change.

## Sources
- National PUFs 1985-2013 (biennial) and 2015-2023: `D:/Housing Data/us_census_ahs/raw/<year>/AHS <year> National PUF*(Flat) CSV.zip`. These are the files used by `intl/us_ahs/01_extract.py`. The adapter reads them in memory.
- Metropolitan PUFs 2007, 2009, 2011 and 2013 (flat CSV). Zones come from `01b_extract_metro_zones.py`; zones are present in 2007-2011 only, and 2013 has only a shapefile without a unit link.
- CPI: `D:/Housing Data/us_bls_cpi_20261114/raw/cu.data.0.Current` (CUUR0000SA0 annual, 1997-2025). The 1985-1995 values are BLS published annual averages, entered in the adapter.
- Not used:
  - 1973-1983 national and 1974-2004 metropolitan files. Their VALUE is an interval code, not dollars, and they are separate frames.
  - 2015-2023 metropolitan files. They repeat national units in those metros plus an oversample, and were not deduplicated.

## Harmonisation
- Object: `object_level` = `survey_dwelling`, and the frame is part of the id. Pairs never cross frames.
  - National frames: `N8513:CONTROL` (1985-2013) and `N1523:CONTROL` (2015-2023).
  - Metropolitan frame: `M0713:SMSA:CONTROL`. The metro files number CONTROL within each SMSA: 7,728 repeated CONTROLs in 2007 and 477 in 2009 across SMSAs. These first caused duplicate ids and were fixed this way.
- Rent: 12 x monthly contract RENT of occupied cash renters. Concept `tenant_reported`.
- Price: owner-reported VALUE (MARKETVAL from 2015). Concept `self_report`. Currency USD.
- Flags, kept on the rent rows rather than dropped:
  - `flag_public`: PROJ, or HUDSUB = 1.
  - `flag_subsidised`: SUBRNT, or HUDSUB = 2 or RENTSUB 1-7.
  - `flag_rent_control`: RCNTRL or RENTCNTRL.
  - `flag_social` = public or subsidised (66,369 rent rows). `flag_regulated` = rent control (11,481).
- Type: 1-unit structures -> `house`, 2+ units -> `flat`. Owner `flat` rows are condos and co-ops. `units_in_structure` keeps the 7 classes.
- Traits:
  - `floor_area_m2` = UNITSF x 0.0929. It is mostly single-family before 2015 and missing from 2015.
  - `rooms` and `bedrooms`.
  - `bathrooms`.
  - `built_year`: the bracket start year from 1997, null for 1985-1995. Raw codes are in `built_code`.
  - `condo`.
- Geography:
  - `geo_metro`: the identified SMSA/CBSA, else region x metro status (to 2013) or division x code (2015+), as in `ahs_v2_common.py`. This is also the default cluster.
  - `geo_zone`: 83,410 rows, 440 zone codes, from the 2007-2011 metro files.
  - `geo_division`: from 2011.
  - `geo_region` (4 regions) and `geo_nation`.
  - Bands are null because there are no `std/geo/us_ahs_*` files.
- Household spells:
  - `hh_spell`: the explicit-evidence rule from the 2026-11-14 repair. It is the preferred basis for different-household instruments.
  - `hh_spell_broad`: the 02_panel_beta.py rule.
- Time: `period` = survey year, and `date` = 1 January of that year.
- `weight`: WEIGHT, else WGT90GEO, else PWT. 18,740 rows with missing or zero weight are set to 1, which the validator requires.

## Rows by frame, side and wave (records)
- N8513 (1985-2013, 15 waves): 361,123 price rows (25.1k in 1985; 19.7k-28.4k a wave) and 200,028 rent rows (9.9k-19.6k a wave).
- N1523 (2015-2023, 5 waves): 134,646 price rows (23.9k-28.8k a wave) and 97,001 rent rows (17.2k-21.3k a wave).
- M0713 (2007, 2009, 2011, 2013): 84,117 price rows (7,837 / 2,396 / 41,974 / 31,910) and 50,127 rent rows (3,498 / 1,346 / 26,359 / 18,924).
- Totals: price 579,886 (house 549,082, flat 30,804) and rent 347,156 (house 111,315, flat 235,841). Exact counts by wave are in the meta file.

## Dropped rows
From 1,298,070 household rows (1,112,799 national 1985-2023 and 185,271 metro):
- not an occupied interview: 169,560;
- mobile home, boat or other type, or units in structure missing: 55,709;
- occupied without cash rent: 17,005.

Rent rows:
- below USD 50 a month: 4,672;
- allocated: 27,028;
- top-coded: 6,012.

Value rows:
- missing: 214;
- below USD 5,000: 3,010;
- allocated: 72,900;
- top-coded: 14,918.

The thresholds and the allocation and top-code rules follow the V2 build. Values for 1985-1995 carry no allocation flag.

## Same-object pairs and instruments
- Pairs are rent wave x value wave of the same unit in different waves with the same units-in-structure class. This sample uses standard lets and 1/99 log trims by side and year.
- There are 182,403 pairs from 17,056 units: N8513 172,100, N1523 10,303, M0713 0. No metro unit is both rented and owned within the frame, so the metro frame serves zone-level E3 only.
- The SPEC 365-day window cannot apply, because rent and value never come from the same wave (minimum gap 2 years). The config sets `pair_window_days` to null and describes the rule in `notes`.
- Instruments:
  - 170,493 pairs have another owner wave (value instrument).
  - 148,914 pairs have another renter wave (rent instrument).
  - 138,873 pairs have both.
  - 79,168 pairs have both from a different household spell.

## Descriptive sanity slope (not a result)
Method: OLS of ln annual rent on ln owner value within the cell x rent year x value year, C0, SE clustered by unit.

| Sample | slope | SE unit | SE metro (clusters) | N pairs |
|---|---|---|---|---|
| All pairs, metro x years | 0.319 | 0.006 | 0.014 (228) | 175,157 |
| All pairs, region x years | 0.384 | 0.006 | 0.014 (232) | 182,403 |
| Pairs with both different-household instruments (main instrument sample), metro x years | 0.323 | 0.009 | 0.016 (191) | 71,448 |
| N8513 only | 0.308 | 0.006 | 0.014 (195) | 164,896 |
| N1523 only | 0.484 | 0.013 | 0.023 (33) | 10,261 |

**Comparison with `results/ledger/us_ahs.csv`.**
- The ledger headline is the C2 both-way IV with different-household instruments, metro x rent year x value year: beta_f 0.479, beta_r 0.751, product 0.360, N 74,229.
- The ledger's C0 OLS on that IV sample is 0.316 (N 74,229). The comparable sanity row here is 0.323 on 71,448 pairs.
- Reasons the samples differ:
  - spells here use the explicit-evidence rule; the ledger's headline used the broad rule (its explicit-spell C0 OLS is 0.322 on 71,568);
  - flagged rents are excluded here before trimming;
  - pairs here are counted after singleton cells are dropped.
- The ledger region rows (C0 OLS 0.374) and the 1985-2013 frame rows match the sanity slopes in the same way. The 2015-2023 OLS here (0.484 on all pairs) exceeds the ledger 0.411, which uses the much smaller C2 IV sample (N 355).
- The wiki figure of 183,072 is the v1 README OLS pair count, not a ledger N (already recorded in Document_Consistency). This build gives 182,403 standard-let pairs.

## Problems
1. No B1 or B2 geography except AHS zones, and zones exist only in the 2007-2011 metro frame, which has no tenure switchers. E1 within B1 is impossible; the finest usable comparison is metro (B3).
2. Rent and value of a unit always come from different waves, often 10+ years apart. The engine needs the AHS pair rule in the config notes, not the 365-day window.
3. The 1985-1995 values may include allocated amounts. `built_year` is missing for 1985-1995, and floor area is missing from 2015.
4. Zero weights are set to 1. Weighted estimands should check `weight` against the raw files.
5. The 1985-1995 CPI values were entered by hand. Real values only matter across periods.

## Decisions for the user
- Settled by SPEC 10.10:
  - the cluster is metro, with unit SEs alongside;
  - the main instrument is a different-household other wave (`hh_spell`);
  - no 1973-83 files and no 2015-23 metro oversample in v1.
- Open: whether a later version adds those two sources. The 1973-83 files would need interval midpoints; the oversample would need deduplicating against the national units.
- Note on clusters: the 2015-2023 frame has only 33 metro clusters, below the 100-cluster floor in SPEC 10.2. Frame-specific rows need unit-clustered SEs.
