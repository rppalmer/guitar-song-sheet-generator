"""Tests for the chord checker.

Fingerings are written low E string first, like "x32010".
Run with: python3 -m unittest
"""

import unittest

from songsheet.chords import check, describe_tuning, identify, parse_chord, sounding_notes, steps_down


class SoundingNotes(unittest.TestCase):
    def test_open_c_in_standard_tuning(self):
        self.assertEqual(sounding_notes("x32010"), [None, "C", "E", "G", "C", "E"])

    def test_open_e_minor(self):
        self.assertEqual(sounding_notes("022000"), ["E", "B", "E", "G", "B", "E"])

    def test_frets_above_nine_need_separators(self):
        self.assertEqual(sounding_notes("x-10-12-12-12-10"), [None, "G", "D", "G", "B", "D"])

    def test_alternate_tuning(self):
        self.assertEqual(sounding_notes("000000", tuning="DADGAD"), ["D", "A", "D", "G", "A", "D"])

    def test_steps_down_spots_a_whole_guitar_tuned_down(self):
        self.assertEqual(steps_down("Eb Ab Db Gb Bb Eb"), 1)
        self.assertEqual(steps_down("DGCFAD"), 2)
        self.assertIsNone(steps_down("DADGBE"))   # drop D changes one string: shapes differ
        self.assertIsNone(steps_down("EADGBE"))

    def test_describe_tuning(self):
        self.assertEqual(describe_tuning("EbAbDbGbBbEb"), "half step down (Eb Ab Db Gb Bb Eb)")
        self.assertEqual(describe_tuning("DADGAD"), "DADGAD")

    def test_wrong_number_of_strings_is_an_error(self):
        with self.assertRaises(ValueError):
            sounding_notes("x3201")


class ParseChord(unittest.TestCase):
    def test_major(self):
        c = parse_chord("C")
        self.assertEqual((c.root, c.intervals, c.bass), (0, frozenset({0, 4, 7}), None))

    def test_lowercase_root_is_accepted(self):
        c = parse_chord("em7")
        self.assertEqual((c.root, c.intervals), (4, frozenset({0, 3, 7, 10})))
        self.assertEqual(c.name, "Em7")

    def test_slash_chord_keeps_its_bass(self):
        self.assertEqual(parse_chord("G/B").bass, 11)

    def test_flat_and_sharp_roots(self):
        self.assertEqual(parse_chord("Bb").root, 10)
        self.assertEqual(parse_chord("F#m").root, 6)

    def test_unknown_chord_is_an_error(self):
        with self.assertRaises(ValueError):
            parse_chord("Cxyz")


class Check(unittest.TestCase):
    def test_standard_open_chords_pass(self):
        for name, fingering in [
            ("C", "x32010"), ("D", "xx0232"), ("G", "320003"), ("Em", "022000"),
            ("Am", "x02210"), ("Em7", "022030"), ("F", "133211"), ("F", "xx3211"),
            ("Bm", "xx4432"), ("B", "x2444x"), ("Cadd9", "x32030"), ("C5", "x355xx"),
        ]:
            with self.subTest(chord=name, fingering=fingering):
                self.assertTrue(check(name, fingering)["ok"], check(name, fingering))

    def test_c_with_open_low_e_is_fine_but_marked_as_inversion(self):
        result = check("C", "032010")
        self.assertTrue(result["ok"])
        self.assertTrue(result["inversion"])
        self.assertEqual(result["bass"], "E")

    def test_missing_fifth_is_acceptable(self):
        self.assertTrue(check("C7", "x3231x")["ok"])

    def test_missing_defining_note_fails(self):
        result = check("Cmaj7", "x32010")
        self.assertFalse(result["ok"])
        self.assertEqual(result["missing"], ["B"])

    def test_wrong_chord_fails_and_says_what_it_really_is(self):
        result = check("G", "020030")
        self.assertFalse(result["ok"])
        self.assertEqual(result["extra"], ["E"])
        self.assertEqual(result["fits"][0], "Em7")

    def test_slash_chord_needs_its_bass_note(self):
        self.assertTrue(check("G/B", "x20003")["ok"])
        self.assertFalse(check("G/B", "320003")["ok"])

    def test_open_strings_that_should_be_muted_get_a_fix(self):
        self.assertIn("xx0232", check("D", "000232")["mute_fixes"])
        self.assertIn("x2444x", check("B", "024440")["mute_fixes"])

    def test_no_mute_fixes_when_the_chord_already_passes(self):
        self.assertEqual(check("C", "x32010")["mute_fixes"], [])


class Identify(unittest.TestCase):
    def test_names_a_plain_open_chord(self):
        self.assertEqual(identify("320003")[0], "G")

    def test_lists_every_name_that_fits_simplest_first(self):
        names = identify("022030")
        self.assertEqual(names[0], "Em7")
        self.assertIn("G6/E", names)

    def test_d_with_open_low_strings(self):
        self.assertEqual(identify("000232")[0], "Dadd9/E")


if __name__ == "__main__":
    unittest.main()
