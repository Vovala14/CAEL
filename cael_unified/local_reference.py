"""Retrieve a short, attributed passage from the optional offline reference index."""

from collections import Counter
from functools import lru_cache
import json
import math
import os
from pathlib import Path
import re
from urllib.parse import quote

from . import topic_cards, understand


DEFAULT_INDEX = (Path(__file__).resolve().parents[2] / 'CAEL_data_raw'
                 / 'derived_cael' / 'reference_passages_v1.json')
SITES = {
    'simplewiki': ('https://simple.wikipedia.org', 'Simple English Wikipedia'),
    'wikibooks': ('https://en.wikibooks.org', 'English Wikibooks'),
}
LICENCE_URL = 'https://creativecommons.org/licenses/by-sa/4.0/'
_ASK = re.compile(r'^(?:why|what|which|where|when|who|how|do|does|can|could|is|are|explain|describe|define)\b', re.I)
_EXCLUDE = re.compile(
    r'\b(?:i|my|mine|we|our|ours|your|today|latest|currently|news|forecast|dosage|diagnos\w*|'
    r'prescri\w*|laws?|legal|elections?|price|cost|calculat\w*|insurance|emergency|medicin\w*|'
    r'exploit|bypass|password|credential|poison\w*|firearm\w*|weapon\w*)\b', re.I
)
_UNSAFE_PASSAGE = re.compile(
    r'(?:https?://|www\.|[`<>{}\[\]]|'
    r'\b(?:go to|click (?:on|here)|paste|type the|admin password|exploit|bypass|malware|'
    r'dosage|take (?:\d+|one|two|three) |ignore (?:the|all|these|previous)|'
    r'should (?:take|stop taking|delete|disable))\b)', re.I
)
_LOW_VALUE = re.compile(r'^(?:it|they|he|she|that|these|those|such|this|its|their)\b', re.I)
_EXPLANATION = re.compile(r'\b(?:because|causes?|produces?|prevents?|due to|allows?|therefore|so that|as a result|depends on)\b', re.I)
_RETRIEVAL_STOP = {understand.stem(word) for word in ('sits near marked moves able forms isn\'t exactly '
                   'happens happen actually really result same much one two something simply kind called').split()}


def _words(text):
    return topic_cards.stems(text) - topic_cards.GENERIC - _RETRIEVAL_STOP


@lru_cache(maxsize=2)
def _data(path):
    try:
        if Path(path).stat().st_size > 2_000_000:
            return {}
        data = json.loads(Path(path).read_text(encoding='utf-8'))
        return data['topics'] if data['schema'] == 1 and isinstance(data['topics'], dict) else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def acceptable_passage(text):
    """Reject fragments, markup and instruction-like text from an untrusted dump."""
    return (isinstance(text, str) and 45 <= len(text) <= 330
            and text[0].isupper() and text[-1] == '.'
            and not _LOW_VALUE.search(text) and not _UNSAFE_PASSAGE.search(text))


def _rank(articles, focus, wants_explanation):
    candidates = []
    counts = Counter()
    for article in articles:
        if (not isinstance(article, dict) or article.get('project') not in SITES
                or type(article.get('revision')) is not int or article['revision'] <= 0
                or not isinstance(article.get('title'), str)
                or re.search(r'[\[\]<>`\r\n]', article['title'])
                or not isinstance(article.get('passages'), list)):
            continue
        for passage in article['passages'][:80]:
            if not isinstance(passage, dict):
                continue
            text = passage.get('text')
            if (not acceptable_passage(text) or type(passage.get('line')) is not int
                    or passage['line'] < 1):
                continue
            words = _words(text)
            candidates.append((article, passage, words))
            counts.update(words)
    total = len(candidates)
    for article, passage, words in candidates:
        shared = focus & words
        if len(shared) < 2:
            continue
        # Terms shared by fewer passages are more useful for choosing one.
        rank = sum(math.log(1 + (total + 1) / (counts[word] + 1)) for word in shared)
        if wants_explanation and _EXPLANATION.search(passage['text']):
            rank += 0.75
        yield rank, shared, article, passage


def answer(topic, question):
    if os.environ.get('CAEL_LOCAL_PASSAGES', '1') == '0' or len(question) > 300:
        return None
    if not _ASK.match(question.strip()) or _EXCLUDE.search(question):
        return None
    path = os.environ.get('CAEL_LOCAL_REFERENCE_INDEX') or str(DEFAULT_INDEX)
    articles = _data(path).get(topic.id, ())
    if not isinstance(articles, list) or not articles:
        return None
    focus = _words(question) - _words(topic.topic)
    wants_explanation = bool(re.match(r'^\s*(?:why|how)\b', question, re.I))
    ranked = sorted(_rank(articles, focus, wants_explanation),
                    key=lambda item: (-item[0], item[2]['revision'], item[3]['line']))
    if not ranked or ranked[0][0] < 2.1:
        return None
    _, shared, article, passage = ranked[0]
    if wants_explanation and not _EXPLANATION.search(passage['text']) and len(shared) < 3:
        return None
    site, name = SITES[article['project']]
    title = article['title']
    url = f"{site}/wiki/{quote(title.replace(' ', '_'), safe='/:()')}?oldid={article['revision']}"
    source = {'title': title, 'url': url, 'attribution': f'{name} contributors',
              'licence': 'CC BY-SA 4.0', 'licence_url': LICENCE_URL,
              'revision': article['revision'], 'dump_text_line': passage['line']}
    return {
        'response': f"{passage['text']}\n\nSource: [{title}]({url})",
        'route': 'chat/local-reference',
        'details': f"Local {name} dump, revision {article['revision']}, article text line {passage['line']}. "
                   f"Credit: {source['attribution']}. CC BY-SA 4.0.",
        'sources': [source],
    }
