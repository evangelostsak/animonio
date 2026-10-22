# Cheatsheet 📋

Each everyday situation has a skill that drives the agent through it.
The skills are portable across projects and installed per [Before the First Task](README.md#before-the-first-task-); the repository's own rules in [AGENTS.md](../../../AGENTS.md) and `docs/agents/` still apply while a skill runs.

## How to Use 🧭

Type the name of the skill behind a slash and add what it is about, for example `/explain src/animonio/pipeline/run.py` or `/triage` with the link of the failed run.
A sentence that names the skill does the same.
`/help-skills` shows every installed skill and what it does.

## Skills 🗂️

| Situation | Skill |
|---|---|
| Turning a request into a plan before work starts | `plan` |
| Pinning down an underspecified task | `active-listening` |
| Letting the agent work hands-off to a goal | `robot` |
| Understanding what a piece of code does | `explain` |
| Running the tests | `test` |
| Getting failing tests green | `test-fix` |
| A GitHub Actions run failed and needs triage | `triage` |
| Pulling logs and artefacts out of a CI run | `ci-artifacts` |
| Watching a CI run or build and fixing regressions as they appear | `observe` |
| Cleaning up the uncommitted changes before a commit | `refactor` |
| Committing with `--no-verify` (explicit, one commit only) | `commit-no-verify` |
| Committing the staged bundle and staging the next one | `commit-next` |
| Bringing a fix over from another branch | `merge-fix` |
| Hardening a root cause or design decision | `dialectic` |
| Hostile review against SPOT, DRY, KISS, SRP, and security | `sceptic` |
| Constructive criticism of a plan, design, or text | `criticize` |
| Reviewing for over-engineering | `ponytail-review` (diff) or `ponytail-audit` (whole repository) |
| Checking licence and legal soundness of a commit | `advocate` |
| Deciding what to build next | `auto-feature` |
| Seeing everything currently in flight | `status-matrix` |
| Scanning for security issues and leaked secrets | `medusa` |
| Freeing disk space agents filled | `cleanup` |
| Consolidating the last 24 hours of agent work into memory | `dream` |

## Shortcuts ⌨️

The `shortcuts` skill expands the one-word messages `sobu`, `soco`, `socobu`, `socon`, `sona`, and `sote`.
Agents MUST expand them before acting (see [AGENTS.md](../../../AGENTS.md#shortcuts-)).
