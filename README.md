# CMO Studio

Control **Command: Modern Operations** from PowerShell, a test runner or a local coding assistant. Use the real game window with `--visible`, or launch on a private Windows desktop by default. An optional click-through viewer mirrors the private map.

This is an independent Windows alpha. You need your own game installation. The first test environment used the English Steam edition of Command 1.10 build 1900.27, 64-bit Python 3.14 and Windows. The editor Lua console, menus and WinForms controls can change with game updates.

## Install

Exit Command after saving your work. Steam should already be running for the Steam edition. From a source checkout in PowerShell, use Python 3.11 or later.

```powershell
py -m venv .venv
$studio = ".\.venv\Scripts\cmo-studio.exe"
.\.venv\Scripts\python.exe -m pip install .
& $studio doctor
& $studio start
& $studio status
```

If discovery misses the installation, set `$env:CMO_HOME` to the directory containing `Command.exe` or use `--game "full game folder"` before the command. Wait for the start menu. If a warning appears, use `status` and `controls` to inspect it. A command like `button 12345 Ok` addresses an exact private window handle. Replace the example number with the handle from your own session.

## Work in the real game window

For a visible session replace the two launch and status commands above with these. Wait for the main window before placing it. Omit `place` to leave it where Command opens.

```powershell
& $studio --visible start
& $studio --visible status
& $studio monitors
& $studio --visible place 2
& $studio --visible edit "C:\Scenarios\My Test.scen"
& $studio --visible side "Blue"
& $studio --visible lua examples\summary.lua
```

Keep `--visible` before each command for this session. Studio checks the executable, process ID and creation time saved in `%LOCALAPPDATA%\CMO-Studio\visible.json`. It ignores games launched normally. If the record is lost, save and exit the game manually before relaunching.

Studio addresses game controls directly. It never types into the foreground application or moves the pointer. Command itself may activate its own windows at startup or when opening a dialogue. Use the private desktop if uninterrupted focus is essential. Avoid interacting with the same controls while a command runs.

## Open a scenario

Use a copy while testing. The editor and the normal game have different startup screens.

```powershell
& $studio edit "C:\Scenarios\My Test.scen"
& $studio side "Blue"
& $studio lua examples\summary.lua
& $studio lua examples\selection.lua
& $studio menu Editor
```

Choose the name of a playable side in that file. If the file goes straight to the map, skip the side selector. The editor console needs the game's Lua and Logs directories to be writable. Save from the editor using its own File menu. Studio never saves on exit.

For a normal playtest from the start menu, use the following sequence.

```powershell
& $studio load "C:\Scenarios\My Test.scen"
& $studio side "Blue"
& $studio begin
& $studio watch 30 --level 2
& $studio status
```

`watch` measures wall time. It requests a pause when the timer expires and stops on the end screen. Add `--ack-messages` only for unattended runs where automatically choosing **Close + Resume** on standard message windows is intended. An unexpected modal can interrupt the run. Inspect the game after any error. `run 2` and `pause` work independently. Speed levels 0–5 select dropdown positions. Command may slow down during combat.

## Watch the map

```powershell
& $studio monitors
& $studio view --monitor 2 --width 960 --fps 1
```

Use Ctrl+C in that terminal or `cmo-studio hide` in another. The viewer needs a main game window. The default position is the bottom right of a secondary display if available. Mouse clicks go to the application underneath. Start at one frame per second. Higher rates can trigger repeated paint requests in Command during combat. The viewer keeps one frame in memory and has no recording function. It captures the main map with PrintWindow. GPU surfaces, toolbars and separate dialogs can appear blank or incomplete. Use `status` and `tree` for dialogs.

## Inspect and control a Studio session

| Command | Purpose |
| --- | --- |
| `status` | Current session windows, handles, process IDs and titles |
| `tree main` or `tree 12345 Briefing` | Accessible controls with optional text filtering |
| `controls 12345` | Child handles, classes and captions |
| `menu File` | Inspect the current menu |
| `menu File "Start Menu"` | Invoke an exact menu item |
| `invoke 12345 "#Button_NewGame"` | Invoke by automation ID or accessible name |
| `button 12345 "Ok"` | Press a native button with an exact caption |
| `read 12345` / `write 12345 text.txt` | Read or replace a native text field |
| `set-value 12345 FieldId "new value"` | Set an accessible value |
| `close 12345` | Request that a window close |
| `menu File Exit` | Request game exit, then inspect any confirmation with `status` |

Command names and arguments are case-sensitive where the game is. Window handles expire. Inspect each new dialog before acting. Some custom controls only exist as pixels. Studio does not implement every drag gesture or modal flow.

## How commands reach the game

* By default the launcher sets the new process desktop to `WinSta0\CMO_Studio`. Commands check the desktop and game executable. There is no input-desktop switch, global keyboard or mouse injection, clipboard dependency, server or network listener.
* Windows UI Automation and messages address game controls. The CLI can be called directly by an assistant or a build script. Commands that mutate the same game should run serially.
* For trusted Lua the editor runs a temporary `Lua\cmo_studio_request.lua` file. Unique start and end markers in the current Lua history identify the response. The client respects the console cooldown and refuses to overwrite another request or unrelated console text. Following an interrupted run, inspect any remaining request before removing it. Use `status` and the game log before retrying a timed-out mutation.
* The private desktop separates input. The application still uses the same Windows account, files, game settings, sound output and Steam session. Run only trusted scenarios, scripts and commands. Keep backups. Avoid starting a second copy of Command.

## Contributing

Run `python -m pip install -e .` in a virtual environment, then `python -m unittest discover -s tests`. Tests use temporary folders and mocked controls. For a live check follow the [manual smoke test](TESTING.md). When reporting a problem include the game build, UI language, Python version, command and exact error. Remove personal paths and scenario details from logs.

## Licence

Starting with 0.2.0, CMO Studio uses the [MIT + NO CLAUDE licence (MITNC-1.0)](LICENSE), based on the [versioned template](https://github.com/the-shop/mitnc/blob/main/versions/MITNC-1.0/LICENSE). This is a source-available licence. Section 2 excludes Anthropic and specified related parties. Independent users retain the choice of tools for their own purposes under section 2(c). Earlier MIT revisions remain available in Git history.

Command, databases, scenarios and game media are separate and are not distributed here.
