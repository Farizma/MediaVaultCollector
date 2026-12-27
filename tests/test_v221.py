"""2.2.1: a dropdown opens away from the nearest top or bottom edge of the window."""
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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


def photo(path, seed, size=(960, 540)):
    """A picture with something different everywhere in it."""
    import random
    from PIL import Image, ImageFilter
    rnd = random.Random(seed)
    im = Image.new("RGB", (24, 14))
    im.putdata([tuple(rnd.randrange(256) for _ in range(3)) for _ in range(24 * 14)])
    im.resize(size, Image.Resampling.BICUBIC).filter(ImageFilter.GaussianBlur(4)).save(path, quality=88)
    return Path(path)


import database as db  # noqa: E402
from tests import test_v211  # noqa: E402


class ThumbnailsForAllTests(unittest.TestCase):
    setUp, clip = test_v211.ThumbnailTests.setUp, test_v211.ThumbnailTests.clip
    run_threads = test_v211.ThumbnailTests.run_threads

    def test_every_title_whatever_its_layout(self):
        db.set_hidden("landscape_dirs", [])                     # DVD cases: nothing is made by itself
        said = []
        self.d.toast.connect(said.append)
        self.d.reload()
        self.run_threads()
        self.assertEqual(self.opened, [])
        real = self.player.open.side_effect
        self.player.open.side_effect = lambda p: real(p) and "Ben 2" not in p          # one that cannot be read
        self.d.thumbnailsForAll()
        self.d.thumbnailsForAll()                               # a second click starts nothing
        self.run_threads()
        self.assertEqual(sorted(self.opened), ["Ana 1", "Ana 2", "Ben 1", "Ben 2"])
        self.assertEqual(said, ["Thumbnails are being made already", "Making 4 thumbnails in the background",
                                "3 thumbnails made. 1 video could not be read"])
        self.player.open.side_effect = real
        self.d.thumbnailsForAll()                               # only the one still missing, tried again
        self.run_threads()
        self.assertEqual(self.opened[4:], ["Ben 2"])
        self.d.thumbnailsForAll()
        self.run_threads()
        self.assertEqual((len(self.opened), said[-1]), (5, "Every title has a thumbnail already"))

    def test_closed_private_tabs_are_left_out(self):
        db.set_hidden("landscape_dirs", [])
        with mock.patch.object(self.d, "private_closed", return_value={self.did}):
            self.d.thumbnailsForAll()
            self.run_threads()
        self.assertEqual(self.opened, [])


class StartTests(unittest.TestCase):
    def test_the_vault_waits_only_for_its_first_screen(self):
        from PIL import Image
        from ui import dashboard
        from utils import scraper
        t = ThumbnailsForAllTests("test_every_title_whatever_its_layout")
        t.setUp()
        self.addCleanup(t.doCleanups)
        for k in t.keys:
            p = scraper.cover_path(db.get_media(k))
            p.parent.mkdir(parents=True, exist_ok=True)
            Image.new("RGB", (40, 60)).save(p, "WEBP")
        opening, every = dashboard.card_jobs(1.0, first=2, opening=True), dashboard.card_jobs(1.0, first=2)
        self.assertEqual(len(opening), 2)
        self.assertTrue({j[:4] for j in opening} <= {j[:4] for j in every if j[4]})
        self.assertGreaterEqual(len(every), 4)
        self.assertFalse(t.d.opened.is_set())
        t.d.mark_ready()
        self.assertTrue(t.d.opened.is_set())                    # the scan starts now


class DockTests(unittest.TestCase):
    def test_the_job_bars_shrink_for_every_window(self):
        qml = (ROOT / "ui" / "Dashboard.qml").read_text(encoding="utf-8")
        shrink = re.search(r"compact: (dash\.overlayOpen.*?)//", qml, re.S)[1] + re.search(r"property bool overlayOpen: (.*)", qml)[1]
        sheets = {p.stem for p in (ROOT / "ui").glob("*.qml") if re.search(r"^Sheet \{", p.read_text(encoding="utf-8"), re.M)}
        for kind, name in re.findall(r"^    (\w+) \{\s*(?:id: (\w+))?", qml, re.M):
            if kind in sheets:
                self.assertTrue(name and f"{name}." in shrink, f"{kind} is not in the dock's compact list")


class MarkTests(unittest.TestCase):
    def test_a_selection_is_marked_only_when_all_of_it_is(self):
        t = ThumbnailsForAllTests("test_every_title_whatever_its_layout")
        t.setUp()
        self.addCleanup(t.doCleanups)
        d, seen = t.d, []
        d.marksChanged.connect(lambda: seen.append(1))
        d.setMark(t.keys[:1], "favourite", True)
        self.assertTrue(d.allMarked(t.keys[:1], "favourite"))
        self.assertFalse(d.allMarked(t.keys[:2], "favourite"))
        self.assertFalse(d.allMarked(t.keys[:1], "watchlist"))
        self.assertFalse(d.allMarked([], "favourite"))
        d.setMark(t.keys[:2], "favourite", True)
        d.setMark(t.keys[:2], "favourite", False)
        self.assertEqual((db.marks()["favourite"] & set(t.keys), len(seen)), (set(), 3))


class CornerTests(unittest.TestCase):
    def test_the_corner_is_kept_and_starts_top_left(self):
        import ui
        t = ThumbnailsForAllTests("test_every_title_whatever_its_layout")
        t.setUp()
        self.addCleanup(t.doCleanups)
        self.addCleanup(ui.THEME.update, {"noticeCorner": "tl"})
        t.d.app.qml_context = mock.Mock()
        self.assertEqual([ui.notice_corner(v) for v in (None, "", "middle", "br")], ["tl", "tl", "tl", "br"])
        t.d.setSetting("notice_corner", "br")
        self.assertEqual((ui.THEME["noticeCorner"], db.get_setting("notice_corner")), ("br", "br"))
        t.d.app.qml_context.setContextProperty.assert_called_with("Theme", ui.THEME)


class LoadingTests(unittest.TestCase):
    def test_a_bar_only_for_what_takes_a_moment(self):
        from PySide6.QtTest import QTest
        t = ThumbnailsForAllTests("test_every_title_whatever_its_layout")
        t.setUp()
        self.addCleanup(t.doCleanups)
        from utils import progress
        d, seen = t.d, []
        d.jobsChanged.connect(lambda: seen.append([j["label"] for j in d.jobs]))
        with progress.soon("Quick", 0.2):
            pass
        QTest.qWait(350)
        self.assertEqual(seen, [])
        with progress.soon("Slow", 0.1):
            QTest.qWait(300)
            self.assertEqual(seen[-1], ["Slow"])
        QTest.qWait(50)
        self.assertEqual(seen[-1], [])
        with progress.soon("Outer", 0.1):                       # the job inside has a bar of its own
            with progress.task("Inner", total=2):
                QTest.qWait(300)
                self.assertEqual(seen[-1], ["Inner"])
        self.assertNotIn("Outer", sum(seen, []))


class WindowsThumbnailTests(unittest.TestCase):
    def test_only_good_ones_are_used(self):
        from PIL import Image
        from utils import shell_thumb
        good = Image.open(photo(Path(tempfile.mkdtemp()) / "a.webp", 1))
        self.assertTrue(shell_thumb.usable(good))
        self.assertFalse(shell_thumb.usable(good.resize((256, 144))))                 # Explorer's small one
        self.assertFalse(shell_thumb.usable(good.resize((500, 740))))                 # a poster saved in the file
        self.assertFalse(shell_thumb.usable(Image.new("RGB", (960, 540), (2, 2, 2))))
        self.assertFalse(shell_thumb.usable(Image.new("RGB", (960, 540), "white")))

    def test_the_video_is_opened_only_without_one(self):
        from PIL import Image
        got = Image.open(photo(Path(tempfile.mkdtemp()) / "a.webp", 1))
        t = ThumbnailsForAllTests("test_every_title_whatever_its_layout")
        t.setUp()
        self.addCleanup(t.doCleanups)
        with mock.patch("utils.shell_thumb.get", side_effect=lambda p: got if "Ana" in p else None):
            t.d.thumbnailsForAll()
            t.run_threads()
        self.assertEqual(sorted(t.opened), ["Ben 1", "Ben 2"])
        from utils import scraper
        self.assertTrue(all(scraper.thumb_path(db.get_media(k)).exists() for k in t.keys))

    @unittest.skipUnless(sys.platform == "win32", "Windows' own thumbnails")
    def test_real_windows(self):
        import shutil
        import time
        from PIL import Image
        from utils import shell_thumb
        d = Path(tempfile.mkdtemp())
        im = Image.new("RGB", (1920, 1080), (200, 30, 30))
        im.paste((20, 40, 220), (960, 0, 1920, 1080))
        im.save(d / "p.png")
        got = shell_thumb.get(str(d / "p.png"))
        self.assertEqual(got.size, (960, 540))
        self.assertGreater(got.getpixel((100, 100))[0], 150)                           # red left, blue right: not swapped
        self.assertGreater(got.getpixel((860, 400))[2], 150)
        (d / "junk.mp4").write_bytes(b"not a video")
        self.assertIsNone(shell_thumb.get(str(d / "junk.mp4")))
        self.assertIsNone(shell_thumb.get(str(d / "missing.mp4")))
        shutil.copy(ROOT / "tests" / "data" / "clip.mp4", d / "clip.mp4")
        for turn in ("first", "again"):
            t = time.perf_counter()
            got = shell_thumb.get(str(d / "clip.mp4"))
            print(f"WINTHUMB video {turn}: {got and got.size} in {time.perf_counter() - t:.3f} s")


class FolderPageTests(unittest.TestCase):
    def test_going_to_the_top_works_on_an_empty_list(self):
        """Qt's positionViewAtBeginning stops at the header's bottom when the list is empty: only toTop() may call it."""
        qml = (ROOT / "ui" / "Dashboard.qml").read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r"positionViewAtBeginning\(", qml)), 1)


class EditPictureTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.thumbs = [photo(self.root / f"t{n}.webp", n) for n in range(7)] + [photo(self.root / "tall.webp", 9, (500, 740))]
        self.dest = self.root / "out.webp"
        t = self.thumbs
        self.slices = [(t[3], 0.2, 0.5), (t[7], 0.7, 0.5), (t[0], 1.0, 0.5), (t[5], 0.0, 0.5)]

    def old(self, name="Ann", slices=None):
        """As 2.2.0 wrote it: nothing inside says how."""
        from PIL import Image
        from utils import folder_art
        folder_art.make(name, slices or self.slices, self.dest)
        with Image.open(self.dest) as im:
            im.load()
            im.info.pop("exif", None)
            Image.frombytes("RGB", im.size, im.convert("RGB").tobytes()).save(self.dest, "WEBP", quality=92)

    def same(self, got, want):
        self.assertEqual([Path(g["path"]).name if g else None for g in got], [w[0].name if w else None for w in want])
        for g, w in zip(got, want):
            if w:
                self.assertAlmostEqual(g["fx"], w[1], delta=0.02)

    def test_a_picture_remembers_how_it_was_made(self):
        from ui.dashboard import Dashboard
        from utils import folder_art
        folder_art.make("Ann \u2665", self.slices, self.dest, str(self.root))
        self.assertEqual(folder_art.recipe(self.dest)["slices"][0], ["t3.webp", 0.2, 0.5])          # not where the drive is
        name, got = Dashboard._made_from("Ann", self.dest, str(self.root), self.thumbs)
        self.assertEqual(name, "Ann \u2665")
        self.same(got, self.slices)

    def test_one_from_before_is_worked_out(self):
        from ui.dashboard import Dashboard
        from utils import folder_art
        self.old()
        self.assertEqual(folder_art.recipe(self.dest), {})
        name, got = Dashboard._made_from("Ann", self.dest, str(self.root), self.thumbs)
        self.assertEqual(name, "Ann")
        self.same(got, self.slices)
        two = [self.slices[0], self.slices[2]]
        self.old("", two)                                               # two slices, no name
        name, got = Dashboard._made_from("Ann", self.dest, str(self.root), self.thumbs)
        self.assertEqual(name, "")
        self.same(got, two)

    def test_six_slices(self):
        from ui.dashboard import Dashboard
        from utils import folder_art
        six = [(self.thumbs[n], 0.5, 0.5) for n in (5, 4, 3, 2, 1, 0)]
        self.assertEqual(folder_art.make("", six, self.dest, str(self.root)), 6)
        self.same(Dashboard._made_from("Ann", self.dest, str(self.root), self.thumbs)[1], six)

    def test_a_thumbnail_that_moved_or_went(self):
        from ui.dashboard import Dashboard
        from utils import folder_art
        folder_art.make("Ann", self.slices, self.dest, str(self.root))
        self.thumbs[3].rename(self.root / "renamed.webp")
        self.thumbs[0].unlink()
        left = [self.root / "renamed.webp", *self.thumbs[1:3], *self.thumbs[4:]]
        _name, got = Dashboard._made_from("Ann", self.dest, str(self.root), left)
        self.same(got, [(left[0], 0.2, 0.5), self.slices[1], None, self.slices[3]])

    def test_your_own_picture_is_not_editable(self):
        from ui.dashboard import save_folder_picture
        from utils import folder_art
        save_folder_picture(str(self.thumbs[0]), 0, 0, 1, 1, 0, self.dest)
        self.assertIsNone(folder_art.recipe(self.dest))
        self.assertIsNone(folder_art.recipe(self.root / "nothing.webp"))


if __name__ == "__main__":
    unittest.main()
