"""Known-object lookups against public services. Free, no account, no personal data sent.

- skybot(mjd, ra, dec, radius_deg, stn): IMCCE SkyBoT cone search, listing the known solar-system bodies in a field
  at a given time.
- itf_path(result, itf_file, days=60): searches MPC's Isolated Tracklet File (itf.txt.gz, a public download of about
  130 MB) for unlinked tracklets along a fitted orbit's predicted path.
"""
import gzip
from pathlib import Path
import urllib.parse
import urllib.request

import numpy as np

from . import orbit

UA = {'User-Agent': 'cael-astro'}


def skybot(mjd, ra, dec, radius_deg=0.05, stn='500', timeout=60):
    """Known bodies within radius_deg of (ra, dec) at UTC MJD, seen from station stn. Sorted by separation (arcsec)."""
    p = {'-ep': f'{mjd + 2400000.5:.6f}', '-ra': ra, '-dec': dec, '-rd': radius_deg, '-mime': 'text',
         '-output': 'basic', '-loc': stn, '-filter': 0, '-objFilter': 111}
    url = 'https://ssp.imcce.fr/webservices/skybot/api/conesearch.php?' + urllib.parse.urlencode(p)
    lines = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read().decode('utf-8', 'replace').splitlines()
    head = next((l for l in lines if l.startswith('# Num')), None)
    if not head:
        return []
    cols = [x.strip() for x in head[2:].split('|')]
    rows = []
    for l in lines:
        if not l or l.startswith('#'):
            continue
        r = dict(zip(cols, [x.strip() for x in l.split('|')]))
        sep = next((r[k] for k in r if k.startswith('d(')), None)
        try:
            r['sep_arcsec'] = float(sep)
        except (TypeError, ValueError):
            r['sep_arcsec'] = float('nan')
        rows.append(r)
    return sorted(rows, key=lambda r: r['sep_arcsec'])


def _itf_rows(path):
    for line in gzip.open(path, 'rt', errors='replace'):
        if len(line) < 80 or line[14] in 'sSrRvVxX':
            continue
        try:
            y, mo, d = int(line[15:19]), int(line[20:22]), float(line[23:32])
            ra = 15 * (float(line[32:34]) + float(line[35:37]) / 60 + float(line[38:44]) / 3600)
            dec = (-1 if line[44] == '-' else 1) * (float(line[45:47]) + float(line[48:50]) / 60 + float(line[51:56]) / 3600)
        except ValueError:
            continue
        yield orbit._mjd(y, mo, d), ra, dec, line[77:80], line[5:12], line.rstrip('\n')


def itf_index(itf_file):
    """Parsed ITF arrays (mjd, ra, dec, stn, trk, line) as memory-mapped .npy files in <itf_file>.index/, rebuilt when the
    file is newer. Memory-mapping lets parallel workers share one copy through the OS page cache."""
    itf_file = Path(itf_file)
    d = itf_file.parent / (itf_file.name + '.index')
    keys = ('mjd', 'ra', 'dec', 'stn', 'trk', 'line')
    if not (d.exists() and all((d / f'{k}.npy').exists() for k in keys)
            and (d / 'mjd.npy').stat().st_mtime >= itf_file.stat().st_mtime):
        rows = list(_itf_rows(itf_file))
        d.mkdir(exist_ok=True)
        cols = dict(mjd=np.array([r[0] for r in rows]), ra=np.array([r[1] for r in rows]), dec=np.array([r[2] for r in rows]),
                    stn=np.array([r[3] for r in rows], dtype='S3'), trk=np.array([r[4] for r in rows], dtype='S7'),
                    line=np.array([r[5] for r in rows], dtype='S80'))
        del rows
        for k in keys:
            np.save(d / f'{k}.npy', cols[k])
    return {k: np.load(d / f'{k}.npy', mmap_mode='r') for k in keys}


def itf_path(result, itf_file, days=60, box_deg=12.0):
    """Unlinked ITF tracklets lying on the fitted orbit's path within +-days of its arc; the tolerance grows with time
    outside the arc. Returns tracklets sorted by offset."""
    z = itf_index(itf_file)
    t_lo = result['t0'] - result['arc_days'] - days
    t_hi = result['t0'] + result['arc_days'] + days
    ra_c, dec_c, _ = orbit.predict(result, [result['t0']])
    m = np.flatnonzero((z['mjd'] > t_lo) & (z['mjd'] < t_hi) & (np.abs(z['dec'] - dec_c[0]) < box_deg)
                       & (np.abs((z['ra'] - ra_c[0] + 180) % 360 - 180) * np.cos(np.radians(dec_c[0])) < box_deg))
    if not len(m):
        return []
    mjd = z['mjd'][m]
    ra, dec, _ = orbit.predict(result, mjd, [x.decode() for x in z['stn'][m]])
    off = np.hypot(((ra - z['ra'][m] + 180) % 360 - 180) * np.cos(np.radians(dec)), dec - z['dec'][m]) * 3600
    outside = np.maximum(0, np.abs(mjd - result['t0']) - result['arc_days'] / 2)
    tol = 60 + 30 * outside + 2 * outside ** 2
    hits = {}
    for k in np.flatnonzero(off < tol):
        i = m[k]; trk = z['trk'][i].decode()
        h = hits.setdefault(trk, dict(trk=trk, stn=z['stn'][i].decode(), mjd=float(mjd[k]), offset=float(off[k]), lines=[]))
        h['offset'] = min(h['offset'], float(off[k]))
        h['lines'].append(z['line'][i].decode())
    return sorted(hits.values(), key=lambda h: h['offset'])


def mpchecker(mjd, ra, dec, stn='500', radius_arcmin=5, limit_mag=25, timeout=180):
    """MPC MPChecker (all designated objects in MPCORB) around (ra, dec) at UTC mjd from station stn.
    Returns [dict(name, sep_arcsec, rate_ra, rate_dec, V)] with rates in arcsec/h (RA*cos(dec), Dec)."""
    import html
    import re
    from .orbit import _mjd  # noqa: F401
    jd = mjd + 2400000.5
    # calendar date from jd
    z = int(jd + 0.5); f = jd + 0.5 - z
    a = z if z < 2299161 else z + 1 + int((z - 1867216.25) / 36524.25) - int(int((z - 1867216.25) / 36524.25) / 4)
    b = a + 1524; c = int((b - 122.1) / 365.25); d = int(365.25 * c); e = int((b - d) / 30.6001)
    day = b - d - int(30.6001 * e) + f
    month = e - 1 if e < 14 else e - 13
    year = c - 4716 if month > 2 else c - 4715
    h = ra / 15; hh = int(h); mm = int((h - hh) * 60); ss = ((h - hh) * 60 - mm) * 60
    sg = '-' if dec < 0 else '+'; ad = abs(dec); dd = int(ad); dm = int((ad - dd) * 60); ds = ((ad - dd) * 60 - dm) * 60
    q = urllib.parse.urlencode(dict(year=year, month=f'{month:02d}', day=f'{day:08.5f}', which='pos',
                                    ra=f'{hh:02d} {mm:02d} {ss:05.2f}', decl=f'{sg}{dd:02d} {dm:02d} {ds:04.1f}', TextArea='',
                                    radius=radius_arcmin, limit=limit_mag, oc=stn, sort='d', mot='h', tmot='s', pdes='u',
                                    needed='f', ps='n', type='p'))
    t = urllib.request.urlopen(urllib.request.Request('https://minorplanetcenter.net/cgi-bin/mpcheck.cgi?' + q,
                                                      headers={'User-Agent': 'Mozilla/5.0'}), timeout=timeout).read().decode('latin-1')
    if 'Program timings' not in t and '<pre>' not in t:
        raise RuntimeError('MPChecker returned no result page')
    m = re.search(r'<pre>(.*?)</pre>', t, re.S)
    out = []
    if not m:
        return out                       # a full result page with no table: no objects in the field
    for line in html.unescape(re.sub(r'<[^>]+>', '', m.group(1))).splitlines():
        g = re.match(r'^\s*(\S.*?)\s+\d\d \d\d [\d.]+\s+[+-]?\d\d \d\d [\d.]+\s+([\d.]+)?\s+([\d.]+)([EW])\s+([\d.]+)([NS])\s+(\d+)([+-])\s+(\d+)([+-])', line)
        if not g:
            continue
        oe = float(g.group(3)) * (1 if g.group(4) == 'E' else -1)
        on = float(g.group(5)) * (1 if g.group(6) == 'N' else -1)
        out.append(dict(name=g.group(1).strip(), sep_arcsec=float(np.hypot(oe, on) * 60), V=g.group(2),
                        rate_ra=float(g.group(7)) * (1 if g.group(8) == '+' else -1),
                        rate_dec=float(g.group(9)) * (1 if g.group(10) == '+' else -1)))
    return sorted(out, key=lambda r: r['sep_arcsec'])


def orbit_twins(el, mpcorb_file, da=0.2, de=0.08, di=1.5, dOm=8.0):
    """Known objects (MPC MPCORB.DAT[.gz]) whose orbit resembles ours: a, e, i within tolerance and node within dOm deg.
    This catches a known object whose predicted position at an archival date is far off (a poor orbit), which a
    position search would miss. Returns [dict(name, a, e, i, Om, oppositions, arc)]."""
    opener = gzip.open if str(mpcorb_file).endswith('.gz') else open
    out, started = [], False
    with opener(mpcorb_file, 'rt', errors='replace') as f:
        for line in f:
            if not started:
                started = line.startswith('-----')
                continue
            if len(line) < 160:
                continue
            try:
                a, e, i, Om = float(line[92:103]), float(line[70:79]), float(line[59:68]), float(line[48:57])
            except ValueError:
                continue
            if abs(a - el['a']) < da and abs(e - el['e']) < de and abs(i - el['i']) < di \
                    and abs((Om - el['Om'] + 180) % 360 - 180) < dOm:
                out.append(dict(name=line[166:194].strip(), packed=line[0:7].strip(), a=a, e=e, i=i, Om=Om,
                                oppositions=line[123:126].strip(), arc=line[127:136].strip()))
    return out
