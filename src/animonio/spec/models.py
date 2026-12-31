from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Discriminator, Field, Tag, model_validator
from pydantic_core import PydanticCustomError

ID_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*$"
CHARACTER_ID_PATTERN = r"^(companions/)?[a-z0-9]+(-[a-z0-9]+)*$"
CHARACTER_REF_PATTERN = r"^(companions/)?[a-z0-9]+(-[a-z0-9]+)*@v[1-9][0-9]*$"
ENVIRONMENT_REF_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*@v[1-9][0-9]*$"
NAME_PATTERN = r"^\S+$"
TEXT_PATTERN = r"\S"
LANGUAGE_PATTERN = r"^[a-z]{2}$"

Id = Annotated[str, Field(pattern=ID_PATTERN)]
Name = Annotated[str, Field(pattern=NAME_PATTERN)]
Text = Annotated[str, Field(pattern=TEXT_PATTERN)]
Seconds = Annotated[float, Field(ge=0)]
Fraction = Annotated[float, Field(ge=0, le=1)]
Pixels = Annotated[int, Field(gt=0, le=8192, multiple_of=2)]
HeadAngle = Annotated[float, Field(ge=-30, le=30)]
BodyAngle = Annotated[float, Field(ge=-10, le=10)]
Across = Annotated[float, Field(ge=-1, le=2)]
Depth = Annotated[float, Field(ge=-1.5, le=20)]
Metres = Annotated[float, Field(ge=-40, le=40)]
AfterEnd = Literal["hold", "loop"]
NAMED = "[name]"
PLACED = "[place]"
HEARD = {"ambience", "footsteps", "sounds"}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Format(Strict):
    width: Annotated[Pixels, Field(description="Video width in pixels, an even number.")]
    height: Annotated[Pixels, Field(description="Video height in pixels, an even number.")]
    fps: Annotated[int, Field(ge=1, le=120, description="Frames per second.")]


class Loudness(Strict):
    integrated_lufs: Annotated[
        float, Field(ge=-70, lt=0, description="Integrated loudness target in LUFS.")
    ] = -16.0
    true_peak_dbtp: Annotated[
        float, Field(ge=-20, le=0, description="True-peak ceiling in dBTP.")
    ] = -1.5


class Voice(Strict):
    engine: Annotated[Id, Field(description="Id of the speech engine that serves the voice.")]
    model: Annotated[Name, Field(description="Model the engine speaks with.")]
    voice: Annotated[Name, Field(description="Voice name inside the model.")]
    settings: Annotated[
        dict[Name, str | int | float | bool],
        Field(description="Engine-specific settings, passed to the engine unchanged."),
    ] = {}


class Speech(Strict):
    silence_dbfs: Annotated[
        float,
        Field(ge=-96, lt=0, description="Level in dBFS below which a take counts as silent."),
    ] = -50.0
    max_pause: Annotated[
        float,
        Field(
            gt=0,
            le=10,
            description="Longest pause kept inside a take, in seconds; longer pauses shrink to it.",
        ),
    ] = 0.5


class Timeline(Strict):
    line_gap: Annotated[
        float,
        Field(ge=0, le=10, description="Silence between consecutive lines of a scene, in seconds."),
    ] = 0.35
    scene_gap: Annotated[
        float,
        Field(
            ge=0,
            le=10,
            description="Silence across a scene change, in seconds; larger than line_gap.",
        ),
    ] = 0.8

    @model_validator(mode="after")
    def _scene_gap_is_larger(self) -> Self:
        if self.scene_gap <= self.line_gap:
            raise PydanticCustomError("scene_gap", "needs a scene_gap larger than its line_gap")
        return self


class Alignment(Strict):
    language: Annotated[
        Annotated[str, Field(pattern=LANGUAGE_PATTERN)] | None,
        Field(
            description=(
                "ISO 639-1 code of the narration language, such as en, passed to the "
                "transcriber; null lets it detect the language."
            )
        ),
    ] = None
    max_word_error_rate: Annotated[
        float,
        Field(
            ge=0,
            le=1,
            description=(
                "Highest word error rate of a take against its line before it is reported "
                "as a likely bad take."
            ),
        ),
    ] = 0.3


class Character(Strict):
    ref: Annotated[
        str,
        Field(
            pattern=CHARACTER_REF_PATTERN,
            description=(
                "Frozen character version, such as max@v2, or companions/rex@v1 for a companion."
            ),
        ),
    ]
    voice: Annotated[
        Id | None,
        Field(
            description=(
                "Id of the voice the character speaks with; null for one without lines, or whose "
                "lines are all recordings."
            )
        ),
    ] = None
    outfit: Annotated[
        Id | None,
        Field(description="Outfit a 3D character wears; null means the first one it has."),
    ] = None
    accessories: Annotated[
        list[Id] | None,
        Field(
            description="Accessories a 3D character wears; null means those of the outfit it wears."
        ),
    ] = None


class Music(Strict):
    asset: Annotated[Id, Field(description="Id of the audio asset.")]
    gain: Annotated[
        float,
        Field(
            gt=0,
            le=1,
            description="Linear level of the music relative to the voice, before ducking under it.",
        ),
    ] = 0.25
    bpm: Annotated[
        float | None,
        Field(
            gt=0,
            le=300,
            description="Tempo in beats per minute that scene ends snap to; null skips snapping.",
        ),
    ] = None


class Captions(Strict):
    burn_in: Annotated[
        bool, Field(description="Whether the captions are also drawn into the video.")
    ] = False
    max_chars_per_line: Annotated[
        int, Field(ge=10, le=80, description="Most characters on one caption line.")
    ] = 42
    max_lines_per_cue: Annotated[
        int, Field(ge=1, le=3, description="Most lines in one caption cue.")
    ] = 2
    enter: Annotated[
        Id | None,
        Field(
            description=(
                "Motion-library animation that brings every burned-in caption in; null cuts it in."
            )
        ),
    ] = None
    exit: Annotated[
        Id | None,
        Field(
            description=(
                "Motion-library animation that takes every burned-in caption out; null cuts it out."
            )
        ),
    ] = None


class Verification(Strict):
    integrated_tolerance: Annotated[
        float,
        Field(ge=0, le=10, description="Most LU the integrated loudness may miss its target by."),
    ] = 1.0
    true_peak_tolerance: Annotated[
        float,
        Field(ge=0, le=10, description="Most dB the true peak may rise above its ceiling."),
    ] = 0.5
    warn_silence: Annotated[
        float,
        Field(
            gt=0,
            le=60,
            description="Longest stretch without speech that passes without a warning, in seconds.",
        ),
    ] = 1.2
    fail_silence: Annotated[
        float,
        Field(
            gt=0,
            le=60,
            description=(
                "Longest stretch without speech that passes, in seconds; longer than warn_silence."
            ),
        ),
    ] = 2.5

    @model_validator(mode="after")
    def _fail_silence_is_longer(self) -> Self:
        if self.fail_silence <= self.warn_silence:
            raise PydanticCustomError(
                "fail_silence", "needs a fail_silence longer than its warn_silence"
            )
        return self


class Placement(Strict):
    id: Annotated[
        Id | None,
        Field(
            description=(
                "Name that a face or a look of the same scene uses; null leaves a character the "
                "id of its character, and other elements without one."
            )
        ),
    ] = None
    x: Annotated[
        Fraction,
        Field(description="Horizontal centre of the element, 0 at the left edge, 1 at the right."),
    ] = 0.5
    y: Annotated[
        Fraction,
        Field(description="Vertical centre of the element, 0 at the top edge, 1 at the bottom."),
    ] = 0.5
    enter: Annotated[
        Id | None,
        Field(description="Motion-library animation that brings the element in; null cuts it in."),
    ] = None
    exit: Annotated[
        Id | None,
        Field(description="Motion-library animation that takes the element out; null cuts it out."),
    ] = None
    from_line: Annotated[
        Id | None,
        Field(description="Scene line whose start shows the element; null means the scene start."),
    ] = None
    until_line: Annotated[
        Id | None,
        Field(description="Scene line whose end hides the element; null means the scene end."),
    ] = None


class Turn(Strict):
    head_yaw: Annotated[
        HeadAngle,
        Field(description="Degrees the head turns towards the right edge of the video."),
    ] = 0.0
    head_pitch: Annotated[HeadAngle, Field(description="Degrees the head tilts up.")] = 0.0
    head_roll: Annotated[
        HeadAngle, Field(description="Degrees the head leans towards the right edge of the video.")
    ] = 0.0
    body_yaw: Annotated[
        BodyAngle,
        Field(description="Degrees the body turns towards the right edge of the video."),
    ] = 0.0
    body_pitch: Annotated[BodyAngle, Field(description="Degrees the body leans back.")] = 0.0
    body_roll: Annotated[
        BodyAngle, Field(description="Degrees the body leans towards the right edge of the video.")
    ] = 0.0


class Place(Strict):
    x: Annotated[
        Across | None,
        Field(
            description=(
                "How far across the video it is before the camera moves, 0 at the left edge, 1 at "
                "the right; set it or across, not both."
            )
        ),
    ] = None
    across: Annotated[
        Metres | None,
        Field(description="How far across it is, in metres to the right of the middle."),
    ] = None
    depth: Annotated[
        Depth | None,
        Field(description="Metres behind the front line; null means the depth of the character."),
    ] = None

    @model_validator(mode="after")
    def _is_somewhere_across(self) -> Self:
        if (self.x is None) == (self.across is None):
            raise PydanticCustomError("x_or_across", "needs exactly one of x or across")
        return self


class Spot(Place):
    y: Annotated[
        Fraction | None,
        Field(
            description=(
                "How far down the video it is before the camera moves, 0 at the top edge, 1 at "
                "the bottom; null means the height of the character's eyes."
            )
        ),
    ] = None


def named_or_placed(value: object) -> str:
    return PLACED if isinstance(value, dict | Place) else NAMED


Named = Annotated[
    Annotated[Id, Tag(NAMED)] | Annotated[Place, Tag(PLACED)], Discriminator(named_or_placed)
]
Face = Named
Look = Annotated[
    Annotated[Id, Tag(NAMED)] | Annotated[Spot, Tag(PLACED)], Discriminator(named_or_placed)
]


class Follow(Strict):
    who: Annotated[Id, Field(description="Name of the 3D character that it follows.")]
    distance: Annotated[
        float,
        Field(
            ge=0.4,
            le=5,
            description=(
                "Metres that it stays from that character; it comes closer where a situation "
                "says so."
            ),
        ),
    ]


class Act(Strict):
    line: Annotated[
        Id | None,
        Field(description="Scene line from whose start it counts; null means the scene start."),
    ] = None
    after: Annotated[Seconds, Field(description="Seconds from there until it starts.")] = 0.0
    action: Annotated[
        Id | None,
        Field(description="Action that the character plays; walk, run, or trot only with go."),
    ] = None
    go: Annotated[
        Named | None,
        Field(
            description=(
                "Place that the character goes to, or the name of a place of the environment; it "
                "walks unless action is run or trot."
            )
        ),
    ] = None
    face: Annotated[
        Face | None,
        Field(
            description=(
                "Where the body turns: viewer, left, half-left, half-right, right, away, the name "
                "of an element or of a place or thing of the environment, or a place; with go, "
                "once it is there."
            )
        ),
    ] = None
    look: Annotated[
        Look | None,
        Field(
            description=(
                "Where the head and the eyes turn: ahead, viewer, the name of an element or of a "
                "place or thing of the environment, or a place."
            )
        ),
    ] = None
    expression: Annotated[
        Id | None,
        Field(description="Expression of the character; neutral takes it off again."),
    ] = None
    hands: Annotated[
        dict[Literal["left", "right"], Id | None],
        Field(description="Hand shape of each hand; null leaves the hand to the action again."),
    ] = {}
    follow: Annotated[
        Follow | None,
        Field(
            description=(
                "Whom a character on four legs follows, until it goes somewhere, follows somebody "
                "else, or plays an action that lasts."
            )
        ),
    ] = None
    sound: Annotated[
        Id | None,
        Field(description="Sound of the 3D character that it makes, such as bark."),
    ] = None

    @model_validator(mode="after")
    def _says_what_to_do(self) -> Self:
        moves = (self.action, self.go, self.face, self.follow)
        shows = (self.look, self.expression, self.sound)
        if not self.hands and all(field is None for field in (*moves, *shows)):
            raise PydanticCustomError(
                "empty_act",
                "needs an action, go, face, look, expression, hands, follow, or sound",
            )
        return self

    @model_validator(mode="after")
    def _follows_or_does_something_else(self) -> Self:
        if self.follow is not None:
            for name in ("action", "go", "face"):
                if getattr(self, name) is not None:
                    raise PydanticCustomError(
                        "follow_alone", "has either follow or {name}", {"name": name}
                    )
        return self


class CharacterElement(Placement):
    x: Annotated[
        Across,
        Field(
            description=(
                "Horizontal centre of the character before the camera moves, 0 at the left edge, 1 "
                "at the right; beyond them it is outside the video."
            )
        ),
    ] = 0.5
    across: Annotated[
        Metres | None,
        Field(
            description=(
                "Metres that a 3D character stands to the right of the middle; null means x."
            )
        ),
    ] = None
    depth: Annotated[
        Depth,
        Field(description="Metres that a 3D character stands behind the front line."),
    ] = 0.0
    place: Annotated[
        Id | None,
        Field(
            description=(
                "Place of the environment where a 3D character stands; null means x or across, "
                "and depth."
            )
        ),
    ] = None
    type: Annotated[Literal["character"], Field(description="Always character.")]
    character: Annotated[Id, Field(description="Id of the character.")]
    outfit: Annotated[
        Id | None,
        Field(
            description="Outfit a 3D character wears in this scene; null means that of the project."
        ),
    ] = None
    accessories: Annotated[
        list[Id] | None,
        Field(
            description=(
                "Accessories a 3D character wears in this scene; null means those of the project."
            )
        ),
    ] = None
    holds: Annotated[
        dict[Literal["left", "right"], Id],
        Field(description="Thing a 3D character holds in each hand for the whole scene."),
    ] = {}
    acts: Annotated[
        list[Act], Field(description="What a 3D character does during the scene, in any order.")
    ] = []
    lively: Annotated[
        Fraction,
        Field(
            description=(
                "How much a 3D character does on its own besides its acts, from 0 for nothing to 1."
            )
        ),
    ] = 1.0
    pose: Annotated[
        Id | None, Field(description="Pose the character starts in; null means its default pose.")
    ] = None
    poses: Annotated[
        dict[Id, Id | None],
        Field(
            description=(
                "Pose the character switches to at the start of each named scene line; "
                "null returns to its default pose."
            )
        ),
    ] = {}
    turn: Annotated[
        Turn, Field(description="Angles a puppet character starts at; all 0 faces the viewer.")
    ] = Turn()
    turns: Annotated[
        dict[Id, Turn],
        Field(
            description=(
                "Angles a puppet character turns to at the start of each named scene line."
            )
        ),
    ] = {}

    @model_validator(mode="after")
    def _stands_in_one_place(self) -> Self:
        across, x, depth = (
            type(self).model_fields[name].default for name in ("across", "x", "depth")
        )
        if self.across is not None and self.x != x:
            raise PydanticCustomError("x_or_across", "needs x or across, not both")
        if self.place is not None and (self.across, self.x, self.depth) != (across, x, depth):
            raise PydanticCustomError("one_place", "needs place, or x or across and depth")
        return self


class ImageElement(Placement):
    type: Annotated[Literal["image"], Field(description="Always image.")]
    asset: Annotated[Id, Field(description="Id of the image asset.")]


class Clip(Strict):
    asset: Annotated[Id, Field(description="Id of the video asset.")]
    after_end: Annotated[
        AfterEnd,
        Field(
            description=(
                "What follows when the clip ends before its time on screen: "
                "hold keeps its last frame, and loop starts it again."
            )
        ),
    ] = "hold"


class VideoElement(Clip, Placement):
    type: Annotated[Literal["video"], Field(description="Always video.")]


class TextElement(Placement):
    type: Annotated[Literal["text"], Field(description="Always text.")]
    text: Annotated[Text, Field(description="Text to show.")]


Element = Annotated[
    CharacterElement | ImageElement | VideoElement | TextElement, Field(discriminator="type")
]


class Person(Strict):
    name: Annotated[Text, Field(description="Name of the person.")]
    agreed_to: Annotated[
        Text, Field(description="What the person agreed that the recordings are used for.")
    ]


class Recording(Strict):
    file: Annotated[Text, Field(description="Sound file, as a path relative to the project file.")]
    by: Annotated[
        Id | None,
        Field(description="Id of the person who speaks in it; a recording without one is refused."),
    ] = None


class Line(Strict):
    id: Annotated[Id, Field(description="Line id, unique in the project.")]
    text: Annotated[Text, Field(description="Words to speak.")]
    speaker: Annotated[
        Id | None,
        Field(description="Id of the character who speaks the line; set it or voice, not both."),
    ] = None
    voice: Annotated[
        Id | None,
        Field(description="Id of the voice that narrates the line; set it or speaker, not both."),
    ] = None
    recording: Annotated[
        Recording | None,
        Field(
            description=(
                "Recording of the line, which then needs no voice; null means that a speech "
                "engine speaks it."
            )
        ),
    ] = None
    hold: Annotated[Seconds, Field(description="Silence after the line, in seconds.")] = 0.0

    @model_validator(mode="after")
    def _has_one_speaker(self) -> Self:
        named = sum(one is not None for one in (self.speaker, self.voice))
        if named > 1 or (named == 0 and self.recording is None):
            raise PydanticCustomError("speaker_or_voice", "needs exactly one of speaker or voice")
        return self


class Shot(Strict):
    line: Annotated[
        Id | None,
        Field(description="Scene line from whose start it counts; null means the scene start."),
    ] = None
    after: Annotated[Seconds, Field(description="Seconds from there until it starts.")] = 0.0
    frame: Annotated[
        Literal["wide", "medium", "close"] | None,
        Field(
            description=(
                "How much of its characters it shows: wide from the hair to the feet, medium from "
                "the hair to the hips, close from the hair to the chest; null keeps the frame of "
                "the shot before, and wide for the first."
            )
        ),
    ] = None
    show: Annotated[
        list[Id],
        Field(
            description=(
                "What it shows: names of 3D characters, and of places and things of the "
                "environment; empty keeps those of the shot before, and every 3D character for "
                "the first."
            )
        ),
    ] = []
    follow: Annotated[
        bool, Field(description="Whether the camera moves along with what it shows.")
    ] = False
    seconds: Annotated[
        float,
        Field(
            ge=0,
            le=60,
            description="Seconds that the camera takes to get there; 0 cuts to it.",
        ),
    ] = 1.5


class Ambience(Strict):
    asset: Annotated[Id, Field(description="Id of the audio asset.")]
    gain: Annotated[
        float,
        Field(
            gt=0,
            le=1,
            description=(
                "Linear level of the ambience relative to the voice, before ducking under it."
            ),
        ),
    ] = 0.15


class Footsteps(Strict):
    asset: Annotated[Id, Field(description="Id of the audio asset with one step.")]
    gain: Annotated[
        float,
        Field(
            gt=0,
            le=1,
            description="Linear level of a step; 1 is about as high as the voice at its loudest.",
        ),
    ] = 0.25


class Sound(Strict):
    line: Annotated[
        Id | None,
        Field(description="Scene line from whose start it counts; null means the scene start."),
    ] = None
    after: Annotated[Seconds, Field(description="Seconds from there until it plays.")] = 0.0
    asset: Annotated[Id, Field(description="Id of the audio asset.")]
    gain: Annotated[
        float,
        Field(
            gt=0,
            le=1,
            description=(
                "Linear level of the sound; 1 is about as high as the voice at its loudest."
            ),
        ),
    ] = 0.5


class Setting(Strict):
    line: Annotated[
        Id | None,
        Field(description="Scene line from whose start it counts; null means the scene start."),
    ] = None
    after: Annotated[Seconds, Field(description="Seconds from there until it starts.")] = 0.0
    holds: Annotated[
        list[Id],
        Field(
            min_length=1,
            description="Situations that hold together from then on, such as cold and dark.",
        ),
    ]
    who: Annotated[
        list[Id],
        Field(description="Names of the 3D characters that it is for; empty means all of them."),
    ] = []


class Scene(Strict):
    id: Annotated[Id, Field(description="Scene id, unique in the project.")]
    environment: Annotated[
        Annotated[str, Field(pattern=ENVIRONMENT_REF_PATTERN)] | None,
        Field(
            description=(
                "Frozen environment version around the scene, such as forest@v2; null means none."
            )
        ),
    ] = None
    camera: Annotated[
        list[Shot],
        Field(
            description=(
                "What the camera does in the environment, in any order; it stands still before "
                "the first shot."
            )
        ),
    ] = []
    background: Annotated[
        Id | None,
        Field(description="Id of the image asset behind the scene; null means no image."),
    ] = None
    background_video: Annotated[
        Clip | None,
        Field(description="Clip behind the scene; set it, background, or environment, only one."),
    ] = None
    situations: Annotated[
        list[Setting],
        Field(description="Situations that the 3D characters are in, in any order; calm at first."),
    ] = []
    min_duration: Annotated[
        Seconds,
        Field(description="Shortest scene length in seconds; above 0 for a scene without lines."),
    ] = 0.0
    elements: Annotated[
        list[Element], Field(description="On-screen elements, the first drawn at the back.")
    ] = []
    lines: Annotated[list[Line], Field(description="Dialogue lines, spoken in order.")] = []
    ambience: Annotated[
        Ambience | None,
        Field(description="Sound of the place, looped through the scene; null means none."),
    ] = None
    footsteps: Annotated[
        Footsteps | None,
        Field(
            description=(
                "Step that every 3D character makes when a foot comes down on its way; null "
                "means none."
            )
        ),
    ] = None
    sounds: Annotated[
        list[Sound], Field(description="Sound effects of the scene, in any order.")
    ] = []

    @model_validator(mode="after")
    def _has_a_length(self) -> Self:
        if not self.lines and self.min_duration == 0:
            raise PydanticCustomError("scene_length", "needs lines or a min_duration above 0")
        return self

    @model_validator(mode="after")
    def _has_one_background(self) -> Self:
        behind = (self.environment, self.background, self.background_video)
        if sum(one is not None for one in behind) > 1:
            raise PydanticCustomError(
                "one_background",
                "needs at most one of environment, background, and background_video",
            )
        return self

    @model_validator(mode="after")
    def _moves_the_camera_in_an_environment(self) -> Self:
        if self.camera and self.environment is None:
            raise PydanticCustomError("camera", "needs an environment for its camera")
        return self


class Project(Strict):
    model_config = ConfigDict(title="Animonio project")

    format: Annotated[Format, Field(description="Size and frame rate of the video.")]
    loudness: Annotated[Loudness, Field(description="Loudness targets of the final mix.")] = (
        Loudness()
    )
    seed: Annotated[
        int,
        Field(ge=0, description="Seed of blinks, breaths, and what 3D characters do on their own."),
    ] = 0
    voices: Annotated[
        dict[Id, Voice], Field(description="Voices by id, for lines and characters.")
    ] = {}
    people: Annotated[
        dict[Id, Person], Field(description="People by id, who speak in recordings.")
    ] = {}
    speech: Annotated[Speech, Field(description="Silence trimming of every spoken take.")] = (
        Speech()
    )
    timeline: Annotated[
        Timeline, Field(description="Gaps between the lines and scenes of the timeline.")
    ] = Timeline()
    characters: Annotated[
        dict[Id, Character], Field(description="Characters by id, for lines and elements.")
    ] = {}
    assets: Annotated[
        dict[Id, Text], Field(description="Files by id, as paths relative to the project file.")
    ] = {}
    music: Annotated[
        Music | None, Field(description="Background music; null means a voice-only mix.")
    ] = None
    alignment: Annotated[
        Alignment, Field(description="Transcription of every take into timed script words.")
    ] = Alignment()
    captions: Annotated[
        Captions, Field(description="Layout of the caption files and burned-in captions.")
    ] = Captions()
    verification: Annotated[
        Verification, Field(description="Tolerances and thresholds of animonio verify.")
    ] = Verification()
    scenes: Annotated[list[Scene], Field(min_length=1, description="Scenes in playing order.")]
