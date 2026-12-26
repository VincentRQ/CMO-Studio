# Live smoke test

Run only on a Windows machine with an authorised game installation. Use a disposable scenario with two playable sides. Leave any work in the ordinary game saved and closed.

1. Run `doctor`, `monitors`, then `start`. Check that the ordinary desktop retains focus. Confirm `status` reports a distinct control desktop and input desktop.
2. Open an editable copy from the start menu. Use `side` if a selector appears. List the Editor menu. Run both example scripts and compare the reported scenario details with your file.
3. Check that subsequent Lua requests wait for the normal editor cooldown. Check that the temporary Lua request file is removed. Studio should leave unrelated text in the console intact.
4. Start `view`. Check that two successive map frames differ during playback and that other applications still receive keyboard and mouse input. Stop the viewer with `hide`.
5. Check `pause`, `run 1` and `watch 5` in a disposable session. Inspect any message prompts. Confirm normal gameplay can be loaded from the start menu and that the selected side matches.
6. Request game exit after saving any edits. Inspect the exit prompt before acting. The private session should disappear from `status`.

The automated tests don't launch Command. They exercise installation discovery, safety checks, argument handling, log handling and playtest decisions. New builds can change control names or the game console. Record the game build and report the first step that differs.
