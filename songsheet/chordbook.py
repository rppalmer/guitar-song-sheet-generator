"""The chord book: one note in the vault showing every chord shape used by any song sheet,
as chord charts grouped by letter.

It is rebuilt from the song notes themselves, not from a separate list. So it picks up
hand edits to a note, and a deleted song drops out. `make` rebuilds it after each song.
"""

import re
from pathlib import Path

from songsheet.chords import STANDARD_TUNING
from songsheet.render import chart_rows

BOOK_NAME = "Chords.md"
WIDTH = 60  # characters across; narrow enough to read on a phone
STANDARD_LABELS = "e B G D A E"

_STRING_ROW = re.compile(r"^\s*([A-Ga-g][#b]?)\|(.*)$")


def read_chart(note_text, every_block=False):
    """The chord chart at the top of a song note: a list of (name, frets, string labels).
    frets are low E first, like "x02220", or dash-joined when a fret is 10 or higher.
    every_block reads the charts in all code blocks, as in the chord book itself."""
    blocks = re.findall(r"```\n(.*?)```", note_text, re.S)
    if not blocks:
        return []
    lines = "\n".join(blocks if every_block else blocks[:1]).splitlines()
    found = []
    for i in range(len(lines) - 6):
        names = lines[i].split()
        rows = [_STRING_ROW.match(l) for l in lines[i + 1:i + 7]]
        if not names or not all(rows):
            continue
        frets = [re.findall(r"\d+|x|\?", r.group(2)) for r in rows]
        if any(len(f) != len(names) for f in frets):
            continue
        labels = " ".join(r.group(1) for r in rows)
        for n, name in enumerate(names):
            low_first = [frets[s][n] for s in reversed(range(6))]
            if "?" in low_first:
                continue
            joiner = "-" if any(len(f) > 1 for f in low_first) else ""
            found.append((name, joiner.join(low_first), labels))
    return found


def collect(root):
    """{string labels: {chord name: {frets: [song, ...]}}}. The songs decide the order of
    shapes: the most used shape of a chord comes first from every song note under root."""
    shapes = {}
    for folder in sorted(p for p in Path(root).iterdir() if p.is_dir()):
        note = folder / f"{folder.name}.md"
        if not note.exists():
            continue
        for name, frets, labels in read_chart(note.read_text()):
            songs = shapes.setdefault(labels, {}).setdefault(name, {}).setdefault(frets, [])
            if folder.name not in songs:
                songs.append(folder.name)
    return shapes


def _sort_key(name):
    m = re.match(r"([A-G])([#b]?)(.*)", name)
    if not m:
        return ("Z", 0, name)
    return (m.group(1), {"b": 0, "": 1, "#": 2}[m.group(2)], m.group(3))


def build_book(shapes):
    out = ["# Chords", "",
           "Every chord shape used in the song sheets in this folder.",
           "Rebuilt automatically each time a song sheet is made.", ""]
    for labels in sorted(shapes, key=lambda l: l != STANDARD_LABELS):
        by_name = shapes[labels]
        if labels != STANDARD_LABELS:
            out += [f"## Tuning: {' '.join(reversed(labels.split()))}", ""]
        letters = sorted({_sort_key(n)[0] for n in by_name})
        for letter in letters:
            names = sorted((n for n in by_name if _sort_key(n)[0] == letter), key=_sort_key)
            fingerings, alternatives = {}, {}
            for name in names:
                ordered = sorted(by_name[name].items(), key=lambda kv: -len(kv[1]))
                fingerings[name] = ordered[0][0]
                alternatives[name] = [f for f, _ in ordered[1:]]
            tuning = STANDARD_TUNING if labels == STANDARD_LABELS else "".join(reversed(labels.split()))
            rows = chart_rows(names, fingerings, WIDTH, tuning, alternatives)
            chart = []
            for kind, value in rows:
                if kind == "chords":
                    line, col = "", 0
                    for c, n in value:
                        line += " " * (c - col) + n
                        col = c + len(n)
                    chart.append(line)
                else:
                    chart.append(value)
            heading = "##" if labels == STANDARD_LABELS else "###"
            out += [f"{heading} {letter}", "", "```", *chart, "```", ""]
    return "\n".join(out)


def update(root):
    """Rebuild the chord book. Returns (path, shapes added since the last build)."""
    path = Path(root) / BOOK_NAME
    before = {(n, f) for n, f, _ in read_chart(path.read_text(), every_block=True)} if path.exists() else set()
    shapes = collect(root)
    path.write_text(build_book(shapes))
    after = {(name, frets) for by_name in shapes.values() for name, f in by_name.items() for frets in f}
    return path, sorted(after - before, key=lambda nf: _sort_key(nf[0]))
