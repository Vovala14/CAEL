"""False-positive test for the asteroid linker: rotate each night's detections by a random angle about the field
centre (kills real objects, keeps density and motion statistics), relink, count chains passing the quality cut.
usage: python scramble_test.py S 5"""
import json
import sys

import numpy as np

from . import decam
from . import mba
from . import search

region, si = sys.argv[1], int(sys.argv[2])
c = decam.load(pattern=f'{region}_*.npz')
tag, s = list(decam.seasons(c))[si]
rng = np.random.default_rng(5)
xyz = search.unit(s['ra'], s['dec'])
cen = xyz.mean(0); cen /= np.linalg.norm(cen)
nights = np.floor(s['jd'] - 2400000.5 - 0.6).astype(int)
for n in np.unique(nights):
    m = nights == n
    th = rng.uniform(0.3, 2 * np.pi - 0.3)                    # random rotation about the field centre
    k = cen
    v = xyz[m]
    v = v * np.cos(th) + np.cross(k, v) * np.sin(th) + np.outer(v @ k, k) * (1 - np.cos(th))
    xyz[m] = v
ra, dec = np.array([search.radec(v) for v in xyz]).T
s2 = dict(s); s2['ra'], s2['dec'] = ra, dec
res = {}
for name, data in (('real', s), ('scrambled', s2)):
    T = mba.tracklets(data); L = mba.links(T, dmax=8.0); ch = mba.chains(data, T, L)
    rep = [mba.describe(data, d, m) for _, d, m in ch]
    hi = [r for r in rep if r['quality'] == 'high']
    res[name] = dict(tracklets=len(T), links=len(L), chains=len(ch), high=len(hi),
                     high_3n=sum(len(r['nights']) == 3 for r in hi), high_4plus=sum(len(r['nights']) >= 4 for r in hi),
                     chi2=[r['chi2_dof'] for r in hi])
    print(name, {k: v for k, v in res[name].items() if k != 'chi2'}, flush=True)
json.dump(res, open(f'scramble_{region}_{si}.json', 'w'), indent=1)
