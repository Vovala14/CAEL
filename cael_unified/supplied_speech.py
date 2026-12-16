"""Project user-supplied facts into reported or requested speech.

Keep speaker, addressee and embedded goal distinct from the user's own request.
Only consume a turn when its outer task and payload are accounted for.
"""

import re
from . import chat_record

_NAME = r"[A-Z][\w'’-]*(?:\s+[A-Z][\w'’-]*)?"
_QUOTE = re.compile(
    rf"\b(?P<speaker>{_NAME})\s+(?i:said|wrote|asked|replied|told\s+(?:me|us)|texted|stated)"
    r'\s*[:,]?\s*(?:"([^"\n]+)"|“([^”\n]+)”)'
)
_QUERY = re.compile(
    rf"(?i:(?:what(?:\s+exactly)?\s+did|what\s+were)\s+)(?P<speaker>{_NAME})"
    r"(?i:(?:['’]s\s+(?:exact\s+)?words|\s+(?:say|write|ask|tell\s+(?:me|us)|reply|text))(?:\s+(?:again|exactly|earlier))?)"
    r"|(?i:(?:please\s+)?(?:quote|repeat)\s+)(?P<author>"
    + _NAME
    + r")(?i:(?:['’]s\s+(?:words|message))?)"
)


def recall(users):
    last = users[-1]
    clauses = re.split(r'(?<=[.?!;”"])\s+|\n', last)
    query = _QUERY.fullmatch(clauses[-1].strip(" .!?"))
    if not query:
        return
    who = re.sub(r"['’]s$", "", query["speaker"] or query["author"])
    # Do not replace an independent request with the recalled excerpt.
    outer = _QUOTE.sub("", last)
    if re.search(
        r"(?i)\b(?:draft|compose|choose|calculate|summari[sz]e|compare|translate)\b",
        outer,
    ):
        return
    for turn in reversed(users[-8:]):
        if len(turn) > 6000:
            break
        matches = []
        for m in _QUOTE.finditer(turn):
            if m["speaker"].casefold() != who.casefold():
                continue
            prefix = re.split(r"[.;!?\n]", turn[: m.start()])[-1]
            if re.search(
                r"(?i)\b(?:if|imagine|suppose|maybe|pretend|unless|whether)\b", prefix
            ):
                continue
            matches.append((m["speaker"], m[2] or m[3]))
        if matches:
            return matches[0] if len(matches) == 1 else None


_MESSAGE = re.compile(
    r"(?i:(?:please\s+)?(?:draft|write|compose|prepare)\s+(?:(?:me|us)\s+)?(?:an?\s+)?"
    r"(?:(?:short|brief|quick)\s+)?(?:text|message|email|note)\s+(?:to|for)\s+)"
    rf"(?P<recipient>{_NAME})[ ,:]+(?P<body>[^.?!;]+)"
)
_REQUEST = re.compile(
    r"(?:to\s+)?(?:ask(?:ing)?|request(?:ing)?)\s+(?:for\s+)?(?:the\s+)?"
    r"(?P<metric>[a-z -]+?)(?:\s+(?:one|option|offer|plan|alternative))?",
    re.I,
)
_LIST = re.compile(
    r"(?:with|including|showing|listing|giving|stating|to list)\s+(?:(?:all|both|the|their)\s+)*(?:(?P<count>two|three|four|\d+)\s+)?(?:prices|costs|totals|quotes|amounts)",
    re.I,
)


def offer_message(users):
    text = users[-1]
    if not chat_record._DRAFT.search(text) and not re.search(r"(?i)\btext\b", text):
        return
    if text.count("$") == 0 and len(users) > 1 and users[-2].count("$") >= 2:
        # Only borrow an immediately preceding declarative set of offers.
        prior = users[-2]
        if len(prior) > 2000 or re.search(
            r"(?i)\?|\b(?:except|excluding|ignore|avoid|skip|forget|exclude|change)\b",
            prior,
        ):
            return
        text = prior.rstrip(". ") + ". " + text
    if text.count("$") < 2 or re.search(
        r'["“”]|\b(?:maybe|if|said|asked|suppose|might|unless|not|instead)\b',
        text,
        re.I,
    ):
        return
    pieces = re.split(r"[.;!?]\s+|\n", text)
    facts = []
    request = None
    for part in pieces:
        command = _MESSAGE.fullmatch(part.strip(" .!?"))
        if not command:
            facts.append(part)
            continue
        if request:
            return
        body = command["body"].strip()
        # A quantity attached to the deliverable can scope the quoted prices.
        demand = re.search(r"(?i)\s+for\s+(\d{1,6}\s+[a-z]+)$", body)
        if demand:
            facts.append(demand[1])
            body = body[: demand.start()]
        listing = _LIST.fullmatch(body)
        if listing and listing["count"]:
            count = {"two": 2, "three": 3, "four": 4}.get(
                listing["count"].lower(), listing["count"]
            )
            if str(count) != str(text.count("$")):
                return
        reference = _REQUEST.fullmatch(body)
        purpose = (
            "list"
            if _LIST.fullmatch(body)
            else "request"
            if reference
            and chat_record._LOW_COST.fullmatch(reference["metric"].replace("-", " "))
            else None
        )
        if not purpose:
            return
        request = (command["recipient"], purpose)
    context = ". ".join(facts)
    if request and not re.search(
        r"(?i)\?|\b(?:tell|calculate|compare|choose|pick|write|draft|explain|send|summarize|plan)\b",
        context,
    ):
        return context, *request
