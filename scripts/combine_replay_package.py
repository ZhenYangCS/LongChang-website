"""Package verified BINs, README and a standalone viewer; exclude framework source."""

import argparse
import hashlib
from pathlib import Path
import zipfile

from package_replays import README, VIEWER, member


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--source-sha256", required=True)
    parser.add_argument("--expected-sha256", required=True)
    args = parser.parse_args()
    if sha256(args.source) != args.source_sha256:
        raise ValueError("Source archive checksum mismatch")
    with zipfile.ZipFile(args.source) as source, zipfile.ZipFile(args.output, "x") as output:
        replays = [name for name in source.namelist() if name.endswith("/replay.bin")]
        if len(replays) != 540 or len(set(replays)) != 540:
            raise ValueError("Expected 540 distinct replay files")
        member(output, "LongChang-replays/README.md", README.read_bytes())
        member(output, "LongChang-replays/replay.py", VIEWER.read_bytes(), compress=True)
        for name in replays:
            member(output, name, source.read(name))
    if sha256(args.output) != args.expected_sha256:
        raise ValueError("Combined archive differs from the locally verified package")
    with zipfile.ZipFile(args.output) as output:
        if set(output.namelist()) != {"LongChang-replays/README.md", "LongChang-replays/replay.py", *replays} or len(output.namelist()) != 542:
            raise ValueError("The data archive contains unexpected files")
    print(f"Verified combined archive: {args.output.stat().st_size} bytes; SHA-256 {args.expected_sha256}")


if __name__ == "__main__":
    main()
