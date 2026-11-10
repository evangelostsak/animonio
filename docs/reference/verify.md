# Verify ✅

`animonio verify` checks a rendered MP4 against its project and work directory and reports every measured value, so a broken video is never delivered.
`animonio sheet` writes a contact sheet with one card per line for review.
Both run FFmpeg and ffprobe, and `animonio verify` also runs HyperFrames; the `app` image ships all three.

## Command 🛠️

```text
$ animonio verify --work build/intro build/intro/out.mp4 project.yml
build/intro/out.mp4: video h264 320x180 at 30/1 fps, 310 frames, 10.333 s
build/intro/out.mp4: audio aac, 10.333 s
build/intro/out.mp4: loudness -16.2 LUFS, true peak -1.5 dBTP; target -16.0 LUFS within 1 LU, ceiling -1.5 dBTP plus 0.5 dB
build/intro/out.mp4: speech: 1 stretches without it longer than 1.2 s outside scenes without lines
build/intro/out.mp4: determinism: 5 sampled frames compared after seeking forward and backward
build/intro/out.mp4: verified
build/intro/out.mp4: warning: no speech from 3.21 s to 5.10 s, 1.89 s, longer than 1.2 s
```

- `--work` names the work directory whose `timeline.json`, `stems/voice.wav`, and `composition/` the video was made from; a missing one names the command that writes it.
- Every check prints what it measured on standard output, and warnings and failures go to standard error with `warning:` or `failed:`.
- The run ends with `verified` and exits 0 when no check failed; warnings alone do not fail it. Any failure exits 1.
- A missing or broken tool fails the run with the last line it printed.

## Checks 🔍

The project's [verification](project-format.md#verification-) section sets the tolerances and thresholds.

| Check | Passes when |
|---|---|
| Streams | the MP4 has exactly one video and one audio stream |
| Codecs | the video is `h264` and the audio `aac` |
| Size and rate | the video has the project's width and height, and its frame rate is the project's fps over 1 |
| Frame count | the video has as many frames as the timeline |
| Durations | the audio and the video last the same within one frame |
| Loudness | the integrated loudness, measured with FFmpeg's `ebur128`, is within `integrated_tolerance` LU of `integrated_lufs` |
| True peak | the true peak is at most `true_peak_tolerance` dB above `true_peak_dbtp`, which leaves room for the AAC encoder's overshoot |
| Speech | no stretch without speech outside scenes without lines is longer than `fail_silence`; a stretch longer than `warn_silence` warns |
| Determinism | five frames from the first to the last, captured once while seeking forward and once while seeking backward, are byte for byte the same |

- Stretches without speech are found by FFmpeg's `silencedetect` on the voice stem of [animonio mix](mix.md), below the project's `speech.silence_dbfs`, so a long pause inside a take counts as much as a long gap between lines. A scene without lines is music only, so its time is cut out of every stretch.
- The determinism check captures the frames with `hyperframes snapshot` in software rendering, the way [animonio video](video.md) renders them, and enforces the [determinism contract](../architecture/overview.md#determinism-contract-) on the composition itself.

## Contact Sheet 🗂️

```text
$ animonio sheet --work build/intro --output build/intro/sheet.svg build/intro/out.mp4 project.yml
build/intro/sheet.svg: 2 lines
```

- The sheet is a self-contained SVG, three cards wide, that opens in any browser.
- Every card holds a 320-pixel-wide JPEG thumbnail of the video at the middle of its line, the line id with its start and end times, and the line's text.
- A project without lines has nothing to show, and the command fails with a message.

## Work Directory 🗂️

```text
build/intro/
├── sheet/
│   └── <line-id>.jpg
└── verify/
    ├── backward/
    └── forward/
```

- `verify/forward/` and `verify/backward/` hold the PNG frames of the determinism check, named after their time, so a differing pair can be compared by eye.
- `sheet/` holds the thumbnails of the contact sheet.
