"""Fetch DECam detections in the DES supernova deep fields from the NOIRLab Source Catalog DR2 (public TAP, no login).
Only detections whose NSC object lives one night (deltamjd < 0.5): a slow mover makes a new object each night.
Writes nsc/<tile>.npz.  usage: python fetch_nsc.py [workers=4]"""
import io
import sys
import time
import urllib.parse
import urllib.request
from multiprocessing.pool import ThreadPool
from pathlib import Path

import csv

import numpy as np

from .paths import DATA
OUT = DATA / 'nsc'
TAP = 'https://datalab.noirlab.edu/tap/sync'
# DES SN deep-field regions (C, E, S, X), boxes covering the DECam footprints
REGIONS = {'C': (51.4, 55.6, -30.2, -26.0), 'E': (6.2, 11.2, -45.1, -41.9),
           'S': (40.0, 44.0, -2.1, 1.1), 'X': (33.2, 37.8, -7.6, -3.4)}
COLS = 'm.measid,m.objectid,m.ra,m.dec,m.mjd,m.mag_auto,m.magerr_auto,m.raerr,m.decerr,m.fwhm,m.flags,m.filter,m.exposure,o.ndet'


def tiles():
    for name, (r0, r1, d0, d1) in REGIONS.items():
        for ra in np.arange(r0, r1, 1.0):
            for dec in np.arange(d0, d1, 1.0):
                yield f'{name}_{ra:.1f}_{dec:+.1f}', (ra, min(ra + 1, r1), dec, min(dec + 1, d1))


def fetch(job):
    tag, (r0, r1, d0, d1) = job
    dst = OUT / f'{tag}.npz'
    if dst.exists():
        return tag, 'cached'
    q = (f'SELECT {COLS} FROM nsc_dr2.meas m JOIN nsc_dr2.object o ON m.objectid=o.id '
         f'WHERE o.ra BETWEEN {r0} AND {r1} AND o.dec BETWEEN {d0} AND {d1} AND o.deltamjd < 0.5 AND o.ndet <= 12')
    body = urllib.parse.urlencode(dict(REQUEST='doQuery', LANG='ADQL', FORMAT='csv', QUERY=q)).encode()
    err = ''
    for attempt in range(4):
        t0 = time.time()
        try:
            req = urllib.request.Request(TAP, data=body, headers={'User-Agent': 'research-script'})
            raw = urllib.request.urlopen(req, timeout=1800).read()
            if raw.lstrip().startswith(b'<'):
                raise RuntimeError(raw[:300].decode(errors='replace'))
            rows = list(csv.reader(io.TextIOWrapper(io.BytesIO(raw), encoding='utf-8')))
            head, rows = rows[0], rows[1:]
            out = {}
            for i, k in enumerate(head):
                col = [r[i] for r in rows]
                try:
                    out[k] = np.array([float(x) if x else np.nan for x in col])
                except ValueError:
                    out[k] = np.array(col)
            np.savez_compressed(dst, **out)
            return tag, f'{len(rows)} rows in {time.time() - t0:.0f} s'
        except Exception as e:
            err = f'{type(e).__name__}: {str(e)[:200]}'
            time.sleep(20 * (attempt + 1))
    return tag, 'FAILED ' + err


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    jobs = list(tiles())
    print(len(jobs), 'tiles', flush=True)
    with ThreadPool(int(sys.argv[1]) if len(sys.argv) > 1 else 4) as p:
        for tag, msg in p.imap_unordered(fetch, jobs):
            print(tag, msg, flush=True)
