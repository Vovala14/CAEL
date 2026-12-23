"""Image check for a moving-object candidate, using single DECam exposures from the NOIRLab archive.

static_test(rows, region): for every night i, it measures aperture flux at night i's position in one exposure from
every night j. A real mover shows a source only where i == j (the diagonal). A static star or galaxy shows up at its
position on every night, and an artefact on one exposure won't repeat across the night's other exposures, so
the night's own exposures are checked as well.
Returns the SNR matrix, the per-exposure on-night SNRs and a pass/fail verdict."""
import numpy as np

from . import get_cutout, make_gif

APER = 1.3      # aperture radius, arcsec
ANNULUS = (4.0, 7.0)
PIX = 0.263


def snr_at(cut):
    d = cut['data']
    yy, xx = np.indices(d.shape)
    r = np.hypot(xx - cut['x'], yy - cut['y']) * PIX
    ap = r <= APER
    ann = (r >= ANNULUS[0]) & (r <= ANNULUS[1]) & np.isfinite(d)
    if ap.sum() < 5 or ann.sum() < 30:
        return float('nan')
    bg = np.nanmedian(d[ann])
    sig = 1.4826 * np.nanmedian(np.abs(d[ann] - bg))
    flux = np.nansum(d[ap] - bg)
    return float(flux / (sig * np.sqrt(ap.sum()))) if sig > 0 else float('nan')


def _nights(rows):
    t = np.array([r['mjd'] for r in rows]); order = np.argsort(t)
    groups, cur = [], [order[0]]
    for a, b in zip(order[:-1], order[1:]):
        if t[b] - t[a] > 0.3:
            groups.append(cur); cur = []
        cur.append(b)
    groups.append(cur)
    return [[rows[i] for i in g] for g in groups]


def _cut(exp, ra, dec):
    """Cutout, or None when the exposure is not in the public archive (some NSC exposure versions are not)."""
    if not exp:
        return None
    try:
        return get_cutout.cutout(exp, ra, dec, half_arcsec=12)
    except IndexError:
        return None


def covering_exposures(region, ra, dec, night_mjds, radius_deg=0.03):
    """For each night (mjd), DECam exposures from the local NSC tiles with any detection within radius_deg of (ra, dec):
    those exposures cover the position that night. Returns {night_index: [exposure names, r/i/z/g order]}."""
    from .paths import DATA
    want = {}
    for f in sorted((DATA / 'nsc').glob(f'{region}_*.npz')):
        z = np.load(f)
        if not len(z['mjd']):
            continue
        near = (np.abs(z['dec'] - dec) < radius_deg) & (np.abs((z['ra'] - ra) * np.cos(np.radians(dec))) < radius_deg)
        for i, t in enumerate(night_mjds):
            m = near & (np.abs(z['mjd'] - t) < 0.3)
            for e, flt in zip(z['exposure'][m], z['filter'][m]):
                want.setdefault(i, {})[str(e)] = str(flt)[:1]
    pref = {'r': 0, 'i': 1, 'z': 2, 'g': 3}
    return {i: sorted(d, key=lambda e: pref.get(d[e], 9)) for i, d in want.items()}


def night_exposures(region, night_mjds):
    """Every exposure of the field on each night (from the NSC tiles), in r/i/z/g order."""
    from .paths import DATA
    want = {}
    for f in sorted((DATA / 'nsc').glob(f'{region}_*.npz')):
        z = np.load(f)
        if not len(z['mjd']):
            continue
        for i, t in enumerate(night_mjds):
            m = np.abs(z['mjd'] - t) < 0.3
            for e, flt in zip(z['exposure'][m], z['filter'][m]):
                want.setdefault(i, {})[str(e)] = str(flt)[:1]
    pref = {'r': 0, 'i': 1, 'z': 2, 'g': 3}
    return {i: sorted(d, key=lambda e: pref.get(d[e], 9)) for i, d in want.items()}


def contains(exp, ra, dec):
    """Does any CCD of this exposure contain (ra, dec)? Uses the archive headers only (no image download)."""
    try:
        md5 = get_cutout.md5_for(exp)
        return get_cutout.ccd_for(get_cutout.headers(md5), ra, dec)[0] is not None
    except Exception:
        return False


def static_test(rows, region, on_min=5.0, off_max=3.0, say=print):
    names = make_gif.exposure_names(rows, region)
    nights = _nights(rows)
    pos = [(float(np.mean([r['ra'] for r in n])), float(np.mean([r['dec'] for r in n]))) for n in nights]
    # one reference exposure per night (prefer r, then i, z, g), plus all of the night's own exposures for the diagonal
    pref = {'r': 0, 'i': 1, 'z': 2, 'g': 3}
    ref = []
    for n in nights:                     # the best-filter exposure that the archive actually has
        avail = [r for r in sorted(n, key=lambda r: pref.get(r.get('filt'), 9)) if _cut(names.get(r['mjd']), r['ra'], r['dec']) is not None]
        ref.append(avail[0] if avail else None)
    M = np.full((len(nights), len(nights)), np.nan)
    night_t = [float(np.mean([r['mjd'] for r in n])) for n in nights]
    all_nights = None
    for i, (ra, dec) in enumerate(pos):
        cover = covering_exposures(region, ra, dec, night_t)
        for j in range(len(nights)):
            if i == j:
                rj = ref[j]
                cut = _cut(names.get(rj['mjd']), rj['ra'], rj['dec']) if rj else None
            else:                        # night i's position in an image from night j that covers it
                cut = None
                for exp in cover.get(j, [])[:4]:
                    cut = _cut(exp, ra, dec)
                    if cut is not None:
                        break
                if cut is None:          # no nearby detection that night: search the night's exposures by footprint
                    if all_nights is None:
                        all_nights = night_exposures(region, night_t)
                    tried = 0
                    for exp in all_nights.get(j, []):
                        if tried >= 25:
                            break
                        tried += 1
                        if contains(exp, ra, dec):
                            cut = _cut(exp, ra, dec)
                            if cut is not None:
                                break
            if cut is not None:
                M[i, j] = snr_at(cut)
    own = []
    for n in nights:
        for r in n:
            cut = _cut(names.get(r['mjd']), r['ra'], r['dec'])
            own.append(snr_at(cut) if cut is not None else float('nan'))
    diag = np.diag(M)
    off = M[~np.eye(len(M), dtype=bool)]
    offdiag = np.where(np.eye(len(M), dtype=bool), np.nan, M)
    each_row_checked = all(np.isfinite(offdiag[i]).any() for i in range(len(M)))   # every night's position seen on another night
    ok = bool(np.all(np.isfinite(diag)) and np.all(diag >= on_min) and np.all(off[np.isfinite(off)] < off_max)
              and each_row_checked and np.nanmedian(own) >= on_min)
    say('  image SNR matrix (row = night position, column = night image):')
    for i in range(len(M)):
        say('   ' + ' '.join(f'{v:7.1f}' for v in M[i]))
    say(f"  own-exposure SNRs: {[round(v, 1) for v in own]} -> {'PASS' if ok else 'FAIL'}")
    return dict(matrix=M.tolist(), own=own, passed=ok)
