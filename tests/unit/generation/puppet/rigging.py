from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import yaml
from PIL import Image
from psd_tools import PSDImage
from psd_tools.api.layers import PixelLayer

from animonio.generation.puppet.rig import Rigger
from tests.unit.generation.puppet.puppets import puppet

VOICE = {"engine": "speech", "model": "kokoro", "voice": "af_heart"}
PARTS = {
    "body": ((20, 50, 44, 90), "#3366cc"),
    "face": ((16, 10, 48, 46), "#ffcc99"),
    "left eye": ((22, 20, 28, 26), "#222222"),
    "right eye": ((36, 20, 42, 26), "#222222"),
    "mouth": ((28, 34, 36, 38), "#cc3333"),
    "front hair": ((16, 6, 48, 16), "#663399"),
}


def layered(
    path: Path, size: tuple[int, int], parts: dict[str, tuple[tuple[int, int, int, int], str]]
) -> Path:
    psd = PSDImage.new("RGBA", size)
    for name, (box, colour) in parts.items():
        image = Image.new("RGBA", size)
        image.paste(colour, box)
        psd.append(PixelLayer.frompil(image, psd, name))
    path.parent.mkdir(parents=True, exist_ok=True)
    psd.save(path)
    return path


def write_brief(store: Path, character_id: str, **fields: object) -> Path:
    directory = store / character_id
    directory.mkdir(parents=True, exist_ok=True)
    brief = {"name": "Mia", "voice": dict(VOICE), "layers": "mia.psd"} | fields
    (directory / "puppet.yml").write_text(yaml.safe_dump(brief), encoding="utf-8")
    return directory


def shade(settings: dict[str, float]) -> tuple[int, int, int, int]:
    opened = settings.get("ParamMouthOpenY", 0.0)
    form = settings.get("ParamMouthForm", 0.0)
    eyes = settings.get("ParamEyeLOpen", 1.0)
    return (round(opened * 200) + 10, round((form + 1) * 100), round(eyes * 200), 255)


@dataclass
class FakeRigger:
    reasons: list[str] = field(default_factory=list)
    converted: list[tuple[Path, str, bool]] = field(default_factory=list)
    rendered: list[tuple[list[str], dict[str, float], int]] = field(default_factory=list)

    def convert(self, layers: Path, out: Path, *, name: str, live2d: bool) -> Any:
        self.converted.append((layers, name, live2d))
        for synthesised, source in (("90_eye_closed_l", "eye_l"), ("91_mouth_cavity", "mouth")):
            original = next(layers.glob(f"*_{source}.png"))
            with Image.open(original) as image:
                image.save(layers / f"{synthesised}.png")
        out.mkdir(parents=True)
        model = out / f"{name}.inp"
        model.write_bytes(puppet())
        if live2d:
            bundle = out / f"{name}_live2d"
            (bundle / "textures").mkdir(parents=True)
            (bundle / f"{name}.model3.json").write_text("{}", encoding="utf-8")
            (bundle / "textures" / "000_tex.png").write_bytes(b"png")
        rigged = SimpleNamespace(meshes="meshes", parameters="parameters")
        return SimpleNamespace(rig=rigged, inp_path=model, qa=SimpleNamespace(reasons=self.reasons))

    def tools(self) -> Rigger:
        return Rigger(self.convert, self.render)

    def render(
        self, stack: Any, meshes: str, parameters: str, settings: dict[str, float], *, res: int
    ) -> Image.Image:
        roles = sorted(layer.semantic_role.value for layer in stack.layers)
        self.rendered.append((roles, settings, res))
        if (meshes, parameters) != ("meshes", "parameters"):
            message = "the rig of the conversion was not passed on"
            raise AssertionError(message)
        return Image.new("RGBA", (res, res), shade(settings))
