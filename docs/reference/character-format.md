# Character Format 🧑‍🎨

A character is a directory `characters/<id>/` that holds its definition in `character.yml`, its layers under `layers/`, and every frozen version as `v<N>/`; a recipe character also holds its `recipe.yml` (see [Recipes](#recipes-)), a generated character its `generation.yml` and what the generator made from it (see [Generated Characters](#generated-characters-)), and a puppet its rigged model under `puppet/` (see [Puppet Characters](#puppet-characters-)); a 3D character holds a model instead of layers (see [3D Characters](#3d-characters-)); the [Character Assistant](#character-assistant-) writes a recipe or a generation brief from your own words.
Every other kind of character, whether built from a recipe, generated, rigged as a puppet, or animated as a talking portrait, follows the same layer contract, and a 3D character follows a contract of bones and shape keys, so any character can be animated in any video.
A project names a frozen version as `<id>@v<N>`, such as `max@v2` (see [project-format.md](project-format.md#characters-)).
A companion, such as a dog that walks with the others, lives in `characters/companions/<id>/`: its id is `companions/<id>` in every command, and a project names it as `companions/<id>@v<N>`.
No character can have the id `companions`.
Your own characters live in `characters/` of your [workspace](../guides/workspaces.md): Make targets read them from the workspace that `WORKSPACE` names, and `animonio` commands from the directory that `--characters` names.

## Layout 🗂️

```text
characters/max/
├── character.yml
├── layers/
│   ├── body.svg
│   ├── head.svg
│   ├── eyes-open.svg
│   ├── eyes-closed.svg
│   ├── mouth/a.svg ... mouth/f.svg, and optionally mouth/g.svg, mouth/h.svg, mouth/x.svg
│   ├── poses/wave.svg
│   └── brows/raised.svg
└── v1/
    ├── manifest.yml
    ├── character.yml
    └── layers/
```

## Rules 📏

- Every character but a [3D one](#3d-characters-) provides the layers marked as required in [Layers](#layers-), whatever its `kind`.
- Every layer is a file of the character's `layer_format`: SVG, or PNG or WebP with an alpha channel.
- Every layer has the size of the character's `canvas`, so the layers line up without offsets; an SVG layer sets `width` and `height` in whole pixels.
- Every anchor lies on the canvas.
- A file under `layers/` that is no layer of the contract is rejected, so a misspelled layer never goes unnoticed.
- Only a character of kind `puppet` holds a `puppet/` directory, which MUST hold `model.inp` and MAY hold `live2d.zip` and nothing else (see [Puppet Characters](#puppet-characters-)).
- Pose and brow names are lowercase letters and digits joined by single hyphens, such as `point-left`.
- `character.yml` follows the same YAML rules as a project file: unknown fields, values of the wrong YAML type, and repeated keys are rejected.

## Commands 🛠️

Every command takes the directory that holds the characters with `--characters` and the character id.

| Command | Effect |
|---|---|
| `animonio character validate --characters <dir> <id>` | Checks the character and prints every problem with its file path |
| `animonio character sheet --characters <dir> --output <file.svg> <id>` | Writes a contact sheet that shows every mouth shape, open and closed eyes, every pose, and every brow; for a [3D character](#3d-characters-) it shows the model and runs in the `app` image |
| `animonio character freeze --characters <dir> <id>` | Stores the character as its next immutable version `v<N>/` and prints its reference |
| `animonio character build --characters <dir> --parts <dir> <id>` | Builds `character.yml` and every layer from the character's `recipe.yml` (see [Recipes](#recipes-)) |
| `animonio character random --characters <dir> --parts <dir> --seed <n> --voice <engine>/<model>/<voice> <id>` | Writes a `recipe.yml` picked at random from the parts library (see [Recipes](#recipes-)) |
| `animonio character generate --characters <dir> --engines <file> --workflows <dir> --seed <n> <id>` | Draws the candidate base images that the character's `generation.yml` asks for, with their review sheet (see [Generated Characters](#generated-characters-)) |
| `animonio character pick --characters <dir> <id> <candidate>` | Picks a candidate as the base of a generated character |
| `animonio character variants --characters <dir> --engines <file> --workflows <dir> --seed <n> [--only <layer>]... <id>` | Makes every layer of a generated character from its base, or makes the named variant layers again |
| `animonio character rig --characters <dir> --engines <file> <id>` | Rigs a puppet character from the layered PSD of its `puppet.yml` (see [Puppet Characters](#puppet-characters-)) |
| `animonio character describe --characters <dir> --engines <file> --kind recipe\|generation --seed <n> --voice <engine>/<model>/<voice> ... <id> <text>` | Writes `suggestion.yml` with a recipe or a generation brief that the assistant made from the text (see [Character Assistant](#character-assistant-)) |
| `animonio character accept --characters <dir> <id>` | Writes the character's suggestion to its `recipe.yml` or `generation.yml` |

`sheet` and `freeze` validate the character first and change nothing when it has a problem.
Problems are reported in two passes: first every problem in `character.yml`, then, once it is valid, every anchor outside the canvas, missing or unknown layer, and layer of the wrong format, size, or transparency.

```text
$ animonio character validate --characters characters max
characters/max/layers/mouth/c.svg: is missing
characters/max/layers/head.svg: is 1024x1024 pixels, but the canvas is 1024x1536
```

The contact sheet is a self-contained SVG file with every layer embedded, so it opens in any browser, and the same layers always give the same bytes.

## Example 🧑

This `character.yml` sets every field of the format.

```yaml
name: Max
kind: generated
input:
  description: A cheerful fox in a green hoodie
  style: flat
  references: [references/sketch.png]
voice: {engine: speech, model: kokoro, voice: am_michael, settings: {speed: 1.0}}
canvas: {width: 1024, height: 1536}
layer_format: png
anchors:
  head_pivot: {x: 512, y: 700}
  eyes: {x: 512, y: 430}
  mouth: {x: 512, y: 560}
provenance:
  models:
    - {name: flux-2-klein-4b-fp8.safetensors, version: 97ed34fe0567e436200f2faee3939b88f2b5d99f8af2a4dc16532c4245c0ccb6}
  seeds: [1234]
  workflows:
    edit-in-place: 9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08
  layers:
    mouth/d: {workflow: edit-in-place, prompt: Make the mouth wide open., seed: 1234}
```

## Layers 🎭

Each layer is a file `layers/<name>.<layer_format>`, such as `layers/mouth/a.svg`.
The mouth shapes follow Rhubarb Lip Sync: `A` to `F` are its basic shapes, and `G`, `H`, and `X` are its extended shapes, which [animonio lipsync](lipsync.md) uses only when the character has them.

| Layer | Required | Shows |
|---|---|---|
| `body` | yes | The body in its default pose |
| `head` | yes | The head without eyes and mouth |
| `eyes-open` | yes | The open eyes |
| `eyes-closed` | yes | The closed eyes, for blinks |
| `mouth/a` to `mouth/f` | yes | Mouth shapes A to F |
| `mouth/g`, `mouth/h`, `mouth/x` | no | Mouth shapes G, H, and X; X is the mouth at rest |
| `poses/<name>` | no | The body in another pose, which a scene selects by name |
| `brows/<name>` | no | Eyebrows drawn above the eyes |

## Character 🧾

The top level of `character.yml`.

| Field | Type | Default | Description |
|---|---|---|---|
| `name` | text, not blank | required | Display name of the character. |
| `kind` | `recipe`, `generated`, `puppet`, or `portrait` | required | How the character was made. |
| `input` | mapping of word to any YAML value, at least one | required | Creation input, such as the recipe or the description and references. |
| `voice` | [Voice](project-format.md#voices-) | required | Default voice of the character. |
| `canvas` | [Canvas](#canvas-) | required | Size that every layer shares. |
| `layer_format` | `svg`, `png`, or `webp` | required | File type of every layer. |
| `anchors` | [Anchors](#anchors-) | required | Registration points on the canvas. |
| `provenance` | [Provenance](#provenance-) | all defaults | Models, seeds, and workflows that made the layers. |

A project still names the voice that each of its characters speaks with; `voice` records the one the character was made for.

## Canvas 📐

| Field | Type | Default | Description |
|---|---|---|---|
| `width` | integer, 1 to 8192 | required | Width of every layer in pixels. |
| `height` | integer, 1 to 8192 | required | Height of every layer in pixels. |

## Anchors 📍

Anchors are [points](#points-) on the canvas that line the character up in a scene and move it.

| Field | Type | Default | Description |
|---|---|---|---|
| `head_pivot` | [Point](#points-) | required | Point the head turns and tilts around. |
| `eyes` | [Point](#points-) | required | Centre between the eyes. |
| `mouth` | [Point](#points-) | required | Centre of the mouth. |

## Points 🎯

| Field | Type | Default | Description |
|---|---|---|---|
| `x` | number, 0 to the canvas width | required | Distance from the left edge of the canvas in pixels. |
| `y` | number, 0 to the canvas height | required | Distance from the top edge of the canvas in pixels. |

## Provenance 🧬

The tools that create a character record here what made its layers; a hand-drawn character leaves it empty.

| Field | Type | Default | Description |
|---|---|---|---|
| `models` | list of [model versions](#model-versions) | `[]` | Models that made the layers. |
| `seeds` | list of integers, 0 or more | `[]` | Seeds the models ran with. |
| `workflows` | mapping of workflow name to SHA-256 digest | `{}` | SHA-256 digest of every generation workflow by id. |
| `layers` | mapping of layer name to [Layer Provenance](#layer-provenance) | `{}` | Workflow, prompt, and seed that made each generated layer, by layer. |

A workflow name is the path of its declaration under the workflows directory without `.yml`, such as `edit-in-place` or `references-to-image/2`.

### Model Versions

| Field | Type | Default | Description |
|---|---|---|---|
| `name` | one word | required | Model that made layers of the character. |
| `version` | one word | required | Exact version or revision of the model. |

### Layer Provenance

A layer name is a layer of the contract without its suffix, such as `body`, `mouth/a`, or `poses/wave`.

| Field | Type | Default | Description |
|---|---|---|---|
| `workflow` | workflow name | required | Workflow that made the layer. |
| `prompt` | text, not blank | required | Prompt or instruction the workflow ran with. |
| `seed` | integer, 0 or more | required | Seed the workflow ran with. |

## Frozen Versions 🔒

`animonio character freeze` copies `character.yml`, every layer, and the files of a puppet, or the model, the outfits, the things to hold, and the sounds of a 3D character, into the next version directory `v<N>/`, makes the copies read-only, and writes `manifest.yml` with the SHA-256 digest of every copied file and the provenance of the character.
A version is never changed after it is frozen; a changed character is frozen again as the next version.
A frozen version fails verification when its directory or its `manifest.yml` is missing, when a listed file is missing or no longer matches its digest, or when it holds a file that the manifest does not list.

```yaml
character: max
version: 1
animonio: 0.1.0
input:
  description: A cheerful fox in a green hoodie
provenance:
  models: []
  seeds: []
  workflows: {}
files:
  character.yml: 9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08
  layers/body.png: 60303ae22b998861bce3b28f33eec1be758a213c86c93c076dbe9f558c11c752
```

### Manifest

| Field | Type | Default | Description |
|---|---|---|---|
| `character` | id, or `companions/<id>` | required | Id of the frozen character. |
| `version` | integer, 1 or more | required | Frozen version, such as 2 for max@v2. |
| `animonio` | one word | required | Animonio version that froze the character. |
| `input` | mapping of word to any YAML value, at least one | required | Creation input, copied from character.yml. |
| `provenance` | [Provenance](#provenance-) | required | Models, seeds, and workflows, copied from character.yml. |
| `model` | [Model Source](#model-source) | `null` | What built a 3D character; null for every other kind. |
| `files` | mapping of relative path to SHA-256 digest, at least one | required | SHA-256 digest of every frozen file by its path. |

### Model Source

| Field | Type | Default | Description |
|---|---|---|---|
| `blender` | text, not blank | required | Blender release that built the model. |
| `scripts` | mapping of file name to SHA-256 digest, at least one | required | SHA-256 digest of every script in model/ by its name. |

## Recipes 🧩

A recipe builds a character from parts: `characters/<id>/recipe.yml` names a style of the parts library, and a part or colour for every feature of that style.
`animonio character build` assembles every layer of the contract from those parts, and `animonio character random` writes a recipe picked from the library.
The parts are artwork that you provide; [Parts Library](#parts-library-) describes how to draw them so that every recipe builds.

```text
$ animonio character random --characters characters --parts assets/parts --seed 7 --voice speech/kokoro/af_heart red-fox
characters/red-fox/recipe.yml: drawn with seed 7
$ animonio character build --characters characters --parts assets/parts red-fox
characters/red-fox: built from recipe.yml
```

- `build` replaces `layers/` and `character.yml` completely, so a rebuild never keeps a layer the recipe no longer makes; it writes nothing when the recipe or a part has a problem.
- The same recipe and parts always give byte-identical files, so a character rebuilds the same on any machine before it is frozen.
- `build` copies every field of the recipe but `name` and `voice` into the `input` of `character.yml`, `text` only when the recipe has one, with `kind: recipe`, and takes the canvas and the anchors from the style.
- A name that the library does not hold fails with every name it holds for that feature:

```text
$ animonio character build --characters characters --parts assets/parts max
characters/max/recipe.yml: hair.style: unknown hair style 'mohawk', expected one of: bun, short
```

- `random` picks the style, every part and colour, and each accessory with an even chance, from a generator seeded with `--seed`, so the same library and seed always give the same recipe.
- `random` names the character after its id, with every word capitalised (`red-fox` becomes `Red Fox`), and overwrites an existing `recipe.yml`.

## Recipe Example 📄

This `recipe.yml` sets every field of the format.

```yaml
name: Max
voice: {engine: speech, model: kokoro, voice: am_michael, settings: {speed: 1.0}}
style: flat
body: slim
skin: tan
face: round
hair: {style: bun, colour: red}
eyes: dot
brows: arched
mouth: simple
outfit:
  bottom: {part: trousers, colour: navy}
  top: {part: hoodie, colour: green}
accessories: [glasses, cap]
text: A slim fox with a red bun, a green hoodie, glasses, and a cap
```

## Parts Library 🗂️

The library holds one folder per style; a folder is a style when it holds a `style.yml`.

```text
assets/parts/flat/
├── style.yml
├── body/<body type>.svg
├── face/<face shape>.svg
├── hair/<hair style>/front.svg, and optionally back.svg
├── eyes/<eyes>/open.svg and closed.svg
├── brows/<brows>.svg
├── mouth/<mouth style>/a.svg ... f.svg, g.svg, h.svg, x.svg
├── outfit/<slot>/<part>.svg, for every slot in style.yml
└── accessories/<layer>/<accessory>.svg, where <layer> is body, head, or eyes
```

- Every part is an SVG document of the style's canvas size, with `width` and `height` in whole pixels, drawn in place on that canvas; a part is never moved or scaled.
- The name of a file or folder is the name a recipe uses, in lowercase letters and digits joined by single hyphens.
- Every mouth style holds all nine Rhubarb mouth shapes, `a` to `f`, `g`, `h`, and `x` (see [Layers](#layers-)).
- Outfit parts are drawn once and fit every body type of the style.
- An XML declaration or a doctype at the top of a part is dropped; ids inside parts must be unique across the style, because the parts of a layer end up in one document.
- Every part is original work or comes from a source whose license allows its use; [assets/SOURCE.md](../../assets/SOURCE.md) records the title, author, source, license class, and required attribution of every part that is not original.

## Recipe Layers 🎭

`build` writes every layer as one SVG document of the canvas size that holds its parts in this order, the first one at the back.

| Layer | Parts |
|---|---|
| `body` | the body type, every outfit part in the order of the style's slots, the body accessories of the recipe |
| `head` | the hair's `back.svg` when it has one, the face shape, the brows, the hair's `front.svg`, the head accessories of the recipe |
| `eyes-open` | the eyes' `open.svg`, the eye accessories of the recipe |
| `eyes-closed` | the eyes' `closed.svg`, the eye accessories of the recipe |
| `mouth/<shape>` | the mouth style's `<shape>.svg`, for all nine shapes |

Accessories are drawn in the order the recipe lists them, so glasses go into both eye layers and a cap goes on top of the hair.

## Placeholder Colours 🎨

Parts are drawn in three placeholder colours, written in lowercase; `build` replaces each one with the colour that the recipe picks from the style's palettes.

| Placeholder | Becomes | In |
|---|---|---|
| `#ff00ff` | the skin tone | every part |
| `#00ffff` | the hair colour | every part |
| `#ffff00` | the colour of the outfit slot | outfit parts only |

Every other colour of a part stays as drawn, so shading, outlines, and eyes keep their own colours.

## Style Example 🖌️

This `style.yml` sets every field of the format.

```yaml
canvas: {width: 512, height: 768}
anchors:
  head_pivot: {x: 256, y: 330}
  eyes: {x: 256, y: 210}
  mouth: {x: 256, y: 280}
colours:
  skin: {light: "#f6d7c3", tan: "#d9a066", brown: "#8d5524"}
  hair: {black: "#222222", brown: "#6b4226", red: "#b5462f"}
  outfit: {green: "#2e8b57", navy: "#1f2f5c", red: "#c0392b"}
outfit: [bottom, top]
```

## Recipe 🧾

The top level of `recipe.yml`.

| Field | Type | Default | Description |
|---|---|---|---|
| `name` | text, not blank | required | Display name of the character. |
| `voice` | [Voice](project-format.md#voices-) | required | Default voice of the character. |
| `style` | id | required | Style, a folder of the parts library. |
| `body` | id | required | Body type, a file under body/ of the style. |
| `skin` | id | required | Skin tone from the skin palette of the style. |
| `face` | id | required | Face shape, a file under face/ of the style. |
| `hair` | [Hair](#hair-) | required | Hair style and colour. |
| `eyes` | id | required | Eyes, a folder under eyes/ of the style. |
| `brows` | id | required | Brows, a file under brows/ of the style. |
| `mouth` | id | required | Mouth style, a folder under mouth/ of the style. |
| `outfit` | mapping of slot to [outfit part](#outfit-parts-), at least one | required | Part and colour for every outfit slot of the style. |
| `accessories` | list of ids | `[]` | Accessories, files in a layer folder under accessories/. |
| `text` | text, not blank | `null` | The words that the assistant turned into this recipe. |

## Hair 💇

| Field | Type | Default | Description |
|---|---|---|---|
| `style` | id | required | Hair style, a folder under hair/ of the style. |
| `colour` | id | required | Colour from the hair palette of the style. |

## Outfit Parts 👕

| Field | Type | Default | Description |
|---|---|---|---|
| `part` | id | required | Outfit part, a file in the folder of its slot under outfit/. |
| `colour` | id | required | Colour from the outfit palette of the style. |

## Style 🖼️

The top level of `style.yml`.

| Field | Type | Default | Description |
|---|---|---|---|
| `canvas` | [Canvas](#canvas-) | required | Size of every part and every built layer. |
| `anchors` | [Anchors](#anchors-) | required | Registration points of every built character. |
| `colours` | [Colours](#colours-) | required | Palettes that recipes pick colours from. |
| `outfit` | list of ids, at least one | required | Outfit slots, each a folder under outfit/, drawn in order. |

## Colours 🌈

Every palette maps a colour name to `#` and six lowercase hex digits, such as `#2e8b57`.

| Field | Type | Default | Description |
|---|---|---|---|
| `skin` | mapping of id to colour, at least one | required | Skin tones by name. |
| `hair` | mapping of id to colour, at least one | required | Hair colours by name. |
| `outfit` | mapping of id to colour, at least one | required | Outfit colours by name. |

## Generated Characters 🖼️

A generated character starts from `characters/<id>/generation.yml`, which describes it in words and MAY name up to three reference images, such as a sketch, a photo, or existing art.
The generator runs the [workflows](../../workflows/README.md) on the ComfyUI service that the engines file's [generation](speech.md#generation-) names, so it needs a host with the `comfyui` service; `--workflows` names the directory that holds them, `/usr/share/animonio/workflows` in the `app` image.

```text
$ animonio character generate --characters characters --engines engines.yml --workflows workflows --seed 7 max
characters/max/candidates/1.png: candidate 1 with seed 7
characters/max/candidates/2.png: candidate 2 with seed 8
$ animonio character pick --characters characters max 2
characters/max: candidate 2 with seed 8 is the base
$ animonio character variants --characters characters --engines engines.yml --workflows workflows --seed 11 max
characters/max: 12 layers made
$ animonio character variants --characters characters --engines engines.yml --workflows workflows --seed 12 --only mouth/d max
characters/max: 12 layers made
```

While a workflow runs, both commands report its nodes and steps as [animonio generate](../../workflows/README.md#command-) does.
Then `animonio character sheet` shows the result for review and `animonio character freeze` stores it, as for every character.

```text
characters/max/
├── generation.yml       your description
├── references/          the reference images that generation.yml names
├── draft.yml            the candidates, the picked base, and the regions
├── candidates/          1.png, 2.png, ..., and the review sheet sheet.svg
├── variants/            every edit of the base before its background is removed
├── character.yml        written by animonio character variants
└── layers/
```

### Drawing Candidates

- `generate` draws `candidates` base images at the canvas size, with `text-to-image`, or with `references-to-image/<n>` and the `n` reference images; candidate `n` gets the seed `--seed` plus `n` minus 1.
- The prompt is the description, `Style:` and the style, and a fixed framing: the full body seen from the front, standing upright, eyes open, mouth closed, a neutral expression, and a plain white background; with references, it also asks to keep the look of the reference images.
- It writes every candidate as `candidates/<n>.png`, a review sheet `candidates/sheet.svg` that shows every candidate with its number and seed, and a new `draft.yml`.
- A new run replaces the candidates and the draft of an earlier one; a run that fails changes neither.

### Picking the Base

`pick` records the candidate in `draft.yml` as the base and forgets the regions found on an earlier base.

### Making the Layers

`variants` edits the base with `edit-in-place` and `--seed`: it closes the eyes, makes the mouth shapes `A` to `F` and every extended shape in `mouths`, and makes every pose in `poses`.
The instructions keep everything else as it is; the mouth shapes follow the definitions of Rhubarb Lip Sync, and a pose keeps the head and face in place.
It then removes the background of the base and of every edit with `remove-background`, saves every edit under `variants/`, and lines every edit up with the base by the shift that matches it best, within a fiftieth of the longer side of the canvas: a mouth or the eyes against the whole base, a pose against the face, the box around the eye and mouth regions.

| Layer | Made from |
|---|---|
| `body` | The base without its background |
| `head` | Nothing: the head is part of the body and every pose, so the layer is transparent |
| `eyes-open` | The base inside the eye region |
| `eyes-closed` | The closed eyes inside the eye region |
| `mouth/<shape>` | The mouth shape inside the mouth region |
| `poses/<name>` | The whole pose |

A region fades out over its edge, so a layer blends into the body around it, and only the eye, mouth, and pose layers differ from the base.
Every fully transparent pixel is stored as transparent black, so the same pixels always give the same file.

`variants` then writes `character.yml` with `kind: generated`, `layer_format: png`, the canvas, every field of `generation.yml` but `name` and `voice` as `input`, `text` only when the brief has one, the anchors, and the [provenance](#provenance-), and checks the character against the contract.
Without `--only`, it replaces `layers/` completely, so a removed pose leaves no layer behind.

### Regions and Anchors

- The base is divided into cells of 8 by 8 pixels; a cell of an edit changes when the mean of its largest channel difference to the base is above 24 of 255.
- The mouth starts as the largest area of cells that at least half of the mouth shapes change.
- The eye region holds the areas that the closed eyes change above that area, each at least a quarter of the largest one.
- The mouth region then grows by every changed area of a shape below the eye region that touches it, so a wide-open mouth fits, while the eyes that an edit model redraws in some mouth shapes stay out of every mouth layer.
- Each region grows by two cells on every side within the canvas, and the eye region ends where the mouth region begins.
- The `eyes` and `mouth` anchors are the centres of their regions; `head_pivot` lies below the mouth by the distance from the eyes to the mouth, at most at the bottom of the canvas.
- `draft.yml` stores the regions, which fail with a hint when the edits do not change the mouth or the eyes:

```text
characters/max/variants: the mouth shapes do not differ from the base; run animonio character variants again with another seed
```

### Making a Layer Again

`--only <layer>` makes the named variant layers again with the stored regions and a new `--seed`, and leaves every other layer unchanged to the byte.
It needs every layer made once; `body`, `head`, and `eyes-open` come from the base and change only with a new pick.

### Generated Provenance

The provenance of a generated character records, for every layer but `head`, the workflow, prompt or instruction, and seed that made it; `body` and `eyes-open` name the candidate's.
`models` lists every model file of the workflows with its SHA-256 from their declarations, `workflows` the SHA-256 of every workflow graph, and `seeds` every seed, so `freeze` copies all of it into the frozen manifest.

## Generation Example 📄

This `generation.yml` sets every field of the format.

```yaml
name: Max
voice: {engine: speech, model: kokoro, voice: am_michael, settings: {speed: 1.0}}
description: A cheerful fox in a green hoodie
style: flat cartoon with thick outlines
references: [references/sketch.png]
canvas: {width: 768, height: 1152}
candidates: 4
mouths: [x]
poses:
  wave: raises the right paw and waves
text: A cheerful fox in a green hoodie who waves
```

## Generation 🧾

The top level of `generation.yml`.

| Field | Type | Default | Description |
|---|---|---|---|
| `name` | text, not blank | required | Display name of the character. |
| `voice` | [Voice](project-format.md#voices-) | required | Default voice of the character. |
| `description` | text, not blank | required | What the character looks like. |
| `style` | text, not blank | required | How the character is drawn. |
| `references` | list of relative paths of lowercase names, at most 3 | `[]` | Reference images, such as sketches, photos, or existing art, by their path in the character's directory. |
| `canvas` | [Generation Canvas](#generation-canvas-) | required | Size of the candidates and every layer. |
| `candidates` | integer, 1 to 16 | required | Number of candidate base images to draw. |
| `mouths` | list of `g`, `h`, or `x` | `[]` | Extended mouth shapes to make besides A to F. |
| `poses` | mapping of id to text | `{}` | Poses to make, by name, each with what the character does in it. |
| `text` | text, not blank | `null` | The words that the assistant turned into this brief. |

## Generation Canvas 📐

| Field | Type | Default | Description |
|---|---|---|---|
| `width` | integer, a multiple of 16 from 256 to 2048 | required | Width of the candidates and every layer in pixels. |
| `height` | integer, a multiple of 16 from 256 to 2048 | required | Height of the candidates and every layer in pixels. |

## Draft 📝

`draft.yml` is written by the generator; it is shown here so that it can be read.

```yaml
candidates:
  - {seed: 7, workflow: text-to-image, prompt: A cheerful fox in a green hoodie.}
  - {seed: 8, workflow: text-to-image, prompt: A cheerful fox in a green hoodie.}
base: 2
regions:
  eyes: {left: 304, top: 352, right: 464, bottom: 432}
  mouth: {left: 336, top: 432, right: 432, bottom: 528}
```

| Field | Type | Default | Description |
|---|---|---|---|
| `candidates` | list of [Candidates](#candidates-), at least one | required | Every candidate base image, candidate 1 first. |
| `base` | integer, 1 or more | `null` | Number of the picked candidate; null until a pick. |
| `regions` | [Regions](#regions-) | `null` | Eye and mouth regions found on the base; null until every layer. |

## Candidates 🎲

| Field | Type | Default | Description |
|---|---|---|---|
| `seed` | integer, 0 or more | required | Seed the candidate was drawn with. |
| `workflow` | workflow name | required | Workflow that drew the candidate. |
| `prompt` | text, not blank | required | Prompt the candidate was drawn from. |

## Regions 🔲

| Field | Type | Default | Description |
|---|---|---|---|
| `eyes` | [Boxes](#boxes-) | required | Area that the eye layers cover. |
| `mouth` | [Boxes](#boxes-) | required | Area that the mouth layers cover. |

## Boxes 📦

| Field | Type | Default | Description |
|---|---|---|---|
| `left` | integer, 0 or more | required | Left edge in pixels. |
| `top` | integer, 0 or more | required | Top edge in pixels. |
| `right` | integer, 0 or more | required | Right edge in pixels, past the last column. |
| `bottom` | integer, 0 or more | required | Bottom edge in pixels, past the last row. |

## Puppet Characters 🎭

A puppet is a character of kind `puppet` that [animonio compose](composition.md#puppets-) draws from a rigged model instead of its layers, so it turns its head and body, blinks, breathes, and speaks with a moving mouth.
It still holds every layer of the contract, which `animonio character sheet` shows for review.
A puppet starts from `characters/<id>/puppet.yml`, which names a layered PSD of the character with one named layer per part, such as the PSD that [See-through](https://github.com/shitagaki-lab/see-through) makes from one anime illustration or one that a drawing program saves.

```text
characters/mia/
├── puppet.yml        your brief
├── mia.psd           the layered PSD that puppet.yml names
├── split/            every layer of the PSD on the square canvas, named <order>_<role>.png
├── character.yml     written by animonio character rig
├── layers/
└── puppet/
    ├── model.inp     the rigged model in the open nijilive format
    └── live2d.zip    the same model as Live2D model JSON, only when the Cubism runtime is enabled
```

```text
$ animonio character rig --characters characters --engines engines.yml mia
characters/mia: rigged as a puppet on a 1280x1280 canvas
```

`rig` rigs the puppet on the CPU with [image2live2d](https://github.com/Wzhang3912/image2live2d):

- It reads every layer of the PSD and gives it a role from its name: `face`, `left eye`, `right eye white`, `left iris`, `mouth`, `front hair`, `back hair`, `body`, `left arm`, `skirt`, and similar words, with `left` and `right` from the character's own side; a name of no known part becomes a part that only sways with the body.
- It needs at least one layer of the eyes and one of the mouth, and names the word to use when one is missing.
- It places every layer on a square canvas as wide as the longer side of the PSD, centred across and standing at the bottom, and writes the layers to `split/`, so a turned head keeps its shape.
- image2live2d meshes and rigs the parts, adds closed eyelids and the inside of the mouth, and writes `puppet/model.inp`; with `cubism: true` in the engines file, which the animonio role sets where the inventory sets `animonio_cubism_enabled`, it also writes the Live2D model JSON, which `rig` stores as `puppet/live2d.zip`.
- `body` is the PSD at rest, `head` is transparent, `eyes-open` is the body inside the eye region, and `eyes-closed` and every mouth shape are drawn from the rig with the eyes closed or the mouth set as [animonio compose](composition.md#puppets-) sets it for that shape, inside their regions; the eye and the mouth regions are the area of the eye and the mouth layers, grown by their own height on every side.
- The `eyes` and `mouth` anchors are the centres of the eye and mouth layers, and `head_pivot` lies below the mouth by the distance from the eyes to the mouth, at most at the bottom of the canvas.
- It then writes `character.yml` with `kind: puppet`, `layer_format: png`, the square canvas, every field of `puppet.yml` but `name` and `voice` as `input`, and the anchors, checks the character against the contract, and replaces `split/`, `layers/`, and `puppet/` only once everything is made.
- Warnings of image2live2d's own checks, such as a mesh too coarse for a part, are printed but do not stop the run.

`model.inp` is a nijilive puppet that animonio can draw, and `animonio character validate` refuses it with the reason otherwise:

- It starts with `TRNSRTS`, holds its puppet as JSON, and holds every texture as a PNG image.
- Its nodes are plain nodes, parts, and `SimplePhysics` nodes, whose physics animonio leaves off.
- Every part blends normally, without masks or tints, and its mesh has a texture point for every vertex and triangles of its own vertices.
- Every parameter is one-dimensional and additive, with its axis points rising from 0 to 1 over a range above zero.
- Every binding is set at every axis point and interpolates linearly; it moves the vertices of a part (`deform`), scales the opacity of a part (`opacity`), or moves or turns a node (`transform.t.x`, `transform.t.y`, `transform.r.x`, `transform.r.y`, or `transform.r.z`).

`live2d.zip` holds a Live2D model whose `.model3.json` lies at the top of the archive.

## Puppet Example 📄

This `puppet.yml` sets every field of the format.

```yaml
name: Mia
voice: {engine: speech, model: kokoro, voice: af_heart, settings: {speed: 1.0}}
layers: art/mia.psd
text: Split from the illustration with See-through at 1280 pixels
```

## Puppet Brief 🧾

The top level of `puppet.yml`.

| Field | Type | Default | Description |
|---|---|---|---|
| `name` | text, not blank | required | Display name of the character. |
| `voice` | [Voice](project-format.md#voices-) | required | Default voice of the character. |
| `layers` | relative path of lowercase names ending in `.psd` | required | Layered PSD of the character, one named layer per part, by its path in the character's directory. |
| `text` | text, not blank | `null` | Notes on the character, kept in its input. |

## 3D Characters 🧍

A 3D character is a character of kind `3d`: one GLB file (glTF 2.0) with a skeleton and shape keys, which [animonio compose](composition.md#3d-characters-) draws inside the composition with flat shading, an outline, and a shadow.
It has no canvas, layers, or anchors; its `character.yml` names its expressions and hand shapes instead, and everything else on this page that speaks of layers does not apply to it.
Its `skeleton` says whether it stands on two legs, like a person, or on [four](#four-legs), like a dog, and which bones, shape keys, and sounds its model needs.
[modelling-characters.md](../guides/modelling-characters.md) shows how to model one, and `characters/dummy/` and `characters/companions/dummy/` hold a neutral one for each skeleton with everything that its contract asks for.

```text
characters/dummy/
├── character.yml
├── model/
│   ├── build.py         the Blender script that builds the model
│   ├── props.py         the Blender script that builds the things to hold
│   ├── character.glb    the model that build.py writes
│   ├── outfits.json     which groups are shown together
│   └── props/           one GLB for each thing to hold, which props.py writes
└── v2/
    ├── manifest.yml
    ├── character.yml
    └── model/           character.glb, outfits.json, and props/
```

- `make character-build WORKSPACE=<folder> CHARACTER=<id>` runs `build.py`, and `props.py` when there is one, with a pinned Blender, which it fetches as a Python package, so neither an installed Blender nor a GPU is needed; an unchanged script gives the same model.
- `animonio character validate` names every bone, shape key, and empty of its skeleton that the model lacks, every object that follows no bone or names no group, every file that a GLB loads from outside itself, every expression, hand shape, or sound that `character.yml` lacks, every sound file that is no WAV file with 16 bits per sample, every thing to hold without a GLB or with an unknown hand shape, every group in `outfits.json` that the model does not have, every group of the model that no outfit and no accessory shows, and every outfit that shows more than 100,000 triangles with its accessories.
- `animonio character sheet` draws the model in a browser, so it runs in the `app` image: `make character-sheet WORKSPACE=<folder> CHARACTER=<id> OUTPUT=<file.svg>`. The sheet shows the character from the front, the side, the back, and halfway between front and side, every expression, mouth shape, and hand shape, every thing to hold in both hands, everything that it always wears up close, every outfit and every accessory from the front and the back, and every joint at both of its limits in every outfit. On four legs it shows the muzzle also from the side, panting next to the mouth shapes, and no hands.
- `animonio character freeze` stores `character.yml`, `model/character.glb`, `model/outfits.json`, the GLB of every thing to hold, and every sound, and never a script or a picture; the [manifest](#manifest) records the Blender release and the SHA-256 digest of every Python script in `model/`.

### The Model

- One unit is one metre. The character stands on the ground with its feet at the origin and looks along glTF's positive Z axis, which is Blender's negative Y axis.
- At rest it stands upright with straight legs, straight fingers, and straight arms about 42° away from the body; on four legs it stands on all of its paws with a level back.
- `left` and `right` are its own sides.
- Every object follows at least one bone, and the GLB holds everything it needs, colours and pictures included.
- The scene property `blender` holds the Blender release that built the model, which the script sets from `bpy.app.version_string`.

### Bones

A turn is given in degrees about the axes of the character at rest, not about those of the bone: x points to its left, y up, and z forwards.
A positive x tips the upper end of a bone forwards, so the trunk and the head lean forwards and a hanging arm or leg swings back; a positive y turns it to the character's left; and a positive z tips it to the character's right, so the left arm rises.
The turns follow one another in the order y, x, z, each about the axes that the ones before have turned, which Three.js calls `YXZ`; they add to the turn of the bone it hangs on, and `twist` turns the bone about its own length before all of them.
`<side>` stands for `left` and `right`. The limits are those of the left side; on the right side the limits of y, z, and twist are mirrored, so `-30 to 110` becomes `-110 to 30`.
A dash marks an axis that the bone does not turn about.
These are the bones on two legs; [Four Legs](#four-legs) lists the others.

| Bone | Hangs on | x | y | z | twist |
|---|---|---|---|---|---|
| `hips` | - | -30 to 30 | -45 to 45 | -20 to 20 | - |
| `spine` | `hips` | -20 to 35 | -25 to 25 | -20 to 20 | - |
| `chest` | `spine` | -15 to 20 | -25 to 25 | -15 to 15 | - |
| `neck` | `chest` | -20 to 25 | -35 to 35 | -20 to 20 | - |
| `head` | `neck` | -25 to 25 | -45 to 45 | -25 to 25 | - |
| `<side>Shoulder` | `chest` | - | -15 to 15 | -10 to 25 | - |
| `<side>UpperArm` | `<side>Shoulder` | -160 to 50 | -60 to 60 | -30 to 110 | -60 to 60 |
| `<side>LowerArm` | `<side>UpperArm` | -135 to 0 | -90 to 45 | -45 to 60 | -80 to 80 |
| `<side>Hand` | `<side>LowerArm` | -45 to 45 | -30 to 30 | -60 to 60 | - |
| `<side>Thumb` | `<side>Hand` | - | -35 to 0 | - | - |
| `<side>Index1` | `<side>Hand` | - | - | -90 to 0 | - |
| `<side>Index2` | `<side>Index1` | - | - | -90 to 0 | - |
| `<side>Middle1` | `<side>Hand` | - | - | -90 to 0 | - |
| `<side>Middle2` | `<side>Middle1` | - | - | -90 to 0 | - |
| `<side>Little1` | `<side>Hand` | - | - | -90 to 0 | - |
| `<side>Little2` | `<side>Little1` | - | - | -90 to 0 | - |
| `<side>UpperLeg` | `hips` | -120 to 45 | -30 to 40 | -10 to 45 | - |
| `<side>LowerLeg` | `<side>UpperLeg` | 0 to 135 | - | - | - |
| `<side>Foot` | `<side>LowerLeg` | -45 to 40 | -20 to 20 | -15 to 15 | - |

### Shape Keys

| Shape keys | Meaning |
|---|---|
| `mouth/a`, `mouth/b`, `mouth/c`, `mouth/d`, `mouth/e`, `mouth/f`, `mouth/g`, `mouth/h` | The mouth shapes of [animonio lipsync](lipsync.md) |
| `mouth/happy`, `mouth/sad`, `mouth/surprised`, `mouth/afraid`, `mouth/determined` | The resting mouth of every expression |
| `brows/happy`, `brows/sad`, `brows/surprised`, `brows/afraid`, `brows/determined` | The brows of every expression |
| `eyes/closed`, `eyes/half`, `eyes/wide` | How far the eyes are open |
| `look/left`, `look/right`, `look/up`, `look/down` | Where the eyes look, from the character's own point of view |

Without any shape key the model has open eyes that look ahead, neutral brows, and the relaxed mouth `x`.
A character MAY have more shape keys than these.

### Grips

An empty is a named place in the model that shows nothing.
A character on two legs has the empties `leftGrip` and `rightGrip`, which follow `leftHand` and `rightHand` and lie where the middle of a held stick would be.
In Blender, their Z axis points to the side of the thumb and their Y axis out of the palm; the X axis points towards the wrist on the left and towards the fingers on the right.

A [thing to hold](#things-to-hold-) is a GLB of its own without bones, built along the axes of `leftGrip` with its origin at the grip.
In the right hand it is mirrored along X, so both hands hold it alike.

### Four Legs

A character with `skeleton: four-legged` has these 28 bones, which turn as described in [Bones](#bones).

| Bone | Hangs on | x | y | z | twist |
|---|---|---|---|---|---|
| `hips` | - | -65 to 40 | -45 to 45 | -30 to 30 | - |
| `spine` | `hips` | -30 to 35 | -30 to 30 | -30 to 30 | - |
| `chest` | `spine` | -25 to 30 | -25 to 25 | -30 to 30 | - |
| `neck` | `chest` | -60 to 80 | -60 to 60 | -40 to 40 | - |
| `head` | `neck` | -50 to 60 | -50 to 50 | -40 to 40 | - |
| `jaw` | `head` | 0 to 35 | - | - | - |
| `tail1` | `hips` | -90 to 60 | -60 to 60 | - | - |
| `tail2` | `tail1` | -60 to 60 | -45 to 45 | - | - |
| `tail3` | `tail2` | -60 to 60 | -45 to 45 | - | - |
| `tail4` | `tail3` | -60 to 60 | -45 to 45 | - | - |
| `<side>Ear` | `head` | -75 to 45 | -45 to 45 | -45 to 45 | - |
| `<side>FrontShoulder` | `chest` | -45 to 45 | - | - | - |
| `<side>FrontUpper` | `<side>FrontShoulder` | -110 to 90 | -25 to 25 | -35 to 35 | - |
| `<side>FrontLower` | `<side>FrontUpper` | -140 to 35 | - | - | - |
| `<side>FrontPaw` | `<side>FrontLower` | -90 to 120 | -25 to 25 | -35 to 35 | - |
| `<side>HindUpper` | `hips` | -120 to 80 | -30 to 40 | -35 to 45 | - |
| `<side>HindLower` | `<side>HindUpper` | -75 to 130 | - | - | - |
| `<side>HindHock` | `<side>HindLower` | -120 to 90 | - | - | - |
| `<side>HindPaw` | `<side>HindHock` | -90 to 90 | -35 to 35 | -35 to 35 | - |

- **Shape keys:** it has the 25 of [every 3D character](#shape-keys) and `mouth/pant`, which opens the mouth and hangs the tongue out. The mouth keys turn the lower jaw by themselves, and the bone `jaw` opens it further, for example while it barks.
- **Empties:** `mouthGrip` lies in the middle of the closed mouth and follows the head, and `collarRing` lies where a leash starts and follows the neck.
- **Hands:** it has none, so its `character.yml` has no `hands` and no `props`.
- **Voice:** its `voice` can be left out when it never speaks a line. With `sounds`, it has at least `bark` and `whine`.

### Groups

Every object carries two extra properties, which Blender's glTF exporter writes with `export_extras=True`:

- `group` is required and names what is shown and hidden together, such as a piece of clothing. A character chooses the names of its groups, except `body`, which every outfit shows.
- `shading` is optional and says how the object is drawn:

| `shading` | Light | Outline | Throws a shadow | Receives shadows | For |
|---|---|---|---|---|---|
| none | yes | yes | yes | yes | Bodies, clothes, and things |
| `clean` | yes | yes | yes | no | Faces and hair, so no shadow falls across them |
| `soft` | yes | no | no | no | Noses and ears |
| `flat` | no | no | no | no | Eyes, brows, mouths, and everything painted on a surface |

An object is drawn from its outer side only, except a `flat` one, which shows both.

## 3D Example 📄

This `character.yml` sets every field of the format.

```yaml
name: Dummy
kind: 3d
skeleton: two-legged
input:
  description: A wooden artist's mannequin with ball joints and a simple face
voice: {engine: speech, model: kokoro, voice: am_puck, settings: {speed: 1.0}}
expressions:
  happy: {brows: happy, eyes: open, mouth: happy}
  sad: {brows: sad, eyes: half, mouth: sad}
  surprised: {brows: surprised, eyes: wide, mouth: surprised}
  afraid: {brows: afraid, eyes: wide, mouth: afraid}
  determined: {brows: determined, eyes: open, mouth: determined}
hands:
  relaxed: {thumb: 0, index: 14, middle: 18, little: 18}
  open: {thumb: 0, index: 0, middle: 0, little: 0}
  pointing: {thumb: 26, index: 0, middle: 78, little: 78}
  gripping: {thumb: 30, index: 66, middle: 70, little: 70}
props:
  flag: {hand: gripping}
sounds:
  whistle: {file: sounds/whistle.wav, source: Recorded at home, license: Own work}
```

## 3D Character 🧾

The top level of the `character.yml` of a 3D character.
It names at least the expressions `happy`, `sad`, `surprised`, `afraid`, and `determined`, and on two legs the hand shapes `relaxed`, `open`, `pointing`, and `gripping`.

| Field | Type | Default | Description |
|---|---|---|---|
| `name` | text, not blank | required | Display name of the character. |
| `kind` | `3d` | required | Always 3d. |
| `skeleton` | `two-legged` or `four-legged` | `"two-legged"` | Contract that its model fulfils, two-legged or four-legged. |
| `input` | mapping of word to any YAML value, at least one | required | What the model was made from, such as a description. |
| `voice` | [Voice](project-format.md#voices-) | `null` | Default voice of the character; null for one that never speaks. |
| `expressions` | mapping of id to [Expression](#expressions-) | required | Brows, eyes, and resting mouth by name. |
| `hands` | mapping of id to [Hand Shape](#hand-shapes-) | `{}` | Bends of the fingers by name; only for a two-legged character. |
| `props` | mapping of id to [Thing to Hold](#things-to-hold-) | `{}` | Things that it can hold, by the name of their file in model/props/; only for a two-legged character. |
| `sounds` | mapping of id to [Sound](#character-sounds-) | `{}` | Sounds that the character can make, by name. |

## Expressions 🙂

| Field | Type | Default | Description |
|---|---|---|---|
| `brows` | id | `null` | Name of a shape key under brows/; null keeps the brows neutral. |
| `eyes` | `open`, `half`, `closed`, or `wide` | `"open"` | How far the eyes are open between two blinks. |
| `mouth` | id | `null` | Name of a shape key under mouth/, shown while silent; null relaxes the mouth. |

## Hand Shapes ✋

Both hands use the same shapes. An angle bends every joint of its finger towards the palm.

| Field | Type | Default | Description |
|---|---|---|---|
| `thumb` | number, 0 to 35 | required | Degrees the thumb turns across the palm. |
| `index` | number, 0 to 90 | required | Degrees each joint of the index finger bends. |
| `middle` | number, 0 to 90 | required | Degrees each joint of the middle finger bends. |
| `little` | number, 0 to 90 | required | Degrees each joint of the little finger bends. |

## Things to Hold 🚩

A project puts a thing into a hand for a whole scene with [`holds`](project-format.md#character-elements).
`flag` is the file `model/props/flag.glb`, built as described in [Grips](#grips).

| Field | Type | Default | Description |
|---|---|---|---|
| `hand` | hand shape id | required | Hand shape that holds it. |

## Character Sounds 🔊

A sound that the character itself makes, such as a bark, which an [act](project-format.md#acts) of a project asks for by its name.
Its mouth opens in the frame in which the sound starts, and as far as it is loud from then on.
The file is a WAV file with 16 bits per sample, and `source` and `license` record that it may be used.

| Field | Type | Default | Description |
|---|---|---|---|
| `file` | relative path of lowercase names below `sounds/`, ending in `.wav` | required | WAV file in the folder of the character, below sounds/. |
| `source` | text, not blank | required | Where the sound comes from. |
| `license` | text, not blank | required | License that it may be used under. |

## Outfits Example 📄

This `model/outfits.json` sets every field of the format.
A project names the outfit and the accessories of a character for [the whole video](project-format.md#characters-) or for [one scene](project-format.md#character-elements).
Without an outfit, the character wears the first one of the file, and without accessories those that belong to its outfit.

```json
{
  "always": ["body", "hands", "legs", "shorts"],
  "wears": ["watch"],
  "outfits": {
    "plain": {"shows": ["arms", "shirt"], "accessories": []},
    "winter": {"shows": ["coat"], "covers": ["watch"], "accessories": ["hat"]}
  },
  "accessories": {
    "hat": {"shows": ["hat"], "hides": []}
  }
}
```

## Outfits File 🧥

The top level of `model/outfits.json`. A group that neither `always`, `wears`, the outfit, nor a worn accessory names stays hidden.
A changed outfit needs a new [frozen version](#frozen-versions-), and a project that names an older one looks as before.

| Field | Type | Default | Description |
|---|---|---|---|
| `always` | list of ids, `body` among them | required | Groups that every outfit shows. |
| `wears` | list of ids | `[]` | Things that it always wears, such as a watch, unless covered. |
| `outfits` | mapping of id to [Outfit](#outfits-), at least one | required | Outfits by name; the first is worn unless one is named. |
| `accessories` | mapping of id to [Accessory](#accessories-) | required | Accessories by name. |

## Outfits 👗

| Field | Type | Default | Description |
|---|---|---|---|
| `shows` | list of ids | required | Groups shown besides the ones of always. |
| `covers` | list of ids from `wears` | `[]` | Groups of wears that disappear under the outfit. |
| `accessories` | list of accessory ids | required | Accessories that belong to the outfit. |

## Accessories 🎩

| Field | Type | Default | Description |
|---|---|---|---|
| `shows` | list of ids | required | Groups the accessory adds. |
| `hides` | list of ids | required | Groups that disappear under the accessory. |

## Character Assistant 💬

The assistant turns your own words into a recipe or a generation brief, so you need to know neither the part names of the library nor how to prompt an image model.
It asks the Ollama service that the engines file's [assistant](speech.md#assistant-) names, which the animonio role runs as the `llm` service with Qwen3 4B where the inventory sets `animonio_llm_enabled`.

```text
$ animonio character describe --characters characters --engines engines.yml --kind recipe --parts assets/parts --seed 7 --voice speech/kokoro/af_heart red-fox "A slim fox with a red bun, a green hoodie, glasses, and a cap"
kind: recipe
model: qwen3:4b
seed: 7
recipe:
  name: Red Fox
  ...
characters/red-fox/suggestion.yml: suggested; run animonio character accept to keep it
$ animonio character accept --characters characters red-fox
characters/red-fox/recipe.yml: written from suggestion.yml
$ animonio character build --characters characters --parts assets/parts red-fox
characters/red-fox: built from recipe.yml
```

- `--kind recipe` takes the parts library with `--parts`; the answer picks a style of the library and, for every feature of that style, a part or colour that the style holds, so every name in a suggested recipe exists in the library; it picks an accessory only when the text names one.
- `--kind generation` takes the size of the candidates with `--canvas <width>x<height>` and their number with `--candidates <n>`; the answer writes the description and the style in English and a pose for every action that the text names, and leaves references and extended mouth shapes to you.
- Either kind names the character after its id as `random` does, takes the voice from `--voice`, and keeps the text as it was written in the suggestion's `text`.
- The answer is held to a JSON Schema that the command builds from the parts library or the brief, and the model answers with temperature 0 and the seed `--seed`, so the same text, library, and model always give the same suggestion.
- The model reasons before it answers, which keeps every part and colour on the feature the text names it for; on the CPU of the `llm` service that takes from about two minutes for a short English text to several for a longer one or another language.
- The model writes better suggestions from English than from other languages; a suggestion is a draft that you read and edit before you accept it.
- An answer that does not fit, because it is not JSON, leaves a field blank, or names a part the library does not hold, goes back to the model with its problems, and the model answers again with the next seed, up to `retries` times; then the command fails with the problems of the last answer and writes nothing:

```text
characters/red-fox: qwen3:4b gave no fitting answer in 3 tries: body: unknown body type 'tall', expected one of: broad, slim
```

- `describe` writes nothing but `suggestion.yml`, which it replaces on every run and prints, so you read the suggestion before anything else changes.
- `accept` writes the recipe of the suggestion to `recipe.yml` or its brief to `generation.yml`, replacing that file, and removes `suggestion.yml`; `build` or `generate` then runs as for every other recipe or brief.
- You MAY edit `suggestion.yml` before you accept it; `accept` checks it like every other file and changes nothing when it has a problem.

## Suggestion Example 📄

This `suggestion.yml` sets every field of a recipe suggestion; a generation suggestion holds a `generation` brief instead of the `recipe`.

```yaml
kind: recipe
model: qwen3:4b
seed: 7
recipe:
  name: Red Fox
  voice: {engine: speech, model: kokoro, voice: af_heart, settings: {speed: 1.0}}
  style: flat
  body: slim
  skin: tan
  face: round
  hair: {style: bun, colour: red}
  eyes: dot
  brows: arched
  mouth: simple
  outfit:
    bottom: {part: trousers, colour: navy}
    top: {part: hoodie, colour: green}
  accessories: [glasses, cap]
  text: A slim fox with a red bun, a green hoodie, glasses, and a cap
```

## Recipe Suggestion 🧾

The top level of a `suggestion.yml` whose `kind` is `recipe`.

| Field | Type | Default | Description |
|---|---|---|---|
| `kind` | `recipe` | required | What the suggestion is. |
| `model` | one word | required | Ollama model that wrote the suggestion. |
| `seed` | integer, 0 or more | required | Seed of the first answer; every further answer adds one. |
| `recipe` | [Recipe](#recipe-) | required | The suggested recipe, which accept writes to recipe.yml. |

## Generation Suggestion 🧾

The top level of a `suggestion.yml` whose `kind` is `generation`.

| Field | Type | Default | Description |
|---|---|---|---|
| `kind` | `generation` | required | What the suggestion is. |
| `model` | one word | required | Ollama model that wrote the suggestion. |
| `seed` | integer, 0 or more | required | Seed of the first answer; every further answer adds one. |
| `generation` | [Generation](#generation-) | required | The suggested brief, which accept writes to generation.yml. |
