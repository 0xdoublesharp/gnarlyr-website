from contextlib import redirect_stderr, redirect_stdout
import html
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest import mock
from urllib.parse import urlsplit
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import publish_site as publisher


class PublicationTargetTests(unittest.TestCase):
    def target(self, text):
        with mock.patch.object(Path, "read_text", return_value=text):
            return publisher.publication_root()

    def test_target_comes_from_the_existing_read_only_frontend_mount(self):
        self.assertEqual(self.target("  - /srv/hosted-data/example/frontend:/site:ro\n"),
                         "/srv/hosted-data/example/frontend")

    def test_ambiguous_or_writable_frontend_mounts_are_rejected(self):
        for text in ("", "- /srv/hosted-data/example/frontend:/site:rw\n",
                     "- /srv/hosted-data/example/frontend:/site:ro\n" * 2):
            with self.subTest(text=text), self.assertRaises(SystemExit):
                self.target(text)

    def test_targets_outside_one_site_frontend_are_rejected(self):
        for path in ("/srv/other/example/frontend", "/srv/hosted-data/frontend",
                     "/srv/hosted-data/example/../frontend", "/srv/hosted-data/example/runtime"):
            with self.subTest(path=path), self.assertRaises(SystemExit):
                self.target(f"- {path}:/site:ro\n")


def pending_config():
    """Exercise first publication independently of the currently pinned 1.1 downloads."""
    source = (publisher.SITE / "players-config.js").read_text()
    config = json.loads(source[source.index("= {") + 2:].strip().removesuffix(";"))
    for target in config["targets"].values():
        target["releases"]["1.1"] = None
    return config


def pending_manifest():
    return f"globalThis.{publisher.PLAYERS_CONFIG_GLOBAL} = {json.dumps(pending_config())};\n".encode()


class PlayerRoutePublicationTests(unittest.TestCase):
    def test_alpha_preview_keeps_published_stable_and_only_simulates_verified_install_routes(self):
        config = pending_manifest()
        original = publisher.load_players_config(config)
        files = {"players-config.js": config, "site.js": b""}
        publisher.preview_alpha(files)
        preview = publisher.load_players_config(files["players-config.js"])
        self.assertFalse(preview["githubApiReleasesUrl"])
        self.assertTrue(original["githubApiReleasesUrl"])
        self.assertEqual(files["site.js"].strip(), (publisher.ROOT / "tools/site_alpha_preview.js").read_bytes().strip())
        for key, target in preview["targets"].items():
            with self.subTest(target=key):
                self.assertEqual(target["releases"]["stable"], original["targets"][key]["releases"]["stable"])
                alpha = target["releases"]["prerelease"]
                self.assertTrue(alpha["previewOnly"])
                self.assertEqual(alpha["tag"], "v" + target["upcoming"]["targetVersion"])
                self.assertEqual(alpha["assetName"], target["primaryAsset"])
                expected = target["stockInstallFile"]
                self.assertEqual(alpha["stockInstallAssetName"], expected)
                self.assertIsNone(alpha["checksumName"])

    def test_alpha_preview_leaves_published_stable_downloads_alone(self):
        public = {name: (publisher.SITE / name).read_bytes() for name in (
            "players-config.js", "site.js", "players.html", "hardware.html", "install.html",
            "comparison.html", "themes.html", "themes-catalog.json", "changelog.html",
        )}
        tag = publisher.load_players_config(public["players-config.js"])["targets"]["echo"]["releases"]["1.0"]["tag"]
        files = public.copy()
        publisher.preview_alpha(files)
        publisher.bind_release_labels(files)
        for name in ("install.html", "players.html", "hardware.html"):
            self.assertIn(f"{tag} Stable".encode(), files[name])
        self.assertIn(f"/download/{tag}/".encode(), files["install.html"])
        for name in ("install.html", "themes.html"):
            self.assertNotIn(f'data-preview-tag="{tag}"'.encode(), files[name])
        for name in ("changelog.html", "themes-catalog.json"):
            self.assertEqual(public[name], files[name], name)

    def test_nightly_notes_keep_published_history_and_stable_defaults(self):
        page = (publisher.SITE / "changelog.html").read_text()
        for entry in ("firmware-1-1-0-alpha", "companion-1-1-0-alpha",
                      "firmware-1-1-0-alpha-2", "companion-1-1-0-alpha-2"):
            self.assertIn(f'href="#{entry}"', page)
            section = page.split(f'id="{entry}"', 1)[1].split("</section>", 1)[0]
            tag = "v1.1.0-alpha" if entry.startswith("firmware") else "desktop-v1.1.0-alpha"
            if entry.endswith("-alpha-2"):
                tag += ".2"
            self.assertIn(">Nightly alpha · Preview</span>", section)
            self.assertIn(f"releases/tag/{tag}", section)
            self.assertIn(f"releases/download/{tag}/SHA256SUMS", section)
        published = page.split('id="firmware-1-0-2"', 1)[1].split("</section>", 1)[0]
        self.assertIn(">Latest</span>", published)
        self.assertIn("releases/tag/v1.0.2", published)
        self.assertIn('id="firmware-1-0-1"', page)
        self.assertIn("MBR", page)
        self.assertIn("GPT", page)

    def test_desktop_install_and_upgrade_guides_match_the_two_app_generations(self):
        page = (publisher.SITE / "deck.html").read_text()
        setup = page.split('id="desktop-install"', 1)[1].split("</section>", 1)[0]
        for phrase in ('id="upgrade"', "Gnarlyr Deck", "Gnarlyr Companion</strong> data folder", "Nightly",
                       "Check for updates", "Settings → Updates → Check now", "Download update"):
            self.assertIn(phrase, setup)
        for system, labels in {
            "windows": ("gnarlyr-desktop-windows-x64.exe", "Start menu", "installation folder"),
            "mac": ("Apple Silicon", "Intel", "gnarlyr-desktop-macos-universal.dmg", "arm64", "Applications", "Move to Trash"),
            "linux": ("chmod +x", "./gnarlyr-desktop-linux-x86_64.AppImage",
                      "Choose Companion AppImage…", "Open backup folder", "launcher", "fusermount3"),
        }.items():
            with self.subTest(system=system):
                self.assertIn(f'href="#desktop-{system}"', setup)
                section = setup.split(f'id="desktop-{system}"', 1)[1].split("</details>", 1)[0]
                for label in (f'data-desktop-guide="{system}"', 'First install.', 'Upgrade.', *labels):
                    self.assertIn(label, section)
        checks = setup.split('id="desktop-checksums"', 1)[1].split("</details>", 1)[0]
        for command in ("Get-FileHash", "shasum -a 256", "sha256sum"):
            self.assertIn(command, checks)
        self.assertNotIn("desktop-v1.1.0-alpha/", page)
        self.assertIn('href="changelog.html#companion-1-1-0-alpha-2"', page)
        for tag in ("desktop-v1.0.2", "desktop-v1.1.0-alpha.2"):
            for asset in ("SHA256SUMS", "gnarlyr-desktop-windows-x64.exe",
                          "gnarlyr-desktop-macos-arm64.dmg", "gnarlyr-desktop-linux-x86_64.AppImage"):
                self.assertIn(f"/download/{tag}/{asset}", page)
        self.assertIn("/download/desktop-v1.1.0-alpha.2/gnarlyr-desktop-macos-universal.dmg", page)
        self.assertIn('href="deck.html#upgrade"', (publisher.SITE / "changelog.html").read_text())

    def test_companion_preview_and_release_notes_describe_the_same_workflows(self):
        def items(page, section):
            text = (publisher.SITE / page).read_text().split(f'id="{section}"', 1)[1].split("</section>", 1)[0]
            return re.findall(r"<li>(.*?)</li>", text, re.S)

        guide = items("deck.html", "companion-1-1-alpha")
        self.assertEqual(guide, items("changelog.html", "companion-1-1-0-alpha"))
        workflows = " ".join(guide)
        for phrase in ("Player health", "Confirm this version", "Remove the microSD card", "My Themes",
                       "Search MusicBrainz", "Create smart playlist", "QOA", "HE-AAC v1/v2", "Export plays", "4,096", "Nightly",
                       "New playlist", "Replace…", "Export M3U8", "Save rules", "Review remaining"):
            self.assertIn(phrase, workflows)

    def test_routes_follow_the_published_players_config(self):
        files = {
            "players-config.js": f'/* manifest */ globalThis.{publisher.PLAYERS_CONFIG_GLOBAL} = '.encode()
                                 + b'{"players":[{"id":"test","slug":"test-player","name":"Test Player"}],"targets":{}};',
            "index.html": b'<html><head></head><body><h1 id="hero-title">Base</h1></body></html>',
        }
        pages = publisher.generate_player_pages(files)
        self.assertEqual(set(pages), {"test-player/index.html"})
        self.assertIn(f"{publisher.IDENTITY['name']} for Test Player</h1>".encode(), pages["test-player/index.html"])


    def test_every_page_takes_the_one_shared_header_and_footer(self):
        chrome = publisher.site_chrome()
        page = publisher.apply_site_chrome("<!-- site-header --><main></main><!-- site-footer -->", "install.html", chrome)
        current = re.findall(r'<a\b[^>]*aria-current="page"[^>]*>', page)
        # The Guides entry and the Install button; the wordmark never takes the marker.
        self.assertEqual([re.search(r'href="([^"]+)"', tag)[1] for tag in current], ["install.html"] * 3)
        home = publisher.apply_site_chrome("<!-- site-header --><!-- site-footer -->", "index.html", chrome)
        self.assertNotIn("aria-current", re.search(r'<a class="brand"[^>]*>', home)[0])
        self.assertIn('href="index.html" data-i18n="home.m105" aria-current="page"', home)
        with self.assertRaisesRegex(ValueError, "docs.html needs one <!-- site-footer -->"):
            publisher.apply_site_chrome("<!-- site-header --><main></main>", "docs.html", chrome)
        with self.assertRaisesRegex(ValueError, "brand.html is missing the shared header or footer"):
            publisher.check_site_chrome({"brand.html": b'<header class="header wrap"></header><main></main>'})
        config = publisher.load_players_config((publisher.SITE / "players-config.js").read_bytes())
        for track, link in config["tracks"].items():
            self.assertIn(f'href="{link["knownIssues"]}"',
                          publisher.bind_track_links(chrome["header"], config, track))

    def test_route_links_respect_the_player_named_in_the_route(self):
        files = {
            "players-config.js": (publisher.SITE / "players-config.js").read_bytes(),
            "index.html": b"""<head></head><body>
                <a href='index.html' class='brand'>Wordmark</a>
                <a href="index.html">Player home</a><a href="/">Site root</a>
                <a href="./install.html#fosi-neo">Same player</a>
                <a href="install.html#echo">Cross-player install</a>
                <a href="install.html#return-to-stock">Generic stock return</a>
                <a href="docs.html?player=echo-mini&amp;x=1#power">Cross-player docs</a>
                <a href="hardware.html#specs">Same-player specs</a>
                <a href="/snowsky-echo-mini/recovery.html#echo-mini-8gb">Explicit route</a>
                <a href="themes.html?player=fosi-neo">Shared page</a>
            </body>""",
        }
        page = publisher.generate_player_pages(files)["fosi-dap-neo/index.html"]
        for expected in (
            b"href='/' class='brand'", b'href="/fosi-dap-neo/"', b'href="/"',
            b'href="/fosi-dap-neo/install.html#fosi-neo"', b'href="/snowsky-echo/install.html#echo"',
            b'href="/fosi-dap-neo/install.html#return-to-stock"', b'href="/snowsky-echo-mini/docs.html?x=1#power"',
            b'href="/fosi-dap-neo/hardware.html#specs"', b'href="/snowsky-echo-mini/recovery.html#echo-mini-8gb"',
            # Themes has player routes too; the named player wins.
            b'href="/fosi-dap-neo/themes.html"',
        ):
            self.assertIn(expected, page)

    def test_recovery_checksums_always_open_the_named_hardware(self):
        routes = {"echo-mini-512": "snowsky-echo-mini", "echo-mini-8gb": "snowsky-echo-mini", "fosi-neo": "fosi-dap-neo"}
        files = {
            "players-config.js": (publisher.SITE / "players-config.js").read_bytes(),
            "hardware.html": ("<head></head><body>" + "".join(
                f'<a href="recovery.html#{target}-verified-images">Checksums</a>' for target in routes
            ) + "</body>").encode(),
        }
        pages = publisher.generate_player_pages(files)
        for slug in ("snowsky-echo", "snowsky-echo-mini", "fosi-dap-neo"):
            for target, owner in routes.items():
                with self.subTest(slug=slug, target=target):
                    self.assertIn(f'href="/{owner}/recovery.html#{target}-verified-images"'.encode(),
                                  pages[f"{slug}/hardware.html"])

    def test_generic_step_links_open_each_players_own_steps(self):
        files = {name: (publisher.SITE / name).read_bytes()
                 for name in ("players-config.js", "install.html", "recovery.html", "deck.html")}
        files["players-config.js"] = pending_manifest()
        publisher.add_install_guides(files)
        files["docs.html"] = b"""<head></head><body>
            <a href="install.html#update">Update</a> <a href="install.html#usb">USB</a>
            <a href="install.html#return-to-stock">Stock</a> <a href="install.html#setup">Setup</a>
            <a href="recovery.html#stock">Recovery</a> <a href="install.html#fosi-neo-return-to-stock">Neo stock</a>
            <a href="install.html?player=echo#update">ECHO update</a>
        </body>"""
        released = {**files, "install.html": re.sub(rb'( data-release-when="available") hidden', rb"\1", files["install.html"])}
        coming, pages = publisher.generate_player_pages(files), publisher.generate_player_pages(released)
        expected = {
            # One target: its own step, the step around a nested one (#usb), or its section top.
            "fosi-dap-neo": ["/fosi-dap-neo/install.html#fosi-neo-update", "/fosi-dap-neo/install.html#fosi-neo-update",
                             "/fosi-dap-neo/install.html#fosi-neo-return-to-stock", "/fosi-dap-neo/install.html#fosi-neo-setup",
                             "/fosi-dap-neo/recovery.html#fosi-neo"],
            # Both MINI editions have every install step; site.js picks the visitor's. Recovery steps
            # they don't share go to the chooser.
            "snowsky-echo-mini": ["/snowsky-echo-mini/install.html#update", "/snowsky-echo-mini/install.html#usb",
                                  "/snowsky-echo-mini/install.html#return-to-stock", "/snowsky-echo-mini/install.html#setup",
                                  "/snowsky-echo-mini/recovery.html#choose-player"],
            "snowsky-echo": ["/snowsky-echo/install.html#update", "/snowsky-echo/install.html#usb",
                             "/snowsky-echo/install.html#return-to-stock", "/snowsky-echo/install.html#setup",
                             "/snowsky-echo/recovery.html#stock"],
        }
        for slug, links in expected.items():
            page = pages[f"{slug}/docs.html"].decode()
            hrefs = [href for href in re.findall(r'href="([^"]+)"', page) if "install.html" in href or "recovery.html" in href]
            self.assertEqual(hrefs, [*links, "/fosi-dap-neo/install.html#fosi-neo-return-to-stock",
                                     "/snowsky-echo/install.html#update"], slug)
        # Until DAP Neo has a release its steps are hidden, so those links open its "Coming soon".
        hrefs = re.findall(r'href="([^"]+)"', coming["fosi-dap-neo/docs.html"].decode())
        self.assertEqual([href for href in hrefs if "install.html" in href][:4], ["/fosi-dap-neo/install.html#fosi-neo"] * 4)

    def test_without_javascript_echo_steps_stay_hidden_on_other_player_routes(self):
        css = (publisher.SITE / "styles.css").read_text()
        rule = re.search(r"@supports selector\(:has\(\*\)\) \{(.*?)\n\}", css, re.S)[1]
        self.assertIn('body[data-default-player]:not([data-default-player="echo"]) '
                      '#echo.model-guide:not(:target):not(.is-active) { display: none; }', rule)
        self.assertIn('.model-guide:not(.is-active):not(#echo) :target', rule)
        self.assertIn('body:is(:not([data-default-player]), [data-default-player="echo"]) '
                      '#echo.model-guide:not(.is-active) :target', rule)
        # The selectors key on the route the build marks on <body> and the guide it activates.
        files = {name: (publisher.SITE / name).read_bytes() for name in ("players-config.js", "install.html", "deck.html")}
        publisher.add_install_guides(files)
        pages = {"install.html": files["install.html"], **publisher.generate_player_pages(files)}
        for path, route, echo_active in (("install.html", None, True), ("snowsky-echo/install.html", "echo", True),
                                         ("snowsky-echo-mini/install.html", "echo-mini", False),
                                         ("fosi-dap-neo/install.html", "fosi-neo", False)):
            page = pages[path].decode()
            body = re.search(r"<body\b[^>]*>", page)[0]
            found = re.search(r'data-default-player="([^"]*)"', body)
            self.assertEqual(found and found[1], route, path)
            echo = re.search(r'<section\b[^>]*\bid="echo"[^>]*>', page)[0]
            self.assertEqual("is-active" in echo, echo_active, path)

    def test_without_javascript_each_player_route_shows_its_default_track_in_the_guide(self):
        css = (publisher.SITE / "styles.css").read_text()
        # .release-badge sets its own display later, so the hidden badge needs both classes.
        hide, show = css.index(".release-badge.track-badge { display: none; }"), css.index("[data-guide-preview] .track-badge {")
        self.assertLess(hide, show)
        self.assertIn("[data-guide-preview][data-guide-collapsible]:not([data-guide-expanded]) > :not(:first-child):not(.track-badge)"
                      ":not(.guide-preview-toggle) { display: none; }", css)
        files = {name: (publisher.SITE / name).read_bytes() for name in ("players-config.js", "docs.html")}
        pages = {"docs.html": files["docs.html"], **publisher.generate_player_pages(files)}
        for path, track in (("docs.html", "1.0"), ("snowsky-echo/docs.html", "1.0"), ("snowsky-echo-mini/docs.html", "1.1"),
                            ("fosi-dap-neo/docs.html", "1.1")):
            page = pages[path].decode()
            row = re.search(r'<div[^>]* data-guide-setting="STR_STEREO_WIDTH"[^>]*>', page)[0]
            self.assertEqual("data-guide-preview" in row, track == "1.0", path)
            self.assertNotIn("hidden", row, path)
            preview = re.search(r'<span[^>]* data-guide-track="1.1"[^>]*>New mix…', page)[0]
            self.assertEqual("hidden" in preview, track == "1.0", path)
            alternate = re.search(r'<span[^>]* data-guide-track="1.0"[^>]*>New mixtape', page)[0]
            self.assertEqual("hidden" in alternate, track == "1.1", path)

    def test_social_image_returns_the_single_render_or_nothing(self):
        name = "assets/social/player-echo-000000000000.png"
        self.assertEqual(name, publisher._find_social_image({name: b"", "assets/social/home-111111111111.png": b""},
                                                           "player-echo"))
        self.assertIsNone(publisher._find_social_image({name: b""}, "player-echo-mini"))
        self.assertIsNone(publisher._find_social_image({}, "home"))

    def test_social_image_with_several_renders_fails_whatever_their_age(self):
        scratch = Path("/Volumes/Scratch/SnowskyEcho/tmp")
        scratch.mkdir(parents=True, exist_ok=True)
        names = ["assets/social/player-echo-000000000000.png", "assets/social/player-echo-ffffffffffff.png"]
        other = "assets/social/other-aaaaaaaaaaaa.png"
        with tempfile.TemporaryDirectory(prefix="site-card-test-", dir=scratch) as folder:
            site = Path(folder)
            (site / names[0]).parent.mkdir(parents=True)
            with mock.patch.object(publisher, "SITE", site):
                for stamps in ((5, 5), (1, 2), None):
                    for index, name in enumerate(names):
                        (site / name).unlink(missing_ok=True)
                        if stamps:
                            (site / name).write_bytes(b"card")
                            os.utime(site / name, (stamps[index], stamps[index]))
                    with self.subTest(stamps=stamps):
                        with self.assertRaisesRegex(SystemExit, "player-echo.*keep only the current"):
                            publisher._find_social_image(dict.fromkeys([*names, other], b""), "player-echo")
                self.assertEqual(other, publisher._find_social_image(dict.fromkeys([*names, other], b""), "other"))


class ReviewedPreviewTests(unittest.TestCase):
    """--publish-preview sends the files someone looked at, or nothing."""

    def setUp(self):
        scratch = Path("/Volumes/Scratch/SnowskyEcho/tmp")
        scratch.mkdir(parents=True, exist_ok=True)
        folder = tempfile.TemporaryDirectory(prefix="site-reviewed-", dir=scratch)
        self.addCleanup(folder.cleanup)
        self.preview = Path(folder.name) / "site"
        self.files = {"index.html": b"<h1>Home</h1>", "assets/logo.png": b"logo"}
        for name, data in self.files.items():
            (self.preview / name).parent.mkdir(parents=True, exist_ok=True)
            (self.preview / name).write_bytes(data)

    def main(self, *arguments):
        with (mock.patch.object(sys, "argv", ["publish_site.py", *arguments]), mock.patch.object(publisher, "publish") as send,
              mock.patch.object(publisher, "build_site") as build, redirect_stderr(io.StringIO()) as errors):
            try:
                publisher.main()
            except SystemExit as stopped:
                self.assertNotEqual(stopped.code, 0)
        build.assert_not_called()
        return send, errors.getvalue()

    def test_the_reviewed_files_are_published_without_building_again(self):
        release = publisher.release_id(self.files)
        send, _ = self.main("--publish-preview", str(self.preview), "--release", release, "--admin", __file__)
        self.assertEqual(send.call_args.args[0], Path(__file__))
        self.assertIn(f"identity = {release!r}", send.call_args.args[1])

    def test_a_preview_that_is_not_the_reviewed_one_stays_unpublished(self):
        release = publisher.release_id(self.files)
        alpha = {**self.files, "install.html": b"<p data-local-preview>Local preview only.</p>"}
        cases = (("changed since", lambda: (self.preview / "index.html").write_bytes(b"<h1>Other</h1>"), release),
                 ("changed since", lambda: (self.preview / "extra.html").write_bytes(b""), release),
                 ("symlink", lambda: (self.preview / "link.html").symlink_to("index.html"), release),
                 ("--preview-alpha", lambda: (self.preview / "install.html").write_bytes(alpha["install.html"]),
                  publisher.release_id(alpha)))
        for message, change, identity in cases:
            with self.subTest(message=message):
                change()
                send, errors = self.main("--publish-preview", str(self.preview), "--release", identity, "--admin", __file__)
                send.assert_not_called()
                self.assertIn(message, errors)
                for path in ("extra.html", "link.html", "install.html"):
                    (self.preview / path).unlink(missing_ok=True)
                (self.preview / "index.html").write_bytes(self.files["index.html"])
        send, errors = self.main("--publish-preview", str(self.preview), "--admin", __file__)
        send.assert_not_called()
        self.assertIn("together with --release", errors)


class ReleaseLabelPublicationTests(unittest.TestCase):
    PAGES = ("index.html", "install.html", "players.html", "hardware.html", "languages.html")

    def raw_config(self):
        source = (publisher.SITE / "players-config.js").read_text()
        return json.loads(source[source.index("= {") + 2:].strip().removesuffix(";"))

    def bind(self, config=None, pages=PAGES):
        files = {name: (publisher.SITE / name).read_bytes() for name in pages}
        files["players-config.js"] = (publisher.SITE / "players-config.js").read_bytes() if config is None else \
            f"globalThis.{publisher.PLAYERS_CONFIG_GLOBAL} = {json.dumps(config)};\n".encode()
        if "install.html" in files:
            files["deck.html"] = (publisher.SITE / "deck.html").read_bytes()
            publisher.add_install_guides(files)
        publisher.bind_release_labels(files)
        return {name: files[name].decode() for name in pages}

    @staticmethod
    def shown_links(source):
        return [(href, text) for href, attrs, text in re.findall(r'<a href="([^"]+)"([^>]*)>([^<]+)</a>', source)
                if not re.search(r"\shidden\b", attrs)]

    def test_badges_and_track_lists_are_written_from_the_manifest(self):
        pages = self.bind(pending_config())
        config = publisher.load_players_config((publisher.SITE / "players-config.js").read_bytes())
        stable = config["targets"]["echo"]["releases"]["1.0"]["tag"] + " Stable"
        releases = config["releasesUrl"].rstrip("/")
        rows = dict(re.findall(r'<div data-release-track="([^"]+)">(.*?)</div>', pages["index.html"], re.S))
        self.assertEqual(self.shown_links(rows["1.0"]), [("/snowsky-echo/install.html", "ECHO")])
        # Nothing is published on 1.1 yet, so its players link to their hubs and the row offers
        # the releases page and what's new instead of an empty download page.
        self.assertEqual(self.shown_links(rows["1.1"]), [
            ("/snowsky-echo/?track=1.1", "ECHO"),
            ("/snowsky-echo-mini/", "ECHO MINI"),
            ("/fosi-dap-neo/", "DAP Neo"),
            (releases, "Watch releases ↗"),
            ("#new", "What’s new →"),
        ])
        self.assertIn('<a href="/snowsky-echo/install.html#echo-alpha" data-release-cta="echo" data-release-cta-track="1.1" '
                      'data-release-when="available" hidden>ECHO</a>', rows["1.1"])
        players = pages["players.html"]
        for target, hub in (("echo-mini-512", "snowsky-echo-mini"), ("echo-mini-8gb", "snowsky-echo-mini"),
                            ("fosi-neo", "fosi-dap-neo")):
            card = re.findall(rf'<a [^>]*data-release-cta="{target}"[^>]*>[^<]+</a>', players)
            self.assertEqual([text for text in card if " hidden" not in text.split(">")[0]], [
                f'<a class="button" href="{releases}" data-release-cta="{target}" '
                'data-release-when="upcoming">Coming soon · Watch releases ↗</a>',
                f'<a class="text-link" href="/{hub}/#features" data-release-cta="{target}" data-release-when="upcoming">What’s new in 1.1 →</a>',
            ], target)
        self.assertNotIn(" alpha →", players)
        self.assertEqual(re.findall(r'<span class="release-badge[^>]*>([^<]*)</span>', rows["1.0"]), [stable])
        self.assertEqual(re.findall(r'<span class="release-badge[^>]*>([^<]*)</span>', rows["1.1"]), ["Coming soon"])
        self.assertIn('release-badge--alpha" data-i18n="home.m186">Coming soon</span>', rows["1.1"])
        install = pages["install.html"]
        self.assertIn(f'data-player-release-pill="echo" data-release-channel="stable">{stable}</span>', install)
        self.assertIn('data-player-release-pill="fosi-neo" data-release-channel="upcoming">Coming soon</span>', install)
        self.assertIn(f'data-release-badge-slot>{stable}</span>', install)
        preview = re.search(r'<article[^>]*id="echo-alpha"[^>]*>(.*?)</article>', install, re.S)[1]
        self.assertIn('<span class="release-badge release-badge--upcoming">Coming soon</span><h3>ECHO preview</h3>', preview)
        self.assertIn("<p>Downloads appear here when 1.1 is published.</p>", preview)
        self.assertNotIn("/download/", preview)
        self.assertIn('<article class="download-card release-preview-card" data-player-preview-box="fosi-neo" hidden></article>', install)
        # The generated guides' cards wait for a release with "Coming soon · Watch releases" and what's new.
        for target in ("echo-mini-512", "echo-mini-8gb", "fosi-neo"):
            card = re.search(rf'<article[^>]*data-player-release-box="{target}" data-release-mode="card">(.*?)</article>', install, re.S)[1]
            short = config["targets"][target]["shortName"]
            self.assertIn(f'<span class="release-badge release-badge--upcoming">Coming soon</span><h3>{short} firmware releases</h3>', card)
            self.assertEqual(self.shown_links(card.replace('class="text-link" ', "")),
                             [(releases, "Coming soon · Watch releases ↗"),
                              ("changelog.html#firmware-1-1-0-alpha", "What’s new in 1.1 →")])
            self.assertNotIn("/download/", card)
            # Nothing to install yet: every step and its Contents link wait for the release.
            for step in ("first-install", "setup", "update", "return-to-stock", "recovery"):
                for tag in (rf'<section [^>]*id="{target}-{step}"[^>]*>', rf'<li[^>]*><a href="#{target}-{step}">'):
                    found = re.findall(tag, install)
                    self.assertTrue(found, tag)
                    for opening in found:
                        self.assertRegex(opening, rf'data-release-cta="{target}" data-release-when="available" hidden')
            self.assertRegex(install, rf'<a hidden [^>]*companion-install-button[^>]*data-release-cta="{target}"')
        self.assertIn('data-player-release-badges="echo"><span class="release-badge release-badge--stable" data-release-channel="stable">'
                      f'{stable}</span><span class="release-badge release-badge--upcoming" data-release-channel="upcoming">'
                      'Coming soon</span></div>', pages["players.html"])
        self.assertIn(f'data-player-release-summary="echo" data-player-funnel-alternate>{stable} · Coming soon</p>', pages["hardware.html"])
        self.assertIn('data-player-release-summary="fosi-neo" data-player-funnel-alternate hidden>Coming soon</p>', pages["hardware.html"])
        self.assertIn(f'data-release-track-option="1.0">{stable} · ECHO</option>', pages["languages.html"])
        self.assertIn('data-release-track-option="1.1">Coming soon</option>', pages["languages.html"])

    def test_track_badges_and_player_lists_are_written_from_the_manifest(self):
        pages = self.bind(pending_config(), pages=("docs.html", "build.html", "hardware.html"))
        self.assertIn('<span class="release-badge release-badge--upcoming track-badge" data-track-badge="1.1">'
                      'New in 1.1</span>', pages["docs.html"])
        self.assertIn('<span data-track-players="1.0">ECHO</span>', pages["build.html"])
        self.assertIn('<span data-track-players="1.1">ECHO, ECHO MINI, and DAP Neo</span>', pages["build.html"])
        self.assertIn('<span data-player-tracks="echo">1.0 and 1.1</span>', pages["hardware.html"])
        config = self.raw_config()
        config["targets"]["echo"]["releases"]["1.1"] = {"tag": "v1.1.0-alpha.1", "assetName": "ECHOECHO.img"}
        config["players"][1]["tracks"] = ["1.0", "1.1"]
        config["targets"]["echo-mini-512"]["releases"] = {"1.0": None, "1.1": None}
        config["targets"]["echo-mini-8gb"]["releases"] = {"1.0": None, "1.1": None}
        pages = self.bind(config, pages=("docs.html", "build.html"))
        self.assertIn('<span class="release-badge release-badge--alpha track-badge" data-track-badge="1.1">'
                      'New in 1.1</span>', pages["docs.html"])
        self.assertIn('<span data-track-players="1.0">ECHO and ECHO MINI</span>', pages["build.html"])

    def test_a_published_preview_replaces_early_preview_labels(self):
        config = pending_config()
        config["targets"]["fosi-neo"]["releases"]["1.1"] = {
            "tag": "v1.1.0-alpha.1", "assetName": publisher.IDENTITY["fosi_neo"]["update_file"]}
        pages = self.bind(config)
        self.assertIn('data-player-release-pill="fosi-neo" data-release-channel="alpha">v1.1.0-alpha.1 Preview</span>', pages["install.html"])
        self.assertIn('data-player-funnel-alternate hidden>v1.1.0-alpha.1 Preview</p>', pages["hardware.html"])
        self.assertIn('data-release-track-option="1.1">v1.1.0-alpha.1 Preview</option>', pages["languages.html"])
        row = re.search(r'<div data-release-track="1.1">(.*?)</div>', pages["index.html"], re.S)[1]
        self.assertEqual(re.findall(r'<span class="release-badge[^>]*>([^<]*)</span>', row), ["v1.1.0-alpha.1 Preview"])
        # The real download link returns for the player with a build; the others keep their hub links.
        self.assertEqual(self.shown_links(row), [
            ("/snowsky-echo/?track=1.1", "ECHO"), ("/snowsky-echo-mini/", "ECHO MINI"), ("/fosi-dap-neo/install.html", "DAP Neo")])
        self.assertIn('<a class="button" href="install.html#fosi-neo" data-cta="install" data-release-cta="fosi-neo" '
                      'data-release-when="available">Install on DAP Neo →</a>', pages["players.html"])

    def test_first_install_wording_follows_the_stock_install_flags(self):
        pages = self.bind(pages=("index.html", "install.html", "players.html", "comparison.html"))
        del pages["install.html"]
        neo = f"Install from Fosi firmware or update {publisher.IDENTITY['name']} over USB."
        self.assertIn(neo, pages["index.html"])
        self.assertIn(neo, pages["players.html"])
        self.assertIn("Installs from Fosi firmware.", pages["comparison.html"])
        for page in pages.values():
            self.assertNotRegex(page, r"(?i)unverified early|early preview|isn’t available yet")
            self.assertEqual(page.count('data-stock-install="fosi-neo"'), 1)
        config = self.raw_config()
        config["targets"]["fosi-neo"]["stockInstallVerified"] = True
        pages = self.bind(config, pages=("index.html", "install.html", "players.html"))
        self.assertIn(f"Install from Fosi firmware or update {publisher.IDENTITY['name']} over USB.", pages["index.html"])
        self.assertNotIn("unverified", pages["players.html"])
        # The homepage has no wording for a player without a first install, so the build stops.
        config["targets"]["fosi-neo"].update(stockInstallVerified=False, stockInstallAlpha=False)
        self.assertIn(">Update Gnarlyr over USB.<", self.bind(config, pages=("players.html",))["players.html"])
        with self.assertRaisesRegex(ValueError, "no first-install wording for fosi-neo"):
            self.bind(config, pages=("index.html", "install.html"))

    def test_local_alpha_preview_labels_the_staged_builds_without_live_links(self):
        files = {name: (publisher.SITE / name).read_bytes() for name in (*self.PAGES, "players-config.js", "site.js", "deck.html")}
        files["players-config.js"] = pending_manifest()
        publisher.add_install_guides(files)
        publisher.preview_alpha(files)
        publisher.bind_release_labels(files)
        index = files["index.html"].decode()
        self.assertIn(">v1.0.2 Stable</span>", index)
        self.assertIn(">v1.1.0-alpha Preview</span>", index)
        install = files["install.html"].decode()
        self.assertIn('data-player-release-pill="fosi-neo" data-release-channel="alpha">v1.1.0-alpha Preview</span>', install)
        preview = re.search(r'<article[^>]*id="echo-alpha"[^>]*>(.*?)</article>', install, re.S)[1]
        self.assertIn('aria-disabled="true" data-preview-tag="v1.1.0-alpha"', preview)
        self.assertNotIn("/tag/v1.1.0-alpha", preview)
        # The generated guides look released, with every download of the unpublished build disabled.
        config = publisher.load_players_config(files["players-config.js"])
        for target in ("echo-mini-512", "echo-mini-8gb", "fosi-neo"):
            with self.subTest(target=target):
                info = config["targets"][target]
                card = re.search(rf'<article[^>]*data-player-release-box="{target}" data-release-mode="card">(.*?)</article>', install, re.S)[1]
                self.assertIn(f'release-badge--alpha" data-release-channel="alpha">v1.1.0-alpha Preview</span><h3>Download {info["shortName"]}</h3>', card)
                self.assertIn(f'aria-disabled="true" title="Local preview only. Download unavailable.">First install ({info["stockInstallFile"]}) ↓</a>', card)
                self.assertIn(f'>Update ({info["primaryAsset"]}) ↓</a>', card)
                self.assertNotIn("v1.1.0-alpha/", card)
                # Only the releases page keeps a link.
                self.assertEqual(re.findall(r'href="([^"]+)"', card), [config["releasesUrl"].rstrip("/")])
                self.assertIn("<p data-local-preview>Local preview only. Alpha downloads are disabled.</p>", card)
                # The matching Deck installer is already published.
                self.assertRegex(install, rf'<a [^>]*companion-install-button[^>]*data-release-cta="{target}"')
                # The preview shows the complete guide.
                steps = re.findall(rf'<(?:section|li|div|dl)[^>]* data-release-cta="{target}"[^>]*>', install)
                self.assertGreater(len(steps), 10)
                self.assertFalse([tag for tag in steps if re.search(r"\shidden\b", tag)])
                for tag in re.findall(rf'<[a-z]+ [^>]*data-release-first-install-guide="{target}"[^>]*>', install):
                    self.assertNotRegex(tag, r"\shidden\b")
                for tag in re.findall(rf'<p [^>]*data-release-first-install-pending="{target}"[^>]*>', install):
                    self.assertRegex(tag, r"\shidden\b")

    def test_players_page_compares_every_feature_on_every_player(self):
        files = {name: (publisher.SITE / name).read_bytes() for name in ("players-config.js", "players.html", "firmware.html")}
        publisher.add_feature_blocks(files)
        page = files["players.html"].decode()
        self.assertNotIn("<!-- player-table -->", page)
        table = re.search(r'<table class="hardware-comparison player-features".*?</table>', page, re.S)[0]
        rows = {re.sub(r"<[^>]+>", "", label): [re.sub(r"<[^>]+>", " ", cell).split() for cell in
                re.findall(r"<td[^>]*>(.*?)</td>", cells, re.S)]
                for label, cells in re.findall(r'<tr><th scope="row">(.*?)</th>(.*?)</tr>', table, re.S)}
        yes, no, new = ["Yes"], ["No"], ["Yes", "1.1"]
        # The player with an older release says what 1.1 adds; the others start with 1.1.
        self.assertEqual(rows["Cover Flow"], [yes, yes, yes])
        self.assertEqual(rows["Books"], [new, yes, yes])
        self.assertEqual(rows["Scroll-wheel browsing"], [no, no, yes])
        self.assertEqual(rows["Inline remotes"], [yes, no, yes])
        self.assertEqual([" ".join(cell) for cell in rows["Tape view"]], ["Cassette", "Cassette", "Reel-to-reel"])
        self.assertEqual({len(cells) for cells in rows.values()}, {3})
        features = {feature["title"] for feature in publisher.site_features.FEATURES} - {"DSD64 as DoP"}
        self.assertLessEqual(features, {html.unescape(label) for label in rows})

    def test_homepage_track_rows_match_the_manifest(self):
        config = self.raw_config()
        config["tracks"]["1.2"] = {"channel": "alpha", "label": "Preview", "addonAbi": 1, "knownIssues": None}
        with self.assertRaisesRegex(ValueError, r"index.html lists tracks \['1.0', '1.1'\]"):
            self.bind(config, pages=("index.html", "install.html"))


class SearchPublicationTests(unittest.TestCase):
    def test_publication_check_includes_browser_search_bundle(self):
        required = {"pagefind/pagefind-component-ui.css", "pagefind/pagefind-component-ui.js",
                    "pagefind/pagefind-entry.json"}
        run = publisher.subprocess.run

        def index(command, **kwargs):
            if command[0] != "npx":
                return run(command, **kwargs)
            root = Path(command[command.index("--site") + 1])
            self.assertIn(f"pagefind@{publisher.PAGEFIND_VERSION}", command)
            guides = {f"{slug}/hardware.html" for slug in ("snowsky-echo", "snowsky-echo-mini", "fosi-dap-neo")}
            self.assertEqual({str(path.relative_to(root)) for path in root.rglob("*.html")},
                             {name for name in publisher.PUBLIC_FILES if name.endswith(".html")}
                             | set(publisher.site_discovery.GUIDE_PATHS) | guides)
            for path in guides:
                self.assertIn(b'<section data-pagefind-ignore class="doc-section wrap" id="compatibility"', (root / path).read_bytes())
            self.assertIn(b"<main", (root / "docs.html").read_bytes())
            for name in required:
                target = root / name
                target.parent.mkdir(exist_ok=True)
                target.write_bytes(b"generated search asset")

        out = io.StringIO()
        with (mock.patch.object(sys, "argv", ["publish_site.py", "--check"]),
              mock.patch("site_media.capture", return_value=None),
              mock.patch.object(publisher.subprocess, "run", side_effect=index), redirect_stdout(out)):
            publisher.main()
            files = publisher.build_site(search=True)
        self.assertEqual(required - set(json.loads(out.getvalue())["files"]), set())
        redirects = {*publisher.REDIRECTS, "fonts/index.html"}
        for old, slug in (("echo", "snowsky-echo"), ("echo-mini", "snowsky-echo-mini"), ("fosi-neo", "fosi-dap-neo")):
            self.assertNotIn(f"{publisher.SITE_ORIGIN}/{old}/".encode(), files["sitemap.xml"])
            for page in publisher.PLAYER_FUNNEL_PAGES:
                name = f"{old}/{page}"
                redirects.add(name)
                path = f"/{slug}/{page.removesuffix('index.html')}"
                with self.subTest(redirect=name):
                    self.assertIn(f"{slug}/{page}", files)
                    self.assertIn(f'<link rel="canonical" href="{publisher.SITE_ORIGIN}{path}">'.encode(), files[name])
                    self.assertIn(f'location.replace("{path}" + location.search + location.hash)'.encode(), files[name])
                    self.assertIn(f'<a href="{path}">'.encode(), files[name])
                    self.assertIn(b'content="noindex"', files[name])
        for name, page in files.items():
            if name.endswith(".html") and name not in redirects:
                with self.subTest(page=name):
                    self.assertIn(b'<pagefind-modal-trigger class="site-search">', page)
                    self.assertIn(b'<pagefind-modal></pagefind-modal>', page)
                    self.assertIn(b'src="/pagefind/pagefind-component-ui.js?v=', page)
        for name in redirects:
            self.assertNotIn(b"pagefind", files[name])


class StalledToolTests(unittest.TestCase):
    def setUp(self):
        scratch = publisher.SCRATCH / "tmp"
        scratch.mkdir(parents=True, exist_ok=True)
        folder = tempfile.TemporaryDirectory(prefix="site-stall-test-", dir=scratch)
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def stall(self, name):
        tool = self.folder / name
        tool.write_text("#!/bin/sh\nexec sleep 2\n")
        tool.chmod(0o755)
        return mock.patch.dict(os.environ, {"PATH": f"{self.folder}:{os.environ['PATH']}"})

    def test_a_stalled_search_build_stops_the_publication(self):
        files = {name: b"" for name in publisher.PUBLIC_FILES}
        with (self.stall("npx"), mock.patch.object(publisher, "TOOL_SECONDS", .2, create=True),
              self.assertRaisesRegex(SystemExit, "Pagefind.*timed out")):
            publisher.add_search(files)

    def test_a_stalled_gallery_build_stops_the_publication(self):
        catalog = json.loads((publisher.SITE / "themes-catalog.json").read_text())
        listing = next(item for item in catalog["themes"]
                       if item["downloadUrl"].startswith(publisher.GALLERY_PACK_ORIGIN))
        manifest = publisher.FIRMWARE / "examples/themes" / listing["id"] / "theme.json"
        files = {listing["source"]: manifest.read_bytes(), listing["previewUrl"]: b""}
        with (self.stall("node"), mock.patch.object(publisher, "TOOL_SECONDS", .2, create=True),
              self.assertRaisesRegex(SystemExit, "Gallery.*timed out")):
            publisher.studio_packs(files, [listing])

    def test_a_stalled_upload_says_the_server_may_have_finished(self):
        admin = self.folder / "admin.py"
        admin.write_text("import time\ntime.sleep(2)\n")
        with (mock.patch.object(publisher, "PUBLISH_SECONDS", .2),
              self.assertRaisesRegex(SystemExit, "timed out.*live site")):
            publisher.publish(admin, "")


class StylesheetPublicationTests(unittest.TestCase):
    def test_player_frame_versions_flow_through_the_stylesheet_to_html(self):
        files = {"assets/players/neo.svg": b"case", "styles.css": b'.frame{background:url("assets/players/neo.svg")}',
                 "index.html": b'<link href="styles.css">'}
        for image in (b"case", b"new case"):
            files["assets/players/neo.svg"] = image
            publisher.version_links(files, ["styles.css"])
            publisher.version_links(files, ["index.html"])
            artwork = hashlib.sha256(image).hexdigest()[:12].encode()
            css = hashlib.sha256(files["styles.css"]).hexdigest()[:12].encode()
            self.assertIn(b'url("assets/players/neo.svg?v=' + artwork + b'")', files["styles.css"])
            self.assertIn(b'href="styles.css?v=' + css + b'"', files["index.html"])

    def test_css_changes_get_new_urls_without_mutating_source_pages(self):
        scratch = Path("/Volumes/Scratch/SnowskyEcho/tmp")
        self.assertTrue(Path("/Volumes/Scratch").is_mount())
        scratch.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="site-style-test-", dir=scratch) as folder:
            site = Path(folder)
            source = b'<link rel="stylesheet" href="styles.css"><!-- site-header --><p>Guide</p><!-- site-footer -->'
            for name in (*publisher.PUBLIC_FILES, *publisher.REDIRECTS):
                (site / name).parent.mkdir(parents=True, exist_ok=True)
                (site / name).write_bytes(source if name.endswith(".html") else b"asset")
            (site / publisher.SITE_CHROME).write_text('<header class="header wrap"></header><footer class="wrap"></footer>')
            (site / "themes-catalog.json").write_text('{"themes":[]}')
            with mock.patch.object(publisher, "SITE", site):
                first = publisher.public_files()
                (site / "styles.css").write_bytes(b"new CSS")
                second = publisher.public_files()
            for files in (first, second):
                version = hashlib.sha256(files["styles.css"]).hexdigest()[:12].encode()
                for name in publisher.PUBLIC_FILES:
                    if name.endswith(".html") and name not in publisher.REDIRECTS:
                        self.assertIn(b'href="styles.css?v=' + version + b'"', files[name])
                        self.assertEqual((site / name).read_bytes(), source)
            self.assertNotEqual(first["docs.html"], second["docs.html"])
            self.assertEqual(first["site.js"], second["site.js"])


    def test_regenerated_images_get_new_src_and_full_size_link_urls(self):
        scratch = Path("/Volumes/Scratch/SnowskyEcho/tmp")
        self.assertTrue(Path("/Volumes/Scratch").is_mount())
        scratch.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="site-image-test-", dir=scratch) as folder:
            site = Path(folder)
            source = (b'<!-- site-header --><img src="assets/screen.png"><a href="assets/screen.png">Full size</a>'
                      b'<a href="docs.html">Docs</a><!-- site-footer -->')
            for name in (*publisher.PUBLIC_FILES, *publisher.REDIRECTS):
                (site / name).parent.mkdir(parents=True, exist_ok=True)
                (site / name).write_bytes(source if name.endswith(".html") else b"asset")
            (site / publisher.SITE_CHROME).write_text('<header class="header wrap"></header><footer class="wrap"></footer>')
            (site / "themes-catalog.json").write_text('{"themes":[]}')
            (site / "assets").mkdir()
            image = site / "assets/screen.png"
            image.write_bytes(b"old image")
            with mock.patch.object(publisher, "SITE", site):
                first = publisher.public_files()
                image.write_bytes(b"new image")
                second = publisher.public_files()
            for files in (first, second):
                version = hashlib.sha256(files["assets/screen.png"]).hexdigest()[:12].encode()
                page = files["docs.html"]
                self.assertIn(b'src="assets/screen.png?v=' + version + b'"', page)
                self.assertIn(b'href="assets/screen.png?v=' + version + b'"', page)
                self.assertIn(b'href="docs.html"', page)
            self.assertNotEqual(first["docs.html"], second["docs.html"])
            self.assertEqual((site / "docs.html").read_bytes(), source)


    def test_deck_page_and_its_images_are_public(self):
        scratch = Path("/Volumes/Scratch/SnowskyEcho/tmp")
        with tempfile.TemporaryDirectory(prefix="site-companion-test-", dir=scratch) as folder:
            site = Path(folder)
            for name in (*publisher.PUBLIC_FILES, *publisher.REDIRECTS):
                (site / name).parent.mkdir(parents=True, exist_ok=True)
                (site / name).write_bytes(b"public file<!-- site-header --><!-- site-footer -->")
            (site / publisher.SITE_CHROME).write_text('<header class="header wrap"></header><footer class="wrap"></footer>')
            (site / "themes-catalog.json").write_text('{"themes":[]}')
            (site / "README.md").write_bytes(b"private deployment notes")
            for name in ("assets/companion/sound.png", "assets/social/deck-123456789abc.png"):
                path = site / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"public image")
            with mock.patch.object(publisher, "SITE", site):
                files = publisher.public_files()
            self.assertIn("deck.html", files)
            self.assertIn("assets/companion/sound.png", files)
            self.assertIn("assets/social/deck-123456789abc.png", files)
            self.assertNotIn("README.md", files)


class StudioPublicationTests(unittest.TestCase):
    def test_gallery_modules_use_versioned_static_and_dynamic_imports(self):
        with mock.patch.object(sys, 'path', [str(publisher.ROOT / 'tools'), *sys.path]):
            files = publisher.public_files()
        gallery = files['studio/gallery.js']
        self.assertRegex(gallery, rb"from '\./catalog\.js\?v=[a-f0-9]{12}'")
        self.assertRegex(gallery, rb"import\('\./player-renderer\.js\?v=[a-f0-9]{12}'\)")
        self.assertRegex(files['studio/catalog.js'], rb"import\('\./asset-io\.js\?v=[a-f0-9]{12}'\)")
        version = hashlib.sha256(gallery).hexdigest()[:12].encode()
        self.assertIn(b'src="/studio/gallery.js?v=' + version + b'"', files['themes.html'])

    def test_gallery_packs_ship_with_their_catalog_digest_and_remix_sources(self):
        files = publisher.public_files()
        catalog = {theme["id"]: theme for theme in json.loads(files["themes-catalog.json"])["themes"]}
        screens = json.loads(files["studio/theme-compatibility.json"])
        # Released Companion builds reject unknown catalog fields; compatibility stays in the sidecar.
        self.assertEqual(json.loads(files["themes-catalog.json"]), json.loads((publisher.SITE / "themes-catalog.json").read_text()))
        # A theme without motion additions offers its classic pack on every track.
        dcc = catalog["dcc"]
        self.assertEqual(screens[dcc["sha256"]], {
            "screens": [], "players": ["echo", "echo-mini", "fosi-neo"],
            "editions": [{"track": track, "url": dcc["downloadUrl"], "sha256": dcc["sha256"],
                          "version": dcc["version"], "label": "Classic"} for track in ("1.0", "1.1")],
        })
        classic = catalog["gnaramp"]
        editions = screens[classic["sha256"]]
        self.assertEqual(editions["screens"], ["320x170", "320x240", "480x222"])
        self.assertEqual(editions["players"], ["echo", "echo-mini", "fosi-neo"])
        motion = json.loads(files["studio/examples/gnaramp/motion.json"])
        self.assertEqual(editions["motion"], f"gnaramp-{motion['version']}.gtheme")
        self.assertEqual(editions["editions"], [
            {"track": "1.0", "url": classic["downloadUrl"], "sha256": classic["sha256"],
             "version": classic["version"], "label": "Classic"},
            {"track": "1.1", "url": publisher.GALLERY_PACK_ORIGIN + "studio/packs/" + editions["motion"],
             "sha256": motion["sha256"], "version": motion["version"], "label": "Animated"},
        ])
        for slug, listing in catalog.items():
            if slug != "dcc":
                with self.subTest(theme=slug):
                    self.assertEqual(screens[listing["sha256"]]["players"], ["echo", "echo-mini", "fosi-neo"])
                    self.assertEqual([item["label"] for item in screens[listing["sha256"]]["editions"]], ["Classic", "Animated"])
        animated = files["studio/packs/" + editions["motion"]]
        self.assertEqual(hashlib.sha256(animated).hexdigest(), motion["sha256"])
        self.assertEqual(animated[20:36], UUID(classic["uuid"]).bytes)
        for entry in motion["assets"]:
            self.assertIn("studio/examples/gnaramp/" + entry["file"], files)
        for slug in catalog:
            with self.subTest(theme=slug):
                listing = catalog[slug]
                url = urlsplit(listing["downloadUrl"])
                pack = files[url.path.lstrip("/")]
                self.assertEqual(("https", publisher.PROJECT_DOMAIN), (url.scheme, url.netloc))
                self.assertEqual(listing["sha256"], hashlib.sha256(pack).hexdigest())
                self.assertIn(listing["sha256"], screens)
                self.assertEqual(b"DSTP\x02\x00", pack[:6])
                self.assertEqual(UUID(listing["uuid"]).bytes, pack[20:36])
                manifest = json.loads(files[listing["source"]])
                self.assertEqual(listing["version"], manifest["version"])
                self.assertEqual(listing["uuid"], manifest["id"])
                self.assertIn(listing["previewUrl"], files)
                for asset in manifest["assets"]:
                    self.assertIn(str(Path(listing["source"]).parent / asset["file"]), files)

    def test_theme_editions_follow_the_format_rule_for_each_track(self):
        config = {"tracks": {"1.0": {}, "1.1": {}, "1.2": {}},
                  "players": [{"id": "wide", "screen": {"width": 480, "height": 222}},
                              {"id": "small", "screen": {"width": 320, "height": 170}}]}
        classic = ("classic-url", "a" * 64, {"frames": 0, "panels": 1})
        animated = ("animated-url", "b" * 64, {"frames": 16, "panels": 3})
        self.assertEqual([(item["track"], item["label"]) for item in publisher.theme_editions(config, "x", animated, classic)],
                         [("1.0", "Classic"), ("1.1", "Animated"), ("1.2", "Animated")])
        # A panel per player, without power frames, still needs 1.1.
        panels = ("panels-url", "c" * 64, {"frames": 0, "panels": 2})
        self.assertEqual([item["track"] for item in publisher.theme_editions(config, "x", panels)], ["1.1", "1.2"])
        # So does one panel that only a 1.1 player has.
        panel = ("panel-url", "e" * 64, {"frames": 0, "panels": 1, "newer": True})
        self.assertEqual([item["track"] for item in publisher.theme_editions(config, "x", panel)], ["1.1", "1.2"])
        with self.assertRaisesRegex(SystemExit, "all 16 power frames or none"):
            publisher.theme_editions(config, "x", ("url", "d" * 64, {"frames": 8, "panels": 1}))
        self.assertEqual(publisher.theme_players(config, ["480x222"]), ["wide"])
        self.assertEqual(publisher.theme_players(config, []), ["wide", "small"])
        self.assertEqual(publisher.theme_players(config, ["480x222"], ["small"]), ["small"])
        with self.assertRaisesRegex(SystemExit, "players-config.js"):
            publisher.theme_players(config, ["480x222"], ["tiny"])

    def test_packs_from_earlier_galleries_stay_published(self):
        files = {}
        publisher.previous_packs(files)
        earlier = json.loads((publisher.ROOT / "tools/previous_packs.json").read_text())["packs"]
        self.assertEqual({f"studio/packs/{name}.gtheme": digest for name, digest in earlier.items()},
                         {path: hashlib.sha256(data).hexdigest() for path, data in files.items()})
        with self.assertRaisesRegex(SystemExit, "raise the theme's version"):
            publisher.previous_packs({next(iter(files)): b"other"})

    def test_vice_86_preset_uses_the_firmware_example_and_its_artwork(self):
        with mock.patch.object(sys, "path", [str(publisher.ROOT / "tools"), *sys.path]):
            files = publisher.public_files()
        catalog = json.loads(files["themes-catalog.json"])
        preset = next(theme for theme in catalog["themes"] if theme["id"] == "vice-86")
        source = publisher.FIRMWARE / "examples/themes/vice-86"
        manifest = files[preset["source"]]
        self.assertEqual(manifest, (source / "theme.json").read_bytes())
        prefix = Path(preset["source"]).parent
        for name in {asset["file"] for asset in json.loads(manifest)["assets"]}:
            with self.subTest(asset=name):
                self.assertEqual(files[(prefix / name).as_posix()], (source / name).read_bytes())


if __name__ == "__main__":
    unittest.main()
