import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import klickbild as kb


class EditorTest(unittest.TestCase):
    def test_numbers_and_zoom(self):
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as folder, patch.object(kb, "FOLDER", Path(folder)):
            path = Path(folder) / "test.png"
            base = QPixmap(800, 600)
            base.fill(Qt.white)
            self.assertTrue(base.save(str(path)))
            editor = kb.Editor(path, lambda: None)
            editor.show()
            app.processEvents()
            editor.set_tool("Nummer")
            c = editor.canvas
            area = editor.centralWidget()
            area.zoom_to(2)
            QTest.mouseClick(c, Qt.LeftButton, pos=QPoint(400, 400))
            self.assertEqual(c.items[0]["a"], QPoint(200, 200))
            self.assertEqual(c.items[0]["a"], c.items[0]["b"])
            QTest.mousePress(c, Qt.LeftButton, pos=QPoint(600, 500))
            QTest.mouseMove(c, QPoint(900, 500))
            QTest.mouseRelease(c, Qt.LeftButton, pos=QPoint(900, 500))
            self.assertEqual(c.items[1]["b"], QPoint(450, 250))
            image = c.render_image().toImage()
            self.assertEqual(image.size(), base.size())
            self.assertEqual(image.pixelColor(312, 257), kb.RED)
            self.assertEqual(image.pixelColor(438, 250), kb.RED)
            area.zoom_to(0.5)
            editor.set_tool("Auswählen")
            QTest.mouseClick(c, Qt.LeftButton, pos=QPoint(225, 125))
            self.assertEqual(c.sel["number"], 2)
            c.duplicate()
            self.assertEqual(c.sel["number"], 3)
            c.back()
            kb.save_project(path, c.base, c.items)
            restored = kb.Editor(path, lambda: None)
            self.assertEqual(restored.canvas.next_number(), 3)
            self.assertEqual(restored.canvas.render_image().toImage(), image)
            restored.close()
            editor.close()
