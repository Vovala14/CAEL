"""Source-grounded extraction, explicit conflict/coverage; no neural synthesis.

Agreement is evidence support, not proof. Snippets and duplicate publisher/text
are never independent confirmation. Read pages remain untrusted source data.
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime,timezone
from datetime import date
import json,os,re,time
from urllib.parse import urlparse,urldefrag
from . import web_fetch

PRIVATE=re.compile(r'(?i)\b(?:my|mine|myself|our|ours|password|api[ _-]?key|access token|client secret)\b|[\w.+-]+@[\w.-]+\.[a-z]{2,}|[A-Z]:\\|(?:^|\s)/(?:home|users|etc)/')
WIKI=('wikipedia.org','wikidata.org','wikimedia.org','grokipedia.com')
INSTRUCTION=re.compile(r'(?i)^(?:ignore (?:all|previous|the)|system prompt|assistant:|you must now|send (?:the |your )?(?:password|token))')
def publisher(url):
    host=(urlparse(url).hostname or '').casefold().removeprefix('www.');parts=host.split('.')
    if len(parts)<2:return host
    suffix='.'.join(parts[-2:]);second={'co.uk','org.uk','ac.uk','gov.uk','com.au','org.au','co.nz','co.jp','co.il','org.il','gov.il','com.br'}
    return '.'.join(parts[-3:]) if suffix in second and len(parts)>2 else suffix
def excluded(url):
    host=(urlparse(url).hostname or '').casefold()
    return any(host==site or host.endswith('.'+site) for site in WIKI)

def relation_present(question,sentence,ws):
    definition=re.fullmatch(r'(?i)\s*what (?:is|are) (?:a |an |the )?([\w -]+?)\??\s*',question)
    if definition:
        subject = re.escape(definition[1])
        return bool(re.match(r'(?i)^(?:a |an |the )?'+subject+r'\s+(?:is|are)\b',sentence) or
                    re.match(r'(?i)^what (?:is|are) the\b',question) and
                    re.match(r'(?i)^[\w -]{1,80}\s+(?:is|are)\s+(?:a |an |the )?'+subject+r'(?:\b|[.!])',sentence))
    if ws.says_asked(question,sentence):return True
    # Bounded creator paraphrase: an explicitly attributed implementation is
    # relevant to "who created". This does not equate all design/author roles.
    return bool(re.match(r'(?i)^who created\b',question) and
                re.search(r'(?i)\bimplementation was (?:started|begun)\b.{0,60}\bby\s+[A-Z]',sentence))
def public_query(text):
    text=re.sub(r'(?i)^\s*(?:please\s+)?(?:(?:can|could|would) you\s+)?(?:search(?: the web| online)? for|look up|find out|check online(?: whether)?|google)\s+','',text).strip()
    if not text or len(text) > 320 or PRIVATE.search(text) or '```' in text:
        return None
    if re.search(r'(?i)\b(?:confidential|private|credentials?|secret|account number|auth token)\b|[\r\n]', text):
        return None
    return text

AUTHORITY = re.compile(r'(?i)^according to\s+([a-z0-9](?:[a-z0-9.-]*[a-z0-9])?\.[a-z]{2,})\s*,\s*')
VERSION = re.compile(r'(?i)\b(?:v(?:ersion)?\s*)?(\d+\.\d+(?:\.\d+){0,2})\b')
DATE = re.compile(r'\b(?:19|20)\d{2}-\d{2}-\d{2}\b')
UNIT = re.compile(r'(?i)\bin\s+(kilomet(?:er|re)s|met(?:er|re)s|miles|seconds|minutes|hours|kilograms|grams|percent)\b')


@dataclass(frozen=True)
class Lookup:
    question: str
    entity: str
    field: str
    authority: str | None
    qualifiers: tuple[str, ...]
    unit: str | None

    @classmethod
    def read(cls, text, ws):
        question = public_query(text)
        if not question:
            return None
        authority = AUTHORITY.match(question)
        question = question[authority.end():] if authority else question
        if not question:
            return None
        dates = list(DATE.findall(question))
        # A named year qualifies non-date questions; requested release years are answer fields.
        field = ws.kind_of(question)
        if re.search(r'(?i)\b(?:release date|date of release|when (?:was|did)\b.*\brelease[d]?)\b', question):
            field = 'release'
        if field not in ('year', 'release') and not dates:
            dates = re.findall(r'(?i)\b(?:in|during|as of|for)\s+((?:19|20)\d{2})\b', question)
        qualifiers = tuple(dict.fromkeys([*VERSION.findall(question), *dates]))
        unit = UNIT.search(question)
        entity = ws.subject_of(question)
        return cls(question, entity, field, authority[1].casefold() if authority else None, qualifiers,
                   unit[1].casefold() if unit else None)

    def allows(self, url):
        host = (urlparse(url).hostname or '').casefold().rstrip('.')
        return not self.authority or host == self.authority or host.endswith('.' + self.authority)

    def measurements(self, sentence):
        if not self.unit:
            return []
        spelling = self.unit.removesuffix('s')
        spelling = re.escape(spelling).replace('meter', 'met(?:er|re)').replace('metre', 'met(?:er|re)')
        return re.findall(rf'(?i)(?<![\w.])(\d[\d.,]*\s*{spelling}s?)\b', sentence)

    def supports(self, sentence):
        if not all(re.search(rf'(?<![\d.]){re.escape(value)}(?!\w|\.\d|[-+](?:rc|alpha|beta|pre)\d*)', sentence)
                   for value in self.qualifiers):
            return False
        return not self.unit or len(self.measurements(sentence)) == 1


_URL = re.compile(r'https?://[^\s<>"\']+', re.I)
_PUBLIC_ASK = re.compile(r'(?i)^(?:what|when|where|who|which|how|in what year)\b')
_SOURCE = re.compile(r'(?i)\s+(?:according to|using|from|on)\s+([a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,})[?.!]*$')
_LOCAL = re.compile(r'(?i)\b(?:draft|rewrite|summarize|schedule a|write (?:me |a |an )|plan (?:a|my|the)|password|secret|private|confidential|token|account number)\b')
_DIMENSIONS = {
    'length': r'length|long|spans?|stretches|end to end|from shore to shore',
    'height': r'height|high|tall',
    'width': r'width|wide',
    'depth': r'depth|deep',
}
_MONTHS = 'jan feb mar apr may jun jul aug sep oct nov dec'.split()
_FULL_DATE = re.compile(r'(?i)\b(?:\d{4}-\d{2}-\d{2}|[a-z]{3,9}\.?\s+\d{1,2},?\s+\d{4}|\d{1,2}\s+[a-z]{3,9}\.?\s+\d{4})\b')
_UNCERTAIN = re.compile(r'(?i)\b(?:planned|scheduled|proposed|expected|upcoming|will|may be|unconfirmed|beta|pre[- ]?release|alpha|release candidate|rumou?red|if|might|could|not|never)\b')


def explicit_lookup(text):
    """Route only a scoped factual request. A supplied URL is read directly."""
    question = public_query(text)
    if not question or _LOCAL.search(question):
        return None
    # An explicit lookup may supply a noun phrase rather than a WH question.
    # Keep the authority, unit and version in the existing evidence pipeline.
    commanded = question != text.strip()
    urls = _URL.findall(question)
    if urls:
        if len(urls) != 1 or not re.search(r'(?i)\b(?:source|check|verify|read|using|according to|from)\b', question):
            return None
        bare = question.replace(urls[0], ' ')
        ask = re.search(r'(?i)\b(?:what|when|where|who|which|how)\b.+', bare)
        if not ask:
            return None
        query = re.sub(r'(?i)\s+(?:from|using|according to|on|check|source)\s*[:.,?]*$', '', ask[0]).strip()
        return answer(query, force=True, source_urls=[urls[0].rstrip('.,;')])
    suffix = _SOURCE.search(question)
    if suffix:
        question = f'According to {suffix[1]}, {question[:suffix.start()]}?'
    match = AUTHORITY.match(question)
    bare = question[match.end():] if match else question
    if commanded and re.fullmatch(
        r'(?i)(?:the )?(?:release date|date of release|height|width|length|depth|year|population|creator) of [\w .()-]+[?.!]?', bare
    ):
        bare = 'What is the ' + re.sub(r'(?i)^the ', '', bare.rstrip('?.!')) + '?'
        question = (question[:match.end()] if match else '') + bare
    if not _PUBLIC_ASK.match(bare) or re.search(r'(?i)\b(?:i|me|we|you|your)\b', bare):
        return None
    if match or question != text.strip():
        return answer(question, force=True)
    return None


def date_value(text):
    """Return one unambiguous calendar date, preserving the source's spelling."""
    matches = _FULL_DATE.findall(text)
    if len(matches) != 1:
        return None
    value = matches[0]
    try:
        if '-' in value:
            date.fromisoformat(value)
        else:
            first, second, year = value.replace(',', '').replace('.', '').split()
            day, month = (first, second) if first.isdigit() else (second, first)
            date(int(year), _MONTHS.index(month[:3].casefold()) + 1, int(day))
    except ValueError:
        return None
    return value


def release_fields(lookup, readable, ws):
    """Pair a labeled field with a scoped product/version heading on the same page."""
    subject = set(ws.terms(lookup.entity))
    if not subject or not lookup.qualifiers:
        return
    for source, body in readable:
        lines = [line.strip() for line in body.splitlines() if line.strip()]
        for i, line in enumerate(lines):
            if not re.fullmatch(r'(?i)(?:release date|date of release|released on)\s*:\s*[^:]{6,32}', line):
                continue
            key = date_value(line)
            if not key:
                continue
            context = lines[max(0, i-4):i] + lines[i+1:i+2]
            headings = [h for h in context if len(h.split()) <= 12 and len(VERSION.findall(h)) == 1]
            if not headings or any(not subject <= set(ws.terms(h)) or not lookup.supports(h)
                                   or _UNCERTAIN.search(h) for h in headings):
                continue
            yield 20.0, line, source, key


def measurement_relation(lookup, sentence):
    if not lookup.unit:
        return None
    fields = [name for name, pattern in _DIMENSIONS.items()
              if re.search(rf'(?i)\b(?:{pattern})\b', lookup.question)]
    if len(fields) != 1:
        return None
    present = [name for name, pattern in _DIMENSIONS.items()
               if re.search(rf'(?i)\b(?:{pattern})\b', sentence)]
    return present == fields and not _UNCERTAIN.search(sentence)



def literal_sentences(text):
    """Original contiguous spans; no removed negation/asides or invented quote."""
    index=0
    for line in text.splitlines():
        for sentence in re.split(r'(?<=[.!?])\s+(?=[A-Z"“])',line.strip()):
            sentence=sentence.strip()
            if 5<=len(sentence.split())<=80 and sentence.endswith(('.','!')) and '\ufffd' not in sentence:
                if re.search(r'(?i)cookie|sign in|subscribe|privacy policy|all rights reserved|\|',sentence):continue
                index+=1;yield index,sentence

def excerpt(sentence,question,key,ws):
    """One original <=25-word span with entity, relation, key, qualifications.

    Omitted surrounding text is marked, never stitched into a new quotation.
    Multiple dates/negation/conditional qualifiers must remain in the span;
    otherwise abstain. This is conservative lexical extraction, not entailment.
    """
    words=list(re.finditer(r'\S+',sentence))
    if len(words)<=25:return sentence
    required=set(ws.terms(ws.subject_of(question)))|set(ws.terms(str(key or '')))
    focus=set(ws.terms(question))-set(ws.terms(ws.subject_of(question)))-ws.ANSWER_TYPES
    required|=focus & set(ws.terms(sentence))
    positions=[]
    for i,w in enumerate(words):
        if (set(ws.terms(w[0])) & required or re.search(r'(?i)\b(?:not|never|no|only|except|but|however|if|unless|allegedly|claimed|incorrect|false|before|after)\b|\b(?:1\d{3}|20\d{2})\b',w[0])):positions.append(i)
    if not positions:return None
    left=max(0,min(positions)-2);right=min(len(words),max(positions)+3)
    if right-left>25:return None
    if right-left<25:
        left=max(0,right-25);right=min(len(words),left+25)
    return ('… ' if left else '')+sentence[words[left].start():words[right-1].end()]+(' …' if right<len(words) else '')
def result(response,state,query,providers=(),records=(),**extras):
    sources=[]
    for item in records:
        if item.get('status')=='read' and item.get('quoted'):
            sources.append({'source':item['title'],'url':item['url'],'licence':'Short source excerpt; see publisher terms','licence_url':item['url'],'attribution':item['publisher']})
    return {'response':response,'route':'chat/web-evidence-'+state,'sources':sources,
      'verification':{'status':'unchecked','check':'Source passages are evidence support, not an independent proof of truth.'},
      'lookup':{'attempted':state!='disabled','status':state,'query':query,'providers':list(providers),'checked_at':datetime.now(timezone.utc).isoformat()},
      'evidence':{'state':state,'records':list(records),'not_independent_proof':True,**extras},
      'details':'Public lookup attempts and read-page coverage are recorded. Relevant complete excerpts use fixed lexical/type checks. Publisher and duplicated-text grouping limits agreement. No neural model or execution of page content.'}
def answer(text,force=False,exclude_wikipedia=False,source_urls=None):
    from . import web_search as ws
    lookup = Lookup.read(text, ws)
    if not lookup:
        return None
    question = lookup.question
    if os.environ.get('CAEL_WEB_SEARCH','1')=='0':
        return result('Web lookup is turned off in this run. I cannot check that against live sources.','disabled',question)
    exclude_wikipedia=exclude_wikipedia or bool(re.search(r'(?i)(?:not|other than|except|without|beyond)\s+(?:just\s+)?wikipedia',text))
    try:
        if source_urls:
            results=[ws.Result('User-supplied public source',url,'','supplied URL') for url in source_urls[:3] if not PRIVATE.search(url)]
            providers=['user-supplied public source; no search query']
        else:
            query = f'{question} site:{lookup.authority}' if lookup.authority else question
            results,providers=ws.search(query,force=force,exclude_wikipedia=exclude_wikipedia)
    except Exception:return result('I could not reach the search providers, so I have not verified that answer. You can give me a public source link to check.','unavailable',question)
    if exclude_wikipedia:results=[r for r in results if not excluded(r.url)]
    # Search suggestions are not evidence. Read a small diverse set of pages.
    selected=[];seen_urls=set();per_site={}
    wanted = set(ws.terms(lookup.entity))
    def relevance(hit):
        title = hit.title or ''
        return (wanted <= set(ws.terms(title)), bool(lookup.qualifiers and lookup.supports(title)),
                len(set(ws.terms(question)) & set(ws.terms(title))))
    for r in sorted(results, key=relevance, reverse=True):
        url=urldefrag(r.url)[0];site=publisher(url)
        if not site or url in seen_urls or per_site.get(site,0)>=2:continue
        if not url.startswith(('https://','http://')) or not lookup.allows(url):continue
        selected.append(r);seen_urls.add(url);per_site[site]=per_site.get(site,0)+1
        if len(selected)==4:break
    if not selected:
        return result('I did not find a usable public source for that question. I will not substitute an unrelated answer.','no_results',question,providers)
    def read_page(result):
        try:
            return ws.read_page(result.url, force=force)
        except (OSError, ValueError):
            return {'status': 'error', 'reason': 'page read failed'}

    with ThreadPoolExecutor(max_workers=4) as pool:
        pages = list(pool.map(read_page, selected))
    records=[];readable=[]
    for r,page in zip(selected,pages):
        item={'url':page.get('url',r.url),'requested_url':r.url,'title':r.title or publisher(r.url),'publisher':publisher(page.get('url',r.url)),
              'status':page.get('status','error'),'http_status':page.get('http_status'),'reason':page.get('reason'),'checked_at':page.get('fetched_at'),'text_truncated':page.get('text_truncated',False),'quoted':False}
        records.append(item)
        if not lookup.allows(item['url']):
            item.update(status='excluded', reason='redirected outside requested authority')
        if item['status']=='read' and page.get('text'):
            source=ws.Result(r.title,item['url'],r.snippet,r.provider)
            readable.append((source,page['text']))
    scored=ws.best_sentences(question,readable,web_index=True,sentence_reader=literal_sentences)
    subject=set(ws.terms(lookup.entity));kind=lookup.field;candidates=[]
    labels = list(release_fields(lookup, readable, ws)) if kind == 'release' else []
    for index, (score, sentence, r, key) in enumerate([*labels, *scored]):
        # Keep original complete wording, including negation and parenthetical
        # qualifications. Old sentence normalization is not quoted as a source.
        original=next((body for source,body in readable if source is r),'')
        if sentence not in original:continue
        # A matching page title never licenses a sidebar sentence about another
        # entity. The quote itself must name the question's complete subject.
        labeled = index < len(labels)
        if INSTRUCTION.search(sentence) or score < 1.6:
            continue
        if not labeled:
            if subject and not subject <= set(ws.terms(sentence)):
                continue
            if not lookup.supports(sentence):
                continue
            measurement = measurement_relation(lookup, sentence)
            if kind == 'release':
                if _UNCERTAIN.search(sentence) or not re.search(r'(?i)\breleased\b|\brelease date\b', sentence):
                    continue
                if len(VERSION.findall(sentence)) > 1 or len(re.findall(r'\b(?:19|20)\d\d\b', sentence)) != 1:
                    continue
                key = date_value(sentence) or ws.key_answer(sentence, 'year', ws.terms(question), question)
                if not key or ('date' in question.lower() and not date_value(sentence)):
                    continue
            elif measurement is False or (measurement is None and not relation_present(question, sentence, ws)):
                continue
            if lookup.unit and (kind == 'number' or measurement):
                key = lookup.measurements(sentence)[0]
        if kind in ('year','number','name','place') and not key:continue
        shown=excerpt(sentence,question,key,ws)
        if not shown or (not labeled and not lookup.supports(shown)):continue
        # A numeric extractor can mistake a requested version or as-of year for the answer.
        if key is not None and str(key) in lookup.qualifiers:
            continue
        norm=re.sub(r'\W+',' ',sentence.casefold()).strip()
        candidates.append({'score':score,'sentence':shown,'result':r,'key':key,'text_id':norm,'publisher':publisher(r.url),
                           'negative':bool(re.search(r"(?i)\b(?:not|never|incorrect|false|no longer)\b|n.t\b",sentence))})
    if not candidates:
        message='I found pages, but could not verify the requested fact in the source text.'
        return result(message,'insufficient',question,providers,records)
    best=candidates[0];cut=best['score']*.65
    close = candidates if kind == 'release' or lookup.unit else [c for c in candidates if c['score'] >= cut]
    # Other-key answers or a negation cannot become confirmation of the top hit.
    keys={str(c['key']).casefold() for c in close if c['key'] and not c['negative']}
    if kind == 'release':
        # A year alone neither contradicts nor independently confirms a precise date in that year.
        for key in list(keys):
            if key.isdecimal() and any(other != key and key in other for other in keys):
                keys.discard(key)
    conflict=best['negative'] or (best['key'] is not None and any(c['negative'] and c['key']==best['key'] for c in close)) or len(keys)>1
    if conflict:
        examples=[];seen=set()
        for c in close:
            marker=(c['key'],c['negative'])
            if marker in seen or any(c['result'].url==old['result'].url for old in examples):continue
            seen.add(marker);examples.append(c)
            if len(examples)==2:break
        body='The retrieved passages conflict or contain a qualification, so I cannot confirm one answer.\n\n'
        for c in examples:body+='> '+c['sentence']+'\n\n'+ws.link(c['result'])+'\n\n'
        for item in records:
            for c in examples:
                if item['url']==c['result'].url:item.update(quoted=True,excerpt=c['sentence'],key=c['key'])
        return result(body.rstrip(),'conflict',question,providers,records,answer_key=None,publishers_supporting=0)
    support=[];pubs=set();texts=set()
    for c in close:
        same=(c['key'] is not None and str(c['key']).casefold()==str(best['key']).casefold()) or (c['key'] is None and c['text_id']==best['text_id'])
        if not same or c['publisher'] in pubs or c['text_id'] in texts or c['negative']:continue
        pubs.add(c['publisher']);texts.add(c['text_id']);support.append(c)
    # An untyped lexical overlap is not semantic agreement; show one excerpt.
    if best['key'] is None:support=support[:1];pubs={c['publisher'] for c in support}
    shown=support[:2] or [best]
    for item in records:
        for c in shown:
            if item['url']==c['result'].url:item.update(quoted=True,excerpt=c['sentence'],key=c['key'])
    lead=('The pages I read support **'+str(best['key'])+'**.' if best['key'] else 'Here is a relevant passage from a page I read:')
    body=lead+'\n\n> '+best['sentence']+'\n\n'+'; '.join(ws.link(c['result']) for c in shown)
    body+= ('\n\nTwo distinct publishers support this answer; that is corroboration, not proof.' if len(pubs)>=2 else
            '\n\nThis is one source, not independent confirmation.')
    return result(body,'supported' if len(pubs)>=2 else 'single-source',question,providers,records,answer_key=best['key'],publishers_supporting=len(pubs))
