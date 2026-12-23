"""Confirm shortlisted hunt candidates: full vetting with JPL (polite, two at a time), then the image test.
A candidate is NEW only if JPL has no match and the images pass. Results go to hunt_confirmed.json.
usage: python -m cael_unified.astro.confirm [--parallel 2]"""
import json
import sys

from . import images, vet
from .paths import DATA


def one(e):
    lines = []
    try:
        v = vet.vet(e['rows'], verbose=False)
        o = v.get('orbit') or e.get('orbit') or {}
        el = o.get('elements', {})
        lines.append(f"  orbit a={el.get('a', float('nan')):.3f} e={el.get('e', float('nan')):.3f} i={el.get('i', float('nan')):.2f} "
                     f"rms {o.get('rms', float('nan')):.3f}\"")
        lines.append(f"  SkyBoT: {[h for x in v['checks'].get('skybot', []) for h in x] or 'none'}; "
                     f"ITF links: {[(h['trk'], h['stn']) for h in v['checks'].get('itf', [])] or 'none'}; "
                     f"JPL match: {v['checks'].get('jpl_match') or 'none'}; errors: {v['errors'] or 'none'}")
        res = dict(e, verdict=v['verdict'], jpl_match=v['checks'].get('jpl_match'), errors=v['errors'], orbit=o)
        if v['verdict'] == 'NEW':
            try:
                img = images.static_test(e['rows'], e['season'].split(':')[0], say=lines.append)
                res['images'] = img
                res['verdict'] = 'NEW' if img['passed'] else 'IMAGE_FAIL'
                if res['verdict'] == 'NEW':      # last gate: known objects with similar or weakly determined orbits
                    from . import twins
                    tw = twins.check(e['rows'], DATA / 'mpcorb' / 'MPCORB.DAT.gz', say=lines.append)
                    res['twins'] = {k: tw[k] for k in ('twins', 'weak', 'flagged', 'matches', 'close_orbits', 'errors')}
                    if tw['matches'] or tw['close_orbits']:
                        res['verdict'] = 'KNOWN_ORBIT'
                    elif tw['errors']:
                        res['verdict'] = 'INCOMPLETE'
            except Exception as ex:
                res['verdict'] = 'IMAGE_ERROR'
                res['errors'] = dict(res['errors'], images=f'{type(ex).__name__} {ex}')
    except Exception as ex:
        res = dict(e, verdict='ERROR', errors={'vet': f'{type(ex).__name__} {ex}'})
    res['report'] = chr(10).join(lines)
    return res


def main(argv):
    par = int(argv[argv.index('--parallel') + 1]) if '--parallel' in argv else 2
    short = json.load(open(DATA / 'hunt_shortlist.json')) if (DATA / 'hunt_shortlist.json').exists() else []
    out_f = DATA / 'hunt_confirmed.json'
    done = json.load(open(out_f)) if out_f.exists() else []
    key = lambda d: (d['season'], d['mag'], tuple(d['nights']))
    seen = {key(d) for d in done if d['verdict'] not in ('INCOMPLETE', 'ERROR', 'IMAGE_ERROR', 'IMAGE_FAIL', 'NEW', 'KNOWN_ORBIT')}
    todo = [e for e in short if key(e) not in seen]
    print(f'{len(todo)} candidates to confirm', flush=True)
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(par) as ex:
        for res in ex.map(one, todo):
            print(f"candidate {res['season']} nights {res['nights']} mag {res['mag']} => {res['verdict']}", flush=True)
            print(res['report'], flush=True)
            done = [d for d in done if key(d) != key(res)] + [res]
            json.dump(done, open(out_f, 'w'), indent=1)


if __name__ == '__main__':
    main(sys.argv[1:])
