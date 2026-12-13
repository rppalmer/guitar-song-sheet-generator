import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from songsheet import settings


class SettingsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = Path(self.tmp.name) / ".env"
        # Keep the real shell's settings out of these tests.
        names = ("SONGSHEET_OUTPUT_FOLDER", "SONGSHEET_LARGEST_FONT", "SONGSHEET_SMALLEST_FONT")
        patcher = mock.patch.dict(os.environ, {n: "" for n in names})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)

    def write(self, text):
        self.env.write_text(text)

    def test_no_file_uses_the_defaults(self):
        self.assertEqual(settings.output_folder(self.env), settings.DEFAULT_OUTPUT_FOLDER)
        self.assertEqual(settings.font_sizes(env_file=self.env),
                         [12, 11.5, 11, 10.5, 10, 9.5, 9, 8.5, 8])

    def test_reads_the_output_folder_with_a_home_folder_shortcut(self):
        self.write('# a comment\n\nSONGSHEET_OUTPUT_FOLDER="~/Vault/Music"\n')
        self.assertEqual(settings.output_folder(self.env), Path.home() / "Vault" / "Music")

    def test_size_range_runs_largest_first_in_half_points(self):
        self.write("SONGSHEET_LARGEST_FONT=10.5\nSONGSHEET_SMALLEST_FONT=9pt\n")
        self.assertEqual(settings.font_sizes(env_file=self.env), [10.5, 10, 9.5, 9])

    def test_smallest_option_overrides_the_file(self):
        self.write("SONGSHEET_LARGEST_FONT=9\nSONGSHEET_SMALLEST_FONT=8.5\n")
        self.assertEqual(settings.font_sizes(7.5, env_file=self.env), [9, 8.5, 8, 7.5])

    def test_shell_setting_wins_over_the_file(self):
        self.write("SONGSHEET_LARGEST_FONT=12\n")
        with mock.patch.dict(os.environ, {"SONGSHEET_LARGEST_FONT": "9"}):
            self.assertEqual(settings.font_sizes(env_file=self.env), [9, 8.5, 8])

    def test_refuses_sizes_that_make_no_sense(self):
        self.write("SONGSHEET_LARGEST_FONT=big\n")
        with self.assertRaises(SystemExit):
            settings.font_sizes(env_file=self.env)
        self.write("SONGSHEET_LARGEST_FONT=8\nSONGSHEET_SMALLEST_FONT=9\n")
        with self.assertRaises(SystemExit):
            settings.font_sizes(env_file=self.env)
        self.write("SONGSHEET_SMALLEST_FONT=6\n")
        with self.assertRaises(SystemExit):
            settings.font_sizes(env_file=self.env)


if __name__ == "__main__":
    unittest.main()
