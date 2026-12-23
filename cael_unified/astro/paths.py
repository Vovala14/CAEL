"""Where the astro search keeps downloaded data and results.

The data folder is set by the environment variable CAEL_ASTRO_DATA. It defaults to ~/.cael/astro.
It holds the nsc/ tiles, images/ cutouts, itf/ (the MPC Isolated Tracklet File), mpc/ reports and the
candidate JSON files. The code never writes into the package itself.
"""
import os
from pathlib import Path

DATA = Path(os.environ.get('CAEL_ASTRO_DATA') or Path.home() / '.cael' / 'astro')
DATA.mkdir(parents=True, exist_ok=True)
