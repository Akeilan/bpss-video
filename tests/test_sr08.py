"""SR-08: a project file names its media by address. Opening one makes thumbnails and waveforms of
that media, so an address must only ever be an address: never pipeline text, and never anything
but a file on this computer. Checked with crafted projects, and with real media alongside."""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
if not os.environ.get("PYTHONPATH"):
    sys.path.insert(0, os.path.join(HERE, "..", "app"))
import gi  # noqa: E402
gi.require_version("Gst", "1.0")
from gi.repository import Gst  # noqa: E402
from bpss_video import engine, model  # noqa: E402

N = [0]
FAILS = []


def check(ok, what, info=None):
    N[0] += 1
    print(("ok   " if ok else "FAIL ") + what + ("" if ok or info is None else "  -- %r" % (info,)))
    sys.stdout.flush()
    if not ok:
        FAILS.append(what)
    return ok


Gst.init(None)
T = tempfile.mkdtemp(prefix="reel_sr08_")
CLIP = os.path.join(T, "Short Clip.mp4")
r = subprocess.run(["gst-launch-1.0", "-q",
                    "videotestsrc", "pattern=red", "num-buffers=50", "!", "video/x-raw,width=320,height=180,framerate=25/1",
                    "!", "x264enc", "speed-preset=ultrafast", "!", "h264parse", "!", "mp4mux", "name=mux",
                    "!", "filesink", "location=" + CLIP,
                    "audiotestsrc", "freq=440", "volume=0.8", "num-buffers=94", "samplesperbuffer=1024",
                    "!", "audio/x-raw,rate=48000,channels=2", "!", "avenc_aac", "!", "aacparse", "!", "mux."],
                   capture_output=True, text=True, timeout=120)
check(r.returncode == 0 and os.path.getsize(CLIP) > 1000, "a short test clip is made", r.stderr)
REAL = model.path_to_uri(CLIP)

# The crafted address: the real file, then pipeline text that would make a file of its own if the
# address were ever read as part of a pipeline description.
HIT = os.path.join(T, "written-by-project")
EVIL = REAL + " ! fakesink fakesrc num-buffers=1 ! filesink location=" + HIT + " videotestsrc num-buffers=1"
OTHERS = ["http://127.0.0.1:9/clip.mp4", "v4l2:///dev/video0", "fakesrc ! filesink location=" + HIT,
          "relative/clip.mp4", "file:relative.mp4"]

# ------------------------------------------------- the engine never reads an address as pipeline text
evil_info = {"uri": EVIL, "has_video": True, "has_audio": True, "duration": 2.0, "width": 320, "height": 180}
try:
    engine.thumbnail(evil_info, 0.5, 64)
    engine.waveform(evil_info)
    engine.brightness_at(EVIL, [0.5])
    raised = None
except Exception as e:      # noqa: BLE001
    raised = e
check(raised is None, "thumbnail, waveform and brightness of a crafted address don't fail", raised)
check(not os.path.exists(HIT), "and nothing is written by it")

# ------------------------------------------------- a project naming them
info = engine.probe(CLIP)
p = model.Project()
p.add_media(info)
p.add_clip("video", p.media[0])
reel = os.path.join(T, "crafted.reel")
p.save(reel)
d = json.load(open(reel, encoding="utf-8"))
good_media = dict(d["media"][0])
good_clip = dict(d["tracks"]["video"][0])
for i, u in enumerate([EVIL] + OTHERS):
    m = dict(good_media, uri=u, name="Crafted %d" % i)
    m.pop("relative", None)
    d["media"].append(m)
    d["tracks"]["video"].append(dict(good_clip, media=u, name="Crafted %d" % i, start=10.0 * (i + 1), id=100 + i))
# and a clip naming an address that's not in the bin at all
d["tracks"]["video"].append(dict(good_clip, media="http://127.0.0.1:9/other.mp4", start=200.0, id=200))
json.dump(d, open(reel, "w", encoding="utf-8"))

q = model.Project.load(reel)
uris = [m["uri"] for m in q.media]
check(all(u.startswith("file:///") for u in uris), "the project opens, and every media address is a file:// one", uris)
check(all(c["media"].startswith("file:///") for c in q.all_clips() if c["kind"] == "media"),
      "and so is every clip's", [c["media"] for c in q.all_clips()])
check(all(" " not in u and "!" not in u for u in uris), "with nothing in it a pipeline could read as text", uris)
check(len(q.refused) == len(OTHERS) + 1, "the addresses that aren't files are refused, by name", q.refused)
check(REAL in uris, "the real clip is still there")
evil_kept = [m for m in q.media if m["name"] == "Crafted 0"]
check(len(evil_kept) == 1 and evil_kept[0]["uri"] in q.missing,
      "the crafted file:// address is only a file that can't be found", evil_kept)
text = model.refused_text(q.refused)
check("left out" in text and "not a file" in text, "and the person is told what was left out", text)
q.save(reel)
check("_refused" not in open(reel, encoding="utf-8").read(), "saving doesn't keep the note")

for m in q.media:
    try:
        engine.thumbnail(m, 0.5, 64)
        engine.waveform(m)
    except Exception:       # noqa: BLE001
        pass
check(not os.path.exists(HIT), "thumbnails and waveforms of the opened project write nothing")

# ------------------------------------------------- real media still draws
m = q.media_by_uri(REAL)
pb = engine.thumbnail(m, 0.5, 160)
check(pb is not None and pb.get_width() == 160 and pb.get_height() == 90, "a real clip still gets its thumbnail",
      pb and (pb.get_width(), pb.get_height()))
px = pb.get_pixels() if pb else b"\0\0\0"
check(pb is not None and px[0] > 180 and px[1] < 60, "of the right picture (red)", tuple(px[:3]))
w = engine.waveform(m)
check(len(w) == engine.wave_points(m["duration"]) and max(w or [0]) > 0.5, "and its waveform",
      (len(w), max(w or [0])))
b = engine.brightness_at(REAL, [0.5, 1.0])
check(all(v is not None and v > 30 for v in b), "and looking at a film still works", b)

# ------------------------------------------------- relative traversal, dimension bounds, --raw validation
proj_dir = os.path.join(T, "proj")
os.makedirs(proj_dir, exist_ok=True)
outside = os.path.join(T, "outside.mp4")
open(outside, "wb").write(b"x")
for label, rel in (("traversal", "../outside.mp4"), ("absolute", outside)):
    rpath = os.path.join(proj_dir, label + ".reel")
    json.dump({"width": 99999999, "height": 99999999, "fps": 30,
               "media": [{"uri": "file:///nonexistent/gone.mp4", "relative": rel, "name": "gone.mp4", "duration": 1.0}],
               "tracks": {t: [] for t in model.TRACKS}}, open(rpath, "w"))
    pr = model.Project.load(rpath)
    check(pr.data["media"][0]["uri"] == "file:///nonexistent/gone.mp4",
          "relative path (%s) cannot escape project folder" % label, pr.data["media"][0]["uri"])
    check(pr.data["width"] == 1920 and pr.data["height"] == 1080,
          "check_project clamps huge dimensions (%s)" % label, (pr.data["width"], pr.data["height"]))

from bpss_video import cli  # noqa: E402
check(cli.render(["--raw", "0x720", "30", os.path.join(T, "bad.mp4")]) == 2, "--render --raw refuses zero width")
check(cli.render(["--raw", "99999x720", "30", os.path.join(T, "bad.mp4")]) == 2, "--render --raw refuses huge width")
check(cli.render(["--raw", "320x240", "0", os.path.join(T, "bad.mp4")]) == 2, "--render --raw refuses zero fps")

# a plain full path in a project is taken too
d = json.load(open(reel, encoding="utf-8"))
d["media"] = [dict(good_media, uri=CLIP)]
d["tracks"]["video"] = [dict(good_clip, media=CLIP)]
json.dump(d, open(reel, "w", encoding="utf-8"))
q = model.Project.load(reel)
check([x["uri"] for x in q.media] == [REAL] and [c["media"] for c in q.all_clips()] == [REAL] and not q.refused,
      "a plain full path is taken as that file")

shutil.rmtree(T, ignore_errors=True)
print("%d checks, %d failed" % (N[0], len(FAILS)))
for f in FAILS:
    print("  FAIL", f)
sys.exit(1 if FAILS else 0)
