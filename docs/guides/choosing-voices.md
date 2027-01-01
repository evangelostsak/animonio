# Choosing a Voice 🎙️

The stack speaks with Kokoro-82M, which has 54 voices and runs on every computer.
This page lets you hear some of them and gives one to a character.
It needs the stack of the [quick start](start/quick-start.md) and `WORKSPACE`, which names your [workspace](workspaces.md).

## Hear Some Voices 👂

1. Copy the example without characters:

   ```bash
   cp --recursive $WORKSPACE/projects/narrated-explainer $WORKSPACE/projects/voices
   ```

2. Replace everything in `$WORKSPACE/projects/voices/project.yml` by this. Every voice says one sentence, and the captions name it:

   ```yaml
   format: {width: 640, height: 360, fps: 25}
   voices:
     bella: {engine: speech, model: kokoro, voice: af_bella}
     michael: {engine: speech, model: kokoro, voice: am_michael}
     emma: {engine: speech, model: kokoro, voice: bf_emma}
     slow-george: {engine: speech, model: kokoro, voice: bm_george, settings: {speed: 0.8}}
   assets:
     paper: assets/paper.svg
   captions: {burn_in: true}
   scenes:
     - id: voices
       background: paper
       lines:
         - {id: bella, voice: bella, text: "I am Bella, and this is how I sound."}
         - {id: michael, voice: michael, text: "I am Michael, and this is how I sound."}
         - {id: emma, voice: emma, text: "I am Emma, and this is how I sound."}
         - {id: george, voice: slow-george, text: "I am George, and I speak slowly."}
   ```

3. Render it, and listen to `$WORKSPACE/videos/voices.mp4`:

   ```bash
   make render PROJECT=voices
   ```

4. Give the one that you like to somebody. In `$WORKSPACE/projects/speaking-dummy/project.yml`, change the voice of the dummy:

   ```yaml
   voices:
     dummy: {engine: speech, model: kokoro, voice: bm_george}
   ```

5. Render that project too:

   ```bash
   make render PROJECT=speaking-dummy
   ```

### Did It Work?

In `$WORKSPACE/videos/speaking-dummy.mp4`, the dummy speaks with the other voice.
A name that the engine does not know [stops the render](start/problems.md#a-line-is-not-spoken).

## How a Voice Is Written ✍️

- `voice` is a name from the table below.
- `settings: {speed: 0.8}` lets it speak slower, and a number above 1 faster.
- Two entries under `voices` can use the same name with another speed, for two characters who sound related.
- After a change, only the lines of that voice are spoken again.

## Every Voice 📋

The first letter of a name stands for the language, the second for a female (`f`) or male (`m`) voice.

| Language | Female | Male |
|---|---|---|
| American English | `af_alloy`, `af_aoede`, `af_bella`, `af_heart`, `af_jessica`, `af_kore`, `af_nicole`, `af_nova`, `af_river`, `af_sarah`, `af_sky` | `am_adam`, `am_echo`, `am_eric`, `am_fenrir`, `am_liam`, `am_michael`, `am_onyx`, `am_puck`, `am_santa` |
| British English | `bf_alice`, `bf_emma`, `bf_isabella`, `bf_lily` | `bm_daniel`, `bm_fable`, `bm_george`, `bm_lewis` |
| Spanish | `ef_dora` | `em_alex`, `em_santa` |
| French | `ff_siwis` | |
| Hindi | `hf_alpha`, `hf_beta` | `hm_omega`, `hm_psi` |
| Italian | `if_sara` | `im_nicola` |
| Japanese | `jf_alpha`, `jf_gongitsune`, `jf_nezumi`, `jf_tebukuro` | `jm_kumo` |
| Brazilian Portuguese | `pf_dora` | `pm_alex`, `pm_santa` |
| Mandarin Chinese | `zf_xiaobei`, `zf_xiaoni`, `zf_xiaoxiao`, `zf_xiaoyi` | `zm_yunjian`, `zm_yunxi`, `zm_yunxia`, `zm_yunyang` |

Only English is tested.
The stack also listens to every line to time its words, and the model that it uses for that knows only English, so captions in another language come out wrong.

## Other Voices 🗣️

- You can [record lines yourself](recording-voices.md).
- An [engines file](../reference/speech.md#engines-) can name any speech engine with the same API as OpenAI's.
