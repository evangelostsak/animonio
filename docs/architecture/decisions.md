# Decisions 🧭

Each decision names what was chosen, the alternatives that were evaluated, why the choice won, and the condition that reopens it.
A decision holds until its condition is met; a reversed decision is edited here in the same change that reverses it.
License and activity data for every named tool are in [tools.md](tools.md).

## D01: Python with uv 🐍

- **Choice:** Python 3.12 for all application code, managed with uv and a committed `uv.lock`.
- **Alternatives:** Poetry, pip-tools, plain `pip` with requirements files.
- **Why:** Python has the libraries for speech, audio, and image models that Animonio builds on. uv resolves and installs fast, produces one cross-platform lock file, and manages the interpreter, which keeps CI and containers reproducible.
- **Reopen when:** uv stops being maintained or its lock format cannot express a needed dependency.

## D02: Makefile as the Only Entry Point 🛠️

- **Choice:** Every task (install, lint, test, build, run, deploy) is a Make target, and CI calls the same targets.
- **Alternatives:** `just`, `tox`/`nox`, scripts called directly.
- **Why:** One list of targets tells people, agents, and CI the same commands, and Make is in the package sources of every Linux distribution and in the images of GitHub Actions.
- **Reopen when:** never by default.

## D03: HTML Compositions Rendered by HyperFrames 🎞️

- **Choice:** Animonio compiles a project into an HTML composition and renders it with HyperFrames (headless Chromium plus FFmpeg) inside the `app` image.
- **Alternatives:**
  - Remotion: mature and free for an individual's private use; React authoring and a stricter license than Apache-2.0 keep it second.
  - Motion Canvas and Revideo (MIT): capable, but authoring is TypeScript generator code, and they offer no caption or block catalog to reuse.
  - kaventro/motion-designer (MIT): renders frames with the same `seek(t)` model; small community, so it is the fallback adapter.
  - Manim (MIT): excellent for diagrams and math, not built for characters and scenes.
  - MoviePy (MIT): compositing only, slow for rich motion design.
  - Blender (GPL) and Godot (MIT) as renderers: heavy for 2D explainers, and 3D characters are drawn inside the composition instead (D21).
  - Generative video models (Wan2.2, LTX-2): not deterministic and inconsistent across shots; used only for talking portraits (D16) and frozen clips of scenery (D20).
- **Why:** HTML gives text layout, fonts, SVG, canvas, and CSS for free and can host every character kind (SVG cutouts, layered PNGs, puppets through PixiJS, portrait clips as video). HyperFrames guarantees determinism, renders in a pinned environment, supports Lottie, CSS, WAAPI, GSAP, and custom frame adapters, is Apache-2.0, and is very actively maintained.
- **Reopen when:** HyperFrames changes its license, stalls, or fails the renderer contract tests; the motion-designer render loop is then implemented as a second adapter.

## D04: Motion Library and GSAP 🎬

- **Choice:** Enter, exit, and idle animations come from Animonio's own motion library of pure functions of time. No composition uses GSAP, HyperFrames catalog blocks that need it included, and the `app` image does not hold it.
- **Alternatives:** GSAP for everything; Anime.js.
- **Why:** Animonio's own functions are easy to test frame by frame. The GSAP Standard "No Charge" license prohibits use in no-code animation builders that compete with Webflow, so it is no free license and nobody could pass Animonio on with GSAP under the AGPL. HyperFrames brings GSAP for its editor and for pages that load it from a CDN, neither of which Animonio uses, so the `Dockerfile` deletes those files.
- **Reopen when:** GSAP comes under a free license and a scene needs what Animonio's own motion library cannot do.

## D05: Speech through the OpenAI Audio API 🎙️

- **Choice:** Animonio talks to every TTS engine through the OpenAI-compatible `POST /v1/audio/speech` API. speaches serving Kokoro-82M is the CPU engine on every host; GPU hosts add premium engines.
- **Alternatives:** In-process model libraries; a custom server per engine.
- **Why:** One protocol makes engines interchangeable per voice by configuration. speaches (MIT) serves Kokoro and Piper voices and faster-whisper transcription from one container. Kokoro-82M is small, fast on CPU, and has 54 preset voices in 8 languages.
- **Premium engines on GPU hosts:** Fish Audio Drama 3 or S2-Pro (best open-weight quality in public arenas, multilingual cloning, inline emotion tags; Fish Audio Community License, non-commercial), Chatterbox (MIT, cloning, 23 languages, Nano also on CPU), VoxCPM2 (Apache-2.0, 30 languages, voice design), IndexTTS-2.5 (emotion and speed control; bilibili license), MOSS-TTSD (Apache-2.0, multi-speaker dialogue).
- **Still avoided:** VibeVoice-TTS (withdrawn by Microsoft) and inactive projects (Bark, Parler-TTS, MeloTTS).
- **Reopen when:** a needed language is missing from every adopted engine, or an engine's license changes.

## D06: Word Timings by Transcription 📝

- **Choice:** Every take is transcribed with word timestamps through the OpenAI-compatible transcription API (faster-whisper in speaches), and the recognised words are aligned to the script text.
- **Alternatives:** Engine-native timestamps; whisperX (BSD, phoneme-level alignment); Montreal Forced Aligner (MIT, heavyweight); aeneas (AGPL).
- **Why:** One alignment path works for every TTS engine, and the mismatch between recognised and scripted words doubles as a bad-take detector.
- **Reopen when:** word boundaries are measurably too coarse for captions; whisperX is then the upgrade.

## D07: Lip Sync 🗣️

- **Choice:** Rhubarb Lip Sync (MIT, CPU) produces mouth cues per line for cutout and puppet characters, and for the 3D characters of D21; talking portraits get their lip sync from the audio-driven video model.
- **Alternatives:** Wav2Lip and LatentSync on rendered video; MuseTalk; LivePortrait driving; neural models for every character.
- **Why:** Rhubarb is deterministic, fast on CPU, and made for cartoon mouths. Neural lip sync is reserved for talking portraits, where the whole face moves.
- **Reopen when:** cutout lip sync looks too mechanical for a style that authors ask for.

## D08: One Dockerfile, Two Images 📦

- **Choice:** One root multi-stage `Dockerfile` builds the `app` image (pipeline, renderer, tools) and the `controller` image (systemd, Docker, Ansible, linters, tests).
- **Alternatives:** Separate Dockerfiles per service; a separate render service with an HTTP shim; tools installed on the workstation.
- **Why:** One file describes everything that runs. Shared stages keep both images consistent, the renderer inside `app` needs no cross-container RPC or Docker socket, and the workstation needs only Docker and make.
- **Reopen when:** renders must scale on separate machines from the API.

## D09: Job Queue on PostgreSQL 🗃️

- **Choice:** Render records and the queue live in PostgreSQL; Procrastinate (MIT) runs the jobs; Alembic migrates Animonio's tables.
- **Alternatives:** Celery or RQ with Redis or Valkey, Dramatiq (LGPL), arq (low activity), Temporal (heavy).
- **Why:** One stateful service instead of two. Renders and generations are long and few, so a database-backed queue is fast enough, and job state is queryable with SQL.
- **Reopen when:** queue throughput, not render time, becomes the bottleneck.

## D10: Storage on a Docker Volume 💾

- **Choice:** Inputs, characters, work directories, and outputs live on one named volume on the host, cleaned by a retention job; models live on their own volume.
- **Alternatives:** S3-compatible object storage: SeaweedFS and RustFS (Apache-2.0); MinIO, whose community repository is archived and distributed as source only.
- **Why:** A single host needs nothing more, and the backup role covers the data volume.
- **Reopen when:** workers run on more than one host.

## D11: Caddy as Reverse Proxy 🔐

- **Choice:** A Caddy service terminates TLS with automatic certificates and is the only service with published ports.
- **Alternatives:** Traefik (MIT), nginx with certbot, a reverse proxy that already runs on the server.
- **Why:** Automatic HTTPS with a few lines of configuration. Hosts that already run a proxy disable the Caddy service through inventory.
- **Reopen when:** the API is deployed behind an existing proxy on every host.

## D12: Containerised Ansible Controller 🚀

- **Choice:** Ansible runs only inside the `controller` container. The playbook with roles `docker`, `nvidia`, `animonio`, and `backup` deploys `inventories/local` into the controller's own Docker and remote inventories over SSH, starting the stack with `community.docker.docker_compose_v2`. Production images come from a GHCR package.
- **Alternatives:** Ansible installed on the workstation; building images on the server; Kubernetes; Docker Swarm.
- **Why:** A containerised controller pins Ansible and its collections, makes local and CI environments identical, and lets the same playbook that deploys production also bring up the local stack.
- **Reopen when:** more than a handful of hosts need orchestration.

## D13: One Test Suite per Kind 🧪

- **Choice:** `unittest.TestCase` tests collected by `pytest`, split into unit, integration, lint, e2e, external, and performance suites plus deploy tests; Hypothesis for property-based tests; golden frames for visual regressions.
- **Alternatives:** Plain pytest style; Molecule for role tests.
- **Why:** With a suite for each kind of test, `make test` stays fast and needs no network, while slow checks and those that ask other servers run on demand. The deploy tests reuse the controller container, which already runs Docker inside a systemd target.
- **Reopen when:** the deploy tests become too slow for pull requests.

## D14: License Boundary ⚖️

- **Choice:** Animonio is open source under the `AGPL-3.0-only`, as a self-hosted tool. The dummies, the public environments, and the examples are under CC0 1.0, and the Blender scripts among them under the `GPL-3.0-or-later`; [license.md](../license.md) explains all of it in plain words.
- **Alternatives:**
  - Apache-2.0 or MIT: a company could offer a closed version of Animonio and give nothing back.
  - PolyForm Noncommercial: whoever earns money would have to ask first, but it is no open source license, and it would keep away most users and helpers.
  - A paid hosted service: needs accounts, payments, support, and servers with a GPU; the AGPL leaves this way open.
- **Obligations:** Third-party license texts and attributions are kept with the components that need them. New code and models MUST NOT carry a non-commercial license, and a source-available one MAY only belong to an optional service that is off by default and that a user turns on after accepting its terms.
- **Outside code:** everybody may open a pull request for an issue that shows the problem. It passes the same checks as every other change before the maintainer reviews it and decides. Whoever opens one allows other licenses too, because the project could otherwise never change its license or offer a second one.
- **Why:** The tool should reach many people with stories of their own, and changed versions that are passed on or offered over a network stay open.
- **Reopen when:** a component that Animonio cannot do without does not fit the AGPL.

## D15: Telemetry Off 📵

- **Choice:** The `app` image sets `HYPERFRAMES_NO_TELEMETRY=1` and `DO_NOT_TRACK=1`, Ollama and ComfyUI run without external callbacks, and no service sends usage data to third parties.
- **Why:** HyperFrames' CLI sends anonymous telemetry by default, and a self-hosted tool MUST NOT leak data about the videos or characters of its users.
- **Reopen when:** never by default.

## D16: Character Studio 🧑‍🎨

- **Choice:** Characters are created from the author's input in four kinds that share one layer contract and are frozen before use: recipe cutouts (CPU), generated cutouts (GPU), puppets (GPU to create), and talking portraits (GPU per line).
- **Alternatives:** Hand-drawn characters only; a commercial character service; generating every shot with a video model.
- **Why:** Recipes give instant, deterministic characters on any host; generation turns a description, a drawing, or reference images into the same kind of layered character; puppets add real head and body motion; portraits cover painterly or realistic styles. Freezing makes generation a one-time authoring step, so renders stay deterministic and testable.
- **Extended by:** D21 adds 3D characters, which are modelled in Blender and follow a contract of bones and shape keys instead of layers.
- **Reopen when:** none of the kinds fits a style that authors ask for.

## D17: ComfyUI as the Generation Backend 🖼️

- **Choice:** Image generation, editing, matting, and layer decomposition run in a pinned ComfyUI service with workflows committed as API-format JSON; FLUX.2 [klein] 4B (Apache-2.0, about 8 GB VRAM) is the base model, with Qwen-Image-2512, Qwen-Image-Edit-2511, Qwen-Image-Layered (Apache-2.0), FLUX.2 [dev] (non-commercial), BiRefNet (MIT), and See-through (Apache-2.0) as configured additions.
- **Alternatives:** Custom diffusers scripts per model; InvokeAI (Apache-2.0); SwarmUI (MIT).
- **Why:** ComfyUI supports new models within days, exposes a plain HTTP API, and lets workflows be versioned as files; one service hosts every image model.
- **Reopen when:** ComfyUI's API or licensing changes in a way that breaks pinned workflows.

## D18: Local LLM for the Character Assistant 💬

- **Choice:** Ollama (MIT) serves a pinned local model that turns free-text character descriptions into recipes or generation prompts, constrained by a JSON Schema and confirmed by the author.
- **Alternatives:** A hosted LLM API; no assistant.
- **Why:** Descriptions stay on the server that Animonio runs on, structured outputs keep results valid, and the assistant is optional.
- **Reopen when:** local models are too weak for the descriptions that authors write; a hosted API can then be added behind the same interface.

## D19: Inventory as Single Source of Truth 📒

- **Choice:** Every deployment setting lives in an Ansible inventory, validated against a schema before each deploy; the stack's `compose.yml` and `.env` are rendered from it, and roles have no defaults for site-specific values.
- **Alternatives:** Hand-edited `.env` files on each host; a Compose file in the repository copied unchanged.
- **Why:** One validated source per host prevents drift between local, CI, and production, and a missing value fails loudly.
- **Reopen when:** never by default.

## D20: Generated Clips on Vulkan 🎥

- **Choice:** Stills become short clips with FastWan 2.2 TI2V 5B (Apache-2.0) in stable-diffusion.cpp (MIT), built for Vulkan. Clips are made in advance, picked by the author, and frozen; they show scenery and effects, and recurring characters stay cutouts, puppets, or 3D models in front of them. The CUDA-only `comfyui` service and the `nvidia` role stay as they are.
- **Alternatives:**
  - ComfyUI on ROCm for AMD cards: PyTorch builds for older chips such as gfx1010 exist, but they need a second image and still report out-of-memory errors at higher resolutions.
  - HunyuanVideo 1.5 and MiniMax H3: their licenses exclude the European Union, outputs included.
  - LTX-2.5: a custom license with a revenue limit, and a 22B model that is large for 8 GB of VRAM.
- **Why:** Many home computers have an AMD card with 8 GB of VRAM, which CUDA cannot use. One Vulkan image runs on AMD and NVIDIA cards, FastWan needs three steps per clip, and its license sets no limit on publishing the videos. Freezing the clips keeps renders deterministic and lets hosts without a GPU render the films.
- **Reopen when:** a 5-second clip takes too long on a card with 8 GB to fill a night's batch usefully, or its quality does not hold up beside the characters.

## D21: 3D Characters 🎬

- **Choice:** Characters who walk, turn, and hold things are 3D models with a cartoon look. Each is one GLB file with named bones and shape keys, built by a script in Blender and frozen like every other character. Three.js (MIT) draws it inside the HTML composition that HyperFrames renders, from the time of the frame. Actions are data that turn the bones, and places have a ground, a light, and a camera.
- **Alternatives:**
  - Cutouts with limbs, the first version of this decision: every character needs three drawn views of about 47 layers each, cannot turn between them, and needs a new drawing for every new angle.
  - Godot or Blender as the renderer: a second renderer beside HyperFrames with its own scenes, tests, and determinism.
  - VRoid Studio as the character maker: offered for Windows and macOS only, and Animonio runs on Linux.
  - A 3D model from a picture by TRELLIS.2 or Hunyuan3D: TRELLIS.2 appears to need more than 8 GB of VRAM, the license of Hunyuan3D excludes the European Union, and neither gives the named bones and shape keys that the actions need.
  - Generated video of the characters: changes face, clothes, and things between shots, and is slow on cards with 8 GB.
  - Puppets alone: fine for close-ups, but their rig moves the head and torso, not arms and legs.
  - A language model that directs the story: the author writes the script; the project file only has to be checked.
- **Why:** One model looks the same from every side and in every film, and it can turn, walk towards the camera, and hold things without a new drawing. The movements are pure functions of the frame and can be tested like the rest of the composition.
- **Behaviour:** characters move and react on their own by rules that depend on the situation, a seed, and the frame. A model that decides freely would give another film on every run. A [situation](../guides/writing-situations.md) is a data file like an action. `animonio compose` draws the kind, moment, and size of every small movement from the seed, works out the whole scene before the browser starts, and lists what each character did, so an author can try other seeds without rendering. The author's acts always win.
- **Two skeletons:** characters on two legs and companions on four have bones of their own, and they share the names of the shape keys, so faces and lip sync work the same for both. An action belongs to one skeleton, because no walk fits two legs and four.
- **Actions:** an [action](../guides/writing-actions.md) holds the poses of the whole body and the times at which each foot is on the ground, and the legs are solved from that for the body that plays it. Recorded angles alone would let the feet of every character slide whose legs differ from the one they were recorded on. Motion capture was not needed for the first eight actions; its data would fit the same file.
- **Acting:** [acts](../reference/project-format.md#acts) in the project file say what a character does and when, and `animonio compose` works out every frame of it before the browser starts: the steps of a turn, the places of the feet, the look of the eyes, and the face. The browser only draws, so the rules are plain Python that the unit tests follow from frame to frame. The price is a JSON file of about 0.8 MB per character and minute of video at 25 frames per second.
- **Environments:** a scene happens in an [environment](../guides/building-environments.md) that is frozen like a character: a flat ground, a wall at its back, one sun, and models, pictures, and clips in their places. The camera only moves and never turns, which is enough to frame, pan, zoom, and follow, and lets `animonio validate` work out the edge of every picture before anything is rendered. Shadows are the figures themselves pressed onto the ground instead of a shadow map, whose stepped edge flickered in the draft film; the price is that a shadow does not climb up a wall or a thing.
- **Sounds:** the project file names an [ambience, footsteps, and sound effects](../reference/project-format.md#ambience) per scene. The times of the footsteps come from the same plan of the feet as the picture, so they cannot drift from it, and all characters of a scene share one step sound. An ambience is levelled by its loudness and ducked like the music, because it plays all the time; a step or an effect is levelled by its peak, because it is too short to measure otherwise, and is not ducked, because it is meant to be heard. The mix is normalised with one gain and a limiter instead of FFmpeg's `loudnorm`, which raised a quiet ambience by 6 dB between two lines.
- **Own characters:** the characters of a user live in a [workspace](../guides/workspaces.md), a folder outside of the repository, so nothing of them can be committed by mistake and no update touches them. The repository, its tests, and its golden frames use two neutral dummies with the same bones and shape keys, one on two legs and one on four. The repository has the layout of a workspace itself, so the same targets work on the dummies with `WORKSPACE=.`. No folder is assumed when `WORKSPACE` is missing, because a wrong guess would render or deploy the wrong files.
- **Correction:** The first version ruled 3D out because Blender would be a second renderer. That was wrong: Blender only makes the model, once, and the browser that HyperFrames already drives draws it.
- **Measured in December 2026:** Blender 5.3.1 as the Python package `bpy` built a draft character with 33 bones and 25 shape keys in a few seconds, without an installed Blender, and two builds gave the same file byte for byte. HyperFrames 0.9.26 then rendered it in the `app` image, without a network or a GPU, through Animonio's own renderer adapter: 160 frames at 1920x1080 of walking, turning, waving, and speaking. With about 80,000 triangles that took 32 seconds with one worker and 17 with four, at up to 2.9 GB of memory, and every frame was the same with one worker and with four. With 91,000 triangles it took 17 seconds with four workers.
- **Tried with four legs in December 2026:** a draft of one motion library drives the 28 bones of the companions through stand, walk, trot, run, sit, lie, sleep, sniff, bark, howl, wag, bow, shake, jump, paw, dig, curious, and sad. Each motion names where the paws stand, and the joints of the legs are solved from that. At 30 frames per second a planted paw moved at most 0.99 mm per frame in the walk, 0.72 mm in the trot, and not at all in the run, so a limit of 1 mm per frame can be kept.
- **Filmed in December 2026:** a test film with one character on two legs and two on four in a forest, 59.7 seconds with a moving camera, captions, music, and sounds, was rendered in the same way. Its 1,791 frames at 1920x1080 took 12 minutes and 45 seconds with four workers, at up to 4.6 GB of memory. A sample of 45 frames was the same with one worker, four, and eight, and eight were not faster than four.
- **Not proven yet:** characters that touch each other without a gap or sinking in, and whether the movements stay pleasant to watch over a long film.
- **License:** Blender is a tool under the GPL that Animonio neither ships nor links; what it makes belongs to whoever made it. A script that uses Blender's Python API falls under the GPL once it is published, so those in the repository are under the `GPL-3.0-or-later`.
- **Reopen when:** HyperFrames cannot render the characters reliably, a scene draws too slowly without a GPU to finish a film overnight, or a longer film shows that models built by script look too plain; UniRig (MIT) and TRELLIS.2 (MIT) are then the first candidates for the models.
