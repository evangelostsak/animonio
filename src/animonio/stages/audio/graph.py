from __future__ import annotations

from typing import TYPE_CHECKING

from animonio.stages.audio.loudness import EBUR128

if TYPE_CHECKING:
    from collections.abc import Sequence

    from animonio.spec.models import Loudness
    from animonio.stages.audio.loudness import Measured

RATE = 48000
FADE_SECONDS = 2
STEREO = "aformat=channel_layouts=stereo"
VOICE_CHAIN = "highpass=f=80,acompressor=threshold=0.125:ratio=3:attack=5:release=50,deesser=i=0.4"
DUCKING = "sidechaincompress=threshold=0.04:ratio=6:attack=20:release=400"
SLICES = "asetnsamples=n=480"
LOUDNESS_RANGE = 50
DUCKED = "[0:a][1:a]amix=inputs=2:normalize=0:duration=first"
ALONE = "[0:a]anull"


def samples(frames: int, fps: int) -> int:
    return round(frames * RATE / fps)


def exact(length: int) -> str:
    return f"apad=whole_len={length},atrim=end_sample={length}"


def speech(starts: Sequence[int], length: int) -> str:
    if not starts:
        return f"anullsrc=r={RATE}:cl=stereo,atrim=end_sample={length}"
    placed = "".join(
        f"[{index}:a]aresample={RATE},adelay=delays={start}S:all=1[t{index}];"
        for index, start in enumerate(starts)
    )
    takes = "".join(f"[t{index}]" for index in range(len(starts)))
    mixed = f"amix=inputs={len(starts)}:normalize=0:duration=longest"
    return f"{placed}{takes}{mixed},{exact(length)},{VOICE_CHAIN},{STEREO}"


def conformed(source: str) -> str:
    return f"{source}aresample={RATE},{STEREO}"


def bed(source: str, gain: float) -> str:
    return f"{conformed(source)},volume={gain:.2f}dB"


def voice_alone(voice: str, gain: float) -> str:
    return f"{voice},volume={gain:.2f}dB[voice]"


def voice_and_music(voice: str, gain: float, music: str, length: int) -> str:
    fade = min(FADE_SECONDS * RATE, length)
    return (
        f"{voice},volume={gain:.2f}dB,asplit=2[voice][speech];[speech]apad[key];{music}[bed];"
        f"[bed][key]{DUCKING},atrim=end_sample={length},"
        f"afade=t=out:start_sample={length - fade}:nb_samples={fade}[music]"
    )


def measuring(graph: str) -> str:
    return f"{graph},{EBUR128}[out]"


def target(loudness: Loudness) -> str:
    return (
        f"loudnorm=I={loudness.integrated_lufs}:TP={loudness.true_peak_dbtp}:LRA={LOUDNESS_RANGE}"
    )


def first_pass(mixed: str, loudness: Loudness) -> str:
    return f"{mixed},{target(loudness)}:print_format=json[out]"


def second_pass(mixed: str, loudness: Loudness, found: Measured | None, length: int) -> str:
    if found is None:
        return f"{mixed},{exact(length)}[out]"
    return (
        f"{mixed},{target(loudness)}:measured_I={found.input_i}:measured_TP={found.input_tp}"
        f":measured_LRA={found.input_lra}:measured_thresh={found.input_thresh}"
        f":offset={found.target_offset}:linear=true,aresample={RATE},{exact(length)}[out]"
    )


def within(spans: Sequence[tuple[float, float]]) -> str:
    return "+".join(f"gte(t,{start})*lt(t,{end})" for start, end in spans)


def outside(spans: Sequence[tuple[float, float]]) -> str:
    return f"not({within(spans)})"


def selecting(condition: str) -> str:
    return f"[0:a]{SLICES},aselect='{condition}',asetpts=N/SR/TB"
