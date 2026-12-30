#!/usr/bin/env python3
"""Read the console log hidden inside a CS2 dedicated server crash dump.

  python cs2_crashlog.py list    [folder]               one line per dump: when, which server, why
  python cs2_crashlog.py console <dump> [--last SECONDS]  the server's last ~1,000 console lines
  python cs2_crashlog.py info    <dump>                 the crash notes Steam saved with the dump

Options:
  --all     also show the frame-time noise that is normally left out
  --share   hide IP addresses, Steam IDs and folder paths too, for posting in public
Passwords and login tokens are always hidden. Needs Python 3.8 or newer and nothing else.
"""
import argparse
import glob
import os
import re
import struct
import sys

LINE = re.compile(rb"(?<![0-9])(\d{1,7})\((\d+\.\d{6})\):  ([\x09\x20-\x7e]{0,400})")
NOISE = re.compile(r"Long frame|LONG FRAME|^[\s-]*$|^\s*[0-9. ]+ms|excl ms|FrameTotal|Framerate spike")
QUIT = re.compile(r"HSR_QUIT|Host activate: Quitting")

SECRET = re.compile(r"((?:rcon_password|sv_password|tv_password|tv_relaypassword|sv_setsteamaccount|authkey|"
                    r"\bpassword)\"?\s*[=:]?\s*\"?)([^\s\"]+)", re.I)
PRIVATE = [
    (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b"), "<ip>"),
    (re.compile(r"\[?[A-Z]:\d:\d{3,}\]?|STEAM_\d:\d:\d+|\b7656119\d{10}\b"), "<steamid>"),
    (re.compile(r"\b[A-Za-z]:\\[^\"\r\n]*\\|/(?:home|Users)/[^\"\s]*/"), "<path>/"),
]


def clean(text, share=False):
    text = SECRET.sub(r"\1<hidden>", text)
    if share:
        for pattern, word in PRIVATE:
            text = pattern.sub(word, text)
    return text


class Dump:
    def __init__(self, path):
        self.path = path
        with open(path, "rb") as f:
            self.data = f.read()
        self.streams = self._directory()

    def _directory(self):
        """A minidump starts with a list of streams: (type, size, position)."""
        if len(self.data) < 16 or self.data[:4] != b"MDMP":
            raise ValueError("not a crash dump: " + self.path)
        count, start = struct.unpack_from("<II", self.data, 8)
        out = {}
        try:
            for i in range(count):
                kind, size, pos = struct.unpack_from("<III", self.data, start + i * 12)
                out.setdefault(kind, []).append(self.data[pos:pos + size])
        except struct.error:
            raise ValueError("the dump is cut short: " + self.path) from None
        return out

    @property
    def notes(self):
        """Text Steam wrote into the dump (stream 10): the reason, uptime, command line and so on."""
        return "\n".join(s.split(b"\0")[0].decode(errors="replace").strip() for s in self.streams.get(10, []))

    @property
    def exception(self):
        """Windows exception code (stream 6), e.g. 0xC0000005 for an access violation."""
        for s in self.streams.get(6, []):
            if len(s) >= 12:
                return "0x%08X" % struct.unpack_from("<I", s, 8)
        return None

    def lines(self):
        """Console lines as (number, seconds since start, text), in order and without repeats."""
        found = {}
        for m in LINE.finditer(self.data):
            found.setdefault(int(m.group(1)), (float(m.group(2)), m.group(3).decode(errors="replace")))
        return [(n, *found[n]) for n in sorted(found)]

    def note(self, pattern):
        m = re.search(pattern, self.notes)
        return m.group(1).strip() if m else None

    @property
    def was_quit(self):
        """On some builds an ordinary `quit` leaves a dump as well. The console then says so near its end."""
        return any(QUIT.search(text) for _, _, text in self.lines()[-60:])


def cmd_list(folder, share):
    paths = sorted(glob.glob(os.path.join(folder, "*.dmp")), key=os.path.getmtime)
    if not paths:
        print("no .dmp files in " + folder, file=sys.stderr)
        return 1
    for path in paths:
        try:
            d = Dump(path)
        except (ValueError, OSError) as e:
            print("%s\n    unreadable: %s" % (os.path.basename(path), e))
            continue
        port, up = d.note(r"-port\s+(\d+)"), d.note(r"Uptime\(\s*([0-9.]+)")
        first = d.notes.splitlines()[0] if d.notes else "no notes"
        what = "normal quit, not a crash" if d.was_quit else first
        bits = [d.note(r"Time:\s*(.+)") or "time unknown", "port " + port if port else "port unknown",
                "up %d min" % (float(up) / 60) if up else None, d.exception]
        print("%s\n    %s\n    %s" % (os.path.basename(path), ", ".join(b for b in bits if b), clean(what, share)[:200]))
    return 0


def cmd_console(path, last, show_all, share):
    lines = Dump(path).lines()
    if not lines:
        print("no console lines in this dump", file=sys.stderr)
        return 1
    start = lines[-1][1] - last if last is not None else 0
    shown = 0
    for number, seconds, text in lines:
        if seconds >= start and (show_all or not NOISE.search(text)):
            print("%7d %10.3f  %s" % (number, seconds, clean(text, share)))
            shown += 1
    print("-- %d of %d lines shown" % (shown, len(lines)), file=sys.stderr)
    return 0


def default_folder():
    return os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), "Steam", "dumps")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("list")
    a.add_argument("folder", nargs="?", default=default_folder())
    b = sub.add_parser("console")
    b.add_argument("dump")
    b.add_argument("--last", type=float, metavar="SECONDS")
    b.add_argument("--all", action="store_true")
    c = sub.add_parser("info")
    c.add_argument("dump")
    for p in (a, b, c):
        p.add_argument("--share", action="store_true")
    o = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    try:
        if o.cmd == "list":
            return cmd_list(o.folder, o.share)
        if o.cmd == "console":
            return cmd_console(o.dump, o.last, o.all, o.share)
        print(clean(Dump(o.dump).notes, o.share))
        return 0
    except (ValueError, OSError) as e:
        print("error: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
