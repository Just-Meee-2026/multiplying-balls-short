# Multiplying Balls — Hidden Picture Short Generator

A 100% procedural Python generator that renders a **1080×1920, 60 FPS, 20-second seamless-loop** YouTube Short (`multiplying_balls_short.mp4`) with synthesized stereo audio—no stock footage, external images, or audio files required.

## How It Works
1. **Physics & Splitting:** A single ball bounces inside a `900×1125` (4:5) neon frame. Every wall collision spawns a new ball at a randomized deflection angle (`DOUBLING_TIME = 1.5s`, up to `MAX_BALLS = 900`) while shrinking ball radii dynamically.
2. **Mosaic Painting:** Each ball paints nearby cells of a `60×75` mosaic grid (`CELL = 15px`), gradually revealing a procedurally generated image (`sunset`, `heart`, `smiley`, `rainbow`, or a custom `IMAGE_PATH`).
3. **Wave Reveal & Seamless Loop:** At `14.4s`, a bottom-to-top mosaic wave completes the reveal, followed by a diagonal glint and a top-to-bottom dissolve back to a single ball so the last frame matches the first.
4. **Procedural Audio:** Wall bounces trigger stereo-panned plucks quantized to a `0.07s` grid across a 3-octave C major pentatonic scale (`261.63 Hz`), layered with a launch blip, frequency riser, wave boom, bell arpeggio, completion chord, and reset sweep.

## Requirements
* Python 3.9+
* `numpy`, `pillow`, `imageio-ffmpeg` (or `ffmpeg` in `PATH`)

```bash
pip install numpy pillow imageio-ffmpeg
```

## Usage
Render the full 20-second video (`multiplying_balls_short.mp4`):
```bash
python multiplying_balls_short.py
```

Render to a custom output path:
```bash
python multiplying_balls_short.py --out custom_short.mp4
```

Preview a single frame at a specific timestamp (`still.png`):
```bash
python multiplying_balls_short.py --still 12.5
```

## Configuration
Edit the `SETTINGS` block at the top of `multiplying_balls_short.py`:
* `PICTURE` / `IMAGE_PATH`: Choose `"sunset"`, `"heart"`, `"smiley"`, `"rainbow"`, or `"image"` with a custom file path.
* `SEED`: Change bounce trajectories, ball colors, and reveal order.
* `FPS` / `DURATION` / `QUALITY`: Adjust frame rate (`60` or `30`), total length, and CRF/CQ encoding quality (`18`).
* `ENCODER`: `"libx264"` (CPU) or `"h264_nvenc"` (NVIDIA GPU).
* `MAX_BALLS` / `DOUBLING_TIME` / `BALL_SPEED`: Tune swarm density and pacing.
* `TITLE` / `CAPTIONS` / `END_SUB`: Customize on-screen text hooks.
