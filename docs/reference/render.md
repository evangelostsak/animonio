# Render 🎬

`animonio render` turns a project file into a verified MP4 with captions, a poster, and a report, running every stage of the [render pipeline](../architecture/overview.md#render-pipeline-) in order.
Every stage keeps its output in the work directory under a key of its inputs, so a second run without changes calls no engine and no renderer, and a change re-runs only the stages it reaches.
`make render` runs the same command inside the `worker` of the running local stack.

## Command 🛠️

```text
$ animonio render --engines engines.yml --characters characters --work build/intro \
    --workers 2 --output build/intro.mp4 project.yml
project.yml: validate: valid
project.yml: speak: 5 synthesised, 0 from the cache
project.yml: align: 5 transcribed, 0 from the cache
project.yml: lip-sync: 0 analysed, 0 from the cache
project.yml: timeline: 443 frames at 30 fps, scene intro changed first
project.yml: compose: 443 frames at 30 fps
project.yml: mix: 443 frames at 30 fps, -16.0 LUFS, -1.5 dBTP
project.yml: render: 443 frames at 30 fps
project.yml: mux: output.mp4 with AAC audio, captions, and a poster
project.yml: verify: video h264 1920x1080 at 30/1 fps, 443 frames, 14.767 s
...
build/intro.mp4: verified; report build/intro.render.json
```

| Option | Meaning |
|---|---|
| `--engines FILE` | the [engines file](speech.md#example-) whose engines speak and transcribe the lines |
| `--characters DIR` | the directory that holds the frozen [character versions](character-format.md) the project names |
| `--environments DIR` | the directory that holds the frozen [environments](../guides/building-environments.md) the project names; `environments/` when left out |
| `--workspace DIR` | the [workspace](../guides/workspaces.md) whose own [actions](../guides/writing-actions.md#where-own-actions-lie), small movements, and [situations](../guides/writing-situations.md#where-own-situations-lie) the project can name; only those that come with Animonio when left out |
| `--work DIR` | the work directory that holds every stage's output, stamp, and log; it is created when it is missing |
| `--workers N` | the number of browsers that render frames in parallel |
| `--output FILE` | the MP4 to deliver; it must end in `.mp4`, and the captions, poster, and report land next to it |
| `--from STAGE` | run this stage and every later one even when unchanged; optional |

- Progress lines go to standard output, and the frames rendered, warnings, and failures go to standard error.
- The run exits 0 when the video passed verification and was delivered, and 1 otherwise.

## Stages 🧱

| Stage | Runs | Its key covers |
|---|---|---|
| `validate` | the [project](project-format.md), the engines file, every [clip](project-format.md#clips-) and every sound with ffprobe, every frozen character and environment the project names against its manifest, every action, small movement, and situation of the workspace that it uses, every camera against the edge of its environment, and `ffmpeg -version` | runs on every render, because every other key derives from what it reads |
| `speak` | [animonio speak](speech.md) | every line's id, text, and voice with its engine model, or its recording and the FFmpeg version, and the silence trimming |
| `align` | the transcription and word alignment of [animonio captions](captions.md), into `words.json` | the takes, the script, the alignment settings, and the transcription engine and model |
| `lip-sync` | [animonio lipsync](lipsync.md) | the takes, every line's speaker, the frozen characters, and the Rhubarb release |
| `timeline` | [animonio timeline](timeline.md) | `takes.json`, the fps, the spacing, the scenes with their holds and minimum durations, and the music tempo |
| `compose` | [animonio compose](composition.md) | the timeline, the mouth cues, the words when captions are burnt in, the format, the seed, the captions, the scenes with their sound effects but without their ambience and footsteps, the frozen characters and environments, the files of the workspace's own actions, small movements, and situations that the project uses, the drawn assets, and, for a project with clips or environments, the FFmpeg version |
| `mix` | [animonio mix](mix.md) | the timeline, the takes, the music settings, the ambience, footsteps, and sound effects of every scene, the files of all of them, the times of the steps when a scene names a footstep, the character sounds and their times when an act names one, the loudness targets, and the FFmpeg version |
| `render` | [animonio video](video.md) | the composition, without HyperFrames' own `.hyperframes/` state, and the HyperFrames release |
| `mux` | the SRT and WebVTT captions, the MP4 with the mix as 192 kbit/s AAC, and the poster PNG of the middle frame | the video, the mix, the timeline, the words, the captions settings, and the FFmpeg version |
| `verify` | [animonio verify](verify.md) on the muxed MP4 | the MP4, the timeline, the voice stem, the composition, the format, the loudness targets, the verification settings, the silence level, and the HyperFrames and FFmpeg releases |

- A stage is skipped when its key and the digests of its outputs match its stamp; a missing, edited, or broken output makes it run again.
- Keys hold the digests of the files a stage reads, so a stage re-runs when an earlier one wrote something different, and a stage whose input came out the same stays skipped.
- Changing only the music, an ambience, or a footstep re-runs `mix`, `mux`, and `verify`; the picture is not rendered again. A music `bpm` is the exception, because scene ends snap to it.
- Changing a sound effect also re-runs `compose`, because [3D characters react to it](../guides/writing-situations.md#what-a-character-does-on-its-own-). The picture is rendered again only when one of them does something else because of it.
- Changing an own action, small movement, or situation that the project uses re-runs `compose` and the stages that read what comes out different: `render`, and `mix` when a step or a character sound moves. No line is spoken again.
- Every key also holds the Animonio version, so an upgrade runs every stage once.

## Files Next to the MP4 📦

```text
build/
├── intro.mp4
├── intro.srt
├── intro.vtt
├── intro.png
└── intro.render.json
```

- `intro.srt` and `intro.vtt` are the [caption files](captions.md#caption-files-) of every line on the timeline, and `intro.png` is the middle frame.
- A failed render, whether a stage failed or verification did, delivers no MP4, captions, or poster, and removes those of an earlier render at the same path, so the folder never shows a video the report calls failed.
- The report is written for every run.

## Report 📋

| Field | Meaning |
|---|---|
| `project` | the project file |
| `status` | `succeeded` or `failed` |
| `seconds` | how long the run took |
| `stages` | every stage in order with its `status` (`ran`, `skipped`, `failed`, or `not run`), its `seconds`, and its `log` |
| `versions` | Animonio, Python, FFmpeg, HyperFrames, and Rhubarb |
| `models` | every voice with its engine model, the transcription engine and model, and the Rhubarb recognizer |
| `own_files` | every action, small movement, and situation of the workspace that shaped the video, by its path in the workspace such as `actions/two-legged/shrug.yml`, with its SHA-256; `null` when `validate` failed |
| `acting` | what every 3D character did on its own, by scene id: the `character`, the second of the video that it starts `at`, for how many `seconds`, what it `does`, and `because` of what; `null` when `compose` failed or did not run |
| `verification` | the `measured` values, `warnings`, and `failures` of verify |
| `failure` | the `stage` that failed, the `input` it failed on, its `message`, and its `log` |
| `files` | the delivered MP4, captions, and poster |
| `withheld` | the MP4 in the work directory that failed verification |

## Failures ❌

```text
$ animonio render ... project.yml
project.yml: validate: valid
project.yml: speak failed: line intro-1: voice 'narrator' at http://speech:8000: cannot reach the engine: Temporary failure in name resolution; log: build/intro/logs/speak.log
build/intro.mp4: not delivered; report build/intro.render.json
```

- A failed stage names itself, the input it failed on, and the path of its log, and the stages after it do not run.
- The input is the project file for `speak`, `compose`, and `mix`, `takes/` for `align` and `lip-sync`, `takes.json` for `timeline`, `composition/` for `render`, `video.mp4` for `mux`, and `output.mp4` for `verify`; the message names the line, asset, or engine where it can.
- `validate` prints every problem with its file before it fails, such as a missing character version or a layer that no longer matches its manifest.
- A failed verification prints every failed check, keeps the MP4 in the work directory, and names it in the report as `withheld`.

## Work Directory 🗂️

```text
build/intro/
├── logs/<stage>.log
├── stages/<stage>.json
├── verification.json
├── output.mp4
├── captions.srt
├── captions.vtt
└── poster.png
```

- The work directory also holds the files of every stage command: takes, `words.json`, cues, `timeline.json`, the composition, `steps.json`, `calls.json` with the sounds in `calls/`, `acting.json`, the stems and mix, and `video.mp4`.
- `logs/<stage>.log` holds the last run of a stage: its key, every FFmpeg command with what FFmpeg printed, the frames rendered, its summary, warnings, and failures, and on failure the error with everything the failed tool printed.
- `stages/<stage>.json` is the stamp of a stage: its key, the digest of every output, and its summary, warnings, and failures, which a skipped stage reports again.
- `verification.json` holds the measured values, warnings, and failures of the last verification.

## Running Stack 🐳

```text
$ make render WORKSPACE=~/animonio-workspace PROJECT=narrated-explainer
...
/var/lib/animonio/output/narrated-explainer/narrated-explainer.mp4: verified; report /var/lib/animonio/output/narrated-explainer/narrated-explainer.render.json
```

- `make render` needs the stack that `make up` started, and fails with a message when `WORKSPACE` or `PROJECT` is missing.
- `PROJECT` is the name of a folder below `projects/` of the [workspace](../guides/workspaces.md) that `WORKSPACE` names.
- It copies that folder and only the frozen versions of the workspace's `characters/`, the folders `<id>/v<N>/` and `companions/<id>/v<N>/` that hold a `manifest.yml`, and of its `environments/`, and its folders `actions/`, `movements/`, and `situations/` into the `worker`; no script, picture, or draft of a character leaves the workspace.
- It renders there with the stack's engines file at `/etc/animonio/engines.yml` and two browsers, and copies the MP4, captions, poster, and report into `videos/` of the workspace, the report also when the render failed.
- The `worker` keeps the work directory of every project in its `work` volume under `/var/lib/animonio/work/`, named after the project, so a second render reuses every unchanged stage.
- Paths in the report are paths inside the `worker`.
