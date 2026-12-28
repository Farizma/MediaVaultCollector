"""2.3.0: the play queue, autoplay (When a video ends > Play the next video), Up Next for both, and more video types."""
import json
import os
import re
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("LOCALAPPDATA", tempfile.mkdtemp())

import database as db  # noqa: E402
import main  # noqa: E402
import setup  # noqa: E402
from player.player_engine import PlayerEngine, Session  # noqa: E402
from ui.play_queue import PlayQueue  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        db.init_db()
        db.set_setting("play_queue", "")
        self.dir = db.norm(tempfile.mkdtemp())
        self.closed = set()
        self.q = PlayQueue(lambda: self.closed)

    def film(self, name, parent=None, **more):
        p = db.norm(os.path.join(self.dir, name + ".mkv"))
        Path(p).parent.mkdir(parents=True, exist_ok=True)
        Path(p).touch()
        db.add_items([{"uuid": db.file_id(p), "file_path": p, "parent_directory_id": parent, "title": os.path.basename(name),
                       "media_type": "movie", "duration": 60, **more}])
        return p

    def names(self):
        return [r["title"] for r in self.q._rows]


class QueueTests(Base):
    def test_add_move_remove_and_kept(self):
        a, b, c = (self.film(n) for n in "ABC")
        self.assertEqual(self.q.add([a, b, a]), 2)          # once each
        self.assertEqual(self.q.add([c, b], 0), 1)
        self.assertEqual(self.names(), ["C", "A", "B"])
        self.q.move(0, 2)
        self.assertEqual(self.names(), ["A", "B", "C"])
        self.q.move(2, 1)
        self.assertEqual(self.names(), ["A", "C", "B"])
        self.q.move(0, 9)                                   # nowhere: nothing happens
        self.q.remove(1)
        self.assertEqual((self.names(), self.q.count), (["A", "B"], 2))
        again = PlayQueue(lambda: set())
        again.load()
        self.assertEqual([r["path"] for r in again._rows], [a, b])

    def test_a_bad_saved_queue_is_empty(self):
        for bad in ("{", "3", '[1, null]'):
            db.set_setting("play_queue", bad)
            self.q.load()
            self.assertEqual(self.q.count, 0)

    def test_missing_file_waits_and_the_next_one_plays(self):
        a, b = self.film("Gone"), self.film("Here")
        self.q.add([a, b])
        os.remove(a)
        self.assertEqual(self.q.head()["path"], b)
        self.q.take(b)
        self.assertEqual((self.names(), self.q.head()), (["Gone"], None))

    def test_deleted_and_private_titles_leave(self):
        d = db.add_directory(os.path.join(self.dir, "P"), "P", False)
        a, b, c = self.film("A1"), self.film("P/B1", d), self.film("C1")
        self.q.add([a, b, c])
        with mock.patch.object(db, "private_dirs", return_value={d}):
            self.q.move(0, 1)
            self.assertNotIn(b, json.loads(db.get_setting("play_queue")))       # never written down
            self.assertEqual(self.q.count, 3)
            self.closed = {d}
            self.q.refresh()
        self.assertEqual(self.names(), ["A1", "C1"])
        db.update_media(db.file_id(a), title="Renamed")
        self.q.refresh()
        self.assertEqual(self.names(), ["Renamed", "C1"])


class NextTests(Base):
    def app(self, order=(), at_end="close"):
        a = types.SimpleNamespace(db=db, ready=True, _order=list(order), queue=self.q,
                                  engine=types.SimpleNamespace(session=None, at_end=at_end),
                                  dashboard=types.SimpleNamespace(_target=lambda k: db.get_media(k)))
        a._following = types.MethodType(main.App._following, a)
        a.set_next = types.MethodType(main.App.set_next, a)
        a.resolve = types.MethodType(main.App.resolve, a)
        return a

    def test_queue_then_autoplay_in_the_order_shown(self):
        a, b, c = (self.film(n) for n in ("N1", "N2", "N3"))
        ids = [db.file_id(p) for p in (c, a, b)]            # the list on screen: 3, 1, 2
        app = self.app(ids)
        s = app.resolve(c)
        self.assertIsNone(s.next_path)                      # closes at the end, as before
        app.engine.at_end = "next"
        app.engine.session = s
        app.set_next()
        self.assertEqual((s.next_path, s.next_kind), (a, "video"))
        self.q.add([b])
        app.set_next()
        self.assertEqual((s.next_path, s.next_kind), (b, "queue"))
        s = app.resolve(b)                                  # it starts: off the queue; last in the list, so nothing after
        self.assertEqual((self.q.count, s.next_path), (0, None))

    def test_the_card_shows_the_episodes_own_still(self):
        from utils import cardcache, scraper
        a, b = (self.film(f"Harbour/Harbour S01E0{n}", media_type="show") for n in (1, 2))
        app = self.app()
        self.assertEqual((app.resolve(a).next_path, app.resolve(a).next_thumb), (b, ""))         # no picture yet
        for p in (scraper.thumb_path(db.get_media_by_path(b)), scraper.still_path(db.get_media_by_path(b))):
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"x")
            self.assertEqual(os.path.basename(cardcache.local_path(app.resolve(a).next_thumb)), p.name)      # the series', then its own

    def test_autoplay_in_a_folder_outside_the_library(self):
        for n in ("Trip 10.ts", "Trip 2.MP4", "notes.txt"):
            Path(self.dir, n).touch()
        app = self.app(at_end="next")
        s = app.resolve(os.path.join(self.dir, "Trip 2.MP4"))
        self.assertEqual(s.next_title, "Trip 10")
        self.assertIsNone(app.resolve(os.path.join(self.dir, "Trip 10.ts")).next_path)

    def test_box_set_goes_on_to_its_next_film_first(self):
        a, b, c = (self.film(n) for n in ("S1", "S2", "Z"))
        with db._tx() as cx:
            cx.executemany("UPDATE media_items SET collection_id=990077, release_date=? WHERE file_path=?", [("2001", a), ("2002", b)])
        app = self.app(["set:990077", db.file_id(c)], "next")
        self.assertEqual(app.resolve(a).next_path, b)
        self.assertEqual(app.resolve(b).next_path, c)


class Core:
    name, level, at, length, eof = "mpv", 0, 1.0, 100.0, False

    def __getattr__(self, _):
        return lambda *a, **k: None

    def state(self):
        return "eof" if self.eof else "playing"

    def pos(self):
        return self.at

    def dur(self):
        return self.length

    def playing(self):
        return True


class UpNextTests(Base):
    def setUp(self):
        super().setUp()
        self.e = PlayerEngine(lambda p: None, None)
        self.e.core = Core()
        self.e.session = Session(path="x.mkv", next_path="y.mkv", next_title="Y", next_kind="queue")
        self.e._chapters_checked = True
        self.left = None
        for name, fn in (("_hud_alive", lambda: None), ("_save", lambda *a, **k: None), ("stop", lambda: None),
                         ("_publish", lambda pos, dur, playing, left: setattr(self, "left", left))):
            p = mock.patch.object(self.e, name, side_effect=fn)
            p.start()
            self.addCleanup(p.stop)

    def tick(self, at, length=100.0):
        self.e.core.at, self.e.core.length = at, length
        self.e._tick()
        return self.left

    def test_a_few_seconds_before_the_end(self):
        self.assertEqual(self.tick(90), 0)
        self.assertEqual(self.tick(93.5), 7)
        self.assertEqual(self.tick(4, 12.0), 0)             # a short clip: its last third
        self.assertEqual(self.tick(9.5, 12.0), 3)
        self.e.session.next_kind = "episode"                # as before for an episode
        self.assertEqual(self.tick(86), 15)

    def test_a_queue_filled_on_the_black_end_screen_waits(self):
        self.e.at_end, self.e.session.next_path, self.e.core.eof = "black", None, True
        self.tick(100)
        self.e.session.next_path = "y.mkv"
        with mock.patch.object(self.e, "_open", return_value=True) as op:
            self.tick(100)
            op.assert_not_called()
            self.e.playNext()
            self.tick(100)
            op.assert_called_once_with("y.mkv")


class InsideTheFileTests(Base):
    def test_every_field_that_fits_a_tag(self):
        from utils.media_probe import embedded_tags
        got = embedded_tags({"ALBUM": "Summer Trips", "comment": "sunset, drone; https://x.example", "TITLE": "Hi", "encoder": "Lavf60",
                             "description": "A long walk along the coast, with friends and dogs, before the rain came down on us all.",
                             "com.apple.quicktime.model": "Phone 9", "WM/Mood": "Calm", "major_brand": "isom", "creation_time": "2026-01-01T00Z",
                             "genre": "Travel", "Made for": "Grandma's birthday", "WM/WMContentID": "{A1B2C3D4-0000-1111-2222-333344445555}", "track": "3/9"})
        self.assertEqual(got, ["Travel", "Calm", "Summer Trips", "Phone 9", "sunset", "drone", "Grandma's birthday"])
        self.assertEqual(embedded_tags({"comment": "Our first trip, all of us"}), ["Our first trip", "all of us"])
        self.assertEqual(embedded_tags({"comment": "Shot by Mia on the old pier"}), ["Shot by Mia on the old pier"])

    def test_names_joined_by_an_x(self):
        from utils.media_probe import embedded_tags
        self.assertEqual(embedded_tags({"album": "Flick x Karma X Kasdaq \u00d7 Iliya"}), ["Flick", "Karma", "Kasdaq", "Iliya"])
        self.assertEqual(embedded_tags({"artist": "Mia Stone x Theo; Ann"}), ["Mia Stone", "Theo", "Ann"])
        self.assertEqual(embedded_tags({"album": "Hunter x Hunter"}), ["Hunter x Hunter"])
        self.assertEqual(embedded_tags({"album": "Xavier Box"}), ["Xavier Box"])
        long = " x ".join(f"Somebody {c}" for c in "ABCDEF")            # longer than one tag may be, but its names are not
        self.assertEqual(len(embedded_tags({"album": long})), 6)

    def test_names_joined_by_a_comma_or_semicolon(self):
        from utils.media_probe import embedded_tags
        for joined in ("Flick, Karma, Kasdaq", "Flick;Karma; Kasdaq", "Flick,Karma x Kasdaq", "Flick | Karma, Kasdaq,"):
            self.assertEqual(embedded_tags({"album": joined}), ["Flick", "Karma", "Kasdaq"], joined)
        self.assertEqual(embedded_tags({"artist": "Ray Stone, Jr., Ann"}), ["Ray Stone, Jr.", "Ann"])
        self.assertEqual(embedded_tags({"publisher": "Blue Studio, Inc."}), ["Blue Studio, Inc."])

    def test_what_explorer_saves_for_windows_only(self):
        from utils.media_probe import windows_fields
        be = lambda n, size=4: n.to_bytes(size, "big")
        box = lambda name, body: be(len(body) + 8) + name + body

        def entry(name, *values):
            body = be(len(name)) + name + be(len(values))
            for kind, v in values:
                body += be(len(v) + 6) + be(kind, 2) + v
            return be(len(body) + 4) + body
        text = lambda t: (8, (t + "\0").encode("utf-16-le"))
        xtra = entry(b"WM/Category", text("Sea"), text("Boats")) + entry(b"WM/SharedUserRating", (19, be(99, 8))) + entry(b"WM/Director", text("Mia"))
        good = box(b"ftyp", b"isom") + box(b"moov", box(b"mvhd", b"\0" * 9) + box(b"udta", box(b"meta", b"xx") + box(b"Xtra", xtra)))
        p = Path(self.dir, "x.mp4")
        p.write_bytes(good)
        self.assertEqual(windows_fields(p), {"WM/Category": "Sea;Boats", "WM/Director": "Mia"})
        for cut in range(0, len(good), 3):                  # a damaged file: whatever is there, never an error
            p.write_bytes(good[:cut])
            windows_fields(p)
        p.write_bytes(good.replace(be(2) + be(14), be(2) + b"\xff" * 4))
        windows_fields(p)
        self.assertEqual(windows_fields(Path(self.dir, "none.mp4")), {})

    def test_read_again_when_the_file_changes(self):
        import watcher
        from utils import media_probe
        d = db.get_directory(db.add_directory(self.dir, "Edited", False))
        p = self.film("Edited", d["id"], file_tags='{"hdr": "", "tags": [], "subs": []}')           # read by 2.2.2
        uid = db.file_id(p)
        found = []

        def probe(path, hp=None):
            return {"file_tags": json.dumps({"tags": found[:], "subs": [], "read": media_probe.READ, "at": media_probe._stamp(path)})}
        with mock.patch.object(watcher, "_headless", return_value=mock.Mock()), mock.patch.object(watcher.media_probe, "probe", side_effect=probe):
            self.assertEqual(watcher.read_file_tags(only={p}, directory=d), 1)
            self.assertEqual(watcher.read_file_tags(only={p}, directory=d), 0)       # nothing new
            found.append("Harbour day")
            os.utime(p, (1, 1))
            w = watcher.Watcher(lambda ids: None)
            w._pending = {d["id"]: {"add": {p}, "delete": set(), "scan": set(), "nfos": set()}}
            w._flush()                                                                # Explorer saved new details
        self.assertIn("auto:Harbour day", db.tags_for(uid))


class FileTypeTests(unittest.TestCase):
    def test_setup_cleans_up_every_type(self):
        iss = (ROOT / "installer.iss").read_text(encoding="utf-8-sig")
        self.assertEqual(tuple(re.findall(r"Classes\\(\.\w+)\\OpenWithProgids", iss)), setup.EXTENSIONS)
        from watcher import VIDEO_EXTS
        self.assertLessEqual(VIDEO_EXTS, set(setup.EXTENSIONS))

    @unittest.skipUnless(sys.platform == "win32", "Windows registry")
    def test_an_older_entry_gets_the_new_types(self):
        with mock.patch.object(setup, "file_types_command", return_value="x"), mock.patch.object(setup, "_open_command", return_value="x"), \
                mock.patch.object(setup, "register_file_types") as reg, mock.patch.object(setup, "_offered", side_effect=lambda e: e != ".ts"):
            setup.refresh_file_types()
        reg.assert_called_once()


if __name__ == "__main__":
    unittest.main()
