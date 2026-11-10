# Mix 🎚️

`animonio mix` mixes the takes of a project, its background music, the ambience, footsteps, and sound effects of its scenes, and the sounds of its characters into one 48 kHz stereo track that lasts exactly as long as the [timeline](timeline.md), and normalises it to the project's [loudness targets](project-format.md#loudness-).
It runs FFmpeg, which the `app` image ships.

## Command 🛠️

```text
$ animonio mix --work build/intro project.yml
build/intro/mix.wav: 414 frames at 30 fps, -16.1 LUFS, -1.5 dBTP; voice above the music: 17.6 dB while speaking, 14.2 dB between lines
```

- `--work` names the work directory that `animonio speak` and `animonio timeline` filled; the command checks that its timeline lays out the project and that every line has its take.
- The report gives the measured integrated loudness and true peak of the mix and, when the project has lines and music, how many dB the voice sits above the music while lines play and between them.
- A margin reads `not measurable` when its stretch holds less than 400 ms of sound above -70 LUFS, the shortest stretch a loudness measurement needs.
- A project without lines, music, and other sounds gives a silent mix of the timeline's length, reported as `silent`.
- A missing timeline names `animonio timeline`, a missing take names `animonio speak`, missing times of footsteps or character sounds name `animonio compose`, and a sound that FFmpeg cannot read fails the run with its path and the last line FFmpeg printed.
- A sound effect that starts after its scene has ended fails the run with the path of its `after`.
- FFmpeg runs as `ffmpeg` from `PATH`; the `app` image ships Debian's FFmpeg.

## Voice 🎙️

Every take starts at its line's start in the timeline, to the sample: the takes are resampled to 48 kHz, each is levelled to -23 LUFS, and they are summed into one voice stem, which is padded or trimmed to the timeline's length.
So all lines are equally loud, whichever voice speaks them, and whether an engine or a [recording](speech.md#recordings-) does.
A take is played ten times in a row for the measurement, because a word such as "No." is shorter than the 400 ms that it needs.
The stem then runs through the voice chain:

| Step | FFmpeg filter | Settings |
|---|---|---|
| High-pass filtering | `highpass` | 80 Hz |
| Compression | `acompressor` | threshold -18 dB, ratio 3:1, attack 5 ms, release 50 ms |
| De-essing | `deesser` | intensity 0.4 |

After the chain, the voice stem is levelled to -23 LUFS, so the speech engine does not change how the voice sits against the music.

## Music 🎵

The music asset is looped from its start as often as the timeline needs and trimmed to the timeline's length.
It is levelled to -23 LUFS plus the project's `gain` in dB, so the default `gain` of 0.25 puts it 12 dB under the voice, whatever level the file was mastered at.
The voice ducks it through sidechain compression (threshold -28 dB, ratio 6:1, attack 20 ms, release 400 ms), and the last 2 seconds fade it out, or the whole bed when the timeline is shorter.
The margins in the report show whether the `gain` suits the music: aim for the voice 16 to 20 dB above the music while lines play.
A project without music has no music stem.

## Ambience 🌲

The [ambience](project-format.md#ambience) of a scene is looped from its start for as long as the scene lasts.
It is levelled to -23 LUFS plus its `gain` in dB, ducked under the voice with the settings of the music, and fades out with the music in the last 2 seconds of the video.

- **Scenes in a row** with the same `asset` and `gain` share one ambience, which goes on through the cut.
- **Where it changes,** one ambience fades over into the other for 1 second, half of it before the cut and half after it, with curves of equal power, so the level holds.
- **Next to a scene without an ambience,** it fades out or in over the same second.
- **A scene shorter than 1 second** shortens the fades at both of its ends to its own length.
- **At the start of the video,** the first ambience fades in over half a second.

## Footsteps and Sound Effects 👣

[Footsteps](project-format.md#footsteps) and [sound effects](project-format.md#sounds) start at their time to the sample and are not ducked, because each of them is meant to be heard.

- **The times of the steps** are in `steps.json`, which [animonio compose](composition.md#steps-) writes from the same plan of the feet as the picture; only a project with footsteps needs it.
- **Level:** every file is brought to a peak of -9 dBFS, about that of the voice at its loudest, and then to its `gain`. A step is too short for a loudness measurement, and a peak means the same for a step and a bang.
- **Overlap:** sounds that play at the same time add up, and a sound plays on after the end of its scene until the video ends.

### Character Sounds 🐕

A [sound of a character](character-format.md#character-sounds-), such as a bark, plays like a sound effect with a `gain` of 1.0: it starts to the sample, is brought to a peak of -9 dBFS, and is not ducked.
Its time and its file come from [`calls.json` and `calls/`](composition.md#character-sounds-), which only a project with an act that names a `sound` needs.

## Loudness 🔊

All stems are summed and normalised to the project's `integrated_lufs` and `true_peak_dbtp`, -16 LUFS and -1.5 dBTP by default:

- **One gain** raises or lowers the whole mix to `integrated_lufs`, so a quiet stretch stays as far below the voice as the project says.
- **A limiter** (`alimiter` at 192 kHz, attack 5 ms, release 100 ms) holds the peaks 0.2 dB under `true_peak_dbtp`, which leaves room for the way back to 48 kHz.
- **Another pass** follows with a corrected gain when the limiter took so much away that the mix is more than 0.1 LU off its target, up to 8 passes. A target far above what the ceiling allows is missed then, and the [verify stage](verify.md#checks-) says so.

FFmpeg's `loudnorm` is not used, because it rides the level where one gain would break the ceiling: in a scene of 9 seconds with one line, it raised the ambience by 6 dB once nobody spoke.

The command measures every pass with FFmpeg's `ebur128` scanner, the meter of the verify stage in the [render pipeline](../architecture/overview.md#render-pipeline-), and reports the measurement of the last one.
A silent mix stays silent.

The margins are measured on the stems with `ebur128`: the voice while lines play, against the music in the same stretches and against the music everywhere else on the timeline.

## Work Directory 🗂️

```text
build/intro/
├── stems/
│   ├── ambience.wav
│   ├── effects.raw
│   ├── effects.wav
│   ├── music.wav
│   └── voice.wav
├── mix.part.wav
└── mix.wav
```

- `stems/voice.wav` is the voice after the chain and levelling, `stems/music.wav` and `stems/ambience.wav` are the music and the ambience after levelling, ducking, and the fades, and `stems/effects.wav` holds the footsteps, the sound effects, and the character sounds. All are 32-bit float 48 kHz stereo with the timeline's length, and only the voice is written for every project.
- `stems/effects.raw` holds the samples of these sounds while they are added up, and is removed at the end.
- `mix.part.wav` is the mix while it is written; it replaces `mix.wav` only after a successful run.
- `mix.wav` is the normalised mix as 16-bit 48 kHz stereo PCM with frames × 48000 / fps samples, rounded to the nearest sample when the frame rate does not divide 48000.
