"""Interpret everyday conversation in terms of the speaker and the requested move."""
import re

from . import chat_compose, chat_tasks


_CHECK_IN = re.compile(
    r"(?:how (?:are things|is everything)(?: (?:with|for) you)?|"
    r"how (?:are you(?: doing)?|have you been|are you getting on)|"
    r"how(?:'s| is| was| has) your (?:day|week|morning|evening|weekend)(?: been)?"
    r"(?: (?:going|treating you|been going))?)(?: (?:so far|today|lately|this (?:afternoon|morning|evening)))?",
    re.I)
_PREFERENCE = re.compile(
    r"(?:do you (?:prefer|like|enjoy|usually pick|generally choose)|would you rather|are you more of) (?P<items>.+)",
    re.I)
_DIGRESSION = re.compile(r" (?:for example|and why|more)$", re.I)
_PREF_CONTEXT = re.compile(r" (?:when|if) (?:you|you're|you’re|it|you're trying to) .+$", re.I)
_EXPERIENCE = re.compile(
    r"(?:have you ever|did you ever|what(?:'s| is) .{2,85}? (?:you've ever|you have ever|you ever|"
    r"you (?:remember|used to|owned|bought|visited|learned|watched|heard|seen|read|had))|"
    r"what(?:'s| is) (?:your|the) .{2,67}?(?: as (?:a kid|a child)|from (?:your (?:childhood|youth|past|school days)|childhood)))\b", re.I)
_SELF = re.compile(r"\b(?:being|as) (?:an? )?(?:chat assistant|assistant|chatbot|ai)\b", re.I)
_FAVOURITE = re.compile(
    r"(?:what(?:'s| is) (?:your|a|one|the) (?:(?:favorite|favourite|go-to|good|simple|interesting|useful) )?|"
    r"do you have (?:an?|one) (?:favorite|favourite) |what kind of |what would you (?:pick|recommend) for )(?P<body>.+)", re.I)
_ACTIVITY = re.compile(r"how (?:do|can|could|should|would) (?:you|i|we|someone) (?:usually )?(?P<task>.+)", re.I)
_GENRE = r"\b(?:book|novel|film|movie|tv show|television series|tv series)\b"
_REQUESTS_PICK = re.compile(
    r"\b(?:your|favorite|favourite|go-to|good|simple|interesting|useful|suggest|recommend|would you|"
    r"you could|you'd|should (?:know|try|read|watch))\b|^what kind of ", re.I)
_NO_GUESS = re.compile(
    r"\b(?:medical|diagnos\w*|prescri\w*|medication|taxes|invest\w*|illegal|legal(?:ly)?|"
    r"whether|unless|except|instead of|exactly|at most|at least|without|only|and also)\b", re.I)

# Properties of ordinary options. A reason is licensed by a matching option, never by its position.
_AFFORDANCES = (
    (r"\b(?:paper (?:planner|calendar|notebook|log)|printed|physical books?|handwritten|handout|"
     r"newsletter|written notes?|e-books?|text(?:ing| messages?)|email)\b",
     "it’s easy to skim the details and come back to the part you need", 4),
    (r"\b(?:shared calendar|shared doc(?:ument)?|checklist)\b",
     "one place to check makes changes easier to keep track of", 5),
    (r"\b(?:phone calls?|voice calls?|live call|face-to-face|in person|in-person)\b",
     "you can hear the other person’s tone and clear things up in a single conversation", 3),
    (r"\b(?:audiobooks?|podcasts?|voice notes?|recordings?)\b",
     "you can listen without needing to keep your eyes on a page", 3),
    (r"\b(?:videos?|live demo(?:nstration)?|illustrated)\b",
     "seeing an example helps when a written description leaves out a step", 3),
    (r"\b(?:quiet|calm|small groups?|small hangouts?|low-key|uncrowded)\b",
     "it leaves more room to notice things and hear what people are saying", 5),
    (r"\b(?:hike|hiking|trail|mountain|countryside|camping|outdoors?|forest)\b",
     "it gives you time away from screens and lets you set your own pace", 4),
    (r"\b(?:busy city|crowded|big part(?:y|ies)|craft fair|festival)\b",
     "there are more chances to stumble across something interesting", 2),
    (r"\b(?:beach|picnic|park)\b", "you can leave most of the schedule open", 3),
    (r"\b(?:jazz|improvisation)\b", "hearing players respond to each other can make a familiar piece feel new", 4),
    (r"\b(?:classical music|symphon\w*|chamber music)\b",
     "there’s pleasure in hearing a small musical idea return in a different form", 3),
    (r"\b(?:early|morning|daylight)\b", "starting early leaves more room to change the rest of the day", 3),
    (r"\b(?:nights?|evening|after dark)\b", "it can give you a quieter stretch with fewer interruptions", 2),
    (r"\b(?:train|rail)\b", "you can look around or read while someone else handles the driving", 4),
    (r"\b(?:walk(?:ing)?|strolling)\b", "you can stop and look at something whenever it catches your attention", 5),
    (r"\b(?:driv(?:ing|e)|car)\b", "you can choose when to leave and where to stop", 2),
    (r"\b(?:homemade|cooking at home|cook at home|cook with recipes|cooking with recipes)\b",
     "you have control over what goes in and can make the bits you like again", 4),
    (r"\b(?:takeout|takeaway|delivery)\b", "there’s little prep and almost no cleanup", 2),
    (r"\b(?:sweet|dessert)\b", "it can make a small occasion feel more like a treat", 2),
    (r"\b(?:savo[u]?ry|salty)\b", "you can get a lot of flavor from a simple combination", 3),
)

_SUGGESTIONS = (
    (r"\b(?:music|playlist|song)\b", "instrumental jazz at an easy pace",
     "there’s enough movement to keep the room from feeling flat, and no lyrics to compete for attention"),
    (r"\b(?:comfort food|meal|dish|simple recipe|savory food)\b", "tomato and chickpea stew",
     "it’s warm, filling, and easy to adjust; simmer canned chickpeas with tomatoes, olive oil, and garlic, "
     "then taste for salt and finish with lemon if you have it"),
    (r"\b(?:dessert|ice cream)\b", "dark chocolate ice cream",
     "the bitterness gives the sweetness a little balance"),
    (r"\b(?:tea|coffee|warm drink)\b", "black tea with a splash of milk",
     "it softens the bite without adding much sweetness"),
    (r"\b(?:skill|hobby|pastime)\b", "sketching ordinary objects",
     "a pencil and any scrap of paper are enough, and you can see progress in short sessions"),
    (r"\b(?:unwind|relax|recharge)\b", "a slow walk with no phone in hand",
     "you can change surroundings without adding another job to the day"),
    (r"\b(?:game|board game)\b", "a cooperative word game",
     "everyone can contribute and newcomers don’t have to learn a complicated scoring system"),
)


def _answer(body, kind):
    return dict(response=body, route=f'chat/social-{kind}',
                details='Interpreted the conversational request using the stated subject and role.')


def _choose(text):
    request = _PREFERENCE.fullmatch(text)
    if not request or _NO_GUESS.search(text):
        return None
    items = _PREF_CONTEXT.sub('', _DIGRESSION.sub('', request['items']))
    choices = [item.strip(' ,') for item in re.split(r",\s*(?:or\s+)?|\s+or\s+", items, flags=re.I)
               if item.strip(' ,')]
    if not 2 <= len(choices) <= 3 or not all(chat_compose._plain(item) for item in choices):
        return None
    ranked = []
    for index, label in enumerate(choices):
        for pattern, reason, rank in _AFFORDANCES:
            if re.search(pattern, label, re.I):
                ranked.append((rank, -index, label, reason))
    if not ranked:
        return _answer(f'What difference between {", ".join(choices[:-1])} and {choices[-1]} matters most to you?',
                       'choice-clarify')
    _, _, selected, reason = max(ranked)
    lead = 'I’d ' if re.match(r"^(?:use|keep|take|pick|go|read|watch|listen|stay|try|walk|drive|cook) ",
                             selected, re.I) else 'I’d go with '
    return _answer(f'{lead}{selected} because {reason}. Which do you lean toward?', 'preference')


def _recommend(text, messages):
    request = _FAVOURITE.fullmatch(text)
    if not request or not _REQUESTS_PICK.search(text) or _NO_GUESS.search(text):
        return None
    body = request['body']
    media = re.search(_GENRE, body, re.I)
    if media:
        # Keep a specific lesson or subject constraint with the existing recommendation route.
        if re.search(r"\b(?:to learn|about|written by|from the year|under \d+)\b", body, re.I):
            return None
        result = chat_tasks.recommend(f"Recommend a {media[0]} for me", messages)
        if result:
            if re.match(r"(?:what kind of|do you have (?:a |an )?favou?rite kind of)\b", text, re.I):
                if media[0].casefold() in ('book', 'novel'):
                    return _answer("I’d choose a small-cast mystery. You can get to know the whole setting "
                                   "quickly and spend the rest of the book looking for clues.", 'recommendation')
            first = next((line[3:] for line in result['response'].splitlines() if line.startswith('1. ')), '')
            if first:
                lead = ('One pick would be ' if not _EXPERIENCE.match(text) else
                        'I don’t have a personal viewing or reading history. My recommendation would be ')
                return _answer(lead + first, 'recommendation')
    if re.search(r"\b(?:near me|near you|in your neighborhood|local spot|this week|latest|currently|today)\b", body, re.I):
        return None
    for pattern, idea, reason in _SUGGESTIONS:
        if re.search(pattern, body, re.I):
            return _answer(f'My suggestion would be {idea}. {chat_compose._cap(reason)}.', 'recommendation')
    return None


def _experience(text):
    if not _EXPERIENCE.match(text):
        return None
    # "What's the easiest way to spot a phishing text from your bank?": asks for a method, with a generic "you"
    if re.search(r"(?i)^what(?:'s| is| are) (?:a |an |the |some )?(?:\w+ ){0,2}(?:ways?|methods?|tricks?|tips?|steps?|approach|strategy|routine|habit)s? (?:to|for|of)\b", text):
        return None
    if re.search(r"\b(?:childhood|as a (?:kid|child)|growing up|in school|when you were younger)\b", text, re.I):
        if re.search(r"\b(?:carry|own|collect|keep)\b", text, re.I):
            return _answer("I didn’t have a childhood, but here’s a detail I’d use in a story: a pocket notebook "
                           "for keeping a list of the small things you don’t want to forget.", 'experience')
        return _answer("I don’t have a childhood story of my own. Is there something from growing up you still "
                       "find yourself coming back to?", 'experience')
    if re.search(r"\b(?:climb\w*|hik\w*|journey|trip|fly|flown|travel\w*|visited|vacation|road trip)\b", text, re.I):
        lead = 'I don’t take trips myself.'
        if re.search(r"\b(?:climb\w*|hik\w*)\b", text, re.I):
            return _answer(lead + ' A walk that starts in the dark and ends with the view coming into focus is a '
                           'great premise. Is it the scenery or the challenge that appeals to you?', 'experience')
        return _answer(lead + ' What’s the part of a trip that sticks with you most: the place or the people?', 'experience')
    if re.search(r"\b(?:bought|bargain|shopping|purchased|gift|shopping)\b", text, re.I):
        return _answer("I don’t buy or own things. For a useful purchase, I’d start with something that solves a "
                       "small problem you run into several times a week.", 'experience')
    return _answer("I don’t have personal experiences to draw from. What part of that interests you most?", 'experience')


def _method(text):
    request = _ACTIVITY.fullmatch(text)
    if not request:
        return None
    task = request['task']
    buying = re.fullmatch(r"(?:decide|tell|check) (?:if|whether) (.+?) is worth buying", task, re.I)
    if buying and chat_compose._plain(buying[1]):
        target = buying[1]
        if re.search(r"\b(?:desk|table|chair|sofa|couch|bookcase|wardrobe|bed|dresser|cabinet)\b", target, re.I):
            return _answer(f"For {target}, check whether it fits the space and can get through the doorway. "
                           "Inspect any moving parts and joints. Add delivery and likely repairs to the asking "
                           "price before comparing it with an alternative you can actually buy.", 'method')
        return _answer(f"For {target}, name the job you’d use it for and how often you’d use it. "
                       "Compare the full cost with one alternative, including anything you’d have to pay "
                       "to keep it working. If you can try it before committing, start there.", 'method')
    if _NO_GUESS.search(task):
        return None
    if re.search(r"^(?:keep track of|keep track when|stay organi[sz]ed|organize|organise|manage)\b", task, re.I):
        if re.search(r"\b(?:things|tasks|deadlines|plans?|work|appointments?|dates?|list|due|week|projects?|chores)\b", task, re.I):
            return _answer("I’d use one list. Put the due date and the next action beside each item, then mark "
                           "the ones that would block someone else if they slipped. Pick the earliest of those "
                           "as your first task.", 'method')
    if re.search(r"^introduce (?:two |a pair of )?(?:people|colleagues|friends|neighbors|neighbours)\b", task, re.I):
        return _answer("Say both names, then give each person one reason to talk to the other. For example, "
                       "“Rina, this is Eli. You both help out at neighborhood projects.” Pause there so they "
                       "can take over the conversation.", 'method')
    return None


def reply(text, messages):
    if not chat_compose._safe(text):
        return None
    text = chat_compose._clean(text).replace('’', "'")
    if _CHECK_IN.fullmatch(text):
        return _answer("I’m here and happy to chat. How’s it going on your side?", 'check-in')
    if _SELF.search(text):
        if re.search(r"\b(?:hardest|difficult|challenge)\b", text, re.I):
            return _answer("One of the hardest parts is recognizing when the words fit several meanings. "
                           "That’s when a brief clarification can help more than a confident guess.", 'self')
        if re.search(r"\b(?:goal|work toward|improve)\b", text, re.I):
            return _answer("A useful goal for me is to pick up what you mean sooner and carry your constraints "
                           "into the next turn, even when you say it in a different way.", 'self')
    answer = _choose(text) or _recommend(text, messages) or _experience(text) or _method(text)
    return answer
