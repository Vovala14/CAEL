# Chess opening book

The opening-book data in cael_unified/chess_engine/tables/book.json comes from the Lichess Broadcast Games export, credited to Lichess and tournament broadcast contributors.

Source and publisher terms: https://database.lichess.org/#broadcasts

The broadcast section specifies Creative Commons Attribution-ShareAlike 4.0 International. This is distinct from the CC0 terms used by other Lichess database exports. The packaged book data remains under CC BY-SA 4.0. See LICENSE-CC-BY-SA-4.0.txt in this directory.

CAEL prepared the PGNs by selecting qualifying standard games and initial positions, then aggregated the chess moves into counts and mean outcome per position and move. Rebuilding from the retained local prepared table of 6,311,746 moves at minimum count 5 reproduced all 77,428 positions and the packaged bytes (SHA-256 ce71c6f25bd7545efdcf9d1b91d33d7ba10d8372b6f07382ae2482cc7e0c0e71). The checked preparation log lists monthly Lichess broadcast PGNs. The source PGNs themselves are not included. The audit did not re-download and hash each monthly export.

The separate book terms do not change CAEL's own software license. The symbolic engine and evaluation parameter file are unchanged from the 0.4.5 package.
