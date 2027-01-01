from contextlib import redirect_stdout
import fcntl
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import site_release as site
from prepare_delivery import prepare


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name) / "frontend"
        self.preview = self.root.parent / "preview"
        self.files = {name: b"data" for name in site.REQUIRED}
        self.files["assets/icons/drive.png"] = bytes(range(256))
        for name, data in self.files.items():
            target = self.preview / name
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_bytes(data)
        self.identity = site.release_id(self.files)
        self.command = "publish " + self.identity
        stream = io.BytesIO()
        site.pack(self.preview, self.identity, stream)
        self.payload = stream.getvalue()
        self.enterContext(redirect_stdout(io.StringIO()))

    def receive(self, data):
        site.receive(self.root, self.command, io.BytesIO(data))

    def test_transfer_and_repeat_are_identical(self):
        bundle = self.root.parent / "site.bundle"
        prepare(self.preview, self.identity, bundle)
        self.receive(bundle.read_bytes())
        self.receive(self.payload)
        current = self.root / "current"
        self.assertEqual(current.readlink(), Path("releases") / self.identity)
        self.assertEqual(site.reviewed_files(current, self.identity), self.files)

    def test_malformed_or_unreviewed_release_does_not_replace_current(self):
        self.receive(self.payload)
        current = self.root / "current"
        before = current.lstat().st_ino
        with self.assertRaises(ValueError):
            site.receive(self.root, self.command + " extra", io.BytesIO(self.payload))
        for bad in [b"", self.payload[:-7], self.payload * 2, self.payload.replace(b"ZGF0YQ==", b"YWJj"),
                    self.payload.replace(b"assets/", b"../"), self.payload.replace(b"assets/", b"/"),
                    self.payload.replace(b"assets/", b"deploy/"), self.payload.replace(b"assets/", b".hidden/")]:
            with self.assertRaises(ValueError):
                self.receive(bad)
        with patch.object(site, "MAX_WIRE_BYTES", len(self.payload) - 1), self.assertRaises(ValueError):
            self.receive(self.payload)
        self.assertEqual(before, current.lstat().st_ino)

    def test_conflict_and_active_lock_are_preserved(self):
        self.receive(self.payload)
        with (self.root / ".publish.lock").open("a") as lock, self.assertRaises(BlockingIOError):
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.receive(self.payload)
        page = self.root / "current/index.html"
        page.write_bytes(b"changed")
        with self.assertRaisesRegex(SystemExit, "differs"):
            self.receive(self.payload)
        self.assertEqual(page.read_bytes(), b"changed")
