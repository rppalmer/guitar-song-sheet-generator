"""Chord checker: works out what a fingering actually plays and compares it to the chord name.

Fingerings are written low E string first. Use one character per string ("x32010"),
or separate the strings with dashes or spaces when a fret is 10 or higher ("x-10-12-12-12-10").
"x" means the string is not played.

Notes are handled as numbers from 0 to 11 (C=0, C#=1 ... B=11), so sharps and flats compare
equal. Notes are shown with sharps.
"""

import re
from dataclasses import dataclass
from itertools import combinations

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
_LETTERS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}

STANDARD_TUNING = "EADGBE"

# Chord types, simplest first. Each lists its notes as steps above the root.
# The order matters: when several names fit the same notes, the simpler one is listed first.
QUALITIES = {
    "": {0, 4, 7},
    "m": {0, 3, 7},
    "5": {0, 7},
    "7": {0, 4, 7, 10},
    "m7": {0, 3, 7, 10},
    "maj7": {0, 4, 7, 11},
    "sus2": {0, 2, 7},
    "sus4": {0, 5, 7},
    "add9": {0, 2, 4, 7},
    "madd9": {0, 2, 3, 7},
    "6": {0, 4, 7, 9},
    "m6": {0, 3, 7, 9},
    "7sus4": {0, 5, 7, 10},
    "7sus2": {0, 2, 7, 10},
    "add11": {0, 4, 5, 7},
    "6add11": {0, 4, 5, 7, 9},
    "9": {0, 2, 4, 7, 10},
    "m9": {0, 2, 3, 7, 10},
    "maj9": {0, 2, 4, 7, 11},
    "dim": {0, 3, 6},
    "aug": {0, 4, 8},
    "dim7": {0, 3, 6, 9},
    "m7b5": {0, 3, 6, 10},
}

# Other ways people write the same chord types.
ALIASES = {
    "maj": "", "M": "", "min": "m", "-": "m",
    "M7": "maj7", "Maj7": "maj7", "7M": "maj7", "min7": "m7", "-7": "m7",
    "sus": "sus4", "add2": "add9", "add4": "add11",
    "+": "aug", "°": "dim", "o7": "dim7", "ø": "m7b5",
}

_CHORD_RE = re.compile(r"^([A-Ga-g])([#b]?)(.*?)(?:/([A-Ga-g])([#b]?))?$")


@dataclass(frozen=True)
class Chord:
    name: str
    root: int
    intervals: frozenset
    bass: int | None  # only set for slash chords like G/B


def _note_number(letter, accidental=""):
    n = _LETTERS[letter.upper()]
    if accidental == "#":
        n += 1
    elif accidental == "b":
        n -= 1
    return n % 12


def parse_chord(name):
    """Turn a chord name like 'Em7' or 'G/B' into its root, notes and bass note."""
    m = _CHORD_RE.match(name.strip())
    if not m:
        raise ValueError(f"Not a chord name: {name!r}")
    letter, accidental, suffix, bass_letter, bass_accidental = m.groups()
    suffix = ALIASES.get(suffix, suffix)
    if suffix not in QUALITIES:
        raise ValueError(f"Unknown chord type {suffix!r} in {name!r}")
    root = _note_number(letter, accidental)
    bass = _note_number(bass_letter, bass_accidental) if bass_letter else None
    clean = letter.upper() + accidental + suffix
    if bass_letter:
        clean += "/" + bass_letter.upper() + bass_accidental
    return Chord(clean, root, frozenset(QUALITIES[suffix]), bass)


def _parse_tuning(tuning):
    notes = re.findall(r"[A-Ga-g][#b]?", tuning)
    if len(notes) != 6:
        raise ValueError(f"A tuning needs six notes, got {tuning!r}")
    return [_note_number(n[0], n[1:]) for n in notes]


FLAT_NAMES = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
_HOW_FAR_DOWN = {1: "half step down", 2: "whole step down", 3: "1½ steps down", 4: "2 steps down"}


def steps_down(tuning):
    """Half steps the whole guitar is tuned below standard, or None.
    When every string drops by the same amount, chord shapes keep their usual names,
    so songs are written as if in standard tuning. Drop D or DADGAD don't count."""
    standard = _parse_tuning(STANDARD_TUNING)
    drops = {(s - t) % 12 for s, t in zip(standard, _parse_tuning(tuning))}
    if len(drops) == 1 and (drop := drops.pop()) in _HOW_FAR_DOWN:
        return drop
    return None


def tuning_down(drop):
    """The six-note tuning for the whole guitar tuned `drop` half steps down, like "EbAbDbGbBbEb"."""
    return "".join(FLAT_NAMES[(n - drop) % 12] for n in _parse_tuning(STANDARD_TUNING))


def describe_tuning(tuning):
    """How to print a tuning on the sheet."""
    try:
        drop = steps_down(tuning)
    except ValueError:
        return tuning
    if drop:
        notes = " ".join(FLAT_NAMES[n] for n in _parse_tuning(tuning))
        return f"{_HOW_FAR_DOWN[drop]} ({notes})"
    return tuning


def _parse_fingering(fingering):
    text = fingering.strip()
    tokens = re.split(r"[-,\s]+", text) if re.search(r"[-,\s]", text) else list(text)
    if len(tokens) != 6:
        raise ValueError(f"A fingering needs six strings, got {fingering!r}")
    frets = []
    for t in tokens:
        if t.lower() == "x":
            frets.append(None)
        elif t.isdigit():
            frets.append(int(t))
        else:
            raise ValueError(f"Bad fret {t!r} in {fingering!r}")
    return frets


def _pitches(fingering, tuning):
    open_notes = _parse_tuning(tuning)
    return [None if f is None else (o + f) % 12 for o, f in zip(open_notes, _parse_fingering(fingering))]


def sounding_notes(fingering, tuning=STANDARD_TUNING):
    """The note each string plays, low E first. None for strings not played."""
    return [None if p is None else NOTE_NAMES[p] for p in _pitches(fingering, tuning)]


def _fifth_is_optional(intervals):
    # A missing fifth is normal in guitar voicings, as long as the chord has a third.
    return 7 in intervals and (3 in intervals or 4 in intervals)


def _required(intervals):
    return intervals - {7} if _fifth_is_optional(intervals) else intervals


def _evaluate(chord, pitches):
    played = [p for p in pitches if p is not None]
    if not played:
        return {"ok": False, "missing": [], "extra": [], "bass": None, "inversion": False, "wrong_bass": False}
    present = {(p - chord.root) % 12 for p in played}
    bass = played[0]
    allowed = set(chord.intervals)
    if chord.bass is not None:
        allowed.add((chord.bass - chord.root) % 12)
    missing = sorted(_required(chord.intervals) - present)
    extra = sorted(present - allowed)
    wrong_bass = chord.bass is not None and bass != chord.bass
    return {
        "ok": not missing and not extra and not wrong_bass,
        "missing": [NOTE_NAMES[(chord.root + i) % 12] for i in missing],
        "extra": [NOTE_NAMES[(chord.root + i) % 12] for i in extra],
        "bass": NOTE_NAMES[bass],
        "inversion": chord.bass is None and bass != chord.root,
        "wrong_bass": wrong_bass,
    }


def _mute(fingering_pitches, strings):
    return [None if i in strings else p for i, p in enumerate(fingering_pitches)]


def _mute_fixes(chord, fingering, pitches):
    """Try muting a few outside strings. Catches charts that write 0 for strings not played.
    Lists every fix that works, fewest muted strings first, since more than one can be right
    (D written as 000232 can be x00232 or xx0232)."""
    frets = _parse_fingering(fingering)
    candidates = [s for s in (0, 1, 5) if frets[s] is not None]
    fixes = []
    for count in (1, 2, 3):
        for strings in combinations(candidates, count):
            if 1 in strings and 0 not in strings and frets[0] is not None:
                continue  # muting A while E still rings is not a real shape
            if _evaluate(chord, _mute(pitches, strings))["ok"]:
                fixed = ["x" if i in strings or f is None else str(f) for i, f in enumerate(frets)]
                sep = "-" if any(f is not None and f > 9 for f in frets) else ""
                fixes.append(sep.join(fixed))
    return fixes


def identify(fingering, tuning=STANDARD_TUNING):
    """Every chord name that exactly fits the notes played, simplest first.
    Names whose root is the lowest note come before slash chords."""
    pitches = _pitches(fingering, tuning)
    played = [p for p in pitches if p is not None]
    if not played:
        return []
    bass = played[0]
    present = set(played)
    found = []
    for root in sorted(present, key=lambda r: (r != bass, r)):
        rel = {(p - root) % 12 for p in present}
        for order, (suffix, intervals) in enumerate(QUALITIES.items()):
            if _required(intervals) <= rel <= intervals:
                name = NOTE_NAMES[root] + suffix
                if root != bass:
                    name += "/" + NOTE_NAMES[bass]
                found.append((root != bass, order, name))
    return [name for _, _, name in sorted(found)]


def check(name, fingering, tuning=STANDARD_TUNING):
    """Compare a chord name with a fingering. Returns a plain dict an AI agent can read.

    ok          the fingering plays the named chord
    notes       note on each string, low E first (None = not played)
    bass        lowest note played
    inversion   true when the lowest note is not the root (fine for strumming; C as 032010)
    missing     notes the chord needs that are not played (a missing fifth is allowed)
    extra       notes played that do not belong to the chord
    wrong_bass  a slash chord whose lowest note is not the one after the slash
    fits        when not ok: names that do fit the fingering
    mute_fixes  when not ok: the same fingering with outside strings muted, if that fixes it
    """
    chord = parse_chord(name)
    pitches = _pitches(fingering, tuning)
    result = {"chord": chord.name, "fingering": fingering, "notes": sounding_notes(fingering, tuning)}
    result.update(_evaluate(chord, pitches))
    result["fits"] = [] if result["ok"] else identify(fingering, tuning)
    result["mute_fixes"] = [] if result["ok"] else _mute_fixes(chord, fingering, pitches)
    return result
