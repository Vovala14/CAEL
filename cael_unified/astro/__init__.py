"""CAEL astro search: finding moving solar-system objects in public survey data without neural networks.

Modules:
- orbit: two-body orbit fitting from MPC 80-column or ADES lines (the chat skill uses it).
- catalogs: known-object lookups (IMCCE SkyBoT) and the MPC Isolated Tracklet File path search.
- search: the exact linear sky-motion fit over a distance grid, and the distant-body (TNO / Planet X) linker.
- mba: the faint fast-mover (asteroid) linker: tracklets, trapezoid links, triplet chains.
- decam, fetch_nsc, stream_ztf: survey data drivers (NOIRLab Source Catalog DR2, ZTF public alerts).
- inject: synthetic-body injection, to measure completeness.
- check_known, pick_unknown, scramble_test: vetting and the false-positive test.
- find_images, get_cutout, make_gif: archive images (NOIRLab Astro Data Archive).
- make_mpc: MPC report writer.
Data lives in CAEL_ASTRO_DATA (see paths.py). It needs astropy (requirements-astro.txt).
History: built during CAEL 0.4.6 development. It found U1 (MPC tracklet CAELU01), submitted 2026-11-25; see discoveries.json.
"""
