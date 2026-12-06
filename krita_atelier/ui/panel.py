"""The Krita Atelier panel: one tab per operation, each with its own inputs and run button.

Shared controls sit outside the tabs: the local-model switch, the box to check a prepared text,
the seed, cancel, progress and the status lines.

`AtelierPanel` is a plain QWidget so it can be built and driven in tests; `docker.AtelierDocker`
only wraps it. Everything it needs is injectable: the engine factory, the operations, the
enhancer and the `Krita.instance` accessor. Operations run on the GUI thread (they call Krita),
with their engine calls moved to a worker thread by `worker.ThreadedEngine` (see `worker`).

Requires PyQt5; import only from code running inside Krita.
"""
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

from PyQt5.QtCore import QLocale, QSize, Qt, QTimer
from PyQt5.QtGui import QColor, QIcon, QImage, QPixmap
from PyQt5.QtWidgets import (QAbstractItemView, QAbstractSpinBox, QBoxLayout, QButtonGroup, QCheckBox,
                             QColorDialog, QComboBox,
                             QDoubleSpinBox, QFileDialog,
                             QFormLayout, QListWidget, QListWidgetItem,
                             QFrame, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                             QPlainTextEdit, QProgressBar, QPushButton, QRadioButton,
                             QScrollArea, QSlider, QSpinBox, QTreeWidget, QTreeWidgetItem,
                             QTabWidget, QVBoxLayout, QWidget)

from .. import catalog
from .. import config as settings_file
from ..comfyui import workflows as wf
from ..comfyui.client import ComfyClient
from ..comfyui.server import ensure_server as ensure_comfy_server
from ..comfyui.server import is_startable as can_start_comfy_server
from ..operations import models as model_choice
from ..operations.plan import (DEFAULT_DETAIL_STRENGTH, DETAIL_KINDS, DETAIL_STRENGTH_RANGE,
                               FINISHING_STRENGTH_RANGE, PHOTO_STRENGTH_RANGE,
                               PHOTO_PASSES_RANGE, photo_passes,
                               DEFAULT_PHOTO_STRENGTH,
                               DEFAULT_FIDELITY, DEFAULT_MODIFY_STRENGTH, DEFAULT_STYLE_REFERENCE,
                               DEFAULT_FACE_IDENTITY, DEFAULT_PEOPLE_STRENGTH, FACE_IDENTITY_RANGE, DEFAULT_TECHNIQUE_STRENGTH, FIDELITY_RANGE,
                               MODIFY_STRENGTH_RANGE, PEOPLE_STRENGTH_RANGE, STYLE_REFERENCE_RANGE, TECHNIQUE_STRENGTH_RANGE, mark_brush_size,
                               technique_shares, INTEGRATE_COLOUR, INTEGRATE_STRENGTH)
from ..prompting.enhancer import EnhancedPrompt, detect_language, enhance
from ..imaging import tone
from ..workbench import face_parts, mask_pieces, scale
from ..workbench import landscape as landscape_areas
from ..workbench.geometry import LIGHT_SIDES
from ..vision import clutter, inventory, scenery
from ..interview.questions import build_interview, interview_section
from ..prompting.llm import (OllamaClient, enhance_with_llm, ensure_server, prepare_concept,
                             prepare_for_klein)
from ..prompting import klein_text, sizes
from . import payload
from .catalog_picker import CatalogPicker
from .mask_panel import MaskPanel
from .drop import accept_image_drops
from .thumbnail_grid import ThumbnailGrid
from .i18n import pick_language, tr
from .worker import ThreadedEngine, start_async

FACE_SWAP_DETAIL = 0.35  # operations.face_swap.DETAIL_STRENGTH (that module needs Krita)

from ..workbench.mark_colours import MARK_COLORS, MARK_COLOUR_NAMES  # noqa: E402
TAB_MARKS = {"scene_cleanup": ("cleanup", "smooth")}  # a tab holding more marks than its own
MARK_PANEL_OPERATIONS = ("remove", "replace", "modify", "add", "details", "integrate", "cleanup",
                         "smooth", "limbs")  # every mark has the same mask panel
REMOVAL_JOBS = ("cleanup", "cleanup_klein", "smooth", "remove_object")  # Landscape redraws its new sky after them
MARK_LABELS = {"cleanup": "cleanup_title", "smooth": "smooth_title"}  # else "tab_<operation>"  # a tab holding more than its own mark

# The tabs grouped by subject, each group's sections in the order of work (a group of one section
# shows its page with no second row of tabs).
GROUPS = (("create", ("create", "references", "techniques", "expand")),
          ("photo", ("straighten", "develop", "denoise", "sharpen", "finish", "photoreal",
                     "light", "upscale")),
          ("people", ("portrait", "details", "limbs", "faceswap", "wardrobe", "hair",
                      "expression")),
          ("landscape", ("landscape", "scene_cleanup")),
          ("objects", ("detect", "background", "transfer", "remove", "replace", "modify", "humanize",
                       "add", "integrate")),
          ("output", ("save", "settings")))

EXPAND_SIDES = ("left", "top", "right", "bottom")
MAX_EXPAND = 4096
# Tabs with a model menu (SDXL or FLUX.2 Klein), and tabs whose function exists only in SDXL
# (their menu shows SDXL and cannot change).
WIDE_WIDTH = 900  # px: from this width the panel switches to the wide layout (set_wide)
SIDE_WIDTH = 340  # px: the job and status column in the wide layout
QWIDGETSIZE_MAX = (1 << 24) - 1  # Qt's QWIDGETSIZE_MAX, not exported by PyQt5
MODEL_TABS = ("create", "techniques", "remove", "replace", "modify", "add", "integrate",
              "faceswap", "background", "photoreal")
SDXL_ONLY_TABS = ("expand", "details")
BACKGROUND_SOURCES = ("colour", "gradient", "image", "generated")  # workbench.backdrop.SOURCES
BACKGROUND_COLOURS = ((255, 255, 255), (40, 44, 60))  # a plain white, or white to a dark blue-grey
BACKGROUND_LIGHT = 0.5  # operations.background.DEFAULT_LIGHT
KLEIN_STRENGTH_RANGE = (0.1, 1.0)  # operations.klein_edit.mix: the opacity of its repaint
PROGRESS_SCALE = 1000  # progress bar range: overall advance of the job in thousandths
MIN_ADD_HEIGHT = 8  # px: the smallest object Size from the scene asks for
ASSETS = Path(__file__).resolve().parent.parent / "assets"
LOOK_FOLDERS = {"sky": "skies", "water": "waters"}  # their thumbnails (scripts/render_skies.py)
LOOK_ICON = (72, 48)
HAIR_FOLDER = "hairstyles"  # the hairstyles' thumbnails (scripts/render_hairstyles.py)
HAIR_ICON = 40  # in the list
HAIR_PREVIEW = 128  # the chosen one, beside the list
OWN_PHOTO = "own"
LANDSCAPE_MASK_COLOURS = {"sky": "red", "vegetation": "yellow", "water": "pink"}
PORTRAIT_MASK_COLOURS = {"eyes": "cyan", "eyebrows": "green", "nose": "yellow", "lips": "pink",
                         "teeth": "purple", "skin": "orange", "heal": "white",
                         "under_eyes": "blue"}  # workbench.face_parts.MASK_COLOURS, by name
TONE_STRENGTH = 50  # Skin tone's intensity at first: half a big jump still looks like skin
REMOVED_LAYER = ("Removed object", "Removed area")  # klein_edit.MARKED_LAYERS["remove"]
DEVELOP_DELAY_MS = 150  # Develop redraws this long after a slider stops: not on every step


def default_operations():
    """The real use cases (imported here: they need Krita)."""
    from ..operations import mark, mask_io, plan
    from ..operations.add_object import add_object
    from ..operations.finishing import apply_finishing, depth_area, depth_ready
    from ..operations.selective_color import apply_color
    from ..operations.technique_mix import canvas_png, mix
    from ..vision import segment
    from ..operations.expand_canvas import expand
    from ..operations.export import export_all, export_recipes
    from ..operations import face_swap, sources
    from ..vision import detect
    from ..operations import preview
    from ..operations.details import enhance_details, enhance_marked
    from ..operations.generate import generate
    from ..operations.modify_area import modify
    from ..operations.remove_object import remove
    from ..operations.replace_object import replace
    from ..operations.upscale import upscale
    from ..operations import klein_edit
    from ..operations.integrate import integrate, mark_from_layer as integrate_mark_from_layer
    from ..operations import cleanup
    from ..operations import develop
    from ..operations import smooth
    from ..operations import scene_scale
    from ..operations import portrait
    from ..operations import landscape
    from ..operations import mask_layers
    from ..operations import looks
    from ..operations import light_lab
    from ..operations import straighten
    from ..operations import shadow_area
    from ..operations import sharpen as sharpening
    from ..operations import denoise as denoising
    from ..operations import mask_points
    from ..operations import background
    from ..operations import transfer
    from ..operations import photoreal
    klein = SimpleNamespace(generate=klein_edit.generate, edit=klein_edit.edit,
                            edit_marked=klein_edit.edit_marked, mix=klein_edit.mix,
                            swap_faces=klein_edit.swap_faces, marked_png=klein_edit.marked_png,
                            fix_limbs=klein_edit.fix_limbs, can_erase=klein_edit.can_erase)
    return SimpleNamespace(generate=generate, klein=klein, remove=remove, add_object=add_object,
                           to_photo=photoreal.to_photo, to_photo_klein=photoreal.to_photo_klein,
                           expand=expand,
                           upscale=upscale, replace=replace, modify=modify,
                           placement_from_selection=plan.placement_from_selection,
                           placement_from_bbox=plan.placement_from_bbox,
                           ensure_mark=mark.ensure_mark, clear_mark=mark.clear_mark,
                           fill_selection=mark.fill_selection,
                           erase_selection=mark.erase_selection,
                           active_selection=mask_io.active_selection,
                           selection_bytes=mask_io.selection_bytes,
                           selection_image=mask_io.selection_image,
                           find_mark=mark.find_mark, mark_color=mark.mark_color,
                           mask_selection=mark.mask_selection, mark_bbox=mark.mark_bbox,
                           activate_brush=mark.activate_brush, apply_color=apply_color,
                           apply_finishing=apply_finishing, depth_area=depth_area,
                           depth_ready=depth_ready, find_subject=segment.find, mix=mix,
                           canvas_png=canvas_png, export_all=export_all,
                           export_recipes=export_recipes, detect=detect.detect,
                           mark_from_masks=mark.mark_from_masks,
                           mark_from_selection=mark.mark_from_selection,
                           integrate=integrate,
                           integrate_mark_from_layer=integrate_mark_from_layer,
                           cleanup_find=cleanup.find, cleanup=cleanup.clean,
                           cleanup_klein=cleanup.remove_with_klein,
                           develop_analyze=develop.analyze, develop_apply=develop.apply,
                           develop_remove=develop.remove, develop_klein=develop.develop_klein,
                           smooth_find=smooth.find, smooth=smooth.smooth,
                           scene_scale=scene_scale.measure,
                           portrait_analyze=portrait.analyze, portrait_parts=portrait.find_parts,
                           portrait_apply=portrait.apply, portrait_discard=portrait.discard,
                           portrait_commit=portrait.commit, portrait_compare=portrait.compare,
                           portrait_show_masks=portrait.show_masks,
                           portrait_set_masks=portrait.set_masks_visible,
                           portrait_read_masks=portrait.read_masks,
                           portrait_edit_mask=portrait.edit_mask,
                           portrait_mask_layer=portrait.mask_layer,
                           mask_alpha=mask_layers.alpha, mask_refine=mask_layers.refine,
                           mask_follow=mask_layers.follow_photo,
                           mask_set_piece=mask_layers.set_piece,
                           activate_mark_tool=mark.activate_mark_tool,
                           mask_touched=mask_layers.touched,
                           straighten_measure=straighten.measure, straighten_apply=straighten.apply,
                           remove_with_shadow=shadow_area.with_shadow,
                           sharpen_apply=sharpening.apply, sharpen_remove=sharpening.remove,
                           sharpen_separate=sharpening.separate,
                           denoise_apply=denoising.apply, denoise_ai=denoising.apply_ai,
                           denoise_remove=denoising.remove,
                           points_activate=mask_points.activate, points_find=mask_points.find,
                           points_piece=mask_points.piece_in,
                           portrait_realistic_gains=portrait.realistic_gains,
                           portrait_realistic_image=portrait.realistic_image,
                           landscape_analyze=landscape.analyze,
                           landscape_show_masks=landscape.show_masks,
                           landscape_set_masks=landscape.set_masks_visible,
                           landscape_read_masks=landscape.read_masks,
                           landscape_edit_mask=landscape.edit_mask,
                           landscape_mask_layer=landscape.mask_layer,
                           landscape_follow_canvas=landscape.follow_canvas,
                           landscape_canvas_signature=landscape.canvas_signature,
                           landscape_apply=landscape.apply, landscape_compare=landscape.compare,
                           landscape_commit=landscape.commit, landscape_discard=landscape.discard,
                           landscape_paint_area=landscape.paint_area,
                           landscape_area_image=landscape.area_image,
                           landscape_placed_photo=landscape.placed_photo,
                           landscape_photo_warmth=landscape.photo_warmth,
                           detection_selection=detect.selection_from_masks,
                           subject_union=detect.union_gray,
                           enhance_details=enhance_details, enhance_marked=enhance_marked,
                           swap_faces=face_swap.swap_faces,
                           source_snapshot=sources.snapshot, tag_new=sources.tag_new,
                           flatten_visible=sources.flatten_visible,
                           flatten_all=sources.flatten_all,
                           image_sources=sources.image_sources, consolidate=sources.consolidate,
                           show_preview=preview.show,
                           clear_preview=preview.clear,
                           background_remove=background.remove,
                           background_change=background.change,
                           transfer=transfer.transfer,
                           look_wardrobe=looks.wardrobe, look_hair=looks.hair,
                           look_expression=looks.expression, look_humanize=looks.humanize,
                           look_subject_pngs=looks.subject_pngs,
                           light_layers=light_lab.light_layers, relight=light_lab.relight,
                           iclight_relight=light_lab.iclight_relight,
                           light_depth=light_lab.depth_field)


def _describe_for_photo(png, client=None):
    """What the canvas shows (subjects, colours, setting, light) for Back to photo."""
    from ..vision.analyze import describe_for_photo
    return describe_for_photo(png, client=client)


def _describe_canvas(png, client):
    """One English sentence about the canvas, from the local vision model."""
    from ..vision.analyze import analyze_image
    return analyze_image(png, client=client, kind="canvas").data["caption"]


def _krita_instance():
    from krita import Krita
    return Krita.instance()


class _PlainField:
    """A QPlainTextEdit seen as a one-line field (text, setText, setFocus), so the Create prompt
    goes through the same preparation as the other free texts."""

    def __init__(self, edit):
        self._edit = edit

    def text(self):
        return self._edit.toPlainText()

    def setText(self, text):
        self._edit.setPlainText(text)

    def setFocus(self):
        self._edit.setFocus()


class _InputError(Exception):
    """A missing or invalid input; `key` is the i18n message to show."""

    def __init__(self, key):
        super().__init__(key)
        self.key = key


class AtelierPanel(QWidget):
    def __init__(self, parent=None, engine_factory=ComfyClient, operations=None, enhancer=None,
                 krita_instance=_krita_instance, language=None, server_url=None,
                 llm_client=None, llm_starter=None, analyzer=None, thumbnail_renderer=None,
                 server_starter=None, canvas_describer=None, server_startable=None,
                 config_path=None, object_lister=None, mood_describer=None,
                 photo_describer=None):
        super().__init__(parent)
        self.lang = language or pick_language(QLocale().name())
        self._config_path = config_path
        self._config = settings_file.load(config_path)
        self._settings = self._config.operation_settings()
        self._engine_factory = engine_factory
        self._server_url = server_url or self._config.server_url
        self._engine = engine_factory(base_url=self._server_url)
        self._ops = operations or default_operations()
        self._enhance = enhancer or enhance
        self._llm_client = llm_client or OllamaClient
        self._llm_starter = llm_starter or ensure_server
        self._server_starter = server_starter or ensure_comfy_server
        self._server_startable = server_startable or can_start_comfy_server
        self._analyzer = analyzer
        self._canvas_describer = canvas_describer or _describe_canvas
        self._photo_describer = photo_describer or _describe_for_photo
        self._object_lister = object_lister or inventory.list_objects
        self._detection = None  # the last Detect result (items and their masks)
        self._thumbnail_renderer = thumbnail_renderer
        self._llm_preference = None  # explicit user choice; a status probe never overrides it
        self._llm_programmatic = False
        self._pending_translation = None
        self._subject_mask = None
        self._interview_questions, self._interview_widgets, self._interview_section = [], {}, None
        self._analyses = []
        self._krita = krita_instance
        self._job = None  # ThreadedEngine of the running job
        self._prep_token = 0  # bumped by Cancel: a late answer of a cancelled preparation is dropped
        self._prep_job = self._last_prep_job = None  # job being prepared, shown in the job line
        self._checkpoints = []  # checkpoint files the server lists, read after each server check
        self._face_swappers = []  # ReActor's swap models, empty when its node is not installed
        self._controlnets = []  # ControlNet files the server lists, read with the checkpoints
        self._klein_missing = None  # Klein files the server lacks; None until the server answers
        self.model_menus = {}  # tab key -> its model combo (SDXL or FLUX.2 Klein)
        self._sdxl_only = {}  # tab key -> the widgets that only work with SDXL
        self._klein_only = {}  # tab key -> the widgets that only work with FLUX.2 Klein
        # Modify's and Integrate's Strength: SDXL's denoise or how much Klein changes, each
        # model keeping its own value (Klein starts at 1, the whole edit)
        self._strength_values = {"modify": {"sdxl": DEFAULT_MODIFY_STRENGTH, "klein": 1.0},
                                 "integrate": {"sdxl": INTEGRATE_STRENGTH, "klein": 1.0}}
        self._strength_model = {"modify": "sdxl", "integrate": "sdxl"}
        self._doc_family = {}  # document key -> model family of its last generation or technique
        self.reference_widgets = []  # (path, weight spin, remove button, row widget)
        self.reference_options = {}  # row widget -> its role combo, region check and region mask
        self._mood_describer = mood_describer
        self._marked_describer = None  # vision.analyze.describe_marked unless a test sets one
        self._subject_namer = None  # vision.analyze.name_pointed unless a test sets one
        self._humanize_from_model = False  # the field holds the word the vision model just wrote
        self._medium_detector = None  # vision.analyze.picture_medium unless a test sets one
        self._active_doc = None  # the image in front when the free texts were last stored
        self._doc_texts = []  # [(document, {field: text})]: each image keeps its own texts
        self._clutter_checker = None  # vision.clutter.present unless a test sets one
        self._height_asker = sizes.ask_real_height  # tests replace the local model's answer
        self._portrait_pending = False  # a Portrait change waits for the running job
        self._landscape_pending = False
        self._scene_checker = None  # vision.scenery.present unless a test sets one
        self._size_note = ""
        self._save_asker = None  # _ask_save (a dialog) unless a test sets one
        self._llm_autostart = self._config.start_llm  # once per panel, when Ollama is found down
        self.tab_pages = {}  # tab key -> page widget
        self._build()
        self.check_server()

    # ----- layout -----
    def _t(self, key, **values):
        return tr(key, self.lang, **values)

    def _button(self, key, slot, name=None):
        button = QPushButton(self._t(key), self)
        button.setObjectName(name or key)
        button.clicked.connect(slot)
        return button

    def _build(self):
        """Shared controls on top (local model, prepared-text check), one tab per operation, and
        the job controls and status lines below the tabs."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addLayout(self._build_llm_row())
        self.notice_label = QLabel(self._t("notice_not_english"), self)
        self.notice_label.setWordWrap(True)
        self.notice_label.setStyleSheet("color: #b8860b;")
        self.notice_label.hide()
        layout.addWidget(self.notice_label)

        self.mark_buttons, self.clear_mark_buttons = {}, {}
        self.mark_panels, self.mask_panels = {}, {}  # Objects marks / every mask panel by kind
        self._refine_bases, self._picking = {}, {}
        self._live_running, self._live_again = False, set()  # one live preview drawn at a time
        self._mark_pieces = {}  # operation -> [mask_layers.Piece] its Find painted into its mark
        self.selection_mark_buttons = {}  # per marked tab: the active selection into its mark
        self.area_labels = {}  # per marked tab: which area its operation will use
        self.tabs = QTabWidget(self)
        self.tabs.setObjectName("operation_tabs")
        self.tabs.setUsesScrollButtons(True)
        self.tabs.setElideMode(Qt.ElideNone)
        for key, build in (("create", self._build_create_tab),
                           ("references", self._build_references_tab),
                           ("techniques", self._build_techniques_tab),
                           ("develop", self._build_develop_tab),
                           ("remove", self._build_remove_tab),
                           ("replace", self._build_replace_tab),
                           ("modify", self._build_modify_tab),
                           ("add", self._build_add_tab),
                           ("integrate", self._build_integrate_tab),
                           ("expand", self._build_expand_tab),
                           ("upscale", self._build_upscale_tab),
                           ("straighten", self._build_straighten_tab),
                           ("denoise", self._build_denoise_tab),
                           ("sharpen", self._build_sharpen_tab),
                           ("finish", self._build_finish_tab),
                           ("light", self._build_light_tab),
                           ("photoreal", self._build_photoreal_tab),
                           ("detect", self._build_detect_tab),
                           ("background", self._build_background_tab),
                           ("transfer", self._build_transfer_tab),
                           ("details", self._build_details_tab),
                           ("limbs", self._build_limbs_tab),
                           ("faceswap", self._build_faceswap_tab),
                           ("wardrobe", lambda p, l: self._build_look_tab("wardrobe", p, l)),
                           ("hair", lambda p, l: self._build_look_tab("hair", p, l)),
                           ("expression", lambda p, l: self._build_look_tab("expression", p, l)),
                           ("humanize", self._build_humanize_tab),
                           ("portrait", self._build_portrait_tab),
                           ("landscape", self._build_landscape_tab),
                           ("scene_cleanup", self._build_scene_cleanup_tab),
                           ("save", self._build_save_tab),
                           ("settings", self._build_settings_tab)):
            page, page_layout = self._tab_page(key)
            if key in MODEL_TABS or key in SDXL_ONLY_TABS:
                self._model_menu(page, page_layout, key)
            build(page, page_layout)
            page_layout.addStretch(1)
            self.tab_pages[key] = page
        self._build_groups()
        # One mark per operation; the remove one keeps the old attribute names for callers/tests.
        self.mark_button, self.clear_mark_button = self.mark_buttons["remove"], self.clear_mark_buttons["remove"]
        self._body = QBoxLayout(QBoxLayout.TopToBottom)
        self._body.addWidget(self.tabs, 1)
        self._side = QWidget(self)
        self._side.setObjectName("side_column")
        side = QVBoxLayout(self._side)
        side.setContentsMargins(0, 0, 0, 0)
        self._body.addWidget(self._side)
        layout.addLayout(self._body, 1)
        self.wide = False
        for tabs in [self.tabs, *(t for t in self.group_tabs.values() if t is not None)]:
            tabs.currentChanged.connect(lambda _index: self._update_preview())
            tabs.currentChanged.connect(lambda _index: self._refresh_images())
            tabs.currentChanged.connect(lambda _index: self._update_area())
            # Polygon paints every new selection into its mask: never a selection made elsewhere
            tabs.currentChanged.connect(lambda _index: self._stop_polygon())
        side.addWidget(self._build_translation_box())

        side.addWidget(self._build_job_box())
        side.addStretch(0)
        self.action_buttons = [self.enhance_button, self.add_reference_button, self.generate_button,
                               self.replace_improve_button, self.modify_improve_button,
                               self.object_improve_button, self.expand_improve_button,
                               self.mix_button, self.find_subject_button,
                               self.colour_button, self.finish_button, self.analyze_button,
                               self.apply_interview_button, self.examples_button,
                               self.describe_button,
                               *self.mark_buttons.values(), *self.clear_mark_buttons.values(),
                               *self.selection_mark_buttons.values(),
                               self.remove_button, self.replace_button, self.modify_button,
                               self.add_object_button, self.integrate_button,
                               self.straighten_button, self.sharpen_button,
                               self.denoise_button, self.denoise_remove_button,
                               self.sharpen_remove_button, self.separate_button,
                               self.add_integrate_button, self.integrate_layer_button,
                               self.integrate_describe_button, self.expand_button, self.upscale2_button,
                               self.upscale4_button, self.check_server_button,
                               self.server_start_button, self.settings_save_button,
                               self.save_browse_button, self.save_all_button,
                               self.consolidate_button, self.flat_button, self.flat_all_button,
                               self.detect_button,
                               *self.detect_mark_buttons.values(), self.detect_select_button,
                               self.detect_clear_button,
                               self.details_button, self.limbs_button, self.faceswap_browse_button,
                               self.faceswap_find_button,
                               self.faceswap_button, self.develop_auto_button,
                               self.develop_reset_button,
                               self.smooth_find_button, self.smooth_button,
                               self.portrait_analyze_button,  # the rest: only with a face picked
                               self.landscape_analyze_button,  # the rest: only once analyzed
                               self.background_find_button, self.background_remove_button,
                               self.background_change_button]  # its source fields: by source
        self.action_buttons += [self.transfer_open_button, self.transfer_refresh_button,
                                self.transfer_button]
        self.action_buttons += [w.run_button for w in self.look_widgets.values()]
        self.action_buttons += [b for w in self.look_widgets.values() for b in (w.who, w.who_clear)]
        self.action_buttons += [self.humanize_widgets.who, self.humanize_widgets.who_clear]
        self.action_buttons += [self.light_run_button]
        self._update_estimate()

    def set_wide(self, wide):
        """The wide layout (the docker floated or widened, e.g. on a second monitor): the groups
        as a column of tabs on the left, the section in the middle and the job and status
        column on the right; else everything stacked, as in a narrow docker (S8)."""
        wide = bool(wide)
        if wide == self.wide:
            return
        self.wide = wide
        self.tabs.setTabPosition(QTabWidget.West if wide else QTabWidget.North)
        self._body.setDirection(QBoxLayout.LeftToRight if wide else QBoxLayout.TopToBottom)
        self._side.setMaximumWidth(SIDE_WIDTH if wide else QWIDGETSIZE_MAX)
        self._side.setMinimumWidth(SIDE_WIDTH if wide else 0)

    def resizeEvent(self, event):  # noqa: N802 - Qt's name
        super().resizeEvent(event)
        self.set_wide(event.size().width() >= WIDE_WIDTH)

    def _build_groups(self):
        """The six groups as the top row of tabs, their sections as a second row (GROUPS)."""
        grouped = [key for _group, keys in GROUPS for key in keys]
        if sorted(grouped) != sorted(self.tab_pages):
            raise RuntimeError(f"GROUPS and the tabs differ: {sorted(grouped)} vs "
                               f"{sorted(self.tab_pages)}")
        self.group_keys, self.group_tabs, self._group_of = [], {}, {}
        for group, keys in GROUPS:
            self.group_keys.append(group)
            for key in keys:
                self._group_of[key] = group
            if len(keys) == 1:
                self.group_tabs[group] = None
                self.tabs.addTab(self.tab_pages[keys[0]], self._t("group_" + group))
                continue
            inner = QTabWidget(self)
            inner.setObjectName("sections_" + group)
            inner.setDocumentMode(True)
            inner.setUsesScrollButtons(True)
            inner.setElideMode(Qt.ElideNone)
            for key in keys:
                inner.addTab(self.tab_pages[key], self._t("tab_" + key))
            self.group_tabs[group] = inner
            self.tabs.addTab(inner, self._t("group_" + group))

    def _current_page(self):
        """The section page in front (inside its group)."""
        page = self.tabs.currentWidget()
        return page.currentWidget() if isinstance(page, QTabWidget) else page

    def _tab_page(self, key):
        """A scrollable tab page that starts with a one-line explanation of the operation."""
        page = QScrollArea(self)
        page.setWidgetResizable(True)
        page.setFrameShape(QFrame.NoFrame)
        body = QWidget(page)
        body.setObjectName("tab_" + key)
        page_layout = QVBoxLayout(body)
        hint = QLabel(self._t("hint_" + key), body)
        hint.setWordWrap(True)
        font = hint.font()
        font.setItalic(True)
        hint.setFont(font)
        page_layout.addWidget(hint)
        page.setWidget(body)
        return page, page_layout

    def _build_llm_row(self):
        row = QHBoxLayout()
        self.llm_toggle = QCheckBox(self._t("llm_toggle"), self)
        self.llm_toggle.setToolTip(self._t("llm_tooltip"))
        self.llm_toggle.setChecked(False)
        self.llm_toggle.toggled.connect(self._llm_choice)
        self.llm_label = QLabel(self._t("llm_unknown"), self)
        self.llm_label.setWordWrap(True)
        self.llm_start_button = self._button("start_llm", self.on_start_llm)
        self.llm_start_button.hide()
        row.addWidget(self.llm_toggle)
        row.addWidget(self.llm_label, 1)
        row.addWidget(self.llm_start_button)
        return row

    def _build_translation_box(self):
        self.translation_box = QGroupBox(self._t("translation_title"), self)
        form = QVBoxLayout(self.translation_box)
        self.translation_original = QLabel(self.translation_box)
        self.translation_original.setWordWrap(True)
        self.translation_text = QLabel(self.translation_box)
        self.translation_text.setWordWrap(True)
        form.addWidget(self.translation_original)
        form.addWidget(self.translation_text)
        buttons = QHBoxLayout()
        self.use_translation_button = self._button("use_translation", self.on_use_translation)
        self.keep_text_button = self._button("keep_text", self.on_keep_text)
        self.edit_translation_button = self._button("edit_translation", self.on_edit_translation)
        buttons.addWidget(self.use_translation_button)
        buttons.addWidget(self.keep_text_button)
        buttons.addWidget(self.edit_translation_button)
        form.addLayout(buttons)
        self.translation_box.hide()
        return self.translation_box

    def _build_job_box(self):
        """Seed, cancel, progress and the status lines shared by every tab."""
        box = QWidget(self)
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        # what the screen shows becomes one layer, from any section (the layers under it hidden)
        self.flat_button = self._button("flat", self.on_flatten)
        self.flat_button.setToolTip(self._t("flat_tooltip"))
        self.flat_all_button = self._button("flat_all", self.on_flatten_all)
        self.flat_all_button.setToolTip(self._t("flat_all_tooltip"))
        flat_row = QHBoxLayout()
        flat_row.addWidget(self.flat_button, 1)
        flat_row.addWidget(self.flat_all_button, 1)
        layout.addLayout(flat_row)
        seed_row = QHBoxLayout()
        seed_row.addWidget(QLabel(self._t("seed"), box))
        self.seed_edit = QLineEdit(box)
        self.seed_edit.setPlaceholderText(self._t("seed_placeholder"))
        seed_row.addWidget(self.seed_edit, 1)
        self.cancel_button = self._button("cancel", self.on_cancel)
        self.cancel_button.setEnabled(False)
        seed_row.addWidget(self.cancel_button)
        layout.addLayout(seed_row)
        self.progress_label = QLabel("", box)
        self.progress_bar = QProgressBar(box)
        self.progress_bar.setObjectName("progress")
        layout.addWidget(self.progress_label)
        layout.addWidget(self.progress_bar)
        self._reset_progress()
        self.server_label, self.job_label = QLabel(self._t("server_unknown")), QLabel(self._t("job_idle"))
        self.result_label, self.error_label = QLabel(self._t("result_none")), QLabel("")
        self.error_label.setStyleSheet("color: #c0392b;")
        for label in (self.job_label, self.result_label, self.error_label):
            label.setWordWrap(True)
            layout.addWidget(label)
        server_row = QHBoxLayout()
        self.server_label.setWordWrap(True)
        server_row.addWidget(self.server_label, 1)
        self.check_server_button = self._button("check_server", self.check_server)
        server_row.addWidget(self.check_server_button)
        self.server_start_button = self._button("start_server", self.on_start_server)
        self.server_start_button.hide()
        server_row.addWidget(self.server_start_button)
        layout.addLayout(server_row)
        return box

    def _build_create_tab(self, page, layout):
        layout.addWidget(QLabel(self._t("prompt"), page))
        self.prompt_edit = QPlainTextEdit(page)
        self.prompt_edit.setPlaceholderText(self._t("prompt_placeholder"))
        self.prompt_edit.setMaximumHeight(90)
        layout.addWidget(self.prompt_edit)
        kind = QHBoxLayout()
        self.photo_radio = QRadioButton(self._t("create_photo"), page)
        self.photo_radio.setToolTip(self._t("create_photo_tooltip"))
        self.painting_radio = QRadioButton(self._t("create_painting"), page)
        self.painting_radio.setToolTip(self._t("create_painting_tooltip"))
        self.photo_radio.setChecked(True)
        kind.addWidget(self.photo_radio)
        kind.addWidget(self.painting_radio)
        kind.addStretch(1)
        layout.addLayout(kind)
        self.use_techniques_check = QCheckBox(self._t("use_techniques"), page)
        self.use_techniques_check.setToolTip(self._t("use_techniques_tooltip"))
        self.use_techniques_check.setEnabled(False)
        self.use_techniques_check.toggled.connect(self._update_style)
        self.painting_radio.toggled.connect(self._update_style)
        layout.addWidget(self.use_techniques_check)
        self.enhance_button = self._button("enhance", self.on_enhance)
        layout.addWidget(self.enhance_button)
        self.positive_edit, self.negative_edit = QPlainTextEdit(page), QPlainTextEdit(page)
        for key, edit in (("positive", self.positive_edit), ("negative", self.negative_edit)):
            layout.addWidget(QLabel(self._t(key), page))
            edit.setMaximumHeight(70)
            layout.addWidget(edit)
        self.generate_button = self._primary(self._button("generate", self.on_generate))
        layout.addWidget(self.generate_button)

    def _build_references_tab(self, page, layout):
        self._references_layout = QVBoxLayout()
        layout.addLayout(self._references_layout)
        self.add_reference_button = self._button("add_reference", self.on_choose_references)
        self.add_reference_button.setToolTip(self._t("drop_references"))
        layout.addWidget(self.add_reference_button)
        klein_note = QLabel(self._t("references_klein_note"), page)
        klein_note.setWordWrap(True)
        layout.addWidget(klein_note)
        accept_image_drops(page.widget(), self.add_references)  # the scrolled body of the tab
        mood = QGroupBox(self._t("mood"), page)
        mood_layout = QVBoxLayout(mood)
        self.describe_mood_button = self._button("describe_mood", self.on_describe_mood)
        mood_layout.addWidget(self.describe_mood_button)
        self.mood_edit = QLineEdit(mood)
        self.mood_edit.setPlaceholderText(self._t("mood_placeholder"))
        self.mood_edit.setToolTip(self._t("mood_tooltip"))
        mood_layout.addWidget(self.mood_edit)
        layout.addWidget(mood)
        box = QGroupBox(self._t("interview"), page)
        interview = QVBoxLayout(box)
        self.analyze_button = self._button("analyze_references", self.on_analyze_references)
        interview.addWidget(self.analyze_button)
        self.interview_layout = QVBoxLayout()
        interview.addLayout(self.interview_layout)
        self.interview_summary = QLabel("", box)
        self.interview_summary.setWordWrap(True)
        interview.addWidget(self.interview_summary)
        self.apply_interview_button = self._button("apply_answers", self.on_apply_interview)
        interview.addWidget(self.apply_interview_button)
        layout.addWidget(box)

    def _build_techniques_tab(self, page, layout):
        self.catalog_picker = CatalogPicker(self.lang, page)
        self.catalog_picker.selection_changed = self._techniques_changed
        layout.addWidget(self.catalog_picker)
        form = QFormLayout()
        self.technique_description_edit = QLineEdit(page)
        self.technique_description_edit.setPlaceholderText(self._t("technique_description_placeholder"))
        self.describe_button = self._button("describe_canvas", self.on_describe_canvas)
        self.describe_button.setToolTip(self._t("describe_canvas_tooltip"))
        form.addRow(self._t("technique_description"),
                    self._field_row(page, self.technique_description_edit, self.describe_button))
        self.technique_summary = QLabel(self._t("technique_summary_none"), page)
        self.technique_summary.setWordWrap(True)
        self.technique_summary.setTextInteractionFlags(Qt.TextSelectableByMouse)
        form.addRow(self._t("technique_summary"), self.technique_summary)
        self.technique_strength = QDoubleSpinBox(page)
        self.technique_strength.setRange(*TECHNIQUE_STRENGTH_RANGE)
        self.technique_strength.setSingleStep(0.05)
        self.technique_strength.setDecimals(2)
        self.technique_strength.setValue(DEFAULT_TECHNIQUE_STRENGTH)
        self.technique_strength.setToolTip(self._t("technique_strength_tooltip"))
        form.addRow(self._t("technique_strength"), self.technique_strength)
        self.technique_fidelity = QDoubleSpinBox(page)
        self.technique_fidelity.setRange(*FIDELITY_RANGE)
        self.technique_fidelity.setSingleStep(0.05)
        self.technique_fidelity.setDecimals(2)
        self.technique_fidelity.setValue(DEFAULT_FIDELITY)
        self.technique_fidelity.setSpecialValueText(self._t("technique_fidelity_off"))
        self.technique_fidelity.setToolTip(self._t("technique_fidelity_tooltip"))
        form.addRow(self._t("technique_fidelity"), self.technique_fidelity)
        self.technique_style_reference = QDoubleSpinBox(page)
        self.technique_style_reference.setRange(*STYLE_REFERENCE_RANGE)
        self.technique_style_reference.setSingleStep(0.1)
        self.technique_style_reference.setDecimals(2)
        self.technique_style_reference.setValue(DEFAULT_STYLE_REFERENCE)
        self.technique_style_reference.setSpecialValueText(self._t("technique_style_reference_off"))
        self.technique_style_reference.setToolTip(self._t("technique_style_reference_tooltip"))
        form.addRow(self._t("technique_style_reference"), self.technique_style_reference)
        self.technique_people = QDoubleSpinBox(page)
        self.technique_people.setRange(*PEOPLE_STRENGTH_RANGE)
        self.technique_people.setSingleStep(0.05)
        self.technique_people.setDecimals(2)
        self.technique_people.setValue(DEFAULT_PEOPLE_STRENGTH)
        self.technique_people.setSpecialValueText(self._t("technique_people_off"))
        self.technique_people.setToolTip(self._t("technique_people_tooltip"))
        form.addRow(self._t("technique_people"), self.technique_people)
        self.technique_faces = QDoubleSpinBox(page)
        self.technique_faces.setRange(*FACE_IDENTITY_RANGE)
        self.technique_faces.setSingleStep(0.05)
        self.technique_faces.setDecimals(2)
        self.technique_faces.setValue(DEFAULT_FACE_IDENTITY)
        self.technique_faces.setSpecialValueText(self._t("technique_faces_off"))
        self.technique_faces.setToolTip(self._t("technique_faces_tooltip"))
        form.addRow(self._t("technique_faces"), self.technique_faces)
        self.technique_people_model = QCheckBox(self._t("technique_people_model"), page)
        self.technique_people_model.setChecked(True)
        form.addRow(self.technique_people_model)
        self._update_people_model()
        layout.addLayout(form)
        self.mix_regions_check = QCheckBox(self._t("mix_regions"), page)
        self.catalog_picker.allow_clash = self.mix_regions_check.isChecked
        self.mix_regions_check.setToolTip(self._t("mix_regions_tooltip"))
        layout.addWidget(self.mix_regions_check)
        self.technique_paintings = QCheckBox(self._t("technique_paintings"), page)
        self.technique_paintings.setChecked(True)
        self.technique_paintings.setToolTip(self._t("technique_paintings_tooltip"))
        layout.addWidget(self.technique_paintings)
        self._klein_only["techniques"] = [self.technique_paintings]
        self.estimate_label = QLabel("", page)
        layout.addWidget(self.estimate_label)
        self._sdxl_only["techniques"] = [self.technique_fidelity,
                                         self.technique_style_reference, self.technique_people,
                                         self.technique_faces, self.technique_people_model]
        self.mix_button = self._primary(self._button("apply_technique", self.on_mix, name="mix"))
        layout.addWidget(self.mix_button)
        self.examples_button = self._button("show_examples", self.on_show_examples)
        layout.addWidget(self.examples_button)
        self.thumbnail_grid = ThumbnailGrid(self.lang, self._engine, page,
                                            renderer=self._thumbnail_renderer,
                                            settings=self._settings)
        layout.addWidget(self.thumbnail_grid)

    def _modifier_field(self, page, form, key, label_key, placeholder_key=None):
        field = QLineEdit(page)
        if placeholder_key:
            field.setPlaceholderText(self._t(placeholder_key))
        improve = self._button("improve", lambda: self.on_improve(key))
        form.addRow(self._t(label_key), self._field_row(page, field, improve))
        return field, improve

    def _build_develop_tab(self, page, layout):
        """One slider per tone control (imaging.tone), Automatic, Apply and Reset."""
        self.develop_auto_button = self._button("develop_auto", self.on_develop_auto)
        self.develop_auto_button.setToolTip(self._t("develop_auto_tooltip"))
        layout.addWidget(self.develop_auto_button)
        form = QFormLayout()
        # HDR looks: a starting point for the sliders, built on Automatic (imaging.tone)
        self.develop_hdr_combo = QComboBox(page)
        self.develop_hdr_combo.addItem(self._t("develop_hdr_choose"), None)
        for look in tone.HDR_LOOKS:
            self.develop_hdr_combo.addItem(self._t("hdr." + look), look)
        self.develop_hdr_combo.setToolTip(self._t("develop_hdr_tooltip"))
        self.develop_hdr_combo.activated.connect(
            lambda index: self.on_develop_hdr(self.develop_hdr_combo.itemData(index)))
        form.addRow(self._t("develop_hdr"), self.develop_hdr_combo)
        self.develop_sliders, self.develop_values = {}, {}
        # live: the photo follows the sliders, redrawn once they pause (operations.develop)
        self._develop_timer = QTimer(self)
        self._develop_timer.setSingleShot(True)
        self._develop_timer.setInterval(DEVELOP_DELAY_MS)
        self._develop_timer.timeout.connect(self.on_develop_live)
        for key in tone.CONTROLS:
            slider = QSlider(Qt.Horizontal, page)
            slider.setRange(*tone.RANGES[key])
            slider.setValue(0)
            slider.setToolTip(self._t("develop_" + key + "_tooltip"))
            value = QLabel("0", page)
            value.setMinimumWidth(32)
            slider.valueChanged.connect(lambda v, label=value: label.setText(str(v)))
            slider.valueChanged.connect(lambda _v: self._develop_timer.start())
            row = QHBoxLayout()
            row.addWidget(slider, 1)
            row.addWidget(value)
            form.addRow(self._t("develop_" + key), row)
            self.develop_sliders[key], self.develop_values[key] = slider, value
        layout.addLayout(form)
        # only in the selection: Detect's "Make it the selection" or a hand-drawn one, edited
        # with Krita's own selection tools (Shift adds, Alt takes away)
        zone_row = QHBoxLayout()
        self.develop_zone_check = QCheckBox(self._t("develop_zone"), page)
        self.develop_zone_check.setToolTip(self._t("develop_zone_tooltip"))
        self.develop_zone_check.toggled.connect(self.on_develop_zone)
        self.develop_zone_button = self._button("develop_zone_update", self.on_develop_zone_update)
        self.develop_zone_button.setToolTip(self._t("develop_zone_update_tooltip"))
        self.develop_zone_button.setEnabled(False)
        zone_row.addWidget(self.develop_zone_check, 1)
        zone_row.addWidget(self.develop_zone_button)
        layout.addLayout(zone_row)
        self._develop_zone = None
        self.develop_reset_button = self._button("develop_reset", self.on_develop_reset)
        self.develop_reset_button.setToolTip(self._t("develop_reset_tooltip"))
        layout.addWidget(self.develop_reset_button)
        # what no filter does (a real HDR look, a recovered sky, no haze): the goals and the
        # sliders become one Klein instruction; the sliders then fine-tune its result live
        box = QGroupBox(self._t("develop_klein_title"), page)
        column = QVBoxLayout(box)
        hint = QLabel(self._t("hint_develop_klein"), box)
        hint.setWordWrap(True)
        column.addWidget(hint)
        self.develop_klein_checks = {}
        for goal in klein_text.DEVELOP_GOALS:
            check = QCheckBox(self._t("develop_goal." + goal), box)
            check.setToolTip(self._t("develop_goal." + goal + "_tooltip"))
            self.develop_klein_checks[goal] = check
            column.addWidget(check)
        self.develop_klein_button = self._primary(self._button("develop_klein",
                                                               self.on_develop_klein))
        self.develop_klein_button.setToolTip(self._t("develop_klein_tooltip"))
        column.addWidget(self.develop_klein_button)
        layout.addWidget(box)

    def _build_remove_tab(self, page, layout):
        form = QFormLayout()
        self.remove_what_edit = QLineEdit(page)
        self.remove_what_edit.setPlaceholderText(self._t("remove_what_placeholder"))
        self.remove_what_edit.setToolTip(self._t("remove_what_tooltip"))
        self.remove_what_edit.setEnabled(False)  # Klein only; SDXL fills from the surroundings
        # a lambda: clicked() passes its "checked" flag, which is not what to run afterwards
        self.describe_marked_button = self._button("describe_marked",
                                                   lambda: self.on_describe_marked())
        self.describe_marked_button.setToolTip(self._t("describe_marked_tooltip"))
        self.describe_marked_button.setEnabled(False)
        form.addRow(self._t("remove_what"),
                    self._field_row(page, self.remove_what_edit, self.describe_marked_button))
        layout.addLayout(form)
        # Klein only: what is hard to name (an arm cut by the frame) is covered and filled
        self.remove_fill_check = QCheckBox(self._t("remove_fill"), page)
        self.remove_fill_check.setToolTip(self._t("remove_fill_tooltip"))
        self.remove_fill_check.setEnabled(False)
        layout.addWidget(self.remove_fill_check)
        self.remove_fill_with_edit = QLineEdit(page)
        self.remove_fill_with_edit.setPlaceholderText(self._t("remove_fill_with_placeholder"))
        self.remove_fill_with_edit.setToolTip(self._t("remove_fill_with_tooltip"))
        self.remove_fill_with_edit.setEnabled(False)
        fill_form = QFormLayout()
        fill_form.addRow(self._t("remove_fill_with"), self.remove_fill_with_edit)
        layout.addLayout(fill_form)
        self._klein_only["remove"] = [self.remove_what_edit, self.describe_marked_button,
                                      self.remove_fill_check, self.remove_fill_with_edit]
        # its shadow too: the mark grows by where the shadow falls away from the light
        shadow_row = QHBoxLayout()
        self.remove_shadow_check = QCheckBox(self._t("remove_shadow"), page)
        self.remove_shadow_check.setToolTip(self._t("remove_shadow_tooltip"))
        self.remove_light_combo = QComboBox(page)
        for side in LIGHT_SIDES:
            self.remove_light_combo.addItem(self._t("light." + side), side)
        self.remove_light_combo.setToolTip(self._t("light_from_tooltip"))
        self.remove_light_combo.setEnabled(False)
        self.remove_shadow_check.toggled.connect(self.remove_light_combo.setEnabled)
        shadow_row.addWidget(self.remove_shadow_check, 1)
        shadow_row.addWidget(QLabel(self._t("light_from"), page))
        shadow_row.addWidget(self.remove_light_combo)
        layout.addLayout(shadow_row)
        layout.addLayout(self._mark_row("remove"))
        self.remove_button = self._primary(self._button("remove_object", self.on_remove))
        layout.addWidget(self.remove_button)

    def _build_scene_cleanup_tab(self, page, layout):
        """Landscape > Clean up the scene: what dirties the photo (cables, poles, lamps, signs)
        found and filled, and the artifacts left on smooth surfaces."""
        self._build_cleanup(page, layout)
        self._build_smooth(page, layout)

    def _build_cleanup(self, page, layout):
        """Remove clutter: tick (or write) what to take out and Remove with Klein takes it out of
        the whole photo, with no mark. What is hard to name: Find paints it into the cyan cleanup
        mark, retouch it, Fill the mark fills it with the Fill with model (no prompt)."""
        box = QGroupBox(self._t("cleanup_title"), page)
        column = QVBoxLayout(box)
        hint = QLabel(self._t("hint_cleanup"), box)
        hint.setWordWrap(True)
        column.addWidget(hint)
        grid = QGridLayout()
        self.cleanup_checks = {}
        for index, category in enumerate(clutter.CATEGORIES):
            check = QCheckBox(self._t("clutter." + category.key), box)
            check.setChecked(category.ticked)
            self.cleanup_checks[category.key] = check
            grid.addWidget(check, index // 3, index % 3)
        column.addLayout(grid)
        other_row = QFormLayout()
        self.cleanup_other_edit = QLineEdit(box)
        self.cleanup_other_edit.setPlaceholderText(self._t("cleanup_other_placeholder"))
        other_row.addRow(self._t("cleanup_other"), self.cleanup_other_edit)
        column.addLayout(other_row)
        self.cleanup_klein_button = self._primary(self._button("cleanup_klein",
                                                               self.on_cleanup_klein))
        self.cleanup_klein_button.setToolTip(self._t("cleanup_klein_tooltip"))
        column.addWidget(self.cleanup_klein_button)
        marked = QLabel(self._t("hint_cleanup_mark"), box)
        marked.setWordWrap(True)
        column.addWidget(marked)
        self.cleanup_find_button = self._button("cleanup_find", self.on_cleanup_find)
        self.cleanup_find_button.setToolTip(self._t("cleanup_find_tooltip"))
        column.addWidget(self.cleanup_find_button)
        column.addLayout(self._mark_row("cleanup"))
        fill_row = QFormLayout()
        self.cleanup_fill_combo = QComboBox(box)
        for fill in wf.FILLS:
            self.cleanup_fill_combo.addItem(self._t("fill." + fill), fill)
        self.cleanup_fill_combo.setToolTip(self._t("cleanup_fill_tooltip"))
        fill_row.addRow(self._t("cleanup_fill"), self.cleanup_fill_combo)
        column.addLayout(fill_row)
        self.cleanup_button = self._button("cleanup", self.on_cleanup)
        self.cleanup_button.setToolTip(self._t("cleanup_tooltip"))
        column.addWidget(self.cleanup_button)
        layout.addWidget(box)

    def _build_smooth(self, page, layout):
        """Smooth artifacts: Find paints what is left on smooth surfaces into the pink mark,
        retouch it, Smooth fills it from around (no AI, no ComfyUI)."""
        box = QGroupBox(self._t("smooth_title"), page)
        column = QVBoxLayout(box)
        hint = QLabel(self._t("hint_smooth"), box)
        hint.setWordWrap(True)
        column.addWidget(hint)
        self.smooth_find_button = self._button("smooth_find", self.on_smooth_find)
        self.smooth_find_button.setToolTip(self._t("smooth_find_tooltip"))
        column.addWidget(self.smooth_find_button)
        column.addLayout(self._mark_row("smooth"))
        self.smooth_button = self._primary(self._button("smooth", self.on_smooth))
        self.smooth_button.setToolTip(self._t("smooth_tooltip"))
        column.addWidget(self.smooth_button)
        layout.addWidget(box)

    def _build_replace_tab(self, page, layout):
        form = QFormLayout()
        self.replace_edit, self.replace_improve_button = self._modifier_field(
            page, form, "replace", "replace_prompt")
        layout.addLayout(form)
        layout.addLayout(self._mark_row("replace"))
        self.replace_button = self._primary(self._button("replace", self.on_replace))
        layout.addWidget(self.replace_button)

    def _build_modify_tab(self, page, layout):
        form = QFormLayout()
        self.modify_edit, self.modify_improve_button = self._modifier_field(
            page, form, "modify", "modify_prompt")
        self.modify_strength = QDoubleSpinBox(page)
        self.modify_strength.setRange(*MODIFY_STRENGTH_RANGE)
        self.modify_strength.setSingleStep(0.05)
        self.modify_strength.setDecimals(2)
        self.modify_strength.setValue(DEFAULT_MODIFY_STRENGTH)
        form.addRow(self._t("modify_strength"), self.modify_strength)
        self.modify_strength.setToolTip(self._t("modify_strength_tooltip"))
        layout.addLayout(form)
        layout.addLayout(self._mark_row("modify"))
        self.modify_button = self._primary(self._button("modify", self.on_modify))
        layout.addWidget(self.modify_button)

    def _build_add_tab(self, page, layout):
        form = QFormLayout()
        self.object_edit, self.object_improve_button = self._modifier_field(
            page, form, "add", "object_prompt")
        self.light_combo = QComboBox(page)
        for side in LIGHT_SIDES:
            self.light_combo.addItem(self._t("light." + side), side)
        self.light_combo.setToolTip(self._t("light_from_tooltip"))
        form.addRow(self._t("light_from"), self.light_combo)
        layout.addLayout(form)
        # the mark says where it stands; its height comes from people, cars and doors in the photo
        self.add_scale_check = QCheckBox(self._t("add_scale"), page)
        self.add_scale_check.setChecked(True)
        self.add_scale_check.setToolTip(self._t("add_scale_tooltip"))
        layout.addWidget(self.add_scale_check)
        layout.addLayout(self._mark_row("add"))
        self.add_object_button = self._primary(self._button("add_object", self.on_add_object))
        layout.addWidget(self.add_object_button)
        # the next step: the object just added goes to Integrate with its name and light
        self.add_integrate_button = self._button("add_integrate", self.on_add_integrate)
        self.add_integrate_button.setToolTip(self._t("add_integrate_tooltip"))
        self.add_integrate_button.hide()  # shown once an object was added
        layout.addWidget(self.add_integrate_button)
        self._added_layer = None

    def _build_integrate_tab(self, page, layout):
        """Make a marked object belong to the picture: its colour matched to its surroundings,
        then repainted with the scene's light, shadows and quality."""
        form = QFormLayout()
        self.integrate_what_edit = QLineEdit(page)
        self.integrate_what_edit.setPlaceholderText(self._t("integrate_what_placeholder"))
        self.integrate_describe_button = self._button(
            "describe_marked", lambda: self.on_describe_marked(operation="integrate"))
        self.integrate_describe_button.setToolTip(self._t("describe_marked_tooltip"))
        form.addRow(self._t("integrate_what"),
                    self._field_row(page, self.integrate_what_edit, self.integrate_describe_button))
        self.integrate_light_combo = QComboBox(page)
        for side in LIGHT_SIDES:
            self.integrate_light_combo.addItem(self._t("light." + side), side)
        self.integrate_light_combo.setToolTip(self._t("light_from_tooltip"))
        form.addRow(self._t("light_from"), self.integrate_light_combo)
        self.integrate_colour = QDoubleSpinBox(page)
        self.integrate_colour.setRange(0.0, 1.0)
        self.integrate_colour.setSingleStep(0.05)
        self.integrate_colour.setDecimals(2)
        self.integrate_colour.setValue(INTEGRATE_COLOUR)
        self.integrate_colour.setToolTip(self._t("integrate_colour_tooltip"))
        form.addRow(self._t("integrate_colour"), self.integrate_colour)
        self.integrate_strength = QDoubleSpinBox(page)
        self.integrate_strength.setRange(*MODIFY_STRENGTH_RANGE)
        self.integrate_strength.setSingleStep(0.05)
        self.integrate_strength.setDecimals(2)
        self.integrate_strength.setValue(INTEGRATE_STRENGTH)
        self.integrate_strength.setToolTip(self._t("integrate_strength_tooltip"))
        form.addRow(self._t("modify_strength"), self.integrate_strength)

        self.integrate_shadow_check = QCheckBox(self._t("integrate_shadow"), page)
        self.integrate_shadow_check.setChecked(True)
        self.integrate_shadow_check.setToolTip(self._t("integrate_shadow_tooltip"))
        form.addRow("", self.integrate_shadow_check)
        layout.addLayout(form)
        layout.addLayout(self._mark_row("integrate"))
        self.integrate_layer_button = self._button("integrate_layer", self.on_integrate_layer)
        self.integrate_layer_button.setToolTip(self._t("integrate_layer_tooltip"))
        layout.addWidget(self.integrate_layer_button)
        self.integrate_button = self._primary(self._button("integrate", self.on_integrate))
        layout.addWidget(self.integrate_button)

    def _build_background_tab(self, page, layout):
        """Remove the background behind the subject, or put a new one there: a colour, a
        gradient, the user's photo or one generated from words (SDXL or Klein)."""
        form = QFormLayout()
        self.background_subject_edit = QLineEdit(page)
        self.background_subject_edit.setPlaceholderText(self._t("background_subject_placeholder"))
        self.background_find_button = self._button("find_subject", self.on_background_find,
                                                   name="background_find")
        form.addRow(self._t("background_subject"),
                    self._field_row(page, self.background_subject_edit, self.background_find_button))
        self.background_subject_label = QLabel(self._t("background_subject_hint"), page)
        self.background_subject_label.setWordWrap(True)
        form.addRow("", self.background_subject_label)
        self.background_refine_check = QCheckBox(self._t("background_refine"), page)
        self.background_refine_check.setToolTip(self._t("background_refine_tooltip"))
        form.addRow("", self.background_refine_check)
        layout.addLayout(form)
        self.background_remove_button = self._button("background_remove", self.on_background_remove)
        self.background_remove_button.setToolTip(self._t("background_remove_tooltip"))
        layout.addWidget(self.background_remove_button)
        form = QFormLayout()
        self.background_source_combo = QComboBox(page)
        for source in BACKGROUND_SOURCES:
            self.background_source_combo.addItem(self._t("background_source." + source), source)
        self.background_source_combo.currentIndexChanged.connect(
            lambda _index: self._background_source_changed())
        form.addRow(self._t("background_source"), self.background_source_combo)
        self.background_colours = [QColor(*BACKGROUND_COLOURS[0]), QColor(*BACKGROUND_COLOURS[1])]
        self.background_colour_buttons = []
        for index, key in enumerate(("background_colour", "background_colour_bottom")):
            button = self._button(key, lambda _checked=False, i=index: self.on_background_colour(i),
                                  name=f"background_colour_{index}")
            self.background_colour_buttons.append(button)
            form.addRow(self._t(key), button)
        self.background_photo_edit = QLineEdit(page)
        self.background_photo_edit.setPlaceholderText(self._t("background_photo_placeholder"))
        self.background_browse_button = self._button("choose_image", self.on_background_browse,
                                                     name="background_browse")
        form.addRow(self._t("background_photo"),
                    self._field_row(page, self.background_photo_edit, self.background_browse_button))
        self.background_text_edit = QLineEdit(page)
        self.background_text_edit.setPlaceholderText(self._t("background_text_placeholder"))
        form.addRow(self._t("background_text"), self.background_text_edit)
        self.background_light = QDoubleSpinBox(page)
        self.background_light.setRange(0.0, 1.0)
        self.background_light.setSingleStep(0.05)
        self.background_light.setDecimals(2)
        self.background_light.setValue(BACKGROUND_LIGHT)
        self.background_light.setToolTip(self._t("background_light_tooltip"))
        form.addRow(self._t("background_light"), self.background_light)
        self.background_light_combo = QComboBox(page)
        for side in LIGHT_SIDES:
            self.background_light_combo.addItem(self._t("light." + side), side)
        self.background_light_combo.setToolTip(self._t("light_from_tooltip"))
        form.addRow(self._t("light_from"), self.background_light_combo)
        self.background_shadow_check = QCheckBox(self._t("integrate_shadow"), page)
        self.background_shadow_check.setChecked(False)  # a portrait cut by the frame: no ground
        self.background_shadow_check.setToolTip(self._t("integrate_shadow_tooltip"))
        form.addRow("", self.background_shadow_check)
        layout.addLayout(form)
        self.background_change_button = self._primary(
            self._button("background_change", self.on_background_change))
        layout.addWidget(self.background_change_button)
        self._paint_background_colours()
        self._background_source_changed()

    def _paint_background_colours(self):
        for button, colour in zip(self.background_colour_buttons, self.background_colours):
            text = "#000000" if colour.lightness() > 128 else "#ffffff"
            button.setStyleSheet(f"background-color: {colour.name()}; color: {text};")
            button.setText(colour.name())

    def _background_source_changed(self):
        """Only the fields of the chosen source are enabled."""
        source = self.background_source_combo.currentData()
        self.background_colour_buttons[0].setEnabled(source in ("colour", "gradient"))
        self.background_colour_buttons[1].setEnabled(source == "gradient")
        for widget in (self.background_photo_edit, self.background_browse_button):
            widget.setEnabled(source == "image")
        self.background_text_edit.setEnabled(source == "generated")

    def on_background_colour(self, index):
        colour = QColorDialog.getColor(self.background_colours[index], self,
                                       self._t("background_colour"))
        if colour.isValid():
            self.background_colours[index] = colour
            self._paint_background_colours()

    def on_background_browse(self):
        path, _ = QFileDialog.getOpenFileName(self, self._t("choose_image"),
                                              self.background_photo_edit.text().strip(),
                                              payload.IMAGE_FILTER)
        if path:
            self.background_photo_edit.setText(path)

    def on_background_find(self):
        if self._prepare_first(self.background_subject_edit, "_background_subject_concept",
                               self.on_background_find, "find_subject", kind="concept"):
            return

        def job(doc, engine, progress):
            text = self.background_subject_edit.text().strip() or self._prompt(required=False)
            if not text:
                raise _InputError("error_empty_subject")
            return self._ops.find_subject(doc, text, engine=engine, settings=self._settings,
                                          on_progress=progress)

        def done(objects):
            self._subject_found(objects)
            self.background_subject_label.setText(self.subject_label.text())
        self._run("find_subject", job, done=done)

    def on_background_remove(self):
        def job(doc, engine, progress):
            return self._ops.background_remove(
                doc, self._background_subject(doc), refine=self.background_refine_check.isChecked(),
                engine=engine, settings=self._settings, on_progress=progress)

        def done(result):
            lines = payload.result_lines(result.layer.name(), result.recipe_path, result.warnings,
                                         self.lang)
            self.result_label.setText("\n".join(lines + [self._t("background_removed")]))
        self._run("background_remove", job, done=done)

    def _background_subject(self, doc):
        """The active selection, else what Find subject found."""
        try:
            return self._region_subject(doc)
        except _InputError:
            raise _InputError("error_background_no_subject") from None

    def _backdrop(self):
        from ..workbench.backdrop import Backdrop
        source = self.background_source_combo.currentData()
        first, second = (tuple(c.getRgb()[:3]) for c in self.background_colours)
        if source == "image":
            path = self.background_photo_edit.text().strip()
            if not path:
                raise _InputError("error_background_no_photo")
            return Backdrop("image", path=path)
        if source == "generated":
            text = self.background_text_edit.text().strip()
            if not text:
                raise _InputError("error_background_no_text")
            return Backdrop("generated", text=text)
        return Backdrop(source, first=first, second=second)

    def on_background_change(self):
        klein = self._klein("background")

        def job(doc, engine, progress):
            backdrop = self._backdrop()
            settings = self._settings
            if backdrop.kind == "generated" and not klein:
                settings = self._edit_settings(doc, backdrop.text)
            return self._ops.background_change(
                doc, self._background_subject(doc), backdrop,
                light=round(self.background_light.value(), 2),
                light_from=self.background_light_combo.currentData(),
                shadow=self.background_shadow_check.isChecked(),
                refine=self.background_refine_check.isChecked(), klein=klein, seed=self._seed(),
                engine=engine, settings=settings, on_progress=progress)
        if klein and self.background_source_combo.currentData() == "generated":
            if self._prepare_first(self.background_text_edit, "_background_text_klein",
                                   self.on_background_change, "background_change",
                                   about="the new background"):
                return
            return self._klein_run("background_change", job)
        self._run("background_change", job)

    def _build_light_tab(self, page, layout):
        """Light Lab: a preset by family fills the key light's controls; light layers (no AI,
        editable), FLUX.2 Klein's relight or IC-Light's (SD 1.5), both with the photo's detail
        kept; the whole picture, the subject, the background or the selection."""
        from ..workbench import light as lt
        form = QFormLayout()
        self.light_engine_combo = QComboBox(page)
        self.light_engine_combo.setObjectName("light_engine")
        for engine in ("layers", "klein", "iclight"):
            self.light_engine_combo.addItem(self._t("light_engine." + engine), engine)
        self.light_engine_combo.setToolTip(self._t("light_engine_tooltip"))
        form.addRow(self._t("light_engine"), self.light_engine_combo)
        self.light_keep_background_check = QCheckBox(self._t("light_keep_background"), page)
        self.light_keep_background_check.setToolTip(self._t("light_keep_background_tooltip"))
        self.light_keep_background_check.setEnabled(False)
        form.addRow("", self.light_keep_background_check)
        self.light_engine_combo.currentIndexChanged.connect(lambda _: self._light_engine_changed())
        self.light_family_combo = QComboBox(page)
        self.light_family_combo.setObjectName("light_family")
        self.light_preset_combo = QComboBox(page)
        self.light_preset_combo.setObjectName("light_preset")
        form.addRow(self._t("light_family"), self.light_family_combo)
        form.addRow(self._t("light_preset"), self.light_preset_combo)
        self.light_direction_combo = QComboBox(page)
        for direction in lt.DIRECTIONS:
            self.light_direction_combo.addItem(self._t("light_dir." + direction), direction)
        form.addRow(self._t("light_direction"), self.light_direction_combo)

        def spin(key, low, high, suffix, step=1):
            box = QSpinBox(page)
            box.setObjectName(key)
            box.setRange(low, high)
            box.setSingleStep(step)
            box.setSuffix(suffix)
            form.addRow(self._t(key), box)
            return box
        self.light_elevation = spin("light_elevation", 0, 90, " °")
        self.light_intensity = spin("light_intensity", 0, 100, " %")
        self.light_hardness = spin("light_hardness", 0, 100, " %")
        self.light_kelvin = spin("light_kelvin", lt.KELVIN_RANGE[0], lt.KELVIN_RANGE[1], " K", 100)
        self.light_gel_check = QCheckBox(self._t("light_gel"), page)
        self.light_gel_colour = QColor(255, 170, 60)
        self.light_gel_button = self._button("light_gel_colour", self.on_light_gel,
                                             name="light_gel_colour")
        form.addRow(self.light_gel_check, self.light_gel_button)
        self.light_ambient = spin("light_ambient", 0, 100, " %")
        self.light_shadow = spin("light_shadow", 0, 100, " %")
        self.light_fill_check = QCheckBox(self._t("light_fill"), page)
        self.light_rim_check = QCheckBox(self._t("light_rim"), page)
        form.addRow("", self.light_fill_check)
        form.addRow("", self.light_rim_check)
        self.light_region_combo = QComboBox(page)
        self.light_region_combo.setObjectName("light_region")
        for region in lt.REGIONS:
            self.light_region_combo.addItem(self._t("light_region." + region), region)
        form.addRow(self._t("light_region"), self.light_region_combo)
        self.light_depth_check = QCheckBox(self._t("light_depth"), page)
        self.light_depth_check.setChecked(True)
        self.light_depth_check.setToolTip(self._t("light_depth_tooltip"))
        form.addRow("", self.light_depth_check)
        self.light_words_edit = QLineEdit(page)
        self.light_words_edit.setPlaceholderText(self._t("light_words_placeholder"))
        self.light_gel_check.toggled.connect(lambda on: self.light_kelvin.setEnabled(not on))
        form.addRow(self._t("light_words"), self.light_words_edit)
        layout.addLayout(form)
        self.light_run_button = self._primary(self._button("light_run", self.on_light))
        layout.addWidget(self.light_run_button)
        self.light_compare_button = self._button("light_compare", self.on_light_compare)
        layout.addWidget(self.light_compare_button)
        self.light_save_name = QLineEdit(page)
        self.light_save_name.setPlaceholderText(self._t("light_save_placeholder"))
        self.light_save_button = self._button("light_save", self.on_light_save)
        layout.addLayout(self._field_row(page, self.light_save_name, self.light_save_button))
        self._light_last = None
        self._light_base = lt.preset("time", "golden_hour")
        self._light_user = lt.load_user_presets(self._light_presets_path())
        self.light_family_combo.currentIndexChanged.connect(lambda _i: self._light_family_changed())
        self.light_preset_combo.currentIndexChanged.connect(lambda _i: self._light_preset_changed())
        self._fill_light_families()
        self._paint_light_gel()
        self._light_engine_changed()

    def _light_presets_path(self):
        return str(settings_file.path(self._config_path).with_name("light_presets.json"))

    def _fill_light_families(self, family=None):
        from ..workbench import light as lt
        self.light_family_combo.blockSignals(True)
        self.light_family_combo.clear()
        if self._light_user:
            self.light_family_combo.addItem(self._t("light_family.user"), "user")
        for key in lt.PRESETS:
            self.light_family_combo.addItem(self._t("light_family." + key), key)
        index = self.light_family_combo.findData(family or "time")
        self.light_family_combo.setCurrentIndex(max(0, index))
        self.light_family_combo.blockSignals(False)
        self._light_family_changed()

    def _light_family_changed(self, name=None):
        from ..workbench import light as lt
        family = self.light_family_combo.currentData()
        self.light_preset_combo.blockSignals(True)
        self.light_preset_combo.clear()
        if family == "user":
            for key in self._light_user:
                self.light_preset_combo.addItem(key, key)
        else:
            for key in lt.PRESETS.get(family, {}):
                self.light_preset_combo.addItem(self._t(f"light_preset.{family}.{key}"), key)
        if name is not None:
            self.light_preset_combo.setCurrentIndex(max(0, self.light_preset_combo.findData(name)))
        self.light_preset_combo.blockSignals(False)
        self._light_preset_changed()

    def _light_engine_changed(self):
        """Each engine's own controls: keep background for IC-Light, words for the AI relights
        (Klein, IC-Light), the depth for the light layers."""
        kind = self.light_engine_combo.currentData()
        self.light_keep_background_check.setEnabled(kind == "iclight")
        self.light_words_edit.setEnabled(kind in ("klein", "iclight"))
        self.light_depth_check.setEnabled(kind == "layers")

    def _light_preset_changed(self):
        """The chosen preset fills the controls (its key light, ambient, shadow, fill and rim)."""
        from ..workbench import light as lt
        family, name = self.light_family_combo.currentData(), self.light_preset_combo.currentData()
        if name is None:
            return
        setup = self._light_user[name] if family == "user" else lt.preset(family, name)
        self._light_base = setup
        key = setup.key()
        self.light_direction_combo.setCurrentIndex(self.light_direction_combo.findData(key.direction))
        self.light_elevation.setValue(key.elevation)
        self.light_intensity.setValue(round(100 * key.intensity))
        self.light_hardness.setValue(round(100 * key.hardness))
        self.light_kelvin.setValue(key.kelvin)
        self.light_gel_check.setChecked(key.colour is not None)
        if key.colour is not None:
            self.light_gel_colour = QColor(*key.colour)
            self._paint_light_gel()
        self.light_ambient.setValue(round(100 * setup.ambient))
        self.light_shadow.setValue(round(100 * setup.shadow))
        roles = {light.role for light in setup.lights}
        self.light_fill_check.setChecked("fill" in roles)
        self.light_rim_check.setChecked("rim" in roles)

    def _paint_light_gel(self):
        colour = self.light_gel_colour
        text = "#000000" if colour.lightness() > 128 else "#ffffff"
        self.light_gel_button.setStyleSheet(f"background-color: {colour.name()}; color: {text};")
        self.light_gel_button.setText(colour.name())

    def on_light_gel(self):
        colour = QColorDialog.getColor(self.light_gel_colour, self, self._t("light_gel"))
        if colour.isValid():
            self.light_gel_colour = colour
            self.light_gel_check.setChecked(True)
            self._paint_light_gel()

    _OPPOSITE = {"left": "right", "right": "left", "top": "bottom", "bottom": "top",
                 "top_left": "bottom_right", "top_right": "bottom_left",
                 "bottom_left": "top_right", "bottom_right": "top_left", "front": "front",
                 "back": "front"}

    def light_setup(self):
        """The setup the controls describe: the preset with its key light, ambient and shadow
        changed, and its fill and rim kept, added or left out as checked."""
        from dataclasses import replace as _replace
        from ..workbench import light as lt
        colour = (tuple(self.light_gel_colour.getRgb()[:3]) if self.light_gel_check.isChecked()
                  else None)
        direction = self.light_direction_combo.currentData()
        kelvin = self.light_kelvin.value()
        setup = lt.with_key(self._light_base, direction=direction,
                            elevation=self.light_elevation.value(),
                            intensity=self.light_intensity.value() / 100,
                            hardness=self.light_hardness.value() / 100, kelvin=kelvin,
                            colour=colour)
        key = setup.key()
        lights = [key]
        wanted = {"fill": self.light_fill_check.isChecked(), "rim": self.light_rim_check.isChecked()}
        defaults = {"fill": lt.Light("fill", self._OPPOSITE[direction], 20, 0.3, 0.1, kelvin),
                    "rim": lt.Light("rim", "back", 20, 0.6, 0.5, kelvin)}
        for role in ("fill", "rim"):
            if wanted[role]:
                lights.append(next((light for light in setup.lights
                                    if light.role == role and light is not key), defaults[role]))
        setup = _replace(setup, lights=tuple(lights[:lt.MAX_LIGHTS]),
                         ambient=self.light_ambient.value() / 100,
                         shadow=self.light_shadow.value() / 100)
        return lt.fitted_mood(self._light_base, setup)  # a contradicted mood is not said

    def _light_region(self, doc):
        region = self.light_region_combo.currentData()
        if region == "whole":
            return region, None
        if region == "selection":
            mask = self._selected_region(doc)
            if mask is None:
                raise _InputError("error_light_no_selection")
            return region, mask
        if self._subject_mask is None:
            raise _InputError("error_light_no_subject")
        return region, self._subject_mask

    def on_light(self):
        """Light the picture with the controls' setup: light layers, Klein's or IC-Light's
        relight."""
        self._clear_error()
        setup = self.light_setup()
        engine_kind = self.light_engine_combo.currentData()
        words = self.light_words_edit.text().strip()
        use_depth = self.light_depth_check.isChecked()

        def done(result):
            self._light_last = result.layer
            lines = payload.result_lines(result.layer.name(), result.recipe_path, result.warnings,
                                         self.lang)
            self.result_label.setText("\n".join(lines + [self._t("light_done")]))

        if engine_kind in ("klein", "iclight") and self._prepare_first(
                self.light_words_edit, "_light_words_text", self.on_light,
                "relight" if engine_kind == "klein" else "relight_iclight",
                about="the light of the photo"):
            return
        if engine_kind == "klein":
            def job(doc, engine, progress):
                region, mask = self._light_region(doc)
                return self._ops.relight(doc, setup, words, region=region, mask=mask,
                                         seed=self._seed(), engine=engine, settings=self._settings,
                                         on_progress=progress)
            return self._klein_run("relight", job, done=done)
        if engine_kind == "iclight":
            keep = self.light_keep_background_check.isChecked()

            def job(doc, engine, progress):
                region, mask = self._light_region(doc)
                return self._ops.iclight_relight(doc, setup, words, region=region, mask=mask,
                                                 keep_background=keep, seed=self._seed(),
                                                 engine=engine, settings=self._settings,
                                                 on_progress=progress)
            return self._run("relight_iclight", job, done=done)

        def job(doc, engine, progress):
            region, mask = self._light_region(doc)
            depth = (self._ops.light_depth(doc, engine=engine, settings=self._settings)
                     if use_depth else None)
            return self._ops.light_layers(doc, setup, region=region, mask=mask, depth=depth,
                                          settings=self._settings)
        self._run("light_layers", job, done=done)

    def on_light_compare(self):
        """Before / after: the last light group turned off and on."""
        try:
            layer = self._light_last
            if layer is None:
                raise RuntimeError
            layer.setVisible(not layer.visible())
        except Exception:  # noqa: BLE001 - deleted, or none yet
            self._light_last = None
            return self._show_error(self._t("error_light_no_result"))
        try:
            self._document().refreshProjection()
        except Exception:  # noqa: BLE001 - no document in front: nothing to redraw
            pass
        self.result_label.setText(self._t("light_after" if layer.visible() else "light_before"))

    def on_light_save(self):
        from ..workbench import light as lt
        name = self.light_save_name.text().strip()
        if not name:
            return self._show_error(self._t("error_light_no_name"))
        try:
            name = lt.save_user_preset(self._light_presets_path(), name, self.light_setup())
        except OSError:
            return self._show_error(self._t("error_light_not_saved"))
        self._light_user = lt.load_user_presets(self._light_presets_path())
        self._fill_light_families("user")
        self._light_family_changed(name)
        self.light_save_name.clear()
        self.result_label.setText(self._t("light_saved").format(name=name))

    def _build_look_tab(self, kind, page, layout):
        """Wardrobe, Hair or Expression: FLUX.2 Klein changes the clothes, the hair or the face of
        the person (the active selection, else what SAM 3 finds) to a look from the catalogue
        and/or the user's words; with variants, each one is a layer to compare."""
        from ..catalog import looks as cat
        from ..operations.looks import MAX_VARIANTS, ROOM
        w = SimpleNamespace()
        form = QFormLayout()
        w.garment = None
        if kind == "wardrobe":
            w.garment = QComboBox(page)
            w.garment.setObjectName("look_garment")
            for garment in cat.GARMENTS:
                w.garment.addItem(self._t("garment." + garment), garment)
            form.addRow(self._t("look_garment"), w.garment)
        table = {"wardrobe": cat.OUTFITS, "hair": cat.HAIRSTYLES, "expression": cat.EMOTIONS}[kind]
        w.choice = self._look_combo(page, table, "look_choice_" + kind,
                                    HAIR_FOLDER if kind == "hair" else None)
        w.preview = None
        if kind == "hair":
            w.preview = QLabel(page)
            w.preview.setObjectName("look_hair_preview")
            w.preview.setFixedSize(HAIR_PREVIEW, HAIR_PREVIEW)
            w.preview.setToolTip(self._t("look_hair_preview_tooltip"))
            w.choice.currentIndexChanged.connect(lambda *_: self._show_hair_preview())
            column = QVBoxLayout()
            column.addWidget(w.choice)
            column.addWidget(w.preview)
            form.addRow(self._t("look_choice_" + kind), column)
        else:
            form.addRow(self._t("look_choice_" + kind), w.choice)
        w.action = None
        if kind == "expression":  # what the eyes or the mouth do, among those the emotion allows
            w.action = self._look_combo(page, cat.FACE_ACTIONS, "look_action")
            w.action.setToolTip(self._t("look_action_tooltip"))
            form.addRow(self._t("look_action"), w.action)
            w.choice.currentIndexChanged.connect(lambda *_: self._expression_changed())
        w.colour = None
        if kind == "hair":
            w.colour = self._look_combo(page, cat.HAIR_COLOURS, "look_hair_colour")
            form.addRow(self._t("look_hair_colour"), w.colour)
        w.details = QLineEdit(page)
        w.details.setObjectName("look_details_" + kind)
        w.details.setPlaceholderText(self._t("look_details_placeholder_" + kind))
        form.addRow(self._t("look_details"), w.details)
        w.photo = w.browse = None
        if kind == "wardrobe":
            w.photo = QLineEdit(page)
            w.photo.setPlaceholderText(self._t("look_photo_placeholder"))
            w.browse = self._button("choose_image", self.on_look_browse, name="look_browse")
            form.addRow(self._t("look_photo"), self._field_row(page, w.photo, w.browse))
        w.intensity = w.intensity_label = None
        if kind == "expression":
            w.intensity = QSlider(Qt.Horizontal, page)
            w.intensity.setObjectName("look_intensity")
            w.intensity.setRange(1, 5)
            w.intensity.setPageStep(1)
            w.intensity.setTickPosition(QSlider.TicksBelow)
            w.intensity.setValue(3)
            w.intensity.setToolTip(self._t("look_intensity_tooltip"))
            w.intensity_label = QLabel(self._t("look_intensity.3"), page)
            w.intensity_label.setMinimumWidth(90)
            w.intensity.valueChanged.connect(
                lambda value: w.intensity_label.setText(self._t(f"look_intensity.{value}")))
            row = QHBoxLayout()
            row.addWidget(w.intensity, 1)
            row.addWidget(w.intensity_label)
            form.addRow(self._t("look_intensity"), row)
        w.room = None
        if ROOM[kind]:
            w.room = QSpinBox(page)
            w.room.setRange(0, 50)
            w.room.setSuffix(" %")
            w.room.setValue(round(100 * ROOM[kind]))
            w.room.setToolTip(self._t("look_room_tooltip"))
            form.addRow(self._t("look_room"), w.room)
        w.variants = QSpinBox(page)
        w.variants.setRange(1, MAX_VARIANTS)
        w.variants.setToolTip(self._t("look_variants_tooltip"))
        form.addRow(self._t("look_variants"), w.variants)
        w.who = self._button("look_who_mark", lambda _c=False: self.on_mark("who"),
                             name=f"look_who_{kind}")
        w.who.setToolTip(self._t("look_who_tooltip"))
        w.who_clear = self._button("clear_mark", lambda _c=False: self.on_clear_mark("who"),
                                   name=f"look_who_clear_{kind}")
        who_row = QHBoxLayout()
        who_row.addWidget(w.who)
        who_row.addWidget(w.who_clear)
        form.addRow(self._t("look_who"), who_row)
        region = QLabel(self._t("look_region_hint_" + kind), page)
        region.setWordWrap(True)
        form.addRow("", region)
        layout.addLayout(form)
        w.run_button = self._primary(self._button("look_run_" + kind,
                                                  lambda _checked=False: self.on_look(kind),
                                                  name="look_run_" + kind))
        layout.addWidget(w.run_button)
        if not hasattr(self, "look_widgets"):
            self.look_widgets = {}
        self.look_widgets[kind] = w
        if kind == "expression":
            self._expression_changed()  # no emotion yet: no strength
        if kind == "hair":  # a colour that needs length is not offered with a short cut
            w.choice.currentIndexChanged.connect(lambda *_: self._hair_changed())
        if kind == "wardrobe":  # the looks follow the garment; a garment photo replaces them
            w.garment.currentIndexChanged.connect(lambda *_: self._wardrobe_changed())
            w.photo.textChanged.connect(lambda *_: self._wardrobe_changed())
        if kind == "hair":
            self._show_hair_preview()

    def _look_combo(self, page, table, name, folder=None):
        """A catalogue's choices; with `folder`, each shows its thumbnail (assets/<folder>)."""
        combo = QComboBox(page)
        combo.setObjectName(name)
        combo.addItem(self._t("look_none"), None)
        if folder:
            combo.setIconSize(QSize(HAIR_ICON, HAIR_ICON))
        for key in table:
            path = ASSETS / folder / f"{key}.jpg" if folder else None
            if path is not None and path.is_file():
                combo.addItem(QIcon(str(path)), self._t("look." + key), key)
            else:
                combo.addItem(self._t("look." + key), key)
        return combo

    def _hair_changed(self):
        """The colours the chosen hairstyle can show, the current one kept when it still fits."""
        from ..catalog import looks as cat
        w = self.look_widgets["hair"]
        allowed = cat.hair_colours(w.choice.currentData())
        current = w.colour.currentData()
        w.colour.blockSignals(True)
        w.colour.clear()
        w.colour.addItem(self._t("look_none"), None)
        for key in allowed:
            w.colour.addItem(self._t("look." + key), key)
        w.colour.setCurrentIndex(max(0, w.colour.findData(current)) if current in allowed else 0)
        w.colour.blockSignals(False)

    def _wardrobe_changed(self):
        """The looks the chosen garment offers (the outfits for all the clothes), the current one
        kept when still offered; off while a garment photo is given."""
        from ..catalog import looks as cat
        w = self.look_widgets["wardrobe"]
        choices = cat.wardrobe_choices(w.garment.currentData())
        if [w.choice.itemData(i) for i in range(1, w.choice.count())] != list(choices):
            current = w.choice.currentData()
            w.choice.blockSignals(True)
            w.choice.clear()
            w.choice.addItem(self._t("look_none"), None)
            for key in choices:
                w.choice.addItem(self._t("look." + key), key)
            w.choice.setCurrentIndex(max(0, w.choice.findData(current)) if current in choices
                                     else 0)
            w.choice.blockSignals(False)
        w.choice.setEnabled(not w.photo.text().strip())

    def _expression_changed(self):
        """The eye and mouth actions the chosen emotion allows (the current one kept when it
        still fits); the strength is the emotion's, so it is off without one."""
        from ..catalog import looks as cat
        w = self.look_widgets["expression"]
        emotion = w.choice.currentData()
        current = w.action.currentData()
        allowed = cat.face_actions(emotion)
        w.action.blockSignals(True)
        w.action.clear()
        w.action.addItem(self._t("look_none"), None)
        for key in allowed:
            w.action.addItem(self._t("look." + key), key)
        w.action.setCurrentIndex(max(0, w.action.findData(current)) if current in allowed else 0)
        w.action.blockSignals(False)
        w.intensity.setEnabled(emotion is not None)
        w.intensity_label.setEnabled(emotion is not None)

    def _show_hair_preview(self):
        """The chosen hairstyle's thumbnail beside the list; empty for none."""
        w = self.look_widgets["hair"]
        key = w.choice.currentData()
        path = ASSETS / HAIR_FOLDER / f"{key}.jpg" if key else None
        if path is None or not path.is_file():
            w.preview.clear()
            w.preview.setText(self._t("look_hair_no_preview"))
            return
        image = QImage(str(path)).scaled(HAIR_PREVIEW, HAIR_PREVIEW, Qt.KeepAspectRatio,
                                         Qt.SmoothTransformation)
        w.preview.setPixmap(QPixmap.fromImage(image))

    def _build_humanize_tab(self, page, layout):
        """Humanize an animal or an object: FLUX.2 Klein adds each ticked human trait at the
        strength of its own slider (workbench.humanize), keeping the animal's traits."""
        from ..operations.looks import MAX_VARIANTS, ROOM
        from ..workbench import humanize as hz
        w = SimpleNamespace()
        form = QFormLayout()
        w.subject = QLineEdit(page)
        w.subject.setObjectName("humanize_subject")
        w.subject.setPlaceholderText(self._t("humanize_subject_placeholder"))
        w.subject.textEdited.connect(lambda *_: setattr(self, "_humanize_from_model", False))
        form.addRow(self._t("humanize_subject"), w.subject)
        w.kind = QComboBox(page)
        w.kind.setObjectName("humanize_kind")
        for kind in hz.KINDS:
            w.kind.addItem(self._t("humanize_kind." + kind), kind)
        form.addRow(self._t("humanize_kind"), w.kind)
        w.aspects, w.strengths, w.strength_labels = {}, {}, {}
        grid = QGridLayout()
        for row, aspect in enumerate(hz.ASPECTS):  # each trait: its box and its own strength
            box = QCheckBox(self._t("humanize_aspect." + aspect), page)
            box.setChecked(aspect in hz.DEFAULT_ASPECTS)
            box.toggled.connect(lambda *_: self._humanize_changed())
            slider = QSlider(Qt.Horizontal, page)
            slider.setObjectName("humanize_strength_" + aspect)
            slider.setRange(1, 100)
            slider.setSingleStep(5)
            slider.setPageStep(25)
            slider.setTickInterval(25)
            slider.setTickPosition(QSlider.TicksBelow)
            slider.setValue(50)
            slider.setToolTip(self._t("humanize_percent_tooltip"))
            slider.valueChanged.connect(lambda *_: self._humanize_changed())
            value = QLabel(page)
            value.setMinimumWidth(self.fontMetrics().horizontalAdvance("100 %") + 4)
            grid.addWidget(box, row, 0)
            grid.addWidget(slider, row, 1)
            grid.addWidget(value, row, 2)
            w.aspects[aspect], w.strengths[aspect], w.strength_labels[aspect] = box, slider, value
        grid.setColumnStretch(1, 1)
        form.addRow(self._t("humanize_aspects"), grid)
        w.summary = QLabel(page)
        w.summary.setWordWrap(True)
        form.addRow("", w.summary)
        w.keep = {}
        keep_row = QHBoxLayout()
        for trait in hz.TRAITS:
            box = QCheckBox(self._t("humanize_trait." + trait), page)
            box.setChecked(True)
            keep_row.addWidget(box)
            w.keep[trait] = box
        keep_row.addStretch(1)
        form.addRow(self._t("humanize_keep"), keep_row)
        w.room = QSpinBox(page)
        w.room.setRange(0, 60)
        w.room.setSuffix(" %")
        w.room.setValue(round(100 * ROOM["humanize"]))
        w.room.setToolTip(self._t("humanize_room_tooltip"))
        form.addRow(self._t("look_room"), w.room)
        w.variants = QSpinBox(page)
        w.variants.setRange(1, MAX_VARIANTS)
        w.variants.setToolTip(self._t("look_variants_tooltip"))
        form.addRow(self._t("look_variants"), w.variants)
        w.who = self._button("humanize_who_mark", lambda _c=False: self.on_mark("who"),
                             name="humanize_who")
        w.who.setToolTip(self._t("humanize_who_tooltip"))
        w.who_clear = self._button("clear_mark", lambda _c=False: self.on_clear_mark("who"),
                                   name="humanize_who_clear")
        who_row = QHBoxLayout()
        who_row.addWidget(w.who)
        who_row.addWidget(w.who_clear)
        form.addRow(self._t("humanize_who"), who_row)
        hint = QLabel(self._t("humanize_hint"), page)
        hint.setWordWrap(True)
        form.addRow("", hint)
        layout.addLayout(form)
        w.run_button = self._primary(self._button("humanize_run", lambda _c=False: self.on_humanize(),
                                                  name="humanize_run"))
        layout.addWidget(w.run_button)
        self.humanize_widgets = w
        w.kind.currentIndexChanged.connect(lambda *_: self._humanize_changed())
        self._humanize_changed()

    def _humanize_enabled(self):
        w = self.humanize_widgets
        return tuple(a for a, box in w.aspects.items() if box.isChecked() and box.isEnabled())

    def _humanize_strengths(self):
        """{trait: strength} of the ticked traits, each from its own slider."""
        w = self.humanize_widgets
        return {aspect: w.strengths[aspect].value() for aspect in self._humanize_enabled()}

    def _humanize_changed(self):
        """Skin, legs and the traits to keep are for animals; a trait's slider works while it is
        ticked; the line under them says each trait's strength and step."""
        from ..workbench import humanize as hz
        w = self.humanize_widgets
        kind = w.kind.currentData()
        w.aspects["skin"].setEnabled(kind == "animal")
        w.aspects["legs"].setEnabled(kind == "animal")
        for box in w.keep.values():
            box.setEnabled(kind == "animal")
        for aspect, slider in w.strengths.items():
            on = w.aspects[aspect].isChecked() and w.aspects[aspect].isEnabled()
            slider.setEnabled(on)
            w.strength_labels[aspect].setText(f"{slider.value()} %" if on else "")
        changes = self._humanize_strengths()
        if not changes:
            w.summary.setText(self._t("humanize_nothing"))
            return
        w.summary.setText(self._t("humanize_summary").format(changes=", ".join(
            self._t("humanize_trait", trait=self._t("humanize_aspect." + aspect), percent=value,
                    level=self._t("humanize_level." + hz.LEVELS[hz.level(value) - 1]).lower())
            for aspect, value in changes.items())))

    def on_humanize(self, medium=...):
        """Run Humanize on the selection, else on what SAM 3 finds for the subject's word. With
        the local model on, the picture's style (`medium`) is detected first."""
        from ..operations.looks import SHAPE_CHANGED
        from ..workbench import humanize as hz
        self._clear_error()
        w = self.humanize_widgets
        subject = " ".join(w.subject.text().split())
        if not subject:
            if self.llm_toggle.isChecked():
                return self._name_humanize_subject()
            return self._show_error(self._t("error_humanize_subject"))
        kind, strength = w.kind.currentData(), self._humanize_strengths()
        enabled = tuple(strength)
        if not hz.chosen(kind, enabled):
            return self._show_error(self._t("humanize_nothing"))
        if self._prepare_first(w.subject, "_humanize_subject_concept", self.on_humanize,
                               "humanize", kind="concept"):
            return
        if medium is ...:
            if self.llm_toggle.isChecked():
                return self._detect_medium()
            medium = None
        keep = tuple(t for t, box in w.keep.items() if box.isChecked())
        variants, room = w.variants.value(), w.room.value() / 100
        from_model, self._humanize_from_model = self._humanize_from_model, False
        launched_on = self._krita().activeDocument()

        def job(doc, engine, progress):
            return self._ops.look_humanize(doc, subject, kind=kind, strength=strength,
                                           enabled=enabled, keep=keep, medium=medium,
                                           region=self._selected_region(doc), room=room,
                                           variants=variants, seed=self._seed(), engine=engine,
                                           settings=self._settings, on_progress=progress)

        def done(result):
            lines = payload.result_lines(result.layer.name(), result.recipe_path, result.warnings,
                                         self.lang)
            if SHAPE_CHANGED in result.warnings:
                lines.append(self._t("humanize_shape_changed"))
            if self.llm_toggle.isChecked():
                lines.append(self._t("humanize_medium_unknown") if medium is None else
                             self._t("humanize_medium", medium=medium.words or
                                     self._t("humanize_medium_photo")))
            lines.append(self._t("look_variants_done") if variants > 1 else self._t("look_done"))
            if from_model:  # the next stroke starts from zero: the model looks at it again
                self._forget_humanize_strokes(launched_on)
                lines.append(self._t("humanize_marks_used", text=subject))
            self.result_label.setText("\n".join(lines))
        self._klein_run("humanize", job, done=done)

    def _forget_humanize_strokes(self, doc):
        """The word the vision model wrote and the "who" strokes it read on `doc` are used once;
        when another image came in front meanwhile, its own field and strokes are left alone."""
        if doc is None:
            return
        try:
            self._ops.clear_mark(doc, "who")
        except _InputError:
            pass
        if doc != self._krita().activeDocument():  # the word waits in that image's stored texts
            field = self.humanize_widgets.subject
            for stored_doc, texts in self._doc_texts:
                if stored_doc == doc:
                    texts.pop(field, None)
            return
        self.humanize_widgets.subject.clear()
        self._picking.pop(("mark:who", "who"), None)
        self._forget_mark_pieces("who")
        self._update_area()

    def _detect_medium(self):
        """The local vision model says whether the picture is a photo and its technique; Humanize
        then runs with it (or without it, said in the result, when the model fails)."""
        from ..workbench.humanize import Medium
        if self._job is not None:
            return
        try:
            png = self._ops.canvas_png(self._document())
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        detector = self._medium_detector
        if detector is None:
            from ..vision.analyze import picture_medium as detector
        client = self._llm_client() if callable(self._llm_client) else self._llm_client
        self._set_preparing(True, "prepare.medium", "humanize")

        def detected(found, error):
            self._set_preparing(False)
            self.on_humanize(medium=None if error is not None or found is None
                             else Medium(bool(found[0]), str(found[1] or "")))
        start_async(lambda: detector(png, client), self._guarded(detected))

    def _name_humanize_subject(self):
        """The word left empty: the local vision model names what each of the "who" mark's
        strokes (or the selection) points at, into the field where the user can correct it;
        Humanize then runs with that word. Different kinds are refused: Klein turns one kind."""
        if self._job is not None:
            return
        try:
            doc = self._document()
            pictures = self._ops.look_subject_pngs(doc, selection=doc.selection())
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        if not pictures:
            return self._show_error(self._t("error_humanize_subject"))
        namer = self._subject_namer
        if namer is None:
            from ..vision.analyze import name_pointed as namer
        client = self._llm_client() if callable(self._llm_client) else self._llm_client
        self._set_preparing(True, "prepare.describe_marked", "humanize")
        start_async(lambda: [namer(png, client, pointer) for png, pointer in pictures],
                    self._guarded(self._humanize_named))

    def _humanize_named(self, names, error):
        from ..workbench import humanize as hz
        self._set_preparing(False)
        names = [" ".join(str(n).split()) for n in (names or []) if str(n).strip()] \
            if error is None else []
        if not names:
            return self._show_error(self._t("error_humanize_name_failed"))
        subject = hz.shared_subject(names)
        if subject is None:
            kinds = list(dict.fromkeys(n.lower().split()[-1] for n in names))
            return self._show_error(self._t("error_humanize_kinds", names=", ".join(kinds)))
        self.humanize_widgets.subject.setText(subject)
        self._humanize_from_model = True
        self.result_label.setText(self._t("marked_described", text=subject))
        self.on_humanize()

    def on_look_browse(self):
        field = self.look_widgets["wardrobe"].photo
        path, _ = QFileDialog.getOpenFileName(self, self._t("choose_image"), field.text().strip(),
                                              payload.IMAGE_FILTER)
        if path:
            field.setText(path)

    def _look_words(self, kind):
        """The catalogue phrases chosen and the user's words, joined; "" when nothing."""
        from ..catalog import looks as cat
        w = self.look_widgets[kind]
        table = {"wardrobe": cat.wardrobe_choices(w.garment.currentData()) if w.garment else {},
                 "hair": cat.HAIRSTYLES, "expression": cat.EMOTIONS}[kind]
        photo = w.photo is not None and w.photo.text().strip()
        choice = None if photo else w.choice.currentData()  # a garment photo replaces the looks
        parts = [table[choice]] if choice else []
        if w.colour is not None and w.colour.currentData():
            if not parts:
                parts.append("the same hairstyle")
            parts.append(cat.HAIR_COLOURS[w.colour.currentData()])
        details = " ".join(w.details.text().split()).strip(" ,.")
        if details:
            parts.append(details)
        return ", ".join(parts)

    def _selected_region(self, doc):
        """The active selection as a document-sized Grayscale8 mask, else None."""
        selection = doc.selection()
        if selection is None or selection.width() <= 0 or selection.height() <= 0:
            return None
        width, height = doc.width(), doc.height()
        data = bytes(selection.pixelData(0, 0, width, height))
        return QImage(data, width, height, width, QImage.Format_Grayscale8).copy()

    def on_look(self, kind):
        """Run Wardrobe, Hair or Expression on the person in front."""
        from ..catalog import looks as cat
        self._clear_error()
        w = self.look_widgets[kind]
        extra = None
        if kind == "expression":
            try:
                words, extra = cat.expression_words(w.choice.currentData(), w.action.currentData(),
                                                    w.details.text())
            except ValueError:
                return self._show_error(self._t("error_look_empty"))
        else:
            words = self._look_words(kind)
        photo = w.photo.text().strip() if w.photo is not None else ""
        if not words and not extra and not photo:
            return self._show_error(self._t("error_look_empty"))
        if kind == "wardrobe" and cat.reduces_clothing(words):
            return self._show_error(self._t("error_wardrobe_reduces"))
        about = {"wardrobe": f"the new {w.garment.currentData()}" if w.garment else "",
                 "hair": "the new hairstyle", "expression": "the new facial expression"}[kind]
        if self._prepare_first(w.details, f"_look_{kind}_details", lambda: self.on_look(kind),
                               "look_" + kind, about=about):
            return
        variants = w.variants.value()

        def job(doc, engine, progress):
            common = dict(region=self._selected_region(doc), variants=variants, seed=self._seed(),
                          engine=engine, settings=self._settings, on_progress=progress)
            if w.room is not None:
                common["room"] = w.room.value() / 100
            if w.intensity is not None:
                common["intensity"] = w.intensity.value()
            if extra is not None:
                common["extra"] = extra
            if kind == "wardrobe":
                return self._ops.look_wardrobe(doc, words, garment=w.garment.currentData(),
                                               reference=photo or None, **common)
            return getattr(self._ops, "look_" + kind)(doc, words, **common)

        def done(result):
            lines = payload.result_lines(result.layer.name(), result.recipe_path, result.warnings,
                                         self.lang)
            extra = self._t("look_variants_done") if variants > 1 else self._t("look_done")
            self.result_label.setText("\n".join(lines + [extra]))
        self._klein_run("look_" + kind, job, done=done)

    def _build_transfer_tab(self, page, layout):
        """Take an object out of another open image (its selection, or what Find finds there) and
        bring it into the picture in front, on its own layer."""
        form = QFormLayout()
        self.transfer_source_combo = QComboBox(page)
        self.transfer_source_combo.setObjectName("transfer_source")
        self.transfer_refresh_button = self._button("transfer_refresh", self.refresh_transfer_sources)
        form.addRow(self._t("transfer_source"),
                    self._field_row(page, self.transfer_source_combo, self.transfer_refresh_button))
        self.transfer_open_button = self._button("transfer_open", self.on_transfer_open)
        form.addRow("", self.transfer_open_button)
        self.transfer_what_edit = QLineEdit(page)
        self.transfer_what_edit.setPlaceholderText(self._t("transfer_what_placeholder"))
        form.addRow(self._t("transfer_what"), self.transfer_what_edit)
        self.transfer_refine_check = QCheckBox(self._t("transfer_refine"), page)
        self.transfer_refine_check.setToolTip(self._t("background_refine_tooltip"))
        form.addRow("", self.transfer_refine_check)
        layout.addLayout(form)
        self.transfer_button = self._primary(self._button("transfer_bring", self.on_transfer))
        layout.addWidget(self.transfer_button)
        self._transfer_sources = []
        self.refresh_transfer_sources()

    def _photo_text_fields(self):
        """The free text fields that belong to the image in front (what to remove, the prompt,
        the look details...): every line and plain text field but the seed, the save folder and
        the settings, and never the text box inside a number or a list."""
        kept = {self.seed_edit, self.save_folder_edit, self.settings_checkpoint, self.settings_url,
                self.light_save_name}
        fields = [f for f in self.findChildren(QLineEdit)
                  if f not in kept and not isinstance(f.parent(), (QAbstractSpinBox, QComboBox))]
        return fields + self.findChildren(QPlainTextEdit)

    def on_active_document(self):
        """Krita changed the image in front (docker.canvasChanged): the texts typed for the
        previous image are stored with it, and the new one gets its own, empty the first time."""
        try:
            doc = self._krita().activeDocument()
        except Exception:  # noqa: BLE001 - no Krita yet: nothing to switch
            return
        if doc is None or (self._active_doc is not None and doc == self._active_doc):
            return
        fields = self._photo_text_fields()

        def text(field):
            return field.toPlainText() if isinstance(field, QPlainTextEdit) else field.text()
        if self._active_doc is not None:
            stored = {f: text(f) for f in fields if text(f)}
            self._doc_texts = [(d, t) for d, t in self._doc_texts if d != self._active_doc]
            self._doc_texts.append((self._active_doc, stored))
        mine = next((t for d, t in self._doc_texts if d == doc), {}) \
            if self._active_doc is not None else {f: text(f) for f in fields}
        for field in fields:
            value = mine.get(field, "")
            if text(field) != value:
                if isinstance(field, QPlainTextEdit):
                    field.setPlainText(value)
                else:
                    field.setText(value)
        self._active_doc = doc

    def refresh_transfer_sources(self):
        """The open images other than the one in front, by name."""
        try:
            krita = self._krita()
            active = krita.activeDocument()
            documents = [d for d in krita.documents() if d is not None and d != active]
        except Exception:  # noqa: BLE001 - no Krita yet: an empty list
            documents = []
        current = self.transfer_source_combo.currentText()
        self._transfer_sources = documents
        self.transfer_source_combo.clear()
        for doc in documents:
            name = Path(doc.fileName()).name if doc.fileName() else doc.name()
            self.transfer_source_combo.addItem(name or self._t("transfer_unnamed"))
        index = self.transfer_source_combo.findText(current)
        if index >= 0:
            self.transfer_source_combo.setCurrentIndex(index)

    def on_transfer_open(self):
        path, _ = QFileDialog.getOpenFileName(self, self._t("choose_image"), "", payload.IMAGE_FILTER)
        if not path:
            return
        krita = self._krita()
        doc = krita.openDocument(path)
        if doc is None:
            return self._show_error(self._t("error_transfer_open", path=path))
        window = krita.activeWindow()
        if window is not None:
            window.addView(doc)
        self.refresh_transfer_sources()
        name = Path(doc.fileName()).name if doc.fileName() else doc.name()
        self.transfer_source_combo.setCurrentIndex(self.transfer_source_combo.findText(name))
        self.result_label.setText(self._t("transfer_opened", name=name))

    def _transfer_source(self):
        index = self.transfer_source_combo.currentIndex()
        if index < 0 or index >= len(self._transfer_sources):
            raise _InputError("error_transfer_no_source")
        return self._transfer_sources[index]

    @staticmethod
    def _selection_mask(doc):
        """The document's selection as a document-sized Grayscale8 mask, or None."""
        selection = doc.selection()
        if selection is None or selection.width() <= 0 or selection.height() <= 0:
            return None
        width, height = doc.width(), doc.height()
        data = bytes(selection.pixelData(0, 0, width, height))
        return QImage(data, width, height, width, QImage.Format_Grayscale8).copy()

    def on_transfer(self):
        if self._prepare_first(self.transfer_what_edit, "_transfer_what_concept", self.on_transfer,
                               "transfer_bring", kind="concept"):
            return

        def job(doc, engine, progress):
            source = self._transfer_source()
            what = self.transfer_what_edit.text().strip()
            if what:
                found = self._ops.find_subject(source, what, engine=engine,
                                               settings=self._settings, on_progress=progress)
                mask = max(found, key=lambda o: o.bbox[2] * o.bbox[3]).mask if found else None
                if mask is None:
                    raise _InputError("error_transfer_not_found")
            else:
                mask = self._selection_mask(source)
            selection = doc.selection()
            box = None
            if selection is not None and selection.width() > 0 and selection.height() > 0:
                box = (selection.x(), selection.y(), selection.width(), selection.height())
            return self._ops.transfer(source, mask, doc,
                                      refine=self.transfer_refine_check.isChecked(), box=box,
                                      engine=engine, settings=self._settings, on_progress=progress)

        def done(result):
            lines = payload.result_lines(result.layer.name(), result.recipe_path, result.warnings,
                                         self.lang)
            self.result_label.setText("\n".join(lines + [self._t("transfer_done")]))
        self.refresh_transfer_sources()
        self._run("transfer_bring", job, done=done)

    def _build_expand_tab(self, page, layout):
        form = QFormLayout()
        self.expand_edit, self.expand_improve_button = self._modifier_field(
            page, form, "expand", "expand_prompt", "expand_placeholder")
        layout.addLayout(form)
        grid = QGridLayout()
        self.expand_spins = {}
        for i, side in enumerate(EXPAND_SIDES):
            spin = QSpinBox(page)
            spin.setRange(0, MAX_EXPAND)
            spin.setSingleStep(64)
            spin.setSuffix(" px")
            grid.addWidget(QLabel(self._t(side), page), i // 2, (i % 2) * 2)
            grid.addWidget(spin, i // 2, (i % 2) * 2 + 1)
            self.expand_spins[side] = spin
        layout.addLayout(grid)
        self.expand_button = self._primary(self._button("expand", self.on_expand))
        layout.addWidget(self.expand_button)

    def _model_menu(self, page, layout, key):
        """The model combo of a tab: SDXL or FLUX.2 Klein; fixed on SDXL where the tab's function
        exists only there."""
        row = QHBoxLayout()
        row.addWidget(QLabel(self._t("model_menu"), page))
        combo = QComboBox(page)
        combo.setObjectName("model_" + key)
        combo.addItem(self._t("model_sdxl"), "sdxl")
        combo.addItem(self._t("model_klein"), "klein")
        if key in SDXL_ONLY_TABS:
            combo.setEnabled(False)
            combo.setToolTip(self._t("model_sdxl_only"))
        else:
            combo.setToolTip(self._t("model_tooltip"))
            combo.currentIndexChanged.connect(lambda *_: self._model_changed(key))
            combo.currentIndexChanged.connect(lambda *_: self._update_area())
        row.addWidget(combo, 1)
        layout.addLayout(row)
        self.model_menus[key] = combo

    def _klein(self, key):
        """True when this tab's menu has FLUX.2 Klein chosen."""
        combo = self.model_menus.get(key)
        return combo is not None and combo.currentData() == "klein"

    def _model_changed(self, key):
        """Klein leaves the tab's SDXL-only options disabled; SDXL gives them back."""
        klein = self._klein(key)
        for widget in self._sdxl_only.get(key, ()):
            widget.setEnabled(not klein)
        for widget in self._klein_only.get(key, ()):
            widget.setEnabled(klein)
        if key in self._strength_model:
            self._swap_strength(key, klein)
        if key == "techniques":
            # Klein's strength is how much of its full repaint shows, so it can reach 1
            self.technique_strength.setRange(*(KLEIN_STRENGTH_RANGE if klein
                                               else TECHNIQUE_STRENGTH_RANGE))
            self.technique_strength.setToolTip(self._t("technique_strength_klein" if klein
                                                       else "technique_strength_tooltip"))
            if not klein:  # the people option also needs its model installed
                self._update_people_model()
            self._update_estimate()

    def _swap_strength(self, key, klein):
        """Modify's or Integrate's Strength for the model now chosen, keeping the other's value."""
        box = self.modify_strength if key == "modify" else self.integrate_strength
        model = "klein" if klein else "sdxl"
        current = self._strength_model[key]
        if model == current:
            return
        self._strength_values[key][current] = box.value()
        box.setRange(*(KLEIN_STRENGTH_RANGE if klein else MODIFY_STRENGTH_RANGE))
        box.setValue(self._strength_values[key][model])
        box.setToolTip(self._t("klein_strength_tooltip" if klein else
                               "integrate_strength_tooltip" if key == "integrate"
                               else "modify_strength_tooltip"))
        self._strength_model[key] = model

    def _show_klein(self):
        """Klein in the menus only when the server has its files; the missing ones are named."""
        missing = bool(self._klein_missing)
        tooltip = (self._t("model_klein_missing", files=", ".join(self._klein_missing))
                   if missing else self._t("model_tooltip"))
        for key, combo in self.model_menus.items():
            if key in SDXL_ONLY_TABS:
                continue
            item = combo.model().item(1)
            item.setEnabled(not missing)
            item.setToolTip(tooltip)
            if missing and combo.currentData() == "klein":
                combo.setCurrentIndex(0)

    def _described_field(self, operation):
        """(field the name goes into, error when nothing is marked) of a tab that names its mark."""
        if operation == "integrate":
            return self.integrate_what_edit, "error_no_mask_integrate"
        return self.remove_what_edit, "error_no_selection_remove"

    def on_describe_marked(self, then=None, operation="remove"):
        """The local vision model names what this tab's mark (Remove or Integrate) covers, into
        its field (where the user can correct it); `then` runs once it is written."""
        if self._job is not None:
            return
        self._clear_error()
        if not self.llm_toggle.isChecked():
            return self._show_error(self._t("error_describe_needs_model"))
        try:
            doc = self._document()
            missing_key = self._described_field(operation)[1]
            png = self._ops.klein.marked_png(doc, self._mask(doc, missing_key, operation))
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        describer = self._marked_describer
        if describer is None:
            from ..vision.analyze import describe_marked as describer
        client = self._llm_client() if callable(self._llm_client) else self._llm_client
        self._set_preparing(True, "prepare.describe_marked", "describe_marked")
        start_async(lambda: describer(png, client),
                    self._guarded(lambda name, error: self._marked_described(name, error, then,
                                                                             operation)))

    def _marked_described(self, name, error, then, operation="remove"):
        self._set_preparing(False)
        name = (name or "").strip() if error is None else ""
        if not name:
            return self._show_error(self._t("error_describe_marked_failed"))
        self._described_field(operation)[0].setText(name)
        self.result_label.setText(self._t("marked_described", text=name))
        if callable(then):
            then()

    def _klein_refs(self):
        return self.reference_rows()

    def _klein_run(self, job_key, call, done=None):
        """Run a Klein job with the menu's model (its free text was prepared by the caller)."""
        if self._klein_missing:
            return self._show_error(self._t("error_klein_missing"))
        self._run(job_key, call, done=done)

    def _klein_marked(self, kind, job_key, field, empty_key, missing_key):
        """Remove / replace / modify / add with Klein on the mark or selection; Modify without
        one edits the whole visible canvas."""
        self._clear_error()
        text = field.text().strip() if field is not None else ""
        if field is not None and not text:
            return self._show_error(self._t(empty_key))
        if kind != "modify" and not self._has_mask(missing_key, kind):
            return  # Modify without an area edits the whole canvas
        store = {"replace": "_replace_enhanced", "modify": "_modify_enhanced",
                 "add": "_object_enhanced"}.get(kind, "_" + kind) + "_klein"
        about = {"replace": "the new object", "add": "the object to add",
                 "limbs": "how a person's arm, leg or hand should be"}.get(kind, "")
        if self._prepare_first(field, store, lambda: self._klein_marked(
                kind, job_key, field, empty_key, missing_key), job_key, about=about):
            return

        def job(doc, engine, progress):
            if kind == "limbs":
                return self._ops.klein.fix_limbs(doc, self._mask(doc, missing_key, kind), text,
                                                 seed=self._seed(), engine=engine,
                                                 settings=self._settings, on_progress=progress)
            common = dict(references=self._klein_refs(), seed=self._seed(), engine=engine,
                          settings=self._settings, on_progress=progress)
            if kind == "modify":  # how much Klein changes (the keep LoRA, else the opacity)
                common["strength"] = round(self.modify_strength.value(), 2)
            if kind == "modify" and self._ops.mask_selection(doc, "modify") is None:
                return self._ops.klein.edit(doc, text, **common)
            area = self._mask(doc, missing_key, kind)
            if kind == "add":  # Klein used to ignore the Light from menu
                common["light_from"] = self.light_combo.currentData()
                area = self._scaled_area(doc, engine, area, [text])
            return self._ops.klein.edit_marked(doc, area, kind, text, **common)
        self._size_note = ""
        self._klein_run(job_key, job, done=self._show_added if kind == "add" else None)

    def _build_portrait_tab(self, page, layout):
        """Analyze lists the faces (too small ones cannot be picked); picking one finds its parts
        and shows them as coloured masks the user retouches; every slider is a preview until
        Apply to the face (operations.portrait)."""
        self._portrait_faces, self._portrait_parts, self._portrait_mask = [], None, None
        # (tab, mask) -> the mask as it was when Refine edge / Touch to remove started: see _build
        self._portrait_values = {}  # face number -> the sliders, the tone and the lip colour
        self._tone_gains, self._tone_images = {}, {}  # realistic tone: Klein once per tone
        self.portrait_analyze_button = self._button("portrait_analyze", self.on_portrait_analyze)
        self.portrait_analyze_button.setToolTip(self._t("portrait_analyze_tooltip"))
        layout.addWidget(self.portrait_analyze_button)
        self.portrait_list = QListWidget(page)
        self.portrait_list.setMaximumHeight(110)
        self.portrait_list.itemClicked.connect(lambda item: self.on_portrait_pick(item))
        layout.addWidget(self.portrait_list)
        self.portrait_masks_panel = self._masks_panel(
            page, "portrait", [(part, self._t("part." + part), PORTRAIT_MASK_COLOURS[part],
                                face_parts.MASK_COLOURS[part],
                                "portrait_heal_paint" if part == "heal" else "portrait_edit_mask")
                               for part in reversed(face_parts.PARTS)],
            "portrait_masks_tooltip", self.on_portrait_masks, self.on_portrait_compare,
            self.on_portrait_edit)
        self.portrait_masks_panel.add_buttons["heal"].setToolTip(self._t("portrait_heal_tooltip"))
        layout.addWidget(self.portrait_masks_panel)
        self.portrait_masks_button = self.portrait_masks_panel.show_button
        self.portrait_compare_button = self.portrait_masks_panel.compare_button
        self.portrait_touch_button = self._button("portrait_final_touch",
                                                  self.on_portrait_final_touch)
        self.portrait_touch_button.setToolTip(self._t("portrait_final_touch_tooltip"))
        layout.addWidget(self.portrait_touch_button)
        self._portrait_timer = QTimer(self)
        self._portrait_timer.setSingleShot(True)
        self._portrait_timer.setInterval(DEVELOP_DELAY_MS)
        self._portrait_timer.timeout.connect(self.on_portrait_live)
        self.portrait_boxes, self.portrait_sliders = {}, {}
        self.portrait_edit_buttons = self.portrait_masks_panel.add_buttons
        self.portrait_erase_buttons = self.portrait_masks_panel.erase_buttons
        self.portrait_soften_buttons = self.portrait_masks_panel.soften_buttons
        for part in reversed(face_parts.PARTS):  # eyes first, skin last
            box = QGroupBox(self._t("part." + part), page)
            form = QFormLayout(box)
            if part == "heal":
                hint = QLabel(self._t("portrait_heal_hint"), box)
                hint.setWordWrap(True)
                form.addRow(hint)
            for control in face_parts.controls(part):
                slider = QSlider(Qt.Horizontal, box)
                slider.setRange(*face_parts.RANGES[control])
                slider.setValue(0)
                value = QLabel("0", box)
                value.setMinimumWidth(32)
                slider.valueChanged.connect(lambda v, label=value: label.setText(str(v)))
                slider.valueChanged.connect(lambda _v: self._portrait_timer.start())
                row = QHBoxLayout()
                row.addWidget(slider, 1)
                row.addWidget(value)
                form.addRow(self._t("face_control." + control), row)
                self.portrait_sliders[(part, control)] = (slider, value)
            if part == "skin":
                self._build_skin_tone(box, form)
            if part == "lips":
                self._build_lip_colour(box, form)
            if part == "eyes":
                self._build_eye_colour(box, form)
            self.portrait_boxes[part] = box
            layout.addWidget(box)
        row = QHBoxLayout()
        self.portrait_discard_button = self._button("portrait_discard", self.on_portrait_discard)
        self.portrait_discard_button.setToolTip(self._t("portrait_discard_tooltip"))
        self.portrait_apply_button = self._primary(self._button("portrait_apply",
                                                                self.on_portrait_apply))
        self.portrait_apply_button.setToolTip(self._t("portrait_apply_tooltip"))
        row.addWidget(self.portrait_discard_button)
        row.addWidget(self.portrait_apply_button, 1)
        layout.addLayout(row)
        self._portrait_enable(False)

    def _swatches(self, box, colours, tooltip):
        """A None button and one coloured button per (id, (r, g, b)), exclusive."""
        row = QHBoxLayout()
        group = QButtonGroup(box)
        group.setExclusive(True)
        none = QPushButton(self._t("tone_none"), box)
        none.setCheckable(True)
        none.setChecked(True)
        group.addButton(none, 0)
        row.addWidget(none)
        for index, (key, (r, g, b)) in enumerate(colours, 1):
            swatch = QPushButton("", box)
            swatch.setCheckable(True)
            swatch.setFixedSize(20, 20)
            swatch.setToolTip(tooltip(index, key))
            swatch.setStyleSheet(f"QPushButton {{ background: rgb({r},{g},{b}); "
                                 "border: 1px solid #777; }} QPushButton:checked "
                                 "{ border: 3px solid #2a82da; }")
            group.addButton(swatch, index)
            row.addWidget(swatch)
        row.addStretch(1)
        return group, row

    def _strength_slider(self, box, form, label_key, tooltip_key):
        slider = QSlider(Qt.Horizontal, box)
        slider.setRange(0, 100)
        slider.setValue(TONE_STRENGTH)
        slider.setToolTip(self._t(tooltip_key))
        label = QLabel(str(TONE_STRENGTH), box)
        label.setMinimumWidth(32)
        slider.valueChanged.connect(lambda v: label.setText(str(v)))
        row = QHBoxLayout()
        row.addWidget(slider, 1)
        row.addWidget(label)
        form.addRow(self._t(label_key), row)
        return slider, label

    def _build_skin_tone(self, box, form):
        """Skin tone: the ten tones of the Monk scale (named by tone, never by ethnicity), an
        undertone and how much of the tone shows."""
        self.tone_buttons, row = self._swatches(
            box, [(i, rgb) for i, rgb in enumerate(face_parts.MONK, 1)],
            lambda index, _key: self._t("tone_swatch", number=index))
        form.addRow(self._t("tone"), row)
        self.tone_undertone_combo = QComboBox(box)
        for key in face_parts.UNDERTONES:
            self.tone_undertone_combo.addItem(self._t("undertone." + key), key)
        self.tone_undertone_combo.setCurrentIndex(self.tone_undertone_combo.findData("neutral"))
        form.addRow(self._t("undertone"), self.tone_undertone_combo)
        self.tone_strength, self.tone_strength_label = self._strength_slider(
            box, form, "tone_strength", "tone_strength_tooltip")
        # FLUX.2 Klein paints the tone once (about 25 s); only its colours are taken
        self.tone_real_check = QCheckBox(self._t("tone_realistic"), box)
        self.tone_real_check.setToolTip(self._t("tone_realistic_tooltip"))
        form.addRow(self.tone_real_check)
        for signal in (self.tone_buttons.buttonClicked, self.tone_strength.valueChanged,
                       self.tone_undertone_combo.currentIndexChanged,
                       self.tone_real_check.toggled):
            signal.connect(lambda *_: self._portrait_timer.start())

    def _build_lip_colour(self, box, form):
        """Lip colour: a palette and how much of it shows (a tint over the lips' mask)."""
        self.lip_buttons, row = self._swatches(
            box, list(face_parts.LIP_COLOURS), lambda _index, key: self._t("lip." + key))
        form.addRow(self._t("lip_colour"), row)
        self.lip_strength, self.lip_strength_label = self._strength_slider(
            box, form, "tone_strength", "lip_strength_tooltip")
        for signal in (self.lip_buttons.buttonClicked, self.lip_strength.valueChanged):
            signal.connect(lambda *_: self._portrait_timer.start())

    def _build_eye_colour(self, box, form):
        """Eye colour: a palette over the iris (the eye without its white) and its intensity."""
        self.eye_buttons, row = self._swatches(
            box, list(face_parts.EYE_COLOURS), lambda _index, key: self._t("eye." + key))
        form.addRow(self._t("eye_colour"), row)
        self.eye_strength, self.eye_strength_label = self._strength_slider(
            box, form, "tone_strength", "eye_strength_tooltip")
        for signal in (self.eye_buttons.buttonClicked, self.eye_strength.valueChanged):
            signal.connect(lambda *_: self._portrait_timer.start())

    def _portrait_eyes(self):
        """(eye colour, intensity), or None with no colour picked."""
        index = self.eye_buttons.checkedId()
        if index <= 0:
            return None
        return (face_parts.EYE_COLOURS[index - 1][0], self.eye_strength.value())

    def _portrait_tone(self):
        """(Monk tone, undertone, intensity), or None with no tone picked."""
        index = self.tone_buttons.checkedId()
        if index <= 0:
            return None
        return (index, self.tone_undertone_combo.currentData(), self.tone_strength.value())

    def _portrait_lips(self):
        """(lip colour, intensity), or None with no colour picked."""
        index = self.lip_buttons.checkedId()
        if index <= 0:
            return None
        return (face_parts.LIP_COLOURS[index - 1][0], self.lip_strength.value())

    def _set_portrait_choice(self, tone, lips, eyes=None):
        widgets = (self.tone_buttons, self.tone_undertone_combo, self.tone_strength,
                   self.lip_buttons, self.lip_strength, self.eye_buttons, self.eye_strength)
        for widget in widgets:
            widget.blockSignals(True)
        index, undertone, strength = tone or (0, "neutral", TONE_STRENGTH)
        self.tone_buttons.button(index).setChecked(True)
        self.tone_undertone_combo.setCurrentIndex(self.tone_undertone_combo.findData(undertone))
        self.tone_strength.setValue(strength)
        self.tone_strength_label.setText(str(strength))
        key, lip_strength = lips or (None, TONE_STRENGTH)
        keys = [k for k, _ in face_parts.LIP_COLOURS]
        self.lip_buttons.button(keys.index(key) + 1 if key in keys else 0).setChecked(True)
        self.lip_strength.setValue(lip_strength)
        self.lip_strength_label.setText(str(lip_strength))
        key, eye_strength = eyes or (None, TONE_STRENGTH)
        keys = [k for k, _ in face_parts.EYE_COLOURS]
        self.eye_buttons.button(keys.index(key) + 1 if key in keys else 0).setChecked(True)
        self.eye_strength.setValue(eye_strength)
        self.eye_strength_label.setText(str(eye_strength))
        for widget in widgets:
            widget.blockSignals(False)

    def on_portrait_analyze(self):
        self._run("portrait_analyze", lambda doc, engine, progress: self._ops.portrait_analyze(
            doc, engine=engine, settings=self._settings), done=self._portrait_analyzed)

    def _portrait_analyzed(self, faces):
        self._portrait_faces, self._portrait_parts, self._portrait_mask = list(faces), None, None
        self.portrait_list.clear()
        for face, _mask in self._portrait_faces:
            x, y, w, h = face.box
            key = "portrait_face" if face.eligible else "portrait_too_small"
            item = QListWidgetItem(self._t(key, number=face.number, width=w, height=h,
                                           min=face_parts.MIN_FACE_SIDE))
            if not face.eligible:  # too few pixels to retouch part by part: it cannot be picked
                item.setFlags(item.flags() & ~Qt.ItemIsEnabled & ~Qt.ItemIsSelectable)
            self.portrait_list.addItem(item)
        self._portrait_enable(False)
        eligible = sum(face.eligible for face, _ in self._portrait_faces)
        if not self._portrait_faces:
            text = self._t("portrait_none")
        elif not eligible:
            text = self._t("portrait_none_eligible", min=face_parts.MIN_FACE_SIDE)
        else:
            text = self._t("portrait_found", count=len(self._portrait_faces), eligible=eligible)
        self.result_label.setText(text)
        self._update_preview()

    def _portrait_enable(self, enabled):
        """Every part can be retouched once a face is picked, also one SAM did not find: its mask
        can be painted."""
        for box in self.portrait_boxes.values():
            box.setEnabled(enabled)
        for button in (self.portrait_masks_button, self.portrait_compare_button,
                       self.portrait_touch_button, self.portrait_apply_button,
                       self.portrait_discard_button):
            button.setEnabled(enabled)

    def on_portrait_pick(self, item):
        row = self.portrait_list.row(item)
        if row >= len(self._portrait_faces) or not self._portrait_faces[row][0].eligible:
            return
        face, mask = self._portrait_faces[row]
        self._portrait_mask = mask
        self._update_preview()
        self._run("portrait_parts", lambda doc, engine, progress: self._ops.portrait_parts(
            doc, face, engine=engine, settings=self._settings), done=self._portrait_found_parts)

    def _portrait_found_parts(self, parts):
        self._portrait_parts = parts
        self._forget_refine("portrait")
        remembered = self._portrait_values.get(parts.face.number, {})
        self._set_portrait_sliders(remembered)
        self._set_portrait_choice(remembered.get("_tone"), remembered.get("_lips"),
                                  remembered.get("_eyes"))
        self._portrait_enable(True)
        # the face was shown while its parts were looked for; the masks show them now
        self._portrait_mask = None
        self._clear_preview()
        self._set_masks_button(True)
        try:
            self._ops.portrait_show_masks(self._document(), parts)
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        names = lambda keys: ", ".join(self._t("part." + p) for p in keys)  # noqa: E731
        found = [p for p in reversed(face_parts.PARTS) if p in parts.masks]
        missing = [p for p in reversed(face_parts.PARTS)
                   if p not in parts.masks and p != "heal"]  # the spots are painted, not found
        lines = [self._t("portrait_parts_found", number=parts.face.number, parts=names(found))
                 if found else self._t("portrait_parts_none", number=parts.face.number)]
        if missing:
            lines.append(self._t("portrait_parts_missing", parts=names(missing)))
        self.result_label.setText("\n".join(lines))

    def _set_masks_button(self, shown):
        self.portrait_masks_panel.set_shown(shown)

    def on_portrait_masks(self, shown):
        """Show the masks, or hide them to see the result: hiding reads back what was painted
        or erased on them, and the preview follows the edited masks."""
        if self._portrait_parts is None:
            return self._set_masks_button(False)
        self._set_masks_button(shown)
        if not shown:
            self.portrait_masks_panel.keep_refined()  # what Refine edge made is read back
        try:
            doc = self._document()
            if shown:
                self._ops.portrait_show_masks(doc, self._portrait_parts)
                return self.result_label.setText(self._t("portrait_masks_shown"))
            self._portrait_parts = self._ops.portrait_read_masks(doc, self._portrait_parts)
            self._ops.portrait_set_masks(doc, self._portrait_parts.face.number, False)
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        self.on_portrait_live()

    def _masks_panel(self, page, kind, items, show_tooltip, on_show, on_compare, on_edit,
                     show_toggle=True):
        """The mask panel every tab with masks shares (ui.mask_panel), wired to this tab."""
        panel = MaskPanel(self._t, items, page, show_tooltip, show_toggle)
        self.mask_panels[kind] = panel
        panel.on_show, panel.on_compare = on_show, on_compare
        panel.on_edit = lambda key, mode: self._mask_edit(kind, key, mode, on_edit)
        panel.on_refine = lambda key, values: self._refine_mask(kind, key, values)
        panel.on_refine_done = lambda key: self._refine_bases.pop((kind, key), None)
        panel.on_piece = lambda key, index, included: self._mask_piece(kind, key, index, included)
        panel.on_follow = lambda key: self._follow_photo(kind, key)
        return panel

    # -- what the mask panel does, the same in every tab ---------------------------------------

    POLYGON_POLL_MS = 250

    def _mask_edit(self, kind, key, mode, on_edit):
        """One of the panel's tools on a mask: Polygon (or Polygon −) keeps watching the
        selection, and each new closed polygon is painted into (or taken out of) this mask,
        until another tool is chosen, the tab changes or a job starts."""
        self._stop_polygon()
        if mode == "pick":
            return self._mask_pick(kind, key)
        if mode.startswith("point_"):
            return self._mask_points(kind, key, mode)
        on_edit(key, mode)
        if mode in ("polygon", "polygon_erase") and not self.error_label.text():
            try:  # the target once: the mask's layer and colour (it was resolved every tick)
                doc, layer, _rect, colour = self._mask_target(kind, key)
            except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
                return self._show_error(payload.error_message(exc, self.lang))
            # a selection already there (Detect's, a hand-drawn one) is not a polygon
            self._polygon_watch = SimpleNamespace(
                doc=doc, layer=layer, colour=colour, erase=mode == "polygon_erase",
                mark=kind.startswith("mark:"), baseline=self._ops.selection_bytes(doc))
            if getattr(self, "_polygon_timer", None) is None:
                self._polygon_timer = QTimer(self)
                self._polygon_timer.setInterval(self.POLYGON_POLL_MS)
                self._polygon_timer.timeout.connect(self._polygon_tick)
            self._polygon_timer.start()

    def _stop_polygon(self):
        self._polygon_watch = None
        timer = getattr(self, "_polygon_timer", None)
        if timer is not None:
            timer.stop()

    def _polygon_tick(self):
        """A new polygon was closed (a selection other than the one there at the start): paint
        it into the watched mask, or take it out of it."""
        watch = getattr(self, "_polygon_watch", None)
        if watch is None or self._job is not None:
            return self._stop_polygon()
        doc = watch.doc
        try:
            if self._krita().activeDocument() is not doc or \
                    doc.nodeByUniqueID(watch.layer.uniqueId()) is None:
                return self._stop_polygon()  # another photo, or the mask layer is gone
            current = self._ops.selection_bytes(doc)
            if current is None:
                watch.baseline = None
                return
            if current == watch.baseline:
                return
            if watch.erase:
                self._ops.erase_selection(doc, watch.layer)
            else:
                self._ops.fill_selection(doc, watch.layer, watch.colour)
            watch.baseline = None
            if watch.mark:
                self._update_area()
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            self._stop_polygon()
            self._show_error(payload.error_message(exc, self.lang))

    def _mask_panel_of(self, kind):
        return self.mask_panels[kind]

    def _mask_owner(self, kind):
        """The parts or the scene whose masks the panel shows (None before analyzing); a mark's
        owner is the open document (its whole rect)."""
        if kind.startswith("mark:"):
            doc = self._krita().activeDocument()
            key = kind[len("mark:"):]
            return None if doc is None else SimpleNamespace(
                rect=(0, 0, doc.width(), doc.height()),
                pieces={key: self._mark_pieces.get(key, [])})
        return self._portrait_parts if kind == "portrait" else self._scene

    def _mask_name(self, kind, key):
        if kind.startswith("mark:"):
            return self._t(MARK_LABELS.get(key, "tab_" + key))
        return self._t(("part." if kind == "portrait" else "area.") + key)

    def _mask_target(self, kind, key):
        """(document, mask layer, rect, colour) of one mask; the masks shown."""
        doc, owner = self._document(), self._mask_owner(kind)
        if kind.startswith("mark:"):
            return (doc, self._ops.ensure_mark(doc, key), owner.rect,
                    self._ops.mark_color(key))
        if kind == "portrait":
            return (doc, self._ops.portrait_mask_layer(doc, owner, key), owner.rect,
                    face_parts.MASK_COLOURS[key])
        return (doc, self._ops.landscape_mask_layer(doc, owner, key), owner.rect,
                landscape_areas.MASK_COLOURS[key])

    def _forget_refine(self, kind):
        """New masks: Refine edge and Touch to remove start again from them; their pieces are
        listed."""
        panel = self._mask_panel_of(kind)
        panel.reset_refine()
        for store in (self._refine_bases, self._picking):
            for key in [k for k in store if k[0] == kind]:
                del store[key]
        self._list_pieces(kind)

    def _list_pieces(self, kind):
        """The panel lists what each mask was found as (and what points added to it)."""
        panel = self._mask_panel_of(kind)
        owner = self._mask_owner(kind)
        pieces = getattr(owner, "pieces", {}) or {}
        for key in panel.add_buttons:
            found = pieces.get(key, [])
            prefix = "clutter." if kind.startswith("mark:") else "concept."
            labels = [self._t(prefix + p.label) for p in found]
            panel.set_pieces(key, list(zip(mask_pieces.names(labels),
                                           [p.included for p in found])))

    def _refine_mask(self, kind, key, values):
        """Refine edge on a mask layer, always from the mask as it was when refining started."""
        if self._mask_owner(kind) is None:
            return
        self._clear_error()
        try:
            doc, layer, rect, colour = self._mask_target(kind, key)
            if (kind, key) not in self._refine_bases:
                self._refine_bases[(kind, key)] = self._ops.mask_alpha(layer, rect)
            self._ops.mask_refine(doc, layer, rect, self._refine_bases[(kind, key)], values,
                                  colour)
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        self._mask_panel_of(kind).set_shown(True)
        self.result_label.setText(self._t("refine_done", part=self._mask_name(kind, key)))

    def _follow_photo(self, kind, key):
        """Follow the photo: BiRefNet's matte on the mask's edge, a ComfyUI job; Refine edge
        then starts again from the followed mask."""
        if self._mask_owner(kind) is None:
            return

        def job(doc, engine, progress):
            doc, layer, rect, colour = self._mask_target(kind, key)
            return self._ops.mask_follow(doc, layer, rect, self._ops.mask_alpha(layer, rect),
                                         colour, engine=engine, settings=self._settings)

        def done(_mask):
            self._refine_bases.pop((kind, key), None)
            self._mask_panel_of(kind).set_shown(True)
            self.result_label.setText(self._t("refine_followed", part=self._mask_name(kind, key)))

        self._run("refine_follow", job, done=done)

    def _mask_piece(self, kind, key, index, included):
        """Leave one piece of what was found out of the mask, or put it back."""
        owner = self._mask_owner(kind)
        if owner is None:
            return
        self._clear_error()
        try:
            if kind.startswith("mark:"):  # what was touched goes out first, as it was asked
                self._apply_picks(kind)
            doc, layer, rect, colour = self._mask_target(kind, key)
            piece = self._ops.mask_set_piece(doc, layer, rect, owner.pieces[key][index],
                                             included, colour)
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        self._mask_panel_of(kind).set_shown(True)
        name = self._mask_panel_of(kind).pieces(key)[index][0]
        self.result_label.setText(self._t("piece_in" if piece.included else "piece_out",
                                          piece=name, part=self._mask_name(kind, key)))

    def _mask_pick(self, kind, key):
        """Touch to remove: the eraser on the mask; when the masks are hidden, every piece it
        touched goes out whole (_apply_picks)."""
        if self._mask_owner(kind) is None:
            return
        self._clear_error()
        try:
            _doc, layer, rect, _colour = self._mask_target(kind, key)
            self._picking[(kind, key)] = self._ops.mask_alpha(layer, rect)
            if kind.startswith("mark:"):  # a mark is never hidden: its pieces go out on use
                self._ops.activate_mark_tool(self._krita(), self._document(), key, "erase")
            else:
                edit = (self._ops.portrait_edit_mask if kind == "portrait"
                        else self._ops.landscape_edit_mask)
                edit(self._krita(), self._document(), self._mask_owner(kind), key, "erase")
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        self._mask_panel_of(kind).set_shown(True)
        self.result_label.setText(self._t("pieces_picking_mark" if kind.startswith("mark:")
                                          else "pieces_picking", part=self._mask_name(kind, key)))

    def _apply_picks(self, kind):
        """The pieces touched with Touch to remove go out of their masks whole; returns their
        names."""
        owner, panel, gone = self._mask_owner(kind), self._mask_panel_of(kind), []
        for (k, key), base in [item for item in self._picking.items() if item[0][0] == kind]:
            del self._picking[(k, key)]
            doc, layer, rect, colour = self._mask_target(kind, key)
            for index in self._ops.mask_touched(base, layer, rect, owner.pieces.get(key, [])):
                self._ops.mask_set_piece(doc, layer, rect, owner.pieces[key][index], False,
                                         colour)
                panel.set_piece_included(key, index, False)
                gone.append(panel.pieces(key)[index][0])
        return gone

    def _mask_points(self, kind, key, mode):
        """+ Point and − Point take the brush in green or red on the points layer; Find from
        points adds what SAM finds there to this mask, as one more piece."""
        if self._mask_owner(kind) is None or self._job is not None:
            return
        self._clear_error()
        if mode != "point_find":
            try:
                self._ops.points_activate(self._krita(), self._document(), mode == "point_add")
            except _InputError as exc:
                return self._show_error(self._t(exc.key))
            except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
                return self._show_error(payload.error_message(exc, self.lang))
            return self.result_label.setText(self._t(
                "points_placing_" + mode[len("point_"):], part=self._mask_name(kind, key)))

        def job(doc, engine, progress):
            found = self._ops.points_find(doc, engine=engine, settings=self._settings,
                                          on_progress=progress)
            if found is None:
                raise _InputError("points_nothing")
            return found
        self._run("points_find", job, done=lambda found: self._points_found(kind, key, found))

    def _points_found(self, kind, key, found):
        owner = self._mask_owner(kind)
        try:
            doc, layer, rect, colour = self._mask_target(kind, key)
            piece = self._ops.points_piece(found, rect)
            if piece is None:
                return self._show_error(self._t("points_outside", part=self._mask_name(kind, key)))
            self._ops.mask_set_piece(doc, layer, rect, piece, True, colour)
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        if kind.startswith("mark:"):
            self._mark_pieces[key] = self._mark_pieces.get(key, []) + [piece]
        elif isinstance(getattr(owner, "pieces", None), dict):
            owner.pieces.setdefault(key, []).append(piece)
        self._list_pieces(kind)
        self._mask_panel_of(kind).set_shown(True)
        self.result_label.setText(self._t("points_added", part=self._mask_name(kind, key)))
        if kind.startswith("mark:"):
            self._update_area()

    def _mark_edit(self, operation, mode):
        """The mark's panel: Add is the plain brush (on_mark); Erase and Soften edge take the
        eraser or a blur brush on the mark."""
        if mode == "add":
            return self.on_mark(operation)
        if self._job is not None:
            return
        self._clear_error()
        try:
            self._ops.activate_mark_tool(self._krita(), self._document(), operation, mode)
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        self.result_label.setText(self._editing_text(self._t(MARK_LABELS.get(operation,
                                                                         "tab_" + operation)),
                                                     MARK_COLOUR_NAMES[operation], mode))
        self._update_area()

    def _mark_compare(self, operation, pressed):
        """While pressed, the photo without this mark's paint."""
        try:
            doc = self._krita().activeDocument()
            node = self._ops.find_mark(doc, operation) if doc is not None else None
            if node is not None:
                node.setVisible(not pressed)
                doc.refreshProjection()
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            self._show_error(payload.error_message(exc, self.lang))

    def _editing_text(self, name, colour, mode):
        if mode == "line":
            return self._t("mask_lining", part=name)
        if mode == "polygon":
            return self._t("mask_polygoning", part=name)
        if mode == "polygon_erase":
            return self._t("mask_polygon_erasing", part=name)
        if mode == "erase":
            return self._t("mask_erasing", part=name)
        if mode == "soften":
            return self._t("mask_softening", part=name)
        return self._t("portrait_editing", part=name, colour=self._t("colour." + colour))

    def on_portrait_edit(self, part, mode="add"):
        """Paint this part's mask, erase from it or soften its edge: its layer active, the
        brush in its colour, the eraser or a blur brush."""
        if self._portrait_parts is None:
            return
        self._clear_error()
        try:
            self._ops.portrait_edit_mask(self._krita(), self._document(), self._portrait_parts,
                                         part, mode)
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        self._set_masks_button(True)
        self.result_label.setText(self._editing_text(self._t("part." + part),
                                                     PORTRAIT_MASK_COLOURS[part], mode))

    def on_portrait_compare(self, original):
        """While pressed, the photo without the preview."""
        if self._portrait_parts is None:
            return
        try:
            self._ops.portrait_compare(self._document(), self._portrait_parts.face.number,
                                       original)
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            self._show_error(payload.error_message(exc, self.lang))

    def _portrait_slider_values(self):
        values = {}
        for (part, control), (slider, _label) in self.portrait_sliders.items():
            if slider.value():
                values.setdefault(part, {})[control] = slider.value()
        return values

    def on_portrait_final_touch(self):
        """Eyes brighter and in focus, lips and eyebrows in focus: the preset set on the sliders
        of the parts found (every other slider kept), shown live and still adjustable."""
        if self._portrait_parts is None:
            return
        values = face_parts.final_touch(self._portrait_slider_values(),
                                        set(self._portrait_parts.masks))
        self._set_portrait_sliders(values)
        touched = [p for p in reversed(face_parts.PARTS)
                   if p in face_parts.FINAL_TOUCH and p in self._portrait_parts.masks]
        self.on_portrait_live()
        if not self.error_label.text():
            self.result_label.setText(self._t("portrait_final_touch_done", parts=", ".join(
                self._t("part." + p) for p in touched)) if touched
                else self._t("portrait_final_touch_none"))

    def _set_portrait_sliders(self, values):
        self._portrait_timer.stop()
        for (part, control), (slider, label) in self.portrait_sliders.items():
            slider.blockSignals(True)
            slider.setValue(values.get(part, {}).get(control, 0))
            label.setText(str(slider.value()))
            slider.blockSignals(False)

    def _live_guarded(self, live):
        """Run a live preview once at a time: while one is drawn Krita handles its events now
        and then (operations._krita.breathe), and a preview timer firing meanwhile only asks
        for one more draw once this one ends."""
        if self._live_running:
            self._live_again.add(live)
            return False
        return True

    def _live_finished(self, live):
        self._live_running = False
        if live in self._live_again:
            self._live_again.discard(live)
            QTimer.singleShot(0, live)

    def on_portrait_live(self):
        if not self._live_guarded(self.on_portrait_live):
            return
        self._live_running = True
        try:
            self._portrait_live()
        finally:
            self._live_finished(self.on_portrait_live)

    def _portrait_live(self):
        if self._portrait_parts is None:
            return
        if self._job is not None:  # applied when the job ends (_run)
            self._portrait_pending = True
            return
        self._clear_error()
        parts = self._portrait_parts
        values = self._portrait_slider_values()
        tone, lips, eyes = self._portrait_tone(), self._portrait_lips(), self._portrait_eyes()
        realistic = None
        if tone and self.tone_real_check.isChecked() and "skin" in parts.masks:
            key = (parts.face.number, tone[0], tone[1])
            gains = self._tone_gains.get(key)
            if gains is None:  # painted once per tone, then the intensity is live
                return self._paint_realistic(key)
            realistic = self._tone_images.get((key, parts.version))
            if realistic is None:  # made again for edited masks, without Klein
                realistic = self._ops.portrait_realistic_image(parts, gains)
                self._tone_images[(key, parts.version)] = realistic
        try:
            shown = self._ops.portrait_apply(self._document(), parts, values, tone=tone,
                                             realistic=realistic, lips=lips, eyes=eyes)
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        self._portrait_values[parts.face.number] = dict(values, _tone=tone, _lips=lips,
                                                        _eyes=eyes)
        self.result_label.setText(self._t("portrait_done", number=parts.face.number,
                                          count=len(shown)))

    def _paint_realistic(self, key):
        parts = self._portrait_parts
        _number, tone, undertone = key

        def painted(gains):
            self._tone_gains[key] = gains
            self._portrait_pending = True  # shown as soon as the job lets go of the panel
        self._klein_run("tone_realistic_job", lambda doc, engine, progress: (
            self._ops.portrait_realistic_gains(doc, parts, tone, undertone, seed=self._seed(),
                                               engine=engine, settings=self._settings)),
            done=painted)

    def _portrait_done_with(self, number):
        """After Apply or Discard: the face's sliders, tone and caches cleared."""
        self._set_portrait_sliders({})
        self._set_portrait_choice(None, None)
        self._portrait_values.pop(number, None)
        self._tone_gains = {k: v for k, v in self._tone_gains.items() if k[0] != number}
        self._tone_images = {k: v for k, v in self._tone_images.items() if k[0][0] != number}
        self._portrait_parts = None
        self._set_masks_button(False)
        self._portrait_enable(False)

    def on_portrait_apply(self):
        """Bake the preview into one Retouched face layer; the masks and the preview go."""
        if self._job is not None or self._portrait_parts is None:
            return
        self._clear_error()
        parts = self._portrait_parts
        try:
            doc = self._document()
            parts = self._ops.portrait_read_masks(doc, parts)  # what was painted last counts
            self._portrait_parts = parts
            self.on_portrait_live()
            layer = self._ops.portrait_commit(doc, parts)
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        number = parts.face.number
        self._portrait_done_with(number)
        self.result_label.setText(self._t("portrait_applied" if layer is not None
                                          else "portrait_nothing_to_apply", number=number))

    def on_portrait_discard(self):
        """Take out the preview and the masks: the photo as it was."""
        if self._job is not None or self._portrait_parts is None:
            return
        self._clear_error()
        number = self._portrait_parts.face.number
        try:
            self._ops.portrait_discard(self._document(), number)
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        self._portrait_done_with(number)
        self.result_label.setText(self._t("portrait_discarded", number=number))

    def _build_landscape_tab(self, page, layout):
        """Analyze finds the sky, the vegetation and the water (the local model first says which
        there are) and shows them as masks; each area's sliders and a new sky are a preview
        until Apply (operations.landscape)."""
        self._scene = None
        self._landscape_signature = None
        self._paintings, self._look_images, self._look_shown = {}, {}, {}
        self._own_photos = {}  # area -> the user's own photo of a sky or a water
        self.look_combos, self.look_buttons, self.look_strengths = {}, {}, {}
        self.landscape_analyze_button = self._button("landscape_analyze", self.on_landscape_analyze)
        self.landscape_analyze_button.setToolTip(self._t("landscape_analyze_tooltip"))
        layout.addWidget(self.landscape_analyze_button)
        self.landscape_masks_panel = self._masks_panel(
            page, "landscape", [(area, self._t("area." + area), LANDSCAPE_MASK_COLOURS[area],
                                 landscape_areas.MASK_COLOURS[area],
                                 "portrait_edit_mask") for area in landscape_areas.AREAS],
            "landscape_masks_tooltip", self.on_landscape_masks, self._landscape_compare,
            self.on_landscape_edit)
        layout.addWidget(self.landscape_masks_panel)
        self.landscape_masks_button = self.landscape_masks_panel.show_button
        self.landscape_compare_button = self.landscape_masks_panel.compare_button
        self._landscape_timer = QTimer(self)
        self._landscape_timer.setSingleShot(True)
        self._landscape_timer.setInterval(DEVELOP_DELAY_MS)
        self._landscape_timer.timeout.connect(self.on_landscape_live)
        self.landscape_boxes, self.landscape_sliders = {}, {}
        self.landscape_edit_buttons = self.landscape_masks_panel.add_buttons
        self.landscape_erase_buttons = self.landscape_masks_panel.erase_buttons
        self.landscape_soften_buttons = self.landscape_masks_panel.soften_buttons
        for area in landscape_areas.AREAS:
            box = QGroupBox(self._t("area." + area), page)
            form = QFormLayout(box)
            for control in landscape_areas.controls(area):
                slider = QSlider(Qt.Horizontal, box)
                slider.setRange(*landscape_areas.RANGES[control])
                value = QLabel("0", box)
                value.setMinimumWidth(32)
                slider.valueChanged.connect(lambda v, label=value: label.setText(str(v)))
                slider.valueChanged.connect(lambda _v: self._landscape_timer.start())
                row = QHBoxLayout()
                row.addWidget(slider, 1)
                row.addWidget(value)
                form.addRow(self._t("scene_control." + control), row)
                self.landscape_sliders[(area, control)] = (slider, value)
            if area in ("sky", "water"):
                self._build_new_look(area, box, form)
            self.landscape_boxes[area] = box
            layout.addWidget(box)
        row = QHBoxLayout()
        self.landscape_discard_button = self._button("portrait_discard", self.on_landscape_discard,
                                                     name="landscape_discard")
        self.landscape_discard_button.setToolTip(self._t("portrait_discard_tooltip"))
        self.landscape_apply_button = self._primary(self._button(
            "landscape_apply", self.on_landscape_apply))
        self.landscape_apply_button.setToolTip(self._t("landscape_apply_tooltip"))
        row.addWidget(self.landscape_discard_button)
        row.addWidget(self.landscape_apply_button, 1)
        layout.addLayout(row)
        self._landscape_enable(False)

    def _build_new_look(self, area, box, form):
        """A new sky or water: a catalog shown with thumbnails (or the user's own photo), painted
        by FLUX.2 Klein (only the area kept), its intensity; the sky's light on the rest too."""
        combo = QComboBox(box)
        combo.setIconSize(QSize(LOOK_ICON[0], LOOK_ICON[1]))
        folder = LOOK_FOLDERS[area]
        for look in landscape_areas.catalog(area):
            icon = QIcon(str(ASSETS / folder / f"{look.key}.jpg"))
            combo.addItem(icon, self._t(f"{area}_look.{look.key}"), look.key)
        combo.addItem(self._t("own_photo"), OWN_PHOTO)
        button = self._button(f"{area}_replace", lambda _c=False, a=area: self.on_new_look(a))
        button.setToolTip(self._t(f"{area}_replace_tooltip"))
        row = QHBoxLayout()
        row.addWidget(combo, 1)
        row.addWidget(button)
        form.addRow(self._t(f"new_{area}"), row)
        strength, _label = self._strength_slider(box, form, "tone_strength",
                                                 f"{area}_strength_tooltip")
        strength.setValue(100)
        strength.valueChanged.connect(lambda *_: self._landscape_timer.start())
        self.look_combos[area], self.look_buttons[area] = combo, button
        self.look_strengths[area] = strength
        if area == "sky":
            self.sky_match_check = QCheckBox(self._t("sky_match"), box)
            self.sky_match_check.setChecked(True)
            self.sky_match_check.setToolTip(self._t("sky_match_tooltip"))
            self.sky_match_check.toggled.connect(lambda *_: self._landscape_timer.start())
            form.addRow(self.sky_match_check)

    def _landscape_enable(self, enabled):
        for box in self.landscape_boxes.values():
            box.setEnabled(enabled)
        for button in (self.landscape_masks_button, self.landscape_compare_button,
                       self.landscape_apply_button, self.landscape_discard_button):
            button.setEnabled(enabled)

    def _set_landscape_masks_button(self, shown):
        self.landscape_masks_panel.set_shown(shown)

    def on_landscape_analyze(self):
        """The local model says which areas there are (SAM found water on a street), then SAM
        finds them; without the model every area is looked for."""
        if self._job is not None:
            return
        self._clear_error()
        if not self.llm_toggle.isChecked():
            return self._landscape_job(landscape_areas.AREAS)
        try:
            png = self._ops.canvas_png(self._document())
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        checker = self._scene_checker or scenery.present
        client = self._llm_client() if callable(self._llm_client) else self._llm_client
        self._set_preparing(True, "prepare.landscape_check", "landscape_analyze")
        start_async(lambda: checker(png, client),
                    self._guarded(lambda seen, error: self._landscape_checked(seen, error)))

    def _landscape_checked(self, seen, error):
        try:
            self._set_preparing(False)
            if error is not None:  # the model failed: every area, as without it
                return self._landscape_job(landscape_areas.AREAS)
            areas = [a for a in landscape_areas.AREAS if a in (seen or ())]
            if not areas:
                return self.result_label.setText(self._t("landscape_none_seen"))
            self._landscape_job(areas)
        except RuntimeError:  # the panel was deleted while the model answered
            pass

    def _landscape_job(self, areas):
        self._run("landscape_analyze", lambda doc, engine, progress: self._ops.landscape_analyze(
            doc, tuple(areas), engine=engine, settings=self._settings),
            done=self._landscape_found)

    def _landscape_found(self, scene):
        self._scene = scene
        self._landscape_signature = self._canvas_signature()
        self._forget_refine("landscape")
        self._paintings, self._look_images, self._look_shown = {}, {}, {}
        for slider, label in self.landscape_sliders.values():
            slider.blockSignals(True)
            slider.setValue(0)
            label.setText("0")
            slider.blockSignals(False)
        self._landscape_enable(True)
        self._set_landscape_masks_button(True)
        try:
            self._ops.landscape_show_masks(self._document(), scene)
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        names = lambda keys: ", ".join(self._t("area." + a) for a in keys)  # noqa: E731
        found = [a for a in landscape_areas.AREAS if a in scene.masks]
        missing = [a for a in landscape_areas.AREAS if a not in scene.masks]
        lines = [self._t("landscape_found", areas=names(found)) if found
                 else self._t("landscape_nothing")]
        if missing:
            lines.append(self._t("portrait_parts_missing", parts=names(missing)))
        self.result_label.setText("\n".join(lines))

    def on_landscape_masks(self, shown):
        if self._scene is None:
            return self._set_landscape_masks_button(False)
        self._set_landscape_masks_button(shown)
        gone = []
        if not shown:
            self.landscape_masks_panel.keep_refined()  # what Refine edge made is read back
            try:
                gone = self._apply_picks("landscape")
            except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
                return self._show_error(payload.error_message(exc, self.lang))
        try:
            doc = self._document()
            if shown:
                self._ops.landscape_show_masks(doc, self._scene)
                return self.result_label.setText(self._t("portrait_masks_shown"))
            self._scene = self._ops.landscape_read_masks(doc, self._scene)
            self._ops.landscape_set_masks(doc, False)
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        self.on_landscape_live()
        if gone and not self.error_label.text():
            self.result_label.setText(self._t("pieces_removed", pieces=", ".join(gone)))

    def on_landscape_edit(self, area, mode="add"):
        """Paint this area's mask, erase from it or soften its edge."""
        if self._scene is None:
            return
        self._clear_error()
        try:
            self._ops.landscape_edit_mask(self._krita(), self._document(), self._scene, area,
                                          mode)
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        self._set_landscape_masks_button(True)
        self.result_label.setText(self._editing_text(self._t("area." + area),
                                                     LANDSCAPE_MASK_COLOURS[area], mode))

    def _landscape_compare(self, original):
        if self._scene is None:
            return
        try:
            self._ops.landscape_compare(self._document(), original)
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            self._show_error(payload.error_message(exc, self.lang))

    def on_new_look(self, area):
        """Show the chosen sky or water: Klein paints it once per look; the user's own photo is
        asked for and used as it is."""
        if self._scene is None or area not in self._scene.masks:
            return self._show_error(self._t(f"error_no_{area}"))
        self._follow_canvas()
        key = self.look_combos[area].currentData()
        if key == OWN_PHOTO:
            path, _filter = QFileDialog.getOpenFileName(
                self, self._t("own_photo"), "", "Images (*.png *.jpg *.jpeg *.webp *.tif *.tiff)")
            if not path:
                return
            photo = QImage(path)
            if photo.isNull():
                return self._show_error(self._t("error_own_photo"))
            self._own_photos[area] = photo
            self._paintings.pop((area, OWN_PHOTO), None)
            self._look_images = {k: v for k, v in self._look_images.items() if k[0] != area}
            self._look_shown[area] = OWN_PHOTO
            return self.on_landscape_live()
        if (area, key) in self._paintings:
            self._look_shown[area] = key
            return self.on_landscape_live()
        scene = self._scene

        def painted(image):
            self._paintings[(area, key)] = image
            self._look_shown[area] = key
            self._landscape_pending = True  # shown as soon as the job lets go of the panel
        self._klein_run(f"{area}_job", lambda doc, engine, progress: self._ops.landscape_paint_area(
            doc, scene, area, key, seed=self._seed(), engine=engine, settings=self._settings),
            done=painted)

    def _canvas_signature(self):
        try:
            return self._ops.landscape_canvas_signature(self._document())
        except Exception:  # noqa: BLE001 - no document: nothing to compare
            return None

    def _follow_canvas(self):
        """A clean up (any new layer) after the analysis: the sky's mask takes in what it
        removed over the sky (landscape.follow_canvas), so no ghost of it shows through a new
        sky. Checked by the layers only (cheap), compared pixel by pixel when they changed."""
        signature = self._canvas_signature()
        if self._scene is None or signature is None or signature == self._landscape_signature:
            return
        self._landscape_signature = signature
        try:
            followed = self._ops.landscape_follow_canvas(self._document(), self._scene)
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        if followed.version != self._scene.version:
            self._scene = followed
            self._look_images = {}

    def _look_image(self, area):
        """The New sky / New water image for the shown look, cut for the current masks."""
        key = self._look_shown.get(area)
        scene = self._scene
        if key is None or area not in scene.masks:
            return None
        cached = self._look_images.get((area, key, scene.version))
        if cached is not None:
            return cached
        if key == OWN_PHOTO:
            painted = self._ops.landscape_placed_photo(scene, area, self._own_photos[area])
        else:
            painted = self._paintings[(area, key)]
        image = self._ops.landscape_area_image(scene, area, painted)
        self._look_images[(area, key, scene.version)] = image
        return image

    def _sky_warmth(self):
        key = self._look_shown.get("sky")
        if key is None or not self.sky_match_check.isChecked():
            return 0
        if key == OWN_PHOTO:
            return self._ops.landscape_photo_warmth(self._own_photos["sky"])
        return landscape_areas.sky_warmth(key)

    def _landscape_values(self):
        values = {}
        for (area, control), (slider, _label) in self.landscape_sliders.items():
            if slider.value():
                values.setdefault(area, {})[control] = slider.value()
        return values

    def on_landscape_live(self):
        if not self._live_guarded(self.on_landscape_live):
            return
        self._live_running = True
        try:
            self._landscape_live()
        finally:
            self._live_finished(self.on_landscape_live)

    def _landscape_live(self):
        if self._scene is None:
            return
        if self._job is not None:  # applied when the job ends (_run)
            self._landscape_pending = True
            return
        self._clear_error()
        self._follow_canvas()
        try:
            shown = self._ops.landscape_apply(
                self._document(), self._scene, self._landscape_values(),
                sky=self._look_image("sky"), sky_strength=self.look_strengths["sky"].value(),
                sky_warmth=self._sky_warmth(), water=self._look_image("water"),
                water_strength=self.look_strengths["water"].value())
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        self.result_label.setText(self._t("landscape_done", count=len(shown)))

    def _landscape_done(self):
        self._scene = None
        self._paintings, self._look_images, self._look_shown = {}, {}, {}
        self._set_landscape_masks_button(False)
        self._landscape_enable(False)

    def on_landscape_apply(self):
        if self._job is not None or self._scene is None:
            return
        self._clear_error()
        try:
            doc = self._document()
            self._scene = self._ops.landscape_read_masks(doc, self._scene)
            self.on_landscape_live()
            layer = self._ops.landscape_commit(doc, self._scene)
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        self._landscape_done()
        self.result_label.setText(self._t("landscape_applied" if layer is not None
                                          else "landscape_nothing_to_apply"))

    def on_landscape_discard(self):
        if self._job is not None or self._scene is None:
            return
        self._clear_error()
        try:
            self._ops.landscape_discard(self._document())
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        self._landscape_done()
        self.result_label.setText(self._t("landscape_discarded"))

    def _build_denoise_tab(self, page, layout):
        """Krita's wavelet noise reducer (live) or the 1x AI model; the strength stays live
        (operations.denoise)."""
        from ..imaging import denoise as dn
        form = QFormLayout()
        self.denoise_method_combo = QComboBox(page)
        for method in dn.METHODS:
            self.denoise_method_combo.addItem(self._t("denoise." + method), method)
        self.denoise_method_combo.setToolTip(self._t("denoise_method_tooltip"))
        form.addRow(self._t("denoise_method"), self.denoise_method_combo)
        self.denoise_slider = QSlider(Qt.Horizontal, page)
        self.denoise_slider.setRange(*dn.STRENGTH_RANGE)
        self.denoise_slider.setValue(dn.Denoise().strength)
        self.denoise_slider.setToolTip(self._t("denoise_strength_tooltip"))
        value = QLabel(str(self.denoise_slider.value()), page)
        value.setMinimumWidth(32)
        self.denoise_slider.valueChanged.connect(lambda v: value.setText(str(v)))
        self._denoise_timer = QTimer(self)
        self._denoise_timer.setSingleShot(True)
        self._denoise_timer.setInterval(DEVELOP_DELAY_MS)
        self._denoise_timer.timeout.connect(self._denoise_live)
        self.denoise_slider.valueChanged.connect(lambda _v: self._denoise_shown
                                                 and self._denoise_timer.start())
        row = QHBoxLayout()
        row.addWidget(self.denoise_slider, 1)
        row.addWidget(value)
        form.addRow(self._t("denoise_strength"), row)
        layout.addLayout(form)
        buttons = QHBoxLayout()
        self.denoise_button = self._primary(self._button("denoise", self.on_denoise))
        self.denoise_remove_button = self._button("denoise_remove", self.on_denoise_remove)
        buttons.addWidget(self.denoise_button, 1)
        buttons.addWidget(self.denoise_remove_button)
        layout.addLayout(buttons)
        self._denoise_shown = None  # the method on the photo, once it is

    def on_denoise(self):
        from ..imaging import denoise as dn
        method, strength = self.denoise_method_combo.currentData(), self.denoise_slider.value()
        if method == "ai":
            return self._run("denoise", lambda doc, engine, progress: self._ops.denoise_ai(
                doc, strength, engine=engine, settings=self._settings, on_progress=progress),
                done=lambda shown: self._denoised("ai", shown))
        if self._job is not None:
            return
        self._clear_error()
        try:
            shown = self._ops.denoise_apply(self._document(), dn.Denoise(method, strength))
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        self._denoised(method, shown)

    def _denoised(self, method, shown):
        self._denoise_shown = method
        self.result_label.setText(self._t("denoise_done", layer=", ".join(shown) or "-"))

    def _denoise_live(self):
        """The strength moved: only the shown layer's filter or opacity changes."""
        from ..imaging import denoise as dn
        if self._denoise_shown is None or self._job is not None:
            return
        try:
            shown = self._ops.denoise_apply(self._document(), dn.Denoise(
                self._denoise_shown, self.denoise_slider.value()))
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        self._denoised(self._denoise_shown, shown)

    def on_denoise_remove(self):
        if self._job is not None:
            return
        self._clear_error()
        self._denoise_timer.stop()
        try:
            removed = self._ops.denoise_remove(self._document())
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        self._denoise_shown = None
        self.result_label.setText(self._t("denoise_removed" if removed else "denoise_none"))

    def _build_sharpen_tab(self, page, layout):
        """A method and its controls, live on a sharpening layer; and the retoucher's frequency
        separation (operations.sharpen)."""
        from ..imaging import sharpen as sh
        form = QFormLayout()
        self.sharpen_method_combo = QComboBox(page)
        for method in sh.METHODS:
            self.sharpen_method_combo.addItem(self._t("sharpen." + method), method)
        self.sharpen_method_combo.setToolTip(self._t("sharpen_method_tooltip"))
        form.addRow(self._t("sharpen_method"), self.sharpen_method_combo)
        self._sharpen_timer = QTimer(self)
        self._sharpen_timer.setSingleShot(True)
        self._sharpen_timer.setInterval(DEVELOP_DELAY_MS)
        self._sharpen_timer.timeout.connect(self.on_sharpen)
        self.sharpen_sliders, self.sharpen_values = {}, {}
        defaults = sh.Sharpen()
        for key in sh.CONTROLS:
            slider = QSlider(Qt.Horizontal, page)
            slider.setRange(*sh.RANGES[key])
            slider.setValue(getattr(defaults, key))
            slider.setToolTip(self._t("sharpen_" + key + "_tooltip"))
            value = QLabel(str(slider.value()), page)
            value.setMinimumWidth(32)
            slider.valueChanged.connect(lambda v, label=value: label.setText(str(v)))
            slider.valueChanged.connect(lambda _v: self._sharpen_live())
            row = QHBoxLayout()
            row.addWidget(slider, 1)
            row.addWidget(value)
            form.addRow(self._t("sharpen_" + key), row)
            self.sharpen_sliders[key], self.sharpen_values[key] = slider, value
        self.sharpen_method_combo.currentIndexChanged.connect(lambda _i: self._sharpen_method())
        layout.addLayout(form)
        row = QHBoxLayout()
        self.sharpen_button = self._primary(self._button("sharpen", self.on_sharpen))
        self.sharpen_remove_button = self._button("sharpen_remove", self.on_sharpen_remove)
        row.addWidget(self.sharpen_button, 1)
        row.addWidget(self.sharpen_remove_button)
        layout.addLayout(row)
        self.separate_button = self._button("separate_frequencies", self.on_separate)
        self.separate_button.setToolTip(self._t("separate_frequencies_tooltip"))
        layout.addWidget(self.separate_button)
        self._sharpen_shown = False
        self._sharpen_method()

    def _sharpen_settings(self):
        from ..imaging import sharpen as sh
        return sh.Sharpen(self.sharpen_method_combo.currentData(),
                          **{k: s.value() for k, s in self.sharpen_sliders.items()})

    def _sharpen_method(self):
        """The threshold is the unsharp mask's; a method change redraws when one is shown."""
        self.sharpen_sliders["threshold"].setEnabled(
            self.sharpen_method_combo.currentData() != "high_pass")
        self._sharpen_live()

    def _sharpen_live(self):
        if self._sharpen_shown:  # live once a sharpening is on the photo
            self._sharpen_timer.start()

    def on_sharpen(self):
        if self._job is not None:
            return
        self._clear_error()
        try:
            shown = self._ops.sharpen_apply(self._document(), self._sharpen_settings())
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        self._sharpen_shown = True
        self.result_label.setText(self._t("sharpen_done", layer=", ".join(shown) or "-"))

    def on_sharpen_remove(self):
        if self._job is not None:
            return
        self._clear_error()
        self._sharpen_timer.stop()
        try:
            removed = self._ops.sharpen_remove(self._document())
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        self._sharpen_shown = False
        self.result_label.setText(self._t("sharpen_removed" if removed else "sharpen_none"))

    def on_separate(self):
        if self._job is not None:
            return
        self._clear_error()
        try:
            group = self._ops.sharpen_separate(self._document(),
                                               self.sharpen_sliders["radius"].value())
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        self.result_label.setText(self._t("separate_done", group=group.name()))

    def _build_straighten_tab(self, page, layout):
        """GeoCalib measures the camera's tilt; the picture is turned back to level on a new
        layer (operations.straighten)."""
        intro = QLabel(self._t("straighten_intro"), page)
        intro.setWordWrap(True)
        layout.addWidget(intro)
        self.straighten_level_check = QCheckBox(self._t("straighten_level"), page)
        self.straighten_level_check.setChecked(True)
        self.straighten_level_check.setToolTip(self._t("straighten_level_tooltip"))
        layout.addWidget(self.straighten_level_check)
        self.straighten_verticals_check = QCheckBox(self._t("straighten_verticals"), page)
        self.straighten_verticals_check.setChecked(True)
        self.straighten_verticals_check.setToolTip(self._t("straighten_verticals_tooltip"))
        layout.addWidget(self.straighten_verticals_check)
        self.straighten_fill_check = QCheckBox(self._t("straighten_fill"), page)
        self.straighten_fill_check.setChecked(True)
        self.straighten_fill_check.setToolTip(self._t("straighten_fill_tooltip"))
        layout.addWidget(self.straighten_fill_check)
        self.straighten_button = self._primary(self._button("straighten", self.on_straighten))
        layout.addWidget(self.straighten_button)

    def on_straighten(self):
        """Measure the camera with GeoCalib, then straighten on a new layer, in one job."""
        level = self.straighten_level_check.isChecked()
        verticals = self.straighten_verticals_check.isChecked()
        fill = self.straighten_fill_check.isChecked()
        if not (level or verticals):
            return self._show_error(self._t("error_straighten_nothing"))

        def job(doc, engine, progress):
            camera = self._ops.straighten_measure(doc, engine=engine, settings=self._settings,
                                                  on_progress=progress)
            return self._ops.straighten_apply(doc, camera, level=level, verticals=verticals,
                                              fill=fill, seed=self._seed(), engine=engine,
                                              settings=self._settings, on_progress=progress)
        self._run("straighten", job, done=self._straightened)

    def _straightened(self, result):
        p = result.recipe.params
        lines = payload.result_lines(result.layer.name(), result.recipe_path, result.warnings,
                                     self.lang)
        key = "straighten_done_filled" if p.get("fill") else "straighten_done"
        self.result_label.setText("\n".join(lines + [self._t(
            key, roll=f"{p['roll']:+.1f}", pitch=f"{p['pitch']:+.1f}",
            zoom=round(100 * (p["zoom"] - 1)))]))

    PHOTO_FIDELITY = 0.6  # Back to photo keeps the canvas edges this strongly (SDXL union)

    def _build_photoreal_tab(self, page, layout):
        """Back to photo: the whole canvas, or the selection, repainted as one real photograph
        (operations.photoreal), so what was added or painted belongs to the photo again."""
        intro = QLabel(self._t("photoreal_intro"), page)
        intro.setWordWrap(True)
        layout.addWidget(intro)
        form = QFormLayout()
        self.photo_edit, self.photo_improve_button = self._modifier_field(
            page, form, "photo", "photoreal_description", "photoreal_description_placeholder")
        self.photo_strength = QDoubleSpinBox(page)
        self.photo_strength.setRange(*PHOTO_STRENGTH_RANGE)
        self.photo_strength.setSingleStep(0.05)
        self.photo_strength.setDecimals(2)
        self.photo_strength.setValue(DEFAULT_PHOTO_STRENGTH)
        self.photo_strength.setToolTip(self._t("photoreal_strength_tooltip"))
        form.addRow(self._t("photoreal_strength"), self.photo_strength)
        self.photo_passes = QSpinBox(page)
        self.photo_passes.setRange(*PHOTO_PASSES_RANGE)
        self.photo_passes.setValue(1)
        self.photo_passes.setToolTip(self._t("photoreal_passes_tooltip"))
        form.addRow(self._t("photoreal_passes"), self.photo_passes)
        self.photo_alternate_check = QCheckBox(self._t("photoreal_alternate"), page)
        self.photo_alternate_check.setToolTip(self._t("photoreal_alternate_tooltip"))
        layout.addLayout(form)
        layout.addWidget(self.photo_alternate_check)
        self.photo_zone_check = QCheckBox(self._t("photoreal_zone"), page)
        self.photo_zone_check.setToolTip(self._t("photoreal_zone_tooltip"))
        layout.addWidget(self.photo_zone_check)
        self._sdxl_only["photoreal"] = [self.photo_improve_button]
        self.photo_button = self._primary(self._button("back_to_photo", self.on_back_to_photo))
        layout.addWidget(self.photo_button)

    def _photo_zone(self, doc):
        """The selection as the zone when "Only in the selection" is ticked, else None."""
        if not self.photo_zone_check.isChecked():
            return None
        data = self._selection_bytes(doc)
        if data is None:
            raise _InputError("error_no_selection_zone")
        return QImage(data, doc.width(), doc.height(), doc.width(),
                      QImage.Format_Grayscale8).copy()

    def on_back_to_photo(self):
        """Back to photo, once or several passes (each on the previous result), with the tab's
        model or alternating SDXL and Klein from it: a drawing gets closer to a photo each time."""
        strength = round(self.photo_strength.value(), 2)
        first = "klein" if self._klein("photoreal") else "sdxl"
        families = photo_passes(first, self.photo_passes.value(),
                                alternate=self.photo_alternate_check.isChecked())
        self._clear_error()
        if "klein" in families and self._klein_missing:
            return self._show_error(self._t("error_klein_missing"))
        if not self.photo_edit.text().strip() and self.llm_toggle.isChecked():
            return self._describe_for_photo()  # then Back to photo again, with the description

        def job(doc, engine, progress):
            zone = self._photo_zone(doc)  # read once: every pass works on the same area
            text = self.photo_edit.text().strip()
            enhanced = self._improved_text(self.photo_edit, "_photo_enhanced") if text else None
            fidelity = (self.PHOTO_FIDELITY if wf.CONTROLNET_UNION_SDXL in self._controlnets
                        else None)
            result = None
            for index, family in enumerate(families):
                if family == "klein":  # the field's text, prepared for Klein when Klein alone runs
                    result = self._ops.to_photo_klein(
                        doc, self._ops.klein, strength=strength, zone=zone, description=text,
                        seed=self._seed(), engine=engine, settings=self._settings,
                        on_progress=progress)
                else:
                    result = self._ops.to_photo(
                        doc, strength=strength, zone=zone,
                        description=enhanced.positive if enhanced else text, fidelity=fidelity,
                        seed=self._seed(), engine=engine,
                        settings=self._settings_for("photo", doc), on_progress=progress)
                if len(families) > 1:
                    result.layer.setName(f"Back to photo (pass {index + 1} of {len(families)})")
            return result
        if "sdxl" in families and self.photo_edit.text().strip():  # SDXL reads English
            return self._prepare_modifier(self.photo_edit, "_photo_enhanced",
                                          "error_empty_prompt",
                                          lambda: self._run("back_to_photo", job),
                                          job_key="back_to_photo")
        if self._prepare_first(self.photo_edit, "_photo_enhanced_klein", self.on_back_to_photo,
                               "back_to_photo"):
            return
        self._run("back_to_photo", job)

    def _describe_for_photo(self):
        """Nothing written in "What it shows": the local vision model describes the canvas
        (subjects, colours, setting, light) into the field, then Back to photo runs with it."""
        try:
            png = self._ops.canvas_png(self._document())
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        client = self._llm_client() if callable(self._llm_client) else self._llm_client
        self._set_preparing(True, "prepare.describe", "back_to_photo")
        start_async(lambda: self._photo_describer(png, client),
                    self._guarded(self._photo_described))

    def _photo_described(self, text, error):
        try:
            self._set_preparing(False)
            text = " ".join((text or "").split()) if error is None else ""
            if not text:
                return self._show_error(self._t("error_describe_failed"))
            self.photo_edit.setText(text)
            # the vision model writes English for both models: used as it is, never re-prepared
            prepared = EnhancedPrompt(positive=text, negative="", language="en", source="user")
            self._photo_enhanced = self._photo_enhanced_klein = (text, prepared, text)
            self.on_back_to_photo()
        except RuntimeError:  # the panel was deleted while the model answered
            pass

    def _build_upscale_tab(self, page, layout):
        row = QHBoxLayout()
        self.upscale2_button = self._primary(self._button("upscale_x2", lambda: self.on_upscale(2)))
        self.upscale4_button = self._primary(self._button("upscale_x4", lambda: self.on_upscale(4)))
        row.addWidget(self.upscale2_button)
        row.addWidget(self.upscale4_button)
        layout.addLayout(row)
        self.upscale_clean_check = QCheckBox(self._t("upscale_clean"), page)
        self.upscale_clean_check.setToolTip(self._t("upscale_clean_tooltip"))
        layout.addWidget(self.upscale_clean_check)

    def _build_finish_tab(self, page, layout):
        row = QHBoxLayout()
        self.subject_edit = QLineEdit(page)
        self.subject_edit.setPlaceholderText(self._t("subject_placeholder"))
        self.find_subject_button = self._button("find_subject", self.on_find_subject)
        row.addWidget(self.subject_edit, 1)
        row.addWidget(self.find_subject_button)
        layout.addLayout(row)
        self.find_subjects_button = self._button("find_subjects", self.on_find_subjects)
        self.find_subjects_button.setToolTip(self._t("find_subjects_tooltip"))
        layout.addWidget(self.find_subjects_button)
        self.finish_tree = QTreeWidget(page)
        self.finish_tree.setHeaderHidden(True)
        self.finish_tree.setMinimumHeight(120)
        # a click picks or unpicks a subject; the union of the picked ones is the subject
        self.finish_tree.setSelectionMode(QTreeWidget.MultiSelection)
        self.finish_tree.itemSelectionChanged.connect(self._subjects_picked)
        layout.addWidget(self.finish_tree)
        self._finish_detection = None
        self.subject_label = QLabel(self._t("subject_none"), page)
        self.subject_label.setWordWrap(True)
        layout.addWidget(self.subject_label)
        colour_row = QHBoxLayout()
        self.colour_combo = QComboBox(page)
        for key in ("full", "bw", "sepia", "per_object"):
            self.colour_combo.addItem(self._t("colour_" + key), key)
        self.colour_button = self._primary(self._button("apply_colour", self.on_apply_colour))
        colour_row.addWidget(QLabel(self._t("colour"), page))
        colour_row.addWidget(self.colour_combo, 1)
        colour_row.addWidget(self.colour_button)
        layout.addLayout(colour_row)
        checks = QGridLayout()
        self.finish_checks, self.finish_strengths = {}, {}
        for i, key in enumerate(("tone", "focus", "depth_of_field", "vignette", "grain")):
            check = QCheckBox(self._t("finish_" + key), page)
            slider = QSlider(Qt.Horizontal, page)
            slider.setRange(*FINISHING_STRENGTH_RANGE)
            slider.setSingleStep(10)
            slider.setPageStep(25)
            slider.setValue(100)
            slider.setEnabled(False)  # a strength for an effect that is not made would mislead
            slider.setToolTip(self._t("finish_strength_tooltip"))
            value = QLabel("100 %", page)
            value.setMinimumWidth(48)
            slider.valueChanged.connect(lambda v, label=value: label.setText(f"{v} %"))
            check.toggled.connect(slider.setEnabled)
            self.finish_checks[key], self.finish_strengths[key] = check, slider
            checks.addWidget(check, i, 0)
            checks.addWidget(slider, i, 1)
            checks.addWidget(value, i, 2)
        checks.setColumnStretch(1, 1)
        layout.addLayout(checks)
        self.finish_button = self._primary(self._button("apply_finishing", self.on_apply_finishing))
        layout.addWidget(self.finish_button)
        self.confirm_label = QLabel("", page)
        self.confirm_label.setWordWrap(True)
        layout.addWidget(self.confirm_label)
        self.colour_combo.currentIndexChanged.connect(self._update_confirm)
        for check in self.finish_checks.values():
            check.toggled.connect(self._update_confirm)

    def _build_detect_tab(self, page, layout):
        """People, objects and their parts, found by SAM 3.1, to mark for an operation or select."""
        form = QFormLayout()
        self.detect_request_edit = QLineEdit(page)
        self.detect_request_edit.setPlaceholderText(self._t("detect_request_placeholder"))
        form.addRow(self._t("detect_request"), self.detect_request_edit)
        layout.addLayout(form)
        self.detect_button = self._primary(self._button("detect", self.on_detect))
        layout.addWidget(self.detect_button)
        self.detect_tree = QTreeWidget(page)
        self.detect_tree.setHeaderHidden(True)
        self.detect_tree.setMinimumHeight(160)
        # a click picks or unpicks an item; what is picked is coloured on the canvas
        self.detect_tree.setSelectionMode(QTreeWidget.MultiSelection)
        self.detect_tree.itemSelectionChanged.connect(self._update_preview)
        layout.addWidget(self.detect_tree)
        self.detect_clear_button = self._button("detect_clear", self.on_detect_clear)
        layout.addWidget(self.detect_clear_button)
        row = QHBoxLayout()
        self.detect_mark_buttons = {}
        for operation in ("remove", "replace", "modify"):
            button = self._button("detect_mark_" + operation,
                                  lambda checked=False, op=operation: self.on_detect_mark(op))
            self.detect_mark_buttons[operation] = button
            row.addWidget(button)
        layout.addLayout(row)
        self.detect_select_button = self._button("detect_select", self.on_detect_select)
        layout.addWidget(self.detect_select_button)

    def on_detect(self):
        """List what to look for (the vision model, the user's text or the defaults), then segment."""
        if self._job is not None:
            return
        self._clear_error()
        self.detect_tree.clear()
        self._detection = None
        self._start_detect(self.detect_request_edit.text().strip(), self._detected)

    def _start_detect(self, request, done):
        """Detect's job: the vision model lists what is in the picture (or `request`, or the
        defaults, without it), then SAM segments it; `done(detection)` receives the result."""
        if not self.llm_toggle.isChecked():
            return self._detect_job(inventory.parse_request(request) or inventory.DEFAULT_LISTING,
                                    done)
        try:
            png = self._ops.canvas_png(self._document())
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        client = self._llm_client() if callable(self._llm_client) else self._llm_client
        self._set_preparing(True, "prepare.detect", "detect")
        language = self.lang
        start_async(lambda: self._object_lister(png, client, request=request, language=language),
                    self._guarded(lambda listing, error: self._listed(listing, error, request,
                                                                      done)))

    def _listed(self, listing, error, request, done):
        try:
            self._set_preparing(False)
            if error is not None or not listing:  # the model failed: what the user typed, or defaults
                self.result_label.setText(self._t("detect_model_failed"))
                listing = inventory.parse_request(request) or inventory.DEFAULT_LISTING
            self._detect_job(listing, done)
        except RuntimeError:  # the panel was deleted while the model answered
            pass

    def _detect_job(self, listing, done):
        self._detect_labels = dict(getattr(listing, "labels", {}))
        self._run("detect", lambda doc, engine, progress: self._ops.detect(
            doc, listing, engine=engine, settings=self._settings, on_progress=progress),
            done=done)

    def _fill_tree(self, tree, detection):
        """The detected objects with their parts under them, each holding its item key."""
        tree.clear()
        widgets = {}
        labels = getattr(self, "_detect_labels", {})
        for item in detection.items:
            parent = widgets.get(item.parent)
            widget = QTreeWidgetItem([inventory.label(item.name, labels, self.lang)])
            widget.setData(0, Qt.UserRole, item.key)
            widget.setToolTip(0, "{} - x {}, y {}, {} x {} px".format(item.name, *item.bbox))
            if parent is None:
                tree.addTopLevelItem(widget)
            else:
                parent.addChild(widget)
            widgets[item.key] = widget
        tree.expandAll()

    def _detected(self, detection):
        self._detection = detection
        self._fill_tree(self.detect_tree, detection)
        key = "detect_found" if detection.items else "detect_nothing"
        self.result_label.setText(self._t(key, count=len(detection.items)))

    def _checked_masks(self):
        """The masks of the items picked in the list (each click picks or unpicks one)."""
        if self._detection is None:
            return []
        return [self._detection.masks[widget.data(0, Qt.UserRole)]
                for widget in self.detect_tree.selectedItems()]

    def _checked_names(self):
        """The names of the items picked in the list (SAM's English nouns), in list order."""
        if self._detection is None:
            return []
        names = {item.key: item.name for item in self._detection.items}
        return [names[widget.data(0, Qt.UserRole)] for widget in self.detect_tree.selectedItems()]

    def _name_removal(self):
        """What Detect picked becomes Remove's "What to remove" (Klein needs it named): more
        reliable than the vision model's guess."""
        phrase = payload.names_phrase(self._checked_names())
        if phrase:
            self.remove_what_edit.setText(phrase)

    def _update_preview(self):
        """Colour on the canvas exactly what is picked in the list (nothing when another tab
        is in front)."""
        try:
            doc = self._krita().activeDocument()
            if doc is None:
                return
            current = self._current_page()
            if current is self.tab_pages.get("detect"):
                masks = self._checked_masks()
            elif current is self.tab_pages.get("faceswap"):
                masks = self._picked_face_masks()
            elif current is self.tab_pages.get("finish"):
                masks = self._picked_subject_masks()
            elif current is self.tab_pages.get("portrait") and self._portrait_mask is not None:
                masks = [self._portrait_mask]  # the face picked, until its parts are found
            else:
                masks = []
            self._ops.show_preview(doc, masks)
        except Exception as exc:  # noqa: BLE001 - a preview never breaks the panel
            self._show_error(payload.error_message(exc, self.lang))

    def _clear_preview(self):
        try:
            doc = self._krita().activeDocument()
            if doc is not None:
                self._ops.clear_preview(doc)
        except Exception:  # noqa: BLE001 - nothing to clear
            pass

    def on_detect_clear(self):
        self.detect_tree.clearSelection()
        self._clear_preview()

    def on_detect_mark(self, operation):
        """Paint the checked items into this operation's mark and show its tab."""
        if self._job is not None:
            return
        self._clear_error()
        masks = self._checked_masks()
        if not masks:
            return self._show_error(self._t("error_detect_none"))
        if operation == "remove":
            self._name_removal()
        try:
            self._clear_preview()
            self._ops.mark_from_masks(self._document(), operation, masks)
            if "mark:" + operation in self.mask_panels:
                self._forget_refine("mark:" + operation)  # Refine starts from the new mark
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        self.detect_tree.clearSelection()
        self.show_tab(operation)
        self.result_label.setText(self._t("detect_marked", count=len(masks),
                                          operation=self._t("tab_" + operation)))

    def on_detect_select(self):
        """Make the checked items the Krita selection."""
        if self._job is not None:
            return
        self._clear_error()
        masks = self._checked_masks()
        if not masks:
            return self._show_error(self._t("error_detect_none"))
        self._name_removal()  # the selection is what Remove takes out when it has no mark
        try:
            self._document().setSelection(self._ops.detection_selection(masks))
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        self._update_area()
        self.result_label.setText(self._t("detect_selected", count=len(masks)))

    def _build_limbs_tab(self, page, layout):
        """Fix limbs: the brown mark (or a selection) on a badly made arm, leg or hand, and how it
        should be; the mark is erased and FLUX.2 Klein draws the limb anew
        (operations.klein_edit.fix_limbs)."""
        form = QFormLayout()
        mark_row = QWidget(page)
        mark_row.setLayout(self._mark_row("limbs"))
        form.addRow(mark_row)
        self.limbs_edit = QLineEdit(page)
        self.limbs_edit.setObjectName("limbs_text")
        self.limbs_edit.setPlaceholderText(self._t("limbs_text_placeholder"))
        self.limbs_edit.setToolTip(self._t("limbs_text_tooltip"))
        form.addRow(self._t("limbs_text"), self.limbs_edit)
        layout.addLayout(form)
        self.limbs_button = self._primary(self._button("fix_limbs", self.on_fix_limbs))
        layout.addWidget(self.limbs_button)

    def on_fix_limbs(self):
        self._klein_marked("limbs", "limbs", self.limbs_edit, "error_empty_limbs",
                           "error_no_mask_limbs")

    def _build_details_tab(self, page, layout):
        """Faces, hands and feet found by SAM 3.1, or the areas the user marks when the detection
        misses them, each repainted at a higher resolution."""
        mode = QHBoxLayout()
        self.details_auto_radio = QRadioButton(self._t("details_auto"), page)
        self.details_marked_radio = QRadioButton(self._t("details_marked"), page)
        self.details_auto_radio.setChecked(True)
        mode.addWidget(self.details_auto_radio)
        mode.addWidget(self.details_marked_radio)
        mode.addStretch(1)
        layout.addLayout(mode)
        row = QHBoxLayout()
        self.details_checks = {}
        for kind in DETAIL_KINDS:
            check = QCheckBox(self._t("details_" + kind), page)
            check.setChecked(True)
            self.details_checks[kind] = check
            row.addWidget(check)
        row.addStretch(1)
        layout.addLayout(row)
        form = QFormLayout()
        self.details_kind_combo = QComboBox(page)
        for kind in DETAIL_KINDS:
            self.details_kind_combo.addItem(self._t("detail_kind." + kind), kind)
        self.details_kind_label = QLabel(self._t("details_kind"), page)
        form.addRow(self.details_kind_label, self.details_kind_combo)
        mark_row = QWidget(page)
        mark_row.setLayout(self._mark_row("details"))
        self.details_mark_row = mark_row
        form.addRow(mark_row)
        self.details_strength = QDoubleSpinBox(page)
        self.details_strength.setRange(*DETAIL_STRENGTH_RANGE)
        self.details_strength.setSingleStep(0.05)
        self.details_strength.setDecimals(2)
        self.details_strength.setValue(DEFAULT_DETAIL_STRENGTH)
        self.details_strength.setToolTip(self._t("details_strength_tooltip"))
        form.addRow(self._t("details_strength"), self.details_strength)
        layout.addLayout(form)
        self.details_button = self._primary(self._button("enhance_details", self.on_enhance_details))
        layout.addWidget(self.details_button)
        self.details_marked_radio.toggled.connect(self._update_details_mode)
        self._update_details_mode()

    def _update_details_mode(self, *args):
        """Automatic: the kinds to detect. Marked: the mark, and what the marked areas are."""
        if not hasattr(self, "details_kind_combo"):
            return
        marked = self.details_marked_radio.isChecked()
        for check in self.details_checks.values():
            check.setEnabled(not marked)
        for widget in (self.details_kind_label, self.details_kind_combo, self.details_mark_row):
            widget.setVisible(marked)

    def on_enhance_details(self):
        if self.details_marked_radio.isChecked():
            return self._enhance_marked()
        kinds = [kind for kind, check in self.details_checks.items() if check.isChecked()]
        if not kinds:
            self._clear_error()
            return self._show_error(self._t("error_details_none"))
        strength = round(self.details_strength.value(), 2)
        self._run("enhance_details", lambda doc, engine, progress: self._ops.enhance_details(
            doc, kinds, strength=strength, seed=self._seed(), engine=engine,
            settings=self._edit_settings(doc), on_progress=progress), done=self._details_done)

    def _enhance_marked(self):
        kind = self.details_kind_combo.currentData()
        strength = round(self.details_strength.value(), 2)
        self._run("enhance_details", lambda doc, engine, progress: self._ops.enhance_marked(
            doc, self._mask(doc, "error_no_mask_details", "details"), kind, strength=strength,
            seed=self._seed(), engine=engine, settings=self._edit_settings(doc),
            on_progress=progress), done=self._details_done)

    def _details_done(self, result):
        counts = result.counts
        if not sum(counts.values()):
            return self.result_label.setText(self._t("details_none_found"))
        lines = [self._t("details_done", faces=counts.get("face", 0), hands=counts.get("hand", 0),
                         feet=counts.get("foot", 0))]
        if result.recipe_path:
            lines.append(self._t("result_recipe", path=str(result.recipe_path)))
        self.result_label.setText("\n".join(lines + self._model_line(result)))

    def _build_faceswap_tab(self, page, layout):
        """Every face, or only the selected ones, takes the face of a reference image (ReActor)."""
        form = QFormLayout()
        self.faceswap_reference_edit = QLineEdit(page)
        self.faceswap_reference_edit.setPlaceholderText(self._t("faceswap_reference_placeholder"))
        self.faceswap_browse_button = self._button("choose_image", self.on_choose_face_reference)
        form.addRow(self._t("faceswap_reference"),
                    self._field_row(page, self.faceswap_reference_edit, self.faceswap_browse_button))
        layout.addLayout(form)
        self.faceswap_reference_edit.setToolTip(self._t("drop_face_reference"))
        for target in (page.widget(), self.faceswap_reference_edit):
            accept_image_drops(target, lambda paths: self.faceswap_reference_edit.setText(paths[0]),
                               multiple=False)
        self.faceswap_find_button = self._button("faceswap_find", self.on_find_faces)
        self.faceswap_find_button.setToolTip(self._t("faceswap_find_tooltip"))
        layout.addWidget(self.faceswap_find_button)
        self.faceswap_faces_list = QListWidget(page)
        self.faceswap_faces_list.setSelectionMode(QAbstractItemView.MultiSelection)
        self.faceswap_faces_list.setMaximumHeight(110)
        self.faceswap_faces_list.itemSelectionChanged.connect(self._faces_picked)
        layout.addWidget(self.faceswap_faces_list)
        self._face_masks = []
        mode = QHBoxLayout()
        self.faceswap_all_radio = QRadioButton(self._t("faceswap_all"), page)
        self.faceswap_chosen_radio = QRadioButton(self._t("faceswap_chosen"), page)
        self.faceswap_selected_radio = QRadioButton(self._t("faceswap_selected"), page)
        self.faceswap_selected_radio.setToolTip(self._t("faceswap_selected_tooltip"))
        self.faceswap_all_radio.setChecked(True)
        mode.addWidget(self.faceswap_all_radio)
        mode.addWidget(self.faceswap_chosen_radio)
        mode.addWidget(self.faceswap_selected_radio)
        mode.addStretch(1)
        layout.addLayout(mode)
        self.faceswap_restore_check = QCheckBox(self._t("faceswap_restore"), page)
        self.faceswap_restore_check.setToolTip(self._t("faceswap_restore_tooltip"))
        self.faceswap_restore_check.setChecked(True)
        swap_model = QFormLayout()
        self.faceswap_model_combo = QComboBox(page)
        self.faceswap_model_combo.setToolTip(self._t("faceswap_model_tooltip"))
        self.faceswap_model_combo.currentIndexChanged.connect(self._swapper_chosen)
        swap_model.addRow(self._t("faceswap_model"), self.faceswap_model_combo)
        layout.addLayout(swap_model)
        layout.addWidget(self.faceswap_restore_check)
        self.faceswap_detail_check = QCheckBox(self._t("faceswap_detail"), page)
        self.faceswap_detail_check.setToolTip(self._t("faceswap_detail_tooltip"))
        self.faceswap_detail_check.setChecked(True)
        layout.addWidget(self.faceswap_detail_check)
        self.faceswap_tone_check = QCheckBox(self._t("faceswap_tone"), page)
        self.faceswap_tone_check.setToolTip(self._t("faceswap_tone_tooltip"))
        self.faceswap_tone_check.setChecked(True)
        layout.addWidget(self.faceswap_tone_check)
        self.faceswap_texture_check = QCheckBox(self._t("faceswap_texture"), page)
        self.faceswap_texture_check.setToolTip(self._t("faceswap_texture_tooltip"))
        self.faceswap_texture_check.setChecked(True)
        layout.addWidget(self.faceswap_texture_check)
        self._sdxl_only["faceswap"] = [self.faceswap_restore_check, self.faceswap_detail_check,
                                       self.faceswap_tone_check, self.faceswap_texture_check]
        self.faceswap_button = self._primary(self._button("swap_faces", self.on_swap_faces))
        layout.addWidget(self.faceswap_button)

    def on_find_faces(self):
        """Find every face (SAM 3.1) and list them left to right, to pick the ones to change."""
        self.faceswap_faces_list.clear()
        self._face_masks = []
        self._run("faceswap_find", lambda doc, engine, progress: self._ops.detect(
            doc, [("face", [])], engine=engine, settings=self._settings, on_progress=progress),
            done=self._faces_found)

    def _faces_found(self, detection):
        faces = sorted((item for item in detection.items if item.name == "face"),
                       key=lambda item: (item.bbox[0], item.bbox[1]))
        self._face_masks = [detection.masks[item.key] for item in faces]
        for number, item in enumerate(faces, start=1):
            entry = QListWidgetItem(self._t("faceswap_face", number=number))
            entry.setToolTip("x {}, y {}, {} x {} px".format(*item.bbox))
            self.faceswap_faces_list.addItem(entry)
        self.result_label.setText(self._t("faceswap_found", count=len(faces)))

    def _picked_face_masks(self):
        rows = sorted(self.faceswap_faces_list.row(item)
                      for item in self.faceswap_faces_list.selectedItems())
        return [self._face_masks[row] for row in rows if row < len(self._face_masks)]

    def _faces_picked(self):
        """Picking a face in the list chooses "the faces picked" and colours them on the canvas."""
        if self.faceswap_faces_list.selectedItems():
            self.faceswap_chosen_radio.setChecked(True)
        self._update_preview()

    def on_choose_face_reference(self):
        path, _ = QFileDialog.getOpenFileName(self, self._t("choose_image"),
                                              self.faceswap_reference_edit.text().strip(),
                                              payload.IMAGE_FILTER)
        if path:
            self.faceswap_reference_edit.setText(path)

    def on_swap_faces(self):
        if self._klein("faceswap"):
            return self._klein_swap_faces()
        reference = self.faceswap_reference_edit.text().strip()
        restore = self.faceswap_restore_check.isChecked()
        selected = self.faceswap_selected_radio.isChecked()
        chosen = self._picked_face_masks() if self.faceswap_chosen_radio.isChecked() else None
        detail = FACE_SWAP_DETAIL if self.faceswap_detail_check.isChecked() else None
        tone, texture = self.faceswap_tone_check.isChecked(), self.faceswap_texture_check.isChecked()

        swapper = self.faceswap_model_combo.currentData()

        def job(doc, engine, progress):
            if not self._face_swappers:
                raise _InputError("error_faceswap_missing")
            if not reference:
                raise _InputError("error_no_face_reference")
            selection = self._selection(doc, "error_no_selection_faceswap") if selected else None
            if chosen is not None:
                if not chosen:
                    raise _InputError("error_no_faces_chosen")
                selection = self._ops.detection_selection(chosen)
            return self._ops.swap_faces(doc, reference, selection=selection, restore=restore,
                                        detail=detail, tone=tone, texture=texture,
                                        swapper=swapper,
                                        seed=self._seed(), engine=engine,
                                        settings=self._edit_settings(doc), on_progress=progress)
        self._run("swap_faces", job)

    def _fill_swappers(self):
        """ReActor's swap models in the menu, HyperSwap first (sharper at 256 px), inswapper
        after; the user's choice is kept when the list comes again."""
        chosen = self.faceswap_model_combo.currentData()
        order = sorted(self._face_swappers,
                       key=lambda m: (0 if m.startswith("hyperswap") else
                                      1 if m.startswith("inswapper") else 2, m))
        self.faceswap_model_combo.blockSignals(True)
        self.faceswap_model_combo.clear()
        for model in order:
            kind = ("hyperswap" if model.startswith("hyperswap") else
                    "inswapper" if model.startswith("inswapper") else None)
            self.faceswap_model_combo.addItem(self._t("swapper." + kind) if kind else model, model)
        index = self.faceswap_model_combo.findData(chosen)
        self.faceswap_model_combo.setCurrentIndex(max(0, index))
        self.faceswap_model_combo.blockSignals(False)
        if index < 0 and order:
            self._swapper_chosen()

    def _swapper_chosen(self, _index=None):
        """HyperSwap's face is sharp: CodeFormer only smooths it (checked on a photo); inswapper's
        128 px face needs it. The user can still change the tick."""
        model = self.faceswap_model_combo.currentData() or ""
        self.faceswap_restore_check.setChecked(not model.startswith("hyperswap"))

    def _klein_swap_faces(self):
        """Change face with Klein: the reference face, limited by the selection or the faces
        picked like with ReActor."""
        self._clear_error()
        reference = self.faceswap_reference_edit.text().strip()
        selected = self.faceswap_selected_radio.isChecked()
        chosen = self._picked_face_masks() if self.faceswap_chosen_radio.isChecked() else None

        def job(doc, engine, progress):
            if not reference:
                raise _InputError("error_no_face_reference")
            selection = self._selection(doc, "error_no_selection_faceswap") if selected else None
            if chosen is not None:
                if not chosen:
                    raise _InputError("error_no_faces_chosen")
                selection = self._ops.detection_selection(chosen)
            return self._ops.klein.swap_faces(doc, reference, selection=selection,
                                              seed=self._seed(), engine=engine,
                                              settings=self._settings, on_progress=progress)
        self._klein_run("swap_faces", job)

    def _build_save_tab(self, page, layout):
        """Save every generated layer and the final image with automatic names."""
        form = QFormLayout()
        self.save_folder_edit = QLineEdit(page)
        self.save_folder_edit.setPlaceholderText(self._t("save_folder_placeholder"))
        self.save_browse_button = self._button("choose_folder", self.on_choose_save_folder)
        form.addRow(self._t("save_folder"),
                    self._field_row(page, self.save_folder_edit, self.save_browse_button))
        layout.addLayout(form)
        self.save_final_check = QCheckBox(self._t("save_final"), page)
        self.save_final_check.setChecked(True)
        layout.addWidget(self.save_final_check)
        self.save_all_button = self._primary(self._button("save_all", self.on_save_all))
        layout.addWidget(self.save_all_button)
        consolidate = QFormLayout()
        self.save_image_combo = QComboBox(page)
        self.save_image_combo.setToolTip(self._t("save_image_tooltip"))
        consolidate.addRow(self._t("save_image"), self.save_image_combo)
        layout.addLayout(consolidate)
        self.consolidate_button = self._button("consolidate", self.on_consolidate)
        self.consolidate_button.setToolTip(self._t("consolidate_tooltip"))
        layout.addWidget(self.consolidate_button)

    @staticmethod
    def _pictures_dir():
        from ..export_names import pictures_dir
        return str(pictures_dir())  # the one place that knows it (recipes, Save)

    def default_save_folder(self, doc):
        """One dated folder per save: "<Pictures>/Krita Atelier/<date time> · <document>"."""
        from datetime import datetime
        from ..export_names import save_folder
        return str(save_folder(self._pictures_dir(), doc.fileName() or doc.name(), datetime.now()))

    def _ask_save(self):
        """Images only ("images"), images and recipes ("recipes"), or None (cancelled)."""
        from PyQt5.QtWidgets import QMessageBox
        box = QMessageBox(QMessageBox.Question, self._t("save_ask_title"), self._t("save_ask"),
                          parent=self)
        images = box.addButton(self._t("save_images_only"), QMessageBox.AcceptRole)
        recipes = box.addButton(self._t("save_with_recipes"), QMessageBox.AcceptRole)
        box.addButton(QMessageBox.Cancel)
        box.setDefaultButton(images)
        box.exec_()
        clicked = box.clickedButton()
        return "images" if clicked is images else "recipes" if clicked is recipes else None

    @staticmethod
    def _has_recipes(doc):
        from ..operations.export import _recipe_files
        return bool(_recipe_files(doc.fileName()))

    def on_choose_save_folder(self):
        folder = QFileDialog.getExistingDirectory(self, self._t("choose_folder"),
                                                  self.save_folder_edit.text().strip())
        if folder:
            self.save_folder_edit.setText(folder)

    def on_save_all(self):
        """Write each generated layer and the final image as PNG with automatic names."""
        if self._job is not None:
            return
        self._clear_error()
        try:
            doc = self._document()
            folder = self.save_folder_edit.text().strip() or self.default_save_folder(doc)
            with_recipes = False
            if self._has_recipes(doc):
                answer = (self._save_asker or self._ask_save)()
                if answer is None:
                    return self.result_label.setText(self._t("save_cancelled"))
                with_recipes = answer == "recipes"
            paths = self._ops.export_all(doc, folder, include_final=self.save_final_check.isChecked())
            recipes = self._ops.export_recipes(doc, folder) if with_recipes and paths else []
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        if not paths:
            return self.result_label.setText(self._t("saved_nothing"))
        names = "\n".join(str(path).replace("\\", "/").rsplit("/", 1)[-1] for path in paths)
        lines = [self._t("saved_files", count=len(paths), folder=folder), names]
        if recipes:
            lines.append(self._t("saved_recipes", count=len(recipes)))
        self.result_label.setText("\n".join(lines))
        self._reveal(self.result_label)

    def _build_settings_tab(self, page, layout):
        """The generation parameters shared by every operation, saved to the settings file."""
        form = QFormLayout()
        self.settings_checkpoint = QLineEdit(self._config.checkpoint, page)
        self.settings_checkpoint.setToolTip(self._t("settings_checkpoint_tooltip"))
        form.addRow(self._t("settings_checkpoint"), self.settings_checkpoint)
        self.settings_auto_model = QCheckBox(self._t("settings_auto_model"), page)
        self.settings_auto_model.setToolTip(self._t("settings_auto_model_tooltip"))
        self.settings_auto_model.setChecked(self._config.auto_model)
        form.addRow("", self.settings_auto_model)
        self.settings_save_recipes = QCheckBox(self._t("settings_save_recipes"), page)
        self.settings_save_recipes.setToolTip(self._t("settings_save_recipes_tooltip"))
        self.settings_save_recipes.setChecked(self._config.save_recipes)
        form.addRow("", self.settings_save_recipes)
        self.settings_start_llm = QCheckBox(self._t("settings_start_llm"), page)
        self.settings_start_llm.setToolTip(self._t("settings_start_llm_tooltip"))
        self.settings_start_llm.setChecked(self._config.start_llm)
        form.addRow("", self.settings_start_llm)
        self.settings_steps = QSpinBox(page)
        self.settings_steps.setRange(*settings_file.STEPS_RANGE)
        self.settings_steps.setValue(self._config.steps)
        form.addRow(self._t("settings_steps"), self.settings_steps)
        self.settings_cfg = QDoubleSpinBox(page)
        self.settings_cfg.setRange(*settings_file.CFG_RANGE)
        self.settings_cfg.setDecimals(1)
        self.settings_cfg.setSingleStep(0.5)
        self.settings_cfg.setValue(self._config.cfg)
        form.addRow(self._t("settings_cfg"), self.settings_cfg)
        self.settings_sampler = QComboBox(page)
        self.settings_sampler.addItems(wf.SAMPLER_NAMES)
        self.settings_sampler.setCurrentText(self._config.sampler_name)
        form.addRow(self._t("settings_sampler"), self.settings_sampler)
        self.settings_scheduler = QComboBox(page)
        self.settings_scheduler.addItems(wf.SCHEDULER_NAMES)
        self.settings_scheduler.setCurrentText(self._config.scheduler)
        form.addRow(self._t("settings_scheduler"), self.settings_scheduler)
        self.settings_timeout = QSpinBox(page)
        self.settings_timeout.setRange(*settings_file.TIMEOUT_RANGE)
        self.settings_timeout.setSuffix(" s")
        self.settings_timeout.setValue(self._config.timeout)
        form.addRow(self._t("settings_timeout"), self.settings_timeout)
        self.settings_url = QLineEdit(self._server_url, page)
        self.settings_url.setToolTip(self._t("settings_url_tooltip"))
        form.addRow(self._t("settings_url"), self.settings_url)
        layout.addLayout(form)
        self.settings_save_button = self._primary(self._button("settings_save",
                                                               self.on_save_settings))
        layout.addWidget(self.settings_save_button)
        self.settings_status = QLabel("", page)
        self.settings_status.setWordWrap(True)
        layout.addWidget(self.settings_status)
        self.models_label = QLabel(self._t("models_unknown"), page)
        self.models_label.setWordWrap(True)
        self.models_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.models_label)

    def on_save_settings(self):
        """Validate, persist and apply the settings; the engine follows the new URL."""
        url = self.settings_url.text().strip()
        if not settings_file.valid_url(url):
            self.settings_status.setText(self._t("settings_bad_url"))
            return
        candidate = settings_file.Settings(
            checkpoint=self.settings_checkpoint.text().strip() or self._config.checkpoint,
            auto_model=self.settings_auto_model.isChecked(),
            steps=self.settings_steps.value(), cfg=round(self.settings_cfg.value(), 2),
            sampler_name=self.settings_sampler.currentText(),
            scheduler=self.settings_scheduler.currentText(),
            timeout=self.settings_timeout.value(), server_url=url,
            save_recipes=self.settings_save_recipes.isChecked(),
            start_llm=self.settings_start_llm.isChecked())
        try:
            written = settings_file.save(candidate, self._config_path)
        except OSError as exc:
            self.settings_status.setText(self._t("settings_save_failed", detail=str(exc)))
            return
        self._config, self._settings = candidate, candidate.operation_settings()
        if url != self._server_url:
            self._server_url = url
            self._engine = self._engine_factory(base_url=url)
            self.thumbnail_grid.use_engine(self._engine)
            self.check_server()
        self._update_estimate()
        self._show_models()
        self.settings_status.setText(self._t("settings_saved", path=str(written)))

    # ----- model per style -----
    def _list_models(self):
        controlnets = self._engine.controlnets() if hasattr(self._engine, "controlnets") else []
        swappers = self._engine.face_swappers() if hasattr(self._engine, "face_swappers") else []
        klein = self._engine.klein_missing() if hasattr(self._engine, "klein_missing") else None
        return self._engine.checkpoints(), controlnets, swappers, klein

    def _models_listed(self, listed, error):
        try:
            if error is None and listed and listed[0]:
                self._checkpoints, self._controlnets = list(listed[0]), list(listed[1])
            if error is None and listed and len(listed) > 2:  # known even without checkpoints
                self._face_swappers = list(listed[2])
                self._fill_swappers()
            if error is None and listed and len(listed) > 3 and listed[3] is not None:
                self._klein_missing = list(listed[3])
                self._show_klein()
            self._show_models()
            self._update_people_model()
        except RuntimeError:  # the panel was deleted while the server answered
            pass

    def _show_models(self):
        """Which checkpoint each kind of request uses now (Settings tab)."""
        if not self._config.auto_model:
            return self.models_label.setText(self._t("models_off", model=self._settings.checkpoint))
        if not self._checkpoints:
            return self.models_label.setText(self._t("models_unknown"))
        chosen = {family: model_choice.choose_checkpoint(family, self._checkpoints,
                                                          self._settings.checkpoint)
                  for family in model_choice.FAMILIES}
        self.models_label.setText(self._t("models_by_style", **chosen))

    def _update_people_model(self):
        """The people-painting option is usable only when its model is installed."""
        installed = model_choice.people_checkpoint(self._checkpoints) is not None
        self.technique_people_model.setEnabled(installed)
        self.technique_people_model.setToolTip(self._t(
            "technique_people_model_tooltip" if installed else "technique_people_model_missing"))

    def _people_checkpoint(self, family):
        """The model that paints the people of a painting technique, or None (off, missing, or a
        photo or anime technique)."""
        if family != "art" or not self.technique_people_model.isChecked():
            return None
        return model_choice.people_checkpoint(self._checkpoints)

    def _fidelity(self):
        """The canvas-edge strength for a technique, or None when it is off or the SDXL union
        ControlNet is not installed (the technique then repaints without it)."""
        value = round(self.technique_fidelity.value(), 2)
        if not value or wf.CONTROLNET_UNION_SDXL not in self._controlnets:
            return None
        return value

    @staticmethod
    def _doc_key(doc):
        try:
            return doc.fileName() or doc.name()
        except Exception:  # noqa: BLE001 - a document without a name gets no memory
            return None

    def _settings_for(self, family, doc=None):
        """The settings of a job of `family`: its installed checkpoint when the model is chosen by
        style (Settings tab), else the configured one. The family is remembered for `doc`, so later
        edits of a painted canvas keep its model."""
        if doc is not None:
            self._doc_family[self._doc_key(doc)] = family
        if not self._config.auto_model:
            return self._settings
        checkpoint = model_choice.choose_checkpoint(family, self._checkpoints,
                                                    self._settings.checkpoint)
        # a turbo model brings its own steps, CFG and sampler (the Settings tab's would burn it)
        return replace(self._settings, checkpoint=checkpoint,
                       **model_choice.sampler_profile(checkpoint))

    def _edit_settings(self, doc, text=""):
        """Settings for an edit of the canvas: anime or painting words in its text decide, else the
        family of the document's last generation or technique, else photo."""
        family = model_choice.family_for((), text)
        if family == "photo":
            family = self._doc_family.get(self._doc_key(doc), "photo")
        return self._settings_for(family)

    @staticmethod
    def _primary(button):
        """The run button of a tab: the default action, drawn larger than the helpers."""
        button.setDefault(True)
        button.setMinimumHeight(30)
        font = button.font()
        font.setBold(True)
        button.setFont(font)
        return button

    @staticmethod
    def _field_row(parent, field, button):
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(field)
        row.addWidget(button)
        return row

    def _mark_row(self, operation):
        """This operation's "Mark with brush" and "Clear mark" buttons, with its own layer/colour,
        and the line saying which area (mark or selection) the operation will use."""
        column = QVBoxLayout()
        row = QHBoxLayout()
        if operation in MARK_PANEL_OPERATIONS:  # the shared mask panel; its Add is the brush
            panel = self._masks_panel(
                self, "mark:" + operation,
                [(operation, self._t(MARK_LABELS.get(operation, "tab_" + operation)),
                  MARK_COLOUR_NAMES[operation], MARK_COLORS[operation],
                  "mark_brush")], "mark_tooltip", None,
                lambda pressed, op=operation: self._mark_compare(op, pressed),
                lambda _key, mode, op=operation: self._mark_edit(op, mode), show_toggle=False)
            self.mark_panels[operation] = panel
            column.addWidget(panel)
            mark = panel.add_buttons[operation]
        else:
            mark = self._button("mark_brush", lambda: self.on_mark(operation))
        mark.setToolTip(self._t("mark_add_tooltip" if operation == "add" else "mark_tooltip"))
        clear = self._button("clear_mark", lambda: self.on_clear_mark(operation))
        from_selection = self._button("selection_to_mark",
                                      lambda: self.on_selection_to_mark(operation))
        from_selection.setToolTip(self._t("selection_to_mark_tooltip"))
        self.mark_buttons[operation] = mark
        self.clear_mark_buttons[operation] = clear
        self.selection_mark_buttons[operation] = from_selection
        if operation not in MARK_PANEL_OPERATIONS:
            row.addWidget(mark)
        row.addWidget(clear)
        row.addWidget(from_selection)
        column.addLayout(row)
        area = QLabel(self)
        area.setWordWrap(True)
        area.setStyleSheet("font-style: italic;")  # theme text colour: palette(mid) vanished on dark themes
        self.area_labels[operation] = area
        column.addWidget(area)
        return column

    def _current_tab(self):
        page = self._current_page()
        return next((key for key, tab in self.tab_pages.items() if tab is page), None)

    def _update_area(self):
        """Say in the shown marked tab whether its mark or the active selection (e.g. from Detect
        -> Make it the selection) will be used; a painted mark wins over the selection."""
        key = self._current_tab()
        for operation in TAB_MARKS.get(key, (key,)):
            label = self.area_labels.get(operation)
            if label is None:
                continue
            try:
                doc = self._krita().activeDocument()
                if doc is None:
                    label.setText("")
                    continue
                has_selection = self._ops.active_selection(doc) is not None
                has_mark = self._ops.mark_bbox(doc, operation) is not None
            except Exception:  # noqa: BLE001 - a status line never breaks the panel
                label.setText("")
                continue
            canvas = operation == "modify" and self._klein("modify")  # Klein edits the canvas
            label.setText(self._t(payload.area_source(has_mark, has_selection,
                                                      canvas_fallback=canvas)))

    def enterEvent(self, event):
        """Back from the canvas (a new selection or brush strokes): refresh the area line."""
        self._update_area()
        super().enterEvent(event)

    def show_tab(self, key):
        """Bring an operation's section, and its group, to the front (docker and tests)."""
        group = self._group_of[key]
        self.tabs.setCurrentIndex(self.group_keys.index(group))
        inner = self.group_tabs[group]
        if inner is not None:
            inner.setCurrentWidget(self.tab_pages[key])
        self._update_area()  # also when the section was already in front (no change signal)

    def _update_style(self, *args):
        self.use_techniques_check.setEnabled(self.painting_radio.isChecked())
        self._update_estimate()

    # ----- references -----
    def add_reference(self, path, weight=payload.DEFAULT_REFERENCE_WEIGHT):
        row = QWidget(self)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        name = QLabel(str(path).replace("\\", "/").rsplit("/", 1)[-1], row)
        name.setToolTip(str(path))
        spin = QDoubleSpinBox(row)
        spin.setRange(*payload.REFERENCE_WEIGHT_RANGE)
        spin.setSingleStep(0.05)
        spin.setDecimals(2)
        spin.setValue(weight)
        spin.setToolTip(self._t("reference_weight"))
        remove = QPushButton(self._t("remove_reference"), row)
        entry = (str(path), spin, remove, row)
        remove.clicked.connect(lambda: self._remove_reference(entry))
        role = QComboBox(row)
        for key in payload.REFERENCE_ROLES:
            role.addItem(self._t("reference_role_" + key), key)
        role.setToolTip(self._t("reference_role"))
        region = QCheckBox(self._t("reference_region"), row)
        region.setToolTip(self._t("reference_region_tooltip"))
        options = {"role": role, "region": region, "mask": None}
        role.currentIndexChanged.connect(lambda *_: self._reference_role_changed(options))
        region.toggled.connect(lambda checked: self._reference_region_toggled(options, checked))
        for widget in (name, role, spin, region, remove):
            layout.addWidget(widget)
        self._references_layout.addWidget(row)
        self.reference_widgets.append(entry)
        self.reference_options[row] = options

    def _remove_reference(self, entry):
        self.reference_widgets.remove(entry)
        self.reference_options.pop(entry[3], None)
        entry[3].setParent(None)
        entry[3].deleteLater()

    def _reference_role_changed(self, options):
        """Only the IP-Adapter roles can be limited to a region."""
        allowed = options["role"].currentData() in payload.REGION_ROLES
        if not allowed:
            options["region"].setChecked(False)
        options["region"].setEnabled(allowed)

    def _reference_region_toggled(self, options, checked):
        """Ticking keeps the current selection as the row's region; no selection, no region."""
        options["mask"] = None
        if not checked:
            return
        self._clear_error()
        try:
            doc = self._document()
            mask = self._ops.selection_image(doc)
            if mask is None:
                raise _InputError("error_no_reference_region")
        except _InputError as exc:
            options["region"].blockSignals(True)
            options["region"].setChecked(False)
            options["region"].blockSignals(False)
            return self._show_error(self._t(exc.key))
        options["mask"] = mask

    def reference_rows(self):
        return [(path, spin.value()) for path, spin, _, _ in self.reference_widgets]

    def reference_entries(self):
        """(path, weight, role, region mask or None) for each reference row."""
        entries = []
        for path, spin, _, row in self.reference_widgets:
            options = self.reference_options[row]
            entries.append((path, spin.value(), options["role"].currentData(), options["mask"]))
        return entries

    def _mood(self):
        """The mood phrases of the References tab, as extra operation arguments (none when empty,
        so the operations are called exactly as before)."""
        mood = " ".join(self.mood_edit.text().split())
        return {"mood": mood} if mood else {}

    def on_describe_mood(self):
        paths = [path for path, _ in self.reference_rows()]
        if not paths:
            return self._show_error(self._t("error_no_references"))
        describer = self._mood_describer
        if describer is None:
            from ..vision.analyze import describe_mood as describer
        client = self._llm_client() if callable(self._llm_client) else self._llm_client
        self._clear_error()
        self.describe_mood_button.setEnabled(False)
        self.result_label.setText(self._t("describing_mood"))
        start_async(lambda: describer(paths, client=client), self._mood_described)

    def _mood_described(self, mood, error):
        try:
            self.describe_mood_button.setEnabled(True)
            self.result_label.setText("")
            if error is not None or not mood:
                return self._show_error(payload.error_message(error or RuntimeError("no mood"),
                                                              self.lang))
            self.mood_edit.setText(mood)
        except RuntimeError:  # the panel was deleted while the model answered
            pass

    def on_choose_references(self):
        paths, _ = QFileDialog.getOpenFileNames(self, self._t("choose_references"), "",
                                                payload.IMAGE_FILTER)
        self.add_references(paths)

    def add_references(self, paths):
        """A reference row for each image path (chosen in the dialog or dropped on the tab)."""
        for path in paths:
            self.add_reference(path)

    # ----- inputs -----
    def _style(self):
        """Generation style of the create tab: photorealism or a drawing or painting."""
        return "painting" if self.painting_radio.isChecked() else "photo"

    def _chosen(self):
        """The painters and styles chosen in their tab, as (catalog id, weight)."""
        return [(item_id, weight) for item_id, weight in self.catalog_picker.chosen()]

    def _techniques(self):
        """The techniques generation uses: the chosen ones when a drawing or painting asks for them."""
        if self._style() == "painting" and self.use_techniques_check.isChecked():
            return self._chosen()
        return []

    def _prompt(self, required=True):
        text = self.prompt_edit.toPlainText().strip()
        if required and not text:
            raise _InputError("error_empty_prompt")
        return text

    def _seed(self):
        try:
            return payload.parse_seed(self.seed_edit.text())
        except ValueError:
            raise _InputError("error_invalid_seed") from None

    def _document(self):
        doc = self._krita().activeDocument()
        if doc is None:
            raise _InputError("error_no_document")
        return doc

    def _mask(self, doc, missing_key, operation):
        """This operation's painted mark, else the active selection (operations.mark); the pieces
        touched with Touch to remove go out of the mark first, for every job."""
        if "mark:" + operation in self.mask_panels:
            self._apply_picks("mark:" + operation)
        selection = self._ops.mask_selection(doc, operation)
        if selection is None:
            raise _InputError(missing_key)
        if operation == "remove" and self.remove_shadow_check.isChecked():
            return self._ops.remove_with_shadow(doc, selection,
                                                self.remove_light_combo.currentData())
        return selection

    def _has_text(self, field, empty_key):
        if field.text().strip():
            return True
        self._show_error(self._t(empty_key))
        return False

    def _has_mask(self, missing_key, operation):
        """Say at once that a mark or selection is missing, before any job or slow translation
        (the same message whichever model runs it)."""
        self._clear_error()
        try:
            if self._ops.mask_selection(self._document(), operation) is None:
                raise _InputError(missing_key)
        except _InputError as exc:
            self._show_error(self._t(exc.key))
            return False
        return True

    def _has_place(self):
        """Add object needs its mark or a selection; said before any slow translation."""
        self._clear_error()
        try:
            doc = self._document()
            if self._ops.mark_bbox(doc, "add") is None:
                self._selection(doc, "error_no_selection_add")
        except _InputError as exc:
            self._show_error(self._t(exc.key))
            return False
        return True

    def _selection(self, doc, missing_key):
        selection = self._ops.active_selection(doc)
        if selection is None:
            raise _InputError(missing_key)
        return selection

    # ----- actions -----
    def on_enhance(self):
        self._clear_error()
        if self.llm_toggle.isChecked():
            return self._enhance_with_llm()
        try:
            enhanced = self._enhance(self._prompt(), self._style(), self._techniques())
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        self._show_enhanced(enhanced)

    def _enhance_with_llm(self):
        """The local model is slow: enhance off the GUI thread and show the result when it returns."""
        try:
            prompt, style, techniques = self._prompt(), self._style(), self._techniques()
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        client = self._llm_client() if callable(self._llm_client) else self._llm_client
        self.enhance_button.setEnabled(False)
        self.result_label.setText(self._t("enhancing"))
        start_async(lambda: enhance_with_llm(prompt, style, techniques, client=client),
                    self._llm_enhanced)

    def _modifier(self, key):
        return {
            "replace": (self.replace_edit, self.replace_improve_button, "error_empty_replace",
                        "_replace_enhanced"),
            "modify": (self.modify_edit, self.modify_improve_button, "error_empty_modify",
                       "_modify_enhanced"),
            "add": (self.object_edit, self.object_improve_button, "error_empty_object",
                    "_object_enhanced"),
            "expand": (self.expand_edit, self.expand_improve_button, "error_empty_prompt",
                       "_expand_enhanced"),
            "photo": (self.photo_edit, self.photo_improve_button, "error_empty_prompt",
                      "_photo_enhanced"),
        }[key]

    # the tab whose model menu decides how each modifier's text is prepared
    MODIFIER_TABS = {"replace": "replace", "modify": "modify", "add": "add", "expand": "expand",
                     "photo": "photoreal"}

    def _modifier_kind(self, key):
        """("klein", its own store suffix) when the modifier's tab runs on Klein, else SDXL's."""
        return ("klein", "_klein") if self._klein(self.MODIFIER_TABS[key]) else ("sdxl", "")

    def _preparer(self, kind, text, style, client, about=""):
        """The local model's preparation of `text` for SDXL, FLUX.2 Klein (about `about`, e.g.
        "the new hairstyle") or a SAM 3 concept."""
        if kind == "klein":
            return lambda: prepare_for_klein(text, client=client, about=about)
        if kind == "concept":
            return lambda: prepare_concept(text, client=client)
        return lambda: enhance_with_llm(text, style, client=client)

    def on_improve(self, key):
        """Translate and improve a modifier's text with the local model or the rules, for the
        model its tab runs on (FLUX.2 Klein's own phrasing, or SDXL's)."""
        field, button, empty_key, store = self._modifier(key)
        kind, suffix = self._modifier_kind(key)
        store += suffix
        self._clear_error()
        text = field.text().strip()
        if not text:
            return self._show_error(self._t(empty_key))
        if self.llm_toggle.isChecked():
            client = self._llm_client() if callable(self._llm_client) else self._llm_client
            button.setEnabled(False)
            self.result_label.setText(self._t("improving"))
            start_async(self._preparer(kind, text, "photo", client),
                        lambda enhanced, error: self._improved(field, button, store, enhanced,
                                                               error, kind))
            return
        try:  # Klein has no rules: without the model its words stay as written
            enhanced = (self._enhance(text, "photo", ()) if kind == "sdxl"
                        else EnhancedPrompt(text, "", detect_language(text), [], "user"))
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        self._improved(field, button, store, enhanced, None, kind)

    def _improved(self, field, button, store, enhanced, error, kind="sdxl"):
        try:
            button.setEnabled(True)
            if error is not None or enhanced is None:
                return self._show_error(payload.error_message(error or RuntimeError("no answer"), self.lang))
            self._apply_improved(field, store, enhanced, field.text(), kind)
        except RuntimeError:  # the panel was deleted while the model answered
            pass

    def _apply_improved(self, field, store, enhanced, original, kind="sdxl"):
        field.setText(enhanced.positive)
        setattr(self, store, (enhanced.positive, enhanced, original))
        if kind != "sdxl":  # Klein and SAM 3 have no rule-based enhancer: the words are kept
            kept = enhanced.source != "llm"
            self.notice_label.setText(self._t("notice_text_kept"))
            self.notice_label.setVisible(kept)
            if not kept:
                self.result_label.setText(self._t("text_prepared"))
            return
        fallback = self.llm_toggle.isChecked() and enhanced.source != "llm"
        untranslated = enhanced.source != "llm" and detect_language(original) != "en"
        self.notice_label.setText(self._t("notice_llm_fallback" if fallback else "notice_not_english"))
        self.notice_label.setVisible(fallback or untranslated)
        self.result_label.setText(self._t("enhanced_with",
                                          engine="llm" if enhanced.source == "llm" else "rules"))

    def _prepare_modifier(self, field, store, empty_key, then, style="photo", job_key=None,
                          kind="sdxl", about=""):
        """Prepare a free text before its job when the user did not press Improve: translated
        when needed and improved for SDXL (`kind` "sdxl"), FLUX.2 Klein ("klein") or a SAM 3
        concept ("concept").

        With the local model on this runs off the GUI thread; without it the rules improve an
        SDXL text (the non-English notice stays visible) and Klein and SAM 3 take the words as
        written. An empty text is an error with `empty_key`, else the job runs without it. When
        the text is already prepared, the job starts at once."""
        text = field.text().strip()
        if not text:
            return self._show_error(self._t(empty_key)) if empty_key else then()
        if self._improved_text(field, store) is not None:
            return then()
        if self.llm_toggle.isChecked():
            client = self._llm_client() if callable(self._llm_client) else self._llm_client
            self._set_preparing(True, "prepare.translate", job_key)
            start_async(self._preparer(kind, text, style, client, about),
                        self._guarded(lambda enhanced, error: self._after_prepare(
                            field, store, then, text, enhanced, error, kind)))
            return
        if kind != "sdxl":
            return then()
        try:
            enhanced = self._enhance(text, style, ())
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        self._after_prepare(field, store, then, text, enhanced, None)

    def _prepare_first(self, field, store, again, job_key, kind="klein", about=""):
        """True while the local model prepares `field` for a Klein job (or a SAM 3 concept):
        `again` runs the action once more with the prepared text. False when there is nothing to
        prepare (empty, already prepared or kept, or the local model off)."""
        if (not field.text().strip() or not self.llm_toggle.isChecked()
                or self._improved_text(field, store) is not None):
            return False
        self._prepare_modifier(field, store, None, again, job_key=job_key, kind=kind, about=about)
        return True

    def _after_prepare(self, field, store, then, original, enhanced, error, kind="sdxl"):
        try:
            self._set_preparing(False)
            if error is not None or enhanced is None:
                return self._show_error(payload.error_message(error or RuntimeError("no answer"), self.lang))
            self._apply_improved(field, store, enhanced, original, kind)
            if self._confirm_translation("field", field, store, original, enhanced, then):
                return
            then()
        except RuntimeError:  # the panel was deleted while the model answered
            pass

    def _confirm_translation(self, kind, field, store, original, enhanced, then):
        """A job is about to use a text the local model prepared: show the user's text and the
        prepared one and wait for the user the first time, whatever the language, as long as
        the model changed it."""
        if enhanced.source != "llm" or " ".join(enhanced.positive.split()) == " ".join(
                original.split()):
            return False
        job = self._last_prep_job
        self._pending_translation = (kind, field, store, original, enhanced, then)
        self.translation_original.setText(self._t("translation_original", text=original))
        self.translation_text.setText(self._t("translation_text", text=enhanced.positive))
        self.translation_box.show()
        self._set_preparing(True, "prepare.confirm", job)
        self._reveal(self.translation_box)
        return True

    def on_use_translation(self):
        pending = self._pending_translation
        if pending is None:
            return
        kind, field, store, original, enhanced, then = pending
        self._pending_translation = None
        self.translation_box.hide()
        self._set_preparing(False)
        if kind == "prompt":
            then(enhanced)
        else:
            then()

    def on_keep_text(self):
        """Run the job with the user's own words and remember that choice for this exact text."""
        pending = self._pending_translation
        if pending is None:
            return
        kind, field, store, original, enhanced, then = pending
        self._pending_translation = None
        self.translation_box.hide()
        self._set_preparing(False)
        original = original.strip()
        kept = EnhancedPrompt(positive=original, negative=enhanced.negative,
                              language=enhanced.language, warnings=[], source="user")
        if kind == "prompt":  # the positive field holds the user's words: used as they are
            self.positive_edit.setPlainText(original)
            self._last_enhanced = kept
            return then(kept)
        field.setText(original)
        setattr(self, store, (original, kept, original))
        self.notice_label.hide()
        then()

    def on_edit_translation(self):
        pending = self._pending_translation
        if pending is None:
            return
        kind, field, store, original, enhanced, then = pending
        self._pending_translation = None
        self.translation_box.hide()
        self._set_preparing(False)
        if kind == "field":  # keep the translation in the field so the user can correct it
            setattr(self, store, (field.text().strip(), enhanced, original))
        field.setFocus()

    def _set_preparing(self, flag, stage=None, job_key=None):
        """Lock the actions while the local model prepares a job. With a `stage` the progress bar
        runs from the click (busy, with what is being prepared) and Cancel drops the preparation."""
        for button in self.action_buttons:
            button.setEnabled(not flag)
        self.cancel_button.setEnabled(bool(flag and stage))
        if flag and stage:
            self._stage_index = -1
            waiting = stage == "prepare.confirm"  # the user's turn: nothing runs, so no moving bar
            self.progress_bar.setRange(0, 0)
            self.progress_bar.setVisible(not waiting)
            self.progress_label.setStyleSheet("color: #d35400; font-weight: bold;" if waiting else "")
            self.progress_label.setText(self._t(stage))
            self.progress_label.show()
            self._prep_job = job_key or getattr(self, "_prep_job", None)
            self._last_prep_job = self._prep_job
            if self._prep_job:
                self.job_label.setText(self._t("job_preparing", job=self._t(self._prep_job)))
        elif not flag and self._job is None:
            self._prep_job = None
            self._reset_progress()
            self.job_label.setText(self._t("job_idle"))

    def _guarded(self, callback):
        """`callback` for an async answer, dropped when Cancel ran since it was asked."""
        token = self._prep_token

        def deliver(*args):
            if token == self._prep_token:
                callback(*args)
        return deliver

    def _reveal(self, widget):
        """Scroll every enclosing scroll area (the docker's) so `widget` is on screen."""
        parent = widget.parentWidget()
        while parent is not None:
            if isinstance(parent, QScrollArea):
                parent.ensureWidgetVisible(widget)
            parent = parent.parentWidget()

    def _improved_text(self, field, store):
        entry = getattr(self, store, None)
        return entry[1] if entry is not None and entry[0] == field.text().strip() else None

    def _original_text(self, field, store):
        entry = getattr(self, store, None)
        return entry[2] if entry is not None and entry[0] == field.text().strip() else None

    def _llm_enhanced(self, enhanced, error):
        try:
            self.enhance_button.setEnabled(True)
            if error is not None or enhanced is None:
                return self._show_error(payload.error_message(error or RuntimeError("no answer"), self.lang))
            self._show_enhanced(enhanced)
            self.result_label.setText(self._t("enhanced_with",
                                              engine="llm" if enhanced.source == "llm" else "rules"))
        except RuntimeError:  # the panel was deleted while the model answered
            pass

    def _enhance_key(self):
        return self._prompt(), self._style(), tuple(tuple(t) for t in self._techniques())

    def _show_enhanced(self, enhanced):
        self.positive_edit.setPlainText(enhanced.positive)
        self.negative_edit.setPlainText(enhanced.negative)
        fallback = self.llm_toggle.isChecked() and enhanced.source != "llm"
        self.notice_label.setText(self._t("notice_llm_fallback" if fallback else "notice_not_english"))
        self.notice_label.setVisible(bool(enhanced.warnings) or fallback)
        self._enhanced_for, self._last_enhanced = self._enhance_key(), enhanced

    def _enhanced_prompt(self):
        """The positive/negative fields as edited by the user, as long as the prompt, style and
        techniques are still the ones they were enhanced from; otherwise enhance again."""
        key = self._enhance_key()
        if key == getattr(self, "_enhanced_for", None) and self.positive_edit.toPlainText().strip():
            last = self._last_enhanced
            return EnhancedPrompt(positive=self.positive_edit.toPlainText().strip(),
                                  negative=self.negative_edit.toPlainText().strip(),
                                  language=last.language, warnings=list(last.warnings),
                                  source="user")
        enhanced = self._enhance(key[0], key[1], self._techniques())
        self._show_enhanced(enhanced)
        return enhanced

    def on_generate(self):
        if self._klein("create"):
            if not self._prompt(required=False):
                return self._show_error(self._t("error_empty_prompt"))
            if self._prepare_first(_PlainField(self.prompt_edit), "_prompt_klein",
                                   self.on_generate, "generate", about="the picture to create"):
                return
            return self._klein_generate()

        def job(enhanced):
            def run(doc, engine, progress):
                prompt, techniques = self._prompt(), self._techniques()
                family = model_choice.family_for(techniques, prompt)
                if family == "photo" and self._style() == "painting":
                    family = "art"  # a drawing or painting never takes the photographic model
                settings = self._settings_for(family, doc)
                return self._ops.generate(
                    doc, prompt, style=self._style(), techniques=techniques,
                    references=payload.reference_payload(self.reference_entries()),
                    seed=self._seed(), enhanced=enhanced, engine=engine, settings=settings,
                    on_progress=progress,
                    analysis=self._analysis_payload(), interview=self._interview_section,
                    **self._mood())
            self._run("generate", run)
        self._prepare_prompt(job)

    def _prepare_prompt(self, then):
        """Translate/improve the main prompt before a job when the fields are stale."""
        try:
            prompt, style, techniques = self._prompt(), self._style(), self._techniques()
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        key = self._enhance_key()
        if key == getattr(self, "_enhanced_for", None) and self.positive_edit.toPlainText().strip():
            last = self._last_enhanced
            return then(EnhancedPrompt(positive=self.positive_edit.toPlainText().strip(),
                                       negative=self.negative_edit.toPlainText().strip(),
                                       language=last.language, warnings=list(last.warnings),
                                       source="user"))
        if self.llm_toggle.isChecked():
            client = self._llm_client() if callable(self._llm_client) else self._llm_client
            self._set_preparing(True, "prepare.translate", "generate")
            start_async(lambda: enhance_with_llm(prompt, style, techniques, client=client),
                        self._guarded(lambda enhanced, error: self._prompt_ready(
                            enhanced, error, then, prompt)))
            return
        try:
            enhanced = self._enhance(prompt, style, techniques)
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        self._prompt_ready(enhanced, None, then, prompt)

    def _prompt_ready(self, enhanced, error, then, original=""):
        try:
            self._set_preparing(False)
            if error is not None or enhanced is None:
                return self._show_error(payload.error_message(error or RuntimeError("no answer"), self.lang))
            self._show_enhanced(enhanced)
            if self._confirm_translation("prompt", self.prompt_edit, None, original, enhanced, then):
                return
            then(enhanced)
        except RuntimeError:  # the panel was deleted while the model answered
            pass

    def on_remove(self):
        if not self._has_mask("error_no_selection_remove", "remove"):
            return
        if (self._klein("remove") and self.remove_fill_check.isChecked()
                and not self.remove_fill_with_edit.text().strip()):
            # nothing named: Klein erases the mark with erase-v1 when it is installed, else
            # Clean up's MAT/LaMa fill continues the surroundings (Klein kept the flat grey patch
            # as an object on a real photo)
            def unnamed(doc, engine, progress):
                selection = self._mask(doc, "error_no_selection_remove", "remove")
                if self._ops.klein.can_erase(engine):
                    return self._ops.klein.edit_marked(
                        doc, selection, "remove", "", fill=True, seed=self._seed(),
                        engine=engine, settings=self._settings, on_progress=progress)
                return self._ops.cleanup(
                    doc, selection, seed=self._seed(), engine=engine, settings=self._settings,
                    on_progress=progress, fill=self.cleanup_fill_combo.currentData(),
                    operation="remove", layer=REMOVED_LAYER)
            return self._run("remove_object", unnamed)
        if self._klein("remove") and self.remove_fill_check.isChecked():
            self._clear_error()  # what goes there is named: the mark is covered and Klein fills it
            if self._prepare_first(self.remove_fill_with_edit, "_remove_fill_klein",
                                   self.on_remove, "remove_object",
                                   about="what fills the removed area"):
                return
            return self._klein_run("remove_object", lambda doc, engine, progress:
                                   self._ops.klein.edit_marked(
                                       doc, self._mask(doc, "error_no_selection_remove", "remove"),
                                       "remove", self.remove_fill_with_edit.text().strip(),
                                       fill=True, references=self._klein_refs(),
                                       seed=self._seed(), engine=engine, settings=self._settings,
                                       on_progress=progress))
        if self._klein("remove"):
            if not self.remove_what_edit.text().strip() and self.llm_toggle.isChecked():
                return self.on_describe_marked(then=self.on_remove)  # name it, then remove
            return self._klein_marked("remove", "remove_object", self.remove_what_edit,
                                      "error_empty_remove_klein", "error_no_selection_remove")
        self._run("remove_object", lambda doc, engine, progress: self._ops.remove(
            doc, self._mask(doc, "error_no_selection_remove", "remove"), seed=self._seed(),
            engine=engine, settings=self._edit_settings(doc), on_progress=progress))

    def on_replace(self):
        if self._klein("replace"):
            return self._klein_marked("replace", "replace", self.replace_edit,
                                      "error_empty_replace", "error_no_mask_replace")

        def job(doc, engine, progress):
            prompt = self.replace_edit.text().strip()
            if not prompt:
                raise _InputError("error_empty_replace")
            return self._ops.replace(doc, self._mask(doc, "error_no_mask_replace", "replace"), prompt,
                                     seed=self._seed(), engine=engine,
                                     settings=self._edit_settings(doc, prompt),
                                     on_progress=progress,
                                     enhanced=self._improved_text(self.replace_edit, "_replace_enhanced"),
                                     original_prompt=self._original_text(self.replace_edit,
                                                                         "_replace_enhanced"))
        if self._has_text(self.replace_edit, "error_empty_replace") and self._has_mask("error_no_mask_replace", "replace"):
            self._prepare_modifier(self.replace_edit, "_replace_enhanced", "error_empty_replace",
                                   lambda: self._run("replace", job), job_key="replace")

    def on_modify(self):
        if self._klein("modify"):
            return self._klein_marked("modify", "modify", self.modify_edit, "error_empty_modify",
                                      "error_no_mask_modify")

        def job(doc, engine, progress):
            prompt = self.modify_edit.text().strip()
            if not prompt:
                raise _InputError("error_empty_modify")
            return self._ops.modify(doc, self._mask(doc, "error_no_mask_modify", "modify"), prompt,
                                    strength=round(self.modify_strength.value(), 2), seed=self._seed(),
                                    engine=engine, settings=self._edit_settings(doc, prompt),
                                    on_progress=progress,
                                    enhanced=self._improved_text(self.modify_edit, "_modify_enhanced"),
                                    original_prompt=self._original_text(self.modify_edit,
                                                                        "_modify_enhanced"))
        if self._has_text(self.modify_edit, "error_empty_modify") and self._has_mask("error_no_mask_modify", "modify"):
            self._prepare_modifier(self.modify_edit, "_modify_enhanced", "error_empty_modify",
                                   lambda: self._run("modify", job), job_key="modify")

    def on_cleanup_find(self):
        """Look for the ticked clutter and paint it into the cleanup mark."""
        if self._job is not None:
            return
        self._clear_error()
        categories = [key for key, check in self.cleanup_checks.items() if check.isChecked()]
        if not categories:
            return self._show_error(self._t("error_cleanup_no_category"))
        if not self.llm_toggle.isChecked():
            return self._cleanup_find_job(categories)
        try:  # SAM finds something for any prompt: the local model first says what is there
            png = self._ops.canvas_png(self._document())
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        checker = self._clutter_checker or clutter.present
        client = self._llm_client() if callable(self._llm_client) else self._llm_client
        self._set_preparing(True, "prepare.cleanup_check", "cleanup_find")
        start_async(lambda: checker(png, categories, client),
                    self._guarded(lambda seen, error: self._cleanup_checked(categories, seen,
                                                                            error)))

    def _cleanup_checked(self, categories, seen, error):
        try:
            self._set_preparing(False)
            if error is not None:  # the model failed: every ticked kind, as without it
                return self._cleanup_find_job(categories, self._t("cleanup_check_failed"))
            seen = [key for key in categories if key in (seen or ())]
            if not seen:
                return self.result_label.setText(self._t("cleanup_none_seen"))
            skipped = [self._t("clutter." + key) for key in categories if key not in seen]
            note = self._t("cleanup_not_seen", kinds=", ".join(skipped)) if skipped else ""
            self._cleanup_find_job(seen, note)
        except RuntimeError:  # the panel was deleted while the model answered
            pass

    def _cleanup_find_job(self, categories, note=""):
        self._run("cleanup_find", lambda doc, engine, progress: self._ops.cleanup_find(
            doc, categories, engine=engine, settings=self._settings, on_progress=progress),
            done=lambda counts: self._cleanup_found(counts, note))

    def _cleanup_found(self, found, note=""):
        total = sum(found.counts.values())
        self._mark_pieces["cleanup"] = self._mark_pieces.get("cleanup", []) + list(found.pieces)
        self._forget_refine("mark:cleanup")  # each piece found is listed in the mark's panel
        lines = [self._t("cleanup_found", count=total) if total
                 else self._t("cleanup_nothing_found"), note]
        self.result_label.setText("\n".join(line for line in lines if line))
        self._update_area()

    def _forget_mark_pieces(self, operation):
        """The mark is gone (cleared or used up): nothing found in it is listed any more, and
        Refine edge and Touch to remove start again (an old base rewrote a consumed mark)."""
        self._mark_pieces.pop(operation, None)
        if "mark:" + operation in self.mask_panels:
            self._forget_refine("mark:" + operation)

    def _sync_marks(self):
        """After a job: the marks it used up forget their pieces and their Refine edge."""
        doc = self._krita().activeDocument()
        if doc is None:
            return
        for kind in [k for k in self.mask_panels if k.startswith("mark:")]:
            operation = kind[len("mark:"):]
            if self._ops.find_mark(doc, operation) is None:
                self._forget_mark_pieces(operation)

    def on_cleanup_klein(self):
        """Klein removes the ticked kinds and the written things from the whole photo."""
        if self._job is not None:
            return
        self._clear_error()
        categories = [key for key, check in self.cleanup_checks.items() if check.isChecked()]
        other = self.cleanup_other_edit.text()
        if not categories and not other.strip():
            return self._show_error(self._t("error_cleanup_no_category"))
        self._run("cleanup_klein", lambda doc, engine, progress: self._ops.cleanup_klein(
            doc, categories, other, seed=self._seed(), engine=engine, settings=self._settings,
            on_progress=progress))

    def on_cleanup(self):
        """Fill the cleanup mark (or the selection) with MAT; the pieces touched with Touch to
        remove go out of the mark first."""
        if self._job is not None:
            return
        try:
            gone = self._apply_picks("mark:cleanup")
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        if not self._has_mask("error_no_mask_cleanup", "cleanup"):
            return
        self._run("cleanup", lambda doc, engine, progress: self._ops.cleanup(
            doc, self._mask(doc, "error_no_mask_cleanup", "cleanup"), seed=self._seed(),
            engine=engine, settings=self._settings, on_progress=progress,
            fill=self.cleanup_fill_combo.currentData()))
        doc = self._krita().activeDocument()
        if doc is not None and self._ops.find_mark(doc, "cleanup") is None:
            self._forget_mark_pieces("cleanup")
        if gone and not self.error_label.text():
            self.result_label.setText(self.result_label.text() + "\n" +
                                      self._t("pieces_removed", pieces=", ".join(gone)))

    def on_smooth_find(self):
        """Paint what is left on smooth surfaces (inside the selection, else everywhere) into
        the pink mark."""
        self._run("smooth_find", lambda doc, engine, progress: self._ops.smooth_find(
            doc, doc.selection(), on_progress=progress), done=self._smooth_found)

    def _smooth_found(self, share):
        self.result_label.setText(self._t("smooth_found", percent=f"{100 * share:.1f}") if share
                                  else self._t("smooth_nothing_found"))
        self._update_area()

    def on_smooth(self):
        """Fill the pink mark (or the selection) from around."""
        if not self._has_mask("error_no_mask_smooth", "smooth"):
            return
        self._run("smooth", lambda doc, engine, progress: self._ops.smooth(
            doc, self._mask(doc, "error_no_mask_smooth", "smooth"), settings=self._settings,
            on_progress=progress))

    def on_integrate(self):
        klein = self._klein("integrate")

        def job(doc, engine, progress):
            what = self.integrate_what_edit.text().strip()
            return self._ops.integrate(
                doc, self._mask(doc, "error_no_mask_integrate", "integrate"), what,
                light_from=self.integrate_light_combo.currentData(),
                contact_shadow=self.integrate_shadow_check.isChecked(),
                colour=round(self.integrate_colour.value(), 2),
                strength=round(self.integrate_strength.value(), 2), seed=self._seed(),
                engine=engine, settings=self._settings if klein else self._edit_settings(doc, what),
                on_progress=progress, klein=klein,
                references=self._klein_refs() if klein else ())
        if not self._has_mask("error_no_mask_integrate", "integrate"):
            return
        if not self.integrate_what_edit.text().strip() and self.llm_toggle.isChecked():
            return self.on_describe_marked(then=self.on_integrate, operation="integrate")
        if self._prepare_first(self.integrate_what_edit, "_integrate_what_concept",
                               self.on_integrate, "integrate", kind="concept"):
            return
        if klein:
            return self._klein_run("integrate", job)
        self._run("integrate", job)

    def on_mark(self, operation="remove"):
        """Create or show this operation's mark, make it active and switch to its brush colour."""
        if self._job is not None:
            return
        self._clear_error()
        try:
            doc = self._document()
            self._ops.ensure_mark(doc, operation)
            info = self._ops.activate_brush(self._krita(), doc, operation) or {}
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        colour = self._t("colour." + MARK_COLOUR_NAMES[operation])
        if info.get("tool") and info.get("view"):  # a real window: the brush is active with its color
            key = "mark_ready_add" if operation == "add" else "mark_ready_brush"
            self.result_label.setText(self._t(key, size=mark_brush_size(doc.width(), doc.height()),
                                              colour=colour))
        else:  # no view (headless) or no brush action: say what to paint and leave the brush alone
            self.result_label.setText(self._t("mark_ready_place" if operation == "add" else "mark_ready",
                                              colour=colour))
        self._reveal(self.result_label)

    def on_selection_to_mark(self, operation="remove"):
        """The active selection becomes this operation's mark (deselected), ready to retouch with
        the brush or the eraser."""
        if self._job is not None:
            return
        self._clear_error()
        try:
            doc = self._document()
            if self._ops.mark_from_selection(doc, operation) is None:
                raise _InputError("error_no_selection_to_mark")
            if "mark:" + operation in self.mask_panels:
                self._forget_refine("mark:" + operation)  # Refine starts from the new mark
            self._ops.activate_brush(self._krita(), doc, operation)
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        self.result_label.setText(self._t("selection_marked"))
        self._update_area()

    def on_clear_mark(self, operation="remove"):
        if self._job is not None:
            return
        self._clear_error()
        try:
            removed = self._ops.clear_mark(self._document(), operation)
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        self._picking.pop(("mark:" + operation, operation), None)
        self._forget_mark_pieces(operation)
        self.result_label.setText(self._t("mark_cleared" if removed else "mark_none"))
        self._update_area()

    def on_add_object(self):
        if self._klein("add"):
            return self._klein_marked("add", "add_object", self.object_edit, "error_empty_object",
                                      "error_no_selection_add")

        def job(doc, engine, progress):
            prompt = self.object_edit.text().strip()
            if not prompt:
                raise _InputError("error_empty_object")
            box = self._ops.mark_bbox(doc, "add")
            if box is not None:  # the "add" mark says where it stands and how tall it is
                feet_x, feet_y, height = self._ops.placement_from_bbox(*box)
            else:
                sel = self._selection(doc, "error_no_selection_add")
                feet_x, feet_y, height = self._ops.placement_from_selection(
                    sel.x(), sel.y(), sel.width(), sel.height())
            original = self._original_text(self.object_edit, "_object_enhanced") or prompt
            height = self._scene_height(doc, engine, [original, prompt], feet_y, height)
            return self._ops.add_object(doc, prompt, feet_x=feet_x, feet_y=feet_y, height=height,
                                        light_from=self.light_combo.currentData(), seed=self._seed(),
                                        engine=engine, settings=self._edit_settings(doc, prompt),
                                        on_progress=progress,
                                        enhanced=self._improved_text(self.object_edit, "_object_enhanced"),
                                        original_prompt=self._original_text(self.object_edit,
                                                                            "_object_enhanced"))
        if self._has_text(self.object_edit, "error_empty_object") and self._has_place():
            self._size_note = ""
            self._prepare_modifier(self.object_edit, "_object_enhanced", "error_empty_object",
                                   lambda: self._run("add_object", job, done=self._show_added),
                                   job_key="add_object")

    def _scene_height(self, doc, engine, texts, feet_y, height):
        """The object's height in pixels: with Size from the scene, its real height (the table of
        workbench.scale, else the local model) times the scene's pixels per metre at its feet;
        otherwise, or when either is unknown, the mark's `height`. Says which in _size_note."""
        self._size_note = ""
        if not self.add_scale_check.isChecked():
            return height
        metres = next((m for m in map(scale.real_height, texts) if m), None)
        if metres is None and self.llm_toggle.isChecked():
            client = self._llm_client() if callable(self._llm_client) else self._llm_client
            metres = self._height_asker(texts[0], client)
        if metres is None:
            self._size_note = self._t("size_unknown")
            return height
        measured, _refs = self._ops.scene_scale(doc, engine=engine, settings=self._settings)
        if measured is None:
            self._size_note = self._t("size_no_references")
            return height
        px = max(MIN_ADD_HEIGHT, min(measured.height_px(feet_y, metres), doc.height() * 3 // 2))
        self._size_note = self._t("size_from_scene", metres=f"{metres:g}", px=px,
                                  mark=height, count=measured.count)
        return px

    def _scaled_area(self, doc, engine, area, texts):
        """Klein's area for Add with Size from the scene: the same feet, the scene's height, at
        least as wide as the mark (Klein's crop and its size come from this area)."""
        from krita import Selection
        x, y, w, h = area.x(), area.y(), area.width(), area.height()
        feet_x, feet_y = x + w // 2, y + h
        height = self._scene_height(doc, engine, texts, feet_y, h)
        if height == h:
            return area
        width = max(w, round(height * 0.45))
        top = max(0, feet_y - height)
        scaled = Selection()
        scaled.select(max(0, feet_x - width // 2), top, width, feet_y - top, 255)
        return scaled

    def _show_added(self, result):
        """The usual result lines, then where the object's size came from."""
        lines = payload.result_lines(result.layer.name(), result.recipe_path, result.warnings,
                                     self.lang)
        self.result_label.setText("\n".join(lines + self._model_line(result) +
                                             ([self._size_note] if self._size_note else [])))
        self.notice_label.setVisible(payload.NOT_ENGLISH_WARNING in result.warnings)
        self._added_layer = result.layer
        self.add_integrate_button.show()

    def on_add_integrate(self):
        """Integrate, the step after Add: the object just added becomes Integrate's mark, its
        name and its light come along, and Integrate comes to the front."""
        if self._job is not None:
            return
        self._clear_error()
        layer = self._added_layer
        try:
            doc = self._document()
            if layer is None or doc.nodeByUniqueID(layer.uniqueId()) is None:
                raise _InputError("error_integrate_no_added")
            self._ops.integrate_mark_from_layer(doc, layer)
            self._forget_mark_pieces("integrate")  # the mark was replaced
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            if getattr(exc, "ui_key", None):
                return self._show_error(self._t(exc.ui_key))
            return self._show_error(payload.error_message(exc, self.lang))
        self.integrate_what_edit.setText(self.object_edit.text().strip())
        self.integrate_light_combo.setCurrentIndex(
            self.integrate_light_combo.findData(self.light_combo.currentData()))
        self.show_tab("integrate")
        self.result_label.setText(self._t("integrate_step_ready"))

    def on_integrate_layer(self):
        """A pasted layer: the active layer's object becomes Integrate's mark."""
        if self._job is not None:
            return
        self._clear_error()
        try:
            doc = self._document()
            layer = doc.activeNode()
            if layer is None or layer.type() != "paintlayer":
                raise _InputError("error_integrate_no_layer")
            self._ops.integrate_mark_from_layer(doc, layer)
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            if getattr(exc, "ui_key", None):
                return self._show_error(self._t(exc.ui_key))
            return self._show_error(payload.error_message(exc, self.lang))
        self.result_label.setText(self._t("integrate_layer_ready", layer=layer.name()))
        self._update_area()

    @staticmethod
    def _inverted(mask):
        from ..operations.plan import invert_mask
        from ..workbench import nodes
        data = invert_mask(nodes.gray_bytes(mask))
        return QImage(bytes(data), mask.width(), mask.height(), mask.width(),
                      QImage.Format_Grayscale8).copy()

    def _selection_bytes(self, doc):
        """The active selection as document-sized gray bytes, or None without one."""
        return self._ops.selection_bytes(doc)

    def _region_subject(self, doc):
        """The subject of "Per region": the active selection (drawn by hand, or Detect's "Make it
        the selection") as a document-sized mask, else the subject Find subject found."""
        data = self._selection_bytes(doc)
        if data is not None:
            width, height = doc.width(), doc.height()
            return QImage(data, width, height, width, QImage.Format_Grayscale8).copy()
        subject = self._subject(doc)
        if subject is None:
            raise _InputError("error_no_region_subject")
        return subject

    def _subject(self, doc):
        """The subject Find subject(s) found, for `doc`: one found on another photo (another
        size) is forgotten (it gave a size error) and the subject line says so."""
        mask = self._subject_mask
        if mask is None or doc is None:
            return None
        if (mask.width(), mask.height()) != (doc.width(), doc.height()):
            self._subject_mask = None
            if hasattr(self, "subject_label"):
                self.subject_label.setText(self._t("subject_none"))
            return None
        return mask

    def _analysis_payload(self):
        return [{"path": analysis.path, "kind": analysis.kind, "data": analysis.data}
                for analysis in self._analyses]

    def on_analyze_references(self):
        paths = [path for path, _ in self.reference_rows()]
        if not paths:
            return self._show_error(self._t("error_no_references"))
        analyzer = self._analyzer
        if analyzer is None:
            from ..vision.analyze import analyze_references as analyzer
        client = self._llm_client() if callable(self._llm_client) else self._llm_client
        self.analyze_button.setEnabled(False)
        self.interview_summary.setText(self._t("analyzing"))
        start_async(lambda: analyzer(paths, client=client), self._analyzed)

    def _analyzed(self, analyses, error):
        try:
            self.analyze_button.setEnabled(True)
            if error is not None or analyses is None:
                return self._show_error(payload.error_message(error or RuntimeError("no analysis"), self.lang))
            self._analyses = list(analyses)
            self._interview_questions = build_interview(analyses, self._prompt(required=False) or "",
                                                        self._style())
            self._render_interview()
            self.interview_summary.setText(self._t("interview_analyzed", count=len(analyses)))
        except RuntimeError:  # the panel was deleted while the model answered
            pass

    def _render_interview(self):
        while self.interview_layout.count():
            item = self.interview_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        self._interview_widgets = {}
        for question in self._interview_questions:
            if question.kind == "checklist":
                box = QGroupBox(self._t(question.label, **question.params))
                form = QVBoxLayout(box)
                widgets = {}
                for option in question.options:
                    check = QCheckBox(self._t("aspect_" + option), box)
                    check.setChecked(bool(question.default.get(option, False)))
                    form.addWidget(check)
                    widgets[option] = check
                self._interview_widgets[question.key] = widgets
            elif question.kind == "choice":
                row = QHBoxLayout()
                row.addWidget(QLabel(self._t(question.label)))
                combo = QComboBox()
                for option in question.options:
                    combo.addItem(self._t("colour_" + option), option)
                combo.setCurrentIndex(max(0, combo.findData(question.default)))
                row.addWidget(combo)
                box = QWidget()
                box.setLayout(row)
                self._interview_widgets[question.key] = combo
            else:
                box = QGroupBox(self._t(question.label))
                form = QVBoxLayout(box)
                widgets = {}
                for option in question.options:
                    check = QCheckBox(self._t("finish_" + option), box)
                    check.setChecked(option in (question.default or ()))
                    form.addWidget(check)
                    widgets[option] = check
                self._interview_widgets[question.key] = widgets
            self.interview_layout.addWidget(box)

    def on_apply_interview(self):
        self._clear_error()
        if not self._interview_questions:
            return self._show_error(self._t("interview_none"))
        answers = {}
        for question in self._interview_questions:
            widgets = self._interview_widgets[question.key]
            if question.kind == "checklist":
                answers[question.key] = {option: check.isChecked() for option, check in widgets.items()}
            elif question.kind == "choice":
                answers[question.key] = widgets.currentData()
            else:
                answers[question.key] = [option for option, check in widgets.items() if check.isChecked()]
        try:
            section = interview_section(self._interview_questions, answers)
        except ValueError as exc:
            return self._show_error(payload.error_message(exc, self.lang))
        self._interview_section = section
        self.colour_combo.setCurrentIndex(max(0, self.colour_combo.findData(section["color"])))
        for key, check in self.finish_checks.items():
            check.setChecked(key in section["finishing"])
        take = "; ".join(f"{item['reference']}: {', '.join(item['take'])}"
                         for item in section["references"]) or "-"
        self.interview_summary.setText(self._t("interview_ready", take=take))

    def on_show_examples(self):
        if self._job is not None:
            return
        self._clear_error()
        techniques = [key for key, _ in self._chosen()]
        if not techniques:
            return self._show_error(self._t("error_no_techniques"))
        prompt = self.technique_description_edit.text().strip() or self._prompt(required=False)
        if not prompt:
            return self._show_error(self._t("error_empty_prompt"))
        self._set_preparing(True)
        self.result_label.setText(self._t("rendering_examples"))
        self.thumbnail_grid.use_settings(self._settings_for(model_choice.family_for(techniques)))
        self.thumbnail_grid.render(prompt, techniques, on_done=self._examples_done)

    def _examples_done(self, results):
        try:
            self._set_preparing(False)
            self.result_label.setText(self._t("examples_done", count=len(results)))
        except RuntimeError:  # the panel was deleted while the engine worked
            pass

    def on_mix(self):
        """Apply the chosen painters and styles to what the canvas shows (one layer each, mixed
        at their weights; per region when asked). The optional description is translated first."""
        self._clear_error()
        if not self._chosen():
            return self._show_error(self._t("error_no_techniques"))
        if not self.mix_regions_check.isChecked():  # Per region turned off after choosing
            from ..catalog import style_clashes
            from . import catalog_menu
            chosen = [item for item, _ in self._chosen()]
            for n, item in enumerate(chosen):
                other = style_clashes.first_clash(item, chosen[:n])
                if other is not None:
                    return self._show_error(self._t("error_style_clash").format(
                        new=catalog_menu.display_name(item, self.lang),
                        old=catalog_menu.display_name(other, self.lang)))
        if self._klein("techniques"):
            if self._prepare_first(self.technique_description_edit, "_technique_klein",
                                   self.on_mix, "mix", about="what the picture shows"):
                return
            return self._klein_mix()
        if not self.technique_description_edit.text().strip():
            # Without a description only the kept edges hold the subjects; without them the model
            # would invent another scene, so the user describes the canvas (or presses Describe).
            if self._fidelity() is None:
                return self._show_error(self._t("error_describe_canvas"))
            return self._mix_job()
        self._prepare_modifier(self.technique_description_edit, "_technique_enhanced",
                               "error_empty_prompt", self._mix_job, style="painting", job_key="mix")

    def on_describe_canvas(self):
        """Describe button: the local vision model writes what the canvas shows into the
        description, where the user can read and edit it. It never applies anything."""
        if self._job is not None:
            return
        self._clear_error()
        if not self.llm_toggle.isChecked():
            return self._show_error(self._t("error_describe_needs_model"))
        try:
            png = self._ops.canvas_png(self._document())
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        client = self._llm_client() if callable(self._llm_client) else self._llm_client
        self._set_preparing(True, "prepare.describe", "describe_canvas")
        start_async(lambda: self._canvas_describer(png, client), self._guarded(self._canvas_described))

    def _canvas_described(self, caption, error):
        try:
            self._set_preparing(False)
            caption = (caption or "").strip() if error is None else ""
            if not caption:
                return self._show_error(self._t("error_describe_failed"))
            self.technique_description_edit.setText(caption)
            # the vision model writes English: Apply uses the sentence as it is, untranslated
            self._technique_enhanced = (caption, EnhancedPrompt(
                positive=caption, negative="", language="en", source="user"), caption)
            self.result_label.setText("\n".join([self._t("canvas_described", text=caption),
                                                 self.technique_summary.text()]))
        except RuntimeError:  # the panel was deleted while the model answered
            pass

    def _techniques_changed(self):
        self._update_estimate()
        self._update_technique_summary()

    def _update_technique_summary(self):
        """What each chosen painter or style brings and its share of the image, in percent."""
        chosen = self._chosen()
        if not chosen:
            return self.technique_summary.setText(self._t("technique_summary_none"))
        from ..catalog import search as catalog_search
        shares = technique_shares([weight for _, weight in chosen])
        parts = []
        for (key, _), share in zip(chosen, shares):
            entry = catalog_search.get(key)
            parts.append(self._t("technique_share", share=share, name=entry.display_name(self.lang),
                                 phrase=entry.phrase))
        self.technique_summary.setText("\n".join(parts))

    def _technique_text(self):
        """The description as the techniques read it: translated and improved as a painting
        (never with photo terms), or empty to describe the canvas as it is."""
        entry = self._improved_text(self.technique_description_edit, "_technique_enhanced")
        return entry.positive if entry is not None else self.technique_description_edit.text().strip()

    def _mix_job(self):
        def job(doc, engine, progress):
            prompt = self._technique_text()
            techniques = self._chosen()
            if not techniques:
                raise _InputError("error_no_techniques")
            region = self.mix_regions_check.isChecked()
            subject = self._region_subject(doc) if region else None
            choices, masks = [], {}
            for index, (key, weight) in enumerate(techniques):
                name = ""
                if region and index == 0:
                    name = "subject"
                elif region and index == 1:
                    name = "background"
                choices.append(SimpleNamespace(technique=key, weight=weight, region=name))
            if region:
                masks = {"subject": subject, "background": self._inverted(subject)}
            family = model_choice.family_for(techniques)
            settings = self._settings_for(family, doc)
            return self._ops.mix(doc, prompt, choices, masks=masks, seed=self._seed(), engine=engine,
                                 settings=settings,
                                 references=payload.reference_payload(self.reference_entries()),
                                 **self._mood(),
                                 on_progress=progress, analysis=self._analysis_payload(),
                                 interview=self._interview_section, source="canvas",
                                 strength=round(self.technique_strength.value(), 2),
                                 fidelity=self._fidelity(),
                                 style_reference=round(self.technique_style_reference.value(), 2)
                                 or None,
                                 people_strength=round(self.technique_people.value(), 2) or None,
                                 face_identity=round(self.technique_faces.value(), 2) or None,
                                 people_checkpoint=self._people_checkpoint(family))
        self._run("mix", job, done=self._mix_done)

    def _klein_generate(self):
        """Create with Klein: the prompt (prepared when the local model is on), the chosen painters
        and styles after it."""
        self._clear_error()

        def job(doc, engine, progress):
            prompt = self._prompt()
            phrases = [catalog.load().get(key).phrase for key, _ in self._techniques()]
            return self._ops.klein.generate(doc, prompt, phrases, references=self._klein_refs(),
                                            seed=self._seed(), engine=engine,
                                            settings=self._settings, on_progress=progress)
        self._klein_run("generate", job)

    def _klein_mix(self):
        """Painters and styles with Klein: each technique repaints the visible canvas."""
        def job(doc, engine, progress):
            techniques = self._chosen()
            region = self.mix_regions_check.isChecked()
            subject = self._region_subject(doc) if region else None
            choices = [SimpleNamespace(technique=key, weight=weight,
                                       region=("subject", "background")[index]
                                       if region and index < 2 else "")
                       for index, (key, weight) in enumerate(techniques)]
            masks = {"subject": subject, "background": self._inverted(subject)} if region else {}
            return self._ops.klein.mix(doc, choices,
                                       description=self.technique_description_edit.text().strip(),
                                       masks=masks, references=self._klein_refs(),
                                       seed=self._seed(), engine=engine, settings=self._settings,
                                       on_progress=progress, lang=self.lang,
                                       strength=round(self.technique_strength.value(), 2),
                                       use_paintings=self.technique_paintings.isChecked())
        self._klein_run("mix", job, done=self._mix_done)

    def _mix_done(self, result):
        names = ", ".join(layer.name() for layer in result.layers)
        self.result_label.setText("\n".join([self._t("mix_done", layers=names)]
                                             + self._painting_lines(result)
                                             + self._model_line(result)))

    def _painting_lines(self, result):
        """Which real painting each Klein painter was painted from (none for SDXL or a style)."""
        recipe = getattr(result, "recipe", None)
        techniques = recipe.params.get("techniques", []) if recipe is not None else []
        out = []
        for entry in techniques:
            work = entry.get("painting")
            if work:
                painter = catalog.load().get(work["artist"]).display_name(self.lang)
                out.append(self._t("painting_used", painter=painter, title=work["title"],
                                   year=work["year"]))
        return out

    def _model_line(self, result):
        """The checkpoint a sampled job used, as one result line (none for upscale)."""
        recipe = getattr(result, "recipe", None)
        if recipe is None or recipe.operation.startswith("upscale") or not recipe.checkpoint:
            return []
        return [self._t("result_model", model=recipe.checkpoint)]
        if result.recipe_path:
            self.result_label.setText(self.result_label.text() + "\n" +
                                      self._t("result_recipe", path=str(result.recipe_path)))

    def on_find_subject(self):
        if self._prepare_first(self.subject_edit, "_subject_concept", self.on_find_subject,
                               "find_subject", kind="concept"):
            return

        def job(doc, engine, progress):
            text = self.subject_edit.text().strip() or self._prompt(required=False)
            if not text:
                raise _InputError("error_empty_subject")
            return self._ops.find_subject(doc, text, engine=engine, settings=self._settings,
                                          on_progress=progress)
        self._run("find_subject", job, done=self._subject_found)

    def on_find_subjects(self):
        """Every person and object in the picture (Detect's job), listed to pick from; the subject
        field, when filled, is what to look for."""
        if self._job is not None:
            return
        self._clear_error()
        self.finish_tree.clear()
        self._finish_detection = None
        self._start_detect(self.subject_edit.text().strip(), self._subjects_found)

    def _subjects_found(self, detection):
        self._finish_detection = detection
        self._fill_tree(self.finish_tree, detection)
        key = "detect_found" if detection.items else "detect_nothing"
        self.result_label.setText(self._t(key, count=len(detection.items)))

    def _picked_subject_masks(self):
        if self._finish_detection is None:
            return []
        return [self._finish_detection.masks[widget.data(0, Qt.UserRole)]
                for widget in self.finish_tree.selectedItems()]

    def _subjects_picked(self):
        """The picked items, one or several, become the subject (their union)."""
        masks = self._picked_subject_masks()
        if masks:
            first = masks[0]
            self._subject_mask = self._ops.subject_union(masks, first.width(), first.height())
            names = [widget.text(0) for widget in self.finish_tree.selectedItems()]
            self.subject_label.setText(self._t("subjects_picked", names=", ".join(names)))
        else:
            self._subject_mask = None
            self.subject_label.setText(self._t("subject_none"))
        self._update_preview()

    def _subject_found(self, objects):
        self.finish_tree.blockSignals(True)  # a search by name replaces the picks
        self.finish_tree.clearSelection()
        self.finish_tree.blockSignals(False)
        self._update_preview()
        if not objects:
            self._subject_mask = None
            self.subject_label.setText(self._t("subject_none"))
            self.result_label.setText(self._t("subject_none"))
            return
        best = max(objects, key=lambda obj: obj.bbox[2] * obj.bbox[3])
        self._subject_mask = best.mask
        text = self._t("subject_found", name=best.name, count=len(objects))
        self.subject_label.setText(text)
        self.result_label.setText(text)

    def on_apply_colour(self):
        if self._job is not None:
            return
        self._clear_error()
        try:
            mode = self.colour_combo.currentData()
            subject = self._subject(self._document()) if mode == "per_object" else None
            if mode == "per_object" and subject is None:
                raise _InputError("error_no_subject")
            masks = [subject] if mode == "per_object" else []
            layers = self._ops.apply_color(self._document(), mode, masks=masks)
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        self.result_label.setText(self._t("colour_done", count=len(layers)))

    def _develop_values(self):
        return tone.Develop(**{key: slider.value() for key, slider in self.develop_sliders.items()})

    def _run_develop(self, develop, rebuild=False):
        """Replace the develop group with these controls and report what it holds; `rebuild`
        builds it again for a new zone (the selection) or none."""
        try:
            doc = self._document()
            if self._develop_zone is not None and \
                    len(self._develop_zone) != doc.width() * doc.height():
                # another photo (or a resized one): the zone no longer fits, the whole photo again
                self._develop_zone = None
                self.develop_zone_check.blockSignals(True)
                self.develop_zone_check.setChecked(False)
                self.develop_zone_check.blockSignals(False)
                self.develop_zone_button.setEnabled(False)
                rebuild = True
            elif self.develop_zone_check.isChecked():
                # the zone follows the selection: Detect's next object, or an edited outline;
                # with no selection (deselected to see the photo) the last zone stays
                current = self._selection_bytes(doc)
                if current is not None and current != self._develop_zone:
                    self._develop_zone = current
                    rebuild = True
            names = self._ops.develop_apply(doc, develop, zone=self._develop_zone,
                                            rebuild=rebuild)
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        self.result_label.setText(self._t("develop_done", count=len(names)) if names
                                  else self._t("develop_removed"))

    def _set_develop_sliders(self, develop):
        """Move the sliders without a redraw per slider (the caller draws once)."""
        self._develop_timer.stop()
        for key, slider in self.develop_sliders.items():
            slider.blockSignals(True)
            slider.setValue(getattr(develop, key))
            self.develop_values[key].setText(str(slider.value()))
            slider.blockSignals(False)

    def on_develop_live(self):
        if self._job is not None:
            return
        self._clear_error()
        self._run_develop(self._develop_values())

    def on_develop_auto(self):
        if self._job is not None:
            return
        self._clear_error()
        try:
            develop = self._ops.develop_analyze(self._document())
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        self._set_develop_sliders(develop)
        self._run_develop(develop)

    def on_develop_hdr(self, look):
        """An HDR look as the starting point: Automatic for this photo, the look on top, the
        sliders set to it and the photo drawn; every slider can move on from there."""
        if look is None or self._job is not None:
            return
        self._clear_error()
        try:
            base = self._ops.develop_analyze(self._document())
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        develop = tone.hdr_look(look, base)
        self._set_develop_sliders(develop)
        self._run_develop(develop)
        if not self.error_label.text():
            self.result_label.setText(self._t("develop_hdr_done", look=self._t("hdr." + look)))

    def _take_develop_zone(self):
        """The active selection as the develop zone; False (and the error shown) without one."""
        zone = self._selection_bytes(self._document())
        if zone is None:
            self._show_error(self._t("error_no_selection_zone"))
            return False
        self._develop_zone = zone
        return True

    def on_develop_zone(self, checked):
        """Only in the selection, or the whole photo again: the develop group is built again."""
        if self._job is not None:
            return
        self._clear_error()
        if checked and not self._take_develop_zone():
            self.develop_zone_check.blockSignals(True)
            self.develop_zone_check.setChecked(False)
            self.develop_zone_check.blockSignals(False)
            return
        if not checked:
            self._develop_zone = None
        self.develop_zone_button.setEnabled(checked)
        self._run_develop(self._develop_values(), rebuild=True)
        if checked and not self.error_label.text():
            self.result_label.setText(self._t("develop_zone_done"))

    def on_develop_zone_update(self):
        """The selection was edited (Krita's tools: Shift adds, Alt takes away): read it again."""
        if self._job is not None or not self.develop_zone_check.isChecked():
            return
        self._clear_error()
        if self._take_develop_zone():
            self._run_develop(self._develop_values(), rebuild=True)
            if not self.error_label.text():
                self.result_label.setText(self._t("develop_zone_done"))

    def on_develop_klein(self):
        """Klein develops the photo as the ticked goals and the sliders ask; then the sliders it
        took go back to zero (Detail stays: only Klein's light is kept) and fine-tune it live."""
        if self._job is not None:
            return
        self._clear_error()
        goals = [goal for goal, check in self.develop_klein_checks.items() if check.isChecked()]
        develop = self._develop_values()
        try:
            klein_text.develop_instruction(goals, develop)
        except ValueError:
            return self._show_error(self._t("error_develop_klein_nothing"))

        def done(_result):
            self._set_develop_sliders(tone.Develop(detail=develop.detail))
            self._run_develop(tone.Develop(detail=develop.detail))
            if not self.error_label.text():
                self.result_label.setText(self._t("develop_klein_done"))
        self._run("develop_klein", lambda doc, engine, progress: self._ops.develop_klein(
            doc, goals, develop=develop, seed=self._seed(), engine=engine,
            settings=self._settings, on_progress=progress), done=done)

    def on_develop_reset(self):
        """Every control to zero and the develop group out (the next move reads the photo's
        dark and bright areas again, e.g. after it was retouched)."""
        if self._job is not None:
            return
        self._clear_error()
        self._set_develop_sliders(tone.Develop())
        try:
            self._ops.develop_remove(self._document())
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        self.result_label.setText(self._t("develop_removed"))

    def on_apply_finishing(self):
        if self._job is not None:
            return
        self._clear_error()
        flags = {key: check.isChecked() for key, check in self.finish_checks.items()}
        try:
            if not any(flags.values()):
                raise _InputError("error_no_finishing")
            if (flags["focus"] or flags["depth_of_field"]) and \
                    self._subject(self._document()) is None:
                raise _InputError("error_no_subject")
            options = SimpleNamespace(**flags, strength={key: slider.value() for key, slider
                                                         in self.finish_strengths.items()})
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        mask = self._subject_mask

        def job(doc, engine, progress):
            # every finishing is a job: the job line says it started and ended, the bar names the
            # effect being made (Grain took 22 s on a 12-megapixel photo with no sign of life);
            # with Depth of field, DA3's depth when the server has it
            depth = options.depth_of_field and self._ops.depth_ready(engine)
            area = (self._ops.depth_area(doc, mask, engine=engine, settings=self._settings)
                    if depth else None)
            return self._ops.apply_finishing(doc, options, subject_mask=mask, depth_area=area,
                                             on_progress=progress, engine=engine), depth

        def done(result):
            layers, by_depth = result
            lines = [self._t("finishing_done", count=len(layers))]
            self.result_label.setText("\n".join(lines + ([self._t("finishing_depth")]
                                                         if by_depth else [])))

        self._run("apply_finishing", job, done=done)

    def _update_estimate(self):
        try:
            techniques = len(self._chosen()) or 1
            self.estimate_label.setText(
                payload.estimate_text(self._settings.steps, techniques, self.lang))
            self._update_confirm()
        except Exception:  # noqa: BLE001 - a half-built panel in tests
            pass

    def _update_confirm(self, *args):
        """The recipe summary and estimate shown before running (S11)."""
        try:
            finishing = [key for key, check in self.finish_checks.items() if check.isChecked()]
            chosen = self._chosen()
            self.confirm_label.setText(payload.summary(
                "painting" if chosen else "photo", chosen, len(self.reference_rows()),
                self.colour_combo.currentData() or "full", finishing, self.lang))
        except Exception:  # noqa: BLE001 - a half-built panel in tests
            pass

    def on_expand(self):
        """Expand with the tab's own description, translated like the other modifiers; an empty
        description keeps the built-in context prompt."""
        if not self.expand_edit.text().strip():
            return self._expand_job()
        self._prepare_modifier(self.expand_edit, "_expand_enhanced", "error_empty_prompt",
                               self._expand_job, job_key="expand")

    def _expand_job(self):
        sides = {side: spin.value() for side, spin in self.expand_spins.items()}
        text = self.expand_edit.text().strip()
        enhanced = self._improved_text(self.expand_edit, "_expand_enhanced") if text else None
        original = self._original_text(self.expand_edit, "_expand_enhanced") if text else None
        self._run("expand", lambda doc, engine, progress: self._ops.expand(
            doc, prompt=text, enhanced=enhanced, original_prompt=original or text,
            seed=self._seed(), engine=engine, settings=self._edit_settings(doc, text),
            on_progress=progress, **sides))

    def on_upscale(self, factor):
        clean = self.upscale_clean_check.isChecked()
        self._run(f"upscale_x{factor}", lambda doc, engine, progress: self._ops.upscale(
            doc, factor, engine=engine, settings=self._settings, on_progress=progress,
            clean=clean))

    def on_cancel(self):
        if self._job is not None:
            self._job.cancel()
            self.cancel_button.setEnabled(False)
            return
        self._prep_token += 1  # a preparation: its pending answer or confirmation is dropped
        self._pending_translation = None
        self.translation_box.hide()
        self._set_preparing(False)
        self.result_label.setText(self._t("cancelled"))

    def check_server(self):
        self.server_label.setText(self._t("server_unknown"))
        start_async(self._engine.is_reachable, self._server_checked)
        start_async(self._llm_state, self._llm_checked)

    def _llm_state(self):
        client = self._llm_client() if callable(self._llm_client) else self._llm_client
        return client.status(), getattr(client, "model", "")

    def _llm_choice(self, checked):
        if not self._llm_programmatic:
            self._llm_preference = checked

    def _llm_checked(self, state, error=None):
        try:
            if error is not None or state is None:
                state = ("down", "")
            status, model = state
            self.llm_toggle.setEnabled(True)  # the user can always force the model attempt
            if status == "ready" and self._llm_preference is not False:
                self._llm_programmatic = True
                self.llm_toggle.setChecked(True)
                self._llm_programmatic = False
            self.llm_label.setText(self._t("llm_" + status, model=model))
            self.llm_start_button.setVisible(status == "down")
            if status == "down" and self._llm_autostart:
                self._llm_autostart = False  # one attempt; the Start button stays for later
                client = self._llm_client() if callable(self._llm_client) else self._llm_client
                self.llm_label.setText(self._t("llm_starting"))
                start_async(lambda: self._llm_starter(client=client), self._llm_autostarted)
        except RuntimeError:  # the panel was deleted while the check ran
            pass

    def _llm_autostarted(self, started, error):
        """Krita opened with Ollama down and the plugin started it: check again, which turns the
        model on; a failed start keeps the usual "down" label and the Start button."""
        try:
            if started and error is None:
                self.check_server()
            else:
                self.llm_label.setText(self._t("llm_down"))
        except RuntimeError:
            pass

    def on_start_llm(self):
        client = self._llm_client() if callable(self._llm_client) else self._llm_client
        self.llm_start_button.setEnabled(False)
        self.llm_label.setText(self._t("llm_starting"))
        start_async(lambda: self._llm_starter(client=client), self._llm_started)

    def _llm_started(self, started, error):
        try:
            self.llm_start_button.setEnabled(True)
            if started and error is None:
                self.check_server()
            else:
                self.llm_label.setText(self._t("llm_start_failed"))
        except RuntimeError:
            pass

    def _server_checked(self, reachable, error):
        try:
            key = "server_ok" if reachable and error is None else "server_down"
            self.server_label.setText(self._t(key, url=self._server_url))
            self.server_start_button.setVisible(not (reachable and error is None) and self._can_start())
            if reachable and error is None and hasattr(self._engine, "checkpoints"):
                start_async(self._list_models, self._models_listed)
        except RuntimeError:  # the panel was deleted while the check ran
            pass

    def _can_start(self):
        """Whether the plugin can start the server for this URL: loopback and installed.

        A remote or cloud ComfyUI is never started here, so its Start button stays hidden instead
        of offering something that can only fail."""
        try:
            return bool(self._server_startable(self._engine))
        except Exception:  # noqa: BLE001 - an unstartable server is a label, never an error dialog
            return False

    def on_start_server(self):
        self.server_start_button.setEnabled(False)
        self.server_label.setText(self._t("starting_server"))
        start_async(lambda: self._server_starter(client=self._engine), self._server_started)

    def _server_started(self, started, error):
        try:
            self.server_start_button.setEnabled(True)
            if started and error is None:
                self.check_server()
            else:
                self.server_label.setText(self._t("server_start_failed"))
        except RuntimeError:  # the panel was deleted while the server started
            pass

    # ----- job plumbing -----
    def _run(self, job_key, job, done=None):
        """Run one operation: inputs are read inside `job`, so a missing input shows its message
        before any engine call; the engine calls run off the GUI thread. `job(doc, engine,
        progress)` passes `progress` to the operation as `on_progress`; the progress bar and its
        label show the stage and sampler steps, and are reset when the job ends however it ends.

        Only one job runs at a time: a request while busy (e.g. delivered during the nested event
        loop) is ignored. The panel may be destroyed while the GUI thread waits (its window closed):
        widget updates after the job then raise RuntimeError, which is swallowed so nothing reaches
        Krita's exception dialog."""
        if self._job is not None:
            return
        self._stop_polygon()  # a job may select: never painted into a mask
        self._clear_error()
        self._clear_preview()  # the Detect preview is only a view: it never reaches a job
        name = self._t(job_key)
        engine = ThreadedEngine(self._engine)
        self._set_busy(engine, name)
        outcome, error, result, detail, before = "job_failed", None, None, "", None
        try:
            doc = self._document()
            before = self._source_snapshot(doc)
            result = job(doc, engine, lambda event: self._on_progress(engine, event))
            if before is not None:  # each new layer says which image it came from
                self._ops.tag_new(doc, before)
            outcome = "job_done"
        except _InputError as exc:
            outcome, error = "job_idle", self._t(exc.key)
        except Exception as exc:  # noqa: BLE001 - every failure is shown as readable text
            if engine.cancelled:
                outcome, error = "job_cancelled", self._t("cancelled")
            elif getattr(exc, "ui_key", None):  # an operation's own readable refusal
                outcome, error = "job_idle", self._t(exc.ui_key)
            else:
                error, detail = payload.error_message(exc, self.lang), str(exc)
        try:
            if error is not None:
                self._show_error(error, detail)
            elif result is not None and done is not None:
                done(result)
            elif result is not None:
                lines = payload.result_lines(result.layer.name(), result.recipe_path,
                                             result.warnings, self.lang)
                self.result_label.setText("\n".join(lines + self._model_line(result)))
                self.notice_label.setVisible(payload.NOT_ENGLISH_WARNING in result.warnings)
            if error is None and before is not None and len(before["sources"]) > 1:
                self.result_label.setText("\n".join(filter(None, [
                    self.result_label.text(),
                    self._t("sources_mixed", images=", ".join(before["sources"]))])))
            self._refresh_images()
            self._set_busy(None)
            if outcome == "job_done" and job_key in REMOVAL_JOBS and self._scene is not None:
                self._landscape_pending = True  # the new sky goes over what was removed now
            if self._portrait_pending:  # a Portrait change made while the job ran (S10)
                self._portrait_pending = False
                QTimer.singleShot(0, self.on_portrait_live)
            if self._landscape_pending:  # the same for Landscape
                self._landscape_pending = False
                QTimer.singleShot(0, self.on_landscape_live)
            self.job_label.setText(self._t(outcome, job=name))
            self._sync_marks()  # the marks the job used up forget their pieces and refine
            self._update_area()  # the area line says what is left (a used-up mark is gone)
            self.check_server()  # the server state can change around a job: refresh both labels
        except RuntimeError:  # the panel was deleted while the job ran
            self._job = None
        finally:
            engine.close()

    def _source_snapshot(self, doc):
        """The layers and images a job starts from (None when the operations cannot tell)."""
        snapshot = getattr(self._ops, "source_snapshot", None)
        if snapshot is None or getattr(self._ops, "tag_new", None) is None:
            return None
        return snapshot(doc)

    def _refresh_images(self):
        """The images of the active document, in the Save tab's list."""
        lister = getattr(self._ops, "image_sources", None)
        if lister is None or not hasattr(self, "save_image_combo"):
            return
        try:
            doc = self._document()
            images = lister(doc)
        except Exception:  # noqa: BLE001 - no document yet: an empty list
            images = []
        current = self.save_image_combo.currentData()
        self.save_image_combo.clear()
        for image in images:
            self.save_image_combo.addItem(image, image)
        if current in images:
            self.save_image_combo.setCurrentIndex(images.index(current))

    def on_consolidate(self):
        """Put one image and its own changes into a "Final image" layer."""
        if self._job is not None:
            return
        self._clear_error()
        try:
            doc = self._document()
            source = self.save_image_combo.currentData()
            if not source:
                raise _InputError("error_no_image")
            layer = self._ops.consolidate(doc, source)
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang), str(exc))
        self.result_label.setText(self._t("consolidated", layer=layer.name()))
        self._refresh_images()

    def on_flatten(self):
        """What the screen shows, without the plugin's marks and masks, into one "Flat image"
        layer; the layers that went into it are hidden, never deleted."""
        if self._job is not None:
            return
        self._clear_error()
        try:
            layer = self._ops.flatten_visible(self._document())
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            if getattr(exc, "ui_key", None):
                return self._show_error(self._t(exc.ui_key))
            return self._show_error(payload.error_message(exc, self.lang), str(exc))
        self.result_label.setText(self._t("flat_done", layer=layer.name()))
        self._refresh_images()

    def _ask_flatten_all(self):
        """True when the user confirms Flatten completely."""
        from PyQt5.QtWidgets import QMessageBox
        answer = QMessageBox.question(self, self._t("flat_all"), self._t("flat_all_ask"),
                                      QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        return answer == QMessageBox.Yes

    def on_flatten_all(self):
        """One layer with every change seen so far; the other layers, the marks and the masks go
        (asked first). What the plugin knew about the old layers is forgotten."""
        if self._job is not None:
            return
        self._clear_error()
        try:
            doc = self._document()
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        if not self._ask_flatten_all():
            return
        try:
            self._ops.flatten_all(doc)
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            if getattr(exc, "ui_key", None):
                return self._show_error(self._t(exc.ui_key))
            return self._show_error(payload.error_message(exc, self.lang), str(exc))
        self._forget_layers()
        self.result_label.setText(self._t("flat_all_done"))
        self._refresh_images()
        self._update_area()

    def _forget_layers(self):
        """The document's layers were replaced: the analyzed faces and scene, the found pieces,
        the added object and the masks being refined belong to layers that are gone."""
        if self._scene is not None:
            self._landscape_done()
        if self._portrait_parts is not None:
            self._portrait_parts = None
            self._set_masks_button(False)
            self._portrait_enable(False)
        self._mark_pieces.clear()
        self._added_layer = None
        self.add_integrate_button.hide()
        for kind in list(self.mask_panels):
            self._forget_refine(kind)

    def _set_busy(self, engine, name=None):
        self._job = engine
        for button in self.action_buttons:
            button.setEnabled(engine is None)
        self.cancel_button.setEnabled(engine is not None)
        if engine is None:
            self._reset_progress()
        else:
            self._stage_index = -1
            self.progress_bar.setRange(0, 0)  # busy until the first stage reports
            self.progress_bar.show()
        if name:
            self.job_label.setText(self._t("job_running", job=name))

    def _reset_progress(self):
        self._stage_index = -1
        self.progress_label.setStyleSheet("")
        self.progress_bar.setRange(0, PROGRESS_SCALE)
        self.progress_bar.setValue(0)
        self.progress_bar.hide()
        self.progress_label.setText("")
        self.progress_label.hide()

    def _on_progress(self, engine, event):
        """GUI thread: one operations.progress.ProgressEvent of the running job. Stage starts
        show a busy bar (no step count yet: also the fallback without ComfyUI's websocket);
        sampler steps show the overall advance. Late steps of an earlier stage are ignored."""
        if self._job is not engine or engine.cancelled or event.index < self._stage_index:
            return
        try:
            self._stage_index = event.index
            stage = self._t("stage." + event.stage)
            if event.determinate:
                stage = self._t("stage_steps", stage=stage, value=event.value, maximum=event.maximum)
                self.progress_bar.setRange(0, PROGRESS_SCALE)
                self.progress_bar.setValue(event.overall(PROGRESS_SCALE))
            else:
                self.progress_bar.setRange(0, 0)
            self.progress_label.setText(self._t("stage_line", stage=stage, index=event.index + 1,
                                                count=event.count))
            self.progress_label.show()
        except RuntimeError:  # the panel was deleted while the job ran
            pass

    def _clear_error(self):
        self.error_label.setText("")
        self.error_label.setToolTip("")

    def _show_error(self, text, detail=""):
        """Show a readable error; `detail` (the technical text) is its tooltip."""
        self.error_label.setText(text)
        self.error_label.setToolTip(detail)
