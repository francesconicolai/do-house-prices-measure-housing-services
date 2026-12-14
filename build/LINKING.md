# How the data are linked

"Do House Prices and Rents Measure the Same Housing Services?", Francesco Nicolai and Simona Risteska.

The paper's main estimate compares the rent and the price of the same home. This file explains how a rental listing, a
sale and the home's characteristics are attached to one dwelling in England and Wales. It also explains how the
comparison datasets in other countries define "the same home". The code is in `build/gb_build/`. Its steps are described
in `build/gb_build/NOTES.md`.

## 1. England and Wales: one dwelling, three sources

| Source | Unit | Key used |
|---|---|---|
| Zoopla rental and sale listings, 2009 to mid-2021 (CDRC/UBDC release) | listing record | address, resolved to a UPRN |
| HM Land Registry Price Paid Data, 1995 to 2026 | registered sale (deed) | address, and the UBDC PPD-UPRN lookup (to 2021) |
| Energy Performance Certificates, 2008 to 2026 | certificate | UPRN (UBDC EPC-UPRN lookup) |

The Unique Property Reference Number (UPRN) is the national identifier of an addressable dwelling. It ties the three
sources together.

### 1.1 Listing to dwelling

Each Zoopla record is resolved to a dwelling by the frozen listing linkage of 31 October 2026
(`LINK/linkage/full_v1/listing_linkage.parquet`; rules in `LINK/linkage/LINKAGE_FROZEN_PLAN.txt`). The rules are
strict by design.

- A home is identified only by agreement of the original postcode, street, primary building and unit, or by an
  independently verified historical dwelling UPRN. A parent UPRN, which identifies a building, never counts as a
  dwelling match.
- Geographic proximity, price and timing never identify a home. There are no house-number-only fuzzy joins, and unit
  identifiers are kept as written ("2A" and "Flat B" are not coerced to integers).
- A flat needs unit evidence on both records. A listing without a flat number cannot be assigned to the only flat that
  sold nearby.
- A Zoopla property ID carries a UPRN to the property's other listings only when its address evidence is consistent
  across relistings. More than one eligible candidate leaves the record ambiguous and unlinked.

Under these rules 74 percent of house rental listings and 15 percent of flat rental listings link to a UPRN. The low
flat rate reflects missing unit numbers in listing addresses, not false matches. The paper's samples use only linked
records.

### 1.2 Characteristics

Each linked listing takes the dwelling's characteristics (floor area, construction age band, built form, floor level,
SAP energy rating, property type) from the EPC certificate of the same UPRN nearest in time to the listing. Bedrooms,
bathrooms and receptions come from the listing. Postcodes map to postcode sector, local authority and LSOA through the
ONS postcode directory (`housing_postcode_geography.parquet`).

### 1.3 Sales

Land Registry sales attach to the UPRN through the UBDC PPD-UPRN lookup, which runs to 2021, and through the Land
Registry address key, which carries later resales of the same address up to May 2026. Only category A sales are used
(standard-price sales to private individuals), with prices between 20,000 and 10 million pounds.

### 1.4 Letting-sale pairs

A pair is a rental listing and a category A sale of the same UPRN:

1. Take the first record of each letting (one row per UPRN and Zoopla listing ID), with floor area between 15 and 1,000
   square metres and annual asking rent between 2,000 and 500,000 pounds.
2. Match it to the nearest-in-time sale of the same UPRN within 365 days (730 days in robustness), and keep one letting
   per sale.
3. Drop the top and bottom 1 percent of the rent-to-price ratio.

This gives 175,282 pairs within 365 days (122,132 houses, 24,455 flats, and other types) on 173,266 dwellings
(`BUILT/q1_same_lr.parquet`).

### 1.5 Instruments

A sale price contains transitory noise, which attenuates a regression of rent on price. Each pair therefore carries
another sale of the same home as an instrument:

- previous sale (`lprev_x`): the latest category A sale of the UPRN more than 365 days before both the letting and the
  pair sale, from the full Land Registry record since 1995;
- next sale (`lnext_x`): the first category A sale more than 365 days after both, found through the address key, so
  resales up to May 2026 count.

The year of the instrument sale enters as fixed effects. These columns are added in `BUILT/q1_pairs_365_ext.parquet`,
the file every GB analysis reads (`config.PAIRS`).

### 1.6 Full sample and owner stock

The full-sample columns of the main table use the first letting of each rented home that has two Land Registry sales
(`BUILT/r_full_A.parquet`). The regressor is the sale nearest the letting, and the instrument is another sale at least a
year away from it. The owner-occupied stock is the latest EPC certificate per UPRN lodged in 2012 to 2019 with
owner-occupied tenure (`BUILT/ms_stock.parquet`). It is used to reweight estimates to owner homes and for the national
accounts translation.

### 1.7 Council tax bands (approximation)

Address-level bands are not published in bulk. Each home's band is approximated by deflating its sale price to the
valuation date (1 April 1991 in England, 1 April 2003 in Wales) with the local authority's UK House Price Index. The
approximation is validated against Valuation Office Agency band counts by LSOA (CTSOP 1.1).

## 2. Other datasets

The paper's comparison datasets use the closest link their sources allow. `code/06_international/DATASETS_BY_TIER.md`
lists the link for every dataset.

| Dataset | What "the same home" means | Instrument |
|---|---|---|
| US American Housing Survey, 1985-2023 | the same housing unit (CONTROL number within the frame), rented in some waves and owner-occupied in others; rent and value come from different waves and usually different households | value reported in another owner wave |
| New York City (asking rents x DOF sales) | the same unit | previous sale |
| Taiwan (actual-price registration) | the same unit in the lease and sale registers | another sale of the unit |
| Singapore HDB | the same block and flat type (different flats of one type in one block) | another resale in the block |
| Portugal, San Francisco, Ireland | small areas (parishes, blocks, local areas), not homes | lagged area medians |
| Surveys (Tier 2) | the same household's report of value and rent | a split-sample or panel report |
| Area aggregates (Tier 3) | area medians of rents and prices | lagged or split-half area values |

Rent concepts differ: asking rents in England and Wales and New York, registered contract rents in Taiwan and
Singapore, tenant-reported rents in the AHS. The paper reports each estimate with its concept.
