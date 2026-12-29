import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import threading
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import player_tour
import publish_site as site
import site_guide
import site_media as media
import site_screenshots as shots


class CaptureTests(unittest.TestCase):
    players = [{"id": "echo", "name": "ECHO"}, {"id": "echo-mini", "name": "MINI"}, {"id": "fosi-neo", "name": "Neo"}]

    @mock.patch.dict(os.environ, COMPUTE_JOBS="6")
    def test_players_render_at_the_same_time_into_their_own_folders(self):
        together = threading.Barrier(len(self.players), timeout=30)

        def render(command, **options):
            together.wait()
            self.assertEqual(options["env"]["COMPUTE_JOBS"], "2")
            output = Path(command[command.index("--output") + 1])
            output.mkdir(parents=True, exist_ok=True)
            (output / "home.png").write_text(command[command.index("--player") + 1])

        with mock.patch.object(media.subprocess, "run", side_effect=render), mock.patch("builtins.print"):
            files = media.capture(self.players)
        self.assertEqual(files, {"assets/screens/home.png": b"echo", "assets/screens/echo-mini/home.png": b"echo-mini",
                                 "assets/screens/fosi-neo/home.png": b"fosi-neo"})

    @mock.patch.dict(os.environ, COMPUTE_JOBS="1")
    def test_single_job_renders_players_sequentially(self):
        def render(command, **options):
            Path(command[command.index("--output") + 1]).mkdir(parents=True, exist_ok=True)
            self.assertEqual(options["env"]["COMPUTE_JOBS"], "1")

        with mock.patch.object(media, "ThreadPoolExecutor", wraps=media.ThreadPoolExecutor) as pool, \
                mock.patch.object(media.subprocess, "run", side_effect=render) as run, mock.patch("builtins.print"):
            media.capture(self.players)
        pool.assert_called_once_with(1)
        self.assertEqual(run.call_count, len(self.players))

    def test_a_player_that_cannot_render_stops_the_build(self):
        def render(command, **options):
            output = Path(command[command.index("--output") + 1])
            output.mkdir(parents=True, exist_ok=True)
            if "echo-mini" in command:
                raise subprocess.CalledProcessError(1, command)

        with mock.patch.object(media.subprocess, "run", side_effect=render), mock.patch("builtins.print"), \
                self.assertRaises(subprocess.CalledProcessError):
            media.capture(self.players)


class PublicationMediaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = site.public_files()
        site.add_player_paths(cls.files)
        cls.players = site.load_players_config(cls.files["players-config.js"])["players"]
        cls.frames = {}
        # Synthetic headers keep the unit suite independent of the three simulator builds.
        for player in cls.players:
            model = player["id"]
            folder = "assets/screens/" + ("" if model == "echo" else model + "/")
            for case in shots.load_config(shots.DEFAULT_CONFIG, model)["screens"]:
                size = case.get("size", (player["screen"]["width"], player["screen"]["height"]))
                cls.frames[folder + case["file"]] = b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + struct.pack(">II", *size)
                if "animation_interval_ms" in case:
                    cls.frames[folder + case["name"] + ".gif"] = b"GIF89a" + struct.pack("<HH", *size)

    def test_each_display_requires_its_own_complete_capture(self):
        media.validate_captures(self.players, self.frames)
        images = self.frames.copy()
        name = "assets/screens/fosi-neo/home.png"
        images[name] = images["assets/screens/echo-mini/home.png"]
        with self.assertRaisesRegex(ValueError, name):
            media.validate_captures(self.players, images)
        del images[name]
        with self.assertRaisesRegex(ValueError, name):
            media.validate_captures(self.players, images)

    def test_bundled_media_covers_every_current_player_recipe(self):
        bundled = {path.relative_to(site.SITE).as_posix(): path.read_bytes()
                   for path in (site.SITE / "assets/screens").rglob("*") if path.suffix in (".png", ".gif")}
        media.validate_captures(self.players, bundled)

    def test_feature_previews_use_each_players_animation_and_reduced_motion_still(self):
        config = site.load_players_config(self.files["players-config.js"])
        catalog = site.site_features.Catalog(config)
        for player in self.players:
            folder = Path(player["media"]["hero"]).parent
            tiles = site.player_adds(config, catalog, player, self.frames)
            for style in ("disc", "scope", "stereo-wave"):
                path = folder / ("now-playing-" + style)
                self.assertIn(f'<source media="(prefers-reduced-motion: reduce)" srcset="/{path}.png">', tiles)
                self.assertIn(f'src="{path}.gif"', tiles)

    def test_cover_full_is_specific_to_the_neo_hero(self):
        home = media.player_screens((site.SITE / "index.html").read_text(), self.players, self.frames)
        cover = home.split('data-deck-panel="cover"', 1)[1].split("</div>", 1)[0]
        self.assertIn('src="assets/screens/now-playing.png"', cover)
        self.assertIn('src="assets/screens/echo-mini/now-playing.png"', cover)
        self.assertIn('src="assets/screens/fosi-neo/now-playing-full.png" width="240" height="320"', cover)
        self.assertNotIn('src="assets/screens/fosi-neo/now-playing.png"', cover)
        self.assertIn('src="assets/screens/fosi-neo/now-playing.png"', home)

    def test_guides_and_gallery_use_native_screens(self):
        source = (site.SITE / "docs.html").read_text()
        guide = media.guide_figures(source, self.players, self.frames)
        site_guide.check_guide(files={**self.frames, "docs.html": guide.encode()})
        self.assertIn('src="assets/screens/fosi-neo/now-playing-cassette.gif" width="240" height="320"', guide)
        self.assertIn("Reel-to-reel on DAP Neo", guide)
        for page in ("index.html", "firmware.html"):
            gallery = media.player_screens((site.SITE / page).read_text(), self.players, self.frames)
            for model, path in [("echo", "cover-flow"), ("echo-mini", "echo-mini/cover-flow"),
                                ("fosi-neo", "fosi-neo/cover-flow")]:
                tag = re.search(rf'<img data-player-panel="{model}"[^>]*src="assets/screens/{path}.png"[^>]*>', gallery)
                self.assertIsNotNone(tag)
                width, height = struct.unpack(">II", self.frames[f"assets/screens/{path}.png"][16:24])
                self.assertIn(f'width="{width}" height="{height}"', tag[0])
        animated = media.player_screens('<img data-player-screen src="assets/screens/now-playing-vu.gif" width="1" height="1">',
                                        self.players, self.frames)
        self.assertIn('src="assets/screens/now-playing-vu.gif" width="480" height="222"', animated)
        self.assertIn('src="assets/screens/echo-mini/now-playing-vu.gif" width="320" height="170"', animated)
        self.assertIn('src="assets/screens/fosi-neo/now-playing-vu.gif" width="240" height="320"', animated)
        for prefix in ("", "echo-mini/", "fosi-neo/"):
            self.assertIn(f'src="assets/screens/{prefix}now-playing-full.png"', guide)
            for style in ("scope", "stereo-wave"):
                path = f'assets/screens/{prefix}now-playing-{style}'
                self.assertIn(f'href="{path}.gif"', guide)
                self.assertIn(f'srcset="/{path}.png"', guide)
            still = f'/assets/screens/{prefix}now-playing-vu.png'
            self.assertIn(f'<source media="(prefers-reduced-motion: reduce)" srcset="{still}">', animated)
            self.assertIn(f'href="{still[1:-4]}.gif"', guide)
        files = {**self.frames, "index.html": animated.encode()}
        site.version_links(files, ["index.html"])
        self.assertEqual(files["index.html"].count(b'.png?v='), 3)
        for name in re.findall(re.escape(site.SITE_ORIGIN) + r"/(assets/screens/[^)]+)", (site.FIRMWARE / "README.md").read_text()):
            self.assertIn(name, self.frames)

    def test_offline_tour_uses_every_player_and_no_remote_images(self):
        html = player_tour.standalone(self.players, self.frames, "v1.1.0-alpha", "abc").decode()
        self.assertIn('content="v1.1.0-alpha@abc"', html)
        self.assertNotIn('class="tour-setup', html)
        self.assertIn('class="tour-setup', player_tour.panel(self.players, self.frames, "v1.1.0-alpha"))
        self.assertNotIn("assets/screens/", html)
        for player in self.players:
            panel = html.split(f'<template data-model="{player["id"]}"')[1].split("</template>")[0]
            keys = [key for names in player_tour.SECTIONS.values() for key in names.split()]
            self.assertEqual(re.findall(r'data-scene="([^"]+)"', panel), keys)
            self.assertEqual(panel.count("data:image/png;base64,"), len(keys))
            stops = re.findall(r'data-scene="([^"]+)"[^>]+data-stop="(\d+)"', panel)
            expected = list(player_tour.SCENES)
            if player["id"] == "fosi-neo":
                expected[expected.index("now-playing")] = "now-playing-full"
            self.assertEqual({key: int(n) for key, n in stops},
                             {key: n for n, key in enumerate(expected)})

    def test_release_tour_identifies_the_firmware_checkout(self):
        commit = subprocess.check_output(["git", "-C", site.FIRMWARE, "rev-parse", "HEAD"], text=True).strip()
        output = mock.Mock()
        with (mock.patch.object(media, "capture", return_value=self.frames),
              mock.patch.object(site, "public_files", return_value=self.frames),
              mock.patch.object(site, "add_player_paths"),
              mock.patch.object(site, "add_previous_player_paths"),
              mock.patch.object(media, "check_previews")):
            site.build_site(tour_output=output)
        html = output.write_bytes.call_args.args[0]
        self.assertIn(f'content="{site.tour_version()}@{commit}"'.encode(), html)

    def test_comparison_preserves_each_native_capture_and_orientation(self):
        models = player_tour.tour_data(self.players, self.frames)
        for model in models:
            for frame in model["screens"]:
                size = struct.unpack(">II", self.frames[frame["src"]][16:24])
                self.assertEqual((frame["width"], frame["height"]), size)
                if frame["key"].endswith(("-portrait", "-landscape")):
                    self.assertEqual(frame["key"].endswith("-portrait"), size[0] < size[1])
                else:
                    # Each player's own default: the DAP Neo starts upright, the others on their side.
                    self.assertEqual(model["id"] == "fosi-neo", size[0] < size[1])
        self.assertEqual({frame["src"] for model in models for frame in model["screens"]},
                         {path for path in self.frames if path.endswith(".png")})

    def test_the_comparison_names_a_screen_that_no_row_or_no_player_has(self):
        for sections in ({"Home": "home"}, {**player_tour.SECTIONS, "Extra": "not-a-screen"}):
            with (self.subTest(sections=sections), mock.patch.object(player_tour, "SECTIONS", sections),
                  self.assertRaisesRegex(ValueError, "unmatched comparison screens")):
                player_tour.tour_data(self.players, self.frames)

    def test_shared_and_player_link_previews_fail_closed(self):
        media.check_previews(self.files, self.players)
        for page, before, after in [
            ("players.html", b'property="og:title" content="', b'property="og:title" content="ECHO '),
            ("es/index.html", b'name="twitter:description"', b'name="other"'),
            ("snowsky-echo/index.html", b"/player-echo-", b"/player-echo-mini-"),
            ("docs.html", b'property="og:image:width" content="1200"', b'property="og:image:width" content="800"'),
        ]:
            with self.subTest(page=page), self.assertRaisesRegex(ValueError, page):
                media.check_previews({**self.files, page: self.files[page].replace(before, after)}, self.players)
