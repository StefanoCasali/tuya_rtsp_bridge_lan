"""Patch the Python side of tuya-rtsp-bridge (commit 226b082) for the add-on.

Usage: patch_addon.py <src dir>

services.py
  The RTSP watchdog was on by default. Every 75 s it opens each camera in turn (SD, then
  HD), which starts a cloud session per camera, and when no camera answers it kills and
  restarts the engine, dropping every stream Home Assistant is watching. Home Assistant
  already reconnects on its own: default off (it can still be turned on in the UI).

rtsp_manager.py
  The engine output was kept only in memory (/api/state). Echo it to the add-on log,
  without the trace lines.

Fails the build if the source does not match what this patch expects."""
import os
import sys

root = sys.argv[1]
src = ""
name = ""


def load(rel):
    global src, name
    name = rel
    src = open(os.path.join(root, rel), encoding="utf-8", newline="").read().replace("\r\n", "\n")


def save():
    open(os.path.join(root, name), "w", encoding="utf-8", newline="\n").write(src)
    print(f"patch_addon: {name} patched")


def replace_once(old, new):
    global src
    n = src.count(old)
    if n != 1:
        sys.exit(f"patch_addon: {name}: expected 1 match, found {n}: {old[:60]!r}")
    src = src.replace(old, new)


load("services.py")
replace_once('    "watchdog": True,\n', '    "watchdog": False,\n')
save()

load("rtsp_manager.py")
replace_once(
    """    def _log(self, line: str) -> None:
        with self._lock:
""",
    """    def _log(self, line: str) -> None:
        # a trace entry (RTSP requests, ICE candidates) spans several lines: skip them all
        head = _LOG_HEAD.match(line)
        if head:
            self._trace = head.group(1) == "TRC"
        if not getattr(self, "_trace", False) and line.strip() and sys.__stdout__ is not None:
            try:
                sys.__stdout__.write("[rtsp] " + line.rstrip() + "\\n")
                sys.__stdout__.flush()
            except (OSError, ValueError):
                pass
        with self._lock:
""",
)
replace_once(
    "import subprocess\n",
    'import re\nimport subprocess\nimport sys\n\n_LOG_HEAD = re.compile(r"^\\d\\d:\\d\\d:\\d\\d\\.\\d+ ([A-Z]{3}) ")\n',
)
save()
