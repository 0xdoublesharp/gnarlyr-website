#!/usr/bin/env python3
"""Pack one checked preview and rehearse the host's readback and atomic switch."""
import argparse
from pathlib import Path
import tempfile

from site_release import pack, receive, reviewed_files


def prepare(directory, identity, output):
    with output.open("xb") as stream:
        pack(directory, identity, stream)
    with tempfile.TemporaryDirectory() as staging, output.open("rb") as stream:
        root = Path(staging)
        receive(root, "publish " + identity, stream)
        reviewed_files(root / "current", identity)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("identity")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    prepare(args.directory, args.identity, args.output)
