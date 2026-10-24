# Contributing to Animonio

This page is where people and AI agents start before they change something in Animonio.

## What You Can Contribute 💡

Bug reports, ideas, and pull requests are welcome, and each of them starts with an issue:

1. Open an [issue](https://github.com/evangelostsak/animonio/issues/new/choose) that describes the exact problem: what you did, what happened, and what you expected. Add evidence, such as a screenshot, the error message, or a failed workflow run. For an idea, say what you cannot do today.
2. Make the change, and run the [checks](#testing-) that it needs on your computer. All of them MUST pass.
3. Open a pull request that links the issue, says what the change is meant to do, and lists the test results.

A security hole is the exception: [SECURITY.md](SECURITY.md) says how to report it in private.
A pull request without an issue or with a failing check is not reviewed.
The maintainer reviews every other one carefully and decides whether it is merged.

By opening a pull request, you agree that your change comes under the [license](LICENSE) of Animonio and that the maintainer may offer it under [another one](docs/license.md#another-license-for-a-company-) too.

## From Idea to Pull Request 🚀

1. Branch off `main`, in a fork if you cannot push here, with a name that says [what kind of change it is](docs/contributing/workflow.md#branches-).
2. Change one thing, with its tests and its page under `docs/`.
3. Run the [checks](#testing-) that the change needs.
4. [Commit](docs/contributing/workflow.md#commits-), check that nothing private is in the branch, and [push](docs/contributing/workflow.md#pushing-).
5. Describe the result in a [pull request](PULL_REQUEST.md).

## Testing 🧪

Prerequisites: GNU make, Docker, and [uv](https://docs.astral.sh/uv/); uv installs the pinned Python 3.12 and every tool from `uv.lock`.
Targets for a character, an environment, a project, or an inventory also need `WORKSPACE`, the folder that holds it (see [workspaces.md](docs/guides/workspaces.md)); `WORKSPACE=.` names the public dummies and the forest of the repository.
These commands are for changing Animonio itself; [commands.md](docs/commands.md) lists every other one, from `make up` to `make deploy`.

| Command | Purpose |
|---|---|
| `make install` | Create `.venv` from `uv.lock`, install the pinned Ansible collections into `build/ansible/` for lint, and install the pre-commit hook |
| `make format` | Apply ruff formatting and safe fixes |
| `make lint` | Run every linter; `STAGED=true` limits the file-based linters to the files staged for commit, as the pre-commit hook does |
| `make test` | Run the lint-rule, unit, and integration suites; the lint rules include the determinism check of the composition sources (see [composition.md](docs/reference/composition.md#determinism-check-)) |
| `make private-check WORDS=<file>` | Find the words of your own list in what a push would publish (see [workflow.md](docs/contributing/workflow.md#pushing-)) |
| `make schema` | Write the project file's JSON Schema to `schema/project.schema.json` after a change to `src/animonio/spec/models.py` (see [project-format.md](docs/reference/project-format.md)) |
| `make test-e2e`, `make test-mutation` | Run the end-to-end suite, which renders every example inside the `app` image from `make build` and compares it with its golden frames, and follows the [quick start](docs/guides/start/quick-start.md), and mutation testing, both required in CI (see [render.md](docs/reference/render.md)) |
| `make test-golden-update` | Render every example and replace its golden frames after an intended visual change (see [testing.md](docs/contributing/testing.md#golden-frames-)) |
| `make test-speech` | Run `animonio speak` and `animonio captions` against a real speaches container serving Kokoro-82M and faster-whisper, required in CI (see [speech.md](docs/reference/speech.md) and [captions.md](docs/reference/captions.md)) |
| `make build`, `make test-image`, `make image-scan` | Build the `app` and `controller` images, check their tools, run `animonio lipsync` on a reference take, `animonio compose` on a small project, the renderer contract tests, `animonio mix`, and `animonio verify` inside the `app` image, and scan them, all required in CI (see [lipsync.md](docs/reference/lipsync.md), [composition.md](docs/reference/composition.md), [video.md](docs/reference/video.md), [mix.md](docs/reference/mix.md), and [verify.md](docs/reference/verify.md)) |
| `make update-images` | Move every pinned container image to its newest stable version; `DRY_RUN=true` only lists them (see [image-updates.md](docs/contributing/image-updates.md)) |
| `make test-deploy` | Deploy over SSH into disposable Debian and Ubuntu servers, including the full stack on Debian 13, deploy `inventories/local` twice into a fresh `controller` container, render an example on both, and check the result, required in CI |

A change MUST pass `make lint`, `make test`, `make test-e2e`, and `make test-mutation` before it lands on `main`, plus `make test-speech` when it touches `src/animonio/stages/speech/`, `src/animonio/stages/captions/`, or the speech image, and `make build test-image image-scan` when it touches the `Dockerfile`, dependencies, `src/animonio/stages/lipsync/`, `src/animonio/stages/compose/`, `src/animonio/stages/render/`, `src/animonio/stages/audio/`, or `src/animonio/stages/qa/`.
The suites, their rules, and the CI jobs are described in [testing.md](docs/contributing/testing.md).

## Guides 📖

- [Workflow](docs/contributing/workflow.md): branches, commits, pushing, and pull requests.
- [Pull requests](PULL_REQUEST.md): the title, the description with its template, and the test results.
- [Documentation](docs/contributing/documentation.md): comments, RFC 2119 keywords, links, and writing style.
- [Testing](docs/contributing/testing.md): test suites, coverage and mutation gates, and CI.
- [Conventions](docs/contributing/conventions.md): root layout, file and directory names, and text file rules.
- [Working with AI agents](docs/contributing/agents/README.md): agent guidelines, skills cheatsheet, and the permission policy.

## Repository Files 📋

- [AGENTS.md](AGENTS.md)
- [LICENSE](LICENSE)
