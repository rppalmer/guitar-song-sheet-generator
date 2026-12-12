"""Tests for placing chords, wrapping lines and collapsing repeated sections.

Run with: python3 -m unittest
"""

import unittest

from songsheet.format import (
    chord_order, collapse_repeats, consolidate_lines, fit, layout, place_chords, wrap_pair, wrap_text,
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
    def test_a_hyphen_splits_words_for_chord_placement(self):
        placed, _ = place_chords([(0, "G"), (14, "D")], "Clack-clack-clackin' on")
        self.assertEqual(placed, [(0, "G"), (12, "D")])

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

    def test_punctuation_differences_still_collapse(self):
        # The user wants the chorus condensed even when a copy has extra commas.
        song = parse_song("[Chorus]\nC    D\nI do not wish you, to understand.\n\n"
                          "[Chorus]\nC    D\nI do not wish you to understand\n\n"
                          "[Chorus]\nC    D\nI do not wish you, to understand’\n")
        self.assertEqual([ref for _, ref in collapse_repeats(song.sections)], [False, True, True])

    def test_apostrophes_do_not_count(self):
        song = parse_song("[Chorus]\nG\nSo it's left, right\n\n[Chorus]\nG\nSo its left right\n")
        self.assertEqual([ref for _, ref in collapse_repeats(song.sections)], [False, True])

    def test_same_label_with_different_words_is_kept_in_full(self):
        song = parse_song("[Pre-Chorus]\nEm\nYou won't stay\n\n[Pre-Chorus]\nEm\nYou won't wait\n")
        self.assertEqual([ref for _, ref in collapse_repeats(song.sections)], [False, False])

    def test_empty_label_is_a_reference(self):
        song = parse_song("[Chorus]\nla\n\n[Chorus]\n")
        self.assertEqual([ref for _, ref in collapse_repeats(song.sections)], [False, True])

    def test_chord_chart_lists_a_starred_chord_once_by_its_plain_name(self):
        song = parse_song("[Verse]\nG     C\nla la\n\n[Bridge]\nG*    C*\nla la\n")
        self.assertEqual(chord_order(song.sections), ["G", "C"])

    def test_chord_order_is_first_appearance(self):
        song = parse_song("[Intro]\nEm C D\n\n[Chorus]\nC  G  Em7\nla la la\n")
        self.assertEqual(chord_order(song.sections), ["Em", "C", "D", "G", "Em7"])


def kinds_and_counts(groups):
    return [(len(lines), count) for lines, count in groups]


class RepeatedLines(unittest.TestCase):
    def lines(self, text):
        return parse_song("[X]\n" + text).sections[0].lines

    def test_a_repeated_pair_of_chord_lines_becomes_one_group(self):
        groups = consolidate_lines(self.lines("E D A C E\nE\nE D A C E\nE\n"))
        self.assertEqual(kinds_and_counts(groups), [(2, 2)])

    def test_the_same_chord_line_three_times(self):
        self.assertEqual(kinds_and_counts(consolidate_lines(self.lines("C A G\nC A G\nC A G\n"))), [(1, 3)])

    def test_lines_that_do_not_repeat_right_away_are_left_alone(self):
        self.assertEqual(kinds_and_counts(consolidate_lines(self.lines("E\nD\nE\n"))), [(1, 1)] * 3)

    def test_a_repeated_lyric_line_counts_even_with_different_spacing(self):
        text = "C        A\nall the way home tonight\nC          A\n  all the way home tonight\n"
        self.assertEqual(kinds_and_counts(consolidate_lines(self.lines(text))), [(1, 2)])

    def test_groups_of_lyric_lines_are_not_merged(self):
        text = "C\nline one\nG\nline two\nC\nline one\nG\nline two\n"
        self.assertEqual(kinds_and_counts(consolidate_lines(self.lines(text))), [(1, 1)] * 4)

    def test_chord_line_group_prints_on_one_line_with_a_bar_and_count(self):
        blocks = layout(parse_song("[Intro]\nE D A C E\nE\nE D A C E\nE\n"), 40)
        self.assertEqual(blocks[0].rows, [
            ("label", "[Intro]"),
            ("chords", [(0, "E"), (3, "D"), (6, "A"), (9, "C"), (12, "E"), (15, "|"), (18, "E"), (21, "(x2)")]),
        ])

    def test_repeated_lyric_line_prints_once_with_count(self):
        text = "[Bridge]\nC        A\nall the way home\nC        A\nall the way home\nC        A\nall the way home\n"
        rows = layout(parse_song(text), 40)[0].rows
        self.assertEqual(rows[1:], [("chords", [(0, "C"), (8, "A")]), ("text", "all the way home (x3)")])

    def test_blocks_say_whether_lines_were_merged(self):
        blocks = layout(parse_song("[Intro]\nE\nE\n\n[Verse]\nla\n"), 40)
        self.assertEqual([b.merged_repeats for b in blocks], [True, False])

    LONG = "[Bridge]\n" + "C        A\nand it's a long walk down to the harbor in the morning\n" * 3

    def test_long_repeated_line_prints_in_full_each_time(self):
        # A count after a wrapped line could be read as repeating only its last part.
        block = layout(parse_song(self.LONG), 40)[0]
        texts = [v for k, v in block.rows if k == "text"]
        self.assertEqual(sum(t.startswith("and it's") for t in texts), 3)
        self.assertFalse(any("(x" in t for t in texts))
        self.assertFalse(block.merged_repeats)

    def test_long_repeated_line_can_merge_with_the_count_on_its_own_line(self):
        block = layout(parse_song(self.LONG), 40, merge_long_repeats=True)[0]
        texts = [v for k, v in block.rows if k == "text"]
        self.assertEqual(sum(t.startswith("and it's") for t in texts), 1)
        self.assertEqual(texts[-1], "  (both lines x3)")
        self.assertFalse(any("(x3)" in t for t in texts))
        self.assertTrue(block.merged_repeats)

    def test_a_line_that_only_wraps_because_of_its_count_gets_a_plain_count(self):
        song = parse_song("[Bridge]\n" + "Bb        G\nRain on the roof and a fire in the stove\n" * 2)
        block = layout(song, 44, merge_long_repeats=True)[0]
        texts = [v for k, v in block.rows if k == "text"]
        self.assertEqual(texts, ["Rain on the roof and a fire in the stove", "  (x2)"])

    def test_count_names_how_many_lines_it_covers(self):
        block = layout(parse_song(self.LONG), 20, merge_long_repeats=True)[0]
        texts = [v for k, v in block.rows if k == "text"]
        self.assertEqual(texts[-1], f"  (all {len(texts) - 1} lines x3)")

    def test_short_repeated_line_still_merges_in_either_mode(self):
        text = "[Bridge]\nC        A\nall the way home\nC        A\nall the way home\n"
        for merge in (False, True):
            rows = layout(parse_song(text), 40, merge_long_repeats=merge)[0].rows
            self.assertEqual(rows[-1], ("text", "all the way home (x2)"))

    def test_a_line_that_wraps_only_because_of_the_count_is_long(self):
        line = "x" * 35 + " end"  # 39 characters: fits in 40, but not with " (x2)"
        rows = layout(parse_song(f"[V]\n{line}\n{line}\n"), 40)[0].rows
        self.assertEqual(rows[1:], [("text", line), ("text", line)])


class FitOnOnePage(unittest.TestCase):
    """fit() tries long repeats in full at every size first, and merges them only if that can't fit."""
    LONG = RepeatedLines.LONG

    def run_fit(self, text, fits):
        tried = []

        def pages_for(blocks, size):
            merged = any(b.merged_repeats for b in blocks)
            tried.append((size, merged))
            return 1 if fits(size, merged) else 2

        result = fit(parse_song(text), [12, 10, 9], lambda size: 40, pages_for)
        return result, tried

    def test_in_full_wins_when_it_fits_at_any_size(self):
        result, tried = self.run_fit(self.LONG, lambda size, merged: size == 9)
        self.assertEqual((result.font_pt, result.merged_long_repeats), (9, False))
        self.assertEqual(tried, [(12, False), (10, False), (9, False)])

    def test_merges_when_in_full_never_fits(self):
        result, tried = self.run_fit(self.LONG, lambda size, merged: merged)
        self.assertEqual((result.font_pt, result.merged_long_repeats, result.pages), (12, True, 1))
        self.assertEqual(tried, [(12, False), (10, False), (9, False), (12, True)])

    def test_no_second_pass_when_there_is_nothing_long_to_merge(self):
        result, tried = self.run_fit("[V]\nla\nla\n", lambda size, merged: False)
        self.assertEqual(tried, [(12, True), (10, True), (9, True)])  # short repeats merge as always
        self.assertEqual((result.font_pt, result.pages), (9, 2))


    def test_a_two_page_song_takes_the_largest_size_that_fits_two_pages(self):
        def pages_for(blocks, size):
            return {12: 3, 10: 2, 9: 2}[size]
        result = fit(parse_song("[V]\nla\n"), [12, 10, 9], lambda size: 40, pages_for, max_pages=2)
        self.assertEqual((result.font_pt, result.pages), (10, 2))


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


class WideTabTest(unittest.TestCase):
    """Tab at the start of the song prints across the whole page (user's rule, 2026-12-12)."""

    BAR = "--0-----2-----3-----|"
    SONG = ("[Intro]\n"
            "  A                    D\n"
            "e|" + BAR * 2 + "\n" + "B|" + BAR * 2 + "\n" + "G|" + BAR * 2 + "\n"
            "D|" + BAR * 2 + "\n" + "A|" + BAR * 2 + "\n" + "E|" + BAR * 2 + "\n"
            "\n[Verse]\nA\nla la\n"
            "\n[Solo]\n"
            "e|" + BAR * 2 + "\n" + "B|" + BAR * 2 + "\n" + "G|" + BAR * 2 + "\n"
            "D|" + BAR * 2 + "\n" + "A|" + BAR * 2 + "\n" + "E|" + BAR * 2 + "\n")

    def test_tab_before_the_words_is_wide_and_uses_the_whole_page(self):
        blocks = layout(parse_song(self.SONG), 30, wide_width=80)
        intro = blocks[0]
        self.assertTrue(intro.wide)
        tab_rows = [v for k, v in intro.rows if k == "text" and v.startswith("e|")]
        self.assertEqual(len(tab_rows), 1)  # one unbroken staff, not cut to fit a column
        self.assertEqual(tab_rows[0], "e|" + self.BAR * 2)

    def test_tab_later_in_the_song_stays_in_its_column(self):
        blocks = layout(parse_song(self.SONG), 30, wide_width=80)
        solo = blocks[-1]
        self.assertFalse(solo.wide)
        self.assertTrue(all(len(v) <= 30 for k, v in solo.rows if k == "text"))

    def test_without_a_wide_width_nothing_is_wide(self):
        self.assertFalse(any(b.wide for b in layout(parse_song(self.SONG), 30)))

    def test_chord_names_above_tab_stay_over_their_bars_on_each_staff(self):
        intro = layout(parse_song(self.SONG), 30)[0]
        chord_rows = [v for k, v in intro.rows if k == "chords"]
        self.assertEqual([[n for _, n in r] for r in chord_rows], [["A"], ["D"]])
        self.assertEqual(chord_rows[0][0][0], 2)  # over the first bar, where it was written
        self.assertEqual(chord_rows[1][0][0], 2)  # at the start of the second staff, as written


if __name__ == "__main__":
    unittest.main()
