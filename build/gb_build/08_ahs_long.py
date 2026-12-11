"""US American Housing Survey: extract the national public-use files 1985-2023 into one unit x wave table.

Paper: input to Section 6 (US contract rents), Section 7 (US costs) and Section 8 (BEA rule, property tax).
Port of intl/us_ahs/01_extract.py (unchanged rules). The PUF zips are read in memory; nothing is unzipped to disk.

Input : RAW/us_census_ahs/raw/<year>/AHS <year> National PUF*CSV.zip, biennial 1985-2013 and 2015-2023 (Census/HUD).
Output: replication/output/derived/ahs_long.parquet (one row per unit x wave, the variables listed below as strings).
"""
import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from config import RAW, DERIVED
import glob
import zipfile

import pandas as pd

SRC = RAW / 'us_census_ahs' / 'raw'
OUT = DERIVED / 'ahs_long.parquet'
# 1985-2013 frame and 2015-2023 frame use different variable names
OLD = ['CONTROL', 'TENURE', 'RENT', 'VALUE', 'SMSA', 'CMSA', 'REGION', 'DIVISION', 'METRO', 'METRO3', 'NUNITS', 'TYPE',
       'ROOMS', 'BEDRMS', 'BATHS', 'HALFB', 'BUILT', 'UNITSF', 'CONDO', 'HHMOVE', 'ISTATUS', 'STATUS', 'SAMEHH',
       'RCNTRL', 'SUBRNT', 'PROJ', 'WEIGHT', 'PWT', 'JVALU', 'JRENT', 'JENURE', 'LOT']
NEW = ['CONTROL', 'TENURE', 'RENT', 'MARKETVAL', 'OMB13CBSA', 'DIVISION', 'UNITSIZE', 'BLD', 'TOTROOMS', 'BEDROOMS',
       'BATHROOMS', 'YRBUILT', 'CONDO', 'HHMOVE', 'INTSTATUS', 'WEIGHT', 'HUDSUB', 'RENTSUB', 'RENTCNTRL',
       'JMARKETVAL', 'JRENT', 'JTENURE', 'JHHMOVE', 'LOTSIZE']
clean = lambda c: c.replace("'", '').replace('"', '')

frames = []
for y in list(range(1985, 2014, 2)) + list(range(2015, 2024, 2)):
    zs = glob.glob(f'{SRC}/{y}/AHS {y} National PUF*Flat CSV.zip') or glob.glob(f'{SRC}/{y}/AHS {y} National PUF*CSV.zip')
    z = zipfile.ZipFile(zs[0])
    big = max((n for n in z.namelist() if n.lower().endswith('.csv')), key=lambda n: z.getinfo(n).file_size)
    with z.open(big) as f:
        hdr = [clean(c) for c in f.readline().decode().strip().split(',')]
    want = set(c for c in (OLD if y < 2015 else NEW) if c in hdr)
    with z.open(big) as f:   # in chunks: some national files are wide (1,000+ columns) and memory is shared
        d = pd.concat(pd.read_csv(f, usecols=lambda c: clean(c) in want, dtype=str, chunksize=20000), ignore_index=True)
    d.columns = [clean(c) for c in d.columns]
    for c in d.columns:
        d[c] = d[c].str.replace("'", '', regex=False).str.strip()
    d['YEAR'] = y
    d['FRAME'] = '1985-2013' if y < 2015 else '2015-2023'
    print(y, big, d.shape, flush=True)
    frames.append(d)
df = pd.concat(frames, ignore_index=True)
df.to_parquet(OUT, index=False)
print(df.shape, '->', OUT)
