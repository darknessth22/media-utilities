"""Main application window (PySide6) — Phase 5: User Story 3.

Implements T007–T020:
  T007 – MainWindow skeleton + QStatusBar
  T008 – Frameless title bar with drag and QSizeGrip
  T009 – Fixed 180 px left sidebar with SVG nav items
  T010 – Main content area with section tab strip + primary action button
  T011 – Full Settings tab (quit_on_close, theme toggle, default paths)
  T012 – Download tab wired to core downloader
  T013 – Convert / Batch Convert tabs wired to core converter
  T014 – Trim tab with QMediaPlayer + QVideoWidget
  T015 – Document Convert tab wired to core document functions
  T016 – History tab with QAbstractTableModel
  T017 – Drag-and-drop via QDropEvent.mimeData().urls()
  T018 – QSystemTrayIcon integration (SystemTrayIcon from core/tray.py)
  T019 – Native notifications via tray.notify() on task completion
  T020 – closeEvent respects quit_on_close; minimises to tray when OFF
"""
from __future__ import annotations

import os
import sys
from typing import Optional

import math

from PySide6.QtCore import Qt, QPoint, QTimer, Signal, QPropertyAnimation, QEasingCurve, Property, QSize
from PySide6.QtGui import QColor, QPixmap, QPainter, QPen
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QGraphicsDropShadowEffect, QAbstractButton
from PySide6.QtWidgets import (
    QMainWindow, QDialog, QWidget, QFrame,
    QHBoxLayout, QVBoxLayout,
    QLabel, QPushButton, QCheckBox, QLineEdit,
    QComboBox, QFileDialog, QSizeGrip, QMenu,
    QTabBar, QStackedWidget, QScrollArea,
    QSizePolicy, QStatusBar, QSpinBox,
)

from core.settings import SettingsManager, UserSettings
from core.paths import resource_path
from core.i18n import I18n, tr
from core.tray import SystemTrayIcon
from core.extension_bridge import ExtensionBridge
from core.version import VERSION as APP_VERSION
from gui.tabs.download_section import DownloadSection
from gui.tabs.convert_section import ConvertSection
from gui.tabs.trim_section import TrimSection
from gui.tabs.document_section import DocumentSection
from gui.tabs.gif_section import GifSection
from gui.tabs.compress_section import CompressSection
from gui.tabs.merge_section import MergeSection
from gui.tabs.collage_section import CollageSection
from gui.tabs.spatial_section import SpatialSection
from gui.tabs.history_section import HistorySection
from gui.tabs.mux_section import MuxSection
from gui.tabs.tutorial_section import TutorialSection, open_help_for_section, get_tutorial_entry
from gui.tabs.scrub_section import ScrubSection
from gui.tabs.chunk_section import ChunkSection
from gui.tabs.watermark_section import WatermarkSection
from gui.tabs.frame_grabber_section import FrameGrabberSection
from core.hotkey import GlobalHotkey
from gui.tabs.palette_section import PaletteSection
from gui.tabs.qr_section import QrSection
from gui.tabs.bg_eraser_section import BgEraserSection
from gui.tabs.pdf_toolkit_section import PdfToolkitSection
from gui.tabs.subtitles_section import SubtitlesSection
from gui.tabs.image_editor_section import ImageEditorSection
from gui.tabs.pixel_art_section import PixelArtSection
from gui.widgets.storage_card import StorageCard
from gui.tabs.bug_reporter import BugReporterSection
from core.edition import HAS_PRO
if HAS_PRO:
    from videl_pro.vocal_isolator_section import VocalIsolatorSection
    from videl_pro.upscaler_section import UpscalerSection
    from videl_pro.video_upscaler_section import VideoUpscalerSection
    from videl_pro.jumpcut_section import JumpcutSection
    from videl_pro.transcript_section import TranscriptSection
    from videl_pro.photo_restore_section import PhotoRestoreSection
    from videl_pro.folder_rules_section import FolderRulesSection
else:  # public build: the Pro tools are simply not there
    VocalIsolatorSection = UpscalerSection = VideoUpscalerSection = None
    JumpcutSection = TranscriptSection = PhotoRestoreSection = None
    FolderRulesSection = None
from gui.pages.home_page import HomePage, ToolsPage

# ── Animated toggle switch ───────────────────────────────────────────────────

class ToggleSwitchButton(QAbstractButton):
    """Pill-shaped toggle with a sliding knob, animated via QPropertyAnimation."""

    _DARK_ON   = QColor("#3B82F6")
    _DARK_OFF  = QColor("#1B2F4C")
    _LIGHT_ON  = QColor("#2563EB")
    _LIGHT_OFF = QColor("#D0D7DE")
    _KNOB_LEFT  = 3.0
    _KNOB_RIGHT = 23.0  # 44 - 18 - 3

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedSize(44, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._knob_x: float = self._KNOB_LEFT
        self._is_dark = True

        self._anim = QPropertyAnimation(self, b"knob_x", self)
        self._anim.setDuration(180)
        self._anim.setEasingCurve(QEasingCurve.Type.InOutCubic)

        self.toggled.connect(self._on_toggled)

    def _get_knob_x(self) -> float:
        return self._knob_x

    def _set_knob_x(self, val: float) -> None:
        self._knob_x = val
        self.update()

    knob_x = Property(float, _get_knob_x, _set_knob_x)

    def set_dark_mode(self, dark: bool) -> None:
        self._is_dark = dark
        self.update()

    def _on_toggled(self, checked: bool) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._knob_x)
        self._anim.setEndValue(self._KNOB_RIGHT if checked else self._KNOB_LEFT)
        self._anim.start()

    def setChecked(self, checked: bool) -> None:
        super().setChecked(checked)
        self._knob_x = self._KNOB_RIGHT if checked else self._KNOB_LEFT
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)

        track_on  = self._DARK_ON  if self._is_dark else self._LIGHT_ON
        track_off = self._DARK_OFF if self._is_dark else self._LIGHT_OFF

        # Interpolate track color based on knob position
        t = (self._knob_x - self._KNOB_LEFT) / (self._KNOB_RIGHT - self._KNOB_LEFT)
        t = max(0.0, min(1.0, t))
        r = int(track_off.red()   + t * (track_on.red()   - track_off.red()))
        g = int(track_off.green() + t * (track_on.green() - track_off.green()))
        b = int(track_off.blue()  + t * (track_on.blue()  - track_off.blue()))
        p.setBrush(QColor(r, g, b))
        p.drawRoundedRect(0, 0, 44, 24, 12, 12)

        # Knob
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(int(self._knob_x), 3, 18, 18)
        p.end()


# ── Asset path ────────────────────────────────────────────────────────────────
# resource_path resolves to sys._MEIPASS in frozen builds — the only reliable
# way to reach bundled datas. Do NOT use __file__ arithmetic: a frozen module's
# __file__ does not reliably point next to the extracted assets (icons vanished
# on the Linux AppImage that way, while locales loaded via resource_path fine).
_ICONS_DIR = resource_path("assets", "icons")
_APP_ICON = resource_path("assets", "videl_icon.png")
_APP_LOGO = resource_path("assets", "videl_logo.png")

# ── Section definitions ───────────────────────────────────────────────────────
# Static skeleton — translation keys only. Labels/tabs resolved at runtime via tr().
_SECTIONS_META = [
    {
        "id": "download",
        "cls": DownloadSection,
        "label_key": "section_download",
        "icon": "download.svg",
        "tab_keys": ["tab_media_download"],
        "action_key": "action_download",
    },
    {
        "id": "convert",
        "cls": ConvertSection,
        "batch": True,     # many files at once: Pro, or a free daily run
        "label_key": "section_convert",
        "icon": "convert.svg",
        "tab_keys": ["tab_convert", "tab_batch_convert"],
        "action_key": "action_convert",
    },
    {
        "id": "trim",
        "cls": TrimSection,
        "label_key": "section_trim",
        "icon": "trim.svg",
        "tab_keys": ["tab_trim_media"],
        "action_key": "action_trim",
    },
    {
        "id": "document",
        "cls": DocumentSection,
        "label_key": "section_document",
        "icon": "document.svg",
        "tab_keys": ["tab_document_convert", "tab_md_editor"],
        "action_key": "action_convert",
    },
    {
        "id": "gif",
        "cls": GifSection,
        "label_key": "section_gif",
        "icon": "gif.svg",
        "tab_keys": ["tab_gif_from_video"],
        "action_key": "action_create_gif",
    },
    {
        "id": "compress",
        "cls": CompressSection,
        "label_key": "section_compress",
        "icon": "compress.svg",
        "tab_keys": ["tab_compress_media"],
        "action_key": "action_compress",
    },
    {
        "id": "merge",
        "cls": MergeSection,
        "label_key": "section_merge",
        "icon": "merge.svg",
        "tab_keys": ["tab_merge_videos"],
        "action_key": "action_merge",
    },
    {
        "id": "collage",
        "cls": CollageSection,
        "label_key": "section_collage",
        "icon": "collage.svg",
        "tab_keys": ["tab_collage"],
        "action_key": "action_export_collage",
    },
    {
        "id": "spatial",
        "cls": SpatialSection,
        "label_key": "section_spatial",
        "icon": "spatial.svg",
        "tab_keys": ["tab_resize", "tab_crop", "tab_rotate_flip"],
        "action_key": "action_apply",
    },
    {
        "id": "mux",
        "cls": MuxSection,
        "label_key": "section_mux",
        "icon": "mux.svg",
        "tab_keys": ["tab_mute_video", "tab_replace_audio", "tab_add_audio"],
        "action_key": "action_apply",
    },
    {
        "id": "scrub",
        "cls": ScrubSection,
        "batch": True,     # many files at once: Pro, or a free daily run
        "label_key": "section_scrub",
        "icon": "scrub.svg",
        "tab_keys": ["tab_metadata_scrubber"],
        "action_key": "action_scrub",
    },
    {
        "id": "chunk",
        "cls": ChunkSection,
        "label_key": "section_chunk",
        "icon": "chunk.svg",
        "tab_keys": ["tab_smart_split"],
        "action_key": "action_split",
    },
    {
        "id": "watermark",
        "cls": WatermarkSection,
        "batch": True,     # many files at once: Pro, or a free daily run
        "label_key": "section_watermark",
        "icon": "watermark.svg",
        "tab_keys": ["tab_batch_watermark"],
        "action_key": "action_watermark",
    },
    {
        "id": "frame_grabber",
        "cls": FrameGrabberSection,
        "label_key": "section_frame_grabber",
        "icon": "frame.svg",
        "tab_keys": ["tab_grab_frame"],
        "action_key": "action_grab_frame",
    },
    {
        "id": "palette",
        "cls": PaletteSection,
        "label_key": "section_palette",
        "icon": "palette.svg",
        "tab_keys": ["tab_extract_palette", "tab_color_wheel"],
        "action_key": "action_extract",
    },
    {
        "id": "bg_eraser",
        "cls": BgEraserSection,
        "label_key": "section_bg_eraser",
        "icon": "bg_eraser.svg",
        "tab_keys": ["tab_remove_background", "tab_bg_erase"],
        # One label for two verbs (remove background / erase object) — the
        # sub-tab says which, so a neutral verb beats a wrong specific one.
        "action_key": "action_apply",
    },
    {
        "id": "vocal_isolator",
        "cls": VocalIsolatorSection,
        "pro": True,
        "label_key": "section_vocal_isolator",
        "icon": "vocal_isolator.svg",
        "tab_keys": ["tab_vocal_isolator"],
        "action_key": "action_isolate_vocals",
    },
    {
        "id": "upscaler",
        "cls": UpscalerSection,
        "pro": True,
        "label_key": "section_upscaler",
        "icon": "upscaler.svg",
        "tab_keys": ["tab_upscaler"],
        "action_key": "action_upscale",
    },
    {
        "id": "video_upscaler",
        "cls": VideoUpscalerSection,
        "pro": True,
        "label_key": "section_video_upscaler",
        "icon": "video_upscaler.svg",
        "tab_keys": ["tab_video_upscaler"],
        "action_key": "action_upscale_video",
    },
    {
        "id": "pdf_toolkit",
        "cls": PdfToolkitSection,
        "label_key": "section_pdf_toolkit",
        "icon": "document.svg",
        "tab_keys": ["tab_pdf_toolkit"],
        "action_key": "action_apply",
    },
    {
        "id": "jumpcut",
        "cls": JumpcutSection,
        "pro": True,
        "label_key": "section_jumpcut",
        "icon": "jumpcut.svg",
        "tab_keys": ["tab_jumpcut"],
        "action_key": "action_jumpcut",
    },
    {
        "id": "subtitles",
        "cls": SubtitlesSection,
        "label_key": "section_subtitles",
        "icon": "subtitles.svg",
        "tab_keys": ["tab_subtitles"],
        "action_key": "action_burn_subtitles",
    },
    {
        "id": "transcript",
        "cls": TranscriptSection,
        "pro": True,
        "label_key": "section_transcript",
        "icon": "transcript.svg",
        "tab_keys": ["tab_transcript"],
        "action_key": "action_transcribe",
    },
    {
        "id": "image_editor",
        "cls": ImageEditorSection,
        "batch": True,     # many files at once: Pro, or a free daily run
        "label_key": "section_image_editor",
        "icon": "image_editor.svg",
        "tab_keys": [
            "tab_ie_transform", "tab_ie_color", "tab_ie_enhance",
            "tab_ie_masks", "tab_ie_presets", "tab_ie_wallpaper",
        ],
        "action_key": "action_apply_edits",
    },
    {
        "id": "photo_restore",
        "cls": PhotoRestoreSection,
        "pro": True,
        "label_key": "section_photo_restore",
        "icon": "photo_restore.svg",
        "tab_keys": ["tab_photo_restore"],
        "action_key": "action_photo_restore",
    },
    {
        "id": "pixel_art",
        "cls": PixelArtSection,
        "label_key": "section_pixel_art",
        "icon": "pixel_art.svg",
        "tab_keys": ["tab_pixel_art"],
        "action_key": "action_pixel_art",
    },
    {
        "id": "qr",
        "cls": QrSection,
        "label_key": "section_qr",
        "icon": "qr.svg",
        "tab_keys": ["tab_qr"],
        "action_key": "action_save_qr",
    },
    {
        "id": "folder_rules",
        "cls": FolderRulesSection,
        "pro": True,
        "label_key": "section_folder_rules",
        "icon": "scrub.svg",
        "tab_keys": ["tab_folder_rules"],
        "action_key": "action_run_rules",
    },
    {
        "id": "history",
        "cls": HistorySection,
        "label_key": "section_history",
        "icon": "history.svg",
        "tab_keys": ["tab_history"],
        "action_key": None,
    },
    {
        "id": "settings",
        "cls": None,  # built by MainWindow — needs theme_manager
        "label_key": "section_settings",
        "icon": "settings.svg",
        "tab_keys": ["tab_settings"],
        "action_key": None,
    },
    {
        "id": "tutorial",
        "cls": TutorialSection,
        "label_key": "section_tutorial",
        "icon": "help.svg",
        "tab_keys": ["tab_how_to_use"],
        "action_key": None,
    },
    {
        "id": "bug_reporter",
        "cls": BugReporterSection,
        "label_key": "section_bug_reporter",
        "icon": "bug_report.svg",
        "tab_keys": ["tab_bug_reporter"],
        "action_key": None,
    },
]
# Pro tools exist only when the private videl_pro package is present.
_PRO_SECTION_IDS = {m["id"] for m in _SECTIONS_META if m.get("pro")}
_SECTIONS_META = [m for m in _SECTIONS_META if HAS_PRO or not m.get("pro")]


# Global (OS-level) hotkey for the screen colour picker. Deliberately NOT
# plain Ctrl+B: RegisterHotKey takes a combination away from every other
# application, and Ctrl+B is bold in word processors and the bookmarks bar in
# browsers. Plain Ctrl+B remains the in-app shortcut.
_GLOBAL_PICK_HOTKEY = "Ctrl+Shift+B"


def _section_index(section_id: str) -> int:
    """Return the list index of a section by its id string."""
    for i, m in enumerate(_SECTIONS_META):
        if m["id"] == section_id:
            return i
    raise ValueError(f"Unknown section id: {section_id!r}")


def _section(index: int) -> dict:
    """Return section meta resolved with current translations."""
    m = _SECTIONS_META[index]
    return {
        "id": m["id"],
        "label": tr(m["label_key"]),
        "icon": m["icon"],
        "tabs": [tr(k) for k in m["tab_keys"]],
        "action_label": tr(m["action_key"]) if m["action_key"] else None,
    }

# ── SVG icon helper ───────────────────────────────────────────────────────────

def _load_svg_icon(filename: str, size: int = 24, color: str = "#8B949E") -> QPixmap:
    """Render an SVG from the icons directory, tinted to *color*, as a QPixmap."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    path = os.path.join(_ICONS_DIR, filename)
    if not os.path.exists(path):
        return pixmap

    try:
        with open(path, "rb") as fh:
            svg_text = fh.read().decode("utf-8", errors="replace")

        # Replace currentColor with the target color so SVGs render correctly.
        svg_text = svg_text.replace("currentColor", color)
        # If the SVG has no explicit color attributes at all, inject a fill.
        if "fill=" not in svg_text and "stroke=" not in svg_text:
            svg_text = svg_text.replace("<svg", f'<svg fill="{color}"', 1)

        renderer = QSvgRenderer(svg_text.encode("utf-8"))
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        renderer.render(painter)
        painter.end()
    except Exception:
        pass

    return pixmap


# ── T008: Custom title bar ────────────────────────────────────────────────────

class TitleBar(QWidget):
    """Frameless window title bar — app logo, name, window controls, drag-to-move."""

    def __init__(self, parent: QMainWindow) -> None:
        super().__init__(parent)
        self.setObjectName("TitleBar")
        self.setFixedHeight(42)
        self._drag_start: Optional[QPoint] = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 0, 8, 0)
        layout.setSpacing(8)

        self._logo = QLabel()
        self._logo.setFixedSize(32, 24)
        self._logo.setObjectName("TitleLogo")
        self._logo.setStyleSheet("background: transparent;")
        self._logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo_px = QPixmap(_APP_LOGO).scaled(32, 24, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        if not logo_px.isNull():
            self._logo.setPixmap(logo_px)
        layout.addWidget(self._logo)

        self._title = QLabel(tr("app_name"))
        self._title.setObjectName("TitleLabel")
        layout.addWidget(self._title)

        # No version in the title bar: What's new is the one place it shows.
        layout.addStretch()

        # Download queue icon with badge
        self._btn_queue = self._ctrl_btn("⬇", tr("titlebar_queue"))
        queue_px = _load_svg_icon("queue.svg", 18, "#8B949E")
        if not queue_px.isNull():
            from PySide6.QtGui import QIcon
            self._btn_queue.setText("")
            self._btn_queue.setIcon(QIcon(queue_px))
        self._queue_badge = QLabel("", self._btn_queue)
        self._queue_badge.setObjectName("BellBadge")
        self._queue_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._queue_badge.setFixedSize(16, 16)
        self._queue_badge.move(20, 4)
        self._queue_badge.setVisible(False)
        self._btn_queue.clicked.connect(self._on_queue_btn)
        layout.addWidget(self._btn_queue)

        # Keyboard shortcuts reference button
        self._btn_shortcuts = self._ctrl_btn("⌨", tr("titlebar_shortcuts"))
        self._btn_shortcuts.clicked.connect(self._on_shortcuts_btn)
        layout.addWidget(self._btn_shortcuts)

        # What's new: the current release's notes, with See more for the rest
        self._btn_news = self._ctrl_btn("✦", tr("titlebar_whats_new"))
        news_px = _load_svg_icon("whats_new.svg", 18, "#8B949E")
        if not news_px.isNull():
            from PySide6.QtGui import QIcon
            self._btn_news.setText("")
            self._btn_news.setIcon(QIcon(news_px))
        self._btn_news.clicked.connect(lambda: self.window()._show_whats_new())
        layout.addWidget(self._btn_news)

        # Notification bell with badge overlay
        self._btn_bell = self._ctrl_btn("🔔", tr("titlebar_notifications"))
        self._bell_badge = QLabel("", self._btn_bell)
        self._bell_badge.setObjectName("BellBadge")
        self._bell_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._bell_badge.setFixedSize(16, 16)
        self._bell_badge.move(20, 4)
        self._bell_badge.setVisible(False)
        self._btn_bell.clicked.connect(self._on_bell)
        layout.addWidget(self._btn_bell)

        # Window control buttons (⋯  —  □  ✕)
        self._btn_menu = self._ctrl_btn("⋯", tr("titlebar_more"))
        self._btn_min = self._ctrl_btn("—", tr("titlebar_minimize"))
        self._btn_max = self._ctrl_btn("□", tr("titlebar_maximize"))
        self._btn_close = self._ctrl_btn("✕", tr("titlebar_close"))
        self._btn_close.setObjectName("CloseBtn")

        self._btn_menu.clicked.connect(self._on_menu)
        self._btn_min.clicked.connect(lambda: self.window().showMinimized())
        self._btn_max.clicked.connect(self._toggle_maximize)
        self._btn_close.clicked.connect(self.window().close)

        for btn in (self._btn_menu, self._btn_min, self._btn_max, self._btn_close):
            layout.addWidget(btn)

    def retranslate_ui(self) -> None:
        """Refresh title text after language change (tooltips updated by MainWindow)."""
        self._title.setText(tr("app_name"))

    def _ctrl_btn(self, text: str, tooltip: str) -> QPushButton:
        btn = QPushButton(text)
        btn.setObjectName("TitleBarBtn")
        btn.setToolTip(tooltip)
        btn.setFixedSize(38, 38)
        btn.setCursor(Qt.CursorShape.ArrowCursor)
        return btn

    def _toggle_maximize(self) -> None:
        w = self.window()
        if w.isMaximized():
            w.showNormal()
        else:
            w.showMaximized()

    def _on_menu(self) -> None:
        win = self.window()
        menu = QMenu(self)

        current_mode = win.theme_manager.get_current_mode()
        for mode, label_key in [("auto", "menu_theme_auto"), ("dark", "menu_theme_dark"), ("light", "menu_theme_light")]:
            act = menu.addAction(tr(label_key))
            act.setCheckable(True)
            act.setChecked(current_mode == mode)
            act.triggered.connect(lambda _, m=mode: win.theme_manager.set_mode(m))

        menu.addSeparator()
        settings_act = menu.addAction(tr("menu_settings"))
        settings_act.triggered.connect(lambda: win._navigate_to(_section_index("settings")))
        news_act = menu.addAction(tr("menu_whats_new"))
        news_act.triggered.connect(win.open_whats_new)

        devconsole_act = menu.addAction(tr("menu_developer_console"))
        devconsole_act.triggered.connect(win._open_developer_console)

        menu.addSeparator()
        from PySide6.QtWidgets import QApplication
        quit_act = menu.addAction(tr("menu_quit"))
        quit_act.triggered.connect(QApplication.quit)

        pos = self._btn_menu.mapToGlobal(self._btn_menu.rect().bottomLeft())
        menu.exec(pos)

    def _on_shortcuts_btn(self) -> None:
        menu = QMenu(self)
        menu.setToolTipsVisible(False)

        def _heading(text: str) -> None:
            act = menu.addAction(text)
            act.setEnabled(False)
            font = act.font()
            font.setBold(True)
            act.setFont(font)

        _heading(tr("shortcuts_heading"))
        menu.addSeparator()
        # Built from the live bindings, not a second hardcoded list: the two
        # used to drift (Ctrl+K was missing here for a long time), and the
        # sequences shown must be whatever the user has actually set.
        from core.keybinds import ALL_ACTIONS, resolve
        window = self.window()
        resolved = getattr(window, "_resolved_keybinds", None) or resolve(
            getattr(getattr(window, "settings", None), "keybinds", None)
        )
        for action in ALL_ACTIONS:
            sequence = resolved.get(action.id, action.default)
            if not sequence:
                continue
            act = menu.addAction(f"  {sequence:<16}  {tr(action.label_key)}")
            act.setEnabled(False)
        menu.addSeparator()
        see_act = menu.addAction(tr("shortcuts_see_guide"))
        see_act.triggered.connect(lambda: self.window()._navigate_to(_section_index("tutorial")))

        pos = self._btn_shortcuts.mapToGlobal(self._btn_shortcuts.rect().bottomLeft())
        menu.exec(pos)

    def _on_queue_btn(self) -> None:
        self.window()._show_queue_popup(self._btn_queue)

    def _on_bell(self) -> None:
        self.window()._show_notifications(self._btn_bell)

    def update_bell_badge(self, count: int) -> None:
        if count > 0:
            self._bell_badge.setText(str(min(count, 99)))
            self._bell_badge.setVisible(True)
        else:
            self._bell_badge.setVisible(False)

    def update_queue_badge(self, count: int) -> None:
        if count > 0:
            self._queue_badge.setText(str(min(count, 99)))
            self._queue_badge.setVisible(True)
        else:
            self._queue_badge.setVisible(False)

    # ── Drag to move ──────────────────────────────────────────────────────────

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_start = event.globalPosition().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_start and (event.buttons() & Qt.MouseButton.LeftButton):
            w = self.window()
            if not w.isMaximized():
                delta = event.globalPosition().toPoint() - self._drag_start
                w.move(w.pos() + delta)
                self._drag_start = event.globalPosition().toPoint()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_start = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._toggle_maximize()


# ── T009: Sidebar nav button ──────────────────────────────────────────────────

class NavButton(QPushButton):
    """Sidebar nav item: 24×24 SVG icon + text label, with active/inactive states."""

    def __init__(self, label: str, icon_filename: str, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("NavButton")
        self.setFixedHeight(44)
        self.setCheckable(True)
        self.setFlat(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        # Default property value so QSS selector resolves on first paint.
        self.setProperty("active", "false")

        inner = QHBoxLayout(self)
        inner.setContentsMargins(14, 0, 14, 0)
        inner.setSpacing(10)

        self._icon_label = QLabel()
        self._icon_label.setFixedSize(24, 24)
        self._icon_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        inner.addWidget(self._icon_label)

        self._text_label = QLabel(label)
        self._text_label.setObjectName("NavButtonLabel")
        self._text_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        inner.addWidget(self._text_label)
        inner.addStretch()

        self._icon_filename = icon_filename
        self._update_icon(active=False)

        # Glow animation state (used for the tutorial nav item)
        self._glow_phase: float = 0.0
        self._glow_timer = QTimer(self)
        self._glow_timer.setInterval(40)
        self._glow_timer.timeout.connect(self._tick_glow)
        self._glow_effect = QGraphicsDropShadowEffect(self)
        self._glow_effect.setColor(QColor(245, 158, 11, 0))
        self._glow_effect.setBlurRadius(0)
        self._glow_effect.setOffset(0, 0)
        self._icon_label.setGraphicsEffect(self._glow_effect)

    def _update_icon(self, active: bool) -> None:
        color = "#3B82F6" if active else "#8B949E"
        px = _load_svg_icon(self._icon_filename, 24, color)
        self._icon_label.setPixmap(px)

    def set_active(self, active: bool) -> None:
        self.setChecked(active)
        self.setProperty("active", "true" if active else "false")
        self._update_icon(active)
        # Force QSS re-evaluation for property-based selectors.
        self.style().unpolish(self)
        self.style().polish(self)

    def start_glow(self) -> None:
        """Begin pulsing amber glow — call this to draw the user's attention."""
        self._glow_phase = 0.0
        px = _load_svg_icon(self._icon_filename, 24, "#F59E0B")
        self._icon_label.setPixmap(px)
        self._glow_timer.start()

    def stop_glow(self) -> None:
        """Stop the glow animation and restore normal icon state."""
        self._glow_timer.stop()
        self._glow_effect.setBlurRadius(0)
        self._glow_effect.setColor(QColor(245, 158, 11, 0))
        self._update_icon(active=False)

    def _tick_glow(self) -> None:
        self._glow_phase = (self._glow_phase + 0.07) % (2 * math.pi)
        intensity = (math.sin(self._glow_phase) + 1) / 2  # 0.0 → 1.0
        blur = 6 + intensity * 18          # 6 → 24 px
        alpha = int(80 + intensity * 175)  # 80 → 255
        self._glow_effect.setBlurRadius(blur)
        self._glow_effect.setColor(QColor(245, 158, 11, alpha))


# ── T011: Settings section ────────────────────────────────────────────────────

def _nav_label(text: str) -> str:
    """Escape "&" for a QPushButton.

    Qt reads a single "&" as a mnemonic marker, so "Files & Output" renders as
    "Files  Output" with a hidden accelerator on the O.
    """
    return text.replace("&", "&&")


class SettingsSection(QWidget):
    """FR-009: quit_on_close toggle, theme toggle, default file paths.

    All controls auto-save to disk on change and emit *settings_changed*.
    """

    settings_changed = Signal(UserSettings)

    # Categories, in the order they appear in the rail. Each entry names the
    # builders whose cards belong on that page.
    #
    # One flat 2801 px column — 3.5 screens, of which Keyboard Shortcuts alone
    # was 1101 px — meant nobody could tell what any given setting was for, or
    # find one without scrolling past everything else.
    _CATEGORIES: tuple[tuple[str, str, str, tuple[str, ...]], ...] = (
        ("general",   "settings_cat_general",   "settings.svg",
         ("appearance", "behavior")),
        ("files",     "settings_cat_files",     "document.svg",
         ("paths", "naming")),
        ("downloads", "settings_cat_downloads", "download.svg",
         ("download_options", "cookies", "spotify", "tools")),
        ("search",    "settings_cat_search",    "dashboard.svg",
         ("file_search",)),
        ("shortcuts", "settings_cat_shortcuts", "help.svg",
         ("keybinds",)),
        ("storage",   "settings_cat_storage",   "compress.svg",
         ("storage",)),
    )

    # One-line description under each page title, so a category explains
    # itself instead of making the user infer it from the controls.
    _CATEGORY_HINTS = {
        "general":   "settings_cat_general_hint",
        "files":     "settings_cat_files_hint",
        "downloads": "settings_cat_downloads_hint",
        "search":    "settings_cat_search_hint",
        "shortcuts": "settings_cat_shortcuts_hint",
        "storage":   "settings_cat_storage_hint",
        "license":   "settings_cat_license_hint",
        "whats_new": "settings_cat_whats_new_hint",
    }

    def __init__(self, settings: UserSettings, theme_manager, parent=None) -> None:
        super().__init__(parent)

        self._settings = settings
        self._theme_manager = theme_manager

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Build every card once, keyed by name, so a category page is just a
        # selection of them and the search filter can hide them individually.
        self._cards: dict[str, QFrame] = {
            "appearance":  self._build_appearance_card(),
            "behavior":    self._build_behavior_card(),
            "paths":       self._build_paths_card(),
            "naming":      self._build_naming_card(),
            "download_options": self._build_download_options_card(),
            "cookies":     self._build_cookies_card(),
            "spotify":     self._build_spotify_card(),
            "tools":       self._build_tools_card(),
            "file_search": self._build_file_search_card(),
            "keybinds":    self._build_keybinds_card(),
            "storage":     StorageCard(),
        }
        self.storage_card = self._cards["storage"]
        self.license_card = None
        if HAS_PRO:
            from videl_pro.license_card import LicenseCard

            self.license_card = self._cards["license"] = LicenseCard()
            self._CATEGORIES = type(self)._CATEGORIES + (
                ("license", "settings_cat_license", "license.svg", ("license",)),)
        from gui.widgets.whats_new_card import WhatsNewCard

        self._cards["whats_new"] = WhatsNewCard()
        self._CATEGORIES = self._CATEGORIES + (
            ("whats_new", "settings_cat_whats_new", "history.svg", ("whats_new",)),)
        # Spotify stays hidden until credentials are relevant (unchanged).
        self._cards["spotify"].setVisible(False)

        root.addWidget(self._build_rail())
        root.addWidget(self._build_pages(), 1)

        self._select_category(0)

    # ── Layout ────────────────────────────────────────────────────────────────

    def _build_rail(self) -> QWidget:
        """Fixed category list. Deliberately outside the scroll area, so it
        stays put while a long page (Shortcuts) scrolls beside it."""
        rail = QWidget()
        rail.setObjectName("SettingsRail")
        rail.setFixedWidth(196)
        layout = QVBoxLayout(rail)
        layout.setContentsMargins(12, 20, 12, 20)
        layout.setSpacing(4)

        self._rail_heading = QLabel(tr("settings_cat_heading"))
        self._rail_heading.setObjectName("SettingsRailHeading")
        layout.addWidget(self._rail_heading)
        layout.addSpacing(4)

        self._nav_buttons: list[QPushButton] = []
        for i, (_cid, label_key, icon_file, _cards) in enumerate(self._CATEGORIES):
            btn = QPushButton(_nav_label(tr(label_key)))
            btn.setObjectName("SettingsNavButton")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setCheckable(True)
            btn.setIconSize(QSize(17, 17))
            btn.setMinimumHeight(38)
            btn._icon_file = icon_file      # re-tinted on theme change
            btn.clicked.connect(lambda _checked=False, idx=i: self._select_category(idx))
            layout.addWidget(btn)
            self._nav_buttons.append(btn)
        self._retint_rail()

        layout.addStretch()
        return rail

    def _build_pages(self) -> QWidget:
        """Search box above a stack of category pages."""
        wrapper = QWidget()
        outer = QVBoxLayout(wrapper)
        outer.setContentsMargins(24, 20, 24, 0)
        outer.setSpacing(6)         # title/subtitle read as one block

        # Title and search share a row; the description gets its own full
        # width beneath, or it wraps into a narrow three-line column.
        header = QHBoxLayout()
        header.setSpacing(12)
        self._page_title = QLabel("")
        self._page_title.setObjectName("SettingsPageTitle")
        header.addWidget(self._page_title)
        header.addStretch()

        self._search = QLineEdit()
        self._search.setObjectName("SettingsSearch")
        self._search.setPlaceholderText(tr("settings_search_placeholder"))
        self._search.setClearButtonEnabled(True)
        self._search.setFixedWidth(240)
        self._search.textChanged.connect(self._on_search)
        header.addWidget(self._search)
        outer.addLayout(header)

        self._page_subtitle = QLabel("")
        self._page_subtitle.setObjectName("TextMuted")
        self._page_subtitle.setStyleSheet("font-size: 12px;")
        self._page_subtitle.setWordWrap(True)
        outer.addWidget(self._page_subtitle)

        self._stack = QStackedWidget()
        for _cid, _label_key, _icon, card_names in self._CATEGORIES:
            self._stack.addWidget(self._page_for(card_names))
        outer.addSpacing(8)         # ...then breathe before the cards
        outer.addWidget(self._stack, 1)

        # Search results live on their own page so the category pages keep
        # their cards; nothing is reparented while the user types.
        self._results_page = QWidget()
        results_layout = QVBoxLayout(self._results_page)
        results_layout.setContentsMargins(0, 0, 0, 0)
        self._results_label = QLabel("")
        self._results_label.setObjectName("TextMuted")
        self._results_label.setStyleSheet("font-size: 12px;")
        results_layout.addWidget(self._results_label)
        results_layout.addStretch()
        self._stack.addWidget(self._results_page)
        return wrapper

    def _page_for(self, card_names: tuple[str, ...]) -> QWidget:
        page = QScrollArea()
        page.setWidgetResizable(True)
        page.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        layout = QVBoxLayout(content)
        # Symmetric side margins: an 8 px gutter on one side only lands on the
        # wrong side under RTL and clips the text there.
        layout.setContentsMargins(4, 0, 4, 20)
        layout.setSpacing(16)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        for name in card_names:
            layout.addWidget(self._cards[name])
        page.setWidget(content)
        return page

    def _retint_rail(self) -> None:
        """Re-render the rail icons for the current theme.

        SVGs are tinted at load time, so a theme switch has to redraw them or
        dark-theme icons stay on a light rail.
        """
        dark = True
        try:
            dark = self._theme_manager.is_dark_mode()
        except Exception:
            pass
        idle = "#8B949E" if dark else "#57606A"
        active = "#3B82F6" if dark else "#2563EB"
        for i, btn in enumerate(getattr(self, "_nav_buttons", [])):
            on = i == getattr(self, "_current_category", 0)
            btn.setIcon(_load_svg_icon(btn._icon_file, 17, active if on else idle))

    def _show_all_cards(self) -> None:
        """Undo a search filter. Spotify stays hidden — it always was."""
        for name, card in self._cards.items():
            card.setVisible(name != "spotify")

    def select_category_id(self, cid: str) -> None:
        for i, cat in enumerate(self._CATEGORIES):
            if cat[0] == cid:
                self._select_category(i)
                return

    def _select_category(self, index: int) -> None:
        if not (0 <= index < len(self._CATEGORIES)):
            return
        self._current_category = index
        if self._search.text():
            # clear() re-enters _on_search, which restores visibility and
            # calls back here; block it and do both jobs once, in order.
            self._search.blockSignals(True)
            self._search.clear()
            self._search.blockSignals(False)
            self._show_all_cards()
        self._stack.setCurrentIndex(index)
        page = self._stack.widget(index)
        if isinstance(page, QScrollArea):
            page.verticalScrollBar().setValue(0)     # a page opens at its top
        cid, label_key = self._CATEGORIES[index][0], self._CATEGORIES[index][1]
        self._page_title.setText(tr(label_key))
        self._page_subtitle.setText(tr(self._CATEGORY_HINTS[cid]))
        self._page_subtitle.setVisible(True)
        self._retint_rail()
        for i, btn in enumerate(self._nav_buttons):
            btn.setChecked(i == index)
            btn.setProperty("active", "true" if i == index else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    # ── Search ────────────────────────────────────────────────────────────────

    def _on_search(self, text: str) -> None:
        """Show only the cards matching *text*, across every category.

        Answers "I don't know which category this lives in" — the reason a
        long settings page is hard to use even once it is split up.
        """
        term = (text or "").strip().lower()
        if not term:
            self._show_all_cards()
            self._select_category(self._current_category)
            return

        matches = [name for name, card in self._cards.items()
                   if name != "spotify" and term in self._card_text(card)]
        # Reuse the category pages: show the matching cards, hide the rest,
        # and jump to the first page that has a hit.
        for name, card in self._cards.items():
            card.setVisible(name in matches)
        for i, (_cid, label_key, _icon, card_names) in enumerate(self._CATEGORIES):
            if any(n in matches for n in card_names):
                self._stack.setCurrentIndex(i)
                self._page_title.setText(tr(label_key))
                self._page_subtitle.setVisible(False)
                for j, btn in enumerate(self._nav_buttons):
                    btn.setProperty("active", "false")
                    btn.setChecked(False)
                    btn.style().unpolish(btn)
                    btn.style().polish(btn)
                return
        self._stack.setCurrentWidget(self._results_page)
        self._page_title.setText(tr("settings_search_no_results"))
        self._page_subtitle.setVisible(False)
        self._results_label.setText(tr("settings_search_no_results_hint"))

    @staticmethod
    def _card_text(card: QFrame) -> str:
        """Every label and button caption on a card, lower-cased.

        Searching the visible text means a setting is findable by whatever the
        user actually reads, not by an internal key they never see.
        """
        parts = [w.text() for w in card.findChildren(QLabel) if w.property("searchable") is not False]
        parts += [w.text() for w in card.findChildren(QPushButton)]
        parts += [w.placeholderText() for w in card.findChildren(QLineEdit)]
        for combo in card.findChildren(QComboBox):
            parts += [combo.itemText(i) for i in range(combo.count())]
        return " ".join(p for p in parts if p).lower()

    # ── Card builders ─────────────────────────────────────────────────────────

    def _build_file_search_card(self) -> QFrame:
        """Per-drive indexing for the Ctrl+Shift+F file finder."""
        from core import file_index

        card = self._card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(10)
        self._hdr_file_search = self._section_header(tr("settings_file_search"))
        layout.addWidget(self._hdr_file_search)

        hint = QLabel(tr("finder_index_hint"))
        self._hint_file_search = hint
        hint.setObjectName("TextMuted")
        hint.setStyleSheet("font-size: 11px;")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self._index_rows: dict[str, tuple] = {}
        self._index_workers: dict[str, object] = {}
        try:
            drives = file_index.fixed_drives()
        except Exception:
            drives = []
        for letter in drives:
            row = QHBoxLayout()
            row.setSpacing(10)
            label = QLabel(f"{letter}:\\")
            label.setMinimumWidth(48)
            row.addWidget(label)

            status = QLabel("")
            status.setObjectName("TextMuted")
            status.setStyleSheet("font-size: 11px;")
            row.addWidget(status, 1)

            button = QPushButton("")
            button.setObjectName("BrowseBtn")
            # Not a fixed width: the Arabic label is longer than the English
            # one and was clipped mid-word.
            button.setMinimumWidth(150)
            button.clicked.connect(lambda _c=False, d=letter: self._scan_drive(d))
            row.addWidget(button)

            layout.addLayout(row)
            self._index_rows[letter] = (status, button)

        # Hold the card: the widgets inside it are only kept alive by their
        # parent, and a caller that builds the card without adding it to a
        # layout would see every row destroyed immediately — every later
        # setText/setEnabled then raises "Internal C++ object already deleted"
        # from inside a timer, where it is invisible.
        self._file_search_card = card
        self._refresh_index_rows()
        return card

    def _refresh_index_rows(self) -> None:
        import time

        from core import file_index

        try:
            known = {d.letter: d for d in file_index.indexed_drives()}
        except Exception:
            known = {}
        for letter, (status, button) in list(getattr(self, "_index_rows", {}).items()):
            try:
                button.isEnabled()          # cheap liveness probe
            except RuntimeError:
                continue                    # the card was destroyed; nothing to update
            entry = known.get(letter)
            if entry is None:
                status.setText(tr("finder_never"))
                button.setText(tr("finder_scan").format(drive=f"{letter}:"))
            else:
                age = max(0, int((time.time() - entry.scanned_at) / 3600))
                status.setText(
                    tr("finder_scanned").format(drive=f"{letter}:",
                                                n=f"{entry.entries:,}")
                    + (f"  ({age}h)" if age else "")
                )
                button.setText(tr("finder_rescan").format(drive=f"{letter}:"))
            button.setEnabled(letter not in getattr(self, "_index_workers", {}))

    def _scan_drive(self, letter: str) -> None:
        """Index one drive in the background.

        A full drive is ~1.2 M entries and several seconds of solid disk I/O,
        so it must not run on the GUI thread.
        """
        import threading

        from core import file_index

        if letter in self._index_workers:
            return
        status, button = self._index_rows[letter]
        button.setEnabled(False)

        def progress(count: int) -> None:
            # Called from the worker thread; setText on a QLabel is not safe
            # there, so the count is stashed and painted by the timer below.
            self._index_counts[letter] = count

        self._index_counts = getattr(self, "_index_counts", {})
        self._index_counts[letter] = 0

        ticker = QTimer(self)
        ticker.setInterval(250)

        # A plain threading.Thread, NOT gui.worker.Worker (a QThread): the
        # scan writes ~1.1 M rows through SQLite, and inside QThread.run() that
        # never completed — no exception, no progress, still running after 100 s.
        # The identical call in a plain thread finishes in ~5 s. Completion is
        # therefore detected by the timer below rather than a Qt signal.
        done_flag: list = []

        def run() -> None:
            try:
                file_index.scan_drive(letter, progress=progress)
            except Exception:
                pass
            finally:
                done_flag.append(True)

        def tick() -> None:
            try:
                status.isVisible()          # raises if the card was destroyed
            except RuntimeError:
                ticker.stop()
                self._index_workers.pop(letter, None)
                return
            if done_flag:
                ticker.stop()
                self._index_workers.pop(letter, None)
                self._refresh_index_rows()
                # A newly scanned drive needs watching, or it goes stale again.
                # The watcher lives on MainWindow, not on this section.
                window = self.window()
                if hasattr(window, "_start_index_watcher"):
                    window._start_index_watcher()
                    watcher = getattr(window, "_index_watcher", None)
                    if watcher is not None:
                        watcher.rebuild_watch_list()
                return
            status.setText(tr("finder_scanning").format(
                drive=f"{letter}:",
                n=f"{self._index_counts.get(letter, 0):,}"))

        ticker.timeout.connect(tick)
        thread = threading.Thread(target=run, daemon=True)
        self._index_workers[letter] = thread
        thread.start()
        ticker.start()

    def _build_keybinds_card(self) -> QFrame:
        """One row per action: description, current binding, reset."""
        # Kept so retranslate_ui can relabel them in place — the rows are built
        # once, so without these a language switch left them in English.
        self._keybind_group_lbls: dict[str, QLabel] = {}
        self._keybind_action_lbls: dict[str, tuple[QLabel, str]] = {}
        from core.keybinds import ALL_ACTIONS, resolve
        from gui.widgets.keybind_editor import KeybindButton

        card = self._card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(10)
        self._hdr_keybinds = self._section_header(tr("settings_keybinds"))
        layout.addWidget(self._hdr_keybinds)

        hint = QLabel(tr("keybind_hint"))
        self._hint_keybinds = hint
        hint.setObjectName("TextMuted")
        hint.setStyleSheet("font-size: 11px;")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self._keybind_buttons: dict[str, KeybindButton] = {}
        self._keybind_conflict_lbl = QLabel("")
        self._keybind_conflict_lbl.setStyleSheet("font-size: 11px; color: #ef4444;")
        self._keybind_conflict_lbl.setWordWrap(True)
        self._keybind_conflict_lbl.setVisible(False)

        resolved = resolve(getattr(self._settings, "keybinds", None))
        current_group = None
        for act in ALL_ACTIONS:
            if act.group_key != current_group:
                current_group = act.group_key
                group = QLabel(tr(act.group_key))
                self._keybind_group_lbls[act.group_key] = group
                group.setObjectName("TextMuted")
                group.setStyleSheet("font-size: 11px; font-weight: bold; margin-top: 8px;")
                layout.addWidget(group)

            row = QHBoxLayout()
            row.setSpacing(10)
            label = QLabel(tr(act.label_key))
            self._keybind_action_lbls[act.id] = (label, act.label_key)
            label.setWordWrap(True)
            row.addWidget(label, 1)

            button = KeybindButton(resolved.get(act.id, act.default))
            button.captured.connect(
                lambda seq, a=act: self._on_keybind_captured(a, seq)
            )
            self._keybind_buttons[act.id] = button
            row.addWidget(button)
            layout.addLayout(row)

        layout.addWidget(self._keybind_conflict_lbl)

        reset = QPushButton(tr("keybind_reset_all"))
        self._keybind_reset_btn = reset
        reset.setObjectName("BrowseBtn")
        reset.setFixedWidth(160)
        reset.clicked.connect(self._reset_all_keybinds)
        layout.addWidget(reset)
        return card

    def _on_keybind_captured(self, act, sequence: str) -> None:
        """Store one rebind (or clear it) and re-apply immediately."""
        from core.keybinds import is_valid, normalise

        binds = dict(getattr(self._settings, "keybinds", {}) or {})
        if not sequence:
            binds.pop(act.id, None)          # back to the default
        elif is_valid(sequence):
            binds[act.id] = normalise(sequence)
        else:
            return
        self._settings.keybinds = binds
        self._refresh_keybind_buttons()
        self._save()

    def _reset_all_keybinds(self) -> None:
        self._settings.keybinds = {}
        self._refresh_keybind_buttons()
        self._save()

    def _refresh_keybind_buttons(self) -> None:
        """Re-read the resolved bindings and surface any clash.

        resolve() already drops a duplicate back to its default, so this is
        belt-and-braces — but a user who has just typed a clash deserves to be
        told rather than silently corrected.
        """
        from core.keybinds import ALL_ACTIONS, conflicts, resolve

        resolved = resolve(getattr(self._settings, "keybinds", None))
        for act in ALL_ACTIONS:
            button = self._keybind_buttons.get(act.id)
            if button is not None:
                button.set_sequence(resolved.get(act.id, act.default))

        clashes = conflicts(resolved)
        if clashes:
            names = ", ".join(sorted(clashes))
            self._keybind_conflict_lbl.setText(
                tr("keybind_conflict").format(keys=names)
            )
            self._keybind_conflict_lbl.setVisible(True)
        else:
            self._keybind_conflict_lbl.setVisible(False)


    @staticmethod
    def _section_header(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("TextSecondary")
        lbl.setStyleSheet(
            "font-size: 11px; font-weight: bold; letter-spacing: 1px; margin-bottom: 4px;"
        )
        return lbl

    @staticmethod
    def _card() -> QFrame:
        frame = QFrame()
        frame.setObjectName("Card")
        return frame

    def _build_appearance_card(self) -> QFrame:
        card = self._card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(14)

        self._hdr_appearance = self._section_header(tr("settings_header_appearance"))
        layout.addWidget(self._hdr_appearance)

        row = QHBoxLayout()
        self._lbl_theme = QLabel(tr("settings_label_theme"))
        row.addWidget(self._lbl_theme)
        row.addStretch()
        self._theme_combo = QComboBox()
        self._theme_combo.addItems([
            tr("settings_theme_auto"),
            tr("settings_theme_light"),
            tr("settings_theme_dark"),
        ])
        self._theme_combo.setCurrentIndex(
            {"auto": 0, "light": 1, "dark": 2}.get(self._settings.theme_mode, 0)
        )
        self._theme_combo.setFixedWidth(160)
        self._theme_combo.currentIndexChanged.connect(self._on_theme_changed)
        row.addWidget(self._theme_combo)
        layout.addLayout(row)

        return card

    def _build_behavior_card(self) -> QFrame:
        card = self._card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(14)

        self._hdr_behavior = self._section_header(tr("settings_header_behavior"))
        layout.addWidget(self._hdr_behavior)

        row = QHBoxLayout()
        self._lbl_quit = QLabel(tr("settings_label_quit_on_close"))
        row.addWidget(self._lbl_quit)
        self._hint_quit = QLabel(tr("settings_hint_quit_on_close"))
        self._hint_quit.setObjectName("TextMuted")
        self._hint_quit.setWordWrap(True)
        self._hint_quit.setStyleSheet("font-size: 12px;")

        self._quit_check = QCheckBox()
        self._quit_check.setChecked(self._settings.quit_on_close)
        self._quit_check.stateChanged.connect(self._on_quit_changed)
        row.addStretch()
        row.addWidget(self._quit_check)
        layout.addLayout(row)
        layout.addWidget(self._hint_quit)

        import sys
        if sys.platform == "win32":
            from utils.startup import is_startup_enabled
            startup_row = QHBoxLayout()
            self._lbl_startup = QLabel(tr("settings_label_start_with_windows"))
            startup_row.addWidget(self._lbl_startup)
            self._hint_startup = QLabel(tr("settings_hint_start_with_windows"))
            self._hint_startup.setObjectName("TextMuted")
            self._hint_startup.setWordWrap(True)
            self._hint_startup.setStyleSheet("font-size: 12px;")
            self._startup_check = QCheckBox()
            self._startup_check.setChecked(is_startup_enabled())
            self._startup_check.stateChanged.connect(self._on_startup_changed)
            startup_row.addStretch()
            startup_row.addWidget(self._startup_check)
            layout.addLayout(startup_row)
            layout.addWidget(self._hint_startup)
        else:
            self._startup_check = None
            self._lbl_startup = None
            self._hint_startup = None

        # A rule before ADVANCED: it is a different class of setting from the
        # toggles above, and as a bare sub-header it read as part of them.
        adv_rule = QFrame()
        adv_rule.setObjectName("Separator")
        adv_rule.setFixedHeight(1)
        layout.addSpacing(4)
        layout.addWidget(adv_rule)
        layout.addSpacing(4)

        self._hdr_advanced = self._section_header(tr("settings_header_advanced"))
        layout.addWidget(self._hdr_advanced)

        timeout_row = QHBoxLayout()
        self._lbl_timeout = QLabel(tr("settings_label_intercept_timeout"))
        timeout_row.addWidget(self._lbl_timeout)
        timeout_row.addStretch()
        self._timeout_spin = QSpinBox()
        self._timeout_spin.setRange(10, 300)
        self._timeout_spin.setValue(self._settings.intercept_timeout)
        self._timeout_spin.setFixedWidth(80)
        self._timeout_spin.valueChanged.connect(self._on_timeout_changed)
        timeout_row.addWidget(self._timeout_spin)
        layout.addLayout(timeout_row)

        # Browser extension bridge controls.
        ext_row = QHBoxLayout()
        self._lbl_ext_bridge = QLabel(tr("settings_label_ext_bridge"))
        ext_row.addWidget(self._lbl_ext_bridge)
        ext_row.addStretch()
        self._ext_bridge_check = QCheckBox()
        self._ext_bridge_check.setChecked(
            getattr(self._settings, "extension_bridge_enabled", True)
        )
        self._ext_bridge_check.stateChanged.connect(self._on_ext_bridge_changed)
        ext_row.addWidget(self._ext_bridge_check)
        layout.addLayout(ext_row)
        self._hint_ext_bridge = QLabel(tr("settings_hint_ext_bridge"))
        self._hint_ext_bridge.setObjectName("TextMuted")
        self._hint_ext_bridge.setWordWrap(True)
        self._hint_ext_bridge.setStyleSheet("font-size: 12px;")
        layout.addWidget(self._hint_ext_bridge)

        port_row = QHBoxLayout()
        self._lbl_ext_port = QLabel(tr("settings_label_ext_port"))
        port_row.addWidget(self._lbl_ext_port)
        port_row.addStretch()
        self._ext_port_spin = QSpinBox()
        self._ext_port_spin.setRange(1024, 65535)
        self._ext_port_spin.setValue(
            getattr(self._settings, "extension_bridge_port", 17654)
        )
        self._ext_port_spin.setFixedWidth(96)
        self._ext_port_spin.valueChanged.connect(self._on_ext_port_changed)
        port_row.addWidget(self._ext_port_spin)
        layout.addLayout(port_row)

        install_row = QHBoxLayout()
        self._lbl_ext_install = QLabel(tr("settings_label_ext_install"))
        install_row.addWidget(self._lbl_ext_install)
        install_row.addStretch()
        self._ext_install_btn = QPushButton(tr("settings_btn_ext_install"))
        self._ext_install_btn.setObjectName("BrowseBtn")
        self._ext_install_btn.setFixedWidth(160)
        self._ext_install_btn.clicked.connect(self._on_install_extension)
        install_row.addWidget(self._ext_install_btn)
        layout.addLayout(install_row)
        self._hint_ext_install = QLabel(tr("settings_hint_ext_install"))
        self._hint_ext_install.setObjectName("TextMuted")
        self._hint_ext_install.setWordWrap(True)
        self._hint_ext_install.setStyleSheet("font-size: 12px;")
        layout.addWidget(self._hint_ext_install)

        return card

    def _build_paths_card(self) -> QFrame:
        card = self._card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(14)

        self._hdr_paths = self._section_header(tr("settings_header_file_paths"))
        layout.addWidget(self._hdr_paths)

        self._lbl_output_folder = QLabel(tr("settings_label_output_folder"))
        layout.addWidget(self._lbl_output_folder)
        folder_row = QHBoxLayout()
        self._folder_input = QLineEdit()
        self._folder_input.setPlaceholderText(tr("settings_placeholder_output_folder"))
        if self._settings.output_folder:
            self._folder_input.setText(self._settings.output_folder)
        self._folder_input.textChanged.connect(self._on_folder_changed)
        self._browse_folder_btn = QPushButton(tr("btn_browse"))
        self._browse_folder_btn.setObjectName("BrowseBtn")
        self._browse_folder_btn.setFixedWidth(90)
        self._browse_folder_btn.clicked.connect(self._browse_folder)
        folder_row.addWidget(self._folder_input)
        folder_row.addWidget(self._browse_folder_btn)
        layout.addLayout(folder_row)

        codec_row = QHBoxLayout()
        self._lbl_codec = QLabel(tr("settings_label_codec"))
        codec_row.addWidget(self._lbl_codec)
        codec_row.addStretch()
        self._codec_combo = QComboBox()
        self._codec_combo.addItems([
            tr("settings_codec_original"),
            tr("settings_codec_h264"),
            tr("settings_codec_h265"),
            tr("settings_codec_vp9"),
        ])
        self._codec_combo.setCurrentIndex(
            {"original": 0, "h264": 1, "hevc": 2, "vp9": 3}.get(
                self._settings.default_codec, 0
            )
        )
        self._codec_combo.setFixedWidth(220)
        self._codec_combo.currentIndexChanged.connect(self._on_codec_changed)
        codec_row.addWidget(self._codec_combo)
        layout.addLayout(codec_row)

        return card

    def _build_naming_card(self) -> QFrame:
        card = self._card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)

        self._hdr_naming = self._section_header(tr("settings_header_naming"))
        layout.addWidget(self._hdr_naming)

        self._hint_naming = QLabel(tr("settings_hint_naming"))
        self._hint_naming.setObjectName("TextMuted")
        self._hint_naming.setWordWrap(True)
        self._hint_naming.setStyleSheet("font-size: 12px;")
        layout.addWidget(self._hint_naming)

        self._template_input = QLineEdit()
        self._template_input.setObjectName("PillInput")
        self._template_input.setPlaceholderText(tr("settings_placeholder_naming"))
        self._template_input.setText(self._settings.output_name_template)
        self._template_input.textChanged.connect(self._on_template_changed)
        layout.addWidget(self._template_input)

        self._template_preview = QLabel()
        self._template_preview.setObjectName("TextMuted")
        self._template_preview.setStyleSheet("font-size: 12px;")
        layout.addWidget(self._template_preview)
        self._update_template_preview(self._settings.output_name_template)

        return card

    def _on_template_changed(self, text: str) -> None:
        self._settings.output_name_template = text.strip() or "{name}_converted"
        self._update_template_preview(self._settings.output_name_template)
        self._save()

    def _update_template_preview(self, template: str) -> None:
        from utils.naming import apply_name_template
        example = apply_name_template(template, "my_video.mp4", ext="mp4")
        self._template_preview.setText(f"{tr('settings_preview_label')}{example}.mp4")

    def _build_download_options_card(self) -> QFrame:
        card = self._card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)

        self._hdr_dl_name = self._section_header(tr("settings_header_download_name"))
        layout.addWidget(self._hdr_dl_name)
        self._hint_dl_name = QLabel(tr("settings_hint_download_name"))
        self._hint_dl_name.setObjectName("TextMuted")
        self._hint_dl_name.setWordWrap(True)
        self._hint_dl_name.setStyleSheet("font-size: 12px;")
        layout.addWidget(self._hint_dl_name)

        self._dl_name_input = QLineEdit()
        self._dl_name_input.setObjectName("PillInput")
        self._dl_name_input.setPlaceholderText("{title}")
        self._dl_name_input.setText(self._settings.download_name_template)
        self._dl_name_input.textChanged.connect(self._on_dl_name_changed)
        layout.addWidget(self._dl_name_input)

        self._dl_name_preview = QLabel()
        self._dl_name_preview.setObjectName("TextMuted")
        self._dl_name_preview.setStyleSheet("font-size: 12px;")
        layout.addWidget(self._dl_name_preview)
        self._update_dl_name_preview()

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setObjectName("Separator")
        sep.setFixedHeight(1)
        layout.addWidget(sep)

        row = QHBoxLayout()
        self._lbl_sponsorblock = QLabel(tr("settings_label_sponsorblock"))
        row.addWidget(self._lbl_sponsorblock)
        row.addStretch()
        self._sponsorblock_check = QCheckBox()
        self._sponsorblock_check.setChecked(self._settings.sponsorblock)
        self._sponsorblock_check.stateChanged.connect(self._on_sponsorblock_changed)
        row.addWidget(self._sponsorblock_check)
        layout.addLayout(row)
        self._hint_sponsorblock = QLabel(tr("settings_hint_sponsorblock"))
        self._hint_sponsorblock.setObjectName("TextMuted")
        self._hint_sponsorblock.setWordWrap(True)
        self._hint_sponsorblock.setStyleSheet("font-size: 12px;")
        layout.addWidget(self._hint_sponsorblock)

        return card

    def _on_dl_name_changed(self, text: str) -> None:
        self._settings.download_name_template = text.strip() or "{title}"
        self._update_dl_name_preview()
        self._save()

    def _update_dl_name_preview(self) -> None:
        from core.downloader import download_name
        sample = {"title": "My video", "channel": "Videl", "date": "2026-11-30", "id": "dQw4w9WgXcQ"}
        name = download_name(self._settings.download_name_template, fields=sample)
        self._dl_name_preview.setText(f"{tr('settings_preview_label')}{name}.mp4")

    def _on_sponsorblock_changed(self, _state: int) -> None:
        self._settings.sponsorblock = self._sponsorblock_check.isChecked()
        self._save()

    def _build_cookies_card(self) -> QFrame:
        card = self._card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(14)

        self._hdr_cookies = self._section_header(tr("settings_header_cookies"))
        layout.addWidget(self._hdr_cookies)

        self._lbl_cookies_file = QLabel(tr("settings_label_cookies_file"))
        layout.addWidget(self._lbl_cookies_file)

        self._hint_cookies_file = QLabel(tr("settings_hint_cookies_file"))
        self._hint_cookies_file.setObjectName("TextMuted")
        self._hint_cookies_file.setWordWrap(True)
        self._hint_cookies_file.setStyleSheet("font-size: 12px;")
        layout.addWidget(self._hint_cookies_file)

        file_row = QHBoxLayout()
        self._cookies_file_input = QLineEdit()
        self._cookies_file_input.setObjectName("PillInput")
        self._cookies_file_input.setPlaceholderText(tr("settings_placeholder_cookies_file"))
        self._cookies_file_input.setText(self._settings.cookies_file or "")
        self._cookies_file_input.setReadOnly(True)
        file_row.addWidget(self._cookies_file_input)
        self._browse_cookies_btn = QPushButton(tr("btn_browse"))
        self._browse_cookies_btn.setObjectName("BrowseBtn")
        self._browse_cookies_btn.setFixedWidth(90)
        self._browse_cookies_btn.clicked.connect(self._browse_cookies_file)
        file_row.addWidget(self._browse_cookies_btn)
        self._clear_cookies_btn = QPushButton(tr("btn_clear"))
        self._clear_cookies_btn.setObjectName("BrowseBtn")
        self._clear_cookies_btn.setFixedWidth(60)
        self._clear_cookies_btn.clicked.connect(self._clear_cookies_file)
        file_row.addWidget(self._clear_cookies_btn)
        layout.addLayout(file_row)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setObjectName("Separator")
        sep.setFixedHeight(1)
        layout.addWidget(sep)

        self._hdr_cookies_browser = self._section_header(tr("settings_header_cookies_browser"))
        layout.addWidget(self._hdr_cookies_browser)

        self._hint_cookies_browser = QLabel(tr("settings_hint_cookies_browser"))
        self._hint_cookies_browser.setObjectName("TextMuted")
        self._hint_cookies_browser.setWordWrap(True)
        self._hint_cookies_browser.setStyleSheet("font-size: 12px;")
        layout.addWidget(self._hint_cookies_browser)

        row = QHBoxLayout()
        self._lbl_cookies_browser = QLabel(tr("settings_label_cookies_browser"))
        row.addWidget(self._lbl_cookies_browser)
        row.addStretch()
        self._cookies_combo = QComboBox()
        self._cookies_combo.addItems([
            tr("settings_cookies_disabled"), "Chrome", "Firefox", "Edge",
            "Brave", "Opera", "Chromium", "Safari",
        ])
        _browser_map = {
            "": 0, "chrome": 1, "firefox": 2, "edge": 3,
            "brave": 4, "opera": 5, "chromium": 6, "safari": 7,
        }
        self._cookies_combo.setCurrentIndex(
            _browser_map.get(self._settings.cookies_browser.lower(), 0)
        )
        self._cookies_combo.setFixedWidth(160)
        self._cookies_combo.currentIndexChanged.connect(self._on_cookies_changed)
        row.addWidget(self._cookies_combo)
        layout.addLayout(row)

        return card

    def _build_spotify_card(self) -> QFrame:
        card = self._card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)

        self._hdr_spotify = self._section_header(tr("settings_header_spotify"))
        layout.addWidget(self._hdr_spotify)

        self._hint_spotify = QLabel(tr("settings_hint_spotify"))
        self._hint_spotify.setObjectName("TextMuted")
        self._hint_spotify.setWordWrap(True)
        self._hint_spotify.setStyleSheet("font-size: 12px;")
        layout.addWidget(self._hint_spotify)

        self._lbl_spotify_id = QLabel(tr("settings_label_spotify_id"))
        layout.addWidget(self._lbl_spotify_id)
        self._spotify_id_input = QLineEdit()
        self._spotify_id_input.setObjectName("PillInput")
        self._spotify_id_input.setPlaceholderText(tr("settings_placeholder_spotify_id"))
        self._spotify_id_input.setText(self._settings.spotify_client_id)
        self._spotify_id_input.textChanged.connect(self._on_spotify_id_changed)
        layout.addWidget(self._spotify_id_input)

        self._lbl_spotify_secret = QLabel(tr("settings_label_spotify_secret"))
        layout.addWidget(self._lbl_spotify_secret)
        self._spotify_secret_input = QLineEdit()
        self._spotify_secret_input.setObjectName("PillInput")
        self._spotify_secret_input.setPlaceholderText(tr("settings_placeholder_spotify_secret"))
        self._spotify_secret_input.setText(self._settings.spotify_client_secret)
        self._spotify_secret_input.setEchoMode(QLineEdit.EchoMode.Password)
        self._spotify_secret_input.textChanged.connect(self._on_spotify_secret_changed)
        layout.addWidget(self._spotify_secret_input)

        return card

    def _build_tools_card(self) -> QFrame:
        card = self._card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(14)

        self._hdr_tools = self._section_header(tr("settings_header_tools"))
        layout.addWidget(self._hdr_tools)

        row = QHBoxLayout()
        self._lbl_ytdlp = QLabel(tr("settings_label_ytdlp"))
        self._lbl_ytdlp.setObjectName("TextSecondary")
        row.addWidget(self._lbl_ytdlp)
        self._hint_ytdlp = QLabel(tr("settings_hint_ytdlp"))
        self._hint_ytdlp.setObjectName("TextMuted")
        self._hint_ytdlp.setStyleSheet("font-size: 12px;")
        row.addWidget(self._hint_ytdlp, 1)
        self._ytdlp_btn = QPushButton(tr("settings_btn_update_ytdlp"))
        self._ytdlp_btn.setFixedWidth(140)
        self._ytdlp_btn.clicked.connect(self._on_update_ytdlp)
        row.addWidget(self._ytdlp_btn)
        layout.addLayout(row)

        self._ytdlp_status = QLabel("")
        self._ytdlp_status.setObjectName("TextMuted")
        self._ytdlp_status.setStyleSheet("font-size: 12px;")
        layout.addWidget(self._ytdlp_status)

        try:
            from utils.ytdlp_updater import current_version
            ver = current_version()
            if ver:
                self._ytdlp_status.setText(f"Current yt-dlp: {ver}")
        except Exception:
            pass

        return card

    def retranslate_ui(self) -> None:
        """Update all translatable text in the settings section."""
        # Category rail, search box, and the current page's title.
        for btn, (_cid, label_key, _icon, _cards) in zip(self._nav_buttons, self._CATEGORIES):
            btn.setText(_nav_label(tr(label_key)))
        self._search.setPlaceholderText(tr("settings_search_placeholder"))
        self._rail_heading.setText(tr("settings_cat_heading"))
        self._select_category(self._current_category)   # title + subtitle

        # Appearance
        self._hdr_appearance.setText(tr("settings_header_appearance"))
        self._lbl_theme.setText(tr("settings_label_theme"))
        ci = self._theme_combo.currentIndex()
        self._theme_combo.blockSignals(True)
        self._theme_combo.clear()
        self._theme_combo.addItems([
            tr("settings_theme_auto"), tr("settings_theme_light"), tr("settings_theme_dark"),
        ])
        self._theme_combo.setCurrentIndex(ci)
        self._theme_combo.blockSignals(False)

        # Behavior
        self._hdr_behavior.setText(tr("settings_header_behavior"))
        self._lbl_quit.setText(tr("settings_label_quit_on_close"))
        self._hint_quit.setText(tr("settings_hint_quit_on_close"))
        if self._lbl_startup:
            self._lbl_startup.setText(tr("settings_label_start_with_windows"))
        if self._hint_startup:
            self._hint_startup.setText(tr("settings_hint_start_with_windows"))
        self._hdr_advanced.setText(tr("settings_header_advanced"))
        self._lbl_timeout.setText(tr("settings_label_intercept_timeout"))
        self._lbl_ext_bridge.setText(tr("settings_label_ext_bridge"))
        self._hint_ext_bridge.setText(tr("settings_hint_ext_bridge"))
        self._lbl_ext_port.setText(tr("settings_label_ext_port"))
        self._lbl_ext_install.setText(tr("settings_label_ext_install"))
        self._ext_install_btn.setText(tr("settings_btn_ext_install"))
        self._hint_ext_install.setText(tr("settings_hint_ext_install"))

        # File paths
        self._hdr_paths.setText(tr("settings_header_file_paths"))
        self._lbl_output_folder.setText(tr("settings_label_output_folder"))
        self._folder_input.setPlaceholderText(tr("settings_placeholder_output_folder"))
        self._browse_folder_btn.setText(tr("btn_browse"))
        self._lbl_codec.setText(tr("settings_label_codec"))
        ci = self._codec_combo.currentIndex()
        self._codec_combo.blockSignals(True)
        self._codec_combo.clear()
        self._codec_combo.addItems([
            tr("settings_codec_original"), tr("settings_codec_h264"),
            tr("settings_codec_h265"), tr("settings_codec_vp9"),
        ])
        self._codec_combo.setCurrentIndex(ci)
        self._codec_combo.blockSignals(False)

        # Naming
        self._hdr_naming.setText(tr("settings_header_naming"))
        self._hint_naming.setText(tr("settings_hint_naming"))
        self._template_input.setPlaceholderText(tr("settings_placeholder_naming"))
        self._update_template_preview(self._settings.output_name_template)

        # Downloads
        self._hdr_dl_name.setText(tr("settings_header_download_name"))
        self._hint_dl_name.setText(tr("settings_hint_download_name"))
        self._update_dl_name_preview()
        self._lbl_sponsorblock.setText(tr("settings_label_sponsorblock"))
        self._hint_sponsorblock.setText(tr("settings_hint_sponsorblock"))

        # Cookies
        self._hdr_cookies.setText(tr("settings_header_cookies"))
        self._lbl_cookies_file.setText(tr("settings_label_cookies_file"))
        self._hint_cookies_file.setText(tr("settings_hint_cookies_file"))
        self._cookies_file_input.setPlaceholderText(tr("settings_placeholder_cookies_file"))
        self._browse_cookies_btn.setText(tr("btn_browse"))
        self._clear_cookies_btn.setText(tr("btn_clear"))
        self._hdr_cookies_browser.setText(tr("settings_header_cookies_browser"))
        self._hint_cookies_browser.setText(tr("settings_hint_cookies_browser"))
        self._lbl_cookies_browser.setText(tr("settings_label_cookies_browser"))
        ci = self._cookies_combo.currentIndex()
        self._cookies_combo.blockSignals(True)
        self._cookies_combo.clear()
        self._cookies_combo.addItems([
            tr("settings_cookies_disabled"), "Chrome", "Firefox", "Edge",
            "Brave", "Opera", "Chromium", "Safari",
        ])
        self._cookies_combo.setCurrentIndex(ci)
        self._cookies_combo.blockSignals(False)

        # Spotify
        self._hdr_spotify.setText(tr("settings_header_spotify"))
        self._hint_spotify.setText(tr("settings_hint_spotify"))
        self._lbl_spotify_id.setText(tr("settings_label_spotify_id"))
        self._spotify_id_input.setPlaceholderText(tr("settings_placeholder_spotify_id"))
        self._lbl_spotify_secret.setText(tr("settings_label_spotify_secret"))
        self._spotify_secret_input.setPlaceholderText(tr("settings_placeholder_spotify_secret"))

        # Tools
        self._hdr_tools.setText(tr("settings_header_tools"))
        self._lbl_ytdlp.setText(tr("settings_label_ytdlp"))
        self._hint_ytdlp.setText(tr("settings_hint_ytdlp"))
        self._ytdlp_btn.setText(tr("settings_btn_update_ytdlp"))

        # File search. The drive rows carry translated status and button text,
        # and they are only written by _refresh_index_rows — so a language
        # switch left them in whatever language the app started in.
        self._hdr_file_search.setText(tr("settings_file_search"))
        self._hint_file_search.setText(tr("finder_index_hint"))
        self._refresh_index_rows()

        # Keyboard shortcuts. Built once per row, so each label has to be
        # re-read rather than rebuilt.
        self._hdr_keybinds.setText(tr("settings_keybinds"))
        self._hint_keybinds.setText(tr("keybind_hint"))
        for group_key, label in self._keybind_group_lbls.items():
            label.setText(tr(group_key))
        for label, label_key in self._keybind_action_lbls.values():
            label.setText(tr(label_key))
        self._keybind_reset_btn.setText(tr("keybind_reset_all"))

        self.storage_card.retranslate_ui()
        self._cards["whats_new"].retranslate_ui()
        if self.license_card is not None:
            self.license_card.retranslate_ui()

    def _on_update_ytdlp(self) -> None:
        from gui.worker import Worker
        from utils import ytdlp_updater

        # Works in frozen builds too: yt-dlp is pip-installed into a user-writable
        # dir and prepended to sys.path at launch, so it shadows the bundled copy
        # without rebuilding Videl. The new version takes effect after a restart.
        self._ytdlp_btn.setEnabled(False)
        self._ytdlp_status.setText("Updating yt-dlp…")

        def _run_update():
            return ytdlp_updater.update()

        def _on_done(payload) -> None:
            self._ytdlp_btn.setEnabled(True)
            rc, output = payload
            if rc == 0:
                ver = ytdlp_updater.installed_target_version()
                if "already up-to-date" in output.lower() or "already satisfied" in output.lower():
                    self._ytdlp_status.setText(
                        f"yt-dlp already up to date ({ver})." if ver else "yt-dlp already up to date."
                    )
                else:
                    self._ytdlp_status.setText(
                        f"Updated to yt-dlp {ver} — restart Videl to use it."
                        if ver else "yt-dlp updated — restart Videl to use it."
                    )
            else:
                lines = [l for l in output.strip().splitlines() if l.strip()]
                tail = lines[-1] if lines else f"pip exit {rc}"
                self._ytdlp_status.setText(f"Update failed: {tail}")

        def _on_error(exc_tuple) -> None:
            self._ytdlp_btn.setEnabled(True)
            self._ytdlp_status.setText(f"Error: {exc_tuple[1]}")

        self._ytdlp_worker = Worker(_run_update)
        self._ytdlp_worker.signals.result.connect(_on_done)
        self._ytdlp_worker.signals.error.connect(_on_error)
        self._ytdlp_worker.start()

    # ── Control handlers (all auto-save) ──────────────────────────────────────

    def _on_theme_changed(self, index: int) -> None:
        mode = ("auto", "light", "dark")[index]
        self._settings.theme_mode = mode
        if self._theme_manager:
            self._theme_manager.set_mode(mode)
        self._save()

    def _on_quit_changed(self, _state: int) -> None:
        self._settings.quit_on_close = self._quit_check.isChecked()
        self._save()

    def _on_startup_changed(self, _state: int) -> None:
        from utils.startup import set_startup
        set_startup(self._startup_check.isChecked())

    def _on_folder_changed(self, text: str) -> None:
        self._settings.output_folder = text.strip() or None
        self._save()

    def _browse_folder(self) -> None:
        start = self._folder_input.text() or os.path.expanduser("~")
        directory = QFileDialog.getExistingDirectory(self, tr("dialog_select_output_folder"), start)
        if directory:
            self._folder_input.setText(directory)

    def _on_codec_changed(self, index: int) -> None:
        self._settings.default_codec = ("original", "h264", "hevc", "vp9")[index]
        self._save()

    def _on_timeout_changed(self, value: int) -> None:
        self._settings.intercept_timeout = value
        self._save()

    def _on_ext_bridge_changed(self, _state: int) -> None:
        self._settings.extension_bridge_enabled = self._ext_bridge_check.isChecked()
        self._save()

    def _on_ext_port_changed(self, value: int) -> None:
        self._settings.extension_bridge_port = value
        self._save()

    def _on_install_extension(self) -> None:
        """Open the bundled extension folder and show install instructions."""
        import sys as _sys
        import subprocess
        from core.paths import browser_extension_dir
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtWidgets import QMessageBox

        folder = browser_extension_dir()
        if not os.path.isdir(folder):
            QMessageBox.warning(
                self,
                tr("ext_install_dialog_title"),
                tr("ext_install_missing_folder").format(path=folder),
            )
            return

        # Reveal the folder in the file manager.
        if _sys.platform == "win32":
            try:
                subprocess.Popen(["explorer", folder])
            except OSError:
                QDesktopServices.openUrl(QUrl.fromLocalFile(folder))
        elif _sys.platform == "darwin":
            try:
                subprocess.Popen(["open", folder])
            except OSError:
                QDesktopServices.openUrl(QUrl.fromLocalFile(folder))
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

        # Show a dialog with the per-browser URLs and step list. We can't
        # reliably auto-open chrome://extensions because the OS shell handler
        # routes through the default browser, which may not be Chrome/Edge.
        QMessageBox.information(
            self,
            tr("ext_install_dialog_title"),
            tr("ext_install_dialog_body").format(path=folder),
        )

    def _browse_cookies_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, tr("dialog_select_cookies"), os.path.expanduser("~"),
            tr("dialog_cookies_filter")
        )
        if path:
            self._cookies_file_input.setText(path)
            self._settings.cookies_file = path
            self._save()

    def _clear_cookies_file(self) -> None:
        self._cookies_file_input.clear()
        self._settings.cookies_file = ""
        self._save()

    def _on_cookies_changed(self, index: int) -> None:
        browsers = ("", "chrome", "firefox", "edge", "brave", "opera", "chromium", "safari")
        self._settings.cookies_browser = browsers[index]
        self._save()

    def _on_spotify_id_changed(self, text: str) -> None:
        self._settings.spotify_client_id = text.strip()
        self._save()

    def _on_spotify_secret_changed(self, text: str) -> None:
        self._settings.spotify_client_secret = text.strip()
        self._save()

    def _save(self) -> None:
        SettingsManager.save(self._settings)
        self.settings_changed.emit(self._settings)

    # ── External API ──────────────────────────────────────────────────────────

    def reload_settings(self, settings: UserSettings) -> None:
        """Refresh controls from *settings* without triggering saves."""
        self._settings = settings
        widgets = [self._theme_combo, self._quit_check, self._folder_input,
                   self._codec_combo, self._timeout_spin,
                   self._ext_bridge_check, self._ext_port_spin,
                   self._cookies_combo, self._cookies_file_input,
                   self._spotify_id_input, self._spotify_secret_input,
                   self._template_input, self._dl_name_input,
                   self._sponsorblock_check]
        if self._startup_check is not None:
            widgets.append(self._startup_check)
        for widget in widgets:
            widget.blockSignals(True)

        self._theme_combo.setCurrentIndex(
            {"auto": 0, "light": 1, "dark": 2}.get(settings.theme_mode, 0)
        )
        self._quit_check.setChecked(settings.quit_on_close)
        self._folder_input.setText(settings.output_folder or "")
        self._codec_combo.setCurrentIndex(
            {"original": 0, "h264": 1, "hevc": 2, "vp9": 3}.get(settings.default_codec, 0)
        )
        self._timeout_spin.setValue(settings.intercept_timeout)
        self._ext_bridge_check.setChecked(
            getattr(settings, "extension_bridge_enabled", True)
        )
        self._ext_port_spin.setValue(
            getattr(settings, "extension_bridge_port", 17654)
        )
        self._spotify_id_input.setText(settings.spotify_client_id)
        self._spotify_secret_input.setText(settings.spotify_client_secret)
        _browser_map = {
            "": 0, "chrome": 1, "firefox": 2, "edge": 3,
            "brave": 4, "opera": 5, "chromium": 6, "safari": 7,
        }
        self._cookies_combo.setCurrentIndex(
            _browser_map.get(settings.cookies_browser.lower(), 0)
        )
        self._cookies_file_input.setText(settings.cookies_file or "")
        self._template_input.setText(settings.output_name_template)
        self._dl_name_input.setText(settings.download_name_template)
        self._sponsorblock_check.setChecked(settings.sponsorblock)
        if self._startup_check is not None:
            from utils.startup import is_startup_enabled
            self._startup_check.setChecked(is_startup_enabled())

        widgets = [self._theme_combo, self._quit_check, self._folder_input,
                   self._codec_combo, self._timeout_spin,
                   self._ext_bridge_check, self._ext_port_spin,
                   self._cookies_combo, self._cookies_file_input,
                   self._spotify_id_input, self._spotify_secret_input,
                   self._template_input, self._dl_name_input,
                   self._sponsorblock_check]
        if self._startup_check is not None:
            widgets.append(self._startup_check)
        for widget in widgets:
            widget.blockSignals(False)

        self._update_template_preview(settings.output_name_template)
        self._update_dl_name_preview()

    def sync_theme(self, mode: str) -> None:
        """Update theme combo without triggering _on_theme_changed."""
        self._theme_combo.blockSignals(True)
        self._theme_combo.setCurrentIndex({"auto": 0, "light": 1, "dark": 2}.get(mode, 0))
        self._theme_combo.blockSignals(False)
        # Rail icons are tinted at load time, so they need redrawing for the
        # new palette or they keep the old theme's colour.
        self._retint_rail()


# ── Welcome dialog (first launch) ────────────────────────────────────────────

class WelcomeDialog(QDialog):
    """Shown once on first launch — directs the user to the How to Use section.

    Also the What's new card after an update: title, body, no hint, and its
    own button texts (go opens Settings, What's new).
    """

    go_to_tutorial = Signal()

    def __init__(self, parent=None, title: str | None = None, body: str | None = None,
                 hint: bool = True, go: str | None = None, dismiss_text: str | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("WelcomeDialog")
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedWidth(420)
        self.setModal(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Card body
        card = QFrame()
        card.setObjectName("WelcomeCard")
        card.setStyleSheet(
            "QFrame#WelcomeCard {"
            "  background-color: #1C2333;"
            "  border: 1px solid #30363D;"
            "  border-radius: 12px;"
            "}"
        )
        v = QVBoxLayout(card)
        v.setContentsMargins(32, 28, 32, 24)
        v.setSpacing(16)

        # Logo + title row
        hdr = QHBoxLayout()
        hdr.setSpacing(12)
        logo = QLabel()
        logo.setFixedSize(52, 36)
        logo.setStyleSheet("background: transparent;")
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        px = QPixmap(_APP_LOGO).scaled(52, 36, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        if not px.isNull():
            logo.setPixmap(px)
        hdr.addWidget(logo)
        title = QLabel(title or tr("welcome_title"))
        title.setStyleSheet("font-size: 16px; font-weight: bold; color: #E6EDF3;")
        hdr.addWidget(title)
        hdr.addStretch()
        v.addLayout(hdr)

        # Separator
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setObjectName("Separator")
        sep.setFixedHeight(1)
        v.addWidget(sep)

        # Body text
        body = QLabel(body or tr("welcome_body"))
        body.setWordWrap(True)
        body.setStyleSheet("color: #8B949E; font-size: 13px; line-height: 1.5;")
        v.addWidget(body)

        # Hint row showing the glowing icon
        show_hint = hint
        hint = QHBoxLayout()
        hint.setSpacing(8)
        hint_icon = QLabel()
        hint_icon.setFixedSize(18, 18)
        hint_px = _load_svg_icon("help.svg", 18, "#F59E0B")
        if not hint_px.isNull():
            hint_icon.setPixmap(hint_px)
        hint.addWidget(hint_icon)
        hint_lbl = QLabel(tr("welcome_hint"))
        hint_lbl.setStyleSheet("color: #F59E0B; font-size: 12px;")
        hint.addWidget(hint_lbl)
        hint.addStretch()
        if show_hint:
            v.addLayout(hint)
        else:
            hint_icon.hide()
            hint_lbl.hide()

        # Button row
        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        btn_row.addStretch()

        dismiss_btn = QPushButton(dismiss_text or tr("welcome_dismiss"))
        dismiss_btn.setObjectName("SecondaryBtn")
        dismiss_btn.setFixedHeight(36)
        dismiss_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        dismiss_btn.setStyleSheet(
            "QPushButton#SecondaryBtn {"
            "  background-color: transparent;"
            "  color: #8B949E;"
            "  border: 1px solid #30363D;"
            "  border-radius: 6px;"
            "  padding: 0 16px;"
            "  font-size: 13px;"
            "}"
            "QPushButton#SecondaryBtn:hover {"
            "  background-color: #21262D;"
            "  color: #E6EDF3;"
            "}"
        )
        dismiss_btn.clicked.connect(self.reject)
        btn_row.addWidget(dismiss_btn)

        go_btn = QPushButton(go or tr("welcome_go"))
        go_btn.setObjectName("PrimaryActionBtn")
        go_btn.setFixedHeight(36)
        go_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        go_btn.clicked.connect(self._on_go)
        btn_row.addWidget(go_btn)

        v.addLayout(btn_row)
        root.addWidget(card)

    def _on_go(self) -> None:
        self.go_to_tutorial.emit()
        self.accept()


def _round_window_corners(widget) -> None:
    """Ask Windows 11 to round a frameless window's corners.

    The window is frameless (own title bar), so Windows drew it with square
    corners. DWMWA_WINDOW_CORNER_PREFERENCE = DWMWCP_ROUND gives the native
    rounding and thin border; Windows squares them itself when maximized or
    snapped. Older Windows and other systems ignore it.
    """
    if sys.platform != "win32":
        return
    try:
        import ctypes
        pref = ctypes.c_int(2)  # DWMWCP_ROUND
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            int(widget.winId()), 33, ctypes.byref(pref), ctypes.sizeof(pref))  # 33 = DWMWA_WINDOW_CORNER_PREFERENCE
    except Exception:
        pass


# ── T007 / T008 / T009 / T010: Main Window ───────────────────────────────────

class MainWindow(QMainWindow):
    """PySide6 main application window (frameless, slate-blue design system).

    Layout::

        ┌─────────────────────────────────────────────────────────┐
        │  TitleBar (drag region + window controls)               │
        ├───────────────┬─────────────────────────────────────────┤
        │               │  [Section Tab Strip]                    │
        │  Sidebar      ├─────────────────────────────────────────┤
        │  (180 px)     │  Scrollable section content             │
        │               ├─────────────────────────────────────────┤
        │  [Logo + name]│  [ Primary Action Button — full width ] │
        │  Nav items    ├─────────────────────────────────────────┤
        │               │  Status Bar                             │
        └───────────────┴─────────────────────────────────────────┘
    """

    def __init__(self, settings: UserSettings, theme_manager) -> None:
        super().__init__()
        self.settings = settings
        self.theme_manager = theme_manager
        self._current_section: int = 0
        self._notifications: list[dict] = []
        self._section_busy: dict[int, bool] = {}

        # ── Window flags (frameless) ──────────────────────────────────────────
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setMinimumSize(1200, 820)
        self.resize(1360, 900)

        # ── Drag-and-drop (T017) ──────────────────────────────────────────────
        self.setAcceptDrops(True)

        # ── System tray (T018 / T020) ─────────────────────────────────────────
        self._tray = SystemTrayIcon(self)
        self._tray.restore_requested.connect(self._restore_from_tray)
        self._tray.settings_requested.connect(lambda: self._navigate_to(_section_index("settings")))
        self._tray.quit_requested.connect(self._quit_from_tray)

        # ── Central widget ────────────────────────────────────────────────────
        central = QWidget()
        central.setObjectName("CentralWidget")
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # T008: title bar
        self.title_bar = TitleBar(self)
        root.addWidget(self.title_bar)

        # Thin separator below title bar
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setObjectName("Separator")
        sep.setFixedHeight(1)
        root.addWidget(sep)

        # Body row: sidebar + right panel
        body = QWidget()
        body.setObjectName("Body")
        body_row = QHBoxLayout(body)
        body_row.setContentsMargins(0, 0, 0, 0)
        body_row.setSpacing(0)
        root.addWidget(body, 1)

        # T009: sidebar
        self._sidebar = self._build_sidebar()
        body_row.addWidget(self._sidebar)

        # T010: right panel (tab strip + content + action button)
        self._right_panel = self._build_right_panel()
        body_row.addWidget(self._right_panel, 1)

        # T007: status bar with QSizeGrip for frameless resize
        status_bar = QStatusBar()
        status_bar.setObjectName("StatusBar")
        status_bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        status_bar.customContextMenuRequested.connect(self._show_status_context_menu)
        self.setStatusBar(status_bar)
        status_bar.showMessage(tr("status_ready"))
        # QSizeGrip added to corner for window resizing (M-6)
        grip = QSizeGrip(self)
        status_bar.addPermanentWidget(grip)
        self._status_bar = status_bar
        self._status_message = tr("status_ready")

        # ── Keyboard shortcuts ────────────────────────────────────────────────
        # Every binding comes from core/keybinds.py so that the registry, the
        # title-bar menu and the settings page cannot drift apart. Rebuilt
        # whenever the user changes a binding — see _apply_keybinds.
        self._shortcuts: list = []
        # action id -> GlobalHotkey. One object per OS-level binding: a single
        # shared slot silently dropped the first registration as soon as a
        # second global action existed.
        self._global_hotkeys: dict = {}
        # HWNDs this session pinned, so they can be released on quit.
        self._pinned_windows: set = set()
        # Live RegionSelector, held so it is not garbage-collected mid-drag.
        self._region_selector = None
        self._screen_zoom = None
        # Running OCR worker, held so the QThread is not garbage-collected.
        self._ocr_worker = None
        # Reused across invocations so the window keeps its size/position.
        self._file_finder = None
        # Keeps the file index current as the disk changes, so a scan is a
        # one-off rather than something the user has to remember to repeat.
        self._index_watcher = None
        self._start_index_watcher()
        self._rule_runner = None
        self._start_rule_runner()
        if HAS_PRO:
            # Poll a pending order and check in (at most every 6 hours), off the GUI
            # thread; offline or a slow server must never delay startup.
            import threading

            from videl_pro import license_client

            def _checkin() -> None:
                threading.Thread(target=license_client.on_start, daemon=True, name="license-checkin").start()

            _checkin()
            # Also while the app stays open, so a revoke or renewal is not
            # held back until the next start. refresh() throttles itself.
            self._license_timer = QTimer(self)
            self._license_timer.timeout.connect(_checkin)
            self._license_timer.start(3600 * 1000)
        self._apply_keybinds()
        # Report a pick made while the window is hidden (the status bar cannot
        # be seen then).
        self._palette_section.color_picked.connect(self._on_color_picked)

        # Always keep the How to Use icon glowing so it's easy to find
        self._help_nav_btn.start_glow()

        # Browser extension bridge — local HTTP server on 127.0.0.1.
        # Receives video URLs from the Videl browser extension and routes
        # them into the Downloader tab.
        self._extension_bridge = ExtensionBridge(
            port=getattr(self.settings, "extension_bridge_port", 17654),
            parent=self,
        )
        self._extension_bridge.url_received.connect(self._on_extension_url)
        if getattr(self.settings, "extension_bridge_enabled", True):
            if not self._extension_bridge.start():
                self.update_status(tr("ext_bridge_port_busy"), is_error=True)

        # Start on Home page
        self._go_home()

        # Show welcome dialog on first launch
        if not self.settings.tutorial_seen:
            QTimer.singleShot(400, self._show_welcome)
        # After an update, once: what this version added. A fresh install has
        # no version seen yet and gets the welcome instead.
        if self.settings.seen_version != APP_VERSION:
            from core import changelog

            if self.settings.seen_version and changelog.for_version(APP_VERSION):
                QTimer.singleShot(400, self._show_whats_new)
            self.settings.seen_version = APP_VERSION
            SettingsManager.save(self.settings)

    # ── Sidebar ───────────────────────────────────────────────────────────────

    def _build_sidebar(self) -> QWidget:
        sidebar = QWidget()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(200)

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Header spacer — the app logo + name already appear once in the
        # TitleBar above; a second logo+name row here just duplicated the
        # branding in the top-left corner, so this is now a plain spacer.
        header = QWidget()
        header.setObjectName("SidebarHeader")
        header.setFixedHeight(16)
        layout.addWidget(header)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setObjectName("Separator")
        sep.setFixedHeight(1)
        layout.addWidget(sep)

        # ── Quick search (Ctrl+K) ────────────────────────────────────────────
        # Above nav so it competes with the brand for the user's first glance,
        # which is exactly the priority "promote search" recommendation calls
        # for. Same handler the Ctrl+K shortcut uses.
        search_row = QWidget()
        search_layout = QHBoxLayout(search_row)
        search_layout.setContentsMargins(12, 10, 12, 8)
        search_layout.setSpacing(0)
        self._search_btn = QPushButton(f"  ⌕  {tr('search_btn_label')}   Ctrl+K")
        self._search_btn.setObjectName("SearchSidebarBtn")
        self._search_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._search_btn.setFixedHeight(32)
        self._search_btn.clicked.connect(self._open_command_palette)
        search_layout.addWidget(self._search_btn)
        layout.addWidget(search_row)

        # ── Four primary nav buttons ──────────────────────────────────────────
        self._home_nav_btn         = NavButton(tr("nav_home"),         "dashboard.svg")
        self._tools_nav_btn        = NavButton(tr("nav_tools"),        "convert.svg")
        self._settings_nav_btn     = NavButton(tr("nav_settings"),     "settings.svg")
        self._help_nav_btn         = NavButton(tr("nav_how_to_use"),   "help.svg")
        self._bug_reporter_nav_btn = NavButton(tr("nav_bug_reporter"), "bug_report.svg")

        self._home_nav_btn.clicked.connect(self._go_home)
        self._tools_nav_btn.clicked.connect(self._go_tools)
        self._settings_nav_btn.clicked.connect(lambda: self._navigate_to(_section_index("settings")))
        self._help_nav_btn.clicked.connect(lambda: self._navigate_to(_section_index("tutorial")))
        self._bug_reporter_nav_btn.clicked.connect(lambda: self._navigate_to(_section_index("bug_reporter")))

        for btn in (self._home_nav_btn, self._tools_nav_btn,
                    self._settings_nav_btn, self._help_nav_btn,
                    self._bug_reporter_nav_btn):
            layout.addWidget(btn)

        # Keep a list for active-state management
        self._nav_buttons: list[NavButton] = [
            self._home_nav_btn,
            self._tools_nav_btn,
            self._settings_nav_btn,
            self._help_nav_btn,
            self._bug_reporter_nav_btn,
        ]

        layout.addStretch()

        # ── Dark mode toggle at bottom ────────────────────────────────────────
        sep2 = QFrame()
        sep2.setFrameShape(QFrame.Shape.HLine)
        sep2.setObjectName("Separator")
        sep2.setFixedHeight(1)
        layout.addWidget(sep2)

        dm_row = QWidget()
        dm_row.setObjectName("DarkModeRow")
        dm_row.setFixedHeight(52)
        dm_layout = QHBoxLayout(dm_row)
        dm_layout.setContentsMargins(16, 0, 16, 0)
        dm_layout.setSpacing(10)

        moon_lbl = QLabel()
        moon_lbl.setFixedSize(18, 18)
        moon_px = _load_svg_icon("theme_dark.svg", 18, "#8B949E")
        if not moon_px.isNull():
            moon_lbl.setPixmap(moon_px)
        dm_layout.addWidget(moon_lbl)

        self._dm_label = QLabel(tr("dark_mode"))
        self._dm_label.setObjectName("DarkModeLabel")
        dm_layout.addWidget(self._dm_label)
        dm_layout.addStretch()

        self._dm_toggle = ToggleSwitchButton()
        self._dm_toggle.setChecked(self.theme_manager.is_dark_mode())
        self._dm_toggle.toggled.connect(self._on_dm_toggle)
        dm_layout.addWidget(self._dm_toggle)
        # Demoted from the sidebar: the bright blue pill out-shouted primary
        # CTAs. Still added to the layout (then hidden) so the QWidget keeps
        # a live Qt parent — without it dm_row + its children get GC'd and
        # later retranslate_ui / theme-change calls hit "already deleted".
        self._dm_row = dm_row
        layout.addWidget(self._dm_row)
        self._dm_row.hide()

        # ── Language toggle (EN / AR) ─────────────────────────────────────────
        lang_sep = QFrame()
        lang_sep.setFrameShape(QFrame.Shape.HLine)
        lang_sep.setObjectName("Separator")
        lang_sep.setFixedHeight(1)
        layout.addWidget(lang_sep)

        lang_row = QWidget()
        lang_row.setObjectName("DarkModeRow")
        lang_row.setFixedHeight(44)
        lang_layout = QHBoxLayout(lang_row)
        lang_layout.setContentsMargins(12, 0, 12, 0)
        lang_layout.setSpacing(6)

        self._lang_en_btn = QPushButton("EN")
        self._lang_en_btn.setObjectName("LangBtn")
        self._lang_en_btn.setFixedSize(42, 26)
        self._lang_en_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._lang_en_btn.setCheckable(True)
        self._lang_en_btn.clicked.connect(lambda: self._switch_language("en"))

        self._lang_ar_btn = QPushButton("AR")
        self._lang_ar_btn.setObjectName("LangBtn")
        self._lang_ar_btn.setFixedSize(42, 26)
        self._lang_ar_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._lang_ar_btn.setCheckable(True)
        self._lang_ar_btn.clicked.connect(lambda: self._switch_language("ar"))

        current_lang = I18n.instance().current_language
        self._lang_en_btn.setChecked(current_lang == "en")
        self._lang_ar_btn.setChecked(current_lang == "ar")

        lang_layout.addStretch()
        lang_layout.addWidget(self._lang_en_btn)
        lang_layout.addWidget(self._lang_ar_btn)
        lang_layout.addStretch()
        layout.addWidget(lang_row)

        return sidebar

    def _on_dm_toggle(self, checked: bool) -> None:
        mode = "dark" if checked else "light"
        self.settings.theme_mode = mode
        self.theme_manager.set_mode(mode)
        SettingsManager.save(self.settings)

    def _switch_language(self, lang: str) -> None:
        """Switch UI language and persist to settings."""
        i18n = I18n.instance()
        if i18n.current_language == lang:
            return
        i18n.set_language(lang)
        self.theme_manager.set_rtl(i18n.is_rtl)
        self.settings.language = lang
        SettingsManager.save(self.settings)
        self._retranslate_ui()

    def _retranslate_ui(self) -> None:
        """Update all translatable strings in the main window after a language change."""
        lang = I18n.instance().current_language

        self.title_bar.retranslate_ui()

        # Sidebar nav buttons
        self._home_nav_btn._text_label.setText(tr("nav_home"))
        self._tools_nav_btn._text_label.setText(tr("nav_tools"))
        self._settings_nav_btn._text_label.setText(tr("nav_settings"))
        self._help_nav_btn._text_label.setText(tr("nav_how_to_use"))
        self._bug_reporter_nav_btn._text_label.setText(tr("nav_bug_reporter"))
        self._dm_label.setText(tr("dark_mode"))
        if hasattr(self, "_search_btn"):
            self._search_btn.setText(f"  ⌕  {tr('search_btn_label')}   Ctrl+K")

        # Language toggle button checked state
        self._lang_en_btn.blockSignals(True)
        self._lang_ar_btn.blockSignals(True)
        self._lang_en_btn.setChecked(lang == "en")
        self._lang_ar_btn.setChecked(lang == "ar")
        self._lang_en_btn.blockSignals(False)
        self._lang_ar_btn.blockSignals(False)

        # Title bar tooltips
        self.title_bar._btn_queue.setToolTip(tr("titlebar_queue"))
        self.title_bar._btn_shortcuts.setToolTip(tr("titlebar_shortcuts"))
        self.title_bar._btn_bell.setToolTip(tr("titlebar_notifications"))
        self.title_bar._btn_news.setToolTip(tr("titlebar_whats_new"))
        self.title_bar._btn_min.setToolTip(tr("titlebar_minimize"))
        self.title_bar._btn_max.setToolTip(tr("titlebar_maximize"))
        self.title_bar._btn_close.setToolTip(tr("titlebar_close"))
        self.title_bar._btn_menu.setToolTip(tr("titlebar_more"))

        # Status bar
        if self._status_message == tr("status_ready") or self._status_message in (
            "Ready", "جاهز"
        ):
            self._status_bar.showMessage(tr("status_ready"))
            self._status_message = tr("status_ready")

        # Re-render tab bar for current section if it's a tool section
        if self._current_section < len(_SECTIONS_META):
            self._section_tab_bar.blockSignals(True)
            current_tab = self._section_tab_bar.currentIndex()
            while self._section_tab_bar.count():
                self._section_tab_bar.removeTab(0)
            for tab_label in _section(self._current_section)["tabs"]:
                self._section_tab_bar.addTab(tab_label)
            self._section_tab_bar.setCurrentIndex(max(0, current_tab))
            self._section_tab_bar.blockSignals(False)

        # Help button tooltip
        if hasattr(self, "_help_btn"):
            self._help_btn.setToolTip(tr("help_btn_tooltip"))

        # Primary action button
        action_label = _section(self._current_section).get("action_label") if self._current_section < len(_SECTIONS_META) else None
        if action_label and self._action_btn_container.isVisible():
            is_busy = self._section_busy.get(self._current_section, False)
            self._primary_btn.setText(tr("action_cancel") if is_busy else action_label)

        # Notify home/tools pages to refresh their text
        if hasattr(self._home_page, "retranslate_ui"):
            self._home_page.retranslate_ui()
        if hasattr(self._tools_page, "retranslate_ui"):
            self._tools_page.retranslate_ui()

        # Every section, tools and app pages alike
        for section in self._section_widgets:
            if hasattr(section, "retranslate_ui"):
                section.retranslate_ui()

    def _on_theme_mode_changed(self, mode: str) -> None:
        """Sync sidebar toggle and settings combo when theme changes from any source."""
        want_dark = mode == "dark"
        self._dm_toggle.set_dark_mode(want_dark)
        if self._dm_toggle.isChecked() != want_dark:
            self._dm_toggle.blockSignals(True)
            self._dm_toggle.setChecked(want_dark)
            self._dm_toggle.blockSignals(False)
        self._settings_section_widget.sync_theme(mode)
        # Widgets that paint their own colours (the markdown editor's gutter and
        # syntax highlighting) can't be restyled by QSS alone.
        for widget in self._section_widgets:
            if hasattr(widget, "apply_theme"):
                widget.apply_theme(want_dark)

    # ── T010: Right panel ─────────────────────────────────────────────────────

    def _make_section(self, meta: dict) -> QWidget:
        """Instantiate the section widget described by one _SECTIONS_META entry."""
        if meta["id"] == "settings":
            return SettingsSection(self.settings, self.theme_manager)
        # Tool sections take the user settings; the app pages (history,
        # tutorial, bug reporter) take none.
        return meta["cls"](self.settings) if meta["action_key"] else meta["cls"]()

    def _build_right_panel(self) -> QWidget:
        panel = QWidget()
        panel.setObjectName("RightPanel")

        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Section tab strip (flat, underline-style) + per-section help button
        self._section_tab_bar = QTabBar()
        self._section_tab_bar.setObjectName("SectionTabBar")
        self._section_tab_bar.setExpanding(False)
        self._section_tab_bar.setDrawBase(False)
        self._section_tab_bar.currentChanged.connect(self._on_section_tab_changed)

        header_row = QWidget()
        self._section_header_row = header_row
        header_row.setObjectName("SectionHeaderRow")
        header_h = QHBoxLayout(header_row)
        header_h.setContentsMargins(0, 0, 8, 0)
        header_h.setSpacing(0)
        header_h.addWidget(self._section_tab_bar, 1)

        self._help_btn = QPushButton("?")
        self._help_btn.setObjectName("SectionHelpBtn")
        self._help_btn.setFixedSize(26, 26)
        self._help_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._help_btn.setToolTip(tr("help_btn_tooltip"))
        self._help_btn.setStyleSheet(
            "QPushButton#SectionHelpBtn {"
            "  border: 1px solid #3B82F6;"
            "  border-radius: 13px;"
            "  color: #3B82F6;"
            "  font-weight: bold;"
            "  background: transparent;"
            "}"
            "QPushButton#SectionHelpBtn:hover {"
            "  background: rgba(59,130,246,0.12);"
            "}"
        )
        self._help_btn.clicked.connect(self._on_help_btn_clicked)
        self._pro_chip = QPushButton("")
        self._pro_chip.setObjectName("ChipBtn")
        self._pro_chip.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pro_chip.clicked.connect(self.open_license)
        self._pro_chip.hide()
        header_h.addWidget(self._pro_chip, 0, Qt.AlignmentFlag.AlignVCenter)
        header_h.addSpacing(8)
        header_h.addWidget(self._help_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        layout.addWidget(header_row)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setObjectName("Separator")
        sep.setFixedHeight(1)
        layout.addWidget(sep)

        # Stacked widget — one widget per section
        self._content_stack = QStackedWidget()
        self._content_stack.setObjectName("ContentStack")
        layout.addWidget(self._content_stack, 1)

        # ── Instantiate section widgets ───────────────────────────────────────
        # Built from _SECTIONS_META alone, so the stack order, the widget list
        # and the operation sections cannot drift apart. Adding a tool = one
        # meta entry.
        self._sections: dict[str, QWidget] = {
            m["id"]: self._make_section(m) for m in _SECTIONS_META
        }
        self._section_widgets: list[QWidget] = list(self._sections.values())

        # Named handles for the sections the window talks to directly.
        s = self._sections
        self._download_section = s["download"]
        self._palette_section = s["palette"]
        self._folder_rules_section = s.get("folder_rules")
        self._history_section = s["history"]
        self._settings_section_widget = s["settings"]

        if self._folder_rules_section is not None:
            self._folder_rules_section.rules_changed.connect(self._restart_rule_runner)
        self._settings_section_widget.settings_changed.connect(self._on_settings_changed)
        if self._settings_section_widget.license_card is not None:
            self._settings_section_widget.license_card.license_changed.connect(self.refresh_pro_chip)
        self._settings_section_widget.storage_card.storage_changed.connect(
            self._refresh_tool_install_states)

        # Operation sections (those with a primary action): status messages go
        # through _on_status_message so tray notifications fire too, and
        # busy_changed flips the primary button between its label and Cancel.
        for idx, meta in enumerate(_SECTIONS_META):
            if not meta["action_key"]:
                continue
            section = self._section_widgets[idx]
            section.status_message.connect(self._on_status_message)
            section.busy_changed.connect(
                lambda busy, i=idx: self._on_section_busy_changed(i, busy)
            )

        # queue_changed → update queue badge in title bar
        self._download_section.queue_changed.connect(self._on_queue_changed)

        # theme_changed → keep sidebar toggle and settings combo in sync
        self.theme_manager.theme_changed.connect(self._on_theme_mode_changed)

        for widget in self._section_widgets:
            self._content_stack.addWidget(widget)

        # Home and Tools pages — appended after section widgets; use
        # _content_stack.indexOf() to navigate, never hardcoded indices.
        self._home_page = HomePage(
            navigate_cb=self._navigate_from_card,
            show_tools_cb=self._go_tools,
        )
        self._home_page.open_with.connect(self._open_with_tool)
        self._tools_page = ToolsPage(navigate_cb=self._navigate_from_card)
        self._content_stack.addWidget(self._home_page)
        self._content_stack.addWidget(self._tools_page)

        # Separator above primary action button
        sep2 = QFrame()
        sep2.setFrameShape(QFrame.Shape.HLine)
        sep2.setObjectName("Separator")
        sep2.setFixedHeight(1)
        layout.addWidget(sep2)

        # Primary action button (full-width pill, hidden for sections with action_label=None)
        self._action_btn_container = QWidget()
        self._action_btn_container.setObjectName("ActionBtnContainer")
        btn_row = QHBoxLayout(self._action_btn_container)
        btn_row.setContentsMargins(20, 12, 20, 12)

        self._primary_btn = QPushButton("Download")
        self._primary_btn.setObjectName("PrimaryActionBtn")
        self._primary_btn.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        self._primary_btn.setFixedHeight(48)
        self._primary_btn.clicked.connect(self._on_primary_action)
        btn_row.addWidget(self._primary_btn)
        layout.addWidget(self._action_btn_container)

        return panel

    # ── Navigation ────────────────────────────────────────────────────────────

    def _navigate_to(self, index: int) -> None:
        """Switch to tool section *index* (0–11), updating tab bar and action button."""
        self._current_section = index

        # Refresh history whenever the history section is activated
        if index == _section_index("history"):
            self._history_section.refresh()

        # Update sidebar: settings/help/bug reporter highlight their buttons;
        # all other tool sections show no sidebar button active.
        if index == _section_index("settings"):
            self._set_sidebar_active(self._settings_nav_btn)
        elif index == _section_index("tutorial"):
            self._set_sidebar_active(self._help_nav_btn)
        elif index == _section_index("bug_reporter"):
            self._set_sidebar_active(self._bug_reporter_nav_btn)
        else:
            self._set_sidebar_active(None)

        # Switch content
        self._content_stack.setCurrentIndex(index)

        # Show header (tab bar + help) for tool sections
        self._section_header_row.setVisible(True)

        # Rebuild the section tab bar for this section
        sec = _section(index)
        self._section_tab_bar.blockSignals(True)
        while self._section_tab_bar.count():
            self._section_tab_bar.removeTab(0)
        for tab_label in sec["tabs"]:
            self._section_tab_bar.addTab(tab_label)
        self._section_tab_bar.blockSignals(False)

        # Help button: visible only when an entry exists, and not for the tutorial section itself
        section_id = sec["id"]
        has_help = section_id != "tutorial" and get_tutorial_entry(section_id) is not None
        self._help_btn.setVisible(has_help)
        self.refresh_pro_chip()

        # Show/hide primary action button
        action_label = sec.get("action_label")
        if action_label:
            is_busy = self._section_busy.get(index, False)
            self._primary_btn.setText(tr("action_cancel") if is_busy else action_label)
            self._action_btn_container.setVisible(True)
        else:
            self._action_btn_container.setVisible(False)

    def open_license(self) -> None:
        """Settings, License: the target of every "Get Pro" button."""
        if self._settings_section_widget.license_card is None:
            return
        self._navigate_to(_section_index("settings"))
        self._settings_section_widget.select_category_id("license")

    def refresh_pro_chip(self) -> None:
        """Without a license: "Pro: 2 of 3 free runs left today" on a Pro tool, and
        the batch version of it on a free tool with a batch mode."""
        meta = _SECTIONS_META[self._current_section] if self._current_section < len(_SECTIONS_META) else {}
        left = None
        if meta.get("pro") or (meta.get("batch") and HAS_PRO):
            from videl_pro import quota

            left = quota.remaining()
        self._pro_chip.setVisible(left is not None)
        if left is not None:
            key = "pro_chip" if meta.get("pro") else "pro_chip_batch"
            self._pro_chip.setText(tr(key).format(left=left, total=quota.DAILY_JOBS))

    def _on_help_btn_clicked(self) -> None:
        """Open the inline help dialog for the current section."""
        if self._current_section >= len(_SECTIONS_META):
            return
        section_id = _SECTIONS_META[self._current_section]["id"]
        open_help_for_section(section_id, parent=self)

    def _go_home(self) -> None:
        """Switch to the Home Dashboard page."""
        self._set_sidebar_active(self._home_nav_btn)
        self._content_stack.setCurrentIndex(self._content_stack.indexOf(self._home_page))
        self._section_header_row.setVisible(False)
        self._action_btn_container.setVisible(False)

    def _go_tools(self) -> None:
        """Switch to the Tools Grid page."""
        self._set_sidebar_active(self._tools_nav_btn)
        self._content_stack.setCurrentIndex(self._content_stack.indexOf(self._tools_page))
        self._section_header_row.setVisible(False)
        self._action_btn_container.setVisible(False)

    def _navigate_from_card(self, section_index: int) -> None:
        """Navigate to a tool section when a card is clicked from Home/Tools page."""
        self._set_sidebar_active(None)
        self._navigate_to(section_index)
        # Refresh the home Recent strip so the next return to Home reflects
        # the just-opened tool. Cheap — single JSON read.
        if hasattr(self, "_home_page"):
            self._home_page.refresh_recent()

    def _open_command_palette(self) -> None:
        """Show Ctrl+K command palette to fuzzy-jump into any tool."""
        from gui.command_palette import CommandPalette
        dlg = CommandPalette(self._navigate_from_card, parent=self)
        # Center within main window.
        geo = self.geometry()
        dlg.move(
            geo.x() + (geo.width() - dlg.width()) // 2,
            geo.y() + max(60, (geo.height() - dlg.height()) // 3),
        )
        dlg.exec()

    def _open_with_tool(self, tool_id: str, section_idx: int, paths: list) -> None:
        """A tool picked from Home's drop suggestions: open it with the files."""
        from core import recent_jobs as _recent_jobs
        _recent_jobs.record_open(tool_id, section_idx)
        self._navigate_from_card(section_idx)
        if self._load_into(self._section_widgets[section_idx], paths):
            self.update_status(tr("status_loaded").format(count=len(paths)), False)

    def _set_sidebar_active(self, active_btn) -> None:
        """Mark one sidebar button active, clear the rest."""
        for btn in (self._home_nav_btn, self._tools_nav_btn,
                    self._settings_nav_btn, self._help_nav_btn):
            btn.set_active(btn is active_btn)
        # Keep tutorial glow regardless of active state
        self._help_nav_btn.start_glow()

    def open_whats_new(self) -> None:
        """Settings, What's new: every version and what it added."""
        self._navigate_to(_section_index("settings"))
        self._settings_section_widget.select_category_id("whats_new")

    def _show_whats_new(self) -> None:
        from core import changelog

        entry = changelog.for_version(APP_VERSION) or (changelog.load() or [{}])[0]
        lines = changelog.notes(entry, I18n.instance().current_language)
        version = entry.get("version", APP_VERSION)
        dlg = WelcomeDialog(self, title=tr("whats_new_title").format(version=version),
                            body="\n\n".join(f"•  {line}" for line in lines), hint=False,
                            go=tr("whats_new_see_all"), dismiss_text=tr("whats_new_ok"))
        dlg.go_to_tutorial.connect(self.open_whats_new)
        dlg.adjustSize()
        geo = self.geometry()
        dlg.move(
            geo.x() + (geo.width() - dlg.width()) // 2,
            geo.y() + (geo.height() - dlg.height()) // 2,
        )
        dlg.exec()

    def _show_welcome(self) -> None:
        dlg = WelcomeDialog(self)
        dlg.go_to_tutorial.connect(lambda: self._navigate_to(_section_index("tutorial")))
        # Center over the main window
        geo = self.geometry()
        dlg.move(
            geo.x() + (geo.width() - dlg.width()) // 2,
            geo.y() + (geo.height() - dlg.height()) // 2,
        )
        dlg.exec()
        # Mark seen regardless of which button was pressed
        self.settings.tutorial_seen = True
        SettingsManager.save(self.settings)

    def _on_queue_changed(self, count: int) -> None:
        self.title_bar.update_queue_badge(count)

    def _show_queue_popup(self, anchor) -> None:
        queue = self._download_section._queue
        active = [j for j in queue if j["status"] in ("pending", "downloading")]
        menu = QMenu(self)
        if not active:
            empty = menu.addAction(tr("menu_no_downloads"))
            empty.setEnabled(False)
        else:
            for job in active:
                status_icon = "⬇" if job["status"] == "downloading" else "○"
                act = menu.addAction(f"{status_icon}  {job['display_name']}")
                act.setEnabled(False)
        pos = anchor.mapToGlobal(anchor.rect().bottomLeft())
        menu.exec(pos)

    def _on_section_busy_changed(self, section_index: int, busy: bool) -> None:
        """Toggle primary button text between the action label and 'Cancel'."""
        self._section_busy[section_index] = busy
        if section_index != self._current_section:
            return
        if not busy:
            self.refresh_pro_chip()     # a job may have used one of today's free runs
        action_label = _section(section_index).get("action_label")
        if action_label:
            self._primary_btn.setText(tr("action_cancel") if busy else action_label)

    def _keybind_handlers(self) -> dict:
        """action id -> callable. The only place handlers are named."""
        from PySide6.QtWidgets import QApplication as _QApp
        from core.keybinds import SECTION_JUMP_TARGETS

        handlers = {
            "primary_action": self._on_primary_action,
            "cancel": self._on_primary_action,
            "paste_url": self._paste_url_from_clipboard,
            "quick_search": self._open_command_palette,
            "go_home": self._go_home,
            "go_tools": self._go_tools,
            "open_settings": lambda: self._navigate_to(_section_index("settings")),
            "open_guide": lambda: self._navigate_to(_section_index("tutorial")),
            "quit": _QApp.quit,
            "pick_color": self._pick_screen_color,
            "pick_color_global": self._pick_screen_color,
            "always_on_top": self._toggle_always_on_top,
            "extract_text": self._extract_screen_text,
            "find_files": self._open_file_finder,
            "zoom_screen": self._open_screen_zoom,
        }
        if HAS_PRO:
            handlers["open_folder_rules"] = lambda: self._navigate_to(_section_index("folder_rules"))
        present = {m["id"] for m in _SECTIONS_META}
        for action_id, section_id in SECTION_JUMP_TARGETS.items():
            if section_id not in present:
                continue
            # sid=section_id binds now; a bare closure would capture the last.
            handlers[action_id] = (
                lambda _=None, sid=section_id: self._navigate_to(_section_index(sid)))
        return handlers

    def _apply_keybinds(self) -> None:
        """(Re)create every shortcut from the current settings.

        Called at startup and again whenever the user edits a binding, so a
        change takes effect immediately without a restart.
        """
        from PySide6.QtGui import QShortcut, QKeySequence
        from core.keybinds import ALL_ACTIONS, resolve

        # Drop the previous set first, or the old sequences keep firing
        # alongside the new ones.
        for old in getattr(self, "_shortcuts", []):
            old.setEnabled(False)
            old.setParent(None)
            old.deleteLater()
        self._shortcuts = []

        resolved = resolve(getattr(self.settings, "keybinds", None))
        handlers = self._keybind_handlers()
        self._resolved_keybinds = resolved

        for action in ALL_ACTIONS:
            sequence = resolved.get(action.id)
            handler = handlers.get(action.id)
            if not sequence or handler is None:
                continue
            if action.global_hotkey:
                continue          # registered with the OS below, not as a QShortcut
            shortcut = QShortcut(QKeySequence(sequence), self)
            shortcut.activated.connect(handler)
            self._shortcuts.append(shortcut)

        # OS-level hotkeys last, so a failure here cannot skip the in-app ones.
        for action in ALL_ACTIONS:
            if not action.global_hotkey:
                continue
            sequence = resolved.get(action.id)
            handler = handlers.get(action.id)
            if not sequence or handler is None:
                continue
            # A False return means another app owns the combination, or we are
            # not on Windows. Deliberately silent: the in-app shortcut still
            # works, so it is not worth a dialog.
            hotkey = self._global_hotkeys.get(action.id)
            if hotkey is None:
                hotkey = GlobalHotkey(self)
                self._global_hotkeys[action.id] = hotkey
            hotkey.register(sequence, handler)

    def _start_index_watcher(self) -> None:
        """Watch indexed drives so new files appear without a rescan."""
        from core import file_index

        try:
            if not file_index.indexed_drives():
                return                  # nothing scanned yet; nothing to watch
            from core.index_watcher import IndexWatcher

            if self._index_watcher is None:
                self._index_watcher = IndexWatcher(self)
            self._index_watcher.start()
        except Exception:
            # Watching is an optimisation; search still works without it.
            self._index_watcher = None

    def _start_rule_runner(self) -> None:
        """Apply folder rules in the background, if the user enabled them."""
        if not HAS_PRO or not getattr(self.settings, "folder_rules_enabled", False):
            return
        try:
            from videl_pro.rule_runner import RuleRunner

            if self._rule_runner is None:
                self._rule_runner = RuleRunner(self.settings, self)
                self._rule_runner.actions_applied.connect(self._on_rules_applied)
            self._rule_runner.start()
        except Exception:
            # Rules are opt-in convenience; never block startup over them.
            self._rule_runner = None

    def _restart_rule_runner(self) -> None:
        """Re-read rules after the user edits them."""
        if self._rule_runner is None:
            self._start_rule_runner()
            return
        try:
            self._rule_runner.restart()
        except Exception:
            pass

    def _on_rules_applied(self, actions) -> None:
        """Say what happened — a rule that moves files silently is alarming."""
        failed = [a for a in actions if a.error]
        self._on_status_message(
            f"Folder rules handled {len(actions) - len(failed)} file(s)"
            + (f", {len(failed)} failed." if failed else "."), bool(failed))

    def _open_file_finder(self) -> None:
        """Spotlight-style search over files on this machine.

        Distinct from Ctrl+K, which searches Videl's own tools. Like the other
        global tools this does NOT raise the main window — it is a standalone
        overlay so it can be used over whatever is already on screen.
        """
        from core import file_search
        from gui.widgets.file_finder import FileFinder

        if not file_search.index_available():
            self.update_status(tr("finder_no_index"), True)
            if SystemTrayIcon.is_available():
                self._tray.notify(tr("finder_no_index"), "", True)
            return

        finder = getattr(self, "_file_finder", None)
        if finder is None:
            finder = FileFinder()
            self._file_finder = finder      # held, or it is garbage-collected
        finder.open_at_cursor()

    def _refresh_tool_install_states(self) -> None:
        """Re-check what is installed after Settings → Storage removed something.

        Each tool page caches its Install / Ready state, and some only check on
        first build — without this they keep offering a model that is gone.
        """
        for section in self._section_widgets:
            for name in ("_refresh_install_state", "_refresh_backend_status",
                         "_refresh_model_status"):
                refresh = getattr(section, name, None)
                if callable(refresh):
                    try:
                        refresh()
                    except Exception:
                        pass

    def _open_screen_zoom(self) -> None:
        """Presenter zoom-and-draw over whatever is on screen (Ctrl+Alt+Z).

        Global and window-agnostic like the other screen tools: it freezes the
        desktop as it is, so Videl is never raised in front of the thing you
        are presenting.
        """
        from gui.widgets.screen_zoom import ScreenZoom

        if self._screen_zoom is not None:
            return                      # one overlay at a time

        overlay = ScreenZoom()
        self._screen_zoom = overlay

        def closed() -> None:
            self._screen_zoom = None
            overlay.deleteLater()

        overlay.closed.connect(closed)
        overlay.start()

    def _extract_screen_text(self) -> None:
        """Drag a region; its text goes to the clipboard.

        Like the colour picker this deliberately does NOT raise the window —
        the whole point is to lift text off something you are already looking
        at.
        """
        from PySide6.QtWidgets import QApplication
        from core import screen_ocr
        from gui.widgets.region_selector import RegionSelector
        from gui.worker import Worker

        if self._region_selector is not None:
            return                      # one overlay at a time
        if not screen_ocr.available():
            self.update_status(tr("ocr_not_installed"), True)
            if SystemTrayIcon.is_available():
                self._tray.notify(tr("ocr_not_installed"), "", True)
            return

        selector = RegionSelector(tr("ocr_drag_hint"))
        self._region_selector = selector

        def finished(text: str) -> None:
            if not text or not text.strip():
                self.update_status(tr("ocr_no_text"), True)
                if not self.isVisible() or self.isMinimized():
                    if SystemTrayIcon.is_available():
                        self._tray.notify(tr("ocr_no_text"), "", True)
                return
            QApplication.clipboard().setText(text)
            summary = text.splitlines()[0][:60] if text.splitlines() else ""
            self.update_status(tr("ocr_copied").format(n=len(text)), False)
            if not self.isVisible() or self.isMinimized():
                if SystemTrayIcon.is_available():
                    self._tray.notify(tr("ocr_copied").format(n=len(text)), summary)

        def failed(_info) -> None:
            self.update_status(tr("ocr_failed"), True)

        def done(rect, image) -> None:
            self._region_selector = None
            # Recognition must NOT run on the GUI thread: measured 1.5 s on the
            # first call (ONNX model load) and ~0.6 s after, which the user
            # feels as the app freezing. A large region is worse.
            self.update_status(tr("ocr_working"), False)
            QApplication.processEvents()
            # Build the engine here, on the GUI thread: constructing RapidOCR's
            # ONNX sessions inside the worker hung the thread forever (no
            # exception, it simply never returned). Cached after the first
            # call, so this is a one-off ~1 s cost and inference still runs off
            # the GUI thread.
            screen_ocr.warm_up()
            worker = Worker(screen_ocr.extract, image)
            self._ocr_worker = worker          # held, or the thread is GC'd
            worker.signals.result.connect(finished)
            worker.signals.error.connect(failed)
            # `finished` always fires, whichever of result/error did — without
            # it a worker that emits neither would leave _ocr_worker set and
            # every later press would return early as "already running".
            worker.signals.finished.connect(
                lambda: setattr(self, "_ocr_worker", None)
            )
            worker.start()

        def cancelled() -> None:
            self._region_selector = None

        selector.selected.connect(done)
        selector.cancelled.connect(cancelled)
        # Let the key release land before the overlay grabs the mouse.
        QTimer.singleShot(60, selector.start)

    def _toggle_always_on_top(self) -> None:
        """Pin or unpin whatever window the user is currently working in.

        Targets the FOREGROUND window, because the hotkey is global and is
        pressed while looking at the window to pin — including Videl itself.

        Videl's own window used to be excluded on the assumption that pinning
        the app from its own hotkey was never meant. It is: keeping Videl above
        a browser while working through a download queue is exactly the case.
        """
        from core.window_tools import (
            foreground_window, is_window, toggle_topmost, window_title,
        )

        hwnd = foreground_window()
        if not hwnd:
            return

        title = window_title(hwnd) or "?"
        state = toggle_topmost(hwnd)
        if state is None:
            self.update_status(tr("pin_failed").format(title=title), True)
            return

        # Remember pinned windows so they can be released on quit — leaving a
        # window stuck on top after Videl exits would be a nasty surprise.
        if state:
            self._pinned_windows.add(hwnd)
        else:
            self._pinned_windows.discard(hwnd)
        # Drop handles whose window has since closed.
        self._pinned_windows = {h for h in self._pinned_windows if is_window(h)}

        key = "tray_pinned_title" if state else "tray_unpinned_title"
        self.update_status(f"{tr(key)}: {title}", False)
        if not self.isVisible() or self.isMinimized():
            if SystemTrayIcon.is_available():
                self._tray.notify(tr(key), title)

    def _pick_screen_color(self) -> None:
        """Open the screen picker, leaving the window exactly as it is.

        Reached from the in-app Ctrl+B and from the global Ctrl+Shift+B. The
        window is deliberately NOT restored: the point of a global hotkey is to
        grab a colour off something you are already looking at, so popping
        Videl to the front first defeats it. The overlay is its own top-level
        window and takes focus by itself, so it works fine over a minimised or
        tray-hidden app; the colour still reaches the wheel and the clipboard.
        """
        # Prepare the destination even while hidden, so the value is waiting on
        # the colour wheel whenever the window is next opened.
        index = _section_index("palette")
        if self._current_section != index:
            self._navigate_to(index)
        # Tab 1 is the colour wheel; setCurrentIndex fires currentChanged,
        # which routes to the section's on_sub_tab_changed.
        if self._section_tab_bar.count() > 1:
            self._section_tab_bar.setCurrentIndex(1)
        self._palette_section.start_screen_pick()

    def _on_color_picked(self, hex_code: str) -> None:
        """Report a screen pick that happened while the window was not visible.

        The status bar carries it when Videl is on screen, but a pick started
        from the global hotkey usually is not — so a tray toast is the only
        feedback the user would get.
        """
        if self.isVisible() and not self.isMinimized():
            return
        if SystemTrayIcon.is_available():
            self._tray.notify(tr("tray_color_picked_title"),
                              tr("tray_color_picked_body").format(hex=hex_code))

    def _on_section_tab_changed(self, tab_index: int) -> None:
        """Sub-tab change within a section — delegate to the current section widget."""
        widget = self._section_widgets[self._current_section]
        if hasattr(widget, "on_sub_tab_changed"):
            widget.on_sub_tab_changed(tab_index)

    # ── Primary action button ─────────────────────────────────────────────────

    def _on_primary_action(self) -> None:
        widget = self._section_widgets[self._current_section]
        if hasattr(widget, "trigger_primary_action"):
            widget.trigger_primary_action()

    # ── Settings ──────────────────────────────────────────────────────────────

    def _on_settings_changed(self, new_settings: UserSettings) -> None:
        self.settings = new_settings
        # Re-bind live so a shortcut change takes effect without a restart.
        # Compare against the RESOLVED map, not the raw setting: the settings
        # page emits the same UserSettings object it was given, so "old vs new
        # keybinds" is one dict compared with itself and never differs.
        from core.keybinds import resolve

        resolved = resolve(getattr(new_settings, "keybinds", None))
        if resolved != getattr(self, "_resolved_keybinds", None):
            self._apply_keybinds()

    # ── T007 / T019: Status bar + tray notifications ──────────────────────────

    def update_status(self, message: str, is_error: bool = False) -> None:
        """Update the status bar. Pass *is_error=True* to colour it red."""
        self._status_message = message
        self._status_bar.showMessage(message)
        if is_error:
            self._status_bar.setStyleSheet("color: #F85149;")
        else:
            self._status_bar.setStyleSheet("")

    def _show_status_context_menu(self, pos) -> None:
        msg = getattr(self, "_status_message", "")
        from core.crash_log import last_crash
        crash = last_crash()
        has_msg = bool(msg) and msg != "Ready"
        if not has_msg and not crash:
            return
        from PySide6.QtWidgets import QApplication
        menu = QMenu(self)
        copy_act = menu.addAction(tr("menu_copy_message")) if has_msg else None
        logs_act = menu.addAction(tr("menu_show_raw_logs")) if crash else None
        action = menu.exec(self._status_bar.mapToGlobal(pos))
        if copy_act is not None and action is copy_act:
            QApplication.clipboard().setText(msg)
        elif logs_act is not None and action is logs_act:
            self._open_crash_log(crash)

    def _open_crash_log(self, crash: dict) -> None:
        """Show the Developer Console crash-log viewer for *crash*."""
        from gui.crash_log_dialog import CrashLogDialog
        CrashLogDialog(crash, self).exec()

    def _open_developer_console(self) -> None:
        """Open the Developer Console — last crash log, or an empty-state notice."""
        from PySide6.QtWidgets import QMessageBox
        from gui.crash_log_dialog import show_crash_log
        if not show_crash_log(self):
            QMessageBox.information(
                self, tr("crashlog_title"), tr("crashlog_empty")
            )

    def _on_status_message(self, message: str, is_error: bool) -> None:
        """Slot connected to every section's status_message signal.

        Updates the status bar, adds completed operations to the notification
        bell, and (when the window is hidden) fires a tray balloon.
        """
        self.update_status(message, is_error)

        if self._is_final_status(message, is_error):
            file_path = None
            crash = None
            if not is_error:
                sender = self.sender()
                file_path = getattr(sender, "_last_result_path", None)
            else:
                # Attach the crash log only if one was recorded for *this*
                # failure — a fresh crash lands microseconds before the error
                # signal. Anything older is stale (e.g. a plain validation
                # error after an earlier subprocess crash) and must not link.
                from datetime import datetime, timedelta
                from core.crash_log import last_crash
                recent = last_crash()
                if recent and recent.get("time") and \
                        datetime.now() - recent["time"] < timedelta(seconds=15):
                    crash = recent
            self._notifications.append(
                {"text": message, "is_error": is_error, "file_path": file_path, "crash": crash}
            )
            self.title_bar.update_bell_badge(len(self._notifications))

        # T019: notify via tray only when the window is not visible.
        if not self.isVisible() and self._is_final_status(message, is_error):
            title = tr("tray_error_title") if is_error else tr("tray_running_title")
            self._tray.notify(title, message, is_error)

    def _show_notifications(self, anchor) -> None:
        """Show the notification history popup anchored below *anchor*."""
        menu = QMenu(self)
        if not self._notifications:
            empty = menu.addAction(tr("menu_no_notifications"))
            empty.setEnabled(False)
        else:
            for n in reversed(self._notifications[-15:]):
                icon = "✕" if n["is_error"] else "✔"
                act = menu.addAction(f"{icon}  {n['text']}")
                fp = n.get("file_path")
                crash = n.get("crash")
                if crash:
                    act.triggered.connect(
                        lambda _checked, cr=crash: self._open_crash_log(cr)
                    )
                elif fp and os.path.exists(fp):
                    act.triggered.connect(lambda _checked, p=fp: self._open_containing_folder(p))
                elif fp:
                    # File gone — try opening the parent directory
                    parent_dir = os.path.dirname(fp)
                    if os.path.isdir(parent_dir):
                        act.triggered.connect(lambda _checked, d=parent_dir: self._open_containing_folder(d))
                    else:
                        act.setEnabled(False)
                else:
                    act.setEnabled(False)
            menu.addSeparator()
            clear_act = menu.addAction(tr("menu_clear_all"))
            clear_act.triggered.connect(self._clear_notifications)
        pos = anchor.mapToGlobal(anchor.rect().bottomLeft())
        menu.exec(pos)

    @staticmethod
    def _open_containing_folder(file_path: str) -> None:
        """Open the OS file explorer with *file_path* selected."""
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl
        import subprocess
        import sys

        if os.path.isdir(file_path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(file_path))
            return

        if sys.platform == "win32":
            subprocess.Popen(["explorer", "/select,", os.path.normpath(file_path)])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", file_path])
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(file_path)))

    def _clear_notifications(self) -> None:
        self._notifications.clear()
        self.title_bar.update_bell_badge(0)

    @staticmethod
    def _is_final_status(message: str, is_error: bool) -> bool:
        """Return True when *message* signals a completed (not in-progress) state."""
        if is_error:
            return True
        lowered = message.lower()
        return (
            message.startswith("Done →")
            or "complete" in lowered
            or "cancelled" in lowered
            or "failed" in lowered
            or "playlist complete" in lowered
        )

    def _paste_url_from_clipboard(self) -> None:
        """Ctrl+V outside a text field: a screenshot on a page that takes one
        (the bug reporter), otherwise a URL for the download section."""
        page = self._content_stack.currentWidget()
        if hasattr(page, "paste_screenshot"):
            page.paste_screenshot()
            return
        from PySide6.QtWidgets import QApplication
        text = QApplication.clipboard().text().strip()
        if text and (text.startswith("http://") or text.startswith("https://")):
            self._navigate_to(0)
            self._download_section.paste_url(text)

    def _on_extension_url(self, chosen: str, page: str, src: str, title: str) -> None:
        """Handle a URL pushed from the browser extension.

        Brings the window to front, navigates to the Downloader tab, populates
        the URL field. Tries page URL first (covers all yt-dlp extractors);
        a real direct media `src` is kept as fallback in the status hint.
        """
        was_hidden = not self.isVisible()
        if was_hidden:
            self.show()
            self._tray.hide()
        self.setWindowState(
            (self.windowState() & ~Qt.WindowState.WindowMinimized) | Qt.WindowState.WindowActive
        )
        self._navigate_to(_section_index("download"))
        self._download_section.paste_url(chosen)
        if src and src != chosen:
            self.update_status(tr("ext_url_received_with_src"))
        else:
            self.update_status(tr("ext_url_received"))
        self._force_foreground()

    def _force_foreground(self) -> None:
        """Force the window to the foreground.

        Windows blocks SetForegroundWindow from background processes
        (foreground-lock). Workaround: briefly toggle WindowStaysOnTopHint
        which the OS treats as legitimate. Falls back to plain raise on
        non-Windows platforms.
        """
        import sys as _sys
        self.show()
        self.raise_()
        self.activateWindow()
        if _sys.platform != "win32":
            return
        # Toggle topmost: forces Z-order to top regardless of foreground lock.
        try:
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
            self.show()
            self.raise_()
            self.activateWindow()
        finally:
            QTimer.singleShot(150, lambda: (
                self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, False),
                self.show(),
                self.raise_(),
                self.activateWindow(),
            ))
        # Belt-and-braces: also use Win32 to flash + bring to top.
        try:
            import ctypes
            from ctypes import wintypes
            hwnd = int(self.winId())
            user32 = ctypes.windll.user32
            HWND_TOPMOST = -1
            HWND_NOTOPMOST = -2
            SWP_NOMOVE = 0x0002
            SWP_NOSIZE = 0x0001
            SWP_SHOWWINDOW = 0x0040
            user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                                SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
            user32.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0,
                                SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
            user32.SetForegroundWindow(hwnd)
        except Exception:
            pass

    # ── T018 / T020: Tray helpers ─────────────────────────────────────────────

    def _restore_from_tray(self) -> None:
        """Show and raise the main window, then hide the tray icon."""
        self.show()
        self.raise_()
        self.activateWindow()
        self._tray.hide()

    def _quit_from_tray(self) -> None:
        """Terminate the application from the tray context menu."""
        self._tray.hide()
        from PySide6.QtWidgets import QApplication
        QApplication.quit()

    # ── T017: Drag-and-drop ───────────────────────────────────────────────────

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls() and any(
            url.isLocalFile() for url in event.mimeData().urls()
        ):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:
        urls = event.mimeData().urls()
        paths = [url.toLocalFile() for url in urls if url.isLocalFile()]
        paths = [p for p in paths if os.path.isfile(p)]

        if not paths:
            self.update_status(tr("status_drop_failed"), True)
            event.ignore()
            return

        # On Home or the Tools page, suggest the tools that can take the files
        # (like the web app). Inside a tool, the drop goes to that tool, which
        # checks the file type itself; no cross-tool rerouting by extension.
        if self._content_stack.currentWidget() in (self._home_page, self._tools_page):
            self._go_home()
            self._home_page.show_suggestions(paths)
            event.acceptProposedAction()
            return

        widget = self._section_widgets[self._current_section]
        if not self._load_into(widget, paths):
            self.update_status(tr("status_drop_no_section"), True)
            event.ignore()
            return

        # Some sections (e.g. Convert) have their own internal single/batch
        # sub-tabs and switch their own view in populate_file(s); keep the
        # OUTER section tab bar in sync if the widget exposes which sub-tab
        # it landed on.
        sub_tab = getattr(widget, "_current_sub_tab", None)
        if sub_tab is not None and 0 <= sub_tab < self._section_tab_bar.count():
            self._section_tab_bar.blockSignals(True)
            self._section_tab_bar.setCurrentIndex(sub_tab)
            self._section_tab_bar.blockSignals(False)

        event.acceptProposedAction()

        event.acceptProposedAction()
        self.update_status(
            tr("status_loaded").format(count=len(paths)), False
        )

    @staticmethod
    def _load_into(widget, paths: list) -> bool:
        """Give files to a tool section through its populate_* method. False if it takes none."""
        if len(paths) > 1 and hasattr(widget, "populate_batch_files"):
            widget.populate_batch_files(paths)
        elif hasattr(widget, "populate_files"):
            widget.populate_files(paths)
        elif hasattr(widget, "populate_file"):
            widget.populate_file(paths[0])
        else:
            return False
        return True

    def showEvent(self, event) -> None:
        super().showEvent(event)
        # Every show, since Qt may create a new native window (e.g. back from the tray).
        _round_window_corners(self)

    # ── Close event ───────────────────────────────────────────────────────────

    def closeEvent(self, event) -> None:
        """T020: Respect quit_on_close setting.

        quit_on_close=True  → terminate the process immediately.
        quit_on_close=False → hide the window and show the system tray icon so
                              the app continues running in the background.
        """
        SettingsManager.save(self.settings)
        if self.settings.quit_on_close:
            try:
                self._extension_bridge.stop()
            except Exception:
                pass
            # Release the OS hotkey, or Windows keeps the combination reserved
            # for a dead process and no other app can use it. Only on a real
            # quit — with quit_on_close=False the app lives on in the tray,
            # which is exactly when a global hotkey is most useful.
            if self._index_watcher is not None:
                try:
                    self._index_watcher.stop()
                except Exception:
                    pass
            if getattr(self, "_rule_runner", None) is not None:
                try:
                    self._rule_runner.stop()
                except Exception:
                    pass
            for hotkey in self._global_hotkeys.values():
                try:
                    hotkey.unregister()
                except Exception:
                    pass
            # Un-pin anything we pinned; a window left permanently on top
            # after Videl exits has no obvious way back.
            try:
                from core.window_tools import set_topmost
                for hwnd in self._pinned_windows:
                    set_topmost(hwnd, False)
            except Exception:
                pass
            self._tray.hide()
            event.accept()
            # setQuitOnLastWindowClosed is False (tray support), so we must
            # call quit() explicitly; otherwise the event loop keeps running.
            from PySide6.QtWidgets import QApplication
            QApplication.quit()
        else:
            event.ignore()
            self.hide()
            if SystemTrayIcon.is_available():
                self._tray.show()
                self._tray.notify(
                    tr("tray_running_title"),
                    tr("tray_running_body"),
                )
