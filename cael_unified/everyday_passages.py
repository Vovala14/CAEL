"""Bounded retrieval of practical solutions from installed, attributable question/answer cards."""
from contextlib import closing
import json
import re
import sqlite3
from time import monotonic

from . import general_answer, topic_pack
from .topic_pack_rules import SCHEMA, evidence_allowed, title_allowed, restricted

_SITES = {'gardening', 'cooking', 'crafts', 'woodworking', 'lifehacks', 'bicycles', 'photography', 'photo',
          'diy', 'music', 'pets', 'homebrew', 'outdoors', 'sustainability'}
_STOP = set('properly correctly easily quickly simple simple easiest safely using someone something doing way ways '
            'good method methods advice tips please tips happen happens happening cause causes caused'.split())
_ACTIONS = {
    'remove': ('remove', 'removing', 'eliminate', 'eliminating', 'removal'),
    'prevent': ('avoid', 'avoiding', 'prevent', 'preventing', 'prevention', 'stop'),
    'clean': ('clean', 'cleaning', 'wash', 'washing'),
    'repair': ('repair', 'repairing', 'fix', 'fixing'),
    'store': ('store', 'storing', 'storage'),
    'dry': ('dry', 'drying'),
    'choose': ('choose', 'choosing', 'select', 'selecting', 'pick', 'picking'),
}
_EQUIV = {s: key for key, values in _ACTIONS.items() for s in values}
_RISK = re.compile(r'\b(?:allerg\w*|symptom\w*|medic\w*|sick|poison\w*|mold|mould|bleach|chemical\w*|fire|'
                   r'grind\w*|gas|electric\w*|wir(?:e|ing)|brake\w*|hot oil|blade\w*|asbestos|pain|dose|'
                   r'pregnan\w*|hazard\w*|batter(?:y|ies)|motor|structural|investment|toxic\w*|flammable|'
                   r'raw meat|glass shards?|live circuit|weapon\w*|firearm\w*|gun|shoot\w*|explosi\w*|ammunition|'
                   r'malware|payload|exploit\w*|pathogen\w*|virus|bacteria|infect\w*|culturing)\b', re.I)
_OPEN = re.compile(r"^(?:how (?:can|do|should|could) (?:i|we)|how to|what(?:'s| is) (?:a good|the best) way to)\b", re.I)
_CONDITION = re.compile(r"\b(?:but|if|unless|except|instead|without|only|before|after|not|no|can.t|never|why|and then|also)\b|\d", re.I)


def _terms(text):
    words = [w for w in general_answer.words(text) if w not in _STOP]
    return {general_answer.stem(_EQUIV.get(w, w)): w for w in words}


def solution(text):
    if not _OPEN.search(text) or _CONDITION.search(text) or _RISK.search(text) or restricted(text):
        return None
    query = _terms(text)
    if not 2 <= len(query) <= 8:
        return None
    weighted = {k: max(1, general_answer.idf(w)) for k, w in query.items()}
    anchors = sorted(query, key=weighted.get, reverse=True)[:2]
    def expression(stem):
        word = query[stem]
        variants = _ACTIONS.get(_EQUIV.get(word), (word,))
        return '(' + ' OR '.join('"' + w.replace('"', '') + '"' for w in variants) + ')'
    search = 'title : (' + ' AND '.join(expression(k) for k in anchors) + ')'
    best = []
    for path in topic_pack._shards():
        if not path.stem.startswith('stackexchange-'):
            continue
        try:
            with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro&immutable=1', uri=True, timeout=.1)) as db:
                db.row_factory = sqlite3.Row
                meta = dict(db.execute("SELECT name,value FROM meta WHERE name IN ('schema','state')"))
                if meta.get('schema') != json.dumps(SCHEMA) or meta.get('state') != '"complete"':
                    continue
                deadline = monotonic() + .08
                db.set_progress_handler(lambda: int(monotonic() > deadline), 1000)
                rows = db.execute(topic_pack._SELECT + ' JOIN card_titles ON c.id=card_titles.rowid '
                                  'WHERE card_titles MATCH ? ORDER BY rank LIMIT 12', (search,)).fetchall()
        except sqlite3.Error:
            continue
        for row in rows:
            info = json.loads(row['info'])
            title = row['title']
            if info.get('site') not in _SITES or not title_allowed(title) or _RISK.search(title + ' ' + row['evidence']):
                continue
            theirs = _terms(title)
            shared = query.keys() & theirs.keys()
            if not query.keys() <= theirs.keys() or _CONDITION.search(title) or re.match(r'(?i)^(?:why|is it|does|can you identify)', title):
                continue
            if len(shared) / max(1, len(theirs)) < .65:
                continue
            lines = row['evidence'].splitlines()
            if (not lines or not all(evidence_allowed(line) for line in lines)
                    or not any(general_answer.ADVICE_START.search(line) or general_answer.ADVICE_MARK.search(line) for line in lines)):
                continue
            source = topic_pack._source(row, info)
            if source and source['licence'].startswith('CC BY-SA '):
                best.append((len(theirs) - len(shared), title, ' '.join(lines), source))
    if not best:
        return None
    best.sort(key=lambda x: (x[0], x[1], x[3]['source_record']))
    extra, title, body, source = best[0]
    if any(other[0] == extra and other[1] != title for other in best[1:]):
        return None
    return dict(route='chat/everyday-procedure', response=f"{body}\n\n[{title}]({source['url']}) · {source['attribution']} · {source['licence']}",
                sources=[source], details='Procedure retrieved from a question with matching action and subject.')
