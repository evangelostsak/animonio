# Testing 🧪

Every change MUST pass the same checks locally and in CI before it lands on `main`.
The `Makefile` is the only entry point; run `make help` for the full list of targets.

## Suites 🗂️

| Suite | Directory | Command | In `make test` | In CI |
|---|---|---|---|---|
| Lint rules | `tests/lint/`, including the determinism check of the composition sources | `make test-lint` | yes | every pull request |
| Unit | `tests/unit/` | `make test-unit` | yes | every pull request |
| Integration | `tests/integration/` | `make test-integration` | yes | every pull request |
| End-to-end | `tests/e2e/`: the wheel in a fresh environment, and `animonio render` of every example inside the `app` image from `make build` against a speaches container on a private Docker network, compared with its [golden frames](#golden-frames-), then cached, music-only, forced, failed-verification, and failed-stage renders of the narrated explainer, renders of the forest walk with another ambience or sound effect alone, and one of the speaking dummy with recordings, of which one says other words, and both blocks of the [quick start](../guides/start/quick-start.md) as they stand on the page | `make test-e2e` | no | every pull request |
| Mutation | `tests/unit/` against `src/animonio/` | `make test-mutation` | no | every pull request |
| Speech | `tests/speech/` against a real speaches container serving Kokoro-82M and faster-whisper | `make test-speech` | no | every pull request |
| Image | `tests/image/` against the images from `make build` and `make build-comfyui`, including `animonio lipsync` on a reference take, `animonio compose` on the unit tests' studio project, the renderer contract tests with HyperFrames and no network, video clips whose every frame has a known colour through `animonio validate`, `animonio compose`, and HyperFrames, `animonio mix` with FFmpeg on generated takes, music, ambiences, footsteps, and sound effects, recordings in several formats through `animonio speak` and that mix, `animonio verify` and `animonio sheet` on a rendered, mixed, and muxed video, the animonio role's model downloads and checksum check, `animonio generate` running BiRefNet on the CPU variant of ComfyUI on an internal network, the rules of the [download cache](../deployment/local.md#download-cache-) for image manifests against a registry that refuses a second request, and `animonio character describe` and `accept` through Qwen3 4B on the pinned Ollama image, from a model store that the role's tasks lay out | `make test-image` | no | every pull request |
| Deploy | `tests/deploy/` against disposable Debian and Ubuntu servers and a fresh `controller` container, using both images from `make build`, including a render of the narrated explainer on the Debian 13 server and with `make render` in the `controller`, and a render of a project, characters, and an environment that the targets of a [workspace](../deployment/workspace.md) copy to the server | `make test-deploy` | no | every pull request |
| External | `tests/external/`, which checks the pinned actions, collections, and container images against GitHub and their registries, and builds the public 3D dummies and the models of the public forest with Blender's Python package and compares them with the committed ones | `make test-external` | no | weekly and on demand |
| Performance | `tests/performance/` | `make test-performance` | no | on demand |

`make lint` runs ruff, mypy (strict), shellcheck, hadolint, yamllint, ansible-lint, PyMarkdown, and actionlint; every CI run executes it.
The pre-commit hook that `make install` installs runs `make lint STAGED=true` before every commit: ruff, shellcheck, hadolint, yamllint, ansible-lint, PyMarkdown, and actionlint then check only the staged files, while mypy and the playbook syntax check still cover `src/`, `tests/`, the playbook, and its roles, because types and roles span files.
`make image-scan` runs Trivy against the `app`, `controller`, and CPU `comfyui` images and fails on any critical vulnerability that has a fix.
`make test-image` keeps BiRefNet in the Docker volume `animonio-test-comfyui-models` and Qwen3 4B, about 2.5 GB, in `animonio-test-llm-models`, so later runs check their SHA-256 instead of downloading them again; `docker volume rm animonio-test-comfyui-models animonio-test-llm-models` frees the space.
The GPU path of the generation service, FLUX.2 [klein] 4B on CUDA, runs only where Docker hands out an NVIDIA GPU, so `make test-deploy` covers it on such a host and skips it elsewhere; there it also generates, picks, makes, makes one mouth again, and freezes a character.
The unit tests of generated characters stand a painter in for ComfyUI that draws a simple character, applies every edit instruction with a deliberate shift, and removes a white background, so alignment, regions, and layers are checked without a GPU.
The tests of 3D characters use the committed `characters/dummy/` and, for four legs, `characters/companions/dummy/`; `make test-image` draws the contact sheets of both and compares every face, mouth shape, and joint on them, and it draws the first in the scenes of a video in the browser of the `app` image and checks its tones, its outline, its shadow, that it runs across the picture behind a nearer one, and that its frames are the same whatever the seek order or number of workers.
`make test-image` also builds a small environment of plain colours and follows them through a scene: that a wide shot shows a walking character from the hair to the feet, things keep their place, near ones pass faster, things cover characters and the other way round, text and captions stand still, shadows have one tone and do not flicker, the light falls from its side, and the frames are the same whatever the seek order or number of workers.
The unit tests of actions play every action of the library on five made-up bodies from 40 % to twice the height of a child, with long and with short legs, and follow the points of both soles from frame to frame; `make test-image` draws the sheet of an action in the browser and checks that the browser puts the bones where the unit tests expect them.
They do the same with the four paws of made-up animals of several sizes and proportions, in every action for four legs and on ways with bends and changes of gait.
The unit tests of companions let two of them follow somebody through a small scene and check that nobody touches anybody, nobody is left behind, and the same seed gives the same ways; `make test-e2e` renders the forest companions with a barking, a whining, and a speaking one.
`make test-e2e` reads the commands of the quick start from its page: it runs the first block in a fresh container of every supported system, and the second one on the host with a new home folder, against a copy of the working tree in place of GitHub and under the Compose project `animonio-quick-start-test`, so it starts a privileged container like `make up` and removes it afterwards.
`make test-integration` computes the sounds of the public companion again and compares them byte for byte with the committed ones.
The unit tests of lively characters check every situation and every small movement of the library against the limits of the bones, let a character stand for five minutes and look for a loop in what it does, and check that nothing it does on its own goes against an act; `make test-image` draws two characters in changing situations, and their frames are the same whatever the seek order or number of workers.

On a workstation, `make cache-up` and `ANIMONIO_CACHE=true` send the downloads of `make build`, `make build-comfyui`, `make test-image`, `make test-e2e`, `make test-golden-update`, `make test-speech`, and `make test-deploy` through the `animonio-cache` container (see [local.md](../deployment/local.md#download-cache-)).
The image layers and pinned manifests, apt, Python, and npm packages, model files, and release archives that the first run fetched then come from the workstation's disk, while every pin is still checked; `docker logs animonio-cache` shows each download as a `HIT` or as a `MISS` fetched from upstream.
The suites start their containers and the deploy servers with the cache's host names and CA when the switch is on, and with neither when it is off, as in CI, where every run starts on fresh runners and the cache would gain nothing.
The hermetic suites never use it.

## Running Tests 🏃

```bash
make install                                   # create .venv, install the Ansible collections and the pre-commit hook
make lint                                      # every linter
make test                                      # lint rules, unit, and integration suites
make test-unit ANIMONIO_TEST_PATTERN=test_cli.py  # one file or glob
```

Each suite writes a JUnit report to `build/test-reports/<suite>.xml`, and `make test-unit` also writes `build/test-reports/coverage.xml`.

## Rules 📋

- Tests MUST be `unittest.TestCase` classes; `pytest` collects them and nothing else.
- Each test method MUST verify one behaviour and be named after it (for example `test_abbreviated_option_is_rejected`).
- Tests MUST verify behaviour. A test that only asserts that a file contains a string is forbidden; repository rules in `tests/lint/` check structure and invariants instead.
- `make test-unit` MUST keep line and branch coverage of `src/animonio/` at 100 %. Coverage exclusions such as `# pragma: no cover` MUST NOT be used without an exception comment naming why the line cannot be reached.
- `make test-mutation` MUST end with no surviving mutant. A survivor means a test executes the code without checking its result; strengthen the test, never the threshold.
- `# pragma: no mutate` MAY mark a line only when its surviving mutants are provably equivalent (an encoding name that differs only in case or falls back to the UTF-8 locale default, or `None` replacing a `False` the library only tests for truth), and a test MUST still prove that line's behaviour. File I/O goes through `animonio.textfile` so the encoding exception lives in one place.
- Inputs with a large space (arguments, file contents, numbers) SHOULD be covered with Hypothesis property tests in addition to named examples.
- Warnings are errors: any warning raised during a test fails it.
- Unit tests MUST NOT touch the network or external programs; integration tests use real programs; external tests are the only ones that contact third-party services, and they MUST stay out of `make test`.
- After every change to a test file, run that test before anything else (see [testing.md](../agents/action/testing.md)).

## Golden Frames 🖼️

Golden frames catch visual regressions that unit tests cannot see.
For every example, a folder in [tests/e2e/golden/](../../tests/e2e/golden/) named after it in snake_case holds `frame-1.png` to `frame-5.png`, the five frames from the first to the last that the determinism check of [animonio verify](../reference/verify.md#checks-) captures losslessly from the composition, in time order.

- `make test-e2e` renders every example and compares each frame with its golden PNG through FFmpeg's `ssim` filter inside the `app` image; a frame passes at an SSIM of 0.98 or more, which tolerates antialiasing and small timing shifts but not a moved, missing, or restyled element.
- An example without golden frames, or with a different number of them, fails and names the folder to update.
- After an intended visual change, `make test-golden-update` renders every example again, replaces its golden frames, and leaves the new PNGs for review and commit; it needs the `app` image from `make build`.
- Renders are deterministic, so two renders on one host give byte-identical frames.

## Continuous Integration 🤖

[ci.yml](../../.github/workflows/ci.yml) runs on every pull request and every push to `main`, and a newer push to the same branch cancels the run it supersedes:

| Job | Runs | Needs |
|---|---|---|
| Lint | `make lint` | none |
| Test | `make test`, uploads `build/test-reports/` | none |
| End-to-end | `make build`, `make test-e2e`, uploads `build/test-reports/` | Lint, Test |
| Mutation | `make test-mutation` | Test |
| Speech | `make test-speech`, uploads `build/test-reports/` | Lint |
| Images | `make build`, `make build-comfyui`, `make test-image`, `make image-scan`, uploads `build/test-reports/` | Lint |
| Deploy | `make build`, `make test-deploy`, uploads `build/test-reports/` | Lint |
| CI passed | fails unless every job above succeeded | all jobs |

Every job that writes `build/test-reports/` uploads it as an artifact, even when the job fails.
`CI passed` is the single status check that shows whether a pull request is safe to merge, so `main` takes a change only through a pull request on which it succeeded, and only the maintainer merges.
The checks of a pull request by an outside contributor wait until the maintainer has looked at the change and selects **Approve workflows to run**.
No workflow uses a secret of the repository or a trigger that would hand one to the code of a fork, which `make test-lint` checks.
[external.yml](../../.github/workflows/external.yml) runs `make test-external` every Monday and on demand, and uploads `build/test-reports/`.
[image-updates.yml](../../.github/workflows/image-updates.yml) proposes newer container images every Tuesday and on demand (see [image-updates.md](image-updates.md)).
