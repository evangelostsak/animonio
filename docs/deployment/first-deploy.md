# First Deploy 🛫

This guide prepares a server and runs the first deploy from the containerised controller.

## How a Deploy Runs ⚙️

`make deploy` starts a throwaway `controller` container with:

- the repository mounted read-only at `/workspace`, so the playbook and roles come from your checkout;
- your [workspace](../guides/workspaces.md), the folder that `WORKSPACE` names, mounted read-only at `/srv/workspace`, so the inventory comes from there;
- the vault password file named by `VAULT_PASSWORD_FILE` mounted read-only;
- the SSH agent socket named by `SSH_AUTH_SOCK` mounted, so the container uses the keys loaded in your agent without ever holding a private key.

It first runs `make inventory-check`, then `ansible-playbook` with [playbooks/site.yml](../../playbooks/site.yml) against the inventory.
`INVENTORY` is the name of a folder below `inventories/` of the workspace, such as `production`.

## Prepare the Server 🖥️

1. Install Debian 13 (trixie) for production and give the server a public address.
   The `controller` image runs the same release, so `make up` and `make test-deploy` deploy onto the system your server runs; the `docker` role also supports the Ubuntu releases in [its README](../../roles/docker/README.md#supported-releases-).
2. Create a deploy user with `sudo` rights, for example `animonio`.
3. Put your public SSH key into `~animonio/.ssh/authorized_keys` and confirm `ssh animonio@<server>` works.
4. Point the DNS records for the domain you plan to serve (an `A` record, and `AAAA` for IPv6) at the server.
5. On a server with an NVIDIA GPU, install the NVIDIA driver, 580 or newer for the CUDA 13.0 build of the `comfyui` image, until `nvidia-smi --list-gpus` lists the GPU, and set `animonio_gpu: true` in the inventory; the [nvidia role](../../roles/nvidia/README.md) installs the container toolkit, and a GPU host without a working driver stops the deploy before anything changes.

## Prepare the Workstation 💻

1. Load your key into the SSH agent: `ssh-add ~/.ssh/<key>`; `ssh-add -l` MUST list it.
2. Create the vault password file outside the repository and the workspace, and restrict it: `chmod 600 ~/.config/animonio/vault-password`.
3. Create a [workspace](../guides/workspaces.md#create-one-) if you have none, and name it for every command below: `export WORKSPACE=~/animonio-workspace`.
4. Scaffold the inventory: `make inventory-new NAME=production`.
5. Replace every `FILL_ME` in `$WORKSPACE/inventories/production/host_vars/server/main.yml` (see [inventory.md](inventory.md) for every variable), and rename the host `server` in `hosts.yml` and `host_vars/` if you like.
6. Pin the server's host key so the controller can verify it; the scaffolded `ansible_ssh_common_args` already points SSH at this file, and host key checking stays on:

   ```bash
   ssh-keyscan -H <server> >> $WORKSPACE/inventories/production/known-hosts
   ```

7. Fill in and encrypt any `vault.yml` inside the controller; `FILE` is a path within the workspace: `make vault-encrypt FILE=inventories/production/host_vars/server/vault.yml VAULT_PASSWORD_FILE=~/.config/animonio/vault-password`.

## Deploy 🚢

```bash
make build
make inventory-check INVENTORY=production VAULT_PASSWORD_FILE=~/.config/animonio/vault-password
make deploy-check INVENTORY=production VAULT_PASSWORD_FILE=~/.config/animonio/vault-password SSH_AUTH_SOCK=$SSH_AUTH_SOCK
make deploy INVENTORY=production VAULT_PASSWORD_FILE=~/.config/animonio/vault-password SSH_AUTH_SOCK=$SSH_AUTH_SOCK
```

`make deploy-check` runs the playbook in check mode with diffs and changes nothing.
Every target stops with a message naming any variable you left out.
`TAGS=docker`, `TAGS=nvidia`, or `TAGS=animonio` limits a deploy to one role; `TAGS=animonio` redeploys the stack without touching the Docker installation.
A deploy brings no character, environment, or project to the server; [workspace.md](workspace.md) shows the targets that do.

## Update and Roll Back 🔁

The stack runs the app image at the `animonio_version` set in the inventory, so the inventory is the only thing that changes between releases.

1. To update, set `animonio_version` in `$WORKSPACE/inventories/production/host_vars/server/main.yml` to the new release and run `make deploy`.
2. To roll back, set `animonio_version` back to the previous release and run `make deploy` again.

Either way Compose recreates only the services that run the app image; the other services keep running, and the named volumes keep downloaded models.
A version that is `latest` or missing stops the deploy before anything changes.
