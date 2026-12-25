#!/bin/bash
# Video Editor release checks, run on the release PC itself (Ubuntu 24.04; releases are 24.04
# only). Everything is relative to this repository; no chroots, no root.
#
#   tools/release.sh                  every engine and render suite and every UI test from source,
#                                     the desktop-theme run and the command walk, then the .deb
#                                     (into ../build beside the suite's other debs; OUT=... overrides)
#   INSTALLED_ONLY=1 tools/release.sh the same suites against the installed package (install the
#                                     candidate first: sudo apt install ../build/bpss-video_V_all.deb)
#   XD=<display>                      the Xvfb display to use (default 97; started if not running)
#   UI_TESTS="..." / SUITES="..."     run only these
#
# The tests never touch the desktop: they run on their own Xvfb display (DISPLAY is replaced,
# WAYLAND_DISPLAY dropped) with a private session bus and no printer (a fake lp, CUPS_SERVER
# pointed nowhere), and record only test sources (a test tone
# for the microphone, a test picture for the camera, the Xvfb screen).
#
# Not run here (each is printed as SKIP), because it needs root or systems this PC doesn't keep:
#   - installing the .deb over the last folio-reel / bpss-video and cleanly (dpkg, as root);
#   - X4-05, the suite's compare-release.sh against the app this replaces: it installs into a
#     chroot (/srv/jammy). It runs only when that exists or X405=1 is set (with OLD_SRC, PREV).
#   - the Wayland pass: the suite's tests/wl.sh needs weston, which isn't installed.
set -u
R="$(cd "$(dirname "$0")/.." && pwd)"
if [ -z "${RELEASE_PRIVATE_BUS:-}" ] && command -v dbus-run-session >/dev/null; then
  # a session bus of its own, and a runtime folder of its own for what that bus starts (portals,
  # keyring, gvfs), so nothing reaches the desktop's session
  RT="$(mktemp -d)"; chmod 700 "$RT"
  RELEASE_PRIVATE_BUS=1 XDG_RUNTIME_DIR="$RT" GIO_USE_VFS=local dbus-run-session -- bash "$0" "$@"; rc=$?
  rm -rf "$RT"; exit $rc
fi
XD=${XD:-97}
OUT="${OUT:-$(dirname "$R")/build}"
V=$(sed -n 's/^Version: //p' "$R/packaging/DEBIAN/control")
mkdir -p "$OUT"
unset WAYLAND_DISPLAY PRINTER LPDEST
# and never the printer: CUPS pointed nowhere, and lp/lpr/lpstat that only say what they were asked
SHIM="$(mktemp -d)"
for c in lp lpr lpstat; do printf '#!/bin/sh\necho "(test: %s $*)" >&2\nexit 0\n' "$c" > "$SHIM/$c"; chmod +x "$SHIM/$c"; done
export PATH="$SHIM:$PATH" CUPS_SERVER=/nonexistent/socket
DISPLAY=:$XD xdpyinfo >/dev/null 2>&1 || { rm -f /tmp/.X$XD-lock /tmp/.X11-unix/X$XD
  setsid -f Xvfb :$XD -screen 0 1600x1000x24 -nolisten tcp </dev/null >/dev/null 2>&1; sleep 1; }
export DISPLAY=:$XD
export BPSS_VIDEO_AUDIOSRC="audiotestsrc is-live=true freq=500" BPSS_VIDEO_AUDIOSINK=fakesink
SUITES=${SUITES:-test_engine.py test_rename.py test_cli.py test_formats.py test_sr08.py test_backlog9.py test_r10.py test_sr_p2.py}
UI=${UI_TESTS:-ui_basic.py ui_record.py ui_steady.py ui_scrub.py ui_picture.py ui_sound.py ui_speed.py ui_backlog9.py ui_r10.py ui_sr_p2.py}
# a suite that dies or never finishes prints nothing: say so instead of passing in silence
judge() {  # name: reads the suite's output on stdin
  out=$(cat); echo "$out" | grep -E '^FAIL|checks, |all passed|Traceback'
  echo "$out" | grep -qE '^[0-9]+ checks, 0 failed|all passed' || echo "FAIL $1 did not finish"
}
throwaway() {  # a HOME and XDG folders of its own for each suite, gone afterwards
  T="$(mktemp -d)"; mkdir -p "$T/home/.config"
  env HOME="$T/home" XDG_CONFIG_HOME="$T/home/.config" XDG_CACHE_HOME="$T/cache" XDG_DATA_HOME="$T/data" \
      XDG_STATE_HOME="$T/state" REEL_TEST_HOME="$T/home" "$@"; rc=$?
  rm -rf "$T"; return $rc
}

if [ -n "${INSTALLED_ONLY:-}" ]; then
  have="$(dpkg-query -W -f='${Version}' bpss-video 2>/dev/null)"
  [ "$have" = "$V" ] && echo "installed: bpss-video $have" || echo "FAIL the installed bpss-video is '${have:-none}', not $V"
  echo "command: $(bpss-video --version 2>&1)"
  echo "== installed: suites"
  for t in $SUITES; do
    echo "$t"; (cd "$R/tests" && throwaway env PYTHONPATH=/usr/lib/bpss-video REEL_CMD=/usr/bin/bpss-video \
      timeout 1800 python3 "$t" 2>&1) | judge "$t (installed)"
  done
  echo "== installed: ui"
  for u in $UI; do
    echo "$u"; (cd "$R/tests" && throwaway env UI_TIMEOUT=600 sh run_installed.sh "$R/tests/$u" 2>&1) | judge "$u (installed)"
  done
  echo "== installed: desktop themes"
  (cd "$R/tests" && UI_TIMEOUT=400 sh theme_run.sh run_installed.sh 2>&1) | grep -E '^--|^FAIL|checks|Traceback'
  echo "SKIP the upgrade over folio-reel and the last bpss-video (needs root: dpkg)"
  echo "SKIP the Wayland pass (needs weston for the suite's tests/wl.sh)"
  exit 0
fi

echo "== suites (source)"
for t in $SUITES; do
  echo "$t"; (cd "$R" && throwaway timeout 1800 python3 "tests/$t" 2>&1) | judge "$t"
done
echo "== ui (source)"
for u in $UI; do
  echo "$u"; (cd "$R" && throwaway env UI_TIMEOUT=600 sh tests/run_ui.sh "$u" 2>&1) | judge "$u"
done
echo "== desktop themes (source)"
(cd "$R" && UI_TIMEOUT=400 sh tests/theme_run.sh 2>&1) | grep -E '^--|^FAIL|checks|Traceback'
echo "== walk"
(cd "$R" && throwaway env UI_TIMEOUT=1500 sh tests/run_ui.sh command_walk.py 2>&1) | grep -E '^FAIL|checks|Traceback'
echo "== deb"
sh "$R/build-deb.sh" "$OUT" && ls -la "$OUT/bpss-video_${V}_all.deb"
echo "== X4-05: against the app it replaces"
if [ -d /srv/jammy ] || [ -n "${X405:-}" ]; then
  SUITE="${SUITE:-$(dirname "$R")/suite}"
  OLD_SRC=${OLD_SRC:-$R} bash "$SUITE/tools/compare-release.sh" bpss-video "$R" "$OUT/bpss-video_${V}_all.deb" ${PREV:-} || \
    echo "X4-05 FAILED: this candidate shows less than the app it replaces"
else
  echo "SKIP X4-05 needs the suite's /srv/jammy chroot (set X405=1 to try anyway)"
fi
echo "== installed package"
echo "SKIP install the candidate (needs root), then: INSTALLED_ONLY=1 tools/release.sh"
echo "SKIP the upgrade over folio-reel and the last bpss-video (needs root: dpkg)"
echo "SKIP the Wayland pass (needs weston for the suite's tests/wl.sh)"
exit 0
