# Writing an Action 🏃

This guide is for the agent or person who writes a movement for the 3D characters of a video, such as a walk or a wave.
An action is a YAML file that says how the bones of a character turn over time.
It names no character but a skeleton, so one file moves every [3D character](../reference/character-format.md#3d-characters-) on two legs, or every companion on four, whatever its height and proportions.

A project names the actions of the library and those of your own in the [acts](../reference/project-format.md#acts) of a character.

## Your First Own Action ✏️

A new [workspace](workspaces.md) holds the action `shrug` in `actions/two-legged/shrug.yml`, and its project `own-moves` uses it.
These steps make another action from it and end with a video that shows it.
They need the stack of the [quick start](start/quick-start.md) and `WORKSPACE`, which names your [workspace](workspaces.md).

1. Copy the file. Its name is the name of the action:

   ```bash
   cp $WORKSPACE/actions/two-legged/shrug.yml $WORKSPACE/actions/two-legged/big-shrug.yml
   ```

2. Change the copy. In the pose `at: 0.65`, write `head: {x: -2, z: 20}` instead of `head: {x: -2, z: 10}`, so that the head tilts twice as far.
3. Check it. Every mistake is named with the file and the place in it:

   ```bash
   uv run animonio action validate --workspace $WORKSPACE big-shrug
   ```

4. Look at it before you render, and open the sheet in a browser:

   ```bash
   make action-sheet CHARACTER=dummy ACTION=big-shrug OUTPUT=build/sheets/big-shrug.svg
   ```

5. In `$WORKSPACE/projects/own-moves/project.yml`, write `action: big-shrug` instead of `action: shrug`.
6. Render the project:

   ```bash
   make render PROJECT=own-moves
   ```

### Did It Work?

In `$WORKSPACE/videos/own-moves.mp4`, the character in the coat tilts its head far to the side while it shrugs.
`own_files` in `own-moves.render.json` next to it lists `actions/two-legged/big-shrug.yml`.
If something else happened, look it up in [Problems](start/problems.md).

From there, change more of the file with the help of the sections below.
A render after a change to the file draws the video again, but speaks no line again.

### Where Own Actions Lie

An action for characters on two legs is `actions/two-legged/<name>.yml` in the workspace, and one for companions is `actions/four-legged/<name>.yml`.

- The `skeleton` in the file MUST fit the folder. Files for `four-legged` have to name it, because it is `two-legged` where it is missing.
- An action cannot have the name of one that comes with Animonio for the same skeleton. Commands name both files and stop, so an update never replaces a movement of yours without a word.
- `make render` and `make project-deploy` take own actions along by themselves. An `animonio` command finds them with `--workspace $WORKSPACE`.
- The [render report](../reference/render.md#report-) lists every own file that shaped the video.

## The Library 📚

The library lies in `src/animonio/character/figure/action/library/`, one file for each action, in a folder for each skeleton.
An action belongs to one skeleton, because no walk fits two legs and four; `walk`, `run`, `jump`, `sit`, and `idle` exist for both.
Leg lengths are those of the character that plays it, from the hip to the ankle; on four legs they are the average of all four.

### On Two Legs

| Action | Plays | Seconds | Leg lengths per second | What the character does |
|---|---|---|---|---|
| `idle` | in a loop | 4.0 | 0 | Stands, breathes, and shifts its weight |
| `walk` | in a loop | 0.8 | 1.7 | Walks with swinging arms |
| `run` | in a loop | 0.64 | 3.4 | Runs with both feet off the ground between two steps |
| `jump` | once | 1.6 | 0 | Crouches, jumps with both arms up, and lands softly |
| `sit` | once | 1.8 | 0 | Sits down on the ground and stays there |
| `wave` | once | 2.6 | 0 | Greets with its right hand |
| `point` | once | 1.8 | 0 | Turns a little, points with its right hand, and keeps pointing |
| `celebrate` | in a loop | 1.6 | 0 | Jumps again and again with both arms up, and kicks back one leg and then the other |

### On Four Legs

`gaits/` holds the ways to go somewhere, `rests/` the ways to stay, and `deeds/` everything else.

| Action | Plays | Seconds | Leg lengths per second | What the companion does |
|---|---|---|---|---|
| `walk` | in a loop | 0.64 | 2.0 | Walks with two or three paws on the ground |
| `trot` | in a loop | 0.42 | 4.4 | Trots with a front paw and the opposite hind paw at a time |
| `run` | in a loop | 0.46 | 7.6 | Gallops with a moment in the air |
| `idle` | in a loop | 5.0 | 0 | Stands, breathes, and shifts its weight |
| `stand` | in a loop | 3.0 | 0 | Stands still and upright, and breathes |
| `sit` | once | 1.5 | 0 | Sits down and stays there |
| `lie` | once | 1.6 | 0 | Lies down with its front paws before it and stays there |
| `sleep` | once | 16.5 | 0 | Lies down, puts its head on the ground, and sleeps |
| `curious` | once | 1.2 | 0 | Tilts its head with its ears up and stays so |
| `sad` | once | 1.4 | 0 | Lets its head, ears, and tail hang and stays so |
| `bark` | once | 0.9 | 0 | Barks with its whole body |
| `howl` | once | 3.0 | 0 | Raises its muzzle and howls |
| `sniff` | once | 3.0 | 0 | Sniffs at the ground |
| `dig` | in a loop | 0.32 | 0 | Digs with both front paws in turns |
| `shake` | once | 1.4 | 0 | Shakes itself from the head to the tail |
| `jump` | once | 1.5 | 0 | Crouches, jumps with all paws, and lands |
| `play-bow` | once | 2.4 | 0 | Goes down with its chest to ask for a game |
| `give-paw` | once | 1.8 | 0 | Sits down, gives its left front paw, and holds it up |
| `wag` | in a loop | 0.4 | 0 | Wags its tail on top of whatever else it does |
| `tail-still` | in a loop | 1.0 | 0 | Holds its tail still on top of whatever else it does |

## Commands 🛠️

```console
uv run animonio action validate walk
make action-sheet CHARACTER=dummy ACTION=walk OUTPUT=build/sheets/walk.svg
make action-sheet CHARACTER=companions/dummy ACTION=trot OUTPUT=build/sheets/trot.svg
```

`CHARACTER` is a character of the [workspace](workspaces.md) that `WORKSPACE` names.
The commands take the name of an action, or the path of a file that ends in `.yml`, such as `~/drafts/skip.yml`.
`make action-sheet` knows the actions of the workspace by name, and `animonio action validate` and `animonio action sheet` do so with `--workspace <dir>`.
`validate` checks a name that both skeletons have for both, and `sheet` plays the one for the skeleton of its character.

- `animonio action validate` names every bone and foot that its skeleton does not have, every turn beyond the [limits](../reference/character-format.md#bones) of its bone, every unknown hand shape and shape key, and every time that is out of order.
- `make action-sheet` runs `animonio action sheet` in the `app` image, because a browser draws the character. The sheet shows eight moments of the action in one row from the front and in one from the left side of the character.
- An action of your own shows its last change at once. A change to the library shows under the name of its action only after `make build`, so give the path of the file while you work on it.

## How an Action Moves 🦿

The poses say what the whole body does, and the contacts say when a foot or the seat is on the ground.
Animonio works out the rest for the body that plays it, and every frame depends on nothing but its time.

### Poses

- The turns are those of [character-format.md](../reference/character-format.md#bones): degrees about the axes of the character, and `twist` about the length of the bone itself.
- Between two poses every turn eases without passing either of them, so no turn in between needs a check of its own.
- A pose names only what changes. An axis that it leaves out goes on from the pose before to the next one that names it.
- An axis that only a later pose names holds that value from the start, so the first pose has to name every axis that moves.
- A bone that no pose names stays as it is in a standing character: the arms hang down, and the hands are relaxed.
- `face` shows a shape key as strongly as it says, between two poses as gradually as a turn, such as the closed eyes of `sleep`. An expression or a line that the scene asks for wins over it.
- `hips` moves the whole body by leg lengths, so a tall character takes longer steps than a small one.
- A loop goes from its last pose on to its first one, so no pose repeats the first at the end.
- With `mirrored: true` a second half repeats the poses and the contacts with left and right swapped: a walk needs one step, not two. `seconds` is then the length of one half.

### Contacts

- A foot is flat on the ground from `flat` to `rises`. Before that it comes down over its heel or its toes, and afterwards it rolls off, as far as the poses tilt it at that time.
- A foot on the ground does not slide or sink. It stands at its place at rest, moved by `left` and `ahead`, points where the upper leg turns it halfway through the contact, and moves back under the body at the `speed` of the action, because the character stays where it is and the scene moves it.
- In the air a foot follows the poses, from where it left the ground to where it lands.
- The knees and hips are bent so that each leg reaches its foot, and the body sinks a little where a leg would be too short. The turns of the legs in the poses therefore say where the knees point and how a foot swings, not the exact angle on screen, and a body with unusual legs, such as shins half as long again as the thighs, can bend a hip or an ankle a few degrees beyond its limit.
- `hips` in a contact is the seat, and on four legs also the belly: the body comes down until it rests on the ground.
- On four legs, each contact names one paw, and all four stand where `left` and `ahead` say. The hock keeps the angle to the thigh that the poses give it, and the knee and the hip do the rest.
- A contact of a loop may end after `seconds`, in the next round.

### From One Action to Another

One action goes over into the next within 0.35 seconds, or longer when the hips have far to go, as from sitting to standing: the body turns from the pose of the first to that of the second, and the feet stay where they stand or take a step to where the next action needs them.
An action needs nothing for it, and it need not start or end in a standing pose.

- In a scene, an action that plays once goes over to `idle` at its end; with `stays: true` it keeps its last pose until the character does something else.
- An action whose feet never leave the ground, such as `wave`, plays with the feet where they are, also while the character turns.
- Every other action starts when both feet are on the ground, and a turn waits for that as well.
- On four legs, the paws come back under the body two at a time before the companion goes somewhere, and one gait goes over into the next without stopping.
- An action with `over: true` moves only the tail and the ears. It plays on top of all others until another one with `over` replaces it, so it has no contacts, no `hips`, and no `speed`.
- The scene turns the neck, the head, and the eyes to where the character looks, bends the fingers to the hand shape that an act asks for, and shows the mouth, the brows, and the eyelids, so an action sets none of them for a feeling.

## Example 📄

This file sets every field.
The character creeps forwards on bent knees and holds its hands out.

```yaml
skeleton: two-legged
over: false
loop: true
stays: false
mirrored: true
seconds: 0.9
speed: 0.7
contacts:
  - {bone: leftFoot, starts: 0, flat: 0.12, rises: 0.95, ends: 1.15, left: -0.05, ahead: 0}
poses:
  - at: 0
    hips: {left: -0.02, up: -0.14, ahead: 0}
    hands: {left: open, right: relaxed}
    turns:
      hips: {x: 8, y: -5, z: 0}
      spine: {x: 12, y: 3}
      chest: {x: 8, y: 4}
      neck: {x: -12}
      head: {x: -12, y: 0}
      leftUpperLeg: {x: -50}
      leftLowerLeg: {x: 45}
      leftFoot: {x: -4}
      rightUpperLeg: {x: -10}
      rightLowerLeg: {x: 45}
      rightFoot: {x: 12}
      leftUpperArm: {x: -20, z: -10}
      leftLowerArm: {x: -70, twist: 20}
      rightUpperArm: {x: -45, z: 10}
      rightLowerArm: {x: -60, twist: -20}
    face: {eyes/wide: 0.3}
  - at: 0.45
    hips: {left: 0.06, up: -0.1, ahead: 0.03}
    turns:
      hips: {y: 0, z: 2}
      spine: {y: 0}
      chest: {y: 0}
      head: {y: 8}
      leftUpperLeg: {x: -35}
      leftLowerLeg: {x: 50}
      leftFoot: {x: -6}
      rightUpperLeg: {x: -70}
      rightLowerLeg: {x: 95}
      rightFoot: {x: 10}
```

## Action 🏃

The top level of an action file.

| Field | Type | Default | Description |
|---|---|---|---|
| `skeleton` | `two-legged` or `four-legged` | `"two-legged"` | Skeleton that it moves, two-legged or four-legged. |
| `over` | boolean | `false` | Whether tail and ears play it on top of whatever else the character does. |
| `loop` | boolean | required | Whether it starts again instead of holding its last pose. |
| `stays` | boolean | `false` | Whether it keeps its last pose in a scene instead of going to idle. |
| `mirrored` | boolean | `false` | Whether a second half repeats the poses with left and right swapped. |
| `seconds` | number above 0 | required | Length of the poses in seconds. |
| `speed` | number, 0 or more | `0` | Leg lengths the character moves forwards per second. |
| `contacts` | list of [Contact](#contact-) | required | When the feet and the hips touch the ground. |
| `poses` | list of [Pose](#pose-), at least one | required | Poses in the order of time. |

## Pose 🕺

| Field | Type | Default | Description |
|---|---|---|---|
| `at` | number, 0 or more | required | Seconds from the start of the action. |
| `hips` | [Shift](#shift-) | `null` | How far the hips are from where they are at rest. |
| `hands` | mapping of `left` or `right` to id | `{}` | Hand shape of the left and the right hand. |
| `turns` | mapping of bone to [Angles](#angles-) | `{}` | Turn of each bone, by its name. |
| `face` | mapping of [shape key](../reference/character-format.md#shape-keys) to number, 0 to 1 | `{}` | How strongly each shape key shows without an expression. |

## Shift 📏

| Field | Type | Default | Description |
|---|---|---|---|
| `left` | number | `null` | Leg lengths to the character's left. |
| `up` | number | `null` | Leg lengths upwards. |
| `ahead` | number | `null` | Leg lengths forwards. |

## Angles 📐

| Field | Type | Default | Description |
|---|---|---|---|
| `x` | number | `null` | Degrees about the axis to the character's left. |
| `y` | number | `null` | Degrees about the upright axis. |
| `z` | number | `null` | Degrees about the axis that points forwards. |
| `twist` | number | `null` | Degrees about the length of the bone. |

## Contact 👣

| Field | Type | Default | Description |
|---|---|---|---|
| `bone` | `leftFoot`, `rightFoot`, `<side>FrontPaw`, `<side>HindPaw`, or `hips` | required | Foot, paw, or hips that touch the ground. |
| `starts` | number, 0 or more | required | Second in which it touches the ground. |
| `flat` | number, 0 or more | required | Second from which it rests on the ground. |
| `rises` | number, 0 or more | required | Second in which it begins to leave the ground. |
| `ends` | number, 0 or more | required | Second in which it has left the ground. |
| `left` | number | `0` | Leg lengths to the left of its place at rest where a foot stands. |
| `ahead` | number | `0` | Leg lengths before its place at rest where a foot stands. |

## Order of Work 🪜

1. **The contacts:** decide when each foot is on the ground, and set the speed. A foot on the ground moves back by the speed times that time, 0.8 leg lengths in `walk`; the further it is, the lower the body has to come for the leg to reach it.
2. **The hips:** move them first. They fall when a foot lands, rise when the leg stretches, and lie above the foot that carries the weight.
3. **The rest of the body:** spine, chest, neck, head, and shoulders move in every action. In a walk the chest turns against the hips; in a wave the shoulder rises, the chest leans away from the arm, and the head tilts.
4. **Before and after:** a body moves a little the other way before a large movement, and goes a little too far before it comes to rest. Let the chest start first, then the arm, then the hand.
5. **The hands:** choose a hand shape for each hand, and let the fingers change while the arm moves.

## How to Judge 👀

- Validate, draw the sheet, and look at it after every change. Judge the pictures and not the numbers.
- Every picture MUST show at a glance what the character does, also when it is filled with one color.
- Look for hands that cut through the head or the body, elbows and knees that bend the wrong way, and shoulders that do not follow the arm.
- Draw it on a second character with other proportions as well.
- On four legs, look at the paws, at the bend of the hind legs, and at the place where the tail meets the body, and draw a gait from the side first.
- An action of the library MUST pass `make test-unit`, whose tests play every one on five bodies of different heights and proportions, and those for four legs on three: a foot on the ground moves less than 1 mm per frame, nothing floats or sinks, no turn passes its limit, and every change to every other action is smooth.
