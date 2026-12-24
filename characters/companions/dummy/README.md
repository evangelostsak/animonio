# Dummy Dog 🐕

The dummy dog is a wooden toy with ball joints, a block muzzle, and a simple face.
It stands in for real four-legged companions in the tests, golden frames, and examples of this repository, because it has no breed, resembles no real animal, and can be public.

| File | Content |
|---|---|
| `character.yml` | Its skeleton, expressions, sounds, and voice, in the [3D character format](../../../docs/reference/character-format.md#3d-characters-) |
| `model/build.py` | The script that makes the model in Blender |
| `model/character.glb` | The model that the script writes |
| `model/outfits.json` | The outfits `light`, `dark`, and `blanket` |
| `sounds/build.py` | The script that synthesises its sounds |
| `sounds/bark.wav`, `sounds/whine.wav`, `sounds/howl.wav` | The sounds that the script writes |
| `v1/` | The frozen version that [forest-companions](../../../examples/forest-companions/project.yml) and the tests use |

A project names it as `companions/dummy@v1`.

## License 📄

Everything in this folder is under [CC0 1.0](../../../assets/licenses/cc0-1.0.txt) (`CC0-1.0`): copy it, change it, and use it in any video, without asking and without naming anyone.
Only the script `model/build.py` is under the [GPL](../../../assets/licenses/gpl-3.0.txt) (`GPL-3.0-or-later`), because it uses Blender's Python interface; the model that it writes is not.

## Build 🛠️

The first script runs in Blender's Python package, which its command fetches on its first run, and the second one needs only Python:

```text
make character-build WORKSPACE=. CHARACTER=companions/dummy
uv run python characters/companions/dummy/sounds/build.py characters/companions/dummy/sounds
```

Change the scripts and never the GLB or a sound, and commit both together.
The same script writes the same files byte for byte.

## Dummy and Real Companion 🎭

Every four-legged companion has the same 28 bones, 26 shape keys, and two empties, so an action or a face made for one works on the others.
[character-format.md](../../../docs/reference/character-format.md#four-legs) lists them, and [Modelling a Companion](../../../docs/guides/modelling-companions.md) shows how to model one.

The dummy differs from a real companion in these points:

- It is built from rigid wooden parts whose ball joints cover the gaps, and only its blanket bends.
- Its paint and its blanket only prove that two dogs can be told apart and that outfits can be switched.
- Its sounds are made by a formula and recorded from no animal.

## Groups and Outfits 🎨

Every object names its group in the extra property `group`, which Three.js reads as `userData.group`.

| Group | Content | `light` | `dark` | `blanket` |
|---|---|---|---|---|
| `body` | The whole wooden dog with its face | shown | shown | shown |
| `collar` | Collar with a metal ring | shown | shown | shown |
| `paint-light` | Light red paint on ears, back, and tail | shown | hidden | shown |
| `paint-dark` | Dark blue paint on the same places | hidden | shown | hidden |
| `blanket` | Blanket with a strap around the belly | hidden | hidden | shown |

The file shows every group at once in other programs; Animonio shows the groups of one outfit, `light` unless the project names another.
Both paints lie on the same surface, so an outfit MUST NOT show them together.

## Empties 🦴

`mouthGrip` follows the bone `head` and lies in the middle of the closed mouth.
A stick that is built along the grip's own `Z` lies across the mouth.

| Direction | Blender | glTF and Three.js |
|---|---|---|
| To the dog's left, along the stick | `+Z` | `+Y` |
| Up | `+Y` | `-Z` |
| Backwards | `+X` | `+X` |

`collarRing` follows the bone `neck` and lies in the middle of the metal ring, where a leash starts.

| Direction | Blender | glTF and Three.js |
|---|---|---|
| Up | `+Z` | `+Y` |
| Forwards | `+Y` | `-Z` |
| To the dog's right | `+X` | `+X` |
