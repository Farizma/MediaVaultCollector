"""A generated folder picture: up to six vertical slices of the folder's thumbnails, side by side, with the name on a
slanted white tag bottom right. 16:9, like the folder cards. ui/FolderArt.qml previews the same geometry.

How it was made (the name, and each slice's picture and place) is written inside the picture itself, so it can be edited
later. One made before 2.2.1 has none: recover() finds its slices again by looking for them in the thumbnails."""
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps

from utils.picture import pillow_image

W, H = 1280, 720
SLICES = 6                                       # at most; four to start with
# the name tag, in picture pixels (FolderArt.qml uses the same numbers)
TAG_H, TAG_PAD, TAG_SLANT, TAG_FONT = 130, 36, 72, 80
TAG_FILL, TAG_INK = (255, 255, 255, 235), (22, 22, 24, 255)
BOLD = ("C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/segoeuib.ttf", "DejaVuSans-Bold.ttf", "Arial Bold.ttf")


def _font(size: int):
    for n in BOLD:
        try:
            return ImageFont.truetype(n, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def top_of(item: dict, root: str) -> str:
    """The subfolder of the tab's root that a title sits in ("~" for a loose file at the root)."""
    parts = os.path.relpath(item["file_path"], root).split(os.sep, 1)
    return parts[0] if len(parts) > 1 else "~"


def candidates(items: list[dict], root: str, rel: str) -> list[Path]:
    """Every thumbnail already made for this folder's titles (the cover where a title has none), newest first."""
    from utils import scraper
    found: dict[Path, None] = {}                      # a series' episodes share one thumbnail: once is enough
    for it in sorted(items, key=lambda i: i.get("added_at") or "", reverse=True):
        if top_of(it, root) != rel:
            continue
        for p in (scraper.thumb_path(it), scraper.cover_path(it, os.path.isfile)):
            if os.path.isfile(p):
                found[Path(p)] = None
                break
    return list(found)


def make(name: str, slices: list[tuple[Path, float, float]], dest: Path, root: str = "") -> int:
    """Write the picture to dest (WebP). slices: (picture, fx, fy), left to right; fx / fy (0..1) say which part of the
    picture shows in its slice. root: the library folder they are in (the picture remembers them relative to it, so it
    can still be edited after the folder moves). Returns how many were drawn; with none, nothing is written."""
    canvas = Image.new("RGB", (W, H))
    ready, used = [], []
    for path, fx, fy in slices[:SLICES]:
        try:
            ready.append((pillow_image(path).convert("RGB"), min(1.0, max(0.0, fx)), min(1.0, max(0.0, fy))))
            used.append([_short(path, root), round(ready[-1][1], 4), round(ready[-1][2], 4)])
        except (OSError, ValueError):
            continue
    if not ready:
        return 0
    for n, (img, fx, fy) in enumerate(ready):
        x0, x1 = round(n * W / len(ready)), round((n + 1) * W / len(ready))
        canvas.paste(ImageOps.fit(img, (x1 - x0, H), Image.Resampling.LANCZOS, centering=(fx, fy)), (x0, 0))
    canvas = _tag(canvas, (name or "").strip())
    dest.parent.mkdir(parents=True, exist_ok=True)
    exif = Image.Exif()
    exif[NOTE] = json.dumps({"mediavault": 1, "name": (name or "").strip(), "slices": used})
    canvas.save(dest, "WEBP", quality=92, exif=exif)
    return len(ready)


# ---------------------------------------------------------------- editing one again

NOTE = 0x010E                                    # EXIF ImageDescription
OLD_SIZES = {(1280, 720), (1024, 1024)}          # what the generator wrote before 2.2.1 (1.5.14: square); your own are 768 x 432


def _short(path, root: str) -> str:
    p = os.path.abspath(path)
    try:
        rel = os.path.relpath(p, root) if root else p
    except ValueError:                           # another drive (MediaVault's own cache)
        return p
    return p if rel.startswith("..") else rel


def recipe(path) -> dict | None:
    """How a generated picture was made: {name, slices: [[picture, fx, fy]]}; {} when it was generated but does not say
    (before 2.2.1); None when MediaVault did not generate it."""
    try:
        with Image.open(path) as im:
            size, note = im.size, im.getexif().get(NOTE)
    except (OSError, ValueError):
        return None
    try:
        got = json.loads(note) if note else {}
        if got.get("mediavault") == 1:
            return {"name": str(got["name"]), "slices": [[str(p), float(x), float(y)] for p, x, y in got["slices"]]}
    except (ValueError, KeyError, TypeError, AttributeError):
        pass
    return {} if size in OLD_SIZES else None


def tagged(path) -> bool:
    """Whether a generated picture has the white name tag (its bottom right corner, beside the letters)."""
    with Image.open(path) as im:
        im = im.convert("RGB")
        return min(im.getpixel((im.width - 6, im.height - 12))) > 200


def _slide(strip: Image.Image, img: Image.Image, near=None) -> tuple[float, float, float]:
    """Where in img the strip was cut: (difference, fx, fy). The strip is as high as a slice; img is scaled to fill it,
    and slides along the side that is left over. near: (fx, fy, reach in pixels) looks only around there."""
    w, h = strip.size
    seen = (0, 0, w, h * (H - TAG_H) // H)        # the name tag covers the rest
    want = strip.crop(seen)
    s = max(w / img.width, h / img.height)
    img = img.resize((max(w, round(img.width * s)), max(h, round(img.height * s))), Image.Resampling.BILINEAR)
    ox, oy = img.width - w, img.height - h
    over = max(ox, oy)
    at = range(over + 1)
    if near:
        mid = round((near[0] if ox >= oy else near[1]) * over)
        at = range(max(0, mid - near[2]), min(over, mid + near[2]) + 1)
    best = (999.0, 0.5, 0.5)
    for d in at:
        x, y = (d, oy // 2) if ox >= oy else (ox // 2, d)
        diff = sum(ImageChops.difference(want, img.crop((x, y, x + w, y + seen[3]))).tobytes()) / (w * seen[3] * 3)     # ImageStat is 10x slower
        if diff < best[0]:
            f = d / over if over else 0.5
            best = (diff, f, 0.5) if ox >= oy else (diff, 0.5, f)
    return best


SAME = 14                                        # mean difference (0..255) up to which a slice counts as found


def recover(path, thumbs: list[Path], only: list[int] | None = None, count: int = 0,
            step=lambda n, of: None) -> list[list | None]:
    """The slices of a generated picture, found again in the folder's thumbnails: [[picture, fx, fy] or None], left to
    right. only: just these slices (the others are None). count: how many slices it has (0: worked out). step(n, of): thumbnails read so
    far. Every thumbnail is compared tiny first; only the likeliest are looked at more closely."""
    tiny, low, high, LIKELY = 18, 72, 360, 10
    with Image.open(path) as im:
        pic = im.convert("RGB")
    small = []

    def read(p):
        try:
            img = pillow_image(p).convert("RGB")
            img.thumbnail((low * 4, low * 4), Image.Resampling.BILINEAR)
            mini = img.copy()
            mini.thumbnail((tiny * 4, tiny * 4), Image.Resampling.BOX)
            return p, img, mini
        except (OSError, ValueError):
            return None
    with ThreadPoolExecutor(min(8, os.cpu_count() or 2)) as pool:
        for n, got in enumerate(pool.map(read, thumbs), 1):
            step(n, len(thumbs))
            if got:
                small.append(got)

    def strip(n, of, h):
        x0, x1 = round(n * pic.width / of), round((n + 1) * pic.width / of)
        return pic.crop((x0, 0, x1, pic.height)).resize((max(1, round((x1 - x0) * h / pic.height)), h), Image.Resampling.BILINEAR)

    best, best_found = [], -1.0
    for of in ([count] if count else range(4, 0, -1)):        # before 2.2.1 there were four at most
        out = []
        for n in range(of):
            if (only is not None and n not in only) or not small:
                out.append(None)
                continue
            rough, target = strip(n, of, tiny), strip(n, of, low)
            likely = sorted(small, key=lambda t: _slide(rough, t[2])[0])[:LIKELY]
            (diff, fx, fy), p = min(((_slide(target, img), p) for p, img, _mini in likely), key=lambda r: r[0][0])
            if diff > SAME:
                out.append(None)
                continue
            _d, fx, fy = _slide(strip(n, of, high), pillow_image(p).convert("RGB"), (fx, fy, high // low + 2))
            out.append([p, fx, fy])
        found = [s[0] for s in out if s]
        share = len(set(found)) / of                      # one picture cut in four is one slice, not four
        if share > best_found:
            best, best_found = out, share
        if share == 1:
            break
    return best


def _tag(canvas: Image.Image, name: str) -> Image.Image:
    if not name:
        return canvas
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    room = W * 0.92 - 2 * TAG_PAD - TAG_SLANT
    size = TAG_FONT
    font = _font(size)
    while size > 40 and draw.textlength(name, font=font) > room:
        size -= 4
        font = _font(size)
    while len(name) > 1 and draw.textlength(name, font=font) > room:
        name = name.rstrip("\u2026")[:-1] + "\u2026"
    left = W - (draw.textlength(name, font=font) + 2 * TAG_PAD + TAG_SLANT)
    top = H - TAG_H
    draw.polygon([(left + TAG_SLANT, top), (W, top), (W, H), (left, H)], fill=TAG_FILL)
    draw.text((W - TAG_PAD, top + TAG_H / 2), name, font=font, fill=TAG_INK, anchor="rm")
    return Image.alpha_composite(canvas.convert("RGBA"), layer).convert("RGB")
