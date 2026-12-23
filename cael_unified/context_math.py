"""Exact calculations for quantities embedded in factual questions."""

from fractions import Fraction
import os
import re

from .reasoner import factors


_INT = r'-?\d{1,7}'
_NUM = r'(?:\d{1,7}(?:\.\d{1,5})?|one|two|three|four|five|six|seven|eight|nine|ten)'
_SMALL = dict(zip('one two three four five six seven eight nine ten'.split(), range(1, 11)))
_LENGTH = r'(?:mm|cm|km|m|milli(?:metres?|meters?)|centi(?:metres?|meters?)|kilo(?:metres?|meters?)|metres?|meters?)'
_IN_METRES = {'mm': Fraction(1, 1000), 'cm': Fraction(1, 100), 'm': Fraction(1), 'km': Fraction(1000)}
_SCREW = r'(?:lead[ -])?screw'
_STARTS = r'(?P<starts>single|double|triple|multi|' + _NUM + r')[- ]start\s+'
_TURNS = r'(?:full\s+)?(?:turns?|revolutions?|rotations?)'
_SCALE_NUM = r'(?:\d{1,3}(?:,\d{3}){1,2}|\d{1,8})'

_PRIME_INTERVAL = re.compile(
    r'(?P<ask>which|what|list|find|name|give(?: me)?|is there) '
    r'(?:(?:the|all|any|a) )?primes?(?: numbers?)?'
    r'(?: (?:is|are|lie|lies|fall|falls))? (?P<strict>strictly )?between '
    rf'(?P<left>{_INT}) and (?P<right>{_INT})(?: (?P<inclusive>inclusive))?'
)
_SCREW_QUESTION = re.compile(
    r'(?P<facts>.+?)[.?!,]\s+'
    rf'(?:how far(?: (?:in\s+)?(?P<output>{_LENGTH}))? (?:does|will) '
    rf'(?:it|(?:the|my|a) {_SCREW}) (?:advance|move|travel)|what distance (?:does|will) '
    rf'(?:it|(?:the|my|a) {_SCREW}) (?:advance|move|travel)) '
    rf'(?:in|after|over|for) (?P<revolutions>{_NUM}) {_TURNS}'
)
_LEAD_FACT = re.compile(
    rf'(?:(?:a|the|my) )?(?:{_STARTS})?{_SCREW} (?:advances|moves|travels) '
    rf'(?P<lead>{_NUM}) ?(?P<unit>{_LENGTH}) per (?:turn|revolution|rotation)'
)
_PITCH_FACT = re.compile(
    rf'(?:for (?:a|an|the) (?:{_STARTS})?{_SCREW}, (?:the )?pitch is|'
    rf'(?:(?:a|an|the|my) )?(?:{_STARTS.replace("(?P<starts>", "(?P<other_starts>")})?{_SCREW} '
    rf'(?:has (?:(?:a|the) )?pitch of|with (?:a )?pitch of)) '
    rf'(?P<pitch>{_NUM}) ?(?P<unit>{_LENGTH})'
    r'(?P<missing>,? but i (?:don\x27t|do not) know (?:how many starts it has|the number of starts))?'
)
_MAP = r'(?:(?:printed|paper|floor|road|city|classroom|topographic|trail|street) )?(?:map|drawing|sketch|plan)'
_ROUTE = r'(?:path|line|route|road|trail|distance|length|track|segment|walk|wall|footpath)'
_RATIO = rf'1\s*:\s*(?P<ratio>{_SCALE_NUM})'
_GROUND = r'(?:on the ground|in (?:real life|reality))'
_ON_MAP = rf'(?:on (?:the|a|this) {_MAP}|on paper)'
_AMOUNT = rf'(?P<amount>{_NUM}) ?(?P<unit>{_LENGTH})'
_ROUTE_LENGTH = rf'(?:(?:(?:a|the|this) {_ROUTE}|it|that) (?:is|measures) )?{_AMOUNT}(?: long)?'
_SCALE_FACT = re.compile(
    rf'(?:(?:a|the|this) {_MAP} (?:uses|has) (?:a )?scale of|'
    rf'(?:(?:its|the|map) )?scale (?:is|of)|(?:a|the|this) {_MAP} (?:is )?(?:drawn )?at(?: a scale of)?) {_RATIO}'
)
_SCALED_MAP_LENGTH = re.compile(rf'on (?:a|the|this) {_RATIO}(?: scale)? {_MAP}, {_ROUTE_LENGTH}')
_MAP_LENGTH = re.compile(rf'{_ROUTE_LENGTH} {_ON_MAP}')
_MAP_LENGTH_FIRST = re.compile(rf'(?:{_ON_MAP}|on it),? {_ROUTE_LENGTH}')
_DRAWN_LENGTH = re.compile(rf'(?:a|the|this|my|our) {_MAP} (?:shows|has) (?:(?:a|an) )?{_AMOUNT} {_ROUTE}')
_GROUND_LENGTH = re.compile(rf'{_ROUTE_LENGTH} {_GROUND}')
_SCALE_COMMA = re.compile(rf'at (?:a|the) (?:(?:map|drawing|sketch|plan) )?scale of {_RATIO}, (?P<ask>.+)')
_UNSTATED_SCALE = re.compile(
    rf"(?:(?:it|(?:the|this) {_MAP}) (?:doesn't|does not) (?:show|give|state|list|include) (?:a|the) scale|"
    r"i (?:don't|do not) (?:know|have) (?:the|a) (?:(?:map|drawing|sketch|plan) )?scale|"
    r"(?:a|the) scale (?:isn't|is not) (?:given|stated|provided))"
)
_GROUND_ASK = re.compile(
    rf'how far is (?:that|it) in (?P<far>{_LENGTH})(?: {_GROUND})?'
    rf'|(?:how many|what distance in) (?P<many>{_LENGTH}) (?:does (?:it|that|the {_ROUTE}) represent|'
    rf'is (?:it|that|the {_ROUTE}) {_GROUND})(?: {_GROUND})?'
    rf'|what is the (?:real|actual|ground) (?:distance|length) in (?P<real>{_LENGTH})'
)
_INLINE_GROUND_ASK = re.compile(
    rf'(?:how many|what (?:real |actual )?(?:distance|length) in) (?P<answer_unit>{_LENGTH}) '
    rf'does {_ROUTE_LENGTH} {_ON_MAP} represent(?: {_GROUND})?'
)
_MAP_ASK = re.compile(
    rf'how many (?P<unit>{_LENGTH}) long (?:is|would) (?:it|(?:its|the) {_ROUTE})(?: be)? '
    rf'(?:{_ON_MAP}|on (?:a|the|this) {_RATIO}(?: scale)? {_MAP})'
)


def _number(text):
    return Fraction(_SMALL[text] if text in _SMALL else text)


def _unit(text):
    if text in _IN_METRES:
        return text
    if text.startswith('kilo'):
        return 'km'
    return {'milli': 'mm', 'centi': 'cm'}.get(text[:5], 'm')


def _exact(value):
    """Format a terminating rational as a decimal without a floating-point round trip."""
    rest = value.denominator
    twos = fives = 0
    while rest % 2 == 0:
        twos += 1
        rest //= 2
    while rest % 5 == 0:
        fives += 1
        rest //= 5
    if rest != 1:
        return str(value)
    precision = max(twos, fives)
    integer = abs(value.numerator) * (10 ** precision) // value.denominator
    sign = '-' if value < 0 else ''
    if precision == 0:
        return f'{sign}{integer}'
    whole, fraction = divmod(integer, 10 ** precision)
    return f'{sign}{whole}.{fraction:0{precision}d}'


def _reply(text, kind):
    return {'response': text, 'route': 'chat/question-math-' + kind, 'kind': kind}


def _primes(text):
    match = _PRIME_INTERVAL.fullmatch(text)
    if not match:
        return None
    left, right = sorted((int(match['left']), int(match['right'])))
    if right - left > 500 or max(abs(left), abs(right)) > 10 ** 6:
        return None
    if match['strict'] and match['inclusive']:
        return _reply('Should the endpoints be included? “Strictly between” and “inclusive” specify different ranges.',
                      'clarify')
    low = left + (not match['inclusive'])
    high = right - (not match['inclusive'])
    values = [value for value in range(max(2, low), high + 1) if factors(value) == [value]]
    scope = 'including the endpoints' if match['inclusive'] else 'excluding the endpoints'
    if not values:
        return _reply(f'There are no prime numbers between {left} and {right}, {scope}.', 'prime-interval')
    joined = ', '.join(map(str, values))
    if match['ask'] == 'is there':
        return _reply(f'Yes. The prime numbers between {left} and {right}, {scope}, are {joined}.' if len(values) > 1
                      else f'Yes. **{joined}** is prime and lies between {left} and {right}, {scope}.', 'prime-interval')
    if len(values) == 1:
        return _reply(f'**{joined}** is the only prime between {left} and {right}, {scope}.', 'prime-interval')
    return _reply(f'The primes between {left} and {right}, {scope}, are **{joined}**.', 'prime-interval')


def _screw(text):
    ask = _SCREW_QUESTION.fullmatch(text)
    if not ask:
        return None
    rate = _LEAD_FACT.fullmatch(ask['facts'])
    pitch = _PITCH_FACT.fullmatch(ask['facts']) if rate is None else None
    if rate is None and pitch is None:
        return None
    span = _number(ask['revolutions'])
    unit = _unit((rate or pitch)['unit'])
    out = _unit(ask['output']) if ask['output'] else unit
    if rate:
        lead = _number(rate['lead'])
        if lead <= 0:
            return None
        working = f'{_exact(lead)} {unit} per turn × {_exact(span)} turns'
    else:
        start_word = pitch['starts'] or pitch['other_starts']
        amount = _number(pitch['pitch'])
        if amount <= 0:
            return None
        if start_word in (None, 'multi') or pitch['missing']:
            return _reply(f'How many starts does the screw have? It moves {_exact(amount)} {unit} × '
                          'the number of starts per turn, so pitch and turns alone do not determine the travel.',
                          'clarify')
        starts = {'single': 1, 'double': 2, 'triple': 3}.get(start_word)
        if starts is None:
            starts = _number(start_word)
        if starts < 1 or starts > 32 or int(starts) != starts:
            return None
        lead = amount * starts
        working = f'{_exact(amount)} {unit} pitch × {int(starts)} {"start" if starts == 1 else "starts"} × {_exact(span)} turns'
    result = lead * span * _IN_METRES[unit] / _IN_METRES[out]
    return _reply(f'**{_exact(result)} {out}**. Working: {working}.', 'screw-travel')


def _map(text):
    if not re.search(rf'\b{_MAP}\b', text):
        return None
    *facts, question = re.split(r'[.!?;]\s+', text)
    leading_scale = _SCALE_COMMA.fullmatch(question)
    if leading_scale:
        question = leading_scale['ask']
    question, _, condition = question.partition(' if ')
    ground = _GROUND_ASK.fullmatch(question)
    inline = _INLINE_GROUND_ASK.fullmatch(question) if ground is None else None
    printed = _MAP_ASK.fullmatch(question) if ground is None and inline is None else None
    if ground is None and inline is None and printed is None:
        return None
    ratio_text = printed['ratio'] if printed else None
    multiple_scales = False
    if leading_scale:
        if ratio_text is not None:
            return None
        ratio_text = leading_scale['ratio']
    length = inline
    on_ground = False
    missing_scale = False
    for fact in facts:
        scale = _SCALE_FACT.fullmatch(fact)
        if scale:
            if ratio_text is not None:
                multiple_scales |= ratio_text.replace(',', '') != scale['ratio'].replace(',', '')
            else:
                ratio_text = scale['ratio']
            continue
        if _UNSTATED_SCALE.fullmatch(fact):
            missing_scale = True
            continue
        if length is not None:
            return None
        if printed:
            length = _GROUND_LENGTH.fullmatch(fact)
        else:
            scaled = _SCALED_MAP_LENGTH.fullmatch(fact) if ratio_text is None else None
            if scaled:
                ratio_text = scaled['ratio']
            length = (scaled or _MAP_LENGTH.fullmatch(fact) or _MAP_LENGTH_FIRST.fullmatch(fact)
                      or _DRAWN_LENGTH.fullmatch(fact))
            if length is None and ground:
                length = _GROUND_LENGTH.fullmatch(fact)
                on_ground = length is not None
        if length is None:
            return None
    if length is None:
        return None
    if condition:
        return _reply('How does that condition change the length you want? I can convert the full measurement, '
                      'or use the part of the route you specify.', 'clarify')
    amount = _number(length['amount'])
    if amount <= 0:
        return None
    unit = _unit(length['unit'])
    if on_ground:
        target = _unit(ground['far'] or ground['many'] or ground['real'])
        result = amount * _IN_METRES[unit] / _IN_METRES[target]
        return _reply(f'**{_exact(result)} {target}**. The ground measurement is already {_exact(amount)} {unit}.',
                      'map-scale')
    if multiple_scales:
        return _reply('Which scale applies to the line you measured? Use the scale from the same map or drawing.',
                      'clarify')
    if missing_scale and ratio_text is not None:
        return _reply('Is that ratio the scale of this drawing? The prompt also says the scale is unavailable.',
                      'clarify')
    if ratio_text is None:
        return _reply('What scale does the map or drawing use? I need that to convert between the two distances.',
                      'clarify')
    ratio = int(ratio_text.replace(',', ''))
    if not 1 <= ratio <= 10 ** 8:
        return None
    if ground or inline:
        target = _unit(inline['answer_unit'] if inline else ground['far'] or ground['many'] or ground['real'])
        actual = amount * ratio
        result = actual * _IN_METRES[unit] / _IN_METRES[target]
        working = f'{_exact(amount)} {unit} × {ratio:,} = {_exact(actual)} {unit} on the ground'
    else:
        target = _unit(printed['unit'])
        converted = amount * _IN_METRES[unit] / _IN_METRES[target]
        result = converted / ratio
        working = f'{_exact(converted)} {target} on the ground ÷ {ratio:,}'
    return _reply(f'**{_exact(result)} {target}**. Working: {working}.', 'map-scale')


def reply(text, messages=None):
    if os.environ.get('CAEL_CONTEXT_MATH', '1') == '0' or len(text) > 480:
        return None
    simple = ' '.join(text.lower().replace('’', "'").replace('–', '-').split()).rstrip('.?!')
    simple = re.sub(r'^(?:please |can you |could you )', '', simple)
    if not re.search(r'\d', simple):
        return None
    return _primes(simple) or _screw(simple) or _map(simple)
