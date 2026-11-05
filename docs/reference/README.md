# Reference 📖

Reference pages describe the file formats Animonio reads and what each stage does with them.

- [commands.md](../commands.md): every Make target with its variables, and every `animonio` command with its options.
- [project-format.md](project-format.md): every field of a project file, with its type, default, and a complete example.
- [character-format.md](character-format.md): the character directory, its layer contract, `character.yml`, frozen versions with their manifest, recipes with the parts library they are built from, and generated characters with `generation.yml` and `draft.yml`.
- [speech.md](speech.md): `animonio speak`, the engines file, the take cache, `takes.json`, silence trimming, and recordings of real voices.
- [timeline.md](timeline.md): `animonio timeline`, the layout rules for lines and scenes, and `timeline.json`.
- [captions.md](captions.md): `animonio captions`, the transcript cache, word alignment and bad takes, `words.json`, and the SRT and WebVTT files.
- [lipsync.md](lipsync.md): `animonio lipsync`, which lines get mouth cues, the pinned Rhubarb release and its options, the cue cache, and the cue files.
- [composition.md](composition.md): `animonio compose`, the composition directory, how characters and elements are drawn, the motion library, the bundled font, and the determinism check.
- [video.md](video.md): `animonio video`, the renderer port and its contract tests, the pinned HyperFrames release and its options, the tools of the `app` image, and the rendered video.
- [mix.md](mix.md): `animonio mix`, the voice chain, the music bed and its ducking, loudness normalisation, the voice margins, and the stems and mix files.
- [verify.md](verify.md): `animonio verify` and its checks of streams, loudness, speech, and determinism, and `animonio sheet` with its contact sheet.
- [render.md](render.md): `animonio render` and `make render`, the stages and their keys, `--from`, the files next to the MP4, the report, failures, and the work directory.
- [workflows/README.md](../../workflows/README.md): `animonio generate`, the declaration format of an image generation workflow, and the committed workflows next to it.
