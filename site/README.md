# Gnarlyr.com Static Site

Source lives in `site/`; `tools/publish_site.py` validates, builds player-specific routes (`/snowsky-echo/`, `/snowsky-echo-mini/`, `/fosi-dap-neo/`), and exports the static tree. Player specs and release asset patterns have one source of truth in `site/players-config.js`.

The header and footer live once in `site/partials.html`. Pages keep `<!-- site-header -->` and `<!-- site-footer -->` where they go; the build fills them in, marks the current page, and fails if a page lacks either. Their text uses homepage translation IDs, so edits need `site/i18n` updates.

## Commands
- Validate site, links, anchors, and generated player paths: `python3 tools/publish_site.py --check`
- Build local preview: `python3 tools/publish_site.py --preview /Volumes/Scratch/gnarlyr/site-preview`
- Preview the stable release alongside upcoming alpha builds with downloads disabled for those builds using `python3 tools/publish_site.py --preview-alpha /Volumes/Scratch/gnarlyr/site-alpha`. Both commands require a new output directory.
- Every build captures all player displays using `tools/site_screenshots.json` and renders 1200 × 630 cards from `tools/site_social.json`. Install the simulator dependencies, FFmpeg and librsvg first.
- Add `--tour-output /Volumes/Scratch/SnowskyEcho/Gnarlyr-Player-Tour.html` to export the same interactive screen tour that ships with a firmware release.
- Sync the browser language catalog with `python3 -B "${SITE_SOURCE_ROOT:-../gnarlyr}/firmware/tools/lang_pack.py" --export-catalogue site/language-catalog.js`. Append `--check` to verify it.
- Deploy to DoublePaaS: follow [../docs/deployment.md](../docs/deployment.md).

## Player screenshots

Check the built preview for each player. Every build replaces the source images with captures from that player's simulator. Update the navigation steps in `tools/site_screenshots.json` when a firmware menu changes. Check the selected row and the caption together, since two different selections can share a screen title.

For animated scenes, `frames` selects the first frame and `animation_interval_ms` sets the time between samples. The website simulator records 12 seconds of continuous playback and saves the first frame as the reduced-motion image. Rebuild the simulator after changing `tools/site_simulator.cmake` before reusing it with `--no-build`.

## Hardware references

Use `/hardware.html` for the comparison and `/<player-slug>/hardware.html` for a specific board. The published paths are `/snowsky-echo/hardware.html`, `/snowsky-echo-mini/hardware.html`, and `/fosi-dap-neo/hardware.html`. Link to `#echo-mini-512` or `#echo-mini-8gb` for edition-specific details. The MINI editions share their display, audio hardware, and controls.

Keep specs, the hardware summary, and permanent links in `players-config.js`. Write board notes once in the matching `data-hardware-profile` block in `hardware.html`. The builder uses those sections in both the expandable overview and each standalone article. Add the short navigation labels to `tools/site_hardware.py`. The sitemap and Pagefind include the standalone pages. Shared tables and articles are indexed on the overview.

Link to a player's pages by path, such as `/fosi-dap-neo/firmware.html`. Link to a player’s tour at its hub, such as `/snowsky-echo-mini/#tour`. Use fragments for sections and query parameters for firmware tracks and comparison filters. Old `?player=` bookmarks open the corresponding player page. When renaming a player path, add the old slug to `previousSlugs` in `players-config.js` so the build generates redirects outside the sitemap and search index.

## Desktop app

Gnarlyr Deck is the name from 1.1. Use `deck.html` for new links. Keep `companion.html` as a redirect for existing links, including bookmarks to specific sections. Preserve the Companion name on 1.0 downloads, historic releases and upgrade instructions.

## Release downloads

Check the published firmware and desktop app assets against their respective `SHA256SUMS` before editing the download cards. Keep the stable cards when adding a preview. Update firmware pins in `players-config.js`, the language packs, and the matching changelog entries together.

For Gnarlyr Deck 1.1, link the Windows x64 installer, universal Mac DMG and Linux x86_64 AppImage from the same release. The universal DMG supports both Apple Silicon and Intel. Keep the separate arm64 DMG available for the Companion updater on Apple Silicon. Check the Windows, macOS and Linux instructions under `#desktop-install` against the packaged app before publishing. The install guides read the versions offered on `deck.html`.

Music fonts use the separate `fonts-v1` release. The fonts page shows a download only when GitHub lists the matching file. Verify the raw Core, regional and Complete packs, compressed Core, and `cjk.tbl` against the public release before announcing their availability.

## Translation corrections

Keep the published firmware assets intact. Put its original `firmware.json` and `language-catalog.json` in the same directory. Pass the complete reviewed translation for each changed language. Omitted strings fall back to English.

```sh
node tools/language_revision.mjs "$RELEASE_DIR" 2 /Volumes/Scratch/gnarlyr/build/languages pl.txt
```

Publish the output files under the generated tag (for example, `languages-v1.0.2-r2`) on the firmware repository as a separate GitHub release. Leave “Set as the latest release” off. Link the feedback issues in its notes. Revision 1 belongs to the original firmware release. Each language uses its highest published revision for that exact firmware tag.

## External Ops & Copy Boundaries
- Follow [https://github.com/0xdoublesharp/gnarlyr/blob/main/docs/brand-voice.md](https://github.com/0xdoublesharp/gnarlyr/blob/main/docs/brand-voice.md) for all site prose.
- Purchase links (Amazon, Awin, AliExpress) must remain clearly labeled as optional external store links and never block firmware download/install flows.
- Retailer URLs and the affiliate tag live only in `players-config.js`: a player's own listing in `players[].shop` (`data-shop-for="<target>"`) and every other offer in `retailers{}` (`data-retailer="<id>"`). The build writes the links; `tests/test_site_players.py` rejects a URL or tag typed anywhere else.
- Analytics (`site/analytics.js`) uses privacy-preserving aggregate counters configured in [../docs/deployment.md](../docs/deployment.md); do not add third-party ad trackers.
- Screenshot album artwork uses cleared demo assets under `site/assets/artwork/` so published PNGs stay redistributable.
