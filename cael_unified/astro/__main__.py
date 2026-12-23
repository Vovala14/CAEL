"""python -m cael_unified.astro orbit FILE            fit an orbit to MPC 80-column / ADES PSV lines
   python -m cael_unified.astro known MJD RA DEC [STN] [RADIUS_DEG]   known bodies there (IMCCE SkyBoT)
   python -m cael_unified.astro itf FILE ITF.gz      unlinked MPC ITF tracklets along FILE's orbit
Pipeline steps are modules of their own: python -m cael_unified.astro.fetch_nsc / .decam / .mba / .pick_unknown /
.make_gif / .make_mpc (data in CAEL_ASTRO_DATA)."""
import json
import sys

from . import catalogs, orbit


def main(argv):
    if len(argv) < 2:
        print(__doc__); return 2
    cmd = argv[0]
    if cmd == 'orbit':
        r = orbit.fit(orbit.parse(open(argv[1], encoding='utf-8').read()))
        print(json.dumps(r, indent=1) if r else 'need >= 3 observations on >= 2 nights'); return 0
    if cmd == 'known':
        mjd, ra, dec = (float(x) for x in argv[1:4])
        rows = catalogs.skybot(mjd, ra, dec, float(argv[5]) if len(argv) > 5 else 0.05, argv[4] if len(argv) > 4 else '500')
        for r in rows:
            print(f"{r['sep_arcsec']:8.1f}\"  {r.get('Num')} {r.get('Name')}  V {r.get('Mv')}  {r.get('Class')}")
        return 0
    if cmd == 'itf':
        r = orbit.fit(orbit.parse(open(argv[1], encoding='utf-8').read()))
        for h in catalogs.itf_path(r, argv[2]):
            print(f"{h['trk']} {h['stn']} MJD {h['mjd']:.3f} offset {h['offset']:.1f}\"")
        return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
