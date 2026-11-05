# Project Format 📄

A project file is one YAML file that describes a video: its format, loudness targets, voices, characters, assets, scenes, dialogue lines, on-screen elements, captions, background music, and sounds.
`animonio validate --characters <dir> --environments <dir> <project.yml>` checks a project file before any work starts and prints every problem with its path in the file, such as `scenes[2].lines[0].voice`; `--characters` names the directory that holds the [frozen character versions](character-format.md#frozen-versions-), and `--environments` the one that holds the [frozen environments](../guides/building-environments.md), `environments/` when it is left out.
A project that names an [action](../guides/writing-actions.md#where-own-actions-lie) or a [situation](../guides/writing-situations.md#where-own-situations-lie) of your own also needs `--workspace <dir>`, the workspace that holds it.
[project.schema.json](../../schema/project.schema.json) holds the same rules as a JSON Schema, so an editor can check the file while it is written; `make schema` regenerates it from the models in `src/animonio/spec/`.

## Rules 📏

- A field is either required or takes the default listed in its table; a field that no table lists is rejected.
- Values keep their YAML type: `fps: 30` is a number and `fps: "30"` is a string, so the quoted form is rejected.
- Ids of voices, people, characters, assets, scenes, and lines are lowercase letters and digits joined by single hyphens, such as `intro-2`.
- Scene ids and line ids are unique across the project.
- Every reference names something the project declares: a line's `speaker` names a character, its `voice` a voice, the `by` of its [recording](#recordings) a person, a `background` or the `asset` of an element, a clip, or a sound an asset, an element's `from_line` and `until_line`, the keys of a character's `poses` and `turns`, and the `line` of an [act](#acts), a [shot](#shots), a [situation](#situations), or a [sound effect](#sounds) a line of the same scene, the `who` of a situation and of a `follow` 3D characters of the scene, the `face` and `look` of an act a direction, an element of the same scene, or a place or thing of its environment, the `place` of a character and the `go` of an act a place of the environment, the `show` of a shot a 3D character of the scene or a place or thing of the environment, and every `enter` and `exit` an animation of the [motion library](composition.md#motion-library-).
- Characters and environments are referenced by frozen version as `<id>@v<N>`, such as `max@v2` and `lake@v1`, and a companion as `companions/<id>@v<N>`, such as `companions/rex@v1`.
- A place or thing of an environment and an element of a scene in it MUST NOT share a name.
- Paths of assets and recordings are relative to the project file and MUST resolve, symlinks included, to a file inside the project file's directory.
- A key that appears twice in one mapping is rejected.
- Times are in seconds.

`animonio validate` reports problems in seven passes and stops after the first one that finds any:

1. Every problem with the shape of the file.
2. Every unknown reference, repeated id, and path of an asset or a recording that does not resolve, and every recording that names nobody who speaks in it.
3. Every [clip](#clips-) that ffprobe cannot read or that holds no video, and every recording and every asset that the music, an ambience, footsteps, or a sound effect names that ffprobe cannot read or that holds no sound; only a project with clips or sounds needs ffprobe, which the `app` image ships.
4. Every character and environment version that is missing or no longer matches its manifest, with the path of its file.
5. Every mistake in an action, small movement, or situation of your own that the project uses, with the path of its file, and every such file that has the name of one that comes with Animonio.
6. Everything that the project asks of a character or an environment which it cannot do: an unknown pose, outfit, accessory, thing to hold, action, expression, hand shape, sound, or situation, an action for another skeleton, a situation without a file for the skeleton of somebody it is for, every field that only another kind of character has, and every name that the environment lacks.
7. Every scene whose [camera](#shots) would show something beyond the edge of its environment. No line is spoken yet, so this pass guesses how long each one takes from the length of its text, 14 characters a second; [animonio compose](composition.md) checks the camera again with the real times.

```text
$ animonio validate --characters characters project.yml
project.yml: scenes[1].elements[0].acts[2].expression: unknown expression 'angry', expected one of: afraid, determined, happy, neutral, sad, surprised
```

## Example 🎬

This project sets every field of the format.

```yaml
format: {width: 1920, height: 1080, fps: 30}
loudness: {integrated_lufs: -16.0, true_peak_dbtp: -1.5}
seed: 7
voices:
  narrator: {engine: speech, model: kokoro, voice: af_heart, settings: {speed: 1.0}}
  max-voice: {engine: speech, model: kokoro, voice: am_michael}
people:
  ann: {name: Ann Miller, agreed_to: Videos about invoices}
speech: {silence_dbfs: -50.0, max_pause: 0.5}
timeline: {line_gap: 0.35, scene_gap: 0.8}
characters:
  max: {ref: max@v2, voice: max-voice}
  mia: {ref: mia@v1, voice: narrator}
  ben: {ref: ben@v1, voice: max-voice, outfit: winter, accessories: [hat, scarf]}
  rex: {ref: companions/rex@v1}
assets:
  office: assets/backgrounds/office.svg
  logo: assets/logo.png
  forest: assets/clips/forest.mp4
  sparks: assets/clips/sparks.webm
  bed: assets/music/bed.mp3
  waves: assets/sounds/waves.ogg
  gravel: assets/sounds/gravel.wav
  splash: assets/sounds/splash.flac
music: {asset: bed, gain: 0.25, bpm: 104}
alignment: {language: en, max_word_error_rate: 0.3}
captions: {burn_in: true, max_chars_per_line: 42, max_lines_per_cue: 2, enter: fade-in, exit: fade-out}
verification: {integrated_tolerance: 1.0, true_peak_tolerance: 0.5, warn_silence: 1.2, fail_silence: 2.5}
scenes:
  - id: intro
    background: office
    min_duration: 3.0
    elements:
      - type: character
        id: host
        character: max
        pose: wave
        poses: {intro-2: null}
        x: 0.3
        y: 0.6
        enter: slide-in-left
        exit: fade-out
        from_line: intro-1
        until_line: intro-2
      - type: character
        character: mia
        turn: {head_yaw: -10, head_pitch: 0, head_roll: 0, body_yaw: -5, body_pitch: 0, body_roll: 0}
        turns:
          intro-2: {head_yaw: 15, head_pitch: 5, head_roll: 4, body_yaw: 5, body_pitch: 2, body_roll: 1}
        x: 0.7
        y: 0.6
      - type: text
        text: Meet Max
        x: 0.5
        y: 0.2
        enter: rise
        exit: fade-out
        from_line: intro-1
        until_line: intro-1
      - type: image
        id: badge
        asset: logo
        x: 0.85
        y: 0.15
        enter: fade-in
        exit: fade-out
        from_line: intro-2
        until_line: intro-2
    lines:
      - {id: intro-1, speaker: max, text: "Hi, I am Max."}
      - {id: intro-2, voice: narrator, text: "Max will show you how invoices work.", hold: 0.5}
  - id: walk
    background_video: {asset: forest, after_end: loop}
    elements:
      - type: video
        id: glitter
        asset: sparks
        after_end: hold
        x: 0.6
        y: 0.4
        enter: fade-in
        exit: fade-out
        from_line: walk-1
        until_line: walk-1
      - {type: text, id: sign, text: To the lake, x: 0.85, y: 0.15}
      - type: character
        character: ben
        x: -0.2
        depth: 2.0
        acts:
          - {go: {x: 0.3, depth: 0.0}, face: half-right}
          - {line: walk-1, look: {x: 0.6, y: 0.4, depth: 1.0}, expression: surprised}
          - {line: walk-1, after: 1.5, action: point, look: sign, hands: {left: open}}
    lines:
      - {id: walk-1, text: "Then Max takes a walk.", recording: {file: recordings/walk-1.wav, by: ann}}
  - id: lake
    environment: lake@v1
    camera:
      - {frame: wide, follow: true}
      - {line: lake-1, after: 0.5, frame: medium, show: [ben, jetty], seconds: 2.0}
    situations:
      - {holds: [cold, dark]}
      - {line: lake-1, after: 1.0, holds: [joyful], who: [ben]}
    elements:
      - type: character
        character: ben
        place: shore
        outfit: summer
        accessories: [sunglasses]
        holds: {right: lantern}
        acts:
          - {go: jetty, look: boat}
          - {line: lake-1, go: {across: 2.5, depth: 0.5}, look: {across: 3.0, depth: 6.0}}
      - {type: character, id: twin, character: ben, across: -1.5, depth: 1.0, lively: 0.5}
      - type: character
        character: rex
        across: -2.5
        acts:
          - {follow: {who: ben, distance: 1.2}}
          - {line: lake-1, after: 1.0, action: bark, sound: bark}
    lines:
      - {id: lake-1, speaker: ben, text: "Look, there is the boat."}
    ambience: {asset: waves, gain: 0.15}
    footsteps: {asset: gravel, gain: 0.25}
    sounds:
      - {line: lake-1, after: 1.5, asset: splash, gain: 0.5}
```

## Project 🗂️

The top level of the file.

| Field | Type | Default | Description |
|---|---|---|---|
| `format` | [Format](#format-) | required | Size and frame rate of the video. |
| `loudness` | [Loudness](#loudness-) | all defaults | Loudness targets of the final mix. |
| `seed` | integer, 0 or more | `0` | Seed of blinks, breaths, and what 3D characters do on their own. |
| `voices` | mapping of id to [Voice](#voices-) | `{}` | Voices by id, for lines and characters. |
| `people` | mapping of id to [Person](#people-) | `{}` | People by id, who speak in recordings. |
| `speech` | [Speech](#speech-) | all defaults | Silence trimming of every spoken take. |
| `timeline` | [Timeline](#timeline-) | all defaults | Gaps between the lines and scenes of the timeline. |
| `characters` | mapping of id to [Character](#characters-) | `{}` | Characters by id, for lines and elements. |
| `assets` | mapping of id to [path](#assets-) | `{}` | Files by id, as paths relative to the project file. |
| `music` | [Music](#music-) | `null` | Background music; null means a voice-only mix. |
| `alignment` | [Alignment](#alignment-) | all defaults | Transcription of every take into timed script words. |
| `captions` | [Captions](#captions-) | all defaults | Layout of the caption files and burned-in captions. |
| `verification` | [Verification](#verification-) | all defaults | Tolerances and thresholds of animonio verify. |
| `scenes` | list of [Scene](#scenes-), at least one | required | Scenes in playing order. |

## Format 📐

| Field | Type | Default | Description |
|---|---|---|---|
| `width` | even integer, 2 to 8192 | required | Video width in pixels, an even number. |
| `height` | even integer, 2 to 8192 | required | Video height in pixels, an even number. |
| `fps` | integer, 1 to 120 | required | Frames per second. |

## Loudness 🔊

The `loudness` section sets the targets that [animonio mix](mix.md#loudness-) normalises the final mix to.

| Field | Type | Default | Description |
|---|---|---|---|
| `integrated_lufs` | number, -70 or more and below 0 | `-16.0` | Integrated loudness target in LUFS. |
| `true_peak_dbtp` | number, -20 to 0 | `-1.5` | True-peak ceiling in dBTP. |

## Voices 🎙️

Each entry under `voices` selects a voice of a speech engine; switching a voice's engine changes nothing else in the file.

| Field | Type | Default | Description |
|---|---|---|---|
| `engine` | id | required | Id of the speech engine that serves the voice. |
| `model` | one word | required | Model the engine speaks with. |
| `voice` | one word | required | Voice name inside the model. |
| `settings` | mapping of word to string, number, or boolean | `{}` | Engine-specific settings, passed to the engine unchanged. |

The engines file of [animonio speak](speech.md) says where each engine runs and which engine model each model name means.

## People 👥

Each entry under `people` is somebody whose voice is heard in a [recording](#recordings), you included.

| Field | Type | Default | Description |
|---|---|---|---|
| `name` | text, not blank | required | Name of the person. |
| `agreed_to` | text, not blank | required | What the person agreed that the recordings are used for. |

## Speech 🔇

The `speech` section sets how [animonio speak](speech.md#silence-trimming-) trims every take.

| Field | Type | Default | Description |
|---|---|---|---|
| `silence_dbfs` | number, -96 or more and below 0 | `-50.0` | Level in dBFS below which a take counts as silent. |
| `max_pause` | number above 0, at most 10 | `0.5` | Longest pause kept inside a take, in seconds; longer pauses shrink to it. |

## Timeline ⏱️

The `timeline` section sets the gaps that [animonio timeline](timeline.md#layout-rules-) leaves between lines and scenes.

| Field | Type | Default | Description |
|---|---|---|---|
| `line_gap` | number, 0 to 10 | `0.35` | Silence between consecutive lines of a scene, in seconds. |
| `scene_gap` | number, 0 to 10, above `line_gap` | `0.8` | Silence across a scene change, in seconds; larger than line_gap. |

## Characters 🧑

Each entry under `characters` names a frozen character and the voice it speaks with; the id of the entry is the name that lines and elements use.

| Field | Type | Default | Description |
|---|---|---|---|
| `ref` | `<id>@v<N>` | required | Frozen character version, such as max@v2, or companions/rex@v1 for a companion. |
| `voice` | voice id | `null` | Id of the voice the character speaks with; null for one without lines, or whose lines are all recordings. |
| `outfit` | id | `null` | Outfit a 3D character wears; null means the first one it has. |
| `accessories` | list of accessory ids | `null` | Accessories a 3D character wears; null means those of the outfit it wears. |

[Outfits and accessories](character-format.md#outfits-file-) hold for the whole video, and a [character element](#character-elements) can change both for its scene.
`accessories: []` takes every accessory off.
Two entries MAY name the same frozen version, for example to show two of the same character with different voices.

## Assets 🖼️

Each entry under `assets` maps an id to a file path relative to the project file, such as `office: assets/backgrounds/office.svg`.
The path MUST name an existing file inside the project file's directory.

## Music 🎵

The `music` section names the bed that [animonio mix](mix.md#music-) loops or trims to the timeline, fades out, and ducks under the voice; the default `gain` of 0.25 puts it 12 dB under the voice before ducking.

| Field | Type | Default | Description |
|---|---|---|---|
| `asset` | asset id | required | Id of the audio asset. |
| `gain` | number above 0, at most 1 | `0.25` | Linear level of the music relative to the voice, before ducking under it. |
| `bpm` | number above 0, at most 300 | `null` | Tempo in beats per minute that scene ends snap to; null skips snapping. |

## Alignment 🎯

The `alignment` section sets how [animonio captions](captions.md#alignment-) turns every take into timed script words.

| Field | Type | Default | Description |
|---|---|---|---|
| `language` | two lowercase letters | `null` | ISO 639-1 code of the narration language, such as en, passed to the transcriber; null lets it detect the language. |
| `max_word_error_rate` | number, 0 to 1 | `0.3` | Highest word error rate of a take against its line before it is reported as a likely bad take. |

## Captions 💬

The SRT and WebVTT files that [animonio captions](captions.md#caption-files-) writes always follow these limits; `burn_in` also draws the captions into the video, where `enter` and `exit` animate every cue (see [composition.md](composition.md#motion-library-)).

| Field | Type | Default | Description |
|---|---|---|---|
| `burn_in` | boolean | `false` | Whether the captions are also drawn into the video. |
| `max_chars_per_line` | integer, 10 to 80 | `42` | Most characters on one caption line. |
| `max_lines_per_cue` | integer, 1 to 3 | `2` | Most lines in one caption cue. |
| `enter` | enter animation id | `null` | Motion-library animation that brings every burned-in caption in; null cuts it in. |
| `exit` | exit animation id | `null` | Motion-library animation that takes every burned-in caption out; null cuts it out. |

## Verification ✅

The `verification` section sets how far [animonio verify](verify.md#checks-) lets the rendered video miss the loudness targets and how long it may go without speech outside scenes without lines.

| Field | Type | Default | Description |
|---|---|---|---|
| `integrated_tolerance` | number, 0 to 10 | `1.0` | Most LU the integrated loudness may miss its target by. |
| `true_peak_tolerance` | number, 0 to 10 | `0.5` | Most dB the true peak may rise above its ceiling. |
| `warn_silence` | number above 0, at most 60 | `1.2` | Longest stretch without speech that passes without a warning, in seconds. |
| `fail_silence` | number above 0, at most 60, above `warn_silence` | `2.5` | Longest stretch without speech that passes, in seconds; longer than warn_silence. |

## Scenes 🎞️

A scene lasts as long as its lines and their holds, and at least `min_duration`; a scene without lines, such as a music-only scene, lasts exactly `min_duration`.
[animonio timeline](timeline.md#layout-rules-) adds the gaps between lines and scenes and snaps scene ends to the half beats of the music.

| Field | Type | Default | Description |
|---|---|---|---|
| `id` | id | required | Scene id, unique in the project. |
| `environment` | `<id>@v<N>` | `null` | Frozen environment version around the scene, such as forest@v2; null means none. |
| `camera` | list of [Shot](#shots) | `[]` | What the camera does in the environment, in any order; it stands still before the first shot. |
| `background` | asset id | `null` | Id of the image asset behind the scene; null means no image. |
| `background_video` | [Clip](#clips-) | `null` | Clip behind the scene; set it, background, or environment, only one. |
| `situations` | list of [Setting](#situations) | `[]` | Situations that the 3D characters are in, in any order; calm at first. |
| `min_duration` | number, 0 or more | `0.0` | Shortest scene length in seconds; above 0 for a scene without lines. |
| `elements` | list of [elements](#elements-) | `[]` | On-screen elements, the first drawn at the back. |
| `lines` | list of [Line](#lines-) | `[]` | Dialogue lines, spoken in order. |
| `ambience` | [Ambience](#ambience) | `null` | Sound of the place, looped through the scene; null means none. |
| `footsteps` | [Footsteps](#footsteps) | `null` | Step that every 3D character makes when a foot comes down on its way; null means none. |
| `sounds` | list of [Sound](#sounds) | `[]` | Sound effects of the scene, in any order. |

### Ambience

The sound of the place that a scene happens in, such as wind, waves, or a street.
[animonio mix](mix.md#ambience-) loops it for the whole scene, fades it over into the ambience of the next scene, and ducks it under the voice; the default `gain` of 0.15 puts it 16 dB under the voice before ducking.

| Field | Type | Default | Description |
|---|---|---|---|
| `asset` | asset id | required | Id of the audio asset. |
| `gain` | number above 0, at most 1 | `0.15` | Linear level of the ambience relative to the voice, before ducking under it. |

Scenes in a row with the same `asset` and `gain` share one ambience, which goes on through the cut.
A sound whose end fits its start loops without a seam.

### Footsteps

The sound of one step, heard whenever a foot of a [3D character](character-format.md#3d-characters-) comes down while it walks or runs; name another sound for another ground.

| Field | Type | Default | Description |
|---|---|---|---|
| `asset` | asset id | required | Id of the audio asset with one step. |
| `gain` | number above 0, at most 1 | `0.25` | Linear level of a step; 1 is about as high as the voice at its loudest. |

The times are those at which the picture shows the foot touch the ground, so nothing has to be set.
The step starts with the file, so trim the silence before it.
All 3D characters of the scene make the same sound, and turning on the spot, jumping, and the other actions make none; give those a [sound effect](#sounds).

### Sounds

A sound effect plays once, from one moment on.

| Field | Type | Default | Description |
|---|---|---|---|
| `line` | line id | `null` | Scene line from whose start it counts; null means the scene start. |
| `after` | number, 0 or more | `0.0` | Seconds from there until it plays. |
| `asset` | asset id | required | Id of the audio asset. |
| `gain` | number above 0, at most 1 | `0.5` | Linear level of the sound; 1 is about as high as the voice at its loudest. |

```yaml
sounds:
  - {asset: door}
  - {line: walk-1, asset: splash}
  - {line: walk-1, after: 0.8, asset: bark, gain: 0.3}
```

It plays to its end, also beyond the end of its scene, and stops with the video.
A sound that starts after its scene has ended is an error of [animonio mix](mix.md), because only the timeline knows it.

### Shots

A scene in an [environment](../guides/building-environments.md) has a camera, and a shot says what it does from one moment on.
Without a shot, the camera stands where it stands in a scene without an environment.

| Field | Type | Default | Description |
|---|---|---|---|
| `line` | line id | `null` | Scene line from whose start it counts; null means the scene start. |
| `after` | number, 0 or more | `0.0` | Seconds from there until it starts. |
| `frame` | `wide`, `medium`, or `close` | `null` | How much of its characters it shows: wide from the hair to the feet, medium from the hair to the hips, close from the hair to the chest; null keeps the frame of the shot before, and wide for the first. |
| `show` | list of 3D characters, places, and things | `[]` | What it shows: names of 3D characters, and of places and things of the environment; empty keeps those of the shot before, and every 3D character for the first. |
| `follow` | boolean | `false` | Whether the camera moves along with what it shows. |
| `seconds` | number, 0 to 60 | `1.5` | Seconds that the camera takes to get there; 0 cuts to it. |

```yaml
camera:
  - {frame: wide, show: [max], follow: true}
  - {line: walk-1, frame: medium, show: [max, mia], seconds: 2}
  - {line: walk-2, after: 0.5, frame: close, show: [mia], seconds: 0}
```

- **Framing:** the camera goes as near as it can while it shows everything that the shot names. A thing counts from its top, as a character does from its hair, and a place counts like a child who stands there.
- **Four legs:** a companion carries its head low, so a medium shot of one reaches down to its lower legs, and a close one to its chest.
- **Panning and zooming** are shots that show something else or another frame: the camera moves there softly in `seconds`. It never turns, so upright things stay upright.
- **A shot at the start of the scene** is there from the first frame.
- **A wide shot that does not follow** shows the whole way that its characters walk until the next shot, so it stands farther back.
- **A medium or close shot that does not follow** shows its characters where they are when the camera arrives. Someone who then walks away leaves the picture.
- **Following** smooths out the small moves of the body.
- **Captions:** with `captions.burn_in`, a wide shot keeps the feet above them.
- **Texts, images, videos, and captions** keep their place on the screen, and so do characters that are not 3D.
- **The edge:** a shot that would show something beyond the environment is an error that names the scene and the edge. Use a nearer frame, `follow`, or a wider environment.

A shot that starts after the scene has ended is an error of [animonio compose](composition.md), because only the timeline knows it.

### Situations

A situation says how the [3D characters](character-format.md#3d-characters-) of the scene hold themselves, walk, look around, and feel while no act asks anything else of them.
[writing-situations.md](../guides/writing-situations.md#the-library-) lists the situations `calm`, `joyful`, `cold`, `dark`, `steep`, `tired`, and `unwell`, and says what a character does on its own in each.
Situations of [your own](../guides/writing-situations.md#where-own-situations-lie) are named in the same way.

| Field | Type | Default | Description |
|---|---|---|---|
| `line` | line id | `null` | Scene line from whose start it counts; null means the scene start. |
| `after` | number, 0 or more | `0.0` | Seconds from there until it starts. |
| `holds` | list of situations, at least one | required | Situations that hold together from then on, such as cold and dark. |
| `who` | list of 3D characters | `[]` | Names of the 3D characters that it is for; empty means all of them. |

```yaml
situations:
  - {holds: [cold, dark]}
  - {line: walk-1, after: 2, holds: [cold, dark, tired], who: [max]}
  - {line: walk-2, holds: [joyful]}
```

- **A later setting replaces** the earlier one for the characters that it is for, so it names again whatever still holds.
- **A setting at the start of the scene** already holds in its first frame; a later one changes the character over within 1.5 seconds.
- **The next scene** starts calm again.
- **What an act names wins** for as long as it lasts, and `lively` turns a character's own movements down or off.

A setting that starts after the scene has ended is an error of [animonio compose](composition.md), because only the timeline knows it.

## Lines 🗣️

A line is spoken by a character through `speaker`, which also moves the character's mouth (see [lipsync.md](lipsync.md)), or narrated by a voice through `voice`; it sets exactly one of the two.
A line with a `recording` MAY leave both out, for a narrator who is only heard in recordings.

| Field | Type | Default | Description |
|---|---|---|---|
| `id` | id | required | Line id, unique in the project. |
| `text` | text, not blank | required | Words to speak. |
| `speaker` | character id | `null` | Id of the character who speaks the line; set it or voice, not both. |
| `voice` | voice id | `null` | Id of the voice that narrates the line; set it or speaker, not both. |
| `recording` | [Recording](#recordings) | `null` | Recording of the line, which then needs no voice; null means that a speech engine speaks it. |
| `hold` | number, 0 or more | `0.0` | Silence after the line, in seconds. |

### Recordings

A recording of a real voice takes the place of the speech engine for its line; [speech.md](speech.md#recordings-) says how to make one and what happens to it.
The `text` of the line is what the recording says, because the captions and the mouth follow it.

| Field | Type | Default | Description |
|---|---|---|---|
| `file` | path | required | Sound file, as a path relative to the project file. |
| `by` | person id | `null` | Id of the person who speaks in it; a recording without one is refused. |

## Elements 🧩

An element is a character, an image, a video, or a text on screen, chosen by its `type`.
Without `from_line` and `until_line`, an element is on screen for the whole scene.
[animonio compose](composition.md) draws characters, images, and videos at their own pixel size and checks that the bundled font has every character of every text.

### Common Element Fields

| Field | Type | Default | Description |
|---|---|---|---|
| `id` | id | `null` | Name that a face or a look of the same scene uses; null leaves a character the id of its character, and other elements without one. |
| `x` | number, 0 to 1 | `0.5` | Horizontal centre of the element, 0 at the left edge, 1 at the right. |
| `y` | number, 0 to 1 | `0.5` | Vertical centre of the element, 0 at the top edge, 1 at the bottom. |
| `enter` | enter animation id | `null` | Motion-library animation that brings the element in; null cuts it in. |
| `exit` | exit animation id | `null` | Motion-library animation that takes the element out; null cuts it out. |
| `from_line` | line id | `null` | Scene line whose start shows the element; null means the scene start. |
| `until_line` | line id | `null` | Scene line whose end hides the element; null means the scene end. |

### Character Elements

| Field | Type | Default | Description |
|---|---|---|---|
| `x` | number, -1 to 2 | `0.5` | Horizontal centre of the character before the camera moves, 0 at the left edge, 1 at the right; beyond them it is outside the video. |
| `across` | number, -40 to 40 | `null` | Metres that a 3D character stands to the right of the middle; null means x. |
| `depth` | number, -1.5 to 20 | `0.0` | Metres that a 3D character stands behind the front line. |
| `place` | place of the environment | `null` | Place of the environment where a 3D character stands; null means x or across, and depth. |
| `type` | `character` | required | Always character. |
| `character` | character id | required | Id of the character. |
| `outfit` | id | `null` | Outfit a 3D character wears in this scene; null means that of the project. |
| `accessories` | list of accessory ids | `null` | Accessories a 3D character wears in this scene; null means those of the project. |
| `holds` | mapping of `left` or `right` to id | `{}` | Thing a 3D character holds in each hand for the whole scene. |
| `acts` | list of [Act](#acts) | `[]` | What a 3D character does during the scene, in any order. |
| `lively` | number, 0 to 1 | `1.0` | How much a 3D character does on its own besides its acts, from 0 for nothing to 1. |
| `pose` | id | `null` | Pose the character starts in; null means its default pose. |
| `poses` | mapping of line id to id or null | `{}` | Pose the character switches to at the start of each named scene line; null returns to its default pose. |
| `turn` | [Turn](#turns) | all defaults | Angles a puppet character starts at; all 0 faces the viewer. |
| `turns` | mapping of line id to [Turn](#turns) | `{}` | Angles a puppet character turns to at the start of each named scene line. |

A pose names the character's layer `poses/<pose>`; its default pose is its `body` layer.
`turn` and `turns` move the head and body of a [puppet](character-format.md#puppet-characters-), which eases to each new turn over the first 0.4 seconds of its line; they are an error for any other kind of character.

A [3D character](character-format.md#3d-characters-) stands on the ground, so `x` or `across` and `depth` say where, or the `place` of an environment, and it has no `y`, `pose`, or `turn`.
Only a 3D character has `across`, `depth`, `place`, `outfit`, `accessories`, `holds`, `acts`, and `lively` and may stand beside the video, with `x` below 0 or above 1.
In an environment, `x` counts from where the camera stands before it moves; `across` and `place` stay right wherever the camera is, so use them there.

When neither the scene nor the project names `accessories`, the character wears those that belong to its outfit.
`holds` names [things to hold](character-format.md#things-to-hold-) of the character, such as `holds: {right: flag}`.
The hand keeps the shape that the thing asks for, during every action, so an act MUST NOT name another `hands` shape for it.

### Acts

An act says what a 3D character does from one moment on.
A scene without acts leaves it standing and facing the viewer, where it breathes, blinks, speaks its lines, and does what its [situation](#situations) has it do on its own.

| Field | Type | Default | Description |
|---|---|---|---|
| `line` | line id | `null` | Scene line from whose start it counts; null means the scene start. |
| `after` | number, 0 or more | `0.0` | Seconds from there until it starts. |
| `action` | action id | `null` | Action that the character plays; walk, run, or trot only with go. |
| `go` | place of the environment or [Place](#places) | `null` | Place that the character goes to, or the name of a place of the environment; it walks unless action is run or trot. |
| `face` | direction, name, or [Place](#places) | `null` | Where the body turns: viewer, left, half-left, half-right, right, away, the name of an element or of a place or thing of the environment, or a place; with go, once it is there. |
| `look` | direction, name, or [Spot](#spots) | `null` | Where the head and the eyes turn: ahead, viewer, the name of an element or of a place or thing of the environment, or a place. |
| `expression` | expression id | `null` | Expression of the character; neutral takes it off again. |
| `hands` | mapping of `left` or `right` to hand shape id or null | `{}` | Hand shape of each hand; null leaves the hand to the action again. |
| `follow` | [Follow](#following) | `null` | Whom a character on four legs follows, until it goes somewhere, follows somebody else, or plays an action that lasts. |
| `sound` | sound id | `null` | Sound of the 3D character that it makes, such as bark. |

An act needs at least one of `action`, `go`, `face`, `look`, `expression`, `hands`, `follow`, and `sound`, and one with `follow` has no `action`, `go`, or `face`.

```yaml
acts:
  - {go: {x: 0.3, depth: 0}, face: mia, look: mia}
  - {line: walk-1, expression: happy}
  - {line: walk-1, after: 0.5, action: wave, hands: {right: open}}
```

- **Actions** are the ones of the [library](../guides/writing-actions.md#the-library-) and those of [your own](../guides/writing-actions.md#where-own-actions-lie), for the skeleton of the character. An action that plays once goes over to `idle` at its end, but `sit` and `point` keep their last pose until the next action or walk; `idle` ends them. `celebrate` goes on until then as well.
- **Going:** the character turns to its goal with steps of its own, walks or runs there in a straight line at the speed of the action, and stops. It then turns to its `face`; without one, it turns to the direction it had before, at first the viewer.
- **Waiting:** an action, a walk, or a turn waits until the walk before it is over, and a walk or a turn also until the turn before it is, so an act can start later than its time. An expression, a look, and a hand shape never wait.
- **The first frame:** an act at the start of the scene, or one from before the character comes on screen, already holds in its first frame; only a walk begins there. The character then sits, for example, and does not sit down.
- **Tail and ears:** `wag` moves the tail on top of whatever else a character on four legs does, until `tail-still`, so it can wag while it walks, sits, or barks.
- **Sounds:** a character makes a sound of its own `character.yml` once, at its natural loudness beside the [sound effects](#sounds), and its mouth opens with it. An action makes no sound by itself, so an act that barks names both: `{action: bark, sound: bark}`.
- **Nobody makes way:** characters walk through each other and through elements, so give the paths different depths. Only a companion that [follows](#following) somebody goes around the others.
- **Looks** follow a character that moves and go as far as the neck and the eyes reach. What lies behind the character is not looked at. A look holds until the next one, and `look: ahead` lets the character look around on its own again, as `expression: neutral` gives it back the face of its situation.
- **Talking to each other:** `half-left` and `half-right` show both faces to the viewer, while `face: mia` shows them from the side.
- **Hands:** a hand shape holds during every action until another act changes it.

An act that starts after the character has left the screen is an error of [animonio compose](composition.md), because only the timeline knows it.

### Following

A companion on four legs follows a 3D character of the scene: it sets off when that character has gone too far, walks, trots, or runs as fast as it needs to, and stops beside or behind it when it stops.

| Field | Type | Default | Description |
|---|---|---|---|
| `who` | 3D character | required | Name of the 3D character that it follows. |
| `distance` | number, 0.4 to 5 | required | Metres that it stays from that character; it comes closer where a situation says so. |

```yaml
acts:
  - {after: 0.5, follow: {who: max, distance: 1}}
  - {line: walk-1, action: bark, sound: bark}
  - {line: walk-2, action: sit}
```

- **It goes on following** after a turn and after an action that ends, such as `bark`. A `go` or an action that lasts, such as `sit`, ends it until the next `follow`.
- **It walks through nobody:** it goes around the characters and around the things of the environment that stand on the ground, waits, or steps aside before somebody reaches it. Where a crowded scene leaves no such way, it takes the one that keeps the most distance, so give the paths some room.
- **Others do not make way for it**, because their paths are what their acts say, except a companion further down in the `elements`, which goes around the ones above it.
- **Nobody follows in a circle:** two companions that follow each other are an error.
- **It keeps an eye on that character:** it looks at it and stays nearer to one that is tired or unwell, as its [situation](../guides/writing-situations.md#following-) says.

### Places

A place on the ground, with exactly one of `x` and `across`.

| Field | Type | Default | Description |
|---|---|---|---|
| `x` | number, -1 to 2 | `null` | How far across the video it is before the camera moves, 0 at the left edge, 1 at the right; set it or across, not both. |
| `across` | number, -40 to 40 | `null` | How far across it is, in metres to the right of the middle. |
| `depth` | number, -1.5 to 20 | `null` | Metres behind the front line; null means the depth of the character. |

At depth 0, the front line, the video shows about 1.4 metres from top to bottom, so a child fills most of it.
A character at depth 1 is about three quarters as tall on screen, at depth 3 half as tall, and at depth 10 a quarter; nearer than the front line it grows, and the video cuts it off.

### Spots

A place that a character looks at, which can be above the ground.

| Field | Type | Default | Description |
|---|---|---|---|
| `x` | number, -1 to 2 | `null` | How far across the video it is before the camera moves, 0 at the left edge, 1 at the right; set it or across, not both. |
| `across` | number, -40 to 40 | `null` | How far across it is, in metres to the right of the middle. |
| `depth` | number, -1.5 to 20 | `null` | Metres behind the front line; null means the depth of the character. |
| `y` | number, 0 to 1 | `null` | How far down the video it is before the camera moves, 0 at the top edge, 1 at the bottom; null means the height of the character's eyes. |

### Turns

| Field | Type | Default | Description |
|---|---|---|---|
| `head_yaw` | number, -30 to 30 | `0.0` | Degrees the head turns towards the right edge of the video. |
| `head_pitch` | number, -30 to 30 | `0.0` | Degrees the head tilts up. |
| `head_roll` | number, -30 to 30 | `0.0` | Degrees the head leans towards the right edge of the video. |
| `body_yaw` | number, -10 to 10 | `0.0` | Degrees the body turns towards the right edge of the video. |
| `body_pitch` | number, -10 to 10 | `0.0` | Degrees the body leans back. |
| `body_roll` | number, -10 to 10 | `0.0` | Degrees the body leans towards the right edge of the video. |

### Image Elements

| Field | Type | Default | Description |
|---|---|---|---|
| `type` | `image` | required | Always image. |
| `asset` | asset id | required | Id of the image asset. |

### Video Elements

A video element is a [clip](#clips-) with the common element fields.

| Field | Type | Default | Description |
|---|---|---|---|
| `asset` | asset id | required | Id of the video asset. |
| `after_end` | `hold` or `loop` | `"hold"` | What follows when the clip ends before its time on screen: hold keeps its last frame, and loop starts it again. |
| `type` | `video` | required | Always video. |

### Text Elements

| Field | Type | Default | Description |
|---|---|---|---|
| `type` | `text` | required | Always text. |
| `text` | text, not blank | required | Text to show. |

## Clips 🎥

A clip shows a video asset, as a scene's `background_video` or as a [video element](#video-elements).

| Field | Type | Default | Description |
|---|---|---|---|
| `asset` | asset id | required | Id of the video asset. |
| `after_end` | `hold` or `loop` | `"hold"` | What follows when the clip ends before its time on screen: hold keeps its last frame, and loop starts it again. |

- A clip starts with its first frame when it comes on screen, and a clip longer than its time on screen is cut.
- Its frame rate need not match the video's: every frame of the video shows the picture the clip shows at that instant.
- Every format that FFmpeg reads works, such as H.264 in MP4 and VP9 in WebM; the transparent parts of a WebM clip with an alpha channel show what is behind it.
- The sound of a clip is ignored; the [mix](mix.md) holds only the spoken lines and the music.
