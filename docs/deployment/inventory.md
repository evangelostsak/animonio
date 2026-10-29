# Inventory 📒

An inventory is the only place where a deployment is configured.
Those of your servers live below `inventories/` of your [workspace](../guides/workspaces.md), and the repository holds only the local one, an [example](../../examples/inventory/host_vars/server/main.yml), and the schema.
[schema.yml](../../inventories/schema.yml) declares every variable the playbook and roles read, and `make inventory-check` validates an inventory against it before every deploy.

## Layout 🗂️

| Path | Content |
|---|---|
| `inventories/local/` in the repository | The controller container itself, reached with the `local` connection |
| `$WORKSPACE/inventories/<name>/hosts.yml` | The group `animonio_servers` with its hosts, and the child group `gpu_servers` for hosts with a GPU |
| `$WORKSPACE/inventories/<name>/host_vars/<host>/main.yml` | Plain per-host values |
| `$WORKSPACE/inventories/<name>/host_vars/<host>/vault.yml` | Secrets, encrypted with `ansible-vault encrypt` |
| `$WORKSPACE/inventories/<name>/known-hosts` | Pinned SSH host keys of every SSH host |

`make inventory-new WORKSPACE=<folder> NAME=<name>` creates this layout for one host named `server`, with every value that only you know set to `FILL_ME`.
`examples/inventory/` shows the same files filled in; only `known-hosts` is missing there, because it holds the keys of a real server.

## Checks ✅

`make inventory-check WORKSPACE=<folder> INVENTORY=<name> VAULT_PASSWORD_FILE=<file>` resolves the inventory inside the controller, decrypting vault files, and fails when:

- a variable is not declared in the schema, which catches typos;
- a host has no `ansible_connection`, or misses a variable its connection requires;
- a value has the wrong type, is outside its allowed choices, does not match its pattern, or is still `FILL_ME`;
- a secret is written in a file that is not vault-encrypted;
- an inventory with SSH hosts has no pinned keys in `known-hosts`.

Errors name the host and the variable, never the value.
Roles MUST NOT define defaults for these values: a value is set in the inventory or the deploy fails.

## Variables 📋

| Variable | Type | Required for | Secret | Example | Meaning |
|---|---|---|---|---|---|
| `ansible_connection` | str | local, ssh | no | `ssh` | How the controller reaches the host: `local` or `ssh` |
| `ansible_host` | str | ssh | no | `animonio.example.org` | Address the controller connects to |
| `ansible_user` | str | ssh | no | `animonio` | Deploy user with sudo rights on the host |
| `ansible_ssh_common_args` | str | ssh | no | `-o UserKnownHostsFile={{ inventory_dir }}/known-hosts` | SSH options; MUST point at the inventory's pinned host keys |
| `ansible_become` | bool | local, ssh | no | `true` | Whether Ansible escalates to root with sudo; `true` for a deploy user, `false` when already root |
| `ansible_python_interpreter` | str | local | no | `/opt/venv/bin/python` | Python interpreter Ansible uses on the host |
| `animonio_gpu` | bool | ssh | no | `false` | Whether the host has an NVIDIA GPU; `true` runs the [nvidia role](../../roles/nvidia/README.md), the generation service, and gives the GPU services the GPU |
| `animonio_comfyui_models` | list | local, ssh | no | `[]` | Models of the [model manifest](../../roles/animonio/vars/models.yml) that a GPU host downloads besides FLUX.2 [klein] 4B and BiRefNet, such as `qwen-image-edit-2511`; `[]` for none |
| `animonio_llm_enabled` | bool | local, ssh | no | `false` | Whether the host runs the `llm` service, Ollama with Qwen3 4B on the CPU, which [animonio character describe](../reference/character-format.md#character-assistant-) asks for suggestions; `true` also downloads the model of about 2.5 GB |
| `animonio_cubism_enabled` | bool | local, ssh | no | `false` | Whether you accepted Live2D's license for its Cubism runtime, so [animonio character rig](../reference/character-format.md#puppet-characters-) also writes every puppet as Live2D model JSON |
| `docker_version` | str | local, ssh | no | `29.9.2` | Docker Engine version installed and held by the [docker role](../../roles/docker/README.md) |
| `docker_compose_version` | str | local, ssh | no | `5.6.1` | Docker Compose plugin version installed and held |
| `docker_log_max_size` | str | local, ssh | no | `10m` | Size at which one container log file is rotated |
| `docker_log_max_file` | int | local, ssh | no | `5` | Number of rotated log files kept per container |
| `animonio_download_cache` | dict | ssh | no | `{}` | Download cache that the speech service and the build of the comfyui image reach the cache's host names through, as its `address` and `hosts`, trusting the host's system CA bundle; `{}` downloads straight from upstream, as every server deploy does |
| `animonio_version` | str | ssh | no | `0.1.0` | Release version of the app image deployed by the [animonio role](../../roles/animonio/README.md); `latest` and other moving tags are refused |
| `animonio_image_repository` | str | local, ssh | no | `ghcr.io/evangelostsak/animonio-app` | Repository of the app image, without a tag |
| `animonio_image_source` | str | local, ssh | no | `pull` | `pull` the app image from its repository, or `load` it from `animonio_image_archive` |
| `animonio_image_archive` | str | local | no | `/workspace/build/images/app.tar` | Path on the host of a `docker save` archive holding the app image; read only when the source is `load` |

The local inventory's Docker versions MUST equal the versions pinned in the `controller` stage of the `Dockerfile`; `make test-image` checks that they match.
The local inventory loads the images built by `make build` and has no `animonio_version`: the checkout decides which build runs, so `make up` passes its image tag.
It has no `animonio_gpu` either: `make up` passes `false`, and `make up GPU=true` passes `true` together with the workstation's GPUs.
Nor does it have `animonio_download_cache`: `make up` passes `{}`, or the address and hosts of the `animonio-cache` container when `ANIMONIO_CACHE` is `true` (see [local.md](local.md#download-cache-)).

A change that makes a role read a new variable MUST declare it in the schema and add its row here in the same change.
