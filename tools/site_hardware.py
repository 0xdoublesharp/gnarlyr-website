"""Build each hardware reference from its board notes and the shared player manifest."""
from html import escape

from site_locales import Document


# Reuse the notes in the comparison page so old section bookmarks keep working.
# Short labels fit in the contents column alongside the full article headings.
SECTIONS = {
    "specs": "Specifications",
    "chips": "DACs and analog path",
    "unlocked": "Hardware controls",
    "device-tests": "Device tests",
    "display": "Screen and buttons",
    "usb": "USB and Bluetooth",
    "memory": "Storage and clock",
    "echo-mini-hardware": "Shared hardware",
    "echo-mini-512": "512 MB edition",
    "echo-mini-8gb": "8 GB edition",
    "fosi-neo-hardware": "Board and controls",
    "engineering": "Audio decoding",
    "usb-speed": "USB transfer speeds",
    "sources": "Datasheets",
    "shop": "Where to buy",
    "compatibility": "Compare players",
}

SHARED = ("engineering", "usb-speed", "sources", "shop", "compatibility")


def directory(config):
    cards = []
    for player in config["players"]:
        cards.append(f'<a class="guide-link" href="{escape(player["routes"]["hardware"])}">'
                     f'<strong>{escape(player["name"])} →</strong>'
                     f'<span>{escape(player["screen"]["label"])} · {escape(player["dac"])}</span></a>')
    return f'<nav class="guide-links player-picker" aria-label="Player hardware guides">{"".join(cards)}</nav>'


def mini_editions(config):
    """Identify the edition before following its install or recovery links."""
    mini = next(player for player in config["players"] if player["id"] == "echo-mini")
    editions = [config["targets"][key] for key in mini["targets"]]
    headings = "".join(f'<th scope="col"><a href="#{escape(t["id"])}">{escape(t["storage"])}</a></th>'
                       for t in editions)
    rows = []
    for title, field in (("USB drive in Gnarlyr", "volumeLabel"), ("Gnarlyr update", "primaryAsset")):
        cells = "".join(f'<td><code>{escape(t[field])}</code></td>' for t in editions)
        rows.append(f'<tr><th scope="row">{title}</th>{cells}</tr>')
    return (f'<table class="data-table mini-editions"><thead><tr><th scope="col">Internal storage</th>'
            f'{headings}</tr></thead><tbody>{"".join(rows)}</tbody></table>')


def introduction(player, config):
    name = escape(player["name"])
    features = player["hardware"]
    image = player["media"]
    targets = [config["targets"][key] for key in player["targets"]]
    # Edition links identify the internal flash, not the capacity of a removable card.
    storage = " or ".join(f'<a href="#{escape(t["id"])}">{escape(t["storage"])}</a>'
                          for t in targets) if len(targets) > 1 else escape(targets[0]["storage"])
    facts = (
        ("Display", f'{escape(features["panel"])} · {escape(player["screen"]["label"])}'),
        ("Audio", escape(player["dac"])),
        ("Headphones", escape(features["jacks"])),
        ("Internal storage", storage),
    )
    summary = "".join(f'<div><dt>{title}</dt><dd>{value}</dd></div>' for title, value in facts)
    return f'''<div class="wrap hardware-intro">
  <div class="page-intro">
    <nav class="doc-breadcrumb" aria-label="Breadcrumb"><a href="/hardware.html">All hardware</a>
      <span aria-hidden="true">/</span><a href="{escape(player["routes"]["hub"])}">{name}</a></nav>
    <h1 class="page-title">{name} hardware</h1>
    <p>{escape(player["hardwareSummary"])}</p>
  </div>
  <img src="/{escape(image["hero"])}" width="{image["width"]}" height="{image["height"]}" alt="{escape(image["alt"])}">
  <dl class="hardware-facts">{summary}</dl>
</div>'''


def player_page(source, player, config):
    """Render the selected board in full, followed by the shared reference material."""
    if 'data-hardware-profile=' not in source:
        return source
    doc = Document(source)
    main = next(node for node in doc.nodes if node["tag"] == "main")
    sections = {node["attrs"]["id"]: node for node in doc.nodes
                if node["tag"] == "section" and "id" in node["attrs"]}
    own = [key for key, node in sections.items()
           if node["parent"]["attrs"].get("data-hardware-profile") == player["id"]]
    if not own:
        raise ValueError(f'No hardware notes for {player["name"]}')
    links = "".join(f'<li><a href="#{key}">{escape(SECTIONS[key])}</a></li>' for key in [*own, *SHARED])

    def section(key):
        node = sections[key]
        html = source[node["start"]:node["end"]]
        if key in SHARED:
            # Search the comparison and common articles once, on the hardware overview.
            html = html.replace("<section ", "<section data-pagefind-ignore ", 1)
        return html

    articles = "\n".join(section(key) for key in [*own, *SHARED] if key != "compatibility")
    body = f'''{introduction(player, config)}
<div class="doc-layout wrap">
  <nav class="contents" aria-label="On this page" data-pagefind-ignore>
    <p class="eyebrow">On this page</p><ol>{links}</ol>
  </nav>
  <div>{articles}</div>
</div>
{section("compatibility")}
<div class="wrap hardware-more" data-pagefind-ignore>{directory(config)}</div>'''
    return source[:main["inside"]] + body + source[main["stop"]:]
