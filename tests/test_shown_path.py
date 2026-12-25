import os
import tempfile
import unittest
from unittest import mock

from svgforge.build import shown


class ShownPathTest(unittest.TestCase):
    def test_a_path_outside_the_current_folder_does_not_name_the_home_folder(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"HOME": tmp, "USERPROFILE": tmp}):
            self.assertEqual(shown(f"{tmp}/proj/figures"), "~/proj/figures")

    def test_other_paths_stay_as_they_were(self):
        self.assertEqual(shown(os.path.join(os.getcwd(), "figures")), "figures")
        self.assertEqual(shown("../elsewhere/figures"), "../elsewhere/figures")


if __name__ == "__main__":
    unittest.main()
