#!/bin/sh
# Build the host for Linux in the cncr-linux container (tools/linux/Containerfile),
# from the lift already in work/gen and the pcrecomp in work/pcrecomp, into
# build-linux/; then, with GAME (the game folder), run it headless, drawing
# with Mesa's software Vulkan (lavapipe: CNCR_VULKAN_ANY lets it).
#
#   tools/linux/build.sh [GAME] [FRAMES]
#
# CNCR_AUTO, if set, goes through to the run (scripted input, src/host/game.c).
# WINDOW=1 runs it on this machine's screen, with sound, rather than headless
# (DISPLAY and XAUTHORITY of the desktop session; SIZE, default 1280x800;
# EXTRA, more of the host's options, such as --skip-intro).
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
# The game controllers this user can open (on a Deck, Steam's virtual
# Xbox 360 pad): SDL finds them by scanning /dev/input, with no udev here.
for n in /sys/class/input/event*/device/name; do
    ev=$(basename "$(dirname "$(dirname "$n")")")
    if grep -qiE 'pad|gamepad|joystick' "$n" 2>/dev/null && [ -r "/dev/input/$ev" ]; then
        set -- "$@" --device "/dev/input/$ev"
    fi
done
set -- "$@" -e SDL_JOYSTICK_DISABLE_UDEV=1
run='--headless --windowed --size 800x600 --skip-intro'
if [ "${WINDOW:-0}" = 1 ]; then
    # On this machine's screen: its X server (Xwayland under a Wayland
    # desktop, as a Steam Deck's), its cookie, and its PulseAudio socket
    # (PipeWire's), full screen at SIZE (default 1280x800, a Deck's panel).
    : "${DISPLAY:?WINDOW=1 needs DISPLAY (and XAUTHORITY) of the desktop session}"
    rt=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}
    set -- "$@" -v /tmp/.X11-unix:/tmp/.X11-unix -e DISPLAY="$DISPLAY" -e SDL_VIDEODRIVER=x11
    [ -n "${XAUTHORITY:-}" ] && set -- "$@" -v "$XAUTHORITY:/run/xauth:ro" -e XAUTHORITY=/run/xauth
    [ -S "$rt/pulse/native" ] && set -- "$@" -v "$rt/pulse/native:/run/pulse:rw" -e PULSE_SERVER=unix:/run/pulse
    run="--size ${SIZE:-1280x800} ${EXTRA:-}"
fi
podman run --rm "$@" -e CNCR_AUTO="${CNCR_AUTO:-}" -w /src cncr-linux sh -c "
    cmake -S . -B build-linux -G Ninja -DGEN_DIR=/src/work/gen -DPCRECOMP=/src/work/pcrecomp \
          -DCMAKE_BUILD_TYPE=Release -DGEN_OPT=${GEN_OPT:--O1} >/dev/null &&
    cmake --build build-linux -j ${JOBS:-1} &&
    if [ -n '$game' ]; then
        mkdir -p /tmp/run && cp -as /game /tmp/run/game &&
        CNCR_VULKAN_ANY=1 build-linux/cncr --game /tmp/run/game --run $run \
            --frames $frames --shot /src/work/linux-last.bmp --verbose
    fi"
