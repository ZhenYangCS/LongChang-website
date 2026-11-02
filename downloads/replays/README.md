# LongChang Replay Data

This package contains all 540 main-study runs: 15 scenes, 12 models and three runs per scene and model.
Each `replay.bin` stores the scene models, sampled simulation states and experiment records.
Playback requires no model calls or API key.

## Files

`LongChang-replays/<scene>/<model>/r1/replay.bin`

`r1`, `r2` and `r3` correspond to Run 1, Run 2 and Run 3 on the website. All runs use the T0 free-exploration condition.

## Playback

Download **Replay code** and **BIN replays** from the website and extract both archives.
Use Python 3.12. From the extracted `LongChang` code directory, run:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python replay.py /path/to/replay.bin
```

Replace `/path/to/replay.bin` with the file you want to view. A graphical desktop is required; on macOS, use `mjpython` instead of `python` for playback.
Add `--speed 4` for faster playback, or `--check` to validate the recording without opening a window.

Playback restores recorded states. Camera settings, materials and captions may differ from the website videos.
