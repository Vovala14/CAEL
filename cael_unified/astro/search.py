"""Non-neural search for slow, distant movers (Planet X2-like: 1.5-2 Earth masses, 200-500 AU) in ZTF public alerts.

1. Clean detections: positive difference, real-bogus, no bad pixels, round PSF, nothing at that spot before tonight,
   not on top of a reference-image source.
2. Same-night tracklets (connected components, 1.2"): >= 2 detections over >= 15 min, own motion < 2.5"/h.
3. Seeds: tracklet pairs 0.7-8 days apart moving 1.5-45 "/day; a third night on the straight-line prediction.
4. Physical model: from Palomar's barycentric position, each detection is a line of sight; for a trial distance d the
   points E + d*U must follow uniform motion (Earth's parallax makes the path curve) with a speed across the line of
   sight below solar escape speed. Weighted chi-square over a distance grid; the chain is then regrown with the
   model's own predictions on every night, refitted, and each tracklet is given to one chain only.
5. Quality: nights, detections, chi2/dof, brightness scatter, within-night vs between-night rate.
Known objects (ZTF's ssnamenr match to MPC orbits) are kept and labelled: they are the positive control.
usage: python search.py            (reads nights/*.npz, writes results.json)"""
import json
import time
from pathlib import Path

import numpy as np
from astropy import units as u
from astropy.coordinates import EarthLocation, get_body_barycentric
from astropy.time import Time
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from .paths import DATA as HERE
ARC = np.pi / 180 / 3600
AU_KM = 1.495978707e8
PALOMAR = EarthLocation.from_geodetic(-116.8650 * u.deg, 33.3563 * u.deg, 1712 * u.m)
CTIO = EarthLocation.from_geodetic(-70.8065 * u.deg, -30.1690 * u.deg, 2207 * u.m)   # DECam (Blanco)
SITE = PALOMAR          # set search.SITE = search.CTIO for DECam data
MIN_SPAN_H = 0.25       # shortest same-night span that makes a tracklet
CURVE_DAYS = 16          # third-night search window for seeds (days)
D_NEAR = 60.0           # nearest distance the seed's curvature allowance covers (AU)
RMAX = 150.0            # fastest cross-night sky rate searched ("/day): TNOs near opposition ~80-100
RATE_H_MAX = 7.0        # fastest within-night rate kept in a tracklet ("/h)
GRAV_ITER = 2           # passes of the Sun-gravity correction (0 = straight line)
MU_SUN = 2.9591220828e-4   # GM_sun in AU^3/day^2
BOUND_3D = False        # bound check on full speed (False: sky-plane speed only)
D_GRID = np.geomspace(2.0, 3000.0, 240)


def unit(ra, dec):
    r, d = np.radians(ra), np.radians(dec)
    return np.stack([np.cos(d) * np.cos(r), np.cos(d) * np.sin(r), np.sin(d)], -1)


def radec(v):
    v = v / np.linalg.norm(v)
    return float(np.degrees(np.arctan2(v[1], v[0])) % 360), float(np.degrees(np.arcsin(v[2])))


_OBS_CACHE = {}


def _observer_exact(jd):
    t = Time(jd, format='jd')
    e = get_body_barycentric('earth', t).xyz.to(u.AU).value.T
    g = SITE.get_gcrs_posvel(t)[0].xyz.to(u.AU).value.T
    return e + g


def observer(jd):
    """Barycentric position of the telescope (SITE) in AU, vectorised. Cached per exposure time (1e-5 d = 0.9 s,
    over which the observer moves ~3e-7 AU, far below anything the fit can see)."""
    jd = np.atleast_1d(np.asarray(jd, float))
    key = np.round(jd, 5)
    uk, inv = np.unique(key, return_inverse=True)
    cache = _OBS_CACHE.setdefault(id(SITE), {})
    miss = [k for k in uk if k not in cache]
    if miss:
        for k, v in zip(miss, _observer_exact(np.array(miss))):
            cache[k] = v
    return np.array([cache[k] for k in uk])[inv]


# ------------------------------------------------------------------ data
def load(folder=HERE / 'nights'):
    parts = []
    for f in sorted(Path(folder).glob('*.npz')):
        z = np.load(f, allow_pickle=False)
        F = list(z['fields'])
        a = z['data']
        col = {k: a[:, F.index(k)] for k in F}
        col.update(positive=z['positive'], ssnamenr=z['ssnamenr'], objectId=z['objectId'], night=np.full(len(a), f.stem))
        parts.append(col)
    return {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}


def clean(c):
    if 'rb' not in c:       # non-ZTF input (e.g. DECam/NSC) arrives already selected
        return c
    drb_ok = np.isnan(c['drb']) | (c['drb'] >= 0.8)
    new = (c['jd'] - c['jdstarthist']) < 0.6
    on_ref = (c['distnr'] >= 0) & (c['distnr'] < 1.0)
    keep = (c['positive'] & (c['rb'] >= 0.55) & drb_ok & (np.nan_to_num(c['nbad']) == 0) & (c['fwhm'] < 5)
            & (c['elong'] < 1.6) & new & ~on_ref & np.isfinite(c['ra']))
    return {k: v[keep] for k, v in c.items()}


# ------------------------------------------------------------------ tracklets
def tracklets(c):
    xyz = unit(c['ra'], c['dec'])
    nights = np.unique(c['night'], return_inverse=True)[1]
    # same-night pairs closer than 1.2" + 2.5"/h x time gap (a slow body drifts a few arcsec over a long night)
    pairs = cKDTree(xyz).query_pairs(22 * ARC, output_type='ndarray')
    pairs = pairs[nights[pairs[:, 0]] == nights[pairs[:, 1]]]
    gap_h = np.abs(c['jd'][pairs[:, 0]] - c['jd'][pairs[:, 1]]) * 24
    sep = np.arccos(np.clip((xyz[pairs[:, 0]] * xyz[pairs[:, 1]]).sum(1), -1, 1)) / ARC
    pairs = pairs[sep <= 1.2 + 2.5 * gap_h]
    n = len(xyz)
    g = coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(n, n))
    _, lab = connected_components(g, directed=False)
    size = np.bincount(lab)
    multi = np.flatnonzero(size[lab] >= 2)            # only components with >= 2 detections (skip millions of singles)
    order = multi[np.argsort(lab[multi], kind='stable')]
    cuts = np.flatnonzero(np.diff(lab[order])) + 1
    T = []
    for gi in np.split(order, cuts) if len(order) else []:
        jd = c['jd'][gi]
        span_h = np.ptp(jd) * 24
        if span_h < MIN_SPAN_H:
            continue
        v = xyz[gi]
        m = v.mean(0); m /= np.linalg.norm(m)
        rate_h = 0.0
        if span_h > 0.5:      # own motion inside the night
            k = np.argsort(jd)
            rate_h = np.arccos(np.clip(v[k[0]] @ v[k[-1]], -1, 1)) / ARC / span_h
            if rate_h > RATE_H_MAX:
                continue
        mags = c['magpsf'][gi]
        T.append(dict(idx=gi, night=c['night'][gi[0]], jd=float(jd.mean()), xyz=m, n=len(gi), rate_h=rate_h,
                      mag=float(np.nanmedian(mags)), fid=c['fid'][gi], sso=sorted({s for s in c['ssnamenr'][gi] if s}),
                      ids=sorted(set(c['objectId'][gi]))))
    return T


# ------------------------------------------------------------------ physical model
def pos_sigma(c, det):
    """Per-detection astrometric error (arcsec): centroid error FWHM/SNR scaled, with a 0.07" systematic floor."""
    if 'poserr' in c:       # catalogue gives its own error (NSC)
        return np.hypot(0.03, np.clip(np.nan_to_num(c['poserr'][det], nan=0.2), 0.005, 2))
    snr = 1.0857 / np.clip(np.nan_to_num(c['sigmapsf'][det], nan=0.1) if 'sigmapsf' in c else np.full(len(det), 0.1), 0.005, 1)
    fwhm = np.nan_to_num(c['fwhm'][det], nan=2.2) if 'fwhm' in c else np.full(len(det), 2.2)
    return np.hypot(0.07, 0.6 * np.clip(fwhm, 1.2, 6) / snr)


def _grid(U, O, t, w, um, D):
    """Weighted chi2, bound flag and motion for every trial distance in D (vectorised).
    Uniform motion X(t) = X0 + V t.  Each detection says: X(t_k) - O_k has no component along the two sky
    directions e1, e2 perpendicular to its line of sight U_k (linear in X0, V).  With the mean range fixed to D
    (one linear constraint) the weighted least-squares solution is exactly affine in D, so the grid is one solve."""
    z = np.where(np.abs(U[:, 2:3]) < 0.9, np.array([[0, 0, 1.0]]), np.array([[1.0, 0, 0]]))
    e1 = np.cross(U, z); e1 /= np.linalg.norm(e1, axis=1, keepdims=True)
    e2 = np.cross(U, e1)
    E = np.concatenate([e1, e2])                                   # (2k, 3)
    ts = max(float(np.abs(t).max()), 1.0)                         # scale time and weights: well-conditioned solve
    tn = t / ts
    T = np.concatenate([tn, tn])
    M = np.concatenate([E, E * T[:, None]], 1)                     # (2k, 6) unknowns [X0, V]
    b = np.einsum('ij,ij->i', E, np.concatenate([O, O]))
    W = np.concatenate([w, w]) / w.mean()
    g = np.concatenate([U.mean(0), (U * tn[:, None]).mean(0)])      # mean range = g.x - h
    h = float(np.einsum('ij,ij->i', U, O).mean())
    K = np.zeros((len(D), 7, 7))
    K[:, :6, :6] = 2 * (M * W[:, None]).T @ M
    K[:, :6, 6] = K[:, 6, :6] = g
    # soft prior on the radial velocity of a bound body: v_r ~ N(0, v_esc/sqrt(3)) at the trial distance
    sig_r = 42.1 / np.sqrt(np.maximum(D, 1.0)) / np.sqrt(3) * 86400 / AU_KM          # AU/day
    lam = (D * ARC) ** 2 / (w.mean() * ts ** 2 * sig_r ** 2)                       # in the solve's units
    K[:, 3:6, 3:6] += 2 * lam[:, None, None] * np.outer(um, um)[None]
    rhs = np.zeros((len(D), 7))
    rhs[:, :6] = 2 * (M * W[:, None]).T @ b
    rhs[:, 6] = D + h
    x = np.linalg.solve(K, rhs[:, :, None])[:, :6, 0]               # (d, 6)
    coef = np.stack([x[:, :3], x[:, 3:] / ts], 1)                   # (d, 2, 3): X0, V (per day)
    grav = np.zeros((len(D), len(t), 3))
    acc = np.zeros((len(D), 2, 3))
    # the Sun bends the path: X(t) = X0 + V t + a t^2/2 + j t^3/6, with a, j from the current X0, V
    # (known for each trial distance, so the solve stays linear in X0, V); two passes converge
    for _ in range(GRAV_ITER):
        X0, V0 = coef[:, 0], coef[:, 1]
        r = np.linalg.norm(X0, axis=1)[:, None]
        a = -MU_SUN * X0 / r ** 3
        j = -MU_SUN * (V0 / r ** 3 - 3 * X0 * np.einsum('dj,dj->d', X0, V0)[:, None] / r ** 5)
        acc = np.stack([a, j], 1)
        grav = 0.5 * a[:, None] * t[None, :, None] ** 2 + j[:, None] * t[None, :, None] ** 3 / 6
        G2 = np.concatenate([grav, grav], 1)                         # (d, 2k, 3)
        bd = b[None] - np.einsum('ij,dij->di', E, G2)
        rhs[:, :6] = 2 * np.einsum('ij,di->dj', M * W[:, None], bd)
        rhs[:, 6] = D + h - np.einsum('kj,dkj->dk', U, grav).mean(1)
        x = np.linalg.solve(K, rhs[:, :, None])[:, :6, 0]
        coef = np.stack([x[:, :3], x[:, 3:] / ts], 1)
    A = np.stack([np.ones_like(t), t], 1)
    pred = np.einsum('ki,dij->dkj', A, coef) + grav - O[None]
    pred /= np.linalg.norm(pred, axis=2, keepdims=True)
    # small-angle residual via cross product (accurate to 1e-10 rad, unlike arccos)
    ang = np.linalg.norm(np.cross(pred, U[None]), axis=2) / ARC
    chi2 = (ang ** 2 * w).sum(1)
    V = coef[:, 1]
    chi2 = chi2 + ((V @ um) / sig_r) ** 2                          # include the prior in the posterior
    # the exact model gives the body's real barycentric velocity, so the whole 3-D speed must be bound
    speed = np.linalg.norm(V if BOUND_3D else V - (V @ um)[:, None] * um, axis=1) * AU_KM / 86400
    vesc = 42.1 / np.sqrt(np.linalg.norm(coef[:, 0], axis=1))
    return chi2, speed <= vesc, np.concatenate([coef, acc], 1), ang


def fit_chain(c, det, O):
    """Distance from parallax curvature plus the bound-orbit condition.
    Coarse log grid, then a fine grid over the plausible region; the estimate is the posterior median in log d
    (flat prior in log d, likelihood exp(-chi2/2), zero where the orbit would be unbound), with a 68% interval."""
    U = unit(c['ra'][det], c['dec'][det])
    t = c['jd'][det] - c['jd'][det].mean()
    w = 1.0 / pos_sigma(c, det) ** 2
    um = U.mean(0) / np.linalg.norm(U.mean(0))
    chi2, bound, _, _ = _grid(U, O, t, w, um, D_GRID)
    pen = np.where(bound, chi2, np.inf)
    if not np.isfinite(pen).any():
        b = int(np.argmin(chi2))
        _, _, coef, ang = _grid(U, O, t, w, um, D_GRID[b:b + 1])
        return dict(d=float(D_GRID[b]), d_map=float(D_GRID[b]), chi2_dof=float(chi2[b] / max(1, 2 * len(det) - 4)),
                    rms=float(np.sqrt((ang[0] ** 2).mean())), d_range=None, bound=False, X0=coef[0, 0], V=coef[0, 1], acc=coef[0, 2], jerk=coef[0, 3],
                    t0=float(c['jd'][det].mean()))
    lo_i = np.flatnonzero(pen <= pen.min() + 30)
    lo, hi = D_GRID[max(lo_i.min() - 1, 0)], D_GRID[min(lo_i.max() + 1, len(D_GRID) - 1)]
    fine = np.geomspace(lo, hi, 600)
    chi2f, boundf, coef, ang = _grid(U, O, t, w, um, fine)
    like = np.where(boundf, np.exp(-(chi2f - chi2f[boundf].min()) / 2), 0.0)
    cdf = np.cumsum(like) / like.sum()
    q = lambda p: float(fine[min(np.searchsorted(cdf, p), len(fine) - 1)])
    med = q(0.5)
    m = int(np.argmin(np.abs(fine - med)))
    b = int(np.argmin(np.where(boundf, chi2f, np.inf)))
    dof = max(1, 2 * len(det) - 4)
    return dict(d=med, d_map=float(fine[b]), chi2_dof=float(chi2f[b] / dof), rms=float(np.sqrt((ang[b] ** 2).mean())),
                d_range=[q(0.16), q(0.84)], bound=True, X0=coef[m, 0], V=coef[m, 1], acc=coef[m, 2], jerk=coef[m, 3], t0=float(c['jd'][det].mean()))


def predict(model, jd, O):
    dt = (np.atleast_1d(jd) - model['t0'])[:, None]
    X = model['X0'][None] + model['V'][None] * dt - O
    if 'acc' in model:
        X = X + 0.5 * model['acc'][None] * dt ** 2 + model['jerk'][None] * dt ** 3 / 6
    return X / np.linalg.norm(X, axis=1, keepdims=True)


# ------------------------------------------------------------------ linking
def prune(c, det, nsig=5.0, rounds=4):
    """Fit, drop detections more than nsig sigma off the model (strays picked up while growing), refit."""
    model = fit_chain(c, det, observer(c['jd'][det]))
    for _ in range(rounds):
        if not model['bound'] or len(det) < 6:
            break
        P = predict(model, c['jd'][det], observer(c['jd'][det]))
        res = np.linalg.norm(np.cross(P, unit(c['ra'][det], c['dec'][det])), axis=1) / ARC / pos_sigma(c, det)
        bad = res > max(nsig, np.sort(res)[-1] * 0.5) if res.max() > nsig else np.zeros(len(det), bool)
        if not bad.any() or (~bad).sum() < 6:
            break
        det = det[~bad]
        model = fit_chain(c, det, observer(c['jd'][det]))
    return det, model


def link(c, T, rmin=1.5, rmax=None, tol=2.5):
    rmax = RMAX if rmax is None else rmax
    if len(T) < 3:
        return []
    X = np.array([t['xyz'] for t in T])
    jd = np.array([t['jd'] for t in T])
    tree = cKDTree(X)
    pairs = tree.query_pairs(rmax * 8 * ARC, output_type='ndarray')
    i, j = pairs[:, 0], pairs[:, 1]
    swap = jd[i] > jd[j]
    i, j = np.where(swap, j, i), np.where(swap, i, j)
    dt = jd[j] - jd[i]
    sep = np.arccos(np.clip((X[i] * X[j]).sum(1), -1, 1)) / ARC
    rate = sep / np.maximum(dt, 1e-9)
    keep = (dt >= 0.7) & (dt <= 8) & (rate >= rmin) & (rate <= rmax)
    seeds = []
    night_id = np.unique([t['night'] for t in T], return_inverse=True)[1]
    ia, ib = i[keep], j[keep]
    order = np.argsort(ia, kind='stable')
    ia, ib = ia[order], ib[order]
    starts = np.flatnonzero(np.r_[True, np.diff(ia) != 0]) if len(ia) else np.zeros(0, int)
    for s0, s1 in zip(starts, np.r_[starts[1:], len(ia)]):
        a = ia[s0]
        K = np.array(tree.query_ball_point(X[a], rmax * 14 * ARC))
        K = K[(np.abs(jd[K] - jd[a]) >= 0.5) & (np.abs(jd[K] - jd[a]) <= CURVE_DAYS)]
        if not len(K):
            continue
        XK, dK = X[K], jd[K] - jd[a]
        for b in ib[s0:s1]:
            vel = (X[b] - X[a]) / (jd[b] - jd[a])
            P = X[a] + vel * dK[:, None]
            P /= np.linalg.norm(P, axis=1, keepdims=True)
            err = np.arccos(np.clip((P * XK).sum(1), -1, 1)) / ARC
            # straight-line sky motion bends: Earth's orbit gives ~61"/day^2 / d[AU]; allow down to D_NEAR AU
            ok = (err < tol + 0.15 * np.abs(dK) + 0.5 * 61.0 / D_NEAR * dK ** 2) & (np.abs(jd[K] - jd[b]) >= 0.5)
            mem = {a, b} | set(K[ok].tolist())
            if len(set(night_id[list(mem)])) >= 3:
                seeds.append(tuple(sorted(mem)))
    seeds = sorted(set(seeds), key=len, reverse=True)
    # single detections (not in any tracklet) can join a chain once the physical model predicts them
    in_tr = np.zeros(len(c['jd']), bool)
    for t in T:
        in_tr[t['idx']] = True
    single = np.flatnonzero(~in_tr)
    sxyz = unit(c['ra'][single], c['dec'][single])
    stree = cKDTree(sxyz) if len(single) else None
    chains, claimed = [], set()
    for s in seeds:
        if set(s) <= claimed:       # already inside a chain built from an earlier (longer) seed
            continue
        mem, extra = set(s), set()
        for _ in range(3):
            det = np.concatenate([T[m]['idx'] for m in sorted(mem)] + [np.array(sorted(extra), int)])
            model = fit_chain(c, det, observer(c['jd'][det]))
            if not model['bound'] or model['rms'] > 1.5:
                break
            grew = False
            near = tree.query_ball_point(X[min(mem)], rmax * 20 * ARC)
            cand = [k for k in near if k not in mem and all(abs(jd[k] - jd[m]) > 0.3 for m in mem)]
            if cand:
                P = predict(model, jd[cand], observer(jd[cand]))
                err = np.arccos(np.clip((P * X[cand]).sum(1), -1, 1)) / ARC
                add = {k for k, e in zip(cand, err) if e < 2.0}
                grew |= bool(add)
                mem |= add
            if stree is not None:
                sc = [single[k] for k in stree.query_ball_point(X[min(mem)], rmax * 20 * ARC)]
                sc = [k for k in sc if k not in extra]
                if sc:
                    sc = np.array(sc)
                    P = predict(model, c['jd'][sc], observer(c['jd'][sc]))
                    err = np.arccos(np.clip((P * unit(c['ra'][sc], c['dec'][sc])).sum(1), -1, 1)) / ARC
                    add = set(sc[err < 1.5].tolist())
                    grew |= bool(add)
                    extra |= add
            if not grew:
                break
        det = np.concatenate([T[m]['idx'] for m in sorted(mem)] + [np.array(sorted(extra), int)])
        det, model = prune(c, det)
        left = set(det.tolist())
        mem = {m for m in mem if left & set(T[m]['idx'].tolist())}
        if not mem:
            continue
        chains.append((tuple(sorted(mem)), det, model))
        if model['bound'] and model['chi2_dof'] < 4:
            claimed |= mem
    # each tracklet to its best chain: more nights first, then lower chi2
    chains.sort(key=lambda ch: (-len({T[m]['night'] for m in ch[0]}), ch[2]['chi2_dof']))
    used, final = set(), []
    for mem, det, model in chains:
        if used & set(mem):
            continue
        used |= set(mem)
        final.append((mem, det, model))
    return final


def describe(c, T, mem, det, model):
    nights = sorted({T[m]['night'] for m in mem})
    jd = c['jd'][det]
    k = np.argsort(jd)
    U = unit(c['ra'][det], c['dec'][det])
    rate = np.arccos(np.clip(U[k[0]] @ U[k[-1]], -1, 1)) / ARC / max(np.ptp(jd), 1e-9)
    inside = max(T[m]['rate_h'] for m in mem) * 24
    mags = c['magpsf'][det]
    # brightness scatter per filter (ZTF g=1, r=2, i=3)
    scat = max([float(np.nanstd(mags[c['fid'][det] == f])) for f in np.unique(c['fid'][det]) if (c['fid'][det] == f).sum() > 1] or [0.0])
    names = sorted({s for s in c['ssnamenr'][det] if s})
    nights = sorted(set(c['night'][det]))
    ra, dec = radec(U.mean(0))
    # (the per-detection fit already tests within-night motion; the old 'inside <= 3 x arc rate' cut rejected
    #  real bodies on long arcs, whose net arc rate is small near stationary points)
    good = len(nights) >= 3 and len(det) >= 6 and model['bound'] and model['chi2_dof'] < 4 and scat < 0.4
    return dict(known=names, quality='high' if good else 'low', nights=nights, detections=int(len(det)),
                ra=round(ra, 5), dec=round(dec, 5), rate_arcsec_day=round(float(rate), 2), mag=round(float(np.nanmedian(mags)), 2),
                mag_scatter=round(scat, 2), best_au=round(model['d'], 2), map_au=round(model['d_map'], 2),
                d_range_au=[round(x, 2) for x in model['d_range']] if model['d_range'] else None,
                chi2_dof=round(model['chi2_dof'], 2), rms_arcsec=round(model['rms'], 2),
                objectIds=sorted(set(c['objectId'][det]))[:40])


def run(c, verbose=True):
    t0 = time.time()
    n_all = len(c['jd'])
    c = clean(c)
    T = tracklets(c)
    t1 = time.time()
    chains = link(c, T)
    rep = [describe(c, T, *ch) for ch in chains]
    summary = dict(alerts=n_all, clean_new_detections=len(c['jd']), tracklets=len(T), chains=len(rep),
                   high_quality=sum(r['quality'] == 'high' for r in rep),
                   known=sum(bool(r['known']) for r in rep), unknown_high=sum(r['quality'] == 'high' and not r['known'] for r in rep),
                   seconds=dict(tracklets=round(t1 - t0, 1), linking=round(time.time() - t1, 1)))
    if verbose:
        print(json.dumps(summary, indent=1))
    return summary, rep


def main():
    c = load()
    summary, rep = run(c)
    json.dump(dict(summary=summary, chains=rep), open(HERE / 'results.json', 'w'), indent=1)
    for r in sorted(rep, key=lambda r: (r['quality'] != 'high', bool(r['known']), -r['best_au'])):
        print(r['quality'].upper(), ('KNOWN ' + ','.join(r['known'])) if r['known'] else 'UNKNOWN', r['nights'][0], '..', r['nights'][-1],
              f"n={r['detections']} rate={r['rate_arcsec_day']}\"/d mag={r['mag']}±{r['mag_scatter']} d={r['best_au']} AU {r['d_range_au']}",
              f"chi2/dof={r['chi2_dof']} RA={r['ra']} Dec={r['dec']}")


if __name__ == '__main__':
    main()
