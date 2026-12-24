# Modelling a Character 🧍

This guide is for the agent or person who models a 3D character.
Two dummies, neutral characters on two legs and on four, are the examples to start from, and the tests and examples of the repository use them.

[character-format.md](../reference/character-format.md#3d-characters-) holds the contract for both skeletons: the files, bones with their limits, shape keys, groups, sounds, and fields.
Everything here is written for a character on two legs; [Modelling a Companion](modelling-companions.md) says what is different on four.
A character can also be drawn instead of modelled: from a [description or reference images](../reference/character-format.md#generated-characters-), or from a [layered drawing](../reference/character-format.md#puppet-characters-).

## Your First Own Character ✏️

These steps make a second character from the dummy and let it speak in a film.
They need the stack of the [quick start](start/quick-start.md) and `WORKSPACE`, which names your [workspace](workspaces.md).

1. Copy the dummy, and delete the frozen version of the copy:

   ```bash
   cp --recursive $WORKSPACE/characters/dummy $WORKSPACE/characters/pat
   rm --recursive $WORKSPACE/characters/pat/v2
   ```

2. In `$WORKSPACE/characters/pat/character.yml`, write `name: Pat`.
3. In `$WORKSPACE/characters/pat/model/build.py`, find `COLOURS` and write `"shirt": "#d9534f"` instead of `"shirt": "#7fa693"`.
4. Build the model, and check it:

   ```bash
   make character-build CHARACTER=pat
   uv run animonio character validate --characters $WORKSPACE/characters pat
   ```

5. Look at it. Open the sheet in a browser:

   ```bash
   make character-sheet CHARACTER=pat OUTPUT=build/sheets/pat.svg
   ```

6. Freeze it, so that films can use it:

   ```bash
   uv run animonio character freeze --characters $WORKSPACE/characters pat
   ```

7. In `$WORKSPACE/projects/speaking-dummy/project.yml`, write `ref: pat@v1` instead of `ref: dummy@v2`.
8. Render the project:

   ```bash
   make render PROJECT=speaking-dummy
   ```

### Did It Work?

In `$WORKSPACE/videos/speaking-dummy.mp4`, the character on the meadow wears a red shirt.
If something else happened, look it up in [Problems](start/problems.md).

The rest of this page is for a character with a shape of its own.

## Where a Character Lives 🏠

A character of your own lives in your [workspace](workspaces.md), in `characters/<id>/`, and never in the repository.
Every command below reads the folder of the workspace from `WORKSPACE`, which `export WORKSPACE=~/animonio-workspace` sets for the terminal.
The dummies are part of the repository, which is a workspace too, so `WORKSPACE=.` works on them.

- Keep the scripts, the pictures you worked from, and the drafts in the folder of the character. Only its frozen versions reach a video or a server.
- The repository holds nothing but the dummies in `characters/dummy/` and `characters/companions/dummy/`. Tests, golden frames, and examples MUST use them and no other character.
- A change to the bones, the shape keys, or the groups with fixed names MUST be made in every character with the same skeleton, and a change to the shared shape keys in all of them.

One character is packed into an archive, for a backup before a big change or for somebody else, and unpacked where it is needed:

```console
make character-pack CHARACTER=max ARCHIVE=<other disk>/max-<date>.tar.gz
make character-unpack CHARACTER=max ARCHIVE=<other disk>/max-<date>.tar.gz
```

The archive holds the whole folder: the scripts, the model, the pictures, and the frozen versions.
Unpacking is all or nothing and never replaces a character that is there already.
A companion is named by its folder, such as `CHARACTER=companions/rex`.

## From Picture to Cartoon 📷

- Start from a picture, a drawing, or a description, and take the general traits from it: hair, colors, eyes, and build.
- Give the character a face of its own: it shares some traits with the picture and is not a copy of it.
- Simplify: big head, large eyes, few details, and a silhouette that is recognisable when filled with one color.
- Give it clothes that suit the story, without text or logos.
- Write down the traits and the colors with their hex codes before you model.
- The picture is there to look at. Do not use it as a texture and do not trace it.

## What a Character Always Wears ⌚

Some things stay on in every outfit, such as a watch, glasses, or a hearing aid.

- Each one is a group of its own and follows the bone of its limb.
- `wears` in `model/outfits.json` lists its group, so every outfit shows it.
- An outfit that covers the place, such as a coat with long sleeves over a watch, names the group in `covers`. Otherwise the thing pokes through the cloth.
- Show it by shape, size, and color alone. It MUST NOT carry a logo, a brand name, or text.

## The Model 🦴

A character is a Blender script that writes one GLB file.
The script lives in `characters/<id>/model/build.py`, next to the `character.glb` that it writes, and takes the path of that file as its only argument.
Blender does not have to be installed; the first run fetches it as a Python package of about 430 MB:

```console
make character-build CHARACTER=<id>
```

- The character stands on the ground with its feet at the origin, looks along Blender's negative Y axis, and holds its straight arms away from the body.
- One Blender unit is one metre.
- `left` and `right` are the character's own sides.
- Every object follows at least one bone, and an elbow or knee blends between two, so no gap opens when it bends.
- Colors are plain materials, one per color, without pictures.
- The script stores the release of Blender in the scene, with `bpy.context.scene["blender"] = bpy.app.version_string`, and exports with `export_extras=True`.
- A script in the repository starts with the line `# SPDX-License-Identifier: GPL-3.0-or-later`, because Blender asks for the GPL when a script that uses its Python interface is passed on. The model that it writes is not affected (see [license.md](../license.md#parts-with-another-license-)).
- A character MUST NOT show more than 100,000 triangles at once. That counts one outfit with its accessories and not the whole file, which may hold more.

### Bones

[character-format.md](../reference/character-format.md#bones) lists the 33 bones, what each one hangs on, and how far it turns.
A cartoon hand has a thumb and three fingers.

The angles count from the rest pose, so an [action](writing-actions.md) fits every character only when all of them rest alike: upright, with straight fingers and straight arms about 42 degrees away from the body.
`characters/dummy/model/build.py` holds the places of the joints as an example.

### Groups and Outfits

Every object carries the extra property `group`, and everything that is put on or taken off together shares one group.
A character chooses its own group names, except [`body`](../reference/character-format.md#groups), which every character has.
The extra property `shading` says how an object is drawn: `clean` for the face and the hair, so no shadow falls across them, `soft` for the nose and the ears, `flat` for the eyes, the brows, and the mouth, and none for everything else.

Bare arms and legs are groups of their own, so clothes that cover them can take their place and nothing shows through.
An accessory hides what disappears under it, such as the top of the hair under a hat.

`model/outfits.json` says [which groups are shown together](../reference/character-format.md#outfits-file-).
A project chooses an outfit and accessories for the whole video, and a scene can change both.

To add an outfit:

1. Model its pieces in `build.py`, each with a `group` of its own, and build the character.
2. Add the outfit to `outfits.json`, and what it covers, and run `animonio character validate`, which names every group that nothing shows.
3. Look at the outfit in the sheet, from both sides and with every joint at its limits.
4. Freeze the character. Projects get the new outfit once they name the new version.

### Things in the Hand

Two empties, `leftGrip` and `rightGrip`, follow the hands and mark [where a hand holds a thing](../reference/character-format.md#grips).

- A thing is a GLB of its own, `model/props/<name>.glb`, built along the axes of `leftGrip` with its origin where the hand holds it.
- The script `model/props.py` writes all of them. It takes the folder `model/props/` as its only argument, and `make character-build` runs it after `build.py`. That of the dummy builds a flag.
- `props` in `character.yml` names every thing with the hand shape that holds it, such as `flag: {hand: gripping}`, and a scene puts it into a hand with [`holds`](../reference/project-format.md#character-elements).
- In the right hand it is mirrored along X, so a thing with a front or a screen MUST be checked in both hands.
- A held stick is upright only while the thumb points up. That happens by itself when the upper arm hangs down and the forearm points forward; in other poses the action has to twist the forearm about its own axis.

### Shape Keys

[character-format.md](../reference/character-format.md#shape-keys) lists the 25 shape keys: the mouths of lip sync, a mouth and brows for every expression, the eyelids, and where the eyes look.
Model the resting face without any of them: open eyes that look ahead, neutral brows, and a closed, relaxed mouth, which is the mouth shape `x`.

The letters stand for the same mouths in every language:

| Shape | Mouth | Sounds |
|---|---|---|
| `a` | Closed, lips pressed together | m, b, p; Greek μ, μπ, π |
| `b` | Slightly open, teeth together | s, t, k, ee; Greek σ, τ, κ, ι |
| `c` | Open | e; Greek ε |
| `d` | Wide open | a; Greek α |
| `e` | Slightly rounded, not wider open than `c` | o; Greek ο, ω |
| `f` | Small and puckered | u, German ü; Greek ου |
| `g` | Upper teeth on the lower lip | f, v, German w; Greek φ, β |
| `h` | Open between `c` and `d`, tongue up behind the upper teeth | l; Greek λ |

## Order of Work 🪜

Finish one step before you start the next.
An agent shows the pictures of each step and stops until the operator approves them.

1. **The sheet:** model the whole character standing still, and render it from the front, the side, the back, and halfway between front and side, at the same size. Add the five feelings and a close-up of everything that it always wears.
2. **The joints:** bend every joint as far as it goes, and let the character play every action of the [library](writing-actions.md#the-library-) with `make action-sheet CHARACTER=<id> ACTION=<name> OUTPUT=<file.svg>`. Fix every gap, every fold that cuts through another part, and everything worn that sinks into the body.
3. **The face:** render all mouths next to each other in the order `a`, `c`, `d`, `e`, `f`; neighbouring shapes MUST look like steps of one movement. Check every feeling with closed, half-closed, and wide eyes.
4. **The clothes:** render every outfit from the front and the back, standing and walking, and every accessory with every outfit it goes with. Fix every place where the body or another piece shows through.

## How to Judge 👀

- Look at the rendered picture after every change. Never judge a model by its script.
- Look at the character with the shading, outline, and light of the videos and not with Blender's own renderer: `make character-sheet CHARACTER=<id> OUTPUT=<file.svg>` draws it as a video does, with every expression, mouth, hand, outfit, accessory, thing to hold, and joint.
- Name the three weakest spots and fix them, at least three times per step.
- Look closely at the face and the hands, which go wrong most often, and at the character from behind.
- Say honestly when something does not look good after several tries, and show it anyway.

## Into a Video 🎬

Write `characters/<id>/character.yml` after the [example](../reference/character-format.md#3d-example-), and then:

1. `uv run animonio character validate --characters $WORKSPACE/characters <id>` names everything that the contract misses. Fix it in the script and build again.
2. `make character-sheet CHARACTER=<id> OUTPUT=<file.svg>` draws the sheet. Look at every page of it before you freeze the character.
3. `uv run animonio character freeze --characters $WORKSPACE/characters <id>` stores the approved character as its next version.
4. The project file names that version as `<id>@v<N>`, a companion as `companions/<id>@v<N>`, and `make render` takes the frozen versions, and nothing else, from the folder.

[workspace.md](../deployment/workspace.md) shows how `make character-deploy` brings the frozen versions to a server.

## Before You Hand Over ✅

- `animonio character validate` finds nothing.
- Nothing carries a brand name or logo.
- Anything that is not original work is listed with its source and license, for the dummies in `assets/SOURCE.md` and for a character of your own in its folder.
- An agent MUST NOT commit or push. It shows the operator the pictures and the list of new files.
