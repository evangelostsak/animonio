# Open-Source Tool Survey 🔎

This page records the tools evaluated for Animonio, with their license, activity, and verdict.
Animonio is open source under the `AGPL-3.0-only` (see [decisions.md](decisions.md#d14-license-boundary-)), so an adopted tool has to allow commercial use and passing it on; [Licenses in the Images](#licenses-in-the-images-) says how everything in the images fits that license.
Activity data (last push, GitHub stars) was read from the GitHub API on 2026-10-22.
License data comes from each repository's license file, README, or model card; where model weights carry a different license than the code, both are listed.
Licenses change between versions, so the license of a pinned version MUST be re-checked when its pin moves.

| Class | Meaning | What it means for Animonio |
|---|---|---|
| P | Permissive (MIT, Apache-2.0, BSD, ISC) | Allowed, with attribution |
| C | Copyleft (GPL, LGPL, MPL, AGPL) | Allowed, as a program of its own where the version of its license does not fit the AGPL 3.0 |
| NC | Non-commercial or research-only terms | Only an optional service that is off by default |
| SA | Source-available or custom terms | Only an optional service that is off by default, after its user has accepted the terms |

| Verdict | Meaning |
|---|---|
| Adopt | Part of the planned system; `make test-lint` fails when its license forbids commercial use or passing it on |
| Option | Planned as an optional engine, a configured addition, or a fallback |
| Watch | Promising; re-evaluate later |
| Reference | Useful to learn from; not a dependency |
| Avoid | Withdrawn, inactive, or a poor fit |

## Text-to-Speech 🎙️

| Project | License (code / weights) | Class | Last push | Stars | Verdict | Notes |
|---|---|---|---|---|---|---|
| [speaches-ai/speaches](https://github.com/speaches-ai/speaches) | MIT | P | 2026-10-21 | 3.7k | Adopt | OpenAI-compatible server for Kokoro and Piper TTS plus faster-whisper STT; CPU and GPU |
| [hexgrad/kokoro](https://github.com/hexgrad/kokoro) (Kokoro-82M) | Apache-2.0 / Apache-2.0 | P | 2025-08-06 | 9.6k | Adopt | CPU engine: 82M parameters, 54 preset voices in 8 languages, no cloning |
| [fishaudio/fish-speech](https://github.com/fishaudio/fish-speech) (Drama 3, S2-Pro) | Fish Audio Community License / Research License for S2-Pro | NC | 2026-10-14 | 33.4k | Option | Top open-weight model in public speech arenas; multilingual cloning, inline emotion tags, multi-speaker; served by SGLang-Omni or vLLM-Omni; GPU |
| [resemble-ai/chatterbox](https://github.com/resemble-ai/chatterbox) | MIT / MIT | P | 2026-07-21 | 27.1k | Option | Natural narration; zero-shot cloning; Multilingual V3 (23 languages), Turbo (350M), Nano (110M, 3x real time on 8 CPU cores); Perth watermark |
| [devnen/Chatterbox-TTS-Server](https://github.com/devnen/Chatterbox-TTS-Server) | MIT | P | 2026-05-26 | 1.5k | Option | OpenAI-compatible server for Chatterbox |
| [OpenBMB/VoxCPM](https://github.com/OpenBMB/VoxCPM) (VoxCPM2) | Apache-2.0 / Apache-2.0 | P | 2026-10-08 | 39.8k | Option | 2B, 30 languages, voice design and cloning, 48 kHz; vLLM-Omni serves an OpenAI-compatible API |
| [index-tts/index-tts](https://github.com/index-tts/index-tts) (IndexTTS-2.5) | bilibili Model Use License | SA | 2026-09-29 | 24.6k | Option | Cloning with separate emotion control and a 0.5x to 2x duration factor; Chinese, English, Japanese, Spanish, Arabic |
| [OpenMOSS/MOSS-TTSD](https://github.com/OpenMOSS/MOSS-TTSD) | Apache-2.0 | P | 2026-09-06 | 1.4k | Option | Long-form multi-speaker dialogue in one pass, useful for two-character scenes |
| [QwenLM/Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS) | Apache-2.0 / Apache-2.0 | P | 2026-03-17 | 13.9k | Option | 0.6B and 1.7B, 10 languages, voice design, 3 s cloning |
| [SWivid/F5-TTS](https://github.com/SWivid/F5-TTS) | MIT / CC-BY-NC | NC | 2026-10-14 | 15.4k | Option | Fast flow-matching cloning |
| [idiap/coqui-ai-TTS](https://github.com/idiap/coqui-ai-TTS) (XTTS-v2) | MPL-2.0 / Coqui Public Model License | NC | 2026-10-19 | 2.3k | Watch | 17 languages; superseded by newer models |
| [OHF-Voice/piper1-gpl](https://github.com/OHF-Voice/piper1-gpl) | GPL-3.0 | C | 2026-10-17 | 5.9k | Option | Fast CPU voices in many languages, served by speaches; upstream is looking for maintainers |
| [QwenAudio/CosyVoice](https://github.com/QwenAudio/CosyVoice) | Apache-2.0 | P | 2026-05-25 | 24.1k | Watch | Multilingual cloning |
| [boson-ai/higgs-audio](https://github.com/boson-ai/higgs-audio) | Apache-2.0 | P | 2026-06-05 | 8.4k | Watch | Expressive multi-speaker generation |
| [nari-labs/dia](https://github.com/nari-labs/dia) | Apache-2.0 | P | 2025-11-19 | 19.4k | Watch | English dialogue with nonverbal sounds |
| [SparkAudio/Spark-TTS](https://github.com/SparkAudio/Spark-TTS) | Apache-2.0 / CC-BY-NC-SA | NC | 2025-04-09 | 11.0k | Watch | Low activity |
| [2noise/ChatTTS](https://github.com/2noise/ChatTTS) | AGPL-3.0 / non-commercial | NC | 2026-04-10 | 39.9k | Watch | Conversational Chinese and English |
| [microsoft/VibeVoice](https://github.com/microsoft/VibeVoice) | MIT | P | 2026-10-08 | 54.9k | Avoid | TTS code withdrawn in 2025-09 after misuse; remaining TTS models are research-only |
| [rhasspy/piper](https://github.com/rhasspy/piper) | MIT | P | 2025-08-26 | 11.3k | Avoid | Archived; continued as piper1-gpl |
| [suno-ai/bark](https://github.com/suno-ai/bark), [huggingface/parler-tts](https://github.com/huggingface/parler-tts), [myshell-ai/MeloTTS](https://github.com/myshell-ai/MeloTTS) | MIT, Apache-2.0, MIT | P | 2024 | n/a | Avoid | Inactive since 2024 |

## Rendering and Animation 🎞️

| Project | License | Class | Last push | Stars | Verdict | Notes |
|---|---|---|---|---|---|---|
| [heygen-com/hyperframes](https://github.com/heygen-com/hyperframes) | Apache-2.0 | P | 2026-10-22 | 69.5k | Adopt | Deterministic HTML to MP4 through headless Chromium and FFmpeg; Lottie, CSS, WAAPI, GSAP, Three.js, and custom frame adapters; about 450 catalog blocks; telemetry on by default |
| [airbnb/lottie-web](https://github.com/airbnb/lottie-web) | MIT | P | 2025-09-01 | 32.3k | Adopt | Seekable vector animations for props and effects |
| [pixijs/pixijs](https://github.com/pixijs/pixijs) | MIT | P | 2026-11-27 | 48.9k | Adopt | WebGL renderer that draws puppets inside a composition; 8.23.0 travels with every composition that shows a puppet, with its MIT license |
| [mrdoob/three.js](https://github.com/mrdoob/three.js) | MIT | P | 2026-12-24 | 122.3k | Adopt | WebGL library that draws 3D characters inside a composition (see [decisions.md](decisions.md#d21-3d-characters-)); 0.188.0 travels with every composition that shows one, with its MIT license; read on 2026-12-24 |
| [blender/blender](https://github.com/blender/blender) | GPL-3.0 (most source files GPL-2.0+) | C | 2026-12-23 | 24.2k | Adopt | Builds 3D characters from a script and never runs during a render; its output belongs to whoever made it; `make character-build` runs 5.3.1 as the Python package `bpy`, which needs Python 3.13; read on 2026-12-24 |
| [FFmpeg/FFmpeg](https://github.com/FFmpeg/FFmpeg) | LGPL-2.1+ / GPL builds | C | 2026-10-22 | 65.6k | Adopt | Encoding, muxing, mixing, loudness, probing |
| GSAP | GSAP Standard "No Charge" License | SA | n/a | n/a | Avoid | Not a free license; HyperFrames brings it for its editor, and the `Dockerfile` deletes it (see [decisions.md](decisions.md#d04-motion-library-and-gsap-)) |
| [kaventro/motion-designer](https://github.com/kaventro/motion-designer) | MIT | P | 2026-10-01 | 0.1k | Option | Films from HTML with a seekable time; fallback renderer adapter |
| [remotion-dev/remotion](https://github.com/remotion-dev/remotion) | Remotion License | SA | 2026-10-22 | 66.2k | Option | Free for individuals; React authoring |
| [motion-canvas/motion-canvas](https://github.com/motion-canvas/motion-canvas) | MIT | P | 2026-07-02 | 19.4k | Option | TypeScript generator-based animation |
| [midrender/revideo](https://github.com/midrender/revideo) | MIT | P | 2026-07-15 | 4.1k | Option | Headless-rendering fork of Motion Canvas |
| [ManimCommunity/manim](https://github.com/ManimCommunity/manim) | MIT | P | 2026-10-20 | 41.8k | Option | Python math and diagram animation; a possible scene type later |
| [godotengine/godot](https://github.com/godotengine/godot) | MIT | P | 2026-10-22 | 118.8k | Watch | Movie Maker mode for 3D scenes |
| [Zulko/moviepy](https://github.com/Zulko/moviepy) | MIT | P | 2026-08-26 | 15.0k | Reference | Python compositing; slow for rich motion |
| [mifi/editly](https://github.com/mifi/editly) | MIT | P | 2025-05-12 | 5.5k | Reference | Declarative video editing; low activity |
| [synfig/synfig](https://github.com/synfig/synfig) | GPL-3.0 | C | 2026-10-18 | 2.3k | Reference | 2D vector animation application with a CLI renderer |
| [PyAV-Org/PyAV](https://github.com/PyAV-Org/PyAV) | BSD-3-Clause | P | 2026-10-22 | 3.3k | Option | In-process FFmpeg bindings, only if the CLI is not enough |

## Character Creation: Images 🖼️

| Project | License (code / weights) | Class | Last push | Stars | Verdict | Notes |
|---|---|---|---|---|---|---|
| [Comfy-Org/ComfyUI](https://github.com/Comfy-Org/ComfyUI) | GPL-3.0 | C | 2026-10-22 | 141.9k | Adopt | Generation backend with an HTTP API and versionable workflows |
| [black-forest-labs/flux2](https://github.com/black-forest-labs/flux2) (FLUX.2 [klein] 4B) | Apache-2.0 / Apache-2.0 | P | 2026-03-12 | 2.8k | Adopt | Text to image and single or multi-reference editing in one model; about 8 GB VRAM; sub-second on consumer GPUs |
| [black-forest-labs/flux2](https://github.com/black-forest-labs/flux2) (FLUX.2 [klein] 9B, [dev] 32B) | Apache-2.0 / FLUX Non-Commercial License | NC | 2026-03-12 | 2.8k | Option | Higher quality generation and editing on larger GPUs |
| [QwenLM/Qwen-Image](https://github.com/QwenLM/Qwen-Image) (Qwen-Image-2512, Qwen-Image-Edit-2511) | Apache-2.0 | P | 2026-02-10 | 8.4k | Option | Strong text rendering and identity-preserving edits for expression and pose variants |
| [QwenLM/Qwen-Image-Layered](https://github.com/QwenLM/Qwen-Image-Layered) | Apache-2.0 | P | 2025-12-31 | 2.1k | Option | Decomposes an image into editable RGBA layers |
| [Tongyi-MAI/Z-Image](https://github.com/Tongyi-MAI/Z-Image) | Apache-2.0 | P | 2026-02-09 | 12.1k | Option | Efficient 6B text to image |
| [VectorSpaceLab/OmniGen2](https://github.com/VectorSpaceLab/OmniGen2) | Apache-2.0 | P | 2026-03-20 | 4.1k | Watch | Unified generation and in-context editing |
| [bytedance/UNO](https://github.com/bytedance/UNO), [bytedance/USO](https://github.com/bytedance/USO), [bytedance/DreamO](https://github.com/bytedance/DreamO) | Apache-2.0 | P | 2025 | 1.2k to 1.6k | Watch | Subject and style consistency methods |
| [Tencent-Hunyuan/HunyuanImage-3.0](https://github.com/Tencent-Hunyuan/HunyuanImage-3.0) | Tencent license | SA | 2026-06-23 | 3.3k | Watch | Very large multimodal model |
| [HiDream-ai/HiDream-I1](https://github.com/HiDream-ai/HiDream-I1) | MIT | P | 2025-07-16 | 2.5k | Watch | Low activity |
| [ZhengPeng7/BiRefNet](https://github.com/ZhengPeng7/BiRefNet) | MIT | P | 2026-10-17 | 4.3k | Adopt | High-resolution background removal for character cut-outs |
| [python-pillow/Pillow](https://github.com/python-pillow/Pillow) | MIT-CMU | P | 2026-11-14 | 14.0k | Adopt | Aligns, masks, and encodes the layers of generated characters; read on 2026-11-14 |
| [danielgatis/rembg](https://github.com/danielgatis/rembg) | MIT | P | 2026-10-21 | 25.2k | Option | Background removal CLI and library with several models |
| [facebookresearch/sam2](https://github.com/facebookresearch/sam2) | Apache-2.0 | P | 2026-05-30 | 20.0k | Option | Promptable segmentation for part masks |
| [facebookresearch/sam3](https://github.com/facebookresearch/sam3) | SAM License | SA | 2026-10-14 | 12.1k | Watch | Text-promptable segmentation |
| [visioncortex/vtracer](https://github.com/visioncortex/vtracer) | MIT | P | 2026-10-17 | 7.4k | Option | Raster to SVG tracing for flat-style generated parts |
| [joanrod/star-vector](https://github.com/joanrod/star-vector), [OmniSVG/OmniSVG](https://github.com/OmniSVG/OmniSVG) | Apache-2.0 | P | 2025 to 2026 | 4.6k, 2.6k | Watch | Image or text to SVG with a model |
| [dicebear/dicebear](https://github.com/dicebear/dicebear) | MIT code; styles CC0, CC-BY-4.0, or free-use | P | 2026-10-21 | 9.9k | Option | Parametric avatar styles as a source of recipe parts; Open Peeps style is CC0 |
| [ollama/ollama](https://github.com/ollama/ollama) | MIT | P | 2026-10-22 | 184.3k | Adopt | Local LLM server with JSON-Schema structured outputs for the character assistant |
| [QwenLM/Qwen3](https://github.com/QwenLM/Qwen3) (Qwen3 4B) | Apache-2.0 / Apache-2.0 | P | 2026-01-09 | 27.7k | Adopt | Writes the character assistant's recipes and generation prompts on the CPU; `qwen3:4b` from the Ollama library in Q4_K_M, about 2.5 GB; license read from the model's license layer on 2026-11-17 |
| [mcmonkeyprojects/SwarmUI](https://github.com/mcmonkeyprojects/SwarmUI), [invoke-ai/InvokeAI](https://github.com/invoke-ai/InvokeAI) | MIT, Apache-2.0 | P | 2026-10-22 | 4.7k, 28.8k | Reference | Alternative generation front ends |

## Character Creation: Puppets and Rigs 🎭

| Project | License | Class | Last push | Stars | Verdict | Notes |
|---|---|---|---|---|---|---|
| [shitagaki-lab/see-through](https://github.com/shitagaki-lab/see-through) | Apache-2.0 | P | 2026-10-05 | 4.8k | Option | SIGGRAPH 2026: one anime illustration into up to 23 inpainted, ordered layers; GPU |
| [Wzhang3912/image2live2d](https://github.com/Wzhang3912/image2live2d) | Apache-2.0 | P | 2026-09-07 | 0.05k | Adopt | Rigs layers into a puppet on the CPU with closed-eye swaps and vowel mouth forms; nijilive `.inp` (mature) and Live2D JSON outputs; pinned to a commit archive by its SHA-256; young project |
| [nijigenerate/nijilive](https://github.com/nijigenerate/nijilive) and [nijigenerate/nijigenerate](https://github.com/nijigenerate/nijigenerate) | BSD-2-Clause | P | 2026-10-21 | 0.05k, 0.3k | Adopt | Open puppet format derived from Inochi2D that puppets are stored in; animonio reads it and draws it with its own PixiJS renderer, and nijigenerate opens it for editing |
| [Inochi2D/inochi-creator](https://github.com/Inochi2D/inochi-creator) | BSD-2-Clause | P | 2025-06-16 | 1.2k | Watch | Original open puppet rigging application |
| [guansss/pixi-live2d-display](https://github.com/guansss/pixi-live2d-display) | MIT, needs the proprietary Cubism Core | SA | 2024-08-20 | 1.5k | Option | Live2D models inside PixiJS; parameters can be set per frame |
| [Live2D Cubism SDK](https://www.live2d.com/en/sdk/license/) | Cubism Core: Live2D Proprietary Software License; Cubism Components: Live2D Open Software License | SA | n/a | n/a | Option | Plays the Live2D model JSON that `animonio character rig` writes only where the inventory enables the Cubism runtime; animonio neither ships nor runs Cubism Core; individuals and businesses with annual sales under 10 million yen release content without a fee but accept both agreements when they download the SDK |
| [pkhungurn/talking-head-anime-3-demo](https://github.com/pkhungurn/talking-head-anime-3-demo) | MIT | P | 2023-08-29 | 1.0k | Watch | Poses an anime character from one image with eye, mouth, and head parameters; GPU |
| [pkhungurn/talking-head-anime-4-demo](https://github.com/pkhungurn/talking-head-anime-4-demo) | MIT | P | 2024-03-01 | 0.4k | Avoid | Needs about 30 GPU hours of training per character |
| [facebookresearch/AnimatedDrawings](https://github.com/facebookresearch/AnimatedDrawings) | MIT | P | 2025-09-03 | 12.8k | Watch | Archived; rigs a drawn figure and retargets motion capture onto it |
| [VAST-AI-Research/UniRig](https://github.com/VAST-AI-Research/UniRig) | MIT | P | 2026-06-04 | 1.9k | Watch | Automatic 3D skeleton rigging, for models that no Blender script builds |
| [microsoft/TRELLIS.2](https://github.com/microsoft/TRELLIS.2) | MIT | P | 2026-07-10 | 12.4k | Watch | Image to 3D asset, for models that no Blender script builds |
| [pixiv/three-vrm](https://github.com/pixiv/three-vrm) | MIT | P | 2026-12-22 | 2.4k | Option | Loads characters in the VRM format into Three.js; 3.7.0 drew a sample character with identical frames in any order; not needed for models that a Blender script builds; read on 2026-12-24 |

## Character Creation: Talking Portraits 🗣️

| Project | License | Class | Last push | Stars | Verdict | Notes |
|---|---|---|---|---|---|---|
| [meituan-longcat/LongCat-Video](https://github.com/meituan-longcat/LongCat-Video) (LongCat-Video-Avatar 1.5) | MIT | P | 2026-05-27 | 9.2k | Option | Audio-driven video from one image; generalises to anime and stylised characters; Whisper-based lip sync; 8-step distilled |
| [MeiGen-AI/InfiniteTalk](https://github.com/MeiGen-AI/InfiniteTalk) | Apache-2.0 | P | 2026-05-22 | 8.1k | Option | Unlimited-length talking video at 480p or 720p; low-VRAM modes |
| [MeiGen-AI/MultiTalk](https://github.com/MeiGen-AI/MultiTalk) | Apache-2.0 | P | 2026-05-22 | 3.0k | Option | Several characters talking in one shot |
| [antgroup/echomimic_v3](https://github.com/antgroup/echomimic_v3) | Apache-2.0 | P | 2026-03-18 | 1.1k | Option | 1.3B parameters, the lightest portrait model here |
| [Wan-Video/Wan2.2](https://github.com/Wan-Video/Wan2.2) (S2V-14B, Animate-14B) | Apache-2.0 | P | 2026-09-21 | 18.1k | Watch | Speech to video and character animation; large GPUs |
| [KlingAIResearch/LivePortrait](https://github.com/KlingAIResearch/LivePortrait) | MIT code, InsightFace models non-commercial | NC | 2026-06-01 | 19.3k | Option | Expression retargeting onto a still portrait, including animals and anime |
| [Francis-Rings/StableAvatar](https://github.com/Francis-Rings/StableAvatar) | MIT | P | 2026-09-25 | 1.3k | Watch | Long audio-driven avatar video |
| [Fantasy-AMAP/fantasy-talking](https://github.com/Fantasy-AMAP/fantasy-talking), [bytedance/X-Portrait](https://github.com/bytedance/X-Portrait), [fudan-generative-vision/hallo3](https://github.com/fudan-generative-vision/hallo3) | Apache-2.0, Apache-2.0, MIT | P | 2025 to 2026 | 0.5k to 1.6k | Watch | Alternative portrait animators |
| [bytedance/LatentSync](https://github.com/bytedance/LatentSync), [TMElyralab/MuseTalk](https://github.com/TMElyralab/MuseTalk), [Rudrabha/Wav2Lip](https://github.com/Rudrabha/Wav2Lip) | Apache-2.0, MIT, research-only | P, P, NC | 2025 | 6.2k to 13.3k | Watch | Lip sync on existing video |
| [Doubiiu/ToonCrafter](https://github.com/Doubiiu/ToonCrafter) | Apache-2.0 | P | 2025-03-19 | 6.0k | Watch | Generative in-betweening of cartoon keyframes |
| [OpenTalker/SadTalker](https://github.com/OpenTalker/SadTalker) | unclear | SA | 2024-06-26 | 14.1k | Avoid | Inactive since 2024 |

## Generated Shots 🎥

License and activity data in this table was read on 2026-12-23.

| Project | License (code / weights) | Class | Last push | Stars | Verdict | Notes |
|---|---|---|---|---|---|---|
| [leejet/stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp) | MIT | P | 2026-12-22 | 8.4k | Adopt | Runs image and video models through Vulkan, CUDA, or the CPU; offloads weights to RAM for cards with 8 GB; HTTP server with a job queue |
| [hao-ai-lab/FastVideo](https://github.com/hao-ai-lab/FastVideo) (FastWan 2.2 TI2V 5B) | Apache-2.0 / Apache-2.0 | P | 2026-12-09 | 4.9k | Adopt | Wan 2.2 5B distilled to three steps; text or image to video |
| [xinntao/Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) | BSD-3-Clause | P | 2024-08-06 | 38.3k | Option | Upscales frames; stable-diffusion.cpp loads ESRGAN models |
| [nihui/rife-ncnn-vulkan](https://github.com/nihui/rife-ncnn-vulkan) | MIT | P | 2024-01-02 | 1.2k | Option | Generates in-between frames through Vulkan; low activity |

## Speech Alignment, Lip Sync, and Audio 🔊

| Project | License | Class | Last push | Stars | Verdict | Notes |
|---|---|---|---|---|---|---|
| [DanielSWolf/rhubarb-lip-sync](https://github.com/DanielSWolf/rhubarb-lip-sync) | MIT | P | 2026-06-16 | 2.7k | Adopt | Mouth cues (shapes A to F, optional G, H, X) from audio plus dialog text, CPU |
| [SYSTRAN/faster-whisper](https://github.com/SYSTRAN/faster-whisper) | MIT | P | 2026-10-16 | 26.0k | Adopt | Word timestamps, served by speaches |
| [m-bain/whisperX](https://github.com/m-bain/whisperX) | BSD-2-Clause | P | 2026-10-18 | 24.8k | Option | Phoneme-level forced alignment |
| [MontrealCorpusTools/Montreal-Forced-Aligner](https://github.com/MontrealCorpusTools/Montreal-Forced-Aligner) | MIT | P | 2026-10-08 | 1.9k | Option | Heavyweight forced aligner |
| [ace-step/ACE-Step-1.5](https://github.com/ace-step/ACE-Step-1.5) | MIT | P | 2026-10-11 | 13.9k | Option | Original background music from a prompt; about 11 GB of models |
| [librosa/librosa](https://github.com/librosa/librosa) | ISC | P | 2026-10-06 | 8.7k | Option | Tempo and beat detection |
| [jianfch/stable-ts](https://github.com/jianfch/stable-ts) | MIT | P | 2026-05-30 | 2.3k | Avoid | Archived |

## End-to-End Pipelines 🧪

Animonio learns from these projects but depends on none.

| Project | License | Class | Last push | Stars | Verdict | Notes |
|---|---|---|---|---|---|---|
| [calesthio/OpenMontage](https://github.com/calesthio/OpenMontage) | AGPL-3.0 | C | 2026-10-16 | 70.7k | Reference | Agentic production with 12 pipelines; mostly paid generation providers |
| [harry0703/MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo) | MIT | P | 2026-10-21 | 133.9k | Reference | Stock-footage shorts with TTS and subtitles; FastAPI plus task pattern |
| [HBAI-Ltd/Toonflow-app](https://github.com/HBAI-Ltd/Toonflow-app) | MIT | P | 2026-10-20 | 18.9k | Reference | AI short drama and motion comics, including character asset management |
| [HKUDS/ViMax](https://github.com/HKUDS/ViMax) | MIT | P | 2026-09-30 | 12.7k | Reference | Agentic video generation |
| [deepbeepmeep/WanGP](https://github.com/deepbeepmeep/WanGP) | custom | SA | 2026-10-22 | 10.9k | Reference | Low-VRAM runner for Wan, LTX, Qwen-Image, and talking models |
| [Huanshere/VideoLingo](https://github.com/Huanshere/VideoLingo) | Apache-2.0 | P | 2026-09-30 | 18.9k | Reference | Subtitle segmentation and dubbing |
| [TIGER-AI-Lab/TheoremExplainAgent](https://github.com/TIGER-AI-Lab/TheoremExplainAgent) | MIT | P | 2025-07-27 | 1.5k | Reference | Agent-generated Manim explainers |

## Service Infrastructure 🧱

| Project | License | Class | Last push | Stars | Verdict | Notes |
|---|---|---|---|---|---|---|
| [fastapi/fastapi](https://github.com/fastapi/fastapi) | MIT | P | 2026-10-21 | 103.4k | Adopt | HTTP API with generated OpenAPI |
| [pydantic/pydantic](https://github.com/pydantic/pydantic) | MIT | P | 2026-10-22 | 29.1k | Adopt | Project and character models, JSON Schema |
| [procrastinate-org/procrastinate](https://github.com/procrastinate-org/procrastinate) | MIT | P | 2026-10-21 | 1.4k | Adopt | PostgreSQL-only task queue |
| [sqlalchemy/sqlalchemy](https://github.com/sqlalchemy/sqlalchemy), [sqlalchemy/alembic](https://github.com/sqlalchemy/alembic) | MIT | P | 2026-10-22 | 12.3k, 4.5k | Adopt | Render records and migrations |
| [caddyserver/caddy](https://github.com/caddyserver/caddy) | Apache-2.0 | P | 2026-10-21 | 78.3k | Adopt | Automatic HTTPS |
| [prometheus/client_python](https://github.com/prometheus/client_python) | Apache-2.0 | P | 2026-10-15 | 4.4k | Adopt | `/metrics` endpoint |
| [NVIDIA/nvidia-container-toolkit](https://github.com/NVIDIA/nvidia-container-toolkit) | Apache-2.0 | P | 2026-10-20 | 4.6k | Adopt | GPU access for containers |
| [celery/celery](https://github.com/celery/celery), [rq/rq](https://github.com/rq/rq) | BSD | P | 2026-10-22 | 29.0k, 10.7k | Option | Need Redis or Valkey |
| [valkey-io/valkey](https://github.com/valkey-io/valkey) | BSD-3-Clause | P | 2026-10-22 | 27.5k | Option | If a cache is ever needed |
| [traefik/traefik](https://github.com/traefik/traefik) | MIT | P | 2026-10-22 | 65.3k | Option | Alternative proxy |
| [seaweedfs/seaweedfs](https://github.com/seaweedfs/seaweedfs), [rustfs/rustfs](https://github.com/rustfs/rustfs) | Apache-2.0 | P | 2026-10-22 | 35.7k, 35.2k | Option | S3-compatible storage for multi-host setups |
| [minio/minio](https://github.com/minio/minio) | AGPL-3.0 | C | 2026-04-24 | 61.3k | Avoid | Archived; source-only community edition |
| [temporalio/temporal](https://github.com/temporalio/temporal) | MIT | P | 2026-10-22 | 23.9k | Avoid | Too heavy for one host |

## Build, Test, and Deploy Tooling 🛠️

| Project | License | Class | Last push | Stars | Verdict | Notes |
|---|---|---|---|---|---|---|
| [ansible/ansible](https://github.com/ansible/ansible) | GPL-3.0 | C | 2026-10-22 | 71.1k | Adopt | Controller, inside the controller image |
| [ansible-collections/community.docker](https://github.com/ansible-collections/community.docker) | GPL-3.0 | C | 2026-10-22 | 0.3k | Adopt | `docker_compose_v2` module |
| [ansible-collections/community.library_inventory_filtering](https://github.com/ansible-collections/community.library_inventory_filtering) | GPL-3.0 | C | 2026-12-24 | 4 | Adopt | Dependency of `community.docker` |
| [ansible/ansible-lint](https://github.com/ansible/ansible-lint) | GPL-3.0 | C | 2026-10-22 | 3.9k | Adopt | Role and playbook lint |
| [pytest-dev/pytest-testinfra](https://github.com/pytest-dev/pytest-testinfra) | Apache-2.0 | P | 2026-07-20 | 2.5k | Adopt | Host probes in deploy tests |
| [ansible/molecule](https://github.com/ansible/molecule) | MIT | P | 2026-10-22 | 4.2k | Reference | Role test harness; the controller container covers this |
| [HypothesisWorks/hypothesis](https://github.com/HypothesisWorks/hypothesis) | MPL-2.0 | C | 2026-10-22 | 9.1k | Adopt | Property-based tests |
| [astral-sh/uv](https://github.com/astral-sh/uv), [astral-sh/ruff](https://github.com/astral-sh/ruff) | Apache-2.0 or MIT, MIT | P | 2026-10-22 | 91.0k, 50.2k | Adopt | Environments, lock file, lint, format |
| [python/mypy](https://github.com/python/mypy) | MIT | P | 2026-10-21 | 20.7k | Adopt | Static types |
| [koalaman/shellcheck](https://github.com/koalaman/shellcheck), [hadolint/hadolint](https://github.com/hadolint/hadolint), [adrienverge/yamllint](https://github.com/adrienverge/yamllint) | GPL-3.0 | C | 2026-10 | 40.2k, 12.5k, 3.5k | Adopt | Shell, Dockerfile, and YAML lint |
| [rhysd/actionlint](https://github.com/rhysd/actionlint), [pre-commit/pre-commit](https://github.com/pre-commit/pre-commit) | MIT | P | 2026 | 4.3k, 15.7k | Adopt | Workflow lint and hooks |
| [aquasecurity/trivy](https://github.com/aquasecurity/trivy) | Apache-2.0 | P | 2026-10-21 | 38.6k | Adopt | Image vulnerability scan and SBOM |
| [nginx/nginx](https://github.com/nginx/nginx) | BSD-2-Clause | P | 2026-11-18 | 32.2k | Adopt | The `animonio-cache` download cache on the workstation, from the official image; read on 2026-11-19 |
| [testcontainers/testcontainers-python](https://github.com/testcontainers/testcontainers-python) | Apache-2.0 | P | 2026-10-09 | 2.3k | Option | Containers from integration tests |
| [nektos/act](https://github.com/nektos/act) | MIT | P | 2026-08-09 | 72.4k | Option | Run workflows locally |

## Licenses in the Images 📦

Every program and library in the images was checked on 2026-12-28 against the `AGPL-3.0-only` of Animonio, from the package metadata and license files inside the images, `package-lock.json`, and the repositories of the projects.
Code that runs in one program with Animonio has to be under a license that fits the AGPL 3.0; a program of its own only has to allow passing it on.

| Image | Part | Licenses found | Fits |
|---|---|---|---|
| `app` | Python packages that Animonio imports | MIT, MIT-CMU, BSD, Apache-2.0, PSF-2.0 | Yes, in one program with it |
| `app` | PixiJS, Three.js, and Noto Sans in every composition | MIT, SIL OFL 1.1 | Yes, listed in [THIRD_PARTY.md](../../THIRD_PARTY.md) |
| `app` | HyperFrames and its npm packages | Apache-2.0, MIT, ISC, BSD-3-Clause, 0BSD, CC0-1.0, LGPL-3.0-or-later (libvips) | Yes, once the `Dockerfile` has deleted GSAP |
| `app` | Chrome headless shell, Node.js, Rhubarb Lip Sync | BSD-3-Clause, MIT, and the licenses that each lists for its own libraries | Yes, as programs of their own |
| `app` | FFmpeg of Debian | GPL-2.0-or-later | Yes, as a program of its own |
| `controller` | Python packages | MIT, BSD, Apache-2.0, PSF-2.0, MPL-2.0, GPL-3.0-or-later (ansible-core, ansible-lint, yamllint), and the programs ShellCheck and hadolint under the GPL-3.0 | Yes; the GPL 3.0 and the AGPL 3.0 allow each other in one program |
| `controller` | Ansible collections | GPL-3.0-or-later | Yes |
| `controller` | Docker Engine, CLI, Buildx, Compose, containerd, runc, and uv | Apache-2.0 | Yes, as programs of their own |
| `comfyui` | ComfyUI, its web frontend, `comfy-aimdo`, and `comfyui-embedded-docs` | GPL-3.0 | Yes, as a service of its own that Animonio reaches over HTTP |
| `comfyui` | Other Python packages | MIT, BSD, Apache-2.0, PSF-2.0, MPL-2.0 | Yes |
| `comfyui` | NVIDIA's CUDA libraries, only in the CUDA variant | NVIDIA's proprietary license for most of them | Only on the host that builds the image: it MUST NOT be passed on or published |
| All | Packages of Debian, from its section `main` alone | Free licenses by Debian's own rules | Yes, as programs of their own |

The `app` and `controller` images hold nothing whose license forbids passing them on.
The CUDA variant of the `comfyui` image is built by the animonio role on the GPU host that runs it, from packages that this host downloads from their makers, and Animonio offers it nowhere.
The images of speaches, Ollama, and nginx are downloaded from their publishers and are no part of Animonio's own.

## Sources 📚

- GitHub API repository metadata and each repository's README or license file, read on 2026-10-22.
- [GSAP Standard "No Charge" License](https://gsap.com/community/standard-license/) and [ScanCode LicenseDB entry](https://scancode-licensedb.aboutcode.org/gsap-standard-no-charge-2025.html).
- [Blender's license page](https://www.blender.org/about/license/) and [Blender FAQ](https://www.blender.org/support/faq/) for who owns its output and for scripts that use its Python API, checked on 2026-12-24.
- [XTTS-v2 model card](https://huggingface.co/coqui/XTTS-v2) for the Coqui Public Model License.
- [Artificial Analysis Speech Arena](https://artificialanalysis.ai/text-to-speech/leaderboard), [offlinetts.com arena summary](https://www.offlinetts.com/blog/tts-arena-leaderboard-2026/), and [pinggy.io self-hosted TTS guide](https://pinggy.io/blog/best_open_source_self_hosted_text_to_speech_models/) for speech quality rankings, treated as secondary sources.
- [Bunraku paper](https://arxiv.org/abs/2607.27348) and [image2live2d](https://github.com/Wzhang3912/image2live2d) for single-image puppet rigging.
- [wizdroid ComfyUI workflows](https://huggingface.co/wizdroid/comfyui-workflows) and [RunComfy consistent character workflows](https://www.runcomfy.com/comfyui-workflows/consistent-character-creator-4-0-comfyui-flux-2-dataset) for character-sheet generation patterns.
- [scriptbyai.com TTS overview](https://www.scriptbyai.com/best-open-source-tts-models/) and [texttolab.com TTS overview](https://texttolab.com/blog/open-source-text-to-speech) for hardware notes.
- [GitHub ai-animation topic](https://github.com/topics/ai-animation) and [GitHub text-to-video topic](https://github.com/topics/text-to-video) for pipeline discovery.
