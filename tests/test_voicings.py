"""Tests for the chord dictionary and for choosing which fingering goes on the sheet.

Run with: python3 -m unittest
"""

import unittest

from songsheet.chords import check, identify
from songsheet.voicings import choose_fingering, dictionary_alts, find_voicing, load_dictionary


class Dictionary(unittest.TestCase):
    def test_every_entry_really_plays_its_chord(self):
        for name, fingering in load_dictionary().items():
            with self.subTest(chord=name):
                self.assertTrue(check(name, fingering)["ok"], check(name, fingering))

    def test_every_easier_version_really_plays_its_chord(self):
        for name, shapes in dictionary_alts().items():
            for fingering in shapes:
                with self.subTest(chord=name, fingering=fingering):
                    self.assertTrue(check(name, fingering)["ok"], check(name, fingering))

    def test_barre_chords_come_first_with_the_easier_version_beside(self):
        d, easier = load_dictionary(), dictionary_alts()
        self.assertEqual((d["F#"], easier["F#"]), ("244322", ["xx4322"]))
        self.assertEqual((d["F"], easier["F"]), ("133211", ["xx3211"]))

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

    def test_a_shape_chosen_on_purpose_keeps_its_open_low_string(self):
        # A website's "Am/E" shape, given with --fingering: the low E is played.
        c = choose_fingering("Am", "002210", self.d, exact=True)
        self.assertEqual((c["fingering"], c["source"]), ("002210", "yours"))

    def test_a_wrong_fingering_is_replaced_and_flagged(self):
        c = self.choose("G", "020030")
        self.assertEqual((c["fingering"], c["problem"]), ("320003", True))
        self.assertIn("Em7", c["note"])

    def test_a_close_variant_is_kept_and_the_usual_shape_suggested(self):
        # 3x0033 has no B, so it is G5. Same root, one note short: a deliberate shape, not a mistake.
        c = self.choose("G", "3x0033")
        self.assertEqual((c["fingering"], c["source"], c["problem"]), ("3x0033", "yours, variant", False))
        self.assertEqual(c["suggested_alt"], "320003")
        self.assertIn("G5", c["note"])

    def test_a_close_variant_of_a_slash_chord_is_kept(self):
        # 2x0230 adds an open high E: Dadd9/F#. Right bass, one extra note.
        c = self.choose("D/F#", "2x0230")
        self.assertEqual((c["fingering"], c["source"], c["problem"]), ("2x0230", "yours, variant", False))
        self.assertEqual(c["suggested_alt"], "200232")

    def test_a_shape_with_the_wrong_bass_is_not_a_variant(self):
        c = self.choose("G", "020030")
        self.assertNotIn("suggested_alt", c)

    def test_no_fingering_given_uses_the_dictionary(self):
        c = self.choose("Am", None)
        self.assertEqual((c["fingering"], c["source"]), ("x02210", "dictionary"))

    def test_no_fingering_and_not_in_dictionary_is_generated(self):
        c = self.choose("Ebm", None)
        self.assertEqual(c["source"], "generated")
        self.assertTrue(check("Ebm", c["fingering"])["ok"])


if __name__ == "__main__":
    unittest.main()
