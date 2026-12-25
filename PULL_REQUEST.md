# Pull Requests 🔁

This page says how a pull request in this repository is titled, described, opened, and changed.
An author, human or agent, MUST follow it and does not need to read earlier pull requests for their style.

## Before You Open One ✅

- The branch MUST be pushed, and its head on GitHub MUST be the local head.
- The list of changed files against `main` MUST hold nothing private: `characters/` and `environments/` hold only the public dummies and the forest, and nothing from anybody's [workspace](docs/guides/workspaces.md) belongs in the repository. [make private-check](docs/contributing/workflow.md#pushing-) MUST have passed before the push.
- One pull request MUST hold one topic, and it MUST target `main`.
- A pull request from anybody but the maintainer MUST link its [issue](CONTRIBUTING.md#what-you-can-contribute-) with `Closes #<n>` in the summary, and every suite that the change needs MUST have passed on the author's computer.
- When it builds on a branch that is not merged yet, the description MUST start with `**Merge #<n> first.**`.

## Title 🏷️

- A pull request that brings a new feature is titled after it, in sentence case: `Environments and camera`.
- Any other title follows the [commit subject rules](docs/contributing/workflow.md#commits-): `Add a guide for pull requests`.

## Description 📝

The description has two sections, `## Summary` and `## Tests`, in this shape:

```markdown
## Summary

<What changes and why, in one sentence for someone who uses animonio.>

- <What an author can do now, one ability per bullet.>
- <The new example and the page that documents it, both linked.>

**New commands:** <commands, options, and Make targets that did not exist before.>

**Changed command:** <what someone must now type differently, and why.>

**Moved:** <modules or folders with a new place, and that their behaviour is the same.>

**Fixed on the way:** <what went wrong, why, and which test covers it.>

**Limits:** <what it does not do yet.>

## Tests

Run locally, because <reason>. `ci.yml` needs no change: <reason>.

- `make lint` and `make test`: <n> rule, <n> unit, and <n> integration tests pass, with 100 % coverage.
- `make test-mutation`: all <n> mutants are caught, without a timeout.
- `make test-image`: <n> tests pass.
- `make test-e2e`: <n> tests pass. <Which golden frames are new, changed, or unchanged, and why.>
- `make test-speech` and `make test-deploy`: pass, run by the operator on the workstation.
```

- A bold paragraph that has nothing to say MUST be left out, not filled with "none".
- A feature that is only partly done MUST be described as such, with what is missing and what it waits for under `**Limits:**`.
- A new dependency, model, or vendored file MUST be named with its license.
- A description by an agent ends with the attribution line of the agent.

## Style ✍️

- The [writing rules](docs/contributing/documentation.md) apply: English, whole sentences, no em dashes, one sentence never broken across lines.
- Results come before mechanics. How it works is only described where a reviewer could not see it in the diff.
- A summary SHOULD fit on one screen: about six bullets of one or two sentences. Details belong in the linked page under `docs/`.
- Links to files MUST be full URLs with the commit, `https://github.com/evangelostsak/animonio/blob/<full commit hash>/<path>`. A link to a branch breaks when the branch is deleted after the merge, and a relative link does not lead to the file.
- The text MUST NOT describe the looks of a private character, name a private project, or hold a secret, a personal detail, or a path on someone's computer.

## Test Results 🧪

- Every suite that [CONTRIBUTING.md](CONTRIBUTING.md#testing-) asks for MUST be listed with its result in numbers.
- A suite that did not run MUST be listed as `not run`, with the reason.
- A result MUST say where it comes from: a CI run with its link, a local run, or a run by the operator.
- A test that failed and passed later MUST be named, with the cause and what ran again.
- When code changed after a suite had run, the description MUST say what changed and which tests ran again.
- `make test-external` is listed when a model or its script changed, and `make image-scan` when an image or a dependency changed.
- A pull request that touches only documentation lists `make lint` and `make test-lint`, and says that nothing under `src/`, `tests/`, or `roles/` changed.

## Open and Change It 🚀

```bash
gh pr create --base main --head <branch> --title "<title>" --body-file <file>
gh pr view <n> --json state,headRefOid,mergeable
```

`gh pr edit` fails in this repository, because it asks GitHub for the retired classic projects.
A description is changed through the REST API:

```bash
gh api --method PATCH repos/evangelostsak/animonio/pulls/<n> -F body=@<file>
```

New commits that change the result or the tests MUST be followed by an updated description.
