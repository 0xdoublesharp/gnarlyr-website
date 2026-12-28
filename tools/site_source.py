"""Read release inputs from a separate, trusted firmware checkout."""
import os
import re
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
REDIRECTS = ("studio/index.html", "companion.html")
LOCAL = ROOT / ".local/firmware"
FIRMWARE = Path(os.environ.get("SITE_SOURCE_ROOT", LOCAL if LOCAL.exists() else ROOT.parent / "gnarlyr")).resolve()
if not (FIRMWARE / "tools/firmware.py").is_file():
    raise RuntimeError("Set SITE_SOURCE_ROOT to the Gnarlyr firmware checkout (including Git release tags)")

# Older firmware tags also carry a copy of the website tools.
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(1, str(FIRMWARE / "tools"))
from common import parse_players_config, release_aliases, setting_titles
from echo_debug import IDENTITY, png_bytes


def _track_of(tag):
    match = re.fullmatch(r"v([0-9]+)\.([0-9]+)\.[0-9]+(?:-[0-9A-Za-z.-]+)?", str(tag))
    return f"{match[1]}.{match[2]}" if match else None


def has_release(config, scope="*", track=None):
    """Whether players-config.js pins a download for a target, a player's targets, or any target ("*"),
    optionally on one track. site.js hasRelease asks the same of the live GitHub releases."""
    players = {player["id"]: player for player in config["players"]}
    targets = list(config["targets"]) if scope == "*" else players[scope]["targets"] if scope in players else [scope]
    for target_id in targets:
        target = config["targets"][target_id]
        if target.get("hardwareDownloads") is False:
            continue
        for pin in target.get("releases", {}).values():
            if pin and (track is None or _track_of(pin.get("tag")) == track):
                return True
    return False


def stock_install_state(target):
    """How the site describes a first install from stock firmware, from the target's flags:
    verified, alpha (offered from alpha releases) or none."""
    if target.get("stockInstallVerified"):
        return "verified"
    return "alpha" if target.get("stockInstallAlpha") else "none"
