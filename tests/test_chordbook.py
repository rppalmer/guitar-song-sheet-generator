"""Tests for the chord book built from song notes."""

import tempfile
import unittest
from pathlib import Path

from songsheet import chordbook
from songsheet.render import chart_rows, rows_to_text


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
            path, added = chordbook.update(tmp)
            self.assertEqual(added, [("C", "x32010"), ("G", "320003")])
            text = path.read_text()
            self.assertEqual({(n, f) for n, f, _ in chordbook.read_chart(text, every_block=True)},
                             {("C", "x32010"), ("G", "320003")})
            self.assertIn("e|--3--", text)  # high e on top, labelled lower-case
            _, added = chordbook.update(tmp)
            self.assertEqual(added, [])
