"""Tests for the chord dictionary and for choosing which fingering goes on the sheet.

Run with: python3 -m unittest
"""

import unittest

from songsheet.chords import check, identify
from songsheet.voicings import choose_fingering, find_voicing, load_dictionary


class Dictionary(unittest.TestCase):
    def test_every_entry_really_plays_its_chord(self):
        for name, fingering in load_dictionary().items():
            with self.subTest(chord=name):
                self.assertTrue(check(name, fingering)["ok"], check(name, fingering))

    def test_your_preferred_shapes_are_in_it(self):
        d = load_dictionary()
        self.assertEqual((d["D"], d["B"]), ("xx0232", "x2444x"))


class FindVoicing(unittest.TestCase):
    def test_finds_a_simple_shape_for_a_chord_not_in_the_dictionary(self):
        fingering = find_voicing("C#m")
        result = check("C#m", fingering)
        self.assertTrue(result["ok"])
        self.assertFalse(result["inversion"])
        frets = [int(f) for f in fingering.replace("-", "") if f.isdigit() and f != "0"]
        self.assertLessEqual(len(frets), 4)

    def test_returns_none_for_a_chord_it_cannot_name(self):
        self.assertIsNone(find_voicing("Hm"))


class ChooseFingering(unittest.TestCase):
    def setUp(self):
        self.d = load_dictionary()

    def choose(self, name, supplied):
        return choose_fingering(name, supplied, self.d)

    def test_your_correct_fingering_is_kept(self):
        c = self.choose("Em7", "022030")
        self.assertEqual((c["fingering"], c["source"], c["problem"]), ("022030", "yours", False))

    def test_open_strings_you_do_not_play_are_fixed_to_your_usual_shape(self):
        c = self.choose("D", "000232")
        self.assertEqual((c["fingering"], c["source"], c["problem"]), ("xx0232", "yours, fixed", False))
        self.assertTrue(c["note"])

    def test_open_low_e_under_c_follows_the_same_habit(self):
        c = self.choose("C", "032010")
        self.assertEqual(c["fingering"], "x32010")
        self.assertTrue(c["note"])

    def test_a_wrong_fingering_is_replaced_and_flagged(self):
        c = self.choose("G", "020030")
        self.assertEqual((c["fingering"], c["problem"]), ("320003", True))
        self.assertIn("Em7", c["note"])

    def test_no_fingering_given_uses_the_dictionary(self):
        c = self.choose("Am", None)
        self.assertEqual((c["fingering"], c["source"]), ("x02210", "dictionary"))

    def test_no_fingering_and_not_in_dictionary_is_generated(self):
        c = self.choose("C#m", None)
        self.assertEqual(c["source"], "generated")
        self.assertTrue(check("C#m", c["fingering"])["ok"])


if __name__ == "__main__":
    unittest.main()
