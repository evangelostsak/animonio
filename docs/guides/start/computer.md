# Your Computer 🖥️

Animonio runs on Debian 13, Ubuntu 24.04, and Ubuntu 26.04 with an x86-64 processor.
A graphics card is not needed to make a film.

## Without a Graphics Card 🧮

| | At least | Better |
|---|---|---|
| Processor | 4 cores | 8 cores or more |
| Memory | 8 GB | 16 GB |
| Free disk | 30 GB | 60 GB |

- **Disk:** Animonio takes about 11 GB after the first film. Every update adds new images until you [delete the old ones](updates.md#free-the-disk-), and Docker keeps some files from building them.
- **Memory:** a render of the largest example takes up to 2.8 GB.
- **First start:** the first `make up` took 8 minutes with 16 cores, without the download of the base images. It takes longer on a slow connection.

### How Long a Film Takes

These are the examples on two sizes of computer, from the first word to the checked video:

| Example | Length | 4 cores, 8 GB | 16 cores, 16 GB |
|---|---|---|---|
| `narrated-explainer`, no characters | 15 s | 31 s | 23 s |
| `speaking-dummy`, one character | 10 s | 44 s | 27 s |
| `own-moves`, two characters | 6 s | 38 s | 21 s |
| `walking-dummies`, two characters | 11 s | 61 s | 31 s |
| `forest-walk`, two characters in a forest | 12 s | 94 s | 43 s |
| `forest-companions`, a character and two dogs in a forest | 21 s | 218 s | 80 s |

An older processor takes longer.
A second render of the same film is much faster, because only what changed is made again.

## With a Graphics Card 🎮

A card is needed to [draw characters from a description](../../reference/character-format.md#generated-characters-) and for the other [image workflows](../../../workflows/README.md); it does not make a render faster.
It has to be an NVIDIA card, and [local.md](../../deployment/local.md#gpu-) says how to set it up.

| | At least |
|---|---|
| Graphics memory | 8 GB, almost all of it free |
| Memory | 16 GB |
| Free disk | 100 GB |

- **Disk:** Animonio takes about 58 GB, because the drawing tools and their models are large. The first `make up GPU=true` downloads 18 GB.
- **Memory:** the whole stack takes up to 6.4 GB while it draws.
- **Graphics memory:** drawing takes up to 7.9 GB.

| What is drawn | Time |
|---|---|
| The first picture with 1024x1024 pixels, with loading the model | 15 s |
| Two candidates for a character, 512x768 | 4 s |
| Every layer of that character, with one pose | 44 s |

## How This Was Measured 📏

Everything was measured in December 2026 and January 2027 on a laptop with a Ryzen 9 8940HX, 32 GB of memory, and a GeForce RTX 5070 Laptop with 8 GB.
For the table of films, Docker limited the render and the speech engine to the cores and the memory that the table names, each of them on its own.
