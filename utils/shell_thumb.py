"""The thumbnail Windows shows for a file in File Explorer (IShellItemImageFactory). Windows answers from its own cache
when it has one, and makes it otherwise. None where there is no usable one: not on Windows, no codec for the video, or a
picture that would look wrong on a wide card (small, upright like a poster saved in the file, or black)."""
import ctypes
import logging
import sys

from PIL import Image, ImageStat

log = logging.getLogger(__name__)
WIDE, LEAST = 960, 480                    # asked for; and at least this wide, or a frame from the video looks better
_THUMBNAIL_ONLY = 0x8                     # SIIGBF: never the file type's icon


def usable(img: Image.Image) -> bool:
    if img.width < LEAST or img.width < img.height * 1.2:
        return False
    grey = ImageStat.Stat(img.convert("L"))
    return grey.mean[0] > 10 and grey.stddev[0] > 4          # not a black (or one-coloured) first frame


def get(path: str) -> Image.Image | None:
    """A usable thumbnail, or None."""
    if sys.platform != "win32":
        return None
    try:
        img = _from_shell(str(path))
    except OSError as e:                  # no thumbnail for this file: the usual answer, not a problem
        log.debug("no Windows thumbnail for %s: %s", path, e)
        return None
    return img if img and usable(img) else None


class _Guid(ctypes.Structure):
    _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]


class _Size(ctypes.Structure):
    _fields_ = [("cx", ctypes.c_long), ("cy", ctypes.c_long)]


class _Bitmap(ctypes.Structure):
    _fields_ = [("type", ctypes.c_long), ("width", ctypes.c_long), ("height", ctypes.c_long), ("stride", ctypes.c_long),
                ("planes", ctypes.c_ushort), ("bits", ctypes.c_ushort), ("data", ctypes.c_void_p)]


class _Header(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("width", ctypes.c_long), ("height", ctypes.c_long), ("planes", ctypes.c_ushort),
                ("bits", ctypes.c_ushort), ("compression", ctypes.c_uint32), ("image", ctypes.c_uint32),
                ("x", ctypes.c_long), ("y", ctypes.c_long), ("used", ctypes.c_uint32), ("important", ctypes.c_uint32)]


# IShellItemImageFactory {bcc18b79-ba16-442f-80c4-8a59c30c463b}
_FACTORY = _Guid(0xBCC18B79, 0xBA16, 0x442F, (ctypes.c_ubyte * 8)(0x80, 0xC4, 0x8A, 0x59, 0xC3, 0x0C, 0x46, 0x3B))


def _from_shell(path: str) -> Image.Image | None:
    P = ctypes.c_void_p
    ole, shell = ctypes.OleDLL("ole32"), ctypes.OleDLL("shell32")
    begun = ctypes.WinDLL("ole32").CoInitializeEx(None, 0x2 | 0x4) >= 0    # an apartment of its own, as shell calls want
    item, bitmap = P(), P()
    try:
        make = shell.SHCreateItemFromParsingName
        make.argtypes = [ctypes.c_wchar_p, P, ctypes.POINTER(_Guid), ctypes.POINTER(P)]
        make(path, None, ctypes.byref(_FACTORY), ctypes.byref(item))
        get_image = ctypes.WINFUNCTYPE(ctypes.HRESULT, _Size, ctypes.c_int, ctypes.POINTER(P))(3, "GetImage")
        get_image(item, _Size(WIDE, WIDE), _THUMBNAIL_ONLY, ctypes.byref(bitmap))
        return _pixels(bitmap)
    finally:
        if bitmap:
            drop = ctypes.WinDLL("gdi32").DeleteObject
            drop.argtypes = [P]
            drop(bitmap)
        if item:
            ctypes.WINFUNCTYPE(ctypes.c_ulong)(2, "Release")(item)
        if begun:
            ole.CoUninitialize.restype = None
            ole.CoUninitialize()


def _pixels(bitmap) -> Image.Image | None:
    P = ctypes.c_void_p
    gdi, user = ctypes.WinDLL("gdi32"), ctypes.WinDLL("user32")
    gdi.GetObjectW.argtypes = [P, ctypes.c_int, P]
    gdi.GetDIBits.argtypes = [P, P, ctypes.c_uint, ctypes.c_uint, P, P, ctypes.c_uint]
    user.GetDC.argtypes, user.GetDC.restype = [P], P
    user.ReleaseDC.argtypes = [P, P]
    info = _Bitmap()
    if not gdi.GetObjectW(bitmap, ctypes.sizeof(info), ctypes.byref(info)):
        return None
    w, h = info.width, abs(info.height)
    head = _Header(ctypes.sizeof(_Header), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)          # -h: first row on top
    data = ctypes.create_string_buffer(w * h * 4)
    dc = user.GetDC(None)
    try:
        rows = gdi.GetDIBits(dc, bitmap, 0, h, data, ctypes.byref(head), 0)
    finally:
        user.ReleaseDC(None, dc)
    return Image.frombytes("RGB", (w, h), data.raw, "raw", "BGRX") if rows == h else None
