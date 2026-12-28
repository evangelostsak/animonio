# A Workspace on a Server 🧳

Three targets copy what a render needs from your [workspace](../guides/workspaces.md) to the servers of an inventory.
Everything else stays on your workstation: scripts, model sources, pictures, drafts, and recordings.

| Target | What it copies |
|---|---|
| `make character-deploy CHARACTER=<id>` | The frozen versions of one character, such as `dummy` or `companions/dummy` |
| `make environment-deploy ENVIRONMENT=<id>` | The frozen versions of one environment, such as `forest` |
| `make project-deploy PROJECT=<name>` | The folder of one project, with its `project.yml` and the files next to it, and the folders `actions/`, `movements/`, and `situations/`, which every project can use |

## Before You Start ✅

- The server MUST have a stack that [make deploy](first-deploy.md#deploy-) deployed, because the deploy creates the directories and mounts them into the `worker`.
- A character or an environment MUST have a frozen version, which `animonio character freeze` or `animonio environment freeze` writes.
- `make build` MUST have built the `controller` image, and your SSH agent MUST hold the key of the server, as for `make deploy`.

## Copy 🚚

```bash
export WORKSPACE=~/animonio-workspace
make character-deploy CHARACTER=dummy INVENTORY=production VAULT_PASSWORD_FILE=~/.config/animonio/vault-password SSH_AUTH_SOCK=$SSH_AUTH_SOCK
make environment-deploy ENVIRONMENT=forest INVENTORY=production VAULT_PASSWORD_FILE=~/.config/animonio/vault-password SSH_AUTH_SOCK=$SSH_AUTH_SOCK
make project-deploy PROJECT=forest-walk INVENTORY=production VAULT_PASSWORD_FILE=~/.config/animonio/vault-password SSH_AUTH_SOCK=$SSH_AUTH_SOCK
```

Each target checks the inventory like `make deploy`, then runs [playbooks/workspace.yml](../../playbooks/workspace.yml) in a throwaway `controller` container, which reads the workspace and cannot write to it.

- Of a character or an environment it copies every folder `v<N>` that holds a `manifest.yml`, and nothing else.
- It stops with a message, before it connects to a server, when there is no frozen version or no `project.yml`.
- It stops with a message when a server has no directory for it yet; `make deploy` creates it.
- It restarts nothing: the running `worker` sees the new files at once.
- A second run changes nothing.
- It deletes nothing, so a version that only the server holds stays there, and so does a file that you removed from a project or an action that you renamed.

A frozen version never changes, so a changed character reaches the server as its next version.

## Where the Server Keeps It 🗄️

| On the server, owned by `root` | In the `worker`, mounted read-only |
|---|---|
| `/opt/animonio/characters/<id>/v<N>/` | `/usr/share/animonio/characters/<id>/v<N>/` |
| `/opt/animonio/environments/<id>/v<N>/` | `/usr/share/animonio/environments/<id>/v<N>/` |
| `/opt/animonio/actions/<skeleton>/<name>.yml` | `/usr/share/animonio/actions/<skeleton>/<name>.yml` |
| `/opt/animonio/movements/<skeleton>/<name>.yml` | `/usr/share/animonio/movements/<skeleton>/<name>.yml` |
| `/opt/animonio/situations/<skeleton>/<name>.yml` | `/usr/share/animonio/situations/<skeleton>/<name>.yml` |
| `/opt/animonio/projects/<name>/` | `/usr/share/animonio/projects/<name>/` |

For a companion, `<id>` is `companions/<name>`.
A render on the server reads all of them from the mounts:

```bash
docker compose --project-directory /opt/animonio exec worker animonio render --engines /etc/animonio/engines.yml --characters /usr/share/animonio/characters --environments /usr/share/animonio/environments --workspace /usr/share/animonio --work /var/lib/animonio/work/forest-walk --workers 2 --output /var/lib/animonio/output/forest-walk.mp4 /usr/share/animonio/projects/forest-walk/project.yml
docker compose --project-directory /opt/animonio cp worker:/var/lib/animonio/output/forest-walk.mp4 .
```

The directories are part of the stack directory and no Docker volumes, so `docker compose down --volumes` keeps them.
To remove something from a server, delete its folder there.

## Local Stack 💻

The local stack needs none of these targets: `make render` copies the project, the frozen versions of every character and environment, and your own actions, small movements, and situations into the `worker` for each render (see [render.md](../reference/render.md#running-stack-)).
