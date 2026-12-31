"""QR Generator: make QR codes (text, link, Wi-Fi, contact, email, SMS, image) or read them.

Create: the preview redraws as you type. Image mode never uploads on pick: the
user reads the notice and presses Upload, and can delete the upload again for
as long as this window is open (the delete token is kept only in memory), or
later through the copied delete link.

Read: decodes every code in an opened, dropped, pasted or screen-picked image,
offline, and offers actions that fit what each code holds.
"""
from __future__ import annotations

import io
import os
from datetime import datetime

from PIL import Image
from PySide6.QtCore import QBuffer, QStandardPaths, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication, QImage, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QColorDialog, QComboBox, QDialog, QFileDialog, QFrame, QGridLayout,
    QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton,
    QScrollArea, QSizePolicy, QSlider, QSpinBox, QVBoxLayout, QWidget,
)

from core import qr_code
from core.history.manager import get_history_manager
from core.history.models import HistoryItem
from core.i18n import tr
from core.paths import resource_path
from gui.worker import Worker

_AREAS = ("create", "read")
_MODES = ("text", "link", "wifi", "contact", "email", "sms", "image")
_LOGOS = ("videl", "none")
_DOTS = ("square", "rounded")
_FILLS = ("solid", "linear", "radial")
_SECURITY = ("WPA", "WEP", "nopass")
_CONTACT = ("first", "last", "phone", "email", "company", "title", "website", "address")
_IMAGE_FILTER = "Images (*.jpg *.jpeg *.png *.webp *.gif *.bmp *.heic *.heif *.tif *.tiff)"
_READ_FILTER = "Images (*.png *.jpg *.jpeg *.webp *.gif *.bmp *.tif *.tiff *.heic *.heif)"


def _card() -> QFrame:
    f = QFrame()
    f.setObjectName("Card")
    return f


def _section_header(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("TextSecondary")
    lbl.setStyleSheet("font-size: 11px; font-weight: bold; letter-spacing: 1px; margin-bottom: 2px;")
    return lbl


def _muted(text: str = "") -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("TextMuted")
    lbl.setWordWrap(True)
    lbl.setStyleSheet("font-size: 12px;")
    return lbl


def _browse_btn(slot) -> QPushButton:
    btn = QPushButton()
    btn.setObjectName("BrowseBtn")
    btn.clicked.connect(slot)
    return btn


def _segmented(count: int, owner, per_row: int = 0) -> tuple[QFrame, QButtonGroup, list[QPushButton]]:
    """A segmented switch: the app's checkable chips inside one rounded track.

    per_row wraps the chips onto more rows (seven modes don't fit on one).
    """
    per_row = per_row or count
    track = QFrame()
    track.setObjectName("QrSegTrack")
    track.setStyleSheet("QFrame#QrSegTrack { border: 1px solid rgba(127,127,127,70);"
                        " border-radius: 18px; }")
    seg = QGridLayout(track)
    seg.setContentsMargins(3, 3, 3, 3)
    seg.setSpacing(2)
    group = QButtonGroup(owner)
    buttons = []
    for i in range(count):
        btn = QPushButton()
        btn.setObjectName("ChipBtn")
        btn.setCheckable(True)
        btn.setFlat(True)
        btn.setFixedHeight(30)
        btn.setMinimumWidth(96)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        group.addButton(btn, i)
        buttons.append(btn)
        seg.addWidget(btn, i // per_row, i % per_row)
    buttons[0].setChecked(True)
    return track, group, buttons


def _to_qimage(img: Image.Image) -> QImage:
    data = img.convert("RGB").tobytes("raw", "RGB")
    return QImage(data, img.width, img.height, img.width * 3, QImage.Format.Format_RGB888).copy()


def _to_pil(img: QImage) -> Image.Image:
    buf = QBuffer()
    buf.open(QBuffer.OpenModeFlag.ReadWrite)
    img.save(buf, "PNG")
    return Image.open(io.BytesIO(bytes(buf.data())))


class _DropCard(QFrame):
    """The Read card: takes dropped image files or image data."""

    dropped = Signal(object)    # QMimeData

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("Card")
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event) -> None:
        md = event.mimeData()
        if md.hasImage() or md.hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        self.dropped.emit(event.mimeData())
        event.acceptProposedAction()


class QrSection(QScrollArea):
    status_message = Signal(str, bool)
    busy_changed = Signal(bool)

    def __init__(self, settings, parent=None) -> None:
        super().__init__(parent)
        self._settings = settings
        self._colours = self._default_colours()
        self._image_path: str | None = None
        self._upload: dict | None = None        # server reply for the current image
        self._videl_logo = Image.open(resource_path("assets", "videl_logo.png"))
        self._videl_logo.load()
        self._worker: Worker | None = None
        self._last_output: str | None = None
        self._decoded: list[str] | None = None  # last Read result (None = nothing read yet)
        self._region_selector = None
        self._timer = QTimer(self)          # preview redraw, debounced
        self._timer.setSingleShot(True)
        self._timer.setInterval(120)
        self._timer.timeout.connect(self._render_preview)

        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        area_track, self._area_group, self._area_btns = _segmented(len(_AREAS), self)
        self._area_group.idClicked.connect(self._on_area_changed)
        top = QHBoxLayout()
        top.addWidget(area_track)
        top.addStretch(1)
        layout.addLayout(top)

        self._create_box = QWidget()
        cl = QVBoxLayout(self._create_box)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(16)
        cl.addWidget(self._build_content_card())
        cl.addWidget(self._build_look_card())
        cl.addWidget(self._build_preview_card())
        layout.addWidget(self._create_box)
        self._read_card = self._build_read_card()
        layout.addWidget(self._read_card)
        self.setWidget(content)

        self.retranslate_ui()
        self._on_mode_changed()
        self._on_area_changed()

    # ── Cards ────────────────────────────────────────────────────────────────

    def _line(self, lay=None) -> QLineEdit:
        edit = QLineEdit()
        edit.textChanged.connect(self._schedule)
        if lay is not None:
            lay.addWidget(edit)
        return edit

    def _box(self) -> tuple[QWidget, QGridLayout]:
        box = QWidget()
        grid = QGridLayout(box)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        return box, grid

    def _build_content_card(self) -> QFrame:
        card = _card()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(10)
        self._hdr_content = _section_header("")
        lay.addWidget(self._hdr_content)

        track, self._mode_group, self._mode_radios = _segmented(len(_MODES), self, per_row=4)
        row = QHBoxLayout()
        row.addWidget(track)
        row.addStretch(1)
        self._mode_group.idClicked.connect(self._on_mode_changed)
        lay.addLayout(row)

        self._text_edit = QPlainTextEdit()
        self._text_edit.setFixedHeight(90)
        self._text_edit.textChanged.connect(self._schedule)
        lay.addWidget(self._text_edit)
        self._link_edit = self._line(lay)

        # Wi-Fi
        self._wifi_box, g = self._box()
        self._wifi_ssid = self._line()
        self._wifi_pass = self._line()
        self._lbl_ssid, self._lbl_pass, self._lbl_security = QLabel(), QLabel(), QLabel()
        self._wifi_sec = QComboBox()
        self._wifi_sec.addItems(["", "", ""])
        self._wifi_sec.currentIndexChanged.connect(self._schedule)
        self._wifi_hidden = QCheckBox()
        self._wifi_hidden.toggled.connect(self._schedule)
        g.addWidget(self._lbl_ssid, 0, 0)
        g.addWidget(self._wifi_ssid, 0, 1)
        g.addWidget(self._lbl_pass, 0, 2)
        g.addWidget(self._wifi_pass, 0, 3)
        g.addWidget(self._lbl_security, 1, 0)
        g.addWidget(self._wifi_sec, 1, 1)
        g.addWidget(self._wifi_hidden, 1, 2, 1, 2)
        g.setColumnStretch(1, 1)
        g.setColumnStretch(3, 1)
        lay.addWidget(self._wifi_box)

        # Contact: two fields per row
        self._contact_box, g = self._box()
        self._contact = {k: self._line() for k in _CONTACT}
        for i, k in enumerate(_CONTACT):
            g.addWidget(self._contact[k], i // 2, i % 2)
        lay.addWidget(self._contact_box)

        # Email
        self._email_box, g = self._box()
        self._email_to = self._line()
        self._email_subject = self._line()
        self._email_body = QPlainTextEdit()
        self._email_body.setFixedHeight(70)
        self._email_body.textChanged.connect(self._schedule)
        g.addWidget(self._email_to, 0, 0)
        g.addWidget(self._email_subject, 0, 1)
        g.addWidget(self._email_body, 1, 0, 1, 2)
        self._email_hint = _muted()
        g.addWidget(self._email_hint, 2, 0, 1, 2)
        lay.addWidget(self._email_box)

        # SMS
        self._sms_box, g = self._box()
        self._sms_number = self._line()
        self._sms_body = QPlainTextEdit()
        self._sms_body.setFixedHeight(70)
        self._sms_body.textChanged.connect(self._schedule)
        g.addWidget(self._sms_number, 0, 0)
        g.addWidget(self._sms_body, 1, 0)
        lay.addWidget(self._sms_box)

        # Image
        self._image_box = QWidget()
        ib = QVBoxLayout(self._image_box)
        ib.setContentsMargins(0, 0, 0, 0)
        ib.setSpacing(8)
        pick = QHBoxLayout()
        self._image_label = QLabel()
        self._image_label.setObjectName("TextSecondary")
        pick.addWidget(self._image_label, 1)
        self._image_browse = _browse_btn(self._pick_image)
        pick.addWidget(self._image_browse)
        ib.addLayout(pick)
        self._upload_notice = _muted()
        self._upload_notice.setStyleSheet("font-size: 12px; color: #F59E0B;")
        ib.addWidget(self._upload_notice)
        act = QHBoxLayout()
        self._upload_btn = QPushButton()
        self._upload_btn.clicked.connect(self._start_upload)
        act.addWidget(self._upload_btn)
        self._delete_btn = _browse_btn(self._delete_upload)
        act.addWidget(self._delete_btn)
        self._delete_link_btn = _browse_btn(self._copy_delete_link)
        act.addWidget(self._delete_link_btn)
        act.addStretch(1)
        ib.addLayout(act)
        self._upload_status = _muted()
        self._upload_status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        ib.addWidget(self._upload_status)
        self._delete_link_hint = _muted()
        ib.addWidget(self._delete_link_hint)
        lay.addWidget(self._image_box)
        return card

    def _build_look_card(self) -> QFrame:
        card = _card()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(10)
        self._hdr_look = _section_header("")
        lay.addWidget(self._hdr_look)

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)
        self._swatches: dict[str, QPushButton] = {}
        for which in ("dark", "light", "start", "end"):
            btn = QPushButton()
            btn.setFixedSize(64, 26)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, w=which: self._pick_colour(w))
            self._swatches[which] = btn

        # Code colour: Solid shows one swatch; Linear/Radial show Start and End (+ Angle).
        self._lbl_dark = QLabel()
        fill_track, self._fill_group, self._fill_btns = _segmented(len(_FILLS), self)
        self._fill_group.idClicked.connect(self._on_fill_changed)
        grid.addWidget(self._lbl_dark, 0, 0)
        grid.addWidget(fill_track, 0, 1, 1, 2, Qt.AlignmentFlag.AlignLeft)
        colours = QHBoxLayout()
        colours.setSpacing(8)
        colours.addWidget(self._swatches["dark"])
        self._lbl_start, self._lbl_end, self._lbl_angle = QLabel(), QLabel(), QLabel()
        for w in (self._lbl_start, self._swatches["start"], self._lbl_end, self._swatches["end"]):
            colours.addWidget(w)
        colours.addSpacing(10)
        self._angle_slider = QSlider(Qt.Orientation.Horizontal)
        self._angle_slider.setRange(0, 359)
        self._angle_slider.setFixedWidth(140)
        self._angle_spin = QSpinBox()
        self._angle_spin.setRange(0, 359)
        self._angle_spin.setSuffix("\u00b0")
        self._angle_slider.valueChanged.connect(self._angle_spin.setValue)
        self._angle_spin.valueChanged.connect(self._angle_slider.setValue)
        self._angle_spin.valueChanged.connect(self._schedule_soon)
        self._angle_spin.setValue(qr_code.DEFAULT_ANGLE)
        for w in (self._lbl_angle, self._angle_slider, self._angle_spin):
            colours.addWidget(w)
        colours.addStretch(1)
        grid.addLayout(colours, 1, 1, 1, 3)

        self._lbl_light = QLabel()
        self._reset_btn = _browse_btn(self._reset_colours)
        grid.addWidget(self._lbl_light, 2, 0)
        grid.addWidget(self._swatches["light"], 2, 1)
        grid.addWidget(self._reset_btn, 2, 2, Qt.AlignmentFlag.AlignLeft)

        self._lbl_logo = QLabel()
        logo_track, self._logo_group, self._logo_btns = _segmented(len(_LOGOS), self)
        self._logo_group.idClicked.connect(self._schedule)
        grid.addWidget(self._lbl_logo, 3, 0)
        grid.addWidget(logo_track, 3, 1, 1, 2, Qt.AlignmentFlag.AlignLeft)
        self._lbl_dots = QLabel()
        dots_track, self._dots_group, self._dots_btns = _segmented(len(_DOTS), self)
        self._dots_group.idClicked.connect(self._schedule)
        grid.addWidget(self._lbl_dots, 4, 0)
        grid.addWidget(dots_track, 4, 1, 1, 2, Qt.AlignmentFlag.AlignLeft)
        grid.setColumnStretch(3, 1)
        lay.addLayout(grid)

        self._contrast_warn = _muted()
        self._contrast_warn.setStyleSheet("font-size: 12px; color: #F59E0B;")
        lay.addWidget(self._contrast_warn)
        self._on_fill_changed()
        return card

    def _build_preview_card(self) -> QFrame:
        card = _card()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(10)
        self._hdr_preview = _section_header("")
        lay.addWidget(self._hdr_preview)
        self._preview = QLabel()
        self._preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._preview.setMinimumHeight(300)
        self._preview.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self._preview.setObjectName("TextMuted")
        lay.addWidget(self._preview)
        row = QHBoxLayout()
        self._lbl_size = QLabel()
        row.addWidget(self._lbl_size)
        self._size_combo = QComboBox()
        for s in qr_code.SIZES:
            self._size_combo.addItem(str(s), s)
        self._size_combo.setCurrentIndex(qr_code.SIZES.index(1024))
        row.addWidget(self._size_combo)
        row.addStretch(1)
        self._copy_btn = _browse_btn(self._copy)
        row.addWidget(self._copy_btn)
        self._svg_btn = _browse_btn(self._save_svg)
        row.addWidget(self._svg_btn)
        self._open_btn = _browse_btn(self._open_folder)
        self._open_btn.setVisible(False)
        row.addWidget(self._open_btn)
        lay.addLayout(row)
        return card

    def _build_read_card(self) -> QFrame:
        card = _DropCard()
        card.dropped.connect(self._read_mime)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(10)
        self._hdr_read = _section_header("")
        lay.addWidget(self._hdr_read)
        zone = QFrame()
        zone.setObjectName("QrDropZone")
        zone.setStyleSheet("QFrame#QrDropZone { border: 1px dashed rgba(127,127,127,110);"
                           " border-radius: 10px; }")
        zl = QVBoxLayout(zone)
        zl.setContentsMargins(16, 18, 16, 18)
        zl.setSpacing(10)
        self._read_hint = QLabel()
        self._read_hint.setObjectName("TextSecondary")
        self._read_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._read_hint.setWordWrap(True)
        zl.addWidget(self._read_hint)
        btns = QHBoxLayout()
        btns.addStretch(1)
        self._read_open_btn = QPushButton()
        self._read_open_btn.clicked.connect(self._read_open_file)
        btns.addWidget(self._read_open_btn)
        self._read_screen_btn = _browse_btn(self._read_from_screen)
        btns.addWidget(self._read_screen_btn)
        btns.addStretch(1)
        zl.addLayout(btns)
        lay.addWidget(zone)
        self._results = QVBoxLayout()
        self._results.setSpacing(10)
        lay.addLayout(self._results)
        return card

    # ── State ────────────────────────────────────────────────────────────────

    def _area(self) -> str:
        return _AREAS[max(0, self._area_group.checkedId())]

    def _mode(self) -> str:
        return _MODES[max(0, self._mode_group.checkedId())]

    def _payload(self) -> str:
        mode = self._mode()
        if mode == "text":
            return self._text_edit.toPlainText()
        if mode == "link":
            return qr_code.normalize_link(self._link_edit.text())
        if mode == "wifi":
            return qr_code.wifi_payload(self._wifi_ssid.text(), self._wifi_pass.text(),
                                        _SECURITY[self._wifi_sec.currentIndex()], self._wifi_hidden.isChecked())
        if mode == "contact":
            return qr_code.vcard_payload(**{k: e.text() for k, e in self._contact.items()})
        if mode == "email":
            return qr_code.email_payload(self._email_to.text(), self._email_subject.text(),
                                         self._email_body.toPlainText())
        if mode == "sms":
            return qr_code.sms_payload(self._sms_number.text(), self._sms_body.toPlainText())
        return self._upload["url"] if self._upload else ""

    def _empty_hint(self) -> str:
        """Why there is no code yet, for the current mode."""
        return tr({"image": "qr_upload_first", "wifi": "qr_need_wifi", "contact": "qr_need_contact",
                   "email": "qr_need_email", "sms": "qr_need_sms"}.get(self._mode(), "qr_preview_empty"))

    def _logo(self) -> Image.Image | None:
        return self._videl_logo if _LOGOS[max(0, self._logo_group.checkedId())] == "videl" else None

    def _rounded(self) -> bool:
        return _DOTS[max(0, self._dots_group.checkedId())] == "rounded"

    def _gradient(self) -> qr_code.Gradient | None:
        kind = _FILLS[max(0, self._fill_group.checkedId())]
        if kind == "solid":
            return None
        c = self._colours
        return qr_code.Gradient(kind, c["start"], c["end"], self._angle_spin.value())

    def _look(self) -> dict:
        """Keyword arguments shared by render and to_svg."""
        return {"dark": self._colours["dark"], "light": self._colours["light"], "logo": self._logo(),
                "rounded": self._rounded(), "gradient": self._gradient()}

    def _render(self, size: int) -> Image.Image | None:
        """The code, or None when there's nothing to draw."""
        text = self._payload()
        if not text.strip():
            return None
        return qr_code.render(text, size, **self._look())

    def _schedule(self, *_args) -> None:
        self._timer.start()

    def _schedule_soon(self, *_args) -> None:
        """Throttle, not debounce: a colour or angle drag redraws every 120 ms while it moves."""
        if not self._timer.isActive():
            self._timer.start()

    def _render_preview(self) -> None:
        self._open_btn.setVisible(False)
        self._wifi_pass.setEnabled(_SECURITY[self._wifi_sec.currentIndex()] != "nopass")
        try:
            # Render at the preview's real pixel size, so nothing is rescaled
            # (a rescale made the logo edge jagged with square dots).
            dpr = self._preview.devicePixelRatioF()
            img = self._render(round(300 * dpr))
        except qr_code.QrTooLong:
            img = None
            self._preview.setPixmap(QPixmap())
            self._preview.setText(tr("qr_too_long"))
        else:
            if img is None:
                self._preview.setPixmap(QPixmap())
                self._preview.setText(self._empty_hint())
            else:
                pix = QPixmap.fromImage(_to_qimage(img))
                pix.setDevicePixelRatio(dpr)
                self._preview.setPixmap(pix)
        self._copy_btn.setEnabled(img is not None)
        self._svg_btn.setEnabled(img is not None)

    def _on_area_changed(self, *_args) -> None:
        read = self._area() == "read"
        self._create_box.setVisible(not read)
        self._read_card.setVisible(read)

    def _on_mode_changed(self, *_args) -> None:
        mode = self._mode()
        self._text_edit.setVisible(mode == "text")
        self._link_edit.setVisible(mode == "link")
        self._wifi_box.setVisible(mode == "wifi")
        self._contact_box.setVisible(mode == "contact")
        self._email_box.setVisible(mode == "email")
        self._sms_box.setVisible(mode == "sms")
        self._image_box.setVisible(mode == "image")
        self._sync_upload_ui()
        self._render_preview()

    def _sync_upload_ui(self) -> None:
        busy = self._worker is not None
        self._upload_btn.setEnabled(bool(self._image_path) and not self._upload and not busy)
        self._delete_btn.setVisible(bool(self._upload))
        self._delete_btn.setEnabled(not busy)
        self._delete_link_btn.setVisible(bool(self._upload))
        self._delete_link_hint.setVisible(bool(self._upload))
        self._image_browse.setEnabled(not busy)

    # ── Image upload ─────────────────────────────────────────────────────────

    def _pick_image(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, tr("qr_mode_image"), "", _IMAGE_FILTER)
        if not path:
            return
        self._image_path = path
        self._upload = None
        self._image_label.setText(os.path.basename(path))
        self._upload_status.setText("")
        self._sync_upload_ui()
        self._render_preview()

    def _run(self, fn, on_done) -> None:
        self.busy_changed.emit(True)
        self._worker = Worker(fn)
        self._worker.signals.result.connect(on_done)
        self._worker.signals.error.connect(self._on_share_error)
        self._worker.finished.connect(self._on_worker_finished)
        self._worker.start()
        self._sync_upload_ui()

    def _on_worker_finished(self) -> None:
        self._worker = None
        self.busy_changed.emit(False)
        self._sync_upload_ui()

    def _start_upload(self) -> None:
        if not self._image_path or self._worker is not None:
            return
        path = self._image_path
        self._upload_status.setText(tr("qr_uploading"))
        self._run(lambda: qr_code.upload_image(path), self._on_uploaded)

    def _on_uploaded(self, reply: dict) -> None:
        self._upload = reply
        try:
            until = datetime.fromisoformat(reply["expires_at"].replace("Z", "+00:00")).strftime("%Y-%m-%d")
        except (KeyError, ValueError):
            until = ""
        self._upload_status.setText(tr("qr_uploaded").format(url=reply["url"], date=until))
        self._render_preview()

    def _copy_delete_link(self) -> None:
        if self._upload:
            QGuiApplication.clipboard().setText(qr_code.delete_link(self._upload))
            self.status_message.emit(tr("qr_delete_link_copied"), False)

    def _delete_upload(self) -> None:
        if not self._upload or self._worker is not None:
            return
        up = self._upload
        self._run(lambda: qr_code.delete_image(up["id"], up["delete_token"]), self._on_deleted)

    def _on_deleted(self, _result) -> None:
        self._upload = None
        self._upload_status.setText(tr("qr_deleted"))
        self._render_preview()

    def _on_share_error(self, err: tuple) -> None:
        _cls, msg, _tb = err
        key = f"qr_err_{msg}" if msg in ("too_large", "unsupported", "rate_limited", "offline") else "qr_err_failed"
        self._upload_status.setText(tr(key))
        self.status_message.emit(tr(key), True)

    # ── Look ─────────────────────────────────────────────────────────────────

    @staticmethod
    def _default_colours() -> dict[str, str]:
        return {"dark": qr_code.DEFAULT_DARK, "light": qr_code.DEFAULT_LIGHT,
                "start": qr_code.DEFAULT_START, "end": qr_code.DEFAULT_END}

    def _paint_swatches(self) -> None:
        for which, btn in self._swatches.items():
            colour = self._colours[which]
            btn.setStyleSheet(f"background: {colour}; border: 1px solid #888; border-radius: 6px;")
            btn.setToolTip(colour)
        self._contrast_warn.setVisible(
            qr_code.hard_to_scan(self._colours["dark"], self._colours["light"], self._gradient()))

    def _on_fill_changed(self, *_args) -> None:
        kind = _FILLS[max(0, self._fill_group.checkedId())]
        self._swatches["dark"].setVisible(kind == "solid")
        for w in (self._lbl_start, self._swatches["start"], self._lbl_end, self._swatches["end"]):
            w.setVisible(kind != "solid")
        for w in (self._lbl_angle, self._angle_slider, self._angle_spin):
            w.setVisible(kind == "linear")
        self._paint_swatches()
        self._schedule()

    def _set_colour(self, which: str, colour: str) -> None:
        if self._colours[which] != colour:
            self._colours[which] = colour
            self._paint_swatches()
            self._schedule_soon()

    def _pick_colour(self, which: str) -> None:
        """The code redraws live while the user drags in the dialog; Cancel puts the old colour back."""
        old = self._colours[which]
        label = {"dark": self._lbl_dark, "light": self._lbl_light,
                 "start": self._lbl_start, "end": self._lbl_end}[which].text()
        dlg = QColorDialog(QColor(old), self)
        dlg.setWindowTitle(label)
        dlg.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog)  # native one sends no live changes
        dlg.currentColorChanged.connect(lambda c: self._set_colour(which, c.name().upper()))
        accepted = dlg.exec() == QDialog.DialogCode.Accepted
        self._set_colour(which, dlg.currentColor().name().upper() if accepted else old)
        dlg.deleteLater()

    def _reset_colours(self) -> None:
        self._colours = self._default_colours()
        self._angle_spin.setValue(qr_code.DEFAULT_ANGLE)
        self._paint_swatches()
        self._schedule()

    # ── Export ───────────────────────────────────────────────────────────────

    def _full_image(self) -> Image.Image | None:
        try:
            img = self._render(self._size_combo.currentData())
        except qr_code.QrTooLong:
            self.status_message.emit(tr("qr_too_long"), True)
            return None
        if img is None:
            self.status_message.emit(self._empty_hint(), True)
        return img

    def _ask_path(self, name: str, title_key: str, filt: str) -> str:
        folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation)
        path, _ = QFileDialog.getSaveFileName(self, tr(title_key), os.path.join(folder, name), filt)
        ext = os.path.splitext(name)[1]
        if path and not path.lower().endswith(ext):
            path += ext
        return path

    def _saved(self, path: str) -> None:
        self._last_output = path
        self._open_btn.setVisible(True)
        self.status_message.emit(tr("qr_saved").format(path=os.path.basename(path)), False)
        get_history_manager().add_item(HistoryItem(
            task_type="qr", file_name=os.path.basename(path), file_path=path, status="success"))

    def trigger_primary_action(self) -> None:
        if self._area() == "read":
            self.status_message.emit(tr("qr_read_save_hint"), True)
            return
        img = self._full_image()
        if img is None:
            return
        path = self._ask_path("videl-qr.png", "action_save_qr", "PNG (*.png)")
        if not path:
            return
        try:
            img.save(path, "PNG")
        except OSError as exc:
            self.status_message.emit(str(exc), True)
            return
        self._saved(path)

    def _save_svg(self) -> None:
        text = self._payload()
        if not text.strip():
            self.status_message.emit(self._empty_hint(), True)
            return
        try:
            svg = qr_code.to_svg(text, self._size_combo.currentData(), **self._look())
        except qr_code.QrTooLong:
            self.status_message.emit(tr("qr_too_long"), True)
            return
        path = self._ask_path("videl-qr.svg", "qr_save_svg", "SVG (*.svg)")
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(svg)
        except OSError as exc:
            self.status_message.emit(str(exc), True)
            return
        self._saved(path)

    def _copy(self) -> None:
        img = self._full_image()
        if img is not None:
            QGuiApplication.clipboard().setImage(_to_qimage(img))
            self.status_message.emit(tr("qr_copied"), False)

    def _open_folder(self) -> None:
        if not self._last_output:
            return
        import subprocess
        import sys
        if sys.platform == "win32":
            subprocess.Popen(["explorer", "/select,", os.path.normpath(self._last_output)])
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(self._last_output)))

    # ── Read ─────────────────────────────────────────────────────────────────

    def _read_open_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, tr("qr_read_open"), "", _READ_FILTER)
        if path:
            self._read_path(path)

    def _read_path(self, path: str) -> None:
        try:
            import pillow_heif  # iPhone photos and screenshots
            pillow_heif.register_heif_opener()
        except ImportError:
            pass
        try:
            with Image.open(path) as im:
                im.load()
                self._read_image(im)
        except OSError:
            self._show_results([], tr("qr_read_bad_image"))

    def _read_mime(self, md) -> None:
        if md.hasImage():
            img = md.imageData()
            if isinstance(img, QImage) and not img.isNull():
                self._read_image(_to_pil(img))
                return
        for url in md.urls() if md.hasUrls() else []:
            if url.isLocalFile():
                self._read_path(url.toLocalFile())
                return
        self._show_results([], tr("qr_read_bad_image"))

    def paste_screenshot(self) -> None:
        """MainWindow's Ctrl+V outside a text field lands here; only Read uses it."""
        if self._area() == "read":
            self._read_mime(QGuiApplication.clipboard().mimeData())

    def _read_from_screen(self) -> None:
        if self._region_selector is not None:
            return
        from gui.widgets.region_selector import RegionSelector
        selector = RegionSelector(tr("qr_read_drag_hint"))
        self._region_selector = selector     # held, or it is garbage-collected mid-drag

        def done(_rect, image) -> None:
            self._region_selector = None
            self._read_image(_to_pil(image))

        def cancelled() -> None:
            self._region_selector = None

        selector.selected.connect(done)
        selector.cancelled.connect(cancelled)
        # Let the button's own release land before the overlay appears.
        QTimer.singleShot(60, selector.start)

    def _read_image(self, img: Image.Image) -> None:
        QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            found = qr_code.decode(img)
        except Exception:                   # zxing-cpp missing or the image is unusable
            found = None
        finally:
            QGuiApplication.restoreOverrideCursor()
        if found is None:
            self._decoded = None
            self._show_results([], tr("qr_read_bad_image"))
        else:
            self._decoded = found
            self._show_results(found)

    def _show_results(self, found: list[str], message: str = "") -> None:
        while self._results.count():
            item = self._results.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        if not found:
            lbl = _muted(message or tr("qr_read_none"))
            lbl.setStyleSheet("font-size: 12px; color: #F59E0B;")
            self._results.addWidget(lbl)
            return
        for text in found:
            self._results.addWidget(self._result_card(text))

    def _result_card(self, text: str) -> QFrame:
        info = qr_code.parse_payload(text)
        kind = info["type"]
        card = QFrame()
        card.setObjectName("QrResult")
        card.setStyleSheet("QFrame#QrResult { border: 1px solid rgba(127,127,127,70); border-radius: 10px; }")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(6)
        title = QLabel(tr(f"qr_kind_{kind}"))
        title.setStyleSheet("font-weight: bold;")
        lay.addWidget(title)

        details = {
            "wifi": tr("qr_read_wifi").format(ssid=info.get("ssid", ""),
                                              security=info.get("security", "")),
            "contact": info.get("name", ""),
            "email": info.get("address", ""),
            "sms": "\n".join(v for v in (info.get("number", ""), info.get("message", "")) if v),
            "tel": info.get("number", ""),
        }.get(kind, "")
        if details:
            d = QLabel(details)
            d.setWordWrap(True)
            d.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            lay.addWidget(d)
        body = _muted(text)
        body.setObjectName("TextSecondary")
        body.setTextFormat(Qt.TextFormat.PlainText)
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(body)

        row = QHBoxLayout()
        row.setSpacing(8)

        def add(key: str, slot, primary: bool = False) -> None:
            btn = QPushButton(tr(key))
            if not primary:
                btn.setObjectName("BrowseBtn")
            btn.clicked.connect(slot)
            row.addWidget(btn)

        if kind == "url":
            add("qr_act_open_link", lambda: QDesktopServices.openUrl(QUrl(info["url"])), primary=True)
        elif kind == "email":
            add("qr_act_open_email", lambda: QDesktopServices.openUrl(QUrl(text.strip())), primary=True)
        elif kind == "wifi" and info.get("password"):
            add("qr_act_copy_password", lambda: self._copy_text(info["password"]), primary=True)
        add("qr_act_copy_text", lambda: self._copy_text(text))
        row.addStretch(1)
        lay.addLayout(row)
        return card

    def _copy_text(self, text: str) -> None:
        QGuiApplication.clipboard().setText(text)
        self.status_message.emit(tr("qr_read_copied"), False)

    # ── Localisation ─────────────────────────────────────────────────────────

    def retranslate_ui(self) -> None:
        for btn, a in zip(self._area_btns, _AREAS):
            btn.setText(tr(f"qr_area_{a}"))
        self._hdr_content.setText(tr("qr_hdr_content"))
        for rb, m in zip(self._mode_radios, _MODES):
            rb.setText(tr(f"qr_mode_{m}"))
        self._text_edit.setPlaceholderText(tr("qr_text_placeholder"))
        self._link_edit.setPlaceholderText(tr("qr_link_placeholder"))
        self._lbl_ssid.setText(tr("qr_wifi_ssid"))
        self._lbl_pass.setText(tr("qr_wifi_password"))
        self._lbl_security.setText(tr("qr_wifi_security"))
        for i, key in enumerate(("qr_wifi_sec_wpa", "qr_wifi_sec_wep", "qr_wifi_sec_none")):
            self._wifi_sec.setItemText(i, tr(key))
        self._wifi_hidden.setText(tr("qr_wifi_hidden"))
        for k, edit in self._contact.items():
            edit.setPlaceholderText(tr(f"qr_vc_{k}"))
        self._email_to.setPlaceholderText(tr("qr_email_to"))
        self._email_subject.setPlaceholderText(tr("qr_email_subject"))
        self._email_body.setPlaceholderText(tr("qr_message"))
        self._email_hint.setText(tr("qr_email_hint"))
        self._sms_number.setPlaceholderText(tr("qr_sms_number"))
        self._sms_body.setPlaceholderText(tr("qr_message"))
        if not self._image_path:
            self._image_label.setText(tr("qr_no_image"))
        self._image_browse.setText(tr("btn_browse"))
        self._upload_notice.setText(tr("qr_upload_notice"))
        self._upload_btn.setText(tr("qr_upload_btn"))
        self._delete_btn.setText(tr("qr_delete_btn"))
        self._delete_link_btn.setText(tr("qr_delete_link_btn"))
        self._delete_link_hint.setText(tr("qr_delete_link_hint"))
        self._hdr_look.setText(tr("qr_hdr_look"))
        self._lbl_dark.setText(tr("qr_colour_code"))
        self._lbl_light.setText(tr("qr_colour_bg"))
        for btn, k in zip(self._fill_btns, _FILLS):
            btn.setText(tr(f"qr_fill_{k}"))
        self._lbl_start.setText(tr("qr_grad_start"))
        self._lbl_end.setText(tr("qr_grad_end"))
        self._lbl_angle.setText(tr("qr_grad_angle"))
        self._reset_btn.setText(tr("qr_reset_colours"))
        self._lbl_logo.setText(tr("qr_logo"))
        for btn, k in zip(self._logo_btns, _LOGOS):
            btn.setText(tr(f"qr_logo_{k}"))
        self._lbl_dots.setText(tr("qr_dots"))
        for btn, k in zip(self._dots_btns, _DOTS):
            btn.setText(tr(f"qr_dots_{k}"))
        self._contrast_warn.setText(tr("qr_warn_contrast"))
        self._hdr_preview.setText(tr("qr_hdr_preview"))
        self._lbl_size.setText(tr("qr_size"))
        self._copy_btn.setText(tr("qr_copy"))
        self._svg_btn.setText(tr("qr_save_svg"))
        self._open_btn.setText(tr("pa_open_folder"))
        self._hdr_read.setText(tr("qr_hdr_read"))
        self._read_hint.setText(tr("qr_read_hint"))
        self._read_open_btn.setText(tr("qr_read_open"))
        self._read_screen_btn.setText(tr("btn_pick_screen"))
        if self._decoded is not None:
            self._show_results(self._decoded)
        self._render_preview()
