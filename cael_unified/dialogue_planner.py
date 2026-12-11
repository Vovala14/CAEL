"""Replay user-stated goals and revision transactions in ordinary chat."""
from dataclasses import dataclass, replace
from functools import lru_cache
import json
from pathlib import Path
import re

from . import request_checks
from .conversation_activities import ACTIVITIES
from .topic_pack import HIGH_STAKES
from .topic_pack_rules import restricted
from .conversation_cards import CRISIS

_NUMBERS = request_checks._NUMBER | dict(zero=0)
_N = r'(?:\d{1,3}|' + '|'.join(_NUMBERS) + ')'
_CUE_FILE = Path(__file__).with_name('dialogue_cues.json')
_SPLIT = re.compile(r'[.!?;]+(?:\s+|$)|,\s*(?=(?:no|without|under|we|i|keep|make|add|also|mention|change)\b)|'
                    r'\s+and\s+(?=(?:no|without|under|we|i|keep|make|add|also|mention|change|drop|remove)\b)', re.I)
_EXTRA = re.compile(r"\b(?:unless|except|at least|per person|as long as|provided|"
                    r"and then|only if|maximum budget|hard cap|(?:reply|answer) (?:in|with)|"
                    r"quote exactly|access token|password|diagnos\w*)\b|[<>{}`]", re.I)
_FOLLOW = re.compile(r"^(?:also\b|and\b|make (?:it|that|the note)\b|keep\b|change (?:it|that|the time|the recipient)\b|"
                     r"switch\b|drop\b|remove\b|add\b|mention\b|leave out\b|"
                     r"(?:we|i) (?:have|only have|can|can only|can't|cannot|don't|do not)\b|"
                     r"no\b|without\b|(?:actually|instead)\b|send it to\b)", re.I)
_NEW_QUESTION = re.compile(r"^(?:why|who|where|how (?:does|do|is|did)|define|what (?:is|was|are)|"
                           r"tell me about|calculate|translate|explain)\b", re.I)
_ACK = re.compile(r'^(?:ok(?:ay)?|thank you|cool|great|right|sure|perfect|yes|nice)$', re.I)
_RESTORE = re.compile(r"^(?:(?:let's )?keep everything else(?: the same)?|everything else stays(?: the same)?)$", re.I)
_DURATION = re.compile(rf"(?:(?:we|i) (?:only |just )?(?:have|can spare)|(?:keep|make) (?:it|each|the whole plan)|"
                       rf"(?:it )?needs to (?:fit|take)(?: in)?|for|"
                       rf"(?:the )?(?:time limit|budget) is|no longer than)?\s*"
                       rf"(?P<bound>under|within|less than|no more than|at most|in)?\s*(?P<number>{_N})\s*(?:minutes?|mins?)(?: (?:each|total|tops|max))?", re.I)
_COUNT = re.compile(rf"(?:(?:make (?:it|that)|give me|suggest|i (?:want|need)|we (?:want|need)) )?(?:exactly |just )?"
                    rf"(?P<number>{_N})(?: (?:ideas?|options?|suggestions?|steps?|dinners?|meals?|breaks?))?(?: instead)?", re.I)
_MORE = re.compile(rf"(?:give me|suggest|recommend|list) (?P<number>{_N}) more(?: [\w' -]+)?", re.I)
_GROUP = re.compile(rf"(?:(?:for )?(?P<a>{_N}) (?:people|participants|members|colleagues|of us)|"
                    rf"(?:there are|there will be|we have|we're|we are) (?P<b>{_N})(?: (?:people|participants|members|colleagues|of us|total|in all))?)", re.I)
_ATTENDANCE = tuple((value, re.compile(pattern, re.I)) for value, pattern in (
    ('room', r'(?:all of us|everyone|we(?: are|’re|\'re)) (?:are |will be |is )?(?:in person|in the room|on site|on-site)|(?:it is |it\'s )?in person'),
    ('remote', r'(?:everybody|everyone|all of us|the whole group) (?:is |are |will be )?(?:remote|online|joining remotely)'),
    ('mixed', rf'(?:some of us|some people|a few people|one person|(?:{_N}) (?:of us|people|members|colleagues)) '
              r'(?:is |are |will be )?(?:remote|joining remotely|joining from home|online)|(?:it is |it\'s |we need )?hybrid'),
))
_LIMITS = re.compile(r"(?:(?:we|i) (?:can only use|only have|have only|have just)|(?:we|i) (?:can use|have on hand)|"
                      r"only (?:use|using)|(?:the )?only (?:tools|ingredients|equipment|options) (?:we have|i have|are)|"
                      r"with only) (.+?)(?: now| from now on)?", re.I)
_ADD = re.compile(r"(?:we|i) (?:also (?:have|can use)|have added|have now got) (.+)", re.I)
_EXCLUDE = re.compile(r"(?:no |without |avoid |don't (?:use|include|mention|offer|take|make it about) |"
                      r"do not (?:use|include|mention|offer|take) |we (?:don't|do not) want |"
                      r"(?:we|i) (?:can't|cannot) (?:use|do|have) )(.+)", re.I)
_ALLOW = re.compile(r"(?:(?:we|you|i) can (?:use|have|mention|include|use it with) (.+?) now|"
                    r"allow (.+?)(?: again)?|(.+?) (?:is|are) (?:fine|okay|allowed) now)", re.I)
_TONE = re.compile(r"(?:(?:make|keep) (?:it|the note|the message) )?(more formal|less formal|formal|"
                   r"more casual|casual|warmer|warm|friendlier|friendly|more neutral|neutral|short|shorter|brief)(?: please)?", re.I)
_RECIPIENT = re.compile(r"(?:address it to|send it to|it's for|it is for|the recipient is|make it for) (.+?)(?: instead)?", re.I)
_DAY = (r"(?:mon(?:day)?|tue(?:sday)?|wed(?:nesday)?|thu(?:rsday)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?|"
        r"today|tomorrow|this evening|this morning|this afternoon|next week)(?: (?:morning|afternoon|evening|night))?"
        r"(?: at \d{1,2}(?::\d{2})?\s*(?:a\.?m\.?|p\.?m\.?))?")
_DATE = re.compile(rf"(?:(?:change (?:it|the time)|move (?:it|that)|switch) to |(?:make it|keep it on|"
                   rf"let's do|how about|the new (?:time|date) is) )?(?P<date>{_DAY})(?: instead)?", re.I)
_REPLACE_VALUE = re.compile(rf"(?:replace|swap) (.+?) (?:with|for) (.+)|(?P<new>{_DAY}) (?:not|instead of|rather than) (?P<old>{_DAY})", re.I)
_REASON = re.compile(r"(?:give this reason|mention(?: that)?|the reason is) (.+)", re.I)
_EVENT = re.compile(
    rf"(?:(?:please |can you |could you )?(?:suggest|recommend|propose|give me|come up with)|"
    rf"what is) (?:(?P<count>{_N}) |a |an )?"
    rf"(?:(?P<tone>simple|small|quick|low[- ]key|quiet|short|brief) )?"
    rf"(?:ideas?|ways?|plans?|activit(?:y|ies))(?: for how)? to "
    rf"(?P<verb>celebrate|mark|debrief|reflect on|review) (?P<subject>.+)", re.I)
_EVENT_TRAILING = re.compile(r'\s+(?=(?:in|under|within|for|without)\b)', re.I)
_MESSAGE = re.compile(
    r"^(?:please |can you |could you )?(?:write|draft|compose|help me write) "
    r"(?:(?:a|an|one|the) )?(?:(short|brief|warm|friendly|formal|casual) )?(?:note|message|text|email) (.+)$", re.I)
_MESSAGE_HEADS = (
    ('move', re.compile(r"(?:(?:to|for) (?P<who>.+?) (?:to|asking to) |to )"
                        r"(?:reschedule|move|postpone) (?P<topic>.+?) (?:(?:to|until) (?P<date>.+))", re.I)),
    ('remind', re.compile(r"to (?:remind|follow up with) (?P<who>.+?) (?:about|on) (?P<topic>.+)", re.I)),
    ('thanks', re.compile(r"to thank (?P<who>.+?) for (?P<topic>.+)", re.I)),
    ('decline', re.compile(r"(?:(?:to|for) (?P<who>.+?) (?:to|politely) |to )(?:decline|turn down) (?P<topic>.+)", re.I)),
    ('invite', re.compile(r"to invite (?P<who>.+?) to (?P<topic>.+?)(?: on (?P<date>.+))?", re.I)),
)
_TOKEN_SAFE = re.compile(r"[\w'’ -]+", re.UNICODE)
_MENTION_SAFE = re.compile(r"[\w'’ ,:-]+", re.UNICODE)
_EVENT_BAN = {
    'writing': r'writing|written notes?|typing', 'screens': r'screens?|devices?',
    'audio': r'audio|phone calls?|sound|calls|phones?', 'video': r'video|video calls?|cameras?',
    'talking': r'speaking|talking|speeches?|a speech|making speeches',
    'buying': r'purchases?|(?:buying|spending) (?:anything|money)|any cost|paying|money',
    'food': r'food|drinks?|snacks?|refreshments?|alcohol', 'gifts': r'gifts?|presents?',
    'online': r'(?:the )?(?:internet|wi[- ]?fi)|going online|online access',
}
_DRAFT_BAN = {
    'reason': r'(?:any |a |the )?reason|providing a reason|explaining why',
    'date': r'(?:any |a |the |new |another )?(?:dates?|times?)|offering another time|proposing a time',
    'blame': r'blame|blaming (?:them|anyone)|sounding accusatory',
    'apology': r'apologi[sz]ing|apologies|an apology|saying sorry',
    'emoji': r'emoji(?:s)?|emoticons?', 'exclamation': r'exclamation marks?|exclamation points?',
}
_CHANNELS = {
    'room': r'a room|in person|in the room|a shared room|the meeting room',
    'chat': r'(?:a |our |the )?(?:group chat|chat|slack|text(?: messages?)?|messaging)',
    'email': r'(?:group )?e[- ]?mails?',
    'phone': r'(?:a |an |our |the )?(?:phone|telephone|audio calls?|phone calls?|voice calls?)',
    'video': r'(?:a |our |the )?(?:video calls?|zoom|teams|google meet|meet)',
}
_EVENT_DEFAULT = frozenset(_CHANNELS)
_SHOW_CHANNEL = {'chat': 'a group chat', 'email': 'a shared email thread'}
_NAMED_MOVE = re.compile(r'\b(?:to|for) .+? (?:to|asking to) (?:reschedule|move|postpone)\b', re.I)


@dataclass(frozen=True)
class Event:
    kind: str
    subject: str
    count: int = 1
    minutes: int | None = None
    people: int | None = None
    attendance: str = 'room'
    channels: frozenset[str] | None = None
    exclude: frozenset[str] = frozenset()
    tone: str = ''
    shown: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Draft:
    kind: str
    subject: str
    recipient: str = ''
    date: str | None = None
    tone: str = 'neutral'
    brief: bool = False
    reason: str | None = None
    exclude: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Edit:
    field: str
    value: object
    mode: str = 'set'


@dataclass(frozen=True)
class Parsed:
    edits: tuple[Edit, ...] = ()
    unresolved: tuple[str, ...] = ()


def _clean(text):
    return ' '.join(text.strip().replace('’', "'").split()).strip(' ?.!,;')


def _safe(text):
    return (isinstance(text, str) and 0 < len(text) <= 420 and '\n' not in text
            and not (restricted(text) or CRISIS.search(text) or HIGH_STAKES.search(text)))


def _literal(text, *, expanded=False):
    return (text and len(text) <= 120 and len(text.split()) <= 18
            and (_MENTION_SAFE if expanded else _TOKEN_SAFE).fullmatch(text)
            and not _EXTRA.search(text) and not restricted(text))


def _number(text):
    return int(text) if text.isdecimal() else _NUMBERS[text.casefold()]


def _parts(text):
    return tuple(value for clause in _SPLIT.split(text) if (value := _clean(clause)))


@lru_cache(maxsize=1)
def _cues():
    with _CUE_FILE.open(encoding='utf-8') as stream:
        payload = json.load(stream)
    assert payload['schema'] == 1
    return tuple((re.compile(re.escape(cue) + r'(?=$|\W)[,:!?. ]*', re.I), details['move'])
                 for cue, details in sorted(payload['cues'].items(), key=lambda item: -len(item[0])))


def _cue(text):
    for pattern, move in _cues():
        if match := pattern.match(text):
            rest = text[match.end():].strip()
            if move in ('correction', 'clarify', 'switch') or not rest:
                return move, rest
    return '', text


def _aliases(text, source):
    value = re.sub(r'^(?:any|a|an|the|our) ', '', text.strip().casefold())
    return next((label for label, pattern in source.items() if re.fullmatch(pattern, value)), None)


def _items(text):
    return tuple(term.strip(' ,') for term in re.split(r'\s*,\s*|\s+(?:and|or)\s+', text, flags=re.I) if term.strip(' ,'))


def _bans(state):
    if isinstance(state, Event):
        return _EVENT_BAN
    if isinstance(state, Draft):
        return _DRAFT_BAN
    return request_checks._NO


def _ban_changes(state, clause):
    match = _EXCLUDE.fullmatch(clause)
    mode = 'add'
    if not match:
        match = _ALLOW.fullmatch(clause)
        mode = 'remove'
    if not match:
        return None
    tail = next(value for value in match.groups() if value)
    phrases = _items(tail)
    aliases = _bans(state)
    resolved = [_aliases(name, aliases) for name in phrases]
    if not phrases or not all(resolved):
        return Parsed(unresolved=(clause,))
    return Parsed((Edit('exclude', frozenset(resolved), mode),))


def _equipment(state, tail, mode):
    if isinstance(state, Draft):
        return None
    if isinstance(state, Event):
        bank = (_CHANNELS,)
    else:
        bank = (request_checks._TOOL, request_checks._FOOD) if state.task == 'meal' else (request_checks._TOOL,)
    slots = ('channels',) if isinstance(state, Event) else ('equipment', 'foods')
    groups = [set() for _ in bank]
    for item in _items(tail):
        for i, table in enumerate(bank):
            if value := _aliases(item, table):
                groups[i].add(value)
                break
        else:
            return None
    return tuple(Edit(name, frozenset(group), mode) for name, group in zip(slots, groups) if group)


def _changes(state, clause):
    if not _literal(clause, expanded=True):
        return Parsed(unresolved=(clause,))
    if _RESTORE.fullmatch(clause):
        return Parsed()
    if not isinstance(state, Draft):
        if match := _DURATION.fullmatch(clause):
            minutes = _number(match['number']) - (str(match['bound']).casefold() in ('under', 'less than'))
            return Parsed((Edit('minutes', minutes),)) if 1 <= minutes <= 120 else Parsed(unresolved=(clause,))
        if match := _COUNT.fullmatch(clause):
            count = _number(match['number'])
            return Parsed((Edit('count', count),)) if 1 <= count <= 6 else Parsed(unresolved=(clause,))
        if match := _MORE.fullmatch(clause):
            count = _number(match['number'])
            if 1 <= count <= 6 and (isinstance(state, Event) or state.task != 'interview'):
                return Parsed((Edit('count', count),))
            return Parsed(unresolved=(clause,))
        for mode, reader in (('set', _LIMITS), ('add', _ADD)):
            if match := reader.fullmatch(clause):
                actions = _equipment(state, match[1], mode)
                return Parsed(actions) if actions else Parsed(unresolved=(clause,))
    if bans := _ban_changes(state, clause):
        return bans
    if isinstance(state, Event):
        for attendance, pattern in _ATTENDANCE:
            if pattern.fullmatch(clause):
                return Parsed((Edit('attendance', attendance),))
        if match := _GROUP.fullmatch(clause):
            count = _number(match['a'] or match['b'])
            return Parsed((Edit('people', count),)) if 1 <= count <= 100 else Parsed(unresolved=(clause,))
        if match := _TONE.fullmatch(clause):
            if match[1].casefold() in ('brief', 'short', 'shorter'):
                return Parsed((Edit('tone', 'brief'),))
        if re.fullmatch(r'(?:keep it |make it |it should be )?(?:quiet|small|low[- ]key|simple)', clause, re.I):
            return Parsed((Edit('tone', 'quiet'),))
        if re.fullmatch(r'(?:keep it free|make it free|it needs to be free|we have (?:no|zero) budget|we cannot spend money)', clause, re.I):
            return Parsed((Edit('exclude', frozenset({'buying'}), 'add'),))
    if isinstance(state, Draft):
        if match := _TONE.fullmatch(clause):
            tone = match[1].casefold()
            if tone in ('brief', 'short', 'shorter'):
                return Parsed((Edit('brief', True),))
            return Parsed((Edit('tone', {'warmer':'warm', 'friendlier':'warm', 'friendly':'warm',
                                         'more formal':'formal', 'less formal':'casual', 'more casual':'casual',
                                         'more neutral':'neutral'}.get(tone, tone)),))
        if match := _RECIPIENT.fullmatch(clause):
            if _literal(match[1]) and len(match[1].split()) <= 5 and not re.search(r'\b(?:and|or|not|then|with)\b', match[1], re.I):
                return Parsed((Edit('recipient', match[1]),))
        if match := _DATE.fullmatch(clause):
            if state.kind in ('move', 'invite'):
                return Parsed((Edit('date', match['date']),))
        if match := _REPLACE_VALUE.fullmatch(clause):
            old, new = (match['old'], match['new']) if match['new'] else match.groups()[:2]
            if old and new and state.date and old.casefold() == state.date.casefold() and _DATE.fullmatch(new):
                return Parsed((Edit('date', new),))
            if old and new and state.recipient and old.casefold() == state.recipient.casefold() and _literal(new):
                return Parsed((Edit('recipient', new),))
        if match := _REASON.fullmatch(clause):
            if _literal(match[1], expanded=True) and not re.search(r'\b(?:and no|without|instead|please|also|replace)\b', match[1], re.I):
                return Parsed((Edit('reason', match[1]),))
        if re.fullmatch(r'(?:leave|take|drop|remove) (?:out )?(?:the )?(?:reason|date|time)', clause, re.I):
            label = 'reason' if clause.casefold().endswith('reason') else 'date'
            return Parsed((Edit('exclude', frozenset({label}), 'add'),))
    return Parsed(unresolved=(clause,))


def _parse_edits(state, text):
    edits, unresolved = [], []
    for part in _parts(text):
        cue, remainder = _cue(part)
        if cue in ('correction', 'clarify'):
            if not remainder:
                unresolved.append(part)
                continue
            part = remainder
        part = re.sub(r'^(?:also|and) ', '', part, count=1, flags=re.I)
        changes = _changes(state, part)
        edits.extend(changes.edits)
        unresolved.extend(changes.unresolved)
    return Parsed(tuple(edits), tuple(unresolved))


def _apply(state, edits):
    values, set_by_turn = {}, {}
    for edit in edits:
        if edit.mode == 'set':
            if edit.field in set_by_turn and set_by_turn[edit.field] != edit.value:
                return None, f'two different values for {edit.field}'
            set_by_turn[edit.field] = edit.value
            values[edit.field] = edit.value
            continue
        current = values.get(edit.field, getattr(state, edit.field))
        current = current or frozenset()
        values[edit.field] = current | edit.value if edit.mode == 'add' else current - edit.value
    changed = replace(state, **values)
    if isinstance(changed, Draft):
        if 'reason' in changed.exclude:
            if values.get('reason'):
                return None, 'whether to include the reason'
            changed = replace(changed, reason=None)
        if 'date' in changed.exclude:
            if values.get('date'):
                return None, 'whether to include the date or time'
            changed = replace(changed, date=None)
        if (changed.reason and 'date' in changed.exclude
                and re.search(rf'\b{_DAY}\b', changed.reason, re.I)):
            return None, 'whether the added detail may contain a date or time'
    return changed, ''


def _separate_start_subject(body):
    for match in _EVENT_TRAILING.finditer(body):
        tail = body[match.end():].strip()
        if re.match(rf'(?:under|within|in (?:under|no more than)|without|for {_N} (?:people|members|colleagues|participants))\b', tail, re.I):
            return body[:match.start()].strip(), tail
    return body, ''


def _start(text):
    if not _safe(text):
        return None
    parts = _parts(text)
    if not parts:
        return None
    first, *further = parts
    if match := _EVENT.fullmatch(first):
        subject, tail = _separate_start_subject(match['subject'])
        count = _number(match['count'] or 'one')
        if not _literal(subject) or not 1 <= count <= 6 or re.search(r'\b(?:without|no|only|and|or|under)\b', subject, re.I):
            return None
        state = Event('debrief' if match['verb'].casefold() in ('debrief', 'review', 'reflect on') else 'celebration',
                      subject, count=count, tone=match['tone'] or '')
        extra = [tail, *further] if tail else further
        return state, _parse_edits(state, '. '.join(extra))
    if match := _MESSAGE.fullmatch(first):
        tone, spec = match.groups()
        for kind, grammar in _MESSAGE_HEADS:
            if not (found := grammar.fullmatch(spec)):
                continue
            fields = found.groupdict()
            topic, name, date = fields['topic'], fields.get('who') or '', fields.get('date')
            if (not _literal(topic) or re.search(r'\b(?:with|without|no|only|and|but)\b', topic, re.I)
                    or (name and (not _literal(name) or len(name.split()) > 5))
                    or (date and not _DATE.fullmatch(date))):
                continue
            state = Draft(kind, topic, name, date, 'warm' if tone == 'friendly' else tone or 'neutral',
                          tone in ('brief', 'short'))
            return state, _parse_edits(state, '. '.join(further))
    old = request_checks.read(text)
    if old and not old.incomplete and old.task not in ('message', 'comparison'):
        return old, Parsed()
    return None


def _channels(state):
    channels = _EVENT_DEFAULT if state.channels is None else state.channels
    if state.attendance in ('mixed', 'remote'):
        channels = channels - {'room'}
    if state.exclude & {'video', 'screens'}:
        channels = channels - {'video'}
    if state.exclude & {'audio', 'talking'}:
        channels = channels - {'phone', 'video'}
    if state.exclude & {'writing', 'screens'}:
        channels = channels - {'chat', 'email'}
    if 'online' in state.exclude:
        channels = channels - {'chat', 'email', 'video'}
    return channels


def _event(state):
    channels = _channels(state)
    if not channels:
        if state.channels and state.channels <= {'chat', 'email'}:
            limits = state.exclude & {'writing', 'screens', 'online'}
            if limits:
                plain = {'writing': 'writing', 'screens': 'screens', 'online': 'online access'}
                limit = ' and '.join(plain[item] for item in sorted(limits))
                names = ' and '.join(_SHOW_CHANNEL[item] for item in sorted(state.channels))
                return None, (f'The current plan allows {names} and rules out {limit}. '
                              'Could everyone use another channel, or can that restriction change?')
        return None, 'I can’t find an available channel that everyone can use under those limits. What other channel is available?'
    choices = []
    needs_later = set()
    for activity in ACTIVITIES:
        compatible = activity.channels & channels
        if activity.kind != state.kind or activity.title in state.shown or not compatible or state.exclude & activity.exclusions:
            continue
        if activity.per_person and state.people is None:
            continue
        total = activity.minutes + activity.per_person * (state.people or 0)
        if state.minutes is not None:
            if total > state.minutes:
                continue
            if activity.requires_later:
                needs_later.update(compatible)
                continue
        channel = min(compatible)
        if state.tone.casefold() in ('quiet', 'low-key', 'low key') and channel == 'video':
            continue
        score = (activity.title == 'A quiet group thank-you' and state.tone.casefold() == 'quiet',
                 (channel == 'room') == (state.attendance == 'room'), -total)
        choices.append((score, activity, channel, total))
    options = sorted(choices, key=lambda row: row[0], reverse=True)[:state.count]
    if not options and needs_later:
        names = ' or '.join(_SHOW_CHANNEL.get(channel, channel) for channel in sorted(needs_later))
        return None, (f'You can send a prompt in {names} within {state.minutes} minutes, but the debrief '
                      'depends on when people reply. Can replies come later, or does the whole debrief '
                      'need to finish within that time on a live channel?')
    if len(options) != state.count:
        return None, 'I can’t fit that many activities within the current limits. Which matters most to adjust: the count, the time, or the available channels?'
    output = []
    for index, (_, activity, channel, total) in enumerate(options, 1):
        lead = f'{index}. **{activity.title}**' if state.count > 1 else f'**{activity.title}**'
        body = activity.detail.format(goal=state.subject, channel=_SHOW_CHANNEL.get(channel, channel))
        if state.minutes is not None and activity.kind == 'celebration' and channel in _SHOW_CHANNEL:
            body += ' The timed part is sending the message. Optional replies can come later.'
        output.append(f'{lead} (~{total} min of effort). {body}')
    return '\n'.join(output), ''


def _draft(state):
    date = state.date if 'date' not in state.exclude else None
    who = f' {state.recipient}' if state.recipient else ''
    if state.tone == 'formal':
        head = f'Dear{who},' if who else 'Hello,'
    else:
        head = f'Hi{who},'
    topic = state.subject
    if state.kind == 'move':
        body = (f'Could we move {topic} to {date}? Please let me know if that works for you.' if date
                else f'Could we find another time for {topic}? Please let me know what works for you.')
    elif state.kind == 'remind':
        body = f'I’m checking in about {topic}. Could you send me an update when you have a chance?'
    elif state.kind == 'thanks':
        body = f'Thank you for {topic}. I appreciate the time you took to help.'
    elif state.kind == 'decline':
        body = f'Thank you for inviting me to {topic}. I won’t be able to make it.'
    else:
        body = f'Would you like to join me for {topic}' + (f' on {date}?' if date else '?')
    if state.reason:
        reason = state.reason[0].upper() + state.reason[1:]
        body += f' {reason}.'
    if not state.brief and state.kind != 'thanks':
        if state.tone == 'warm':
            body += ' I appreciate it.'
        elif state.tone == 'casual':
            body += ' Thanks!'
        elif state.tone == 'formal':
            body += ' Thank you.'
    if 'exclamation' in state.exclude:
        body = body.replace('!', '.')
    return f'{head}\n\n{body}', ''


def _result(state, *, notice='', revision=False):
    if isinstance(state, Event):
        kind, (body, failure) = 'event', _event(state)
        fields = dict(subject=state.subject, count=state.count, minutes=state.minutes, people=state.people,
                      attendance=state.attendance, channels=sorted(_channels(state)), exclusions=sorted(state.exclude))
    elif isinstance(state, Draft):
        kind, (body, failure) = 'draft', _draft(state)
        fields = dict(subject=state.subject, recipient=state.recipient, date=state.date, tone=state.tone,
                      brief=state.brief, reason=state.reason, exclusions=sorted(state.exclude))
    else:
        kind = 'practical'
        plan = request_checks._plan(state)
        fields = dict(plan['request_check'])
        body = plan['response']
        failure = body if plan['request_check']['state'] != 'checked-plan' else ''
    return dict(route=f"chat/dialogue-plan-{'clarify' if notice or failure else kind}",
                response=notice or failure or body,
                dialogue_state=dict(goal=kind, revision=revision, status='clarify' if notice or failure else 'ready', **fields),
                details='Replayed explicit user changes and checked the resulting goal against its constraints.')


def _notice(unresolved):
    if not unresolved:
        return 'Which part should change? I’m keeping the current plan in the meantime.'
    return ('I’m keeping the earlier requirements. Could you clarify '
            + ' and '.join(f'“{part[:90]}”' for part in unresolved[:2]) + '?')


def _previous_items(messages, start, stop, state):
    """Find the last displayed set of options in this goal before adding more."""
    if isinstance(state, Event):
        available = {activity.title for activity in ACTIVITIES if activity.kind == state.kind}
    else:
        available = {action.label for action in request_checks.practical_actions.CATALOG[state.task]}
    for message in reversed(messages[start:stop]):
        if message['role'] != 'assistant':
            continue
        found = available & set(re.findall(r'(?m)^(?:\d+[.)] )?\*\*([^*\r\n]+)\*\*', message['content']))
        if found:
            return frozenset(found)
    return frozenset(available & set(re.findall(r'(?m)^(?:\d+[.)] )?\*\*([^*\r\n]+)\*\*', _result(state)['response'])))


def reply(messages):
    """Return a checked dialogue response, or let the existing chat skills handle the turn."""
    state = previous = None
    pending = Parsed()
    origin = 0
    users = [(i, message['content']) for i, message in enumerate(messages) if message['role'] == 'user'][-40:]
    for index, (position, raw) in enumerate(users):
        last = index == len(users) - 1
        if not _safe(raw):
            state = previous = None
            pending = Parsed()
            continue
        contract = request_checks.output_contract.read(raw)
        if contract and contract['kind'] != 'brief':
            state = previous = None
            pending = Parsed()
            continue
        text = _clean(raw)
        move, residual = _cue(text)
        if move == 'switch':
            state = previous = None
            pending = Parsed()
            raw, text = residual, _clean(residual)
            move = ''
        if (move == 'acknowledge' and not residual) or _ACK.fullmatch(text):
            continue
        found = None if state is not None and _MORE.fullmatch(residual) else _start(raw)
        if found:
            state, start = found
            origin = position
            previous, pending = None, Parsed()
            changed, error = _apply(state, start.edits)
            if start.unresolved or error:
                pending = Parsed(start.edits if not error else (), start.unresolved or (error,))
            else:
                state = changed
            if last:
                if isinstance(state, Event):
                    return _result(state, notice=_notice(pending.unresolved) if pending.unresolved else '')
                if isinstance(state, Draft) and (pending.unresolved or _NAMED_MOVE.search(raw)
                                                or state.recipient[:1].isupper() or request_checks.read(raw) is None):
                    return _result(state, notice=_notice(pending.unresolved) if pending.unresolved else '')
                return None
            continue
        if state is None:
            continue
        if move == 'undo':
            if pending.unresolved:
                pending = Parsed()
            elif previous is not None:
                state, previous = previous, None
            if last:
                return _result(state, revision=True)
            continue
        if _NEW_QUESTION.match(residual):
            state = previous = None
            pending = Parsed()
            continue
        parsed = _parse_edits(state, residual)
        if (_MORE.fullmatch(residual) and parsed.edits
                and (isinstance(state, Event) or isinstance(state, request_checks.Request) and state.task != 'interview')):
            seen = _previous_items(messages, origin, position, state)
            parsed = replace(parsed, edits=parsed.edits + (Edit('shown', seen, 'add'),))
        if not (parsed.edits or move in ('correction', 'clarify') or _FOLLOW.search(text)):
            state = previous = None
            pending = Parsed()
            continue
        if pending.unresolved and move != 'clarify':
            if last:
                return _result(state, notice=_notice(pending.unresolved), revision=True)
            continue
        if len(pending.unresolved) > 1:
            if last:
                return _result(state, notice=_notice(pending.unresolved), revision=True)
            continue
        edits = pending.edits + parsed.edits
        changed, error = _apply(state, edits)
        if parsed.unresolved or error or not edits:
            pending = Parsed(edits if not error else (), parsed.unresolved or ((error or residual),))
            if last:
                return _result(state, notice=_notice(pending.unresolved), revision=True)
            continue
        previous, state, pending = state, changed, Parsed()
        if last:
            return _result(state, revision=True)
    return None
