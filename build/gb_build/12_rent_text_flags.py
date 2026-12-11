import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
"""Rental listing text flags (cleaned copy of step 1 of top_rent_specific_content.py, which wrote this file).

Paper: Section 6. The flags define the standard-let sample of the reverse elasticity and the persistent covariance table
(03_two_markets/01_home_reverse.py, sample a_std: no sharers, students, short-let, company-let or bills-included flag at
the pair letting or at the other letting; referee test t05). They are also columns of the pre-trim pair file
(13_gbladder_pairs.py).

Seventeen regular expressions on the lower-cased listing text (description and bullet list) of every rental listing
record in base.parquet with a UPRN. One row per record, with the text length. No length screen is applied here.

Inputs:  BUILT/base.parquet (01_build_base.py); LINK/listings/native_chunks/*.parquet (listing text)
Outputs: BUILT/rent_text_flags.parquet
Run:     py replication/code/01_build/12_rent_text_flags.py --rebuild
         py replication/code/01_build/12_rent_text_flags.py --verify   (compare with BUILT, write nothing there;
         summary in output/logs/01_verify_12_rent_text_flags.csv)
"""
import pandas as pd
from config import BUILT, LINK, LOGS
from buildutil import require_rebuild, log, connect, compare

MODE = require_rebuild('12_rent_text_flags.py', verify=True)
FLAGS = {
    'furnished': r"\bfurnished\b", 'unfurnished': r"\bun-?furnished\b", 'part_furnished': r"\bpart(ly|-)? ?furnished\b",
    'bills_inc': r"\bbills? (are )?(included|inclusive|inc)\b|\binclusive of (all )?bills\b|\ball bills\b",
    'sharers': r"\bsharers?\b|\bhouse ?share\b|\bflat ?share\b|\bhmo\b|\bmulti(ple)?[- ]occupa",
    'students': r"\bstudents?\b|\buniversity\b|\bcampus\b", 'professionals': r"\bprofessionals?\b",
    'short_let': r"\bshort[- ]?(term|let)\b|\bholiday let\b|\bserviced\b", 'company_let': r"\bcompany lets?\b|\bcorporate\b",
    'pets': r"\bpets? (considered|allowed|welcome|negotiable)\b|\bpet[- ]friendly\b", 'no_dss': r"\bno dss\b|\bno housing benefit\b",
    'parking': r"\bparking\b|\bgarage\b|\boff[- ]road\b|\bdriveway\b", 'garden': r"\bgardens?\b|\bpatio\b|\bterrace\b|\bbalcony\b",
    # the character class holds an ASCII apostrophe and a right single quotation mark (U+2019), as in the original
    'transport': r"\bstation\b|\btube\b|\bunderground\b|\btram\b|\bminutes?['" + '’' + r"]? walk\b|\bcommut",
    'new_build': r"\bnew[- ]build\b|\bbrand new\b|\bnewly built\b",
    'ensuite': r"\ben[- ]?suite\b", 'period': r"\bperiod (property|features|home|house)\b|\bvictorian\b|\bedwardian\b|\bgeorgian\b",
}
lit = lambda s: "'" + s.replace("'", "''") + "'"
flag_sql = ',\n  '.join(f'regexp_matches(x.t, {lit(rx)}) {k}' for k, rx in FLAGS.items())
NC = (LINK / 'listings' / 'native_chunks').as_posix()

c = connect(threads=8, memory='24GB')
c.sql(f"create table K as select source_chunk, source_record_number from '{BUILT / 'base.parquet'}' where uprn is not null and market = 'rent'")
sql = f"""select k.source_chunk, k.source_record_number, length(x.t) text_len, {flag_sql}
  from (select source_chunk, source_record_number, lower(coalesce(description, '') || ' ' || coalesce(bullet_list, '')) t
        from read_parquet('{NC}/*.parquet')) x
  join K k using (source_chunk, source_record_number)"""
if MODE == 'rebuild':
    c.sql(f"copy ({sql}) to '{BUILT / 'rent_text_flags.parquet'}' (format parquet, compression zstd)")
    log('written', BUILT / 'rent_text_flags.parquet')
else:
    new = c.sql(sql).df(); old = pd.read_parquet(BUILT / 'rent_text_flags.parquet')
    for d in (new, old): d['fid'] = d.source_chunk + ':' + d.source_record_number.astype(str)
    # the original file can hold a record twice if base.parquet does; compare on unique ids and report the counts
    out = compare(new.drop_duplicates('fid'), old.drop_duplicates('fid'), 'fid', ['text_len'] + list(FLAGS), 'rent_text_flags.parquet')
    out.update(dup_new=int(new.fid.duplicated().sum()), dup_old=int(old.fid.duplicated().sum()))
    pd.DataFrame([out]).to_csv(LOGS / '01_verify_12_rent_text_flags.csv', index=False)
log('done')
