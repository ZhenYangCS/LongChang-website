# LongChang Replay Data

This package contains all 540 main-study recordings: 15 scenes, 12 models and three runs per scene and model.
Each `replay.bin` stores the scene models, sampled simulation states and experiment records.
Playback requires no model calls or API key.

## Files

`LongChang-replays/<scene>/<model>/r1/replay.bin`

`r1`, `r2` and `r3` correspond to Run 1, Run 2 and Run 3 on the website. All runs use the T0 free-exploration condition.

## Playback

Use Python 3.12. From the extracted `LongChang-replays` directory:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install mujoco==3.12.0 numpy==2.5.3
python replay.py 01_decorative_tile_control/gpt-6-astra/r1/replay.bin
```

Choose another BIN path for a different run. A graphical desktop is required; on macOS, use `mjpython` for playback. Add `--speed 4` for faster playback or `--check` to validate without a window.

The ZIP contains only this README, the standalone `replay.py` viewer and 540 BIN files. No LongChang framework installation is required.
Playback restores recorded states; camera settings and captions may differ from the website videos.
