# Composition 🎞️

`animonio compose` turns a project into a self-contained HTML composition in the format that [HyperFrames](https://github.com/heygen-com/hyperframes) renders into frames.
Every frame of the composition is a pure function of its frame number, so the same project, timeline, cues, and frozen characters give the same frames on every host.

## Command 🛠️

```text
$ animonio compose --characters characters --work build/intro project.yml
build/intro/composition: 375 frames at 30 fps
```

- `--characters` names the directory that holds the [frozen character versions](character-format.md#frozen-versions-), `--environments` the one that holds the [frozen environments](../guides/building-environments.md), `environments/` when it is left out, and `--work` the work directory that the earlier stages filled. A project that names an action or a situation of your own also needs `--workspace`, the [workspace](../guides/workspaces.md) that holds it.
- The run reads `timeline.json` from [animonio timeline](timeline.md) and fails, naming `animonio timeline`, when it is missing or lays out other scenes, lines, or another frame rate than the project.
- A line spoken by a character on screen of kind `recipe`, `generated`, `puppet`, or `3d` needs its cue file from [animonio lipsync](lipsync.md); a missing cue file, or a cue whose mouth shape the character lacks, fails the run and names `animonio lipsync`.
- With `captions.burn_in`, the run reads `words.json` from [animonio captions](captions.md) and fails, naming `animonio captions`, when a line has no word timings.
- Every character on screen and every environment is verified against the manifest of its frozen version first, and the run fails with every problem and its file path when one is missing or changed.
- A text or a burned-in caption with a character that the bundled font lacks fails the run and names the text and the missing characters.
- Everything that the project asks of a character which that character cannot do fails the run with its path in the project file, as [animonio validate](project-format.md#rules-) does.
- An [act](project-format.md#acts) that starts after its character has left the screen fails the run with the path of its `after`, and so does a [shot](project-format.md#shots) or a [situation](project-format.md#situations) that starts after the scene has ended.
- A scene whose camera shows something beyond the edge of its environment fails the run with the time, the edge, and how far beyond it the picture reaches.
- A project with [clips](project-format.md#clips-), or with an environment that shows one, needs FFmpeg and ffprobe, which the `app` image ships; a clip that they cannot read fails the run with its asset id.

## Composition Directory 🗂️

Each run replaces `composition/` in the work directory, so it holds only what the current project uses.

```text
build/intro/composition/
├── index.html
├── composition.css
├── player.js
├── fonts/noto-sans-regular.ttf
├── fonts/ofl.txt
├── assets/<asset id>.<suffix>
├── assets/<asset id>/<n>.webp                    for a clip on screen
├── characters/<id>/v<N>/layers/<layer>.<layer format>
├── characters/<id>/v<N>/puppet/model.json        for a puppet on screen
├── characters/<id>/v<N>/puppet/textures/<n>.png  for a puppet on screen
├── pixi/pixi.min.js                              when a puppet is on screen
├── pixi/mit.txt                                  when a puppet is on screen
├── characters/<id>/v<N>/model/character.glb      for a 3D character on screen
├── environments/<id>/v<N>/models/<name>.glb      for an environment on screen
├── environments/<id>/v<N>/pictures/<name>.<suffix>
├── environments/<id>/v<N>/clips/<name>/<n>.webp
├── stages/<scene id>.json                        for a scene with a 3D character or an environment
├── figure.js, paint.js, and world.js             when a 3D character or an environment is on screen
└── three/                                        when a 3D character or an environment is on screen
```

- `index.html` is the root composition: a root element with `data-composition-id`, `data-start`, `data-duration`, `data-fps`, `data-width`, `data-height`, and `data-no-timeline`, one section per scene with its background and elements, the burned-in captions, and the frame data of every scene, element, and caption.
- `player.js` listens for the `hf-seek` event that HyperFrames sends for every frame and shows the state that the frame data names for that frame, so seeking in any order gives the same picture.
- Every file the page names lies inside the directory, so the composition loads and plays without a network.
- `data-duration` holds the length of the timeline in seconds with six decimals, which HyperFrames turns back into the exact frame count.
- The composition passes the HyperFrames linter without errors, which [animonio video](video.md) enforces by rendering with `--strict`.

## Steps 👣

`animonio compose` also writes `steps.json` next to `composition/`, for the [footsteps](mix.md#footsteps-and-sound-effects-) of the mix.
It holds, by scene id, every time in seconds of the video at which a foot of a 3D character on two legs comes down while it walks or runs and is on screen; paws make no footsteps.
The file is written for every project, whether a scene names a footstep or not, so choosing one later changes only the mix.

## Character Sounds 🐕

`animonio compose` writes `calls.json` next to `composition/`, for the [character sounds](mix.md#character-sounds-) of the mix.
It holds, by scene id, every sound that an [act](project-format.md#acts) has a 3D character make: the second of the video that it starts `at`, and its `file` below `calls/` in the work directory, where the run copies the sound from the frozen version of the character.

## Acting 🎭

`animonio compose` writes `acting.json` next to `composition/` as well.
It holds, by scene id and in the order of time, what every 3D character does [on its own](../guides/writing-situations.md): the `character`, the second of the video that it starts `at`, for how many `seconds`, what it `does`, and `because` of what, `null` when nothing but its situation is the reason.
The [render report](render.md#report-) takes its `acting` from there, and `animonio acting` prints the same list from `timeline.json` alone, without composing anything.

## Elements 🧩

- A scene is shown from its first frame to its last on the timeline, and an element from the start of its `from_line` to the end of its `until_line`, or for the whole scene without them.
- An image or clip behind a scene covers the whole video, cropped at the sides or at the top and bottom when its shape differs.
- An element is centred on its `x` and `y`, but [3D characters](#3d-characters-) stand on the ground; the other characters, images, and clips keep their own pixel size, a text is 8 % and a caption 5 % of the video height tall, and burned-in captions sit centred at 88 % of the video height.
- A burned-in caption shows one cue of the [caption files](captions.md#caption-files-) at a time, with the rows of a cue on separate lines.

## Clips 🎥

`animonio compose` turns every [clip](project-format.md#clips-) into pictures instead of handing the video to the browser, so a frame never depends on how a browser seeks a video.

- FFmpeg writes one WebP picture per frame at the frame rate of the project, `assets/<asset id>/1.webp` onwards, up to the longest time the clip is on screen; a clip that several scenes show is written once.
- Picture `n` is the one the clip shows `n - 1` frames of the project after its start, so a clip at 16 frames per second repeats pictures in a video at 30, and a clip at 60 skips some.
- The frame data names the picture for every frame; after the last one, a clip with `after_end: hold` keeps it and one with `after_end: loop` starts again at `1.webp`.
- `player.js` hands HyperFrames a promise with every seek, which holds the capture until the browser has decoded the pictures of that frame; a picture that cannot be decoded fails the render.

## Characters 🧑

A character on screen is drawn from the layers of its frozen version, stacked on its canvas in this order:

| Order | Layer | Shown |
|---|---|---|
| 1 | `body` or `poses/<pose>` | The pose the element starts in, switched at the start of every line that `poses` names |
| 2 | `head` | Always |
| 3 | `eyes-open` or `eyes-closed` | Open, and closed for every blink |
| 4 | `mouth/<shape>` | The shape of the line's mouth cue while the character speaks, and the resting mouth otherwise |

- The resting mouth is `mouth/x` when the character has it and `mouth/a` otherwise.
- A `portrait` character keeps its resting mouth, because a talking portrait moves its mouth in its own video.
- Blinks and breathing follow a schedule computed from the project's `seed` and the element's place in the scene, so the same project blinks at the same frames on every render.
- A character blinks for 0.15 s, at least one frame, after a pause of 2 to 5 s.
- A character breathes by stretching up to 0.8 % taller and shorter from its feet, once every 3.2 to 4.2 s.

## Puppets 🎭

A [puppet character](character-format.md#puppet-characters-) is drawn from the nijilive model of its frozen version, `puppet/model.inp`, instead of its layers.
`animonio compose` converts the model into `puppet/model.json`, which holds the nodes, the parts in drawing order with their meshes, and every parameter with its bindings, and cuts the texture of every part down to the pixels its mesh uses, under `puppet/textures/`.
`player.js` draws every puppet on a canvas of the character's canvas size with [PixiJS](https://pixijs.com/) 8.23.0, which travels with the composition as `pixi/pixi.min.js` with its MIT license as `pixi/mit.txt`.

- Before the first frame, the page loads every model and texture behind the HyperFrames `buildReady` hook and draws every puppet once, so no frame waits for a file or a shader.
- For every frame, `player.js` sets each parameter from the frame data, adds up the vertex offsets and node moves of every binding, multiplies the opacities, and draws the parts back to front with WebGL.
- A part is drawn in front of another when the sum of the `zsort` values from the root to it is lower, as in nijilive; parts of equal depth keep the order of the tree.
- A node turns its parts about its own position: its `rot.y` squashes them across and its `rot.x` up and down by the cosine of the angle, and its `rot.z` turns them in the picture.
- The model spans 1000 units across and down the canvas, with its origin at the bottom left corner and y growing downwards, as [image2live2d](https://github.com/Wzhang3912/image2live2d) writes it.
- Physics is off: a parameter that a `SimplePhysics` node would drive keeps its default, so every frame depends only on its frame number.

The frame data drives these parameters when the model has them; every other parameter keeps its default.

| Parameter | Driven by |
|---|---|
| `ParamMouthOpenY` and `ParamMouthForm` | The shape of the line's mouth cue while the puppet speaks, as the table below sets them, and shape `X` otherwise |
| `ParamEyeLOpen` and `ParamEyeROpen` | 1, and 0 for every blink of the [blink schedule](#characters-) |
| `ParamBreath` | The breathing schedule, from 0 when it breathes out to 1 when it breathes in |
| `ParamAngleX`, `ParamAngleY`, and `ParamAngleZ` | The element's `head_yaw`, `head_pitch`, and `head_roll` |
| `ParamBodyAngleX`, `ParamBodyAngleY`, and `ParamBodyAngleZ` | The element's `body_yaw`, `body_pitch`, and `body_roll` |

A puppet starts at the element's `turn` and eases to each entry of `turns` over the first 0.4 seconds of its line, at least one frame, slowly at first and last.

| Mouth shape | `ParamMouthOpenY` | `ParamMouthForm` |
|---|---|---|
| `A` | 0 | 0 |
| `B` | 0.2 | 0 |
| `C` | 0.5 | 0.2 |
| `D` | 1 | 0.3 |
| `E` | 0.5 | -0.4 |
| `F` | 0.25 | -1 |
| `G` | 0.1 | 0.4 |
| `H` | 0.4 | 0.2 |
| `X` | 0 | 0 |

## 3D Characters 🧍

A [3D character](character-format.md#3d-characters-) is drawn from the model of its frozen version, `model/character.glb`.
`player.js` loads `figure.js` when one is on screen, and `figure.js` draws it with [Three.js](https://threejs.org/) 0.188.0, which travels with the composition under `three/`, with its MIT license as `three/mit.txt`; `index.html` tells the browser with an import map where the parts of Three.js lie.

- All 3D characters of a scene stand on one ground and are drawn into one picture as large as the video, transparent around them. They cast their shadows on each other, and the nearer one covers the farther one, whatever their order in the project file.
- That picture lies where the first 3D character of the scene comes in the list of elements: elements before it are behind all of them, and elements after it in front.
- `animonio compose` works out where every character is and how it stands in each frame and writes it to `stages/<scene id>.json`, with a value from each frame on that changes it. The browser only draws, so nothing in it decides or remembers anything.
- Every character is drawn at one scale, so a child stays smaller than an adult: at depth 0, 1.4 metres fill the height of the video, seen from slightly above by a camera with a field of view of 26 degrees.
- The feet of a character are at 91 % of the height of the video from the top at depth 0, at 57 % at depth 3, at 48 % at depth 5, and at 38 % at depth 10, so the ground of a background picture has to reach up to where its farthest character stands.
- An `enter` or `exit` animation of the [motion library](#motion-library-) moves the character on its ground plane, fades it with its shadow, and scales it from its feet.
- The light comes from the front, above the character's left shoulder, and falls off in three flat steps over a soft light from all sides. An outline in dark brown runs around every object but the ones whose [shading](character-format.md#groups) leaves it out, and the shadow falls on an invisible ground.
- Before the first frame, the page loads every model behind the HyperFrames `buildReady` hook and draws once, so no frame waits for a file or a shader.
- For every frame, `figure.js` puts every bone, shape key, and group back to rest and sets them again from the frame data, so no frame depends on the one before. It needs neither a GPU nor a network.

| What moves | Driven by |
|---|---|
| The place and the direction of the character | The `go` and `face` of its [acts](project-format.md#acts) |
| The bones and the place of the `hips` | The [action](../guides/writing-actions.md) of the moment, and `idle` when no act names one, which breathes and starts at another time for every character; its [situation](project-format.md#situations) bends it on top of `idle` and `walk`, sets the speed of `walk`, and adds small movements to `idle`; on four legs it does the same with `trot` and `run` as with `walk` |
| `leftEar`, `rightEar`, and `tail1` to `tail4` on four legs | The action, and on top of it the wagging of its situation and small turns of the ears, or `wag` and `tail-still` |
| `jaw` on four legs | The action, and a sound of the character as far as it is loud |
| `neck`, `head`, and the shape keys `look/left` to `look/down` | The action, and on top of it the `look` of the acts, or else the glances of its own |
| The fingers | The action, or the hand shape that an act or a held thing names |
| Shape keys `mouth/a` to `mouth/h` | The mouth cues of the line that the character speaks; shape `X` and silence show the relaxed mouth, which needs no shape key |
| The shape keys of an expression | The `expression` of the acts, or else the feeling of its situation, with a surprise that rises in 0.12 seconds and falls in 0.6 |
| Shape key `eyes/closed` | 1 for every blink of the [blink schedule](#characters-), and 0 otherwise |

### Turning and Looking

- A character turns by stepping with one foot after the other, about 200 degrees a second. It takes the shorter way, but past the viewer when the other way is not much longer, so it does not show its back without need. On four legs it steps with one diagonal pair of paws after the other, about 130 degrees a second.
- The eyes start first and arrive after 0.12 seconds, the head follows within half a second, and the feet leave the ground after 0.15.
- For a `look`, the eyes take up to 20 degrees of the way to the side and 10 up or down, and the neck and the head turn the rest as far as their [limits](character-format.md#bones) allow, at most 60 degrees to a side and 30 up or down on two legs, and 90 and 55 on four. What lies more than 110 degrees to the side of the chest is let go little by little, and what lies more than 150 is not looked at.
- An image or a text lies between the characters and the viewer, 2.2 metres before the camera, so a character that looks at one looks towards the viewer's side.

### Faces

- An expression comes and goes within 0.3 seconds.
- The mouth shapes of a line and the eyelids of a blink go over into each other within 0.04 seconds on either side, which is one frame at 25 or 30 frames per second.
- While a character speaks, its mouth keeps 40 % of the mouth of its expression, and 75 to 100 % whenever its lips close, so a happy character does not look sad between two words. The brows keep the expression at full strength, and the eyes keep it except in a blink.

### Companions

A character on four legs that [follows](project-format.md#following) another one is planned after everybody else in the scene, so it knows where they will be.

- It sets off 0.15 to 0.45 seconds after it has fallen behind, and at once when somebody is about to reach the place where it stands.
- It changes between walk, trot, and run with its speed. It gathers and loses speed little by little, takes corners in a bow, and slows down for tight ones, so that it never turns faster than about 100 degrees a second on its way.
- It chooses the first place beside or behind the other character that it reaches without coming nearer than 5 cm to anybody, and looks 3 seconds ahead for that.
- Two companions play the same action at paces of their own, and every other one with left and right swapped, so they never move in step.

### Outfits and Held Things

- The groups on screen are the ones of the [outfit and accessories](character-format.md#outfits-file-) that the character wears in the scene.
- The composition also holds the model of every thing in a hand, `model/props/<name>.glb` of the frozen version. `figure.js` puts it at the [grip](character-format.md#grips) of its hand, so it moves with every action, and mirrors it for the right hand.

## Environments 🌲

A scene in an [environment](../guides/building-environments.md) is drawn into the same picture as its 3D characters, and that picture lies behind every other element of the scene.
Texts, images, videos, captions, and characters that are not 3D are drawn over it and do not move with the camera.

- `world.js` draws the wall and the ground first, then the shadows, and then the things and the characters, so what is nearer covers what is farther.
- Where two things touch at the same depth, the later one in `environment.yml` shows. Their files are loaded one after the other in that order, so the picture does not depend on which of them loads faster.
- The light of the environment replaces the light from the front above the character's left shoulder. It falls on characters and models in the same three flat steps.
- A shadow is the character or model itself, pressed flat onto the ground along the light. Its edge is therefore as sharp and as smooth as that of the character and does not flicker while anything moves, and shadows that overlap do not get darker.
- An outline is as wide on a thing as on a character at the same distance.
- A clip of the environment is cut into pictures as every [clip](#clips-) is and starts with the scene.
- Models, pictures, and the first pictures of the clips are loaded before the first frame.

### Camera

`animonio compose` works out where the camera is in each frame from the [shots](project-format.md#shots) of the scene and writes it to `stages/<scene id>.json`, with the acting of the characters.
The camera moves to the side, up and down, and back and forth. It never turns, so near things pass faster than far ones and upright things stay upright.

| Frame | Upper edge of what it shows | Lower edge |
|---|---|---|
| `wide` | The hair or the top of a thing, at 12 % of the height of the video or lower | The feet at 88 %, or at 80 % with burned-in captions |
| `medium` | The hair at 10 % | 36 % of the height of the character, 10 % on four legs, at the lower edge of the video |
| `close` | The hair at 10 % | 54 % of the height of the character, 30 % on four legs, at the lower edge of the video |

- What is shown keeps 5 % of the width of the video free at each side, so a subject that is broad moves the camera back.
- With several subjects, the highest one sets the upper edge and the lowest one the lower.
- A move starts and ends softly. A camera that follows is smoothed over 0.4 seconds to each side, so it does not bob with the steps.

## Motion Library ✨

An element's `enter` animation plays over its first half second on screen, and its `exit` animation over its last half second; when the element is on screen for less than a second, both share its time equally.
Every animation is a pure function of its progress from 0 to 1, eased out on entry and in on exit, and each exit animation plays its enter animation backwards.

| Enter | Exit | Motion |
|---|---|---|
| `fade-in` | `fade-out` | Opacity between 0 and 1 |
| `rise` | `sink` | Opacity between 0 and 1 while moving 6 % of the video height up into place, or down out of it |
| `slide-in-left` | `slide-out-left` | Sliding one video width in from the left, or out to the left |
| `slide-in-right` | `slide-out-right` | Sliding one video width in from the right, or out to the right |
| `pop-in` | `pop-out` | Opacity between 0 and 1 while scaling between 60 % and full size |

## Fonts 🔤

- Every text and caption is set in Noto Sans Regular 2.015 from the composition's own `fonts/` directory; its SIL Open Font License travels with it as `fonts/ofl.txt`.
- The style names no other font family, and `animonio compose` refuses text that the font cannot draw, so no text falls back to a system font.
- Noto Sans covers the Latin, Greek, and Cyrillic scripts.

## Determinism Check 🔒

`make test-lint` fails when a composition source under `src/animonio/stages/compose/` uses `Date`, `Math.random`, `setTimeout`, `setInterval`, `requestAnimationFrame`, a CSS `transition`, or a CSS `animation`.
The files of PixiJS and Three.js are no source of animonio and are not scanned; `make test-lint` fails instead when the SHA-256 of one differs from the release that it pins, 8.23.0 and 0.188.0, and the compositions never start the PixiJS ticker or a Three.js animation loop, so both draw only when `player.js` asks them to.
