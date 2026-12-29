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

# ---------------------------------------------------------------- SR-85: the small copy of a late .mpg
# An .mpg whose clock starts past zero (here 0.53 s) has that added to its in point when the file
# itself is played (R9-18). The small copy the preview plays (R4-04) is made by decoding it and
# starts at zero, so the same in point must not be moved. Rendered the way the preview builds its
# timeline (proxies on), one colour a second: red first, for a whole second, 8 s in all.
import array  # noqa: E402
from bpss_video import engine, model  # noqa: E402
FF = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y"]
COLS = ["red", "green", "blue", "yellow", "magenta", "cyan", "white", "gray"]
RGB = {"red": (255, 0, 0), "green": (0, 128, 0), "blue": (0, 0, 255), "yellow": (255, 255, 0), "magenta": (255, 0, 255),
       "cyan": (0, 255, 255), "white": (255, 255, 255), "gray": (128, 128, 128), "black": (0, 0, 0)}
ins, fc = [], ""
for n, c in enumerate(COLS):
    ins += ["-f", "lavfi", "-t", "1", "-i", "color=c=%s:s=640x360:r=25" % c,
            "-f", "lavfi", "-t", "1", "-i", "sine=frequency=%d:sample_rate=48000" % (300 + 100 * n)]
    fc += "[%d:v][%d:a]" % (2 * n, 2 * n + 1)
STEPS = os.path.join(T, "steps.mp4")
MPG = os.path.join(T, "steps.mpg")
subprocess.run(FF + ins + ["-filter_complex", fc + "concat=n=8:v=1:a=1[v][a]", "-map", "[v]", "-map", "[a]",
                           "-c:v", "libx264", "-preset", "veryfast", "-g", "25", "-pix_fmt", "yuv420p", "-c:a", "aac",
                           "-ac", "2", STEPS], check=True)
subprocess.run(FF + ["-i", STEPS, "-c:v", "mpeg2video", "-c:a", "mp2", MPG], check=True)


def colour(path, t):
    r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", path, "-ss", "%.3f" % t, "-frames:v", "1", "-vf",
                        "scale=1:1:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                       stdin=subprocess.DEVNULL, capture_output=True).stdout
    return min(RGB, key=lambda k: sum((a - b) ** 2 for a, b in zip(RGB[k], r))) if len(r) >= 3 else "none"


def tone(path, t0, t1):
    r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", "48000", "-f", "s16le", "-"],
                       stdin=subprocess.DEVNULL, capture_output=True).stdout
    a = array.array("h")
    a.frombytes(r[:len(r) // 2 * 2])
    seg = a[int(t0 * 48000):int(t1 * 48000)]
    return round(sum(1 for i in range(1, len(seg)) if (seg[i - 1] < 0) != (seg[i] < 0)) / 2 / (t1 - t0))


real_build = engine.build


def as_preview(project, tl, width=None, height=None, proxies=False, preview=False):
    return real_build(project, tl, width, height, proxies=True)


for split in (False, True):
    p = model.Project(model.new_project(1280, 720, 30))
    m = p.add_media(engine.probe(MPG))
    pp = engine.make_proxy(m)
    p.add_clip("video", m)
    if split:
        p.split_at(1.5)
    engine.build = as_preview
    out = os.path.join(T, "proxy%d.mp4" % split)
    ok = engine.Exporter(p, out, "mp4", "720p").run_sync(300)
    engine.build = real_build
    got = [colour(out, t) for t in (0.25, 0.75, 1.25, 1.75, 2.25, 3.25, 6.25, 7.4, 7.9)]
    d = probe_duration(out) if ok else None
    what = " (cut at 1.5 s)" if split else ""
    check(pp and float(m.get("offset") or 0) > 0.1 and ok and
          got == ["red", "red", "green", "green", "blue", "yellow", "white", "gray", "gray"],
          "SR-85: from the small copy, an .mpg that starts late shows each colour for its whole second%s" % what,
          (m.get("offset"), got))
    check(d is not None and abs(d - 8.0) < 0.05, "and lasts its 8 s%s" % what, d)
    tones = [tone(out, t + 0.1, t + 0.9) for t in range(8)] if ok else []
    check(tones and all(abs(f - (300 + 100 * i)) < 15 for i, f in enumerate(tones)),
          "and its sound keeps step with it%s" % what, tones)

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
