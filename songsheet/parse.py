"""Read a song pasted as chords-over-lyrics text, from OneNote, a website, or typed by hand.

What it understands:
- Section labels: "[Verse 1]", "Verse 1:", "CHORUS", "[Chorus x2]". Names are standardized.
- Chord lines above lyric lines. Each chord keeps its column, so we know which word it sits over.
- Chord-only lines (like an intro) and lyric-only lines.
- Capo and tuning lines.
- Chord charts at the top, in the vertical "e: 0 2 0" or "e|--0--" style, or one per line ("G: 320003").
- OneNote's two-column paste, where each line is "left column<TAB>right column".
- Guitar tab ("e|---0---|"), kept as one tab line. songsheet.tab decides what to do with it.

It records what was written. It does not judge timing or fix chords; later steps do that.
"""

import re
from dataclasses import dataclass, field

from songsheet.chords import parse_chord, _parse_tuning, tuning_down
from songsheet.tab import read_tab


@dataclass
class Line:
    kind: str                                   # "pair", "chords", "lyric" or "tab"
    chords: list = field(default_factory=list)  # (column, chord name) pairs
    lyric: str | None = None
    repeat_mark: str = ""                       # like "(x2)" at the end of a chord line or tab
    tab: list = field(default_factory=list)     # (string name, row) pairs, top string first


@dataclass
class Section:
    label: str | None
    lines: list = field(default_factory=list)   # empty means "repeat the earlier section with this label"
    repeat: int = 1


@dataclass
class Song:
    sections: list = field(default_factory=list)
    fingerings: dict = field(default_factory=dict)  # chord name -> fingering, low E first
    capo: int | None = None
    tuning: str | None = None                       # None means standard tuning


# ---------- OneNote two-column paste ----------

def looks_like_onenote_columns(text):
    lines = [l for l in text.splitlines() if l.strip()]
    with_tabs = [l for l in lines if "\t" in l]
    return len(with_tabs) >= 3 and len(with_tabs) >= 0.3 * len(lines)


def split_onenote_columns(text):
    """Each line is 'left<TAB>right'. Return the left column, then the right column."""
    left, right = [], []
    for line in text.splitlines():
        a, _, b = line.partition("\t")
        left.append(a.rstrip())
        right.append(b.rstrip())
    return "\n".join(left).strip("\n") + "\n\n" + "\n".join(right).strip("\n") + "\n"


# ---------- chord lines ----------

# Things that can sit on a chord line without making it a lyric: bar lines, repeat marks, "no chord".
_IGNORABLE = re.compile(r"^(\|+|:?\|\|?:?|[(\[]?\s*[x×]\s*\d+\s*[)\]]?|[(\[]?\d+\s*[x×][)\]]?|-+|N\.?C\.?|%)$", re.I)


def _chord_name(token):
    try:
        return parse_chord(token).name
    except ValueError:
        return None


def chords_on_line(line):
    """If every word on the line is a chord (or a bar line / repeat mark), return the chords
    with their columns. Otherwise return None: it is a lyric."""
    chords = []
    for m in re.finditer(r"\S+", line):
        token, column = m.group(), m.start()
        if _IGNORABLE.match(token):
            continue
        if token.strip("|") != token and token.strip("|"):
            # A bar line stuck to a chord: "|Fmaj7" or "Dm|"
            column += len(token) - len(token.lstrip("|"))
            token = token.strip("|")
        found = _chord_run(token, column)
        if found is None:
            return None
        chords += found
    return chords or None


def _marked_chord(token):
    """A chord name, keeping a trailing "*" that websites use for "strum once": G* stays G*.
    A chord in brackets, a quick or optional chord, keeps them too: (E) stays (E)."""
    if len(token) > 2 and token[0] == "(" and token[-1] == ")":
        inner = _marked_chord(token[1:-1])
        return inner and f"({inner})"
    star = token.endswith("*") and len(token) > 1
    name = _chord_name(token[:-1] if star else token)
    return name and name + ("*" if star else "")


def _chord_run(token, column):
    """One chord, or chords joined by dashes like "G-D-G*", each at its own column."""
    found = []
    for piece in token.split("-") if "-" in token.strip("-") else [token]:
        name = _marked_chord(piece)
        if name is None:
            return None
        found.append((column, name))
        column += len(piece) + 1
    return found


def repeat_mark_on_line(line):
    """'(x2)', 'x2' or '2x' on a chord line, standardized to '(x2)'. Empty if none."""
    for token in line.split():
        m = re.match(r"^[(\[]?\s*(?:[x×]\s*(\d+)|(\d+)\s*[x×])\s*[)\]]?$", token, re.I)
        if m:
            return f"(x{m.group(1) or m.group(2)})"
    return ""


# ---------- section labels ----------

_SECTION_WORDS = r"(?:pre[-\s]?chorus|post[-\s]?chorus|chorus|intro|verse|bridge|outro|solo|instrumental|interlude|hook|refrain|break|ending|tag)"
_BRACKET_LABEL = re.compile(r"^\s*\[([^\]]+)\]\s*:?\s*$")
_PLAIN_LABEL = re.compile(rf"^\s*({_SECTION_WORDS}(?:\s*\d+)?(?:\s*\(?\s*(?:[x×]\s*\d+|\d+\s*[x×])\s*\)?)?)\s*:?\s*$", re.I)
_REPEAT = re.compile(r"\s*\(?\s*(?:[x×]\s*(\d+)|(\d+)\s*[x×])\s*\)?\s*$", re.I)


def _label(line):
    """Return (standard label, repeat count) if the line is a section label, else None."""
    m = _BRACKET_LABEL.match(line) or _PLAIN_LABEL.match(line)
    if not m:
        return None
    text = m.group(1).strip()
    repeat = 1
    r = _REPEAT.search(text)
    if r:
        repeat = int(r.group(1) or r.group(2))
        text = text[: r.start()].strip()
    low = text.lower()
    if re.match(r"^pre[-\s]?chorus", low):
        text = "Pre-Chorus" + text[len(re.match(r"^pre[-\s]?chorus", low).group()):]
    elif re.match(r"^post[-\s]?chorus", low):
        text = "Post-Chorus" + text[len(re.match(r"^post[-\s]?chorus", low).group()):]
    else:
        text = " ".join(w.capitalize() for w in text.split())
    return text, repeat


# ---------- song details: capo, tuning, chord charts ----------

_CAPO = re.compile(r"^\s*capo\b\D*?(\d+)", re.I)
_NO_CAPO = re.compile(r"^\s*(no\s+capo|capo\s*[:\-]?\s*(none|no|off|no\s+capo))\s*$", re.I)
_TUNING = re.compile(r"^\s*tuning\s*[:\-]?\s*(.+?)\s*$", re.I)
_NAMED_TUNINGS = {"drop d": "DADGBE", "dadgad": "DADGAD"}

_STRING_ROW = re.compile(r"^\s*([eEbBgGdDaA])\s*[:|]\s*(.*)$")
_CHART_HEADER = re.compile(r"^\s*chords?\s*:?\s*$", re.I)
_ONE_LINE_DEF = re.compile(r"^\s*(\S+?)\s*(?::|=|\s)\s*([xX\d]{6}|[xX\d]{1,2}(?:[-\s][xX\d]{1,2}){5})\s*$")


_WORDS_DOWN = [
    (re.compile(r"^(half|1/2|½)[\s-]*step[\s-]*down|^(eb|e\s*flat|e♭)\s+standard"), 1),
    (re.compile(r"^(whole|full|1)[\s-]*step[\s-]*down|^d\s+standard"), 2),
]


def read_tuning(value):
    """A tuning as written in a song or on the command line. None means standard."""
    low = value.lower().strip()
    if low.startswith("standard") or low.replace(" ", "") == "eadgbe":
        return None
    if low in _NAMED_TUNINGS:
        return _NAMED_TUNINGS[low]
    for pattern, drop in _WORDS_DOWN:
        if pattern.match(low):
            return tuning_down(drop)
    try:
        _parse_tuning(value)
        return re.sub(r"\s+", "", value)
    except ValueError:
        return value  # something like "Half step down": kept as written


def _fingering(frets_low_first):
    if any(f.isdigit() and int(f) > 9 for f in frets_low_first):
        return "-".join(frets_low_first)
    return "".join(frets_low_first)


def _read_chart(lines, i):
    """A vertical chart: a line of chord names, then six string rows. Returns {name: fingering} or None."""
    names = chords_on_line(lines[i])
    if not names or i + 6 >= len(lines):
        return None
    rows = [_STRING_ROW.match(lines[i + k]) for k in range(1, 7)]
    if not all(rows):
        return None
    values = [re.findall(r"\d+|[xX]", r.group(2)) for r in rows]
    if any(len(v) != len(names) for v in values):
        return None
    low_first = rows[1].group(1) in "aA"  # "E A D G B e" from the top means low string first
    if not low_first:
        values.reverse()
    return {name: _fingering([v[n].lower() for v in values]) for n, (_, name) in enumerate(names)}


def _take_song_details(lines, song):
    """Pull out capo, tuning and chord charts. Return the lines that are left.
    Inside a section, one chord over a tab is a strum in the song, not a chord chart."""
    keep = [True] * len(lines)
    in_section = False
    for i, line in enumerate(lines):
        if not keep[i]:
            continue
        if _label(line):
            in_section = True
        chart = _read_chart(lines, i)
        if chart and (len(chart) > 1 or not in_section):
            song.fingerings.update(chart)
            for k in range(i, i + 7):
                keep[k] = False
            if i > 0 and _CHART_HEADER.match(lines[i - 1]):
                keep[i - 1] = False
            continue
        if _NO_CAPO.match(line):
            keep[i] = False
        elif m := _CAPO.match(line):
            song.capo = int(m.group(1))
            keep[i] = False
        elif m := _TUNING.match(line):
            # Websites run the capo onto the tuning line: "Tuning: Eb Ab Db Gb Bb EbCapo: No capo"
            tuning, *rest = re.split(r"(?i)capo", m.group(1), maxsplit=1)
            capo = rest[0] if rest else ""
            tuning = re.split(r"(?i)key\s*:", tuning, maxsplit=1)[0]  # and the key: "EKey: C#m"
            song.tuning = read_tuning(tuning)
            if fret := re.search(r"\d+", capo):
                song.capo = int(fret.group())
            keep[i] = False
        elif (m := _ONE_LINE_DEF.match(line)) and _chord_name(m.group(1)):
            frets = re.findall(r"\d+|[xX]", m.group(2)) if re.search(r"[-\s]", m.group(2)) else list(m.group(2))
            song.fingerings[_chord_name(m.group(1))] = _fingering([f.lower() for f in frets])
            keep[i] = False
    return [l for l, k in zip(lines, keep) if k]


# ---------- the whole song ----------

def parse_song(text):
    if looks_like_onenote_columns(text):
        text = split_onenote_columns(text)
    song = Song()
    lines = [l.rstrip() for l in text.expandtabs(8).splitlines()]
    lines = _take_song_details(lines, song)

    current = None
    i = 0
    while i < len(lines):
        line = lines[i]
        i += 1
        if not line.strip():
            continue
        label = _label(line)
        if label:
            current = Section(label[0], repeat=label[1])
            song.sections.append(current)
            continue
        if current is None:
            current = Section(None)
            song.sections.append(current)
        tab = read_tab(lines, i - 1)
        if tab:
            current.lines.append(Line("tab", tab=tab[0], repeat_mark=f"(x{tab[2]})" if tab[2] > 1 else ""))
            i = tab[1]
            continue
        chords = chords_on_line(line)
        if chords:
            nxt = lines[i] if i < len(lines) else ""
            if nxt.strip() and not chords_on_line(nxt) and not _label(nxt) and not read_tab(lines, i):
                current.lines.append(Line("pair", chords, nxt))
                i += 1
            else:
                current.lines.append(Line("chords", chords, repeat_mark=repeat_mark_on_line(line)))
        else:
            current.lines.append(Line("lyric", lyric=line))
    return song
