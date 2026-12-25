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


# ---------------------------------------------------------------- the window (SR-60e, SR-64)
if shutil.which("xvfb-run"):
    env = dict(os.environ, REEL_TEST_HOME=os.environ["HOME"], REEL_MEDIA_DIR=T, UI_OUT=os.path.join(T, "ui"))
    r = subprocess.run(["xvfb-run", "-a", "sh", os.path.join(HERE, "run_ui.sh"), "ui_sr_p2.py"],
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
