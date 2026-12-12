"""Guitar tab inside a song.

Songs copied from websites often include tab: one row per string, like "e|---0---3---|".
This module:
- reads a tab block, and glues back on the tails that a website wrapped onto extra lines
- tells strummed chords from picked notes. A tab where every note is part of a chord
  (three or more strings struck together) is swapped for the chord names. A tab with any
  string picked on its own is kept.
- finds a tab that plays the same pattern more than once, so it can print once with "(x2)"
- breaks a long tab into shorter staves that fit a column, at bar lines where it can
"""

import re

from songsheet.chords import STANDARD_TUNING, identify

# What may appear in a tab row after the string name: dashes, frets, bar lines and the
# usual technique marks (hammer-on, pull-off, bend, release, slides, vibrato, harmonics, mutes).
_TAB_BODY = r"[-0-9|hpbrxX/\\~^().*<>sv=]"
_TAB_ROW = re.compile(rf"^\s*([A-Ga-g][#b]?)\s*\|({_TAB_BODY}*)\s*$")
_TAB_TAIL = re.compile(rf"^\s*({_TAB_BODY}+)\s*$")
# A repeat count written after one of the rows: "D|--0--| x2" or "(x2)".
_ROW_REPEAT = re.compile(r"\s+\(?[xX]\s?(\d+)\)?\s*$")
MIN_STRINGS = 4
MIN_EVENTS_IN_REPEAT = 2


def _without_repeat(line):
    """The row without a trailing repeat count, and the count (1 if none)."""
    m = _ROW_REPEAT.search(line)
    return (line[:m.start()], int(m.group(1))) if m else (line, 1)


def _is_row(line):
    m = _TAB_ROW.match(_without_repeat(line)[0])
    return bool(m) and m.group(2).count("-") >= 3


def _is_tail(line):
    m = _TAB_TAIL.match(line)
    return bool(m) and "-" in m.group(1)


def read_tab(lines, i):
    """If a tab block starts at lines[i], return (rows, index after it, repeat count).
    Otherwise None. rows is a list of (string name, body) pairs, top row first, as written.
    The repeat count is 1 unless a row ends with one, like "| x2"."""
    end = i
    while end < len(lines) and _is_row(lines[end]):
        end += 1
    if end - i < MIN_STRINGS:
        return None
    rows = [list(_TAB_ROW.match(_without_repeat(l)[0]).groups()) for l in lines[i:end]]
    repeat = max(_without_repeat(l)[1] for l in lines[i:end])
    n = len(rows)
    # A website that wraps long tab puts the rest of each string on its own line, in the same order.
    while end + n <= len(lines) and all(_is_tail(l) for l in lines[end:end + n]):
        for row, tail in zip(rows, lines[end:end + n]):
            row[1] += tail.strip()
        end += n
    width = max(len(body) for _, body in rows)
    return [(name, body.ljust(width, "-")) for name, body in rows], end, repeat


# ---------- notes ----------

def _events(tab):
    """The moments something is played, left to right: (column, {row index: fret})."""
    found = {}
    for r, (_, body) in enumerate(tab):
        for m in re.finditer(r"\d+", body):
            found.setdefault(m.start(), {})[r] = int(m.group())
    return sorted(found.items())


def _low_string_first(tab):
    """Tab is written high e on top. Reverse that unless it's clearly written low E on top."""
    names = [n for n, _ in tab]
    flipped = names[0] == "E" and names[-1] == "e"
    return list(range(len(tab))) if flipped else list(reversed(range(len(tab))))


def tab_chords(tab, tuning=STANDARD_TUNING):
    """If every note in the tab is part of a chord, return the chord names in order,
    with back-to-back repeats of the same chord shown once. Otherwise None."""
    events = _events(tab)
    if not events or len(tab) != 6:
        return None
    order = _low_string_first(tab)
    names = []
    for _, frets in events:
        if len(frets) < 3:
            return None
        fingering = "-".join(str(frets[r]) if r in frets else "x" for r in order)
        found = identify(fingering, tuning)
        if not found:
            return None
        if not names or names[-1] != found[0]:
            names.append(found[0])
    return names


# ---------- repeats ----------

def find_repeat(tab):
    """If the whole tab plays one pattern several times, return (one copy, count).
    Only the order of notes counts, not the number of dashes between them."""
    events = _events(tab)
    notes = [tuple(sorted(f.items())) for _, f in events]
    n = len(notes)
    for size in range(MIN_EVENTS_IN_REPEAT, n // 2 + 1):
        if n % size or notes != notes[:size] * (n // size):
            continue
        start_one, start_two = events[0][0], events[size][0]
        last = events[size - 1][0]
        last_width = max(len(str(f)) for f in events[size - 1][1].values())
        cut = start_two - start_one  # keep the same lead-in before the next copy as before the first
        if cut <= last + last_width - 1:
            cut = start_two
        unit = []
        for name, body in tab:
            part = body[:cut]
            unit.append((name, part if part.endswith("|") else part + "|"))
        return unit, n // size
    return tab, 1


# ---------- fitting a column ----------

def _break_points(tab):
    """Columns after which every string can be cut: bar lines first, then places with no note."""
    width = len(tab[0][1])
    bars, gaps = set(), set()
    for c in range(width):
        chars = {body[c] for _, body in tab}
        if chars == {"|"}:
            bars.add(c + 1)
        # a cut between c-1 and c is safe when no string has a number running across it
        if 0 < c and all(not (body[c - 1].isdigit() and body[c].isdigit()) for _, body in tab) \
                and all(body[c] == "-" for _, body in tab):
            gaps.add(c)
    return bars, gaps


def _staff_cuts(tab, width, mark=""):
    """Where long tab is cut into staves: (start, end) columns of each staff's body."""
    pad = max(len(n) for n, _ in tab)
    # one spare for the closing bar line each staff gets
    room = max(8, width - (pad + 1) - 1 - (len(mark) + 1 if mark else 0))
    total = len(tab[0][1])
    bars, gaps = _break_points(tab)

    cuts, start = [], 0
    while total - start > room:
        limit = start + room
        best = max((b for b in bars if start < b <= limit), default=None)
        if best is None:
            best = max((g for g in gaps if start < g <= limit), default=limit)
        cuts.append((start, best))
        start = best
    cuts.append((start, total))
    # A last staff with no notes is only the trailing dashes: leave it off.
    if len(cuts) > 1 and not any(re.search(r"\d", body[start:]) for _, body in tab):
        cuts.pop()
    return cuts


def wrap_tab_rows(tab, width, mark="", chords=None):
    """Rows ("text" or "chords") no wider than `width`. Long tab becomes several staves, with a
    blank row between them. A repeat mark like "(x2)" goes after the top string of the last staff.

    chords are the names written above the tab, as (column, name) pairs counted from the start
    of the tab line as written. Each staff gets the names over its own bars, so a name stays
    over the notes it was written over."""
    pad = max(len(n) for n, _ in tab)
    prefix = [n.ljust(pad) + "|" for n, _ in tab]
    cuts = _staff_cuts(tab, width, mark)

    rows = []
    for k, (a, b) in enumerate(cuts):
        if k:
            rows.append(("text", ""))
        if chords:
            last = k == len(cuts) - 1
            # a name past the last cut (over trailing dashes) goes on the last staff
            here = [(c - len(prefix[0]), n) for c, n in chords
                    if a <= c - len(prefix[0]) < b or (last and c - len(prefix[0]) >= b)
                    or (k == 0 and c - len(prefix[0]) < a)]
            placed, end = [], 0
            for c, n in here:
                col = max(len(prefix[0]) + max(c - a, 0), end)
                placed.append((col, n))
                end = col + len(n) + 1
            if placed:
                rows.append(("chords", placed))
        for r, (_, body) in enumerate(tab):
            part = body[a:b]
            row = prefix[r] + (part if part.endswith("|") else part + "|")
            if mark and r == 0 and k == len(cuts) - 1:
                row += " " + mark
            rows.append(("text", row))
    return rows


def wrap_tab(tab, width, mark=""):
    """The tab's rows as plain text (see wrap_tab_rows)."""
    return [text for _, text in wrap_tab_rows(tab, width, mark)]


# ---------- the whole song ----------

def resolve_tabs(song, tuning=STANDARD_TUNING):
    """Swap strummed-chord tab for chord names and find repeats in picked tab.
    Changes the song in place and returns a report of what was done to each tab."""
    from songsheet.parse import Line

    report = []
    for section in song.sections:
        out = []
        for line in section.lines:
            if line.kind != "tab":
                out.append(line)
                continue
            names = tab_chords(line.tab, tuning)
            if names:
                report.append({"section": section.label or "(no label)",
                               "result": "replaced with chord names", "chords": names})
                before = out[-1] if out else None
                if before and before.kind == "chords" and [n for _, n in before.chords] == names:
                    continue  # the chord name is already written above the tab
                out.append(Line("chords", [(0, n) for n in names], repeat_mark=line.repeat_mark))
                continue
            written = int(line.repeat_mark[2:-1]) if line.repeat_mark else 1  # "| x2" on the tab
            unit, count = find_repeat(line.tab)
            if count > 1:
                line.tab = unit
            count *= written
            if count > 1:
                line.repeat_mark = f"(x{count})"
            report.append({"section": section.label or "(no label)",
                           "result": "kept (picked notes)", "repeat": count})
            out.append(line)
        section.lines = out
    return report
