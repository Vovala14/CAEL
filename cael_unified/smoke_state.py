"""Track electrical smoke observations by source, with explicit temporal updates."""
import re

_SOURCE = r'(?P<kind>socket|outlet|receptacle|power\s+strip|extension\s+cord)'
_LOCATION = (r'(?:\s+(?:in|at|by|behind|under|near|beside|next to)\s+(?:the\s+)?'
             r'(?P<where>(?:(?!\b(?:is|are|was|were|has|had|started|stopped|still|again|smok\w*|emit\w*|'
             r'giv\w*|back|no|keeps?|and|the|all[- ]clear|safe|after|confirm\w*|clear\w*|inspect\w*)\b)[\w-]+(?:[ \t]+|(?=[.!?,;]|$))){1,7}))?')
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


_VERIFIER = re.compile(r'\b(?:firefighters?|fire (?:crew|department|service|marshal)|responders|electrician|technician)\b', re.I)
_VERIFIED_CLEAR = re.compile(
    r"\b(?:all[- ]clear|(?:it|safe|cleared|outlet|socket|receptacle|cord|strip)\b[^.;?!]{0,42}\bsafe(?: to use)?"
    r"|no (?:remaining |further )?(?:danger|fire hazard|fault|electrical fault)|declared safe)\b", re.I)
_INSPECTED = re.compile(r"\b(?:inspect\w*|test(?:ed)?|examin\w*|check(?:ed)?|confirm\w*|declar\w*|verified|gave)\b", re.I)
_UNCERTAIN = re.compile(r"\b(?:if|whether|might|could|would|may|suppose|hypothetical|not|never|haven't|hasn't|didn't|won't|waiting)\b", re.I)
_REFERENCE = re.compile(r'^\s*(?:they|he|she|the[y]? contractor|it|that)\b', re.I)


class ElectricalSmoke:
    def __init__(self):
        self.active = {}
        self.last_source = None
        self.verifier = None

    def _source(self, device, use_last=False):
        if not device:
            if len(self.active) == 1:
                return next(iter(self.active))
            return self.last_source if not self.active and use_last else None
        kind = device['kind'].casefold()
        kind = 'outlet' if kind in ('outlet', 'socket', 'receptacle') else ' '.join(kind.split())
        location = ' '.join((device['where'] or device['room'] or '').casefold().split())
        matches = [key for key in self.active if key[0] == kind]
        if not location:
            if len(matches) == 1:
                return matches[0]
            if not matches and use_last and self.last_source and self.last_source[0] == kind:
                return self.last_source
        return kind, location

    def observe(self, clause):
        """Consume a smoke update. Return whether the electrical rule owned this clause."""
        device = _DEVICE.search(clause)
        is_smoke = bool(re.search(r'\bsmok(?:e|es|ing)\b', clause, re.I))
        resolved = _CLEARED.search(clause)
        verifier = self.verifier
        self.verifier = None
        historical = _HISTORICAL.search(clause) and not _FRESH.search(clause)
        if not historical and not _UNCERTAIN.search(clause):
            source = self._source(device)
            professional = bool(_VERIFIER.search(clause))
            if professional and source and _INSPECTED.search(clause):
                self.verifier = source
            if professional and source and _INSPECTED.search(clause) and _VERIFIED_CLEAR.search(clause):
                self.active.pop(source, None)
                return True
            if verifier and _REFERENCE.match(clause) and not device and _VERIFIED_CLEAR.search(clause):
                self.active.pop(verifier, None)
                return True
        if not is_smoke and not resolved:
            return False
        if not device and not self.last_source:
            return False
        if resolved and not historical and not _UNCERTAIN.search(clause):
            status = 'cleared'
        elif _NONASSERTED.search(clause):
            return bool(device)
        elif historical:
            return bool(device)
        elif _NEGATED.search(clause):
            status = 'negated'
        elif (device and (_SUBJECT_SMOKE.search(clause) or _PREDICATE.search(clause))) or (
                not device and _SUBJECT_SMOKE.search(clause) and _FRESH.search(clause)
                and not re.search(r'\b(?:from|out of|around)\b', clause, re.I)):
            status = 'current'
        else:
            return False
        key = self.last_source if not device and status == 'current' else self._source(device, use_last=True)
        if key is None:
            return True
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
