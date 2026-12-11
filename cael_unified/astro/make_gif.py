"""Animated GIF of a moving object from single DECam exposures (NOIRLab archive).
Per night: a fixed sky box centred on the object's mean position that night, one frame per exposure, so the
object visibly moves while stars stay put.  A small circle marks the measured position.
usage: python make_gif.py unknown_S_5.json [index=0] [half_arcsec=20]"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import get_cutout as g

from .paths import DATA as HERE


def exposure_names(rows, region):
    """NSC exposure name for each detection, from the local tiles (exact mjd match)."""
    names = {}
    for f in sorted((HERE / 'nsc').glob(f'{region}_*.npz')):
        z = np.load(f)
        if not len(z['mjd']):
            continue
        for r in rows:
            if r['mjd'] in names:
                continue
            m = np.abs(z['mjd'] - r['mjd']) < 2e-6
            if m.any():
                names[r['mjd']] = str(z['exposure'][np.flatnonzero(m)[0]])
    return names


def stretch(d):
    lo, hi = np.nanpercentile(d, 20), np.nanpercentile(d, 99.7)
    return (np.clip((d - lo) / max(hi - lo, 1e-9), 0, 1) ** 0.6 * 255).astype(np.uint8)


def main():
    cand = json.load(open(sys.argv[1]))[int(sys.argv[2]) if len(sys.argv) > 2 else 0]
    half = float(sys.argv[3]) if len(sys.argv) > 3 else 20
    region = cand['season'].split(':')[0]
    rows = cand['detection_rows']
    names = exposure_names(rows, region)
    frames, scale = [], 4
    nights = sorted({int(np.floor(r['mjd'] - 0.6)) for r in rows})
    for n in nights:
        nr = [r for r in rows if int(np.floor(r['mjd'] - 0.6)) == n]
        ra0 = float(np.mean([r['ra'] for r in nr])); dec0 = float(np.mean([r['dec'] for r in nr]))
        for r in nr:
            exp = names.get(r['mjd'])
            if not exp:
                continue
            try:
                cut = g.cutout(exp, ra0, dec0, half_arcsec=half)
            except IndexError:          # exposure not in the public archive
                cut = None
            if cut is None:
                continue
            img = Image.fromarray(stretch(cut['data'])[::-1]).resize((cut['data'].shape[1] * scale, cut['data'].shape[0] * scale), Image.NEAREST)
            img = img.convert('RGB')
            dr = ImageDraw.Draw(img)
            # object pixel position inside this cutout: offset from box centre in arcsec -> pixels
            dx = (r['ra'] - ra0) * np.cos(np.radians(dec0)) * 3600 / 0.263
            dy = (r['dec'] - dec0) * 3600 / 0.263
            # DECam images: orientation from WCS is not guaranteed north-up; use the WCS instead
            from astropy.io import fits
            from astropy.wcs import WCS
            with fits.open(cut['file']) as hl:
                hdu = [h for h in hl if h.data is not None][0]
                w = WCS(hdu.header)
                X0, Y0 = w.all_world2pix([[ra0, dec0]], 0)[0]
                X1, Y1 = w.all_world2pix([[r['ra'], r['dec']]], 0)[0]
            px = (cut['x'] + (X1 - X0)) * scale
            py = (cut['data'].shape[0] - 1 - (cut['y'] + (Y1 - Y0))) * scale
            R = 9 * scale / 2
            dr.ellipse([px - R, py - R, px + R, py + R], outline=(255, 80, 60), width=2)
            dr.rectangle([0, 0, img.width, 22], fill=(0, 0, 0))
            dr.text((6, 5), f"MJD {r['mjd']:.4f}  {r['filt']}  mag {r['mag']:.2f}  night {nights.index(n) + 1}/{len(nights)}",
                    fill=(255, 255, 255))
            frames.append(img)
            print('frame', exp, cut['ccd'], r['mjd'], flush=True)
    if not frames:
        print('no frames'); return
    W = max(f.width for f in frames); H = max(f.height for f in frames)
    frames = [f.resize((W, H)) for f in frames]
    out = HERE / (sys.argv[4] if len(sys.argv) > 4 else f"object_{region}_{int(rows[0]['mjd'])}.gif")
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=600, loop=0)
    print('wrote', out, len(frames), 'frames')


if __name__ == '__main__':
    main()
