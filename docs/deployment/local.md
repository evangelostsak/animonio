# Local Environment 💻

`make up` runs on your workstation the same stack that `make deploy` puts on a server, deployed by the same playbook.
The workstation needs Docker and make; Ansible, Docker Compose for the stack, and every tool run inside the `controller` container.

## How It Runs ⚙️

The root `compose.yml` starts one `controller` container from the image `make build` tags:

- systemd runs as PID 1 and starts a Docker Engine inside the container, so the container needs `privileged`;
- the gettys and the console setup are masked, because a privileged container sees the workstation's virtual terminals, and a login prompt there would end your desktop session;
- the repository is mounted read-only at `/workspace`, so the playbook, roles, and inventories come from your checkout;
- `/var/lib/docker` and `/var/lib/containerd` live on the named volumes `animonio_docker-data` and `animonio_containerd-data`, because Docker's image store cannot mount its layers on the container's own overlay root.

`make up` then runs the playbook inside the controller against `inventories/local`.
The app image never reaches a registry: `make up` saves it to `build/images/app.tar`, and the `animonio` role loads that archive into the controller's Docker and runs it at the image tag of your checkout.
The other images, such as the speech server, are pulled by the controller's Docker on the first `make up` and stay in its volumes.

## Commands 🛠️

| Command | Effect |
|---|---|
| `make up` | Build both images, start the controller and wait until its Docker answers, deploy `inventories/local` inside it, and return once every application service is healthy |
| `make up GPU=true` | The same, with the workstation's NVIDIA GPUs passed into the controller (see [GPU](#gpu-)) |
| `make ps` | List the application services inside the controller |
| `make logs` | Follow the logs of the application services inside the controller; stop with Ctrl+C |
| `make shell` | Open a shell in the controller, for example to run `docker compose --project-directory /opt/animonio exec worker animonio --version` |
| `make render WORKSPACE=<folder> PROJECT=<name>` | Render a project of your [workspace](../guides/workspaces.md) in the `worker`, with the frozen versions of its characters and environments, and copy the MP4, its captions, poster, and report into its `videos/` (see [render.md](../reference/render.md#running-stack-)) |
| `make down` | Stop the controller and keep its volumes, so the next `make up` reuses the images and downloaded models |
| `make down PURGE=true` | Stop the controller and remove its volumes, including every image and model inside them |

Run `make up` again after every change you want to try: it rebuilds what changed, keeps the controller when its image is unchanged, and recreates only the services whose image or configuration changed.
`make test-deploy` runs the same `make up` twice under the Compose project `animonio-deploy-test`, so it never touches the controller you started.

## GPU 🎮

`make up GPU=true` adds [compose-gpu.yml](../../compose-gpu.yml), which passes every NVIDIA GPU of the workstation into the controller as the CDI device `nvidia.com/gpu=all`, and deploys `inventories/local` with `animonio_gpu: true`.
The [nvidia role](../../roles/nvidia/README.md) then installs the NVIDIA Container Toolkit inside the controller and registers the GPUs with its Docker, so the GPU services of the stack get them.
The [animonio role](../../roles/animonio/README.md#generation-service-) builds the CUDA variant of the `comfyui` image inside the controller and downloads FLUX.2 [klein] 4B and BiRefNet, about 13 GB, into the controller's Docker volume `animonio-comfyui-models`; the first `make up GPU=true` therefore takes a while, and later runs reuse both.
A card with 8 GB of VRAM is enough for FLUX.2 [klein] 4B when almost all of it is free; [Your Computer](../guides/start/computer.md#with-a-graphics-card-) holds the measured numbers.
`docker compose --project-directory /opt/animonio exec worker animonio generate ...` inside `make shell` runs a workflow (see [workflows/README.md](../../workflows/README.md)).

The workstation needs the NVIDIA driver, 580 or newer for the CUDA 13.0 build of the `comfyui` image, so `nvidia-smi --list-gpus` lists the GPU, and the NVIDIA Container Toolkit, which registers the GPUs with Docker:

| Command | Effect |
|---|---|
| `make nvidia-toolkit-install` | Install the toolkit at the version the nvidia role pins, with `sudo`, and prove that a container lists the GPUs |
| `make nvidia-toolkit-remove` | Remove the toolkit again |

Both leave the driver, the display setup, and `/etc/docker/daemon.json` untouched; [scripts/system/nvidia/](../../scripts/system/nvidia/README.md) describes every step, so a new workstation is set up with the same command.

`make up` without `GPU=true` recreates the controller without GPUs and deploys with `animonio_gpu: false`.
`GPU` MUST be `true` or `false`; any other value stops make before it builds anything.

## Character Assistant 💬

`inventories/local/hosts.yml` sets `animonio_llm_enabled: false`, so the local stack runs no `llm` service.
Setting it to `true` and running `make up` again makes the [animonio role](../../roles/animonio/README.md#assistant-service-) download Qwen3 4B, about 2.5 GB, into the controller's Docker volume `animonio-llm-models` and start `llm` on the CPU; `docker compose --project-directory /opt/animonio exec worker animonio character describe ...` inside `make shell` then asks it for a suggestion (see [character-format.md](../reference/character-format.md#character-assistant-)).

## Download Cache 📦

Builds, `make up`, and the test suites download the same images, packages, and models again on every run.
The `animonio-cache` container keeps a copy of each on your disk, so a repeated download is served from there.

| Command | Effect |
|---|---|
| `make cache-up` | Start `animonio-cache` from the nginx image pinned by digest in the `Makefile`, and wait until it is healthy |
| `make cache-up CACHE_SIZE=200g` | The same with another cap on its store; the default is `100g`, and beyond the cap nginx drops the least recently used entries |
| `make cache-down` | Stop the cache and keep its store |
| `make cache-down PURGE=true` | Stop the cache and remove its store, the Docker volume `animonio-cache`, with its CA |

`ANIMONIO_CACHE=true` is the switch: export it in your shell, and `make build`, `make build-comfyui`, `make up`, `make test-image`, `make test-e2e`, `make test-golden-update`, `make test-speech`, and `make test-deploy` download through the cache.
Unset or `false`, as in CI, every target downloads straight from upstream, and `make deploy` always does.
With the switch on and the cache not healthy, these targets stop with `animonio-cache is not healthy: run 'make cache-up' or set ANIMONIO_CACHE=false to download straight from upstream` instead of downloading straight from upstream.
`make down PURGE=true` and the cleanup of every test suite leave the store in place.

| Upstream | What comes through the cache |
|---|---|
| `registry-1.docker.io`, `ghcr.io` | Image layers, and image manifests named by their digest, that the Docker of the controller and of the `make test-deploy` servers pulls |
| `files.pythonhosted.org`, `download.pytorch.org`, `download-r2.pytorch.org` | Python packages from PyPI and the PyTorch index |
| `registry.npmjs.org` | npm packages |
| `deb.debian.org`, `archive.ubuntu.com`, `security.ubuntu.com`, `download.docker.com`, `nvidia.github.io` | apt packages from Debian, Ubuntu, Docker, and NVIDIA |
| `huggingface.co`, `registry.ollama.ai` | Model files from Hugging Face and the Qwen3 blobs |
| `releases.astral.sh`, `github.com`, `storage.googleapis.com` | The Python builds that uv installs, the Rhubarb and Chrome headless shell archives, and the ComfyUI source |

The cache answers for the host names in [cache/hosts.txt](../../cache/hosts.txt) itself, with a certificate of its own CA, which it creates in its store on first start.
Every consumer resolves those names to the cache's address on Docker's default bridge, where image builds run, and trusts the CA only inside its containers:

- `make build` and `make build-comfyui` pass `--add-host` for each name and the cache's CA bundle as the build secret `animonio-cache`, which the steps that download mount over the system bundle;
- `make up` adds [cache/controller.yml](../../cache/controller.yml), which puts the controller on the default bridge with the same names and the bundle, and passes `animonio_download_cache` to the [animonio role](../../roles/animonio/README.md) for the speech service and the `comfyui` build;
- the test suites start their containers and the `make test-deploy` servers the same way.

Your workstation's Docker daemon configuration and system trust store stay untouched, and the cache publishes no port.
The pinned URLs, lock files, and manifests keep naming their upstreams, and every SHA-256 and image digest is still checked after the download, so an altered entry in the store fails the build or deploy with a checksum error.
Registries, Hugging Face, and GitHub hand out signed CDN links; the cache sends those redirects back through itself and keys each entry by the file's hash or its CDN path.

`docker logs animonio-cache` prints one line per request: the time, `HIT` for an answer from the store, `MISS` with status `200` for a file fetched from upstream and stored, `BYPASS` for what is never stored (package indexes, image manifests named by a tag, tokens), then the status, the method, the URL without its query, and the size.
Docker Hub counts every manifest that it hands out against an hourly limit for your internet address and refuses more with status `429`; a manifest from the store does not count, so a pinned image that came through the cache once can always be pulled again.
After a change to `cache/hosts.txt` or `cache/nginx.conf.template`, run `make cache-down` and `make cache-up`, so the certificate names the new hosts and nginx reads the new rules.
After `make cache-down PURGE=true`, the next `make cache-up` creates a new CA, so run `make down` before the next `make up` to give the controller the new bundle.

## Models and Data 💾

The application services keep downloaded models in named volumes inside the controller's Docker, such as `speech-models` for the speech server, which the first `make up` fills with the speech models the [animonio role](../../roles/animonio/README.md) names.
The `worker` keeps the work directories of `make render` in its `work` volume, so a second render of an unchanged project skips every stage.
Those volumes live under `/var/lib/docker` on `animonio_docker-data`, so they survive `make down` and disappear only with `make down PURGE=true`.

## Environment 🔧

Every variable of the root `compose.yml` is required, and [.env.example](../../.env.example) documents each one.
The make targets set them for you; copy `.env.example` to `.env` only to run `docker compose` against the controller without make.
