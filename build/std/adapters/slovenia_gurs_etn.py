# Adapter: slovenia_gurs_etn (std/SPEC.md section 9). GURS ETN real estate market register, sales (kupoprodajni posli)
# and lettings (najemni posli) of the same building part (dwelling). Written 14 November 2026.
#
# What it does. Maps every dwelling sale and every dwelling letting of the ETN files (extract 2026-10-18) to the common
# record of SPEC section 2, so that the engine forms same-dwelling pairs and both instruments itself. Nothing is paired or
# trimmed here.
#
# Inputs (read only, CC BY 4.0, GURS):
#   D:/Housing Data/si_gurs_etn/raw/etn_sales/extracted/*/ (POSLI deal table, DELISTAVB building-part lines), 2007-2026
#   D:/Housing Data/si_gurs_etn/raw/etn_rents/extracted/*/ (POSLI contract table, DELISTAVB rented-space lines), 2013-2026
#   D:/Housing Data/si_gurs_etn/raw/mass_valuation/extracted/ (EV snapshot 2026-10-24): stavba (building -> municipality,
#     coordinates), del_stavbe + del_stavbe_enota (generalised value), imetnik/pravica_lastnistva + oseba (current owners,
#     used only to derive a public-owner boolean; no personal data are written)
#   D:/Housing Data/si_gurs_etn/raw/rpe_spatial_units/extracted/ (settlements, statistical and cohesion regions polygons)
# Definitions follow intl/slovenia/si_build.py and intl/nordic_si_ladder/si_build_v2.py (re-implemented, not imported):
#   sales: building-part type 1 (house) or 2 (flat); deal with exactly one building part; open-market sale
#   (VRSTA_KUPOPRODAJNEGA_POSLA 1); basic contract (VRSTA_AKTA 1, annexes dropped); not 'other deal' (TRZNOST 3); whole
#   part sold (1/1); dwelling key, date 2007-2026, price, floor area, completed building; floor area 15-400 m2 (flats) or
#   30-1000 m2 (houses); exact duplicates (dwelling, date, price) dropped.
#   lettings: rented-space type 1, 2 or 16 (rooms; kept, flag_nonstandard_let); contract with exactly one rented space;
#   basic contract (annexes dropped); dwelling key, rent > 0, contract date (else start date) 2007-2026; duplicates
#   (dwelling, date, rent, letting type) dropped with a content-based choice. Letting type 1 (open market) is the standard
#   let; 2 (related parties), 4 (other paid letting), TRZNOST 3 (other deal), part of a dwelling let and rooms are
#   flag_nonstandard_let; 3 (denationalised dwellings) is flag_regulated; 5 (rent set by law, non-profit) is
#   flag_regulated and flag_social.
# Geography: dwelling (KO-building-part), building (KO-building), 1 km grid (EPSG:3794), cadastral municipality KO,
#   settlement (point in polygon of the EV building point), municipality (EV building table), statistical region and
#   cohesion region (municipality parents in std/geo/slovenia_gurs_etn_units.parquet, else point in polygon), national.
#   Field names and codes follow std/geo/slovenia_gurs_etn_levels.csv so that common.attach_bands fills the band codes.
# Output: D:/Housing Analysis/STD_20261114/records/slovenia_gurs_etn.parquet and _meta.json; std/adapters/
#   slovenia_gurs_etn_REPORT.md. Run from the project root: py std/adapters/slovenia_gurs_etn.py
import sys, json, glob, time, hashlib, struct
from pathlib import Path
import numpy as np, pandas as pd, duckdb
import shapely
from shapely.geometry import Polygon, MultiPolygon

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'std'))
try:
    import common
except Exception:
    common = None

SLUG = 'slovenia_gurs_etn'
ADAPTER_VERSION = '1.0 (2026-11-14)'
OUT = Path('D:/Housing Analysis/STD_20261114/records')
R = 'D:/Housing Data/si_gurs_etn/raw'
MV = f'{R}/mass_valuation/extracted/EV_SLO_EVIDENCA_VREDNOTENJA_'
RPE = f'{R}/rpe_spatial_units/extracted/RPE_SLO_PROSTORSKE_ENOTE_'
GEO = ['geo_building', 'geo_grid1k', 'geo_cadastral_municipality_KO', 'geo_settlement', 'geo_municipality',
       'geo_statistical_region', 'geo_cohesion_region', 'geo_national']
GEO_UNITS = ROOT / 'std' / 'geo' / 'slovenia_gurs_etn_units.parquet'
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


# ---------------------------------------------------------------------- shapefile readers (polygons with holes)
def read_dbf(fn, enc='cp1250'):
    f = open(fn, 'rb'); h = f.read(32); nrec, hl, rl = struct.unpack('<IHH', h[4:12]); fields = []
    while True:
        b = f.read(32)
        if b[0] == 13: break
        fields.append((b[:11].split(b'\0')[0].decode(), b[16]))
    f.seek(hl); rows = []
    for _ in range(nrec):
        r = f.read(rl); p = 1; o = {}
        for nm, ln in fields: o[nm] = r[p:p + ln].decode(enc, 'replace').strip('\x00 '); p += ln
        rows.append(o)
    return rows


def read_shp(fn):
    """Polygons from a shapefile; rings oriented clockwise are shells, counter-clockwise rings are holes of the last shell."""
    b = open(fn, 'rb').read(); pos = 100; out = []
    while pos < len(b):
        _, clen = struct.unpack('>ii', b[pos:pos + 8]); rec = b[pos + 8: pos + 8 + 2 * clen]; pos += 8 + 2 * clen
        if struct.unpack('<i', rec[:4])[0] == 0: out.append(None); continue
        nparts, npts = struct.unpack('<ii', rec[36:44]); parts = list(struct.unpack(f'<{nparts}i', rec[44:44 + 4 * nparts]))
        pts = np.frombuffer(rec[44 + 4 * nparts: 44 + 4 * nparts + 16 * npts], dtype='<f8').reshape(-1, 2)
        rings = [pts[parts[k]: parts[k + 1] if k + 1 < nparts else npts] for k in range(nparts)]
        shells = []
        for r in rings:
            if len(r) < 4: continue
            area2 = np.sum(r[:-1, 0] * r[1:, 1] - r[1:, 0] * r[:-1, 1])
            if area2 < 0 or not shells: shells.append([r, []])   # clockwise = shell
            else: shells[-1][1].append(r)
        polys = [Polygon(s, h).buffer(0) for s, h in shells]
        out.append(shapely.unary_union(polys))
    return out


def assign(points_xy, layer, code_field):
    """Code of the polygon containing each point (first match), via an STRtree."""
    recs = read_dbf(glob.glob(f'{RPE}{layer}_20261018/*poligon.dbf')[0]); geoms = read_shp(glob.glob(f'{RPE}{layer}_20261018/*poligon.shp')[0])
    ok = [i for i, g in enumerate(geoms) if g is not None]
    tree = shapely.STRtree([geoms[i] for i in ok])
    P = shapely.points(points_xy[:, 0], points_xy[:, 1])
    pi, gi = tree.query(P, predicate='within')
    code = np.full(len(P), None, dtype=object)
    first = pd.Series(gi, index=pi).groupby(level=0).first()
    code[first.index.values] = [recs[ok[g]][code_field] for g in first.values]
    return code, recs


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    c = duckdb.connect(); c.sql("set enable_progress_bar=false; set threads=8; set memory_limit='24GB'")
    def v(t, g): c.sql(f"create view {t} as select *, filename fn from read_csv('{R}/{g}', header=true, all_varchar=true, union_by_name=true, filename=true)")
    v('SPv', 'etn_sales/extracted/*/*KPP_KPP_POSLI*.csv'); v('SDv', 'etn_sales/extracted/*/*KPP_KPP_DELISTAVB*.csv')
    v('RPv', 'etn_rents/extracted/*/*NP_NP_POSLI*.csv'); v('RDv', 'etn_rents/extracted/*/*NP_NP_DELISTAVB*.csv')
    for t in ['SP', 'SD', 'RP', 'RD']: c.sql(f"create table {t} as select * from {t}v")
    dup = {t: c.sql(f"select count(*) - count(distinct ID_POSLA) from {t}").fetchone()[0] for t in ['SP', 'RP']}
    log('raw rows', {t: c.sql(f'select count(*) from {t}').fetchone()[0] for t in ['SP', 'SD', 'RP', 'RD']}, 'duplicate deal ids', dup)
    # a deal id in more than one annual file: keep the record from the latest file (the files are cumulative extracts)
    c.sql("create or replace table SP as select * from SP qualify row_number() over (partition by ID_POSLA order by fn desc) = 1")
    c.sql("create or replace table RP as select * from RP qualify row_number() over (partition by ID_POSLA order by fn desc) = 1")
    c.sql("create or replace table SD as select * exclude (rn) from (select *, dense_rank() over (partition by ID_POSLA order by fn desc) rn from SD) where rn = 1")
    c.sql("create or replace table RD as select * exclude (rn) from (select *, dense_rank() over (partition by ID_POSLA order by fn desc) rn from RD) where rn = 1")
    drops = []
    def n(t): return c.sql(f"select count(*) from {t}").fetchone()[0]
    def step(side, reason, before, after):
        drops.append(dict(side=side, reason=reason, dropped=n(before) - n(after), remaining=n(after))); log(side, drops[-1])
    NUM = lambda x: f"try_cast(replace({x}, ',', '.') as double)"
    DT = lambda x: f"try_strptime({x}, '%d.%m.%Y')::date"

    # ------------------------------------------------------------------ sales
    c.sql("create table SDN as select ID_POSLA, count(*) nl from SD group by 1")
    c.sql(f"""create table S0 as select p.ID_POSLA sid, p.VRSTA_KUPOPRODAJNEGA_POSLA vrsta, p.TRZNOST_POSLA trz, p.VRSTA_AKTA akta,
        {DT('p.DATUM_SKLENITVE_POGODBE')} d, {NUM('p.POGODBENA_CENA_ODSKODNINA')} price, p.VKLJUCENOST_DDV vat_incl,
        p.POSREDOVANJE_NEPREMICNINSKE_AGENCIJE agency,
        try_cast(d.SIFRA_KO as int) ko_i, try_cast(d.STEVILKA_STAVBE as int) st_i, try_cast(d.STEVILKA_DELA_STAVBE as int) del_i,
        d.VRSTA_DELA_STAVBE vds, d.PRODANI_DELEZ_DELA_STAVBE delez, try_cast(d.LETO_IZGRADNJE_DELA_STAVBE as int) yb,
        d.STAVBA_JE_DOKONCANA dokoncana, d.NOVOGRADNJA novo,
        coalesce(nullif({NUM('d.POVRSINA_DELA_STAVBE')}, 0), nullif({NUM('d.UPORABNA_POVRSINA')}, 0), {NUM('d.PRODANA_POVRSINA')}) fa,
        try_cast(d.STEVILO_SOB as int) rooms, d.LEGA_DELA_STAVBE_V_STAVBI lega, try_cast(d.NADSTROPJE_DELA_STAVBE as int) nadstr,
        {NUM('d.E_CENTROID')} e, {NUM('d.N_CENTROID')} nn, nl
        from SP p join SD d using (ID_POSLA) join SDN using (ID_POSLA) where d.VRSTA_DELA_STAVBE in ('1', '2')""")
    drops.append(dict(side='price', reason='raw: deals in POSLI / building-part lines in DELISTAVB / lines of houses or flats',
                      dropped=None, remaining=f"{n('SP')} / {n('SD')} / {n('S0')}"))
    c.sql("create table S1 as select * from S0 where nl = 1"); step('price', 'deal with more than one building part (price not allocable)', 'S0', 'S1')
    c.sql("create table S2 as select * from S1 where vrsta = '1'"); step('price', 'not an open-market sale (auction, forced, related parties, leasing, building right, expropriation)', 'S1', 'S2')
    c.sql("create table S3 as select * from S2 where akta = '1'"); step('price', 'annex, not the basic contract', 'S2', 'S3')
    c.sql("create table S4 as select * from S3 where coalesce(trz, '') <> '3'"); step('price', "TRZNOST 3 'other deal'", 'S3', 'S4')
    c.sql("create table S5 as select * from S4 where delez = '1/1'"); step('price', 'share sold not 1/1', 'S4', 'S5')
    c.sql("""create table S6 as select * from S5 where ko_i is not null and st_i is not null and del_i is not null and d between '2007-01-01' and '2026-12-31'
             and price > 0 and fa is not null and coalesce(dokoncana, '1') <> '0'""")
    step('price', 'missing key, date outside 2007-2026, no price or area, building not completed', 'S5', 'S6')
    c.sql("create table S7 as select * from S6 where (vds = '2' and fa between 15 and 400) or (vds = '1' and fa between 30 and 1000)")
    step('price', 'floor area outside 15-400 m2 (flats) / 30-1000 m2 (houses)', 'S6', 'S7')
    c.sql("create table S8 as select * from S7 qualify row_number() over (partition by ko_i, st_i, del_i, d, price order by sid) = 1")
    step('price', 'exact duplicate (dwelling, date, price)', 'S7', 'S8')

    # ------------------------------------------------------------------ lettings
    c.sql("create table RDN as select ID_POSLA, count(*) nl from RD group by 1")
    c.sql(f"""create table R0 as select p.ID_POSLA rid, p.VRSTA_NAJEMNEGA_POSLA vrsta, p.TRZNOST_POSLA trz, p.VRSTA_AKTA akta,
        coalesce({DT('p.DATUM_SKLENITVE_POGODBE')}, {DT('p.DATUM_ZACETKA_NAJEMA')}) d, {DT('p.DATUM_ZACETKA_NAJEMA')} dstart,
        {DT('p.DATUM_PRENEHANJA_NAJEMA')} dend, try_cast(p.TRAJANJE_NAJEMA as int) dur, {NUM('p.POGODBENA_NAJEMNINA')} mrent,
        {DT('p.DATUM_ZADNJE_SPREMEMBE_POSLA')} chg, p.VKLJUCENOST_OBRATOVALNIH_STROSKOV_V_NAJEMNINO costs_incl, p.VKLJUCENOST_DDV vat_incl,
        p.CAS_NAJEMA term, p.POSREDOVANJE_NEPREMICNINSKE_AGENCIJE agency,
        try_cast(d.SIFRA_KO as int) ko_i, try_cast(d.STEVILKA_STAVBE as int) st_i, try_cast(d.STEVILKA_DELA_STAVBE as int) del_i,
        d.VRSTA_ODDANIH_PROSTOROV vop, d.DEJANSKA_RABA_DELA_STAVBE raba, d.OPREMLJENOST_ODDANIH_PROSTOROV furn,
        {NUM('d.POVRSINA_ODDANIH_PROSTOROV')} rfa, {NUM('d.POVRSINA_DELA_STAVBE')} pfa, {NUM('d.UPORABNA_POVRSINA_DELA_STAVBE')} upfa,
        d.POVRSINA_ODDANIH_PROSTOROV_ENAKA_DELU_STAVBE whole, try_cast(d.LETO_IZGRADNJE_STAVBE as int) yb, try_cast(d.STEVILO_SOB as int) rooms,
        d.LEGA_DELA_STAVBE_V_STAVBI lega, {NUM('d.E_CENTROID')} e, {NUM('d.N_CENTROID')} nn, nl
        from RP p join RD d using (ID_POSLA) join RDN using (ID_POSLA) where d.VRSTA_ODDANIH_PROSTOROV in ('1', '2', '16')""")
    drops.append(dict(side='rent', reason='raw: contracts in POSLI / rented-space lines in DELISTAVB / lines of houses, flats or rooms',
                      dropped=None, remaining=f"{n('RP')} / {n('RD')} / {n('R0')}"))
    c.sql("create table R1 as select * from R0 where nl = 1"); step('rent', 'contract with more than one rented space (rent not allocable)', 'R0', 'R1')
    c.sql("create table R2 as select * from R1 where akta = '1'"); step('rent', 'annex, not the basic contract', 'R1', 'R2')
    c.sql("create table R3 as select * from R2 where ko_i is not null and st_i is not null and del_i is not null and mrent > 0 and d between '2007-01-01' and '2026-12-31'")
    step('rent', 'missing key, rent <= 0, contract date outside 2007-2026', 'R2', 'R3')
    c.sql("""create table R4 as select *, row_number() over (partition by ko_i, st_i, del_i, d, mrent, vrsta, vop
             order by (furn is null), (costs_incl is null), chg desc nulls last, furn, costs_incl, term, rfa, rid) rk from R3""")
    c.sql("create table R5 as select * exclude (rk) from R4 where rk = 1"); step('rent', 'exact duplicate (dwelling, date, rent, letting type, space type); content-based choice', 'R3', 'R5')

    # ------------------------------------------------------------------ public owner flag and generalised value (EV, 2026)
    c.sql(f"create table ST as select try_cast(RPE_OBCINE_SIFRA as int) obc, try_cast(KO_SIFKO as int) ko_i, try_cast(STEV_ST as int) st_i, EID_STAVBA, try_cast(E as double) e, try_cast(N as double) nn from read_csv('{MV}stavba_20261024.csv', header=true, all_varchar=true)")
    c.sql(f"create table DS as select EID_DEL_STAVBE, EID_STAVBA, try_cast(STEV_DST as int) del_i from read_csv('{MV}del_stavbe_20261024.csv', header=true, all_varchar=true)")
    c.sql(f"create table EN as select EID_DEL_STAVBE, try_cast(POSPLOSENA_VREDNOST as double) gval from read_csv('{MV}del_stavbe_enota_20261024.csv', header=true, all_varchar=true)")
    c.sql(f"create table OS as select ID_OSEBA, upper(IME) ime from read_csv('{MV}oseba_20261024.csv', header=true, all_varchar=true)")
    c.sql(f"""create table IM as select i.ID_OSEBA, coalesce(i.EID_DEL_STAVBE, p.EID_DEL_STAVBE) EID_DEL_STAVBE
              from read_csv('{MV}imetnik_lastnistva_20261024.csv', header=true, all_varchar=true) i
              left join read_csv('{MV}pravica_lastnistva_20261024.csv', header=true, all_varchar=true) p using (PRAVICA_LASTNISTVA_ID)
              where coalesce(i.EID_DEL_STAVBE, p.EID_DEL_STAVBE) is not null and p.DATUM_IZBRISA is null""")
    PUB = "(ime like '%OBČINA%' or ime like '%STANOVANJSKI SKLAD%' or ime like 'REPUBLIKA SLOVENIJA%' or ime like '%JAVNI%SKLAD%' or ime like '%JAVNO PODJETJE%')"
    c.sql(f"""create table OWN as select i.EID_DEL_STAVBE, max(case when {PUB} then 1 else 0 end) pub, max(case when o.ID_OSEBA is not null then 1 else 0 end) legal
              from IM i left join OS o using (ID_OSEBA) group by 1""")
    c.sql("""create table VAL as select s.ko_i, s.st_i, d.del_i, max(e.gval) gval, max(coalesce(o.pub, 0))::boolean pub, max(coalesce(o.legal, 0))::boolean legal
             from DS d join ST s using (EID_STAVBA) left join EN e using (EID_DEL_STAVBE) left join OWN o using (EID_DEL_STAVBE) group by 1, 2, 3""")
    c.sql("create table KOMUN as select ko_i, mode(obc) obc from ST where obc is not null group by 1")
    c.sql("create table STB as select ko_i, st_i, max(obc) obc, avg(e) e, avg(nn) nn from ST where e > 0 group by 1, 2")

    # ------------------------------------------------------------------ records
    sales = c.sql("""select 'S' || sid obs_id, ko_i, st_i, del_i, 'price' side, 'transaction' concept, d "date", price value_nominal,
        case when vds = '2' then 'flat' else 'house' end "type", fa floor_area_m2, rooms, yb built_year, nadstr floor_level,
        case when novo = '1' then true when novo = '0' then false end new_build, false flag_regulated, false flag_social,
        false flag_nonstandard_let, lega trait_lega, null trait_furnished, null trait_costs_included, vat_incl x_vat_included,
        agency x_agency, null x_letting_type, null x_term, null::date x_lease_start, null::date x_lease_end, null::int x_duration,
        null::double x_rented_area_m2, e, nn from S8""").df()
    rents = c.sql("""select 'L' || rid obs_id, ko_i, st_i, del_i, 'rent' side, 'contract_new' concept, d "date", 12 * mrent value_nominal,
        case when vop = '2' then 'flat' when vop = '1' then 'house' when raba like '2%' then 'flat' when raba like '1%' then 'house' else 'other' end "type",
        coalesce(nullif(pfa, 0), nullif(upfa, 0), rfa) floor_area_m2, rooms, yb built_year, null::int floor_level, null::boolean new_build,
        vrsta in ('3', '5') flag_regulated, vrsta = '5' flag_social,
        (vrsta in ('2', '4') or coalesce(trz, '') = '3' or vop = '16' or whole = '0'
         or (rfa > 0 and coalesce(least(nullif(pfa, 0), nullif(upfa, 0)), 0) > 0 and rfa / least(nullif(pfa, 0), nullif(upfa, 0)) < 0.8)) flag_nonstandard_let,
        lega trait_lega, furn trait_furnished, costs_incl trait_costs_included, vat_incl x_vat_included, agency x_agency,
        vrsta x_letting_type, term x_term, dstart x_lease_start, dend x_lease_end, dur x_duration, rfa x_rented_area_m2, e, nn from R5""").df()
    df = pd.concat([sales, rents], ignore_index=True)
    df['flag_nonstandard_let'] = df.flag_nonstandard_let.fillna(False).astype(bool)
    df['x_room_let'] = (df.side == 'rent') & df.obs_id.isin(c.sql("select 'L' || rid from R5 where vop = '16'").df().iloc[:, 0])
    # locations: EV building point (current cadastre), else the ETN line centroid
    stb = c.sql('select * from STB').df(); km = c.sql('select * from KOMUN').df()
    df = df.merge(stb.rename(columns={'e': 'be', 'nn': 'bn', 'obc': 'bobc'}), on=['ko_i', 'st_i'], how='left').merge(km, on='ko_i', how='left')
    val = c.sql('select * from VAL').df()
    df = df.merge(val, on=['ko_i', 'st_i', 'del_i'], how='left')
    df['x'] = df.be.where(df.be > 0, df.e); df['y'] = df.bn.where(df.bn > 0, df.nn)
    df['object_id'] = df.ko_i.astype('Int64').astype(str) + '-' + df.st_i.astype('Int64').astype(str) + '-' + df.del_i.astype('Int64').astype(str)
    df['geo_building'] = df.ko_i.astype('Int64').astype(str) + '-' + df.st_i.astype('Int64').astype(str)
    ok = df.x.notna() & df.y.notna() & (df.x > 0) & (df.y > 0)
    df['geo_grid1k'] = None
    df.loc[ok, 'geo_grid1k'] = (df.x[ok] // 1000).astype(int).astype(str) + '_' + (df.y[ok] // 1000).astype(int).astype(str)
    df['geo_cadastral_municipality_KO'] = df.ko_i.astype('Int64').astype(str)
    obc = df.bobc.fillna(df.obc)
    df['geo_municipality'] = obc.map(lambda v: None if pd.isna(v) else f'{int(v):03d}')
    # settlement: point in polygon of distinct building points; code = municipality (3 digits) + settlement number (3 digits),
    # the convention of std/geo/slovenia_gurs_etn_units.parquet
    B = df.loc[ok, ['geo_building', 'x', 'y']].drop_duplicates('geo_building').reset_index(drop=True)
    xy = B[['x', 'y']].values
    eid, nrec = assign(xy, 'naselja', 'EID_NASELJ')
    orec = read_dbf(glob.glob(f'{RPE}obcine_20261018/*poligon.dbf')[0])
    obc_of = {r['EID_OBCINA']: int(r['SIFRA']) for r in orec}
    nas = {r['EID_NASELJ']: (obc_of.get(r['EID_OBCINA']), int(r['SIFRA'])) for r in nrec}
    B['geo_settlement'] = [None if e is None or nas.get(e, (None,))[0] is None else f'{nas[e][0]:03d}{nas[e][1]:03d}' for e in eid]
    sreg, _ = assign(xy, 'statisticne_regije', 'SIFRA')
    B['sreg_pip'] = [None if v is None else f'{int(v):02d}' for v in sreg]
    log('building points', len(B), 'with settlement', B.geo_settlement.notna().mean().round(4), 'with region', B.sreg_pip.notna().mean().round(4))
    df = df.merge(B[['geo_building', 'geo_settlement', 'sreg_pip']], on='geo_building', how='left')
    # regions from the municipality parents in std/geo (consistent with the band tables), else point in polygon
    if GEO_UNITS.exists():
        U = pd.read_parquet(GEO_UNITS); U = U[U.level == 'municipality'].set_index('unit_code')
        df['geo_statistical_region'] = df.geo_municipality.map(U.parent_statistical_region).fillna(df.sreg_pip)
        coh = df.geo_municipality.map(U.parent_cohesion_region)
    else:
        df['geo_statistical_region'] = df.sreg_pip; coh = pd.Series(None, index=df.index, dtype=object)
    WEST = {'08', '09', '11', '12'}   # Osrednjeslovenska, Gorenjska, Goriska, Obalno-kraska = Zahodna Slovenija (SI04)
    df['geo_cohesion_region'] = coh.fillna(df.geo_statistical_region.map(lambda r: None if r is None or pd.isna(r) else ('SI04' if r in WEST else 'SI03')))
    df['geo_national'] = 'SI'
    df['x_public_owner_2026'] = df.pub.astype('boolean'); df['x_legal_person_owner_2026'] = df.legal.astype('boolean')
    df['x_ev_generalised_value_2026'] = df.gval
    df['trait_rooms_cat'] = df.rooms.clip(upper=6).astype('Int64').astype(str).replace('<NA>', 'na')
    yb = df.built_year.where(df.built_year.between(1500, 2030))
    df['trait_built_band'] = pd.cut(yb, [0, 1918, 1945, 1960, 1970, 1980, 1990, 2000, 2010, 2100],
                                    labels=['<=1918', '1919-45', '1946-60', '1961-70', '1971-80', '1981-90', '1991-2000', '2001-10', '2011+']).astype(str).replace('nan', 'na')
    df['trait_lega'] = df.trait_lega.fillna('na').str.strip().str.lower()
    df['dataset'] = SLUG; df['object_level'] = 'unit'; df['currency'] = 'EUR'; df['weight'] = 1.0
    df['date'] = pd.to_datetime(df['date'])
    df['period'] = df.date.dt.year.astype(str) + 'Q' + df.date.dt.quarter.astype(str)
    df['deposit_nominal'] = np.nan; df['bedrooms'] = np.nan; df['wave'] = None; df['flag_renewal'] = None
    r = df[df.side == 'rent'].sort_values(['object_id', 'date', 'obs_id'])
    prev = r.groupby('object_id').value_nominal.shift()
    df.loc[r.index, 'x_same_rent_as_prev'] = (r.value_nominal == prev) & prev.notna()
    # SPEC 10.14: rent series complete from 2013-07; earlier lettings kept with a flag (out of the main rows)
    df['x_before_complete_reporting'] = (df.side == 'rent') & (df.date < '2013-07-01')
    df['cluster'] = df.geo_municipality.where(df.geo_municipality.notna(), 'ko' + df.geo_cadastral_municipality_KO)
    if common is not None:
        df['value_real'], cpi_note = common.cpi_deflate(df.value_nominal, df.period, 'SVN')
        for b in ['B1', 'B2', 'B3', 'B4', 'B5']: df[f'band_{b}'] = None
        # band codes = the admin field of the level assigned to each band in std/geo/<slug>_levels.csv (exact, rather than
        # the KO-parent approximation attach_bands would use for the finest level)
        lv = common.geo_levels(SLUG)
        if lv is not None:
            for _, row in lv[lv.band_primary.astype(str).isin(['True', 'true', '1'])].iterrows():
                if f'geo_{row.level}' in df.columns: df[f'band_{row.band}'] = df[f'geo_{row.level}']
        df, band_info = common.attach_bands(df, SLUG, GEO)
    else:
        df['value_real'] = np.nan; cpi_note = 'common.py missing'; band_info = {}
        for b in ['B1', 'B2', 'B3', 'B4', 'B5']: df[f'band_{b}'] = None
    for f in ['new_build', 'flag_renewal']: df[f] = df[f].astype('boolean')
    df['x_same_rent_as_prev'] = df.x_same_rent_as_prev.astype('boolean')
    extra = sorted(c_ for c_ in df.columns if c_.startswith(('trait_', 'x_')) and c_ not in ('x', 'x_'))
    df = df[SCHEMA + GEO + extra].sort_values(['side', 'object_id', 'date', 'obs_id']).reset_index(drop=True)
    return finish(df, drops, cpi_note, band_info)


def finish(df, drops, cpi_note, band_info):
    cfg = json.loads((ROOT / 'std' / 'configs' / f'{SLUG}.json').read_text(encoding='utf-8'))
    val = common.validate_records(df, cfg, raise_on_error=True) if common is not None else {'errors': [], 'warnings': ['common.py not found'], 'n': len(df)}
    f = OUT / f'{SLUG}.parquet'
    df.to_parquet(f, index=False)
    files = sorted(glob.glob(f'{R}/etn_sales/*.zip') + glob.glob(f'{R}/etn_rents/*.zip'))
    files += [f'{MV}{t}_20261024.csv' for t in ['stavba', 'del_stavbe', 'del_stavbe_enota', 'oseba', 'imetnik_lastnistva', 'pravica_lastnistva']]
    files += sorted(glob.glob(f'{RPE}naselja_20261018/*poligon.*') + glob.glob(f'{RPE}obcine_20261018/*poligon.*') + glob.glob(f'{RPE}statisticne_regije_20261018/*poligon.*') + glob.glob(f'{RPE}kohezijske_regije_20261018/*poligon.*'))
    src = {p.replace('\\', '/'): dict(bytes=Path(p).stat().st_size, sha256=sha256(p)) for p in files if p.endswith(('.zip', '.csv', '.shp', '.dbf'))}
    meta = dict(dataset=SLUG, adapter=f'std/adapters/{SLUG}.py', adapter_version=ADAPTER_VERSION, built=time.strftime('%Y-%m-%d %H:%M'),
                records=str(f), records_sha256=sha256(f), rows=len(df), rows_by_side=df.side.value_counts().to_dict(),
                sources=src, source_note='ETN zips hashed (the CSVs read are their extracted members, extract 2026-10-18)',
                dropped=drops, validation=val, cpi=cpi_note, bands=band_info)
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


RENT_EXTRA = "date >= DATE '2013-07-01'"   # SPEC 10.14
LICENCE = """CC BY 4.0, GURS (Surveying and Mapping Authority of the Republic of Slovenia), ETN/KN/RN/RPE extract 2026-10-18,
EV 2026-10-24. KN/EV ownership tables hold personal data: only a public-owner and a legal-person boolean are derived and
nothing identifying is written. Microdata are not redistributed."""
FLAGTEXT = """flag_nonstandard_let = letting type 2 (related parties) or 4 (other paid letting), TRZNOST 3, room let (space type 16)
or part of the dwelling let. flag_regulated = type 3 (denationalised) or 5 (rent set by law); flag_social = type 5.
flag_renewal: not observed (null)."""
CELLS = ['geo_grid1k', 'geo_cadastral_municipality_KO', 'geo_municipality']
CLUSTERTEXT = 'municipality'
LEDGER_TEXT = """Existing V2 ledger (results/ledger/slovenia_gurs_etn.csv, intl/nordic_si_ladder/ladder_v2.py), flats, same property,
C0 OLS all pairs: 1 km grid x sale year 0.552 (N 4,325); KO x sale year 0.554 (N 4,890); municipality x sale year 0.593
(N 5,415). Forward IV other sale, KO x sale year: C0 0.539, C1 0.264, C2 0.109 (N 1,274). Both-way C2 KO: 0.213 / 0.085
(N 503, other letting with a different rent). The descriptive C0 slopes above are close to the C0 OLS rows (0.547,
0.549, 0.589 on N 4,097, 4,646, 5,102 with rents from 2013-07; 0.547, 0.548, 0.585 on N 4,298, 4,869, 5,385 with all
rent dates, as in the ledger).

Expected differences from the ledger:
- Same raw extract (2026-10-18) and the same sale rules, so the sale universe is identical before trims (138,704 clean
  sales before the trim, as in intl/slovenia/README.md).
- Lettings: the ledger kept open-market (type 1) whole-dwelling lettings only and dropped the rest; here every letting of
  a dwelling or room is kept and the non-market and partial ones are flagged, so the standard-let pool should be close
  (187,935 standard lettings here before trims; the README reports 187,571 after duplicates, before its per-m2 trim).
  The small difference comes from the duplicate rule (here partitioned also by letting and space type).
- Trims: the ledger trimmed ln price and ln rent within year x type on the clean universes; this check trims within the
  pair sample. SPEC 3.7 applies within period x type; the engine decides.
- Rent instrument (SPEC 10.11): other lettings that repeat the previous registered rent of the dwelling exactly
  (x_same_rent_as_prev; 40 percent of standard lettings) are not instruments; the ledger required a different rent from
  the pair rent. Counts are close but not identical.
- Main rent rows start 2013-07 (SPEC 10.14; x_before_complete_reporting flags earlier lettings, which the ledger kept),
  so the pair counts here are below the ledger's."""
PROBLEMS = """- 40 percent of standard lettings (75,957 of 187,935) carry exactly the previous letting's monthly rent for the same
  dwelling: likely re-registrations of one tenancy (tax-return channel from 2018). They inflate rent persistence and make
  the SPEC 3.4 rent instrument close to a duplicate of the pair rent.
- 2026 lettings are mostly missing (1,337); 2025 may still be short. Lettings with contract dates 2007-2012 are
  long-running leases first reported in the 2013+ files (back-reported, not new lettings at that date).
- 57,315 duplicate letting records (same dwelling, date, rent and type) were dropped.
- Public landlords coded as open market cannot be identified from ETN; x_public_owner_2026 (current owner is a
  municipality, housing fund or the state) is set on 1,598 standard lettings and 14,184 law-set lettings.
- Houses: only 255 same-dwelling pairs; storey position not reported after 2019; rooms mostly missing.
- Multi-part sale deals (148,392 lines, mostly dwelling plus parking or garage) are dropped because the price is not
  allocable; an extended dwelling-plus-parking variant is not built.
- value_real is null for the 5,796 records dated 2026 (std/cpi/SVN.csv ends in 2025); 0.6 percent of buildings lie in a
  KO that std/geo assigns to a different municipality (bands here use the building's municipality)."""
DECISIONS = """Settled by the coordinator (SPEC 10.11, 10.13, 10.14, 10.16) and implemented: distinct-tenancy rent instrument
(x_same_rent_as_prev); main rent rows from 2013-07 with earlier lettings flagged (x_before_complete_reporting);
x_public_owner_2026 only for a robustness row, never as flag_social; room lets and part-dwelling lets non-standard;
multi-part deals and multi-space contracts dropped and counted in the meta file. Still open:
1. An extended dwelling-plus-parking sale variant (not built).
2. Bands follow std/geo/slovenia_gurs_etn_levels.csv (B1 municipality, B2 statistical region, B4 cohesion region, B5
   national, no B3), set from the building's municipality."""


def report(path=None):
    path = path or str(OUT / f'{SLUG}.parquet')
    meta = json.loads((OUT / f'{SLUG}_meta.json').read_text(encoding='utf-8'))
    cfg = json.loads((ROOT / 'std' / 'configs' / f'{SLUG}.json').read_text(encoding='utf-8'))
    o = diagnostics(path, CELLS, cfg['rent_concepts_main'], cfg['price_concepts_main'], RENT_EXTRA)
    src = '\n'.join(f"- {k} ({v['bytes']:,} bytes, sha256 {v['sha256']})" for k, v in meta['sources'].items())
    dr = md_table(pd.DataFrame(meta['dropped']))
    val = meta['validation']
    txt = f"""# Adapter report: {SLUG}

Adapter `std/adapters/{SLUG}.py`, version {meta['adapter_version']}, built {meta['built']}. Config `std/configs/{SLUG}.json`.
Records `{meta['records']}` (sha256 {meta['records_sha256']}), {meta['rows']:,} rows. Validation with
`std/common.py validate_records`: errors {val['errors'] or 'none'}; warnings: {'; '.join(val['warnings'])}.
CPI: {meta['cpi']}. Bands: {json.dumps(meta['bands'])}.

Everything below describes the records. The slope is a sanity check, not a result.

## Sources
{src}

{meta.get('source_note', '')}

Licence: {LICENCE}

## Rows by side, concept and type
{md_table(o['by_side_concept_type'])}

## Rows by year (contract date)
{md_table(o['by_side_year'])}

## Flags
{md_table(o['flags'])}

{FLAGTEXT}

## Dropped rows by reason (raw files -> records)
{dr}

## Same-object pairs and instruments (main samples: standard lets, {', '.join(cfg['rent_concepts_main'])} rents, {', '.join(cfg['price_concepts_main'])} prices)
Rent records with a same-object sale within 365 days: {o['pairs_rent_records']:,}. Objects with at least one main-sample
sale and one main-sample letting (any distance): {o['objects_both_sides']:,}. Pairs below keep one letting per sale
(nearest). price_instrument = another sale more than 365 days from both pair dates (prev_sale: before both).
rent_instr_distinct_180d = another main-sample letting of the object at least 180 days from the pair letting that
does not repeat the previous registered rent exactly (SPEC 10.11, x_same_rent_as_prev); 365d and 400d are the
robustness gaps; rent_instr_any_400d (any other letting >= 400 days, repeats allowed) is the old Taiwan ledger rule.
Main samples exclude renewals (flag_renewal True; SPEC 10.12). both_instruments uses the 180-day distinct rule.

{md_table(o['pairs'])}

## Descriptive within-cell OLS slope (sanity check, not a result)
ln(annual rent) on ln(price), one pair per sale, no controls, cell x sale year x type effects, singletons dropped,
1st/99th percentile trim of ln rent and ln price within sale year x type in the pair sample, SE clustered on the record
cluster field ({CLUSTERTEXT}).

{md_table(o['sanity'])}

## Comparison with the existing ledger
{LEDGER_TEXT}

## Problems found
{PROBLEMS}

## Decisions for the user to confirm
{DECISIONS}
"""
    (ROOT / 'std' / 'adapters' / f'{SLUG}_REPORT.md').write_text(txt, encoding='utf-8')
    log('report written')
    return o


if __name__ == '__main__':
    if '--report' not in sys.argv:
        build()
    report()
