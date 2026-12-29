"""Build publication media from this checkout. Never publish stale captured pixels."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile

import site_discovery
import site_guide
import site_screenshots as shots
import site_social
import site_theme_screens
from site_source import REDIRECTS


def capture(players):
    if not shots.SCRATCH.parent.is_mount():
        raise ValueError("Mount Scratch before building the player screens")
    parent = shots.SCRATCH / "tmp"
    parent.mkdir(exist_ok=True, parents=True)
    folders = {player["id"]: "assets/screens" + ("" if player["id"] == "echo" else "/" + player["id"])
               for player in players}
    files = {}
    # Each simulator also runs its own parallel build and scene renderer.
    jobs = max(1, int(os.environ.get("COMPUTE_JOBS", "2")))
    parallel = min(len(players), jobs)
    env = {**os.environ, "COMPUTE_JOBS": str(jobs // parallel)}
    with tempfile.TemporaryDirectory(dir=parent, prefix="site-media-") as workspace:
        def render(player):
            print(f"Rendering {player['name']}…", file=sys.stderr, flush=True)
            subprocess.run([sys.executable, "-B", str(shots.ROOT / "tools/site_screenshots.py"),
                            "--player", player["id"], "--output", Path(workspace) / folders[player["id"]]],
                           check=True, stdout=subprocess.DEVNULL, env=env)

        # Each player has its own simulator, work folder and output, so one can render while another builds.
        with ThreadPoolExecutor(parallel) as workers:
            list(workers.map(render, players))
        for folder in folders.values():
            for path in (Path(workspace) / folder).iterdir():
                if path.is_file():
                    files[f"{folder}/{path.name}"] = path.read_bytes()
    return files


def validate_captures(players, images):
    expected = set()
    for player in players:
        model = player["id"]
        panel = (player["screen"]["width"], player["screen"]["height"])
        folder = "assets/screens/" + ("" if model == "echo" else model + "/")
        for case in shots.load_config(shots.DEFAULT_CONFIG, model)["screens"]:
            size = tuple(case.get("size", panel))
            name = folder + case["file"]
            png = images.get(name, b"")
            if (size not in (panel, panel[::-1]) or not png.startswith(b"\x89PNG\r\n\x1a\n")
                    or png[16:24] != struct.pack(">II", *size)):
                raise ValueError(f"Missing or wrong-size player capture: {name}")
            expected.add(name)
            if "animation_interval_ms" in case:
                gif = folder + case["name"] + ".gif"
                if images.get(gif, b"")[6:10] != struct.pack("<HH", *size):
                    raise ValueError(f"Missing or wrong-size animation: {gif}")
                expected.add(gif)
    if images.keys() != expected:
        raise ValueError(f"Unexpected player captures: {sorted(images.keys() - expected)}")


def image_size(data):
    if data.startswith(b"GIF8"):
        return struct.unpack_from("<HH", data, 6)
    return struct.unpack_from(">II", data, 16)


def motion_picture(tag):
    """Use the very first simulator frame when the visitor prefers less motion."""
    match = re.search(r'src="/?(assets/screens/[^"]+)\.gif"', tag)
    if not match:
        return tag
    return (f'<picture><source media="(prefers-reduced-motion: reduce)" srcset="/{match[1]}.png">'
            f'{tag}</picture>')


def guide_figures(source, players, images):
    """Use one figure per shared scene in the source, with native pixels in every guide."""
    profiles = json.loads(site_guide.CONFIG.read_text())["players"]
    names = {player["id"]: player["shortName"] for player in players}
    for model, profile in profiles.items():
        template = profile.get("generated_figures")
        if not template:
            continue
        def pattern(player):
            return rf'<figure data-guide-model="{re.escape(player)}" hidden>.*?</figure>'

        def additional(match):
            original = match[0]
            figure = original.replace(f'data-guide-model="{template}"', f'data-guide-model="{model}"')
            figure = figure.replace(f"assets/screens/{template}/", f"assets/screens/{model}/")
            path = re.search(r'<img src="([^"]+)"', figure)[1]
            width, height = image_size(images[path])
            figure = re.sub(r'width="\d+" height="\d+"', f'width="{width}" height="{height}"', figure)
            figure = figure.replace(names[template], names[model])
            if model == "fosi-neo":
                figure = figure.replace("Cassette", "Reel-to-reel").replace("with Play to", "with Center to")
            return original + "\n" + figure

        source = re.sub(pattern(model), "", source, flags=re.S)
        source = re.sub(pattern(template), additional, source, flags=re.S)
    # Match the animated styles in the main guide, including the full-size links.
    animated = set(re.findall(r'src="assets/screens/([^/"]+)\.gif"', source))

    def animate(match):
        path, scene = match.groups()
        if scene in animated and path + ".gif" in images:
            return path + ".gif"
        return match[0]

    source = re.sub(r'(assets/screens/[\w-]+/([\w-]+))\.png', animate, source)
    return re.sub(r'<img [^>]+>', lambda match: motion_picture(match[0]), source)


def player_screens(source, players, images):
    """Expand marked gallery scenes after translation. The existing player switcher owns visibility."""
    def variants(match):
        tag = match[0]
        path = re.search(r'src="/?(assets/screens/[^"/]+)"', tag)[1]
        frames = []
        for player in players:
            model = player["id"]
            file = Path(path).name
            if model != "echo":
                file = model + "/" + file
            name = "assets/screens/" + file
            if model == "fosi-neo" and 'data-player-screen="cover"' in tag:
                name = player["media"]["hero"]
            if name not in images:
                raise ValueError(f"Missing gallery screen: {name}")
            width, height = image_size(images[name])
            frame = re.sub(r'width="\d+" height="\d+"', f'width="{width}" height="{height}"', tag.replace(path, name))
            if model == "fosi-neo":
                frame = frame.replace(' fetchpriority="high"', '')
                if name == player["media"]["hero"]:
                    frame = frame.replace('<img ', '<img fetchpriority="high" ')
            # Hidden variants should not download until the visitor selects that player.
            if 'loading=' not in frame:
                frame = frame.replace("<img ", '<img loading="lazy" ')
            hidden = "" if model == "echo" else " hidden"
            frames.append(motion_picture(frame.replace("<img ", f'<img data-player-panel="{model}"{hidden} ')))
        return "".join(frames)

    return re.sub(r'<img data-player-screen\b[^>]*>', variants, source)


def prepare(files, players, images):
    validate_captures(players, images)
    for name in list(files):
        if name.startswith(("assets/screens/", "assets/social/")):
            del files[name]
    files.update(images)
    files["docs.html"] = guide_figures(files["docs.html"].decode(), players, images).encode()
    files["themes.html"] = site_theme_screens.render(files["themes.html"].decode(), players, images).encode()
    site_guide.check_guide(files=files)
    pages = {name: data.decode() for name, data in files.items() if name.endswith(".html")}
    for card, filename, png, page in site_social.render_cards(pages, files.__getitem__):
        files[filename] = png
        if page is not None:
            files[card["page"]] = page.encode()


def check_previews(files, players):
    """Validate the actual output including localized homepages and player routes."""
    by_slug = {p["slug"]: p for p in players}
    by_id = {p["id"]: p for p in players}
    for page, data in files.items():
        if not page.endswith(".html") or page in REDIRECTS:
            continue
        for path in re.findall(rb'(?:src|href)="/?(assets/screens/[^"?]+)', data):
            if path.decode() not in files:
                raise ValueError(f"{page}: missing screen {path.decode()}")
        meta = site_social.Metadata()
        meta.feed(data.decode().partition("</head>")[0])
        fields = meta.values
        description = fields.get("description")
        image = fields.get("og:image", "")
        title = fields.get("og:title")
        alt = fields.get("og:image:alt")
        guide = site_discovery.COMPARISONS.get(page)
        player = by_id[guide.player] if guide else by_slug.get(page.partition("/")[0])
        public_text = " ".join(filter(None, (title, description, alt)))
        if player:
            if not all(player["name"] in value for value in (title or "", description or "", alt or "")):
                raise ValueError(f"{page}: missing player in preview")
        elif page == "echo-vs-mini.html":
            if "ECHO" not in title or "MINI" not in title:
                raise ValueError(f"{page}: missing compared players in preview")
        elif re.search(r"\b(?:ECHO|Snowsky|DAP Neo|Fosi Audio)\b", public_text, re.I):
            raise ValueError(f"{page}: shared preview singles out a player")
        origin = "https://" + shots.IDENTITY["name"].lower() + ".com/"
        path = image.removeprefix(origin)
        if player and not re.fullmatch(r"assets/social/player-" + re.escape(player["id"]) + r"-[a-f0-9]{12}\.png", path):
            raise ValueError(f"{page}: preview image belongs to another player")
        if not player and path.startswith("assets/social/player-"):
            raise ValueError(f"{page}: shared preview uses a player-specific card")
        if (not all((title, description, alt, image)) or not image.startswith(origin)
                or fields.get("og:url") != origin + page.removesuffix("index.html")
                or fields.get("canonical") != fields.get("og:url")
                or fields.get("twitter:card") != "summary_large_image"
                or fields.get("twitter:title") != title or fields.get("twitter:image:alt") != alt
                or fields.get("og:description") != description or fields.get("twitter:description") != description
                or fields.get("og:image:secure_url") != image or fields.get("twitter:image") != image
                or fields.get("og:image:width") != "1200" or fields.get("og:image:height") != "630"
                or fields.get("og:image:type") != "image/png"
                or not files.get(path, b"").startswith(b"\x89PNG\r\n\x1a\n")
                or files[path][16:24] != struct.pack(">II", 1200, 630)):
            raise ValueError(f"{page}: inconsistent or missing link preview")
