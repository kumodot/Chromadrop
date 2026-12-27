"""
Chromadrop panel for Qt hosts (Houdini, 3ds Max). PySide6 with a PySide2 fallback.

The host passes an object with:
  name            "Houdini" / "3ds Max"
  spaces          [(key, label)] color spaces for host actions, first one is the default
  actions         [(label, tooltip, function(panel))]
  formats         first copy format shown
  start_dir()     folder for the file dialogs
  drop_card(panel, qimage)   optional: put the card in the scene, returns the status text
  convert(rgb)    optional: 0-255 sRGB -> scene values. With it, "Values in" is hidden
"""
import os

try:
    from PySide6 import QtCore, QtGui, QtWidgets
except ImportError:
    from PySide2 import QtCore, QtGui, QtWidgets

try:
    from . import chromadrop_core as core
except ImportError:
    import chromadrop_core as core

Qt = QtCore.Qt
ACCENT = "#e0a33a"
STYLE = """
QWidget#chromadrop{background:#1b1d21;color:#e8e6e1}
#chromadrop QLabel{color:#a4a7ad;background:transparent}
#chromadrop QPushButton{background:#23262b;border:1px solid #2f333a;border-radius:5px;padding:5px 9px;color:#e8e6e1}
#chromadrop QPushButton:hover{border-color:#6d7178}
#chromadrop QPushButton:disabled{color:#6d7178}
#chromadrop QPushButton:checked{color:#e0a33a;border-color:#e0a33a;background:#2a2415}
#chromadrop QPushButton[primary="true"]{background:#e0a33a;border-color:#e0a33a;color:#1a1307;font-weight:600}
#chromadrop QLineEdit,#chromadrop QComboBox,#chromadrop QSpinBox{background:#23262b;border:1px solid #2f333a;border-radius:5px;padding:4px 6px;color:#e8e6e1}
#chromadrop QListWidget{background:#141518;border:1px solid #2f333a;border-radius:6px;color:#e8e6e1;outline:0}
#chromadrop QListWidget::item:selected{background:#2a2415;color:#e8e6e1}
#chromadrop QSplitter::handle{background:#2f333a}
"""


def qcolor(rgb):
    return QtGui.QColor(rgb[0], rgb[1], rgb[2])


def _pos(event):
    return event.position() if hasattr(event, "position") else event.localPos()


def paint_gradient(p, rect, stops):
    g = QtGui.QLinearGradient(rect.left(), 0, rect.right(), 0)
    for pos, rgb in stops:
        g.setColorAt(pos, qcolor(rgb))
    p.fillRect(rect, g)


def render_card(pal, image=None, dark=True):
    """Palette card as a QImage."""
    w, h, ops = core.card(pal, (image.width(), image.height()) if image is not None else None, dark)
    out = QtGui.QImage(w, h, QtGui.QImage.Format_RGB32)
    p = QtGui.QPainter(out)
    p.setRenderHints(QtGui.QPainter.Antialiasing | QtGui.QPainter.SmoothPixmapTransform | QtGui.QPainter.TextAntialiasing)
    for op in ops:
        if op[0] == "rect":
            p.fillRect(QtCore.QRect(*op[1:5]), qcolor(op[5]))
        elif op[0] == "image":
            p.drawImage(QtCore.QRect(*op[1:5]), image)
        elif op[0] == "gradient":
            paint_gradient(p, QtCore.QRect(*op[1:5]), op[5])
        else:
            _, x, y, size, text, rgb, bold, right = op
            f = QtGui.QFont("Segoe UI")
            f.setPixelSize(size)
            f.setBold(bold)
            p.setFont(f)
            p.setPen(qcolor(rgb))
            box = QtCore.QRect(x - 900 if right else x, y, 900, int(size * 1.5))
            p.drawText(box, int(Qt.AlignRight if right else Qt.AlignLeft) if not hasattr(Qt.AlignLeft, "value")
                       else (Qt.AlignRight if right else Qt.AlignLeft), text)
    p.end()
    return out


class ImageView(QtWidgets.QWidget):
    """The image with pins, or with the gradient line."""

    def __init__(self, panel):
        QtWidgets.QWidget.__init__(self)
        self.panel, self.pix, self.drag, self.moved = panel, None, None, False
        self.setMinimumHeight(140)
        self.setMouseTracking(True)

    def rect_of_image(self):
        if self.pix is None:
            return QtCore.QRectF()
        s = min(self.width() / float(self.pix.width()), self.height() / float(self.pix.height()))
        w, h = self.pix.width() * s, self.pix.height() * s
        return QtCore.QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)

    def to_uv(self, pt):
        r = self.rect_of_image()
        return (min(.9999, max(0, (pt.x() - r.left()) / r.width())), min(.9999, max(0, (pt.y() - r.top()) / r.height())))

    def to_pt(self, uv):
        r = self.rect_of_image()
        return QtCore.QPointF(r.left() + uv[0] * r.width(), r.top() + uv[1] * r.height())

    def pin_at(self, pt):
        for c in reversed(self.panel.pal.colors):
            if c.u is not None and (self.to_pt((c.u, c.v)) - pt).manhattanLength() < 14:
                return c

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.fillRect(self.rect(), QtGui.QColor("#141518"))
        p.setRenderHints(QtGui.QPainter.Antialiasing | QtGui.QPainter.SmoothPixmapTransform)
        if self.pix is None:
            p.setPen(QtGui.QColor("#6d7178"))
            p.drawText(self.rect(), Qt.AlignCenter, "Drop an image or a .cdrop file here\nor use Open")
            return
        p.drawPixmap(self.rect_of_image(), self.pix, QtCore.QRectF(self.pix.rect()))
        pn = self.panel
        if pn.grad_mode():
            if pn.line:
                a, b = self.to_pt(pn.line[0]), self.to_pt(pn.line[1])
                p.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0, 160), 5))
                p.drawLine(a, b)
                p.setPen(QtGui.QPen(Qt.white, 2))
                p.drawLine(a, b)
                for pt, stop in ((a, pn.pal.stops[:1]), (b, pn.pal.stops[-1:])):
                    p.setBrush(qcolor(stop[0][1]) if stop else QtGui.QColor("#888"))
                    p.drawEllipse(pt, 7, 7)
            return
        f = p.font()
        f.setPixelSize(10)
        f.setBold(True)
        p.setFont(f)
        for i, c in enumerate(pn.pal.colors):
            if c.u is None:
                continue
            pt = self.to_pt((c.u, c.v))
            p.setPen(QtGui.QPen(QtGui.QColor(ACCENT) if i == pn.current() else Qt.white, 2, Qt.DashLine if c.auto else Qt.SolidLine))
            p.setBrush(qcolor(c.rgb))
            p.drawEllipse(pt, 10, 10)
            p.setPen(qcolor(core.ink(c.rgb)))
            p.drawText(QtCore.QRectF(pt.x() - 10, pt.y() - 10, 20, 20), Qt.AlignCenter, str(i + 1))

    def mousePressEvent(self, e):
        if self.pix is None:
            return
        pn, pt = self.panel, _pos(e)
        if e.button() == Qt.RightButton:
            c = self.pin_at(pt)
            if c and not pn.grad_mode():
                pn.remove(c)
            return
        if e.button() != Qt.LeftButton:
            return
        uv = self.to_uv(pt)
        if pn.grad_mode():
            self.drag = None
            if pn.line:
                for k in (0, 1):
                    if (self.to_pt(pn.line[k]) - pt).manhattanLength() < 14:
                        self.drag = k
            if self.drag is None:
                pn.line, self.drag = [uv, uv], 1
            return
        c = self.pin_at(pt)
        if c is None:
            c = core.Color(core.sample(pn.img, uv[0], uv[1]), u=uv[0], v=uv[1])
            pn.pal.colors.append(c)
            pn.refresh()
        self.drag, self.moved = c, False
        pn.select(c)

    def mouseMoveEvent(self, e):
        if self.drag is None:
            return
        pn, uv = self.panel, self.to_uv(_pos(e))
        if pn.grad_mode():
            pn.line[self.drag] = uv
            pn.update_gradient()
        else:
            c = self.drag
            c.u, c.v, c.auto, c.weight, self.moved = uv[0], uv[1], False, None, True
            c.rgb = core.sample(pn.img, uv[0], uv[1])
            pn.refresh()

    def mouseReleaseEvent(self, e):
        pn = self.panel
        if self.drag is not None and pn.grad_mode() and pn.line:
            if (self.to_pt(pn.line[0]) - self.to_pt(pn.line[1])).manhattanLength() < 6:
                pn.line, pn.pal.stops = None, []
                pn.refresh()
        self.drag = None


class GradientBar(QtWidgets.QWidget):
    def __init__(self, panel):
        QtWidgets.QWidget.__init__(self)
        self.panel = panel
        self.setFixedHeight(24)      # fixed, so the panel never jumps when a gradient appears

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        stops = self.panel.pal.gradient()
        if len(stops) > 1:
            paint_gradient(p, self.rect(), stops)
            if self.panel.pal.stops:
                p.setPen(QtGui.QPen(Qt.white, 1))
                for pos, _rgb in stops:
                    x = int(pos * (self.width() - 1))
                    p.drawLine(x, self.height() - 6, x, self.height())
        else:
            p.fillRect(self.rect(), QtGui.QColor("#23262b"))


def png_bytes(qimage):
    data = QtCore.QByteArray()
    buf = QtCore.QBuffer(data)
    buf.open(QtCore.QIODevice.WriteOnly)
    qimage.save(buf, "PNG")
    buf.close()
    return bytes(data)


class CardView(QtWidgets.QWidget):
    """The card scaled to fit."""

    def __init__(self):
        QtWidgets.QWidget.__init__(self)
        self.img = None
        self.setMinimumSize(320, 80)

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.fillRect(self.rect(), QtGui.QColor("#0e0f11"))
        if self.img is None:
            return
        ratio = self.devicePixelRatioF()
        size = QtCore.QSize(int(self.width() * ratio), int(self.height() * ratio))
        img = self.img.scaled(size, Qt.KeepAspectRatio, Qt.SmoothTransformation)      # scaled() averages, drawImage() would skip pixels
        img.setDevicePixelRatio(ratio)
        p.drawImage(QtCore.QPointF((self.width() - img.width() / ratio) / 2, (self.height() - img.height() / ratio) / 2), img)


class CardDialog(QtWidgets.QDialog):
    """Preview of the palette card, to copy or save."""

    def __init__(self, panel):
        QtWidgets.QDialog.__init__(self, panel)
        self.panel = panel
        self.setObjectName("chromadrop")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.setStyleSheet(STYLE.replace("QWidget#chromadrop", "QDialog#chromadrop"))
        self.setWindowTitle("Palette card")
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        self.view = CardView()
        root.addWidget(self.view, 1)
        row = QtWidgets.QHBoxLayout()
        self.light = QtWidgets.QPushButton("Light")
        self.light.setToolTip("Light background")
        self.photo = QtWidgets.QPushButton("Image")
        self.photo.setToolTip("Show the image above the colors")
        has = panel.qimg is not None and any(c.u is not None for c in panel.pal.colors)
        self.light.setCheckable(True)
        self.photo.setCheckable(True)
        self.photo.setChecked(has)
        self.photo.setEnabled(has)
        for box in (self.light, self.photo):
            box.toggled.connect(lambda *_: self.render_now())
            row.addWidget(box)
        row.addStretch(1)
        if hasattr(panel.host, "drop_card"):
            panel._button("Drop in scene", "Add a plane with this card as its texture", self.drop, row)
        panel._button("Copy", "Copy the card as an image", self.copy, row)
        panel._button("Save PNG", "Save the card as PNG", self.save, row, True)
        root.addLayout(row)
        if not has:
            self.photo.setToolTip("This palette has no image open")
        self.render_now()

    def render_now(self):
        self.view.img = render_card(self.panel.pal, self.panel.qimg if self.photo.isChecked() else None, not self.light.isChecked())
        self.fit()
        self.view.update()

    def fit(self):
        """Window in the shape of the card: same width as before, or narrower if it would not fit on the screen."""
        w, h = self.view.img.width(), self.view.img.height()
        margins = self.layout().contentsMargins()
        side = margins.left() + margins.right()
        extra = margins.top() + margins.bottom() + self.layout().spacing() + self.light.sizeHint().height()
        screen = self.panel.window().windowHandle()
        area = (screen.screen() if screen else QtGui.QGuiApplication.primaryScreen()).availableGeometry()
        self.wide = getattr(self, "wide", 700)
        if self.isVisible() and not self.shrunk:
            self.wide = self.view.width()        # the user resized it
        view_w = min(self.wide, int((area.height() * .9 - extra) * w / h))
        self.shrunk = view_w < self.wide
        self.resize(view_w + side, int(round(view_w * h / float(w))) + extra)

    def drop(self):
        self.panel.run(lambda panel: panel.host.drop_card(panel, self.view.img))

    def copy(self):
        QtWidgets.QApplication.clipboard().setImage(self.view.img)
        self.panel.say("Card copied")

    def save(self):
        path = self.panel._save_path("Save card", ".png")
        if path:
            self.panel.say("Saved " + path if self.view.img.save(path) else "Could not write " + path)


class ChromadropPanel(QtWidgets.QWidget):
    def __init__(self, host, parent=None):
        QtWidgets.QWidget.__init__(self, parent)
        self.setObjectName("chromadrop")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(STYLE)
        self.setAcceptDrops(True)
        self.setWindowTitle("Chromadrop for %s v%s" % (host.name, core.VERSION))
        self.host, self.pal = host, core.Palette()
        self.img = self.qimg = self.line = None      # core image, QImage, gradient line [(u, v), (u, v)]
        self._busy = False
        self._build()
        self.refresh()

    # ------------------------------------------------------------ UI
    def _button(self, text, tip, slot, row, primary=False):
        b = QtWidgets.QPushButton(text)
        b.setToolTip(tip)
        b.setProperty("primary", primary)
        b.clicked.connect(lambda *_: slot())
        row.addWidget(b)
        return b

    def _slider(self, text, tip, lo, hi, val, slot, row):
        lab = QtWidgets.QLabel(text)
        lab.setToolTip(tip)
        s = QtWidgets.QSlider(Qt.Horizontal)
        s.setRange(lo, hi)
        s.setValue(val)
        s.setToolTip(tip)
        num = QtWidgets.QLabel(str(val))
        num.setFixedWidth(22)
        s.valueChanged.connect(lambda v: (num.setText(str(v)), slot()))
        for w in (lab, s, num):
            row.addWidget(w)
        return s

    def _build(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        top = QtWidgets.QHBoxLayout()
        self._button("Open", "Open an image or a .cdrop file", self.open_dialog, top, True)
        self._button("Paste", "Use the image in the clipboard", self.paste, top)
        self.title = QtWidgets.QLineEdit("Palette")
        self.title.setMaxLength(core.TITLE_MAX)
        self.title.setToolTip("Palette name")
        self.title.editingFinished.connect(self._renamed)
        top.addWidget(self.title, 1)
        self._button("Save .cdrop", "Save the palette and the gradient. Opens in Chromadrop and in the other plugins", self.save_dialog, top)
        root.addLayout(top)

        split = QtWidgets.QSplitter(Qt.Vertical)
        up = QtWidgets.QWidget()
        ul = QtWidgets.QVBoxLayout(up)
        ul.setContentsMargins(0, 0, 0, 0)
        self.view = ImageView(self)
        ul.addWidget(self.view, 1)
        row = QtWidgets.QHBoxLayout()
        self.timer = QtCore.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(120)
        self.timer.timeout.connect(self.extract)
        self.count = self._slider("Colors", "Max number of colors", 2, 16, 8, self.timer.start, row)
        self.similar = self._slider("Similar", "Colors closer than this are merged", 2, 40, 12, self.timer.start, row)
        self._button("Extract", "Scan the image again. Pins you placed stay", self.extract, row)
        ul.addLayout(row)
        row = QtWidgets.QHBoxLayout()
        self.gmode = QtWidgets.QPushButton("Gradient")
        self.gmode.setCheckable(True)
        self.gmode.setToolTip("Drag a line over the image to sample a gradient")
        self.gmode.toggled.connect(lambda *_: self.refresh())
        row.addWidget(self.gmode)
        self.detail = self._slider("Detail", "How closely the stops follow the image", 1, 100, 45, self.update_gradient, row)
        self._button("Flip", "Reverse the gradient", self.flip, row)
        ul.addLayout(row)
        self.gbar = GradientBar(self)
        ul.addWidget(self.gbar)
        split.addWidget(up)

        low = QtWidgets.QWidget()
        ll = QtWidgets.QVBoxLayout(low)
        ll.setContentsMargins(0, 0, 0, 0)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel("Copy as"))
        self.fmt = QtWidgets.QComboBox()
        for k, l in core.FORMATS:
            self.fmt.addItem(l, k)
        self.fmt.setCurrentIndex(max(0, self.fmt.findData(self.host.formats)))
        self.fmt.currentIndexChanged.connect(lambda *_: self.refresh())
        row.addWidget(self.fmt, 1)
        self._button("Copy all", "Copy every color in this format", self.copy_all, row)
        self._button("Remove", "Remove the selected color (Del)", lambda: self.remove(self.current_color()), row)
        ll.addLayout(row)
        self.list = QtWidgets.QListWidget()
        self.list.setIconSize(QtCore.QSize(34, 22))
        self.list.setToolTip("Click: copy the value. Double-click: rename")
        self.list.itemClicked.connect(self._clicked)
        self.list.itemDoubleClicked.connect(self._rename_color)
        self.list.currentRowChanged.connect(lambda *_: self.view.update())
        ll.addWidget(self.list, 1)
        split.addWidget(low)
        split.setSizes([360, 260])
        root.addWidget(split, 1)

        row = QtWidgets.QHBoxLayout()
        self.space = QtWidgets.QComboBox()
        if hasattr(self.host, "convert"):
            row.addStretch(1)
        else:
            lab = QtWidgets.QLabel("Values in")
            lab.setToolTip("Color space of the values sent to %s. Match your scene's working space" % self.host.name)
            row.addWidget(lab)
            for k, l in self.host.spaces:
                self.space.addItem(l, k)
            row.addWidget(self.space, 1)
        self._button("Palette card...", "Preview the palette card, then copy it or save it as PNG", self.show_card, row)
        root.addLayout(row)
        grid = QtWidgets.QGridLayout()
        for i, (label, tip, fn) in enumerate(self.host.actions):
            b = QtWidgets.QPushButton(label)
            b.setToolTip(tip)
            b.clicked.connect(lambda *_, f=fn: self.run(f))
            grid.addWidget(b, i // 2, i % 2)
        root.addLayout(grid)
        self.status = QtWidgets.QLabel(" ")
        self.status.setWordWrap(False)
        self.status.setFixedHeight(18)
        self.status.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Fixed)
        root.addWidget(self.status)
        a = '<a style="color:#e0a33a;text-decoration:none" href="%s">%s</a>'
        about = (a % (core.SITE, "Chromadrop") + " for %s v%s" % (self.host.name, core.VERSION),
                 "%s // " % core.CREDIT + a % (core.INSTAGRAM, core.HANDLE))
        foot = QtWidgets.QHBoxLayout()
        lines = QtWidgets.QVBoxLayout()
        lines.setSpacing(2)
        for text in about:
            lab = QtWidgets.QLabel(text)
            lab.setOpenExternalLinks(True)
            lines.addWidget(lab)
        foot.addLayout(lines, 1)
        self._button(u"\u2665 Ko-fi", "Support Marcelo Souza on Ko-fi",
                     lambda: QtGui.QDesktopServices.openUrl(QtCore.QUrl(core.KOFI)), foot)
        root.addLayout(foot)

    def say(self, text):
        self.status.setText(text)
        self.status.setToolTip(text)

    def run(self, fn):
        if not self.pal.colors:
            return self.say("The palette is empty")
        try:
            self.say(fn(self) or "Done")
        except Exception as e:
            self.say("%s: %s" % (type(e).__name__, e))
            import traceback
            traceback.print_exc()

    # ------------------------------------------------------------ state
    def grad_mode(self):
        return self.gmode.isChecked()

    def current(self):
        return self.list.currentRow()

    def current_color(self):
        i = self.current()
        return self.pal.colors[i] if 0 <= i < len(self.pal.colors) else None

    def select(self, c):
        for i, x in enumerate(self.pal.colors):
            if x is c:
                self.list.setCurrentRow(i)

    def convert(self, rgb):
        """0-255 sRGB -> scene values (the host's own conversion, or the space picked in "Values in")."""
        if hasattr(self.host, "convert"):
            return self.host.convert(rgb)
        return {"srgb": core.srgb01, "aces": core.acescg}.get(self.space.currentData(), core.linear)(rgb)

    def refresh(self):
        self.pal.auto_names()
        row, n = self.current(), len(self.pal.colors)
        self.list.blockSignals(True)
        self.list.clear()
        for i, c in enumerate(self.pal.colors):
            pix = QtGui.QPixmap(34, 22)
            pix.fill(qcolor(c.rgb))
            icon = QtGui.QIcon(pix)
            icon.addPixmap(pix, QtGui.QIcon.Selected)      # no selection tint over the swatch
            it = QtWidgets.QListWidgetItem(icon, "%2d  %-14s %s" % (i + 1, c.name, core.format_color(c.rgb, self.fmt.currentData())))
            self.list.addItem(it)
        self.list.setCurrentRow(min(max(row, 0), n - 1))
        self.list.blockSignals(False)
        self.view.update()
        self.gbar.update()

    def _renamed(self):
        self.pal.name = core.clean_text(self.title.text(), core.TITLE_MAX) or "Palette"
        self.title.setText(self.pal.name)

    def set_palette(self, pal):
        self.pal, self.line = pal, None
        self.title.setText(pal.name)
        self.refresh()

    def _clicked(self, item):
        c = self.pal.colors[self.list.row(item)]
        text = core.format_color(c.rgb, self.fmt.currentData())
        QtWidgets.QApplication.clipboard().setText(text)
        self.say("Copied %s  %s" % (c.name, text))

    def _rename_color(self, item):
        c = self.pal.colors[self.list.row(item)]
        text, ok = QtWidgets.QInputDialog.getText(self, "Color name", "Name", text=c.name)
        if ok:
            c.name = core.clean_text(text)
            c.named = bool(c.name)
            self.refresh()

    def remove(self, c):
        if c is not None:
            self.pal.colors = [x for x in self.pal.colors if x is not c]
            self.refresh()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            self.remove(self.current_color())
        else:
            QtWidgets.QWidget.keyPressEvent(self, e)

    def copy_all(self):
        fmt = self.fmt.currentData()
        QtWidgets.QApplication.clipboard().setText("\n".join(core.format_color(c.rgb, fmt) for c in self.pal.colors))
        self.say("Copied %d colors" % len(self.pal.colors))

    # ------------------------------------------------------------ image, extraction, gradient
    def set_image(self, qimg, name="Palette"):
        if qimg.isNull():
            return self.say("Could not read that image")
        m = core.IMAGE_MAX
        if max(qimg.width(), qimg.height()) > m:
            qimg = qimg.scaled(m, m, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        q = qimg.convertToFormat(QtGui.QImage.Format_RGBA8888)
        data = bytes(q.constBits())
        w, h, stride = q.width(), q.height(), q.bytesPerLine()
        if stride != w * 4:
            data = b"".join(data[y * stride:y * stride + w * 4] for y in range(h))
        self.img, self.qimg, self.line = (w, h, data), q, None
        self.view.pix = QtGui.QPixmap.fromImage(q)
        self.pal = core.Palette(core.clean_text(name, core.TITLE_MAX) or "Palette")
        self.title.setText(self.pal.name)
        self.extract()

    def extract(self):
        if self.img is None:
            return self.say("Open an image first")
        mine = [c for c in self.pal.colors if not c.auto]
        self.pal.colors = core.extract(self.img, self.count.value(), self.similar.value(), keep=[c.rgb for c in mine]) + mine
        self.refresh()
        self.say("%d colors" % len(self.pal.colors))

    def update_gradient(self):
        if self.img is not None and self.line:
            self.pal.stops = core.line_gradient(self.img, self.line[0], self.line[1], self.detail.value())
            self.say("Gradient: %d stops" % len(self.pal.stops))
            self.view.update()
            self.gbar.update()

    def flip(self):
        if self.line:
            self.line.reverse()
        self.pal.stops = [(round(1 - p, 4), c) for p, c in reversed(self.pal.stops)]
        self.view.update()
        self.gbar.update()

    # ------------------------------------------------------------ files
    def open_path(self, path):
        name, ext = os.path.splitext(os.path.basename(path))
        if ext.lower() in (".cdrop", ".json"):
            try:
                pals = core.load(path)
            except (core.CdropError, EnvironmentError) as e:
                return self.say(str(e))
            pal = pals[0]
            if len(pals) > 1:
                names = ["%d  %s" % (i + 1, p.name) for i, p in enumerate(pals)]
                pick, ok = QtWidgets.QInputDialog.getItem(self, "Chromadrop library", "Palette", names, 0, False)
                if not ok:
                    return
                pal = pals[names.index(pick)]
            self.set_palette(pal)
            return self.say("Loaded %s, %d colors" % (pal.name, len(pal.colors)))
        reader = QtGui.QImageReader(path)
        reader.setAutoTransform(True)
        self.set_image(reader.read(), name)

    def open_dialog(self):
        path = QtWidgets.QFileDialog.getOpenFileName(self, "Open image or palette", self.host.start_dir(),
                                                     "Images and palettes (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff *.tga *.gif *.cdrop *.json);;All files (*)")[0]
        if path:
            self.open_path(path)

    def paste(self):
        q = QtWidgets.QApplication.clipboard().image()
        if q.isNull():
            return self.say("No image in the clipboard")
        self.set_image(q, "pasted")

    def _save_path(self, title, ext):
        self._renamed()
        if not self.pal.colors:
            return self.say("The palette is empty")
        start = os.path.join(self.host.start_dir(), self.pal.name.replace(" ", "_") + ext)
        path = QtWidgets.QFileDialog.getSaveFileName(self, title, start, "*" + ext)[0]
        return path if not path or path.lower().endswith(ext) else path + ext

    def save_dialog(self):
        path = self._save_path("Save palette", ".cdrop")
        if path:
            core.save(path, self.pal, "Chromadrop for %s v%s" % (self.host.name, core.VERSION))
            self.say("Saved " + path)

    def show_card(self):
        self._renamed()
        if not self.pal.colors:
            return self.say("The palette is empty")
        self.card = CardDialog(self)
        self.card.show()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() or e.mimeData().hasImage():
            e.acceptProposedAction()

    def dropEvent(self, e):
        urls = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if urls:
            self.open_path(urls[0])
        elif e.mimeData().hasImage():
            self.set_image(QtGui.QImage(e.mimeData().imageData()), "dropped")
