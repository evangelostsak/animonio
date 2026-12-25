# Building an Environment 🌲

An environment is a place that scenes happen in, such as a forest: a flat ground, a wall at its back, a light, and the things that stand on it.
[3D characters](../reference/character-format.md#3d-characters-) stand and walk between these things, and the camera of a scene moves through it.
A project names a frozen version, such as `environment: forest@v1`, and [project-format.md](../reference/project-format.md#shots) says what its camera does.

`environments/forest/` is the public example, and `examples/forest-walk/` a project that plays in it; the sounds of a place belong to the scenes of a project, as their [ambience](../reference/project-format.md#ambience) and [footsteps](../reference/project-format.md#footsteps).

## Your First Own Environment ✏️

These steps turn the forest into an evening forest and let a film happen in it.
They need the stack of the [quick start](start/quick-start.md) and `WORKSPACE`, which names your [workspace](workspaces.md).

1. Copy the forest, and delete the frozen version of the copy:

   ```bash
   cp --recursive $WORKSPACE/environments/forest $WORKSPACE/environments/evening-forest
   rm --recursive $WORKSPACE/environments/evening-forest/v1
   ```

2. In `$WORKSPACE/environments/evening-forest/environment.yml`, change the light of the sun, the ground, and the sky:

   ```yaml
   name: Evening forest
   ground: {colour: "#4f6b52"}
   backdrop: {colour: "#e8a06a"}
   light:
     side: 80
     height: 20
     colour: "#ffb070"
   ```

   These lines replace those with the same names, and everything else stays.
   Without `picture`, the ground and the backdrop show their colour alone.
3. Check it, and freeze it, so that films can use it:

   ```bash
   uv run animonio environment validate --environments $WORKSPACE/environments evening-forest
   uv run animonio environment freeze --environments $WORKSPACE/environments evening-forest
   ```

4. In `$WORKSPACE/projects/forest-walk/project.yml`, write `environment: evening-forest@v1` instead of `environment: forest@v1` in every scene.
5. Render the project:

   ```bash
   make render PROJECT=forest-walk
   ```

### Did It Work?

In `$WORKSPACE/videos/forest-walk.mp4`, the two dummies walk under an orange sky.
If something else happened, look it up in [Problems](start/problems.md).

## Files 🗂️

```text
environments/<id>/
├── environment.yml         the ground, the light, the places, and the things
├── models/build.py         the Blender script that writes every model
├── models/<name>.glb
├── pictures/<name>.svg     or .png or .webp
├── pictures/<name>.yml     the record of what made it
├── clips/<name>.mp4        or .mov, .mkv, or .webm, with its record <name>.yml
├── clips/<name>/           or a folder of frames, with its record made.yml
└── v<N>/                   every frozen version
```

Only the files that `environment.yml` names are checked, frozen, and drawn.

## Commands 🛠️

An environment of your own lives in `environments/` of your [workspace](workspaces.md), which `WORKSPACE` names:

```console
make environment-build ENVIRONMENT=old-mill
uv run animonio environment validate --environments $WORKSPACE/environments old-mill
uv run animonio environment freeze --environments $WORKSPACE/environments old-mill
```

- `make environment-build` runs `models/build.py` with the pinned Blender package, as [make character-build](modelling-characters.md#the-model-) does, and gives it the folder of the models as its only argument.
- `animonio environment validate` reports every problem with its file. It reads the clips with ffprobe, so an environment with clips needs FFmpeg, which the `app` image ships.
- `animonio environment freeze` checks the same, copies the files into the next `v<N>/`, and writes its `manifest.yml`. A frozen version never changes; a change needs a new version.
- Both read the folder `environments/` unless `--environments <dir>` names another one.

`make render` copies the frozen versions into the local stack, and `make environment-deploy` copies them to a server (see [workspace.md](../deployment/workspace.md)).
There is no contact sheet of an environment.

## Measures 📏

Everything is measured in metres from the middle of the front line, which is where a character with `depth: 0` stands.

- `across` counts to the right, and to the left below 0.
- `depth` counts away from the viewer, and towards the viewer below 0.
- The ground is flat and lies at the height 0.

A child is about 1.2 metres tall.
Before the camera moves, the video shows about 1.4 metres from top to bottom at the front line and more behind it.

## Environment 🏞️

`environment.yml` holds:

| Field | Type | Default | Description |
|---|---|---|---|
| `name` | text, not blank | required | Display name of the environment. |
| `edges` | [Edges](#edges) | required | How far the environment reaches. |
| `ground` | [Ground](#ground) | required | The flat ground, at the height 0. |
| `backdrop` | [Backdrop](#backdrop) | required | The upright wall at the back edge. |
| `light` | [Light](#light) | required | The light on the characters and the models. |
| `places` | mapping of id to [Place](#places) | `{}` | Named places on the ground, for acts and the camera. |
| `things` | mapping of id to [Thing](#things) | `{}` | Things that stand in the environment, by name. |

```yaml
name: Clearing
edges: {left: 8, right: 8, back: 8, front: 2.5, top: 6.4}
ground: {colour: "#86b872", picture: path}
backdrop: {colour: "#a8d2e6", picture: hills}
light:
  side: 40
  height: 48
  colour: "#fff1d6"
  strength: 2
  sky: "#ffffff"
  bounce: "#d9e4bd"
  fill: 2
  shadow: 0.24
places:
  gate: {across: -2.6, depth: 0.6}
things:
  old-tree: {model: tree, across: -1.6, depth: 2.6, height: 3.2}
  bush: {model: bush, across: 1.75, depth: -0.7, height: 0.4, turn: 150}
  birds: {clip: birds, across: 2, depth: 6, height: 1, lift: 3, fps: 12}
```

### Edges

The camera MUST NOT show anything beyond the edges, so they decide how far it can go back and to the side.
`animonio validate` names a scene whose camera would show more and says by how much and at which edge.

| Field | Type | Default | Description |
|---|---|---|---|
| `left` | number above 0, at most 40 | required | Metres from the middle to the left edge. |
| `right` | number above 0, at most 40 | required | Metres from the middle to the right edge. |
| `back` | number above 0, at most 40 | required | Metres from the front line to the wall of the backdrop. |
| `front` | number above 0, at most 40 | required | Metres that the ground reaches before the front line. |
| `top` | number above 0, at most 40 | required | Height of the backdrop in metres. |

### Ground

| Field | Type | Default | Description |
|---|---|---|---|
| `colour` | `#rrggbb` | required | Colour of the ground, under its picture. |
| `picture` | id | `null` | Picture that covers the ground; null means no picture. |
| `tile` | number above 0, at most 40 | `null` | Width in metres of one copy of the picture, which then repeats; null stretches it over the whole ground. |

The upper edge of the picture lies at the back.
Without `tile`, a picture keeps its shape only when it is as wide for its height as the ground is for its length: `left` + `right` to `back` + `front`.

### Backdrop

| Field | Type | Default | Description |
|---|---|---|---|
| `colour` | `#rrggbb` | required | Colour of the wall at the back. |
| `picture` | id | `null` | Picture stretched over the whole wall; null means no picture. |

The picture keeps its shape when it is as wide for its height as the wall: `left` + `right` to `top`.

### Light

| Field | Type | Default | Description |
|---|---|---|---|
| `side` | number, -180 to 180 | required | Where the sun stands, in degrees: 0 on the side of the viewer, 90 at the right, -90 at the left, 180 at the back. |
| `height` | number, 15 to 90 | required | How high the sun stands, in degrees. |
| `colour` | `#rrggbb` | required | Colour of the sunlight. |
| `strength` | number, 0 to 5 | required | Strength of the sunlight. |
| `sky` | `#rrggbb` | required | Colour of the light from above. |
| `bounce` | `#rrggbb` | required | Colour of the light that the ground throws up. |
| `fill` | number, 0 to 5 | required | Strength of the light from above and below. |
| `shadow` | number, 0 to 1 | required | How dark the shadows on the ground are, from 0 to 1. |

- The light falls on characters and models. The ground, the backdrop, pictures, and clips keep their own colours, so paint them in the light of the scene.
- Characters and models throw a shadow on the ground, and it does not climb up a thing that it meets. Pictures and clips throw none.
- An evening is a second environment with the same things and another light.

### Places

A place gives a name to a point on the ground, for the `place` of a character, for `go`, `face`, and `look` of an act, and for the `show` of a shot.

| Field | Type | Default | Description |
|---|---|---|---|
| `across` | number, -40 to 40 | required | Metres to the right of the middle. |
| `depth` | number, -40 to 40 | required | Metres behind the front line. |

### Things

| Field | Type | Default | Description |
|---|---|---|---|
| `across` | number, -40 to 40 | required | Metres to the right of the middle. |
| `depth` | number, -40 to 40 | required | Metres behind the front line. |
| `model` | id | `null` | Model in models/ that it shows. |
| `picture` | id | `null` | Picture in pictures/ that it shows. |
| `clip` | id | `null` | Clip in clips/ that it shows. |
| `height` | number above 0, at most 40 | required | Height in metres that the model, picture, or clip is scaled to. |
| `lift` | number, 0 to 40 | `0.0` | Metres from the ground to its lower edge. |
| `turn` | number, -180 to 180 | `0.0` | Degrees it is turned towards the right edge of the video. |
| `fps` | number above 0, at most 120 | `null` | Frames per second of a clip that is a folder of frames. |
| `after_end` | `hold` or `loop` | `"loop"` | What follows when a clip ends before its scene: loop starts it again, and hold keeps its last frame. |

- A thing sets exactly one of `model`, `picture`, and `clip`, and several things MAY show the same one.
- Places and things lie within the edges. No two of them share a name, and none is called like a direction, such as `left` or `viewer`.
- What is nearer covers what is farther, characters included. A thing with a `depth` below 0 stands before the front line and passes quickly when the camera moves.
- Characters walk through things, so put their paths beside them.

## Models 🌳

One script writes every model of the environment.
It follows [the rules for the model of a character](modelling-characters.md#the-model-) where they fit:

- A model stands around the origin of its file, and its front looks along Blender's negative Y axis. Its lowest point is put on the ground, or `lift` above it.
- Its size in the file does not matter, because `height` scales it.
- Colours are plain materials. The extra property `shading` of an object can be `clean`, `soft`, or `flat`, as for a character.
- The script stores the release of Blender in the scene, with `bpy.context.scene["blender"] = bpy.app.version_string`, and exports with `export_extras=True`.
- Nothing in it depends on chance or on the clock, so it writes the same bytes every time.

## Pictures and Clips 🖼️

A picture stands upright and faces the front unless `turn` turns it.
An SVG is drawn at the size that it states, so state one that is large enough for the closest shot.

A clip is a video file, or a folder with the frames `<name>-1.png`, `<name>-2.png`, and so on, or the same as WebP, whose rate the thing gives in `fps`.
It starts with every scene that shows it.

[animonio generate](../../workflows/README.md) makes both: it writes its images as `<output>-1.png` onwards, with a `made.yml` beside them.

- **A picture:** copy the image to `pictures/<name>.png` and `made.yml` to `pictures/<name>.yml`.
- **A clip:** copy the whole folder to `clips/<name>/`.

### Records

Every picture and clip has a record of what made it, which `animonio environment freeze` copies into the manifest.

| Field | Type | Default | Description |
|---|---|---|---|
| `generated` | [Generated Record](#generated-records) | `null` | The run of animonio generate that made it. |
| `drawn` | text, not blank | `null` | Who or what made it, where no workflow did. |

A record sets exactly one of the two, such as `drawn: Written by hand as SVG`.

### Generated Records

`animonio generate` writes this part.

| Field | Type | Default | Description |
|---|---|---|---|
| `workflow` | one word | required | File name of the workflow declaration. |
| `sha256` | SHA-256 digest | required | SHA-256 digest of the workflow graph. |
| `models` | mapping of file name to SHA-256 digest | required | SHA-256 digest of every model file it loaded. |
| `seed` | integer, 0 or more | required | Seed it ran with. |
| `inputs` | mapping of id to string or number | required | Values it ran with; an uploaded file is named after its digest. |

## Manifest 🧊

`v<N>/manifest.yml` says what a frozen version holds and what made it.
Every command that uses the version checks its files against it.

| Field | Type | Default | Description |
|---|---|---|---|
| `environment` | id | required | Id of the frozen environment. |
| `version` | integer, 1 or more | required | Frozen version, such as 2 for forest@v2. |
| `animonio` | one word | required | Animonio version that froze the environment. |
| `models` | mapping of name to [Model Source](../reference/character-format.md#model-source) | required | What built each model, by its name. |
| `made` | mapping of path to [Record](#records) | required | What made each picture and clip, by the path of its record. |
| `files` | mapping of path to SHA-256 digest | required | SHA-256 digest of every frozen file by its path. |
