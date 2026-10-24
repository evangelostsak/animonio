# External Tests 🌐

External tests verify state held by live third-party systems, such as the GitHub API confirming that the commit of every pinned action and Ansible collection matches its tag, or the registry and the release notes of every pinned container image, and run with `make test-external`.
They also build the public dummies with `make character-build` and the public forest with `make environment-build` in a temporary copy and compare each model byte for byte with the committed one, which downloads Blender's Python package, about 430 MB, from PyPI on its first run.
They stay out of `make test` so the default run needs no network.
See [testing.md](../../docs/contributing/testing.md) for the rules.
