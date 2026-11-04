#!/usr/bin/env bash
set -euo pipefail

# shellcheck source=scripts/system/nvidia/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

key_path="$(nvidia_pin nvidia_key_path)"
package_list="$(nvidia_packages)"
mapfile -t packages <<<"${package_list}"

echo "[nvidia] removing the NVIDIA Container Toolkit from this workstation"
nvidia_require_root remove.sh

installed=()
for package in "${packages[@]}"; do
  # shellcheck disable=SC2016
  if [[ "$(dpkg-query --show --showformat '${db:Status-Status}' "${package}" 2>/dev/null)" == installed ]]; then
    installed+=("${package}")
  fi
done
if ((${#installed[@]})); then
  apt-mark unhold "${installed[@]}"
  apt-get purge --yes "${installed[@]}"
fi
rm -f "${NVIDIA_SOURCES_FILE}" "${key_path}" "${NVIDIA_REFRESHED_SPEC}"
echo "[nvidia] removed; the NVIDIA driver and Docker's configuration are unchanged"
