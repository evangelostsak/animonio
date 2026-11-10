from __future__ import annotations

import base64
import textwrap
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING
from xml.sax.saxutils import escape

from animonio.stages.timeline.layout import read

if TYPE_CHECKING:
    from animonio.spec.models import Project
    from animonio.stages.audio.ffmpeg import FFmpeg
    from animonio.stages.timeline.layout import Layout

THUMBNAILS = Path("sheet")
COLUMNS = 3
WIDTH = 320
GAP = 24
FONT_SIZE = 14
LEADING = 20
WRAP = 40


class SheetError(Exception):
    pass


@dataclass(frozen=True)
class Card:
    line: str
    start: float
    end: float
    text: str
    image: bytes


def thumbnail(ffmpeg: FFmpeg, video: Path, seconds: float, output: Path) -> bytes:
    scale = f"scale={WIDTH}:-2"
    ffmpeg(["-ss", str(seconds), "-i", str(video), "-frames:v", "1", "-vf", scale, str(output)])
    return output.read_bytes()


def cards(project: Project, laid: Layout, video: Path, work: Path, ffmpeg: FFmpeg) -> list[Card]:
    texts = {line.id: line.text for scene in project.scenes for line in scene.lines}
    folder = work / THUMBNAILS
    folder.mkdir(exist_ok=True)
    found = []
    for timed in (timed for scene in laid.scenes for timed in scene.lines):
        start, end = timed.start / laid.fps, timed.end / laid.fps
        image = thumbnail(ffmpeg, video, (start + end) / 2, folder / f"{timed.id}.jpg")
        found.append(Card(timed.id, start, end, texts[timed.id], image))
    return found


def render(found: list[Card], width: int, height: int) -> str:
    thumb = WIDTH * height // width
    rows = [textwrap.wrap(card.text, WRAP) for card in found]
    card_height = thumb + LEADING * (1 + max(len(row) for row in rows))
    sheet_width = COLUMNS * (WIDTH + GAP) + GAP
    sheet_height = -(-len(found) // COLUMNS) * (card_height + GAP) + GAP
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {sheet_width} {sheet_height}">',
        f'<rect width="{sheet_width}" height="{sheet_height}" fill="#ffffff"/>',
    ]
    text = f'font-family="sans-serif" font-size="{FONT_SIZE}"'
    for index, card in enumerate(found):
        x = GAP + index % COLUMNS * (WIDTH + GAP)
        y = GAP + index // COLUMNS * (card_height + GAP)
        data = base64.b64encode(card.image).decode()
        times = f"{card.start:.2f} s to {card.end:.2f} s"
        lines += [
            f'<g transform="translate({x} {y})">',
            f'<image width="{WIDTH}" height="{thumb}" href="data:image/jpeg;base64,{data}"/>',
            f'<text y="{thumb + LEADING}" {text} font-weight="bold">{card.line}, {times}</text>',
            *(
                f'<text y="{thumb + LEADING * (row + 2)}" {text}>{escape(part)}</text>'
                for row, part in enumerate(rows[index])
            ),
            "</g>",
        ]
    lines.append("</svg>")
    return "\n".join(lines) + "\n"


def contact_sheet(project: Project, work: Path, video: Path, ffmpeg: FFmpeg) -> tuple[str, int]:
    """Args:
    project: the project the video was rendered from.
    work: the work directory that holds the timeline and receives the thumbnails.
    video: the rendered video that the thumbnails are taken from.
    ffmpeg: runs FFmpeg with the given arguments.

    Returns the SVG contact sheet and the number of its cards.
    """
    laid = read(project, work)
    if not any(scene.lines for scene in laid.scenes):
        message = "the project has no lines to put on a contact sheet"
        raise SheetError(message)
    if not video.is_file():
        message = f"no video at {video}"
        raise SheetError(message)
    found = cards(project, laid, video, work, ffmpeg)
    return render(found, project.format.width, project.format.height), len(found)
