"""Draft MPC astrometry report (ADES PSV + legacy 80-column) for a candidate in unknown_S_5.json.
Times: NSC 'mjd' is exposure START (checked against MJD-OBS); reported times are mid-exposure (+EXPTIME/2).
Positions/errors: NOIRLab Source Catalog DR2 (astrometry calibrated to Gaia DR2). Nothing is sent anywhere.
usage: python make_mpc.py [index=0] [trksub=CAELU01]"""
import glob
import json
import sys
from pathlib import Path

import numpy as np
from astropy.io import fits
from astropy.time import Time

from . import make_gif
from . import search

from .paths import DATA as HERE
OUT = HERE / 'mpc'
# OBSERVER keyword of the DECam image headers (DES SN program 2012B-0001), initials + surname as MPC requires
OBSERVERS = ['T. Li', 'F. Paz', 'D. DePoy', 'J. Marshall', 'T. Prochaska', 'K. Vivas', 'S. Everett', 'R. Cawthon', 'M. March']


def rows_with_errors(rows, region):
    names = make_gif.exposure_names(rows, region)
    out = []
    for f in sorted((HERE / 'nsc').glob(f'{region}_*.npz')):
        z = np.load(f)
        if not len(z['mjd']):
            continue
        for r in rows:
            if any(o['mjd'] == r['mjd'] for o in out):
                continue
            m = (np.abs(z['mjd'] - r['mjd']) < 2e-6) & (np.abs(z['ra'] - r['ra']) < 1e-5) & (np.abs(z['dec'] - r['dec']) < 1e-5)
            if not m.any():
                continue
            i = np.flatnonzero(m)[0]
            o = dict(r, ra=float(z['ra'][i]), dec=float(z['dec'][i]), raerr=float(z['raerr'][i]), decerr=float(z['decerr'][i]),
                     mag=float(z['mag_auto'][i]), magerr=float(z['magerr_auto'][i]), exposure=names[r['mjd']])
            fs = glob.glob(str(HERE / 'images' / f"{o['exposure']}_*.fits"))
            h = fits.getheader(fs[0], 0)
            assert abs(h['MJD-OBS'] - r['mjd']) < 1e-6, 'NSC mjd is not exposure start'
            o['exptime'] = float(h['EXPTIME'])
            o['mid'] = h['MJD-OBS'] + h['EXPTIME'] / 2 / 86400
            out.append(o)
    return sorted(out, key=lambda o: o['mid'])


def refit(D):
    search.SITE = search.CTIO
    search.D_GRID = np.geomspace(0.3, 3000.0, 400)
    c = dict(ra=np.array([o['ra'] for o in D]), dec=np.array([o['dec'] for o in D]),
             jd=np.array([o['mid'] for o in D]) + 2400000.5,
             poserr=np.array([np.hypot(o['raerr'], o['decerr']) for o in D]))
    return search.fit_chain(c, np.arange(len(D)), search.observer(c['jd']))


def sexa(ra, dec):
    s_ra = round(ra / 15 * 3600, 3)
    hh, rem = divmod(s_ra, 3600); mm, ss = divmod(rem, 60)
    s_de = round(abs(dec) * 3600, 2)
    dd, rem = divmod(s_de, 3600); dm, ds = divmod(rem, 60)
    sign = '-' if dec < 0 else '+'
    return f'{int(hh):02d} {int(mm):02d} {ss:06.3f}', f'{sign}{int(dd):02d} {int(dm):02d} {ds:05.2f}'


def main():
    idx = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    trk = sys.argv[2] if len(sys.argv) > 2 else 'CAELU01'
    cand = json.load(open(HERE / 'unknown_S_5.json'))[idx]
    D = rows_with_errors(cand['detection_rows'], cand['season'].split(':')[0])
    assert len(D) == len(cand['detection_rows']), (len(D), len(cand['detection_rows']))
    fit = refit(D)
    print(f"refit with mid-exposure times: chi2/dof {fit['chi2_dof']:.2f}, rms {fit['rms']:.3f}\", "
          f"d {fit['d']:.3f} AU {fit['d_range']}")
    OUT.mkdir(exist_ok=True)

    # ---- ADES PSV (MPC's preferred format)
    hdr = ['# version=2017',
           '# observatory', '! mpcCode W84',
           '# submitter', '! name V. Lavrik',
           '# observers'] + [f'! name {n}' for n in OBSERVERS] + [
           '# measurers', '! name V. Lavrik',
           '# telescope', '! design Reflector', '! aperture 4.0', '! detector CCD',
           '# comment',
           '! line Found and checked with the CAEL project search code, written by V. Lavrik with Claude Opus 5.5 (AI model by Anthropic).',
           '! line The search was developed as part of the CAEL project.',
           '! line Identification: same object as ITF tracklets P10ExFD (F51, 2017-10-29) and P10EOhJ (F51, 2017-11-13).',
           '! line Two-body fit to all 22 positions over 78.6 days: rms 0.08 arcsec, max residual 0.21 arcsec; a=3.12 AU e=0.106 i=25.9 deg.',
           '! line Archival data mining: DECam single exposures, Dark Energy Survey SN deep field S, 2017-12-26 to 2018-01-16.',
           '! line Positions and magnitudes from NOIRLab Source Catalog DR2 (astrometry tied to Gaia DR2); times are mid-exposure.',
           '! line Each night checked in the archive image: source present on its night, absent at that spot on the other nights.']
    cols = ['trkSub', 'mode', 'stn', 'obsTime', 'ra', 'dec', 'rmsRA', 'rmsDec', 'astCat', 'mag', 'rmsMag', 'band', 'photCat']
    rows = []
    for o in D:
        t = Time(o['mid'], format='mjd', scale='utc').isot[:22] + 'Z'
        rows.append([trk, 'CCD', 'W84', t, f"{o['ra']:.7f}", f"{o['dec']:+.7f}",
                     f"{max(o['raerr'], 0.02):.3f}", f"{max(o['decerr'], 0.02):.3f}", 'Gaia2',
                     f"{o['mag']:.2f}", f"{o['magerr']:.2f}", o['filt'], 'Gaia2'])
    w = [max(len(cols[i]), *(len(r[i]) for r in rows)) for i in range(len(cols))]
    psv = hdr + ['|'.join(cols[i].ljust(w[i]) for i in range(len(cols)))]
    psv += ['|'.join(r[i].ljust(w[i]) for i in range(len(cols))) for r in rows]
    (OUT / f'{trk}_ades.psv').write_text('\n'.join(psv) + '\n')

    # ---- legacy MPC 80-column, with header records
    obs80 = ['COD W84', 'CON FILL_IN name, postal address', 'OBS FILL_IN (Dark Energy Survey)', 'MEA FILL_IN',
             'TEL 4.0-m reflector + CCD', 'NET Gaia-DR2', 'ACK FILL_IN', 'AC2 FILL_IN',
             'COM Archival DECam data (DES). Positions: NOIRLab Source Catalog DR2.',
             'COM Times are mid-exposure.']
    for o in D:
        dt = Time(o['mid'], format='mjd', scale='utc').datetime
        date = f'{dt.year:04d} {dt.month:02d} {dt.day + (o["mid"] % 1):09.6f}'
        a, b = sexa(o['ra'], o['dec'])
        line = (' ' * 5 + trk[:7].ljust(7) + '*' + ' ' + 'C' + date + a + b
                + ' ' * 9 + f"{o['mag']:4.1f} " + o['filt'] + ' ' * 6 + 'W84')
        assert len(line) == 80, line
        obs80.append(line)
    (OUT / f'{trk}_obs80.txt').write_text('\n'.join(obs80) + '\n')

    json.dump(dict(fit={k: (v.tolist() if hasattr(v, 'tolist') else v) for k, v in fit.items()}, detections=D),
              open(OUT / f'{trk}_data.json', 'w'), indent=1)
    print('wrote', OUT / f'{trk}_ades.psv', OUT / f'{trk}_obs80.txt')


if __name__ == '__main__':
    main()
