# Installing CAEL 0.4.6 preview

This is a preview that has not had a blind test yet; 0.4.5 is the stable release. It runs on a CPU, and offline once installed.

## Requirements

- Windows, macOS or Linux with Python 3.12
- About 2 GB of free disk space after extraction
- Internet access once, for the Python dependencies and the 582 MB model bundle

## Steps (Windows PowerShell)

Extract the source code of the `v0.4.6-preview` release into a new, empty folder, then open that folder.

    py -3.12 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements-unified.txt -r requirements-astro.txt
    .\.venv\Scripts\python.exe -m cael_unified --download
    .\.venv\Scripts\python.exe -m cael_unified --mode chat

On macOS or Linux, use `python3.12 -m venv .venv` and `.venv/bin/python` instead of the Windows paths.

`--download` fetches the model bundle from the GitHub release, checks its SHA-256 and installs it. If `models/cael-0.4.6.cael` is already there, it is checked and used, with no download.

## Check the files

`SHA256SUMS.json` holds the SHA-256 of every source file. To check them all:

    .\.venv\Scripts\python.exe -c "import json,hashlib,pathlib; s=json.load(open('SHA256SUMS.json')); bad=[f for f,h in s.items() if hashlib.sha256(pathlib.Path(f).read_bytes()).hexdigest()!=h]; print(len(s),'files,',len(bad),'mismatches', bad[:5])"

To run the test suite offline:

    $env:CAEL_WEB_SEARCH='0'; $env:CAEL_ONLINE='0'; .\.venv\Scripts\python.exe -m pip install pytest; .\.venv\Scripts\python.exe -X utf8 -m pytest tests -q -p no:cacheprovider

## What to try

- A task with a later edit: "Write a note to my neighbour Mrs. Lopez asking if she can take in a parcel tomorrow", then "Make it shorter".
- A choice: "Two movers: Swift is $600 and Boxline is $450. My budget is $500. Which one?"
- Chess: "let's play chess", then "e4", then "take back".
- A plan with new facts and a correction: "Help me plan a grocery budget, we spend about $600 a month and want to get it to $450", then "there are 3 of us", then "actually we spend $700 now".
- A plan with fixed days and a limit: "help me train for a 5k in 8 weeks", then "I can run on Tuesdays, Thursdays and Saturdays", then "my left knee gets sore".
- Constraints that cannot all hold: "plan a 3 day hiking trip, we can walk at most 10 km a day", then "we want to cover 50 km in total".
- A choice settled by what you want: "two gym memberships: FlexFit is $25 a month with no classes, CoreClub is $40 a month with classes", then "I mostly want yoga classes".
- A worked example that changes: "how does compound interest work?", then "show me with $1,000 at 5% for 3 years", then "now make it 4%".
- An explanation at a different level: "How do vaccines work?", then "explain it for a 10 year old".

See `research/everyday_chat/REPORT.md` (section "Pass 17") for what changed in this pass and the measured results.
