# SR-60e: a file name's ending is put on before the question whether to replace a file there.
# SR-64: closing the window while recording finishes the recording; a recording that breaks
# keeps what was made. The microphone is a stand-in (BPSS_VIDEO_AUDIOSRC).
import os
import subprocess
import tempfile
import traceback

exec(open(os.path.join(os.environ.get("REEL_TESTS") or os.path.dirname(os.environ["BPSS_TEST_SCRIPT"]),
                       "uicommon.py")).read())
T = tempfile.mkdtemp(prefix="reel_srp2_")


def duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return None


def clips(track):
    return win.project.track(track)


class FakeChooser:
    """Hands back the names in ANSWERS one by one; then Cancel."""
    def __init__(self, name, filters):
        self.name = name

    def run(self):
        return Gtk.ResponseType.ACCEPT if ANSWERS else Gtk.ResponseType.CANCEL

    def get_filename(self):
        return ANSWERS.pop(0)

    def destroy(self):
        pass


ANSWERS = []
asked = []
replace_answer = [False]


def fake_confirm(path):
    asked.append(path)
    return replace_answer[0]


try:
    pump(0.5)
    win.run("split-sound:off")
    keep_chooser, keep_confirm = win._chooser, getattr(win, "confirm_replace", None)
    win._chooser = lambda title, action, name=None, filters=(): FakeChooser(name, filters)

    # ------------------------------------------------------------ SR-60e
    old = os.path.join(T, "film.reel")
    with open(old, "w") as f:
        f.write("OLD")
    win.confirm_replace = fake_confirm
    ANSWERS[:] = [os.path.join(T, "film")]
    r = win.save_as()
    check(asked == [old], "SR-60e: Save As “film” asks about film.reel, which is there", asked)
    check(open(old).read() == "OLD" and not r, "No to the question leaves film.reel as it was", (open(old).read()[:20], r))
    asked[:] = []
    replace_answer[0] = True
    ANSWERS[:] = [os.path.join(T, "film")]
    r = win.save_as()
    check(asked == [old] and r and open(old).read().startswith("{"), "Yes replaces it with the project",
          (asked, r, open(old).read()[:20]))
    # a file with the name as typed, without the ending, isn't the one written: no question
    asked[:] = []
    bare = os.path.join(T, "other")
    open(bare, "w").write("NOT A PROJECT")
    ANSWERS[:] = [bare]
    r = win.save_as()
    check(asked == [] and r and os.path.exists(bare + ".reel") and open(bare).read() == "NOT A PROJECT",
          "“other” there and other.reel not: saved as other.reel, nothing asked, “other” untouched", (asked, r))
    # Export: the same, with the format's ending
    win.import_uris([URI["red"]])
    win.add_media_to_timeline([URI["red"]])
    film = os.path.join(T, "clip.mp4")
    open(film, "w").write("OLD FILM")
    asked[:] = []
    replace_answer[0] = False
    ANSWERS[:] = [os.path.join(T, "clip")]
    ex = win.export_as("mp4", "720p")
    check(asked == [film] and ex is None and open(film).read() == "OLD FILM",
          "Export “clip” asks about clip.mp4; No exports nothing", (asked, ex))
    # Subtitles too
    win.run("insert-caption")
    pump(0.2)
    srt = os.path.join(T, "words.srt")
    open(srt, "w").write("OLD")
    asked[:] = []
    ANSWERS[:] = [os.path.join(T, "words")]
    got = win.cmd_export_subtitles()
    check(asked == [srt] and open(srt).read() == "OLD", "Export Subtitles “words” asks about words.srt", (asked, got))
    # the real question, answered Cancel
    win.confirm_replace = keep_confirm
    respond("replace_dialog", Gtk.ResponseType.CANCEL)
    check(keep_confirm is not None and win.confirm_replace(old) is False, "the question itself: Cancel keeps the file")
    respond("replace_dialog", Gtk.ResponseType.OK)
    check(keep_confirm is not None and win.confirm_replace(old) is True, "and Replace replaces it")
    win._chooser = keep_chooser

    # ------------------------------------------------------------ SR-64: closing while recording
    win.cancel_exports()
    pump(0.5)
    win.project.undo_stack.clear()
    win.project.mark_saved()
    before = len(clips("audio"))
    os.environ["BPSS_VIDEO_AUDIOSRC"] = "audiotestsrc is-live=true freq=500"
    closed = []
    keep_closed = win.app.window_closed
    win.app.window_closed = lambda w: closed.append(w)
    rec = win.run("record-voice")
    wait(lambda: rec.started is not None, 10)
    pump(2.0)
    at_question = {}

    def look(d):
        at_question.update(recorder=win.recorder, n=len(clips("audio")))
    respond("close_dialog", Gtk.ResponseType.CANCEL, setup=look)
    kept_open = win.on_delete(win, None)
    pump(0.3)
    check(at_question.get("recorder", "x") is None and at_question.get("n") == before + 1,
          "SR-64: closing while recording finishes it and puts it on the timeline before the save question",
          (at_question, before))
    check(kept_open and not closed, "Cancel at the save question keeps the window", (kept_open, closed))
    d = duration(rec.path) if os.path.exists(rec.path) else None
    check(d is not None and d > 1.5, "the recording is a finished file of the time recorded", (rec.path, d))
    win.app.window_closed = keep_closed

    # ------------------------------------------------------------ SR-64: a recording that breaks
    said = []
    keep_message = win.message
    win.message = lambda text, secondary=None, kind=None: said.append((text, secondary))
    os.environ["BPSS_VIDEO_AUDIOSRC"] = "audiotestsrc is-live=true samplesperbuffer=480 ! identity error-after=150"
    before = len(clips("audio"))
    rec = win.run("record-voice")
    wait(lambda: win.recorder is None, 20)
    pump(0.3)
    d = duration(rec.path) if os.path.exists(rec.path) else None
    check(d is not None and abs(d - 1.5) < 0.1, "a recording that breaks keeps what was recorded, as a finished file",
          (rec.path, d))
    check(len(clips("audio")) == before + 1, "and it is on the timeline", len(clips("audio")))
    check(said and "stopped" in said[-1][0] and rec.path in (said[-1][1] or ""),
          "and the message says what happened and where the file is", said)
    win.message = keep_message
    os.environ["BPSS_VIDEO_AUDIOSRC"] = "audiotestsrc is-live=true freq=500"
except Exception:
    traceback.print_exc()
    FAILS.append("exception")
finish()
