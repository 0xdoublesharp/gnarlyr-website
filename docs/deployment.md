# Gnarlyr website deployment

Publication and DoublePaaS runtime reference for `gnarlyr.com`. Firmware and Gnarlyr Deck publish separately on [GitHub Releases](https://github.com/0xdoublesharp/gnarlyr/releases) ([downloads.md](https://github.com/0xdoublesharp/gnarlyr/blob/main/docs/downloads.md)). The site build captures each display from the selected firmware checkout and regenerates the tour and social cards.

## Production

Resolve `gnarlyr.com` through the authenticated DoublePaaS resource search before a host change. Confirm the Gnarlyr project, production environment, DoublePaaS Production server, `gnarlyr.com` Compose Service and its web child. Use the current server address as `ORIGIN_IP` for direct origin checks. The canonical URL is https://gnarlyr.com and www redirects to it. The secondary validation URL is https://gnarlyr.apps.doublesharp.com.

`site/deploy/compose.yaml` defines a user-defined Compose Service (not Git-backed). Coolify's web child owns HTTPS routes; Traefik terminates TLS and forwards to internal port `8080`. The pinned nginx container runs as `101:101` with read-only root, dropped capabilities, `no-new-privileges`, 16 MiB tmpfs, 64 MiB RAM, and 0.25 CPU, mounting only frontend files and nginx config read-only.

## Analytics

Uses shared Umami at `https://umami.apps.doublesharp.com`, website **Gnarlyr** (`gnarlyr.com`, public ID `7776169d-25f5-4420-bed8-810b4fbacdc7`). Session recording stays disabled.

- `analytics.js` collects only on the canonical production HTTPS hostname and explicit published routes (English pages plus `/es/`, `/de/`, `/ja/`, `/fr/`, `/pt/`, `/zh/`). Query strings, fragments, validation hostnames, local previews, and unknown routes are excluded; DNT, GPC, and `umami.disabled` suppress collection.
- Tracked events: `retailer_click` (retailer, product, placement, offer such as `amazon-echo`), `download` (file, kind, platform, version, placement; theme packs add `theme`, `themeVersion`, `creator`, `host`; music fonts and `cjk.tbl` use kind `music-font` and version `fonts-v1`), `outbound_link`, `lightbox_open`, `language_switch`, `site_cta`, `theme_click`, `theme_remix`, `theme_preview_control`, `theme_search`, `studio_export`, and `theme_share`. Search text, local filenames, and `#p=` palette tokens are never collected.
- Run `node --test tests/test_site_analytics.mjs` before publishing, and confirm an HTTP 200 browser pageview after publication. Admin reporting uses `GET /api/websites/WEBSITE_ID/metrics?startAt=MS&endAt=MS&type=path` with platform encrypted credentials (`docs/umami.md`).

## Publish from GitHub Actions

For 1.1, choose **Website → Run workflow → feat/1.1**. Select **Publish the verified feat/1.1 site to gnarlyr.com** to deploy once all checks pass. From a trusted checkout, the equivalent command is

```sh
gh workflow run ci.yml --ref feat/1.1 -f publish=true
```

Omit the flag for a rehearsal. Pull requests, pushes and rehearsals cannot deploy through this workflow. Verify the public firmware and Deck downloads before changing their respective pins. Keep the tour label in the preview step aligned with the firmware tag.

The build exports the allowlisted preview, computes its release ID, rehearses activation on disposable storage and uploads the site for seven days. A separate hosted runner checks the downloaded content against that ID and checks the branch head before publishing. Overlapping publications queue behind the active one. If the branch advanced, start another run. After a failed post-publication check, check the active pointer and public responses before retrying. Use the recovery steps below if needed.

The `gnarlyr-production` environment must allow only the `feat/1.1` branch. The owner configures `SITE_DEPLOY_SSH_KEY`, `SITE_DEPLOY_KNOWN_HOSTS` and `SITE_DEPLOY_ORIGIN` there. Use the site's dedicated non-administrative account with a restricted, fixed command. It must run the reviewed `tools/site_release.py` receiver from a host-owned copy on the server with the fixed frontend root. Changes to the receiver require a separate owner update. The receiver accepts only a release ID and regular file data, checks the content identity, and shares the same publication lock, readback and atomic switch as the manual publisher. The production job verifies the origin and public routes. Keep all provisioning tools, keys and admin access outside this repository.

## Publish manually

Run from a reviewed, clean `gnarlyr-website` checkout. Follow the [setup instructions](../README.md) and set `SITE_SOURCE_ROOT` to the trusted firmware checkout for this publication. Confirm both commits and the stable and preview release links. Build a preview, look at it, then publish those files. Only the second command publishes. Keep the owner helper and all credentials outside both repositories.

```sh
preview=$(mktemp -d /Volumes/Scratch/SnowskyEcho/tmp/site-preview.XXXXXX)
PYTHONDONTWRITEBYTECODE=1 python3 tools/publish_site.py --preview "$preview/site"
PYTHONDONTWRITEBYTECODE=1 python3 tools/publish_site.py --publish-preview "$preview/site" --release RELEASE_ID
```

`RELEASE_ID` is what the first command printed. The second one stops if any file changed since. The preview can come from another machine. `publish_site.py` without a mode builds everything again and publishes it.

- `--preview`, `--check`, and a full publication build the Pagefind client-side search index (cached under Scratch) covering English pages and available from all homepages. `--check` prints the content SHA-256 release ID without contacting DoublePaaS.
- Set `ECHO_BUILD_TAG=<label>` (for example `ECHO_BUILD_TAG=alpha` for a prerelease, or unset/`ECHO_BUILD_TAG=` for a stable release) so the generated tour label matches the firmware release tag.
- Publication uses `~/Workspaces/DoublePaaS/scripts/admin.py` (in-memory sudo over SSH stdin; never prints credentials), includes only the `tools/publish_site.py` allowlist and public images under `site/assets/` (≤ 64 MiB), generates localized homepages from `site/i18n/` ([site/README.md](../site/README.md)), versions local CSS/JS/image URLs with SHA-256 prefixes, stages and reads back files, and atomically swaps `frontend/current` under `frontend/.publish.lock` without restarting nginx.
- Published theme packs keep their addresses, because Companion 1.0 and saved themes still download them. When a theme gets a new version, add the one it replaces to `tools/previous_packs.json`. The publisher rebuilds those packs from the firmware commit named there and checks each hash.
- Companion 1.0 reads the gallery catalog from the firmware repository. After publishing a changed `site/themes-catalog.json`, run `python3 tools/companion_catalog.py` and merge the updated copy into the firmware's `main` branch. Add `--check` to compare without writing.
- Open the preview with `python3 -m http.server --bind 127.0.0.1 --directory "$preview/site" 8765`.

Host layout under `/srv/hosted-data/gnarlyr/`:

```text
/srv/hosted-data/gnarlyr/
  frontend/current -> releases/CONTENT_SHA256
  frontend/releases/CONTENT_SHA256/
  frontend/.publish.lock
  runtime/nginx.conf
  ops/compose.yaml
```

Keep host `nginx.conf` aligned with `site/deploy/nginx.conf`. Runtime changes go through `double-paas` MCP and restart only this Service (never the shared proxy).

## Verify and recover

- **HTTP 200 & byte parity:** Verify HTTP 200 on `/`, `/firmware.html`, `/docs.html`, `/hardware.html`, `/recovery.html`, `/install.html`, `/build.html`, `/languages.html`, `/fonts.html`, `/fonts/` (redirects to `/fonts.html`), `/deck.html`, `/companion.html`, `/comparison.html`, `/comparison.js`, `/themes.html`, `/styles.css`, `/site.js`, `/analytics.js`, `/favicon.svg`, `/robots.txt`, `/sitemap.xml`, `/language-catalog.js`, `/language-packs.js`, `/pagefind/pagefind-entry.json`, `/healthz`, and `/es/`, `/de/`, `/ja/`, `/fr/`, `/pt/`, `/zh/`. Compare origin bytes against a fresh `--preview` from the same inputs (strip only Cloudflare's injected beacon when comparing edge HTML).
- Check that `/companion.html#get` forwards to `/deck.html#get` and preserves the query string.
- **HTTP 404:** Verify 404 for `/README.md`, `/deploy/compose.yaml`, `/i18n/locales.json`, `/i18n/es.json`, `/es/docs.html`, `/ru/`, and an unknown path.
- **Origin TLS:** Check directly with `curl --resolve "gnarlyr.com:443:${ORIGIN_IP}" https://gnarlyr.com/`.
- **Rollback & backups:** Acquire `frontend/.publish.lock` via the owner helper and atomically repoint `frontend/current` to a previous verified `releases/CONTENT_SHA256` directory (never edit existing releases). `/srv/hosted-data` is backed up every six hours via platform Restic.
