import json
from collections.abc import Sequence
from pathlib import Path

from animonio.stages.compose.clips import Tools
from animonio.stages.qa.probe import ProbeError


class FakeClips:
    def __init__(self, codecs: dict[str, str | None], frames: int = 1000) -> None:
        """Args:
        codecs: the codec of every video file and sound by its name, None for a file that holds
            nothing to show or to hear.
        frames: how many frames every clip has, at any frame rate.
        """
        self.codecs = codecs
        self.frames = frames
        self.cut: list[list[str]] = []
        self.probed: list[list[str]] = []

    def ffmpeg(self, arguments: Sequence[str]) -> str:
        self.cut.append(list(arguments))
        source = Path(arguments[arguments.index("-i") + 1])
        asked = int(arguments[arguments.index("-frames:v") + 1])
        for number in range(1, min(asked, self.frames) + 1):
            Path(arguments[-1].replace("%d", str(number))).write_bytes(picture(source, number))
        return ""

    def ffprobe(self, arguments: Sequence[str]) -> str:
        self.probed.append(list(arguments))
        name = Path(arguments[-1]).name
        if name not in self.codecs:
            message = f"ffprobe exited with status 1: {name}: Invalid data found"
            raise ProbeError(message)
        codec = self.codecs[name]
        if "a:0" in arguments:
            return json.dumps({"frames": [] if codec is None else [{"nb_samples": 1024}]})
        return json.dumps({"streams": [] if codec is None else [{"codec_name": codec}]})

    def tools(self) -> Tools:
        return Tools(self.ffmpeg, self.ffprobe)


def picture(source: Path, number: int) -> bytes:
    return f"{source.name} {number}".encode()
