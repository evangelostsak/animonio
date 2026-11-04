# NVIDIA Toolkit Helpers 🎮

These helpers set up a workstation for `make up GPU=true` (see [local.md](../../../docs/deployment/local.md#gpu-)).
They read the toolkit version, the package list, the signing key checksum, and the smoke test image from [roles/nvidia/vars/main.yml](../../../roles/nvidia/vars/main.yml), so a workstation runs exactly what the [nvidia role](../../../roles/nvidia/README.md) puts on a server.

## Entry Points 🚪

| Script | Target | What it does |
|---|---|---|
| `install.sh` | `make nvidia-toolkit-install` | Checks that `nvidia-smi --list-gpus` works, adds NVIDIA's APT repository behind the pinned key checksum, installs and holds the pinned toolkit, lets its `nvidia-cdi-refresh` service register the GPUs with Docker as `nvidia.com/gpu=all`, and proves that a container lists them |
| `remove.sh` | `make nvidia-toolkit-remove` | Unholds and purges the toolkit packages and removes the APT source, the key, and the generated CDI specification |
| `common.sh` | none | Shared helpers that read the pins from the role and refuse to run without root |

Neither script touches the NVIDIA driver, its kernel modules, the display setup, or `/etc/docker/daemon.json`, and running either one again changes nothing more.
