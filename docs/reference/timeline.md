# Timeline ⏱️

`animonio timeline` lays out every line and scene of a project file from the measured length of its takes, so the picture never cuts off a sentence or leaves dead air.
Lines carry no start times: their order, the take durations in `takes.json`, the line holds, the scene minimum lengths, and the music tempo decide every time.

## Command 🛠️

```text
$ animonio timeline --work build/intro project.yml
build/intro/timeline.json: 108 frames at 30 fps, scene steps changed first
```

- `--work` names the [work directory](speech.md#work-directory-) that `animonio speak` filled; the command reads its `takes.json` and writes `timeline.json` next to it.
- A line without a take in `takes.json` fails the run with the id of every such line.
- A project without lines needs no takes; the command then creates the work directory when it is missing.
- The report names the first scene, in playing order, whose start, end, or line times differ from the previous `timeline.json`, or says that no scene changed.
- A `timeline.json` whose content is damaged is replaced; the report says so and names the first scene, because nothing is left to compare with.
- A `timeline.json` that cannot be read or written, for example because of missing permissions, fails the run with the reason.

```text
$ animonio timeline --work build/intro project.yml
project.yml: no take in build/intro/takes.json for intro-2, steps-1; run animonio speak first
```

```text
$ animonio timeline --work build/intro project.yml
build/intro/timeline.json: 108 frames at 30 fps, replaced a damaged timeline.json, scene intro changed first
```

```text
$ animonio timeline --work build/intro project.yml
project.yml: build/intro/timeline.json cannot be read: Permission denied
```

## Layout Rules 📐

The [timeline section](project-format.md#timeline-) of the project file sets the gaps.

- Every time is a whole number of frames, and every length in seconds, such as a take duration, a hold, a gap, or a minimum, is rounded up to whole frames; less than half a millionth of a frame beyond a whole one is noise of the calculation and adds none.
- Inside a scene, each line starts `line_gap` after the end of the previous line and its `hold`.
- A scene ends half of `scene_gap` after its last line and that line's `hold`, and the next scene's first line starts so that the scene change leaves `scene_gap` of silence; a scene that runs longer, through its `min_duration` or a snap, leaves more.
- When `scene_gap` is an odd number of frames, the end of the scene gets the smaller half and the start of the next one the rest, such as 24 and 25 of 49 frames.
- In the first scene, and in a scene after one without lines, the first line starts after that same rest.
- A scene's first line never starts closer than `line_gap` to the start of its scene.
- A scene lasts at least its `min_duration`.
- When the music sets `bpm`, a scene with lines ends on the half beat nearest to that end that is neither earlier than the end of its last line and that line's `hold` nor shorter than its `min_duration`; half beats count from the start of the video, each on its nearest frame.
- Which half beat is nearest depends on its exact position and not on its frame: half beats of 6.25 frames lie at 218.75 and 225, on the frames 219 and 225, and a scene that would end at frame 222 ends at 225.
- Of two half beats that are equally near, the one with the even number counts: with half beats of 4 frames, a scene that would end at frame 46 ends at 48, on half beat 12, and not at 44, on half beat 11.
- A half beat exactly between two frames falls on the even one, such as 97.5 on 98 and 1112.5 on 1112.
- These positions are floating-point numbers, so a half beat whose length they cannot hold exactly, such as 8.8 frames, can miss a tie by a hair and count as the nearer or the farther one.
- A scene without lines, such as a music-only intro, lasts exactly its `min_duration`, at least one frame, and does not snap.
- Every scene starts where the previous one ends, and the video ends with the last scene.

## Timeline File 📄

```json
{
  "fps": 30,
  "frames": 108,
  "scenes": [
    {
      "id": "intro",
      "start": 0,
      "end": 54,
      "lines": [
        {
          "id": "intro-1",
          "start": 12,
          "end": 42
        }
      ]
    },
    {
      "id": "steps",
      "start": 54,
      "end": 108,
      "lines": [
        {
          "id": "steps-1",
          "start": 66,
          "end": 96
        }
      ]
    }
  ]
}
```

- `fps` is the frame rate of the project, and `frames` the length of the video in frames.
- Every `start` and `end` counts frames from the start of the video, and a span runs from its `start` frame up to, but not including, its `end` frame.
- A line's span covers its take; its `hold` and the gap after it are not part of it.
