# Your Workspace 📁

A workspace is one folder of your own that holds everything you make with Animonio.
It lies outside of the folder of Animonio, so your work stays private, survives every update, and is backed up by copying one folder.

## Create One 🌱

Run this in the folder of Animonio:

```bash
uv run animonio workspace new ~/animonio-workspace
export WORKSPACE=~/animonio-workspace
```

- The new workspace holds a copy of each public dummy, the forest, and from [examples/](../../examples/README.md) every project, an action, a small movement, and a situation. They are yours to change, rename, and delete.
- A folder that already holds something is refused, and so is one inside the folder of Animonio.
- `export` lasts as long as the terminal. Put the line into your `~/.bashrc`, or give `WORKSPACE=<folder>` to every `make` command.
- The path MUST NOT hold a space.

With the stack of the [quick start](start/quick-start.md) running, a new workspace renders at once:

```bash
make render PROJECT=speaking-dummy
```

The video is `videos/speaking-dummy.mp4` in your workspace, next to its captions, its poster, and its report.

## What It Holds 🗂️

| Path | What it holds | Page |
|---|---|---|
| `workspace.yml` | The version of this layout, `format: 1` | this page |
| `characters/<id>/` | Characters with their frozen versions | [modelling-characters.md](modelling-characters.md) |
| `characters/companions/<id>/` | Companions on four legs | [modelling-companions.md](modelling-companions.md) |
| `environments/<id>/` | Places with their frozen versions | [building-environments.md](building-environments.md) |
| `actions/<skeleton>/<name>.yml` | Actions of your own | [writing-actions.md](writing-actions.md) |
| `movements/<skeleton>/<name>.yml` | Small movements of your own | [writing-situations.md](writing-situations.md#small-movements-) |
| `situations/<skeleton>/<name>.yml` | Situations of your own | [writing-situations.md](writing-situations.md) |
| `projects/<name>/` | One folder for each video, with its `project.yml` and the pictures, sounds, and clips it uses | [writing-projects.md](writing-projects.md) |
| `recordings/` | Voices and sounds that you recorded | [recording-voices.md](recording-voices.md) |
| `inventories/<name>/` | Your servers, with their secrets encrypted | [inventory.md](../deployment/inventory.md) |
| `videos/` | Finished videos, with their captions, posters, and reports | [render.md](../reference/render.md) |

- `<skeleton>` is `two-legged` or `four-legged`. A project of the workspace names the files in there like those that come with Animonio: `actions/two-legged/shrug.yml` is the action `shrug`.
- `recordings/` only keeps your files together. No command looks into it by itself, so copy what a video uses into the folder of its project.
- A folder may be missing until you need it.
- You can keep other files in the workspace, such as photos and notes next to a character. Animonio leaves them alone.

### Workspace File

`workspace.yml` marks the folder as a workspace, and every command that takes `WORKSPACE` refuses a folder without it.

| Field | Type | Default | Description |
|---|---|---|---|
| `format` | integer | required | Version of the layout of the workspace; this one is 1. |

## Make It Yours ✏️

Copy a folder and change the copy, so that the example stays there to compare with:

```bash
cp --recursive $WORKSPACE/projects/speaking-dummy $WORKSPACE/projects/my-first-video
```

- The names of folders are lowercase words joined by hyphens, such as `my-first-video`.
- A copied character still holds the frozen versions of the original. Delete its `v<N>/` folders, change it, and freeze it under its new name.
- `make` commands take names and not paths: `CHARACTER=max`, `CHARACTER=companions/rex`, `ENVIRONMENT=old-mill`, `PROJECT=my-first-video`, `INVENTORY=production`.
- `animonio` commands take paths: `uv run animonio character freeze --characters $WORKSPACE/characters max`.

## What Leaves It 🔒

| Command | What it copies, and where to |
|---|---|
| `make render` | The folder of the project, the frozen versions of all characters and environments, and the folders `actions/`, `movements/`, and `situations/`, into the local stack |
| `make character-deploy`, `make environment-deploy` | The frozen versions of one character or environment to your servers |
| `make project-deploy` | The folder of one project, and the folders `actions/`, `movements/`, and `situations/`, to your servers |

Nothing else leaves the workspace: no script, photo, draft, recording, or note.
Everything next to a `project.yml` belongs to that project and is copied with it, and those three folders are copied whole, so keep private notes somewhere else.
[workspace.md](../deployment/workspace.md) describes the copies to a server.

## Updates 🔁

- An update of Animonio changes no file of a workspace, and no command changes a frozen version.
- Animonio writes into a workspace only when you ask for a result: `make render` writes into `videos/` and replaces the last video of the same project, and the commands that build, freeze, rig, or unpack write into the folder that you name.
- When a new version of Animonio reads a file in another way, it says so with the path of the file and the field to change, such as `projects/tour/project.yml: title: is not a known field`. A workspace with another layout is refused with the path of its `workspace.yml`.

After every update, run the check of the next section.

## Check It ✅

```console
$ uv run animonio workspace check $WORKSPACE
/home/ann/animonio-workspace: 3 frozen versions, 3 own files, and 6 projects are whole
```

The check compares every file of every frozen version with the digest in its `manifest.yml`, reads every action, small movement, and situation of your own, and reads every `project.yml` with the files and the frozen versions it names.
It prints each file that is damaged, missing, or not listed, and fails when there is one.

It cannot judge what has no digest: photos, scripts, drafts, recordings, and finished videos.
Compare those with a backup.

## Back It Up 💾

Back up the whole folder that `WORKSPACE` names, and nothing else of Animonio: everything else can be downloaded or built again.
Keep the password of your encrypted inventories, the file that `VAULT_PASSWORD_FILE` names, somewhere safe too, but not next to them.

**A mirror is not a backup.**
A tool that makes a second folder equal to the first also copies your mistakes: a file that you deleted, or that broke, is soon gone or broken in the mirror as well.
Use a tool that keeps older states, and let it keep some of them for long:

- the last days, for a mistake that you notice at once,
- the end of every month, for one that you notice late,
- the state of every finished video and every frozen character.

A rule such as "keep the last 30" alone is not enough, because it forgets a deleted file after 30 backups, noticed or not.
Keep one copy on another device, and one at another place.

[restic](https://restic.net/) does all of that and encrypts what it stores:

```bash
restic --repo /mnt/backup/animonio init
restic --repo /mnt/backup/animonio backup $WORKSPACE
restic --repo /mnt/backup/animonio forget --keep-daily 14 --keep-weekly 8 --keep-monthly unlimited
```

`init` runs once and asks for a password; without it nobody can open the backup.

## Restore It 🩹

1. Restore into a new folder, and never over the one you have: `restic --repo /mnt/backup/animonio restore latest --target <new folder>`. An older state has its own name in `restic --repo /mnt/backup/animonio snapshots`.
2. Check it: `uv run animonio workspace check <new folder>/<path of the workspace>`.
3. When the old folder still exists, list the differences: `diff --recursive --brief <old folder> <restored folder>`.
4. Point `WORKSPACE` at the restored folder.

Try this once before you need it.

## Move Existing Work Into It 🚚

Work that lies somewhere else is copied first, compared, and only then deleted.
This copies a character and names every file that is missing or differs in a single byte:

```bash
cp --archive <old folder>/max $WORKSPACE/characters/
diff --recursive <old folder>/max $WORKSPACE/characters/max
```

`diff` MUST print nothing.
Delete the old folder after that, and after the next backup.
