"""Invariance groups: every 'same' variant must give `answer`; every 'flip' variant must give its own answer."""
GROUPS = [
    dict(id='deadline-weekday', answer='Northwind', same=[
        'Two florists. Northwind can deliver Thursday for $80. Petalpost can deliver Saturday for $60. The party is Friday, so it has to arrive by Friday. Which florist?',
        'I need flowers by Friday for a party. Petalpost delivers Saturday ($60); Northwind delivers Thursday ($80). Who should I order from?',
        'Petalpost is cheaper at $60 but only gets here Saturday. Northwind is $80 and gets here Thursday. The flowers must be here no later than Friday. Which one should I go with?',
        'Florist choice: Northwind ($80, arrives Thu) or Petalpost ($60, arrives Sat)? Deadline is Friday.',
    ], flip=[('Northwind can deliver Thursday for $80. Petalpost can deliver Wednesday for $60. It has to arrive by Friday. Which florist?', 'tie-or-Petalpost')]),
    dict(id='deadline-before', answer='Swiftline', same=[
        'Courier quotes: Swiftline gets it there Tuesday for $45, Parcelo gets it there Thursday for $30. It must arrive before Wednesday. Which courier?',
        'The documents need to land before Wednesday. Parcelo ($30) arrives Thursday and Swiftline ($45) arrives Tuesday. Which should I use?',
        'Should I send it with Parcelo or Swiftline? Parcelo arrives Thursday, Swiftline arrives Tuesday. Anything later than Tuesday is too late.',
    ], flip=[('Courier quotes: Swiftline gets it there Tuesday for $45, Parcelo gets it there Monday for $30. It must arrive before Wednesday. Which courier?', 'tie-or-Parcelo')]),
    dict(id='stepfree', answer='Linden Hall', same=[
        'Two venues for my grandmother\'s birthday. Linden Hall has a ramp and step-free entry. The Cellar Room is down a flight of stairs. She uses a wheelchair. Which venue?',
        'My grandmother uses a wheelchair, so we need step-free access. The Cellar Room is only reachable by stairs; Linden Hall is step-free. Where should we book?',
        'Venue options: Linden Hall (step-free, ramp at the door) and The Cellar Room (basement, stairs only). We need it wheelchair accessible. Which one works?',
    ], flip=[('Linden Hall is up two flights of stairs with no lift. The Cellar Room has a ramp and step-free entry. We need step-free access for a wheelchair. Which venue?', 'Cellar Room')]),
    dict(id='stepfree-budget', answer='neither', same=[
        'Restaurant for my dad, who can\'t manage stairs. Olive Yard is $45 a head and has steps at the entrance. Harbor Grill is $70 a head and is step-free. Our limit is $50 a head. Which one?',
        'We need a step-free restaurant under $50 a head. Harbor Grill: step-free, $70. Olive Yard: steps at the door, $45. Which should we book?',
    ], flip=[('Restaurant for my dad, who can\'t manage stairs. Olive Yard is $45 a head and has steps at the entrance. Harbor Grill is $48 a head and is step-free. Our limit is $50 a head. Which one?', 'Harbor Grill')]),
    dict(id='deadline-budget-three', answer='Hazelmere', same=[
        'Three bakers for a Saturday wedding cake. Crumbworth: $420, ready Sunday. Hazelmere: $380, ready Friday. Sugarloft: $520, ready Thursday. Budget $450 and the cake must be ready by Saturday. Which baker?',
        'The cake has to be ready by Saturday and I can spend at most $450. Sugarloft is $520 and ready Thursday; Crumbworth is $420 and ready Sunday; Hazelmere is $380 and ready Friday. Who should I hire?',
    ], flip=[('Three bakers for a Saturday wedding cake. Crumbworth: $420, ready Friday. Hazelmere: $380, ready Sunday. Sugarloft: $520, ready Thursday. Budget $450 and the cake must be ready by Saturday. Which baker?', 'Crumbworth')]),
    dict(id='seats-stepfree', answer='Van B', same=[
        'We are 7 people and one of us uses a wheelchair. Van A seats 8 but has no ramp. Van B seats 9 and has a wheelchair ramp. Van C seats 5 and has a ramp. Which van?',
        'Need a van for 7, wheelchair accessible. Options: Van C (5 seats, ramp), Van A (8 seats, no ramp), Van B (9 seats, ramp). Which should I rent?',
    ], flip=[('We are 7 people and one of us uses a wheelchair. Van A seats 8 and has a wheelchair ramp. Van B seats 6 and has a wheelchair ramp. Van C seats 5 and has a ramp. Which van?', 'Van A')]),
    dict(id='deadline-correction', answer='Brightcopy', same=[
        ('Two print shops. Brightcopy can finish Wednesday for $90. Inkspot can finish Friday for $70. I need it by Friday. Which shop?',
         'Change of plan, I need the prints by Thursday. Which shop now?'),
        ('Inkspot finishes Friday ($70) and Brightcopy finishes Wednesday ($90). The deadline is Friday. Which one?',
         'Update: the deadline moved up to Thursday.'),
    ], flip=[(('Two print shops. Brightcopy can finish Wednesday for $90. Inkspot can finish Friday for $70. I need it by Friday. Which shop?',
               'Change of plan, I need the prints by Saturday. Which shop now?'), 'tie-or-Inkspot')]),
]
