# Gnarlyr website

[Gnarlyr.com](https://gnarlyr.com) includes the player guides, downloads, Theme Studio, Theme Gallery and language pack builder. This repository owns the site, its tests, and publication to DoublePaaS. [Firmware](https://github.com/0xdoublesharp/gnarlyr) owns the simulator, player identity, example themes, fonts, language sources and GitHub releases.

## Build and check

Use a trusted firmware checkout with Git history and tags. The builder runs its Python tools and builds its simulator. For 1.1, use the revision in `tools/firmware-revision` or a compatible newer checkout. Before that revision is public, point `SITE_SOURCE_ROOT` at the local release candidate. Set up the [firmware prerequisites](https://github.com/0xdoublesharp/gnarlyr#building-the-firmware), mount Scratch and install Node.js 24, FFmpeg and librsvg.

Run from this repository. Set `SITE_SOURCE_ROOT` for a separate worktree. Otherwise the tools use `.local/firmware` if present, then `../gnarlyr`.

```sh
export SITE_SOURCE_ROOT="$(cd ../gnarlyr && pwd)"
git -C "$SITE_SOURCE_ROOT" fetch --tags origin
(cd "$SITE_SOURCE_ROOT" && python3 tools/firmware.py setup)
python3 -B -m unittest discover -s tests
node --test tests/*.mjs
python3 -B tools/publish_site.py --check
```

The check captures each display, builds the search index and validates the public bundle without contacting the host. See the [site guide](site/README.md) for previews, screenshot recipes, translation corrections and affiliate links.

## Publish

Follow the [deployment runbook](docs/deployment.md). The Website workflow can publish from `feat/1.1` after the checks pass. Set `publish=true` for delivery or leave it off to rehearse. The owner can also publish a reviewed preview manually. The public repository requires no hosting credentials. Gnarlyr Deck and Theme Studio use the [published catalog](https://gnarlyr.com/themes-catalog.json) so previews, packs and listings ship together. Studio can fall back to the [repository copy](site/themes-catalog.json). Verify pack URLs and checksums before publication.

The website workflow checks source files and catalog previews on every push and pull request. The full workflow also runs both test suites and builds the website against the pinned firmware revision once it is public. Run it manually after publishing that firmware commit. Update the pin when adopting new firmware inputs. Firmware release CI pins its own website revision and supplies the exact firmware checkout for the offline tour.
