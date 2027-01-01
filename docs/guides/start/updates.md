# Updates and Servers 🔁

This page says how to get a newer Animonio, how to go back, and where it can run besides your own computer.

## Update Animonio ⬆️

```bash
cd ~/animonio
git switch main
git pull
make up
uv run animonio workspace check $WORKSPACE
```

- `make up` builds what is new and restarts only what has changed.
- An update changes nothing in your [workspace](../workspaces.md#updates-). The last command checks that the new version still understands everything in it, and names each field that needs a change.
- A film that you have already rendered stays as it is.

**Did it work?** The last command ends in `are whole`, and `make ps` lists every service as `healthy`.

## Go Back to the Version Before ⬇️

```bash
cd ~/animonio
git switch --detach 'main@{1}'
make up
```

`main@{1}` is where Animonio stood before the last `git pull` that brought something new.
Once the problem is solved, update as above.

**Did it work?** `git status` begins with `HEAD detached`, and `make ps` lists every service as `healthy`.

## Free the Disk 🧹

Every update leaves the images of the version before on the disk.
`docker image prune --all` deletes every image that no container uses, also those of other programs.
Going back after that builds the old images again.

## Remove Animonio 🗑️

```bash
cd ~/animonio
make down PURGE=true
docker image prune --all
```

Then delete the folder `~/animonio`.
Your workspace with everything you made stays until you delete it yourself.

## Run It on a Server 🖥️

A server can render while your computer is off.
It needs Debian or Ubuntu, a user with `sudo` rights, and SSH, and everything is set up from your own computer:

1. [First Deploy](../../deployment/first-deploy.md) prepares the server and brings the stack onto it, and says how to [update a server and go back](../../deployment/first-deploy.md#update-and-roll-back-).
2. [A Workspace on a Server](../../deployment/workspace.md) copies characters, places, and projects to it, renders there, and fetches the film.

**Did it work?** The commands of the second page leave the finished film on the server and copy it to you.
