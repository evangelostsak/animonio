from __future__ import annotations

from typing import TYPE_CHECKING

from animonio.stages.audio.loudness import EBUR128

if TYPE_CHECKING:
    from collections.abc import Sequence

RATE = 48000
FADE_SECONDS = 2
STEREO = "aformat=channel_layouts=stereo"
MONO = "aformat=channel_layouts=mono"
LONGEST = 2**31 - 1
VOICE_CHAIN = "highpass=f=80,acompressor=threshold=0.125:ratio=3:attack=5:release=50,deesser=i=0.4"
DUCKING = "sidechaincompress=threshold=0.04:ratio=6:attack=20:release=400"
SLICES = "asetnsamples=n=480"
# Exception: a peak between two samples is only seen at a higher rate, and going back to 48 kHz
# raises some peaks by a little, which the headroom in dB keeps under the ceiling.
PEAK_RATE = 4 * RATE
HEADROOM = 0.2
LIMITER = "level=false:attack=5:release=100:latency=true"
ALONE = "[0:a]anull"


def samples(frames: int, fps: int) -> int:
    return round(frames * RATE / fps)


def exact(length: int) -> str:
    return f"apad=whole_len={length},atrim=end_sample={length}"


def speech(takes: Sequence[tuple[int, float]], length: int) -> str:
    """Args:
    takes: the sample at which each take starts, and how much louder it is played, in dB.
    length: how long the video is, in samples.
    """
    if not takes:
        return f"anullsrc=r={RATE}:cl=stereo,atrim=end_sample={length}"
    placed = "".join(
        f"[{index}:a]aresample={RATE},volume={gain:.2f}dB,adelay=delays={start}S:all=1[t{index}];"
        for index, (start, gain) in enumerate(takes)
    )
    pads = "".join(f"[t{index}]" for index in range(len(takes)))
    mixed = f"amix=inputs={len(takes)}:normalize=0:duration=longest"
    return f"{placed}{pads}{mixed},{exact(length)},{VOICE_CHAIN},{STEREO}"


def conformed(source: str) -> str:
    return f"{source}aresample={RATE},{STEREO}"


def mono(source: str) -> str:
    return f"{source}aresample={RATE},{MONO}"


def repeated(sound: str) -> str:
    # Exception: a loudness measurement needs 400 ms, and a line such as "No." is shorter.
    return f"{sound},aloop=loop=9:size={LONGEST}"


def bed(source: str, gain: float, length: int) -> str:
    """Args:
    source: the pad of the sound that loops.
    gain: how much louder it is played, in dB.
    length: how long it plays, in samples.
    """
    # Exception: -stream_loop would play the samples again that an encoder puts before the sound,
    # so every loop of an Opus file would start with a gap.
    looped = f"aloop=loop=-1:size={length},atrim=end_sample={length}"
    return f"{conformed(source)},{looped},volume={gain:.2f}dB"


def voice_alone(voice: str, gain: float) -> str:
    return f"{voice},volume={gain:.2f}dB[voice]"


def ducked(bed: str, length: int) -> str:
    """Args:
    bed: the graph of what plays under the voice, which is the first input.
    length: how long the video is, in samples.
    """
    fade = min(FADE_SECONDS * RATE, length)
    return (
        f"[0:a]apad[key];{bed}[bed];[bed][key]{DUCKING},atrim=end_sample={length},"
        f"afade=t=out:start_sample={length - fade}:nb_samples={fade}[out]"
    )


def summed(stems: int) -> str:
    """Returns the sum of that many stems, as long as the first."""
    if stems == 1:
        return ALONE
    pads = "".join(f"[{index}:a]" for index in range(stems))
    return f"{pads}amix=inputs={stems}:normalize=0:duration=first"


def measuring(graph: str) -> str:
    return f"{graph},{EBUR128}[out]"


def limited(mixed: str, gain: float, ceiling: float, length: int) -> str:
    """Args:
    mixed: the graph that adds up the stems.
    gain: how much louder all of it is played, in dB.
    ceiling: the highest true peak, in dBTP.
    length: how long the video is, in samples.
    """
    limit = 10 ** ((ceiling - HEADROOM) / 20)
    # Exception: loudnorm would do both, but where one gain breaks the ceiling it rides the level,
    # so an ambience swells by several dB wherever nobody speaks.
    return (
        f"{mixed},volume={gain:.2f}dB,aresample={PEAK_RATE},alimiter=limit={limit:.4f}:{LIMITER},"
        f"aresample={RATE},{exact(length)}[out]"
    )


def within(spans: Sequence[tuple[float, float]]) -> str:
    return "+".join(f"gte(t,{start})*lt(t,{end})" for start, end in spans)


def outside(spans: Sequence[tuple[float, float]]) -> str:
    return f"not({within(spans)})"


def selecting(condition: str) -> str:
    return f"[0:a]{SLICES},aselect='{condition}',asetpts=N/SR/TB"
