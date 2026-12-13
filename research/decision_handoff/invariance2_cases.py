"""Fresh invariance set, written before it was run (sealed by invariance2.sha256).

Each group: 'same' variants must all give `answer`; each 'flip' changes one decisive fact and must give its own answer.
'tie-or-X' accepts a tie or a pick of X; 'neither' needs a clear no-option reply; 'ask' needs one question and no pick.
"""
GROUPS = [
    dict(id='repair-by-date', answer='Coilmaster', same=[
        'My boiler is broken. Coilmaster can come out on the 9th for $240. HeatHero can come out on the 13th for $190. It needs fixing by the 11th because guests arrive. Who should I book?',
        'Guests arrive on the 11th, so the boiler must be repaired before then. HeatHero: the 13th, $190. Coilmaster: the 9th, $240. Which repair firm?',
        'Coilmaster ($240) is free on the 9th and HeatHero ($190) is free on the 13th. The repair has to happen no later than the 11th. Which one do I call?',
    ], flip=[('My boiler is broken. Coilmaster can come out on the 9th for $240. HeatHero can come out on the 10th for $190. It needs fixing by the 11th because guests arrive. Who should I book?', 'tie-or-HeatHero')]),
    dict(id='gym-access', answer='Riverfit', same=[
        'I use a wheelchair and want to join a gym. Ironpeak is on the second floor with no elevator. Riverfit is at street level with automatic doors. Which gym should I join?',
        'Riverfit has level entry from the street. Ironpeak is up a flight of stairs and has no lift. I need a gym I can roll into. Which one?',
        'Gym options for me (I need step-free access): Ironpeak, second floor, stairs only; Riverfit, ground floor. Which works?',
    ], flip=[('I use a wheelchair and want to join a gym. Ironpeak is on the ground floor with a ramp. Riverfit is in a basement reached by stairs. Which gym should I join?', 'Ironpeak')]),
    dict(id='camp-budget-date', answer='Lakeshore', same=[
        'Summer camp for my son. Pinecrest costs $640 and starts July 20. Lakeshore costs $560 and starts July 6. Timberline costs $480 and starts July 27. We can pay up to $600 and he needs to start by July 15. Which camp?',
        'He has to start camp by July 15 and our limit is $600. Timberline: $480, starts July 27. Pinecrest: $640, starts July 20. Lakeshore: $560, starts July 6. Which one should we pick?',
    ], flip=[('Summer camp for my son. Pinecrest costs $580 and starts July 10. Lakeshore costs $560 and starts July 26. Timberline costs $480 and starts July 27. We can pay up to $600 and he needs to start by July 15. Which camp?', 'Pinecrest')]),
    dict(id='minibus-seats-access', answer='Shuttle Two', same=[
        'Hiring a minibus for 11 people including two wheelchair users. Shuttle One has 12 seats and steps at the door. Shuttle Two has 14 seats and a rear lift. Shuttle Three has 9 seats and a lift. Which minibus?',
        'We are 11, two of us in wheelchairs. Shuttle Three: 9 seats, lift. Shuttle One: 12 seats, steps only. Shuttle Two: 14 seats, rear lift. Which should we hire?',
    ], flip=[('Hiring a minibus for 11 people including two wheelchair users. Shuttle One has 12 seats and a lift. Shuttle Two has 10 seats and a rear lift. Shuttle Three has 9 seats and a lift. Which minibus?', 'Shuttle One')]),
    dict(id='none-qualifies', answer='neither', same=[
        'Two dentists. Brightsmile can see me on Monday but is upstairs with no lift. Gentle Care is step-free but the earliest slot is next Thursday. I use a walker and need an appointment by Wednesday. Which dentist?',
        'I need a dentist appointment by Wednesday and I cannot do stairs because of my walker. Gentle Care: step-free, Thursday. Brightsmile: Monday, upstairs, no lift. Which one?',
    ], flip=[('Two dentists. Brightsmile can see me on Monday and has a lift. Gentle Care is step-free but the earliest slot is next Thursday. I use a walker and need an appointment by Wednesday. Which dentist?', 'Brightsmile')]),
    dict(id='deadline-moved', answer='Quickframe', same=[
        ('Two framers. Quickframe can finish on Tuesday for $85. Artisan Frames can finish on Friday for $60. I need it by Friday. Which one?',
         'Oh, my gallery moved the hang to Wednesday, so I need it by Wednesday now.'),
        ('Artisan Frames finishes Friday ($60), Quickframe finishes Tuesday ($85). Deadline is Friday. Which framer?',
         'Scratch that, the deadline is Wednesday.'),
    ], flip=[(('Two framers. Quickframe can finish on Tuesday for $85. Artisan Frames can finish on Friday for $60. I need it by Wednesday. Which one?',
               'Good news, the hang moved to Saturday, so I need it by Saturday now.'), 'tie-or-Artisan Frames')]),
    dict(id='unknown-access', answer='ask', same=[
        'Two cafes for a meetup; my friend uses a wheelchair. The Copper Pot has a ramp. I have no idea whether Bean Street has steps. Both are about $15 a head and our limit is $20. Which cafe?',
    ], flip=[('Two cafes for a meetup; my friend uses a wheelchair. The Copper Pot has a ramp. Bean Street is down a flight of stairs. Both are about $15 a head and our limit is $20. Which cafe?', 'Copper Pot')]),
]
