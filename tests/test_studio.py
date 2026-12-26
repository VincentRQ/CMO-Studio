import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from cmo_studio.__main__ import parser
from cmo_studio.discovery import FOLDER, find_game


class Discovery(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.steam = self.home / "Steam"
        self.external = self.home / "Games Library"
        (self.steam / "steamapps").mkdir(parents=True)
        self.game = self.external / "steamapps" / "common" / FOLDER
        self.game.mkdir(parents=True)
        (self.game / "Command.exe").touch()
        data = str(self.external).replace("\\", "\\\\")
        (self.steam / "steamapps" / "libraryfolders.vdf").write_text(
            f'"1"{{ "path" "{data}" }}', encoding="utf8"
        )

    @patch.dict(os.environ, {"CMO_HOME": ""})
    def test_secondary(self):
        self.assertEqual(find_game(steam_roots=[self.steam]), self.game.resolve())

    def test_override(self):
        with patch.dict(os.environ, {"CMO_HOME": str(self.game)}):
            self.assertEqual(find_game(), self.game.resolve())
            with self.assertRaises(FileNotFoundError):
                find_game(self.home, [self.steam])

    def test_multiple_words(self):
        opts = parser().parse_args(["--game", str(self.game), "side", "Test Side"])
        self.assertEqual(opts.game, self.game)
        self.assertEqual(opts.name, "Test Side")

    def test_passive_rate(self):
        self.assertEqual(parser().parse_args(["view"]).fps, 1)
        self.assertEqual(parser().parse_args(["view", "--fps", "3"]).fps, 3)

    def test_auto_ack_opt_in(self):
        self.assertFalse(parser().parse_args(["watch", "30"]).ack_messages)
        self.assertTrue(
            parser().parse_args(["watch", "30", "--ack-messages"]).ack_messages
        )


@unittest.skipUnless(sys.platform == "win32", "Win32")
class Controls(unittest.TestCase):
    def test_refuses_foreground_desktop(self):
        from cmo_studio import controller as c

        for current, active in [
            ("Default", "Default"),
            (c.NAME, c.NAME.lower()),
            ("Other", "Default"),
        ]:
            with (
                patch.object(c, "current", return_value=current),
                patch.object(c, "inputdesk", return_value=active),
                self.assertRaises(RuntimeError),
            ):
                c.ensure()

    def test_rejects_unrelated_process(self):
        from cmo_studio import controller as c

        with (
            patch.object(c, "ensure"),
            patch.object(
                c.proc, "GetWindowThreadProcessId", return_value=(1, os.getpid())
            ),
            patch.object(c, "EXE", Path(c.__file__)),
            self.assertRaises(RuntimeError),
        ):
            c.check(10)

    def test_read_new_complete_lines(self):
        from cmo_studio.controller import LogTail

        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / "test"
            log.write_bytes(b"old\n")
            cursor = LogTail(log)
            with log.open("ab") as fd:
                fd.write(b"only\npart")
            self.assertEqual(cursor.poll(), ["only"])
            self.assertEqual(cursor.poll(), [])
            with log.open("ab") as fd:
                fd.write(b"ial\n")
            self.assertEqual(cursor.poll(), ["partial"])
            log.write_bytes(b"a\n")
            self.assertEqual(cursor.poll(), ["a"])

    def test_visible_ownership(self):
        from cmo_studio import controller as c

        with (
            patch.object(c, "VISIBLE", True),
            patch.object(c, "owner", (12, 123)),
            patch.object(c, "EXE", Path(sys.executable)),
            patch.object(c.psutil, "Process") as make,
        ):
            self.assertFalse(c.owns(11))
            make.assert_not_called()
            make.return_value.create_time.return_value = 122
            make.return_value.exe.return_value = sys.executable
            self.assertFalse(c.owns(12))
            make.return_value.create_time.return_value = 123
            self.assertTrue(c.owns(12))
            make.return_value.exe.return_value = __file__
            self.assertFalse(c.owns(12))
            with patch.object(c, "owner", None):
                self.assertFalse(c.owns(12))

    def test_visible_place(self):
        from cmo_studio import controller as c

        opts = parser().parse_args(["--visible", "place", "2"])
        self.assertTrue(opts.visible)
        self.assertFalse(parser().parse_args(["status"]).visible)
        with (
            patch.object(c, "VISIBLE", True),
            patch(
                "cmo_studio.viewer.monitors",
                return_value=[{}, {"Work": (1700, 0, 3300, 950)}],
            ),
            patch.object(c, "main", return_value=20),
            patch.object(c, "check", return_value=20),
            patch.object(c, "w", create=True) as w,
        ):
            w.IsIconic.return_value = False
            w.GetWindowPlacement.return_value = (0, 1)
            w.GetWindowRect.return_value = (0, 0, 1440, 900)
            c.place(opts.monitor)
            args = w.SetWindowPos.call_args.args
            self.assertEqual(args[2:6], (1700, 0, 1440, 900))
            self.assertTrue(args[-1] & c.C.SWP_NOACTIVATE)
            with self.assertRaises(ValueError):
                c.place(0)

    def test_bad_lua(self):
        from cmo_studio import controller as c

        with tempfile.TemporaryDirectory() as d, patch.object(c, "GAME", Path(d)):
            with self.assertRaises(ValueError):
                c.lua("   ")
            file = Path(d) / "Lua" / "cmo_studio_request.lua"
            file.parent.mkdir()
            file.write_text("mine")
            with self.assertRaises(FileExistsError):
                c.lua("return 0")
            self.assertEqual(file.read_text(), "mine")

    def test_bounded_playtest(self):
        from cmo_studio import watch

        engine = MagicMock()
        engine.windows.return_value = []
        engine.w.GetWindowText.return_value = "Test"
        with (
            patch.object(watch, "c", engine),
            patch.object(watch.time, "monotonic", side_effect=[0, 31]),
        ):
            watch.run(30, 2, False)
        engine.simrun.assert_called_with(False)

    def test_does_not_resume_confirmation(self):
        from cmo_studio import watch

        engine = MagicMock()
        engine.windows.side_effect = [[1], [1, 2]]
        engine.w.GetWindowText.side_effect = lambda h: "Confirm" if h == 2 else "Test"
        engine.w.IsWindowEnabled.return_value = False
        with patch.object(watch, "c", engine), self.assertRaises(RuntimeError):
            watch.run(10, 1, True)
        engine.pattern.assert_not_called()


if __name__ == "__main__":
    unittest.main()
