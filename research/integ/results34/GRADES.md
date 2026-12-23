# test34: sealed first run (graded by hand, whole task completed or not)

Sealed 210aa574… before any build ran on it. One run per build, real CLI, offline.
Builds: Sol copy 9dcc721, Claude P29 (b5c9eb4), C2 b36882d, P34 3482fd3.

| id | Sol | P29 | C2 | P34 | note |
|---|---|---|---|---|---|
| a01-babysitter | Y | Y | Y | Y | |
| a02-school-absence | - | - | - | - | "write an email … with a temperature" answered as fever advice |
| a03-car-share | - | - | - | - | petrol question unknown offline; "ok back to the message" not taken as back-to |
| a04-landlord-repair | - | - | - | - | "asking him to fix" rendered "You to fix … Too." (garbled draft) |
| a05-thank-you | - | - | - | - | card text echoes the request; name and child not used |
| a06-dinner-plan | - | - | - | - | generic plan; vegan guest and 2-hour kitchen window not used |
| b01-carpet | Y | Y | Y | Y | |
| b02-gym | **X** | **X** | **X** | **X** | wrong sum (£780 added; saving is £60) |
| b03-bill-split | - | - | - | - | split from an earlier turn plus 2 more people not done |
| b04-commute | X | X | Y | **X** | 3 days a week ignored (30.42 days) in Sol/P29/P34 |
| b05-water | - | - | - | - | answered with eye-care tips; ml to litres not done |
| c01-broadband | - | - | - | Y | overall cost over the contract |
| c02-plumber | - | - | - | Y | hourly × hours vs flat |
| c03-bus | - | - | - | Y | shift start as deadline |
| c04-laptop | - | - | - | - | "rarely near a plug" not linked to battery |
| d01-engaged-friend | Y | Y | Y | Y | ("you must be pleased" fine) |
| d02-passed-test | Y | Y | Y | Y | |
| d03-lonely | **X** | **X** | **X** | **X** | "Ouch, that's annoying" to loneliness |
| d04-dog-died | **X** | **X** | **X** | **X** | pet put down answered with old-pet care tips |
| e01-washing-machine | Y | Y | Y | Y | |
| e02-neighbour-hedge | Y | Y | Y | Y | council + put it in writing |
| e03-builder | **X** | **X** | **X** | **X** | "bilder took half the money" answered as a budget squeeze |
| f01-recipe-up | - | - | - | - | "makes 8 … need 20" not scaled |
| f02-switch-back | - | - | - | - | roast time unknown offline (C2/P34 finish the draft) |
| **complete** | **6/24** | **6/24** | **7/24** | **9/24** | |

Not ready: far below 12 of 18, with major failures (wrong sum, grief and loneliness tone, money dispute
misread). Pass 35 works on the causes, generally; test34 becomes a dev set from here.
