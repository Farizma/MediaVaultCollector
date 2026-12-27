"""Read-only media facts and raw frames, from a windowless libmpv (vo=null).

Not in the spec's file tree: probe and thumbnail grabber share one headless
player, so they live here instead of being written twice.
"""
import json
import logging
import os
import re
import time
from pathlib import Path

import utils  # noqa: F401  (puts bin/ on PATH before libmpv is loaded)

log = logging.getLogger(__name__)

_CODECS = {"h264": "H.264", "hevc": "HEVC", "av1": "AV1", "vp9": "VP9", "mpeg4": "MPEG-4",
           "mpeg2video": "MPEG-2", "vc1": "VC-1", "wmv3": "WMV"}


def resolution_label(w: int, h: int) -> str | None:
    if not h:
        return None
    if w >= 3600 or h >= 2000:
        return "4K"
    if w >= 2500 or h >= 1400:
        return "1440p"
    if w >= 1800 or h >= 1000:
        return "1080p"
    if w >= 1200 or h >= 700:
        return "720p"
    return f"{h}p"


def channel_label(raw: str) -> str:
    raw = (raw or "").lower()
    for key, label in (("7.1", "7.1"), ("5.1", "5.1"), ("stereo", "Stereo"), ("mono", "Mono")):
        if raw.startswith(key):
            return label
    return raw


# What a file says about itself becomes its tags, from every field (names as ffmpeg / mpv give them, any case) except
# these: its title, dates, numbering, and what the program that wrote it left behind.
_LISTS = ("genre", "keywords", "keyword", "tags", "category", "mood")                   # "Drama, Comedy" is two
_NAMES = ("artist", "album_artist", "performer", "actor", "director", "studio", "production_studio", "publisher", "network",
          "producer", "writer", "composer", "conductor", "album", "show", "copyright", "make", "model")
_TOGETHER = ("album", "artist", "album_artist", "performer", "actor", "director", "producer", "writer", "composer", "conductor")
_COMMA = r",(?!\s*(?:jr|sr|i{2,3}|iv)\b)"              # "Mia, Theo" is two people, "Ray Stone, Jr." is one
_SKIP = re.compile(r"^(title|sort[_-].*|.*[_-]sort|.*date.*|.*time.*|year|encod.*|.*encoder.*|.*encoding.*|tool|software|.*writing.*|major_brand|"
                   r"minor_version|compatible_brands|handler.*|vendor.*|language|lyrics.*|track.*|disc.*|episode.*|season.*|part.*|"
                   r"media_type|hd_video|gapless.*|compilation|purl|.*url.*|.*id|itun.*|wmfsdk.*|device.*|isvbr|is_.*|bps.*|number_of.*|"
                   r"_statistics.*|.*provider.*|.*version.*|rating|.*rating|location.*|xmp.*|cover.*|rotate|variant.*|android.*|"
                   r".*fullframerate.*|.*identifier.*)$")
_JUNK = {"unknown", "other", "none", "misc", "undefined", "n/a", "various", "various artists", "video", "default"}
MAX_TAGS = 30
READ = 2             # goes up when more is read from a file, so files already in the library are read again


def _field(key: str) -> str:
    """"com.apple.quicktime.make", "WM/Mood", "ALBUM ARTIST" -> make, mood, album_artist"""
    return re.sub(r"[ -]", "_", re.split(r"[./]", str(key).casefold())[-1])


def _pieces(key: str, value: str) -> list[str]:
    """One field as tag names. Free text (a comment, a description) is a tag when it is short, several when it is a
    list of short things, and none when it is prose."""
    if key in _NAMES:
        out = []
        for p in re.split(r"[;|\0\n]" + (f"|{_COMMA}" if key in _TOGETHER else ""), value, flags=re.I):   # "Blue Studio, Inc." is one
            both = re.split(r"\s+[x\u00D7]\s+", p.strip(), flags=re.I) if key in _TOGETHER else [p]
            out += both if len({b.casefold() for b in both}) > 1 else [p]        # "Hunter x Hunter" is one name
        return out
    parts = [p for p in re.split(r"[;,|\0\n#]", value) if p.strip()]
    if key in _LISTS or all(len(p.split()) <= 4 for p in parts):
        return parts
    return [value]


def embedded_tags(metadata: dict | None) -> list[str]:
    """Everything saved inside a file that can be a tag: genres, keywords, people, studio, album, comment and any other
    field. Links, codes, numbers and long text are left out."""
    data = {}
    for k, v in (metadata or {}).items():
        if v and not _SKIP.match(_field(k)):
            data.setdefault(_field(k), []).append(str(v))
    known = _LISTS + _NAMES
    keys = sorted(data, key=lambda k: known.index(k) if k in known else len(known))        # genres first: there is a limit
    out = {}
    for t in (" ".join(x.split()).strip(" #\"'") for k in keys for v in data[k] for x in _pieces(k, v)):
        if 2 <= len(t) <= 40 and t.casefold() not in _JUNK and re.search(r"[^\W\d_]", t) \
                and not re.search(r"https?:|www\.|\.com\b|[0-9a-f]{8}-[0-9a-f]{4}", t, re.I):
            out.setdefault(t.casefold(), t)
    return list(out.values())[:MAX_TAGS]


def _boxes(f, start: int, end: int):
    """(name, first byte, end) of each box in an MP4 between two places."""
    while start + 8 <= end:
        f.seek(start)
        head = f.read(16)
        if len(head) < 8:
            return
        size, body = int.from_bytes(head[:4], "big"), start + 8
        if size == 1:
            size, body = int.from_bytes(head[8:16], "big"), start + 16
        stop = end if size == 0 else start + size
        if stop < body or stop > end:
            return
        yield head[4:8], body, stop
        start = stop


def windows_fields(path) -> dict[str, str]:
    """What File Explorer's Details tab saves in an .mp4 or .mov where only Windows looks (the "Xtra" box: Tags,
    Directors, Producers, Publisher, Mood ...), which mpv does not report."""
    out = {}
    if Path(path).suffix.lower() not in (".mp4", ".m4v", ".mov"):
        return out
    try:
        with open(path, "rb") as f:
            spans = [(0, f.seek(0, 2))]
            for name in (b"moov", b"udta", b"Xtra"):
                spans = [(a, b) for s in spans for n, a, b in _boxes(f, *s) if n == name]
            for a, b in spans:
                f.seek(a)
                raw, at = f.read(min(b - a, 1 << 20)), 0
                while at + 12 <= len(raw):                  # size, name, how many values, then each: size, kind, value
                    size, n = int.from_bytes(raw[at:at + 4], "big"), int.from_bytes(raw[at + 4:at + 8], "big")
                    end, p = at + size, at + 8 + n + 4
                    if size < 12 or end > len(raw) or p > end:
                        break
                    values = []
                    while p + 6 <= end:
                        vs = int.from_bytes(raw[p:p + 4], "big")
                        if vs < 6 or p + vs > end:
                            break
                        if raw[p + 4:p + 6] == b"\0\x08":                                    # text
                            values.append(raw[p + 6:p + vs].decode("utf-16-le", "ignore").strip("\0"))
                        p += vs
                    if values:
                        out[raw[at + 8:at + 8 + n].decode("ascii", "ignore")] = ";".join(values)
                    at = end
    except OSError:
        log.debug("no Windows fields read from %s", path, exc_info=True)
    return out


def _stamp(path) -> int:
    """When the file last changed: its details are read again when this moves on."""
    try:
        return int(os.path.getmtime(path))
    except OSError:
        return 0


def unread(path, file_tags: str | None) -> bool:
    """Whether this file's own details have to be read (never read, by an older version, or the file changed)."""
    if not os.path.isfile(path):
        return False                          # its drive is away: another time
    try:
        d = json.loads(file_tags or "{}")
        return d.get("read") != READ or d.get("at") != _stamp(path)
    except (ValueError, AttributeError):
        return True


def unreadable(path) -> str:
    """Kept for a file nothing could be read from, so it is not tried again until it changes."""
    return json.dumps({"subs": None, "read": READ, "at": _stamp(path)})


class HeadlessPlayer:
    """libmpv with no window and no sound. Reusable: open() can be called again."""

    def __init__(self):
        import mpv
        self._p = mpv.MPV(vo="null", ao="null", pause=True, hr_seek="yes", keep_open="yes")

    def open(self, path, timeout: float = 8.0) -> bool:
        p, self._path = self._p, str(path)
        p.command("stop")  # clears the previous file's duration so we do not read stale values
        time.sleep(0.05)
        p.play(str(path))
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if p.duration and p.width:
                return True
            time.sleep(0.05)
        return bool(p.duration)

    def info(self) -> dict:
        p = self._p
        audio = p.audio_params or {}
        layout = " ".join(x for x in (channel_label(audio.get("channels", "")),
                                      (p.audio_codec_name or "").upper()) if x)
        fmt = p.video_format or ""
        fps = p.container_fps or p.estimated_vf_fps
        return {"duration": int(p.duration or 0),
                "frame_rate": round(float(fps), 3) if fps else None,
                "resolution": resolution_label(p.width or 0, p.height or 0),
                "codec": _CODECS.get(fmt, fmt.upper() or None),
                "audio_layout": layout or None,
                "file_tags": json.dumps({"hdr": self._hdr(), "tags": embedded_tags({**windows_fields(self._path), **(p.metadata or {})}),
                                         "subs": self._subs(), "read": READ, "at": _stamp(self._path)}, ensure_ascii=False)}

    def _subs(self) -> list[dict]:
        """The subtitle tracks inside the file (files beside it are looked up when they are shown)."""
        return [{"lang": t.get("lang") or "", "title": t.get("title") or "", "forced": bool(t.get("forced"))}
                for t in self._p.track_list or [] if t.get("type") == "sub" and not t.get("external")]

    def _hdr(self) -> str:
        v = self._p.video_params or {}
        if v.get("colormatrix") == "dolbyvision":
            return "Dolby Vision"
        return {"pq": "HDR10", "hlg": "HLG"}.get(v.get("gamma"), "")

    def frame_at(self, seconds: float):
        """Raw frame as a PIL image, straight into RAM (nothing is written to disk)."""
        p = self._p
        p.command("seek", seconds, "absolute+exact")
        time.sleep(0.05)
        for _ in range(60):
            if not p.seeking:
                break
            time.sleep(0.05)
        return p.screenshot_raw()

    def close(self) -> None:
        try:
            self._p.terminate()
        except Exception:
            log.debug("mpv terminate failed", exc_info=True)


def probe(path, player: HeadlessPlayer | None = None) -> dict:
    """Technical fields for media_items. Without libmpv only the container is known."""
    result = {"duration": None, "resolution": None, "codec": None, "audio_layout": None, "frame_rate": None, "file_tags": None,
              "container": Path(path).suffix.lower()}
    own = None
    try:
        hp = player or (own := HeadlessPlayer())
        if hp.open(path):
            result.update(hp.info())
    except Exception:
        log.warning("could not probe %s (is libmpv installed?)", path, exc_info=True)
    finally:
        if own:
            own.close()
    return result


EDGE = 0.08          # frames are never from the first or last 8 % (intros, credits, black)


def pick_times(duration: float, n: int = 4, rng=None) -> list[float]:
    """n moments to take frames at, chosen at random each time but spread out: the video between its first and last
    8 % cut in n equal parts, one moment anywhere in each."""
    import random
    rng = rng or random
    lo, hi = duration * EDGE, duration * (1 - EDGE)
    step = (hi - lo) / n
    return [lo + step * (i + rng.random()) for i in range(n)]


def slot_time(duration: float, n: int, i: int, rng=None) -> float:
    """A random moment in part i of n (as pick_times cuts the video): a reroll of one frame stays in its part."""
    import random
    rng = rng or random
    lo, hi = duration * EDGE, duration * (1 - EDGE)
    step = (hi - lo) / n
    return lo + step * (i + rng.random())


def frames_at(path, times: list[float]) -> list:
    """Frames at these moments (seconds), as PIL images held in RAM, each knowing where it is from (.info["at"]);
    None where one could not be read."""
    hp = HeadlessPlayer()
    try:
        if not hp.open(path):
            return [None] * len(times)
        out = []
        for t in times:
            f = hp.frame_at(t)
            if f is not None:
                f.info["at"] = t                     # where it is from, shown under it
            out.append(f)
        return out
    finally:
        hp.close()


def duration_of(path) -> float:
    hp = HeadlessPlayer()
    try:
        return hp.info()["duration"] if hp.open(path) else 0.0
    finally:
        hp.close()


def grab_frames(path, duration: float = 0.0, n: int = 4) -> list:
    """n frames from random moments (pick_times: new ones every time), as PIL images held in RAM."""
    duration = duration or duration_of(path)
    return [f for f in frames_at(path, pick_times(duration, n)) if f is not None] if duration else []
