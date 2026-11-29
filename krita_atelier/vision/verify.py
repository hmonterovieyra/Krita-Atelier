"""The vision check of a result: did the image get what the user asked for?

The local vision model reads the result and answers a small JSON verdict (met, confidence, why, and
a suggested fix). It is the second half of the self-verification loop: `operations.verified`
uses it to accept a result or retry with another strategy. Pure Python; the caller hands in PNG
bytes or a path (no Krita import).
"""
from dataclasses import dataclass
from pathlib import Path

from ..prompting.llm import LlmError, OllamaClient, parse_json_object

_SYSTEM = (
    "You are the art director of a painting and photo pipeline. You see the result of an edit and "
    "the user's request. Decide whether the result satisfies the request: the subjects asked for, "
    "their count, the colours, the placement and the action. Judge only the request, not taste or "
    "quality, unless the request itself asks for a quality. Answer only with a JSON object: "
    '{"met": true, "confidence": 0.0, "reason": "one sentence", "fix": "what to try otherwise"}'
)


class VisionError(RuntimeError):
    pass


@dataclass(frozen=True)
class Verdict:
    met: bool
    confidence: float
    reason: str
    fix: str


def _read(source):
    if isinstance(source, (bytes, bytearray)):
        return bytes(source)
    return Path(source).read_bytes()


def _flag(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ("true", "yes", "1", "si", "sí"):
            return True
        if text in ("false", "no", "0"):
            return False
    raise ValueError(f"the verdict has no boolean 'met': {value!r}")


def _confidence(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.5
    return min(1.0, max(0.0, round(number, 2)))


def verify_result(image, request, client=None):
    """Verdict of the vision model for `image` (bytes or path) against `request`; VisionError if
    the model is unusable or does not answer a verdict."""
    import base64

    request = " ".join((request or "").split())
    if not request:
        raise ValueError("a verification needs the user's request")
    client = client or OllamaClient()
    message = {"role": "user", "content": f"User request: {request}\nJudge this result.",
               "images": [base64.b64encode(_read(image)).decode()]}
    try:
        content = client.chat([{"role": "system", "content": _SYSTEM}, message], json_mode=True)
        data = parse_json_object(content)
        met = _flag(data.get("met"))
    except (LlmError, ValueError) as exc:
        raise VisionError(f"vision check failed: {exc}") from exc
    return Verdict(met=met, confidence=_confidence(data.get("confidence")),
                   reason=str(data.get("reason") or "").strip(),
                   fix=str(data.get("fix") or "").strip())
