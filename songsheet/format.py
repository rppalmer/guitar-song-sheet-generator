"""Turn a parsed song into printable rows: place chords over words, wrap long lines,
and print repeated sections as just their label.

Rows are ("label", text), ("chords", [(column, name), ...]) or ("text", text).
The renderer turns them into the plain-text note and the bold two-column PDF.
"""

from dataclasses import dataclass, field

CONTINUATION_INDENT = 2


@dataclass
class Block:
    label: str | None
    rows: list = field(default_factory=list)
    reference: bool = False  # true when this is just "[Chorus]" pointing back to the full copy


# ---------- placing chords over words ----------

def place_chords(chords, lyric):
    """Best-effort placement, as agreed with the user:
    - the lyric's leading spaces are removed and chords shift with it
    - a chord in the middle of a word moves to the start of that word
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
            while col > 0 and lyric[col - 1] != " ":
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


# ---------- repeated sections ----------

def _section_key(section):
    """Two sections are the same if they have the same words and the same chords in the same order.
    Spacing does not count: hand-made sheets often space the same chorus differently."""
    words, chords = [], []
    for line in section.lines:
        chords += [n for _, n in line.chords]
        if line.lyric:
            words += line.lyric.lower().split()
    return tuple(words), tuple(chords)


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
                if name not in order:
                    order.append(name)
    return order


# ---------- whole song ----------

def _label_text(section):
    extra = f" x{section.repeat}" if section.repeat > 1 else ""
    return f"[{section.label}{extra}]"


def layout(song, width):
    blocks = []
    for section, is_reference in collapse_repeats(song.sections):
        block = Block(section.label, reference=is_reference)
        if section.label is not None:
            block.rows.append(("label", _label_text(section)))
        if not is_reference:
            for line in section.lines:
                if line.kind == "pair":
                    placed, lyric = place_chords(line.chords, line.lyric)
                    for chords, text in wrap_pair(placed, lyric, width):
                        if chords:
                            block.rows.append(("chords", chords))
                        block.rows.append(("text", text))
                elif line.kind == "chords":
                    for row in _chord_only_rows(line.chords, width, line.repeat_mark):
                        block.rows.append(("chords", row))
                else:
                    for text in wrap_text(line.lyric, width):
                        block.rows.append(("text", text))
        blocks.append(block)
    return blocks
