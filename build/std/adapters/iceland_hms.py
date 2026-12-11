# Adapter: iceland_hms (std/SPEC.md section 9). HMS purchase register (kaupskra) and registered residential leases
# (leiguskra), same property unit (FASTNUM). Written 14 November 2026.
#
# What it does. Maps every residential sale and every residential lease of the raw HMS files to the common record of
# SPEC section 2 (one row per observation, side 'price' or 'rent'), so that the engine can form same-unit pairs and both
# instruments (another sale, another letting) itself. Nothing is paired or trimmed here.
#
# Inputs (read only):
#   D:/Housing Data/is_hms_kaupskra_20261114/kaupskra.csv      purchase contracts 2006-01 to 2026-11 (download 2026-11-14)
#   D:/Housing Data/is_hms_kaupskra/raw/leiguskra.csv          registered leases, issue dates 2011-2023 (publisher file 2024-07-25)
#   D:/Housing Data/is_hms_stadfangaskra_20261114/raw/Stadfangaskra.csv   current address register (HEINUM -> ISN93 point)
#   D:/Housing Data/is_hms_kaupskra/raw/stadfangaskra_mirror_flother/stadfangaskra.csv  Jan 2022 snapshot (fallback points)
#   D:/Housing Data/is_hms_kaupskra/raw/lmi_wfs_Hagstofan__smasvaedi_2021/*.geojson     205 small areas (EPSG:3057)
# Cleaning (definitions follow intl/iceland/is_build.py and intl/nordic_si_ladder/is_build_v2.py, re-implemented here):
#   sales: residential TEGUND (Fjolbyli = flat; Einbyli, Serbyli = house); HMS usable flag (ONOTHAEFUR_SAMNINGUR = 0);
#   completed unit (FULLBUID = 1); single-unit deed (document key EMNR + SKJALANUMER); price, date and FASTNUM present;
#   floor area 15-400 m2 (flats) or 30-1000 m2 (houses); exact duplicates (unit, date, price) dropped.
#   leases: residential TEGUND; HMS usable flag; single-unit lease document (EMNR + SKJALNR); rent, date, FASTNUM present;
#   exact duplicates (type, unit, date, rent) dropped with a content-based choice. Leases of part of a unit (leased area
#   below 80 percent of the registered unit area when both are known) are KEPT with flag_nonstandard_let = True.
#   No percentile trim (the engine applies SPEC 3.7).
# Geography: unit FASTNUM; small area smsv 2021 by point-in-polygon of the address point (current register, else the
#   2022 snapshot); larger statistical area tlsv and the parent labels from the small-area attributes; postcode; municipality
#   (SVFN, 4 digits); region (landshluti, from the first SVFN digit, as std/geo/_scripts/geo_iceland_hms.py); national.
#   Field names match std/geo/iceland_hms_levels.csv so that common.attach_bands fills the band codes.
# Output: D:/Housing Analysis/STD_20261114/records/iceland_hms.parquet and iceland_hms_meta.json; std/adapters/
#   iceland_hms_REPORT.md. Run from the project root: py std/adapters/iceland_hms.py
import sys, json, glob, time, hashlib
from pathlib import Path
import numpy as np, pandas as pd, duckdb
from matplotlib.path import Path as MPath

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'std'))
try:
    import common
except Exception:  # validated again by the engine
    common = None

SLUG = 'iceland_hms'
ADAPTER_VERSION = '1.1 (2026-11-15)'
OUT = Path('D:/Housing Analysis/STD_20261114/records')
KAUP = 'D:/Housing Data/is_hms_kaupskra_20261114/kaupskra.csv'
LEIG = 'D:/Housing Data/is_hms_kaupskra/raw/leiguskra.csv'
ADDR_NEW = 'D:/Housing Data/is_hms_stadfangaskra_20261114/raw/Stadfangaskra.csv'
ADDR_OLD = 'D:/Housing Data/is_hms_kaupskra/raw/stadfangaskra_mirror_flother/stadfangaskra.csv'
SMSV_GLOB = 'D:/Housing Data/is_hms_kaupskra/raw/lmi_wfs_Hagstofan__smasvaedi_2021/*.geojson'
REG = {"0": "Capital region", "1": "Capital region", "2": "Southwest", "3": "West", "4": "Westfjords",
       "5": "Northwest", "6": "Northeast", "7": "East", "8": "South"}
GEO = ['geo_small_area_smsv_2021', 'geo_larger_area_tlsv', 'geo_postcode', 'geo_municipality', 'geo_region_landshluti',
       'geo_national']
SCHEMA = ['dataset', 'obs_id', 'object_id', 'object_level', 'side', 'concept', 'date', 'period', 'value_nominal',
          'deposit_nominal', 'value_real', 'currency', 'type', 'floor_area_m2', 'bedrooms', 'rooms', 'built_year',
          'floor_level', 'new_build', 'flag_regulated', 'flag_social', 'flag_nonstandard_let', 'flag_renewal',
          'band_B1', 'band_B2', 'band_B3', 'band_B4', 'band_B5', 'cluster', 'weight', 'wave']
T0 = time.time()
def log(*a): print(f'[{time.time()-T0:5.0f}s]', *a, flush=True)


def sha256(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 24), b''): h.update(b)
    return h.hexdigest()


def smsv_map():
    """HEINUM -> smsv (and tlsv) by point-in-polygon; current register first, Jan 2022 snapshot as fallback."""
    new = pd.read_csv(ADDR_NEW, usecols=['HEINUM', 'HNIT'], dtype=str)
    xy = new.HNIT.str.extract(r'POINT\s*\(\s*([-0-9.]+)\s+([-0-9.]+)\s*\)')
    new = pd.DataFrame({'HEINUM': new.HEINUM.str.strip(), 'x': pd.to_numeric(xy[0], errors='coerce'),
                        'y': pd.to_numeric(xy[1], errors='coerce'), 'src': 'register_20261114'}).dropna()
    old = pd.read_csv(ADDR_OLD, encoding='latin-1', usecols=['HEINUM', 'X_ISN93', 'Y_ISN93']).dropna()
    old = pd.DataFrame({'HEINUM': old.HEINUM.astype('int64').astype(str), 'x': old.X_ISN93, 'y': old.Y_ISN93,
                        'src': 'mirror_2022'})
    ad = pd.concat([new, old[~old.HEINUM.isin(new.HEINUM)]]).drop_duplicates('HEINUM').reset_index(drop=True)
    pts = ad[['x', 'y']].values
    ad['smsv'] = None
    props = []
    for fn in sorted(glob.glob(SMSV_GLOB)):
        for ft in json.load(open(fn, encoding='utf-8'))['features']:
            p = ft['properties']; props.append(dict(smsv=p['smsv'], tlsv=p['tlsv']))
            g = ft['geometry']; polys = g['coordinates'] if g['type'] == 'MultiPolygon' else [g['coordinates']]
            inside = np.zeros(len(pts), bool)
            for poly in polys:
                m = MPath(np.array(poly[0])[:, :2]).contains_points(pts)
                for hole in poly[1:]: m &= ~MPath(np.array(hole)[:, :2]).contains_points(pts)
                inside |= m
            ad.loc[inside & ad.smsv.isna().values, 'smsv'] = p['smsv']
    P = pd.DataFrame(props).drop_duplicates('smsv')
    ad = ad.merge(P, on='smsv', how='left')
    log('addresses', len(ad), 'with small area', ad.smsv.notna().mean().round(4), 'by source', ad.src.value_counts().to_dict())
    return ad[['HEINUM', 'smsv', 'tlsv', 'src']]


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    c = duckdb.connect(); c.sql("set enable_progress_bar=false; set threads=8; set memory_limit='16GB'")
    for t, f in [('K', KAUP), ('L', LEIG)]:
        c.sql(f"create view {t}0 as select * from read_csv('{f}', delim=';', header=true, all_varchar=true, encoding='latin-1')")
        cols = [x[0] for x in c.sql(f"describe {t}0").fetchall()]
        c.sql(f"create table {t} as select " + ', '.join(f'nullif(trim("{x}"), \'\') "{x}"' for x in cols) + f" from {t}0")
    drops = []
    def n(t): return c.sql(f"select count(*) from {t}").fetchone()[0]
    def step(side, reason, before, after):
        drops.append(dict(side=side, reason=reason, dropped=n(before) - n(after), remaining=n(after)))
        log(side, reason, drops[-1])
    NUM = lambda x: f"try_cast({x} as double)"
    PT = "case when TEGUND like 'Fj%' then 'flat' when TEGUND like 'Einb%' or TEGUND like 'S%rb%' then 'house' end"

    # ------------------------------------------------------------------ sales
    c.sql("create table KDOC as select EMNR, SKJALANUMER, count(*) nd from K group by all")
    c.sql(f"""create table S0 as select FAERSLUNUMER sid, FASTNUM fastnum, HEINUM heinum, POSTNR postnr, lpad(SVFN, 4, '0') svfn,
        try_cast(substr(UTGDAG,1,10) as date) d, 1000 * {NUM('KAUPVERD')} price, 1000 * {NUM('FASTEIGNAMAT')} amat,
        try_cast(BYGGAR as int) yb, FEPILOG fepilog, {NUM('EINFLM')} fa, {NUM('LOD_FLM')} lot, try_cast(FJHERB as int) rooms,
        TEGUND tegund, FULLBUID fullbuid, ONOTHAEFUR_SAMNINGUR bad, nd, {PT} ptype
        from K join KDOC using (EMNR, SKJALANUMER)""")
    c.sql("create table S1 as select * from S0 where ptype is not null"); step('price', 'not a residential unit (TEGUND not Fjolbyli/Einbyli/Serbyli)', 'S0', 'S1')
    c.sql("create table S2 as select * from S1 where bad = '0'"); step('price', 'HMS unusable for statistics (family, part share, multi-unit, other non-market)', 'S1', 'S2')
    c.sql("create table S3 as select * from S2 where fullbuid = '1'"); step('price', 'unit not completed (FULLBUID = 0)', 'S2', 'S3')
    c.sql("create table S4 as select * from S3 where nd = 1"); step('price', 'multi-unit deed (EMNR + SKJALANUMER on several rows)', 'S3', 'S4')
    c.sql("create table S5 as select * from S4 where price > 0 and d is not null and fastnum is not null"); step('price', 'missing price, date or FASTNUM', 'S4', 'S5')
    c.sql("""create table S6 as select * from S5 where (ptype='flat' and fa between 15 and 400) or (ptype='house' and fa between 30 and 1000)""")
    step('price', 'floor area outside 15-400 m2 (flats) / 30-1000 m2 (houses)', 'S5', 'S6')
    c.sql("create table S7 as select * from S6 qualify row_number() over (partition by fastnum, d, price order by sid) = 1")
    step('price', 'exact duplicate (unit, date, price)', 'S6', 'S7')
    # unit attributes (current register values) from the latest residential kaupskra row of each unit, any flag
    # Fix pass 2026-11-15: unusable and multi-unit deeds carry the area of the whole building or lot (up to 145,000 m2),
    # so the unit's own area (EINFLM) is taken only from usable single-unit deeds and within the type bounds used for sales.
    c.sql("""create table U as select fastnum, heinum, postnr, svfn, yb, fepilog, rooms, tegund, ptype,
             case when bad = '0' and nd = 1 and ((ptype='flat' and fa between 15 and 400) or (ptype='house' and fa between 30 and 1000)) then fa end fa,
             lot from S1
             qualify row_number() over (partition by fastnum order by d desc nulls last, sid desc) = 1""")
    c.sql("""create table UA as select fastnum, fa ufa from S1 where bad = '0' and nd = 1 and
             ((ptype='flat' and fa between 15 and 400) or (ptype='house' and fa between 30 and 1000))
             qualify row_number() over (partition by fastnum order by d desc nulls last, sid desc) = 1""")

    # ------------------------------------------------------------------ leases
    c.sql("create table LDOC as select EMNR, SKJALNR, count(*) nd from L group by all")
    c.sql(f"""create table R0 as select LEIGUSAMNINGUR rid, FASTNUM fastnum, HEINUM heinum_r, POSTNUMER postnr_r, lpad(SVFN, 4, '0') svfn_r,
        try_cast(substr(UTGAFUDAGUR,1,10) as date) d, try_cast(substr(DAGSFRA,1,10) as date) dfrom, try_cast(substr(DAGSTIL,1,10) as date) dto,
        {NUM('HEILDARVERD')} mrent, {NUM('STAERD')} rfa, try_cast(FJ_HERBERGI as int) rooms_r, OTIMABUNDID openended,
        coalesce(VISITALA, 'na') visitala, TEGUND tegund_r, ONOTHAEFUR_SAMNINGUR bad, nd, {PT} ptype_r
        from L join LDOC using (EMNR, SKJALNR)""")
    c.sql("create table R1 as select * from R0 where ptype_r is not null"); step('rent', 'not a residential unit (TEGUND)', 'R0', 'R1')
    c.sql("create table R2 as select * from R1 where bad = '0'"); step('rent', 'HMS unusable for statistics', 'R1', 'R2')
    c.sql("create table R3 as select * from R2 where nd = 1"); step('rent', 'multi-unit lease document (EMNR + SKJALNR)', 'R2', 'R3')
    c.sql("create table R4 as select * from R3 where mrent > 0 and d is not null and fastnum is not null"); step('rent', 'missing rent, date or FASTNUM', 'R3', 'R4')
    c.sql("""create table R5 as select * from R4 qualify row_number() over (partition by ptype_r, fastnum, d, mrent
             order by (openended is null), (visitala = 'na'), openended, visitala, rooms_r nulls last, rfa nulls last, rid) = 1""")
    step('rent', 'exact duplicate (type, unit, date, rent); content-based choice', 'R4', 'R5')

    # ------------------------------------------------------------------ records
    sales = c.sql("""select 'S' || sid obs_id, fastnum object_id, 'price' side, 'transaction' concept, null x_concept_detail, d date, price value_nominal,
        ptype "type", fa floor_area_m2, rooms, yb built_year, try_cast(substr(fepilog, 3, 2) as int) floor_level,
        case when yb is not null then year(d) - yb <= 1 end new_build, false flag_nonstandard_let,
        heinum, postnr, svfn, tegund trait_tegund, lot trait_lot_m2, amat x_assessed_at_sale,
        null::date x_lease_start, null::date x_lease_end, null x_open_ended, null x_indexation, null::double x_leased_area_m2
        from S7""").df()
    rents = c.sql("""select 'L' || r.rid obs_id, r.fastnum object_id, 'rent' side, 'contract_stock' concept, 'contract_registered_partial' x_concept_detail, r.d date, 12 * r.mrent value_nominal,
        r.ptype_r "type", coalesce(ua.ufa, case when (r.ptype_r='flat' and r.rfa between 15 and 400) or (r.ptype_r='house' and r.rfa between 30 and 1000) then r.rfa end) floor_area_m2, coalesce(u.rooms, r.rooms_r) rooms, u.yb built_year,
        try_cast(substr(u.fepilog, 3, 2) as int) floor_level, null::boolean new_build,
        (ua.ufa > 0 and r.rfa > 0 and r.rfa / ua.ufa < 0.8) flag_nonstandard_let,
        coalesce(r.heinum_r, u.heinum) heinum, coalesce(r.postnr_r, u.postnr) postnr, coalesce(nullif(r.svfn_r, '0000'), u.svfn, r.svfn_r) svfn,
        r.tegund_r trait_tegund, u.lot trait_lot_m2, null::double x_assessed_at_sale,
        r.dfrom x_lease_start, r.dto x_lease_end, r.openended x_open_ended, r.visitala x_indexation, r.rfa x_leased_area_m2
        from R5 r left join U u using (fastnum) left join UA ua using (fastnum)""").df()
    # Reykjavik leases carry SVFN '0' (-> '0000', Reykjavik's code); the register code is preferred when present.
    df = pd.concat([sales, rents], ignore_index=True)
    df['flag_nonstandard_let'] = df.flag_nonstandard_let.fillna(False).astype(bool)
    ad = smsv_map()
    df = df.merge(ad.rename(columns={'HEINUM': 'heinum'}), on='heinum', how='left')
    df['geo_small_area_smsv_2021'] = df.smsv
    df['geo_larger_area_tlsv'] = df.tlsv
    df['geo_postcode'] = df.postnr
    df['geo_municipality'] = df.svfn
    df['geo_region_landshluti'] = df.svfn.str[0].map(REG)
    df['geo_national'] = 'IS'
    df['trait_addr_point_source'] = df.src
    # categorical versions of the traits for C2 (missing kept as its own category instead of dropping rows)
    df['trait_rooms_cat'] = df.rooms.clip(upper=6).astype('Int64').astype(str).replace('<NA>', 'na')
    df['trait_floor_cat'] = df.floor_level.clip(upper=4).astype('Int64').astype(str).replace('<NA>', 'na')
    yb = df.built_year.where(df.built_year.between(1800, 2030))
    df['trait_built_band'] = pd.cut(yb, [0, 1939, 1959, 1969, 1979, 1989, 1999, 2009, 2100],
                                    labels=['<1940', '1940-59', '1960s', '1970s', '1980s', '1990s', '2000s', '2010+']).astype(str).replace('nan', 'na')
    df['dataset'] = SLUG; df['object_level'] = 'unit'; df['currency'] = 'ISK'; df['weight'] = 1.0
    df['date'] = pd.to_datetime(df.date)
    df['period'] = df.date.dt.year.astype(str) + 'Q' + df.date.dt.quarter.astype(str)
    df['deposit_nominal'] = np.nan; df['bedrooms'] = np.nan; df['wave'] = None
    df['flag_regulated'] = False; df['flag_social'] = False; df['flag_renewal'] = None
    # identical monthly rent to the previous registered lease of the same unit (possible re-registration of a tenancy)
    r = df[df.side == 'rent'].sort_values(['object_id', 'date', 'obs_id'])
    prev = r.groupby('object_id').value_nominal.shift()
    df.loc[r.index, 'x_same_rent_as_prev'] = (r.value_nominal == prev) & prev.notna()
    df['x_same_rent_as_prev'] = df.x_same_rent_as_prev.astype('boolean')
    df['cluster'] = df.geo_larger_area_tlsv.where(df.geo_larger_area_tlsv.notna(), 'pc' + df.geo_postcode.fillna('na'))
    if common is not None:
        df['value_real'], cpi_note = common.cpi_deflate(df.value_nominal, df.period, 'ISL')
        for b in ['B1', 'B2', 'B3', 'B4', 'B5']: df[f'band_{b}'] = None
        df, band_info = common.attach_bands(df, SLUG, GEO)
    else:
        df['value_real'] = np.nan; cpi_note = 'common.py missing'; band_info = {}
        for b in ['B1', 'B2', 'B3', 'B4', 'B5']: df[f'band_{b}'] = None
    for f in ['new_build', 'flag_renewal']: df[f] = df[f].astype('boolean')
    extra = sorted(c_ for c_ in df.columns if c_.startswith(('trait_', 'x_')))
    df = df[SCHEMA + GEO + extra].sort_values(['side', 'object_id', 'date', 'obs_id']).reset_index(drop=True)
    return finish(df, drops, cpi_note, band_info)


def finish(df, drops, cpi_note, band_info):
    cfg = json.loads((ROOT / 'std' / 'configs' / f'{SLUG}.json').read_text(encoding='utf-8'))
    if common is not None:
        val = common.validate_records(df, cfg, raise_on_error=True)
    else:
        val = {'errors': [], 'warnings': ['common.py not found; validated by the engine'], 'n': len(df)}
    f = OUT / f'{SLUG}.parquet'
    df.to_parquet(f, index=False)
    src = {p: dict(bytes=Path(p).stat().st_size, sha256=sha256(p)) for p in [KAUP, LEIG, ADDR_NEW, ADDR_OLD] + sorted(glob.glob(SMSV_GLOB))}
    meta = dict(dataset=SLUG, adapter=f'std/adapters/{SLUG}.py', adapter_version=ADAPTER_VERSION, built=time.strftime('%Y-%m-%d %H:%M'),
                records=str(f), records_sha256=sha256(f), rows=len(df), rows_by_side=df.side.value_counts().to_dict(),
                sources=src, dropped=drops, validation=val, cpi=cpi_note, bands=band_info)
    (OUT / f'{SLUG}_meta.json').write_text(json.dumps(meta, indent=1, default=str), encoding='utf-8')
    log('wrote', f, len(df), df.side.value_counts().to_dict())
    return str(f)


# ---------------------------------------------------------------------- diagnostics for the REPORT (not results)
STDLET = "not (coalesce(flag_nonstandard_let, false) or coalesce(flag_regulated, false) or coalesce(flag_social, false))"


def diagnostics(path, cells, rent_concepts, price_concepts, rent_extra='true'):
    """Counts, same-object pairs, instrument availability and a descriptive within-cell OLS slope (sanity check only)."""
    c = duckdb.connect(); c.sql("set enable_progress_bar=false; set threads=8; set memory_limit='24GB'")
    c.sql(f"create table D as select * from '{path}'")
    o = {}
    o['by_side_concept_type'] = c.sql("""select side, concept, "type", count(*) n, count(distinct object_id) objects,
        round(median(value_nominal)) median_value from D group by all order by all""").df()
    o['by_side_year'] = c.sql("select year(date)::varchar yr, side, count(*) n from D group by all order by all").df().pivot(index='yr', columns='side', values='n').fillna(0).astype(int).reset_index()
    o['flags'] = c.sql("""select side, count(*) n, sum(flag_nonstandard_let::int) nonstandard_let, sum(flag_regulated::int) regulated,
        sum(flag_social::int) social, sum(coalesce(flag_renewal, false)::int) renewal, sum((object_id is null)::int) no_object_id,
        sum((new_build)::int) new_build from D group by 1 order by 1""").df()
    rc = ', '.join(f"'{x}'" for x in rent_concepts); pc = ', '.join(f"'{x}'" for x in price_concepts)
    c.sql(f"create table R as select * from D where side = 'rent' and object_id is not null and concept in ({rc}) and {STDLET} and not coalesce(flag_renewal, false) and ({rent_extra})")
    c.sql(f"create table S as select * from D where side = 'price' and object_id is not null and concept in ({pc})")
    cs = ', '.join(f's.{x}' for x in cells)
    c.sql(f"""create table P0 as select r.obs_id rid, r.object_id, r.date rd, r.value_nominal rent, s."type", s.obs_id sid, s.date sd,
        s.value_nominal price, s.cluster, {cs}, abs(datediff('day', r.date, s.date)) agap
        from R r join S s on s.object_id = r.object_id and abs(datediff('day', r.date, s.date)) <= 365
        qualify row_number() over (partition by r.obs_id order by agap, s.date, s.obs_id) = 1""")
    c.sql("create table P as select * from P0 qualify row_number() over (partition by sid order by agap, rd, rid) = 1")
    c.sql("""create table PI as select p.sid, bool_or(o.date < least(p.rd, p.sd) - interval 365 day) prev_sale,
        bool_or(o.date > greatest(p.rd, p.sd) + interval 365 day) next_sale from P p join S o on o.object_id = p.object_id and o.obs_id <> p.sid group by 1""")
    # SPEC 10.11: the other letting must be a distinct tenancy (not an exact repeat of the previous registered rent)
    G = "abs(datediff('day', o.date, p.rd))"
    c.sql(f"""create table RI as select p.sid, bool_or({G} >= 180 and not coalesce(o.x_same_rent_as_prev, false)) d180,
        bool_or({G} >= 365 and not coalesce(o.x_same_rent_as_prev, false)) d365, bool_or({G} >= 400 and not coalesce(o.x_same_rent_as_prev, false)) d400,
        bool_or({G} >= 400) any400 from P p join R o on o.object_id = p.object_id and o.obs_id <> p.rid group by 1""")
    o['pairs'] = c.sql("""select p."type", count(*) pairs_one_per_sale, count(distinct p.object_id) objects,
        sum(coalesce(pi.prev_sale or pi.next_sale, false)::int) price_instrument, sum(coalesce(pi.prev_sale, false)::int) prev_sale,
        sum(coalesce(ri.d180, false)::int) rent_instr_distinct_180d, sum(coalesce(ri.d365, false)::int) rent_instr_distinct_365d,
        sum(coalesce(ri.d400, false)::int) rent_instr_distinct_400d, sum(coalesce(ri.any400, false)::int) rent_instr_any_400d,
        sum(coalesce((pi.prev_sale or pi.next_sale) and ri.d180, false)::int) both_instruments,
        round(median(p.agap)) median_gap_days from P p left join PI pi using (sid) left join RI ri using (sid) group by rollup (1) order by 1""").df()
    o['pairs_rent_records'] = c.sql('select count(*) from P0').fetchone()[0]
    o['objects_both_sides'] = c.sql('select count(*) from (select object_id from R intersect select object_id from S)').fetchone()[0]
    P = c.sql('select * from P').df()
    P['lr'] = np.log(P.rent); P['lp'] = np.log(P.price); P['yr'] = pd.to_datetime(P.sd).dt.year
    keep = np.ones(len(P), bool)
    for v in ['lr', 'lp']:
        g = P.groupby(['yr', 'type'])[v]
        keep &= P[v].between(g.transform(lambda s: s.quantile(.01)), g.transform(lambda s: s.quantile(.99))).values
    P = P[keep]
    rows = []
    for cell in cells:
        for t in ['pooled'] + sorted(P['type'].dropna().unique()):
            z = P if t == 'pooled' else P[P['type'] == t]
            z = z.dropna(subset=[cell]).copy()
            z['g'] = z[cell].astype(str) + '|' + z.yr.astype(str) + '|' + z['type'].astype(str)
            z = z[z.groupby('g').g.transform('size') > 1]
            if len(z) < 30: rows.append(dict(cell=f'{cell} x sale year', sample=t, N=len(z))); continue
            x = z.lp - z.groupby('g').lp.transform('mean'); y = z.lr - z.groupby('g').lr.transform('mean')
            b = (x * y).sum() / (x * x).sum(); e = y - b * x
            cl = z.cluster.fillna('na'); G = cl.nunique()
            s = (x * e).groupby(cl).sum()
            se = np.sqrt((s ** 2).sum() * G / max(G - 1, 1)) / (x * x).sum()
            rows.append(dict(cell=f'{cell} x sale year', sample=t, N=len(z), cells=z.g.nunique(), clusters=G, ols_slope=round(b, 3), cluster_se=round(se, 3)))
    o['sanity'] = pd.DataFrame(rows)
    return o


def fmt(v):
    if v is None or (isinstance(v, float) and np.isnan(v)): return ''
    if isinstance(v, (int, np.integer)): return f'{v:,}'
    if isinstance(v, (float, np.floating)): return f'{int(v):,}' if float(v).is_integer() else f'{v:.3f}'
    return str(v)


def md_table(d):
    d = d.copy()
    cols = [str(x) for x in d.columns]
    lines = ['| ' + ' | '.join(cols) + ' |', '|' + '---|' * len(cols)]
    for _, r in d.iterrows():
        lines.append('| ' + ' | '.join(fmt(v) for v in r.values) + ' |')
    return '\n'.join(lines)


RENT_EXTRA = 'true'
LEDGER_TEXT = """Existing V2 ledger (results/ledger/iceland_hms.csv, intl/nordic_si_ladder/ladder_v2.py), flats, same property,
small area (smsv 2021) x sale year: C0 OLS all pairs 0.505 (N 8,838); C0 forward IV other sale 0.550 (N 6,744); C1 forward
IV 0.195; C2 forward IV 0.136 (N 6,744); C2 both-way IV 0.167 / 0.399, product 0.067 (N 3,843, other lease with a different
rent). Postcode x sale year C0 OLS 0.496 (N 9,263). The descriptive C0 slope above (flats, small area x sale year) is
comparable to the C0 OLS all-pairs row: 0.516 vs 0.505.

Expected differences from the ledger:
- Sales come from the 2026-11-14 kaupskra copy (the ledger used 2026-10-24); 897 more contracts, none relevant to the
  2011-2023 lease overlap except a few late-registered ones.
- Part-unit leases (leased area below 80 percent of the unit) were dropped by the ledger build; here they are kept and
  flagged (flag_nonstandard_let). The main sample of the engine drops them, so pairs should match.
- No trim here; the ledger trimmed ln price and ln rent within year x type on the clean universes (sales and leases),
  whereas this check trims within the pair sample by sale year x type. SPEC 3.7 says period x type; the engine decides.
- Small areas: the ledger used the January 2022 address snapshot (units with later addresses had no small area); here the
  current register (2026-11-14) assigns them, so the small-area samples are slightly larger.
- Pairs here: one per sale, nearest lease within 365 days; the ledger's pair rule is the same.
- Rent instrument: the ledger required a different rent from the pair rent; SPEC 10.11 excludes other leases that repeat
  the previous registered rent of the unit exactly (x_same_rent_as_prev; 16,890 of 100,463 leases). The two rules differ
  only when a repeat sits elsewhere in the unit's sequence, so counts are close but not identical.
- Rent concept (SPEC 10.15): common.py does not accept 'contract_registered_partial', so rents carry concept
  'contract_stock' with x_concept_detail = 'contract_registered_partial' (coordinator instruction)."""

DECISIONS = """Decisions:
Settled by the coordinator (SPEC 10.11, 10.15, 10.16) and implemented: Iceland stays Tier 1 with a reliability cap and is
not pooled with market contract rents; rent concept recorded as contract_stock + x_concept_detail
'contract_registered_partial' because common.py's concept list lacks the new value (common.py should add it, then the
adapter switches back); distinct-tenancy rent instrument via x_same_rent_as_prev; multi-unit lease documents and deeds
dropped and counted. Small-area results are not published until the LMI boundary licence is confirmed.
Still open for the user:
1. HMS 'unusable' sales (40,769 residential rows: family transfers, part shares, other non-market) are dropped, not
   flagged, because SPEC has no price-side flag.
2. Traits are current register values for both sides (not at the transaction date); new_build is derived (sale year -
   year built <= 1)."""


def report(path=None):
    path = path or str(OUT / f'{SLUG}.parquet')
    meta = json.loads((OUT / f'{SLUG}_meta.json').read_text(encoding='utf-8'))
    cfg = json.loads((ROOT / 'std' / 'configs' / f'{SLUG}.json').read_text(encoding='utf-8'))
    o = diagnostics(path, ['geo_small_area_smsv_2021', 'geo_larger_area_tlsv', 'geo_postcode'], cfg['rent_concepts_main'], cfg['price_concepts_main'], RENT_EXTRA)
    src = '\n'.join(f"- {k} ({v['bytes']:,} bytes, sha256 {v['sha256']})" for k, v in meta['sources'].items())
    dr = md_table(pd.DataFrame(meta['dropped']))
    val = meta['validation']
    txt = f"""# Adapter report: {SLUG}

Adapter `std/adapters/{SLUG}.py`, version {meta['adapter_version']}, built {meta['built']}. Config `std/configs/{SLUG}.json`.
Records `{meta['records']}` (sha256 {meta['records_sha256']}), {meta['rows']:,} rows. Validation with
`std/common.py validate_records`: errors {val['errors'] or 'none'}; warnings: {'; '.join(val['warnings'])}.
CPI: {meta['cpi']}. Bands: {json.dumps(meta['bands'])}.

Everything below is a description of the records. The slope is a sanity check, not a result.

## Sources
{src}

Licence: HMS open data (reuse with attribution to HMS); Stadfangaskra snapshot 2022 CC BY 4.0; LMI small-area boundary
terms unconfirmed. Microdata are not redistributed.

## Rows by side, concept and type
{md_table(o['by_side_concept_type'])}

## Rows by year (contract or issue date)
{md_table(o['by_side_year'])}

## Flags
{md_table(o['flags'])}

flag_nonstandard_let = part of a unit let (leased area below 80 percent of the registered unit area). flag_social,
flag_regulated: not observable (False). flag_renewal: not observed (null).

## Dropped rows by reason (raw file -> records)
{dr}

## Same-object pairs and instruments (main samples: standard lets, contract_new rents, transaction prices)
Rent records with a same-unit sale within 365 days: {o['pairs_rent_records']:,}. Units with at least one main-sample sale
and one main-sample lease (any distance): {o['objects_both_sides']:,}. Pairs below keep one lease per sale (nearest), as
in the V2 ladder. price_instrument = another sale more than 365 days from both pair dates (prev_sale: before both).
rent_instr_distinct_180d = another main-sample letting of the object at least 180 days from the pair letting that
does not repeat the previous registered rent exactly (SPEC 10.11, x_same_rent_as_prev); 365d and 400d are the
robustness gaps; rent_instr_any_400d (any other letting >= 400 days, repeats allowed) is the old Taiwan ledger rule.
Main samples exclude renewals (flag_renewal True; SPEC 10.12). both_instruments uses the 180-day distinct rule.

{md_table(o['pairs'])}

## Descriptive within-cell OLS slope (sanity check, not a result)
ln(12 x monthly rent) on ln(price), one pair per sale, no controls, cell x sale year x type effects, singletons dropped,
1st/99th percentile trim of ln rent and ln price within sale year x type in the pair sample, SE clustered on the
record cluster field (tlsv, else postcode).

{md_table(o['sanity'])}

## Comparison with the existing ledger
{LEDGER_TEXT}

## Problems found
- Leases end in 2023 (2023 partial: 3,404 records); no public lease microdata after 2023.
- 12,550 lease rows are on multi-unit lease documents and cannot be allocated (dropped).
- 23,874 leases (24 percent) let part of a unit (flagged). Most are rooms or parts of large units.
- 16,890 leases repeat the previous lease's rent of the same unit (possible re-registrations of one tenancy).
- 710 sales and 2 leases have no small area (address not in either register or outside the polygons).
- The registry's 'rooms' field is missing for about 13 percent; categorical trait columns keep 'na' as a category.

## Decisions
{DECISIONS}
"""
    (ROOT / 'std' / 'adapters' / f'{SLUG}_REPORT.md').write_text(txt, encoding='utf-8')
    log('report written')
    return o


if __name__ == '__main__':
    if '--report' not in sys.argv:
        build()
    report()
