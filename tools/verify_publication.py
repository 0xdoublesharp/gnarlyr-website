#!/usr/bin/env python3
"""Check the active origin and public site against the exported release."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import ipaddress
import os
from pathlib import Path
import re
import subprocess
import time

SITE = "https://gnarlyr.com"
SECONDARY = "https://gnarlyr.apps.doublesharp.com"
ROUTES = """
/ /firmware.html /changelog.html /docs.html /hardware.html /recovery.html /install.html
/build.html /languages.html /fonts.html /fonts/ /deck.html /companion.html /comparison.html
/comparison.js /themes.html /styles.css /site.js /analytics.js /favicon.svg /robots.txt
/sitemap.xml /language-catalog.js /language-packs.js /players-config.js /pagefind/pagefind-entry.json
/healthz /es/ /de/ /ja/ /fr/ /pt/ /zh/
""".split()
MISSING = "/README.md /deploy/compose.yaml /i18n/locales.json /i18n/es.json /es/docs.html /ru/ /missing-publication-probe".split()
BEACON = re.compile(rb'<script\b[^>]*\ssrc="https://static\.cloudflareinsights\.com/beacon\.min\.js(?:/[^"]*)?"[^>]*></script>')


def matches(expected, actual, edge_html):
    if actual == expected:
        return True
    beacon = BEACON.search(actual) if edge_html else None
    if not beacon:
        return False
    before, after = actual[:beacon.start()], actual[beacon.end():]
    return before + after == expected or (after.startswith(b"\n") and before + after[1:] == expected)


def check(host, route, expected, origin=None):
    # Leave TLS verification enabled and keep curl diagnostics (including the origin address) private.
    args = ["curl", "-q", "--silent", "--compressed", "--connect-timeout", "4", "--max-time", "12",
            "--noproxy", "*", "--write-out", "\n%{http_code} %{redirect_url}"]
    if origin:
        args.extend(["--resolve", f"gnarlyr.com:443:{origin}"])
    for delay in (0, 2, 5):
        if delay:
            time.sleep(delay)
        response = subprocess.run([*args, host + route], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        if response.returncode:
            problem = f"curl exit {response.returncode}"
            continue
        body, _, info = response.stdout.rpartition(b"\n")
        status, _, redirect = info.partition(b" ")
        problem = f"unexpected HTTP {int(status)}" if status.isdigit() and len(status) == 3 else "invalid response"
        if host == "https://www.gnarlyr.com":
            if status in (b"301", b"302", b"307", b"308") and redirect == (SITE + route).encode():
                return
        elif expected is None:
            if status == b"404":
                return
        elif status == b"200":
            html = route.endswith(("/", ".html")) or route == "/healthz"
            if matches(expected, body, not origin and html):
                return
            problem = "different content"
    target = "origin" if origin else host
    raise SystemExit(f"Publication check failed for {target}{route} ({problem})")


def verify(directory, origin):
    files = {}
    for route in ROUTES:
        name = "/" if route == "/healthz" else route
        if name.endswith("/"):
            name += "index.html"
        files[route] = (directory / name[1:]).read_bytes()
    if b"location.replace('/deck.html' + location.search + location.hash)" not in files["/companion.html"]:
        raise SystemExit("Companion must forward the query and fragment to Deck")
    if b'http-equiv="refresh" content="0;url=/fonts.html"' not in files["/fonts/"]:
        raise SystemExit("The short fonts URL must forward to /fonts.html")

    def verify_route(route):
        for address in (origin, None):
            check(SITE, route, files.get(route), address)

    verify_route("/")
    check(SECONDARY, "/", files["/"])
    check("https://www.gnarlyr.com", "/deck.html", None)
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(verify_route, ROUTES[1:] + MISSING))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    try:
        address = ipaddress.ip_address(os.environ.get("ORIGIN_IP", ""))
    except ValueError:
        parser.error("ORIGIN_IP must contain the production origin address")
    verify(args.directory, f"[{address}]" if address.version == 6 else str(address))
    print(f"Verified {len(ROUTES)} routes and {len(MISSING)} expected 404s on the origin and public site, "
          "plus www and the secondary host.")
