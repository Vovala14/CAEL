# CAEL 0.4.6 preview

A preview of CAEL 0.4.6. **It has not had a blind test yet**, so 0.4.5 remains the stable release. CAEL replies with symbolic solvers, automata and count-based retrieval: no neural network, on a CPU. This tree includes the chess engine and Astra, the asteroid search and orbit pipeline. The program reports its internal version as `0.4.6rc7`.

## Quick start

Use Python 3.12. Download the source of the `v0.4.6-preview` release (or clone that tag) and run these commands from its folder.

    py -3.12 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements-unified.txt -r requirements-astro.txt
    .\.venv\Scripts\python.exe -m cael_unified --download
    .\.venv\Scripts\python.exe -m cael_unified --mode chat

`--download` fetches the 582 MB model bundle from the same GitHub release, checks its SHA-256 and installs it. If you already have `cael-0.4.6.cael`, put it in `models/` first and nothing is downloaded. After that CAEL can run offline.

Try a budget choice with named prices, or start chess with "let's play chess", enter "e4", then "take back". To fit an orbit, paste MPC or ADES observations across multiple nights. Use --log-choices to put decision diagnostics on stderr.

See RELEASE_0_4_6_PREVIEW.md for what is new and how it was tested, and ASTRA_DATA.md for obtaining external survey inputs. LICENSE and NOTICE.md retain the CAEL Non-Commercial terms and third-party notices.
