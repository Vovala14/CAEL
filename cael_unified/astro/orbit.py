"""Heliocentric two-body orbit fitting from astrometry (non-neural: geometry plus least squares).

- parse(text): reads MPC 80-column observation lines and/or ADES PSV rows. Returns dict arrays
  mjd (UTC), ra, dec (deg), err (arcsec), stn, and the designation/trkSub.
- fit(obs): finds an initial orbit with the exact linear sky-motion solve (search.fit_chain, over a distance grid),
  then runs a Levenberg-Marquardt two-body fit. It corrects for light time and puts each station at its own
  position on Earth. Returns the state, elements, residuals and a class label.
- predict(result, mjd, stn): ephemeris for the fitted orbit, used to check catalogues and archives along its path.
The Sun is the only attracting body. That is good to about 0.1" over a few months for a main-belt asteroid,
but not for close planetary encounters or multi-year arcs.
"""
import re

import numpy as np

GM = 2.9591220828e-4           # AU^3 / day^2
C_AU = 173.1446                # AU / day
EPS = np.radians(23.4392911)   # J2000 obliquity

# Observatory geodetic positions (lon E deg, lat deg, height m) for common survey codes. Code 500 is the geocentre.
# Any other code falls back to the geocentre. That costs up to ~9"/distance(AU) of parallax, and the reply says so.
SITES = {
    'W84': (-70.8065, -30.1690, 2207),    # Cerro Tololo, DECam
    '807': (-70.8065, -30.1690, 2207),    # Cerro Tololo
    'F51': (-156.2569, 20.7083, 3055),    # Pan-STARRS 1, Haleakala
    'F52': (-156.2569, 20.7083, 3055),    # Pan-STARRS 2
    'I41': (-116.8650, 33.3563, 1712),    # Palomar, ZTF
    '675': (-116.8650, 33.3563, 1712),    # Palomar
    '703': (-110.7323, 32.4433, 2510),    # Catalina
    'G96': (-110.7889, 32.4422, 2790),    # Mt. Lemmon
    '691': (-111.5997, 31.9633, 2089),    # Kitt Peak, Spacewatch
    '695': (-111.5997, 31.9633, 2089),    # Kitt Peak
    '568': (-155.4700, 19.8260, 4139),    # Mauna Kea
    'T05': (-155.5760, 19.5360, 3440),    # ATLAS Mauna Loa
    'T08': (-156.2570, 20.7070, 3050),    # ATLAS Haleakala
    'M22': (20.8100, -32.3800, 1760),     # ATLAS Sutherland
    'W68': (-70.7650, -30.4710, 1575),    # ATLAS Chile
    'X05': (-70.7494, -30.2446, 2663),    # Rubin Observatory
    '309': (-70.4040, -24.6270, 2635),    # Cerro Paranal
}


def _location(stn):
    from astropy import units as u
    from astropy.coordinates import EarthLocation
    lon, lat, h = SITES[stn]
    return EarthLocation.from_geodetic(lon * u.deg, lat * u.deg, h * u.m)


def observers(mjd, stn):
    """Heliocentric observer positions (AU, ICRS equatorial axes) at UTC MJDs, for each station."""
    from astropy import units as u
    from astropy.coordinates import get_body_barycentric
    from astropy.time import Time
    t = Time(np.asarray(mjd, float) + 2400000.5, format='jd', scale='utc')
    out = (get_body_barycentric('earth', t).xyz - get_body_barycentric('sun', t).xyz).to(u.AU).value.T.copy()
    stn = list(stn)
    for code in set(stn):
        if code not in SITES:
            continue
        idx = [i for i, s in enumerate(stn) if s == code]
        out[idx] += _location(code).get_gcrs_posvel(t[idx])[0].xyz.to(u.AU).value.T
    return out


# ------------------------------------------------------------------ parsing
def _mjd(y, mo, d):
    a = (14 - mo) // 12
    yy, mm = y + 4800 - a, mo + 12 * a - 3
    jdn = 1 + (153 * mm + 2) // 5 + 365 * yy + yy // 4 - yy // 100 + yy // 400 - 32045
    return jdn - 2400001 + d - 1


OBS80 = re.compile(r'^(.{12})(.)(.)(.)(\d{4}) (\d\d) (\d\d\.\d+)\s*(\d\d) (\d\d) (\d\d(?:\.\d*)?)\s*([+-])(\d\d) (\d\d) (\d\d(?:\.\d*)?)'
                   r'.*?(\w{3})\s*$')


def parse(text):
    """MPC 80-column lines (optical, not the second line of a satellite or roving observation) and ADES PSV data rows."""
    rows = []
    lines = text.splitlines()
    header = None
    for line in lines:
        if '|' in line and not line.lstrip().startswith(('#', '!')):
            cells = [c.strip() for c in line.split('|')]
            if header is None and 'obsTime' in cells:
                header = cells
                continue
            if header and len(cells) == len(header):
                r = dict(zip(header, cells))
                try:
                    t = r['obsTime'].rstrip('Z')
                    day, clock = t.split('T')
                    y, mo, d = (int(v) for v in day.split('-'))
                    hh, mi, ss = clock.split(':')
                    frac = (int(hh) + int(mi) / 60 + float(ss) / 3600) / 24
                    err = np.hypot(float(r.get('rmsRA') or 0.2), float(r.get('rmsDec') or 0.2)) / np.sqrt(2)
                    rows.append(dict(mjd=_mjd(y, mo, d + frac), ra=float(r['ra']), dec=float(r['dec']), err=max(err, 0.05),
                                     stn=r.get('stn', '500'), name=r.get('provID') or r.get('permID') or r.get('trkSub') or ''))
                except (KeyError, ValueError):
                    continue
            continue
        if len(line.rstrip()) < 56:
            continue
        m = OBS80.match(line.rstrip().ljust(80)[:80].rstrip())
        if not m or m.group(4) in 'sSrRvVxX':
            continue
        y, mo, d = int(m.group(5)), int(m.group(6)), float(m.group(7))
        ra = 15 * (int(m.group(8)) + int(m.group(9)) / 60 + float(m.group(10)) / 3600)
        dec = (-1 if m.group(11) == '-' else 1) * (int(m.group(12)) + int(m.group(13)) / 60 + float(m.group(14)) / 3600)
        rows.append(dict(mjd=_mjd(y, mo, d), ra=ra, dec=dec, err=0.3, stn=m.group(15), name=m.group(1).strip()))
    if not rows:
        return None
    rows.sort(key=lambda r: r['mjd'])
    return dict(mjd=np.array([r['mjd'] for r in rows]), ra=np.array([r['ra'] for r in rows]),
                dec=np.array([r['dec'] for r in rows]), err=np.array([r['err'] for r in rows]),
                stn=[r['stn'] for r in rows], name=max(set(n), key=n.count) if (n := [r['name'] for r in rows if r['name']]) else '')


# ------------------------------------------------------------------ dynamics
def _propagate(state, t0, ts):
    from scipy.integrate import solve_ivp
    f = lambda t, y: np.concatenate([y[3:], -GM * y[:3] / np.linalg.norm(y[:3]) ** 3])
    ts = np.asarray(ts, float)
    out = np.empty((len(ts), 3))
    at0 = np.flatnonzero(ts == t0)
    out[at0] = state[:3]
    for sgn in (-1, 1):
        m = np.flatnonzero((ts - t0) * sgn > 0)
        if not len(m):
            continue
        u, inv = np.unique(ts[m], return_inverse=True)       # integrator needs strictly monotonic times
        ev = u if sgn > 0 else u[::-1]
        sol = solve_ivp(f, (t0, ev[-1]), state, t_eval=ev, rtol=1e-11, atol=1e-14)
        Y = sol.y[:3].T if sgn > 0 else sol.y[:3].T[::-1]
        out[m] = Y[inv.ravel()]
    return out


def _radec(state, t0, mjd, O):
    X = _propagate(state, t0, mjd)
    for _ in range(2):
        X = _propagate(state, t0, np.asarray(mjd) - np.linalg.norm(X - O, axis=1) / C_AU)
    v = X - O
    v /= np.linalg.norm(v, axis=1, keepdims=True)
    return np.degrees(np.arctan2(v[:, 1], v[:, 0])) % 360, np.degrees(np.arcsin(v[:, 2])), X


def _resid(state, t0, obs, O):
    ra, de, _ = _radec(state, t0, obs['mjd'], O)
    dra = ((ra - obs['ra'] + 180) % 360 - 180) * np.cos(np.radians(obs['dec'])) * 3600
    dde = (de - obs['dec']) * 3600
    return dra, dde


def elements(state):
    R = np.array([[1, 0, 0], [0, np.cos(EPS), np.sin(EPS)], [0, -np.sin(EPS), np.cos(EPS)]])
    r, v = R @ state[:3], R @ state[3:]
    h = np.cross(r, v)
    ev = np.cross(v, h) / GM - r / np.linalg.norm(r)
    inv_a = 2 / np.linalg.norm(r) - v @ v / GM
    e = float(np.linalg.norm(ev))
    a = float(1 / inv_a) if inv_a > 0 else float('inf')
    node = np.cross([0.0, 0.0, 1.0], h)
    Om = float(np.degrees(np.arctan2(node[1], node[0])) % 360)
    w = float(np.degrees(np.arctan2(np.cross(node, ev) @ h / np.linalg.norm(h), node @ ev)) % 360) if e > 1e-8 else 0.0
    return dict(a=a, e=e, Om=Om, w=w, i=float(np.degrees(np.arccos(h[2] / np.linalg.norm(h)))),
                q=float(a * (1 - e)) if np.isfinite(a) else float(np.linalg.norm(r)), r=float(np.linalg.norm(state[:3])))


def classify(el):
    a, e, q = el['a'], el['e'], el['q']
    if not np.isfinite(a) or e >= 1:
        return 'unbound (hyperbolic) orbit'
    if q < 1.3:
        return 'near-Earth object'
    if a < 2.0:
        return 'inner-solar-system object (Hungaria/Mars-crosser region)'
    if a < 3.3:
        return 'main-belt asteroid' + (' (outer belt)' if a > 2.82 else ' (middle belt)' if a > 2.5 else ' (inner belt)')
    if a < 4.6:
        return 'outer asteroid (Cybele/Hilda region)'
    if 4.9 < a < 5.5:
        return 'Jupiter Trojan region'
    if a < 30:
        return 'Centaur'
    return 'trans-Neptunian object'


def _initial(obs):
    """Initial state from the exact linear sky-motion solve over a distance grid (search.fit_chain)."""
    from astropy import units as u
    from astropy.coordinates import get_body_barycentric
    from astropy.time import Time
    from . import search
    old = search.D_GRID
    search.D_GRID = np.geomspace(0.01, 3000.0, 500)       # from 0.01 AU: near-Earth objects too
    try:
        jd = obs['mjd'] + 2400000.5
        c = dict(ra=obs['ra'], dec=obs['dec'], jd=jd, poserr=obs['err'] * np.sqrt(2))
        bary = observers(obs['mjd'], obs['stn']) + get_body_barycentric('sun', Time(jd, format='jd')).xyz.to(u.AU).value.T
        m = search.fit_chain(c, np.arange(len(jd)), bary)
    finally:
        search.D_GRID = old
    sun = get_body_barycentric('sun', Time(m['t0'], format='jd')).xyz.to(u.AU).value
    return np.concatenate([m['X0'] - sun, m['V']]), m['t0'] - 2400000.5


def nights(mjd):
    """Number of separate nights: observations more than 0.3 day apart start a new night."""
    t = np.sort(np.asarray(mjd, float))
    return int(1 + np.sum(np.diff(t) > 0.3)) if len(t) else 0


def fit(obs):
    """Two-body least-squares orbit. Needs >= 3 observations over >= 2 nights."""
    from scipy.optimize import least_squares
    if obs is None or len(obs['mjd']) < 3 or nights(obs['mjd']) < 2:
        return None
    O = observers(obs['mjd'], obs['stn'])
    p0, t0 = _initial(obs)
    w = 1.0 / obs['err']
    r = least_squares(lambda p: np.concatenate([a * w for a in _resid(p, t0, obs, O)]), p0,
                      x_scale=[0.1] * 3 + [1e-3] * 3, method='lm')
    dra, dde = _resid(r.x, t0, obs, O)
    el = elements(r.x)
    n = len(obs['mjd'])
    dof = max(1, 2 * n - 6)
    return dict(state=r.x.tolist(), t0=t0, elements=el, kind=classify(el),
                rms=float(np.sqrt(np.mean(dra ** 2 + dde ** 2) / 2)), max_resid=float(np.max(np.abs(np.r_[dra, dde]))),
                chi2_dof=float(np.sum((dra * w) ** 2 + (dde * w) ** 2) / dof), n=n,
                nights=nights(obs['mjd']), arc_days=float(np.ptp(obs['mjd'])),
                geocentric=[s for s in sorted(set(obs['stn'])) if s not in SITES])


def predict(result, mjd, stn=None):
    mjd = np.atleast_1d(np.asarray(mjd, float))
    O = observers(mjd, stn or ['500'] * len(mjd))
    ra, de, X = _radec(np.array(result['state']), result['t0'], mjd, O)
    return ra, de, np.linalg.norm(X - O, axis=1)
