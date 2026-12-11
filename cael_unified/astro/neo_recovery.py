"""Where does the pipeline lose known NEOs? For one season: known near-Earth asteroids (SkyBoT, V < vmax) are followed
through each stage - tracklet (same night), link (trapezoid test between nights), chain (orbit fit) - and the stage
that drops each one is reported. usage: python -m cael_unified.astro.neo_recovery S_57985-58145 [neo_known.json]"""
import json
import sys

import numpy as np

from . import mba, search
from .paths import DATA


def _hms(s):
    h, m, x = (float(v) for v in str(s).split())
    return 15 * (h + m / 60 + x / 3600)


def _dms(s):
    s = str(s).strip(); sg = -1 if s.startswith('-') else 1
    d, m, x = (abs(float(v)) for v in s.split())
    return sg * (d + m / 60 + x / 3600)


def main(argv):
    key = argv[0]
    known = json.load(open(argv[1] if len(argv) > 1 else DATA / 'neo_known_S57985.json'))
    vmax = float(argv[2]) if len(argv) > 2 else 24.0
    z = np.load(DATA / 'seasons' / f'{key}.npz'); s = {k: z[k] for k in z.files}
    T = mba.tracklets(s)
    L = mba.links(T, dmax=8.0)
    ch = mba.chains(s, T, L)
    tt = np.array([x['t'] for x in T]) - 2400000.5
    tp = np.array([x['p'] for x in T])
    tv = np.array([x['v'] for x in T]) / search.ARC / 24            # "/h vector (unit-vector tangent units)
    in_chain = {}
    for ci, (_, det, m) in enumerate(ch):
        for k, x in enumerate(T):
            if set(x['idx']) & set(det.tolist()):
                in_chain[k] = ci
    linked = {a for a, b in L} | {b for a, b in L}
    rep = {}
    for o in known:
        try:
            V = float(o['V'])
        except (TypeError, ValueError):
            continue
        if V > vmax:
            continue
        ra, dec = _hms(o['ra']), _dms(o['dec'])
        rra, rde = float(o['rate'][0]), float(o['rate'][1])           # "/h
        # predicted position at each tracklet's time on that night
        on = np.flatnonzero(np.abs(tt - o['mjd']) < 0.6)
        best = None
        for k in on:
            dt_h = (tt[k] - o['mjd']) * 24
            pra = ra + rra * dt_h / 3600 / np.cos(np.radians(dec)); pde = dec + rde * dt_h / 3600
            u = search.unit(pra, pde)
            sep = np.degrees(np.arccos(np.clip(u @ tp[k], -1, 1))) * 3600
            if sep < 20 and (best is None or sep < best[1]):
                best = (int(k), float(sep))
        r = rep.setdefault(o['name'], dict(V=V, rate=round(float(np.hypot(rra, rde)), 1), nights=0, tracklets=0, linked=0, chains=set()))
        r['nights'] += 1
        if best:
            r['tracklets'] += 1
            if best[0] in linked:
                r['linked'] += 1
            if best[0] in in_chain:
                r['chains'].add(in_chain[best[0]])
    print(f'{key}: {len(T)} tracklets, {len(L)} links, {len(ch)} chains')
    print(f"{'object':12s} {'V':>5s} {'rate':>6s} nights tracklets linked chain")
    stage = {'no tracklet': 0, 'tracklet, no link': 0, 'linked, no chain': 0, 'chained': 0, 'one night only': 0}
    for n, r in sorted(rep.items(), key=lambda kv: kv[1]['V']):
        print(f"{n:12s} {r['V']:5.1f} {r['rate']:6.1f} {r['nights']:6d} {r['tracklets']:9d} {r['linked']:6d} {('yes' if r['chains'] else 'no'):>5s}")
        if r['nights'] < 2:
            stage['one night only'] += 1
        elif r['chains']:
            stage['chained'] += 1
        elif r['linked']:
            stage['linked, no chain'] += 1
        elif r['tracklets']:
            stage['tracklet, no link'] += 1
        else:
            stage['no tracklet'] += 1
    print('summary (objects):', stage)
    json.dump({n: dict(r, chains=sorted(r['chains'])) for n, r in rep.items()}, open(DATA / f'neo_recovery_{key}.json', 'w'), indent=1)


if __name__ == '__main__':
    main(sys.argv[1:])
