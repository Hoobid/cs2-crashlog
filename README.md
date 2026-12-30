# cs2-crashlog

**Your CS2 server crashed and there's no log. There probably is one: it's inside the crash dump.**

When a Counter-Strike 2 dedicated server goes down on Windows, Steam saves a `.dmp` file. That file also holds roughly the last 1,000 lines of the server console. This small tool reads them back out, so you can see what happened just before the crash.

- One Python file, nothing to install. Needs Python 3.8 or newer.
- Read-only: it never changes the dump, and it never sends anything anywhere.
- Tells a real crash from an ordinary `quit`, which leaves a dump on some CS2 builds.
- Hides passwords and login tokens. `--share` also hides IP addresses, Steam IDs and folder paths.

## Use it

```
python cs2_crashlog.py list
python cs2_crashlog.py console crash_cs2.exe_20261220113154_1.dmp --last 60
python cs2_crashlog.py info crash_cs2.exe_20261220113154_1.dmp
```

`list` looks in `C:\Program Files (x86)\Steam\dumps`. If your Steam is somewhere else, add the folder: `list D:\Steam\dumps`.

```
crash_cs2.exe_20261220113154_1.dmp
    Sun Dec 20 11:31:53 2026, port 27017, up 136 min, 0xC0000005
    normal quit, not a crash
```

`console` prints the line number, seconds since the server started, and the text:

```
 231512   8190.605  Host activate: Quitting
 231520   8190.609  MainLoop returning
 231522   8190.612  Source2Shutdown
```

Frame-time messages are left out because they bury everything else. Add `--all` to see them.

## Good to know

- **Read the dump soon after a problem.** The buffer is small. A busy server, or a tool that polls `status`, can fill it in under a minute.
- **Check before you post.** `--share` hides the usual private details, but player names and chat stay in.
- It has been used on Windows dedicated servers only.
- It relies on text that Valve never promised to keep there, so a CS2 update could break it. Please open an issue if it does.

## Tests

```
python -m unittest
```

The tests build tiny fake dumps, so they need no real server.

## How it was made

I run several CS2 servers for plugin work and needed this when they went down without a log. I built it with Claude, an AI coding assistant, and use it on my own servers.

MIT license. Not affiliated with Valve.
