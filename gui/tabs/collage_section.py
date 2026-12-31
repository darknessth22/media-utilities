"""Collage tab: photos and videos on a solid background. Drag to move, pull a
corner to resize (the shape is kept) or a side to reshape, set the angle; or let a fixed layout place
them. Export renders with core.collage in one ffmpeg pass."""
from __future__ import annotations

import math
import os
import uuid
from datetime import datetime

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QImage, QImageReader, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGraphicsItem,
    QGraphicsScene,
    QGraphicsView,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

try:
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QVideoSink
    _MULTIMEDIA = True
except Exception:  # ImportError or a DLL load failure: the preview button stays hidden
    _MULTIMEDIA = False

from core import collage
from core.history.manager import get_history_manager
from core.history.models import HistoryItem
from core.i18n import tr
from core.edition import free_user, pro_mark
from gui.worker import Worker, pro_error_handled
from utils.process_registry import cancel_job

_SHAPES = [("9:16", "collage_shape_916"), ("1:1", "collage_shape_11"),
           ("4:5", "collage_shape_45"), ("3:4", "collage_shape_34"),
           ("1.91:1", "collage_shape_191"), ("16:9", "collage_shape_169")]
_LAYOUT_KEYS = [("2h", "collage_layout_2h"), ("2v", "collage_layout_2v"),
                ("2x2", "collage_layout_2x2"), ("3x3", "collage_layout_3x3"),
                ("1+2", "collage_layout_1p2")]
_ACCENT = QColor("#3B82F6")


def _card() -> QFrame:
    f = QFrame()
    f.setObjectName("Card")
    return f


def _header(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("TextSecondary")
    lbl.setStyleSheet("font-size: 11px; font-weight: bold; letter-spacing: 1px;")
    return lbl


def _hint(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("TextMuted")
    lbl.setWordWrap(True)
    lbl.setStyleSheet("font-size: 12px;")
    return lbl


class _Item(QGraphicsItem):
    """One photo or video on the canvas. pos() is the box centre; rotation() its angle."""

    def __init__(self, section: "CollageSection", path: str, pixmap: QPixmap, info: dict):
        super().__init__()
        self.section = section
        self.path = path
        self.pixmap = pixmap
        self.info = info
        self.frame: QImage | None = None  # the current frame while the preview plays
        self.zoom = 1.0  # how far into the picture the box looks (crop mode)
        self.focus = (0.5, 0.5)  # the picture point the box is centred on
        self.w = self.h = 100.0
        self._resize = None  # (sx, sy, anchor, w0, h0) while a corner is dragged
        self.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable
                      | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
                      | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges)

    # Geometry
    def set_box(self, w: float, h: float) -> None:
        self.prepareGeometryChange()
        self.w, self.h = max(w, 20.0), max(h, 20.0)
        self.update()

    def src_size(self) -> tuple[int, int]:
        return self.pixmap.width(), self.pixmap.height()

    @property
    def crop(self) -> tuple:
        """The part of the picture the box shows; it always fills the box."""
        return collage.cover_crop(*self.src_size(), self.w, self.h, self.zoom, self.focus)

    def _full_rect(self) -> QRectF:
        """The whole picture, in item coordinates, as placed behind the box."""
        x, y, cw, ch = self.crop
        return QRectF(-self.w / 2 - x * self.w / cw, -self.h / 2 - y * self.h / ch,
                      self.w / cw, self.h / ch)

    def pan_crop(self, dx: float, dy: float) -> None:
        """Slide the picture by dx, dy item pixels inside its box."""
        x, y, cw, ch = self.crop
        fx = x + cw / 2 - dx * cw / self.w
        fy = y + ch / 2 - dy * ch / self.h
        x, y, cw, ch = collage.cover_crop(*self.src_size(), self.w, self.h, self.zoom, (fx, fy))
        self.focus = (x + cw / 2, y + ch / 2)  # stored clamped, so dragging back responds at once
        self.update()

    def zoom_crop(self, factor: float) -> None:
        x, y, cw, ch = self.crop
        self.focus = (x + cw / 2, y + ch / 2)
        self.zoom = min(max(self.zoom * factor, 1.0), 8.0)
        self.update()

    def reset_crop(self) -> None:
        self.zoom, self.focus = 1.0, (0.5, 0.5)
        self.update()

    def _hs(self) -> float:  # corner handle size, in canvas pixels
        return self.section.handle_size()

    def boundingRect(self) -> QRectF:
        m = self._hs()
        return QRectF(-self.w / 2 - m, -self.h / 2 - m, self.w + 2 * m, self.h + 2 * m)

    def _corners(self):
        """Resize handles: the four corners first (they win where handles meet
        on a small item), then the middle of each side."""
        corners = [(sx, sy) for sx in (-1, 1) for sy in (-1, 1)]
        sides = [(-1, 0), (1, 0), (0, -1), (0, 1)]
        return [(sx, sy, QPointF(sx * self.w / 2, sy * self.h / 2)) for sx, sy in corners + sides]

    def _corner_at(self, p: QPointF):
        m = self._hs()
        for sx, sy, c in self._corners():
            if abs(p.x() - c.x()) <= m and abs(p.y() - c.y()) <= m:
                return sx, sy
        return None

    def paint(self, painter: QPainter, _option, _widget=None) -> None:
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        x, y, cw, ch = self.crop
        target = QRectF(-self.w / 2, -self.h / 2, self.w, self.h)
        if self.frame is not None:  # playing: the live frame (same shape as the still)
            fw, fh = self.frame.width(), self.frame.height()
            painter.drawImage(target, self.frame, QRectF(x * fw, y * fh, cw * fw, ch * fh))
            return
        pw, ph = self.src_size()
        painter.drawPixmap(target, self.pixmap, QRectF(x * pw, y * ph, cw * pw, ch * ph))
        if self.info["is_video"]:  # a small play mark: this item moves
            r = min(self.w, self.h) * 0.08 + 6
            c = target.topLeft() + QPointF(r * 1.3, r * 1.3)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 140))
            painter.drawEllipse(c, r, r)
            painter.setBrush(QColor(255, 255, 255, 230))
            painter.drawPolygon(QPolygonF([c + QPointF(-r * 0.35, -r * 0.5),
                                           c + QPointF(-r * 0.35, r * 0.5),
                                           c + QPointF(r * 0.55, 0)]))

    def paint_selection(self, painter: QPainter) -> None:
        """Outline and corner handles, drawn by the view above every item."""
        m = self._hs()
        box = QRectF(-self.w / 2, -self.h / 2, self.w, self.h)
        painter.save()
        painter.setTransform(self.sceneTransform(), True)
        if self.section.cropping is self:
            # Crop mode: the rest of the picture shows faintly around the box,
            # so you see what you can slide in.
            full = self._full_rect()
            path = QPainterPath()
            path.setFillRule(Qt.FillRule.OddEvenFill)
            path.addRect(full)
            path.addRect(box)
            painter.save()
            painter.setClipPath(path)
            painter.setOpacity(0.4)
            painter.drawPixmap(full, self.pixmap, QRectF(self.pixmap.rect()))
            painter.restore()
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(_ACCENT, m * 0.15, Qt.PenStyle.DashLine))
            painter.drawRect(full)
            painter.setPen(QPen(_ACCENT, m * 0.3))
            painter.drawRect(box)
            painter.restore()
            return
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(_ACCENT, m * 0.25))
        painter.drawRect(box)
        painter.setBrush(QColor("white"))
        painter.setPen(QPen(_ACCENT, m * 0.2))
        for _sx, _sy, c in self._corners():
            painter.drawRect(QRectF(c.x() - m / 2, c.y() - m / 2, m, m))
        painter.restore()

    # Corner resizing; the canvas view drives it, so the selected item's corners
    # work even where another item lies on top of them.
    def start_resize(self, corner) -> None:
        sx, sy = corner
        self._resize = (sx, sy, QPointF(-sx * self.w / 2, -sy * self.h / 2), self.w, self.h)

    def resize_to(self, p: QPointF) -> None:
        """Drag the grabbed handle to `p` (item coordinates). A corner keeps the
        shape; a side stretches one way only, and the picture's crop follows."""
        sx, sy, anchor, w0, h0 = self._resize
        if sx and sy:
            s = max(abs(p.x() - anchor.x()) / w0, abs(p.y() - anchor.y()) / h0, 40.0 / min(w0, h0))
            w, h = w0 * s, h0 * s
        else:
            w = max(abs(p.x() - anchor.x()), 40.0) if sx else w0
            h = max(abs(p.y() - anchor.y()), 40.0) if sy else h0
        # The opposite corner or side stays put: move the centre, in the item's own turned frame.
        centre = self.mapToScene(anchor + QPointF(sx * w / 2, sy * h / 2))
        self.set_box(w, h)
        self.setPos(centre)
        self._resize = (sx, sy, QPointF(-sx * w / 2, -sy * h / 2), w, h)
        self.section.item_touched()

    def end_resize(self) -> None:
        self._resize = None

    def corner_cursor(self, corner) -> Qt.CursorShape:
        # The handle's direction after the item's turn, rounded to the nearest of four arrows.
        a = (math.degrees(math.atan2(corner[1], corner[0])) + self.rotation()) % 180
        return (Qt.CursorShape.SizeHorCursor, Qt.CursorShape.SizeFDiagCursor,
                Qt.CursorShape.SizeVerCursor, Qt.CursorShape.SizeBDiagCursor)[round(a / 45) % 4]

    def itemChange(self, change, value):
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionChange and not self._resize:
            return self.section.snap(self, value)
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            self.section.item_touched()
        return super().itemChange(change, value)


class _Canvas(QGraphicsView):
    """Shows the canvas with its background colour; anything outside it is dimmed,
    because the export cuts it off."""

    def __init__(self, scene: QGraphicsScene, section: "CollageSection"):
        super().__init__(scene)
        self.section = section
        self.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)  # the canvas never mirrors
        self.setAcceptDrops(False)  # dropped files go through the main window
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setMinimumSize(260, 260)
        self.setStyleSheet("background: transparent;")
        self.setMouseTracking(True)
        self._resizing: _Item | None = None
        self._pan: QPointF | None = None  # last mouse point while sliding a picture in crop mode

    def _local(self, item: _Item, event) -> QPointF:
        return item.mapFromScene(self.mapToScene(event.position().toPoint()))

    def _grab(self, event):
        """The selected item and its corner under the mouse, or (None, None)."""
        item = self.section._selected()
        if item is None:
            return None, None
        return item, item._corner_at(self._local(item, event))

    def mouseDoubleClickEvent(self, event) -> None:
        if self.section.cropping is not None:
            self.section.set_cropping(None)
            return
        item = self.itemAt(event.position().toPoint())
        if isinstance(item, _Item):
            self.section.set_cropping(item)
            return
        super().mouseDoubleClickEvent(event)

    def mousePressEvent(self, event) -> None:
        crop = self.section.cropping
        if crop is not None:
            local = self._local(crop, event)
            if event.button() == Qt.MouseButton.LeftButton and crop._full_rect().contains(local):
                self._pan = local
                self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
                return
            self.section.set_cropping(None)  # a click elsewhere finishes cropping
        item, corner = self._grab(event)
        if corner and event.button() == Qt.MouseButton.LeftButton:
            item.start_resize(corner)
            self._resizing = item
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        crop = self.section.cropping
        if crop is not None:
            local = self._local(crop, event)
            if self._pan is not None:
                crop.pan_crop(local.x() - self._pan.x(), local.y() - self._pan.y())
                self._pan = local
                self.viewport().update()
            elif crop._full_rect().contains(local):
                self.viewport().setCursor(Qt.CursorShape.OpenHandCursor)
            else:
                self.viewport().unsetCursor()
            return
        if self._resizing is not None:
            item = self._resizing
            item.resize_to(self._local(item, event))
            return
        super().mouseMoveEvent(event)
        if not event.buttons():
            item, corner = self._grab(event)
            if corner:
                self.viewport().setCursor(item.corner_cursor(corner))
            elif self.itemAt(event.position().toPoint()) is not None:
                self.viewport().setCursor(Qt.CursorShape.SizeAllCursor)
            else:
                self.viewport().unsetCursor()

    def mouseReleaseEvent(self, event) -> None:
        if self._pan is not None:
            self._pan = None
            self.viewport().setCursor(Qt.CursorShape.OpenHandCursor)
            return
        if self._resizing is not None:
            self._resizing.end_resize()
            self._resizing = None
            return
        super().mouseReleaseEvent(event)

    def fit(self) -> None:
        r = self.section.canvas_rect()
        m = r.width() * 0.04
        self.fitInView(r.adjusted(-m, -m, m, m), Qt.AspectRatioMode.KeepAspectRatio)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.fit()

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:
        painter.fillRect(self.section.canvas_rect(), self.section.background)

    def drawForeground(self, painter: QPainter, rect: QRectF) -> None:
        canvas = self.section.canvas_rect()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(110, 110, 110, 170))
        for r in (QRectF(rect.left(), rect.top(), rect.width(), canvas.top() - rect.top()),
                  QRectF(rect.left(), canvas.bottom(), rect.width(), rect.bottom() - canvas.bottom()),
                  QRectF(rect.left(), canvas.top(), canvas.left() - rect.left(), canvas.height()),
                  QRectF(canvas.right(), canvas.top(), rect.right() - canvas.right(), canvas.height())):
            if r.width() > 0 and r.height() > 0:
                painter.drawRect(r)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(128, 128, 128, 200), 0))
        painter.drawRect(canvas)
        item = self.section._selected()
        if item is not None:
            item.paint_selection(painter)
        if not self.section._items():
            painter.setPen(QColor(150, 150, 150) if self.section.background.lightness() < 128
                           else QColor(90, 90, 90))
            font = painter.font()
            font.setPixelSize(int(canvas.width() * 0.045))
            painter.setFont(font)
            painter.drawText(canvas.adjusted(canvas.width() * 0.1, 0, -canvas.width() * 0.1, 0),
                             Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                             tr("collage_empty"))

    def wheelEvent(self, event) -> None:
        crop = self.section.cropping
        if crop is None:
            return super().wheelEvent(event)
        crop.zoom_crop(1.15 ** (event.angleDelta().y() / 120))
        self.viewport().update()

    def keyPressEvent(self, event) -> None:
        crop = self.section.cropping
        if crop is not None:  # keyboard cropping: arrows slide, + and - zoom
            key = event.key()
            step = self.section.handle_size()
            moves = {Qt.Key.Key_Left: (-step, 0), Qt.Key.Key_Right: (step, 0),
                     Qt.Key.Key_Up: (0, -step), Qt.Key.Key_Down: (0, step)}
            if key in moves:
                crop.pan_crop(*moves[key])
            elif key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
                crop.zoom_crop(1.15)
            elif key == Qt.Key.Key_Minus:
                crop.zoom_crop(1 / 1.15)
            elif key in (Qt.Key.Key_Escape, Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.section.set_cropping(None)
            else:
                return super().keyPressEvent(event)
            self.viewport().update()
            return
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.section.remove_selected()
            return
        super().keyPressEvent(event)


class CollageSection(QWidget):
    """Section widget: a collage of photos and videos."""

    status_message = Signal(str, bool)
    busy_changed = Signal(bool)

    def __init__(self, settings, parent=None) -> None:
        super().__init__(parent)
        self._settings = settings
        self._worker: Worker | None = None
        self._job_id = ""
        self._dest = ""
        self._shape = "9:16"
        self.background = QColor("#000000")
        self._layout: str | None = None  # the layout in force until an item is moved by hand
        self._arranging = False
        self.cropping: _Item | None = None  # the item whose picture is being slid and zoomed

        self._scene = QGraphicsScene(self)
        self._scene.selectionChanged.connect(self._on_selection)
        self._view = _Canvas(self._scene, self)

        self._players: list = []  # (item, player, audio output) while the preview is on
        self._preview_t = 0.0
        self._preview_timer = QTimer(self)
        self._preview_timer.setInterval(100)
        self._preview_timer.timeout.connect(self._preview_tick)
        self._play_btn = QPushButton(tr("btn_play"))
        self._play_btn.setObjectName("BrowseBtn")
        self._play_btn.setCheckable(True)
        self._play_btn.clicked.connect(self._on_play)

        panel = QWidget()
        col = QVBoxLayout(panel)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(12)
        col.setAlignment(Qt.AlignmentFlag.AlignTop)
        for build in (self._build_items_card, self._build_canvas_card, self._build_layout_card,
                      self._build_selected_card, self._build_export_card):
            col.addWidget(build())
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(panel)
        scroll.setFixedWidth(320)

        canvas_col = QVBoxLayout()
        canvas_col.setSpacing(8)
        canvas_col.addWidget(self._view, 1)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(self._play_btn)
        row.addStretch()
        canvas_col.addLayout(row)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(16)
        root.addLayout(canvas_col, 1)
        root.addWidget(scroll)

        self._apply_shape()
        self._on_selection()

    # ── Cards ─────────────────────────────────────────────────────────────────

    def _build_items_card(self) -> QFrame:
        card = _card()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(8)
        self._hdr_items = _header(tr("hdr_collage_items"))
        lay.addWidget(self._hdr_items)
        self._add_btn = QPushButton(tr("btn_collage_add"))
        self._add_btn.setObjectName("BrowseBtn")
        self._add_btn.clicked.connect(self._pick_files)
        lay.addWidget(self._add_btn)
        row = QHBoxLayout()
        self._replace_btn = QPushButton(tr("btn_replace"))
        self._replace_btn.setObjectName("BrowseBtn")
        self._replace_btn.setToolTip(tr("tip_batch_replace"))
        self._replace_btn.clicked.connect(self.replace_selected)
        row.addWidget(self._replace_btn)
        self._remove_btn = QPushButton(tr("btn_remove"))
        self._remove_btn.setObjectName("BrowseBtn")
        self._remove_btn.clicked.connect(self.remove_selected)
        self._clear_btn = QPushButton(tr("btn_clear_all"))
        self._clear_btn.setObjectName("BrowseBtn")
        self._clear_btn.clicked.connect(self._clear)
        row.addWidget(self._remove_btn)
        row.addWidget(self._clear_btn)
        lay.addLayout(row)
        self._hint_items = _hint(tr("hint_collage_items"))
        lay.addWidget(self._hint_items)
        return card

    def _build_canvas_card(self) -> QFrame:
        card = _card()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(8)
        self._hdr_canvas = _header(tr("hdr_collage_canvas"))
        lay.addWidget(self._hdr_canvas)
        self._shape_combo = QComboBox()
        self._shape_combo.addItems([tr(k) for _s, k in _SHAPES])
        self._shape_combo.currentIndexChanged.connect(self._on_shape)
        lay.addWidget(self._shape_combo)
        row = QHBoxLayout()
        self._lbl_bg = QLabel(tr("lbl_collage_background"))
        row.addWidget(self._lbl_bg)
        row.addStretch()
        self._bg_btn = QPushButton()
        self._bg_btn.setFixedSize(64, 28)
        self._bg_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._bg_btn.setToolTip(tr("btn_collage_color"))
        self._bg_btn.clicked.connect(self._pick_color)
        row.addWidget(self._bg_btn)
        lay.addLayout(row)
        self._paint_swatch()
        return card

    def _build_layout_card(self) -> QFrame:
        card = _card()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(8)
        self._hdr_layout = _header(tr("hdr_collage_layout"))
        lay.addWidget(self._hdr_layout)
        grid = QGridLayout()
        grid.setSpacing(6)
        self._layout_btns = {}
        for n, (layout_id, key) in enumerate(_LAYOUT_KEYS):
            btn = QPushButton(self._layout_label(layout_id, key))
            btn.setObjectName("BrowseBtn")
            btn.clicked.connect(lambda _c=False, lid=layout_id: self.apply_layout(lid))
            grid.addWidget(btn, n // 2, n % 2)
            self._layout_btns[layout_id] = (btn, key)
        lay.addLayout(grid)
        row = QHBoxLayout()
        self._lbl_gap = QLabel(tr("lbl_collage_gap"))
        row.addWidget(self._lbl_gap)
        row.addStretch()
        self._gap_spin = QSpinBox()
        self._gap_spin.setRange(0, 120)
        self._gap_spin.setValue(12)
        self._gap_spin.setSuffix(" px")
        self._gap_spin.valueChanged.connect(lambda _v: self._layout and self.apply_layout(self._layout))
        row.addWidget(self._gap_spin)
        lay.addLayout(row)
        self._hint_layout = _hint(tr("hint_collage_layout"))
        lay.addWidget(self._hint_layout)
        return card

    def _build_selected_card(self) -> QFrame:
        self._sel_card = card = _card()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(8)
        self._hdr_sel = _header(tr("hdr_collage_selected"))
        lay.addWidget(self._hdr_sel)
        row = QHBoxLayout()
        self._lbl_angle = QLabel(tr("lbl_collage_angle"))
        row.addWidget(self._lbl_angle)
        row.addStretch()
        self._angle_spin = QSpinBox()
        self._angle_spin.setRange(-180, 180)
        self._angle_spin.setSuffix("°")
        self._angle_spin.valueChanged.connect(self._on_angle)
        row.addWidget(self._angle_spin)
        lay.addLayout(row)
        row = QHBoxLayout()
        self._front_btn = QPushButton(tr("btn_collage_front"))
        self._front_btn.setObjectName("BrowseBtn")
        self._front_btn.clicked.connect(lambda: self._restack(front=True))
        self._back_btn = QPushButton(tr("btn_collage_back"))
        self._back_btn.setObjectName("BrowseBtn")
        self._back_btn.clicked.connect(lambda: self._restack(front=False))
        row.addWidget(self._front_btn)
        row.addWidget(self._back_btn)
        lay.addLayout(row)
        row = QHBoxLayout()
        self._crop_btn = QPushButton(tr("btn_collage_crop"))
        self._crop_btn.setObjectName("BrowseBtn")
        self._crop_btn.setCheckable(True)
        self._crop_btn.clicked.connect(
            lambda on: self.set_cropping(self._selected() if on else None))
        self._reset_crop_btn = QPushButton(tr("btn_collage_reset_crop"))
        self._reset_crop_btn.setObjectName("BrowseBtn")
        self._reset_crop_btn.clicked.connect(self._reset_crop)
        row.addWidget(self._crop_btn)
        row.addWidget(self._reset_crop_btn)
        lay.addLayout(row)
        self._hint_crop = _hint(tr("hint_collage_crop"))
        lay.addWidget(self._hint_crop)
        return card

    def _build_export_card(self) -> QFrame:
        card = _card()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(8)
        self._hdr_export = _header(tr("hdr_collage_export"))
        lay.addWidget(self._hdr_export)
        row = QHBoxLayout()
        self._lbl_order = QLabel(tr("lbl_collage_order"))
        row.addWidget(self._lbl_order)
        self._order_combo = QComboBox()
        self._order_combo.addItems([tr("collage_order_together"), tr("collage_order_sequence")])
        self._order_combo.currentIndexChanged.connect(self._on_order)
        row.addWidget(self._order_combo, 1)
        lay.addLayout(row)
        self._longest_check = QCheckBox(tr("chk_collage_longest"))
        self._longest_check.setChecked(True)
        lay.addWidget(self._longest_check)
        row = QHBoxLayout()
        self._lbl_seconds = QLabel(tr("lbl_collage_seconds"))
        row.addWidget(self._lbl_seconds)
        row.addStretch()
        self._seconds_spin = QDoubleSpinBox()
        self._seconds_spin.setRange(1, 600)
        self._seconds_spin.setValue(10)
        self._seconds_spin.setDecimals(1)
        self._seconds_spin.setEnabled(False)
        row.addWidget(self._seconds_spin)
        lay.addLayout(row)
        self._longest_check.toggled.connect(lambda on: self._seconds_spin.setEnabled(not on))
        self._loop_check = QCheckBox(tr("chk_collage_loop"))
        lay.addWidget(self._loop_check)
        row = QHBoxLayout()
        self._lbl_sound = QLabel(tr("lbl_collage_sound"))
        row.addWidget(self._lbl_sound)
        self._sound_combo = QComboBox()
        self._sound_combo.currentIndexChanged.connect(lambda _i: self._apply_preview_sound())
        row.addWidget(self._sound_combo, 1)
        lay.addLayout(row)
        row = QHBoxLayout()
        self._lbl_quality = QLabel(tr("lbl_collage_quality"))
        row.addWidget(self._lbl_quality)
        row.addStretch()
        self._quality_combo = QComboBox()
        self._quality_combo.addItems(["720p", pro_mark("1080p")])
        row.addWidget(self._quality_combo)
        lay.addLayout(row)
        self._hint_export = _hint("")
        lay.addWidget(self._hint_export)
        self._hint_mark = _hint(tr("hint_collage_free_mark"))
        lay.addWidget(self._hint_mark)
        self._progress = QProgressBar()
        self._progress.setObjectName("TaskProgressBar")
        self._progress.setRange(0, 100)
        self._progress.setVisible(False)
        lay.addWidget(self._progress)
        self._refresh_export()
        return card

    @staticmethod
    def _layout_label(layout_id: str, key: str) -> str:
        return pro_mark(tr(key)) if layout_id == "3x3" else tr(key)

    # ── Canvas ────────────────────────────────────────────────────────────────

    def canvas_rect(self) -> QRectF:
        w, h = collage.CANVASES[self._shape]
        return QRectF(0, 0, w, h)

    def handle_size(self) -> float:
        """About 12 screen pixels, whatever the zoom."""
        scale = self._view.transform().m11() or 1.0
        return 12.0 / scale

    def _items(self) -> list[_Item]:
        """Bottom layer first, which is the export order."""
        return sorted((i for i in self._scene.items() if isinstance(i, _Item)), key=lambda i: i.zValue())

    def _apply_shape(self) -> None:
        r = self.canvas_rect()
        m = r.width()  # room to drag items partly off the canvas
        self._scene.setSceneRect(r.adjusted(-m, -m, m, m))
        self._view.fit()
        self._view.viewport().update()

    def _on_shape(self, index: int) -> None:
        old = self.canvas_rect()
        self._shape = _SHAPES[index][0]
        new = self.canvas_rect()
        if self._layout:
            self.apply_layout(self._layout)
        else:
            self._arranging = True
            for it in self._items():
                it.setPos(it.x() * new.width() / old.width(), it.y() * new.height() / old.height())
            self._arranging = False
        self._apply_shape()

    def _paint_swatch(self) -> None:
        self._bg_btn.setStyleSheet(
            f"background: {self.background.name()}; border: 1px solid #888; border-radius: 6px;")

    def _pick_color(self) -> None:
        c = QColorDialog.getColor(self.background, self, tr("btn_collage_color"))
        if c.isValid():
            self.background = c
            self._paint_swatch()
            self._view.viewport().update()

    def snap(self, item: _Item, pos: QPointF) -> QPointF:
        """Pull a dragged item to the canvas centre lines and edges."""
        if self._arranging:
            return pos
        canvas = self.canvas_rect()
        box = item.mapRectToScene(QRectF(-item.w / 2, -item.h / 2, item.w, item.h))
        half_w, half_h = box.width() / 2, box.height() / 2
        t = canvas.width() * 0.012
        x, y = pos.x(), pos.y()
        for target, offset in ((canvas.center().x(), 0), (canvas.left(), half_w), (canvas.right(), -half_w)):
            if abs(x - offset - target) < t:
                x = target + offset
                break
        for target, offset in ((canvas.center().y(), 0), (canvas.top(), half_h), (canvas.bottom(), -half_h)):
            if abs(y - offset - target) < t:
                y = target + offset
                break
        return QPointF(x, y)

    def item_touched(self) -> None:
        if not self._arranging:
            self._layout = None

    # ── Items ─────────────────────────────────────────────────────────────────

    def populate_files(self, paths: list[str]) -> None:
        """Files dropped on the window or sent from Home."""
        self._add(paths)

    def _pick_files(self) -> None:
        exts = " ".join(f"*{e}" for e in sorted(collage.IMAGE_EXTS | collage.VIDEO_EXTS))
        start = self._settings.output_folder or os.path.expanduser("~")
        paths, _ = QFileDialog.getOpenFileNames(self, tr("btn_collage_add"), start, f"({exts})")
        self._add(paths)

    def _add(self, paths: list[str]) -> None:
        ok = [p for p in paths
              if os.path.splitext(p)[1].lower() in collage.IMAGE_EXTS | collage.VIDEO_EXTS]
        if not ok:
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        failed = []
        try:
            for path in ok:
                item = self._load(path)
                if item is None:
                    failed.append(os.path.basename(path))
                    continue
                self._place_free(item)
                self._scene.addItem(item)
        finally:
            QApplication.restoreOverrideCursor()
        if self._layout:
            self.apply_layout(self._layout)
        self._refresh_export()
        if failed:
            self.status_message.emit(tr("collage_cannot_open").format(names=", ".join(failed)), True)

    def _load(self, path: str) -> _Item | None:
        try:
            info = collage.probe(path)
        except Exception:
            return None
        if info["is_video"]:
            from core.spatial import extract_frame

            frame = extract_frame(path, min(1.0, info["duration"] / 2))
            pix = QPixmap(frame) if frame else QPixmap()
            if frame:
                try:
                    os.unlink(frame)
                except OSError:
                    pass
        else:
            reader = QImageReader(path)
            reader.setAutoTransform(True)  # EXIF turn, as the export does
            pix = QPixmap.fromImage(reader.read())
        if pix.isNull():
            return None
        if max(pix.width(), pix.height()) > 1600:
            pix = pix.scaled(1600, 1600, Qt.AspectRatioMode.KeepAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
        return _Item(self, path, pix, info)

    def _place_free(self, item: _Item) -> None:
        canvas = self.canvas_rect()
        pw, ph = item.src_size()
        s = min(canvas.width() * 0.6 / pw, canvas.height() * 0.6 / ph)
        item.set_box(pw * s, ph * s)
        k = len(self._items()) % 6
        self._arranging = True
        item.setPos(canvas.center() + QPointF(k * 40, k * 40))
        self._arranging = False
        item.setZValue((self._items()[-1].zValue() + 1) if self._items() else 0)

    def apply_layout(self, layout_id: str) -> None:
        canvas = self.canvas_rect()
        cells = collage.layout_cells(layout_id, int(canvas.width()), int(canvas.height()),
                                     self._gap_spin.value())
        self._arranging = True
        for item, (x, y, w, h) in zip(self._items(), cells):
            item.setRotation(0)  # the box fills its cell; its crop follows (Item.crop)
            item.set_box(w, h)
            item.setPos(x + w / 2, y + h / 2)
        self._arranging = False
        self._layout = layout_id
        self._on_selection()

    def replace_selected(self) -> None:
        """Swap the selected photo/video for another file in the same box."""
        old = self._selected()
        if old is None:
            self.status_message.emit(tr("collage_select_to_replace"), True)
            return
        exts = " ".join(f"*{e}" for e in sorted(collage.IMAGE_EXTS | collage.VIDEO_EXTS))
        path, _ = QFileDialog.getOpenFileName(
            self, tr("dlg_replace_file"), os.path.dirname(old.path), f"({exts})")
        if not path:
            return
        new = self._load(path)
        if new is None:
            self.status_message.emit(
                tr("collage_cannot_open").format(names=os.path.basename(path)), True)
            return
        self._stop_preview()
        self.set_cropping(None)
        new.set_box(old.w, old.h)
        new.setRotation(old.rotation())
        new.setZValue(old.zValue())  # keeps its place in the layout and export order
        self._arranging = True
        new.setPos(old.pos())
        self._arranging = False
        self._scene.removeItem(old)
        self._scene.addItem(new)
        new.setSelected(True)
        self._refresh_export()

    def remove_selected(self) -> None:
        self.set_cropping(None)
        for item in self._scene.selectedItems():
            self._scene.removeItem(item)
        self._refresh_export()

    def _clear(self) -> None:
        self.set_cropping(None)
        for item in self._items():
            self._scene.removeItem(item)
        self._layout = None
        self._refresh_export()

    def _selected(self) -> _Item | None:
        sel = [i for i in self._scene.selectedItems() if isinstance(i, _Item)]
        return sel[0] if sel else None

    def set_cropping(self, item: _Item | None) -> None:
        """Crop mode for `item` (None ends it): drag slides the picture inside
        its box, the wheel zooms. The box itself stays where it is."""
        self.cropping = item
        if item is not None and not item.isSelected():
            self._scene.clearSelection()
            item.setSelected(True)
        self._crop_btn.setChecked(item is not None)
        self._view.viewport().unsetCursor()
        self._view.viewport().update()
        self._view.setFocus()  # arrows, + and - and Esc go to the canvas

    def _reset_crop(self) -> None:
        item = self._selected()
        if item is not None:
            item.reset_crop()
            self._view.viewport().update()

    def _on_selection(self) -> None:
        item = self._selected()
        if self.cropping is not None and self.cropping is not item:
            self.set_cropping(None)
        self._sel_card.setVisible(item is not None)
        self._remove_btn.setEnabled(item is not None)
        if item is not None:
            self._angle_spin.blockSignals(True)
            self._angle_spin.setValue(round(((item.rotation() + 180) % 360) - 180))
            self._angle_spin.blockSignals(False)

    def _on_angle(self, value: int) -> None:
        item = self._selected()
        if item is not None:
            item.setRotation(value)
            self._layout = None

    def _restack(self, front: bool) -> None:
        item = self._selected()
        items = self._items()
        if item is None or len(items) < 2:
            return
        items.remove(item)
        items = items + [item] if front else [item] + items
        for z, it in enumerate(items):
            it.setZValue(z)

    # ── Preview ───────────────────────────────────────────────────────────────
    # Every video plays in its box, the way the export will: all start together,
    # shorter ones loop or hold their last frame, and only the chosen sound is heard.

    def _on_play(self, on: bool) -> None:
        if not on:
            for _item, player, _audio in self._players:
                player.pause()
            self._preview_timer.stop()
            self._play_btn.setText(tr("btn_play"))
            return
        self._play_btn.setText(tr("btn_pause"))
        if not self._players:
            for item in self._items():
                if item.info["is_video"]:
                    self._players.append((item, *self._make_player(item)))
            self._preview_t = 0.0
            self._apply_preview_sound()
            return  # _on_media_status starts them once all have loaded, so they start together
        self._preview_timer.start()
        self._sync_players()

    def _sequence(self) -> bool:
        return self._order_combo.currentIndex() == 1

    def _on_order(self, _index: int) -> None:
        self._stop_preview()
        self._loop_check.setEnabled(not self._sequence())  # each video plays once in its turn

    def _sync_players(self) -> None:
        """Play every video whose turn has come and that has not ended."""
        t = 0.0
        for item, player, _audio in self._players:
            start = t if self._sequence() else 0.0
            t += item.info["duration"]
            if (start <= self._preview_t
                    and player.playbackState() != QMediaPlayer.PlaybackState.PlayingState
                    and player.mediaStatus() != QMediaPlayer.MediaStatus.EndOfMedia):
                player.play()

    def _make_player(self, item: _Item):
        player, audio, sink = QMediaPlayer(self), QAudioOutput(self), QVideoSink(self)
        player.setAudioOutput(audio)
        player.setVideoSink(sink)
        sink.videoFrameChanged.connect(lambda frame, it=item: self._on_frame(it, frame))
        player.mediaStatusChanged.connect(lambda status, p=player: self._on_media_status(p, status))
        player.setSource(QUrl.fromLocalFile(item.path))
        return player, audio

    def _on_frame(self, item: _Item, frame) -> None:
        if not self._players or not frame.isValid():
            return  # an empty frame at the end: keep the last picture
        img = frame.toImage()
        if not img.isNull():
            item.frame = img
            item.update()

    def _on_media_status(self, player, status) -> None:
        if status == QMediaPlayer.MediaStatus.EndOfMedia and self._loop_check.isChecked()                 and not self._sequence():
            player.setPosition(0)
            player.play()
        loading = (QMediaPlayer.MediaStatus.NoMedia, QMediaPlayer.MediaStatus.LoadingMedia)
        if (self._play_btn.isChecked() and not self._preview_timer.isActive()
                and not any(p.mediaStatus() in loading for _i, p, _a in self._players)):
            self._preview_timer.start()  # the last video has loaded: start them together
            self._sync_players()

    def _preview_length(self) -> float:
        if not self._longest_check.isChecked():
            return self._seconds_spin.value()
        lengths = [i.info["duration"] for i, _p, _a in self._players]
        return (sum(lengths) if self._sequence() else max(lengths, default=0.0)) or 5.0

    def _preview_tick(self) -> None:
        """Start each video in its turn; at the end of the collage's length, start over."""
        self._preview_t += self._preview_timer.interval() / 1000
        if self._preview_t >= self._preview_length():
            self._preview_t = 0.0
            for _item, player, _audio in self._players:
                player.pause()
                player.setPosition(0)
        self._sync_players()

    def _apply_preview_sound(self) -> None:
        sound = self._sound_combo.currentData()
        for item, _player, audio in self._players:
            audio.setVolume(1.0 if sound == item.path or (sound == "mix" and item.info["has_audio"])
                            else 0.0)

    def _stop_preview(self) -> None:
        self._preview_timer.stop()
        players, self._players = self._players, []
        for item, player, audio in players:
            player.stop()
            player.deleteLater()
            audio.deleteLater()
            item.frame = None
            item.update()
        self._play_btn.setChecked(False)
        self._play_btn.setText(tr("btn_play"))

    def hideEvent(self, event) -> None:  # another tool opened: stop the sound
        self._stop_preview()
        super().hideEvent(event)

    # ── Export ────────────────────────────────────────────────────────────────

    def _refresh_export(self) -> None:
        self._stop_preview()  # the set of videos may have changed
        items = self._items()
        videos = [i for i in items if i.info["is_video"]]
        self._play_btn.setVisible(_MULTIMEDIA and bool(videos))
        current = self._sound_combo.currentData()
        if self._sound_combo.count() <= 1:
            current = None  # "No sound" was the only choice, not a pick: take the default below
        self._sound_combo.blockSignals(True)
        self._sound_combo.clear()
        self._sound_combo.addItem(tr("collage_sound_none"), "none")
        if len([v for v in videos if v.info["has_audio"]]) > 1:
            self._sound_combo.addItem(tr("collage_sound_mix"), "mix")
        for v in videos:
            if v.info["has_audio"]:
                self._sound_combo.addItem(
                    tr("collage_sound_from").format(name=os.path.basename(v.path)), v.path)
        idx = self._sound_combo.findData(current)
        if idx < 0 and self._sound_combo.count() > 1:
            idx = 1  # a new collage takes the first video's sound
        self._sound_combo.setCurrentIndex(max(idx, 0))
        self._sound_combo.blockSignals(False)
        still = bool(items) and not videos
        for w in (self._longest_check, self._seconds_spin, self._loop_check, self._sound_combo,
                  self._lbl_seconds, self._lbl_sound):
            w.setVisible(not still)
        for w in (self._lbl_order, self._order_combo):
            w.setVisible(len(videos) > 1)
        self._seconds_spin.setEnabled(not self._longest_check.isChecked())
        self._hint_export.setText(tr("hint_collage_photos_only") if still else "")
        self._hint_export.setVisible(still)
        self._hint_mark.setVisible(free_user())  # Pro may have started since
        self._view.viewport().update()  # the empty-canvas hint comes and goes

    def trigger_primary_action(self) -> None:
        if self._worker and self._worker.isRunning():
            self._worker.cancel()
            cancel_job(self._job_id)
            self._set_busy(False)
            try:
                os.unlink(self._dest)
            except OSError:
                pass
            self.status_message.emit(tr("collage_cancelled"), False)
            return
        items = self._items()
        if not items:
            self.status_message.emit(tr("collage_need_items"), True)
            return

        self._stop_preview()
        still = not any(i.info["is_video"] for i in items)
        folder = self._settings.output_folder or os.path.dirname(items[0].path)
        name = f"collage_{datetime.now():%Y%m%d_%H%M%S}.{'png' if still else 'mp4'}"
        filt = "PNG (*.png);;JPEG (*.jpg)" if still else "MP4 (*.mp4)"
        dest, _ = QFileDialog.getSaveFileName(self, tr("collage_save_title"),
                                              os.path.join(folder, name), filt)
        if not dest:
            return
        if not os.path.splitext(dest)[1]:
            dest += ".png" if still else ".mp4"

        sound = self._sound_combo.currentData()
        if sound not in ("none", "mix"):
            sound = next((n for n, i in enumerate(items) if i.path == sound), "none")
        jobs = [collage.Item(i.path, i.x(), i.y(), i.w, i.h, angle=i.rotation(), crop=i.crop,
                             is_video=i.info["is_video"], duration=i.info["duration"],
                             has_audio=i.info["has_audio"]) for i in items]
        opts = {
            "scale": 2 / 3 if self._quality_combo.currentIndex() == 0 else 1.0,
            "duration": None if self._longest_check.isChecked() else self._seconds_spin.value(),
            "loop": self._loop_check.isChecked(),
            "audio": sound,
            "sequence": self._sequence(),
        }
        canvas = collage.CANVASES[self._shape]
        bg = self.background.name()
        layout = self._layout
        self._job_id = str(uuid.uuid4())
        self._dest = dest
        job_id = self._job_id

        def run():
            collage.render(jobs, canvas, bg, dest, job_id=job_id, layout=layout,
                           progress_cb=lambda f: worker.signals.progress.emit(int(f * 100), 100, ""),
                           **opts)
            return dest

        worker = self._worker = Worker(run)
        worker.signals.result.connect(self._on_done)
        worker.signals.error.connect(self._on_error)
        worker.signals.progress.connect(lambda done, _t, _m: self._progress.setValue(done))
        self._set_busy(True)
        self.status_message.emit(tr("collage_exporting"), False)
        worker.start()

    def _set_busy(self, busy: bool) -> None:
        self._progress.setValue(0)
        self._progress.setVisible(busy)
        self.busy_changed.emit(busy)

    def _on_done(self, dest: str) -> None:
        self._set_busy(False)
        self._worker = None
        get_history_manager().add_item(HistoryItem(
            task_type="collage", file_name=os.path.basename(dest), file_path=dest, status="success"))
        self.status_message.emit(tr("collage_done").format(name=os.path.basename(dest)), False)

    def _on_error(self, err: tuple) -> None:
        self._set_busy(False)
        self._worker = None
        try:
            os.unlink(self._dest)  # nothing usable was written
        except OSError:
            pass
        if pro_error_handled(self, err):  # 1080p, 3x3 or many items without Pro
            return
        self.status_message.emit(f"Error: {err[1]}", True)

    # ── Language ──────────────────────────────────────────────────────────────

    def retranslate_ui(self) -> None:
        self._hdr_items.setText(tr("hdr_collage_items"))
        self._add_btn.setText(tr("btn_collage_add"))
        self._replace_btn.setText(tr("btn_replace"))
        self._replace_btn.setToolTip(tr("tip_batch_replace"))
        self._remove_btn.setText(tr("btn_remove"))
        self._clear_btn.setText(tr("btn_clear_all"))
        self._hint_items.setText(tr("hint_collage_items"))
        self._hdr_canvas.setText(tr("hdr_collage_canvas"))
        i = self._shape_combo.currentIndex()
        self._shape_combo.blockSignals(True)
        self._shape_combo.clear()
        self._shape_combo.addItems([tr(k) for _s, k in _SHAPES])
        self._shape_combo.setCurrentIndex(i)
        self._shape_combo.blockSignals(False)
        self._lbl_bg.setText(tr("lbl_collage_background"))
        self._bg_btn.setToolTip(tr("btn_collage_color"))
        self._hdr_layout.setText(tr("hdr_collage_layout"))
        for layout_id, (btn, key) in self._layout_btns.items():
            btn.setText(self._layout_label(layout_id, key))
        self._lbl_gap.setText(tr("lbl_collage_gap"))
        self._hint_layout.setText(tr("hint_collage_layout"))
        self._hdr_sel.setText(tr("hdr_collage_selected"))
        self._lbl_angle.setText(tr("lbl_collage_angle"))
        self._front_btn.setText(tr("btn_collage_front"))
        self._back_btn.setText(tr("btn_collage_back"))
        self._crop_btn.setText(tr("btn_collage_crop"))
        self._reset_crop_btn.setText(tr("btn_collage_reset_crop"))
        self._hint_crop.setText(tr("hint_collage_crop"))
        self._hdr_export.setText(tr("hdr_collage_export"))
        self._lbl_order.setText(tr("lbl_collage_order"))
        for n, key in enumerate(("collage_order_together", "collage_order_sequence")):
            self._order_combo.setItemText(n, tr(key))
        self._longest_check.setText(tr("chk_collage_longest"))
        self._lbl_seconds.setText(tr("lbl_collage_seconds"))
        self._loop_check.setText(tr("chk_collage_loop"))
        self._lbl_sound.setText(tr("lbl_collage_sound"))
        self._lbl_quality.setText(tr("lbl_collage_quality"))
        self._hint_mark.setText(tr("hint_collage_free_mark"))
        self._play_btn.setText(tr("btn_pause" if self._play_btn.isChecked() else "btn_play"))
        self._refresh_export()
