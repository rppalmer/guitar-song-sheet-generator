"""Tests for the chord book built from song notes."""

import tempfile
import unittest
from pathlib import Path

from songsheet import chordbook
import re

from songsheet.render import chart_rows, find_browser, rows_to_text


def _note(chords):
    """A song note with a chord chart, the way render.build_note writes it."""
    chart = rows_to_text(chart_rows(list(chords), {n: f[0] for n, f in chords.items()}, 60,
                                    alternatives={n: f[1:] for n, f in chords.items()}))
    return f"# Song\n\n```\n{chart}\n```\n\n```\n[Verse]\nG\nwords\n```\n"


class ReadChart(unittest.TestCase):
    def test_reads_names_and_shapes_low_string_first(self):
        found = chordbook.read_chart(_note({"G": ["320003"], "Bb": ["xx3331", "x13331"]}))
        self.assertEqual([(n, f) for n, f, _ in found],
                         [("G", "320003"), ("Bb", "xx3331"), ("Bb", "x13331")])

    def test_high_frets_are_dash_joined(self):
        found = chordbook.read_chart(_note({"D": ["x-5-7-7-7-10"]}))
        self.assertEqual(found[0][1], "x-5-7-7-7-10")


class Book(unittest.TestCase):
    def test_shows_each_shape_once_and_reports_new_ones(self):
        with tempfile.TemporaryDirectory() as tmp:
            for song, chords in (("A - One", {"G": ["320003"]}),
                                 ("B - Two", {"G": ["320003"], "C": ["x32010"]})):
                (Path(tmp) / song).mkdir()
                (Path(tmp) / song / f"{song}.md").write_text(_note(chords))
            path, added = chordbook.update(tmp, pdf=False)
            self.assertEqual(added, [("C", "x32010"), ("G", "320003")])
            text = path.read_text()
            self.assertEqual({(n, f) for n, f, _ in chordbook.read_chart(text, every_block=True)},
                             {("C", "x32010"), ("G", "320003")})
            self.assertIn("e|--3--", text)  # high e on top, labelled lower-case
            _, added = chordbook.update(tmp, pdf=False)
            self.assertEqual(added, [])


# Enough shapes for several charts under one letter, and for more than one printed page.
MANY = {f"{root}{kind}": ["x02210"] for root in "ABCDEFG" for kind in ("", "m", "7", "m7", "sus2", "sus4", "maj7")}


def _shapes(chords):
    return {chordbook.STANDARD_LABELS: {n: {f[0]: ["Song"]} for n, f in chords.items()}}


class PrintedBook(unittest.TestCase):
    def test_every_chart_is_a_block_a_page_break_cannot_split(self):
        page = chordbook.build_book_html(_shapes(MANY))
        blocks = re.findall(r'<div class="gss-keep">(.*?)</div>', page, re.S)
        charts = re.findall(r"<pre>(.*?)</pre>", page, re.S)
        self.assertEqual(sum(b.count("<pre>") for b in blocks), len(charts))
        for chart in charts:
            self.assertEqual(len(chart.splitlines()), 7)  # names, then six strings, all in one block
        self.assertIn(".gss-book .gss-keep {\n  break-inside: avoid;", page)

    def test_a_letter_heading_stays_with_its_first_chart(self):
        page = chordbook.build_book_html(_shapes(MANY))
        for letter in "ABCDEFG":
            self.assertRegex(page, rf'<div class="gss-keep"><h2>{letter}</h2><pre>')

    def test_a_tuning_heading_stays_with_the_chart_under_it(self):
        shapes = {**_shapes({"G": ["320003"]}), "e B G D A D": {"D5": {"00023x": ["Song"]}}}
        page = chordbook.build_book_html(shapes)
        self.assertIn('<div class="gss-keep"><h2>Tuning: D A D G B e</h2><h3>D</h3><pre>', page)

    def test_the_note_links_to_the_printable_version(self):
        self.assertIn("Print version: [[Chords.pdf]]", chordbook.build_book(_shapes({"G": ["320003"]})))

    @unittest.skipUnless(find_browser(), "needs Microsoft Edge or Google Chrome")
    def test_update_writes_the_pdf(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "A - One").mkdir()
            (Path(tmp) / "A - One" / "A - One.md").write_text(_note({"G": ["320003"]}))
            chordbook.update(tmp)
            self.assertTrue((Path(tmp) / "Chords.pdf").exists())
