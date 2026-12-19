"""Shared chat/helper/emoji/photo interface for one CAEL model bundle."""
import json
from pathlib import Path
import os
import re
import secrets
import threading

from .bundle import ROOT, digest, open_bundle
from .helper import calculate
from . import smalltalk
from .promptgen import is_prompt_request

# The whole open chat window is sent with every request so nothing said in it is forgotten.
MAX_MESSAGES = 1000

# courtesy before a request: "Quick question:", "Hey,", "Hi!", "Please help:", "Sorry to bother you,", "OK so"
OPENER = re.compile(r"(?i)^\s*(?:(?:(?:quick|one more|a|silly|random|another) question|hey(?: there)?|hi(?: there)?|"
                    r"hello(?: there)?|hiya|please help(?: me)?|help me out|sorry to (?:bother|trouble) you|ok(?:ay)? so|so)"
                    r"\s*[,:!.\-–—]*\s+|"
                    # words that open other sentences too ("Sorry I was late", "Right now", "Well done") count only
                    # when punctuation marks them off
                    r"(?:question|morning|good (?:morning|afternoon|evening)|sorry|excuse me|ok(?:ay)?|um+|erm|well|"
                    r"right|anyway|cael)\s*[,:!.\-–—]+\s+)")


def strip_opener(text):
    """The request without courtesy openers, when a request of three or more words remains; otherwise the text."""
    out = text
    for _ in range(3):
        m = OPENER.match(out)
        if not m:
            break
        rest = out[m.end():]
        if len(re.findall(r"[A-Za-z0-9]+", rest)) < 3:
            break
        out = rest[:1].upper() + rest[1:]
    m = IF_CANT.match(out)
    if m and not (set(re.findall(r"[a-z']+", m['y'].lower())) - IF_CANT_GENERIC):
        # "If I can't stop snoring, what helps?" asks how to stop snoring; the second half only says "help me"
        out = f"How can I {m['x'].strip()}?"
    return out


IF_CANT = re.compile(r"(?i)^\s*(?:if|when|since|because) i (?:can't|cannot|can not|am unable to|struggle to|don't know how to|never manage to) "
                     r"(?P<x>[^,?;]{2,60}),?\s+(?P<y>(?:what|where|how|any|is there|anything)\b[^?]{0,50})\?\s*$")
IF_CANT_GENERIC = set("what where how any is there anything should can could do does did would i my me try helps help change options "
                      "option start begin look choose improve else tricks trick work works wrong doing am are ideas tips can't".split())
# Replies that mean "I could not answer"; for a factual question these trigger the web search (web_search.py).
WEB_FALLBACK_ROUTES = frozenset({'chat/talk-unsure', 'chat/cannot-answer', 'chat/web-not-found', 'chat/web-answer-not-found',
                                 'chat/web-ambiguous', 'chat/web-unavailable', 'chat/local-other', 'chat/local-define',
                                 'chat/local-clarify', 'chat/local-unknown', 'chat/local-howto', 'chat/factual-clarify',
                                 'chat/local-knowledge-ambiguous'})
MAX_CHARACTERS = 400_000
# draw/paint/sketch/render ask for a picture only as the request's verb ("Paint a sunset", "can you draw me a cat");
# "keep paint from dripping down the can" and "a plastic paint tray" are about paint (batch 5, 8 December 2026)
IMAGE = re.compile(r"(?:^|[.!?]\s+|\b(?:please|can you|could you|would you|will you|i want you to|i'd like you to|"
                   # the verb takes an object ("Paint A sunset", "draw ME a cat"); "Paint trays", "paint dripping" are nouns
                   r"i would like you to|help me|let's)\s+)(?:draw|paint|sketch|render)\s+(?:me\s+|us\s+)?"
                   r"(?:a|an|the|some|my|our|his|her|their|this|that|two|three|\d+)\b|"
                   r"\b(?:draw|sketch)\s+(?:me|us)\b|"
                   r"\b(?:make|create|generate|show|give)\b.{0,45}\b(?:image|picture|photo|portrait|pic|illustration)s?\b", re.I)
CODE = re.compile(r'\b(?:python|javascript|code|function|script|program|api|resize|crop|compress|matplotlib|pillow|opencv)\b', re.I)
HOWTO = re.compile(r'^\s*(?:how|why|what is|what are|explain)\b', re.I)
STORY_REQUEST = re.compile(r'(?i)^\s*(?:please\s+)?(?:(?:can|could|would) you\s+)?(?:tell|write|create|make|generate|give)\b.{0,65}\b(?:story|tale|fable)\b')


UNANSWERED=re.compile(r"(?i)^(?:tell me more about that|i don'?t know|i'?m not sure|i could not|i couldn'?t|good question! i don'?t know)|"
                      r"rather not guess|don'?t want to make something up|could not confidently match")


def unanswered(answer):
    """A reply that gives no answer: "tell me more", "not sure", or a not-found / clarify route."""
    if not isinstance(answer,dict):
        return False
    if (answer.get('lookup') or {}).get('attempted'):
        return False  # A completed lookup is not retried with spelling guesses.
    route=str(answer.get('route',''))
    return (route in WEB_FALLBACK_ROUTES or route in ('chat/complete-unknown','error')
            or bool(UNANSWERED.search(str(answer.get('response','')).strip())))


def choice_problem(text):
    matches=list(re.finditer(r'(?m)^\s*([A-D])[.)]\s+(.+?)\s*$',text))
    if not 2<=len(matches)<=4 or [m[1] for m in matches]!=list('ABCD'[:len(matches)]):
        # The web box is one line: "Which is a mammal? A) shark B) whale C) trout D) tuna".
        matches=list(re.finditer(r'(?<![\w])([A-D])[.)]\s+(.+?)(?=\s+[A-D][.)]\s+|\s*$)',text))
        if not 2<=len(matches)<=4 or [m[1] for m in matches]!=list('ABCD'[:len(matches)]):
            return None
    context=text[:matches[0].start()].strip()
    # Three or more A-D options are a multiple-choice question even in continuation style
    # ("It ends at A) 3:55 B) 4:05 C) 3:45"); with two, a question cue is still required.
    if not context or (len(matches)<3 and not re.search(r'(?i)\b(?:choose|select|which|question|answer|continuation)\b|\?',context)):
        return None
    if text[matches[-1].end():].strip():
        return None
    # Strip only a standalone output-format instruction, never story premises.
    context=re.sub(r'(?im)^Choose the correct continuation\. Reply with only A, B, C, or D\.\s*','',context).strip()
    return context,[m[2] for m in matches]


def route_request(text, mode='auto'):
    if mode not in ('auto', 'chat', 'emoji', 'image', 'prompt', 'story'):
        raise ValueError('Unknown assistant mode')
    if mode in ('auto','chat'):
        if is_prompt_request(text):
            return 'prompt'
        if STORY_REQUEST.search(text) and not CODE.search(text):
            return 'story'
    if mode != 'auto':
        return mode
    if choice_problem(text):
        return 'chat'
    if not CODE.search(text) and not HOWTO.search(text):
        if re.search(r'\bemojis?\b', text, re.I):
            return 'emoji'
        if IMAGE.search(text):
            return 'image'
        # "Make a cat on a sofa" asks for a picture; "snacks that won't make a mess" does not. The verb has to be the
        # request itself (sentence start or "can you ..."), and the picture's subject has to be its object.
        asked = re.search(r"(?:^|[.!?]\s+|\b(?:please|can you|could you|would you|will you|i want you to|i'd like you to|"
                          r"i would like you to)\s+)(?:make|create|generate|show)\b(?:\s+me)?\s+(.{1,60})", text.strip(), re.I)
        if asked:
            from cael_image.general_curriculum import curriculum
            if any(re.search(r'\b' + re.escape(w) + r'\b', asked[1], re.I) for _, words in curriculum('expanded').values() for w in words):
                return 'image'
    return 'chat'


def picture_reply(message):
    return message.get('role') == 'assistant' and message['content'].startswith('Created ') and ' image' in message['content'][:60]


def new_picture_request(text):
    """'make a portrait of a man' is a new picture even right after one; 'make it blue' or 'draw it again' is not."""
    return bool(IMAGE.search(text)) and not re.search(r'(?i)\b(?:it|them|that|again|same|instead)\b', text)


def picture_follow_up(messages):
    """'make it blue' right after a picture: an edit of that picture, not a chat message."""
    if len(messages) < 3 or not picture_reply(messages[-2]):
        return False
    from cael_image.scene import is_edit
    text = messages[-1]['content']
    return len(messages) >= 3 and picture_reply(messages[-2]) and is_edit(text) and not new_picture_request(text)


import contextvars as _cv
_STATE_ACTIVE = _cv.ContextVar("cael_state_active", default=False)

class Assistant:
    def __init__(self, bundle=None, output_root=None, language_checkpoint=None, learning_memory=None):
        from .runtime_policy import install
        install()
        self.root, self.manifest = open_bundle(bundle)
        self.output_root = Path(output_root or ROOT / 'outputs' / 'unified').resolve()
        self.output_root.mkdir(parents=True, exist_ok=True)
        self._emoji = self._image = self._chat = self._portrait = None
        self._portrait_synthetic = None
        self._prompt = None
        self._reasoning = None
        self._language = None
        self._language_checkpoint = language_checkpoint
        from .facts import FactLookup
        self._facts = FactLookup()
        self._lock = threading.RLock()
        self._accepted_results = {}
        self._plan_context = threading.local()
        self._learning_memory = learning_memory

    def picture_in_chat(self, text, messages, seed):
        """Chat mode cannot draw, so hand over a ready image prompt and say where to use it."""
        from .vynly import VynlyHelp
        with self._lock:
            if self._prompt is None:
                from .promptgen import PromptGenerator
                self._prompt = PromptGenerator()
            made = self._prompt.respond(text, seed, forced=True, default_kind='image', messages=messages)
        prompt = (made or {}).get('response', '').split('\n', 1)[-1].strip() if made and made.get('route') == 'chat/prompt-image' else ''
        if VynlyHelp.flagged(messages):
            # The vynly.co widget shows plain text, so no Markdown here.
            where = ('I can\'t draw pictures in this chat, but you can make one on Vynly with Generate (vynly.co/generate). '
                     'Here is a prompt to paste there:')
            after = 'Want it in a different style or setting? Tell me, or use the Prompt helper tab.'
            if prompt:
                return dict(route='chat/picture-in-chat', response=f'{where}\n\n{prompt}\n\n{after}', sources=[],
                            details='Chat mode has no picture engine, so CAEL\'s prompt helper wrote an image prompt instead (rule-based, non-neural).')
        else:
            where = 'Picture drawing is off in chat mode. Switch to Auto or Picture mode and ask again, or use this prompt in any image tool:'
            if self.manifest.get('profile') == 'no-images':
                where = 'This bundle has no picture model. Here is a prompt to use in an image tool:'
            after = 'Want a different style or setting? Tell me and I will rewrite the prompt.'
        if not prompt:
            return dict(route='chat/picture-in-chat', response=where.rsplit('.', 1)[0] + '. Tell me what the picture should show and I will write a prompt for it.',
                        sources=[], details='Chat mode has no picture engine; no image was made.')
        return dict(route='chat/picture-in-chat', response=f'{where}\n\n> {prompt}\n\n{after}', sources=[],
                    details='Chat mode has no picture engine, so CAEL\'s prompt helper wrote an image prompt instead (rule-based, non-neural).')

    def vynly_reply(self, text, messages):
        """A Vynly help answer when the message is about vynly.co, else None (cael_unified/vynly.py)."""
        if getattr(self, '_vynly', None) is None:
            from .vynly import VynlyHelp
            self._vynly = VynlyHelp()
        if not self._vynly.chunks or not self._vynly.about_vynly(text, messages):
            return None
        return self._vynly.answer(text, messages)

    def score_endings(self, context, endings):
        """The same unified model's native continuation likelihood interface."""
        with self._lock:
            if self._language is None:
                selected=self._language_checkpoint
                if selected is None:
                    configuration=ROOT/'research/active_models.json'
                    entry=json.loads(configuration.read_text()).get('language') if configuration.is_file() else None
                    if not entry:
                        return None
                    selected=Path(entry['path'])
                    if digest(selected)!=entry['sha256']:
                        raise ValueError('Active language model checksum changed')
                from .count_language import CountLanguage
                self._language=CountLanguage(Path(selected).parent)
            return self._language.score_endings(context,endings)

    def _finish(self, messages, answer, n=2, seed=None, mode='auto'):
        """Last steps on the outer chat answer (goal_frame.py):
        1. a short revision of the previous request ("No meat.", "I don't have any cheese.", "Make it two instead.")
           that got only a clarification or an acknowledgement is applied by answering the earlier request with the
           revision added;
        2. the answer must do what was asked; with no exact or on-topic answer, the best general answer CAEL has,
           ending with one clarifying question."""
        if os.environ.get('CAEL_READER', '1') == '0' or os.environ.get('CAEL_GOAL_CHECK', '1') != '1':
            return answer
        from . import goal_frame
        merged = goal_frame.revision_request(messages, answer)
        if merged:
            try:
                again = self.respond([dict(role='user', content=merged)], n=n, seed=seed, mode=mode)
            except Exception:                          # a failed retry keeps the original answer
                again = None
            route = str(again.get('route', '')) if isinstance(again, dict) else ''
            changed = goal_frame.change_in_previous(messages)
            if changed:                                # "change the day to Thursday": the previous reply with that changed
                return dict(route='chat/goal-revised-value', response=changed, sources=[], replaced_route=answer.get('route'),
                            details='one stated value changed in the previous reply')
            limited = goal_frame.apply_to_previous(messages)
            if limited:                                # a count or limit on a list just given: apply it to that list
                return dict(route='chat/goal-revised-list', response=limited, sources=[], replaced_route=answer.get('route'),
                            details='the stated count or limit applied to the previous list')
            if (route and not goal_frame.ABSTAIN.search(route) and not goal_frame.CLARIFY.search(route)
                    and 'clarify' not in route and not goal_frame.echoes(merged, str(again.get('response', '')))):
                # the re-asked request faces the same card check: generic sleep advice for "...I work night shifts."
                carded = goal_frame.card_instead([dict(role='user', content=merged)], again)
                if carded:
                    return dict(carded, route='chat/goal-card+revised', revised_request=merged, replaced_route=answer.get('route'))
                return dict(again, route=route + '+revised', revised_request=merged, replaced_route=answer.get('route'))
        checked = goal_frame.check(messages, answer)
        found = self._search_instead(messages, checked)
        out = found or self._compare_instead(messages, checked) or checked
        return self._reread(messages, out, n=n, seed=seed, mode=mode) or out

    # replies that answer the person, not a request: never re-asked
    KEEP_ROUTES = re.compile(r"emotion|listen|crisis|urgent|safety|feeling|memory|math|code|calc|show-work|greeting|smalltalk|"
                             r"thanks|identity|reader-detail|goal-revised|noted|possession|still-true")

    def _reread(self, messages, answer, n=2, seed=None, mode='auto'):
        """The general reading of the request (request_reading.py): what kind of answer is wanted, about what, for whom,
        under which limits. A reply that misses the reading (off the goal, the wrong kind of answer, not for the
        person asked about) is asked again in plain words, without the story around it, and the second reply is kept
        when it fits the reading better. Works the same for requests no rule was written for."""
        if (os.environ.get('CAEL_REREAD', '1') == '0' or getattr(self._plan_context, 'rereading', False)
                or not isinstance(answer, dict)):
            return None
        route = str(answer.get('route', ''))
        if self.KEEP_ROUTES.search(route):
            return None
        try:
            from . import reading_answer, request_reading
            reading = request_reading.read(messages)
            if reading.act in ('share', 'fact'):
                return None
            said = str(answer.get('response', ''))
            empty = (said.startswith(self.SHELL_TEXT) or route.startswith(self.NO_ANSWER_ROUTES) or 'last-resort' in route
                     or route.startswith('chat/goal-general') or 'unsure' in route or 'understood' in route)
            misses = request_reading.fits(reading, said)
            built = None
            fallback, best = None, misses              # the best reply so far besides the first, and what it misses
            if empty or misses:
                built = reading_answer.compose(messages)
                built_misses = request_reading.fits(reading, built['response']) if built else None
                if built and not built_misses:
                    # built from the reading: what was asked, for whom, and what they said about their situation
                    return dict(built, sources=[], replaced_route=route,
                                details=f"built from the request reading ({reading.act}); the reply was "
                                        f"{'empty' if empty else 'missing ' + ', '.join(misses)}")
                # a built answer of the right kind and about the request, missing less than the first reply, is kept
                # in hand: a second reply must beat it, not just the first (dev diff, 10 December 2026: a checklist
                # asked again replaced a built answer that only lacked one situation word)
                if built and 'shape' not in built_misses and 'goal' not in built_misses and \
                        (empty or len(built_misses) < len(misses)):
                    fallback, best = dict(built, sources=[], replaced_route=route,
                                          details=f"built from the request reading ({reading.act}); it still misses "
                                                  f"{', '.join(built_misses)}; the reply missed "
                                                  f"{'everything (empty)' if empty else ', '.join(misses)}"), built_misses
            if not misses or any(m.get('role') == 'assistant' for m in messages[:-1]):
                return fallback                        # follow-ups have their own engines, which know the earlier turns
            asked = request_reading.restate(reading)
            last = next((m['content'] for m in reversed(messages) if m.get('role') == 'user'), '')
            if not asked or asked.strip().lower() == last.strip().lower():
                return fallback
            self._plan_context.rereading = True
            try:
                again = self.respond([dict(role='user', content=asked)], n=n, seed=seed, mode=mode)
            finally:
                self._plan_context.rereading = False
            if not isinstance(again, dict):
                return fallback
            text = str(again.get('response', ''))
            again_route = str(again.get('route', ''))
            if (not text.strip() or text.startswith(self.SHELL_TEXT) or again_route.startswith(self.NO_ANSWER_ROUTES)
                    or 'clarify' in again_route or again_route.startswith('chat/goal-general')):
                return fallback
            still = request_reading.fits(reading, text)
            # still the wrong kind of answer (no words to say, no pick): fewer other misses cannot make up for that
            if (len(still) >= len(best) or 'goal' in still or 'shape' in still
                    or request_reading.cover(reading, text) <= request_reading.cover(
                        reading, str((fallback or answer).get('response', '')))):
                return fallback                        # kept only when it is about more of what was asked
            return dict(again, route=again_route + '+reread', reread_as=asked, replaced_route=route,
                        details=f"{again.get('details', '')} | first reply missed {', '.join(misses)}; asked again as: "
                                f"{asked}".strip(' |'))
        except Exception:                              # a reading aid must never break the chat
            return None

    def _compare_instead(self, messages, reply):
        """"What's the difference between X and Y?" answered with a shell, or with encyclopedia openings that are not the
        two things' own articles ("Powwow Pond", "Convertible bond"): the two dictionary senses side by side
        (compare_terms.py)."""
        users = [m for m in messages if m.get('role') == 'user']
        if len(users) != 1 or not isinstance(reply, dict):
            return None
        try:
            from . import compare_terms
            pair = compare_terms.terms(users[-1]['content'])
            if not pair:
                return None
            route = str(reply.get('route', ''))
            text = str(reply.get('response', ''))
            titles = [re.sub(r'\s*\(.*', '', str(s.get('source', ''))).strip().lower() for s in reply.get('sources') or [] if isinstance(s, dict)]
            own = lambda t: any(t in (p, p + 's', p + 'es') or p in (t, t + 's') for p in pair)
            weak = (text.startswith(self.SHELL_TEXT) or route.startswith(self.NO_ANSWER_ROUTES) or 'last-resort' in route
                    or (route == 'chat/relation-evidence' and titles and not all(own(t) for t in titles)))
            return dict(compare_terms.reply(users[-1]['content']), replaced_route=route) if weak and compare_terms.reply(users[-1]['content']) else None
        except Exception:
            return None

    NO_ANSWER_ROUTES = ('chat/guard-unsure', 'chat/team-last-resort', 'chat/open-ended-unsure', 'chat/cause-uncertain', 'chat/relation-unsure',
                        'chat/conversation-card-clarify')
    NO_ANSWER_TEXT = ("I'm not sure of the exact reason", 'A good way to come up with options', "I don't have a reliable",
                      "I don’t have a reliable", "I can't do this one reliably", "I don’t have enough context", "I don't have enough evidence")
    # the general shells of goal_frame.general: honest, but no answer; with web search on, the web explainer may answer
    SHELL_TEXT = NO_ANSWER_TEXT + ("I can't give you the exact", "I can't give you the details", "I can't say that reliably",
                                   "I don't have checked", "A safe general order", "A careful way to approach it",
                                   "Choose one small example", "Weigh it on the facts", "A safe general order",
                                   # the how-to shell of goal_frame.GENERAL was missing, so "What's a way to ..." questions
                                   # with no card never reached the web reader (set C, 8 December 2026)
                                   "I don't have tested steps", "I don’t have tested steps", "I don’t have checked",
                                   "A careful search usually works", "A simple way to plan it")

    def _search_instead(self, messages, reply):
        """When the answer is "I don't know" (or the general shell) for a why / how-does question, look the explanation up
        (why_search.py) instead of stopping there. Only the first turn of a topic: follow-ups keep their own engines."""
        if not isinstance(reply, dict) or os.environ.get('CAEL_WHY_SEARCH', '1') == '0':
            return None
        users = [m for m in messages if m.get('role') == 'user']
        if not users:
            return None
        text = str(reply.get('response', ''))
        try:
            from . import web_explain
            why_loose = web_explain.misses(users[-1]['content'], reply) if len(users) == 1 else ''
        except Exception:
            why_loose = ''
        loose = bool(why_loose) and os.environ.get('CAEL_WEB_SEARCH', '1') != '0'
        if len(users) == 1 and (str(reply.get('route', '')).startswith(self.NO_ANSWER_ROUTES) or text.startswith(self.SHELL_TEXT) or loose):
            # first turn of a knowledge question with no answer: the open web, read for sentences that do the asked
            # job (web_explain.py); only with web search on
            try:
                from . import web_explain
                found = web_explain.answer(users[-1]['content'])
            except Exception:                          # a lookup must never break the chat
                found = None
            if found:
                return dict(found, replaced_route=reply.get('route'))
        if why_loose in ('title', 'work', 'card'):
            # what we had is plainly about something else (a film named "Pink Flamingos", "Gobos are ..."): saying so
            # beats answering a different question
            return dict(route='chat/off-topic-withheld', replaced_route=reply.get('route'), sources=[],
                        response="I don't have a reliable answer to that one. What I found was about something else, "
                                 "so I've left it out rather than guess. If you tell me a bit more about what you want "
                                 "to know, I'll try again.")
        if not (str(reply.get('route', '')).startswith(self.NO_ANSWER_ROUTES) or text.startswith(self.NO_ANSWER_TEXT)):
            return None
        try:
            from . import why_search
            found = why_search.reply(users[-1]['content'])
        except Exception:                              # a lookup must never break the chat
            found = None
        if found:
            return dict(found, replaced_route=reply.get('route'))
        return None

    def respond(self, messages, n=2, seed=None, mode='auto', _agents=True, _improve=None):
        answer = self._respond_unchecked(messages, n=n, seed=seed, mode=mode, _agents=_agents, _improve=_improve)
        if (mode in ('auto', 'chat') and _agents and os.environ.get('CAEL_STATE', '1') != '0' and not _STATE_ACTIVE.get()
                and isinstance(messages, list) and messages):
            # one reading of the request for every kind of reply: the reply is checked against it, and rebuilt from it
            # when it misses (request_state.py)
            from . import request_state
            token = _STATE_ACTIVE.set(True)
            try:
                answer = request_state.select(self, messages, answer)
            except Exception:
                pass
            finally:
                _STATE_ACTIVE.reset(token)
        return answer

    def _respond_unchecked(self, messages, n=2, seed=None, mode='auto', _agents=True, _improve=None):
        if mode in ('auto', 'chat'):
            try:
                from .rate_chain import reply as _rate_chain
                from .rota import reply as _rota
                worked = _rate_chain(messages) or _rota(messages)   # a sum read by its units, or a rota: exact, or nothing
            except Exception:
                worked = None
            if worked:
                return worked
        answer = self._respond_outer(messages, n=n, seed=seed, mode=mode, _agents=_agents, _improve=_improve)
        if isinstance(answer, dict) and (answer.get('hazards') or answer.get('electrical_status') or answer.get('contract_checked') or answer.get('independent_checked') or
                                         (answer.get('route') == 'chat/structured-message-tasks' and
                                          set(answer.get('completed_tasks', {})) == {'draft'} and answer.get('draft_checked')) or
                                         answer.get('route', '').startswith('chat/web-evidence-')):
            return answer
        # Final writers may rephrase an open response, but cannot overwrite checked evidence or a validated plan.
        if isinstance(answer, dict) and (answer.get('route') in ('chat/followup-evidence', 'chat/followup-working')
                                         or (answer.get('compound_state') or {}).get('kind') == 'plan'):
            return answer
        accepted=answer
        if (_agents and mode in ('auto', 'chat') and isinstance(answer, dict) and os.environ.get('CAEL_READER', '1') != '0'
                and os.environ.get('CAEL_DELIVERABLE', '1') != '0'):
            # one deliverable (a message, a plan, an explanation) and the user's edits to it, finished as a whole,
            # whichever layer answered first (deliverable.py)
            from . import confidence, deliverable
            done = deliverable.follow_up_choice(messages, answer) or deliverable.finish(self, messages, answer, n=n, seed=seed, mode=mode)
            if done:
                answer = confidence.attach(dict(done, completion=answer.get('completion', {})))
        if (_agents and mode in ('auto', 'chat') and isinstance(answer, dict) and os.environ.get('CAEL_LEXICON', '1') != '0'):
            answer = self._read_unseen(messages, answer, n=n, seed=seed, mode=mode, _improve=_improve)
        if mode in ('auto','chat') and isinstance(answer,dict) and not answer.get('hazards'):
            from . import confidence, deliverable, accepted_results, reply_completion, request_reading
            from .knowledge import _relation_terms, _RELATION
            from .knowledge_query import canonical_question
            latest=messages[-1]['content']
            parsed=(self._facts.knowledge_query.parse(latest)
                    if re.match(r'(?i)^(?:why|what causes|how come)\b',canonical_question(latest)) else None)
            if parsed and parsed.get('static') and re.match(r'(?i)^(?:why|what causes|how come)\b',parsed['original']):
                present=_relation_terms(answer.get('response',''))
                asked=_relation_terms(latest)
                abstained = (deliverable.FAILED.search(answer.get('response','')) or
                             re.search(r"(?i)\b(?:don't|do not|couldn't|could not) have reliable (?:facts|information|knowledge)\b",
                                       answer.get('response','')))
                weak=abstained or len(present&asked)<min(2,len(asked))
                if weak and not answer.get('sources'):
                    related = None
                    # A later writer may lose the causal speech act (e.g. a
                    # request containing an explanation style). Retain an
                    # already accepted two-sided mechanism when the canonical
                    # question independently selects that same explanation.
                    if abstained and str(accepted.get('everyday_operation','')).startswith('explain/'):
                        from .everyday_operations import _primary
                        matching = _primary(canonical_question(latest))
                        if (matching and matching.get('response') == accepted.get('response')
                                and not reply_completion.assess(request_reading.read(messages),accepted)):
                            related=accepted
                    if not related:
                        related=self._facts.knowledge.relational_lookup(parsed)
                    if related:
                        answer=confidence.attach(dict(related,completion=answer.get('completion',{})))
                    elif (len(present&asked)<=1 and not _RELATION.search(answer.get('response',''))
                          and len(answer.get('response','').split())>=12
                          and not deliverable.FAILED.search(answer.get('response',''))
                          and not re.search(r'(?i)\b(?:less|more|rather|than|so that)\b',answer.get('response',''))):
                        answer=confidence.attach(dict(route='chat/local-evidence-insufficient',
                            response="I couldn't find a local explanation that directly supports the cause you asked about.",
                            sources=[],completion=answer.get('completion',{})))
            # Post-selection writers also need a receipt for the visible answer.
            # Bind any accepted evidence to the actual transcript.
            completion=answer.get('completion')
            if isinstance(completion,dict) and completion and (completion.get('visible')!=answer.get('response') or completion.get('route')!=answer.get('route')):
                # A writer cannot replace a verified accepted calculation.
                # Ordinary prose has a weaker checker, so report its remaining
                # unmet requirements instead of certifying it.
                if (accepted.get('confidence_label')=='verified' and accepted.get('solver_result')
                        and accepted.get('solver_result',{}).get('kind')=='calculation'):
                    return accepted
                misses=reply_completion.assess(request_reading.read(messages),answer)
                completion=dict(completion)
                log=[dict(candidate,selected=False) if isinstance(candidate,dict)
                     else dict(previous_candidate=str(candidate),selected=False) for candidate in completion.get('candidates',[])]
                log.append(dict(route=answer['route'],response=answer['response'],eligible=not misses,selected=True,
                                reasons=misses or ['final response meets the available request checks']))
                completion.update(candidates=log,visible=answer['response'],route=answer['route'])
                answer=confidence.attach(dict(answer,completion=completion))
                result=accepted_results.capture(messages,answer)
                if result:
                    answer['answer_record']=result
                    transcript=[*messages,dict(role='assistant',content=answer['response'])]
                    key=next(reversed(list(accepted_results.transcript_keys(transcript))))
                    with self._lock:
                        self._accepted_results[key]=result
                        if len(self._accepted_results)>128:
                            del self._accepted_results[next(iter(self._accepted_results))]
                else:
                    answer.pop('answer_record',None)
                    answer.pop('solver_result',None)
        return answer

    def _read_unseen(self, messages, answer, n=2, seed=None, mode='auto', _improve=None):
        """General chat with a word the matchers don't know ("kayak", "peckish", "dogsitter", "Zorbly"): the message
        read again with the dictionary's reading of it, the reply that takes the message on kept, and the assumption
        said in one line (lexicon.py). Tasks (drafts, plans, explanations, choices) and safety replies are left alone."""
        from . import deliverable, general_answer, lexicon
        route = str(answer.get('route', ''))
        if re.search(r"urgent|crisis|safety|electrical|emergency|medical-urgent|chess|astro", route) or answer.get('hazards'):
            return answer
        composed = self._compose_unseen(messages, answer, route)
        if composed is not None:
            return composed
        if not (general_answer.FALLBACK_ROUTES.match(route) or general_answer.WEAK.match(route) or lexicon.WEAK_ROUTE.search(route)
                or re.match(r"chat/(?:tone-reaction|goal-\w+|structured-message-tasks|general-answer[\w-]*)$", route)):
            return answer                             # a task, a decision, a sum or a check: its own layer answered it
        try:
            if deliverable.goal_and_edits(messages):
                return answer
            from . import chat_record
            record = chat_record.build(messages)
            if len(record.options) >= 2 or record.deliverables:
                return answer                         # options on record: a decision, answered by its own layer
        except Exception:
            return answer
        last = messages[-1].get('content', '') if messages and messages[-1].get('role') == 'user' else ''
        if not last:
            return answer
        read, used = lexicon.read_messages(messages)
        alt = None
        if read is not None:
            alt = self._respond_outer(read, n=n, seed=seed, mode=mode, _agents=True, _improve=_improve)
            read_last = read[-1]['content']
            if not isinstance(alt, dict) or lexicon.weak_for(alt, read_last) or not str(alt.get('response', '')).strip() \
                    or lexicon.content_overlap(str(alt.get('response', '')), read_last) < 2:
                alt = None                            # one shared word ("pan") is not a reply that took the message on
            elif not lexicon.weak_for(answer, last) and lexicon.content_overlap(str(alt.get('response', '')), read_last) <= \
                    lexicon.content_overlap(str(answer.get('response', '')), last):
                return answer                         # the reading took up no more of the message than the first reply
        if alt is None and lexicon.weak_for(answer, last):
            alt = self._card_fallback(read or messages, last)
            if alt is None:
                # a name: ask what it is, once, or say what it was taken to be and ask the one thing that matters
                found = lexicon.names(last)
                if found:
                    name, role = found[0]
                    text = lexicon.name_reply(name, role, last)
                    trace = dict(answer.get('completion') or {})
                    trace.update(visible=text, candidates=list(trace.get('candidates') or []) + [text], reread=True)
                    return dict(route='chat/unseen-name', response=text, sources=[], replaced_route=route, completion=trace)
        if alt is None:
            return answer
        text = lexicon.restore(str(alt['response']), used)
        said = lexicon.note_for(used)
        if said:
            text = text.rstrip() + '\n\n(' + said + ')'
        trace = dict(answer.get('completion') or {})
        trace.update(visible=text, candidates=list(trace.get('candidates') or []) + [text], reread=True)
        return dict(alt, response=text, replaced_route=route, unseen=[list(u) for u in used], completion=trace)

    @staticmethod
    def _compose_unseen(messages, answer, route):
        """An everyday message read from its shape, the class of the thing it is about and the problem said of it
        (unseen_compose.py), when the first reply did not take the message on: a fallback or generic line, or a reply
        that shares fewer of the message's words than the composed one. Tasks, decisions and sums keep their own
        layer's answer."""
        from . import chat_record, deliverable, lexicon, unseen_compose
        if os.environ.get('CAEL_COMPOSE', '1') == '0':
            return None
        last = messages[-1].get('content', '') if messages and messages[-1].get('role') == 'user' else ''
        if not last:
            return None
        reply = str(answer.get('response', ''))
        weak = lexicon.weak_for(answer, last) or bool(re.match(r"(?i)i can'?t access live", reply))
        task_route = bool(re.search(r"draft|plan|choice|decid|record|math|sum|calc|arith|unit|convert|code|define|dictionar|"
                                    r"spell|translat|time|date|weather|chess|astro|structured-message|deliverable|follow-up|"
                                    r"name$|memory|recall|profile", route))
        try:
            if deliverable.goal_and_edits(messages) or deliverable.kind_of(last):
                return None
            record = chat_record.build(messages)
            if len(record.options) >= 2:
                return None
            got = unseen_compose.compose(last)
        except Exception:                             # a reading must never break the chat
            return None
        if not got:
            return None
        if task_route and not weak and not (got['kind'].endswith(':bring') and re.search(r"plan", route)):
            return None                               # a packing list is not an itinerary; other tasks keep their layer
        named = unseen_compose.things(last)
        thing = named[0][0].lower() if named and ':' in got['kind'] and got['kind'].split(':')[0] == named[0][1] else ''
        # the composed reply was chosen for the class of that thing; a first reply that never names it is about something else
        misses_thing = bool(thing) and len(thing) >= 4 and not re.search(rf"(?i)\b{re.escape(thing[:max(4, len(thing) - 2)])}", reply)
        if not weak and not misses_thing and lexicon.content_overlap(reply, last) >= max(3, lexicon.content_overlap(got['response'], last)):
            return None                               # the first reply took the message on as fully
        # (a reply about something else the message only touches, "towels and washing" for a musty wardrobe, does not)
        problem = got['kind'].split(':')[-1]
        said_it = dict(unseen_compose.PROBLEMS).get(problem)
        if not weak and not misses_thing and said_it is not None and said_it.search(reply) and lexicon.content_overlap(reply, last) >= 2:
            return None                               # the first reply already answers the problem the message names
        trace = dict(answer.get('completion') or {})
        trace.update(visible=got['response'], candidates=list(trace.get('candidates') or []) + [got['response']], composed=got['kind'])
        return dict(route='chat/unseen-compose', response=got['response'], sources=[], replaced_route=route,
                    details=got['kind'], completion=trace)

    @staticmethod
    def _card_fallback(messages, last):
        """A reply that took nothing of the message on, for a message an offline card fits: good news gets a plain
        congratulation; a problem or a question gets the card's first points (lexicon.kind, cards.find)."""
        from . import cards, deliverable, lexicon, understand
        turns = [m.get('content', '') for m in messages if m.get('role') == 'user' and m.get('content')]
        said = turns[-1] if turns else last
        if any(deliverable.kind_of(t) for t in turns):
            return None                               # a request to make something: its task layer answers, not a card
        # news is a statement of what happened, not a request: clauses asking for something ("need to email ...",
        # "ask them to ...", "can you ...") don't count towards it
        told = ' '.join(c for c in re.split(r"(?<=[.!?])\s+|\s+[-–—]\s+|,\s+", said)
                        if not re.match(r"(?i)\s*(?:(?:i|we)\s+)?(?:need|want|have)\s+to\b|\s*(?:can|could|would|will)\s+you\b|\s*(?:please|ask|tell|send|help)\b", c))
        from . import unseen_compose
        if told and lexicon.kind(told) == 'good' and not said.rstrip().endswith('?') \
                and re.search(r"(?i)\b(?:i|we|i've|we've|i'm|we're|my|our)\b", told) \
                and (unseen_compose.achieved(told) or {'happy', 'surprise'} & {f for _, f in unseen_compose.feelings_of(told)}):
            # good news is something that happened ("passed", "got the job") or is said with joy, not one good
            # word in passing ("about my teeth when I smile")
            return dict(route='chat/unseen-good-news', response=unseen_compose.good_news_reply(told, unseen_compose.achieved(told) or unseen_compose.whose_news(told)),
                        sources=[])
        try:
            card = cards.find(turns[-2:] if len(turns) > 1 else turns)
        except Exception:
            card = None
        if card is None or card.urgent or getattr(card, 'generic', False) or getattr(card, 'fallback', False) or len(card.points) < 2:
            return None
        # two independent words of the message must agree with what the card is for; one shared word ("bleeding" in
        # "my knuckle keeps bleeding" against bleeding gums) is a coincidence, not a match
        asked_q = '?' in said
        if not asked_q and not lexicon.troubled(said):
            return None                               # a card answers a problem or a question, not news or a remark
        needs = list(getattr(card, 'raw_needs', []) or [])
        # a long list of fillers inside a need ("lost my (mum|dad|teacher|...)") is a slot, not evidence for the card
        fillers = {w for group in re.findall(r"\(\?:([^()]*)\)", ' '.join(needs)) if group.count("|") >= 11
                   for w in re.findall(r"[a-z]{3,}", group.casefold())}
        own = ' '.join(needs + [str(card.id).replace('.', ' ').replace('-', ' ').replace('_', ' ')])
        card_words = {w for w in re.findall(r"[a-z]{3,}", own.casefold()) if w not in fillers}
        asked = {understand.stem(w) for w in lexicon._content(' '.join(turns[-2:]))}
        agree = {w for w in asked if any(c == w or c.startswith(w) or (len(w) >= 4 and w in c) for c in card_words)}
        if len(agree) < 2:
            return None
        lead = ("Here's what usually helps:" if asked_q else
                "That sounds hard. Here's what usually helps:" if lexicon.kind(said) == 'trouble' else "Here's what usually helps:")
        points = '\n'.join('- ' + p for p in card.points[:4])
        return dict(route='chat/unseen-card', response=f"{lead}\n\n{points}", sources=[], details=f'card {card.id}')

    def _respond_outer(self, messages, n=2, seed=None, mode='auto', _agents=True, _improve=None):
        from . import accepted_results, general_answer, reply_completion, request_reading, show_work, tone, confidence
        self._validate_request(messages, n, seed, mode)
        if reply_completion.proposals.get() is not None:
            # A speculative rewrite is only a proposal. Its caller checks it against the original turn.
            return self._draft(messages,n,seed,mode,_agents,_improve)
        request = request_reading.read(messages)
        from . import helper_chat
        own_expression = (helper_chat.independent_expression(messages[-1]['content'])
                          if len(messages)>1 and mode in ('auto','chat') else None)
        if own_expression:
            # An independently solvable turn has its own output contract.
            # Do not inherit a previous plan's duration or draft constraints.
            isolated = [message for message in messages if message['role']=='system']
            request = request_reading.read([*isolated, messages[-1]])
        pool = []
        token = reply_completion.proposals.set(pool)
        bound = request_reading.turn_reading.set((request_reading.reading_key(messages), request))
        try:
            urgent = general_answer.urgent_check(messages, dict(route='chat/pending',response=''))
            previous = None
            last = messages[-1]['content']
            if not urgent and mode in ('auto','chat'):
                from . import local_contract
                request.local_contract = local_contract.read(messages, request)
            mode_route = route_request(last, mode) if not urgent else 'chat'
            direct = None
            if mode_route != 'chat':
                request.action = 'draft'
                request.object = last
                request.deliverable = {'image':'image files','emoji':'emoji files','prompt':'prompt text','story':'story text'}[mode_route]
            elif not urgent:
                from . import chat_tasks, compound_tasks, emotional_chat, helper_chat, message_tasks, stated_limits
                math = helper_chat.complete_followup(last)
                if not math:
                    math = own_expression
                edit = chat_tasks.shortening_reply(last, messages)
                explicit_listening = message_tasks.LISTEN.search(last) or stated_limits.LISTEN_LEAD.match(last)
                carry_listening = (len(request.tasks) == 1 and request.act == 'share' and not math and not edit and
                                   emotional_chat.preferences(messages)[0] and not calculate(last))
                listening = explicit_listening or carry_listening
                pending = None
                if len(messages) >= 3 and messages[-2]['role'] == 'assistant' and not explicit_listening:
                    key = next(reversed(list(accepted_results.transcript_keys(messages[:-1]))))
                    with self._lock:
                        record = self._accepted_results.get(key)
                    pending = compound_tasks.resume(messages, record, not request.hard_constraints.get('no_questions'))
                    if pending:
                        pending['supersedes_result'] = record['id']
                    else:
                        # A named step edit can return to a settled plan after
                        # an unrelated turn. Only resume a unique unsuperseded
                        # record that owns that step.
                        from . import plan_tasks
                        plan_edit = plan_tasks._STEP_EDIT.fullmatch(last.strip())
                        from .price_relation import expense_reference
                        expense_edit = expense_reference(last.strip())
                        if plan_edit or expense_edit:
                            with self._lock:
                                saved = self._accepted_results.copy()
                            records, _ = accepted_results.history(messages, saved)
                            superseded = {item.get('supersedes') for item in records}
                            matches = []
                            for item in records:
                                kind = item.get('compound_state',{}).get('kind')
                                if item['id'] in superseded or not ((plan_edit and kind=='plan') or (expense_edit and kind=='expense')):
                                    continue
                                resumed = compound_tasks.resume(messages, item, not request.hard_constraints.get('no_questions'), adjacent=False)
                                if resumed:
                                    matches.append((item, resumed))
                            if len(matches) == 1:
                                item, pending = matches[0]
                                pending['supersedes_result'] = item['id']
                            elif expense_edit and len(matches)>1:
                                pending = dict(route='chat/compound-continuation',response='Which bill should I update?',
                                               completed_tasks={'calculate':'Which bill should I update?'},sources=[])
                if pending:
                    listening = False
                local = local_contract.checked(request.local_contract) if request.local_contract else None
                if listening and not emotional_chat.wants_advice(last):
                    request.action, request.deliverable = 'listen', 'listening response'
                    direct = dict(route='chat/listening-held', response=stated_limits.listening(messages), sources=[])
                elif pending:
                    request.action = 'calculate' if pending.get('compound_state',{}).get('kind')=='expense' else 'draft'
                    request.deliverable = 'continued deliverables'
                    direct = pending
                elif local:
                    contract = request.local_contract
                    direct = local
                    request.action, request.deliverable = contract.action, contract.deliverable
                    options = contract.frame.options if contract.frame else contract.offers
                    request.options = [o.name for o in options if o.name]
                    if contract.decision:
                        request.decision = contract.decision
                elif math:
                    request.action, request.object, request.deliverable = 'calculate', math, 'numeric result'
                    if own_expression:
                        from . import output_contract
                        form = output_contract.read(math)
                        body = helper_chat.clean_request(form['body'] if form else math)
                        direct = helper_chat.result(body)
                        expression, value = direct['response'].rsplit(' = ', 1)
                        direct['compound_calculation'] = dict(expression=expression,value=value,working=direct['response'])
                        direct['response'] = value
                        if form:
                            direct = output_contract.apply(direct, form)
                        direct['independent_checked'] = True
                    else:
                        independent = [message for message in messages if message['role'] == 'system']
                        direct = self._draft([*independent, dict(role='user', content=math)], n, seed, mode, _agents, _improve)
                else:
                    direct = edit
                    if direct:
                        request.action, request.deliverable = 'edit', 'edited message'
                    elif os.environ.get('CAEL_EXACT_SKILLS', '1') != '0' and not request.hard_constraints.get('choice'):
                        from . import astro_skill, chess_skill
                        direct = chess_skill.reply(last, messages)
                        if direct:
                            request.action, request.deliverable = 'play', 'chess result'
                        elif (os.environ.get('CAEL_ASTRO_SKILL', '1') != '0' and
                              ('obsTime|' in last or '\n' in last) and len(last) <= 20000):
                            direct = astro_skill.orbit_reply(last)
                            if direct:
                                request.action, request.deliverable = 'calculate', 'orbit fit'
                if not direct and not listening and len(request.tasks)==1 and request.tasks[0].action=='draft':
                    message = request.draft_record
                    if message and message.recipient and message.body and (
                            message.turn == len(messages)-1 or message.blocker or
                            message.updated_turn == len(messages)-1 or
                            any(f.turn == len(messages)-1 for f in message.schedule)):
                        proposed = message_tasks.build(request, messages, message)
                        if proposed and not message_tasks.verify(request, messages, proposed, message):
                            request.action, request.deliverable = 'draft', 'sendable text'
                            direct = proposed
                if not direct and not listening and (len({task.action for task in request.tasks}) <= 1 or
                                                     {task.action for task in request.tasks} <= {'decide', 'draft'}) \
                        and not any(task.plan for task in request.tasks) \
                        and request.hard_constraints.get('format') != 'letter' \
                        and os.environ.get('CAEL_CHAT_RECORD', '1') != '0':
                    # One shared record of options, constraints and changed facts answers decisions and corrected drafts.
                    from . import chat_record, choice_features
                    direct = choice_features.reply(messages) or chat_record.reply(messages, request.decision)
                    if direct:
                        request.action = 'decide' if direct['route'] == 'chat/record-decision' else 'draft'
                        request.deliverable = 'decision' if request.action == 'decide' else 'corrected message'
                if not direct and not listening and _agents:
                    from . import web_evidence
                    direct = web_evidence.explicit_lookup(last)
                    if direct:
                        request.action, request.deliverable = 'explain', 'sourced answer'
                if direct:
                    request.tasks = (message_tasks.Task(request.action, request.object, (request.deliverable,)),)
            explanation = None
            wants_evidence = not urgent and mode_route == 'chat' and accepted_results.requests_record(last)
            if direct and direct.get('contract_checked') and request.local_contract and request.local_contract.view == 'reason':
                wants_evidence = False
            if not urgent and (not direct or wants_evidence) and len(messages)>1 and (wants_evidence or
                    accepted_results.followups.WORKING_Q.fullmatch(last.strip()) or request.action=='explain' or
                    any(t.action == 'draft' for t in request.tasks) or
                    any(f['correction'] for f in request.sourced_facts if f['turn']==len(messages)-1)):
                with self._lock:
                    saved = self._accepted_results.copy()
                records, previous = accepted_results.history(messages, saved)
                if not wants_evidence:
                    explanation = accepted_results.explain(messages, records, previous)
            if wants_evidence and not accepted_results.PROVENANCE.fullmatch(last):
                wants_evidence = accepted_results.matches_record(last, previous)
            if wants_evidence:
                request.action, request.deliverable = 'explain', 'answer evidence'
                request.tasks = (message_tasks.Task('explain', 'current answer', ('answer evidence',)),)
                direct = accepted_results.provenance(messages, previous)
            structured_choice = (request.tasks and request.tasks[0].action == 'decide'
                                 and (request.hard_constraints.get('choice') or
                                      (request.decision and (request.decision.limits or request.decision.preference or request.decision_facts)))
                                 and request.hard_constraints.get('format') != 'letter')
            candidate = urgent or direct or explanation
            if candidate is None and not structured_choice and len(request.tasks) < 2:
                candidate = self._draft(messages,n,seed,mode,_agents,_improve)
            options = [candidate] if direct else ([candidate] if candidate else []) + list(reversed(pool))
            if request.action == 'recall':
                from . import memory, personal_facts
                missing = personal_facts.abstain(re.sub(r'(?i)^\s*(?:in|at|from) (?=what|which)', '', last))
                if missing:
                    def is_recall(answer):
                        return answer.get('route', '').startswith(('chat/context-memory', 'chat/personal-', 'chat/recall',
                                                                  'chat/memory-recall-', 'chat/profile-'))
                    recalled = memory.recall(messages)
                    options = [answer for answer in options if is_recall(answer)]
                    options.extend([recalled, missing] if recalled else [missing])
            if urgent:
                options = [urgent] if urgent.get('electrical_status') else [
                    dict(urgent, hazards=urgent.get('hazards') or ['urgent card'])]
            selected, log = reply_completion.choose(request,messages,options)
            if selected.get('route') not in ('chat/completion-unavailable', 'chat/listening-held') and not selected.get('hazards') and request.action=='listen':
                toned = tone.check(messages,selected)
                if toned and toned.get('response')!=selected.get('response'):
                    misses = reply_completion.assess(request,toned)
                    log.append(dict(route=toned['route'],response=toned['response'],eligible=not misses,reasons=misses))
                    if not misses:
                        selected = toned
            selected = confidence.attach(selected)
            result = selected.get('answer_record') or accepted_results.capture(messages, selected, previous)
            if result:
                selected = dict(selected, answer_record=result)
                if result['kind'] == 'calculation':
                    selected['solver_result'] = result
            if (mode_route == 'chat' and not selected.get('contract_checked') and request.deliverable != 'listening response' and show_work.state(messages) and not selected.get('hazards') and not explanation and not wants_evidence
                    and not selected.get('route','').startswith('chat/show-work-') and not request.hard_constraints.get('format')):
                presented = show_work.attach(selected)
                if presented != selected:
                    misses = reply_completion.assess(request,presented)
                    log.append(dict(route=presented['route'],response=presented['response'],
                                    eligible=not misses,reasons=misses or ['requested working shown']))
                    if not misses:
                        selected = presented
            if result:
                import copy
                transcript = [*messages, {'role':'assistant','content':selected['response']}]
                key = next(reversed(list(accepted_results.transcript_keys(transcript))))
                with self._lock:
                    self._accepted_results[key] = copy.deepcopy(result)
                    if len(self._accepted_results) > 128:
                        del self._accepted_results[next(iter(self._accepted_results))]
            for row in log:
                row['selected'] = row['route'] == selected['route'] and row['response'] == selected['response']
            if not any(row['selected'] for row in log):
                log.append(dict(route=selected['route'], response=selected['response'], selected=True,
                                eligible=True, reasons=['accepted reply with requested presentation']))
            return dict(selected, completion=dict(request=reply_completion.describe(request), candidates=log,
                                                  route=selected.get('route'), visible=selected['response']))
        finally:
            request_reading.turn_reading.reset(bound)
            reply_completion.proposals.reset(token)

    def _draft(self, messages, n=2, seed=None, mode='auto', _agents=True, _improve=None):
        """The reply dict, with a confidence label saying how it was reached (confidence.py, 0.4.6). With "show your
        work" on (show_work.py), the steps that produced the answer follow it."""
        from . import confidence, show_work, reply_completion
        on = False
        if (isinstance(messages, list) and messages and isinstance(messages[-1], dict) and messages[-1].get('role') == 'user'
                and isinstance(messages[-1].get('content'), str)):
            last = messages[-1]['content']
            ack = show_work.reply(last)
            answered = any(isinstance(m, dict) and m.get('role') == 'assistant' for m in messages[:-1])
            if ack is not None and not (answered and ack['route'] == 'chat/show-work-on'):
                return confidence.attach(ack)   # after an answer, "show me the steps" explains that answer as before
            on = show_work.state([m for m in messages if isinstance(m, dict)])
            if show_work.ON.search(last) or show_work.OFF.search(last):
                messages = messages[:-1] + [dict(messages[-1], content=show_work.strip(last))]
            asked = strip_opener(messages[-1]['content'])
            if asked != messages[-1]['content']:
                # "Please help: capital of Germany?", "Sorry to bother you, divide 245 by 5": the opener is courtesy,
                # the request is the rest; reading the opener as the request sent these to memory, feelings or nothing
                messages = messages[:-1] + [dict(messages[-1], content=asked)]
        answer = None
        anchored_answer = None
        if mode in ('auto', 'chat') and os.environ.get('CAEL_READER', '1') != '0':
            # "And pork?" / "What about soft boiled?" after a question: ask the earlier question again with the new thing
            # in it, and keep the first rewrite that is really answered (chat_everyday.py, dev loop 5)
            from . import chat_everyday
            valid = (isinstance(messages, list) and messages and all(isinstance(m, dict) and isinstance(m.get('content'), str) for m in messages))
            if (valid and messages[-1].get('role') == 'user'
                    and all(m.get('role') in ('user', 'assistant', 'system') for m in messages)
                    and len(messages) <= MAX_MESSAGES
                    and sum(len(m['content']) for m in messages) <= MAX_CHARACTERS):
                from .conversation_cards import active_view
                messages = active_view(messages)
                if _agents and os.environ.get('CAEL_DIALOGUE_PLANNER', '1') == '1':
                    from . import dialogue_planner
                    anchored_answer = dialogue_planner.reply(messages)
                if (_agents and os.environ.get('CAEL_EVERYDAY_OPERATIONS', '1') == '1'
                        and (anchored_answer is None or anchored_answer.get('route') == 'chat/dialogue-plan-clarify')):
                    from . import everyday_operations
                    operation = everyday_operations.reply(messages)
                    if operation and (anchored_answer is None or operation.get('revises_visible_reply')):
                        anchored_answer = operation
                if (anchored_answer is None and _agents and os.environ.get('CAEL_CHAT_EVIDENCE', '1') == '1'
                        and os.environ.get('CAEL_TOPIC_CARDS', '1') != '0'):
                    from . import observation_chat
                    anchored_answer = observation_chat.reply(messages)
            cands = chat_everyday.rewrites(messages) if valid and anchored_answer is None else []
            if cands:
                x = chat_everyday.ELLIPSIS.match(messages[-1]['content'])['x']
                prev = next((m.get('content', '') for m in reversed(messages[:-1]) if m.get('role') == 'assistant'), '')
                same = False
                for q in cands:
                    got = chat_everyday.direct(q) or self._respond_any([dict(role='user', content=q)], n=n, seed=seed, mode=mode, _agents=_agents, _improve=_improve)
                    if isinstance(got, dict) and chat_everyday.rewrite_ok(got, x, prev):
                        answer = dict(got, asked_as=q, details=f"{got.get('details', '')} | follow-up read as: {q}".strip(' |'))
                        break
                    same = same or (isinstance(got, dict) and prev and str(got.get('response', ''))[:80] == prev[:80])
                if answer is None and same:
                    # the rewrite gives the earlier answer again: point to the part of it that covers the new thing
                    ptr = chat_everyday.pointer(x, prev)
                    if ptr:
                        answer = dict(response=ptr, route='chat/everyday-pointer', details='the follow-up is covered by the previous answer')
        if anchored_answer is not None:
            answer = self._respond_any(messages, n=n, seed=seed, mode=mode, _agents=_agents,
                                       _improve=_improve, _anchored_answer=anchored_answer)
            if _agents and mode in ('auto', 'chat') and isinstance(answer, dict):
                answer = self._finish(messages, reply_completion.offer(answer), n=n, seed=seed, mode=mode)
                answer = self._final_checks(messages, answer)
            return confidence.attach(answer)
        if answer is None:
            answer = self._respond_any(messages, n=n, seed=seed, mode=mode, _agents=_agents, _improve=_improve)
        if (mode in ('auto', 'chat') and isinstance(answer, dict)
                and not str(answer.get('route', '')).startswith(('chat/compose-', 'chat/social-', 'chat/request-', 'chat/observation-intent'))
                and os.environ.get('CAEL_READER', '1') != '0'):
            drafts = [answer]
            # A weak or generic reply to personal talk ("Got it: ...", "I can't do this one reliably") is replaced by the
            # general statement reader: event + object + tone, details and vague follow-ups (chat_reader.py, round 7).
            from . import chat_reader
            better = chat_reader.reply(messages, str(answer.get('route', '')))
            if better is not None:
                answer = better
                drafts.append(answer)
            # everyday situations and short questions about them ("Should I reach out?"), round 8
            from . import chat_situation
            better = chat_situation.reply(messages, str(answer.get('route', '')))
            if better is not None:
                answer = better
                drafts.append(answer)
            # everyday practical problems: health niggles, car trouble, baking, starting exercise (dev loop 1)
            from . import chat_problems
            better = chat_problems.reply(messages, str(answer.get('route', '')))
            if better is not None:
                answer = better
                drafts.append(answer)
            # everyday questions: gifts, cups to grams, what to cook, which language, "Why?" after an opinion (dev loop 5)
            from . import chat_everyday
            better = chat_everyday.reply(messages, str(answer.get('route', '')))
            if better is not None:
                answer = better
                drafts.append(answer)
            # last: a general answer by domain and question type for situations no class covers (dev loop 9)
            from . import chat_general
            better = chat_general.reply(messages, str(answer.get('route', '')))
            if better is not None:
                answer = better
                drafts.append(answer)
            # one general method for everyday questions no class covers: topic from all turns, related local
            # discussions, extracted advice, a frame by question type (general_answer.py, dev loop 31)
            from . import general_answer
            better = general_answer.reply(messages, str(answer.get('route', '')), str(answer.get('response', '')))
            if better is not None:
                answer = better
                drafts.append(answer)
            from . import topic_pack
            sourced = topic_pack.reply(messages[-1]['content'], answer)
            if sourced is not None:
                answer = sourced
                drafts.append(answer)
            from . import conversation_cards, discussion
            continued = conversation_cards.reply(messages, answer)
            if continued is not None:
                answer = continued
                drafts.append(answer)
            reasoned = discussion.reply(messages, answer)
            if reasoned is not None:
                answer = reasoned
                drafts.append(answer)
            if os.environ.get('CAEL_TOPIC_CARDS', '1') != '0':
                from . import card_examples
                example = card_examples.reply(messages)
                generic = answer.get('route') in ('chat/fun-fact', 'chat/talk-fact', 'chat/talk-learning')
                supported = example and example['route'] != 'chat/card-example-unsure'
                if example and (generic or (supported and not answer.get('sources') and not answer.get('verification'))):
                    answer = example
                    drafts.append(answer)
            from . import decision_method
            observed = decision_method.observation_repair(messages[-1]['content'], answer)
            if observed:
                answer = observed
                drafts.append(answer)
            from . import causal_cards
            explanation = causal_cards.reply(messages[-1]['content'], answer)
            if explanation:
                answer = explanation
                drafts.append(answer)
            from . import scenario_reasoning
            mismatch = scenario_reasoning.keep_on_task(messages[-1]['content'], answer)
            if mismatch:
                answer = mismatch
                drafts.append(answer)
            from . import shared_fallback
            for candidate in drafts:
                reply_completion.offer(candidate)
            selected = shared_fallback.select(messages, drafts)
            if selected is not None:
                answer = reply_completion.offer(selected)
            if os.environ.get('CAEL_CHAT_COMPOSE', '1') == '1':
                from . import chat_compose
                focused = chat_compose.clarify(messages, answer)
                if focused:
                    answer = reply_completion.offer(focused)
        # Internal team calls may contain a legacy rewrite. Compose against the actual chat turn.
        if (_agents and mode in ('auto', 'chat') and isinstance(answer, dict)
                and os.environ.get('CAEL_READER', '1') != '0' and os.environ.get('CAEL_OPEN_REASONING', '1') == '1'):
            from . import open_reasoning
            composed = open_reasoning.reply(messages, answer)
            if composed is not None:
                answer = reply_completion.offer(composed)
        if (_agents and mode in ('auto', 'chat') and isinstance(answer, dict)
                and os.environ.get('CAEL_READER', '1') != '0' and os.environ.get('CAEL_GENERAL_CHAT_FRAMES', '1') == '1'):
            from . import general_chat_frames
            composed = general_chat_frames.reply(messages, answer)
            if composed is not None:
                answer = reply_completion.offer(composed)
        if (_agents and mode in ('auto', 'chat') and isinstance(answer, dict)
                and os.environ.get('CAEL_READER', '1') != '0' and os.environ.get('CAEL_TOPIC_CARDS', '1') != '0'
                and os.environ.get('CAEL_CHAT_EVIDENCE', '1') == '1'):
            from . import chat_evidence
            grounded = chat_evidence.reply(messages, answer)
            if grounded is not None:
                answer = reply_completion.offer(grounded)
        if (_agents and mode in ('auto', 'chat') and isinstance(answer, dict)
                and os.environ.get('CAEL_READER', '1') != '0' and os.environ.get('CAEL_OPEN_ENDED_CHAT', '1') == '1'):
            from . import open_ended_chat
            conversational = open_ended_chat.reply(messages, answer)
            if conversational is not None:
                answer = reply_completion.offer(conversational)
        if (_agents and mode in ('auto', 'chat') and isinstance(answer, dict)
                and os.environ.get('CAEL_READER', '1') != '0' and os.environ.get('CAEL_EVERYDAY_COMPOSE', '1') == '1'):
            from . import everyday_chat
            everyday = everyday_chat.reply(messages, answer)
            if everyday is not None:
                answer = reply_completion.offer(everyday)
        if (_agents and mode in ('auto', 'chat') and isinstance(answer, dict)
                and os.environ.get('CAEL_READER', '1') != '0'
                and os.environ.get('CAEL_CONVERSATION_GROUNDING', '1') == '1'):
            from . import conversation_grounding
            conversational = conversation_grounding.reply(messages, answer)
            if conversational is not None:
                answer = reply_completion.offer(conversational)
        if (mode in ('auto', 'chat') and isinstance(answer, dict)
                and os.environ.get('CAEL_READER', '1') != '0' and os.environ.get('CAEL_REQUEST_CHECKS', '1') == '1'):
            from . import request_checks
            answer = request_checks.enforce(messages, answer)
        if _agents and mode in ('auto', 'chat') and isinstance(answer, dict):
            answer = self._finish(messages, reply_completion.offer(answer), n=n, seed=seed, mode=mode)
            answer = self._final_checks(messages, answer)
        answer = confidence.attach(answer)
        return answer

    @staticmethod
    def _final_checks(messages, answer):
        """Checks on the finished reply that hold whichever layer wrote it (VM test, 8 December 2026)."""
        from . import general_answer, goal_frame, possession, stated_limits, still_true
        try:
            # "Got it: <their words>" only for things worth keeping; problems and remarks get a real reply
            answer = goal_frame.noted_reply(messages, answer) or answer
            # Tone is applied after the shared deliverable check.
            # "What should I do?" after the only problem was fixed: say so, not fixes for it (still_true.py)
            answer = still_true.reply(messages, answer) or answer
            # "Which scarf do I have now?" after things were borrowed and given back over several turns (possession.py)
            answer = possession.reply(messages) or answer
            # "just listen", "no advice", "no questions" hold for the finished reply
            answer = stated_limits.apply(messages, answer)
            # a safety situation (smoke or gas alarm) gets its act-now steps; last, so a listening request never hides them
            answer = general_answer.urgent_check(messages, answer) or answer
        except Exception:                              # a check must never break the chat
            pass
        return answer

    @staticmethod
    def _validate_request(messages,n,seed,mode):
        # Validate before any fast path reads a message or loads an engine.
        if (not isinstance(messages, list) or not messages or
                not all(isinstance(m, dict) and m.get('role') in ('user', 'assistant', 'system')
                        and isinstance(m.get('content'), str) for m in messages)):
            raise ValueError('Invalid message format')
        if messages[-1]['role'] != 'user':
            raise ValueError('Messages must end with a user request')
        if len(messages) > MAX_MESSAGES or sum(len(m['content']) for m in messages) > MAX_CHARACTERS:
            raise ValueError('Conversation exceeds the local context limit')
        if type(n) is not int or not 1 <= n <= 8:
            raise ValueError('Choose between 1 and 8 outputs')
        if seed is not None and (type(seed) is not int or not 0 <= seed < 2 ** 31):
            raise ValueError('Seed must be between 0 and 2147483647')
        if not messages[-1]['content'].strip():
            raise ValueError('Request is empty')
        if mode not in ('auto', 'chat', 'emoji', 'image', 'prompt', 'story'):
            raise ValueError('Unknown assistant mode')
    def _respond_any(self, messages, n=2, seed=None, mode="auto", _agents=True, _improve=None, _anchored_answer=None):
        self._validate_request(messages,n,seed,mode)
        if _anchored_answer is not None:
            return _anchored_answer
        if mode in ('auto', 'chat') and os.environ.get('CAEL_READER', '1') != '0':
            from . import chat_memory, decision_method, option_reasoning
            remembered = chat_memory.requested_fact(messages)
            if remembered:
                return remembered
            comparison = option_reasoning.reply(messages)
            if comparison:
                return comparison
            decision = decision_method.reply(messages)
            if decision:
                return decision
            if os.environ.get('CAEL_FACT_COMPOSER', '0') == '1':
                from . import fact_composer
                composed = fact_composer.reply(messages)
                if composed is not None:
                    return composed
            from . import scenario_reasoning, topic_pack
            scenario = scenario_reasoning.reply(messages[-1]['content'])
            if scenario:
                return scenario
            sourced = topic_pack.early_reply(messages[-1]['content'])
            if sourced is not None:
                return sourced
            if os.environ.get('CAEL_REQUEST_CHECKS', '1') == '1':
                from . import request_checks
                checked = request_checks.reply(messages)
                if checked is not None:
                    return checked
            if os.environ.get('CAEL_CHAT_SOCIAL', '1') == '1':
                from . import chat_social
                social = chat_social.reply(messages[-1]['content'], messages)
                if social is not None:
                    return social
        if mode in ('auto', 'chat') and not messages[-1]['content'].lstrip().startswith('```') \
                and os.environ.get('CAEL_EXACT_SKILLS', '1') != '0':      # A/B switch for the exact skills below
            # Exact skills first; each stays silent unless it fully understood the request:
            # a short story with a question, read into a world state (world_model.py), chess (chess_skill.py), and
            # question-guided arithmetic for the word-problem shapes it measures reliable on (question_math.py), and
            # competition-style LaTeX math by exact symbolic computation (competition_math.py).
            # Astronomy (astro_skill.py): orbits from pasted MPC lines, known-object lookups, CAEL's own discoveries.
            from . import astro_skill, capability_engines, chat_046, chat_compose, chat_dialogue, chat_tasks, chat_tasks2, chat_tasks3, chess_skill, context_math, story_compose, competition_math, question_math, world_model
            readers = [chat_046, chat_dialogue.early, context_math, chat_tasks, chat_tasks2, chat_tasks3]
            if os.environ.get('CAEL_CHAT_COMPOSE', '1') == '1' and os.environ.get('CAEL_READER', '1') != '0':
                readers.append(chat_compose)
            readers.extend((chat_dialogue, story_compose, world_model, chess_skill, astro_skill, capability_engines,
                            question_math, competition_math))
            for skill in readers:
                answer = skill.reply(messages[-1]['content'], messages)
                if answer is not None and answer.get('route') != 'chat/compose-choice-clarify':
                    return answer
            # A vague follow-up ("What should I bring?") with personal statements before it: try it once rewritten with
            # those statements ("I am going camping this weekend. In the mountains. What should I bring?"), and keep that
            # reply only when it is a real answer (chat_dialogue.joined, 0.4.6 round 6).
            together = chat_dialogue.joined(messages) if not getattr(self, '_joining', False) else None
            if together:
                self._joining = True
                try:
                    alt = self._respond_any(messages[:-1] + [dict(role='user', content=together)], n=n, seed=seed, mode=mode,
                                            _agents=_agents, _improve=_improve)
                finally:
                    self._joining = False
                route = str(alt.get('route', ''))
                if not re.search(r'guard-unsure|last-resort|evidence-missing|web-|corpus|grammar|memory-|followup-noted|temporal|ledger|'
                                 r'core-casual|reflection|talk-noted|smalltalk|recall|core-open', route):
                    alt = dict(alt)
                    alt['details'] = (str(alt.get('details', '')) + ' | Read together with the earlier statements: ' + together).strip(' |')
                    return alt
        if os.environ.get('CAEL_CHAT_LAYERS') == '0':          # A/B switch: the routes alone, without memory/web layers
            return self._respond_main(messages, n=n, seed=seed, mode=mode)
        from . import meesix as _meesix
        emoji_ask = re.search(r"(?i)^\s*(?:please\s+|can you\s+|could you\s+)?(?:make|draw|create|generate|design|give me|show me)\b[^?]{0,60}\bemojis?\b",
                              messages[-1]['content'])
        if mode in ('auto', 'chat') and _agents and os.environ.get('CAEL_MEESIX', '1') != '0' and not getattr(_meesix.INSIDE, 'plain', False) \
                and not emoji_ask:      # "Make a pizza emoji" is for the emoji maker, not the chat team
            # The Mr. Meesix agents as a team: Planner, Solver, Generalist (this pipeline), Researchers, Critic,
            # Counsellor, Editor; one team per task in the message, at most six tasks at a time (team.py, meesix.py).
            from . import answer_guard, followups, team
            # the last check: a loose or misread reply to the user's own situation becomes an honest "can't work this out"
            pipeline = lambda msgs: answer_guard.check(msgs, team.run(msgs, self, n=n, seed=seed, mode=mode))
            # follow-ups (corrections, what-if, "how did you get that?", thanks, ...) are rewritten first (followups.py)
            # practical how-to: a category pattern replaces a refusal, a pasted forum story or an off-point template
            # (advice_patterns.py); good existing replies are kept
            from . import advice_patterns
            return advice_patterns.improve(messages, followups.handle(messages, pipeline))
        if mode in ('auto', 'chat'):
            # Recall ("what's my cat's name?") and CAEL's own preferences are answered from the conversation itself.
            from . import chat_memory, chat_plus
            # What-if follow-ups, shares, moved appointments, messages to write, hypotheticals put to CAEL (chat_plus.py).
            plus = chat_plus.before(messages, self)
            if plus is not None:
                return plus
            remembered = chat_memory.before(messages)
            if remembered is not None:
                return chat_plus.after(messages, remembered)
            # Exact skills over the conversation: word problems, clock times with delays, syllogisms, schedules,
            # changed values, short notes and their rewrites, feelings and plans (chat_skills.py).
            from . import chat_skills
            skilled = chat_skills.respond(messages)
            if skilled is not None:
                return skilled
        answer = self._respond_main(messages, n=n, seed=seed, mode=mode)
        if mode in ('auto', 'chat'):
            # When the reply amounts to "I don't know", or does not address an information question, search the web,
            # check the answer, then reply (web_check.py).
            from . import web_check
            route = str(answer.get('route', ''))
            checked = route.startswith(('helper/', 'chat/native-')) or answer.get('helper_reasoning') or answer.get('reasoning')
            if (not chat_memory.TRUSTED_MEMORY.search(route) and not checked) or chat_memory.REFUSAL.search(str(answer.get('response', ''))):
                skilled = chat_skills.respond(messages, late=True)
                if skilled is not None:
                    return dict(skilled, replaced_route=route)
            answer = chat_memory.from_conversation(messages, answer)
            if not str(answer.get('route', '')).startswith('chat/memory-'):
                answer = (_improve or web_check.improve)(messages, answer)
            # Something the user told CAEL gets a reply built from what they said, not a generic one (chat_memory.py).
            answer = chat_memory.after(messages, answer)
            if str(answer.get('route', '')) == 'chat/memory-talk-noted':
                answer = self._with_detail(messages, answer, n=n, seed=seed, mode=mode)
            # Last pass: recall as a full sentence, a real reply to what the user told CAEL (chat_plus.py).
            answer = chat_plus.after(messages, answer)
            if _agents and re.search(r'recall-unknown|fallback$', str(answer.get('route', ''))):
                # statements and the question about them in one message: answer the question with the statements as told
                from . import meesix
                told = meesix.unfold(messages)
                if told:
                    again = self.respond(told, n=n, seed=seed, mode=mode, _agents=False)
                    if not re.search(r'unknown|fallback|clarify|checked-none', str(again.get('route', ''))):
                        answer = dict(again, replaced_route=answer.get('route'))
        return answer

    def _with_detail(self, messages, noted, n=2, seed=None, mode='auto'):
        """A detail added after a question ("I work from home, so I'm at my desk most of the time." after "Any tricks to
        drink more water?"): answer the question again with the detail included, instead of only noting it."""
        try:
            from . import chat_memory, web_check
            users = [i for i, m in enumerate(messages) if m.get('role') == 'user']
            if len(users) < 2:
                return noted
            prev_q = messages[users[-2]]['content'].strip()
            detail = messages[users[-1]]['content'].strip()
            if not web_check.ASKS.search(prev_q) or web_check.NOT_WEB.search(prev_q):
                return noted
            asked = messages[:users[-1]] + [dict(role='user', content=f"{detail} {prev_q}")]
            again = self._respond_main(asked, n=n, seed=seed, mode=mode)
            again = web_check.improve(asked, again)
            said = str(again.get('response', '')).strip()
            before = next((m.get('content') or '' for m in reversed(messages[:users[-1]]) if m.get('role') == 'assistant'), '')
            sim = lambda a, b: len(set(a.lower().split()) & set(b.lower().split())) / max(1, len(set(a.lower().split()) | set(b.lower().split())))
            if (not said or web_check.DEAD_END.search(said) or chat_memory.GENERIC_REPLY.search(said) or sim(said, before) > 0.5
                    or str(again.get('route', '')).startswith(('chat/web-checked-none', 'chat/core-fallback', 'chat/memory-'))
                    or not web_check.addresses(asked, said)):
                # The same advice again: point to the part of it that the detail bears on ("I water them every day." ->
                # "The most common reason houseplants struggle is too much water ...").
                mine = {chat_memory.stem(w) for w in chat_memory.words(detail) if chat_memory.weight(w) > 3}
                parts = [s for s in re.split(r'(?<=[.!?])\s+', before.split('\n\nSource:')[0]) if s.strip()]
                hit = [i for i, s in enumerate(parts) if mine & {chat_memory.stem(w) for w in chat_memory.words(s)}]
                if not hit or not mine:
                    return noted
                i = hit[0]
                text = ' '.join(parts[i:i + 2]).strip()
                return dict(route='chat/detail-focus', sources=[], replaced_route=noted.get('route'),
                            response=f"That detail matters. {text}",
                            details='The part of the previous answer that the added detail bears on (assistant.py).')
            lead = chat_memory.turned(detail)
            return dict(again, response=f"Since {lead}, here's what fits better:\n\n{said}", route='chat/detail-' + str(again.get('route', '')),
                        replaced_route=noted.get('route'))
        except Exception:
            return noted

    def _respond_main(self, messages, n=2, seed=None, mode='auto'):
        from . import ltm
        with ltm.request_memory(getattr(self, '_learning_memory', None)):
            # Complete typed game observations can contain animation batches.
            # The native reader validates its own cells/memory budget; ordinary
            # chat and arbitrary repeated history keep their existing limit.
            if (mode in ('auto','chat') and isinstance(messages,list) and messages and len(messages)<=MAX_MESSAGES
                    and all(isinstance(m,dict) and m.get('role') in ('user','assistant','system') and isinstance(m.get('content'),str) for m in messages)
                    and messages[-1]['role']=='user' and sum(len(m['content']) for m in messages)<=2000000
                    and type(n) is int and 1<=n<=8 and (seed is None or type(seed) is int and 0<=seed<2**31)):
                # The checked quantity helper (with its replayable steps and "Add:" scenarios) answers first.
                if not choice_problem(messages[-1]['content']):
                    try:
                        from .helper_groups import prepared, reply as groups_reply
                        from .helper_chat import WHY, reply as helper_reply
                        from .helper_quantities import reply as inventory_reply
                        text, explained = prepared(messages[-1]['content'])
                        inventory = groups_reply(text, messages, explained)
                        if inventory is None and WHY.fullmatch(text):
                            inventory = helper_reply(messages[-1]['content'], messages)
                            if inventory is not None and not str(inventory.get('route', '')).startswith('helper/'):
                                inventory = None
                        if inventory is None:
                            inventory = inventory_reply(text, messages, explain=explained)
                    except Exception:
                        inventory = None
                    if inventory and (str(inventory.get('route', '')).startswith('helper/') and WHY.fullmatch(text)
                                      or (inventory.get('helper_reasoning') or {}).get('value') is not None):
                        return inventory
                # "I feel burned-out today. Can you give me some advice?": a message that opens by saying how the user
                # feels goes to the emotional reader first, so a word like "burn" is never read as a workout (0.4.6).
                from . import emotional_chat as _emo
                _t = _emo.normalize(messages[-1]['content'])
                if _emo.SELF_FRAME.match(_t) and _emo.emotions(_t) and not _emo.TECHNICAL.search(_t):
                    emo = _emo.reply(messages, seed)
                    if emo is not None and str(emo.get('route', '')).startswith('chat/emotional'):
                        return emo
                # "Help me plan moving house" / "break learning Spanish in 6 months into steps": goal decomposition
                # into dated phases (planner.py, 0.4.6), before retrieval can answer with an unrelated post.
                from . import planner as _planner
                planned = _planner.reply(messages)
                if planned is not None:
                    from .emotional_chat import enforce as enforce_preferences
                    return enforce_preferences(messages, planned)
                from .chat_core import reply as chat_core_reply
                core=chat_core_reply(messages)
                if core is not None:
                    from .emotional_chat import enforce as enforce_preferences
                    return enforce_preferences(messages,core)
                from .conversation_skills import reply as conversation_skill_reply
                skill=conversation_skill_reply(messages)
                if skill is not None:
                    from .emotional_chat import enforce as enforce_preferences
                    return enforce_preferences(messages,skill)
                from .interval_dialogue import reply as interval_reply
                interval=interval_reply(messages)
                if interval is not None:return interval
                from .temporal_reasoning import reply as temporal_reply
                temporal=temporal_reply(messages)
                if temporal is not None:return temporal
                from .conversation_ledger import reply as ledger_reply
                ledger=ledger_reply(messages)
                if ledger is not None:
                    from .emotional_chat import enforce as enforce_preferences
                    return enforce_preferences(messages,ledger)
                from .grounded_chat import reply as grounded_chat_reply
                grounded=grounded_chat_reply(messages)
                if grounded is not None:
                    from .emotional_chat import enforce as enforce_preferences
                    return enforce_preferences(messages,grounded)
                from .natural_tasks import reply as natural_task_reply
                natural=natural_task_reply(messages)
                if natural is not None:return natural
                from .problem_dialogue import reply as problem_reply
                problem=problem_reply(messages)
                if problem is not None:return problem
                from .structured_input import reply as typed_reply
                typed=typed_reply(messages)
                if typed is not None:return typed
            # Questions about CAEL itself ("What's is CAEL?", "who are you?") get CAEL's own description before any
            # spelling repair, fact route or web lookup can read "CAEL" as someone else (self_identity.py, 0.3.8 fix).
            from . import self_identity
            valid_request = (mode in ('auto', 'chat') and isinstance(messages, list)
                    and messages and len(messages) <= MAX_MESSAGES
                    and all(isinstance(m, dict) and m.get('role') in ('user', 'assistant', 'system')
                            and isinstance(m.get('content'), str) for m in messages)
                    and messages[-1]['role'] == 'user'
                    and sum(len(m['content']) for m in messages) <= MAX_CHARACTERS
                    and type(n) is int and 1 <= n <= 8
                    and (seed is None or type(seed) is int and 0 <= seed < 2**31))
            answer = self_identity.reply(messages) if valid_request else None
            # Keep the established checked quantity API and replayable sharing
            # replies before generic task/dialogue readers consume the turn.
            if answer is None and valid_request and not choice_problem(messages[-1]['content']):
                from .helper_groups import prepared, reply as groups_reply
                text, explained = prepared(messages[-1]['content'])
                answer = groups_reply(text, messages, explained)
                if answer is None:
                    from .helper_chat import WHY, reply as helper_reply
                    if WHY.fullmatch(text):
                        answer = helper_reply(messages[-1]['content'], messages)
                if answer is None:
                    from .helper_quantities import reply as inventory_reply
                    inventory = inventory_reply(text, messages, explain=explained)
                    if inventory and (inventory.get('helper_reasoning') or {}).get('value') is not None:
                        answer = inventory
            if answer is None and valid_request:
                from .self_features import task_request as feature_task
                feature_request=feature_task(messages)
                if feature_request is not None:
                    expanded=messages[:-1]+[dict(messages[-1],content=feature_request['text'])]
                    answer=self._respond_request(expanded,n=n,seed=seed,mode='prompt')
                    answer=dict(answer,understood_as=feature_request['text'],
                        capability_context=dict(feature='prompt',brief=feature_request['brief'],
                                                example=feature_request['example'],actual_generator_called=True))
                # A complete social act is not an editing request, public news
                # search or a merely similar corpus question.
                from .social_chat import opening as social_opening
                if answer is None:
                    answer = social_opening(messages, seed)
                if answer is None:
                    from .structured_input import reply as structured_reply
                    answer = structured_reply(messages)
                if answer is None:
                    from .reasoning_chat import quantity_explanation
                    answer = quantity_explanation(messages)
            if (answer is None and mode in ('auto', 'chat') and isinstance(messages, list)
                    and messages and len(messages)<=MAX_MESSAGES
                    and all(isinstance(m,dict) and m.get('role') in ('user','assistant','system')
                            and isinstance(m.get('content'),str) for m in messages)
                    and sum(len(m['content']) for m in messages)<=MAX_CHARACTERS
                    and messages[-1].get('role') == 'user' and type(n) is int and 1<=n<=8
                    and (seed is None or type(seed) is int and 0<=seed<2**31)):
                from .local_automata import reply as automaton_reply
                answer = automaton_reply(messages[-1].get('content'))
            # A complete, single-request symbolic document owns its literal
            # symbols before dialogue acts, spelling and memory heuristics.
            if (answer is None and mode in ('auto','chat') and isinstance(messages,list)
                    and messages and messages[-1].get('role')=='user'
                    and all(isinstance(m,dict) and m.get('role') in ('system','user')
                            and isinstance(m.get('content'),str) for m in messages)
                    and sum(m['role']=='user' for m in messages)==1
                    and type(n) is int and 1<=n<=8
                    and (seed is None or type(seed) is int and 0<=seed<2**31)):
                from .interpretation import reply as native_task_reply
                task=messages[-1]['content'];framed=choice_problem(task)
                answer=native_task_reply(framed[0],framed[1],self._reasoning) if framed else native_task_reply(task,reasoner=self._reasoning)
            if answer is None and mode in ('auto','chat') and type(n) is int and 1<=n<=8 and (seed is None or type(seed) is int and 0<=seed<2**31):
                from .dialogue import reply as dialogue_reply
                answer=dialogue_reply(messages,lambda history:self._respond_request(history,n=n,seed=seed,mode=mode))
            if answer is None:
                answer = self._respond_request(messages, n=n, seed=seed, mode=mode)
        if (mode == 'chat' and isinstance(messages, list) and messages and isinstance(answer, dict)
                and (unanswered(answer) or re.search(r"(?i)^(?:i could not verify|i want to keep this connected|i need the problem and its rules|"
                                                      r"i have not interpreted|i'?m following:|oh, i see\. tell me more|got it\. tell me more|unknown\s*$)",
                                                      str(answer.get('response', '')).strip()))):
            from .chat_core import fallback as core_fallback
            try:
                better = core_fallback(messages)
            except Exception:
                better = None
            if better is not None:
                answer = dict(better, replaced_route=answer.get('route'))
        if mode in ('auto', 'chat') and isinstance(messages, list):
            # A stated "no questions" request holds on every conversational route (emotional_chat.enforce, 0.3.8).
            from . import emotional_chat
            answer = emotional_chat.enforce(messages, answer)
        return answer

    def _respond_request(self, messages, n=2, seed=None, mode='auto'):
        # Presentation is a separate contract, not an extra fact/choice/event.
        # Only a complete standalone style instruction can be removed; the
        # remaining task is passed unchanged to the existing unified routes.
        if (mode in ('auto', 'chat') and isinstance(messages, list) and messages and len(messages) <= MAX_MESSAGES
                and all(isinstance(m, dict) and m.get('role') in ('user', 'assistant', 'system') and isinstance(m.get('content'), str) for m in messages)
                and sum(len(m['content']) for m in messages) <= MAX_CHARACTERS and messages[-1].get('role') == 'user'
                and type(n) is int and 1 <= n <= 8 and (seed is None or type(seed) is int and 0 <= seed < 2**31)):
            from . import output_contract
            contract = output_contract.read(messages[-1].get('content'))
            if contract and contract['kind'] == 'conflict':
                return dict(route='chat/format-clarify', response='The output instructions conflict. Should I return a number, a choice letter, or a labelled answer?', sources=[])
            if contract and contract['body'] != messages[-1].get('content'):
                body = messages[:-1]+[dict(messages[-1], content=contract['body'])]
                return output_contract.apply(self.respond(body, n=n, seed=seed, mode=mode), contract)
        # Preserve open-vocabulary entities and complete event documents before
        # spelling repair. This is the shared fitted conversation event model.
        if (mode in ('auto','chat') and isinstance(messages,list) and messages and len(messages)<=MAX_MESSAGES
                and all(isinstance(m,dict) and m.get('role') in ('user','assistant','system') and isinstance(m.get('content'),str) for m in messages)
                and messages[-1]['role']=='user' and sum(len(m['content']) for m in messages)<=8_000_000
                and type(n) is int and 1<=n<=8 and (seed is None or type(seed) is int and 0<=seed<2**31)):
            # Labelled accounts or parts ("Witness 1: ... Witness 2: ... Where is Sam?"): each part gets its own reader
            # and the swarm rules merge them (swarm.py). Separate accounts that differ are reported, not read as one
            # timeline where the last speaker wins.
            try:
                from .swarm import chat_reply as swarm_reply
                merged_reply=swarm_reply(messages) if os.environ.get('CAEL_SWARM_DESK','1')!='0' else None
            except Exception:
                merged_reply=None
            if merged_reply is not None:
                return merged_reply
            from .event_memory import reply as event_reply
            recalled=event_reply(messages)
            if recalled is not None:
                return recalled
        # Misspellings and chat shorthand ("whats the captial of australia", "r u smart") are read as the corrected
        # message (spelling.py). If that still gets no answer, the original wording is tried too.
        fixed=self.spell_checked(messages,mode)
        if fixed is None:
            answer=self._answer(messages,n=n,seed=seed,mode=mode)
            return self.try_readings(messages,answer,n,seed,mode)
        corrected,changes=fixed
        answer=self._answer(corrected,n=n,seed=seed,mode=mode)
        if unanswered(answer):
            original=self._answer(messages,n=n,seed=seed,mode=mode)
            if not unanswered(original):
                return original
            other=self.try_readings(corrected,answer,n,seed,mode)
            if other is not answer:
                return other
        note='Spelling interpretation: '+'; '.join(f'{a!r} в†’ {b!r}' for a,b in changes)+'.'
        earlier=list(answer.get('input_corrections') or [])
        return dict(answer,understood_as=corrected[-1]['content'],
                    input_corrections=[dict(original=a,replacement=b) for a,b in changes]+earlier,
                    details=(answer.get('details','')+'\n'+note).strip())

    def try_readings(self,messages,answer,n,seed,mode):
        """When nothing answered and a word had two about equally likely spellings ("talest": latest / tallest),
        try each reading and keep the first that gets an answer."""
        if not unanswered(answer) or mode not in ('auto','chat') or not isinstance(messages,list) or not messages                 or messages[-1].get('role')!='user' or choice_problem(messages[-1].get('content','')):
            return answer
        from . import spelling
        for text in spelling.variants(messages[-1]['content']):
            other=self._answer(messages[:-1]+[dict(messages[-1],content=text)],n=n,seed=seed,mode=mode)
            if not unanswered(other):
                return dict(other,understood_as=text,details=(other.get('details','')+f'\nRead as: "{text}".').strip())
        return answer

    @staticmethod
    def spell_checked(messages,mode):
        """(messages with the last user message corrected, changes), or None when nothing needs correcting."""
        if mode not in ('auto','chat') or not isinstance(messages,list) or not messages:
            return None
        last=messages[-1]
        if not isinstance(last,dict) or last.get('role')!='user' or not isinstance(last.get('content'),str):
            return None
        text=last['content']
        from .semantic_quantities import interested as semantic_quantity_input
        if semantic_quantity_input(text):
            return None
        from .checked_tasks import interested as checked_task_input
        if checked_task_input(text):
            return None
        from .quantity_graph import interested as quantity_graph_input
        if quantity_graph_input(text):
            return None
        from .task_context import read as task_context
        if task_context(text) is not None:
            return None
        from .codegen.request_contract import protected as code_name_input
        if code_name_input(text):
            return None
        from .codegen.natural_program import interested as natural_program_input
        if natural_program_input(text,messages):
            return None
        if len(text)>600 or choice_problem(text) or re.search(r'```|^\s*(?:def|class|import|from)\s+\w|\w\([^)]*\)\s*[:=]?\s*$',text,re.M):
            return None
        from . import spelling
        new,changes=spelling.correct(text)
        if not changes or new==text:
            return None
        return messages[:-1]+[dict(last,content=new)],changes

    def _answer(self, messages, n=2, seed=None, mode='auto'):
        from .text_repair import repair_messages
        from . import request_reading
        current = request_reading.turn_reading.get()
        tasks = current[1].tasks if current and current[0] == request_reading.reading_key(messages) else ()
        local_task = any(task.action in ('draft', 'edit', 'decide', 'plan', 'listen', 'recall', 'calculate') for task in tasks)
        changes=[]
        if (mode in ('auto','chat','prompt','story') and isinstance(messages,list) and messages
                and all(isinstance(m,dict) and m.get('role') in ('user','assistant','system')
                        and isinstance(m.get('content'),str) for m in messages)
                and messages[-1]['role']=='user' and len(messages)<=MAX_MESSAGES
                and sum(len(m['content']) for m in messages)<=MAX_CHARACTERS):
            raw_route=route_request(messages[-1]['content'],mode)
            from .writing_chat import protect_input as writing_input
            from .codegen.python_tasks import protect_input as tool_input
            from .codegen.natural_program import interested as natural_program_input
            from .codegen.request_contract import protected as code_name_input
            if raw_route not in ('image','emoji') and not choice_problem(messages[-1]['content']) and not picture_follow_up(messages) \
                    and not (mode in ('auto','chat') and (writing_input(messages[-1]['content'],messages)
                        or tool_input(messages[-1]['content'],messages)
                        or code_name_input(messages[-1]['content'])
                        or natural_program_input(messages[-1]['content'],messages))):
                messages,changes=repair_messages(messages)
        answer=self._respond(messages,n=n,seed=seed,mode=mode)
        # Last resort for factual questions CAEL could not answer: search the web, read the pages and quote the most
        # relevant sentence with its source (web_search.py). Off with CAEL_WEB_SEARCH=0.
        if (not local_task and mode in ('auto','chat') and isinstance(answer,dict)
                and os.environ.get('CAEL_WEB_SEARCH','1')!='0' and isinstance(messages,list) and messages):
            from . import web_search
            # The question as understood: a follow-up written out in full ("When was he born?" after "Who wrote
            # Hamlet?" -> "When was William Shakespeare born?") or the spelling-corrected text (0.3.8 Q&A fix).
            text=answer.get('understood_as') or messages[-1].get('content','')
            route=answer.get('route','')
            # A follow-up whose "he"/"its" could not be resolved is not searched as it stands (it would match pages
            # about the grammar of "when was he born").
            unresolved=(not answer.get('understood_as') and sum(m.get('role')=='user' for m in messages)>1
                        and bool(re.search(r"(?i)\b(?:he|she|him|his|her|its|they|them|their)\b",text)))
            # "What is inflation in economics?": the field qualifier is not part of the article's subject.
            field=re.match(r"(?i)^\s*(what(?:'s| is| are)\s+(?:an?\s+|the\s+)?[\w -]+?)\s+(?:in|within)\s+(?:economics|physics|chemistry|biology|"
                           r"mathematics|maths|math|computing|computer science|programming|finance|medicine|law|philosophy|psychology|music|art|"
                           r"geography|history|statistics|astronomy|grammar|linguistics|sociology|politics)\s*\??\s*$",text)
            # An encyclopedia article that is not about the question's subject ("The Silent Cartographer" for
            # "What does a cartographer do?") counts as not answered too.
            off_topic=False
            if (route.startswith('chat/web-wikipedia') or route=='chat/local-knowledge') and answer.get('sources'):
                from urllib.parse import unquote
                subject=set(web_search.terms(web_search.subject_of(field[1]+'?' if field else text)))
                link=answer['sources'][0].get('url','')
                # Local snapshot answers name their article ("Doctor Who" for "What does a doctor do?").
                named=answer['sources'][0].get('title') if route=='chat/local-knowledge' else None
                if named:
                    link='/wiki/'+named.replace(' ','_')
                title=set(web_search.terms(re.sub(r'\s*\(.*','',unquote(link.rsplit('/',1)[-1]).replace('_',' '))))
                definition=bool(re.match(r"(?i)\s*(?:what|who)(?:'s| is| are| does| do)\s+(?:an?\s+|the\s+)?[\w\s-]+?(?:\s+do|\s+mean)?\s*\??$",field[1]+'?' if field else text))
                off_topic=bool(subject) and bool(title) and '/wiki/' in link and (
                    not subject<=title or (definition and bool(title-subject-{'the'})))   # "Bikini barista" for "barista"
                # A "List of ..." page is not an answer unless a list was asked for.
                off_topic=off_topic or ('/wiki/List_of' in link and not re.search(r'(?i)\blist\b',text))
            past_sports=route=='chat/web-unsupported-sports' and bool(re.search(r'\b(?:19|20)\d\d\b',text))
            # A local passage that may not say the asked thing (Dirac's electron model for "Who discovered the
            # electron?") is checked on the web; it is replaced only when different websites agree on an answer.
            weak_local=(route=='chat/local-knowledge' and web_search.should_search(text)
                        and not web_search.says_asked(text,answer.get('response','')))
            def typed(found):
                # One website's sentence that does not even contain the asked kind of answer (no year for "when",
                # no name for "who", no number for "how many") is not an answer.
                if found is None or found.get('route')!='chat/web-search-unconfirmed' or (found.get('search') or {}).get('key'):
                    return found
                quoted=' '.join(re.findall(r'(?m)^>\s*(.+)$',found.get('response','')))
                asked=set(web_search.terms(text))
                kind=web_search.kind_of(text)
                names=[n for n in re.findall(r"\b[A-Z][\w'-]+(?:\s+[A-Z][\w'-]+)+",quoted) if not set(web_search.terms(n))<=asked]
                if ((kind=='year' and not re.search(r'\b(?:1\d{3}|20\d\d)\b',quoted)) or (kind=='number' and not re.search(r'\d',quoted))
                        or (kind=='name' and not names)):
                    return None
                return found
            # A "when" question answered by a local passage that gives no year in its opening is checked on the web.
            if (route=='chat/local-knowledge' and web_search.kind_of(text)=='year'
                    and not re.search(r'\b(?:1\d{3}|20\d\d)\b',answer.get('response','')[:220])):
                found=web_search.answer(text) if web_search.should_search(text) else None
                if found is not None and ((found.get('evidence') or {}).get('answer_key') or found.get('route')=='chat/web-search' or (found.get('search') or {}).get('key')):
                    answer=found
            elif unresolved:
                pass
            elif weak_local:
                found=web_search.answer(text)
                if found is not None and (found.get('route')=='chat/web-search' or (found.get('evidence') or {}).get('state') in ('supported','conflict')):
                    answer=found
            elif route in WEB_FALLBACK_ROUTES or off_topic or past_sports:
                found=typed(web_search.answer(text)) if web_search.should_search(text) else None
                if found is not None:
                    answer=found
                elif off_topic:
                    # An article about something else ("Best Buy" for "the best phone to buy") is worse than saying so.
                    answer=dict(route='chat/talk-unsure',sources=[],
                                details='The closest encyclopedia article was about a different subject and a web search found no '
                                        'matching sentence, so CAEL does not guess.',
                                response="I'm not sure about that one, and I'd rather not guess. "
                                         "If you tell me a bit more, or name the specific thing, I can look it up.")
        # Every answer taken from the internet says where it came from, with a link (Wikipedia, Wikidata, weather...).
        if (isinstance(answer,dict) and str(answer.get('route','')).startswith('chat/web-')
                and '**Source' not in answer.get('response','')):
            cited=[]
            for item in answer.get('sources') or []:
                url=item.get('url','') if isinstance(item,dict) else ''
                if url.startswith('https://api.met.no/'):
                    url='https://www.met.no/en'          # people get the provider's site, not raw forecast data
                if url.startswith('https://') and url not in [u for _,u in cited]:
                    cited.append((re.sub(r'[\[\]]','',str(item.get('source') or url))[:80],url.replace(' ','%20').replace(')','%29')))
            if cited:
                label='**Source:** ' if len(cited)==1 else '**Sources:** '
                answer=dict(answer,response=answer['response'].rstrip()+'\n\n'+label+', '.join(f'[{n}]({u})' for n,u in cited[:3]))
        if isinstance(answer,dict) and isinstance(messages,list) and messages and isinstance(messages[-1].get('content'),str):
            from .verify import apply
            answer=apply(messages[-1]['content'],answer)
        if changes:
            note='Spelling interpretation: '+'; '.join(repr(c['original'])+' в†’ '+repr(c['replacement']) for c in changes)+'.'
            answer=dict(answer,input_corrections=changes,details=answer.get('details','')+'\n'+note)
        return answer

    def _context_choice(self, context, endings):
        """The same existing solvers/counts, before an unrelated topic route."""
        from .interpretation import reply as native_task_reply
        native = native_task_reply(context, endings, self._reasoning)
        if native is not None:
            return dict(native, context_owned=True)
        from .quantity_graph import choice_reply as quantity_choice
        quantified=quantity_choice(context,endings)
        if quantified is not None:
            return dict(quantified,context_owned=True)
        if self._reasoning is None:
            from .reasoning import Reasoner
            self._reasoning = Reasoner()
        from .choice_helpers import reply as helper_choice_reply
        answer = helper_choice_reply(context, endings, self._reasoning)
        if answer is not None:
            return dict(answer, context_owned=True)
        if len(endings) <= 4:
            from .symbolic_choice import reply as symbolic_choice_reply
            answer = symbolic_choice_reply(context, endings, self._reasoning)
            if answer is not None:
                return dict(answer, context_owned=True)
        scores = self.score_endings(context, endings)
        if scores is None:
            return dict(route='chat/choice-unsupported', response='I cannot establish which option is correct from this question.', sources=[], context_owned=True)
        chooser = self.choice_settings() if len(endings) <= 4 else None
        if chooser:
            from .choice import Evidence, arc_evidence, choose
            if getattr(self, '_evidence', None) is None:
                self._evidence = Evidence()
                self._arc_evidence = arc_evidence() if chooser.get('arc_weight') else None
            best, how = choose(context, endings, scores, self._evidence, chooser['weight'], chooser['short_limit'],
                               extra=[(self._arc_evidence, chooser.get('arc_weight', 0.0))])
            detail = 'Existing conditional counts plus local evidence/exact helper controller; '+str(how['route'])+'. This is not general proof or a live web lookup.'
        else:
            best = max(range(len(scores)), key=lambda i: scores[i]['sum_lnp']/max(1, scores[i]['tokens']))
            detail = 'Existing non-neural conditional counts, normalized by option length. Statistical choice, not a verified answer; the A-D evidence controller is not used for additional labels.'
        return dict(route='chat/choice-count', response=f'{"ABCDEFGH"[best]}. {endings[best]}', choice=best,
                    sources=[], details=detail, continuation_scores=scores, context_owned=True)

    def _respond(self, messages, n=2, seed=None, mode='auto'):
        if not isinstance(messages, list) or not messages or not all(isinstance(m, dict) and m.get('role') in ('user', 'assistant', 'system') and isinstance(m.get('content'), str) for m in messages):
            raise ValueError('Invalid message format')
        if messages[-1]['role'] != 'user':
            raise ValueError('Messages must end with a user request')
        if len(messages) > MAX_MESSAGES or sum(len(m['content']) for m in messages) > MAX_CHARACTERS:
            raise ValueError('Conversation exceeds the local context limit')
        if type(n) is not int or not 1 <= n <= 8:
            raise ValueError('Choose between 1 and 8 outputs')
        seed = secrets.randbelow(2 ** 31) if seed is None else int(seed)
        if not 0 <= seed < 2 ** 31:
            raise ValueError('Seed must be between 0 and 2147483647')
        text = messages[-1]['content'].strip()
        if not text:
            raise ValueError('Request is empty')
        if mode in ('auto', 'chat'):
            # Native whole-task interpretation is shared by direct chat and MC;
            # it never receives benchmark metadata, answer keys or model replies.
            from .interpretation import reply as native_task_reply
            framed = choice_problem(text)
            native = native_task_reply(framed[0], framed[1], self._reasoning) if framed else native_task_reply(text, reasoner=self._reasoning)
            if native is not None:
                return native
            def settled(found):
                # A solver that cannot parse a clause asks for clarification; the everyday word-problem reasoner and
                # the price/percent solver get a chance first (0.3.8 Q&A fix: "She gives 5 to Tom. Then she buys 8").
                if found is None or not str(found.get('route', '')).endswith('-clarify'):
                    return found
                from . import everyday_reasoning, quantities
                for other in (everyday_reasoning.reply, quantities.reply):
                    try:
                        solved = other(text)
                    except Exception:
                        solved = None
                    if solved and solved.get('response') and not str(solved.get('route', '')).endswith(('-clarify', 'unsupported')):
                        return dict(solved, details=(solved.get('details', '') + '\nAnother solver asked for clarification: '
                                                     + found.get('response', '')[:200]).strip())
                return found
            from .semantic_quantities import reply as semantic_quantity_reply
            numerical = settled(semantic_quantity_reply(text))
            if numerical is not None:
                return numerical
            from .checked_tasks import reply as checked_task_reply
            checked = settled(checked_task_reply(text))
            if checked is not None:
                return checked
            # A declarative Python stub is one function contract, before a
            # docstring's "then" or incidental nouns select unrelated routes.
            from .codegen.signature_contract import reply as signature_reply
            signature = signature_reply(text)
            if signature is not None:
                return signature
            # The established inventory helper answers first when it is exact: it keeps its worked steps and the
            # multi-turn "Add:" conversation state. The graph covers the problems it cannot solve.
            from .helper_quantities import reply as inventory_reply
            established = inventory_reply(text, messages)
            if established and (established.get('helper_reasoning') or {}).get('value') is not None:
                return established
            from .quantity_graph import routed_reply as quantity_graph_reply
            quantity_answer = settled(quantity_graph_reply(text))
            if quantity_answer is not None:
                return quantity_answer
            from .task_context import read as task_context
            declared = task_context(text)
            if declared:
                if declared['kind'] == 'invalid':
                    return dict(route='chat/context-clarify', response=declared['message'], sources=[])
                if declared['kind'] == 'choice':
                    with self._lock:
                        return self._context_choice(declared['context'], declared['options'])
                if declared['kind'] == 'premises':
                    with self._lock:
                        if self._reasoning is None:
                            from .reasoning import Reasoner
                            self._reasoning = Reasoner()
                        answer = self._reasoning.respond(declared['context'], messages)
                    if answer is not None:
                        return dict(answer, context_owned=True)
                    return dict(route='chat/reasoning-unsupported', response='I could not establish an answer from the complete supplied premises. Please clarify the facts or question.',
                                details='The complete declared scenario stayed in the local reasoning path; no premise was dropped or sent to an unrelated site/image/grammar route.', sources=[], context_owned=True)
        # A question with lettered A-D options is a multiple-choice question: its "then" is not a list of steps to plan,
        # and words like "post" or "followers" in its story do not make it a vynly.co help question.
        multiple_choice=mode in ('auto','chat') and choice_problem(text) is not None
        plan_context=getattr(self,'_plan_context',None)
        if plan_context is None:
            plan_context=self._plan_context=threading.local()
        if mode in ('auto','chat') and not multiple_choice:
            from .codegen.request_contract import guard as contract_guard, explanation as code_explanation
            answer = code_explanation(text) or contract_guard(text)
            if answer is not None:
                return answer
            from .precise_math import reply as precise_math_reply
            answer = precise_math_reply(text)
            if answer is not None:
                return answer
            from . import session_profile
            answer=session_profile.reply(messages)
            if answer is not None:
                return answer
            # Sudoku: solve a pasted grid, give a new puzzle (up to the hardest), a hint, or check a filled grid (sudoku.py).
            from . import sudoku
            answer=sudoku.reply(text,messages)
            if answer is not None:
                return answer
            # Questions about earlier messages: people, things, events, changes, conflicts and plans (conversation_memory.py).
            from . import conversation_memory
            answer=conversation_memory.reply([m for m in messages if m['role']!='system'])
            if answer is not None:
                return answer
        if mode in ('auto','chat'):
            # A tool's operation list is one specification, not unrelated chat
            # commands. Execute only pure, bounded compiler-produced tools.
            from .codegen.python_tasks import reply as task_reply,structured_request
            answer=task_reply(text,messages)
            if answer is not None:return answer
            from .codegen.natural_program import reply as natural_program_reply
            answer=natural_program_reply(text,messages)
            if answer is not None:return answer
            if structured_request(text):
                from .codegen.task_tools import reply as build_tool
                answer=build_tool(text,messages)
                if answer is not None:return answer
        # Plan explicit multi-step requests before a single-step writing,
        # reasoning or factual route can consume the entire message. The guard
        # belongs to this execution thread, not another user's concurrent chat.
        if mode in ('auto','chat') and not multiple_choice and not getattr(plan_context,'running',False):
            from . import orchestrator
            steps=orchestrator.plan(text)
            if steps:
                plan_context.running=True
                try:
                    board=orchestrator.run(steps,lambda step,history:self._respond(
                        history+[dict(role='user',content=step)],n=1,seed=(seed+len(history))%2**31,mode=mode),messages)
                finally:
                    plan_context.running=False
                return orchestrator.report(board)
        # Resolve an explicit prose-editing exchange before factual pronoun
        # rewriting or splitting a learner's sentence into executable steps.
        if mode in ('auto', 'chat'):
            from .writing_chat import reply as writing_reply
            answer = writing_reply(text, messages)
            if answer is not None:
                return answer
            # An explicit ordering scenario owns its clues and continuations;
            # generic conversational/comparison routes must not discard them.
            from .reasoning_order import chat_scope as ordering_scope
            if ordering_scope(text,messages):
                if self._reasoning is None:
                    from .reasoning import Reasoner
                    self._reasoning=Reasoner()
                answer=self._reasoning.respond(text,messages)
                if answer is not None:
                    return answer
        # A follow-up ("and what about Germany?", "when was he born?") is answered as the full question it stands for.
        if mode in ('auto', 'chat') and not multiple_choice and not getattr(plan_context, 'rewriting', False):
            from . import chat_extra
            full = chat_extra.rewrite(messages)
            if full and full.strip().lower() != text.lower():
                plan_context.rewriting = True
                try:
                    answer = self._respond(messages[:-1] + [dict(messages[-1], content=full)], n=n, seed=seed, mode=mode)
                finally:
                    plan_context.rewriting = False
                return dict(answer, understood_as=full, details=answer.get('details', '') + f'\nUnderstood as: "{full}".')
        route = 'chat' if multiple_choice else route_request(text, mode)
        if route == 'chat' and mode == 'auto' and not multiple_choice and picture_follow_up(messages):
            route = 'image'
        if route == 'image' and self.manifest.get('profile') == 'no-images':
            return self.picture_in_chat(text, messages, seed)
        if route == 'image' and mode == 'auto' and self.vynly_reply(text, messages) is not None:
            route = 'chat'          # "how do I generate an image on Vynly?" is a help question, not a drawing request
        # A picture request in chat-only mode (the vynly.co widget has no drawing): write the prompt instead.
        if route == 'chat' and mode == 'chat' and route_request(text, 'auto') == 'image' and self.vynly_reply(text, messages) is None:
            return self.picture_in_chat(text, messages, seed)
        if route == 'chat' and mode == 'chat':
            # "make it at night" right after a chat-mode picture prompt edits that prompt.
            from .image_prompt import is_edit
            from .promptgen import previous_image_brief
            last_reply = next((str(m.get('content', '')) for m in reversed(messages[:-1]) if isinstance(m, dict) and m.get('role') == 'assistant'), '')
            if (is_edit(text) and ('prompt to paste there:' in last_reply or 'prompt in any image tool:' in last_reply
                                   or 'prompt to use in an image tool:' in last_reply) and previous_image_brief(messages)):
                return self.picture_in_chat(text, messages, seed)
        with self._lock:
            if route == 'image':
                return self.image_reply(text, n, seed, messages)
            if route == 'emoji':
                return self.emoji_reply(text, n, seed)
            if route == 'prompt':
                if self._prompt is None:
                    from .promptgen import PromptGenerator
                    self._prompt = PromptGenerator()
                return self._prompt.respond(text,seed,forced=True,default_kind='image' if mode=='prompt' else 'task',messages=messages)
            if route == 'story':
                return self.story_reply(messages,seed,required=True)
            # Questions about vynly.co, where CAEL is the helper chatbot (cael_unified/vynly.py).
            answer = None if multiple_choice else self.vynly_reply(text, messages)
            if answer is not None:
                return answer
            # Everyday reasoning (word problems, days, sequences, where things are, family relations) and everyday
            # Python (tested functions for common tasks, Python basics): everyday_reasoning.py, python_help.py.
            if not multiple_choice:
                from .codegen.request_contract import named_reply
                answer = named_reply(text)
                if answer is not None:
                    return answer
                from . import everyday_reasoning, python_help
                answer = python_help.reply(text) or everyday_reasoning.reply(text)
                if answer is not None:
                    return answer
            # Exact everyday quantities: powers, fractions, units, speed, prices, "N times as many" (quantities.py).
            from . import quantities
            answer = quantities.reply(text)
            if answer is not None:
                return answer
            # "Complete: roses are red" / "an apple a day": finish a well-known rhyme or saying (completions.py).
            if not multiple_choice:
                from . import completions, acronyms
                answer = completions.reply(text) or acronyms.reply(text)
                if answer is not None:
                    return answer
            # Well-known world facts (world_facts.py), then superlatives / counts / years found in Wikipedia's
            # opening paragraphs (answer_finder.py). Both answer only clear question shapes.
            from . import world_facts, answer_finder
            answer = world_facts.reply(text) or answer_finder.reply(text)
            if answer is not None:
                return answer
            # "What is the capital of Canada?": the structured Wikidata answer, not a long local paragraph.
            if re.match(r"(?i)^\s*(?:what(?:'s| is) |tell me |name )?(?:the )?capital (?:city )?of [^?.!,]{2,40}[?.!]*\s*$", text):
                try:
                    answer = self._facts.structured_faq(re.sub(r'(?i)\bcapital city of\b', 'capital of', text.strip().rstrip('?.! ')))
                except Exception:
                    answer = None
                if answer is not None:
                    return answer
            choice=choice_problem(text)
            if choice:
                context,endings=choice
                from .choice_helpers import reply as helper_choice_reply
                answer=helper_choice_reply(context,endings,self._reasoning)
                if answer is not None:
                    return answer
                from .symbolic_choice import reply as symbolic_choice_reply
                answer=symbolic_choice_reply(context,endings,self._reasoning)
                if answer is not None:
                    return answer
                scores=self.score_endings(context,endings)
                if scores is not None:
                    chooser=self.choice_settings()
                    if chooser:
                        # Reviewed whole-system chooser (research/leaderboard_040): language model,
                        # local evidence retrieval and exact word-problem arithmetic.
                        from .choice import Evidence, arc_evidence, choose
                        if getattr(self,'_evidence',None) is None:
                            self._evidence=Evidence()
                            self._arc_evidence=arc_evidence() if chooser.get('arc_weight') else None
                        best,how=choose(context,endings,scores,self._evidence,chooser['weight'],chooser['short_limit'],
                                        extra=[(self._arc_evidence,chooser.get('arc_weight',0.0))])
                        detail=('Chosen by the whole-system chooser: count language model plus evidence from the local '
                                'Wikipedia snapshot and ARC science corpus, or exact arithmetic for word problems ('+how['route']+'). Not a live web lookup.')
                    else:
                        best=max(range(len(scores)),key=lambda i:scores[i]['sum_lnp']/max(1,scores[i]['tokens']))
                        detail='Non-neural conditional count language component. Training attribution is listed under data sources and licences. This is a statistical choice, not a verified factual lookup.'
                    return dict(route='chat/choice-count',response=f'{"ABCD"[best]}. {endings[best]}',sources=[],
                                details=detail,choice=best,continuation_scores=scores)
            # An active task tool belongs to this conversation. Resolve its
            # specification/use before a coincidentally named global rule.
            from .codegen.task_tools import reply as task_tool_reply
            answer = task_tool_reply(text, messages=messages)
            if answer is not None:
                return answer
            # Learned rules: sequences, reusing a rule by name, the rule list, and feedback on a rule (rules.py).
            from . import rules
            answer = rules.reply(text, messages)
            if answer is not None:
                return answer
            # "Write a Python script that searches the web for ...": CAEL's own search, as a runnable script (web_search.py).
            from . import web_search
            answer = web_search.script_reply(text)
            if answer is not None:
                return answer
            # Python questions first: the helper would otherwise send "what does this code do?" to a web lookup.
            from .codegen import chat as codegen
            answer = codegen.reply(text, seed, messages=messages)
            if answer is not None:
                return answer
            # Word questions (meanings, synonyms, forms, spelling) from the offline dictionary, before any web lookup.
            from .helper_math import reply as exact_math_reply
            from .math_format import reply as formatted_math_reply
            answer = formatted_math_reply(text) or exact_math_reply(text)
            if answer is not None:
                return answer
            from . import dictionary, grammar
            answer = grammar.reply(text) or dictionary.reply(text)
            if answer is not None:
                return answer
            # Everyday writing: summaries, emails, name ideas, simple explanations, comparisons (compose_text.py).
            from . import compose_text
            answer = compose_text.reply(text, seed)
            if answer is not None:
                return answer
            from . import everyday
            answer = everyday.reply(text, seed)
            if answer is not None:
                return answer
            # Conditionals, comparisons, all/no/some, word problems, time, analogies, common sense (reasoning_extra.py).
            from . import reasoning_extra
            answer = reasoning_extra.reply(text)
            if answer is not None:
                return answer
            # Everyday statements, tips, opinions, fun facts (chat_extra.py).
            from . import emotional_chat
            answer = emotional_chat.reply(messages, seed)
            if answer is not None:
                return answer
            from . import chat_extra
            answer = chat_extra.reply(text, messages, seed)
            if answer is not None:
                return answer
            from .helper_chat import reply as helper_reply
            answer = helper_reply(text,messages)
            if answer:
                return answer
            answer = smalltalk.reply(messages, seed)
            if answer is not None:
                return answer
            if self._reasoning is None:
                from .reasoning import Reasoner
                self._reasoning = Reasoner()
            answer = self._reasoning.respond(text,messages)
            if answer is not None:
                return answer
            # A question about the user's own (or their people's) personal facts that no recall route answered: say it was
            # not told, never let retrieval, encyclopedic lookup or the legacy model supply a stranger's fact (0.3.8).
            from . import personal_facts
            answer = personal_facts.abstain(text)
            if answer is not None:
                return answer
            if text.lower().startswith(('who ', 'where ', 'what does ', 'what is ')):
                result=self.story_reply(messages,seed)
                if result is not None:
                    return result
            # Advice and how-to: CAEL's own answer, worked out from what many sources agree on (thinking.py).
            from . import thinking
            answer = thinking.reply(text, messages, seed)
            if answer is not None:
                return answer
            # Otherwise a human-written reply to a closely matching request, labelled as such (chat_corpus.py).
            from . import chat_corpus
            answer = chat_corpus.reply(text, messages)
            if answer is not None:
                return answer
            if os.environ.get('CAEL_READER', '1') != '0':
                from . import topic_pack
                answer = topic_pack.reply(text)
                if answer is not None:
                    return answer
            answer = self._facts.respond(text, messages=messages)
            if answer is not None:
                return answer
            # Small talk must not stand in for an answer it cannot give.
            if re.fullmatch(r'(?i)\s*(?:https?://|www\.)\S+\s*', text):
                return dict(route='chat/cannot-answer', sources=[], details='Bare links are not opened or read.',
                            response='I cannot open or read links. Ask me a question about the topic instead.')
            parsed = self._facts.knowledge_query.parse(text)
            if parsed and parsed['terms'] and not re.search(r"(?i)\b(?:you|your|yours|yourself|up|going|doing|time)\b", text):
                return dict(route='chat/cannot-answer', sources=[], details='Factual question without a verified source answer; the chat fallback was not used.',
                            response='I cannot answer that reliably. I did not find a verified source for it.')
            if self._chat is None:
                from .legacy_chat.cael_v4 import V4, load_v2
                self._chat = V4(load_v2(self.root / 'chat'))
            result = dict(self._chat.respond(messages))
            result['route'] = 'chat/local-' + result.get('route', 'unknown')
            # The old model often answers with a guessed emotional reaction ("Nice! I'm happy for you").
            # Keep it only when the message really carries that feeling; otherwise ask, instead of guessing.
            felt, reacted = smalltalk.polarity(text), smalltalk.reaction(result.get('response', ''))
            if reacted and felt != reacted:
                result.update(route='chat/local-clarify', response=smalltalk.clarify(text, seed),
                              details='The fallback reply guessed a feeling the message does not express, so CAEL asks instead.')
            # Dead ends ("I don't have reliable knowledge...", "Tell me more about that") get a real reply instead: a looser
            # corpus match, or a conversational reaction with a follow-up question (chat_extra.converse).
            if result['route'] in ('chat/local-clarify', 'chat/local-other', 'chat/local-define', 'chat/local-howto', 'chat/local-opinion',
                                   'chat/local-recommend', 'chat/local-write', 'chat/local-smalltalk', 'chat/local-unknown'):
                better = chat_corpus.reply(text, messages, open_ended_only=False) or chat_extra.converse(text, messages, seed)
                if better is not None:
                    return better
            return result

    def story_reply(self,messages,seed,required=False):
        """Reconstruct story state from this conversation only."""
        from cael import CAEL, Unsupported
        path=self.root/'story/model.json'
        config=ROOT/'research/active_models.json'
        entry=json.loads(config.read_text()).get('story') if config.is_file() else None
        if entry:
            path=Path(entry['path'])
            if digest(path)!=entry['sha256']:raise ValueError('Active story model checksum changed')
        story=CAEL(path)
        text=messages[-1]['content'].strip()
        question=text.lower().startswith(('who ','where ','what does ','what is '))
        try:
            if question:
                previous=next((messages[i]['content'] for i in range(len(messages)-2,-1,-1)
                    if messages[i]['role']=='user' and i+1<len(messages)-1
                    and messages[i+1]['role']=='assistant' and messages[i+1]['content'].startswith('Story:\n')
                    and not is_prompt_request(messages[i]['content'])),None)
                if not previous:raise Unsupported('No supported story in this conversation.')
                if not re.search(r'(?i)\b(?:story|tale|fable)\b',previous):previous='Tell a story about '+previous
                story.story(previous,seed)
                result=story.ask(text)
            else:
                if required and not re.search(r'(?i)\b(?:story|tale|fable)\b',text):text='Tell a story about '+text
                result=story.story(text,seed)
                result['response']='Story:\n'+result['response']
            return dict(result,route='chat/story',sources=[],details='A short story from the trained integer CA planner, world memory and counted grammar. Supports a finite vocabulary and eight goals.')
        except Unsupported as error:
            if not question:
                from .free_story import story as free_story
                found=free_story(text,seed)
                if found is not None:
                    return found
            if required or STORY_REQUEST.search(text):
                return dict(route='chat/story-unsupported',response=str(error)+' Try a finding, sharing, helping, losing, visiting, resting, learning or comforting goal. For example: вЂњTell a story about an astronaut finding a compass in a space station.вЂќ',sources=[])
            return None

    def emoji_reply(self, text, n, seed):
        import torch
        torch.set_num_threads(4)
        if self._emoji is None:
            from .emoji import EmojiTool
            self._emoji = EmojiTool(self.root / 'emoji' / 'model.pt', self.root / 'emoji' / 'references.pt')
        subject = re.sub(r'(?i)^\s*(?:please\s+)?(?:make|create|generate|draw|show|give)(?:\s+me)?\s+(?:an?\s+)?', '', text)
        subject = re.sub(r'(?i)\bemojis?\s*(?:of|for)?\b', '', subject).strip(' .!?')
        original_subject = subject
        self._emoji.ensure()
        self._emoji.last_learn = None
        phrase_key = re.sub(r'[^a-z0-9]+', '', subject.lower())
        if phrase_key in self._emoji.learned:
            subject = phrase_key
        else:
            subject = self._emoji.prepare(subject)
        folder = self.output_root / ('emoji_' + secrets.token_hex(8))
        info = self._emoji.generate(subject, n=n, seed=seed, outdir=folder)
        details = '64x64 integer CA emoji; new words can use reviewed online references. Unmatched words may be ignored.'
        if info.get('fetched'):
            sources = info['fetched']
            shared = any('BY-SA' in item['licence'] for item in sources)
            attribution = dict(sources=sources, modification='Source shapes normalized to 64x64 and used through learned cellular counts.',
                               output_terms='CC BY-SA 4.0; retain attribution' if shared else 'Retain source attribution and the recorded source-license terms')
            (folder / 'attribution.json').write_text(json.dumps(attribution, indent=2), encoding='utf-8')
            details += ' Public reference sources: ' + '; '.join(item['source'] + ' (' + item['licence'] + ')' for item in sources)
            from .licensing import image_credits
            details += '\n' + image_credits(sources)
        response = f'Created {n} emoji for {original_subject}.'
        learned = self._emoji.last_learn
        if learned:
            response += ' ' + ('Learned this word from licensed internet references.' if learned[0] == 'learned' else 'Used saved licensed references for this word.')
        elif not info.get('known_words') and not info.get('fetched'):
            response = f'I could not match {original_subject} to my vocabulary or licensed online references. These {n} outputs are unguided emoji.'
        return dict(route='emoji/generated', response=response,
                    paths=info['paths'], grid=info['grid'], seed=seed,
                    details=details, sources=info.get('fetched', []), tool=info)

    def choice_settings(self):
        """The reviewed multiple-choice settings (weight, short_limit) when active_models.json selects them."""
        overrides = ROOT / 'research' / 'active_models.json'
        config = json.loads(overrides.read_text(encoding='utf-8')).get('choice') if overrides.is_file() else None
        if not config:
            return None
        from .bundle import digest as file_digest
        for name, expected in config.get('code', {}).items():
            if file_digest(ROOT / 'cael_unified' / f'{name}.py') != expected:
                raise ValueError(f'Reviewed chooser code changed: {name}.py')
        return config

    def hybrid(self):
        """The reviewed hybrid (PCA layout + patch synthesis) model, when active_models.json selects it."""
        if getattr(self, '_hybrid', None) is None:
            self._hybrid = False
            overrides = ROOT / 'research' / 'active_models.json'
            config = json.loads(overrides.read_text(encoding='utf-8')).get('hybrid_image') if overrides.is_file() else None
            if config:
                if digest(Path(config['path'])) != config['sha256']:
                    raise ValueError('Active hybrid image model checksum changed')
                from cael_image.hybrid import HybridModel
                self._hybrid = (HybridModel(config['path']), config)
        return self._hybrid or None

    def hybrid_request(self, text):
        """The parsed picture request (subject, colour, style, count, background), or None."""
        active = self.hybrid()
        if not active:
            return None
        from cael_image.request import parse
        model, _ = active
        aliases = model.meta['aliases'] or {t: [t.replace('_', ' ')] for t in model.topics}
        try:
            request = parse(text, {t: aliases.get(t, [t.replace('_', ' ')]) for t in model.topics})
        except ValueError:
            return None
        return request if request['subject'] in model.topics else None

    def picture_scene(self, messages, seed):
        """The scene a request asks for: a new picture, or the conversation's last picture with this edit applied.

        Returns (scene, what changed or None), or None when the request names nothing the hybrid model can draw.
        Raises SceneError with a reason when the request is understood but cannot be drawn.
        """
        from cael_image.scene import edit, is_edit, parse
        active = self.hybrid()
        if not active:
            return None
        model, _ = active
        aliases = model.meta['aliases'] or {t: [t.replace('_', ' ')] for t in model.topics}
        text = messages[-1]['content'].strip()
        if picture_follow_up(messages) or (is_edit(text) and not new_picture_request(text) and len(messages) >= 3
                                           and picture_reply(messages[-2])):
            # Replay the chain of picture requests and edits that led to the last picture.
            chain = []
            for i in range(len(messages) - 2, 0, -2):
                if not (picture_reply(messages[i]) and messages[i - 1]['role'] == 'user'):
                    break
                chain.append(messages[i - 1]['content'])
                if route_request(messages[i - 1]['content']) == 'image' and not is_edit(messages[i - 1]['content']):
                    break
            chain.reverse()
            if chain:
                try:
                    scene = parse(chain[0], aliases, model.topics, seed=0)
                except ValueError:
                    scene = None
                if scene is not None:
                    for step in chain[1:]:
                        try:
                            scene = edit(scene, step, aliases, model.topics)[0]
                        except ValueError:
                            pass
                    return edit(scene, text, aliases, model.topics, seed)
        try:
            return parse(text, aliases, model.topics, seed), None
        except ValueError as error:
            if type(error).__name__ == 'SceneError':
                raise
            return None

    def scene_images(self, scene, change, n, seed):
        import numpy as np
        import torch
        from PIL import Image
        from cael_image.draw import draw
        from cael_image.scene import plausibility, render, simple, summary
        model, config = self.hybrid()
        settings = config.get('settings', {})
        reasons = [o['why'] for o in scene['objects'] if o['why']]
        if simple(scene):
            obj = scene['objects'][0]
            request = dict(subject=obj['topic'], colour=obj['colour'], count=obj['count'], style=scene['style'],
                           background=scene['background'], notes=list(scene['notes']))
            images, info = draw(model, request, n=n, seed=seed, settings=settings, clean_background=False)
            info['subject'] = summary(scene)
            if obj['colour'] or obj['count'] > 1 or scene['background'] not in (None, 'plain'):
                info['notes'].append('Changing colour, number or background is experimental and may look rough.')
        else:
            images, info = render(model, scene, n=n, seed=seed, settings=settings)
            if len(scene['objects']) > 1:
                info['notes'] = info['notes'] + ['Pictures with several objects are composed from separate cut-outs and may look rough.']
        info['notes'] = list(dict.fromkeys(reasons + plausibility(scene) + info['notes']))
        info['change'] = change
        size = config.get('display_size', 128)
        shown = np.stack([np.asarray(Image.fromarray(im).resize((size, size), Image.Resampling.LANCZOS)) for im in images])
        info.update(seed=seed, scene=scene, limitation=(f'{model.size}x{model.size} hybrid image: PCA layout plus patch synthesis from Stable '
                    'Diffusion 1.5 training renders (CreativeML OpenRAIL-M). No neural network runs here. The request is read into '
                    'objects, colours, sizes and placements; layouts follow your placements and real-world sizes.'))
        return torch.from_numpy(shown), info

    def hybrid_topic(self, text):
        request = self.hybrid_request(text)
        return request['subject'] if request else None

    def hybrid_images(self, text, n, seed):
        import numpy as np
        import torch
        from PIL import Image
        from cael_image.draw import draw
        model, config = self.hybrid()
        request = self.hybrid_request(text)
        # A plain request keeps the picture as synthesised; colour/count/scene edits need a cut-out.
        images, info = draw(model, request, n=n, seed=seed, settings=config.get('settings', {}), clean_background=False)
        size = config.get('display_size', 128)
        shown = np.stack([np.asarray(Image.fromarray(im).resize((size, size), Image.Resampling.LANCZOS)) for im in images])
        edited = bool(request['colour'] or request['count'] > 1 or request['background'] not in (None, 'plain'))
        if edited:
            info['notes'].append('Changing colour, number or background is experimental and may look rough.')
        info.update(seed=seed, limitation=(f'{model.size}x{model.size} hybrid image: PCA layout plus patch synthesis from Stable '
                    'Diffusion 1.5 training renders (CreativeML OpenRAIL-M). No neural network runs here. Each picture combines '
                    'patches from a few training images; see sources for the largest single-source share.'))
        return torch.from_numpy(shown), info

    def image_reply(self, text, n, seed, messages=None):
        import torch
        from PIL import Image
        from cael_image.general_appearance import GeneralAppearance
        torch.set_num_threads(4)
        if self._image is None:
            checkpoint = torch.load(self.root / 'image' / 'model.pt', map_location='cpu', weights_only=True)
            self._portrait_guard_references = checkpoint['guard_references']
            fallback = GeneralAppearance(checkpoint)
            overrides = ROOT / 'research' / 'active_models.json'
            if overrides.is_file():
                configuration = json.loads(overrides.read_text(encoding='utf-8'))
                if configuration.get('general_image'):
                    selected = Path(configuration['general_image']['path'])
                    if digest(selected) != configuration['general_image']['sha256']:
                        raise ValueError('Active image model checksum changed')
                    checkpoint = torch.load(selected, map_location='cpu', weights_only=True)
                    self._image = GeneralAppearance(checkpoint, fallback=fallback,
                                                    enabled_subjects=configuration['general_image'].get('enabled_subjects'))
            if self._image is None:
                self._image = fallback
        # The main (hybrid) model draws people better than the older portrait models; they are only a fallback.
        hybrid_people = bool(self.hybrid()) and {'woman', 'man'} <= set(self.hybrid()[0].topics)
        portrait = bool(re.search(r'\bportrait\b|head.and.shoulders', text, re.I)) and not re.search(r'\b(man|men|male|boy)\b', text, re.I) \
            and not hybrid_people
        explicit_portrait = bool(re.search(r'\bportrait\b|head.and.shoulders', text, re.I)) and not hybrid_people
        portrait_subject = 'man' if re.search(r'\b(man|men|male)\b', text, re.I) else 'woman'
        portrait_override = None
        overrides = ROOT / 'research' / 'active_models.json'
        if explicit_portrait and overrides.is_file():
            portrait_override = json.loads(overrides.read_text(encoding='utf-8')).get('portrait_image')
        try:
            if portrait_override and portrait_subject in portrait_override.get('enabled_subjects', []):
                if self._portrait_synthetic is None:
                    selected = Path(portrait_override['path'])
                    if digest(selected) != portrait_override['sha256']:
                        raise ValueError('Active portrait model checksum changed')
                    checkpoint = torch.load(selected, map_location='cpu', weights_only=True)
                    if not set(checkpoint['priors']) <= {'woman', 'man'} or checkpoint.get('image_size') not in (128, 256):
                        raise ValueError('Unsupported focused portrait model')
                    self._portrait_synthetic = GeneralAppearance(checkpoint)
                images, info = self._portrait_synthetic.generate(portrait_subject, n=n, seed=seed)
                info['subject'] = 'adult ' + portrait_subject + ' portrait'
            elif portrait:
                from cael_image.portrait_deformation import DeformationPrior
                from cael_image.portrait_appearance import sample_guarded_appearance
                if self._portrait is None:
                    self._portrait = torch.load(self.root / 'portrait' / 'model.pt', map_location='cpu', weights_only=True)
                settings = self._portrait['settings']
                prior = DeformationPrior(self._portrait['prior'], warp_strength=settings['warp_strength'])
                images, checks = sample_guarded_appearance(prior, n, seed, self._portrait_guard_references,
                                                          variation=settings['variation'], sharpen=settings['sharpen'])
                info = dict(subject='adult woman portrait', seed=seed, checks=checks,
                            limitation='Unconditional 64x64 portraits of adult women; caption attributes are not learned controls.',
                            guard_limit=self._portrait['guard_limit'])
            elif (picture := self.picture_scene(messages or [dict(role='user', content=text)], seed)) is not None:
                images, info = self.scene_images(*picture, n, seed)
            else:
                from cael_image.general_curriculum import curriculum
                from cael_image.general_appearance import resolve_subject
                known_aliases = {key: list(value[1]) for key, value in curriculum('expanded').items()}
                known_aliases['woman'] = [word for word in known_aliases['woman'] if word not in ('person', 'people', 'portrait')]
                intended = resolve_subject(text, known_aliases, seed)
                if intended not in self._image.checkpoint['priors']:
                    raise ValueError(f'The {intended.replace("_", " ")} category has not finished training in the active image model')
                images, info = self._image.generate(text, n=n, seed=seed)
        except ValueError as exc:
            available = self.hybrid()[0].topics if self.hybrid() else self._image.checkpoint['priors']
            return dict(route='image/unsupported', response=str(exc) + '. Available subjects: ' + ', '.join(t.replace('_', ' ') for t in available), paths=[])
        folder = self.output_root / ('image_' + secrets.token_hex(8))
        folder.mkdir(parents=True, exist_ok=False)
        paths = []
        for i, pixels in enumerate(images.numpy()):
            path = folder / f'image_{i:02d}_{pixels.shape[0]}.png'
            Image.fromarray(pixels).save(path)
            paths.append(str(path))
        grid = folder / 'grid.png'
        cell_size = max(128, images.shape[1])
        canvas = Image.new('RGB', (cell_size * n, cell_size))
        for i, pixels in enumerate(images.numpy()):
            canvas.paste(Image.fromarray(pixels).resize((cell_size, cell_size), Image.Resampling.NEAREST), (cell_size * i, 0))
        canvas.save(grid)
        (folder / 'generation.json').write_text(json.dumps(info, indent=2), encoding='utf-8')
        notes = (' ' + ' '.join(info['notes'])) if info.get('notes') else ''
        if info.get('change'):
            notes = ' ' + info['change'] + notes
        return dict(route='image/generated', response=f'Created {n} small images of {info["subject"]}.' + notes,
                    paths=paths, grid=str(grid), seed=seed, details=info['limitation'], tool=info)
