# Agent Sandbox 🏖️

Every shell command of an agent runs in a sandbox that the operating system enforces.
It decides which files and hosts a command can reach, whatever the command is, and is set up under `sandbox` in [.claude/settings.json](../../../.claude/settings.json).
Which commands start at all is decided before, by the rules in [settings.md](settings.md).

## Installation 📥

| System | What it needs |
|---|---|
| Debian, Ubuntu, and Ubuntu under WSL2 | `sudo apt-get install --no-install-recommends bubblewrap socat` |
| macOS | Nothing; `sandbox-exec` is part of the system |

## Always On 🔒

| Setting | Value | What would happen otherwise |
|---|---|---|
| `enabled` | `true` | Each operator would have to remember to turn the sandbox on. |
| `failIfUnavailable` | `true` | Without `bwrap` or `sandbox-exec`, commands would run unprotected, and nobody would notice. |
| `allowUnsandboxedCommands` | `false` | A command could leave the sandbox with `dangerouslyDisableSandbox`. |
| `autoAllowBashIfSandboxed` | `true` | An agent would ask before every command as soon as `Bash(*)` is taken off the `allow` list. |

What cannot work in the sandbox, such as a signed commit, is run by the operator in a terminal of their own.

## Files That Can Be Written ✍️

| Path | Who writes there |
|---|---|
| `.` | The agent, when it changes the repository |
| `/tmp` | The agent, for logs and drafts ([AGENTS.md](../../../AGENTS.md#temporary-files-)) |
| `~/.cache/gh` | `gh`, which keeps answers of GitHub there; its login is in `~/.config/gh` and cannot be changed |
| `~/.cache/uv` | uv, which keeps downloaded packages and Python versions there |

A new tool with a cache gets its own line in the change that brings the tool.
The path MUST be as narrow as the tool allows and MUST NOT hold secrets.

The sandbox also protects files in the root of the repository that programs load by themselves, such as `.bashrc`, `.gitconfig`, and `.vscode`.
It covers them with empty ones while a command runs, and git would list these as new, so [.gitignore](../../../.gitignore) names them.

## Files That Cannot Be Read 🚫

| Path | What is in it |
|---|---|
| `~/.ssh/id_*` for `rsa`, `dsa`, `ecdsa`, `ecdsa_sk`, `ed25519`, and `ed25519_sk` | Private SSH keys; why the rest of the folder is open is in [security.md](security.md#ssh-keys-have-their-usual-names-) |
| `~/.gnupg` | GPG keys, which is why agents do not sign commits ([settings.md](settings.md#unsigned-commits-)) |
| `~/.git-credentials`, `~/.netrc` | Passwords and tokens for git, `curl`, and other programs |
| `~/.docker/config.json` | Logins to image registries |
| `~/.aws`, `~/.config/gcloud`, `~/.kube` | Access to cloud accounts and clusters |

An agent does not read them even when the task asks for it.

## Network 🌐

Commands reach GitHub (`github.com`, `*.github.com`, `*.githubusercontent.com`) for git, `gh`, and files, and PyPI (`pypi.org`, `files.pythonhosted.org`) for the packages in `uv.lock`.
Claude Code asks before it lets a command connect to any other host.
A tool that always needs another host brings it into `allowedDomains` in its own change.

Two more settings open what tests and tools need:

- `allowAllUnixSockets`: Docker and the SSH agent are reached through sockets.
- `allowLocalBinding`: a test can start a server on `localhost`.

On a network that you do not trust, close more of it in `.claude/settings.local.json`.
