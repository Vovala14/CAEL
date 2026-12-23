"""Finish the task: one deliverable (a message, a plan, an explanation) and the user's later edits to it.

The goal is the last user turn that asks for something to be made. Every later user turn is read as typed edits to
that goal, never as a new topic:
  replace   "Change it to Thursday afternoon", "Make it 2 days", "Actually it was Mr. Grant, not Ms. Lopez",
            "We now have to leave at 7:45"  -> the one value of the same kind (day, clock time, count of a unit, name)
            in the goal is swapped; nothing else changes
  remove    "Take my phone number out", "drop the day trip" -> the part of the goal that names it is cut
  add       "Also mention it's in room 204 now", "suggest next week instead" -> one more detail
  tone      "more apologetic", "more formal"; length "shorter, under 40 words", "in two sentences";
  signer    "Sign it from Priya, Customer Care"; level "simpler, for a 7-year-old";
  example   "Give an example with $1,000 at 5%", "Show me 25 degrees", "with an example about Chicago";
  situation "I'm vegetarian", "It's going to rain the whole time" -> a condition the result must respect.
The edited goal is answered again as a whole, the edits are enforced on what comes back (a removed detail is gone,
a changed value is the new one, a length is kept), and the result is checked for delivery: an acknowledgement or a
clarifying question alone is never a finished task. When one detail the task needs is missing (an invitation with no
time, a menu with no number of guests, a choice with no facts), the task is finished as far as it can be and exactly
one question asks for that detail. Non-neural: sentence shape, typed values and the dictionary (meat_words.json).
"""
import contextvars
import json
import os
import re
from functools import lru_cache
from pathlib import Path

from . import writer_agent as W

_ACTIVE = contextvars.ContextVar('deliverable_active', default=False)

NUM_WORDS = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10,
             'eleven': 11, 'twelve': 12, 'thirteen': 13, 'fourteen': 14, 'fifteen': 15, 'sixteen': 16, 'seventeen': 17,
             'eighteen': 18, 'nineteen': 19, 'twenty': 20, 'thirty': 30, 'forty': 40, 'fifty': 50, 'sixty': 60, 'seventy': 70,
             'eighty': 80, 'ninety': 90}
NUM = r"(?:\d+|" + '|'.join(sorted(NUM_WORDS, key=len, reverse=True)) + ")"
DAY = r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
PART = r"(?:morning|afternoon|evening|night)"
FORM = (r"(?:message|text|note|e-?mail|letter|complaint|invitation|invite|post|card|reply|memo|announcement|toast|speech|update|apology(?!\s+(?:message|text|note|e-?mail|letter|card))|"
        r"tweet|caption|bio|profile|cover letter|reminder|notice|flyer|poster|newsletter|advert|blurb|"
        r"thank[- ]you(?: note| card| email| message)?)")
PLAN_NOUN = r"(?:plan|routine|workout|schedule|itinerary|timetable|list|checklist|menu|agenda|programme|program|chart|rota|roster|regime|regimen)"
MAKE = (r"(?:write|draft|compose|put together|create|make|give|prepare|plan|come up with|help me (?:write|draft|plan|make|put together)|"
        r"can you (?:write|draft|make|give|plan|create)|could you (?:write|draft|make|give|plan|create)|i need|we need|i want|i'd like|send)")
UNITS = (r"(?:days?|weeks?|months?|hours?|minutes?|mins?|nights?|people|persons?|guests?|sentences?|words?|lines?|"
         r"paragraphs?|items?|steps?|tips?|degrees?|years?|sessions?|meals?|times?)")
FAILED = re.compile(r"(?i)couldn't produce a reliable|don't have a reliable explanation|couldn't work this out|can't write that one well|i'm not sure of the exact|"
                    r"is there something about it you'd like|were you just telling me|how are you feeling about it|tell me more about it|"
                    r"what would help most right now|what's your reason for|tell me a bit more and i can be more specific|that detail matters|^\W*(?:got it|noted|thanks, that helps)\b|"
                    r"don't have reliable (?:knowledge|facts)|i don't have enough context to explain|i'd rather not guess")


def _int(word):
    word = {'a couple of': '2', 'one or two': '2', 'two or three': '3', 'a few': '3'}.get(word.casefold(), word)
    word = (word or '').casefold()
    return int(word) if word.isdigit() else NUM_WORDS.get(word)


def _sentence(text):
    text = re.sub(r"\s+", ' ', text).strip(' ,;:')
    text = re.sub(r"\bi\b", 'I', text)
    text = re.sub(r"\bi'(m|ve|ll|d)\b", lambda m: "I'" + m[1], text)
    if not text:
        return ''
    text = text[:1].upper() + text[1:]
    return text if text[-1] in '.!?' else text + '.'


# ---------------------------------------------------------------------------------------------------- the goal

_WRAP = re.compile(r"(?i)^\s*(?:(?:hey|hi|hello|ok(?:ay)?|so|um+|right)\b[,!.]?\s*)*(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?|please\s+|"
                   r"(?:i\s+)?need\s+(?:you\s+)?to\s+|i\s+want\s+you\s+to\s+|i'?d\s+like\s+you\s+to\s+|pls\s+)*"
                   r"(?:help\s+me\s+(?:to\s+)?(?=(?:write|draft|plan|make|put|complain|ask|text|e-?mail|message|reply|respond|tell|pick|choose|decide|save|pay)\b))?")
_PARTY = r"(?:(?:my|our|the|a|an|this|that)\s+)?(?:[\w'’-]+\s+){0,2}?[\w'’-]+"


def _answer_verb(verb):
    """'no' for a verb that means turning something down ("decline", "turn down", "pass up"), 'yes' for accepting it,
    read from the dictionary's opposites rather than a word list."""
    from . import dictionary
    try:
        found = dictionary.senses(verb.casefold(), 'verb')[0]
    except Exception:
        return None
    for sense in found[:3]:
        for pair in sense[4]:
            if pair and pair[-1] == 'accept':
                return 'no'
            if pair and pair[0] == 'accept' and pair[-1] in ('refuse', 'reject'):
                return 'yes'
    return None


def _request_core(text):
    """The request without the polite wrapper, and in the task's own shape: "can you help me write to my landlord? the
    ceiling is leaking" -> "write a message to my landlord saying the ceiling is leaking"; "complain to an airline,
    they lost my bag" -> "write a complaint to an airline saying they lost my bag"; "ask a shop for a refund, the kettle
    broke" -> "write a message to a shop asking for a refund. The kettle broke"."""
    t = _WRAP.sub('', text.strip()).strip()
    m = re.match(rf"(?i)(?:write|send\s+something|reply|respond)\s+(?:back\s+)?to\s+({_PARTY}?)(?:\s*[?:,.;!-]+\s*|\s+(?:(?P<about>about|regarding)|saying|that|to\s+say|(?P<ask>asking))\s+)(.+)$", t, re.S)
    if m and not re.match(rf"(?i)(?:an?|the)\s+{FORM}\b", m[1]):
        # "asking him to fix the tap" stays a request: the reader is asked to do it; "about the mould" names the subject
        return f"write a message to {m[1]} {'asking' if m['ask'] else 'about' if m['about'] else 'saying'} {m[4]}"
    m = re.match(rf"(?i)(?:complain|write\s+a\s+complaint)\s+(?:to|at)\s+({_PARTY}?)(?:\s*[,:;.!-]+\s*|\s+(?:about|that|because)\s+)(.+)$", t, re.S)
    if m:
        return f"write a complaint to {m[1]} saying {m[2]}"
    m = re.match(rf"(?i)ask\s+({_PARTY}?)\s+(for\s+[^,.;:!?]+?|to\s+[^,.;:!?]+?|if\s+[^,.;:!?]+?)(?:\s*[,:;.!-]+\s*(.+))?$", t, re.S)
    if m and not re.match(r"(?i)(?:you|yourself|me|myself|around)\b", m[1]):
        return f"write a message to {m[1]} asking {m[2]}" + (f". {m[3]}" if m[3] else '')
    bare = re.sub(r"(?i)^(?:help\s+(?:me|us)\s+(?:to\s+)?)?(?:\w+ly\s+)?", '', t)
    m = re.match(r"(?i)(?P<verb>say\s+(?:no|yes)\s+to|[a-z]+(?:\s+(?:down|up|out|off))?)\s+(?:an?|the|their|his|her|this|that)\s+(?:invite|invitation|offer)\s+"
                 r"(?:to|for|from)\s+(?P<what>[^,.;!?]+)(?:\s*[,.;!?-]+\s*(?P<why>.+))?$", bare, re.S) or \
        re.match(r"(?i)(?P<verb>say\s+(?:no|yes)\s+to|[a-z]+(?:\s+(?:down|up|out|off))?)\s+"
                 r"(?P<what>(?:(?:my|our)\s+(?:[\w-]+\s+){0,2}?)?(?-i:[A-Z]?)[\w-]+['’]s\s+[^,.;!?]+)(?:\s*[,.;!?-]+\s*(?P<why>.+))?$", bare, re.S)
    answer = None
    if m:                                         # "say no to" / "say yes to": the answer is the word said
        said_word = re.match(r"(?i)say\s+(no|yes)\s+to$", m['verb'])
        answer = said_word[1].casefold() if said_word else _answer_verb(m['verb'])
    if answer:                                    # "turn down an invite to Sam's housewarming, I've got ...": the reply to it
        what, why = m['what'].strip(), (m['why'] or '').strip().rstrip('.!?')
        owner = re.match(r"(?i)((?:my|our)\s+(?:[\w-]+\s+){0,2}?)?((?-i:[A-Z])[\w-]+)['’]s\s+(.+)$", what)
        to = f" to {(owner[1] or '')}{owner[2]}" if owner else ''
        event = f"the {owner[3]}" if owner else what
        said = ("I can't come to " if answer == 'no' else "I'd love to come to ") + event
        if why:
            said += (' because ' if answer == 'no' else '. ') + re.sub(r"^(?i:and|but|as|since|because)\s+", '', why)
        return f"write a message{to} saying {said}"
    m = re.match(rf"(?i)(?:text|e-?mail|message|dm|whatsapp|write\s+to|reply\s+to)\s+((?:my|our|the|your|his|her|their)\s+(?:[\w'’-]+\s+){{0,2}}?[\w'’-]+|(?-i:[A-Z])[\w'’-]+(?:\s+(?-i:[A-Z])[\w'’-]+)?)"
                 r"\s*(?:[-–—:;]+|,)\s+(.+)$", t, re.S)
    if m and not re.match(r"(?:(?-i:[A-Z])[\w.'’-]*\s+){0,2}(?-i:[A-Z])[\w'’-]+\s*,|(?i:[a-z]+ing)\b", m[2]):
        # "email my letting agent - the radiator is cold. ask them to ...": the form, its recipient, then what it says
        # ("my professor, Dr. Hale, asking for ...": the name is the recipient again, and "asking ..." is the request)
        return f"write a message to {m[1]} saying {m[2]}"
    m = re.match(r"(?i)(text|e-?mail|message|dm|whatsapp)\s+(my|our|the|(?-i:[A-Z])\w*)\s*(\w+(?:\s+(?-i:[A-Z])\w+)?)\s+"
                 r"(?!(?:that|saying|to say|about|asking)\b)((?:i|i'?m|i'?ll|i'?ve|we|we'?re|he|she|they|it|the|my|our)\b.+)$", t, re.S)
    if m:
        return f"{m[1]} {m[2]} {m[3]} that {m[4]}"
    return t


# a time the work is anchored to: a day, a date, a span, a season, a deadline, or "and when"
PLAN_TIME = (r"(?i)\b(?:on|by|before|this|next|for)\s+(?:the\s+)?(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|weekend)\b|"
             r"\b(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b|\b(?:on|by|before)\s+the\s+\d{1,2}(?:st|nd|rd|th)\b|"
             r"\b(?:in|within|over|for)\s+(?:the\s+)?(?:next\s+)?(?:\d+|a|an|one|two|three|four|five|six|eight|ten|twelve)\s+(?:days?|weeks?|months?)\b|"
             r"\b(?:got|have|has)\s+(?:only\s+)?(?:\d+|a|an|one|two|three|four|five|six|ten)\s+(?:days?|weeks?|months?)\b|"
             r"\b(?:this|next)\s+(?:spring|summer|autumn|fall|winter|year|month|week(?:end)?)\b|\bby\s+(?:the\s+)?end\s+of\b|"
             r"\band\s+when\b|\b(?:in|by|before|until)\s+(?:january|february|march|april|may|june|july|august|september|october|november|december)\b|\b(?:tomorrow|tonight)\b|\bfrom\s+\d{1,2}(?::\d\d)?\s*(?:am|pm)?\s+(?:to|until|till)\s+\d")
# asking for help getting something done (not for words, an explanation or a choice)
PLAN_ASK = (r"(?i)\bhelp\s+(?:me|us)\s+(?!(?:to\s+)?(?:write|draft|word|reply|respond|explain|understand|choose|decide|pick|compare|(?:work|figure)\s+out\s+(?:what|why|which)(?!\s+to\s+(?:plant|grow|sow|do|pack|cook|buy|bring|take|make|book|see))|fix|repair|find)\b)\w+|"
            r"\b(?:can|could|would)\s+you\s+(?:help\s+(?:me\s+)?)?(?:plan|organi[sz]e|map\s+out|sort\s+out|schedule|make\s+(?:me\s+|us\s+)?a\s+plan)\b|"
            r"\bplan\s+(?:it|this|that|them)\s+(?:out|for\s+me|for\s+us)\b|\bhow\s+(?:should|do|can)\s+(?:i|we)\s+(?:plan|prepare|organi[sz]e|get\s+ready|go\s+about|schedule)\b|"
            r"\bwhat\s+(?:should|do|must)\s+(?:i|we)\s+(?:need\s+to\s+|have\s+to\s+)?(?:do|plant|pack|cook|prepare|sort|organi[sz]e)\b|\bget\s+(?:me\s+)?organi[sz]ed\b|"
            r"\bwhat\s+(?:has|needs|have)\s+to\s+(?:happen|be\s+done|get\s+done)\b|\b(?:work|figure)\s+out\s+what\s+to\s+(?:plant|grow|sow|pack|cook|do)\b|"
            r"\b(?:map|lay|draw|sketch|work|set)\s+(?:out|up)\s+(?:a|an|my|our|the|me\s+a)\s+(?:[\w-]+\s+){0,3}?(?:plan|schedule|routine|programme|program|timetable)\b")
OPTIONS_LISTED = r"(?i)^\s*(?:two|three|four|2|3|4)\s+[\w' -]+?:\s"


def kind_of(text):
    """What the turn asks to have made: 'draft', 'plan', 'explain', 'choose', or None."""
    text = _request_core(text)
    if re.match(r"(?i)\s*(?:(?:please|can\s+you|could\s+you|help\s+me)\s+)?(?:e-?mail|text|message|dm|whatsapp|write\s+to)\s+"
                r"(?:(?:my|our|the|a|an)\s+(?:[a-z'-]+\s+){0,2}?[a-z'-]+(?:\s+(?:in|at|on|from|of)\s+(?:my|our|the)\s+(?:[a-z'’-]+\s+){0,2}?[a-z'-]+)?|"
                r"(?-i:[A-Z])[\w'-]+(?:\s+(?-i:[A-Z])[\w'-]+)?)\s+"
                r"(?:to\s+(?:ask|book|cancel|confirm|request|say|tell|let|arrange|reschedule|change|move|check|order|complain|thank|"
                r"invite|remind|apologi[sz]e|report|chase|query|see\s+if|find\s+out)|(?:asking|inviting|telling|reminding|letting|"
                r"thanking|confirming|cancell?ing|booking|requesting|saying|warning|welcoming))\b", text):
        return 'draft'                            # "Email the restaurant to book a table for 6": the message that does it
    m = re.match(r"(?i)\s*(?:(?:please|can\s+you|could\s+you|help\s+me)\s+)?(?:e-?mail|text|message|dm|whatsapp|write\s+to)\s+"
                 r"(?:(?:my|our|the|a|an)\s+(?:[a-z'-]+\s+){0,2}?[a-z'-]+|(?-i:[A-Z])[\w'-]+(?:\s+(?-i:[A-Z])[\w'-]+)?)\s+to\s+([a-z]+)\b", text)
    if m and _base_verb(m[1]) and m[1].casefold() not in ('be', 'do', 'have', 'get', 'go', 'see'):
        return 'draft'                            # "Email the pub to reserve a table": any action the message is sent to do
    m = re.match(rf"(?i)\s*(?:(?:please|can\s+you|could\s+you|help\s+me)\s+)?(?:e-?mail|text|message|dm|whatsapp|write\s+to)\s+"
                 rf"(?:(?:my|our|the|a|an)\s+(?:[a-z'-]+\s+){{0,2}}?[a-z'-]+|(?-i:[A-Z])[\w'-]+(?:\s+(?-i:[A-Z])[\w'-]+)?)\s+"
                 rf"([a-z]{{3,}}ing)\s+(?:my|our|the|a|an|some|this|that|{NUM})\b", text)
    if m and any(_base_verb(b) for b in _verb_bases(m[1])):
        return 'draft'                            # "Email the cake shop ordering 24 cupcakes": the message does that action
    if re.search(r"(?i)\b(?:want|need|hope|aim|plan|going|trying|would\s+like)\s+to\s+(?:read|finish|watch|knit|bake|cook|visit|complete|"
                 r"listen\s+to|sew|draw|paint|write|learn|try)\s+(?:at\s+least\s+|about\s+)?(?:\d+|two|three|four|five|six|seven|eight|nine|ten|"
                 r"twelve|twenty|thirty)\s+(?:more\s+|new\s+|different\s+|classic\s+)?[a-z]+", text) and re.search(PLAN_TIME, text):
        return 'plan'                             # "finish 8 jigsaw puzzles by March": a counted goal with a date
    if re.match(r"(?i)\s*(?:save|put\s+(?:money\s+)?aside|put\s+away|pay\s+(?:off|back|down)|clear|raise)\s+(?:up\s+)?(?:about\s+)?[$£€]\s?\d", text):
        return 'plan'                             # "(I need to) save $3,000 for a trip by October": a money goal
    if re.search(r"(?i)\bplan\s+(?:it|this|that|them)\s+out\b|\b(?:have|got)\s+(?:only\s+)?(?:\d+|a|an|one|two|three|four|five|six|ten)\s+(?:days?|weeks?|months?)\s+to\s+(?:prepare|get\s+ready|practi[sc]e|learn|finish)\b", text) \
            and not re.search(r"(?i)\b(?:which|or)\b[^.?!]*\?", text):
        return 'plan'                             # "3 weeks to prepare a speech, plan it out": the preparation, not the speech itself
    if re.match(OPTIONS_LISTED, text) and len(re.findall(r"[$£€]\s?\d", text)) >= 2:
        return None                               # "two phone plans: A is $20 ..., B is $35 ...": options to choose between
    if re.search(r"(?i)\b(?:get|bring|cut|reduce)\s+(?:that|it|this|them)\s+(?:down\s+)?(?:to|under|below)\s+[$£€]\s?\d", text) \
            and re.search(r"[$£€]\s?\d[^.?!]*[$£€]\s?\d", text):
        return 'plan'                             # "we spend $180 ..., help me get that down to $60": a spending cut
    if re.match(r"(?i)\s*(?:i|we)\s+(?:want|need|would like|'d like|am trying|'m trying|have)\s+to\s+(?:save|put\s+(?:money\s+)?aside|pay\s+(?:off|back|down)|clear)\b", text) \
            and re.search(r"[$£€]\s?\d", text) or re.match(r"(?i)\s*(?:i|we)\s+owe\s+[$£€]\s?\d[^.?!]*\b(?:clear|pay\s+(?:it\s+)?(?:off|back|down))\b", text):
        return 'plan'                             # a money goal with its amount: the plan to reach it
    if re.match(r"(?i)\s*(?:i|we)(?:\s+|(?='))(?:want|need|would like|'d like|have|am trying|'m trying|plan)\s+to\s+[a-z]+\b[^.?!]{0,60}?"
                r"\b(?:(?:in|over|within)\s+(?:the\s+)?(?:next\s+)?(?:\d+|a|an|one|two|three|four|five|six|ten|twelve)\s+(?:days?|weeks?|months?)|by\s+(?:the\s+)?(?:end\s+of|\d))", text) \
            and not re.search(r"\?\s*$", text):
        return 'plan'                             # a goal with a time window: the plan to get there
    if re.search(r"(?i)\b(?:make|give|write|need|want)\s+(?:me\s+|us\s+)?an?\s+to-?do\s+list\b|\bto-?do\s+list\b[^.?!]*\?", text):
        return 'plan'
    low = text.casefold().strip()
    if re.search(rf"(?i)\b{MAKE}\b[^.?!]{{0,40}}?\b{FORM}\b", text):
        return 'draft'
    if re.search(rf"(?i)\b{MAKE}\b[^.?!]{{0,60}}?\b{PLAN_NOUN}\b", text) or re.match(r"(?i)\s*(?:please\s+)?(?:can you\s+|could you\s+|help me\s+)?plan\s+(?!(?:it|that|this|on|to)\b)\w+", text):
        return 'plan'
    if re.match(r"(?i)\s*(?:please\s+)?(?:can you\s+|could you\s+)?(?:text|e-?mail|message|dm)\s+(?:my|our|the|[A-Z])\w*", text) \
            and re.search(r"(?i)\b(?:that|saying|to say|asking|about|and (?:say|tell|ask))\b", text):
        return 'draft'                            # "Text my team that I'll be late": the verb names the form
    if re.search(r"(?i)\b(?:help me|can you|could you|let'?s|i need to|i want to|please)?\s*\bplan\s+(?:my|our|a|an|the|some|\w+'s)\s+\w+", text) \
            and not re.search(r"(?i)\bplan\s+(?:on|to)\b", text) and not re.search(r"(?i)\b(?:which|or)\b[^.?!]*\?", text):
        return 'plan'
    if re.search(PLAN_ASK, text) and re.search(PLAN_TIME, text) and not re.search(rf"(?i)\b{FORM}\b", text) \
            and not re.search(r"(?i)\b(?:which|or)\b[^.?!]*\?", text):
        return 'plan'                             # help doing something, anchored in time: a plan
    if _concept_question(text):
        return 'explain'
    if re.match(r"(?i)\s*(?:please\s+)?(?:can you\s+|could you\s+)?(?:explain|describe)\s+(?!(?:it|that|this|them)\b)", text) or \
            (re.match(r"(?i)\s*(?:what(?:'s| is) the difference between|how (?:does|do|did)|why (?:is|are|does|do|did))\b", text)
             and not re.match(r"(?i)\s*(?:how|why)\s+(?:does|do|did|is|are)\s+(?:you|that|this|it|i|we|my|our)\b", text)):
        return 'explain'
    if re.match(r"(?i)\s*(?:help me|can you help me|could you help me)?\s*(?:pick|choose|decide)\s+between\b", low) or \
            (re.match(r"(?i)\s*(?:should|shall|do)\s+(?:i|we)\s+(?:get|buy|choose|pick|go\s+(?:with|for)|take|rent|book|order|try)\s+[^?]+\s+or\s+[^?]+\?\s*$", text)
             and not re.search(r"[$£€]\s?\d|\d", text)):
        return 'choose'
    return _shape_kind(text)


# verbs that act on a message someone else wrote, or on facts: not a request to write one
_NOT_WRITING = r"(?:read|reread|find|open|delete|forward|print|explain|understand|check|summari[sz]e|translate|interpret|search|attach|scan|save|" \
               r"lose|lost|get|got|receive|received|keep|show|ignore|answer\s+(?:a|the)\s+question|decode|share|post\s+it)"
_LEAD = (r"(?:(?:so|ok(?:ay)?|right|now|and|also|then|just)\s+)*(?:please\s+)?(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?"
         r"(?:help\s+(?:me|us)\s+(?:to\s+)?)?|help\s+(?:me|us)\s+(?:to\s+)?|(?:i|we)\s+(?:need|want)\s+(?:you\s+)?to\s+|"
         r"(?:i|we)(?:\s+would|'d)\s+like\s+(?:you\s+)?to\s+|(?:i\s+)?need\s+to\s+|(?:i|we)\s+have\s+to\s+)?(?:\w+ly\s+)?")


def _base_verb(word):
    """A word that can open an instruction: the dictionary has it as a verb, in its plain form."""
    from . import dictionary
    try:
        found = dictionary.senses(word.casefold(), 'verb')[0]
    except Exception:
        return False
    return bool(found) and word.casefold() in {w.casefold() for s in found[:4] for w in s[3]}


def _verb_bases(word):
    """Base forms the dictionary gives for an -ing word ("ordering" -> order, "booking" -> book)."""
    from . import dictionary
    try:
        return [b for b in dictionary.bases(word.casefold()) if b != word.casefold()]
    except Exception:
        return []


def _shape_kind(text):
    """The request read by its shape rather than its wording: an instruction (a plain verb opening a sentence, after
    "can you", "help me", "I need to" and the like) and what it makes. A message form after it ("turn down an invite",
    "email my agent - ...") is a draft; a plan noun ("lay out a timetable") or "plan it" after a stated undertaking
    ("Planning a two-day trip ... Help me plan it") is a plan."""
    for sentence in re.split(r"(?<=[.!?])\s+|\s+[-–—]\s+", text.strip()):
        m = re.match(rf"(?i)\s*{_LEAD}(?P<verb>[a-z]+)(?:\s+(?P<part>up|out|down|off|over|together|through|back))?\b(?P<rest>[^.?!]*)", sentence)
        if not m or not _base_verb(m['verb']) or re.match(rf"(?i){_NOT_WRITING}\b", m['verb'] + m['rest']):
            continue
        verb, rest = m['verb'].casefold(), m['rest']
        if verb in ('explain', 'describe', 'teach'):
            return 'explain'
        if verb in ('choose', 'pick', 'decide', 'compare'):
            return None
        if re.search(rf"(?i)^(?:\s+[\w'’-]+){{0,6}}?\s+{PLAN_NOUN}\b", rest) and not re.search(r"(?i)\b(?:shopping|grocery|guest|wish|reading)\s+list\b", rest):
            return 'plan'
        if verb in ('plan', 'organise', 'organize', 'schedule', 'map') and re.match(r"(?i)\s+(?:it|this|that|them)(?:\s+out)?\s*(?:for\s+(?:me|us))?\s*$", rest) \
                and re.search(r"(?i)\b(?:planning|organi[sz]ing|going|doing|having|hosting|taking|moving|throwing|running)\b", text):
            return 'plan'
        if re.search(rf"(?i)^(?:\s+[\w'’-]+){{0,5}}?\s+(?:an?\s+|the\s+|my\s+|our\s+|this\s+|that\s+)?{FORM}\b", rest) \
                and verb not in ('plan', 'organise', 'organize', 'schedule'):
            return 'draft'
    return None


def _concept_question(text):
    """A question about how the world works ("What is a mortgage?", "Why don't antibiotics work on viruses?"), not about
    the user's own situation or a choice."""
    t = text.strip()
    if len(t.split()) > 25 or re.search(r"(?i)\b(?:i|my|me|our|us|you|your)\b", t) or re.search(r"(?i)\b(?:or|which|should)\b", t) \
            or (re.search(r"(?i)\bwe\b", t) and not re.match(r"(?i)\s*(?:why|how)\s+(?:do|does|can|did)\s+(?:we|humans|people)\s+"
                                                             r"(?:have|need|get|see|hear|feel|dream|sleep|age|breathe|sneeze|yawn)\b", t)):
        return False
    return bool(re.match(r"(?i)\s*(?:what(?:'s| is| are)\s+(?:a|an|the)?\s*[a-z][\w -]{2,40}\??\s*$|what\s+does\s+[\w-]+(?:\s+[\w-]+)?\s+(?:mean|stand\s+for)\b|"
                         r"why\s+(?:do|does|don'?t|doesn'?t|can'?t|is|are|isn'?t|aren'?t|did)\s+\w+|how\s+come\b|what\s+causes\b|"
                         r"how\s+(?:does|do|did|is|are)\s+(?:a|an|the)?\s*\w+)", t)) and t.rstrip().endswith('?')


def goal_and_edits(messages):
    users = [(i, m['content']) for i, m in enumerate(messages) if m.get('role') == 'user' and isinstance(m.get('content'), str)]
    if len(users) > 1 and (_BACK_TO.match(users[-1][1]) or _SO_IT_SAYS.search(users[-1][1])):
        # "go back to the message and change it to half 12": the latest draft, whatever was asked in between
        k = next((k for k in range(len(users) - 2, -1, -1) if kind_of(users[k][1]) == 'draft'), None)
        if k is not None:
            between = [t for _, t in users[k + 1:-1]]
            from . import request_reading
            keep = [t for t in between if not (request_reading._is_ask(t) and (t.rstrip().endswith('?') or
                    re.match(r"(?i)\s*(?:how|what|why|when|where|which|who|is|are|do|does|can|could|should)\b", t)))]
            return dict(kind='draft', text=users[k][1], edits=keep + [users[-1][1]])
    for k in range(len(users) - 1, -1, -1):
        kind = kind_of(users[k][1])
        if kind and k > 0 and re.match(r"(?i)\s*(?:\w+[,!.]?\s+)?(?:please\s+)?(?:make|turn|put|change|rewrite|redo|do|give)\s+(?:me\s+)?(?:it|that|this|them)\b", users[k][1]) \
                and any(kind_of(t) for _, t in users[:k]):
            continue                              # "Make it a checklist": an edit to the task, not a new one
        if kind and k > 0 and (_BACK_TO.match(users[k][1]) or _SO_IT_SAYS.search(users[k][1])) and any(kind_of(t) for _, t in users[:k]):
            continue                              # "go back to the note, make it Thursday": an edit to the earlier draft
        if kind:
            later = [text for _, text in users[k + 1:]]
            if any(len(t.split()) > 45 for t in later):
                return None
            # A separate question starts its own task unless it refers to
            # the active artifact or supplies one of the artifact's edits.
            if later:
                from . import request_reading
                _ref = r"(?i)\b(?:it|this|that|them|those|these|the previous|the draft|the plan|your answer|the\s+(?:note|text|message|email|letter|invite|invitation|reply|card|post))\b"

                def _aside(t):
                    # a question on another subject in between ("is it normal for a 7 year old to ..."): not an edit
                    if not request_reading._is_ask(t) or re.search(_ref, t) and not re.match(r"(?i)\s*(?:is|are)\s+it\b", t):
                        return False
                    if not (t.rstrip().endswith('?') or re.match(r"(?i)\s*(?:how|what|why|when|where|which|who|is|are|do|does|can|could|should|would|will)\b", t)):
                        return False                  # "move the bake to Sunday": an instruction, not a question on the side
                    old = {request_reading.stem(w) for w in request_reading.content(users[k][1])}
                    # a style word inside a question ("is it normal ...") or a bare fact is not an edit to the draft
                    ops = [op for op in read_edit(users[k][1], t) if op[0] not in ('simple', 'fact', 'situation', 'formal', 'casual', 'short')]
                    return not (old & {request_reading.stem(w) for w in request_reading.content(t)}) and not ops
                later = [t for t in later[:-1] if not _aside(t)] + later[-1:]
                last=later[-1]
                if _aside(last):
                    return None
                reference=re.search(r"(?i)\b(?:it|this|that|them|those|these|the previous|the draft|the plan|your answer)\b",last)
                if request_reading._is_ask(last) and not reference:
                    old={request_reading.stem(w) for w in request_reading.content(users[k][1])}
                    now={request_reading.stem(w) for w in request_reading.content(last)}
                    if not (old&now) and not read_edit(users[k][1],last):
                        return None
            return dict(kind=kind, text=users[k][1], edits=later)
    return None


# ---------------------------------------------------------------------------------------------------- typed values

def _values(text):
    """Typed values in reading order: (kind, start, end, text, anchor). The anchor is the word before the value."""
    found = []
    patterns = [
        ('daytime', rf"\b(?:next\s+)?(?:{DAY}|tomorrow|today|tonight)(?:\s+{PART})?\b|\b(?:this|next)\s+(?:{PART}|week(?:end)?|month)\b|"
                    r"\b(?:the\s+)?\d{1,2}(?:st|nd|rd|th)\b"),
        ('clock', r"\b\d{1,2}(?::\d{2})?\s*(?:am|pm|a\.m\.|p\.m\.)(?!\w)|\b\d{1,2}:\d{2}\b|(?<=\bat )\d{1,2}\b(?![:\d%])|"
                  r"\b(?:midnight|midday|noon)\b|\b(?:half|quarter)\s+(?:past\s+|to\s+)?\d{1,2}\b"),
        ('count', rf"\b{NUM}(?:[- ](?:to|or)[- ]{NUM})?[- ]{UNITS}\b"),
        ('name', r"\b(?:Mr|Mrs|Ms|Miss|Dr|Prof)\.?\s+[A-Z][a-z]+(?:[- ][A-Z][a-z]+)?"),
        ('money', r"[$£€]\s?\d[\d,]*(?:\.\d+)?"),
        ('percent', r"\b\d+(?:\.\d+)?\s?(?:%|percent\b)"),
    ]
    for kind, pattern in patterns:
        for m in re.finditer(pattern, text, re.I if kind != 'name' else 0):
            if any(s <= m.start() < e or s < m.end() <= e for _, s, e, _, _ in found):
                continue
            before = re.findall(r"[a-z']+", text[:m.start()].casefold())
            before = [w for w in before if w not in ('at', 'on', 'by', 'to', 'from', 'the', 'a', 'an', 'until', 'for', 'is', 'it', 'its', "it's")]
            found.append((kind, m.start(), m.end(), m[0], before[-1] if before else ''))
    return sorted(found, key=lambda v: v[1])


PEOPLE_UNITS = ('people', 'person', 'guest', 'friend', 'adult', 'kid', 'child', 'children', 'of u')


def _unit(value):
    m = re.search(rf"{UNITS}$", value.casefold())
    return re.sub(r"s$", '', m[0]) if m else ''


def _same_form(old, new):
    """Keep the goal's way of writing a count: "3-day" with "2 days" becomes "2-day"."""
    o = re.match(rf"(?i)({NUM})([- ])({UNITS})", old)
    n = re.match(rf"(?i)({NUM})[- ]({UNITS})", new)
    if o and n and o[2] == '-':
        return f"{n[1]}-{re.sub(r's$', '', n[2])}"
    return new


# ---------------------------------------------------------------------------------------------------- edits

VALUE_NOUNS = {'time': 'clock', 'times': 'clock', 'start time': 'clock', 'day': 'daytime', 'date': 'daytime', 'price': 'money',
               'cost': 'money', 'prices': 'money', 'amount': 'money'}
END_WORDS = r"(?:end|ends|ending|finish|finishes|until|till|close|closes|leave|leaving|out|done|stop|over|home|bed|bedtime|by)"
START_WORDS = r"(?:start|starts|starting|begin|begins|from|wake|waking|get up|getting up|open|opens|arrive|arrival|kick off)"
TONE_WORDS = (r"(?:apologetic|sorry|formal|professional|polite|friendl(?:y|ier)|casual|informal|warm(?:er)?|grateful|thankful|"
              r"enthusiastic|excited|upbeat|positive|cheerful|funn(?:y|ier)|playful|light-?hearted|humou?rous|firm(?:er)?|direct|serious|kind(?:er)?|nicer|softer|gentler|confident|personal)")


# Words that open a turn without carrying content: "Oops,", "Sorry, I misread:", "Wait,", "No wait,", "Actually".
DISCOURSE = re.compile(r"(?i)^\s*(?:(?:oops|whoops|sorry|wait|no|nope|actually|ok(?:ay)?|hmm+|so|ah|oh|right|well|hang on|"
                       r"my (?:bad|mistake)|i misread|i misspoke|i made a mistake|correction|thanks|thank you|great|cool|also|and)"
                       r"\b[\s,:;.!-]*)+")
PERSON = r"(?:(?:Mr|Mrs|Ms|Miss|Dr|Prof|Professor)\.?\s+)?[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?"


def _typed_like(old, new_text):
    """The part of the new wording that is the same kind of fact as the old value."""
    for kind, s, e, value, _ in _values(new_text):
        if (kind, True) == (next((k for k, *_ in _values(old)), None), True):
            return value
    if re.fullmatch(PERSON, old.strip()):
        person = re.findall(PERSON, new_text)
        person = [p for p in person if not re.match(r"(?i)(?:it|its|it's|the|make|change|use|she|he|they|not|now|instead)$", p.split()[0])]
        return person[-1] if person else None
    phrase = re.sub(r"(?i)^(?:it'?s|it is|it was|it should be|make it|change (?:it|that) to|use|the|a|an|to|for|say|that)\s+", '', new_text.strip())
    phrase = re.sub(r"(?i)^(?:it'?s|it is|it was|the|a|an)\s+", '', phrase)
    phrase = re.sub(r"(?i)\s*(?:,|\.|;|!|\binstead\b|\bnow\b|\bthough\b|\bplease\b|\bsame\b.*).*$", '', phrase).strip()
    return phrase or None


def _correction(goal, text):
    """A correction names the fact it changes: "A, not B", "A instead of B", "not B but A", "B is now A", "B moved out, it's
    A now". The old value B must be a fact of the task; the new value A is read as the same kind of fact as B."""
    body = DISCOURSE.sub('', text).strip()
    body = re.sub(r"\b(Mr|Mrs|Ms|Miss|Dr|Prof)\.(?=\s)", lambda m: m[1] + '\u2024', body)   # a title's full stop does not end the phrase
    ops, used = [], []
    pairs = []
    for m in re.finditer(r"(?i)(?P<new>[^.;!?]{1,60}?),?\s+(?:and\s+)?not\s+(?:the\s+|a\s+|an\s+)?(?P<old>[^.,;!?]{1,40}?)\s*(?=[.,;!?]|$)", body):
        pairs.append((m['old'], m['new'], m.span()))
    for m in re.finditer(r"(?i)(?P<new>[^.;!?]{1,60}?)\s+(?:instead\s+of|rather\s+than)\s+(?:the\s+|a\s+|on\s+|in\s+the\s+)?(?P<old>[^.,;!?]{1,40}?)\s*(?=[.,;!?]|$)", body):
        pairs.append((m['old'], m['new'], m.span()))
    for m in re.finditer(r"(?i)\bnot\s+(?P<old>[^.,;!?]{1,40}?),?\s+but\s+(?P<new>[^.,;!?]{1,40}?)\s*(?=[.,;!?]|$)", body):
        pairs.append((m['old'], m['new'], m.span()))
    for m in re.finditer(r"(?i)\b(?:change|switch|swap)\s+(?:the\s+)?(?P<old>[^.,;!?]{1,30}?)\s+(?:to|for|with)\s+(?P<new>[^.,;!?]{1,40}?)\s*(?=[.,;!?]|$)", body):
        pairs.append((m['old'], m['new'], m.span()))
    gone = re.search(rf"(?P<old>{PERSON})\s+(?:moved out|left|is away|is off|can'?t (?:make it|come)|isn'?t (?:coming|available)|"
                     rf"has left|quit)\b[^.;!?]*?[,.;]?\s*(?:so\s+)?(?:it'?s|it is|now it'?s|replace (?:him|her|them) with)\s+(?P<new>{PERSON})", body)
    if gone:
        pairs.append((gone['old'], gone['new'], gone.span()))
    # "it's an eye exam": a noun phrase said of "it" replaces the goal's reason or occasion ("for a dentist appointment")
    for m in re.finditer(r"(?i)\b(?:it'?s|it is|it was|that'?s|it'?ll be)\s+(?:actually\s+|really\s+|now\s+)?(?P<new>(?:a|an)\s+[a-z][a-z -]{2,30}?)"
                         r"\s*(?=[.,;!?]|$|\s+(?:and|not|instead|now)\b)", body):
        if any(s0 <= m.start() < e0 for _, _, (s0, e0) in pairs):
            continue
        reason = re.search(r"(?i)\b(?:for|because of|after|before)\s+(?P<old>(?:a|an|the|my|our|his|her)\s+[a-z][a-z -]{2,30}?)\s*(?=[.,;!?]|$)", goal)
        if reason and not re.search(r"(?i)\b(?:minutes?|hours?|days?|weeks?)\b", reason['old']):
            pairs.append((reason['old'], m['new'], m.span()))
    for old, new, span in pairs:
        old = re.sub(r"(?i)^(?:the|a|an|my|our)\s+", '', old.strip())
        where = re.search(rf"(?i)(?<![\w]){re.escape(old)}(?![\w])", goal)
        if not where and re.fullmatch(PERSON, old):
            where = re.search(rf"(?<![\w]){re.escape(old.split()[-1])}(?![\w])", goal)
        if not where:
            continue
        new = new.replace('\u2024', '.')
        # "they want chocolate instead of vanilla": whose wish it is goes, the value stays
        new = re.sub(r"(?i)^\s*(?:(?:they|we|i|she|he|you)(?:\s+would\s+(?:like|prefer|rather)|['’]d\s+(?:like|prefer|rather)|\s+(?:want|prefer|need|asked\s+for|chose|picked|went\s+for))"
                     r"|(?:let'?s|can\s+we|could\s+we|please)\s+(?:go\s+for|have|do|use|make\s+it))\s+(?:it\s+)?(?:to\s+be\s+)?", '', new) or new
        # "her name is Ms Shah, not Patel": the value is what the name is, not the words saying so
        new = re.sub(r"(?i)^\s*(?:(?:his|her|their|the|my|our)\s+(?:\w+'?s?\s+)?(?:name|surname|first name|last name)\s+is|(?:she|he|they)'?s?\s+(?:called|named))\s+", '', new)
        value = _typed_like(goal[where.start():where.end()], new)
        if not value or value.casefold() == where[0].casefold():
            continue
        tail = re.search(r"\s+([a-z][\w'-]*)$", value)
        if tail and re.match(rf"(?i)\s+{re.escape(tail[1])}\b", goal[where.end():]):
            value = value[:tail.start()]          # "white berries rather than red" with "red berries": the noun stays
        head = re.match(r"(?i)([a-z]+)\.?\s+(?=\S)", value)
        if head and re.search(rf"(?i)\b{re.escape(head[1])}\.?\s+$", goal[:where.start()]):
            value = value[head.end():]            # "terminal 3, not 2": the goal already says "terminal"
            ops.append(('replace', where[0], value))
            used.append(span)
            continue
        lead = re.match(r"(?i)(because|due to|for|since|as)\b", value)
        if lead:                                  # "because of work" -> "because my kid is sick": the connector goes too
            back = re.search(rf"(?i)\b{re.escape(lead[1])}(?:\s+of)?\s+(?:my\s+|the\s+)?$", goal[:where.start()])
            if back:
                ops.append(('replace', goal[back.start():where.end()], value))
                used.append(span)
                continue
        if re.fullmatch(PERSON, where[0]) and re.match(r"(?:Mr|Mrs|Ms|Miss|Dr|Prof)\.?\s", goal[max(0, where.start() - 5):where.end()]) is None:
            title = re.search(r"((?:Mr|Mrs|Ms|Miss|Dr|Prof)\.?)\s+$", goal[:where.start()])
            if title:                             # "Mr. Patel" -> "Priya Shah" or "Ms. Reyes": the old title goes too
                ops.append(('replace', f"{title[1]} {where[0]}", value))
                used.append(span)
                continue
        ops.append(('replace', where[0], value))
        used.append(span)
    return ops, used


def _role(text, s, e, kind):
    """What a value is in its sentence: a money rate or amount; a clock start or end."""
    if kind == 'money':
        return 'rate' if re.match(r"(?i)\s*(?:a|per|each|every|/)\s*(?:month|week|day|year|mo|wk)\b|\s*(?:monthly|weekly)\b", text[e:e + 20]) else 'amount'
    if kind == 'clock':
        before = text[max(0, s - 25):s]
        if re.search(r"(?i)(?:\bto|\buntil|\btill|-|–)\s*$", before):
            return 'end'
        ends = [m.end() for m in re.finditer(rf"(?i)\b{END_WORDS}\b", before)]
        starts = [m.end() for m in re.finditer(rf"(?i)\b{START_WORDS}\b", before)]
        near_end, near_start = (max(ends) if ends else -1), (max(starts) if starts else -1)
        if near_end >= 0 and len(before) - near_end <= 14 and near_end > near_start:
            return 'end'
        if near_start >= 0 and len(before) - near_start <= 14:
            return 'start'
    return ''


MONEY_VERBS = [('spend', r"spend|spending|spent|pay|pays|paying|paid|costs?\s+(?:us|me)|currently|right\s+now|at\s+the\s+moment"),
               ('target', r"get\s+it\s+(?:down\s+)?to|down\s+to|target|aim|goal|reduce\s+(?:it\s+)?to|cut\s+(?:it\s+)?to|want\s+to\s+(?:get|bring)|"
                          r"want\s+it\s+(?:under|below|at)|under|below"),
               ('save', r"save|saving|put\s+(?:away|aside)|set\s+aside"),
               ('owe', r"owe|owing|debt|balance|borrowed"),
               ('budget', r"budget|afford|spend\s+(?:up\s+to|at\s+most|no\s+more\s+than)|max(?:imum)?")]


def _money_verb(before):
    """The money role named by the nearest verb before an amount: what is spent now, the target, savings, a debt."""
    window = ' '.join(re.findall(r"[a-z']+", before.casefold())[-7:])
    best, at = None, -1
    for role, rx in MONEY_VERBS:
        for m in re.finditer(rf"\b(?:{rx})\b", window):
            if m.start() >= at:
                best, at = role, m.start()
    return best


def _goal_before_last(goal, edits):
    """The task as it stood before the latest follow-up."""
    return read_all(goal, edits[:-1])[0] if len(edits) > 1 else goal


def read_all(goal, edits):
    """Each follow-up read against the task as it stands after the ones before it, so a correction can reach a fact
    given in an earlier turn ("I can save $100 a month" ... "sorry, I meant $150")."""
    text, rest, last, every = goal, [], [], []
    for e in edits:
        last = read_edit(text, e)
        # a value given in an earlier follow-up ("show me with $1,000 at 5%") lives in that edit, not in the goal text:
        # a later "now make it 4%" changes it there
        held = [op for op in rest if op[0] == 'example' and re.search(r"\d", str(op[1]))]
        if held and not any(op[0] == 'replace' for op in last):
            carried = '. '.join(str(op[1]) for op in held)
            again = read_edit(f"{text.rstrip('.?! ')}. {carried}", e)
            moved = [op for op in again if op[0] == 'replace' and op[1] in carried and op[1] not in text]
            if moved:
                for _, old, new in moved:
                    rest = [(op[0], op[1].replace(old, new, 1)) + tuple(op[2:]) if op[0] == 'example' and old in str(op[1]) else op for op in rest]
                every += moved
                last = moved + [op for op in last if op[0] not in ('fact', 'example', 'situation')]
                text, part = apply_edits(text, [op for op in last if op[0] != 'replace'])
                rest += part
                continue
        every += last
        text, part = apply_edits(text, last)
        rest += part
    read_all.every = every
    return text, rest, last


def _clause_around(text, s, e):
    start = max(text.rfind(c, 0, s) for c in '.;!?,') + 1
    ends = [i for i in (text.find(c, e) for c in '.;!?') if i >= 0]
    return text[start:min(ends) if ends else len(text)].strip(' ,')


SELF_FIX = re.compile(r"(?i)\s*(?:sorry,?\s*)?(?:i\s+got\s+(?:that|it|this)\s+wrong|my\s+(?:mistake|bad|error)|(?:that\s+was\s+a\s+)?typo|"
                      r"i\s+(?:made\s+a\s+mistake|was\s+wrong|mixed\s+(?:it|them|that)\s+up|misspoke)|oops|sorry(?:\s+about\s+that)?)\s*")
_OCCUPIED = (r"(?:(?:has|have|got|'s\s+got|'ve\s+got)\s+(?!(?:time|free|nothing)\b)(?:[a-z]+\s+){0,2}?[a-z]+|"
             r"(?:i'?m|we'?re|she'?s|he'?s|they'?re|i\s+am|we\s+are|(?:she|he|it)\s+is|they\s+are)\s+(?:out|away|busy|working|at\s+(?:work|school)|"
             r"not\s+(?:around|free|available|home|in)|unavailable|tied\s+up|off\s+out)|(?:can'?t|cannot|won'?t)\s+(?:do|make|manage)|no\s+[a-z]+|"
             r"(?:i|we|she|he|they)\s+(?:work|works|train|trains|play|plays|volunteer|volunteers)\b)")
_WINDOW = re.compile(r"(?i)\b(?:from\s+)?(\d{1,2}(?::\d\d)?\s*(?:am|pm)?)\s*(?:to|till|until|-|–)\s*(\d{1,2}(?::\d\d)?\s*(?:am|pm)?)\b|"
                     r"\b(morning|afternoon|evening|night)s?\b")


def _limits_in(goal, edit):
    """Limits a follow-up puts on when and how the task is done, read before anything else so the time in them is not
    taken for the plan's own times: a day taken up by something else ("she has football on Tuesdays so no revision
    then"), a window the user is out ("I'm out all Saturday afternoon from 1 to 6"), the part that needs more weight
    ("biology is her weaker subject"), and something not to be used ("I don't want to use weedkiller")."""
    ops, rest = [], edit
    if kind_of(goal) != 'plan':
        return ops, rest
    for clause in re.split(r"(?<=[.;!?])\s+|,\s+(?=(?:and\s+|but\s+)?(?:i|we|she|he|they|so)\b)", edit):
        day = re.search(rf"(?i)\b({DAY})s?\b", clause)
        occupied = re.search(rf"(?i){_OCCUPIED}", clause)
        if day and occupied and occupied.start() < day.end() + 40:
            near = clause[day.start() - 40 if day.start() > 40 else 0:]
            window = next((w for w in _WINDOW.finditer(near) if w[1]), None) or _WINDOW.search(near)
            name = day[1].title()
            what = re.sub(r"(?i)^(?:has|have|got|'s\s+got|'ve\s+got)\s+", '', occupied[0]).strip()
            reason = what if re.match(r"(?i)(?:has|have|got|'s\s+got|'ve\s+got)\b", occupied[0]) else \
                ('you\'re out' if re.search(r"(?i)\bout\b", occupied[0]) else 'work' if re.search(r"(?i)\bwork", occupied[0]) else 'busy')
            plural = re.search(rf"(?i)\b{day[1]}s\b", clause) or re.search(r"(?i)\b(?:every|all)\s+" + day[1] + r"\b(?!\s+(?:morning|afternoon|evening|night))", clause)
            if window and window[1] and not plural:
                ops.append(('busy', name, f"{window[1].strip()} to {window[2].strip()}", reason))
            elif window and window[3] and not plural and re.search(r"(?i)\ball\s+" + day[1] + r"\s+" + window[3], clause) is None \
                    and not re.search(r"(?i)\ball\s+day\b", clause):
                ops.append(('busy', name, window[3].casefold(), reason))
            else:
                ops.append(('not_days', [name], reason))
                ops.append(('fact', DISCOURSE.sub('', clause).strip(' .!,')))   # the task record reads it as a day off too
            rest = rest.replace(clause, ' ')
            continue
        weak = re.search(r"(?i)\b([a-z]+)\s+is\s+(?:her|his|my|their|our|the)\s+(?:weaker|weakest|worst|harder|hardest|tougher)\b|"
                         r"\b(?:weaker|struggles?|struggling|behind)\s+(?:at|with|in)\s+([a-z]+)\b", clause)
        if weak:
            ops.append(('focus', (weak[1] or weak[2]).casefold()))
            rest = rest.replace(clause, ' ')
            continue
        unused = re.search(r"(?i)\b(?:don'?t|do\s+not|won'?t|would\s+rather\s+not|'d\s+rather\s+not)\s+(?:want\s+to\s+)?use\s+(?:any\s+)?"
                           r"([a-z]+(?:\s+[a-z]+)?)", clause)
        if unused:
            ops.append(('exclude', re.sub(r"(?i)\s+(?:at\s+all|please|then)$", '', unused[1])))
            rest = rest.replace(clause, ' ')
    if ops and re.fullmatch(r"(?i)[\s,.;!?]*(?:so\s+)?(?:no\s+[a-z]+\s+(?:then|that\s+day|on\s+those\s+days))?[\s,.;!?]*", rest):
        rest = ''
    return ops, rest


# a value said to be off: "Tuesday's out", "2 is no good", "Monday doesn't work any more", "can't do Friday"
OFF_SHAPE = re.compile(r"(?i)(?:'s|\bis|\bare)\s+(?:out|off|no\s+good|not\s+good|a\s+no|no\s+longer|closed|shut|cancelled|full|fully\s+booked|booked\s+up)\b|"
                       r"\b(?:doesn'?t|does\s+not|won'?t|will\s+not|no\s+longer)\s+(?:work|suit)|\b(?:can'?t|cannot)\s+(?:do|make)\b")


_BACK_TO = re.compile(r"(?i)^\s*(?:(?:ok|okay|right|anyway|so)[,\s]+)?(?:(?:go|going|come|coming|get|getting)\s+back\s+to|back\s+to|about|re)\s+(?:the|my|that|your)\s+"
                      r"(?:note|text|message|email|letter|invite|invitation|reply|card|draft|post|reminder|notice|rota|plan|list|schedule|timetable|"
                      r"announcement|poster|speech|toast|agenda|itinerary|menu)\s*[,:;-]?\s*(?:and\s+|please\s+|can\s+you\s+)?")
_SO_IT_SAYS = re.compile(r"(?i)\b(?:change|edit|update|fix|alter|redo|tweak)\s+(?:the|my|that|your)\s+(?:note|text|message|email|letter|invite|"
                         r"invitation|reply|card|draft|post)\s+(?:so\s+(?:that\s+)?(?:it|that\s+it)\s+(?:says|reads)|to\s+say)\s+")


_SPLITTING = False


def _two_edits(goal, edit):
    """"make it 18 and pink instead of white": two changes joined by "and", each a whole edit on its own."""
    global _SPLITTING
    if _SPLITTING or ' and ' not in edit:
        return None
    _SPLITTING = True
    try:
        for m in re.finditer(r"\s+and\s+", edit):
            left, right = edit[:m.start()], edit[m.end():]
            lead = re.match(r"(?i)\s*(?:(?:actually|ok|okay|sorry|oh)[,\s]+)*(?:make|change)\s+(?:it|that|them)\s+", left)
            if not lead:
                continue
            a = [op for op in read_edit(goal, left) if op[0] == 'replace']
            b = [op for op in (read_edit(goal, right) or read_edit(goal, lead[0] + right)) if op[0] == 'replace']
            if a and b and not {op[1] for op in a} & {op[1] for op in b}:
                return a + b
        return None
    finally:
        _SPLITTING = False


def _whole_daytime(goal, ops, edit=''):
    """"Monday morning" -> "Wednesday afternoon": a new day with its own part of the day replaces the whole old value;
    a turned-down value alone ("Monday's no good") is not a fact to say."""
    part_day = r"(?i)\b(?:morning|afternoon|evening|night|lunchtime|teatime)\b"
    whole = [v[3] for v in _values(goal) if v[0] == 'daytime']
    # "Thursday after school": the part of the day can be said as a time of the day's routine
    whole = [(lambda m: w + m[0] if m else w)(re.search(r"^\s+(?:after|before)\s+(?:school|work|lunch|dinner|tea|nursery)\b",
                                                         goal[goal.find(w) + len(w):] if w in goal else '')) for w in whole]
    ops = [('replace', next((w for w in whole if str(op[1]).casefold() in w.casefold()
                             and re.search(part_day + r"|\b(?:after|before)\s+(?:school|work|lunch|dinner|tea|nursery)\b", w)), op[1]), op[2])
           if op[0] == 'replace' and isinstance(op[2], str) and re.search(part_day, op[2]) else op for op in ops]
    ops = [op for op in ops if not (op[0] == 'fact' and _TURNED_DOWN.fullmatch(str(op[1]).strip(' .,!?')))]
    if edit and _TURNED_DOWN.search(edit) and any(op[0] == 'replace' for op in ops):
        # "Thursday's out, he has football": why the old value is turned down, not something the message says
        ops = [op for op in ops if not (op[0] == 'fact' and re.match(r"(?i)\s*(?:he|she|they|i|we|it)(?:'s|'re|'m|\s+(?:has|have|is|are|am|was|were|'ve\s+got|got))\b", str(op[1])))]
    return ops


def read_edit(goal, edit):
    ops = _whole_daytime(goal, _read_edit_inner(goal, edit), edit)
    out = []
    for op in ops:
        if op[0] == 'replace' and len(op) >= 3 and isinstance(op[1], str) and isinstance(op[2], str):
            parts = [p for p in re.split(r"\s*,\s*|\s+and\s+", op[2]) if p]
            keep = [p for p in parts if p.casefold() != op[1].casefold()]
            if len(parts) > 1 and len(keep) < len(parts) and keep:
                op = (op[0], op[1], ', '.join(keep)) + tuple(op[3:])
        out.append(op)
    return out


def _read_edit_inner(goal, edit):
    # "go back to the note, make it Thursday", "change the text so it says half 11": the edit itself
    edit = _SO_IT_SAYS.sub('make it ', _BACK_TO.sub('', edit)) or edit
    both = _two_edits(goal, edit)
    if both:
        return _whole_daytime(goal, both)
    """The typed edits in one follow-up turn: limits on when and how first, then everything else; a remark about the
    user's own slip ("I got that wrong") is not a fact of the task."""
    pre, rest = _limits_in(goal, edit)
    ops = pre + (_read_edit_core(goal, rest) if rest.strip(' ,.;!?') else [])
    ops = [op for op in ops if not (op[0] in ('fact', 'situation', 'add') and SELF_FIX.fullmatch(str(op[1]).strip(' .!')))]
    from .draft_ops import REPORT
    ops = [op for op in ops if not (op[0] in ('fact', 'situation') and REPORT.match(str(op[1]).strip()))]   # "mum says it was from Bill": a reason, not wording
    ops = _whole_daytime(goal, ops)
    if any(op[0] == 'replace' for op in ops):
        # "we'll be later, more like midnight": the bare comparison only says which way the value moved; the new value says it
        ops = [op for op in ops if not (op[0] in ('fact', 'situation') and re.fullmatch(
            r"(?i)(?:(?:we|i|you|they|he|she|it)(?:'ll|'re|'s|'m)?|we\s+will|i\s+will|it\s+will|(?:we|they)\s+are|it\s+is)\s*(?:be\s+)?"
            r"(?:(?:a\s+(?:bit|little|lot)|much|slightly|even|way)\s+)?(?:later|earlier|sooner|longer|shorter|more|fewer|less|bigger|smaller)",
            str(op[1]).strip(' .,!')))]
    # a new value for something the request already states replaces it everywhere instead of being said as well
    # (an explicit addition, "add that we'll make it up next Wednesday", is new content, never a correction)
    changing = [part for part in re.split(r"(?i),?\s+and\s+(?=add\b|also\b|mention\b|say\b|tell\b)|[.;]\s+", edit)
                if part.strip() and not re.match(r"(?i)\s*(?:and\s+)?(?:please\s+)?(?:add|also|mention|include|put\s+in|say|tell\s+them)\b", part)]
    swapped, carried = [], []
    # a weekday never replaces "this month": a replacement across time grains is a misread; drop it and read again
    crossed = [op for op in ops if op[0] == 'replace' and _grain(str(op[1])) and _grain(str(op[2]))
               and _grain(str(op[1])) != _grain(str(op[2]))
               and any(_grain(v[3]) == _grain(str(op[2])) for v in _typed(goal))]   # only when the goal has one of the new grain
    if crossed:
        ops = [op for op in ops if op not in crossed]
    if crossed or not ops or any(op[0] in ('fact', 'situation', 'ask', 'add') for op in ops) or OFF_SHAPE.search(edit):
        for part in changing:
            found = _supersedes(goal, part)
            swapped += found
            if found:
                carried.append(part.casefold())
    if swapped:
        olds = {o.casefold() for _, o, _ in swapped}
        news = [str(n).casefold() for _, _, n in swapped]
        # only the clause that carried the change goes; other added facts stay ("..., and add her flight number")
        # (a clause that only carried the change, "bump that up to thirty", "2 is no good for me, say 4", goes as well)
        ops = [op for op in ops if not (op[0] in ('fact', 'situation', 'ask', 'add') and (any(re.search(rf"\b{re.escape(n)}\b", str(op[1]).casefold())
                                                                                      for n in news + sorted(olds))
                                                                                  or any(str(op[1]).casefold().strip(' .,!') in c for c in carried)))
               and not (op[0] == 'replace' and (str(op[1]).casefold() in olds or str(op[2]).casefold() in olds
                                                or str(op[2]).casefold() in news))] + swapped
    return ops


_COPULA = r"(?:is|are|was|'s|'re|will\s+be|has\s+(?:been\s+)?(?:changed|moved)\s+to|(?:changed|moved|switched)\s+to)"
# words that put a new number in place of the task's count: "can we do 16 instead", "bump that up to thirty", "say 4"
NEW_NUMBER = (r"(?i)(?:\b(?:can|could)\s+(?:we|you|i)\s+(?:do|have|get|go\s+for|make\s+(?:it|that))|\blet'?s\s+(?:do|say|go\s+for|make\s+(?:it|that))|"
              r"\b(?:bump|put|push|take|bring|turn|knock|move)\s+(?:it|that|this|them)\s+(?:up|down|back)\s+to|\b(?:up|increase|raise|reduce|lower|drop|cut)\s+(?:it|that|this|them)\s+to|"
              r"\b(?:go|went|gone|going|come|came|coming)\s+(?:up|down)\s+to|\bmake\s+(?:it|that|this|them)|\b(?:change|changed|switch|switched|alter|update|amend|up)\s+(?:it|that|this|them|the\s+(?:order|number|booking|count))\s+to|[,;]\s*(?:say|do|try|how\s+about|what\s+about))\s+(?:\w+\s+)?$")


def _typed(text):
    """_values plus bare numbers and names that go with a noun ("room 4", "the code is 4471")."""
    found = list(_values(text))
    for m in re.finditer(rf"(?i)\b{NUM}\b(?![:.]\d)", text):
        if not any(s <= m.start() < e for _, s, e, _, _ in found):
            found.append(('num', m.start(), m.end(), m[0], ''))
    return sorted(found, key=lambda v: v[1])


_WEEKDAY = r"(?:mon|tues|wednes|thurs|fri|satur|sun)day"
_DAYPART = r"(?:morning|afternoon|evening|night|lunchtime|midday|noon)"
_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"


def _grain(value):
    """The finer kind of a time value: a weekday, a part of the day, a month, or a span ("this month", "next week")."""
    v = value.casefold()
    if re.search(rf"\b{_WEEKDAY}\b", v):
        return 'weekday'
    if re.search(rf"\b(?:this|next|last)\s+(?:week|month|year|weekend)\b", v):
        return 'span'
    if re.fullmatch(rf"(?:the\s+)?{_DAYPART}", v):
        return 'daypart'
    if re.search(rf"\b{_MONTH}\b", v):
        return 'month'
    return ''


def _near_heads(text, start, end, window=6):
    words = re.findall(r"[a-z]{3,}", text[:start].casefold())[-window:] + re.findall(r"[a-z]{3,}", text[end:].casefold())[:2]
    return {re.sub(r"s$", '', w) for w in words if w not in ('the', 'and', 'for', 'our', 'your', 'with', 'now', 'its', "it's",
                                                              'that', 'this', 'saying', 'asking', 'changed', 'moved')}


def dictionary_bases(word):
    """The word and its dictionary base forms ("picked" -> "pick")."""
    try:
        from . import dictionary
        return set(dictionary.bases(word.casefold())) | {word.casefold()}
    except Exception:
        return {word.casefold()}


def _supersedes(goal, edit):
    """("replace", old, new) for each value of the request the follow-up updates without naming the old one:
    "the door code changed to 5582" (the request said "the code for the door is 4471"), "the cake is lemon now"
    ("it's chocolate"), "Friday doesn't work any more, ask for Thursday", "only Thursday now" ("Thursday and Saturday").
    Only a value of the same kind that sits by the same noun is replaced; anything else stays a new fact."""
    edit = edit.replace('’', "'")
    g_vals, e_vals = _typed(goal), _typed(edit)
    in_goal = {v[3].casefold() for v in g_vals}
    in_edit = {v[3].casefold() for v in e_vals}
    out = []
    # "only Thursday now": a list of values of one kind narrowed to the one named
    only = re.search(r"(?i)\bonly\s+(?:on\s+)?(\S+(?:\s+\S+)?)", edit)
    if only:
        named = [v for v in e_vals if v[1] >= only.start(1) - (len(edit) - len(edit)) and v[3].casefold() in in_goal]
        if named:
            kind, val = named[0][0], named[0][3]
            lst = re.search(rf"(?i)((?:[\w:]+\s*,\s*)*[\w:]+\s+(?:and|or|&)\s+[\w:]+)", goal[next(v[1] for v in g_vals if v[3].casefold() == val.casefold()) - 0:])
            same = [v for v in g_vals if v[0] == kind]
            if lst and len(same) >= 2:
                span = lst[1]
                members = [v[3] for v in same if v[3].casefold() in span.casefold()]
                if len(members) >= 2 and val.casefold() in span.casefold():
                    return [('replace', span, val)]
    for kind, s, e, val, _ in e_vals:
        if val.casefold() in in_goal:
            continue
        off = {v[3].casefold() for v in e_vals if re.search(
            rf"(?i)\b{re.escape(v[3])}(?:'s|\s+is)?\s+(?:no\s+good|off|out|not\s+(?:good|possible|ok)|a\s+no)\b|"
            rf"\b{re.escape(v[3])}\b\s+(?:\w+\s+)?(?:doesn'?t|does\s+not|won'?t|can'?t|isn'?t|is\s+no\s+(?:longer|good)|is\s+off|is\s+out|"
            rf"no\s+longer|is\s+cancelled|got\s+cancelled)|\b(?:not|no\s+longer|instead\s+of|rather\s+than|(?:can'?t|cannot|couldn'?t|won'?t\s+be\s+able\s+to)\s+(?:do|make|manage)|"
            rf"(?:can'?t|cannot|couldn'?t)\s+(?:\w+\s+)?(?:on|at))\s+(?:on\s+|at\s+)?{re.escape(v[3])}\b", edit)}
        if val.casefold() in off:
            continue                              # the value said to be off is the old one, not the new
        # "2 is no good for me, say 4" with "at 2pm": the hour said to be off is the task's clock time; the new one keeps am/pm
        clocks = [v for v in g_vals if v[0] == 'clock' and any(re.match(rf"(?i){re.escape(w)}(?=\s*(?:am|pm|a\.m\.|p\.m\.)|$)", v[3]) for w in off)]
        if kind == 'num' and len(clocks) == 1 and _int(val) and _int(val) <= 12:
            ampm = re.search(r"(?i)\s*(?:am|pm|a\.m\.|p\.m\.)$", clocks[0][3])
            out.append(('replace', clocks[0][3], f"{_int(val)}{ampm[0] if ampm else ''}"))
            continue
        olds = [v for v in g_vals if v[0] == kind and (v[3].casefold() not in in_edit or v[3].casefold() in off)]
        if _grain(val):                           # "moved to Thursday" changes the weekday, not "this month"
            olds = [v for v in olds if _grain(v[3]) == _grain(val)] or [v for v in olds if not _grain(v[3])]
        part = next(((v, w) for v in olds for w in off if v[3].casefold() != w and re.match(rf"(?i){re.escape(w)}\b", v[3])), None)
        if part:                                  # "Saturday's no good, ask for Sunday" with "Saturday morning": the day changes
            out.append(('replace', v[3][:len(part[1])] if (v := part[0]) else part[1], val))
            continue
        if kind == 'count' and not olds and re.search(r"(?i)\b(?:people|persons?|guests?|adults?|of\s+us)$", val):
            kind, val = 'num', re.match(r"\S+", val)[0]          # "8 people" against "a table for 6"
            olds = [v for v in g_vals if v[0] == kind and v[3].casefold() not in in_edit]
        if kind == 'num' and not olds and re.search(NEW_NUMBER, edit[:s]):
            counts = [v for v in g_vals if v[0] == 'count' and v[3].casefold() not in in_edit]
            if len(counts) == 1:
                # "numbers have gone up to 46" for "40 guests": the task's one count, its unit kept
                unit = re.sub(r"^\S+", '', counts[0][3])
                new = str(_int(val)) if counts[0][3][:1].isdigit() and _int(val) else val
                out.append(('replace', counts[0][3], f"{new}{unit}"))
                continue
        if kind == 'count' and len(olds) == 1 and not re.search(rf"(?i)\b{re.escape(olds[0][3])}\b", edit):
            def unit_of(v):
                return re.sub(r"(?i)s$", '', v.split()[-1].casefold())
            if unit_of(val) == unit_of(olds[0][3]) and not re.search(r"(?i)\b(?:add|another|extra|more\s+than|plus|also)\b", edit):
                out.append(('replace', olds[0][3], val))   # "4 nights" for "2 nights": the same quantity, restated
                continue
        if kind == 'num' and (re.match(r"(?i)\s*(?:make\s+it|change\s+it\s+to|we'?re|we\s+are|there'?(?:s|re|ll\s+be)|it'?s|now)\s+(?:now\s+)?(?:\w+\s+)?$", edit[:s])
                              or re.search(NEW_NUMBER, edit[:s])):
            people = [v for v in olds if re.match(r"(?i)\s*(?:people|of\s+us|guests?|adults?|persons?)?\b", goal[v[2]:])
                      and re.search(r"(?i)\b(?:for|of|party\s+of|table\s+for|group\s+of)\s+$", goal[:v[1]])]
            if len(people) != 1 and re.search(NEW_NUMBER, edit[:s]) and len(olds) == 1:
                people = olds                     # "bump that up to thirty" for "20 cupcakes": the task's one count
            if len(people) == 1:
                new = val
                if people[0][3].isdigit() and not val.isdigit() and _int(val):
                    new = str(_int(val))          # the task wrote "20": the new count is written the same way
                out.append(('replace', people[0][3], new))    # "make it eight" for "a table for six"
                continue
        if not olds:
            continue
        # the follow-up names the old value as off ("Friday doesn't work any more"): that one
        named = [v for v in olds if re.search(rf"(?i)\b{re.escape(v[3])}\b", edit)]
        if named:
            pick = named[0]
        else:
            heads = _near_heads(edit, s, e)
            scored = [(len(heads & _near_heads(goal, v[1], v[2])), v) for v in olds]
            scored = [x for x in scored if x[0] > 0] or ([] if kind == 'num' or len(olds) > 1 else [(0, olds[0])])
            if not scored or (kind == 'num' and not re.search(rf"(?i)\b{_COPULA}\s+(?:now\s+)?{re.escape(val)}|\b[a-z]+\s+{re.escape(val)}\b", edit)):
                continue
            if kind not in ('num',) and not re.search(r"(?i)\b(?:now|instead|actually|changed|moved|switched|make\s+it|rather|any\s+more|anymore)\b", edit) \
                    and not any(x[0] > 0 for x in scored):
                continue                      # "Wednesday morning is good for an engineer to visit": a new fact, not a fix
            pick = max(scored, key=lambda x: x[0])[1]
        out.append(('replace', pick[3], val))
    if out:
        return out
    # a new place for the same event: "the leisure centre fell through, it's at the village hall now", "it's moved to the
    # Red Lion", "X is closed so we'll go to the Thai place", "change the venue to the community hall"
    np_ = (r"(?P<np>(?:the|my|our|(?-i:[A-Z])[\w-]+['’]s)\s+[^,.;!?]+?|(?-i:[A-Z])[\w-]+['’]s|"
           r"(?!(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday|January|February|March|April|May|June|July|August|"
           r"September|October|November|December|Christmas|Easter|Then|Now|Instead)\b)(?-i:[A-Z])[\w'’-]+(?:\s+(?-i:[A-Z])[\w'’-]+)*)")
    stop = r"\s*(?:\bnow\b|\binstead\b|\bthat\s+(?:day|night|week)\b|\b(?:because|as|since|so|if|for)\b|[,.;!?]|$)"
    place = re.search(r"(?i)\b(?:it'?s|it\s+is|it'?ll\s+be|we'?re|we\s+are|they'?re|now|moved|changed|switched|(?:will|'ll|is|are)\s+be(?:ing)?|"
                      r"(?:meeting|starting|finishing|going|held|happening|taking\s+place|being\s+held|meet|start|leaving|leave|departing|depart|"
                      r"setting\s+off|set\s+off|setting\s+out|heading\s+off|meeting\s+up|meet\s+up))\s+(?:(?:actually|really|definitely|in\s+fact)\s+)?(?:now\s+|been\s+moved\s+|moved\s+|"
                      r"(?:meeting|starting|finishing|going|held|happening|taking\s+place|being\s+held|meet|start)\s+)?(?:to\s+|from\s+)?(?P<prep>at|in|from)\s+"
                      + np_ + stop, edit)
    moving = re.search(r"(?i)\b(?:moved|moving|move|changed|change|switched|switch|relocated|swapped|go|going|head(?:ing)?)\s+(?:it\s+|things\s+|"
                       r"(?:the|her|his|their|your|our|my)\s+(?!(?:venue|place|location|meeting|meet(?:ing)?|spot|start)\b)[a-z]+\s+(?=to\b)|"
                       r"(?:the\s+)?(?:venue|place|location|meeting\s+point|meet(?:ing)?\s+point|spot|start)\s+)?(?:over\s+|back\s+)?to\s+" + np_ + stop, edit)
    said_move = re.search(r"(?i)\b(?:now|instead|actually|in\s+fact|moved|move|changed|change|switched|switch|relocated|fell\s+through|cancelled|closed|shut|"
                          r"not\s+available|booked\s+up|fully\s+booked|no\s+longer)\b", edit)
    # "we'll use the Old Bakery instead", "we've booked the Crown now": any verb, the place it now acts on, and "instead"
    acted = re.search(r"(?i)\b(?!(?:send|address|write|email|text|message)\b)[a-z]+\s+(?:it\s+|them\s+)?(?:(?P<prep>at|in|from|to)\s+)?"
                      r"(?P<np>(?:the|my|our|(?-i:[A-Z])[\w-]+['’]s)\s+[^,.;!?]+?|mine|ours|yours|(?:my|our)\s+(?:place|house|flat))\s+(?:instead|now)\b", edit)
    # "actually pick me up from the cinema car park" for "I'll get picked up outside the station": the request's own
    # verb said again with a new place replaces the old place
    echoed = re.search(r"(?i)^\s*(?:(?:actually|no|sorry|oh|wait)[,\s]+)*(?:can\s+you\s+|could\s+you\s+|please\s+)?(?P<v>[a-z]{3,})\s+"
                       r"(?:me|us|them|him|her|it)\s+(?:up\s+|off\s+)?(?P<prep>at|in|from|outside|by)\s+" + np_ + stop, edit)
    if echoed and not (place or moving or acted):
        stems = {b[:4] for b in dictionary_bases(echoed['v'])}
        if any(w[:4] in stems for w in re.findall(r"[a-z]{3,}", goal.casefold())):
            place, said_move = echoed, True
    place = place or moving or acted
    if place and said_move:
        spots = [g for g in re.finditer(r"\b(?P<gprep>(?i:at|in|from|outside|inside|by|near|behind|opposite|on|to))\s+(?P<np>(?i:the|my|our|(?-i:[A-Z])[\w-]+['’]s)\s+"
                                         r"(?-i:[A-Z])[\w'’-]+\s+(?:and|&)\s+(?-i:[A-Z])[\w'’-]+|"
                                         # "room 4 of the library": a numbered part of a place goes with the place
                                         r"(?-i:[a-z])[a-z]+\s+\d+[a-z]?\s+of\s+(?i:the|my|our)\s+[\w'’-]+(?:\s+(?-i:[A-Z])[\w'’-]+)?|(?i:the|my|our|(?-i:[A-Z])[\w-]+['’]s)\s+"
                                         r"(?:(?!(?i:on|at|from|for|by|with|and|until|till|to)\b)[\w'’-]+\s+){0,3}?(?!(?i:on|at|from|for|by|with|and|until|till|to)\b)[\w'’-]+?|"
                                         r"(?-i:[A-Z])[\w-]+['’]s|(?-i:[A-Z])[\w'’-]+(?:\s+(?-i:[A-Z])[\w'’-]+)*)"
                                         r"(?=\s+(?i:on|from|at|for|this|next|tomorrow|tonight|by|with|and|until|till|to|after|before|around|about|between|when|while|once)\b|\s*[,.;!?]|$)", goal)
                 if g['np'].casefold() != place['np'].casefold()
                 # "to" leads to a place only after a verb of getting there: "come to the main office", not "an email to the team"
                 and (g['gprep'].casefold() != 'to' or re.search(r"(?i)\b(?:come|coming|go|going|head|heading|get|report|walk|drive|"
                                                                  r"bring\s+\w+|meet\s+\w+)\s+$", goal[:g.start()]))
                 and not re.match(r"(?i)(?:the\s+)?(?:morning|afternoon|evening|moment|end|start|weekend|week|month)\b", g['np'])
                 and not re.match(r"(?i)(?:the\s+)?\d", g['np'])           # "on the 20th": a date, not a place
                 and not re.fullmatch(r"(?i)(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|january|february|march|april|may|june|july|"
                                      r"august|september|october|november|december)s?", g['np'])]
        # "the main office on the second floor": the part after the place says where in it, it is not a place of its own
        spots = [g for g in spots if not any(h is not g and h.end() < g.start() and not goal[h.end():g.start()].strip() for h in spots)]
        named = [g for g in spots if re.search(rf"(?i)\b{re.escape(g['np'].split()[-1])}", edit)]
        pick = named[0] if named else (spots[0] if len(spots) == 1 else None)
        if pick:
            new = place['np'].strip()
            # the old place's own "on the second floor" goes with it when the new place says where it is too
            where = re.match(r"\s+(?:on|in)\s+the\s+[^,.;!?]+?(?=\s+(?:at|on|by|from|for|this|next|tomorrow|tonight|after|before)\b|\s*[,.;!?]|$)",
                             goal[pick.end():])
            if where and re.search(r"(?i)\s(?:on|in)\s+the\s", new) and not re.match(r"(?i)\s+(?:on|in)\s+the\s+\d", where[0]):
                old_np = pick['np'] + where[0]
                if pick['gprep'].casefold() in ('at', 'in', 'from', 'to'):
                    return [('replace', old_np, new)]
            if pick['gprep'].casefold() not in ('at', 'in', 'from'):
                # "outside the cinema" -> "at the cafe next door": the old preposition belonged to the old place
                prep = (place.groupdict().get('prep') or 'at').casefold()
                return [('replace', f"{pick['gprep']} {pick['np']}", f"{'at' if prep == 'to' else prep} {new}")]
            return [('replace', pick['np'], new)]
    # a word value restated for the same thing: "the cake is lemon now" / "...and it's chocolate"
    m = re.match(rf"(?i)\s*(?:the|our|my|your)?\s*([a-z]+(?:\s+[a-z]+)?)\s+{_COPULA}\s+(?:now\s+|actually\s+)?([a-z][\w'-]*(?:\s+(?!now\b|instead\b)[a-z][\w'-]*)?)(?:\s+now|\s+instead)?[\s.!]*$", edit)
    if m:
        head = m[1].split()[-1].casefold()
        new = m[2]
        g = re.search(rf"(?i)\b{re.escape(head)}s?\b(?P<mid>[^.?!;]{{0,40}}?)\b(?:is|are|it'?s|they'?re|was)\s+(?P<old>[a-z][\w'-]*)", goal)
        if g and g['old'].casefold() != new.casefold() and g['old'].casefold() not in ('a', 'an', 'the', 'not', 'very', 'really', 'going', 'on', 'at', 'in'):
            return [('replace', g['old'], new)]
    return []


_TURNED_DOWN = re.compile(r"(?i)\b(\w+(?:\s+(?:morning|afternoon|evening|night))?)(?:'s|\s+is|\s+isn'?t)\s+(?:no\s+good|out|bad|not\s+good|"
                          r"not\s+(?:possible|ok|okay)|a\s+no|tricky|difficult|awkward|impossible)\b|"
                          r"\b(?:can'?t|cannot|can\s+no\s+longer)\s+(?:do|make)\s+(\w+(?:\s+(?:morning|afternoon|evening|night))?)\b|"
                          r"\b(\w+)\s+(?:doesn'?t|won'?t)\s+work\b")


def _read_edit_core(goal, edit):
    """The typed edits in one follow-up turn."""
    ops = []
    text = edit.strip()
    back = _BACK_TO.match(text)
    if back and text[back.end():].strip():
        text = text[back.end():].strip()        # "ok back to the message, make it Tuesdays": the edit is what follows
    low = text.casefold().replace('’', "'")
    used = []                                   # spans of the edit already read

    # a correction names the fact it changes ("Priya Shah, not Patel"); read it against the task's facts first
    fixed, spans = _correction(goal, text)
    if fixed:
        body = DISCOURSE.sub('', text).strip()
        offset = len(text) - len(text.lstrip()) + (len(text.strip()) - len(body))
        ops.extend(fixed)
        used.extend((s + offset, e + offset) for s, e in spans)
    # who it goes to: "send it to my TA Jordan instead", "it's for my manager Priya", "make it to Mr. Chen instead"
    if kind_of(goal) == 'draft':
        np_ = (r"(?P<np>(?:(?:my|our|the)\s+(?:[A-Za-z]+\s+){0,2}?[A-Za-z]+(?:,?\s+(?-i:[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?))?)|"
               r"(?-i:(?:Mr|Mrs|Ms|Miss|Dr|Prof)\.?\s+[A-Z][a-z]+|[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?))")
        for m in re.finditer(rf"(?i)\b(?:(?:send|address|write|make|change|switch|direct|redo)\s+(?:it|this|that|the\s+(?:message|email|note|text))?\s*(?:to|for)|"
                             rf"it'?s\s+(?:actually\s+|really\s+)?(?:for|to|going\s+to)|(?:to|for))\s+{np_}(?P<instead>\s+instead)?\b", text):
            lead = m[0].split()[0].casefold()
            if lead in ('to', 'for') and re.search(r"(?i)\b(?:go|going|went|head|heading|move|moved|moving|switch|switched|change|changed|"
                                                    r"relocate|relocated|walk|drive|travel|come|coming)\s+(?:\w+\s+)?$", text[:m.start()]):
                continue                        # "let's go to the Bell instead": where to go, not who it is for
            if lead in ('to', 'for') and not m['instead']:
                continue
            who = m['np'].strip()
            if re.match(rf"(?i)(?:{DAY}|tomorrow|today|tonight|next|this|the\s+\d|january|february|march|april|may|june|july|august|"
                        r"september|october|november|december|be|sound|more|less|a\b|an\b)", who) or any(s0 <= m.start() < e0 for s0, e0 in used):
                continue
            if not re.search(r"[A-Z]", who) and not re.search(rf"(?i)\b{PERSON_ROLE}\b", who):
                continue                          # "for the weekend", "to the point": not a person
            ops.append(('recipient', who))
            used.append(m.span())
    # "still leaving at 8": a value said to stay is not an edit
    for m in re.finditer(r"(?i)\b(?:still|same|unchanged|as before|keep(?:ing)?)\b[^.,;!?]{0,25}", text):
        used.append(m.span())

    # length, level, signer, tone, examples, removals, additions
    words = re.search(rf"(?i)\b(?:under|below|less than|fewer than|at most|max(?:imum)?|no more than|within|in)\s+({NUM})\s+words?\b", text)
    sentences = re.search(rf"(?i)\b(?:in|to|into|at most|max(?:imum)?|no more than|just|only)?\s*({NUM}|a couple of|a few|one or two|two or three)\s+(sentences?|lines?)\b", text)
    if words:
        ops.append(('max_words', _int(words[1])))
        used.append(words.span())
    elif sentences and not re.search(r"(?i)\bevery\b", text):
        ops.append(('max_sentences', _int(sentences[1])))
        used.append(sentences.span())
    if re.search(r"(?i)\b(?:shorter|more concise|briefer|cut it down|trim it|too long|short version|in short|tl;?dr|briefly|keep it (?:short|brief)|"
                 r"(?:one|two|1|2) lines?)\b", text):
        ops.append(('shorter', True))
    level = re.search(rf"(?i)\b(?:simpler|simplify|more simply|in simple (?:terms|words)|in plain (?:english|words)|like i'?m (?:{NUM}|a kid|a child)|"
                      rf"(?:for|to) (?:a |an )?(?:{NUM})[- ]year[- ]olds?|(?:a |an )?(?:{NUM})[- ]year[- ]olds? (?:would|could|can|will)|"
                      r"for (?:kids|children|a child|a kid|a beginner|beginners)|so a (?:kid|child) (?:would|could|can))\b", text)
    if level:
        ops.append(('simple', True))
        used.append(level.span())
    sign = re.search(r"(?i)\bsign(?:\s+it|\s+off)?\s+(?:from|as|with|by)\s+(.+?)\s*[.!]?\s*$", text) or \
        re.search(r"\b(?i:sign(?:ed)?(?:\s+it|\s+off)?)\s+((?:Mr|Mrs|Ms|Miss|Dr)?\.?\s*[A-Z][\w'-]+(?:\s+[A-Z][\w'-]+)?(?:,?\s+(?i:in|from|at)\s+[\w\s]+?)?)\s*[.!]?\s*$", text)
    if sign:
        ops.append(('signer', sign[1].strip()))
        used.append(sign.span())
    opposite = {'formal': 'casual', 'professional': 'casual', 'polite': 'casual', 'casual': 'formal', 'informal': 'formal',
                'friendly': 'formal', 'friendlier': 'formal', 'apologetic': 'firm', 'sorry': 'firm', 'firm': 'friendly', 'direct': 'friendly'}
    if re.search(r"(?i)\b(?:tone it down|tone down|calm(?:er)? it down|less (?:angry|harsh|aggressive|rude|blunt)|calmer|"
                 r"(?:don'?t|do not) want (?:it )?to sound (?:angry|rude|harsh|aggressive|upset|mad))\b", text):
        ops.append(('tone', 'polite'))
    for tm in re.finditer(rf"(?i)\b(?:(?:make|keep)\s+it\s+)?(?:(less|not so|not as)|more|a bit|a little|bit|make it|sound|be)\s+(?:more\s+)?({TONE_WORDS})\b"
                          rf"(?:\s+and\s+(?:a\s+(?:bit|little)\s+|more\s+)?({TONE_WORDS})\b)?", text):
        less, t = tm[1], tm[2]
        ops.append(('tone', opposite.get(t.casefold(), 'friendly') if less else t.casefold()))
        if tm[3]:
            ops.append(('tone', tm[3].casefold()))
        used.append(tm.span())
    example = re.search(r"(?i)\b(?:give|show)(?:\s+me)?\s+(?:an?|another|one)\s+(?:worked\s+)?example\s*(?:with|about|of|using|for|on)?\s*(.*?)\s*[.!?]?\s*$|"
                        r"\b(?:with|using)\s+(?:an?\s+)?example\s+(?:about|of|from|with|using|for)\s+(.*?)\s*[.!?]?\s*$|"
                        r"^\s*(?:show|do|work out|try)\s+(?:me\s+)?(?:it\s+)?(?:with|for)?\s*(.*?\d.*?)\s*[.!?]?\s*$", text)
    if example and kind_of(goal) in ('explain', 'plan', None) or (example and goal and kind_of(goal) == 'explain'):
        ops.append(('example', next(g for g in example.groups() if g is not None)))
        used.append(example.span())
    shape = re.search(r"(?i)\b(?:check-?list|tick (?:off|box)|numbered (?:steps|list)|(?:into|as|in)\s+(?:a\s+)?(?:list of\s+)?steps|step[- ]by[- ]step|"
                      r"bullet(?:ed)? (?:points|list)|as a list|into a list|a table|as a table|break (?:it|that|this) (?:down|into))\b", text)
    if shape:
        ops.append(('format', 'checklist' if re.search(r"(?i)check-?list|tick", shape[0]) else 'steps'))
        used.append(shape.span())
    if re.search(r"(?i)\b(?:skip|no|not\s+on|except|without|free|off|leave\s+out|take\s+off)\s+(?:the\s+)?(?:weekends?|weekend\s+days|saturdays?\s+and\s+sundays?)\b|"
                 r"\bweekends?\s+(?:off|free)\b", text) and kind_of(goal) == 'plan' and re.search(rf"(?i)\b{NUM}\s+days?\b|\b{NUM}-day\b", goal):
        ops.append(('weekdays', True))            # a day-count plan laid on the calendar from today, weekends left free
        used.append((0, len(text)))
    days = re.search(rf"(?i)\b(?:just\s+|only\s+)?(?:weeknights|weekdays|week days|work days)\b|\b({DAY})\s+(?:to|through|thru|-|until)\s+({DAY})\b", text)
    if days:
        names = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
        a, b = (names.index(days[1].title()), names.index(days[2].title())) if days[1] else (0, 4)
        ops.append(('days', names[a:b + 1]))
        used.append(days.span())
    for m in re.finditer(r"(?i)\b(?:include|with|add|have|use)\s+((?:some\s+)?[a-z]+(?:\s+[a-z]+)?)\s+(?:at least|once|twice|two|three|every|each)\b[^.,;!?]*", text):
        if not any(s0 <= m.start() < e0 for s0, e0 in used):
            ops.append(('include', m[1].strip(), m[0].strip()))
            used.append(m.span())
    for m in re.finditer(r"(?i)\b(?:allergic to|can'?t (?:eat|have)|no|none of the|without|avoid(?:ing)?|doesn'?t eat|don'?t eat|hates?)\s+"
                         r"([a-z]+(?:\s+[a-z]+)?(?:(?:\s*,\s*|\s+(?:or|and|nor)\s+)(?!(?:one|some|all|both|we|i|he|she|they)\b)[a-z]+(?:\s+[a-z]+)?){0,3})"
                         r"(?=\s*(?:[,.;!?]|\bso\b|\bplease\b|$))", text):
        if re.search(r"(?i)\b(?:have|has|got|own)\s+no\s*$|\b(?:there'?s|there\s+is|with)\s+no\s*$", text[max(0, m.start() - 12):m.start() + 3]):
            continue                              # "we have no car": a resource the plan must work without, a fact, not food
        if not any(s0 <= m.start() < e0 for s0, e0 in used) and kind_of(goal) == 'plan':
            for item in re.split(r"\s*,\s*|\s+(?:or|and|nor)\s+", m[1].strip()):   # "pork or beef": each one is out
                if item:
                    ops.append(('exclude', item))
            used.append(m.span())
    for m in re.finditer(r"(?i)\b(?:take|leave|cut|drop|remove|delete|skip|lose|get rid of)\s+(?:out\s+|off\s+)?(?!(?:it|this|that)\s+(?:to|down|back)\b)"
                         r"(?!(?:about|around|only|just|a|an)\s+(?:\d|one|two|three|four|five|few|couple|hour|minute))"
                         r"((?:my|the|that|our|this|your)\s+)?([\w' -]+?)(?:\s+(?:out|off))?(?:\s+(?:bit|part|line|sentence|thing|mention))?(?=\s*(?:[,.;!?]|\band\b|$))", text):
        if any(s0 <= m.start() < e0 for s0, e0 in used) or (re.match(r"(?i)(?:take|leave)\b", m[0]) and not re.search(r"(?i)\b(?:out|off)\b", m[0])):
            continue                              # "take my number out" removes; "take the bus" does not
        if re.match(r"(?i)(?:me|us|him|her|them|you)\s+(?:off\s+)?(?:at|by|outside|near|in|on)\b", m[2].strip()):
            continue                              # "drop me at the library": a person taken somewhere, not a line removed
        what = re.sub(r"(?i)\s+(?:bit|part|line|sentence|thing)$", '', m[2].strip())
        kind = VALUE_NOUNS.get(what.casefold())
        ops.append(('remove_value', kind) if kind else ('remove', what))
        used.append(m.span())
    for m in re.finditer(r"(?i)\b(?:don'?t|do not|no need to|never)\s+(?:mention|say|include|bring up|talk about)\s+(?:that\s+|the\s+|my\s+)?(.+?)\s*(?=[.;!?]|$)", text):
        ops.append(('remove', m[1].strip()))
        used.append(m.span())
    for m in re.finditer(r"(?i)\b(?:also\s+)?(?:mention|add|include|say|note|tell (?:them|him|her)|let (?:them|him|her) know|put)\s+(?:that\s+)?"
                         r"(.+?)\s*(?=[.;!?]|$|,?\s+and\s+(?:sign|make|take|remove|drop)\b)", text):
        back = re.fullmatch(r"(?i)(?:(?:that|it|this)\s+)?in(?:\s+there|\s+too)?", m[1].strip()) and re.search(r"(?i)\b(?:that|it|this)\s+in\b", m[0])
        if re.match(r"(?i)put\b", m[0].strip()) and not back:
            continue                              # "put that in" points back; "put the kettle on" is not an edit
        if back:
            other = DISCOURSE.sub('', text[:m.start()] + ' ' + text[m.end():]).strip(' ,;.!-')
            if other:
                ops.append(('add', other))
                used.append((0, len(text)))
            continue
        if any(s0 <= m.start() < e0 for s0, e0 in used) or re.match(r"(?i)(?:don'?t|do not|no need to|never)\s+$", text[max(0, m.start() - 8):m.start()]):
            continue
        if re.fullmatch(r"(?i)(?:that|it|this|those|them)(?:\s+(?:too|as\s+well|also|in\s+too|in))?", m[1].strip()) or \
                (re.fullmatch(r"(?i)too|as\s+well|also", m[1].strip()) and re.search(r"(?i)\b(?:that|it|this)\s+(?:too|as\s+well|also)\b", m[0])):
            # "she loves gardening, mention that": what to mention is the rest of the turn
            other = DISCOURSE.sub('', (text[:m.start()] + ' ' + text[m.end():])).strip(' ,;.!-')
            if other and not any(s0 <= m.start() < e0 for s0, e0 in used):
                ops.append(('add', other))
                used.append((0, len(text)))
            continue
        if not re.match(r"(?i)(?:an?\s+)?(?:example|sentence|line)\b", m[1]):
            ops.append(('add', m[1].strip()))
            used.append(m.span())
    for m in re.finditer(r"(?i)\b(my|our)\s+([a-z]+)\s+(?:is|'s)\s+(?:called|named)\s+((?-i:[A-Z][a-z]+))\b", text):
        ops.append(('alias', f"{m[1].lower()} {m[2].lower()}", m[3]))   # "my son is called Leo": a person the message names
        used.append(m.span())
    for m in re.finditer(r"(?i)\b(?:his|her|their|my)(?:\s+\w+['’]s)?\s+name\s+is\s+((?-i:(?:Mr|Mrs|Ms|Miss|Dr|Prof)\.?\s+)?(?-i:[A-Z][a-z]+)(?:\s+(?-i:[A-Z][a-z]+))?)", text):
        if any(s0 <= m.start() < e0 for s0, e0 in used):
            continue                              # already read as a correction of a name in the task
        ops.append(('add', m[0]))
        used.append(m.span())
    for m in re.finditer(r"(?i)\b(?:also\s+)?ask\s+(?:them|him|her|you)?\s*((?:if|whether|when|what|where|who|how|for|about|to)\b.+?)\s*(?=[.;!?]|$)", text):
        ops.append(('ask', m[1].strip()))
        used.append(m.span())
    for m in re.finditer(r"(?i)\b(?:suggest|propose|offer)\s+(.+?)\s*(?=[.;!?]|$)", text):
        ops.append(('suggest', m[1].strip()))
        used.append(m.span())

    # "swap thursday for something quick": one day of the plan gets something else
    for m in re.finditer(rf"(?i)\b(?:swap|change|replace|switch)\s+(?:out\s+)?(?:the\s+)?({DAY})(?:['’]s\s+\w+|\s+(?:dinner|lunch|meal|one|session|day|night))?"
                         rf"\s+(?:for|with|to|into)\s+(.+?)(?=[,.;!?]|$)", text):
        ops.append(('swap', m[1].title(), m[2].strip()))
        used.append(m.span())

    # "actually make that Tuesdays and Fridays": a list of days replaces the task's list of days as one fact
    day_list = rf"(?:{DAY})s?(?:\s*(?:,|and|or|&)\s*(?:{DAY})s?)*"
    new_days = re.search(rf"(?i)\b{day_list}", text)
    down = [m for m in _TURNED_DOWN.finditer(text) if re.search(DAY, next(g for g in m.groups() if g), re.I)]
    if down:
        new_days = None                          # "can't do Monday, Thursday instead": one day for another, read below
    if new_days and kind_of(goal) in ('plan', 'draft') and re.search(r"(?i)\b(?:actually|instead|make\s+(?:that|it|them)|change|switch|now|rather|not)\b", text):
        old_days = [m for m in re.finditer(rf"(?i)\b{day_list}", goal) if len(re.findall(DAY, m[0], re.I)) >= 1]
        if old_days and old_days[-1][0].casefold() != new_days[0].casefold() and \
                (len(re.findall(DAY, new_days[0], re.I)) > 1 or len(re.findall(DAY, old_days[-1][0], re.I)) > 1):
            ops.append(('replace', old_days[-1][0], new_days[0]))
            used.append(new_days.span())
    # typed values: a value of the same kind in the goal is replaced
    rest = text
    for s, e in used:
        rest = rest[:s] + ' ' * (e - s) + rest[e:]
    # a value turned down ("Monday's no good", "can't do Monday") names the old one, not the new one
    for m in _TURNED_DOWN.finditer(rest):
        g = next(i for i in (1, 2, 3) if m[i])
        if _values(m[g]):
            rest = rest[:m.start(g)] + ' ' * (m.end(g) - m.start(g)) + rest[m.end(g):]
    goal_values = _values(goal)
    edit_values = _values(rest)
    # a value replaces one in the task only when the turn corrects it ("actually Monday", "make it 3pm", "Thursday
    # instead", "the 6th not the 4th", or the value said on its own); "Thursday afternoon works for a plumber" adds a fact
    bare = DISCOURSE.sub('', rest).strip(' .!,')
    correcting = bool(re.match(r"(?i)\s*(?:actually|oops|sorry|wait|no\b|nope|correction|my (?:bad|mistake))", text)) or bool(re.search(
        r"(?i)\b(?:instead|not|change[ds]?|move[ds]?|moving|switch(?:ed)?|make\s+(?:it|that|them)|now|rather|should\s+(?:be|say)|update[ds]?|"
        r"wrong|mean[t]?|push(?:ed)?|bring\s+(?:it\s+)?forward|earlier|later|swap|from\s+\S+\s+to|shift(?:ed)?|only|just|more like|"
        r"it'?s\s+(?:on|at|now|actually|really)|it\s+is\s+(?:on|at))\b", rest)) or len(bare.split()) <= 4 or \
        any(v[4] and v[4] in {g[4] for g in goal_values if g[0] == v[0]} for v in edit_values)
    # "make it 15 books" for "10 books", "make it 10 people" for "8 friends": a count of the same thing, whatever the noun
    if correcting:
        people = r"(?:people|persons?|guests?|friends?|adults?|kids|children|of\s+us)"
        for m in re.finditer(rf"(?i)\b(\d+|{NUM})\s+([a-z]+(?:\s+of\s+us)?)\b", rest):
            noun = m[2].casefold()
            if len(noun) < 3 or noun in ('the', 'and', 'for', 'per', 'each', 'every', 'more', 'less', 'times') or \
                    re.match(r"[,.\d]", rest[m.start() - 1:m.start()] or ' ') or re.match(r"[$£€]", rest[max(0, m.start() - 1):m.start()] or ' '):
                continue                          # "a month", "$350": not a count of things
            if re.fullmatch(UNITS[3:-1], noun) and not re.fullmatch(people, noun):
                continue                          # a length or a time: the typed values below read it
            same = re.escape(noun.rstrip('s'))
            pat = rf"(?i)\b(\d+|{NUM})\s+(?:{same}s?|{people})\b" if re.fullmatch(people, noun) else rf"(?i)(?<![\d,.$£€])\b(\d+|{NUM})\s+(?:[a-z]{{3,}}\s+){{0,2}}?{same}s?\b"
            old_m = re.search(pat, goal)
            if old_m and old_m[1].casefold() != m[1].casefold():
                ops.append(('replace', old_m[0], f"{m[1]} {old_m[0].split(None, 1)[1]}"))
                used.append(m.span())
                edit_values = [v for v in edit_values if not (v[1] < m.end() and v[2] > m.start())]
    if edit_values and not correcting and _plain_fact(DISCOURSE.sub('', text)) and kind_of(goal) in ('draft', 'plan'):
        edit_values = []
        ops.append(('fact', DISCOURSE.sub('', rest).strip(' .!,')))
    for kind, s, e, value, anchor in edit_values:
        # "the 5th to the 12th" for "the 3rd to the 10th": as many values of a kind as the goal has, matched in order
        mine = [v for v in edit_values if v[0] == kind]
        theirs = [v for v in goal_values if v[0] == kind]
        if len(mine) == len(theirs) > 1 and kind in ('daytime', 'clock', 'money'):
            old = theirs[[v[1] for v in mine].index(s)][3]
            if old.casefold() != value.casefold():
                ops.append(('replace', old, value))
            continue
        if kind == 'count' and _unit(value) in ('word', 'sentence', 'line', 'year') and \
                not (_unit(value) == 'year' and any(v[0] == 'count' and _unit(v[3]) == 'year' and not re.match(r"(?i)\S+[- ]years?[- ]old", goal[v[1]:v[2] + 5]) for v in goal_values)):
            continue                              # "a 10 year old": an age, unless the task already has a length in years
        if kind == 'daytime' and re.search(r"(?i)\b(?:out|away|busy|working|at work|not (?:home|around|free|available|in)|can'?t|cannot|off|"
                                           r"eat(?:ing)? out|got (?:plans|something)|have (?:plans|something on))\b[^.?!,]{0,20}$", rest[:s]) \
                and not re.search(r"(?i)\b(?:instead|make it|move|change|actually)\b", rest):
            if not any(op[0] in ('fact', 'situation') for op in ops):
                ops.append(('fact', _clause_around(rest, s, e)))
            continue                              # "we're out on Wednesday": a day taken, not a new date for the task
        # a length of time is one fact whatever its unit: "90 minutes now" replaces "3 hours"
        family = lambda u: 'clocktime' if u in ('hour', 'minute', 'min') else 'people' if u in PEOPLE_UNITS else u
        same = [v for v in goal_values if v[0] == kind and (kind != 'count' or family(_unit(v[3])) == family(_unit(value)))]
        # a fact keeps its role: "$200 a month" is a rate, not the $1200 target; "wake at 6:30" is the start, not the end
        role = _role(rest, s, e, kind)
        verb = _money_verb(rest[:s]) if kind == 'money' else None
        if kind == 'money' and not verb and re.match(r"(?i)[^.;]{0,25}?\b(?:now|these\s+days|at\s+the\s+moment|currently)\b", rest[e:]):
            verb = 'spend'                            # "it's $210 now": what it is at present, the spending
        approx = r"(?i)\b(?:about|around|roughly|approximately|nearly|almost|over|closer\s+to|more\s+like|nearer)\s*$"
        if kind == 'money' and not verb and re.search(approx, rest[:s]):
            guessed = [v for v in same if re.search(approx, goal[:v[1]])]
            if len(guessed) == 1:
                same, role = guessed, ''          # "it's closer to $220": it corrects the amount that was a guess ("about $180")
        by_verb = [v for v in same if verb and _money_verb(goal[:v[1]]) == verb]
        if by_verb and role == 'rate':
            by_verb = [v for v in by_verb if _role(goal, v[1], v[2], kind) == 'rate']    # "$100 a month" is never the $1,200 target
        if by_verb:
            same, role = by_verb, ''                  # "we spend $700 now": the amount spent, whatever its wording
        if role and same:
            fits = [v for v in same if _role(goal, v[1], v[2], kind) in (role, '') ]
            if kind == 'money':
                fits = [v for v in same if _role(goal, v[1], v[2], kind) == role]
                verb = _money_verb(rest[:s])
                if verb and len(fits) > 1:
                    fits = [v for v in fits if _money_verb(goal[:v[1]]) == verb] or fits
            if not fits:
                ops.append(('fact', _clause_around(rest, s, e)))
                continue
            same = fits
        if not same and kind == 'daytime':
            same = [v for v in goal_values if v[0] == 'daytime']
        if len(same) > 1 and kind == 'clock':
            # "make it end at 5pm" changes the end of "from 2pm to 4pm"; "starting at 6" the start
            edit_end = re.search(rf"(?i)\b{END_WORDS}\b[^.?!]{{0,15}}$", rest[:s]) or re.search(rf"(?i)\b{END_WORDS}\b", rest)
            edit_start = re.search(rf"(?i)\b{START_WORDS}\b", rest)
            ends = [v for v in same if re.search(rf"(?i)\b(?:{END_WORDS}|to)\b[^.?!,]{{0,12}}$", goal[:v[1]])]
            starts = [v for v in same if re.search(rf"(?i)\b{START_WORDS}\b[^.?!,]{{0,12}}$", goal[:v[1]])]
            if edit_end and not edit_start:
                same = ends[-1:] or same[-1:]
            elif edit_start and not edit_end:
                same = starts[:1] or same[:1]
        if len(same) > 1:
            # "a 3-day trip ... one day trip": a singular unit followed by a noun names a thing ("day trip"), not a length
            lengths = [v for v in same if not re.match(rf"(?i){NUM} {UNITS[3:-1]}\s+[a-z]", goal[v[1]:v[2] + 12])
                       or not re.match(r"(?i)\S+ \w+?(?<!s)\s+[a-z]", goal[v[1]:v[2] + 12])]
            same = [v for v in lengths if v[4] == anchor] or lengths[:1] or same[:1]
        if same:
            ops.append(('replace', same[0][3], _same_form(same[0][3], value)))
        elif kind_of(goal) == 'draft':
            if not any(op[0] == 'fact' for op in ops) and _plain_fact(DISCOURSE.sub('', rest)):
                ops.append(('fact', DISCOURSE.sub('', rest).strip(' .?!,')))     # "it's Saturday the 14th from 7pm"
            break
        elif kind in ('count', 'money', 'clock') and not any(op[0] in ('example',) for op in ops):
            if kind_of(goal) in ('explain', None):
                ops.append(('example', rest.strip(' .?!')))
            elif not any(op[0] == 'fact' for op in ops) and len(DISCOURSE.sub('', rest).split()) >= 2:
                ops.append(('fact', DISCOURSE.sub('', rest).strip(' .?!,')))   # "she's 10 weeks old": a quantity of the task
            break

    # a plain statement about the user or the situation is a condition on the result
    if not ops and re.match(r"(?i)\s*(?:(?:i|we)\s+(?:just\s+|now\s+|also\s+|recently\s+)?(?:had|got|adopted|moved|lost|started|bought|"
                            r"found\s+out)\b|there\s+(?:are|is|will\s+be)\s+(?:now\s+)?\w+\s+of\s+us)", DISCOURSE.sub('', text)):
        ops.append(('situation', text.strip(' .!')))      # "We just had a baby": a new fact the result has to take in
    if not ops and re.match(r"(?i)\s*(?:i'?m|i am|we'?re|we are|i have|we have|i don'?t|we don'?t|i can'?t|we can'?t|it'?s going to|"
                            r"it will|there will be|there'?s going to|they'?re|she'?s|he'?s|she is|he is|they are|my \w+ (?:is|are|has))\b", low):
        ops.append(('situation', text.strip(' .!')))
    elif not ops and re.match(r"\s*[A-Z][a-z]+\s+(?:is|are|has|was|can'?t|doesn'?t|won'?t|only)\b", DISCOURSE.sub('', text)) \
            and re.search(r"(?<![\w])" + re.escape(DISCOURSE.sub('', text).split()[0]) + r"(?![\w])", goal):
        ops.append(('situation', text.strip(' .!')))     # "Sam is 6, so give him the easier jobs": a fact about someone in the task
    elif ops:
        # "No fish, and one of us is vegetarian": a clause no other reading used is still a condition on the result
        for part in re.finditer(r"[^,.;!?]+", text):
            clause = re.sub(r"(?i)^\s*(?:and|but|also|plus)\s+", '', part[0]).strip()
            if any(s0 < part.end() and part.start() < e0 for s0, e0 in used) or not clause:
                continue
            if re.match(r"(?i)(?:one|two|both|some|all|none|most|either) of (?:us|them|the \w+)\s+(?:is|are|has|have|can'?t|doesn'?t|don'?t)\b|"
                        r"(?:i'?m|i am|we'?re|we are|my \w+ (?:is|are|has))\b", clause):
                ops.append(('situation', clause))
    # a further request about the same topic ("now give me three things I can do to improve mine")
    more = re.search(r"(?i)\b(?:give|tell|show|list|what are)\s+(?:me\s+)?(?:some\s+|a few\s+|(?:\w+)\s+)?(?:things|ways|tips|ideas|steps|reasons|examples|signs)\b.*|"
                     r"\bhow (?:do|can|could|should) (?:i|we)\s+.*\b(?:it|mine|that|this|them|one)\b.*", text)
    if more and not any(op[0] in ('example', 'format') for op in ops):
        ops.append(('more', more[0].strip(' .?!')))
    building = kind_of(goal) in ('draft', 'plan')     # facts change what is built; an explanation is not built from them
    if ops and building:
        # "make it a bit firmer, this is the third time": a statement left over beside an instruction is a fact too
        styled = any(op[0] == 'tone' for op in ops)
        for part in re.finditer(r"[^,;.!?]+(?:,\s*(?:at|on|in|from|for|by|with|about|around|roughly|which|who|until|till)\b[^,;.!?]*)*", text):
            clause = re.sub(r"(?i)^\s*(?:and|but|also|plus|oh|so)\s+", '', part[0]).strip()
            if styled and re.match(r"(?i)(?:he|she|they|it)(?:'s|'re| is| are)\s+(?:a|an|my|our|just|only|really|very|quite)?\s*\w+|we'?re\s+(?:friends|close|mates)|"
                                   r"(?:since|because|as)\b|it'?s\s+for\b", clause):
                continue                          # why the style is wanted ("he's a friend"), not something to say
            if any(s0 < part.end() and part.start() < e0 for s0, e0 in used) or not _plain_fact(clause) \
                    or any(op[0] == 'replace' and str(op[2]).casefold() in clause.casefold() for op in ops) \
                    or re.search(r"(?i)\b(?:still|same|unchanged|as before|keep(?:ing)?)\b", clause) \
                    or any(op[0] in ('situation', 'fact', 'add') and clause.casefold() in str(op[1]).casefold() for op in ops):
                continue
            ops.append(('fact', clause))
    elif not ops and building and _plain_fact(DISCOURSE.sub('', text)):
        ops.append(('fact', DISCOURSE.sub('', text).strip(' .!')))     # any other plain statement is a fact of the task
    ops = [op for op in ops if not (op[0] == 'fact' and _TURNED_DOWN.fullmatch(op[1].strip(' .,!?')))]
    return ops


def _plain_fact(text):
    """A statement that adds to the task ("her name is Dana", "she doesn't eat meat", "we arrive saturday at noon",
    "I can do 2 hours a day"), not a question, thanks, a greeting or a reaction."""
    t = re.sub(r"(?i)^(?:(?:ok(?:ay)?|now|so|right|and|then|also|alright)[,\s]+)+", '', text.strip(' .!'))
    words = t.split()
    if not 3 <= len(words) <= 40 or text.strip().endswith('?') or re.match(r"(?i)(?:like|as if|as though)\b", t):
        return False
    if re.match(r"(?i)(?:keep|leave)\s+(?:the|my|our|all\s+the)\s+[a-z]+(?:\s+(?:in|where|alone|out|there|as))?|"
                r"(?:don'?t|do\s+not)\s+(?:throw|touch|move|get\s+rid|bin)\b", t):
        return True                               # "keep the bikes in there": a thing the plan must leave alone
    if re.match(r"(?i)(?:please\s+)?(?:make|put|change|rewrite|redo|turn|keep|use|write|send|give|swap|skip|drop|remove|cut|try|"
                r"shorten|lengthen|fix|show|list|explain|plan|draft)\b", t):
        return False                              # an instruction, read by the edit readers, not a fact
    if re.match(r"(?i)(?:thanks|thank you|cheers|great|perfect|cool|nice|ok(?:ay)?|lol|haha|bye|good ?night|hi|hello|hey|"
                r"what|why|how|who|where|when|which|is|are|do|does|did|can|could|would|will|should)\b", t):
        return False
    return not re.search(r"(?i)\b(?:you'?re (?:great|amazing|the best|useless|wrong)|love you|hate you)\b", t)


def apply_edits(goal, ops):
    """The goal text with replacements, removals and additions made; the other edits are returned for the result."""
    text = goal
    rest = []
    for op in ops:
        if op[0] == 'replace':
            old, new = op[1], op[2]
            text = _replace_value(text, old, new)
            # "a dentist appointment" -> "an eye exam": the article agrees with the new word
            text = re.sub(rf"(?i)\b(a|an)(\s+){re.escape(new)}", lambda m: ('an' if re.match(r"(?i)[aeiou]", new) and not re.match(
                r"(?i)(?:uni|use|one|eu)", new) else 'a') + m[2] + new if m[1].islower() else m[0], text, count=1)
            rest.append(op)
        elif op[0] == 'remove_value':
            for kind, s, e, value, _ in sorted(_values(text), key=lambda v: -v[1]):
                if kind == op[1]:
                    span = re.search(rf"(?i)\s*(?:\bat|\bon|\bfrom|\bby|\bfor)?\s*{re.escape(value)}", text)
                    text = text[:span.start()] + text[span.end():]
                    rest.append(('removed', value, value))
        elif op[0] == 'remove':
            text, gone = _remove_part(text, op[1])
            rest.append(('removed', op[1], gone))
        elif op[0] == 'add':
            rest.append(op)
        elif op[0] == 'fact':
            # a new fact of the task ("I can put away $200 a month") joins the request; a message says it
            if kind_of(goal) == 'draft':
                rest.append(('add', op[1]))
            else:
                text = text.rstrip() + ('' if text.rstrip().endswith(('.', '?', '!')) else '.') + ' ' + _sentence(op[1])
        else:
            rest.append(op)
    return text, rest


_PREP = r"(?:at|in|on|to|from|for|with|by|near|outside|inside)"
_DET = r"(?:the|our|my|your|his|her|their|a|an|this|that)"


def _replace_value(text, old, new):
    """A superseded value replaced wherever the request says it, lined up with the words around it: "a dentist
    appointment" + "doctor's appointment" -> "a doctor's appointment" (not "appointment appointment"); "at our flat" +
    "the party's at Tom's house" -> "at Tom's house"."""
    new = new.strip()
    # "the party's at Tom's house": the clause restates its subject; the value is the place phrase after it
    lead = re.match(rf"(?i)(?:(?:the|our|my|it|it'?s|that|this|[\w-]+)\s+){{0,2}}?(?:[\w-]+'s|is|are|was|were|will\s+be)\s+(?:now\s+|actually\s+)?(?={_PREP}\s)", new)
    if lead and not re.match(rf"(?i){_PREP}\b", new):
        new = new[lead.end():]
    pattern = re.escape(old)
    if re.match(r"\w", old):
        pattern = r"(?<![\w'])" + pattern
    if re.search(r"\w$", old):
        pattern += r"(?![\w])"
    hits = list(re.finditer(rf"(?i){pattern}", text))
    if not hits:
        return re.sub(re.escape(old), new.replace('\\', r'\\'), text, count=1, flags=re.I)
    first_new = re.match(r"[\w'-]+", new)
    last_new = re.search(r"([\w'-]+)\W*$", new)
    out, at = [], 0
    for h in hits:
        start, end = h.start(), h.end()
        before, after = text[:start], text[end:]
        # the new value brings its own preposition/determiner: the old ones go ("at our flat" -> "at Tom's house")
        if first_new and re.match(rf"(?i){_PREP}$", first_new[0]):
            m = re.search(rf"(?i)\b{first_new[0]}\s+(?:{_DET}\s+)?$", before)
            if m:
                start = m.start()
        elif re.match(rf"(?i)(?:{_DET}\b|(?-i:[A-Z])[\w-]*'s\b)", new):
            m = re.search(rf"(?i)\b{_DET}\s+$", before)
            if m:
                start = m.start()
        # the new value already ends with the word that follows ("dentist appointment" -> "doctor's appointment")
        if last_new:
            m = re.match(rf"(?i)\s+{re.escape(last_new[1])}s?\b", after)
            if m and not re.search(rf"(?i)\b{re.escape(last_new[1])}\b", old):
                end += m.end()
        if start < at:
            continue
        out.append(text[at:start])
        out.append(new)
        at = end
    out.append(text[at:])
    return ''.join(out)


def _remove_part(text, what):
    """Cut the comma/and/colon part of the goal that names the thing to drop ("my phone number" -> "and here's my number
    555-0142"); returns the new text and the removed part."""
    heads = [w for w in re.findall(r"[a-z]+", what.casefold()) if w not in ('my', 'the', 'a', 'an', 'our', 'that', 'this', 'one', 'phone', 'mobile')] or \
        re.findall(r"[a-z]+", what.casefold())
    phrase = r"\s+".join(re.escape(h) for h in heads[-2:]) + r"s?"
    parts = re.split(r"((?<=[.!?])\s+|,\s*(?:and\s+)?|\s+and\s+|;\s*|:\s*)", text)
    for i in range(0, len(parts), 2):
        piece = parts[i].casefold()
        if heads and re.search(rf"(?<![\w-]){phrase}\b", piece) and (i > 0 or len(parts) == 1):
            gone = parts[i]
            if i + 1 < len(parts):
                del parts[i:i + 2]
            elif i >= 2:
                del parts[i - 1:i + 1]
            else:
                del parts[i]
            joined = ''.join(parts).strip()
            if gone.rstrip().endswith('.') and not joined.endswith(('.', '?', '!')):
                joined += '.'
            return joined, gone.strip(' .')
    return text, ''


# ---------------------------------------------------------------------------------------------------- messages

PERSON_ROLE = (r"(?:group chat|team chat|family chat|chat|airline|shop|store|company|bank|council|school|nursery|hotel|restaurant|gym|"
               r"clinic|surgery|practice|insurer|insurance company|letting agent|estate agent|agency|seller|retailer|courier|"
               r"vet clinic|vet practice|landlord|landlady|boss|manager|teacher|neighbou?rs?|colleagues?|coworkers?|friend|flatmate|housemate|roommate|doctor|"
               r"dentist|professor|tutor|coach|client|customer|supplier|plumber|builder|mum|mom|dad|mother|father|sister|brother|"
               r"partner|wife|husband|son|daughter|team|class|group|host|guests?|family|parents|staff|members|followers|students|"
               r"aunt|auntie|uncle|cousin|niece|nephew|grandma|grandmother|grandpa|grandfather|granny|godmother|godfather|"
               r"mentor|principal|headteacher|nurse|vet|coach|club|book club|committee|landlady|tenant|tenants)")


STOP_WORDS = (r"(?:saying|asking|telling|that|about|after|before|because|letting|inviting|thanking|reminding|explaining|apologi[sz]ing|"
              r"cancell?ing|confirming|requesting|regarding|following|on|for|with|and|if|whether|to|who|whose|since|re)")
OBJECT_VERB = r"(?:inviting|asking|telling|reminding|thanking|congratulating|letting|wishing|welcoming|warning|begging|urging)"


def _recipient(rest, direct=False):
    """Who the message is to when no known role names them: the noun phrase after "to/for" ("to the store", "to my yoga
    teacher", "to my neighbour Mrs. Lopez"), or the object of the content verb ("inviting the neighbours to ...",
    "asking my friend Ben if he can ..."). Returns name, role and the rest with the person replaced by a pronoun."""
    m = re.match(rf"(?i)\s*(?:to|for)\s+(?P<np>(?:my|our|the|his|her|their|an?|(?-i:(?:Mr|Mrs|Ms|Miss|Dr|Prof)\.?\s+[A-Z])|(?-i:[A-Z]))"
                 rf"(?:(?!\s+{STOP_WORDS}\b)(?!\s+(?-i:[a-z]+ing)\s+(?:my|our|the|a|an|this|that|your|some|{NUM})\b)[^,.;:!?])*?)(?=\s*(?:[,.;:!?]|$)|\s+{STOP_WORDS}\b|\s+(?-i:[a-z]+ing)\s+(?:my|our|the|a|an|this|that|your|some|{NUM})\b)", rest)
    if m:
        if not direct and re.search(r"['’]s\s+(?!(?:card|note|gift|present)\b)\w+", m['np']) or not direct and re.search(
                r"(?i)\b(?:party|wedding|dinner|lunch|celebration|housewarming|barbecue|bbq|event|meeting|picnic|shower|reunion|"
                r"drinks|launch|fundraiser|ceremony|show|concert|game|match|class|session|workshop)\b", m['np']):
            return '', '', rest                   # "to Maya's leaving drinks", "to our housewarming party": the event, not who it is sent to
            return '', '', rest                   # "to Maya's leaving drinks": the event, not who it is sent to
        np_ = re.sub(r"['’]s\s+(?:card|note|gift|present)\b.*$", '', m['np'])
        name, role = _person_parts(np_)
        if name or role:
            return name, role, rest[m.end():].strip(' ,')
    m = re.match(rf"(?i)\s*(?P<verb>{OBJECT_VERB})\s+(?P<np>(?:my|our|the|all the|everyone|(?-i:(?:Mr|Mrs|Ms|Miss|Dr|Prof)\.?\s+)?(?-i:[A-Z]))[^,.;:!?]*?)"
                 rf"(?=\s+(?:to|if|whether|for|about|that|on|when|how|what)\b|\s*[,.;:!?]|$)", rest)
    if m:
        name, role = _person_parts(m['np'])
        if name or role:
            pron = 'them' if not name or re.search(r"(?i)s$", role) else 'you'
            return name, role, f"{m['verb']} {pron}{rest[m.end():]}".strip()
    return '', '', rest


def _person_parts(np_):
    words = np_.strip().split()
    described = re.match(r"(?i)\s*the\s+((?-i:[A-Z])[a-z]+)\s+((?-i:[a-z])[a-z]+(?:\s+(?-i:[a-z])[a-z]+)?)\s*$", np_)
    if described:
        return '', f"{described[1]} {described[2]}"     # "the Italian place": who it is, described, not a name
    caps = re.findall(r"(?<![A-Za-z])(?:(?:Mr|Mrs|Ms|Miss|Dr|Prof|Professor)\.?\s+)?[A-Z][a-z]+(?![A-Za-z])(?:\s+[A-Z][a-z]+(?![A-Za-z]))?", np_)   # not "App" in "WhatsApp"
    name = caps[-1] if caps else ''
    lower = [w for w in words if w.islower() and w not in ('my', 'our', 'the', 'his', 'her', 'their', 'a', 'an', 'all', 'local', 'new', 'old')]
    role = ' '.join(lower[-2:]) if lower else ''
    return name, role


def parse_message(text):
    """Form, recipient, purpose and the content of a message request, in the user's words."""
    text = _request_core(text)
    m = re.search(rf"(?i)\b{MAKE}\b\s+(?:me\s+|us\s+)?(?:an?\s+|the\s+|my\s+)?(?P<mods>(?:[\w-]+\s+){{0,3}}?)(?P<form>{FORM})\b(?P<rest>.*)$", text, re.S)
    if not m:
        # the form used as the verb: "Text my brother that ...", "Email the gym to cancel ...", "Message Sam about ..."
        m = re.match(r"(?i)\s*(?:(?:please|can you|could you|would you|pls)\s+)*(?P<mods>)(?P<form>text|e-?mail|message|dm|whatsapp)\s+"
                     r"(?P<rest>(?:my|our|the|(?-i:(?:Mr|Mrs|Ms|Miss|Dr|Prof)\.?\s+)?(?-i:[A-Z])[\w'’-]*)\b.*)$", text, re.S)
        if not m:
            return None
        m = dict(mods='', form={'e-mail': 'email', 'whatsapp': 'message', 'dm': 'message'}.get(m['form'].casefold(), m['form']),
                 rest=' to ' + m['rest'], direct=True)
    mods = m['mods'].casefold()
    form = m['form'].casefold()
    rest = re.sub(r"(?i)^(?:message|note|text)\s+(?=(?:to|for)\b)", '', m['rest'].strip().rstrip('.?!'))   # "a thank you card message for …"
    purpose = ('thanks' if re.search(r"thank", mods + form) else 'apology' if re.search(r"apolog|sorry", mods + form) else
               'invitation' if re.search(r"invit", mods + form) else 'congratulations' if re.search(r"congrat", mods + form) else
               'announcement' if re.search(r"announc", mods + form + rest[:20]) else
               'welcome' if re.search(r"welcom", mods + form) else
               'sympathy' if re.search(r"sympath|condolen|bereave", mods + form + rest[:40]) or
                             (re.search(r"(?i)\b(?:died|passed\s+away|lost\s+(?:his|her|their)\s+(?:mum|mom|dad|father|mother|wife|husband|partner|son|daughter|brother|sister|nan|gran|grandad|grandma|grandpa)|funeral)\b", rest)
                              # the writer's own news with a practical ask ("he'll miss Friday for a funeral, ask for homework"): not a condolence
                              and not re.search(r"(?i)\b(?:for|to\s+attend|to\s+go\s+to|because\s+of|due\s+to)\s+(?:a|the|my|our|his|her|their)\s+(?:\w+\s+)?funeral\b|"
                                                r"\b(?:saying|to\s+say|telling\s+them)\s+(?:that\s+)?(?:i|we|he|she|they|my|our)\b[^.]{0,40}\b(?:will|'ll|won'?t|can'?t|need|have\s+to|miss|be\s+(?:off|away|out))\b", rest)) else
               'getwell' if re.search(r"get[-\s]well", mods + form) else
               'wedding' if form == 'card' and re.search(r"(?i)\b(?:wedding|getting\s+married|just\s+married|newly-?weds?|marriage|engage(?:d|ment))\b", mods + ' ' + rest) else
               # "a card for my niece who just graduated": an achievement to congratulate, not news to report back
               'congratulations' if form == 'card' and re.search(r"(?i)^\s*who\s+(?:has\s+|have\s+|'s\s+)?(?:just\s+|recently\s+|finally\s+)?"
                                                                   r"(?:graduated|passed|qualified|got\s+(?:promoted|the\s+job|into|a\s+new\s+job|her|his|their)|won|"
                                                                   r"been\s+promoted|finished|completed|retrained|bought|moved)\b", rest_after_who(rest)) else
               'newbaby' if form == 'card' and re.search(r"(?i)\b(?:new\s+baby|had\s+(?:a|their|her|his)\s+(?:baby|little)|baby\s+(?:girl|boy)|newborn|new\s+arrival|twins)\b", mods + ' ' + rest) else
               # "a leaving card for my colleague who's retiring after 30 years": a goodbye, with what they are leaving for
               'leaving' if form not in ('bio', 'profile', 'cv', 'about') and (re.search(r"leaving|retire|retirement|farewell|good-?bye", mods + form) or
                            re.search(r"(?i)\b(?:retir(?:ing|es|ement)|(?:who'?s|who\s+is|is)\s+retired|leaving\s+(?:the\s+)?(?:company|team|school|job|us|work)|moving\s+on)\b", rest)) else '')
    platform = re.search(r"(?i)\b(linkedin|facebook|instagram|twitter|x|slack|whatsapp)\b", mods)
    name, role = '', ''
    who = re.match(rf"(?i)\s*(?:to|for)\s+(?:my\s+|our\s+|the\s+|a\s+|an\s+)?(?:\w+['’]s\s+(?=(?:{PERSON_ROLE})\b))?"
                   rf"(?:(?:old|new|former|current|previous|ex|local|usual|regular)\s+(?=(?:[a-z]+\s+)?(?:{PERSON_ROLE})\b))?"
                   rf"(?:(?P<role>{PERSON_ROLE})\b(?!['’]s|['’](?=\s)),?\s*)?"
                   r"(?P<name>(?-i:(?<![A-Za-z])(?:(?:Mr|Mrs|Ms|Miss|Dr|Prof|Professor)\.?\s+)?[A-Z][a-z]+\b(?:\s+(?!(?:Is|Was)\b)[A-Z][a-z]+\b)?"
                   r"(?:\s+(?:and|&)\s+[A-Z][a-z]+\b)?)(?!['’]s))?,?", rest)   # "for Jo and Sam": two people, one message
    if who and who['name'] and not who['role'] and re.match(r"(?i)\s*(?:to|for)\s+the\s", rest) \
            and re.match(rf"\s*(?!(?:{STOP_WORDS}|to)\b)[a-z]{{3,}}\b", rest[who.end():]):
        who = None                                # "the Italian place", "the French teacher": a describing word, not a name
    if who and (who['role'] or who['name']):
        role = (who['role'] or '').casefold()
        name = who['name'] or ''
        if name and re.fullmatch(r"(?i)(?:saying|asking|about|for|that|whose|on)", name.split()[0]):
            name = ''
        rest = rest[who.end():].strip()
        extra = re.match(rf"(?i)((?:[a-z]+\s+){{1,2}}?)(?={CONTENT_VERB}\b|saying\b|about\b|that\b|to\s+(?:say|ask|tell|let)\b)", rest)
        if extra and not name and role and not re.match(rf"(?i)(?:{EVENT_NOUN}|and|or|in|at|on|from|of)\b", extra[1]):
            role = f"{role} {extra[1].strip()}".casefold()     # "the school office saying ...": the office is who it goes to
            rest = rest[extra.end():]
        direct = isinstance(m, dict) and m.get('direct')
        if direct and re.match(rf"(?i){EVENT_NOUN}\b", rest) and not name:
            # "Message the coach party that ...": the one messaged is a group of people, never an event
            grp = re.match(rf"(?i)({EVENT_NOUN})\s+", rest)
            role, rest = f"{role} {grp[1]}".strip().casefold(), rest[grp.end():]
        if re.match(rf"(?i){EVENT_NOUN}\b", rest) and not name:
            # "for my book club meeting": the group names the event, it is not who the message goes to
            role, name, rest = '', '', m['rest'].strip().rstrip('.?!')
        # "the parents in my son's class inviting them to ...": a phrase about who they are comes before the content verb
        rest = re.sub(rf"(?i)^(?:in|at|from|of|on)\s+[^,]*?\s+(?={CONTENT_VERB}\b)", '', rest)
    else:
        name, role, rest = _recipient(rest, direct=bool(m.get('direct')) if isinstance(m, dict) else False)
    about = re.match(r"(?i)(?:about|regarding|concerning|re)\s+", rest)
    content = re.sub(r"(?i)^(?:saying|to say|telling (?:them|him|her)|letting (?:them|him|her) know|to let (?:them|him|her) know|"
                     r"announcing|that says|which says|explaining|about|regarding|concerning|to tell (?:them|him|her)|that)\s+(?:that\s+)?", '', rest)
    if about:
        content = 'about ' + content              # what the message is about: "I'm writing about ..."
    content = re.sub(r"^[\s?:;,.!–—-]+", '', content)     # "write a message to my landlord? The boiler ...": the question mark ends the request
    # "Under 40 words.", "keep it short", "make it friendly": how to write it, not what it says
    content = re.sub(r"(?i)(?:^|[.;,]\s*|\s+)(?:(?:keep\s+it|make\s+it|in|under|no\s+more\s+than|max(?:imum)?|at\s+most|less\s+than|within)\s+"
                     r"(?:\d+\s+words|short|brief|formal|friendly|casual|polite|professional|simple)|\d+\s+words\s+(?:max|or\s+less))\s*[.!]?\s*$", '', content).strip()
    if not purpose:
        verb = re.match(r"(?i)(thanking|apologi[sz]ing|inviting|congratulating)\b", content)
        purpose = {'thanking': 'thanks', 'apologising': 'apology', 'apologizing': 'apology', 'inviting': 'invitation',
                   'congratulating': 'congratulations'}.get(verb[1].casefold(), '') if verb else ''
    # "a note to my daughter's teacher saying she'll miss school": "she" is the daughter, not the person written to
    third = re.search(rf"(?i)\b(my|our)\s+({FAMILY})['’]s\s+(?:{PERSON_ROLE})\b", text)
    if not third and role and not re.fullmatch(FAMILY, role, re.I):
        # "to the school asking for my daughter to be excused": a family member the message is about, not the reader
        third = re.search(rf"(?i)\b(my|our)\s+({FAMILY})\b(?!['’]s)", content)
    third = f"{third[1].casefold()} {third[2].casefold()}" if third else ''
    if not third:
        # "Email Leo's school saying he'll miss Friday": he is Leo, whose school it is, not the reader
        named = re.search(r"\b((?-i:[A-Z])[a-z]+)['’]s\s+(?:[a-z]+\s+)?(?:school|nursery|teacher|class|coach|club|team|doctor|dentist|tutor|"
                          r"childminder|college|teachers|swimming|football|form\s+tutor|head(?:teacher)?)\b", text)
        if named and not _CALENDAR.fullmatch(named[1]) and re.search(r"(?i)\b(?:he|she|him|her|his)\b", content):
            third = named[1]
    return dict(form=form, purpose=purpose, platform=platform[1].casefold() if platform else '', name=name, role=role,
                content=content.strip(), text=text, third=third)


EVENT_NOUN = (r"(?:meeting|party|wedding|dinner|lunch|brunch|celebration|housewarming|barbecue|bbq|event|picnic|shower|reunion|"
              r"drinks|launch|fundraiser|ceremony|night|evening|get-together|gathering|catch-up|session|practice|rehearsal)")
FAMILY = (r"(?:daughter|son|kid|kids|child|children|boy|girl|wife|husband|partner|mum|mom|dad|mother|father|sister|brother|"
          r"grandma|grandpa|grandmother|grandfather|niece|nephew|baby|toddler)")


CONTENT_VERB = (r"(?:thanking|reminding|inviting|asking|telling|letting|apologi[sz]ing|congratulating|wishing|welcoming|"
                r"announcing|saying|confirming|checking|requesting|offering|warning|updating)")
FRAMES = [  # the content verb of the request -> the sentence the message says
    (r"(?:thanking|to thank)\s+(?:them|him|her|you|everyone)?\s*(?:so much\s+)?(for\s+.+)$", "Thank you {0}."),
    (r"(?:reminding|to remind)\s+(?:them|him|her|everyone)?\s*(?:to|that|about)\s+(.+)$", "Just a reminder to {0}."),
    (r"(?:inviting|to invite)\s+(?:them|him|her|everyone|you)?\s*(?:to|for)\s+(.+)$", "You're invited to {0}. We'd love you to come."),
    (r"(?:apologi[sz]ing|to apologi[sz]e)\s+(?:to\s+\w+\s+)?(?:for\s+)?(.+)$", "I'm sorry {0}."),
    (r"(?:congratulating|to congratulate)\s+(?:them|him|her)?\s*(?:on\s+)?(.+)$", "Congratulations on {0}!"),
    (r"(?:wishing|to wish)\s+(?:them|him|her)?\s*(.+)$", "Wishing you {0}!"),
    (r"(?:welcoming|to welcome)\s+(?:them|him|her)?\s*(?:to\s+)?(.+)$", "Welcome to {0}!"),
    (r"(?:confirming|to confirm)\s+(?:that\s+)?(.+)$", "Just confirming {0}."),
    (r"(?:offering|to offer)\s+(?:them|him|her)?\s*(?:to\s+)?(.+)$", "I'm happy to {0}." ),
]


_THIRD = contextvars.ContextVar('deliverable_third', default='')


_CALENDAR = re.compile(r"(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday|January|February|March|April|May|June|July|"
                       r"August|September|October|November|December|I|I'm|I'll|I've|I'd|Christmas|Easter)(?:['’]s)?")


def _third_party(text):
    """Someone other than the reader is named before a pronoun: a name, or "my son", "our neighbour"."""
    if re.search(rf"(?i)\b(?:my|our)\s+(?:{FAMILY}|son|daughter|kids?|child|friend|partner|husband|wife|boss|colleague|neighbour|neighbor)\b", text):
        return True
    return any(not _CALENDAR.fullmatch(w) for w in re.findall(r"\b[A-Z][a-z]{2,}(?:['’]s)?\b", text))


def _to_you(text):
    """The recipient becomes "you"; when the request is about someone else ("my daughter's teacher ... she'll miss
    school"), "she" stays that person and is named the first time."""
    third = _THIRD.get()
    if not third:
        pronoun = re.search(r"(?i)\b(?:she|he|her|him|his)\b", text)
        if pronoun and _third_party(text[:pronoun.start()]):
            return text                           # "Aisha will miss ... because she has": she is Aisha, not the reader
        return W.to_you(text)
    # the third person is one person (he or she); "they" is the reader, a school or an office
    text = re.sub(r"(?i)\bthey\b(?!\s+(?:said|told|say))", 'you', text)
    text = re.sub(r"(?i)\btheir\b", 'your', text)
    if re.search(rf"(?i)\b{re.escape(third)}\b", text):
        return text                               # already named in this sentence: "she" is plainly them
    return re.sub(r"(?i)\b(?:she|he)(?:(['’]ll)|(['’]s)(?=\s+(?P<pp>\w+))?|(['’]d))?\b",
                  lambda m: third + (' will' if m[1] else
                                     (' has' if m['pp'] and re.match(r"(?i)(?:\w+ed|been|got|had|gone|done|seen|broken|taken|given|fallen|eaten|written)$", m['pp']) else ' is') if m[2] else
                                     ' would' if m[4] else ''), text, count=1)


def _say(part):
    """One instruction in the request as what the message says: "Ask them to bring a chair" -> "Could you bring a
    chair?"; "say we have the salad covered" -> "We have the salad covered."; "I want a refund" -> "I would like a refund."."""
    part = part.strip(' ,;')
    ask = re.match(r"(?i)(?:please\s+)?(?:also\s+)?ask\s+(?:them|him|her|you|everyone)?\s*((?:to|if|whether|for|when|what|where)\b.+)$", part)
    if ask:
        return W.question(_to_you(ask[1]), 'neutral')
    say = re.match(r"(?i)(?:please\s+)?(?:also\s+)?(?:say|mention|add|note|tell (?:them|him|her)|let (?:them|him|her) know)\s+(?:that\s+)?(.+)$", part)
    if say:
        return _sentence(_to_you(say[1]))
    tell = re.match(r"(?i)(?:please\s+)?(?:also\s+)?(?:tell|remind|ask)\s+(?:people|everyone|guests|them|the\s+\w+)\s+(?:to\s+)?(.+)$", part)
    if tell:
        return _sentence('please ' + re.sub(r"(?i)\bthey\b", 'you', re.sub(r"(?i)\btheir\b", 'your', tell[1])))
    part = re.sub(r"(?i)^i want\s+(?:them|him|her|you)\s+to\b", 'I would like you to', part)
    part = re.sub(r"(?i)^i want\b", 'I would like', part)
    return _agree_you(_sentence(_to_you(part)))


def _agree_you(text):
    """"You loves gardening" -> "You love gardening": the verb after a "you" that was a she/he agrees with it."""
    fixes = {'is': 'are', 'was': 'were', 'has': 'have', "doesn't": "don't", 'does': 'do'}
    def one(m):
        verb = m[2]
        low = verb.casefold()
        if low in fixes:
            new = fixes[low]
        elif re.fullmatch(r"[a-z]{3,}(?:ies)", low):
            new = low[:-3] + 'y'
        elif re.fullmatch(r"[a-z]{2,}(?:ches|shes|sses|xes|oes)", low):
            new = low[:-2]
        elif re.fullmatch(r"[a-z]{3,}[^s]s", low) and low not in ('always', 'perhaps', 'sometimes', 'thanks', 'this', 'yes', 'less'):
            new = low[:-1]
        else:
            return m[0]
        return m[1] + new
    return re.sub(r"(?i)(\byou\s+(?:really\s+|still\s+|always\s+|just\s+)?)([a-z']+)\b", one, text)


def rest_after_who(rest):
    """"my niece who just graduated" -> "who just graduated": the clause about the person, wherever the name ends."""
    m = re.search(r"(?i)\bwho\b.*$", rest)
    return m[0] if m else ''


def _gerund(verb):
    """"graduated" -> "graduating", "moved" -> "moving", "stopped" -> "stopping", "qualified" -> "qualifying"."""
    v = verb.lower()
    irregular = {'got': 'getting', 'won': 'winning', 'bought': 'buying', 'ran': 'running', 'began': 'beginning', 'been': 'being'}
    if v in irregular:
        return irregular[v]
    if v.endswith('ied'):
        return v[:-3] + 'ying'
    return v[:-2] + 'ing' if v.endswith('ed') else v


def _content_sentences(req):
    """The things to say, as sentences addressed to the recipient: the main point, then each further instruction."""
    if req.get('purpose') == 'sympathy':
        # "a sympathy card for my colleague whose dad died": sorrow for their loss, never the loss as news
        lost = re.search(r"(?i)\b(?:whose|her|his|their|your)\s+((?:\w+\s+)?(?:mum|mom|mother|dad|father|wife|husband|partner|son|daughter|brother|sister|nan|nana|"
                         r"gran|granny|grandad|grandma|grandpa|grandmother|grandfather|aunt|uncle|friend|dog|cat|baby))\b", req.get('content', ''))
        whom = f"your {lost[1].lower()}" if lost else 'your loss'
        return [f"I was so sorry to hear about {whom}." if lost else "I was so sorry to hear about your loss.",
                "I'm thinking of you and your family at this really sad time.",
                "There's no need to reply, but if there's anything I can do, even just a coffee or a chat, I'm here."]
    if req.get('purpose') == 'thanks' and not re.search(r"(?i)\bfor\b", req.get('content', '')) and \
            (not req.get('content', '').strip() or re.match(r"(?i)\s*(?:at\s+the\s+end\s+of|this\s+(?:year|term)|end\s+of)\b", req.get('content', ''))):
        # "a thank you card for my son's teacher at the end of the year": what is thanked is the year's care, said whole
        third = req.get('third') or ''
        when = ' this year' if re.search(r"(?i)\byear\b", req.get('content', '')) else ' this term' if re.search(r"(?i)\bterm\b", req.get('content', '')) else ''
        return [f"Thank you so much for everything you've done{' for ' + third if third else ''}{when}.",
                "Your kindness and patience have made a real difference."]
    if req.get('purpose') == 'getwell':
        where = re.search(r"(?i)\b(in\s+hospital|after\s+(?:your|her|his|their)\s+\w+|recovering)\b", req.get('content', ''))
        return ["I was sorry to hear you're " + ('in hospital' if where and 'hospital' in where[1].lower() else 'not well') + ".",
                "Take all the time you need to rest and get your strength back.",
                "Thinking of you, and hoping you're back on your feet very soon."]
    if req.get('purpose') in ('wedding', 'congratulations') and re.search(r"(?i)\bengage(?:d|ment)\b", req.get('content', '')):
        return ["Congratulations on your engagement!",
                "Wishing you both every happiness as you plan the next chapter together.",
                "I'm so happy for you both."]
    if req.get('purpose') in ('wedding', 'congratulations') and re.search(r"(?i)\b(?:wedding|married|newly-?weds?)\b", req.get('content', '') + ' ' + req.get('text', '')):
        return ["Congratulations to you both on your wedding day!",
                "Wishing you a lifetime of love, laughter and happiness together.",
                "Have the most wonderful day."]
    if req.get('purpose') in ('newbaby', 'congratulations') and re.search(r"(?i)\b(?:baby|newborn|new\s+arrival|twins)\b", req.get('content', '')):
        kind = re.search(r"(?i)\bbaby\s+(girl|boy)\b|\b(twins)\b", req.get('content', ''))
        who = f"your baby {kind[1].lower()}" if kind and kind[1] else 'your twins' if kind else 'your new baby'
        return [f"Congratulations on the arrival of {who}!",
                "I hope you're all doing well and managing to get a little sleep.",
                "Enjoy every moment of these early days; there's no rush to come back to us."
                if re.search(r"(?i)\bcolleague|boss|manager|team\b", (req.get('role') or '') + ' ' + req.get('text', '')) else
                "Enjoy every moment of these early days."]
    if req.get('purpose') == 'congratulations' and req.get('form') == 'card':
        done = re.search(r"(?i)^\s*who\s+(?:has\s+|have\s+|'s\s+)?(?:just\s+|recently\s+|finally\s+)?(?P<v>[a-z]+)(?P<rest>.*)$", req.get('content', ''))
        if done and re.match(r"(?i)(?:graduated|passed|qualified|got|won|been|finished|completed|retrained|bought|moved)$", done['v']):
            v = done['v'].lower()
            what = re.sub(r"(?i)\b(?:her|his|their)\b", 'your', done['rest']).strip().rstrip('.!')
            event = ({'graduated': f"graduating{(' ' + what) if what else ''}", 'got': f"getting {what}", 'been': what.replace('promoted', 'your promotion').strip()}
                     .get(v) or f"{_gerund(v)}{(' ' + what) if what else ''}")
            event = re.sub(r"(?i)^getting\s+promoted", 'your promotion', event)
            if v == 'moved':
                return [f"Congratulations on {event}!", "I hope you'll be really happy there.", "You'll be missed, so do keep in touch."]
            if v == 'bought':
                return [f"Congratulations on {event}!", "Enjoy every minute of making it your own.", "I'm so pleased for you."]
            return [f"Congratulations on {event}!",
                    "You must be so proud, and you should be: all that hard work has paid off.",
                    "Wishing you every success in whatever comes next."]
    if req.get('purpose') == 'leaving':
        content = req.get('content', '')
        years = re.search(r"(?i)\b(?:after|of)\s+(\d+|\w+)\s+years\b", content)
        if re.search(r"(?i)\bretir", content + ' ' + req.get('text', '')):
            return [f"Congratulations on your retirement{' after ' + years[1] + ' brilliant years' if years else ''}!",
                    "It's been a real pleasure working with you, and you'll be hugely missed.",
                    "Enjoy every minute of the next chapter: you've more than earned it."]
        return ["I'm sorry to see you go, but so pleased for you.",
                "It's been a real pleasure working with you, and you'll be missed.",
                "Good luck with everything that comes next, and do keep in touch."]
    if req.get('purpose') == 'welcome':
        # "a welcome message for a new neighbour who moved in next door": a welcome, not a report of the move
        role = (req.get('role') or '').casefold()
        where = ('the street' if re.search(r"neighbou?r", role) else 'the team' if re.search(r"colleague|starter|team|staff|hire|joiner", role)
                 else 'the club' if re.search(r"member|club|player", role) else 'the class' if re.search(r"pupil|student|class", role) else '')
        near = re.search(r"(?i)\b(next\s+door|across\s+the\s+(?:road|street|way)|upstairs|downstairs|over\s+the\s+road)\b", req.get('content', ''))
        return [f"Welcome to {where}!" if where else "A warm welcome!",
                f"It's lovely to have you {near[1].lower()}." if near else "It's lovely to have you here.",
                "I hope the settling in is going well."]
    pieces = [p for p in re.split(r"(?<=[.!?])\s+|,?\s+and\s+(?=(?:also\s+)?(?:say|ask|asking|checking|requesting|mention|tell (?:them|him|her)|let (?:them|him|her) know)\b)",
                                  req['content'].strip()) if p and p.strip(' .')]
    if not pieces:
        return []
    first = _first_sentences(dict(req, content=pieces[0].rstrip('.')))
    asked = lambda p: re.match(r"(?i)(?:also\s+)?(?:asking|ask|checking|requesting)\b", p)
    return first + [x for p in pieces[1:] for x in (_first_sentences(dict(req, content=re.sub(r"(?i)^also\s+", '', p).rstrip('.')))
                                                     if asked(p) else [_say(p)])]


def _first_sentences(req):
    content = req['content']
    out = []
    about = re.match(r"(?i)about\s+(.+)$", content)
    if about:
        # "about the mould in the bedroom, it's come back for the third time": the subject, then what is said of it
        cut = re.search(r",\s+(?=(?:it|it'?s|this|that|they|they'?re|there'?s|he|she|i|i'?ve|we|we'?ve)\b)", about[1], re.I)
        head, tail = (about[1][:cut.start()], about[1][cut.end():]) if cut else (about[1], '')
        out = [_sentence("I'm writing about " + _to_you(head))] + ([_sentence(_to_you(tail))] if tail else [])
        problem = re.search(r"(?i)\b(?:mould|mold|damp|leak|leaking|broken|not\s+working|doesn'?t\s+work|won'?t|crack|pest|mice|rats|"
                            r"pothole|faulty|blocked|no\s+(?:heating|hot\s+water)|come\s+back|again)\b", about[1])
        if problem and re.search(r"(?i)\b(?:landlord|letting\s+agent|agent|council|housing|management|managing|property|freeholder)\b", req.get('role') or ''):
            out.append("Could you please arrange for it to be properly looked at and fixed, and let me know when that will be?")
        return out
    # a bare "-ing" phrase ("booking a table", "ordering 3 pizzas") is what the message is for; with its own subject
    # ("that I'm running 15 minutes late") it is a statement and stays one
    gerund = re.match(r"(?i)(?:that\s+)?([a-z]{3,}ing)\s+((?:my|our|the|a|an|this|that|your|some|\d+|" + NUM + r")\b.+)$", content)
    if gerund and req['purpose'] not in ('thanks', 'apology'):
        from . import grammar as G
        base = G.base_verb(gerund[1].casefold())
        if base and base != gerund[1].casefold() and not re.search(r"(?i)^(?:look|feel|think|hop|wonder|go)$", base):
            # "an email cancelling my subscription": the message says it, it is not a fragment
            return [_sentence(f"I'm writing to {base} {_to_you(gerund[2])}")]
    after = re.match(r"(?i)(?:after|following|for)\s+(?:my|our|the)\s+(.+)$", content)
    if req['purpose'] == 'thanks' and after:
        return [_sentence('thank you for ' + ('meeting with me for the ' if re.search(r"(?i)\binterview|meeting|call\b", after[1]) else 'the ') + after[1])]
    for pattern, frame in FRAMES:
        m = re.match(rf"(?i){pattern}", content)
        if m:
            said = _to_you(m[1].strip().rstrip('.'))
            said = re.sub(r"(?i)^for\s+", 'for ', said) if frame.startswith('Thank') else said
            if frame.startswith("I'm sorry") and not re.match(r"(?i)(?:for|about|that)\b", said):
                said = 'for ' + said
            if frame.startswith('Congrat'):
                said = re.sub(r"(?i)^(?:your|her|his|their)\s+", 'your ', said)
            return [frame.format(said).replace('..', '.')]
    suggest = re.match(r"(?i)(?:suggesting|to suggest|proposing|to propose)\s+(?:that\s+)?(?P<who>we|us|i|you|they)\s+(?P<rest>.+)$", content)
    if suggest:
        who = suggest['who'].casefold()
        rest = _to_you(suggest['rest'].strip().rstrip('.'))
        if who in ('we', 'us'):
            return [f"How about we {rest}?", "Let me know what you think."]
        return [_sentence(f"I'd suggest {'you' if who in ('you', 'they') else 'I'} {rest}"), "Let me know what you think."]
    ask = re.match(rf"(?i)(?:asking|to ask|ask|checking|requesting)\s+(?:(?:them|him|her|you)\s+)?(.+)$", content)
    if ask:
        # "asking for my deposit back, I moved out 6 weeks ago": the reason is its own sentence, said first
        cut = re.search(r",\s+(?=(?:i|i'?m|i'?ve|we|we'?ve|my|our)\b)", ask[1], re.I)   # the writer's own reason; a detail of the ask stays in it
        head, tail = (ask[1][:cut.start()], ask[1][cut.end():]) if cut else (ask[1], '')
        if tail:
            return [_sentence(_to_you(tail)), W.question(_to_you(head), 'neutral')]
        return [W.question(_to_you(ask[1]), 'neutral')]
    whose = re.match(r"(?i)(?:whose|who)\s+(.+)$", content)
    if whose:                                     # "a customer, Jordan, whose order arrived late"
        clause = whose[1]
        clause = re.sub(r"(?i)^(\w+)", lambda m: 'your ' + m[1] if not content.casefold().startswith('who ') else 'you ' + m[1], clause, count=1)
        return [_sentence(clause)]
    if req['purpose'] == 'thanks' and re.match(r"(?i)for\b", content):
        return [_sentence('thank you ' + _to_you(content))]
    if req['purpose'] == 'invitation' and re.match(r"(?i)(?:to|for)\b", content):
        return [_sentence("you're invited " + re.sub(r"(?i)^for\s+(?=(?:my|our|the|a|an)\b)", 'to ', content))]
    purpose = re.match(r"(?i)to\s+(?=[a-z]+\b)(?!(?:my|our|the|a|an|you|me|us|him|her|them)\b)(.+)$", content)
    if purpose:                                   # "Email the gym to cancel my membership": what the writer wants
        told = re.search(r"(?i)\b(?:saying|say|telling|tell|asking|ask|reminding|remind)\s+(?:(?:them|him|her|you|everyone|everybody|all)\s+)?to\s+"
                         + re.escape(purpose[1][:20]), req.get('text') or '')
        if told:                                  # "saying to come to the main office": what the reader is asked to do
            return [_sentence("please " + _to_you(purpose[1]))]
        return [_sentence("I'd like to " + _to_you(purpose[1]))]
    pieces = []
    for part in re.split(r",\s*(?:and\s+)?|;\s*|\s+and\s+(?=(?:here'?s|i'?m|i'?ll|i|we|we'?re|please|sorry|thanks?)\b)", content):
        part = part.strip()
        if not part:
            continue
        # "by her grandad, Peter, for a dentist appointment": a name beside its noun, and a phrase that only says
        # what for or where, belong to the clause before them
        if pieces and (re.fullmatch(r"(?:Mr|Mrs|Ms|Miss|Dr)?\.?\s*[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?", part)
                       or re.match(r"(?i)(?:for|to|at|on|in|with|by|from|because|so\s+that|as|after|before|until|till)\b", part)
                       and not re.search(r"(?i)\b(?:is|are|was|were|will|can|could|should|please|i|we)\b", part)):
            pieces[-1] = pieces[-1] + ', ' + part
            continue
        pieces.append(part)
    for part in pieces:
        out.append(_sentence(_to_you(part)))
    return out


def compose_message(req, ops=(), missing=None):
    token = _THIRD.set(req.get('third', ''))
    try:
        return _compose_message(req, ops, missing)
    finally:
        _THIRD.reset(token)


def _compose_message(req, ops=(), missing=None):
    tones = {op[1] for op in ops if op[0] == 'tone'}
    signer = next((op[1] for op in ops if op[0] == 'signer'), '')
    signed = re.search(r"[,.;]?\s*\b(?i:signed|sign\s+it|sign\s+off)(?:\s+(?i:from|as|by))?\s+((?:Mr|Mrs|Ms|Miss|Dr)?\.?\s*[A-Z][\w'-]+(?:\s+[A-Z][\w'-]+)?"
                       r"(?:,?\s+(?i:in|from|at)\s+[\w\s]+?)?)\s*[.!]?\s*$", req['content'])
    if signed:                                    # "..., signed Rachel": who it is from goes under it, not in the body
        req = dict(req, content=req['content'][:signed.start()].rstrip(' ,;'))
        signer = signer or signed[1].strip()
    formal = bool(tones & {'formal', 'professional', 'polite'}) or req['role'].split()[-1:] in (['landlord'], ['landlady'], ['customer'], ['client'], ['professor'], ['doctor'], ['store'], ['shop'], ['company'], ['support'], ['gym'], ['bank'], ['council']) \
        or bool(re.match(r"(?:Mr|Mrs|Ms|Miss|Dr|Prof)\b", req['name'])) or req['purpose'] in ('thanks', 'apology') and req['form'] in ('email', 'e-mail', 'letter')
    if tones & {'friendly', 'friendlier', 'casual', 'informal', 'warm', 'warmer'}:
        formal = False
    org = r"(?:airline|shop|store|company|bank|council|school|nursery|hotel|restaurant|gym|clinic|surgery|practice|insurer|insurance company|agent|agency|seller|retailer|courier|landlord|landlady)"
    if re.search(rf"(?i)\b{org}$", req['role']) or req['form'] == 'complaint':
        formal = formal or not tones & {'friendly', 'friendlier', 'casual', 'informal', 'warm', 'warmer'}
    group = re.search(r"(?i)\b(?:chat|club|committee|group|class|parents|members|everyone|guests|team chat)$", req['role'])
    who = req['name'] or ('everyone' if group and req['role'] != 'team' else '') or ({'team': 'team', 'neighbours': 'neighbours', 'neighbors': 'neighbors', 'class': 'everyone', 'group': 'everyone',
                           'family': 'everyone', 'staff': 'everyone', 'parents': 'everyone', 'guests': 'everyone'}.get(req['role'], ''))
    post = req['form'] in ('post', 'tweet', 'caption', 'bio', 'profile', 'update') or req['platform'] in ('linkedin', 'facebook', 'instagram', 'twitter', 'x')
    title = {'professor': 'Professor', 'doctor': 'Dr', 'dentist': 'Dr', 'aunt': 'Aunt', 'auntie': 'Auntie', 'aunty': 'Aunty',
             'uncle': 'Uncle', 'grandma': 'Grandma', 'grandpa': 'Grandpa', 'nan': 'Nan', 'gran': 'Gran', 'cousin': ''}.get(req['role'], '')
    if title and req['name'] and not re.match(r"(?:Mr|Mrs|Ms|Miss|Dr|Prof)", req['name']):
        who = f"{title} {req['name']}"
    if re.match(r"(?:the|my|our|a|an|his|her|their|your)\s+[a-z]", who or ''):
        who = ''                                  # "the piano teacher" is a role, not a name to greet
    hello = '' if post else (f"Dear {who}," if formal and who else f"Hi {who}," if who else 'Hello,' if formal else 'Hi,')
    body = []
    if tones & {'apologetic', 'sorry'} or req['purpose'] == 'apology':
        body.append("I'm really sorry." if not req['purpose'] == 'apology' else '')
    bio = req['form'] in ('bio', 'profile', 'about') and _bio(req['content'])
    if bio:
        body.append(bio)                          # a bio describes the writer; it isn't news to announce
    elif req['purpose'] == 'announcement' or (post and req['content']):
        lead = _content_sentences(req)
        if lead:
            first = lead[0][:1].lower() + lead[0][1:] if not lead[0].startswith('I') else lead[0]
            try:
                from . import valence
                bad = valence.sentence(req['content'])[0] < 0 or re.search(
                    r"(?i)\b(?:closed|cancell?ed|off|switched\s+off|shut|no\s+\w+|won'?t\s+be|unavailable|postponed|delayed|repairs?)\b", req['content'])
            except Exception:
                bad = False
            # bad news is a heads-up, not something to be happy about ("the water troughs will be switched off")
            body.append(("Just a heads-up: " if bad else "I'm happy to share that ") + first)
            body.extend(lead[1:])
    else:
        sentences = _content_sentences(req)
        if req['purpose'] == 'apology' and sentences:
            s = sentences[0]
            if not re.search(r"(?i)\b(?:sorry|apologi[sz]e)\b", s):     # "I'm sorry for the noise" already says it
                sentences[0] = "I'm so sorry " + (s[:1].lower() + s[1:] if not s.startswith('I') else s)
            else:
                sentences[0] = re.sub(r"(?i)^I'?m\s+sorry\b", "I'm so sorry", s)
            if not re.search(r"(?i)\bsorry\b", ' '.join(sentences[1:])):
                sentences.append("Thank you for your patience, and please let me know if there's anything I can do to put this right."
                                 if req['role'] in ('customer', 'client', 'guests', 'guest') else "I hope I can make it up to you.")
        if req['form'] == 'complaint' and sentences:
            first = sentences[0]
            if re.match(r"(?i)(?:about\s+)?(?:the|my|our|a|an)\s+[\w:'-]+(?:\s+[\w:'-]+){0,2}?\s+(?:not\s+)?(?:being|having|getting|\w+ing)\b", first) \
                    or re.match(r"(?i)about\b", first):
                # "the bins not being collected for 4 weeks" names what the complaint is about; it isn't a sentence
                about = re.sub(r"(?i)^about\s+", '', first).rstrip(' .')
                sentences[0] = f"I'm writing to complain about {about[:1].lower() + about[1:]}."
            else:
                sentences.insert(0, "I'm writing to make a complaint.")
        birthday = re.search(r"(?i)\bbirthday\b", req['text']) and not re.search(r"(?i)\b(?:invit\w*|party|parties|celebration|do)\b", req['text']) \
            and req['purpose'] not in ('apology', 'thanks', 'invitation', 'cancel') \
            and not re.search(r"(?i)\b(?:miss(?:ed|ing)?|forgot|forgetting|sorry|apolog\w*|late for|cancel\w*)\b[^.]*\bbirthday", req['text'])
        if birthday and _errand_for(req['text']):
            birthday = None                        # "to order a birthday cake": an errand for the occasion, not a wish to the reader
        owner = re.search(r"(?i)\b(\w+)'s\s+birthday\b|\b(his|her|their|our)\s+birthday\b", req['text'])
        reader = {x.casefold() for x in (req.get('name') or '', req.get('role') or '') if x}
        if birthday and owner and owner[1] and owner[1].casefold() not in reader:
            birthday = None                        # "splitting the cost of mum's birthday present", to a brother: someone else's birthday
        if birthday and re.match(r"(?i)\s*(?:suggesting|asking|checking|reminding|to\s+(?:ask|suggest|remind))\b", req.get('content') or ''):
            birthday = None
        if birthday:
            age = re.search(r"(?i)\bturn(?:s|ing)?\s+(\d{1,3})\b|\b(\d{1,3})(?:st|nd|rd|th)\s+birthday", req['text'] + ' ' + req['content'])
            n = int(age[1] or age[2]) if age else None
            nth = f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')} " if n else ''
            dear = (req['name'] or (req['role'].title() if req['role'] in ('grandma', 'grandpa', 'granny', 'mum', 'mom', 'dad', 'nan', 'nana') else ''))
            sentences = [f"Happy {nth}birthday{', ' + dear if dear else ''}!"] + [x for x in sentences if not re.search(r"(?i)\bturn(?:s|ing)?\b|birthday", x)]
            if n and n >= 70:
                sentences.append(f"{n} years of stories, and you still make every one of them better.")
            sentences.append("I hope today is full of the people and things you love.")
        body.extend(sentences)
    asked = []                                    # sentences the user's edits asked for: a shorter version keeps them
    for op in ops:
        if op[0] == 'add':
            # "my member number, 44812": a labelled value reads "My member number is 44812."
            labelled = re.sub(r"(?i)^((?:my|our|the)\s+[a-z][a-z ]{1,30}?),?\s+((?-i:[A-Z0-9])[\w-]*\d[\w-]*|(?-i:[A-Z][A-Z0-9-]+))$", r"\1 is \2", op[1].strip(' .'))
            asked.append(_sentence(labelled) if labelled != op[1].strip(' .') else _say(op[1]))
            if req['purpose'] == 'apology' and body and re.match(r"(?i)(?:I|we)\s+(?:was|were|had|got|couldn't|could not|didn't)\b", op[1].strip()):
                body.insert(min(len(body), 2 if body[0] == '' else 1), asked[-1])   # the reason sits right after the apology
            else:
                body.append(asked[-1])
        elif op[0] == 'ask':
            short = any(o[0] in ('shorter', 'max_words') for o in ops)
            asked.append(W.question(_to_you(op[1]), 'short' if short else 'formal' if formal else 'neutral'))
            body.append(asked[-1])
        elif op[0] == 'suggest':
            asked.append(_sentence('how about ' + re.sub(r"(?i)\s+instead$", ' instead', op[1])).rstrip('.') + '?')
            body.append(asked[-1])
    if tones & {'apologetic', 'sorry'} and req['purpose'] != 'apology':
        body.append("Sorry again for the short notice.")
    if tones & {'firm', 'firmer', 'direct', 'serious'}:
        body.append("I need this dealt with promptly, so please reply by the end of this week with a date for the repair."
                    if re.search(r"(?i)\b(?:leak|broken|repair|fix|damp|mould|heating|boiler)\w*", req['content'] + ' ' + req['text'])
                    else "Please reply by the end of this week with how you will resolve this.")
    if tones & {'funny', 'funnier', 'playful', 'light-hearted', 'lighthearted', 'humorous', 'humourous'}:
        body.append("Don't worry, I'm not counting the candles. The fire brigade is."
                    if re.search(r"(?i)\bbirthday\b", req['text']) else "No pressure, but my sense of humour is riding on your reply.")
    if tones & {'warm', 'warmer'}:
        body.append("Sending you lots of love." if not formal else "With warm wishes.")
    if missing:
        body.append(missing['placeholder'])
    body = [b for b in body if b]
    if post:
        close = ''
    elif signer:
        close = ('Kind regards,' if formal else 'Thanks,') + '\n' + re.sub(r",\s*", '\n', signer, count=1)
    else:
        close = ({'wish': 'Best wishes,', 'sympathy': 'Thinking of you,', 'getwell': 'Get well soon,', 'welcome': 'Best wishes,', 'leaving': 'All the best,', 'wedding': 'With love,', 'newbaby': 'With love,', 'congratulations': 'Best wishes,'}.get(req['purpose'])
                 or ('Kind regards,' if formal else 'Thanks,')) + '\n[Your name]'
    if req['purpose'] == 'thanks' and not post:
        # time given (an interview, a meeting, help) or a thing given (a gift): the thanks fits what was given
        given_time = re.search(r"(?i)\b(?:interview|meeting|call|help|advice|time|support|visit|watering|looking after|lift)\b", req['content'])
        body.append("I really appreciate your time." if given_time and not re.search(r"(?i)\bgift|present\b", req['content'])
                    else "It was really kind of you.")
    if req['purpose'] == 'invitation':
        body.append("Please let me know if you can come.")
    if req['form'] == 'complaint' and not any(re.search(r"(?i)\b(?:refund|pay|compensat|replace|reimburs|resolve|put\s+(?:this|it)\s+right)", b) for b in body):
        body.append("Please let me know how you will put this right.")
    if tones & {'warm', 'warmer'} and not formal and not signer:
        close = 'Lots of love,\n[Your name]'
    body = [re.sub(rf"(?i)\b({DAY})\b", lambda d: d[1].title(), b) for b in body]
    she = re.fullmatch(r"(?i)aunt(?:ie|y)?|grandma|gran(?:ny)?|nan(?:a|na)?|mum|mom|mother|sister|niece|wife|girlfriend|godmother", req.get('role') or '')
    he = re.fullmatch(r"(?i)uncle|grandpa|grandad|dad|father|brother|nephew|husband|boyfriend|godfather", req.get('role') or '')
    if (she or he) and not req.get('third'):
        # a card to Aunt Jo "for the voucher she sent": she is the reader
        pr = 'she' if she else 'he'
        body = [re.sub(rf"(?i)\b{pr}\s+(sent|gave|got|bought|made|knitted|baked|brought|did|organised|organized|arranged|wrote|picked|cooked|lent)\b",
                       lambda m: 'you ' + m[1], b) for b in body]
    hello, body, close = _register(tones, req, hello, body, close, who, formal)
    text = '\n\n'.join(x for x in (hello, ' '.join(body), close) if x)
    limit = next((op[1] for op in ops if op[0] == 'max_words'), None)
    if limit or any(op[0] == 'shorter' for op in ops):
        text = _shorten_message(text, limit or max(15, len(text.split()) * 2 // 3), keep_close=not post, keep=asked, hard=bool(limit))
    return text


CONTRACT = [(r"\bI am\b", "I'm"), (r"\bI will\b", "I'll"), (r"\bI have\b(?= \w+ed\b| been| got| to)", "I've"), (r"\bdo not\b", "don't"),
            (r"\bdoes not\b", "doesn't"), (r"\bcannot\b", "can't"), (r"\bwill not\b", "won't"), (r"\bit is\b", "it's"),
            (r"\bwe are\b", "we're"), (r"\bthere will be\b", "there'll be"), (r"\bthat is\b", "that's")]
FORMAL_OPEN = r"(?i)^(?:I wanted to let you know|I'm writing|I am writing|Just a quick|I'm so sorry|I'm really sorry|Happy|Thank you|Could we|Could I|Please)"
TROUBLE = r"(?i)\b(?:late|delay\w*|miss(?:ed|ing)?|cancel\w*|can'?t|cannot|won'?t|unable|postpone\w*|move[sd]?|moving|change[sd]?|behind)\b"


_PARTICIPLE = r"(?:\w+ed|been|got|gone|done|seen|come|become|broken|taken|given|fallen|eaten|written|grown|shown|known|left|had|made|run)"


def _uncontract(text):
    """"It's come back" -> "It has come back"; "I'm writing" -> "I am writing"; "can't" -> "cannot"."""
    def cap(src, out):
        return out[:1].upper() + out[1:] if src[:1].isupper() else out
    text = re.sub(rf"(?i)\b(it|he|she|that|there|what|who)['’]s(?=\s+(?:already\s+|now\s+|just\s+|also\s+)?{_PARTICIPLE}\b)",
                  lambda m: cap(m[1], m[1] + ' has'), text)
    text = re.sub(r"(?i)\b(it|he|she|that|there|what|who)['’]s\b", lambda m: cap(m[1], m[1] + ' is'), text)
    for short, full in (("I'm", "I am"), ("I've", "I have"), ("I'd", "I would"), ("I'll", "I will"), ("we're", "we are"), ("we've", "we have"),
                        ("we'll", "we will"), ("they're", "they are"), ("they've", "they have"), ("you're", "you are"), ("you've", "you have"),
                        ("can't", "cannot"), ("won't", "will not"), ("don't", "do not"), ("doesn't", "does not"), ("didn't", "did not"),
                        ("isn't", "is not"), ("aren't", "are not"), ("wasn't", "was not"), ("hasn't", "has not"), ("haven't", "have not"),
                        ("couldn't", "could not"), ("wouldn't", "would not"), ("shouldn't", "should not")):
        text = re.sub(rf"(?i)\b{short.replace(chr(39), '[’' + chr(39) + ']')}\b", lambda m, f=full: cap(m[0], f), text)
    return text


def _register(tones, req, hello, body, close, who, formal):
    """The style the user asked for, applied to the whole message: greeting, the way statements are put, and sign-off.
    Content is never added or dropped here; only how it is said changes."""
    polite = bool(tones & {'polite', 'formal', 'professional'})
    casual = bool(tones & {'casual', 'informal'})
    friendly = bool(tones & {'friendly', 'friendlier'})
    if not (polite or casual or friendly) or not body:
        return hello, body, close
    body = list(body)
    trouble = re.search(TROUBLE, ' '.join(body))
    if polite:
        name = who or ''
        hello = f"Dear {name}," if name else 'Hello,'
        first = body[0]
        if not re.match(FORMAL_OPEN, first):
            body[0] = "I wanted to let you know that " + (first[:1].lower() + first[1:] if not re.match(r"(?:I\b|[A-Z][a-z]+\s+[A-Z])", first) else first)
        if trouble and not any(re.search(r"(?i)\b(?:sorry|apolog|inconvenience)", b) for b in body):
            body.append("I'm sorry for any inconvenience this causes.")
        if not any(re.search(r"(?i)\bthank", b) for b in body):
            body.append("Thank you for your understanding." if trouble else "Thank you for your time.")
        close = re.sub(r"^(?:Thanks|Cheers|Lots of love),", 'Kind regards,', close)
        if tones & {'formal', 'professional'}:
            body = [_uncontract(b) for b in body]       # a formal letter spells its words out: "I am", "it has come"
        return hello, body, close
    for rx, short in CONTRACT:
        body = [re.sub(rx, short, b) for b in body]
    body = [b for b in body if not re.match(r"(?i)(?:I'm writing to|Please let me know how you will put this right|It was really kind of you\.)$", b)
            or len(body) == 1]
    name = (who or '').strip()
    if casual:
        hello = f"Hey {name}!" if name else 'Hey!'
        if req['purpose'] == 'thanks':
            body = [re.sub(r"^Thank you\b", 'Thanks so much', b) for b in body]
            body.append("You're a star.")
        close = re.sub(r"^(?:Kind regards|Thanks|Best wishes),", 'Cheers,' if req['purpose'] != 'apology' else 'Love,', close)
    else:
        hello = f"Hi {name}!" if name else 'Hi!'
        if not any(re.search(r"(?i)\bhope\b", b) for b in body):
            body.insert(0, "Hope you're all doing well!" if re.search(r"(?i)team|everyone|all", name or req['role']) else "Hope you're doing well!")
        if re.search(r"(?i)\b(?:meeting|party|dinner|session|call|event|lunch)\b", ' '.join(body)) and not any('See you' in b for b in body):
            body.append("See you there!")
        close = re.sub(r"^(?:Kind regards|Thanks|Best wishes),", 'Thanks!', close)
    return hello, body, close


def _shorten_message(text, limit, keep_close=True, keep=(), hard=False):
    blocks = text.split('\n\n')
    hello = blocks[0] if keep_close and len(blocks) > 2 else ''
    close = blocks[-1] if keep_close and len(blocks) > 2 else ''
    body = ' '.join(blocks[1:-1] if hello else blocks)
    sentences = re.split(r"(?<=[.!?])\s+", body)
    filler = re.compile(r"(?i)^(?:i really appreciate|thank you for your patience|sorry again|please let me know|we'd love you to come|i'm really sorry\.$)")
    sentences = [s for s in sentences if not filler.match(s)] or sentences
    if len(sentences) > 2 and len((' '.join(sentences)).split()) > limit:
        sentences = [sentences[0]] + [s for s in sentences[1:] if s.endswith('?') or s in keep] or sentences[:2]
    head = (hello + ' ') if hello else ''
    tail = (' ' + close.replace('\n', ' ')) if close else ''
    while sentences and len((head + ' '.join(sentences) + tail).split()) > limit and len(sentences) > 1:
        # cut from the end, but keep the first point and the question the user asked to include
        cut = next((i for i in range(len(sentences) - 1, 0, -1) if not sentences[i].endswith('?') and sentences[i] not in keep), None)
        if cut is None:
            break
        sentences.pop(cut)
    if not hard:
        close = re.sub(r"(?i)^kind regards,", 'Thanks,', close)
        return '\n\n'.join(x for x in (head.strip(), ' '.join(sentences), close) if x)
    if len((head + ' '.join(sentences) + tail).split()) > limit:
        head, tail = '', ''
    if len((' '.join(sentences)).split()) > limit:
        sentences = [' '.join(' '.join(sentences).split()[:limit]).rstrip(',;') + '.']
    return '\n\n'.join(x for x in (head.strip(), ' '.join(sentences), close if tail else '') if x)


def message_missing(req):
    """The one detail the message can't go out without: when and where for an invitation; which day for an absence; the
    person's name for a card to someone the user names only by role."""
    text = req['text']
    day_word = rf"(?i)\b(?:{DAY}|tomorrow|tonight|today|this (?:week|morning|afternoon)|next week|\d{{1,2}}(?:st|nd|rd|th)|until|till|for (?:the|a|two|three|\d))\b"
    if re.search(r"(?i)\b(?:sick|ill|unwell|won'?t be (?:in|at|able)|can'?t (?:come|make it) in|off work|be absent|take (?:the|a) day off)\b", text) \
            and not re.search(day_word, text) \
            and not re.search(r"(?i)\b(?:was|were|been|had\s+been)\s+(?:\w+\s+)?(?:sick|ill|unwell|off)\b|\blast\s+(?:week|month)\b|\byesterday\b", text):
        return dict(placeholder='', question='Which day or days will you be off?')
    if re.search(r"(?i)\b(?:birthday|congratulations|get well|farewell|leaving|sympathy|retirement)\b", text) and not req['name'] \
            and not _errand_for(text) \
            and req['role'] and not re.search(r"s$", req['role']) and req['purpose'] != 'invitation' and not re.search(r"(?i)\binvit", text):
        return dict(placeholder='', question=f"What's your {req['role'].split()[-1]}'s name?")
    if req['purpose'] != 'invitation' and not re.search(r"(?i)\binvit", req['text']):
        return None
    if re.search(r"(?i)\b(?:can'?t|cannot|won'?t\s+be\s+able|unable|not\s+able|declin\w*|turn(?:ing)?\s+(?:it\s+)?down|regret|'d\s+love\s+to\s+come|"
                 r"(?:will|'ll|can)\s+(?:come|be\s+there|make\s+it))\b", req.get('content', '')):
        return None                               # an answer to someone else's invitation: its time and place are theirs
    text = req['text']
    has_day = re.search(rf"(?i)\b(?:{DAY}|tomorrow|tonight|today|this weekend|next week|\d{{1,2}}(?:st|nd|rd|th)|"
                        r"january|february|march|april|may|june|july|august|september|october|november|december)\b", text)
    has_time = re.search(r"(?i)\b\d{1,2}(?::\d{2})?\s*(?:am|pm)\b|\b\d{1,2}:\d{2}\b|\bat \d{1,2}\b(?![\d%])|\b(?:noon|midday|morning|afternoon|evening|lunchtime)\b", text)
    has_place = re.search(r"(?i)\b(?:at|in)\s+(?:the\s+|our\s+|my\s+)?[A-Z]\w+|\b(?:at\s+)?\d+[a-z]?\s+[A-Z]\w+\s+(?:road|street|st|avenue|ave|lane|close|drive|way|place|court|crescent|terrace|gardens)\b|\bat (?:home|ours|my place|our place|our house)\b", text)
    if not has_day:
        return dict(placeholder='[Day and date]', question='What day is it?')
    if not has_time:
        return dict(placeholder='It starts at [time].', question='What time does it start?')
    if not has_place:
        return dict(placeholder='[Place]', question='Where is it being held?')
    return None


OCCASIONS = [
    (r"wedding|marriage|married", "may your marriage be full of laughter, patience and plenty of adventures together.", "the happy couple"),
    (r"engage", "here's to the adventure you're starting together.", "the happy couple"),
    (r"birthday", "here's to another year of everything that makes you you.", "the birthday star"),
    (r"retire", "thank you for everything you've given us; enjoy every free morning.", "a well-earned retirement"),
    (r"graduat", "all that hard work paid off, and the best is still to come.", "the graduate"),
    (r"anniversary", "here's to all the years behind you and every one still ahead.", "many more years together"),
]


def _bio(content):
    """Notes about the writer as first-person sentences: "I'm Ann, retired nurse, love gardening and run the knitting
    group" -> "I'm Ann, a retired nurse. I love gardening and run the knitting group." A note that starts with a verb
    gets "I"; a noun phrase after a name is the writer's role."""
    from . import dictionary
    content = re.sub(r"^[^:]{0,40}:\s*", '', content or '') if ':' in (content or '')[:42] else content
    parts = [p.strip(' .') for p in re.split(r"\s*[,;]\s*|\.\s+", content or '') if p.strip(' .')]
    if not parts:
        return ''

    def pos(w):
        try:
            found = dictionary.senses(w.casefold())
            return [x[0] for x in (found[0] if found else [])]
        except Exception:
            return []
    out = []
    for p in parts:
        first = p.split()[0]
        low = first.casefold()
        if re.match(r"(?i)(?:i|i'm|i've|i'd|my|we|we're|our)\b", p):
            out.append(p[:1].upper() + p[1:])
        elif not out and re.fullmatch(r"(?-i:[A-Z])[a-z]+(?:\s+(?-i:[A-Z])[a-z]+)?", p):
            out.append(f"I'm {p}")                        # "Tom, keen cyclist": the name the bio is for
        elif re.match(r"(?i)(?:two|three|four|five|\d+|a\s+(?:dog|cat|son|daughter))\b", p):
            out.append('I have ' + p)                      # "two kids", "a dog called Max"
        elif low.endswith('ed') and any('verb' in pos(b) for b in (low[:-2], low[:-1], low[:-3]) if len(b) > 2) and \
                re.match(r"(?i)[a-z]+ed\s+(?:in|to|at|from|on|for|with|as|the|a|an|my|our|this|last|after|before|over|back|here|there|home|abroad|away|out|up|down|into|\d)\b", p):
            out.append('I ' + p[:1].lower() + p[1:])       # "joined in 2021" -> "I joined in 2021"
        elif out and len(p.split()) == 1 and 'noun' in pos(low) and not low.endswith(('s', 'ing', 'ed')) and len(out) == 1 and out[0].startswith("I'm ") and ',' not in out[0]:
            out[-1] = out[-1] + ', ' + ('an ' if low[:1] in 'aeiou' else 'a ') + p     # "Sam, nurse" -> "I'm Sam, a nurse"
        elif out and low not in ('and', 'but') and 'verb' not in pos(first)[:1] and _plain_verb_start(p, pos) == p and \
                not re.match(r"(?i)(?:love|like|enjoy|run|work|live|have|help)\b", p):
            art = '' if re.match(r"(?i)(?:a|an|the|mum|dad|mother|father|grandmother|grandfather|\d)\b", p) or p.split()[-1].endswith('s') else \
                ('an ' if p[:1].lower() in 'aeiou' else 'a ')
            out[-1] = out[-1] + ', ' + art + p             # "I'm Ann" + "retired nurse" -> "I'm Ann, a retired nurse"
        else:
            p = re.sub(r"(?i)^(?:and|but)\s+", '', p)
            plain = _plain_verb_start(p, pos)
            if plain == p and 'verb' not in pos(p.split()[0])[:1] and not re.match(r"(?i)(?:love|like|enjoy|run|work|live|have|help)\b", p):
                out.append("I'm " + ('an ' if p[:1].lower() in 'aeiou' else 'a ') + p)    # "dog mum" -> "I'm a dog mum"
                continue
            p = plain
            out.append('I ' + p[:1].lower() + p[1:])     # "works in IT" -> "I work in IT"
    return ' '.join(x.rstrip('.') + '.' for x in out)


def _plain_verb_start(p, pos):
    """ "works in IT" -> "work in IT", "teaches yoga" -> "teach yoga": a third-person verb at the start, made plain."""
    m = re.match(r"([a-z]+?)(es|s)\b", p)
    if not m or p.split()[0].endswith('ss'):
        return p
    word = m[0]
    third = lambda st: st[:-1] + 'ies' if re.search(r"[^aeiou]y$", st) else st + 'es' if re.search(r"(?:s|x|z|ch|sh|o)$", st) else st + 's'
    for stem in (m[1], m[1] + 'e', word[:-1], word[:-2], word[:-3] + 'y' if word.endswith('ies') else ''):
        if stem and third(stem) == word and 'verb' in pos(stem):
            return stem + p[m.end():]                # "rides" -> "ride", "sings" -> "sing", "teaches" -> "teach"
    return p


def _errand_for(text):
    """The occasion word names what an errand is for ("to order a birthday cake", "book a room for a retirement do"):
    the occasion word sits before a thing (a noun the dictionary knows) after an errand verb."""
    m = re.search(r"(?i)\b(?:to\s+)?(?:order|book|buy|get|reserve|hire|arrange|ask\s+(?:about|for)|pick\s+up|collect|deliver|make)\b[^.?!]{0,30}?"
                  r"\b(?:birthday|retirement|anniversary|wedding|leaving)\s+([a-z]+)", text)
    # "booking a table for 6 on Saturday for my mum's birthday": the errand's object comes first, the occasion is what it is for
    if re.search(r"(?i)\b(?:order|book|buy|reserv|hir|arrang|collect|deliver)(?:e|es|ed|ing|s)?\s+(?:a|an|the|some|two|three|\d+)?\s*[a-z]+"
                 r"\b[^.?!]{0,40}?\bfor\s+(?:my|our|the|his|her|their|(?-i:[A-Z])[a-z]+'s)\s+(?:[a-z']+\s+){0,3}?(?:birthday|retirement|anniversary|wedding|leaving)\b", text):
        return True
    if not m or m[1].casefold() in ('message', 'wish', 'wishes', 'note', 'greeting', 'greetings'):
        return False
    try:
        from . import dictionary
        found = dictionary.senses(m[1].casefold())
        return any(x[0] == 'noun' for x in (found[0] if found else []) or [])
    except Exception:
        return True


def toast(goal, ops):
    """A short toast: who it is for, the occasion, and the names the user gave."""
    m = re.search(r"(?i)\b(?:toast|speech)\b\s*(?:for|at|to)\s+(?:my|our|the)?\s*(.+?)\s*[.!?]*$", goal)
    if not m or not re.search(rf"(?i)\b{MAKE}\b", goal):
        return None
    about = m[1]
    person = re.match(r"(?i)(\w+)['’]s\s+(.+)$", about)
    who, event = (('my ' + person[1], person[2]) if person else ('', about))
    named = {}
    for op in ops:
        if op[0] in ('add',):
            plain = re.search(r"(?i)\b(?:his|her|their)\s+name\s+is\s+([A-Z][a-z]+)", op[1])
            if plain:
                named['self'] = plain[1]
                continue
            n = re.search(r"(?i)(?:her|his|their|my)?\s*(\w+)['’]s\s+name,?\s*(?:is\s+)?([A-Z][a-z]+)", op[1]) or \
                re.search(r"(?i)\b(husband|wife|partner|fiance\w*|groom|bride)\b\W+(?:is\s+)?([A-Z][a-z]+)", op[1])
            if n:
                named[n[1].casefold()] = n[2]
    partner = next((v for k, v in named.items() if k in ('husband', 'wife', 'partner', 'groom', 'bride', 'fiance', 'fiancee')), '')
    line, cheer = next(((l, c) for pat, l, c in OCCASIONS if re.search(rf"(?i){pat}", event)), ("here's to you.", 'you'))
    if named.get('self'):
        who = named['self']                       # "a toast for my best friend's birthday" + "His name is Marco"
    to = ' and '.join(x for x in (who, partner) if x) or 'you'
    lines = [f"To {to}: {line}", f"Please raise your glasses to {cheer}!"]
    if not re.search(rf"(?i)\btwo[- ]line|\b2[- ]line|\bshort\b", goal):
        lines.insert(1, "Thank you for letting us share this day with you.")
    return '\n'.join(lines)


def draft(goal, ops):
    told = toast(goal, ops)
    if told:
        return told
    req = parse_message(goal)
    if req and not (req['content'] or req['purpose']):
        occasion = next(((pat, line) for pat, line, _ in OCCASIONS if re.search(rf"(?i){pat}", goal)), None)
        if occasion:                              # "a birthday message for ...": the occasion is what it says
            word = re.search(rf"(?i){occasion[0]}", goal)[0].casefold()
            opener = {'birthday': 'Happy birthday!', 'retire': 'Happy retirement!', 'anniversary': 'Happy anniversary!'}.get(
                word, 'Congratulations!')
            req = dict(req, content=f"{opener} {occasion[1][:1].upper() + occasion[1][1:]}", purpose='wish')
    if not req or not (req['content'] or req['purpose']):
        return None
    for op in ops:
        if op[0] == 'recipient':                  # the message goes to someone else; what it says stays
            to = parse_message(f"Write a message to {op[1]}.")
            if to and (to['name'] or to['role']):
                req = dict(req, name=to['name'], role=to['role'])
    for op in ops:
        if op[0] == 'alias':                      # "my son is called Leo": the message says Leo where it said "my son"
            pat = re.compile(rf"(?i)\b{re.escape(op[1])}\b")
            req = dict(req, third=pat.sub(op[2], req.get('third') or ''), content=pat.sub(op[2], req.get('content') or ''))
    ops = [op for op in ops if op[0] != 'alias']
    kept = []
    for op in ops:
        named = re.search(r"(?i)\b(?:(?:his|her|their|the\s+\w+['’]s|my\s+\w+['’]s)\s+names?\s+(?:is|are)|(?:he|she|they)(?:\s+(?:is|are)|['’](?:s|re))\s+(?:called|named)|it'?s\s+(?:for|to))\s+"
                          r"((?-i:(?:Mr|Mrs|Ms|Miss|Dr)\.?\s+)?(?-i:[A-Z][a-z]+)(?:\s+(?:(?:and|&)\s+)?(?-i:[A-Z][a-z]+))?)", str(op[1])) if op[0] in ('add', 'fact', 'situation') else None
        if named:
            req = dict(req, name=named[1])        # "her name is Dana": who it goes to, not a line in the message
            continue
        kept.append(op)
    ops = kept
    told = ' '.join(str(op[1]) for op in ops if op[0] in ('add', 'fact'))
    missing = message_missing(dict(req, text=req['text'] + ' ' + told))
    if missing and re.search(r"(?i)name\?", missing.get('question', '')) and re.search(rf"(?i)\b{FAMILY}$|\b(?:grandma|grandpa|granny|nan|nana)$", req['role']):
        missing = None                            # "Grandma" is how the message greets her
    removed = [op for op in ops if op[0] == 'removed']
    if missing and any(re.search(r"\d{1,2}(?::\d{2})?\s*(?:am|pm)|\d:\d{2}", op[1]) for op in removed) and 'time' in missing['question']:
        missing = dict(placeholder='The time will follow.', question='')     # the user took the time out on purpose
    text = compose_message(req, ops, missing)
    if missing and missing['question']:
        return text + '\n\n' + missing['question']
    return text


# ---------------------------------------------------------------------------------------------------- results

@lru_cache(maxsize=1)
def _meat():
    try:
        return frozenset(json.loads(Path(__file__).with_name('meat_words.json').read_text(encoding='utf-8')))
    except (OSError, ValueError):
        return frozenset()


def _situation_filter(text, situation):
    """Lines that break a stated condition are dropped (a vegetarian gets no meat or fish)."""
    s = situation.casefold()
    banned = excluded_foods(situation)
    if banned:
        text = '\n'.join(ln for ln in text.split('\n')
                         if not any(re.search(rf"(?i)\b{re.escape(b)}s?\b", ln) for b in banned))
    if re.search(r"\bvegetarian|vegan|don'?t eat meat|no meat|plant-based\b", s):
        meat = _meat()
        lines = [ln for ln in text.split('\n')
                 if not any(w in meat or (w.endswith('s') and w[:-1] in meat) for w in re.findall(r"[a-z]+", ln.casefold()))]
        return '\n'.join(lines)
    return text


def _strip_offers(text):
    """A closing offer ("Want it shorter? Just say.") is not part of the result."""
    return re.sub(r"(?is)\n+\s*(?:want (?:it|me)|would you like|do you want|fill in the parts|i can make it|need it)[^\n]*\s*$", '', text).strip()


def enforce(text, ops, goal_before, goal_after):
    """The edits hold in the result: removed parts are gone, changed values are the new ones, length is kept."""
    for op in ops:
        if op[0] == 'removed':
            gone = op[2] or op[1]
            numbers = re.findall(r"\d[\d -]{4,}\d", gone)
            keys = numbers or [w for w in re.findall(r"[a-z]+", op[1].casefold()) if w not in ('my', 'the', 'a', 'an', 'our', 'phone')][-2:]
            lines = text.split('\n')
            keep = []
            for line in lines:
                if line.startswith('Checked against what you told me'):
                    keep.append(line)                 # the list of facts the plan was checked against names what is out
                    continue
                sentences = re.split(r"(?<=[.!?])\s+", line)
                sentences = [s for s in sentences if not all(k.casefold() in s.casefold() for k in keys)]
                keep.append(' '.join(sentences))
            text = '\n'.join(keep)
            text = re.sub(r"\n{3,}", '\n\n', text)
        elif op[0] == 'replace':
            old, new = op[1], op[2]
            if re.search(re.escape(old), text, re.I) and not re.search(re.escape(new), text, re.I):
                text = re.sub(re.escape(old), new.replace('\\', r'\\'), text, flags=re.I)
        elif op[0] == 'situation':
            text = _situation_filter(text, op[1])
    max_s = next((op[1] for op in ops if op[0] == 'max_sentences'), None)
    if max_s:
        # a list counts as one sentence: its items joined, the line before it introducing them
        text = re.sub(r"(?m)((?:^\s*[-*]\s+.*\n?)+)", lambda m: '; '.join(x.strip(' -*.') for x in m[0].strip().split('\n')) + '.\n', text)
        text = re.sub(r":\s*\n+\s*(?=\S)", ': ', text)
        flat = re.sub(r"\*\*|__", '', re.sub(r"\s*\n+\s*", ' ', text)).strip()
        sentences = [s for s in re.split(r"(?<=[.!?])\s+", flat) if s]
        text = ' '.join(sentences[:max_s])
    max_w = next((op[1] for op in ops if op[0] == 'max_words'), None)
    if max_w and len(text.split()) > max_w:
        sentences = re.split(r"(?<=[.!?])\s+", re.sub(r"\s*\n+\s*", ' ', text))
        while len(sentences) > 1 and len(' '.join(sentences).split()) > max_w:
            sentences.pop()
        text = ' '.join(sentences)
    return text.strip()


def _split_long(flat):
    """Long sentences broken where a new idea starts (", so", ", and", "; ", ", which"), each part a sentence of its own."""
    out = []
    for s in re.split(r"(?<=[.!?])\s+", flat):
        if len(s.split()) > 16:
            parts = re.split(r",?\s+(?=so\s+(?:if|it|that|you|they|the|next)\b)|;\s+|,\s+(?=and\s+(?:then\s+)?(?:it|they|releases?|makes?|keeps?|uses?)\b)|,\s+(?:which|who)\s+", s)
            if len(parts) > 1:
                fixed = []
                for k, part in enumerate(parts):
                    part = part.strip(' ,.')
                    if k and re.match(r"(?i)and\s+", part):
                        part = re.sub(r"(?i)^and\s+", '', part)
                        part = 'It ' + part if re.match(r"(?i)(?:releases?|makes?|keeps?|uses?)\b", part) else part
                    elif k and not re.match(r"(?i)(?:so|it|they|this|that|these|the|a|an|as|if|when|because|most|many|some|you|we|i)\b", part):
                        part = 'It ' + part           # the ", which ..." part says something about what came before
                    if part:
                        fixed.append(part[:1].upper() + part[1:] + '.')
                out += fixed
                continue
        out.append(s)
    return ' '.join(out)


def _simplify(text, keep=4):
    """Keep the plainest sentences (short words, no brackets or jargon) in their order."""
    flat = re.sub(r"\*\*|__", '', re.sub(r"\s*\n+\s*", ' ', text))
    flat = re.sub(r"\s*\([^)]*\)", '', flat)
    if keep >= 4:
        flat = _split_long(flat)
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", flat) if len(s.split()) >= 4]

    def hardness(s):
        words = re.findall(r"[A-Za-z]+", s)
        return sum(len(w) > 8 for w in words) / max(1, len(words)) + len(words) / 60
    ranked = sorted(range(len(sentences)), key=lambda i: hardness(sentences[i]))[:keep]
    out = ' '.join(sentences[i] for i in sorted(ranked))
    # one pass over all hard words at once, so a gloss is never glossed again ("molecules" -> "tiny particles" stays)
    table = {}
    for hard, plain in PLAIN_WORDS:
        table.setdefault(hard, plain)
    pattern = re.compile(r"\b(?:" + '|'.join(f"(?P<g{k}>{h})" for k, h in enumerate(sorted(table, key=len, reverse=True))) + r")\b", re.I)
    ordered = sorted(table, key=len, reverse=True)

    def swap(m):
        p = table[ordered[int(m.lastgroup[1:])]]
        # a gloss whose words are already beside the hard word ("green chlorophyll", "glucose, a sugar") would repeat them
        near = (m.string[max(0, m.start() - 30):m.start()] + ' ' + m.string[m.end():m.end() + 30]).casefold()
        core = [w for w in re.findall(r"[a-z]{3,}", p.casefold()) if w not in ('the', 'and', 'for', 'from', 'that', 'with', 'special', 'its', 'body')]
        if any(re.search(rf"\b{w}", near) for w in core):
            return m[0]
        return p[:1].upper() + p[1:] if m[0][:1].isupper() else p
    return pattern.sub(swap, out)


PLAIN_WORDS = [  # long words with everyday equivalents; applied when the user asks for it simpler
    ('approximately', 'about'), ('purchase', 'buy'), ('purchases', 'buys'), ('obtain', 'get'), ('require', 'need'),
    ('requires', 'needs'), ('sufficient', 'enough'), ('additional', 'extra'), ('individuals', 'people'), ('however', 'but'),
    ('therefore', 'so'), ('consequently', 'so'), ('assist', 'help'), ('commence', 'start'), ('utili[sz]e', 'use'),
    ('instalments', 'payments'), ('installments', 'payments'), ('as security', 'as a promise'), ('residence', 'home'),
    ('approximately', 'about'), ('numerous', 'many'), ('demonstrate', 'show'), ('substantial', 'big'),
    ('subsequently', 'later'), ('in order to', 'to'), ('prior to', 'before'), ('the lender', 'the bank'),
    ('lenders', 'banks'), ('photovoltaic', 'solar'), ('generate', 'make'), ('generates', 'makes'), ('convert', 'turn'),
    ('converts', 'turns'), ('electrons', 'tiny charged bits (electrons)'),
    # science words with a child-level gloss: the plain meaning, the word kept in brackets the first time
    ('immune system', "body's defence system"), ('memory cells', 'cells that remember it'), ('recognise', 'spot'), ('recognize', 'spot'),
    ('chlorophyll', 'green colouring (chlorophyll)'), ('glucose', 'sugar'), ('carbon dioxide', 'a gas from the air (carbon dioxide)'),
    ('by-product', 'leftover'), ('absorbing', 'soaking up'), ('absorbs', 'soaks up'), ('absorb', 'soak up'), ('evaporates', 'turns to gas'),
    ('compressor', 'pump'), ('refrigerant', 'special liquid'), ('molecules', 'tiny particles'), ('particles', 'tiny bits'),
    ('atmosphere', 'air around the Earth'), ('organism', 'living thing'), ('organisms', 'living things'), ('nutrients', 'food'),
    ('significantly', 'a lot'), ('respond', 'react'), ('responds', 'reacts'), ('approximately', 'about'), ('in general', 'overall'),
    ('combines', 'mixes'), ('releases', 'gives off'), ('harmless', 'safe')]


def _as_question(goal):
    """'Explain why the sky is blue' -> 'Why is the sky blue?'; 'Explain how vaccines work' -> 'How do vaccines work?';
    'Explain compound interest' -> 'What is compound interest?'."""
    m = re.match(r"(?i)\s*(?:please\s+)?(?:can you\s+|could you\s+)?(?:explain|describe)(?:\s+to\s+me)?\s+(.+?)\s*[.?!]*\s*$", goal)
    if not m:
        return None
    rest = m[1]
    why = re.match(r"(?i)(why|how|what|when|where)\s+(.+?)\s+(is|are|was|were|can|could|will|does|do)\s+(.+)$", rest)
    if why:
        return f"{why[1].capitalize()} {why[3]} {why[2]} {why[4]}?"
    how = re.match(r"(?i)(why|how)\s+(.+?)\s+(\w+?)(s?)$", rest)
    if how:
        aux = 'does' if how[4] else 'do'
        return f"{how[1].capitalize()} {aux} {how[2]} {how[3]}?"
    if re.match(r"(?i)(?:how|why|what|when|where|the difference)\b", rest):
        return rest[:1].upper() + rest[1:] + '?'
    return f"What is {rest}?"


def _answer(assistant, text, n=1, seed=None, mode='chat'):
    token = _ACTIVE.set(True)
    try:
        got = assistant.respond([dict(role='user', content=text)], n=n, seed=seed, mode=mode)
    except Exception:
        got = None
    finally:
        _ACTIVE.reset(token)
    if not isinstance(got, dict) or FAILED.search(str(got.get('response', ''))):
        return None
    return got


def _example(assistant, goal, example, previous, seed):
    """A worked example: the goal's operation on the user's numbers, or its explanation applied to the named thing."""
    topic = re.sub(r"(?i)^\s*(?:please\s+)?(?:explain|describe|tell me)\s+(?:how\s+to\s+|how\s+|what\s+|why\s+)?", '', goal).strip(' .?!')
    candidates = []
    convert = re.match(r"(?i)(?:to\s+)?convert\s+(\w+)\s+(?:to|into)\s+(\w+)", topic)
    number = re.search(r"\d[\d,.]*", example)
    if convert and number:
        candidates.append(f"Convert {number[0]} degrees {convert[1]} to {convert[2]}" if re.search(r"(?i)degree|celsius|fahrenheit|kelvin", goal)
                          else f"Convert {number[0]} {convert[1]} to {convert[2]}")
    if number:
        candidates += [f"{topic} {example}", f"What is {example} {topic}?", f"{example} {topic}"]
    if number and re.search(r"(?i)interest", goal) and re.search(r"%|percent", example):
        worked = _interest_example(example, simple=bool(re.search(r"(?i)\bsimple\s+interest", goal)))
        if worked:                                 # the user's own numbers, worked out exactly
            return worked
    for c in candidates:
        got = _answer(assistant, c, seed=seed)
        if got and re.search(r"\d", got['response']) and number[0].replace(',', '') in got['response'].replace(',', ''):
            return got['response']
    if number and re.search(r"(?i)\b(?:mortgage|loan|borrow\w*|repay\w*)\b", goal + ' ' + example):
        return _loan_example(example)
    if number and re.search(r"(?i)interest", goal):
        return _interest_example(example)
    place = re.search(r"(?i)(?:my (?:city|town|country|home)|about|of|in|from)\s*,?\s*([A-Z][\w.-]*(?:\s+[A-Z][\w.-]*)*)", example)
    if place and previous:
        return _apply_to_instance(previous, place[1])
    return None


def _example_from(text):
    """"Give me an example with numbers" after an explanation that already holds a rate and an amount: that rate applied
    to that amount year by year, so the example is the explanation's own, worked a few steps further."""
    flat = re.sub(r"\*\*|__", '', text)
    for sentence in re.split(r"(?<=[.!?])\s+", flat):
        r = re.search(r"(\d+(?:\.\d+)?)\s*(?:%|percent)", sentence)
        p = re.search(r"([$£€])\s?(\d[\d,]*(?:\.\d+)?)", sentence)
        if not (r and p):
            continue
        rate, sym, amount = float(r[1]) / 100, p[1], float(p[2].replace(',', ''))
        rising = re.search(r"(?i)\b(?:price|cost|costs|inflation|rent|bill)", sentence)
        lines, value = [], amount
        for year in range(1, 4):
            value *= 1 + rate
            lines.append(f"- After {year} year{'s' * (year != 1)}: {sym}{value:,.2f}")
        what = ("something that costs" if rising else "an amount of")
        end = (f"So after 3 years the same things cost {sym}{value - amount:,.2f} more, and {sym}{amount:,.0f} buys only about "
               f"{sym}{amount * amount / value:,.2f} worth of what it bought at the start." if rising else
               f"So after 3 years {sym}{amount:,.0f} has become {sym}{value:,.2f}.")
        return (f"Example: {what} {sym}{amount:,.0f} today, with {r[1]}% a year:\n\n" + '\n'.join(lines) + f"\n\n{end}")
    return None


def _interest_example(example, simple=False):
    """Interest worked out for the principal, rate and term the user gave (three years when no term is given): compound
    adds each year's interest to the balance, simple pays it on the principal only."""
    p = re.search(r"[$£€]\s?(\d[\d,]*(?:\.\d+)?)", example) or re.search(r"(?<![\d.])(\d[\d,]*(?:\.\d+)?)(?!\s*(?:%|percent|years?|yrs?))", example)
    r = re.search(r"(\d+(?:\.\d+)?)\s*(?:%|percent)", example)
    if not p or not r:
        return None
    y = re.search(rf"(?i)\b({NUM})\s*(?:-|\s)?(?:years?|yrs?)\b", example)
    years = _int(y[1]) if y else 3
    if not years or years > 60:
        return None
    sym = (re.search(r"[$£€]", example) or [''])[0]
    from decimal import Decimal, ROUND_HALF_UP
    cents = lambda v: Decimal(str(v)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    money = lambda v: f"{cents(v):,.0f}" if cents(v) == cents(v).to_integral_value() else f"{cents(v):,.2f}"
    principal, rate = float(p[1].replace(',', '')), float(r[1]) / 100
    if simple:
        yearly = principal * rate
        return (f"Example: {sym}{money(principal)} at {r[1]}% simple interest for {years} year{'s' * (years != 1)}.\n\n"
                f"- Interest each year: {sym}{money(principal)} × {r[1]}% = {sym}{money(yearly)}, the same every year because it is "
                f"always worked out on the original {sym}{money(principal)}.\n"
                f"- Total interest: {sym}{money(yearly)} × {years} = {sym}{money(yearly * years)}.\n"
                f"- At the end you have {sym}{money(principal + yearly * years)}.")
    lines, amount = [], principal
    for year in range(1, years + 1):
        interest = amount * rate
        amount += interest
        if year <= 5 or year == years:
            lines.append(f"- Year {year}: {sym}{money(amount - interest)} earns {sym}{money(interest)}, so you have {sym}{money(amount)}.")
        elif year == 6:
            lines.append("- ...")
    flat = principal * (1 + years * rate)
    return (f"Example: {sym}{money(principal)} at {r[1]}% a year for {years} year{'s' * (years != 1)}, with the interest added each year:\n\n"
            + '\n'.join(lines) +
            f"\n\nAfter {years} year{'s' * (years != 1)} you have {sym}{money(amount)}. Without compounding (interest on the "
            f"{sym}{money(principal)} only) you would have {sym}{money(flat)}; the extra {sym}{money(amount - flat)} is interest earned on interest.")


def _loan_example(example):
    """Monthly repayment for the amount the user gave; the rate and term are the user's if given, otherwise stated
    assumptions, and the reply asks for the real ones."""
    p = re.search(r"([$£€])?\s?(\d[\d,]*(?:\.\d+)?)\s*(k|thousand|million|m)?\b", example)
    if not p:
        return None
    sym = p[1] or ''
    amount = float(p[2].replace(',', '')) * {'k': 1e3, 'thousand': 1e3, 'million': 1e6, 'm': 1e6}.get((p[3] or '').casefold(), 1)
    r = re.search(r"(\d+(?:\.\d+)?)\s*%", example)
    y = re.search(r"(\d+)[- ]?(?:years?|yrs?)", example)
    long_loan = re.search(r"(?i)\bmortgage|house|home\b", example) or amount >= 50000
    rate, years = (float(r[1]) if r else 5.0), (int(y[1]) if y else 25 if long_loan else 1)   # no term given: one year shows the rate plainly
    i, n = rate / 100 / 12, years * 12
    pay = amount * i / (1 - (1 + i) ** -n)
    total = pay * n
    first = amount * i
    assumed = [] if r and y else [x for x in (None if r else f"{rate:g}% a year", None if y else f"{years} year{'s' * (years != 1)}") if x]
    note = f" (assuming {' over '.join(assumed)}; rates and terms vary)" if assumed else ''
    stated = f" at {rate:g}% a year over {years} year{'s' * (years != 1)}" if not assumed else ''
    text = (f"Example: you borrow {sym}{amount:,.0f}{stated}{note}.\n\n"
            + (f"- Over one year the rate alone is about {sym}{amount * rate / 100:,.0f} of interest on the full {sym}{amount:,.0f}; "
               f"paid back in equal monthly amounts it costs less, because the balance falls each month.\n" if years == 1 else '') +
            f"- Monthly payment: about {sym}{pay:,.0f}, the same every month for {years} year{'s' * (years != 1)} ({n} payments).\n"
            f"- In the first month about {sym}{first:,.0f} of that is interest and {sym}{pay - first:,.0f} pays down the loan; "
            f"each month the interest part shrinks and the repayment part grows.\n"
            f"- In total you repay about {sym}{total:,.0f}: the {sym}{amount:,.0f} borrowed plus {sym}{total - amount:,.0f} interest.")
    if assumed:
        text += ("\n\nOver how long would you repay it? I'll redo the numbers for that term." if r and not y else
                 "\n\nWhat interest rate and term are you looking at? I'll redo the numbers with yours.")
    return text


def _apply_to_instance(text, thing):
    """An explanation's definitions restated for one named instance: "Weather is what the air is doing now" ->
    "In Chicago, weather is what the air is doing now"."""
    flat = re.sub(r"\*\*|__", '', text)
    defs = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", flat)
            if re.match(r"\s*[A-Z][a-z]+(?:\s+[a-z]+)?\s+(?:is|are|means)\b", s.strip()) and not re.search(r'"', s)]
    if len(defs) < 2:
        return None
    lines = []
    for d in defs[:2]:
        lines.append(f"In {thing}, {d[:1].lower()}{d[1:]}")
    terms = [re.match(r"\s*([A-Z][a-z]+)", d)[1].casefold() for d in defs[:2]]
    lines.append(f"So a single cold, rainy or hot day in {thing} is its {terms[0]}; what {thing} is usually like in each season, "
                 f"averaged over about 30 years, is its {terms[1]}.")
    return '\n\n'.join(lines)


# ---------------------------------------------------------------------------------------------------- plans

def _plan_units(goal):
    m = re.search(rf"(?i)\b({NUM})[- ](day|week|month)s?\b", goal)
    if m:
        return _int(m[1]), m[2].casefold()
    if re.search(r"(?i)\bweekly\b|\ba week\b|\beach week\b", goal):
        return 7, 'day'
    if re.search(r"(?i)\bweekend\b", goal):
        return 2, 'day'
    return None, None


def _amount(goal):
    m = re.search(rf"(?i)\b({NUM})[- ](minutes?|mins?|hours?)\b(?:\s+(?:a|each|per|every)\s+(day|session|time|workout)|\s+each\b)?", goal)
    return m[0] if m else ''


def _user_items(goal):
    """The things the user listed for the plan: "one museum, one day trip, and a food market"."""
    m = re.search(r"(?i)(?::|\bwith\b|\bincluding\b)\s*(.+?)\s*[.?!]?\s*$", goal)
    if not m:
        return []
    if re.match(rf"(?i)\s*(?:my|our|his|her|their)\s+(?:{FAMILY}|aunt|uncle|auntie|cousin|nan|nana|gran|granny|grandad|grandparents|parents|in-laws|friends?|partner|colleagues?|kids|children|boyfriend|girlfriend|family|team|class|group)\b|\s*(?-i:[A-Z][a-z]+)\s*(?:,|$|\s+and\b)", m[1]):
        return []                                 # "with my aunt, she walks with a stick": who is coming, not things to fit in
    items = re.split(r",\s*(?:and\s+)?|\s+and\s+", m[1])
    out = []
    for item in items:
        item = re.sub(rf"(?i)^(?:one|a|an|some|{NUM})\s+", '', item.strip())
        if item and len(item.split()) <= 4 and not re.search(rf"(?i)\b{NUM}[- ]?(?:days?|weeks?|minutes?|hours?)\b|\bno\b|equipment|wake|leave", item):
            out.append(item)
    return out


def _subjects(goal):
    """ "for maths, English and science, science is my weakest" -> (['maths', 'English', 'science'], 'science')."""
    m = re.search(r"(?i)\b(?:for|in|on)\s+((?:[A-Za-z]+\s*,\s*)+[A-Za-z]+\s*,?\s+and\s+[A-Za-z]+|[A-Za-z]+\s+and\s+[A-Za-z]+)\b(?=\s*(?:[,.;]|$|\s+(?:in|over|before|by|with)\b))", goal)
    if not m:
        return [], None
    items = [x.strip() for x in re.split(r"\s*,\s*(?:and\s+)?|\s+and\s+", m[1]) if x.strip()]
    if len(items) < 2 or any(len(x.split()) > 2 or x.casefold() in ('me', 'my', 'us', 'the', 'a') for x in items):
        return [], None
    weak = re.search(r"(?i)\b([A-Za-z]+)\s+is\s+my\s+(?:weakest|worst|hardest|weak\s+spot)\b|\bstruggl\w*\s+(?:most\s+)?with\s+([A-Za-z]+)|"
                     r"\bweakest\s+(?:subject\s+)?is\s+([A-Za-z]+)|\b(?:worst|weakest|weak|least\s+confident)\s+(?:at|in|with)\s+([A-Za-z]+)", goal)
    weak = next((g for g in (weak.groups() if weak else ()) if g), None)
    weak = next((x for x in items if weak and x.casefold() == weak.casefold()), None)
    return items, weak


def _multi_study(goal, items, weak, units, unit):
    n = units or 5
    label = (unit or 'day').capitalize()
    amount = _amount(goal) or 'two sessions a day'
    phases = ['learn or re-read the main topics and make short notes', 'practice questions on each topic',
              'a timed past paper or test, then mark it', 'redo the questions you got wrong', 'a last light review of your notes']
    order = []
    others = [x for x in items if x != weak]
    k = 0
    for i in range(n):
        pair = [weak, others[k % len(others)]] if weak else [items[(2 * i) % len(items)], items[(2 * i + 1) % len(items)]]
        k += 1
        order.append(pair)
    lines = [f"**{n}-{unit or 'day'} revision plan: {', '.join(items[:-1])} and {items[-1]}** ({amount})" +
             (f", with extra time on {weak}" if weak else '') + ':', '']
    for i, pair in enumerate(order):
        phase = phases[min(len(phases) - 1, i * len(phases) // n)]
        first = f"{pair[0]} (longer session)" if weak and pair[0] == weak else pair[0]
        lines.append(f"{i + 1}. **{label} {i + 1}**: {first}: {phase}; {pair[1]}: {phase}.")
    lines += ['', (f"{weak[:1].upper() + weak[1:]} gets a session every {unit or 'day'}; the others take turns. " if weak else '') +
              "Keep a list of every question you get wrong and start each session by redoing two of them."]
    return '\n'.join(lines)


def _study_plan(goal, units, unit):
    items, weak = _subjects(goal)
    if len(items) >= 2:
        return _multi_study(goal, items, weak, units, unit)
    subject = re.search(r"(?i)\b(?:to learn|learn|to prepare for|prepare for|to pass|pass|for)\s+(?:a|an|the|my|some)?\s*(.+?)(?:,|\s+in\s+\d|\s+\d+\s+(?:minutes|hours)|$)", goal)
    subject = re.sub(rf"(?i)^(?:(?:{NUM}[- ](?:weeks?|days?|months?)|plan|to|prepare\s+for|learn|pass|revise\s+for|for|a|an|the|my|some)\s+)+", '',
                     (subject[1] if subject else 'the test')).strip(' .')
    amount = _amount(goal) or 'a set time each day'
    if re.search(r"(?i)\blearn", goal) and not re.search(r"(?i)\b(?:exam|test|revis)", goal):
        phases = [('Foundations', f"the first basics of {subject}: the most common words, rules or moves, a few each day; review yesterday's before adding new ones"),
                  ('Build up', "add a little each day and practise it out loud or by hand, not only by reading"),
                  ('Use it', f"do something real with {subject} each day: a short conversation, exercise or small project"),
                  ('Fill the gaps', "go back to what still feels hard and practise just that"),
                  ('Review', "go over everything once, and note what you want to learn next")]
        return _phases(goal, subject, amount, phases, units, unit, 'Keep each session short and daily; a little every day sticks better than one long session.')
    phases = [('Learn the basics', f"go through the official material for the {subject} topic by topic; make short notes"),
              ('Work through the topics', "cover the remaining topics and do practice questions on each one as you finish it"),
              ('Practise under test conditions', "do full timed practice tests and mark them; list the questions you got wrong"),
              ('Fix weak areas', "go back over the topics you scored lowest on and redo those questions"),
              ('Final review', "one or two last mock tests, light revision, and a good night's sleep before the test")]
    return _phases(goal, f"the {subject}", amount, phases, units, unit,
                   'Short daily sessions beat one long one; keep a note of every question you get wrong.')


def _phases(goal, subject, amount, phases, units, unit, closing):
    n = units or 2
    label = unit.capitalize() if unit else 'Week'
    lines = [f"**{n}-{unit or 'week'} plan for {subject}** ({amount}):", '']
    for i in range(n):
        lo, hi = i * len(phases) // n, max(i * len(phases) // n + 1, (i + 1) * len(phases) // n)
        steps = '; then '.join(f"{p[0].lower()}: {p[1]}" for p in phases[lo:hi])
        lines.append(f"{i + 1}. **{label} {i + 1}**: {steps[:1].upper() + steps[1:]}.")
    lines.append('')
    lines.append(f"Each day: {amount}. {closing}")
    return '\n'.join(lines)


ROUTINE_STEPS = [('Wake up', 0), ('Wash and get dressed', 15), ('Breakfast', 15), ('Brush teeth', 5),
                 ('Pack bags and check what is needed for the day', 5), ('Shoes and coats on', 5), ('Leave', 0)]


def _routine(goal):
    times = re.findall(r"(?i)\b(?:wake|up|get up|start)\w*\s+(?:at\s+)?(\d{1,2}(?::\d{2})?)\b.*?\b(?:leave|out|go|done|finish)\w*\s+(?:at\s+|by\s+)?(\d{1,2}(?::\d{2})?)\b", goal)
    if not times:
        return None
    start, end = times[0]

    def minutes(t):
        h, _, m = t.partition(':')
        return int(h) * 60 + int(m or 0)
    a, b = minutes(start), minutes(end)
    if b <= a:
        return None
    total = b - a
    need = sum(d for _, d in ROUTINE_STEPS)
    scale = min(1.0, total / need) if need else 1
    lines, t = [f"**School-day morning** ({start} to {end}):", ''], a
    for i, (step, dur) in enumerate(ROUTINE_STEPS):
        clock = f"{t // 60}:{t % 60:02d}"
        if step == 'Leave':
            clock, t = f"{b // 60}:{b % 60:02d}", b
        lines.append(f"{i + 1}. **{clock}**: {step}")
        t += int(round(dur * scale))
    lines += ['', 'Lay out clothes and pack bags the night before to save ten minutes in the morning.']
    return '\n'.join(lines)


def _plan_fix(text, goal, ops):
    """The plan keeps the user's own items and unit count: missing items are added, extra units cut."""
    units, unit = _plan_units(goal)
    if units and unit == 'day':
        heads = list(re.finditer(r"(?im)^\s*(?:\*\*)?day\s+(\d+)\b", text))
        cut = next((h.start() for h in heads if int(h[1]) > units), None)
        if cut is not None:
            tail = re.search(r"(?is)\n\s*\n\s*\*\*tips\*\*.*$", text[cut:])
            text = text[:cut].rstrip() + ('\n\n' + tail[0].strip() if tail else '')
    amount = _amount(goal)
    if amount and re.search(r"(?i)\b(?:at most|no more than|max(?:imum)?|up to|under)\s+" + re.escape(amount.split()[0]), goal):
        amount = ''
    if amount:
        number, unit = re.match(r"(\S+)[- ](\w+)", amount).groups()
        if not re.search(rf"(?i)\b{re.escape(number)}[- ]{re.escape(unit[:3])}", text):
            unit = unit if unit.endswith('s') or number in ('1', 'one') else unit + 's'
            text = f"Each session: about {number} {unit}.\n\n" + text
    removed = [op[1].casefold() for op in ops if op[0] == 'removed']
    for item in _user_items(goal):
        key = item.casefold().split()[-1]
        if any(key in r for r in removed):
            continue
        if not re.search(rf"(?i)\b{re.escape(key)}", text):
            days = list(re.finditer(r"(?im)^\s*(?:\*\*)?day\s+(\d+)\b[^\n]*", text))
            if days:
                last = days[-1]
                text = text[:last.end()] + f" Also: {item}." + text[last.end():]
            else:
                text += f"\n- {item[:1].upper() + item[1:]}"
    return text


def _plan_subject(goal):
    """What "plan" is used on as a verb: "Plan my son's 8th birthday party" -> "birthday party". "plan for two people"
    and "plan to prepare for a 5k" name no subject (the noun use, "a meal plan for two", is read by the layouts)."""
    return re.search(r"(?i)\bplan\s+(?!(?:for|to|with|that|out|on|in|of|which|where|around|ahead)\b)(?:(?:my|our|the|a|an|some)\s+)?"
                     r"(?:\w+['’]s\s+)?(?:[\d-]+\w*\s+)?([a-z][\w-]*(?:\s+[a-z][\w-]*){0,3}?)(?:[,.;:!?]|\s+(?:at|for|with|in|on|from|this|"
                     r"next|to|that|so|and|but)\s+|$)", goal)


def _about(subject, text, goal=''):
    """A plan is about its subject when it names one of the subject's own words (by stem: "meals" ~ "meal") or the
    place or name the request gave ("a 2-day trip to Lisbon": a plan for Lisbon is that trip)."""
    words = [w for w in re.findall(r"[a-z]{3,}", subject.casefold()) if w not in ('day', 'days', 'week', 'weeks', 'the', 'and', 'new')]
    places = [w.casefold() for w in re.findall(r"(?<=[a-z,] )[A-Z][a-z]{2,}", goal)]
    low = text.casefold()
    if any(p[:5] in low for p in places):
        return True
    hit = sum(w.rstrip('s')[:5] in low for w in words)
    return not words or hit >= (len(words) if len(words) <= 2 else -(-2 * len(words) // 3))   # "birthday party", not any party


def plan(assistant, goal, ops, seed=None):
    units, unit = _plan_units(goal)
    situation = ' '.join(op[1] for op in ops if op[0] == 'situation')
    asked = goal if not situation else f"{goal.rstrip('.!?')} ({situation})"
    skip = [op[1] for op in ops if op[0] == 'removed']
    from . import plan_layout as L
    layout_ops = list(ops) + [('removed', s_, s_) for s_ in skip]
    excluded_items = [op[1] for op in ops if op[0] == 'exclude']
    banned = excluded_foods(goal + '. ' + situation + ''.join(f". no {x}" for x in excluded_items))
    text = (L.care_routine(goal, situation) or L.road_trip(goal, situation) or L.spend_cut(goal, situation) or L.trip(goal, situation, excluded_items) or L.menu(goal, situation) or L.budget_split(goal, situation) or _topic_list(goal, situation)
            or _meal_plan(goal, units, situation) or L.meals(goal, layout_ops, banned)
            or L.money_plan(goal) or L.rota(goal, layout_ops) or _run_plan(goal, units) or L.sessions(goal, layout_ops)
            or _cleaning(goal, skip) or _timeline(goal) or _task_reader(goal))
    if text is None and re.search(r"(?i)\b(?:study|revision|revise|exam|test|homework)\b", goal) and len(_subjects(goal)[0]) >= 2:
        text = _study_plan(goal, units, unit or 'day')     # several subjects to fit around each other: their own layout
    subject = _plan_subject(goal)
    if text is not None and subject and not _about(subject[1], text, goal):
        text = None                               # a plan about something else is not this plan
    if text is None:
        # the planner's own phases for this kind of goal, or the offline card that fits the task's goal and steps,
        # come before a general answer to the request
        text = _schema_plan(goal)
    if text is None:
        first = re.split(r"(?<=[.!?])\s+", goal.strip())[0]   # the request itself: the engine handles the facts after it
        asked = first if not situation else f"{first.rstrip('.!?')} ({situation})"
        got = _answer(assistant, asked, seed=seed) or (_answer(assistant, first, seed=seed) if situation else None)
        text = got['response'] if got and _plans(got['response']) and _fits_plan(goal, got['response']) else None
        if text is not None and subject and not _about(subject[1], text, goal):
            text = None
        if text is not None and not subject:
            # an answer that names nothing of what is being planned is general planning advice: the topic's own steps first
            from . import planner
            core = planner.goal_text(re.split(r"(?<=[.!?])\s+|,\s+(?=(?:can|could|help|please|plan)\b)", goal.strip())[0])
            words = [w for w in re.findall(r"[a-z]{4,}", core.casefold()) if w not in ('help', 'plan', 'make', 'this', 'that', 'next', 'week', 'weekend', 'with', 'want', 'need')]
            if words and not any(planner._base_verb(w)[:5] in text.casefold() for w in words):
                text = None
    if text is None or re.search(r"(?i)\*\*Define done\*\*|Define done", text or ''):
        text = _schema_plan(goal) or (None if text and 'Define done' in text else text)
    if text is None:
        if re.search(r"(?i)\b(?:study|revision|revise|exam|test|learn|learning|practi[sc]e)\b", goal):
            text = _study_plan(goal, units, unit or 'week')
    if text is None:
        # no layout for this kind of plan: the general advice on it, laid out as a checklist to work through
        asks = ([f"How do I plan a {subject[1]}?"] if subject else []) + [re.sub(r"(?i)^(?:help me|can you|could you|please)\s+", '', goal)]
        for q in asks:
            got = _answer(assistant, q, seed=seed)
            # asked about the subject itself, the answer need only name its head noun ("party" for "birthday party")
            if got and not FAILED.search(got['response']) and (not subject or _on_topic('what is ' + subject[1].split()[-1], got['response'])):
                text = L.as_checklist(_strip_offers(got['response']))
                break
    if text is None:
        # a counted goal by a date with nothing else to lay out: the arithmetic is the plan
        from . import plan_engine as E
        record = goal + ' ' + ' '.join(str(op[1]) for op in ops if op[0] in ('situation', 'fact'))
        counted = E.count_plan(E.constraints(record, ops))
        if counted:
            return counted[0] + ('\n\n' + counted[1] if counted[1] else '')
        return _plan_missing(goal, ops)
    if any(op[0] == 'format' and op[1] == 'checklist' for op in ops) and '- [ ]' not in text:
        text = L.as_checklist(text) or text
    text = _plan_fix(_strip_offers(text), goal, ops)
    if not _plans(text):
        return None
    from . import plan_engine as E
    record = goal + ' ' + ' '.join(str(op[1]) for op in ops if op[0] in ('situation', 'fact'))
    # the plan laid on the recorded hard constraints and checked against them on its structure
    return E.apply(text, record, ops) if text else text


def _plan_missing(goal, ops):
    """No steps offline for this goal: keep what was said, say what is missing, ask for it once (no general checklist)."""
    from . import planner, plan_engine as E
    first = re.split(r"(?<=[.!?])\s+|,\s+(?=(?:what|how|when|can|could|help|please|plan)\b)", goal.strip())[0]
    topic = planner.goal_text(first).strip(' .,!?')
    topic = re.sub(r"(?i)\s+(?:in|by|before|until|on|this|next)\s+(?:the\s+)?(?:end\s+of\s+)?(?:january|february|march|april|may|june|july|"
                   r"august|september|october|november|december|spring|summer|autumn|fall|winter|weekend|week|month|year)\b", '', topic)
    if not topic or len(topic.split()) > 14:
        return None
    when = re.search(r"(?i)\b(?:in|by|before|until|on|this|next)\s+(?:the\s+)?(?:end\s+of\s+)?(?:january|february|march|april|may|june|july|"
                     r"august|september|october|november|december|monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
                     r"spring|summer|autumn|fall|winter|weekend|week|month|year)\b", goal)
    facts = [str(op[1]) for op in ops if op[0] in ('fact', 'situation')]
    facts += [f.strip(' .') for f in re.split(r"(?<=[.!?])\s+", goal.strip())[1:] if f.strip(' .') and f.strip(' .') not in facts]
    kept = ([f"the date ({when[0]})"] if when else []) + [E._you(f) for f in facts]
    back = " and I'll lay them out backwards from " + re.sub(r'(?i)^(?:in|by|before|until|on)\s+', '', when[0]) + ", in order, with dates" if when \
        else " and I'll put them in order with a date for each"
    if re.search(r"(?i)\bwhat\s+to\b|^(?:plant|grow|sow|pack|cook|buy|bring|take|make|book|see)\b", first if re.search(r"(?i)\bwhat\s+to\b", first) else topic):
        # choosing what to do is the missing knowledge itself: say so and ask for the candidates
        out = (f"I don't have tested offline knowledge to decide what to {topic}, so I won't guess. "
               f"Which ones are you considering? Give me two or three and I'll check each against what you've told me.")
    else:
        out = (f"I don't have tested offline steps for **{topic}**, so I won't invent the order of the work. "
               f"What are the main jobs involved, and roughly how long does each take? Tell me those{back}.")
    if kept:
        out += "\n\nKept so far: " + '; '.join(kept) + '.'
    return out


def _schema_plan(goal):
    """The ordered phases of a known kind of goal (moving, a race, a language) or of the offline card on the topic, laid on
    the time window the user gave."""
    from . import planner
    first = re.split(r"(?<=[.!?])\s+", goal.strip())[0]
    core = re.sub(r"(?i)^\s*(?:please\s+)?(?:can you\s+|could you\s+)?(?:help me\s+)?(?:plan|make (?:me |us )?(?:a |an )?(?:plan|to-?do list|list|schedule|routine)(?: (?:for|to))?)\s+", '', first)
    core = re.sub(r"(?i)^(?:make|give|create|write|build|draw up)\s+(?:me|us)\s+(?:a|an)\s+(?:[\w-]+\s+){0,3}?(?:plan|schedule|routine|programme|program)\s+(?:to|for)\s+", '', core)
    core = re.sub(r"(?i)^(?:i|we)\s+(?:want|need|would like|'d like|have)\s+to\s+", '', core)
    core = re.sub(r"(?i)^(?:please\s+)?(?:can you\s+|could you\s+)?help\s+(?:me|us)\s+(?:to\s+)?(?!plan\b)", '', core)
    span = planner.SPAN.search(first) or planner.LENGTH.search(first)
    keep = f" over {span[1]} {span[2]}s" if span and not planner.SPAN.search(core) else ''   # the window survives the rewording
    got = planner.plan(f"help me plan {core}{keep}. {goal[len(first):].strip()}".strip())
    if got and got[0] != 'general':
        return got[1]
    return None


def _task_reader(goal):
    """The authored plan readers (workouts, city days) asked directly with the edited goal."""
    try:
        from . import chat_tasks
        got = chat_tasks.reply(goal, [])
    except Exception:
        got = None
    if isinstance(got, dict) and _plans(str(got.get('response', ''))) and _fits_plan(goal, got['response']):
        return got['response']
    return None


def _fits_plan(goal, text):
    """A plan over N days or weeks is laid out by day or week, not as general tips."""
    units, unit = _plan_units(goal)
    if units and unit in ('week', 'month') and not re.search(rf"(?i)\b{unit}\s+1\b", text):
        return False
    if len([v for v in _values(goal) if v[0] == 'clock']) >= 2 and \
            len(re.findall(r"(?im)^\s*(?:[-*•]|\d+[.)])?\s*\**\d{1,2}(?::\d{2})?\s*(?:am|pm)?\**\s*[:–-]", text)) < 2:
        return False                                  # "from 2pm to 4pm": the plan says what happens when
    stamps = [_clock_value(t)[0] for t in re.findall(r"(?im)^\s*(?:[-*•]|\d+[.)])?\s*\**(\d{1,2}(?::\d{2})?\s*(?:am|pm)?)\**\s*[:–-]", text)]
    stamps = [t for t in stamps if t is not None]
    if any(b < a for a, b in zip(stamps, stamps[1:])):
        if not any(a >= 720 and b < 720 for a, b in zip(stamps, stamps[1:])) or len(stamps) > 2:
            return False                              # times out of order: "5pm, 2:20pm, 2:55pm" is not a schedule
    if re.match(r"(?i)\s*(?:that's a common situation|here's what (?:\w+\s+)?helps|here are \d+:\s*\n\s*\n\s*1\. (?!\**(?:day|week)))", text):
        return False
    return True


def _topic_list(goal, situation=''):
    """A list the knowledge base already holds for this topic ("a packing list for a camping trip")."""
    if not re.search(r"(?i)\b(?:list|checklist|what to (?:pack|bring|take))\b", goal):
        return None
    try:
        from . import chat_dialogue as D
    except Exception:
        return None
    K = D.K
    for name, topic in K.TOPICS.items():
        m = re.search(topic['match'], goal, re.I) or (re.search(topic['match'], 'going ' + goal, re.I) if 'going' in topic['match'] else None)
        if not m:
            continue
        intent = D._intent(goal, name)
        if not intent:
            continue
        v = {k: x for k, x in m.groupdict().items() if x}
        slots = D._slots(name, [goal] + ([situation] if situation else []), v)
        try:
            text = D._advice(name, intent, v, slots)
        except Exception:
            text = None
        if text and _plans(text):
            return text
    return None


MEALS = [  # (dish, keeps for, contains)  a small authored set for batch cooking
    ('Chickpea and spinach curry with rice', 4, ''), ('Lentil bolognese with pasta', 4, ''), ('Black bean chilli with rice', 4, ''),
    ('Vegetable and halloumi tray bake with couscous', 3, ''), ('Tofu and vegetable stir-fry with noodles', 3, ''),
    ('Egg fried rice with peas and spring onion', 3, ''), ('Minestrone soup with bread', 4, ''),
    ('Chicken and vegetable tray bake with potatoes', 3, 'chicken'), ('Turkey chilli with rice', 4, 'turkey'),
    ('Salmon, rice and greens', 2, 'salmon'), ('Beef and bean burrito bowls', 3, 'beef'), ('Pork and apple meatballs with mash', 3, 'pork'),
    ('Ham, leek and potato bake', 3, 'ham')]
BREAKFASTS = ['Overnight oats with fruit', 'Yoghurt, granola and berries', 'Egg muffins with peppers and cheese']
LUNCHES = ['Lentil soup', 'Quinoa salad with chickpeas, cucumber and feta', 'Wraps with hummus and roast vegetables']


def _meal_plan(goal, units, situation=''):
    if not re.search(r"(?i)\bmeal(?:\s+|-)?(?:prep|plan)|\bmeals?\s+for\s+(?:the|a|this|next)\s+week\b|\bweekly\s+meals?\b|\bplan\s+(?:our\s+|my\s+|the\s+)?meals\b", goal):
        return None
    meat = _meat()
    no_meat = bool(re.search(r"(?i)vegetarian|vegan|no meat|plant-based|don'?t eat meat", goal + ' ' + situation))
    vegan = bool(re.search(r"(?i)\bvegan\b|plant-based", goal + ' ' + situation))
    banned = excluded_foods(goal + '. ' + situation)
    dishes = [d for d in MEALS if not (no_meat and d[2])
              and not any(re.search(rf"(?i)\b{re.escape(b)}s?\b", d[0] + ' ' + d[2]) for b in banned)]
    if vegan:
        dishes = [d for d in dishes if not re.search(r"(?i)halloumi|egg|cheese|feta|yoghurt", d[0])]
    lacks = [m[1].casefold() for m in re.finditer(r"(?i)\b(?:don'?t|do\s+not|doesn'?t|haven'?t\s+got)\s+(?:have\s+)?(?:got\s+)?(?:an?\s+|any\s+)?"
                                                 r"(oven|hob|stove|microwave|freezer|fridge|blender|grill)\b|\bno\s+(oven|hob|stove|microwave|freezer|blender|grill)\b",
                                                 goal + ' ' + situation) if m[1]] + \
            [m[2].casefold() for m in re.finditer(r"(?i)\bno\s+(oven|hob|stove|microwave|freezer|blender|grill)\b", goal + ' ' + situation)]
    from .request_state import forbidden_in
    kit_ok = lambda text: not any(forbidden_in(k, text) for k in lacks)
    dishes = [d for d in dishes if kit_ok(d[0])] or dishes
    lunches = [x for x in LUNCHES if kit_ok(x)] or LUNCHES
    breakfasts = [x for x in BREAKFASTS if kit_ok(x)] or BREAKFASTS
    days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'][:max(5, min(7, units or 5))]
    first, second = dishes[0], dishes[1]
    third = dishes[2] if len(dishes) > 2 else dishes[0]
    people = re.search(rf"(?i)\b(?:family|household|group)\s+of\s+({NUM})\b|\bfor\s+({NUM})\s+(?:people|of us)\b", goal)
    serves = f" Cook {_int(people[1] or people[2])} portions of each dinner, plus extra for lunches." if people else ''
    lines = ['**Weekly meal prep plan**' + (' (vegetarian)' if no_meat and not vegan else ' (vegan)' if vegan else ''), '',
             f"**Prep day (Sunday, about 2 hours)**: cook {first[0].lower()} and {second[0].lower()}; "
             f"prep {lunches[0].lower()} and {breakfasts[0].lower()} for the first few days.", '']
    plan = [first, first, second, second, third, third, first]
    for day, dish in zip(days, plan):
        lines.append(f"- **{day}**: dinner: {dish[0]}")
    lines += ['', f"**Breakfasts**: {', '.join(b for b in breakfasts if not (vegan and re.search('(?i)egg|yoghurt|cheese', b)))}.",
              f"**Lunches**: {', '.join(l for l in lunches if not (vegan and re.search('(?i)feta', l)))}.", '',
              *([f"No {'/'.join(lacks)} needed: everything here cooks on the hob or needs no cooking."] if lacks and 'hob' not in lacks else []),
              "Cook the third dinner mid-week (Wednesday) so nothing sits in the fridge for more than 3-4 days; freeze a portion if plans change." + serves]
    return '\n'.join(lines)


def _plans(text):
    return len(re.findall(r"(?m)^\s*(?:[-*•]|\d+[.)]|\*\*)", text)) >= 2


# ---------------------------------------------------------------------------------------------------- menu / choice

def plan_missing(goal):
    """The one fact the plan can't be made without: guest numbers for a menu, the monthly amount for a money target,
    the destination of a trip."""
    from . import plan_layout as L
    money = L.money_missing(goal)
    if money:
        return money
    from . import plan_engine as E
    blocking = E.missing(goal, E.constraints(goal))
    if blocking:
        return blocking
    if re.search(r"(?i)\b(?:trip|getaway|holiday|vacation|break|itinerary)\b", goal) \
            and not re.search(r"(?i)\bpack(?:ing)?\b|\blist\b|\bchecklist\b", goal) and not re.search(r"(?i)\b(?:to|in|around|visit(?:ing)?)\s+(?:the\s+)?[A-Z]", goal) \
            and not re.search(r"(?i)\broad\s*trip\b[^.]*\bfrom\s+[A-Z]", goal):        # a road trip from home is a loop: no destination needed
        return "Where are you going?"
    countdown = re.search(r"(?i)\b(move|moving|relocation|wedding|exam|interview|surgery|operation|launch|due date)\b", goal)
    if countdown and not re.search(rf"(?i)\b(?:{DAY}|today|tomorrow|tonight|next|this|in\s+{NUM}|within|by|on\s+the|\d{{1,2}}(?:st|nd|rd|th)|"
                                   r"january|february|march|april|may|june|july|august|september|october|november|december|"
                                   r"weeks?|months?|days?)\b", goal):
        # a plan that counts back from a date ("plan my move"): the date is the one fact the timeline needs
        noun = {'moving': 'move', 'relocation': 'move', 'operation': 'operation', 'due date': 'due date'}.get(countdown[1].casefold(), countdown[1].casefold())
        return f"When is the {noun}? I'll put dates on each step once I know."
    if re.search(r"(?i)\b(?:guests|people|party|dinner|menu)\b", goal) and re.search(r"(?i)\bmenu\b", goal) \
            and not re.search(rf"(?i)\b{NUM}\s+(?:guests|people|of us|adults|friends)\b", goal):
        return "How many guests are you expecting?"
    return None


MENU = ("**Starter**: a simple seasonal soup or a salad with a sharp dressing; both can be made ahead.\n"
        "**Main**: one dish that cooks in a single pot or tray (a roast, a curry, a baked pasta), plus a vegetarian version or side "
        "that works as a main.\n"
        "**Sides**: bread, one green vegetable or salad, and a potato or rice dish.\n"
        "**Dessert**: something made the day before (a tart, a crumble or a mousse) and fruit.\n"
        "**Drinks**: one white, one red, and a good non-alcoholic option.\n\n"
        "Cook as much as you can the day before, so on the night you only reheat the main and finish the sides.")


def choice_without_facts(goal):
    names = re.search(r"(?i)between\s+(?:the\s+)?(.+?)\s+and\s+(?:the\s+)?(.+?)(?:\s+for\s+(.+?))?\s*[.?!]*\s*$", goal) or \
        re.search(r"(?i)\b(?:should|shall|do)\s+(?:i|we)\s+(?:get|buy|choose|pick|go\s+(?:with|for)|take|rent|book|order|try)\s+"
                  r"(?:the\s+)?(.+?)\s+or\s+(?:the\s+)?(.+?)(?:\s+for\s+(.+?))?\s*[.?!]*\s*$", goal)
    if not names:
        return None
    a, b, purpose = names[1].strip(), names[2].strip(), (names[3] or '').strip()
    if re.search(r"[$£€]\d|\d+\s*(?:stars?|minutes?|km|miles?)", goal):
        return None
    use = f" for {W.to_you(purpose)}" if purpose else ''
    the = lambda x: x if re.match(r"(?i)(?:the|a|an|my|our|his|her|their)\b", x) else 'the ' + x
    return (f"I can't fairly pick between {the(a)} and {the(b)}{use} yet: nothing you've told me sets them apart. "
            f"Compare them on price, on how well each fits what you need it for, and on what recent reviews say; "
            f"give me those for both, or the one that matters most, and I'll make the call.\n\n"
            f"What matters most to you in this choice?")


# ---------------------------------------------------------------------------------------------------- entry

HARD_KEEP = re.compile(r"urgent|crisis|safety|electrical|emergency|record-|decide|decision|transfer|rewrite|edit|math|calc|show-work|"
                       r"structured-message-tasks|choice")
KEEP = re.compile(r"urgent|crisis|safety|electrical|emergency|record-|decide|decision|transfer|rewrite|edit|math|calc|show-work|"
                  r"structured-message-tasks|choice|listen|emotion|feeling")


_BOOKED = __import__('contextvars').ContextVar('booked', default='')


def finish(assistant, messages, answer, n=1, seed=None, mode='chat'):
    """The finished task, or None to keep the answer."""
    if _ACTIVE.get() or not isinstance(answer, dict):
        return None
    route = str(answer.get('route', ''))
    frame = goal_and_edits(messages)
    if not frame:
        return None
    kind, goal, edits = frame['kind'], frame['text'], frame['edits']
    from .draft_ops import ACK
    if edits and ACK.match(edits[-1]):
        return None                                   # "that's fine thanks": the task is done, nothing to redo
    if kind != 'choose' and _mixed(goal):
        return None                                   # a choice and a draft in one request: the shared decision record owns it
    # a reply to feelings keeps the turn unless the turn is an edit to the task ("Shorter, under 40 words") or the
    # request plainly asks for a plan ("I start a new job on Monday, help me plan my first week")
    asked_plan = kind == 'plan' and re.search(r"(?i)\b(?:help me plan|plan (?:my|our|a|an|the)|make (?:me |us )?an? (?:plan|list|to-?do|schedule|routine)|to-?do list)\b", goal)
    if kind == 'plan' and not edits and re.search(r"plan-", route):
        from . import plan_layout as L
        # a generic plan for a goal that has its own shape (a menu, a road trip, a care routine, a spending cut) is rebuilt
        shaped = any(f(goal, '') for f in (L.care_routine, L.road_trip, L.spend_cut, L.menu))
    else:
        shaped = False
    asks_only = re.search(r"structured-message-tasks", route) and kind == 'draft' and \
        all(line.strip().endswith('?') for line in str(answer.get('response', '')).splitlines() if line.strip())
    # a message task that only asks for what the request already says ("What should the message say?") is not an answer
    if not shaped and not asks_only and (KEEP if not edits and not asked_plan else HARD_KEEP).search(route):
        return None
    response = str(answer.get('response', ''))
    if kind == 'draft' and re.search(r"(?i)\b(?:book|confirm|reserve|order|hire|accept|cancel)\s+(?:it|them|that|this one|that one|him|her)\b|"
                                     r"\b(?:to|for)\s+(?:them|it)\s+to\s+(?:confirm|book)\b", goal):
        # "write a message to book it": "it" is the option the shared choice record picked
        from . import chat_record
        record = chat_record.build(messages)
        if len(record.options) + len(getattr(record, 'gone', {})) >= 2:
            said = ' '.join(m['content'] for m in messages if m.get('role') == 'assistant')
            picks = re.findall(r"I'd (?:choose|pick|go with|book) (?:the )?(?:\*\*)?([A-Z][\w'&-]*(?: [A-Z][\w'&-]*)*)", said)
            pick = next((p for p in reversed(picks) if p in record.options), None)
            if not pick:
                return dict(route='chat/task-draft', response=f"Which one should the message go to, {' or '.join(record.options)}? "
                            "I'll write it as soon as I know.", sources=[], replaced_route=route)
            facts = record.option_facts(pick)
            users_said = ' '.join(m.get('content') or '' for m in messages if isinstance(m, dict) and m.get('role') == 'user')
            # "plumber Kev": the word the user wrote in lower case is the trade, not part of the name a message greets
            words = pick.split()
            while len(words) > 1 and re.search(rf"\b{re.escape(words[0].casefold())}\s+[A-Z][a-z]", users_said):
                words = words[1:]
            pick = ' '.join(words)
            when = next((str(f.value) for k, f in facts.items() if k == 'arrival' and f is not None), '')
            goal = re.sub(r"(?i)\b(it|them|that one|this one|that|him|her)\b(?=[^.?!]*$)", pick, goal, count=1)
            goal = re.sub(r"(?i)\b(?:message|text|note|e-?mail)\b", lambda m: f"{m[0]} to {pick}", goal, count=1) \
                if not re.search(rf"\bto\s+{re.escape(pick)}\b", goal) else goal
            if when and when.casefold() not in goal.casefold():
                goal = goal.rstrip(' .!?') + f" for {when}."
            _BOOKED.set(pick)
    if kind in ('plan', 'explain'):
        sequential_goal, sequential_rest, last = read_all(goal, edits)
        ops = [op for e in edits for op in read_edit(goal, e)] if not edits else last + [('_seen', True)]
        if edits and not last:
            return None                               # the latest turn is not an edit to the task ("How do you know?")
    else:
        ops = [op for e in edits for op in read_edit(goal, e)]
        if edits and (not ops or not read_edit(goal, edits[-1])):
            return None                               # the latest turn is not an edit to the task ("How do you know?")
    if not edits and not shaped and not FAILED.search(response) and _delivers(kind, goal, response):
        return None
    if kind == 'explain' and not edits and not FAILED.search(response) and _refers_back(messages, goal):
        return None                                   # "explain the crate calculation": the working done here earlier
    if kind in ('plan', 'explain') and edits:
        new_goal, rest = sequential_goal, sequential_rest
    else:
        new_goal, rest = apply_edits(goal, ops)
    # a new fact of a plan (folded into the goal) always rebuilds it; only pure value edits can be kept as answered
    new_fact = kind == 'plan' and edits and any(op[0] in ('fact', 'situation', 'exclude', 'remove', 'removed', 'include', 'days', 'not_days', 'busy', 'focus')
                                                for op in read_edit(goal if kind != 'plan' else _goal_before_last(goal, edits), edits[-1]))
    if edits and not new_fact and not FAILED.search(response) and _respects(response, rest) and _delivers(kind, new_goal, response):
        return None
    if edits and kind == 'plan' and not FAILED.search(response) and _plans(response) and _fits_plan(new_goal, response) \
            and _delivers(kind, new_goal, response) and _respects(response, [op for op in rest if op[0] == 'replace']) \
            and not any(op[0] in ('removed', 'situation', 'max_words', 'max_sentences', 'exclude', 'include', 'fact', 'swap', 'weekdays', 'days', 'not_days', 'busy', 'focus')
                        for op in rest + list(getattr(read_all, 'every', []))) \
            and not re.search(r"(?i)\b(?:got it|noted)\b", response[:30]):
        return None                                   # a plan another layer already redid with the new value                                   # the reply already did the edited task: keep it and its evidence
    text = None
    if kind == 'draft':
        text = draft(new_goal, rest)
        booked = _BOOKED.get()
        if text and booked:
            _BOOKED.set('')
            lines = text.split('\n')
            # the message goes to the option booked: in its body that option is "you"
            text = '\n'.join([lines[0]] + [re.sub(rf"\b{re.escape(booked)}\b", 'you', ln) for ln in lines[1:]])
    elif kind == 'plan':
        missing = plan_missing(new_goal)
        if missing and re.search(r"(?i)\bmenu\b", new_goal):
            text = "Here's a menu that works for most dinner parties:\n\n" + MENU + '\n\n' + missing
        elif missing:
            from . import plan_layout as L
            part = L.partial(new_goal, missing)
            text = (part + '\n\n' + missing) if part else None    # finish what can be finished, ask for the one fact
            if text is None and not edits and _plans(response) and not FAILED.search(response) and '?' not in response[-300:]:
                text = response.rstrip() + '\n\n' + missing      # the plan on hand, and the one question
        elif rest and all(op[0] == 'format' for op in rest) and _plans(_previous_reply(messages)) \
                and not FAILED.search(_previous_reply(messages)) and _delivers('plan', new_goal, _previous_reply(messages)):
            from . import plan_layout as L        # "make it a checklist": the plan already given, in the new shape
            text = L.as_checklist(_strip_offers(_previous_reply(messages)))
        else:
            text = plan(assistant, new_goal, rest, seed=seed)
            if text:
                text = enforce(text, rest, goal, new_goal)
                text = _swap_days(text, rest, new_goal)
                text = _weekdays_only(text, rest, new_goal)
                text = _focus_items(text, new_goal, rest + list(getattr(read_all, 'every', [])))
                text = _time_limits(text, rest + list(getattr(read_all, 'every', [])))
    elif kind == 'explain':
        text = explain(assistant, new_goal, rest, response if not edits else _previous_reply(messages), seed=seed)
        if text and edits:
            text = _keep_gist(text, messages)
    elif kind == 'choose' and not edits:
        text = choice_without_facts(goal)
    honest = False
    if (not text or FAILED.search(text)) and kind == 'explain' and (not response or FAILED.search(response)
                                                                    or not _on_topic(new_goal, response)):
        honest = True
        # the answer on hand is about something else ("water" -> drinking water): say so rather than send it
        topic = _topic(new_goal)
        money_term = re.search(r"(?i)\b(?:loan|credit|mortgage|apr|interest|pension|insurance|invest\w*|stocks?|bonds?|funds?|debt|borrow\w*|lend\w*)\b", new_goal)
        where = ("your lender's own explanation or a consumer money-advice site" if money_term
                 else "a good encyclopedia or a trusted guide on it")
        text = (f"I don't have reliable facts about {topic} offline, so I can't explain it without guessing. "
                f"What's missing is what {topic} actually is and how it works; if you can go online, {where} will cover it."
                + (" If you give me the numbers (an amount, a rate and a time), I can still work through them." if money_term else ''))
    if not text or (FAILED.search(text) and not honest):
        return None
    return dict(route=f"chat/task-{kind}" + ('-revised' if edits else ''), response=text.strip(), sources=[],
                details='The task and its edits read as one record and finished (deliverable.py).', task_goal=new_goal,
                task_edits=[list(map(str, op)) for op in rest], replaced_route=route)


def follow_up_choice(messages, answer):
    """A later turn that changes a fact of a live choice ("Harbor just cut its price", "Swift can't do Friday after all")
    goes to the shared choice record, whichever route the turn alone looked like."""
    if _ACTIVE.get() or not isinstance(answer, dict) or os.environ.get('CAEL_CHAT_RECORD', '1') == '0':
        return None
    route = str(answer.get('route', ''))
    if re.search(r"urgent|crisis|safety|electrical|emergency|record-", route):
        return None
    users = [m.get('content', '') for m in messages if m.get('role') == 'user']
    decided_here = bool(re.search(r"structured-message-tasks|decision|choice", route)) and \
        re.match(r"(?i)\s*I'?d (?:choose|pick|go with)", str(answer.get('response', '')))
    if kind_of(users[-1] if users else '') in ('draft', 'plan', 'explain'):
        return None
    if len(users) < 2 and not re.search(r"math|calc|show-work|arith|unit|convert|numeric", route):
        return None                               # one turn: only a sum someone else made of the options is taken back
    from . import chat_record
    record = chat_record.build(messages)
    if not record.wants('decide') or record.wants('draft') or (len(users) >= 2 and not any(owner not in ('event', 'user') or field in ('budget', 'deadline', 'seats', 'use_at', 'access')
                                             for owner, field in record.changed) and (not record.last_asks('decide') or decided_here)
                                             and not any(p.get('turn') == record.turns - 1 for p in record.preferences)):
        return None
    got = chat_record.reply(messages)
    if got and got.get('route') == 'chat/record-decision':
        return dict(got, replaced_route=route)
    return None


def _amount_split(value, low):
    """"35-minute" is kept when the reply divides it up: the timed steps add up to 35 minutes."""
    m = re.fullmatch(r"(?i)\s*(\d+)[\s-]*(minute|hour|day|week)s?\s*", value)
    if not m:
        return False
    parts = [int(x) for x in re.findall(rf"\b(\d+)\s*{m[2].casefold()}s?\b", low)]
    return len(parts) >= 2 and sum(parts) == int(m[1])


def _respects(response, ops):
    """Every edit holds in the reply: new values in, removed parts out, added details there, length kept."""
    low = re.sub(r'(?<=\d),(?=\d{3})', '', response.casefold())
    for op in ops:
        if op[0] == 'replace' and re.search(rf"(?i)(?<![\w:.]){re.escape(op[1])}(?![\w:])", response) \
                and op[1].casefold() not in op[2].casefold():
            return False                              # "from 5pm to 4pm": the old value is still there
        if op[0] == 'replace' and re.sub(r'(?<=\d),(?=\d{3})', '', op[2].casefold()).replace('-', ' ') not in low.replace('-', ' ') \
                and not _amount_split(op[2], low):
            return False
        if op[0] == 'removed' and op[2] and re.search(r"\d{3}", op[2]) and re.search(re.escape(re.findall(r"\d[\d -]{4,}\d", op[2])[0]) if re.findall(r"\d[\d -]{4,}\d", op[2]) else r'(?!x)x', response):
            return False
        if op[0] in ('add', 'suggest', 'signer'):
            words = [w for w in re.findall(r"[a-z0-9]{3,}", op[1].casefold()) if w not in ('the', 'and', 'that', 'now', 'its', 'it\'s', 'instead')]
            if words and sum(w in low for w in words) < max(1, len(words) * 2 // 3):
                return False
        if op[0] == 'recipient':
            name = re.findall(r"[A-Z][a-z]+", op[1])
            if name and name[-1].casefold() not in low:
                return False
        if op[0] in ('tone', 'simple', 'example', 'situation', 'shorter', 'format', 'more', 'days', 'include', 'exclude', 'fact', 'swap', 'weekdays', 'not_days', 'busy', 'focus'):
            return False                              # these need the result rewritten; an echo is not proof
        if op[0] == 'max_words' and len(response.split()) > op[1]:
            return False
        if op[0] == 'max_sentences' and len([x for x in re.split(r'(?<=[.!?])\s+', response.strip()) if x]) > op[1]:
            return False
    return True


def _mixed(goal):
    """The request also asks to choose between options ("Pick the cheaper venue ... and write an invite"), or holds
    more than one task ("Build a 35-minute plan ... Draft a message to Jo"): the compound-task layer owns those."""
    asks = MAKE.replace("|i need|we need|i want|i'd like", '')
    tasks = len(re.findall(rf"(?i)(?:^|[.;!?]\s+|\band\s+)(?:please\s+)?(?:{asks}|build|calculate|work out)\b", goal))
    if tasks > 1 or (re.search(rf"(?i)\b{FORM}\b", goal) and re.search(rf"(?i)\b{PLAN_NOUN}\b", goal) and kind_of(goal) != 'plan'):
        return True
    return bool(re.search(r"(?i)\b(?:pick|choose|decide|which (?:one|venue|room|option)|cheaper|better of)\b", goal)
                and (re.search(r"[$£€]\d", goal) or re.search(r"(?i)\b(?:or|between)\b", goal)))


def _echoes(goal, line):
    """A line that mostly repeats the request ("Here's what helps with a 5-day trip to Paris ...")."""
    g = set(re.findall(r"[a-z]{3,}", goal.casefold()))
    w = re.findall(r"[a-z]{3,}", line.casefold())
    return len(w) >= 4 and sum(x in g for x in w) >= 0.7 * len(w)


def _previous_reply(messages):
    return next((m['content'] for m in reversed(messages[:-1]) if m.get('role') == 'assistant'), '')


def _topic(goal):
    """The thing a concept question is about: "How does the water cycle work?" -> "water cycle"."""
    t = re.sub(r"(?i)^\s*(?:please\s+)?(?:can you\s+|could you\s+)?(?:explain|describe|tell me about)\s+", '', goal.strip())
    q = t
    t = re.sub(r"(?i)^what\s+does\s+(.+?)\s+(?:mean|stand\s+for)\b.*$", r"\1", t)     # "what does APR mean on a card?" -> "APR"
    t = re.sub(r"(?i)^(?:what(?:'s| is| are)|why (?:do|does|don'?t|doesn'?t|can'?t|is|are|did)|how (?:does|do|did|is|are)|how come|what causes|why|how)\s+", '', t)
    t = re.sub(r"(?i)^(?:a|an|the)\s+", '', t).strip(' ?.!')
    t = re.sub(r"(?i)^(?:difference|differences)\s+between\s+", '', t)
    t = re.sub(r"(?i)\s+(?:work|works|happen|happens|form|exist|matter)$", '', t)
    bare = re.match(r"(?i)\s*(?:how|why)\s+(?:a|an|the)?\s*[a-z]", q) and not re.match(r"(?i)\s*(?:how|why)\s+(?:does|do|did|is|are|can|don'?t|doesn'?t)\b", q)
    if bare and len(t.split()) > 1:
        # "how a heat pump heats a house": with no "does", the subject ends at its own verb, the first word in -s after it
        words = t.split()
        cut = next((k for k, w in enumerate(words) if k > 0 and re.fullmatch(r"(?i)[a-z]{3,}s", w) and not w.casefold().endswith('ss')), None)
        if cut:
            return ' '.join(words[:cut])
    if re.match(r"(?i)\s*(?:why|how)\b", q) and not re.search(r"(?i)\band\b", t):
        # the subject of a why/how question ends at its verb: "leaves change colour in autumn" -> "leaves"
        words = t.split()
        cut = next((k for k, w in enumerate(words) if k > 0 and (re.fullmatch(r"(?i)(?:change|turn|work|fall|grow|rise|need|have|get|make|"
                    r"become|go|come|float|fly|sink|melt|freeze|die|live|keep|stay|cause|happen|move|feel|look|sound|smell|taste|"
                    r"burn|shine|spin|stick|break|kill|help|use|stop|start|run|pump|carry|travel|reach|produce|absorb|fight|protect|spread|flow|beat|hold)s?", w) or (k + 1 < len(words) and re.fullmatch(
                    r"(?i)on|in|at|to|from|into|during|when|so|with|for|around|through|over|up|down", words[k + 1])))), None)
        if cut:
            t = ' '.join(words[:cut])
    return t


def _on_topic(goal, text):
    """An answer is about the question's topic when it names the topic's main words."""
    words = [w for w in re.findall(r"[a-z]{4,}", _topic(goal).casefold()) if w not in ('there', 'their', 'what', 'when', 'with', 'from', 'into', 'than')]
    if not words:
        return True
    # an explanation of X names X near its start; tips that mention X in passing further down are about something else,
    # and a list of things to do is advice, not an account of how or why
    if re.match(r"(?i)\s*(?:here'?s what (?:tends to|usually|generally|often) helps?|(?:a couple of|a few) things that (?:usually )?help|"
                r"what (?:generally|usually) helps|things to try)\b", text) and re.match(r"(?i)\s*(?:explain|describe|what|why|how)\b", goal):
        return False
    low = re.sub(r"\*\*|__", '', text).casefold()[:350]
    need = len(words) if len(words) <= 2 else -(-2 * len(words) // 3)
    return sum(w[:5] in low for w in words) >= need


def _head_explained(assistant, goal, seed=None):
    """"How does a fixed-rate mortgage work?" with nothing offline on the whole term: what the head thing is (a mortgage),
    and plainly which part is not covered, rather than nothing or a guess. An answer about another kind of the head
    ("income tax" for "sales tax") is not used."""
    topic = _topic(goal)
    words = topic.split()
    if not 2 <= len(words) <= 4:
        return None
    head, modifier = words[-1], ' '.join(words[:-1])
    if len(head) < 3 or not re.fullmatch(r"(?i)[a-z][a-z-]+", head) or re.match(r"(?i)(?:to|how|what|why|when|where|and|or)\b", topic):
        return None
    from . import dictionary
    found, _ = dictionary.senses(head.casefold())
    if not found or found[0][0] != 'noun':
        return None                                # "to convert": an action, not a thing with kinds
    got = _answer(assistant, f"What is a {head}?", seed=seed) or _answer(assistant, f"How does a {head} work?", seed=seed)
    if not got or FAILED.search(got['response']) or re.search(r"(?i)\bI\s+don.?t\s+have\b", got['response']):
        return None
    if not re.search(r"concept|explain|kb|define|dictionary|topic-card|general-answer", str(got.get('route', ''))):
        return None                                # advice about something else, not what the thing is
    body = _strip_offers(got['response']).strip()
    first = re.split(r"(?<=[.!?])\s+", body)[0]
    if not re.search(rf"(?i)\b{re.escape(head)}", first):
        return None
    other = re.search(rf"(?i)\b([a-z-]+)\s+{re.escape(head)}\b", first)
    if other and other[1].casefold() not in ('a', 'an', 'the', 'your', 'this', 'that', 'each', 'every', 'any', 'one') \
            and other[1].casefold() not in modifier.casefold():
        return None                                # about another kind of the thing
    return (f"{body}\n\nThat is the {head} in general. What makes it a **{topic}** rather than any other {head} "
            f"is not in what I have offline, so I won't guess that part. If you give me the numbers (an amount, a rate and a time), "
            f"I can work through them.") if re.search(r"(?i)\b(?:loan|mortgage|interest|rate|tax|pay|price|cost)", body) else \
           (f"{body}\n\nThat is the {head} in general. What makes it a **{topic}** rather than any other {head} "
            f"is not in what I have offline, so I won't guess that part.")


def _keep_gist(text, messages):
    """A revised explanation that came back as numbers only keeps what the thing is: the first sentence of the
    explanation first given, when the revision no longer says it."""
    said = [m.get('content', '') for m in messages if m.get('role') == 'assistant']
    origin = next((x for x in said if x and not FAILED.search(x) and not re.match(r"(?i)\s*(?:\*\*|example\b|working\b)", x)), '')
    if not origin:
        return text
    gist = re.split(r"(?<=[.!?])\s+", _strip_offers(origin).strip())[0].strip()
    if not gist or re.search(r"(?i)\bI\s+(?:don.?t|do not|can.?t)\b", gist) or len(gist.split()) < 6 or len(gist.split()) > 45 or re.search(r"[$£€%]", gist) or gist.endswith('?') or gist.endswith(':'):
        return text
    key = [w for w in re.findall(r"\*\*([^*]+)\*\*", gist)] or re.findall(r"[a-z]{6,}", gist.casefold())[:3]
    if key and all(k.casefold() in text.casefold() for k in key):
        return text                                # the revision still says what it is
    return gist + '\n\n' + text


def explain(assistant, goal, ops, previous, seed=None):
    from . import plan_layout as L
    base = None
    if previous and not FAILED.search(previous) and _on_topic(goal, previous):
        base = previous
    more = next((op[1] for op in ops if op[0] == 'more'), None)
    if more:                                   # a further request on the same topic: "improve mine" -> improve a credit score
        topic = _topic(goal)
        asked = re.sub(r"(?i)\b(?:mine|it|that|this|one)\b", f"my {topic}" if not re.search(r"(?i)\bmine\b", more) else f"my {topic}", more, count=1)
        got = _answer(assistant, asked, seed=seed) or _answer(assistant, f"How can I improve my {topic}?", seed=seed)
        if not got or FAILED.search(got['response']) or not _on_topic(goal, got['response']):
            got = _answer(assistant, f"How can I improve my {topic}?", seed=seed)
        if got and not FAILED.search(got['response']):
            count = re.search(r"(?i)\b(\d+|two|three|four|five|six)\s+(?:things|ways|tips|ideas|steps)\b", more)
            steps = L.as_steps(_strip_offers(got['response'])) or got['response']
            if count:
                lines = [ln for ln in steps.split('\n') if ln.strip()][:_int(count[1])]
                steps = '\n'.join(lines)
            return steps
    if base is None:
        for q in (_as_question(goal), goal):
            if q:
                got = _answer(assistant, q, seed=seed)
                if got and len(got['response'].split()) >= 12 and not FAILED.search(got['response']) and _on_topic(goal, got['response']):
                    base = got['response']
                    break
    if base is None:
        base = _head_explained(assistant, goal, seed)
    example = next((op[1] for op in ops if op[0] == 'example'), None)
    given = re.search(r"(?i)\b(?:using|with|on|for|of|at)\s+([^?!]*?\d[^?!]*?)\s*[.?!]?\s*$", goal)
    if example is None and given and re.search(r"[$£€%]|\bpercent\b", given[1]):
        example = given[1]                         # "explain compound interest using $1,000 at 5% for 3 years"
    if example is not None and not re.search(r"\d", example) and base and not re.search(r"(?i)\b(?:about|of|from|in|for)\s+[A-Z]", example):
        worked = _example_from(base)
        if worked:
            example = None
            base = worked
    if example is not None:
        worked = _example(assistant, goal, example, base, seed)
        if not worked:
            return None
        base = worked if not base or re.search(r"(?i)^\s*(?:convert|show)", goal) else worked
    if base is None:
        return None
    if any(op[0] == 'format' for op in ops):
        stepped = L.as_steps(_strip_offers(base))
        if stepped:
            return stepped
    if any(op[0] == 'simple' for op in ops):
        source = _strip_offers(base)
        worked_lines = re.findall(r"(?m)^\s*-\s+.*\d.*$", source)
        plain = _simplify(source, keep=6)
        sentences = [x for x in re.split(r"(?<=[.!?])\s+", plain) if x]
        if len(sentences) > 5:
            plain = ' '.join(sentences[:5])
        if worked_lines and not re.search(r"\d", plain):
            plain += '\n\n' + '\n'.join(ln.strip() for ln in worked_lines[:4])   # the user's numbers stay in a simpler version
        base = plain if plain.strip() != re.sub(r"\s+", ' ', source).strip() else \
            "Put simply: " + plain[:1].lower() + plain[1:] if plain and not plain.startswith('I') else plain
    elif any(op[0] == 'shorter' for op in ops) and re.match(r"(?i)\s*Example:", _strip_offers(base)) and re.search(r"(?m)^\s*-\s", base):
        src = _strip_offers(base)
        head = src.split('\n')[0].strip()
        tail = [p for p in src.split('\n\n') if p.strip() and not re.match(r"\s*-", p.strip())][-1]
        result = re.split(r"(?<=[.!?])\s+", tail.strip())[0]
        base = head if result == head else f"{head.rstrip(':')}. {result}"
    elif any(op[0] == 'shorter' for op in ops):
        flat = re.sub(r"\s*\n+\s*", ' ', _strip_offers(base))
        count = len([x for x in re.split(r"(?<=[.!?])\s+", flat) if x])
        base = _simplify(flat, keep=max(2, count * 2 // 5))
        words = base.split()
        while len(words) > 60 and len(re.split(r"(?<=[.!?])\s+", base)) > 2:
            base = ' '.join(re.split(r"(?<=[.!?])\s+", base)[:-1])
            words = base.split()
    return enforce(_strip_offers(base), ops, goal, goal)


QUICK_MEALS = ['Omelette with spinach, cheese and toast (15 min)', 'Pesto pasta with peas and cherry tomatoes (15 min)',
               'Bean and cheese quesadillas with salad (15 min)', 'Egg-fried rice with frozen veg (15 min)',
               'Halloumi and hummus wraps (10 min)', 'Tomato and chickpea soup with crusty bread (20 min)',
               'Prawn and noodle stir-fry (15 min)', 'Chicken and veg stir-fry with ready noodles (15 min)']


def _swap_days(text, ops, goal):
    """"Swap Thursday for something quick": that day's line gets a new item that keeps the plan's limits."""
    swaps = [op for op in ops if op[0] == 'swap']
    if not swaps:
        return text
    banned = excluded_foods(goal + ''.join(f". no {op[1]}" for op in ops if op[0] == 'exclude'))
    food = re.search(r"(?i)\b(?:dinner|lunch|meal|menu|breakfast|food|cook)", goal + ' ' + text[:120])
    for _, day, what in swaps:
        line = re.search(rf"(?m)^(.*\*\*{day}\*\*:?\s*:?\s*)(.+)$", text)
        if not line:
            continue
        if food:
            used = text.casefold()
            pick = next((q for q in QUICK_MEALS if not any(re.search(rf"(?i)\b{re.escape(b)}s?\b", q) for b in banned)
                         and q.split()[0].casefold() not in used), None)
            new = pick if re.search(r"(?i)\b(?:quick|fast|easy|simple|lazy|no[- ]cook|light)\b", what) and pick else what[:1].upper() + what[1:]
        else:
            new = what[:1].upper() + what[1:]
        text = text[:line.start(2)] + new + text[line.end(2):]
    return text


def _weekdays_only(text, ops, goal):
    """A day-count plan ("exam in 10 days") with the weekends left free: the days are laid on the calendar from today."""
    if not any(op[0] == 'weekdays' for op in ops):
        return text
    import datetime
    m = re.search(rf"(?i)\b({NUM})[- ]days?\b", goal)
    total = _int(m[1]) if m else None
    lines = text.split('\n')
    rows = [i for i, ln in enumerate(lines) if re.match(r"\s*(?:\d+\.\s*)?\*\*Day\s+\d+\*\*", ln)]
    if not total or not rows:
        return text
    today = datetime.date.today()
    dates = [today + datetime.timedelta(days=k) for k in range(total)]
    work = [d for d in dates if d.weekday() < 5]
    bodies = [re.sub(r"^\s*(?:\d+\.\s*)?\*\*Day\s+\d+\*\*:?\s*", '', lines[i]) for i in rows]
    # the plan's stages are kept in order and spread over the weekdays that are left
    new = []
    for k, d in enumerate(work):
        body = bodies[min(len(bodies) - 1, k * len(bodies) // max(1, len(work)))]
        new.append(f"{k + 1}. **{d.strftime('%A')} {d.day} {d.strftime('%b')}**: {body}")
    off = [d for d in dates if d.weekday() >= 5]
    note = f"Weekends off: {', '.join(d.strftime('%a') + ' ' + str(d.day) for d in off)}." if off else ''
    head = lines[:rows[0]]
    tail = lines[rows[-1] + 1:]
    return '\n'.join(head + new + ([''] + [note] if note else []) + tail)


def _time_limits(text, ops):
    """Days and windows the user has taken up elsewhere: a day line in the plan becomes a free day with the reason, and a
    busy window is written in so nothing is planned into it."""
    seen = set()
    limits = []
    for op in ops:
        key = tuple(map(str, op))
        if op[0] in ('not_days', 'busy') and key not in seen:
            seen.add(key)
            limits.append(op)
    if not limits:
        return text
    lines = text.split('\n')
    notes = []
    for op in limits:
        if op[0] == 'not_days':
            for day in op[1]:
                hit = False
                out = []
                skip_sub = False
                for ln in lines:
                    m = re.match(rf"(\s*(?:\d+\.\s*)?-?\s*\*\*){day}(\*\*:?)", ln)
                    if m:
                        out.append(f"{m[1]}{day}{m[2]} free ({op[2]}), nothing planned.")
                        hit, skip_sub = True, True
                        continue
                    if skip_sub and re.match(r"\s{2,}-\s", ln):
                        continue
                    skip_sub = False
                    out.append(ln)
                lines = out
                if not hit:
                    notes.append(f"- {day} is left free ({op[2]}).")
                lines = [re.sub(rf"(?i)\b(?:and\s+)?{day}s?\b(?:\s+and\b)?", '', ln).replace(' ,', ',').replace('  ', ' ')
                         if ln.lstrip().startswith('- When:') else ln for ln in lines]
        else:
            notes.append(f"- {op[1]} {op[2]} is kept free ({op[3]}); nothing is planned then.")
    if notes:
        first = next((i for i, ln in enumerate(lines) if ln.strip() == ''), 0)
        lines = lines[:first + 1] + notes + ([''] if first + 1 < len(lines) and lines[first + 1].strip() else []) + lines[first + 1:]
    return '\n'.join(lines)


def _focus_items(text, goal, ops):
    """The things the plan is for ("chemistry and biology exams"), each session given one, with more for the part the
    user said needs it ("biology is her weaker subject")."""
    m = re.search(r"(?i)\b((?:[A-Za-z]+,\s*)*[A-Za-z]+\s+(?:and|&)\s+[A-Za-z]+)\s+(?:exams?|tests?|subjects?|papers?|assessments?|modules?|courses?)\b", goal)
    if not m:
        return text
    items = [w.strip() for w in re.split(r",\s*|\s+(?:and|&)\s+", m[1]) if w.strip()]
    items = [w for w in items if w.casefold() not in ('gcse', 'a', 'level', 'her', 'his', 'my', 'the', 'final', 'mock')]
    if len(items) < 2 or any(it.casefold() in re.sub(r"\*\*[^*]*\*\*", '', text).casefold().split('\n', 1)[-1] for it in items):
        return text
    focus = next((op[1] for op in ops if op[0] == 'focus' and op[1] in [i.casefold() for i in items]), None)
    others = [i for i in items if i.casefold() != focus]
    weak = next((i for i in items if i.casefold() == focus), None)
    order = [it for o in others for it in (weak, o)] + [weak] if focus else items     # the weaker one about twice as often
    lines = text.split('\n')
    k = 0
    for i, ln in enumerate(lines):
        mm = re.match(rf"(?i)(\s*(?:\d+\.\s*)?-\s*\*\*(?:{DAY}|Day\s+\d+)\*\*:?\s*)(.*)$", ln)
        if mm and mm[2] and not re.search(r"(?i)\bfree\b|\brest\b", mm[2][:30]):
            item = order[k % len(order)]
            lines[i] = f"{mm[1]}{item[:1].upper() + item[1:]}: {mm[2]}"
            k += 1
    if focus and k:
        lines.append('')
        lines.append(f"{focus[:1].upper() + focus[1:]} gets more of the sessions because it is the weaker subject.")
    return '\n'.join(lines)


def _refers_back(messages, goal):
    """The thing to explain is one this conversation already worked on: "the X" whose words the user said in an earlier
    turn, so the answer built from that conversation is the explanation, not a general one."""
    m = re.search(r"(?i)\b(?:the|that|this|your)\s+((?:[a-z]+\s+){0,2}[a-z]+)\s*[.?!]*$", goal.strip())
    if not m:
        return False
    words = [w for w in re.findall(r"[a-z]{3,}", m[1].casefold()) if w not in ('one', 'answer', 'thing', 'part', 'bit')]
    earlier = ' '.join(t['content'] for t in messages[:-1] if t.get('role') == 'user').casefold()
    return bool(words) and any(re.search(rf"\b{re.escape(w[:max(4, len(w) - 1)])}", earlier) for w in words)


def _delivers(kind, goal, response):
    """A fresh answer that already does the task is kept."""
    if kind == 'draft':
        req = parse_message(goal)
        if not req:
            return True
        if re.search(r"(?:^|\s)['’]s\b|\[[A-Z][a-z]+\.? [a-z]+'s name\]", response):
            return False                          # a slot filled with nothing: "come to 's party", "[Ms. lopez's name]"
        if re.search(r"\[Name\]", response) and (req['name'] or req['role']):
            return False
        if re.search(r"(?im)^\s*(?:hi|hello|dear|hey)\s+(?:the|a|an|my|our|your)\s+", response) or \
                re.search(r"(?i)\b(?:could|can|would|will)\s+you\s+(?!please\b|also\b|just\b)[a-z']+\s+(?:is|are|was|were|has|have)\b", response):
            return False                          # a role greeted as a name, or a statement wrapped in a request: not a message
        if not re.search(r"(?im)^\s*(?:hi|hello|hey|dear|subject:|to\s+all|good\s+(?:morning|afternoon|evening))\b|\[your name\]|"
                         r"^\s*(?:thanks|cheers|best|kind regards|regards|love|many thanks|all the best)\b[^\n]{0,20}$", response) \
                and not re.search(r"\?\s*$", response.strip()) and req['form'] not in ('post', 'notice', 'flyer', 'poster', 'advert', 'blurb', 'caption', 'tweet', 'status'):
            return False                          # no greeting and no sign-off: an answer about something else ("keep a book by your bed")
        need = message_missing(req)
        if need and not re.search(r"(?i)\b(?:what|which)\s+(?:day|date|time)|\bwhen\b|\bwhere\b", response):
            return False                          # the one missing detail is asked for
        words = [w for w in re.findall(r"[a-z]{4,}", req['content'].casefold()) if w not in ('that', 'with', 'this', 'from', 'have', 'they', 'their')]
        hit = sum(1 for w in set(words) if w in response.casefold())
        return (not words or hit >= max(1, len(set(words)) * 2 // 3)) and (not req['name'] or req['name'].split()[-1] in response)
    if kind == 'plan':
        if plan_missing(goal):
            return False
        subject = _plan_subject(goal)
        sitting = re.search(r"(?i)\b(?:session|sitting|block|hour|slot|break)s?$", subject[1]) if subject else None
        if subject and not (sitting and _amount(goal)) and not _about(subject[1], response, goal):
            return False                          # one sitting of the user's time is laid out by its minutes; a week or a
                                                  # programme still has to be a plan of its own thing
        # an echo of the request is not content: the names and amounts the user gave must be in the plan itself
        body = '\n'.join(ln for ln in response.split('\n') if not _echoes(goal, ln))
        names = set(re.findall(r"(?<=[a-z,] )([A-Z][a-z]{2,})", goal))
        if any(nm not in body for nm in names):
            return False
        amount = _amount(goal)
        amount = amount if re.search(r"(?i)\b(?:a|each|per|every)\s+\w+$|\beach$", amount) else ''   # "15 minutes a day" recurs
        if amount and not re.search(rf"(?i)\b{re.escape(amount.split()[0].split('-')[0])}[- ]?{re.escape(re.split(r'[- ]', amount)[1][:3])}", body):
            return False
        response = body
        if not _fits_plan(goal, response):
            return False
        units, unit = _plan_units(goal)
        items = _user_items(goal)
        missing = [i for i in items if i.casefold().split()[-1] not in response.casefold()]
        return _plans(response) and not missing
    if kind == 'choose':
        return not choice_without_facts(goal)
    given = re.search(r"(?i)\b(?:using|with|on|for|of|at)\s+([^?!]*?\d[^?!]*?)\s*[.?!]?\s*$", goal)
    if kind == 'explain' and given and re.search(r"[$£€%]|\bpercent\b", given[1]):
        # "explain compound interest using $1,000 at 5%": the user's own numbers have to be worked, not just the idea
        flat = response.replace(',', '')
        if not all(n.replace(',', '') in flat for n in re.findall(r"\d[\d,]*(?:\.\d+)?", given[1])):
            return False
    return len(response.split()) >= 12 and _on_topic(goal, response)


# ---------------------------------------------------------------------------------------------------- more builders

STEP_SETS = [  # (what the plan is about, steps with relative lengths); the last step happens at the end time
    (r"\bbed(?:time)?\b|\blights out\b|\bsleep\b", [('Tidy away toys and quiet play', 2), ('Bath', 3), ('Pyjamas and brush teeth', 2),
                                                    ('Story time in bed', 3), ('Cuddle, night light on, lights out', 0)]),
    (r"\bparty\b|\bbirthday\b", [('Guests arrive: free play and a simple craft table', 2), ('Organised games (musical statues, pass the parcel)', 3),
                                 ('Party food', 3), ('Cake, candles and singing', 1), ('Calmer game or a short show', 2),
                                 ('Party bags and goodbyes', 0)]),
    (r"\bevening\b|\bafter work\b|\bnight\b", [('Dinner', 3), ('Tidy up and get things ready for tomorrow', 2),
                                                ('Free time: a hobby, a walk or a call with someone', 5),
                                                ('Screens off and wind down: reading, a bath or stretching', 3), ('Bed', 0)]),
    (r"\bmorning\b|\bwake\b|\bschool\b", [('Wake up, wash and get dressed', 3), ('Breakfast', 3), ('Brush teeth', 1),
                                          ('Pack bags and check what is needed for the day', 1), ('Shoes and coats on', 1), ('Leave', 0)]),
    (r"\b(?:meeting|workshop|session|training|class)\b", [('Welcome and goals', 1), ('Main item', 4), ('Short break', 1),
                                                     ('Second item or practice', 3), ('Wrap-up and next steps', 1), ('Finish', 0)]),
]


def _clock_value(text):
    m = re.fullmatch(r"(?i)(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)?", text.strip())
    if not m:
        return None, ''
    h, mi, half = int(m[1]), int(m[2] or 0), (m[3] or '').replace('.', '').casefold()
    if half == 'pm' and h < 12:
        h += 12
    if half == 'am' and h == 12:
        h = 0
    return h * 60 + mi, half


def _clock_text(minutes, style):
    h, m = divmod(minutes, 60)
    if style:
        half = 'pm' if h >= 12 else 'am'
        h12 = h - 12 if h > 12 else (12 if h == 0 else h)
        return f"{h12}:{m:02d}{half}" if m else f"{h12}{half}"
    return f"{h}:{m:02d}"


def _timeline(goal):
    """A plan between a start and an end time, laid out in steps that fill the time."""
    clocks = [v for v in _values(goal) if v[0] == 'clock']
    if len(clocks) < 2:
        return None
    start = next((v for v in clocks if re.search(rf"(?i)\b{START_WORDS}\b[^.?!,]{{0,12}}$", goal[:v[1]])), clocks[0])
    end = next((v for v in reversed(clocks) if v is not start), None)
    a, style_a = _clock_value(start[3])
    b, style_b = _clock_value(end[3])
    if a is None or b is None:
        return None
    style = style_a or style_b
    if style and not style_b and b < a and b + 720 > a:
        b += 720                              # "from 7pm ... lights out at 7:45" means 7:45pm
    if style and not style_a and a < b - 720:
        a += 720
    if b <= a:
        return None
    steps = next((st for pat, st in STEP_SETS if re.search(rf"(?i){pat}", re.split(r"(?<=[.!?])\s+", goal.strip())[0])), None)
    if steps is None:
        return None                               # no known shape for this stretch of time: the card's steps are laid on it instead
    weight = sum(w for _, w in steps) or 1
    total = b - a
    lines, t = [], a
    subject = re.split(r"[,:;]", re.sub(r"(?i)^\s*(?:please\s+)?(?:make|plan|create|give|build|draft)\s+(?:me\s+|us\s+)?(?:(?:an|a|the)\b)?\s*", '', goal))[0]
    subject = re.sub(r"(?i)\s+for\s+(?:me|us)\b", '', subject)
    subject = re.sub(rf"(?i)\s+(?:from|starting|at|between)\s+.*$", '', subject).strip(' .')
    lines.append(f"**{subject[:1].upper() + subject[1:]}** ({_clock_text(a, style)} to {_clock_text(b, style)}):")
    lines.append('')
    for i, (step, w) in enumerate(steps):
        when = b if i == len(steps) - 1 else t
        lines.append(f"{i + 1}. **{_clock_text(when, style)}**: {step}")
        t += int(round(total * w / weight / 5.0)) * 5 if total >= 30 else int(round(total * w / weight))
    return '\n'.join(lines)


ROOMS = [('Kitchen', 'wipe worktops and the hob, wash up, empty the bin'), ('Bathroom', 'wipe the sink, toilet and shower or bath; change towels'),
         ('Bedroom', 'tidy, change the bed linen, dust surfaces'), ('Living room', 'tidy, dust, vacuum or mop the floor'),
         ('Hall and floors', 'vacuum and mop the floors right through')]


def _cleaning(goal, skip=()):
    if not re.search(r"(?i)\bclean(?:ing)?\b", goal) or not re.search(r"(?i)\b(?:schedule|plan|rota|routine|list)\b", goal):
        return None
    beds = re.search(rf"(?i)\b({NUM})[- ]bed(?:room)?", goal)
    beds = _int(beds[1]) if beds else 1
    days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
    jobs = [ROOMS[0], ROOMS[1]] + [(f"Bedroom {i + 1}" if beds > 1 else 'Bedroom', ROOMS[2][1]) for i in range(max(1, beds))] + ROOMS[3:]
    gone = [w for x in skip for w in [x.casefold().replace('the ', '').strip()] if w]
    jobs = [j for j in jobs if not any(g in j[0].casefold() or j[0].casefold() in g for g in gone)]
    daily = 'wash up, wipe the kitchen worktops, quick tidy of the main rooms.'
    lines = ['**Weekly cleaning schedule**', '', f"**Every day (10 minutes)**: {daily}", '']
    per_day = [[] for _ in range(6)]
    for i, job in enumerate(jobs):
        per_day[i * 6 // len(jobs) if len(jobs) > 6 else i].append(job)
    for d, todo in zip(days, per_day):
        if todo:
            lines.append(f"- **{d}**: " + '; '.join(f"{room}: {job}" for room, job in todo) + '.')
    lines += ['- **Sunday**: rest, or catch up on anything missed.', '',
              'Do the bathroom and kitchen early in the week; they need it most. Laundry: two loads a week, e.g. Wednesday and Saturday.']
    return '\n'.join(lines)


def _run_plan(goal, units):
    race = re.search(r"(?i)\b(5k|10k|half[- ]marathon|marathon|parkrun|\d+\s*k(?:m)?)\b", goal)
    if not race or not re.search(r"(?i)\brun|running|race|jog", goal):
        return None
    weeks = units or 8
    per = re.search(rf"(?i)\b({NUM})\s+(?:runs?|sessions?|times?)\s+(?:a|per)\s+week", goal)
    per = _int(per[1]) if per else 3
    goal_min = {'5k': 30, 'parkrun': 30, '10k': 60}.get(race[1].casefold().replace(' ', ''), 45)
    lines = [f"**{weeks}-week plan for a {race[1]}** ({per} runs a week, a rest day between runs):", '']
    for w in range(1, weeks + 1):
        share = w / weeks
        if w == weeks:
            what = f"two easy {goal_min // 2}-minute runs early in the week, then the {race[1]} itself at the end of the week"
        else:
            run = max(1, round(1 + (goal_min / 3 - 1) * share ** 1.3))
            walk = max(1, round(3 * (1 - share)))
            reps = max(2, round(goal_min * 0.9 / (run + walk)))
            what = (f"run {run} min, walk {walk} min, repeat {reps} times" if walk >= 1 and share < 0.8
                    else f"run {round(goal_min * share)} minutes without stopping")
        lines.append(f"{w}. **Week {w}**: {per} runs: {what}.")
    lines += ['', "Warm up with 5 minutes of brisk walking each time. If a week feels too hard, repeat it before moving on."]
    return '\n'.join(lines)


@lru_cache(maxsize=1)
def _meat_kinds():
    try:
        return json.loads(Path(__file__).with_name('meat_kinds.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


@lru_cache(maxsize=1)
def _first_food():
    try:
        return frozenset(json.loads(Path(__file__).with_name('food_words.json').read_text(encoding='utf-8')))
    except (OSError, ValueError):
        return frozenset()


def excluded_foods(text):
    """Foods the user rules out ("we don't eat pork or beef", "no fish", "allergic to nuts"), with the cuts and products
    the dictionary says are made of them (bacon and ham are pork)."""
    out = set()
    for m in re.finditer(r"(?i)\b(?:don'?t|do not|doesn'?t|can'?t|cannot|never|won'?t)\s+eat\s+([^.;!?]+)|\b(?:no|without|avoid(?:ing)?|allergic to)\s+"
                         r"([a-z]+(?:\s*(?:,|or|and)\s*[a-z]+)*)", text):
        for word in re.split(r"\s*(?:,|\bor\b|\band\b)\s*", (m[1] or m[2]).casefold()):
            word = word.strip()
            if not word or len(word) < 3:
                continue
            out.add(word.rstrip('s') if word.endswith('s') and word[:-1] in _meat_kinds() else word)
            if word in ('meat', 'meats', 'red meat'):
                # "doesn't eat meat": every land-animal kind the dictionary knows, not fish (that is said separately)
                for kind, cuts in _meat_kinds().items():
                    if kind not in ('fish', 'seafood', 'shellfish') and (word != 'red meat' or kind in ('beef', 'lamb', 'pork', 'mutton', 'veal', 'venison')):
                        out |= {kind} | {c for c in cuts if c in _first_food()}
                out |= {'meat', 'mince', 'sausage', 'bacon', 'ham', 'meatball', 'burger'}
            kinds = _meat_kinds().get(word) or _meat_kinds().get(word.rstrip('s'))
            if kinds:
                out |= {k for k in kinds if k in _first_food()} | {word}
    return out
