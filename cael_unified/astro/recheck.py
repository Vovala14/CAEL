"""Independent recheck of finished MPC reports before submission.

For each mpc/<TRK>_ades.psv it uses the file itself (the positions and times that would be sent):
  - the file audit: positions, nights, mid-exposure times (they must equal NSC start + EXPTIME/2), observer lines,
    no personal data, and the MPC test validator;
  - the orbit refit from the file's positions;
  - fresh catalogue checks: SkyBoT, MPC MPChecker, the MPC ITF (current download) and JPL Horizons (vet.vet);
  - the orbit-twin gate against the current MPCORB (twins.check);
  - the image test, on the candidate's NSC rows (images.static_test).
It also checks that no two reports describe the same object.
usage: python -m cael_unified.astro.recheck CAELU02 CAELU03 ... [--parallel 3]"""
import json
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from . import images, orbit, twins, vet
from .paths import DATA

CAND = {'CAELU02': 'cand_NEW1.json', 'CAELU03': 'cand_NEW3.json', 'CAELU04': 'cand_NEW4.json', 'CAELU05': 'cand_NEW5.json',
        'CAELU06': 'cand_NEW6.json', 'CAELU07': 'cand_NEW7_full.json', 'CAELU08': 'cand_R1.json', 'CAELU09': 'cand_R2.json',
        'CAELU10': 'cand_CAELU10.json', 'CAELU11': 'cand_CAELU11.json', 'CAELU12': 'cand_CAELU12.json', 'CAELU13': 'cand_CAELU13.json'}


def validator(psv_text):
    import uuid
    b = uuid.uuid4().hex
    parts = [('ack', 'recheck validation only'), ('ac2', 'test@example.com'), ('obj_type', 'unclassified'), ('source', psv_text)]
    body = ''.join(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n' for k, v in parts) + f'--{b}--\r\n'
    req = urllib.request.Request('https://minorplanetcenter.net/submit_psv_test', data=body.encode(),
                                 headers={'Content-Type': f'multipart/form-data; boundary={b}', 'User-Agent': 'Mozilla/5.0'})
    t = urllib.request.urlopen(req, timeout=120).read().decode('utf-8', 'replace')
    return 'Submission ID' in t, re.sub(r'<[^>]+>', ' ', t).strip()[:200]


def audit(trk):
    psv = (DATA / 'mpc' / f'{trk}_ades.psv').read_text()
    data = json.load(open(DATA / 'mpc' / f'{trk}_data.json'))
    obs = orbit.parse(psv)
    problems = []
    if obs is None or len(obs['mjd']) != len(data['detections']):
        problems.append('position count differs from the data file')
    mids = np.array(sorted(d['mid'] for d in data['detections']))
    if obs is not None and np.max(np.abs(np.sort(obs['mjd']) - mids)) * 86400 > 0.02:
        problems.append('times are not the mid-exposure times')
    if obs is not None:
        starts = np.array(sorted(d['mjd'] for d in data['detections']))
        half = (mids - starts) * 86400
        if np.any(half < 10) or np.any(half > 300):           # DES deep fields use up to 400 s (half 200 s)
            problems.append(f'odd half-exposure offsets {half.min():.0f}-{half.max():.0f} s')
    names = re.findall(r'^! name (.+)$', psv[psv.index('# observers'):psv.index('# measurers')], re.M)
    bad = [n for n in names if not re.match(r"^([A-Z]\.(-[A-Z]\.)? )+[A-Z][\w'-]+$", n)]
    if not names or bad:
        problems.append(f'observer names not in MPC form: {bad or "none listed"}')
    if re.search(r'@|\bTeena\b|Harish|israel', psv, re.I):
        problems.append('personal data in the file')
    ok, msg = validator(psv)
    if not ok:
        problems.append(f'MPC validator: {msg}')
    return obs, names, problems


def one(trk, tries=3):
    import http.client, time
    for k in range(tries):                 # a cut-off download (IncompleteRead) is retried, not reported as a finding
        r = _one(trk)
        if not any('IncompleteRead' in p or 'errors 1' in p or 'RemoteDisconnected' in p for p in r['problems']):
            return r
        time.sleep(20 * (k + 1))
    return r


def _one(trk):
    out = dict(trk=trk, problems=[])
    try:
        obs, names, problems = audit(trk)
        out['problems'] += problems
        out['observers'] = names
        fit = orbit.fit(obs)
        out['orbit'] = dict(n=fit['n'], nights=fit['nights'], arc=round(fit['arc_days'], 1), rms=round(fit['rms'], 3),
                            max=round(fit['max_resid'], 3), **{k: round(v, 3) for k, v in fit['elements'].items()}, kind=fit['kind'])
        cand = json.load(open(DATA / CAND[trk]))
        # catalogue checks on the report's own positions (times already mid-exposure: no extra half-exposure shift)
        rows = [dict(mjd=float(m), ra=float(r), dec=float(d), err=float(e), exptime=0.0, filt='r')
                for m, r, d, e in zip(obs['mjd'], obs['ra'], obs['dec'], obs['err'])]
        v = vet.vet(rows, verbose=False)
        out['catalogues'] = dict(verdict=v['verdict'], skybot=[h for x in v['checks'].get('skybot', []) for h in x],
                                 mpchecker=[h for x in v['checks'].get('mpchecker', []) for h in x],
                                 itf=[(h['trk'], h['stn']) for h in v['checks'].get('itf', [])],
                                 jpl=v['checks'].get('jpl_match'), errors=v['errors'])
        if v['verdict'] != 'NEW':
            out['problems'].append(f"catalogue verdict {v['verdict']}")
        tw = twins.check(rows, DATA / 'mpcorb' / 'MPCORB.DAT.gz', say=lambda *a: None)
        out['twins'] = {k: tw[k] for k in ('twins', 'weak', 'flagged', 'matches', 'close_orbits')}
        if tw['matches'] or tw['close_orbits'] or tw['errors']:
            out['problems'].append(f"orbit gate: matches {tw['matches']} close {tw['close_orbits']} errors {len(tw['errors'])}")
        img = images.static_test(cand['rows'], cand['season'].split(':')[0], say=lambda *a: None)
        M = np.array(img['matrix'], float)
        off = M[~np.eye(len(M), dtype=bool)]
        out['images'] = dict(passed=img['passed'], diag=[round(x, 1) for x in np.diag(M)],
                             max_off=round(float(np.nanmax(np.abs(off))), 1) if np.isfinite(off).any() else None)
        if not img['passed']:
            out['problems'].append('image test failed')
    except Exception as e:
        out['problems'].append(f'ERROR {type(e).__name__}: {e}')
    print(f"{trk}: {'OK' if not out['problems'] else 'PROBLEMS ' + '; '.join(out['problems'])}", flush=True)
    return out


def duplicates(trks):
    """Two reports are the same object if one's orbit predicts the other's positions (< 30") on its nights."""
    fits, obs = {}, {}
    for t in trks:
        obs[t] = orbit.parse((DATA / 'mpc' / f'{t}_ades.psv').read_text())
        fits[t] = orbit.fit(obs[t])
    dup = []
    for a in trks:
        for b in trks:
            if a >= b:
                continue
            ra, dec, _ = orbit.predict(fits[a], obs[b]['mjd'], obs[b]['stn'])
            off = np.hypot(((ra - obs[b]['ra'] + 180) % 360 - 180) * np.cos(np.radians(obs[b]['dec'])), dec - obs[b]['dec']) * 3600
            if np.median(off) < 30:
                dup.append((a, b, round(float(np.median(off)), 1)))
    return dup


def main(argv):
    par = int(argv[argv.index('--parallel') + 1]) if '--parallel' in argv else 3
    trks = [a for a in argv if a.startswith('CAELU')] or sorted(CAND)
    dup = duplicates(trks)
    print('duplicate objects:', dup or 'none', flush=True)
    with ThreadPoolExecutor(par) as ex:
        res = list(ex.map(one, trks))
    json.dump(dict(duplicates=dup, results=res), open(DATA / 'mpc' / ('recheck.json' if len(trks) == len(CAND) else 'recheck_part.json'), 'w'), indent=1, default=str)
    print('summary:', sum(1 for r in res if not r['problems']), 'of', len(res), 'clean', flush=True)


if __name__ == '__main__':
    main(sys.argv[1:])
