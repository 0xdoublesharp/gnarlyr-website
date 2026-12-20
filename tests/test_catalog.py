"""Check the public feed without needing a firmware checkout."""
import json
from pathlib import Path
import unittest

SITE = Path(__file__).resolve().parents[1] / "site"


class CatalogTests(unittest.TestCase):
    def test_companion_can_resolve_each_preview_from_the_website_repository(self):
        catalog = json.loads((SITE / "themes-catalog.json").read_bytes())
        self.assertEqual(1, catalog["version"])
        self.assertTrue(catalog["themes"])
        for theme in catalog["themes"]:
            with self.subTest(theme=theme["id"]):
                preview = (SITE / theme["previewUrl"]).resolve()
                self.assertTrue(preview.is_relative_to(SITE / "assets"))
                self.assertTrue(preview.is_file(), preview)
