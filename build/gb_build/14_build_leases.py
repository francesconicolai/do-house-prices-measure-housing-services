# Build a lease table from HM Land Registry Registered Leases (full file, October 2026, Direct Use licence; downloaded
# by the user 2026-11-08 to D:/Housing Data/gb_hmlr_registered_leases/raw, SHA-256
# ae12e9419f7667c45eeb46bc5146ef9e7d0bdc0dd460e0e59e077c29d91c3015).
# Fields used: OS UPRN, Date of Lease, Term (free text, e.g. "99 years from 25 December 1902",
# "125 years from and including 1 January 2005", "999 years (less 1 day) from 29 September 1888",
# "125 years from the date of the lease"). Parsed into term_years and start date; expiry = start + term_years.
# The file is a snapshot of leases registered now: a lease replaced by an extension may be missing, so the lease in force
# at an earlier sale is taken as the one with the latest expiry among leases dated on or before the sale (see the
# estimation script). Output: data/leases.parquet (uprn, lease_date, term_years, start_d, expiry, term_text).
# Run with: py -I build_leases.py
import duckdb
import config
SRC = (config.RAW / 'gb_hmlr_registered_leases/extracted/LEASES_FULL_2026_10.csv').as_posix()
OUT = (config.BUILT / 'leases.parquet').as_posix()
c = duckdb.connect(); c.sql("set enable_progress_bar=false; set threads=8; set memory_limit='24GB'")
c.sql(f"""create table L as select "OS UPRN" uprn_s, "Date of Lease" dl, "Term" term, "Unique Identifier" uid
  from read_csv('{SRC}', all_varchar=true, header=true, ignore_errors=true, null_padding=true)
  where "Unique Identifier" is not null and "Unique Identifier" != 'Row Count:'""")
print('rows', c.sql('select count(*) from L').fetchone()[0])
c.sql(r"""create table P as select
   try_cast(uprn_s as bigint) uprn, try_strptime(dl, '%d-%m-%Y')::date lease_date, term,
   try_cast(regexp_extract(term, '^\s*(\d{1,4})\s*years?', 1) as int) term_years,
   regexp_extract(term, '(\d{1,2})(?:st|nd|rd|th)?\s+(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{4})', 0) start_txt,
   regexp_matches(lower(term), 'date (of|hereof|of the lease)|the date hereof') from_lease_date,
   regexp_extract(term, '(\d{1,2}[/.]\d{1,2}[/.]\d{4})', 1) start_num,
   regexp_extract(term, '(?i)\bto\s+(?:and\s+including\s+)?(\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]+\s+\d{4})', 1) end_txt
 from L""")
c.sql(r"""create table Q as select *, coalesce(
     try_strptime(regexp_replace(start_txt, '(\d)(st|nd|rd|th)', '\1'), '%d %B %Y')::date,
     try_strptime(replace(start_num, '.', '/'), '%d/%m/%Y')::date,
     case when from_lease_date then lease_date end) start_d,
   try_strptime(regexp_replace(end_txt, '(\d)(st|nd|rd|th)', '\1'), '%d %B %Y')::date end_d from P""")
# explicit end date wins; otherwise start + term; "from X to Y" terms have no year count
c.sql("""create table R as select uprn, lease_date, coalesce(term_years, date_diff('year', start_d, end_d)) term_years, start_d,
   coalesce(end_d, start_d + to_years(term_years)) expiry, term term_text from Q""")
print(c.sql("""select count(*) n, avg((uprn is not null)::int) has_uprn, avg((lease_date is not null)::int) has_date,
  avg((term_years is not null)::int) has_years, avg((start_d is not null)::int) has_start, avg((expiry is not null)::int) has_expiry
  from R""").df().round(3).to_string())
print(c.sql("select term_text from R where expiry is null and term_text is not null using sample 15 rows").df().to_string(max_colwidth=100))
print(c.sql("select quantile_cont(term_years, [.1,.25,.5,.75,.9]) from R").fetchone())
c.sql(f"copy (select * from R where uprn is not null and expiry is not null) to '{OUT}' (format parquet)")
print('written', c.sql(f"select count(*), count(distinct uprn) from '{OUT}'").fetchone())
