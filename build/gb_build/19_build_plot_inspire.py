# Download HM Land Registry INSPIRE Index Polygons zips for the target LAs (plain sequential HTTPS GETs).
# Usage: py -I -X utf8 download_inspire.py <raw_dir>
#   <raw_dir> must be new or empty. Writes la_file_map.csv and download_log.json next to this script.
# Stops at once (no retry) if a file request lands on a sign-in page, an HTML page, or a 401/403.
# Other failures get at most one retry; two failed files in a row stop the run.
import csv, hashlib, json, re, sys, time, zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import urlparse
import requests

HERE = Path(__file__).resolve().parent
TARGETS = Path('D:/Housing Analysis/HOUSING_YIELDS_20261104/data/plot_target_las.csv')
BASE = 'https://use-land-property-data.service.gov.uk'
PAGE = BASE + '/datasets/inspire/download'
SKIP = {'LEEDS'}  # already downloaded on 2026-11-03
# Land Registry Price Paid district -> INSPIRE file name (checked against the download page below)
MAP = {
    'BIRMINGHAM': 'Birmingham_City_Council', 'COUNTY DURHAM': 'Durham_County_Council',
    'COVENTRY': 'Coventry_City_Council', 'LEICESTER': 'Leicester_City_Council',
    'STOKE-ON-TRENT': 'Stoke-on-Trent_City_Council', 'CORNWALL': 'Cornwall_Council',
    'LIVERPOOL': 'Liverpool_City_Council', 'SHEFFIELD': 'Sheffield_City_Council',
    'BRADFORD': 'City_of_Bradford_Metropolitan_District_Council', 'CHESHIRE EAST': 'Cheshire_East_Council',
    'SANDWELL': 'Sandwell_Metropolitan_Borough_Council', 'MANCHESTER': 'Manchester_City_Council',
    'CITY OF NOTTINGHAM': 'Nottingham_City_Council', 'WILTSHIRE': 'Wiltshire_Council',
    'MILTON KEYNES': 'Milton_Keynes_Council', 'WAKEFIELD': 'Wakefield_Metropolitan_District_Council',
    'DONCASTER': 'Doncaster_Metropolitan_Borough_Council', 'CITY OF DERBY': 'Derby_City_Council',
    'KIRKLEES': 'Kirklees_Council', 'NORTHUMBERLAND': 'Northumberland_County_Council',
    'BOLTON': 'Bolton_Metropolitan_Borough_Council', 'WIGAN': 'Wigan_Metropolitan_Borough_Council',
    'MEDWAY': 'Medway_Council', 'LUTON': 'Luton_Borough_Council', 'WREKIN': 'Telford_and_Wrekin_Council',
    'PORTSMOUTH': 'Portsmouth_City_Council', 'HILLINGDON': 'London_Borough_of_Hillingdon',
    'CITY OF KINGSTON UPON HULL': 'Hull_City_Council', 'SALFORD': 'Salford_City_Council',
    'CITY OF BRISTOL': 'Bristol_City_Council', 'SWINDON': 'Swindon_Borough_Council',
}
GML = 'Land_Registry_Cadastral_Parcels.gml'


class Stop(Exception):
    """Access condition changed (login, HTML page, 401/403): stop without retrying."""


def safe_members(z):
    for n in z.namelist():
        p = PurePosixPath(n.replace('\\', '/'))
        if p.is_absolute() or re.match(r'^[A-Za-z]:', n) or '..' in p.parts:
            raise ValueError(f'unsafe member path {n!r}')
    return z.namelist()


def check_zip(path):
    if not zipfile.is_zipfile(path):
        raise ValueError('not a zip file')
    with zipfile.ZipFile(path) as z:
        names = safe_members(z)
        if GML not in names:
            raise ValueError(f'{GML} missing; members {names}')
        bad = z.testzip()
        if bad is not None:
            raise ValueError(f'CRC error in {bad}')
        return {i.filename: i.file_size for i in z.infolist()}


def fetch(s, name, dest):
    url = f'{PAGE}/{name}.zip'
    with s.get(url, stream=True, allow_redirects=True, timeout=(30, 600)) as r:
        hops = [h.headers.get('location', '') for h in r.history]
        final = urlparse(r.url)
        ctype = r.headers.get('content-type', '')
        paths = [final.path] + [urlparse(u).path for u in hops]
        if (r.status_code in (401, 403) or 'text/html' in ctype
                or any(k in p.lower() for p in paths for k in ('sign-in', 'signin', 'login', 'terms', 'licence'))):
            raise Stop(f'{name}: status {r.status_code}, final {final.scheme}://{final.netloc}{final.path}, type {ctype}')
        r.raise_for_status()
        h = hashlib.sha256(); n = 0
        part = dest.with_suffix('.zip.part')
        with open(part, 'wb') as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk); h.update(chunk); n += len(chunk)
        clen = r.headers.get('content-length')
        if clen is not None and int(clen) != n:
            part.unlink(); raise IOError(f'short read {n} of {clen}')
    members = check_zip(part)
    part.replace(dest)
    return {'file': f'{name}.zip', 'url': url, 'redirect_host': final.netloc, 'n_redirects': len(hops),
            'bytes': n, 'sha256': h.hexdigest(), 'members': members, 'content_type': ctype,
            'utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}


def main(raw):
    raw = Path(raw)
    if raw.exists() and any(raw.iterdir()):
        sys.exit(f'{raw} is not empty')
    raw.mkdir(parents=True, exist_ok=True)
    districts = [r['district'] for r in csv.DictReader(open(TARGETS, encoding='utf-8'))]
    s = requests.Session()
    page = s.get(PAGE, timeout=60)
    page.raise_for_status()
    listed = set(re.findall(r'href="/datasets/inspire/download/([^"/]+)\.zip"', page.text))
    rows, todo = [], []
    for d in districts:
        f = MAP.get(d)
        status = 'skip (already downloaded)' if d in SKIP else ('listed' if f in listed else 'NOT MAPPED')
        rows.append({'district': d, 'inspire_file': f'{f}.zip' if f else '', 'status': status})
        if d not in SKIP and f in listed:
            todo.append(f)
    with open(HERE / 'la_file_map.csv', 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, ['district', 'inspire_file', 'status']); w.writeheader(); w.writerows(rows)
    print(f'{len(listed)} files on page; {len(todo)} to download; unmapped:',
          [r['district'] for r in rows if r['status'] == 'NOT MAPPED'], flush=True)
    log = {'page': PAGE, 'page_published': re.findall(r'This dataset was published on ([^.<]+)', page.text),
           'files': [], 'failed': [], 'stopped': None}
    fails_in_row = 0
    try:
        for i, name in enumerate(todo):
            dest = raw / f'{name}.zip'
            for attempt in (1, 2):
                try:
                    rec = fetch(s, name, dest); rec['attempt'] = attempt
                    log['files'].append(rec); fails_in_row = 0
                    print(f'[{i + 1}/{len(todo)}] {name}.zip {rec["bytes"]:,} bytes via {rec["redirect_host"]}', flush=True)
                    break
                except Stop:
                    raise
                except Exception as e:
                    print(f'[{i + 1}/{len(todo)}] {name}.zip attempt {attempt} failed: {e!r}', flush=True)
                    for p in (dest.with_suffix('.zip.part'), dest):
                        if p.exists(): p.unlink()
                    if attempt == 1:
                        time.sleep(30)
                    else:
                        log['failed'].append({'file': f'{name}.zip', 'error': repr(e)}); fails_in_row += 1
            if fails_in_row >= 2:
                log['stopped'] = 'two files in a row failed'; print(log['stopped'], flush=True); break
            time.sleep(4)
    except Stop as e:
        log['stopped'] = f'access condition: {e}'; print('STOP', e, flush=True)
    json.dump(log, open(HERE / 'download_log.json', 'w', encoding='utf-8'), indent=1)
    print('done:', len(log['files']), 'ok,', len(log['failed']), 'failed, stopped:', log['stopped'], flush=True)


if __name__ == '__main__':
    main(sys.argv[1])
