"""Follow-ups on a story CAEL just told (0.4.6, non-neural): continue it, branch it ("what if she had lost it
instead?"), retell it from one character's point of view, or offer two endings.

The story is rebuilt from the conversation only: the user's request just before the "Story:" reply is parsed again by
the story model (cael.py), and the seed that reproduces the shown text exactly is found, so the world state (who holds
what, who is where) is the state the reader saw. A continuation is a second episode planned from that state; a branch
is the same characters, object and place with another goal; a point of view rewrites the shown text itself, so the
events stay identical.
"""
import re

CONTINUE = re.compile(r"(?i)^\s*(?:(?:please|ok(?:ay)?|now|and)\s*,?\s*)*(?:continue|go on|keep going|carry on|more|"
                      r"what happens next|what happened next|and then( what)?|then what|tell me more|next part|part two|"
                      r"what did (?:they|he|she|it) do next)\b(?: the story| it| with the story)?[.!?]*\s*$")
WHAT_IF = re.compile(r"(?i)^\s*(?:(?:and|but|ok(?:ay)?|now)\s*,?\s*)?(?:what if|what would happen if|suppose|imagine if)\b(.+)$")
VIEW = re.compile(r"(?i)\b(?:from|in) the (\w+)'?s? (?:point of view|perspective|eyes)|\b(?:tell|retell|write) it as (?:if you were )?the (\w+)|"
                  r"\bas (?:told by )?the (\w+)(?: tells it)?\b.{0,20}\b(?:point of view|perspective)")
ENDINGS = re.compile(r"(?i)\b(?:two|2|another|different|alternative|other) (?:possible )?endings?\b|\bend(?:ing)? (?:it )?differently\b")
FOLLOW_ON = {'find': 'share', 'lose': 'find', 'share': 'rest', 'help': 'rest', 'visit': 'learn', 'learn': 'share',
             'rest': 'visit', 'comfort': 'rest'}
INTENT_WORDS = {'find': r'\bf(?:i|ou)nd', 'lose': r'\blos[te]', 'share': r'\bshar', 'help': r'\bhelp', 'visit': r'\bvisit',
                'rest': r'\b(?:rest|slept|sleep|nap)', 'learn': r'\blearn', 'comfort': r'\bcomfort'}


def last_story(messages):
    """(request text, shown story text) for the most recent story in the conversation, or None."""
    for i in range(len(messages) - 2, 0, -1):
        m = messages[i]
        if m.get('role') == 'assistant' and str(m.get('content') or '').startswith('Story:\n'):
            for j in range(i - 1, -1, -1):
                if messages[j].get('role') == 'user':
                    return messages[j]['content'], m['content'][len('Story:\n'):].strip()
            return None
        if m.get('role') == 'assistant':
            return None              # only the story that was the last reply can be followed up
    return None


def model():
    from cael import CAEL
    import json
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    path = root / 'models' / 'cael-story-0.1' / 'model.json'
    config = root / 'research' / 'active_models.json'
    entry = json.loads(config.read_text()).get('story') if config.is_file() else None
    if entry:
        path = Path(entry['path'])
    return CAEL(path)


def rebuild(story, request, shown, seed):
    """(frame, seed) whose story is exactly the shown text, after which story.world is the end state; or None."""
    if not re.search(r'(?i)\b(?:story|tale|fable)\b', request):
        request = 'Tell a story about ' + request
    frame = story.parse_story(request)
    for s in [seed] + [k for k in range(0, 400) if k != seed]:
        if story.story_frame(frame, s)['response'] == shown:
            return frame, s
    return None


def first_person(text, who):
    """The text retold by `who` (an actor name): 'the fox' becomes I / me / my."""
    out = []
    for sent in re.split(r'(?<=[.!?])\s+', text):
        sent = re.sub(rf'(?i)\bthe {who}\'s\b', 'my', sent)
        sent = re.sub(rf'(?i)^the {who}\b', 'I', sent)
        sent = re.sub(rf'(?i)\bthe {who} and\b', 'I and', sent) if sent.startswith('I') else sent
        # a subject after a clause opener ("and the bird was worried") is I; anywhere else it is me
        sent = re.sub(rf'(?i)((?:,|\band|\bwhen|\bso|\bthen|\bbecause|\bwhile|\bbut)\s+)the {who}\b(?=\s+\w+)', r'\1I', sent)
        sent = re.sub(rf'(?i)\bthe {who}\b', 'me', sent)
        sent = re.sub(r'\bI (has|is|does)\b', lambda m: 'I ' + {'has': 'have', 'is': 'am', 'does': 'do'}[m.group(1)], sent)
        sent = re.sub(r'\bI and\b', 'and I', sent)
        sent = re.sub(r'^my\b', 'My', sent)
        sent = re.sub(r'\bhimself\b|\bherself\b|\bitself\b', 'myself', sent) if sent.startswith('I ') else sent
        out.append(sent)
    return ' '.join(out)


def _intent_in(text):
    low = text.lower()
    hits = [(re.search(p, low).start(), k) for k, p in INTENT_WORDS.items() if re.search(p, low)]
    return min(hits)[1] if hits else None


def reply(messages, seed=0):
    if not messages or messages[-1].get('role') != 'user':
        return None
    text = (messages[-1].get('content') or '').strip()
    kind = 'continue' if CONTINUE.match(text) else 'what-if' if WHAT_IF.match(text) else \
        'view' if VIEW.search(text) else 'endings' if ENDINGS.search(text) else None
    if kind is None:
        return None
    found = last_story(messages)
    if found is None:
        return None
    request, shown = found
    if kind == 'view':
        m = VIEW.search(text)
        who = next(g for g in m.groups() if g).lower()
        if not re.search(rf'(?i)\bthe {who}\b', shown):
            return dict(route='chat/story-view-unknown', sources=[],
                        response=f"There is no {who} in that story, so I can't tell it from the {who}'s point of view.")
        return dict(route='chat/story-view', sources=[], response='Story:\n' + first_person(shown, who),
                    details='The same story, its events unchanged, retold in the first person (story_followup.py).')
    try:
        story = model()
        got = rebuild(story, request, shown, seed)
    except Exception:
        got = None
    if got is None:
        return None               # a story this model did not tell (free_story): the other routes answer
    frame, s = got
    actors = story.model['actors']
    if kind == 'continue':
        nxt = dict(frame, intent=FOLLOW_ON.get(frame['intent'], 'rest'))
        try:
            more = story.story_frame(nxt, s + 1, reset=False)['response']
        except Exception:
            return None
        return dict(route='chat/story-continue', sources=[], response='Story (continued):\n' + more,
                    details=f"A second episode ({nxt['intent']}) planned from the world state the first one ended in.")
    if kind == 'what-if':
        intent = _intent_in(WHAT_IF.match(text).group(1))
        if intent is None or intent == frame['intent']:
            goals = ', '.join(sorted(INTENT_WORDS))
            return dict(route='chat/story-branch-clarify', sources=[],
                        response=f'I can retell it with another goal for the {actors[frame["a"]]}: {goals}. Which one?')
        try:
            alt = story.story_frame(dict(frame, intent=intent), s)['response']
        except Exception:
            return dict(route='chat/story-branch-clarify', sources=[],
                        response=f"My story planner has no version of this story where the {actors[frame['a']]} sets out to {intent}.")
        return dict(route='chat/story-branch', sources=[], response='Another way it could go:\n' + alt,
                    details=f"The same characters, object and place, with the goal '{intent}' instead of '{frame['intent']}'.")
    # two endings: the shown one, and the first other plan the model allows for the same request
    base = story.story_frame(frame, s)
    first = base['response'].split('. ')
    for k in range(s + 1, s + 200):
        other = story.story_frame(frame, k)
        if other['events'] != base['events']:
            a, b = base['response'], other['response']
            n = 0
            while n < min(len(a), len(b)) and a[n] == b[n]:
                n += 1
            cut = a.rfind('. ', 0, n) + 2 if a.rfind('. ', 0, n) >= 0 else 0
            return dict(route='chat/story-endings', sources=[],
                        response=f'Ending 1 (as told): {a[cut:]}\n\nEnding 2: {b[cut:]}',
                        details='Two plans the story model allows for the same request, from the point where they differ.')
    twist = dict(frame, intent=FOLLOW_ON.get(frame['intent'], 'rest'))
    alt = story.story_frame(twist, s + 1, reset=False)['response'] if first else ''
    return dict(route='chat/story-endings', sources=[],
                response=f'Ending 1 (as told): {first[-1]}\n\nEnding 2: the story goes on. {alt}',
                details='The planner allows only one ending for this request, so the second ending continues it.')
