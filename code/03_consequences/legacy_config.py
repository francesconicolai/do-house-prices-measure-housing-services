"""Paths and constants shared by every script in the replication package.

"What Rent Can't Buy", Francesco Nicolai and Simona Risteska.

Set the environment variables below to point the package at another machine's copies of the data. Defaults are the
authors' locations. Every script imports this module; no other file holds an absolute path.

  WRCB_RAW     raw sources, one folder per dataset (see DATA.md)
  WRCB_LINK    the Zoopla x Land Registry listing linkage (see LINKING.md)
  WRCB_BUILT   built analysis files written by code/01_build
  WRCB_EPC_BULK  folder of the EPC register bulk files certificates-<year>.csv (default RAW/gb_epc_bulk)
"""
import os
from pathlib import Path

CODE = Path(__file__).resolve().parent
ROOT = CODE.parent                      # replication/
PROJECT = ROOT.parent                   # project folder (original scripts and results, used only for checks)
OUT = ROOT / 'output'
RESULTS = OUT / 'results'
FIGURES = OUT / 'figures'
TABLES = OUT / 'tables'
LOGS = OUT / 'logs'
DERIVED = OUT / 'derived'               # intermediate files built by code/01_build (AHS, Taiwan, Iceland)
LOOKUPS = CODE / 'lookups'              # small open lookup tables shipped with the package
for _p in (RESULTS, FIGURES, TABLES, LOGS, DERIVED):
    _p.mkdir(parents=True, exist_ok=True)

RAW = Path(os.environ.get('WRCB_RAW', 'D:/Housing Data'))
LINK = Path(os.environ.get('WRCB_LINK', 'D:/Housing Analysis/LISTING_TRANSACTION_MECHANISMS_20261031'))
BUILT = Path(os.environ.get('WRCB_BUILT', 'D:/Housing Analysis/HOUSING_YIELDS_20261104/data'))

# Land Registry Price Paid Data, address-keyed, with the direct UPRN where the linkage found one
PPD = LINK / 'linkage' / 'ppd_address_transactions.parquet'

# The 365-day letting-sale pairs with the extended previous- and next-sale instruments (built by 01_build)
PAIRS = BUILT / 'q1_pairs_365_ext.parquet'
PREV, PREV_YEAR, NEXT, NEXT_YEAR = 'lprev_x', 'prev_x_year', 'lnext_x', 'next_x_year'

# Hedonic controls of the main estimate (Section 4.2 of the paper)
CTRL = ('np.log(fa) + C(bedrooms) + C(bathrooms) + C(receptions) + C(floor_g) + C(ageband) + sap'
        ' + C(built_form) + C(property_type)')

SEED = 20261115
