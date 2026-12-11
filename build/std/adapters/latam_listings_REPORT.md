# latam_listings adapter report (v1.2, 2026-11-14)

This adapter covers Argentina only, as registered in `data_registry/latam_listings.yaml`. The ledger family `results/ledger/latam_listings.csv` covers 17 Latin American countries (Brazil FipeZAP, Sao Paulo ITBI x Aptologia, Chile Aguila and Aptologia, Peru, Paraguay, TuLugar city medians for 17 countries). The other countries are not registered or adapted here and need their own registry entries.

The records follow the area-record standard in `std/AREA_FORMAT.md` (SPEC section 11), including the SPEC 11 fields.
- Records: `D:/Housing Analysis/STD_20261114/records/latam_listings.parquet` (sha256 4b6723673e0bb5c4f45b3b549f50a7fbc8aea45c2cec94bd588d55965f5568ca), meta file `latam_listings_meta.json`.
- Code: `std/adapters/latam_listings.py`. Config: `std/configs/latam_listings.json`.
- `validate_records` passes with no errors.

## Sources
| file | bytes | sha256 |
|---|---|---|
| RP041/ar-alquiler-por-barrio-2026-11.csv (Aptologia, CC BY 4.0) | 682,631 | 3b86ce3637742fd7c560c7324cd5a8b8fa2695e3f5d86abc9ca789c294246459 |
| RP041/openapi.json (fields, licence) | 4,325 | f42d59991f8b4fd4960a594caac15234e6539950f173012b785db03448e29fc4 |
| RP038/tulugar-snapshot-argentina.csv (TuLugar, USD) | 99,809 | 1e5835a5f19674707bfe92a54a409605b6f0cfb5106e314e51b2d490bc8f632f |

The files are under `D:/Housing Data/worldwide_rent_price_20261113/raw/`. Both are snapshots of 2026-11-13.

## Record construction (AREA_FORMAT)
- **Common fields.** Every row has:
  - object_level 'area', concept 'asking' on both sides, statistic 'median';
  - value_nominal = the published median, with monthly rents multiplied by 12;
  - value_log = value_log_median = ln(value_nominal), and value_log_mean null;
  - n_underlying = listings (Aptologia avisos, TuLugar active listings by side), n_kind 'listings', weight = n_underlying;
  - period 2026Q4, period_kind 'edition'.
  - value_real is null (there is no std/cpi/ARG.csv), and half_A, half_B and se_log are null.
- **Sources.** source is 'aptologia' or 'tulugar'; the two are never pooled.
- **Segments.** Segments are 'house' (casa), 'flat' (departamento) and 'all' (todos, type null). Pairs are formed only within a segment (11.4).
- **Units of measure.** 'per_m2' rows (quality_adjustment 'per_m2') and 'per_dwelling' rows (total medians, 'none') are separate rows on both sides and are never mixed (11.7).
  - Deviation: the AREA_FORMAT obs_id has no unit field, so obs_id gets a '|<unit_of_measure>' suffix to stay unique.
- **Area levels.** area_level is 'zona' (object_id = geo_zona = 'ciudad | zona') or 'ciudad' (object_id = geo_ciudad); both are std/geo keys.
  - Aptologia rows with zona == ciudad hold the city's listings that have no zona. They are area_level 'ciudad' with concept_detail 'city remainder', x_city_remainder True and x_row_role 'other'. They are not whole-city medians.
  - TuLugar rows are city level. 414 of 1,195 cities are matched to an Aptologia ciudad by the name rule of `latam_common_v2.norm` (370 of them have a rent median). Unmatched cities get object_id 'tulugar:<slug>' and a null geo_ciudad.
  - geo_province comes from the std/geo parent of matched partidos; geo_national is 'AR'.
  - Bands: B2 is set on 0.877 of rows, B4 on 0.241 and B5 on all rows.
- **SPEC 11 fields.** These are set per source x area x segment x period.
  - Main unit: 'per_m2' when per-m2 rows exist on both sides, else 'per_dwelling'.
  - x_row_role:
    - 'main' for rows in the main unit;
    - 'per_dwelling_alt' for per-dwelling twins of a per-m2 pair;
    - 'other' for per-m2 rows without a per-m2 counterpart on the other side (most are zonas with sale listings only; also TuLugar sale per m2, since TuLugar publishes no rent per m2) and for city remainders.
  - x_main is True for role 'main' rows with Aptologia segment house or flat (11.6: tipo todos is a total where type cells exist), and for TuLugar main rows (segment 'all', since TuLugar has no type cells).
  - period_block 'all', flag_mixed_segment False, x_pair_segment = segment, flag_exclude_summary False.
  - tlag_* are null and x_lag_quarters is null, because this is one snapshot.
- **Extras:** x_city_remainder, x_log_p25, x_log_p75, x_median_area_m2, x_log_median_area_m2, x_name, x_snapshot, x_tulugar_slug and x_name_dup_rank.

## Currency check
Aptologia labels every row ARS. The implied ARS per USD against matched TuLugar cities is:

| measure | cities | median | interquartile range | minimum |
|---|---|---|---|---|
| sale per m2 | 392 | 1,854 | 1,565-2,820 | 702 |
| sale total | 412 | 1,620 | 1,357-2,267 | 203 |
| rent | 140 | 1,316 | 899-1,492 | 31 |

No city's typical ratio is near 1, so the sale medians are ARS (unlike the 2017-2020 Liotta grid, where Rosario, Cordoba and Mar del Plata sale prices were in USD). Values are kept as labelled. The low minima are single cities where the two sources describe different stock.

## Rows (16,321 in total)
| source | role | x_main | rows |
|---|---|---|---|
| aptologia | main | True | 1,223 |
| aptologia | main | False (segment all) | 1,006 |
| aptologia | per_dwelling_alt | False | 2,296 |
| aptologia | other | False | 8,593 |
| tulugar | main | True | 2,010 |
| tulugar | other | False | 1,193 |

By side, unit and level, Aptologia has 5,433 price per-dwelling, 5,128 price per-m2, 1,367 rent per-dwelling and 1,190 rent per-m2 rows (zona plus ciudad). TuLugar has 1,195 price per-dwelling, 1,193 price per-m2 and 815 rent per-dwelling rows. The full breakdown is in the meta file.

Area x period x segment cells with both sides:

| source | level | per_dwelling cells (areas) | per_m2 cells (areas) |
|---|---|---|---|
| aptologia | zona | 457 (221) | 418 (200) |
| aptologia | ciudad (remainders) | 855 (413) | 730 (351) |
| tulugar | ciudad | 815 (815) | none (no rent per m2) |

## Dropped rows
There are no exact duplicates.
- 482 Aptologia rows have no per-m2 median, so they have no per-m2 row (the per-dwelling row is kept).
- 380 TuLugar cities have no rent median and 2 have no sale median per m2.

## Instruments
| instrument | available | detail |
|---|---|---|
| split halves | no | only medians are published |
| other wave or time lag | no | one snapshot |
| cross-source (Aptologia vs TuLugar) | city level only | the portals overlap, so the noise is not independent |
| p25/p75 | yes | x_log_p25 and x_log_p75; same listings as the median |

## Sanity slope (AREA_FORMAT recipe, descriptive only, not a result)
The recipe uses zona rows of source aptologia, matched on object, segment and period, OLS with weight 1 and no trims.

| sample | comparison | beta_f | beta_r | product | N | areas | parent cells |
|---|---|---|---|---|---|---|---|
| per m2, x_main rows | within ciudad x period x segment | 0.509 | 0.851 | 0.434 | 164 | 146 | 20 |
| per m2, x_main rows | period x segment effects only | 0.645 | 0.658 | 0.424 | 218 | 191 | 2 |
| per dwelling, house and flat | within ciudad x period x segment | 0.661 | 0.889 | 0.587 | 179 | 160 | 24 |
| per dwelling, house and flat | period x segment effects only | 0.814 | 0.717 | 0.583 | 236 | 206 | 2 |

Ledger rows (Argentina, Aptologia zonas, WLS with harmonic listing weights and 1/99 trims):

| comparison | controls | beta_f | beta_r | product | N |
|---|---|---|---|---|---|
| zonas within ciudad | C0 | 0.740 | 1.016 | 0.751 | 156 |
| zonas within ciudad x type | C1 | 0.503 | 1.207 | 0.607 | 148 |
| zonas within ciudad x type, per m2 | C1 | 0.457 | 1.544 | 0.706 | |
| zonas across the country, type effects | C1 | 0.522 | 1.040 | 0.543 | 185 |

The forward slopes are of the same size (per m2: 0.51 here against 0.46 in the ledger). The reverse slopes are lower here because the recipe has no weights or trims. The ledger's city-level rows (Aptologia cities N 393; the Aptologia x TuLugar both-way IV on 161 matched cities) can be rebuilt from the ciudad rows.

## Deviations from AREA_FORMAT
- obs_id has a unit suffix.
- City remainders sit at area_level 'ciudad' but are not whole-city medians; they are marked with x_city_remainder and role 'other'.
- Extra x_ columns are appended after the SPEC 11 fields.

## Problems
- One cross-section, so neither E4 nor an independent rent instrument is possible.
- Rent listings are sparse: only 221 zonas have both sides.
- Zonas have no population, so there is no B1.
- The implied exchange rates differ by side, so cross-source levels are not comparable.
- The full TuLugar terms were not read. Any publication needs the Aptologia attribution link.

## Open decisions
- Whether the TuLugar rows stay here or move to a separately registered TuLugar entry.
- Whether to register the other 16 countries of the ledger family. Sao Paulo ITBI is the strongest candidate.
- Whether the Aptologia ciudad remainder rows should become x_main at city level. They are not whole-city medians.
