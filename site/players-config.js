/*
 * Gnarlyr Players & Releases Manifest (Single Source of Truth)
 * ============================================================
 * Loaded by every public page before site.js (and parsed by Python/Node tests).
 * Keep the object assigned to globalThis.GNARLYR_PLAYERS_CONFIG strictly valid JSON
 * so tooling and tests can parse it directly without executing JavaScript.
 *
 * GitHub releases and pinned releases use the same per-target rules.
 * hardwareDownloads: false keeps emulator images off the install page.
 * stockInstallAlpha requires the matching update and first-install files on one alpha tag.
 * Keep these flags in sync with firmware/identity.json.
 *
 * RELEASE TRACKS
 * --------------
 * `tracks{}` is keyed by version line ("1.0", "1.1"). Each track has a channel
 * (stable, alpha, beta or rc), a label ("Stable" or "Preview"), the add-on ABI it
 * provides and its known-issues URL. A preview track can list its `highlights`
 * and describe an `upcoming` build before binaries publish. Each player lists its `tracks` and a `defaultTrack`. Each
 * target pins one release, or null, per track in `releases`.
 * site.js and tools/common.py derive the older `releaseTrack`,
 * `releases.stable`/`releases.prerelease` and `upcoming` fields from these.
 * To add a track, add it to `tracks{}`, to each player's `tracks`, and to each
 * of those players' target `releases`.
 *
 * FEATURES
 * --------
 * tools/site_features.py works out what each player gets from the firmware's board flags
 * and tools/site_guide.json.
 *
 * HUBS
 * ----
 * `routes.hub` is the player's page at /<slug>/, which tools/site_hub.py builds from
 * index.html: its releases, guides, features, buy box and themes.
 * When a slug changes, keep the old one in `previousSlugs` so existing links redirect.
 * `routes.hardware` is the canonical reference for the board. Editions share
 * the same guide, with an anchor per target where their hardware differs.
 *
 * RETAILERS
 * ---------
 * Each player's own listing is `players[].shop`. `retailers{}` holds every other
 * offer: other players in the comparison and the buying guide's accessory searches.
 * Pages name one with data-shop-for="<target>" or data-retailer="<id>", and
 * tools/publish_site.py writes the URL at build. Keep disclosures beside the links.
 *
 * HOW TO ADD A 4TH PLAYER
 * -----------------------
 * 1. Add its player entry to `players[]` with its `tracks` and `defaultTrack`, and
 *    target entry(ies) to `targets{}` below with `releases` keyed by track.
 * 2. Add its screen/topics coverage to `tools/site_guide.json`.
 * 3. Add a catalog card in `site/players.html`, `#<target>` sections in `install.html`
 *    and `recovery.html`, and player-scoped views using `data-player-view="<id>"` /
 *    `data-player-only="<id>"` / `data-guide-model="<id>"`.
 */
globalThis.GNARLYR_PLAYERS_CONFIG = {
  "schemaVersion": 1,
  "repository": "0xdoublesharp/gnarlyr",
  "releasesUrl": "https://github.com/0xdoublesharp/gnarlyr/releases",
  "githubApiReleasesUrl": "https://api.github.com/repos/0xdoublesharp/gnarlyr/releases?per_page=100",
  "alphaFeedback": {
    "url": "https://github.com/0xdoublesharp/gnarlyr/discussions/new?category=general",
    "message": "This Nightly alpha is experimental. Tell us what worked or went wrong. Include your model, internal storage size and firmware version from Settings → About."
  },
  "defaultPlayer": "echo",
  "sharedHardware": {
    "processor": "Rockchip RKnanoD",
    "cpu": "Dual Cortex-M3",
    "clock": "Up to 200 MHz",
    "bluetoothStock": "SBC",
    "usbDac": "Yes"
  },
  "tracks": {
    "1.0": {
      "channel": "stable",
      "label": "Stable",
      "addonAbi": null,
      "knownIssues": "https://github.com/0xdoublesharp/gnarlyr/blob/v1.0.2/firmware/docs/known-issues.md"
    },
    "1.1": {
      "channel": "alpha",
      "label": "Preview",
      "addonAbi": null,
      "knownIssues": "https://github.com/0xdoublesharp/gnarlyr/blob/v1.1.0-alpha.2/firmware/docs/known-issues.md",
      "highlights": "MixCDs, Books, WavPack, Sleeve, and animated themes",
      "upcoming": {
        "targetVersion": "1.1.0-alpha",
        "label": "Coming soon",
        "summary": "Downloads appear here when 1.1 is published."
      }
    }
  },
  "players": [
    {
      "id": "echo",
      "pitch": "Browse by cover and make mixtapes with Gnarlyr 1.0. Gnarlyr 1.1 adds MixCDs, Books, WavPack, Sleeve, and animated themes.",
      "slug": "snowsky-echo",
      "previousSlugs": ["echo"],
      "hardwareSummary": "Follow the signal through two DACs and an external amplifier. The 4 GB and 8 GB players use the same firmware.",
      "name": "Snowsky ECHO",
      "shortName": "ECHO",
      "galleryName": "ECHO",
      "subtitle": "Full-size player · 4 GB or 8 GB eMMC",
      "aliases": ["echo", "snowsky-echo", "gnrecho"],
      "defaultTarget": "echo",
      "targets": ["echo"],
      "screen": {
        "width": 480,
        "height": 222,
        "label": "480 × 222"
      },
      "dac": "Dual CS43198, mono",
      "controls": "Five buttons + Power",
      "hardware": {
        "body": "CNC aluminum-magnesium alloy",
        "dimensions": "85 × 55.5 × 14.3",
        "weight": "85 g",
        "panel": "2.39″ IPS",
        "controller": "ST7796S",
        "bus": "VOP 8080",
        "backlight": "25 kHz",
        "battery": "1,100 mAh",
        "runtime": "14 hours",
        "jacks": "3.5 mm + 4.4 mm balanced",
        "amp": "External",
        "se32": "≥120 mW",
        "bal32": "≥260 mW",
        "se300": "≥13 mW",
        "bal300": "≥54 mW",
        "seSnr": "≥127 dB",
        "balSnr": "≥131 dB",
        "remote": "Yes",
        "bluetooth": "SBC",
        "eq": "3-band hardware EQ",
        "dsd64": "DoP64",
        "wideband": "Yes",
        "displayDriver": "Hardware-assisted"
      },
      "status": "supported",
      "tracks": ["1.0", "1.1"],
      "defaultTrack": "1.0",
      "routes": {
        "hub": "/snowsky-echo/",
        "install": "install.html#echo",
        "docs": "/snowsky-echo/docs.html",
        "hardware": "/snowsky-echo/hardware.html",
        "recovery": "recovery.html#echo",
        "themes": "/snowsky-echo/themes.html#gallery"
      },
      "media": {
        "hero": "assets/screens/now-playing-cassette.png",
        "width": 480,
        "height": 222,
        "alt": "Now Playing as a cassette on Snowsky ECHO"
      },
      "shop": {
        "target": "echo",
        "url": "https://www.amazon.com/dp/B0GK61Y1FD?tag=gnarlyr-20",
        "label": "Shop ECHO on Amazon"
      },
      "stockReturnRoute": "install.html#return-to-stock"
    },
    {
      "id": "echo-mini",
      "pitch": "Flip a virtual cassette and browse album art on either ECHO MINI. Choose the 512 MB or 8 GB build to match your player.",
      "slug": "snowsky-echo-mini",
      "previousSlugs": ["echo-mini"],
      "hardwareSummary": "Compare the two storage editions, identify the right firmware, and see how each handles charging during USB audio.",
      "name": "Snowsky ECHO MINI",
      "shortName": "ECHO MINI",
      "galleryName": "ECHO MINI",
      "subtitle": "512 MB SD NAND & 8 GB eMMC models",
      "aliases": ["echo-mini", "snowsky-echo-mini", "mini", "echo-mini-512", "echo-mini-8gb", "gnrm512", "gnrm8gb"],
      "defaultTarget": "echo-mini-512",
      "targets": ["echo-mini-512", "echo-mini-8gb"],
      "screen": {
        "width": 320,
        "height": 170,
        "label": "320 × 170"
      },
      "dac": "Dual CS43131",
      "controls": "Five buttons + Power",
      "hardware": {
        "body": "Plastic",
        "dimensions": "80 × 54.5 × 14.5",
        "weight": "55 g",
        "panel": "1.99″ IPS",
        "controller": "ST7789",
        "bus": "8-bit GPIO",
        "backlight": "1.92 kHz",
        "battery": "1,100 mAh",
        "runtime": "15 hours",
        "jacks": "3.5 mm + 4.4 mm balanced",
        "amp": "Integrated in DACs",
        "se32": "≥100 mW",
        "bal32": "≥250 mW",
        "se300": "≥10 mW",
        "bal300": "≥43 mW",
        "seSnr": "≥127 dB",
        "balSnr": "≥131 dB",
        "remote": "No",
        "bluetooth": "SBC",
        "eq": "Software EQ",
        "dsd64": "88.2 kHz PCM",
        "wideband": "No",
        "displayDriver": "CPU-driven"
      },
      "status": "preview-ready",
      "tracks": ["1.1"],
      "defaultTrack": "1.1",
      "routes": {
        "hub": "/snowsky-echo-mini/",
        "install": "install.html#echo-mini-512",
        "docs": "/snowsky-echo-mini/docs.html",
        "hardware": "/snowsky-echo-mini/hardware.html",
        "recovery": "recovery.html#echo-mini-512",
        "themes": "/snowsky-echo-mini/themes.html#gallery"
      },
      "media": {
        "hero": "assets/screens/echo-mini/now-playing-cassette.png",
        "width": 320,
        "height": 170,
        "alt": "Now Playing as a cassette on Snowsky ECHO MINI"
      },
      "shop": {
        "target": "echo-mini-8gb",
        "url": "https://www.amazon.com/dp/B0FCRML8L5?tag=gnarlyr-20",
        "label": "View ECHO MINI 8 GB on Amazon"
      },
      "stockReturnRoute": "install.html#echo-mini-512"
    },
    {
      "id": "fosi-neo",
      "pitch": "Spin through your library with the wheel, read a book, and burn a MixCD with Gnarlyr 1.1.",
      "slug": "fosi-dap-neo",
      "previousSlugs": ["fosi-neo"],
      "hardwareSummary": "Explore the click wheel, portrait display, stereo DAC, and internal flash. Check measured transfer speeds against Fosi firmware.",
      "name": "Fosi Audio DAP Neo",
      "shortName": "DAP Neo",
      "galleryName": "Fosi Audio DAP Neo",
      "subtitle": "Front rotary wheel + side Vol+/− · 3.5 mm SE",
      "aliases": ["fosi-neo", "fosi_neo", "neo", "dap-neo", "fosi-dap-neo", "gnrneo"],
      "defaultTarget": "fosi-neo",
      "targets": ["fosi-neo"],
      "screen": {
        "width": 320,
        "height": 240,
        "label": "320 × 240"
      },
      "dac": "Single CS43198, stereo",
      "controls": "Wheel, Center, side volume and Power",
      "hardware": {
        "body": "CNC metal",
        "dimensions": "97 × 47 × 10.6",
        "weight": "≤75 g",
        "panel": "2″ TFT LCD",
        "controller": "ST7789V",
        "bus": "VOP 8080",
        "backlight": "25 kHz",
        "battery": "Not listed",
        "runtime": "12 hours",
        "jacks": "3.5 mm only",
        "amp": "External",
        "se32": "129 mW",
        "bal32": "No 4.4 mm jack",
        "se300": "Not listed",
        "bal300": "No 4.4 mm jack",
        "seSnr": "127 dB",
        "balSnr": "No 4.4 mm jack",
        "remote": "Yes",
        "bluetooth": "SBC",
        "eq": "3-band hardware EQ",
        "dsd64": "DoP64",
        "wideband": "Yes",
        "displayDriver": "Hardware-assisted"
      },
      "status": "preview-ready",
      "tracks": ["1.1"],
      "defaultTrack": "1.1",
      "routes": {
        "hub": "/fosi-dap-neo/",
        "install": "install.html#fosi-neo",
        "docs": "/fosi-dap-neo/docs.html",
        "hardware": "/fosi-dap-neo/hardware.html",
        "recovery": "recovery.html#fosi-neo",
        "themes": "/fosi-dap-neo/themes.html#gallery"
      },
      "media": {
        "hero": "assets/screens/fosi-neo/now-playing-full.png",
        "width": 240,
        "height": 320,
        "alt": "Now Playing with the full album cover on Fosi Audio DAP Neo"
      },
      "shop": {
        "target": "fosi-neo",
        "url": "https://www.amazon.com/dp/B0HHD6NKCF?tag=gnarlyr-20",
        "label": "Shop DAP Neo on Amazon"
      },
      "stockReturnRoute": "install.html#fosi-neo-return-to-stock"
    }
  ],
  "retailers": {
    "echo-nano": {"name": "Snowsky ECHO Nano", "url": "https://www.amazon.com/dp/B0H2P1MFF5?tag=gnarlyr-20"},
    "hiby-r1": {"name": "HiBy R1", "url": "https://www.amazon.com/dp/B0DKTBW4NQ?tag=gnarlyr-20"},
    "shanling-q2": {"name": "Shanling Q2", "url": "https://www.amazon.com/dp/B0HCC3HNGX?tag=gnarlyr-20"},
    "hidizs-ap30": {"name": "Hidizs AP30 Music Boy", "url": "https://www.amazon.com/dp/B0H6P5HWQC?tag=gnarlyr-20"},
    "snowsky-disc": {"name": "Snowsky DISC", "url": "https://www.amazon.com/dp/B0GHNTDBR9?tag=gnarlyr-20"},
    "innioasis-y1": {"name": "Innioasis Y1, 64 GB", "url": "https://www.amazon.com/dp/B0GX9H3CPJ?tag=gnarlyr-20"},
    "surfans-f20": {"name": "Surfans F20", "url": "https://www.amazon.com/dp/B07VWK4FP3?tag=gnarlyr-20"},
    "shanling-m0-pura": {"name": "Shanling M0 Pura", "url": "https://www.amazon.com/dp/B0GYSDP7KT?tag=gnarlyr-20"},
    "microsd": {"name": "microSD cards", "url": "https://www.amazon.com/s?k=microSDXC+card&tag=gnarlyr-20"},
    "headphones": {"name": "Wired headphones", "url": "https://www.amazon.com/s?k=3.5mm+wired+headphones&tag=gnarlyr-20"},
    "echo-case": {"name": "ECHO cases", "url": "https://www.amazon.com/s?k=Snowsky+ECHO+case&tag=gnarlyr-20"}
  },
  "targets": {
    "echo": {
      "id": "echo",
      "player": "echo",
      "name": "Snowsky ECHO",
      "shortName": "ECHO",
      "aliases": ["echo", "gnrecho"],
      "storage": "4 GB or 8 GB eMMC",
      "build": "One build for 4 GB and 8 GB",
      "volumeLabel": "Gnarlyr",
      "stockVolumeLabel": "ECHO",
      "stockReturnRoute": "install.html#return-to-stock",
      "updateFiles": ["ECHOECHO.img", "GNARLYR.IMG", "GNRECHO.IMG"],
      "primaryAsset": "ECHOECHO.img",
      "stockInstallFile": "ECHOECHO.img",
      "stockInstallVerified": true,
      "checksumFile": "SHA256SUMS",
      "assetPatterns": [
        "^ECHOECHO\\.img$",
        "^GNRECHO\\.IMG$",
        "^GNARLYR\\.IMG$"
      ],
      "stockAssetPatterns": [
        "^ECHOECHO\\.img$"
      ],
      "releases": {
        "1.0": {
          "tag": "v1.0.2",
          "channel": "stable",
          "assetName": "ECHOECHO.img",
          "stockInstallAssetName": "ECHOECHO.img",
          "checksumName": "SHA256SUMS",
          "sha256": "a843c3ab2a52af86eb13537ccb3de23e085c8fda646545521654f2bcdaeb6b74"
        },
        "1.1": {
          "tag": "v1.1.0-alpha.2",
          "channel": "alpha",
          "assetName": "ECHOECHO.img",
          "stockInstallAssetName": "ECHOECHO.img",
          "checksumName": "SHA256SUMS",
          "sha256": "b33605590c8857c5f06fb18ea59f9d0d7daf4d51d35b4dfc3b5302de6a183985",
          "languagePacks": [
            "ar",
            "he",
            "id",
            "it",
            "ko",
            "nl",
            "pl",
            "ru",
            "sw",
            "th",
            "tr",
            "uk",
            "vi",
            "zh-TW"
          ]
        }
      }
    },
    "echo-mini-512": {
      "id": "echo-mini-512",
      "player": "echo-mini",
      "name": "Snowsky ECHO MINI (512 MB)",
      "shortName": "ECHO MINI 512 MB",
      "aliases": ["echo-mini-512", "gnrm512", "miniv898"],
      "storage": "512 MB SD NAND",
      "build": "512 MB only",
      "volumeLabel": "GNR MINI512",
      "stockVolumeLabel": "ECHO MINI",
      "stockReturnRoute": "recovery.html#echo-mini-512",
      "updateFiles": ["GNRM512.IMG", "GNRECHOMINI-512.IMG", "GNRECHOMINI.IMG"],
      "primaryAsset": "GNRM512.IMG",
      "stockInstallFile": "MINIV898.IMG",
      "stockInstallVerified": true,
      "checksumFile": "SHA256SUMS",
      "assetPatterns": [
        "^GNRM512\\.IMG$",
        "^GNRECHOMINI[-_]?512\\.IMG$",
        "^GNRECHOMINI\\.IMG$"
      ],
      "stockAssetPatterns": [
        "^MINIV898\\.IMG$"
      ],
      "releases": {
        "1.1": {
          "tag": "v1.1.0-alpha.2",
          "channel": "alpha",
          "assetName": "GNRM512.IMG",
          "stockInstallAssetName": "MINIV898.IMG",
          "checksumName": "SHA256SUMS",
          "sha256": "821571af38a0c03090ba9dcaf8651cb6e4e282eb83d1bb64b05ac2adc928c7ea"
        }
      }
    },
    "echo-mini-8gb": {
      "id": "echo-mini-8gb",
      "player": "echo-mini",
      "name": "Snowsky ECHO MINI (8 GB)",
      "shortName": "ECHO MINI 8 GB",
      "aliases": ["echo-mini-8gb", "gnrm8gb", "hifiec89"],
      "storage": "8 GB eMMC",
      "build": "8 GB only",
      "volumeLabel": "GNR MINI8G",
      "stockVolumeLabel": "ECHO MINI",
      "stockReturnRoute": "recovery.html#echo-mini-8gb",
      "updateFiles": ["GNRM8GB.IMG", "GNRECHOMINI-8GB.IMG"],
      "primaryAsset": "GNRM8GB.IMG",
      "alphaOnly": true,
      "stockInstallFile": "HIFIEC89.IMG",
      "stockInstallAlpha": true,
      "stockInstallVerified": false,
      "checksumFile": "SHA256SUMS",
      "assetPatterns": [
        "^GNRM8GB\\.IMG$",
        "^GNRECHOMINI[-_]?8GB\\.IMG$"
      ],
      "stockAssetPatterns": ["^HIFIEC89\\.IMG$"],
      "releases": {
        "1.1": {
          "tag": "v1.1.0-alpha.2",
          "channel": "alpha",
          "assetName": "GNRM8GB.IMG",
          "stockInstallAssetName": "HIFIEC89.IMG",
          "checksumName": "SHA256SUMS",
          "sha256": "85a385bb8d42009a2c87aa46c00cb2e4e154d33b01cea5ad7e9e066311f2ecdb"
        }
      }
    },
    "fosi-neo": {
      "id": "fosi-neo",
      "player": "fosi-neo",
      "name": "Fosi Audio DAP Neo",
      "shortName": "DAP Neo",
      "aliases": ["fosi-neo", "fosi_neo", "neo", "dap-neo", "fosi-dap-neo", "gnrneo", "dp3_v598"],
      "storage": "240 MB internal",
      "build": "DAP Neo only",
      "volumeLabel": "GNR NEO",
      "stockVolumeLabel": "DAP Sys",
      "stockReturnRoute": "install.html#fosi-neo-return-to-stock",
      "updateFiles": ["GNRNEO.IMG"],
      "primaryAsset": "GNRNEO.IMG",
      "stockInstallFile": "DP3_V598.IMG",
      "stockInstallAlpha": true,
      "stockInstallVerified": false,
      "checksumFile": "SHA256SUMS",
      "assetPatterns": [
        "^GNRNEO\\.IMG$"
      ],
      "stockAssetPatterns": [
        "^DP3_V598\\.IMG$"
      ],
      "releases": {
        "1.1": {
          "tag": "v1.1.0-alpha.2",
          "channel": "alpha",
          "assetName": "GNRNEO.IMG",
          "stockInstallAssetName": "DP3_V598.IMG",
          "checksumName": "SHA256SUMS",
          "sha256": "a30d5bfa9bf91a3bbb29a3f3c13b6432610df5f06616075079fd08795afd69e1"
        }
      }
    }
  }
};
