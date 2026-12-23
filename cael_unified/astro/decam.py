"""Run the distant-planet search on DECam data (NSC DR2, DES SN deep fields), one observing season at a time,
with an injection-recovery test at DECam depth.
usage: python decam.py stats            (data summary only)
       python decam.py [N_inject=200]   (search + injection per season; writes decam_results.json)"""
import json
import sys
import time
from pathlib import Path

import numpy as np

from . import inject
from . import search

search.SITE = search.CTIO
search.MIN_SPAN_H = 0.1
from .paths import DATA as HERE
FID = {'u': 0, 'g': 1, 'r': 2, 'i': 3, 'z': 4, 'Y': 5, 'VR': 6}
rng = np.random.default_rng(11)


def load(folder=HERE / 'nsc', pattern='*.npz'):
    parts = [dict(np.load(f, allow_pickle=False)) for f in sorted(Path(folder).glob(pattern))]
    parts = [p for p in parts if len(p.get('ra', [])) and 'measid' in p]
    z = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
    _, first = np.unique(z['measid'], return_index=True)           # tiles overlap at edges
    z = {k: v[first] for k, v in z.items()}
    ok = np.isfinite(z['mag_auto']) & (z['mag_auto'] < 30) & (z['magerr_auto'] < 0.3) & (z['flags'] == 0)
    z = {k: v[ok] for k, v in z.items()}
    n = len(z['ra'])
    c = dict(jd=z['mjd'] + 2400000.5, ra=z['ra'], dec=z['dec'], magpsf=z['mag_auto'].astype(float),
             sigmapsf=z['magerr_auto'].astype(float), fid=np.array([FID.get(str(f), 7) for f in z['filter']], float),
             poserr=np.hypot(z['raerr'], z['decerr']) / np.sqrt(2), fwhm=z['fwhm'].astype(float),
             objectId=z['objectid'].astype(str), ssnamenr=np.full(n, '', dtype='<U1'))
    c['night'] = np.floor(z['mjd'] - 0.6).astype(int).astype(str)     # CTIO local night (boundary ~10:30 local)
    # per-exposure 5-sigma depth: median mag of detections with error 0.15-0.25
    exp, inv = np.unique(z['exposure'], return_inverse=True)
    del z
    lim = np.full(len(exp), np.nan)
    sel = (c['sigmapsf'] > 0.15) & (c['sigmapsf'] < 0.25)
    order = np.argsort(inv[sel], kind='stable')
    g, m = inv[sel][order], c['magpsf'][sel][order]
    cuts = np.flatnonzero(np.diff(g)) + 1
    for gi, mi in zip(np.split(g, cuts), np.split(m, cuts)):
        if len(gi):
            lim[gi[0]] = np.median(mi)
    c['diffmaglim'] = np.where(np.isfinite(lim[inv]), lim[inv], np.nanpercentile(c['magpsf'], 95))
    return c


def seasons(c, gap=60):
    nt = np.unique(c['night'].astype(int))
    cuts = np.flatnonzero(np.diff(nt) > gap) + 1
    for block in np.split(nt, cuts):
        m = np.isin(c['night'].astype(int), block)
        yield f'{block[0]}-{block[-1]}', {k: v[m] for k, v in c.items()}


# ------------------------------------------------------------------ injection at DECam depth
def sig_mag(mag, lim):
    return float(np.clip(0.2 * 10 ** (0.4 * (mag - lim)), 0.01, 0.3))


def exposures(c):
    """One row per exposure: time, pointing centre, depth, night, filter."""
    ejd, inv = np.unique(np.round(c['jd'], 5), return_inverse=True)
    xyz = search.unit(c['ra'], c['dec'])
    cen = np.zeros((len(ejd), 3))
    np.add.at(cen, inv, xyz)
    cen /= np.linalg.norm(cen, axis=1, keepdims=True)
    first = np.zeros(len(ejd), int)
    first[inv[::-1]] = np.arange(len(inv))[::-1]
    return dict(jd=ejd, cen=cen, lim=c['diffmaglim'][first], night=c['night'][first], fid=c['fid'][first],
                O=search.observer(ejd))


def observe(c, B, fov_deg=1.0, fill=0.9):
    """A body is seen in an exposure when it lies within fov_deg of the pointing centre, is brighter than the
    exposure's depth, and does not fall in a chip gap (probability 1 - fill)."""
    E = exposures(c)
    rows = []
    for k, b in enumerate(B):
        L = b['P0'] + b['V'] * (E['jd'] - b['jd0'])[:, None] - E['O']
        L /= np.linalg.norm(L, axis=1, keepdims=True)
        seen = (np.einsum('ij,ij->i', L, E['cen']) > np.cos(np.radians(fov_deg))) & (b['mag'] < E['lim'])             & (rng.random(len(L)) < fill)
        for e in np.flatnonzero(seen):
            s = sig_mag(b['mag'], E['lim'][e])
            pe = float(np.hypot(0.03, 0.6 * 1.0 * s / 1.0857))
            l = L[e] + rng.normal(0, pe * search.ARC, 3); l /= np.linalg.norm(l)
            ra, dec = search.radec(l)
            rows.append((k, float(E['jd'][e]), ra, dec, b['mag'], s, pe, E['night'][e], E['fid'][e]))
    return rows


def add(c, rows):
    n = len(rows)
    extra = {k: (np.full(n, np.nan) if v.dtype.kind == 'f' else np.zeros(n, v.dtype)) for k, v in c.items()}
    extra['objectId'] = np.array([f'INJ{r[0]:05d}' for r in rows]) if n else np.zeros(0, str)
    extra['night'] = np.array([r[7] for r in rows]) if n else np.zeros(0, str)
    for i, (k, jd, ra, dec, mag, s, pe, night, fid) in enumerate(rows):
        extra['jd'][i], extra['ra'][i], extra['dec'][i] = jd, ra, dec
        extra['magpsf'][i], extra['sigmapsf'][i], extra['poserr'][i] = mag + rng.normal(0, s), s, pe
        extra['fid'][i], extra['fwhm'][i] = fid, 4.0
    return {k: np.concatenate([c[k], extra[k].astype(c[k].dtype) if c[k].dtype.kind in 'U' else extra[k]]) for k in c}


def score(B, rows, rep):
    per_night = {}
    for k, jd, ra, dec, mag, sig, pe, night, fid in rows:
        per_night.setdefault((k, night), []).append(jd)
    pair_nights = {}
    for (k, _n), js in per_night.items():
        if len(js) >= 2 and (max(js) - min(js)) * 24 >= search.MIN_SPAN_H:
            pair_nights[k] = pair_nights.get(k, 0) + 1
    findable = [k for k, v in pair_nights.items() if v >= 3]
    found = {}
    for r in rep:
        inj = [i for i in r['objectIds'] if i.startswith('INJ')]
        if r['quality'] == 'high' and inj and all(i == inj[0] for i in inj) and len(inj) == len(r['objectIds']):
            found[int(inj[0][3:])] = r
    rec = [k for k in findable if k in found]
    return dict(findable=len(findable), recovered=len(rec),
                derr=[abs(found[k]['best_au'] - B[k]['d']) / B[k]['d'] for k in rec],
                inrange=[bool(found[k]['d_range_au']) and found[k]['d_range_au'][0] <= B[k]['d'] <= found[k]['d_range_au'][1] for k in rec],
                mags_found=[B[k]['mag'] for k in rec], d_found=[B[k]['d'] for k in rec],
                impure=sum(1 for r in rep if r['quality'] == 'high' and any(i.startswith('INJ') for i in r['objectIds'])
                           and not all(i == r['objectIds'][0] for i in r['objectIds'])))


def main():
    n_inj = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 200
    out, cands, tot = [], [], dict(findable=0, recovered=0, derr=[], inrange=[], impure=0, false_unknown_high=0)
    regions = [a for a in sys.argv[1:] if a in ('S', 'X', 'C', 'E')] or ['S', 'X', 'C', 'E']
    for region in regions:
        c = load(pattern=f'{region}_*.npz')
        print(f"field {region}: {len(c['jd'])} detections, {len(np.unique(c['night']))} nights, "
              f"median depth {np.nanmedian(c['diffmaglim']):.2f}", flush=True)
        if 'stats' in sys.argv:
            for tag, s in seasons(c):
                print(' ', tag, len(s['jd']), 'det', len(np.unique(s['night'])), 'nights', f"depth {np.nanmedian(s['diffmaglim']):.2f}")
            continue
        run_field(region, c, n_inj, out, cands, tot)
        del c
    if 'stats' in sys.argv or 'real' in sys.argv:
        return
    finish(out, cands, tot)


def run_field(region, c, n_inj, out, cands, tot):
    for tag, s in seasons(c):
        tag = f'{region}:{tag}'
        if len(np.unique(s['night'])) < 3:
            continue
        t0 = time.time()
        summary, rep = search.run(s, verbose=False)
        real = [r for r in rep if r['quality'] == 'high' or (r['chi2_dof'] < 4 and len(r['nights']) >= 3 and r['detections'] >= 5
                                                           and r['d_range_au'] is not None)]
        for r in real:
            r['tier'] = 'high' if r['quality'] == 'high' else 'fair'
        cands += [dict(season=tag, **r) for r in real]
        json.dump(dict(candidates=cands), open(HERE / 'decam_candidates.json', 'w'), indent=1)
        if 'real' in sys.argv:
            print(json.dumps(dict(season=tag, detections=summary['clean_new_detections'], tracklets=summary['tracklets'],
                                  real_high=len(real), seconds=round(time.time() - t0, 1))), flush=True)
            continue
        B = inject.bodies(s, n_inj)
        for b in B:
            b['mag'] = float(rng.uniform(20.0, 24.5))
        rows = observe(s, B)
        _, rep2 = search.run(add(s, rows), verbose=False)
        sc = score(B, rows, rep2)
        tot['false_unknown_high'] += sum(1 for r in rep2 if r['quality'] == 'high' and not any(i.startswith('INJ') for i in r['objectIds'])) - len(real)
        for k in ('findable', 'recovered', 'impure'):
            tot[k] += sc[k]
        tot['derr'] += sc['derr']; tot['inrange'] += sc['inrange']
        line = dict(season=tag, detections=summary['clean_new_detections'], tracklets=summary['tracklets'],
                    real_high=len(real), findable=sc['findable'], recovered=sc['recovered'],
                    faintest_found=round(max(sc['mags_found']), 2) if sc['mags_found'] else None,
                    seconds=round(time.time() - t0, 1))
        out.append(line)
        print(json.dumps(line), flush=True)
        json.dump(dict(seasons=out, partial=True), open(HERE / 'decam_progress.json', 'w'), indent=1)


def finish(out, cands, tot):
    d = tot.pop('derr'); ir = tot.pop('inrange')
    tot.update(completeness=round(tot['recovered'] / max(1, tot['findable']), 3),
               median_distance_error=round(float(np.median(d)), 4) if d else None,
               p90_distance_error=round(float(np.percentile(d, 90)), 4) if d else None,
               true_distance_in_range=round(float(np.mean(ir)), 3) if ir else None)
    print(json.dumps(tot, indent=1))
    for r in cands:
        print('HIGH', r['season'], f"n={r['detections']} nights={len(r['nights'])} rate={r['rate_arcsec_day']}\"/d mag={r['mag']} "
              f"d={r['best_au']} AU {r['d_range_au']} chi2/dof={r['chi2_dof']} RA={r['ra']} Dec={r['dec']}")
    json.dump(dict(seasons=out, injection=tot, candidates=cands), open(HERE / 'decam_results.json', 'w'), indent=1)


if __name__ == '__main__':
    main()
