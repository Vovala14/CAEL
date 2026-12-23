"""Task families for ARC (0.4.6, developed on ARC-AGI-1 training only). Each family has a few parameters, is fitted
on the demonstrations, and is kept only when it reproduces every demonstration exactly. The fitted rule is then
applied to the test input.

Families:
- symmetry repair: a masked region of a symmetric picture is filled from its mirror images (whole grid, or the
  masked region alone as the answer);
- move until blocked: objects of the moving colours slide toward the still ones until they touch (or one step);
- attach by colour: single pixels slide to the line or block of their own colour; pixels with none disappear;
- template stamping: placeholders are replaced by the template, or the template is copied at each marker;
- rays to a block: single pixels aligned with the block draw a line up to it;
- recolour from a key: cells of one colour take the colour of a key cell in their row or column, or of the nearest
  other pixel;
- denoising: rows or columns to their majority colour; noise pixels to the colour around them;
- ranked colours: the colours listed by pixel count or object size.
"""
from collections import Counter

import numpy as np
from scipy import ndimage

FOUR = np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]])
EIGHT = np.ones((3, 3), int)


def A(g):
    return np.array(g, dtype=int)


BG_HINT = [None]      # the background every demonstration input shares, set by solve() while it runs


def bg_of(g):
    h = BG_HINT[0]
    if h is not None and (g == h).any():
        return h
    return int(np.bincount(g.ravel()).argmax())


def objects(g, bg, diag=True, by_color=True):
    """[(color or -1, mask)] of the non-background components."""
    out = []
    st = EIGHT if diag else FOUR
    if by_color:
        for c in np.unique(g):
            if c == bg:
                continue
            lab, n = ndimage.label(g == c, st)
            for k in range(1, n + 1):
                out.append((int(c), lab == k))
    else:
        lab, n = ndimage.label(g != bg, st)
        for k in range(1, n + 1):
            m = lab == k
            cs = np.unique(g[m])
            out.append((int(cs[0]) if len(cs) == 1 else -1, m))
    return out


def bbox(m):
    r, c = np.where(m)
    return r.min(), r.max(), c.min(), c.max()


# ------------------------------------------------------------------ 1. symmetry repair
def _transforms(h, w):
    """Candidate symmetries as functions on index arrays: mirror axes at every half-integer, the two diagonals, and
    the 180-degree turn about every centre."""
    ts = []
    for a in range(1, 2 * w - 2):                       # mirror about the vertical line c = a / 2
        ts.append(('fx', a, lambda r, c, a=a: (r, a - c)))
    for b in range(1, 2 * h - 2):                       # mirror about the horizontal line r = b / 2
        ts.append(('fy', b, lambda r, c, b=b: (b - r, c)))
    for d in range(-(h - 1), w):                        # mirror about the diagonal c - r = d
        ts.append(('tr', d, lambda r, c, d=d: (c - d, r + d)))
    for s in range(1, h + w - 2):                       # mirror about the anti-diagonal r + c = s
        ts.append(('at', s, lambda r, c, s=s: (s - c, s - r)))
    for b in range(1, 2 * h - 2):                       # half turn about the centre (b / 2, a / 2)
        for a in range(1, 2 * w - 2):
            if abs(b - (h - 1)) <= h // 3 and abs(a - (w - 1)) <= w // 3:
                ts.append(('r2', (b, a), lambda r, c, b=b, a=a: (b - r, a - c)))
    return ts


def _consistent(g, mask, ts, min_overlap=0.25):
    h, w = g.shape
    R, C = np.mgrid[0:h, 0:w]
    keep = ~mask
    n_keep = keep.sum()
    good = []
    seen = set()
    for kind, p, f in ts:
        if (kind, p) in seen:
            continue
        seen.add((kind, p))
        r2, c2 = f(R, C)
        inb = (r2 >= 0) & (r2 < h) & (c2 >= 0) & (c2 < w)
        rr, cc = np.clip(r2, 0, h - 1), np.clip(c2, 0, w - 1)
        both = inb & keep & keep[rr, cc]
        if both.sum() < max(4, min_overlap * n_keep):
            continue
        if (g[both] == g[rr, cc][both]).all():
            good.append(f)
    return good


def sym_fill(g, mask_color):
    g = g.copy()
    mask = g == mask_color
    if not mask.any() or mask.all():
        return None
    h, w = g.shape
    good = _consistent(g, mask, _transforms(h, w))
    if not good:
        return None
    R, C = np.mgrid[0:h, 0:w]
    for _ in range(6):
        todo = mask.copy()
        if not todo.any():
            break
        for f in good:
            r2, c2 = f(R, C)
            inb = (r2 >= 0) & (r2 < h) & (c2 >= 0) & (c2 < w)
            rr, cc = np.clip(r2, 0, h - 1), np.clip(c2, 0, w - 1)
            src = todo & inb & ~mask[rr, cc]
            g[src] = g[rr, cc][src]
            mask = mask & ~src
            todo = todo & ~src
    if mask.any():
        return None
    return g


def fit_symmetry(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    same = all(x.shape == y.shape for x, y in zip(xs, ys))
    colors = set.intersection(*[set(np.unique(x).tolist()) for x in xs])
    for m in sorted(colors):
        if any(m in np.unique(y) for y in ys) and same:
            continue
        for crop in ((False,) if same else (True,)):
            def run(x, m=m, crop=crop):
                filled = sym_fill(x, m)
                if filled is None:
                    return None
                if not crop:
                    return filled
                r0, r1, c0, c1 = bbox(x == m)
                return filled[r0:r1 + 1, c0:c1 + 1]
            if all((p := run(x)) is not None and p.shape == y.shape and (p == y).all() for x, y in zip(xs, ys)):
                yield f'symmetry(mask={m},crop={crop})', run


# ------------------------------------------------------------------ 2. move until blocked
def _slide(g, bg, mover_mask, color_map, dr, dc, limit, anchor_mask):
    """Slide one object (mask) by (dr, dc) steps until the next step would overlap the anchor or leave the grid."""
    h, w = g.shape
    rr, cc = np.where(mover_mask)
    k = 0
    while limit is None or k < limit:
        nr, nc = rr + dr * (k + 1), cc + dc * (k + 1)
        if (nr < 0).any() or (nr >= h).any() or (nc < 0).any() or (nc >= w).any():
            if limit is None:
                return None          # never reached the anchor: not this rule
            break
        if anchor_mask[nr, nc].any():
            break
        k += 1
    return rr + dr * k, cc + dc * k


def _direction(m, anchor, diag):
    r0, r1, c0, c1 = bbox(m)
    a0, a1, b0, b1 = bbox(anchor)
    rows_overlap = not (r1 < a0 or a1 < r0)
    cols_overlap = not (c1 < b0 or b1 < c0)
    if rows_overlap and not cols_overlap:
        return 0, (1 if b0 > c1 else -1)
    if cols_overlap and not rows_overlap:
        return (1 if a0 > r1 else -1), 0
    if diag and not rows_overlap and not cols_overlap:
        return (1 if a0 > r1 else -1), (1 if b0 > c1 else -1)
    return None


def _role_movers(x):
    """Every foreground colour except that of the largest object: 'the pixels move to the bar', whatever their colour."""
    bg = bg_of(x)
    objs = objects(x, bg, diag=True, by_color=True)
    if len(objs) < 2:
        return frozenset()
    big = max(objs, key=lambda o: o[1].sum())[0]
    return frozenset(c for c, _ in objs if c != big)


def move_rule(x, movers, diag, limit, recolor):
    bg = bg_of(x)
    if movers == 'role':
        movers = _role_movers(x)
    still = (x != bg) & ~np.isin(x, list(movers))
    if not still.any() or not movers:
        return None
    lab, n = ndimage.label(still, EIGHT)
    anchors = [lab == k for k in range(1, n + 1)]
    out = x.copy()
    out[np.isin(x, list(movers))] = bg
    moved = False
    mlab, mn = ndimage.label(np.isin(x, list(movers)), EIGHT)     # movers only: a pixel touching the bar is still a pixel
    block = still.copy()
    mobjs = [mlab == k for k in range(1, mn + 1)]
    mobjs.sort(key=lambda m: np.abs(np.argwhere(m)[:, None, :] - np.argwhere(still)[None, :, :]).sum(2).min())
    for m in mobjs:                      # nearest first; a placed object blocks the ones behind it (they stack)
        # the nearest anchor
        cen = np.argwhere(m).mean(0)
        aligned = [a for a in anchors if _direction(m, a, False) is not None]       # the anchor in its row or column
        best = min(aligned or anchors, key=lambda a: np.abs(np.argwhere(a) - cen).sum(1).min())
        d = _direction(m, best, diag)
        if d is None:
            out[m] = x[m]
            continue
        got = _slide(x, bg, m, None, d[0], d[1], limit, block)
        if got is None:
            return None
        nr, nc = got
        block[nr, nc] = True
        vals = x[m]
        if recolor:
            near = x[best]
            vals = np.full(len(nr), Counter(near.tolist()).most_common(1)[0][0])
        out[nr, nc] = vals
        moved = True
    return out if moved else None


def fit_move(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    if not all(x.shape == y.shape for x, y in zip(xs, ys)):
        return
    changed = set()
    for x, y in zip(xs, ys):
        changed |= set(np.unique(x[(x != y) & (x != bg_of(x))]).tolist())
    if not changed:
        return
    for movers in (frozenset(changed),) + tuple(frozenset({c}) for c in changed if len(changed) > 1) + ('role',):
        for diag in (False, True):
            for limit in (None, 1):
                for recolor in (False, True):
                    def run(x, movers=movers, diag=diag, limit=limit, recolor=recolor):
                        return move_rule(x, movers, diag, limit, recolor)
                    if all((p := run(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
                        yield f'move(movers={sorted(movers)},diag={diag},limit={limit},recolor={recolor})', run
                        return


# ------------------------------------------------------------------ 3. attach by colour
def attach_rule(x, keep_unmatched, jump=False):
    bg = bg_of(x)
    objs = objects(x, bg, diag=False, by_color=True)
    singles = [(c, m) for c, m in objs if m.sum() == 1]
    big = [(c, m) for c, m in objs if m.sum() > 1]
    if not singles or not big:
        return None
    out = x.copy()
    for c, m in singles:
        out[m] = bg
    allbig = np.zeros_like(x, bool)
    for _, m in big:
        allbig |= m
    for c, m in singles:
        mine = [b for cc, b in big if cc == c]
        if not mine:
            if keep_unmatched:
                out[m] = c
            continue
        target = min(mine, key=lambda b: np.abs(np.argwhere(b) - np.argwhere(m)[0]).sum(1).min())
        d = _direction(m, target, False)
        if d is None:
            continue
        got = _slide(x, bg, m, None, d[0], d[1], None, target if jump else allbig)
        if got is None:
            return None
        out[got[0], got[1]] = c
    return out


def fit_attach(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    if not all(x.shape == y.shape for x, y in zip(xs, ys)):
        return
    for jump in (False, True):           # jump: other colours' lines do not block the way
        for keep in (False, True):
            run = lambda x, keep=keep, jump=jump: attach_rule(x, keep, jump)
            if all((p := run(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
                yield f'attach(keep_unmatched={keep},jump={jump})', run
                return


# ------------------------------------------------------------------ 4. template stamping
def stamp_placeholders(x, ph):
    """Each object of the placeholder colour with the template's shape (bbox and mask) becomes a copy of the template."""
    bg = bg_of(x)
    objs = objects(x, bg, diag=True, by_color=False)
    temps = [(c, m) for c, m in objs if not (x[m] == ph).all()]
    holders = [m for c, m in objs if (x[m] == ph).all()]
    if len(temps) != 1 or not holders:
        return None
    _, tm = temps[0]
    r0, r1, c0, c1 = bbox(tm)
    T, TM = x[r0:r1 + 1, c0:c1 + 1], tm[r0:r1 + 1, c0:c1 + 1]
    out = x.copy()
    for m in holders:
        a0, a1, b0, b1 = bbox(m)
        hm = m[a0:a1 + 1, b0:b1 + 1]
        if hm.shape != TM.shape or not (hm == TM).all():
            return None
        region = out[a0:a1 + 1, b0:b1 + 1]
        region[TM] = T[TM]
    return out


def stamp_markers(x, mk, oy, ox, erase_marker, keep_template):
    """The template (all non-marker, non-bg cells) is copied so that its cell (oy, ox) of the bbox lands on each marker."""
    bg = bg_of(x)
    tm = (x != bg) & (x != mk) & ~separators(x, bg)
    if not tm.any() or not (x == mk).any():
        return None
    r0, r1, c0, c1 = bbox(tm)
    T, TM = x[r0:r1 + 1, c0:c1 + 1], tm[r0:r1 + 1, c0:c1 + 1]
    if oy >= T.shape[0] or ox >= T.shape[1]:
        return None
    out = x.copy()
    if not keep_template:
        out[tm] = bg
    h, w = x.shape
    for r, c in np.argwhere(x == mk):
        if erase_marker:
            out[r, c] = bg
        a, b = r - oy, c - ox
        for i, j in np.argwhere(TM):
            if 0 <= a + i < h and 0 <= b + j < w:
                out[a + i, b + j] = T[i, j]
    return out


def separators(x, bg):
    """Full rows and columns of one foreground colour (dividers), as a mask."""
    m = np.zeros_like(x, bool)
    for i in range(x.shape[0]):
        if x[i, 0] != bg and (x[i] == x[i, 0]).all():
            m[i] = True
    for j in range(x.shape[1]):
        if x[0, j] != bg and (x[:, j] == x[0, j]).all():
            m[:, j] = True
    return m


def fit_stamp(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    if not all(x.shape == y.shape for x, y in zip(xs, ys)):
        return
    colors = set.intersection(*[set(np.unique(x).tolist()) for x in xs]) - {bg_of(xs[0])}
    for ph in sorted(colors):
        run = lambda x, ph=ph: stamp_placeholders(x, ph)
        if all((p := run(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
            yield f'stamp-placeholders({ph})', run
            return
    for mk in sorted(colors):
        if any((x == mk).sum() > 12 for x in xs):
            continue
        tm = (xs[0] != bg_of(xs[0])) & (xs[0] != mk) & ~separators(xs[0], bg_of(xs[0]))
        if not tm.any():
            continue
        r0, r1, c0, c1 = bbox(tm)
        for oy in range(min(5, r1 - r0 + 1)):
            for ox in range(min(5, c1 - c0 + 1)):
                for erase in (False, True):
                    for keep in (True, False):
                        run = lambda x, mk=mk, oy=oy, ox=ox, erase=erase, keep=keep: stamp_markers(x, mk, oy, ox, erase, keep)
                        if all((p := run(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
                            yield f'stamp-markers({mk},{oy},{ox},erase={erase},keep={keep})', run
                            return


# ------------------------------------------------------------------ 5. rays to a block
def rays_to_block(x, through):
    bg = bg_of(x)
    objs = objects(x, bg, diag=True, by_color=True)
    if len(objs) < 2:
        return None
    block_c, block = max(objs, key=lambda o: o[1].sum())
    if block.sum() < 4:
        return None
    r0, r1, c0, c1 = bbox(block)
    out = x.copy()
    h, w = x.shape
    drew = False
    for c, m in objs:
        if m is block or m.sum() != 1:
            continue
        r, cc = np.argwhere(m)[0]
        if r0 <= r <= r1:
            rng = range(cc + 1, c0) if cc < c0 else range(c1 + 1, cc) if cc > c1 else ()
            for j in rng:
                if out[r, j] == bg:
                    out[r, j] = c
                    drew = True
        elif c0 <= cc <= c1:
            rng = range(r + 1, r0) if r < r0 else range(r1 + 1, r) if r > r1 else ()
            for i in rng:
                if out[i, cc] == bg:
                    out[i, cc] = c
                    drew = True
    return out if drew else None


def fit_rays(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    if not all(x.shape == y.shape for x, y in zip(xs, ys)):
        return
    run = lambda x: rays_to_block(x, False)
    if all((p := run(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
        yield 'rays-to-block', run


# ------------------------------------------------------------------ 6. recolour from a key
def _key_sources(x, t, bg):
    h, w = x.shape
    rows, cols = np.mgrid[0:h, 0:w]
    yield 'row-first', x[:, :1].repeat(w, 1)
    yield 'row-last', x[:, -1:].repeat(w, 1)
    yield 'col-first', x[:1, :].repeat(h, 0)
    yield 'col-last', x[-1:, :].repeat(h, 0)
    # nearest non-t, non-bg pixel in the same row / column
    for name, axis in (('row-near', 1), ('col-near', 0)):
        out = np.full_like(x, -1)
        for i in range(h if axis == 1 else w):
            line = x[i, :] if axis == 1 else x[:, i]
            src = [j for j, v in enumerate(line) if v != t and v != bg]
            for j in range(len(line)):
                if src:
                    k = min(src, key=lambda s: abs(s - j))
                    if axis == 1:
                        out[i, j] = line[k]
                    else:
                        out[j, i] = line[k]
        yield name, out


def recolor_key(x, t, how):
    bg = bg_of(x)
    for name, src in _key_sources(x, t, bg):
        if name == how:
            m = x == t
            if (src[m] < 0).any() or (src[m] == t).any():
                return None
            out = x.copy()
            out[m] = src[m]
            return out
    return None


def recolor_object_by_single(x, erase):
    """The one multi-cell object takes the colour of the one single pixel (which disappears when erase)."""
    bg = bg_of(x)
    objs = objects(x, bg, diag=True, by_color=True)
    singles = [o for o in objs if o[1].sum() == 1]
    bigs = [o for o in objs if o[1].sum() > 1]
    if len(singles) != 1 or not bigs:
        return None
    c, sm = singles[0]
    out = x.copy()
    for _, m in bigs:
        out[m] = c
    if erase:
        out[sm] = bg
    return out


def recolor_aligned(x, t, span):
    """Each object of colour t takes the one colour found outside it in its column span ('cols'), row span ('rows'),
    or either."""
    bg = bg_of(x)
    lab, n = ndimage.label(x == t, EIGHT)
    if not n:
        return None
    out = x.copy()
    other = (x != bg) & (x != t)
    for k in range(1, n + 1):
        m = lab == k
        r0, r1, c0, c1 = bbox(m)
        zone = np.zeros_like(m)
        if span.startswith(('cols', 'either')):
            zone[:, c0:c1 + 1] = True
        if span.startswith(('rows', 'either')):
            zone[r0:r1 + 1, :] = True
        cand = zone & other
        if span.endswith('-near') and cand.any():          # the nearest key in the span
            pts = np.argwhere(cand)
            d = np.abs(pts[:, None, :] - np.argwhere(m)[None, :, :]).sum(2).min(1)
            if (d == d.min()).sum() > 1 and len({int(x[tuple(p)]) for p in pts[d == d.min()]}) > 1:
                return None
            found = {int(x[tuple(pts[d.argmin()])])}
        else:
            found = set(x[cand].tolist())
        if len(found) != 1:
            return None
        out[m] = found.pop()
    return out


def fit_recolor(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    if not all(x.shape == y.shape for x, y in zip(xs, ys)):
        return
    src_colors = set()
    for x, y in zip(xs, ys):
        src_colors |= set(np.unique(x[x != y]).tolist())
    if len(src_colors) == 1:
        t = src_colors.pop()
        for how in ('row-first', 'row-last', 'col-first', 'col-last', 'row-near', 'col-near'):
            run = lambda x, t=t, how=how: recolor_key(x, t, how)
            if all((p := run(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
                yield f'recolor-key({t},{how})', run
                return
        for span in ('cols', 'rows', 'either', 'cols-near', 'rows-near', 'either-near'):
            run = lambda x, t=t, span=span: recolor_aligned(x, t, span)
            if all((p := run(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
                yield f'recolor-aligned({t},{span})', run
                return
    for erase in (True, False):
        run = lambda x, erase=erase: recolor_object_by_single(x, erase)
        if all((p := run(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
            yield f'recolor-by-single(erase={erase})', run
            return


# ------------------------------------------------------------------ 7. denoising
def majority_lines(x, axis):
    if axis == 'auto':                  # the stripes' direction: the axis whose majority lines change fewer cells
        a, b = majority_lines(x, 1), majority_lines(x, 0)
        na, nb = (a != x).sum(), (b != x).sum()
        return a if na < nb else b if nb < na else None
    out = x.copy()
    if axis == 1:
        for i in range(x.shape[0]):
            out[i, :] = Counter(x[i, :].tolist()).most_common(1)[0][0]
    else:
        for j in range(x.shape[1]):
            out[:, j] = Counter(x[:, j].tolist()).most_common(1)[0][0]
    return out


def denoise(x, n, min_same, four=False):
    """Noise pixels of colour n take the majority colour of their 8 neighbours (ignoring n) when at least min_same of
    the neighbours have it, else the background. n='minor': the least frequent foreground colour of this grid."""
    if n == 'minor':
        cnt = Counter(v for v in x.ravel().tolist() if v != bg_of(x))
        if len(cnt) < 2:
            return None
        n = min(cnt, key=lambda c: (cnt[c], c))
    bg = bg_of(x) if bg_of(x) != n else Counter(x[x != n].tolist()).most_common(1)[0][0]
    h, w = x.shape
    out = x.copy()
    for r, c in np.argwhere(x == n):
        nb = [x[i, j] for i in range(max(0, r - 1), min(h, r + 2)) for j in range(max(0, c - 1), min(w, c + 2))
              if (i, j) != (r, c) and x[i, j] != n and (not four or i == r or j == c)]
        cnt = Counter(v for v in nb if v != bg)
        if cnt and cnt.most_common(1)[0][1] >= min_same:
            out[r, c] = cnt.most_common(1)[0][0]
        else:
            out[r, c] = bg
    return out


def fit_denoise(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    if not all(x.shape == y.shape for x, y in zip(xs, ys)):
        return
    for axis in (1, 0, 'auto'):
        run = lambda x, axis=axis: majority_lines(x, axis)
        if all((p := run(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
            yield f'majority-lines({axis})', run
            return
    src = set()
    for x, y in zip(xs, ys):
        src |= set(np.unique(x[x != y]).tolist())
    noise = [src.pop()] if len(src) == 1 else []
    if noise and any(noise[0] in np.unique(y) for y in ys):
        noise = []
    for n in noise + ['minor']:
        for four in (False, True):
            for k in ((2, 3, 4) if not four else (1, 2, 3)):
                run = lambda x, n=n, k=k, four=four: denoise(x, n, k, four)
                if all((p := run(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
                    yield f'denoise({n},{k},four={four})', run
                    return


# ------------------------------------------------------------------ 8. ranked colours
def ranked(x, by, drop_top, vertical, include_bg):
    bg = bg_of(x)
    if by == 'pixels':
        cnt = Counter(v for v in x.ravel().tolist() if include_bg or v != bg)
    else:
        cnt = Counter()
        for c, m in objects(x, bg, diag=True, by_color=True):
            cnt[c] = max(cnt[c], int(m.sum())) if by == 'size' else cnt[c] + 1
    order = [c for c, _ in sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0]))]
    vals = sorted(cnt.values(), reverse=True)
    if len(set(vals)) != len(vals):
        return None                          # ties: the order is not defined
    order = order[drop_top:]
    if not order:
        return None
    g = np.array(order)[:, None]
    return g if vertical else g.T


def fit_ranked(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    if not all(min(y.shape) == 1 for y in ys):
        return
    vertical = ys[0].shape[1] == 1
    for by in ('pixels', 'size', 'count'):
        for drop in (0, 1):
            for inc in (False,):
                run = lambda x, by=by, drop=drop, inc=inc: ranked(x, by, drop, vertical, inc)
                if all((p := run(x)) is not None and p.shape == y.shape and (p == y).all() for x, y in zip(xs, ys)):
                    yield f'ranked({by},drop={drop})', run
                    return


# ------------------------------------------------------------------ 9. lines between matching border pixels
def border_lines(x, keep):
    """A colour with pixels at both ends of a row (or column) gets that whole row (column) drawn; with keep=False
    everything else is cleared."""
    bg = bg_of(x)
    h, w = x.shape
    out = x.copy() if keep else np.full_like(x, bg)
    inner = set(np.unique(x[1:-1, 1:-1]).tolist()) if h > 2 and w > 2 else set()
    drew = False
    for i in range(h):
        if x[i, 0] != bg and x[i, 0] == x[i, -1] and x[i, 0] not in inner:     # a noise colour inside is not a line colour
            out[i, :] = x[i, 0]
            drew = True
    for j in range(w):
        if x[0, j] != bg and x[0, j] == x[-1, j] and x[0, j] not in inner:
            out[:, j] = x[0, j]
            drew = True
    return out if drew else None


def fit_border_lines(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    if not all(x.shape == y.shape for x, y in zip(xs, ys)):
        return
    for keep in (False, True):
        run = lambda x, keep=keep: border_lines(x, keep)
        if all((p := run(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
            yield f'border-lines(keep={keep})', run
            return


# ------------------------------------------------------------------ 10. rays per colour, rays from tips, rays to/away from a wall
DIRS8 = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


def _ray(out, x, bg, r, c, d, color, stop_at_obstacle=True):
    h, w = x.shape
    r, c = r + d[0], c + d[1]
    cells = []
    while 0 <= r < h and 0 <= c < w:
        if x[r, c] != bg:
            if stop_at_obstacle:
                break
        else:
            cells.append((r, c))
        r, c = r + d[0], c + d[1]
    for i, j in cells:
        out[i, j] = color
    return len(cells)


def color_rays(x, dirs):
    """dirs: {colour: [directions]}. Each object of that colour shoots a ray from its unique extreme cell along each."""
    bg = bg_of(x)
    out = x.copy()
    for c, m in objects(x, bg, diag=True, by_color=True):
        for d in dirs.get(c, ()):
            pts = np.argwhere(m)
            proj = pts @ np.array(d)
            top = pts[proj == proj.max()]
            if len(top) != 1:
                if d[0] and d[1]:
                    return None
                for r, cc in top:          # straight rays from a flat side: every cell of that side
                    _ray(out, x, bg, r, cc, d, c)
                continue
            _ray(out, x, bg, top[0][0], top[0][1], d, c)
    return out


def fit_color_rays(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    if not all(x.shape == y.shape for x, y in zip(xs, ys)):
        return
    colors = set().union(*[set(np.unique(x).tolist()) for x in xs]) - {bg_of(xs[0])}
    dirs = {}
    for c in colors:
        ok = []
        for d in DIRS8:
            good = True
            for x, y in zip(xs, ys):
                p = color_rays(x, {c: [d]})
                if p is None or not (y[(p != x)] == c).all() or not (p != x).any() and (x == c).any() and ((y == c) & (x != c)).any():
                    good = False
                    break
            if good and any((color_rays(x, {c: [d]}) != x).any() for x in xs):
                ok.append(d)
        if ok:
            dirs[c] = ok
    if dirs:
        run = lambda x, dirs=dirs: color_rays(x, dirs)
        if all((p := run(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
            yield f'color-rays({ {k: v for k, v in dirs.items()} })', run


def tip_rays(x):
    """A cell attached to its object only diagonally (a tip) shoots a ray away from the body."""
    bg = bg_of(x)
    out = x.copy()
    drew = False
    for c, m in objects(x, bg, diag=True, by_color=False):
        for r, cc in np.argwhere(m):
            nb = [(dr, dc) for dr, dc in DIRS8 if 0 <= r + dr < x.shape[0] and 0 <= cc + dc < x.shape[1] and m[r + dr, cc + dc]]
            if len(nb) == 1 and nb[0][0] and nb[0][1] and m.sum() > 2:
                drew |= _ray(out, x, bg, r, cc, (-nb[0][0], -nb[0][1]), x[r, cc]) > 0
    return out if drew else None


def wall_rays(x, modes):
    """modes: {colour: 'to' | 'away'}. Single pixels of that colour draw a line to the wall (the largest object) or
    from themselves away from it to the border."""
    bg = bg_of(x)
    objs = objects(x, bg, diag=True, by_color=True)
    if len(objs) < 2:
        return None
    wall = max(objs, key=lambda o: o[1].sum())[1]
    r0, r1, c0, c1 = bbox(wall)
    out = x.copy()
    for c, m in objs:
        if m is wall or c not in modes:
            continue
        for r, cc in np.argwhere(m):
            if r1 < r or r < r0:
                d = (-1, 0) if r > r1 else (1, 0)
                if not (c0 <= cc <= c1):
                    continue
            elif cc > c1 or cc < c0:
                d = (0, -1) if cc > c1 else (0, 1)
            else:
                continue
            if modes[c] == 'away':
                d = (-d[0], -d[1])
            _ray(out, x, bg, r, cc, d, c)
    return out


def fit_more_rays(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    if not all(x.shape == y.shape for x, y in zip(xs, ys)):
        return
    if all((p := tip_rays(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
        yield 'tip-rays', tip_rays
        return
    colors = sorted(set().union(*[set(np.unique(x).tolist()) for x in xs]) - {bg_of(xs[0])})
    if len(colors) > 4:
        return
    import itertools
    for combo in itertools.product((None, 'to', 'away'), repeat=len(colors)):
        modes = {c: m for c, m in zip(colors, combo) if m}
        if not modes:
            continue
        run = lambda x, modes=modes: wall_rays(x, modes)
        if all((p := run(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
            yield f'wall-rays({modes})', run
            return


# ------------------------------------------------------------------ 11. row pattern completion
def complete_rows(x):
    """A full row is the template; a row that starts like it under a colour mapping is completed with that mapping."""
    bg = bg_of(x)
    full = [i for i in range(x.shape[0]) if (x[i] != bg).all()]
    if not full:
        return None
    out = x.copy()
    did = False
    for i in range(x.shape[0]):
        if i in full or (x[i] == bg).all():
            continue
        nz = np.flatnonzero(x[i] != bg)
        if nz[0] != 0 or (np.diff(nz) != 1).any():
            return None
        n = nz[-1] + 1
        done = False
        for t in full:
            T = x[t]
            mp = {}
            if all(mp.setdefault(int(a), int(b)) == int(b) for a, b in zip(T[:n], x[i, :n])):
                if len(set(mp.values())) == len(mp) and all(int(a) in mp for a in T):
                    out[i] = [mp[int(a)] for a in T]
                    done = did = True
                    break
        if not done:
            return None
    return out if did else None


def fit_complete_rows(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    if not all(x.shape == y.shape for x, y in zip(xs, ys)):
        return
    for tr in (False, True):
        def run(x, tr=tr):
            p = complete_rows(x.T if tr else x)
            return None if p is None else (p.T if tr else p)
        if all((p := run(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
            yield f'complete-rows(transposed={tr})', run
            return


# ------------------------------------------------------------------ 12. an L-shaped path between two pixels
def l_path(x, a, b, color, hfirst):
    pa, pb = np.argwhere(x == a), np.argwhere(x == b)
    if len(pa) != 1 or len(pb) != 1:
        return None
    (r1, c1), (r2, c2) = pa[0], pb[0]
    out = x.copy()
    cells = []
    if hfirst:
        step = 1 if c2 > c1 else -1
        cells += [(r1, c) for c in range(c1 + step, c2 + step, step)] if c1 != c2 else []
        step = 1 if r2 > r1 else -1
        cells += [(r, c2) for r in range(r1 + step, r2, step)] if r1 != r2 else []
    else:
        step = 1 if r2 > r1 else -1
        cells += [(r, c1) for r in range(r1 + step, r2 + step, step)] if r1 != r2 else []
        step = 1 if c2 > c1 else -1
        cells += [(r2, c) for c in range(c1 + step, c2, step)] if c1 != c2 else []
    for r, c in cells:
        if (r, c) != (r2, c2):
            out[r, c] = color
    return out


def fit_l_path(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    if not all(x.shape == y.shape for x, y in zip(xs, ys)):
        return
    new = set()
    for x, y in zip(xs, ys):
        new |= set(np.unique(y[x != y]).tolist())
    if len(new) != 1:
        return
    color = new.pop()
    cols = sorted(set.intersection(*[set(np.unique(x).tolist()) for x in xs]) - {bg_of(xs[0])})
    for a in cols:
        for b in cols:
            if a == b:
                continue
            for hf in (True, False):
                run = lambda x, a=a, b=b, hf=hf: l_path(x, a, b, color, hf)
                if all((p := run(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
                    yield f'l-path({a}->{b},h_first={hf})', run
                    return


# ------------------------------------------------------------------ 13. small answers about objects and panels
def panels(x):
    """Panels between full divider lines, as a grid of sub-arrays [[...]], or None."""
    bg = bg_of(x)
    sep = separators(x, bg)
    rows = [i for i in range(x.shape[0]) if sep[i].all()]
    cols = [j for j in range(x.shape[1]) if sep[:, j].all()]
    if not rows and not cols:
        return None

    def spans(n, cuts):
        out, s = [], 0
        for k in cuts + [n]:
            if k > s:
                out.append((s, k))
            s = k + 1
        return out
    rs, cs = spans(x.shape[0], rows), spans(x.shape[1], cols)
    return [[x[a:b, c:d] for c, d in cs] for a, b in rs]


def panel_summary(x, k, mode, on, off):
    P = panels(x)
    if P is None:
        return None
    bg = bg_of(x)
    sep_c = set(np.unique(x[separators(x, bg)]).tolist())
    out = np.full((len(P), len(P[0])), off)
    for i, row in enumerate(P):
        for j, p in enumerate(row):
            n = int(((p != bg) & ~np.isin(p, list(sep_c))).sum())
            if (mode == 'eq' and n == k) or (mode == 'ge' and n >= k):
                out[i, j] = on
    return out


def fit_panel_summary(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    if not all(y.shape[0] <= 5 and y.shape[1] <= 5 for y in ys) or panels(xs[0]) is None:
        return
    vals = set().union(*[set(np.unique(y).tolist()) for y in ys])
    if len(vals) != 2:
        return
    for on in vals:
        off = (vals - {on}).pop()
        for mode in ('eq', 'ge'):
            for k in range(1, 6):
                run = lambda x, k=k, mode=mode, on=on, off=off: panel_summary(x, k, mode, on, off)
                if all((p := run(x)) is not None and p.shape == y.shape and (p == y).all() for x, y in zip(xs, ys)):
                    yield f'panel-summary({mode}{k})', run
                    return


def _has_hole(m):
    return ndimage.binary_fill_holes(m).sum() > m.sum()


def pick_color(x, how):
    bg = bg_of(x)
    objs = objects(x, bg, diag=False, by_color=True)
    if how == 'hole':
        hits = {c for c, m in objs if _has_hole(m)}
    elif how == 'no-hole':
        hits = {c for c, m in objs if not _has_hole(m)}
    else:
        return None
    return np.array([[hits.pop()]]) if len(hits) == 1 else None


def count_diagonal(x, color):
    n = len(objects(x, bg_of(x), diag=True, by_color=False))
    if not 0 < n <= 30:
        return None
    out = np.full((n, n), bg_of(x))
    np.fill_diagonal(out, color)
    return out


def assemble_corners(x):
    """Four 2x2 L pieces (three cells each) go to the corner their missing cell points away from."""
    bg = bg_of(x)
    objs = objects(x, bg, diag=True, by_color=True)
    if len(objs) != 4:
        return None
    k = None
    out = None
    for c, m in objs:
        r0, r1, c0, c1 = bbox(m)
        piece = x[r0:r1 + 1, c0:c1 + 1]
        if k is None:
            k = piece.shape[0]
            out = np.full((2 * k, 2 * k), bg)
        if piece.shape != (k, k):
            return None
        empty = np.argwhere(piece == bg)
        if len(empty) == 0:
            return None
        er, ec = empty.mean(0)
        qr = 0 if er > (k - 1) / 2 else 1          # the gap faces the centre of the square
        qc = 0 if ec > (k - 1) / 2 else 1
        slot = out[qr * k:(qr + 1) * k, qc * k:(qc + 1) * k]
        if (slot != bg).any():
            return None
        slot[:] = piece
    return out


def crop_shape_freq(x, most):
    bg = bg_of(x)
    objs = objects(x, bg, diag=True, by_color=True)
    keys = Counter()
    pics = {}
    for c, m in objs:
        r0, r1, c0, c1 = bbox(m)
        p = np.where(m[r0:r1 + 1, c0:c1 + 1], x[r0:r1 + 1, c0:c1 + 1], bg)
        key = (p.shape, p.tobytes())
        keys[key] += 1
        pics[key] = p
    if len(keys) < 2:
        return None
    ranked_ = keys.most_common()
    if most:
        if ranked_[0][1] == ranked_[1][1]:
            return None
        return pics[ranked_[0][0]]
    if ranked_[-1][1] == ranked_[-2][1]:
        return None
    return pics[ranked_[-1][0]]


def crop_largest(x):
    bg = bg_of(x)
    objs = objects(x, bg, diag=True, by_color=True)
    if len(objs) < 2:
        return None
    s = sorted(objs, key=lambda o: -o[1].sum())
    if s[0][1].sum() == s[1][1].sum():
        return None
    r0, r1, c0, c1 = bbox(s[0][1])
    return x[r0:r1 + 1, c0:c1 + 1]


def stripe_order(x, vertical):
    """The colours in the order they appear across the grid (by mean column, or mean row), one cell each."""
    cs = [c for c in np.unique(x).tolist()]
    if len(cs) < 2:
        return None
    if vertical == 'auto':              # stripes across the rows give a column, stripes across the columns a row
        spread = [np.ptp([np.argwhere(x == c)[:, ax].mean() for c in cs]) for ax in (0, 1)]
        vertical = spread[0] > spread[1]
    pos = {c: np.argwhere(x == c)[:, 0 if vertical else 1].mean() for c in cs}
    order = sorted(cs, key=lambda c: pos[c])
    if len(set(round(v, 3) for v in pos.values())) != len(pos):
        return None
    g = np.array(order)[:, None]
    return g if vertical else g.T


def crop_most_of(x, color, most):
    """Crop the object (all colours together) with the most (fewest) cells of `color`."""
    bg = 0 if (x == 0).any() and color != 0 else bg_of(x)      # big objects can outnumber the black background
    objs = objects(x, bg, diag=True, by_color=False)
    if len(objs) < 2:
        return None
    counts = [int((x[m] == color).sum()) for _, m in objs]
    k = max(counts) if most else min(counts)
    if counts.count(k) != 1:
        return None
    r0, r1, c0, c1 = bbox(objs[counts.index(k)][1])
    return x[r0:r1 + 1, c0:c1 + 1]


def max_size_columns(x):
    """The largest objects (all tied), left to right, each as a column of its colour as tall as its size."""
    bg = bg_of(x)
    objs = objects(x, bg, diag=True, by_color=True)
    if not objs:
        return None
    k = max(m.sum() for _, m in objs)
    top = sorted([(bbox(m)[2], c) for c, m in objs if m.sum() == k])
    return np.array([[c for _, c in top]] * int(k))


def count_row(x):
    bg = bg_of(x)
    cs = set(np.unique(x).tolist()) - {bg}
    if len(cs) != 1:
        return None
    c = cs.pop()
    n = int((x == c).sum())
    return np.full((1, n), c)


def fit_small_answers(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    tries = [('pick-color(hole)', lambda x: pick_color(x, 'hole')), ('pick-color(no-hole)', lambda x: pick_color(x, 'no-hole')),
             ('stripe-order(h)', lambda x: stripe_order(x, False)), ('stripe-order(v)', lambda x: stripe_order(x, True)),
             ('stripe-order(auto)', lambda x: stripe_order(x, 'auto')), ('max-size-columns', max_size_columns),
             ('assemble-corners', assemble_corners), ('crop-common-shape', lambda x: crop_shape_freq(x, True)),
             ('crop-rare-shape', lambda x: crop_shape_freq(x, False)), ('crop-largest', crop_largest)]
    for c in sorted(set().union(*[set(np.unique(x).tolist()) for x in xs]) - {bg_of(xs[0])}):
        for most in (True, False):
            tries.append((f'crop-most-of({c},{most})', lambda x, c=c, most=most: crop_most_of(x, c, most)))
    diag_c = set().union(*[set(np.unique(y).tolist()) for y in ys]) - {bg_of(xs[0])}
    if len(diag_c) == 1:
        c = diag_c.pop()
        tries.append((f'count-diagonal({c})', lambda x, c=c: count_diagonal(x, c)))
    for name, run in tries:
        if all((p := run(x)) is not None and p.shape == y.shape and (p == y).all() for x, y in zip(xs, ys)):
            yield name, run
            return


# ------------------------------------------------------------------ 14. whole-grid object moves
def panel_fill(x, fill_with):
    """The panel with the most marked cells is filled completely; the others are cleared."""
    bg = bg_of(x)
    sep = separators(x, bg)
    if not sep.any():
        return None
    lab, n = ndimage.label(~sep, FOUR)
    counts = [int(((x != bg) & (lab == k)).sum()) for k in range(1, n + 1)]
    top = max(counts)
    if top == 0:
        return None
    out = x.copy()
    for k, cnt in enumerate(counts, 1):
        m = lab == k
        if cnt == top:
            cs = Counter(x[m & (x != bg)].tolist())
            out[m] = cs.most_common(1)[0][0] if fill_with == 'own' else fill_with
        else:
            out[m] = bg
    return out


def collapse_to_block(x):
    """Single pixels around a 2x2 block replace its cells: each goes to the block cell on its side (by quadrant)."""
    bg = bg_of(x)
    objs = objects(x, bg, diag=True, by_color=True)
    blocks = [o for o in objs if o[1].sum() == 4 and (lambda b: b[1] - b[0] == 1 and b[3] - b[2] == 1)(bbox(o[1]))]
    singles = [o for o in objs if o[1].sum() == 1]
    if len(blocks) != 1 or len(singles) != 4:
        return None
    r0, _, c0, _ = bbox(blocks[0][1])
    out = np.full_like(x, bg)
    used = set()
    for c, m in singles:
        r, cc = np.argwhere(m)[0]
        cell = (r0 + (r > r0), c0 + (cc > c0))
        if cell in used:
            return None
        used.add(cell)
        out[cell] = c
    return out


def shift_by_size(x, d):
    """Each object moves along d by its own height (vertical) or width (horizontal)."""
    bg = bg_of(x)
    out = np.full_like(x, bg)
    h, w = x.shape
    for c, m in objects(x, bg, diag=True, by_color=False):
        r0, r1, c0, c1 = bbox(m)
        k = (r1 - r0 + 1) if d[0] else (c1 - c0 + 1)
        rr, cc = np.where(m)
        nr, nc = rr + d[0] * k, cc + d[1] * k
        if (nr < 0).any() or (nr >= h).any() or (nc < 0).any() or (nc >= w).any():
            return None
        out[nr, nc] = x[rr, cc]
    return out


def align_to(x, ref, axis, edge):
    """Every object moves (along the other axis) so its top (left) edge, centre or bottom (right) edge lines up with
    the reference colour's object."""
    bg = bg_of(x)
    objs = objects(x, bg, diag=True, by_color=True)
    refs = [m for c, m in objs if c == ref]
    if len(refs) != 1:
        return None
    a0, a1, b0, b1 = bbox(refs[0])
    out = np.full_like(x, bg)
    h, w = x.shape
    for c, m in objs:
        r0, r1, c0, c1 = bbox(m)
        if axis == 0:
            k = {'start': a0 - r0, 'end': a1 - r1, 'mid': (a0 + a1 - r0 - r1) // 2}[edge]
            dr, dc = k, 0
        else:
            k = {'start': b0 - c0, 'end': b1 - c1, 'mid': (b0 + b1 - c0 - c1) // 2}[edge]
            dr, dc = 0, k
        rr, cc = np.where(m)
        if (rr + dr < 0).any() or (rr + dr >= h).any() or (cc + dc < 0).any() or (cc + dc >= w).any():
            return None
        out[rr + dr, cc + dc] = x[rr, cc]
    return out


def fit_object_moves(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    if not all(x.shape == y.shape for x, y in zip(xs, ys)):
        return
    tries = [('collapse-to-block', collapse_to_block)]
    tries += [(f'shift-by-size({d})', lambda x, d=d: shift_by_size(x, d)) for d in ((-1, 0), (1, 0), (0, -1), (0, 1))]
    fills = set().union(*[set(np.unique(y).tolist()) for y in ys])
    tries += [(f'panel-fill({f})', lambda x, f=f: panel_fill(x, f)) for f in ['own'] + sorted(fills)]
    colors = sorted(set.intersection(*[set(np.unique(x).tolist()) for x in xs]) - {bg_of(xs[0])})
    for ref in colors:
        for axis in (0, 1):
            for edge in ('start', 'end', 'mid'):
                tries.append((f'align({ref},{axis},{edge})', lambda x, ref=ref, axis=axis, edge=edge: align_to(x, ref, axis, edge)))
    for name, run in tries:
        if all((p := run(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
            yield name, run
            return


# ------------------------------------------------------------------ 15. filling with a new colour
def open_lines(x, color):
    """Rows and columns whose inside (between the first and last column / row) is all background are painted."""
    bg = bg_of(x)
    out = x.copy()
    did = False
    for i in range(x.shape[0]):
        if (x[i, 1:-1] == bg).all():
            out[i, 1:-1] = color
            did = True
    for j in range(x.shape[1]):
        if (x[1:-1, j] == bg).all():
            out[1:-1, j] = color
            did = True
    return out if did else None


def center_cross(x, color):
    """Through the centre of every object, a full row and column of `color` over the background."""
    bg = bg_of(x)
    out = x.copy()
    objs = objects(x, bg, diag=True, by_color=True)
    if not objs:
        return None
    for c, m in objs:
        r0, r1, c0, c1 = bbox(m)
        if (r0 + r1) % 2 or (c0 + c1) % 2:
            return None
        r, cc = (r0 + r1) // 2, (c0 + c1) // 2
        row, col = out[r, :], out[:, cc]
        row[x[r, :] == bg] = color
        col[x[:, cc] == bg] = color
    return out


def fill_holes_if(x, color, square):
    bg = bg_of(x)
    out = x.copy()
    lab, n = ndimage.label(x == bg, FOUR)
    border = set(lab[0].tolist()) | set(lab[-1].tolist()) | set(lab[:, 0].tolist()) | set(lab[:, -1].tolist())
    did = False
    for k in range(1, n + 1):
        if k in border:
            continue
        m = lab == k
        r0, r1, c0, c1 = bbox(m)
        is_sq = (r1 - r0 == c1 - c0) and m.sum() == (r1 - r0 + 1) ** 2
        if not square or is_sq:
            out[m] = color
            did = True
    return out if did else None


def region_extremes(x, big_c, small_c):
    """Of the background regions cut off by walls, the largest gets big_c and the smallest small_c."""
    bg = bg_of(x) if bg_of(x) == 0 or not (x == 0).any() else 0
    lab, n = ndimage.label(x == bg, FOUR)
    if n < 2:
        return None
    sizes = ndimage.sum(np.ones_like(x), lab, range(1, n + 1))
    out = x.copy()
    for k in np.flatnonzero(sizes == sizes.max()) + 1:
        out[lab == k] = big_c
    for k in np.flatnonzero(sizes == sizes.min()) + 1:
        out[lab == k] = small_c
    return out


def midpoint_plus(x, color):
    bg = bg_of(x)
    for c in set(np.unique(x).tolist()) - {bg}:
        pts = np.argwhere(x == c)
        if len(pts) == 2 and ((pts[0] + pts[1]) % 2 == 0).all():
            r, cc = (pts[0] + pts[1]) // 2
            out = x.copy()
            for dr, dc in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
                if 0 <= r + dr < x.shape[0] and 0 <= cc + dc < x.shape[1]:
                    out[r + dr, cc + dc] = color
            return out
    return None


def fit_new_color_fills(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    if not all(x.shape == y.shape for x, y in zip(xs, ys)):
        return
    new = set()
    for x, y in zip(xs, ys):
        new |= set(np.unique(y[x != y]).tolist())
    tries = []
    if len(new) == 1:
        c = next(iter(new))
        tries += [(f'open-lines({c})', lambda x, c=c: open_lines(x, c)), (f'center-cross({c})', lambda x, c=c: center_cross(x, c)),
                  (f'fill-square-holes({c})', lambda x, c=c: fill_holes_if(x, c, True)), (f'midpoint-plus({c})', lambda x, c=c: midpoint_plus(x, c))]
    if len(new) == 2:
        a, b = sorted(new)
        tries += [(f'region-extremes({a},{b})', lambda x, a=a, b=b: region_extremes(x, a, b)),
                  (f'region-extremes({b},{a})', lambda x, a=a, b=b: region_extremes(x, b, a))]
    for name, run in tries:
        if all((p := run(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
            yield name, run
            return


FAMILIES = (fit_symmetry, fit_move, fit_attach, fit_stamp, fit_rays, fit_recolor, fit_denoise, fit_ranked, fit_border_lines,
            fit_more_rays, fit_color_rays, fit_complete_rows, fit_l_path, fit_panel_summary, fit_small_answers, fit_object_moves,
            fit_new_color_fills)


# ------------------------------------------------------------------ 16. copies: mirrors, frames, bands, panels, floods, self-tiling
def mirror_about(x, anchor_c):
    """Every other object is mirrored across the anchor object's centre, left-right, up-down and both."""
    bg = bg_of(x)
    am = x == anchor_c
    if not am.any():
        return None
    r0, r1, c0, c1 = bbox(am)
    sr, sc = r0 + r1, c0 + c1          # twice the centre
    out = x.copy()
    h, w = x.shape
    for r, c in np.argwhere((x != bg) & ~am):
        for rr, cc in ((r, sc - c), (sr - r, c), (sr - r, sc - c)):
            if not (0 <= rr < h and 0 <= cc < w):
                return None
            if out[rr, cc] == bg:
                out[rr, cc] = x[r, c]
    return out


def frame_in_markers(x, mk):
    """Four marker pixels: a rectangle just inside them, in the colour of the other object."""
    bg = bg_of(x)
    pts = np.argwhere(x == mk)
    others = set(np.unique(x).tolist()) - {bg, mk}
    if len(pts) != 4 or len(others) != 1:
        return None
    c = others.pop()
    rs, cs = sorted(pts[:, 0]), sorted(pts[:, 1])
    top, bot, left, right = rs[0] + 1, rs[-1] - 1, cs[0] + 1, cs[-1] - 1
    if bot <= top or right <= left:
        return None
    out = x.copy()
    for r in range(top, bot + 1):
        for cc in (left, right):
            if out[r, cc] == bg:
                out[r, cc] = c
    for cc in range(left, right + 1):
        for r in (top, bot):
            if out[r, cc] == bg:
                out[r, cc] = c
    return out


def band_repeat(x):
    """The band of non-background rows repeats up and down the grid with its own height as the period."""
    bg = bg_of(x)
    rows = np.flatnonzero((x != bg).any(1))
    if not len(rows) or (np.diff(rows) != 1).any():
        return None
    r0, r1 = rows[0], rows[-1]
    hgt = r1 - r0 + 1
    band = x[r0:r1 + 1]
    out = x.copy()
    for r in range(x.shape[0]):
        out[r] = band[(r - r0) % hgt]
    return out


def panel_replicate(x):
    """Panels between dividers: the one non-empty panel is copied into every empty one."""
    bg = bg_of(x)
    sep = separators(x, bg)
    if not sep.any():
        return None
    lab, n = ndimage.label(~sep, FOUR)
    boxes = [bbox(lab == k) for k in range(1, n + 1)]
    full = [b for b in boxes if (x[b[0]:b[1] + 1, b[2]:b[3] + 1] != bg).any()]
    if len(full) != 1:
        return None
    a0, a1, b0, b1 = full[0]
    src = x[a0:a1 + 1, b0:b1 + 1]
    out = x.copy()
    for r0, r1, c0, c1 in boxes:
        if (r1 - r0, c1 - c0) != (a1 - a0, b1 - b0):
            return None
        out[r0:r1 + 1, c0:c1 + 1] = src
    return out


def flood_from_seed(x, seed_c, four):
    """Background regions touching a seed pixel of seed_c are filled with seed_c."""
    bg = bg_of(x)
    lab, n = ndimage.label(x == bg, FOUR if four else EIGHT)
    out = x.copy()
    seeds = ndimage.binary_dilation(x == seed_c, FOUR if four else EIGHT)
    hit = set(np.unique(lab[seeds & (lab > 0)]).tolist())
    if not hit:
        return None
    out[np.isin(lab, list(hit))] = seed_c
    return out


def self_tile(x):
    """A k x k shape inside a (k*k) x (k*k) grid: a copy of the shape is put at each block where the shape has a cell."""
    bg = bg_of(x)
    m = x != bg
    if not m.any():
        return None
    r0, r1, c0, c1 = bbox(m)
    k = r1 - r0 + 1
    if c1 - c0 + 1 != k or x.shape != (k * k, k * k):
        return None
    shape = x[r0:r1 + 1, c0:c1 + 1]
    out = np.full_like(x, bg)
    for i in range(k):
        for j in range(k):
            if shape[i, j] != bg:
                out[i * k:(i + 1) * k, j * k:(j + 1) * k] = shape
    return out


def fit_copies(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    if not all(x.shape == y.shape for x, y in zip(xs, ys)):
        return
    tries = [('band-repeat', band_repeat), ('panel-replicate', panel_replicate), ('self-tile', self_tile)]
    colors = sorted(set.intersection(*[set(np.unique(x).tolist()) for x in xs]) - {bg_of(xs[0])})
    for c in colors:
        tries += [(f'mirror-about({c})', lambda x, c=c: mirror_about(x, c)), (f'frame-in-markers({c})', lambda x, c=c: frame_in_markers(x, c)),
                  (f'flood-from({c},4)', lambda x, c=c: flood_from_seed(x, c, True)), (f'flood-from({c},8)', lambda x, c=c: flood_from_seed(x, c, False))]
    for name, run in tries:
        if all((p := run(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
            yield name, run
            return


# ------------------------------------------------------------------ 17. objects recoloured (or deleted) by one property
def _canon(m):
    """The object's shape up to rotation and mirroring."""
    r0, r1, c0, c1 = bbox(m)
    p = m[r0:r1 + 1, c0:c1 + 1]
    return min((v.shape, v.tobytes()) for v in (p, np.rot90(p), np.rot90(p, 2), np.rot90(p, 3),
                                                  np.fliplr(p), np.flipud(p), p.T, np.rot90(p, 2).T))


def object_features(x, objs):
    """{feature name: [value per object]}"""
    h, w = x.shape
    sizes = [int(m.sum()) for _, m in objs]
    order_desc = {s: i for i, s in enumerate(sorted(set(sizes), reverse=True))}
    order_asc = {s: i for i, s in enumerate(sorted(set(sizes)))}
    shapes = [(bbox(m)[1] - bbox(m)[0] + 1, bbox(m)[3] - bbox(m)[2] + 1) for _, m in objs]
    raw = []
    for _, m in objs:
        r0, r1, c0, c1 = bbox(m)
        raw.append((m[r0:r1 + 1, c0:c1 + 1].shape, m[r0:r1 + 1, c0:c1 + 1].tobytes()))
    canon = [_canon(m) for _, m in objs]
    holes = []
    for _, m in objs:
        f = ndimage.binary_fill_holes(m) & ~m
        holes.append(int(ndimage.label(f, FOUR)[1]))
    feats = dict(
        size=sizes, rank_desc=[order_desc[s] for s in sizes], rank_asc=[order_asc[s] for s in sizes],
        holes=holes, has_hole=[k > 0 for k in holes], bbox=shapes, shape=raw, canon=canon,
        color=[c for c, _ in objs], border=[bool(m[0].any() or m[-1].any() or m[:, 0].any() or m[:, -1].any()) for _, m in objs],
        is_rect=[int(m.sum()) == a * b for (a, b), (_, m) in zip(shapes, objs)],
        dup=[min(raw.count(k), 3) for k in raw], dup_canon=[min(canon.count(k), 3) for k in canon],
        largest=[s == max(sizes) for s in sizes], smallest=[s == min(sizes) for s in sizes],
        single=[s == 1 for s in sizes], size_small=[min(s, 4) for s in sizes],
    )
    return feats


def _obj_examples(x, y, diag, by_color):
    bg = bg_of(x)
    objs = objects(x, bg, diag=diag, by_color=by_color)
    if not objs or len(objs) > 60:
        return None
    covered = np.zeros_like(x, bool)
    targets = []
    for c, m in objs:
        covered |= m
        vals = np.unique(y[m])
        if len(vals) != 1:
            return None
        targets.append(int(vals[0]))
    if (x[~covered] != y[~covered]).any():
        return None
    return objs, targets


def fit_object_recolor(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    if not all(x.shape == y.shape for x, y in zip(xs, ys)) or all((x == y).all() for x, y in zip(xs, ys)):
        return
    for diag in (True, False):
        for by_color in (True, False):
            exs = [_obj_examples(x, y, diag, by_color) for x, y in zip(xs, ys)]
            if any(e is None for e in exs):
                continue
            feats = [object_features(x, objs) for x, (objs, _) in zip(xs, exs)]
            for name in feats[0]:
                table, ok, keep_same = {}, True, True
                for f, (objs, tg) in zip(feats, exs):
                    for v, (c, _), t in zip(f[name], objs, tg):
                        # the target is either a fixed colour or 'keep' (the object's own colour)
                        want = 'keep' if t == c else t
                        if table.setdefault(v, want) != want:
                            ok = False
                            break
                    if not ok:
                        break
                if not ok or len(set(table.values())) < 2 and 'keep' in table.values():
                    continue
                if all(v == 'keep' for v in table.values()):
                    continue

                def run(x, name=name, table=dict(table), diag=diag, by_color=by_color):
                    bg = bg_of(x)
                    objs = objects(x, bg, diag=diag, by_color=by_color)
                    if not objs:
                        return None
                    f = object_features(x, objs)[name]
                    out = x.copy()
                    for v, (c, m) in zip(f, objs):
                        if v not in table:
                            return None
                        if table[v] != 'keep':
                            out[m] = table[v]
                    return out
                if all((p := run(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
                    yield f'object-recolor({name},diag={diag},by_color={by_color})', run
                    return


def _crop(x, m, masked):
    r0, r1, c0, c1 = bbox(m)
    if masked:
        return np.where(m[r0:r1 + 1, c0:c1 + 1], x[r0:r1 + 1, c0:c1 + 1], bg_of(x))
    return x[r0:r1 + 1, c0:c1 + 1]


def _pick(vals, rule):
    """Index of the one object the rule selects, or None."""
    if rule[0] == 'odd':                  # the only object whose value no other object shares
        cnt = Counter(map(repr, vals))
        hits = [i for i, v in enumerate(vals) if cnt[repr(v)] == 1]
        return hits[0] if len(hits) == 1 and len(vals) > 2 else None
    if rule[0] == 'eq':
        hits = [i for i, v in enumerate(vals) if repr(v) == rule[1]]
        return hits[0] if len(hits) == 1 else None
    if rule[0] in ('max', 'min'):
        try:
            k = max(vals) if rule[0] == 'max' else min(vals)
        except TypeError:
            return None
        hits = [i for i, v in enumerate(vals) if v == k]
        return hits[0] if len(hits) == 1 else None


def fit_crop_select(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    if any(y.size >= x.size for x, y in zip(xs, ys)):
        return
    for diag in (True, False):
        for by_color in (False, True):
            objss = [objects(x, bg_of(x), diag=diag, by_color=by_color) for x in xs]
            if any(not 2 <= len(o) <= 40 for o in objss):
                continue
            feats = [object_features(x, o) for x, o in zip(xs, objss)]
            for masked in (False, True):
                # which object is the answer in each demonstration
                idx = []
                for x, y, o in zip(xs, ys, objss):
                    hit = [i for i, (_, m) in enumerate(o) if _crop(x, m, masked).shape == y.shape and (_crop(x, m, masked) == y).all()]
                    idx.append(hit[0] if len(hit) == 1 else None)
                if None in idx:
                    continue
                for name in feats[0]:
                    vals = [f[name] for f in feats]
                    rules = [('odd',), ('max',), ('min',)]
                    target = {repr(v[i]) for v, i in zip(vals, idx)}
                    if len(target) == 1:
                        rules.append(('eq', target.pop()))
                    for rule in rules:
                        if all(_pick(v, rule) == i for v, i in zip(vals, idx)):
                            def run(x, name=name, rule=rule, diag=diag, by_color=by_color, masked=masked):
                                o = objects(x, bg_of(x), diag=diag, by_color=by_color)
                                if len(o) < 2:
                                    return None
                                i = _pick(object_features(x, o)[name], rule)
                                return None if i is None else _crop(x, o[i][1], masked)
                            yield f'crop-select({name},{rule[0]},masked={masked})', run
                            return


def fit_object_recolor2(pairs):
    """As object-recolor, keyed by a pair of properties; only when every key seen in the test was seen in the
    demonstrations (checked at run time) and at least 3 demonstrations agree."""
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    if len(pairs) < 3 or not all(x.shape == y.shape for x, y in zip(xs, ys)):
        return
    names = ('size', 'holes', 'bbox', 'color', 'border', 'is_rect', 'canon', 'largest', 'smallest')
    for diag in (True, False):
        for by_color in (True, False):
            exs = [_obj_examples(x, y, diag, by_color) for x, y in zip(xs, ys)]
            if any(e is None for e in exs):
                continue
            feats = [object_features(x, objs) for x, (objs, _) in zip(xs, exs)]
            for i, a in enumerate(names):
                for b in names[i + 1:]:
                    table, ok = {}, True
                    for f, (objs, tg) in zip(feats, exs):
                        for va, vb, (c, _), t in zip(f[a], f[b], objs, tg):
                            want = 'keep' if t == c else t
                            if table.setdefault((repr(va), repr(vb)), want) != want:
                                ok = False
                                break
                        if not ok:
                            break
                    if not ok or all(v == 'keep' for v in table.values()) or len(table) > 12:
                        continue

                    def run(x, a=a, b=b, table=dict(table), diag=diag, by_color=by_color):
                        objs = objects(x, bg_of(x), diag=diag, by_color=by_color)
                        if not objs:
                            return None
                        f = object_features(x, objs)
                        out = x.copy()
                        for va, vb, (c, m) in zip(f[a], f[b], objs):
                            t = table.get((repr(va), repr(vb)))
                            if t is None:
                                return None
                            if t != 'keep':
                                out[m] = t
                        return out
                    if all((p := run(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
                        yield f'object-recolor2({a},{b})', run
                        return


IN_PLACE = {'flipx': np.fliplr, 'flipy': np.flipud, 'rot180': lambda p: np.rot90(p, 2), 'transpose': lambda p: p.T,
            'rot90': lambda p: np.rot90(p, -1), 'rot270': lambda p: np.rot90(p, 1)}


def objects_in_place(x, op, diag, by_color):
    """Every object is replaced by its own flipped / turned picture inside its bounding box."""
    bg = bg_of(x)
    out = x.copy()
    objs = objects(x, bg, diag=diag, by_color=by_color)
    if len(objs) < 2:
        return None                 # one object filling the grid is a whole-grid flip, left to the program search
    for c, m in objs:
        r0, r1, c0, c1 = bbox(m)
        p = np.where(m[r0:r1 + 1, c0:c1 + 1], x[r0:r1 + 1, c0:c1 + 1], bg)
        q = IN_PLACE[op](p)
        if q.shape != p.shape:
            return None
        region = out[r0:r1 + 1, c0:c1 + 1]
        region[m[r0:r1 + 1, c0:c1 + 1]] = bg
        region[q != bg] = q[q != bg]
    return out


def object_gravity(x, d, diag):
    """Whole objects fall along d until they meet the border or an object that has already landed."""
    bg = bg_of(x)
    objs = objects(x, bg, diag=diag, by_color=False)
    if not objs:
        return None
    lead = np.array(d)
    objs.sort(key=lambda o: -(np.argwhere(o[1]) @ lead).max())          # those nearest the wall land first
    out = np.full_like(x, bg)
    taken = np.zeros_like(x, bool)
    h, w = x.shape
    for c, m in objs:
        rr, cc = np.where(m)
        k = 0
        while True:
            nr, nc = rr + d[0] * (k + 1), cc + d[1] * (k + 1)
            if (nr < 0).any() or (nr >= h).any() or (nc < 0).any() or (nc >= w).any() or taken[nr, nc].any():
                break
            k += 1
        nr, nc = rr + d[0] * k, cc + d[1] * k
        out[nr, nc] = x[rr, cc]
        taken[nr, nc] = True
    return out


def fit_object_transforms(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    if not all(x.shape == y.shape for x, y in zip(xs, ys)) or all((x == y).all() for x, y in zip(xs, ys)):
        return
    tries = [(f'in-place({op},{dg},{bc})', lambda x, op=op, dg=dg, bc=bc: objects_in_place(x, op, dg, bc))
             for op in IN_PLACE for dg in (True, False) for bc in (False, True)]
    tries += [(f'object-gravity({d},{dg})', lambda x, d=d, dg=dg: object_gravity(x, d, dg))
              for d in ((1, 0), (-1, 0), (0, 1), (0, -1)) for dg in (True, False)]
    for name, run in tries:
        if all((p := run(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
            yield name, run
            return


# ------------------------------------------------------------------ 18. more fills, outlines, markers, tilings
def empty_squares(x, k, color):
    """Every k x k square of pure background (in a noisy grid) is painted; overlapping squares merge."""
    bg = bg_of(x) if not (x == 0).any() else 0
    e = (x == bg).astype(int)
    h, w = x.shape
    out = x.copy()
    did = False
    for r in range(h - k + 1):
        for c in range(w - k + 1):
            if e[r:r + k, c:c + k].all():
                out[r:r + k, c:c + k] = color
                did = True
    return out if did else None


def fill_rect_holes(x, color):
    bg = 0 if (x == 0).any() else bg_of(x)          # walls can outnumber the black background
    lab, n = ndimage.label(x == bg, FOUR)
    border = set(lab[0].tolist()) | set(lab[-1].tolist()) | set(lab[:, 0].tolist()) | set(lab[:, -1].tolist())
    out = x.copy()
    did = False
    for k in range(1, n + 1):
        if k in border:
            continue
        m = lab == k
        r0, r1, c0, c1 = bbox(m)
        if m.sum() == (r1 - r0 + 1) * (c1 - c0 + 1):
            out[m] = color
            did = True
    return out if did else None


def outline_selected(x, feat, val, color, diag):
    """Objects whose property `feat` equals `val` get a ring of `color` around them (over background)."""
    bg = bg_of(x)
    objs = objects(x, bg, diag=True, by_color=False)
    if not objs:
        return None
    f = object_features(x, objs)[feat]
    out = x.copy()
    did = False
    for v, (c, m) in zip(f, objs):
        if repr(v) != val:
            continue
        ring = ndimage.binary_dilation(m, EIGHT if diag else FOUR) & ~m & (x == bg)
        out[ring] = color
        did = True
    return out if did else None


def crop_markers(x, recolor):
    """Four same-coloured corner pixels: the area strictly between them, with its content recoloured to their colour."""
    bg = bg_of(x)
    for c in set(np.unique(x).tolist()) - {bg}:
        pts = np.argwhere(x == c)
        if len(pts) != 4 or len(set(pts[:, 0])) != 2 or len(set(pts[:, 1])) != 2:
            continue
        r0, r1 = sorted(set(pts[:, 0]))
        c0, c1 = sorted(set(pts[:, 1]))
        inner = x[r0 + 1:r1, c0 + 1:c1].copy()
        if not inner.size:
            return None
        if recolor:
            inner[inner != bg] = c
        return inner
    return None


def kron_by_color(x, which):
    """The grid is copied into a (h*h) x (w*w) grid at the cells of colour `which` ('major' = the most common)."""
    if x.shape[0] > 6 or x.shape[1] > 6:
        return None
    if which == 'major':
        cnt = Counter(x.ravel().tolist())
        top = cnt.most_common(2)
        if len(top) > 1 and top[0][1] == top[1][1]:
            return None
        which = top[0][0]
    h, w = x.shape
    out = np.zeros((h * h, w * w), dtype=int)
    for i in range(h):
        for j in range(w):
            if x[i, j] == which:
                out[i * h:(i + 1) * h, j * w:(j + 1) * w] = x
    return out


def extend_period(x, H, W, cmap):
    """The grid is a repeating pattern: continue it to H x W (smallest period that explains the grid, by rows and
    columns), then recolour by cmap."""
    h, w = x.shape

    def period(n, get):
        for p in range(1, n + 1):
            if all((get(i) == get(i % p)).all() for i in range(n)):
                return p
        return n
    pr = period(h, lambda i: x[i])
    pc = period(w, lambda j: x[:, j])
    out = np.array([[x[i % pr, j % pc] for j in range(W)] for i in range(H)])
    return _rename(out, cmap) if cmap else out


def corner_fill(x, color):
    """Four same-coloured pixels at the corners of a rectangle: its inside (background only) is filled."""
    bg = bg_of(x)
    out = x.copy()
    did = False
    for c in set(np.unique(x).tolist()) - {bg}:
        pts = np.argwhere(x == c)
        if len(pts) % 4:
            continue
        lab, n = ndimage.label(x == c, EIGHT)
        cells = [tuple(p) for p in pts]
        used = set()
        for a in cells:
            for b in cells:
                if b[0] > a[0] and b[1] > a[1] and (a[0], b[1]) in cells and (b[0], a[1]) in cells and a not in used:
                    reg = out[a[0] + 1:b[0], a[1] + 1:b[1]]
                    reg[x[a[0] + 1:b[0], a[1] + 1:b[1]] == bg] = color
                    used.add(a)
                    did = True
    return out if did else None


def fit_more(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    same = all(x.shape == y.shape for x, y in zip(xs, ys))
    tries = [('crop-markers', lambda x: crop_markers(x, True)), ('crop-markers-raw', lambda x: crop_markers(x, False)),
             ('kron(major)', lambda x: kron_by_color(x, 'major'))]
    for c in range(10):
        tries.append((f'kron({c})', lambda x, c=c: kron_by_color(x, c)))
    if same:
        new = set()
        for x, y in zip(xs, ys):
            new |= set(np.unique(y[x != y]).tolist())
        if len(new) == 1:
            c = next(iter(new))
            tries += [(f'empty-squares({k},{c})', lambda x, k=k, c=c: empty_squares(x, k, c)) for k in (2, 3)]
            tries += [(f'rect-holes({c})', lambda x, c=c: fill_rect_holes(x, c)), (f'corner-fill({c})', lambda x, c=c: corner_fill(x, c))]
            for feat in ('size', 'single', 'size_small', 'bbox', 'canon', 'holes'):
                vals = set()
                for x in xs:
                    o = objects(x, bg_of(x), diag=True, by_color=False)
                    vals |= {repr(v) for v in object_features(x, o)[feat]} if o else set()
                for v in sorted(vals)[:8]:
                    for dg in (True, False):
                        tries.append((f'outline({feat}={v},{dg})', lambda x, feat=feat, v=v, c=c, dg=dg: outline_selected(x, feat, v, c, dg)))
    else:
        shapes = {y.shape for y in ys}
        if len(shapes) == 1 and all(y.shape[0] >= x.shape[0] and y.shape[1] >= x.shape[1] for x, y in zip(xs, ys)):
            H, W = shapes.pop()
            cmap = {}
            okm = True
            for x, y in zip(xs, ys):
                p = extend_period(x, H, W, None)
                for a, b in zip(p.ravel().tolist(), y.ravel().tolist()):
                    if cmap.setdefault(a, b) != b:
                        okm = False
            if okm:
                tries.append(('extend-period', lambda x, cmap=dict(cmap): extend_period(x, H, W, cmap)))
    for name, run in tries:
        if all((p := run(x)) is not None and p.shape == y.shape and (p == y).all() for x, y in zip(xs, ys)):
            yield name, run
            return


def two_pixel_stripes(x):
    """Two pixels: full columns at their columns, repeating every twice their distance to the right edge (the other
    orientations come from the views)."""
    if x.shape[0] > x.shape[1]:          # stripes run across the long side, whichever way the grid is turned
        p = two_pixel_stripes(x.T)
        return None if p is None else p.T
    bg = bg_of(x)
    pts = np.argwhere(x != bg)
    if len(pts) != 2 or x.shape[1] == x.shape[0]:
        return None
    (ra, ca), (rb, cb) = sorted(pts.tolist(), key=lambda p: p[1])
    d = cb - ca
    if d <= 0:
        return None
    a, b = x[ra, ca], x[rb, cb]
    out = np.full_like(x, bg)
    for k in range(0, x.shape[1]):
        for col, c in ((ca + 2 * k * d, a), (cb + 2 * k * d, b)):
            if col < x.shape[1]:
                out[:, col] = c
    return out


def project_onto_block(x):
    """Single pixels in line with the block colour the block's nearest edge cell on that line."""
    bg = bg_of(x)
    objs = objects(x, bg, diag=True, by_color=True)
    if len(objs) < 2:
        return None
    block = max(objs, key=lambda o: o[1].sum())[1]
    if block.sum() < 4:
        return None
    r0, r1, c0, c1 = bbox(block)
    out = x.copy()
    did = False
    for c, m in objs:
        if m is block or m.sum() != 1:
            continue
        r, cc = np.argwhere(m)[0]
        if r0 <= r <= r1 and (cc < c0 or cc > c1):
            cols = np.flatnonzero(block[r])
            if not len(cols):
                continue
            out[r, cols[0] if cc < c0 else cols[-1]] = c
            did = True
        elif c0 <= cc <= c1 and (r < r0 or r > r1):
            rows = np.flatnonzero(block[:, cc])
            if not len(rows):
                continue
            out[rows[0] if r < r0 else rows[-1], cc] = c
            did = True
    return out if did else None


def bar_half(x, color, lower):
    """Each vertical bar has its lower (upper) half, rounded down, recoloured."""
    bg = bg_of(x)
    out = x.copy()
    did = False
    for c, m in objects(x, bg, diag=False, by_color=True):
        r0, r1, c0, c1 = bbox(m)
        if c0 != c1 or r1 == r0:
            continue
        k = (r1 - r0 + 1) // 2
        if lower:
            out[r1 - k + 1:r1 + 1, c0] = color
        else:
            out[r0:r0 + k, c0] = color
        did = did or k > 0
    return out if did else None


def panel_boxes(x):
    bg = 0 if (x == 0).any() else bg_of(x)       # empty panels are black even when a full panel outnumbers them
    sep = separators(x, bg)
    if not sep.any():
        return None, None
    lab, n = ndimage.label(~sep, FOUR)
    boxes = sorted((bbox(lab == k) for k in range(1, n + 1)), key=lambda b: (b[0], b[2]))
    return boxes, int(Counter(x[sep].tolist()).most_common(1)[0][0])


def panel_template(x):
    """The first panel's shape is drawn into every other panel in the divider colour (cells already set stay)."""
    bg = bg_of(x)
    boxes, sc = panel_boxes(x)
    if not boxes or len(boxes) < 2:
        return None
    a0, a1, b0, b1 = boxes[0]
    T = x[a0:a1 + 1, b0:b1 + 1]
    out = x.copy()
    for r0, r1, c0, c1 in boxes[1:]:
        reg = out[r0:r1 + 1, c0:c1 + 1]
        if reg.shape != T.shape:
            return None
        reg[(T != bg) & (reg == bg)] = sc
    return out


def panel_transforms(x, ops):
    """Panel i becomes the first panel under ops[i] (one of the 8 rotations and mirrors)."""
    boxes, _ = panel_boxes(x)
    if not boxes or len(boxes) != len(ops) + 1:
        return None
    a0, a1, b0, b1 = boxes[0]
    T = x[a0:a1 + 1, b0:b1 + 1]
    out = x.copy()
    for (r0, r1, c0, c1), k in zip(boxes[1:], ops):
        p = VIEWS[k][0](T)
        if p.shape != (r1 - r0 + 1, c1 - c0 + 1):
            return None
        out[r0:r1 + 1, c0:c1 + 1] = p
    return out


def l_corner_rays(x):
    """An L of three cells shoots a diagonal ray from its missing corner, away from the elbow."""
    bg = bg_of(x)
    out = x.copy()
    did = False
    for c, m in objects(x, bg, diag=False, by_color=True):
        r0, r1, c0, c1 = bbox(m)
        if (r1 - r0, c1 - c0) != (1, 1) or m.sum() != 3:
            continue
        miss = [(r, cc) for r in (r0, r1) for cc in (c0, c1) if not m[r, cc]][0]
        elbow = (r0 + r1 - miss[0], c0 + c1 - miss[1])
        d = (miss[0] - elbow[0], miss[1] - elbow[1])
        did |= _ray(out, x, bg, miss[0], miss[1], d, c) > 0
    return out if did else None


def block_corners(x):
    """A 2x2 block of four colours: each colour fills a 2x2 square at the opposite diagonal corner outside it."""
    bg = bg_of(x)
    m = x != bg
    if m.sum() != 4:
        return None
    r0, r1, c0, c1 = bbox(m)
    if (r1 - r0, c1 - c0) != (1, 1):
        return None
    out = x.copy()
    h, w = x.shape
    for i in (0, 1):
        for j in (0, 1):
            col = x[r0 + i, c0 + j]
            rr = r0 + (2 if i == 0 else -2)
            cc = c0 + (2 if j == 0 else -2)
            for a in range(rr, rr + 2):
                for b in range(cc, cc + 2):
                    if 0 <= a < h and 0 <= b < w:
                        out[a, b] = col
    return out


def bounce(x):
    """One pixel on the bottom row travels up diagonally, bouncing off the side walls, to the top."""
    bg = bg_of(x)
    pts = np.argwhere(x != bg)
    h, w = x.shape
    if len(pts) != 1 or pts[0][0] != h - 1 or w < 2:
        return None
    r, c = pts[0]
    col = x[r, c]
    d = 1 if c < w - 1 else -1
    out = x.copy()
    while r > 0:
        if not 0 <= c + d < w:
            d = -d
        r, c = r - 1, c + d
        out[r, c] = col
    return out


def continue_pattern(x):
    """Content on the left repeats to the right edge with the smallest period that explains it."""
    bg = bg_of(x)
    cols = np.flatnonzero((x != bg).any(0))
    if not len(cols) or cols[0] != 0 or cols[-1] >= x.shape[1] - 1:
        return None
    n = cols[-1] + 1
    for p in range(1, n):
        if all((x[:, j] == x[:, j % p]).all() for j in range(n)) and n >= p + 1:
            out = x.copy()
            for j in range(n, x.shape[1]):
                out[:, j] = x[:, j % p]
            return out
    return None


def detour_rays(x, side):
    """Pixels on the bottom row shoot up; an obstacle in the way is passed by stepping one column to `side`."""
    bg = bg_of(x)
    h, w = x.shape
    starts = [c for c in range(w) if x[h - 1, c] != bg]
    if not starts:
        return None
    out = x.copy()
    for c in starts:
        col = x[h - 1, c]
        r = h - 1
        while r > 0:
            if x[r - 1, c] != bg:
                nc = c + side
                if not 0 <= nc < w or x[r, nc] != bg:
                    break
                c = nc
                out[r, c] = col
                continue
            r -= 1
            out[r, c] = col
    return out


def fit_panels2(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    if not all(x.shape == y.shape for x, y in zip(xs, ys)):
        return
    for name, run in (('panel-template', panel_template), ('l-corner-rays', l_corner_rays), ('block-corners', block_corners),
                      ('bounce', bounce), ('continue-pattern', continue_pattern),
                      ('detour-rays(right)', lambda x: detour_rays(x, 1)), ('detour-rays(left)', lambda x: detour_rays(x, -1))):
        if all((p := run(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
            yield name, run
            return
    boxes, _ = panel_boxes(xs[0])
    if boxes and 2 <= len(boxes) <= 4:
        import itertools
        for ops in itertools.product(range(8), repeat=len(boxes) - 1):
            run = lambda x, ops=ops: panel_transforms(x, ops)
            if all((p := run(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
                yield f'panel-transforms({ops})', run
                return


def fit_more2(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    if not all(x.shape == y.shape for x, y in zip(xs, ys)):
        return
    new = set()
    for x, y in zip(xs, ys):
        new |= set(np.unique(y[x != y]).tolist())
    tries = [('two-pixel-stripes', two_pixel_stripes), ('project-onto-block', project_onto_block)]
    if len(new) == 1:
        c = next(iter(new))
        tries += [(f'bar-half({c},{lw})', lambda x, c=c, lw=lw: bar_half(x, c, lw)) for lw in (True, False)]
    for name, run in tries:
        if all((p := run(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
            yield name, run
            return


# ------------------------------------------------------------------ 22. object learner with relations
def _bx(m):
    r0, r1, c0, c1 = bbox(m)
    return int(r0), int(r1), int(c0), int(c1)


def object_relations(x, objs):
    """Relations between the objects of one grid: {feature: [value per object]} and {target: [colour or None]}."""
    n = len(objs)
    bxs = [_bx(m) for _, m in objs]
    raw = []
    for _, m in objs:
        r0, r1, c0, c1 = _bx(m)
        raw.append((m[r0:r1 + 1, c0:c1 + 1].shape, m[r0:r1 + 1, c0:c1 + 1].tobytes()))
    canon = [_canon(m) for _, m in objs]
    cols = [c for c, _ in objs]

    def strictly_in(i, j):
        a, b = bxs[i], bxs[j]
        return b[0] < a[0] and a[1] < b[1] and b[2] < a[2] and a[3] < b[3]

    inside = [[j for j in range(n) if j != i and strictly_in(i, j)] for i in range(n)]
    holds = [[j for j in range(n) if j != i and strictly_in(j, i)] for i in range(n)]
    match = [[j for j in range(n) if j != i and raw[j] == raw[i] and cols[j] != cols[i]] for i in range(n)]
    cmatch = [[j for j in range(n) if j != i and canon[j] == canon[i] and cols[j] != cols[i]] for i in range(n)]
    touch = []
    for i, (_, m) in enumerate(objs):
        d = ndimage.binary_dilation(m, EIGHT) & ~m
        touch.append([j for j in range(n) if j != i and (d & objs[j][1]).any()])
    aligned = []
    for i in range(n):
        r0, r1, c0, c1 = bxs[i]
        aligned.append([j for j in range(n) if j != i and int(objs[j][1].sum()) == 1 and
                        (r0 <= bxs[j][0] <= r1 or c0 <= bxs[j][2] <= c1)])

    def one_colour(js):
        cs = {cols[j] for j in js}
        return cs.pop() if len(cs) == 1 and -1 not in cs else None

    sizes = [int(m.sum()) for _, m in objs]
    big = max(range(n), key=lambda i: sizes[i])
    feats = dict(
        inside=[bool(v) for v in inside], holds=[bool(v) for v in holds], has_match=[bool(v) for v in match],
        has_cmatch=[bool(v) for v in cmatch], touches=[bool(v) for v in touch],
        match_inside=[any(inside[j] for j in v) for v in match], cmatch_inside=[any(inside[j] for j in v) for v in cmatch],
        has_aligned=[bool(v) for v in aligned],
    )
    targets = dict(
        match_color=[one_colour(v) for v in match], cmatch_color=[one_colour(v) for v in cmatch],
        container_color=[one_colour(v[-1:]) if v else None for v in
                         [sorted(v, key=lambda j: (bxs[j][1] - bxs[j][0]) * (bxs[j][3] - bxs[j][2])) for v in inside]],
        held_color=[one_colour(v) for v in holds], touch_color=[one_colour(v) for v in touch],
        aligned_color=[one_colour(v) for v in aligned],
        largest_color=[cols[big] if sizes.count(sizes[big]) == 1 else None] * n,
    )
    return feats, targets


def _object_action_views(x, y, diag, by_color):
    """Per object, the set of action labels that explain its output, or None when some pixel is unexplained."""
    bg = bg_of(x)
    objs = objects(x, bg, diag=diag, by_color=by_color)
    if not 2 <= len(objs) <= 40:
        return None
    covered = np.zeros_like(x, bool)
    for _, m in objs:
        covered |= m
    if (x[~covered] != y[~covered]).any():
        return None
    feats = object_features(x, objs)
    rf, rt = object_relations(x, objs)
    feats.update(rf)
    labels = []
    for i, (c, m) in enumerate(objs):
        vals = np.unique(y[m])
        if (y[m] == x[m]).all():
            labels.append({'keep'})
            continue
        if len(vals) != 1:
            return None
        t = int(vals[0])
        s = {('const', t)}
        if t == bg:
            s.add('delete')
        for name, v in rt.items():
            if v[i] == t:
                s.add(('rel', name))
        labels.append(s)
    return objs, feats, labels, rt


def _apply_actions(x, diag, by_color, key, table):
    bg = bg_of(x)
    objs = objects(x, bg, diag=diag, by_color=by_color)
    if not 2 <= len(objs) <= 40:
        return None
    feats = object_features(x, objs)
    rf, rt = object_relations(x, objs)
    feats.update(rf)
    out = x.copy()
    for i, (c, m) in enumerate(objs):
        k = tuple(repr(feats[f][i]) for f in key)
        act = table.get(k)
        if act is None:
            return None
        if act == 'keep':
            continue
        if act == 'delete':
            out[m] = bg
        elif act[0] == 'const':
            out[m] = act[1]
        else:
            t = rt[act[1]][i]
            if t is None:
                return None
            out[m] = t
    return out


def fit_object_actions(pairs):
    """Each object is kept, deleted, or recoloured; which one is looked up from one property (or two, with 3+
    demonstrations), and the new colour may be a relation: the colour of its same-shape twin, its container, what it
    holds, what it touches, the single pixel aligned with it, or the largest object."""
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    if not all(x.shape == y.shape for x, y in zip(xs, ys)) or all((x == y).all() for x, y in zip(xs, ys)):
        return
    single = ('single', 'color', 'largest', 'smallest', 'inside', 'holds', 'has_match', 'has_cmatch', 'match_inside',
              'cmatch_inside', 'touches', 'has_aligned', 'border', 'is_rect', 'has_hole', 'holes', 'dup', 'dup_canon',
              'size', 'bbox', 'canon')
    pair_names = ('color', 'size', 'inside', 'holds', 'has_match', 'has_cmatch', 'match_inside', 'cmatch_inside',
                  'touches', 'border', 'largest', 'has_aligned')
    keys = [(a,) for a in single]
    if len(pairs) >= 3:
        keys += [(a, b) for i, a in enumerate(pair_names) for b in pair_names[i + 1:]]
    found = 0
    rank = lambda lab: 0 if lab == 'keep' else 1 if isinstance(lab, tuple) and lab[0] == 'rel' else 2 if lab == 'delete' else 3
    for diag in (True, False):
        for by_color in (True, False):
            views = [_object_action_views(x, y, diag, by_color) for x, y in zip(xs, ys)]
            if any(v is None for v in views):
                continue
            if not any(lab != {'keep'} and any(isinstance(l, tuple) and l[0] == 'rel' for l in lab)
                       for _, _, labs, _ in views for lab in labs):
                continue          # nothing a relation explains: object-recolor covers constant colours
            for key in keys:
                cand = {}
                for objs, feats, labs, _ in views:
                    for i, lab in enumerate(labs):
                        k = tuple(repr(feats[f][i]) for f in key)
                        cand[k] = cand[k] & lab if k in cand else set(lab)
                if any(not v for v in cand.values()) or len(cand) > 12:
                    continue
                table = {k: min(v, key=lambda l: (rank(l), repr(l))) for k, v in cand.items()}
                if not any(isinstance(a, tuple) and a[0] == 'rel' for a in table.values()):
                    continue

                def run(x, key=key, table=table, diag=diag, by_color=by_color):
                    return _apply_actions(x, diag, by_color, key, table)
                if all((p := run(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
                    yield f'object-actions({",".join(key)},diag={diag},by_color={by_color})', run
                    found += 1
                    if found >= 4:          # later keys are tried only when the test has a key the earlier ones never saw
                        return


# ------------------------------------------------------------------ 23. summaries: counts, histograms, pixel lists
def count_strip(x, what):
    """A 1 x n strip of the one foreground colour, n = its pixels or objects."""
    bg = bg_of(x) if not (x == 0).any() else 0
    cs = [int(c) for c in np.unique(x) if c != bg]
    if len(cs) != 1:
        return None
    n = int((x == cs[0]).sum()) if what == 'pixels' else len(objects(x, bg, diag=what == 'objects8', by_color=True))
    return np.full((1, n), cs[0]) if 0 < n <= 30 else None


def histogram(x, fill_down):
    """One column per colour, most common first, as tall as its count (top-aligned), in a grid as tall as the largest."""
    bg = 0
    cs = [(int(n), int(c)) for c, n in zip(*np.unique(x, return_counts=True)) if c != bg]
    if not cs or len({n for n, _ in cs}) != len(cs):
        return None
    cs.sort(reverse=True)
    out = np.zeros((cs[0][0], len(cs)), int)
    for j, (n, c) in enumerate(cs):
        out[:n, j] = c
    return out


def pixel_list(x, order, shape, snake):
    """The single foreground pixels, read in an order, laid out into a fixed grid (row by row, or boustrophedon)."""
    bg = bg_of(x)
    rr, cc = np.where(x != bg)
    if len(rr) > shape[0] * shape[1]:
        return None
    pts = sorted(zip(rr, cc), key=(lambda p: (p[1], p[0])) if order == 'cols' else (lambda p: (p[0], p[1])))
    out = np.full(shape, bg)
    for k, (r, c) in enumerate(pts):
        i, j = divmod(k, shape[1])
        if snake and i % 2:
            j = shape[1] - 1 - j
        out[i, j] = x[r, c]
    return out


def fit_summaries(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    tries = [(f'count-strip({w})', lambda x, w=w: count_strip(x, w)) for w in ('pixels', 'objects8', 'objects4')]
    tries.append(('histogram', lambda x: histogram(x, True)))
    shapes = {y.shape for y in ys}
    if len(shapes) == 1:
        sh = shapes.pop()
        tries += [(f'pixel-list({o},{s})', lambda x, o=o, s=s: pixel_list(x, o, sh, s)) for o in ('cols', 'rows') for s in (False, True)]
    ratios = {(y.shape[0] / x.shape[0], y.shape[1] / x.shape[1]) for x, y in zip(xs, ys)}
    if len(ratios) == 1 and all(v >= 1 and v == int(v) for v in next(iter(ratios))) and next(iter(ratios)) != (1, 1):
        a, b = map(int, next(iter(ratios)))
        tries += [(f'shift-overlay({d})', lambda x, d=d: shift_overlay(x, d, a, b)) for d in ((1, 1), (1, -1), (1, 0), (0, 1))]
    for name, run in tries:
        if all((p := run(x)) is not None and p.shape == y.shape and (p == y).all() for x, y in zip(xs, ys)):
            yield name, run
            return


def crop_colour_box(x, c, pad):
    """The bounding box of every pixel of colour c, grown by pad cells on each side."""
    if not (x == c).any():
        return None
    r0, r1, c0, c1 = bbox(x == c)
    pr, pc = pad if isinstance(pad, tuple) else (pad, pad)
    r0, c0, r1, c1 = r0 - pr, c0 - pc, r1 + pr, c1 + pc
    if r0 < 0 or c0 < 0 or r1 >= x.shape[0] or c1 >= x.shape[1]:
        return None
    out = x[r0:r1 + 1, c0:c1 + 1]
    return out if out.shape != x.shape else None


def split_kron(x):
    """Two equal halves side by side (or stacked): one is a one-colour mask, the other a picture. Each picture cell
    becomes a copy of the mask in that cell's colour."""
    h, w = x.shape
    for halves in ((x[:, :w // 2], x[:, w // 2:]) if w % 2 == 0 else ()), ((x[:h // 2], x[h // 2:]) if h % 2 == 0 else ()):
        if not halves:
            continue
        for m, p in (halves, halves[::-1]):
            if len(np.unique(m[m != 0])) == 1 and len(np.unique(p[p != 0])) > 1:
                mk = (m != 0).astype(int)
                return np.kron(p, mk)
    return None


def fit_crops2(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    if any(y.size >= x.size for x, y in zip(xs, ys)):
        tries = []
    else:
        tries = [(f'crop-colour-box({c},{pad})', lambda x, c=c, pad=pad: crop_colour_box(x, c, pad))
                 for c in range(10) for pad in (0, 1, (1, 0), (0, 1))]
    tries.append(('split-kron', split_kron))
    for name, run in tries:
        if all((p := run(x)) is not None and p.shape == y.shape and (p == y).all() for x, y in zip(xs, ys)):
            yield name, run
            return


def shift_overlay(x, d, a, b):
    """The input copied again and again, each copy one step further along d, on a canvas a x b times its size."""
    bg = bg_of(x) if not (x == 0).any() else 0
    h, w = x.shape
    H, W = a * h, b * w
    out = np.full((H, W), bg)
    c0 = W - w if d[1] < 0 else 0
    for k in range(max(H, W)):
        r, c = k * d[0], c0 + k * d[1]
        if r >= H or c >= W or c + w <= 0:
            break
        for i in range(h):
            for j in range(w):
                if x[i, j] != bg and 0 <= r + i < H and 0 <= c + j < W and out[r + i, c + j] == bg:
                    out[r + i, c + j] = x[i, j]
    return out


# ------------------------------------------------------------------ 26. background regions, template completion
def region_features(x, bg, diag):
    """Background regions of a grid and their properties: {feature: [value per region]}, targets, [mask]."""
    lab, n = ndimage.label(x == bg, EIGHT if diag else FOUR)
    if not 2 <= n <= 80:
        return None
    h, w = x.shape
    masks = [lab == k for k in range(1, n + 1)]
    sizes = [int(m.sum()) for m in masks]
    f = dict(border=[], is_rect=[], is_square=[], size=sizes, wall=[], walls=[], bbox=[], single=[s == 1 for s in sizes],
             largest=[s == max(sizes) for s in sizes], size_small=[min(s, 4) for s in sizes])
    for m, s in zip(masks, sizes):
        r0, r1, c0, c1 = bbox(m)
        hh, ww = r1 - r0 + 1, c1 - c0 + 1
        f['border'].append(bool(m[0].any() or m[-1].any() or m[:, 0].any() or m[:, -1].any()))
        f['is_rect'].append(s == hh * ww)
        f['is_square'].append(s == hh * ww and hh == ww)
        f['bbox'].append((hh, ww))
        ring = ndimage.binary_dilation(m, FOUR) & ~m
        cs = sorted(set(np.unique(x[ring]).tolist()) - {bg})
        f['wall'].append(cs[0] if len(cs) == 1 else -1)
        f['walls'].append(len(cs))
    return f, masks


KEYS1 = ('border', 'is_rect', 'is_square', 'wall', 'walls', 'single', 'largest', 'size_small', 'size', 'bbox')
KEYS2 = ('border', 'is_rect', 'is_square', 'wall', 'single', 'size_small')


def _views(x, y, diag):
    bg = bg_of(x)
    fg = x != bg
    if (x[fg] != y[fg]).any():
        return None
    r = region_features(x, bg, diag)
    if r is None:
        return None
    f, masks = r
    labels = []
    for i, m in enumerate(masks):
        vals = np.unique(y[m])
        if len(vals) != 1:
            return None
        t = int(vals[0])
        s = {'keep'} if t == bg else {('const', t)}
        if t != bg and f['wall'][i] == t:
            s.add(('rel', 'wall'))
        labels.append(s)
    return f, labels


def _apply(x, diag, key, table):
    bg = bg_of(x)
    r = region_features(x, bg, diag)
    if r is None:
        return None
    f, masks = r
    out = x.copy()
    for i, m in enumerate(masks):
        act = table.get(tuple(repr(f[k][i]) for k in key))
        if act is None:
            return None
        if act == 'keep':
            continue
        if act[0] == 'const':
            out[m] = act[1]
        else:
            if f['wall'][i] < 0:
                return None
            out[m] = f['wall'][i]
    return out


def fit_region_fill(pairs):
    """Every background region (a connected patch of background) is left alone or filled with one colour; which
    one is looked up from one property of the region (two with 3+ demonstrations): touches the grid edge, is a
    rectangle or a square, the one colour walling it in, how many colours wall it, its size or box."""
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    if not all(x.shape == y.shape for x, y in zip(xs, ys)) or all((x == y).all() for x, y in zip(xs, ys)):
        return
    keys = [(a,) for a in KEYS1]
    if len(pairs) >= 3:
        keys += [(a, b) for i, a in enumerate(KEYS2) for b in KEYS2[i + 1:]]
    rank = lambda lab: 0 if lab == 'keep' else 1 if lab[0] == 'rel' else 2
    found = 0
    for diag in (False, True):
        views = [_views(x, y, diag) for x, y in zip(xs, ys)]
        if any(v is None for v in views):
            continue
        for key in keys:
            cand = {}
            for f, labs in views:
                for i, lab in enumerate(labs):
                    k = tuple(repr(f[a][i]) for a in key)
                    cand[k] = cand[k] & lab if k in cand else set(lab)
            if any(not v for v in cand.values()) or len(cand) > 10 or len(cand) < 2:
                continue
            table = {k: min(v, key=lambda l: (rank(l), repr(l))) for k, v in cand.items()}

            def run(x, key=key, table=table, diag=diag):
                return _apply(x, diag, key, table)
            if all((p := run(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
                yield f'region-fill({",".join(key)},diag={diag})', run
                found += 1
                if found >= 4:
                    return


TURNS = [lambda g: g, lambda g: np.rot90(g, 1), lambda g: np.rot90(g, 2), lambda g: np.rot90(g, 3),
       lambda g: g[:, ::-1], lambda g: g[::-1], lambda g: g.T, lambda g: np.rot90(g, 2).T]


def complete_templates(x, turns, scales, need, clip=False, recolour=False):
    """Partial copies of a template are completed. Templates are the objects with the most colours (2 or more); every
    other pixel belongs to a partial copy. A copy is the template turned (when `turns`), scaled by one of `scales`, and
    placed so that its pixels agree with the partial pixels they land on. Each copy found is painted onto background
    only. A partial group explained by two different copies is left alone (so the fit fails); `need` is the least
    number of partial pixels a copy must cover."""
    bg = bg_of(x)
    lab, n = ndimage.label(x != bg, EIGHT)
    if not 2 <= n <= 40:
        return None
    ncol = [len(set(np.unique(x[lab == k]).tolist())) for k in range(1, n + 1)]
    top = max(ncol)
    if top < 2:
        return None
    if recolour:      # the template is the object with the most cells at its own scale that explains all the others
        def native(k):
            m = lab == k
            r0, r1, c0, c1 = bbox(m)
            sub = np.where(m, x, -1)[r0:r1 + 1, c0:c1 + 1]
            for s in (5, 4, 3, 2):
                hh, ww = sub.shape
                if hh % s == 0 and ww % s == 0 and (np.kron(sub[::s, ::s], np.ones((s, s), int)) == sub).all():
                    return int(m.sum()) // (s * s)
            return int(m.sum())
        for k in sorted(range(1, n + 1), key=lambda k: (-native(k), k)):
            if ncol[k - 1] == top:
                out = _complete(x, bg, lab, [k], turns, scales, need, clip, True)
                if out is not None:
                    return out
        return None
    tks = [k + 1 for k in range(n) if ncol[k] == top]
    if len(tks) == n:
        return None
    return _complete(x, bg, lab, tks, turns, scales, need, clip, False)


def _complete(x, bg, lab, tks, turns, scales, need, clip, recolour):
    tmask = np.isin(lab, tks)
    part = (x != bg) & ~tmask
    pts = np.argwhere(part)
    if not len(pts) or len(pts) > 150:
        return None
    if not recolour and set(np.unique(x[part]).tolist()) - set(np.unique(x[tmask]).tolist()):
        return None                  # a partial pixel no template has
    h, w = x.shape
    places = {}
    tried = 0
    for k in tks:
        r0, r1, c0, c1 = bbox(lab == k)
        patch = np.where(lab[r0:r1 + 1, c0:c1 + 1] == k, x[r0:r1 + 1, c0:c1 + 1], -1)
        for d in (TURNS if turns else TURNS[:1]):
            for s in scales:
                P = np.kron(d(patch), np.ones((s, s), int)) if s > 1 else d(patch)
                P = np.where(P < 0, -1, P)
                ph, pw = P.shape
                if not clip and (ph > h or pw > w):
                    continue
                seen = set()
                for colour in set(np.unique(x[part]).tolist()):
                    qs = np.argwhere(P >= 0) if recolour else np.argwhere(P == colour)
                    for pr, pc in pts[x[part] == colour]:
                        for qr, qc in qs:
                            r, c = pr - qr, pc - qc
                            if (r, c) in seen or (not clip and (r < 0 or c < 0 or r + ph > h or c + pw > w)):
                                continue
                            seen.add((r, c))
                            tried += 1
                            if tried > 6000:
                                return None
                            a0, b0, a1, b1 = max(r, 0), max(c, 0), min(r + ph, h), min(c + pw, w)
                            Pv = P[a0 - r:a1 - r, b0 - c:b1 - c]
                            if (Pv >= 0).sum() * 2 < (P >= 0).sum():
                                continue                  # most of a clipped copy stays on the grid
                            win = x[a0:a1, b0:b1]
                            on = Pv >= 0
                            if tmask[a0:a1, b0:b1][on].any():
                                continue
                            if recolour:          # the copy takes the partial's colours: one new colour per template colour
                                live = (win != bg) & on
                                pairs_ = set(zip(Pv[live].tolist(), win[live].tolist()))
                                fwd = dict(pairs_)
                                if len(fwd) != len(pairs_) or len(set(fwd.values())) != len(fwd) or                                         set(np.unique(Pv[on]).tolist()) - set(fwd) or all(a == b for a, b in fwd.items()):
                                    continue
                                Pv = np.vectorize(lambda v: fwd.get(v, v))(Pv)
                                kept = sum(a == b for a, b in fwd.items())
                            else:
                                kept = 0
                            if not recolour and ((win != bg) & on & (win != Pv)).any():
                                continue
                            hit = part[a0:a1, b0:b1] & on
                            if s > 1:            # a scaled copy covers whole scaled cells, never parts of them
                                full = np.zeros((ph, pw), bool)
                                full[a0 - r:a1 - r, b0 - c:b1 - c] = hit
                                inside = np.zeros((ph, pw), bool)
                                inside[a0 - r:a1 - r, b0 - c:b1 - c] = True
                                bh = full.reshape(ph // s, s, pw // s, s)
                                bi = inside.reshape(ph // s, s, pw // s, s)
                                if (bh.any((1, 3)) & ~(bh == bi).all((1, 3))).any():
                                    continue
                            cov = frozenset(map(tuple, np.argwhere(hit) + (a0, b0)))
                            if len(cov) < need:
                                continue
                            paint = np.full_like(x, -1)
                            paint[a0:a1, b0:b1][on] = Pv[on]
                            places.setdefault(cov, {}).setdefault((s, -kept), set()).add(paint.tobytes())
    if not places:
        return None
    out = x.copy()
    done = set()
    for cov in sorted(places, key=len, reverse=True):
        if cov & done:
            continue
        ways = places[cov][min(places[cov])]      # the smallest scale, then the copy that keeps most colours
        if len(ways) != 1:
            return None
        paint = np.frombuffer(next(iter(ways)), dtype=x.dtype).reshape(x.shape)
        m = (paint >= 0) & (out == bg)
        out[m] = paint[m]
        done |= cov
    if len(done) != len(pts):
        return None
    return out


def fit_template_completion(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    if not all(x.shape == y.shape for x, y in zip(xs, ys)):
        return
    for turns in (False, True):
        for scales in ((1,), (1, 2, 3, 4, 5)):
            for need, clip, rc in ((1, False, False), (2, False, False), (1, True, False), (2, False, True)):
                run = lambda x, t=turns, s=scales, n=need, k=clip, rc=rc: complete_templates(x, t, s, n, k, rc)
                if all((p := run(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
                    yield f'template-completion(turns={turns},scales={scales},need={need},clip={clip},recolour={rc})', run
                    return


# ------------------------------------------------------------------ 27. parts: mask and key, pattern extension, frames, pieces, symmetrize
def _resize(g, shape, bg):
    h, w = g.shape
    H, W = shape
    if (H, W) == (h, w):
        return g
    if H % h == 0 and W % w == 0:
        return np.kron(g, np.ones((H // h, W // w), int))
    if h % H == 0 and w % W == 0:
        a, b = h // H, w // W
        blocks = g.reshape(H, a, W, b).transpose(0, 2, 1, 3).reshape(H, W, a * b)
        out = np.full((H, W), bg)
        for i in range(H):
            for j in range(W):
                v = blocks[i, j][blocks[i, j] != bg]
                if len(v):
                    out[i, j] = np.bincount(v).argmax()
        return out
    return None


def two_parts(x, how):
    """The mask part (one colour) and the key part (several colours) of a grid, or None."""
    bg = bg_of(x)
    if how == 'panels':
        P = panels(x)
        if P is None:
            return None
        ps = [p for row in P for p in row if (p != bg).any()]
    else:
        objs = objects(x, bg, diag=True, by_color=False)
        ps = []
        for _, m in objs:
            r0, r1, c0, c1 = bbox(m)
            ps.append(np.where(m, x, bg)[r0:r1 + 1, c0:c1 + 1])
    if len(ps) != 2:
        return None
    ncol = [len(set(np.unique(p).tolist()) - {bg}) for p in ps]
    if sorted(ncol)[0] != 1 or max(ncol) < 2:
        return None
    mask, key = (ps[0], ps[1]) if ncol[0] == 1 else (ps[1], ps[0])
    return mask, key, bg


def mask_key(x, how, size, invert):
    """One single-colour part masks a part of several colours: the answer has the key's colours where the mask is
    set (or unset, when `invert`), resized to the mask's or the key's size by whole factors."""
    r = two_parts(x, how)
    if r is None:
        return None
    mask, key, bg = r
    shape = mask.shape if size == 'mask' else key.shape
    M, K = _resize(mask, shape, bg), _resize(key, shape, bg)
    if M is None or K is None:
        return None
    on = (M != bg) ^ invert
    return np.where(on, K, bg)


def fit_mask_key(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    for how in ('panels', 'objects'):
        for size in ('mask', 'key'):
            for invert in (False, True):
                run = lambda x, h=how, s=size, i=invert: mask_key(x, h, s, i)
                if all((p := run(x)) is not None and p.shape == y.shape and (p == y).all() for x, y in zip(xs, ys)):
                    yield f'mask-key({how},{size},invert={invert})', run
                    return


def shift_period(x, bg, axis_rows=True):
    """The smallest translation (dr, dc), dr >= 1, under which the grid's content repeats, or None."""
    h, w = x.shape
    for dr in range(1, h):
        for dc in sorted(range(-w + 1, w), key=abs):
            a = x[dr:, max(dc, 0):w + min(dc, 0)]
            b = x[:h - dr, max(-dc, 0):w - max(dc, 0)]
            if a.size == 0 or (h - dr) * 2 < h:
                continue
            if (a == b).all() and (a != bg).any():
                return dr, dc
    return None


def extend_shift(x, shape):
    """The picture goes on: rows below it repeat the rows above, moved by the picture's own period."""
    bg = bg_of(x)
    h, w = x.shape
    H, W = shape
    if H < h or W != w:
        return None
    rows = np.flatnonzero((x != bg).any(1))
    if not len(rows):
        return None
    top = x[:rows[-1] + 1]
    p = shift_period(top, bg)
    if p is None:
        return None
    dr, dc = p
    out = np.full((H, W), bg)
    out[:top.shape[0]] = top
    for r in range(top.shape[0], H):
        for c in range(W):
            if 0 <= c - dc < W:
                out[r, c] = out[r - dr, c - dc]
    return out


def fit_extend_shift(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    shapes = {y.shape for y in ys}
    tries = []
    if len(shapes) == 1:
        sh = next(iter(shapes))
        tries.append(('fixed', lambda x, sh=sh: extend_shift(x, sh)))
    tries.append(('same', lambda x: extend_shift(x, x.shape)))
    tries.append(('square', lambda x: extend_shift(x, (max(x.shape), max(x.shape)))))
    for name, run in tries:
        if all((p := run(x)) is not None and p.shape == y.shape and (p == y).all() for x, y in zip(xs, ys)) and \
                not all(x.shape == y.shape and (x == y).all() for x, y in zip(xs, ys)):
            yield f'extend-shift({name})', run
            return




def centre_in_frame(x, anchor_c):
    """Everything that is not the anchor colour moves, as one piece, so that its box is centred on the anchors' box."""
    bg = bg_of(x)
    am = x == anchor_c
    mv = (x != bg) & ~am
    if not am.any() or not mv.any():
        return None
    a0, a1, b0, b1 = bbox(am)
    r0, r1, c0, c1 = bbox(mv)
    dr2, dc2 = (a0 + a1) - (r0 + r1), (b0 + b1) - (c0 + c1)
    if dr2 % 2 or dc2 % 2:
        return None
    dr, dc = dr2 // 2, dc2 // 2
    out = np.where(mv, bg, x)
    rr, cc = np.where(mv)
    h, w = x.shape
    if (rr + dr).min() < 0 or (rr + dr).max() >= h or (cc + dc).min() < 0 or (cc + dc).max() >= w:
        return None
    if (out[rr + dr, cc + dc] != bg).any():
        return None
    out[rr + dr, cc + dc] = x[rr, cc]
    return out


def fit_centre_in_frame(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    if not all(x.shape == y.shape for x, y in zip(xs, ys)):
        return
    common = set.intersection(*[set(np.unique(x).tolist()) for x in xs]) - {bg_of(x) for x in xs}
    for c in sorted(common):
        run = lambda x, c=c: centre_in_frame(x, c)
        if all((p := run(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
            yield f'centre-in-frame({c})', run
            return


def pieces_into_holes(x, turns):
    """A piece whose shape is exactly a hole of another object moves into that hole (holes are background
    regions enclosed by one object)."""
    bg = bg_of(x)
    objs = [(c, m) for c, m in objects(x, bg, diag=False, by_color=True)]
    holes = []
    for c, m in objs:
        f = ndimage.binary_fill_holes(m) & ~m & (x == bg)
        lab, n = ndimage.label(f, FOUR)
        holes += [lab == k for k in range(1, n + 1)]
    if not holes:
        return None

    def shape(m):
        r0, r1, c0, c1 = bbox(m)
        return m[r0:r1 + 1, c0:c1 + 1]
    out = x.copy()
    used = set()
    moved = 0
    for hm in holes:
        hs = shape(hm)
        fits = []
        for i, (c, m) in enumerate(objs):
            if i in used:
                continue
            ps = shape(m)
            variants = [ps] if not turns else [np.rot90(ps, k) for k in range(4)]
            if any(v.shape == hs.shape and (v == hs).all() for v in variants):
                fits.append(i)
        if len(fits) > 1:            # a piece of a colour no other object has wins
            ncol = Counter(c for c, _ in objs)
            fits = [i for i in fits if ncol[objs[i][0]] == 1]
            if len(fits) > 1:
                return None
        if not fits:
            continue
        i = fits[0]
        used.add(i)
        c, m = objs[i]
        out[m] = bg
        out[hm] = c
        moved += 1
    return out if moved else None


def fit_pieces_into_holes(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    if not all(x.shape == y.shape for x, y in zip(xs, ys)):
        return
    for turns in (False, True):
        run = lambda x, t=turns: pieces_into_holes(x, t)
        if all((p := run(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
            yield f'pieces-into-holes(turns={turns})', run
            return


def empty_windows(x, bg, kh, kw):
    """Mask of all cells covered by some kh x kw window of background only."""
    free = (x == bg).astype(int)
    h, w = x.shape
    if kh > h or kw > w:
        return None
    S = np.pad(free, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    tot = S[kh:, kw:] - S[:-kh, kw:] - S[kh:, :-kw] + S[:-kh, :-kw]
    out = np.zeros_like(free, bool)
    for r, c in np.argwhere(tot == kh * kw):
        out[r:r + kh, c:c + kw] = True
    return out


def largest_empty_rect(x, bg):
    h, w = x.shape
    free = x == bg
    best, where = 0, []
    heights = np.zeros(w, int)
    for r in range(h):
        heights = np.where(free[r], heights + 1, 0)
        for c0 in range(w):
            mh = 10 ** 9
            for c1 in range(c0, w):
                mh = min(mh, heights[c1])
                if mh == 0:
                    break
                a = mh * (c1 - c0 + 1)
                if mh < 2 or c1 == c0:
                    continue
                if a > best:
                    best, where = a, [(r - mh + 1, r, c0, c1)]
                elif a == best:
                    where.append((r - mh + 1, r, c0, c1))
    return best, where


def fill_empty(x, colour, mode, k, bg):
    if mode == 'largest':
        a, where = largest_empty_rect(x, bg)
        if len(where) != 1 or a < 2:
            return None
        r0, r1, c0, c1 = where[0]
        out = x.copy()
        out[r0:r1 + 1, c0:c1 + 1] = colour
        return out
    m = empty_windows(x, bg, *k)
    if m is None or not m.any():
        return None
    out = x.copy()
    out[m] = colour
    return out


def fit_fill_empty(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    if not all(x.shape == y.shape for x, y in zip(xs, ys)):
        return
    new = set()
    for x, y in zip(xs, ys):
        new |= set(np.unique(y[x != y]).tolist())
    if len(new) != 1:
        return
    c = new.pop()
    src = set()
    for x, y in zip(xs, ys):
        src |= set(np.unique(x[x != y]).tolist())
    if len(src) != 1:
        return
    e = src.pop()
    tries = [('largest', None)] + [('windows', (a, b)) for a in range(2, 5) for b in range(2, 5)]
    for mode, k in tries:
        run = lambda x, m=mode, k=k: fill_empty(x, c, m, k, e)
        if all((p := run(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
            yield f'fill-empty({mode},{k},{c})', run
            return


TURNS8 = [lambda g: g, lambda g: np.rot90(g, -1), lambda g: np.rot90(g, 2), lambda g: np.rot90(g, 1),
          lambda g: g[:, ::-1], lambda g: g[::-1], lambda g: g.T, lambda g: np.rot90(g, 2).T]


def _panel_boxes(x):
    bg = bg_of(x)
    sep = separators(x, bg)
    rows = [i for i in range(x.shape[0]) if sep[i].all()]
    cols = [j for j in range(x.shape[1]) if sep[:, j].all()]
    if not rows and not cols:
        return None
    lines = Counter([int(x[i, 0]) for i in rows] + [int(x[0, j]) for j in cols])
    c = lines.most_common(1)[0][0]           # the divider colour: the one with the most full lines
    rows = [i for i in rows if (x[i] == c).all()]
    cols = [j for j in cols if (x[:, j] == c).all()]

    def spans(n, cuts):
        out, s = [], 0
        for k in cuts + [n]:
            if k > s:
                out.append((s, k))
            s = k + 1
        return out
    return [(a, b, c, d) for a, b in spans(x.shape[0], rows) for c, d in spans(x.shape[1], cols)]


def panel_turns(x, ks):
    """The first panel is copied into panel i turned or mirrored by transform ks[i] (panels in reading order)."""
    boxes = _panel_boxes(x)
    if boxes is None or len(boxes) != len(ks):
        return None
    bg = bg_of(x)
    a, b, c, d = boxes[0]
    src = x[a:b, c:d]
    out = x.copy()
    for (a, b, c, d), k in zip(boxes[1:], ks[1:]):
        t = TURNS8[k](src)
        if t.shape != (b - a, d - c):
            return None
        out[a:b, c:d] = t
    return out


def fit_panel_turns(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    if not all(x.shape == y.shape for x, y in zip(xs, ys)):
        return
    bs = [_panel_boxes(x) for x in xs]
    if any(b is None for b in bs) or len({len(b) for b in bs}) != 1 or len(bs[0]) < 2:
        return
    ks = [0]
    for i in range(1, len(bs[0])):
        ok = None
        for k in range(8):
            good = True
            for x, y, b in zip(xs, ys, bs):
                a0, a1, c0, c1 = b[0]
                p0, p1, q0, q1 = b[i]
                t = TURNS8[k](x[a0:a1, c0:c1])
                if t.shape != (p1 - p0, q1 - q0) or not (t == y[p0:p1, q0:q1]).all():
                    good = False
                    break
            if good:
                ok = k
                break
        if ok is None:
            return
        ks.append(ok)
    run = lambda x, ks=tuple(ks): panel_turns(x, ks)
    if all((p := run(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
        yield f'panel-turns({ks})', run


def _sym_maps(group):
    """Point maps (as functions of r2 = 2r - R2, c2 = 2c - C2, doubled offsets from the centre)."""
    lr = lambda a, b: (a, -b)
    ud = lambda a, b: (-a, b)
    r180 = lambda a, b: (-a, -b)
    r90 = lambda a, b: (b, -a)
    r270 = lambda a, b: (-b, a)
    tr = lambda a, b: (b, a)
    at = lambda a, b: (-b, -a)
    return {'lr': [lr], 'ud': [ud], 'both': [lr, ud, r180], 'rot2': [r180], 'rot4': [r90, r180, r270],
            'd4': [lr, ud, r180, r90, r270, tr, at]}[group]


def symmetrize_at(x, bg, maps, R2, C2):
    h, w = x.shape
    out = x.copy()
    rr, cc = np.where(x != bg)
    a, b = 2 * rr - R2, 2 * cc - C2
    for f in maps:
        a2, b2 = f(a, b)
        if ((a2 + R2) % 2).any() or ((b2 + C2) % 2).any():
            return None
        r2, c2 = (a2 + R2) // 2, (b2 + C2) // 2
        if r2.min() < 0 or c2.min() < 0 or r2.max() >= h or c2.max() >= w:
            return None
        cur = out[r2, c2]
        if ((cur != bg) & (cur != x[rr, cc])).any():
            return None
        out[r2, c2] = x[rr, cc]
    return out


def symmetrize(x, group, where):
    bg = bg_of(x)
    if not (x != bg).any():
        return None
    maps = _sym_maps(group)
    h, w = x.shape
    if where == 'grid':
        return symmetrize_at(x, bg, maps, h - 1, w - 1)
    r0, r1, c0, c1 = bbox(x != bg)
    if where == 'content':
        return symmetrize_at(x, bg, maps, r0 + r1, c0 + c1)
    best = None
    for R2 in range(2 * r0, 2 * r1 + 1):
        for C2 in range(2 * c0, 2 * c1 + 1):
            o = symmetrize_at(x, bg, maps, R2, C2)
            if o is not None:
                n = int((o != x).sum())
                if best is None or n < best[0]:
                    best = (n, [o])
                elif n == best[0]:
                    best[1].append(o)
    if best is None or len(best[1]) != 1:
        return None
    return best[1][0]


def fit_symmetrize(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    if not all(x.shape == y.shape for x, y in zip(xs, ys)) or any(((x != y) & (x != bg_of(x))).any() for x, y in zip(xs, ys)):
        return
    for where in ('grid', 'content', 'search'):
        for group in ('d4', 'both', 'rot4', 'lr', 'ud', 'rot2'):     # the largest symmetry the demonstrations allow
            run = lambda x, g=group, wh=where: symmetrize(x, g, wh)
            if all((p := run(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
                yield f'symmetrize({group},{where})', run
                return


def assemble_two(x, turns):
    """Two pieces fit together, without overlapping, into a full rectangle, which is the answer."""
    bg = bg_of(x)
    objs = objects(x, bg, diag=True, by_color=True)
    if len(objs) != 2:
        return None

    def crop(c, m):
        r0, r1, c0, c1 = bbox(m)
        return np.where(m[r0:r1 + 1, c0:c1 + 1], c, -1)
    a, b = crop(*objs[0]), crop(*objs[1])
    if (a >= 0).sum() < (b >= 0).sum():
        a, b = b, a
    found = {}
    for bt in ([b] if not turns else [np.rot90(b, k) for k in range(4)]):
        H, W = a.shape[0] + 2 * bt.shape[0], a.shape[1] + 2 * bt.shape[1]
        for r in range(H - bt.shape[0] + 1):
            for c in range(W - bt.shape[1] + 1):
                can = np.full((H, W), -1)
                can[bt.shape[0]:bt.shape[0] + a.shape[0], bt.shape[1]:bt.shape[1] + a.shape[1]] = a
                win = can[r:r + bt.shape[0], c:c + bt.shape[1]]
                if ((win >= 0) & (bt >= 0)).any():
                    continue
                win[bt >= 0] = bt[bt >= 0]
                m = can >= 0
                r0, r1, c0, c1 = bbox(m)
                if m[r0:r1 + 1, c0:c1 + 1].all():
                    g = can[r0:r1 + 1, c0:c1 + 1]
                    found[g.tobytes() + bytes(g.shape)] = g
    if len(found) != 1:
        return None
    return next(iter(found.values()))


def fit_assemble_two(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    for turns in (False, True):
        run = lambda x, t=turns: assemble_two(x, t)
        if all((p := run(x)) is not None and p.shape == y.shape and (p == y).all() for x, y in zip(xs, ys)):
            yield f'assemble-two(turns={turns})', run
            return


def overlay_on_marker(x, mk, shape):
    """Every object holding one pixel of the marker colour is overlaid on the others, all aligned on that pixel;
    the answer is the window of `shape` around the marker."""
    bg = bg_of(x)
    H, W = shape
    if H % 2 == 0 or W % 2 == 0:
        return None
    pts = np.argwhere(x == mk)
    if not len(pts):
        return None
    out = np.full(shape, bg)
    h, w = x.shape
    lab, n = ndimage.label(x != bg, EIGHT)
    for r, c in pts:
        k = lab[r, c]
        for rr, cc in np.argwhere(lab == k):
            i, j = rr - r + H // 2, cc - c + W // 2
            if not (0 <= i < H and 0 <= j < W):
                return None
            if out[i, j] != bg and out[i, j] != x[rr, cc]:
                return None
            out[i, j] = x[rr, cc]
    return out


def fit_overlay_on_marker(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    shapes = {y.shape for y in ys}
    if len(shapes) != 1:
        return
    sh = shapes.pop()
    common = set.intersection(*[set(np.unique(x).tolist()) for x in xs])
    for c in sorted(common):
        run = lambda x, c=c: overlay_on_marker(x, c, sh)
        if all((p := run(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
            yield f'overlay-on-marker({c})', run
            return


def ring_reverse(x):
    """Concentric rings (layers by distance to the edge): each ring takes the colour of its mirror ring, outside in."""
    h, w = x.shape
    R, C = np.mgrid[0:h, 0:w]
    L = np.minimum(np.minimum(R, C), np.minimum(h - 1 - R, w - 1 - C))
    n = L.max() + 1
    cols = []
    for k in range(n):
        v = np.unique(x[L == k])
        if len(v) != 1:
            return None
        cols.append(int(v[0]))
    out = x.copy()
    for k in range(n):
        out[L == k] = cols[n - 1 - k]
    return out


def fit_ring_reverse(pairs):
    xs, ys = [A(a) for a, _ in pairs], [A(b) for _, b in pairs]
    if all(x.shape == y.shape and (p := ring_reverse(x)) is not None and (p == y).all() for x, y in zip(xs, ys)):
        yield 'ring-reverse', ring_reverse


FAMILIES = FAMILIES + (fit_copies, fit_object_recolor, fit_crop_select, fit_object_recolor2, fit_object_transforms, fit_more, fit_more2, fit_panels2,
                       fit_object_actions, fit_summaries, fit_crops2, fit_region_fill, fit_template_completion,
                       fit_mask_key, fit_extend_shift, fit_centre_in_frame, fit_pieces_into_holes, fit_fill_empty, fit_panel_turns,
                       fit_symmetrize, fit_assemble_two, fit_overlay_on_marker, fit_ring_reverse)


VIEWS = [(lambda g: g, lambda g: g), (lambda g: np.rot90(g, -1), lambda g: np.rot90(g, 1)), (lambda g: np.rot90(g, 2), lambda g: np.rot90(g, 2)),
         (lambda g: np.rot90(g, 1), lambda g: np.rot90(g, -1)), (np.fliplr, np.fliplr), (np.flipud, np.flipud),
         (lambda g: g.T, lambda g: g.T), (lambda g: np.rot90(g, 2).T, lambda g: np.rot90(g.T, 2))]


def colour_ranks(g, ties=False):
    """Each colour of the grid renamed 10 + its frequency rank, so the same role has the same name in every
    demonstration. Returns (forward map, inverse map). Tied counts: None, or with ties=True the colour that appears
    first (reading order) ranks first."""
    vals, first, counts = np.unique(g.ravel(), return_index=True, return_counts=True)
    if len(set(counts.tolist())) != len(counts) and not ties:
        return None
    order = sorted(range(len(vals)), key=lambda i: (-counts[i], first[i]))
    fwd = {int(vals[i]): 10 + r for r, i in enumerate(order)}
    return fwd, {v: k for k, v in fwd.items()}


def ranks_agree(maps, qmap):
    """A rank that holds the same real colour in every demonstration means that colour, so the query must keep it
    there too (otherwise the renaming would swap roles, e.g. a background that is rarer than the shape)."""
    fixed = {}
    for r in set.intersection(*[set(m[1]) for m in maps]):
        cs = {m[1][r] for m in maps}
        if len(cs) == 1:
            fixed[r] = cs.pop()
    return all(qmap[1].get(r) == c for r, c in fixed.items() if c in qmap[0] or r in qmap[1])


def _rename(g, mp):
    out = g.copy()
    for a, b in mp.items():
        out[g == a] = b
    return out


def _crop_view(g, how):
    """The part of the grid a rule may act on: its content, its largest object, or its inside (a uniform border off)."""
    bg = bg_of(g)
    if how == 'content':
        m = g != bg
    elif how == 'largest':
        objs = objects(g, bg, diag=True, by_color=False)
        if not objs:
            return None
        m = max(objs, key=lambda o: o[1].sum())[1]
    else:
        ring = np.concatenate([g[0], g[-1], g[:, 0], g[:, -1]])
        if g.shape[0] < 3 or g.shape[1] < 3 or len(set(ring.tolist())) != 1:
            return None
        return g[1:-1, 1:-1]
    if not m.any():
        return None
    r0, r1, c0, c1 = bbox(m)
    return g[r0:r1 + 1, c0:c1 + 1]


def rank_view(solver, pairs, queries, ties=False):
    """Run any grid learner with colours renamed by frequency rank (0 = most common), so a colour's role has the same
    name in every demonstration. Output colours that are new in their demonstration keep one fixed name each (from 9
    down). Predictions are mapped back to the query's own colours. [(cost, name, preds)] like the learner's own."""
    xs, ys, qs = [A(a) for a, _ in pairs], [A(b) for _, b in pairs], [A(q) for q in queries]
    maps = [colour_ranks(x, ties) for x in xs]
    qmaps = [colour_ranks(q, ties) for q in qs]
    if any(m is None for m in maps + qmaps) or not all(ranks_agree(maps, qm) for qm in qmaps):
        return []
    new = sorted({int(c) for x, y in zip(xs, ys) for c in np.unique(y) if c not in np.unique(x)})
    fixed = {c: 9 - i for i, c in enumerate(new)}
    if any(len(m[0]) > 10 - len(new) for m in maps + qmaps):
        return []
    fwd = [{c: v - 10 for c, v in m[0].items()} for m in maps]
    if all(all(a == b for a, b in f.items()) for f in fwd) and all(c == v for c, v in fixed.items()):
        return []               # renaming changes nothing: the learner has seen this task already
    vp = []
    for x, y, f in zip(xs, ys, fwd):
        my = {c: f[c] if c in f else fixed[c] for c in np.unique(y).tolist()}
        vp.append((_rename(x, f).tolist(), _rename(y, my).tolist()))
    vq = [_rename(q, {c: v - 10 for c, v in m[0].items()}).tolist() for q, m in zip(qs, qmaps)]
    back_fixed = {v: c for c, v in fixed.items()}
    out = []
    for cost, name, preds in solver(vp, vq):
        res = []
        for p, m in zip(preds, qmaps):
            p = A(p)
            inv = {v - 10: c for v, c in m[1].items()}
            if not set(np.unique(p).tolist()) <= set(inv) | set(back_fixed):
                res = None
                break
            res.append(_rename(p, {**back_fixed, **inv}).tolist())
        if res:
            out.append((cost + 0.2, name + '@ranks' + ('-ties' if ties else ''), res))
    return out


def solve_cropped(pairs, queries, seconds, seen):
    """Families fitted from a cropped input to the output (crop, then rule)."""
    import time
    t0 = time.monotonic()
    out = []
    for how in ('content', 'largest', 'inside'):
        xs = [_crop_view(A(a), how) for a, _ in pairs]
        qs = [_crop_view(A(q), how) for q in queries]
        if any(v is None for v in xs + qs) or all(v.shape == A(a).shape for v, (a, _) in zip(xs, pairs)):
            continue
        if all(v.shape == A(b).shape and (v == A(b)).all() for v, (_, b) in zip(xs, pairs)):
            continue                     # the crop alone is the answer: the program search has that already
        vp = [(v.tolist(), b) for v, (_, b) in zip(xs, pairs)]
        for fam in FAMILIES:
            if time.monotonic() - t0 > seconds:
                return out
            try:
                for name, run in fam(vp):
                    preds = [run(q) for q in qs]
                    if all(p is not None for p in preds):
                        key = str([p.tolist() for p in preds])
                        if key not in seen:
                            seen.add(key)
                            out.append((0.45, f'{name}@crop-{how}', [p.tolist() for p in preds]))
                    break
            except Exception:
                continue
    return out


def _object_boxes(x, bg, pad, diag):
    from scipy.ndimage import label
    lab, n = label(x != bg, structure=np.ones((3, 3)) if diag else None)
    out = []
    for i in range(1, n + 1):
        r, c = np.nonzero(lab == i)
        out.append((max(0, r.min() - pad), min(x.shape[0], r.max() + 1 + pad), max(0, c.min() - pad), min(x.shape[1], c.max() + 1 + pad)))
    return out


def object_subpairs(pairs, pad, diag):
    """Same shape in and out, every changed cell inside an input object's box (padded by `pad`): the (crop in, crop out)
    pairs of every object of every demonstration, or None."""
    sub, multi = [], False
    for a, b in pairs:
        x, y = A(a), A(b)
        if x.shape != y.shape:
            return None
        bg = BG_HINT[0] if BG_HINT[0] is not None else int(np.bincount(x.ravel()).argmax())
        bs = _object_boxes(x, bg, pad, diag)
        if not bs or len(bs) > 30:
            return None
        m = np.zeros(x.shape, bool)
        for r0, r1, c0, c1 in bs:
            m[r0:r1, c0:c1] = True
        if ((x != y) & ~m).any():
            return None
        multi |= len(bs) >= 2
        sub += [(x[r0:r1, c0:c1].tolist(), y[r0:r1, c0:c1].tolist()) for r0, r1, c0, c1 in bs]
    if not multi or len(sub) > 60 or all(len(s[0]) * len(s[0][0]) == 1 for s in sub) or all(s[0] == s[1] for s in sub):
        return None
    return sub


def apply_per_object(run, q, pad, diag):
    x = A(q)
    bg = BG_HINT[0] if BG_HINT[0] is not None else int(np.bincount(x.ravel()).argmax())
    bs = _object_boxes(x, bg, pad, diag)
    if not bs or len(bs) > 30:
        return None
    out, done = x.copy(), np.zeros(x.shape, bool)
    for r0, r1, c0, c1 in bs:
        p = run(x[r0:r1, c0:c1])
        if p is None:
            return None
        p = A(p)
        if p.shape != (r1 - r0, c1 - c0):
            return None
        region = out[r0:r1, c0:c1]
        clash = done[r0:r1, c0:c1] & (region != p)
        if clash.any():
            return None
        out[r0:r1, c0:c1] = p
        done[r0:r1, c0:c1] = True
    return out


def solve_objects(pairs, queries, seconds, seen):
    """Families fitted on the crops of single objects (0.4.6): a rule that acts on each object alone is learned from
    every object of every demonstration, then applied object by object to the query."""
    import time
    t0 = time.monotonic()
    out = []
    for pad, diag in ((0, True), (1, True), (0, False), (1, False)):
        sub = object_subpairs(pairs, pad, diag)
        if sub is None:
            continue
        for fam in FAMILIES:
            if time.monotonic() - t0 > seconds:
                return out
            try:
                for name, run in fam(sub):
                    preds = [apply_per_object(run, q, pad, diag) for q in queries]
                    full = [apply_per_object(run, a, pad, diag) for a, _ in pairs]
                    if all(p is not None for p in preds) and all(f is not None and (f == A(b)).all() for f, (_, b) in zip(full, pairs)):
                        key = str([p.tolist() for p in preds])
                        if key not in seen:
                            seen.add(key)
                            out.append((0.45, f'{name}@objects-p{pad}{"d" if diag else ""}', [p.tolist() for p in preds]))
                    break
            except Exception:
                continue
        if out:
            break
    return out


def solve_objects_learners(pairs, queries, seconds=6.0):
    """The cell rules and the program search fitted on per-object crops (0.4.6): [(cost, name, preds)]. A rule is kept
    only if, applied object by object, it rebuilds every demonstration output exactly."""
    import time
    from . import arc_cellrules, arc_dsl
    t0 = time.monotonic()
    bgs = {int(np.bincount(A(a).ravel()).argmax()) for a, _ in pairs}
    hint = bgs.pop() if len(bgs) == 1 else None
    out, seen = [], set()
    old = BG_HINT[0]
    BG_HINT[0] = hint
    try:
        for pad, diag in ((0, True), (1, True), (0, False), (1, False)):
            left = seconds - (time.monotonic() - t0)
            if left < 0.5:
                break
            sub = object_subpairs(pairs, pad, diag)
            if sub is None:
                continue
            grids = [A(a) for a, _ in pairs] + [A(q) for q in queries]
            boxes = []
            for g in grids:
                bg = hint if hint is not None else int(np.bincount(g.ravel()).argmax())
                bs = _object_boxes(g, bg, pad, diag)
                if not bs or len(bs) > 30:
                    break
                boxes.append(bs)
            if len(boxes) != len(grids):
                continue
            crops = [g[r0:r1, c0:c1].tolist() for g, bs in zip(grids, boxes) for r0, r1, c0, c1 in bs]
            for maker, fn in (('cell', lambda: arc_cellrules.solve(sub, crops)),
                              ('dsl', lambda: arc_dsl.search([a for a, _ in sub], [b for _, b in sub], crops, seconds=max(0.5, min(5.0, left - 0.5))))):
                try:
                    res = fn()[:3]
                except Exception:
                    res = []
                for cost, name, preds in res:
                    if len(preds) != len(crops):
                        continue
                    k, built = 0, []
                    for g, bs in zip(grids, boxes):
                        o, done, bad = g.copy(), np.zeros(g.shape, bool), False
                        for r0, r1, c0, c1 in bs:
                            pr = A(preds[k]); k += 1
                            if pr.shape != (r1 - r0, c1 - c0) or (done[r0:r1, c0:c1] & (o[r0:r1, c0:c1] != pr)).any():
                                bad = True
                                continue
                            o[r0:r1, c0:c1] = pr
                            done[r0:r1, c0:c1] = True
                        built.append(None if bad else o)
                    demo, qs = built[:len(pairs)], built[len(pairs):]
                    if any(b is None for b in built) or not all((d == A(b)).all() for d, (_, b) in zip(demo, pairs)):
                        continue
                    key = str([q.tolist() for q in qs])
                    if key not in seen:
                        seen.add(key)
                        out.append((0.5 + cost * 0.5, f'{maker}:{name}@objects-p{pad}{"d" if diag else ""}', [q.tolist() for q in qs]))
            if out:
                break
    finally:
        BG_HINT[0] = old
    return out


def solve(pairs, queries, seconds=8.0):
    bgs = {int(np.bincount(A(a).ravel()).argmax()) for a, _ in pairs}
    BG_HINT[0] = bgs.pop() if len(bgs) == 1 else None
    try:
        return _solve(pairs, queries, seconds)
    finally:
        BG_HINT[0] = None


def _solve(pairs, queries, seconds=8.0):
    """[(cost, name, [prediction per query])] for every family rule that fits all demonstrations exactly. Each family
    is also fitted with colours renamed by frequency rank, and under the 8 rotations and mirrors (a rule found that
    way is mapped back), within `seconds`."""
    import time
    t0 = time.monotonic()
    out, seen = [], set()
    plan = [(0, False), (0, 'ranks'), (0, 'ties')] + [(k, False) for k in range(1, len(VIEWS))] + [(k, 'ranks') for k in range(1, len(VIEWS))]
    for k, norm in plan:
        fwd, back = VIEWS[k]
        if (k or norm) and time.monotonic() - t0 > seconds:
            break
        if norm:
            maps = [colour_ranks(fwd(A(a)), norm == 'ties') for a, _ in pairs]
            qmaps = [colour_ranks(fwd(A(q)), norm == 'ties') for q in queries]
            if any(m is None for m in maps + qmaps) or not all(ranks_agree(maps, qm) for qm in qmaps):
                continue
            # an output colour not in its input keeps its own name; it must not be one the renaming could produce
            vp = [(_rename(fwd(A(a)), m[0]).tolist(), _rename(fwd(A(b)), {c: v for c, v in m[0].items() if c in np.unique(A(a))}).tolist())
                  for (a, b), m in zip(pairs, maps)]
        else:
            vp = [(fwd(A(a)).tolist(), fwd(A(b)).tolist()) for a, b in pairs]
        for fam in FAMILIES:
            if (k or norm) and time.monotonic() - t0 > seconds:
                break
            try:
                for name, run in fam(vp):
                    preds = []
                    for qi, q in enumerate(queries):
                        if norm:
                            p = run(_rename(fwd(A(q)), qmaps[qi][0]))
                            if p is not None:
                                if (p >= 10).any() and not set(np.unique(p[p >= 10]).tolist()) <= set(qmaps[qi][1]):
                                    p = None
                                else:
                                    p = back(_rename(p, qmaps[qi][1]))
                        else:
                            p = run(fwd(A(q)))
                            p = None if p is None else back(p)
                        if p is None:
                            break
                        preds.append(p.tolist())
                    if len(preds) == len(queries):
                        key = str(preds)
                        if key not in seen:
                            seen.add(key)
                            out.append((0.3 if not (k or norm) else 0.4, name + (f'@view{k}' if k else '') + (f'@{norm}' if norm else ''), preds))
                        break
            except Exception:
                continue
    left = seconds - (time.monotonic() - t0)
    if left > 0.5 and not out:
        out += solve_cropped(pairs, queries, left, seen)
    left = seconds - (time.monotonic() - t0)
    if left > 0.5 and not out:
        out += solve_objects(pairs, queries, left, seen)
    return out
