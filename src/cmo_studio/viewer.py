"""A passive view of the private CMO window. Only the latest frame is kept."""

import threading
import time

import win32api as api
import win32con as C
import win32gui as w
import win32service as ws
from PIL import Image, ImageWin

from . import controller as cs

CLASS = "CMOStudio.PassiveView.1"
check = cs.check


def grab(h):
    import ctypes

    import win32ui as g
    from PIL import Image

    check(h)
    l, t, r, b = w.GetWindowRect(h)
    dx, dy = r - l, b - t
    src = w.GetWindowDC(h)
    a = g.CreateDCFromHandle(src)
    d = a.CreateCompatibleDC()
    bm = g.CreateBitmap()
    bm.CreateCompatibleBitmap(a, dx, dy)
    d.SelectObject(bm)
    try:
        if not ctypes.windll.user32.PrintWindow(h, d.GetSafeHdc(), 2):
            raise RuntimeError("No private frame")
        return Image.frombytes("RGB", (dx, dy), bm.GetBitmapBits(True), "raw", "BGRX")
    finally:
        d.DeleteDC()
        a.DeleteDC()
        w.ReleaseDC(h, src)
        w.DeleteObject(bm.GetHandle())


def monitors():
    return sorted(
        (api.GetMonitorInfo(h) for h, _, _ in api.EnumDisplayMonitors()),
        key=lambda info: (not info["Flags"], info["Work"][0] < 0, info["Work"]),
    )


def hide():
    h = w.FindWindow(CLASS, None)
    if h:
        w.PostMessage(h, C.WM_CLOSE, 0, 0)


def view(monitor=None, width=920, fps=2):
    if w.FindWindow(CLASS, None):
        raise RuntimeError("Viewer already open. Use hide before changing monitors.")
    displays = monitors()
    if monitor is None:
        monitor = min(2, len(displays))
    if (
        not 1 <= monitor <= len(displays)
        or not 320 <= width <= 8192
        or not 1 <= fps <= 8
    ):
        raise ValueError("Choose a listed monitor, width 320-8192 and fps 1-8")
    l, t, r, b = displays[monitor - 1]["Work"]
    width = min(width, r - l - 16, int((b - t - 16) * 16 / 9))
    height = int(width * 9 / 16)
    stop = threading.Event()
    ready = threading.Event()
    frames = []
    errors = []

    def capture():
        try:
            cs.desk = ws.OpenDesktop(cs.NAME, 0, False, 0x1FF)
            cs.desk.SetThreadDesktop()
            cs.w = w
            cs.ensure()
            while not stop.is_set():
                started = time.monotonic()
                try:
                    h = cs.main()
                except StopIteration:
                    break
                frame = grab(h)
                frame.thumbnail((width, height), Image.Resampling.BILINEAR)
                frames[:] = [frame]
                ready.set()
                stop.wait(max(0.02, 1 / fps - (time.monotonic() - started)))
        except Exception as exc:  # noqa: BLE001 - relay worker failures to the UI thread
            errors.append(exc)
        finally:
            ready.set()
            stop.set()

    threading.Thread(target=capture, daemon=True).start()
    if not ready.wait(20) or not frames:
        raise RuntimeError(str(errors or "No private game window to display"))

    def draw(dc):
        im = frames[0]
        x, y = (width - im.width) // 2, (height - im.height) // 2
        ImageWin.Dib(im).draw(dc, (x, y, x + im.width, y + im.height))

    def proc(h, msg, wp, lp):
        if msg == C.WM_NCHITTEST:
            return C.HTTRANSPARENT
        if msg == C.WM_MOUSEACTIVATE:
            return 3
        if msg in (0x317, 0x318):  # WM_PRINT, WM_PRINTCLIENT
            draw(wp)
            return 0
        if msg == C.WM_PAINT:
            dc, ps = w.BeginPaint(h)
            try:
                draw(dc)
            finally:
                w.EndPaint(h, ps)
            return 0
        if msg == C.WM_DESTROY:
            stop.set()
            return 0
        return w.DefWindowProc(h, msg, wp, lp)

    cls = w.WNDCLASS()
    cls.hInstance = api.GetModuleHandle(None)
    cls.lpszClassName = CLASS
    cls.hbrBackground = w.GetStockObject(C.BLACK_BRUSH)
    cls.lpfnWndProc = proc
    w.RegisterClass(cls)
    ex = 0x08000000 | C.WS_EX_TOOLWINDOW | C.WS_EX_LAYERED | C.WS_EX_TRANSPARENT
    h = w.CreateWindowEx(
        ex,
        CLASS,
        "CMO Studio live view",
        C.WS_POPUP,
        r - width - 8,
        b - height - 8,
        width,
        height,
        0,
        0,
        cls.hInstance,
        None,
    )
    try:
        w.SetLayeredWindowAttributes(h, 0, 255, C.LWA_ALPHA)
        w.SetWindowPos(
            h,
            C.HWND_TOP,
            r - width - 8,
            b - height - 8,
            width,
            height,
            C.SWP_NOACTIVATE | C.SWP_SHOWWINDOW,
        )
        last = None
        while not stop.is_set():
            if w.PumpWaitingMessages():
                break
            if frames[0] is not last:
                last = frames[0]
                w.InvalidateRect(h, None, False)
            time.sleep(0.03)
    finally:
        stop.set()
        if w.IsWindow(h):
            w.DestroyWindow(h)
    if errors:
        raise errors[0]
