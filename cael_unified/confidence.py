"""Confidence labels on every chat answer (0.4.6): how the answer was reached, not how it sounds.

- verified: an exact computation or a checked rule produced it (arithmetic, a word problem solved from its stated
  facts, a story read into a world state, a chess move from search, a grid rule that reproduces every demonstration);
- sourced: taken from a web page or document that is cited with the answer;
- inferred: an authored pattern, template, plan, story or retrieved reply that fits the message, without a check;
- guessed: a loose fallback reply (the message was not really understood);
- not answered: CAEL declined, asked to clarify, or said it cannot do this reliably.
"""
import re

NOT_ANSWERED = re.compile(r'(?:unsupported|clarify|unsure|last-resort|cannot|not-found|web-none|evidence-missing|'
                          r'-refus|unavailable|-error|view-unknown|no-op|undefined|-unknown$)')
VERIFIED = re.compile(r'^chat/(?:calc|solve|reason-convert|question-math|math|competition|reasoning|world|grid-induction|chess-(?:move|hint|undo|'
                      r'board|start|analy|review|best|rank)|sudoku|automaton|interval|temporal|count|rules|induced|unit|'
                      r'followup-premise-reuse|followup-math|python-run|code-tested|schedule|syllogism|logic|astro-orbit)')
HELPER = re.compile(r'^helper/(?:arithmetic|quantity|equation|rates|conversion|semantic-quantities|quantity-graph|'
                    r'quantity-conversion|natural-quantity|groups|checked)')
RECALL = re.compile(r'^chat/(?:native-arith|memory-recall(?!-unknown)|memory-situation|memory-pronoun|recall)')
SOURCED = re.compile(r'^chat/(?:web|news|factual|wiki|search|astro-lookup)')
GUESSED = re.compile(r'^chat/(?:local-|core-open|smalltalk-guess|memory-talk-noted)')


def label(answer):
    """'verified', 'sourced', 'inferred', 'guessed' or 'not answered' for a reply dict."""
    route = str(answer.get('route') or '')
    if NOT_ANSWERED.search(route):
        return 'not answered'
    if VERIFIED.match(route) or HELPER.match(route) or RECALL.match(route):
        return 'verified'
    if SOURCED.match(route) or (answer.get('sources') and not route.startswith('chat/story')):
        return 'sourced'
    if GUESSED.match(route):
        return 'guessed'
    if not route.startswith('chat/'):
        details = str(answer.get('details') or '') + str(answer.get('verification') or '')
        return 'verified' if re.search(r'(?i)\b(?:checked|replayed|exact|verified)\b', details) else 'inferred'
    return 'inferred'


def attach(answer):
    if isinstance(answer, dict) and 'response' in answer and 'confidence_label' not in answer:
        answer = dict(answer, confidence_label=label(answer))
    return answer
