"""Render short messages from a supplied situation and speech act."""
from dataclasses import dataclass
import re

from . import chat_compose

_WRITE = re.compile(r"\b(?:what (?:could|can|should|would) i (?:write|text|say|send)|how (?:can|do|should) i (?:ask|tell|remind|thank|decline|apologize)|"
                    r"(?:write|draft|compose|send|word|phrase)\b.{0,45}\b(?:message|note|text|email|reply)|what words|how (?:should|can) i (?:word|phrase))\b", re.I)
_ROLE = r"(?:my |our |a |an |the )?(?:old |new |former )?(?:friends?|colleagues?|coworkers?|classmates?|teammates?|flatmates?|roommates?|neighbors?|neighbours?|cousins?|sisters?|brothers?|parents?|managers?|volunteers?|hosts?|teachers?|clients?|partners?)"
_THANK = re.compile(r"\b(?:who|for) (?P<did>[^!.?]{3,100})",re.I)
_PAST = {'helped':'helping','watched':'watching','brought':'bringing','covered':'covering','gave':'giving',
         'drove':'driving','fed':'feeding','taught':'teaching','hosted':'hosting','returned':'returning','sent':'sending',
         'shared':'sharing','looked':'looking','lent':'lending','took':'taking','made':'making','picked':'picking',
         'fixed':'fixing','showed':'showing','kept':'keeping','ran':'running','checked':'checking'}
_COMMIT = re.compile(r"\b(?:i (?:promised|agreed|offered|committed)(?: (?:someone|them))? to|i (?:told|said to) .+? i(?:'d| would)|i said i(?:'d| would)) (?P<activity>[^.!?;,]{2,100})",re.I)
_PULL_OUT = re.compile(r"\b(?:can't|cannot|won't be able to|no longer can|have to (?:cancel|back out)|need to (?:cancel|back out)|have a conflict)\b",re.I)
_BORROW = re.compile(rf"\b(?:i (?:lent|loaned) (?:my |our |a |the )?(?P<thing>[a-z][\w -]{{1,37}}?) to {_ROLE}|"
                     rf"{_ROLE} borrowed (?:my |our |the )?(?P<other>[a-z][\w -]{{1,37}}?)(?=\s+(?:for|last|yesterday|a while|on|and|from)\b|[.,!?]|$))",re.I)
_UNSUPPORTED = re.compile(r"\b(?:without|don't|do not|avoid|must|formal complaint|legal|unless|instead|but also|do both|"
                          r"haiku|rhyme|poem|translate|in (?:french|hebrew|spanish)|exactly)\b",re.I)
_STYLE = re.compile(r"^(?:(?:please|could you|can you) )?(?:make (?:it|that)|keep (?:it|that)|say (?:that|it)|rewrite (?:it|that)) "
                    r"(?:(?:a (?:bit|little) |more |less |much )?(?:formal|casual|friendly|shorter|short|brief|warmer|concise)"
                    r"|(?:in |to )?(?:one|a single) sentence)(?:(?: and |,? ?)(?:keep (?:it|that) |in |to |(?:it |that )?to )*(?:one|a single) sentence)?[.!?]*$",re.I)


@dataclass(frozen=True)
class Speech:
    kind: str
    subject: str


def _gerund(verb):
    if verb in _PAST:
        return _PAST[verb]
    if verb.endswith('ing'):
        return verb
    if verb.endswith('ied'):
        return verb[:-3]+'ying'
    if verb.endswith('ed') and len(verb)>4:
        from . import dictionary
        senses, base = dictionary.senses(verb, 'verb')
        if senses and base and base != verb:
            return (base[:-1] if base.endswith('e') and not base.endswith('ee') else base) + 'ing'
    return None


# More speech acts. Each is read from what the person says happened, and fills a message from their own details
# (the occasion, the thing, the plan, the reason) rather than picking a stored message by shared words.
_WRITE_MORE = re.compile(r"\b(?:what (?:could|can|should|would) i (?:write|text|say|send)(?: them| her| him)?|"
                         r"how (?:do|can|should|could) i (?:\w+ )?(?:tell|raise|bring (?:it |this )?up|mention|say)|"
                         r"(?:write|text|message)\b)", re.I)
_CONGRATS = re.compile(r"\bcongratulat\w*\s+(?:my |our )?(?P<who>[a-z]+)?\s*on\s+(?:his |her |their |the )?(?P<occ>[a-z][a-z' -]{2,40}?)"
                       r"(?=[.,!?]|\s+(?:what|how|and|but|so)\b|$)", re.I)
_GIVEBACK = re.compile(r"\b(?:lent|loaned|gave) me (?:a |an |the |their |his |her |some )?(?P<thing>[a-z][a-z -]{1,30}?)"
                       r"(?=\s+(?:months?|weeks?|years?|ages|a while|ago|last|and|but|for)\b|[.,!?])", re.I)
_LATE = re.compile(r"\b(?:months|weeks|years|ages|a long time|a while|still haven.t|haven.t (?:returned|given))\b", re.I)
_CANCEL = re.compile(r"\bcancel\w*\s+(?:a |the |our |my )?(?P<plan>(?:dinner|lunch|drinks|coffee|breakfast|meeting|plans?|"
                     r"trip|visit|party|date|call|game|session|class)(?: with [a-z ]{2,25}?)?)(?=\s+(?:tonight|today|tomorrow|this|on|"
                     r"because|as|since|but)\b|[.,!?]|$)", re.I)
_WHEN = re.compile(r"\b(tonight|today|tomorrow|this (?:evening|weekend|afternoon|morning)|on (?:monday|tuesday|wednesday|thursday|"
                   r"friday|saturday|sunday))\b", re.I)
_REASON = re.compile(r"\b(?:because|as|since) (?P<why>i(?:'m| am) [a-z ]{2,30}?|i (?:feel|have|'ve got) [a-z ]{2,30}?)(?=[.,!?]|\s+(?:what|how|and)\b|$)",
                     re.I)
_ISSUE = re.compile(r"\b(?:tell (?:a |my |the |our )?[a-z]+ that|my (?P<owner>[a-z]+)'s)\s+(?P<issue>[^.?!]{5,80}?)(?=[.?!]|\s+(?:how|what)\b|$)",
                    re.I)
_GENTLY = re.compile(r"\s*\b(?:politely|nicely|kindly|gently|without (?:falling out|upsetting|offending|annoying|being rude|"
                     r"making it awkward|causing (?:a )?(?:row|fuss|problems))(?: with (?:them|him|her))?)\b", re.I)


# news told as a fact ("My friend just had a baby"), for a congratulations message
_EVENT = re.compile(r"\b(?:just |has just |have just |recently )?(?:had (?:a |their |her |his )?(?P<baby>baby(?: (?:boy|girl))?)\b|"
                    r"got (?P<eng>engaged|married)\b|(?:passed|finished) (?:her |his |their )?(?P<exam>exams?|driving test|degree|finals)\b|"
                    r"bought (?:a |their |her |his )?(?:first )?(?P<house>house|home|flat)\b)", re.I)
# someone moving on ("My colleague is leaving after ten years"), for a card
_LEAVING = re.compile(r"\b(?:is|'s|are|'re)\s+(?P<how>leaving|retiring|moving away|moving on)\b(?:[^.?!]*?\bafter (?P<years>[a-z0-9 -]{1,20}?years?))?",
                      re.I)
# something broken for whoever has to fix it ("My boiler has been broken for three days ... my landlord")
_BROKEN = re.compile(r"\b(?:my|the|our) (?P<thing>[a-z][a-z ]{1,25}?) (?P<state>(?:has been|is|'s|has|keeps) (?:broken|not working|leaking|"
                     r"stopped working|broken down|out of order|faulty|making [a-z ]+? noises?)(?: for [a-z0-9 ]{2,20}?(?:days?|weeks?|months?))?)"
                     r"(?=[.,!?]|\s+(?:and|but|so|what|how)\b|$)", re.I)
_RESPONSIBLE = re.compile(r"\b(?:landlord|landlady|letting agent|agent|property manager|housing (?:association|officer)|council|"
                          r"maintenance|caretaker|building manager)\b", re.I)


def _you(text):
    """Their side of the situation, said to them: "their music" -> "your music"."""
    text = re.sub(r"\b(?:their|his|her)\b", 'your', text, flags=re.I)
    text = re.sub(r"\b(?:they|he|she)\b", 'you', text, flags=re.I)
    return re.sub(r"\byou (is|was|has|drops|plays|leaves|makes|does)\b",
                  lambda m: 'you ' + {'is': 'are', 'was': 'were', 'has': 'have'}.get(m[1], m[1][:-1] if m[1].endswith('s') else m[1]), text)


def _more(t):
    if not _WRITE_MORE.search(t):
        return None
    if re.search(r"\bthank", t, re.I) and (m := re.search(rf"\b{_ROLE} (?P<verb>[a-z]+) (?P<rest>[a-z][^.!?]{{2,60}}?)"
                                                              rf"(?: for (?:me|us))?[.!?]", t, re.I)):
        verb = _gerund(m['verb'].lower())               # "took in a parcel" -> "taking in a parcel"
        if verb:
            rest = re.sub(r"\b(?:my|our)\b", lambda w: w[0], m['rest'])
            rest = re.sub(r"^(\w+ )?(?:a|an) ", lambda w: (w[1] or '') + 'the ', rest)
            return Speech('thanks', f'{verb} {rest}')
    if m := _CONGRATS.search(t):
        return Speech('congratulate', _you(m['occ'].strip()))
    if m := _EVENT.search(t):
        occ = ('the new baby' if m['baby'] else 'your engagement' if m['eng'] == 'engaged' else 'your wedding' if m['eng']
               else f"passing your {m['exam']}" if m['exam'] else 'your new home')
        return Speech('congratulate', occ)
    if m := _LEAVING.search(t):
        years = (m['years'] or '').strip()
        work = bool(re.search(r"\b(?:colleague|boss|manager|co-?worker|teammate|team|teacher|work|office|job)\b", t, re.I))
        return Speech('farewell', '|'.join([m['how'].lower(), years, 'work' if work else '']))
    if (m := _BROKEN.search(t)) and _RESPONSIBLE.search(t):
        return Speech('report', f"the {m['thing'].strip()} {m['state'].strip()}")
    if (m := _GIVEBACK.search(t)) and re.search(r"\b(?:back|return\w*)\b", t, re.I):
        return Speech('giveback' + ('-late' if _LATE.search(t) else ''), m['thing'].strip())
    if m := _CANCEL.search(t):
        when = _WHEN.search(t)
        why = _REASON.search(t)
        return Speech('cancel-plan', '|'.join([m['plan'], when[1] if when else '', why['why'] if why else '']))
    m = _ISSUE.search(_GENTLY.sub('', t))
    # a problem to raise: asked as tell/raise/bring up/mention, and stated with a verb ("their music is too loud",
    # "your tree drops leaves"), not just a thing ("my friend's birthday")
    if m and re.search(r"\b(?:tell|raise|bring (?:it|this) up|mention)\b", t, re.I) and re.search(
            r"\b(?:is|are|was|were|keeps?|never|always|drops?|leaves?|blocks?|plays?|makes?|takes?|leaks?|"
            r"won't|doesn't|don't|isn't|aren't|has|have|\w+s (?:all|over|into|onto|on|in|up))\b", m['issue'], re.I):
        issue = m['issue'].strip()
        if m['owner']:
            issue = f"your {issue}"
        issue = _you(issue)
        if not re.match(r"your\b", issue, re.I):
            # not their doing ("the boiler has stopped working"): a report to whoever is responsible for fixing it
            return Speech('report', issue)
        return Speech('raise', issue)
    # "apologise to my friend for missing her birthday party": an apology for what the person did
    if m := _APOLOGY.search(t):
        did = _you(re.sub(r"\b(?:my|our)\b", lambda w: w[0], m['did'].strip()))
        return Speech('apology', did)
    return None


_APOLOGY = re.compile(r"\b(?:apologi[sz]e|say sorry|make (?:it )?up)\b(?: to [a-z' ]{2,30}?)? for (?P<did>[a-z][^.!?]{3,70}?)"
                      r"(?=[.!?]|\s+(?:what|how)\b|$)", re.I)


def read(text):
    t=text.replace('’',"'").strip()
    if not chat_compose._safe(t):
        return None
    if not _UNSUPPORTED.search(_GENTLY.sub('', t)) and (found := _more(t)):
        return found
    if _UNSUPPORTED.search(t) or not _WRITE.search(t):
        return None
    if re.search(r'\bthank(?:s|[ -]you)?\b',t,re.I):
        recipient = re.search(rf'\b{_ROLE}\b',t,re.I)
        clause = _THANK.search(t,recipient.end()) if recipient else None
        if clause:
            phrase=clause['did'].strip()
            first,_,rest=phrase.partition(' ')
            verb=_gerund(first.lower())
            if verb and rest and not re.search(r'\b(?:who|that i|because|but|which)\b',rest,re.I):
                return Speech('thanks',verb+' '+rest)
    if _PULL_OUT.search(t) and (m:=_COMMIT.search(t)):
        subject=re.split(r"\s+(?:but|and (?:now|then|i)|except)\b",m['activity'],maxsplit=1,flags=re.I)[0]
        subject=re.sub(rf'\b(help|meet|visit) {_ROLE}\b',r'\1 you',subject,flags=re.I)
        if subject:return Speech('cancel',subject)
    if (m:=_BORROW.search(t)) and re.search(r'\b(?:back|return\w*|remind\w*)\b',t,re.I):
        return Speech('return',m['thing'] or m['other'])
    return None


def render(request,short=False):
    x=request.subject.strip(' ,?.!')
    if request.kind=='congratulate' and 'baby' in x:
        return ('Congratulations on the new baby! Sending you all so much love.' if short else
                'Congratulations on the new baby! I’m so happy for you. No need to reply, just sending lots of love. '
                'Let me know if I can drop anything round when you’re settled.')
    if request.kind=='farewell':
        how, years, work = (x.split('|') + ['', ''])[:3]
        over = f' over the past {years}' if years else ''
        if how == 'retiring':
            return (f'Happy retirement! Thank you for everything{over}.' if short else
                    f'Happy retirement! Thank you for everything{over}: your help, your patience and your good humour. '
                    f'It won’t be the same without you. Enjoy every minute of what comes next.')
        bond = f'working with you{over}' if work else f'having you around{over}'
        return (f'It’s been a pleasure {bond}. All the best for what’s next!' if short else
                f'It’s been a real pleasure {bond}. Thank you for all your help and for making the days better. '
                f'You’ll be missed! Wishing you all the best for what comes next, and please keep in touch.')
    if request.kind=='congratulate':
        x = x if re.match(r'(?:your |the |\w+ing\b)', x) else f'your {x}'      # "passing your test", "your new job"
        return (f'Congratulations on {x}!' if short else
                f'Congratulations on {x}! That’s brilliant news and so well deserved. I’m so pleased for you.')
    if request.kind.startswith('giveback'):
        sorry = ' Sorry I hung on to it for so long!' if request.kind.endswith('late') else ''
        return (f'Thanks for lending me the {x}.{sorry}' if short else
                f'Thank you so much for lending me the {x}, I really enjoyed it.{sorry}')
    if request.kind=='cancel-plan':
        plan, when, why = (x.split('|') + ['', ''])[:3]
        plan = re.sub(r' with [a-z ]+$', '', plan)       # said to the people it was with
        when = ' ' + re.sub(r'\b(on )(\w)', lambda m: m[1] + m[2].upper(), when.lower()) if when else ''
        because = f' {why[0].upper()}{why[1:]} and don’t want to pass anything on.' if re.search(r'ill|sick|unwell|cold|flu|bug', why, re.I) \
            else (f' {why[0].upper()}{why[1:]}.' if why else '')
        if short:
            return f'Sorry, I have to cancel {plan}{when}.{because} Can we rearrange?'
        return (f'Hi, I’m really sorry, but I’m going to have to cancel {plan}{when}.{because} '
                f'I was looking forward to it. Could we rearrange for another day soon?')
    if request.kind=='report':
        return (f'Hi, just to let you know: {x}. Could you arrange for it to be looked at?' if short else
                f'Hi, I wanted to let you know that {x}. Could you arrange for it to be looked at as soon as possible, '
                f'and let me know what happens next? Thanks.')
    if request.kind=='apology':
        return (f'I’m really sorry for {x}.' if short else
                f'I’m really sorry for {x}. I know it mattered, and I feel bad about it. '
                f'Can I make it up to you soon?')
    if request.kind=='raise':
        return (f'Hi, have you got a minute? I wanted to mention that {x}.' if short else
                f'Hi, have you got a minute? I wanted to mention, in case you hadn’t noticed, that {x}. '
                f'It’s not a big deal, but could we find a way to sort it that works for both of us?')
    if request.kind=='thanks':
        return f'Thanks so much for {x}!' if short else f'Thank you for {x}. I really appreciate the help.'
    if request.kind=='cancel':
        return f'I’m sorry, I said I could {x}, but I can’t make it after all.' if short else f'I’m sorry, I know I said I could {x}, but I can’t make it after all. I wanted to tell you now so you have time to make another plan.'
    return f'Could I pick up my {x} sometime this week?' if short else f'Hey, could I get my {x} back this week? I’m happy to pick it up when it’s convenient for you.'


def reply(messages):
    t=messages[-1]['content']
    req=read(t)
    short=False
    if not req and _STYLE.fullmatch(t.strip()) and len(messages)>=3 and messages[-2]['role']=='assistant' and messages[-3]['role']=='user':
        req=read(messages[-3]['content'])
        if not req or messages[-2]['content'] not in (render(req),render(req,True)):
            return None
        short=True
    if req:
        result = dict(route='chat/everyday-message', response=render(req,short),
                      details='Message based on the supplied event and speech act.')
        if short:
            result['revises_visible_reply'] = True
        return result
    return None
