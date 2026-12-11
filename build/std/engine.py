# The rent-price engine (std/SPEC.md v1, section 5). One engine for every micro dataset; everything dataset-specific is
# in the adapter and in std/configs/<slug>.json.
#
# Reads  D:/Housing Analysis/STD_20261114/records/<slug>.parquet (+ _meta.json) and std/configs/<slug>.json
# Writes std/ledger/<slug>.csv (SPEC section 6 columns) and std/ledger/<slug>_engine.log
#
# Estimands
#   E1 forward slope: ln rent on ln price of the same object, within cell x period (each config cell level, plus the B1
#      band when std/geo is present), C0/C1/C2, OLS on the IV sample and 2SLS with the price instrumented by another
#      sale (previous; next; previous else next) with instrument-year effects.
#   E2 reverse slope: ln price on ln rent instrumented by another letting (previous else next, >= 180 days away), on the
#      both-way sample (other sale and other letting), both instrument-year effects in both directions; product
#      beta_f x beta_r with a Bayesian bootstrap interval.
#   E3 area ladder (micro-to-aggregate): first record per object and side, hedonic residuals per side x type (C1, C2;
#      coefficients within finest cell x year, cell levels kept), unit x year means in random halves of objects, cells
#      with 10+ records per side and half, harmonic-count weights; split-half IV both ways within parent x year and with
#      year effects only.
#   E4 levels vs changes: the same unit levels in the first and last two years of common coverage; split-half IV
#      products in early levels and in changes.
#   E5 heterogeneity: E1 and E2 by price-level quintile (year-adjusted price instrument, within type), by type, and by
#      horizon between repeat observations (<3, 3-6, 6+ years).
# Samples (SPEC 3.6): standard lets (pair letting not flagged regulated, social or non-standard; flagged records are not
#   eligible as the rent instrument) for main rows; the flagged group as separate rows; each type and pooled.
# Trims (SPEC 3.7): 1/99 percentiles of ln rent and ln price separately within period x type, on all same-object pairs
#   before any sample split; the ratio trim and no trim are robustness rows.
# Inference (SPEC 3.8): Bayesian bootstrap, 500 draws, one exponential(1) weight per cluster (config cluster, or the
#   comparison cell when it is coarser); FWL residuals are formed once on the full sample and re-demeaned by the cell
#   with the weights in each draw (control and instrument-year slopes held at full-sample values). Cluster-robust
#   (CRV1) SEs reported as a check.
#   E1b (SPEC 10.1): every rent record with the nearest price record of the same object at any distance, the price moved
#      to the rent date by a repeat-sales index estimated in the dataset by coarsest cell level x year; horizon bins.
#   Survey-weighted variants (SPEC 12.12; configs with `weight_variable` and non-constant weights): E1, E2, E1b at the
#      headline cell (C1, C2) and E3 (C1, C2) with the survey weight, sample label '...; survey-weighted (weight = <var>)';
#      never headline. Unweighted rows are unchanged (fit(wcol=None) is the unweighted path).
#   E3/E4 clusters (SPEC 12.13): a parent level with a single unit in the sample falls back to the area unit itself.
# Run from the project root: py std/engine.py <slug> [--quick]
from __future__ import annotations
import argparse, json, sys, time, datetime
from pathlib import Path
import duckdb, numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as cm

ENGINE_VERSION = '1.3 (2026-11-15, survey-weighted variants SPEC 12.12; single-unit parent cluster fallback)'
PRICE_CLASS = {'transaction': 'transaction', 'asking': 'asking', 'appraisal': 'valuation', 'surveyor_valuation': 'valuation', 'assessed': 'assessed', 'self_report': 'self-report'}
STD = cm.STD
H = STD.parent
MIN_N = 100            # minimum observations for a micro fit
AREA_MIN_PER_HALF = 10  # minimum records per side and half in an area cell
HORIZONS = [('<3 years', 0, 3), ('3-6 years', 3, 6), ('6+ years', 6, 99)]
PRICE_GAP_DAYS = 365   # SPEC 3.4
RENT_GAP_DAYS = 180
LEDGER_COLS = ['slug', 'country', 'dataset', 'data_type', 'period', 'unit', 'level', 'comparison', 'rent_concept', 'price_concept',
               'controls', 'noise_correction', 'trim', 'estimator', 'beta_f', 'beta_f_lo', 'beta_f_hi', 'beta_r', 'beta_r_lo', 'beta_r_hi',
               'product', 'product_lo', 'product_hi', 'first_stage_F', 'N', 'n_clusters', 'cluster', 'script', 'reliability',
               'reliability_note', 'notes',
               'estimand', 'band', 'admin_level', 'sample', 'horizon', 'bootstrap_draws', 'engine_version', 'adapter_version',
               'records_sha256', 'check_status',
               'row_key', 'type', 'instrument', 'beta_f_se', 'beta_r_se', 'first_stage_F_price', 'first_stage_F_rent', 'price_class', 'rent_class']
WEIGHT_PLACEHOLDER_FLAGS = ['x_weight_missing', 'x_weight_imputed']   # adapter markers: weight missing, set to 1 (SPEC 12.12)
TRIM_LAB = {'pct': '1/99 pct of ln rent and ln price separately within period x type (all pairs, before sample split)',
            'ratio': '1/99 pct of ln(rent/price), pooled (robustness)', 'none': 'none (robustness)',
            'area': '1/99 pct of ln value within side x type x year (records)'}


class Engine:
    def __init__(self, slug: str, quick: bool = False, only=None):
        self.only = set(only or [])
        self.version = ENGINE_VERSION
        self.slug = slug
        self.cfg = cm.load_config(slug)
        self.quick = quick
        self.B = 50 if quick else cm.NDRAWS
        self.rec = cm.RECORDS_DIR / f'{slug}.parquet'
        mf = cm.RECORDS_DIR / f'{slug}_meta.json'
        self.meta = json.loads(mf.read_text(encoding='utf-8')) if mf.exists() else {}
        self.records_sha = self.meta.get('records_sha256') or cm.file_sha256(self.rec)
        self.adapter_version = self.meta.get('adapter_version', '')
        reg = H / 'data_registry' / f'{slug}.yaml'
        self.country, self.dsname = slug, slug
        if reg.exists():
            try:
                import yaml
                y = yaml.safe_load(reg.read_text(encoding='utf-8'))
                self.country, self.dsname = y.get('country', slug), y.get('name', slug)
            except Exception:
                pass
        (STD / 'ledger').mkdir(exist_ok=True)
        self.logf = open(STD / 'ledger' / f'{slug}_engine.log', 'w', encoding='utf-8')
        self.T0 = time.time()
        self.rows = []
        self.notes_global = []
        self.con = duckdb.connect()
        self.con.sql("set enable_progress_bar=false; set threads=8; set memory_limit='16GB'; set preserve_insertion_order=false")

    def price_class_label(self):
        """SPEC 11.21 price-concept class of the main price rows. Prop 13 values reset at a recorded sale
        (concept_detail 'prop13_sale_reset' on every main price record) count as transaction class."""
        if getattr(self, '_pclass', None) is None:
            cl = sorted({PRICE_CLASS.get(c, c) for c in self.cfg['price_concepts_main']})
            try:
                cols = [r[0] for r in self.con.sql(f"describe select * from '{self.rec.as_posix()}'").fetchall()]
                if 'concept_detail' in cols:
                    pc = "', '".join(self.cfg['price_concepts_main'])
                    n, k = self.con.sql(f"""select count(*), count(*) filter (where cast(concept_detail as varchar) = 'prop13_sale_reset')
                                            from '{self.rec.as_posix()}' where side = 'price' and concept in ('{pc}')""").fetchone()
                    if n and n == k: cl = ['transaction']
            except Exception:
                pass
            self._pclass = '/'.join(cl)
        return self._pclass

    def log(self, *a):
        s = f'[{time.time() - self.T0:6.0f}s] ' + ' '.join(str(x) for x in a)
        print(s, flush=True); self.logf.write(s + '\n'); self.logf.flush()

    # ------------------------------------------------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------------------------------------------------
    def menu(self, e):
        v = str(self.cfg['estimand_menu'].get(e, 'no')).strip().lower()
        return v.startswith('yes') or v.startswith('partial')

    def load(self):
        cfg = self.cfg
        cols_avail = [r[0] for r in self.con.sql(f"describe select * from '{self.rec.as_posix()}'").fetchall()]
        ctrl = list(dict.fromkeys(cfg['controls'].get('C1', []) + cfg['controls'].get('C2', [])))
        geo = list(dict.fromkeys(cfg['admin_levels'] + cfg['cell_levels'] + [cfg['cluster']]))
        base = ['obs_id', 'object_id', 'side', 'concept', 'concept_detail', 'x_same_rent_as_prev', 'date', 'period', 'value_nominal', 'type', 'weight', 'wave', 'x_implicate', 'period_block'] + cm.FLAGS + cm.EXTRA_FLAGS + \
               [f'band_{b}' for b in cm.BANDS]
        self.wvar = cfg.get('weight_variable')   # SPEC 12.12: survey-weighted variant rows only when the config names the weight
        wflags = WEIGHT_PLACEHOLDER_FLAGS if self.wvar else []
        self.cols = [c for c in dict.fromkeys(base + ctrl + geo + ['x_object_id_loose', 'x_link_strict', 'x_rep_rent', 'x_rep_value'] + wflags) if c in cols_avail]
        self.cols_avail = cols_avail
        q = lambda c: f'"{c}"'
        rc = "', '".join(cfg['rent_concepts_main']); pc = "', '".join(cfg['price_concepts_main'])
        sel = ', '.join(q(c) for c in self.cols)
        # SPEC 10.24: main rows use implicate 1; other implicates kept for the combined-imputations robustness row
        self.R_all = self.con.sql(f"select {sel} from '{self.rec.as_posix()}' where side = 'rent' and concept in ('{rc}') and (object_id is not null{" or x_object_id_loose is not null" if 'x_object_id_loose' in cols_avail else ''})").df()
        RA = self.R_all
        RA['flag_any'] = RA[[f for f in ['flag_regulated', 'flag_social', 'flag_nonstandard_let'] + cm.EXTRA_FLAGS if f in RA]].fillna(False).astype(bool).any(axis=1)
        # SPEC 10.17: sub-concept = concept x concept_detail; rows split on it and instruments never cross it
        RA['sub'] = RA.concept.astype(str) + ('|' + RA.concept_detail.fillna('').astype(str) if 'concept_detail' in RA else '')
        RA['rereg'] = RA.x_same_rent_as_prev.fillna(False).astype(bool) if 'x_same_rent_as_prev' in RA else False
        self.R = RA[RA.object_id.notna()].copy()
        if 'x_implicate' in self.R: self.R = self.R[pd.to_numeric(self.R.x_implicate, errors='coerce').fillna(1) == 1].copy()
        self.log('rent records (main concepts)', len(self.R), 'flagged', int(self.R.flag_any.sum()), 'sub-concepts', self.R['sub'].value_counts().to_dict(),
                 're-registrations excluded as instruments (10.11)', int(self.R.rereg.sum()))
        self.con.register('Rv', self.R[['object_id']].drop_duplicates())
        pdet = "concept || '|' || coalesce(cast(concept_detail as varchar), '')" if 'concept_detail' in cols_avail else 'concept'
        # robustness price instruments named in the config (SPEC 10.21): administrative band or recalled price on the price record
        self.rob_inst = {k: cfg['instruments'][k] for k in ['price_band_field', 'price_recalled_field'] if cfg['instruments'].get(k) and cfg['instruments'][k] in cols_avail}
        extra = ''.join(f', "{v}" as rob_{k}' for k, v in self.rob_inst.items())
        mp = ''.join(f' and not coalesce(cast("{f}" as boolean), false)' for f in cm.EXTRA_FLAGS if f in cols_avail)
        vx = ''.join(f', "{c}"' for c in ['x_implicate', 'x_object_id_loose', 'x_link_strict', 'x_rep_value'] if c in cols_avail)
        self.ctrl_fields = [f for f in ctrl if f in cols_avail and f != 'type']
        vx += ''.join(f', "{f}" as "pt_{f}"' for f in self.ctrl_fields)   # price-record traits, used where the rent record lacks them
        loose = " or x_object_id_loose in (select x_object_id_loose from R_all_v)" if 'x_object_id_loose' in cols_avail else ''
        if loose: self.con.register('R_all_v', self.R_all[['x_object_id_loose']].dropna().drop_duplicates())
        self.Pm_all = self.con.sql(f"""select obs_id, object_id, "date", value_nominal, "wave", "type", {pdet} sub{extra}{vx} from '{self.rec.as_posix()}'
                                   where side = 'price' and concept in ('{pc}') and (object_id in (select object_id from Rv){loose}){mp}""").df()
        self.Pm = self.Pm_all[self.Pm_all.object_id.notna()].copy()
        if 'x_implicate' in self.Pm: self.Pm = self.Pm[pd.to_numeric(self.Pm.x_implicate, errors='coerce').fillna(1) == 1].copy()
        self.log('price records of objects with a rent record', len(self.Pm))
        # bands
        self.R, self.band_info = cm.attach_bands(self.R, self.slug, cfg['admin_levels'])
        self.log('bands', self.band_info)
        self.band_cells = []
        b1 = cm.band_admin_level(self.slug, 'B1')
        if self.R['band_B1'].notna().any():
            self.band_cells.append(('band_B1', b1))
        else:
            self.notes_global.append('B1 band unavailable (std/geo missing for this dataset); E1/E2/E3 reported by admin level only')
        self.kinds = cm.control_kinds(self.R, ctrl)
        if self.wvar:
            wr = pd.to_numeric(self.R.weight, errors='coerce')
            # SPEC 12.12: adapters write 1.0 where the survey weight is missing; in surveys whose weights are on a
            # population scale (median above 5) a weight of exactly 1 is that placeholder, not a design weight
            self.w_one_is_placeholder = bool(wr.median() > 5)
            if wr.nunique() <= 1:
                self.log('weight_variable set but the rent records carry a constant weight; no survey-weighted rows'); self.wvar = None
            else:
                self.log('survey weights', self.wvar, 'rent records', len(wr), 'median', round(float(wr.median()), 3),
                         'placeholder 1.0', self.w_one_is_placeholder, 'invalid', int(self.survey_weight(self.R).isna().sum()))
        self.head_cell = cm.headline_cell(self.slug, cfg['cell_levels'])
        self.log('headline same-object cell', self.head_cell)
        self.log('control kinds', self.kinds)

    # ------------------------------------------------------------------------------------------------------------
    # Same-object pairs and instruments
    # ------------------------------------------------------------------------------------------------------------
    def build_pairs(self):
        c = self.con
        win = int(self.cfg.get('pair_window_days') or 365)
        # other-wave instruments need wave labels; without any, the date rules apply (block objects, SPEC 10.4)
        ow = bool(self.cfg['instruments'].get('other_wave')) and self.R['wave'].notna().any() if 'wave' in self.R else False
        R = self.R[['obs_id', 'object_id', 'date', 'wave', 'flag_any', 'sub', 'rereg']].copy()
        R['date'] = pd.to_datetime(R.date)
        P = self.Pm[['obs_id', 'object_id', 'date', 'wave', 'value_nominal', 'sub']].copy(); P['date'] = pd.to_datetime(P.date)
        c.register('R_', R); c.register('P_', P)
        c.sql("create or replace table RR as select obs_id rid, object_id, cast(date as date) d, wave, flag_any, sub, rereg from R_")
        c.sql("create or replace table PP as select obs_id pid, object_id, cast(date as date) d, wave, value_nominal v, sub from P_")
        # pair: nearest price record within the window for each rent record, then the nearest rent record for each price record
        within_round = self.cfg.get('pair_rule') == 'within_round'   # SPEC 10.23
        pcond = 'r.wave is not distinct from p.wave' if within_round else f"abs(datediff('day', r.d, p.d)) <= {win}"
        if within_round: self.notes_global.append('pairs formed within the survey round regardless of the 365-day rule (SPEC 10.23)')
        c.sql(f"""create or replace table PA as select r.rid, p.pid, r.object_id, r.d dr, p.d dp, r.wave wr, p.wave wp, p.v vp, r.sub rsub, p.sub psub,
                  datediff('day', r.d, p.d) gap from RR r join PP p on p.object_id = r.object_id and {pcond}
                  qualify row_number() over (partition by r.rid order by abs(datediff('day', r.d, p.d)), p.pid) = 1""")
        c.sql("create or replace table PA1 as select * from PA qualify row_number() over (partition by pid order by abs(gap), rid) = 1")
        n = c.sql('select count(*) from PA1').fetchone()[0]
        self.log('same-object pairs', n)
        # price instrument candidates: other price records of the object > 365 days from both pair dates (or other wave)
        cond_p = ("p.wave is distinct from a.wp and p.wave is distinct from a.wr and p.wave is not null" if ow else
                  f"(p.d < least(a.dr, a.dp) - interval {PRICE_GAP_DAYS} day or p.d > greatest(a.dr, a.dp) + interval {PRICE_GAP_DAYS} day)")
        c.sql(f"""create or replace table PC as select a.rid, p.pid, p.d, p.v, case when p.d < a.dp then -1 else 1 end dirn,
                  abs(datediff('day', p.d, a.dp)) / 365.25 hz from PA1 a join PP p on p.object_id = a.object_id and p.pid <> a.pid and p.sub = a.psub and {cond_p}""")
        prev = c.sql("select rid, v p_prev, d d_prev, hz hz_prev from PC where dirn = -1 qualify row_number() over (partition by rid order by d desc, pid) = 1").df()
        nxt = c.sql("select rid, v p_next, d d_next, hz hz_next from PC where dirn = 1 qualify row_number() over (partition by rid order by d, pid) = 1").df()
        # rent instrument candidates: other rent records of the object >= 180 days from the pair letting (or other wave)
        cond_r = ("r.wave is distinct from a.wr and r.wave is not null" if ow else f"abs(datediff('day', r.d, a.dr)) >= {RENT_GAP_DAYS}")
        rv = self.R[['obs_id', 'value_nominal']].rename(columns={'obs_id': 'rid2', 'value_nominal': 'v'})
        c.register('RV_', rv)
        c.sql(f"""create or replace table RC as select a.rid, r.rid rid2, r.d, rv.v, r.flag_any fl, case when r.d < a.dr then -1 else 1 end dirn,
                  abs(datediff('day', r.d, a.dr)) / 365.25 hz from PA1 a join RR r on r.object_id = a.object_id and r.rid <> a.rid and r.sub = a.rsub and not r.rereg and {cond_r}
                  join RV_ rv on rv.rid2 = r.rid""")
        self.RC = c.sql('select * from RC').df()
        self.log('rent instrument candidates', len(self.RC))
        S = c.sql('select * from PA1 order by rid').df().merge(prev, on='rid', how='left').merge(nxt, on='rid', how='left')

        def pick(df, std_only):
            d = df[~df.fl] if std_only else df
            pr = d[d.dirn < 0].sort_values(['rid', 'd', 'rid2'], ascending=[True, False, True]).drop_duplicates('rid')
            nx = d[d.dirn > 0].sort_values(['rid', 'd', 'rid2']).drop_duplicates('rid')
            o = pd.concat([pr, nx[~nx.rid.isin(pr.rid)]])
            return o.set_index('rid')
        for tag, so in [('std', True), ('all', False)]:
            o = pick(self.RC, so)
            S[f'r_oth_{tag}'] = S.rid.map(o.v); S[f'd_oth_{tag}'] = S.rid.map(o.d); S[f'hz_oth_{tag}'] = S.rid.map(o.hz)
        # attach the rent record's fields (traits, geography, type, period, cluster, flags)
        keep = [k for k in self.R.columns if k not in ('object_id', 'date', 'wave', 'value_nominal', 'side', 'concept')]
        S = S.merge(self.R[keep + ['value_nominal']].rename(columns={'obs_id': 'rid', 'value_nominal': 'vr'}), on='rid', how='left')
        S['lr'] = np.log(S.vr); S['lp'] = np.log(S.vp)
        self.fill_traits(S)
        yr = lambda s: pd.to_datetime(s).dt.year.astype('Int64').astype(str)
        S['lz_prev'] = np.log(S.p_prev); S['zy_prev'] = yr(S.d_prev)
        S['lz_next'] = np.log(S.p_next); S['zy_next'] = yr(S.d_next)
        S['lz_any'] = S.lz_prev.fillna(S.lz_next); S['zy_any'] = np.where(S.lz_prev.notna(), S.zy_prev, S.zy_next)
        S['hz_any'] = S.hz_prev.fillna(S.hz_next)
        for tag in ['std', 'all']:
            S[f'lq_{tag}'] = np.log(S[f'r_oth_{tag}']); S[f'qy_{tag}'] = yr(S[f'd_oth_{tag}'])
        # trims on all pairs (SPEC 3.7)
        S['trim_pct'] = cm.pct_trim_mask(S, ['lr', 'lp'], ['period', 'type'])
        S['trim_ratio'] = cm.ratio_trim_mask(S.lr, S.lp)
        S['trim_none'] = True
        for k in self.rob_inst:   # robustness instruments carried from the pair price record (SPEC 10.21)
            S[f'rob_{k}'] = S.pid.map(self.Pm.set_index('obs_id')[f'rob_{k}'])
        self.S = S
        self.log('pairs with previous sale', int(S.lz_prev.notna().sum()), 'next sale', int(S.lz_next.notna().sum()),
                 'other letting (standard)', int(S.lq_std.notna().sum()), 'pct trim keeps', int(S.trim_pct.sum()))

    # ------------------------------------------------------------------------------------------------------------
    # Estimation core
    # ------------------------------------------------------------------------------------------------------------
    def cluster_for(self, cell):
        """Inference cluster: config cluster, or the comparison cell's level when that is coarser."""
        al = self.cfg['admin_levels']; cl = self.cfg['cluster']
        lev = dict(self.band_cells).get(cell, cell)
        if lev in al and cl in al and al.index(lev) > al.index(cl):
            return lev
        return cl

    def fit(self, z, ctrl_fields, cell, pz=None, pyear=None, rz=None, ryear=None, cluster=None, seed_label='', wcol=None):
        """FWL 2SLS on one sample: forward (lr on lp | pz) and/or reverse (lp on lr | rz); OLS both ways on the same
        sample. Returns a dict or None. wcol (SPEC 12.12): column of positive survey weights; the fit is then weighted
        throughout (weighted within-cell demeaning and WLS partialling of the controls for every variable, weighted IV
        ratio and OLS slopes, weighted CRV1 SEs and first stages, bootstrap weight = survey weight x cluster draw).
        Rows without a valid weight are dropped. wcol None is the unweighted fit, unchanged."""
        cluster = cluster or self.cluster_for(cell)
        need = ['lr', 'lp', cell, cluster] + [v for v in [pz, rz] if v] + ([wcol] if wcol else [])
        m = z[need].notna().all(axis=1).values & cm.control_sample_mask(z, ctrl_fields)
        if wcol: m &= (pd.to_numeric(z[wcol], errors='coerce') > 0).fillna(False).values
        z = z[m]
        pb = ('|' + z['period_block'].astype(str)) if 'period_block' in z else ''   # SPEC 11.20: series blocks get their own period effects
        g = (z[cell].astype(str) + '|' + z['period'].astype(str) + pb).values      # comparison cell x period
        z = z[cm.drop_singletons(g)].reset_index(drop=True)
        if len(z) < MIN_N: return None
        pb = ('|' + z['period_block'].astype(str)) if 'period_block' in z else ''
        gi, gu = pd.factorize(z[cell].astype(str) + '|' + z['period'].astype(str) + pb); ng = len(gu)
        C = cm.control_matrix(z, ctrl_fields, extra_cat=[v for v in [pyear, ryear] if v])
        vs = {'lr': z.lr.values, 'lp': z.lp.values}
        if pz: vs['pz'] = z[pz].values.astype(float)
        if rz: vs['rz'] = z[rz].values.astype(float)
        sw = z[wcol].values.astype(float) if wcol else None   # survey weights (SPEC 12.12); None = unweighted
        res = cm.fwl_residuals(vs, C, gi, ng, sw)
        ci, cu = pd.factorize(z[cluster].astype(str), sort=True); nc = len(cu)   # sorted codes: a cluster's bootstrap weight does not depend on row order
        y, x = res['lr'], res['lp']
        o = dict(N=len(z), n_clusters=nc, cluster=cluster, n_cells=ng, ols_f=cm.ols_slope(y, x, sw), ols_r=cm.ols_slope(x, y, sw))
        if sw is not None: o['kish_n'] = float(sw.sum() ** 2 / (sw ** 2).sum())
        if pz:
            o['bf'] = cm.iv_ratio(y, x, res['pz'], sw); o['bf_se'] = cm.cluster_se_iv(y, x, res['pz'], ci, nc, beta=o['bf'], w=sw)
            o['fs_p'], o['F_p'] = cm.first_stage_F(x, res['pz'], ci, nc, w=sw)
        if rz:
            o['br'] = cm.iv_ratio(x, y, res['rz'], sw); o['br_se'] = cm.cluster_se_iv(x, y, res['rz'], ci, nc, beta=o['br'], w=sw)
            o['fs_r'], o['F_r'] = cm.first_stage_F(y, res['rz'], ci, nc, w=sw)
        if nc < 100 and 'object_id' in z:   # SPEC 10.2: few clusters -> also report SEs clustered by object
            oi, ou = pd.factorize(z.object_id.astype(str))
            o['few_clusters_note'] = f'only {nc} clusters; object-clustered SE' + (f" beta_f {cm.cluster_se_iv(y, x, res['pz'], oi, len(ou), beta=o['bf'], w=sw):.4f}" if pz else '') +                 (f" beta_r {cm.cluster_se_iv(x, y, res['rz'], oi, len(ou), beta=o['br'], w=sw):.4f}" if rz else '')
        if cluster not in self.cfg['admin_levels']:   # SPEC 10.19-10.20: household or PSU cluster -> geographic SEs alongside
            gl = [c for c in reversed(self.cfg['cell_levels']) if c in z and z[c].nunique() >= 2]
            if gl:
                gci, gcu = pd.factorize(z[gl[0]].astype(str))
                o['geo_se_note'] = f'{gl[0]}-clustered SE ({len(gcu)} clusters)' + (f" beta_f {cm.cluster_se_iv(y, x, res['pz'], gci, len(gcu), beta=o['bf'], w=sw):.4f}" if pz else '') + \
                    (f" beta_r {cm.cluster_se_iv(x, y, res['rz'], gci, len(gcu), beta=o['br'], w=sw):.4f}" if rz else '')
        draws = []
        for w in cm.bayes_weights(ci, nc, self.B, cm.stable_seed(seed_label or 'fit')):
            if sw is not None: w = sw * w   # SPEC 12.12: survey weight x cluster draw weight
            dd = {k: cm.demean(v, gi, ng, w) for k, v in res.items()}
            d = {'ols_f': cm.ols_slope(dd['lr'], dd['lp'], w), 'ols_r': cm.ols_slope(dd['lp'], dd['lr'], w)}
            if pz: d['bf'] = cm.iv_ratio(dd['lr'], dd['lp'], dd['pz'], w)
            if rz: d['br'] = cm.iv_ratio(dd['lp'], dd['lr'], dd['rz'], w)
            draws.append(d)
        D = pd.DataFrame(draws)
        q = lambda s: tuple(np.quantile(s, [.025, .975]))
        for k in D.columns: o[k + '_lo'], o[k + '_hi'] = q(D[k])
        if pz and rz: o['prod_lo'], o['prod_hi'] = q(D.bf * D.br)
        o['oprod_lo'], o['oprod_hi'] = q(D.ols_f * D.ols_r)
        o['_draws'] = D
        return o

    def add(self, o, *, estimand, use, typ, sample, cell, controls, trim, instrument, noise, estimator, unit, level,
            comparison, horizon='', notes='', data_type='listing microdata', period='', band=''):
        r = dict(slug=self.slug, country=self.country, dataset=self.dsname, data_type=data_type, period=period, unit=unit,
                 level=level, comparison=comparison, rent_concept='/'.join(self.cfg['rent_concepts_main']),
                 price_concept='/'.join(self.cfg['price_concepts_main']), controls=controls, noise_correction=noise,
                 trim=TRIM_LAB.get(trim, trim), estimator=estimator, script='std/engine.py', reliability=np.nan,
                 reliability_note='not scored by engine v1', estimand=estimand, band=band,
                 admin_level=dict(self.band_cells).get(cell, cell) or '', sample=sample, horizon=horizon,
                 bootstrap_draws=self.B, engine_version=ENGINE_VERSION, adapter_version=self.adapter_version,
                 records_sha256=self.records_sha, check_status='not checked', type=typ, instrument=instrument,
                 price_class=self.price_class_label(), rent_class='/'.join(self.cfg['rent_concepts_main']))
        r['row_key'] = '|'.join(str(v) for v in [estimand, use, typ, sample, cell, controls, trim, instrument, horizon, comparison])
        if o is None:
            r['notes'] = 'not estimable (N < %d after singletons, or no instrument); ' % MIN_N + notes
            self.rows.append(r); return
        r.update(N=o['N'], n_clusters=o['n_clusters'], cluster=o['cluster'])
        if use == 'ols':
            r.update(beta_f=o['ols_f'], beta_f_lo=o['ols_f_lo'], beta_f_hi=o['ols_f_hi'], beta_r=o['ols_r'], beta_r_lo=o['ols_r_lo'],
                     beta_r_hi=o['ols_r_hi'], product=o['ols_f'] * o['ols_r'], product_lo=o['oprod_lo'], product_hi=o['oprod_hi'])
        else:
            if 'bf' in o: r.update(beta_f=o['bf'], beta_f_lo=o['bf_lo'], beta_f_hi=o['bf_hi'], beta_f_se=o.get('bf_se'), first_stage_F_price=o.get('F_p'))
            if 'br' in o: r.update(beta_r=o['br'], beta_r_lo=o['br_lo'], beta_r_hi=o['br_hi'], beta_r_se=o.get('br_se'), first_stage_F_rent=o.get('F_r'))
            if 'bf' in o and 'br' in o: r.update(product=o['bf'] * o['br'], product_lo=o['prod_lo'], product_hi=o['prod_hi'])
            Fs = [o[k] for k in ['F_p', 'F_r'] if k in o]
            r['first_stage_F'] = min(Fs) if Fs else np.nan
            fs = []
            if 'fs_p' in o: fs.append(f"price first stage {o['fs_p']:.3f} (F {o['F_p']:.0f})")
            if 'fs_r' in o: fs.append(f"rent first stage {o['fs_r']:.3f} (F {o['F_r']:.0f})")
            notes = '; '.join(fs + [o[k] for k in ['few_clusters_note', 'geo_se_note'] if k in o] + ([notes] if notes else []))
        r['notes'] = notes
        self.rows.append(r)

    # ------------------------------------------------------------------------------------------------------------
    # E1, E2, E5 on same-object pairs
    # ------------------------------------------------------------------------------------------------------------
    def samples(self, trim='pct'):
        S = self.S[self.S[f'trim_{trim}']]
        types = [t for t in self.cfg['type_values'] if (S.type == t).sum() >= MIN_N]
        out = []
        subs = sorted(S['rsub'].dropna().unique())
        for sb in subs:
            lab = '' if len(subs) == 1 else f'; sub-concept {sb}'
            Ss = S[S['rsub'] == sb]
            for t in types + ['pooled']:
                zt = Ss if t == 'pooled' else Ss[Ss.type == t]
                if len(zt) < MIN_N: continue
                out.append((t, 'standard' + lab, zt[~zt.flag_any]))
                if zt.flag_any.sum() >= MIN_N:
                    out.append((t, 'flagged group' + lab, zt[zt.flag_any]))
        return out

    def ctrl(self, cn, typ):
        f = list(self.cfg['controls'].get(cn, [])) if cn != 'C0' else []
        if typ == 'pooled' and cn != 'C0': f = f + ['type']
        return f

    def unit_lab(self, typ, extra=''):
        win = int(self.cfg.get('pair_window_days') or 365)
        return f'{typ}: rent and price record of the same {self.cfg["object_level"]} within {win} days{extra}'

    def per_lab(self, z):
        p = z.period.astype(str).str[:4]
        return f'{p.min()}-{p.max()}' if len(p) else ''

    def run_e1_e2(self):
        cells = list(self.cfg['cell_levels']) + [b for b, _ in self.band_cells]
        finest = self.head_cell
        INST = {'previous sale': ('lz_prev', 'zy_prev'), 'next sale': ('lz_next', 'zy_next'), 'other sale (previous, else next)': ('lz_any', 'zy_any')}
        for typ, samp, z in self.samples('pct'):
            main = samp.startswith('standard')
            tag = 'std' if main else 'all'
            for cell in (cells if main else [finest]):
                band = 'B1' if cell == 'band_B1' else ''
                for cn in (['C0', 'C1', 'C2'] if main else ['C2']):
                    ctrl = self.ctrl(cn, typ)
                    for iname, (pz, py) in INST.items():
                        if iname != 'previous sale' and not (cn == 'C2' and cell == finest): continue
                        if self.menu('E1'):
                            o = self.fit(z, ctrl, cell, pz=pz, pyear=py, seed_label=f'E1|{typ}|{samp}|{cell}|{cn}|{iname}')
                            kw = dict(estimand='E1', typ=typ, sample=samp, cell=cell, controls=cn, trim='pct', instrument=iname,
                                      unit=self.unit_lab(typ), level='1 same object', comparison=f'within {cell} x period', band=band,
                                      period=self.per_lab(z))
                            self.add(o, use='iv', noise='IV other sale', estimator=f'2SLS (FWL), price instrumented by {iname}, instrument-year effects', **kw)
                            if iname == 'previous sale':
                                self.add(o, use='ols', noise='none', estimator='OLS both ways on the previous-sale IV sample', **kw)
                            if o is not None: self.log('E1', typ, samp, cell, cn, iname, 'N', o['N'], 'bf', round(o['bf'], 3), 'ols', round(o['ols_f'], 3))
                            if iname == 'previous sale' and z.lz_any.notna().sum() == 0:
                                # no other price observation of the same object at all (single-round surveys, MVS): OLS on all pairs
                                oo = self.fit(z, ctrl, cell, seed_label=f'E1ols|{typ}|{samp}|{cell}|{cn}')
                                self.add(oo, use='ols', noise='none', estimator='OLS both ways on all same-object pairs (no price instrument in the data)',
                                         notes='descriptive OLS: no second price observation of the same object exists', **dict(kw, instrument='none'))
                    if self.e2_ok():
                        o = self.fit(z, ctrl, cell, pz='lz_any', pyear='zy_any', rz=f'lq_{tag}', ryear=f'qy_{tag}', seed_label=f'E2|{typ}|{samp}|{cell}|{cn}')
                        kw = dict(estimand='E2', typ=typ, sample=samp, cell=cell, controls=cn, trim='pct', instrument='other sale (previous, else next) x other letting (previous, else next, >=180 days)',
                                  unit=self.unit_lab(typ, ', with another sale and another letting'), level='1 same object',
                                  comparison=f'within {cell} x period', band=band, period=self.per_lab(z))
                        self.add(o, use='iv', noise='both-way IV', estimator='2SLS both ways (FWL): price by other sale, rent by other letting; both instrument-year effects', **kw)
                        self.add(o, use='ols', noise='none', estimator='OLS both ways on the both-way IV sample', **kw)
                        if o is not None: self.log('E2', typ, samp, cell, cn, 'N', o['N'], 'bf', round(o['bf'], 3), 'br', round(o['br'], 3), 'prod', round(o['bf'] * o['br'], 3))
        # trim robustness rows: standard lets, finest cell, C2
        for trim in ['ratio', 'none']:
            for typ, samp, z in self.samples(trim):
                if not samp.startswith('standard'): continue
                ctrl = self.ctrl('C2', typ)
                kw = dict(typ=typ, sample=samp, cell=finest, controls='C2', trim=trim, level='1 same object', comparison=f'within {finest} x period', period=self.per_lab(z))
                if self.menu('E1'):
                    o = self.fit(z, ctrl, finest, pz='lz_prev', pyear='zy_prev', seed_label=f'E1|{typ}|{samp}|{finest}|C2|prev|{trim}')
                    self.add(o, estimand='E1', use='iv', instrument='previous sale', noise='IV other sale', unit=self.unit_lab(typ),
                             estimator='2SLS (FWL), price instrumented by previous sale, instrument-year effects', **kw)
                if not self.e2_ok(): continue
                o = self.fit(z, ctrl, finest, pz='lz_any', pyear='zy_any', rz='lq_std', ryear='qy_std', seed_label=f'E2|{typ}|{samp}|{finest}|C2|{trim}')
                self.add(o, estimand='E2', use='iv', instrument='other sale (previous, else next) x other letting (previous, else next, >=180 days)',
                         noise='both-way IV', unit=self.unit_lab(typ, ', with another sale and another letting'),
                         estimator='2SLS both ways (FWL): price by other sale, rent by other letting; both instrument-year effects', **kw)
                if o is not None: self.log('trim', trim, typ, 'bf', round(o['bf'], 3), 'br', round(o['br'], 3))
        # rent-instrument gap robustness (SPEC 10.11): other letting at least 365 or 400 days away (standard, C2, finest)
        if self.e2_ok() and not self.cfg['instruments'].get('other_wave'):
            for gap in [365, 400]:
                cand = self.RC[(~self.RC.fl) & (self.RC.hz * 365.25 >= gap - 0.5)]
                pr = cand[cand.dirn < 0].sort_values(['rid', 'd', 'rid2'], ascending=[True, False, True]).drop_duplicates('rid')
                nx = cand[cand.dirn > 0].sort_values(['rid', 'd', 'rid2']).drop_duplicates('rid')
                oo = pd.concat([pr, nx[~nx.rid.isin(pr.rid)]]).set_index('rid')
                for typ, samp, z in self.samples('pct'):
                    if not samp.startswith('standard'): continue
                    z = z.copy(); z['lq_g'] = np.log(z.rid.map(oo.v)); z['qy_g'] = pd.to_datetime(z.rid.map(oo.d)).dt.year.astype('Int64').astype(str)
                    o = self.fit(z, self.ctrl('C2', typ), finest, pz='lz_any', pyear='zy_any', rz='lq_g', ryear='qy_g', seed_label=f'E2|{typ}|{samp}|gap{gap}')
                    self.add(o, estimand='E2', use='iv', typ=typ, sample=samp, cell=finest, controls='C2', trim='pct',
                             instrument=f'other sale (previous, else next) x other letting (previous, else next, >={gap} days)', noise='both-way IV',
                             unit=self.unit_lab(typ, ', with another sale and another letting'), level='1 same object', comparison=f'within {finest} x period',
                             estimator='2SLS both ways (FWL); rent-instrument gap robustness', period=self.per_lab(z), notes=f'rent instrument at least {gap} days away (SPEC 10.11 robustness)')

    def variant_fit(self, label, R, Pm, notes=''):
        """Rebuild pairs and instruments on modified record sets (R, Pm) and return the C2 finest-cell forward (other
        sale) and both-way fits for each type and pooled, standard lets; state is restored afterwards."""
        keep = (self.R, self.Pm, getattr(self, 'S', None), getattr(self, 'RC', None))
        out = []
        try:
            self.R, self.Pm = R, Pm
            self.build_pairs()
            finest = self.head_cell
            for typ, samp, z in self.samples('pct'):
                if not samp.startswith('standard'): continue
                of = self.fit(z, self.ctrl('C2', typ), finest, pz='lz_any', pyear='zy_any', seed_label=f'V|{label}|{typ}|f')
                ob = self.fit(z, self.ctrl('C2', typ), finest, pz='lz_any', pyear='zy_any', rz='lq_std', ryear='qy_std', seed_label=f'V|{label}|{typ}|b')
                out.append((typ, samp, z, of, ob))
        finally:
            self.R, self.Pm, self.S, self.RC = keep
        return out

    def add_variant_rows(self, label, res, notes):
        finest = self.head_cell
        for typ, samp, z, of, ob in res:
            base = dict(typ=typ, sample=f'{samp}; {label}', cell=finest, controls='C2', trim='pct', level='1 same object',
                        comparison=f'within {finest} x period', period=self.per_lab(z), notes=notes)
            self.add(of, estimand='E1', use='iv', instrument='other sale (previous, else next)', noise='IV other sale', unit=self.unit_lab(typ),
                     estimator='2SLS (FWL), robustness variant', **base)
            self.add(ob, estimand='E2', use='iv', instrument='other sale x other letting', noise='both-way IV',
                     unit=self.unit_lab(typ, ', with another sale and another letting'), estimator='2SLS both ways (FWL), robustness variant', **base)

    def run_variants(self):
        """SPEC 10.24 robustness rows: combined imputations (Rubin), looser panel links, strict links only, reported
        (non-imputed) items only. Each runs only when the records carry the needed field; otherwise a note is logged."""
        if not self.cfg['instruments'].get('other_wave') and not self.cfg['instruments'].get('price_other_sale', True):
            return
        Ra, Pa = self.R_all, self.Pm_all
        imp = lambda d, m: d[pd.to_numeric(d.x_implicate, errors='coerce').fillna(1) == m] if 'x_implicate' in d else d
        # (a) combined imputations
        if 'x_implicate' in Ra:
            ms = sorted(pd.to_numeric(Ra.x_implicate, errors='coerce').dropna().unique())
            if len(ms) > 1:
                per = {m: self.variant_fit(f'implicate {int(m)}', imp(Ra, m)[lambda d: d.object_id.notna()], imp(Pa, m)[lambda d: d.object_id.notna()]) for m in ms}
                finest = self.head_cell
                for j, (typ, samp, z, _, _) in enumerate(per[ms[0]]):
                    for kind, key, se in [('E1', 'bf', 'bf_se'), ('E2', 'bf', 'bf_se'), ('E2', 'br', 'br_se')]:
                        vals, ses = [], []
                        for m in ms:
                            if j >= len(per[m]): continue
                            o = per[m][j][3] if kind == 'E1' else per[m][j][4]
                            if o is not None and key in o: vals.append(o[key]); ses.append(o[se])
                        if len(vals) < 2: continue
                        M = len(vals); qbar = float(np.mean(vals)); W = float(np.mean(np.square(ses))); Bv = float(np.var(vals, ddof=1))
                        T = W + (1 + 1 / M) * Bv; sd = np.sqrt(T)
                        r = dict(slug=self.slug, country=self.country, dataset=self.dsname, data_type='survey microdata', estimand=kind, type=typ,
                                 sample=f'{samp}; all implicates combined (Rubin; robustness)', admin_level=finest, controls='C2', trim=TRIM_LAB['pct'],
                                 instrument='other sale x other letting' if kind == 'E2' else 'other sale (previous, else next)',
                                 noise_correction='IV other wave', estimator=f'Rubin combination of {M} implicates (mean; total variance W + (1 + 1/M) B)',
                                 script='std/engine.py', bootstrap_draws=0, engine_version=ENGINE_VERSION, adapter_version=self.adapter_version,
                                 records_sha256=self.records_sha, check_status='not checked', reliability_note='not scored by engine v1',
                                 notes=f'{key} implicate values {[round(v, 3) for v in vals]}; Rubin SE {sd:.4f}; interval = mean +- 1.96 SE',
                                 row_key=f'Rubin|{kind}|{key}|{typ}|{samp}')
                        r['beta_f' if key == 'bf' else 'beta_r'] = qbar
                        r[('beta_f' if key == 'bf' else 'beta_r') + '_lo'] = qbar - 1.96 * sd; r[('beta_f' if key == 'bf' else 'beta_r') + '_hi'] = qbar + 1.96 * sd
                        r[('beta_f' if key == 'bf' else 'beta_r') + '_se'] = sd
                        self.rows.append(r)
                self.log('variant: Rubin over implicates', ms)
            else:
                self.notes_global.append('combined-imputations row not run: only one implicate in the records')
        # (b) looser panel links: object_id replaced by x_object_id_loose (implicate 1)
        if 'x_object_id_loose' in Ra:
            R2 = imp(Ra, 1).copy(); P2 = imp(Pa, 1).copy()
            R2['object_id'] = R2.x_object_id_loose; P2['object_id'] = P2.x_object_id_loose
            res = self.variant_fit('looser panel links (x_object_id_loose)', R2[R2.object_id.notna()], P2[P2.object_id.notna()])
            self.add_variant_rows('looser panel links (robustness)', res, 'objects chained with tier-1 and tier-2 links (SPEC 10.24)')
            self.log('variant: loose links')
        # (c) strict links only: records outside the strict link tier cannot serve as other-wave observations
        if 'x_link_strict' in self.R:
            R2 = self.R[self.R.x_link_strict.fillna(False).astype(bool)]
            P2 = self.Pm[self.Pm.x_link_strict.fillna(False).astype(bool)] if 'x_link_strict' in self.Pm else self.Pm
            res = self.variant_fit('strict links only', R2, P2)
            self.add_variant_rows('strict links only (robustness)', res, 'records on the strict link tier only (SPEC 10.24)')
            self.log('variant: strict links')
        # (d) reported items only (imputed rents or values excluded)
        if 'x_rep_rent' in self.R or 'x_rep_value' in self.Pm:
            R2 = self.R[self.R.x_rep_rent.fillna(False).astype(bool)] if 'x_rep_rent' in self.R else self.R
            P2 = self.Pm[self.Pm.x_rep_value.fillna(False).astype(bool)] if 'x_rep_value' in self.Pm else self.Pm
            res = self.variant_fit('reported items only', R2, P2)
            self.add_variant_rows('reported (non-imputed) items only (robustness)', res, 'imputed rents or values excluded (SPEC 10.24)')
            self.log('variant: reported only')

    # ------------------------------------------------------------------------------------------------------------
    # Survey-weighted variant rows (SPEC 12.12): never headline; unweighted rows stay the headline
    # ------------------------------------------------------------------------------------------------------------
    def survey_weight(self, d):
        """Valid survey weight of each record (the rent record's for pairs), NaN where the weight is missing: weight <= 0,
        an adapter placeholder marker (x_weight_missing, x_weight_imputed), or 1.0 in a population-scale survey."""
        w = pd.to_numeric(d['weight'], errors='coerce').astype(float)
        bad = ~(w > 0)
        for f in WEIGHT_PLACEHOLDER_FLAGS:
            if f in d: bad |= d[f].fillna(False).astype(bool)
        if getattr(self, 'w_one_is_placeholder', False): bad |= (w == 1.0)
        return w.where(~bad)

    def wlabel(self):
        # sample label: the source variable name only (the description is in the notes); never matches a headline sample
        return f"survey-weighted (weight = {str(self.wvar).split(' (')[0]})"

    def wnote(self, o, ndrop):
        base = (f'SPEC 12.12 survey-weighted variant (never headline): weight = {self.wvar} of the pair rent record (cross-sectional weight '
                f'of its wave); weighted within-cell demeaning and WLS partialling of controls and instrument years, weighted IV/OLS, '
                f'weighted CRV1 SE and first stage, bootstrap weight = survey weight x cluster draw; {ndrop} pairs without a valid weight dropped')
        return base + (f"; Kish effective N {o['kish_n']:,.0f}" if o is not None and 'kish_n' in o else '')

    def run_weighted(self):
        """Survey-weighted versions of the E1, E2 (previous / other-wave instruments) and E1b rows at the headline cell,
        C1 and C2, every type and pooled, standard sample (each sub-concept separately)."""
        if not getattr(self, 'wvar', None): return
        finest = self.head_cell
        lab = self.wlabel()
        if getattr(self, 'S', None) is not None:
            for typ, samp, z in self.samples('pct'):
                if not samp.startswith('standard'): continue
                z = z.copy(); z['sw'] = self.survey_weight(z).values
                nd = int(z.sw.isna().sum())
                for cn in ['C1', 'C2']:
                    ctrl = self.ctrl(cn, typ)
                    wsamp = f'{samp}; {lab}'
                    if self.menu('E1'):
                        o = self.fit(z, ctrl, finest, pz='lz_prev', pyear='zy_prev', seed_label=f'W|E1|{typ}|{samp}|{cn}', wcol='sw')
                        kw = dict(estimand='E1', typ=typ, sample=wsamp, cell=finest, controls=cn, trim='pct', instrument='previous sale',
                                  unit=self.unit_lab(typ), level='1 same object', comparison=f'within {finest} x period', period=self.per_lab(z))
                        self.add(o, use='iv', noise='IV other sale', estimator='survey-weighted 2SLS (FWL), price instrumented by previous sale, instrument-year effects',
                                 notes=self.wnote(o, nd), **kw)
                        self.add(o, use='ols', noise='none', estimator='survey-weighted OLS both ways on the previous-sale IV sample', notes=self.wnote(o, nd), **kw)
                        if o is not None: self.log('E1 weighted', typ, samp, cn, 'N', o['N'], 'bf', round(o['bf'], 3))
                        if z.lz_any.notna().sum() == 0:
                            oo = self.fit(z, ctrl, finest, seed_label=f'W|E1ols|{typ}|{samp}|{cn}', wcol='sw')
                            self.add(oo, use='ols', noise='none', estimator='survey-weighted OLS both ways on all same-object pairs (no price instrument in the data)',
                                     notes='descriptive OLS: no second price observation of the same object exists; ' + self.wnote(oo, nd), **dict(kw, instrument='none'))
                            if oo is not None: self.log('E1 weighted OLS', typ, samp, cn, 'N', oo['N'], 'ols', round(oo['ols_f'], 3))
                    if self.e2_ok():
                        o = self.fit(z, ctrl, finest, pz='lz_any', pyear='zy_any', rz='lq_std', ryear='qy_std', seed_label=f'W|E2|{typ}|{samp}|{cn}', wcol='sw')
                        kw = dict(estimand='E2', typ=typ, sample=wsamp, cell=finest, controls=cn, trim='pct',
                                  instrument='other sale (previous, else next) x other letting (previous, else next, >=180 days)',
                                  unit=self.unit_lab(typ, ', with another sale and another letting'), level='1 same object',
                                  comparison=f'within {finest} x period', period=self.per_lab(z))
                        self.add(o, use='iv', noise='both-way IV', estimator='survey-weighted 2SLS both ways (FWL): price by other sale, rent by other letting; both instrument-year effects',
                                 notes=self.wnote(o, nd), **kw)
                        self.add(o, use='ols', noise='none', estimator='survey-weighted OLS both ways on the both-way IV sample', notes=self.wnote(o, nd), **kw)
                        if o is not None: self.log('E2 weighted', typ, samp, cn, 'N', o['N'], 'prod', round(o['bf'] * o['br'], 3))
        if getattr(self, 'SB', None) is not None and self.menu('E1'):
            S = self.SB[self.SB.trim_pct]
            types = [t for t in self.cfg['type_values'] if (S.type == t).sum() >= MIN_N]
            subs = sorted(S['rsub'].dropna().unique())
            coarse = self.cfg['cell_levels'][-1]
            note = f'price moved to the rent date by a repeat-sales index estimated in this dataset by {coarse} x year (national fallback); every rent paired with its nearest sale'
            for typ, sb in [(t, sb) for sb in subs for t in types + ['pooled']]:
                z = S[S['rsub'] == sb]
                z = z if typ == 'pooled' else z[z.type == typ]
                z = z[~z.flag_any].copy()
                z['sw'] = self.survey_weight(z).values
                nd = int(z.sw.isna().sum())
                slab = ('standard' if len(subs) == 1 else f'standard; sub-concept {sb}') + f'; {lab}'
                for cn in ['C1', 'C2']:
                    o = self.fit(z, self.ctrl(cn, typ), finest, pz='lz_any', pyear='zy_any', seed_label=f'W|E1b|{typ}|{sb}|{cn}', wcol='sw')
                    kw = dict(estimand='E1b', typ=typ, sample=slab, cell=finest, controls=cn, trim='pct', instrument='other sale (previous, else next)',
                              unit=f'{typ}: each rent record with the nearest price record of the same {self.cfg["object_level"]} at any distance',
                              level='1 same object', comparison=f'within {finest} x period', horizon='rent-sale distance all horizons', period=self.per_lab(z))
                    self.add(o, use='iv', noise='IV other sale', estimator='survey-weighted 2SLS (FWL), index-adjusted price instrumented by other sale (previous, else next), instrument-year effects',
                             notes=note + '; ' + self.wnote(o, nd), **kw)
                    self.add(o, use='ols', noise='none', estimator='survey-weighted OLS both ways on the IV sample (index-adjusted price)', notes=note + '; ' + self.wnote(o, nd), **kw)
                    if o is not None: self.log('E1b weighted', typ, cn, 'N', o['N'], 'bf', round(o['bf'], 3))

    def fill_traits(self, S):
        """Traits of the object: a control field that the rent records do not carry (95 percent or more missing) is taken
        from the paired price record (e.g. Singapore rentals carry no floor area or lease; the resale record of the same
        block x flat type does). Fields the rent records do carry are never filled."""
        if not getattr(self, 'ctrl_fields', None) or f'pt_{self.ctrl_fields[0]}' not in self.Pm: return
        P = self.Pm.set_index('obs_id')
        n = 0
        for f in self.ctrl_fields:
            if f not in S or f'pt_{f}' not in P: continue
            if self.R[f].isna().mean() < 0.95: continue   # only traits the rent records do not carry at all
            miss = S[f].isna()
            if miss.any():
                fill = S.loc[miss, 'pid'].map(P[f'pt_{f}'])
                n += int(fill.notna().sum())
                S.loc[miss, f] = fill.values
        if n: self.log('traits filled from the paired price record', n)

    def run_robust_instruments(self):
        """SPEC 10.21: administrative valuation band or recalled purchase price as the price instrument, robustness rows only.
        A numeric field with many values enters in logs (recalled prices are expected indexed to the interview date by the
        adapter); a band enters as the leave-one-out mean ln price of its band within the sample."""
        finest = self.head_cell
        for k, field in self.rob_inst.items():
            for typ, samp, z in self.samples('pct'):
                if not samp.startswith('standard'): continue
                z = z.copy(); v = z[f'rob_{k}']
                num = pd.to_numeric(v, errors='coerce')
                if num.notna().any() and num.nunique() > cm.CAT_MAX_LEVELS:
                    z['rz_rob'] = np.log(num.where(num > 0)); how = f'ln {field}'
                else:
                    g = v.astype(str).where(v.notna())
                    s_ = z.groupby(g).lp.transform('sum'); n_ = z.groupby(g).lp.transform('count')
                    z['rz_rob'] = ((s_ - z.lp) / (n_ - 1)).where(n_ > 1); how = f'leave-one-out mean ln price of the {field} band'
                z['ry_rob'] = 'all'
                o = self.fit(z, self.ctrl('C2', typ), finest, pz='rz_rob', pyear='ry_rob', seed_label=f'E1rob|{typ}|{samp}|{k}')
                self.add(o, estimand='E1', use='iv', typ=typ, sample=samp + '; robustness instrument', cell=finest, controls='C2', trim='pct',
                         instrument=f'{k}: {how}', noise='IV robustness instrument', unit=self.unit_lab(typ), level='1 same object',
                         comparison=f'within {finest} x period', estimator='2SLS (FWL), robustness instrument (SPEC 10.18/10.21); never a main row',
                         period=self.per_lab(z))

    def e2_ok(self):
        """E2 needs a rent instrument: another letting, or another wave of the same object (surveys)."""
        ins = self.cfg['instruments']
        return self.menu('E2') and (ins.get('rent_other_letting', True) or ins.get('other_wave', False))

    def run_e5(self):
        if not self.menu('E5'): return
        finest = self.head_cell
        for typ, samp, z in self.samples('pct'):
            if not samp.startswith('standard'): continue
            ctrl = self.ctrl('C2', typ)
            base = dict(sample=samp, cell=finest, controls='C2', trim='pct', level='1 same object', comparison=f'within {finest} x period')
            # (a) type: the E1/E2 C2 rows at the finest cell, repeated under E5 for completeness
            for r in [r for r in self.rows if r['estimand'] in ('E1', 'E2') and r['type'] == typ and r['sample'] == samp and r['controls'] == 'C2'
                      and r['admin_level'] == finest and r['trim'].startswith('1/99 pct of ln rent') and r['instrument'] in ('previous sale', 'other sale (previous, else next) x other letting (previous, else next, >=180 days)')
                      and not r['row_key'].split('|')[1] == 'ols']:
                rr = dict(r); rr['estimand'] = 'E5'; rr['notes'] = f"by type ({r['estimand']} row repeated); " + str(r.get('notes', ''))
                rr['row_key'] = 'E5type|' + r['row_key']; self.rows.append(rr)
            # (b) price-level quintile sorted on the year-adjusted price instrument, within type
            for est, pz, py in [x for x in [('E1', 'lz_prev', 'zy_prev'), ('E2', 'lz_any', 'zy_any')] if (self.menu('E1') if x[0] == 'E1' else self.e2_ok())]:
                zz = z[z[pz].notna()].copy()
                if est == 'E2': zz = zz[zz.lq_std.notna()]
                if len(zz) < 5 * MIN_N: continue
                adj = zz[pz] - zz.groupby(zz[py].astype(str))[pz].transform('mean')
                if adj.notna().sum() < 5 * MIN_N or adj.nunique() < 5: continue
                if typ == 'pooled': adj = adj - zz.assign(a=adj).groupby(zz['type'].astype(str)).a.transform('mean')
                if adj.notna().sum() < 5 * MIN_N or adj.nunique() < 5: continue
                zz = zz[adj.notna()]; adj = adj[adj.notna()]
                # ties at the cut-offs broken by record id, not row order, so the split is reproducible (2026-11-16)
                order = np.lexsort((zz.rid.astype(str).to_numpy(), adj.round(10).to_numpy()))
                pos = np.empty(len(order), dtype=np.int64); pos[order] = np.arange(1, len(order) + 1)
                zz['qq'] = pd.qcut(pos, 5, labels=False) + 1
                for qn in range(1, 6):
                    zq = zz[zz.qq == qn]
                    lab = f'price-level quintile {qn} of 5 (year-adjusted {"previous" if est == "E1" else "other"}-sale price)'
                    if est == 'E1':
                        o = self.fit(zq, ctrl, finest, pz=pz, pyear=py, seed_label=f'E5q|{typ}|{qn}|E1')
                        self.add(o, estimand='E5', use='iv', typ=typ, instrument='previous sale', noise='IV other sale', horizon='',
                                 unit=self.unit_lab(typ, f'; {lab}'), estimator='2SLS (FWL), price instrumented by previous sale',
                                 notes=lab, period=self.per_lab(zq), **dict(base, sample=f'{samp}; {lab}'))
                    else:
                        o = self.fit(zq, ctrl, finest, pz=pz, pyear=py, rz='lq_std', ryear='qy_std', seed_label=f'E5q|{typ}|{qn}|E2')
                        self.add(o, estimand='E5', use='iv', typ=typ, instrument='other sale x other letting', noise='both-way IV', horizon='',
                                 unit=self.unit_lab(typ, f'; {lab}'), estimator='2SLS both ways (FWL)', notes=lab, period=self.per_lab(zq),
                                 **dict(base, sample=f'{samp}; {lab}'))
            # (c) horizon. Forward: years between the previous sale and the pair sale. Both-way: the nearest standard other
            #     letting whose distance from the pair letting falls in the window (one instrument per window).
            for hl, a, b in HORIZONS:
                zh = z[(z.hz_prev >= a) & (z.hz_prev < b)]
                o = self.fit(zh, ctrl, finest, pz='lz_prev', pyear='zy_prev', seed_label=f'E5h|{typ}|{hl}|E1')
                self.add(o, estimand='E5', use='iv', typ=typ, instrument='previous sale', noise='IV other sale', horizon=f'previous sale {hl} before the pair sale',
                         unit=self.unit_lab(typ), estimator='2SLS (FWL), price instrumented by previous sale', period=self.per_lab(zh), **base)
                cand = self.RC[(~self.RC.fl) & (self.RC.hz >= a) & (self.RC.hz < b)].copy()
                cand['ad'] = cand.hz
                cand = cand.sort_values(['rid', 'ad', 'dirn', 'rid2']).drop_duplicates('rid').set_index('rid')
                zw = z.copy(); zw['lq_w'] = np.log(zw.rid.map(cand.v)); zw['qy_w'] = pd.to_datetime(zw.rid.map(cand.d)).dt.year.astype('Int64').astype(str)
                o = self.fit(zw, ctrl, finest, pz='lz_any', pyear='zy_any', rz='lq_w', ryear='qy_w', seed_label=f'E5h|{typ}|{hl}|E2')
                self.add(o, estimand='E5', use='iv', typ=typ, instrument='other sale x nearest standard other letting in window', noise='both-way IV',
                         horizon=f'other letting {hl} from the pair letting', unit=self.unit_lab(typ, ', with another sale and another letting in the window'),
                         estimator='2SLS both ways (FWL), in-sample cell effects', period=self.per_lab(zw), **base)
                if o is not None: self.log('E5 horizon', typ, hl, 'N', o['N'], 'bf', round(o['bf'], 3), 'br', round(o['br'], 3), 'prod', round(o['bf'] * o['br'], 3))

    # ------------------------------------------------------------------------------------------------------------
    # E1b (SPEC 10.1): nearest sale at any distance, price moved to the rent date with a repeat-sales index
    # ------------------------------------------------------------------------------------------------------------
    def repeat_sales_index(self):
        """Repeat-sales (BMN) log index by coarsest comparison cell x year from consecutive sales of the same object
        (main price concepts, all objects); same-year pairs dropped; 1/99 trim of the log change. Cells with fewer
        than 200 pairs, and cell-years without data, fall back to the national index."""
        coarse = self.cfg['cell_levels'][-1]
        pc = "', '".join(self.cfg['price_concepts_main'])
        RS = self.con.sql(f"""with s as (select object_id, obs_id, "{coarse}" c, year("date") y, ln(value_nominal) lv, "date" d from '{self.rec.as_posix()}'
                     where side = 'price' and concept in ('{pc}') and object_id is not null and "date" is not null),
                 l as (select c, y, lv, lag(y) over w y0, lag(lv) over w lv0 from s window w as (partition by object_id order by d, obs_id))
                 select c, y0, y, lv - lv0 dl from l where y0 is not null and y0 <> y""").df()
        lo, hi = RS.dl.quantile([.01, .99]); RS = RS[RS.dl.between(lo, hi)]
        years = np.arange(int(RS.y0.min()), int(RS.y.max()) + 1)
        T = len(years)

        def solve(d):
            i0 = d.y0.values.astype(int) - years[0]; i1 = d.y.values.astype(int) - years[0]
            XtX = np.zeros((T, T)); Xty = np.zeros(T)
            for a, b, s in [(i1, i1, 1), (i0, i0, 1), (i1, i0, -1), (i0, i1, -1)]:
                np.add.at(XtX, (a, b), s)
            np.add.at(Xty, i1, d.dl.values); np.add.at(Xty, i0, -d.dl.values)
            obs = np.diag(XtX) > 0
            k = np.where(obs)[0]; k = k[1:]          # normalise the first observed year to 0
            idx = np.full(T, np.nan); idx[np.where(obs)[0][0]] = 0.0
            idx[k] = np.linalg.lstsq(XtX[np.ix_(k, k)], Xty[k], rcond=None)[0]
            return pd.Series(idx, index=years)
        nat = solve(RS)
        out = {'__national__': nat}
        for cc, d in RS.groupby('c'):
            if len(d) >= 200: out[cc] = solve(d)
        self.rsi, self.rsi_years = out, years
        self.log('repeat-sales index: pairs', len(RS), 'cells with own index', len(out) - 1, 'cell level', coarse)

    def rsi_value(self, cells, yrs):
        nat = self.rsi['__national__']
        v = np.array([self.rsi.get(c, nat).get(y, np.nan) if pd.notna(c) else np.nan for c, y in zip(cells, yrs)], float)
        fb = np.array([nat.get(y, np.nan) for y in yrs], float)
        return np.where(np.isnan(v), fb, v)

    def build_e1b(self):
        c = self.con
        self.repeat_sales_index()
        c.sql("""create or replace table PB as select r.rid, p.pid, r.object_id, r.d dr, p.d dp, p.v vp, r.sub rsub, p.sub psub, abs(datediff('day', r.d, p.d)) / 365.25 hz
                 from RR r join PP p on p.object_id = r.object_id
                 qualify row_number() over (partition by r.rid order by abs(datediff('day', r.d, p.d)), p.pid) = 1""")
        cond = f"(p.d < least(a.dr, a.dp) - interval {PRICE_GAP_DAYS} day or p.d > greatest(a.dr, a.dp) + interval {PRICE_GAP_DAYS} day)"
        c.sql(f"""create or replace table PBC as select a.rid, p.pid, p.d, p.v, case when p.d < a.dp then -1 else 1 end dirn
                  from PB a join PP p on p.object_id = a.object_id and p.pid <> a.pid and p.sub = a.psub and {cond}""")
        prev = c.sql("select rid, v p_prev, d d_prev from PBC where dirn = -1 qualify row_number() over (partition by rid order by d desc, pid) = 1").df()
        nxt = c.sql("select rid, v p_next, d d_next from PBC where dirn = 1 qualify row_number() over (partition by rid order by d, pid) = 1").df()
        S = c.sql('select * from PB order by rid').df().merge(prev, on='rid', how='left').merge(nxt, on='rid', how='left')
        keep = [k for k in self.R.columns if k not in ('object_id', 'date', 'wave', 'value_nominal', 'side', 'concept')]
        S = S.merge(self.R[keep + ['value_nominal']].rename(columns={'obs_id': 'rid', 'value_nominal': 'vr'}), on='rid', how='left')
        coarse = self.cfg['cell_levels'][-1]
        yr_r = pd.to_datetime(S.dr).dt.year.values; yr_s = pd.to_datetime(S.dp).dt.year.values
        S['idx_move'] = self.rsi_value(S[coarse].values, yr_r) - self.rsi_value(S[coarse].values, yr_s)
        S['lr'] = np.log(S.vr); S['lp'] = np.log(S.vp) + S.idx_move
        self.fill_traits(S)
        yr = lambda s: pd.to_datetime(s).dt.year.astype('Int64').astype(str)
        S['lz_prev'] = np.log(S.p_prev); S['zy_prev'] = yr(S.d_prev)
        S['lz_next'] = np.log(S.p_next); S['zy_next'] = yr(S.d_next)
        S['lz_any'] = S.lz_prev.fillna(S.lz_next); S['zy_any'] = np.where(S.lz_prev.notna(), S.zy_prev, S.zy_next)
        S = S[S.lp.notna()].reset_index(drop=True)
        S['trim_pct'] = cm.pct_trim_mask(S, ['lr', 'lp'], ['period', 'type'])
        self.SB = S
        self.log('E1b pairs (each rent, nearest sale at any distance)', len(S), 'median horizon', round(S.hz.median(), 2), 'with other sale', int(S.lz_any.notna().sum()))

    def run_e1b(self):
        if not self.menu('E1') or not (self.cfg['instruments'].get('price_other_sale', True) or self.cfg['instruments'].get('other_wave')): return
        self.build_e1b()
        S = self.SB[self.SB.trim_pct]
        finest = self.head_cell
        coarse = self.cfg['cell_levels'][-1]
        types = [t for t in self.cfg['type_values'] if (S.type == t).sum() >= MIN_N]
        note = f'price moved to the rent date by a repeat-sales index estimated in this dataset by {coarse} x year (national fallback); every rent paired with its nearest sale'
        subs = sorted(S['rsub'].dropna().unique())
        for typ, sb in [(t, sb) for sb in subs for t in types + ['pooled']]:
            z0 = S[S['rsub'] == sb]
            z0 = z0 if typ == 'pooled' else z0[z0.type == typ]
            z0 = z0[~z0.flag_any]
            slab = 'standard' if len(subs) == 1 else f'standard; sub-concept {sb}'
            for hl, a, b in [('all horizons', 0, 999)] + HORIZONS:
                z = z0[(z0.hz >= a) & (z0.hz < b)]
                for cn in (['C0', 'C1', 'C2'] if hl == 'all horizons' else ['C2']):
                    for iname, (pz, py) in {'other sale (previous, else next)': ('lz_any', 'zy_any'), 'previous sale': ('lz_prev', 'zy_prev')}.items():
                        if iname == 'previous sale' and cn != 'C2': continue
                        o = self.fit(z, self.ctrl(cn, typ), finest, pz=pz, pyear=py, seed_label=f'E1b|{typ}|{hl}|{cn}|{iname}')
                        kw = dict(estimand='E1b', typ=typ, sample=slab, cell=finest, controls=cn, trim='pct', instrument=iname,
                                  unit=f'{typ}: each rent record with the nearest price record of the same {self.cfg["object_level"]} at any distance',
                                  level='1 same object', comparison=f'within {finest} x period', horizon=f'rent-sale distance {hl}', period=self.per_lab(z))
                        self.add(o, use='iv', noise='IV other sale', estimator=f'2SLS (FWL), index-adjusted price instrumented by {iname}, instrument-year effects', notes=note, **kw)
                        if iname.startswith('other'):
                            self.add(o, use='ols', noise='none', estimator='OLS both ways on the IV sample (index-adjusted price)', notes=note, **kw)
                        if o is not None: self.log('E1b', typ, hl, cn, iname, 'N', o['N'], 'bf', round(o['bf'], 3))

    # ------------------------------------------------------------------------------------------------------------
    # E3 and E4: area ladder from the micro records
    # ------------------------------------------------------------------------------------------------------------
    def area_records(self, standard_only=True):
        cfg = self.cfg
        c2 = list(cfg['controls'].get('C2', [])); c1 = list(cfg['controls'].get('C1', []))
        ctrl = list(dict.fromkeys(c1 + c2))
        need = [f for f in ctrl if self.kinds.get(f) in ('log_drop', 'cat_drop')]
        where = ' and '.join([f'"{f}" is not null' for f in need] + [f'"{f}" > 0' for f in need if self.kinds[f] == 'log_drop']) or 'true'
        rc = "', '".join(cfg['rent_concepts_main']); pc = "', '".join(cfg['price_concepts_main'])
        geo = list(dict.fromkeys(cfg['cell_levels']))
        flags = [f for f in ['flag_regulated', 'flag_social', 'flag_nonstandard_let'] if f in self.cols]
        avail = [r[0] for r in self.con.sql(f"describe select * from '{self.rec.as_posix()}'").fetchall()]
        xh = ['x_half'] if 'x_half' in avail else []
        wsel = (['weight'] + [f for f in WEIGHT_PLACEHOLDER_FLAGS if f in avail]) if (getattr(self, 'wvar', None) and standard_only) else []   # SPEC 12.12
        sel = ', '.join(f'"{c}"' for c in dict.fromkeys(['obs_id', 'object_id', 'side', 'date', 'value_nominal', 'type'] + ctrl + geo + flags + xh + wsel))
        # one record per object and side (the first); standard records only, or all records as a published aggregate would
        flag_where = (' and '.join(f'not coalesce("{f}", false)' for f in flags) or 'true') if standard_only else 'true'
        A = self.con.sql(f"""select {sel} from '{self.rec.as_posix()}' where ((side = 'rent' and concept in ('{rc}')) or (side = 'price' and concept in ('{pc}')))
                             and {where} and {flag_where} and "type" in ('house', 'flat')
                             qualify object_id is null or row_number() over (partition by side, object_id order by "date", obs_id) = 1""").df()
        # SPEC 11.16: records without unit identity (object_id null) all enter their cell; their halves come from x_half
        # (random by record) when present, else crc32(obs_id) % 2. Objects with identity: first record, halves by object.
        A['yr'] = pd.to_datetime(A.date).dt.year
        A['lv'] = np.log(A.value_nominal)
        # years of common coverage: each side has at least a quarter of its median yearly count
        cnt = A.groupby(['side', 'yr']).size().unstack(0).fillna(0)
        ok = (cnt >= 0.25 * cnt.median()).all(axis=1)
        yrs = sorted(cnt.index[ok])
        # longest contiguous run
        best, cur = [], []
        for y in yrs:
            cur = cur + [y] if cur and y == cur[-1] + 1 else [y]
            if len(cur) > len(best): best = cur
        if not best:   # sparse surveys or decades: every year in which both sides have records
            best = sorted(cnt.index[(cnt > 0).all(axis=1)])
        self.area_years = best
        if not best:
            self.log('area records: no year with both sides; E3/E4 not run'); self.A = None; return
        A = A[A.yr.isin(best)].reset_index(drop=True)
        A = A[cm.pct_trim_mask(A, ['lv'], ['side', 'type', 'yr'])].reset_index(drop=True)
        self.log('area records', A.groupby(['type', 'side']).size().to_dict(), 'years', best[0], '-', best[-1])
        noid = A.object_id.isna().values
        A['half'] = np.asarray(cm.stable_half(A.object_id.where(~A.object_id.isna(), A.obs_id))).astype(np.int64)
        if 'x_half' in A:
            # fix pass 2026-11-15 (SPEC 11.16): an adapter-written x_half is authoritative wherever present (random by
            # record, or by the underlying unit or parcel when one object id per record would split a repeat-sold parcel)
            xhv = pd.to_numeric(A.x_half, errors='coerce')
            A.loc[xhv.notna().values, 'half'] = xhv[xhv.notna().values].astype(int) % 2
        if noid.any(): self.log('area records without unit identity (all records used, 11.16)', int(noid.sum()))
        finest = cfg['cell_levels'][0]
        for cn, flds in [('C1', c1), ('C2', c2)]:
            A['adj_' + cn] = np.nan
            for (sd, t), idx in A.groupby(['side', 'type']).groups.items():
                d = A.loc[idx]
                cell = (d[finest].astype(str) + '|' + d.yr.astype(str)).values
                gi, gu = pd.factorize(cell); ng = len(gu)
                X = cm.control_matrix(d, flds)
                X = np.where(np.isfinite(X), X, 0.0)
                Xd = cm.demean(X, gi, ng); yd = cm.demean(d.lv.values, gi, ng)
                try:
                    b = np.linalg.lstsq(Xd.T @ Xd, Xd.T @ yd, rcond=None)[0]
                except np.linalg.LinAlgError:
                    b = np.linalg.pinv(Xd.T @ Xd) @ (Xd.T @ yd)
                A.loc[idx, 'adj_' + cn] = d.lv.values - X @ b
                del X, Xd
        A['adj_C0'] = A.lv
        if wsel:
            # SPEC 12.12: survey-weighted hedonic residuals for the weighted E3 rows (records with a valid weight only):
            # weighted within finest cell x year demeaning, WLS coefficients, adjusted value = ln value - X b
            A['sw_'] = self.survey_weight(A).values
            for cn, flds in [('C1', c1), ('C2', c2)]:
                A['wadj_' + cn] = np.nan
                for (sd, t), idx in A[A.sw_.notna()].groupby(['side', 'type']).groups.items():
                    d = A.loc[idx]; sw = d.sw_.values
                    gi, gu = pd.factorize((d[finest].astype(str) + '|' + d.yr.astype(str)).values); ng = len(gu)
                    X = cm.control_matrix(d, flds); X = np.where(np.isfinite(X), X, 0.0)
                    Xd = cm.demean(X, gi, ng, sw); yd = cm.demean(d.lv.values, gi, ng, sw)
                    XtW = (Xd * sw[:, None]).T
                    b = np.linalg.lstsq(XtW @ Xd, XtW @ yd, rcond=None)[0]
                    A.loc[idx, 'wadj_' + cn] = d.lv.values - X @ b
            A['wadj_C0'] = A.lv.where(A.sw_.notna())
        self.A = A
        # parent maps: modal parent per unit (ties to the smallest code), deterministic
        self.parent = {}
        levels = cfg['cell_levels'] + [b for b, _ in self.band_cells if b in A]
        for i, u in enumerate(cfg['cell_levels']):
            for p in cfg['cell_levels'][i + 1:]:
                m = A.dropna(subset=[u, p]).groupby([u, p]).size().reset_index(name='n').sort_values([u, 'n', p], ascending=[True, False, True])
                self.parent[(u, p)] = m.drop_duplicates(u).set_index(u)[p]

    def area_cells(self, A, unit, cn, years=None):
        d = A if years is None else A[A.yr.isin(years)]
        g = d.groupby(['type', unit, 'yr', 'side', 'half'])['adj_' + cn].agg(['mean', 'size']).reset_index()
        g['k'] = np.where(g.side == 'rent', 'r', 'p') + np.where(g.half == 0, 'a', 'b')
        W = g.pivot_table(index=['type', unit, 'yr'], columns='k', values=['mean', 'size']).dropna()
        W.columns = [f'{a}_{b}' for a, b in W.columns]
        W = W.reset_index()
        for k in ['size_ra', 'size_rb', 'size_pa', 'size_pb', 'mean_ra', 'mean_rb', 'mean_pa', 'mean_pb']:
            if k not in W: W[k] = np.nan   # one side absent at this level: no cells pass the count rule
        return W

    def split_half(self, S, fe, clu, seed_label, wcol='w', a=('mean_ra', 'mean_rb', 'mean_pa', 'mean_pb')):
        gi, gu = pd.factorize(S[fe].astype(str)); ng = len(gu)
        ci, cu = pd.factorize(S[clu].astype(str), sort=True); nc = len(cu)   # sorted codes, as above
        V = {k: S[k].values.astype(float) for k in a}
        w0 = S[wcol].values

        def est(w):
            ww = w0 * w
            ra, rb, pa, pb = [cm.demean(V[k], gi, ng, ww) for k in a]
            return dict(bf=(ww * ra * pb).sum() / (ww * pa * pb).sum(), br=(ww * pa * rb).sum() / (ww * ra * rb).sum(),
                        of=(ww * ra * pa).sum() / (ww * pa * pa).sum(), orr=(ww * ra * pa).sum() / (ww * ra * ra).sum(),
                        fsp=(ww * pa * pb).sum() / (ww * pb * pb).sum(), fsr=(ww * ra * rb).sum() / (ww * rb * rb).sum())
        o = est(np.ones(len(S)))
        # cluster-robust first-stage F (weighted)
        ra, rb, pa, pb = [cm.demean(V[k], gi, ng, w0) for k in a]

        def F(e, i):
            b = (w0 * i * e).sum() / (w0 * i * i).sum(); u = e - b * i
            s = np.bincount(ci, w0 * i * u, nc); v = (s ** 2).sum() / (w0 * i * i).sum() ** 2 * nc / max(nc - 1, 1)
            return b ** 2 / v
        o['F_p'], o['F_r'] = F(pa, pb), F(ra, rb)
        D = pd.DataFrame([est(w) for w in cm.bayes_weights(ci, nc, self.B, cm.stable_seed(seed_label))])
        q = lambda s: tuple(np.quantile(s, [.025, .975]))
        o.update(N=len(S), n_clusters=nc, cluster=clu)
        o['bf_lo'], o['bf_hi'] = q(D.bf); o['br_lo'], o['br_hi'] = q(D.br); o['prod_lo'], o['prod_hi'] = q(D.bf * D.br)
        o['of_lo'], o['of_hi'] = q(D['of']); o['orr_lo'], o['orr_hi'] = q(D.orr); o['oprod_lo'], o['oprod_hi'] = q(D['of'] * D.orr)
        return o

    def add_area(self, o, *, estimand, typ, unit, comp, cn, kind, horizon='', sample='standard', notes='', period=''):
        r = dict(slug=self.slug, country=self.country, dataset=self.dsname, data_type='area aggregate built from the micro records',
                 period=period, unit=f'{typ}: {unit} x year levels (first record per object and side)', level=f'area: {unit}',
                 comparison=comp, rent_concept='/'.join(self.cfg['rent_concepts_main']), price_concept='/'.join(self.cfg['price_concepts_main']),
                 controls=cn, noise_correction='split-half' if kind == 'iv' else 'none', trim=TRIM_LAB['area'],
                 estimator=('split-half IV both ways (A on A instrumented by B), harmonic-count weights' if kind == 'iv' else 'OLS both ways on half-A levels, same cells'),
                 script='std/engine.py', reliability=np.nan, reliability_note='not scored by engine v1', estimand=estimand,
                 band=('B1' if unit == 'band_B1' else ''), admin_level=dict(self.band_cells).get(unit, unit), sample=sample, horizon=horizon,
                 bootstrap_draws=self.B, engine_version=ENGINE_VERSION, adapter_version=self.adapter_version, records_sha256=self.records_sha,
                 check_status='not checked', type=typ, instrument='split halves of objects' if kind == 'iv' else 'none',
                 price_class=self.price_class_label(), rent_class='/'.join(self.cfg['rent_concepts_main']))
        r['row_key'] = '|'.join(str(v) for v in [estimand, kind, typ, sample, unit, cn, comp, horizon])
        if o is None:
            r['notes'] = 'not estimable (too few cells); ' + notes; self.rows.append(r); return
        if kind == 'iv':
            r.update(beta_f=o['bf'], beta_f_lo=o['bf_lo'], beta_f_hi=o['bf_hi'], beta_r=o['br'], beta_r_lo=o['br_lo'], beta_r_hi=o['br_hi'],
                     product=o['bf'] * o['br'], product_lo=o['prod_lo'], product_hi=o['prod_hi'], first_stage_F=min(o['F_p'], o['F_r']),
                     first_stage_F_price=o['F_p'], first_stage_F_rent=o['F_r'])
        else:
            r.update(beta_f=o['of'], beta_f_lo=o['of_lo'], beta_f_hi=o['of_hi'], beta_r=o['orr'], beta_r_lo=o['orr_lo'], beta_r_hi=o['orr_hi'],
                     product=o['of'] * o['orr'], product_lo=o['oprod_lo'], product_hi=o['oprod_hi'])
        r.update(N=o['N'], n_clusters=o['n_clusters'], cluster=o['cluster'], notes=notes)
        self.rows.append(r)

    def run_e3_e4(self):
        if not (self.menu('E3') or self.menu('E4')): return
        for samp_ in ['standard', 'all records (flagged lets included, as a published aggregate)']:
            self.area_records(standard_only=(samp_ == 'standard'))
            if self.A is None or not len(self.A): continue
            self.run_e3_e4_sample(samp_)
            if samp_ == 'standard' and getattr(self, 'wvar', None) and 'wadj_C2' in self.A and self.menu('E3'):
                self.run_e3_weighted(samp_)   # SPEC 12.12

    def area_cells_w(self, A, unit, cn):
        """Survey-weighted unit x year x side x half cells (SPEC 12.12): mean = sum(w adj) / sum(w) over records with a
        valid weight; size = record count (for the 10+ rule); sw = summed survey weights."""
        d = A[A['wadj_' + cn].notna()]
        d = d.assign(_wy=d.sw_ * d['wadj_' + cn])
        g = d.groupby(['type', unit, 'yr', 'side', 'half']).agg(swy=('_wy', 'sum'), sw=('sw_', 'sum'), size=('sw_', 'size')).reset_index()
        g['mean'] = g.swy / g.sw
        g['k'] = np.where(g.side == 'rent', 'r', 'p') + np.where(g.half == 0, 'a', 'b')
        W = g.pivot_table(index=['type', unit, 'yr'], columns='k', values=['mean', 'size', 'sw']).dropna()
        W.columns = [f'{a}_{b}' for a, b in W.columns]
        W = W.reset_index()
        for k in [f'{m}_{s}' for m in ['size', 'mean', 'sw'] for s in ['ra', 'rb', 'pa', 'pb']]:
            if k not in W: W[k] = np.nan
        return W

    def run_e3_weighted(self, sample):
        """Survey-weighted E3 rows (C1, C2; split-half IV both ways, OLS for C2): survey-weighted hedonic residuals,
        survey-weighted cell means, cells with 10+ records per side and half, cell weight 1/(1/W_r + 1/W_p) with W_s the
        summed survey weights of side s in the cell (both halves), i.e. the harmonic-count weight with counts replaced
        by the population each side's records represent. Same comparisons and cluster rules as the unweighted rows."""
        A = self.A
        lv = self.cfg['cell_levels']; yrs = self.area_years; per = f'{yrs[0]}-{yrs[-1]}'
        wsamp = f'{sample}; {self.wlabel()}'
        nd = int(A.sw_.isna().sum())
        for i, u in enumerate(lv):
            ups = lv[i + 1:]
            for cn in ['C1', 'C2']:
                W = self.area_cells_w(A, u, cn)
                for p in ups: W[p] = W[u].map(self.parent[(u, p)])
                W = W[(W[['size_ra', 'size_rb', 'size_pa', 'size_pb']] >= AREA_MIN_PER_HALF).all(axis=1)].copy()
                W['w'] = 1 / (1 / (W.sw_ra + W.sw_rb) + 1 / (W.sw_pa + W.sw_pb))
                for typ in ['house', 'flat']:
                    Wt = W[W.type == typ].copy()
                    comps = [(f'{u} within {p} x year', p, p) for p in ups] + [(f'{u}, year effects only', None, ups[0] if ups else u)]
                    for comp, big, clu in comps:
                        Wt['fe'] = (Wt[big].astype(str) + '|' if big else '') + Wt.yr.astype(str)
                        Sx = Wt.dropna(subset=[clu] + ([big] if big else []))
                        Sx = Sx[Sx.groupby('fe').fe.transform('size') >= 2].reset_index(drop=True)
                        if len(Sx) and Sx[clu].nunique() < 2 and Sx[u].nunique() >= 2: clu = u   # single-unit parent (2026-11-15)
                        note = (f'SPEC 12.12 survey-weighted variant (never headline): weight = {self.wvar}; survey-weighted hedonic residuals and cell means; '
                                f'cell weight 1/(1/W_rent + 1/W_price), W = summed survey weights per side; {nd} area records without a valid weight dropped')
                        if len(Sx) < 20 or Sx[clu].nunique() < 2:
                            self.add_area(None, estimand='E3', typ=typ, unit=u, comp=comp, cn=cn, kind='iv', period=per, sample=wsamp, notes=note); continue
                        o = self.split_half(Sx, 'fe', clu, f'E3W|{sample}|{typ}|{u}|{cn}|{comp}')
                        note = f"cells need {AREA_MIN_PER_HALF}+ rent and price records per half; F price {o['F_p']:.0f}, rent {o['F_r']:.0f}" + ('; few clusters, intervals coarse' if o['n_clusters'] < 30 else '') + '; ' + note
                        self.add_area(o, estimand='E3', typ=typ, unit=u, comp=comp, cn=cn, kind='iv', notes=note, period=per, sample=wsamp)
                        if cn == 'C2': self.add_area(o, estimand='E3', typ=typ, unit=u, comp=comp, cn=cn, kind='ols', notes=note, period=per, sample=wsamp)
                        self.log('E3 weighted', typ, u, cn, comp, 'N', o['N'], 'bf', round(o['bf'], 3), 'br', round(o['br'], 3), 'prod', round(o['bf'] * o['br'], 3))

    def run_e3_e4_sample(self, sample):
        A = self.A
        lv = self.cfg['cell_levels']
        yrs = self.area_years
        per = f'{yrs[0]}-{yrs[-1]}'
        for i, u in enumerate(lv):
            ups = lv[i + 1:]
            for cn in ['C0', 'C1', 'C2']:
                W = self.area_cells(A, u, cn)
                for p in ups: W[p] = W[u].map(self.parent[(u, p)])
                W = W[(W[['size_ra', 'size_rb', 'size_pa', 'size_pb']] >= AREA_MIN_PER_HALF).all(axis=1)].copy()
                W['w'] = 1 / (1 / (W.size_ra + W.size_rb) + 1 / (W.size_pa + W.size_pb))
                for typ in ['house', 'flat']:
                    Wt = W[W.type == typ].copy()
                    comps = [(f'{u} within {p} x year', p, p) for p in ups] + [(f'{u}, year effects only', None, ups[0] if ups else u)]
                    for comp, big, clu in comps:
                        Wt['fe'] = (Wt[big].astype(str) + '|' if big else '') + Wt.yr.astype(str)
                        Sx = Wt.dropna(subset=[clu] + ([big] if big else []))
                        Sx = Sx[Sx.groupby('fe').fe.transform('size') >= 2].reset_index(drop=True)
                        # 2026-11-15 (user decision): a parent level with a single unit (Dubai emirate) cannot carry
                        # inference; cluster on the unit itself, as engine_area.py does
                        if len(Sx) and Sx[clu].nunique() < 2 and Sx[u].nunique() >= 2: clu = u
                        if len(Sx) < 20 or Sx[clu].nunique() < 2:
                            self.add_area(None, estimand='E3', typ=typ, unit=u, comp=comp, cn=cn, kind='iv', period=per, sample=sample); continue
                        o = self.split_half(Sx, 'fe', clu, f'E3|{sample}|{typ}|{u}|{cn}|{comp}')
                        note = f"cells need {AREA_MIN_PER_HALF}+ rent and price records per half; F price {o['F_p']:.0f}, rent {o['F_r']:.0f}" + ('; few clusters, intervals coarse' if o['n_clusters'] < 30 else '')
                        if self.menu('E3'):
                            self.add_area(o, estimand='E3', typ=typ, unit=u, comp=comp, cn=cn, kind='iv', notes=note, period=per, sample=sample)
                            if cn == 'C2': self.add_area(o, estimand='E3', typ=typ, unit=u, comp=comp, cn=cn, kind='ols', notes=note, period=per, sample=sample)
                        self.log('E3', sample[:8], typ, u, cn, comp, 'N', o['N'], 'bf', round(o['bf'], 3), 'br', round(o['br'], 3), 'prod', round(o['bf'] * o['br'], 3))
        # E4: levels vs changes, first two vs last two years of common coverage, C2-adjusted, net of side x type x year means
        if not self.menu('E4') or len(yrs) < 4: return
        A = A.copy()
        A['adj'] = A.adj_C2 - A.groupby(['side', 'type', 'yr']).adj_C2.transform('mean')
        early, late = yrs[:2], yrs[-2:]
        hz = f'{early[0]}-{early[1]} to {late[0]}-{late[1]}'
        for i, u in enumerate(lv):
            ups = lv[i + 1:]
            ws = []
            for nm, yy in [('e', early), ('l', late)]:
                d = A[A.yr.isin(yy)]
                g = d.groupby(['type', u, 'side', 'half']).adj.agg(['mean', 'size']).reset_index()
                g['k'] = nm + np.where(g.side == 'rent', 'r', 'p') + np.where(g.half == 0, 'a', 'b')
                ws.append(g.pivot_table(index=['type', u], columns='k', values=['mean', 'size']))
            W = pd.concat(ws, axis=1).dropna()
            W.columns = [f'{a}_{b}' for a, b in W.columns]; W = W.reset_index()
            need_c = [f'{m}_{w}{s_}{h}' for m in ['mean', 'size'] for w in 'el' for s_ in 'rp' for h in 'ab']
            if any(k not in W for k in need_c) or not len(W):
                self.log('E4', u, 'skipped: a side or window has no cells'); continue
            W = W[(W[[c for c in W.columns if c.startswith('size_')]] >= AREA_MIN_PER_HALF).all(axis=1)].copy()
            for p in ups: W[p] = W[u].map(self.parent[(u, p)])
            for k in ['ra', 'rb', 'pa', 'pb']: W[f'd_{k}'] = W[f'mean_l{k}'] - W[f'mean_e{k}']
            W['w'] = 1 / (1 / (W.size_lra + W.size_lrb) + 1 / (W.size_lpa + W.size_lpb))
            for typ in ['house', 'flat']:
                Wt = W[W.type == typ].copy()
                for comp, big, clu in [(f'{u} within {p}', p, p) for p in ups[:1]] + [(f'{u}, all units', None, ups[0] if ups else u)]:
                    Wt['fe'] = Wt[big].astype(str) if big else 'all'
                    Sx = Wt.dropna(subset=[clu]); Sx = Sx[Sx.groupby('fe').fe.transform('size') >= 2].reset_index(drop=True)
                    if len(Sx) and Sx[clu].nunique() < 2 and Sx[u].nunique() >= 2: clu = u   # single-unit parent (2026-11-15)
                    for samp, cols in [('levels (first window)', ('mean_era', 'mean_erb', 'mean_epa', 'mean_epb')), ('changes', ('d_ra', 'd_rb', 'd_pa', 'd_pb'))]:
                        o = None
                        if len(Sx) >= 20 and Sx[clu].nunique() >= 2:
                            o = self.split_half(Sx, 'fe', clu, f'E4|{sample}|{typ}|{u}|{comp}|{samp}', a=cols)
                        self.add_area(o, estimand='E4', typ=typ, unit=u, comp=comp, cn='C2', kind='iv', horizon=hz, sample=f'{sample}; {samp}',
                                      notes='same units in both windows; values net of side x type x year means', period=hz)
                        if o is not None: self.log('E4', sample[:8], typ, u, comp, samp, 'N', o['N'], 'prod', round(o['bf'] * o['br'], 3))

    # ------------------------------------------------------------------------------------------------------------
    def write(self):
        L = pd.DataFrame(self.rows)
        for k in LEDGER_COLS:
            if k not in L: L[k] = np.nan
        if self.notes_global:
            L['notes'] = L.notes.fillna('').astype(str) + ' [' + '; '.join(self.notes_global) + ']'
        out = STD / 'ledger' / (f'{self.slug}.csv' if not self.only and not self.quick else f'{self.slug}_dev.csv')
        L[LEDGER_COLS].to_csv(out, index=False, float_format='%.5f')
        self.log('ledger written', out, len(L), 'rows')
        return out

    def run(self):
        self.log('engine', ENGINE_VERSION, 'slug', self.slug, 'records', self.rec, 'sha256', self.records_sha[:16], 'draws', self.B)
        if self.cfg['record_type'] == 'area':
            import engine_area
            engine_area.AreaRunner(self).run()
            out = self.write()
            self.log('done in', round(time.time() - self.T0), 's')
            return out
        self.load()
        only = self.only
        if (self.menu('E1') or self.menu('E2')) and (not only or only & {'E1', 'E2', 'E5', 'E1b'}):
            self.build_pairs()
            if not only or only & {'E1', 'E2', 'E5'}: self.run_e1_e2(); self.run_robust_instruments()
            if not only or 'E5' in only: self.run_e5()
            if not only or 'E1b' in only: self.run_e1b()
            if not only or only & {'E1', 'E2'}: self.run_variants()
            if not only or only & {'E1', 'E2', 'E1b'}: self.run_weighted()   # SPEC 12.12 survey-weighted variants
        if not only or only & {'E3', 'E4'}: self.run_e3_e4()
        out = self.write()
        self.log('done in', round(time.time() - self.T0), 's')
        return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('slug'); ap.add_argument('--quick', action='store_true', help='50 bootstrap draws (smoke test)')
    ap.add_argument('--only', nargs='*', help='development: run only these estimands (E1 E2 E1b E3 E4 E5); writes a partial ledger')
    a = ap.parse_args()
    Engine(a.slug, quick=a.quick, only=a.only).run()
