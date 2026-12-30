import importlib.util
import json
from pathlib import Path
import re
import struct
import tempfile
import unittest
from unittest import mock
import zlib

SPEC = importlib.util.spec_from_file_location("site_screenshots", Path(__file__).parents[1] / "tools/site_screenshots.py")
shots = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(shots)
SCRATCH = Path("/Volumes/Scratch/SnowskyEcho/tmp")


def bitmap(height=2):
    pixels = b"\xff\x00\x00\x00\xff\x00\x00\x00" + b"\x00\x00\xff\xff\xff\xff\x00\x00"
    if height < 0:
        pixels = pixels[8:] + pixels[:8]
    header = struct.pack("<2sIHHI", b"BM", 54 + len(pixels), 0, 0, 54)
    header += struct.pack("<IiiHHIIiiII", 40, 2, height, 1, 24, 0, len(pixels), 0, 0, 0, 0)
    return header + pixels


def scanlines(png):
    position = 8
    data = b""
    while position < len(png):
        length, kind = struct.unpack_from(">I4s", png, position)
        if kind == b"IDAT":
            data += png[position + 8:position + 8 + length]
        position += length + 12
    return zlib.decompress(data)


class ScreenshotConfigTests(unittest.TestCase):
    def test_theme_scenes_use_the_pack_that_1_1_players_install(self):
        with tempfile.TemporaryDirectory() as directory:
            example = Path(directory) / "example"
            example.mkdir()
            (example / "theme.json").write_text(json.dumps({"version": "1.0.0", "assets": [
                {"slot": "home", "file": "home.png"}, {"slot": "cassette_label", "file": "label.png"}]}))
            self.assertEqual(shots.current_edition(example, Path(directory) / "unused"), example)
            (example / "motion.json").write_text(json.dumps({"version": "1.1.0", "assets": [
                {"slot": "home", "file": "home-320x170.png"}]}))
            folder = shots.current_edition(example, Path(directory) / "merged")
            manifest = json.loads((folder / "theme.json").read_text())
            self.assertEqual(manifest["version"], "1.1.0")
            self.assertEqual([asset["file"] for asset in manifest["assets"]], ["home.png", "home-320x170.png"])

    def test_captures_use_the_selected_checkouts_simulator(self):
        self.assertEqual(shots.simulator_target(shots.FIRMWARE), "player_sim")
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            cmake = source / "firmware/platform/sim/CMakeLists.txt"
            cmake.parent.mkdir(parents=True)
            cmake.write_text("add_executable(echo_sim main.c)")
            self.assertEqual(shots.simulator_target(source), "echo_sim")
            cmake.write_text("add_executable(player_sim main.c)\nadd_custom_target(echo_sim DEPENDS player_sim)")
            self.assertEqual(shots.simulator_target(source), "player_sim")

    def config(self, cases, *, players=None, player="echo", portrait_views=()):
        self.assertTrue(Path("/Volumes/Scratch").is_mount(), "Mount Scratch before these checks")
        SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="docs-screen-test-", dir=SCRATCH) as folder:
            path = Path(folder) / "config.json"
            path.write_text(json.dumps({"version": 1, "defaults": {"frames": 400}, "screens": cases,
                                       "players": players or {}, "portrait_views": portrait_views}))
            return shots.load_config(path, player)

    def test_music_routes_follow_the_firmware_menu_order(self):
        rows = shots.music_rows()
        self.assertEqual(shots.expand_keys(["play", "down@genres", "play"]),
                         ["play", *["down"] * rows["genres"], "play"])
        self.assertEqual(shots.expand_keys(["cw@albums>favorites"]), ["cw"] * (rows["favorites"] - rows["albums"]))
        for route in ("down@radio", "down@favorites>albums"):
            with self.subTest(route=route), self.assertRaisesRegex(ValueError, "Unknown Music route"):
                shots.expand_keys([route])

    def test_portrait_uses_the_landscape_route_with_reversed_rocker(self):
        case = {"name": "music", "file": "music.png", "expected_title": "Music",
                "keys": ["down", "play", "up"], "size": [320, 170]}
        original, portrait = self.config([case], portrait_views=["music"])["screens"]
        self.assertEqual(original, case)
        self.assertEqual(portrait["keys"][-3:], ["up", "play", "down"])
        self.assertEqual(portrait["size"], [170, 320])
        self.assertEqual(portrait["file"], "music-portrait.png")
        with self.assertRaisesRegex(ValueError, "Missing navigation"):
            self.config([case], portrait_views=["missing"])

    def test_native_scenes_match_across_players(self):
        # DAP Neo is upright, so its snapshots have their own numbers. The scene and test stay the same.
        def native_scenes(model):
            return {case["name"]: (re.sub(r"-[0-9]+\.ppm$", "", case["native_snapshot"]), case.get("native_test"))
                    for case in shots.load_config(shots.DEFAULT_CONFIG, model)["screens"]
                    if "native_snapshot" in case}

        source = native_scenes("echo")
        self.assertIn("usb-storage-overview", source)
        for model in ("echo-mini", "fosi-neo"):
            self.assertEqual(native_scenes(model), source)

    def test_every_player_has_the_same_documented_screens(self):
        def names(model):
            return {"themes" if case["name"] == "theme-picker" else case["name"]
                    for case in shots.load_config(shots.DEFAULT_CONFIG, model)["screens"]}

        echo = names("echo")
        self.assertEqual(names("echo-mini"), echo)
        plain = {name for name in echo if not name.endswith("-portrait")}
        self.assertEqual({name for name in names("fosi-neo") if not name.endswith("-landscape")}, plain)
        sizes = {tuple(case["size"]) for case in shots.load_config(shots.DEFAULT_CONFIG, "fosi-neo")["screens"]
                 if not case["name"].endswith("-landscape")}
        self.assertEqual(sizes, {(240, 320)})

    def test_player_screens_inherit_routes_and_use_native_dimensions(self):
        home = {"name": "home", "file": "home.png", "expected_title": "Home", "animation_interval_ms": 100}
        portrait = {"name": "home-portrait", "file": "home-portrait.png", "expected_title": "Home",
                    "size": [222, 480], "keys": ["up", "play"]}
        players = {"echo-mini": {"preset": "mini-512-dev", "size": [320, 170],
                                 "screens": {"home": {"keys": ["down"]}, "home-portrait": {}}}}
        config = self.config([home, portrait], players=players, player="echo-mini")
        self.assertEqual(config["preset"], "mini-512-dev")
        self.assertEqual(config["screens"], [
            {**home, "keys": ["down"], "size": [320, 170]},
            {**portrait, "size": [170, 320]},
        ])
        self.assertEqual(self.config([home, portrait], players=players)["screens"], [home, portrait])

    def test_player_routes_receive_the_same_validation_as_shared_routes(self):
        home = {"name": "home", "file": "home.png", "expected_title": "Home"}
        players = {"echo-mini": {"preset": "mini-512-dev", "size": [320, 170],
                                 "screens": {"home": {"keys": ["bad key"]}}}}
        with self.assertRaisesRegex(ValueError, "Invalid key sequence for home"):
            self.config([home], players=players, player="echo-mini")
        with self.assertRaisesRegex(ValueError, "Unknown screenshot player"):
            self.config([home], players=players, player="unrecognized")

    def test_output_paths_cannot_escape_the_asset_directory(self):
        for filename in ("../outside.png", "/outside.png", "nested/view.png", "view.svg"):
            with self.subTest(filename=filename), self.assertRaises(ValueError):
                self.config([{"name": "home", "file": filename, "expected_title": "Home", "keys": []}])

    def test_duplicate_outputs_are_rejected_before_rendering(self):
        with self.assertRaises(ValueError):
            self.config([{"name": "home", "file": "home.png", "expected_title": "Home", "keys": []}] * 2)

    def test_capture_timing_and_buttons_are_bounded(self):
        for keys, frames in ((["shell"], 400), (["play;whoami"], 400), (["up"] * 65, 400), ([], 0), ([], 20001)):
            with self.subTest(keys=keys, frames=frames), self.assertRaises(ValueError):
                self.config([{"name": "home", "file": "home.png", "expected_title": "Home", "keys": keys, "frames": frames}])

    def test_repeated_keys_and_wheel_clicks_expand_before_validation(self):
        scene = {"name": "home", "file": "home.png", "expected_title": "Home"}
        loaded = self.config([{**scene, "keys": ["down*3", "play", "cw*2", "up+ccw", "down:held*2"]}])["screens"][0]
        self.assertEqual(loaded["keys"], ["down"] * 3 + ["play", "cw", "cw", "up+ccw"] + ["down:held"] * 2)
        for keys in (["down*65"], ["down*100"], ["down*x"], ["cw:long"], ["down+cw"]):
            with self.subTest(keys=keys), self.assertRaises(ValueError):
                self.config([{**scene, "keys": keys}])

    def test_portrait_capture_time_is_bounded_and_replaces_the_default(self):
        scene = {"name": "home", "file": "home.png", "expected_title": "Home", "keys": []}
        self.assertEqual(self.config([scene], portrait_views=["home"])["screens"][1]["frames"], 800)
        timed = self.config([{**scene, "portrait_frames": 650}], portrait_views=["home"])["screens"]
        self.assertEqual(timed[1]["frames"], 650)
        with self.assertRaises(ValueError):
            self.config([{**scene, "portrait_frames": 20001}])

    def test_the_demo_clock_is_optional_and_bounded(self):
        self.assertEqual(shots.clock_options({}), [])
        self.assertEqual(shots.clock_options({"clock": 10, "utc_offset": -480}), ["--clock", "10", "--utc-offset", "-480"])

    def test_animation_frames_must_fit_the_simulator_capture(self):
        scene = {"name": "home", "file": "home.png", "expected_title": "Home", "animation_interval_ms": 60}
        self.assertEqual(self.config([scene])["screens"], [scene])
        for invalid in ({"animation_interval_ms": 0}, {"animation_interval_ms": 55},
                        {"animation_interval_ms": 70}, {"animation_interval_ms": 120},
                        {"frames": 19999}, {"native_snapshot": "home-0.ppm"}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.config([{**scene, **invalid}])

    def test_motion_timing_matches_each_screen_and_preserves_volume_gestures(self):
        for model in ("echo", "echo-mini", "fosi-neo"):
            cases = {scene["name"]: scene for scene in shots.load_config(shots.DEFAULT_CONFIG, model)["screens"]}
            for style, interval in (("cassette", 80 if model == "fosi-neo" else 60),
                                    ("spectrum", 100), ("vu", 100), ("scope", 50), ("stereo-wave", 50), ("disc", 80)):
                name = f"now-playing-{style}"
                with self.subTest(model=model, style=style):
                    self.assertEqual(cases[name]["animation_interval_ms"], interval)
                    self.assertEqual(shots.animation_end(341, interval),
                                     341 + (12000 - interval) // 16)
                    if model != "fosi-neo" and style in ("vu", "spectrum", "scope", "stereo-wave"):
                        for suffix in ("", "-portrait"):
                            # A tap before a hold skips or seeks on 1.1, changing the demo track.
                            self.assertEqual(cases[name + suffix]["keys"][-3:], ["back", "down:held", "down:held"])

    def test_native_and_theme_sources_cannot_escape_the_capture_inputs(self):
        for field, value in (("native_snapshot", "../outside.ppm"),
                             ("native_snapshot", "/outside.ppm"),
                             ("native_test", "../test_usb_screen"),
                             ("theme_example", "../outside")):
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                self.config([{"name": "home", "file": "home.png", "expected_title": "Home",
                              field: value}])

    def test_language_scenes_reject_unsafe_codes(self):
        for language in ({"code": "../es"}, {"code": ""}, {}, "es"):
            with self.subTest(language=language), self.assertRaises(ValueError):
                self.config([{"name": "home-es", "file": "home-es.png", "expected_title": "Home",
                              "language": language}])


class ScreenshotRenderTests(unittest.TestCase):
    def test_builds_stay_out_of_the_firmware_checkout(self):
        first, second = (shots.build_directory(shots.BUILDS, Path(root), "dev") for root in ("/a/gnarlyr", "/b/gnarlyr"))
        self.assertNotEqual(first, second)
        self.assertTrue(first.is_relative_to("/Volumes/Scratch"))

    def test_all_failed_scenes_are_reported_together(self):
        def render(case, context):
            if case["name"] != "good":
                raise ValueError("wrong screen")
            return {"good.png": b"image"}

        with mock.patch.object(shots, "render_scene", render):
            rendered, failures = shots.render_all([{"name": n} for n in ("late", "good", "early")], {}, 2)
        self.assertEqual(rendered, {"good.png": b"image"})
        self.assertEqual(failures, ["early: wrong screen", "late: wrong screen"])


class ScreenshotBuildTests(unittest.TestCase):
    def test_idle_home_uses_the_boards_saved_guide_settings(self):
        for model in ("echo", "echo-mini", "fosi-neo"):
            scenes = shots.load_config(shots.DEFAULT_CONFIG, model)["screens"]
            names = {case["name"] for case in scenes if shots.idle_home(case)}
            orientation = "landscape" if model == "fosi-neo" else "portrait"
            self.assertTrue({"home", "home-de", "home-es", "home-fr", "home-ru", "theme-pocket-scope",
                             "home-" + orientation, "theme-pocket-scope-" + orientation} <= names)
            self.assertFalse({"home-playing", "music", "theme-pocket-scope-list"} & names)

        with tempfile.TemporaryDirectory(dir=SCRATCH) as folder:
            work = Path(folder)
            library = work / "library.db"
            library.touch()
            context = dict(work=work, source_root=work, library=library, card=work, defaults={}, env={}, simulator="sim")
            home = {"name": "home", "expected_title": "Home", "size": [2, 2]}
            self.assertIsNone(shots.home_settings([home], context))  # Older firmware has no guide.
            guide = work / "firmware/src/app/welcome_guide.c"
            guide.parent.mkdir(parents=True)
            guide.touch()

            def simulate(command, log, env):
                system = command[command.index("--system-dir") + 1]
                if "--screenshot" not in command:
                    (system / "settings.bin").write_bytes(b"saved by this board")
                    return "Welcome: frame stats"
                self.assertEqual((system / "settings.bin").read_bytes(), b"saved by this board")
                command[command.index("--screenshot") + 1].write_bytes(bitmap())
                return "Home: frame stats"

            with mock.patch.object(shots, "run", simulate):
                context["home_settings"] = shots.home_settings([home], context)
                self.assertTrue(shots.render_case(home, context).startswith(b"\x89PNG"))

    def test_builds_never_use_the_work_folder_that_the_run_deletes(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(shots, "run") as run:
            build, work = Path(folder, "build"), Path(folder, "work")
            shots.build_simulator(Path(folder, "source"), build, "dev", ["player_sim"], 2, work,
                                  {"PATH": "", "TMPDIR": str(work)})
        self.assertEqual([call.args[2]["TMPDIR"] for call in run.call_args_list], [str(build)] * 2)

    def test_a_fresh_checkout_uses_the_shared_python_tools(self):
        with tempfile.TemporaryDirectory() as folder:
            linked, shared = Path(folder, "firmware/.venv/bin/python"), Path(folder, "tools/bin/python")
            shared.parent.mkdir(parents=True)
            shared.touch()
            with mock.patch.dict(shots.os.environ, {"ECHO_VENV": str(Path(folder, "tools"))}):
                self.assertEqual(shots.build_python(Path(folder, "firmware")), shared)
                linked.parent.mkdir(parents=True)
                linked.touch()
                self.assertEqual(shots.build_python(Path(folder, "firmware")), linked)


class ScreenshotStateTests(unittest.TestCase):
    def test_the_theme_check_reads_the_most_recent_saved_selection(self):
        first = bytes.fromhex("c579606ce2cc45f687a83551008c47e2")
        second = bytes.fromhex("da4a2305c94c4e3ea670c54c82c06392")
        data = bytearray(1024)
        for offset, generation, value in ((0, 3, first), (512, 2, second)):
            struct.pack_into("<4sHHII", data, offset, b"DSTS", 1, 0, generation, 17)
            data[offset + 28:offset + 44] = value
        with tempfile.TemporaryDirectory(prefix="docs-theme-test-", dir=SCRATCH) as folder:
            state = Path(folder) / "theme.bin"
            self.assertIsNone(shots.saved_theme_id(state))
            state.write_bytes(data)
            self.assertEqual(shots.saved_theme_id(state), first)
            state.write_bytes(data[:28])
            self.assertIsNone(shots.saved_theme_id(state))


class ScreenshotPixelTests(unittest.TestCase):
    def test_bottom_up_and_top_down_bmp_preserve_exact_rgb_pixels(self):
        expected = b"\x00\xff\x00\x00\xff\xff\xff\x00\x00\x00\xff\x00\xff\x00"
        for height in (2, -2):
            with self.subTest(height=height):
                png = shots.bmp_to_png(bitmap(height))
                self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))
                self.assertEqual(scanlines(png), expected)

    def test_native_ppm_captures_preserve_pixels_and_reject_truncation(self):
        ppm = b"P6\n2 1\n255\n" + b"\xff\x00\x00\x00\xff\x00"
        self.assertEqual(scanlines(shots.ppm_to_png(ppm)), b"\0\xff\0\0\0\xff\0")
        for data in (ppm[:-1], b"P6\n99999 1\n255\n", b"P3\n2 1\n255\n"):
            with self.subTest(data=data), self.assertRaises(ValueError):
                shots.ppm_to_png(data)

    def test_bad_or_truncated_screenshots_are_rejected(self):
        for data in (b"", bitmap()[:-1], bitmap().replace(b"BM", b"ZZ", 1)):
            with self.subTest(length=len(data)), self.assertRaises(ValueError):
                shots.bmp_to_png(data)


if __name__ == "__main__":
    unittest.main()
