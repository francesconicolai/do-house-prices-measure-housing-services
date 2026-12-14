# Condition flags from listing text. For every Zoopla listing in data/base.parquet with a UPRN, the native description and
# feature bullets (LISTING_TRANSACTION_MECHANISMS_20261031/listings/native_chunks) are lower-cased and matched against
# phrase families calibrated on a 120,000-listing sample (scratch calibration: "in need of modernisation"-type phrases
# flag 5.9 percent of sale listings, with all 16 sampled matches genuine; rental listings almost never use them).
#   need_core   : in need of / requires / needs / would benefit from ... modernisation, updating, refurbishment, renovation,
#                 upgrading, redecoration, repair, restoration, improvement, attention; needs (some) work; TLC; un-modernised,
#                 not been modernised; renovation or modernisation project; doer-upper; dated kitchen/bathroom/decor
#   need_broad  : need_core or scope to improve / add value; cash buyers only / unmortgageable; subsidence, fire or flood
#                 damage, dry or wet rot, Japanese knotweed, damp problems; "huge/great/excellent potential"
#   refurb      : (recently/newly/fully/...) refurbished, renovated, modernised, updated, upgraded, redecorated, restored,
#                 refitted; plain refurbished/renovated/modernised/redecorated; new(ly fitted) kitchen, bathroom, boiler,
#                 roof, windows, carpets, central heating, shower room, en-suite, flooring
#   immac       : immaculate, pristine, show home, turn-key, move straight in, ready to move in
#   wellpres    : well / beautifully / nicely / superbly / immaculately / stunningly presented
#   estate      : probate, deceased, executor(s)
#   auction     : auction
# Output: data/listing_condition.parquet (one row per listing record).
import duckdb, time
from pathlib import Path
T = time.time(); H = Path(__file__).parent; D = Path('D:/Housing Analysis/HOUSING_YIELDS_20261104/data')
NC = 'D:/Housing Analysis/LISTING_TRANSACTION_MECHANISMS_20261031/listings/native_chunks'
c = duckdb.connect(); c.sql("set enable_progress_bar=false; set threads=8; set memory_limit='30GB'; set preserve_insertion_order=false")
W = "(modernis|moderniz|updat|refurbish|renovat|upgrad|redecorat|re-decorat|decorat|tlc|repair|restor|improvement|attention)"
NEED = ("\\b(in need of|requir(es|ing)|needs?|would benefit from|could benefit from|ripe for|crying out for|in want of)\\b[^.;!,]{0,30}?" + W
        + "|\\b(in need of|requir(es|ing)|needs?)\\s+(some |a little |a lot of |extensive |significant |general |full |complete |cosmetic |internal |major |considerable )?work\\b"
        + "|\\btlc\\b|tender loving care"
        + "|\\bun-?moderni[sz]ed\\b|\\b(not|never) (been )?(moderni[sz]ed|updated|refurbished|renovated)\\b|\\b(yet|needs|has yet) to be (moderni|updat|refurb|renovat)"
        + "|\\b(renovation|refurbishment|modernisation|modernization|restoration|improvement|updating) (project|opportunity|scheme)\\b|\\bdoer[- ]?upper\\b|\\bfixer[- ]?upper\\b"
        + "|\\b(somewhat|slightly|rather|now|a little|very|quite) dated\\b|\\bdated (kitchen|bathroom|d.cor|interior|fixtures|fittings|condition|throughout|accommodation|style)")
BROAD = ("\\bscope (to|for) (improve|improvement|update|updating|moderni|refurb|renovat|add(ing)? value)"
         + "|cash (buyers?|purchasers?|purchase) only|cash buyers? required|non[- ]?mortgage?able|un[- ]?mortgage?able"
         + "|\\bsubsidence\\b|fire[- ]damaged?\\b|flood[- ]damaged?\\b|\\bdry rot\\b|\\bwet rot\\b|japanese knotweed|\\bdamp (issues?|problems?)\\b"
         + "|\\b(huge|great|excellent|enormous|tremendous|massive|lots of|plenty of|real) potential\\b")
REFURB = ("\\b(recently|newly|fully|completely|tastefully|extensively|totally|sympathetically|thoroughly|lovingly|beautifully|stylishly|freshly|professionally|substantially) (been )?(refurbished|renovated|moderni[sz]ed|updated|upgraded|redecorated|re-decorated|restored|remodell?ed|refitted|re-fitted)\\b"
          + "|\\b(newly|freshly|recently) (decorated|painted|carpeted|re-carpeted)\\b"
          + "|\\b(refurbished|renovated|moderni[sz]ed|redecorated|re-decorated)\\b"
          + "|\\bnew(ly)? (fitted |installed |refitted |re-fitted )?(kitchen|bathroom|boiler|roof|windows|carpets|central heating|shower room|en-?suite|flooring|combi)\\b")
IMMAC = "\\bimmaculate(ly)?\\b|\\bpristine\\b|\\bshow ?home\\b|\\bturn-?key\\b|move straight in|ready to move (straight )?in|nothing to do but (move|unpack)|walk-?in condition"
WELL = "\\b(well|beautifully|nicely|superbly|immaculately|stunningly) presented\\b"
ESTATE = "\\bprobate\\b|\\bdeceased\\b|\\bexecutors?\\b"
AUCTION = "\\bauction\\b"
def lit(s): return "'" + s.replace("'", "''") + "'"
c.sql(f"create table K as select source_chunk, source_record_number, market from '{D}/base.parquet' where uprn is not null and market in ('rent','sale')")
print('keys', c.sql('select count(*) from K').fetchone()[0], flush=True)
c.sql(f"""copy (
  select k.source_chunk, k.source_record_number, k.market, length(x.t) text_len,
    regexp_matches(x.t, {lit(NEED)}) need_core,
    regexp_matches(x.t, {lit(NEED)}) or regexp_matches(x.t, {lit(BROAD)}) need_broad,
    regexp_matches(x.t, {lit(REFURB)}) refurb,
    regexp_matches(x.t, {lit(IMMAC)}) immac,
    regexp_matches(x.t, {lit(WELL)}) wellpres,
    regexp_matches(x.t, {lit(ESTATE)}) estate,
    regexp_matches(x.t, {lit(AUCTION)}) auction
  from (select source_chunk, source_record_number, lower(coalesce(description,'') || ' ' || coalesce(bullet_list,'')) t
        from read_parquet('{NC}/*.parquet')) x
  join K k using (source_chunk, source_record_number)
) to '{D}/listing_condition.parquet' (format parquet, compression zstd)""")
print(c.sql(f"""select market, count(*) n, avg((text_len >= 50)::int) has_text, avg(need_core::int) need_core, avg(need_broad::int) need_broad,
   avg(refurb::int) refurb, avg(immac::int) immac, avg(wellpres::int) wellpres, avg(estate::int) estate, avg(auction::int) auction
   from '{D}/listing_condition.parquet' group by 1""").df().round(4).to_string(index=False))
print(f'done in {time.time() - T:.0f}s')
