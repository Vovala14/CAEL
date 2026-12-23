"""Match paraphrases to local examples with term counts and the shipped TF-IDF/SVD space.

Every proposed answer still comes from a specific authored method, example or
fact. Topic similarity by itself is insufficient: an independent word on the
other side of the problem must agree, and competing candidates must separate.
"""
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
import json
import math
import re

import numpy as np

from . import cards, dictionary, general_answer, thinking, topic_cards, understand
from .everyday_mechanisms import MECHANISMS
from .everyday_methods import METHODS
from .topic_pack_rules import restricted


_COMMON = set('good best first things thing ways way need better help someone something get make take happens happen '
              'place lot really just very explain tell wants want find know could should would kind like see use time '
              'people person makes often today everyday also try doing when going anything difference different '
              'some any fact interesting problem sometimes matter matters usual usually share please important '
              'possible why does especially example methods ideas happen reason reasons question really how'.split())
_RISK = re.compile(r'\b(?:guns?|weapons?|shoot\w*|ammo|injur\w*|prescri\w*|pills?|medic\w*|electric\w*|gas|'
                   r'fire|chemicals?|poison\w*|m[ou]ld|pregnan\w*|disease|medical|health|mental health|money owed|'
                   r'bankrupt\w*|legal\w*|allerg\w*|brakes?|car engine|sick|batter(?:y|ies)|bruis\w*|bleed\w*|'
                   r'sudden pain|infant|cancer|surgery|toxins?|infection|explosi\w*|exploit\w*|virus|pathogen|'
                   r'culturing|suicid\w*|attack|wiring|mains)\b', re.I)
_SCOPE = re.compile(r"\b(?:not|never|no longer|rather than|except|unless|already tried|not asking|allergic|without|"
                    r"only|avoid using|i tried|i can't use|instead of|wrote|translate|according to|write me)\b", re.I)
_CAUSAL = re.compile(r'^(?:why\b|how come\b|how (?:does|do|did) (?!i\b|we\b)|explain\b)|[.!?]\s*why\b', re.I)
_MULTIWORD = re.compile(r'(?<!\\)\s|\.\+|\.\*')
_PRACTICAL = re.compile(r"\b(?:how (?:do|should|can|could) (?:i|we)|what (?:can|should|could|would) (?:i|we|you)|"
                        r"any (?:ideas|advice|tips)|how (?:to|should)|help me|keeps?|won.t|i.ve|my|our)\b", re.I)
_SAFE_AREAS = {'home','tech','social','work','study','garden','travel','craft','hobby','household','people','education'}
_WORD = re.compile(r'[a-z]{3,}')
_WORDISH = re.compile(r'[a-z][a-z-]{2,}')
_NO_REPLY = ('chat/core-open','chat/core-explain','chat/core-knowledge','chat/topic-card','chat/guard-','chat/team-last-resort',
             'chat/general','chat/talk-','chat/plus-view','chat/reader','chat/advice-schema','chat/thinking',
             'chat/support','chat/ledger-','chat/memory-talk-noted','chat/request-clarify','chat/relation-unsure',
             'chat/evidence-missing','chat/conversation-grounded-uncertain','chat/open-ended-unsure','chat/corpus')


@lru_cache(maxsize=1)
def _space():
    path = thinking.FOLDER / 'meaning.npz'
    if not path.exists():
        return None
    with np.load(path, allow_pickle=False) as data:
        vocab = json.loads(str(data['vocabulary']))
        vectors = data['terms'].astype(np.float32)
        vectors /= np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-8)
        return {w:i for i,w in enumerate(vocab)}, vectors, data['idf'].astype(np.float32)


@lru_cache(maxsize=8192)
def _terms(text):
    return tuple(dict.fromkeys(w for w in _WORDISH.findall(text.lower()) if w not in _COMMON
                               and w not in general_answer.STOP and w not in understand.STOP))


def _signature(pattern):
    # Only literal lexemes are used as statistical features; the original regex
    # remains the authority for whether a group matched exactly.
    return ' '.join(_WORD.findall(re.sub(r'\\[wbsd]', ' ', pattern).lower()))


@lru_cache(maxsize=8192)
def _forms(word):
    senses, base = dictionary.senses(word)
    forms = {understand.stem(word), understand.stem(base)}
    # The commonest sense can expand a cue; a related noun alone cannot decide the task.
    if senses:
        forms.update(understand.stem(w) for w in senses[0][3] if ' ' not in w and '_' not in w)
    else:
        # a word the dictionary lacks ("dogsitter", "barkign"): its reading's words
        try:
            from . import lexicon
            got = lexicon.reading(word)
            if got:
                forms.update(understand.stem(w) for w in got[0].split())
        except Exception:
            pass
    return frozenset(forms)


@lru_cache(maxsize=1)
def _groups():
    groups = []
    for kind, key, patterns, body in [
            *(('method',r.key,r.cues,r.action+' '+r.reason) for r in METHODS),
            *(('cause',str(i),(a,b),r+' '+ex) for i,(a,b,r,ex) in enumerate(MECHANISMS))]:
        group = []
        for pattern in patterns:
            # "Stop working" is evidence for a malfunction. "Stop" alone is
            # evidence for many unrelated goals, so keep multiword arms intact.
            words = _terms(_signature(' '.join(part for part in pattern.split('|')
                                                if not _MULTIWORD.search(part) and '(' not in part and ')' not in part)))
            group.append((re.compile(r'\b(?:'+pattern+r')\b',re.I), words,
                          frozenset().union(*(_forms(w) for w in words))))
        groups.append((kind,key,group,body))
    return groups


def _alignment(text, words, wants_cause):
    vocab, matrix, _ = _space()
    # Use the term-level similarities, since a long group of alternate nouns has
    # a poor mean vector even if one of the alternatives is an exact fit.
    rows = [(w, _forms(w), vocab.get(w)) for w in words]
    results = []
    for kind, key, groups, body in _groups():
        if wants_cause != (kind == 'cause'):
            continue
        used = set()
        scores = []
        for rx, labels, forms in groups:
            match = rx.search(text)
            literal = set(_terms(match[0])) if match else set()
            label_ids = [vocab[w] for w in labels if w in vocab]
            best = (0., '')
            for w, equivalents, idx in rows:
                if w in used:
                    continue
                if w in literal:
                    score = 1.
                elif labels and (understand.stem(w) in forms or equivalents & forms):
                    score = .92
                elif idx is not None and label_ids:
                    score = float((matrix[label_ids] @ matrix[idx]).max())
                else:
                    continue
                best = max(best, (score,w))
            if best[0] < .65:
                break
            scores.append(best[0])
            used.add(best[1])
        if len(scores) != len(groups) or 1. not in scores:
            continue
        if min(scores)<.85 and not any(word in _terms(body) for word in words if word not in used):
            continue
        score = sum(scores)/len(scores)
        if score >= .84:
            results.append((score,key,body))
    results.sort(key=lambda x:-x[0])
    if results and (len(results)==1 or results[0][0]-results[1][0]>=.045):
        return results[0]
    return None


@dataclass(frozen=True)
class Example:
    kind: str
    key: str
    question: str
    body: str
    groups: tuple = ()


def _examples():
    for row in METHODS:
        groups = tuple(re.compile(r'\b(?:'+p+r')\b', re.I) for p in row.cues)
        label = row.key.replace('-', ' ')
        yield Example('method',row.key,label+' '+row.action,row.action+' '+row.reason,groups)
        yield Example('method',row.key,' '.join(_signature(p) for p in row.cues),row.action+' '+row.reason,groups)
    for i,(left,right,reason,example) in enumerate(MECHANISMS):
        groups=tuple(re.compile(r'\b(?:'+p+r')\b', re.I) for p in (left,right))
        yield Example('cause',str(i),_signature(left)+' '+_signature(right),reason+' '+example,groups)
        yield Example('cause',str(i),reason,reason+' '+example,groups)
    for card in cards.deck():
        if card.area not in _SAFE_AREAS or card.broad or card.generic or card.fallback or card.urgent:
            continue
        answer=' '.join(card.points[:2])
        for q in card.yes:
            if not _RISK.search(q+' '+answer) and not restricted(q+' '+answer):
                yield Example('advice',card.id,q,answer)
    for t in topic_cards.topics():
        for i, fact in enumerate(t.facts):
            if not (_RISK.search(fact) or restricted(fact)) and len(_terms(fact)) >= 3:
                yield Example('fact',f'{t.id}/{i}',t.topic+' '+fact,fact)


def _vector(words, space):
    vocab, matrix, weights = space
    ids = [vocab[w] for w in words if w in vocab]
    if not ids:
        return np.zeros(matrix.shape[1],dtype=np.float32)
    value = (matrix[ids] * weights[ids,None]).sum(axis=0)
    return value / max(np.linalg.norm(value), 1e-8)


@lru_cache(maxsize=1)
def _index():
    space = _space()
    if space is None:
        return None
    entries = list(_examples())
    stems = [frozenset(understand.stem(w) for w in _terms(e.question)) for e in entries]
    freq = Counter(s for row in stems for s in row)
    rarity = {s: 1 + math.log((1+len(entries))/(1+n)) for s,n in freq.items()}
    matrix = np.stack([_vector(_terms(e.question),space) for e in entries])
    return entries, stems, rarity, matrix


def reply(text, draft):
    if (not str(draft.get('route','')).startswith(_NO_REPLY) or draft.get('sources') or draft.get('verification')
            or _RISK.search(text) or _SCOPE.search(text) or restricted(text) or len(text)>320):
        return None
    wants_cause = bool(_CAUSAL.search(text))
    if not wants_cause and not _PRACTICAL.search(text):
        return None
    words = _terms(text)
    qstems = {understand.stem(w) for w in words}
    if not 2<=len(qstems)<=22 or not (idx:=_index()):
        return None
    if grounded := _alignment(text, words, wants_cause):
        score, key, body = grounded
        return dict(response=body,route='chat/semantic-everyday',details='Distinct semantic evidence for each operation role.',
                    everyday_match=dict(kind='alignment',key=key,score=round(score,4)))
    entries, stems, rarity, matrix = idx
    raw = matrix @ _vector(words,_space())
    shortlist = np.argsort(-raw,kind='stable')[:60]
    choices = {}
    for j in shortlist:
        e=entries[j]
        if wants_cause != (e.kind in ('cause','fact')):
            continue
        overlap = qstems & stems[j]
        hits = sum(bool(group.search(text)) for group in e.groups)
        if e.groups and hits != len(e.groups):
            continue
        if e.kind in ('advice','fact') and len(overlap)<2:
            continue
        if e.kind=='advice':
            card=cards_by_id()[e.key]
            if any(rx.search(text) for rx in card.avoid):
                continue
        if e.kind=='fact' and not re.search(r'\b(?:because|so|due to|caus\w*|reflect\w*|absorb\w*|transfer\w*|when|allow\w*|which)\b',e.body,re.I):
            continue
        if raw[j]<.64 or not overlap:
            continue
        weight=sum(rarity.get(s,5) for s in overlap)
        recall=weight/max(1,sum(rarity.get(s,5) for s in qstems))
        if recall<.22 or (len(overlap)==1 and (not e.groups or raw[j]<.80)):
            continue
        precision=weight/max(1,sum(rarity.get(s,5) for s in stems[j]))
        score=float(raw[j])*.59 + recall*.24 + precision*.10 + (.07*hits/len(e.groups) if e.groups else .04)
        key=(e.kind,e.key)
        if key not in choices or score>choices[key][0]:
            choices[key]=(score,e)
    ranked=sorted(choices.values(),key=lambda x:-x[0])
    if not ranked or ranked[0][0]<.60 or (len(ranked)>1 and ranked[0][0]-ranked[1][0]<.035):
        return None
    score,e=ranked[0]
    body=e.body
    if e.kind=='advice' and cards_by_id()[e.key].branches:
        # the first check depends on a detail the person gave ("still cold" vs "not cold"), or on one they still need to give
        ps=cards.with_branch(cards_by_id()[e.key], list(cards_by_id()[e.key].points), [text])
        body=' '.join(ps[:2]+([ps[-1]] if ps[-1]==cards_by_id()[e.key].ask else []))
    return dict(response=body,route='chat/semantic-everyday',details=f'Count-vector similarity plus lexical evidence for {e.kind}/{e.key}.',
                everyday_match=dict(kind=e.kind,key=e.key,score=round(score,4)))


@lru_cache(maxsize=1)
def cards_by_id():
    return {c.id:c for c in cards.deck()}
