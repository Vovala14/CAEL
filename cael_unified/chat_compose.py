"""Draft everyday responses from an explicit request and its stated constraints."""
from dataclasses import dataclass, replace
import re
from zlib import crc32

from . import discussion
from .conversation_cards import CRISIS
from .topic_pack import HIGH_STAKES
from .topic_pack_rules import restricted


_POLITE = r"(?:(?:please|can you|could you|would you) )?"
_MOODS = {
    'eerie': 'eerie', 'spooky': 'eerie', 'creepy': 'eerie', 'suspenseful': 'eerie',
    'hopeful': 'hopeful', 'optimistic': 'hopeful', 'upbeat': 'hopeful', 'warm': 'hopeful',
    'funny': 'funny', 'playful': 'funny', 'comic': 'funny', 'silly': 'funny',
    'quiet': 'quiet', 'gentle': 'quiet', 'calm': 'quiet',
}
_TONE = '|'.join(_MOODS)
_OPENING = re.compile(
    rf"{_POLITE}(?:write|draft|give me|come up with) (?:the |an? |one )?"
    rf"(?:(?P<tone>{_TONE}) )?(?:first sentence|opening (?:line|sentence)) (?:of|for|to) (?:an? |the )?"
    rf"(?:(?P<style>{_TONE}) )?(?:short )?(?P<genre>story|scene|mystery) (?P<brief>.+)", re.I)
_START = re.compile(
    rf"{_POLITE}(?:start|open|begin) (?:an? |the )?(?:(?P<style>{_TONE}) )?"
    rf"(?:short )?(?:story|scene) with (?:one|a single|an opening) sentence (?P<brief>.+)", re.I)
_PLACE = re.compile(r"(?:set )?(?P<where>in|at|on|inside|outside|under) (?P<place>.+)", re.I)
_THEME = re.compile(r"about (?P<theme>.+?)(?: (?P<location>(?:set )?(?:in|at|on|inside|outside|under) .+))?", re.I)
_TONE_EDIT = re.compile(
    rf"{_POLITE}(?:make (?:it|that|the opening)|try something) (?P<t>{_TONE})(?: instead)?", re.I)
_ANOTHER = re.compile(rf"{_POLITE}(?:give me |try |show me )?(?:one more|another)(?: version| opening| line| one)?", re.I)
_WHY = re.compile(r"why (?:that one|this one|that choice|this choice|did you pick that)", re.I)
_NEW_PRIORITY = re.compile(
    r"(?:actually[,:]? |instead[,:]? |now[,:]? )(?P<goal>.+?)(?: instead| now)?", re.I)

_CHOICES = (
    re.compile(r"(?:which would (?:you|we|i) (?:choose|pick)|which (?:is|would be) better) "
               r"(?P<goal>.+?)[,:] (?P<a>.+?) or (?P<b>.+)", re.I),
    re.compile(r"(?:would|should) (?:we use |i use )?(?P<a>.+?) or (?P<b>.+?) "
               r"(?:(?:work|be) (?:better|best) )?(?P<goal>(?:for|if|when|to) .+)", re.I),
)
_PRIORITIES = (
    ('record', r"\b(?:written (?:record|trace|trail|notes?)|paper trail|audit trail|record (?:of|to refer)|"
               r"(?:look|refer|check) (?:it |things |details |steps )?(?:up|back) later|"
               r"(?:skim|review|reread|read|look up|check) (?:it )?(?:on their own|later)|"
               r"(?:skim|review|read) (?:the )?(?:steps|details|instructions|notes) later)\b",
     'something people can read back later'),
    ('speed', r"\b(?:right away|immediately|quick (?:answer|reply|feedback|response)|"
              r"fast (?:answer|reply|feedback|response)|back and forth|real[- ]time feedback)\b",
     'a quick back-and-forth'),
    ('quiet', r"\b(?:silence|quiet(?:ly)?|without (?:sound|noise|speaking|talking)|cannot (?:talk|speak))\b",
     'keeping the exchange quiet'),
    ('offline', r"\b(?:offline|without (?:an? )?(?:internet|wi-fi|wifi|signal)|no (?:signal|internet|wi-fi|wifi))\b",
     'access without a connection'),
    ('revision', r"\b(?:edit together|update (?:it |the same |one )?(?:document|copy|page|plan)|"
                 r"(?:shared|one) editable copy|make changes together|keep (?:a|one) version up to date)\b",
     'keeping one editable version'),
)
_OPTIONS = (
    (r"(?:shared |online |collaborative )?(?:doc(?:ument)?|spreadsheet|wiki|text file)",
     {'record': 'keeps readable details together in one place',
      'revision': 'lets people edit one shared copy', 'quiet': 'can be read and updated silently'},
     'requires a way to share the document'),
    (r"(?:paper |written |shared |printed |illustrated |laminated )*(?:log(?:book)?|handout|"
     r"notebook|checklist|flyer|instruction sheet|booklet|reference sheet|poster)",
     {'record': 'gives people a page they can scan and return to',
      'quiet': 'can be read silently', 'offline': 'works without a connection'},
     'works best when the people who need it can get a copy'),
    (r"(?:short |recorded )*(?:voice note|voice message|audio recording)",
     {}, 'carries tone of voice and can be replayed'),
    (r"(?:short |recorded )*(?:video message|recorded demonstration)",
     {}, 'can show a demonstration that people can replay'),
    (r"(?:live |short |quick )*(?:phone call|video call|group call|conversation|call|"
     r"in-person meeting|face-to-face meeting|demonstration|live chat)",
     {'speed': 'lets someone ask and answer follow-up questions in real time'},
     'makes immediate discussion easier when everyone is available'),
    (r"(?:short |written |group )*(?:text message|text|email|message|message thread|chat thread)",
     {'record': 'leaves a written message people can reread',
      'quiet': 'doesn’t require speaking aloud'},
     'lets people reply when they are ready'),
    (r"(?:physical |shared |large )*(?:whiteboard|chalkboard|wall chart|noticeboard|notice board)",
     {'revision': 'lets people in the same room update one visible copy',
      'record': 'is available to consult again if people can see the board',
      'offline': 'can be used without a connection', 'quiet': 'can be read quietly'},
     'is easiest to consult in the room where it is displayed'),
)
_INTERVIEW = re.compile(
    rf"{_POLITE}(?:what (?:one |single )?question would you ask|what would you ask|"
    rf"give me (?:one |a )question to ask) (?P<role>.+)", re.I)
_ROLE = re.compile(r"(?P<role>.+?) (?:who|that) (?P<verb>[a-z]+) (?P<object>.+)", re.I)
_GAME = re.compile(
    rf"{_POLITE}(?:make up|invent|suggest|design|come up with) (?:an? |one )?(?:(?:quick|simple|short) )?"
    rf"(?:game|activity) for (?P<count>[2-6]|two|three|four|five|six) (?:players|people|friends|kids|adults)"
    rf" (?:(?:using|with) (?:nothing but|just|only) (?P<items>.+)|(?P<none>without (?:any )?(?:equipment|materials|props)))",
    re.I)
_RITUAL = re.compile(
    rf"{_POLITE}(?:invent|suggest|design|make up|think of|come up with) (?:an? |one )?"
    rf"(?:(?P<tone>quiet|low-key|simple|small) )?(?:(?P<welcome>welcome|welcoming|greeting) )?"
    rf"(?P<kind>ritual|celebration|tradition|icebreaker) (?:for|to mark) (?P<setting>.+)", re.I)
_DESIGN = re.compile(
    rf"{_POLITE}(?:suggest|propose|give me|think of) (?:a |one )?(?:small |simple |practical )?"
    rf"(?:design change|design improvement|change|idea) to make (?P<target>.+?) "
    rf"(?P<goal>easier to (?:organize|organise|put away|find|navigate|follow|read|repair|maintain|identify|use)|"
    rf"more (?:organized|organised|legible|accessible|welcoming))", re.I)
_LISTEN = re.compile(
    r"(?P<mixed>.+?)(?:[.!]\s*)?(?: I (?:just )?(?:want someone to listen|need someone to listen|"
    r"want to be heard|just want to vent)| Please (?:just )?listen)(?:[.!]*)", re.I)
_MIXED = re.compile(r"I (?P<event>.+?),? (?:but|and yet) I (?P<feeling>.+)", re.I)
_FEELING = re.compile(r"(?:feel |wish |miss |worry |keep thinking |am (?:worried|sad|nervous|scared|glad|excited)\b)", re.I)
_PLAIN = re.compile(r"[\w’' -]+")
_WORD_LIMIT = re.compile(r"\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten) words?\b", re.I)
_UNREAD = re.compile(r"\b(?:and then|or else|without|unless|instead of|except|exactly|only|at most|at least|"
                     r"before|after|while|because|but|if|whether|also|never|not|prior to|rather than)\b|n['’]t\b", re.I)
_NOT_THIS = re.compile(r"\b(?:write code|python|javascript|sql|regex|source code|murder|attack|"
                       r"gun|bloodshed|explosion|suicide|self-harm|breaking into)\b", re.I)
_COUNT = {'two': '2', 'three': '3', 'four': '4', 'five': '5', 'six': '6'}
_WHY_CONTEXT = {
    'record': 'Someone arriving later can find a detail without asking the original speaker to repeat it.',
    'speed': 'If the initial answer raises another question, you can ask that question while the person is there.',
    'quiet': 'Someone nearby doesn’t have to hear the exchange.',
    'offline': 'People can still consult it when a connection drops.',
    'revision': 'A correction goes in one place, so people have fewer copies to reconcile.',
}


@dataclass(frozen=True)
class Opening:
    tone: str
    place: str
    theme: str
    version: int = 0


@dataclass(frozen=True)
class Choice:
    a: str
    b: str
    priority: str
    purpose: str
    explain: bool = False


def _plain(text, *, relative=False):
    return (2 <= len(text) <= 100 and len(text.split()) <= 15 and _PLAIN.fullmatch(text)
            and not (_UNREAD.search(text) or _WORD_LIMIT.search(text))
            and (relative or not re.search(r"\b(?:who|what|how|should|must)\b", text, re.I)))


def _safe(text):
    return (len(text) <= 310 and '\n' not in text and text.count('?') <= 1
            and not (restricted(text) or CRISIS.search(text) or HIGH_STAKES.search(text) or _NOT_THIS.search(text)))


def _clean(text):
    return ' '.join(text.strip().rstrip('?.!').split())


def _cap(text):
    return text[:1].upper() + text[1:]


def _opening(question):
    parsed = _OPENING.fullmatch(question) or _START.fullmatch(question)
    if not parsed:
        return None
    fields = parsed.groupdict()
    moods = {_MOODS[term.casefold()] for key in ('tone', 'style') if (term := fields.get(key))}
    if len(moods) > 1:
        return None
    brief = parsed['brief']
    topic = _THEME.fullmatch(brief)
    place = _PLACE.fullmatch(topic['location'] if topic and topic['location'] else brief)
    theme = topic['theme'] if topic else ''
    if (not theme and not place or (place and not _plain(place['place']))
            or (theme and not _plain(theme))):
        return None
    default = 'eerie' if (fields.get('genre') or '').casefold() == 'mystery' else 'neutral'
    return Opening(next(iter(moods), default), f"{place['where']} {place['place']}" if place else '', theme)


def _scene(plan):
    # Each variant introduces a concrete incident. The user supplies the location or theme.
    subject = plan.theme or 'a small wooden box'
    names = ('Mara', 'Inez', 'Jules', 'Ren')
    name = names[crc32((plan.theme + '|' + plan.place).encode()) % len(names)]
    variants = {
        'neutral': (f'{name} found {subject} tucked under a chair', f'a visitor set down {subject} and asked for the owner'),
        'eerie': (f'{name} found {subject} with a note predicting what would be said next',
                  f'a stranger pointed to {subject} and whispered the name {name} had never told anyone'),
        'hopeful': (f'{name} brought {subject} back to the neighbor who had given up looking',
                    f'a visitor carried in {subject} and asked how they could help'),
        'funny': (f'{name} tried to return {subject} and was offered the manager’s job',
                  f'{name} put {subject} on the counter and asked whether it qualified for a refund'),
        'quiet': (f'{name} set {subject} down and waited for the last footsteps to fade',
                  f'{name} wrapped {subject} and listened as the rain thinned out'),
    }
    body = variants[plan.tone][plan.version % 2]
    return f'{_cap(plan.place)}, {body}.' if plan.place else f'{_cap(body)}.'


def _priority(text):
    if _UNREAD.search(re.sub(r"\bwithout (?:a |an )?(?:connection|sound|noise|speaking|talking|internet|wi-fi|wifi|signal)\b",
                             '', text, flags=re.I)):
        return None
    found = [(name, purpose) for name, pattern, purpose in _PRIORITIES if re.search(pattern, text, re.I)]
    return found[0] if len(found) == 1 else None


def _choice(question):
    for pattern in _CHOICES:
        parsed = pattern.fullmatch(question)
        if not parsed:
            continue
        goal = re.sub(r'^(?:for|if|when|to) ', '', parsed['goal'], flags=re.I)
        priority = _priority(goal)
        a, b = parsed['a'], parsed['b']
        if not (_plain(a) and _plain(b)) or a.casefold() == b.casefold() or any(
                re.search(r"\b(?:and|or)\b", option, re.I) for option in (a, b)):
            return None
        if priority:
            return Choice(a, b, *priority)
        if _plain(goal):
            return Choice(a, b, '', goal)
    return None


def _option(label):
    label = re.sub(r'^(?:a|an|the) ', '', label, flags=re.I)
    return next(((features, tradeoff) for pattern, features, tradeoff in _OPTIONS
                 if re.fullmatch(pattern, label, re.I)), None)


def _choose(plan):
    entries = [_option(option) for option in (plan.a, plan.b)]
    missing = [option for option, entry in zip((plan.a, plan.b), entries, strict=True) if entry is None]
    if missing:
        return f"What is {' and what is '.join(missing)}? Knowing how each works would help me compare them for {plan.purpose}.", False
    if not plan.priority:
        return f'What matters most for {plan.purpose}: getting a quick reply, keeping a record, or something else?', False
    reasons = [entry[0].get(plan.priority) for entry in entries]
    if all(reasons):
        return (f'{_cap(plan.a)} {reasons[0]}. {_cap(plan.b)} {reasons[1]}. '
                f'Both can serve that purpose, so I’d decide based on who needs access.'), True
    if not any(reasons):
        return f'How would you use {plan.a} or {plan.b} for {plan.purpose}? I can’t tell which would fit from that alone.', False
    index = 0 if reasons[0] else 1
    labels = (plan.a, plan.b)
    if plan.explain:
        return (f'{_cap(labels[index])} {reasons[index]}. {_WHY_CONTEXT[plan.priority]}', True)
    return (f'I’d choose {labels[index]} because it {reasons[index]}. '
            f'{_cap(labels[1-index])} {entries[1-index][1]}.'), True


def _start(question):
    return _opening(question) or _choice(question)


def _update(plan, question):
    if isinstance(plan, Opening):
        if edit := _TONE_EDIT.fullmatch(question):
            return replace(plan, tone=_MOODS[edit['t'].casefold()], version=0)
        if _ANOTHER.fullmatch(question):
            return replace(plan, version=plan.version + 1)
    if isinstance(plan, Choice):
        if edit := _NEW_PRIORITY.fullmatch(question):
            if priority := _priority(edit['goal']):
                return replace(plan, priority=priority[0], purpose=priority[1], explain=False)
        if _WHY.fullmatch(question):
            return replace(plan, explain=True)
    return None


def _render(plan):
    if isinstance(plan, Opening):
        return _answer(_scene(plan), 'opening')
    text, resolved = _choose(plan)
    return _answer(text, 'choice' if resolved else 'choice-clarify')


def _continuation(messages, current):
    if not any(pattern.fullmatch(current) for pattern in (_TONE_EDIT, _ANOTHER, _NEW_PRIORITY, _WHY)):
        return None
    history = messages[max(0, len(messages) - 15):-1]
    plan = None
    last_reply = None
    for message in history:
        text = message['content']
        if message['role'] == 'user':
            question = _clean(text)
            plan = ((_start(question) or (_update(plan, question) if plan and last_reply else None))
                    if _safe(text) else None)
            last_reply = None
        elif message['role'] == 'assistant' and plan:
            last_reply = text.strip() == _render(plan)['response']
    if plan and last_reply and (changed := _update(plan, current)):
        if isinstance(changed, Opening) and _ANOTHER.fullmatch(current) and changed.version >= 2:
            return _answer('Which part should change next: the mood, setting, or what happens?', 'opening-clarify')
        return _render(changed)
    return None


def _answer(text, kind):
    return dict(response=text, route=f'chat/compose-{kind}',
                details='Drafted for the requested conversation move and its stated constraints.')


def _game(question):
    parsed = _GAME.fullmatch(question)
    if not parsed:
        return None
    count = int(_COUNT.get(parsed['count'].casefold(), parsed['count']))
    material = (parsed['items'] or '').casefold()
    if re.fullmatch(r"(?:a |one |a standard |one standard )?(?:deck|pack) of (?:playing )?cards", material):
        return ("Try **Suit Detour**. Deal four cards to each of the " + str(count) +
                " players. Each round, turn the top undealt card face up as the target. Everyone chooses one card "
                "from their hand and reveals it together. Among cards of a different suit from the target, closest "
                "rank wins (ace low, then 2 through king). If none qualify, highest rank wins. A tie scores nothing. "
                "The winner keeps the target as a point; discard the played cards. After four rounds, most targets "
                "wins. Tied players share the win.")
    if count <= 4 and re.fullmatch(r"(?:a|one|a single) (?:blank )?(?:sheet|piece) of paper", material):
        return (f"Try **Last Corner** with {count} players. Lay the sheet flat. Take turns going around the group. "
                "On your turn fold either one or two still-flat original corners inward, without unfolding any "
                "corner already played. The player who folds the last corner wins. Unfold the sheet and rotate "
                "who starts for the next round.")
    if parsed['none']:
        return (f"Try **Place Relay** with {count} players. The first player names a place. On each turn, name "
                "something you could find there and a different place where that thing could also belong. The next "
                "person starts from the new place. Repeating a place or thing breaks the chain. If everyone takes "
                "two turns without breaking it, the group wins.")
    return None


def _interview(question):
    parsed = _INTERVIEW.fullmatch(question)
    if not parsed or not _plain(parsed['role'], relative=True):
        return None
    if role := _ROLE.fullmatch(parsed['role']):
        verb = role['verb'].casefold()
        if verb in ('has', 'is'):
            verb = {'has': 'have', 'is': 'be'}[verb]
        elif verb.endswith('ies'):
            verb = verb[:-3] + 'y'
        elif re.search(r'(?:ches|shes|sses|xes|zzes|oes)$', verb):
            verb = verb[:-2]
        elif verb.endswith('s'):
            verb = verb[:-1]
        return f'What’s one thing you do to {verb} {role["object"]} that most people never see?'
    target = re.sub(r'^(?:a |an |the )', '', parsed['role'], flags=re.I)
    return f'What do people usually misunderstand about the work of {parsed["role"]}?' if target else None


def _ritual(question):
    parsed = _RITUAL.fullmatch(question)
    if not parsed or not _plain(parsed['setting']):
        return None
    setting = parsed['setting']
    tone = (parsed['tone'] or '').casefold()
    intro = f'For {setting}, try this: '
    if tone in ('quiet', 'low-key'):
        return (intro + 'each person takes a turn pointing to something the group made or worked on together. '
                'Give everyone a moment to look, then acknowledge it with a wave or a nod. End with everyone '
                'choosing a detail they want to remember.')
    if parsed['welcome'] or re.search(r'\b(?:new|first|join\w*|meet\w*)\b', setting, re.I):
        return (intro + 'pair a newcomer with someone who knows the group. Each shares one thing they hope to try. '
                'Have the pair choose one small way to do it together at the next meeting. Passing is fine.')
    return (intro + 'go around once and have each person name a small thing that went well and who helped it happen. '
            'Finish by picking one thing the group wants to carry into its next meeting.')


def _design(question):
    parsed = _DESIGN.fullmatch(question)
    if not parsed or not _plain(parsed['target']):
        return None
    target = parsed['target']
    if (re.search(r"\b(?:drawers?|containers?|boxes|cubbies|trays?|bins?)\b", target, re.I)
            and re.search(r"\b(?:organi[sz]\w*|put away)\b", parsed['goal'], re.I)):
        return (f'For {target}, add labeled dividers so each kind of item has a visible slot. '
                'Put the label at the front of the slot so people can find the right place even when it’s empty.')
    from .shared_fallback import Request, _design as build
    result = build(Request('proposal', parsed['goal'], question, target=target))
    return result['response'] if result else None


def _second_person(text):
    terms = {'my': 'your', 'mine': 'yours', 'me': 'you', 'myself': 'yourself', 'I': 'you',
             'I am': 'you are', "I'm": 'you’re', 'I’m': 'you’re', 'I was': 'you were'}
    text = re.sub(r"\b(?:" + '|'.join(re.escape(term) for term in sorted(terms, key=len, reverse=True)) + r")\b",
                  lambda match: terms[match[0]], text)
    return re.sub(r"^am\b|^was\b", lambda match: {'am': 'are', 'was': 'were'}[match[0]], text)


def _listen(text):
    explicit = _LISTEN.fullmatch(text)
    body = _clean(explicit['mixed']) if explicit else text
    parts = _MIXED.fullmatch(body)
    if not parts or not _FEELING.match(parts['feeling']):
        return None
    if not explicit and (not parts['event'].casefold().startswith(('finally ', 'finished ', 'got ', 'passed ', 'made ', 'managed '))
                         or '?' in body):
        return None
    event = _second_person(parts['event'].rstrip('.,'))
    feeling = _second_person(parts['feeling'])
    return f"You {event}, and you {feeling}. Both can be true. I’m listening."


def reply(text, messages):
    if not _safe(text):
        return None
    current = _clean(text)
    if plan := _start(current):
        return _render(plan)
    if continuation := _continuation(messages, current):
        return continuation
    for kind, draft in (('game', _game), ('question', _interview), ('ritual', _ritual),
                        ('design', _design), ('listen', _listen)):
        if response := draft(current):
            return _answer(response, kind)
    return None


def clarify(messages, earlier):
    """Offer a focused choice clarification only when the existing route did not answer."""
    if not re.fullmatch(r"chat/(?:team-last-resort|guard-unsure|talk-unsure|evidence-missing|"
                        r"general-answer-decide|followup-noted)", earlier.get('route', '')):
        return None
    text = messages[-1]['content']
    plan = _choice(_clean(text)) if _safe(text) else None
    candidate = _render(plan) if plan else None
    return candidate if candidate and candidate['route'] == 'chat/compose-choice-clarify' else None
