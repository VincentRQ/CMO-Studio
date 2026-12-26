"""Control isolated or visibly launched Command windows by handle."""

import ctypes as ct
import json
import os
import time
from pathlib import Path

import psutil
import win32api as api
import win32con as C
import win32process as proc
import win32service as ws

from .discovery import find_game

NAME = "CMO_Studio"

GAME = EXE = None


VISIBLE = False
owner = None


def configure(game=None, *, visible=False):
    global GAME, EXE, VISIBLE, owner
    VISIBLE = visible
    owner = None
    GAME = find_game(game)
    EXE = GAME / "Command.exe"


def desktop(d):
    return ws.GetUserObjectInformation(d, 2)


def current():
    return desktop(ws.GetThreadDesktop(api.GetCurrentThreadId()))


def inputdesk():
    return desktop(ws.OpenInputDesktop(0, False, 1))


def owner_file():
    return Path(os.environ["LOCALAPPDATA"]) / "CMO-Studio" / "visible.json"


def owns(pid):
    if not VISIBLE:
        return True
    if not owner or owner[0] != pid:
        return False
    try:
        p = psutil.Process(pid)
        return p.create_time() == owner[1] and Path(p.exe()).samefile(EXE)
    except (psutil.Error, OSError):
        return False


def ensure():
    if VISIBLE:
        if current().casefold() != "default":
            raise RuntimeError("Visible Studio requires the normal Windows desktop")
        return
    if current() != NAME or inputdesk().casefold() == NAME.casefold():
        raise RuntimeError("Studio must be on an isolated non-input desktop.")


def connect(create=False):
    global desk, w
    if GAME is None:
        configure()
    global owner
    if VISIBLE:
        ensure()
        desk = ws.OpenDesktop("Default", 0, False, 0x41)
        owner = None
        try:
            record = json.loads(owner_file().read_text("utf8"))
            owner = (int(record["pid"]), float(record["created"]))
            if not owns(owner[0]):
                owner = None
        except (FileNotFoundError, ValueError, TypeError, KeyError, OverflowError):
            owner = None
    elif create:
        desk = ws.CreateDesktop(NAME, 0, 0x1FF, None)
    else:
        desk = ws.OpenDesktop(NAME, 0, False, 0x1FF)
    if not VISIBLE and current() != NAME:
        desk.SetThreadDesktop()
    ensure()
    import win32gui as w

    global core, ui
    import comtypes.client as cl

    core = cl.GetModule("UIAutomationCore.dll")
    ui = cl.CreateObject(core.CUIAutomation, interface=core.IUIAutomation)


def windows():
    ensure()
    found = []

    def visit(h, _):
        _, pid = proc.GetWindowThreadProcessId(h)
        if owns(pid) and w.IsWindowVisible(h) and psutil.pid_exists(pid):
            try:
                if Path(psutil.Process(pid).exe()).samefile(EXE):
                    found.append(h)
            except (OSError, psutil.Error):
                pass

    import pywintypes

    try:
        pool = desk.EnumDesktopWindows()
    except pywintypes.error:
        if not ct.windll.user32.GetTopWindow(0):
            pool = []
        else:
            raise
    for h in pool:
        try:
            visit(int(h), 0)
        except pywintypes.error:
            continue
    return found


def show():
    print("Control desktop", current(), "Input desktop", inputdesk())
    for h in windows():
        print(
            h,
            proc.GetWindowThreadProcessId(h)[1],
            w.GetClassName(h).split(".")[0],
            w.GetWindowText(h)[:120],
        )


def check(h):
    ensure()
    _, p = proc.GetWindowThreadProcessId(h)
    if (
        not owns(p)
        or not Path(psutil.Process(p).exe()).samefile(EXE)
        or w.GetAncestor(h, 2) not in {int(x) for x in desk.EnumDesktopWindows()}
    ):
        raise RuntimeError("Outside CMO Studio")
    return h


def start():
    global owner
    ensure()
    for process in psutil.process_iter(["name", "exe"]):
        if (process.info["name"] or "").lower() == "command.exe":
            path = process.info["exe"]
            if not path or Path(path).samefile(EXE):
                raise RuntimeError(
                    "Command is already running. Use status, or exit Command before starting Studio."
                )
    info = proc.STARTUPINFO()
    info.lpDesktop = r"WinSta0\CMO_Studio"
    if VISIBLE:
        target = owner_file()
        target.parent.mkdir(parents=True, exist_ok=True)
        info.lpDesktop = "WinSta0\\Default"
        info.dwFlags = C.STARTF_USESHOWWINDOW
        info.wShowWindow = C.SW_SHOWNOACTIVATE
    ph, _, pid, _ = proc.CreateProcess(
        str(EXE), '"' + str(EXE) + '"', None, None, False, 0, None, str(GAME), info
    )
    if VISIBLE:
        owner = (pid, psutil.Process(pid).create_time())
        staging = target.with_suffix(f".{pid}.tmp")
        staging.write_text(
            json.dumps({"pid": pid, "created": owner[1]}), encoding="utf8"
        )
        staging.replace(target)
    print("Started", pid, "on", current(), flush=True)
    time.sleep(3)
    status = proc.GetExitCodeProcess(ph)
    if status != 259:
        raise RuntimeError(f"Command exited with code {status}")
    show()


def root(h):
    return ui.ElementFromHandle(check(h))


def els(h, scope=4):
    z = root(h).FindAll(scope, ui.CreateTrueCondition())
    return [z.GetElement(i) for i in range(z.Length)]


def find(h, name="", aid=""):
    return root(h).FindFirst(
        4, ui.CreatePropertyCondition(30011 if aid else 30005, aid or name)
    )


def pattern(el, key):
    return el.GetCurrentPattern(
        getattr(core, "UIA_" + key + "PatternId")
    ).QueryInterface(getattr(core, "IUIAutomation" + key + "Pattern"))


def children(h):
    res = []

    def see(x, _):
        if w.IsWindowVisible(x):
            res.append((x, w.GetClassName(x).split(".")[0:2], w.GetWindowText(x)[:180]))

    w.EnumChildWindows(check(h), see, 0)
    return res


def window(name, timeout=6):
    end = time.time() + timeout
    while True:
        for h in windows():
            if w.GetWindowText(h) == name:
                return h
        if time.time() > end:
            show()
            raise TimeoutError(name)
        time.sleep(0.15)


def invoke(h, name="", aid=""):
    e = find(h, name, aid)
    if not e:
        raise ValueError((name, aid))
    pattern(e, "Invoke").Invoke()


def click(h, name):
    (x,) = [x for x, _, t in children(h) if t == name]
    w.PostMessage(check(x), C.BM_CLICK, 0, 0)


def main():
    handles = [
        h for h in windows() if "Command: Modern Operations v" in w.GetWindowText(h)
    ]
    if not handles:
        raise StopIteration
    if len(handles) != 1:
        raise RuntimeError("Multiple game windows in Studio")
    return handles[0]


def place(monitor):
    """Move the visible game to another display without activating it."""
    if not VISIBLE:
        raise ValueError("Use --visible for the real window")
    from .viewer import monitors

    screens = monitors()
    if not 1 <= monitor <= len(screens):
        raise ValueError("Choose a display number from monitors")
    h = check(main())
    if w.IsIconic(h):
        raise ValueError("Restore the minimised game first")
    left, top, right, bottom = screens[monitor - 1]["Work"]
    l, t, r, b = w.GetWindowRect(h)
    zoomed = w.GetWindowPlacement(h)[1] == C.SW_SHOWMAXIMIZED
    dx = max(0, (r - l - w.GetClientRect(h)[2]) // 2) if zoomed else 0
    width = right - left + 2 * dx
    height = bottom - top + 2 * dx
    if not zoomed:
        width = min(width, r - l)
        height = min(height, b - t)
    w.SetWindowPos(
        check(h),
        C.HWND_TOP,
        left - dx,
        top - dx,
        width,
        height,
        C.SWP_NOACTIVATE | C.SWP_NOOWNERZORDER,
    )
    print("Main window", w.GetWindowRect(h))


def menu(group, item=None):
    h = main()
    el = find(h, group)
    if not el:
        raise RuntimeError(group)
    pattern(el, "ExpandCollapse").Expand()
    time.sleep(0.2)
    if not item:
        nodes = el.FindAll(2, ui.CreateTrueCondition())
        print([nodes.GetElement(i).CurrentName for i in range(nodes.Length)])
        pattern(el, "ExpandCollapse").Collapse()
    else:
        # WinForms builds menu items lazily after a scenario switch. Only
        # repeat discovery. Invoking a mutating menu item twice is unsafe.
        condition = ui.CreatePropertyCondition(30005, item)
        for attempt in range(16):
            it = el.FindFirst(2, condition)
            if it:
                break
            if attempt in (5, 11):
                ensure()
                pattern(el, "ExpandCollapse").Collapse()
                time.sleep(0.25)
                pattern(el, "ExpandCollapse").Expand()
            time.sleep(0.2)
        if not it:
            raise ValueError((group, item))
        pattern(it, "Invoke").Invoke()
        time.sleep(0.55)


def close(h):
    w.PostMessage(check(h), C.WM_CLOSE, 0, 0)
    time.sleep(0.33)


def fieldtext(h):
    n = w.SendMessage(check(h), C.WM_GETTEXTLENGTH, 0, 0) + 2
    buf = ct.create_unicode_buffer(n)
    ct.windll.user32.SendMessageW(h, C.WM_GETTEXT, n, buf)
    return buf.value


def settext(h, text):
    w.SendMessage(check(h), C.WM_SETTEXT, 0, text)
    if fieldtext(h).replace("\r", "") != text.replace("\r", ""):
        raise RuntimeError("Field update failed")


def console():
    if "Lua Console v2" not in [w.GetWindowText(h) for h in windows()]:
        menu("Editor", "Lua Script Console")
    return window("Lua Console v2")


def lua(source, timeout=95):
    import datetime
    import uuid

    if (GAME / "Lua" / "cmo_studio_request.lua").exists():
        raise FileExistsError(
            "Studio Lua request already present. Check for another client or inspect the leftover request."
        )
    if not source.strip():
        raise ValueError("Blank Lua request")
    h = console()
    ctl = children(h)
    (edit,) = [x for x, c, t in ctl if "Scintilla" in c]
    (out,) = [x for x, c, t in ctl if "EDIT" in c]
    (run,) = [x for x, c, t in ctl if t.startswith("RUN")]
    tag = "STUDIO" + uuid.uuid4().hex[:12]
    hook = "ScenEdit_RunScript('cmo_studio_request.lua')"
    data = ct.create_string_buffer(160)

    def read():
        ct.windll.user32.SendMessageA(check(edit), C.WM_GETTEXT, len(data), data)
        return data.value.decode("ascii", errors="replace")

    if w.SendMessage(check(edit), 2006, 0, 0) == 0:
        for ch in hook:
            w.SendMessage(check(edit), C.WM_CHAR, ord(ch), 1)
    if read() != hook or w.SendMessage(check(edit), 2006, 0, 0) != len(hook):
        raise RuntimeError("Other console input present. Studio left it untouched.")
    path = GAME / "Lua" / "cmo_studio_request.lua"
    log = GAME / "Logs" / ("LuaHistory_" + datetime.date.today().isoformat() + ".txt")
    until = time.time() + timeout
    while not w.IsWindowEnabled(check(run)) or "(0/3)" in w.GetWindowText(run):
        if time.time() > until:
            raise TimeoutError("Command console cooldown")
        time.sleep(0.4)
    offset = log.stat().st_size if log.exists() else 0
    payload = f"--- {tag}\nprint('{tag}:START')\nlocal ok,result=pcall(function()\n{source}\nend)\nprint('{tag}:END '..tostring(ok)..' '..tostring(result))\n"
    with path.open("x", encoding="utf8") as f:
        f.write(payload)
    try:
        w.PostMessage(check(run), C.BM_CLICK, 0, 0)
        until = time.time() + timeout
        while time.time() < until:
            time.sleep(0.16)
            if log.exists():
                with log.open("rb") as f:
                    f.seek(offset)
                    rows = f.read().decode("utf8", errors="replace").replace("\r", "")
                if (
                    tag + ":START" in rows
                    and tag + ":END " in rows
                    and "\n" in rows.split(tag + ":END ", 1)[1]
                ):
                    reply = (
                        rows.split(tag + ":START")[-1].split(tag + ":END ")[0].strip()
                    )
                    status = rows.split(tag + ":END ")[1].splitlines()[0]
                    print(reply)
                    if not status.startswith("true "):
                        raise RuntimeError(status)
                    if status != "true nil":
                        print(status[5:])
                    return
        raise TimeoutError(fieldtext(out)[-480:])
    finally:
        if path.exists() and path.read_text(encoding="utf8") == payload:
            path.unlink()


def simrun(start, level=None):
    h = main()
    if level is not None:
        from comtypes.automation import VARIANT

        p = pattern(find(h, aid="TimeComboBox"), "ItemContainer")
        el = None
        for i in range(level + 1):
            el = p.FindItemByProperty(el, 0, VARIANT())
            if not el:
                raise ValueError("Speed index missing")
        si = pattern(el, "SelectionItem")
        if not si.CurrentIsSelected:
            si.Select()
    target = "PlayButton" if start else "PauseButton"
    e = root(h).FindFirst(
        4,
        ui.CreateOrCondition(
            *[
                ui.CreatePropertyCondition(30011, n)
                for n in ("PlayButton", "PauseButton")
            ]
        ),
    )
    if not e:
        raise RuntimeError("No clock control")
    if e.CurrentAutomationId == target:
        pattern(e, "Invoke").Invoke()


class LogTail:
    """Ignore stale events and incomplete lines, even on the first run of a day."""

    def __init__(self, path):
        self.path = path
        self.offset = path.stat().st_size if path.exists() else 0

    def poll(self):
        if not self.path.exists():
            return []
        with self.path.open("rb") as f:
            if self.path.stat().st_size < self.offset:
                self.offset = 0
            f.seek(self.offset)
            block = f.read()
        complete = block[: block.rfind(b"\n") + 1]
        self.offset += len(complete)
        return complete.decode("utf-8", "replace").splitlines()


def loadgame(path, editor=False):
    path = Path(path).resolve(strict=True)
    if path.suffix.lower() not in (".scen", ".save"):
        raise ValueError(path)
    h = window("Command")
    invoke(h, aid="Button_LoadScenario" if editor else "Button_NewGame")
    h = window("Load Scenario", 15)
    time.sleep(0.7)
    click(h, "Browse...")
    d = window("Open", 10)
    time.sleep(0.35)
    ids = {
        w.GetDlgCtrlID(x): x for x, c, t in children(d) if c[0] in ("Edit", "Button")
    }
    settext(ids[1148], str(path))
    if w.GetWindowText(check(ids[1])) != "&Open":
        raise RuntimeError("Expected the Open dialog")
    w.PostMessage(check(ids[1]), C.BM_CLICK, 0, 0)
    time.sleep(2)


def side(which):
    h = window("Side selection and briefing", 16)
    limit = time.monotonic() + 25
    while True:
        boxes = [x for x, c, t in children(h) if "COMBOBOX" in c]
        if len(boxes) == 1:
            cb = check(boxes[0])
            count = w.SendMessage(cb, C.CB_GETCOUNT, 0, 0)
            if count > 0:
                break
        if time.monotonic() > limit:
            raise TimeoutError("No populated side selector")
        time.sleep(0.2)
    choices = []
    for i in range(count):
        buf = ct.create_unicode_buffer(512)
        if w.SendMessage(cb, C.CB_GETLBTEXTLEN, i, 0) >= 511:
            raise ValueError("Side name")
        ct.windll.user32.SendMessageW(cb, C.CB_GETLBTEXT, i, buf)
        choices.append(buf.value)
    print("Playable sides", choices)
    if choices.count(which) != 1:
        raise ValueError("Choose a unique side from the list")
    ix = choices.index(which)
    if w.SendMessage(cb, C.CB_GETCURSEL, 0, 0) != ix:
        w.SendMessage(check(cb), C.CB_SETCURSEL, ix, 0)
        w.SendMessage(
            check(w.GetParent(cb)),
            C.WM_COMMAND,
            api.MAKELONG(w.GetDlgCtrlID(cb), C.CBN_SELCHANGE),
            cb,
        )
    if w.SendMessage(check(cb), C.CB_GETCURSEL, 0, 0) != ix:
        raise RuntimeError("Side did not change")
    time.sleep(0.5)
    click(h, "Enter scenario")
    time.sleep(1)


def walk(h, query=""):
    # Cache a single snapshot. During combat transient controls can disappear
    # between FindAll and hundreds of individual Current* property calls.
    from comtypes import COMError

    cache = ui.CreateCacheRequest()
    for pid in (30004, 30011, 30005):
        cache.AddProperty(pid)
    import sys

    count = 0

    def emit(e):
        nonlocal count
        line = f"{count} {e.CachedLocalizedControlType} {e.CachedAutomationId} {(e.CachedName or '')[:95]}"
        if query.casefold() in line.casefold():
            print(line)
        count += 1

    # Inspect modal windows separately using their own handles. Asking Windows
    # for WebView descendants of an owned popup can fail the entire snapshot.
    cache.AddProperty(30003)
    children = root(h).FindAllBuildCache(2, ui.CreateTrueCondition(), cache)
    for i in range(children.Length):
        child = children.GetElement(i)
        emit(child)
        if child.CachedControlType == 50032:
            continue
        try:
            items = child.FindAllBuildCache(4, ui.CreateTrueCondition(), cache)
            for j in range(items.Length):
                emit(items.GetElement(j))
        except COMError as err:
            print(
                f"Skipped subtree {i} ({err.hresult}). Inspect controls for native handles.",
                file=sys.stderr,
            )


def commit(h, name, text):
    e = find(check(h), aid=name)
    pattern(e, "Value").SetValue(text)
    if pattern(e, "Value").CurrentValue != text:
        raise RuntimeError("Value mismatch")


def html(h, path, opened=False):
    if not opened:
        click(h, "Edit HTML")
    box = window("Edit Html")
    (edit,) = [x for x, c, t in children(box) if "EDIT" in c]
    data = Path(path).read_text(encoding="utf8")
    settext(edit, "<BODY>" + data + "</BODY>")
    click(box, "OK")
    time.sleep(0.55)
    click(h, "OK")
    time.sleep(0.35)
