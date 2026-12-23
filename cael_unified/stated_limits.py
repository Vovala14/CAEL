"""What the person said about the reply itself ("just listen", "no advice", "don't ask me questions") holds for every
reply in the conversation, whatever route produced it.

Routes answer in layers, and a later layer (a card, the general frame, a search) can put back what an earlier one left
out: in the VM test of 8 December 2026, "Please just listen, don't ask me questions" got a list of ideas. This is the
last check on the finished reply:

  - listen / no advice: a reply that gives advice (a list, "try ...", "you could ...") is replaced by an
    acknowledgement of what the person said, in their own words turned round, with no plan;
  - no questions: the reply's own question sentences are dropped.

A later "what should I do?" or "any advice?" lifts the listening request (emotional_chat.preferences), so the person
can always ask for advice again. No learning and no stored answers: fixed patterns on the finished text.
"""
import re

from . import emotional_chat

ADVICE = re.compile(r"(?im)^\s*(?:[-*•]|\d+[.)])\s+\S|"
                    r"\b(?:here(?:'s| is) what (?:tends to )?help|a (?:good|careful|simple|safe) way to|what (?:usually|tends to) help|"
                    r"you (?:could|should|might want to|may want to|can try)|try (?:to |not to )?\w+ing\b|i(?:'d| would) (?:suggest|recommend)|"
                    r"it (?:can|may|might) help to|one thing (?:that )?(?:helps|to try)|consider \w+ing|make sure (?:you|to)|"
                    r"general fixes|steps? (?:to|that)|the first (?:step|thing to (?:do|check)))\b")
SWAP = [(r"\bI'm\b", "you're"), (r"\bI am\b", 'you are'), (r"\bI've\b", "you've"), (r"\bI'd\b", "you'd"), (r"\bI'll\b", "you'll"),
        (r"\bI was\b", 'you were'), (r"\bmyself\b", 'yourself'), (r"\bmine\b", 'yours'), (r"\bmy\b", 'your'), (r"\bme\b", 'you'),
        (r"\bI\b", 'you'), (r"\bwe're\b", "you're"), (r"\bour\b", 'your'), (r"\bus\b", 'you'), (r"\bwe\b", 'you')]
HARD = re.compile(r"(?i)\b(?:terrible|awful|horrible|worst|rough|hard|broke(?:n| down)?|yelled|shouted|lost|died|dumped|fired|"
                  r"crying|cried|exhausted|stressed|hurt|alone|lonely|sad|angry|upset|anxious|scared|failed|sick|ill)\b")


def _turned(text):
    out = text
    for pat, rep in SWAP:
        flags = 0 if pat.startswith(r"\bI") else re.I      # "I" only as the pronoun; "My", "We" at the start too
        out = re.sub(pat, lambda m, r=rep: r.capitalize() if m.group()[0].isupper() and m.start() == 0 else r, out, flags=flags)
    return out


LISTEN_LEAD = re.compile(r"(?i)^\s*(?:please\s+)?(?:just listen|hear me out|no advice|i just want to vent)\s*[:,;-]\s*")
EVENT_BREAK = re.compile(r"(?i)(?<=[.!?])\s+|\n+|(?:[,;—]\s*|\s+and\s+)(?=(?:please\s+)?"
                         r"(?:just listen|hear me out|no advice|don.t give me advice|i just want you to listen)\b)")


def _events(messages):
    """Find the latest shared event, including when the instruction is a turn of its own."""
    for message in reversed(messages):
        if message.get('role') != 'user':
            continue
        text = LISTEN_LEAD.sub('', message['content'])
        said = []
        for clause in EVENT_BREAK.split(text):
            clause = clause.strip()
            if not clause or clause.endswith('?'):
                continue
            limits = emotional_chat.constraints(clause)
            if not any(limits[name] for name in ('listen', 'no_questions', 'wants_advice')):
                said.append(clause)
        if said:
            return said
    return []


def listening(messages):
    """An acknowledgement built only from what was said."""
    said = _events(messages)
    if not said:
        return "I'm here and I'm listening. Take your time; there's no need to turn it into a plan."
    told = _turned(' '.join(said)).rstrip('.!')
    told = told[0].lower() + told[1:] if told[:1].isupper() and not told.startswith('I ') else told
    opener = 'That sounds like a lot to carry' if HARD.search(' '.join(said)) else 'Thank you for telling me'
    return f"{opener}: {told}. I'm here and I'm listening, with no advice unless you ask for it."


ITEM = re.compile(r"(?m)^\s*(?:[-*•]|\d+[.)])\s+\S.*$")
KEEPS_OUT = re.compile(r"(?i)\b(?:without|no|not|instead of|free of|free from|minus|skip|leave out|swap\w* out)\b")
NEGATED = re.compile(r"(?i)^(?:not|never|don't|doesn't|didn't|can't|cannot|won't|wouldn't|isn't|aren't|hardly)$")


def _senses(word, pos=None, n=2):
    try:
        from . import dictionary
        return [(s[1], s[5]) for s in dictionary.senses(word.lower(), pos)[0][:n]]
    except Exception:
        return []


def _bare(word):
    """'hates' -> hates, hate; 'loathes' -> loathes, loathe: the verb itself, not another word it may end like ('hat')."""
    w = word.lower()
    return [w] + ([w[:-1]] if w.endswith('s') else []) + ([w[:-2]] if w.endswith('es') else [])


def part(word):
    try:
        from . import valence
        return valence.part(word)
    except Exception:
        return None


def _forms(word):
    w = word.lower()
    out = {w, w + 's', w + 'es'}
    if w.endswith('ies'):
        out.add(w[:-3] + 'y')
    elif w.endswith('es'):
        out.add(w[:-2])
    if w.endswith('s') and len(w) > 3:
        out.add(w[:-1])
    return out


def ruled_out(messages):
    """What the person said they don't want, read from meanings and sentence shape, never from a food list: the thing
    after a verb meaning dislike or aversion ("hates mushrooms", "loathes olives"), after a negated verb of eating,
    liking or putting up with ("doesn't eat pork", "can't stand coriander"), after "allergic to", or after "no" /
    "without" / "except" ("no car"). A person described as eating no meat or fish ("a vegetarian friend") rules out
    things whose meaning is meat, fish or poultry. Returns (words, kinds)."""
    words, kinds = set(), set()
    users = [m.get('content', '') for m in messages if isinstance(m, dict) and m.get('role') == 'user']
    for text in users:
        toks = re.findall(r"[A-Za-z][A-Za-z'-]*", text or '')
        low = [t.lower() for t in toks]
        for i, w in enumerate(low):
            start = None
            negated = i and NEGATED.match(low[i - 1]) or i > 1 and low[i - 1] in ('really', 'just') and NEGATED.match(low[i - 2])
            verb = [g for v in _bare(w) for g, _ in _senses(v, 'verb', 6)]
            first = [g for v in _bare(w) for g, _ in _senses(v, 'verb', 2)]
            if any(re.search(r"(?i)\b(?:dislike|antipathy|aversion|repugnant)\b", g) for g in first):
                start = i + 1                          # hates, loathes, detests, dislikes
            elif negated and any(re.search(r"(?i)\b(?:take in solid food|eat|consume|be fond|find enjoyable|enjoy|like|"
                                           r"put up with|tolerate|drink)\b", g) for g in verb):
                start = i + 1                          # doesn't eat, can't stand, won't drink, don't like
            elif any(re.search(r"(?i)\ballergy\b", g) for g, _ in _senses(w, 'adjective')) and low[i + 1:i + 2] == ['to']:
                start = i + 2                          # allergic to nuts
            elif w in ('without', 'except') or w == 'no' and i + 1 < len(low) and low[i + 1] not in ('one', 'idea', 'way', 'problem'):
                start = i + 1
            if start is None:
                continue
            j = start
            while j < len(low) and low[j] in ('the', 'a', 'an', 'any', 'my', 'his', 'her', 'their', 'raw', 'fresh', 'and', 'or'):
                j += 1
            while j < len(low):
                if low[j] in ('and', 'or', 'nor') or part(low[j]) == 'adjective' and j + 1 < len(low) \
                        and part(low[j + 1]) == 'noun':
                    j += 1                             # "loud places": the describing word before the thing
                    continue
                if _senses(low[j], 'noun', 1) and (part(low[j]) == 'noun' or low[j].endswith('s')):
                    words.add(low[j])
                    j += 1
                    continue
                break
        for w in low:                                  # "a vegetarian friend": someone who eats no meat or fish
            for gloss, _ in _senses(w, 'noun', 1):
                m = re.search(r"(?i)\beats no ([a-z ,()]+?)(?:;|$)", gloss)
                if m:
                    kinds |= {k for k in re.findall(r"[a-z]+", m[1].split('(')[0])
                              if len(k) > 3 and k not in ('often', 'products', 'other')}
    return words, kinds


def _is_kind(word, kinds):
    """True when a word's meaning, a few steps up, is one of the kinds ('chicken' -> poultry -> meat), or a meaning
    on the way says it is that kind ('cut of pork': "cut of meat from a hog"). Words in passing ("an edible kernel or
    meat") don't count."""
    seen, layer = set(), [word.lower()]
    for _ in range(4):
        nxt = []
        for w in layer:
            for n, (gloss, hyper) in enumerate(_senses(w, 'noun', 2)):
                text = ' '.join(hyper)
                if any(re.search(rf"(?i)\b{k}\b", text) or not n and re.search(rf"(?i)^(?:\w+ )?(?:of )?{k}\b|\b{k} (?:from|cut)\b", gloss)
                       for k in kinds):
                    return True
                nxt += [h for h in hyper if h not in seen]
                seen.update(hyper)
        layer = nxt
    return False


def drop_ruled_out(messages, text):
    """List items that name something the person ruled out are taken out ("hates mushrooms" -> no mushroom lasagne);
    an item that itself keeps it out ("without mushrooms") stays. Unchanged unless at least one item is left."""
    words, kinds = ruled_out(messages)
    if not (words or kinds) or not ITEM.search(text):
        return text
    forms = set().union(*(_forms(w) for w in words)) if words else set()
    asked = ' '.join(m.get('content', '') for m in messages if isinstance(m, dict) and m.get('role') == 'user').lower()

    def bad(line):
        if KEEPS_OUT.search(line):
            return False
        toks = [t.lower() for t in re.findall(r"[A-Za-z][A-Za-z'-]*", line)]
        if forms & set(toks):
            return True
        return bool(kinds) and any(_is_kind(t, kinds) for t in toks if len(t) > 2 and t not in asked)
    items = ITEM.findall(text)
    kept = [x for x in items if not bad(x)]
    if len(kept) == len(items) or not kept:
        return text
    lines, n = [], 0
    for line in text.split('\n'):
        if ITEM.fullmatch(line) and bad(line):
            continue
        if re.match(r"\s*\d+[.)]\s", line) and ITEM.fullmatch(line):
            n += 1
            line = re.sub(r"^(\s*)\d+([.)])", rf"\g<1>{n}\2", line)
        lines.append(line)
    return '\n'.join(lines)


def apply(messages, answer):
    """The finished reply, held to the stated limits; unchanged when none were stated."""
    if not isinstance(answer, dict) or not isinstance(answer.get('response'), str):
        return answer
    if not isinstance(messages, list) or not all(isinstance(m, dict) for m in messages):
        return answer
    route = str(answer.get('route', ''))
    if not route.startswith('chat/') or '```' in answer['response']:
        return answer
    try:
        listen, questions = emotional_chat.preferences(messages)
    except Exception:                                   # a check must never break the chat
        return answer
    text = answer['response']
    changed = []
    try:
        held = drop_ruled_out(messages, text)
    except Exception:                                   # a check must never break the chat
        held = text
    if held != text:
        text = held
        changed.append('ruled-out')
    if listen and ADVICE.search(text):
        text = listening(messages)
        changed.append('listen')
    if not questions and '?' in text:
        text = emotional_chat.drop_questions(text)
        changed.append('no-questions')
    if not changed:
        return answer
    return dict(answer, response=text, route=route if 'listen' not in changed else 'chat/listening-held',
                replaced_route=route if 'listen' in changed else answer.get('replaced_route'),
                constraint='+'.join(changed))
