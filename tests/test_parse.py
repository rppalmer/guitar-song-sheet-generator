"""Tests for reading songs pasted as chords-over-lyrics text.

Run with: python3 -m unittest
"""

import unittest
from pathlib import Path

from songsheet.parse import chords_on_line, repeat_mark_on_line, parse_song, split_onenote_columns, looks_like_onenote_columns

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def labels(song):
    return [s.label for s in song.sections]


class ChordAndLyricLines(unittest.TestCase):
    def test_chord_line_above_lyric_becomes_a_pair_with_positions(self):
        song = parse_song("[Verse 1]\nEm               C\nThe birds begin to sing\n")
        line = song.sections[0].lines[0]
        self.assertEqual(line.kind, "pair")
        self.assertEqual(line.chords, [(0, "Em"), (17, "C")])
        self.assertEqual(line.lyric, "The birds begin to sing")

    def test_chord_names_are_cleaned_up(self):
        song = parse_song("[Chorus]\nC    em7\nCold and restless\n")
        self.assertEqual([c for _, c in song.sections[0].lines[0].chords], ["C", "Em7"])

    def test_chords_with_no_lyric_below(self):
        song = parse_song("[Intro]\nEm C D\nEm C D\n")
        lines = song.sections[0].lines
        self.assertEqual([l.kind for l in lines], ["chords", "chords"])
        self.assertEqual([c for _, c in lines[0].chords], ["Em", "C", "D"])

    def test_lyric_with_no_chords(self):
        song = parse_song("[Outro]\nI will find my way!\n")
        line = song.sections[0].lines[0]
        self.assertEqual((line.kind, line.lyric), ("lyric", "I will find my way!"))

    def test_a_lyric_starting_with_a_chord_letter_is_still_a_lyric(self):
        song = parse_song("[Verse 1]\nA smile of joy arrives in me\n")
        self.assertEqual(song.sections[0].lines[0].kind, "lyric")

    def test_do_do_do_is_a_lyric_not_d_diminished(self):
        song = parse_song("[Ending]\nDo do do do (x2)\nOhh wa oh\n")
        self.assertEqual([l.kind for l in song.sections[0].lines], ["lyric", "lyric"])

    def test_repeat_marks_and_bar_lines_on_a_chord_line_are_ignored(self):
        song = parse_song("[Intro]\n| Em | C | D | (x2)\n")
        line = song.sections[0].lines[0]
        self.assertEqual(line.kind, "chords")
        self.assertEqual([c for _, c in line.chords], ["Em", "C", "D"])

    def test_repeat_mark_on_a_chord_line_is_kept(self):
        line = parse_song("[Intro]\n| Am | F | C | G | (x2)\n").sections[0].lines[0]
        self.assertEqual(line.repeat_mark, "(x2)")

    def test_repeat_mark_written_as_2x_is_standardized(self):
        line = parse_song("[Intro]\nAm F 2x\n").sections[0].lines[0]
        self.assertEqual(line.repeat_mark, "(x2)")


class Sections(unittest.TestCase):
    def test_labels_are_standardized(self):
        text = "[pre-chorus]\nla\n\nCHORUS\nla\n\nVerse 2:\nla\n\n[Pre Chorus]\nla\n"
        self.assertEqual(labels(parse_song(text)), ["Pre-Chorus", "Chorus", "Verse 2", "Pre-Chorus"])

    def test_a_label_with_nothing_under_it_is_a_repeat_reference(self):
        song = parse_song("[Chorus]\nla la\n\n[Chorus]\n\n[Outro]\nbye\n")
        self.assertEqual(song.sections[1].lines, [])

    def test_repeat_count_in_the_label(self):
        section = parse_song("[Chorus x2]\nla\n").sections[0]
        self.assertEqual((section.label, section.repeat), ("Chorus", 2))

    def test_lines_before_any_label_go_in_an_unlabeled_section(self):
        song = parse_song("Em C\nHello there\n\n[Chorus]\nla\n")
        self.assertEqual(labels(song), [None, "Chorus"])


class MarkedChords(unittest.TestCase):
    def test_strum_once_star_is_a_chord_and_keeps_its_mark(self):
        self.assertEqual(chords_on_line("    D*        G*"), [(4, "D*"), (14, "G*")])

    def test_dashed_run_is_several_chords_in_place(self):
        self.assertEqual(chords_on_line("C G-D-G*"), [(0, "C"), (2, "G"), (4, "D"), (6, "G*")])

    def test_a_dashed_word_is_still_a_lyric(self):
        self.assertIsNone(chords_on_line("A well-known song"))

    def test_bracketed_chords_and_bracketed_repeat_counts(self):
        self.assertEqual(chords_on_line("C#m - A - (E) - B   [x2]"),
                         [(0, "C#m"), (6, "A"), (10, "(E)"), (16, "B")])
        self.assertEqual(repeat_mark_on_line("C#m - A - (E) - B   [x2]"), "(x2)")

    def test_bar_lines_stuck_to_chords(self):
        self.assertEqual(chords_on_line("|Dm   Em7/D |Dm |"), [(1, "Dm"), (6, "Em7/D"), (13, "Dm")])


class SongDetails(unittest.TestCase):
    def test_capo_and_tuning_are_read_and_not_treated_as_lyrics(self):
        song = parse_song("Capo: 2nd fret\nTuning: DADGAD\n\n[Verse 1]\nla\n")
        self.assertEqual(song.capo, 2)
        self.assertEqual(song.tuning, "DADGAD")
        self.assertEqual(labels(song), ["Verse 1"])

    def test_no_capo_written_as_capo_colon_no_capo(self):
        song = parse_song("Capo: No capo\n[Verse 1]\nla\n")
        self.assertIsNone(song.capo)
        self.assertEqual(labels(song), ["Verse 1"])

    def test_half_step_down_in_words_is_read(self):
        for text in ("Half step down", "1/2 step down", "Eb standard", "half-step down"):
            with self.subTest(text=text):
                self.assertEqual(parse_song(f"Tuning: {text}\n[Verse 1]\nla\n").tuning, "EbAbDbGbBbEb")

    def test_website_tuning_line_with_capo_run_on(self):
        song = parse_song("Tuning: Eb Ab Db Gb Bb EbCapo: No capo\n[Verse 1]\nla\n")
        self.assertEqual((song.tuning, song.capo), ("EbAbDbGbBbEb", None))
        song = parse_song("Tuning: E A D G B ECapo: 3rd fret\n[Verse 1]\nla\n")
        self.assertEqual((song.tuning, song.capo), (None, 3))
        song = parse_song("Tuning: E A D G B EKey: C#mCapo: \n[Verse 1]\nla\n")
        self.assertEqual((song.tuning, song.capo), (None, None))

    def test_standard_tuning_is_left_as_the_default(self):
        self.assertIsNone(parse_song("Tuning: Standard\n[Verse 1]\nla\n").tuning)

    def test_vertical_chord_chart_with_colons(self):
        text = (
            "Chords\n"
            "      G    D   Em\n"
            "e:   3    2    0\n"
            "b:   0    3    0\n"
            "g:   0    2    0\n"
            "d:   0    0    2\n"
            "a:   2    x    2\n"
            "E:   3    x    0\n"
            "\n[Verse 1]\nla\n"
        )
        song = parse_song(text)
        self.assertEqual(song.fingerings, {"G": "320003", "D": "xx0232", "Em": "022000"})
        self.assertEqual(labels(song), ["Verse 1"])

    def test_dashed_chord_chart_with_high_frets(self):
        text = (
            "      G     Bm\n"
            "e|----3-----10---\n"
            "B|----0-----12---\n"
            "G|----0-----11---\n"
            "D|----0-----12---\n"
            "A|----2-----x----\n"
            "E|----3-----x----\n"
        )
        song = parse_song(text)
        self.assertEqual(song.fingerings, {"G": "320003", "Bm": "x-x-12-11-12-10"})

    def test_one_line_chord_definitions(self):
        song = parse_song("G: 320003\nCadd9 = x32030\n\n[Verse 1]\nla\n")
        self.assertEqual(song.fingerings, {"G": "320003", "Cadd9": "x32030"})
        self.assertEqual(labels(song), ["Verse 1"])


class OneNoteColumns(unittest.TestCase):
    def test_split_puts_the_left_column_before_the_right(self):
        text = "[Verse 1]\t[Chorus]\nhello\tla la\n"
        self.assertEqual(split_onenote_columns(text).split(), ["[Verse", "1]", "hello", "[Chorus]", "la", "la"])

    def test_detects_onenote_columns_but_not_plain_text(self):
        self.assertTrue(looks_like_onenote_columns((EXAMPLES / "sample-song" / "onenote-paste.txt").read_text()))
        self.assertFalse(looks_like_onenote_columns((EXAMPLES / "sample-song" / "source.txt").read_text()))


class WholeSong(unittest.TestCase):
    def test_sample_song_from_the_onenote_paste(self):
        song = parse_song((EXAMPLES / "sample-song" / "onenote-paste.txt").read_text())
        self.assertEqual(labels(song), [
            "Intro", "Verse 1", "Pre-Chorus", "Chorus", "Pre-Chorus", "Chorus",
            "Bridge", "Verse 2", "Chorus", "Outro",
        ])
        self.assertEqual(song.fingerings["G"], "020030")
        self.assertEqual(len(song.fingerings), 6)
        first_chorus = song.sections[3].lines[0]
        self.assertEqual([c for _, c in first_chorus.chords], ["C", "D", "Em", "Em7"])
        self.assertEqual(first_chorus.lyric.strip(), "You lit the lamp, a glow I never knew I had.")


if __name__ == "__main__":
    unittest.main()
