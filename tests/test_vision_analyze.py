"""Reference analysis through the local vision model, against a fake Ollama server.

The model reads one image and answers a small JSON object; the adapter normalizes it (strings,
hex palette, boxes inside the image) so the interview and the operations can trust its shape.
"""
import base64
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from krita_atelier.vision import analyze as vision

PNG = b"\x89PNG\r\n\x1a\n" + b"fake image bytes"


class Recorder:
    def __init__(self):
        self.requests = []

    def last(self):
        return self.requests[-1][1]


class FakeOllama(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    rec = None
    reply = "{}"
    status = 200

    def log_message(self, *args):
        pass

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length) or b"{}")
        self.rec.requests.append((self.path, body))
        data = json.dumps({"message": {"role": "assistant", "content": self.reply}}).encode()
        self.send_response(self.status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class FakeServer(unittest.TestCase):
    reply = "{}"
    status = 200

    def setUp(self):
        self.rec = Recorder()
        handler = type("Handler", (FakeOllama,), {"rec": self.rec, "reply": self.reply,
                                                  "status": self.status})
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def client(self):
        from krita_atelier.prompting.llm import OllamaClient
        return OllamaClient(self.url, timeout=5)


FULL = {
    "caption": "a woman in a red dress at a cafe table",
    "subjects": ["woman"],
    "faces": [{"description": "front-facing woman, dark hair", "bbox": [0.3, 0.1, 0.2, 0.2]}],
    "pose": "sitting, three-quarter view",
    "composition": "centered subject, cafe in the background",
    "palette": ["#AA1122", "#F0E6D2", "#2B2B2B"],
    "lighting": "warm window light from the left",
    "style": "photograph",
    "medium": "digital photo",
    "clothing": "red dress, pearl earrings",
    "background": "cafe interior with blurred tables",
    "objects": [{"name": "coffee cup", "bbox": [0.5, 0.7, 0.1, 0.1]},
                {"name": "chair", "bbox": [0.1, 0.6, 0.3, 0.4]}],
}


class AnalyzeTest(FakeServer, unittest.TestCase):
    reply = json.dumps(FULL)

    def test_sends_the_image_and_returns_a_normalized_analysis(self):
        result = vision.analyze_image(PNG, self.client())
        body = self.rec.last()
        from krita_atelier.prompting.llm import DEFAULT_MODEL
        self.assertEqual(body["model"], DEFAULT_MODEL)
        self.assertEqual(body["format"], "json")
        self.assertEqual(body["keep_alive"], 0)
        self.assertEqual(body["messages"][-1]["images"], [base64.b64encode(PNG).decode()])
        self.assertIn("JSON", body["messages"][0]["content"])
        self.assertEqual(result.data["subjects"], ["woman"])
        self.assertEqual(result.data["palette"], ["#aa1122", "#f0e6d2", "#2b2b2b"])
        self.assertEqual(result.data["faces"][0]["bbox"], [0.3, 0.1, 0.2, 0.2])
        self.assertEqual([o["name"] for o in result.data["objects"]], ["coffee cup", "chair"])
        self.assertEqual((result.kind, result.path), ("reference", ""))

    def test_the_box_is_clamped_and_invalid_entries_dropped(self):
        self.server.RequestHandlerClass.reply = json.dumps(
            {"objects": [{"name": "lamp", "bbox": [1.2, -0.1, 0.5, 2.0]},
                         {"name": ""}, "not an object",
                         {"bbox": [0.1, 0.1, 0.1, 0.1]}],
             "palette": ["red", "#12345", "#ABCDEF", 42]})
        data = vision.analyze_image(PNG, self.client()).data
        self.assertEqual(data["objects"], [{"name": "lamp", "bbox": [1.0, 0.0, 0.5, 1.0]}])
        self.assertEqual(data["palette"], ["#abcdef"])

    def test_a_path_is_read_and_kept_in_the_result(self):
        import os
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as handle:
            handle.write(PNG)
            path = handle.name
        self.addCleanup(os.unlink, path)
        result = vision.analyze_image(path, self.client())
        self.assertEqual(result.path, path)
        self.assertEqual(self.rec.last()["messages"][-1]["images"], [base64.b64encode(PNG).decode()])

    def test_garbage_answer_raises(self):
        self.server.RequestHandlerClass.reply = "I see a woman"
        with self.assertRaises(vision.VisionError):
            vision.analyze_image(PNG, self.client())

    def test_unreachable_server_raises(self):
        from krita_atelier.prompting.llm import OllamaClient
        with self.assertRaises(vision.VisionError):
            vision.analyze_image(PNG, OllamaClient("http://127.0.0.1:9", timeout=1))


class ReferenceListTest(FakeServer, unittest.TestCase):
    reply = json.dumps(FULL)

    def test_one_analysis_per_reference(self):
        results = vision.analyze_references([PNG, PNG], self.client())
        self.assertEqual([r.kind for r in results], ["reference", "reference"])
        self.assertEqual(len(self.rec.requests), 2)


class MoodTest(FakeServer, unittest.TestCase):
    reply = json.dumps({"mood": " golden hour light, warm earthy tones,  film grain "})

    def test_all_images_go_in_one_request_and_the_mood_is_cleaned(self):
        mood = vision.describe_mood([PNG, PNG], self.client())
        self.assertEqual(mood, "golden hour light, warm earthy tones, film grain")
        self.assertEqual(len(self.rec.requests), 1)
        images = self.rec.last()["messages"][-1]["images"]
        self.assertEqual(images, [base64.b64encode(PNG).decode()] * 2)


class EmptyMoodTest(FakeServer, unittest.TestCase):
    reply = json.dumps({"mood": "   "})

    def test_an_empty_mood_raises(self):
        with self.assertRaises(vision.VisionError):
            vision.describe_mood([PNG], self.client())


class MarkedObjectTest(FakeServer, unittest.TestCase):
    reply = json.dumps({"object": "  the red fox sitting in the snow. "})

    def test_names_the_marked_object_in_one_request(self):
        self.assertEqual(vision.describe_marked(PNG, self.client()), "the red fox sitting in the snow")
        self.assertEqual(len(self.rec.requests), 1)
        message = self.rec.last()["messages"][-1]
        self.assertEqual(message["images"], [base64.b64encode(PNG).decode()])

    def test_asks_for_what_is_inside_the_green_outline(self):
        vision.describe_marked(PNG, self.client())
        system, user = self.rec.last()["messages"]
        self.assertIn("green outline", system["content"])
        self.assertIn("green outline", user["content"])

    def test_asks_to_name_everything_marked_not_only_one_part(self):
        # a glass with a straw was named "pink plastic drinking straw": Klein removed only that
        vision.describe_marked(PNG, self.client())
        system, user = self.rec.last()["messages"]
        self.assertIn("everything inside the green outline", system["content"])
        self.assertIn("the glass of juice with a pink straw", system["content"])
        self.assertIn("everything", user["content"])


class NamePointedTest(FakeServer, unittest.TestCase):
    reply = json.dumps({"object": "  Cat. "})

    def test_names_what_a_stroke_points_at_in_one_request(self):
        self.assertEqual(vision.name_pointed(PNG, self.client()), "Cat")
        self.assertEqual(len(self.rec.requests), 1)
        system, user = self.rec.last()["messages"]
        self.assertIn("green stroke", system["content"])
        self.assertIn("object detector", system["content"])
        self.assertEqual(user["images"], [base64.b64encode(PNG).decode()])

    def test_a_selection_is_named_inside_its_outline(self):
        vision.name_pointed(PNG, self.client(), pointer="outline")
        system, _user = self.rec.last()["messages"]
        self.assertIn("green outline", system["content"])
        self.assertNotIn("green stroke", system["content"])


class PictureMediumTest(FakeServer, unittest.TestCase):
    reply = json.dumps({"photo": False, "medium": "  Pencil sketch. "})

    def test_says_whether_the_picture_is_a_photo_and_its_technique(self):
        self.assertEqual(vision.picture_medium(PNG, self.client()), (False, "pencil sketch"))
        self.assertEqual(len(self.rec.requests), 1)
        system, user = self.rec.last()["messages"]
        self.assertIn("real photograph", system["content"])
        self.assertEqual(user["images"], [base64.b64encode(PNG).decode()])


class PhotoMediumTest(FakeServer, unittest.TestCase):
    reply = json.dumps({"photo": "yes", "medium": ""})

    def test_a_photo_needs_no_technique_and_a_non_boolean_answer_is_refused(self):
        with self.assertRaises(vision.VisionError):
            vision.picture_medium(PNG, self.client())


class EmptyDrawingMediumTest(FakeServer, unittest.TestCase):
    reply = json.dumps({"photo": False, "medium": " "})

    def test_a_drawing_without_its_technique_raises(self):
        with self.assertRaises(vision.VisionError):
            vision.picture_medium(PNG, self.client())


class EmptyNamePointedTest(FakeServer, unittest.TestCase):
    reply = json.dumps({"object": " "})

    def test_nothing_named_raises(self):
        with self.assertRaises(vision.VisionError):
            vision.name_pointed(PNG, self.client())


class EmptyMarkedObjectTest(FakeServer, unittest.TestCase):
    reply = json.dumps({"object": ""})

    def test_nothing_named_raises(self):
        with self.assertRaises(vision.VisionError):
            vision.describe_marked(PNG, self.client())


class AspectsTest(unittest.TestCase):
    def test_only_detected_aspects_in_a_fixed_order(self):
        data = {"faces": [{"description": "x"}], "palette": ["#ffffff"], "objects": [],
                "background": "street", "subjects": ["cat"]}
        self.assertEqual(vision.aspects_present(data), ["subjects", "faces", "palette", "background"])

    def test_empty_analysis_has_no_aspects(self):
        self.assertEqual(vision.aspects_present({}), [])


if __name__ == "__main__":
    unittest.main()


class PhotoDescriptionTest(unittest.TestCase):
    """Back to photo with nothing written: the vision model says what the picture shows so the
    photo keeps its subjects, colours, setting and light."""

    class Client:
        def __init__(self, reply=None, error=None):
            self.reply, self.error, self.messages = reply, error, None

        def chat(self, messages, json_mode=False, temperature=0.4):
            self.messages = messages
            if self.error is not None:
                raise self.error
            return self.reply

    def test_the_picture_is_described_in_plain_words(self):
        client = self.Client(reply='  "A red barn beside a green field,\n orange sunset sky."  ')
        text = vision.describe_for_photo(PNG, client=client)
        self.assertEqual(text, "A red barn beside a green field, orange sunset sky.")
        system, user = client.messages
        self.assertEqual(user["images"], [base64.b64encode(PNG).decode()])
        for word in ("subjects", "colours", "setting", "light"):
            self.assertIn(word, system["content"])

    def test_a_lead_in_is_dropped(self):
        # Back to photo already says "It shows …"
        text = vision.describe_for_photo(PNG, client=self.Client(
            reply="The image shows a dark grey river with teal streaks."))
        self.assertEqual(text, "A dark grey river with teal streaks.")

    def test_no_words_or_a_failed_model_is_a_vision_error(self):
        from krita_atelier.prompting.llm import LlmError
        with self.assertRaises(vision.VisionError):
            vision.describe_for_photo(PNG, client=self.Client(reply="  "))
        with self.assertRaises(vision.VisionError):
            vision.describe_for_photo(PNG, client=self.Client(error=LlmError("down")))
