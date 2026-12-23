"""Faint fast movers (main-belt asteroids, Hildas, Trojans, Centaurs) in the DECam deep fields.

1. Same-night tracklets: detections in >= 3 exposures of one night on a straight line at constant rate
   (5-150 "/h), straight-line rms < 0.35".
2. Cross-night links (0.5-4 days apart), trapezoid test: under constant sky acceleration the chord rate between two
   tracklets equals the mean of their two rates, so no straight-line extrapolation is needed.
3. Chains of linked tracklets -> physical orbit fit (search.fit_chain: exact geometry + Sun gravity, 0.3-3000 AU)
   with 5-sigma outlier pruning; keep >= 3 nights, chi2/dof < 4, bound.
usage: python mba.py [S|X|C|E ...]   -> mba_candidates.json (same format as decam_candidates.json)"""
import json
import sys
import time
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from . import decam
from . import search

from .paths import DATA as HERE
ARC = search.ARC
VMIN_H, VMAX_H = 5.0, 150.0            # "/h
search.D_GRID = np.geomspace(0.3, 3000.0, 400)


def tracklets(c):
    """Return list of dict(idx, t, p, v, night) - p unit vector at time t, v sky velocity (unit-vector units / day)."""
    xyz = search.unit(c['ra'], c['dec'])
    ejd, inv = np.unique(np.round(c['jd'], 5), return_inverse=True)
    enight = np.floor(ejd - 2400000.5 - 0.6).astype(int)
    order = np.argsort(inv, kind='stable')
    cuts = np.flatnonzero(np.diff(inv[order])) + 1
    members = np.split(order, cuts)
    trees = [cKDTree(xyz[m]) if len(m) else None for m in members]
    used = np.zeros(len(xyz), bool)
    out = []
    for nt in np.unique(enight):
        ex = np.flatnonzero(enight == nt)
        if len(ex) < 3:
            continue
        ex = ex[np.argsort(ejd[ex])]
        cand = []
        for ai in range(len(ex)):
            for bi in range(ai + 1, len(ex)):
                ea, eb = ex[ai], ex[bi]
                dt_h = (ejd[eb] - ejd[ea]) * 24
                if dt_h < 0.05 or dt_h > 3:
                    continue
                A, Bm = members[ea], members[eb]
                lists = trees[eb].query_ball_point(xyz[A], VMAX_H * dt_h * ARC + 0.5 * ARC)
                for ia, js in zip(A, lists):
                    for jb in js:
                        b = Bm[jb]
                        sep = np.linalg.norm(xyz[b] - xyz[ia]) / ARC
                        if sep < VMIN_H * dt_h:
                            continue
                        # third exposure on the line
                        vel = (xyz[b] - xyz[ia]) / (ejd[eb] - ejd[ea])
                        mem = [ia, b]
                        for ek in ex:
                            if ek in (ea, eb):
                                continue
                            pk = xyz[ia] + vel * (ejd[ek] - ejd[ea])
                            d, k = trees[ek].query(pk / np.linalg.norm(pk))
                            if d / ARC < 0.6 + 0.05 * abs(ejd[ek] - ejd[ea]) * 24:
                                mem.append(members[ek][k])
                        if len(mem) >= 3:
                            cand.append(tuple(sorted(set(mem))))
        for mem in sorted(set(cand), key=len, reverse=True):
            mem = np.array(mem)
            if used[mem].any():
                continue
            t = c['jd'][mem]
            A_ = np.stack([np.ones_like(t), t - t.mean()], 1)
            coef, *_ = np.linalg.lstsq(A_, xyz[mem], rcond=None)
            fit = A_ @ coef
            fit /= np.linalg.norm(fit, axis=1, keepdims=True)
            rms = np.sqrt((np.linalg.norm(np.cross(fit, xyz[mem]), axis=1) ** 2).mean()) / ARC
            if rms > 0.35:
                continue
            used[mem] = True
            p = coef[0] / np.linalg.norm(coef[0])
            v = coef[1] - (coef[1] @ p) * p
            out.append(dict(idx=mem, t=float(t.mean()), p=p, v=v, night=int(nt), span_h=float(np.ptp(t) * 24),
                            mag=float(np.nanmedian(c['magpsf'][mem]))))
    return out


def links(T, dmax=4.0, acc_max=40.0):
    """Tracklet pairs (a, b) on different nights passing the trapezoid test.
    Night by night: each tracklet is projected forward with its own rate, and only tracklets of a later night near
    that prediction are tested. The search radius bounds the trapezoid tolerance, so the result equals testing all pairs,
    at a fraction of the memory (the all-pairs version needed 10 GB on dense seasons)."""
    if len(T) < 2:
        return []
    t = np.array([x['t'] for x in T]); P = np.array([x['p'] for x in T]); V = np.array([x['v'] for x in T])
    sig_v = np.array([max(0.3 / max(x['span_h'], 0.1), 0.5) for x in T]) * 24        # "/day, rate noise
    night = np.floor(t - 0.3).astype(int)
    order = np.argsort(t)
    nights = np.unique(night)
    idx = {n: np.flatnonzero(night == n) for n in nights}
    trees = {n: cKDTree(P[idx[n]]) for n in nights}
    sig_max = float(sig_v.max())
    out_i, out_j = [], []
    for na in nights:
        ia = idx[na]
        for nb in nights[(nights > na) & (nights <= na + int(np.ceil(dmax)) + 1)]:
            ib = idx[nb]
            dt_n = float(np.median(t[ib]) - np.median(t[ia]))
            if dt_n <= 0.3 or dt_n > dmax + 1:
                continue
            pred = P[ia] + V[ia] * dt_n
            # |P_j - (P_i + V_i dt)| <= (tol + dv/2) dt with dv <= acc_max dt + 3 sig; plus slack for the night's spread
            tol_max = 3 * np.hypot(sig_v[ia], sig_max) / 2 + 2.0 + 0.5 * acc_max * 0.02 * (dt_n + 1)
            r = ((tol_max + (acc_max * (dt_n + 1) + 3 * np.hypot(sig_v[ia], sig_max)) / 2) * (dt_n + 0.5)
                 + np.linalg.norm(V[ia], axis=1) / ARC * 0.5) * ARC
            hits = trees[nb].query_ball_point(pred, r)
            for k, h in enumerate(hits):
                if h:
                    out_i.extend([ia[k]] * len(h)); out_j.extend(ib[h].tolist())
    if not out_i:
        return []
    i = np.array(out_i); j = np.array(out_j)
    dt = t[j] - t[i]
    keep = (dt > 0.5) & (dt <= dmax)
    i, j, dt = i[keep], j[keep], dt[keep]
    chord = (P[j] - P[i]) / dt[:, None] / ARC                       # "/day (tangent approx)
    meanv = (V[i] + V[j]) / 2 / ARC
    dv = np.linalg.norm(V[j] - V[i], axis=1) / ARC
    tol = 3 * np.hypot(sig_v[i], sig_v[j]) / 2 + 2.0 + 0.5 * acc_max * 0.02 * dt   # small jerk allowance
    ok = (np.linalg.norm(chord - meanv, axis=1) < tol) & (dv < acc_max * dt + 3 * np.hypot(sig_v[i], sig_v[j]))
    return list(zip(i[ok].tolist(), j[ok].tolist()))


def chains(c, T, L, chi2_max=4.0):
    """Chains built from triplets: tracklets a-b-c on three different nights where b is directly linked to both a
    and c (trapezoid test).  Each triplet must fit a bound orbit on its own; it is then grown only through tracklets
    its orbit predicts (< 3"), refit and 5-sigma pruned.  Each tracklet joins at most one chain (best fit first)."""
    if not L:
        return []
    nb = {}
    for a, b in L:
        nb.setdefault(a, set()).add(b); nb.setdefault(b, set()).add(a)
    night = np.array([x['night'] for x in T])
    tt = np.array([x['t'] for x in T])
    P = np.array([x['p'] for x in T])
    trip = set()
    for b, ns in nb.items():
        ns = sorted(ns)
        for ia in range(len(ns)):
            for ic in range(ia + 1, len(ns)):
                a, cc = ns[ia], ns[ic]
                if len({night[a], night[b], night[cc]}) == 3:
                    trip.add(tuple(sorted((a, b, cc))))
    fits = []
    for tr in trip:
        det = np.concatenate([T[m]['idx'] for m in tr])
        model = search.fit_chain(c, det, search.observer(c['jd'][det]))
        if model['bound'] and model['chi2_dof'] < chi2_max:
            fits.append((model['chi2_dof'], tr, model))
    fits.sort(key=lambda f: f[0])
    tree = cKDTree(P)
    used, out = set(), []
    for _, tr, model in fits:
        if used & set(tr):
            continue
        mem = set(tr)
        for _ in range(3):                              # grow through predicted tracklets
            near = [k for k in tree.query_ball_point(P[min(mem)], 3.0 * np.pi / 180)
                    if k not in mem and k not in used and night[k] not in {night[m] for m in mem}
                    and abs(tt[k] - tt[list(mem)].mean()) < 20]
            if not near:
                break
            pr = search.predict(model, tt[near], search.observer(tt[near]))
            err = np.linalg.norm(np.cross(pr, P[near]), axis=1) / ARC
            add = {k for k, e in zip(near, err) if e < 3.0}
            if not add:
                break
            det = np.concatenate([T[m]['idx'] for m in sorted(mem | add)])
            m2 = search.fit_chain(c, det, search.observer(c['jd'][det]))
            if not (m2['bound'] and m2['chi2_dof'] < chi2_max):
                break
            mem |= add; model = m2
        det = np.concatenate([T[m]['idx'] for m in sorted(mem)])
        det, model = search.prune(c, det)
        used |= mem
        out.append((sorted(mem), det, model))
    return out


def describe(c, det, model):
    nights = sorted({int(np.floor(j - 2400000.5 - 0.6)) for j in c['jd'][det]})
    U = search.unit(c['ra'][det], c['dec'][det])
    jd = c['jd'][det]; k = np.argsort(jd)
    rate = np.arccos(np.clip(U[k[0]] @ U[k[-1]], -1, 1)) / ARC / max(np.ptp(jd), 1e-9)
    ra, dec = search.radec(U.mean(0))
    good = len(nights) >= 3 and len(det) >= 9 and model['bound'] and model['chi2_dof'] < 4
    return dict(quality='high' if good else 'low', nights=[str(n) for n in nights], detections=int(len(det)),
                ra=round(ra, 5), dec=round(dec, 5), rate_arcsec_day=round(float(rate), 1),
                mag=round(float(np.nanmedian(c['magpsf'][det])), 2), best_au=round(model['d'], 3),
                d_range_au=[round(x, 3) for x in model['d_range']] if model['d_range'] else None,
                chi2_dof=round(model['chi2_dof'], 2), rms_arcsec=round(model['rms'], 3),
                objectIds=sorted(set(c['objectId'][det]))[:40])


def main():
    regions = [a for a in sys.argv[1:] if a in 'SXCE'] or ['S', 'X', 'C', 'E']
    cands = []
    for region in regions:
        c = decam.load(pattern=f'{region}_*.npz')
        for tag, s in decam.seasons(c):
            t0 = time.time()
            T = tracklets(s)
            L = links(T)
            ch = chains(s, T, L)
            rep = [describe(s, det, model) for _, det, model in ch]
            good = [dict(season=f'{region}:{tag}', **r) for r in rep if r['quality'] == 'high']
            cands += good
            json.dump(dict(candidates=cands), open(HERE / 'mba_candidates.json', 'w'), indent=1)
            print(json.dumps(dict(season=f'{region}:{tag}', tracklets=len(T), links=len(L), chains=len(ch), high=len(good),
                                  seconds=round(time.time() - t0, 1))), flush=True)
        del c


if __name__ == '__main__':
    main()
