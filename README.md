# CAEL 0.4.6 RC7

Local candidate for verification. CAEL uses symbolic solvers, automata, and local count-based retrieval. The archive includes the symbolic chess engine, book and evaluation parameters, the Astra pipeline, and the existing no-images model bundle.

## Quick start

Use Python 3.12. Extract into a new directory and run the following commands from the CAEL-0.4.6-rc7 folder.

    py -3.12 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements-unified.txt -r requirements-astro.txt
    .\.venv\Scripts\python.exe -m cael_unified --download
    .\.venv\Scripts\python.exe -m cael_unified --mode chat

The installer verifies and installs the model already included in the ZIP. Install dependencies before going offline. A previous checkout is unnecessary. Optional external retrieval collections and picture weights are outside this package.

Try a budget choice with named prices, or start chess with "let's play chess", enter "e4", then "take back". To fit an orbit, paste MPC or ADES observations across multiple nights. Use --log-choices to put decision diagnostics on stderr.

See RELEASE_0_4_6_RC7.md for verification and ASTRA_DATA.md for obtaining external inputs. LICENSE and NOTICE.md retain the CAEL Non-Commercial terms and third-party notices.
