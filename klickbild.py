"""KlickBild: Screenshots und Bildschirmvideos fuer Windows.
DRUCK = Screenshot, Umschalt+DRUCK = Video, DRUCK waehrend der Aufnahme = Stopp."""
import ctypes, json, math, subprocess, sys, winreg
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

import imageio_ffmpeg
from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import *

FOLDER = Path.home() / "Pictures" / "KlickBild"
THUMBS = FOLDER / ".thumbs"
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
NOWINDOW = subprocess.CREATE_NO_WINDOW
IMAGE_FORMATS = {"PNG": "png", "JPG": "jpg", "BMP": "bmp"}
IMAGE_SUFFIXES = tuple(f".{suffix}" for suffix in IMAGE_FORMATS.values())
user32, dwm = ctypes.windll.user32, ctypes.windll.dwmapi
RED = QColor(230, 40, 40)


def file_name(ext):
    stamp = datetime.now().strftime("%Y-%m-%d_%Hh%M_%S_%f")[:-4]
    return FOLDER / f"{stamp}.{ext}"


def image_format():
    value = QSettings("KlickBild", "KlickBild").value("format", "PNG")
    return value if value in IMAGE_FORMATS else "PNG"


def export_data(paths):
    """Zwischenablage-Daten im aktuell gewählten Bildformat bereitstellen."""
    files = []
    for p in map(Path, paths):
        target_format = image_format()
        if p.suffix.lower() in IMAGE_SUFFIXES and p.suffix.lower() != f".{IMAGE_FORMATS[target_format]}":
            converted = THUMBS / target_format.lower() / (p.stem + f".{IMAGE_FORMATS[target_format]}")
            converted.parent.mkdir(parents=True, exist_ok=True)
            quality = 92 if target_format == "JPG" else -1
            if not QImage(str(p)).save(str(converted), target_format, quality):
                raise OSError(f"Bild konnte nicht konvertiert werden: {p}")
            p = converted
        files.append(p)
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(f)) for f in files])
    if len(files) == 1 and files[0].suffix != ".mp4":
        data.setImageData(QImage(str(files[0])))
    return data


def scissors_pixmap(size):
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    q = QPainter(pm)
    q.scale(size / 64, size / 64)
    q.setRenderHint(QPainter.Antialiasing)
    q.setPen(Qt.NoPen)
    q.setBrush(QColor(230, 40, 40))
    q.drawRoundedRect(0, 0, 64, 64, 14, 14)
    q.setBrush(Qt.NoBrush)
    q.setPen(QPen(Qt.white, 6, Qt.SolidLine, Qt.RoundCap))
    q.drawEllipse(QPoint(18, 47), 8, 8)
    q.drawEllipse(QPoint(46, 47), 8, 8)
    q.drawLine(23, 40, 48, 10)
    q.drawLine(41, 40, 16, 10)
    q.end()
    return pm


ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def scissors_icon():
    icon = QIcon()
    for size in ICON_SIZES:
        icon.addPixmap(scissors_pixmap(size))
    return icon


def project_files(path):
    """Original und Formen zu einem bearbeiteten Bild."""
    folder = FOLDER / ".edit"
    return folder / (path.stem + ".json"), folder / (path.stem + ".png")


def save_project(path, base, items):
    data, original = project_files(path)
    data.parent.mkdir(exist_ok=True)
    base.save(str(original))
    out = []
    for it in items:
        d = dict(it, a=it["a"].toTuple(), b=it["b"].toTuple(),
                 color=it["color"].name(QColor.HexArgb),
                 fill=it["fill"].name(QColor.HexArgb) if it["fill"] else None)
        out.append(d)
    data.write_text(json.dumps(out), encoding="utf-8")


def load_project(path):
    data, original = project_files(path)
    if not (data.exists() and original.exists()):
        return QPixmap(str(path)), []
    items = json.loads(data.read_text(encoding="utf-8"))
    for d in items:
        d.update(a=QPoint(*d["a"]), b=QPoint(*d["b"]), color=QColor(d["color"]),
                 fill=QColor(d["fill"]) if d["fill"] else None)
    return QPixmap(str(original)), items


def window_rects():
    """Pro sichtbarem Fenster (oberstes zuerst): [Fenster, Teilbereiche...] in echten Pixeln."""
    groups = []
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def to_rect(r):
        return QRect(r.left, r.top, r.right - r.left, r.bottom - r.top)

    def child(hwnd, _):
        r = wintypes.RECT()
        if user32.IsWindowVisible(hwnd) and user32.GetWindowRect(hwnd, ctypes.byref(r)):
            part = to_rect(r) & groups[-1][0]
            if part.width() > 40 and part.height() > 20:
                groups[-1].append(part)
        return True

    def visit(hwnd, _):
        cloaked = ctypes.c_int(0)
        dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), 4)
        if user32.IsWindowVisible(hwnd) and not user32.IsIconic(hwnd) and not cloaked.value:
            r = wintypes.RECT()
            dwm.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), ctypes.sizeof(r))
            rect = to_rect(r)
            if rect.width() > 40 and rect.height() > 30:
                groups.append([rect])
                user32.EnumChildWindows(hwnd, child_cb, 0)
        return True

    child_cb = proc(child)
    user32.EnumWindows(proc(visit), 0)
    return groups


class Overlay(QWidget):
    """Eingefrorener Bildschirm mit Fadenkreuz, Fenstererkennung und Lupe."""

    def __init__(self, screen, windows, done):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.done = done
        self.origin = screen.geometry().topLeft()
        self.shot = screen.grabWindow(0)
        self.shot.setDevicePixelRatio(1)
        self.img = self.shot.toImage()
        self.ratio = self.img.width() / screen.geometry().width()
        self.windows = windows
        self.start = None
        self.level = 0
        self.pos = QPoint(-100, -100)
        self.setGeometry(screen.geometry())
        self.setMouseTracking(True)
        self.setCursor(Qt.BlankCursor)

    def px(self, p):
        return QPoint(int(p.x() * self.ratio), int(p.y() * self.ratio))

    def selection(self):
        """Auswahl in echten Pixeln dieses Bildschirms."""
        p = self.px(self.pos)
        full = self.img.rect()
        if self.start is not None:
            s = self.px(self.start)
            if (p - s).manhattanLength() > 6:
                return QRect(s, p).normalized() & full
        for group in self.windows:
            if group[0].translated(-self.origin).contains(p):
                parts = [r.translated(-self.origin) for r in group]
                parts = sorted((r for r in parts if r.contains(p)), key=lambda r: r.width() * r.height())
                self.level = max(0, min(self.level, len(parts) - 1))
                return parts[self.level] & full
        return full

    def paintEvent(self, _):
        q = QPainter(self)
        q.drawPixmap(self.rect(), self.shot)
        q.fillRect(self.rect(), QColor(0, 0, 0, 60))
        if not self.rect().contains(self.pos):
            return
        sel = self.selection()
        k = 1 / self.ratio
        target = QRectF(sel.x() * k, sel.y() * k, sel.width() * k, sel.height() * k)
        q.drawPixmap(target, self.shot, QRectF(sel))
        q.setPen(QPen(RED, 2))
        q.drawRect(target)
        x, y = self.pos.x(), self.pos.y()
        q.setPen(QPen(Qt.black, 1))
        q.drawLine(0, y, self.width(), y)
        q.drawLine(x, 0, x, self.height())

        # Lupe: 21 x 21 Pixel, achtfach vergroessert
        p, n, z = self.px(self.pos), 21, 8
        size = n * z
        lx = x + 20 if x + 30 + size < self.width() else x - 20 - size
        ly = y + 20 if y + 70 + size < self.height() else y - 60 - size
        box = QRect(lx, ly, size, size)
        q.fillRect(box, Qt.black)
        q.drawImage(box, self.img.copy(p.x() - n // 2, p.y() - n // 2, n, n))
        c = n // 2 * z
        q.setPen(QPen(RED, 1))
        q.drawRect(lx + c, ly + c, z, z)
        q.setPen(Qt.white)
        q.drawRect(box)
        info = QRect(lx, ly + size, size, 38)
        q.fillRect(info, QColor(30, 30, 30))
        color = self.img.pixelColor(p).name() if self.img.rect().contains(p) else ""
        q.drawText(info, Qt.AlignCenter,
                   f"{sel.width()} x {sel.height()} px\nX {p.x()}  Y {p.y()}  {color}")

    def mouseMoveEvent(self, e):
        self.pos = e.position().toPoint()
        self.update()

    def wheelEvent(self, e):
        self.level += 1 if e.angleDelta().y() > 0 else -1
        self.update()

    def leaveEvent(self, _):
        if self.start is None:
            self.pos = QPoint(-100, -100)
            self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.RightButton:
            self.done(None, None)
        else:
            self.start = self.pos = e.position().toPoint()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.start is not None:
            self.pos = e.position().toPoint()
            self.done(self, self.selection())

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.done(None, None)
        step = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0),
                Qt.Key_Up: (0, -1), Qt.Key_Down: (0, 1)}.get(e.key())
        if step:
            QCursor.setPos(QCursor.pos() + QPoint(*step))


class Canvas(QWidget):
    """Jede Zeichnung bleibt ein Objekt und kann nachtraeglich geaendert werden."""
    selected = Signal()

    def __init__(self, pixmap):
        super().__init__()
        self.base, self.items, self.undo = pixmap, [], []
        self.zoom = 1.0
        self.tool, self.sel, self.drag = "Pfeil", None, None
        self.style = {"color": QColor(RED), "fill": None, "width": 4, "size": 16}
        self.setFixedSize(pixmap.size())
        self.setFocusPolicy(Qt.StrongFocus)

    def resize_image(self):
        self.setFixedSize(max(1, round(self.base.width() * self.zoom)),
                          max(1, round(self.base.height() * self.zoom)))
        self.update()

    def point(self, pos):
        return QPoint(math.floor(pos.x() / self.zoom), math.floor(pos.y() / self.zoom))

    def next_number(self):
        return 1 + max((i.get("number", 0) for i in self.items), default=0)

    def badge(self, it):
        metrics = QFontMetrics(self.font_of(it))
        radius = max(metrics.height(), metrics.horizontalAdvance(str(it["number"]))) // 2 + 5
        x, y = it["b"].toTuple()
        return QRect(x - radius, y - radius, radius * 2 + 1, radius * 2 + 1)

    def snapshot(self):
        self.undo.append((self.base, [dict(i) for i in self.items]))

    def back(self):
        if self.undo:
            self.base, self.items = self.undo.pop()
            self.sel = None
            self.resize_image()
            self.update()

    def font_of(self, it):
        f = QFont("Segoe UI")
        f.setPixelSize(int(it["size"] * 1.4))
        f.setBold(True)
        return f

    def bounds(self, it):
        if it["kind"] == "Nummer":
            return self.badge(it).united(QRect(it["a"], QSize(1, 1)))
        if it["kind"] == "Text":
            r = QFontMetrics(self.font_of(it)).boundingRect(QRect(0, 0, 4000, 4000), 0, it["text"])
            return r.translated(it["a"])
        return QRect(it["a"], it["b"]).normalized()

    def draw(self, q, it):
        kind, a, b, r = it["kind"], it["a"], it["b"], self.bounds(it)
        q.setPen(QPen(it["color"], it["width"], Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        q.setBrush(it["fill"] if it["fill"] else Qt.NoBrush)
        if kind == "Rahmen":
            q.drawRect(r)
        elif kind == "Kreis":
            q.drawEllipse(r)
        elif kind == "Marker":
            c = QColor(it["color"])
            c.setAlpha(90)
            q.fillRect(r, c)
        elif kind == "Verpixeln" and r.width() > 1 and r.height() > 1:
            small = self.base.copy(r).scaled(max(1, r.width() // 12), max(1, r.height() // 12))
            q.drawPixmap(r, small.scaled(r.size()))
        elif kind == "Zuschneiden":
            q.setPen(QPen(Qt.black, 1, Qt.DashLine))
            q.drawRect(r)
        elif kind in ("Pfeil", "Nummer"):
            if kind == "Nummer":
                a, b = b, a
            if a != b:
                q.drawLine(a, b)
                angle = math.atan2(b.y() - a.y(), b.x() - a.x())
                head = min(6 + 3 * it["width"], QLineF(a, b).length())
                for d in (2.6, -2.6):
                    q.drawLine(b, b + QPoint(int(head * math.cos(angle + d)), int(head * math.sin(angle + d))))
            if kind == "Nummer":
                circle = self.badge(it)
                color = it["fill"] or it["color"]
                q.setBrush(color)
                q.drawEllipse(circle)
                q.setFont(self.font_of(it))
                q.setPen(Qt.black if qGray(color.rgb()) > 145 else Qt.white)
                q.drawText(circle, Qt.AlignCenter, str(it["number"]))
        elif kind == "Text":
            if it["fill"]:
                q.fillRect(r.adjusted(-4, -2, 4, 2), it["fill"])
            q.setFont(self.font_of(it))
            q.drawText(r, 0, it["text"])

    def render_image(self):
        pm = self.base.copy()
        q = QPainter(pm)
        q.setRenderHint(QPainter.Antialiasing)
        # Verpixelungen zuerst, damit sie keine Zeichnungen ueberdecken
        for it in sorted(self.items, key=lambda i: i["kind"] != "Verpixeln"):
            self.draw(q, it)
        q.end()
        return pm

    def handles(self, it):
        if it["kind"] == "Nummer":
            return [it["a"]] if it["a"] != it["b"] else []
        if it["kind"] == "Text":
            return []
        if it["kind"] == "Pfeil":
            return [it["a"], it["b"]]
        r = self.bounds(it)
        return [r.topLeft(), r.topRight(), r.bottomRight(), r.bottomLeft()]

    def paintEvent(self, _):
        q = QPainter(self)
        q.scale(self.zoom, self.zoom)
        q.setRenderHint(QPainter.SmoothPixmapTransform, self.zoom < 1)
        q.drawPixmap(0, 0, self.render_image())
        if self.sel is not None:
            q.setPen(QPen(QColor(0, 120, 215), 1, Qt.DashLine))
            q.drawRect(self.bounds(self.sel).adjusted(-3, -3, 3, 3))
            q.setPen(QPen(QColor(0, 120, 215), 1))
            q.setBrush(Qt.white)
            for h in self.handles(self.sel):
                q.drawRect(QRect(h - QPoint(4, 4), QSize(8, 8)))

    def hit(self, p):
        for it in reversed(self.items):
            r = self.bounds(it)
            path = QPainterPath()
            if it["kind"] in ("Pfeil", "Nummer"):
                if it["kind"] == "Nummer":
                    circle = self.badge(it)
                    if QLineF(p, it["b"]).length() <= (circle.width() + it["width"]) / 2:
                        return it
                path.moveTo(QPointF(it["a"]))
                path.lineTo(QPointF(it["b"]))
            elif it["kind"] == "Kreis":
                path.addEllipse(QRectF(r))
            else:
                path.addRect(QRectF(r))
            stroke = QPainterPathStroker()
            stroke.setWidth(it["width"] + 10)
            inside = it["kind"] in ("Text", "Marker", "Verpixeln") or (it["fill"] and it["kind"] != "Pfeil")
            if stroke.createStroke(path).contains(QPointF(p)) or (inside and path.contains(QPointF(p))):
                return it
        return None

    def select(self, it):
        self.sel = it
        self.selected.emit()
        self.update()

    def apply(self, key, value):
        """Gilt fuer neue Objekte und fuer das ausgewaehlte."""
        self.style[key] = value
        if self.sel is not None and self.sel[key] != value:
            self.snapshot()
            self.sel[key] = value
        self.update()

    def pick(self, key):
        start = (self.sel or self.style)[key] or QColor(255, 255, 0, 80)
        options = QColorDialog.ShowAlphaChannel if key == "fill" else QColorDialog.ColorDialogOptions(0)
        c = QColorDialog.getColor(start, self, "Farbe", options)
        if c.isValid():
            self.apply(key, c)

    def edit_text(self, it):
        text, ok = QInputDialog.getMultiLineText(self, "Text", "Text:", it["text"])
        if ok and text:
            self.snapshot()
            it["text"] = text
            self.update()

    def delete(self):
        if self.sel is not None:
            self.snapshot()
            self.items.remove(self.sel)
            self.select(None)

    def duplicate(self):
        self.snapshot()
        copy = dict(self.sel, a=self.sel["a"] + QPoint(15, 15), b=self.sel["b"] + QPoint(15, 15))
        if copy["kind"] == "Nummer":
            copy["number"] = self.next_number()
        self.items.append(copy)
        self.select(copy)

    def to_front(self):
        self.snapshot()
        self.items.remove(self.sel)
        self.items.append(self.sel)
        self.update()

    def contextMenuEvent(self, e):
        it = self.hit(self.point(e.pos()))
        if it is None:
            return
        self.select(it)
        menu = QMenu(self)
        menu.addAction("Farbe...", lambda: self.pick("color"))
        menu.addAction("Füllung...", lambda: self.pick("fill"))
        menu.addAction("Keine Füllung", lambda: self.apply("fill", None))
        for title, key, values in [("Linienstärke", "width", [2, 4, 6, 10, 16]),
                                   ("Schriftgröße", "size", [12, 16, 24, 32, 48])]:
            sub = menu.addMenu(title)
            for v in values:
                sub.addAction(str(v), lambda k=key, v=v: (self.apply(k, v), self.selected.emit()))
        if it["kind"] == "Text":
            menu.addAction("Text ändern...", lambda: self.edit_text(it))
        menu.addSeparator()
        menu.addAction("Duplizieren", self.duplicate)
        menu.addAction("Nach vorne", self.to_front)
        menu.addAction("Löschen", self.delete)
        menu.exec(e.globalPos())

    def mouseDoubleClickEvent(self, e):
        it = self.hit(self.point(e.position()))
        if it and it["kind"] == "Text":
            self.edit_text(it)
        elif self.tool == "Nummer":
            self.mousePressEvent(e)

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        p = self.point(e.position())
        if self.sel is not None and self.tool != "Nummer":
            hs = self.handles(self.sel)
            for n, h in enumerate(hs):
                if (p - h).manhattanLength() <= 10:
                    self.snapshot()
                    if self.sel["kind"] not in ("Pfeil", "Nummer"):
                        self.sel["a"], self.sel["b"] = hs[(n + 2) % 4], h
                        n = 1
                    self.drag = ("a" if n == 0 else "b", p)
                    return
        if self.tool == "Auswählen":
            self.select(self.hit(p))
            if self.sel is not None:
                self.snapshot()
                self.drag = ("move", p)
            return
        new = dict(self.style, kind=self.tool, a=p, b=p, text="")
        if self.tool == "Nummer":
            new["number"] = self.next_number()
        if self.tool == "Text":
            text, ok = QInputDialog.getMultiLineText(self, "Text", "Text:")
            if ok and text:
                self.snapshot()
                new["text"] = text
                self.items.append(new)
                self.select(new)
            return
        self.snapshot()
        self.items.append(new)
        self.select(new)
        self.drag = ("b", p)

    def mouseMoveEvent(self, e):
        if self.drag is None:
            return
        mode, last = self.drag
        p = self.point(e.position())
        if mode == "move":
            for key in ("a", "b"):
                self.sel[key] = self.sel[key] + (p - last)
        else:
            self.sel[mode] = p
        self.drag = (mode, p)
        self.update()

    def mouseReleaseEvent(self, e):
        if self.drag is None:
            return
        if self.sel["kind"] == "Nummer":
            self.mouseMoveEvent(e)
        self.drag = None
        it = self.sel
        tiny = it["kind"] != "Text" and (it["a"] - it["b"]).manhattanLength() < 4
        if it["kind"] == "Zuschneiden":
            self.items.remove(it)
            r = self.bounds(it) & self.base.rect()
            if r.width() > 3 and r.height() > 3:
                self.base = self.base.copy(r)
                for other in self.items:
                    for key in ("a", "b"):
                        other[key] = other[key] - r.topLeft()
                self.resize_image()
            self.select(None)
        elif it["kind"] == "Nummer":
            if tiny:
                it["b"] = it["a"]
            if self.tool == "Nummer":
                self.select(None)
        elif tiny:
            self.items.remove(it)
            self.undo.pop()
            self.select(None)
        self.update()


class ImageArea(QScrollArea):
    def zoom_to(self, factor, anchor=None):
        canvas = self.widget()
        if anchor is None:
            anchor = self.viewport().rect().center()
        point = canvas.mapFrom(self.viewport(), anchor)
        old = canvas.zoom
        canvas.zoom = min(8, max(0.1, factor))
        canvas.resize_image()
        delta = canvas.pos() + point * (canvas.zoom / old) - anchor
        for bar, shift in [(self.horizontalScrollBar(), delta.x()),
                           (self.verticalScrollBar(), delta.y())]:
            bar.setValue(bar.value() + shift)
        self.label.setText(f"  {canvas.zoom:.0%}  ")

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            self.zoom_to(self.widget().zoom * 1.25 ** (e.angleDelta().y() / 120),
                         e.position().toPoint())
            e.accept()
        else:
            super().wheelEvent(e)


class Editor(QMainWindow):
    def __init__(self, path, saved):
        super().__init__()
        self.path, self.saved = path, saved
        self.setWindowTitle(f"Bearbeiten: {path.name}")
        pm, items = load_project(path)
        pm.setDevicePixelRatio(1)
        self.canvas = c = Canvas(pm)
        c.items = items
        area = ImageArea()
        area.setWidget(c)
        area.setAlignment(Qt.AlignCenter)
        self.setCentralWidget(area)
        bar = self.addToolBar("Werkzeuge")
        group = QActionGroup(self)
        for name in ["Auswählen", "Pfeil", "Nummer", "Rahmen", "Kreis", "Text", "Marker", "Verpixeln", "Zuschneiden"]:
            a = bar.addAction(name, lambda n=name: self.set_tool(n))
            if name == "Nummer":
                a.setToolTip("Klick für Nummer · Ziehen von der Pfeilspitze zum Kreis")
            a.setCheckable(True)
            a.setChecked(name == "Pfeil")
            group.addAction(a)
        bar.addSeparator()
        bar.addAction("−", lambda: area.zoom_to(c.zoom / 1.25)).setShortcut("Ctrl+-")
        area.label = QLabel("  100%  ")
        bar.addWidget(area.label)
        bar.addAction("+", lambda: area.zoom_to(c.zoom * 1.25)).setShortcut("Ctrl++")
        bar.addAction("100 %", lambda: area.zoom_to(1)).setShortcut("Ctrl+0")
        self.addToolBarBreak()
        bar = self.addToolBar("Format")
        bar.addAction("Farbe", lambda: c.pick("color"))
        bar.addAction("Füllung", lambda: c.pick("fill"))
        bar.addAction("Keine Füllung", lambda: c.apply("fill", None))
        self.spins = {}
        for label, key, low, high in [(" Stärke ", "width", 1, 30), (" Schrift ", "size", 8, 96)]:
            bar.addWidget(QLabel(label))
            spin = QSpinBox()
            spin.setRange(low, high)
            spin.setValue(c.style[key])
            spin.valueChanged.connect(lambda v, k=key: c.apply(k, v))
            bar.addWidget(spin)
            self.spins[key] = spin
        bar.addSeparator()
        bar.addAction("Rückgängig", c.back).setShortcut("Ctrl+Z")
        bar.addAction("Löschen", c.delete).setShortcut("Delete")
        bar.addAction("Kopieren", self.copy).setShortcut("Ctrl+C")
        bar.addAction("Speichern", self.save).setShortcut("Ctrl+S")
        c.selected.connect(self.sync)
        self.resize(max(900, min(pm.width() + 40, 1400)), max(500, min(pm.height() + 130, 850)))

    def copy(self):
        temp = THUMBS / self.path.name
        self.canvas.render_image().save(str(temp))
        QApplication.clipboard().setMimeData(export_data([temp]))

    def set_tool(self, name):
        self.canvas.tool = name
        if name != "Auswählen":
            self.canvas.select(None)

    def sync(self):
        if self.canvas.sel is not None:
            for key, spin in self.spins.items():
                spin.blockSignals(True)
                spin.setValue(self.canvas.sel[key])
                spin.blockSignals(False)
                self.canvas.style[key] = self.canvas.sel[key]

    def save(self):
        pm = self.canvas.render_image()
        pm.save(str(self.path))
        save_project(self.path, self.canvas.base, self.canvas.items)
        QApplication.clipboard().setMimeData(export_data([self.path]))
        self.saved()
        self.close()


class Gallery(QListWidget):
    dragging = False

    def startDrag(self, actions):
        self.dragging = True
        super().startDrag(actions)
        self.dragging = False

    def mimeData(self, items):
        """Damit man Bilder direkt in andere Programme ziehen kann."""
        return export_data(i.data(Qt.UserRole) for i in items)


class Panel(QWidget):
    def __init__(self, app):
        super().__init__(None, Qt.WindowStaysOnTopHint)
        self.app = app
        self.setWindowTitle("KlickBild")
        self.resize(660, 460)
        self.list = Gallery()
        self.list.setViewMode(QListView.IconMode)
        self.list.setIconSize(QSize(140, 90))
        self.list.setGridSize(QSize(155, 130))
        self.list.setResizeMode(QListView.Adjust)
        self.list.setMovement(QListView.Static)
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.list.setDragEnabled(True)
        self.list.setDragDropMode(QAbstractItemView.DragOnly)
        self.list.itemDoubleClicked.connect(lambda _: self.open())
        layout = QVBoxLayout(self)
        layout.addWidget(self.list)
        row = QHBoxLayout()
        layout.addLayout(row)
        for text, fn in [("📷 Screenshot", lambda: app.capture("shot")),
                         ("🎥 Video", lambda: app.capture("video")),
                         ("✏️ Bearbeiten", self.edit), ("📋 Kopieren", self.copy),
                         ("🗑 Löschen", self.delete),
                         ("📁 Ordner", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(FOLDER))))]:
            b = QPushButton(text)
            b.setMinimumHeight(40)
            b.clicked.connect(lambda _, f=fn: f())
            row.addWidget(b)
        self.format = QPushButton(f"Speichern als: {image_format()}")
        self.format.clicked.connect(self.toggle_format)
        layout.addWidget(self.format)
        for key, fn in [("Delete", self.delete), ("Ctrl+C", self.copy), ("Escape", self.hide)]:
            QShortcut(QKeySequence(key), self, fn)

    def toggle_format(self):
        formats = tuple(IMAGE_FORMATS)
        new = formats[(formats.index(image_format()) + 1) % len(formats)]
        QSettings("KlickBild", "KlickBild").setValue("format", new)
        self.format.setText(f"Speichern als: {new}")

    def changeEvent(self, e):
        if e.type() == QEvent.ActivationChange and not self.isActiveWindow():
            QTimer.singleShot(150, self.hide_if_inactive)
        super().changeEvent(e)

    def hide_if_inactive(self):
        if self.list.dragging:
            QTimer.singleShot(300, self.hide_if_inactive)
        elif not self.isActiveWindow() and not QApplication.activeModalWidget():
            self.hide()

    def paths(self):
        return [Path(i.data(Qt.UserRole)) for i in self.list.selectedItems()]

    def refresh(self, select=None):
        self.list.clear()
        images = [f for suffix in IMAGE_SUFFIXES for f in FOLDER.glob(f"*{suffix}")]
        files = sorted([*images, *FOLDER.glob("*.mp4")], reverse=True)
        for f in files[:200]:
            source = f
            if f.suffix == ".mp4":
                source = THUMBS / (f.stem + ".jpg")
                if not source.exists():
                    subprocess.run([FFMPEG, "-y", "-i", str(f), "-frames:v", "1", str(source)],
                                   creationflags=NOWINDOW, capture_output=True)
            reader = QImageReader(str(source))
            reader.setScaledSize(reader.size().scaled(140, 90, Qt.KeepAspectRatio))
            label = ("▶ " if f.suffix == ".mp4" else "") + f.stem[:-3]
            item = QListWidgetItem(QIcon(QPixmap.fromImage(reader.read())), label)
            item.setData(Qt.UserRole, str(f))
            item.setToolTip(f.name)
            self.list.addItem(item)
            if f == select:
                item.setSelected(True)

    def popup(self, select=None):
        self.refresh(select)
        area = QApplication.primaryScreen().availableGeometry()
        self.showNormal()
        frame = self.frameGeometry()
        self.move(area.right() - frame.width(), area.bottom() - frame.height())
        self.raise_()
        self.activateWindow()

    def open(self):
        for p in self.paths():
            if p.suffix.lower() in IMAGE_SUFFIXES:
                self.edit()
            else:
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))
            break

    def edit(self):
        p = self.paths()
        if p and p[0].suffix.lower() in IMAGE_SUFFIXES:
            self.editor = Editor(p[0], lambda: self.popup(p[0]))
            self.editor.show()
            self.hide()

    def copy(self):
        p = self.paths()
        if not p:
            return
        QApplication.clipboard().setMimeData(export_data(p))

    def delete(self):
        p = self.paths()
        if p and QMessageBox.question(self, "Löschen", f"{len(p)} Datei(en) in den Papierkorb?") == QMessageBox.Yes:
            for f in p:
                for x in (f, *project_files(f)):
                    if x.exists():
                        QFile.moveToTrash(str(x))
            self.refresh()


class App(QAbstractNativeEventFilter):
    def __init__(self, qt):
        super().__init__()
        self.qt = qt
        self.overlays, self.proc = [], None
        self.panel = Panel(self)
        icon = scissors_icon()
        qt.setWindowIcon(icon)
        self.tray = QSystemTrayIcon(icon)
        menu = QMenu()
        menu.addAction("Öffnen", self.panel.popup)
        menu.addAction("Screenshot", lambda: self.capture("shot"))
        menu.addAction("Video", lambda: self.capture("video"))
        auto = menu.addAction("Mit Windows starten")
        auto.setCheckable(True)
        auto.setChecked(self.autostart())
        auto.toggled.connect(self.autostart)
        menu.addAction("Desktop-Verknüpfung erstellen", self.shortcut)
        menu.addAction("Beenden", self.quit)
        self.menu = menu
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda r: self.panel.popup() if r == QSystemTrayIcon.Trigger else None)
        self.tray.show()
        qt.installNativeEventFilter(self)
        ok = user32.RegisterHotKey(None, 1, 0x4000, 0x2C)           # DRUCK
        user32.RegisterHotKey(None, 2, 0x4000 | 0x0004, 0x2C)       # Umschalt+DRUCK
        if not ok:
            self.tray.showMessage("KlickBild", "Die DRUCK-Taste ist belegt. "
                                  "Screenpresso bzw. das Snipping Tool dafür abschalten.")

    def autostart(self, on=None):
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_ALL_ACCESS)
        if on is None:
            try:
                winreg.QueryValueEx(key, "KlickBild")
                return True
            except OSError:
                return False
        if on:
            exe, args = self.launch_target()
            args.append("--tray")
            winreg.SetValueEx(key, "KlickBild", 0, winreg.REG_SZ,
                              subprocess.list2cmdline([str(exe), *args]))
        else:
            winreg.DeleteValue(key, "KlickBild")

    def launch_target(self):
        if getattr(sys, "frozen", False):
            return Path(sys.executable), []
        return (Path(sys.executable).with_name("pythonw.exe"),
                [str(Path(__file__).resolve())])

    def shortcut(self):
        ico = THUMBS / "klickbild.ico"
        scissors_icon().pixmap(64, 64).save(str(ico), "ICO")
        q = lambda v: str(v).replace("'", "''")
        exe, args = self.launch_target()
        cmd = ("$d=[Environment]::GetFolderPath('Desktop');"
               "$l=(New-Object -ComObject WScript.Shell).CreateShortcut(\"$d\\KlickBild.lnk\");"
               f"$l.TargetPath='{q(exe)}';$l.Arguments='{q(subprocess.list2cmdline(args))}';"
               f"$l.WorkingDirectory='{q(exe.parent)}';$l.IconLocation='{q(ico)}';$l.Save()")
        ok = subprocess.run(["powershell", "-NoProfile", "-Command", cmd],
                            creationflags=NOWINDOW, capture_output=True).returncode == 0
        self.tray.showMessage("KlickBild", "Verknüpfung liegt auf dem Desktop." if ok
                              else "Verknüpfung konnte nicht erstellt werden.")

    def nativeEventFilter(self, kind, message):
        msg = wintypes.MSG.from_address(int(message))
        if msg.message == 0x0312:  # WM_HOTKEY
            mode = "video" if msg.wParam == 2 else "shot"
            QTimer.singleShot(0, lambda: self.capture(mode))
            return True, 0
        return False, 0

    def capture(self, mode):
        if self.proc:
            return self.stop_video()
        if self.overlays:
            return
        self.mode = mode
        self.panel.hide()
        QTimer.singleShot(200, self.show_overlays)

    def show_overlays(self):
        if self.overlays:
            return
        windows = window_rects()
        self.overlays = [Overlay(s, windows, self.selected) for s in self.qt.screens()]
        for o in self.overlays:
            o.show()
        active = next((o for o in self.overlays if o.geometry().contains(QCursor.pos())), self.overlays[0])
        active.pos = active.mapFromGlobal(QCursor.pos())
        active.activateWindow()
        active.setFocus()

    def selected(self, overlay, rect):
        for o in self.overlays:
            o.hide()
            o.deleteLater()
        self.overlays = []
        if overlay is None:
            return
        if self.mode == "shot":
            pm = overlay.shot.copy(rect)
            selected_format = image_format()
            path = file_name(IMAGE_FORMATS[selected_format])
            quality = 92 if selected_format == "JPG" else -1
            if not pm.save(str(path), selected_format, quality):
                self.tray.showMessage("KlickBild", "Der Screenshot konnte nicht gespeichert werden.")
                return
            QApplication.clipboard().setMimeData(export_data([path]))
            self.panel.popup(path)
        else:
            self.start_video(overlay, rect)

    def start_video(self, overlay, rect):
        r = rect.translated(overlay.origin)
        w, h = r.width() // 2 * 2, r.height() // 2 * 2
        if w < 16 or h < 16:
            return
        self.video = file_name("mp4")
        self.proc = subprocess.Popen(
            [FFMPEG, "-y", "-loglevel", "error", "-f", "gdigrab", "-framerate", "30",
             "-offset_x", str(r.x()), "-offset_y", str(r.y()), "-video_size", f"{w}x{h}",
             "-i", "desktop", "-c:v", "libx264", "-preset", "ultrafast",
             "-pix_fmt", "yuv420p", str(self.video)],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=NOWINDOW)
        self.stopper = QPushButton("⏹ Aufnahme stoppen (DRUCK)")
        self.stopper.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.stopper.setStyleSheet("background:#c62828;color:white;padding:10px;font-weight:bold")
        self.stopper.clicked.connect(self.stop_video)
        self.stopper.adjustSize()
        area = overlay.screen().availableGeometry()
        self.stopper.move(area.right() - self.stopper.width() - 10, area.bottom() - self.stopper.height() - 10)
        self.stopper.show()
        # Knopf nicht mit aufnehmen (ab Windows 10 2004)
        user32.SetWindowDisplayAffinity(int(self.stopper.winId()), 0x11)

    def stop_video(self):
        if not self.proc:
            return
        try:
            self.proc.communicate(b"q", timeout=15)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        self.proc = None
        self.stopper.close()
        if self.video.exists():
            self.panel.popup(self.video)
        else:
            self.tray.showMessage("KlickBild", "Die Videoaufnahme ist fehlgeschlagen.")

    def quit(self):
        self.stop_video()
        self.qt.quit()


if __name__ == "__main__":
    mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "KlickBildEinmal")
    if ctypes.windll.kernel32.GetLastError() == 183:
        core = QCoreApplication(sys.argv)
        socket = QLocalSocket()
        socket.connectToServer("KlickBild")
        socket.waitForConnected(1000)
        sys.exit()
    THUMBS.mkdir(parents=True, exist_ok=True)
    qt = QApplication(sys.argv)
    qt.setQuitOnLastWindowClosed(False)
    qt.setStyle("Fusion")
    qt.styleHints().setColorScheme(Qt.ColorScheme.Dark)
    app = App(qt)
    server = QLocalServer()
    server.listen("KlickBild")
    server.newConnection.connect(lambda: (server.nextPendingConnection(), app.panel.popup()))
    if app.autostart():
        app.autostart(True)  # Eintrag aktuell halten
    if "--tray" not in sys.argv:
        app.panel.popup()
    sys.exit(qt.exec())
