"""Check DECam candidates against known solar-system objects (JPL sb_ident, observer W84 = DECam at CTIO).
For each candidate: look up its NSC detections (exact time and position), ask JPL what is there, compare distance.
usage: python check_known.py   (reads decam_results.json, writes decam_known.json)"""
import io
import csv
import json
import urllib.parse
import urllib.request
from pathlib import Path

from .paths import DATA as HERE
TAP = 'https://datalab.noirlab.edu/tap/sync'
SBI = 'https://ssd-api.jpl.nasa.gov/sb_ident.api'


def get(url, data=None):
    req = urllib.request.Request(url, data=data, headers={'User-Agent': 'research-script'})
    return urllib.request.urlopen(req, timeout=300).read()


def nsc_first(ids, region):
    """Time and position of the candidate's detections, from the local NSC tiles of its field."""
    import numpy as np
    want, out = set(ids), []
    for f in sorted((HERE / 'nsc').glob(f'{region}_*.npz')):
        z = np.load(f, allow_pickle=False)
        if 'objectid' not in z or not len(z['objectid']):
            continue
        m = np.isin(z['objectid'].astype(str), list(want))
        out += list(zip(z['mjd'][m], z['ra'][m], z['dec'][m]))
    return sorted(out)


SKYBOT = 'https://ssp.imcce.fr/webservices/skybot/api/conesearch.php'


def ident(mjd, ra, dec, radius_deg=0.02):
    """Known solar-system objects within radius of (ra, dec) at mjd, seen from DECam (W84), via IMCCE SkyBoT."""
    p = {'-ep': f'{mjd + 2400000.5:.6f}', '-ra': ra, '-dec': dec, '-rd': radius_deg, '-mime': 'text',
         '-output': 'basic', '-loc': 'W84', '-filter': 0, '-objFilter': 111}
    lines = get(SKYBOT + '?' + urllib.parse.urlencode(p)).decode(errors='replace').splitlines()
    head = next((l for l in lines if l.startswith('# Num')), None)
    if not head:
        return []
    cols = [x.strip() for x in head[2:].split('|')]
    return [dict(zip(cols, [x.strip() for x in l.split('|')])) for l in lines if l and not l.startswith('#')]


def main():
    res = json.load(open(HERE / 'decam_candidates.json'))
    out = []
    for c in res['candidates']:
        ids = [i for i in c['objectIds'] if not i.startswith('INJ')]
        dets = nsc_first(ids, c['season'].split(':')[0])
        if not dets:
            out.append(dict(season=c['season'], status='no NSC rows')); continue
        mjd, ra, dec = dets[0]
        known = ident(mjd, ra, dec)
        if not known:                       # second look: last detection, wider radius
            known = ident(*dets[-1], radius_deg=0.05)
        known.sort(key=lambda k: float(k.get('d(arcsec)', 1e9)))
        best = known[0] if known else None
        out.append(dict(season=c['season'], fit_au=c['best_au'], d_range=c['d_range_au'], mag=c['mag'], nights=len(c['nights']),
                        detections=c['detections'], tier=c.get('tier', 'high'), last=dets[-1], first_mjd=mjd, ra=ra, dec=dec, known=best))
        print(c.get('tier', 'high').upper(), c['season'], f"fit {c['best_au']} AU {c['d_range_au']} mag {c['mag']} nights {len(c['nights'])} ->",
              f"{best['Num']} {best['Name']} ({best['Class']}) sep {best['d(arcsec)']}\" Dg {best['Dg(ua)']} AU" if best else 'NOTHING KNOWN',
              flush=True)
    json.dump(out, open(HERE / 'decam_known.json', 'w'), indent=1)


if __name__ == '__main__':
    main()
