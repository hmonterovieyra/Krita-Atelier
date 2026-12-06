"""Headless check (run with scripts/krita-headless.sh): run every Krita operation against a fake
engine on a saved document and on an unsaved one, writing observed effects to $ATELIER_RESULT."""
import hashlib
import json
import os
import traceback

FAKE_COLORS = {"generate": (30, 90, 200), "remove": (200, 40, 40), "expand": (40, 200, 90),
               "upscale": (250, 220, 20), "refine": (150, 60, 160), "cleanup": (90, 200, 120),
               "harmonize": (20, 100, 240)}
PAINTERS_COLOR = (10, 200, 200)  # anything painted by the people's painting model
LIGHT_COLOR = (70, 50, 140)  # the light of Light Lab's light transfer node (its detail is grey)
# the fake face parser's classes, as shares of the crop: eyebrows, eyes, nose, both lips
FACE_LABELS = {2: (0.25, 0.28, 0.42, 0.31), 3: (0.58, 0.28, 0.75, 0.31),
               4: (0.28, 0.35, 0.40, 0.40), 5: (0.60, 0.35, 0.72, 0.40),
               10: (0.46, 0.42, 0.54, 0.60), 12: (0.38, 0.70, 0.62, 0.74),
               13: (0.38, 0.74, 0.62, 0.78)}


class FakeEngine:
    """Answers each graph with a flat PNG sized like the real ComfyUI result would be. The
    object generation (grey-background prompt) returns a brown block on grey, which the fake
    SAM 3 mask (a white box in the middle) cuts out."""

    def __init__(self):
        self.uploads, self.graphs, self._results, self._sizes = [], [], {}, {}
        self.sam_error = None  # e.g. SAM's no-match message: the detection graph fails with it
        # SAM's objects as (x, y, w, h) fractions of the image; None: one box in the middle half
        self.sam_boxes = None
        self.nodes = set()  # the optional nodes this server has (has_node), e.g. AtelierPCTNet
        self.harmonize_error = None  # the AtelierPCTNet graph fails with it (weights missing)
        self.face_labels = FACE_LABELS  # what the fake face parser finds
        self.camera = {"roll": 10.0, "pitch": 0.0, "focal": 500.0, "vfov": 60.0}  # GeoCalib's
        self.text_error = None  # e.g. ComfyUI without the AtelierGeoCalib node

    def loras(self):
        return []  # no LoRA installed

    def upscalers(self):
        return list(getattr(self, "installed", []))  # only the default upscale models

    def inpaint_models(self):
        return list(getattr(self, "fills", []))  # MAT only, unless a test installs LaMa

    def depth3_models(self):
        return list(getattr(self, "depth3", []))  # no DA3, unless a test installs it

    def has_node(self, node):
        return node in getattr(self, "nodes", ())  # none, unless a test installs some

    def iclight_missing(self):
        from krita_atelier.comfyui import workflows as wf
        return list(getattr(self, "iclight_absent", [f[2] for f in wf.ICLIGHT_FILES]))

    def upload(self, path, name=None):
        from PyQt5.QtGui import QImage
        img = QImage(str(path))
        centre = img.pixelColor(img.width() // 2, img.height() // 2) if not img.isNull() else None
        self.uploads.append({"name": name, "size": [img.width(), img.height()],
                             "centre": [centre.red(), centre.green(), centre.blue()]
                             if centre is not None else None})
        self._sizes[name] = (img.width(), img.height())
        return name

    def run(self, graph, timeout=600, progress=None):
        from PyQt5.QtCore import QBuffer, QByteArray, QIODevice
        from PyQt5.QtGui import QColor, QImage
        types = {n["class_type"]: n["inputs"] for n in graph.values()}
        if progress is not None and "KSampler" in types:  # sampler steps, like ComfyUI's websocket
            steps = types["KSampler"]["steps"]
            for step in range(1, steps + 1):
                progress(step, steps)
                self.on_step(step, steps)
        prompts = [n["inputs"]["text"] for n in graph.values() if n["class_type"] == "CLIPTextEncode"]
        self.graphs.append({"types": sorted(types), "prompts": prompts,
                            "loads": [n["inputs"]["image"] for n in graph.values()
                                      if n["class_type"] == "LoadImage"],
                            "inputs": {k: _plain(v) for k, v in types.items()},
                            "denoises": sorted(n["inputs"]["denoise"] for n in graph.values()
                                               if n["class_type"] == "KSampler")})
        if "SAM3_Detect" in types and self.sam_error:
            from krita_atelier.comfyui.client import ComfyError
            raise ComfyError(self.sam_error)
        if "SAM3_Detect" in types:  # a white box in the middle, like a segmented subject
            from PyQt5.QtGui import QColor
            w, h = self._sizes[types["LoadImage"]["image"]]
            saved = []
            for fx, fy, fw, fh in self.sam_boxes or [(0.25, 0.25, 0.5, 0.5)]:
                mask = QImage(w, h, QImage.Format_Grayscale8)
                mask.fill(QColor(0, 0, 0))
                for yy in range(round(fy * h), round((fy + fh) * h)):
                    for xx in range(round(fx * w), round((fx + fw) * w)):
                        mask.setPixelColor(xx, yy, QColor(255, 255, 255))
                data = QByteArray()
                buf = QBuffer(data)
                buf.open(QIODevice.WriteOnly)
                mask.save(buf, "PNG")
                key = f"fake-mask-{len(self._results)}.png"
                self._results[key] = bytes(data)
                saved.append({"filename": key})
            return saved
        if "AtelierFaceParse" in types:  # a face's class map at the crop's size (CelebAMask-HQ)
            from PyQt5.QtGui import QColor
            w, h = self._sizes[types["LoadImage"]["image"]]
            labels = QImage(w, h, QImage.Format_Grayscale8)
            labels.fill(QColor(1, 1, 1))  # skin
            for cls, (x0, y0, x1, y1) in self.face_labels.items():
                for yy in range(int(y0 * h), int(y1 * h)):
                    for xx in range(int(x0 * w), int(x1 * w)):
                        labels.setPixelColor(xx, yy, QColor(cls, cls, cls))
            data = QByteArray()
            buf = QBuffer(data)
            buf.open(QIODevice.WriteOnly)
            labels.save(buf, "PNG")
            key = f"fake-labels-{len(self._results)}.png"
            self._results[key] = bytes(data)
            return [{"filename": key}]
        if "AtelierPCTNet" in types and self.harmonize_error:
            from krita_atelier.comfyui.client import ComfyError
            raise ComfyError(self.harmonize_error)
        if "AtelierPCTNet" in types:  # the crop keeps its size; a flat colour marks the result
            w, h = self._sizes[types["LoadImage"]["image"]]
            kind = "harmonize"
        elif "ReActorFaceSwap" in types:  # the target image keeps its size, the faces change
            target = next(n for n in graph.values() if n["class_type"] == "ReActorFaceSwap")
            w, h = self._sizes[graph[target["inputs"]["input_image"][0]]["inputs"]["image"]]
            kind = "refine"
        elif "EmptyFlux2LatentImage" in types:  # a Klein edit
            w, h = types["EmptyFlux2LatentImage"]["width"], types["EmptyFlux2LatentImage"]["height"]
            kind = "generate"
        elif "EmptyLatentImage" in types:
            w, h = types["EmptyLatentImage"]["width"], types["EmptyLatentImage"]["height"]
            kind = "object" if "grey background" in prompts[0] else "generate"
        elif "ImagePadForOutpaint" in types:
            pad = types["ImagePadForOutpaint"]
            w, h = self._sizes[types["LoadImage"]["image"]]
            w, h = w + pad["left"] + pad["right"], h + pad["top"] + pad["bottom"]
            kind = "expand"
        elif "ImageScale" in types and "KSampler" in types:  # a sharpened detail repaint
            w, h = types["ImageScale"]["width"], types["ImageScale"]["height"]
            kind = "remove" if types["KSampler"]["denoise"] >= 1.0 else "refine"
        elif "ImageUpscaleWithModel" in types:
            model = types["UpscaleModelLoader"]["model_name"]
            factor = 1 if model.startswith("1x") else 4 if "X4" in model else 2
            w, h = (s * factor for s in self._sizes[types["LoadImage"]["image"]])
            kind = "upscale"
        else:
            w, h = self._sizes[types["LoadImage"]["image"]]
            kind = "remove" if types["KSampler"]["denoise"] >= 1.0 else "refine"
        img = QImage(w, h, QImage.Format_ARGB32)
        if kind == "object":
            img.fill(QColor(200, 200, 200))
            for y in range(h // 4, h * 3 // 4):
                for x in range(w // 3, w * 2 // 3):
                    img.setPixelColor(x, y, QColor(120, 80, 40))
        else:
            painter_model = any("Painters" in str(n["inputs"].get("ckpt_name", ""))
                                for n in graph.values())
            img.fill(QColor(*(PAINTERS_COLOR if painter_model else FAKE_COLORS[kind])))
        data = QByteArray()
        buf = QBuffer(data)
        buf.open(QIODevice.WriteOnly)
        img.save(buf, "PNG")
        key = f"fake-{len(self._results)}.png"
        self._results[key] = bytes(data)
        return [{"filename": key}]

    def download(self, image):
        return self._results[image["filename"]]

    def has_node(self, node):
        return node in self.nodes

    def run_text(self, graph, key, timeout=600):
        """Like Krita Atelier's GeoCalib node: the camera as JSON under `key`."""
        import json as _json
        from krita_atelier.comfyui.client import ComfyError
        types = {n["class_type"]: n["inputs"] for n in graph.values()}
        self.graphs.append({"types": sorted(types), "prompts": [], "inputs": {},
                            "denoises": [], "key": key,
                            "image_size": list(self._sizes.get(types.get("LoadImage", {})
                                                               .get("image"), ()))})
        if self.text_error:
            raise ComfyError(self.text_error)
        if "AtelierJudge" in types:  # the quality judge: `judge_identity` per variant
            batch = sum(n["class_type"] == "LoadImage" for n in graph.values()) - 2
            identity = list(getattr(self, "judge_identity", [0.5] * batch))
            return [_json.dumps([{"identity": v, "seam": 0.0, "drift": 0.0}
                                 for v in identity[:batch]])]
        return [_json.dumps(self.camera)]

    def run_nodes(self, graph, timeout=600):
        """Like ComfyUI: each SaveImage node gets the images of the graph (the fake SAM box)."""
        from krita_atelier.comfyui.client import NodeResults
        if self.sam_error:
            detect = next(nid for nid, n in graph.items() if n["class_type"] == "SAM3_Detect")
            return NodeResults({}, (detect, self.sam_error))
        if any(n["class_type"] == "AtelierLightTransfer" for n in graph.values()):
            return NodeResults(self._light_transfer(graph))  # Light Lab: light and detail
        if any(n["class_type"] == "INPAINT_InpaintWithModel" for n in graph.values()):
            return NodeResults(self._mat(graph))  # Clean up: one filled image per tile
        images = self.run(graph, timeout)
        return NodeResults({nid: images for nid, n in graph.items() if n["class_type"] == "SaveImage"})

    def _mat(self, graph):
        from PyQt5.QtCore import QBuffer, QByteArray, QIODevice
        from PyQt5.QtGui import QColor, QImage
        self.graphs.append({"types": sorted({n["class_type"] for n in graph.values()}),
                            "prompts": [], "inputs": {}, "denoises": [],
                            "tiles": sum(n["class_type"] == "INPAINT_InpaintWithModel"
                                         for n in graph.values()),
                            "fill_model": next(n["inputs"]["model_name"] for n in graph.values()
                                               if n["class_type"] == "INPAINT_LoadInpaintModel")})
        outputs = {}
        for nid, node in graph.items():
            if node["class_type"] != "SaveImage":
                continue
            fill = graph[node["inputs"]["images"][0]]
            w, h = self._sizes[graph[fill["inputs"]["image"][0]]["inputs"]["image"]]
            img = QImage(w, h, QImage.Format_ARGB32)
            img.fill(QColor(*FAKE_COLORS["cleanup"]))
            data = QByteArray()
            buf = QBuffer(data)
            buf.open(QIODevice.WriteOnly)
            img.save(buf, "PNG")
            key = f"fake-tile-{len(self._results)}.png"
            self._results[key] = bytes(data)
            outputs[nid] = [{"filename": key}]
        return outputs

    def _light_transfer(self, graph):
        """The light is flat LIGHT_COLOR and the detail flat mid grey, at the photo's size."""
        from PyQt5.QtCore import QBuffer, QByteArray, QIODevice
        from PyQt5.QtGui import QColor, QImage
        types = {n["class_type"]: n["inputs"] for n in graph.values()}
        self.graphs.append({"types": sorted(types), "prompts": [], "denoises": [],
                            "inputs": {k: _plain(v) for k, v in types.items()}})
        node = types["AtelierLightTransfer"]
        w, h = self._sizes[graph[node["photo"][0]]["inputs"]["image"]]
        outputs = {}
        for nid, save in graph.items():
            if save["class_type"] != "SaveImage":
                continue
            img = QImage(w, h, QImage.Format_ARGB32)
            img.fill(QColor(*(LIGHT_COLOR if save["inputs"]["images"][1] == 0 else (128,) * 3)))
            data = QByteArray()
            buf = QBuffer(data)
            buf.open(QIODevice.WriteOnly)
            img.save(buf, "PNG")
            key = f"fake-light-{len(self._results)}.png"
            self._results[key] = bytes(data)
            outputs[nid] = [{"filename": key}]
        return outputs

    def on_step(self, step, steps):
        """Hook for subclasses (e.g. pause mid-job so a test can sample the progress bar)."""


def _plain(inputs):
    return {k: v for k, v in inputs.items() if not isinstance(v, list)}


def snapshot(doc):
    """Content hash of every top-level paint layer (position-independent)."""
    out = {}
    for node in doc.rootNode().childNodes():
        if node.type() == "paintlayer":
            b = node.bounds()
            data = bytes(node.pixelData(b.x(), b.y(), b.width(), b.height()))
            out[node.name()] = [b.width(), b.height(), hashlib.sha1(data).hexdigest()]
    return out


def tree(node):
    return [{"name": c.name(), "type": c.type(), "children": tree(c)} for c in node.childNodes()]


def pixel(node, x, y):
    b, g, r, a = bytes(node.pixelData(x, y, 1, 1))
    return [r, g, b, a]


def recipes(kra):
    from krita_atelier import export_names
    folder = str(export_names.recipe_folder(kra, export_names.pictures_dir()))
    if not os.path.isdir(folder):
        return []
    return [json.load(open(os.path.join(folder, f))) for f in sorted(os.listdir(folder))]


def new_document(name, w, h):
    from krita import Krita
    from PyQt5.QtGui import QColor, QImage
    from krita_atelier.workbench import nodes
    doc = Krita.instance().createDocument(w, h, name, "RGBA", "U8", "", 300.0)
    for default_layer in doc.rootNode().childNodes():
        default_layer.remove()
    bg = QImage(w, h, QImage.Format_ARGB32)
    bg.fill(QColor(200, 180, 150))
    for x in range(w):  # a stripe so content shifts are detectable
        bg.setPixelColor(x, h // 2, QColor(10, 20, 30))
    nodes.add_paint_layer(doc, doc.rootNode(), "Background", bg)
    return doc


def capture(fn):
    try:
        fn()
    except Exception as exc:  # noqa: BLE001 - the error type is the observed effect
        return f"{type(exc).__name__}: {exc}"
    return None


def build(out_dir):
    from krita import Selection
    from krita_atelier.operations.add_object import add_object
    from krita_atelier.operations.expand_canvas import expand
    from krita_atelier.operations.generate import generate
    from krita_atelier.operations.jobs import OperationSettings
    from krita_atelier.operations.remove_object import remove
    from krita_atelier.operations.upscale import upscale
    from PyQt5.QtGui import QColor, QImage

    settings = OperationSettings(steps=3)
    engine = FakeEngine()
    res = {"ok": True, "steps": {}}
    doc = new_document("ops-it", 200, 160)
    kra = os.path.join(out_dir, "ops.kra")
    doc.saveAs(kra)
    doc.waitForDone()
    ref = os.path.join(out_dir, "ref.png")
    ref_img = QImage(16, 16, QImage.Format_ARGB32)
    ref_img.fill(QColor(1, 2, 3))
    ref_img.save(ref)

    def step(name, call, **extra):
        before = snapshot(doc)
        n_graphs, n_uploads = len(engine.graphs), len(engine.uploads)
        result = call()
        root = doc.rootNode()
        res["steps"][name] = {
            "layer": result.layer.name(),
            "warnings": result.warnings,
            "recipe_path": str(result.recipe_path) if result.recipe_path else None,
            "recipe_operation": result.recipe.operation,
            "top_level": [n.name() for n in root.childNodes() if n.type() != "selectionmask"],
            "canvas": [doc.width(), doc.height()],
            "before": before,
            "after": snapshot(doc),
            "graphs": engine.graphs[n_graphs:],
            "uploads": engine.uploads[n_uploads:],
            **{k: f(result) for k, f in extra.items()},
        }

    analysis = [{"path": ref, "kind": "reference", "data": {"subjects": ["harbour"]}}]
    interview = {"references": [{"reference": 1, "take": ["subjects"]}], "color": "bw",
                 "finishing": ["grain"]}
    step("generate", lambda: generate(doc, "a quiet harbour at dawn", references=[(ref, 0.4)],
                                      seed=11, engine=engine, settings=settings,
                                      analysis=analysis, interview=interview),
         pixel=lambda r: pixel(r.layer, 100, 80))

    sel = Selection()
    sel.select(60, 50, 40, 30, 255)
    doc.setSelection(sel)
    step("remove", lambda: remove(doc, doc.selection(), seed=3, engine=engine, settings=settings),
         children=lambda r: tree(r.layer), bounds=lambda r: _bounds(r.layer),
         mask_inside=lambda r: bytes(r.layer.childNodes()[0].pixelData(80, 65, 1, 1))[0],
         mask_outside=lambda r: bytes(r.layer.childNodes()[0].pixelData(30, 20, 1, 1))[0])
    doc.setSelection(Selection())
    res["remove_without_selection"] = capture(
        lambda: remove(doc, None, engine=engine, settings=settings))

    step("expand", lambda: expand(doc, left=20, right=40, bottom=10, seed=4, engine=engine,
                                  settings=settings),
         children=lambda r: tree(r.layer),
         mask_new=lambda r: bytes(r.layer.childNodes()[0].pixelData(5, 5, 1, 1))[0],
         mask_old=lambda r: bytes(r.layer.childNodes()[0].pixelData(120, 80, 1, 1))[0],
         background_stripe=lambda r: pixel(_named(doc, "Background"), 20 + 5, 80))

    canvas = [doc.width(), doc.height()]
    res["upscale_bad_factor"] = capture(lambda: upscale(doc, 3, engine=engine, settings=settings))
    res["canvas_after_bad_factor"] = [doc.width(), doc.height()] == canvas
    step("upscale", lambda: upscale(doc, 2, engine=engine, settings=settings),
         background_bounds=lambda r: _bounds(_named(doc, "Background")),
         pixel=lambda r: pixel(r.layer, 10, 10))

    class PhotoUpscaler(FakeEngine):
        def upscalers(self):
            return ["OmniSR_X2_DIV2K.safetensors", "4xNomosWebPhoto_RealPLKSR.safetensors",
                    "1xDeJPG_realplksr_otf.safetensors"]

    photo_engine, photo_doc = PhotoUpscaler(), new_document("upscale-photo", 120, 80)
    photo = upscale(photo_doc, 2, engine=photo_engine, settings=settings)
    res["upscale_photo"] = {"model": photo.recipe.checkpoint,
                            "graph": photo_engine.graphs[0]["inputs"].get("UpscaleModelLoader"),
                            "scaled": photo_engine.graphs[0]["inputs"].get("ImageScale"),
                            "canvas": [photo_doc.width(), photo_doc.height()]}
    photo_doc.close()
    clean_doc = new_document("upscale-clean", 120, 80)
    cleaned = upscale(clean_doc, 4, clean=True, engine=photo_engine, settings=settings)
    res["upscale_clean"] = {"params": cleaned.recipe.params.get("clean"),
                            "graph": sorted(g["model_name"] for g in [
                                n for n in photo_engine.graphs[-1]["inputs"].values()
                                if isinstance(n, dict) and "model_name" in n]),
                            "loaders": photo_engine.graphs[-1]["types"].count("UpscaleModelLoader")}
    clean_doc.close()

    step("add_object", lambda: add_object(doc, "a small ferret", feet_x=260, feet_y=300, height=120,
                                          light_from="right", seed=9, engine=engine, settings=settings),
         children=lambda r: tree(r.layer), group=lambda r: tree(_named(doc, "Added object")))

    nothing = FakeEngine()  # SAM finds nothing in the generated image: a readable refusal
    nothing.sam_error = "index 0 is out of bounds for dimension 0 with size 0"
    before_nothing = [n.name() for n in doc.rootNode().childNodes()]
    res["add_object_uncut"] = {
        "error": capture(lambda: add_object(doc, "a small ferret", feet_x=260, feet_y=300, height=120,
                                            seed=9, engine=nothing, settings=settings)),
        "unchanged": [n.name() for n in doc.rootNode().childNodes()] == before_nothing}
    res["recipes"] = [r["operation"] for r in recipes(kra)]
    res["recipe_generate"] = next(r for r in recipes(kra) if r["operation"] == "generate")
    doc.close()

    unsaved = new_document("unsaved", 64, 48)
    result = generate(unsaved, "a red apple", seed=1, engine=FakeEngine(), settings=settings)
    res["unsaved"] = {"warnings": result.warnings, "recipe_path": result.recipe_path,
                      "top_level": [n.name() for n in unsaved.rootNode().childNodes()]}
    unsaved.close()

    # A failing refine must not leave a half-built "Added object" group behind.
    class RefineFails(FakeEngine):
        def run(self, graph, timeout=600):
            is_refine = any(n["class_type"] == "KSampler" and n["inputs"]["denoise"] < 1.0
                            for n in graph.values())
            if is_refine:
                raise RuntimeError("refine failed")
            return super().run(graph, timeout)

    rollback = new_document("rollback", 400, 320)
    before = [n.name() for n in rollback.rootNode().childNodes()]
    res["add_object_rollback"] = {
        "error": capture(lambda: add_object(rollback, "a small ferret", feet_x=200, feet_y=300, height=120,
                                            seed=9, engine=RefineFails(), settings=settings)),
        "before": before,
        "after": [n.name() for n in rollback.rootNode().childNodes() if n.type() != "selectionmask"],
    }
    rollback.close()

    big = new_document("big", 2000, 1000)
    big_engine = FakeEngine()
    result = generate(big, "a field", seed=1, engine=big_engine, settings=settings)
    res["big"] = {"latent": big_engine.graphs[0]["inputs"]["EmptyLatentImage"],
                  "layer_bounds": _bounds(result.layer)}
    big.close()

    # Reference roles: a style photo limited to a region, a depth photo and a colour palette.
    from krita_atelier.operations.jobs import ReferenceSpec
    roles_doc = new_document("roles", 200, 160)
    red = os.path.join(out_dir, "red.png")
    red_img = QImage(16, 16, QImage.Format_ARGB32)
    red_img.fill(QColor(200, 30, 35))
    red_img.save(red)
    region = QImage(200, 160, QImage.Format_Grayscale8)
    region.fill(QColor(255, 255, 255))
    roles_engine = FakeEngine()
    result = generate(roles_doc, "a quiet harbour at dawn", seed=2, engine=roles_engine,
                      settings=settings, mood="misty nostalgic light",
                      references=[ReferenceSpec(ref, 0.8, "style", region),
                                  ReferenceSpec(ref, 0.7, "structure"),
                                  ReferenceSpec(red, 1.0, "palette")])
    graph = roles_engine.graphs[0]
    res["roles"] = {"types": graph["types"], "prompts": graph["prompts"],
                    "adapter": graph["inputs"]["IPAdapterAdvanced"],
                    "control": graph["inputs"]["ControlNetApplyAdvanced"],
                    "uploads": roles_engine.uploads,
                    "references": result.recipe.references}
    roles_doc.close()

    # Klein edit: the visible canvas plus up to three references; an empty canvas is refused.
    from krita_atelier.operations.klein_edit import edit
    edit_doc = new_document("edit", 300, 200)
    edit_kra = os.path.join(out_dir, "edit.kra")
    edit_doc.saveAs(edit_kra)
    edit_doc.waitForDone()
    edit_engine = FakeEngine()
    from krita import Krita
    blank = Krita.instance().createDocument(64, 48, "blank", "RGBA", "U8", "", 300.0)
    empty = capture(lambda: edit(blank, "make it a watercolor", engine=edit_engine,
                                 settings=settings))
    blank.close()
    from krita_atelier.workbench import nodes as wb_nodes
    canvas_img = QImage(300, 200, QImage.Format_ARGB32)
    canvas_img.fill(QColor(20, 120, 60))
    for yy in range(50, 150):
        for xx in range(100, 200):
            canvas_img.setPixelColor(xx, yy, QColor(220, 200, 40))
    wb_nodes.add_paint_layer(edit_doc, edit_doc.rootNode(), "Photo", canvas_img)
    edit_doc.refreshProjection()
    result = edit(edit_doc, "  make it   a watercolor ", references=[ref, (red, 0.5), ref, red],
                  seed=4, engine=edit_engine, settings=settings)
    graph = edit_engine.graphs[-1]
    res["edit"] = {"empty_error": empty, "layer": result.layer.name(),
                   "top_level": [n.name() for n in edit_doc.rootNode().childNodes()],
                   "types": graph["types"], "prompts": graph["prompts"],
                   "latent": graph["inputs"]["EmptyFlux2LatentImage"],
                   "uploads": [u["size"] for u in edit_engine.uploads],
                   "warnings": result.warnings, "bounds": _bounds(result.layer),
                   "pixel": pixel(result.layer, 150, 100),
                   "recipe": {"operation": result.recipe.operation, "seed": result.recipe.seed,
                              "references": len(result.recipe.references),
                              "path": bool(result.recipe_path)}}

    # The other Klein operations on the same picture.
    from types import SimpleNamespace
    from krita_atelier.operations import klein_edit as kl
    klein_engine = FakeEngine()

    def klein_step(name, call):
        before = snapshot(edit_doc)
        n_graphs, n_uploads = len(klein_engine.graphs), len(klein_engine.uploads)
        result = call()
        layers = getattr(result, "layers", None) or [result.layer]
        res["klein"][name] = {
            "layers": [l.name() for l in layers],
            "children": [[c.name() for c in l.childNodes()] for l in layers],
            "bounds": [_bounds(l) for l in layers],
            "graphs": len(klein_engine.graphs) - n_graphs,
            "prompts": [g["prompts"][0] for g in klein_engine.graphs[n_graphs:]],
            "uploads": [u["size"] for u in klein_engine.uploads[n_uploads:]],
            "centres": [u["centre"] for u in klein_engine.uploads[n_uploads:]],
            "params": {k: result.recipe.params.get(k) for k in ("fill", "instruction")},
            "models": [g["inputs"].get("UnetLoaderGGUF", {}).get("unet_name")
                       for g in klein_engine.graphs[n_graphs:]],
            "recipe": [result.recipe.operation, result.recipe.checkpoint],
            "unchanged": all(snapshot(edit_doc)[k] == v for k, v in before.items())}

    res["klein"] = {}
    klein_step("generate", lambda: kl.generate(edit_doc, "un zorro en la nieve", ["watercolor"],
                                               references=[ref], seed=1, engine=klein_engine,
                                               settings=settings))
    mark_sel = Selection()
    mark_sel.select(100, 50, 60, 40, 255)
    res["klein"]["remove_without_text"] = capture(lambda: kl.edit_marked(
        edit_doc, mark_sel, "remove", "", engine=klein_engine, settings=settings))
    klein_step("remove", lambda: kl.edit_marked(edit_doc, mark_sel, "remove", "the yellow square", seed=2,
                                                engine=klein_engine, settings=settings))
    # without naming: the mark is a flat grey patch Klein fills with the background
    klein_step("remove_fill", lambda: kl.edit_marked(edit_doc, mark_sel, "remove", "", fill=True,
                                                     seed=2, engine=klein_engine,
                                                     settings=settings))
    # with fal's object-remove LoRA installed: a red box around the mark, its fixed instruction
    class LoraKlein(FakeEngine):
        def __init__(self):
            super().__init__()
            self.images = []

        def loras(self):
            return ["other.safetensors", wf_mod.REMOVE_LORA]

        def upload(self, path, name=None):
            from PyQt5.QtGui import QImage
            self.images.append(QImage(str(path)))
            return super().upload(path, name)

    from krita_atelier.comfyui import workflows as wf_mod
    lora_engine = LoraKlein()
    lora_result = kl.edit_marked(edit_doc, mark_sel, "remove", "", fill=True, seed=2,
                                 engine=lora_engine, settings=settings)
    sent = lora_engine.images[0]
    reds = sum(1 for yy in range(sent.height()) for xx in range(sent.width())
               if sent.pixelColor(xx, yy).getRgb()[:3] == (255, 0, 0))
    res["klein"]["remove_fill_lora"] = {
        "prompts": [g["prompts"][0] for g in lora_engine.graphs],
        "lora": lora_engine.graphs[0]["inputs"].get("LoraLoaderModelOnly"),
        "reds": reds, "centre": lora_engine.uploads[0]["centre"],
        "params": {k: lora_result.recipe.params.get(k) for k in ("fill", "remover", "instruction")},
        "layers": [lora_result.layer.name()]}
    # with slopshop's erase-v1 LoRA installed (preferred over fal's): the photo as it is and the
    # mark as image 2, white where to erase; nothing named
    class EraseKlein(LoraKlein):
        def loras(self):
            return [wf_mod.REMOVE_LORA, wf_mod.ERASE_LORA]

    erase_engine = EraseKlein()
    erase_result = kl.edit_marked(edit_doc, mark_sel, "remove", "", fill=True, seed=2,
                                  engine=erase_engine, settings=settings)
    second = erase_engine.images[1]
    res["klein"]["remove_fill_erase"] = {
        "prompts": [g["prompts"][0] for g in erase_engine.graphs],
        "lora": erase_engine.graphs[0]["inputs"].get("LoraLoaderModelOnly"),
        "uploads": [[i.width(), i.height()] for i in erase_engine.images],
        "centre": erase_engine.uploads[0]["centre"],
        "mask": [second.pixelColor(second.width() // 2, second.height() // 2).red(),
                 second.pixelColor(2, 2).red()],
        "params": {k: erase_result.recipe.params.get(k) for k in ("fill", "remover", "instruction")},
        "layers": [erase_result.layer.name()],
        "can_erase": [kl.can_erase(erase_engine), kl.can_erase(lora_engine),
                      kl.can_erase(klein_engine)]}
    klein_step("remove_fill_with", lambda: kl.edit_marked(
        edit_doc, mark_sel, "remove", "the green wall", fill=True, seed=2, engine=klein_engine,
        settings=settings))
    # Fix limbs: the mark is erased with MAT inside the Klein graph, then drawn from the text
    limbs = []
    klein_step("limbs", lambda: limbs.append(kl.fix_limbs(
        edit_doc, mark_sel, "both arms raised", seed=2, engine=klein_engine,
        settings=settings)) or limbs[-1])
    limbs_graph = klein_engine.graphs[-1]["inputs"]
    res["klein"]["limbs"].update(
        mat=limbs_graph.get("INPAINT_LoadInpaintModel", {}).get("model_name"),
        hole=limbs_graph.get("LoadImageMask", {}).get("image", ""),
        erased_with=limbs[-1].recipe.params.get("erased_with"))
    res["klein"]["limbs_without_text"] = capture(lambda: kl.fix_limbs(
        edit_doc, mark_sel, "  ", engine=klein_engine, settings=settings))
    res["klein"]["limbs_no_selection"] = capture(lambda: kl.fix_limbs(
        edit_doc, None, "both arms raised", engine=klein_engine, settings=settings))
    klein_step("replace", lambda: kl.edit_marked(edit_doc, mark_sel, "replace", "a blue vase",
                                                 references=[red], seed=2, engine=klein_engine,
                                                 settings=settings))
    # Add with Klein keeps only what it added: a figure taller than the mark, whole; a stray
    # change far from the mark and the rest of the repaint are left out.
    class AddingKlein(FakeEngine):
        def __init__(self):
            super().__init__()
            self.images = {}

        def upload(self, path, name=None):
            from PyQt5.QtGui import QImage
            self.images[name] = QImage(str(path))
            return super().upload(path, name)

        def run(self, graph, timeout=600, progress=None):
            from PyQt5.QtCore import QBuffer, QByteArray, QIODevice
            from PyQt5.QtGui import QColor, QPainter
            types = {n["class_type"]: n["inputs"] for n in graph.values()}
            if "EmptyFlux2LatentImage" not in types:
                return super().run(graph, timeout, progress)
            w, h = types["EmptyFlux2LatentImage"]["width"], types["EmptyFlux2LatentImage"]["height"]
            source = next(n["inputs"]["image"] for n in graph.values()
                          if n["class_type"] == "LoadImage")
            img = self.images[source].scaled(w, h).convertToFormat(QImage.Format_ARGB32)
            painter = QPainter(img)
            painter.fillRect(w * 45 // 100, h * 10 // 100, w // 10, h * 80 // 100, QColor(20, 20, 160))
            painter.fillRect(0, 0, w // 12, h // 12, QColor(250, 0, 0))  # a stray change
            painter.end()
            data = QByteArray()
            buf = QBuffer(data)
            buf.open(QIODevice.WriteOnly)
            img.save(buf, "PNG")
            key = f"fake-add-{len(self._results)}.png"
            self._results[key] = bytes(data)
            return [{"filename": key}]

    add_engine = AddingKlein()
    add_doc = new_document("klein-add", 300, 200)
    add_sel = Selection()
    add_sel.select(140, 90, 20, 30, 255)
    added = kl.edit_marked(add_doc, add_sel, "add", "un robot plateado", seed=2,
                           engine=add_engine, settings=settings)
    cx, cy, cw, ch = added.recipe.params["crop"]
    area = added.layer.childNodes()[0]

    def area_at(x, y):
        return bytes(area.pixelData(x, y, 1, 1))[0]

    fig_x = cx + cw * 50 // 100
    res["klein"]["add"] = {
        "layer": added.layer.name(), "area": area.name(), "kept": added.recipe.params.get("kept"),
        "figure_inside_mark": area_at(fig_x, 100),
        "figure_above_mark": area_at(fig_x, cy + ch * 15 // 100),
        "figure_below_mark": area_at(fig_x, cy + ch * 85 // 100),
        "stray": area_at(cx + 2, cy + 2), "beside": area_at(cx + cw * 20 // 100, cy + ch // 2),
        "sam_boxes": [g["types"].count("PrimitiveBoundingBox") for g in add_engine.graphs
                      if "SAM3_Detect" in g["types"]],
        "mark_inside_crop": [cx <= 140, cy <= 90, cx + cw >= 160, cy + ch >= 120]}
    add_doc.close()

    for covering in ("Edited", "Generated"):  # the fake engine paints them in one flat colour
        _named(edit_doc, covering).setVisible(False)
    edit_doc.refreshProjection()
    klein_step("mix", lambda: kl.mix(edit_doc, [SimpleNamespace(technique="watercolor", weight=1.0,
                                                                region=""),
                                                SimpleNamespace(technique="pop_art", weight=0.5,
                                                                region="")],
                                     description="a garden", seed=3, engine=klein_engine,
                                     settings=settings))
    for node in edit_doc.rootNode().childNodes():  # the full technique layers cover the photo
        if node.name().startswith("Technique: "):
            node.setVisible(False)
    edit_doc.refreshProjection()
    soft = kl.mix(edit_doc, [SimpleNamespace(technique="watercolor", weight=1.0, region="")],
                  seed=3, engine=klein_engine, settings=settings, strength=0.6)
    group = soft.layers[0].parentNode()
    res["klein"]["mix_strength"] = {
        "group": group.name(), "group_type": group.type(), "opacity": group.opacity(),
        "children": [c.name() for c in group.childNodes()],
        "layer_opacity": soft.layers[0].opacity(),
        "recipe_strength": soft.recipe.params.get("strength")}
    group.setVisible(False)

    # the keep LoRA installed: Klein itself paints less of the style (no group, full opacity)
    class KeepKlein(FakeEngine):
        def loras(self):
            return [wf_mod.KEEP_LORA]

    keep_engine = KeepKlein()
    kept = kl.mix(edit_doc, [SimpleNamespace(technique="watercolor", weight=1.0, region="")],
                  seed=3, engine=keep_engine, settings=settings, strength=0.6)
    for layer in kept.layers:
        layer.setVisible(False)
    edit_doc.refreshProjection()
    full = kl.mix(edit_doc, [SimpleNamespace(technique="watercolor", weight=1.0, region="")],
                  seed=3, engine=keep_engine, settings=settings)
    res["klein"]["mix_keep"] = {
        "parent": kept.layers[0].parentNode().name() if kept.layers[0].parentNode() else None,
        "layer_opacity": kept.layers[0].opacity(),
        "loras": [(g["inputs"]["LoraLoaderModelOnly"]["lora_name"],
                   g["inputs"]["LoraLoaderModelOnly"]["strength_model"])
                  for g in keep_engine.graphs if "LoraLoaderModelOnly" in g["inputs"]],
        "recipe": (kept.recipe.params.get("strength"), kept.recipe.params.get("keep_lora"),
                   full.recipe.params.get("keep_lora"))}
    for layer in full.layers:
        layer.setVisible(False)
    edit_doc.refreshProjection()

    # Back to photo, Modify and Integrate: the same strength through the keep LoRA, else the
    # result layer's opacity
    def strength_probe(engine, call):
        before = len(engine.graphs)
        result = call()
        node = "LoraLoaderModelOnly"
        out = {"loras": [[g["inputs"][node]["lora_name"], g["inputs"][node]["strength_model"]]
                         for g in engine.graphs[before:] if node in g["inputs"]],
               "opacity": result.layer.opacity(),
               "keep": result.recipe.params.get("keep_lora"),
               "strength": result.recipe.params.get("strength")}
        result.layer.setVisible(False)
        edit_doc.refreshProjection()
        return out

    probe_sel = Selection()
    probe_sel.select(100, 50, 60, 40, 255)
    res["klein"]["edit_keep"] = strength_probe(keep_engine, lambda: kl.edit(
        edit_doc, "make it a photo", seed=3, engine=keep_engine, settings=settings, strength=0.6))
    res["klein"]["edit_no_keep"] = strength_probe(klein_engine, lambda: kl.edit(
        edit_doc, "make it a photo", seed=3, engine=klein_engine, settings=settings, strength=0.6))
    res["klein"]["marked_keep"] = strength_probe(keep_engine, lambda: kl.edit_marked(
        edit_doc, probe_sel, "modify", "make it red", seed=3, engine=keep_engine,
        settings=settings, strength=0.55))
    res["klein"]["marked_no_keep"] = strength_probe(klein_engine, lambda: kl.edit_marked(
        edit_doc, probe_sel, "modify", "make it red", seed=3, engine=klein_engine,
        settings=settings, strength=0.55))
    res["klein"]["bad_edit_strength"] = capture(lambda: kl.edit(
        edit_doc, "x", engine=keep_engine, settings=settings, strength=0))
    # a public-domain painter: a detail of their real painting goes in as image 2
    from PyQt5.QtGui import QImage
    from krita_atelier.catalog import paintings
    detail = QImage(paintings.patch_path(paintings.for_technique("vincent_van_gogh")))

    def painter_mix(**kwargs):
        n_uploads = len(klein_engine.uploads)
        result = kl.mix(edit_doc, [SimpleNamespace(technique="vincent_van_gogh", weight=1.0,
                                                   region="")],
                        seed=3, engine=klein_engine, settings=settings, **kwargs)
        for layer in result.layers:
            layer.setVisible(False)
        edit_doc.refreshProjection()
        return {"uploads": [u["size"] for u in klein_engine.uploads[n_uploads:]],
                "loads": len(klein_engine.graphs[-1]["loads"]),
                "prompt": klein_engine.graphs[-1]["prompts"][0],
                "painting": result.recipe.params["techniques"][0].get("painting")}
    res["klein"]["mix_painting"] = painter_mix()
    res["klein"]["mix_painting"]["detail_size"] = [detail.width(), detail.height()]
    res["klein"]["mix_no_painting"] = painter_mix(use_paintings=False)
    res["klein"]["bad_strength"] = capture(lambda: kl.mix(
        edit_doc, [SimpleNamespace(technique="watercolor", weight=1.0, region="")],
        engine=klein_engine, settings=settings, strength=0))
    for node in edit_doc.rootNode().childNodes():  # the flat technique layers cover the photo
        if node.name().startswith("Technique: "):
            node.setVisible(False)
    edit_doc.refreshProjection()
    klein_step("face", lambda: kl.swap_faces(edit_doc, ref, selection=mark_sel, seed=4,
                                             engine=klein_engine, settings=settings))
    res["klein"]["bad_kind"] = capture(lambda: kl.edit_marked(edit_doc, mark_sel, "paint", "x",
                                                              engine=klein_engine,
                                                              settings=settings))
    res["klein"]["no_selection"] = capture(lambda: kl.edit_marked(edit_doc, None, "modify", "x",
                                                                  engine=klein_engine,
                                                                  settings=settings))
    edit_doc.close()
    res["integrate"] = _integrate(settings)
    res["cleanup"] = _cleanup(settings)
    res["develop_klein"] = _develop_klein(settings)
    res["points"] = _points(settings)
    res["straighten"] = _straighten(settings)
    res["remove_shadow"] = _remove_shadow()
    res["integrate_layer"] = _integrate_layer()
    res["consume"] = _consume()
    res["small_bugs"] = _small_bugs()
    return res


def _integrate(settings):
    """Integrate: a yellow square on the beige background, colour-matched then repainted."""
    from krita import Selection
    from PyQt5.QtGui import QColor, QImage
    from krita_atelier.operations.integrate import integrate
    from krita_atelier.workbench import nodes as wb_nodes
    out = {}
    doc = new_document("integrate", 120, 100)
    square = QImage(120, 100, QImage.Format_ARGB32)
    square.fill(QColor(0, 0, 0, 0))
    for y in range(30, 70):
        for x in range(40, 80):
            square.setPixelColor(x, y, QColor(250, 220, 20))
    wb_nodes.add_paint_layer(doc, doc.rootNode(), "Object", square, above=doc.rootNode().childNodes()[0])
    sel = Selection()
    sel.select(40, 30, 40, 40, 255)
    engine = FakeEngine()
    result = integrate(doc, sel, " a yellow box ", light_from="right", colour=1.0, strength=0.4,
                       seed=5, engine=engine, settings=settings)
    colour = _named(doc, "Integrated colour")
    obj_mask = result.layer.childNodes()[0]
    graph = engine.graphs[-1]
    out["sdxl"] = {
        "layer": result.layer.name(),
        "top_level": [n.name() for n in doc.rootNode().childNodes() if n.type() != "selectionmask"],
        "colour_children": [c.name() for c in colour.childNodes()] if colour else None,
        "colour_inside": pixel(colour, 60, 40) if colour else None,
        "colour_mask": [bytes(colour.childNodes()[0].pixelData(60, 40, 1, 1))[0],
                        bytes(colour.childNodes()[0].pixelData(10, 10, 1, 1))[0]] if colour else None,
        "object_mask": [obj_mask.name(), bytes(obj_mask.pixelData(35, 40, 1, 1))[0],
                        bytes(obj_mask.pixelData(5, 5, 1, 1))[0]],
        "denoise": graph["inputs"]["KSampler"]["denoise"],
        "positive": graph["prompts"][0], "negative": graph["prompts"][1],
        "recipe": [result.recipe.operation, result.recipe.params.get("colour"),
                   result.recipe.params.get("light_from"), result.recipe.params.get("strength")]}
    out["sdxl"]["colour_method"] = result.recipe.params.get("colour_method")
    # PCT-Net in ComfyUI: the colour step is its harmonization, dosed by the colour amount; when
    # it fails (weights missing) the colour match does it, and the recipe says why
    harmonized = {}
    for case, amount, error in (("full", 1.0, None), ("half", 0.5, None),
                                ("failed", 1.0, "ComfyUI job failed: PCT-Net weights not found")):
        hdoc = new_document(f"integrate-pct-{case}", 120, 100)
        wb_nodes.add_paint_layer(hdoc, hdoc.rootNode(), "Object", square,
                                 above=hdoc.rootNode().childNodes()[0])
        hengine = FakeEngine()
        hengine.nodes = {"AtelierPCTNet"}
        hengine.harmonize_error = error
        hresult = integrate(hdoc, sel, "a yellow box", light_from="right", colour=amount,
                            strength=0.4, seed=5, engine=hengine, settings=settings)
        hcolour = _named(hdoc, "Integrated colour")
        harmonized[case] = {"inside": pixel(hcolour, 60, 40)[:3],
                            "graph": [g["types"] for g in hengine.graphs
                                      if "AtelierPCTNet" in g["types"]] != [],
                            "method": hresult.recipe.params.get("colour_method"),
                            "fallback": hresult.recipe.params.get("colour_fallback")}
        hdoc.close()
    out["harmonize"] = harmonized
    # a pasted object still on its own rectangle of background: BiRefNet cuts it out first (a
    # "Cut-out" mask on the pasted layer) and the mark keeps only the object; a layer that is
    # already a shape is left as it is
    from krita_atelier.comfyui.client import NodeResults

    class MatteKlein(FakeEngine):
        def __init__(self):
            super().__init__()
            self.crops = []

        def has_node(self, node):
            return node == "AtelierBiRefNet"

        def upload(self, path, name=None):
            self.crops.append(QImage(str(path)))
            return super().upload(path, name)

        def run_nodes(self, graph, timeout=600):
            if not any(n["class_type"] == "AtelierBiRefNet" for n in graph.values()):
                return super().run_nodes(graph, timeout)
            save = next(nid for nid, n in graph.items() if n["class_type"] == "SaveImage")
            return NodeResults({save: [{"filename": "matte"}]})

        def download(self, image):
            if image["filename"] != "matte":
                return super().download(image)
            from PyQt5.QtCore import QBuffer, QByteArray, QIODevice
            crop = self.crops[-1]
            matte = QImage(crop.width(), crop.height(), QImage.Format_RGB32)
            for y in range(crop.height()):
                for x in range(crop.width()):
                    v = 255 if crop.pixelColor(x, y).green() > 200 else 0
                    matte.setPixelColor(x, y, QColor(v, v, v))
            data = QByteArray()
            buffer = QBuffer(data)
            buffer.open(QIODevice.WriteOnly)
            matte.save(buffer, "PNG")
            return bytes(data)

    cut = {}
    for case, shaped in (("pasted", False), ("shaped", True)):
        cdoc = new_document(f"integrate-cut-{case}", 120, 100)
        pasted = QImage(120, 100, QImage.Format_ARGB32)
        pasted.fill(QColor(0, 0, 0, 0))
        for y in range(30, 80):
            for x in range(40, 80):
                inside = (x - 60) ** 2 + (y - 55) ** 2 <= 12 ** 2
                if inside:
                    pasted.setPixelColor(x, y, QColor(30, 230, 40))  # the object
                elif not shaped:
                    pasted.setPixelColor(x, y, QColor(20, 40, 160))  # its own background
        layer = wb_nodes.add_paint_layer(cdoc, cdoc.rootNode(), "Pasted", pasted,
                                         above=cdoc.rootNode().childNodes()[0])
        csel = Selection()
        csel.select(40, 30, 40, 50, 255)
        cengine = MatteKlein()
        cresult = integrate(cdoc, csel, "a green ball", light_from="left", colour=0.0,
                            strength=0.4, seed=5, engine=cengine, settings=settings)
        masks = [c for c in layer.childNodes() if c.type() == "transparencymask"]
        used = cresult.layer.childNodes()[0]
        cut[case] = {
            "masks": [m.name() for m in masks],
            "cut": [bytes(masks[0].pixelData(60, 55, 1, 1))[0],
                    bytes(masks[0].pixelData(42, 32, 1, 1))[0]] if masks else None,
            "corner_used": bytes(used.pixelData(42, 32, 1, 1))[0],
            "centre_used": bytes(used.pixelData(60, 55, 1, 1))[0],
            "recipe": cresult.recipe.params.get("cut_out")}
        cdoc.close()
    out["cut_out"] = cut
    # a contact shadow: lit from the left, cast to the right on the ground, never on the object
    shaded = new_document("integrate-shadow", 200, 100)
    wb_nodes.add_paint_layer(shaded, shaded.rootNode(), "Object", square.copy(0, 0, 120, 100),
                             above=shaded.rootNode().childNodes()[0])
    cast = integrate(shaded, sel, "a yellow box", light_from="left", colour=0.0, seed=5,
                     engine=FakeEngine(), settings=settings, contact_shadow=True)
    layer = _named(shaded, "Contact shadow")
    at = lambda x, y: bytes(layer.pixelData(x, y, 1, 1))[3] if layer else None  # noqa: E731
    out["shadow"] = {
        "top": [n.name() for n in shaded.rootNode().childNodes() if n.type() != "selectionmask"][-1],
        "right_low": at(95, 66), "left": at(20, 66), "on_object": at(60, 50),
        "high_right": at(95, 32), "base": at(60, 70),
        "recipe": cast.recipe.params.get("contact_shadow")}
    shaded.close()
    klein_engine = FakeEngine()
    plain = new_document("integrate-klein", 120, 100)
    wb_nodes.add_paint_layer(plain, plain.rootNode(), "Object", square, above=plain.rootNode().childNodes()[0])
    klein = integrate(plain, sel, "", light_from="left", colour=0.0, seed=5, engine=klein_engine,
                      settings=settings, klein=True)
    out["klein"] = {
        "layer": klein.layer.name(),
        "top_level": [n.name() for n in plain.rootNode().childNodes() if n.type() != "selectionmask"],
        "prompt": klein_engine.graphs[-1]["prompts"][0],
        "recipe": [klein.recipe.operation, klein.recipe.checkpoint, klein.recipe.params.get("colour")]}
    out["no_selection"] = capture(lambda: integrate(plain, None, engine=klein_engine, settings=settings))
    out["bad_colour"] = capture(lambda: integrate(plain, sel, colour=2, engine=klein_engine,
                                                  settings=settings))
    doc.close()
    plain.close()
    return out


def _develop_klein(settings):
    """Develop with Klein: goals and sliders as a prompt; only Klein's light is kept, under the
    live develop group, which then fine-tunes it."""
    from PyQt5.QtGui import QColor, QImage
    from krita_atelier.imaging.tone import Develop
    from krita_atelier.operations import develop
    from krita_atelier.workbench import nodes as wb_nodes
    out = {}
    doc = new_document("develop-klein", 600, 400)
    photo = QImage(600, 400, QImage.Format_ARGB32)
    photo.fill(QColor(90, 100, 110))
    wb_nodes.add_paint_layer(doc, doc.rootNode(), "Photo", photo)
    engine = FakeEngine()
    plain = develop.develop_klein(doc, ["hdr"], Develop(), seed=2, engine=engine,
                                  settings=settings)
    out["plain"] = {"top": top_names(doc)[-1], "children": [c.name() for c in plain.layer.childNodes()],
                    "operation": plain.recipe.operation, "model": plain.recipe.checkpoint,
                    "prompt": engine.graphs[0]["prompts"][0]}
    develop.apply(doc, Develop(shadows=30))
    again = develop.develop_klein(doc, ["sky"], Develop(shadows=40, detail=20), seed=3,
                                  engine=engine, settings=settings)
    out["under_live"] = {"order": top_names(doc), "goals": again.recipe.params["goals"],
                         "prompt": [g for g in engine.graphs if g["prompts"]][-1]["prompts"][0]}
    out["nothing"] = capture(lambda: develop.develop_klein(doc, [], Develop(detail=50),
                                                           engine=engine, settings=settings))
    doc.close()
    return out


def top_names(doc):
    return [n.name() for n in doc.rootNode().childNodes() if n.type() != "selectionmask"]


def _cleanup_klein(settings):
    """Remove clutter with Klein: told what to remove, no mask; what it changed limits the layer."""
    from PyQt5.QtGui import QColor, QImage
    from krita_atelier.operations import cleanup
    from krita_atelier.workbench import nodes as wb_nodes
    out = {}
    # the change mask: a dark pole and a faint 1 px cable Klein took away are in it, the sky is
    # not, though Klein drew the whole sky a little lighter; its colour is matched to the photo's
    before = QImage(400, 200, QImage.Format_ARGB32)
    before.fill(QColor(120, 160, 220))
    after = QImage(400, 200, QImage.Format_ARGB32)
    after.fill(QColor(136, 174, 232))  # lighter: the pasted sky showed the pole's silhouette
    for y in range(200):
        for x in range(180, 220):
            before.setPixelColor(x, y, QColor(40, 35, 30))
    for x in range(400):
        before.setPixelColor(x, 40, QColor(88, 122, 182))  # a faint thin cable
    matched, mask, share = cleanup.changes(before, after)
    value = lambda x, y: QColor(mask.pixel(x, y)).red()  # noqa: E731
    colour = lambda x, y: list(QColor(matched.pixel(x, y)).getRgb()[:3])  # noqa: E731
    out["change"] = {"pole": value(200, 100), "edge": value(178, 100), "sky": value(20, 120),
                     "far": value(300, 120), "cable": value(60, 40), "share": round(share, 2),
                     "pole_colour": colour(200, 100), "cable_colour": colour(60, 40)}
    out["unchanged"] = cleanup.changes(before, before.copy())[2]
    doc = new_document("cleanup-klein", 1200, 500)
    photo = QImage(1200, 500, QImage.Format_ARGB32)
    photo.fill(QColor(120, 160, 220))
    wb_nodes.add_paint_layer(doc, doc.rootNode(), "Photo", photo)
    engine = FakeEngine()
    result = cleanup.remove_with_klein(doc, ["poles", "cables"], " a red kiosk ", seed=5,
                                       engine=engine, settings=settings)
    graph = engine.graphs[-1]
    area = result.layer.childNodes()[0]
    out["result"] = {"layer": result.layer.name(),
                     "children": [c.name() for c in result.layer.childNodes()],
                     "pixel": pixel(result.layer, 600, 250)[:3],
                     "area": bytes(area.pixelData(600, 250, 1, 1))[0],
                     "prompt": graph["prompts"][0], "operation": result.recipe.operation,
                     "model": result.recipe.checkpoint, "things": result.recipe.params["things"],
                     "changed": result.recipe.params["changed_share"], "seed": result.recipe.seed}
    out["nothing_ticked"] = capture(lambda: cleanup.remove_with_klein(doc, [], " ", engine=engine,
                                                                     settings=settings))
    doc.close()
    # Klein gave the photo back as it was: no layer, a readable refusal
    same = new_document("cleanup-same", 300, 200)
    flat = QImage(300, 200, QImage.Format_ARGB32)
    flat.fill(QColor(*FAKE_COLORS["generate"]))  # the fake Klein's own colour
    wb_nodes.add_paint_layer(same, same.rootNode(), "Photo", flat)
    layers = len(same.rootNode().childNodes())
    out["same"] = {"error": capture(lambda: cleanup.remove_with_klein(
        same, ["poles"], engine=FakeEngine(), settings=settings)),
        "layers_added": len(same.rootNode().childNodes()) - layers}
    same.close()
    return out


def _cleanup(settings):
    """Remove clutter: find paints the cleanup mark, clean fills it with MAT in tiles."""
    from krita import Selection
    from PyQt5.QtGui import QColor, QImage
    from krita_atelier.operations import cleanup, mark as mk
    from krita_atelier.workbench import nodes as wb_nodes
    out = {}
    doc = new_document("cleanup", 1200, 500)
    photo = QImage(1200, 500, QImage.Format_ARGB32)
    photo.fill(QColor(120, 160, 220))
    wb_nodes.add_paint_layer(doc, doc.rootNode(), "Photo", photo)
    engine = FakeEngine()
    found = cleanup.find(doc, ["poles"], engine=engine, settings=settings)
    out["find_poles"] = found.counts
    out["poles_pieces"] = [{"label": p.label, "box": list(p.box), "included": p.included,
                            "size": [p.mask.width(), p.mask.height()]} for p in found.pieces]
    cleanup_mark = mk.find_mark(doc, "cleanup")
    out["mark"] = {"name": cleanup_mark.name() if cleanup_mark else None,
                   "centre": bytes(cleanup_mark.pixelData(600, 250, 1, 1))[3] if cleanup_mark else None,
                   "corner": bytes(cleanup_mark.pixelData(10, 10, 1, 1))[3] if cleanup_mark else None}
    found = cleanup.find(doc, ["cables"], engine=engine, settings=settings)
    out["find_cables"] = found.counts
    out["cables_pieces"] = [p.label for p in found.pieces]
    out["find_prompts"] = engine.graphs[-1]["prompts"]
    # cables SAM misses: thin dark lines over the light sky, found without a model, only in the
    # sky SAM finds (the fake SAM's middle box: x 300-900, y 125-375); a thick dark pole and a
    # line outside the sky are not cables
    lined = new_document("cleanup-lines", 1200, 500)
    sky = QImage(1200, 500, QImage.Format_ARGB32)
    sky.fill(QColor(150, 190, 240))
    for x in range(1200):
        for dy in (0, 1):
            sky.setPixelColor(x, 80 + x // 12 + dy, QColor(30, 30, 35))  # a cable, 2 px
    for y in range(0, 500):
        for x in range(700, 760):
            sky.setPixelColor(x, y, QColor(50, 45, 40))  # a pole, 60 px
    for x in range(0, 1200):
        sky.setPixelColor(x, 460, QColor(30, 30, 35))  # a dark line on the ground, not the sky
    wb_nodes.add_paint_layer(lined, lined.rootNode(), "Photo", sky)
    found = cleanup.find(lined, ["cables"], engine=FakeEngine(), settings=settings)
    line_mark = mk.find_mark(lined, "cleanup")
    alpha = lambda x, y: bytes(line_mark.pixelData(x, y, 1, 1))[3]  # noqa: E731
    out["lines"] = {"counts": found.counts, "labels": [p.label for p in found.pieces],
                    "on_cable": alpha(600, 80 + 600 // 12), "pole": alpha(730, 100),
                    "ground": alpha(150, 460)}
    lined.close()
    out["find_unknown"] = capture(lambda: cleanup.find(doc, ["clouds"], engine=engine,
                                                       settings=settings))
    result = cleanup.clean(doc, mk.mask_selection(doc, "cleanup"), seed=3, engine=engine,
                           settings=settings)
    area = result.layer.childNodes()[0]
    out["clean"] = {
        "layer": result.layer.name(), "children": [c.name() for c in result.layer.childNodes()],
        "filled": pixel(result.layer, 600, 250)[:3],
        "area": [bytes(area.pixelData(600, 250, 1, 1))[0], bytes(area.pixelData(10, 10, 1, 1))[0]],
        "tiles": engine.graphs[-1]["tiles"], "model": result.recipe.checkpoint,
        "recipe_tiles": len(result.recipe.params["tiles"]),
        "mark_left": mk.find_mark(doc, "cleanup") is not None}
    corner = Selection()
    corner.select(10, 10, 50, 50, 255)
    small = cleanup.clean(doc, corner, engine=engine, settings=settings)
    out["corner_tiles"] = engine.graphs[-1]["tiles"]
    out["corner_filled"] = pixel(small.layer, 30, 30)[:3]
    out["no_selection"] = capture(lambda: cleanup.clean(doc, None, engine=engine, settings=settings))
    out["lama_missing"] = capture(lambda: cleanup.clean(doc, corner, fill="lama", engine=engine,
                                                        settings=settings))
    engine.fills = ["MAT_Places512_G_fp16.safetensors", "big-lama.pt"]
    default = cleanup.clean(doc, corner, engine=engine, settings=settings)
    out["installed_default"] = engine.graphs[-1]["fill_model"]
    lama = cleanup.clean(doc, corner, fill="lama", engine=engine, settings=settings)
    out["lama"] = {"graph": engine.graphs[-1]["fill_model"], "recipe": lama.recipe.checkpoint,
                   "filled": pixel(lama.layer, 30, 30)[:3], "default_recipe": default.recipe.checkpoint}
    engine.fills = []
    # Remove with Klein, "Cover and fill" and nothing named: Clean up's fill on the remove mark
    # (Klein kept the flat grey patch as an object on a real photo)
    doc.setSelection(corner)
    mk.mark_from_selection(doc, "remove")
    removed = cleanup.clean(doc, mk.mask_selection(doc, "remove"), engine=engine,
                            settings=settings, operation="remove",
                            layer=("Removed object", "Removed area"))
    out["as_remove"] = {"layer": removed.layer.name(),
                        "children": [c.name() for c in removed.layer.childNodes()],
                        "operation": removed.recipe.operation,
                        "filled": pixel(removed.layer, 30, 30)[:3],
                        "remove_mark_left": mk.find_mark(doc, "remove") is not None}
    doc.close()
    out["klein"] = _cleanup_klein(settings)
    wide = new_document("cleanup-wide", 2200, 300)
    wb_nodes.add_paint_layer(wide, wide.rootNode(), "Photo", photo.scaled(2200, 300))
    sel = Selection()
    sel.select(2000, 100, 100, 100, 255)
    big = cleanup.clean(wide, sel, engine=engine, settings=settings)
    out["wide"] = {"working_size": big.recipe.params["working_size"],
                   "filled": pixel(big.layer, 2050, 150)[:3], "bounds": _bounds(big.layer)}
    wide.close()
    return out


def _integrate_layer():
    """Integrate's mark from a layer: its transparency mask when it has one (what Add makes),
    else what is painted on it (a pasted layer); it replaces what the mark held."""
    from PyQt5.QtGui import QColor, QImage
    from krita_atelier.operations import integrate as ig, mark as mk
    from krita_atelier.workbench import nodes as wb_nodes
    out = {}
    doc = new_document("integrate-layer", 200, 100)
    photo = QImage(200, 100, QImage.Format_ARGB32)
    photo.fill(QColor(120, 160, 220))
    wb_nodes.add_paint_layer(doc, doc.rootNode(), "Photo", photo)
    old = QImage(200, 100, QImage.Format_Grayscale8)
    old.fill(QColor(0, 0, 0))
    for yy in range(0, 10):
        for xx in range(0, 10):
            old.setPixelColor(xx, yy, QColor(255, 255, 255))
    mk.mark_from_masks(doc, "integrate", [old])  # something painted before
    pasted = QImage(60, 40, QImage.Format_ARGB32)
    pasted.fill(QColor(200, 30, 30))
    layer = wb_nodes.add_paint_layer(doc, doc.rootNode(), "Pasted", pasted, 100, 40)
    node = ig.mark_from_layer(doc, layer)
    alpha = lambda x, y: bytes(node.pixelData(x, y, 1, 1))[3]
    out["pasted"] = {"name": node.name(), "inside": alpha(120, 60), "outside": alpha(50, 60),
                     "old": alpha(5, 5)}
    masked = QImage(200, 100, QImage.Format_ARGB32)
    masked.fill(QColor(30, 200, 30))  # a full layer limited by its mask, like Add's
    added = wb_nodes.add_paint_layer(doc, doc.rootNode(), "Added object", masked)
    area = QImage(200, 100, QImage.Format_Grayscale8)
    area.fill(QColor(0, 0, 0))
    for yy in range(20, 60):
        for xx in range(20, 60):
            area.setPixelColor(xx, yy, QColor(255, 255, 255))
    wb_nodes.add_transparency_mask(doc, added, "Added object area", area)
    node = ig.mark_from_layer(doc, added)
    alpha = lambda x, y: bytes(node.pixelData(x, y, 1, 1))[3]
    out["masked"] = {"inside": alpha(40, 40), "outside": alpha(150, 80)}
    empty = wb_nodes.add_paint_layer(doc, doc.rootNode(), "Empty", QImage(10, 10,
                                                                         QImage.Format_ARGB32))
    empty.setPixelData(bytes(10 * 10 * 4), 0, 0, 10, 10)
    out["empty"] = capture(lambda: ig.mark_from_layer(doc, empty))
    doc.close()
    return out


def _remove_shadow():
    """Remove with its shadow: the mark grows by where the object's shadow falls, away from the
    light; the object stays marked."""
    from krita import Selection
    from krita_atelier.operations import shadow_area
    out = {}
    doc = new_document("remove-shadow", 300, 200)
    sel = Selection()
    sel.select(100, 40, 30, 100, 255)  # a post standing on row 139
    for light in ("left", "top"):
        grown = shadow_area.with_shadow(doc, sel, light)
        at = lambda x, y: bytes(grown.pixelData(x, y, 1, 1))[0]  # noqa: E731
        out[light] = {"object": at(115, 90), "right_low": at(150, 132), "left": at(60, 130),
                      "high_right": at(170, 50), "base": at(115, 141),
                      "box": [grown.x(), grown.y(), grown.width(), grown.height()]}
    out["empty"] = capture(lambda: shadow_area.with_shadow(doc, Selection(), "left"))
    doc.close()
    return out


def _straighten(settings):
    """Straighten: GeoCalib (the fake says roll 10) measures a smaller copy; the picture is turned
    back to level on a "Straightened" layer with no empty corner."""
    import math
    from PyQt5.QtGui import QColor, QImage
    from krita_atelier.operations import straighten
    from krita_atelier.workbench import nodes as wb_nodes
    out = {}
    doc = new_document("straighten", 2048, 1024)
    photo = QImage(2048, 1024, QImage.Format_ARGB32)
    photo.fill(QColor(200, 210, 220))
    cx, cy = 1024, 512
    for d in range(-700, 701):  # a horizon tilted 10 degrees up to the right on screen
        x, y = cx + d, cy - d * math.tan(math.radians(10))
        for t in range(-3, 4):
            photo.setPixelColor(int(round(x)), int(round(y)) + t, QColor(20, 20, 30))
    wb_nodes.add_paint_layer(doc, doc.rootNode(), "Photo", photo)
    engine = FakeEngine()
    camera = straighten.measure(doc, engine=engine, settings=settings)
    out["measure"] = {"roll": camera.roll, "focal": camera.focal, "key": engine.graphs[-1]["key"],
                      "types": engine.graphs[-1]["types"],
                      "sent": engine.graphs[-1]["image_size"]}
    result = straighten.apply(doc, camera, settings=settings)
    layer = result.layer
    dark = lambda x, y: sum(pixel(layer, x, y)[:3]) < 200  # noqa: E731
    out["level"] = {"name": layer.name(), "on_line": [dark(cx + d, cy) for d in (-400, 0, 400)],
                    "corners": [pixel(layer, x, y)[3] for x, y in ((1, 1), (2046, 1), (1, 1022),
                                                                   (2046, 1022))],
                    "zoom": result.recipe.params["zoom"]}
    # the corners filled by the AI instead of a zoom: the whole picture kept at its size
    filled = straighten.apply(doc, camera, fill=True, engine=engine, settings=settings)
    names = [n.name() for n in doc.rootNode().childNodes() if n.type() != "selectionmask"]
    out["fill"] = {"top": names[-2:], "zoom": filled.recipe.params["zoom"],
                   "fill": filled.recipe.params.get("fill"),
                   "corner": bytes(filled.layer.childNodes()[0].pixelData(2, 2, 1, 1))[0],
                   "middle": bytes(filled.layer.childNodes()[0].pixelData(1024, 512, 1, 1))[0],
                   "graph": engine.graphs[-1]["types"]}
    out["neither"] = capture(lambda: straighten.apply(doc, camera, level=False, verticals=False))
    missing = FakeEngine()
    missing.text_error = "Cannot execute because node AtelierGeoCalib does not exist."
    out["missing"] = capture(lambda: straighten.measure(doc, engine=missing, settings=settings))
    doc.close()
    return out


def _points(settings):
    """Find from points: green and red dots on the points layer become SAM's points (scaled to
    the image it sees), the plugin's own layers are hidden from it, the layer goes once found."""
    from PyQt5.QtGui import QColor, QImage
    from krita_atelier.operations import mark as mk, mask_points as mpo
    from krita_atelier.workbench import mask_points as mpt, nodes as wb_nodes
    out = {}
    doc = new_document("points", 2400, 1000)  # SAM sees it at the plugin's working size
    photo = QImage(2400, 1000, QImage.Format_ARGB32)
    photo.fill(QColor(120, 160, 220))
    wb_nodes.add_paint_layer(doc, doc.rootNode(), "Photo", photo)
    engine = FakeEngine()
    out["none"] = capture(lambda: mpo.find(doc, engine=engine, settings=settings))
    mark_layer = mk.ensure_mark(doc, "cleanup")
    layer = mpo.ensure_layer(doc)
    out["on_top"] = doc.rootNode().childNodes()[-1].name()
    dots = QImage(2400, 1000, QImage.Format_ARGB32)
    dots.fill(QColor(0, 0, 0, 0))
    for (x, y), colour in (((1200, 500), mpt.POSITIVE), ((300, 200), mpt.NEGATIVE)):
        for yy in range(y - 10, y + 10):
            for xx in range(x - 10, x + 10):
                dots.setPixelColor(xx, yy, QColor(*colour))
    layer.setPixelData(wb_nodes.bgra_bytes(dots), 0, 0, 2400, 1000)
    out["read"] = [list(map(list, side)) for side in mpo.read(doc)]
    found = mpo.find(doc, engine=engine, settings=settings)
    inputs = engine.graphs[-1]["inputs"]["SAM3_Detect"]
    out["found"] = {"bbox": list(found.bbox) if found else None,
                    "size": [found.mask.width(), found.mask.height()] if found else None,
                    "positive": inputs.get("positive_coords"),
                    "negative": inputs.get("negative_coords"),
                    "text": "conditioning" in inputs,
                    "layer_left": mpo.find_layer(doc) is not None,
                    "mark_shown": mark_layer.visible()}
    piece = mpo.piece_in(found, (600, 0, 1200, 1000))
    out["piece"] = {"label": piece.label, "box": list(piece.box)} if piece else None
    out["outside"] = mpo.piece_in(found, (0, 0, 100, 100)) is None
    doc.close()
    return out


def _bounds(node):
    b = node.bounds()
    return [b.x(), b.y(), b.width(), b.height()]


def _named(doc, name):
    return next(n for n in doc.rootNode().childNodes() if n.name() == name)


def _consume():
    """A job consumes the area it used: its mark (deleted), or the selection when there was no
    visible mark (deselected, the mark the user hid kept); the unused one stays."""
    from krita import Selection
    from krita_atelier.operations import mark as mk
    from krita_atelier.operations.jobs import OperationSettings
    from krita_atelier.operations.remove_object import remove
    settings = OperationSettings(steps=3, save_recipes=False)
    out = {}
    for case in ("selection", "mark"):
        doc = new_document(f"consume-{case}", 200, 160)
        sel = Selection()
        sel.select(20, 20, 40, 40, 255)
        doc.setSelection(sel)
        mk.mark_from_selection(doc, "remove")  # a painted mark (the selection is gone)
        if case == "selection":
            mk.find_mark(doc, "remove").setVisible(False)  # hidden: the selection is the area
        other = Selection()
        other.select(100, 60, 50, 50, 255)
        doc.setSelection(other)
        remove(doc, mk.mask_selection(doc, "remove"), seed=1, engine=FakeEngine(),
               settings=settings)
        left = mk.find_mark(doc, "remove")
        out[case] = {"mark_left": left is not None,
                     "selection_left": mk.mask_io.active_selection(doc) is not None}
        doc.close()
    return out


def _small_bugs():
    """Enhance details leaves nothing half done when a region fails; Integrate keeps its result
    when only the contact shadow fails; a mark moved into a group is still the mark."""
    from krita import Selection
    from krita_atelier.operations import details, integrate, masked
    from krita_atelier.operations import mark as mk
    from krita_atelier.operations.jobs import OperationSettings
    settings = OperationSettings(steps=3, save_recipes=False)
    out = {}
    doc = new_document("details-fail", 200, 160)
    two = Selection()
    two.select(10, 10, 30, 30, 255)
    doc.setSelection(two)
    mk.mark_from_selection(doc, "details")
    two.select(140, 100, 30, 30, 255)
    doc.setSelection(two)
    mk.mark_from_selection(doc, "details")  # two separate painted areas: two regions
    real = masked.inpaint_selection
    calls = []

    def second_fails(*args, **kwargs):
        calls.append(1)
        if len(calls) == 2:
            raise RuntimeError("ComfyUI job failed: out of memory")
        return real(*args, **kwargs)

    masked.inpaint_selection = second_fails
    before = [n.name() for n in doc.rootNode().childNodes()]
    try:
        details.enhance_marked(doc, mk.mask_selection(doc, "details"), "hand", engine=FakeEngine(),
                               settings=settings)
        out["details_error"] = None
    except RuntimeError as exc:
        out["details_error"] = str(exc)
    finally:
        masked.inpaint_selection = real
    out["details_layers_added"] = [n.name() for n in doc.rootNode().childNodes()
                                   if n.name() not in before]
    out["details_mark_kept"] = mk.find_mark(doc, "details") is not None
    doc.close()

    doc = new_document("integrate-shadow", 200, 160)
    area = Selection()
    area.select(60, 40, 40, 80, 255)
    doc.setSelection(area)
    mk.mark_from_selection(doc, "integrate")
    real_shadow = integrate._shadow_layer
    integrate._shadow_layer = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no shadow"))
    try:
        result = integrate.integrate(doc, mk.mask_selection(doc, "integrate"), "a chair",
                                     colour=0, engine=FakeEngine(), settings=settings,
                                     contact_shadow=True)
        out["integrate"] = {"layer": result.layer.name(),
                            "warned": any("shadow" in w for w in result.warnings)}
    except Exception as exc:  # noqa: BLE001 - reported to the test
        out["integrate"] = {"error": str(exc)}
    finally:
        integrate._shadow_layer = real_shadow
    doc.close()

    doc = new_document("mark-in-group", 120, 80)
    area = Selection()
    area.select(10, 10, 20, 20, 255)
    doc.setSelection(area)
    node = mk.mark_from_selection(doc, "remove")
    group = doc.createGroupLayer("My group")
    doc.rootNode().addChildNode(group, None)
    clone = node.duplicate()
    node.remove()
    group.addChildNode(clone, None)
    doc.refreshProjection()
    out["group"] = {"found": mk.find_mark(doc, "remove") is not None,
                    "area": mk.mask_selection(doc, "remove") is not None,
                    "helper": any(n.name() == clone.name() for n in mk.helpers(doc))}
    mk.ensure_mark(doc, "remove")
    out["group"]["marks"] = len(mk.marks(doc))  # no second mark made next to it
    doc.close()
    return out


def __main__(args):
    out = os.environ.get("ATELIER_RESULT", "/tmp/atelier_result.json")
    try:
        result = build(os.environ["ATELIER_OUT_DIR"])
    except Exception:
        result = {"ok": False, "error": traceback.format_exc()}
    with open(out, "w") as f:
        json.dump(result, f)
