"""Review items SR-60e, SR-64 and SR-85, each checked the way it was found. The window's part runs
in Video Editor itself on a throwaway X display (ui_sr_p2.py, through run_ui.sh and xvfb-run)."""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
if not os.environ.get("PYTHONPATH"):
    sys.path.insert(0, os.path.join(HERE, "..", "app"))
T = tempfile.mkdtemp(prefix="reel_srp2t_")
# recordings go to the Videos folder: a throwaway one
os.environ["HOME"] = os.path.join(T, "home")
os.environ["XDG_CONFIG_HOME"] = os.path.join(T, "home", ".config")
os.environ["XDG_CACHE_HOME"] = os.path.join(T, "cache")
os.environ["XDG_STATE_HOME"] = os.path.join(T, "state")
os.makedirs(os.environ["XDG_CONFIG_HOME"], exist_ok=True)

N = [0]
FAILS = []


def check(ok, what, info=None):
    N[0] += 1
    print(("ok   " if ok else "FAIL ") + what + ("" if ok or info is None else "  -- %r" % (info,)))
    sys.stdout.flush()
    if not ok:
        FAILS.append(what)
    return ok


# ---------------------------------------------------------------- SR-64: a recording that breaks
# test sources only (a test picture, a test tone): never a real camera, microphone or screen
import gi  # noqa: E402
gi.require_version("Gst", "1.0")
from gi.repository import GLib  # noqa: E402
from bpss_video import record  # noqa: E402


def probe_duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return None


def run_recorder(kind, camera, audio, stop_after=None):
    os.environ["BPSS_VIDEO_AUDIOSRC"] = audio
    keep = record.camera_source
    record.camera_source = lambda device: camera
    loop = GLib.MainLoop()
    got = []

    def state(s, i):
        if s in ("done", "error"):
            got.append((s, i))
            loop.quit()
    rec = record.Recorder(kind, state, device="test", sound=True)
    rec.start()
    if stop_after:
        GLib.timeout_add(int(stop_after * 1000), lambda: (rec.stop(), False)[1])
    GLib.timeout_add(30000, loop.quit)
    loop.run()
    record.camera_source = keep
    return rec, got


LIVE = "audiotestsrc is-live=true freq=500"
# the camera gives out after 60 frames (2 s at 30 a second)
rec, got = run_recorder("camera", "videotestsrc is-live=true pattern=ball ! video/x-raw,width=320,height=240,framerate=30/1 "
                        "! identity error-after=60", LIVE)
ok = got and got[0][0] == "done" and got[0][1] == rec.path
d = probe_duration(rec.path) if ok and os.path.exists(rec.path) else None
check(ok and d is not None and abs(d - 2.0) < 0.15,
      "SR-64: a camera that gives out after 2 s leaves a finished 2 s recording", (got, d))
check(ok and rec.broken and "stopped" in rec.broken, "and the reason is kept for the message", rec.broken)
# the microphone gives out after 1.5 s
rec, got = run_recorder("voice", None, LIVE.replace("freq=500", "samplesperbuffer=480") + " ! identity error-after=150")
d = probe_duration(rec.path) if got and got[0][0] == "done" and os.path.exists(rec.path) else None
check(d is not None and abs(d - 1.5) < 0.05, "a voice-over whose microphone gives out keeps its 1.5 s, as a finished file",
      (got, d))
# a recording that can't start leaves nothing behind, as before
rec, got = run_recorder("camera", "filesrc location=/nonexistent/camera ! decodebin", LIVE)
check(got and got[0][0] == "error" and not os.path.exists(rec.path), "one that never starts leaves no file", got)
# Stop still finishes as before
rec, got = run_recorder("camera", "videotestsrc is-live=true pattern=ball ! video/x-raw,width=320,height=240,framerate=30/1",
                        LIVE, stop_after=2.0)
d = probe_duration(rec.path) if got and got[0][0] == "done" else None
check(d is not None and d > 1.5 and rec.broken is None, "Stop still finishes a recording, with nothing said to be wrong",
      (got, d, rec.broken))

# ---------------------------------------------------------------- the window (SR-60e, SR-64)
if shutil.which("xvfb-run"):
    # its own X display and its own session bus: never the desktop's screen, and nothing real to
    # record (the microphone is a test tone, there is no camera)
    env = dict(os.environ, REEL_TEST_HOME=os.environ["HOME"], REEL_MEDIA_DIR=T, UI_OUT=os.path.join(T, "ui"),
               BPSS_VIDEO_AUDIOSRC="audiotestsrc is-live=true freq=500")
    for k in ("WAYLAND_DISPLAY", "DISPLAY", "DBUS_SESSION_BUS_ADDRESS", "BPSS_VIDEO_FAKE_CAMERA"):
        env.pop(k, None)
    bus = ["dbus-run-session", "--"] if shutil.which("dbus-run-session") else []
    r = subprocess.run(bus + ["xvfb-run", "-a", "sh", os.path.join(HERE, "run_ui.sh"), "ui_sr_p2.py"],
                       env=env, capture_output=True, text=True, timeout=600)
    lines = [ln for ln in r.stdout.splitlines() if ln.startswith(("ok   ", "FAIL "))]
    for ln in lines:
        check(ln.startswith("ok   "), "window: " + ln[5:])
    check(r.returncode == 0 and lines, "the window's checks ran to the end", (r.returncode, r.stderr[-800:]))
else:
    print("(no xvfb-run: the window's checks are left out)")

shutil.rmtree(T, ignore_errors=True)
print("%d checks, %d failed" % (N[0], len(FAILS)))
print("all passed" if not FAILS else "FAILED")
sys.exit(1 if FAILS else 0)
