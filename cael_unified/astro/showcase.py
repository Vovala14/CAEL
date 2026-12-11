"""Readable pictures of a faint moving object.

For each night: (left) every exposure of that night shifted onto the object's motion and averaged (shift-and-stack),
lightly smoothed, sky-scaled; (right) the same patch of sky minus an image of it taken on another night, so stars
cancel and the mover remains. Two short ticks point at the object instead of a circle covering it.
usage: python -m cael_unified.astro.showcase CANDIDATE.json OUT.png [half_arcsec=12]"""
import json
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from . import get_cutout, images, make_gif

PIX = 0.263


def _cut(exp, ra, dec, half):
    try:
        return get_cutout.cutout(exp, ra, dec, half_arcsec=half)
    except IndexError:
        return None


def _centered(cut, n):
    """Shift a cutout so (x, y) of the target sits at the exact centre of an n x n array."""
    d = np.nan_to_num(cut['data'].astype(float), nan=np.nanmedian(cut['data']))
    d = d - np.median(d)
    c = (n - 1) / 2
    out = np.zeros((n, n))
    sh = ndimage.shift(d, (c - cut['y'], c - cut['x']), order=1, mode='constant', cval=0.0)
    out[:min(n, sh.shape[0]), :min(n, sh.shape[1])] = sh[:n, :n]
    return out


def _stretch(a, lo_sig=-1.5, hi_sig=7.0):
    sky = np.median(a); sig = 1.4826 * np.median(np.abs(a - sky)) or 1.0
    x = np.clip((a - sky - lo_sig * sig) / ((hi_sig - lo_sig) * sig), 0, 1)
    return (np.arcsinh(6 * x) / np.arcsinh(6) * 255).astype(np.uint8)


def _panel(arr, scale, label):
    im = Image.fromarray(_stretch(arr)[::-1]).resize((arr.shape[1] * scale, arr.shape[0] * scale), Image.LANCZOS).convert('RGB')
    dr = ImageDraw.Draw(im)
    cx, cy = im.width / 2, im.height / 2
    g, L = 7 * scale, 6 * scale                      # gap around the object, tick length
    for dx, dy in ((1, 0), (0, -1)):
        dr.line([cx + dx * g, cy + dy * g, cx + dx * (g + L), cy + dy * (g + L)], fill=(255, 90, 60), width=3)
    dr.rectangle([0, 0, im.width, 18], fill=(0, 0, 0))
    dr.text((5, 3), label, fill=(255, 255, 255))
    return im


def make(cand, out, half=12.0, scale=5):
    rows = cand['rows']; region = cand['season'].split(':')[0]
    names = make_gif.exposure_names(rows, region)
    nights = images._nights(rows)
    n = int(2 * round(half / PIX) + 1)
    night_t = [float(np.mean([r['mjd'] for r in nt])) for nt in nights]
    panels = []
    for k, nt in enumerate(nights):
        stack = []
        for r in nt:
            cut = _cut(names.get(r['mjd']), r['ra'], r['dec'], half + 2)
            if cut is not None:
                stack.append(_centered(cut, n))
        if not stack:
            continue
        img = ndimage.gaussian_filter(np.mean(stack, 0), 1.0)
        # same sky patch on another night (object elsewhere), for the difference view
        ra0, dec0 = float(np.mean([r['ra'] for r in nt])), float(np.mean([r['dec'] for r in nt]))
        ref = None
        cover = images.covering_exposures(region, ra0, dec0, night_t)
        for j in sorted(range(len(nights)), key=lambda j: -abs(night_t[j] - night_t[k])):
            if j == k:
                continue
            for exp in cover.get(j, [])[:3]:
                cut = _cut(exp, ra0, dec0, half + 2)
                if cut is not None:
                    ref = _centered(cut, n); break
            if ref is not None:
                break
        mid = nt[len(nt) // 2]
        from astropy.time import Time
        date = Time(mid['mjd'], format='mjd').iso[:10]
        left = _panel(img, scale, f'{date}  stack of {len(stack)}  mag {np.median([r["mag"] for r in nt]):.1f}')
        if ref is not None:
            diff = ndimage.gaussian_filter(np.mean(stack, 0) - ref, 1.0)
            right = _panel(diff, scale, f'{date}  minus another night')
        else:
            right = Image.new('RGB', left.size, (0, 0, 0))
        row = Image.new('RGB', (left.width * 2 + 6, left.height), (40, 40, 40))
        row.paste(left, (0, 0)); row.paste(right, (left.width + 6, 0))
        panels.append(row)
    cols = 2
    W, H = panels[0].size
    rows_n = (len(panels) + cols - 1) // cols
    sheet = Image.new('RGB', (cols * W + (cols - 1) * 10, rows_n * H + (rows_n - 1) * 10), (20, 20, 20))
    for i, p in enumerate(panels):
        sheet.paste(p, ((i % cols) * (W + 10), (i // cols) * (H + 10)))
    sheet.save(out)
    return out, len(panels)


if __name__ == '__main__':
    c = json.load(open(sys.argv[1]))
    print(make(c, sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 12.0))
