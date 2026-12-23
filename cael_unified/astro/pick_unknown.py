"""Strict vetting of unmatched asteroid chains: SkyBoT 5' cone on every night, compare rate (and brightness) with
each nearby known object; a chain is UNKNOWN only if no known object matches on any night.
usage: python pick_unknown.py S 5 [top=12]   -> unknown_<region>_<idx>.json (ranked, with all detections)"""
import json
import sys

import numpy as np

from . import check_known as ck
from . import decam
from . import mba

region, si = sys.argv[1], int(sys.argv[2])
top = int(sys.argv[3]) if len(sys.argv) > 3 else 12
c = decam.load(pattern=f'{region}_*.npz')
tag, s = list(decam.seasons(c))[si]
T = mba.tracklets(s); L = mba.links(T, dmax=8.0); ch = mba.chains(s, T, L)
cands = []
for g, det, m in ch:
    r = mba.describe(s, det, m)
    if r['quality'] != 'high':
        continue
    q = det[np.argsort(s['jd'][det])][len(det) // 2]
    if ck.ident(s['jd'][q] - 2400000.5, s['ra'][q], s['dec'][q], 0.02):
        continue                                     # known within 72"
    cands.append((len(r['nights']), r['detections'], -r['chi2_dof'], r, det))
cands.sort(key=lambda x: x[:3], reverse=True)
out = []
for nn, nd, _, r, det in cands[:top]:
    jd = s['jd'][det]; nights = np.floor(jd - 2400000.5 - 0.6).astype(int)
    per, matched = [], False
    for n in np.unique(nights):
        k = det[nights == n]; k = k[np.argsort(s['jd'][k])]
        dt_h = max((s['jd'][k[-1]] - s['jd'][k[0]]) * 24, 1e-6)
        dra = (s['ra'][k[-1]] - s['ra'][k[0]]) * np.cos(np.radians(s['dec'][k[0]])) * 3600 / dt_h
        ddec = (s['dec'][k[-1]] - s['dec'][k[0]]) * 3600 / dt_h
        mid = k[len(k) // 2]
        kn = ck.ident(s['jd'][mid] - 2400000.5, s['ra'][mid], s['dec'][mid], 5 / 60)
        close = []
        for x in kn:
            rd = float(np.hypot(float(x['dRA(arcsec/h)']) - dra, float(x['dDEC(arcsec/h)']) - ddec))
            close.append((round(float(x['d(arcsec)']), 1), round(rd, 1), x['Name'], x['Mv']))
            if rd < 6 and float(x['d(arcsec)']) < 300:
                matched = True
        per.append(dict(mjd=round(float(s['jd'][mid] - 2400000.5), 5), ra=round(float(s['ra'][mid]), 6), dec=round(float(s['dec'][mid]), 6),
                        n=len(k), mag=round(float(np.nanmedian(s['magpsf'][k])), 2), rate_arcsec_h=[round(dra, 2), round(ddec, 2)],
                        known_within_5arcmin=sorted(close)[:3]))
    rows = [dict(mjd=round(float(s['jd'][i] - 2400000.5), 6), ra=round(float(s['ra'][i]), 6), dec=round(float(s['dec'][i]), 6),
                 mag=round(float(s['magpsf'][i]), 2), filt='ugrizYV'[int(s['fid'][i])] if s['fid'][i] < 7 else '?',
                 exposure=None, nsc_object=str(s['objectId'][i])) for i in det[np.argsort(s['jd'][det])]]
    r.update(verdict='matched-wide' if matched else 'UNKNOWN', per_night=per, detection_rows=rows, season=f'{region}:{tag}')
    out.append(r)
    print(r['verdict'], len(r['nights']), 'nights', r['detections'], 'det, mag', r['mag'], 'd', r['best_au'], 'AU chi2', r['chi2_dof'], flush=True)
    for p in per:
        print('    MJD', p['mjd'], 'RA', p['ra'], 'Dec', p['dec'], 'n', p['n'], 'mag', p['mag'], 'rate', p['rate_arcsec_h'], '| known <5\':', p['known_within_5arcmin'])
json.dump(out, open(f'unknown_{region}_{si}.json', 'w'), indent=1)
