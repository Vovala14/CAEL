"""Astronomy skill (non-neural). It answers only when the whole request fits one of these:

1. Orbit from pasted astrometry: three or more MPC 80-column lines or ADES PSV rows over two or more nights.
   Fits a two-body orbit (astro/orbit.py) and reports a, e, i, the orbit class, residuals and the arc.
2. Known-object check: "what known asteroids are at/near RA <ra> Dec <dec> on <date> [from <station>]".
   Asks IMCCE SkyBoT, a free public service.
3. "What has CAEL discovered?" or "tell me about U1/CAELU01": the stored record (astro/discoveries.json).
4. "How does CAEL search for asteroids / Planet X?": the method used by the astro search.
Anything else returns None. Orbit fitting and lookups need astropy (requirements-astro.txt).
"""
import json
import os
import re
from pathlib import Path

ROUTE = 'chat/astro'
HERE = Path(__file__).parent / 'astro'


def out(text, kind, confidence=0.9):
    return dict(response=text, route=f'{ROUTE}-{kind}', confidence=confidence, sources=[])


def _have_astropy():
    try:
        import astropy  # noqa: F401
        return True
    except ImportError:
        return False


NEEDS = ('This needs the optional astronomy packages. Install them with `pip install -r requirements-astro.txt` '
         '(astropy), then ask again.')

# ------------------------------------------------------------------ 1. orbit from astrometry
def orbit_reply(text):
    from .astro import orbit
    lines = text.splitlines()
    obs80 = sum(1 for l in lines if orbit.OBS80.match(l.rstrip()[:80]) and len(l.rstrip()) >= 56)
    psv = any('|' in l and 'obsTime' in l for l in lines)
    if obs80 < 3 and not psv:
        return None
    if not _have_astropy():
        return out(NEEDS, 'orbit', 0.6)
    obs = orbit.parse(text)
    if obs is None or len(obs['mjd']) < 3:
        return None
    if orbit.nights(obs['mjd']) < 2:
        return out(f"I read {len(obs['mjd'])} observations, but they are all from one night. One night's motion "
                   'cannot fix an orbit; I need observations from at least two nights.', 'orbit', 0.8)
    try:
        r = orbit.fit(obs)
    except Exception as e:          # numerical failure on a pathological arc: say so instead of guessing
        return out(f'I read {len(obs["mjd"])} observations but the orbit fit did not converge ({type(e).__name__}). '
                   'Check that the lines belong to one object.', 'orbit', 0.5)
    el = r['elements']
    name = f" for **{obs['name']}**" if obs['name'] else ''
    good = r['rms'] < 1.0 and r['max_resid'] < 3.0
    lines = [f"Two-body orbit{name} from {r['n']} observations on {r['nights']} nights ({r['arc_days']:.1f}-day arc):",
             '',
             f"- semi-major axis **a = {el['a']:.3f} AU**, eccentricity **e = {el['e']:.3f}**, inclination **i = {el['i']:.2f}°**",
             f"- perihelion q = {el['q']:.3f} AU; distance from the Sun at the middle of the arc {el['r']:.3f} AU",
             f"- class: **{r['kind']}**",
             f"- fit: rms {r['rms']:.2f}\", largest residual {r['max_resid']:.2f}\""]
    if not good:
        lines.append('- The residuals are large. Some lines may belong to a different object, or the arc may need '
                     'perturbations by the planets.')
    if r['arc_days'] < 10:
        lines.append(f"- With only a {r['arc_days']:.1f}-day arc, the elements are rough, especially a and e.")
    if r['geocentric']:
        lines.append(f"- Station(s) {', '.join(r['geocentric'])} are not in my site table, so I used the Earth's centre "
                     'for them. That adds up to ~9"/distance(AU) of parallax error.')
    lines.append('')
    lines.append('Method: initial orbit from an exact linear sky-motion solve over a distance grid, then a least-squares '
                 'fit with Sun gravity and light-time correction.')
    return out('\n'.join(lines), 'orbit', 0.9 if good else 0.6)


# ------------------------------------------------------------------ 2. known-object check
ASK_KNOWN = re.compile(r'(?i)\b(?:what|which|any|is there an?|are there)\b.{0,40}\b(?:known\s+)?(?:asteroids?|minor planets?|'
                       r'comets?|solar[- ]system (?:objects?|bodies))\b.{0,40}\b(?:at|near|around)\b')
RA_RE = re.compile(r'(?i)\bra\s*[=:]?\s*(\d{1,2})[ h:](\d{1,2})[ m:](\d{1,2}(?:\.\d+)?)s?|\bra\s*[=:]?\s*(\d{1,3}(?:\.\d+)?)\s*(?:°|deg(?:rees)?)?')
DEC_RE = re.compile(r'(?i)\bdec\s*[=:]?\s*([+-−]?)(\d{1,2})[ d°:](\d{1,2})[ \'m:](\d{1,2}(?:\.\d+)?)"?|\bdec\s*[=:]?\s*([+-−]?\d{1,2}(?:\.\d+)?)')
DATE_RE = re.compile(r'\b(\d{4})-(\d\d)-(\d\d)(?:[ T](\d\d):(\d\d)(?::(\d\d(?:\.\d+)?))?)?\b')
STN_RE = re.compile(r'(?i)\b(?:from|station|observatory(?: code)?|code)\s+([A-Z0-9]\d\d)\b')


def known_reply(text):
    if not ASK_KNOWN.search(text):
        return None
    ra_m, dec_m, date_m = RA_RE.search(text), DEC_RE.search(text), DATE_RE.search(text)
    if not (ra_m and dec_m and date_m):
        return None
    if ra_m.group(4) is not None:
        ra = float(ra_m.group(4))
    else:
        ra = 15 * (int(ra_m.group(1)) + int(ra_m.group(2)) / 60 + float(ra_m.group(3)) / 3600)
    if dec_m.group(5) is not None:
        dec = float(dec_m.group(5).replace('−', '-'))
    else:
        dec = (-1 if dec_m.group(1) in ('-', '−') else 1) * (int(dec_m.group(2)) + int(dec_m.group(3)) / 60 + float(dec_m.group(4)) / 3600)
    if not (0 <= ra < 360 and -90 <= dec <= 90):
        return None
    from .astro.orbit import _mjd
    y, mo, d = int(date_m.group(1)), int(date_m.group(2)), int(date_m.group(3))
    hh, mi, ss = int(date_m.group(4) or 0), int(date_m.group(5) or 0), float(date_m.group(6) or 0)
    mjd = _mjd(y, mo, d + (hh + mi / 60 + ss / 3600) / 24)
    stn = (STN_RE.search(text).group(1).upper() if STN_RE.search(text) else '500')
    radius = 0.1
    from .astro import catalogs
    try:
        rows = catalogs.skybot(mjd, ra, dec, radius, stn, timeout=40)
    except Exception as e:
        return out(f'I could not reach the IMCCE SkyBoT service ({type(e).__name__}). Try again later.', 'known', 0.5)
    where = f'RA {ra:.5f}°, Dec {dec:+.5f}° on {date_m.group(0)} UTC' + (f' from station {stn}' if stn != '500' else ' (geocentric)')
    if not rows:
        return out(f'IMCCE SkyBoT lists **no known solar-system bodies** within {radius * 60:.0f}′ of {where}.', 'known')
    lines = [f'Known bodies within {radius * 60:.0f}′ of {where} (IMCCE SkyBoT):', '']
    for r in rows[:10]:
        num = r.get('Num', '-')
        label = r.get('Name', '?') if num in ('-', '') else f"({num}) {r.get('Name', '?')}"
        lines.append(f"- **{label}**: {r['sep_arcsec']:.0f}\" away, V {r.get('Mv', '?')}, {r.get('Class', '?')}, "
                     f"motion {r.get('dRA(arcsec/h)', '?')}, {r.get('dDEC(arcsec/h)', '?')} \"/h")
    if len(rows) > 10:
        lines.append(f'- … and {len(rows) - 10} more')
    return out('\n'.join(lines), 'known')


# ------------------------------------------------------------------ 3./4. discoveries and method
ASK_FOUND = re.compile(r'(?i)\b(?:what|which|any|did|have|has)\b.{0,30}\b(?:you|cael)\b.{0,30}\b(?:discover(?:ed)?|f[oi]u?nd)\b.{0,30}'
                       r'\b(?:asteroids?|objects?|minor planets?|in (?:space|the sky)|astronomy)\b|'
                       r'\b(?:cael\'?s?|your)\b.{0,20}\b(?:asteroid|discover(?:y|ies))\b|\b(?:U1|CAELU01)\b|'
                       r'^\s*(?:so\s+)?what\s+(?:has|did)\s+cael\s+(?:discovered?|found|find)(?:\s+so\s+far)?\s*\??\s*$')
ASK_METHOD = re.compile(r'(?i)\bhow\b.{0,30}\b(?:do|does|did|can)\b.{0,10}\b(?:you|cael)\b.{0,20}\b(?:search|look|hunt|find|discover)\w*\b'
                        r'.{0,20}\b(?:asteroids?|planets?|planet (?:x|nine|9)|moving objects|minor planets?|tnos?)\b')


def found_reply(text):
    if not ASK_FOUND.search(text):
        return None
    if re.search(r'(?i)\bU1\b', text) and not re.search(r'(?i)\b(?:asteroid|cael|discover|object|orbit|mpc|minor planet|you)\b', text):
        return None          # a bare "U1" (a boat, a train line) is not this
    path = HERE / 'discoveries.json'
    recs = json.loads(path.read_text(encoding='utf-8')) if path.is_file() else []
    if not recs:
        return out('This build includes no verified discovery records.', 'found')
    parts = []
    for d in recs:
        o, s = d['orbit'], d['submitted']
        parts.append('\n'.join([
            f"**{d['name']}** (MPC tracklet {d['trkSub']}), an {d['kind']} found on {d['found']}:",
            f"- data: {d['data']}",
            f"- orbit: a = {o['a']} AU, e = {o['e']}, i = {o['i']}° ({o['observations']} positions over {o['arc_days']} days, rms {o['rms_arcsec']}\")",
            f"- size: {d['size']}",
            '- checks: ' + '; '.join(d['checks']),
            f"- submitted to the {s['to']} on {s['date']} (ID {s['id']}), measurer {s['measurer']}: {s['status']}."]))
    return out('Local candidate records. A submission does not establish official discovery confirmation.\n\n' + '\n\n'.join(parts), 'found')


METHOD = """The search works on public survey catalogues (ZTF alerts, the NOIRLab Source Catalog of DECam images). It needs no neural network:

1. **Tracklets:** the same source moving in a straight line across 3 or more exposures on one night.
2. **Linking nights:** pairs of tracklets whose chord rate equals the average of their two on-sky velocities (a trapezoid test). Then chains of three or more nights.
3. **Orbit fit:** each detection constrains the two sky directions perpendicular to its line of sight. That is linear in position and velocity, so a whole distance grid is solved in one step, with Sun gravity and a bound-orbit prior. The best chains then get a full two-body least-squares fit.
4. **Checks before calling anything new:**
   - a 9σ+ source in the actual archive image on its night, absent at that spot on the other nights;
   - a scramble test (rotating each night at random gives 0 chains);
   - catalogue lookups (IMCCE SkyBoT, JPL);
   - a search of the MPC's file of unlinked tracklets along the predicted path.
5. **Calibration:** synthetic bodies injected into the surveyed exposures can be used to measure completeness.

Paste MPC or ADES observations to fit an orbit. The fit alone cannot confirm a discovery."""


def method_reply(text):
    return out(METHOD, 'method') if ASK_METHOD.search(text) else None


def reply(text, messages=None):
    if not text or len(text) > 20000 or os.environ.get('CAEL_ASTRO_SKILL', '1') == '0':     # A/B switch
        return None
    for f in (orbit_reply, known_reply, found_reply, method_reply):
        r = f(text)
        if r is not None:
            return r
    return None
