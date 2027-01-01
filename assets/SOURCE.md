# Asset Sources 📜

This file says where every sound, picture, font, and model in the repository comes from.
`make test-lint` fails when one is missing here and in [THIRD_PARTY.md](../THIRD_PARTY.md).

## Made for Animonio 🎨

These assets were made for this repository with the help of an AI coding agent, as scripts and as hand-written SVG code.
None of them contains a recording, a photo, somebody else's artwork, or the output of an image, sound, or 3D model generator.
In the first column, `*` stands for any text, folders included.

| Files | Origin |
|---|---|
| `characters/dummy/*.glb` | Built in Blender by [model/build.py](../characters/dummy/model/build.py) and [model/props.py](../characters/dummy/model/props.py) |
| `characters/companions/dummy/*.glb` | Built in Blender by [model/build.py](../characters/companions/dummy/model/build.py) |
| `characters/companions/dummy/*.wav` | Computed by [sounds/build.py](../characters/companions/dummy/sounds/build.py) |
| `environments/forest/*.glb` | Built in Blender by [models/build.py](../environments/forest/models/build.py) |
| `environments/forest/*.svg` | Written as SVG code |
| `examples/forest-walk/sounds/*.ogg` | Computed from sine waves and random noise by a script that is not in the repository |
| `examples/narrated-explainer/assets/paper.svg` | Written as SVG code |
| `examples/own-moves/assets/room.svg` | Written as SVG code |
| `examples/speaking-dummy/assets/meadow.svg` | Written as SVG code |
| `examples/speaking-dummy/assets/snow.svg` | Written as SVG code |
| `examples/walking-dummies/assets/park.svg` | Written as SVG code |
| `tests/e2e/golden/*.png` | Frames that Animonio rendered from the examples |
| `assets/film/forest-companions.webp` | The film that Animonio rendered from [forest-companions](../examples/forest-companions/project.yml), made smaller with FFmpeg |
| `assets/logo/*.svg` | Written as SVG code after `animonio-logo.png` in the same folder |
| `website/docs/assets/animonio-icon.svg` | The mark of the logo without its letters, out of `assets/logo/animonio-logo.svg` |
| `tests/image/stages/reference-take.wav` | Spoken by the voice `am_michael` of [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M), whose license is Apache-2.0 |

## Made with an Image Generator 🖼️

| Files | Origin |
|---|---|
| `assets/logo/animonio-logo.png` | Made with the image model of ChatGPT |

## From Elsewhere 📦

An asset by somebody else needs a license that allows changing it, passing it on, and commercial use.
Fonts and other files that belong to the code are listed in [THIRD_PARTY.md](../THIRD_PARTY.md) instead.

| Files | Title | Author | Source | License class | Required attribution |
|---|---|---|---|---|---|
