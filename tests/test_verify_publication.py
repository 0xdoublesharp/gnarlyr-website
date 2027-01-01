from pathlib import Path
from subprocess import CompletedProcess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import verify_publication as publication


BEACON = b'<script defer src="https://static.cloudflareinsights.com/beacon.min.js/v123" data-cf-beacon="{}"></script>\n'


def response(body=b"", status=b"200 "):
    return CompletedProcess([], 0, body + b"\n" + status)


class PublicationChecks(unittest.TestCase):
    def test_origin_edge_redirects_and_missing_paths(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for route in publication.ROUTES:
                if route == "/healthz":
                    continue
                path = root / route[1:]
                if route.endswith("/"):
                    path /= "index.html"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(route.encode())
            (root / "companion.html").write_bytes(b"<script>location.replace('/deck.html' + location.search + location.hash);</script>")
            (root / "fonts/index.html").write_bytes(b'<meta http-equiv="refresh" content="0;url=/fonts.html">')
            with mock.patch.object(publication, "check") as check:
                publication.verify(root, "192.0.2.1")
            check.assert_any_call(publication.SITE, "/healthz", b"/", "192.0.2.1")
            check.assert_any_call(publication.SITE, "/es/", b"/es/", None)
            for address in ("192.0.2.1", None):
                for route in publication.MISSING:
                    check.assert_any_call(publication.SITE, route, None, address)
            check.assert_any_call(publication.SECONDARY, "/", b"/")
            check.assert_any_call("https://www.gnarlyr.com", "/deck.html", None)
            (root / "companion.html").write_text("location.replace('/deck.html')")
            with mock.patch.object(publication, "check"), self.assertRaisesRegex(SystemExit, "query and fragment"):
                publication.verify(root, "192.0.2.1")

    def test_beacon_exception_is_exact_and_only_for_edge_html(self):
        observed = b"site" + BEACON + b"</body>"
        self.assertTrue(publication.matches(b"site</body>", observed, True))
        self.assertFalse(publication.matches(b"site</body>", observed, False))
        self.assertFalse(publication.matches(b"site</body>", observed.replace(b"site", b"old"), True))
        self.assertFalse(publication.matches(b"site</body>", observed.replace(b".com/", b".com.example/"), True))

    @mock.patch.object(publication.time, "sleep")
    @mock.patch.object(publication.subprocess, "run")
    def test_bounded_retries_and_redacted_origin_failures(self, run, sleep):
        run.return_value = CompletedProcess([], 60, b"", b"certificate error 192.0.2.1")
        with self.assertRaises(SystemExit) as result:
            publication.check(publication.SITE, "/", b"home", "192.0.2.1")
        self.assertEqual(run.call_count, 3)
        self.assertIn("gnarlyr.com:443:192.0.2.1", run.call_args.args[0])
        self.assertNotIn("192.0.2.1", str(result.exception))
        run.side_effect = [response(b"stale"), response(b"home")]
        publication.check(publication.SITE, "/", b"home")
        run.side_effect = [response(status=b"404 "), response(status=b"308 https://gnarlyr.com/deck.html")]
        publication.check(publication.SITE, "/missing", None)
        publication.check("https://www.gnarlyr.com", "/deck.html", None)
