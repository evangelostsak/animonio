# NVIDIA Role 🎮

Installs the NVIDIA Container Toolkit at an exact version from NVIDIA's APT repository, holds it at that version, and hands the host's GPUs to Docker as the CDI device `nvidia.com/gpu=all`.
The playbook applies the role only to hosts whose inventory sets `animonio_gpu: true`; every other host is left unchanged.

## Steps 🪜

1. `nvidia-smi --list-gpus` MUST succeed first, so a GPU host without a working NVIDIA driver fails with a message naming the host before anything is installed.
2. The toolkit packages are installed and held at the version in [vars/main.yml](vars/main.yml).
3. `nvidia-ctk cdi generate` describes the GPUs, and the role writes the result to `/etc/cdi/nvidia.yaml`, where Docker reads CDI specifications; `/etc/docker/daemon.json` stays as the [docker role](../docker/README.md) wrote it.
4. A smoke task runs `nvidia-smi --list-gpus` in a container that requests `nvidia.com/gpu=all`, and fails the deploy when that container lists no GPU.

A host whose driver, toolkit, and GPUs did not change is left unchanged.
The role installs no driver: install the NVIDIA driver on a GPU host yourself, until `nvidia-smi` lists the GPU.

## Supported Releases 🐧

The role supports the releases of the [docker role](../docker/README.md#supported-releases-), which runs before it.

## Variables 📋

The role reads no inventory variable of its own; the playbook runs it only where `animonio_gpu` is true (see [inventory.md](../../docs/deployment/inventory.md)).
The toolkit version, the smoke test image, and the CDI device name are pinned in [vars/main.yml](vars/main.yml).

## Supply Chain 🔐

The repository signing key is downloaded from NVIDIA and verified against a pinned SHA-256 checksum in [vars/main.yml](vars/main.yml) before APT trusts it.
The smoke test image is pinned by digest.
