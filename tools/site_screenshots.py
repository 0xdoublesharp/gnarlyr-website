"""Render the website's firmware screenshots without connecting to a player."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import functools
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
from site_source import FIRMWARE, IDENTITY, png_bytes
from site_album_art import albums as artwork_albums

ROOT = Path(__file__).resolve().parents[1]
SCRATCH = Path("/Volumes/Scratch/SnowskyEcho")
BUILDS = Path("/Volumes/Scratch/gnarlyr/build/site-screens")
WORK = Path("/Volumes/Scratch/gnarlyr/tmp/site-screens")
SIMULATOR_EXTRAS = ROOT / "tools/site_simulator.cmake"
DEFAULT_CONFIG = ROOT / "tools/site_screenshots.json"
# Wheel boards also take cw and ccw, one click each. up+cw turns the wheel with Vol- held.
KEY = re.compile(r"(?:(?:(?:play|menu)\+)?(?:up|down|play|menu|back|power)(?::(?:long|held))?|(?:up\+)?c?cw)\Z")
REPEATED_KEY = re.compile(r"(.+)\*([0-9]{1,2})\Z")
MUSIC_KEY = re.compile(r"(down|cw)@(?:([a-z-]+)>)?([a-z-]+)\Z")
NATIVE_TESTS = ("test_usb_screen", "test_usb_dac_looks")
NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
ANIMATION_DURATION_MS = 12_000
SIM_FRAME_MS = 16
LOG_LINES = 20


def bounded(value, minimum, maximum, label):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{label} must be an integer from {minimum} to {maximum}")
    return value


@functools.cache
def music_rows():
    """Music's rows in the firmware's default order. The demo library has audiobooks but no podcasts."""
    items = re.search(r"APP_MUSIC_ITEMS\[MUSIC_MENU_ITEM_COUNT\] = \{(.*?)\n\};",
                      (FIRMWARE / "firmware/src/app/app_screens.c").read_text(), re.S)
    order = re.search(r"\.music_order = \{([0-9, ]+)\}", (FIRMWARE / "firmware/src/settings/settings.c").read_text())
    if items is None or order is None:
        raise ValueError("The firmware's default Music order is unknown")
    names = [name.lower().replace("_", "-") for name in re.findall(r"\{STR_(\w+),", items[1])]
    listed = [names[int(item)] for item in order[1].split(",")]
    return {name: row for row, name in enumerate(name for name in listed if name != "podcasts")}


def music_presses(match):
    key, start, target = match.groups()
    rows = music_rows()
    if not {start or target, target} <= rows.keys() or rows[target] < rows.get(start, 0):
        raise ValueError(f"Unknown Music route: {match[0]}")
    return [key] * (rows[target] - rows.get(start, 0))


def expand_keys(keys):
    """Spell out repeats, so "down*3" is three presses, and "down@genres" as far as Genres in Music."""
    if not isinstance(keys, list):
        return keys
    expanded = []
    for key in keys:
        if isinstance(key, str) and (music := MUSIC_KEY.fullmatch(key)):
            expanded += music_presses(music)
            continue
        repeat = REPEATED_KEY.fullmatch(key) if isinstance(key, str) else None
        expanded += [repeat[1]] * int(repeat[2]) if repeat else [key]
    return expanded


def player_config(config, player):
    profile = config.get("players", {}).get(player)
    if not isinstance(profile, dict) or not NAME.fullmatch(player):
        raise ValueError(f"Unknown screenshot player: {player}")
    preset = profile.get("preset", "")
    if not isinstance(preset, str) or not NAME.fullmatch(preset):
        raise ValueError(f"Expected a build preset for {player}")
    size = profile.get("size")
    if not isinstance(size, list) or len(size) != 2 or any(type(n) is not int or not 1 <= n <= 1600 for n in size):
        raise ValueError(f"Expected screen dimensions for {player}")
    overrides = profile.get("screens")
    if base := profile.get("shared_routes"):
        routes = config["players"].get(base, {}).get("screens")
        if not routes or base == player or not isinstance(overrides, dict):
            raise ValueError(f"Unknown shared capture routes for {player}")
        # Only navigation is shared. Build, render and verify on each board.
        overrides = {**routes, **overrides}
    if not isinstance(overrides, dict) or not overrides:
        raise ValueError(f"Expected a nonempty screen selection for {player}")
    shared = {case["name"]: case for case in config["screens"]}
    screens = []
    for name, changes in overrides.items():
        if not isinstance(changes, dict) or {"name", "file"} & changes.keys():
            raise ValueError(f"Invalid screen overrides for {name}")
        case = dict(shared.get(name, {}))
        # A player's size is its default orientation. Turned scenes swap it.
        width, height = case.get("size", [480, 222])
        screens.append({**case, "name": name, "file": f"{name}.png",
                        "size": size if width >= height else size[::-1], **changes})
    return {**config, "screens": screens, "preset": preset,
            "portrait_views": profile.get("portrait_views", config.get("portrait_views", []))}


def portrait_view(case, defaults):
    # Changing orientation swaps the rocker. Returning Home leaves Settings selected.
    setup = ["up", "play", "down", "down", "play"] + ["down"] * 4 + ["play", "down", "down", "play", "back:long", "up"]
    route = case["keys"]
    if case["name"] == "controls":
        # Re-entering Settings retains the cursor on Display, two places below Sound.
        # The last row is the only one whose whole label fits while selected.
        route = route[:2] + route[4:] + ["up"]
    swap = {"down": "up", "up": "down"}
    # Swap menu taps only. Volume holds keep their physical direction in portrait.
    oriented = [swap.get(key, key) for key in route]
    name = case["name"] + "-portrait"
    return {"name": name, "file": name + ".png", "expected_title": case["expected_title"],
            "keys": setup + oriented,
            "size": case.get("size", [480, 222])[::-1],
            "frames": case.get("portrait_frames", case.get("frames", defaults.get("frames", 900)) + 400)}


def load_config(path, player="echo"):
    text = Path(path).read_text().replace("{firmware_name}", json.dumps(IDENTITY["name"])[1:-1])
    config = json.loads(text)
    if config.get("version") != 1 or not isinstance(config.get("screens"), list) or not config["screens"]:
        raise ValueError("Expected version 1 and a nonempty screens list")
    if player != "echo":
        config = player_config(config, player)
    for case in config["screens"]:
        if "keys" in case:
            case["keys"] = expand_keys(case["keys"])
    defaults = config.get("defaults", {})
    recipes = {case.get("name"): case for case in config["screens"]}
    for name in config.get("portrait_views", []):
        if name not in recipes or "keys" not in recipes[name]:
            raise ValueError(f"Missing navigation for portrait view: {name}")
        config["screens"].append(portrait_view(recipes[name], defaults))
    bounded(defaults.get("frames", 900), 100, 20000, "frames")
    bounded(defaults.get("battery", 80), 0, 100, "battery")
    if "clock" in defaults:
        bounded(defaults["clock"], 1, 2**32 - 1, "clock")
        bounded(defaults.get("utc_offset", 0), -720, 840, "UTC offset")
    if config.get("demo", {}).get("audio_source", "silence") not in ("silence", "tone"):
        raise ValueError("Demo audio_source must be silence or tone")
    names, files = set(), set()
    for case in config["screens"]:
        name, filename = case.get("name", ""), case.get("file", "")
        if not isinstance(name, str) or not NAME.fullmatch(name) or filename != name + ".png":
            raise ValueError("Each screen needs a lowercase hyphenated name and matching .png filename")
        if name in names or filename in files:
            raise ValueError("Screen names and output filenames must be unique")
        names.add(name)
        files.add(filename)
        keys = case.get("keys", [])
        if not isinstance(keys, list) or len(keys) > 64 or any(not isinstance(k, str) or not KEY.fullmatch(k) for k in keys):
            raise ValueError(f"Invalid key sequence for {name}")
        native = case.get("native_snapshot")
        if native is not None and (not isinstance(native, str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*-[0-9]+\.ppm", native)):
            raise ValueError("Native snapshots must name one generated PPM file")
        if case.get("native_test", NATIVE_TESTS[0]) not in NATIVE_TESTS:
            raise ValueError("Native snapshots must come from a known firmware test")
        theme = case.get("theme_example")
        if theme is not None and (not isinstance(theme, str) or not NAME.fullmatch(theme)):
            raise ValueError("Theme examples must name a source example folder")
        language = case.get("language")
        if language is not None:
            if not isinstance(language, dict) or not isinstance(language.get("code"), str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9-]{0,4}", language["code"]):
                raise ValueError(f"Invalid language code for {name}")
        frames = bounded(case.get("frames", defaults.get("frames", 900)), 100, 20000, "frames")
        bounded(case.get("portrait_frames", frames), 100, 20000, "portrait frames")
        if "animation_interval_ms" in case:
            interval = bounded(case["animation_interval_ms"], 50, 100, "animation interval")
            if (native is not None or interval % 10 or ANIMATION_DURATION_MS % interval
                    or animation_end(frames, interval) > 20000):
                raise ValueError(f"Invalid animation for {name}")
        if not isinstance(case.get("expected_title"), str) or not case["expected_title"].strip():
            raise ValueError(f"Expected screen title is required for {name}")
    return config


def ppm_to_png(data):
    header = re.match(rb"P6\n([0-9]+) ([0-9]+)\n255\n", data)
    if header is None:
        raise ValueError("Expected an RGB PPM capture")
    width, height = map(int, header.groups())
    rgb = data[header.end():]
    if not 1 <= width <= 1600 or not 1 <= height <= 1600 or len(rgb) != width * height * 3:
        raise ValueError("Native screenshot dimensions or pixel data are invalid")
    return png_bytes(width, height, rgb)


def bmp_to_png(data):
    if len(data) < 54 or data[:2] != b"BM":
        raise ValueError("Screenshot is not a BMP")
    offset, = struct.unpack_from("<I", data, 10)
    header, width, height, planes, bits, compression = struct.unpack_from("<IiiHHI", data, 14)
    if header < 40 or offset < 14 + header or planes != 1 or bits not in (24, 32) or compression != 0:
        raise ValueError("Expected uncompressed 24-bit or 32-bit BMP")
    if not 1 <= width <= 1600 or not 1 <= abs(height) <= 1600:
        raise ValueError("Screenshot dimensions are outside the supported range")
    stride = ((width * bits + 31) // 32) * 4
    if offset + stride * abs(height) > len(data):
        raise ValueError("Screenshot pixel data is truncated")
    rgb = bytearray()
    for row in range(abs(height)):
        source_row = abs(height) - row - 1 if height > 0 else row
        for column in range(width):
            at = offset + source_row * stride + column * (bits // 8)
            rgb.extend((data[at + 2], data[at + 1], data[at]))
    return png_bytes(width, abs(height), bytes(rgb))


def run(command, log, env, cwd=FIRMWARE, timeout=180):
    result = subprocess.run([str(part) for part in command], env=env, cwd=cwd,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=timeout)
    log.write_text(result.stdout)
    if result.returncode:
        tail = "\n".join(result.stdout.splitlines()[-LOG_LINES:])
        raise ValueError(f"Command failed; see {log}\n{tail}")
    return result.stdout


def create_demo(config, work, env, source_root=FIRMWARE):
    card = work / "music"
    card.mkdir()
    demo = config.get("demo", {})
    tracks = demo.get("tracks", [])
    if not 1 <= len(tracks) <= 32:
        raise ValueError("Demo needs 1–32 tracks")
    artwork = {}
    if demo.get("licensed_artwork"):
        indices = sorted({track["album_index"] for track in tracks})
        artwork = dict(zip(indices, artwork_albums(indices), strict=True))
    for index, track in enumerate(tracks):
        if artwork:
            album = artwork[track["album_index"]]
            track = {**track, "artist": album["artist"], "album": album["title"],
                     "title": album["tracks"][track["track_index"]], "cover": album["cover"]}
        folder = card / f"Album {track.get('album', 'Demo')}"
        if folder.parent != card or '/' in str(track.get('album', 'Demo')) or '\\' in str(track.get('album', 'Demo')):
            raise ValueError("Demo album names cannot contain path separators")
        folder.mkdir(exist_ok=True)
        audio = folder / f"{index + 1:02d}.flac"
        duration = bounded(track.get("seconds", 30), 5, 120, "demo duration")
        signal = "anullsrc=r=44100:cl=stereo"
        if demo.get("audio_source") == "tone":
            signal = (
                "aevalsrc=0.18*(1+0.7*sin(2*PI*1.3*t))*sin(2*PI*220*t)+0.08*sin(2*PI*880*t)"
                "|0.16*(1+0.7*sin(2*PI*1.7*t))*sin(2*PI*330*t)+0.07*sin(2*PI*1320*t):s=44100"
            )
        command = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", signal]
        if track.get("cover"):
            command += ["-i", track["cover"], "-map", "0:a", "-map", "1:v", "-c:v", "copy", "-disposition:v", "attached_pic"]
        command += ["-t", str(duration), "-c:a", "flac"]
        for field in ("title", "artist", "album"):
            command += ["-metadata", field + "=" + track.get(field, "Demo")]
        if artwork:
            genre = ("Electronic", "House", "Ambient", "Downtempo")[index % 4]
            command += ["-metadata", f"genre={genre}"]
        run(command + [audio], work / f"track-{index}.log", env)
        audio.with_suffix(".lrc").write_text(demo.get("lyrics", "[00:00.00]A new day begins\n[00:03.00]Take the long way home\n"))
    if artwork:
        paths = sorted(path.relative_to(card).as_posix() for path in card.glob("*/*.flac"))
        for title, songs in [("Favorite Tracks", paths[::3]), ("Night drive", paths[::-2]), ("Slow mornings", paths[::2])]:
            (card / f"{title}.m3u8").write_text("\n".join(songs) + "\n", encoding="utf-8")
    book = demo.get("audiobook")
    if book:
        folder = card / "Audiobooks"
        folder.mkdir()
        metadata = work / "chapters.txt"
        title, artist = book.get("title", "City Stories"), book.get("artist", IDENTITY["name"] + " Demo")
        if any(not isinstance(value, str) or any(c in value for c in "\n\r;#=\\") for value in (title, artist)):
            raise ValueError("Book title and artist must be plain single-line text")
        parts = [";FFMETADATA1", "title=" + title, "artist=" + artist]
        for index, title in enumerate(book.get("chapters", ["Opening", "The Middle", "Finale"])):
            if not isinstance(title, str) or any(c in title for c in "\n\r;#=\\"):
                raise ValueError("Chapter titles must be plain single-line text")
            parts += ["[CHAPTER]", "TIMEBASE=1/1000", f"START={index * 10000}", f"END={(index + 1) * 10000}", "title=" + title]
        metadata.write_text("\n".join(parts) + "\n")
        count = len(book.get("chapters", ["Opening", "The Middle", "Finale"]))
        bounded(count, 1, 12, "chapter count")
        run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-f", "ffmetadata", "-i", metadata,
             "-t", str(count * 10), "-map_metadata", "1", "-map_chapters", "1", "-c:a", "aac", "-b:a", "32k", folder / "City Stories.m4b"], work / "book.log", env)
    for name, text in demo.get("books", {}).items():
        path = card / "Books" / f"{name}.txt"
        if path.parent != card / "Books" or not isinstance(text, str) or not text.strip():
            raise ValueError("Each demo book needs a plain file name and some text")
        path.parent.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8")
    library = work / "library.db"
    python = build_python(source_root / "firmware")
    run([python, source_root / "firmware/tools/library_index.py", "--music", card, "--output", library], work / "index.log", env)
    if artwork:
        # Reserve stamp and record space as the player does, so its idle cover
        # refresh cannot shrink a tightly packed legacy fixture by one album.
        prepare = (
            "import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); "
            "import cover_export as c; sources=c.album_sources_from_library(Path(sys.argv[3]).read_bytes()); "
            "covers=c.collect_covers(Path(sys.argv[2]), sources, c.cover_record); "
            "Path(sys.argv[4]).write_bytes(c.encode_stamped(covers.records, covers.stamps, c.stamped_size(len(sources))))"
        )
        run([python, "-c", prepare, source_root / "firmware/tools", card, library,
             work / "covers.bin"], work / "covers.log", env)
    return card, library


def prepare_language(case, internal, system, work, env, source_root):
    code = case["language"]["code"]
    output = internal / IDENTITY["data_directory"] / "lang"
    output.mkdir(parents=True)
    pack = output / (code + ".pack")
    run([build_python(source_root / "firmware"), source_root / "firmware/tools/lang_pack.py",
         "--pack", code, "--output", pack],
        work / (case["name"] + "-language.log"), env)
    # Older source checkouts resolve language packs through the system directory.
    (system / "lang").mkdir()
    shutil.copyfile(pack, system / "lang" / pack.name)


def clock_options(defaults):
    """Give every scene the same date, so Clock, Recap and the header look like a player in use."""
    if "clock" not in defaults:
        return []
    return ["--clock", str(defaults["clock"]), "--utc-offset", str(defaults.get("utc_offset", 0))]


def demo_system(context, name):
    work = context["work"]
    system = work / name
    system.mkdir()
    shutil.copyfile(context["library"], system / "library.db")
    if (work / "covers.bin").is_file():
        shutil.copyfile(work / "covers.bin", system / "covers.bin")
    return system


def idle_home(case):
    # Playback suppresses the guide. Translated Home screens have localized titles.
    return case["name"] != "home-playing" and (case["expected_title"] == "Home" or bool(case.get("language")))


def home_settings(screens, context):
    """Let this board's simulator record its first visit to the guide before idle Home shots."""
    if not any(map(idle_home, screens)) or not (context["source_root"] / "firmware/src/app/welcome_guide.c").is_file():
        return None
    work, defaults = context["work"], context["defaults"]
    system = demo_system(context, "first-boot")
    log = work / "first-boot.log"
    result = run([context["simulator"], "--headless", "--frames", "625",
                  "--battery", str(defaults.get("battery", 80)), *clock_options(defaults),
                  "--card", context["card"], "--system-dir", system], log, context["env"])
    if not any(line.startswith("Welcome:") for line in result.splitlines()):
        raise ValueError(f"First boot did not reach the welcome guide; inspect {log}")
    return (system / "settings.bin").read_bytes()


def saved_theme_id(path):
    if not path.is_file():
        return None
    data = path.read_bytes()
    if len(data) != 1024:
        return None
    records = []
    for offset in (0, 512):
        magic, version, count, generation, size = struct.unpack_from("<4sHHII", data, offset)
        if (magic, version, count, size) == (b"DSTS", 1, 0, 17):
            records.append((generation, data[offset + 28:offset + 44]))
    return max(records)[1] if records else None


def current_edition(example, folder):
    """The theme's 1.1 pack sources, merged as tools/build_gallery_packs.mjs does, or its only pack's."""
    motion = example / "motion.json"
    if not motion.is_file():
        return example
    shutil.copytree(example, folder)
    manifest, extra = (json.loads((example / name).read_text()) for name in ("theme.json", "motion.json"))
    kept = [asset for asset in manifest["assets"] if asset["slot"] != "cassette_label"]
    manifest.update(version=extra["version"], assets=kept + extra["assets"])
    (folder / "theme.json").write_text(json.dumps(manifest))
    return folder


def animation_end(start, interval):
    # Round each sample against the same virtual clock. Rounding the stride drifts over time.
    return start + (ANIMATION_DURATION_MS - interval) // SIM_FRAME_MS


def render_case(case, context):
    work, env = context["work"], context["env"]
    if case.get("native_snapshot"):
        data = ppm_to_png((context["native"] / case.get("native_test", NATIVE_TESTS[0]) / case["native_snapshot"]).read_bytes())
        if list(struct.unpack_from(">II", data, 16)) != case.get("size", [480, 222]):
            raise ValueError("Native screenshot dimensions do not match the scene")
        return data
    system = demo_system(context, case["name"] + "-system")
    if context.get("home_settings") and idle_home(case):
        (system / "settings.bin").write_bytes(context["home_settings"])
    source_root = context.get("source_root", FIRMWARE)
    card = context["card"]
    theme_id = None
    if case.get("theme_example"):
        examples = (source_root / "examples/themes").resolve()
        example = (examples / case["theme_example"]).resolve()
        if not example.is_relative_to(examples) or not (example / "theme.json").is_file():
            raise ValueError("Theme source example is unavailable")
        example = current_edition(example, work / (case["name"] + "-example"))
        card = work / (case["name"] + "-card")
        shutil.copytree(context["card"], card)
        packs = card / IDENTITY["data_directory"] / "themes"
        packs.mkdir(parents=True, exist_ok=True)
        built = run([build_python(source_root / "firmware"), source_root / "firmware/tools/theme_pack.py",
                     example, "--output", packs / (case["theme_example"] + ".gtheme")],
                    work / (case["name"] + "-theme.log"), env)
        theme_id = uuid.UUID(json.loads(built)["id"]).bytes
    bmp = work / (case["name"] + ".bmp")
    frames = case.get("frames", context["defaults"].get("frames", 900))
    if interval := case.get("animation_interval_ms"):
        folder = work / (case["name"] + "-frames")
        folder.mkdir()
        env = {**env, "SITE_CAPTURE_DIR": str(folder), "SITE_CAPTURE_START": str(frames),
               "SITE_CAPTURE_MS": str(interval)}
        frames = animation_end(frames, interval)
        # The still and the first animation frame must show the same instant.
        bmp = folder / "000.bmp"
    command = [context["simulator"], "--headless", "--frames", str(frames),
               "--battery", str(context["defaults"].get("battery", 80)), *clock_options(context["defaults"]), "--card", card, "--system-dir", system]
    if not interval:
        command += ["--screenshot", bmp]
    if case.get("combined_library") or case.get("language"):
        internal = work / (case["name"] + "-internal")
        internal.mkdir()
        command += ["--internal", internal]
    if case.get("language"):
        prepare_language(case, internal, system, work, env, source_root)
    if case.get("combined_library"):
        shutil.copyfile(next(card.glob("*/*.flac")), internal / "Sample.flac")
        run([build_python(source_root / "firmware"), source_root / "firmware/tools/library_index.py",
             "--music", card, "--internal", internal, "--output", system / "library.db"],
            work / (case["name"] + "-index.log"), env)
    if case.get("keys"):
        command += ["--keys", ",".join(case["keys"])]
    result = run(command, work / (case["name"] + ".log"), env)
    if not any(line.startswith(case["expected_title"] + ":") for line in result.splitlines()):
        raise ValueError(f"{case['name']} did not reach {case['expected_title']!r}; inspect {work / (case['name'] + '.log')}")
    if theme_id is not None and saved_theme_id(system / "theme.bin") != theme_id:
        raise ValueError(f"{case['name']} did not save its configured theme")
    if case.get("language"):
        fields = source_root / "firmware/src/settings/settings_format.h"
        schema = (fields if fields.exists() else source_root / "firmware/src/settings/settings.c").read_text()
        offset = int(re.search(r"\bLANGUAGE_FIELD\s*=\s*(\d+)", schema)[1])
        saved = (system / "settings.bin").read_bytes()
        code = case["language"]["code"].encode("ascii")
        if saved[offset:offset + len(code) + 1] != code + b"\0":
            raise ValueError(f"{case['name']} did not select its configured language")
    data = bmp_to_png(bmp.read_bytes())
    size = struct.unpack_from(">II", data, 16)
    if list(size) != case.get("size", [480, 222]):
        raise ValueError(f"Unexpected dimensions for {case['name']}: {size}")
    return data


def render_animation(case, context):
    work, env = context["work"], context["env"]
    name, interval = case["name"], case["animation_interval_ms"]
    directory = work / (name + "-frames")
    count = ANIMATION_DURATION_MS // interval
    if {path.name for path in directory.glob("*.bmp")} != {f"{i:03d}.bmp" for i in range(count)}:
        raise ValueError(f"Expected {count} consecutive frames for {name}")
    gif = work / (name + ".gif")
    # A fixed palette and ordered dither keep stationary pixels steady as the reels move.
    run(["ffmpeg", "-v", "error", "-framerate", f"1000/{interval}",
         "-i", directory / "%03d.bmp", "-filter_complex_threads", "1", "-filter_complex",
         "split[frames][colors];[colors]palettegen[palette];"
         "[frames][palette]paletteuse=dither=bayer:bayer_scale=3:diff_mode=rectangle",
         "-loop", "0", "-final_delay", str(interval // 10), gif], work / (name + "-animation.log"), env)
    return gif.read_bytes()


def publish_screens(rendered, output):
    output = output.resolve()
    allowed = (ROOT / "site/assets", SCRATCH, WORK)
    if not any(output.is_relative_to(path.resolve()) for path in allowed):
        raise ValueError("Screenshot output must be under site/assets or this project's Scratch folder")
    output.mkdir(parents=True, exist_ok=True)
    for filename in rendered:
        if (output / filename).is_symlink():
            raise ValueError(f"Refusing symlink output: {filename}")
    for filename, data in rendered.items():
        with tempfile.NamedTemporaryFile(prefix=".screen-", dir=output, delete=False) as temporary:
            temporary.write(data)
            staged = Path(temporary.name)
        try:
            staged.replace(output / filename)
        finally:
            staged.unlink(missing_ok=True)


def simulator_target(source_root):
    cmake = source_root / "firmware/platform/sim/CMakeLists.txt"
    if source_root != FIRMWARE and "add_executable(echo_sim" in cmake.read_text():
        return "echo_sim"
    return "player_sim"


def build_directory(root, source_root, preset):
    """One build folder per checkout and preset. The checkout's own build folder stays untouched."""
    return root / hashlib.sha256(str(source_root).encode()).hexdigest()[:8] / preset


def build_python(firmware):
    """The firmware's own Python tools: its linked .venv, or ECHO_VENV in a fresh checkout such as CI."""
    folders = [firmware / ".venv", *([Path(os.environ["ECHO_VENV"])] if os.environ.get("ECHO_VENV") else [])]
    return next((path for folder in folders if (path := folder / "bin/python").is_file()), Path(sys.executable))


def build_simulator(source_root, build, preset, targets, jobs, work, env):
    firmware = source_root / "firmware"
    command = ["cmake", "--preset", preset, "-S", firmware, "-B", build,
               f"-DPython3_EXECUTABLE={build_python(firmware)}",
               f"-DCMAKE_PROJECT_INCLUDE={SIMULATOR_EXTRAS}"]
    if launcher := shutil.which("sccache", path=env["PATH"]):
        command.append(f"-DCMAKE_C_COMPILER_LAUNCHER={launcher}")
    build.mkdir(parents=True, exist_ok=True)
    # sccache's server keeps the TMPDIR it starts with, so it can't be the work folder this run deletes.
    env = {**env, "TMPDIR": str(build)}
    run(command, work / "configure.log", env, cwd=firmware, timeout=600)
    run(["cmake", "--build", build, "--target", *targets, "--parallel", str(jobs)],
        work / "build.log", env, cwd=firmware, timeout=1800)


def render_scene(case, context):
    image = render_case(case, context)
    files = {case["file"]: image}
    if "animation_interval_ms" in case:
        files[case["name"] + ".gif"] = render_animation(case, context)
    return files


def render_all(screens, context, jobs):
    """Render every scene, then report all the failures together."""
    rendered, failures = {}, []

    def attempt(case):
        try:
            return render_scene(case, context)
        except (ValueError, OSError, subprocess.TimeoutExpired) as error:
            failures.append(f"{case['name']}: {error}")
            return {}

    with ThreadPoolExecutor(jobs) as workers:
        for files in workers.map(attempt, screens):
            rendered.update(files)
    return rendered, sorted(failures)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--player", default="echo", help="Player recipe from the screenshot configuration")
    parser.add_argument("--only", action="append", default=[], help="Screen name to render; repeat to select more")
    parser.add_argument("--output", type=Path, help="Output folder, defaults to this player's site assets")
    parser.add_argument("--source-root", type=Path, default=FIRMWARE, help="Checkout containing the firmware to build and capture")
    parser.add_argument("--simulator", type=Path, help="Override the selected checkout's simulator binary")
    parser.add_argument("--no-build", action="store_true", help="Use an already-built simulator")
    parser.add_argument("--list", action="store_true", help="Validate and list configured screens without building")
    parser.add_argument("--keep-work", action="store_true", help="Keep temporary render files on Scratch")
    parser.add_argument("--build-root", type=Path, default=BUILDS, help="Scratch folder for simulator builds")
    args = parser.parse_args()
    work = None
    try:
        config = load_config(args.config, args.player)
        screens = [case for case in config["screens"] if not args.only or case["name"] in args.only]
        missing = set(args.only) - {case["name"] for case in screens}
        if missing:
            raise ValueError("Unknown screen names: " + ", ".join(sorted(missing)))
        if args.list:
            print(json.dumps({"screens": screens}))
            return 0
        if not Path("/Volumes/Scratch").is_mount():
            raise ValueError("Mount /Volumes/Scratch before rendering")
        source_root = args.source_root.resolve()
        if not (source_root / "tools/firmware.py").is_file() or not (source_root / "firmware/identity.json").is_file():
            raise ValueError("Source root must contain tools/firmware.py and firmware/identity.json")
        preset = config.get("preset", "dev")
        build = build_directory(args.build_root.resolve(), source_root, preset)
        output = args.output or ROOT / "site/assets/screens"
        if args.output is None and args.player != "echo":
            output /= args.player
        target = simulator_target(source_root)
        simulator = args.simulator or build / "platform/sim" / target
        WORK.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(prefix="run-", dir=WORK))
        env = {**os.environ, "TMPDIR": str(work), "PYTHONDONTWRITEBYTECODE": "1",
               "PATH": os.pathsep.join(["/opt/homebrew/opt/llvm/bin", os.environ.get("PATH", "")])}
        env.setdefault("SCCACHE_DIR", "/Volumes/Scratch/sccache")
        jobs = bounded(int(env.get("COMPUTE_JOBS", "2")), 1, 16, "jobs")
        tests = sorted({case.get("native_test", NATIVE_TESTS[0]) for case in screens if case.get("native_snapshot")})
        if not args.no_build:
            build_simulator(source_root, build, preset, [target, *tests], jobs, work, env)
        native = work / "native-screens"
        for test in tests:
            (native / test).mkdir(parents=True)
            run([build / "tests" / test], work / f"{test}.log",
                {**env, "ECHO_TEST_SCREENSHOTS": str(native / test)})
        if not simulator.is_file():
            raise ValueError("Build the simulator first, or pass --simulator")
        card, library = create_demo(config, work, env, source_root)
        context = {"work": work, "env": env, "source_root": source_root, "simulator": simulator.resolve(), "card": card, "library": library, "defaults": config.get("defaults", {}), "native": native}
        context["home_settings"] = home_settings(screens, context)
        rendered, failures = render_all(screens, context, jobs)
        if failures:
            raise ValueError("; ".join(failures))
        publish_screens(rendered, output)
        print(json.dumps({"output": str(output.resolve()), "screens": [{"file": name, "sha256": hashlib.sha256(data).hexdigest()} for name, data in rendered.items()], "work": str(work) if args.keep_work else None}))
        if not args.keep_work:
            shutil.rmtree(work)
        return 0
    except (ValueError, OSError, subprocess.TimeoutExpired) as error:
        print(json.dumps({"error": str(error), "work": str(work) if work else None}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
