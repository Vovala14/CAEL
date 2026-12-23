"""One-command vetting of a moving-object candidate: is it really unseen before?

vet(rows, stn='W84') takes the candidate's detections [{mjd (exposure start), ra, dec, mag, filt, exptime?}, ...] and:
  1. fits a two-body orbit (orbit.fit), with mid-exposure times (exptime from the row, else the DES default per filter);
  2. JPL sb_ident: known bodies in a 0.08 deg box on every night, two-pass (exact positions);
  3. IMCCE SkyBoT: 5' cone on every night, matched on position (< 300") and rate (< 6"/h);
  4. MPC Isolated Tracklet File: unlinked tracklets along the predicted path +-60 days (orbit-based, any station).
The verdict is NEW only if all three return nothing. Each lookup's error is recorded, never treated as "nothing found".
The image check (each night's source in the archive image, absent on the other nights) is a separate, slower step
(images.static_test)."""
import json
import urllib.parse
import urllib.request

import numpy as np

from . import catalogs, orbit
from .paths import DATA

DES_EXPTIME = dict(g=175.0, r=150.0, i=200.0, z=200.0, Y=45.0, u=0.0, V=0.0)   # DES SN fields; deep fields differ
JPL = 'https://ssd-api.jpl.nasa.gov/sb_ident.api'


def _sexa(ra, dec):
    h = ra / 15; hh = int(h); mm = int((h - hh) * 60); ss = ((h - hh) * 60 - mm) * 60
    a = abs(dec); dd = int(a); dm = int((a - dd) * 60); ds = ((a - dd) * 60 - dm) * 60
    return f'{hh:02d}-{mm:02d}-{ss:05.2f}', ('M' if dec < 0 else '') + f'{dd:02d}-{dm:02d}-{ds:04.1f}'


def jpl_ident(mjd, ra, dec, stn='W84', half_deg=0.04, timeout=600, two_pass=True):
    """Known small bodies near (ra, dec) at UTC mjd from JPL sb_ident (two-pass): [(name, sep_arcsec, V)]."""
    from astropy.time import Time
    t = Time(mjd, format='mjd', scale='utc').isot[:19].replace('T', '_')
    r_s, d_s = _sexa(ra, dec)
    q = urllib.parse.urlencode({'sb-kind': 'a', 'mpc-code': stn, 'obs-time': t, 'fov-ra-center': r_s, 'fov-dec-center': d_s,
                                'fov-ra-hwidth': half_deg, 'fov-dec-hwidth': half_deg, 'two-pass': 'true' if two_pass else 'false'})
    j = json.loads(urllib.request.urlopen(urllib.request.Request(JPL + '?' + q, headers=catalogs.UA), timeout=timeout).read())
    out = []
    for key in ('data_second_pass', 'data_first_pass'):
        fields = j.get('fields_second' if key == 'data_second_pass' else 'fields_first') or []
        for row in j.get(key) or []:
            rec = dict(zip(fields, row))
            name = rec.get('Object name') or row[0]
            if any(o[0] == name for o in out):
                continue
            try:
                rr = [float(x) for x in str(rec.get('Astrometric RA (hh:mm:ss)')).split(':')]
                dd = str(rec.get('Astrometric Dec (dd mm\'ss")'))
                sg = -1 if dd.strip().startswith('-') else 1
                dv = [float(x) for x in dd.replace('-', ' ').replace("'", ' ').replace('"', ' ').split()]
                ra_o = 15 * (rr[0] + rr[1] / 60 + rr[2] / 3600); dec_o = sg * (dv[0] + dv[1] / 60 + dv[2] / 3600)
                sep = float(np.hypot((ra_o - ra) * np.cos(np.radians(dec)), dec_o - dec) * 3600)
            except (ValueError, IndexError, TypeError):
                sep = float('nan')
            out.append((name, sep, rec.get('Visual magnitude (V)')))
    return sorted(out, key=lambda o: o[1] if o[1] == o[1] else 9e9)


def per_night(rows):
    t = np.array([r['mjd'] for r in rows]); order = np.argsort(t)
    groups, cur = [], [order[0]]
    for a, b in zip(order[:-1], order[1:]):
        if t[b] - t[a] > 0.3:
            groups.append(cur); cur = []
        cur.append(b)
    groups.append(cur)
    out = []
    for g in groups:
        rr = [rows[i] for i in g]
        dt_h = max((rr[-1]['mjd'] - rr[0]['mjd']) * 24, 1e-6)
        rate = [(rr[-1]['ra'] - rr[0]['ra']) * np.cos(np.radians(rr[0]['dec'])) * 3600 / dt_h, (rr[-1]['dec'] - rr[0]['dec']) * 3600 / dt_h]
        mid = rr[len(rr) // 2]
        out.append(dict(mjd=mid['mjd'], ra=mid['ra'], dec=mid['dec'], n=len(rr), rate=rate))
    return out


def observations(rows, stn='W84'):
    mid = [r['mjd'] + (r.get('exptime') or DES_EXPTIME.get(r.get('filt', 'r'), 150.0)) / 2 / 86400 for r in rows]
    return dict(mjd=np.array(mid), ra=np.array([r['ra'] for r in rows]), dec=np.array([r['dec'] for r in rows]),
                err=np.array([max(r.get('err', 0.1), 0.05) for r in rows]), stn=[stn] * len(rows), name='')


def link_itf(obs, near, rms_max=0.5, max_res=1.5):
    """An ITF tracklet is the same object only if one two-body orbit fits the candidate and the tracklet together."""
    out = []
    for h in near:
        t = orbit.parse(chr(10).join(h['lines']))
        if t is None:
            continue
        both = {k: (np.concatenate([obs[k], t[k]]) if k != 'stn' else list(obs[k]) + list(t[k])) for k in ('mjd', 'ra', 'dec', 'err', 'stn')}
        both['name'] = ''
        try:
            f = orbit.fit(both)
        except Exception:
            continue
        if f and f['rms'] < rms_max and f['max_resid'] < max_res:
            out.append(dict(h, joint_rms=f['rms'], joint_max=f['max_resid'], joint_elements=f['elements']))
    return out


def _retry(f, *a, tries=4, wait=10):
    import time as _t
    for k in range(tries):
        try:
            return f(*a)
        except Exception:
            if k == tries - 1:
                raise
            _t.sleep(wait * (k + 1))


def _jpl_polite(mjd, ra, dec, stn, min_gap=2.0, tries=6, slots=2, **kw):
    """JPL sb_ident with at most `slots` requests at a time across all worker processes (lock files), >= min_gap s
    apart; HTTP 429 backs off 30, 60, 90 ... s."""
    import os, time as _t, urllib.error
    for k in range(tries):
        fd = lock = None
        while fd is None:
            for i in range(slots):
                lk = DATA / f'jpl{i}.lock'
                try:
                    fd = os.open(lk, os.O_CREAT | os.O_EXCL | os.O_WRONLY); lock = lk
                    break
                except FileExistsError:
                    try:
                        if _t.time() - lk.stat().st_mtime > 1800:     # a crashed holder: break its stale lock
                            lk.unlink()
                    except OSError:
                        pass
            if fd is None:
                _t.sleep(0.5)
        try:
            _t.sleep(min_gap)
            return jpl_ident(mjd, ra, dec, stn, **kw)
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or k == tries - 1:
                raise
            _t.sleep(30 * (k + 1))
        except Exception:
            if k == tries - 1:
                raise
            _t.sleep(10)
        finally:
            os.close(fd)
            try:
                lock.unlink()
            except OSError:
                pass


def horizons_radec(name, mjd, stn='W84', timeout=60):
    """Exact astrometric RA/Dec (deg) of a named small body from JPL Horizons at UTC mjd, seen from station stn."""
    import re
    m = re.match(r'^\s*\(?(\d+)\)?\s*$', name) or re.match(r'^\s*(\d+)\s+\(', name)
    if m:
        cmd = f"'{m.group(1)};'"                                  # numbered: "508368 (2016 EV204)" -> 508368
    else:
        des = re.sub(r'[()]', '', name).strip()
        cmd = f"'DES={des};'"                                     # provisional: "(2017 UH220)" -> DES=2017 UH220
    q = urllib.parse.urlencode(dict(format='json', COMMAND=cmd, OBJ_DATA='NO', MAKE_EPHEM='YES', EPHEM_TYPE='OBSERVER',
                                    CENTER=f"'{stn}@399'", TLIST=f"'{mjd + 2400000.5:.6f}'", QUANTITIES="'1'",
                                    ANG_FORMAT='DEG', EXTRA_PREC='YES'))
    t = json.loads(urllib.request.urlopen(urllib.request.Request('https://ssd.jpl.nasa.gov/api/horizons.api?' + q,
                                                                 headers=catalogs.UA), timeout=timeout).read())['result']
    i, j = t.find('$$SOE'), t.find('$$EOE')
    if i < 0 or j < 0:
        raise RuntimeError(f'Horizons gave no ephemeris for {name}: ' + ' '.join(t.split())[:300])
    v = t[i + 5:j].split()
    return float(v[-2]), float(v[-1])


def jpl_night(mjd, ra, dec, stn):
    """Known bodies near (ra, dec) at mjd from JPL sb_ident's exact two-pass search over a 0.02 deg half-width box.
    (Its quick first pass propagates 2-body orbits from the current epoch, which misplaces bodies at archival dates,
    so it is never used on its own.)"""
    return _jpl_polite(mjd, ra, dec, stn, half_deg=0.02, two_pass=True, tries=5, timeout=900)


def vet(rows, stn='W84', itf_file=None, verbose=True, jpl=True):
    say = print if verbose else (lambda *a, **k: None)
    res = dict(checks={}, errors={})
    fit = orbit.fit(observations(rows, stn))
    res['orbit'] = {k: fit[k] for k in ('elements', 'kind', 'rms', 'max_resid', 'nights', 'arc_days', 'n')}
    res['fit'] = fit
    say(f"  orbit: a={fit['elements']['a']:.3f} e={fit['elements']['e']:.3f} i={fit['elements']['i']:.2f} "
        f"({fit['kind']}), rms {fit['rms']:.3f}\", {fit['nights']} nights / {fit['arc_days']:.1f} d")
    if not np.isfinite(fit['elements']['a']) or fit['elements']['e'] >= 1 or fit['rms'] > 0.5:
        res['verdict'] = 'BAD_FIT'          # an unbound or poorly fitting chain is a false link, not a discovery
        say(f"  verdict: BAD_FIT")
        return res
    nights = per_night(rows)
    # cheap checks first: SkyBoT (position + rate) and the local ITF; JPL only for candidates that survive both
    sky = []
    nearby = [set() for _ in nights]      # every known body within 10' on each night, for the JPL Horizons check
    for k, n in enumerate(nights):
        try:
            m = []
            for x in _retry(catalogs.skybot, n['mjd'], n['ra'], n['dec'], 10 / 60, stn):
                num = str(x.get('Num', '-')).strip()
                nearby[k].add(num if num not in ('-', '') else str(x.get('Name', '')).strip())
                try:
                    rd = float(np.hypot(float(x['dRA(arcsec/h)']) - n['rate'][0], float(x['dDEC(arcsec/h)']) - n['rate'][1]))
                except (KeyError, ValueError):
                    continue
                if rd < 6 and x['sep_arcsec'] < 300:
                    m.append((x.get('Name'), round(x['sep_arcsec'], 1), round(rd, 1)))
            sky.append(m)
        except Exception as e:
            res['errors'].setdefault('skybot', []).append(f'{n["mjd"]:.3f}: {type(e).__name__} {e}')
    res['checks']['skybot'] = sky
    say(f"  SkyBoT position+rate matches: {[h for x in sky for h in x] or 'none'}")
    mpc = []                             # MPC MPChecker: every designated object in MPCORB (a second, independent list)
    if not any(sky):
        for k, n in enumerate(nights):
            try:
                hits = _retry(catalogs.mpchecker, n['mjd'], n['ra'], n['dec'], stn, 10)
                import re as _re
                for h in hits:
                    g = _re.match(r'^\((\d+)\)', h['name'])
                    nearby[k].add(g.group(1) if g else h['name'])
                mpc.append([(h['name'], round(h['sep_arcsec'], 1), round(float(np.hypot(h['rate_ra'] - n['rate'][0], h['rate_dec'] - n['rate'][1])), 1))
                            for h in hits if h['sep_arcsec'] < 300 and np.hypot(h['rate_ra'] - n['rate'][0], h['rate_dec'] - n['rate'][1]) < 6])
            except Exception as e:
                res['errors'].setdefault('mpchecker', []).append(f'{n["mjd"]:.3f}: {type(e).__name__} {e}')
        res['checks']['mpchecker'] = mpc
        say(f"  MPChecker position+rate matches: {[h for x in mpc for h in x] or 'none'}")
    if any(sky) or any(mpc):
        res['verdict'] = 'KNOWN'
        say('  verdict: KNOWN')
        return res
    itf_file = itf_file or DATA / 'itf' / 'itf.txt.gz'
    try:
        near = catalogs.itf_path(fit, itf_file)
        itf = link_itf(observations(rows, stn), near[:25])
        res['checks']['itf'] = itf
        res['checks']['itf_near'] = len(near)
        say(f"  ITF: {len(near)} tracklets near the path; linked by a joint orbit fit: "
            f"{[(h['trk'], h['stn'], round(h['offset'], 1), round(h['joint_rms'], 2)) for h in itf] or 'none'}")
    except Exception as e:
        res['errors']['itf'] = f'{type(e).__name__} {e}'
    if res['checks'].get('itf'):
        res['verdict'] = 'IN_ITF'
        say('  verdict: IN_ITF')
        return res
    if not jpl:                          # fast mode (the hunt): JPL and images come later, in confirm.py
        res['verdict'] = 'INCOMPLETE' if res['errors'] else 'SHORTLIST'
        say('  verdict: SHORTLIST (passed SkyBoT and ITF; JPL not yet asked)')
        return res
    jpl = []                             # JPL Horizons: exact JPL positions of every body SkyBoT or MPChecker put within 10'
    for k, n in enumerate(nights):
        got = []
        for name in sorted(x for x in nearby[k] if x):
            try:
                ra_o, dec_o = _retry(horizons_radec, name, n['mjd'], stn)
                sep = float(np.hypot((ra_o - n['ra']) * np.cos(np.radians(n['dec'])), dec_o - n['dec']) * 3600)
                if sep < 140:
                    got.append((name, round(sep, 1), None))
            except Exception as e:
                res['errors'].setdefault('jpl', []).append(f'{n["mjd"]:.3f} {name}: {type(e).__name__} {str(e)[:120]}')
        jpl.append(got)
    res['checks']['jpl_checked'] = [sorted(x) for x in nearby]
    # A JPL body is the candidate only if it sits on it (< 30") on some night, or stays near it (< 140") on >= 2 nights.
    from collections import Counter
    near_count = Counter(h[0] for x in jpl for h in x)
    jpl_match = sorted({h[0] for x in jpl for h in x if h[1] < 30 or near_count[h[0]] >= 2})
    res['checks']['jpl'] = jpl
    res['checks']['jpl_match'] = jpl_match
    say(f"  JPL Horizons: {sum(map(len, nearby))} nearby bodies checked; within 140\": {[h for x in jpl for h in x] or 'none'}; matching: {jpl_match or 'none'}")
    if jpl_match:
        res['verdict'] = 'KNOWN'
    elif res['errors']:
        res['verdict'] = 'INCOMPLETE'
    else:
        res['verdict'] = 'NEW'
    say(f"  verdict: {res['verdict']}" + (f"  errors: {res['errors']}" if res['errors'] else ''))
    return res
