"""Drive the Command editor and simulation without changing the input desktop."""

import argparse
import sys
from pathlib import Path


def parser():
    p = argparse.ArgumentParser(prog="cmo-studio", description=__doc__)
    p.add_argument(
        "--game",
        type=Path,
        help="folder containing Command.exe (default CMO_HOME or Steam)",
    )
    p.add_argument(
        "--visible",
        action="store_true",
        help="Use the actual Studio-launched game window on the normal desktop",
    )
    sub = p.add_subparsers(dest="command", required=True)

    def cmd(name, help):
        return sub.add_parser(name, help=help, description=help)

    cmd("doctor", "Locate Command and report the current desktop")
    cmd("start", "Launch Command (private unless --visible)")
    cmd("status", "List Studio game windows and handles")
    cmd(
        "place", "Move the real game window to a monitor without activating it"
    ).add_argument("monitor", type=int)
    cmd("monitors", "List monitors in viewer order")
    v = cmd(
        "view",
        "Mirror the main game window without activating it. Stop with Ctrl+C or hide.",
    )
    v.add_argument("--monitor", type=int, help="monitor number from monitors")
    v.add_argument("--width", type=int, default=920)
    v.add_argument("--fps", type=int, default=1)
    cmd("hide", "Close the passive viewer")
    for action, text in [
        ("load", "Load a scenario for play"),
        ("edit", "Open a scenario in the editor"),
    ]:
        cmd(action, text).add_argument("file", type=Path)
    cmd("side", "Choose a playable side and enter the scenario").add_argument("name")
    cmd("begin", "Accept the scenario features screen")
    cmd("run", "Start or resume the simulation").add_argument(
        "level", nargs="?", type=int, choices=range(6), help="speed dropdown index"
    )
    watch = cmd("watch", "Run a bounded playtest and pause when the timer expires")
    watch.add_argument("seconds", type=int, help="wall clock duration")
    watch.add_argument("--level", type=int, choices=range(6))
    watch.add_argument(
        "--ack-messages",
        action="store_true",
        help="dismiss standard game message popups with Close + Resume",
    )
    cmd("pause", "Pause the simulation")
    cmd("console", "Open the editor Lua console")
    cmd("lua", "Run trusted editor Lua from a UTF-8 file or stdin").add_argument(
        "file", nargs="?", type=Path
    )
    m = cmd("menu", "List or invoke an exact top-level menu item")
    m.add_argument("group")
    m.add_argument("item", nargs="?")
    for action, desc, fields in [
        ("tree", "List UI Automation controls", ["filter?"]),
        ("read", "Read native window text", []),
        ("controls", "List visible native child windows", []),
        ("invoke", "Invoke a named control or #automationId", ["name"]),
        ("button", "Press a native button with this exact caption", ["name"]),
        ("set-value", "Update an Automation value", ["id", "value"]),
        ("write", "Fill a native edit handle with a UTF-8 file", ["file"]),
        ("close", "Request a window close", []),
    ]:
        item = cmd(action, desc)
        item.add_argument(
            "handle", help="main or decimal handle from status or controls"
        )
        for key in fields:
            item.add_argument(
                key.rstrip("?"),
                **({"nargs": "?", "default": ""} if key.endswith("?") else {}),
            )
    return p


def execute(a):
    import pywintypes

    from . import controller as c

    op = a.command
    if a.visible and op in ("view", "hide"):
        raise ValueError("The mirror only applies to private sessions")
    if op in ("monitors", "view", "hide"):
        from . import viewer

        if op == "monitors":
            for i, d in enumerate(viewer.monitors(), 1):
                print(i, d["Device"], d["Work"], "primary" if d["Flags"] else "")
            return
        if op == "hide":
            return viewer.hide()
        c.configure(a.game)
        return viewer.view(a.monitor, a.width, a.fps)
    c.configure(a.game, visible=a.visible)
    if op == "doctor":
        print("Command", c.EXE)
        print("Input desktop", c.inputdesk())
        for d in ["Lua", "Logs", "Scenarios"]:
            print(d, "present" if (c.GAME / d).is_dir() else "missing")
        return
    try:
        c.connect(op == "start")
    except pywintypes.error as e:
        if e.winerror == 2 and op == "status":
            print("Studio is closed")
            return
        raise
    if op == "start":
        return c.start()
    if op == "status":
        return c.show()
    if op == "place":
        return c.place(a.monitor)
    if op == "menu":
        return c.menu(a.group, a.item)
    if op == "console":
        return print(c.console())
    if op == "lua":
        return c.lua(
            a.file.read_text(encoding="utf-8-sig") if a.file else sys.stdin.read()
        )
    if op in ("load", "edit"):
        return c.loadgame(a.file, editor=op == "edit")
    if op == "side":
        return c.side(a.name)
    if op == "begin":
        return c.invoke(
            c.window("Scenario Features & Realism Options", 30), "Begin Scenario"
        )
    if op == "watch":
        from . import watch

        return watch.run(a.seconds, a.level, a.ack_messages)
    if op == "run":
        return c.simrun(True, a.level)
    if op == "pause":
        return c.simrun(False)
    h = c.main() if a.handle == "main" else c.check(int(a.handle))
    if op == "tree":
        return c.walk(h, a.filter)
    if op == "read":
        return print(c.fieldtext(h))
    if op == "controls":
        return print(*c.children(h), sep="\n")
    if op == "invoke":
        return (
            c.invoke(h, aid=a.name[1:])
            if a.name.startswith("#")
            else c.invoke(h, a.name)
        )
    if op == "button":
        return c.click(h, a.name)
    if op == "set-value":
        return c.commit(h, a.id, a.value)
    if op == "write":
        return c.settext(h, Path(a.file).read_text(encoding="utf-8-sig"))
    if op == "close":
        return c.close(h)
    raise ValueError(op)


def main():
    args = parser().parse_args()
    if sys.platform != "win32":
        raise SystemExit("CMO Studio requires Windows.")
    try:
        execute(args)
    except KeyboardInterrupt:
        return 130
    except StopIteration:
        raise SystemExit("No main Command window found. Check status.")
    except Exception as error:  # noqa: BLE001 - command-line error boundary
        raise SystemExit(f"{type(error).__name__}: {error}")


if __name__ == "__main__":
    sys.exit(main())
