# Security 🔒

## Report a Hole in Private 📮

Please do not open an issue for a security hole, because everybody can read it before there is a fix.

1. Open the [advisories](https://github.com/evangelostsak/animonio/security/advisories) of this repository.
2. Select **Report a vulnerability**. Only you and the maintainer see what you write there.
3. Say which commit you use, what somebody could do with the hole, and which steps show it.

Leave out real passwords, private pictures, and recordings; made-up ones show the same.
The maintainer answers in the report, and you decide whether the published advisory names you.

## Which Versions Get Fixes 🩹

Only the newest state of `main` gets fixes, so [update](docs/guides/start/updates.md#update-animonio-) to get them.

## What Is Known 📌

`make up` starts a [privileged container](docs/deployment/local.md#how-it-runs-), and what runs in it can reach your whole computer.
That is how the local stack works, and no hole by itself.
A way for a project file, a character, or somebody on the network to get into that container is one.
