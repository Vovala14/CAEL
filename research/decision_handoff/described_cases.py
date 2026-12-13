"""Options named by description, not by a proper name (written before any run; sealed by described.sha256).

'same' variants must all give `answer`; each 'flip' changes one decisive fact. An answer is matched against the reply
as "I'd choose the <answer>" (case-insensitive) or, for 'neither'/'ask'/'tie-or-X', as in the invariance sets.
"""
GROUPS = [
    dict(id='rooms-access', answer='studio', same=[
        'We need a meeting room for Thursday and one guest uses a wheelchair. The upstairs room is $120 and there is no lift. The studio by reception is $150 and is step-free. Our budget is $200. Which room should we book?',
        'Budget $200, and we need step-free access for a wheelchair user. Option one: the studio by reception, $150, level entry. Option two: the upstairs room, $120, stairs only. Which one?',
        'Should we take the upstairs room ($120, no lift) or the studio by reception ($150, step-free)? A guest uses a wheelchair and we can spend up to $200.',
    ], flip=[('We need a meeting room for Thursday and one guest uses a wheelchair. The upstairs room is $120 and has a lift. The studio by reception is $150 and is step-free. Our budget is $140. Which room should we book?', 'upstairs room')]),
    dict(id='flats-budget', answer='flat on Elm Street', same=[
        'Two flats to rent. The flat on Elm Street is $1,100 a month. The one above the bakery is $1,350 a month. I can pay at most $1,200. Which should I take?',
        'My rent limit is $1,200. The one above the bakery asks $1,350; the flat on Elm Street asks $1,100. Which flat?',
    ], flip=[('Two flats to rent. The flat on Elm Street is $1,300 a month. The one above the bakery is $1,150 a month. I can pay at most $1,200. Which should I take?', 'one above the bakery')]),
    dict(id='cakes-deadline', answer='bakery downtown', same=[
        'Birthday cake needed by Saturday. The bakery downtown can have it ready Friday for $45. The home baker my friend recommended can do it Sunday for $30. Which one?',
        'The home baker my friend recommended: $30, ready Sunday. The bakery downtown: $45, ready Friday. The party is Saturday so it must be ready by then. Which should I order from?',
    ], flip=[('Birthday cake needed by Saturday. The bakery downtown can have it ready Friday for $45. The home baker my friend recommended can do it Thursday for $30. Which one?', 'tie-or-home baker')]),
    dict(id='seats-tables', answer='long table', same=[
        'We are 9 people. The round table near the window seats 6. The long table at the back seats 10. Which table should we ask for?',
        'Party of 9 tonight. Long table at the back: 10 seats. Round table near the window: 6 seats. Which one?',
    ], flip=[('We are 5 people. The round table near the window seats 6. The long table at the back seats 4. Which table should we ask for?', 'round table')]),
    dict(id='three-described', answer='smaller hall', same=[
        'Venue for 40 guests, budget $900. The big hall costs $1,200 and holds 200. The smaller hall costs $800 and holds 60. The garden tent costs $600 and holds 30. Which venue?',
        'Which venue for 40 guests if we can spend up to $900? Garden tent: $600, fits 30. Smaller hall: $800, fits 60. Big hall: $1,200, fits 200.',
    ], flip=[('Venue for 40 guests, budget $900. The big hall costs $1,200 and holds 200. The smaller hall costs $800 and holds 60. The garden tent costs $600 and holds 50. Which venue?', 'tie-or-garden tent')]),
    dict(id='mixed-name-described', answer='Copperleaf', same=[
        'Dinner spot for 4 by 8 pm, budget $160. Copperleaf has a table at 7 pm for about $140. The place across the street has a table at 9 pm for about $100. Which one?',
    ], flip=[('Dinner spot for 4 by 8 pm, budget $160. Copperleaf has a table at 7 pm for about $190. The place across the street has a table at 7:30 pm for about $100. Which one?', 'place across the street')]),
    dict(id='none-fits', answer='neither', same=[
        'Hotel for my mum, who cannot manage stairs. The cheap one by the station has no lift. The seaside hotel is step-free but costs $260 a night. Her limit is $180. Which hotel?',
    ], flip=[('Hotel for my mum, who cannot manage stairs. The cheap one by the station has a lift. The seaside hotel is step-free but costs $260 a night. Her limit is $180. Which hotel?', 'cheap one by the station')]),
]
