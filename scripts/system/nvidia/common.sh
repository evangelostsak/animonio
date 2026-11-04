#!/usr/bin/env bash

NVIDIA_PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
NVIDIA_ROLE_VARS="${NVIDIA_PROJECT_ROOT}/roles/nvidia/vars/main.yml"
# shellcheck disable=SC2034
NVIDIA_SOURCES_FILE="/etc/apt/sources.list.d/nvidia-container-toolkit.sources"
# shellcheck disable=SC2034
NVIDIA_REFRESHED_SPEC="/var/run/cdi/nvidia.yaml"

nvidia_pin() {
  local name="$1"
  local value

  value="$(sed -n "s/^${name}: //p" "${NVIDIA_ROLE_VARS}")"
  if [[ -z "${value}" ]]; then
    echo "[nvidia] error: ${name} is missing from ${NVIDIA_ROLE_VARS}" >&2
    return 1
  fi
  printf '%s\n' "${value}"
}

nvidia_packages() {
  local packages

  packages="$(awk '/^nvidia_packages:$/ { listed = 1; next } listed && /^  - / { print $2; next } listed { exit }' "${NVIDIA_ROLE_VARS}")"
  if [[ -z "${packages}" ]]; then
    echo "[nvidia] error: nvidia_packages is missing from ${NVIDIA_ROLE_VARS}" >&2
    return 1
  fi
  printf '%s\n' "${packages}"
}

nvidia_require_root() {
  local script="$1"

  if [[ "${EUID}" -ne 0 ]]; then
    echo "[nvidia] error: ${script} must run as root; run make nvidia-toolkit-${script%.sh}" >&2
    exit 1
  fi
}
