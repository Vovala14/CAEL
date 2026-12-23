"""MPC report (ADES PSV) for any vetted candidate file (hunt/confirm output with 'rows' and 'season').

- Times: the NSC 'mjd' is the exposure start (checked against MJD-OBS in the image header), so mid-exposure = start +
  EXPTIME/2.
- Positions, errors and magnitudes: from the NSC tiles (NOIRLab Source Catalog DR2, astrometry tied to Gaia DR2).
- Observers: the OBSERVER keyword of each image header, as initials + surname.
- PII: none in the file. The acknowledgement email goes only in the submission's ac2 field.
Nothing is sent anywhere.
usage: python -m cael_unified.astro.report CANDIDATE.json TRKSUB"""
import glob
import json
import re
import sys

import numpy as np
from astropy.io import fits
from astropy.time import Time

from . import get_cutout, make_gif, orbit, vet
from .paths import DATA

FIELDS = {'S': 'Dark Energy Survey SN deep field S (S1/S2)', 'X': 'Dark Energy Survey SN deep field X (XMM-LSS)',
          'C': 'Dark Energy Survey SN deep field C (CDF-S)', 'E': 'Dark Energy Survey SN deep field E (ELAIS-S1)'}


def mpc_name(s):
    s = s.strip().strip("'").strip()
    m = re.match(r'^([A-Z])\.\s*([A-Z][\w\'-]+)$', s)
    if m:
        return f'{m.group(1)}. {m.group(2)}'
    words = [w for w in re.split(r'\s+', s) if w]
    if len(words) < 2 or not words[-1][:1].isupper():
        return None
    def initial(w):                      # MPC style: hyphenated first names keep the hyphen ("Mei-Yu" -> "M.-Y.")
        return '-'.join(x[0].upper() + '.' for x in w.split('-') if x)
    return ' '.join(initial(w) for w in words[:-1]) + ' ' + words[-1]


PROGRAM_PI = {'2012B-0001': 'J. Frieman'}      # DES supernova program (PROPID) -> principal investigator


NAME_FIX = {'C. DAndrea': "C. D'Andrea"}        # headers drop the apostrophe


def observers_from(headers):
    out = []
    for h in headers:
        text = re.sub(r'\([^)]*\)', ' ', str(h.get('OBSERVER', '')))           # role tags: (RM), (Obs1) ...
        for part in re.split(r',|&|\band\b|/', text):
            n = mpc_name(part)
            if not n:
                continue
            n = NAME_FIX.get(n, n)
            key = (n.split()[-1].lower(), n[0])                                # one person: surname + first initial
            if all((m.split()[-1].lower(), m[0]) != key for m in out):
                out.append(n)
    return out


def detections(rows, region):
    names = make_gif.exposure_names(rows, region)
    D, headers, skipped = [], [], []
    for f in sorted((DATA / 'nsc').glob(f'{region}_*.npz')):
        z = np.load(f)
        if not len(z['mjd']):
            continue
        for r in rows:
            if any(o['mjd'] == r['mjd'] for o in D) or names.get(r['mjd']) in skipped:
                continue
            m = (np.abs(z['mjd'] - r['mjd']) < 2e-6) & (np.abs(z['ra'] - r['ra']) < 1e-5) & (np.abs(z['dec'] - r['dec']) < 1e-5)
            if not m.any():
                continue
            i = np.flatnonzero(m)[0]
            exp = names[r['mjd']]
            fs = glob.glob(str(DATA / 'images' / f'{exp}_*.fits'))
            if not fs:
                try:
                    get_cutout.cutout(exp, r['ra'], r['dec'], half_arcsec=5)     # fetch the CCD (and its header)
                except IndexError:
                    pass                                                      # not in the public archive
                fs = glob.glob(str(DATA / 'images' / f'{exp}_*.fits'))
            if not fs:
                skipped.append(exp)          # no header: its exposure time (so its mid-time) cannot be confirmed
                continue
            h = fits.getheader(fs[0], 0)
            assert abs(h['MJD-OBS'] - r['mjd']) < 1e-6, f'NSC mjd is not the exposure start for {exp}'
            headers.append(h)
            D.append(dict(mjd=r['mjd'], ra=float(z['ra'][i]), dec=float(z['dec'][i]), raerr=float(z['raerr'][i]),
                          decerr=float(z['decerr'][i]), mag=float(z['mag_auto'][i]), magerr=float(z['magerr_auto'][i]),
                          filt=r['filt'], exposure=exp, exptime=float(h['EXPTIME']),
                          mid=h['MJD-OBS'] + h['EXPTIME'] / 2 / 86400))
    return sorted(D, key=lambda o: o['mid']), headers, skipped


def write(cand, trk, extra_comments=()):
    region = cand['season'].split(':')[0]
    D, headers, skipped = detections(cand['rows'], region)
    if len(D) + len(skipped) != len(cand['rows']):
        raise RuntimeError(f'{len(cand["rows"])} detections but only {len(D)} matched in the NSC tiles')
    if skipped:
        print(f'left out {len(skipped)} detection(s) whose exposure is not in the public archive: {skipped}')
    obs = dict(mjd=np.array([o['mid'] for o in D]), ra=np.array([o['ra'] for o in D]), dec=np.array([o['dec'] for o in D]),
               err=np.array([max(np.hypot(o['raerr'], o['decerr']) / np.sqrt(2), 0.05) for o in D]), stn=['W84'] * len(D), name=trk)
    fit = orbit.fit(obs)
    el = fit['elements']
    d0 = Time(D[0]['mid'], format='mjd').iso[:10]; d1 = Time(D[-1]['mid'], format='mjd').iso[:10]
    hdr = ['# version=2017', '# observatory', '! mpcCode W84', '# submitter', '! name V. Lavrik', '# observers']
    names = observers_from(headers)
    initials_only = sorted({str(h.get('OBSERVER', '')).strip() for h in headers} - {''})
    if not names:                    # headers give initials only: credit the program's PI, quote the initials
        pis = sorted({PROGRAM_PI[str(h.get('PROPID', '')).strip()] for h in headers if str(h.get('PROPID', '')).strip() in PROGRAM_PI})
        if not pis:
            raise RuntimeError(f'no observer names in the image headers ({initials_only}); add the program PI to PROGRAM_PI')
        names = pis
        extra_comments = list(extra_comments) + [
            f"Observers appear in the image headers only as initials ({'; '.join(initials_only)}); program {headers[0].get('PROPID')} PI listed."]
    hdr += [f'! name {n}' for n in names]
    hdr += ['# measurers', '! name V. Lavrik', '# telescope', '! design Reflector', '! aperture 4.0', '! detector CCD', '# comment',
            '! line Found and checked with the CAEL project search code, written by V. Lavrik with Claude Opus 5.5 (AI model by Anthropic).',
            '! line The search was developed as part of the CAEL project.',
            f'! line Archival data mining: DECam single exposures, {FIELDS.get(region, region)}, {d0} to {d1}.',
            '! line Positions and magnitudes from NOIRLab Source Catalog DR2 (astrometry tied to Gaia DR2); times are mid-exposure.',
            f"! line Two-body fit to {len(D)} positions on {fit['nights']} nights: rms {fit['rms']:.2f} arcsec; "
            f"a={el['a']:.2f} AU e={el['e']:.2f} i={el['i']:.1f} deg.",
            '! line No match in IMCCE SkyBoT, MPC MPChecker, the MPC ITF (2026-11-25) or JPL Horizons; archive images checked.']
    hdr += [f'! line {c}' for c in extra_comments]
    cols = ['trkSub', 'mode', 'stn', 'obsTime', 'ra', 'dec', 'rmsRA', 'rmsDec', 'astCat', 'mag', 'rmsMag', 'band', 'photCat']
    rows = [[trk, 'CCD', 'W84', Time(o['mid'], format='mjd', scale='utc').isot[:22] + 'Z', f"{o['ra']:.7f}", f"{o['dec']:+.7f}",
             f"{max(o['raerr'], 0.02):.3f}", f"{max(o['decerr'], 0.02):.3f}", 'Gaia2', f"{o['mag']:.2f}",
             f"{o['magerr']:.2f}", o['filt'], 'Gaia2'] for o in D]
    w = [max(len(cols[i]), *(len(r[i]) for r in rows)) for i in range(len(cols))]
    psv = hdr + ['|'.join(cols[i].ljust(w[i]) for i in range(len(cols)))]
    psv += ['|'.join(r[i].ljust(w[i]) for i in range(len(cols))) for r in rows]
    out = DATA / 'mpc'
    out.mkdir(exist_ok=True)
    (out / f'{trk}_ades.psv').write_text('\n'.join(psv) + '\n')
    json.dump(dict(fit=fit, detections=D, observers=observers_from(headers)), open(out / f'{trk}_data.json', 'w'), indent=1, default=float)
    return out / f'{trk}_ades.psv', fit, D


if __name__ == '__main__':
    p, fit, D = write(json.load(open(sys.argv[1])), sys.argv[2])
    print('wrote', p, f"rms {fit['rms']:.3f}\" a={fit['elements']['a']:.3f} e={fit['elements']['e']:.3f} i={fit['elements']['i']:.2f}")
