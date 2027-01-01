# Modelling a Companion 🐾

A companion is a 3D character on four legs, such as a dog.
It is modelled like a [character on two legs](modelling-characters.md), with a skeleton of its own, and lives in `characters/companions/<id>/` of your [workspace](workspaces.md).

## Your First Own Companion ✏️

These steps make a second dog from the dummy dog and let it walk through a film.
They need the stack of the [quick start](start/quick-start.md) and `WORKSPACE`, which names your workspace.

1. Copy the dummy dog, and delete the frozen version of the copy:

   ```bash
   cp --recursive $WORKSPACE/characters/companions/dummy $WORKSPACE/characters/companions/rusty
   rm --recursive $WORKSPACE/characters/companions/rusty/v1
   ```

2. In `$WORKSPACE/characters/companions/rusty/character.yml`, write `name: Rusty`.
3. In `$WORKSPACE/characters/companions/rusty/model/build.py`, find `COLOURS` and write `"wood": "#b5651d"` instead of `"wood": "#d6c29a"`.
4. Build the model, and check it:

   ```bash
   make character-build CHARACTER=companions/rusty
   uv run animonio character validate --characters $WORKSPACE/characters companions/rusty
   ```

5. Look at it. Open the sheet in a browser:

   ```bash
   make character-sheet CHARACTER=companions/rusty OUTPUT=build/sheets/rusty.svg
   ```

6. Freeze it, so that films can use it:

   ```bash
   uv run animonio character freeze --characters $WORKSPACE/characters companions/rusty
   ```

7. In `$WORKSPACE/projects/forest-companions/project.yml`, write `ref: companions/rusty@v1` instead of `ref: companions/dummy@v1` in the line of `red`.
8. Render the project:

   ```bash
   make render PROJECT=forest-companions
   ```

### Did It Work?

In `$WORKSPACE/videos/forest-companions.mp4`, one of the two dogs is made of darker wood.
If something else happened, look it up in [Problems](start/problems.md).

## What Is Different on Four Legs 🐕

- It stands on the ground with the origin below its body and looks along Blender's negative Y axis; `left` and `right` are its own sides.
- Its back is about 0.51 m high and its skull about 0.76 m, so its head reaches the chest of the dummy on two legs.
- Every companion has its joints in the same places as the dummy companion, whose script holds the numbers, so actions made for one fit all of them.
- It has no hands, so it holds nothing.

[Four Legs](../reference/character-format.md#four-legs) in the contract lists its 28 bones with their limits, its 26 shape keys, and its two empties, and `animonio character validate` checks them when `character.yml` says `skeleton: four-legged`.
The 26 shape keys are the 25 of every character and one more, `mouth/pant`, an open mouth with the tongue hanging out.
A muzzle cannot pucker its lips like a face, so it shows the mouth letters by how far the lower jaw is open, how wide the corners of the mouth are, and where the tongue is.
The mouth keys turn the lower jaw by themselves, and the bone `jaw` opens it further, for example around a stick.

Two empties take the place of the grips:

| Empty | Follows | Place | Axes in Blender |
|---|---|---|---|
| `mouthGrip` | `head` | The middle of the closed mouth | Z to its left, Y up, X backwards; a stick along Z lies across the mouth |
| `collarRing` | `neck` | The throat, below the collar, where a leash starts | Z up, Y forwards |

`body` is always shown, and everything that the companion wears, such as a collar, a harness, or saddle bags, is a group of its own.
`outfits.json` works as for a character on two legs.

## Its Voice 🔊

A companion has [sounds](../reference/character-format.md#character-sounds-), at least `bark` and `whine`, as WAV files in `sounds/` with their source and license in `character.yml`.
Cut the silence before each sound, because the mouth opens in the frame in which the file starts, and keep every bark of a file apart, because the mouth closes between them.
`characters/companions/dummy/sounds/build.py` synthesises those of the dummy.

## Order of Work 🪜

Follow the [order of work](modelling-characters.md#order-of-work-) of a character on two legs, with these differences:

- A companion plays every action of the [library for four legs](writing-actions.md#on-four-legs).
- The pictures of its face add `mouth/pant`.
- Look closely at the paws, the bend of the hind legs, and the place where the tail meets the body.
