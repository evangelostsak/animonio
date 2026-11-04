#!/usr/bin/env bash
set -euo pipefail

# shellcheck source=scripts/system/nvidia/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

version="$(nvidia_pin nvidia_toolkit_version)"
repository="$(nvidia_pin nvidia_repository_url)"
key_path="$(nvidia_pin nvidia_key_path)"
key_checksum="$(nvidia_pin nvidia_key_checksum)"
device="$(nvidia_pin nvidia_gpu_device)"
image="$(nvidia_pin nvidia_smoke_image)"
package_list="$(nvidia_packages)"
mapfile -t packages <<<"${package_list}"

echo "[nvidia] NVIDIA Container Toolkit ${version} for this workstation"
nvidia_require_root install.sh

if ! driver="$(nvidia-smi --list-gpus 2>&1)"; then
  echo "[nvidia] error: nvidia-smi finds no working NVIDIA driver (${driver});" \
    "install the driver until nvidia-smi --list-gpus lists the GPU" >&2
  exit 1
fi

key="$(mktemp)"
trap 'rm -f "${key}"' EXIT
curl --fail --silent --show-error --location --output "${key}" "${repository}/gpgkey"
if ! printf '%s  %s\n' "${key_checksum#sha256:}" "${key}" | sha256sum --check --status; then
  echo "[nvidia] error: ${repository}/gpgkey does not match the checksum pinned in ${NVIDIA_ROLE_VARS}" >&2
  exit 1
fi
install -d -m 0755 "$(dirname "${key_path}")"
install -m 0644 "${key}" "${key_path}"

printf 'Types: deb\nURIs: %s/stable/deb/%s\nSuites: /\nSigned-By: %s\n' \
  "${repository}" "$(dpkg --print-architecture)" "${key_path}" >"${NVIDIA_SOURCES_FILE}"
apt-get update
apt-get install --yes --allow-downgrades --allow-change-held-packages "${packages[@]/%/=${version}}"
apt-mark hold "${packages[@]}"

systemctl enable --now nvidia-cdi-refresh.path
systemctl start nvidia-cdi-refresh.service

if ! listed="$(docker run --rm --device "${device}" "${image}" nvidia-smi --list-gpus 2>&1)" \
  || ! grep --quiet '^GPU [0-9]*:' <<<"${listed}"; then
  echo "[nvidia] error: a container lists no GPU through ${device} (${listed});" \
    "if Docker does not know the device yet, run sudo systemctl restart docker and try again" >&2
  exit 1
fi
printf '%s\n' "${listed}"
