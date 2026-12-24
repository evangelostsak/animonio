# Dummy 🪵

The dummy is a wooden artist's mannequin with ball joints and a simple face.
It stands in for real 3D characters in the tests, golden frames, and examples of this repository, because it is nobody and can be public.

| File | Content |
|---|---|
| `character.yml` | Its expressions, hand shapes, things to hold, and voice, in the [3D character format](../../docs/reference/character-format.md#3d-characters-) |
| `model/build.py` | The script that makes the model in Blender |
| `model/character.glb` | The model that the script writes |
| `model/outfits.json` | The outfits `plain` and `winter`, the watch, and the hat |
| `model/props.py` | The script that makes the things to hold in Blender |
| `model/props/flag.glb` | The flag that this script writes |
| `v2/` | The frozen version that the [examples](../../examples/README.md) and the tests use |

## License 📄

Everything in this folder is under [CC0 1.0](../../assets/licenses/cc0-1.0.txt) (`CC0-1.0`): copy it, change it, and use it in any video, without asking and without naming anyone.
Only the scripts `model/build.py` and `model/props.py` are under the [GPL](../../assets/licenses/gpl-3.0.txt) (`GPL-3.0-or-later`), because they use Blender's Python interface; the models that they write are not.

## Build 🛠️

Both scripts run in Blender's Python package, which this command fetches on its first run:

```text
make character-build WORKSPACE=. CHARACTER=dummy
```

Change the script and never the GLB, and commit both together.
The same script writes the same file byte for byte.

## Dummy and Real Character 🎭

The dummy has the same 33 bones and 25 shape keys as every other 3D character, with the same names, axes, and rest pose, so an action or a face made for one works on the other.
[character-format.md](../../docs/reference/character-format.md#bones) lists them, and [Modelling a Character](../../docs/guides/modelling-characters.md) shows how to model one.

It differs in these points:

- It is built from rigid wooden parts whose ball joints cover the gaps, and only its clothes bend.
- It has no hair, and nothing of its face, body, or clothes comes from a real character.
- Its clothes, watch, hat, and flag only show how outfits, accessories, and things to hold work.

## Groups and Outfits 🧥

Every object names its group in the extra property `group`, which Three.js reads as `userData.group`.

| Group | Content | `plain` | `winter` |
|---|---|---|---|
| `body` | Head, face, neck, and torso | shown | shown |
| `arms` | Both arms with shoulders and elbows | shown | hidden |
| `hands` | Both hands with wrists | shown | shown |
| `legs` | Both legs with feet | shown | shown |
| `shorts` | Shorts | shown | shown |
| `watch` | Watch on the left wrist, which it always wears | shown | covered |
| `shirt` | Shirt without sleeves | shown | hidden |
| `coat` | Short coat with long sleeves | hidden | shown |
| `hat` | Hat with a brim, an accessory | hidden | shown |

The file shows every group at once in other programs; Animonio shows the groups of one outfit, `plain` unless the project names another.
The sleeves of the coat replace the arms and cover the watch.
The hat belongs to `winter`, and a project can put it on with `plain` too.

## Grips ✊

The empties `leftGrip` and `rightGrip` follow the bones `leftHand` and `rightHand`.
Each one lies outside the palm, where the middle of a held stick with a radius of 9.5 mm would be.

| Direction | Blender | glTF and Three.js |
|---|---|---|
| Along the stick, to the side of the thumb | `+Z` | `+Y` |
| Out of the palm | `+Y` | `-Z` |
| Left hand: towards the wrist | `+X` | `+X` |
| Right hand: towards the fingers | `+X` | `+X` |

A stick therefore stands upright when the upper arm hangs down and the forearm points forward.
The `X` axis differs because both grips are right-handed; a prop that is not the same on both sides MUST be checked in each hand.
