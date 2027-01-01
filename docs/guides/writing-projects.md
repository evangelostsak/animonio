# Writing a Project 🎬

A project is a folder with the file `project.yml`, which says what happens in one film.
This page changes an example into a film of your own.
It needs the stack of the [quick start](start/quick-start.md) and `WORKSPACE`, which names your [workspace](workspaces.md).

## Your First Own Film ✏️

1. Copy an example. The name of the folder is the name of the film:

   ```bash
   cp --recursive $WORKSPACE/projects/speaking-dummy $WORKSPACE/projects/my-film
   ```

2. Open `$WORKSPACE/projects/my-film/project.yml` in an editor and find the first scene:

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

3. Change what the dummy says in the two `text` fields of `lines`, and the title in the `text` of the element.
4. Let it do something. Replace the line with `type: character` by this:

   ```yaml
         - type: character
           character: dummy
           x: 0.35
           acts:
             - {line: meadow-1, action: wave, look: viewer}
             - {line: meadow-2, expression: happy}
   ```

5. Check the file. Every mistake is named with its place:

   ```bash
   uv run animonio validate --characters $WORKSPACE/characters --environments $WORKSPACE/environments --workspace $WORKSPACE $WORKSPACE/projects/my-film/project.yml
   ```

6. Render it:

   ```bash
   make render PROJECT=my-film
   ```

### Did It Work?

Open `$WORKSPACE/videos/my-film.mp4`.
The dummy says your sentences, waves during the first one, and smiles during the second.
If something else happened, look it up in [Problems](start/problems.md).

## The Parts of a Project 🧩

| Part | What it says |
|---|---|
| `format` | How large the picture is, and how many frames a second has |
| `voices` | [Who speaks](choosing-voices.md) |
| `characters` | Who plays, as a frozen version such as `dummy@v2` |
| `assets` | Which pictures, sounds, and clips of the folder the film uses |
| `music`, `captions` | What plays in the background, and whether words are shown in the picture |
| `scenes` | What happens, one scene after the other |

A scene lasts as long as its lines, and `hold` adds a pause after one.
You never write down when something happens: `line: meadow-1` means "when this line starts", so everything moves along when you change a sentence.

## More to Copy 📚

| To see how | Copy | Read |
|---|---|---|
| Characters walk and look at each other | `walking-dummies` | [Acts](../reference/project-format.md#acts) |
| A scene happens in a place, and the camera moves | `forest-walk` | [Shots](../reference/project-format.md#shots) |
| Birds, steps, and other sounds are heard | `forest-walk` | [Sounds](../reference/project-format.md#sounds) |
| Companions follow somebody | `forest-companions` | [Following](../reference/project-format.md#following) |
| A film needs no characters | `narrated-explainer` | [Elements](../reference/project-format.md#elements-) |

[project-format.md](../reference/project-format.md) lists every field.
An editor that knows JSON Schema checks the file while you write when its first line is `# yaml-language-server: $schema=<folder of Animonio>/schema/project.schema.json`.
