"""2.2.1: a dropdown opens away from the nearest top or bottom edge of the window."""
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("LOCALAPPDATA", tempfile.mkdtemp())
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

QML = b"""import QtQuick
import QtQuick.Controls
ApplicationWindow { id: w; width: 600; height: 800; visible: true
    property alias dropY: d.y
    readonly property real popY: d.popup.y
    readonly property real popH: d.popup.height
    property bool open: false
    onOpenChanged: open ? d.popup.open() : d.popup.close()
    Dropdown { id: d; x: 100; options: [1,2,3,4,5,6,7,8].map(function(n) { return { value: String(n), label: "Choice " + n } }) } }"""


class EdgeTests(unittest.TestCase):
    def test_away_from_the_nearest_edge_each_time_it_opens(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtQml import QQmlApplicationEngine
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication
        import ui
        app = QApplication.instance() or QApplication([])
        eng = QQmlApplicationEngine()
        eng.rootContext().setContextProperty("Theme", ui.THEME)
        eng.loadData(QML, QUrl.fromLocalFile(str(ROOT / "ui" / "inline.qml")))
        w = eng.rootObjects()[0]
        for y, up in ((20, False), (300, False), (500, True), (760, True), (20, False)):
            w.setProperty("dropY", y)
            w.setProperty("open", True)
            QTest.qWait(400)
            top, height = y + w.property("popY"), w.property("popH")
            self.assertEqual(top + height <= y, up, y)
            self.assertEqual(top >= y + 32, not up, y)
            self.assertTrue(0 <= top and top + height <= 800, (y, top, height))
            w.setProperty("open", False)
            QTest.qWait(300)
        w.close()
        app.processEvents()

    def test_every_dropdown_uses_it(self):
        """The two right-click menus open at the pointer; everything else that pops up is an EdgePopup."""
        plain = [p.name for p in [*(ROOT / "ui").glob("*.qml"), ROOT / "player" / "Hud.qml"]
                 for _ in re.findall(r"(?<!Edge)\bPopup \{", p.read_text(encoding="utf-8"))]
        self.assertEqual(sorted(plain), ["Dashboard.qml", "Dashboard.qml", "EdgePopup.qml"])


if __name__ == "__main__":
    unittest.main()
