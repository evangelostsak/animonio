# Deploy Tests 🚀

Deploy tests run `make deploy` the way production does: over SSH through a temporary SSH agent, with pinned host keys and a vault password file, against disposable systemd containers.
Those containers and the `controller` are privileged and so see the host's virtual terminals; their gettys and console setup are masked, because a login prompt on the terminal of a desktop session ends that session.
The `docker` role is deployed with `TAGS=docker` to every supported Debian and Ubuntu release, and the full playbook to Debian 13, where the app image arrives as a `docker save` archive the way the local inventory loads it, and the `worker` renders the narrated explainer through the `speech` service.
Every inventory of the suite lives in a workspace below `/tmp` that `animonio workspace new` makes, as it does for a user.
On the Debian 13 server, `make character-deploy` runs twice for a made-up companion, and only its frozen version arrives; `make environment-deploy` and `make project-deploy` then bring the forest and a project that plays in it, which the `worker` renders from its read-only mounts.
They also run `make up` twice under the Compose project `animonio-deploy-test`, so `inventories/local` is deployed into a fresh `controller` container without touching your own, probe Docker, the application services, and the `worker` CLI inside it, render the narrated explainer of a new workspace with `make render`, and remove it with `make down PURGE=true`.
Where Docker hands out the CDI device `nvidia.com/gpu=all`, they repeat that with `make up GPU=true` and prove that the controller, containers inside it, and exactly the listed GPU services see the workstation's GPUs; elsewhere, CI included, that test is skipped with the reason.
With `ANIMONIO_CACHE=true`, the servers resolve the host names of [cache/hosts.txt](../../cache/hosts.txt) to the `animonio-cache` container, trust its CA once their deploy installs `ca-certificates`, and get it as `animonio_download_cache` in their inventory, so their packages, images, and models come through it like the `controller`'s.
A `make up` that fails stops its test class at once, and the error ends with what Ansible printed last.
They need both images from `make build` and run with `make test-deploy`.
See [testing.md](../../docs/contributing/testing.md) for the rules.
