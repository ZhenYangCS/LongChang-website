# LongChang Replay Data

This package contains all 540 main-study recordings: 15 scenes, 12 models and three runs per scene and model.
Each `replay.bin` stores the scene models, sampled simulation states and experiment records.
Playback requires no model calls or API key.

## Files

`LongChang-replays/<scene>/<model>/r1/replay.bin`

`r1`, `r2` and `r3` correspond to Run 1, Run 2 and Run 3 on the website. All runs use the T0 free-exploration condition.

## Playback

Use a compatible LongChang installation to read and replay these recordings.
Playback restores recorded states; camera settings, materials and captions may differ from the website videos.

The archive contains only this README and the BIN recordings.
