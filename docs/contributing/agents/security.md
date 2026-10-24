# What the Agent Policy Relies On 🛡️

An agent runs commands on your workstation, and [.claude/settings.json](../../../.claude/settings.json) limits them in two ways.
The rules in [settings.md](settings.md) look at the text of a command and decide whether it starts.
The sandbox in [sandbox.md](sandbox.md) does not care about the text and limits what a running command can reach.

Neither is enough alone.
A rule cannot know every way to write a command, and the sandbox lets a command delete the repository, because the agent has to write there.

Both only protect a workstation on which the following is true.
Where something is not, change your `.claude/settings.local.json` as described before you start an agent.
A new rule that relies on something else MUST add it to this page.

## The Sandbox Runs ⚙️

Every shell command is allowed because the sandbox is there.
With `failIfUnavailable`, Claude Code refuses to start without it, and with `allowUnsandboxedCommands` set to `false`, a command cannot ask to be let out.
When the sandbox does not start, repair it ([sandbox.md](sandbox.md#installation-)) and leave both settings alone.

## Few Paths Are Writable ✍️

No rule limits where a command writes; only `allowWrite` does.
A path such as `~` in that list would hand your whole home directory to every command, so a new entry deserves the same care as the removal of a `deny` rule.

## Your Containers Can Be Lost 🧪

An agent may use `docker` without a question for everything but starting, building, and pushing, and that includes stopping and deleting containers and volumes.
On a workstation with containers that you cannot lose, add `Bash(docker *)` to your local `ask` or `deny` list.

## Questions Are Read 👀

Commits, new containers, and changes on GitHub or to the policy wait for your yes.
That helps only if you read what you say yes to: look at the diff before a commit, and at the mounted folders and options before a container.

## Docker Means Root 🔓

Whoever can talk to `/var/run/docker.sock` can start a container that has the whole disk mounted, and the writable paths do not matter to it.
The sandbox leaves the socket open (`allowAllUnixSockets`), because the tests need Docker, and the question before `docker run` is what stands in between.
If that is too little for you, block the socket locally; the agent then works without Docker.

## Secrets Are Listed 🔐

A command can read every file that `denyRead` does not name, and what it reads can end up in the transcript.
The list has the usual places for credentials, but not `~/.config/gh`, without which `gh` does not work.
If you keep secrets elsewhere, such as in `~/.azure` or `~/.config/op`, add these places; the ones that others use too belong in the shared file.

## SSH Keys Have Their Usual Names 🔑

`git fetch` over SSH reads `known_hosts` and `config` in `~/.ssh`, so the folder is not blocked, only the private keys under their default names.
A key with another name has to be added to `denyRead` locally.

To log in, `ssh` asks the running SSH agent.
A command can therefore use each key that is loaded there, without ever seeing it, and `git push` is denied for that reason too.
When no SSH agent runs, a fetch ends with `Permission denied (publickey)`.
