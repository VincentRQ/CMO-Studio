"""Bounded playtest for a loaded scenario. Pause on unknown dialogs."""

import re
import time

from . import controller as c


def run(seconds, level, ack):
    if not 1 <= seconds <= 86400:
        raise ValueError("Duration must be 1 to 86400 seconds")
    h = c.main()
    title = c.w.GetWindowText(h)
    if not title or title.startswith("Command: Modern Operations"):
        raise RuntimeError("Load a scenario first")
    initial = set(c.windows())
    deadline = time.monotonic() + seconds
    finished = False

    def same():
        return c.w.IsWindow(h) and c.w.GetWindowText(c.check(h)) == title

    try:
        c.simrun(True, level)
        while same() and time.monotonic() < deadline:
            for x in c.windows():
                name = c.w.GetWindowText(x)
                if name in ("Scenario End", "Player Evaluation"):
                    print(name)
                    finished = True
                    return
                if re.fullmatch(r"\d+ new messages of type: .+", name):
                    if not ack:
                        raise RuntimeError("Game message awaiting acknowledgement")
                    toolbar = next(
                        (
                            hwnd
                            for hwnd, _, text in c.children(x)
                            if text == "ToolStrip1"
                        ),
                        x,
                    )
                    button = c.find(toolbar, "Close + Resume")
                    if not button:
                        raise RuntimeError("Unknown message toolbar")
                    c.pattern(button, "Invoke").Invoke()
                    print(name, flush=True)
                elif x not in initial and name and not c.w.IsWindowEnabled(h):
                    raise RuntimeError("Unexpected dialog. Inspect status.")
            time.sleep(0.2)
    finally:
        if not finished and same():
            c.simrun(False)
