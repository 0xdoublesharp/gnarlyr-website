"""What the firmware adds on each player, from the firmware's own data rather than per-player prose.

A feature names what it needs, and the site shows it on the players that have it:
- board:<FLAG>: a BOARD_<FLAG> capability in firmware/boards/*/board.cmake (defaults from
  firmware/cmake/board_profile.cmake), on every target of the player;
- setting:<STR_ID>, topic:<id> or detail:<id>: the player lists in tools/site_guide.json;
A leading "!" inverts a requirement. `since` is the first release track that has the feature;
tests/test_site_players.py checks that against each track's firmware.
"""
from html import escape
import json
from pathlib import Path
import re

from site_source import FIRMWARE, IDENTITY

BRAND = IDENTITY["name"]
GUIDE = Path(__file__).with_name("site_guide.json")


class Feature(dict):
    """id, title, copy, link, scene (a screenshot name or None), since (a track or None), needs."""


def feature(id, title, copy, link, scene=None, since=None, needs=()):
    return Feature(id=id, title=title, copy=copy, link=link, scene=scene, since=since, needs=tuple(needs))


# Strongest first. The 1.1 headline features carry since="1.1".
FEATURES = (
    feature("cover-flow", "Cover Flow", "Flip through album covers, or browse an artist’s albums by year.",
            "docs.html#music", "cover-flow"),
    feature("mixtapes", "Two-sided mixtapes", "Fill Side A and Side B of a C60 or C90, then flip the tape.",
            "docs.html#tapes", "mixtapes"),
    feature("playlist-export", "Playlists in My Mixes", "Save Up Next as a playlist. Export it as M3U8 if the songs are on one drive.",
            "docs.html#playlists", since="1.1"),
    feature("quick-menu", "Quick Menu", "Seek, skip a track, pause, or mark a favorite from Now Playing.",
            "docs.html#quick-menu", since="1.1"),
    feature("mixcd", "MixCDs", "Burn a 74- or 80-minute CD-R mix with gapless playback or two-second pauses.",
            "docs.html#mixcd", "now-playing-disc", since="1.1"),
    feature("radio", "Offline Radio", "Join a station mid-song or make a schedule from your own playlist.",
            "docs.html#radio", since="1.1"),
    feature("books", "Books", "Read .txt books while your music plays, and keep your place in the last 48.",
            "docs.html#books", "book-page", since="1.1"),
    feature("parametric-eq", "Ten-filter parametric EQ", "Import AutoEQ curves and save a sound for each pair of headphones.",
            "docs.html#parametric-eq", "parametric-eq"),
    feature("eq-compare", "A/B compare", "Switch between your old and new EQ curve while the music plays.",
            "docs.html#parametric-eq", since="1.1"),
    feature("live-eq", "Live EQ from your computer", "Edit the EQ in Gnarlyr Deck during USB audio and hear each change.",
            "docs.html#live-eq", since="1.1"),
    feature("stereo-width", "Stereo width", "Widen the stereo image in three steps, or keep the original.",
            "docs.html#sound", "settings-audio", since="1.1", needs=("setting:STR_STEREO_WIDTH",)),
    feature("animated-themes", "Animated themes", "Themes can play their own start and stop animation.",
            "themes.html", "theme-picker-packs", since="1.1"),
    feature("audio-scope", "Audio Scope", "Watch your music draw glowing loops that swell with the beat.",
            "docs.html#playing-styles", "now-playing-scope", since="1.1"),
    feature("stereo-wave", "Stereo Wave", "Watch the left channel’s waveform above the right one in any theme.",
            "docs.html#playing-styles", "now-playing-stereo-wave", since="1.1"),
    feature("sleeve", "Sleeve theme", "Now Playing takes its color from the album cover and keeps the text readable.",
            "docs.html#personalize", "now-playing", since="1.1"),
    feature("recap", "Listening Recap", "See which artists, albums, and songs you keep coming back to.",
            "docs.html#recap", "listening"),
    feature("he-aac", "HE-AAC playback", "Play HE-AAC v1 and v2 audio in M4A and M4B files.",
            "docs.html#music-formats", since="1.1"),
    feature("wavpack", "WavPack playback", "Play lossless and hybrid .wv albums with APEv2 tags, covers, and CUE sheets.",
            "docs.html#music-formats", since="1.1"),
    feature("qoa", "QOA playback", "Quite OK Audio files play beside your FLAC, MP3, and Opus.",
            "docs.html#music-formats", since="1.1"),
    feature("wheel", "Scroll-wheel browsing", "Spin through long lists, press Center to play, and double-click to go back.",
            "docs.html#basics", needs=("board:INPUT_HAS_WHEEL",)),
    feature("headset-remote", "Inline remotes", "Play, skip, and change the volume from a three-button 3.5 mm remote.",
            "docs.html#headset-remote", needs=("topic:headset-remote",)),
    feature("dop64", "DSD64 as DoP", "Send DSD64 to the DAC untouched over wired headphones.",
            "docs.html#music", needs=("board:AUDIO_HAS_DOP",)),
    feature("battery-care", "Battery care", "Hold the battery near 80% while the player stays plugged in.",
            "docs.html#power", needs=("setting:STR_PLUG_CARE_80",)),
    feature("usb-dac", "USB DAC", "Play your computer’s audio through the player with live meters.",
            "docs.html#usb", "usb-dac-overview"),
)


# Where each newer track's feature lives in the firmware: a file, and text it must contain
# (None for the file alone). Tests check each is in the working tree and absent at the older
# tracks' pinned tags.
EVIDENCE = {
    "playlist-export": ("firmware/src/app/mixtape_screen.c", "STR_SAVE_M3U8"),
    "quick-menu": ("firmware/src/app/song_actions.c", "STR_QUICK_MENU"),
    "mixcd": ("firmware/src/app/mixtape_screen.c", "STR_DISC_CD74"),
    "radio": ("firmware/src/app/screens/smart_list_screen.c", "STR_RADIO"),
    "books": ("firmware/src/app/screens/books_screen.c", "books_ui_init"),
    "eq-compare": ("firmware/assets/lang/en.txt", "STR_HINT_COMPARE"),
    "live-eq": ("firmware/src/app/screens/usb_dac_looks.c", "STR_USB_DAC_LIVE"),
    "stereo-width": ("firmware/src/app/settings_screens.c", "STR_STEREO_WIDTH"),
    "animated-themes": ("firmware/src/app/theme_pack.c", "THEME_POWER_FRAMES"),
    "audio-scope": ("firmware/src/app/screens/scope_now_playing.c", "scope_now_playing_draw"),
    "stereo-wave": ("firmware/src/app/settings_actions.c", "STR_NOW_PLAYING_STEREO_WAVE"),
    "sleeve": ("firmware/src/app/default_theme.c", "APPEARANCE_SLEEVE"),
    "he-aac": ("firmware/platform/device/logic/mp4_demux.c", "aac_sbr_rate_valid"),
    "wavpack": ("firmware/platform/device/board/audio_source.c", "SOURCE_WAVPACK"),
    "qoa": ("firmware/platform/device/board/audio_source.c", "SOURCE_QOA"),
}


def _track_key(track):
    return tuple(int(part) for part in track.split("."))


def board_flags(config, root=FIRMWARE):
    """Each target's BOARD_* capabilities, keyed by target id."""
    identity = json.loads((root / "firmware/identity.json").read_text())
    profile = (root / "firmware/cmake/board_profile.cmake").read_text()
    defaults = dict(re.findall(r"^\s*BOARD_([A-Z0-9_]+)=(\S+)\s*$",
                               profile.split("set(BOARD_CAPABILITY_DEFAULTS", 1)[1].split(")", 1)[0], re.M))
    flags = {}
    for path in sorted((root / "firmware/boards").glob("*/board.cmake")):
        values = dict(re.findall(r'^set\(BOARD_([A-Z0-9_]+)\s+"?([^")]*)"?\)', path.read_text(), re.M))
        key = values.get("IDENTITY_KEY", "")
        update = (identity[key] if key else identity)["update_file"]
        target = next((target_id for target_id, target in config["targets"].items() if update in target["updateFiles"]), None)
        if target is None:
            raise ValueError(f"{path.parent.name}: no target in players-config.js updates with {update}")
        flags[target] = {**defaults, **values}
    if missing := config["targets"].keys() - flags.keys():
        raise ValueError(f"No firmware board for {', '.join(sorted(missing))}")
    return flags


class Catalog:
    """Answers which players have a feature, from players-config.js and the firmware data."""

    def __init__(self, config, root=FIRMWARE, guide=None):
        self.config = config
        self.players = {player["id"]: player for player in config["players"]}
        self.guide = guide or json.loads(GUIDE.read_text())
        self.flags = board_flags(config, root)

    def _has(self, player, need):
        negate = need.startswith("!")
        kind, _, name = need.lstrip("!").partition(":")
        if kind == "board":
            value = all(self.flags[target].get(name, "0") not in ("0", "") for target in player["targets"])
        elif kind in ("setting", "topic", "detail"):
            table = {"setting": self.guide["setting_players"], "detail": self.guide["detail_players"],
                     "topic": {key: topic.get("players", list(self.players)) for key, topic in self.guide["topics"].items()}}[kind]
            if kind != "setting" and name not in table:
                raise ValueError(f"Unknown {kind} {name} in a feature requirement")
            value = player["id"] in table.get(name, self.players)
        else:
            raise ValueError(f"Unknown feature requirement: {need}")
        return value != negate

    def players_with(self, needs):
        needs = needs.split() if isinstance(needs, str) else needs
        return [player for player in self.config["players"] if all(self._has(player, need) for need in needs)]

    def tracks(self, item, player):
        """The player's tracks that have the feature."""
        if not all(self._has(player, need) for need in item["needs"]):
            return []
        return [track for track in player["tracks"]
                if item["since"] is None or _track_key(track) >= _track_key(item["since"])]

    def adds(self, player):
        return [item for item in FEATURES if self.tracks(item, player)]


def join(names):
    """An English list with an Oxford comma."""
    names = list(names)
    return names[0] if len(names) == 1 else " and ".join(names) if len(names) == 2 \
        else ", ".join(names[:-1]) + ", and " + names[-1]


def fill_players(source, catalog, page):
    """Write the players named by each <span data-feature-players="needs">."""
    def fill(match):
        players = catalog.players_with(match[2])
        if not players:
            raise ValueError(f"{page}: no player has {match[2]}")
        return match[1] + escape(join(player["shortName"] for player in players)) + "</span>"

    return re.sub(r'(<span\b[^>]*\sdata-feature-players="([^"]+)"[^>]*>)[^<]*</span>', fill, source)


def screen(player, scene, files, prefix=""):
    """The player's own capture of a scene, if this build has it."""
    if not scene:
        return None
    folder = "assets/screens/" + ("" if player["id"] == "echo" else player["id"] + "/")
    still, animation = folder + scene + ".png", folder + scene + ".gif"
    if still not in files:
        return None
    return prefix + (animation if animation in files else still)


def badge(item):
    if not item["since"]:
        return ""
    # publish_site.py and site.js write the track's label: "New in 1.1".
    return (f' <span class="release-badge release-badge--upcoming feature-badge" data-badge-new '
            f'data-track-badge="{escape(item["since"])}">{escape(item["since"])}</span>')


def tiles(catalog, player, files, *, heading, link_prefix="", heading_level="h2", head_id=None):
    """The "What the firmware adds on {player}" block: screenshot tiles, then the rest as a list."""
    from site_media import motion_picture

    adds = catalog.adds(player)
    shown = [(item, screen(player, item["scene"], files, "/" if link_prefix else "")) for item in adds]
    width, height = player["media"]["width"], player["media"]["height"]
    cards, extras = [], []
    for item, image in shown:
        href = escape(link_prefix + item["link"], quote=True)
        if image:
            preview = motion_picture(f'<img src="{escape(image, quote=True)}" width="{width}" height="{height}" '
                                     'loading="lazy" decoding="async" alt="">')
            cards.append(f'''<article class="showcase-card feature-tile">
  <a class="screen-image" href="{href}" aria-labelledby="adds-{player['id']}-{item['id']}">{preview}</a>
  <h3 id="adds-{player['id']}-{item['id']}">{escape(item['title'])}{badge(item)}</h3>
  <p>{escape(item['copy'])}</p>
</article>''')
        else:
            extras.append(f'<li><strong><a href="{href}">{escape(item["title"])}</a>.</strong>{badge(item)} {escape(item["copy"])}</li>')
    head = f' id="{head_id}"' if head_id else ""
    return (f'<div class="section-head"><div><{heading_level}{head}>{escape(heading)}</{heading_level}></div></div>'
            f'<div class="showcase-grid feature-tiles">{"".join(cards)}</div>'
            + (f'<ul class="detail-list feature-extras">{"".join(extras)}</ul>' if extras else ""))


def _differences(catalog, player):
    """What sets a player's hardware apart, as (label, text) rows in the same order for every player."""
    flags = catalog.flags[player["defaultTarget"]]
    on = lambda name: flags.get(name, "0") not in ("0", "")
    storage = " or ".join(catalog.config["targets"][target]["storage"] for target in player["targets"])
    return (
        ("Screen", f'{player["hardware"]["panel"]} · {player["screen"]["label"]}'),
        ("Controls", player["controls"]),
        ("Headphone outputs", player["hardware"]["jacks"]),
        ("Internal storage", storage),
        ("Tape view", "Reel-to-reel" if on("OPEN_REEL") else "Cassette"),
        ("DSD64 files", "Sent to the DAC as DoP" if on("AUDIO_HAS_DOP") else "Played as 88.2 kHz PCM"),
    )


def player_table(catalog):
    """The features of every player side by side: first where they differ, then what all of them have."""
    players = catalog.config["players"]
    head = "".join(
        f'<th scope="col" data-player-col="{escape(player["id"])}"><a href="{escape(player["routes"]["hub"], quote=True)}">'
        f'{escape(player["shortName"])}</a><span class="release-badges" data-player-release-badges="'
        f'{escape(player["defaultTarget"])}"></span></th>' for player in players)

    def row(label, cells):
        return f'<tr><th scope="row">{label}</th>' + "".join(
            f'<td data-player-col="{escape(player["id"])}" data-label="{escape(player["shortName"])}">{cell}</td>'
            for player, cell in zip(players, cells)) + "</tr>"

    def has(item, player):
        tracks = catalog.tracks(item, player)
        if not tracks:
            return '<span class="feature-no">No</span>'
        # A player with an older track gets the feature only once it runs the newer one.
        later = _track_key(min(tracks, key=_track_key)) > _track_key(min(player["tracks"], key=_track_key))
        return '<span class="feature-yes">Yes</span>' + (badge(item) if later else "")

    def feature_row(item):
        name = f'<a href="{escape(item["link"], quote=True)}">{escape(item["title"])}</a>'
        return row(name, [has(item, player) for player in players])

    shared = [item for item in FEATURES if all(catalog.tracks(item, player) for player in players)]
    # The DSD64 row above already says how each player plays it.
    own = [item for item in FEATURES if item not in shared and item["id"] != "dop64" and catalog.players_with(item["needs"])]
    facts = [_differences(catalog, player) for player in players]
    group = lambda title: f'<tr><th scope="rowgroup" colspan="{len(players) + 1}">{escape(title)}</th></tr>'
    return (f'<table class="hardware-comparison player-features" aria-labelledby="features-title">'
            f'<thead><tr><th scope="col">Feature</th>{head}</tr></thead>'
            f'<tbody>{group("Different on each player")}'
            + "".join(row(escape(rows[0][0]), [escape(value) for _, value in rows]) for rows in zip(*facts))
            + "".join(map(feature_row, own))
            + f'</tbody><tbody>{group("On every player")}' + "".join(map(feature_row, shared)) + "</tbody></table>")


def compare_page(player):
    """The switching guide that compares the firmware with this player's own firmware."""
    import site_discovery
    return next(path for path, info in site_discovery.COMPARISONS.items()
                if info.player == player["id"] and info.peer.endswith(" stock"))


def buy_box(config, player, *, link_prefix="", heading_level="h3"):
    """A player's own listing with its disclosure beside it, then the comparison and buying guide.
    Never inside install steps. The build writes the listing's URL from data-shop-for."""
    offer = player["shop"]
    if offer["target"] not in player["targets"]:
        return ""
    key = escape(player["id"], quote=True)
    target = config["targets"][offer["target"]]
    note = ("This listing is the " + escape(target["shortName"]) + ". Match the build to your player’s storage."
            if len(player["targets"]) > 1 else
            "Players ship with their original firmware. " + escape(BRAND) + " is free.")
    return f'''<aside class="callout hardware-cta install-hardware buy-box" aria-labelledby="buy-{key}-title">
  <div class="hardware-cta-copy">
    <{heading_level} id="buy-{key}-title">Get the {escape(player["shortName"])}</{heading_level}>
    <p>{note}</p>
  </div>
  <div class="retailer-links">
    <a class="button language-secondary" data-shop-for="{escape(offer["target"], quote=True)}" rel="sponsored nofollow" aria-describedby="buy-{key}-disclosure">{escape(offer["label"])} <span aria-hidden="true">↗</span></a>
    <a class="text-link" href="/{compare_page(player)}" data-cta="compare">{escape(player["shortName"])} vs stock firmware →</a>
    <a class="text-link" href="/choose-a-player.html" data-cta="shop">Buying guide →</a>
  </div>
  <p class="affiliate-disclosure" id="buy-{key}-disclosure">As an Amazon Associate I earn from qualifying purchases.</p>
</aside>'''
