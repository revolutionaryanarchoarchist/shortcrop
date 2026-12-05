"""Unit tests for the parts of shotcrop that don't need a screen or Tesseract."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import shotcrop as sc  # noqa: E402

try:
    from PIL import Image, ImageDraw
except ImportError:  # pragma: no cover
    Image = None


def defaults(**over):
    vals = {k: d for k, _, d, _ in sc.FIELDS}
    vals.update(over)
    return vals


@unittest.skipIf(Image is None, "Pillow not installed")
class DetectPanel(unittest.TestCase):
    """A dark desktop, a cream page, and a slightly lighter panel with 'text'."""

    def setUp(self):
        import tempfile
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "shot.png")
        img = Image.new("RGB", (400, 300), (30, 30, 40))
        d = ImageDraw.Draw(img)
        d.rectangle([10, 40, 389, 289], fill=(242, 229, 203))   # page background
        d.rectangle([50, 60, 349, 259], fill=(246, 239, 222))   # text panel (300x200)
        for y in range(80, 240, 20):                            # fake text lines
            d.rectangle([70, y, 330, y + 6], fill=(20, 20, 20))
        img.save(self.path)

    def tearDown(self):
        self.dir.cleanup()

    def test_finds_panel(self):
        geometry, color = sc.detect_panel(self.path, 4, 0)
        self.assertEqual(geometry, "300x200+50+60")
        self.assertEqual(color, (246, 239, 222))

    def test_inset_shrinks_each_side(self):
        geometry, _ = sc.detect_panel(self.path, 4, 2)
        self.assertEqual(geometry, "296x196+52+62")

    def test_colour_override(self):
        geometry, _ = sc.detect_panel(self.path, 4, 0, "#f6efde")
        self.assertEqual(geometry, "300x200+50+60")

    def test_loose_tolerance_grows_to_whole_page(self):
        geometry, _ = sc.detect_panel(self.path, 30, 0)
        self.assertEqual(geometry, "380x250+10+40")


class Validate(unittest.TestCase):
    def test_defaults_are_valid(self):
        settings, err = sc.validate(defaults())
        self.assertIsNone(err)
        self.assertEqual(settings["count"], 5)
        self.assertTrue(settings["ocr"])

    def test_rejects_bad_numbers(self):
        _, err = sc.validate(defaults(count="five"))
        self.assertIsNotNone(err)
        _, err = sc.validate(defaults(count="0"))
        self.assertIsNotNone(err)

    def test_manual_geometry_checked_only_in_manual_mode(self):
        _, err = sc.validate(defaults(mode="auto", geometry="nonsense"))
        self.assertIsNone(err)
        _, err = sc.validate(defaults(mode="manual", geometry="nonsense"))
        self.assertIsNotNone(err)

    def test_colour_and_language_formats(self):
        _, err = sc.validate(defaults(color="not-a-colour"))
        self.assertIsNotNone(err)
        _, err = sc.validate(defaults(ocr_lang="fas, eng"))
        self.assertIsNotNone(err)
        _, err = sc.validate(defaults(ocr_psm="99"))
        self.assertIsNotNone(err)


class OcrHelpers(unittest.TestCase):
    def test_persian_punctuation_fixed_only_in_persian_lines(self):
        self.assertEqual(sc._fix_persian_punct("سلام, دنیا"), "سلام\u060c دنیا")
        self.assertEqual(sc._fix_persian_punct("Hello, world"), "Hello, world")

    def test_suspicious_line_detection(self):
        garbled = [("سلام", 90.0), ("dou", 30.0), ("دنیا", 88.0)]
        self.assertTrue(sc._suspicious(garbled))
        confident_english = [("سلام", 90.0), ("Skype", 95.0), ("دنیا", 88.0)]
        self.assertFalse(sc._suspicious(confident_english))
        english_line = [("Principia", 60.0), ("Notes", 55.0)]
        self.assertFalse(sc._suspicious(english_line))

    def test_parse_tsv_lines(self):
        tsv = "\n".join([
            "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext",
            "4\t1\t1\t1\t1\t0\t10\t20\t300\t40\t-1\t",
            "5\t1\t1\t1\t1\t1\t10\t20\t50\t40\t95.5\tسلام",
            "5\t1\t1\t1\t1\t2\t70\t20\t50\t40\t90.0\tدنیا",
        ])
        lines = sc._parse_tsv_lines(tsv)
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0]["bbox"], (10, 20, 300, 40))
        self.assertEqual([w for w, _ in lines[0]["words"]], ["سلام", "دنیا"])


if __name__ == "__main__":
    unittest.main()
