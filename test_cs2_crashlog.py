"""Tests on small made-up dumps, so no real server's dump is needed. Run: python -m unittest"""
import contextlib
import io
import os
import struct
import tempfile
import unittest

import cs2_crashlog as c

NOTES = ('Crash\nUptime( 125.5 )\nCommand Line: "cs2.exe" -dedicated -port 27015 +rcon_password hunter2 +map de_dust2\n'
         "Launch path: C:\\Users\\someone\\server\\cs2.exe\nTime: Sun Dec 20 08:58:49 2026\n")
LINES = ["  1(1.000000):  Server is hibernating", '  2(100.000000):  "rcon_password" = "hunter2"',
         "  3(120.000000):  Client connected 10.1.2.3:27005 [U:1:12345678]", "  4(121.000000):  Long frame 300 ms",
         "  5(125.000000):  last words"]


def make(lines=LINES, notes=NOTES):
    exc = struct.pack("<III", 1, 0, 0xC0000005) + b"\0" * 20
    text = notes.encode() + b"\0"
    body = 16 + 2 * 12
    head = b"MDMP" + struct.pack("<III", 0, 2, 16)
    table = struct.pack("<III", 6, len(exc), body) + struct.pack("<III", 10, len(text), body + len(exc))
    return head + table + exc + text + b"\0".join(l.strip().encode() for l in lines) + b"\0"


class Tests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def save(self, data, name="a.dmp"):
        path = os.path.join(self.dir.name, name)
        with open(path, "wb") as f:
            f.write(data)
        return path

    def run_tool(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = c.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_reads_console_in_order(self):
        d = c.Dump(self.save(make(lines=LINES[::-1] + LINES[:1])))
        self.assertEqual([n for n, _, _ in d.lines()], [1, 2, 3, 4, 5])
        self.assertEqual(d.exception, "0xC0000005")

    def test_list_names_time_port_and_reason(self):
        self.save(make())
        code, out, _ = self.run_tool("list", self.dir.name)
        self.assertEqual(code, 0)
        for part in ("Dec 20 08:58:49", "port 27015", "up 2 min", "0xC0000005", "Crash"):
            self.assertIn(part, out)

    def test_normal_quit_is_not_called_a_crash(self):
        self.save(make(lines=LINES + ["6(126.000000):  HostStateRequest::Start(HSR_QUIT)"]))
        self.assertIn("not a crash", self.run_tool("list", self.dir.name)[1])

    def test_passwords_never_shown(self):
        p = self.save(make())
        for args in (("console", p, "--all"), ("info", p), ("list", self.dir.name)):
            self.assertNotIn("hunter2", self.run_tool(*args)[1], args)

    def test_share_hides_addresses_ids_and_paths(self):
        p = self.save(make())
        out = self.run_tool("console", p, "--share")[1] + self.run_tool("info", p, "--share")[1]
        for private in ("10.1.2.3", "12345678", "someone"):
            self.assertNotIn(private, out)
        self.assertIn("10.1.2.3", self.run_tool("console", p)[1])

    def test_last_and_noise(self):
        p = self.save(make())
        out = self.run_tool("console", p, "--last", "10")[1]
        self.assertIn("last words", out)
        self.assertNotIn("hibernating", out)
        self.assertNotIn("Long frame", out)
        self.assertIn("Long frame", self.run_tool("console", p, "--all")[1])

    def test_bad_files_give_a_message_not_a_traceback(self):
        self.assertEqual(self.run_tool("console", self.save(b"hello"))[0], 2)
        self.assertEqual(self.run_tool("info", self.save(make()[:20], "cut.dmp"))[0], 2)
        self.assertIn("unreadable", self.run_tool("list", self.dir.name)[1])
        self.assertEqual(self.run_tool("console", os.path.join(self.dir.name, "missing.dmp"))[0], 2)


if __name__ == "__main__":
    unittest.main()
