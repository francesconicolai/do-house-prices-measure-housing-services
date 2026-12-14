# top_newdata_company_rematch.py -- 2026-11-22 (Research_Agenda item 18: company rematch, EPLS benchmark, Moktan rerun)
# Question: who owned the let-and-sold pair homes at the letting date (UK company, overseas company, social or public body,
#   or none of these, i.e. individuals and partnerships, who are not in CCOD/OCOD)? With that time-varying ownership, does
#   the Moktan (2025) landlord-wealth reading of beta < 1 survive: A1 sorting of company landlords on instrumented value,
#   A2 beta within company-let versus other lettings, A3 the s.24 interest-relief phase-in from April 2017?
# Data (all read only):
#   pairs: iv_config.PAIRS (q1_pairs_365_ext.parquet), letting date d.
#   CCOD (UK companies and other UK bodies): quarterly full vintages 2014-03..2017-09 (D:/Housing Data/gb_ccod_history/
#     vintages_pq), monthly change-only files 2017-11..2026-07 (gb_ccod_history/cou and landlord_credit_register/raw/ccod/cou),
#     full files 2021-01 and 2026-07. There is no CCOD file for October 2017 (gap 2017-09 -> 2017-11 remains for CCOD).
#   OCOD (overseas companies): quarterly vintages 2015-10..2017-09 plus EVERY monthly full snapshot 2017-11..2026-11
#     (D:/Housing Data/gb_ocod/parquet). The change-file reconstruction used before (vintages + OCOD COU 2017-11..2026-07 +
#     full 2026-07) is rebuilt only to cross-check it against the monthly snapshots.
#   Title -> UPRN: landlord_credit_register crosswalks (ccod/ocod, current and historical, rule 'unit' only), plus a
#     fallback for target homes without a unit link: the Price Paid address of the home (latest PPD record with that direct
#     UPRN; SAON and PAON numbers) against CCOD/OCOD title addresses in the same postcode. Houses: title with exactly one
#     number, equal to the PAON number, no flat/land word. Flats: title with a FLAT/APARTMENT word whose numbers are exactly
#     the SAON number(s) followed by the PAON number(s). Titles already linked to any UPRN by any crosswalk rule are not
#     eligible; links must be one-to-one within the postcode.
#   Portfolio size: landlord_credit_register/parquet/landlord_panel/company_year.parquet (titles at end of the year before
#     the letting). Text flags: rent_text_flags.parquet (pair letting = rid).
#   EPLS 2024: UKDS SN 9435 EUL, epls_survey_ll_2024.dta, llcat1_final with landlord_grossing_wt and deposit_grossing_wt.
# Spells (logic copied from top_rent_anchoring_company.py): per (title, owner) start = min(date proprietor added, first
#   presence); CCOD end = open if in the July 2026 full file, else the first deletion record after the last presence, else
#   the last presence. OCOD from monthly snapshots: end = open if in the November 2026 snapshot, else the day before the
#   first snapshot after the last presence. Owner identity is hashed (md5) in SQL; no proprietor name leaves the database
#   and none is written anywhere (CCOD/OCOD licence: research use; OCOD forbids republishing unit records).
# Estimator (as top_main_table.py): 2SLS of ln annual asking rent on ln sale price, previous-sale or next-sale instrument
#   (iv_config), hedonic controls CTRL, instrument-year effects, sector x quarter FE, CRV1 by sector, singletons dropped.
#   Interacted 2SLS (two or more endogenous regressors) is computed by hand (pyfixest 0.60 allows one endogenous variable):
#   residualize on controls and FE with pyfixest, 2SLS on residuals, CRV1 sandwich with G/(G-1)(N-1)/(N-K); validated
#   against pyfixest on the one-endogenous case (logged). In interactions ln price and the instrument enter as deviations from
#   their sector x quarter means, so class-specific slopes are identified within sector x quarter (controls not interacted).
# Ties (several owners on one date) are broken deterministically: latest start, then owner hash.
# Outputs: results/Z_newdata_company_diag.csv, _ocod_check.csv, _moktan.csv, _anchoring.csv; logs_newdata_company.txt.
import duckdb, numpy as np, pandas as pd, pyfixest as pf, warnings, glob, os, csv, re, time
from pathlib import Path
from iv_config import PAIRS, PREV, PREV_YEAR, NEXT, NEXT_YEAR
warnings.filterwarnings('ignore'); pd.set_option('display.width', 250)
T0 = time.time()
H = Path(__file__).parent; D = Path('D:/Housing Analysis/HOUSING_YIELDS_20261104/data'); O = H / 'results'
LOG = open(H / 'logs_newdata_company.txt', 'w', encoding='utf-8')
def log(*a):
    s = f'[{time.time()-T0:6.0f}s] ' + ' '.join(str(x) for x in a); print(s, flush=True); LOG.write(s + '\n'); LOG.flush()
LCR = os.path.join(os.environ.get('HPM_RAW', 'D:/Housing Data'), 'gb_ccod_ocod_parquet').replace('\\', '/')
CC = os.path.join(os.environ.get('HPM_RAW', 'D:/Housing Data'), 'gb_ccod_ocod_raw').replace('\\', '/')
EH = 'D:/Housing Data/gb_ccod_history'; OF = 'D:/Housing Data/gb_ocod/parquet'
PPD = 'D:/Housing Analysis/LISTING_TRANSACTION_MECHANISMS_20261031/linkage/ppd_address_transactions.parquet'
EPLS = 'D:/Housing Data/uk_ukds/raw/SN9435/UKDA-9435-stata/stata/stata13/epls_survey_ll_2024.dta'
CTRL = 'np.log(fa) + C(bedrooms) + C(bathrooms) + C(receptions) + C(floor_g) + C(ageband) + sap + C(built_form) + C(property_type)'
CVARS = ['fa', 'bedrooms', 'bathrooms', 'receptions', 'floor_g', 'ageband', 'sap', 'built_form', 'property_type']
FIRM = ['UK company', 'overseas company']; SOCPUB = ['social or society', 'public or other body']
DO_ANCHOR = os.environ.get('NO_ANCHOR', '0') != '1'
c = duckdb.connect(); c.sql("set enable_progress_bar=false; set memory_limit='10GB'; set threads=5")
c.sql("create or replace macro cn(x) as case when x is null or trim(x) = '' then null else lpad(upper(trim(x)), 8, '0') end")
c.sql("create or replace macro pcn(x) as upper(replace(coalesce(x, ''), ' ', ''))")
DG = []
def dg(item, value, cut='', N=None, **k): DG.append(dict(item=item, cut=cut, N=N, value=value, **k))

# ---------------- 0. target homes: pair homes (+ relet-pair homes for the anchoring refresh) ----------------
S = pd.read_parquet(PAIRS)
S['d'] = pd.to_datetime(S.d)
log('pairs', len(S), S.ptype.value_counts().to_dict())
RP = None
if DO_ANCHOR:
    src = (H / 'top_rent_anchoring.py').read_text(encoding='utf-8')
    src = src.replace("LOG = open(H / 'logs_rent_anchoring.txt', 'w', encoding='utf-8')", "LOG = open(H / 'logs_newdata_company_anchor_rebuild.txt', 'w', encoding='utf-8')")
    src = src.replace("set threads=8; set memory_limit='16GB'", "set threads=5; set memory_limit='10GB'")
    assert 'logs_newdata_company_anchor_rebuild' in src and "set threads=5" in src
    cut = src.index('BR, BD = []')
    ns = {'__file__': str(H / 'top_rent_anchoring.py'), '__name__': 'rebuild'}
    exec(compile(src[:cut], 'top_rent_anchoring.py[1-6]', 'exec'), ns)
    RP = ns['P']; ns['LOG'].close(); ns['c'].close()
    log('relet pairs rebuilt (top_rent_anchoring.py sections 1-6; its log redirected to logs_newdata_company_anchor_rebuild.txt)', len(RP))
U = set(S.uprn.astype(np.int64)) | (set(RP.uprn.astype(np.int64)) if RP is not None else set())
c.register('PU', pd.DataFrame({'uprn': sorted(U)}))
log('target homes', len(U))

# ---------------- 1. title -> UPRN links ----------------
c.sql(f"""create or replace table TU as select distinct title_number, try_cast(uprn as bigint) uprn, 'unit' how from (
     select title_number, uprn from '{LCR}/property/ccod_title_uprn.parquet' where match_rule = 'unit'
     union all select title_number, uprn from '{LCR}/property/ccod_hist_title_uprn.parquet' where match_rule = 'unit'
     union all select title_number, uprn from '{LCR}/property/ocod_title_uprn.parquet' where match_rule = 'unit'
     union all select title_number, uprn from '{LCR}/property/ocod_hist_title_uprn.parquet' where match_rule = 'unit')
   where try_cast(uprn as bigint) in (select uprn from PU)""")
c.sql(f"""create or replace table LINKED as select title_number from '{LCR}/property/ccod_title_uprn.parquet' union select title_number from '{LCR}/property/ccod_hist_title_uprn.parquet'
   union select title_number from '{LCR}/property/ocod_title_uprn.parquet' union select title_number from '{LCR}/property/ocod_hist_title_uprn.parquet'""")
n_unit = c.sql('select count(distinct uprn) from TU').fetchone()[0]
log('target homes with a unit-rule title link', n_unit)
# PPD address of every target home without a unit link
c.sql(f"""create or replace table HA as select try_cast(direct_uprn as bigint) uprn, arg_max(postcode_n, strftime(d, '%Y-%m-%d') || tid) pc, arg_max(saon, strftime(d, '%Y-%m-%d') || tid) saon, arg_max(paon, strftime(d, '%Y-%m-%d') || tid) paon,
      arg_max(ptype, strftime(d, '%Y-%m-%d') || tid) lrtype from '{PPD}' where try_cast(direct_uprn as bigint) in (select uprn from PU) and try_cast(direct_uprn as bigint) not in (select uprn from TU)
      group by 1""")
c.sql(r"""create or replace table HA2 as select uprn, pc, lrtype,
      list_transform(regexp_extract_all(coalesce(saon, ''), '[0-9]+'), x -> try_cast(x as int)) sn,
      list_transform(regexp_extract_all(coalesce(paon, ''), '[0-9]+'), x -> try_cast(x as int)) pn
      from HA where pc is not null and pc <> ''""")
log('fallback candidates (target homes without unit link, with a PPD address)', c.sql('select count(*), sum((len(sn) > 0)::int) from HA2').fetchone())

# ---------------- 2. ownership events ----------------
def sel(path):
    name = os.path.basename(path)
    if path.endswith('.parquet') and name.startswith('CCOD'):   # old-format CCOD vintages
        return f"""select title_number, cn(company_number) cno, proprietor, null::varchar cat, addr_raw, pcn("Postcode") pc,
            'A' ci, cast(d as date) d, try_strptime(date_added, '%d-%m-%Y')::date dadd, 'ccod' reg, false cur, 'ccod' src from '{path}'"""
    ym = re.search(r'(\d{4})_(\d{2})', name).groups()
    if path.endswith('.parquet'):   # OCOD monthly full snapshots (HMLR column names, strings)
        cur = 'true' if name == 'OCOD_FULL_2026_11.parquet' else 'false'
        return f"""select "Title Number" title_number, cn("Company Registration No. (1)") cno, "Proprietor Name (1)" proprietor,
            "Proprietorship Category (1)" cat, "Property Address" addr_raw, pcn("Postcode") pc, 'A' ci, date '{ym[0]}-{ym[1]}-01' d,
            try_strptime("Date Proprietor Added", '%d-%m-%Y')::date dadd, 'ocod' reg, {cur} cur, 'ocod_full' src from '{path}'"""
    with open(path, encoding='utf-8-sig', newline='') as fh: hdr = next(csv.reader(fh))
    def col(*cands):
        x = next((h for h in cands if h in hdr), None); return f'"{x}"' if x else 'null::varchar'
    reg = 'ocod' if name.startswith('OCOD') else 'ccod'
    if '_COU_' in name: ci, d = col('Change Indicator'), f"try_strptime({col('Change Date')}, '%d-%m-%Y')::date"
    else: ci, d = "'A'", f"date '{ym[0]}-{ym[1]}-01'"
    cur = 'true' if name in ('CCOD_FULL_2026_07.csv', 'OCOD_FULL_2026_07.csv') else 'false'
    if reg == 'ccod': srcl = 'ccod'
    elif '/vintages/' in path.replace('\\', '/'): srcl = 'ocod_vint'
    else: srcl = 'ocod_cou'
    return f"""select {col('Title Number', 'Title_Number')} title_number, cn({col('Company Registration No. (1)', 'Company_Registration_No_1')}) cno,
        {col('Proprietor Name (1)', 'Proprietor_Name_1')} proprietor, {col('Proprietorship Category (1)', 'Proprietorship_1')} cat,
        {col('Property Address', 'Property_Address')} addr_raw, pcn({col('Postcode')}) pc,
        {ci} ci, {d} d, try_strptime({col('Date Proprietor Added', 'Date_Proprietor_Added')}, '%d-%m-%Y')::date dadd, '{reg}' reg, {cur} cur, '{srcl}' src
        from read_csv('{path}', all_varchar=true, ignore_errors=true, header=true)"""
ym_of = lambda f: re.search(r'(\d{4})_(\d{2})', os.path.basename(f)).group(0)
ccod_files = sorted(glob.glob(f'{EH}/vintages_pq/CCOD_FULL_*.parquet')) + sorted(glob.glob(f'{EH}/cou/CCOD_COU_*.csv')) \
    + sorted(glob.glob(f'{CC}/ccod/cou/CCOD_COU_*.csv')) + [f'{CC}/ccod/vintages/CCOD_FULL_2021_01.csv', f'{CC}/ccod/CCOD_FULL_2026_07.csv']
seen = set(); ccod_files = [f for f in ccod_files if not (os.path.basename(f) in seen or seen.add(os.path.basename(f)))]
ccod_files = [f for f in ccod_files if ym_of(f) <= '2026_07']
ocod_vint = sorted(glob.glob(f'{CC}/ocod/vintages/OCOD_FULL_*.csv'))
ocod_cou = sorted(glob.glob(f'{CC}/ocod/cou/OCOD_COU_*.csv')); ocod_cou = [f for f in ocod_cou if ym_of(f) <= '2026_07'] + [f'{CC}/ocod/OCOD_FULL_2026_07.csv']
ocod_full = sorted(glob.glob(f'{OF}/OCOD_FULL_*.parquet'))
log('files: CCOD', len(ccod_files), '| OCOD vintages', len(ocod_vint), '| OCOD change files (+full 2026-07)', len(ocod_cou), '| OCOD monthly full', len(ocod_full),
    ocod_full[0][-15:-8], '..', ocod_full[-1][-15:-8])
dg('files used: CCOD (quarterly vintage parts, change files, two full files)', len(ccod_files), 'files')
dg('files used: OCOD quarterly vintages 2015-10..2017-09', len(ocod_vint), 'files')
dg('files used: OCOD monthly full snapshots', len(ocod_full), 'files', note=f'{ocod_full[0][-15:-8]}..{ocod_full[-1][-15:-8]}')
dg('files used: OCOD change files 2017-11..2026-07 + full 2026-07 (cross-check only)', len(ocod_cou), 'files')
EVCOLS = "(title_number varchar, cno varchar, proprietor varchar, cat varchar, addr_raw varchar, pc varchar, ci varchar, d date, dadd date, reg varchar, cur boolean, src varchar)"
c.sql("create or replace table FBPC as select distinct pc from HA2")
# optional cache of the event tables (proprietor names replaced by md5 hashes before writing); env COMPANY_CACHE = directory
CACHE = os.environ.get('COMPANY_CACHE')
if CACHE and os.path.exists(f'{CACHE}/EV.parquet') and os.path.exists(f'{CACHE}/EVO.parquet'):
    c.sql(f"create or replace table EV as select * from '{CACHE}/EV.parquet'"); c.sql(f"create or replace table EVO as select * from '{CACHE}/EVO.parquet'")
    log('events read from cache', CACHE, c.sql('select count(*) from EV').fetchone(), c.sql('select count(*) from EVO').fetchone())
    ccod_files = []; ocod_vint_scan = []
else:
    ocod_vint_scan = ocod_vint + ocod_cou + ocod_full
    c.sql(f"create or replace table EV {EVCOLS}")
for f in ccod_files:
    c.sql(f"""insert into EV select * from ({sel(f)}) e where e.title_number in (select title_number from TU)
              or (e.pc in (select pc from FBPC) and e.title_number not in (select title_number from LINKED))""")
if ocod_vint_scan:
    c.sql("update EV set proprietor = md5(upper(trim(proprietor))) where proprietor is not null")
    log('CCOD events on linked titles or fallback postcodes (rows, titles)', c.sql("select count(*), count(distinct title_number) from EV").fetchone())
    # all OCOD events, unfiltered (small): needed for the change-file vs snapshot cross-check on every OCOD title
    c.sql(f"create or replace table EVO {EVCOLS}")
    for f in ocod_vint_scan:
        c.sql(f"insert into EVO select * from ({sel(f)}) e")
    c.sql("update EVO set proprietor = md5(upper(trim(proprietor))) where proprietor is not null")
    log('OCOD events, all titles (rows by source)', c.sql("select src, count(*), count(distinct title_number) from EVO group by 1 order by 1").fetchall())
    c.sql("""insert into EV select * from EVO where title_number in (select title_number from TU)
             or (pc in (select pc from FBPC) and title_number not in (select title_number from LINKED))""")
    if CACHE:
        os.makedirs(CACHE, exist_ok=True); c.sql(f"copy EV to '{CACHE}/EV.parquet' (format parquet)"); c.sql(f"copy EVO to '{CACHE}/EVO.parquet' (format parquet)")
        log('events cached to', CACHE)

# ---------------- 3. fallback links ----------------
c.sql(r"""create or replace table FBT as select distinct title_number, pc,
     list_transform(regexp_extract_all(regexp_replace(upper(addr_raw), '\([^)]*\)\s*$', ''), '\b[0-9]+\b'), x -> try_cast(x as int)) nums,
     regexp_matches(upper(addr_raw), '\b(FLAT|APARTMENT|MAISONETTE)\b') flatw,
     regexp_matches(upper(addr_raw), '\b(LAND|PLOT|GARAGE|SITE|UNIT|ROOM|PARKING|STORE|WORKSHOP)\b') landw,
     regexp_matches(upper(addr_raw), '\b(AND|TO)\b') multiw
   from EV where title_number not in (select title_number from TU) and title_number not in (select title_number from LINKED) and addr_raw is not null""")
c.sql("""create or replace table FB as
   select t.title_number, h.uprn, 'house' kind from FBT t join HA2 h on h.pc = t.pc
     where len(h.sn) = 0 and len(h.pn) = 1 and len(t.nums) = 1 and t.nums[1] = h.pn[1] and not t.flatw and not t.landw and not t.multiw and h.lrtype <> 'F'
   union all
   select t.title_number, h.uprn, 'flat' kind from FBT t join HA2 h on h.pc = t.pc
     where len(h.sn) >= 1 and len(h.pn) >= 1 and t.flatw and not t.landw and not t.multiw and t.nums = list_concat(h.sn, h.pn)""")
c.sql("""create or replace table FB1 as select * from FB where uprn in (select uprn from FB group by 1 having count(distinct title_number) = 1)
         and title_number in (select title_number from FB group by 1 having count(distinct uprn) = 1)""")
fbn = c.sql("select kind, count(*) from FB1 group by 1").fetchall()
log('fallback links one-to-one (kind, n)', fbn)
c.sql("insert into TU select title_number, uprn, 'fallback' from FB1")

# ---------------- 4. spells ----------------
c.sql(r"""create or replace macro otype_of(reg, cat, cno) as case when reg = 'ocod' then 'overseas company'
          when regexp_matches(upper(coalesce(cat, '')), 'HOUSING|REGISTERED SOCIETY|INDUSTRIAL AND PROVIDENT|COMMUNITY BENEFIT|CO-OPERATIVE')
               or regexp_matches(coalesce(cno, ''), '^(IP|RS|CS|IR|SP|NP)') then 'social or society'
          when regexp_matches(upper(coalesce(cat, '')), 'LOCAL AUTHORITY|COUNTY COUNCIL|CORPORATE BODY') or cno is null then 'public or other body'
          else 'UK company' end""")
c.sql(r"""create or replace macro oid_of(reg, proprietor, cno) as md5(coalesce(case when reg = 'ocod' then 'OS:' || upper(trim(proprietor)) end, cno, 'N:' || upper(trim(proprietor))))""")
def spells_cou(tab, srcs, out):
    """Old logic: presence from 'A' rows (full files and change additions); end = open if in the current full file, else first
    deletion after last presence, else last presence."""
    sl = ', '.join(f"'{s}'" for s in srcs)
    c.sql(f"""create or replace temp table _E as select title_number, oid_of(reg, proprietor, cno) oid, otype_of(reg, cat, cno) otype, cno, ci, d, dadd, cur
              from {tab} where src in ({sl}) and coalesce(proprietor, cno) is not null""")
    c.sql("""create or replace temp table _G as select title_number, oid, arg_max(otype, strftime(d, '%Y-%m-%d') || otype) otype, max(cno) cno,
         min(least(coalesce(dadd, d), d)) filter (where ci = 'A') st, max(d) filter (where ci = 'A') lastp, bool_or(cur) incur from _E group by 1, 2""")
    c.sql(f"""create or replace table {out} as with dm as (select g.title_number, g.oid, min(dd.d) dmin from _G g
              join (select title_number, oid, d from _E where ci = 'D') dd on dd.title_number = g.title_number and dd.oid = g.oid and dd.d > g.lastp group by 1, 2)
         select g.*, case when g.incur then null else coalesce(dm.dmin, g.lastp) end en
         from _G g left join dm on dm.title_number = g.title_number and dm.oid = g.oid where g.st is not null""")
def spells_full(tab, srcs, out, last_snap):
    """Snapshot logic: presence in full files only; end = open if in the last snapshot, else the day before the next snapshot."""
    sl = ', '.join(f"'{s}'" for s in srcs)
    c.sql(f"""create or replace temp table _E as select title_number, oid_of(reg, proprietor, cno) oid, otype_of(reg, cat, cno) otype, cno, d, dadd
              from {tab} where src in ({sl}) and ci = 'A' and coalesce(proprietor, cno) is not null""")
    c.sql("create or replace temp table _SN as select distinct d from _E")
    c.sql("create or replace temp table _SN2 as select d, lead(d) over (order by d) dnext from _SN")
    c.sql(f"""create or replace table {out} as with g as (select title_number, oid, arg_max(otype, strftime(d, '%Y-%m-%d') || otype) otype, max(cno) cno,
           min(least(coalesce(dadd, d), d)) st, max(d) lastp from _E group by 1, 2)
         select g.*, case when g.lastp >= date '{last_snap}' then null else cast(s.dnext - interval 1 day as date) end en
         from g left join _SN2 s on s.d = g.lastp""")
spells_cou('EV', ['ccod'], 'SPC')
spells_full('EV', ['ocod_vint', 'ocod_full'], 'SPOF', '2026-11-01')
spells_cou('EV', ['ocod_vint', 'ocod_cou'], 'SPOC')
log('spells on candidate titles: CCOD', c.sql('select count(*) from SPC').fetchone()[0], '| OCOD snapshots', c.sql('select count(*) from SPOF').fetchone()[0],
    '| OCOD change files', c.sql('select count(*) from SPOC').fetchone()[0])

# ---------------- 5. OCOD cross-check: change-file reconstruction vs monthly snapshots (all OCOD titles) ----------------
spells_full('EVO', ['ocod_vint', 'ocod_full'], 'AOF', '2026-11-01')
spells_cou('EVO', ['ocod_vint', 'ocod_cou'], 'AOC')
OCK = []
for scope, flt in [('all OCOD titles', ''), ('OCOD titles linked to target homes', 'where title_number in (select title_number from TU)')]:
    r = c.sql(f"""with f as (select * from AOF {flt}), k as (select * from AOC {flt}),
        f2 as (select *, least(coalesce(en, date '2026-07-31'), date '2026-07-31') enc from f where st <= date '2026-07-31'),
        k2 as (select *, least(coalesce(en, date '2026-07-31'), date '2026-07-31') enc from k),
        j as (select f2.st fst, f2.enc fen, k2.st kst, k2.enc ken, f2.title_number ft, k2.title_number kt
              from f2 full outer join k2 on f2.title_number = k2.title_number and f2.oid = k2.oid)
        select count(*) n_union, sum((ft is not null and kt is not null)::int) both_, sum((kt is null)::int) only_snapshots, sum((ft is null)::int) only_change_files,
          sum((ft is not null and kt is not null and abs(datediff('day', fst, kst)) > 31)::int) start_differs_31d,
          sum((ft is not null and kt is not null and abs(datediff('day', fen, ken)) > 62)::int) end_differs_62d,
          sum((ft is not null and kt is not null and (abs(datediff('day', fst, kst)) > 31 or abs(datediff('day', fen, ken)) > 62))::int) any_differs,
          sum((ft is not null and kt is not null and fen > ken + 62)::int) snapshots_end_later,
          sum((ft is not null and kt is not null and fen < ken - 62)::int) snapshots_end_earlier
        from j""").df().iloc[0].to_dict()
    r = {k: int(v) for k, v in r.items()}; r['scope'] = scope; OCK.append(r); log('OCOD cross-check', scope, r)
# spells whose span overlaps the 2017-09/2017-11 gap and are only seen in the 2017-11 snapshot
gapn = c.sql("""select count(*) from AOF where lastp = date '2017-11-01' and st > date '2017-09-01'""").fetchone()[0]
OCK.append(dict(scope='spells starting after 2017-09 and seen only in the 2017-11 snapshot (gap fill)', n_union=int(gapn)))
# where do the end differences come from? (last presence in a quarterly vintage before 2017-11 = end-date convention only)
r = c.sql("""select sum((f.lastp < date '2017-11-01')::int) last_seen_in_quarterly_vintage, sum((f.lastp >= date '2017-11-01')::int) last_seen_2017_11_or_later
    from AOF f join AOC k using (title_number, oid) where f.st <= date '2026-07-31'
    and abs(datediff('day', least(coalesce(f.en, date '2026-07-31'), date '2026-07-31'), least(coalesce(k.en, date '2026-07-31'), date '2026-07-31'))) > 62""").df().iloc[0]
OCK.append(dict(scope='end differences >62 days by period of last presence (all OCOD titles)', end_differs_62d=int(r.sum()),
                last_seen_in_quarterly_vintage=int(r.last_seen_in_quarterly_vintage), last_seen_2017_11_or_later=int(r.last_seen_2017_11_or_later)))
r = c.sql("""with o as (select f.title_number, f.oid from AOF f anti join AOC k using (title_number, oid) where f.st <= date '2026-07-31')
    select min(e.d) first_in_snap, count(*) n from o join EVO e on e.title_number = o.title_number and oid_of(e.reg, e.proprietor, e.cno) = o.oid and e.src = 'ocod_full'
    group by o.title_number, o.oid""").df()
OCK.append(dict(scope='spells only in snapshots: first snapshot month on or after 2026-08 (registered after the change-file window)', only_snapshots=len(r),
                first_seen_2026_08_or_later=int((pd.to_datetime(r.first_in_snap) >= '2026-08-01').sum())))
pd.DataFrame(OCK).to_csv(O / 'Z_newdata_company_ocod_check.csv', index=False)

# ---------------- 6. owner at letting date ----------------
c.sql("""create or replace table SP as select t.uprn, t.how, s.title_number, s.oid, s.otype, s.cno, s.st, s.en, 'ccod' srcset from SPC s join TU t using (title_number)
         union all select t.uprn, t.how, s.title_number, s.oid, s.otype, s.cno, s.st, s.en, 'ocod' from SPOF s join TU t using (title_number)""")
c.sql("""create or replace table SPALT as select t.uprn, t.how, s.title_number, s.oid, s.otype, s.cno, s.st, s.en, 'ccod' srcset from SPC s join TU t using (title_number)
         union all select t.uprn, t.how, s.title_number, s.oid, s.otype, s.cno, s.st, s.en, 'ocod' from SPOC s join TU t using (title_number)""")
log('ownership spells on target homes', c.sql("select otype, how, count(*) n, count(distinct uprn) homes from SP group by 1, 2 order by 1, 2").fetchall())
def owner_at(X, col, sp='SP'):
    c.register('X_', X[['pid', 'uprn', col]].rename(columns={col: 'dt'}))
    o = c.sql(f"""select X_.pid, arg_max(s.oid, strftime(s.st, '%Y-%m-%d') || s.oid) oid, arg_max(s.otype, strftime(s.st, '%Y-%m-%d') || s.oid) otype,
        arg_max(s.cno, strftime(s.st, '%Y-%m-%d') || s.oid) cno, arg_max(s.how, strftime(s.st, '%Y-%m-%d') || s.oid) how,
        count(distinct s.oid) nown from X_ join {sp} s on X_.uprn = s.uprn and s.st <= cast(X_.dt as date) and (s.en is null or s.en >= cast(X_.dt as date))
        group by 1""").df().set_index('pid')
    c.unregister('X_'); return o
S = S.reset_index(drop=True); S['pid'] = S.index
o = owner_at(S, 'd')
S['otype'] = o.otype.reindex(S.index).fillna('none'); S['cno'] = o.cno.reindex(S.index); S['link_how'] = o.how.reindex(S.index).fillna('none')
S['nown'] = o.nown.reindex(S.index).fillna(0)
oa = owner_at(S, 'd', 'SPALT'); S['otype_alt'] = oa.otype.reindex(S.index).fillna('none')
S['firm'] = S.otype.isin(FIRM).astype(float); S['uk'] = (S.otype == 'UK company').astype(float); S['os'] = (S.otype == 'overseas company').astype(float)
S['socpub'] = S.otype.isin(SOCPUB).astype(float)
S['ever_link'] = S.uprn.isin(set(c.sql('select uprn from TU').df().uprn)).astype(float)
S['ever_owned'] = S.uprn.isin(set(c.sql('select uprn from SP').df().uprn)).astype(float)
# portfolio size (UK companies): titles at end of the year before the letting
cy = c.sql(f"select lpad(upper(trim(company_number)), 8, '0') cno, year + 1 y, n_titles from '{LCR}/landlord_panel/company_year.parquet'").df()
S['y'] = S.d.dt.year
S = S.merge(cy, on=['cno', 'y'], how='left').set_index('pid', drop=False)
S['big'] = ((S.otype == 'UK company') & (S.n_titles >= 10)).astype(float)
# old two-vintage rule of top_moktan_redevelopment.py (CCOD 2021-01 and 2026-07, ccod_uprn, date proprietor added <= letting)
cols = "\"Title Number\" title, \"Company Registration No. (1)\" crn, \"Date Proprietor Added\" dadd"
c.sql(f"""create or replace table CC2 as
          select title, try_strptime(dadd, '%d-%m-%Y')::date dadd from (select {cols} from read_csv('{CC}/ccod/vintages/CCOD_FULL_2021_01.csv', header=true, all_varchar=true, null_padding=true, ignore_errors=true))
          union select title, try_strptime(dadd, '%d-%m-%Y')::date dadd from (select {cols} from read_csv('{CC}/ccod/CCOD_FULL_2026_07.csv', header=true, all_varchar=true, null_padding=true, ignore_errors=true))""")
c.register('S0', S[['pid', 'uprn', 'd']])
old = c.sql(f"""select s.pid, max(case when cc.dadd <= cast(s.d as date) then 1 else 0 end) company_let from S0 s
     join (select title_number title, try_cast(uprn as bigint) uprn from '{LCR}/property/ccod_uprn.parquet') cu on cu.uprn = s.uprn
     join CC2 cc on cc.title = cu.title group by 1""").df().set_index('pid')
S['old_company_let'] = old.company_let.reindex(S.index).fillna(0).astype(float)
log('owner type at letting (all pairs)', S.otype.value_counts().to_dict(), '| link used', S.link_how.value_counts().to_dict(), '| several owners', int((S.nown > 1).sum()))
log('owner type, OCOD from change files instead of snapshots', S.otype_alt.value_counts().to_dict(), '| pairs classified differently', int((S.otype != S.otype_alt).sum()))

# ---------------- 7. diagnostics ----------------
fl = c.sql(f"select source_chunk||':'||source_record_number rid, coalesce(sharers or students or short_let or company_let or bills_inc, false) ns from '{D}/rent_text_flags.parquet'").df().drop_duplicates('rid').set_index('rid').ns
S['nonstd'] = S.rid.map(fl); S['std'] = (S.nonstd == False).astype(float)
log('pair letting text flag coverage', round(S.nonstd.notna().mean(), 4), 'non-standard share', round(S.nonstd.fillna(False).astype(bool).mean(), 4))
def shares(g, cut, sample):
    dg('share of pair lettings by owner type at the letting date', None, cut=cut, N=len(g), sample=sample,
       firm=g.firm.mean(), uk_company=g.uk.mean(), overseas_company=g.os.mean(), social_or_public=g.socpub.mean(), big_uk_portfolio_10plus=g.big.mean(),
       firm_via_fallback=(g.firm.astype(bool) & (g.link_how == 'fallback')).mean(), old_two_vintage_company_let=g.old_company_let.mean(),
       firm_if_ocod_from_change_files=g.otype_alt.isin(FIRM).mean(), home_has_any_title_link=g.ever_link.mean(), home_ever_corporate_owned_2014on=g.ever_owned.mean(),
       firm_among_std_lets=g.loc[g['std'] == 1, 'firm'].mean())
IVS = {'house': S[(S.ptype == 'house')].dropna(subset=[PREV]), 'flat': S[(S.ptype == 'flat')].dropna(subset=[PREV])}
shares(S, 'all pairs', 'all 365-day pairs (houses, flats, other)')
for pt in ['house', 'flat']:
    shares(S[S.ptype == pt], pt, 'all pairs of this type'); shares(IVS[pt], pt, 'previous-sale IV sample (before NaN/singleton drops)')
    shares(S[(S.ptype == pt)].dropna(subset=[NEXT]), pt, 'next-sale IV sample (before NaN/singleton drops)')
for y, g in S.groupby('y'): shares(g, f'letting year {y}', 'all pairs')
# coverage of the title -> UPRN link among corporate titles located in pair-home postcodes (CCOD 2021-01 and OCOD 2021-01 full)
c.register('PPC', pd.DataFrame({'uprn': S.uprn.unique().astype(np.int64)}))
c.sql(f"create or replace table PHPC as select distinct postcode_n pc from '{PPD}' where try_cast(direct_uprn as bigint) in (select uprn from PPC) and postcode_n is not null")
c.sql(f"""create or replace table ALLLINK as select distinct title_number from '{LCR}/property/ccod_title_uprn.parquet' where match_rule = 'unit'
          union select title_number from '{LCR}/property/ccod_hist_title_uprn.parquet' where match_rule = 'unit'
          union select title_number from '{LCR}/property/ocod_title_uprn.parquet' where match_rule = 'unit'
          union select title_number from '{LCR}/property/ocod_hist_title_uprn.parquet' where match_rule = 'unit'""")
for lab, path in [('CCOD full 2021-01', f'{CC}/ccod/vintages/CCOD_FULL_2021_01.csv'), ('OCOD full 2021-01', f'{OF}/OCOD_FULL_2021_01.parquet')]:
    r = c.sql(f"""with t as (select title_number, pcn(pc) pc, regexp_matches(upper(addr_raw), '\\b(FLAT|APARTMENT|MAISONETTE)\\b') flatw,
          regexp_matches(upper(addr_raw), '\\b(LAND|PLOT|GARAGE|SITE|UNIT|PARKING|STORE|WORKSHOP|AND)\\b') otherw from ({sel(path)}))
        select count(*) n, avg((title_number in (select title_number from ALLLINK))::int) unit_link_any_uprn,
          avg((title_number in (select title_number from ALLLINK) or title_number in (select title_number from FB1))::int) unit_or_fallback,
          avg((title_number in (select title_number from ALLLINK))::int) filter (where flatw and not otherw) unit_link_flat_addresses,
          avg((title_number in (select title_number from ALLLINK))::int) filter (where not flatw and not otherw) unit_link_other_single_addresses,
          count(*) filter (where flatw and not otherw) n_flat, count(*) filter (where not flatw and not otherw) n_other
        from t where pc in (select pc from PHPC)""").df().iloc[0]
    dg(f'title->UPRN coverage: {lab} titles in pair-home postcodes with a unit-rule UPRN link (any UPRN)', float(r.unit_link_any_uprn), cut='all titles', N=int(r.n),
       unit_or_fallback=float(r.unit_or_fallback), flat_addresses=float(r.unit_link_flat_addresses), n_flat=int(r.n_flat),
       other_single_addresses=float(r.unit_link_other_single_addresses), n_other=int(r.n_other))
    log('coverage', lab, r.to_dict())
dg('fallback links (one-to-one, postcode + PPD address numbers)', None, cut='kind', **{k: v for k, v in fbn})
dg('target homes with a unit-rule title link', n_unit, cut='homes', N=len(U))
dg('first-pass share (2026-11-14, landlord_credit_register spells; relet pairs, company at either letting)', (11999 + 5128 + 89) / 255061, cut='relet pairs', N=255061,
   note='logs_rent_anchoring.txt line 131; groups a+b+c of 255,061')
# EPLS 2024 benchmark
ep = pd.read_stata(EPLS, convert_categoricals=False, columns=['llcat1_final', 'landlord_grossing_wt', 'deposit_grossing_wt', 'NumPrpgrp'])
ev = ep[ep.llcat1_final.isin([1, 2, 3])]
for wn in ['landlord_grossing_wt', 'deposit_grossing_wt']:
    w = ev[wn]
    dg(f'EPLS 2024 (England, landlords with live TDP deposits): weighted share, weight {wn}', float((w * (ev.llcat1_final == 2)).sum() / w.sum()), cut='as part of a company only', N=len(ev),
       company_or_both=float((w * ev.llcat1_final.isin([2, 3])).sum() / w.sum()), excluded_vague_or_other=int(len(ep) - len(ev)))
log('EPLS llcat1 counts', ep.llcat1_final.value_counts().to_dict())
pd.DataFrame(DG).to_csv(O / 'Z_newdata_company_diag.csv', index=False)
log('diagnostics\n' + pd.DataFrame(DG).drop(columns=['item']).round(4).to_string())

# ---------------- 8. Moktan A1-A3 ----------------
def prep(b, iv, yr):
    z = b.dropna(subset=[iv]).rename(columns={iv: 'zz', yr: 'zyear'})
    z = z.dropna(subset=CVARS + ['zz', 'zyear', 'lr', 'lp', 'sector', 'yq']).copy()
    z = z[z.fa > 0]
    z = z[z.groupby(['sector', 'yq']).lr.transform('size') > 1].reset_index(drop=True)
    z['district'] = z.sector.str.split().str[0]; z['yy'] = z.yq.astype(str).str[:4]
    return z
kw = dict(vcov={'CRV1': 'sector'}, fixef_rm='singleton')
def iv2(d, endog, instr, exog_extra='', fe='sector^yq'):
    """2SLS with several endogenous regressors by FWL; CRV1 by sector. Returns coef Series, vcov DataFrame, N."""
    d = d.reset_index(drop=True)
    d = d[d.groupby(fe.split('^')).lr.transform('size') > 1].reset_index(drop=True)
    rhs = f'{CTRL} + C(zyear)' + (f' + {exog_extra}' if exog_extra else '')
    R = {}
    for v in ['lr'] + endog + instr:
        m = pf.feols(f'{v} ~ {rhs} | {fe}', data=d, fixef_rm='none'); R[v] = np.asarray(m.resid()); K = len(m.coef())
    y = R['lr']; X = np.column_stack([R[v] for v in endog]); Z = np.column_stack([R[v] for v in instr])
    Xh = Z @ np.linalg.lstsq(Z, X, rcond=None)[0]
    A = np.linalg.inv(Xh.T @ Xh); b = A @ Xh.T @ y; u = y - X @ b
    g = d.sector.values; cl, gi = np.unique(g, return_inverse=True); G = len(cl)
    sc = np.zeros((G, len(endog))); np.add.at(sc, gi, Xh * u[:, None])
    N = len(d); k = K + len(endog)
    V = A @ (sc.T @ sc) @ A * G / (G - 1) * (N - 1) / (N - k)
    return pd.Series(b, index=endog), pd.DataFrame(V, index=endog, columns=endog), N, G
def centre(d):
    """Interactions use ln price and the instrument as deviations from their sector x quarter means (regression sample), so the
    class-specific slope is identified within sector x quarter, not from price-level differences across cells."""
    d = d.copy()
    for v in ['lp', 'zz']: d[v + 'c'] = d[v] - d.groupby(['sector', 'yq'])[v].transform('mean')
    return d
ROWS = []
def add(**r): ROWS.append(r); log({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()})
def pyiv(d, test, fe='sector^yq', **k):
    d = d.reset_index(drop=True)
    if len(d) < 200 or d.sector.nunique() < 20 or d[fe.split('^')].drop_duplicates().shape[0] >= len(d) - 50:
        add(test=test, fe=fe, beta=np.nan, se=np.nan, N=len(d), note='too few observations for this FE', **k); return
    try:
        m = pf.feols(f'lr ~ {CTRL} + C(zyear) | {fe} | lp ~ zz', data=d, **kw)
        add(test=test, fe=fe, beta=float(m.coef()['lp']), se=float(m.se()['lp']), N=int(m._N), **k)
    except BaseException as e:
        add(test=test, fe=fe, beta=np.nan, se=np.nan, N=len(d), note=str(e)[:80], **k)
validated = False
for pt in ['house', 'flat']:
    for ivname, iv, yr in [('previous sale', PREV, PREV_YEAR), ('next sale', NEXT, NEXT_YEAR)]:
        z = prep(S[S.ptype == pt], iv, yr)
        K = dict(sample=pt, instrument=ivname)
        log(f'--- {pt}, {ivname}: N {len(z)}, firm {z.firm.mean():.4f}, uk {z.uk.mean():.4f}, overseas {z.os.mean():.4f}, social/public {z.socpub.mean():.4f}, big {z.big.mean():.4f}')
        pyiv(z, 'baseline beta, all pairs', group='all', **K)
        if not validated:   # manual 2SLS against pyfixest, one endogenous regressor
            b, V, N, G = iv2(z, ['lp'], ['zz'])
            m = pf.feols(f'lr ~ {CTRL} + C(zyear) | sector^yq | lp ~ zz', data=z, **kw)
            log('VALIDATION manual 2SLS vs pyfixest: beta', round(b.lp, 6), round(float(m.coef()['lp']), 6), '| se', round(np.sqrt(V.loc['lp', 'lp']), 6), round(float(m.se()['lp']), 6), '| N', N, m._N)
            add(test='validation: manual 2SLS (FWL, CRV1) vs pyfixest, beta', beta=float(b.lp), se=float(np.sqrt(V.loc['lp', 'lp'])), N=N, group='all',
                note=f'pyfixest beta {float(m.coef()["lp"]):.6f} se {float(m.se()["lp"]):.6f}', **K)
            validated = True
        # A1 sorting on instrumented ln price
        for yv, lab in [('firm', 'private company (UK or overseas)'), ('uk', 'UK company'), ('os', 'overseas company'), ('big', 'UK company with 10+ titles'),
                        ('socpub', 'social or public body'), ('old_company_let', 'old two-vintage company-let rule')]:
            try:
                m = pf.feols(f'{yv} ~ {CTRL} + C(zyear) | sector^yq | lp ~ zz', data=z, **kw)
                add(test=f'A1 sorting: {lab} owner at letting on instrumented ln price', beta=float(m.coef()['lp']), se=float(m.se()['lp']), N=int(m._N), mean_y=float(z[yv].mean()), group='all', **K)
            except BaseException as e: add(test=f'A1 sorting: {lab}', beta=np.nan, se=np.nan, N=len(z), note=str(e)[:80], group='all', **K)
        # A2 beta within landlord class
        for samp_lab, zs in [('all', z), ('standard lets (no sharers/students/short/company-let/bills flag at the pair letting)', z[z['std'] == 1])]:
            KK = dict(K, lets=samp_lab)
            for fe in ['sector^yq', 'district^yy']:
                pyiv(zs[zs.firm == 1], 'A2 beta, company-let (UK or overseas company owner)', fe=fe, group='firm', **KK)
                pyiv(zs[(zs.firm == 0) & (zs.socpub == 0)], 'A2 beta, not in CCOD/OCOD (individuals, partnerships, unlinked)', fe=fe, group='none', **KK)
                pyiv(zs[zs.big == 1], 'A2 beta, UK company with 10+ titles', fe=fe, group='big', **KK)
                pyiv(zs[zs.socpub == 1], 'A2 beta, social or public body owner', fe=fe, group='socpub', **KK)
            zp = centre(zs[zs.socpub == 0]); zp['lpf'] = zp.lpc * zp.firm; zp['zzf'] = zp.zzc * zp.firm
            try:
                b, V, N, G = iv2(zp, ['lp', 'lpf'], ['zz', 'zzf'], exog_extra='firm')
                add(test='A2 pooled interacted 2SLS: beta non-company', beta=float(b.lp), se=float(np.sqrt(V.loc['lp', 'lp'])), N=N, clusters=G, group='none', n_firm=int(zp.firm.sum()), **KK)
                add(test='A2 pooled interacted 2SLS: company minus non-company', beta=float(b.lpf), se=float(np.sqrt(V.loc['lpf', 'lpf'])), N=N, clusters=G, group='firm-none', n_firm=int(zp.firm.sum()), **KK)
                bc = float(b.lp + b.lpf); sc_ = float(np.sqrt(V.loc['lp', 'lp'] + V.loc['lpf', 'lpf'] + 2 * V.loc['lp', 'lpf']))
                add(test='A2 pooled interacted 2SLS: beta company', beta=bc, se=sc_, N=N, clusters=G, group='firm', n_firm=int(zp.firm.sum()), **KK)
            except BaseException as e: add(test='A2 pooled interacted 2SLS', beta=np.nan, se=np.nan, N=len(zp), note=str(e)[:80], **KK)
        # A3 s.24 phase-in (April 2017-2020): lettings 2013-2016 vs 2017-2021
        z3 = z[z.d.dt.year >= 2013].copy(); z3['post'] = (z3.d >= '2017-04-06').astype(float)
        for plab, pm in [('2013 to 5 Apr 2017', z3.post == 0), ('6 Apr 2017 to 2021', z3.post == 1)]:
            pyiv(z3[pm], f'A3 beta, lettings {plab}, all', group='all', **K)
            pyiv(z3[pm & (z3.firm == 0) & (z3.socpub == 0)], f'A3 beta, lettings {plab}, not in CCOD/OCOD', group='none', **K)
            pyiv(z3[pm & (z3.firm == 1)], f'A3 beta, lettings {plab}, company-let', group='firm', **K)
        zq = centre(z3[z3.socpub == 0])
        for a, bb in [('f', 'firm'), ('p', 'post')]: zq[f'lp{a}'] = zq.lpc * zq[bb]; zq[f'zz{a}'] = zq.zzc * zq[bb]
        zq['lpfp'] = zq.lpc * zq.firm * zq.post; zq['zzfp'] = zq.zzc * zq.firm * zq.post; zq['fp'] = zq.firm * zq.post
        try:
            b, V, N, G = iv2(zq, ['lp', 'lpp', 'lpf', 'lpfp'], ['zz', 'zzp', 'zzf', 'zzfp'], exog_extra='firm + fp')
            for nm, lab in [('lpp', 'change in beta after April 2017, non-company'), ('lpf', 'company minus non-company before April 2017'),
                            ('lpfp', 'difference-in-differences: (post - pre) company minus (post - pre) non-company')]:
                add(test=f'A3 pooled interacted 2SLS: {lab}', beta=float(b[nm]), se=float(np.sqrt(V.loc[nm, nm])), N=N, clusters=G, group=nm, n_firm=int(zq.firm.sum()), **K)
        except BaseException as e: add(test='A3 pooled interacted 2SLS', beta=np.nan, se=np.nan, N=len(zq), note=str(e)[:80], **K)
        # A3 rent level: company-let x post, given instrumented ln price
        try:
            m = pf.feols(f'lr ~ {CTRL} + C(zyear) + firm + fp | sector^yq | lp ~ zz', data=zq, **kw)
            add(test='A3 rent level: company-let x after April 2017 (log points), instrumented ln price held fixed', beta=float(m.coef()['fp']), se=float(m.se()['fp']), N=int(m._N),
                group='fp', firm_main=float(m.coef()['firm']), firm_main_se=float(m.se()['firm']), **K)
        except BaseException as e: add(test='A3 rent level', beta=np.nan, se=np.nan, N=len(zq), note=str(e)[:80], **K)
pd.DataFrame(ROWS).to_csv(O / 'Z_newdata_company_moktan.csv', index=False)

# ---------------- 9. optional: company split of rental anchoring with the new spells ----------------
if RP is not None:
    P = RP.reset_index(drop=True); P['pid'] = P.index
    O0, O1 = owner_at(P, 'start0'), owner_at(P, 'start')
    P['own0'] = O0.oid.reindex(P.index); P['own1'] = O1.oid.reindex(P.index)
    P['otype1'] = O1.otype.reindex(P.index).fillna(O0.otype.reindex(P.index))
    both, one = P.own0.notna() & P.own1.notna(), P.own0.notna() ^ P.own1.notna()
    P['own'] = np.select([both & (P.own0 == P.own1), both & (P.own0 != P.own1), one], ['a same owner', 'b owner change', 'c corporate owner at one date'], 'd not in CCOD/OCOD')
    P['otype_any'] = np.where(P.own == 'd not in CCOD/OCOD', 'none', P.otype1)
    P['own_firm'] = np.where((P.own == 'a same owner') & P.otype1.isin(FIRM), 'a same firm at both lettings',
                    np.where(P.own == 'd not in CCOD/OCOD', 'd not in CCOD/OCOD', np.where(P.otype_any.isin(FIRM), 'b/c firm, owner change or one date', 'e social or public body')))
    o1t = O1.otype.reindex(P.index)
    dg('relet pairs (rental anchoring sample): share with a private company owner at the new letting', float(o1t.isin(FIRM).mean()), cut='relet pairs', N=len(P),
       uk_company=float((o1t == 'UK company').mean()), overseas_company=float((o1t == 'overseas company').mean()), social_or_public=float(o1t.isin(SOCPUB).mean()),
       any_corporate_owner_at_either_letting=float((P.own != 'd not in CCOD/OCOD').mean()))
    for k in ['own', 'own_firm']: log('relet pairs by', k, P[k].value_counts().to_dict())
    pd.DataFrame(DG).to_csv(O / 'Z_newdata_company_diag.csv', index=False)
    z = P.copy(); z['gneg'] = np.minimum(z.g_la, 0); z['gpos'] = np.maximum(z.g_la, 0); z['lossd'] = (z.g_la < 0).astype(float); z['prem'] = z.dl - z.g_la
    AR = []
    def pooled(split, base, dep='prem'):
        d = z.copy(); levels = [g for g in sorted(d[split].unique()) if g != base]
        terms = []
        for i, gname in enumerate(levels):
            ind = (d[split] == gname).astype(float); d[f'G{i}'] = ind
            for v in ['gneg', 'gpos', 'lossd']: d[f'{v}_{i}'] = d[v] * ind
            terms += [f'G{i}', f'gneg_{i}', f'gpos_{i}', f'lossd_{i}']
        m = pf.feols(f"{dep} ~ gneg + gpos + lossd + {' + '.join(terms)} + lgap + C(bed) + C(ptype) + std | sector^q1", data=d, vcov={'CRV1': 'sector'}, fixef_rm='singleton')
        b, V, nm = m.coef(), m._vcov, list(m.coef().index)
        def lin(wts):
            a = np.zeros(len(nm))
            for k, w in wts.items(): a[nm.index(k)] = w
            return float(a @ b.values), float(np.sqrt(a @ V @ a))
        for i, gname in enumerate([base] + levels):
            sfx = {} if gname == base else {'gneg': f'gneg_{i-1}', 'gpos': f'gpos_{i-1}', 'lossd': f'lossd_{i-1}'}
            def w(v, coef=1.0): return {v: coef, **({sfx[v]: coef} if sfx else {})}
            sl, sls = lin(w('gneg')); sg, sgs = lin(w('gpos'))
            kk, kks = lin({**w('gneg'), **{k: -v for k, v in w('gpos').items()}})
            r = dict(split=split, group=gname, outcome=dep, N=int((d[split] == gname).sum()), N_loss=int(((d[split] == gname) & (d.lossd == 1)).sum()),
                     slope_loss=sl, se_loss=sls, slope_gain=sg, se_gain=sgs, kink=kk, se_kink=kks)
            if sfx:
                dk, dks = lin({sfx['gneg']: 1, sfx['gpos']: -1}); r.update(kink_minus_base=dk, se_kink_minus_base=dks)
            AR.append(r); log('anchoring pooled', {k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()})
    pooled('own', 'd not in CCOD/OCOD'); pooled('own_firm', 'd not in CCOD/OCOD'); pooled('otype_any', 'none')
    pd.DataFrame(AR).to_csv(O / 'Z_newdata_company_anchoring.csv', index=False)
log('done'); LOG.close()
