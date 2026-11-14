# Workflows 🖼️

This directory holds the image generation workflows that the `comfyui` service runs.
Every workflow is a pair of files with the same name: an API-format ComfyUI graph (`<name>.json`) and its declaration (`<name>.yml`), which names the values a caller passes, the node inputs that receive the seed, and the images the workflow saves.
The `app` image ships them under `/usr/share/animonio/workflows/`.

| Workflow | Inputs | Outputs | Models |
|---|---|---|---|
| `text-to-image` | `prompt`, `width`, `height` | `image` | FLUX.2 [klein] 4B, distilled to four steps |
| `references-to-image/1`, `/2`, `/3` | `prompt`, `reference-1` up to `reference-3`, `width`, `height` | `image` drawn after one, two, or three reference images | FLUX.2 [klein] 4B, distilled to four steps |
| `edit-image` | `instruction`, `reference` | `image` at the reference's aspect ratio and about one megapixel | FLUX.2 [klein] 4B, distilled to four steps |
| `edit-in-place` | `instruction`, `image` | `image` at the size of the input, which lines up with it | FLUX.2 [klein] 4B, distilled to four steps |
| `remove-background` | `image` | `image` with a transparent background | BiRefNet |
| `talking-portrait` | `portrait`, `speech`, `prompt`, `width`, `height`, `length` | `frames`, every frame of the clip at 25 frames per second | InfiniteTalk on Wan2.1 I2V 14B, distilled to six steps; only where the inventory lists `infinitetalk` in `animonio_comfyui_models` |

[Generated characters](../docs/reference/character-format.md#generated-characters-) draw their candidates with `text-to-image` or `references-to-image/<n>` and make their layers with `edit-in-place` and `remove-background`.

## Command 🛠️

```text
animonio generate --engines FILE --workflow FILE --seed N [--input NAME=VALUE] --output DIR
```

`animonio generate` reads the ComfyUI service from the [engines file](../docs/reference/speech.md#generation-), uploads every `image` and `audio` input under the SHA-256 of its content, writes the seed and every value into a copy of the graph, submits it, and follows ComfyUI's `/ws` event stream until the job ends.
Every `--input` MUST name a declared input once, and every declared input MUST be given; a value MUST fit the input's type.
While the job runs, it reports every node that starts and every step of a node that counts steps:

```text
workflows/text-to-image.yml: node 11 (SamplerCustomAdvanced): started
workflows/text-to-image.yml: node 11 (SamplerCustomAdvanced): step 2 of 4
```

It then downloads every image of every output into `--output` as `<output>-<n>.<suffix>`, counting from 1, and prints one line per image:

```text
out/image-1.png: image with seed 42
```

Beside them it writes `made.yml`, which records the workflow with the SHA-256 of its graph, the models, the seed, and every value; an [environment](../docs/guides/building-environments.md#pictures-and-clips-) keeps that file next to the picture or clip.

The run exits 1 with the reason when the engines file names no generation service, a workflow file is broken, a value does not fit, ComfyUI refuses the workflow (its validation message names every failing node), a node fails (ComfyUI's exception type and message name the node), ComfyUI interrupts the job, or the job does not finish within the service's `timeout`; a job that times out is cancelled.

## Determinism 🎲

The same workflow, inputs, models, and seed on the same host give the same images: the declaration fixes every other value in the graph, the `comfyui` image is pinned to one ComfyUI commit and one locked set of Python packages, ComfyUI runs with `--deterministic`, and every model file is pinned by its SHA-256 in the [model manifest](../roles/animonio/vars/models.yml).
Different GPUs, drivers, or CUDA builds MAY give different images.

## Example 📄

This declaration of `text-to-image` sets every field of the format.

```yaml
description: Draws an image from a text prompt with FLUX.2 [klein] 4B in four steps.
models:
  flux-2-klein-4b-fp8.safetensors: 97ed34fe0567e436200f2faee3939b88f2b5d99f8af2a4dc16532c4245c0ccb6
  qwen_3_4b.safetensors: 6c671498573ac2f7a5501502ccce8d2b08ea6ca2f661c458e708f36b36edfc5a
  flux2-vae.safetensors: d64f3a68e1cc4f9f4e29b6e0da38a0204fe9a49f2d4053f0ec1fa1ca02f9c4b5
seed:
  - {node: "7", input: noise_seed}
inputs:
  prompt:
    description: What the image shows.
    type: text
    targets:
      - {node: "4", input: text}
  width:
    description: Image width in pixels, a multiple of 16.
    type: integer
    targets:
      - {node: "9", input: width}
      - {node: "10", input: width}
  height:
    description: Image height in pixels, a multiple of 16.
    type: integer
    targets:
      - {node: "9", input: height}
      - {node: "10", input: height}
outputs:
  image:
    description: The drawn image.
    node: "13"
```

Node ids MUST be quoted, because they are strings in the API-format graph.
A target MUST name an input that holds a value in the graph, not a link to another node, and no two targets MAY name the same input.
An output MUST name a `SaveImage` node.

## Workflow 📋

| Field | Type | Default | Description |
|---|---|---|---|
| `description` | text | required | What the workflow makes. |
| `models` | mapping of file name to SHA-256 digest, at least one | required | SHA-256 digest of every model file the graph loads, by its file name. |
| `seed` | list of [Targets](#targets-) | required | Node inputs that receive the seed; empty for a workflow without noise. |
| `inputs` | mapping of id to [Inputs](#inputs-) | required | Values the caller passes, by name; every one is required. |
| `outputs` | mapping of id to [Outputs](#outputs-), at least one | required | Images the workflow saves, by name. |

## Targets 🎯

| Field | Type | Default | Description |
|---|---|---|---|
| `node` | node id such as `6` or `75:12` | required | Id of the node in the API-format graph. |
| `input` | one word | required | Name of the node input that the value replaces. |

## Inputs ⌨️

| Field | Type | Default | Description |
|---|---|---|---|
| `description` | text | required | What the value controls. |
| `type` | `text`, `integer`, `number`, `image`, or `audio` | required | text, integer, number, image, or audio; an image or audio is a local file that is uploaded to ComfyUI and named in the targets. |
| `targets` | list of [Targets](#targets-), at least one | required | Node inputs that receive the value. |

## Outputs 📤

| Field | Type | Default | Description |
|---|---|---|---|
| `description` | text | required | What the images show. |
| `node` | node id | required | Id of the SaveImage node that saves the images. |

## Adding a Workflow ➕

1. Build the graph in the ComfyUI of the `comfyui` image and export it with "Export (API)" as `<name>.json`.
2. Write `<name>.yml` with every model file the graph loads and its SHA-256, the values a caller MUST pass, the seed targets, and the outputs.
3. Every model file the graph loads MUST be a file of FLUX.2 [klein] 4B, BiRefNet, or a model that `tests/lint/test_generation.py` names for the workflow in the [model manifest](../roles/animonio/vars/models.yml), listed in `models` with the manifest's SHA-256; `make test-lint` checks both, and `make test-image` checks every node and input against the pinned ComfyUI. A workflow that loads another model runs only where the inventory lists that model in `animonio_comfyui_models`; only `talking-portrait` does, with `infinitetalk`.
4. A workflow that generated characters use MUST save its image as an output named `image`.
