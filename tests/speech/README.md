# Speech Tests 🎙️

Speech tests run `animonio speak`, `animonio timeline`, and `animonio captions` against a real speaches container serving Kokoro-82M and faster-whisper `tiny.en`, and run with `make test-speech`.
They start the speaches image pinned in [vars/main.yml](../../roles/animonio/vars/main.yml), download both models into the Docker volume `animonio-test-speech-models` so later runs reuse them, and remove the container afterwards.
They stay out of `make test` because they need Docker and, on the first run, about 430 MB of model downloads.
See [testing.md](../../docs/contributing/testing.md) for the rules.
