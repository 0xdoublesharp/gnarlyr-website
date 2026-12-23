#!/usr/bin/env python3
"""Write the gallery catalog that Companion 1.0 reads from the firmware repository's main branch."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from publish_site import FIRMWARE, GALLERY_PACK_ORIGIN  # noqa: E402

TARGET = FIRMWARE / "site/themes-catalog.json"


def catalog():
    listing = json.loads((ROOT / "site/themes-catalog.json").read_text())
    for theme in listing["themes"]:
        # The preview images live on the website, not beside this copy.
        theme["previewUrl"] = GALLERY_PACK_ORIGIN + theme["previewUrl"]
    return json.dumps(listing, indent=2, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Fail when the firmware repository's copy is out of date")
    if parser.parse_args().check:
        if not TARGET.is_file() or TARGET.read_text() != catalog():
            sys.exit(f"out of date: {TARGET}\nRun python3 tools/companion_catalog.py")
    else:
        TARGET.parent.mkdir(exist_ok=True)
        TARGET.write_text(catalog())
