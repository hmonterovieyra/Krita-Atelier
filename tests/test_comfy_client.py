import json
import shutil
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from krita_atelier.comfyui.client import ComfyClient, ComfyError


class FakeComfy(BaseHTTPRequestHandler):
    state = {}

    def log_message(self, *args):
        pass

    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        length = int(self.headers["Content-Length"])
        body = self.rfile.read(length)
        if self.path == "/prompt":
            graph = json.loads(body)["prompt"]
            self.state["graph"] = graph
            self.state["queued"] = self.state.get("queued", 0) + 1
            if "bad" in json.dumps(graph):
                return self._send(400, {"error": {"message": "invalid prompt"}, "node_errors": {}})
            return self._send(200, {"prompt_id": "abc"})
        if self.path == "/free":
            self.state["freed"] = json.loads(body)
            return self._send(200, b"", "text/plain")
        if self.path == "/interrupt":
            self.state["interrupted"] = self.state.get("interrupted", 0) + 1
            return self._send(200, b"", "text/plain")
        if self.path == "/upload/image":
            self.state["upload"] = body
            return self._send(200, {"name": "uploaded.png", "subfolder": "", "type": "input"})
        self._send(404, {})

    def do_GET(self):
        if self.path.startswith("/history/"):
            self.state["polls"] = self.state.get("polls", 0) + 1
            if self.state["polls"] < 2:
                return self._send(200, {})
            status, message = self.state.get("status", "success"), "boom"
            if self.state.get("oom_runs", 0) >= self.state.get("queued", 0):
                status, message = "error", "Allocation on device 0 would exceed allowed memory. (out of memory)"
            kind = "execution_interrupted" if self.state.get("interrupted_job") else "execution_error"
            return self._send(200, {"abc": {
                "status": {"status_str": status, "messages": [[kind, {"exception_message": message,
                                                                      "node_id": "7"}]]},
                "outputs": {"9": {"images": [{"filename": "out_00001_.png", "subfolder": "", "type": "output"}]}},
            }})
        if self.path == "/system_stats":
            return self._send(200, {"system": {"comfyui_version": "0.3"}})
        if self.path == "/object_info/CheckpointLoaderSimple":
            return self._send(200, {"CheckpointLoaderSimple": {"input": {"required": {
                "ckpt_name": [["a.safetensors", "b.safetensors"] + self.state.get("ckpts", []),
                              {}]}}}})
        if self.path == "/object_info/LoadAndApplyICLightUnet" and "iclight" in self.state:
            return self._send(200, {"LoadAndApplyICLightUnet": {"input": {"required": {
                "model": ["MODEL"], "model_path": [self.state["iclight"], {}]}}}})
        if self.path == "/object_info/ControlNetLoader":
            return self._send(200, {"ControlNetLoader": {"input": {"required": {
                "control_net_name": [["union.safetensors"], {}]}}}})
        if self.path == "/object_info/UpscaleModelLoader":  # a node in ComfyUI's new schema
            return self._send(200, {"UpscaleModelLoader": {"input": {"required": {
                "model_name": ["COMBO", {"options": ["4x.safetensors", "1x.safetensors"]}]}}}})
        if self.path == "/object_info/LoraLoaderModelOnly":
            return self._send(200, {"LoraLoaderModelOnly": {"input": {"required": {
                "lora_name": [["remove.safetensors"], {}]}}}})
        if self.path == "/object_info/INPAINT_LoadInpaintModel":
            return self._send(200, {"INPAINT_LoadInpaintModel": {"input": {"required": {
                "model_name": [["MAT_Places512_G_fp16.safetensors", "big-lama.pt"], {}]}}}})
        if self.path == "/object_info/ReActorFaceSwap" and self.state.get("reactor"):
            return self._send(200, {"ReActorFaceSwap": {"input": {"required": {
                "swap_model": [["inswapper_128.onnx"], {}]}}}})
        klein = {"UnetLoaderGGUF": "unet_name", "CLIPLoader": "clip_name", "VAELoader": "vae_name"}
        node = self.path.rsplit("/", 1)[-1]
        if self.path.startswith("/object_info/") and node in self.state.get("klein", {}):
            return self._send(200, {node: {"input": {"required": {
                klein[node]: [self.state["klein"][node], {}]}}}})
        if self.path.startswith("/object_info/"):
            return self._send(200, {})  # ComfyUI answers an unknown node with an empty object
        if self.path.startswith("/view?"):
            return self._send(200, b"PNGDATA", "image/png")
        self._send(404, {})


class ComfyClientTest(unittest.TestCase):
    def setUp(self):
        FakeComfy.state = {}
        self.server = HTTPServer(("127.0.0.1", 0), FakeComfy)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.client = ComfyClient(f"http://127.0.0.1:{self.server.server_port}", poll_interval=0.01)
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_run_queues_waits_and_returns_images(self):
        images = self.client.run({"1": {"class_type": "SaveImage", "inputs": {}}}, timeout=5)
        self.assertEqual(FakeComfy.state["graph"]["1"]["class_type"], "SaveImage")
        self.assertEqual(images, [{"filename": "out_00001_.png", "subfolder": "", "type": "output"}])
        self.assertGreaterEqual(FakeComfy.state["polls"], 2)

    def test_failed_execution_raises_with_message(self):
        FakeComfy.state["status"] = "error"
        with self.assertRaises(ComfyError) as ctx:
            self.client.run({"1": {"class_type": "SaveImage", "inputs": {}}}, timeout=5)
        self.assertIn("boom", str(ctx.exception))

    def test_run_nodes_returns_each_nodes_images(self):
        result = self.client.run_nodes({"9": {"class_type": "SaveImage", "inputs": {}}}, timeout=5)
        self.assertEqual(result.outputs, {"9": [{"filename": "out_00001_.png", "subfolder": "",
                                                 "type": "output"}]})
        self.assertIsNone(result.error)

    def test_run_nodes_reports_the_failed_node_with_what_finished_before_it(self):
        FakeComfy.state["status"] = "error"
        result = self.client.run_nodes({"9": {"class_type": "SaveImage", "inputs": {}}}, timeout=5)
        self.assertEqual(result.error, ("7", "boom"))
        self.assertEqual(list(result.outputs), ["9"])

    def test_out_of_memory_frees_the_gpu_and_runs_once_more(self):
        FakeComfy.state["oom_runs"] = 1
        images = self.client.run({"1": {"class_type": "SaveImage", "inputs": {}}}, timeout=5)
        self.assertEqual(len(images), 1)
        self.assertEqual(FakeComfy.state["queued"], 2)
        self.assertEqual(FakeComfy.state["freed"], {"unload_models": True, "free_memory": True})
        result = self.client.run_nodes({"9": {"class_type": "SaveImage", "inputs": {}}}, timeout=5)
        self.assertIsNone(result.error)

    def test_out_of_memory_twice_is_an_error(self):
        FakeComfy.state["oom_runs"] = 2
        with self.assertRaises(ComfyError) as ctx:
            self.client.run({"1": {"class_type": "SaveImage", "inputs": {}}}, timeout=5)
        self.assertIn("out of memory", str(ctx.exception))
        self.assertEqual(FakeComfy.state["queued"], 2)  # one retry, never a loop

    def test_a_job_another_program_cancelled_says_interrupted(self):
        FakeComfy.state.update(status="error", interrupted_job=True)
        with self.assertRaises(ComfyError) as ctx:
            self.client.run({"1": {"class_type": "SaveImage", "inputs": {}}}, timeout=5)
        self.assertIn("interrupted", str(ctx.exception))

    def test_the_face_swap_models_or_none_without_the_reactor_node(self):
        self.assertEqual(self.client.face_swappers(), [])
        FakeComfy.state["reactor"] = True
        self.assertEqual(self.client.face_swappers(), ["inswapper_128.onnx"])

    def test_klein_missing_names_the_files_the_server_lacks(self):
        self.assertEqual(self.client.klein_missing(), ["flux-2-klein-4b-Q4_K_M.gguf",
                                                       "qwen_3_4b_fp4_flux2.safetensors",
                                                       "flux2-vae.safetensors"])
        FakeComfy.state["klein"] = {"UnetLoaderGGUF": ["flux-2-klein-4b-Q4_K_M.gguf"],
                                    "CLIPLoader": ["clip_l.safetensors"],
                                    "VAELoader": ["flux2-vae.safetensors", "sdxl_vae.safetensors"]}
        self.assertEqual(self.client.klein_missing(), ["qwen_3_4b_fp4_flux2.safetensors"])
        FakeComfy.state["klein"]["CLIPLoader"].append("qwen_3_4b_fp4_flux2.safetensors")
        self.assertEqual(self.client.klein_missing(), [])

    def test_iclight_missing_names_the_files_the_server_lacks(self):
        fc, fbc = "iclight_sd15_fc.safetensors", "iclight_sd15_fbc.safetensors"
        rv = "Realistic_Vision_V5.1_fp16-no-ema.safetensors"
        self.assertEqual(self.client.iclight_missing(), [fc, fbc, rv])  # no IC-Light node
        FakeComfy.state["iclight"] = [fc]
        self.assertEqual(self.client.iclight_missing(), [fbc, rv])
        FakeComfy.state["iclight"].append(fbc)
        FakeComfy.state["ckpts"] = [rv]
        self.assertEqual(self.client.iclight_missing(), [])

    def test_rejected_prompt_raises(self):
        with self.assertRaises(ComfyError) as ctx:
            self.client.run({"1": {"class_type": "bad", "inputs": {}}}, timeout=5)
        self.assertIn("invalid prompt", str(ctx.exception))

    def test_timeout_raises(self):
        FakeComfy.state["polls"] = -10_000
        with self.assertRaises(ComfyError):
            self.client.run({"1": {"class_type": "SaveImage", "inputs": {}}}, timeout=0.05)

    def test_upload_sends_file_and_returns_server_name(self):
        path = self.tmp / "ref.png"
        path.write_bytes(b"IMAGEBYTES")
        name = self.client.upload(path, "atelier_ref.png")
        self.assertEqual(name, "uploaded.png")
        self.assertIn(b"IMAGEBYTES", FakeComfy.state["upload"])
        self.assertIn(b'filename="atelier_ref.png"', FakeComfy.state["upload"])

    def test_download_returns_bytes(self):
        data = self.client.download({"filename": "out.png", "subfolder": "", "type": "output"})
        self.assertEqual(data, b"PNGDATA")

    def test_interrupt_posts_to_interrupt_endpoint(self):
        self.client.interrupt()
        self.assertEqual(FakeComfy.state["interrupted"], 1)

    def test_interrupt_unreachable_server_raises_comfy_error(self):
        with self.assertRaises(ComfyError):
            ComfyClient("http://127.0.0.1:9").interrupt()

    def test_is_reachable(self):
        self.assertTrue(self.client.is_reachable())
        self.assertFalse(ComfyClient("http://127.0.0.1:9").is_reachable())

    def test_checkpoints_lists_the_installed_files(self):
        self.assertEqual(self.client.checkpoints(), ["a.safetensors", "b.safetensors"])

    def test_controlnets_lists_the_installed_files(self):
        self.assertEqual(self.client.controlnets(), ["union.safetensors"])

    def test_a_new_schema_combo_lists_its_options(self):
        # ["COMBO", {"options": [...]}]: read as a list it gave the letters C, O, M, B, O
        self.assertEqual(self.client.upscalers(), ["4x.safetensors", "1x.safetensors"])

    def test_loras_lists_the_installed_files(self):
        self.assertEqual(self.client.loras(), ["remove.safetensors"])

    def test_inpaint_models_lists_the_installed_files(self):
        self.assertEqual(self.client.inpaint_models(),
                         ["MAT_Places512_G_fp16.safetensors", "big-lama.pt"])

    def test_inpaint_models_of_an_unreachable_server_are_none(self):
        self.assertEqual(ComfyClient("http://127.0.0.1:9").inpaint_models(), [])

    def test_has_node_tells_an_installed_node_from_an_unknown_one(self):
        self.assertTrue(self.client.has_node("LoraLoaderModelOnly"))
        self.assertFalse(self.client.has_node("AtelierBiRefNet"))  # ComfyUI answers {}
        self.assertFalse(ComfyClient("http://127.0.0.1:9").has_node("AtelierBiRefNet"))

    def test_checkpoints_of_an_unreachable_server_raise_comfy_error(self):
        with self.assertRaises(ComfyError):
            ComfyClient("http://127.0.0.1:9").checkpoints()

    def test_unreachable_server_raises_comfy_error(self):
        client = ComfyClient("http://127.0.0.1:9", poll_interval=0.01)
        with self.assertRaises(ComfyError):
            client.run({}, timeout=1)


if __name__ == "__main__":
    unittest.main()
