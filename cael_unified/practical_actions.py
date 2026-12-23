"""Small authored actions with explicit prerequisites for practical chat plans."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Action:
    label: str
    text: str
    minutes: int
    needs: tuple[str, ...] = ()
    foods: tuple[str, ...] = ()
    uses: tuple[str, ...] = ()


MEALS = (
    Action('Chickpea couscous',
           'In a heatproof bowl, cover instant couscous with water boiled in the kettle, using the packet’s water ratio. '
           'Cover until tender, then fluff it and stir in drained canned chickpeas.',
           7, ('kettle',), ('instant couscous', 'canned chickpeas')),
    Action('Rice and bean bowl',
           'Combine cooked rice and drained canned beans in a microwave-safe bowl with a splash of water. '
           'Cover loosely and microwave, stirring partway through, until steaming hot throughout.',
           5, ('microwave',), ('cooked rice', 'canned beans')),
    Action('Microwave oats',
           'Put quick oats and water in a large microwave-safe bowl. Use the packet’s water ratio and cooking '
           'time, and stir before eating. The larger bowl gives the oats room to bubble.',
           4, ('microwave',), ('quick oats',)),
    Action('Warm chickpeas and tomatoes',
           'Mix drained canned chickpeas and canned chopped tomatoes in a microwave-safe bowl. Cover loosely. '
           'Heat in short bursts, stirring, until hot throughout.',
           6, ('microwave',), ('canned chickpeas', 'canned tomatoes')),
    Action('Tomato and bean toast',
           'Toast the bread. Mash drained canned beans with a little of the canned tomato juice and spoon the '
           'mixture on the toast. Add a spoonful of chopped tomatoes.',
           6, ('toaster',), ('bread', 'canned beans', 'canned tomatoes')),
    Action('Chickpea and tomato salad',
           'Drain canned chickpeas and stir them into canned chopped tomatoes. Spoon off excess liquid and '
           'serve the mixture in a bowl.',
           4, (), ('canned chickpeas', 'canned tomatoes')),
)

BREAKS = (
    Action('Notice three things',
           'Look at a point away from your work. Pick out one shape, one color, and one texture you hadn’t noticed.',
           1),
    Action('Take a short walk',
           'Walk to the end of the hall or around the room, then come back. Leave your work where it is.',
           2, (), (), ('moving',)),
    Action('Draw one object',
           'Use scrap paper to sketch the outline of a nearby object. Stop when you’ve drawn its outline and one detail.',
           3, ('paper', 'pen'), (), ('writing',)),
    Action('Listen for layers',
           'Sit comfortably and notice the nearest sound, then one farther away. Let your attention move between them.',
           2, (), (), ('listening',)),
    Action('Clear one surface',
           'Choose a space about the size of a sheet of paper. Put away the things that belong elsewhere, then leave it clear.',
           4, (), (), ('moving',)),
)

STUDY = (
    Action('Recall and check',
           'Close your notes and write three things you remember. Open the notes again and correct one gap or mistake.',
           4, ('paper', 'pen'), (), ('writing',),),
    Action('Teach it aloud',
           'Explain one idea aloud from memory in three sentences. Open your notes and check the part you were least sure about.',
           3, (), (), ('speaking',)),
    Action('Make a tiny practice question',
           'Turn one heading in your notes into a question. Answer it from memory, then compare your answer with the notes.',
           5, (), (), ('speaking',)),
    Action('Connect two ideas',
           'Pick two terms from your notes and explain how one affects or differs from the other. Check the relationship afterward.',
           4, (), (), ('speaking',)),
)

DOCUMENTS = (
    Action('Group by item',
           'Make one packet for each appliance or purchase using a folder or folded scrap paper you already have. '
           'Keep its receipt, manual, and warranty together and put the item name on the front. '
           'Arrange packets together so a receipt is always filed where you expect its manual.',
           8, ('paper', 'pen'), (), ('writing',)),
    Action('One searchable folder',
           'Create a folder for records on a device you already have. Put one subfolder per purchase in it, '
           'and place the receipt, manual, and warranty together. Name the folder with the item name and year.',
           7, ('phone',), (), ('screens',)),
)

CORDS = (
    Action('Separate the coils',
           'Coil each cord loosely and slide it into its own empty cardboard tube or small box. Group charging '
           'cords together so pulling one out leaves the others in place.',
           4, ('cardboard',), (), ('moving',)),
    Action('Make paper sleeves',
           'Fold a strip of scrap paper around each loose coil and tuck the end under the wrap. '
           'Leave the connector sticking out so you can identify the cord without undoing the bundle.',
           4, ('paper',), (), ('moving',)),
)

INTERVIEW = (
    Action('Rehearse the opening',
           'Spend two minutes outlining who you are, a piece of work you’ve done, and why this role fits. '
           'Say it once aloud in about 30 seconds.',
           2, (), (), ('speaking',)),
    Action('Prepare one example',
           'Spend three minutes choosing an example. Practise saying what needed doing, what you did, and what changed.',
           3, (), (), ('speaking',)),
    Action('Prepare one question',
           'Spend a minute deciding what you want to learn, such as what success looks like in the first month. '
           'Keep the opening and your example nearby as prompts.',
           1),
)

CATALOG = {
    'meal': MEALS, 'break': BREAKS, 'study': STUDY, 'documents': DOCUMENTS, 'cables': CORDS,
}
