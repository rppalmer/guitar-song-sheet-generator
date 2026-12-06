"""Tests for guitar tab inside a song: reading it, telling picked notes from strummed chords,
spotting repeats, and fitting it into a column.

Run with: python3 -m unittest
"""

import unittest

from songsheet.format import layout
from songsheet.parse import parse_song
from songsheet.tab import find_repeat, resolve_tabs, tab_chords, wrap_tab

# The intro from a website, with the tab wrapped onto six extra lines at the end.
WRAPPED_INTRO = """[Intro]
   Amadd9
e|-------0-------0-----0-----0-------0----------------0-------0-----0-----0-------
B|-------0-------0-----0-----0-------0----------------0-------0-----0-----0-------
G|-------5-------5-----5-----5-------5----------------5-------5-----5-----5-------
D|-------7-------7-----7-----7-------7----------------7-------7-----7-----7-------
A|----0----------------------------0---------------0----------------------------0-
E|--------------------------------------------------------------------------------
0---------|
0---------|
5---------|
7---------|
----------|
----------|

[Verse 1]
F
la la
"""

STRUMMED = """[Intro]
e|--0---0---|--1---1---|
B|--1---1---|--1---1---|
G|--2---2---|--2---2---|
D|--2---2---|--3---3---|
A|--0---0---|--3---3---|
E|----------|--1---1---|
"""

RIFF = """[Riff]
e|---------|---------|
B|---------|---------|
G|-2-------|---------|
D|---2-----|---------|
A|-----0---|-3-------|
E|---------|---------|
"""


def first_tab(song):
    return next(l for s in song.sections for l in s.lines if l.kind == "tab")


class ReadingTab(unittest.TestCase):
    def test_a_tab_block_becomes_one_tab_line(self):
        song = parse_song(RIFF)
        lines = song.sections[0].lines
        self.assertEqual([l.kind for l in lines], ["tab"])
        self.assertEqual([name for name, _ in lines[0].tab], ["e", "B", "G", "D", "A", "E"])

    def test_wrapped_tails_are_joined_back_onto_their_strings(self):
        song = parse_song(WRAPPED_INTRO)
        tab = first_tab(song).tab
        self.assertTrue(tab[0][1].endswith("-0---------|"))
        self.assertTrue(tab[3][1].endswith("-7---------|"))
        self.assertEqual(len({len(body) for _, body in tab}), 1)

    def test_a_repeat_count_after_one_row_keeps_the_tab_whole(self):
        text = ("[Interlude]\ne|---------|--3--|\nB|---------|--3--|\nG|---------|--0--|\n"
                "D|-----0--2|--0--| x2\nA|--0h2----|--2--|\nE|-3-------|--3--|\n")
        song = parse_song(text)
        resolve_tabs(song)
        lines = song.sections[0].lines
        self.assertEqual([l.kind for l in lines], ["tab"])
        self.assertEqual(lines[0].repeat_mark, "(x2)")
        self.assertEqual(len(lines[0].tab), 6)

    def test_the_chord_name_above_a_tab_is_not_paired_with_it_as_a_lyric(self):
        song = parse_song(WRAPPED_INTRO)
        lines = song.sections[0].lines
        self.assertEqual([l.kind for l in lines], ["chords", "tab"])
        self.assertEqual(labels(song), ["Intro", "Verse 1"])

    def test_one_chord_over_a_tab_inside_a_section_is_not_taken_as_a_chord_chart(self):
        text = "[Intro]\nAm\ne|--0--|\nB|--1--|\nG|--2--|\nD|--2--|\nA|--0--|\nE|-----|\n"
        song = parse_song(text)
        self.assertEqual(song.fingerings, {})
        self.assertEqual([l.kind for l in song.sections[0].lines], ["chords", "tab"])


def labels(song):
    return [s.label for s in song.sections]


class PickedOrStrummed(unittest.TestCase):
    def test_strummed_chords_are_named(self):
        self.assertEqual(tab_chords(first_tab(parse_song(STRUMMED)).tab), ["Am", "F"])

    def test_single_picked_notes_are_not_chords(self):
        self.assertIsNone(tab_chords(first_tab(parse_song(RIFF)).tab))

    def test_a_bass_note_then_a_chord_counts_as_picked(self):
        self.assertIsNone(tab_chords(first_tab(parse_song(WRAPPED_INTRO)).tab))

    def test_strummed_tab_is_replaced_by_its_chord_names(self):
        song = parse_song(STRUMMED)
        report = resolve_tabs(song)
        line = song.sections[0].lines[0]
        self.assertEqual((line.kind, [n for _, n in line.chords]), ("chords", ["Am", "F"]))
        self.assertEqual(report, [{"section": "Intro", "result": "replaced with chord names", "chords": ["Am", "F"]}])

    def test_strummed_tab_under_the_same_chord_name_is_dropped(self):
        song = parse_song("[Intro]\nAm\ne|--0--0--|\nB|--1--1--|\nG|--2--2--|\nD|--2--2--|\nA|--0--0--|\nE|--------|\n")
        resolve_tabs(song)
        self.assertEqual([(l.kind, [n for _, n in l.chords]) for l in song.sections[0].lines], [("chords", ["Am"])])

    def test_picked_tab_is_kept(self):
        song = parse_song(RIFF)
        report = resolve_tabs(song)
        self.assertEqual(song.sections[0].lines[0].kind, "tab")
        self.assertEqual(report, [{"section": "Riff", "result": "kept (picked notes)", "repeat": 1}])


class Repeats(unittest.TestCase):
    def test_a_pattern_played_twice_is_cut_to_one_copy_with_a_count(self):
        song = parse_song(WRAPPED_INTRO)
        unit, count = find_repeat(first_tab(song).tab)
        self.assertEqual(count, 2)
        self.assertEqual(unit[0], ("e", "-------0-------0-----0-----0-------0---------|"))
        self.assertEqual(unit[4], ("A", "----0----------------------------0-----------|"))

    def test_spacing_differences_between_copies_do_not_matter(self):
        tab = [("e", "-0--1---0-1--"), ("B", "-------------")]
        self.assertEqual(find_repeat(tab)[1], 2)

    def test_a_pattern_that_does_not_repeat_is_left_whole(self):
        tab = first_tab(parse_song(RIFF)).tab
        self.assertEqual(find_repeat(tab), (tab, 1))

    def test_resolve_records_the_count_on_the_line(self):
        song = parse_song(WRAPPED_INTRO)
        report = resolve_tabs(song)
        self.assertEqual(first_tab(song).repeat_mark, "(x2)")
        self.assertEqual(report[0]["repeat"], 2)


class Wrapping(unittest.TestCase):
    def test_separate_staves_get_a_blank_row_between_them(self):
        stave = "e|--0--|\nB|--1--|\nG|--0--|\nD|--2--|\nA|--3--|\nE|-----|\n"
        song = parse_song("[Intro]\n" + stave + "\n" + stave.replace("0", "3", 1))
        rows = layout(song, 40)[0].rows
        self.assertEqual([r for r in rows if r[0] == "text"][6], ("text", ""))

    def test_short_tab_stays_on_one_staff_with_the_count_on_the_top_string(self):
        rows = wrap_tab([("e", "--0--|"), ("B", "--1--|")], 40, "(x2)")
        self.assertEqual(rows, ["e|--0--| (x2)", "B|--1--|"])

    def test_long_tab_breaks_at_bar_lines(self):
        tab = [("e", "-1-------|-2-------|-3-------|"), ("B", "---------|---------|---------|")]
        rows = wrap_tab(tab, 24)
        self.assertEqual(rows, [
            "e|-1-------|-2-------|",
            "B|---------|---------|",
            "",
            "e|-3-------|",
            "B|---------|",
        ])

    def test_a_last_staff_with_no_notes_is_dropped(self):
        tab = [("e", "-1--------------0--------|"), ("B", "-------------------------|")]
        rows = wrap_tab(tab, 24)
        self.assertEqual(len([r for r in rows if r.startswith("e")]), 1)
        self.assertTrue(rows[0].endswith("|"))
        self.assertIn("0", rows[0])

    def test_without_bars_it_breaks_where_no_string_has_a_note(self):
        tab = [("e", "--0--0--0--0--0--0--"), ("B", "-1--1--1--1--1--1---")]
        rows = wrap_tab(tab, 12)
        for row in rows:
            self.assertLessEqual(len(row), 12)
        joined = "".join(r[2:] for r in rows if r.startswith("e"))
        self.assertEqual(joined.replace("|", "").rstrip("-"), "--0--0--0--0--0--0")

    def test_layout_never_lets_a_tab_row_run_past_the_column(self):
        song = parse_song(WRAPPED_INTRO.replace("[Intro]", "[Intro]\nC G"))
        for block in layout(song, 30):
            for kind, value in block.rows:
                if kind == "text":
                    self.assertLessEqual(len(value), 30)


if __name__ == "__main__":
    unittest.main()
