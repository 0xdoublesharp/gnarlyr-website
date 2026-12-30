"""Install guides for the players without a hand-written guide in install.html.

Each target gets the layout of ECHO's guide: desktop app, a firmware card per release track, the
player's buy box, then first install, music, updates, return to stock and troubleshooting. File
names, drive names and routes come from players-config.js and firmware/identity.json. FACTS holds
the steps each player's own docs give (firmware/docs/device-install.md, device-recovery.md and the
recovery page); nothing here borrows ECHO's steps.

Until a target has a release, its guide shows only "Coming soon", what the version brings and the
buy box. The steps are in the page but hidden: site.js shows them when GitHub publishes a release,
and the build fills release state (publish_site.bind_release_labels), so the alpha preview shows
the same guides as released.

Step ids are "<target>-<ECHO step id>" (#echo-mini-512-update for ECHO's #update): site.js and the
player routes send a generic step link to the visitor's own step by that rule.
"""
from html import escape
import json
from pathlib import Path
import re

from site_source import FIRMWARE, IDENTITY, has_release, parse_players_config, stock_install_state
import site_features

BRAND = site_features.BRAND
MARKER = "<!-- install-guides -->"
FIIO_MINI_FIRMWARE = "https://forum.fiio.com/phoneNote/showNoteContent.do?id=202501210934383987154"
FOSI_SUPPORT = "https://support.fosiaudio.com/products/dapneo"
# ECHO's generic step ids that other pages link to. On another player's route the build gives each
# one to that player's own step (publish_site._route_steps); tests keep this list complete.
GENERIC_STEPS = ("get", "manual-download", "get-player", "first-install", "from-custom-firmware", "setup",
                 "music-preferences", "update", "usb", "return-to-stock", "recovery", "build", "developer",
                 "build-help")

# Per target: the firmware maker, the guide's opening line, and the steps from that player's docs.
# Placeholders: {stock_file}, {stock_drive}, {file}, {drive}, {brand}, {recovery}.
FACTS = {
    "echo-mini-512": {
        "vendor": "FiiO",
        "companion": "1.1",
        "intro": 'Install by copying one file, and update with <code>GNRM512.IMG</code>. Check internal storage with the card removed. <a href="#echo-mini-8gb">Have the 8 GB MINI?</a>',
        "first_install": [
            ("Copy.", "Put {stock_file} at the top of the {stock_drive} internal drive, with no other "
                      "<code>.IMG</code> file there."),
            ("Eject and restart.", "Eject every player drive and unplug USB. If “Updating” appears, wait for it "
                                   "to finish. Otherwise turn the MINI off and back on with Power."),
        ],
        "return_intro": "FiiO’s download includes two images. Choose the <strong>MINIV</strong> file for the "
                        "512 MB model. Never rename an image or use the 8 GB <code>HIFIEC</code> file.",
        "return_to_stock": [
            ("Download and verify.", f'Get <a href="{FIIO_MINI_FIRMWARE}">FiiO’s ECHO MINI firmware ↗</a>. '
                                     'Check the extracted file’s SHA-256 against the '
                                     '<a href="recovery.html#echo-mini-512-verified-images">512 MB firmware images</a>.'),
            ("Copy one file.", "In Connect to computer mode, remove {file} and any older update images from "
                               "{drive}. Copy just one file to the top of that drive. Use <code>MINIV510.IMG</code> "
                               "for V5.1.0, <code>MINIV500.IMG</code> for V5.0.0, or <code>MINIV400.IMG</code> "
                               "for V4.0.0."),
            ("Eject.", "Eject both drives."),
        ],
        "wont_start": "Contact FiiO support and say you have the 512 MB model. {recovery}",
    },
    "echo-mini-8gb": {
        "vendor": "FiiO",
        "companion": "1.1",
        "intro": 'Check internal storage with the card removed. <a href="#echo-mini-512">Have the 512 MB MINI?</a>',
        "caution": 'Back up your files first. To return to FiiO later, use the '
                   '<a href="recovery.html#echo-mini-8gb">8 GB recovery guide</a>.',
        "first_install": [
            ("Check the internal drive.", "Remove any other <code>HIFIEC</code> image from the top level of "
                                          "{stock_drive}, including <code>HIFIEC90.IMG</code> left by another "
                                          "firmware. The player may install that file instead."),
            ("Copy.", "Put {stock_file} at the top level of {stock_drive} as the only update image."),
            ("Eject and wait.", "Eject the drives and wait for the update to finish."),
        ],
        "no_return": 'Back up your files, then follow the <a href="recovery.html#echo-mini-8gb">8 GB recovery '
                     "guide</a>. It can erase internal storage.",
        "wont_start": "Contact FiiO support and say you have the 8 GB model. {recovery}",
    },
    "fosi-neo": {
        "vendor": "Fosi Audio",
        "companion": "1.1",
        "intro": "Back up your files and choose the image for your current firmware"
                 '<span data-release-any-checksum="fosi-neo" hidden>, and verify the image’s SHA-256 before '
                 "copying</span>.",
        "first_install": [
            ("Remove the microSD card.", "Turn the Neo off before removing the card. Leave it out until "
                                         "{brand} starts. Connect the player in USB storage mode."),
            ("Copy.", "Put {stock_file} at the top level of {stock_drive} as the only update image. Keep the "
                      "original filename and verify the copy."),
            ("Eject and restart.", "Safely eject the player drives, then unplug USB. If “Updating” appears, wait. "
                                   "Otherwise hold the orange side button to power off the Neo. Release it, wait a "
                                   "few seconds and hold it again to turn it back on."),
            ("Wait for the update to finish.", "Keep USB unplugged and leave the buttons alone during “Updating”. "
                                               "If the Neo turns off when the update finishes, start it with Power alone."),
        ],
        "return_to_stock": [
            ("Download and verify <code>DP3_V162.IMG</code>.",
             f'Get the official firmware from <a href="{FOSI_SUPPORT}">Fosi Audio DAP Neo support ↗</a> and '
             'check its size and SHA-256 against the <a href="/fosi-dap-neo/recovery.html#fosi-neo-verified-images">DAP Neo '
             "firmware images</a>."),
            ("Copy to internal storage.", "In Connect to computer mode, copy <code>DP3_V162.IMG</code> to the "
                                          "top level of the {drive} internal drive and delete any pending "
                                          "{file} or {stock_name} file there."),
            ("Eject and wait.", "Eject every player drive and keep USB connected until the updater reports "
                                "completion, then unplug and restart the player."),
        ],
        "troubleshooting": [
            "<strong>Loader mode:</strong> Power + Side Vol+ with USB connected. Only Fosi Audio support tools use it.",
            "<strong>MaskROM mode:</strong> Power off and hold Vol+ + Vol− + Center (OK) while plugging in a direct USB data cable (<code>2207:262d</code>). Limit manual commands to inspection and backup. Never run manual write commands.",
        ],
        "wont_start": f'Contact <a href="{FOSI_SUPPORT}">Fosi Audio support ↗</a>. {{recovery}}',
    },
}


def desktop_name(offered):
    return f"{BRAND} Deck" if offered >= (1, 1) else "Companion 1.0"


def companion_systems(offered):
    mac = "Apple Silicon and Intel" if offered >= (1, 1) else "Apple Silicon"
    return f"Free for Windows x64, macOS ({mac}), and Linux x86_64"


def _attr(value):
    return escape(value, quote=True)


def _identity(target):
    """The firmware identity section for a target, matched by its drive label."""
    found = [section for section in IDENTITY.values()
             if isinstance(section, dict) and section.get("volume_label") == target["volumeLabel"]]
    if len(found) != 1:
        raise ValueError(f"firmware/identity.json needs one section for {target['shortName']}")
    return found[0]


def article(name):
    """"an ECHO MINI", "a DAP Neo"."""
    return f"{'an' if name[:1] in 'AEIOU' else 'a'} {escape(name)}"


def need(player):
    return f"Need {article(player['shortName'])}?"


def _steps(items, values):
    return "".join(f"<li><strong>{title.format(**values)}</strong> {text.format(**values)}</li>"
                   for title, text in items)


_COMPANION_DOWNLOAD = re.compile(
    r'/releases/download/desktop-v(\d+)\.(\d+)\.(\d+)(-(?:alpha|beta|rc)[.\d-]*)?/([^"\s<>]+)')


def companion_offered(companion_html):
    """Keep the stable download and allow one separately published preview."""
    releases = {}
    for major, minor, patch, suffix, asset in _COMPANION_DOWNLOAD.findall(companion_html):
        version = (int(major), int(minor), int(patch), suffix)
        releases.setdefault(version, set()).add(asset)
    if sum(not version[3] for version in releases) != 1 or len(releases) > 2:
        raise ValueError("deck.html: expected one stable desktop release plus an optional preview")
    for version, assets in releases.items():
        if version[:2] >= (1, 1):
            required = {f"{BRAND.lower()}-desktop-{name}" for name in
                        ("macos-universal.dmg", "windows-x64.exe", "linux-x86_64.AppImage")}
            if missing := required - assets:
                raise ValueError(f"deck.html: missing Deck installers: {', '.join(sorted(missing))}")
    return max(releases)[:2]


def deck_shot(player_id):
    shot = {"echo": "settings-preview", "echo-mini": "settings-preview", "fosi-neo": "sound"}[player_id]
    return f'<img src="assets/companion/{shot}.png" width="1440" height="900" loading="lazy" decoding="async" alt="">'


def companion_card(config, target_id, player, facts, offered, *, nightly):
    """The desktop app installs the firmware from stock, updates it, and
    manages music, themes and language packs. Copying the file over USB follows as the other way."""
    target = config["targets"][target_id]
    track = facts["companion"]
    if track not in player["tracks"]:
        raise ValueError(f"{target['shortName']}: Desktop app support names track {track}, which the player lacks")
    short = escape(target["shortName"])
    if offered >= tuple(map(int, track.split("."))):
        app = desktop_name(offered)
        # The download shows with the player's release on that track.
        shown = (f'data-release-cta="{_attr(target_id)}" data-release-cta-track="{_attr(track)}" '
                 'data-release-when="available"')
        section = "deck-nightly" if nightly else "get"
        get = (f'<a class="button companion-install-button" href="deck.html#{section}" {shown}>Download {app} →</a>'
               f'<span class="companion-install-systems" {shown}>{companion_systems(offered)}</span>')
        eyebrow, title = "Start here", f"Install with {app}"
        channel = "In <strong>Settings → Updates</strong>, choose Nightly for the preview. " if nightly else ""
        copy = (f"<p>For a first install, remove the microSD card before connecting your {short}. "
                f"Put it back after {BRAND} starts.</p>"
                f"<p>{channel}{app} downloads the firmware and verifies the copy. On macOS it also remounts the drive, "
                "checks it again, and ejects it. On Windows and Linux, eject every drive yourself when prompted.</p>")
    else:
        # deck.html still offers a Companion that doesn't know this player, so it gets no download button.
        get = '<a class="button language-secondary" href="deck.html#companion-1-1-alpha">Explore Gnarlyr Deck →</a>'
        eyebrow, title = "On your computer", f"{BRAND} Deck for {short}"
        copy = f"<p>{short} support arrives with {BRAND} Deck {escape(track)}. See the manual USB steps below.</p>"
    return f'''<article class="download-card download-card--featured companion-install-card">
    <div class="companion-install-copy">
      <p class="eyebrow">{eyebrow}</p>
      <h3>{title}</h3>
      {copy}
      <div class="download-actions">
        {get}
      </div>
    </div>
    <a class="companion-install-shot" href="deck.html" tabindex="-1" aria-hidden="true">{deck_shot(player["id"])}</a>
    <p class="companion-install-other"><a class="text-link" href="#{_attr(target_id)}-manual-download" data-cta="manual">Copy the file over USB ↓</a> <a class="text-link" href="#{_attr(target_id)}-get-player" data-cta="shop">{need(player)} ↓</a></p>
  </article>'''


def buy_box(config, target_id, player):
    """The player's own listing with its disclosure beside it, keyed by target so both MINI guides can carry it."""
    offer = player["shop"]
    if offer["target"] not in player["targets"]:
        raise ValueError(f"{player['shortName']}: its listing names a target it doesn't have")
    key = _attr(target_id)
    note = ""
    if len(player["targets"]) > 1:
        note = (f'<p>This listing is the {escape(config["targets"][offer["target"]]["shortName"])}. '
                "Match the build to your player’s storage.</p>")
    return f'''<aside class="callout hardware-cta install-hardware" id="{key}-get-player" aria-labelledby="{key}-hardware-title">
    <div class="hardware-cta-copy">
      <h3 id="{key}-hardware-title">{need(player)}</h3>{note}
    </div>
    <div class="retailer-links">
      <a class="button language-secondary" data-shop-for="{_attr(offer["target"])}" rel="sponsored nofollow" aria-describedby="{key}-affiliate-disclosure">{escape(offer["label"])} <span aria-hidden="true">↗</span></a>
      <a class="text-link" href="{_attr(player["routes"]["hardware"])}#shop">Hardware and retailer options →</a>
    </div>
    <p class="affiliate-disclosure" id="{key}-affiliate-disclosure">As an Amazon Associate I earn from qualifying purchases.</p>
  </aside>'''


def guide(config, target_id, offered, *, nightly=False):
    """One target's install guide, as a model-guide section of install.html. offered: companion_offered()."""
    if target_id not in FACTS:
        raise ValueError(f"tools/site_install.py needs install facts for {target_id}")
    facts = FACTS[target_id]
    target = config["targets"][target_id]
    player = next(item for item in config["players"] if item["id"] == target["player"])
    identity = _identity(target)
    for field, value in (("update_file", target["primaryAsset"]), ("stock_install_file", target["stockInstallFile"]),
                         ("stock_volume_label", target["stockVolumeLabel"])):
        if identity.get(field) != value:
            raise ValueError(f"{target['shortName']}: players-config.js and firmware/identity.json disagree on {field}")
    key = _attr(target_id)
    short = escape(target["shortName"])
    vendor = escape(facts["vendor"])
    state = stock_install_state(target)
    if state == "none":
        # No guide wording yet for a player without a first install from stock firmware.
        raise ValueError(f"install.html: no first-install wording for {target_id} in the state players-config.js sets")
    feedback = _attr(config["alphaFeedback"]["url"])
    recovery_link = f'<a href="recovery.html#{key}">Follow the {short} recovery guide →</a>'
    values = {
        "stock_file": f'<code data-release-stock-asset="{key}">{escape(target["stockInstallFile"])}</code>',
        "stock_name": f'<code>{escape(target["stockInstallFile"])}</code>',
        "stock_drive": f'<code>{escape(target["stockVolumeLabel"])}</code>',
        "file": f'<code data-release-update-asset="{key}">{escape(target["primaryAsset"])}</code>',
        "drive": f'<code>{escape(target["volumeLabel"])}</code>',
        "brand": BRAND,
        "recovery": recovery_link,
    }
    # A first install from an unverified stock route shows once a release carries its file (site.js and
    # publish_site.py unhide it).
    gated = state == "alpha"
    checksum = (f'<li data-release-first-install-checksum="{key}" data-checksum-mode="step" hidden></li>')
    first_steps = (checksum + _steps(facts["first_install"], values)
                   + f"<li><strong>Check the version.</strong> Open Settings → About once {BRAND} starts, and let "
                     "the first library scan finish before reconnecting USB.</li>"
                   + _steps(facts.get("after_first_install", ()), values))
    caution = f'<p class="callout">{facts["caution"]}</p>' if facts.get("caution") else ""
    if gated:
        first_install = (f'{caution}'
                         f'<p data-release-first-install-pending="{key}">First-install steps appear here when a '
                         f'release includes {values["stock_name"]}.</p>'
                         f'<div data-release-first-install-guide="{key}" hidden><ol class="sequence">{first_steps}</ol></div>')
    else:
        first_install = f'{caution}<ol class="sequence">{first_steps}</ol>'
    first_row = (f'<div data-release-first-install-guide="{key}" hidden>' if gated else "<div>") + \
        f'<dt>First-install file</dt><dd>{values["stock_file"]} on the {values["stock_drive"]} drive</dd></div>'
    usb = (f'<div><dt>USB device names</dt><dd><code>{escape(identity["usb_name"])}</code> (storage) and '
           f'<code>{escape(identity["usb_dac_name"])}</code> (audio)</dd></div>')
    if "return_to_stock" in facts:
        intro = f'<p>{facts["return_intro"]}</p>' if facts.get("return_intro") else ""
        stock_return = (f'{intro}<ol class="sequence">{_steps(facts["return_to_stock"], values)}</ol>'
                        f'<p>Player won’t start? {recovery_link}</p>')
    elif "no_return" in facts:
        stock_return = f'<p>{facts["no_return"].format(**values)}</p><p>{recovery_link}</p>'
    else:
        raise ValueError(f"tools/site_install.py needs return-to-stock facts for {target_id}")
    troubles = [
        "<strong>Update not recognized:</strong> check the filename and location, and that it is the only update image.",
        '<strong>Hangs during a trial.</strong> Hold Power for 10 seconds to restart. After three failed attempts, '
        'the next start with at least 20% battery or USB power <a href="build.html#trial-updates">restores the backup</a>.',
        f"<strong>Won’t start:</strong> {facts['wont_start'].format(**values)}",
        *facts.get("troubleshooting", ()),
        f'<a href="{feedback}">Share feedback ↗</a> about your {short}. Include the version from '
        "Settings → About, what you tried, and what happened.",
    ]
    routes = player["routes"]
    # Everything that needs an image to install waits for the target's first release.
    steps = f'data-release-cta="{key}" data-release-when="available"' + ("" if has_release(config, target_id) else " hidden")
    grid = "download-grid firmware-download-tracks" + (" download-grid--single" if len(player["tracks"]) == 1 else "")
    nav = (("get", f"Firmware for {short}"), ("first-install", f"Install from {vendor} firmware"),
           ("setup", "Add your music"), ("update", f"Update {BRAND}"),
           ("return-to-stock", f"Return to {vendor} firmware"), ("recovery", "Troubleshooting"))
    nav_items = "".join(f'<li{"" if step == "get" else " " + steps}><a href="#{key}-{step}">{label}</a></li>' for step, label in nav)
    return f'''<section class="doc-layout wrap model-guide" id="{key}" aria-labelledby="{key}-title" tabindex="-1">
<nav class="contents" aria-label="{short} installation steps"><p class="eyebrow">On this page</p><ol>{nav_items}<li><a href="#customize">Themes and language packs</a></li><li><a href="#choose-player">Choose another player ↑</a></li></ol></nav>
<div>
<section class="doc-section" id="{key}-get" aria-labelledby="{key}-title">
  <h2 id="{key}-title">Firmware for {short}</h2>
  <div {steps}>{companion_card(config, target_id, player, facts, offered, nightly=nightly)}
  <h3 class="manual-install-title">Copy the file over USB</h3>
  <p class="intro">{facts["intro"]}</p></div>
  <div class="{grid}">
    <article class="download-card release-card" id="{key}-manual-download" data-player-release-box="{key}" data-release-mode="card"></article>
    <article class="download-card release-preview-card" data-player-preview-box="{key}" hidden></article>
  </div>
  <dl class="setting-reference" {steps}>
    {first_row}
    <div><dt>Update file</dt><dd>{values["file"]} on the {values["drive"]} drive, in Connect to computer mode</dd></div>
    <div><dt>Internal drive</dt><dd>{values["stock_drive"]} on {vendor} firmware, {values["drive"]} under {BRAND}</dd></div>
    {usb}
  </dl>
  {buy_box(config, target_id, player)}
</section>
<section class="doc-section" id="{key}-first-install" {steps} aria-labelledby="{key}-first-install-title"><h2 id="{key}-first-install-title">Install from {vendor} firmware</h2>{first_install}</section>
<section class="doc-section" id="{key}-setup" {steps} aria-labelledby="{key}-setup-title"><h2 id="{key}-setup-title">Add your music</h2><ol class="sequence">
<li><strong>Connect and copy.</strong> Choose Connect to computer (or Home → USB mode → Connect to computer) and copy music to internal storage, a FAT32 or exFAT microSD card, or both, in any folder layout.</li>
<li><strong>Eject and listen.</strong> Eject every drive, let the library scan finish, then choose Charge &amp; play and open Music. Use Settings → Library → Eject card before removing a card.</li>
</ol><p>Set Theme, Text size, and Buttons in Settings. <a href="{_attr(routes["docs"])}">Explore the screens and controls →</a></p></section>
<section class="doc-section" id="{key}-update" {steps} aria-labelledby="{key}-update-title"><h2 id="{key}-update-title">Update {BRAND}</h2><p class="intro">For {article(target["shortName"])} already running {BRAND}.</p><ol class="sequence">
<li><strong data-release-update-step-title="{key}">Copy.</strong> In Connect to computer mode, copy {values["file"]} to the top level of the {values["drive"]} internal drive as the only update image.<span data-release-update-checksum="{key}" data-checksum-mode="sentence" hidden></span></li>
<li><strong>Eject and restart.</strong> Eject every drive and keep USB connected until installation finishes. Then unplug, restart, and check Settings → About.</li>
<li><strong>Confirm the update.</strong> Reconnect in Connect to computer mode, copy a small file to the {values["drive"]} internal drive, and safely eject every drive. A microSD write alone won’t confirm the trial. Keep USB connected until “Saving this version as the backup” finishes. If interrupted, repeat this step before installing another update.</li>
</ol><details data-release-verify-block="{key}" hidden><summary>Check the copied file on macOS</summary><div class="answer"><div class="command" role="group" aria-labelledby="{key}-verify-command-title"><div class="command-header"><h3 id="{key}-verify-command-title">Check the image’s SHA-256</h3><button class="copy-button" type="button" data-copy="{key}-verify-command" aria-label="Copy verification command"><svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><rect x="7" y="7" width="10" height="10" rx="1"/><path d="M13 5V3H3v10h2"/></svg><span>Copy</span></button></div><pre><code id="{key}-verify-command" data-release-verify-command="{key}" data-verify-volume="{_attr(target["volumeLabel"])}"><span class="cmd">shasum -a 256 &quot;/<wbr>Volumes/<wbr>{escape(target["volumeLabel"])}/<wbr>{escape(target["primaryAsset"])}&quot;</span></code></pre><p class="copy-status" id="{key}-verify-command-status" role="status" aria-live="polite"></p></div><p>Compare the result with <code data-release-update-checksum-file="{key}"></code>. Copy with <code>cp -X</code> and remove any <code data-release-update-asset="{key}" data-asset-prefix="._">._{escape(target["primaryAsset"])}</code> beside the image.</p></div></details></section>
<section class="doc-section" id="{key}-return-to-stock" {steps} aria-labelledby="{key}-return-to-stock-title"><h2 id="{key}-return-to-stock-title">Return to {vendor} firmware</h2>{stock_return}</section>
<section class="doc-section" id="{key}-recovery" {steps} aria-labelledby="{key}-recovery-title"><h2 id="{key}-recovery-title">Troubleshooting</h2><ul class="detail-list">{"".join(f"<li>{item}</li>" for item in troubles)}</ul><p><a href="{_attr(routes["docs"])}">Player guide</a> · <a href="{_attr(routes["hardware"])}">{short} hardware</a> · <a href="build.html">Developer tools</a></p></section>
</div>
</section>'''


def builtin_theme_count():
    """The firmware picker lists one translated name for each built-in theme."""
    picker = (FIRMWARE / "firmware/src/app/theme_picker.c").read_text()
    names = re.search(r"\bBUILTINS\[\]\s*=\s*\{([^}]+)\}", picker)
    if not names or not (count := len(re.findall(r"\bSTR_THEME_\w+", names[1]))):
        raise ValueError("Cannot read the built-in themes in theme_picker.c")
    return count


def fill(source, config, companion_html, preview_companion=None):
    """Replace install.html's marker with a guide for each target that has no hand-written one.
    preview_companion: a (major, minor) desktop version the local alpha preview treats as released."""
    offered = max(companion_offered(companion_html), preview_companion or (0, 0))
    if source.count(MARKER) != 1:
        raise ValueError(f"install.html needs one {MARKER}")
    source = re.sub(r'<span data-builtin-theme-count>\d+</span>',
                    f'<span data-builtin-theme-count>{builtin_theme_count()}</span>', source)
    # The full-size ECHO card is hand-written. Use the same app name as the generated cards.
    source = re.sub(r'<span data-desktop-name>[^<]+</span>', desktop_name(offered), source)
    if offered >= (1, 1):
        source = re.sub(r'<img data-desktop-shot [^>]+>', deck_shot("echo"), source)
    nightly = offered >= (1, 1) and 'id="deck-nightly"' in companion_html
    if nightly:
        source = source.replace('class="button companion-install-button" href="deck.html#get"',
                                'class="button companion-install-button" href="deck.html#deck-nightly"')
    else:
        source = source.replace('href="deck.html#deck-nightly"', 'href="deck.html#get"')
    source = re.sub(r'<span class="companion-install-systems">[^<]+</span>',
                    f'<span class="companion-install-systems">{companion_systems(offered)}</span>', source)
    written = [target_id for target_id in config["targets"] if f'id="{target_id}"' in source]
    guides = [guide(config, target_id, offered, nightly=nightly) for player in config["players"] for target_id in player["targets"]
              if target_id not in written]
    return source.replace(MARKER, "\n".join(guides))


def page(site):
    """site/install.html with its generated guides, for checks that read the source tree."""
    source = (site / "install.html").read_text()
    if MARKER not in source:
        return source
    config_source = (site / "players-config.js").read_bytes()
    return fill(source, parse_players_config(config_source, f"{IDENTITY['short_name'].upper()}_PLAYERS_CONFIG"),
                (site / "deck.html").read_text())


_REFERENCES = re.compile(r'(\s(?:id|for|aria-labelledby|aria-describedby|aria-controls|data-copy)=")([^"]*)(")')


def route_steps(source, player, config):
    """On another player's route, the generic step ids (#update) open that player's own steps.

    ECHO's hand-written guide owns the generic ids, so without JavaScript a link to
    /fosi-dap-neo/install.html#update would open ECHO's update steps. On every other route ECHO's
    step ids become "echo-<id>", and each one moves to the player's own step (#fosi-neo-update),
    the step around it, or its guide. The MINI has two storage editions, so there each generic id
    names a choice of edition; site.js skips it and opens the visitor's own.
    """
    from site_locales import Document
    nodes = Document(source).nodes
    ids = {node["attrs"]["id"]: node for node in nodes if "id" in node["attrs"]}

    def guide_of(node):
        while node and "model-guide" not in node["attrs"].get("class", "").split():
            node = node["parent"]
        return node

    holder = guide_of(ids.get("update"))
    if holder is None:
        return source
    owner = holder["attrs"]["id"]
    if owner in player["targets"]:
        return source
    # Only the step ids move; ids that label ECHO's own headings and buttons stay with them.
    generic = set(GENERIC_STEPS)
    if missing := {step for step in generic if step not in ids or guide_of(ids[step]) is not holder}:
        raise ValueError(f"install.html: ECHO's guide lacks {', '.join(sorted(missing))}")
    chains = {}
    for step in GENERIC_STEPS:
        chain, node = [], ids[step]
        while node is not holder:
            if "id" in node["attrs"]:
                chain.append(node["attrs"]["id"])
            node = node["parent"]
        chains[step] = chain

    def own_step(target_id, chain):
        return next((f"{target_id}-{name}" for name in chain if f"{target_id}-{name}" in ids), target_id)

    source = _REFERENCES.sub(lambda m: m[1] + " ".join(f"{owner}-{token}" if token in generic else token
                                                       for token in m[2].split(" ")) + m[3], source)
    source = re.sub(r'(\shref="#)([^"]+)"', lambda m: f'{m[1]}{owner}-{m[2]}"' if m[2] in generic else m[0], source)
    targets = player["targets"]
    if len(targets) == 1:
        anchors = {}
        for step in GENERIC_STEPS:
            anchors.setdefault(own_step(targets[0], chains[step]), []).append(step)
        for destination, steps in anchors.items():
            opening = re.search(rf'<(section|div|article|aside)\b[^>]*\sid="{re.escape(destination)}"[^>]*>', source)
            if not opening:
                raise ValueError(f"install.html: no section #{destination} for {', '.join(steps)}")
            spans = "".join(f'<span id="{step}" data-step-alias></span>' for step in steps)
            source = source[:opening.end()] + spans + source[opening.end():]
        return source
    choices = []
    for step in GENERIC_STEPS:
        links = []
        for target_id in targets:
            links.append(f'<a href="#{own_step(target_id, chains[step])}">{escape(config["targets"][target_id]["shortName"])}</a>')
        choices.append(f'<p class="callout step-choice" id="{step}" data-step-choice="{_attr(" ".join(chains[step]))}">'
                       f'Which {escape(player["shortName"])} do you have? Check internal storage with the card removed. '
                       f'{" · ".join(links)}</p>')
    picker = re.search(r'<nav\b[^>]*\sid="choose-player"[^>]*>.*?</nav>', source, re.S)
    if not picker:
        raise ValueError("install.html needs #choose-player for the storage-edition choices")
    return source[:picker.end()] + '\n  <div class="step-choices">' + "".join(choices) + "</div>" + source[picker.end():]
