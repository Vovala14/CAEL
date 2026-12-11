"""Hunt for never-reported asteroids in the DECam deep fields, end to end.

For each field and season: the asteroid linker (mba) finds high-quality chains on >= 3 nights. A quick SkyBoT check
at 72" drops the obvious known objects. Each survivor then goes through the full vetting (vet.vet: two-body orbit,
JPL, SkyBoT position+rate, and an MPC ITF joint-orbit link). NEW candidates are written to hunt_new.json and the
full log to hunt_log.json in CAEL_ASTRO_DATA. The fields where Pan-STARRS cannot look (E at Dec -43) go first.
usage: python -m cael_unified.astro.hunt [E C X S] [--min-nights 3] [--max-per-season 40] [--workers 4]
Seasons run in parallel worker processes; each loads only its own season file (CAEL_ASTRO_DATA/seasons)."""
import json
import sys
import time
from pathlib import Path

import numpy as np

from . import check_known, decam, mba, vet
from .paths import DATA


def rows_for(s, det):
    k = det[np.argsort(s['jd'][det])]
    return [dict(mjd=float(s['jd'][i] - 2400000.5), ra=float(s['ra'][i]), dec=float(s['dec'][i]), mag=float(s['magpsf'][i]),
                 filt='ugrizYV'[int(s['fid'][i])] if s['fid'][i] < 7 else 'r',
                 err=float(np.hypot(0.03, np.nan_to_num(s['poserr'][i], nan=0.2))) if 'poserr' in s else 0.1,
                 nsc_object=str(s['objectId'][i])) for i in k]


def run_season(job):
    """One season in its own worker process; an error is reported and leaves the season unfinished (entries None)."""
    try:
        return _run_season(job)
    except Exception as e:
        import traceback
        print(f'  {job[0]}: FAILED {type(e).__name__}: {e}', flush=True)
        traceback.print_exc()
        return job[0], None


def _run_season(job):
    """One season in its own worker process: link, quick-check, vet. Returns (key, entries)."""
    key, path, min_n, cap = job
    z = np.load(path, allow_pickle=False)
    s = {k: z[k] for k in z.files}
    t0 = time.time()
    T = mba.tracklets(s)
    L = mba.links(T, dmax=8.0) if len(T) else []
    ch = mba.chains(s, T, L) if len(L) else []
    cands = []
    for _, det, m in ch:
        r = mba.describe(s, det, m)
        if r['quality'] == 'high' and len(r['nights']) >= min_n:
            cands.append((len(r['nights']), r['detections'], -r['chi2_dof'], r, det))
    cands.sort(key=lambda x: x[:3], reverse=True)
    print(json.dumps(dict(season=key, tracklets=len(T), chains=len(ch), candidates=len(cands),
                          link_seconds=round(time.time() - t0, 1))), flush=True)
    entries = []
    for nn, nd, _, r, det in cands[:cap]:
        q = det[np.argsort(s['jd'][det])][len(det) // 2]
        try:
            if check_known.ident(s['jd'][q] - 2400000.5, s['ra'][q], s['dec'][q], 0.02):
                entries.append(dict(season=key, nights=r['nights'], mag=r['mag'], verdict='KNOWN_72'))
                continue
        except Exception as e:
            print(f'  {key}: skybot quick check failed: {type(e).__name__}', flush=True)
        rows = rows_for(s, det)
        try:
            v = vet.vet(rows, verbose=False, jpl=False)
        except Exception as e:
            print(f'  {key}: vet failed: {type(e).__name__} {e}', flush=True)
            continue
        entries.append(dict(season=key, nights=r['nights'], detections=nd, mag=r['mag'], verdict=v['verdict'],
                            orbit=v['orbit'], errors=v['errors'], itf=[(h['trk'], h['stn']) for h in v['checks'].get('itf', [])],
                            jpl_match=v['checks'].get('jpl_match'), rows=rows))
        print(f"  {key}: {v['verdict']} nights {r['nights']} mag {r['mag']} a={v['orbit']['elements']['a']:.3f}", flush=True)
    return key, entries


def revet(entry):
    try:
        v = vet.vet(entry['rows'], verbose=False, jpl=False)
    except Exception as e:
        print(f"  re-vet failed: {type(e).__name__} {e}", flush=True)
        return entry
    entry = dict(entry, verdict=v['verdict'], orbit=v.get('orbit', entry.get('orbit')), errors=v['errors'],
                 itf=[(h['trk'], h['stn']) for h in v['checks'].get('itf', [])], jpl_match=v['checks'].get('jpl_match'))
    print(f"  {entry['season']}: re-vet -> {entry['verdict']} nights {entry['nights']} mag {entry['mag']}", flush=True)
    return entry


def main(argv):
    regions = [a for a in argv if a in ('E', 'C', 'X', 'S')] or ['E', 'C', 'X', 'S']
    min_n = int(argv[argv.index('--min-nights') + 1]) if '--min-nights' in argv else 3
    cap = int(argv[argv.index('--max-per-season') + 1]) if '--max-per-season' in argv else 100
    workers = int(argv[argv.index('--workers') + 1]) if '--workers' in argv else 4
    log_f, new_f = DATA / 'hunt_log.json', DATA / 'hunt_shortlist.json'
    log = json.load(open(log_f)) if log_f.exists() else dict(done=[], vetted=[])
    new = json.load(open(new_f)) if new_f.exists() else []
    sdir = DATA / 'seasons'
    sdir.mkdir(exist_ok=True)
    jobs = []
    for region in regions:                       # split each field into per-season files once (low peak memory later)
        have = sorted(sdir.glob(f'{region}_*.npz'))
        if not have:
            c = decam.load(pattern=f'{region}_*.npz')
            for tag, s in decam.seasons(c):
                np.savez(sdir / f"{region}_{tag.replace(':', '-')}.npz", **s)
            del c
            have = sorted(sdir.glob(f'{region}_*.npz'))
        for f in have:
            key = f"{region}:{f.stem.split('_', 1)[1]}"
            if key not in log['done']:
                jobs.append((key, str(f), min_n, cap))
    jobs.sort(key=lambda j: Path(j[1]).stat().st_size)       # small seasons first: early results
    print(json.dumps(dict(seasons_to_do=len(jobs), workers=workers)), flush=True)
    from . import catalogs
    catalogs.itf_index(DATA / 'itf' / 'itf.txt.gz')          # build the shared ITF index once, before the workers
    from multiprocessing import Pool
    redo = [i for i, e in enumerate(log['vetted']) if e.get('verdict') in ('INCOMPLETE', 'NEW') and e.get('rows')]
    if redo:
        print(json.dumps(dict(revet=len(redo))), flush=True)
        with Pool(workers) as pool:
            for i, e in zip(redo, pool.map(revet, [log['vetted'][i] for i in redo])):
                log['vetted'][i] = e
                if e['verdict'] == 'SHORTLIST':
                    new.append(e)
                    print(f"  *** SHORTLIST: {e['season']} nights {e['nights']} mag {e['mag']}", flush=True)
        json.dump(new, open(new_f, 'w'), indent=1)
        json.dump(log, open(log_f, 'w'), indent=1)
    with Pool(workers, maxtasksperchild=1) as pool:          # a fresh process per season returns its memory
        for key, entries in pool.imap_unordered(run_season, jobs):
            if entries is None:
                continue                 # failed: stays out of 'done', so the next run retries it
            log['vetted'] += entries
            for e in entries:
                if e['verdict'] == 'SHORTLIST':
                    new.append(e)
                    print(f"  *** SHORTLIST: {key} nights {e['nights']} mag {e['mag']} a={e['orbit']['elements']['a']:.3f}", flush=True)
            log['done'].append(key)
            json.dump(new, open(new_f, 'w'), indent=1)
            json.dump(log, open(log_f, 'w'), indent=1)
    print('finished; NEW candidates:', len(new), flush=True)


if __name__ == '__main__':
    main(sys.argv[1:])
