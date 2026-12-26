"""Find a Steam installation locally. Explicit choices always win."""

import os
import re
from pathlib import Path

FOLDER = "Command - Modern Operations"


def libraries(steam):
    steam = Path(steam)
    yield steam
    vdf = steam / "steamapps" / "libraryfolders.vdf"
    if vdf.is_file():
        for match in re.finditer(
            r'"path"\s+"([^"]+)"',
            vdf.read_text(encoding="utf8", errors="replace"),
            re.IGNORECASE,
        ):
            yield Path(match[1].replace("\\\\", "\\"))


def roots():
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            yield Path(winreg.QueryValueEx(key, "SteamPath")[0])
    except OSError:
        pass
    for env in ("ProgramFiles(x86)", "ProgramFiles"):
        if os.getenv(env):
            yield Path(os.environ[env]) / "Steam"


def find_game(given=None, steam_roots=None):
    path = given or os.getenv("CMO_HOME")
    if path:
        options = [Path(path).expanduser()]
    else:
        options = [
            lib / "steamapps" / "common" / FOLDER
            for root in (roots() if steam_roots is None else steam_roots)
            for lib in libraries(root)
        ]
    for candidate in options:
        if (candidate / "Command.exe").is_file():
            return candidate.resolve()
    raise FileNotFoundError(
        "Could not locate Command.exe. Set CMO_HOME or pass --game with the game directory."
    )
