"""The local LLM adapter (Ollama) and the LLM-backed prompt enhancer, against a fake server.

No Ollama needed: the fake answers `/api/chat`, `/api/tags` and `/api/generate` and records the
request bodies. The real server is checked only by the `ATELIER_OLLAMA_IT=1` integration test.
"""
import json
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from krita_atelier.prompting import enhancer, llm
from krita_atelier.prompting.llm import (DEFAULT_MODEL, LlmError, OllamaClient, enhance_with_llm,
                                         parse_json_object)


class Recorder:
    def __init__(self):
        self.requests = []  # (path, body dict)

    def last(self, path=None):
        for request_path, body in reversed(self.requests):
            if path is None or request_path == path:
                return body
        raise AssertionError(f"no request to {path}: {self.requests}")


class FakeOllama(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    rec = None
    reply = "{}"
    status = 200
    tags = []

    def log_message(self, *args):
        pass

    def _send(self, body):
        data = body.encode()
        self.send_response(self.status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.rec.requests.append((self.path, None))
        if self.path == "/api/tags":
            return self._send(json.dumps({"models": [{"name": name} for name in self.tags]}))
        self._send(json.dumps({"version": "0.0-test"}))

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length) or b"{}")
        self.rec.requests.append((self.path, body))
        if self.status != 200:
            return self._send(json.dumps({"error": "boom"}))
        self._send(json.dumps({"message": {"role": "assistant", "content": self.reply},
                               "done": True}))


class ServerMixin:
    reply = "{}"
    status = 200
    tags = []

    def setUp(self):
        self.rec = Recorder()
        handler = type("Handler", (FakeOllama,), {"rec": self.rec, "reply": self.reply,
                                                  "status": self.status, "tags": self.tags})
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = f"http://127.0.0.1:{self.server.server_port}"


class ChatTest(ServerMixin, unittest.TestCase):
    reply = json.dumps({"positive": "a detailed photo of a red apple", "negative": "blurry"})

    def client(self, **kwargs):
        return OllamaClient(self.url, timeout=5, **kwargs)

    def test_chat_sends_the_messages_in_json_mode_and_releases_the_model(self):
        content = self.client().chat([{"role": "user", "content": "hola"}], json_mode=True)
        self.assertEqual(json.loads(content)["negative"], "blurry")
        body = self.rec.last("/api/chat")
        self.assertEqual(body["model"], DEFAULT_MODEL)
        self.assertFalse(body["stream"])
        self.assertEqual(body["keep_alive"], 0)
        self.assertEqual(body["format"], "json")
        self.assertEqual(body["messages"], [{"role": "user", "content": "hola"}])
        self.assertIn("temperature", body["options"])

    def test_chat_without_json_mode_has_no_format(self):
        self.client().chat([{"role": "user", "content": "hola"}])
        self.assertNotIn("format", self.rec.last("/api/chat"))

    def test_server_error_raises_llm_error(self):
        self.server.RequestHandlerClass.status = 500
        with self.assertRaises(LlmError):
            self.client().chat([{"role": "user", "content": "hola"}])
        self.server.RequestHandlerClass.status = 200

    def test_unreachable_server_raises_llm_error(self):
        with self.assertRaises(LlmError):
            OllamaClient("http://127.0.0.1:9", timeout=1).chat([{"role": "user", "content": "x"}])

    def test_unload_asks_for_an_immediate_release(self):
        self.client().unload()
        body = self.rec.last("/api/generate")
        self.assertEqual((body["model"], body["keep_alive"], body["prompt"]), (DEFAULT_MODEL, 0, ""))


class AvailableTest(ServerMixin, unittest.TestCase):
    tags = [DEFAULT_MODEL]

    def test_model_listed_is_available(self):
        self.assertTrue(OllamaClient(self.url, timeout=2).available())

    def test_other_models_only_is_not_available(self):
        client = OllamaClient(self.url, timeout=2, model="qwen3-vl:8b")
        self.assertFalse(client.available())

    def test_server_down_is_not_available(self):
        self.assertFalse(OllamaClient("http://127.0.0.1:9", timeout=1).available())


class StatusTest(ServerMixin, unittest.TestCase):
    tags = [DEFAULT_MODEL]

    def test_ready_missing_and_down(self):
        self.assertEqual(OllamaClient(self.url, timeout=2).status(), "ready")
        self.assertEqual(OllamaClient(self.url, timeout=2, model="other:1b").status(), "missing")
        self.assertEqual(OllamaClient("http://127.0.0.1:9", timeout=1).status(), "down")


class FakeStatusClient:
    def __init__(self, statuses):
        self.statuses, self.calls = list(statuses), 0

    def status(self):
        self.calls += 1
        return self.statuses[min(self.calls - 1, len(self.statuses) - 1)]


class EnsureServerTest(unittest.TestCase):
    def test_ready_never_spawns(self):
        spawned = []
        self.assertTrue(llm.ensure_server(client=FakeStatusClient(["ready"]), binary=sys.executable,
                                          spawn=spawned.append, wait=0))
        self.assertEqual(spawned, [])

    def test_down_starts_the_server_and_waits_until_it_answers(self):
        spawned = []
        ok = llm.ensure_server(client=FakeStatusClient(["down", "down", "ready"]),
                               binary=sys.executable, spawn=lambda args, **kw: spawned.append(args),
                               wait=1, sleep=lambda seconds: None)
        self.assertTrue(ok)
        self.assertEqual(spawned, [[sys.executable, "serve"]])

    def test_an_up_server_without_the_model_is_not_spawned_again(self):
        spawned = []
        self.assertTrue(llm.ensure_server(client=FakeStatusClient(["missing"]),
                                          binary=sys.executable, spawn=spawned.append, wait=0))
        self.assertEqual(spawned, [])

    def test_missing_binary_or_never_up(self):
        self.assertFalse(llm.ensure_server(client=FakeStatusClient(["down"]),
                                           binary="/nope/ollama", wait=0))
        self.assertFalse(llm.ensure_server(client=FakeStatusClient(["down"]), binary=sys.executable,
                                           spawn=lambda *a, **k: None, wait=0, sleep=lambda s: None))


class JsonParsingTest(unittest.TestCase):
    def test_plain_object(self):
        self.assertEqual(parse_json_object('{"a": 1}'), {"a": 1})

    def test_fenced_block(self):
        self.assertEqual(parse_json_object('Here:\n```json\n{"a": [1, 2]}\n```\nDone'), {"a": [1, 2]})

    def test_prose_around_an_object(self):
        self.assertEqual(parse_json_object('Sure {"a": {"b": "c"}} bye'), {"a": {"b": "c"}})

    def test_no_object_raises(self):
        with self.assertRaises(LlmError):
            parse_json_object("no json here")

    def test_a_list_is_not_an_object(self):
        with self.assertRaises(LlmError):
            parse_json_object("[1, 2]")


class EnhanceWithLlmTest(ServerMixin, unittest.TestCase):
    reply = json.dumps({"positive": "a red apple on a wooden table, photorealistic, sharp focus",
                        "negative": "blurry, text"})
    tags = [DEFAULT_MODEL]

    def enhance(self, **kwargs):
        return enhance_with_llm("una manzana roja sobre una mesa",
                                kwargs.pop("style", "photo"), kwargs.pop("techniques", ()),
                                client=kwargs.pop("client", OllamaClient(self.url, timeout=5)), **kwargs)

    def test_translates_and_returns_the_model_prompts(self):
        result = self.enhance()
        self.assertTrue(result.positive.startswith("a red apple on a wooden table"))
        self.assertEqual(result.negative, "blurry, text")
        self.assertEqual((result.language, result.warnings, result.source), ("es", [], "llm"))
        body = self.rec.last("/api/chat")
        self.assertEqual(body["format"], "json")
        self.assertIn("una manzana roja", body["messages"][-1]["content"])

    def test_the_users_emphasis_survives_the_translation(self):
        # the model translated "(sombrero rojo:1.5)" to a plain "red hat": the weight was lost
        self.server.RequestHandlerClass.reply = json.dumps({
            "positive": "a cat with a red hat, in a garden, photorealistic",
            "negative": "blurry", "emphasized": ["red hat"]})
        result = enhance_with_llm("un gato con un (sombrero rojo:1.5) en un jardín", "photo",
                                  client=OllamaClient(self.url, timeout=5))
        self.assertEqual(result.positive, "a cat with a (red hat:1.5), in a garden, photorealistic")
        system = self.rec.last("/api/chat")["messages"][0]["content"]
        self.assertIn("(phrase:1.4)", system)  # the model is told to keep it

    def test_emphasis_the_model_kept_is_not_doubled(self):
        self.server.RequestHandlerClass.reply = json.dumps({
            "positive": "portrait of a woman, ((green eyes)), soft light", "negative": "blurry",
            "emphasized": ["green eyes"]})
        result = enhance_with_llm("retrato de una mujer, ((ojos verdes)), luz suave", "photo",
                                  client=OllamaClient(self.url, timeout=5))
        self.assertEqual(result.positive, "portrait of a woman, ((green eyes)), soft light")

    def test_a_lost_phrase_is_put_back_with_its_weight(self):
        self.server.RequestHandlerClass.reply = json.dumps({
            "positive": "a cat in a garden, photorealistic", "negative": "blurry"})
        result = enhance_with_llm("a cat with a (red hat:1.3) in a garden", "photo",
                                  client=OllamaClient(self.url, timeout=5))
        self.assertEqual(result.positive, "(red hat:1.3), a cat in a garden, photorealistic")

    def test_kept_weights_without_a_list_are_left_as_they_are(self):
        # the model kept the weight but listed no translation: nothing is added in Spanish
        self.server.RequestHandlerClass.reply = json.dumps({
            "positive": "a cat with a (red hat:1.5) in a garden", "negative": "blurry"})
        result = enhance_with_llm("un gato con un (sombrero rojo:1.5) en un jardín", "photo",
                                  client=OllamaClient(self.url, timeout=5))
        self.assertEqual(result.positive, "a cat with a (red hat:1.5) in a garden")

    def test_a_weight_without_brackets_is_repaired(self):
        self.server.RequestHandlerClass.reply = json.dumps({
            "positive": "a dog running on the beach, without collar:0.8", "negative": "blurry"})
        result = enhance_with_llm("un perro (sin collar:0.8) corriendo en la playa", "photo",
                                  client=OllamaClient(self.url, timeout=5))
        self.assertEqual(result.positive, "a dog running on the beach, (without collar:0.8)")

    def test_a_lost_weight_is_translated_on_its_own_when_not_listed(self):
        replies = [json.dumps({"positive": "a cat with a red hat in a garden", "negative": "blurry"}),
                   json.dumps({"phrases": ["red hat"]})]

        class Queue:
            def __init__(self):
                self.calls = []

            def chat(self, messages, json_mode=False, temperature=0.4):
                self.calls.append(messages)
                return replies[len(self.calls) - 1]
        client = Queue()
        result = enhance_with_llm("un gato con un (sombrero rojo:1.5) en un jardín", "photo",
                                  client=client)
        self.assertEqual(result.positive, "a cat with a (red hat:1.5) in a garden")
        self.assertIn("sombrero rojo", client.calls[1][-1]["content"])

    def test_technique_phrases_and_style_reach_the_model(self):
        self.enhance(style="painting", techniques=[("oil_impasto", 0.7)])
        prompt_text = self.rec.last("/api/chat")["messages"][-1]["content"]
        self.assertIn("thick oil paint impasto", prompt_text)
        self.assertIn("in the style of Vincent van Gogh", prompt_text)
        self.assertIn("painting", prompt_text)

    def test_server_down_falls_back_to_the_rule_based_enhancer(self):
        result = enhance_with_llm("una manzana roja", "photo",
                                  client=OllamaClient("http://127.0.0.1:9", timeout=1))
        rules = enhancer.enhance("una manzana roja", "photo")
        self.assertEqual((result.positive, result.negative), (rules.positive, rules.negative))
        self.assertEqual((result.language, result.warnings, result.source), ("es", ["prompt_not_english"], "rules"))

    def test_unusable_answer_falls_back(self):
        self.server.RequestHandlerClass.reply = "I cannot do that"
        result = self.enhance()
        self.assertEqual(result.source, "rules")
        self.server.RequestHandlerClass.reply = json.dumps({"positive": "", "negative": "x"})
        self.assertEqual(self.enhance().source, "rules")

    def test_photo_negative_never_asks_to_avoid_photorealism(self):
        self.server.RequestHandlerClass.reply = json.dumps({
            "positive": "a red apple, photorealistic, sharp focus",
            "negative": "photorealistic, blurry, photo, blurry, 3d render"})
        self.assertEqual(self.enhance().negative, "blurry")
        painting = self.enhance(style="painting")
        self.assertEqual(painting.negative, "photorealistic, blurry, photo, 3d render")

    def test_empty_prompt_is_rejected_before_any_call(self):
        with self.assertRaises(ValueError):
            enhance_with_llm("   ", "photo", client=OllamaClient(self.url, timeout=5))
        self.assertEqual(self.rec.requests, [])


class ScriptedClient:
    """Answers every chat with `reply` (or raises it when it is an exception); records calls."""

    def __init__(self, reply):
        self.reply, self.calls = reply, []

    def chat(self, messages, json_mode=False, temperature=0.4):
        self.calls.append((messages, json_mode))
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


class PrepareForKleinTest(unittest.TestCase):
    def test_translates_and_improves_into_one_english_instruction(self):
        client = ScriptedClient(json.dumps({"instruction": "a navy blue jacket with gold buttons"}))
        result = llm.prepare_for_klein("  un saco azul marino,  con botones dorados ",
                                       client=client)
        self.assertEqual((result.positive, result.negative, result.language, result.warnings,
                          result.source),
                         ("a navy blue jacket with gold buttons", "", "es", [], "llm"))
        (messages, json_mode), = client.calls
        system, user = messages[0]["content"], messages[-1]["content"]
        self.assertTrue(json_mode)
        self.assertIn("FLUX.2 Klein", system)
        self.assertIn("never add one the words do not name", system)
        # no example nouns: "hurón = ferret" made the real model add a ferret to "a sad smile"
        self.assertNotIn("ferret", system)
        self.assertIn("never a comma-separated list of tags", system)
        self.assertIn("un saco azul marino, con botones dorados", user)

    def test_the_words_are_kept_about_what_they_describe(self):
        # without it the real model read "con raya al costado" as "a car with a stripe on the side"
        client = ScriptedClient(json.dumps({"instruction": "with a side part"}))
        llm.prepare_for_klein("con raya al costado", client=client, about="the new hairstyle")
        user = client.calls[0][0][-1]["content"]
        self.assertIn("These words describe the new hairstyle", user)
        self.assertIn("add no other subject", user)
        self.assertIn("con raya al costado", user)
        client = ScriptedClient(json.dumps({"instruction": "make the sky an orange sunset"}))
        llm.prepare_for_klein("cielo naranja", client=client)
        self.assertNotIn("These words describe", client.calls[0][0][-1]["content"])

    def test_english_text_is_improved_too(self):
        client = ScriptedClient(json.dumps({"instruction": "make the shirt bright red"}))
        result = llm.prepare_for_klein("shirt red", client=client)
        self.assertEqual((result.positive, result.language, result.source),
                         ("make the shirt bright red", "en", "llm"))

    def test_the_users_text_is_kept_when_the_model_fails_or_answers_nothing(self):
        for reply in (LlmError("down"), "no json here", json.dumps({"instruction": " "}),
                      json.dumps({"positive": "a tag, list"})):
            result = llm.prepare_for_klein("con raya al costado", client=ScriptedClient(reply))
            self.assertEqual((result.positive, result.negative, result.source),
                             ("con raya al costado", "", "user"), reply)

    def test_empty_text_is_rejected_before_any_call(self):
        client = ScriptedClient("{}")
        with self.assertRaises(ValueError):
            llm.prepare_for_klein("   ", client=client)
        self.assertEqual(client.calls, [])


class PrepareConceptTest(unittest.TestCase):
    def test_the_english_noun_phrase_of_what_to_find(self):
        client = ScriptedClient(json.dumps({"concept": "blue shirt"}))
        result = llm.prepare_concept("camisa azul", client=client)
        self.assertEqual((result.positive, result.negative, result.language, result.source),
                         ("blue shirt", "", "en" if enhancer.detect_language("camisa azul") == "en"
                          else "es", "llm"))
        (messages, json_mode), = client.calls
        self.assertTrue(json_mode)
        self.assertIn("SAM 3", messages[0]["content"])
        self.assertIn("hurón = ferret", messages[0]["content"])
        self.assertIn("camisa azul", messages[-1]["content"])

    def test_the_text_is_kept_when_the_model_fails_or_answers_a_sentence(self):
        long = json.dumps({"concept": "the man on the left who is wearing a hat and a coat"})
        for reply in (LlmError("down"), "nothing", json.dumps({"concept": ""}), long):
            result = llm.prepare_concept("el hurón", client=ScriptedClient(reply))
            self.assertEqual((result.positive, result.source), ("el hurón", "user"), reply)

    def test_empty_text_is_rejected_before_any_call(self):
        client = ScriptedClient("{}")
        with self.assertRaises(ValueError):
            llm.prepare_concept(" ", client=client)
        self.assertEqual(client.calls, [])


if __name__ == "__main__":
    unittest.main()
