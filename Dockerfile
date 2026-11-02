FROM ghcr.io/astral-sh/uv:0.13.5@sha256:32a7bb39b496babbd997b0a39a4d66c126bdaf5661b302bf6f06abda8deca6ff AS uv

FROM debian:trixie-slim@sha256:62bd423aeee912639ca8ee681c2b762cb3e25137e0a92b20be455898a9f034ad AS base
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
ENV LANG=C.UTF-8 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
# Exception: Debian drops superseded package versions, so exact apt pins break rebuilds; the base digest and the Trivy scan pin the result instead.
# hadolint ignore=DL3008
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates \
 && rm -rf /var/lib/apt/lists/*

FROM base AS python
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON=3.12.15 \
    UV_PYTHON_INSTALL_DIR=/opt/python \
    UV_PYTHON_PREFERENCE=only-managed \
    UV_PROJECT_ENVIRONMENT=/opt/venv
RUN uv python install 3.12.15
WORKDIR /src
COPY pyproject.toml uv.lock README.md LICENSE ./

FROM python AS app-build
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
RUN uv sync --frozen --no-dev --no-editable

FROM python AS controller-build
RUN uv sync --frozen --no-install-project
COPY requirements.yml ./
RUN /opt/venv/bin/ansible-galaxy collection install --requirements-file requirements.yml \
    --collections-path /usr/share/ansible/collections

FROM base AS app
# hadolint ignore=DL3008
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg \
 && rm -rf /var/lib/apt/lists/* \
 && groupadd --system --gid 10001 animonio \
 && useradd --system --uid 10001 --gid 10001 --create-home --shell /usr/sbin/nologin animonio
COPY --from=python /opt/python /opt/python
COPY --from=app-build /opt/venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH \
    HYPERFRAMES_NO_TELEMETRY=1 \
    DO_NOT_TRACK=1
USER 10001:10001
WORKDIR /home/animonio
ENTRYPOINT ["animonio"]

FROM base AS controller
# Exception: docker.sources repeats the docker role's deb822 file field for field, so deploying inventories/local
# into this image keeps one Docker source instead of adding a duplicate that apt warns about.
# hadolint ignore=DL3008
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl git make openssh-client systemd systemd-sysv \
 && install -m 0755 -d /etc/apt/keyrings \
 && curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc \
 && printf '%s\n' "Architectures: $(dpkg --print-architecture)" "Components: stable" "X-Repolib-Name: docker" \
    "Signed-By: /etc/apt/keyrings/docker.asc" "Suites: trixie" "Types: deb" \
    "URIs: https://download.docker.com/linux/debian" > /etc/apt/sources.list.d/docker.sources \
 && apt-get update \
 && apt-get install -y --no-install-recommends \
    containerd.io docker-buildx-plugin \
    docker-ce=5:29.9.2-1~debian.13~trixie docker-ce-cli=5:29.9.2-1~debian.13~trixie \
    docker-compose-plugin=5.6.1-1~debian.13~trixie \
 && rm -rf /var/lib/apt/lists/*
COPY --from=uv /uv /usr/local/bin/uv
COPY --from=python /opt/python /opt/python
COPY --from=controller-build /opt/venv /opt/venv
COPY --from=controller-build /usr/share/ansible/collections /usr/share/ansible/collections
ENV PATH=/opt/venv/bin:$PATH \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON=3.12.15 \
    UV_PYTHON_INSTALL_DIR=/opt/python \
    UV_PYTHON_PREFERENCE=only-managed \
    ANSIBLE_COLLECTIONS_PATH=/usr/share/ansible/collections \
    container=docker
STOPSIGNAL SIGRTMIN+3
CMD ["/sbin/init"]
