"""Injection-recovery: add synthetic distant planets to the REAL detection lists and measure what the search finds.

A synthetic body is "observed" in a real exposure when that exposure (same jd) has a real clean detection within
0.35 deg of the body (a proxy for the CCD footprint) and the body is brighter than that exposure's diffmaglim.
Positions get 0.2" Gaussian noise.  usage: python inject.py [N=300] [synthetic]  ('synthetic' = fake background)"""
import json
import sys

import numpy as np

from . import search

rng = np.random.default_rng(7)


def sig_mag(mag):
    """ZTF-like PSF magnitude error at a given brightness (limit ~20.5)."""
    return float(np.clip(0.02 * 10 ** (0.4 * (mag - 17.5)), 0.02, 0.3))


def pos_err(mag):
    """Astrometric error consistent with search.pos_sigma for FWHM 2.2 px."""
    return float(np.hypot(0.07, 0.6 * 2.2 * sig_mag(mag) / 1.0857))


def bodies(c, n):
    """Random bodies at 80-800 AU placed where ZTF looked, on bound orbits with random direction."""
    pick = rng.choice(len(c['jd']), n)
    out = []
    for p in pick:
        d = float(np.exp(rng.uniform(np.log(80), np.log(800))))
        u0 = search.unit(c['ra'][p] + rng.normal(0, 0.3), c['dec'][p] + rng.normal(0, 0.3))
        jd0 = float(np.median(c['jd']))
        O0 = search.observer(jd0)[0]
        P0 = O0 + d * u0
        r = np.linalg.norm(P0)
        speed = rng.uniform(0.3, 1.0) * 42.1 / np.sqrt(r) * 0.71       # 0.2-0.7 x escape speed
        dirn = rng.normal(size=3); dirn -= (dirn @ u0) * u0; dirn /= np.linalg.norm(dirn)
        V = dirn * speed * 86400 / search.AU_KM
        out.append(dict(d=d, P0=P0, V=V, jd0=jd0, mag=float(rng.uniform(17.5, 20.5))))
    return out


def observe(c, B):
    exp_jd, first = np.unique(np.round(c['jd'], 5), return_index=True)
    tree = search.cKDTree(search.unit(c['ra'], c['dec']))
    rows = []
    for k, b in enumerate(B):
        # exposures near the body's sky position (any time)
        u0 = (b['P0'] - search.observer(b['jd0'])[0]); u0 /= np.linalg.norm(u0)
        near = tree.query_ball_point(u0, np.radians(0.6))
        if not near:
            continue
        jds = np.unique(np.round(c['jd'][near], 5))
        O = search.observer(jds)
        L = b['P0'] + b['V'] * (jds - b['jd0'])[:, None] - O
        L /= np.linalg.norm(L, axis=1, keepdims=True)
        for jd, l in zip(jds, L):
            idx = [i for i in tree.query_ball_point(l, np.radians(0.35)) if abs(c['jd'][i] - jd) < 2e-5]
            if not idx or b['mag'] > np.nanmedian(c['diffmaglim'][idx]):
                continue
            l = l + rng.normal(0, pos_err(b['mag']) * search.ARC, 3); l /= np.linalg.norm(l)
            ra, dec = search.radec(l)
            rows.append((k, jd, ra, dec, b['mag']))
    return rows


def add(c, rows):
    n = len(rows)
    extra = {k: np.full(n, np.nan) if v.dtype.kind == 'f' else np.zeros(n, v.dtype) for k, v in c.items()}
    for i, (k, jd, ra, dec, mag) in enumerate(rows):
        extra['jd'][i], extra['ra'][i], extra['dec'][i], extra['magpsf'][i] = jd, ra, dec, mag + rng.normal(0, 0.08)
        extra['jdstarthist'][i] = jd
        extra['rb'][i], extra['drb'][i], extra['nbad'][i], extra['fwhm'][i], extra['elong'][i] = 0.8, 0.99, 0, 2.2, 1.1
        extra['distnr'][i], extra['fid'][i], extra['sigmapsf'][i] = -999, 2, sig_mag(mag)
        extra['positive'][i] = True
        extra['objectId'][i] = f'INJ{k:05d}'
        extra['ssnamenr'][i] = ''
        extra['night'][i] = c['night'][np.argmin(np.abs(c['jd'] - jd))]
    return {k: np.concatenate([c[k], extra[k]]) for k in c}


def fake_background(n_nights=8, per_night=40000):
    """Random 'bogus' new detections on a few nights, in the alert format, for testing without data."""
    cols = {}
    jd_nights = 2461346.7 + np.arange(n_nights)
    rows = n_nights * per_night
    ra = rng.uniform(0, 90, rows); dec = rng.uniform(-10, 40, rows)
    jd = np.repeat(jd_nights, per_night) + rng.uniform(0, 0.3, rows)
    # exposures: round to make shared jds
    jd = np.round(jd * 2000) / 2000
    cols.update(jd=jd, ra=ra, dec=dec, magpsf=rng.uniform(17, 20.8, rows), sigmapsf=np.full(rows, 0.1), fid=np.full(rows, 2.0),
                rb=rng.uniform(0.3, 1, rows), drb=rng.uniform(0.5, 1, rows), ndethist=np.ones(rows), jdstarthist=jd,
                ssdistnr=np.full(rows, -999.0), ssmagnr=np.full(rows, np.nan), distpsnr1=np.full(rows, 10.0), sgscore1=np.zeros(rows),
                nbad=np.zeros(rows), fwhm=np.full(rows, 2.2), elong=np.full(rows, 1.1), field=np.zeros(rows), rcid=np.zeros(rows),
                programid=np.ones(rows), distnr=np.full(rows, -999.0), magnr=np.full(rows, np.nan), diffmaglim=np.full(rows, 20.8))
    cols['positive'] = np.ones(rows, bool)
    cols['ssnamenr'] = np.array([''] * rows)
    cols['objectId'] = np.array([f'ZTF{i}' for i in range(rows)])
    cols['night'] = np.array([str(int(np.floor(j - 0.5))) for j in jd])
    return cols


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 300
    c = fake_background() if 'synthetic' in sys.argv else search.load()
    clean = search.clean(c)
    B = bodies(clean, n)
    rows = observe(clean, B)
    c2 = add(c, rows)
    summary, rep = search.run(c2)
    seen = {}
    for k, *_ in rows:
        seen[k] = seen.get(k, 0) + 1
    # findable = what the method needs: >= 3 nights each with >= 2 looks spread over >= 15 min
    per_night = {}
    for k, jd, *_ in rows:
        per_night.setdefault((k, int(np.floor(jd - 0.5))), []).append(jd)
    pair_nights = {}
    for (k, _night), js in per_night.items():
        if len(js) >= 2 and (max(js) - min(js)) * 24 >= 0.25:
            pair_nights[k] = pair_nights.get(k, 0) + 1
    findable = [k for k, v in pair_nights.items() if v >= 3]
    found = {}
    for r in rep:
        inj = [i for i in r['objectIds'] if i.startswith('INJ')]
        if r['quality'] == 'high' and inj and all(i == inj[0] for i in inj) and len(inj) == len(r['objectIds']):
            found[int(inj[0][3:])] = r
    impure = sum(1 for r in rep if r['quality'] == 'high' and any(i.startswith('INJ') for i in r['objectIds'])
                 and not all(i.startswith('INJ') and i == r['objectIds'][0] for i in r['objectIds']))
    rec = [k for k in findable if k in found]
    derr = [abs(found[k]['best_au'] - B[k]['d']) / B[k]['d'] for k in rec]
    derr_map = [abs(found[k]['map_au'] - B[k]['d']) / B[k]['d'] for k in rec]
    inrange = [bool(found[k]['d_range_au']) and found[k]['d_range_au'][0] <= B[k]['d'] <= found[k]['d_range_au'][1] for k in rec]
    out = dict(injected=n, observed_at_all=len(seen), findable_3_nights_6_det=len(findable), recovered=len(rec),
               completeness=round(len(rec) / max(1, len(findable)), 3), impure_chains=impure,
               median_distance_error=round(float(np.median(derr)), 4) if derr else None,
               p90_distance_error=round(float(np.percentile(derr, 90)), 4) if derr else None,
               median_distance_error_map=round(float(np.median(derr_map)), 4) if derr else None,
               seconds=summary['seconds'],
               true_distance_in_range=round(float(np.mean(inrange)), 3) if inrange else None,
               false_unknown_high=sum(1 for r in rep if r['quality'] == 'high' and not r['known']
                                      and not any(i.startswith('INJ') for i in r['objectIds'])))
    print(json.dumps(out, indent=1))
    json.dump(out, open(search.HERE / ('inject_synthetic.json' if 'synthetic' in sys.argv else 'inject_real.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
