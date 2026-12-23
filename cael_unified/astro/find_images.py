"""Find NOIRLab archive image files (instcal, ooi) for given DECam exposure names.  usage: python find_images.py c4d_170912_072030 ..."""
import json
import sys
import urllib.request

API = 'https://astroarchive.noirlab.edu/api/adv_search/find/?limit=5000&rectype=file'


def search_day(caldat):
    body = json.dumps({"outfields": ["md5sum", "archive_filename", "prod_type", "dateobs_center", "ifilter", "exposure"],
                       "search": [["instrument", "decam"], ["caldat", caldat, caldat], ["proc_type", "instcal"]]}).encode()
    req = urllib.request.Request(API, data=body, headers={'Content-Type': 'application/json', 'User-Agent': 'research-script'})
    return json.loads(urllib.request.urlopen(req, timeout=300).read())[1:]


def find(names):
    out = {}
    days = {}
    for n in names:
        yy, mm, dd = n[4:6], n[6:8], n[8:10]
        import datetime
        d = datetime.date(2000 + int(yy), int(mm), int(dd)) - datetime.timedelta(days=1)   # caldat = local evening date
        days.setdefault(d.isoformat(), []).append(n)
    for day, ns in days.items():
        rows = search_day(day)
        for n in ns:
            hits = [r for r in rows if r['archive_filename'].split('/')[-1].startswith(n + '_ooi') and r['prod_type'] == 'image']
            out[n] = hits
    return out


if __name__ == '__main__':
    res = find(sys.argv[1:])
    for n, h in res.items():
        print(n, [(x['archive_filename'].split('/')[-1], x['md5sum'], x.get('exposure')) for x in h])
    json.dump(res, open('images_found.json', 'w'), indent=1)
