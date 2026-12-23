"""Local handwritten replies for unresolved turns in everyday conversations."""

from dataclasses import dataclass
from functools import lru_cache
import json
import os
from pathlib import Path
import re

from . import scope, topic_pack, understand
from .chat_dialogue import CRISIS, LIMITS
from .topic_pack_rules import restricted


DECK = Path(__file__).with_name('conversation_cards')
WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?|\d+|[.,!?;:]", re.UNICODE)
ACK = re.compile(r"(?:ok(?:ay)?|right|sure|got it|i see|makes sense|thanks|thank you|mm+h?m+)[.!?, ]*", re.I)
SWITCH = re.compile(r"(?:^|(?<=[.!?])\s+)(?:different (?:topic|question)|new (?:topic|question)|"
                    r"switching (?:gears|topics)|on another note|unrelated(?: question)?|forget (?:it|that))\b[ ,:;.!-]*", re.I)
# Only explicit markers with a delimiter reset other chat readers.
_TOPIC_BOUNDARY = re.compile(
    r"^\s*(?:different (?:topic|question)|new (?:topic|question)|switching (?:gears|topics)|"
    r"on another note|unrelated question)\s*(?:[:,.!\u2014-]+\s*|$)", re.I)
_REACH_BACK = re.compile(
    r"\b(?:earlier|previous (?:topic|conversation)|at the start|above|what (?:did|have) (?:i|you) (?:say|said|tell)|"
    r"(?:do|can|could|did) you (?:remember|recall))\b", re.I)
CONTINUATION = re.compile(
    r"^(?:(?:and|so|okay|ok|but|right)[, ]+)?(?:"
    r"(?:any|other) (?:first steps?|ideas|suggestions|tips|options)|"
    r"(?:what|where) (?:else|next|now|would you|should (?:i|we) (?:do|try|start|change|check|look)|"
    r"(?:do|can|could) (?:i|we) (?:do|try|start|check|look)|would help|if|how)|"
    r"(?:how (?:about|come)|what about) (?:it|that|this|the (?:other|first|second|last) (?:one|option|version|draft))\b|"
    r"how (?:should|could|can|would|do) (?:i|we|you)\b.*\b(?:it|that|this|them|tell|know|start|check|choose|compare)\b|"
    r"(?:is|was|can|could|would|did|does|will) (?:it|this|that|there)\b|"
    r"(?:can|could) you (?:check|explain|expand|say more|tell which)\b|"
    r"which (?:one|part|thing|option|version)\b|"
    r"(?:why|how come|keep going)[.!? ]*$|(?:for|with) .{1,120}[.!?,]\s+(?:what|how|which)\b)", re.I)
ALTERNATE = re.compile(r"\bthe (?:other|first|second|last) (?:one|option|version|draft)\b", re.I)
DIRECT = re.compile(r"^(?:what|which|why|where|when|how|who|can|could|would|should|is|does|do|"
                    r"explain|define|help (?:me|us)|any ideas)\b", re.I)
TASK_STATEMENT = re.compile(r"^(?:(?:i(?:['’]m| am)|we(?:['’]re| are)) (?:trying|putting together|setting up|working on|"
                            r"planning|preparing|choosing|building|organizing|organising)|(?:i|we) (?:need|want|have) to)\b", re.I)
LIMITED = re.compile(r"```|https?://|\b(?:password|passcode|api key|access token|bank account|social security|"
                     r"personal address|medical diagnosis|dose|dosage|prescription|emergency|legal advice|"
                     r"interest rate|live (?:news|price|score)|(?:latest|current) (?:price|news|score|weather)|"
                     r"weather forecast|current temperature)\b", re.I)
EXACT_FORMAT = re.compile(r"\b(?:reply|respond|answer|return|output|say) (?:only|exactly|just|with exactly)\b|"
                          r"\b(?:one|single)[ -](?:word|letter|character)\b|"
                          r"\b(?:output|return|respond in) (?:valid )?(?:json|yaml|xml|csv)\b|"
                          r"^(?:please )?(?:write|create|generate|compose|draw|translate|summarize|summarise)\b", re.I)
EVALUATION = re.compile(r'^(?:best|worst|most|least|favou?rite|ideal)\b', re.I)

WEAK = re.compile(r'^chat/(?:guard-unsure|talk-unsure|team-last-resort|cannot-answer|evidence-missing|'
                  r'web-(?:unavailable|not-found|checked-none|none)|dialogue-followup-clarify|'
                  r'followup-noted|memory-talk-noted|web-reference-topic|context-clarify|'
                  r'general-answer-(?:understood|honest))$')
DRAFTS = re.compile(r'^chat/(?:general[\w-]*|topic-card|reader|local-smalltalk|talk-converse|'
                    r'situation|problem|thinking[\w-]*|web-closest|core-open|open-retrieval)$')
FILLER = re.compile(r"^\s*(?:got it[.!: ]*$|tell me more about (?:it|that)|i (?:do not|don['’]t) (?:have|know) "
                    r"(?:a reliable|enough|the exact)|i (?:cannot|can['’]t) (?:answer|work this out|do this one) "
                    r"reliably|i (?:could not|couldn['’]t) (?:verify|find)|i['’]m not sure\b)", re.I)

MOVE_RULES = tuple((move, re.compile(pattern, re.I)) for move, pattern in (
    ('reflect', r"\b(?:just listen|need to vent|no advice)\b"),
    ('exact', r'^(?:when (?:is|was|did|will)|what (?:day|time|date|number|price)|how (?:many|much|long))\b'),
    ('verify', r"\b(?:how (?:can|could|would|do) (?:i|we) (?:tell|check|know)|(?:check|verify) (?:it|that|this)|"
               r"(?:can|could) you (?:check|verify)|source for|prove|find out|whether it worked)\b"),
    ('decide', r'\b(?:which (?:one|option)|choose|decide|compare|quieter|trade[ -]?offs?|worth it|better option)\b'),
    ('revise', r'\b(?:rewrite|edit|reword|shorten|cut first|change first|too wordy|what would you cut)\b'),
    ('repair', r"\b(?:what else (?:can|could|should) (?:i|we) try|won['’]t work|doesn['’]t work|"
               r"broken|keeps? (?:failing|stopping)|went wrong|blank page|why (?:would|did) it stop|"
               r"what (?:can|should) (?:i|we) (?:check|try))\b"),
    ('explain', r"^(?:(?:please|(?:could|can|would) you)\s+)?(?:what (?:is|are|does)|what['’]s|why|"
                r"explain|define|how (?:does|did|do) (?!i\b|we\b|you\b))\b"),
    ('plan', r"\b(?:first|next|organi[sz]e|simpler way|make a plan|where (?:do|should|would) (?:i|we|you) start|"
             r"how (?:can|could|do|should) (?:i|we) (?:start|set up|prepare|make)|"
             r"what (?:should|can) (?:i|we) (?:include|put|add))\b"),
))
COMPATIBLE = {
    'general': {'plan', 'repair', 'decide', 'explain', 'verify', 'revise', 'reflect'},
    'plan': {'plan', 'repair', 'decide', 'revise', 'verify'},
    'repair': {'repair', 'plan', 'verify'},
    'decide': {'decide', 'plan', 'verify'},
    'verify': {'verify', 'explain', 'repair'},
    'explain': {'explain', 'verify', 'repair'},
    'revise': {'revise', 'plan'},
    'reflect': {'reflect'},
    'exact': set(),
}


@dataclass(frozen=True)
class Card:
    id: str
    topics: tuple[str, ...]
    move: str
    text: str


def _tokens(text):
    return [m[0].casefold().replace('’', "'") for m in WORD.finditer(text)]


@lru_cache(maxsize=1)
def deck():
    cards = {}
    aliases = {}
    for path in sorted(DECK.glob('*.jsonl')):
        if path.name == 'fallback.jsonl':
            continue
        for line in path.read_text(encoding='utf-8').splitlines():
            if not line.strip():
                continue
            card_id, topics, move, text = json.loads(line)
            if card_id in cards or not topics or move not in COMPATIBLE['general'] or not text.strip():
                raise ValueError(f'Invalid conversation card {card_id} in {path.name}')
            card = Card(card_id, tuple(topics), move, text)
            cards[card_id] = card
            for topic in topics:
                phrase = tuple(_tokens(topic))
                if not phrase or phrase in aliases:
                    raise ValueError(f'Ambiguous conversation card phrase {topic!r} in {path.name}')
                aliases[phrase] = card
    return cards, aliases, tuple(sorted({len(phrase) for phrase in aliases}, reverse=True))


@lru_cache(maxsize=1)
def fallbacks():
    rows = (json.loads(line) for line in (DECK / 'fallback.jsonl').read_text(encoding='utf-8').splitlines() if line.strip())
    return dict(rows)


@lru_cache(maxsize=1)
def _inflected_aliases():
    aliases = {}
    for phrase, card in deck()[1].items():
        if len(phrase) < 2:
            continue
        key = tuple(map(understand.stem, phrase))
        aliases[key] = card if aliases.get(key, card) == card else None
    return aliases


def _mentions(text):
    _, aliases, widths = deck()
    words = list(WORD.finditer(text))
    tokens = [word[0].casefold().replace('’', "'") for word in words]
    stems = tuple(map(understand.stem, tokens))
    inflected = _inflected_aliases()
    matches = {}
    cells = None
    end = 0
    for start, word in enumerate(words):
        if start < end:
            continue
        for width in widths:
            if start + width > len(words):
                continue
            card = aliases.get(tuple(tokens[start:start + width])) or inflected.get(stems[start:start + width])
            if card is None:
                continue
            if cells is None:
                cells = scope.read(text)
            if scope.asserted(cells, word.start(), question=True):
                matches[card.id] = card
            end = start + width
            break
    return tuple(matches.values())


def _public_subject(text):
    question = topic_pack.read_question(text)
    if (question and not question.source and not EVALUATION.match(question.subject)
            and re.fullmatch(r"[\w'’ -]{3,76}", question.subject)):
        if question.kind in ('definition', 'word') or (question.kind == 'explanation' and re.fullmatch(
                r'how (?:does|do) .+ work[?!. ]*', text, re.I)):
            if len(question.words) <= 7:
                return question.subject
    return ''


def active_view(messages):
    """Start loose conversation at an explicit topic boundary. Recall can reach back."""
    for index in range(len(messages) - 1, -1, -1):
        message = messages[index]
        if message['role'] != 'user':
            continue
        match = _TOPIC_BOUNDARY.match(message['content'])
        if not match:
            continue
        clean = message['content'][match.end():].strip()
        current = clean if index == len(messages) - 1 else messages[-1]['content']
        from .chat_memory import is_recall
        if _REACH_BACK.search(current) or is_recall(current):
            if index == len(messages) - 1 and clean:
                return [*messages[:-1], dict(message, content=clean)]
            return messages
        instructions = [msg for msg in messages[:index] if msg['role'] == 'system']
        new_turn = [dict(message, content=clean)] if clean else []
        view = [*instructions, *new_turn, *messages[index + 1:]]
        return view if view and view[-1]['role'] == 'user' else messages
    return messages


def _split_topic(text):
    switches = list(SWITCH.finditer(text))
    return (text[switches[-1].end():], True) if switches else (text, False)


def _last_question(text):
    return re.split(r'(?<=[.!?])\s+', text.strip())[-1].strip()


def _focus(users, current, query, switched):
    cards = _mentions(current)
    if cards:
        return cards, ''
    named = _public_subject(query)
    if named or switched or not CONTINUATION.search(query):
        return (), named
    for turn in reversed(users[:-1]):
        previous, switch = _split_topic(turn)
        if not previous or len(previous) > 380 or LIMITED.search(previous) or restricted(previous) or CRISIS.search(previous):
            break
        cards = _mentions(previous)
        named = _public_subject(_last_question(previous))
        if cards or named:
            return cards, named
        if switch or not (ACK.fullmatch(previous) or CONTINUATION.search(previous)):
            break
    return (), ''


def _mentions_label(text, label):
    # Let natural wording such as "scanning" count for "scanner" before replacing a longer draft.
    words = {word[:5] for word in _tokens(text)}
    return any(word[:5] in words for word in _tokens(label) if len(word) >= 4)


def _render(move, cards, subject, query):
    if len(cards) > 1:
        options = ' or '.join(f'“{card.topics[0]}”' for card in cards[:2])
        if len(cards) > 2:
            return 'clarify', 'many-topics', fallbacks()['many-topics']
        return 'clarify', 'two-topics', fallbacks()['two-topics'].format(options=options)
    if ALTERNATE.search(query):
        return 'clarify', 'other', fallbacks()['other'].format(subject=subject)
    if cards and cards[0].move in COMPATIBLE[move]:
        return 'answer', cards[0].id, cards[0].text
    return 'clarify', move, fallbacks()[move].format(subject=subject)


def reply(messages, previous):
    """Offer the next useful turn only when the existing answer has left the topic unresolved."""
    if (os.environ.get('CAEL_CONVERSATION_CARDS', '1') == '0' or previous.get('sources')
            or previous.get('verification') or previous.get('confidence_label') in ('verified', 'sourced')):
        return None
    route = str(previous.get('route', ''))
    draft = str(previous.get('response', ''))
    schema_draft = route == 'chat/advice-schema'
    weak = WEAK.fullmatch(route) or ((DRAFTS.fullmatch(route) or route == 'chat/context-reasoning') and FILLER.search(draft))
    if not (weak or DRAFTS.fullmatch(route) or schema_draft):
        return None
    users = [m['content'].strip() for m in messages[-18:] if m['role'] == 'user'][-7:]
    if not users:
        return None
    text = users[-1]
    if not text or len(text) > 380 or any(rule.search(text) for rule in (CRISIS, LIMITED, EXACT_FORMAT, LIMITS)) or restricted(text):
        return None
    current, switched = _split_topic(text)
    if not current or ACK.fullmatch(current):
        return None
    query = _last_question(current)
    move = next((name for name, pattern in MOVE_RULES if pattern.search(query)), 'general')
    followup = CONTINUATION.search(query)
    request = '?' in query or DIRECT.search(re.sub(r'^please\s+', '', query, flags=re.I)) or followup or move == 'repair'
    statement = not request and TASK_STATEMENT.search(current)
    if not (request or statement):
        return None
    if not switched and any(LIMITS.search(turn) or CRISIS.search(turn) for turn in users[-3:-1]):
        return None
    cards, named = _focus(users, current, query, switched)
    subject = cards[0].topics[0] if cards else named
    if not subject:
        return None
    if statement and (len(cards) != 1 or (not weak and route != 'chat/general-answer-statement')):
        return None
    labels = cards[0].topics if cards else (subject,)
    explicit = len(cards) == 1 and request and cards == _mentions(query)
    direct = explicit and cards[0].move == move
    if schema_draft and not direct:
        return None
    if explicit and not (direct or followup):
        return None
    if not weak:
        if direct:
            # The schema heading can repeat the subject even when the actual steps are for an unrelated task.
            if schema_draft:
                draft = draft.partition('\n\n')[2] or draft
            words = set(map(understand.stem, _tokens(draft)))
            if any(set(map(understand.stem, _tokens(label))) <= words for label in labels):
                return None
        elif not (followup or statement) or any(_mentions_label(draft, label) for label in labels):
            return None
    status, card_id, text = _render(move, cards, subject, query)
    recent = [' '.join(m['content'].casefold().split()) for m in messages[-8:-1] if m['role'] == 'assistant']
    if ' '.join(text.casefold().split()) in recent:
        text = fallbacks()['repeat'].format(subject=subject)
        if ' '.join(text.casefold().split()) in recent:
            return None
        status, card_id = 'clarify', 'repeat'
    return {'response': text, 'route': 'chat/conversation-card' + ('-clarify' if status == 'clarify' else ''),
            'details': f'Handwritten conversation card {card_id}.'}
