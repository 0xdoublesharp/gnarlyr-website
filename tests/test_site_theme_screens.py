from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import publish_site
import site_screenshots
import site_theme_screens
from site_locales import Document


class ThemeScreenTests(unittest.TestCase):
    def test_each_player_has_native_examples_and_full_size_links_in_both_orientations(self):
        config = publish_site.load_players_config((ROOT / "site/players-config.js").read_bytes())
        images = {}
        for player in config["players"]:
            model = player["id"]
            prefix = "assets/screens/" + ("" if model == "echo" else model + "/")
            recipes = site_screenshots.load_config(site_screenshots.DEFAULT_CONFIG, model)
            for case in recipes["screens"]:
                if case["name"].startswith("theme-"):
                    size = case.get("size", (player["screen"]["width"], player["screen"]["height"]))
                    images[prefix + case["file"]] = bytes(16) + struct.pack(">II", *size)

        source = (ROOT / "site/themes.html").read_text()
        gallery = site_theme_screens.render(source, config["players"], images)
        for player in config["players"]:
            with self.subTest(model=player["id"]):
                page = publish_site._show_player_static(gallery, "themes.html", player, config)
                frames = [node for node in Document(page).nodes if node["tag"] == "img"
                          and node["attrs"].get("src", "").startswith("assets/screens/")
                          and "hidden" not in node["parent"]["parent"]["attrs"]]
                self.assertEqual(len(frames), 13)
                self.assertEqual(len({frame["attrs"]["src"] for frame in frames}), 13)
                for frame in frames:
                    link = frame["parent"]
                    attrs = frame["attrs"]
                    path = attrs["src"]
                    self.assertEqual(Path(path).parent, Path(player["media"]["hero"]).parent)
                    self.assertEqual(link["attrs"]["href"], path)
                    self.assertIn(player["shortName"], attrs["alt"])
                    width, height = struct.unpack_from(">II", images[path], 16)
                    self.assertEqual((attrs["width"], attrs["height"]), (str(width), str(height)))
                    self.assertEqual("screen-image--portrait" in link["attrs"]["class"], width < height)
                    figure = link["parent"]
                    content = page[figure["inside"]:figure["stop"]]
                    if "<h4>Home" in content:
                        self.assertIn("Home (portrait)" if width < height else "Home (landscape)", content)
