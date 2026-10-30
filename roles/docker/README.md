# Docker Role 🐳

Installs Docker Engine and the Compose plugin at exact versions from Docker's APT repository, holds them at those versions, and configures the daemon to rotate container logs.
A host that already runs the requested versions with the same log settings is left unchanged.
A changed daemon configuration restarts Docker before the role ends, so later roles start their containers on the final configuration.

## Supported Releases 🐧

| Distribution | Release |
|---|---|
| Debian | 13 (trixie) |
| Ubuntu | 24.04 (noble) |
| Ubuntu | 26.04 (resolute) |

Any other release fails at the first task with a message naming it.

## Variables 📋

Every variable is required and has no default; [meta/argument_specs.yml](meta/argument_specs.yml) rejects a missing or mistyped value before any task runs.
The values come from the inventory (see [inventory.md](../../docs/deployment/inventory.md)).

| Variable | Type | Meaning | Example |
|---|---|---|---|
| `docker_version` | str | Docker Engine version installed and held | `29.9.2` |
| `docker_compose_version` | str | Docker Compose plugin version installed and held | `5.6.1` |
| `docker_log_max_size` | str | Size at which one container log file is rotated | `10m` |
| `docker_log_max_file` | int | Number of rotated log files kept per container | `5` |

## Supply Chain 🔐

The repository signing key is downloaded from Docker and verified against a pinned SHA-256 checksum in [vars/main.yml](vars/main.yml) before APT trusts it.
Moving to a release Docker signs with another key requires updating that checksum in the same change.
