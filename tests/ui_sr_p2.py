# SR-60e: a file name's ending is put on before the question whether to replace a file there.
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

except Exception:
    traceback.print_exc()
    FAILS.append("exception")
finish()
