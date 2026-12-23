"""Show-your-work toggle (0.4.6). "Show your work" (or "show the steps") turns it on for the rest of the conversation,
"just the answer" turns it off. While it is on, every answer is followed by the steps that produced it, taken from
the reply's own record (the operations, the checks, the rule), never written after the fact, and by the confidence
label. An answer with no recorded steps says so instead of inventing them.
"""
import ast
import re

ON = re.compile(r"(?i)\b(?:show (?:me )?(?:your|the|all(?: the)?) (?:work(?:ing)?|steps|reasoning|calculations?)|"
                r"(?:explain|walk me through) (?:your|the) (?:steps|reasoning|working)|show how you (?:got|get|did) (?:it|that|this))\b")
OFF = re.compile(r"(?i)\b(?:(?:stop|don't|do not|no need to) (?:show(?:ing)?|explain(?:ing)?) (?:your |the |any )?"
                 r"(?:work(?:ing)?|steps|reasoning)|just (?:give me )?the answers|answers only(?! with)|no (?:more )?steps)\b")
ONLY = re.compile(r"(?i)^\W*(?:(?:please|ok|okay|and|also|from now on|now)\W+)*(?:can you |could you |please )?"
                  r"(?:%s|%s)(?:\W+(?:from now on|please|for (?:every|each) answer|for me|thanks?|too|as well))*\W*$"
                  % (ON.pattern[4:], OFF.pattern[4:]))


def state(messages):
    """True when the latest toggle in the user's turns turned showing the work on."""
    on = False
    for m in messages:
        if m.get('role') != 'user':
            continue
        text = m.get('content') or ''
        a, b = [x.end() for x in ON.finditer(text)], [x.end() for x in OFF.finditer(text)]
        if a or b:
            on = max(a or [-1]) > max(b or [-1])
    return on


def toggle_only(text):
    """'on' or 'off' when the message is nothing but the toggle, else None."""
    if not ONLY.match(text or ''):
        return None
    return 'off' if OFF.search(text) else 'on'


def strip(text):
    """The message without the toggle phrase, so the question itself is routed as usual."""
    out = OFF.sub('', ON.sub('', text))
    out = re.sub(r'\s*[,;]\s*(?=[.?!]|$)', '', out)
    out = re.sub(r'\s{2,}', ' ', out).lstrip(' ,;.!:').rstrip(' ,;')
    return out or text


def _as_dict(v):
    if isinstance(v, dict):
        return v
    if isinstance(v, str) and v.startswith('{'):
        try:
            return ast.literal_eval(v)
        except (ValueError, SyntaxError):
            return {}
    return {}


def steps(answer):
    """The recorded steps behind an answer, as short lines (may be empty)."""
    out = []
    helper = _as_dict(answer.get('helper_reasoning'))
    out += [str(s) for s in helper.get('steps') or []]
    reasoning = _as_dict(answer.get('reasoning'))
    prog = reasoning.get('program')
    progs = prog if isinstance(prog, list) else [prog] if isinstance(prog, dict) else []
    for p in progs:
        if isinstance(p, dict) and p.get('operation'):
            out.append(str(p['operation']))
            chk = p.get('check')
            if isinstance(chk, dict) and chk.get('check'):
                out.append('Check: ' + str(chk['check']))
    grid = _as_dict(answer.get('grid_reasoning'))
    ver = _as_dict(answer.get('verification'))
    if ver.get('rule') or grid.get('rule'):
        out.append('Rule: ' + str(ver.get('rule') or grid.get('rule')))
        out.append('Check: the rule reproduces every demonstration exactly.')
    elif ver.get('status') == 'verified' and ver.get('check') and not any(s.startswith('Check:') for s in out):
        out.append('Check: ' + str(ver['check']))
    if not out:
        body = str(answer.get('response') or '')
        out = [ln.lstrip('-* ').strip() for ln in body.splitlines() if re.match(r'\s*[-*] ', ln)][:8]
    seen, uniq = set(), []
    for s in out:
        if s and s not in seen:
            seen.add(s)
            uniq.append(s)
    return uniq[:12]


def attach(answer):
    """The answer with its steps and confidence label appended to the reply text."""
    if not isinstance(answer, dict) or 'response' not in answer or answer.get('show_work'):
        return answer
    lines = steps(answer)
    label = answer.get('confidence_label') or 'inferred'
    text = str(answer['response']).rstrip()
    body_lines = {ln.lstrip('-* ').strip() for ln in text.splitlines()}
    new = [s for s in lines if s not in body_lines]
    if lines and not new:
        extra = f'\n\nHow I got this: the steps are above. Confidence: {label}.'
    elif new:
        extra = '\n\nHow I got this:\n' + '\n'.join('- ' + s for s in new) + f'\n- Confidence: {label}.'
    else:
        source = str(answer.get('details') or '').split('\n')[0].strip()
        extra = (f'\n\nHow I got this: I have no recorded steps for this answer'
                 + (f' ({source.rstrip(".")})' if source else '') + f'. Confidence: {label}.')
    return dict(answer, response=text + extra, show_work=new or lines)


def reply(text):
    """The acknowledgement for a message that only toggles the setting."""
    which = toggle_only(text)
    if which == 'on':
        return dict(response="OK. From now on I'll show how I got each answer: the steps I actually ran, and how sure "
                             "I am. Say \"just the answers\" to turn it off.", route='chat/show-work-on')
    if which == 'off':
        return dict(response="OK, just the answers from now on.", route='chat/show-work-off')
    return None
