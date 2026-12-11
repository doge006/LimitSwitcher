"""Give memory the app no longer uses back to the system once it settles.

After drawing (a panel, the menu, the full view) and at startup, the process holds pages it won't
touch again until something is drawn next. Trimming the working set hands them back; if they are
needed again, Windows brings them back from RAM (not disk), in microseconds. Once, a few seconds
after things settle; never while something is moving.

Two minutes after the last window closed (none opened since), what only drawing windows needs
goes too: fonts at every size they used, rasterised labels, the panel's outline. That lowers
private memory by several MB. Kept that long, a window opened again soon after opens as fast as
before; after it, the next one takes a few tens of ms more to load its fonts.
"""
import ctypes
import gc
import sys
import threading

RELEASE_AFTER = 120.0  # seconds with no window open before fonts and labels are let go

_timer = None
_release_timer = None
_lock = threading.Lock()


def windows_open():
    """Is a full view or a panel or menu open? (Modules not loaded have none.)"""
    full = sys.modules.get(__package__ + ".fullview")
    popups = sys.modules.get(__package__ + ".flyout")
    return bool((full is not None and len(full.FullView.open_views))
                or (popups is not None and getattr(getattr(popups, "Popup", None), "_windows", None)))


def trim():
    gc.collect()  # first: a window that went away without closing leaves no full view behind
    drawing = sys.modules.get(__package__ + ".flyout_render")  # never loaded just to be cleared
    if drawing is not None:  # decoded logos are only needed while something is drawn
        drawing.asset_source.cache_clear()
        if not windows_open():
            _schedule_release()
    gc.collect()
    _hand_back()


def release():
    """No window open for RELEASE_AFTER: let go of fonts, labels and the panel's outline (the
    taskbar makes the few it uses again on its next draw). A window open now keeps them."""
    drawing = sys.modules.get(__package__ + ".flyout_render")
    if drawing is None or windows_open():
        return
    drawing.release()
    gc.collect()
    _hand_back()


def _hand_back():
    if sys.platform.startswith("linux"):
        try:  # glibc keeps freed memory for the next allocation; hand it back
            ctypes.CDLL(None).malloc_trim(0)
        except (OSError, AttributeError):  # another C library
            pass
    if sys.platform == "win32":
        kernel32 = ctypes.windll.kernel32
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        kernel32.SetProcessWorkingSetSize.argtypes = (ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t)
        kernel32.SetProcessWorkingSetSize(kernel32.GetCurrentProcess(), ctypes.c_size_t(-1), ctypes.c_size_t(-1))


def _schedule_release():
    global _release_timer
    with _lock:
        if _release_timer is not None:
            _release_timer.cancel()
        _release_timer = threading.Timer(RELEASE_AFTER, release)
        _release_timer.daemon = True
        _release_timer.start()


def trim_soon(delay=5.0):
    """Trim `delay` seconds from now (a later call moves it)."""
    global _timer
    with _lock:
        if _timer is not None:
            _timer.cancel()
        _timer = threading.Timer(delay, trim)
        _timer.daemon = True
        _timer.start()
