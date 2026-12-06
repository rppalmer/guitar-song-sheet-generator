"""Decide which fingering goes on the sheet for each chord.

Order of preference:
1. Your fingering from the song, if it plays the chord.
2. Your fingering with outside strings muted, when that matches your usual shape.
   (Your charts write 0 for strings you don't play, like D as 000232 for xx0232.)
3. The chord dictionary.
4. A simple shape found by searching the fretboard.
"""

import json
from itertools import product
from pathlib import Path

from songsheet.chords import (
    STANDARD_TUNING, _evaluate, _parse_fingering, _parse_tuning, check, identify, parse_chord,
)

DICTIONARY = Path(__file__).resolve().parent.parent / "data" / "chord-dictionary.json"


def load_dictionary(path=DICTIONARY):
    """Chord name -> fingering. Names are cleaned up the same way as in songs.
    An entry can be a list: the first shape is used, the rest are easier versions (see dictionary_alts)."""
    raw = json.loads(Path(path).read_text())["chords"]
    return {parse_chord(name).name: f[0] if isinstance(f, list) else f for name, f in raw.items()}


def dictionary_alts(path=DICTIONARY):
    """Chord name -> the easier shapes listed after the main one, shown beside it in the chart."""
    raw = json.loads(Path(path).read_text())["chords"]
    return {parse_chord(name).name: f[1:] for name, f in raw.items() if isinstance(f, list) and len(f) > 1}


def _fingering_text(frets):
    sep = "-" if any(f is not None and f > 9 for f in frets) else ""
    return sep.join("x" if f is None else str(f) for f in frets)


def find_voicing(name, tuning=STANDARD_TUNING):
    """Search for an easy shape: at most four fretted strings, within four frets, muted strings only
    on the outside. Prefers the root as the lowest note, then staying near the nut (fret 4 or lower,
    then 7 or lower), then fewer fingers."""
    try:
        chord = parse_chord(name)
    except ValueError:
        return None
    open_notes = _parse_tuning(tuning)
    allowed = set(chord.intervals)
    if chord.bass is not None:
        allowed.add((chord.bass - chord.root) % 12)
    min_strings = 3 if chord.intervals == frozenset({0, 7}) else 4

    best, best_score = None, None
    for base in range(1, 10):
        window = [0] + list(range(base, base + 4))
        options = [[f for f in window if (open_notes[s] + f - chord.root) % 12 in allowed] for s in range(6)]
        for low_mutes in (0, 1, 2):
            for mute_high in (False, True):
                strings = [s for s in range(low_mutes, 6) if not (mute_high and s == 5)]
                if len(strings) < min_strings or any(not options[s] for s in strings):
                    continue
                for combo in product(*(options[s] for s in strings)):
                    frets = [None] * 6
                    for s, f in zip(strings, combo):
                        frets[s] = f
                    pressed = [f for f in frets if f]
                    if len(pressed) > 4 or (pressed and max(pressed) - min(pressed) > 3):
                        continue
                    pitches = [None if f is None else (open_notes[i] + f) % 12 for i, f in enumerate(frets)]
                    result = _evaluate(chord, pitches)
                    if not result["ok"]:
                        continue
                    top = max(pressed, default=0)
                    position = 0 if top <= 4 else 1 if top <= 7 else 2  # near the nut beats fewer fingers
                    score = (result["inversion"], position, len(pressed), top, -len(strings))
                    if best_score is None or score < best_score:
                        best, best_score = frets, score
    return None if best is None else _fingering_text(best)


def _low_open_mutes(fingering):
    """The fingering with its lowest one or two open strings muted (for the 'open low E under C' habit)."""
    frets = _parse_fingering(fingering)
    out = []
    for count in (1, 2):
        if all(f == 0 for f in frets[:count]):
            out.append(_fingering_text([None] * count + frets[count:]))
    return out


def _close_variant(r):
    """The shape has the right bass note and differs from the chord by exactly one note."""
    return (not r["wrong_bass"] and not r["inversion"]
            and len(r["missing"]) + len(r["extra"]) == 1)


def choose_fingering(name, supplied, dictionary, tuning=STANDARD_TUNING, exact=False):
    """Returns {chord, fingering, source, note, problem}.
    problem is true when something needs your attention, not just an FYI.
    exact: the shape was chosen on purpose (--fingering), so an open low string is
    kept as played, not assumed to be a string the player skips."""
    chord = parse_chord(name).name
    preferred = dictionary.get(chord)

    def result(fingering, source, note="", problem=False):
        return {"chord": chord, "fingering": fingering, "source": source, "note": note, "problem": problem}

    if supplied:
        r = check(chord, supplied, tuning)
        if r["ok"] and not r["inversion"]:
            return result(supplied, "yours")
        if r["ok"]:
            # Plays the chord, but an open low string puts another note in the bass (C as 032010).
            if not exact and preferred in _low_open_mutes(supplied):
                return result(preferred, "yours, fixed",
                              f"Your chart has {supplied} (open low string). Used {preferred}, assuming you "
                              f"don't play that string. Tell me if you do; both are a valid {chord}.")
            return result(supplied, "yours")
        what = f"Your fingering {supplied} plays {r['fits'][0]}, not {chord}." if r["fits"] else \
               f"Your fingering {supplied} doesn't play {chord}."
        if preferred and preferred in r["mute_fixes"]:
            return result(preferred, "yours, fixed",
                          f"Your chart has {supplied}; used {preferred}, assuming the open strings aren't played.")
        root_fixes = [f for f in r["mute_fixes"] if not check(chord, f, tuning)["inversion"]]
        if root_fixes and not preferred:
            return result(root_fixes[0], "yours, fixed",
                          f"Your chart has {supplied}; used {root_fixes[0]}, assuming the open strings aren't played.")
        usual = preferred or find_voicing(chord, tuning)
        if _close_variant(r) and usual:
            # Right bass, one note short or one note added: a shape chosen on purpose, like G5 for G.
            change = f"leaves out {r['missing'][0]}" if r["missing"] else f"adds {r['extra'][0]}"
            kept = result(supplied, "yours, variant",
                          f"{what.rstrip('.')}: it {change}. Kept it, and added {usual} "
                          f"as a second shape in the chart.")
            kept["suggested_alt"] = usual
            return kept
        if preferred:
            return result(preferred, "dictionary", f"{what} Used {preferred} instead.", problem=True)
        generated = find_voicing(chord, tuning)
        if generated:
            return result(generated, "generated", f"{what} Used {generated} instead.", problem=True)
        return result(supplied, "yours", f"{what} No replacement found; kept yours.", problem=True)

    if preferred:
        return result(preferred, "dictionary")
    generated = find_voicing(chord, tuning)
    if generated:
        return result(generated, "generated", f"{chord} isn't in the chord dictionary; found {generated}.")
    return result(None, "none", f"Couldn't find a shape for {chord}.", problem=True)
