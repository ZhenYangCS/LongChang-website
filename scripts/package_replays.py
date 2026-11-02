"""Package the 540 published runs for a Release, preserving recorded state bytes."""

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import zipfile

SITE = Path(__file__).resolve().parents[1]
ROOT = SITE.parent
BASE = ROOT / "runs/main-15-20260930-022640-2180080"
SOURCE = ROOT / "ACL/non_submission/materials/results/sources/gpt_6_1_sol_episodes.csv"
README = SITE / "downloads/replays/README.md"
CODE = SITE / "downloads/longchang-source.zip"
SENSITIVE = {
    "apikey", "accesstoken", "refreshtoken", "authorization", "password",
    "clientsecret", "secretkey", "privatekey", "cookie", "setcookie",
    "baseurl", "apibase", "apiendpoint",
}
PRIVATE_TEXT = re.compile(
    r"/(?:root|home|Users|tmp|mnt|workspace)/|"
    r"(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{16,}|"
    r"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|"
    r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|"
    r"Bearer\s+[A-Za-z0-9._~+/-]{12,}", re.I,
)


def validate_public_metadata(value, *, api=False):
    if isinstance(value, dict):
        for key, item in value.items():
            name = re.sub(r"[^a-z0-9]", "", key.lower())
            if (name in SENSITIVE or (api and name in {"base", "key"})) and item:
                raise ValueError("Nonempty private configuration field in release metadata")
            validate_public_metadata(key)
            validate_public_metadata(item, api=name == "api")
    elif isinstance(value, list):
        for item in value:
            validate_public_metadata(item)
    elif isinstance(value, str) and PRIVATE_TEXT.search(value):
        raise ValueError("Private path or credential pattern in release metadata")


def member(archive, name, payload, *, compress=False):
    info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    info.compress_type = zipfile.ZIP_DEFLATED if compress else zipfile.ZIP_STORED
    archive.writestr(info, payload)


def release_replay(payload, expected_id):
    with zipfile.ZipFile(io.BytesIO(payload)) as original:
        names = original.namelist()
        if len(names) != len(set(names)) or any(
            name != "record.json" and not re.fullmatch(r"states/\d{6}\.bin", name)
            for name in names
        ) or original.comment:
            raise ValueError("Unexpected replay archive contents")
        envelope = json.loads(original.read("record.json"))
        record = envelope["record"]
        if record["episode_id"] != expected_id or record["tell"] != "T0":
            raise ValueError("Replay does not match the published experiment")
        removed = "source" in record.get("report_retry", {})
        if removed:
            record["report_retry"].pop("source")
        validate_public_metadata(envelope)
        if not removed:
            return payload, False
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w") as cleaned:
            for entry in original.infolist():
                content = (
                    json.dumps(envelope, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode()
                    if entry.filename == "record.json" else original.read(entry.filename)
                )
                cleaned.writestr(entry, content)
        result = output.getvalue()
        with zipfile.ZipFile(io.BytesIO(result)) as cleaned:
            for name in names:
                if name != "record.json" and original.read(name) != cleaned.read(name):
                    raise ValueError("Sanitization changed a simulation state block")
        return result, True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="New ZIP outside the static website")
    args = parser.parse_args()
    output = args.output.resolve()
    if output.is_relative_to(SITE.resolve()):
        parser.error("Store the large archive outside the GitHub Pages directory")
    if output.exists():
        parser.error("Choose a new output path")
    rows = list(csv.DictReader(SOURCE.open()))
    if len(rows) != 540 or len({r["episode_id"] for r in rows}) != 540:
        raise ValueError("Expected 540 distinct published runs")
    output.parent.mkdir(parents=True, exist_ok=True)
    cleaned_count = 0
    checks = []
    with zipfile.ZipFile(CODE) as source_bundle:
        code_files = {}
        for name in source_bundle.namelist():
            if name == "LongChang/README.md" or name.endswith("/"):
                continue
            relative = Path(name).relative_to("LongChang")
            if ".." in relative.parts:
                raise ValueError("Unexpected source archive path")
            payload = source_bundle.read(name)
            if PRIVATE_TEXT.search(payload.decode("utf-8")):
                raise ValueError("Private path or credential pattern in playback code")
            code_files[f"LongChang-replays/{relative.as_posix()}"] = payload
    if not {"LongChang-replays/replay.py", "LongChang-replays/requirements.txt"}.issubset(code_files):
        raise ValueError("Playback code or dependencies are missing")
    with zipfile.ZipFile(output, "x") as bundle:
        member(bundle, "LongChang-replays/README.md", README.read_bytes())
        for name, payload in sorted(code_files.items()):
            member(bundle, name, payload, compress=True)
        for index, row in enumerate(rows, 1):
            scene = BASE / row["scene"]
            models = {p.name.lower(): p for p in scene.iterdir() if p.is_dir()}
            source = models[row["model"].lower()] / f"r{row['repeat']}/T0/replay.bin"
            payload = source.read_bytes()
            before = hashlib.sha256(payload).hexdigest()
            public, cleaned = release_replay(payload, row["episode_id"])
            cleaned_count += cleaned
            name = f"LongChang-replays/{row['scene']}/{row['model'].lower()}/r{row['repeat']}/replay.bin"
            member(bundle, name, public)
            if hashlib.sha256(source.read_bytes()).hexdigest() != before:
                raise ValueError("A source replay changed while being packaged")
            checks.append({"path": name, "episode_id": row["episode_id"],
                           "source_sha256": before, "release_sha256": hashlib.sha256(public).hexdigest(),
                           "removed_report_retry_source": cleaned})
            if index % 100 == 0 or index == len(rows):
                print(f"Packaged {index}/540", flush=True)
    with zipfile.ZipFile(output) as bundle:
        if len(bundle.namelist()) != 541 + len(code_files) or len(set(bundle.namelist())) != len(bundle.namelist()) or bundle.testzip() is not None:
            raise ValueError("Release archive verification failed")
    audit = output.with_suffix(".audit.json")
    audit.write_text(json.dumps({"runs": checks, "sanitized": cleaned_count}, indent=2) + "\n")
    print(f"Ready: {output.name}; {output.stat().st_size} bytes; sanitized {cleaned_count} source paths.")


if __name__ == "__main__":
    main()
