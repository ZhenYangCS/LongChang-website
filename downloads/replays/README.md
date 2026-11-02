# LongChang Replay Package

This package includes playback code and all 540 main-study runs: 15 scenes, 12 models and three runs per scene and model.
Each `replay.bin` stores the scene models, sampled simulation states and experiment records.
Playback requires no model calls or API key.

## Files

`LongChang-replays/<scene>/<model>/r1/replay.bin`

`r1`, `r2` and `r3` correspond to Run 1, Run 2 and Run 3 on the website. All runs use the T0 free-exploration condition.

## Playback

Extract the ZIP. Use Python 3.12. From the extracted `LongChang-replays` directory, run:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python replay.py 01_decorative_tile_control/gpt-6-astra/r1/replay.bin
```

Choose another `replay.bin` path to view a different run. A graphical desktop is required; on macOS, use `mjpython` instead of `python` for playback.
Add `--speed 4` for faster playback, or `--check` to validate the recording without opening a window.

Playback restores recorded states. Camera settings, materials and captions may differ from the website videos.
