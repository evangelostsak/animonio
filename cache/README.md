# Download Cache 📦

This directory holds the `animonio-cache` container that `make cache-up` starts on a workstation, so that `ANIMONIO_CACHE=true` sends the downloads of builds, `make up`, and the test suites through it.
[local.md](../docs/deployment/local.md#download-cache-) describes how to use it and what passes through it.

| File | Purpose |
|---|---|
| [compose.yml](compose.yml) | The Compose project `animonio-cache`: the nginx image that the `Makefile` pins by digest, on the default bridge without a published port, with its store in the Docker volume `animonio-cache` |
| [hosts.txt](hosts.txt) | The upstream host names the cache answers for, one per line and sorted; every consumer resolves them to the cache |
| [nginx.conf.template](nginx.conf.template) | The cache rules, rendered by the image's entrypoint with the size cap `make cache-up` passes |
| [certificates.sh](certificates.sh) | Creates the cache's CA on first start, a server certificate for every name in `hosts.txt` on every start, and the bundle of the image's system CAs plus the cache's CA that `make` copies to `build/cache/` |
| [controller.yml](controller.yml) | The override that `make up` adds to the root `compose.yml`, which puts the controller on the default bridge with the cached names and the bundle |

The cache stores only what a download pins or names by version: package files, image layers, image manifests named by their digest, model files, and release archives.
Package indexes, image manifests named by a tag, tokens, and refusals pass through unstored.
Registries, Hugging Face, and GitHub answer with a redirect to a signed CDN link; the cache rewrites it to `/.cdn/<host>/<path>` on itself and keys the entry by the hash in the path, or by the host and path when the path has no hash, so neither the link's expiry nor the CDN host changes the key.
nginx connects to the upstream anew for every request, so a connect or TLS handshake that fails or stalls for 10 seconds is tried once more before the client gets a `502` or `504`.

A new upstream needs its name in `hosts.txt` and in `controller.yml`, which [test_compose.py](../tests/lint/test_compose.py) keeps equal, and a rule in `nginx.conf.template` when its files should be stored.
[test_manifests.py](../tests/image/cache/test_manifests.py) runs these files with the pinned nginx image against a registry that hands out a manifest once and refuses it afterwards.
