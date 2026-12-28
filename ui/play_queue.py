"""The play queue: what plays after this video. One list for the library window and the player (`Queue` in QML);
the app asks for its head to know what is up next, and a video leaves the list when it starts."""
from __future__ import annotations

import json
import os

from PySide6.QtCore import Property, QAbstractListModel, QModelIndex, Qt, Signal, Slot

import database as db
from utils import scraper


class PlayQueue(QAbstractListModel):
    TITLE, META, THUMB = (Qt.UserRole + i for i in range(1, 4))
    NAMES = {TITLE: b"title", META: b"meta", THUMB: b"thumb"}
    changed = Signal()

    def __init__(self, closed, parent=None):
        """closed() -> the private folders (ids) not signed in to: their videos leave the queue."""
        super().__init__(parent)
        self._closed, self._rows = closed, []

    def roleNames(self):
        return self.NAMES

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._rows)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self._rows):
            return None
        row = self._rows[index.row()]
        if role == self.THUMB and row["thumb"] is None:       # looked up when the row is first drawn
            row["thumb"] = self.thumb(row["item"])
        return row.get({self.TITLE: "title", self.META: "meta", self.THUMB: "thumb"}.get(role, ""))

    @staticmethod
    def thumb(item) -> str:
        """A wide picture of a title: an episode's own still first, a cover if there is nothing wide."""
        if not item:
            return ""
        from .dashboard import FolderIndex, wide_picture
        files = FolderIndex()
        p = scraper.still_path(item)
        if not files.has(p):
            p = wide_picture({**item, "key": item["uuid"]}, item, files) or scraper.cover_path(item, files.has)
        return files.card(p) if files.has(p) else ""

    @staticmethod
    def _row(path: str) -> dict:
        from .dashboard import display_titles, duration_label
        item = db.get_media_by_path(path)
        if not item:                       # a file that is not in the library
            return {"path": path, "item": None, "title": os.path.splitext(os.path.basename(path))[0], "meta": "", "thumb": "", "secs": 0}
        title = item["title"] if item["media_type"] == "show" else display_titles(item)[0]
        return {"path": item["file_path"], "item": item, "title": scraper.untag(title), "thumb": None, "secs": item["duration"] or 0,
                "meta": duration_label(item["duration"]) if item["duration"] else ""}

    def _hidden(self, row, dirs) -> bool:
        return bool(row["item"]) and row["item"]["parent_directory_id"] in dirs

    def _done(self):
        # a private folder's titles are never written down, so they cannot show before you sign in
        private = db.private_dirs()
        db.set_setting("play_queue", json.dumps([r["path"] for r in self._rows if not self._hidden(r, private)]))
        self.changed.emit()

    def load(self):
        try:
            paths = [p for p in json.loads(db.get_setting("play_queue") or "[]") if isinstance(p, str)]
        except (ValueError, TypeError):
            paths = []
        self.beginResetModel()
        self._rows = [self._row(p) for p in paths]
        self.endResetModel()
        self.refresh()
        self.changed.emit()

    def refresh(self):
        """The library changed: new titles and places; what was deleted or locked away goes."""
        closed, rows = self._closed(), []
        for r in self._rows:
            if r["item"]:
                item = db.get_media(r["item"]["uuid"])
                if not item or item["parent_directory_id"] in closed:
                    continue
                r = {**self._row(item["file_path"]), "thumb": r["thumb"]} if item != r["item"] else r
            rows.append(r)
        same = [r["path"] for r in rows] == [r["path"] for r in self._rows]
        if same and all(a is b for a, b in zip(rows, self._rows)):
            return
        if same:                           # only titles or progress: the list stays where it is
            self._rows = rows
            self.dataChanged.emit(self.index(0), self.index(len(rows) - 1))
            return
        self.beginResetModel()
        self._rows = rows
        self.endResetModel()
        self._done()

    @Property(int, notify=changed)
    def count(self):
        return len(self._rows)

    @Property(str, notify=changed)
    def summary(self):
        from .dashboard import duration_label
        n, secs = len(self._rows), sum(r["secs"] for r in self._rows)
        return (f"{n} video{'s' if n != 1 else ''}" + (f" \u00B7 {duration_label(secs)}" if secs else "")) if n else ""

    def add(self, paths, at: int = -1) -> int:
        """Put these files in at a place (-1: the end). A video is in the queue once. Returns how many are new."""
        have = {os.path.normcase(r["path"]) for r in self._rows}
        new = []
        for p in paths:
            if os.path.normcase(p) not in have:
                have.add(os.path.normcase(p))
                new.append(self._row(p))
        if not new:
            return 0
        at = at if 0 <= at <= len(self._rows) else len(self._rows)
        self.beginInsertRows(QModelIndex(), at, at + len(new) - 1)
        self._rows[at:at] = new
        self.endInsertRows()
        self._done()
        return len(new)

    @Slot(int, int)
    def move(self, a: int, b: int):
        n = len(self._rows)
        if a == b or not (0 <= a < n and 0 <= b < n):
            return
        self.beginMoveRows(QModelIndex(), a, a, QModelIndex(), b + 1 if b > a else b)
        self._rows.insert(b, self._rows.pop(a))
        self.endMoveRows()
        self._done()

    @Slot(int)
    def remove(self, i: int):
        if 0 <= i < len(self._rows):
            self.beginRemoveRows(QModelIndex(), i, i)
            del self._rows[i]
            self.endRemoveRows()
            self._done()

    @Slot()
    def clear(self):
        if self._rows:
            self.beginResetModel()
            self._rows = []
            self.endResetModel()
            self._done()

    def path_at(self, i: int) -> str:
        return self._rows[i]["path"] if 0 <= i < len(self._rows) else ""

    def head(self) -> dict | None:
        """The first one that can play now (a drive may be unplugged: its videos wait in the list)."""
        return next((r for r in self._rows if os.path.isfile(r["path"])), None)

    def take(self, path: str):
        """This video starts: it leaves the list."""
        at = os.path.normcase(path)
        self.remove(next((i for i, r in enumerate(self._rows) if os.path.normcase(r["path"]) == at), -1))
