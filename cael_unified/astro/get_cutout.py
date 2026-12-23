"""Single-exposure DECam cutouts from the NOIRLab Astro Data Archive (public, no login).
For an NSC exposure name and a sky position: find the archive file, read all CCD headers, pick the CCD containing
the position, download only that CCD (one HDU), cut a square around the position.
Downloads go to ./images (one CCD ~ 10-20 MB); usage from python: cutout(exposure, ra, dec, half_arcsec=30)"""
import html
import json
import re
import urllib.request
from pathlib import Path

import numpy as np
from astropy.io import fits
from astropy.wcs import WCS, FITSFixedWarning
import warnings

from . import find_images

warnings.simplefilter('ignore', FITSFixedWarning)
from .paths import DATA as HERE
IMG = HERE / 'images'
ARCH = 'https://astroarchive.noirlab.edu/api'


def get(url, timeout=600, tries=4):
    import time
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'research-script'})
            return urllib.request.urlopen(req, timeout=timeout).read()
        except Exception:
            if k == tries - 1:
                raise
            time.sleep(15 * (k + 1))


def md5_for(exposure):
    """exposure like c4d_170912_072030_ooi_r_ls9 -> md5 of that exact archive file."""
    base = exposure.split('_ooi')[0]
    hits = find_images.find([base])[base]
    exact = [h for h in hits if h['archive_filename'].split('/')[-1].startswith(exposure)]
    return (exact or hits)[0]['md5sum']


def headers(md5):
    cache = IMG / f'{md5}.hdr.json'
    if cache.exists():
        return json.load(open(cache))
    page = get(f'{ARCH}/header/{md5}/?hdus=all').decode('utf-8', 'replace')
    pairs = re.findall(r'<th><b>([^<]*)</b></th>\s*<td>(.*?)</td>', page, flags=re.S)
    hdus, cur = [], {}
    for k, v in pairs:
        k = k.strip(); v = html.unescape(v.strip())
        if k in ('SIMPLE', 'XTENSION') and cur:
            hdus.append(cur); cur = {}
        cur[k] = v
    if cur:
        hdus.append(cur)
    IMG.mkdir(exist_ok=True)
    json.dump(hdus, open(cache, 'w'))
    return hdus


def _num(v):
    try:
        return float(v)
    except ValueError:
        return v.strip("'").strip()


def ccd_for(hdus, ra, dec):
    for i, h in enumerate(hdus):
        if 'CTYPE1' not in h or 'NAXIS1' not in h:
            continue
        hd = fits.Header()
        for k, v in h.items():
            if k in ('COMMENT', 'HISTORY', '') or len(k) > 8:
                continue
            try:
                hd[k] = _num(v)
            except Exception:
                pass
        w = WCS(hd)
        x, y = w.all_world2pix([[ra, dec]], 0)[0]
        if 5 <= x < hd['NAXIS1'] - 5 and 5 <= y < hd['NAXIS2'] - 5:
            return i, h.get('EXTNAME', '').strip("'").strip(), (x, y)
    return None, None, None


def cutout(exposure, ra, dec, half_arcsec=30):
    md5 = md5_for(exposure)
    hdus = headers(md5)
    i, extname, xy = ccd_for(hdus, ra, dec)
    if i is None:
        return None
    f = IMG / f'{exposure}_{extname}.fits'
    if not f.exists():
        f.write_bytes(get(f'{ARCH}/retrieve/{md5}/?hdus=0,{i}', timeout=900))
    with fits.open(f) as hl:
        hdu = [h for h in hl if h.data is not None][0]
        w = WCS(hdu.header)
        x, y = w.all_world2pix([[ra, dec]], 0)[0]
        r = int(round(half_arcsec / 0.263))
        x0, y0 = int(round(x)), int(round(y))
        sub = hdu.data[max(0, y0 - r):y0 + r + 1, max(0, x0 - r):x0 + r + 1].astype(float)
        return dict(data=sub, x=x - max(0, x0 - r), y=y - max(0, y0 - r), ccd=extname, file=str(f),
                    filt=hl[0].header.get('FILTER', '')[:1], mjd=hl[0].header.get('MJD-OBS'), exptime=hl[0].header.get('EXPTIME'))
