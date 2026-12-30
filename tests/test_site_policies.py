from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from site_source import FIRMWARE
FW_DIR = FIRMWARE / "firmware"

BANNED_PUBLIC_JARGON = ("SNOWSKY ECHO", "Unicorn", "SARADC", "Loader escape")

class SitePolicyTests(unittest.TestCase):
    def test_pre_split_firmware_cannot_override_website_tools(self):
        import publish_site
        import site_guide
        import site_screenshots

        for module in (publish_site, site_guide, site_screenshots):
            self.assertEqual(Path(module.__file__).resolve().parent, ROOT / "tools")

    def test_public_site_avoids_banned_jargon(self):
        violations = []
        for path in sorted((ROOT / "site").glob("*.html")):
            text = path.read_text(encoding="utf-8", errors="ignore")
            for term in BANNED_PUBLIC_JARGON:
                if term in text:
                    violations.append(f"{path.relative_to(ROOT).as_posix()}: banned public term {term!r}")
        self.assertEqual(violations, [], "\n".join(violations))

    def test_language_catalog_matches_en_txt(self):
        res = subprocess.run(
            [
                sys.executable,
                str(FW_DIR / "tools" / "lang_pack.py"),
                "--export-catalogue",
                str(ROOT / "site" / "language-catalog.js"),
                "--check",
            ],
            cwd=FW_DIR,
            text=True,
            capture_output=True,
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_the_current_site_passes_against_its_own_changelog(self):
        import release
        text = (release.ROOT / "CHANGELOG.md").read_text()
        # The tagged source can predate the commit that records its publication date.
        revision = (ROOT / "tools/firmware-revision").read_text().strip()
        tags = subprocess.check_output(
            ["git", "tag", "--points-at", revision], cwd=release.ROOT, text=True,
        ).splitlines()
        newest = next("v" + entry[1] for entry in release.CHANGELOG_HEADING.finditer(text)
                      if entry[2] != "Unreleased" or "v" + entry[1] in tags)
        notes, published = release.changelog(newest, release.ROOT / "CHANGELOG.md")
        self.assertTrue(notes)
        hashes = release.check_site(newest, ROOT / "site", published)
        self.assertTrue(set(hashes) <= set(release.THEMES))
