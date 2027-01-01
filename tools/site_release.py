"""Content identity and atomic activation shared by both site delivery paths.

This file also runs standalone on the static host. Only use the standard library.
"""
import base64
import fcntl
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import uuid


def release_id(files):
    identity = [[name, hashlib.sha256(data).hexdigest()] for name, data in sorted(files.items())]
    return hashlib.sha256(json.dumps(identity, separators=(",", ":")).encode()).hexdigest()


def reviewed_files(preview, release):
    """The files of a --preview directory, only if they are still the ones that were reviewed."""
    if not preview.is_dir():
        raise ValueError(f"No preview at {preview}")
    paths = [path for path in sorted(preview.rglob("*")) if path.is_symlink() or not path.is_dir()]
    if links := [path for path in paths if path.is_symlink()]:
        raise ValueError(f"Refusing symlink: {links[0]}")
    files = {path.relative_to(preview).as_posix(): path.read_bytes() for path in paths}
    if release_id(files) != release:
        raise ValueError("The preview changed since its release ID was printed; build and review it again")
    if any(b"data-local-preview" in data for name, data in files.items() if name.endswith(".html")):
        raise ValueError("A --preview-alpha build shows unpublished downloads and can't be published")
    return files


def activate(root, identity, files):
    if release_id(files) != identity:
        raise ValueError("Release does not match the verified site")
    root.mkdir(parents=True, exist_ok=True, mode=0o755)
    releases = root / 'releases'
    releases.mkdir(exist_ok=True, mode=0o755)
    if root.is_symlink() or releases.is_symlink():
        raise ValueError("Unexpected publication directory")
    with (root / '.publish.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        release = releases / identity
        if release.exists() or release.is_symlink():
            if release.is_symlink() or not release.is_dir():
                raise SystemExit('Existing release is not a directory')
            existing = {p.relative_to(release).as_posix(): p for p in release.rglob('*') if p.is_symlink() or not p.is_dir()}
            if set(existing) != set(files) or any(p.is_symlink() or p.read_bytes() != files[name] for name, p in existing.items()):
                raise SystemExit('Existing release differs; preserved without activation')
        else:
            stage = releases / ('.incoming-' + uuid.uuid4().hex)
            stage.mkdir(mode=0o755)
            try:
                for name, data in files.items():
                    path = stage / name
                    path.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
                    with path.open('xb') as output:
                        output.write(data)
                        output.flush()
                        os.fsync(output.fileno())
                    path.chmod(0o644)
                    if path.read_bytes() != data:
                        raise SystemExit('Publication readback differs')
                os.rename(stage, release)
            finally:
                if stage.exists():
                    shutil.rmtree(stage)
        current = root / 'current'
        if current.exists() and not current.is_symlink():
            raise SystemExit('Current is not a symlink; preserved without activation')
        previous = os.readlink(current) if current.is_symlink() else None
        temporary = root / ('.current-' + uuid.uuid4().hex)
        try:
            temporary.symlink_to('releases/' + identity)
            os.replace(temporary, current)
        finally:
            temporary.unlink(missing_ok=True)
        print(json.dumps({'release': identity, 'previous': previous, 'files': len(files)}))


# One JSON record per file. The receiver accepts bytes only, with no archive
# metadata, links, shell commands, permissions or destination supplied by CI.
MAX_WIRE_BYTES = 128 * 1024 * 1024
MAX_FILES = 8000
REQUIRED = {"index.html", "players-config.js", "deck.html", "firmware.html", "pagefind/pagefind-entry.json"}


def pack(directory, identity, stream):
    files = reviewed_files(directory, identity)
    for name, content in sorted(files.items()):
        row = json.dumps([name, base64.b64encode(content).decode("ascii")])
        stream.write(row.encode("ascii") + b"\n")


def receive(root, command, stream):
    request = re.fullmatch(r"publish ([a-f0-9]{64})", command)
    if not request:
        raise ValueError("Expected publish and a release ID")
    remaining = MAX_WIRE_BYTES
    files = {}
    while line := stream.readline(remaining + 1):
        remaining -= len(line)
        if remaining < 0 or len(files) >= MAX_FILES:
            raise ValueError("Site bundle too large")
        row = json.loads(line)
        if not isinstance(row, list) or len(row) != 2 or not all(isinstance(s, str) for s in row):
            raise ValueError("Invalid file record")
        name, data = row
        path = PurePosixPath(name)
        if (not path.parts or path.is_absolute() or path.as_posix() != name
                or any(part.startswith(".") for part in path.parts)
                or path.parts[0] in {"deploy", "i18n", "README.md", "node_modules"}
                or not name.isprintable() or "\\" in name or name in files):
            raise ValueError("Invalid site file name")
        content = base64.b64decode(data, validate=True)
        if name.endswith(".html") and b"data-local-preview" in content:
            raise ValueError("Local previews cannot be published")
        files[name] = content
    if not REQUIRED <= files.keys():
        raise ValueError("Missing required site files")
    activate(root, request[1], files)
