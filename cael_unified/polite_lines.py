"""What to say when the hard part is saying it: "How do I politely ask / decline / turn down / leave / tell ...".

The question names a social move and what it is about. Five moves cover most of these asks:

  ask      "politely ask a friend to pay their share of a group dinner"      -> a direct, easy request
  decline  "politely decline joining an after-work happy hour"               -> thanks, a clear no, warmth
  refuse   "turn down a friend's request to borrow my car"                   -> a kind no to a request, a rule not a verdict
  leave    "politely exit a volunteer group or book club"                    -> notice, thanks, hand over
  tell     "tell a chatty seatmate that I need to put my headphones on"      -> a friendly line, then the action

Each move gives a few short points on how, then example wording built from the user's own words (third person turned
into "you"). The words come from the question, so a new object needs no new entry. No model.
"""
import re

from .writer_agent import to_you

SOFT = r"(?:politely|nicely|kindly|tactfully|gracefully|gently|respectfully|diplomatically|graciously|without (?:sounding|seeming|being|coming across|offending|upsetting|hurting|damaging|ruining|making (?:it|things) awkward)|in a (?:nice|polite|kind|tactful) way)"
LEAD = re.compile(r"(?i)^\s*(?:how (?:do|can|should|would) (?:i|you|we)|what(?:'s| is) (?:a|the) (?:good|best|polite|nice|kind|tactful|graceful) way to|"
                  r"what(?:'s| is) a way to|any tips on how to|how to|help me)\s+(.*)$")
MOVES = [
    ('refuse', r"(?:turn down|refuse|decline|say no to|reject)\s+(?:(?:a|an|my|our|the|his|her|their)\s+)?(.{0,60}?)(?:'s|’s)?\s*(?:request|offer|ask|plea)\s+(?:to|for|that)\s+(.+)"),
    ('decline', r"(?:decline|turn down|say no to|refuse|skip|get out of|back out of|bow out of|pass on|opt out of)\s+(.+)"),
    ('leave', r"(?:exit|leave|quit|step (?:back|down|away) from|withdraw from|resign from|drop out of|stop going to|cancel my membership (?:of|at|with))\s+(.+)"),
    ('tell', r"(?:tell|let)\s+(.+?)\s+(?:know\s+)?that\s+(.+)"),
    ('ask', r"(?:ask|remind|get|tell|nudge)\s+(.+?)\s+to\s+(.+)"),
    ('ask', r"(?:ask)\s+(.+?)\s+for\s+(.+)"),
]
JOIN = re.compile(r"(?i)^(?:joining|going to|going out for|attending|coming to|being part of|being in|helping with|taking part in|signing up for|hosting)\s+")


def _clean(s):
    s = re.sub(r"(?i)\s+" + SOFT + r".*$", '', s)                      # "... without sounding stingy"
    s = re.sub(r"(?i)\s+(?:when|because|since|as|if|but|so that)\s+.*$", '', s)
    return s.strip(' ,.?!')


def _reason(s):
    """'... when I just want to go home and rest' -> 'I need to go home and rest'."""
    m = re.search(r"(?i)\b(?:when|because|since|as)\s+(i(?:'m| am)?\b.+?)(?:\s+" + SOFT + r".*)?[?.!]*$", s)
    if not m:
        return ''
    r = m[1].strip(' ,.?!')
    r = re.sub(r"(?i)^i (?:just |really |only )?(?:want|wanna|would rather|'d rather|prefer) to\b", 'I need to', r)
    r = re.sub(r"(?i)^i (?:no longer|don't|do not) have (?:the )?time for (?:it|them|this)?", "I don't have the time to give it properly any more", r)
    r = re.sub(r"^i\b", 'I', r)
    return r


def _person(s):
    s = re.sub(r"(?i)^(?:a|an|my|our|the|this|that|some)\s+", '', s.strip())
    s = re.sub(r"(?i)\s+(?:on|at|in|from) (?:a|an|the|my|our) .*$", '', s)
    return s


def _group(s):
    s = _clean(re.sub(r"(?i)\s+(?:i|that i|which i)\s+(?:no longer|don't|do not|can't|cannot).*$", '', s))
    s = re.sub(r"(?i)\s+(?:that|which|who|where)(?:'s|\s).*$", '', s)
    s = re.sub(r"(?i)^(?:a|an|my|our|the|this|that)\s+", '', s)
    if re.search(r"(?i)\bor\b", s) or not s:
        return 'the group'
    return 'the ' + s


def _thing(s):
    s = re.sub(r"(?i)^.{0,40}?(?:'s|’s)?\s*(?:invitation|invite)\s+(?:to|for)\s+", '', s.strip())   # "a colleague's invitation to X"
    s = JOIN.sub('', _clean(s))
    s = re.sub(r"(?i)^(?:a|an|my|our|the|this|that)\s+", '', s)
    return s


def _act(s):
    """What the other person is asked to do, said to them: 'pay their share of a group dinner' -> 'pay your share of the dinner'."""
    a = to_you(_clean(s))
    a = re.sub(r"(?i)\b(?:a|an) (group|shared|joint)\b", r'the \1', a)
    return a


def read(text):
    t = text.strip()
    m = LEAD.match(t)
    if not m or not re.search(r"(?i)\b(?:" + SOFT + r"|(?:polite|nice|kind|tactful|graceful|gentle|diplomatic|respectful) way)", t):
        return None
    rest = m[1]
    rest = re.sub(r"(?i)^" + SOFT + r"\s+", '', rest)
    for move, pat in MOVES:
        g = re.match(r"(?i)" + pat + r"$", rest)
        if g:
            return move, g.groups(), _reason(t)
    return None


def _lend(a):
    a = re.sub(r"(?i)\bborrow (?:my|our)\b", 'lend you my', a)
    a = re.sub(r"(?i)\bborrow\b", 'lend you', a)
    a = re.sub(r"(?i)\b(?:me|us)\b", 'you', a) if not re.search(r"(?i)\blend you\b", a) else a
    return a


def answer(text):
    got = read(text)
    if not got:
        return None
    move, parts, why = got
    if move == 'ask':
        who, act = _person(parts[0]), parts[1]
        what = _act(act)
        if re.match(r"(?i)^(?:a|an|some|the|my|more|help|advice|feedback|a raise)\b", act) and ' for ' in text.lower() and not re.search(r"(?i)\bto\s", act[:3]):
            line = f"Could I ask for {what}?"
        else:
            line = f"Could you {what} when you get a chance?"
        points = ["Say it plainly and early; a short, friendly request is kinder than hints.",
                  "Make the next step easy (how, where or by when), so they can just do it.",
                  "Assume good intent; most people simply forgot or didn't realise."]
        sample = f"\"Hi! Quick one: {line[:1].lower() + line[1:]} No rush, just wanted to mention it. Thanks!\""
        return _form(points, [sample], "Something like:")
    if move == 'refuse':
        favour = _lend(to_you(_clean(parts[1])))
        points = ["Say no early and clearly; a vague \"maybe\" is harder on both of you.",
                  "Make it about a rule or your situation, not about them.",
                  "Offer something you are happy to do instead, if there is one."]
        sample = (f"\"I'm sorry, I'm not able to {favour}. It's a rule I keep for everyone, so please don't take it personally. "
                  f"If there's another way I can help, I'm glad to.\"")
        return _form(points, [sample], "Something like:")
    if move == 'decline':
        thing = re.sub(r"(?i)\s*(?:invitation|invite)s?$", '', _thing(parts[0]))
        if not thing:
            return None
        if re.search(r"(?i)\b" + MEMBERSHIP + r"$", thing):     # "bow out of the pub quiz team": leaving, not an invitation
            return answer_leave(parts[0], text)
        reason = f" {why[:1].upper() + why[1:]}." if why else ''
        points = ["Thank them for asking; the invitation was kind.",
                  "Give a clear no; you don't owe a long explanation.",
                  "End warmly, and suggest another time only if you mean it."]
        sample = f"\"Thanks so much for inviting me to the {thing}! I'm going to sit this one out.{reason} Have a great time, and I hope to join another time.\""
        return _form(points, [sample], "Something like:")
    if move == 'leave':
        return answer_leave(parts[0], text)
    if move == 'tell':
        said = to_you(_clean(parts[1]))
        said = re.sub(r"^i\b", 'I', said)
        doing = re.match(r"(?i)^I (?:need|want|have|would like|'d like) to\s+(.+)$", said)
        if doing:                                   # something the speaker will do: say it, then do it
            points = ["Wait for a natural pause, then say it in a friendly tone.",
                      "Be brief; one honest sentence is enough.",
                      "Follow it with the action, so the message is clear."]
            sample = f"\"Sorry to cut this short, it's been nice talking! I'm going to {doing[1]} now.\""
        else:                                       # something the other person should know or do
            points = ["Pick a calm moment, not the middle of a busy or tense one.",
                      "Say what you need plainly and briefly, without blame.",
                      "Check it works for them, so it's a plan you share."]
            sample = f"\"Hey, a quick heads-up: {said}. Would that work for you?\""
        return _form(points, [sample], "Something like:")
    return None


MEMBERSHIP = r"(?:team|club|group|committee|choir|band|league|chat|group chat|society|board|class|course|gym|rota|association|circle|crew|squad)"


def answer_leave(obj, text):
    group = _group(obj)
    online = re.search(r"(?i)\b(?:chat|whatsapp|forum|server|channel|thread)\b", group)
    timed = re.search(r"(?i)\b(?:time|busy|schedule)\b", text)
    why = "I no longer have the time to give it properly" if timed else "I've decided it's time for me to move on"
    points = ["Tell the organiser first, privately, before the wider group hears it." if not online else
              "A short, friendly goodbye is enough; you don't need to explain at length.",
              "Give some notice and offer to hand over anything you look after." if not online else
              "Mute it first if you want time to think it over before leaving.",
              "Keep it short and grateful; the reason can simply be time." if timed else
              "Keep it short and grateful; you don't owe anyone a detailed reason."]
    if online:
        sample = f"\"Hi all, I'm going to leave {group}, but it's been lovely being part of it. You can always reach me directly. Take care!\""
    else:
        sample = (f"\"I've really enjoyed being part of {group}, but {why}, so I'm going to step back after [date]. "
                  f"Thank you all for having me, and I'd love to hear how things go.\"")
    return _form(points, [sample], "Something like:")


def _form(points, samples, lead):
    return "\n".join([*(f"- {p}" for p in points), '', lead, '', *samples])
