# Speech 🎙️

`animonio speak` turns every dialogue line of a project file into a take: a mono 16-bit WAV file trimmed of silence, with its duration listed in `takes.json`.
A speech engine speaks the line, or a [recording](#recordings-) of a real voice does.
It reaches speech engines only through the OpenAI-compatible `POST /v1/audio/speech` API, and the engines file says where each engine runs, so swapping an engine or a model changes no code.

## Command 🛠️

```text
$ animonio speak --engines engines.yml --work build/intro project.yml
build/intro/takes.json: 2 synthesised, 0 from the cache
```

- `--engines` names the [engines file](#example-), and `--work` names the [work directory](#work-directory-), which is created when it is missing.
- The command checks the project file and the engines file, and that every voice names a configured engine and one of its models, before it sends any request.
- A line whose engine cannot be reached, refuses the request, breaks off the take, or answers with anything but a mono 16-bit PCM WAV file fails the run with a message that names the line, the voice id, and the engine URL.

```text
$ animonio speak --engines engines.yml --work build/intro project.yml
project.yml: line intro-1: voice 'narrator' at http://speech:8000: cannot reach the engine: Connection refused
```

- The report ends in `, 1 recorded` when a line has a recording, and a recording that cannot be used fails the run with the id of its line and its path.

speaches answers HTTP 404 for a model it has not downloaded yet; `POST /v1/models/<model id>` on the engine downloads it.

## Work Directory 🗂️

```text
build/intro/
├── cache/
│   ├── recordings/<line id>.wav
│   └── speech/<key>.wav
├── takes/<line id>.wav
└── takes.json
```

- `cache/speech/` holds every take as the engine returned it, named by the SHA-256 key of the line's text and its voice's engine, model, engine model id, voice name, and settings.
- A line whose key is in the cache sends no request, so a second run with unchanged lines needs no engine, and editing one line synthesises only that line again.
- `cache/recordings/` holds every [recording](#recordings-) after its conversion, before silence trimming.
- `takes/` holds each line's take after silence trimming, as a mono 16-bit WAV file at the engine's sample rate, or at 48 kHz for a recording.
- `takes.json` maps every line id, in playing order, to its take and its duration in seconds.

```json
{
  "intro-1": {
    "take": "takes/intro-1.wav",
    "duration": 1.236
  }
}
```

## Silence Trimming ✂️

The [speech section](project-format.md#speech-) of the project file sets how every take is trimmed:

- A sample quieter than `silence_dbfs` counts as silent.
- The silence before the first and after the last sound of a take is removed.
- A pause inside a take that is longer than `max_pause` keeps only its first `max_pause` seconds.
- A take with no sound above `silence_dbfs` fails the run.

## Recordings 🎤

A line can play a recording of a real voice instead of asking an engine:

```yaml
people:
  ann: {name: Ann Miller, agreed_to: Videos about our garden}
scenes:
  - id: garden
    lines:
      - {id: garden-1, speaker: dummy, text: "Look, the roses are back.", recording: {file: recordings/garden-1.m4a, by: ann}}
```

1. Record one file for each line, in a quiet room and close to the microphone.
2. Put the files into the folder of the project, for example into `recordings/` next to `project.yml`.
3. Name each file in the [recording](project-format.md#recordings) of its line, with the [person](project-format.md#people-) who speaks.

- **Any format** that FFmpeg reads works, also stereo and the sound of a video from a phone. The recording becomes a mono 16-bit WAV file at 48 kHz.
- **Level:** it is brought to -23 LUFS, or as close as its peaks allow below -1 dBTP, before it is trimmed like every take. The [mix](mix.md#voice-) then makes all lines equally loud.
- **Background noise** gets louder with a quiet voice. If the start and the end of a recording are not trimmed, raise `silence_dbfs` in the [speech section](project-format.md#speech-), for example to -40.
- **The words** are checked by [animonio captions](captions.md) like those of an engine, which reports a recording that says something else than the `text` of its line.
- **A new recording** under the same name is noticed by [animonio render](render.md), which runs the later stages again and asks no speech engine for the other lines.

A project with recordings needs FFmpeg, which the `app` image ships.

## Example 📄

This engines file sets every field of the format.
To start your own, copy [examples/engines.yml](../../examples/engines.yml), which holds only what `animonio speak` and `animonio captions` need.

```yaml
engines:
  speech:
    url: http://speech:8000
    timeout: 120
    models:
      kokoro: speaches-ai/Kokoro-82M-v1.0-ONNX
      whisper: Systran/faster-distil-whisper-small.en
transcription: {engine: speech, model: whisper}
generation: {url: http://comfyui:8188, timeout: 600}
assistant: {url: http://llm:11434, model: qwen3:4b, timeout: 1800, retries: 2}
cubism: false
```

The engines file follows the same YAML rules as a project file: unknown fields, values of the wrong YAML type, and repeated keys are rejected.

## Engines 🔌

| Field | Type | Default | Description |
|---|---|---|---|
| `engines` | mapping of id to [Engine](#engine-), at least one | required | Speech engines by the id that voices name. |
| `transcription` | [Transcription](#transcription-) | `null` | Engine and model that time the words of every take; null means animonio captions cannot run. |
| `generation` | [Generation](#generation-) | `null` | ComfyUI service that runs image generation workflows; null means animonio generate cannot run. |
| `assistant` | [Assistant](#assistant-) | `null` | Ollama service that turns descriptions into suggestions; null means animonio character describe cannot run. |
| `cubism` | `true` or `false` | `false` | Whether animonio character rig also writes every puppet as Live2D model JSON for Live2D's Cubism runtime. |

## Engine ⚙️

| Field | Type | Default | Description |
|---|---|---|---|
| `url` | `http://<host>[:<port>][/<path>]` | required | Base URL of the engine, which the API paths such as /v1/audio/speech are appended to. |
| `timeout` | number above 0, at most 3600 | required | Seconds one take may take before the run fails. |
| `models` | mapping of model name to one word, at least one | required | Engine model id for each model name that voices use. |

## Transcription 📝

[animonio captions](captions.md) sends every take to this engine and model through the OpenAI-compatible `POST /v1/audio/transcriptions` API.

| Field | Type | Default | Description |
|---|---|---|---|
| `engine` | engine id | required | Id of the engine that transcribes every take. |
| `model` | model name of that engine | required | Model name, among that engine's models, that transcribes. |

## Generation 🖼️

[animonio generate](../../workflows/README.md) runs workflows on this ComfyUI service through its HTTP API and its `/ws` event stream.
The animonio role writes it into the worker's engines file only on hosts where `animonio_gpu` is true.

| Field | Type | Default | Description |
|---|---|---|---|
| `url` | `http://<host>[:<port>][/<path>]` | required | Base URL of the ComfyUI service, which the API paths such as /prompt are appended to. |
| `timeout` | number above 0, at most 86400 | required | Seconds one generation job may take, from submitting the workflow to its last image, before the run fails. |

## Assistant 💬

[animonio character describe](character-format.md#character-assistant-) asks this Ollama service for a recipe or a generation brief through its `POST /api/chat` API, with the answer constrained by a JSON Schema, temperature 0, and a seed.
The model reasons before it answers, which keeps the parts and colours that the text names where they belong but takes minutes on a CPU, so `timeout` allows for that.
Ollama unloads the model after every answer, because an answer computed on the cached prompt of the one before can differ in a single token from the same answer computed afresh; loading it again takes seconds.
The animonio role writes it into the worker's engines file only on hosts where `animonio_llm_enabled` is true.

| Field | Type | Default | Description |
|---|---|---|---|
| `url` | `http://<host>[:<port>][/<path>]` | required | Base URL of the Ollama service, which the API path /api/chat is appended to. |
| `model` | one word | required | Ollama model that writes the suggestions. |
| `timeout` | number above 0, at most 86400 | required | Seconds one answer of the model may take before the run fails. |
| `retries` | integer, 0 to 10 | required | Further answers asked for after one that does not fit, before failing. |
