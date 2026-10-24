# End-to-End Tests 🎬

End-to-end tests verify complete user flows from a clean state and run with `make test-e2e`:

- the wheel is built and installed into a fresh environment with the locked dependencies, and its CLI runs;
- every project under `examples/`, such as the one that stars the 3D dummy, is rendered with `animonio render` from an empty work directory and with only the frozen versions of `characters/dummy/`, `characters/companions/dummy/`, and `environments/forest/` inside the `app` image, against a speaches container on a private Docker network that serves Kokoro-82M and faster-whisper, and must pass verification;
- the five sampled frames of every example must match its golden PNGs in `golden/<example>/`, named in snake_case like every folder under `tests/` (`golden/narrated_explainer/`), at an SSIM of 0.98 or more, and `make test-golden-update` replaces them after an intended visual change;
- the narrated explainer is then rendered again without network to prove that nothing is spoken or rendered twice, with music added to prove that only the mix, the mux, and the verification run again, with `--from mux`, with verification thresholds it cannot meet, and with a changed line that cannot be spoken;
- the forest walk is rendered again without network after a change to its ambience and to one of its sound effects, which must run only the mix, the mux, and the verification again;
- the first block of the [quick start](../../docs/guides/start/quick-start.md) installs every tool on each supported system, and the second one makes the film from a copy of the working tree, through `make up` and `make render`.

They need the `app` image from `make build` and Docker; speech models download into the volume `animonio-test-speech-models`, which `make test-speech` shares.
See [testing.md](../../docs/contributing/testing.md#golden-frames-) for the rules.
