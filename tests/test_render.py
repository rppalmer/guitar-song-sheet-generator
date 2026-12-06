"""Tests for building the note and the PDF.

The PDF tests need Microsoft Edge or Google Chrome and are skipped without one.
Run with: python3 -m unittest
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from songsheet.render import (
    chart_rows, find_browser, rows_to_html, rows_to_text, split_everywhere, split_tall, width_for,
)

ROOT = Path(__file__).resolve().parent.parent


class Chart(unittest.TestCase):
    def test_chord_names_sit_over_their_frets(self):
        rows = chart_rows(["Em", "C", "Bm"], {"Em": "022000", "C": "x32010", "Bm": "x-x-12-11-12-10"}, 80)
        names = rows[0][1]
        high_e = rows[1][1]  # top string row is high e
        self.assertTrue(high_e.startswith("e|"))
        for col, name, fret in zip([c for c, _ in names], ["Em", "C", "Bm"], ["0", "0", "10"]):
            self.assertEqual(high_e[col:col + len(fret)], fret, name)

    def test_too_many_chords_for_one_row_wrap_into_a_second_chart(self):
        names = ["C", "D", "E", "F", "G", "A", "B", "Am", "Em", "Dm"]
        d = {"C": "x32010", "D": "xx0232", "E": "022100", "F": "xx3211", "G": "320003",
             "A": "x02220", "B": "x2444x", "Am": "x02210", "Em": "022000", "Dm": "xx0231"}
        rows = chart_rows(names, d, 40)
        self.assertGreater(sum(1 for kind, _ in rows if kind == "chords"), 1)
        for kind, value in rows:
            if kind == "text":
                self.assertLessEqual(len(value), 40)

    def test_a_second_shape_sits_next_to_the_first_under_the_same_name(self):
        rows = chart_rows(["Amadd9", "F"], {"Amadd9": "x07500", "F": "xx3211"}, 80,
                          alternatives={"Amadd9": ["x02410"]})
        names = rows[0][1]
        self.assertEqual([n for _, n in names], ["Amadd9", "Amadd9", "F"])
        d_string = rows[4][1]
        self.assertEqual([d_string[c] for c, _ in names], ["7", "2", "3"])


class Rows(unittest.TestCase):
    def test_text_keeps_chord_columns(self):
        rows = [("label", "[Verse 1]"), ("chords", [(0, "Em"), (6, "C")]), ("text", "Hello there")]
        self.assertEqual(rows_to_text(rows), "[Verse 1]\nEm    C\nHello there")

    def test_html_bolds_chords_and_labels_and_escapes_text(self):
        rows = [("label", "[Verse 1]"), ("chords", [(0, "Em"), (6, "C")]), ("text", "Rock & <roll>")]
        self.assertEqual(rows_to_html(rows), "<b>[Verse 1]</b>\n<b>Em</b>    <b>C</b>\nRock &amp; &lt;roll&gt;")

    def test_a_tall_section_splits_between_lines_not_inside_them(self):
        rows = [("label", "[Verse]")]
        for n in range(30):
            rows += [("chords", [(0, "G")]), ("text", f"line {n}")]
        chunks = split_tall(rows, 10)
        self.assertGreater(len(chunks), 1)
        self.assertEqual(sum(chunks, []), rows)
        for chunk in chunks:
            self.assertLessEqual(len(chunk), 10)
            self.assertNotEqual(chunk[-1][0], "chords")  # a chord row stays with its lyric

    def test_a_tab_stave_is_never_split(self):
        stave = [("text", f"{s}|--0--|") for s in "EBGDAE"]
        rows = [("text", "intro")] + stave + stave
        chunks = split_tall(rows, 8)
        for chunk in chunks:
            tab = [r for r in chunk if "|" in r[1]]
            self.assertIn(len(tab), (0, 6, 12))

    def test_split_everywhere_keeps_labels_chords_and_wrapped_ends_together(self):
        rows = [("label", "[Verse]"), ("chords", [(0, "G")]), ("text", "a long line that"),
                ("text", "  wraps here"), ("chords", [(0, "C")]), ("text", "second line")]
        chunks = split_everywhere(rows)
        self.assertEqual(sum(chunks, []), rows)
        self.assertEqual(chunks[0], rows[:4])  # label, chords, lyric and its wrapped end
        self.assertEqual(chunks[1], rows[4:])

    def test_a_piece_starting_with_a_blank_row_keeps_it_in_the_html(self):
        from songsheet.format import Block
        from songsheet.render import build_html
        rows = [("text", "one"), ("text", ""), ("text", "two")]
        page = build_html("t", "", [], [Block(None, rows)], 10, split_all=True)
        self.assertIn("<pre>\n\ntwo</pre>", page)  # the browser drops the first newline only

    def test_column_width_at_the_size_tested_by_hand(self):
        self.assertEqual(width_for(10.5), 40)


class Check(unittest.TestCase):
    def run_check(self, text, *args):
        with tempfile.TemporaryDirectory() as tmp:
            song = Path(tmp) / "song.txt"
            song.write_text(text)
            out = subprocess.run([sys.executable, "-m", "songsheet", "check", str(song),
                                  "--artist", "A", "--title", "B", *args],
                                 cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_alt_shape_is_checked_and_reported_with_its_chord(self):
        report = self.run_check("[Intro]\nAmadd9 F\n", "--fingering", "Amadd9=x07500",
                                "--alt", "Amadd9=x02410", "--alt", "F=133211")
        amadd9 = next(c for c in report["chords"] if c["chord"] == "Amadd9")
        self.assertEqual(amadd9["fingering"], "x07500")
        self.assertEqual([(a["fingering"], a["ok"]) for a in amadd9["alternatives"]], [("x02410", True)])

    def test_alt_shape_that_plays_the_wrong_notes_is_flagged(self):
        report = self.run_check("[Intro]\nC\n", "--alt", "C=320003")
        self.assertFalse(report["chords"][0]["alternatives"][0]["ok"])

    def test_report_says_what_happened_to_each_tab(self):
        text = "[Intro]\ne|--0--|\nB|--1--|\nG|--2--|\nD|--2--|\nA|--0--|\nE|-----|\n"
        report = self.run_check(text)
        self.assertEqual(report["tabs"], [{"section": "Intro", "result": "replaced with chord names",
                                           "chords": ["Am"]}])
        self.assertEqual([c["chord"] for c in report["chords"]], ["Am"])


@unittest.skipUnless(find_browser(), "needs Microsoft Edge or Google Chrome")
class WholeSong(unittest.TestCase):
    def run_cli(self, *args):
        out = subprocess.run([sys.executable, "-m", "songsheet", *args], cwd=ROOT,
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_sample_song_makes_a_one_page_pdf_and_a_note(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = self.run_cli("make", "examples/sample-song/onenote-paste.txt",
                                  "--artist", "Test Band", "--title", "Paper Lantern", "--out", tmp)
            self.assertEqual(report["pages"], 1)
            folder = Path(tmp) / "Test Band - Paper Lantern"
            note = (folder / "Test Band - Paper Lantern.md").read_text()
            self.assertTrue((folder / "Test Band - Paper Lantern.pdf").exists())
            self.assertIn("# Test Band – Paper Lantern", note)
            self.assertIn("[[Test Band - Paper Lantern.pdf]]", note)
            self.assertEqual(note.count("You warmed my hands"), 1)  # repeated chorus collapsed

    def test_a_section_taller_than_a_column_does_not_leave_page_one_empty(self):
        # One unlabeled section of 45 chord-and-lyric pairs: 90 rows, more than one column holds.
        # Kept in one piece, it was pushed to page 2 and page 1 held only the chord chart.
        song = "".join(f"G{' ' * 10}C\nLine number {n} of a song with no labels\n" for n in range(45))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "song.txt"
            path.write_text(song)
            report = self.run_cli("make", str(path), "--artist", "A", "--title", "B", "--out", tmp)
            self.assertEqual(report["pages"], 1)

    def test_check_reports_the_wrong_g_without_writing_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = self.run_cli("check", "examples/sample-song/onenote-paste.txt",
                                  "--artist", "Test Band", "--title", "Paper Lantern", "--out", tmp)
            problems = [c["chord"] for c in report["chords"] if c["problem"]]
            self.assertEqual(problems, ["G"])
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_existing_song_is_not_overwritten_without_force(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = ["make", "examples/sample-song/source.txt", "--artist", "A", "--title", "B", "--out", tmp]
            self.run_cli(*args)
            again = subprocess.run([sys.executable, "-m", "songsheet", *args], cwd=ROOT,
                                   capture_output=True, text=True)
            self.assertNotEqual(again.returncode, 0)
            self.run_cli(*args, "--force")


if __name__ == "__main__":
    unittest.main()
