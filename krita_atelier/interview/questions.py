"""Questions built from the analysis, their defaults, and the section they become in a recipe.

Pure Python: the docker renders these questions and `i18n` translates their `label` keys.
"""
from dataclasses import dataclass, field

from ..vision.analyze import aspects_present

COLOR_MODES = ("full", "bw", "sepia")
PER_OBJECT = "per_object"
FINISHING = ("focus", "depth_of_field", "hdr", "grain", "vignette")

_BW_HINTS = ("blanco y negro", "black and white", "b&w", "monochrome", "monocromo", "grisalla")
_SEPIA_HINTS = ("sepia", "sepia")


@dataclass(frozen=True)
class Question:
    key: str  # unique answer key, e.g. "interview.take_from#1" or "interview.color"
    label: str  # i18n key for the question text
    kind: str  # "checklist" (per option bool), "choice" (one option), "multi" (subset)
    options: tuple = ()
    default: object = None
    params: dict = field(default_factory=dict)


def _color_default(prompt):
    lowered = prompt.lower()
    if any(hint in lowered for hint in _BW_HINTS):
        return "bw"
    if any(hint in lowered for hint in _SEPIA_HINTS):
        return "sepia"
    return "full"


def build_interview(analyses, prompt="", style="photo"):
    """Questions from the analyses and the prompt, in the order the docker shows them."""
    questions = []
    for number, analysis in enumerate(analyses, start=1):
        aspects = aspects_present(analysis.data)
        if not aspects:
            continue
        questions.append(Question(
            key=f"interview.take_from#{number}", label="interview.take_from", kind="checklist",
            options=tuple(aspects), default={aspect: True for aspect in aspects},
            params={"photo": number, "path": analysis.path}))
    has_objects = any(analysis.data.get("objects") for analysis in analyses)
    color_options = COLOR_MODES + ((PER_OBJECT,) if has_objects else ())
    questions.append(Question(key="interview.color", label="interview.color", kind="choice",
                              options=color_options, default=_color_default(prompt)))
    questions.append(Question(key="interview.finishing", label="interview.finishing", kind="multi",
                              options=FINISHING, default=()))
    return questions


def default_answers(questions):
    """One answer per question, copied so callers can edit it without touching the questions."""
    answers = {}
    for question in questions:
        value = question.default
        answers[question.key] = dict(value) if isinstance(value, dict) else (
            list(value) if isinstance(value, (list, tuple)) else value)
    return answers


def _check(question, value):
    if question.kind == "checklist":
        if not isinstance(value, dict):
            raise ValueError(f"{question.key} needs a dict of options")
        unknown = [option for option in value if option not in question.options]
        if unknown:
            raise ValueError(f"unknown options for {question.key}: {unknown}")
        return {option: bool(value.get(option, question.default.get(option, False)))
                for option in question.options}
    if question.kind == "choice":
        if value not in question.options:
            raise ValueError(f"{question.key} must be one of {question.options}, got {value!r}")
        return value
    if question.kind == "multi":
        value = list(value)
        unknown = [option for option in value if option not in question.options]
        if unknown:
            raise ValueError(f"unknown options for {question.key}: {unknown}")
        return [option for option in question.options if option in value]
    raise ValueError(f"unknown question kind {question.kind!r}")


def validate_answers(questions, answers):
    """Every question answered with a valid value; missing ones take their default."""
    unknown = [key for key in answers if key not in {question.key for question in questions}]
    if unknown:
        raise ValueError(f"unknown answers: {unknown}")
    defaults = default_answers(questions)
    return {question.key: _check(question, answers.get(question.key, defaults[question.key]))
            for question in questions}


def interview_section(questions, answers):
    """The recipe block: what to take from each reference, the colour mode and the finishing."""
    answers = validate_answers(questions, answers)
    references = []
    for question in questions:
        if question.kind != "checklist":
            continue
        take = [option for option in question.options if answers[question.key][option]]
        if take:
            references.append({"reference": question.params["photo"], "take": take})
    color = next((answers[key] for key in answers if key == "interview.color"), "full")
    finishing = next((answers[key] for key in answers if key == "interview.finishing"), [])
    return {"references": references, "color": color, "finishing": finishing}
