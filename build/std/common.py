# Shared helpers for the rent-price engine (std/SPEC.md, v1, 14 November 2026).
#
# Contents
#   SCHEMA, CONCEPTS, validate_records(df, config)   record schema of SPEC section 2 and its validator
#   load_config(slug)                                std/configs/<slug>.json (SPEC section 9 keys)
#   pct_trim_mask, ratio_trim_mask                    trims of SPEC section 3.7
#   cpi_deflate                                       national CPI (2020 = 100) from std/cpi/<ISO3>.csv if present
#   bayes_weights                                     Bayesian bootstrap: exponential(1) weights per cluster, 500 draws
#   control_matrix, demean, fwl_residuals, iv_ratio,  FWL 2SLS with one set of fixed effects (numpy; pyfixest optional);
#   cluster_se_iv, first_stage_F                      every estimation helper takes optional observation weights w
#                                                     (survey-weighted rows, SPEC 12.12); w None = unweighted, unchanged
#   attach_bands                                      band codes from std/geo/<slug>_units.parquet if present
#   file_sha256, period_from_date
#
# Adapters import validate_records() before writing records. The engine imports everything else. Nothing here is
# country-specific.
from __future__ import annotations
import hashlib, json, os, re, zlib
from pathlib import Path
import numpy as np
import pandas as pd

STD = Path(__file__).resolve().parent
RECORDS_DIR = Path(os.environ.get('HPM_STD', os.environ.get('WRCB_STD', 'D:/Housing Analysis/STD_20261114/records')))
COMMON_VERSION = '1.0'

# ----------------------------------------------------------------------------------------------------------------
# 1. Record schema (SPEC section 2)
# ----------------------------------------------------------------------------------------------------------------
SCHEMA = {  # field: kind ('str', 'date', 'num', 'bool')
    'dataset': 'str', 'obs_id': 'str', 'object_id': 'str', 'object_level': 'str', 'side': 'str', 'concept': 'str',
    'date': 'date', 'period': 'str', 'value_nominal': 'num', 'deposit_nominal': 'num', 'value_real': 'num',
    'currency': 'str', 'type': 'str', 'floor_area_m2': 'num', 'bedrooms': 'num', 'rooms': 'num', 'built_year': 'num',
    'floor_level': 'num', 'new_build': 'bool', 'flag_regulated': 'bool', 'flag_social': 'bool',
    'flag_nonstandard_let': 'bool', 'flag_renewal': 'bool', 'band_B1': 'str', 'band_B2': 'str', 'band_B3': 'str',
    'band_B4': 'str', 'band_B5': 'str', 'cluster': 'str', 'weight': 'num', 'wave': 'str'}
REQUIRED_NONNULL = ['dataset', 'obs_id', 'side', 'concept', 'period', 'value_nominal', 'currency', 'weight']
STANDARD_TRAITS = ['floor_area_m2', 'bedrooms', 'rooms', 'built_year', 'floor_level', 'new_build']
FLAGS = ['flag_regulated', 'flag_social', 'flag_nonstandard_let', 'flag_renewal']
EXTRA_FLAGS = ['flag_multi_property', 'x_multi_property']   # SPEC 10.22: excluded from main rows
OBJECT_LEVELS = {'unit', 'block', 'cell', 'survey_dwelling'}
CONCEPTS = {'rent': {'asking', 'contract_new', 'contract_stock', 'contract_mixed', 'tenant_reported', 'owner_hypothetical',
                     'landlord_reported', 'assessed_income', 'landlord_net_income'},   # landlord_net_income: SPEC 12.10
            'price': {'transaction', 'asking', 'surveyor_valuation', 'appraisal', 'assessed', 'self_report'}}
TYPES = {'house', 'flat', 'other'}
PERIOD_RE = re.compile(r'^\d{4}(Q[1-4])?$')
CONFIG_KEYS = ['slug', 'tier', 'record_type', 'object_level', 'cell_levels', 'cluster', 'admin_levels', 'type_values',
               'controls', 'instruments', 'pair_window_days', 'rent_concepts_main', 'price_concepts_main',
               'estimand_menu', 'notes']
OPTIONAL_CONFIG_KEYS = ['pair_rule',        # SPEC 10.23: 'within_round' pairs within the survey round (wave)
                        'weight_variable']  # SPEC 12.12: source of the record `weight` (survey or design weight); its
                                            # presence asks the engine for survey-weighted variant rows
AREA_FIELDS = ['dataset', 'period', 'side', 'value_log_mean', 'n_underlying', 'quality_adjustment']


def period_from_date(d: pd.Series, quarterly: bool = True) -> pd.Series:
    d = pd.to_datetime(d)
    if quarterly:
        return d.dt.year.astype('Int64').astype(str) + 'Q' + d.dt.quarter.astype('Int64').astype(str)
    return d.dt.year.astype('Int64').astype(str)


def load_config(slug: str) -> dict:
    cfg = json.loads((STD / 'configs' / f'{slug}.json').read_text(encoding='utf-8'))
    missing = [k for k in CONFIG_KEYS if k not in cfg]
    extra = [k for k in cfg if k not in CONFIG_KEYS + OPTIONAL_CONFIG_KEYS]
    if missing or extra:
        raise ValueError(f'config {slug}: missing keys {missing}, keys outside SPEC section 9 {extra}')
    return cfg


def validate_records(df: pd.DataFrame, config: dict, raise_on_error: bool = True) -> dict:
    """Check a common-records frame against SPEC section 2 and the dataset config (section 9).
    Returns {'errors': [...], 'warnings': [...], 'n': rows}. Raises ValueError on errors unless raise_on_error=False."""
    err, warn = [], []
    n = len(df)
    if config.get('record_type', 'micro') == 'area':
        for f in AREA_FIELDS:
            if f not in df.columns: err.append(f'area record field missing: {f}')
    else:
        for f in SCHEMA:
            if f not in df.columns: err.append(f'field missing: {f}')
        for f in REQUIRED_NONNULL:
            if f in df.columns and df[f].isna().any(): err.append(f'{f} has {int(df[f].isna().sum())} nulls')
        if 'obs_id' in df.columns and df.obs_id.duplicated().any():
            err.append(f'obs_id not unique ({int(df.obs_id.duplicated().sum())} duplicates)')
        if 'object_id' in df.columns and df.object_id.isna().any():
            warn.append(f'object_id null in {int(df.object_id.isna().sum())} rows (cannot enter same-object pairs)')
        if 'object_level' in df.columns:
            bad = set(df.object_level.dropna().unique()) - OBJECT_LEVELS
            if bad: err.append(f'object_level values outside {sorted(OBJECT_LEVELS)}: {sorted(bad)}')
        if 'side' in df.columns:
            bad = set(df.side.dropna().unique()) - {'rent', 'price'}
            if bad: err.append(f'side values {sorted(bad)}')
            if 'concept' in df.columns:
                for s, ok in CONCEPTS.items():
                    b = set(df.loc[df.side == s, 'concept'].dropna().unique()) - ok
                    if b: err.append(f'{s} concept values outside SPEC: {sorted(b)}')
        if 'period' in df.columns:
            p = df.period.dropna().astype(str)
            bad = ~p.str.match(PERIOD_RE)
            if bad.any(): err.append(f'period not YYYY or YYYYQn in {int(bad.sum())} rows, e.g. {p[bad].iloc[0]}')
        if 'value_nominal' in df.columns:
            v = pd.to_numeric(df.value_nominal, errors='coerce')
            if (~np.isfinite(v) | (v <= 0)).any(): err.append(f'value_nominal not finite positive in {int((~np.isfinite(v) | (v <= 0)).sum())} rows')
        if 'type' in df.columns:
            bad = set(df.type.dropna().unique()) - TYPES
            if bad: err.append(f'type values outside {sorted(TYPES)}: {sorted(bad)}')
            tv = set(config.get('type_values', []))
            if tv and set(df.type.dropna().unique()) - tv: warn.append(f'type values not listed in config type_values: {sorted(set(df.type.dropna().unique()) - tv)}')
        if 'weight' in df.columns and (pd.to_numeric(df.weight, errors='coerce') <= 0).any():
            err.append('weight <= 0 in some rows')
        if 'dataset' in df.columns and config.get('slug') and (df.dataset != config['slug']).any():
            err.append('dataset field differs from config slug')
        for f in FLAGS + ['new_build']:
            if f in df.columns and df[f].notna().any():
                vals = set(pd.Series(df[f].dropna().unique()).astype(str))
                if vals - {'True', 'False', '1', '0', '1.0', '0.0'}: err.append(f'{f} not boolean: {sorted(vals)[:5]}')
        if 'side' in df.columns and 'value_nominal' in df.columns:
            for s in ['rent', 'price']:
                v = pd.to_numeric(df.loc[df.side == s, 'value_nominal'], errors='coerce')
                if len(v): warn.append(f'{s}: n {len(v):,}, median value_nominal {np.nanmedian(v):,.0f}')
    for k in ['cell_levels', 'admin_levels']:
        for f in config.get(k, []):
            if f not in df.columns: err.append(f'config {k} field {f} missing from records')
            elif not str(f).startswith('geo_'): err.append(f'config {k} field {f} must be a geo_ field')
    cl = config.get('cluster')
    if cl and cl not in df.columns: err.append(f'config cluster field {cl} missing')
    for cn, fields in (config.get('controls') or {}).items():
        for f in fields:
            if f not in df.columns: err.append(f'control {cn} field {f} missing from records')
    out = {'errors': err, 'warnings': warn, 'n': n}
    if err and raise_on_error:
        raise ValueError('validate_records failed:\n  ' + '\n  '.join(err))
    return out


# ----------------------------------------------------------------------------------------------------------------
# 2. Trims (SPEC 3.7)
# ----------------------------------------------------------------------------------------------------------------
def pct_trim_mask(df: pd.DataFrame, cols, by, lo: float = 0.01, hi: float = 0.99) -> np.ndarray:
    """True where every column in cols lies within its [lo, hi] quantiles inside groups `by` (NaN values kept)."""
    keep = np.ones(len(df), bool)
    for v in cols:
        g = df.groupby(by, dropna=False)[v]
        ql, qh = g.transform(lambda s: s.quantile(lo)), g.transform(lambda s: s.quantile(hi))
        keep &= (df[v].between(ql, qh) | df[v].isna()).values
    return keep


def ratio_trim_mask(lr: pd.Series, lp: pd.Series, lo: float = 0.01, hi: float = 0.99) -> np.ndarray:
    y = lr - lp
    a, b = y.quantile([lo, hi])
    return y.between(a, b).values


# ----------------------------------------------------------------------------------------------------------------
# 3. CPI deflation (SPEC 3.1, 10.6). std/cpi/<ISO3>.csv with columns year, quarter, index (2020 = 100); rows with an
#    empty quarter are annual averages. Quarterly values are used where present, else the annual value.
# ----------------------------------------------------------------------------------------------------------------
def cpi_table(iso3: str):
    f = STD / 'cpi' / f'{iso3}.csv'
    if not f.exists():
        return None, None
    c = pd.read_csv(f)
    ann = c[c.quarter.isna()].set_index('year')['index'].astype(float)
    q = c[c.quarter.notna()].copy()
    q['period'] = q.year.astype(int).astype(str) + 'Q' + q.quarter.astype(int).astype(str)
    qq = q.set_index('period')['index'].astype(float)
    # annual from quarters where no annual row
    qa = q.groupby('year')['index'].mean()
    ann = pd.concat([ann, qa[~qa.index.isin(ann.index)]]).sort_index()
    return qq, ann


def cpi_deflate(values: pd.Series, periods: pd.Series, iso3: str):
    """Real values in 2020 prices. periods are 'YYYYQn' or 'YYYY' (ints accepted). Returns (series, note); NaN where
    no CPI value (or no CPI file)."""
    qq, ann = cpi_table(iso3)
    if qq is None:
        return pd.Series(np.nan, index=values.index), f'no CPI file std/cpi/{iso3}.csv; value_real left null'
    p = periods.astype(str)
    idx = p.map(qq)
    idx = idx.fillna(p.str[:4].astype(int).map(ann))
    return values / idx * 100, f'deflated by std/cpi/{iso3}.csv (quarterly where available, else annual; 2020 = 100)'


# ----------------------------------------------------------------------------------------------------------------
# 4. Bayesian bootstrap (SPEC 3.8; wiki Decisions/Bayesian_Bootstrap)
# ----------------------------------------------------------------------------------------------------------------
NDRAWS = 500


def stable_seed(label: str, base: int = 20261114) -> int:
    return (zlib.crc32(label.encode()) + base) % (2 ** 32)


def bayes_weights(cluster_codes: np.ndarray, n_clusters: int, B: int = NDRAWS, seed: int = 20261114):
    """Yield B observation-weight vectors: one exponential(1) draw per cluster, given to every observation in it."""
    rng = np.random.default_rng(seed)
    for _ in range(B):
        yield rng.exponential(1.0, n_clusters)[cluster_codes]


# ----------------------------------------------------------------------------------------------------------------
# 5. Controls and FWL 2SLS with one set of fixed effects
# ----------------------------------------------------------------------------------------------------------------
# Treatment of a control field (generic rules, documented in std/README.md):
#   floor_area_m2                      log, rows with a missing or non-positive value dropped
#   string / object / bool             categorical, missing is its own category 'na'
#   numeric with integer values and at most 40 distinct values (bedrooms, rooms, counts)
#                                      categorical, rows with a missing value dropped
#   other numeric                      linear, missing filled with the sample median
CAT_MAX_LEVELS = 40


def control_kinds(df: pd.DataFrame, fields) -> dict:
    kinds = {}
    for f in fields:
        s = df[f]
        if f == 'floor_area_m2' or f.endswith('floor_area_m2'):
            kinds[f] = 'log_drop'
        elif s.dtype == object or str(s.dtype) in ('string', 'category', 'bool', 'boolean'):
            kinds[f] = 'cat_na'
        else:
            v = pd.to_numeric(s, errors='coerce').dropna()
            if len(v) and np.allclose(v, np.round(v)) and v.nunique() <= CAT_MAX_LEVELS:
                kinds[f] = 'cat_drop'
            else:
                kinds[f] = 'lin_median'
    return kinds


def control_sample_mask(df: pd.DataFrame, fields) -> np.ndarray:
    """Rows usable with these controls (drop rules above)."""
    keep = np.ones(len(df), bool)
    for f, k in control_kinds(df, fields).items():
        if k == 'log_drop':
            keep &= (pd.to_numeric(df[f], errors='coerce') > 0).fillna(False).values
        elif k == 'cat_drop':
            keep &= df[f].notna().values
    return keep


def control_matrix(df: pd.DataFrame, fields, extra_cat=()) -> np.ndarray:
    """Design matrix (no intercept; fixed effects absorb it) for the given controls plus categorical extras
    (instrument-year effects). Assumes control_sample_mask was applied."""
    cols = []
    kinds = control_kinds(df, fields)
    for f in list(fields) + list(extra_cat):
        k = kinds.get(f, 'cat_na')
        s = df[f]
        if k == 'log_drop':
            cols.append(np.log(pd.to_numeric(s, errors='coerce').values.astype(float))[:, None])
        elif k == 'lin_median':
            v = pd.to_numeric(s, errors='coerce').astype(float)
            med = v.median()
            cols.append(v.fillna(med if np.isfinite(med) else 0.0).values[:, None])
        else:
            lab = s.astype(object).where(s.notna(), 'na').astype(str)
            codes, uniq = pd.factorize(lab, sort=True)
            if len(uniq) > 1:
                M = np.zeros((len(df), len(uniq) - 1))
                m = codes > 0
                M[np.nonzero(m)[0], codes[m] - 1] = 1.0
                cols.append(M)
    if not cols:
        return np.zeros((len(df), 0))
    return np.hstack(cols)


def drop_singletons(g: np.ndarray) -> np.ndarray:
    """Mask dropping observations alone in their fixed-effect cell (one pass suffices for a single FE)."""
    _, inv, cnt = np.unique(g, return_inverse=True, return_counts=True)
    return cnt[inv] > 1


def demean(V: np.ndarray, gi: np.ndarray, ng: int, w: np.ndarray | None = None) -> np.ndarray:
    """Within-cell (weighted) demeaning of the columns of V; gi are integer cell codes 0..ng-1."""
    V = np.asarray(V, float)
    one = V.ndim == 1
    if one: V = V[:, None]
    w = np.ones(len(gi)) if w is None else w
    sw = np.bincount(gi, w, ng)
    out = np.empty_like(V)
    for j in range(V.shape[1]):
        out[:, j] = V[:, j] - (np.bincount(gi, w * V[:, j], ng) / sw)[gi]
    return out[:, 0] if one else out


def fwl_residuals(vars_: dict, C: np.ndarray, gi: np.ndarray, ng: int, w: np.ndarray | None = None) -> dict:
    """Residualize each vector in vars_ on the controls C and the cell fixed effects (FWL): demean all by cell,
    then (weighted) least squares on the demeaned controls. Returns residual vectors."""
    Cd = demean(C, gi, ng, w) if C.shape[1] else C
    out = {}
    sw = np.ones(len(gi)) if w is None else w
    if Cd.shape[1]:
        A = Cd * np.sqrt(sw)[:, None]
        # drop columns that vanish within cells, then solve by least squares (handles collinearity)
        keep = np.abs(A).sum(0) > 1e-10
        A = A[:, keep]
        if A.shape[1] == 0:
            Cd = Cd[:, :0]
        else:
            from scipy.linalg import qr as _qr
            Q, R, _ = _qr(A, mode='economic', pivoting=True)   # rank-revealing: leading columns span col(A)
            dg = np.abs(np.diag(R))
            Q = Q[:, :int((dg > 1e-9 * max(1.0, dg.max())).sum())]
    for k, v in vars_.items():
        vd = demean(v, gi, ng, w)
        if Cd.shape[1]:
            vs = vd * np.sqrt(sw)
            vs = vs - Q @ (Q.T @ vs)
            out[k] = vs / np.sqrt(sw)
        else:
            out[k] = vd
    return out


def iv_ratio(y, x, z, w=None) -> float:
    """Just-identified IV on residualized vectors: sum(w y z) / sum(w x z)."""
    w = np.ones(len(y)) if w is None else w
    return float((w * y * z).sum() / (w * x * z).sum())


def ols_slope(y, x, w=None) -> float:
    w = np.ones(len(y)) if w is None else w
    return float((w * y * x).sum() / (w * x * x).sum())


def cluster_se_iv(y, x, z, ci: np.ndarray, nc: int, n_params: int = 1, beta: float | None = None, w=None) -> float:
    """CRV1 standard error of the just-identified IV slope on FWL residuals (small-sample factor G/(G-1)).
    With observation weights w (SPEC 12.12, survey-weighted rows): beta = sum(w y z) / sum(w x z), cluster scores
    sum_g w z e, V = sum_g s_g^2 / (sum w z x)^2 x G/(G-1). w None runs the unweighted formula unchanged."""
    if w is not None:
        b = iv_ratio(y, x, z, w) if beta is None else beta
        e = y - b * x
        s = np.bincount(ci, w * z * e, nc)
        v = (s ** 2).sum() / (w * z * x).sum() ** 2 * nc / max(nc - 1, 1)
        return float(np.sqrt(v))
    b = iv_ratio(y, x, z) if beta is None else beta
    e = y - b * x
    s = np.bincount(ci, z * e, nc)
    v = (s ** 2).sum() / (z * x).sum() ** 2 * nc / max(nc - 1, 1)
    return float(np.sqrt(v))


def first_stage_F(x, z, ci: np.ndarray, nc: int, w=None):
    """First-stage slope and cluster-robust F (squared t) of the instrument on residualized vectors. With weights w the
    slope is weighted least squares and the cluster scores carry w (SPEC 12.12); w None is the unweighted formula."""
    if w is not None:
        b = (w * z * x).sum() / (w * z * z).sum()
        e = x - b * z
        s = np.bincount(ci, w * z * e, nc)
        v = (s ** 2).sum() / (w * z * z).sum() ** 2 * nc / max(nc - 1, 1)
        return float(b), float(b ** 2 / v)
    b = (z * x).sum() / (z * z).sum()
    e = x - b * z
    s = np.bincount(ci, z * e, nc)
    v = (s ** 2).sum() / (z * z).sum() ** 2 * nc / max(nc - 1, 1)
    return float(b), float(b ** 2 / v)


def pyfixest_iv_check(df: pd.DataFrame, y: str, x: str, z: str, controls_formula: str, fe: str, cluster: str):
    """Optional cross-check with pyfixest (user site-packages). Returns (beta, se) or (nan, nan) if unavailable."""
    try:
        import pyfixest as pf
        m = pf.feols(f'{y} ~ {controls_formula or "1"} | {fe} | {x} ~ {z}', data=df, vcov={'CRV1': cluster}, fixef_rm='singleton')
        return float(m.coef()[x]), float(m.se()[x])
    except Exception:
        return np.nan, np.nan


# ----------------------------------------------------------------------------------------------------------------
# 6. Bands from std/geo (SPEC section 4)
# ----------------------------------------------------------------------------------------------------------------
BANDS = ['B1', 'B2', 'B3', 'B4', 'B5']


def geo_levels(slug: str):
    f = STD / 'geo' / f'{slug}_levels.csv'
    return pd.read_csv(f) if f.exists() else None


def field_aliases(slug: str) -> list:
    """Explicit record-field -> std/geo level map (std/geo/field_aliases.csv; fix pass 2026-11-15) for datasets whose
    field names or code formats differ from the std/geo level (AHS 'S4480' vs smsa '4480'). Returns a list of
    (field, level, transform) with transform(str) -> str applied to record codes before the units-table lookup."""
    f = STD / 'geo' / 'field_aliases.csv'
    if not f.exists(): return []
    A = pd.read_csv(f, dtype=str, keep_default_na=False)
    out = []
    for r in A[A.slug == slug].itertuples(index=False):
        if r.code_regex:
            rx, rp = re.compile(r.code_regex), r.code_repl
            out.append((r.field, r.level, (lambda v, rx=rx, rp=rp: rx.sub(rp, v))))
        else:
            out.append((r.field, r.level, (lambda v: v)))
    return out


def attach_bands(df: pd.DataFrame, slug: str, admin_levels) -> tuple[pd.DataFrame, dict]:
    """Fill band_B1..band_B5 from std/geo/<slug>_units.parquet when present (SPEC 10.5). For each band, codes are
    filled level by level from finest to coarsest: a record takes the band code of the finest admin level whose units
    table carries one for its unit, and a missing finer code never blanks a coarser one. Codes already set by the
    adapter are kept. Returns (df, info): per band, the admin levels used and the share of records filled."""
    info = {}
    fu = STD / 'geo' / f'{slug}_units.parquet'
    lv = geo_levels(slug)
    if not fu.exists() or lv is None:
        for b in BANDS: info[b] = 'std/geo files not present; bands null, engine falls back to admin levels'
        return df, info
    U = pd.read_parquet(fu)
    lv = lv.sort_values('level_order')
    # map each geo level to a record field: geo_<level> if present, else the admin field whose codes overlap most
    # with the level's unit codes (at least half of the field's distinct codes found); names differ across agents
    fieldmap = {}
    avail = [f for f in admin_levels if f in df.columns]
    xform = {}
    alias = {lvl: (fld, tf) for fld, lvl, tf in field_aliases(slug) if fld in avail}
    for lvl in lv.level:
        if f'geo_{lvl}' in avail:
            fieldmap[lvl] = f'geo_{lvl}'; continue
        if lvl in alias:   # explicit alias (std/geo/field_aliases.csv)
            fieldmap[lvl], xform[lvl] = alias[lvl]; continue
        codes = set(U.loc[U.level == lvl, 'unit_code'].astype(str))
        best, share = None, 0.5
        for f in avail:
            vals = pd.Series(df[f].dropna().astype(str).unique())
            if not len(vals): continue
            s = vals.isin(codes).mean()
            if s > share: best, share = f, s
        if best: fieldmap[lvl] = best
    info['field_map'] = fieldmap
    for b in BANDS:
        col = f'band_{b}'
        if col not in df.columns: df[col] = None
        if col not in U.columns:
            info[b] = 'no band column in units table'; continue
        before = int(df[col].notna().sum())
        used = []
        for lvl in lv.level:
            f = fieldmap.get(lvl)
            if f is None: continue
            m = U[(U.level == lvl) & U[col].notna()].drop_duplicates('unit_code').set_index('unit_code')[col]
            if not len(m): continue
            miss = df[col].isna()
            if not miss.any(): break
            src = df.loc[miss, f].astype(str)
            if lvl in xform: src = src.map(xform[lvl])
            fill = src.map(m)
            if fill.notna().any():
                df.loc[miss, col] = fill; used.append(lvl)
        info[b] = (f'set by adapter for {before:,} rows; ' if before else '') +                   (f'filled from {used}; {df[col].notna().mean():.3f} of rows have a code' if used else 'no admin level supplies a code')
    return df, info


def match_level(field: str, levels, slug: str | None = None) -> str | None:
    """std/geo level name for a geo_ field: exact; else the explicit alias in std/geo/field_aliases.csv (first listed
    level for the field); else the level name that ends with or contains the field name."""
    name = field.replace('geo_', '', 1)
    lv = [str(x) for x in levels]
    if name in lv: return name
    if slug:
        for fld, lvl, _ in field_aliases(slug):
            if fld == field and lvl in lv: return lvl
    for x in lv:
        if x.endswith(name) or name.endswith(x) or name in x: return x
    return None


OBJECT_LIKE = ('building', 'block', 'street', 'road', 'grid', 'parcel', 'address', 'lot', 'project')


def headline_cell(slug: str, cell_levels) -> str:
    """Same-object headline comparison cell (E1/E2 main rows, SPEC 5 'within B1 x period'): the config cell level that
    maps to the B1 primary level of std/geo when one does; otherwise the first config cell level that is not
    object-like (buildings, blocks, streets, roads, grid squares, parcels), which compare a home with itself."""
    g = geo_levels(slug)
    if g is not None:
        prim = g[(g.band == 'B1') & g.get('band_primary', pd.Series(True, index=g.index)).astype(str).isin(['True', 'true', '1'])].level.astype(str).tolist()
        for c in cell_levels:
            if match_level(c, g.level, slug) in prim: return c
    for c in cell_levels:
        if not any(k in c.lower() for k in OBJECT_LIKE): return c
    return cell_levels[0]


def band_admin_level(slug: str, band: str):
    """geo_ field of the admin level assigned (primary) to a band, or None."""
    lv = geo_levels(slug)
    if lv is None or 'band' not in lv: return None
    p = lv[(lv.band == band)]
    if 'band_primary' in p: p = p[p.band_primary.astype(str).isin(['True', 'true', '1'])]
    return f'geo_{p.level.iloc[0]}' if len(p) else None


# ----------------------------------------------------------------------------------------------------------------
# 7. Misc
# ----------------------------------------------------------------------------------------------------------------
def file_sha256(path, chunk: int = 1 << 24) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while True:
            b = f.read(chunk)
            if not b: break
            h.update(b)
    return h.hexdigest()


def stable_half(ids: pd.Series) -> np.ndarray:
    """Random split half of objects, stable across runs: crc32(object_id) % 2."""
    return np.array([zlib.crc32(str(s).encode()) % 2 for s in ids], dtype=np.int8)
