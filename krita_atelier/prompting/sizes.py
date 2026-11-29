"""The real height of what the user adds, asked to the local model when the table of
workbench.scale does not know it (a robot, a statue, a giraffe). Stdlib only."""
from .llm import LlmError, OllamaClient, parse_json_object

MIN_METRES, MAX_METRES = 0.05, 100.0

_PROMPT = ("How tall is a typical one of the following, standing or placed normally, in metres? "
           'Answer with JSON only: {{"metres": number}}. The thing: {text}')


def ask_real_height(text, client=None):
    """Metres, or None when the model fails or answers something unusable."""
    text = " ".join(str(text or "").split())
    if not text:
        return None
    client = client or OllamaClient()
    try:
        answer = parse_json_object(client.chat(
            [{"role": "user", "content": _PROMPT.format(text=text)}], json_mode=True,
            temperature=0))
    except (LlmError, ValueError):
        return None
    metres = answer.get("metres") if isinstance(answer, dict) else None
    if isinstance(metres, bool) or not isinstance(metres, (int, float)):
        return None
    return float(metres) if MIN_METRES <= metres <= MAX_METRES else None
