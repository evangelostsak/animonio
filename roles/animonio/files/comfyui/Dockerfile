FROM ghcr.io/astral-sh/uv:0.13.5@sha256:32a7bb39b496babbd997b0a39a4d66c126bdaf5661b302bf6f06abda8deca6ff AS uv

FROM debian:trixie-slim@sha256:62bd423aeee912639ca8ee681c2b762cb3e25137e0a92b20be455898a9f034ad AS base
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
ENV LANG=C.UTF-8 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
# Exception: Debian drops superseded package versions, so exact apt pins break rebuilds; the base digest pins the result instead.
# hadolint ignore=DL3008
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl \
 && rm -rf /var/lib/apt/lists/*

FROM base AS source
ARG COMFYUI_COMMIT=989d93d0d968e704c589ce0146bb18c77f6b50cc
# hadolint ignore=DL3008
RUN apt-get update \
 && apt-get install -y --no-install-recommends git \
 && rm -rf /var/lib/apt/lists/* \
 && git init --quiet /opt/comfyui \
 && git -C /opt/comfyui fetch --quiet --depth 1 https://github.com/Comfy-Org/ComfyUI.git "${COMFYUI_COMMIT}" \
 && git -C /opt/comfyui checkout --quiet --detach FETCH_HEAD \
 && test "$(git -C /opt/comfyui rev-parse HEAD)" = "${COMFYUI_COMMIT}" \
 && rm -rf /opt/comfyui/.git

FROM base AS python
ARG COMFYUI_TORCH
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON=3.12.15 \
    UV_PYTHON_INSTALL_DIR=/opt/python \
    UV_PYTHON_PREFERENCE=only-managed
COPY requirements-${COMFYUI_TORCH}.txt /tmp/requirements.txt
RUN uv python install 3.12.15 \
 && uv venv --quiet /opt/venv \
 && uv pip install --quiet --python /opt/venv/bin/python --no-deps --require-hashes \
    --torch-backend "${COMFYUI_TORCH}" --requirement /tmp/requirements.txt

FROM base AS comfyui
# Exception: Triton and CUDA keep their kernel caches under the home directory, so the user gets a writable home of its
# own instead of the root-owned /opt/comfyui, where the first GPU job failed with Permission denied: '.triton'.
# Exception: Triton compiles its CUDA launcher with a C compiler on first use, so gcc and the C library headers ship
# in the image, or the first GPU job fails with Failed to find C compiler.
# hadolint ignore=DL3008
RUN apt-get update \
 && apt-get install -y --no-install-recommends gcc libc6-dev \
 && rm -rf /var/lib/apt/lists/* \
 && groupadd --system --gid 10001 comfyui \
 && useradd --system --uid 10001 --gid 10001 --home-dir /home/comfyui --create-home --shell /usr/sbin/nologin comfyui
COPY --from=python /opt/python /opt/python
COPY --from=python /opt/venv /opt/venv
COPY --from=source /opt/comfyui /opt/comfyui
RUN install -d -o 10001 -g 10001 -m 0750 /opt/comfyui/input /opt/comfyui/output /opt/comfyui/user
ENV PATH=/opt/venv/bin:$PATH \
    HOME=/home/comfyui
USER 10001:10001
WORKDIR /opt/comfyui
EXPOSE 8188
# Exception: ComfyUI deletes and recreates its temp folder at start, which needs a writable parent.
ENTRYPOINT ["python", "main.py", "--listen", "0.0.0.0", "--port", "8188", "--disable-auto-launch", "--offline", "--deterministic", "--temp-directory", "/tmp"]
