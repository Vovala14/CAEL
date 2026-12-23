"""NEO linker for sparse archival survey data, in the HelioLinC style (Holman et al. 2018; Heinze et al. 2022).

1. Pairs: two detections of the same night, 2 minutes to 3 hours apart, at 5-3000 "/h (a third detection on the line
   is kept when present). Each pair gives a sky position and sky velocity at its mean time.
2. Hypotheses: for each pair and each (r, rdot) on a grid of heliocentric distance and radial velocity, the observer
   geometry gives a full heliocentric position and velocity (the line-of-sight distance solves |O + rho u| = r).
3. Propagation: every hypothesis is moved along its two-body (Kepler) orbit to one reference time.
4. Clustering: hypotheses from different nights that land within `tol_au` in position (and similar velocity) at the
   reference time are candidate linkages; those spanning >= 3 nights go on.
5. Confirmation: full two-body least-squares fit to all detections (orbit.fit, starting from 0.01 AU); kept if the
   rms < 0.3" and no residual > 1". Duplicates sharing detections keep the best fit.
Everything is vectorised (numpy + KD-trees); the Kepler solve uses universal f and g functions."""
import numpy as np
from scipy.spatial import cKDTree

from . import orbit, search

GM = orbit.GM
ARC = search.ARC


# ------------------------------------------------------------------ pairs
def pairs(c, vmin=5.0, vmax=3000.0, dt_min_h=0.03, dt_max_h=3.0, max_per_det=6):
    """Same-night detection pairs. Returns dict arrays: i, j (detection indices), t (mjd mean), u (unit vector at t),
    w (sky velocity, rad/day, tangent), night."""
    mjd = c['jd'] - 2400000.5
    xyz = search.unit(c['ra'], c['dec'])
    night = np.floor(mjd - 0.3).astype(int)
    exp_t, exp_id = np.unique(np.round(mjd, 5), return_inverse=True)
    I, J = [], []
    for n in np.unique(night):
        ex = np.flatnonzero(np.floor(exp_t - 0.3).astype(int) == n)
        if len(ex) < 2:
            continue
        members = {e: np.flatnonzero(exp_id == e) for e in ex}
        trees = {e: cKDTree(xyz[members[e]]) for e in ex if len(members[e])}
        for a_k in range(len(ex)):
            for b_k in range(a_k + 1, len(ex)):
                ea, eb = ex[a_k], ex[b_k]
                dt_h = (exp_t[eb] - exp_t[ea]) * 24
                if not (dt_min_h <= dt_h <= dt_max_h) or ea not in trees or eb not in trees:
                    continue
                res = trees[eb].query_ball_point(xyz[members[ea]], vmax * dt_h * ARC + 1.0 * ARC)
                for k, js in enumerate(res):
                    if not js:
                        continue
                    a = members[ea][k]
                    b = members[eb][np.array(js)]
                    sep = np.linalg.norm(xyz[b] - xyz[a], axis=1) / ARC
                    ok = sep >= vmin * dt_h
                    b = b[ok]
                    if len(b) > max_per_det:                  # dense spot: keep the closest few (stars are not here)
                        b = b[np.argsort(np.linalg.norm(xyz[b] - xyz[a], axis=1))[:max_per_det]]
                    I.extend([a] * len(b)); J.extend(b.tolist())
    I = np.array(I, int); J = np.array(J, int)
    if not len(I):
        return None
    ta, tb = mjd[I], mjd[J]
    u = xyz[I] + xyz[J]; u /= np.linalg.norm(u, axis=1, keepdims=True)
    w = (xyz[J] - xyz[I]) / (tb - ta)[:, None]
    w -= (w * u).sum(1)[:, None] * u
    return dict(i=I, j=J, t=(ta + tb) / 2, u=u, w=w, night=night[I])


# ------------------------------------------------------------------ geometry and propagation
def hypotheses(P, r, rdot, O, Odot):
    """Heliocentric position and velocity of each pair if it is at distance r (AU) with radial velocity rdot (AU/day).
    O, Odot: heliocentric observer position/velocity at each pair's time. Returns X (N,3), Vx (N,3), ok mask."""
    u = P['u']
    b = (O * u).sum(1)
    disc = b ** 2 - ((O ** 2).sum(1) - r ** 2)
    ok = disc >= 0
    rho = -b + np.sqrt(np.clip(disc, 0, None))                       # the far root (in front of the observer)
    ok &= rho > 0.002
    X = O + rho[:, None] * u
    # radial velocity constraint: rdot = X.V / r with V = Odot + rho_dot u + rho w  ->  solve for rho_dot
    Vp = Odot + rho[:, None] * P['w']
    rho_dot = (rdot * r - (X * Vp).sum(1)) / np.clip((X * u).sum(1), 1e-6, None)
    V = Vp + rho_dot[:, None] * u
    return X, V, ok


def kepler_propagate(X, V, dt):
    """Two-body propagation of many states by dt days each (universal variables, f and g)."""
    r0 = np.linalg.norm(X, axis=1); v0 = np.linalg.norm(V, axis=1)
    vr0 = (X * V).sum(1) / r0
    alpha = 2 / r0 - v0 ** 2 / GM
    sq = np.sqrt(GM)
    chi = sq * np.abs(alpha) * dt
    chi = np.where(np.abs(alpha) > 1e-8, chi, sq * dt / r0)
    for _ in range(60):
        z = alpha * chi ** 2
        C, S = _stumpff(z)
        F = r0 * vr0 / sq * chi ** 2 * C + (1 - alpha * r0) * chi ** 3 * S + r0 * chi - sq * dt
        dF = r0 * vr0 / sq * chi * (1 - alpha * chi ** 2 * S) + (1 - alpha * r0) * chi ** 2 * C + r0
        step = F / dF
        chi -= step
        if np.nanmax(np.abs(step)) < 1e-12:
            break
    z = alpha * chi ** 2
    C, S = _stumpff(z)
    f = 1 - chi ** 2 / r0 * C
    g = dt - chi ** 3 / sq * S
    Xn = f[:, None] * X + g[:, None] * V
    rn = np.linalg.norm(Xn, axis=1)
    fd = sq / (rn * r0) * (alpha * chi ** 3 * S - chi)
    gd = 1 - chi ** 2 / rn * C
    Vn = fd[:, None] * X + gd[:, None] * V
    return Xn, Vn


def _stumpff(z):
    C = np.empty_like(z); S = np.empty_like(z)
    p = z > 1e-8; n = z < -1e-8; zero = ~(p | n)
    sp = np.sqrt(z[p]); sn = np.sqrt(-z[n])
    C[p] = (1 - np.cos(sp)) / z[p]; S[p] = (sp - np.sin(sp)) / sp ** 3
    C[n] = (np.cosh(sn) - 1) / -z[n]; S[n] = (np.sinh(sn) - sn) / sn ** 3
    C[zero] = 0.5; S[zero] = 1 / 6
    return C, S


# ------------------------------------------------------------------ linking
R_GRID = np.array([0.8, 0.95, 1.05, 1.15, 1.3, 1.5, 1.75, 2.0, 2.4, 2.8])
RDOT_GRID = np.array([-0.012, -0.006, 0.0, 0.006, 0.012])                # AU/day


def link(c, P, t_ref=None, tol_au=0.004, vtol=0.0008, min_nights=3, max_span=30.0):
    """Candidate linkages: lists of pair indices that cluster at t_ref for some (r, rdot)."""
    from astropy import units as u
    from astropy.coordinates import get_body_barycentric_posvel
    from astropy.time import Time
    t = P['t']
    if t_ref is None:
        t_ref = float(np.median(t))
    keep = np.abs(t - t_ref) <= max_span
    idx_all = np.flatnonzero(keep)
    tt = Time(t[idx_all] + 2400000.5, format='jd', scale='utc')
    e_p, e_v = get_body_barycentric_posvel('earth', tt)
    s_p, s_v = get_body_barycentric_posvel('sun', tt)
    O = (e_p.xyz - s_p.xyz).to(u.AU).value.T
    Od = (e_v.xyz - s_v.xyz).to(u.AU / u.day).value.T
    sub = {k: v[idx_all] for k, v in P.items()}
    found = set()
    for r in R_GRID:
        for rd in RDOT_GRID:
            X, V, ok = hypotheses(sub, r, rd, O, Od)
            if ok.sum() < 3:
                continue
            Xr, Vr = kepler_propagate(X[ok], V[ok], t_ref - sub['t'][ok])
            good = np.isfinite(Xr).all(1)
            ids = idx_all[ok][good]
            Xr, Vr = Xr[good], Vr[good]
            nights = P['night'][ids]
            tree = cKDTree(Xr)
            groups = _clusters(tree, Xr, Vr, nights, tol_au, vtol, min_nights)
            for g in groups:
                found.add(tuple(sorted(ids[g].tolist())))
    return [list(g) for g in found]


def _clusters(tree, X, V, nights, tol, vtol, min_nights):
    """Seeds: each point with neighbours (position < tol, velocity < vtol) on >= min_nights distinct nights."""
    out = []
    nb = tree.query_ball_point(X, tol)
    for k, js in enumerate(nb):
        if len(js) < min_nights:
            continue
        js = np.array(js)
        js = js[np.linalg.norm(V[js] - V[k], axis=1) < vtol]
        if len(set(nights[js].tolist())) >= min_nights:
            out.append(js)
    return out


# ------------------------------------------------------------------ confirmation
def confirm(c, P, groups, rms_max=0.3, max_res=1.0, min_nights=3):
    """Orbit-fit each linkage (all its detections). Returns accepted [(dets, fit)] with no detection used twice."""
    old = search.D_GRID
    search.D_GRID = np.geomspace(0.01, 100.0, 400)
    try:
        cand = []
        seen = set()
        for g in groups:
            det = np.unique(np.concatenate([P['i'][g], P['j'][g]]))
            key = tuple(det.tolist())
            if key in seen:
                continue
            seen.add(key)
            mjd = c['jd'][det] - 2400000.5
            if len(set(np.floor(mjd - 0.3).astype(int).tolist())) < min_nights:
                continue
            obs = dict(mjd=mjd, ra=c['ra'][det], dec=c['dec'][det],
                       err=np.clip(np.nan_to_num(c.get('poserr', np.full(len(c['ra']), 0.1))[det], nan=0.1), 0.05, 1.0),
                       stn=['W84'] * len(det), name='')
            try:
                f = orbit.fit(obs)
            except Exception:
                continue
            if f and f['rms'] < rms_max and f['max_resid'] < max_res and np.isfinite(f['elements']['a']):
                cand.append((det, f))
    finally:
        search.D_GRID = old
    cand.sort(key=lambda x: (-len(x[0]), x[1]['rms']))
    used, out = set(), []
    for det, f in cand:
        if used & set(det.tolist()):
            continue
        used |= set(det.tolist())
        out.append((det, f))
    return out
