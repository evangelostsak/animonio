# Problems 🩹

Each headline is something that can go wrong, followed by its message, its cause, and its cure.
What stands in `<...>` differs from case to case.

The first line that names an error is the one to look up; the lines after it often only follow from it.
When a render fails, the message also names a log, and `make shell` opens a shell in which you can read it with `docker compose --project-directory /opt/animonio exec worker cat <log>`.

## Docker 🐳

### Docker Refuses You

```text
permission denied while trying to connect to the docker API at unix:///var/run/docker.sock
```

- **Cause:** your account is not in the group `docker`, or you have not logged in again since it was added.
- **Cure:** run `sudo usermod --append --groups docker "$USER"`, then log out and in again.

### Docker Does Not Run

```text
failed to connect to the docker API at unix:///var/run/docker.sock; check if the path is correct and if the daemon is running
```

- **Cause:** Docker is not installed or has stopped.
- **Cure:** run `sudo systemctl start docker`. If there is no such service, [install the tools](quick-start.md#1-install-the-tools-).

### The Disk Is Full

```text
no space left on device
```

- **Cause:** images, models, and earlier versions of Animonio fill the disk.
- **Cure:** `docker system df` shows how much Docker holds. `docker image prune --all` deletes every image that no container uses, also those of other programs; they are downloaded or built again when they are needed.

## The Stack 🧱

### The Stack Is Not Running

```text
service "controller" is not running
```

- **Cause:** you have not started the stack, or the computer was restarted.
- **Cure:** run `make up`.

### The Download Cache Is Not Running

```text
animonio-cache is not healthy: run 'make cache-up' or set ANIMONIO_CACHE=false to download straight from upstream
```

- **Cause:** `ANIMONIO_CACHE=true` is set, but the [download cache](../../deployment/local.md#download-cache-) is stopped.
- **Cure:** run `make cache-up`, or `unset ANIMONIO_CACHE` to work without it.

## Your Workspace 📁

### No Workspace Is Named

```text
WORKSPACE is required: run 'make <target> WORKSPACE=<value>'
```

- **Cause:** a new terminal does not know your workspace.
- **Cure:** run `export WORKSPACE=~/animonio-workspace`, or put that line into your `~/.bashrc`.

### The Folder Is Not a Workspace

```text
<folder>/workspace.yml does not say 'format: 1'
```

- **Cause:** `WORKSPACE` names another folder, or one that does not exist.
- **Cure:** correct the path, or create a workspace with `uv run animonio workspace new <folder>`.

### The New Workspace Is Refused

```text
<folder>: holds something already: name a new or an empty folder
```

- **Cause:** the folder is not empty. Perhaps you have created the workspace already.
- **Cure:** use the workspace that is there, or name another folder.

## The Project File 📄

### The File Cannot Be Read

```text
project.yml: line <n>, column <n>: expected ',' or '}', but got ':'
```

- **Cause:** YAML reads a character as part of its own language, most often a colon in a sentence without quotation marks.
- **Cure:** put the sentence into quotation marks: `text: "Look: a bird."`. If the line looks right, look at the one before it for a missing bracket.

### A Field Is Unknown

```text
project.yml: <field>: is not a known field
```

- **Cause:** the name is misspelled or stands in the wrong place.
- **Cure:** compare it with the tables of [project-format.md](../../reference/project-format.md).

### A Name Is Unknown

```text
project.yml: <field>: unknown <kind> '<name>', expected one of: <names>
```

- **Cause:** the file uses a name that it does not declare, such as a speaker who is missing under `characters`.
- **Cure:** use one of the names in the message, or declare the new one.

### A File Is Missing

```text
project.yml: <field>: '<path>' is not a file
```

- **Cause:** the path is wrong, or the file lies somewhere else.
- **Cure:** put the file into the folder of the project, and write its path from there, such as `assets/meadow.svg`.

### A Frozen Version Is Missing

```text
<folder>/v<N>: is missing, so <id>@v<N> is not frozen
```

- **Cause:** the character or environment has no such version. A character that you copied or changed has to be frozen first.
- **Cure:** look for the folders `v1`, `v2`, and so on next to it, and name one of them, or freeze it: `uv run animonio character freeze --characters $WORKSPACE/characters <id>`.

### The Camera Shows Too Much

```text
scene <id>: <seconds> s after its start the camera shows <metres> m beyond the <side> edge of <environment>
```

- **Cause:** the camera sees past the end of the environment.
- **Cure:** choose a closer `frame`, let the character stop earlier, or make the [environment](../building-environments.md#edges) larger.

## The Voices 🎙️

### A Line Is Not Spoken

```text
speak failed: line <id>: voice '<voice>' at <address>: the engine broke off the take: <reason>
```

- **Cause:** the speech engine does not know the name behind `voice`.
- **Cure:** use a name from [Choosing a Voice](../choosing-voices.md#every-voice-), spelled exactly like there.

### A Line Is Perhaps Wrong

```text
warning: line <id>: likely bad take, word error rate <number> above <number>, heard <words>
```

- **Cause:** the words that Animonio hears in the line differ from its `text`. The film is made all the same.
- **Cure:** listen to the line. If it is fine, as with a rare name, ignore the warning. If not, write the word as it sounds, or record the line again.

### A Recording Is Silent

```text
line <id>: recording <file> holds no sound that is loud enough to measure
```

- **Cause:** the file is empty, or the microphone was off.
- **Cure:** listen to the file, and record it again.

## The Finished Film 🎞️

### Too Long Without Speech

```text
failed: no speech from <seconds> s to <seconds> s, <seconds> s, longer than <seconds> s
```

- **Cause:** nobody speaks for longer than the project allows, which often means that a line went missing.
- **Cure:** if the pause is meant to be there, raise `warn_silence` and `fail_silence` in the [verification](../../reference/project-format.md#verification-) section of the project.

## Something Else 🔎

- Every command names what is wrong with the file and the place in it. [The reference](../../reference/README.md) explains every field.
- If you cannot find the cause, [open an issue](../../../CONTRIBUTING.md#what-you-can-contribute-) with the command, the whole message, and what you expected. Leave out private pictures, recordings, and texts.
