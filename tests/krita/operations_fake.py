"""Headless check (run with scripts/krita-headless.sh): run every Krita operation against a fake
engine on a saved document and on an unsaved one, writing observed effects to $ATELIER_RESULT."""
import hashlib
import json
import os
import traceback

FAKE_COLORS = {"generate": (30, 90, 200), "remove": (200, 40, 40), "expand": (40, 200, 90),
               "upscale": (250, 220, 20), "refine": (150, 60, 160)}
PAINTERS_COLOR = (10, 200, 200)  # anything painted by the people's painting model


class FakeEngine:
    """Answers each graph with a flat PNG sized like the real ComfyUI result would be. The
    object generation (grey-background prompt) returns a brown block on grey, which the fake
    SAM 3 mask (a white box in the middle) cuts out."""

    def __init__(self):
        self.uploads, self.graphs, self._results, self._sizes = [], [], {}, {}
        self.sam_error = None  # e.g. SAM's no-match message: the detection graph fails with it

    def upload(self, path, name=None):
        from PyQt5.QtGui import QImage
        img = QImage(str(path))
        self.uploads.append({"name": name, "size": [img.width(), img.height()]})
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
                            "inputs": {k: _plain(v) for k, v in types.items()},
                            "denoises": sorted(n["inputs"]["denoise"] for n in graph.values()
                                               if n["class_type"] == "KSampler")})
        if "SAM3_Detect" in types and self.sam_error:
            from krita_atelier.comfyui.client import ComfyError
            raise ComfyError(self.sam_error)
        if "SAM3_Detect" in types:  # a white box in the middle, like a segmented subject
            from PyQt5.QtGui import QColor
            w, h = self._sizes[types["LoadImage"]["image"]]
            mask = QImage(w, h, QImage.Format_Grayscale8)
            mask.fill(QColor(0, 0, 0))
            for yy in range(h // 4, h * 3 // 4):
                for xx in range(w // 4, w * 3 // 4):
                    mask.setPixelColor(xx, yy, QColor(255, 255, 255))
            data = QByteArray()
            buf = QBuffer(data)
            buf.open(QIODevice.WriteOnly)
            mask.save(buf, "PNG")
            key = f"fake-mask-{len(self._results)}.png"
            self._results[key] = bytes(data)
            return [{"filename": key}]
        if "ReActorFaceSwap" in types:  # the target image keeps its size, the faces change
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
            factor = 4 if "X4" in types["UpscaleModelLoader"]["model_name"] else 2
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

    def run_nodes(self, graph, timeout=600):
        """Like ComfyUI: each SaveImage node gets the images of the graph (the fake SAM box)."""
        from krita_atelier.comfyui.client import NodeResults
        if self.sam_error:
            detect = next(nid for nid, n in graph.items() if n["class_type"] == "SAM3_Detect")
            return NodeResults({}, (detect, self.sam_error))
        images = self.run(graph, timeout)
        return NodeResults({nid: images for nid, n in graph.items() if n["class_type"] == "SaveImage"})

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
    folder = os.path.splitext(kra)[0] + ".atelier"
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
    klein_step("replace", lambda: kl.edit_marked(edit_doc, mark_sel, "replace", "a blue vase",
                                                 references=[red], seed=2, engine=klein_engine,
                                                 settings=settings))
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
    return res


def _bounds(node):
    b = node.bounds()
    return [b.x(), b.y(), b.width(), b.height()]


def _named(doc, name):
    return next(n for n in doc.rootNode().childNodes() if n.name() == name)


def __main__(args):
    out = os.environ.get("ATELIER_RESULT", "/tmp/atelier_result.json")
    try:
        result = build(os.environ["ATELIER_OUT_DIR"])
    except Exception:
        result = {"ok": False, "error": traceback.format_exc()}
    with open(out, "w") as f:
        json.dump(result, f)
