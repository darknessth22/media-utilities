"""The file list every batch tool shares.

A QListWidget, so tools keep using item(i).text() / addItem / takeItem. On top:
- list or grid view (the choice is remembered in settings.batch_view),
- a thumbnail per file, made off the UI thread (image, first PDF page, video frame),
- drag to reorder in both views; the list order is the processing order,
- Replace: swap the selected file for another in the same position,
- files dragged in from the desktop are added (only the extensions the tool takes).
"""
from __future__ import annotations

import io
import math
import os
import tempfile

from PySide6.QtCore import QObject, QRunnable, QSize, Qt, QThreadPool, Signal
from PySide6.QtGui import QIcon, QImage, QImageReader, QKeySequence, QPainter, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QFileDialog,
    QFileIconProvider,
    QHBoxLayout,
    QLabel,
    QListView,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QStyledItemDelegate,
    QWidget,
)
from PySide6.QtCore import QFileInfo

from core.i18n import tr

THUMB_PX = 160
_VIDEO_EXTS = {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm", ".m4v",
               ".ts", ".mts", ".mxf", ".ogv", ".mpg", ".mpeg"}
_GRID_ICON = QSize(88, 88)
_GRID_CELL = QSize(124, 124)
_LIST_ICON = QSize(28, 28)


# ── Thumbnails (worker threads) ───────────────────────────────────────────────

def make_thumbnail(path: str, px: int = THUMB_PX) -> QImage:
    """A small preview of the file, or a null QImage when there is none.

    Safe off the UI thread: only QImage, files and subprocesses.
    """
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".pdf":
            from core import pdf_bridge

            fd, png = tempfile.mkstemp(suffix=".png")
            os.close(fd)
            try:
                pdf_bridge.call("render_thumbnail", path, png, px)
                return QImage(png)
            finally:
                os.unlink(png)
        if ext in _VIDEO_EXTS:
            from core.spatial import extract_frame

            frame = extract_frame(path, 1.0) or extract_frame(path, 0.0)
            if not frame:
                return QImage()
            try:
                return QImage(frame).scaled(px, px, Qt.AspectRatioMode.KeepAspectRatio,
                                            Qt.TransformationMode.SmoothTransformation)
            finally:
                os.unlink(frame)
        reader = QImageReader(path)
        reader.setAutoTransform(True)
        size = reader.size()
        if size.isValid():
            reader.setScaledSize(size.scaled(px, px, Qt.AspectRatioMode.KeepAspectRatio))
        img = reader.read()
        if not img.isNull():
            return img
        return _pillow_thumbnail(path, px)
    except Exception:  # noqa: BLE001 — no preview is fine; the file icon stays
        return QImage()


def _square(img: QImage, px: int = THUMB_PX) -> QImage:
    """Centre the preview on a transparent square, so every tile's name lines up."""
    if img.isNull():
        return img
    img = img.scaled(px, px, Qt.AspectRatioMode.KeepAspectRatio,
                     Qt.TransformationMode.SmoothTransformation)
    out = QImage(px, px, QImage.Format.Format_ARGB32_Premultiplied)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.drawImage((px - img.width()) // 2, (px - img.height()) // 2, img)
    p.end()
    return out


def _pillow_thumbnail(path: str, px: int) -> QImage:
    """Formats Qt cannot read (HEIC and friends)."""
    from PIL import Image

    try:
        import pillow_heif

        pillow_heif.register_heif_opener()
    except ImportError:
        pass
    with Image.open(path) as im:
        im.thumbnail((px, px))
        buf = io.BytesIO()
        im.convert("RGB").save(buf, format="PNG")
    return QImage.fromData(buf.getvalue())


class _Hub(QObject):
    """Lives in the UI thread; thumbnail jobs and view changes report here."""

    thumb_ready = Signal(str, QImage)
    view_changed = Signal(str)


class _ThumbJob(QRunnable):
    def __init__(self, path: str):
        super().__init__()
        self.path = path

    def run(self) -> None:
        _hub().thumb_ready.emit(self.path, _square(make_thumbnail(self.path)))


_HUB: _Hub | None = None
_POOL: QThreadPool | None = None
_THUMBS: dict[str, QIcon | None] = {}   # path -> thumbnail (None: has none)
_PENDING: set[str] = set()
_TYPE_ICONS: dict[str, QIcon] = {}


def _hub() -> _Hub:
    global _HUB
    if _HUB is None:
        _HUB = _Hub()
        _HUB.thumb_ready.connect(_store_thumb)
    return _HUB


def _store_thumb(path: str, img: QImage) -> None:
    _PENDING.discard(path)
    _THUMBS[path] = None if img.isNull() else QIcon(QPixmap.fromImage(img))


def _request_thumb(path: str) -> None:
    global _POOL
    if path in _THUMBS or path in _PENDING or not os.path.isfile(path):
        return
    if _POOL is None:
        _POOL = QThreadPool()
        _POOL.setMaxThreadCount(2)  # PDF/video previews start a process each
        app = QApplication.instance()
        if app is not None:  # let running previews finish before Python shuts down
            app.aboutToQuit.connect(lambda: (_POOL.clear(), _POOL.waitForDone(5000)))
    _PENDING.add(path)
    _POOL.start(_ThumbJob(path))


def _type_icon(path: str) -> QIcon:
    ext = os.path.splitext(path)[1].lower()
    if ext not in _TYPE_ICONS:
        _TYPE_ICONS[ext] = QFileIconProvider().icon(QFileInfo(path))
    return _TYPE_ICONS[ext]


# ── The widget ────────────────────────────────────────────────────────────────

class _Delegate(QStyledItemDelegate):
    """Shows the position number; the grid shows the file name, the list the full path."""

    def initStyleOption(self, option, index) -> None:
        super().initStyleOption(option, index)
        view = self.parent()
        text = option.text
        if view.viewMode() == QListView.ViewMode.IconMode:
            text = os.path.basename(text)
        # LRE..PDF: paths read left to right, so "1. name" keeps its order in Arabic too.
        option.text = f"\u202a{index.row() + 1}. {text}\u202c"

    def sizeHint(self, option, index) -> QSize:
        if self.parent().viewMode() == QListView.ViewMode.IconMode:
            # The whole cell, so the name gets the tile's full width before eliding.
            return _GRID_CELL - QSize(8, 8)
        # The view's width, so long paths are elided in the middle, not scrolled.
        hint = super().sizeHint(option, index)
        return QSize(max(self.parent().viewport().width() - 8, 50), hint.height())


class FileBatch(QListWidget):
    """Ordered file list with list/grid view, thumbnails, drag reorder and Replace.

    file_filter: the QFileDialog filter for Replace.
    exts: extensions accepted from desktop drops (lower case, with dot); None = any.
    """

    def __init__(self, settings=None, file_filter: str = "", exts: set[str] | None = None,
                 list_height: int = 180, parent=None):
        super().__init__(parent)
        self._settings = settings
        self._filter = file_filter
        self._exts = exts
        self._list_height = list_height
        self._drop_row: int | None = None
        self._toolbar: QWidget | None = None

        self.setObjectName("FileBatch")
        self.setItemDelegate(_Delegate(self))
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)

        self.model().rowsInserted.connect(self._on_rows_inserted)
        hub = _hub()
        hub.thumb_ready.connect(self._on_thumb)
        hub.view_changed.connect(self._apply_view)
        self._apply_view(getattr(settings, "batch_view", "list"))

    # Public API ---------------------------------------------------------------

    def paths(self) -> list[str]:
        return [self.item(i).text() for i in range(self.count())]

    def add_paths(self, paths: list[str]) -> None:
        """Append files not already in the list."""
        have = set(self.paths())
        for p in paths:
            if p not in have:
                self.addItem(QListWidgetItem(p))
                have.add(p)

    def remove_selected(self) -> None:
        for item in self.selectedItems():
            self.takeItem(self.row(item))

    def replace_at(self, row: int, path: str) -> None:
        item = self.item(row)
        if item is None:
            return
        item.setText(path)
        self._decorate(item)

    def replace_selected(self) -> None:
        row = self.currentRow()
        if row < 0 or not self.item(row).isSelected():
            sel = self.selectedItems()
            if not sel:
                return
            row = self.row(sel[0])
        old = self.item(row).text()
        path, _ = QFileDialog.getOpenFileName(
            self, tr("dlg_replace_file"), os.path.dirname(old), self._filter)
        if path:
            self.replace_at(row, path)
            self.setCurrentRow(row)

    def move_rows(self, rows: list[int], dest: int) -> None:
        """Move these rows, in their order, to sit before row `dest` (count = end)."""
        rows = sorted(set(rows))
        if not rows:
            return
        dest -= sum(1 for r in rows if r < dest)
        items = [self.takeItem(r - i) for i, r in enumerate(rows)]
        self.clearSelection()
        for i, item in enumerate(items):
            self.insertItem(dest + i, item)
            item.setSelected(True)
        self.setCurrentItem(items[0], self.selectionModel().SelectionFlag.NoUpdate)

    def is_grid(self) -> bool:
        return self.viewMode() == QListView.ViewMode.IconMode

    def set_view(self, mode: str) -> None:
        """'list' or 'grid'; every batch list follows, and settings remember it."""
        if self._settings is not None and getattr(self._settings, "batch_view", None) != mode:
            self._settings.batch_view = mode
            from core.settings import SettingsManager

            SettingsManager.save(self._settings)
        _hub().view_changed.emit(mode)

    def toolbar(self) -> QWidget:
        """Hint, Replace and the List/Grid switch; put it right above the list."""
        if self._toolbar is None:
            bar = QWidget()
            row = QHBoxLayout(bar)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(6)
            self._hint = QLabel()
            self._hint.setObjectName("TextMuted")
            self._hint.setStyleSheet("font-size: 12px;")
            row.addWidget(self._hint)
            row.addStretch()
            self._replace_btn = QPushButton()
            self._replace_btn.setObjectName("BrowseBtn")
            self._replace_btn.setEnabled(False)
            self._replace_btn.clicked.connect(self.replace_selected)
            self.itemSelectionChanged.connect(
                lambda: self._replace_btn.setEnabled(bool(self.selectedItems())))
            row.addWidget(self._replace_btn)
            self._view_btns = {}
            for mode in ("list", "grid"):
                b = QPushButton()
                b.setObjectName("ChipBtn")
                b.setCheckable(True)
                b.setFlat(True)
                b.setMinimumWidth(64)
                b.clicked.connect(lambda _c, m=mode: self.set_view(m))
                self._view_btns[mode] = b
                row.addWidget(b)
            self._toolbar = bar
            self.retranslate_ui()
            self._sync_view_btns()
        return self._toolbar

    def retranslate_ui(self) -> None:
        if self._toolbar is None:
            return
        self._hint.setText(tr("hint_batch_drag_reorder"))
        self._replace_btn.setText(tr("btn_replace"))
        self._replace_btn.setToolTip(tr("tip_batch_replace"))
        self._view_btns["list"].setText(tr("btn_view_list"))
        self._view_btns["grid"].setText(tr("btn_view_grid"))

    # View ---------------------------------------------------------------------

    def _apply_view(self, mode: str) -> None:
        grid = mode == "grid"
        # setViewMode resets movement/flow/wrapping, so set it first.
        self.setViewMode(QListView.ViewMode.IconMode if grid else QListView.ViewMode.ListMode)
        # Static: a drop reorders rows instead of placing the tile freely.
        self.setMovement(QListView.Movement.Static)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setWrapping(grid)
        self.setFlow(QListView.Flow.LeftToRight if grid else QListView.Flow.TopToBottom)
        self.setIconSize(_GRID_ICON if grid else _LIST_ICON)
        self.setGridSize(_GRID_CELL if grid else QSize())
        self.setSpacing(4 if grid else 0)
        self.setWordWrap(False)
        self.setUniformItemSizes(True)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(False)  # painted by paintEvent, sideways in the grid
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setFixedHeight(max(self._list_height, 2 * _GRID_CELL.height() + 16)
                            if grid else self._list_height)
        for i in range(self.count()):
            self.item(i).setTextAlignment(
                Qt.AlignmentFlag.AlignHCenter if grid else Qt.AlignmentFlag.AlignLeading
                | Qt.AlignmentFlag.AlignVCenter)
        self._sync_view_btns()

    def _sync_view_btns(self) -> None:
        if self._toolbar is None:
            return
        current = "grid" if self.is_grid() else "list"
        for mode, b in self._view_btns.items():
            b.setChecked(mode == current)
            b.setProperty("selected", "true" if mode == current else "false")
            b.style().unpolish(b)
            b.style().polish(b)

    # Items and thumbnails -----------------------------------------------------

    def _on_rows_inserted(self, _parent, first: int, last: int) -> None:
        for r in range(first, last + 1):
            self._decorate(self.item(r))

    def _decorate(self, item: QListWidgetItem | None) -> None:
        if item is None:
            return
        path = item.text()
        item.setToolTip(path)
        item.setTextAlignment(
            Qt.AlignmentFlag.AlignHCenter if self.is_grid()
            else Qt.AlignmentFlag.AlignLeading | Qt.AlignmentFlag.AlignVCenter)
        thumb = _THUMBS.get(path)
        item.setIcon(thumb if thumb is not None else _type_icon(path))
        _request_thumb(path)

    def _on_thumb(self, path: str, _img) -> None:
        icon = _THUMBS.get(path)
        if icon is None:
            return
        for i in range(self.count()):
            if self.item(i).text() == path:
                self.item(i).setIcon(icon)

    # Drag and drop ------------------------------------------------------------

    def _drop_target(self, pos) -> int:
        """Row a drop at `pos` lands before: the nearest tile, then which half."""
        best, best_d = None, math.inf
        # ponytail: linear scan per mouse move; fine for hundreds of files.
        for i in range(self.count()):
            c = self.visualItemRect(self.item(i)).center()
            d = (c.x() - pos.x()) ** 2 + (c.y() - pos.y()) ** 2
            if d < best_d:
                best, best_d = i, d
        if best is None:
            return 0
        c = self.visualItemRect(self.item(best)).center()
        if self.is_grid():
            after = pos.x() > c.x()
            if self.layoutDirection() == Qt.LayoutDirection.RightToLeft:
                after = not after
        else:
            after = pos.y() > c.y()
        return best + int(after)

    def _local_files(self, mime) -> list[str]:
        out = []
        for url in mime.urls():
            p = url.toLocalFile()
            if p and os.path.isfile(p) and (
                    self._exts is None or os.path.splitext(p)[1].lower() in self._exts):
                out.append(p)
        return out

    def dragEnterEvent(self, e) -> None:
        if e.source() is self:
            e.setDropAction(Qt.DropAction.MoveAction)
            e.accept()
        elif e.mimeData().hasUrls() and self._local_files(e.mimeData()):
            e.acceptProposedAction()
        else:
            e.ignore()

    def dragMoveEvent(self, e) -> None:
        super().dragMoveEvent(e)  # Qt's own drag feedback (ghost tiles in the grid)
        if e.source() is self:
            pos = e.position().toPoint()
            bar = self.verticalScrollBar()
            if pos.y() < 24:  # scroll while dragging near the top or bottom edge
                bar.setValue(bar.value() - 12)
            elif pos.y() > self.viewport().height() - 24:
                bar.setValue(bar.value() + 12)
            self._drop_row = self._drop_target(pos)
            e.setDropAction(Qt.DropAction.MoveAction)
            e.accept()
        elif e.mimeData().hasUrls() and self._local_files(e.mimeData()):
            self._drop_row = None
            e.acceptProposedAction()
        else:
            e.ignore()
        self.viewport().update()

    def dragLeaveEvent(self, e) -> None:
        self._drop_row = None
        self.viewport().update()
        super().dragLeaveEvent(e)

    def dropEvent(self, e) -> None:
        if e.source() is self:
            dest = self._drop_target(e.position().toPoint())
            self.move_rows([self.row(i) for i in self.selectedItems()], dest)
            # Copy, not Move: Qt would otherwise delete the dragged rows afterwards.
            e.setDropAction(Qt.DropAction.CopyAction)
            e.accept()
        else:
            files = self._local_files(e.mimeData())
            if files:
                self.add_paths(files)
                e.acceptProposedAction()
            else:
                e.ignore()
        self._drop_row = None
        self.viewport().update()

    def paintEvent(self, e) -> None:
        super().paintEvent(e)
        if self._drop_row is None or not self.count():
            return
        row = min(self._drop_row, self.count() - 1)
        r = self.visualItemRect(self.item(row))
        at_end = self._drop_row >= self.count()
        p = QPainter(self.viewport())
        color = self.palette().highlight().color()
        if self.is_grid():
            rtl = self.layoutDirection() == Qt.LayoutDirection.RightToLeft
            right_edge = at_end != rtl
            x = r.right() + 2 if right_edge else r.left() - 3
            p.fillRect(x, r.top() + 4, 3, r.height() - 8, color)
        else:
            y = r.bottom() if at_end else r.top() - 1
            p.fillRect(r.left(), y, r.width(), 2, color)
        p.end()

    # Context menu and keys ----------------------------------------------------

    def _menu(self, pos) -> None:
        if self.itemAt(pos) is None:
            return
        menu = QMenu(self)
        menu.addAction(tr("btn_replace"), self.replace_selected)
        menu.addAction(tr("btn_remove"), self.remove_selected)
        menu.exec(self.viewport().mapToGlobal(pos))

    def keyPressEvent(self, e) -> None:
        if e.matches(QKeySequence.StandardKey.Delete):
            self.remove_selected()
            return
        super().keyPressEvent(e)
