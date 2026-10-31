ARG BASE_IMAGE
FROM ${BASE_IMAGE}
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
# Exception: the target mirrors a freshly installed server, so its packages track the digest-pinned base release.
# hadolint ignore=DL3008
RUN apt-get update \
 && apt-get install -y --no-install-recommends openssh-server python3 sudo systemd systemd-sysv \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --create-home --shell /bin/bash animonio \
 && echo "animonio ALL=(ALL) NOPASSWD: ALL" > /etc/sudoers.d/animonio \
 && chmod 0440 /etc/sudoers.d/animonio \
 && install -d -m 0700 -o animonio -g animonio /home/animonio/.ssh \
 && systemctl enable ssh
ENV container=docker
STOPSIGNAL SIGRTMIN+3
CMD ["/sbin/init"]
