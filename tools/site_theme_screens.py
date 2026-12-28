"""Publish the native theme examples and full-size links for each player."""
from html import escape
from pathlib import PurePosixPath
import re
import struct


def render(source, players, images):
    def gallery(player, theme=None):
        model = player["id"]
        folder = PurePosixPath(player["media"]["hero"]).parent
        hidden = "" if model == "echo" else " hidden"

        def figure(scene, title, description):
            path = str(folder / f"{scene}.png")
            width, height = struct.unpack_from(">II", images[path], 16)
            layout = " screen-image--portrait" if width < height else ""
            caption = f"<h4>{title}</h4>" if title else ""
            alt = escape(f'{description} on {player["shortName"]}')
            return (f'<figure data-player-panel="{model}"{hidden}>{caption}'
                    f'<a class="screen-image{layout}" href="{path}" aria-label="Open {alt} at full size">'
                    f'<img src="{path}" width="{width}" height="{height}" loading="lazy" decoding="async" '
                    f'alt="{alt}"></a></figure>')

        if not theme:
            return figure("theme-picker-packs", "", "Theme picker highlighting Vice 86")

        base = "theme-" + theme.lower().replace(" ", "-")
        # A bare scene uses the player's default orientation, portrait on DAP Neo.
        width, height = struct.unpack_from(">II", images[str(folder / f"{base}.png")], 16)
        landscape = base if width > height else base + "-landscape"
        portrait = base if width < height else base + "-portrait"
        return "\n".join((
            figure(landscape, "Home (landscape)", f"{theme} landscape Home"),
            figure(base + "-now-playing", "Now Playing", f"{theme} Now Playing"),
            figure(base + "-list", "Music list", f"{theme} Music list"),
            figure(portrait, "Home (portrait)", f"{theme} portrait Home"),
        ))

    def examples(match):
        return "\n".join(gallery(player, match[1]) for player in players)

    source = re.sub(r"<!-- theme-screens: ([A-Za-z0-9 ]+) -->", examples, source)
    return source.replace("<!-- theme-picker-screen -->", "\n".join(gallery(player) for player in players))
