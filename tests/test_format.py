"""Tests for placing chords, wrapping lines and collapsing repeated sections.

Run with: python3 -m unittest
"""

import unittest

from songsheet.format import (
    chord_order, collapse_repeats, layout, place_chords, wrap_pair, wrap_text,
)
from songsheet.parse import parse_song


def chords_over(placed, lyric):
    """Which word each chord sits over: {chord: word}."""
    out = []
    for col, name in placed:
        end = lyric.find(" ", col)
        out.append((name, lyric[col:] if end == -1 else lyric[col:end]))
    return out


class PlaceChords(unittest.TestCase):
    def test_chord_in_the_middle_of_a_word_moves_to_the_start_of_it(self):
        placed, lyric = place_chords([(0, "Em"), (17, "C")], "The birds begin to sing")
        self.assertEqual(chords_over(placed, lyric), [("Em", "The"), ("C", "to")])

    def test_chord_in_a_gap_moves_to_the_next_word(self):
        placed, lyric = place_chords([(4, "D")], "Cold and restless")  # col 4 is the gap after "Lost"
        self.assertEqual(chords_over(placed, lyric), [("D", "and")])

    def test_chords_past_the_end_are_tucked_in_after_the_last_word(self):
        placed, lyric = place_chords([(0, "Em"), (40, "D"), (55, "G")], "And cornfields")
        self.assertEqual(placed, [(0, "Em"), (16, "D"), (19, "G")])

    def test_lyric_indent_is_removed_and_chords_shift_with_it(self):
        placed, lyric = place_chords([(0, "C"), (12, "D")], "  You warmed my hands")
        self.assertEqual(lyric, "You warmed my hands")
        self.assertEqual(chords_over(placed, lyric), [("C", "You"), ("D", "my")])

    def test_chords_never_overlap(self):
        placed, _ = place_chords([(0, "Em7"), (1, "C")], "I can't")
        self.assertGreater(placed[1][0], placed[0][0] + len("Em7"))


class Wrapping(unittest.TestCase):
    def test_short_line_is_not_wrapped(self):
        rows = wrap_pair([(0, "Em")], "Short line", 40)
        self.assertEqual(len(rows), 1)

    def test_long_line_wraps_and_chords_stay_over_their_words(self):
        lyric = "But the rain changes to sunny and bright"
        placed, lyric = place_chords([(0, "C"), (13, "D"), (30, "Em")], lyric)
        rows = wrap_pair(placed, lyric, 30)
        self.assertGreater(len(rows), 1)
        found = []
        for chords, text in rows:
            self.assertLessEqual(len(text), 30)
            found += [(n, w.strip(",")) for n, w in chords_over(chords, text)]
        self.assertEqual(found, [("C", "But"), ("D", "changes"), ("Em", "and")])

    def test_two_row_wraps_are_balanced_instead_of_leaving_one_word(self):
        rows = wrap_pair([], "Morning light is coming slow, and I", 34)
        self.assertEqual(len(rows), 2)
        self.assertGreaterEqual(len(rows[1][1].split()), 2)

    def test_trailing_chords_do_not_leave_a_lonely_last_word(self):
        placed, lyric = place_chords([(0, "C"), (12, "G"), (40, "F"), (45, "Fmaj7")],
                                     "Sing me one more simple song")
        rows = wrap_pair(placed, lyric, 34)
        self.assertGreaterEqual(len(rows[-1][1].split()), 2)
        self.assertEqual([n for chords, _ in rows for _, n in chords], ["C", "G", "F", "Fmaj7"])

    def test_continuation_lines_are_indented(self):
        rows = wrap_pair([], "one two three four five six seven", 15)
        self.assertTrue(rows[1][1].startswith("  "))

    def test_plain_text_wraps_at_word_boundaries(self):
        self.assertEqual(wrap_text("one two three four", 9), ["one two", "  three", "  four"])


class Repeats(unittest.TestCase):
    def test_same_words_and_chords_with_different_spacing_collapse(self):
        song = parse_song("[Chorus]\nC    D\nLa la la\n\n[Verse]\nhi\n\n[Chorus]\nC      D\n  La la la\n")
        kept = collapse_repeats(song.sections)
        self.assertEqual([(s.label, ref) for s, ref in kept],
                         [("Chorus", False), ("Verse", False), ("Chorus", True)])

    def test_same_label_with_different_words_is_kept_in_full(self):
        song = parse_song("[Pre-Chorus]\nEm\nYou won't stay\n\n[Pre-Chorus]\nEm\nYou won't wait\n")
        self.assertEqual([ref for _, ref in collapse_repeats(song.sections)], [False, False])

    def test_empty_label_is_a_reference(self):
        song = parse_song("[Chorus]\nla\n\n[Chorus]\n")
        self.assertEqual([ref for _, ref in collapse_repeats(song.sections)], [False, True])

    def test_chord_order_is_first_appearance(self):
        song = parse_song("[Intro]\nEm C D\n\n[Chorus]\nC  G  Em7\nla la la\n")
        self.assertEqual(chord_order(song.sections), ["Em", "C", "D", "G", "Em7"])


class Layout(unittest.TestCase):
    def test_reference_sections_print_as_just_the_label(self):
        song = parse_song("[Chorus]\nla\n\n[Chorus x2]\n")
        blocks = layout(song, 40)
        self.assertEqual(blocks[1].rows, [("label", "[Chorus x2]")])

    def test_chord_only_lines_get_even_spacing(self):
        blocks = layout(parse_song("[Intro]\nEm      C   D\n"), 40)
        self.assertEqual(blocks[0].rows[1], ("chords", [(0, "Em"), (4, "C"), (7, "D")]))

    def test_repeat_mark_prints_after_the_chords(self):
        blocks = layout(parse_song("[Intro]\n| Am | F | (x2)\n"), 40)
        self.assertEqual(blocks[0].rows[1], ("chords", [(0, "Am"), (4, "F"), (7, "(x2)")]))

    def test_no_row_is_wider_than_the_limit(self):
        text = "[Verse]\nG                  B                       Em            D      C    D\n" \
               "  I bet you laugh, at the thought of me thinking for myself. (myself)\n"
        for block in layout(parse_song(text), 30):
            for kind, value in block.rows:
                width = len(value) if kind != "chords" else max(c + len(n) for c, n in value)
                self.assertLessEqual(width, 30)


if __name__ == "__main__":
    unittest.main()
