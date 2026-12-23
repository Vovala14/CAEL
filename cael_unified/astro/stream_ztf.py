"""Stream ZTF public alert tarballs (ztf.uw.edu/alerts/public) and keep only the detection record of each alert.
The tarball (5-15 GB, mostly image stamps) is never written to disk; one compact .npz per night is.
usage: python stream_ztf.py 20261102 20261103 ...   (nights processed 8 at a time)"""
import sys
import tarfile
import time
import urllib.request
from multiprocessing import Pool
from pathlib import Path

import fastavro
import numpy as np

from .paths import DATA
OUT = DATA / 'nights'
URL = 'https://ztf.uw.edu/alerts/public/ztf_public_{}.tar.gz'
FIELDS = ['jd', 'ra', 'dec', 'magpsf', 'sigmapsf', 'fid', 'rb', 'drb', 'ndethist', 'jdstarthist', 'ssdistnr', 'ssmagnr',
          'distpsnr1', 'sgscore1', 'nbad', 'fwhm', 'elong', 'field', 'rcid', 'programid', 'distnr', 'magnr', 'diffmaglim']


def night(tag):
    dst = OUT / f'{tag}.npz'
    if dst.exists():
        return tag, 'cached'
    for attempt in range(3):
        rows, ids, pos, sso = [], [], [], []
        t0 = time.time()
        try:
            req = urllib.request.Request(URL.format(tag), headers={'User-Agent': 'research-script'})
            with urllib.request.urlopen(req, timeout=120) as resp, tarfile.open(fileobj=resp, mode='r|gz') as tar:
                for m in tar:
                    if not m.isfile():
                        continue
                    f = tar.extractfile(m)
                    for rec in fastavro.reader(f):
                        c = rec['candidate']
                        rows.append([np.nan if c.get(k) is None else c[k] for k in FIELDS])
                        pos.append(c.get('isdiffpos') in ('t', '1'))
                        sso.append(c.get('ssnamenr') or '')
                        ids.append(rec['objectId'])
            a = np.array(rows, dtype=np.float64)
            np.savez_compressed(dst, data=a, fields=np.array(FIELDS), objectId=np.array(ids), positive=np.array(pos),
                                ssnamenr=np.array(sso))
            return tag, f'{len(rows)} alerts in {time.time() - t0:.0f} s'
        except Exception as e:  # dropped connection: start the night again
            err = f'{type(e).__name__}: {e}'
            time.sleep(10)
    return tag, 'FAILED ' + err


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    with Pool(8) as p:
        for tag, msg in p.imap_unordered(night, sys.argv[1:]):
            print(tag, msg, flush=True)
