"""Home Dashboard and Tools Grid pages — Phase 3 UX overhaul.

Notable Phase-3 additions:
- Files dropped on Home (the banner or anywhere on the page) show a panel with a
  button for every tool that takes them (``DropSuggestions``, matching in
  ``core.drop_suggest``), like the web app; a click opens that tool with the files.
- The old Quick Access duplicate row is replaced by a Recent strip backed by
  ``core.recent_jobs``.
- ToolCard renders an IconTile (rounded square tinted with the tool's accent)
  and gains a hover-lift drop shadow.
- ToolsPage adds a category filter chip row.
"""
from __future__ import annotations

import os
from typing import Callable

from core.i18n import tr
from core.paths import resource_path
from core import recent_jobs
from core.drop_suggest import suggest_tools

from PySide6.QtCore import Qt, QPoint, QRectF, QSize, Signal
from PySide6.QtGui import (
    QColor, QIcon, QLinearGradient, QRadialGradient,
    QPainter, QPainterPath, QPen, QBrush, QPixmap, QFont,
    QDragEnterEvent, QDropEvent,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QWidget, QFrame, QLabel, QPushButton,
    QVBoxLayout, QHBoxLayout, QGridLayout, QScrollArea,
    QSizePolicy, QGraphicsDropShadowEffect,
)

# resource_path → sys._MEIPASS in frozen builds; __file__ arithmetic is unreliable
# there and made every tool-card icon vanish on the Linux AppImage.
_ICONS_DIR = resource_path("assets", "icons")
_APP_LOGO  = resource_path("assets", "videl_logo.png")

_TOOL_COLOR: dict[str, str] = {
    "download":  "#3B82F6",
    "convert":   "#22D3EE",
    "compress":  "#22C55E",
    "merge":     "#A855F7",
    "collage":   "#E879F9",
    "trim":      "#F97316",
    "mux":       "#EC4899",
    "gif":       "#FACC15",
    "spatial":   "#FB923C",
    "document":  "#38BDF8",
    "scrub":     "#7C3AED",
    "chunk":     "#06B6D4",
    "watermark":     "#0E7490",
    "frame_grabber": "#8B5CF6",
    "palette":       "#F43F5E",
    "bg_eraser":        "#10B981",
    "vocal_isolator":   "#A855F7",
    "upscaler":         "#0EA5E9",
    "video_upscaler":   "#6366F1",
    "pdf_toolkit":      "#EF4444",
    "jumpcut":          "#F59E0B",
    "subtitles":        "#14B8A6",
    "transcript":       "#0891B2",
    "image_editor":     "#D946EF",
    "photo_restore":    "#FB7185",
    "qr":               "#2563EB",
    "history":          "#6B7280",
}

# Category for filter chips. Keep keys aligned with locale `filter_*` strings.
_TOOL_CATEGORY: dict[str, str] = {
    "download": "video",
    "convert": "video",
    "compress": "video",
    "merge": "video",
    "collage": "image",
    "trim": "video",
    "mux": "audio",
    "gif": "video",
    "spatial": "video",
    "document": "document",
    "scrub": "video",
    "chunk": "video",
    "watermark": "video",
    "frame_grabber": "image",
    "palette": "image",
    "bg_eraser": "image",
    "vocal_isolator": "audio",
    "upscaler": "image",
    "video_upscaler": "video",
    "pdf_toolkit": "document",
    "jumpcut": "video",
    "subtitles": "video",
    "transcript": "audio",
    "image_editor": "image",
    "photo_restore": "image",
    "pixel_art": "image",
    "qr": "image",
}

# Order of the tool cards (the first 7 also appear on Home). Everything else
# about a tool comes from gui.app._SECTIONS_META -- icon and section index --
# and from the locale keys tool_<id>_name / tool_<id>_desc. Keeping a second
# copy of the icon and index here is what let cards drift onto the wrong tool.
_TOOL_ORDER: list[str] = [
    "download", "convert", "compress", "merge", "trim", "mux", "gif",
    "spatial", "document", "scrub", "chunk", "watermark", "frame_grabber",
    "palette", "collage", "bg_eraser", "vocal_isolator", "upscaler", "video_upscaler",
    "pdf_toolkit", "jumpcut", "subtitles", "transcript", "image_editor",
    "photo_restore", "pixel_art", "qr", "folder_rules", "history",
]


def _meta_for_tool(tool_id: str) -> tuple[str, str, str, str, int] | None:
    """(id, icon, name_key, desc_key, section index), or None if no such section."""
    from gui.app import _SECTIONS_META  # lazy: gui.app imports this module

    for i, meta in enumerate(_SECTIONS_META):
        if meta["id"] == tool_id:
            return (tool_id, meta["icon"], f"tool_{tool_id}_name",
                    f"tool_{tool_id}_desc", i)
    return None


def _resolved_tools(tool_ids: list[str]) -> list[tuple[str, str, str, str, int]]:
    """Tool cards with labels in the current language."""
    out = []
    for tool_id in tool_ids:
        meta = _meta_for_tool(tool_id)
        if meta is not None:
            _tid, icon, name_key, desc_key, idx = meta
            out.append((tool_id, icon, tr(name_key), tr(desc_key), idx))
    return out


def _all_tools() -> list[tuple[str, str, str, str, int]]:
    return _resolved_tools(_TOOL_ORDER)


def _home_tools() -> list[tuple[str, str, str, str, int]]:
    return _resolved_tools(_TOOL_ORDER[:7])


# ── Icon loader ───────────────────────────────────────────────────────────────

def _load_icon(filename: str, size: int = 32, color: str = "#8B949E") -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    path = os.path.join(_ICONS_DIR, filename)
    if not os.path.exists(path):
        return pixmap
    try:
        with open(path, "rb") as fh:
            svg_text = fh.read().decode("utf-8", errors="replace")
        svg_text = svg_text.replace("currentColor", color)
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


# ── Icon tile (tinted accent square behind icon) ──────────────────────────────

class IconTile(QWidget):
    """Rounded square tinted with the tool accent (~14% alpha) hosting the icon.

    Replaces the previous flat icon-only treatment so the tool color reads at
    a glance, without changing the global card background.
    """

    def __init__(
        self,
        icon_file: str,
        accent_hex: str,
        tile_size: int = 48,
        icon_size: int = 26,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._tile = tile_size
        self._icon_size = icon_size
        self._accent = QColor(accent_hex)
        self._pixmap = _load_icon(icon_file, icon_size, accent_hex)
        self.setFixedSize(tile_size, tile_size)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        bg = QColor(self._accent)
        bg.setAlpha(36)  # ~14%
        p.setBrush(QBrush(bg))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(0, 0, self._tile, self._tile, 12, 12)
        if not self._pixmap.isNull():
            ix = (self._tile - self._pixmap.width()) // 2
            iy = (self._tile - self._pixmap.height()) // 2
            p.drawPixmap(ix, iy, self._pixmap)
        p.end()


# ── Clickable base with hover-lift drop shadow ────────────────────────────────

class _ClickableFrame(QFrame):
    def __init__(self, callback: Callable[[], None], parent=None) -> None:
        super().__init__(parent)
        self._cb = callback
        # Hover-lift effect — disabled until enterEvent fires so idle cards
        # don't all carry shadow children (cheaper on long grids).
        self._shadow = QGraphicsDropShadowEffect(self)
        self._shadow.setBlurRadius(0)
        self._shadow.setOffset(0, 0)
        self._shadow.setColor(QColor(0, 0, 0, 0))
        self.setGraphicsEffect(self._shadow)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._cb()
        super().mousePressEvent(event)

    def enterEvent(self, event) -> None:  # type: ignore[override]
        self._shadow.setBlurRadius(24)
        self._shadow.setOffset(0, 6)
        self._shadow.setColor(QColor(59, 130, 246, 110))
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        self._shadow.setBlurRadius(0)
        self._shadow.setOffset(0, 0)
        self._shadow.setColor(QColor(0, 0, 0, 0))
        super().leaveEvent(event)


# ── Gradient title label ──────────────────────────────────────────────────────

class _GradientTitleLabel(QWidget):
    """Renders title text with a left→right gradient fill."""

    def __init__(self, text: str, parent=None) -> None:
        super().__init__(parent)
        self._text = text
        font = QFont()
        font.setPointSize(20)
        font.setBold(True)
        self._font = font
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(36)

    def set_text(self, text: str) -> None:
        self._text = text
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        painter.setFont(self._font)

        grad = QLinearGradient(0, 0, self.width(), 0)
        grad.setColorAt(0.0, QColor("#E5E7EB"))
        grad.setColorAt(1.0, QColor("#9CA3AF"))

        painter.setPen(QPen(QBrush(grad), 0))
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self._text)
        painter.end()


# ── Hero Banner with drop-zone ───────────────────────────────────────────────

class HeroBanner(QFrame):
    """Painted welcome banner that doubles as a drop target.

    Emits ``files_dropped(paths)``; HomePage then suggests the tools for them.
    """

    files_dropped = Signal(list)

    _LOGO_W = 200
    _LOGO_H = 150

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("HeroBanner")
        self.setMinimumHeight(170)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setAcceptDrops(True)
        self._drag_active = False

        raw = QPixmap(_APP_LOGO)
        self._logo_px = (
            raw.scaled(
                self._LOGO_W, self._LOGO_H,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            if not raw.isNull() else QPixmap()
        )

        outer = QHBoxLayout(self)
        outer.setContentsMargins(44, 28, self._LOGO_W + 32, 28)
        outer.setSpacing(0)

        left = QVBoxLayout()
        left.setSpacing(8)

        self._title_lbl = _GradientTitleLabel(tr("welcome_title"))
        self._sub_lbl = QLabel(tr("hero_subtitle"))
        self._sub_lbl.setObjectName("HeroSubtitle")
        self._drop_hint = QLabel(tr("hero_drop_hint"))
        self._drop_hint.setObjectName("HeroDropHint")

        left.addWidget(self._title_lbl)
        left.addWidget(self._sub_lbl)
        left.addSpacing(4)
        left.addWidget(self._drop_hint)
        left.addStretch()

        outer.addLayout(left)

    # ── Drag & drop ────────────────────────────────────────────────────────
    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # type: ignore[override]
        if event.mimeData().hasUrls():
            self._drag_active = True
            self.update()
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event) -> None:  # type: ignore[override]
        self._drag_active = False
        self.update()
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:  # type: ignore[override]
        self._drag_active = False
        self.update()
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        paths = [p for p in paths if os.path.isfile(p)]
        if not paths:
            return
        self.files_dropped.emit(paths)
        event.acceptProposedAction()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.width(), self.height()

        base = QLinearGradient(0, 0, w, h)
        base.setColorAt(0.00, QColor("#0D1530"))
        base.setColorAt(0.40, QColor("#0A1020"))
        base.setColorAt(1.00, QColor("#060C1A"))
        painter.setBrush(QBrush(base))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(0, 0, w, h, 16, 16)

        glow_cx = w * 0.75
        glow_cy = h * 0.40
        glow_r  = max(w, h) * 0.70
        glow = QRadialGradient(glow_cx, glow_cy, glow_r)
        glow.setColorAt(0.00, QColor(59, 130, 246, 80))
        glow.setColorAt(0.30, QColor(37,  99, 235, 40))
        glow.setColorAt(1.00, QColor(0,   0,   0,  0))
        painter.setBrush(QBrush(glow))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRect(0, 0, w, h)

        wave = QPainterPath()
        wave.moveTo(0, h * 0.65)
        wave.cubicTo(
            w * 0.28, h * 0.50,
            w * 0.58, h * 0.75,
            w,        h * 0.60,
        )
        pen = QPen(QColor(59, 130, 246, 35), 2.5)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(wave)

        logo_cx = w - self._LOGO_W // 2 - 20
        logo_cy = h // 2
        halo = QRadialGradient(logo_cx, logo_cy, 130)
        halo.setColorAt(0.00, QColor(96, 165, 250, 55))
        halo.setColorAt(1.00, QColor(0,   0,   0,  0))
        painter.setBrush(QBrush(halo))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(int(logo_cx - 130), int(logo_cy - 130), 260, 260)

        # Border — emphasised when a drag is hovering over the banner.
        if self._drag_active:
            border_pen = QPen(QColor(96, 165, 250, 220), 2)
        else:
            border_pen = QPen(QColor(30, 58, 138, 120), 1)
        painter.setPen(border_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(0, 0, w - 1, h - 1, 16, 16)

        painter.end()

        if not self._logo_px.isNull():
            lx = w - self._logo_px.width() - 20
            ly = (h - self._logo_px.height()) // 2
            p2 = QPainter(self)
            p2.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p2.drawPixmap(lx, ly, self._logo_px)
            p2.end()


# ── Tool cards ────────────────────────────────────────────────────────────────

class ToolCard(_ClickableFrame):
    def __init__(
        self,
        tool_id: str,
        icon_file: str,
        title: str,
        desc: str,
        section_idx: int,
        navigate_cb: Callable[[int], None],
        parent=None,
    ) -> None:
        # Wrap nav so opening a tool also records into recents.
        def _navigate() -> None:
            recent_jobs.record_open(tool_id, section_idx)
            navigate_cb(section_idx)

        super().__init__(_navigate, parent)
        self.setObjectName("ToolCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        color = _TOOL_COLOR.get(tool_id, "#6B7280")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        layout.addWidget(IconTile(icon_file, color, tile_size=48, icon_size=26))

        self._title_lbl = QLabel(title)
        self._title_lbl.setObjectName("ToolCardTitle")
        layout.addWidget(self._title_lbl)

        self._desc_lbl = QLabel(desc)
        self._desc_lbl.setObjectName("ToolCardDesc")
        self._desc_lbl.setWordWrap(True)
        layout.addWidget(self._desc_lbl)
        layout.addStretch()

    def update_text(self, title: str, desc: str) -> None:
        self._title_lbl.setText(title)
        self._desc_lbl.setText(desc)


class MoreToolsCard(_ClickableFrame):
    """The 8th card — 'More Tools' — opens the Tools page."""

    def update_text(self) -> None:
        self._title_lbl.setText(tr("home_more_tools"))
        self._desc_lbl.setText(tr("home_more_tools_desc"))

    def __init__(self, show_tools_cb: Callable[[], None], parent=None) -> None:
        super().__init__(show_tools_cb, parent)
        self.setObjectName("MoreToolsCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(10)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        icon_lbl = QLabel()
        icon_lbl.setFixedSize(40, 40)
        icon_lbl.setPixmap(_load_icon("dashboard.svg", 40, "#6B7280"))
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(icon_lbl, alignment=Qt.AlignmentFlag.AlignCenter)

        self._title_lbl = QLabel(tr("home_more_tools"))
        self._title_lbl.setObjectName("ToolCardTitle")
        self._title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._title_lbl)

        self._desc_lbl = QLabel(tr("home_more_tools_desc"))
        self._desc_lbl.setObjectName("ToolCardDesc")
        self._desc_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._desc_lbl.setWordWrap(True)
        layout.addWidget(self._desc_lbl)
        layout.addStretch()


# ── Recent strip card ────────────────────────────────────────────────────────

class RecentJobCard(_ClickableFrame):
    """Compact card used in the home Recent strip."""

    def __init__(
        self,
        tool_id: str,
        icon_file: str,
        title: str,
        section_idx: int,
        navigate_cb: Callable[[int], None],
        parent=None,
    ) -> None:
        super().__init__(lambda: navigate_cb(section_idx), parent)
        self.setObjectName("RecentJobCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        color = _TOOL_COLOR.get(tool_id, "#6B7280")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 10, 14, 10)
        layout.setSpacing(10)

        layout.addWidget(IconTile(icon_file, color, tile_size=34, icon_size=18))

        self._title_lbl = QLabel(title)
        self._title_lbl.setObjectName("RecentJobTitle")
        layout.addWidget(self._title_lbl)
        layout.addStretch()


# ── Filter chips ──────────────────────────────────────────────────────────────

class FilterChipBar(QWidget):
    """Pill buttons for filtering the Tools grid by category.

    Emits ``filter_changed(category_id)`` where ``category_id`` is one of
    ``all|video|audio|image|document``.
    """

    filter_changed = Signal(str)

    _CATEGORIES: list[tuple[str, str]] = [
        ("all", "filter_all"),
        ("video", "filter_video"),
        ("audio", "filter_audio"),
        ("image", "filter_image"),
        ("document", "filter_document"),
    ]

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._active = "all"
        self._buttons: list[tuple[str, QPushButton]] = []

        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)

        for cat_id, key in self._CATEGORIES:
            btn = QPushButton(tr(key))
            btn.setObjectName("FilterChipActive" if cat_id == self._active else "FilterChip")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setCheckable(True)
            btn.setChecked(cat_id == self._active)
            btn.clicked.connect(lambda _checked=False, c=cat_id: self._select(c))
            self._buttons.append((cat_id, btn))
            row.addWidget(btn)
        row.addStretch()

    def _select(self, cat_id: str) -> None:
        if cat_id == self._active:
            # Re-affirm checked state since QPushButton toggles on click.
            for c, b in self._buttons:
                b.setChecked(c == self._active)
            return
        self._active = cat_id
        for c, b in self._buttons:
            b.setChecked(c == cat_id)
            b.setObjectName("FilterChipActive" if c == cat_id else "FilterChip")
            # Force re-style after objectName change.
            b.style().unpolish(b)
            b.style().polish(b)
        self.filter_changed.emit(cat_id)

    def retranslate_ui(self) -> None:
        for (cat_id, key), (_c, btn) in zip(self._CATEGORIES, self._buttons):
            btn.setText(tr(key))


# ── Grid builder ──────────────────────────────────────────────────────────────

def _build_tools_grid(
    tools: list[tuple[str, str, str, str, int]],
    navigate_cb: Callable[[int], None],
    cols: int = 4,
    more_tools_cb: Callable[[], None] | None = None,
) -> QWidget:
    grid_widget = QWidget()
    grid = QGridLayout(grid_widget)
    grid.setSpacing(16)
    grid.setContentsMargins(0, 0, 0, 0)

    for i, (tool_id, icon_file, title, desc, idx) in enumerate(tools):
        card = ToolCard(tool_id, icon_file, title, desc, idx, navigate_cb)
        grid.addWidget(card, i // cols, i % cols)

    if more_tools_cb is not None:
        i = len(tools)
        grid.addWidget(MoreToolsCard(more_tools_cb), i // cols, i % cols)

    return grid_widget


# ── Drop suggestions (Home) ──────────────────────────────────────────────────

class DropSuggestions(QFrame):
    """The files just dropped on Home, and a button for every tool that takes them."""

    open_with = Signal(str, int, list)   # tool id, section index, paths

    _COLS = 4

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("DropSuggest")
        self.setVisible(False)
        self._paths: list[str] = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 18)
        lay.setSpacing(10)
        head = QHBoxLayout()
        self._file_lbl = QLabel()
        self._file_lbl.setObjectName("DropSuggestFile")
        self._clear_btn = QPushButton(tr("drop_suggest_clear"))
        self._clear_btn.setObjectName("FilterChip")
        self._clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._clear_btn.clicked.connect(self.clear)
        head.addWidget(self._file_lbl, 1)
        head.addWidget(self._clear_btn)
        lay.addLayout(head)
        self._q_lbl = QLabel()
        self._q_lbl.setObjectName("DropSuggestQ")
        self._q_lbl.setWordWrap(True)
        lay.addWidget(self._q_lbl)
        self._grid = QGridLayout()
        self._grid.setHorizontalSpacing(8)
        self._grid.setVerticalSpacing(8)
        lay.addLayout(self._grid)

    def show_for(self, paths: list[str]) -> None:
        self._paths = list(paths)
        self._render()
        self.setVisible(True)

    def clear(self) -> None:
        self._paths = []
        self.setVisible(False)

    def retranslate(self) -> None:
        self._clear_btn.setText(tr("drop_suggest_clear"))
        if self._paths:
            self._render()

    def _render(self) -> None:
        while self._grid.count():
            w = self._grid.takeAt(0).widget()
            if w is not None:
                w.setParent(None)   # now, not at the next event loop: stale buttons stayed clickable
                w.deleteLater()
        many = len(self._paths) > 1
        self._file_lbl.setText(tr("drop_suggest_files").format(count=len(self._paths)) if many
                               else os.path.basename(self._paths[0]))
        tools = [m for m in (_meta_for_tool(t) for t in suggest_tools(self._paths)) if m]
        if not tools:
            self._q_lbl.setText(tr("drop_suggest_none_many" if many else "drop_suggest_none"))
            return
        self._q_lbl.setText(tr("drop_suggest_question_many" if many else "drop_suggest_question"))
        for i, (tool_id, icon, name_key, _desc, idx) in enumerate(tools):
            btn = QPushButton(tr(name_key))
            btn.setObjectName("DropSuggestBtn")
            btn.setIcon(QIcon(_load_icon(icon, 18, _TOOL_COLOR.get(tool_id, "#3B82F6"))))
            btn.setIconSize(QSize(18, 18))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, t=tool_id, j=idx: self._open(t, j))
            self._grid.addWidget(btn, i // self._COLS, i % self._COLS)

    def _open(self, tool_id: str, idx: int) -> None:
        paths = self._paths
        self.clear()
        self.open_with.emit(tool_id, idx, paths)


# ── Pages ─────────────────────────────────────────────────────────────────────

class HomePage(QScrollArea):
    """Landing screen: hero (drop target) + drop suggestions + Recent strip + 7-tool grid."""

    open_with = Signal(str, int, list)   # tool id, section index, paths

    def __init__(
        self,
        navigate_cb: Callable[[int], None],
        show_tools_cb: Callable[[], None],
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self._navigate_cb = navigate_cb
        self._show_tools_cb = show_tools_cb

        content = QWidget()
        self._root = QVBoxLayout(content)
        self._root.setContentsMargins(32, 32, 32, 32)
        self._root.setSpacing(24)

        # Hero
        self._hero = HeroBanner()
        self._hero.files_dropped.connect(self.show_suggestions)
        self._root.addWidget(self._hero)

        # What to do with dropped files (hidden until something is dropped)
        self._suggest = DropSuggestions()
        self._suggest.open_with.connect(self.open_with)
        self._root.addWidget(self._suggest)

        # Recent strip header
        recent_hdr = QHBoxLayout()
        self._recent_lbl = QLabel(tr("recent_jobs_title"))
        self._recent_lbl.setObjectName("SectionLabel")
        recent_hdr.addWidget(self._recent_lbl)
        recent_hdr.addStretch()
        self._root.addLayout(recent_hdr)

        # Recent strip body — populated/refreshed in _populate_recent.
        self._recent_row = QHBoxLayout()
        self._recent_row.setSpacing(12)
        self._recent_empty_lbl = QLabel(tr("recent_jobs_empty"))
        self._recent_empty_lbl.setObjectName("RecentEmptyLabel")
        self._recent_empty_lbl.setWordWrap(True)
        self._recent_cards: list[RecentJobCard] = []
        self._populate_recent()
        self._root.addLayout(self._recent_row)

        # Tools section header
        self._tools_lbl = QLabel(tr("home_tools_section"))
        self._tools_lbl.setObjectName("SectionLabel")
        self._root.addWidget(self._tools_lbl)

        # Tool cards grid
        self._tool_cards: list[ToolCard] = []
        self._more_tools_card: MoreToolsCard | None = None
        grid_w = self._build_grid(cols=4)
        self._root.addWidget(grid_w)
        self._root.addStretch()

        self.setWidget(content)

    def _clear_recent_row(self) -> None:
        while self._recent_row.count():
            item = self._recent_row.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
        self._recent_cards.clear()

    def _populate_recent(self) -> None:
        self._clear_recent_row()
        recents = recent_jobs.list_recent(limit=5)
        if not recents:
            self._recent_row.addWidget(self._recent_empty_lbl)
            return
        for tool_id, idx in recents:
            meta = _meta_for_tool(tool_id)
            if meta is None:
                continue
            _tid, icon_file, name_key, _desc_key, _idx = meta
            card = RecentJobCard(
                tool_id, icon_file, tr(name_key), idx, self._navigate_cb,
            )
            self._recent_cards.append(card)
            self._recent_row.addWidget(card)
        self._recent_row.addStretch()

    def show_suggestions(self, paths: list[str]) -> None:
        """Files dropped on Home: list the tools that can take them."""
        self._suggest.show_for(paths)
        self.ensureWidgetVisible(self._suggest)

    def refresh_recent(self) -> None:
        """Public hook so MainWindow can refresh the strip after navigation."""
        self._populate_recent()

    def _build_grid(self, cols: int = 4) -> QWidget:
        grid_widget = QWidget()
        grid = QGridLayout(grid_widget)
        grid.setSpacing(16)
        grid.setContentsMargins(0, 0, 0, 0)

        self._tool_cards.clear()
        for i, (tool_id, icon_file, title, desc, idx) in enumerate(_home_tools()):
            card = ToolCard(tool_id, icon_file, title, desc, idx, self._navigate_cb)
            self._tool_cards.append(card)
            grid.addWidget(card, i // cols, i % cols)

        i = len(self._tool_cards)
        self._more_tools_card = MoreToolsCard(self._show_tools_cb)
        grid.addWidget(self._more_tools_card, i // cols, i % cols)
        return grid_widget

    def retranslate_ui(self) -> None:
        self._hero._title_lbl.set_text(tr("welcome_title"))
        self._hero._sub_lbl.setText(tr("hero_subtitle"))
        self._hero._drop_hint.setText(tr("hero_drop_hint"))
        self._suggest.retranslate()
        self._recent_lbl.setText(tr("recent_jobs_title"))
        self._recent_empty_lbl.setText(tr("recent_jobs_empty"))
        self._tools_lbl.setText(tr("home_tools_section"))
        if self._more_tools_card:
            self._more_tools_card.update_text()
        for card, (_, _, title, desc, _idx) in zip(self._tool_cards, _home_tools()):
            card.update_text(title, desc)
        # Re-render recent labels (titles are tool names from i18n).
        self._populate_recent()


class ToolsPage(QScrollArea):
    """Full tools grid page — all tools, with category filter chips."""

    def __init__(self, navigate_cb: Callable[[int], None], parent=None) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self._navigate_cb = navigate_cb
        self._active_filter = "all"

        content = QWidget()
        root = QVBoxLayout(content)
        root.setContentsMargins(32, 32, 32, 32)
        root.setSpacing(16)

        self._header = QLabel(tr("nav_tools"))
        self._header.setObjectName("PageHeader")
        root.addWidget(self._header)

        self._sub = QLabel(tr("tools_page_subtitle"))
        self._sub.setObjectName("TextSecondary")
        root.addWidget(self._sub)

        # Filter chips
        self._chip_bar = FilterChipBar()
        self._chip_bar.filter_changed.connect(self._on_filter_changed)
        root.addWidget(self._chip_bar)

        self._tool_cards: list[tuple[str, ToolCard]] = []
        grid_widget = QWidget()
        self._grid = QGridLayout(grid_widget)
        self._grid.setSpacing(16)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._populate_grid()
        root.addWidget(grid_widget)
        root.addStretch()

        self.setWidget(content)

    def _matches_filter(self, tool_id: str) -> bool:
        if self._active_filter == "all":
            return True
        return _TOOL_CATEGORY.get(tool_id) == self._active_filter

    def _clear_grid(self) -> None:
        while self._grid.count():
            item = self._grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
        self._tool_cards.clear()

    def _populate_grid(self) -> None:
        cols = 4
        self._clear_grid()
        visible = [
            entry for entry in _all_tools()
            if self._matches_filter(entry[0])
        ]
        # Reset all column stretches so a previous filter's setup doesn't leak
        # in. The branch below picks the right policy for full vs partial rows.
        for c in range(cols + 1):
            self._grid.setColumnStretch(c, 0)

        # Partial: any row with < cols cards. Cap card width and let a phantom
        # trailing column eat leftover so the few cards don't blow up.
        # Full: at least one row of `cols` cards. Let columns share width
        # evenly so the grid spans the page instead of leaving a big right
        # gap from the phantom column.
        partial = len(visible) < cols
        for i, (tool_id, icon_file, title, desc, idx) in enumerate(visible):
            card = ToolCard(tool_id, icon_file, title, desc, idx, self._navigate_cb)
            if partial:
                card.setMinimumWidth(220)
                card.setMaximumWidth(280)
                card.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
            self._tool_cards.append((tool_id, card))
            if partial:
                self._grid.addWidget(
                    card, i // cols, i % cols,
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
                )
            else:
                self._grid.addWidget(card, i // cols, i % cols)

        if partial:
            self._grid.setColumnStretch(cols, 1)
        else:
            for c in range(cols):
                self._grid.setColumnStretch(c, 1)

    def _on_filter_changed(self, cat_id: str) -> None:
        self._active_filter = cat_id
        self._populate_grid()

    def retranslate_ui(self) -> None:
        self._header.setText(tr("nav_tools"))
        self._sub.setText(tr("tools_page_subtitle"))
        self._chip_bar.retranslate_ui()
        # Rebuild grid so card text updates with new locale.
        self._populate_grid()
