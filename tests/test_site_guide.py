import json
from pathlib import Path
import re
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from site_guide import (FIRMWARE, CONFIG, firmware_settings, guide_errors, inside, players_config,
                        track_settings, track_sources, visible)
from site_locales import Document


class GuideCoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.site = ROOT / "site"
        cls.source = (cls.site / "docs.html").read_text()
        cls.config = json.loads(CONFIG.read_text())
        cls.settings = track_settings(FIRMWARE)

    def issues(self, old, new):
        self.assertIn(old, self.source)
        return guide_errors(self.site, self.source.replace(old, new, 1), self.config, self.settings)

    def test_ape_limits_match_the_firmware_selected_for_the_site(self):
        logic = FIRMWARE / "firmware/platform/device/logic"
        header = (logic / "include/device/ape_track.h").read_text()
        probe = (logic / "ape_track.c").read_text()
        self.assertIn("candidate.version < 3970 || candidate.version > 3990", probe)
        self.assertIn("track->level >= 1000 && track->level <= 5000", header)
        self.assertIn("track->level % 1000 == 0", header)
        self.assertIn("track->bits == 16 || track->bits == 24", header)
        self.assertIn("APE_SAMPLES_PER_SECOND = 192000", header)
        self.assertIn("track->rate * track->channels <= APE_SAMPLES_PER_SECOND", probe)
        build = (self.site / "build.html").read_text()
        self.assertRegex(build, r"APE \(1\.0\).*Extra High and Insane are not supported")
        self.assertRegex(build, r"APE \(1\.1\).*Fast to Insane.*96 kHz stereo or 192 kHz mono")

    def test_quick_menu_and_plain_mix_instructions_follow_the_release_track(self):
        doc = Document(self.source)
        quick = next(node for node in doc.nodes if node["attrs"].get("id") == "quick-menu")
        mix = next(node for node in doc.nodes if node["attrs"].get("id") == "playlists")
        create = next(node for node in doc.nodes if node["tag"] == "span" and inside(node, mix)
                      and "New mix… → Plain mix" in self.source[node["inside"]:node["stop"]])
        direct_seek = next(node for node in doc.nodes if node["tag"] == "p" and inside(node, quick)
                           and "Wheel → Seek" in self.source[node["inside"]:node["stop"]])
        for node in (quick, create):
            self.assertFalse(visible(node, "echo", "echo", "1.0", previews=False))
            for model in self.config["players"]:
                self.assertTrue(visible(node, model, "echo", "1.1", previews=False))
        for model in self.config["players"]:
            self.assertEqual(visible(direct_seek, model, "echo", "1.1"), model == "fosi-neo")

    def test_export_instructions_match_the_players_log_filename(self):
        firmware = (FIRMWARE / "firmware/docs/user-guide.md").read_text()
        self.assertIn("/.scrobbler.log", firmware)
        self.assertIn("numbered file", firmware)
        self.assertIn(".scrobbler-3.log", self.source)
        self.assertIn(".scrobbler-1-2.log", self.source)
        self.assertIn("Copy numbered files manually over USB", self.source)
        self.assertIn("Scrobbles → Save a copy", self.source)

    def test_a_shared_topic_stays_linked_and_visible_in_each_guide(self):
        errors = self.issues('<section class="doc-section" id="sound"',
                             '<section class="doc-section" id="sound" data-guide-model="echo"')
        self.assertIn("echo-mini guide topics missing sound", errors)
        self.assertTrue(any(error.startswith("echo-mini links to hidden or missing guide content:") for error in errors))

    def test_a_new_firmware_setting_requires_a_reference_for_each_player(self):
        menu = FIRMWARE / "firmware/src/app/settings_screens.c"
        read_text = Path.read_text

        def read_with_new_setting(path, *args, **kwargs):
            text = read_text(path, *args, **kwargs)
            if path == menu:
                start = "CHOICES[SETTINGS_CHOICE_COUNT] = {"
                return text.replace(start, start + "\n    {STR_NEW_SETTING, OFF_ON_OPTIONS, 2},", 1)
            return text

        with mock.patch.object(Path, "read_text", read_with_new_setting):
            settings = track_settings(FIRMWARE)
        self.assertIn("STR_NEW_SETTING", settings["1.1"])
        self.assertNotIn("STR_NEW_SETTING", settings["1.0"])
        errors = guide_errors(self.site, self.source, self.config, settings)
        self.assertIn("echo 1.1 undocumented settings: STR_NEW_SETTING", errors)
        self.assertIn("echo-mini 1.1 undocumented settings: STR_NEW_SETTING", errors)
        self.assertIn("fosi-neo 1.1 undocumented settings: STR_NEW_SETTING", errors)
        self.assertFalse(any(error.startswith("echo 1.0 undocumented") for error in errors))

    def test_playback_rows_require_labels_from_both_layouts_without_the_action_values(self):
        current = self.settings["1.1"]
        self.assertTrue({"STR_BUTTON_VOL_UP_HOLD", "STR_BUTTON_PLAY_TAP", "STR_SIDE_CW",
                         "STR_CHIP_HOLD_CENTER"} <= current)
        self.assertNotIn("STR_BUTTON_KEEP_RAISING", current)
        self.assertNotIn("STR_BUTTON_TRACK_ACTIONS", current)
        errors = self.issues('data-guide-model="fosi-neo" hidden data-guide-setting="STR_WHEEL_ACCELERATION"',
                             'data-guide-setting="STR_WHEEL_ACCELERATION"')
        self.assertIn("echo documents a setting for another player: STR_WHEEL_ACCELERATION", errors)
        self.assertIn("echo-mini documents a setting for another player: STR_WHEEL_ACCELERATION", errors)

    def test_usb_charging_covers_both_mini_variants_only_on_the_new_track(self):
        errors = self.issues('data-guide-setting="STR_CHARGING"',
                             'data-guide-model="echo fosi-neo" data-guide-setting="STR_CHARGING"')
        self.assertIn("echo-mini 1.1 undocumented settings: STR_CHARGING", errors)
        doc = Document(self.source)
        row = next(node for node in doc.nodes if node["attrs"].get("data-guide-setting") == "STR_CHARGING")
        self.assertFalse(visible(row, "echo", "echo", "1.0", previews=False))
        for model in self.config["players"]:
            with self.subTest(model=model):
                choices = " ".join(self.source[node["inside"]:node["stop"]] for node in doc.nodes
                                   if inside(node, row) and "data-guide-model" in node["attrs"]
                                   and visible(node, model, "echo", "1.1", previews=False))
                self.assertIn("Charge fully", choices)
                self.assertIn("Don’t charge", choices)
                self.assertEqual("Stop at 80%" in choices, model != "echo-mini")
                self.assertEqual("512 MB" in choices, model == "echo-mini")
                self.assertEqual("8 GB" in choices, model == "echo-mini")

    def test_hardware_specific_controls_cannot_leak_into_another_guide(self):
        errors = self.issues('data-guide-model="echo fosi-neo" data-guide-setting="STR_PLUG_RUN_USB"',
                             'data-guide-setting="STR_PLUG_RUN_USB"')
        self.assertIn("echo-mini documents a setting for another player: STR_PLUG_RUN_USB", errors)

    def test_each_illustrated_topic_needs_a_native_capture(self):
        errors = self.issues('<figure data-guide-model="echo-mini" hidden>\n  <a class="screen-image" '
                             'href="assets/screens/echo-mini/date-time.png"',
                             '<figure>\n  <a class="screen-image" href="assets/screens/echo-mini/date-time.png"')
        self.assertIn("echo-mini guide topic date-time needs a screenshot for this player", errors)
        self.assertIn("echo screenshot needs a capture recipe for this player: assets/screens/echo-mini/date-time.png",
                      errors)

    STEREO_WIDTH = '<div data-guide-setting="STR_STEREO_WIDTH" data-guide-since="1.1" data-guide-preview>'

    def test_each_track_reads_its_own_release(self):
        config, identity = players_config(FIRMWARE)
        stable = config["targets"]["echo"]["releases"]["1.0"]["tag"]
        self.assertEqual(track_sources(config, identity["version"]), {"1.0": stable, "1.1": None})
        released = firmware_settings(FIRMWARE, stable)
        # 1.0 names its button rows LABELS; they must still count.
        self.assertTrue({"STR_BUTTON_VOL_UP_TAP", "STR_BUTTON_PLAY_TAP", "STR_BUTTON_MENU_HOLD"} <= released)
        new = {"STR_STEREO_WIDTH", "STR_REVERSE_STEREO", "STR_VOLUME_STEPS", "STR_SCREEN_TRANSITION", "STR_EVERSCROLL",
               "STR_PREFERRED_OUTPUT", "STR_AUTO_SCAN", "STR_GENRE_VIEW", "STR_CHIP_HOLD_BACK", "STR_MUSIC_MENU",
               "STR_FOLDER_VIEW", "STR_SONG_LIST_VIEW", "STR_CLOCK"}
        self.assertEqual(released & new, set())
        self.assertTrue(new <= self.settings["1.1"])
        config["targets"]["echo-mini-512"]["releases"]["1.0"] = {"tag": "v1.0.0"}
        with self.assertRaisesRegex(ValueError, "Track 1.0 needs one pinned release"):
            track_sources(config, identity["version"])

    def test_a_newer_track_setting_must_be_scoped_to_its_track(self):
        errors = self.issues(self.STEREO_WIDTH, '<div data-guide-setting="STR_STEREO_WIDTH">')
        self.assertIn("echo 1.0 documents settings its firmware lacks: STR_STEREO_WIDTH", errors)
        self.assertFalse(any(error.startswith(("echo 1.1", "echo-mini", "fosi-neo")) for error in errors))

    def test_a_setting_scoped_to_the_wrong_track_goes_undocumented_there(self):
        errors = self.issues(self.STEREO_WIDTH, '<div data-guide-setting="STR_STEREO_WIDTH" data-guide-track="1.0">')
        self.assertIn("echo 1.1 undocumented settings: STR_STEREO_WIDTH", errors)
        self.assertIn("echo-mini 1.1 undocumented settings: STR_STEREO_WIDTH", errors)
        self.assertIn("echo 1.0 documents settings its firmware lacks: STR_STEREO_WIDTH", errors)

    def test_newer_track_items_start_collapsed_with_their_badge(self):
        errors = self.issues(self.STEREO_WIDTH, '<div data-guide-setting="STR_STEREO_WIDTH" data-guide-since="1.1">')
        self.assertTrue(any(error.startswith("Initial visibility differs") for error in errors), errors)
        self.assertNotIn("echo 1.0 documents settings its firmware lacks: STR_STEREO_WIDTH", errors)
        errors = self.issues('<dt>Stereo width <span class="release-badge release-badge--upcoming track-badge" '
                             'data-track-badge="1.1">New in 1.1</span></dt>', '<dt>Stereo width</dt>')
        self.assertTrue(any(error.startswith("An item since 1.1 needs one badge") for error in errors), errors)
