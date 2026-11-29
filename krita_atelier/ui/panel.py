"""The Krita Atelier panel: prompt enhancement, style, references and the Phase 1 operations.

`AtelierPanel` is a plain QWidget so it can be built and driven in tests; `docker.AtelierDocker`
only wraps it. Everything it needs is injectable: the engine factory, the operations, the
enhancer and the `Krita.instance` accessor. Operations run on the GUI thread (they call Krita),
with their engine calls moved to a worker thread by `worker.ThreadedEngine` (see `worker`).

Requires PyQt5; import only from code running inside Krita.
"""
from types import SimpleNamespace

from PyQt5.QtCore import QLocale
from PyQt5.QtGui import QImage
from PyQt5.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog,
                             QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                             QPlainTextEdit, QProgressBar, QPushButton, QRadioButton, QSpinBox,
                             QVBoxLayout, QWidget)

from ..comfyui.client import DEFAULT_URL, ComfyClient
from ..comfyui.server import ensure_server as ensure_comfy_server
from ..operations.plan import DEFAULT_MODIFY_STRENGTH, MODIFY_STRENGTH_RANGE, mark_brush_size
from ..prompting.enhancer import EnhancedPrompt, detect_language, enhance
from ..interview.questions import build_interview, interview_section
from ..prompting.llm import OllamaClient, enhance_with_llm, ensure_server
from . import payload
from .catalog_picker import CatalogPicker
from .thumbnail_grid import ThumbnailGrid
from .i18n import pick_language, tr
from .worker import ThreadedEngine, start_async

EXPAND_SIDES = ("left", "top", "right", "bottom")
MAX_EXPAND = 4096
PROGRESS_SCALE = 1000  # progress bar range: overall advance of the job in thousandths


def default_operations():
    """The real use cases (imported here: they need Krita)."""
    from ..operations import mark, plan
    from ..operations.add_object import add_object
    from ..operations.finishing import apply_finishing
    from ..operations.selective_color import apply_color
    from ..operations.technique_mix import mix
    from ..vision import segment
    from ..operations.expand_canvas import expand
    from ..operations.generate import generate
    from ..operations.modify_area import modify
    from ..operations.remove_object import remove
    from ..operations.replace_object import replace
    from ..operations.upscale import upscale
    return SimpleNamespace(generate=generate, remove=remove, add_object=add_object, expand=expand,
                           upscale=upscale, replace=replace, modify=modify,
                           placement_from_selection=plan.placement_from_selection,
                           placement_from_bbox=plan.placement_from_bbox,
                           ensure_mark=mark.ensure_mark, clear_mark=mark.clear_mark,
                           mask_selection=mark.mask_selection, mark_bbox=mark.mark_bbox,
                           activate_brush=mark.activate_brush, apply_color=apply_color,
                           apply_finishing=apply_finishing, find_subject=segment.find, mix=mix)


def _krita_instance():
    from krita import Krita
    return Krita.instance()


class _InputError(Exception):
    """A missing or invalid input; `key` is the i18n message to show."""

    def __init__(self, key):
        super().__init__(key)
        self.key = key


class AtelierPanel(QWidget):
    def __init__(self, parent=None, engine_factory=ComfyClient, operations=None, enhancer=None,
                 krita_instance=_krita_instance, language=None, server_url=DEFAULT_URL,
                 llm_client=None, llm_starter=None, analyzer=None, thumbnail_renderer=None,
                 server_starter=None):
        super().__init__(parent)
        self.lang = language or pick_language(QLocale().name())
        self._engine = engine_factory()
        self._ops = operations or default_operations()
        self._enhance = enhancer or enhance
        self._llm_client = llm_client or OllamaClient
        self._llm_starter = llm_starter or ensure_server
        self._server_starter = server_starter or ensure_comfy_server
        self._analyzer = analyzer
        self._thumbnail_renderer = thumbnail_renderer
        self._llm_preference = None  # explicit user choice; a status probe never overrides it
        self._llm_programmatic = False
        self._pending_translation = None
        self._subject_mask = None
        self._interview_questions, self._interview_widgets, self._interview_section = [], {}, None
        self._analyses = []
        self._krita = krita_instance
        self._server_url = server_url
        self._job = None  # ThreadedEngine of the running job
        self.reference_widgets = []  # (path, weight spin, remove button, row widget)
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
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(self._t("prompt")))
        self.prompt_edit = QPlainTextEdit(self)
        self.prompt_edit.setPlaceholderText(self._t("prompt_placeholder"))
        self.prompt_edit.setMaximumHeight(80)
        layout.addWidget(self.prompt_edit)
        llm_row = QHBoxLayout()
        self.llm_toggle = QCheckBox(self._t("llm_toggle"), self)
        self.llm_toggle.setToolTip(self._t("llm_tooltip"))
        self.llm_toggle.setChecked(False)
        self.llm_toggle.toggled.connect(self._llm_choice)
        self.llm_label = QLabel(self._t("llm_unknown"), self)
        self.llm_start_button = self._button("start_llm", self.on_start_llm)
        self.llm_start_button.hide()
        llm_row.addWidget(self.llm_toggle)
        llm_row.addWidget(self.llm_label)
        llm_row.addWidget(self.llm_start_button)
        layout.addLayout(llm_row)
        self.translation_box = QGroupBox(self._t("translation_title"), self)
        translation_form = QVBoxLayout(self.translation_box)
        self.translation_original = QLabel(self.translation_box)
        self.translation_original.setWordWrap(True)
        self.translation_text = QLabel(self.translation_box)
        self.translation_text.setWordWrap(True)
        translation_form.addWidget(self.translation_original)
        translation_form.addWidget(self.translation_text)
        translation_buttons = QHBoxLayout()
        self.use_translation_button = self._button("use_translation", self.on_use_translation)
        self.edit_translation_button = self._button("edit_translation", self.on_edit_translation)
        translation_buttons.addWidget(self.use_translation_button)
        translation_buttons.addWidget(self.edit_translation_button)
        translation_form.addLayout(translation_buttons)
        self.translation_box.hide()
        layout.addWidget(self.translation_box)
        self.enhance_button = self._button("enhance", self.on_enhance)
        layout.addWidget(self.enhance_button)
        self.notice_label = QLabel(self._t("notice_not_english"), self)
        self.notice_label.setWordWrap(True)
        self.notice_label.setStyleSheet("color: #b8860b;")
        self.notice_label.hide()
        layout.addWidget(self.notice_label)
        self.positive_edit, self.negative_edit = QPlainTextEdit(self), QPlainTextEdit(self)
        for key, edit in (("positive", self.positive_edit), ("negative", self.negative_edit)):
            layout.addWidget(QLabel(self._t(key)))
            edit.setMaximumHeight(70)
            layout.addWidget(edit)

        layout.addWidget(self._build_style())
        layout.addWidget(self._build_references())

        seed_row = QHBoxLayout()
        seed_row.addWidget(QLabel(self._t("seed")))
        self.seed_edit = QLineEdit(self)
        self.seed_edit.setPlaceholderText(self._t("seed_placeholder"))
        seed_row.addWidget(self.seed_edit)
        layout.addLayout(seed_row)

        layout.addWidget(self._build_interview())
        layout.addWidget(self._build_operations())
        layout.addWidget(self._build_finish())

        self.cancel_button = self._button("cancel", self.on_cancel)
        self.cancel_button.setEnabled(False)
        layout.addWidget(self.cancel_button)
        self.progress_label = QLabel("", self)
        self.progress_bar = QProgressBar(self)
        self.progress_bar.setObjectName("progress")
        layout.addWidget(self.progress_label)
        layout.addWidget(self.progress_bar)
        self._reset_progress()
        self.server_label, self.job_label = QLabel(self._t("server_unknown")), QLabel(self._t("job_idle"))
        self.result_label, self.error_label = QLabel(self._t("result_none")), QLabel("")
        self.error_label.setStyleSheet("color: #c0392b;")
        for label in (self.server_label, self.job_label, self.result_label, self.error_label):
            label.setWordWrap(True)
            layout.addWidget(label)
        self.check_server_button = self._button("check_server", self.check_server)
        layout.addWidget(self.check_server_button)
        self.server_start_button = self._button("start_server", self.on_start_server)
        self.server_start_button.hide()
        layout.addWidget(self.server_start_button)
        layout.addStretch(1)

        self.action_buttons = [self.enhance_button, self.add_reference_button, self.generate_button,
                               self.replace_improve_button, self.modify_improve_button,
                               self.object_improve_button, self.mix_button, self.find_subject_button,
                               self.colour_button, self.finish_button, self.analyze_button,
                               self.apply_interview_button, self.examples_button,
                               *self.mark_buttons.values(), *self.clear_mark_buttons.values(),
                               self.remove_button, self.replace_button, self.modify_button,
                               self.add_object_button, self.expand_button, self.upscale2_button,
                               self.upscale4_button, self.check_server_button,
                               self.server_start_button]

    def _build_style(self):
        box = QGroupBox(self._t("style"), self)
        layout = QVBoxLayout(box)
        row = QHBoxLayout()
        self.photo_radio = QRadioButton(self._t("photo"), box)
        self.painting_radio = QRadioButton(self._t("painting"), box)
        self.photo_radio.setChecked(True)
        group = QButtonGroup(box)
        for radio in (self.photo_radio, self.painting_radio):
            group.addButton(radio)
            row.addWidget(radio)
            radio.toggled.connect(self._update_style)
        layout.addLayout(row)
        self.techniques_box = QWidget(box)
        grid = QGridLayout(self.techniques_box)
        grid.setContentsMargins(0, 0, 0, 0)
        self.technique_widgets = {}
        for i, (key, label) in enumerate(payload.technique_rows(self.lang)):
            checkbox, spin = QCheckBox(label, self.techniques_box), QDoubleSpinBox(self.techniques_box)
            spin.setRange(*payload.TECHNIQUE_WEIGHT_RANGE)
            spin.setSingleStep(0.1)
            spin.setDecimals(2)
            spin.setValue(1.0)
            grid.addWidget(checkbox, i, 0)
            grid.addWidget(spin, i, 1)
            self.technique_widgets[key] = (checkbox, spin)
        self.catalog_picker = CatalogPicker(self.lang, self.techniques_box)
        grid.addWidget(self.catalog_picker, len(self.technique_widgets), 0, 1, 2)
        self.mix_regions_check = QCheckBox(self._t("mix_regions"), self.techniques_box)
        grid.addWidget(self.mix_regions_check, len(self.technique_widgets) + 1, 0, 1, 2)
        self.mix_button = self._button("mix", self.on_mix)
        grid.addWidget(self.mix_button, len(self.technique_widgets) + 2, 0, 1, 2)
        self.estimate_label = QLabel("", self.techniques_box)
        grid.addWidget(self.estimate_label, len(self.technique_widgets) + 3, 0, 1, 2)
        self.examples_button = self._button("show_examples", self.on_show_examples)
        grid.addWidget(self.examples_button, len(self.technique_widgets) + 4, 0, 1, 2)
        self.thumbnail_grid = ThumbnailGrid(self.lang, self._engine, self.techniques_box,
                                            renderer=self._thumbnail_renderer)
        grid.addWidget(self.thumbnail_grid, len(self.technique_widgets) + 5, 0, 1, 2)
        layout.addWidget(self.techniques_box)
        self.techniques_box.hide()
        return box

    def _build_interview(self):
        box = QGroupBox(self._t("interview"), self)
        layout = QVBoxLayout(box)
        self.analyze_button = self._button("analyze_references", self.on_analyze_references)
        layout.addWidget(self.analyze_button)
        self.interview_layout = QVBoxLayout()
        layout.addLayout(self.interview_layout)
        self.interview_summary = QLabel("", box)
        self.interview_summary.setWordWrap(True)
        layout.addWidget(self.interview_summary)
        self.apply_interview_button = self._button("apply_answers", self.on_apply_interview)
        layout.addWidget(self.apply_interview_button)
        return box

    def _build_finish(self):
        box = QGroupBox(self._t("finish"), self)
        layout = QVBoxLayout(box)
        row = QHBoxLayout()
        self.subject_edit = QLineEdit(box)
        self.subject_edit.setPlaceholderText(self._t("subject_placeholder"))
        self.find_subject_button = self._button("find_subject", self.on_find_subject)
        row.addWidget(self.subject_edit)
        row.addWidget(self.find_subject_button)
        layout.addLayout(row)
        self.subject_label = QLabel(self._t("subject_none"), box)
        layout.addWidget(self.subject_label)
        colour_row = QHBoxLayout()
        self.colour_combo = QComboBox(box)
        for key in ("full", "bw", "sepia", "per_object"):
            self.colour_combo.addItem(self._t("colour_" + key), key)
        self.colour_button = self._button("apply_colour", self.on_apply_colour)
        colour_row.addWidget(QLabel(self._t("colour"), box))
        colour_row.addWidget(self.colour_combo)
        colour_row.addWidget(self.colour_button)
        layout.addLayout(colour_row)
        checks = QHBoxLayout()
        self.finish_checks = {}
        for key in ("tone", "focus", "depth_of_field", "vignette", "grain"):
            check = QCheckBox(self._t("finish_" + key), box)
            self.finish_checks[key] = check
            checks.addWidget(check)
        layout.addLayout(checks)
        self.finish_button = self._button("apply_finishing", self.on_apply_finishing)
        layout.addWidget(self.finish_button)
        self.confirm_label = QLabel("", box)
        self.confirm_label.setWordWrap(True)
        layout.addWidget(self.confirm_label)
        self.colour_combo.currentIndexChanged.connect(self._update_confirm)
        for check in self.finish_checks.values():
            check.toggled.connect(self._update_confirm)
        return box

    def _build_references(self):
        box = QGroupBox(self._t("references"), self)
        layout = QVBoxLayout(box)
        self._references_layout = QVBoxLayout()
        layout.addLayout(self._references_layout)
        self.add_reference_button = self._button("add_reference", self.on_choose_references)
        layout.addWidget(self.add_reference_button)
        return box

    @staticmethod
    def _field_row(parent, field, button):
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(field)
        row.addWidget(button)
        return row

    def _mark_row(self, operation):
        """This operation's "Mark with brush" and "Clear mark" buttons, with its own layer/colour."""
        row = QHBoxLayout()
        mark = self._button("mark_brush", lambda: self.on_mark(operation))
        mark.setToolTip(self._t("mark_add_tooltip" if operation == "add" else "mark_tooltip"))
        clear = self._button("clear_mark", lambda: self.on_clear_mark(operation))
        self.mark_buttons[operation] = mark
        self.clear_mark_buttons[operation] = clear
        row.addWidget(mark)
        row.addWidget(clear)
        return row

    def _build_operations(self):
        box = QWidget(self)
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        self.mark_buttons, self.clear_mark_buttons = {}, {}
        self.generate_button = self._button("generate", self.on_generate)
        layout.addWidget(self.generate_button)
        self.remove_button = self._button("remove_object", self.on_remove)
        layout.addWidget(self.remove_button)
        layout.addLayout(self._mark_row("remove"))

        replace_box = QGroupBox(self._t("replace"), box)
        form = QFormLayout(replace_box)
        self.replace_edit = QLineEdit(replace_box)
        self.replace_improve_button = self._button("improve", lambda: self.on_improve("replace"))
        form.addRow(self._t("replace_prompt"), self._field_row(replace_box, self.replace_edit,
                                                               self.replace_improve_button))
        form.addRow(self._mark_row("replace"))
        self.replace_button = self._button("replace", self.on_replace)
        form.addRow(self.replace_button)
        layout.addWidget(replace_box)

        modify_box = QGroupBox(self._t("modify"), box)
        form = QFormLayout(modify_box)
        self.modify_edit = QLineEdit(modify_box)
        self.modify_strength = QDoubleSpinBox(modify_box)
        self.modify_strength.setRange(*MODIFY_STRENGTH_RANGE)
        self.modify_strength.setSingleStep(0.05)
        self.modify_strength.setDecimals(2)
        self.modify_strength.setValue(DEFAULT_MODIFY_STRENGTH)
        self.modify_improve_button = self._button("improve", lambda: self.on_improve("modify"))
        form.addRow(self._t("modify_prompt"), self._field_row(modify_box, self.modify_edit,
                                                              self.modify_improve_button))
        form.addRow(self._t("modify_strength"), self.modify_strength)
        form.addRow(self._mark_row("modify"))
        self.modify_button = self._button("modify", self.on_modify)
        form.addRow(self.modify_button)
        layout.addWidget(modify_box)

        add_box = QGroupBox(self._t("add_object"), box)
        form = QFormLayout(add_box)
        self.object_edit = QLineEdit(add_box)
        self.light_combo = QComboBox(add_box)
        for side in ("left", "right"):
            self.light_combo.addItem(self._t(side), side)
        self.object_improve_button = self._button("improve", lambda: self.on_improve("add"))
        form.addRow(self._t("object_prompt"), self._field_row(add_box, self.object_edit,
                                                              self.object_improve_button))
        form.addRow(self._t("light_from"), self.light_combo)
        form.addRow(self._mark_row("add"))
        self.add_object_button = self._button("add_object", self.on_add_object)
        form.addRow(self.add_object_button)
        layout.addWidget(add_box)

        # One mark per operation; the remove one keeps the old attribute names for callers/tests.
        self.mark_button, self.clear_mark_button = self.mark_buttons["remove"], self.clear_mark_buttons["remove"]

        expand_box = QGroupBox(self._t("expand"), box)
        grid = QGridLayout(expand_box)
        self.expand_spins = {}
        for i, side in enumerate(EXPAND_SIDES):
            spin = QSpinBox(expand_box)
            spin.setRange(0, MAX_EXPAND)
            spin.setSingleStep(64)
            spin.setSuffix(" px")
            grid.addWidget(QLabel(self._t(side)), i // 2, (i % 2) * 2)
            grid.addWidget(spin, i // 2, (i % 2) * 2 + 1)
            self.expand_spins[side] = spin
        self.expand_button = self._button("expand", self.on_expand)
        grid.addWidget(self.expand_button, 2, 0, 1, 4)
        layout.addWidget(expand_box)

        row = QHBoxLayout()
        self.upscale2_button = self._button("upscale_x2", lambda: self.on_upscale(2))
        self.upscale4_button = self._button("upscale_x4", lambda: self.on_upscale(4))
        row.addWidget(self.upscale2_button)
        row.addWidget(self.upscale4_button)
        layout.addLayout(row)
        return box

    def _update_style(self):
        self.techniques_box.setVisible(self.painting_radio.isChecked())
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
        for widget in (name, spin, remove):
            layout.addWidget(widget)
        self._references_layout.addWidget(row)
        self.reference_widgets.append(entry)

    def _remove_reference(self, entry):
        self.reference_widgets.remove(entry)
        entry[3].setParent(None)
        entry[3].deleteLater()

    def reference_rows(self):
        return [(path, spin.value()) for path, spin, _, _ in self.reference_widgets]

    def on_choose_references(self):
        paths, _ = QFileDialog.getOpenFileNames(self, self._t("choose_references"), "",
                                                "Images (*.png *.jpg *.jpeg *.webp *.bmp)")
        for path in paths:
            self.add_reference(path)

    # ----- inputs -----
    def _style(self):
        return "painting" if self.painting_radio.isChecked() else "photo"

    def _techniques(self):
        if self._style() != "painting":
            return []
        legacy = payload.selected_techniques(
            [(key, cb.isChecked(), spin.value()) for key, (cb, spin) in self.technique_widgets.items()])
        return list(legacy) + [(item_id, weight) for item_id, weight in self.catalog_picker.chosen()
                               if item_id not in self.technique_widgets]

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
        """This operation's painted mark, else the active selection (operations.mark)."""
        selection = self._ops.mask_selection(doc, operation)
        if selection is None:
            raise _InputError(missing_key)
        return selection

    @staticmethod
    def _selection(doc, missing_key):
        selection = doc.selection()
        if selection is None or selection.width() <= 0 or selection.height() <= 0:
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
        }[key]

    def on_improve(self, key):
        """Translate and improve a modifier's text with the local model or the rules."""
        field, button, empty_key, store = self._modifier(key)
        self._clear_error()
        text = field.text().strip()
        if not text:
            return self._show_error(self._t(empty_key))
        if self.llm_toggle.isChecked():
            client = self._llm_client() if callable(self._llm_client) else self._llm_client
            button.setEnabled(False)
            self.result_label.setText(self._t("improving"))
            start_async(lambda: enhance_with_llm(text, "photo", client=client),
                        lambda enhanced, error: self._improved(field, button, store, enhanced, error))
            return
        try:
            enhanced = self._enhance(text, "photo", ())
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        self._improved(field, button, store, enhanced, None)

    def _improved(self, field, button, store, enhanced, error):
        try:
            button.setEnabled(True)
            if error is not None or enhanced is None:
                return self._show_error(payload.error_message(error or RuntimeError("no answer"), self.lang))
            self._apply_improved(field, store, enhanced, field.text())
        except RuntimeError:  # the panel was deleted while the model answered
            pass

    def _apply_improved(self, field, store, enhanced, original):
        field.setText(enhanced.positive)
        setattr(self, store, (enhanced.positive, enhanced, original))
        fallback = self.llm_toggle.isChecked() and enhanced.source != "llm"
        untranslated = detect_language(original) != "en"
        self.notice_label.setText(self._t("notice_llm_fallback" if fallback else "notice_not_english"))
        self.notice_label.setVisible(fallback or untranslated)
        self.result_label.setText(self._t("enhanced_with",
                                          engine="llm" if enhanced.source == "llm" else "rules"))

    def _prepare_modifier(self, field, store, empty_key, then):
        """Translate/improve a modifier text before its job when the user did not press Improve.

        With the local model on this runs off the GUI thread; without it the rules improve the text
        and the non-English notice stays visible. When the text is already improved, the job starts
        at once."""
        text = field.text().strip()
        if not text:
            return self._show_error(self._t(empty_key))
        if self._improved_text(field, store) is not None:
            return then()
        if self.llm_toggle.isChecked():
            client = self._llm_client() if callable(self._llm_client) else self._llm_client
            self._set_preparing(True)
            start_async(lambda: enhance_with_llm(text, "photo", client=client),
                        lambda enhanced, error: self._after_prepare(field, store, then, text,
                                                                    enhanced, error))
            return
        try:
            enhanced = self._enhance(text, "photo", ())
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        self._after_prepare(field, store, then, text, enhanced, None)

    def _after_prepare(self, field, store, then, original, enhanced, error):
        try:
            self._set_preparing(False)
            if error is not None or enhanced is None:
                return self._show_error(payload.error_message(error or RuntimeError("no answer"), self.lang))
            self._apply_improved(field, store, enhanced, original)
            if self._confirm_translation("field", field, store, original, enhanced, then):
                return
            then()
        except RuntimeError:  # the panel was deleted while the model answered
            pass

    def _confirm_translation(self, kind, field, store, original, enhanced, then):
        """A job is about to use a translation: show original and translation and wait for the
        user the first time (a non-English text that the model translated)."""
        if enhanced.source != "llm" or detect_language(original) == "en":
            return False
        self._pending_translation = (kind, field, store, original, enhanced, then)
        self.translation_original.setText(self._t("translation_original", text=original))
        self.translation_text.setText(self._t("translation_text", text=enhanced.positive))
        self.translation_box.show()
        self._set_preparing(True)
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

    def _set_preparing(self, flag):
        for button in self.action_buttons:
            button.setEnabled(not flag)
        self.cancel_button.setEnabled(False)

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
        def job(enhanced):
            def run(doc, engine, progress):
                return self._ops.generate(
                    doc, self._prompt(), style=self._style(), techniques=self._techniques(),
                    references=payload.reference_payload(self.reference_rows()), seed=self._seed(),
                    enhanced=enhanced, engine=engine, on_progress=progress,
                    analysis=self._analysis_payload(), interview=self._interview_section)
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
            self._set_preparing(True)
            start_async(lambda: enhance_with_llm(prompt, style, techniques, client=client),
                        lambda enhanced, error: self._prompt_ready(enhanced, error, then, prompt))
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
        self._run("remove_object", lambda doc, engine, progress: self._ops.remove(
            doc, self._mask(doc, "error_no_selection_remove", "remove"), seed=self._seed(),
            engine=engine, on_progress=progress))

    def on_replace(self):
        def job(doc, engine, progress):
            prompt = self.replace_edit.text().strip()
            if not prompt:
                raise _InputError("error_empty_replace")
            return self._ops.replace(doc, self._mask(doc, "error_no_mask_replace", "replace"), prompt,
                                     seed=self._seed(), engine=engine, on_progress=progress,
                                     enhanced=self._improved_text(self.replace_edit, "_replace_enhanced"),
                                     original_prompt=self._original_text(self.replace_edit,
                                                                         "_replace_enhanced"))
        self._prepare_modifier(self.replace_edit, "_replace_enhanced", "error_empty_replace",
                               lambda: self._run("replace", job))

    def on_modify(self):
        def job(doc, engine, progress):
            prompt = self.modify_edit.text().strip()
            if not prompt:
                raise _InputError("error_empty_modify")
            return self._ops.modify(doc, self._mask(doc, "error_no_mask_modify", "modify"), prompt,
                                    strength=round(self.modify_strength.value(), 2), seed=self._seed(),
                                    engine=engine, on_progress=progress,
                                    enhanced=self._improved_text(self.modify_edit, "_modify_enhanced"),
                                    original_prompt=self._original_text(self.modify_edit,
                                                                        "_modify_enhanced"))
        self._prepare_modifier(self.modify_edit, "_modify_enhanced", "error_empty_modify",
                               lambda: self._run("modify", job))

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
        if info.get("tool") and info.get("view"):  # a real window: the brush is active with its color
            key = "mark_ready_add" if operation == "add" else "mark_ready_brush"
            self.result_label.setText(self._t(key, size=mark_brush_size(doc.width(), doc.height())))
        else:  # no view (headless) or no brush action: say what to paint and leave the brush alone
            self.result_label.setText(self._t("mark_ready_add" if operation == "add" else "mark_ready"))

    def on_clear_mark(self, operation="remove"):
        if self._job is not None:
            return
        self._clear_error()
        try:
            removed = self._ops.clear_mark(self._document(), operation)
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        self.result_label.setText(self._t("mark_cleared" if removed else "mark_none"))

    def on_add_object(self):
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
            return self._ops.add_object(doc, prompt, feet_x=feet_x, feet_y=feet_y, height=height,
                                        light_from=self.light_combo.currentData(), seed=self._seed(),
                                        engine=engine, on_progress=progress,
                                        enhanced=self._improved_text(self.object_edit, "_object_enhanced"),
                                        original_prompt=self._original_text(self.object_edit,
                                                                            "_object_enhanced"))
        self._prepare_modifier(self.object_edit, "_object_enhanced", "error_empty_object",
                               lambda: self._run("add_object", job))

    def _inverted_subject(self):
        from ..operations.plan import invert_mask
        from ..workbench import nodes
        data = invert_mask(nodes.gray_bytes(self._subject_mask))
        return QImage(bytes(data), self._subject_mask.width(), self._subject_mask.height(),
                      self._subject_mask.width(), QImage.Format_Grayscale8).copy()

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
        techniques = [key for key, _ in self._techniques()]
        if not techniques:
            return self._show_error(self._t("error_no_techniques"))
        prompt = self._prompt(required=False)
        if not prompt:
            return self._show_error(self._t("error_empty_prompt"))
        self._set_preparing(True)
        self.result_label.setText(self._t("rendering_examples"))
        self.thumbnail_grid.render(prompt, techniques, on_done=self._examples_done)

    def _examples_done(self, results):
        try:
            self._set_preparing(False)
            self.result_label.setText(self._t("examples_done", count=len(results)))
        except RuntimeError:  # the panel was deleted while the engine worked
            pass

    def on_mix(self):
        def job(doc, engine, progress):
            prompt = self._prompt()
            techniques = self._techniques()
            if not techniques:
                raise _InputError("error_no_techniques")
            region = self.mix_regions_check.isChecked()
            if region and self._subject_mask is None:
                raise _InputError("error_no_subject")
            choices, masks = [], {}
            for index, (key, weight) in enumerate(techniques):
                name = ""
                if region and index == 0:
                    name = "subject"
                elif region and index == 1:
                    name = "background"
                choices.append(SimpleNamespace(technique=key, weight=weight, region=name))
            if region:
                masks = {"subject": self._subject_mask, "background": self._inverted_subject()}
            return self._ops.mix(doc, prompt, choices, masks=masks, seed=self._seed(), engine=engine,
                                 on_progress=progress, analysis=self._analysis_payload(),
                                 interview=self._interview_section)
        self._run("mix", job, done=self._mix_done)

    def _mix_done(self, result):
        names = ", ".join(layer.name() for layer in result.layers)
        self.result_label.setText(self._t("mix_done", layers=names))
        if result.recipe_path:
            self.result_label.setText(self.result_label.text() + "\n" +
                                      self._t("result_recipe", path=str(result.recipe_path)))

    def on_find_subject(self):
        def job(doc, engine, progress):
            text = self.subject_edit.text().strip() or self._prompt(required=False)
            if not text:
                raise _InputError("error_empty_subject")
            return self._ops.find_subject(doc, text, engine=engine, on_progress=progress)
        self._run("find_subject", job, done=self._subject_found)

    def _subject_found(self, objects):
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
            if mode == "per_object" and self._subject_mask is None:
                raise _InputError("error_no_subject")
            masks = [self._subject_mask] if mode == "per_object" else []
            layers = self._ops.apply_color(self._document(), mode, masks=masks)
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        self.result_label.setText(self._t("colour_done", count=len(layers)))

    def on_apply_finishing(self):
        if self._job is not None:
            return
        self._clear_error()
        flags = {key: check.isChecked() for key, check in self.finish_checks.items()}
        try:
            if not any(flags.values()):
                raise _InputError("error_no_finishing")
            if (flags["focus"] or flags["depth_of_field"]) and self._subject_mask is None:
                raise _InputError("error_no_subject")
            options = SimpleNamespace(**flags)
            layers = self._ops.apply_finishing(self._document(), options,
                                               subject_mask=self._subject_mask)
        except _InputError as exc:
            return self._show_error(self._t(exc.key))
        except Exception as exc:  # noqa: BLE001 - shown as text, never a traceback
            return self._show_error(payload.error_message(exc, self.lang))
        self.result_label.setText(self._t("finishing_done", count=len(layers)))

    def _update_estimate(self):
        try:
            techniques = len(self._techniques()) or 1
            self.estimate_label.setText(payload.estimate_text(30, techniques, self.lang))
            self._update_confirm()
        except Exception:  # noqa: BLE001 - a half-built panel in tests
            pass

    def _update_confirm(self, *args):
        """The recipe summary and estimate shown before running (S11)."""
        try:
            finishing = [key for key, check in self.finish_checks.items() if check.isChecked()]
            self.confirm_label.setText(payload.summary(
                self._style(), self._techniques(), len(self.reference_rows()),
                self.colour_combo.currentData() or "full", finishing, self.lang))
        except Exception:  # noqa: BLE001 - a half-built panel in tests
            pass

    def on_expand(self):
        prompt = self._prompt(required=False)
        if not prompt:  # keep the built-in context prompt, with nothing to translate
            return self._expand_job(None)
        self._prepare_prompt(lambda enhanced: self._expand_job(enhanced))

    def _expand_job(self, enhanced):
        sides = {side: spin.value() for side, spin in self.expand_spins.items()}
        original = self._prompt(required=False)
        self._run("expand", lambda doc, engine, progress: self._ops.expand(
            doc, prompt=original, enhanced=enhanced, original_prompt=original,
            seed=self._seed(), engine=engine, on_progress=progress, **sides))

    def on_upscale(self, factor):
        self._run(f"upscale_x{factor}", lambda doc, engine, progress: self._ops.upscale(
            doc, factor, engine=engine, on_progress=progress))

    def on_cancel(self):
        if self._job is not None:
            self._job.cancel()
            self.cancel_button.setEnabled(False)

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
        except RuntimeError:  # the panel was deleted while the check ran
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
            self.server_start_button.setVisible(not (reachable and error is None))
        except RuntimeError:  # the panel was deleted while the check ran
            pass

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
        self._clear_error()
        name = self._t(job_key)
        engine = ThreadedEngine(self._engine)
        self._set_busy(engine, name)
        outcome, error, result = "job_failed", None, None
        try:
            result = job(self._document(), engine, lambda event: self._on_progress(engine, event))
            outcome = "job_done"
        except _InputError as exc:
            outcome, error = "job_idle", self._t(exc.key)
        except Exception as exc:  # noqa: BLE001 - every failure is shown as readable text
            if engine.cancelled:
                outcome, error = "job_cancelled", self._t("cancelled")
            else:
                error = payload.error_message(exc, self.lang)
        try:
            if error is not None:
                self._show_error(error)
            elif result is not None and done is not None:
                done(result)
            elif result is not None:
                self.result_label.setText("\n".join(payload.result_lines(
                    result.layer.name(), result.recipe_path, result.warnings, self.lang)))
                self.notice_label.setVisible(payload.NOT_ENGLISH_WARNING in result.warnings)
            self._set_busy(None)
            self.job_label.setText(self._t(outcome, job=name))
            self.check_server()  # the server state can change around a job: refresh both labels
        except RuntimeError:  # the panel was deleted while the job ran
            self._job = None
        finally:
            engine.close()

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

    def _show_error(self, text):
        self.error_label.setText(text)
