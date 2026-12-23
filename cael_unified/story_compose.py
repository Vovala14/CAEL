"""Premise-aware short stories (0.4.6, 2026-11-30). Non-neural: a story plan filled from hand-written parts.

"Write a short story about a robot who learns to paint" used to get a template that ignored the premise ("knocked over
a friend's favourite thing"). This reader parses the premise into a character (with a home, a body and a native skill)
and an arc, then writes the arc's beats with details for the goal:
- aspire: wants to / learns to / dreams of / can't X: two failed tries that fit the goal, a helper, a turn that uses
  what the character is naturally good at, a modest success;
- fear: is afraid of X: avoiding it, a moment someone needs help, small brave steps;
- find: finds / discovers X: the discovery, following it, what it leads to;
- lose: lost / misses X: searching, help, finding it or something better;
- friend: makes friends with / meets X: an unlikely friendship tested and kept.
Silent when the premise does not parse; the older story routes then answer.
"""
import re
import zlib

STORY_Q = re.compile(r"(?i)^\s*(?:please\s+|can you\s+|could you\s+)?(?:write|tell|give|make up|create|compose)\s+(?:me\s+|us\s+)?(?:a\s+|an\s+|another\s+)?"
                     r"(?:(?:short|little|bedtime|funny|sad|happy|sweet|kids'?|children'?s|cute|heartwarming|quick)\s+)*(?:story|tale|fable)"
                     r"(?:\s+for\s+(?:kids|children|a child|my (?:son|daughter|kids)))?\s+(?:about|of)\s+(?P<p>.+?)\s*[.!?]*\s*$")
PREMISE = re.compile(r"(?i)^(?P<char>(?:a|an|the|my|one)\s+(?:[a-z\-']+\s+){0,2}?[a-z\-']+?)(?:,?\s+(?:named|called)\s+(?P<name>[A-Z][a-z]+))?"
                     r"\s+(?:who|that|which)\s+(?P<rel>.+)$")

CHARS = {
    'robot': dict(pron='it', home='a cluttered workshop at the edge of a busy city', body='metal fingers', native='sorting bolts with perfect precision',
                  helper='a retired clockmaker who lived next door', names=['Bolt', 'Pip', 'Unit Seven', 'Tinker', 'Cog']),
    'cat': dict(pron='she', home='an old house full of creaky stairs', body='soft paws', native='landing softly and moving without a sound',
                helper='a wise old tortoise who lived in the garden', names=['Juno', 'Mittens', 'Pepper', 'Willow', 'Biscuit']),
    'kitten': dict(pron='she', home='a cosy basket in a farmhouse kitchen', body='tiny paws', native='squeezing into places no one else could reach',
                   helper='an old farm dog called Barley', names=['Mochi', 'Pip', 'Tilly', 'Bean']),
    'dog': dict(pron='he', home='a farm at the end of a long, muddy lane', body='big clumsy paws', native='following any smell across a whole valley',
                helper='an old barn owl', names=['Rufus', 'Max', 'Pickle', 'Scout', 'Bramble']),
    'puppy': dict(pron='he', home='a small flat above a bakery', body='wobbly paws', native='making everyone smile',
                  helper='a patient old cat called Duchess', names=['Biscuit', 'Toby', 'Noodle', 'Ziggy']),
    'dragon': dict(pron='she', home='a cave high in the mountains', body='huge, heavy claws', native='breathing a warm, steady flame',
                   helper='an old mountain goat who had seen everything', names=['Ember', 'Scorch', 'Saffron', 'Blaze']),
    'penguin': dict(pron='he', home='the icy shore of Antarctica', body='short, stubby wings', native='swimming faster than anyone in the colony',
                    helper='an old albatross who had flown around the world', names=['Pebble', 'Waddles', 'Oscar', 'Flip']),
    'fish': dict(pron='she', home='a bright coral reef', body='small silver fins', native='darting through gaps too narrow for anyone else',
                 helper='an ancient sea turtle', names=['Coral', 'Finn', 'Splash', 'Marina']),
    'bird': dict(pron='she', home='a nest at the top of a tall oak', body='small brown wings', native='spotting things from far away',
                 helper='an old crow who knew every secret of the wood', names=['Wren', 'Pip', 'Skye', 'Robin']),
    'mouse': dict(pron='he', home='a hole under the floorboards of a bakery', body='tiny pink paws', native='finding crumbs no one else could find',
                  helper='a grumpy but kind old rat', names=['Crumb', 'Pip', 'Tobias', 'Hazel']),
    'bear': dict(pron='he', home='a den in a deep pine forest', body='big, heavy paws', native='being strong and patient',
                 helper='a quick little squirrel', names=['Bruno', 'Honey', 'Barnaby', 'Moss']),
    'owl': dict(pron='she', home='a hollow in an old oak tree', body='soft grey wings', native='seeing clearly in the dark',
                helper='a cheerful hedgehog', names=['Hoot', 'Luna', 'Sage', 'Olive']),
    'fox': dict(pron='he', home='a burrow at the edge of the woods', body='quick paws', native='being clever and quiet',
                helper='an old badger', names=['Rusty', 'Ember', 'Finch', 'Copper']),
    'rabbit': dict(pron='she', home='a burrow under a sunny meadow', body='long legs and twitchy ears', native='hearing things long before anyone else',
                   helper='a slow, thoughtful tortoise', names=['Clover', 'Thumper', 'Daisy', 'Bramble']),
    'turtle': dict(pron='he', home='a quiet pond at the bottom of a hill', body='short, slow legs', native='being patient and never giving up',
                   helper='a dragonfly who knew the whole pond', names=['Shelby', 'Tortellini', 'Moss', 'Ollie']),
    'elephant': dict(pron='she', home='the wide, golden savannah', body='big round feet', native='remembering everything',
                     helper='a tiny bird that rode on her back', names=['Ella', 'Tembo', 'Nala', 'Peanut']),
    'unicorn': dict(pron='she', home='a valley where the rivers shimmered', body='a spiral horn', native='making flowers grow wherever I step',
                    helper='an old, grumpy goat', names=['Starla', 'Pearl', 'Moonbeam']),
    'monster': dict(pron='he', home='the dark space under a child\'s bed', body='enormous furry hands', native='making the best, loudest growls',
                    helper='the night light on the shelf', names=['Grumble', 'Boo', 'Mugwort']),
}
PEOPLE = {
    'girl': ('she', 'a small seaside town', ['Mia', 'Lena', 'Ava', 'Zoe', 'Nora']), 'boy': ('he', 'a small seaside town', ['Leo', 'Sam', 'Theo', 'Max', 'Omar']),
    'woman': ('she', 'a quiet village', ['Clara', 'Rosa', 'Helen']), 'man': ('he', 'a quiet village', ['Tom', 'Arthur', 'Felix']),
    'princess': ('she', 'a castle on a hill', ['Amara', 'Isla', 'Elena']), 'prince': ('he', 'a castle on a hill', ['Edmund', 'Rowan', 'Cyril']),
    'king': ('he', 'a kingdom by the sea', ['Alaric', 'Bertram']), 'queen': ('she', 'a kingdom by the sea', ['Matilda', 'Ysolde']),
    'knight': ('he', 'a stone castle', ['Gareth', 'Percival']), 'wizard': ('he', 'a crooked tower', ['Alder', 'Merrow']),
    'witch': ('she', 'a cottage in the woods', ['Hazel', 'Morwen']), 'astronaut': ('she', 'a space station far above the Earth', ['Commander Vega', 'Rosa']),
    'pirate': ('he', 'a ship with patched sails', ['Captain Finch', 'Mags']), 'farmer': ('she', 'a farm in the hills', ['Ruth', 'Ada']),
    'baker': ('he', 'a bakery on a busy corner', ['Benny', 'Olu']), 'detective': ('she', 'a rainy city', ['Inspector Wren', 'Iris']),
    'scientist': ('she', 'a laboratory full of humming machines', ['Dr Ada Lin', 'Dr Kofi Mensah']), 'student': ('he', 'a big, noisy school', ['Jay', 'Ravi']),
    'teacher': ('she', 'a village school', ['Ms Okafor', 'Ms Park']), 'grandmother': ('she', 'a cottage with a blue door', ['Granny Rose']),
    'grandfather': ('he', 'a cottage with a blue door', ['Grandpa Joe']), 'old man': ('he', 'a quiet village', ['Mr Albert']),
    'old woman': ('she', 'a quiet village', ['Mrs Ivy']), 'lighthouse keeper': ('he', 'a lighthouse on a rocky island', ['Silas']),
    'child': ('she', 'a small town', ['Maya', 'Kit']), 'kid': ('he', 'a small town', ['Kit', 'Dev']),
}

PEOPLE_TRAITS = {
    'knight': ('being steady and patient', 'the old stable keeper'), 'pirate': ('reading the wind and the waves', "the ship's old cook"),
    'wizard': ('remembering a thousand old spells', 'a cheeky raven'), 'witch': ('mixing potions exactly right', 'her black cat'),
    'astronaut': ('staying calm when things go wrong', 'the mission commander on the radio'), 'baker': ('getting up before the sun', 'a regular customer'),
    'detective': ('noticing what everyone else missed', 'an old police sergeant'), 'scientist': ('asking one more question', 'her oldest student'),
    'farmer': ('knowing the weather before it changes', 'the old farm dog'), 'princess': ('listening carefully to everyone', 'the castle gardener'),
    'prince': ('listening carefully to everyone', 'the castle gardener'), 'king': ('making hard decisions', 'his oldest advisor'),
    'queen': ('making hard decisions', 'her oldest advisor'), 'lighthouse keeper': ('keeping a light burning through any storm', 'a seagull who visited every day'),
    'teacher': ('explaining things simply', 'a student from long ago'), 'grandmother': ('telling the best stories', 'her grandchild'),
    'grandfather': ('fixing almost anything', 'his grandchild'), 'student': ('asking good questions', 'the school librarian'),
}

GOALS = {
    'paint': dict(tool='a set of brushes and a little tin of paints',
                  fail1='copied the paintings in the town gallery stroke for stroke, but they came out stiff, like instructions instead of pictures',
                  fail2='tried to paint everything at once, mixing every colour together until the canvas was a muddy brown',
                  win='painted the morning light over {home_short}, crooked and bright and completely {poss} own',
                  end='{Name} hung the painting where everyone could see it, and the next morning there was a small queue outside.'),
    'fly': dict(tool='a pair of wings made from old umbrella cloth',
                fail1='jumped off the garden wall, flapping as hard as {pron} could, and landed in the rose bush',
                fail2='climbed even higher and tried again, but a gust of wind tore the wings apart',
                win='waited for the warm wind that rises off the hill in the afternoon, spread {poss} arms and stopped fighting the air; for three long seconds, {Name} was flying',
                end='It was not very high and not very long, but {Name} landed laughing, and went back the next day to try again.'),
    'sing': dict(tool='', fail1='sang the loudest song {pron} knew, and every window on the street slammed shut',
                 fail2='copied the blackbird\'s song note for note, but it came out thin and wobbly',
                 win='sang quietly, a song of {poss} own about {home_short}, and found that soft could be beautiful',
                 end='Now, on summer evenings, people leave their windows open on purpose.'),
    'dance': dict(tool='', fail1='copied the dancers on the television, but tripped over {poss} own feet on the third step',
                  fail2='practised the hardest move a hundred times until {pron} was too tired to stand',
                  win='put on a song {pron} loved and simply moved the way it felt, and it was the best dance anyone had seen',
                  end='At the village fair, {Name} danced again, and this time everyone joined in.'),
    'swim': dict(tool='a pair of bright orange armbands',
                 fail1='jumped straight into the deep end and splashed back out, coughing',
                 fail2='kicked so hard {pron} went in circles and got nowhere',
                 win='lay back, let the water hold {obj}, and floated; then, slowly, {pron} kicked and moved forward',
                 end='By the end of summer {Name} could swim the whole length of the pond.'),
    'cook': dict(tool='a big wooden spoon and a borrowed recipe book',
                 fail1='followed a fancy recipe and burned the sauce so badly the smoke alarm sang',
                 fail2='made a cake that came out flat as a pancake',
                 win='made a simple soup from what was in the cupboard, tasting as {pron} went',
                 end='{Name} shared it with the neighbours, and it was the warmest evening of the year.'),
    'bake': dict(tool='a mixing bowl and a dusty recipe card',
                 fail1='forgot the sugar, and the biscuits tasted like cardboard', fail2='opened the oven too early, and the cake sank in the middle',
                 win='followed the recipe slowly, step by step, and waited', end='The kitchen smelled of warm bread, and {Name} had made it.'),
    'read': dict(tool='a stack of picture books', fail1='tried to read a thick grown-up book and got lost on the first page',
                 fail2='guessed the words from the pictures, but the story stopped making sense',
                 win='sounded out one short word at a time, and suddenly a whole sentence made sense',
                 end='That night {Name} read a bedtime story out loud, all by {self}.'),
    'write': dict(tool='a notebook and a chewed pencil', fail1='tried to write a story like the famous ones, and it sounded like nobody at all',
                  fail2='crossed out every sentence until the page was a black mess',
                  win='wrote down something true that had happened to {obj}, just as it was', end='People read it, and laughed, and asked for more.'),
    'play': dict(tool='an old instrument found in the attic', fail1='tried to play a famous song straight away, and it sounded like a cat on a fence',
                 fail2='practised so fast that every note tripped over the next',
                 win='slowed right down and played one simple tune, clean and clear', end='Every day the tune grew a little longer, until it was a song.'),
    'ride': dict(tool='a second-hand bike with a squeaky bell', fail1='wobbled for two metres and fell into a hedge',
                 fail2='went so fast down the hill that {pron} had to jump off at the bottom',
                 win='looked ahead instead of at {poss} feet, and pedalled steadily', end='{Name} rode all the way to the end of the lane and back, ringing the bell.'),
    'climb': dict(tool='a borrowed rope', fail1='tried to rush straight up and slid back down', fail2='grabbed a loose rock and had to stop, heart pounding',
                  win='went slowly, testing each hold, and resting when {pron} needed to', end='At the top, {Name} could see the whole world, and it was worth every step.'),
    'make friends': dict(tool='', fail1='tried to impress everyone by showing off, and they wandered away',
                         fail2='waited quietly in a corner for someone to say hello, and nobody did',
                         win='noticed someone else sitting alone, walked over and asked about the book they were reading',
                         end='They talked until the sun went down, and the next day there were three of them.'),
    'run': dict(tool='', fail1='sprinted as hard as {pron} could and ran out of breath by the first tree',
                fail2='tried again the next day, but went too fast again', win='started slowly and kept going', end='By the end of the month, {Name} could run all the way around the lake.'),
    'build': dict(tool='a box of planks, nails and string', fail1='built it too tall, and it fell over in the first breeze',
                  fail2='used every piece at once, and it came out a wobbly mess', win='started with a strong, wide base and built up slowly',
                  end='It is still standing today, a little crooked and very proud.'),
}
GERUND = {'flying': 'fly', 'painting': 'paint', 'singing': 'sing', 'dancing': 'dance', 'swimming': 'swim', 'cooking': 'cook', 'baking': 'bake',
          'reading': 'read', 'writing': 'write', 'running': 'run', 'climbing': 'climb', 'building': 'build', 'riding': 'ride', 'playing': 'play'}


def _key(text, salt=0):
    return zlib.crc32(text.encode()) + salt


def _character(phrase, name, seed):
    words = phrase.lower().split()
    words = [w for w in words if w not in ('a', 'an', 'the', 'my', 'one')]
    noun = words[-1] if words else ''
    two = ' '.join(words[-2:])
    if noun in CHARS or noun.rstrip('s') in CHARS:
        c = dict(CHARS.get(noun) or CHARS[noun.rstrip('s')])
        kind = noun if noun in CHARS else noun.rstrip('s')
    elif two in PEOPLE or noun in PEOPLE:
        pron, home, names = PEOPLE.get(two) or PEOPLE[noun]
        kind = two if two in PEOPLE else noun
        native, helper = PEOPLE_TRAITS.get(kind, ('noticing small things other people missed', 'a kind old neighbour'))
        c = dict(pron=pron, home=home, body='', native=native, helper=helper, names=names)
    else:
        return None
    adjectives = ' '.join(words[:-len(kind.split())])
    c['kind'] = (adjectives + ' ' + kind).strip()
    c['a'] = 'an' if c['kind'][:1] in 'aeiou' else 'a'
    c['Name'] = name or c['names'][_key(phrase, seed) % len(c['names'])]
    pron = c['pron']
    c['obj'] = {'he': 'him', 'she': 'her', 'it': 'it'}[pron]
    c['poss'] = {'he': 'his', 'she': 'her', 'it': 'its'}[pron]
    c['self'] = {'he': 'himself', 'she': 'herself', 'it': 'itself'}[pron]
    c['home_short'] = re.sub(r'^(?:a|an|the)\s+', 'the ', c['home'].split(' at ')[0].split(' full ')[0].split(' where ')[0])
    return c


def _place(c):
    return ('On ' if re.match(r'(?:the|a|an) (?:[\w,]+ ){0,3}(?:shore|savannah|farm|ship)\b', c['home']) else 'In ') + c['home']


def _fill(t, c):
    out = t.format(**{k: v for k, v in c.items() if isinstance(v, str)})
    return re.sub(r'(^|[.!?]\s+|\n)([a-z])', lambda m: m[1] + m[2].upper(), out)


def _goal(text):
    g = text.strip().rstrip('.!?').replace('{', '').replace('}', '')
    g = re.sub(r'(?i)^(?:how to\s+)', '', g)
    first = g.split()[0].lower() if g.split() else ''
    if first in GERUND:
        g = GERUND[first] + g[len(first):]
    g = re.sub(r'(?i)^(?:learn|learning) (?:how )?to\s+', '', g)
    g = re.sub(r'(?i)^be(?:come)?\s+', 'become ', g)
    low = g.lower()
    job = re.match(r'become (?:a|an|the) (\w+)', low)
    if job:
        role = {'baker': 'bake', 'chef': 'cook', 'cook': 'cook', 'painter': 'paint', 'artist': 'paint', 'singer': 'sing', 'dancer': 'dance',
                'pilot': 'fly', 'writer': 'write', 'author': 'write', 'swimmer': 'swim', 'runner': 'run', 'builder': 'build', 'musician': 'play'}.get(job[1])
        if role:
            return g, role
    key = 'make friends' if low.startswith('make friends') else next((k for k in GOALS if re.match(rf'{k}\b', low)), None)
    return g, key


def _aspire(c, goal, seed):
    g, key = _goal(goal)
    d = GOALS.get(key)
    if d is None:
        d = dict(tool='', fail1=f'watched how others did it and copied them exactly, but it felt like wearing someone else\'s shoes',
                 fail2='practised late into the night, trying harder and harder, until everything went wrong at once',
                 win=f'managed to {g}, not perfectly, but in {{poss}} own way',
                 end='It was only a beginning, but it was {Name}\'s beginning, and that made all the difference.')
    body = f' {c["Name"]}\'s {c["body"]} were made for {c["native"]}, not for this.' if c['body'] else ''
    tool = f' {{Name}} saved up and bought {d["tool"]}.' if d['tool'] else ''
    paras = [
        f'{_place(c)} lived {c["a"]} {c["kind"]} called {{Name}}, who wanted more than anything to {g}.{body}',
        f'{{Name}} could not stop thinking about it.{tool} The first time, {{pron}} {d["fail1"]}. The second time, {{pron}} {d["fail2"]}.',
        f'That evening {{Name}} sat alone, ready to give up. {c["helper"][0].upper() + c["helper"][1:]} came and sat beside {{obj}}. '
        f'"You keep trying to do it the way everyone else does," they said. "What are you good at?" {{Name}} thought about it. '
        f'"{c["native"][0].upper() + c["native"][1:]}," {{pron}} said quietly.',
        f'So the next morning, {{Name}} tried again, this time starting from what {{pron}} was already good at. Slowly and carefully, {{Name}} {d["win"]}.',
        d['end'],
    ]
    words = [w if w in ('a', 'an', 'the', 'of', 'to') else w.capitalize() for w in g.split()]
    title = f'{c["Name"]} Becomes {" ".join(words[1:])}' if g.lower().startswith('become ') else f'{c["Name"]} Learns to {" ".join(words)}'
    return paras, title


FEAR_DETAILS = {
    'dark': ('the dark', 'kept every light on all night', 'the power went out in a storm', 'a small voice crying in the dark hallway',
             'the dark was full of the same things as the day, only quieter'),
    'water': ('water', 'stayed far from the river and the sea', 'a friend\'s hat blew into the shallow stream', 'the hat drifting away',
              'water could hold you up if you let it'),
    'heights': ('heights', 'never climbed higher than the second stair', 'a kitten got stuck at the top of the tall tree', 'the kitten mewing on a high branch',
                'looking at the next branch, not the ground, made it smaller'),
    'thunder': ('thunder', 'hid under the bed at every grey cloud', 'the old dog next door was alone in the storm', 'the dog whimpering by the gate',
                'thunder was only the sky clearing its throat'),
}


def _fear(c, x, seed):
    xl = re.sub(r'^(?:the|of)\s+', '', x.lower().strip().rstrip('.!?'))
    name, avoid, moment, need, lesson = FEAR_DETAILS.get(xl.split()[-1] if xl else '', (x, f'avoided {x} whenever {{pron}} could',
                                                         f'a friend called for help, and the only way to reach them went straight past {x}', 'the call',
                                                         'fear gets smaller when you walk towards it, one small step at a time'))
    paras = [f'{_place(c)} lived {c["a"]} {c["kind"]} called {{Name}}, who was afraid of {name}. So {{Name}} {avoid}.',
             f'Then one evening {moment}. {{Name}} heard {need}, and froze.',
             f'{{Name}}\'s heart was pounding. "I can\'t," {{pron}} whispered. But nobody else was there. So {{pron}} took one small step, and then another.',
             f'It was not easy. But step by step, {{Name}} kept going, and reached the one who needed help, just in time.',
             f'Afterwards, {{Name}} realised something: {lesson}. {{Name}} was still a little afraid of {name}. But now {{pron}} knew {{pron}} could be brave anyway.']
    return paras, f'{c["Name"]} and the {re.sub(r"^(?i:the) ", "", name).title()}'


def _find(c, x, seed):
    x = x.strip().rstrip('.!?')
    paras = [f'{_place(c)} lived {c["a"]} {c["kind"]} called {{Name}}, who loved poking into corners nobody else bothered with.',
             f'One rainy afternoon, behind a loose board, {{Name}} found {x}. It was old, and it seemed to be waiting.',
             f'{{Name}} could not leave it alone. {{Pron}} asked {c["helper"]}, who looked at it for a long time and said, "Some things are found by the ones who are meant to find them."',
             f'So {{Name}} followed where it led: past the old well, across the river by the stepping stones, and up to a door {{pron}} had never noticed before.',
             f'Behind the door was not gold or jewels, but something better: a room full of other people\'s lost treasures, each one with a note saying where it belonged. '
             f'{{Name}} spent the whole summer returning them, and made a friend at every door.']
    return paras, f'What {c["Name"]} Found'


INTANGIBLE = re.compile(r'(?i)\b(?:fire|voice|courage|smile|magic|colou?rs?|laugh(?:ter)?|confidence|spark(?:le)?|roar|joy|song|shine|glow|hope|purr|bark|imagination)\b')


def _lose(c, x, seed):
    x = re.sub(r'(?i)^(?:its|his|her|their)\s+', '{poss} ', x.strip().rstrip('.!?'))
    if not INTANGIBLE.search(x):
        thing = re.sub(r'^\{poss\} ', '', x)
        paras = [f'{_place(c)} lived {c["a"]} {c["kind"]} called {{Name}}. One morning, {{Name}} found that {{pron}} had lost {x}.',
                 f'{{Name}} searched everywhere: under the bed, behind the door, along every path {{pron}} had walked the day before. Nothing.',
                 f'{c["helper"][0].upper() + c["helper"][1:]} came to help. "Let us go back over your day, one step at a time," they said, and they did.',
                 f'At the very last place, the one {{Name}} had been sure about, there it was: the {thing}, safe all along, just a little hidden.',
                 f'{{Name}} held it tight all the way home, and thanked {c["helper"].split(" who ")[0]} with the best supper {{pron}} could make.']
        return paras, f'{c["Name"]} and the Lost {thing.title()}'
    paras = [f'{_place(c)} lived {c["a"]} {c["kind"]} called {{Name}}. One morning, {{Name}} woke up and found that {{pron}} had lost {x}.',
             f'{{Name}} searched everywhere: under the bed, behind the door, in every place {{pron}} had been the day before. Nothing.',
             f'{c["helper"][0].upper() + c["helper"][1:]} found {{obj}} sitting sadly on the step. "When did you last have it?" they asked. '
             f'"When I was happy," {{Name}} said, "before I stopped doing the things I love."',
             f'So the next day {{Name}} did one of those things again, just for fun. And then another. And slowly, almost without noticing, it came back.',
             f'{{Name}} never lost it again, because now {{pron}} knew where it lived.']
    return paras, f'{c["Name"]} Looks for Something'


def _friend(c, x, seed):
    x = x.strip().rstrip('.!?')
    other = re.sub(r'^(?:a|an|the)\s+', '', x)
    paras = [f'{_place(c)} lived {c["a"]} {c["kind"]} called {{Name}}. Everyone said {{Name}} and {x} could never be friends; they were far too different.',
             f'The first time they met, it went badly. The {other} was loud where {{Name}} was quiet, and they both walked away cross.',
             f'But then a storm came, and the {other} was stuck and frightened. {{Name}} was the only one nearby, so {{pron}} helped, with {{poss}} gift for {c["native"]}.',
             f'The next week it was {{Name}} who was in trouble, and the {other} came running without being asked.',
             f'After that, nobody said they could not be friends. They were still very different. That, it turned out, was the best part.']
    return paras, f'{c["Name"]} and the {other.title()}'


def _miss(c, x, seed):
    x = re.sub(r'(?i)^(?:its|his|her|their)\s+', '{poss} ', x.strip().rstrip('.!?'))
    paras = [f'{_place(c)} lived {c["a"]} {c["kind"]} called {{Name}}, who missed {x} more than words could say.',
             f'Every evening, {{Name}} remembered: the small things most of all, the way the days used to sound and smell.',
             f'One night, unable to sleep, {{Name}} began to write it all down, every memory {{pron}} could find. The pages filled up fast.',
             f'{c["helper"][0].upper() + c["helper"][1:]} read a page and smiled. "It is all still here," they said. "You carry it with you."',
             f'{{Name}} still missed {x}. But from then on, each evening felt less like an empty room, and more like a letter being written, a little at a time.']
    return paras, f'{c["Name"]} Remembers'


def _adventure(c, x, seed):
    paras = [f'{_place(c)} lived {c["a"]} {c["kind"]} called {{Name}}, who always wondered what lay beyond the end of the road.',
             f'One bright morning, {{Name}} packed a small bag and set off. By noon, everything was new: strange trees, a river {{pron}} had never seen, a sky that seemed bigger.',
             f'By evening, {{Name}} was lost, and a little scared. That was when {c["helper"]} appeared and showed {{obj}} a safe place to rest.',
             f'In the morning, {{Name}} helped them in return, with {{poss}} gift for {c["native"]}, and they walked the long way back together.',
             f'{{Name}} got home tired, muddy and happy, with a story to tell and a new friend to visit. The end of the road, it turned out, was only the beginning.']
    return paras, f"{c['Name']}'s Adventure"


ARCS = [
    (re.compile(r"(?i)^(?:wants|wanted|dreams|dreamed|dreamt|longs|longed|wishes|wished|hopes|hoped)\s+(?:to|of)\s+(?P<x>.+)$"), _aspire),
    (re.compile(r"(?i)^(?:learns|learned|learnt|is learning|tries|tried|wants to learn|decides|decided)\s+(?:how\s+)?to\s+(?P<x>.+)$"), _aspire),
    (re.compile(r"(?i)^(?:can't|cannot|can not|couldn't|could not)\s+(?P<x>.+)$"), _aspire),
    (re.compile(r"(?i)^(?:is|was|gets|got)\s+(?:very\s+|so\s+)?(?:afraid|scared|frightened|terrified)\s+of\s+(?P<x>.+)$"), _fear),
    (re.compile(r"(?i)^(?:finds|found|discovers|discovered|stumbles upon|stumbled upon)\s+(?P<x>.+)$"), _find),
    (re.compile(r"(?i)^(?:lost|loses|has lost)\s+(?P<x>.+)$"), _lose),
    (re.compile(r"(?i)^(?:misses|missed|longs for|is missing)\s+(?P<x>.+)$"), _miss),
    (re.compile(r"(?i)^(?:makes friends with|made friends with|befriends|befriended|meets|met)\s+(?P<x>.+)$"), _friend),
]


def reply(text, messages):
    m = STORY_Q.match(text.strip())
    if not m or len(text) > 200:
        return None
    p = PREMISE.match(m['p'].strip())
    if not p:
        bare = re.match(r"(?i)^(?P<char>(?:a|an|the|my|one)\s+(?:[a-z\-']+\s+){0,2}?[a-z\-']+?)(?:,?\s+(?:named|called)\s+(?P<name>[A-Z][a-z]+))?$", m['p'].strip())
        c = _character(bare['char'], bare['name'], 0) if bare else None
        if not c:
            return None
        paras, title = _adventure(c, '', 0)
        c2 = dict(c, Pron=c['pron'].capitalize())
        return dict(response=f'*{title}*\n\n' + '\n\n'.join(_fill(x, c2) for x in paras), route='chat/task-story',
                    details='A story planned from the premise: character and an adventure arc from hand-written parts (story_compose.py).')
    seed = sum(1 for x in messages[:-1] if x.get('role') == 'assistant' and x.get('content', '').startswith('*'))
    c = _character(p['char'], p['name'], seed)
    if not c:
        return None
    for pat, arc in ARCS:
        a = pat.match(p['rel'].strip())
        if a:
            paras, title = arc(c, a['x'], seed)
            c2 = dict(c, Pron=c['pron'].capitalize())
            story = '\n\n'.join(_fill(x, c2) for x in paras)
            return dict(response=f'*{title}*\n\n{story}', route='chat/task-story',
                        details='A story planned from the premise: character, arc and goal details from hand-written parts (story_compose.py).')
    return None
