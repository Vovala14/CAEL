"""Orbit-twin check: is the candidate a known object whose archival position is badly predicted?

Known objects with similar orbits (catalogs.orbit_twins, from MPCORB) and weak orbits (<= max_opp oppositions) get
exact JPL Horizons positions on every night of the candidate. Any that comes within `flag_deg` on a night is
reported, together with its offset and motion, for a human look. A twin is a MATCH when it is within 60" of the
candidate on every night.
usage: python -m cael_unified.astro.twins CANDIDATE.json [MPCORB.DAT.gz]"""
import json
import re
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from . import catalogs, orbit, vet
from .paths import DATA


def horizons_many(name, mjds, stn='W84', timeout=90):
    m = re.match(r'^\s*\(?(\d+)\)?\s*$', name) or re.match(r'^\s*\((\d+)\)', name)
    cmd = f"'{m.group(1)};'" if m else f"'DES={re.sub(r'[()]', '', name).strip()};'"
    q = urllib.parse.urlencode(dict(format='json', COMMAND=cmd, OBJ_DATA='NO', MAKE_EPHEM='YES', EPHEM_TYPE='OBSERVER',
                                    CENTER=f"'{stn}@399'", TLIST=' '.join(f"'{t + 2400000.5:.6f}'" for t in mjds),
                                    QUANTITIES="'1'", ANG_FORMAT='DEG', EXTRA_PREC='YES'))
    t = json.loads(urllib.request.urlopen(urllib.request.Request('https://ssd.jpl.nasa.gov/api/horizons.api?' + q,
                                                                 headers=catalogs.UA), timeout=timeout).read())['result']
    i, j = t.find('$$SOE'), t.find('$$EOE')
    if i < 0:
        raise RuntimeError(' '.join(t.split())[:200])
    rows = [l.split() for l in t[i + 5:j].strip().splitlines()]
    return [(float(r[-2]), float(r[-1])) for r in rows]


def check(rows, mpcorb, max_opp=3, flag_deg=1.0, stn='W84', say=print):
    fit = orbit.fit(vet.observations(rows, stn))
    tw = catalogs.orbit_twins(fit['elements'], mpcorb)
    weak = [t for t in tw if t['oppositions'].isdigit() and int(t['oppositions']) <= max_opp]
    nights = vet.per_night(rows)
    mj = [n['mjd'] for n in nights]
    say(f'  orbit twins: {len(tw)}; weak orbits (<= {max_opp} oppositions): {len(weak)}')

    def one(t):
        import time
        for k in range(6):
            try:
                time.sleep(0.5)
                return t, horizons_many(t['name'], mj, stn), None
            except Exception as e:
                err = f'{type(e).__name__} {str(e)[:100]}'
                if '503' in err or '502' in err or '504' in err or 'timed out' in err:
                    time.sleep(10 * (k + 1)); continue
                return t, None, err
        return t, None, err
    flagged, errors, matches = [], [], []
    with ThreadPoolExecutor(2) as ex:
        for t, pos, err in ex.map(one, weak):
            if err:
                errors.append((t['name'], err)); continue
            seps = [float(np.hypot((p[0] - n['ra']) * np.cos(np.radians(n['dec'])), p[1] - n['dec'])) for p, n in zip(pos, nights)]
            if min(seps) < flag_deg:
                flagged.append(dict(name=t['name'], oppositions=t['oppositions'], arc=t['arc'], sep_deg=[round(s, 4) for s in seps]))
            if max(seps) < 60 / 3600:
                matches.append(t['name'])
    # tight element match, whatever the predicted position: a short-arc known object can be predicted far off (2020 RP175)
    el = fit['elements']
    close_all = [t['name'] for t in tw if abs(t['a'] - el['a']) < 0.03 and abs(t['e'] - el['e']) < 0.02 and abs(t['i'] - el['i']) < 0.3
                 and abs((t['Om'] - el['Om'] + 180) % 360 - 180) < 1.0]
    # a similar orbit is the same object only if it was also near us on our nights: family siblings sit elsewhere on the
    # same kind of orbit (CAELU02's look-alikes were 25-171 deg away); 2020 RP175 was 0.14 deg away
    close = []
    for name in close_all:
        try:
            pos = horizons_many(name, mj, stn)
            off = min(float(np.degrees(np.arccos(np.clip(np.sin(np.radians(p[1])) * np.sin(np.radians(n['dec'])) + np.cos(np.radians(p[1]))
                      * np.cos(np.radians(n['dec'])) * np.cos(np.radians(p[0] - n['ra'])), -1, 1)))) for p, n in zip(pos, nights))
            if off < 5.0:
                close.append(f'{name} ({off:.2f} deg)')
        except Exception as e:
            errors.append((name, f'{type(e).__name__} {str(e)[:100]}'))
    say(f'  within {flag_deg} deg on some night: {flagged or "none"}')
    say(f'  near-identical orbits (a, e, i, node): {close_all or "none"}; of those within 5 deg on our nights: {close or "none"}')
    say(f'  MATCH (within 60" on every night): {matches or "none"}; Horizons errors: {len(errors)}')
    return dict(twins=len(tw), weak=len(weak), flagged=flagged, matches=matches, close_orbits=close, errors=errors)


if __name__ == '__main__':
    cand = json.load(open(sys.argv[1]))
    mp = sys.argv[2] if len(sys.argv) > 2 else DATA / 'mpcorb' / 'MPCORB.DAT.gz'
    r = check(cand['rows'], mp)
    json.dump(r, open(str(sys.argv[1]).replace('.json', '_twincheck.json'), 'w'), indent=1)
