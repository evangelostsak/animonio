# Quick Start 🚀

This page leads from a fresh Debian or Ubuntu computer to your first film.
[Your computer](computer.md) says what it needs and how long everything takes.

## What Starts on Your Computer 📦

`make up` starts one container that holds everything Animonio runs.
It has a Docker of its own inside, with the same setup that a server gets.

- It opens no port, so nobody on your network can reach it.
- `make down` stops it, and `make down PURGE=true` also removes what it downloaded.
- It is a [privileged container](../../deployment/local.md#how-it-runs-): like Docker itself, it runs with administrator rights, so use a copy of Animonio that you trust.

## 1. Install the Tools 🧰

Animonio needs git, make, [Docker](https://docs.docker.com/engine/install/), and [uv](https://docs.astral.sh/uv/).
This installs all four, Docker and uv with the scripts of their makers:

```bash
sudo apt-get update
sudo apt-get install --yes ca-certificates curl git make
curl -fsSL https://get.docker.com | sudo sh
sudo usermod --append --groups docker "$USER"
curl -LsSf https://astral.sh/uv/install.sh | sh
```

The fourth line lets you use Docker without `sudo`, which gives your account the rights of an administrator.
Log out and in again, so that it takes effect.

## 2. Make a Film 🎬

```bash
git clone https://github.com/evangelostsak/animonio.git ~/animonio
cd ~/animonio
uv run animonio workspace new ~/animonio-workspace
export WORKSPACE=~/animonio-workspace
make up
make render PROJECT=speaking-dummy
```

The first `make up` downloads and builds everything, so it takes the longest.
Your [workspace](../workspaces.md) is the folder that holds everything you make.

## 3. Did It Work? ✅

The last line of `make render` ends like this:

```text
speaking-dummy.mp4: verified; report /var/lib/animonio/output/speaking-dummy/speaking-dummy.render.json
```

Open `~/animonio-workspace/videos/speaking-dummy.mp4`.
A wooden dummy speaks on a meadow, and then in the snow with a flag in its hand.

If something else happened, look it up in [Problems](problems.md).

## 4. Change It ✏️

1. Open `~/animonio-workspace/projects/speaking-dummy/project.yml` in an editor.
2. Write another sentence into the `text` of the line `meadow-1`.
3. Run `make render PROJECT=speaking-dummy` again. Only the line that you changed is spoken again.

In a new terminal, run `cd ~/animonio` and `export WORKSPACE=~/animonio-workspace` first.
After a restart of the computer, run `make up` again.

[Writing a Project](../writing-projects.md) starts your own film.
