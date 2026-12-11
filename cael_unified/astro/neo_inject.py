"""Injection test for the NEO linker on a real DECam season: synthetic near-Earth asteroids are placed in the real
exposures (real times and pointings), with NSC-like astrometric noise, and the full chain (pairs -> HelioLinC
clustering -> orbit fit) is run on real + synthetic detections. Reports recovery of the synthetic NEOs that were
findable (>= 3 nights with >= 2 detections each, brighter than each exposure's limit) and how many confirmed links
mix real and synthetic detections.
usage: python -m cael_unified.astro.neo_inject S_57985-58145 [n=300] [seed=1] [vmax=600]"""
import json
import sys
import time

import numpy as np
from astropy import units as u
from astropy.coordinates import get_body_barycentric
from astropy.time import Time

from . import decam, neo, orbit, search
from .paths import DATA


def observer_helio(mjd):
    t = Time(np.asarray(mjd) + 2400000.5, format='jd', scale='utc')
    return (get_body_barycentric('earth', t).xyz - get_body_barycentric('sun', t).xyz).to(u.AU).value.T


def make_fakes(E, n, rng, t_ref):
    """Synthetic NEOs seen in the field at t_ref: position along a random line of sight inside a random exposure's
    field, geocentric distance 0.05-1.0 AU; velocity from a random bound heliocentric orbit with q < 1.3 AU."""
    O = observer_helio([t_ref])[0]
    fakes = []
    k = 0
    while len(fakes) < n and k < n * 200:
        k += 1
        e_i = rng.integers(len(E['jd']))
        cen = E['cen'][e_i]
        # random direction within 1 deg of that pointing
        perp = np.cross(cen, [0, 0, 1.0]); perp /= np.linalg.norm(perp)
        perp2 = np.cross(cen, perp)
        ang = np.radians(rng.uniform(0, 1.0)); phi = rng.uniform(0, 2 * np.pi)
        d = np.cos(ang) * cen + np.sin(ang) * (np.cos(phi) * perp + np.sin(phi) * perp2)
        delta = 10 ** rng.uniform(np.log10(0.05), np.log10(1.0))
        X = O + delta * d
        r = np.linalg.norm(X)
        a = rng.uniform(max(r / 2 + 0.05, 0.8), 3.0)
        vis = np.sqrt(orbit.GM * (2 / r - 1 / a))
        vdir = rng.normal(size=3); vdir /= np.linalg.norm(vdir)
        V = vis * vdir
        el = orbit.elements(np.r_[X, V])
        if not (el['q'] < 1.3 and el['e'] < 0.95 and el['i'] < 40):
            continue
        H = rng.uniform(17, 26)
        fakes.append(dict(X=X, V=V, H=H, el=el))
    return fakes


def observe(fakes, E, t_ref, rng, fov_deg=1.0):
    rows = []
    t = E['jd'] - 2400000.5
    O = observer_helio(t)
    for k, f in enumerate(fakes):
        Xs, _ = neo.kepler_propagate(np.repeat(f['X'][None], len(t), 0), np.repeat(f['V'][None], len(t), 0), t - t_ref)
        rho = Xs - O
        dist = np.linalg.norm(rho, axis=1)
        L = rho / dist[:, None]
        rh = np.linalg.norm(Xs, axis=1)
        cosph = np.clip((Xs * rho).sum(1) / (rh * dist), -1, 1)
        phase = np.degrees(np.arccos(cosph))
        mag = f['H'] + 5 * np.log10(rh * dist) + 0.035 * phase
        seen = (np.einsum('ij,ij->i', L, E['cen']) > np.cos(np.radians(fov_deg))) & (mag < E['lim']) & (rng.random(len(t)) < 0.85)
        for e in np.flatnonzero(seen):
            sig = float(np.clip(0.03 + 0.15 * 10 ** (0.4 * (mag[e] - E['lim'][e])), 0.03, 0.3))
            ra, dec = search.radec(L[e])
            ra += rng.normal(0, sig) / 3600 / np.cos(np.radians(dec)); dec += rng.normal(0, sig) / 3600
            rows.append((k, float(E['jd'][e]), ra, dec, float(mag[e]), sig, int(E['fid'][e])))
    return rows


def run(key, n=300, seed=1, vmax=600.0, scramble=False):
    rng = np.random.default_rng(seed)
    z = np.load(DATA / 'seasons' / f'{key}.npz'); s = {k: z[k] for k in z.files}
    E = decam.exposures(s)
    t_ref = float(np.median(s['jd']) - 2400000.5)
    fakes = make_fakes(E, n, rng, t_ref)
    rows = observe(fakes, E, t_ref, rng)
    # findable: >= 3 nights with >= 2 detections within +-30 d of t_ref
    by = {}
    for k, jd, *_ in rows:
        if abs(jd - 2400000.5 - t_ref) <= 30:
            by.setdefault(k, {}).setdefault(int(np.floor(jd - 2400000.5 - 0.3)), 0)
            by[k][int(np.floor(jd - 2400000.5 - 0.3))] += 1
    findable = {k for k, nd in by.items() if sum(1 for v in nd.values() if v >= 2) >= 3}
    nreal = len(s['jd'])
    c = {k: np.asarray(v) for k, v in s.items()}
    c['jd'] = np.r_[s['jd'], [r[1] for r in rows]]
    c['ra'] = np.r_[s['ra'], [r[2] for r in rows]]
    c['dec'] = np.r_[s['dec'], [r[3] for r in rows]]
    c['poserr'] = np.r_[s['poserr'], [r[5] for r in rows]]
    c['magpsf'] = np.r_[s['magpsf'], [r[4] for r in rows]]
    owner = np.r_[np.full(nreal, -1), [r[0] for r in rows]]
    if scramble:                                   # false-link test: rotate every night by a random angle
        from scipy.spatial.transform import Rotation as R
        mjd = c['jd'] - 2400000.5
        nights = np.floor(mjd - 0.3).astype(int)
        xyz = search.unit(c['ra'], c['dec'])
        cen = xyz.mean(0); cen /= np.linalg.norm(cen)
        for nn in np.unique(nights):
            m = nights == nn
            rot = R.from_rotvec(cen * rng.uniform(0, 2 * np.pi))
            v = rot.apply(xyz[m])
            c['ra'][m] = np.degrees(np.arctan2(v[:, 1], v[:, 0])) % 360
            c['dec'][m] = np.degrees(np.arcsin(v[:, 2]))
    t0 = time.time()
    P = neo.pairs(c, vmax=vmax, dt_max_h=1.0, max_per_det=20)
    t1 = time.time()
    G = neo.link(c, P, t_ref=t_ref)
    t2 = time.time()
    acc = neo.confirm(c, P, G)
    t3 = time.time()
    rec, mixed, real_only = set(), 0, 0
    for det, f in acc:
        own = owner[det]
        if (own >= 0).all() and len(set(own.tolist())) == 1:
            rec.add(int(own[0]))
        elif (own < 0).all():
            real_only += 1
        else:
            mixed += 1
    res = dict(season=key, fakes=len(fakes), detections=len(rows), findable=len(findable),
               recovered=len(rec & findable), recovered_any=len(rec), completeness=round(len(rec & findable) / max(len(findable), 1), 3),
               confirmed_links=len(acc), real_only_links=real_only, mixed_links=mixed, pairs=len(P['i']) if P else 0,
               linkages=len(G), seconds=dict(pairs=round(t1 - t0), link=round(t2 - t1), confirm=round(t3 - t2)), scramble=scramble)
    print(json.dumps(res), flush=True)
    return res


if __name__ == '__main__':
    a = sys.argv[1:]
    run(a[0], n=int(a[1]) if len(a) > 1 else 300, seed=int(a[2]) if len(a) > 2 else 1, vmax=float(a[3]) if len(a) > 3 else 600.0,
        scramble='--scramble' in a)
