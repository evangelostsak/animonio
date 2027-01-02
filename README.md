<h1 align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/logo/animonio-logo-dark.svg"><img src="assets/logo/animonio-logo.svg" alt="Animonio" width="260"></picture></h1>

<h3 align="center">Open-source studio for animated films, on your own computer</h3>

<div align="center">

Write what your characters say and do, and get a finished video with voices, lip sync, music, and captions.
You direct in plain text, and everything runs on your own machine.

[**Get started**](#get-started-) · [**Features**](#what-you-can-do-) · [**Examples**](examples/README.md) · [**Docs**](docs/README.md) · [**What is missing**](#what-is-missing-) · [**License**](#license-)

![A wooden dummy walks through a forest with two dogs, sits down, and one of the dogs says that it is hungry](assets/film/forest-companions.webp)

The whole of [forest-companions](examples/forest-companions/project.yml), without its sound.

</div>

## What You Can Do ✨

| | |
|---|---|
| **[Direct your cast](docs/reference/project-format.md#acts)** <br> Tell characters where to walk, whom to look at, and what to do while they speak. | **[Let them live](docs/guides/writing-situations.md)** <br> In the cold they rub their arms, when tired they drag their feet. They glance, blink, and react on their own. |
| **[Bring companions](docs/reference/project-format.md#following)** <br> Four-legged friends follow, trot, bark, wag, and can even talk. | **[Create characters](docs/reference/character-format.md)** <br> Model them in 3D, or draw them from a description, reference images, or a layered drawing. |
| **[Build places](docs/guides/building-environments.md)** <br> Put a ground, a light, and things into a place, and let the camera pan, zoom, and follow. | **[Invent movements](docs/guides/writing-actions.md)** <br> Write a shrug or a dance once, and everybody on two legs can play it, tall or small. |
| **[Give them voices](docs/reference/speech.md)** <br> A speech engine on your computer speaks the lines, or you record them yourself. Mouths move with the sounds. | **[Mix the sound](docs/reference/mix.md)** <br> Music makes room for voices. Footsteps, ambience, and effects land on their frame. |
| **[Get captions](docs/reference/captions.md)** <br> Every word is timed. Burn captions into the picture or take them as SRT and WebVTT. | **[Trust the result](docs/reference/verify.md)** <br> Every video is checked for loudness, silence, and length before you get it. |

## From Text to Film 🎬

A film is one text file.
This is the first scene of [speaking-dummy](examples/speaking-dummy/project.yml):

```yaml
scenes:
  - id: meadow
    background: meadow
    elements:
      - {type: character, character: dummy, x: 0.35}
      - {type: text, text: "The dummy", x: 0.72, y: 0.3, enter: rise}
    lines:
      - {id: meadow-1, speaker: dummy, text: "Hello, I am the dummy, and I am made of wood."}
      - {id: meadow-2, speaker: dummy, text: "I stand in for every character who stays at home.", hold: 0.4}
```

| speaking-dummy | forest-walk | own-moves |
|---|---|---|
| ![The dummy speaks on a meadow, with a caption](tests/e2e/golden/speaking_dummy/frame-3.png) | ![Two dummies meet on a forest path](tests/e2e/golden/forest_walk/frame-3.png) | ![A dummy in a purple coat shrugs in a room](tests/e2e/golden/own_moves/frame-4.png) |

Change one line, and Animonio speaks only that line again.
Whatever characters do on their own follows a seed, so a second render moves exactly like the first.

## Get Started 🚀

You need Linux with Docker, GNU make, and [uv](https://docs.astral.sh/uv/), a processor with 4 cores, 8 GB of memory, and 30 GB of free disk.
A graphics card is only needed to [draw characters from a description](docs/reference/character-format.md#generated-characters-).

`make up` starts one container that holds everything Animonio runs, with the same setup that a server would get.
It opens no port, and like Docker itself, it runs with [administrator rights](docs/deployment/local.md#how-it-runs-).

```bash
git clone https://github.com/evangelostsak/animonio.git ~/animonio
cd ~/animonio
uv run animonio workspace new ~/animonio-workspace
export WORKSPACE=~/animonio-workspace
make up
make render PROJECT=speaking-dummy
```

The first `make up` downloads images and voices, so it takes a while.
Your film is `~/animonio-workspace/videos/speaking-dummy.mp4`.

The [quick start](docs/guides/start/quick-start.md) also installs the tools, and [Problems](docs/guides/start/problems.md) helps when a step fails.
From here, [write your own film](docs/guides/writing-projects.md) or read the other [guides](docs/guides/README.md).
Everything that you make stays in your [workspace](docs/guides/workspaces.md), outside of this repository.

## What Is Missing 🚧

Animonio is young, and some things do not work yet:

- There is no graphical interface. You write text files and run commands.
- The examples and tests speak English only. Films in several languages are planned.
- It is built and tested on Debian and Ubuntu, not on macOS or Windows.

## Behind Animonio 👋

<img src="https://github.com/evangelostsak.png?size=192" alt="Evangelos Tsakoudis" width="96" hspace="16" align="left">

Hey, I'm [Evangelos Tsakoudis](https://evangelostsak.com/).
I'm a DevSecOps engineer, and I build Animonio so that one person with a story can make an animated film at home.
If something takes too many steps, tell me where.

[Website](https://evangelostsak.com/) · [LinkedIn](https://www.linkedin.com/in/evangelos-tsakoudis/) · [GitHub](https://github.com/evangelostsak)

<br clear="left">

## Contributing 🤝

Bug reports, ideas, and pull requests are welcome.
Open an issue first, then follow [CONTRIBUTING.md](CONTRIBUTING.md).

## License 📄

Animonio is open source under the [`AGPL-3.0-only`](LICENSE) license.
