#!/bin/sh
# Before a tag: this checkout, with the pcrecomp app/pcrecomp.lock names, built
# from the game and played, headless. Needs the game, so no CI can do it.
#
#   tools/test/release_check.sh GAME
#
# GAME: the game folder (tools/install/install.py makes it; it is only read).
# Everything goes in work/release-check, with each step's log in logs/. About
# half an hour; exits 0 only if every step passed. The campaign's pictures are
# not compared (campaign.py --refs does that).
set -eu
case ${1:-} in ''|-h|--help) sed -n '2,/^set -eu/{/^set -eu/d;p;}' "$0"; exit 2;; esac
GAME=$(cd "$1" && pwd)
cd "$(dirname "$0")/../.."
OUT=work/release-check
. tools/test/lib.sh
echo "$(git log -1 --format="%h %s")$([ -z "$(git status --porcelain)" ] || echo " (and changes not committed)")"
locked_pcrecomp "$OUT/pcrecomp"
export PCRECOMP="$OUT/pcrecomp"

step "the tools' tests" "$PY" -I tools/test/test_tools.py || :
step "the host on no lifted code" tools/test/host_build.sh "$OUT/host-build" || :
step 'the modules are this build' "$PY" -I tools/gen/modules.py "$GAME" || finish
step 'analysis' "$PY" -I tools/gen/analyse.py "$GAME" "$OUT/analysis" || finish
step 'lift' "$PY" -I run_lift.py --work "$OUT/analysis" --out "$OUT/gen" || finish
step 'configure' cmake -G Ninja -S . -B "$OUT/build" -DPCRECOMP="$PCRECOMP" -DGEN_DIR="$OUT/gen" || finish
step 'compile' cmake --build "$OUT/build" || finish

HOST=$OUT/build/cncr
step 'it boots' "$PY" -I tools/test/boot.py "$HOST" "$GAME" || finish
step 'quit from the menu' "$PY" -I tools/test/boot.py "$HOST" "$GAME" --quit || :
step 'the tutorial, with sound' "$PY" -I tools/test/boot.py "$HOST" "$GAME" --tutorial --sound || :
step 'the tutorial, with a controller' "$PY" -I tools/test/boot.py "$HOST" "$GAME" --pad || :
step 'every campaign mission' "$PY" -I tools/test/campaign.py "$HOST" "$GAME" || :
finish
