# Image Tests 🐳

Image tests verify the tools inside the `app` and `controller` images built by `make build` and the CPU variant of the `comfyui` image built by `make build-comfyui`, and run with `make test-image`.
`test_llm_image.py` lays out Qwen3 4B with the animonio role's tasks, runs the pinned Ollama image on it as the role does, and describes and accepts characters through it with the `app` image.
`test_environment.py` composes and renders three scenes in a made-up environment of plain colours, with the 3D dummy, a moving camera, a clip, a title, and burned-in captions, and measures the pictures; one of its models is padded so that it loads late, which must not change what shows.
`test_comfyui_image.py` runs the committed workflows' nodes on the CPU variant of ComfyUI, removes the background of a picture with BiRefNet, and freezes the result into an environment with the record of what made it.
`cache/test_manifests.py` runs the rules of the [download cache](../../cache/README.md) in the pinned nginx image on an internal network, against the small registry in `cache/registry.py`, and checks that a manifest named by its digest is fetched once, and that a refusal or a manifest named by a tag is never stored.
They also run the root-only scripts under `scripts/` inside the `controller` image, which stands in for a Debian 13 workstation without an NVIDIA driver.
They stay out of `make test` because they need Docker and freshly built images.
See [testing.md](../../docs/contributing/testing.md) for the rules.

## Stages 🎞️

`stages/` runs the pipeline commands inside the `app` image:

- `test_lipsync.py` runs `animonio lipsync` on `reference-take.wav`: Kokoro-82M's `am_michael` voice saying "Hi there, I am Max, and I love a good story." through the pinned speaches image, padded with one second of digital silence before and half a second after.
- `test_compose.py` runs `animonio compose` on the unit tests' studio project and checks that the image writes the same page, player, and font as the sources.
- `test_render.py` holds the renderer contract tests: they render the studio composition through the HyperFrames adapter with networking disabled, once with one worker and once with two, and check frame count, frame size, frame rate, silent H.264 `yuv420p`, identical frames, and progress; it also renders a 2-second project through `animonio timeline`, `compose`, and `video` and checks that it has 2 seconds times its fps frames.
- `test_figure.py` renders two scenes with the 3D dummy in two outfits: one speaks while the other listens, and one runs across the picture behind the other; it checks tones, outline, shadow, mouth, and outfits, that the nearer one covers the farther one, and that the frames are the same whatever the seek order or number of workers.
- `test_mix.py` runs `animonio mix` on a dialogue with music, a voice-only project with its own loudness targets, and a music-only title; it checks the length, format, loudness, and true peak of every mix, that each take starts at its line, that the music loops and fades out, and that the voice sits 16 to 20 dB above the ducked music while speaking.
  A second project with the 3D dummy, two ambiences, footsteps, and sound effects in five audio formats checks that an ambience loops without a gap, fades over into the next, is ducked under the voice, and keeps one level once nobody speaks, that every step and effect starts at its sample at its own level, that the loudness targets are met, and that `animonio validate` names every sound that is broken.
- `test_verify.py` renders, mixes, and muxes a two-line project with music and runs `animonio verify` on it: the video verifies, the 1.5-second hold after the first line warns as a stretch without speech, a copy with its audio cut to 2 seconds fails, and a project with another loudness target and a longer speech threshold fails on loudness alone; it also checks that `animonio sheet` embeds one JPEG thumbnail per line.
- `media.py` holds the media that the mix and verify tests share: `reference-take.wav` trimmed the way `animonio speak` trims takes, and a generated chord as music.
