# Scripts 🧰

This directory holds the shell scripts that `make` targets run on the workstation itself, outside the `controller` container.
Each area has its own subdirectory, and the README in each subdirectory names its entry points and the targets that run them.
Run a script through its `make` target, never directly; [CONTRIBUTING.md](../CONTRIBUTING.md#testing-) lists the targets.

- [system/](system/README.md) holds host-facing helpers that change the workstation's own system.
