# Image Updates 🔄

Every container image is pinned by its tag and digest, so nothing changes until a pin does.
`make update-images` moves the pins of the Dockerfiles, the `Makefile`, the roles, and the tests to newer images, and a weekly workflow opens a pull request for each of them.

## Command ⌨️

| Command | Effect |
|---|---|
| `make update-images DRY_RUN=true` | List every image with its pinned and its proposed version, and change no file |
| `make update-images` | Write the proposed versions into the files, for you to review and commit |
| `make update-images PULL_REQUESTS=true` | Push a branch and open or update a pull request for every proposal, from a clean checkout of `main` |

The command asks Docker Hub and `ghcr.io` without an account and needs no GitHub Actions; only `PULL_REQUESTS=true` needs a `gh` that is logged in.
Agents MUST NOT run it with `PULL_REQUESTS=true`, because that pushes.

A line of the output names the image, its pinned tag, what is proposed, and the rule next to its pin:

```text
debian:trixie-slim: newer build sha256:8fc23199a669
nginx:1.30.7-trixie: 1.30.8-trixie; stays below 1.31: nginx gives its stable releases even minor versions
ghcr.io/astral-sh/uv:0.13.5: 0.14.0
```

- A proposal is the newest stable version with the same variant, such as `-trixie-slim`, and as many numbers as the pinned tag.
- A tag without a version, such as `trixie-slim`, keeps its name and gets its newest digest.
- A version is proposed once it is seven days old. Docker Hub tells when a tag was last pushed; `ghcr.io` does not, so there the age counts from the build of the image.
- An image that several files pin changes in all of them.
- When a registry does not answer after three attempts, the image keeps its pin, the others are still updated, and the command fails at the end.

After an update, run the suites that [testing.md](testing.md) lists for what the image does, such as `make build test-image image-scan` for a base image.

## Holding Back a Pin ✋

A comment right above the pin, or above the line that opens its value, says what the updater may do and why.
Every run prints it.

| Comment | Effect |
|---|---|
| `# Exception: image stays below 27, because <reason>.` | Only versions below 27 are proposed; the limit can have more numbers, such as `1.31` |
| `# Exception: image stays as it is, because <reason>.` | Nothing is proposed |
| `# Exception: image may be a prerelease, because <reason>.` | Alpha, beta, and release candidates are proposed too, and the stable version once it is out |

When several files pin the same tag, a rule next to one of the pins holds for all.
`make test-lint` fails on a rule that it cannot read.

## Adding an Image ➕

Write the image as `name:tag@sha256:<digest>` in one string, and add the address of its release notes to `NOTES` in [pulls.py](../../src/animonio/maintenance/images/pulls.py).
`make test-lint` fails when the updater misses an image, when an image has no digest or no release notes, and when the same tag has two digests.
`make test-external` checks that the registry and the release notes of every pinned image answer.

## Workflow 🤖

[image-updates.yml](../../.github/workflows/image-updates.yml) runs `make update-images PULL_REQUESTS=true` every Tuesday and on demand.

- Each image gets its own branch `chore/update-<image>-<pinned tag>` and one pull request with both versions, their digests, the release notes, and a mark on a new major version.
- A newer version replaces the commit on that branch and updates the open pull request.
- A branch that holds a commit of anyone else, such as a fix for the new version, is left alone from then on.
- A pull request that you close without merging comes back the next week, so hold the pin back instead.
- Only the maintainer merges these pull requests, by hand. The workflow never merges and never turns on auto-merge, and `make test-lint` fails when a workflow or the updater mentions merging.
- GitHub holds back the checks of a pull request that a workflow opened until a maintainer selects **Approve workflows to run** on it; after that the same checks run as on every other one.

Two settings of the repository on GitHub control it:

- Under **Settings > Actions > General**, **Allow GitHub Actions to create and approve pull requests** MUST be on, or the workflow pushes its branches and then fails.
- The repository variable `IMAGE_UPDATES` with the value `off` turns the workflow off.
