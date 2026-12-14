# Area-record path of the engine (std/SPEC.md section 11, std/AREA_FORMAT.md). Called by std/engine.py when the config's
# record_type is 'area'; writes the same ledger columns.
#
# Row pools per side (x_row_role / x_main / flags as written by the adapters):
#   main      x_main True (all rows of the main concepts if the column is absent), no regulated / social / benefit /
#             rent-cap / mixed-segment / exclude-summary flag, cells with 10+ underlying records (11.25; unknown counts kept)
#   flagged   rows whose x_row_role is one of ROLE_RUNS (mixed_segment, dominant_type_pair, mixed_stock, valuation,
#             flagged_social, per_dwelling_alt, quarterly_alt), or flag_mixed_segment rows; each role is its own pool
#   Estimations: main rent x main price (main rows); every pair of pools where at least one side is flagged and both are
#   available (flagged rows, labelled 'flagged <rent role> x <price role>', never main); main pools including small cells
#   at the finest level (robustness, 11.25).
# Within a pool pair: rent source x price source separately (sources never pooled); one unit of measure (per m2 where both
#   sides have it, 11.7); monthly or duplicated rows of an area x segment x period are collapsed to the period (mean of logs,
#   summed counts, 11.26); rent and price rows matched on area_level, area, period and segment (x_pair_segment where set,
#   11.4/11.13); the FE carry rent block x price block (11.10, 11.20).
# Estimands: E2 (finest level with both sides) and E3 (every level), forward and reverse, within each coarser cell level x
#   period x segment and with period x segment effects only; OLS; noise corrections as separate rows: split halves,
#   one side's halves with the other side's certified lag, other-period lag (x_lag_quarters, 11.11), time halves (11.2).
#   E4 levels vs changes (first and last two years). Index-only datasets (unit_of_measure 'index' on a side) get E4 only.
# Weights: harmonic mean of n_underlying where both sides know it, else 1. Clusters: the parent, or the next coarser level
#   for period-only rows. Every row carries price_class (11.21) and rent_class.
from __future__ import annotations
import numpy as np, pandas as pd
import common as cm

FLAG_COLS = ['flag_regulated', 'flag_social', 'flag_benefit_selected', 'flag_rent_cap', 'flag_mixed_segment', 'flag_exclude_summary']
ROLE_RUNS = ['mixed_segment', 'dominant_type_pair', 'mixed_stock', 'valuation', 'flagged_social', 'per_dwelling_alt', 'quarterly_alt']
MIN_CELLS = 20
SMALL_N = 10
PRICE_CLASS = {'transaction': 'transaction', 'asking': 'asking', 'appraisal': 'valuation', 'surveyor_valuation': 'valuation',
               'assessed': 'assessed', 'self_report': 'self-report'}


def default_lag(period_kind: str, period: str) -> int:
    return 4 if 'Q' in str(period) else 1


def shift_period(p: str, lag: int) -> str:
    p = str(p)
    if 'Q' in p:
        t = int(p[:4]) * 4 + int(p[-1]) - 1 - lag
        return f'{t // 4}Q{t % 4 + 1}'
    return str(int(p[:4]) - lag)


class AreaRunner:
    def __init__(self, eng):
        self.e = eng; self.cfg = eng.cfg; self.B = eng.B

    # ------------------------------------------------------------------------------------------------------------
    def load(self):
        e, cfg = self.e, self.cfg
        cols = [r[0] for r in e.con.sql(f"describe select * from '{e.rec.as_posix()}'").fetchall()]
        self.cols = cols
        rc = "', '".join(cfg['rent_concepts_main']); pc = "', '".join(cfg['price_concepts_main'])
        roles = "', '".join(['main'] + ROLE_RUNS)
        rolecond = f" and (x_row_role is null or x_row_role in ('{roles}') or coalesce(flag_mixed_segment, false))" if 'x_row_role' in cols else ''
        # main concepts, plus valuation-role price rows whatever their concept (11.21)
        D = e.con.sql(f"""select * from '{e.rec.as_posix()}' where ((side = 'rent' and concept in ('{rc}')) or (side = 'price' and concept in ('{pc}'))
                          {"or (x_row_role in ('valuation', 'mixed_stock'))" if 'x_row_role' in cols else ''}) {rolecond}""").df()
        D = D[D.value_log.notna() & np.isfinite(pd.to_numeric(D.value_log, errors='coerce'))].copy()
        if 'period_block' not in D: D['period_block'] = 'all'
        D['period_block'] = D.period_block.fillna('all').astype(str)
        for k in ['half_A', 'half_B', 'tlag_A', 'tlag_B', 'n_underlying', 'x_lag_quarters', 'value_log']:
            if k not in D: D[k] = np.nan
            D[k] = pd.to_numeric(D[k], errors='coerce')
        D['period'] = D.period.astype(str)
        # matching key (11.4, 11.13): the rent row names the price segment it pairs with in x_pair_segment; price rows match on
        # their own segment. Main rows carry x_pair_segment == segment, so this is the plain segment match for them.
        if 'x_pair_segment' in D:
            D['seg'] = np.where(D.side == 'rent', D.x_pair_segment.fillna(D.segment).astype(str), D.segment.astype(str))
        else:
            D['seg'] = D.segment.astype(str)
        flag = np.zeros(len(D), bool)
        for f in FLAG_COLS:
            if f in D: flag |= D[f].fillna(False).astype(bool).values
        role = D.x_row_role.fillna('main').astype(str) if 'x_row_role' in D else pd.Series('main', index=D.index)
        role = role.where(~(D.flag_mixed_segment.fillna(False).astype(bool) if 'flag_mixed_segment' in D else False), 'mixed_segment')
        ismain = D.x_main.fillna(False).astype(bool) if 'x_main' in D else pd.Series(True, index=D.index)
        # x_main written by the adapter is authoritative (e.g. Finland's benefit-selected rents stay main, 11.5); without the
        # column, main = unflagged rows of the main concepts
        main_ok = (ismain & (role == 'main')) if 'x_main' in D else (~flag & (role == 'main'))
        D['pool'] = np.where(main_ok, 'main', np.where(role.isin(ROLE_RUNS), role, 'unused'))
        small = (D.n_underlying < SMALL_N).fillna(False)
        if 'x_flag_small_cell' in D: small |= D.x_flag_small_cell.fillna(False).astype(bool)
        D['small'] = small.values
        self.has_lag_col = 'x_lag_quarters' in cols
        self.D = D[D.pool != 'unused'].reset_index(drop=True)
        e.log('area rows by side x pool', self.D.groupby(['side', 'pool']).size().to_dict(), 'small cells', int(self.D.small.sum()))

    @staticmethod
    def collapse(S, key):
        """11.26: rows sharing area x segment x period (monthly series, sub-periods) collapse to one: mean of logs and halves,
        summed counts."""
        if not S.duplicated(key).any():
            return S
        agg = {k: 'mean' for k in ['value_log', 'half_A', 'half_B', 'tlag_A', 'tlag_B', 'x_lag_quarters']}
        agg['n_underlying'] = lambda s: s.sum(min_count=1)
        other = [c for c in S.columns if c not in agg and c not in key]
        for c in other: agg[c] = 'first'
        return S.groupby(key, dropna=False).agg(agg).reset_index()

    def matched(self, R, P):
        key = ['area_level', 'object_id', 'seg', 'period']
        geo = [c for c in self.cfg['admin_levels'] if c in R]
        cr = ['value_log', 'half_A', 'half_B', 'tlag_A', 'tlag_B', 'n_underlying', 'x_lag_quarters', 'period_kind', 'period_block']
        R = self.collapse(R[key + cr + geo], key); P = self.collapse(P[key + cr], key)
        M = R.merge(P, on=key, suffixes=('_r', '_p'))
        M['period_block'] = M.period_block_r.astype(str) + '|' + M.period_block_p.astype(str)
        for side, S in [('r', R), ('p', P)]:
            lags = []
            for l, p in zip(M[f'x_lag_quarters_{side}'], M.period):
                if pd.notna(l): lags.append(int(l) if 'Q' in p else max(1, int(l) // 4))
                elif self.has_lag_col: lags.append(None)
                else: lags.append(default_lag('', p))
            M[f'period_lag_{side}'] = [shift_period(p, l) if l else None for p, l in zip(M.period, lags)]
            s_ = S[key + ['value_log', 'period_block']].rename(columns={'period': f'period_lag_{side}', 'value_log': f'lag_{side}', 'period_block': f'period_block_{side}'})
            M = M.merge(s_, on=['area_level', 'object_id', 'seg', f'period_lag_{side}', f'period_block_{side}'], how='left')
        n_r, n_p = M.n_underlying_r, M.n_underlying_p
        ok = n_r.notna() & n_p.notna() & (n_r > 0) & (n_p > 0)
        M['w'] = np.where(ok, 1 / (1 / n_r.where(ok, 1) + 1 / n_p.where(ok, 1)), 1.0)
        M['w_known'] = ok
        return M

    def estimate(self, S, fe, clu, cols, seed):
        """cols = (y, x, zx, zy): forward y on x instrumented by zx; reverse x on y instrumented by zy (None = not run)."""
        y, x, zx, zy = cols
        gi, gu = pd.factorize(S[fe].astype(str)); ng = len(gu)
        ci, cu = pd.factorize(S[clu].astype(str)); nc = len(cu)
        V = {k: S[k].values.astype(float) for k in [y, x, zx, zy] if k}
        w0 = S.w.values

        def est(w):
            ww = w0 * w
            d = {k: cm.demean(v, gi, ng, ww) for k, v in V.items()}
            o = dict(of=(ww * d[y] * d[x]).sum() / (ww * d[x] ** 2).sum(), orr=(ww * d[y] * d[x]).sum() / (ww * d[y] ** 2).sum())
            if zx: o['bf'] = (ww * d[y] * d[zx]).sum() / (ww * d[x] * d[zx]).sum()
            if zy: o['br'] = (ww * d[x] * d[zy]).sum() / (ww * d[y] * d[zy]).sum()
            return o
        o = est(np.ones(len(S)))
        d = {k: cm.demean(v, gi, ng, w0) for k, v in V.items()}

        def F(endo, inst):
            b = (w0 * inst * endo).sum() / (w0 * inst ** 2).sum(); u = endo - b * inst
            s = np.bincount(ci, w0 * inst * u, nc); v = (s ** 2).sum() / (w0 * inst ** 2).sum() ** 2 * nc / max(nc - 1, 1)
            return b ** 2 / v
        if zx: o['F_p'] = F(d[x], d[zx])
        if zy: o['F_r'] = F(d[y], d[zy])
        Dr = pd.DataFrame([est(w) for w in cm.bayes_weights(ci, nc, self.B, cm.stable_seed(seed))])
        q = lambda s: tuple(np.nanquantile(s, [.025, .975]))
        for k in Dr.columns: o[k + '_lo'], o[k + '_hi'] = q(Dr[k])
        if zx and zy: o['prod_lo'], o['prod_hi'] = q(Dr.bf * Dr.br)
        o['oprod_lo'], o['oprod_hi'] = q(Dr['of'] * Dr.orr)
        o.update(N=len(S), n_clusters=nc, cluster=clu)
        return o

    def add(self, o, *, estimand, kind, unit, comp, src, uom, instr, sample, pclass, rclass, horizon='', note='', period=''):
        e = self.e
        r = dict(slug=e.slug, country=e.country, dataset=e.dsname, data_type='area aggregate (published or built by the adapter)', period=period,
                 unit=f'{unit} x period x segment levels; rent {src[0]} / price {src[1]}; {uom}', level=f'area: {unit}', comparison=comp,
                 rent_concept=src[2], price_concept=src[3], controls='segment x period',
                 noise_correction=instr if kind == 'iv' else 'none', trim='none (published aggregates)',
                 estimator=('IV both ways: ' + instr) if kind == 'iv' else 'OLS both ways on the matched levels',
                 script='std/engine.py (engine_area.py)', reliability=np.nan, reliability_note='not scored by engine v1', estimand=estimand, band='',
                 admin_level=unit, sample=sample, horizon=horizon, bootstrap_draws=self.B, engine_version=e.version,
                 adapter_version=e.adapter_version, records_sha256=e.records_sha, check_status='not checked', type='',
                 instrument=instr if kind == 'iv' else 'none', price_class=pclass, rent_class=rclass)
        r['row_key'] = '|'.join(str(v) for v in [estimand, kind, unit, comp, src, uom, instr, horizon, sample])
        if o is None:
            r['notes'] = 'not estimable (too few matched cells or clusters); ' + note; e.rows.append(r); return
        if kind == 'iv':
            if 'bf' in o: r.update(beta_f=o['bf'], beta_f_lo=o['bf_lo'], beta_f_hi=o['bf_hi'], first_stage_F_price=o.get('F_p'))
            if 'br' in o: r.update(beta_r=o['br'], beta_r_lo=o['br_lo'], beta_r_hi=o['br_hi'], first_stage_F_rent=o.get('F_r'))
            if 'bf' in o and 'br' in o: r.update(product=o['bf'] * o['br'], product_lo=o['prod_lo'], product_hi=o['prod_hi'])
            Fs = [o[k] for k in ['F_p', 'F_r'] if k in o]; r['first_stage_F'] = min(Fs) if Fs else np.nan
        else:
            r.update(beta_f=o['of'], beta_f_lo=o['of_lo'], beta_f_hi=o['of_hi'], beta_r=o['orr'], beta_r_lo=o['orr_lo'], beta_r_hi=o['orr_hi'],
                     product=o['of'] * o['orr'], product_lo=o['oprod_lo'], product_hi=o['oprod_hi'])
        r.update(N=o['N'], n_clusters=o['n_clusters'], cluster=o['cluster'], notes=note)
        e.rows.append(r)

    # ------------------------------------------------------------------------------------------------------------
    def run(self):
        e = self.e
        self.load()
        D = self.D
        rpools = sorted(D[D.side == 'rent'].pool.unique()); ppools = sorted(D[D.side == 'price'].pool.unique())
        combos = [(rp, pp, False) for rp in rpools for pp in ppools if rp == 'main' and pp == 'main']
        combos += [(rp, pp, False) for rp in rpools for pp in ppools if not (rp == 'main' and pp == 'main')]
        if D.small.any() and 'main' in rpools and 'main' in ppools: combos.append(('main', 'main', True))
        for rp, pp, incl_small in combos:
            R0 = D[(D.side == 'rent') & (D.pool == rp)]; P0 = D[(D.side == 'price') & (D.pool == pp)]
            if not incl_small:
                if rp == 'main': R0 = R0[~R0.small]
                if pp == 'main': P0 = P0[~P0.small]
            if rp == 'main' and pp == 'main':
                sample = 'main concepts' + ('; cells under 10 records included (robustness, 11.25)' if incl_small else '')
            else:
                sample = f'flagged: rent {rp} x price {pp} (never main)'
            self.run_pair(R0, P0, sample, finest_only=incl_small)

    def run_pair(self, R0, P0, sample, finest_only=False):
        e, cfg = self.e, self.cfg
        lv = list(cfg['cell_levels'])
        for rs in sorted(R0.source.dropna().unique()):
            for ps in sorted(P0.source.dropna().unique()):
                R1 = R0[R0.source == rs]; P1 = P0[P0.source == ps]
                both = set(R1.unit_of_measure.dropna()) & set(P1.unit_of_measure.dropna())
                if not both: continue
                uom = 'per_m2' if 'per_m2' in both else ('per_dwelling' if 'per_dwelling' in both else sorted(both)[0])
                M = self.matched(R1[R1.unit_of_measure == uom], P1[P1.unit_of_measure == uom])
                if not len(M): continue
                rcon = '/'.join(sorted(R1.concept.dropna().astype(str).unique())); pcon = '/'.join(sorted(P1.concept.dropna().astype(str).unique()))
                pclass = '/'.join(sorted({PRICE_CLASS.get(c, c) for c in P1.concept.dropna().astype(str)}))
                if 'mixed_stock' in sample or 'mixed_segment' in sample: pclass = pclass + ' (mixed stock or segment)'
                rclass = rcon
                src = (rs, ps, rcon, pcon)
                e.log('area matched', sample[:40], rs, ps, uom, len(M), M.area_level.value_counts().to_dict())
                index_only = uom == 'index'
                levels_present = [u for u in lv if u.replace('geo_', '', 1) in set(M.area_level)]
                finest = levels_present[0] if levels_present else None
                for i, u in enumerate(lv):
                    if index_only: break
                    if finest_only and u != finest: continue
                    lvl = u.replace('geo_', '', 1)
                    A = M[M.area_level == lvl].copy()
                    if len(A) < MIN_CELLS: continue
                    A[u] = A.object_id.astype(str)
                    ups = [p for p in lv[i + 1:] if p in A and A[p].notna().any()]
                    per = f'{A.period.min()}-{A.period.max()}'
                    comps = [(f'{lvl} within {p.replace("geo_", "", 1)} x period x segment', p, p) for p in ups] + \
                            [(f'{lvl}, period x segment effects only', None, ups[0] if ups else u)]
                    if finest_only: comps = comps[:1]
                    hr, hp = A.half_A_r.notna().any(), A.half_A_p.notna().any()
                    lr_, lp_ = A.lag_r.notna().any(), A.lag_p.notna().any()
                    insts = []
                    if hr and hp: insts.append(('split halves (A on A instrumented by B)', ('half_A_r', 'half_A_p', 'half_B_p', 'half_B_r')))
                    if hp and not hr:
                        insts.append(('price split halves; rent ' + ('other-period lag' if lr_ else 'not instrumented (reverse not identified)'),
                                      ('value_log_r', 'half_A_p', 'half_B_p', 'lag_r' if lr_ else None)))
                    if hr and not hp:
                        insts.append(('rent split halves; price ' + ('other-period lag' if lp_ else 'not instrumented (forward not identified)'),
                                      ('half_A_r', 'value_log_p', 'lag_p' if lp_ else None, 'half_B_r')))
                    if lr_ or lp_:
                        insts.append(('other-period value of the same area (non-overlapping lag)' + ('' if (lr_ and lp_) else ('; price side only' if lp_ else '; rent side only')),
                                      ('value_log_r', 'value_log_p', 'lag_p' if lp_ else None, 'lag_r' if lr_ else None)))
                    if A.tlag_A_r.notna().any() and A.tlag_A_p.notna().any():
                        insts.append(('time halves (other-period values, 11.2)', ('tlag_A_r', 'tlag_A_p', 'tlag_B_p', 'tlag_B_r')))
                    for comp, big, clu in comps:
                        # fix pass 2026-11-15: a cluster level with a single unit (Hong Kong territory, US national) cannot
                        # carry inference; cluster on the unit itself, as for the finest rows
                        if A[clu].nunique() < 2: clu = u
                        A['fe'] = (A[big].astype(str) + '|' if big else '') + A.period + '|' + A.seg + '|' + A.period_block
                        for ilab, cols in [('none', ('value_log_r', 'value_log_p', None, None))] + insts:
                            need = [c for c in cols if c] + [clu]
                            S = A.dropna(subset=need)
                            S = S[S.groupby('fe').fe.transform('size') >= 2].reset_index(drop=True)
                            o = None
                            if len(S) >= MIN_CELLS and S[clu].nunique() >= 2:
                                try:
                                    o = self.estimate(S, 'fe', clu, cols, f'A|{sample}|{rs}|{ps}|{u}|{comp}|{ilab}')
                                except (ZeroDivisionError, FloatingPointError, ValueError) as ex:
                                    e.log('area fit failed', u, comp, ilab, str(ex)[:80])
                            wnote = 'weights harmonic n_underlying' if len(S) and S.w_known.all() else 'weights 1 where n_underlying unknown'
                            note = f'{wnote}; segments matched across sides; sources not pooled' + ('; few clusters, intervals coarse' if o and o['n_clusters'] < 30 else '')
                            for est in (['E2', 'E3'] if u == finest else ['E3']):
                                self.add(o, estimand=est, kind='ols' if ilab == 'none' else 'iv', unit=lvl, comp=comp, src=src, uom=uom,
                                         instr=ilab, note=note, period=per, sample=sample, pclass=pclass, rclass=rclass)
                            if o is not None:
                                e.log('area', sample[:12], u, comp[:40], ilab[:25], 'N', o['N'], 'bf', round(o.get('bf', o['of']), 3), 'br', round(o.get('br', o['orr']), 3))
                if e.menu('E4') and not finest_only:
                    self.e4(M, lv, src, uom, sample, pclass, rclass)

    def e4(self, M, lv, src, uom, sample, pclass, rclass):
        e = self.e
        M = M.copy(); M['yr'] = M.period.str[:4].astype(int)
        for i, u in enumerate(lv):
            lvl = u.replace('geo_', '', 1)
            A = M[M.area_level == lvl].copy()
            if len(A) < MIN_CELLS: continue
            A[u] = A.object_id.astype(str)
            yrs = sorted(A.yr.unique())
            if len(yrs) < 4: continue
            early, late = yrs[:2], yrs[-2:]
            hz = f'{early[0]}-{early[1]} to {late[0]}-{late[1]}'
            vals = ['value_log_r', 'value_log_p', 'half_A_r', 'half_B_r', 'half_A_p', 'half_B_p']
            for v in vals: A[v] = A[v] - A.groupby(['seg', 'period', 'period_block'])[v].transform('mean')
            g = {nm: A[A.yr.isin(yy)].groupby([u, 'seg'])[vals + ['w']].mean() for nm, yy in [('e', early), ('l', late)]}
            W = g['e'].join(g['l'], lsuffix='_e', rsuffix='_l', how='inner').reset_index()
            for v in vals: W[f'd_{v}'] = W[f'{v}_l'] - W[f'{v}_e']
            W['w'] = W[['w_e', 'w_l']].mean(axis=1)
            par = {p: A.drop_duplicates(u).set_index(u)[p] for p in lv[i + 1:] if p in A and A[p].notna().any()}
            for p, m in par.items(): W[p] = W[u].map(m)
            ups = list(par)
            halves = W.half_A_r_e.notna().any() and W.half_A_p_e.notna().any()
            comps = ([(f'{lvl} within {ups[0].replace("geo_", "", 1)} x segment', ups[0], ups[0])] if ups else []) + [(f'{lvl}, segment effects only', None, ups[0] if ups else u)]
            for comp, big, clu in comps:
                if W[clu].nunique() < 2: clu = u   # fix pass 2026-11-15: single-unit cluster level -> unit
                W['fe'] = (W[big].astype(str) + '|' if big else '') + W.seg.astype(str)
                specs = ([('levels (first window)', ('half_A_r_e', 'half_A_p_e', 'half_B_p_e', 'half_B_r_e'), 'split halves'),
                          ('changes', ('d_half_A_r', 'd_half_A_p', 'd_half_B_p', 'd_half_B_r'), 'split halves')] if halves else
                         [('levels (first window)', ('value_log_r_e', 'value_log_p_e', None, None), 'none'),
                          ('changes', ('d_value_log_r', 'd_value_log_p', None, None), 'none')])
                if uom == 'index': specs = [x for x in specs if x[0] == 'changes']   # 11.24: index-only series give changes only
                for samp, cols, ilab in specs:
                    S = W.dropna(subset=[c for c in cols if c] + [clu]); S = S[S.groupby('fe').fe.transform('size') >= 2].reset_index(drop=True)
                    o = None
                    if len(S) >= MIN_CELLS and S[clu].nunique() >= 2:
                        try:
                            o = self.estimate(S, 'fe', clu, cols, f'E4|{sample}|{src}|{u}|{comp}|{samp}')
                        except (ZeroDivisionError, FloatingPointError, ValueError):
                            o = None
                    self.add(o, estimand='E4', kind='iv' if ilab != 'none' else 'ols', unit=lvl, comp=comp, src=src, uom=uom, instr=ilab, horizon=hz,
                             sample=f'{sample}; {samp}', note='same areas in both windows; values net of segment x period means', period=hz, pclass=pclass, rclass=rclass)
                    if o is not None: e.log('E4 area', u, comp[:30], samp, 'N', o['N'], 'prod', round(o.get('bf', o['of']) * o.get('br', o['orr']), 3))
