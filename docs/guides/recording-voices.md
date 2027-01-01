# Recording Lines Yourself 🎤

A line can play a recording of a real voice instead of asking the speech engine.
This page records one line of an example.
It needs the stack of the [quick start](start/quick-start.md) and `WORKSPACE`, which names your [workspace](workspaces.md).

## Your First Recording ✏️

1. Copy an example:

   ```bash
   cp --recursive $WORKSPACE/projects/speaking-dummy $WORKSPACE/projects/my-voice
   ```

2. Say this sentence into a phone or a microphone, and save it as one file: "Hello, I am the dummy, and I am made of wood."
   A quiet room and a short distance to the microphone help more than an expensive one.
3. Copy the file into the folder of the project, here as `meadow-1.m4a`. WAV, MP3, FLAC, Ogg, and the sound of a video work as well.

   ```bash
   mkdir $WORKSPACE/projects/my-voice/recordings
   cp <your file> $WORKSPACE/projects/my-voice/recordings/meadow-1.m4a
   ```

4. In `$WORKSPACE/projects/my-voice/project.yml`, say who speaks. Put this above `scenes`:

   ```yaml
   people:
     ann: {name: Ann Miller, agreed_to: My first film}
   ```

5. Name the file in the line that it belongs to:

   ```yaml
         - id: meadow-1
           speaker: dummy
           text: "Hello, I am the dummy, and I am made of wood."
           recording: {file: recordings/meadow-1.m4a, by: ann}
   ```

6. Render the project:

   ```bash
   make render PROJECT=my-voice
   ```

### Did It Work?

- The line about `speak` ends in `1 recorded`.
- In `$WORKSPACE/videos/my-voice.mp4`, the dummy says the first sentence with your voice and moves its mouth to it. Its other sentences keep the voice of the engine, and all of them are equally loud.
- No warning says [likely bad take](start/problems.md#a-line-is-perhaps-wrong), which would mean that the recording says something else than the `text`.

## Good to Know 💡

- **One file for each line.** Silence at its start and end is cut off by itself.
- **The text stays.** Captions and mouths follow the `text`, so write down what you really say.
- **Ask first.** `agreed_to` records what a person allowed you to do with the recording. Animonio does not check it, but refuses a recording without a person.
- **A new recording** can have the same name. The next render notices it.
- **Noise** gets louder when a voice is quiet. [speech.md](../reference/speech.md#recordings-) says what to do about it, and what else happens to a recording.
