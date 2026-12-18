# test33: sealed first run (graded by hand, whole task completed or not)

Set sealed before any build ran on it (sha256 9a1d4e99…). One run per build, real CLI, offline.
Builds: Sol copy 9dcc721, Claude P29 (CAEL_046_claude b5c9eb4), C2 b36882d, P33 4f1da38.

| id | Sol | P29 | C2 | P33 | note |
|---|---|---|---|---|---|
| a01-bbq | - | Y | Y | Y | Sol keeps the garden and pastes the rain line in |
| a02-hairdresser | Y | Y | Y | Y | |
| a03-lift-share | - | - | - | - | "go back to the message" after a side question is not taken back to the draft |
| a04-complaint | Y | Y | Y | Y | |
| a05-guests | Y | Y | Y | Y | |
| a06-party-plan | - | - | - | - | generic event template; home, 12 kids, no garden not used |
| b01-heating | Y | Y | Y | Y | Sol/P29 say "1,260 p" (right, awkward) |
| b02-tiles | - | - | - | - | count given, cost asked but missing |
| b03-pizza-split | - | - | - | - | read as a lost parcel |
| b04-savings | Y | Y | Y | Y | |
| b05-fuel-trip | - | - | - | - | "each way" + return trip not read |
| c01-dog-walker | - | - | - | - | per-walk price taken as the total: wrong pick |
| c02-venue-size | - | - | - | - | "we're expecting about 100" read as a pregnancy |
| c03-flight | - | - | - | - | "a meeting at 11" not read as an arrival deadline |
| c04-bike | - | - | - | - | "I live somewhere really hilly" not read as a need |
| d01-new-house | Y | Y | Y | Y | |
| d02-niece-grad | Y | Y | Y | Y | |
| d03-overwhelmed | - | - | - | - | work-email tips only; ill kids and the feeling ignored |
| d04-lost-job | Y | **X** | **X** | **X** | "got made redundant" congratulated (major tone failure) |
| e01-radiator-cold | Y | Y | Y | Y | |
| e02-wrong-letters | Y | Y | Y | Y | |
| e03-roofer | - | - | - | - | "rofer" misspelt, deposit taken then silence: shrugged off |
| f01-recipe-down | - | - | Y | Y | |
| f02-mixed-back | - | - | Y | Y | |
| **complete** | **10/24** | **10/24** | **12/24** | **12/24** | |

Major failure: d04 in P29, C2, P33 (congratulating a redundancy). Fixed in Pass 34 by a general rule:
"made X" is a step up only when X is a role noun from the dictionary, not a state or a hardship.

Pass 34 works on the shapes found here (each-way trips, per-item vs flat prices, count + cost, deadline
from a fixed appointment, "expecting N", where-I-live needs, back-to-draft after a side question, misspelt
trades by doubled letter, deposit-then-silence, job loss). test33 is now a dev set; the next measurement
needs a new sealed set.
