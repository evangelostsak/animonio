# Lip Sync 👄

`animonio lipsync` times the mouth shapes of every line that a cutout, puppet, or 3D character speaks, so the character's mouth follows its take.
It runs [Rhubarb Lip Sync](https://github.com/DanielSWolf/rhubarb-lip-sync) on each take and writes the mouth cues of each line to its own cue file.

## Command 🛠️

```text
$ animonio lipsync --characters characters --work build/intro project.yml
build/intro/cues: 2 analysed, 0 from the cache
```

- `--characters` names the directory that holds the [frozen character versions](character-format.md#frozen-versions-) the project refers to, and `--work` names the work directory that `animonio speak` filled.
- A line gets mouth cues when its `speaker` is a character of kind `recipe`, `generated`, `puppet`, or `3d`; a narrated line and a line of a `portrait` character get none, because a talking portrait moves its mouth in its own video.
- Every speaking character's frozen version is verified against its manifest first, and the run fails with every problem and its file path when one is missing or changed.
- A line that needs mouth cues but has no take fails the run and names `animonio speak`.
- Rhubarb runs as `rhubarb` from `PATH`; the `app` image ships the pinned release. A missing `rhubarb`, another release than the pinned one, a failed analysis, or an answer without mouth cues fails the run with a message that names the line.

## Rhubarb 🍃

Animonio pins Rhubarb Lip Sync 1.14.0 and checks `rhubarb --version` before the first analysis of a run.
Every analysis runs with these options:

| Option | Value |
|---|---|
| `--recognizer` | `pocketSphinx`, Rhubarb's English recognizer |
| `--exportFormat` | `json` |
| `--dialogFile` | a file holding the line's script text, which Rhubarb uses as a hint for what is said |
| `--extendedShapes` | the optional mouth shapes the character has, out of `G`, `H`, and `X`, such as `GX`, or an empty value for none |

Without `X`, Rhubarb shows the closed mouth `A` at rest; the [layer contract](character-format.md#layers-) describes every shape.

## Work Directory 🗂️

```text
build/intro/
├── cache/cues/<key>.json
├── cache/cues/<key>.txt
└── cues/<line id>.json
```

- `cache/cues/` holds Rhubarb's answer for every analysed take, named by the SHA-256 key of the take's content, the line's script text, the character's extended shapes, the Rhubarb version, and the recognizer, next to the script text it got as its hint.
- A line whose key is in the cache runs no Rhubarb, so a second run with unchanged takes needs no `rhubarb` at all.
- `cues/` holds one file per line that needs mouth cues; a run removes the cue file of a line that no longer needs one.
- A cue file records the Rhubarb version and every mouth cue with its start and end in seconds from the start of the take; the cues follow each other without gaps and cover the whole take.
- [animonio compose](composition.md#characters-) shows the mouth layer of each cue from its start.

```json
{
  "rhubarb": "1.14.0",
  "cues": [
    {
      "start": 0.0,
      "end": 0.05,
      "shape": "X"
    },
    {
      "start": 0.05,
      "end": 0.27,
      "shape": "D"
    },
    {
      "start": 0.27,
      "end": 0.31,
      "shape": "C"
    }
  ]
}
```
