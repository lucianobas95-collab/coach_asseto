import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from acc_coach.app_paths import app_directory, lap_directory, reference_directory


class AppPathsTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))

    def test_frozen_path_is_next_to_executable(self):
        with (
            patch.object(sys, "frozen", True, create=True),
            patch.object(sys, "executable", str(self.root / "ACC_Coach.exe")),
        ):
            self.assertEqual(app_directory(), self.root)
            self.assertEqual(lap_directory(), self.root / "laps")
            self.assertEqual(reference_directory(), self.root / "references")

    def test_prefer_current_folder_if_both_exist(self):
        for name in ("references", "referencias"):
            (self.root / name).mkdir()
        with patch("acc_coach.app_paths.app_directory", return_value=self.root):
            self.assertEqual(reference_directory(), self.root / "references")
