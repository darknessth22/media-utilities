"""gui/widgets/file_batch.py: the shared batch list (order, Replace, views, thumbnails)."""
from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402


@pytest.fixture(scope="module")
def app():
    yield QApplication.instance() or QApplication([])


@pytest.fixture()
def batch(app):
    from gui.widgets.file_batch import FileBatch

    w = FileBatch(None, "", None)
    w.add_paths(["a", "b", "c", "d", "e"])
    yield w
    w.deleteLater()


def test_add_dedupes_and_keeps_order(batch):
    batch.add_paths(["b", "f"])
    assert batch.paths() == ["a", "b", "c", "d", "e", "f"]


@pytest.mark.parametrize("rows,dest,expected", [
    ([0], 3, ["b", "c", "a", "d", "e"]),       # forward: lands before old row 3
    ([4], 0, ["e", "a", "b", "c", "d"]),       # to the front
    ([1, 3], 5, ["a", "c", "e", "b", "d"]),    # several, to the end, in their order
    ([2], 2, ["a", "b", "c", "d", "e"]),       # onto itself: no change
])
def test_move_rows(batch, rows, dest, expected):
    moved = {batch.item(r).text() for r in rows}
    batch.move_rows(rows, dest)
    assert batch.paths() == expected
    assert {i.text() for i in batch.selectedItems()} == moved  # still selected after the move


def test_replace_keeps_position(batch):
    batch.replace_at(2, "z")
    assert batch.paths() == ["a", "b", "z", "d", "e"]
    assert batch.item(2).toolTip() == "z"


def test_view_toggle_is_shared_and_reorder_stays_row_based(batch):
    from gui.widgets.file_batch import FileBatch

    other = FileBatch(None, "", None)
    batch.set_view("grid")
    assert batch.is_grid() and other.is_grid()
    # IconMode defaults to free placement; Static keeps drops as row moves.
    assert batch.movement() == batch.Movement.Static
    batch.set_view("list")
    assert not batch.is_grid() and not other.is_grid()
    other.deleteLater()


def test_thumbnail_of_an_image(app, tmp_path):
    from PIL import Image

    from gui.widgets.file_batch import THUMB_PX, _square, make_thumbnail

    p = str(tmp_path / "wide.png")
    Image.new("RGB", (800, 200), (10, 200, 10)).save(p)
    img = make_thumbnail(p)
    assert not img.isNull() and max(img.width(), img.height()) <= THUMB_PX
    sq = _square(img)
    assert (sq.width(), sq.height()) == (THUMB_PX, THUMB_PX)
    assert make_thumbnail(str(tmp_path / "missing.png")).isNull()


def test_grid_drop_reorders_by_tile_half(batch):
    """A drop on the right half of a tile lands after it, the left half before it."""
    from PySide6.QtCore import QMimeData, QPointF, Qt
    from PySide6.QtGui import QDropEvent

    class _Drop(QDropEvent):
        def source(self):  # an internal drag: Qt reports the list itself
            return batch

    batch.set_view("grid")
    batch.resize(700, 300)
    batch.show()
    QApplication.processEvents()

    def drop_on(row, right):
        r = batch.visualItemRect(batch.item(row))
        x = r.right() - 5 if right else r.left() + 5
        # A real drag from the list offers Copy | Move (DragDrop mode keeps Copy).
        e = _Drop(QPointF(x, r.center().y()),
                  Qt.DropAction.MoveAction | Qt.DropAction.CopyAction, QMimeData(),
                  Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        batch.dropEvent(e)
        return e

    batch.clearSelection()
    batch.item(0).setSelected(True)
    e = drop_on(3, right=True)
    assert batch.paths() == ["b", "c", "d", "a", "e"]
    action = e.dropAction()
    assert action == Qt.DropAction.CopyAction  # so Qt does not delete the rows
    batch.clearSelection()
    batch.item(4).setSelected(True)
    drop_on(0, right=False)
    assert batch.paths() == ["e", "b", "c", "d", "a"]
    batch.set_view("list")
