"""Last, widest known-object check for finished reports, beyond SkyBoT / MPChecker / ITF / MPCORB twins.

1. Comets (JPL SBDB, every comet with an orbit): each comet is placed on our nights with a two-body screen from its
   JPL elements (loose, 15 deg), then every comet inside the screen gets its exact position from JPL Horizons.
2. JPL's own orbits (SBDB, independent of MPCORB): every asteroid whose JPL orbit resembles ours (a +-0.3 AU,
   e +-0.1, i +-2 deg, node +-10 deg) and whose orbit is weak (data arc < 3 years) or near-identical gets its exact
   JPL Horizons position on our nights.
3. Distant bodies (for a > 5 AU candidates): every known body with JPL a > 5.2 AU is screened by position (15 deg)
   and checked with Horizons, whatever its orbit.
A body is reported if Horizons puts it within 1 deg of our object on any night; it is a MATCH within 60" on every
night (or, for a weak orbit, consistently offset - the 2020 RP175 case - which is listed for a human look).
usage: python -m cael_unified.astro.everywhere CAELU02 ... """
import json
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from . import catalogs, orbit, twins
from .paths import DATA

SBDB = 'https://ssd-api.jpl.nasa.gov/sbdb_query.api'
FIELDS = 'full_name,pdes,kind,e,a,q,i,om,w,ma,tp,epoch,data_arc,n_obs_used'
GM = orbit.GM
EPS = orbit.EPS


def sbdb(params, timeout=300):
    q = urllib.parse.urlencode(dict(fields=FIELDS, **params))
    j = json.loads(urllib.request.urlopen(urllib.request.Request(SBDB + '?' + q, headers=catalogs.UA), timeout=timeout).read())
    return [dict(zip(j['fields'], row)) for row in j.get('data', [])]


def _f(x, default=np.nan):
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def positions_2body(rows, mjd):
    """Rough heliocentric ecliptic positions (AU) of bodies at UTC mjd from SBDB elements (two-body, for screening)."""
    e = np.array([_f(r['e']) for r in rows]); q = np.array([_f(r['q']) for r in rows])
    i = np.radians([_f(r['i']) for r in rows]); om = np.radians([_f(r['om']) for r in rows]); w = np.radians([_f(r['w']) for r in rows])
    tp = np.array([_f(r['tp']) for r in rows]) - 2400000.5
    out = np.full((len(rows), 3), np.nan)
    ell = e < 0.999
    a = q[ell] / (1 - e[ell])
    n = np.sqrt(GM / a ** 3)
    M = (n * (mjd - tp[ell])) % (2 * np.pi)
    E = M.copy()
    for _ in range(50):
        E = E - (E - e[ell] * np.sin(E) - M) / (1 - e[ell] * np.cos(E))
    x = a * (np.cos(E) - e[ell]); y = a * np.sqrt(1 - e[ell] ** 2) * np.sin(E)
    hyp = ~ell & np.isfinite(e)
    xh = np.full(hyp.sum(), np.nan); yh = np.full(hyp.sum(), np.nan)
    if hyp.any():                                   # hyperbolic: solve e sinh H - H = M
        ah = q[hyp] / (e[hyp] - 1)
        Mh = np.sqrt(GM / ah ** 3) * (mjd - tp[hyp])
        H = np.arcsinh(Mh / e[hyp])
        for _ in range(60):
            H = H - (e[hyp] * np.sinh(H) - H - Mh) / (e[hyp] * np.cosh(H) - 1)
        xh = ah * (e[hyp] - np.cosh(H)); yh = ah * np.sqrt(e[hyp] ** 2 - 1) * np.sinh(H)
    X = np.full(len(rows), np.nan); Y = np.full(len(rows), np.nan)
    X[ell], Y[ell] = x, y
    X[hyp], Y[hyp] = xh, yh
    cO, sO, ci, si, cw, sw = np.cos(om), np.sin(om), np.cos(i), np.sin(i), np.cos(w), np.sin(w)
    out[:, 0] = (cO * cw - sO * sw * ci) * X + (-cO * sw - sO * cw * ci) * Y
    out[:, 1] = (sO * cw + cO * sw * ci) * X + (-sO * sw + cO * cw * ci) * Y
    out[:, 2] = (sw * si) * X + (cw * si) * Y
    return out


def sky_sep_screen(rows, night, stn='W84'):
    """Angular distance (deg) of each body from our object on one night, from two-body positions (screen only)."""
    P = positions_2body(rows, night['mjd'])
    R = np.array([[1, 0, 0], [0, np.cos(EPS), -np.sin(EPS)], [0, np.sin(EPS), np.cos(EPS)]])   # ecliptic -> equatorial
    Peq = P @ R.T
    O = orbit.observers([night['mjd']], [stn])[0]
    v = Peq - O
    v /= np.linalg.norm(v, axis=1, keepdims=True)
    u = orbit.search.unit(night['ra'], night['dec']) if hasattr(orbit, 'search') else None
    from . import search
    u = search.unit(night['ra'], night['dec'])
    return np.degrees(np.arccos(np.clip(v @ u, -1, 1)))


def exact(names, nights, stn='W84'):
    """Exact Horizons offsets (deg) of named bodies on each night."""
    def one(nm):
        import time
        for k in range(5):
            try:
                time.sleep(0.4)
                pos = twins.horizons_many(nm, [n['mjd'] for n in nights], stn)
                return nm, [float(np.degrees(np.arccos(np.clip(np.sin(np.radians(p[1])) * np.sin(np.radians(n['dec'])) + np.cos(np.radians(p[1]))
                                                          * np.cos(np.radians(n['dec'])) * np.cos(np.radians(p[0] - n['ra'])), -1, 1))))
                            for p, n in zip(pos, nights)], None
            except Exception as e:
                err = f'{type(e).__name__} {str(e)[:120]}'
                if any(s in err for s in ('503', '502', '504', 'timed out', 'Incomplete', 'Remote')):
                    time.sleep(8 * (k + 1)); continue
                return nm, None, err
        return nm, None, err
    with ThreadPoolExecutor(2) as ex:
        return list(ex.map(one, names))


def horizons_name(r):
    p = str(r['pdes']).strip()
    if str(r.get('kind', '')).startswith('c'):
        return p                                    # comet designation, e.g. 'P/2010 A2' or '29P'
    return p if p.isdigit() else p


def check(trk):
    psv = (DATA / 'mpc' / f'{trk}_ades.psv').read_text()
    obs = orbit.parse(psv)
    fit = orbit.fit(obs)
    el = fit['elements']
    from . import vet
    rows = [dict(mjd=float(m), ra=float(r), dec=float(d), exptime=0.0) for m, r, d in zip(obs['mjd'], obs['ra'], obs['dec'])]
    nights = vet.per_night(rows)
    res = dict(trk=trk, elements={k: round(v, 3) for k, v in el.items()}, checked={}, near=[], errors=[])

    # 1. comets
    comets = json.load(open(DATA / 'catalogs' / 'sbdb_comets.json'))
    sep = np.min([sky_sep_screen(comets, n) for n in nights], axis=0)
    pick = [comets[k] for k in np.flatnonzero(np.nan_to_num(sep, nan=999) < 15)]
    res['checked']['comets'] = dict(total=len(comets), within_15deg_screen=len(pick))
    # 2. JPL's own orbits resembling ours
    cdata = {'AND': [f"a|RG|{el['a'] - 0.3:.3f}|{el['a'] + 0.3:.3f}", f"e|RG|{max(el['e'] - 0.1, 0):.3f}|{min(el['e'] + 0.1, 0.99):.3f}",
                     f"i|RG|{el['i'] - 2:.2f}|{el['i'] + 2:.2f}"]}
    sim = sbdb({'sb-kind': 'a', 'sb-cdata': json.dumps(cdata)})
    sim = [r for r in sim if abs((_f(r['om']) - el['Om'] + 180) % 360 - 180) < 10]
    weak = [r for r in sim if _f(r['data_arc'], 0) < 1100 or (abs(_f(r['a']) - el['a']) < 0.03 and abs(_f(r['e']) - el['e']) < 0.02
                                                               and abs(_f(r['i']) - el['i']) < 0.3)]
    res['checked']['jpl_similar_orbits'] = dict(total=len(sim), weak_or_identical=len(weak))
    # 3. distant bodies, any orbit (only for distant candidates)
    far = []
    if el['a'] > 5:
        dist = json.load(open(DATA / 'catalogs' / 'sbdb_distant.json'))
        sep_d = np.min([sky_sep_screen(dist, n) for n in nights], axis=0)
        far = [dist[k] for k in np.flatnonzero(np.nan_to_num(sep_d, nan=999) < 15)]
        res['checked']['distant_bodies'] = dict(total=len(dist), within_15deg_screen=len(far))
    names = sorted({horizons_name(r) for r in pick + weak + far})
    for nm, offs, err in exact(names, nights):
        if err:
            res['errors'].append((nm, err)); continue
        if min(offs) < 1.0:
            res['near'].append(dict(name=nm, offsets_deg=[round(o, 4) for o in offs]))
    res['match'] = [n['name'] for n in res['near'] if max(n['offsets_deg']) < 60 / 3600]
    print(f"{trk}: checked {res['checked']}; within 1 deg: {[(n['name'], n['offsets_deg']) for n in res['near']] or 'none'}; "
          f"MATCH: {res['match'] or 'none'}; Horizons errors: {len(res['errors'])}", flush=True)
    return res


def prepare():
    cat = DATA / 'catalogs'
    cat.mkdir(exist_ok=True)
    if not (cat / 'sbdb_comets.json').exists():
        json.dump(sbdb({'sb-kind': 'c'}), open(cat / 'sbdb_comets.json', 'w'))
    if not (cat / 'sbdb_distant.json').exists():
        json.dump(sbdb({'sb-kind': 'a', 'sb-cdata': json.dumps({'AND': ['a|GT|5.2']})}), open(cat / 'sbdb_distant.json', 'w'))
    print('comets', len(json.load(open(cat / 'sbdb_comets.json'))), 'distant asteroids', len(json.load(open(cat / 'sbdb_distant.json'))), flush=True)


if __name__ == '__main__':
    prepare()
    trks = [a for a in sys.argv[1:] if a.startswith('CAELU')]
    out = [check(t) for t in trks]
    json.dump(out, open(DATA / 'mpc' / 'everywhere.json', 'w'), indent=1, default=str)
