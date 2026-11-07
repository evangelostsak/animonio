# Captions 💬

`animonio captions` times every word of every take and writes SRT and WebVTT captions whose words appear when they are spoken.
It transcribes each take through the OpenAI-compatible `POST /v1/audio/transcriptions` API with word timestamps, aligns the heard words to the script, and places the cues on the [timeline](timeline.md).

## Command 🛠️

```text
$ animonio captions --engines engines.yml --work build/intro project.yml
build/intro/captions.srt, build/intro/captions.vtt: 2 transcribed, 0 from the cache
```

- `--engines` names the [engines file](speech.md#transcription-), whose `transcription` entry picks the engine and model, and `--work` names the work directory that `animonio speak` and `animonio timeline` filled.
- The command needs a take in `takes.json` and a span in `timeline.json` for every line, and names the command to run when one is missing.
- A take that cannot be transcribed, or whose answer holds no word timestamps, fails the run with a message that names the line and the engine URL.
- A take whose word error rate is above `max_word_error_rate` is reported as a likely bad take, with what the engine heard, and the run still writes the captions.

```text
$ animonio captions --engines engines.yml --work build/intro project.yml
project.yml: line intro-2: likely bad take, word error rate 0.43 above 0.30, heard 'Max will show you how in voices walk.'
build/intro/captions.srt, build/intro/captions.vtt: 0 transcribed, 2 from the cache
```

speaches answers HTTP 404 for a model it has not downloaded yet; `POST /v1/models/<model id>` on the engine downloads it.

## Work Directory 🗂️

```text
build/intro/
├── cache/transcripts/<key>.json
├── words.json
├── captions.srt
└── captions.vtt
```

- `cache/transcripts/` holds every answer of the transcription engine, named by the SHA-256 key of the take's content, the transcription engine and model name, the engine model id, and the language.
- A take whose key is in the cache sends no request, so a second run with unchanged takes needs no engine.
- `words.json` maps every line id, in playing order, to what the engine heard, the take's word error rate, and the start and end of every script word in seconds from the start of its take.

```json
{
  "intro-1": {
    "heard": "Hi, I am Max.",
    "word_error_rate": 0.0,
    "words": [
      {
        "text": "Hi,",
        "start": 0.0,
        "end": 0.24
      },
      {
        "text": "I",
        "start": 0.3,
        "end": 0.38
      },
      {
        "text": "am",
        "start": 0.42,
        "end": 0.6
      },
      {
        "text": "Max.",
        "start": 0.66,
        "end": 1.1
      }
    ]
  }
}
```

## Alignment 🎯

The [alignment section](project-format.md#alignment-) of the project file sets the language and the limit for bad takes.

- The script words of a line are its text split at spaces; punctuation that stands alone joins the word before it, or the word after it at the start of the line.
- Script words and heard words are compared without case and punctuation and matched in order, so the captions keep the script's spelling even when the engine hears a word differently.
- A script word takes the time of the word heard for it; a word heard as several words spans all of them, and words heard as one share its time evenly.
- Script words that the engine did not hear share the time between the words around them evenly, and heard words that are not in the script time nothing.
- The word error rate adds up, for every stretch where the script and the heard words differ, the larger of their two word counts, and divides the sum by the number of script words.
- `language` is passed to the engine; without it, the engine detects the language of each take.

## Caption Files 📄

The [captions section](project-format.md#captions-) of the project file sets the layout.

- Every line gets its own cues, and its words fill rows of at most `max_chars_per_line` characters in order; a word longer than a row is cut into row-wide pieces.
- At most `max_lines_per_cue` rows make one cue.
- A cue starts when its first word is spoken and lasts until the next cue of its line starts; the last cue of a line lasts until the line ends on the timeline, and no cue leaves its line.
- `captions.srt` numbers its cues and writes times as `HH:MM:SS,mmm`; `captions.vtt` starts with `WEBVTT`, writes times as `HH:MM:SS.mmm`, and escapes `&`, `<`, and `>`.

```text
1
00:00:00,400 --> 00:00:01,400
Hi, I am Max.

2
00:00:02,200 --> 00:00:02,700
Bye for now.
```
