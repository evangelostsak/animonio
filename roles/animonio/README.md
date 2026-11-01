# Animonio Role 🎬

Renders the application stack's `compose.yml`, `.env`, and the worker's engines file into `/opt/animonio` from inventory variables and Ansible Vault, gets the app image at the version the inventory sets, starts the stack with `community.docker.docker_compose_v2`, and downloads the speech models the engines file names.
On a host with `animonio_gpu: true`, it also builds the `comfyui` image there and downloads the generation models before the stack starts, and on a host with `animonio_llm_enabled: true` it downloads the assistant's model before the stack starts.
The role returns only when every service reports healthy and holds its models, and a host whose inventory did not change is left unchanged.

## Services 🧩

| Service | Image | Health check | Runs on |
|---|---|---|---|
| `speech` | speaches, pinned by digest in [vars/main.yml](vars/main.yml) | `GET /health` on port 8000 | every host |
| `worker` | the app image at `animonio_version` | `animonio --version` | every host |
| `comfyui` | built on the host from [files/comfyui/](files/comfyui/Dockerfile) | `GET /system_stats` on port 8188 | hosts with `animonio_gpu: true` |
| `llm` | Ollama, pinned by digest in [vars/main.yml](vars/main.yml) | `ollama show qwen3:4b` | hosts with `animonio_llm_enabled: true` |

No service publishes a port.
`comfyui` sits only on the internal network `generation` and `llm` only on the internal network `assistant`; neither network has a route out of the host, and only the `worker` joins them besides their service.

## Generation Service 🖼️

The [Dockerfile](files/comfyui/Dockerfile) downloads GitHub's archive of ComfyUI at the commit pinned in its `COMFYUI_COMMIT` argument, checks it against `COMFYUI_SHA256`, which a new commit needs too, and installs its Python packages from a lock file with a SHA-256 for every package: `requirements-cu130.txt` with CUDA 13.0 builds of PyTorch on GPU hosts, and `requirements-cpu.txt` for the CPU variant that `make build-comfyui` builds for `make test-image`.
CUDA 13.0 runs on GPUs from Turing on, Blackwell included, and needs NVIDIA driver 580 or newer; the CUDA 12.6 builds that PyTorch also ships stop at Hopper and fail on a Blackwell GPU such as the GeForce RTX 50 series with `no kernel image is available for execution on the device`.
Both locks pin the same PyTorch through [constraints.txt](files/comfyui/constraints.txt), and `make comfyui-lock` regenerates them from ComfyUI's requirements at the pinned commit.
The image carries no custom nodes, because ComfyUI's own nodes load FLUX.2 [klein] and run BiRefNet; a custom node MUST be added to the Dockerfile at a pinned commit.
ComfyUI runs as an unprivileged user with `--offline` and `--deterministic`, reads its models read-only, and keeps uploads and images inside its container.
The image tag is the SHA-256 of the Dockerfile and the lock, so Compose builds the image once per change of either and reuses it otherwise.

The role copies the build context to `/opt/animonio/comfyui/`, creates the Docker volume `animonio-comfyui-models`, and downloads every file of the models in the [model manifest](vars/models.yml) that the host needs into the folder of its kind: FLUX.2 [klein] 4B and BiRefNet always, and the models named in `animonio_comfyui_models` besides.
Every file comes from a URL pinned to a repository commit, and `ansible.builtin.get_url` checks it against its SHA-256: a mismatch fails the deploy and keeps the file out, and a file that already matches is not downloaded again.
The volume is not part of the Compose project, so `docker compose down --volumes` keeps the models.
The `worker`'s engines file names the service at `http://comfyui:8188`, and [workflows/README.md](../../workflows/README.md) describes `animonio generate`.

| Model | Files | License | Downloaded |
|---|---|---|---|
| `flux2-klein-4b` | FLUX.2 [klein] 4B fp8, Qwen3 4B text encoder, FLUX.2 VAE, about 12.5 GB | Apache-2.0 | always |
| `birefnet` | BiRefNet, about 0.4 GB | MIT | always |
| `qwen-image-2512` | Qwen-Image-2512 fp8, Qwen2.5-VL 7B text encoder, Qwen-Image VAE, about 30 GB | Apache-2.0 | when named |
| `qwen-image-edit-2511` | Qwen-Image-Edit-2511 bf16, text encoder and VAE shared with Qwen-Image, about 50 GB | Apache-2.0 | when named |
| `qwen-image-layered` | Qwen-Image-Layered bf16, Qwen2.5-VL 7B text encoder, its own VAE, about 50 GB | Apache-2.0 | when named |
| `z-image-turbo` | Z-Image-Turbo bf16, the Qwen3 4B text encoder shared with FLUX.2 [klein], its autoencoder, about 20 GB | Apache-2.0 | when named |

A further model MUST name its project from [tools.md](../../docs/architecture/tools.md) and pin every file by URL, license, and SHA-256; models behind a gated download, such as FLUX.2 [dev], need a token and are not in the manifest.

## Assistant Service 💬

`llm` runs Ollama with Qwen3 4B (Apache-2.0) on the CPU, as the unprivileged user 10001, for [animonio character describe](../../docs/reference/character-format.md#character-assistant-); the `worker`'s engines file names it at `http://llm:11434`.
The role creates the Docker volume `animonio-llm-models` and lays out Ollama's model store in it without Ollama's own download: it fetches every blob of the model manifest pinned in `animonio_llm_manifest` of [vars/main.yml](vars/main.yml) from the Ollama registry, checks each against the SHA-256 in its digest, and writes the manifest only after its blobs.
A mismatch fails the deploy and keeps the blob out, and a blob that already matches is not downloaded again.
The blobs and the manifest belong to root, so the service can read the model but never change it; it writes only its `metadata/` and `manifests-v2/` folders.
The volume is not part of the Compose project, so `docker compose down --volumes` keeps the model.

## Rendering 🎬

The `worker` reads the engines file at `/etc/animonio/engines.yml`, which names the `speech` service at `http://speech:8000` with the models in `animonio_speech_models` of [vars/main.yml](vars/main.yml): Kokoro-82M speaks, and faster-whisper `tiny.en` times the words.
After the stack is healthy, the role asks `speech` for every one of those models and downloads only the ones it answers HTTP 404 for, so a second deploy changes nothing; models live in the named volume `speech-models` and survive redeploys.
The `worker` keeps the work directories of its renders in the named volume `work` at `/var/lib/animonio`, so an unchanged stage is never run twice; `docker compose --project-directory /opt/animonio exec worker animonio render ...` renders a project copied into it (see [render.md](../../docs/reference/render.md)).
It reads what `animonio_workspace_stores` in [vars/main.yml](vars/main.yml) lists below `/usr/share/animonio/`, next to the workflows that the app image ships: frozen characters and environments, own actions, small movements, and situations, and projects.
The role creates these directories empty, and `make character-deploy`, `make environment-deploy`, and `make project-deploy` fill them through [playbooks/workspace.yml](../../playbooks/workspace.yml) without touching the running stack (see [workspace.md](../../docs/deployment/workspace.md)).

## GPU Access 🎮

On a host with `animonio_gpu: true`, every service named in `animonio_gpu_services` in [vars/main.yml](vars/main.yml) gets the CDI device `nvidia.com/gpu=all`, which the [nvidia role](../nvidia/README.md) registers; no other service gets a GPU.
The list names `comfyui` alone, and on a host without a GPU no service gets one.

## Download Cache 📦

`animonio_download_cache` is `{}` on every server, and the stack downloads straight from upstream.
`make up` and `make test-deploy` set it to the `address` and `hosts` of the workstation's `animonio-cache` container when `ANIMONIO_CACHE` is `true` (see [local.md](../../docs/deployment/local.md#download-cache-)), on hosts whose own downloads and Docker already resolve those hosts to the cache and trust its CA in the system bundle.
The role then extends that to the two downloads that run inside containers: the `speech` service resolves the hosts to the cache, mounts the host's system bundle, and downloads from Hugging Face without Xet, and the build of the `comfyui` image resolves them too and mounts a copy of the bundle in the stack directory as the build secret `animonio-cache`, because Bake, which Compose builds through, reads no secret from outside the project directory.

## Variables 📋

Every variable is required and has no default; [meta/argument_specs.yml](meta/argument_specs.yml) rejects a missing or mistyped value before any task runs.
The values come from the inventory (see [inventory.md](../../docs/deployment/inventory.md)).

| Variable | Type | Meaning | Example |
|---|---|---|---|
| `animonio_gpu` | bool | Whether the host has an NVIDIA GPU; only then does the stack run `comfyui` and give the GPU services the GPU | `false` |
| `animonio_comfyui_models` | list | Models of the [model manifest](vars/models.yml) that a GPU host downloads besides FLUX.2 [klein] 4B and BiRefNet; `[]` for none | `[qwen-image-edit-2511]` |
| `animonio_llm_enabled` | bool | Whether the stack runs `llm` and the role downloads its model | `false` |
| `animonio_cubism_enabled` | bool | Whether the worker's engines file lets `animonio character rig` also write every puppet as Live2D model JSON, which needs Live2D's license for its Cubism runtime | `false` |
| `animonio_download_cache` | dict | `address` and `hosts` of a download cache that `speech` and the `comfyui` build reach those hosts through, or `{}` to download straight from upstream (see [Download Cache](#download-cache-)) | `{}` |
| `animonio_version` | str | Release version of the app image; `latest` and other moving tags are refused | `0.1.0` |
| `animonio_image_repository` | str | Repository of the app image, without a tag | `ghcr.io/evangelostsak/animonio-app` |
| `animonio_image_source` | str | `pull` from the repository, or `load` from `animonio_image_archive` | `pull` |
| `animonio_image_archive` | str | Host path of a `docker save` archive; required only when the source is `load` | `/workspace/build/images/app.tar` |

## Files 🗂️

| Path on the host | Mode | Content |
|---|---|---|
| `/opt/animonio/compose.yml` | `0644` | Services, health checks, volumes, and GPU access; images and pull policy come from `.env` through `${VAR:?}` |
| `/opt/animonio/.env` | `0600` | Image references and pull policy now, secrets from Ansible Vault later |
| `/opt/animonio/config/engines.yml` | `0644` | The engines file of the `worker`; its folder is mounted read-only at `/etc/animonio`, so a changed file reaches the running `worker` |
| `/opt/animonio/characters/` | `0755` | The frozen characters that `make character-deploy` copies, each at `<id>/v<N>/`; mounted read-only into the `worker` at `/usr/share/animonio/characters` |
| `/opt/animonio/environments/` | `0755` | The frozen environments that `make environment-deploy` copies, each at `<id>/v<N>/`; mounted read-only into the `worker` at `/usr/share/animonio/environments` |
| `/opt/animonio/actions/`, `/opt/animonio/movements/`, `/opt/animonio/situations/` | `0755` | The workspace's own files that `make project-deploy` copies, each at `<skeleton>/<name>.yml`; mounted read-only into the `worker` below `/usr/share/animonio/` |
| `/opt/animonio/projects/` | `0755` | The projects that `make project-deploy` copies, each at `<name>/`; mounted read-only into the `worker` at `/usr/share/animonio/projects` |
| `/opt/animonio/comfyui/` | `0644` | The build context of the `comfyui` image, only on GPU hosts |
| `/opt/animonio/download-cache.crt` | `0644` | The system bundle that the `comfyui` build mounts, only on GPU hosts with `animonio_download_cache` set |

No other file configures the stack.
Changing only `animonio_version` changes only the app image reference in `.env`, so Compose recreates only the services that run the app image.
