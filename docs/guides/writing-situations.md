# Writing a Situation 🌗

This guide is for the author who wants the [3D characters](../reference/character-format.md#3d-characters-) of a scene to feel alive, and for the agent or person who writes a new situation for them.
A situation is a YAML file that says how a character walks, stands, looks around, and shows its feelings while the author asks nothing else of it, such as in the cold or in the dark.
A project names the situations of a scene in its [`situations`](../reference/project-format.md#situations).

## What It Is and What It Is Not ⚖️

A character moves on its own by rules with a seed.

- **No mind of its own:** the character feels nothing, wants nothing, and knows nothing about the story.
- **No model decides for it:** every choice is drawn from the `seed` of the project, the scene, the character, and the time. No language model or other AI model takes part, and nothing is sent anywhere.
- **It never changes the story:** a character does not go anywhere, say anything, or start an action of the author on its own. It only moves where it stands and walks the way it was sent.

The same project therefore gives the same film every time, whatever the order in which its frames are drawn and however many workers draw them, and another seed gives other small movements.

## Your First Own Situation ✏️

A new [workspace](workspaces.md) holds the situation `proud` in `situations/two-legged/proud.yml` and the small movement `nod` in `movements/two-legged/nod.yml`, and its project `own-moves` uses both.
These steps make another situation from it and end with a video that shows it.
They need the stack of the [quick start](start/quick-start.md) and `WORKSPACE`, which names your [workspace](workspaces.md).

1. Copy the file. Its name is the name of the situation:

   ```bash
   cp $WORKSPACE/situations/two-legged/proud.yml $WORKSPACE/situations/two-legged/boastful.yml
   ```

2. Change the copy. Under `walk`, write `pace: 0.7` instead of `pace: 0.85` for slower steps, and in `face`, write `mouth/happy: 1` instead of `mouth/happy: 0.4` for a broad smile.
3. Check it. Every mistake is named with the file and the place in it:

   ```bash
   uv run animonio situation validate --workspace $WORKSPACE boastful
   ```

4. In `$WORKSPACE/projects/own-moves/project.yml`, write `holds: [boastful]` instead of `holds: [proud]`.
5. Render the project:

   ```bash
   make render PROJECT=own-moves
   ```

### Did It Work?

In `$WORKSPACE/videos/own-moves.mp4`, the character on the left walks in more slowly and smiles broadly.
`own_files` in `own-moves.render.json` next to it lists `situations/two-legged/boastful.yml`.
If something else happened, look it up in [Problems](start/problems.md).

From there, change more of the file with the help of the sections below.
A render after a change to the file draws the video again, but speaks no line again.

### Where Own Situations Lie

A situation for characters on two legs is `situations/two-legged/<name>.yml` in the workspace, and one for companions is `situations/four-legged/<name>.yml`.

- A situation that holds for characters of both skeletons needs a file for each of them. Where `who` names characters of one skeleton, one file is enough.
- A companion that follows a character in your situation comes closer only when there is a four-legged file, because its [following](#following-) says so.
- A situation cannot have the name of one that comes with Animonio for the same skeleton. Commands name both files and stop, so an update never replaces one of yours without a word.
- `make render` and `make project-deploy` take own situations and small movements along by themselves. An `animonio` command finds them with `--workspace $WORKSPACE`.
- The [render report](../reference/render.md#report-) lists every own file that shaped the video.

### Small Movements 🤏

A small movement of your own is `movements/<skeleton>/<name>.yml`, and a situation names it under `kinds` like those of the library.
It is written like an [action](writing-actions.md), with a few more rules, because it plays in the middle of standing:

- `loop`, `stays`, `mirrored`, and `over` are `false`, and `speed` is `0`.
- Every foot rests on the ground at the start and at the end.
- Everything that a pose sets ends as it began.

To make one, copy `nod.yml`, change the copy, and name it in a situation. `animonio situation validate` checks a situation together with its small movements, and `make action-sheet` draws one when `ACTION` is its path.

## The Library 📚

The library lies in `src/animonio/stages/compose/acting/lively/situations/`, one file for each situation, in a folder for each skeleton.
A scene starts `calm` for every character until it names another situation, and every situation exists for both skeletons, so one setting such as `holds: [cold]` is for the characters on two legs and for their companions.
The small movements are [actions](writing-actions.md) in `movements/` next to the situations.

### On Two Legs

| Situation | How the character stands and walks | How it looks around | Its small movements |
|---|---|---|---|
| `calm` | As `idle` and `walk` have it | Now and then at the others, around, and at the viewer | `shift-weight`, `breathe-deep`, `roll-shoulders`, `scratch-head` |
| `joyful` | Upright with an open chest, with quick and long steps and a light smile | Often, mostly at the others and at the viewer | `bounce`, `shift-weight`, `breathe-deep` |
| `cold` | Hunched and trembling, with the arms held close and quick, short steps | At the others and at the ground | `rub-arms`, `bounce`, `shift-weight` |
| `dark` | Low and tense with the hands before it, with slow, short, careful steps and wide eyes | Very often and to all sides, never at the viewer | `shift-weight`, `breathe-deep`, `rub-arms` |
| `steep` | Leaning forwards with bent knees and slow, short steps, with a determined face | Mostly at the ground before its feet | `catch-breath`, `breathe-deep`, `shift-weight` |
| `tired` | With hanging shoulders, head, and eyelids, with slow, short, dragging steps | Seldom, mostly at the ground | `rub-eyes`, `breathe-deep`, `shift-weight`, `roll-shoulders` |
| `unwell` | Swaying and a little shaky, with tired eyes and the slowest steps of all | Seldom, mostly at the ground, never at the viewer | `shift-weight`, `rub-eyes`, `breathe-deep` |

`steep` tells of a climb by the way the body is held; the ground itself stays level.

| Movement | Seconds | What the character does |
|---|---|---|
| `shift-weight` | 3.4 | Puts its weight on the other leg |
| `scratch-head` | 2.7 | Scratches its head |
| `roll-shoulders` | 2.0 | Rolls its shoulders |
| `breathe-deep` | 3.0 | Takes a deep breath |
| `bounce` | 1.5 | Bobs up and down on its feet |
| `rub-arms` | 2.8 | Rubs its arms to get warm |
| `rub-eyes` | 2.6 | Rubs its eyes |
| `catch-breath` | 4.0 | Leans forwards and catches its breath |
| `startle` | 1.4 | Flinches; only a sound sets it off |

### On Four Legs

| Situation | How the companion stands and walks | How it looks around | Its small movements |
|---|---|---|---|
| `calm` | As `idle` and the gaits have it, with a tail that wags a little | Now and then around, at the others, and at the ground | `shift-weight`, `ear-flick`, `sniff-ground`, `shake-off`, `stretch`, `yawn` |
| `joyful` | With its head and its tail high, a wide wag, and quick, long steps | Often, mostly at the others | `prance`, `head-tilt`, `shift-weight`, `ear-flick` |
| `cold` | Hunched and trembling, with its tail low and its ears back, and quick, short steps | Mostly at the others | `shake-off`, `shift-weight`, `ear-flick` |
| `dark` | Low, with its tail down, its ears up, and slow, careful steps | Very often and to all sides, never at the viewer | `ear-flick`, `sniff-ground`, `shift-weight`, `head-tilt` |
| `steep` | Panting, with its head low before it and slow, short steps | Mostly at the ground before its paws | `shift-weight`, `sniff-ground`, `ear-flick` |
| `tired` | Panting, with its head, ears, and tail hanging and slow, short steps | Seldom, at the others and at the ground | `yawn`, `stretch`, `shift-weight`, `ear-flick` |
| `unwell` | Swaying a little, with its head, ears, and tail hanging, tired eyes, and the slowest steps of all | Seldom, at the others and at the ground | `shift-weight`, `yawn`, `ear-flick` |

| Movement | Seconds | What the companion does |
|---|---|---|
| `shift-weight` | 2.6 | Puts its weight on the other legs |
| `ear-flick` | 0.8 | Flicks an ear |
| `sniff-ground` | 2.2 | Sniffs at the ground before its paws |
| `shake-off` | 1.2 | Shakes itself for a moment |
| `stretch` | 3.0 | Stretches its front legs and its back |
| `yawn` | 2.4 | Yawns |
| `prance` | 1.4 | Dances on its front paws |
| `head-tilt` | 1.9 | Tilts its head to one side; what somebody else does can set it off as well |
| `startle` | 1.4 | Flinches; only a sound sets it off |

## What a Character Does on Its Own 🌱

- **It holds itself** as its situation says, on top of `idle` and `walk`, and on four legs also of `trot` and `run`. Another action, such as `wave`, plays as it is written.
- **It moves a little** while it stands and nothing is asked of it. Kind, moment, size, speed, and side are drawn anew every time, and the same kind does not come twice in a row when there is another.
- **It looks:** at someone who speaks, at someone who walks by within 3 metres, and else around as its situation says. The eyes go first and the head follows, and it does not look farther round than its neck reaches.
- **It reacts** 0.2 to 0.5 seconds after another character starts an action or makes a [sound of its own](../reference/character-format.md#character-sounds-), or a [sound effect](../reference/project-format.md#sounds) plays: it looks there and looks surprised for a moment. The higher the `gain` of a sound, the stronger the surprise. Where the `gain` times the `startle` of the situation reaches 0.25, a character that stands and does nothing else flinches with its whole body. A companion that stands and does nothing else tilts its head at what another character does.
- **Its tail and ears** never rest on four legs: the tail wags as far as the situation says, and the ears turn a little, also while it walks, sits, or barks.
- **It stays with somebody** when an act has it [follow](../reference/project-format.md#following) a character: it goes after that character when it falls behind, looks at it more often than at the others, and comes closer when the situation of that character says so. See [Following](#following-).
- **It changes over** from one situation to the next within 1.5 seconds. A walk that has begun keeps its speed to the end.

## Several at Once 🧩

`holds: [cold, dark]` lets both hold together:

- The turns of the body add up, and so do the shares of the glances and small movements, so each of them shows.
- The slowest pace, the shortest stride, the strongest sway, tremble, startle, and feeling, and the shortest pause win.
- The calmest tail wins, and a companion stays as near and looks as often as the most demanding of them says.

A later setting replaces the earlier one for the characters that it is for, so name again whatever still holds.

## What the Author Names Wins 👑

| What an act names | What the character then leaves out |
|---|---|
| An `action`, a `go`, or a `face` | Every small movement until it is over; an action that stays, such as `sit`, keeps its pose |
| A `look` | Every glance of its own, until `look: ahead` |
| An `expression` | The face of the situation and every surprise, until `expression: neutral` |
| A hand shape | Every other shape of that hand, until an act gives the hand back with `null` |

`lively` in the [element of the character](../reference/project-format.md#character-elements) turns its own movements down for a scene.
At 0.5, it makes about half as many glances, reactions, and small movements, and sways and trembles half as much; at 0 it does none of that.
How it stands, walks, and shows the feeling of its situation stays the same, because the scene asks for that.

## Trying Seeds 🎲

`animonio acting` lists what every 3D character does on its own without rendering anything.
It needs the `timeline.json` of an earlier run in the work directory, and `--seed` tries another seed without changing the project.

```console
$ animonio acting --characters characters --work build/forest --seed 3 examples/forest-walk/project.yml
arrive, 1.24 s: plain looks at winter for 0.92 s because winter plays wave
arrive, 1.24 s: plain looks surprised for 0.92 s because winter plays wave
arrive, 5.02 s: winter looks at plain for 1.86 s because plain moves
look, 8.24 s: plain looks surprised for 0.92 s because winter plays point
look, 11.19 s: winter looks surprised for 0.92 s because sound wonder
look, 11.22 s: plain plays startle for 1.40 s because sound wonder
```

- The times are those of the video, and the id of the scene comes first.
- `--characters` and `--environments` name the directories of the frozen versions, as for [animonio compose](../reference/composition.md).
- A character that two elements show is named with the number of its element.
- The [render report](../reference/render.md#report-) holds the same list under `acting`.
- Write the seed that you like into the `seed` of the project. It also moves the blinks and breaths.

## Example 📄

This file sets every field.
The character walks through a storm: it leans into the wind and is easily frightened.

```yaml
stand:
  hips: {left: 0, up: -0.04, ahead: 0.02}
  turns:
    spine: {x: 10}
    chest: {x: 5, y: 4}
    head: {x: 6}
    leftUpperArm: {x: -20}
walk:
  pace: 0.85
  stride: 0.75
  hips: {up: -0.05}
  turns:
    spine: {x: 14}
    head: {x: 6}
sway: 1.5
tremble: 0.4
wag: 0
face: {brows/determined: 0.5, eyes/half: 0.3}
startle: 1.4
glances: {every: 4, viewer: 0.2, others: 2, around: 1.5, ground: 2}
movements:
  every: 7
  kinds: {shift-weight: 3, rub-eyes: 1}
following: {distance: 0.8, glances: 1.5}
```

Save a new one in your workspace, as [Where Own Situations Lie](#where-own-situations-lie) says.
Whoever adds one to the library writes it for both skeletons and adds it to both tables above.
`make test-lint` fails when this page misses a situation or a small movement, and `make test-unit` when a file of the library names an unknown bone, shape key, or movement, or bends a body beyond its limits.

## Situation 🌗

The top level of a situation file.

| Field | Type | Default | Description |
|---|---|---|---|
| `stand` | [Posture](#posture-) | all defaults | How the character stands. |
| `walk` | [Gait](#gait-) | all defaults | How it walks. |
| `sway` | number, 0 to 10 | `0.0` | Degrees that its trunk sways at most. |
| `tremble` | number, 0 to 5 | `0.0` | Degrees that its arms, or its trunk on four legs, tremble. |
| `wag` | number, 0 to 45 | `0.0` | Degrees that a tail wags to each side at most. |
| `face` | mapping of [shape key](../reference/character-format.md#shape-keys) to number, 0 to 1 | `{}` | How strongly each shape key shows without an expression. |
| `startle` | number, 0 to 2 | `1.0` | How strongly it reacts to a sound; 1 is as usual. |
| `glances` | [Glances](#glances-) | required | How it looks around. |
| `movements` | [Movements](#movements-) | required | Small movements while nothing is asked. |
| `following` | [Following](#following-) | all defaults | How a companion on four legs behaves while the character that it follows is in the situation. |

## Posture 🧍

| Field | Type | Default | Description |
|---|---|---|---|
| `hips` | [Shift](writing-actions.md#shift-) | all defaults | How far the hips are from where the action has them. |
| `turns` | mapping of bone to [Angles](writing-actions.md#angles-) | `{}` | Turn of each bone besides that of the action, by its name. |

## Gait 🚶

| Field | Type | Default | Description |
|---|---|---|---|
| `hips` | [Shift](writing-actions.md#shift-) | all defaults | How far the hips are from where the action has them. |
| `turns` | mapping of bone to [Angles](writing-actions.md#angles-) | `{}` | Turn of each bone besides that of the action, by its name. |
| `pace` | number, 0.4 to 1.5 | `1.0` | How fast its steps follow each other; 1 is walk. |
| `stride` | number, 0.4 to 1.3 | `1.0` | How long its steps are; 1 is walk. |

## Glances 👀

`viewer`, `others`, `around`, and `ground` are shares: with `others: 2` and `around: 1`, two of three glances are for another character.
They count only while nobody speaks, walks by, or gives a reason to look.

| Field | Type | Default | Description |
|---|---|---|---|
| `every` | number, 1 to 60 | required | Seconds between two glances for no reason, on average. |
| `viewer` | number, 0 or more | `0.0` | How often such a glance is for the viewer. |
| `others` | number, 0 or more | `0.0` | How often it is for another 3D character of the scene. |
| `around` | number above 0 | required | How often it goes to the left or the right, up or down. |
| `ground` | number, 0 or more | `0.0` | How often it goes to the ground before its feet. |

## Movements 🤏

| Field | Type | Default | Description |
|---|---|---|---|
| `every` | number, 1 to 60 | required | Seconds between two small movements, on average. |
| `kinds` | mapping of movement to number above 0, at least one | required | How often it is each small movement, by its name. |

## Following 🐾

How a companion treats the character that it [follows](../reference/project-format.md#following) while that character is in the situation.
It is read from the four-legged file of the situation, whatever situation the companion itself is in, so a dog that is well stays close to a character that is unwell.
Without a four-legged file, the companion treats that character as in `calm`.

| Situation of that character | Distance | Glances |
|---|---|---|
| `unwell` | half of what the scene sets | three times as often |
| `tired` | 60 % | twice as often |
| `cold`, `dark` | 70 % | 1.3 times as often |
| `joyful` | 90 % | 1.5 times as often |
| `calm`, `steep` | as the scene sets it | as often as another character |

| Field | Type | Default | Description |
|---|---|---|---|
| `distance` | number above 0, at most 1.5 | `1.0` | How near a companion stays to a character in the situation; 1 is the distance that the scene sets. |
| `glances` | number, 0 or more | `1.0` | How often one of its glances is for that character. |
