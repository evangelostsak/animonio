# Deployment 🚀

This directory explains how Animonio runs on a workstation and how it reaches a server.
Ansible runs only inside the `controller` image built by `make build`, so the workstation needs Docker and make, nothing else.

- [local.md](local.md): run the stack on your workstation with `make up`.
- [first-deploy.md](first-deploy.md): prepare a server and run the first deploy.
- [workspace.md](workspace.md): copy characters, environments, and projects of your workspace to a server.
- [inventory.md](inventory.md): inventory layout, checks, and every variable.
