#!/bin/sh
# Build the host for Linux in the cncr-linux container (tools/linux/Containerfile),
# from the lift already in work/gen and the pcrecomp in work/pcrecomp, into
# build-linux/; then, with GAME (the game folder), run it headless, drawing
# with Mesa's software Vulkan (lavapipe: CNCR_VULKAN_ANY lets it).
#
#   tools/linux/build.sh [GAME] [FRAMES]
#
# CNCR_AUTO, if set, goes through to the run (scripted input, src/host/game.c).
#
# JOBS (default 1), GEN_OPT (default -O1) and a Release build (no -g: debug
# information for a lifted file is most of what compiling it takes) keep the
# compile inside a small VM's memory: 2 GB ran out at -O1 -g.
set -eu
repo=$(cd "$(dirname "$0")/../.." && pwd)
game=${1:-}
frames=${2:-3000}
set -- -v "$repo:/src"                      # paths with spaces stay whole
[ -n "$game" ] && set -- "$@" -v "$game:/game:ro"
[ -e /dev/dri ] && set -- "$@" --device /dev/dri          # a real GPU, when there is one (a Steam Deck)
podman run --rm "$@" -e CNCR_AUTO="${CNCR_AUTO:-}" -w /src cncr-linux sh -c "
    cmake -S . -B build-linux -G Ninja -DGEN_DIR=/src/work/gen -DPCRECOMP=/src/work/pcrecomp \
          -DCMAKE_BUILD_TYPE=Release -DGEN_OPT=${GEN_OPT:--O1} >/dev/null &&
    cmake --build build-linux -j ${JOBS:-1} &&
    if [ -n '$game' ]; then
        mkdir -p /tmp/run && cp -as /game /tmp/run/game &&
        CNCR_VULKAN_ANY=1 build-linux/cncr --game /tmp/run/game --run --headless --windowed --size 800x600 --skip-intro \
            --frames $frames --shot /src/work/linux-last.bmp --verbose
    fi"
