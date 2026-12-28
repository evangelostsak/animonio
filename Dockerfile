FROM ghcr.io/astral-sh/uv:0.13.5@sha256:32a7bb39b496babbd997b0a39a4d66c126bdaf5661b302bf6f06abda8deca6ff AS uv

# Exception: image stays below 27, because Node.js 27 gets long-term support only in October 2027.
FROM node:24.22.2-trixie-slim@sha256:0820eaa85e07d0490446dd01d14707e17e6108a36988cf374899cd057eb3812d AS node

FROM node AS hyperframes
WORKDIR /opt/hyperframes
COPY package.json package-lock.json ./
# Exception: the slim Node image has no system CA store, so npm trusts the download cache's bundle only when make
# passes it as the animonio-cache secret, and an empty NODE_EXTRA_CA_CERTS adds nothing otherwise.
# Exception: HyperFrames brings GSAP, whose license is not a free one, for its editor and for pages that load GSAP from
# a CDN. Animonio uses neither, so both folders go, and rm without --force fails when a new release moves them.
RUN --mount=type=secret,id=animonio-cache,target=/run/secrets/animonio-cache,mode=0444 \
    NODE_EXTRA_CA_CERTS="$(test -s /run/secrets/animonio-cache && echo /run/secrets/animonio-cache)" \
    npm ci --omit=dev --ignore-scripts --no-audit --no-fund \
 && rm -r node_modules/hyperframes/dist/studio node_modules/hyperframes/dist/vendor

FROM debian:trixie-slim@sha256:62bd423aeee912639ca8ee681c2b762cb3e25137e0a92b20be455898a9f034ad AS base
LABEL org.opencontainers.image.licenses="AGPL-3.0-only"
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
ENV LANG=C.UTF-8 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
# Exception: Debian drops superseded package versions, so exact apt pins break rebuilds; the base digest and the Trivy scan pin the result instead.
# hadolint ignore=DL3008
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates \
 && rm -rf /var/lib/apt/lists/*

FROM base AS download
# hadolint ignore=DL3008
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl unzip \
 && rm -rf /var/lib/apt/lists/*

FROM download AS rhubarb
ARG RHUBARB_VERSION=1.14.0
ARG RHUBARB_SHA256=a9a9074862cff47b2d59b8bf399a678a3b0b74f9452ad6ad94cb292913dd8667
ARG RHUBARB_RELEASE=Rhubarb-Lip-Sync-${RHUBARB_VERSION}-Linux
RUN --mount=type=secret,id=animonio-cache,target=/etc/ssl/certs/ca-certificates.crt,mode=0444 \
    curl -fsSL --output /tmp/rhubarb.zip \
    "https://github.com/DanielSWolf/rhubarb-lip-sync/releases/download/v${RHUBARB_VERSION}/${RHUBARB_RELEASE}.zip" \
 && printf '%s  %s\n' "${RHUBARB_SHA256}" /tmp/rhubarb.zip > /tmp/rhubarb.sha256 \
 && sha256sum --check --strict /tmp/rhubarb.sha256 \
 && unzip -q /tmp/rhubarb.zip "${RHUBARB_RELEASE}/rhubarb" "${RHUBARB_RELEASE}/res/*" \
    "${RHUBARB_RELEASE}/LICENSE.md" -d /tmp \
 && mv "/tmp/${RHUBARB_RELEASE}" /opt/rhubarb

FROM download AS chrome
ARG CHROME_VERSION=152.0.7977.30
ARG CHROME_SHA256=1b150320178ecabe39726bcf3198ebb896ba2b7a07d870db1710914c42d55221
RUN --mount=type=secret,id=animonio-cache,target=/etc/ssl/certs/ca-certificates.crt,mode=0444 \
    curl -fsSL --output /tmp/chrome.zip \
    "https://storage.googleapis.com/chrome-for-testing-public/${CHROME_VERSION}/linux64/chrome-headless-shell-linux64.zip" \
 && printf '%s  %s\n' "${CHROME_SHA256}" /tmp/chrome.zip > /tmp/chrome.sha256 \
 && sha256sum --check --strict /tmp/chrome.sha256 \
 && unzip -q /tmp/chrome.zip -d /tmp \
 && mv /tmp/chrome-headless-shell-linux64 /opt/chrome

FROM base AS python
COPY --from=uv /uv /usr/local/bin/uv
# Exception: SSL_CERT_FILE points uv at the system bundle instead of its built-in roots, so the download cache's
# bundle that make mounts over it is trusted too.
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON=3.12.15 \
    UV_PYTHON_INSTALL_DIR=/opt/python \
    UV_PYTHON_PREFERENCE=only-managed \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt
RUN --mount=type=secret,id=animonio-cache,target=/etc/ssl/certs/ca-certificates.crt,mode=0444 \
    uv python install 3.12.15
WORKDIR /src
COPY pyproject.toml uv.lock ./

FROM python AS app-build
RUN --mount=type=secret,id=animonio-cache,target=/etc/ssl/certs/ca-certificates.crt,mode=0444 \
    uv sync --frozen --no-dev --no-install-project
COPY README.md LICENSE ./
COPY src ./src
RUN --mount=type=secret,id=animonio-cache,target=/etc/ssl/certs/ca-certificates.crt,mode=0444 \
    uv sync --frozen --no-dev --no-editable

FROM python AS controller-build
# hadolint ignore=DL3008
RUN --mount=type=secret,id=animonio-cache,target=/etc/ssl/certs/ca-certificates.crt,mode=0444 \
    apt-get update \
 && apt-get install -y --no-install-recommends git \
 && rm -rf /var/lib/apt/lists/*
RUN --mount=type=secret,id=animonio-cache,target=/etc/ssl/certs/ca-certificates.crt,mode=0444 \
    uv sync --frozen --no-install-project
COPY requirements.yml ./
# Exception: Galaxy has outages that stop every build, so requirements.yml names the Git repository of every
# collection, dependencies too, and --offline fails on one that is missing there instead of asking Galaxy.
RUN --mount=type=secret,id=animonio-cache,target=/etc/ssl/certs/ca-certificates.crt,mode=0444 \
    /opt/venv/bin/ansible-galaxy collection install --requirements-file requirements.yml \
    --collections-path /usr/share/ansible/collections --offline

FROM base AS app
# hadolint ignore=DL3008
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg libstdc++6 \
    libasound2t64 libatk-bridge2.0-0t64 libatk1.0-0t64 libatspi2.0-0t64 libdbus-1-3 libexpat1 libgbm1 \
    libglib2.0-0t64 libnspr4 libnss3 libx11-6 libxcb1 libxcomposite1 libxdamage1 libxext6 libxfixes3 \
    libxkbcommon0 libxrandr2 \
 && rm -rf /var/lib/apt/lists/* \
 && groupadd --system --gid 10001 animonio \
 && useradd --system --uid 10001 --gid 10001 --create-home --shell /usr/sbin/nologin animonio \
 && install -d -o 10001 -g 10001 -m 0750 /var/lib/animonio
COPY --from=python /opt/python /opt/python
COPY --from=app-build /opt/venv /opt/venv
COPY --from=rhubarb /opt/rhubarb /opt/rhubarb
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=hyperframes /opt/hyperframes /opt/hyperframes
COPY --from=chrome /opt/chrome /opt/chrome
COPY workflows /usr/share/animonio/workflows
ENV PATH=/opt/venv/bin:/opt/rhubarb:/opt/hyperframes/node_modules/.bin:$PATH \
    HYPERFRAMES_BROWSER_PATH=/opt/chrome/chrome-headless-shell \
    HYPERFRAMES_NO_AUTO_INSTALL=1 \
    HYPERFRAMES_NO_UPDATE_CHECK=1 \
    HYPERFRAMES_NO_TELEMETRY=1 \
    DO_NOT_TRACK=1
USER 10001:10001
WORKDIR /home/animonio
ENTRYPOINT ["animonio"]

FROM base AS controller
# Exception: docker.sources repeats the docker role's deb822 file field for field, so deploying inventories/local
# into this image keeps one Docker source instead of adding a duplicate that apt warns about.
# Exception: the gettys and the console setup are masked because the container is privileged, so they would take
# over the host's virtual terminals and end the desktop session of the workstation that runs make up.
# Exception: apt downloads as the _apt user, so the download cache's bundle is mounted readable by everyone.
# hadolint ignore=DL3008
RUN --mount=type=secret,id=animonio-cache,target=/etc/ssl/certs/ca-certificates.crt,mode=0444 \
    apt-get update \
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
 && rm -rf /var/lib/apt/lists/* \
 && systemctl mask getty.target getty-static.service getty@.service autovt@.service serial-getty@.service \
    console-getty.service systemd-vconsole-setup.service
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
