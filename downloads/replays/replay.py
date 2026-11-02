"""Replay recorded MuJoCo states. Requires only mujoco and numpy."""

import argparse
import json
from pathlib import Path
import threading
import time
import zipfile

import mujoco
import numpy as np


class Recording:
    def __init__(self, path):
        self.archive = zipfile.ZipFile(path)
        try:
            payload = json.loads(self.archive.read("record.json"))
            if (payload.get("format"), payload.get("version"), payload.get("encoding")) != (
                "longchang-replay", 1, "f64le-xor-shuffle"
            ):
                raise ValueError("Unsupported replay format")
            self.record = payload["record"]
            self.blocks = payload["blocks"]
            expected = {"record.json", *(f"states/{i:06d}.bin" for i in range(len(self.blocks)))}
            if set(self.archive.namelist()) != expected or len(self.archive.namelist()) != len(expected):
                raise ValueError("Unexpected replay archive members")
            self.models = {item["version"]: item["xml"] for item in self.record["model_versions"]}
            self.spec = mujoco.mjtState(self.record["state_spec"])
        except BaseException:
            self.archive.close()
            raise

    def frames(self):
        for index, block in enumerate(self.blocks):
            count, columns = block["count"], block["columns"]
            keys, sizes, indices = block["keys"], block["sizes"], block["indices"]
            if not (isinstance(count, int) and 1 <= count <= 2048 and isinstance(columns, int)
                    and columns > 0 and len(keys) == len(sizes) and len(set(keys)) == len(keys)
                    and all(isinstance(n, int) and n >= 0 for n in sizes)
                    and len(indices) == sum(sizes)
                    and all(isinstance(n, int) and 0 <= n < columns for n in indices)
                    and len(block["frames"]) == count and keys.count("state") == 1):
                raise ValueError("Invalid replay block layout")
            name = f"states/{index:06d}.bin"
            if block["path"] != name:
                raise ValueError("Invalid replay block path")
            raw = self.archive.read(name)
            if len(raw) != columns * count * 8:
                raise ValueError("Incomplete replay block")
            shuffled = np.frombuffer(raw, dtype=np.uint8).reshape(columns, 8, count)
            deltas = shuffled.transpose(0, 2, 1).copy().view("<u8").reshape(columns, count)
            words = np.bitwise_xor.accumulate(deltas, axis=1)
            slot = keys.index("state")
            start = sum(sizes[:slot])
            selected = indices[start:start + sizes[slot]]
            states = words[selected].T.copy().view("<f8")
            if not np.isfinite(states).all():
                raise ValueError("Non-finite replay state")
            for frame, state in zip(block["frames"], states):
                if frame["version"] not in self.models:
                    raise ValueError("Missing scene model")
                yield frame, state

    def close(self):
        self.archive.close()


def restore(recording, model, data, state):
    if state.size != mujoco.mj_stateSize(model, recording.spec):
        raise ValueError("Recorded state does not match its scene model")
    mujoco.mj_setState(model, data, state, recording.spec)
    mujoco.mj_forward(model, data)


def run(recording, *, speed=1.0, check=False):
    handle = viewer_thread = model = data = None
    current = None
    origin = started = None
    count = 0
    try:
        for frame, state in recording.frames():
            if handle is not None:
                if not handle.is_running():
                    break
                deadline = started + (frame["time"] - origin) / speed
                while time.monotonic() < deadline and handle.is_running():
                    handle.sync()
                    time.sleep(min(0.02, max(0.0, deadline - time.monotonic())))
                if not handle.is_running():
                    break
            changed = frame["version"] != current
            if changed:
                model = mujoco.MjModel.from_xml_string(recording.models[frame["version"]])
                data = mujoco.MjData(model)
                current = frame["version"]
            restore(recording, model, data, state)
            count += 1
            if check:
                continue
            if handle is None:
                from mujoco import viewer as mj_viewer
                before = set(threading.enumerate())
                handle = mj_viewer.launch_passive(model, data)
                viewer_thread = next((t for t in threading.enumerate() if t not in before
                                      and t.name.endswith("(_launch_internal)")), None)
                with handle.lock():
                    handle.cam.lookat[:] = [0, 0, 1.5]
                    handle.cam.distance = 20
                    handle.cam.elevation = -25
                origin, started = frame["time"], time.monotonic()
            elif changed:
                with handle.lock():
                    lookat = handle.cam.lookat.copy()
                    camera = {key: getattr(handle.cam, key) for key in ("distance", "azimuth", "elevation")}
                    handle.perturb.active = 0
                native = handle._sim()
                if native is None or not hasattr(native, "load"):
                    raise RuntimeError("Install the MuJoCo version specified in README.md")
                native.load(model, data, "")
                with handle.lock():
                    handle.cam.lookat[:] = lookat
                    for key, value in camera.items():
                        setattr(handle.cam, key, value)
            handle.sync()
    finally:
        if handle is not None:
            handle.close()
        if viewer_thread is not None:
            viewer_thread.join(timeout=5)
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, help="A replay.bin file")
    parser.add_argument("--speed", type=float, default=1.0, help="Playback speed, e.g. 4")
    parser.add_argument("--check", action="store_true", help="Validate states without opening a window")
    args = parser.parse_args()
    if not np.isfinite(args.speed) or args.speed <= 0:
        parser.error("--speed must be a finite positive number")
    recording = Recording(args.file)
    try:
        count = run(recording, speed=args.speed, check=args.check)
        if args.check:
            print(f"Validated {count} recorded frames.")
    except KeyboardInterrupt:
        pass
    finally:
        recording.close()


if __name__ == "__main__":
    main()
