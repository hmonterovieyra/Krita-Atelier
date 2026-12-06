"""Local LLM adapter (Ollama) and the LLM-backed prompt enhancer (stdlib only, no PyQt/Krita).

The model translates any language into English and rewrites the prompt for SDXL, answering with a
small JSON object; `prepare_for_klein` and `prepare_concept` prepare the other free texts the same
way (one English instruction for FLUX.2 Klein, one English noun phrase for SAM 3). It runs with
`keep_alive: 0`, so the model leaves the VRAM as soon as the reply arrives and an image job can
use the GPU afterwards. When Ollama is missing, slow or answers garbage, `enhance_with_llm` falls
back to the rule-based enhancer unchanged and the other two keep the user's words.
"""
import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request

from . import enhancer

OLLAMA_URL = "http://127.0.0.1:11434"
DEFAULT_MODEL = "gemma3:4b"
DEFAULT_TIMEOUT = 90
DEFAULT_OLLAMA_BIN = os.path.join(os.path.expanduser("~"), ".local", "opt", "ollama", "bin", "ollama")


class LlmError(RuntimeError):
    pass


def parse_json_object(text):
    """The JSON object inside `text` (around prose or a ```json fence); LlmError otherwise."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise LlmError(f"no JSON object in the model answer: {text[:120]!r}")
    try:
        data = json.loads(text[start:end + 1])
    except ValueError as exc:
        raise LlmError(f"invalid JSON in the model answer: {exc}") from exc
    if not isinstance(data, dict):
        raise LlmError("the model answer is not a JSON object")
    return data


class OllamaClient:
    def __init__(self, base_url=OLLAMA_URL, model=DEFAULT_MODEL, timeout=DEFAULT_TIMEOUT):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    def _request(self, method, path, payload=None):
        body = json.dumps(payload).encode() if payload is not None else None
        request = urllib.request.Request(self.base_url + path, data=body, method=method,
                                         headers={"Content-Type": "application/json"} if body else {})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return json.loads(response.read() or b"{}")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")
            try:
                detail = json.loads(detail)["error"]
            except (ValueError, KeyError, TypeError):
                pass
            raise LlmError(f"Ollama rejected {path}: {detail}") from exc
        except (urllib.error.URLError, OSError) as exc:
            raise LlmError(f"Ollama not reachable at {self.base_url}: {exc}") from exc

    def chat(self, messages, json_mode=False, temperature=0.4):
        """The assistant's text for `messages`; the model is released right after the reply."""
        payload = {"model": self.model, "messages": messages, "stream": False, "keep_alive": 0,
                   "options": {"temperature": temperature}}
        if json_mode:
            payload["format"] = "json"
        data = self._request("POST", "/api/chat", payload)
        try:
            content = data["message"]["content"]
        except (KeyError, TypeError) as exc:
            raise LlmError(f"unexpected Ollama answer: {data!r}") from exc
        if not isinstance(content, str):
            raise LlmError("the model answer has no text")
        return content

    def status(self):
        """'ready' (server and model), 'missing' (server without this model) or 'down'."""
        try:
            data = self._request("GET", "/api/tags")
        except LlmError:
            return "down"
        names = [entry.get("name") or entry.get("model") for entry in data.get("models", [])]
        return "ready" if self.model in names else "missing"

    def available(self):
        """True when the server answers and has this model pulled."""
        return self.status() == "ready"

    def unload(self):
        """Release the model from VRAM now (also covered by chat's keep_alive: 0)."""
        try:
            self._request("POST", "/api/generate", {"model": self.model, "prompt": "", "keep_alive": 0})
        except LlmError:
            pass


_EXACT_NOUNS = (
    "- Translate every noun by its exact meaning: an animal must stay that exact animal "
    "(hurón = ferret, never a monkey or a weasel), an object must stay that exact object. Never "
    "substitute a similar or more common animal, object or person, and never add or drop one.\n"
)

_SYSTEM = (
    "You are the prompt engineer of Krita Atelier, a Krita plugin that renders with Stable "
    "Diffusion XL. Rewrite the user's prompt as one English positive prompt and one negative "
    "prompt.\n"
    "- Translate to English. Keep every subject, action, number, colour and place the user wrote; "
    "never invent subjects, people or objects.\n"
    "- The positive prompt is a comma-separated list of visual phrases (under 75 words), never "
    "sentences or explanations.\n"
    "- Apply the style and technique constraints exactly as given, with their weights.\n"
    "- The user may weigh a phrase as (phrase:1.4), (phrase) or ((phrase)): keep that exact weight "
    "syntax around the translated phrase, and list the translated weighted phrases, in order, as "
    "\"emphasized\".\n"
    "- The negative prompt lists defects to avoid (blur, bad anatomy, extra limbs, low quality, "
    "text, watermark, signature), plus 'photo, photorealistic, 3d render' for painting.\n"
    + _EXACT_NOUNS +
    "Answer only with a JSON object: {\"positive\": \"...\", \"negative\": \"...\", "
    "\"emphasized\": [\"...\"]}."
)

# No example nouns here: the SDXL prompt's "hurón = ferret" example made the model put a ferret
# into texts that named no animal ("a sad smile" came back as "A ferret with a sad smile").
_SAME_NOUNS = (
    "- Use only the subjects and objects the user named, each translated by its exact meaning; "
    "never add one the words do not name, and never swap one for a similar or more common one. "
    "Words that name no subject (an expression, a colour, a light) stay without a subject.\n"
)

_KLEIN_SYSTEM = (
    "You prepare the user's words for FLUX.2 Klein, an image editor that follows plain "
    "instructions, inside Krita Atelier. Rewrite the words as one clear, concrete English phrase "
    "(under 40 words) that says exactly what the picture should show or how it should change.\n"
    "- Translate to English when the words are in another language; improve English words the "
    "same way. Keep every action, number, colour and place the user wrote.\n"
    "- Keep the user's form: a description stays a description (\"a black leather jacket with "
    "silver zips\"), an order stays an order (\"make the sky an orange sunset\"), a fragment stays a "
    "fragment (\"with a side part\"). Never start "
    "with \"Show\", \"Depict\" or \"An image of\".\n"
    "- Write natural language, never a comma-separated list of tags; no quality words "
    "(masterpiece, best quality, 8k, highly detailed) and no weights.\n"
    + _SAME_NOUNS +
    "Answer only with a JSON object: {\"instruction\": \"...\"}."
)

_CONCEPT_SYSTEM = (
    "You prepare the user's words for SAM 3, a model that finds things in a picture from a short "
    "English noun phrase. Turn the words into that noun phrase: the thing to find, with the "
    "colour or kind the user gave, 1 to 5 words, no verbs, no article, no sentence. The answer is "
    "always English, never the user's language (camisa azul = blue shirt; el gato gris = grey "
    "cat; las sillas de madera = wooden chairs; hurón = ferret).\n"
    + _SAME_NOUNS +
    "Answer only with a JSON object: {\"concept\": \"...\"}."
)

CONCEPT_MAX_WORDS = 6


def _user_message(text, style, techniques):
    lines = [f"User prompt ({enhancer.detect_language(text)}): {text}", f"Rendering style: {style}"]
    constraints = enhancer.describe_style(style, techniques)
    if constraints:
        lines.append("Technique constraints: " + "; ".join(constraints))
    return "\n".join(lines)


def _clean_negative(negative, style):
    """Comma list without repeats; for a photo, never ask to avoid photorealism (the model mixes
    the painting negative into a photo prompt)."""
    parts = []
    for part in negative.split(","):
        part = part.strip()
        if not part or part in parts:
            continue
        if style == "photo" and part.lower() in ("photorealistic", "photo", "3d render"):
            continue
        parts.append(part)
    return ", ".join(parts)


def _keep_emphasis(positive, text, data, client):
    """The model often drops or mangles the user's weights: repair "phrase:0.8", and when a weight
    is still missing put it back on the translated phrase (asked for on its own when the model
    did not list it). Nothing is added in the user's language."""
    positive = enhancer.fix_bare_weights(positive)
    spans = enhancer.emphasis(text)
    if not spans or len(enhancer.emphasis(positive)) >= len(spans):
        return positive
    english = data.get("emphasized")
    if not isinstance(english, list) or len(english) != len(spans):
        english = _translate_phrases([phrase for phrase, _ in spans], text, client)
    if english is None:
        return positive
    return enhancer.restore_emphasis(positive, [(str(t).strip() or p, w) for (p, w), t
                                                in zip(spans, english)])


def _translate_phrases(phrases, text, client):
    """The English of each phrase, or None (the user's own words when they are English)."""
    if enhancer.detect_language(text) == "en":
        return phrases
    try:
        content = client.chat([{"role": "system", "content": "Translate each phrase to English. "
                                "Answer only with a JSON object: {\"phrases\": [\"...\"]}."},
                               {"role": "user", "content": json.dumps(phrases, ensure_ascii=False)}],
                              json_mode=True)
        english = parse_json_object(content).get("phrases")
    except (LlmError, TypeError, ValueError):
        return None
    return english if isinstance(english, list) and len(english) == len(phrases) else None


def enhance_with_llm(user_prompt, style="photo", techniques=(), client=None):
    """LLM translation + enhancement; the rule-based enhancer when the model is unavailable.

    `techniques` is what `enhancer.enhance` accepts: (catalog id, weight) pairs."""
    text = " ".join(user_prompt.split())
    if not text:
        raise ValueError("prompt is empty")
    if style not in enhancer.STYLES:
        raise ValueError(f"unknown style {style!r}; expected one of {enhancer.STYLES}")
    client = client or OllamaClient()
    try:
        content = client.chat([{"role": "system", "content": _SYSTEM},
                               {"role": "user", "content": _user_message(text, style, techniques)}],
                              json_mode=True)
        data = parse_json_object(content)
        positive = str(data.get("positive") or "").strip()
        negative = _clean_negative(str(data.get("negative") or ""), style)
        if len(positive) < 8 or not negative:
            raise LlmError("the model returned an empty prompt")
        positive = _keep_emphasis(positive, text, data, client)
    except (LlmError, TypeError, ValueError):
        return enhancer.enhance(text, style, techniques)
    return enhancer.EnhancedPrompt(positive=positive, negative=negative,
                                   language=enhancer.detect_language(text), warnings=[], source="llm")


def _kept(text):
    """The user's words as they are (the model is off, failed or answered nothing usable)."""
    return enhancer.EnhancedPrompt(positive=text, negative="",
                                   language=enhancer.detect_language(text), warnings=[],
                                   source="user")


def _prepare(text, system, key, client, max_words=None, about=""):
    """One JSON field the model wrote for `text`, as an EnhancedPrompt; the text kept otherwise."""
    text = " ".join(text.split())
    if not text:
        raise ValueError("text is empty")
    client = client or OllamaClient()
    try:
        content = client.chat([{"role": "system", "content": system},
                               {"role": "user", "content": _words_message(text, about)}],
                              json_mode=True)
        answer = " ".join(str(parse_json_object(content).get(key) or "").split()).strip(" .")
    except (LlmError, TypeError, ValueError):
        return _kept(text)
    if not answer or (max_words and len(answer.split()) > max_words):
        return _kept(text)
    return enhancer.EnhancedPrompt(positive=answer, negative="",
                                   language=enhancer.detect_language(text), warnings=[],
                                   source="llm")


def _words_message(text, about):
    """The user message: the words, and what they describe when known (a fragment such as "con
    raya al costado" needs it: alone, the real model read it as "a car with a stripe")."""
    if not about:
        return f"User words: {text}"
    return (f"These words describe {about}; keep them about it and add no other subject.\n"
            f"User words: {text}")


def prepare_for_klein(text, client=None, about=""):
    """The user's words as one clear English instruction for FLUX.2 Klein (translated when
    needed and improved, never a tag list), about `about` when given ("the new hairstyle"); the
    words unchanged (source "user") when the model is unavailable."""
    return _prepare(text, _KLEIN_SYSTEM, "instruction", client, about=about)


def prepare_concept(text, client=None):
    """The short English noun phrase SAM 3 looks for ("camisa azul" -> "blue shirt"); the words
    unchanged (source "user") when the model is unavailable or answers more than a phrase."""
    return _prepare(text, _CONCEPT_SYSTEM, "concept", client, max_words=CONCEPT_MAX_WORDS)


def ensure_server(client=None, binary=None, wait=20, spawn=None, sleep=time.sleep):
    """Start the local Ollama server when it is down; True once it answers.

    Uses the `ollama` on PATH or the user-space install; returns False when there is no binary or
    the server never comes up. The caller decides when to call it (the docker does it from a
    button, never silently)."""
    client = client or OllamaClient()
    if client.status() in ("ready", "missing"):  # the server is up; missing is a pull, not a start
        return True
    path = binary or shutil.which("ollama") or DEFAULT_OLLAMA_BIN
    if not os.path.isfile(path):
        return False
    (spawn or subprocess.Popen)([path, "serve"], stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, start_new_session=True)
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        if client.status() in ("ready", "missing"):
            return True
        sleep(0.5)
    return client.status() in ("ready", "missing")
