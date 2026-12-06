"""Turn a parsed song into printable rows: place chords over words, wrap long lines,
and print repeated sections as just their label.

Rows are ("label", text), ("chords", [(column, name), ...]) or ("text", text).
The renderer turns them into the plain-text note and the bold two-column PDF.
"""

import re
from dataclasses import dataclass, field

from songsheet.tab import wrap_tab

CONTINUATION_INDENT = 2


@dataclass
class Block:
    label: str | None
    rows: list = field(default_factory=list)
    reference: bool = False  # true when this is just "[Chorus]" pointing back to the full copy
    merged_repeats: bool = False  # true when back-to-back repeated lines were printed once with (xN)


# ---------- placing chords over words ----------

def place_chords(chords, lyric):
    """Best-effort placement, as agreed with the user:
    - the lyric's leading spaces are removed and chords shift with it
    - a chord in the middle of a word moves to the start of that word; in
      "Clack-clack-clackin'" each hyphenated part counts as its own word
    - a chord in the gap between words moves to the next word
    - chords past the end of the words go right after the last word (a transition into the next line)
    - chords never overlap
    """
    indent = len(lyric) - len(lyric.lstrip())
    lyric = lyric.strip()
    placed, trailing = [], []
    for col, name in chords:
        col = max(0, col - indent)
        if col >= len(lyric):
            trailing.append(name)
            continue
        if lyric[col] == " ":
            while col < len(lyric) and lyric[col] == " ":
                col += 1
        else:
            while col > 0 and lyric[col - 1] not in " -":  # a hyphen splits words too
                col -= 1
        placed.append([col, name])
    col = len(lyric) + 2
    for name in trailing:
        placed.append([col, name])
        col += len(name) + 2
    for a, b in zip(placed, placed[1:]):
        b[0] = max(b[0], a[0] + len(a[1]) + 1)
    return [tuple(p) for p in placed], lyric


def _width(placed, text):
    return max([len(text)] + [c + len(n) for c, n in placed])


def _split(placed, lyric, b):
    """Split at the space at column b: (left chords, left text, right chords, right text)."""
    cut = b
    while cut < len(lyric) and lyric[cut] == " ":
        cut += 1
    left = [(c, n) for c, n in placed if c < b]
    right = [(c - cut, n) for c, n in placed if c >= b]
    return left, lyric[:b].rstrip(), right, lyric[cut:]


def wrap_pair(placed, lyric, width, indent=CONTINUATION_INDENT):
    """Split a chord/lyric pair at spaces so nothing is wider than `width`.
    Each chord stays over its word. Continuation lines are indented.
    When the rest fits on one more line, the split is balanced so no single word is left alone."""
    rows, pad = [], 0
    while _width(placed, lyric) + pad > width:
        fits = []  # (break column, left width, right width)
        for b, ch in enumerate(lyric):
            if ch == " " and b > 0 and lyric[b - 1] != " ":
                left, left_text, right, right_text = _split(placed, lyric, b)
                left_w = _width(left, left_text) + pad
                if left_w <= width:
                    fits.append((b, left_w, _width(right, right_text) + indent))
        if not fits:
            break  # one word is wider than the column; leave it
        two_rows = [f for f in fits if f[2] <= width]
        if two_rows:
            # most balanced; on a tie, the earlier break, so more words go to the second line
            best = min(two_rows, key=lambda f: (max(f[1], f[2]), f[0]))[0]
        else:
            best = fits[-1][0]  # more than two rows needed: fill this one up
        left, left_text, placed, lyric = _split(placed, lyric, best)
        rows.append(([(c + pad, n) for c, n in left], " " * pad + left_text))
        pad = indent
    rows.append(([(c + pad, n) for c, n in placed], " " * pad + lyric))
    return rows


def wrap_text(text, width, indent=CONTINUATION_INDENT):
    return [t for _, t in wrap_pair([], text.strip(), width, indent)]


def _chord_only_rows(chords, width, repeat_mark=""):
    """Chord-only lines (like an intro) get even two-space spacing, wrapped if needed.
    A repeat mark like "(x2)" goes after the last chord."""
    names = [n for _, n in chords] + ([repeat_mark] if repeat_mark else [])
    rows, row, col = [], [], 0
    for name in names:
        if row and col + len(name) > width:
            rows.append(row)
            row, col = [], 0
        row.append((col, name))
        col += len(name) + 2
    if row:
        rows.append(row)
    return rows


# ---------- back-to-back repeated lines ----------

MAX_CHORD_GROUP = 4


def _line_key(line):
    """Lines are the same if they have the same chords and words. Spacing doesn't count."""
    return (line.kind, tuple(n for _, n in line.chords),
            tuple((line.lyric or "").lower().split()), line.repeat_mark,
            tuple(body for _, body in line.tab))


def consolidate_lines(lines):
    """Find lines repeated back to back. Returns (lines, count) pairs in order.

    - A chord-only line, or a group of up to four chord-only lines, can repeat as a unit.
    - A line with lyrics repeats only on its own. A "(x2)" after a group of lyric lines
      could be read as repeating just the last line, so those are left as written.
    When two ways of grouping cover the same lines, the smaller group wins (C C C C is "C (x4)").
    """
    out, i = [], 0
    while i < len(lines):
        best_size, best_count = 1, 1
        for size in range(1, MAX_CHORD_GROUP + 1):
            group = lines[i:i + size]
            if len(group) < size or (size > 1 and any(l.kind != "chords" for l in group)):
                break
            keys = [_line_key(l) for l in group]
            count = 1
            while [_line_key(l) for l in lines[i + count * size:i + (count + 1) * size]] == keys:
                count += 1
            if count > 1 and size * count > best_size * best_count:
                best_size, best_count = size, count
        out.append((lines[i:i + best_size], best_count))
        i += best_size * best_count
    return out


# ---------- repeated sections ----------

def _section_key(section):
    """Two sections are the same if they have the same words and the same chords in the same order.
    Spacing and punctuation do not count: hand-made sheets often space the same chorus
    differently, and websites add or drop commas and apostrophes (it's, its) between copies. The first copy is printed."""
    words, chords, tabs = [], [], []
    for line in section.lines:
        chords += [n for _, n in line.chords]
        if line.lyric:
            words += [w for w in (re.sub(r"[^\w]", "", w) for w in line.lyric.lower().split()) if w]
        tabs += [body for _, body in line.tab]
    return tuple(words), tuple(chords), tuple(tabs)


def collapse_repeats(sections):
    """Return (section, is_reference) pairs. A section is printed as just its label when it has
    no lines, or when it matches an earlier section with the same label."""
    first = {}
    out = []
    for s in sections:
        if s.label is not None and not s.lines:
            out.append((s, True))
            continue
        key = _section_key(s)
        if s.label is not None and first.get(s.label) == key:
            out.append((s, True))
            continue
        if s.label is not None:
            first.setdefault(s.label, key)
        out.append((s, False))
    return out


def chord_order(sections):
    order = []
    for s in sections:
        for line in s.lines:
            for _, name in line.chords:
                name = re.sub(r"[()*]", "", name)  # "G*" (strum once) and "(E)" are played as G and E
                if name not in order:
                    order.append(name)
    return order


# ---------- whole song ----------

def _label_text(section):
    extra = f" x{section.repeat}" if section.repeat > 1 else ""
    return f"[{section.label}{extra}]"


def layout(song, width, merge_long_repeats=False):
    """Rows for the whole song at this line width.

    A repeated lyric line that is too long to fit on one row with its count is "long".
    A count after a wrapped line could be read as repeating only its last part, so by default
    a long line prints in full each time. With merge_long_repeats it prints once, followed by
    its count on a row of its own that says how many rows it covers: "(both lines x3)".
    """
    blocks = []
    for section, is_reference in collapse_repeats(song.sections):
        block = Block(section.label, reference=is_reference)
        if section.label is not None:
            block.rows.append(("label", _label_text(section)))
        if not is_reference:
            prev_kind = None
            for lines, count in consolidate_lines(section.lines):
                rows = _line_rows(lines, count, width)
                if lines[0].kind == "tab" and prev_kind == "tab":
                    rows = [("text", "")] + rows  # a gap between staves, so each reads on its own
                prev_kind = lines[0].kind
                if count > 1 and lines[0].kind in ("pair", "lyric") and _text_rows(rows) > 1:
                    rows = _line_rows(lines, 1, width)
                    if merge_long_repeats:
                        n = _text_rows(rows)
                        # n is 1 when only the count made the line wrap: the line fits on its own.
                        covers = "" if n == 1 else "both lines " if n == 2 else f"all {n} lines "
                        rows.append(("text", " " * CONTINUATION_INDENT + f"({covers}x{count})"))
                    else:
                        rows *= count
                        count = 1
                if count > 1:
                    block.merged_repeats = True
                block.rows += rows
        blocks.append(block)
    return blocks


def _text_rows(rows):
    return sum(kind == "text" for kind, _ in rows)


@dataclass
class Fit:
    font_pt: float
    width: int
    blocks: list
    pages: int
    merged_long_repeats: bool


def fit(song, font_sizes, width_for, pages_for, max_pages=1):
    """Pick the layout for the PDF: the largest font size that fits on max_pages pages
    (one page, unless the song is too long for one even at the smallest size).

    Long repeated lines are tried in full at every size first. Only if none of those fits
    are they merged (see layout), trying every size again. pages_for(blocks, font_pt) renders
    and returns the page count. The result is always the layout rendered last, so the caller's
    PDF matches it. If nothing fits, that is the last try.
    """
    tried = {}
    result = None
    for merge in (False, True):
        for font_pt in font_sizes:
            width = width_for(font_pt)
            blocks = layout(song, width, merge_long_repeats=merge)
            key = (font_pt, repr([b.rows for b in blocks]))
            if key in tried:
                continue  # nothing long to merge at this size: same layout, already didn't fit
            pages = tried[key] = pages_for(blocks, font_pt)
            result = Fit(font_pt, width, blocks, pages, merge)
            if pages <= max_pages:
                return result
    return result


def _line_rows(lines, count, width):
    """Rows for one line, or for a repeated group printed once with "(xN)"."""
    mark = f"(x{count})" if count > 1 else ""
    first = lines[0]
    if first.kind == "tab":
        inner = int(first.repeat_mark[2:-1]) if first.repeat_mark else 1
        total = inner * count
        return [("text", row) for row in wrap_tab(first.tab, width, f"(x{total})" if total > 1 else "")]
    if first.kind == "chords":
        # One or more chord-only lines. A group goes on one line with bars between: E D A | E (x2)
        names = []
        for n, line in enumerate(lines):
            if n:
                names.append((0, "|"))
            names += line.chords
            if line.repeat_mark:
                names.append((0, line.repeat_mark))
        return [("chords", row) for row in _chord_only_rows(names, width, mark)]
    rows = []
    if first.kind == "pair":
        placed, lyric = place_chords(first.chords, first.lyric)
        if mark:
            lyric += " " + mark
        for chords, text in wrap_pair(placed, lyric, width):
            if chords:
                rows.append(("chords", chords))
            rows.append(("text", text))
    else:
        text = first.lyric.strip() + (" " + mark if mark else "")
        rows += [("text", t) for t in wrap_text(text, width)]
    return rows
