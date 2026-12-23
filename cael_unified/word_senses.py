"""Resolve known ambiguous words using local context and compact corpus counts."""

from dataclasses import dataclass
from functools import lru_cache
import json
import os
from pathlib import Path
import re

from . import scope, understand


# Cues label corpus windows. A phrase is stronger than a single contextual word.
SENSE_CUES = {
    'trip': {
        'journey': 'skiing|travel|holiday|vacation|flight|itinerary|luggage|packing|road trip|day trip|weekend away',
        'electrical': 'breaker|fuse|rcd|gfci|circuit|socket|outlet|consumer unit|electrical panel|power goes out',
        'stumble': 'stumble|fall|rug|doorstep|pavement|over a cable|over my feet|trip hazard',
    },
    'station': {
        'rail': 'railway|railroad|train|platform|commuter|concourse|rail station',
        'weather': 'weather|anemometer|rain gauge|wind speed|humidity|barometric pressure|meteorological',
        'bike': 'bike|bicycle|dockless|docking|bike share|rental bike|docking bay',
        'fuel': 'petrol|gasoline|diesel|forecourt|gas station|fuel pump',
        'broadcast': 'radio|broadcast|frequency|transmitter|television station',
    },
    'cold': {
        'illness': 'runny nose|blocked nose|sore throat|common cold|cough|sniffles|virus|flu|sneeze|congestion',
        'temperature': 'water|fridge|refrigerator|radiator|weather|winter|freezing|temperature|draught|cold water|ice bath',
    },
    'tablet': {
        'device': 'screen|android|ipad|wifi|keyboard|touchscreen|app|bluetooth|tablet computer|battery',
        'dose': 'medicine|medication|dosage|pill|capsule|prescription|swallow|pharmacist|coated tablet|enteric coating',
        'stone': 'clay|cuneiform|stylus|inscription|stone|scribe|ancient writing',
        'cleaner': 'dishwasher|detergent|washing machine|wash cycle|dishwasher tablet',
    },
    'hinge': {
        'hardware': 'door|cupboard|cabinet|pin|screw|latch|squeak|mount|hinge pin|door frame|umbrella rib',
        'dating': 'dating|bumble|tinder|match|dating app|profile|first date',
        'joint': 'elbow|knee|joint|ligament|flexion|extension|hinge joint|hip hinge|deadlift',
    },
    'deposit': {
        'bank': 'bank|cash|check|cheque|balance|account|savings|interest|bank transfer',
        'payment': 'rent|rental|landlord|mortgage|tenant|invoice|refund|tenancy deposit|booking|upfront|down payment',
        'mineral': 'limescale|chalky|tap|faucet|kettle|hard water|mineral|bathroom|white residue',
        'sediment': 'sediment|silt|erosion|river|lake|particles|sand|delta|flow|sediment core',
    },
    'nail': {
        'fastener': 'hammer|wood|timber|plywood|shank|board|screw|pilot hole|headless nail',
        'body': 'fingernail|toenail|finger|toe|claw|polish|cuticle|manicure|nail biting',
        'tyre': 'tyre|tire|tread|puncture|sidewall|losing air',
    },
    'cover': {
        'book': 'paperback|hardback|binding|spine|page|book|dust jacket|book cover',
        'insurance': 'insurance|policy|claim|premium|insurer|deductible|coverage',
        'shift': 'rota|roster|colleague|swap|shift|staff|volunteer|cover a shift',
        'protector': 'lid|case|blanket|pillow|screen|duvet|protective case|drain cover',
    },
}
FORMS = {
    'trip': ('trip', 'trips', 'tripped', 'tripping'),
    'station': ('station', 'stations'),
    'cold': ('cold', 'colds'),
    'tablet': ('tablet', 'tablets'),
    'hinge': ('hinge', 'hinges', 'hinged', 'hinging'),
    'deposit': ('deposit', 'deposits', 'deposited', 'depositing'),
    'nail': ('nail', 'nails', 'nailed', 'nailing'),
    'cover': ('cover', 'covers', 'covered', 'covering'),
}
FAMILY = {word: family for family, words in FORMS.items() for word in words}
FAMILY_STEMS = {
    family: frozenset(understand.stem(word) for word in words)
    for family, words in FORMS.items()
}
AMBIGUOUS_STEMS = frozenset().union(*FAMILY_STEMS.values())
MENTION = re.compile(r'\b(?:' + '|'.join(FAMILY) + r')\b', re.I)
QUOTED = re.compile(r'"[^"\n]*"|“[^”\n]*”|`[^`\n]*`')
BOUNDARIES = {'.', ',', ';', ':', '!', '?', '"', '“', '”', 'but', 'whereas', 'although', 'unless'}
CUES = {
    family: {name: [tuple(understand.stem(word) for word in cue.split()) for cue in cues.split('|')]
             for name, cues in senses.items()}
    for family, senses in SENSE_CUES.items()
}
TABLE = Path(__file__).with_name('sense_collocations.json')
TOKEN_WINDOW = 7


@dataclass(frozen=True)
class Reading:
    start: int
    end: int
    family: str
    sense: str


def enabled():
    return os.environ.get('CAEL_WORD_SENSES', '1') != '0'


def window(cells, index, question=False, quotes=()):
    """Neighbour stems, stopping at a clause boundary. Keep position via empty cells."""
    def boundary(cell):
        word, start, _, _ = cell
        return word in BOUNDARIES or any(a <= start < b for a, b in quotes)

    left = max(index - TOKEN_WINDOW, 0)
    right = min(index + TOKEN_WINDOW + 1, len(cells))
    for position in range(index - 1, left - 1, -1):
        if boundary(cells[position]):
            left = position + 1
            break
    for position in range(index + 1, right):
        if boundary(cells[position]):
            right = position
            break
    permitted = 'POH' if question else 'PO'
    return [
        understand.stem(word) if state in permitted else ''
        for word, _, _, state in cells[left:right]
    ]


def cue_scores(family, neighbours):
    scores = {}
    for sense, cues in CUES[family].items():
        hits = set()
        for cue in cues:
            if any(tuple(neighbours[i:i + len(cue)]) == cue
                   for i in range(len(neighbours) - len(cue) + 1)):
                hits.add(cue)
        # “Dating app” should not count both as the phrase and as the word “dating”.
        phrase_words = {word for cue in hits if len(cue) > 1 for word in cue}
        scores[sense] = sum(4 if len(cue) > 1 else 3 for cue in hits
                            if len(cue) > 1 or cue[0] not in phrase_words)
    return scores


@lru_cache(maxsize=1)
def collocations():
    try:
        if TABLE.stat().st_size > 160_000:
            return {}
        data = json.loads(TABLE.read_text(encoding='utf-8'))
        if data['schema'] != 1 or not isinstance(data['weights'], dict):
            return {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}
    accepted = {}
    for family, senses in data['weights'].items():
        if family not in CUES or not isinstance(senses, dict):
            continue
        valid = {}
        for sense, words in senses.items():
            if sense not in CUES[family] or not isinstance(words, dict) or len(words) > 32:
                continue
            valid[sense] = {word: weight for word, weight in words.items()
                            if 3 <= len(word) <= 40 and word.isascii() and word.isalpha()
                            and type(weight) in (int, float) and 0 < weight <= 2}
        accepted[family] = valid
    return accepted


def resolve(family, neighbours):
    scores = cue_scores(family, neighbours)
    learned = collocations().get(family, {})
    for sense, score in scores.items():
        words = learned.get(sense, {})
        matches = set(neighbours) & words.keys()
        # One corpus association cannot overrule a known meaning.
        if (score and matches) or len(matches) >= 2:
            scores[sense] += min(4, sum(words[word] for word in matches))
    ranked = sorted(scores.items(), key=lambda entry: (-entry[1], entry[0]))
    (sense, score), (_, runner_up) = ranked[:2]
    return sense if score >= 3 and score - runner_up >= 3 else None


@lru_cache(maxsize=256)
def _readings(text):
    if len(text) > 1600 or not MENTION.search(text):
        return ()
    cells = scope.read(text)
    quotes = [(match.start(), match.end()) for match in QUOTED.finditer(text)]
    question = text.rstrip().endswith('?')
    permitted = 'POH' if question else 'PO'
    result = []
    for index, (word, start, end, state) in enumerate(cells):
        family = FAMILY.get(word)
        if family is None or state not in permitted or any(a <= start < b for a, b in quotes):
            continue
        neighbours = window(cells, index, question, quotes)
        sense = resolve(family, neighbours)
        if sense:
            result.append(Reading(start, end, family, sense))
    return tuple(result)


def readings(text):
    return _readings(text) if enabled() else ()


def mask_incompatible(text, evidence, expected, suppress_unassigned=False):
    """Hide only contradicted words, keeping other asserted evidence and positions."""
    mismatches = []
    for item in evidence:
        allowed = expected.get(item.family)
        if (allowed is None and suppress_unassigned) or (allowed is not None and item.sense not in allowed):
            mismatches.append(item)
    if not mismatches:
        return text
    words = list(text)
    for item in mismatches:
        words[item.start:item.end] = ' ' * (item.end - item.start)
    return ''.join(words)


_ADVICE_GROUPS = {
    'trip': {
        'electrical': ('diy.tripping',),
        'journey': ('travel.', 'pet.car-travel', 'health.vaccines-travel', 'child.teen-outing'),
    },
    'cold': {
        'illness': ('health.cold',),
        'temperature': ('home.fridge-cold', 'home.radiator-cold', 'home.frozen-pipes', 'home.energy-cold',
                        'garden.frost', 'home.boiler', 'diy.insulation', 'outdoors.swim-cold'),
    },
    'tablet': {'device': ('tech.', 'child.screen-time'), 'dose': ('pet.toxic-food', 'health.vitamins')},
    'hinge': {'dating': ('people.dating',), 'hardware': ('home.squeaky-door', 'diy.cupboard-doors')},
    'deposit': {
        'payment': ('money.house-deposit', 'home.renting-repairs', 'work.invoice-late-payment',
                    'law.contracts', 'law.small-claims'),
        'mineral': ('cleaning.kettle-limescale', 'cleaning.limescale'),
    },
    'nail': {'tyre': ('car.tyres',), 'body': ('pet.grooming', 'health.athletes-foot', 'lifestyle.habit')},
}
TOPIC_SENSES = {
    'know.weather-stations': {'station': ('weather',)},
    'know.train-platforms': {'station': ('rail',)},
    'know.railway-gauges': {'station': ('rail',)},
    'know.bike-sharing': {'station': ('bike',), 'trip': ('journey',)},
    'know.touchscreens': {'tablet': ('device',)},
    'know.umbrellas': {'hinge': ('hardware',)},
    'know.pollen-records': {'deposit': ('sediment',)},
    'know.ocean-currents': {'cold': ('temperature',)},
    'know.heat-conduction': {'cold': ('temperature',)},
    'know.battery-capacity': {'cold': ('temperature',)},
    'know.thermos': {'cold': ('temperature',)},
}


@lru_cache(maxsize=768)
def advice_senses(card_id):
    expected = {}
    for family, senses in _ADVICE_GROUPS.items():
        allowed = tuple(sense for sense, identifiers in senses.items()
                        if any(card_id.startswith(name) if name.endswith('.') else card_id == name
                               for name in identifiers))
        if allowed:
            expected[family] = allowed
    return expected


def context_is_required(words):
    """A bare shared polyseme is weak evidence for a knowledge card."""
    return bool(words) and words <= AMBIGUOUS_STEMS
