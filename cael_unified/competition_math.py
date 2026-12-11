"""Competition-style math (MATH dataset shapes) by exact symbolic computation (non-neural).

The problem's LaTeX is read into exact sympy expressions by a small converter (fractions, roots, powers, binomials,
factorials, pi, implicit multiplication). Then one of a set of question readers recognises what is asked:
- compute, evaluate or simplify a numeric expression;
- solve an equation, or report the sum, product, positive or largest solution;
- evaluate a function that was defined in the problem;
- remainders, units digits, divisor counts and sums, gcd, lcm, largest prime factor, base conversion.

Each reader answers only when the whole question matched its shape and the computation is exact. The answer is given
in LaTeX with the working.
"""
import re
from functools import reduce

import sympy as sp
from sympy.parsing.sympy_parser import (convert_xor, implicit_multiplication_application, parse_expr,
                                        standard_transformations)

TRANSFORMS = standard_transformations + (implicit_multiplication_application, convert_xor)
X = sp.Symbol('x')


class NotUnderstood(Exception):
    pass


# ---------------------------------------------------------------- LaTeX -> sympy
def _brace(s, i):
    """Index after the {...} group starting at s[i] == '{' (nested braces allowed)."""
    if i >= len(s) or s[i] != '{':
        raise NotUnderstood('brace')
    depth = 0
    for j in range(i, len(s)):
        if s[j] == '{':
            depth += 1
        elif s[j] == '}':
            depth -= 1
            if depth == 0:
                return j + 1
    raise NotUnderstood('unbalanced')


def _arg(s, i):
    """(argument text, index after) for a LaTeX argument: {...} or a single character/digit."""
    while i < len(s) and s[i] == ' ':
        i += 1
    if i < len(s) and s[i] == '{':
        j = _brace(s, i)
        return s[i + 1:j - 1], j
    if i < len(s):
        return s[i], i + 1
    raise NotUnderstood('missing argument')


def _matrices(s):
    """Replace \\begin{pmatrix|bmatrix|vmatrix} ... \\end{...} with Matrix([[...]]) (vmatrix: its determinant)."""
    pat = re.compile(r'\\begin\{([pbv]matrix)\}(.*?)\\end\{\1\}', re.S)
    def conv(m):
        rows = [r for r in re.split(r'\\\\', m.group(2)) if r.strip()]
        cells = [[latex_to_py(c) for c in r.split('&')] for r in rows]
        if len({len(r) for r in cells}) != 1:
            raise NotUnderstood('ragged matrix')
        mat = 'Matrix([' + ','.join('[' + ','.join(f'({c})' for c in r) + ']' for r in cells) + '])'
        return f'det({mat})' if m.group(1) == 'vmatrix' else mat
    return pat.sub(conv, s)


def latex_to_py(s):
    """LaTeX math -> a Python/sympy expression string."""
    s = s.strip().strip('$').strip().rstrip('.,;:').strip()
    if '\\begin{' in s:
        s = _matrices(s)
    s = re.sub(r'\\(?:left|right|big|Big|bigg|Bigg)\s*', '', s)
    s = s.replace('\\!', '').replace('\\,', '').replace('\\;', '').replace('\\ ', ' ').replace('~', ' ')
    s = re.sub(r'\\(?:displaystyle|textstyle)', '', s)
    s = re.sub(r'\\text\{\s*\}', '', s)
    s = re.sub(r'(\d+(?:\.\d+)?)\s*\^\s*\{?\\circ\}?', r'(\1*pi/180)', s)   # degrees -> exact radians
    s = re.sub(r'\^\s*\{\\circ\}|\^\\circ|\\circ', '', s)
    s = s.replace('\\%', '/100').replace('\\$', '')
    out = []
    i = 0
    while i < len(s):
        c = s[i]
        if c == '\\':
            m = re.match(r'\\([A-Za-z]+)', s[i:])
            if not m:
                i += 2
                continue
            cmd = m.group(1)
            i += len(m.group(0))
            if cmd in ('frac', 'dfrac', 'tfrac'):
                a, i = _arg(s, i)
                b, i = _arg(s, i)
                out.append(f'(({latex_to_py(a)})/({latex_to_py(b)}))')
            elif cmd in ('binom', 'dbinom', 'tbinom'):
                a, i = _arg(s, i)
                b, i = _arg(s, i)
                out.append(f'binomial({latex_to_py(a)},{latex_to_py(b)})')
            elif cmd == 'sqrt':
                if i < len(s) and s[i] == '[':
                    j = s.index(']', i)
                    n = s[i + 1:j]
                    a, i = _arg(s, j + 1)
                    out.append(f'(({latex_to_py(a)})**(1/({latex_to_py(n)})))')
                else:
                    a, i = _arg(s, i)
                    out.append(f'sqrt({latex_to_py(a)})')
            elif cmd in ('cdot', 'times'):
                out.append('*')
            elif cmd == 'div':
                out.append('/')
            elif cmd == 'pi':
                out.append(' pi ')
            elif cmd == 'log' and i < len(s) and s[i] == '_':
                b, i = _arg(s, i + 1)                       # \log_b x  or  \log_{b}{x}
                while i < len(s) and s[i] == ' ':
                    i += 1
                num = re.match(r'\d+(?:\.\d+)?', s[i:])
                if num:                                     # \log_3 81: the whole number is the argument
                    a, i = num.group(0), i + len(num.group(0))
                else:
                    a, i = _arg(s, i)
                out.append(f'log({latex_to_py(a)},{latex_to_py(b)})')
            elif cmd == 'overline':
                a, i = _arg(s, i)                           # 0.1\overline{36}: a repeating decimal
                pre = re.search(r'(\d*)\.(\d*)$', ''.join(out))
                if not pre or not a.isdigit():
                    raise NotUnderstood('overline')
                whole, fixed = pre.group(1) or '0', pre.group(2)
                out[:] = [''.join(out)[:-len(pre.group(0))]]     # drop the "0.1" already written
                num = int(whole + fixed + a) - int(whole + fixed or '0')
                den = int('9' * len(a) + '0' * len(fixed))
                out.append(f'(Rational({num},{den}))')
            elif cmd in ('sin', 'cos', 'tan', 'log', 'ln', 'exp', 'sec', 'csc', 'cot'):
                out.append({'ln': 'log'}.get(cmd, cmd))
            elif cmd in ('lfloor', 'rfloor', 'lceil', 'rceil'):
                out.append({'lfloor': ' floor(', 'rfloor': ')', 'lceil': ' ceiling(', 'rceil': ')'}[cmd])
            elif cmd in ('text', 'mathrm', 'textbf', 'mbox', 'operatorname'):
                a, i = _arg(s, i)
                out.append(' ' + a + ' ')
            elif cmd == 'infty':
                out.append(' oo ')
            elif cmd in ('le', 'leq'):
                out.append('<=')
            elif cmd in ('ge', 'geq'):
                out.append('>=')
            elif cmd in ('ne', 'neq'):
                out.append('!=')
            elif cmd == 'cdots' or cmd == 'ldots' or cmd == 'dots':
                raise NotUnderstood('ellipsis')
            else:
                raise NotUnderstood('command ' + cmd)
            continue
        if c == '{':
            j = _brace(s, i)
            out.append('(' + latex_to_py(s[i + 1:j - 1]) + ')')
            i = j
            continue
        if c == '^':
            a, i = _arg(s, i + 1)
            out.append('**(' + latex_to_py(a) + ')')
            continue
        if c == '!':
            out.append('!')
            i += 1
            continue
        if c in '[]':
            out.append('(' if c == '[' else ')')
            i += 1
            continue
        if c == '|':
            raise NotUnderstood('absolute value')
        out.append(c)
        i += 1
    py = ''.join(out)
    while re.search(r'(\d),(\d{3})(?!\d)', py):            # 1,000,000 -> 1000000
        py = re.sub(r'(\d),(\d{3})(?!\d)', r'\1\2', py)
    py = re.sub(r'(\w+|\))\s*!', r'factorial(\1)', py)
    return py


def parse(latex):
    py = latex_to_py(latex)
    if not py.strip():
        raise NotUnderstood('empty')
    try:
        return parse_expr(py, transformations=TRANSFORMS, local_dict={'e': sp.E, 'pi': sp.pi, 'binomial': sp.binomial,
                                                                     'factorial': sp.factorial, 'sqrt': sp.sqrt,
                                                                     'Rational': sp.Rational, 'log': sp.log,
                                                                     'Matrix': sp.Matrix, 'det': lambda M: M.det()})
    except Exception as exc:
        raise NotUnderstood('parse: ' + str(exc)[:60])


def to_latex(v):
    if isinstance(v, sp.MatrixBase):
        return '\\begin{pmatrix} ' + ' \\\\ '.join(' & '.join(sp.latex(x) for x in v.row(i)) for i in range(v.rows)) + \
               ' \\end{pmatrix}'
    return sp.latex(v)


def r_matrix(q):
    """Matrix and vector arithmetic: products, sums, determinants, inverses, dot and cross products."""
    if '\\begin{' not in q or 'matrix' not in q:
        return None
    ql = q.lower()
    m = re.search(r'(?is)(?:find|compute)\s+the\s+inverse\s+of\s+(?:the\s+matrix\s*)?\$([^$]+)\$', q)
    if m:
        M = parse(m.group(1))
        if not isinstance(M, sp.MatrixBase) or M.rows != M.cols or M.free_symbols:
            return None
        if M.det() == 0:
            if 'zero matrix' in ql:
                return sp.zeros(M.rows), 'the determinant is 0, so there is no inverse'
            return None
        return sp.simplify(M.inv()), f'\\det = {sp.latex(M.det())}'
    m = re.search(r'(?is)(?:find|compute|evaluate)\s+(?:the\s+)?determinant\s+of\s+(?:the\s+matrix\s*)?\$([^$]+)\$', q)
    if m:
        M = parse(m.group(1))
        if isinstance(M, sp.MatrixBase) and M.rows == M.cols and not M.free_symbols:
            d = sp.simplify(M.det())
            return d, f'\\det = {sp.latex(d)}'
        return None
    m = re.match(r'(?is)^\s*(?:compute|find|evaluate|calculate|simplify|what is)\s*:?\s*\$([^$]+)\$\s*[.?]?\s*$', q.strip())
    if not m:
        return None
    body = m.group(1)
    for op in ('\\cdot', '\\times'):
        parts = body.split(op)
        if len(parts) == 2 and all('matrix' in p for p in parts):
            a, b = parse(parts[0]), parse(parts[1])
            if isinstance(a, sp.MatrixBase) and isinstance(b, sp.MatrixBase) and a.shape == b.shape and a.cols == 1:
                if op == '\\cdot':
                    return sp.simplify(a.dot(b)), 'dot product'
                if a.rows == 3:
                    return sp.simplify(a.cross(b)), 'cross product'
    v = parse(body)
    if isinstance(v, sp.MatrixBase):
        return (sp.simplify(v), 'matrix arithmetic') if not v.free_symbols else None
    if v.is_number:
        return sp.simplify(v), 'determinant'
    return None


# ---------------------------------------------------------------- answer checking (shared with the evaluator)
def boxed(solution):
    """The last \\boxed{...} content of a solution, or None."""
    i = solution.rfind('\\boxed')
    if i < 0:
        return None
    j = solution.find('{', i)
    try:
        k = _brace(solution, j)
    except NotUnderstood:
        return None
    return solution[j + 1:k - 1]


def same_answer(a, b):
    """Two answers (LaTeX strings) are equal as text after normalising, or as exact values."""
    norm = lambda t: re.sub(r'\s+|\\!|\\,|\\left|\\right|\\text\{[^}]*\}|\^\\circ|\^\{\\circ\}|\$|dfrac', '', t).replace('dfrac', 'frac')
    if norm(a) == norm(b):
        return True
    try:
        va, vb = parse(a), parse(b)
        return sp.simplify(va - vb) == 0
    except Exception:
        return False


# ---------------------------------------------------------------- question readers
MATH = r'\$([^$]+)\$'


def maths(text):
    return re.findall(MATH, text)


def r_compute(q):
    """Compute / evaluate / simplify / what is $<numeric expression>$ (with nothing else to read)."""
    m = re.match(r'(?is)^\s*(?:compute|evaluate|simplify|calculate|find|what is(?: the value of)?|express|write)\s*(?:the value of\s*)?:?\s*\$([^$]+)\$\s*'
                 r'(?:as an? (?:common |improper )?(?:fraction|decimal|integer|mixed number)[^.?]*|in (?:simplest|lowest) (?:radical )?(?:form|terms)[^.?]*)?\s*[.?]?\s*'
                 r'(?:(?:express|write|give) your answer[^.]*\.?\s*)?$', q)
    if not m:
        return None
    expr = m.group(1)
    if '=' in expr:
        return None
    v = parse(expr)
    if v.free_symbols:
        if not re.match(r'(?i)^\s*(?:simplify|expand|factor)', q):
            return None
        v2 = sp.factor(v) if re.match(r'(?i)^\s*factor', q) else (sp.expand(v) if re.match(r'(?i)^\s*expand', q) else sp.simplify(v))
        return v2, f'{sp.latex(v)} = {sp.latex(v2)}'
    v2 = sp.simplify(v)
    if v2.is_number and v2.is_Rational is False:
        v2 = sp.radsimp(v2)
    if not v2.is_number or v2.has(sp.zoo, sp.nan, sp.Float) or v2.atoms(sp.Function):
        return None
    return v2, f'{sp.latex(v)} = {sp.latex(v2)}'


def r_remainder(q):
    m = re.search(r'(?is)what is the remainder when \$([^$]+)\$ is divided by \$?(\d+)\$?', q) or \
        re.search(r'(?is)find the remainder when \$([^$]+)\$ is divided by \$?(\d+)\$?', q)
    if m:
        n = int(m.group(2))
        e = parse(m.group(1))
        if e.free_symbols:
            return None
        if isinstance(e, sp.Pow) and e.base.is_Integer and e.exp.is_Integer:
            v = pow(int(e.base), int(e.exp), n)
        else:
            v = int(sp.Integer(e) % n) if e.is_Integer else None
            if v is None:
                return None
        return sp.Integer(v), f'{sp.latex(e)} \\bmod {n} = {v}'
    m = re.search(r'(?is)what is the (?:units|ones) digit of \$([^$]+)\$', q)
    if m:
        e = parse(m.group(1))
        if isinstance(e, sp.Pow) and e.base.is_Integer and e.exp.is_Integer:
            v = pow(int(e.base), int(e.exp), 10)
        elif e.is_Integer:
            v = int(e) % 10
        else:
            return None
        return sp.Integer(v), f'{sp.latex(e)} \\bmod 10 = {v}'
    return None


def _ints(q):
    return [int(x.replace(',', '')) for x in re.findall(r'\$?(\d[\d,]*)\$?', q)]


def r_number_theory(q):
    ql = q.lower()
    m = re.search(r'\$([^$]+)\$', q)
    nums = _ints(q)
    if re.search(r'how many (?:positive )?(?:whole-number )?divisors does \$?(\d+)\$? have', ql):
        n = int(re.search(r'divisors does \$?(\d+)', ql).group(1))
        return sp.Integer(sp.divisor_count(n)), f'd({n}) = {sp.divisor_count(n)}'
    if re.search(r'sum of (?:all )?(?:the )?(?:positive )?divisors of \$?(\d+)\$?', ql) and 'prime' not in ql:
        n = int(re.search(r'divisors of \$?(\d+)', ql).group(1))
        return sp.Integer(sp.divisor_sigma(n)), f'\\sigma({n}) = {sp.divisor_sigma(n)}'
    if re.search(r'(?:greatest common (?:divisor|factor)|gcd)\b', ql) and re.search(r'of \$?\d[\d,]*\$? and \$?\d[\d,]*\$?\s*[?.]', ql):
        a, b = [int(x.replace(',', '')) for x in re.findall(r'(\d[\d,]*)', re.search(r'of \$?\d[\d,]*\$? and \$?\d[\d,]*\$?', ql).group(0))]
        return sp.Integer(sp.gcd(a, b)), f'\\gcd({a}, {b}) = {sp.gcd(a, b)}'
    if re.search(r'least common multiple', ql) and re.search(r'of \$?\d[\d,]*\$? and \$?\d[\d,]*\$?\s*[?.]', ql):
        a, b = [int(x.replace(',', '')) for x in re.findall(r'(\d[\d,]*)', re.search(r'of \$?\d[\d,]*\$? and \$?\d[\d,]*\$?', ql).group(0))]
        return sp.Integer(sp.lcm(a, b)), f'\\mathrm{{lcm}}({a}, {b}) = {sp.lcm(a, b)}'
    mm = re.search(r'(?:largest|greatest) prime factor of \$([^$]+)\$', q)
    if mm:
        e = parse(mm.group(1))
        if e.is_Integer and 1 < int(e) < 10 ** 15:
            p = max(sp.factorint(int(e)))
            return sp.Integer(p), f'{int(e)} = {sp.latex(sp.factorint(int(e)))}'
    mm = re.search(r'\$(\d+)_\{?(\d+)\}?\$', q)
    if mm and re.search(r'(?i)(?:in|to) base (?:\$?10\$?|ten)\b|base 10 integer|in base ten', q):
        v = int(mm.group(1), int(mm.group(2)))
        return sp.Integer(v), f'{mm.group(1)}_{{{mm.group(2)}}} = {v}'
    mm = re.search(r'(?i)express \$?(\d+)_?\{?(?:10)?\}?\$? in base \$?(\d+)\$?', q)
    if mm and int(mm.group(2)) <= 10:
        n, b = int(mm.group(1)), int(mm.group(2))
        digits = ''
        while n:
            digits = str(n % b) + digits
            n //= b
        return sp.Symbol(digits + '_' + str(b)), f'{mm.group(1)} = {digits}_{{{b}}}'
    return None


def r_function(q):
    """Let/If $f(x) = ...$, what is $f(a)$? (also nested f(g(a)) with several definitions)."""
    defs = {}
    for m in re.finditer(r'\$([a-zA-Z])\((x|t|n)\)\s*=\s*([^$]+)\$', q):
        name, var, body = m.group(1), m.group(2), m.group(3)
        if ',' in body or '\\begin' in body:
            return None
        defs[name] = (sp.Symbol(var), parse(body))
    if not defs:
        return None
    asks = re.findall(r'(?:what is|find|evaluate|compute)(?: the value of)?\s*\$([^$]+)\$\s*[?.]?\s*$', q.strip(), flags=re.I)
    if not asks:
        return None
    target = asks[-1]
    if not re.fullmatch(r'[a-zA-Z]\(.+\)', target.replace(' ', '')) and not re.fullmatch(r'[a-zA-Z0-9+\-*/()\s]+', target):
        return None

    def ev(t):
        t = t.strip()
        m = re.fullmatch(r'([a-zA-Z])\((.+)\)', t)
        if m and m.group(1) in defs:
            var, body = defs[m.group(1)]
            return body.subs(var, ev(m.group(2)))
        return parse(t)
    expr = re.sub(r'\s+', '', target)
    # allow sums like f(2)+g(3)
    parts = re.split(r'(?<=\))([+\-])', expr)
    total = ev(parts[0])
    for k in range(1, len(parts), 2):
        total = total + ev(parts[k + 1]) if parts[k] == '+' else total - ev(parts[k + 1])
    v = sp.nsimplify(sp.simplify(total))
    if v.free_symbols:
        return None
    return v, f'{target} = {sp.latex(v)}'


def r_solve(q):
    """Solve an equation in one variable; answer the single solution, or the sum/product/positive/largest one."""
    if len(q) > 260 or '\\[' in q or re.search(r'(?i)\b(?:function|for all|complex|sequence|integers? such)\b', q):
        return None   # only short problems whose single equation is the whole question
    eqs = [e for e in maths(q) if '=' in e and '<' not in e and '>' not in e and '\\le' not in e and '\\ge' not in e]
    others = [e for e in maths(q) if '=' not in e]
    if len(eqs) != 1 or any(not re.fullmatch(r'\s*[a-zA-Z]\s*', o) for o in others):
        return None
    lhs, _, rhs = eqs[0].partition('=')
    if '=' in rhs:
        return None
    L, R = parse(lhs), parse(rhs)
    syms = (L - R).free_symbols
    if len(syms) != 1:
        return None
    v = syms.pop()
    ql = q.lower()
    asked = re.search(r'(?:solve for|value of|what is|find|values? of|solutions? (?:to|of))\s*\$?([a-z])\$?', ql)
    if asked and asked.group(1) != str(v):
        return None
    sols = sp.solve(sp.Eq(L, R), v)
    sols = [s for s in sols if s.is_real is not False]
    if not sols:
        return None
    if 'sum of' in ql:
        return sp.nsimplify(sum(sols)), f'solutions {sp.latex(sols)}, sum = {sp.latex(sp.nsimplify(sum(sols)))}'
    if 'product of' in ql:
        p = reduce(lambda a, b: a * b, sols)
        return sp.nsimplify(p), f'solutions {sp.latex(sols)}, product = {sp.latex(sp.nsimplify(p))}'
    if re.search(r'\b(?:positive|greatest|largest)\b', ql):
        cand = [s for s in sols if s.is_real and (s > 0 if 'positive' in ql else True)]
        if not cand:
            return None
        s = max(cand) if re.search(r'greatest|largest', ql) or len(cand) == 1 else None
        if s is None:
            return None
        return s, f'solutions {sp.latex(sols)}'
    if re.search(r'\b(?:smallest|least|negative)\b', ql):
        cand = [s for s in sols if s.is_real and (s < 0 if 'negative' in ql else True)]
        if len(cand) != 1 and not re.search(r'smallest|least', ql):
            return None
        return min(cand), f'solutions {sp.latex(sols)}'
    if len(sols) == 1 and not re.search(r'\ball\b|solutions', ql):
        return sols[0], f'{sp.latex(sp.Eq(L, R))} \\Rightarrow {v} = {sp.latex(sols[0])}'
    return None


def r_substitute(q):
    """Evaluate/compute/find/what is $EXPR$ if/for/when $v = a$ (and $w = b$ ...)."""
    m = re.match(r'(?is)^\s*(?:evaluate|compute|find|calculate|simplify|what is)(?: the (?:value|expression) of)?(?: the expression)?'
                 r'\s*\$([^$]+)\$\s*,?\s*(?:if|for|when|where|given that)\s+(.*)$', q.strip())
    if not m or '=' in m.group(1):
        return None
    assigns = re.findall(r'\$\s*([a-zA-Z])\s*=\s*([^$=]+)\$', m.group(2))
    rest = re.sub(r'\$[^$]*\$', '', m.group(2))
    rest = re.sub(r'(?i)\b(?:and|is|are|equals?|then|what|the|value|of|it|expression)\b', '', rest)
    if not assigns or re.search(r'[a-zA-Z]{3,}', rest):
        return None
    e = parse(m.group(1))
    sub = {sp.Symbol(v): parse(val) for v, val in assigns}
    if {str(s) for s in e.free_symbols} - {str(k) for k in sub}:
        return None
    v = sp.simplify(e.subs(sub))
    if not v.is_number or v.has(sp.zoo, sp.nan, sp.Float):
        return None
    return v, f'{sp.latex(e)} at ' + ', '.join(f'{a}={b.strip()}' for a, b in assigns) + f' = {sp.latex(v)}'


READERS = [('matrix', r_matrix), ('substitute', r_substitute), ('remainder', r_remainder), ('number-theory', r_number_theory), ('function', r_function),
           ('compute', r_compute), ('solve', r_solve)]


def solve(problem, seconds=4.0):
    """(answer latex, working, reader) or None. Runs with a time limit: hard symbolic algebra can take very long, and a
    reply must never hang (the abandoned computation finishes in a background thread)."""
    import threading
    box = []
    t = threading.Thread(target=lambda: box.append(_solve(problem)), daemon=True)
    t.start()
    t.join(seconds)
    return box[0] if box else None


def _solve(problem):
    if len(problem) > 1200:
        return None
    problem = re.sub(r'\\\[|\\\]', '$', problem)      # display math \[ ... \] reads like inline $ ... $
    for name, reader in READERS:
        try:
            r = reader(problem)
        except NotUnderstood:
            continue
        except Exception:
            continue
        if r is not None:
            v, work = r
            return to_latex(v) if not isinstance(v, sp.Symbol) else str(v).replace('_', '_{') + '}', work, name
    return None


ENABLED = None   # reader kinds allowed to answer in chat (set from measured precision on the MATH train split)


def reply(text, messages=None):
    if '$' not in text and '\\' not in text:
        return None
    r = solve(text)
    if r is None or (ENABLED is not None and r[2] not in ENABLED):
        return None
    ans, work, kind = r
    return {'response': f'$\\boxed{{{ans}}}$\n\nWorking: ${work}$', 'route': 'chat/competition-math', 'confidence': 0.75,
            'kind': kind, 'answer': ans}
