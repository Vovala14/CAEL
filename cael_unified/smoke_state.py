"""Track electrical smoke observations by source, with explicit temporal updates."""
import re

_SOURCE = r'(?P<kind>socket|outlet|receptacle|power\s+strip|extension\s+cord)'
_LOCATION = (r'(?:\s+(?:in|at|by|behind|under|near|beside|next to)\s+(?:the\s+)?'
             r'(?P<where>(?:(?!\b(?:is|are|was|were|has|had|started|stopped|still|again|smok\w*|emit\w*|'
             r'giv\w*|back|no|keeps?)\b)[\w-]+(?:[ \t]+|(?=[.!?,;]|$))){1,7}))?')
_ROOM = r'(?:(?P<room>kitchen|garage|bedroom|bathroom|laundry room|basement|hallway|living room|upstairs|downstairs)\s+)?'
_DEVICE = re.compile(rf'\b{_ROOM}(?:(?:wall|power|electrical)\s+)?{_SOURCE}\b{_LOCATION}', re.I)
_SUBJECT_SMOKE = re.compile(
    r'\bsmoke\b(?!\s+(?:detector|alarm|sensor)\b).{0,65}?\b(?:from|out of|around)\b|\b(?:smoke (?:is|has come) back|smoke again|'
    r'smoke (?:is )?(?:coming|curling|seeping|drifting|billowing|escaping) again)\b', re.I)
_PREDICATE = re.compile(r'\b(?:smoking|smokes|(?:started|began) to smoke|(?:emit\w*|giv\w* off|put\w* out) smoke)\b', re.I)
_HISTORICAL = re.compile(r'\b(?:yesterday|earlier|previously|last (?:night|week|month)|used to|had been|'
                         r'was smoking|was emitting|smoke was|there was smoke|this morning)\b', re.I)
_FRESH = re.compile(r'\b(?:now|again|still|back|right now|just started|continues)\b', re.I)
_NONASSERTED = re.compile(r'\b(?:if|might|could|would|may|suppose|example|hypothetical|said|says|'
                          r'claimed|quoted|imagined)\b', re.I)
_NEGATED = re.compile(r"\b(?:no (?:more )?smoke|not smoking|not emitting|not giving off|not (?:coming|curling|seeping)|"
                      r"isn't smoking|isn't emitting|wasn't smoking|without smoke)\b", re.I)
_CLEARED = re.compile(
    r"\b(?:smoke (?:is gone|(?:has )?cleared|(?:has )?(?:died|stopped)(?: down)?|is no longer (?:there|present))"
    r"|(?:stopped|quit) (?:smoking|emitting smoke|giving off smoke)|no longer (?:smoking|emitting smoke|giving off smoke)"
    r"|(?:firefighters?|fire (?:crew|department|service)|responders|electrician).*?"
    r"(?:all[- ]clear|cleared|(?:said|confirmed) (?:it|the .*?) (?:is|was) safe)"
    r"|(?:they|it) (?:gave (?:us |me )?the all[- ]clear|has been cleared))\b", re.I)


class ElectricalSmoke:
    def __init__(self):
        self.active = {}
        self.last_source = None

    def observe(self, clause):
        """Consume a smoke update. Return whether the electrical rule owned this clause."""
        device = _DEVICE.search(clause)
        is_smoke = bool(re.search(r'\bsmok(?:e|es|ing)\b', clause, re.I))
        resolved = _CLEARED.search(clause)
        if not is_smoke and not resolved:
            return False
        if not device and not self.last_source:
            return False
        if resolved and not re.search(r'\b(?:if|might|could|would|not cleared)\b', clause, re.I):
            status = 'cleared'
        elif _NONASSERTED.search(clause):
            return bool(device)
        elif _HISTORICAL.search(clause) and not _FRESH.search(clause):
            return bool(device)
        elif _NEGATED.search(clause):
            status = 'negated'
        elif (device and (_SUBJECT_SMOKE.search(clause) or _PREDICATE.search(clause))) or (
                not device and _SUBJECT_SMOKE.search(clause) and _FRESH.search(clause)
                and not re.search(r'\b(?:from|out of|around)\b', clause, re.I)):
            status = 'current'
        else:
            return False
        if device:
            kind = device['kind'].casefold()
            kind = 'outlet' if kind in ('outlet', 'socket', 'receptacle') else ' '.join(kind.split())
            location = ' '.join((device['where'] or device['room'] or '').casefold().split())
            key = kind, location
            if not location:
                matches = [source for source in self.active if source[0] == kind]
                if len(matches) == 1:
                    key = matches[0]
                elif self.last_source and self.last_source[0] == kind and not matches:
                    key = self.last_source
        else:
            if status != 'current' and len(self.active) > 1:
                return True
            key = self.last_source
        if status == 'current':
            if key[1]:
                self.active.pop((key[0], ''), None)
            self.active[key] = clause.strip()
            self.last_source = key
        else:
            self.active.pop(key, None)
            # Keep a referent for an explicit recurrence.
            if not self.active:
                self.last_source = key
        return True
