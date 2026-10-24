# Overview 🗺️

Animonio renders custom animated videos with text-to-speech narration from a declarative project file, starring characters that their author describes, draws, or models.
It is an open-source, self-hosted tool for everybody with a story to tell: speech synthesis, character creation, animation, and rendering run in Docker containers on your own computer or server.
One root `Dockerfile` builds everything, `make up` starts everything, and a containerised Ansible controller deploys the stack from an inventory.
There is no graphical interface: an author writes text files and runs commands.

The reasons behind each choice on this page are in [decisions.md](decisions.md), and the evaluated tools are in [tools.md](tools.md).

## Goals 🎯

- A project file in, a finished MP4 with captions out, with no manual step in between.
- Characters created from the author's input: a parameter recipe, a text description, a drawing, or reference images.
- One root `Dockerfile` that builds the application and the controller, and one `make up` that brings the whole stack up.
- The inventory is the only place where a deployment is configured.
- CPU-only by default, with GPU features (generated characters, premium voices, talking portraits) enabled per host.
- Deterministic renders: the same project and the same frozen characters give the same frames on every host, so renders can be tested like code.
- Open source: Animonio is under the `AGPL-3.0-only`, and a video belongs to whoever makes it (see [license.md](../license.md)).

## Non-Goals 🚫

- A hosted service with accounts and payments. Everybody runs an Animonio of their own (see [decisions.md](decisions.md#d14-license-boundary-)).
- Fully generative scenes. Video models draw characters inconsistently between shots; they are used only for talking portraits of frozen characters and for frozen clips of scenery behind them (see [decisions.md](decisions.md#d20-generated-clips-on-vulkan-)).

## Project File 📄

A video is one YAML file plus the assets it references.

```yaml
format: {width: 1920, height: 1080, fps: 30}
voices:
  narrator: {engine: speech, model: kokoro, voice: af_heart}
characters:
  max: {ref: max@v2, voice: narrator}
assets:
  office: assets/backgrounds/office.svg
  bed: assets/music/bed.mp3
music: {asset: bed, gain: 0.25, bpm: 104}
scenes:
  - id: intro
    background: office
    elements:
      - {type: character, character: max, x: 0.3, y: 0.6, pose: wave, enter: slide-in-left}
      - {type: text, text: "Meet Max", enter: rise}
    lines:
      - {id: l01, speaker: max, text: "Hi, I am Max."}
      - {id: l02, speaker: max, text: "Let me show you how invoices work.", hold: 0.5}
```

[project-format.md](../reference/project-format.md) documents every field, and [project.schema.json](../../schema/project.schema.json) publishes the same rules as a JSON Schema, so editors can validate the file while the author types.

## Character Studio 🧑‍🎨

Characters are created once, reviewed on a contact sheet, and frozen as versioned assets (`characters/max/v2/`, which a project references as `max@v2`).
Rendering only ever reads frozen characters, so generation can be non-deterministic while renders stay deterministic.

```mermaid
flowchart LR
    I["Author's input: recipe, text, drawing, or reference images"] --> A[assistant: text to recipe or prompts]
    I --> R[recipe builder]
    I --> G[generator]
    A --> R
    A --> G
    R --> C[cutout character]
    G --> C
    G --> P[puppet character]
    I --> B[Blender script]
    B --> D[3D character]
    C --> S[review sheet]
    P --> S
    D --> S
    S --> F[freeze as characters/id@vN]
    F --> T[talking portrait clips]
```

| Kind | Made from | Animation in the video | Needs |
|---|---|---|---|
| Cutout (recipe) | A YAML recipe of parts from a vector parts library | Mouth-shape swaps from Rhubarb, blinks, breathing, pose swaps, 2D transforms | CPU |
| Cutout (generated) | A text description, a drawing, or reference images, through image generation and editing in ComfyUI | Same as recipe cutouts, from layered PNGs | GPU |
| Puppet | A generated or supplied illustration decomposed into layers and auto-rigged | Mesh deformation driven by parameters: mouth open and form, eyes, head angles | GPU to create, CPU to render |
| Talking portrait | A frozen character image plus each line's audio | An audio-driven video clip per line, placed in the scene | GPU |
| 3D | A Blender script that builds a model with bones and shape keys | Walking, pointing, and turning in any direction, on two legs or four, by its [actions](../guides/writing-actions.md) and its [acts in a scene](../reference/project-format.md#acts), with expressions, blinks, and mouth shapes from Rhubarb | CPU |

Every kind but the 3D one, which has its own [contract of bones and shape keys](../reference/character-format.md#3d-characters-), honours one [layer contract](../reference/character-format.md): a body, a head, open and closed eyes, mouth shapes A to F (G, H, and X optional, after Rhubarb Lip Sync), optional poses and brows, and registration anchors, plus a provenance record of the recipe, models, seeds, and workflows that made it.
A local LLM turns a free-text description into a recipe or a set of generation prompts that the author confirms.

## Render Pipeline 🎞️

Narration drives the timeline: every line is spoken first, and the picture is laid out around the measured audio ([timeline.md](../reference/timeline.md)).

```mermaid
flowchart LR
    V[validate] --> S[speak]
    S --> A[align]
    S --> L[lip-sync]
    S --> T[timeline]
    A --> C[compose]
    L --> C
    T --> C
    T --> M[mix]
    C --> R[render]
    R --> X[mux]
    M --> X
    X --> Q[verify]
```

| Stage | Input | Output | Tool |
|---|---|---|---|
| validate | project YAML, frozen characters and environments | typed project model | Pydantic |
| speak | each line's text and voice, or its recording | one WAV take per line | OpenAI-compatible speech API (speaches serving Kokoro-82M; premium engines on GPU hosts), FFmpeg for recordings |
| align | takes and script text | word start and end times | OpenAI-compatible transcription API (speaches serving faster-whisper) |
| lip-sync | takes of character lines | mouth shapes over time | Rhubarb Lip Sync |
| timeline | take durations, holds, scene minimums, music tempo | start and end of every line and scene, total frames | Animonio |
| compose | project with its seed, situations, and sound effects, timeline, words, mouth cues, characters, environments | self-contained HTML composition, times of the footsteps, list of what 3D characters do on their own | Animonio templates and motion library |
| mix | takes, timeline, music, ambiences, sound effects, times of the footsteps | one loudness-normalised audio track | FFmpeg, NumPy |
| render | composition | silent H.264 video | HyperFrames (headless Chromium and FFmpeg) |
| mux | video and mix | MP4 with AAC audio, SRT and WebVTT captions, poster PNG | FFmpeg |
| verify | MP4 and project | pass or fail with measured values | FFprobe, FFmpeg `ebur128`, Animonio checks |

Every stage writes its output to the project's work directory under a key derived from its inputs.
A stage whose key is unchanged is skipped, so editing one line re-speaks one take, and changing only the music, an ambience, or a footstep re-runs the mix and the mux without re-rendering the picture.
A changed sound effect re-renders the picture only when a 3D character reacts to it in another way.
A new take still re-renders the picture when it changes the timeline or a character's mouth cues, because both are drawn in the frames.

### Determinism Contract 🔒

Every frame of a composition is a pure function of its time `t`.
The composition MUST NOT read the wall clock, use unseeded randomness, run timers, use CSS transitions or animations, run time-stepped physics, or fetch anything while rendering.
Characters blink and breathe on schedules derived from `t` and a seed in the project, and puppet physics is baked at a fixed step before rendering.
These rules are enforced twice: a static check on the composition sources, and a render check that compares frames reached by seeking in different orders.

### Audio Mix 🎚️

The mix brings each take to the same loudness and places it at its timeline start, runs a light voice chain (high-pass, compression, de-essing), ducks the music under the voice through sidechain compression, and normalises loudness with one gain and a peak limiter to the project targets (-16 LUFS integrated and -1.5 dBTP true peak as documented defaults).
Before the ducking, the voice and the music are levelled to fixed loudness, so the music's `gain` means the same distance under the voice for every speech engine and every music file.
The ambience of each scene is levelled and ducked like the music and fades over into the next one, while footsteps and sound effects play at their own level.
The footsteps come from the plan that moves the feet in the picture, so they fit it without being set.
The run reports how far the voice sits above the music while speaking and between lines; [mix.md](../reference/mix.md) gives the settings.

## Components 🧩

| Module | Responsibility |
|---|---|
| `animonio.spec` | Project models, validation, JSON Schema export |
| `animonio.characters` | Character contract, recipes, generation, puppets, freezing, review sheets |
| `animonio.environment` | Environments of scenes: the definition, the checks of its models, pictures, and clips, freezing |
| `animonio.generation` | ComfyUI client, workflow loading and binding, `animonio generate`, and the character assistant |
| `animonio.stages.speech` | TTS and transcription clients for OpenAI-compatible APIs, take cache, silence trimming |
| `animonio.stages.captions` | Transcript cache, alignment of heard words to the script, bad-take detection, SRT and WebVTT cues |
| `animonio.stages.lipsync` | Rhubarb invocation and cue files |
| `animonio.stages.timeline` | Voice-first layout of lines and scenes |
| `animonio.stages.compose` | HTML composition builder, the motion library, the bundled font, and the acting of 3D characters: where each one is, how it stands, what its face shows, and where the camera is in every frame |
| `animonio.stages.render` | Renderer port and the HyperFrames adapter |
| `animonio.stages.audio` | Mix, ducking, loudness |
| `animonio.stages.qa` | Verification, golden frames, contact sheets |
| `animonio.pipeline` | Stage orchestration and stage cache |
| `animonio.cli` | `animonio validate`, `speak`, `timeline`, `captions`, `lipsync`, `compose`, `video`, `mix`, `render`, `verify`, `sheet`, `schema`, `character ...`, `environment ...` |

Engines are reached over HTTP, through the OpenAI audio API for speech and the ComfyUI API for images, so swapping a model is a configuration change, not a code change.

## Dockerfile and Containers 🐳

The root `Dockerfile` is multi-stage and builds two images from one source tree:

| Target | Contents | Runs as |
|---|---|---|
| `app` | Python 3.12 with the `animonio` package, FFmpeg, Rhubarb, Node.js, the pinned HyperFrames CLI, Chromium, fonts | `worker` service |
| `controller` | systemd, Docker Engine with the Compose plugin, Ansible with its collections, make, linters, and test tooling | the `controller` container |

`make up` builds both images, starts the `controller` container from the root `compose.yml`, and runs the playbook inside it against `inventories/local`, which deploys the application stack into the controller's own Docker.
The same command path deploys a real server: `make deploy WORKSPACE=<folder> INVENTORY=production` runs the playbook from the controller container over SSH.
Starting, deploying, and testing the stack therefore need only Docker and make on the workstation, because Ansible, linters, and test tools live in the controller image; `make install` adds a local `.venv` for editor support and fast unit tests.
The application stack is rendered from inventory by the `animonio` role:

| Service | Image | Role | Enabled by |
|---|---|---|---|
| `speech` | speaches, pinned tag | TTS (Kokoro, Piper) and STT (faster-whisper), CPU or GPU | always |
| `worker` | `app` | CLI and pipeline | always |
| `comfyui` | ComfyUI, pinned commit and nodes | image generation, editing, matting, layer decomposition | `animonio_gpu` |
| `llm` | Ollama, pinned tag and digest, with Qwen3 4B pinned blob by blob | character assistant on the CPU | `animonio_llm_enabled` |

The renderer lives inside the `app` image instead of its own service, so the pipeline needs no cross-container RPC and no access to the Docker socket.

## Inventory 📒

The inventory is the single source of truth for a deployment: the role renders the stack's `compose.yml` and `.env` from it, and nothing else configures a host.

| Inventory | Targets | Used by |
|---|---|---|
| `inventories/local/` | the controller container itself | `make up`, `make test-deploy` |
| `inventories/<name>/` in the [workspace](../guides/workspaces.md) | your servers (group `animonio_servers`, child group `gpu_servers`) | `make deploy` |

Every variable the roles read is declared in an inventory schema, and `make inventory-check` validates an inventory (required values present, types correct, secrets only inside Ansible Vault files) before every deploy.
Site-specific values (domain, image version, GPU flag, resource limits, enabled engines) have no role defaults, so a missing value fails the deploy instead of guessing.

## Deployment 🚀

```mermaid
flowchart TB
    subgraph workstation["Workstation: Docker and make only"]
        U["make up / make deploy"] --> CT["controller container: Ansible, Docker, tooling"]
        CT --> LS["local stack inside the controller"]
    end
    subgraph server["Your server: Debian or Ubuntu with Docker Compose"]
        W[worker] --> S[speech]
        W --> CU[comfyui]
        W --> L[llm]
        W --> VOL[(work volume)]
    end
    CT -- "SSH, inventory of the workspace" --> server
```

| Role | Responsibility |
|---|---|
| `docker` | Docker Engine and the Compose plugin from Docker's APT repository, log rotation |
| `nvidia` | NVIDIA Container Toolkit and the CDI device `nvidia.com/gpu=all`, only on hosts with `animonio_gpu: true` |
| `animonio` | Renders `compose.yml` and `.env` from inventory and Ansible Vault, pulls or loads pinned images, starts the stack with `community.docker.docker_compose_v2`, waits for health |

The local inventory uses images built by `make build`; production pulls them from a GHCR package.

## Makefile 🛠️

The `Makefile` is the only entry point; CI calls the same targets as contributors.
Targets that need input fail with a message naming the missing variable instead of using a default.
A character, an environment, a project, or an inventory is taken by its name from the [workspace](../guides/workspaces.md) that `WORKSPACE` names.
`make help` lists every target, and [CONTRIBUTING.md](../../CONTRIBUTING.md#testing-) says what each one is for and which a change needs.

## Testing 🧪

Tests are `unittest.TestCase` classes collected by `pytest`, with one directory and one Make target for each kind of test.

| Suite | Verifies | Runs in `make test` |
|---|---|---|
| `tests/unit/` | Pure logic: spec and character validation, timeline layout, cache keys, recipe assembly, composition output, FFmpeg command construction; property-based tests with Hypothesis | yes |
| `tests/integration/` | Real tools at their boundaries: the console script, the Makefile, FFmpeg | yes |
| `tests/speech/` | `animonio speak` and `animonio captions` against a real speaches container serving Kokoro-82M and faster-whisper | no |
| `tests/image/` | The tools inside the `app` and `controller` images, `animonio lipsync` running Rhubarb on a reference take inside the `app` image, `animonio compose` writing the same composition inside the `app` image as from the sources, the renderer contract tests and a 2-second `animonio video` render with HyperFrames inside the `app` image without network, `animonio mix` with FFmpeg on generated takes, music, and sounds, and `animonio verify` and `animonio sheet` on a rendered, mixed, and muxed video inside the `app` image | no |
| `tests/lint/` | Repository rules: docs structure, no em dashes in Markdown, no file that names a requirement, the inventory schema, plus wrappers for the linters | yes |
| `tests/e2e/` | Full renders of the example projects, verified, with golden-frame comparison | no |
| `tests/external/` | Live third-party state: pinned image tags, model files, release URLs | no |
| `tests/performance/` | Render frames per second, TTS real-time factor, generation time on the host | no |
| deploy tests | The playbook against a fresh controller: idempotency, health, a sample render | no |

Golden frames are reference PNGs of chosen frames of each example; a render must match them within a perceptual tolerance, which catches visual regressions that unit tests cannot see.
GPU-only features are tested on GPU hosts through the same targets; their tests skip with a visible reason where no GPU is present.
Lint covers ruff, mypy (strict), shellcheck, hadolint, yamllint, ansible-lint, PyMarkdown, and actionlint, all pinned in `uv.lock`, and Trivy scans both images.
Unit tests keep 100 % line and branch coverage, and mutation testing with mutmut requires every mutant to be killed (see [testing.md](../contributing/testing.md)).

## Sizing 🖥️

| Host | CPU | RAM | Disk | Enables |
|---|---|---|---|---|
| CPU baseline | 4 cores or more | 8 GB | 30 GB free | Kokoro and Piper voices, captions, lip sync, recipe characters, renders |
| CPU comfortable | 8 to 16 cores | 16 GB | 60 GB free | Parallel renders, Chatterbox Nano on CPU, the character assistant on a small LLM |
| GPU entry | as above | 32 GB | 150 GB free | NVIDIA GPU with 8 to 12 GB VRAM: FLUX.2 [klein] 4B characters, Kokoro and Chatterbox on GPU |
| GPU full | as above | 64 GB | 300 GB free | NVIDIA GPU with 24 GB VRAM or more: Qwen-Image editing and layers, See-through puppets, Fish Audio voices, talking portraits |

These figures are starting points from the tools' documentation and from measurements that others have published (about 40 s per line for Chatterbox on CPU, about 0.6 GB for Kokoro, about 4 GB for Chatterbox, about 11 GB for ACE-Step, about 8 GB VRAM for FLUX.2 [klein] 4B).
[Your Computer](../guides/start/computer.md) holds what was measured with Animonio itself: disk, memory, and the render time of every example.
The performance suite measures the real numbers on the target host before any capacity is promised.

One scene is measured already: the [forest companions](../../examples/forest-companions/project.yml), a person and two companions in the public forest, 21 seconds long with 525 frames at 1280x720.
`animonio video` rendered its picture in the `app` image without a GPU or a network, in December 2026 on a workstation with 32 CPU threads:

| Workers | Time | Peak memory of the container |
|---|---|---|
| 1 | 69 s | 1.3 GB |
| 4 | 34 s | 2.8 GB |

## Risks ⚠️

| Risk | Mitigation |
|---|---|
| A component whose license forbids commercial use or passing it on would take both from everybody | [tools.md](tools.md) records the license of every component and of everything in the images, and `make test-lint` fails when an adopted tool has a license that is not free; optional engines with other terms are off until a host turns them on |
| HyperFrames is company-backed and changes fast | Pin the version, keep it behind the renderer port with a contract test suite, keep the MIT motion-designer render loop as the fallback adapter |
| Model licenses change between versions (Fish Audio changed its license in October 2026) | Record code and weight licenses per pinned version; `test-external` and the update bot surface changes |
| Generated characters drift between variants (a mouth shape that changes the face) | Variants are cut to the mouth and eye regions and composited over the base; the review sheet gates every freeze |
| Live2D's runtime is proprietary | Puppets are rendered from the open nijilive format where possible; the Cubism runtime is used only under Live2D's license for individuals |
| Docker inside the controller container is slower and needs privileges | `/var/lib/docker` and `/var/lib/containerd` live on volumes, because overlay layers cannot mount on an overlay root; production hosts run Docker natively |
| CPU renders are slow | Parallel render workers, half-scale preview renders, stage cache so unchanged pictures are never re-rendered |
| Voice cloning can impersonate people | Cloning requires a stored consent record; the render report names the voice model and watermark |
| HyperFrames sends anonymous telemetry by default | The `app` image sets `HYPERFRAMES_NO_TELEMETRY=1` and `DO_NOT_TRACK=1` |
