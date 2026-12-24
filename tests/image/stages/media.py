from pathlib import Path

from animonio.spec.models import Speech
from animonio.stages.audio import ffmpeg
from animonio.stages.compose.clips import Tools
from animonio.stages.qa import probe
from animonio.stages.speech.audio import decode, trim
from tests.image.containers import checked

TOOLS = Tools(ffmpeg.run, probe.run)
REFERENCE = Path(__file__).with_name("reference-take.wav")
TRIMMED = Speech()
TAKE = trim(decode(REFERENCE.read_bytes()), TRIMMED.silence_dbfs, TRIMMED.max_pause)
CHORD = "+".join(f"0.2*sin(2*PI*{pitch}*t)" for pitch in (220, 277, 330))


def chord(music: Path) -> None:
    source = f"aevalsrc={CHORD}|{CHORD}:s=44100:d=3"
    checked(music.parent, "ffmpeg", "-v", "error", "-f", "lavfi", "-i", source, str(music))
