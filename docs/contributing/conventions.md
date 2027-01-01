# Repository Conventions 📐

Every file and directory in the repository follows the rules on this page.
[test_conventions.py](../../tests/lint/test_conventions.py) enforces them in `make test-lint`, so a change that breaks a rule fails CI.
A change to a rule MUST update this page and the test together.

## Root Layout 🗂️

The repository root MUST contain only the entries below.
An entry marked as reserved MAY be added by the change that needs it; any other new root entry MUST first be added to this table.

| Entry | Purpose | Status |
|---|---|---|
| `.claude/` | Agent permission policy (`settings.json` only) | present |
| `.dockerignore` | Build context allowlist for the `Dockerfile` | present |
| `.editorconfig` | Editor settings for every file kind | present |
| `.env.example` | Documented variables of the root `compose.yml` | present |
| `.gitattributes` | Line ending normalisation | present |
| `.github/` | GitHub Actions workflows, and the forms for new issues in `ISSUE_TEMPLATE/` | present |
| `.gitignore` | Ignored files | present |
| `.pre-commit-config.yaml` | Pre-commit hook running `make lint STAGED=true` on the staged files | present |
| `.yamllint.yml` | yamllint configuration | present |
| `AGENTS.md` | Agent instructions | present |
| `CONTRIBUTING.md` | Contributor hub | present |
| `Dockerfile` | `app` and `controller` images | present |
| `LICENSE` | The unchanged text of the `AGPL-3.0-only` license, which [license.md](../license.md) explains | present |
| `Makefile` | The only entry point for every task | present |
| `PULL_REQUEST.md` | How a pull request is titled, described, opened, and changed | present |
| `README.md` | Project overview | present |
| `SECURITY.md` | How to report a security hole in private, and which versions get fixes | present |
| `THIRD_PARTY.md` | Origins and licenses of reused code | present |
| `ansible.cfg` | Ansible configuration for the controller | present |
| `assets/` | Backgrounds, fonts, music, character parts, `logo/` with the logo for light and dark pages, `film/` with the film of the README, `licenses/` with the texts of the licenses that parts of the repository have instead of `LICENSE`, and `SOURCE.md` with the origin of every sound, picture, font, and model in the repository, which `make test-lint` checks | present |
| `cache/` | The `animonio-cache` container that `make cache-up` starts: its Compose file, nginx template, certificate script, cached host names, and the override that `make up` adds for the controller, with a `README.md` | present |
| `characters/` | The public dummies, one directory each: the definition, the source of a 3D model, and the frozen versions, with the four-legged one under `characters/companions/` | present |
| `compose.yml` | Local `controller` container started by `make up` | present |
| `compose-gpu.yml` | Passes the workstation's NVIDIA GPUs into the `controller` for `make up GPU=true` | present |
| `docs/` | Documentation | present |
| `environments/` | The public environments of scenes, one directory each: the definition, the source of its models, its pictures and clips, and the frozen versions | present |
| `examples/` | An example of everything that a user makes and that has no folder of its own here: projects with their assets, an action, a small movement, a situation, an engines file, and an inventory | present |
| `inventories/` | The Ansible inventory of the local stack, and the schema of every inventory | present |
| `package.json` | The HyperFrames CLI that the `app` image renders with, pinned to one release | present |
| `package-lock.json` | Locked Node.js dependencies of `package.json`, which the `app` image installs with `npm ci` | present |
| `playbooks/` | Ansible playbooks; `site.yml` deploys every role, which it finds through `roles_path` in `ansible.cfg`, and `workspace.yml` copies folders of a workspace to the servers | present |
| `pyproject.toml` | Python project and tool configuration | present |
| `requirements.yml` | Ansible collections installed into the controller image, each with its dependencies from its GitHub repository at the commit of a stable release, so no build needs Ansible Galaxy | present |
| `roles/` | Ansible roles, one directory per service with a `README.md` and `meta/argument_specs.yml` | present |
| `schema/` | Generated JSON Schema and OpenAPI documents | present |
| `scripts/` | Shell scripts that `make` targets run on the workstation, one directory per area with a `README.md` | present |
| `src/` | Python sources | present |
| `tests/` | Test suites | present |
| `uv.lock` | Locked dependencies | present |
| `website/` | What the [documentation website](documentation.md#website-) has of its own: the menu, the colours, and the parts that differ from the theme; its pages come from `docs/` | present |
| `workflows/` | ComfyUI workflows in API format, each next to the declaration of its inputs and outputs, with a `README.md` | present |
| `workspace.yml` | Makes the repository a [workspace](../guides/workspaces.md) of its own, so that `WORKSPACE=.` names the public dummies and the forest | present |
| `CHANGELOG.md` | Release notes | reserved |

## Names 🏷️

| Kind | Rule | Example |
|---|---|---|
| Directory | lowercase kebab-case | `docs/contributing/agents/` |
| Python package directory under `src/` or `tests/` | lowercase snake_case | `src/animonio/`, `tests/unit/` |
| Python module | lowercase snake_case, `.py` | `voice_first.py` |
| Test module | `test_<module>.py` | `test_cli.py` |
| Markdown file | lowercase kebab-case, `.md`; `README.md` in any directory | `image-updates.md` |
| YAML file | lowercase kebab-case, `.yml` | `ci.yml` |
| Shell script | lowercase kebab-case, `.sh` | `entry-point.sh` |
| Other files | lowercase kebab-case with a lowercase extension | `project.schema.json` |

Exceptions, because tools or conventions fix the name: the uppercase root files in [Root Layout](#root-layout-), `assets/SOURCE.md`, `README.md`, `Makefile`, `Dockerfile`, `LICENSE`, `.pre-commit-config.yaml`, `py.typed`, `conftest.py`, the dunder modules `__init__.py` and `__main__.py`, `.github/ISSUE_TEMPLATE/`, and Ansible's `group_vars/` and `host_vars/` directories and `meta/argument_specs.yml` files.

## Directories 📁

- A directory MUST NOT hold more than 12 direct entries; split it into focused subdirectories instead. The repository root is exempt.
- `characters/` and `environments/` MUST hold only the public dummies and the forest, and every other character or environment belongs in a [workspace](../guides/workspaces.md).
- Git MUST NOT track a file that a `.gitignore` ignores, so nothing private reaches GitHub through `git add --force`.
- Every directory under `docs/` MUST contain a `README.md` that states its scope and links its pages.
- `tests/` holds exactly the suites `deploy`, `e2e`, `external`, `image`, `integration`, `lint`, `performance`, `speech`, and `unit`, plus `__init__.py`, `conftest.py`, and the shared helper module `repository.py`.
- Every test suite directory MUST contain `__init__.py` and a `README.md`.

## Licenses 📄

[test_origins.py](../../tests/lint/test_origins.py) checks these rules, and [license.md](../license.md) explains the licenses.

- `LICENSE` and the files under `assets/licenses/` MUST stay the unchanged official texts.
- Every place that names Animonio's license MUST name it as `AGPL-3.0-only`: the package files, the image label, the roles, and the pages.
- A script that imports `bpy` MUST start with `# SPDX-License-Identifier: GPL-3.0-or-later`.
- Every public character and environment and `examples/` MUST have a `README.md` that puts them under `CC0-1.0`.

## Tests Mirror Sources 🪞

- Every module `src/animonio/<path>/<name>.py` MUST have its unit tests in `tests/unit/<path>/test_<name>.py`; `__init__.py` and `__main__.py` are tested through the module that uses them.
- Every unit test module MUST mirror an existing source module; orphaned tests are not allowed.

## Makefile 🛠️

- Target names MUST be lowercase kebab-case, declared `.PHONY`, and carry a description after `##` on the target line, which `make help` prints.
- A target that needs input MUST call `$(call require_var,NAME)` first, so a missing value stops the run with `NAME is required: run 'make <target> NAME=<value>'`.
- Variables MUST NOT get conditional defaults with `?=`; a value is either fixed in the `Makefile` or supplied by the caller.

## Text Files ✍️

[.editorconfig](../../.editorconfig) configures editors to follow these rules:

- Text files MUST be UTF-8 with LF line endings.
- A non-empty text file MUST end with exactly one newline.
- Lines MUST NOT end with whitespace.
- Indentation MUST use spaces (4 for Python, 2 for everything else); only the `Makefile` uses tabs.
- A Markdown file MUST start with its only level-one heading.
