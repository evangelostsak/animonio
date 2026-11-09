# Video 🎞️

`animonio video` renders the [composition](composition.md) of a project into a silent H.264 video with the project's width, height, and frame rate, and one frame for every frame of its timeline.
It renders through a renderer port whose only adapter runs the [HyperFrames](https://github.com/heygen-com/hyperframes) CLI, which captures every frame in a headless Chromium and encodes the frames with FFmpeg.

## Command 🛠️

```text
$ animonio video --workers 4 --work build/intro project.yml
project.yml: 1 of 80 frames rendered
project.yml: 40 of 80 frames rendered
project.yml: 80 of 80 frames rendered
build/intro/video.mp4: 80 frames at 10 fps
```

- `--workers` sets how many browsers render frames in parallel; it is required, takes a whole number above 0, and is passed to HyperFrames unchanged, so the host's memory never lowers it on its own.
- `--work` names the work directory that `animonio timeline` and `animonio compose` filled; the command checks that its timeline lays out the project before it renders.
- While frames are captured, the command reports the frames done out of the total frames on standard error, a few times a second.
- A missing timeline names `animonio timeline`, and a missing `composition/index.html` names `animonio compose`.
- HyperFrames runs as `hyperframes` from `PATH`; the `app` image ships the pinned release. A missing `hyperframes`, another release than the pinned one, or a failed render fails the run with the last line HyperFrames printed on standard error.
- Rendering needs no network: the composition, its fonts, and its assets are files of the work directory, and the [image tests](../../tests/image/README.md) render with networking disabled.

## Renderer 🖥️

The renderer port takes a composition directory, an output file, and a progress callback, and writes silent H.264 `yuv420p` video in the composition's size, frame rate, and frame count.
The [contract tests](../../tests/image/stages/test_render.py) check frame count, frame size, frame rate, the codec and pixel format, and that one and two workers render the same frames, and the HyperFrames adapter passes them inside the `app` image.

Animonio pins HyperFrames 0.9.26 in [package.json](../../package.json) and its dependencies in [package-lock.json](../../package-lock.json), and checks `hyperframes --version` before every render.
Every render runs with these options:

| Option | Value |
|---|---|
| `--format` | `mp4`, H.264 in `yuv420p` without an audio track, because the [mix](../architecture/overview.md#audio-mix-) adds the sound later |
| `--quality` | `standard` |
| `--workers` | the value of `--workers` |
| `--no-low-memory-mode` | keeps the configured workers on hosts with 8 GB of memory or less, where HyperFrames would otherwise drop to one |
| `--no-browser-gpu` | renders with Chromium's software rasteriser on every host, so a GPU cannot change a frame |
| `--no-best-effort` | fails instead of rendering a frame whose image or font is not ready |
| `--strict` | fails when the HyperFrames linter finds an error in the composition |

## App Image 🐳

| Tool | Pinned by |
|---|---|
| Node.js | the version and digest of the `node` image in the `Dockerfile` |
| HyperFrames 0.9.26 and its dependencies | `package-lock.json`, installed with `npm ci --ignore-scripts` |
| Chrome for Testing 152.0.7977.30, the `chrome-headless-shell` build that HyperFrames 0.9.26 expects | its version and SHA-256 in the `Dockerfile`; `HYPERFRAMES_BROWSER_PATH` points HyperFrames at it |
| Noto Sans | the font file of the `animonio` package, which every composition loads |

The image sets `HYPERFRAMES_NO_TELEMETRY`, `DO_NOT_TRACK`, `HYPERFRAMES_NO_UPDATE_CHECK`, and `HYPERFRAMES_NO_AUTO_INSTALL` to `1`, so HyperFrames neither reports usage nor checks for or installs another release.
It leaves out the editor of HyperFrames and the GSAP files that come with it, so `hyperframes preview` does not work there (see [tools.md](../architecture/tools.md#licenses-in-the-images-)).

## Work Directory 🗂️

```text
build/intro/
├── cache/hyperframes/
├── video.part.mp4
└── video.mp4
```

- `cache/hyperframes/` is the cache and lock directory of HyperFrames, which the command sets through `HYPERFRAMES_CACHE_DIR`, so a render needs no writable home directory.
- `video.part.mp4` is the video while it renders; it replaces `video.mp4` only after a successful render, so a failed render leaves the previous video in place.
- `video.mp4` is the rendered video.
