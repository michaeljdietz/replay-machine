"""The modules every other one is built on."""
import os
import sys
import tempfile
import unittest
from unittest import mock

from cabinet import KIT

sys.path.insert(0, KIT)
import files  # noqa: E402
import png  # noqa: E402


class Files(unittest.TestCase):

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = folder.name + '/settings.txt'

    def test_numbers_come_back(self):
        files.write_numbers(self.path, 1, 15, 3)
        self.assertEqual(files.read_text(self.path), '1 15 3\n')
        self.assertEqual(files.read_numbers(self.path), [1, 15, 3])

    def test_missing_and_damaged_files_are_empty(self):
        self.assertEqual(files.read_numbers(self.path), [])
        self.assertEqual(files.read_json(self.path, {}), {})
        files.write_text(self.path, 'one two {')
        self.assertEqual(files.read_numbers(self.path), [])
        self.assertEqual(files.read_json(self.path, {}), {})

    def test_power_loss_while_writing_keeps_the_old_file(self):
        files.write_text(self.path, 'old')
        with mock.patch('os.replace', side_effect=OSError('the power went')):
            with self.assertRaises(OSError):
                files.write_text(self.path, 'new')
        self.assertEqual(files.read_text(self.path), 'old')

    def test_nothing_is_left_behind(self):
        files.write_json(self.path, {'a': 1})
        self.assertEqual(os.listdir(os.path.dirname(self.path)), ['settings.txt'])


class Png(unittest.TestCase):

    def test_picture_with_a_palette_comes_back(self):
        picture = png.encode(3, 2, bytes([0, 1, 1, 1, 0, 0]), png.PALETTE, palette=bytes([0, 0, 0, 255, 200, 10]))
        header, lines = png.indexed(picture)
        self.assertEqual(png.size(picture), (3, 2))
        self.assertEqual(header.palette, [(0, 0, 0), (255, 200, 10)])
        self.assertEqual([list(line) for line in lines], [[0, 1, 1], [1, 0, 0]])

    def test_other_pictures_are_refused(self):
        with self.assertRaises(png.Unsupported):
            png.indexed(png.encode(1, 1, bytes(3)))


if __name__ == '__main__':
    unittest.main()
