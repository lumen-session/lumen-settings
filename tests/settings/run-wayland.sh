#!/bin/bash
# Lumen Settings in a Wayland session of its own, with two monitors that are not there (headless) and X11 files that
# have to stay as they are: once as a Wayland program and once through Xwayland.
#
#   tests/settings/run-wayland.sh [PREFIX]
#
# Needs a lumen-wm with its Wayland backend (LUMEN_WM=its path), wlr-randr, swaybg and grim. SHOTS=dir keeps a picture
# of each page.
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
PREFIX=${1:-/usr/local}
WM=${LUMEN_WM:-$PREFIX/bin/lumen-wm}
for tool in wlr-randr swaybg grim; do
    command -v $tool >/dev/null || { echo "skipped: there is no $tool"; exit 0; }
done
if [ -z "${SETTINGS_TEST_BUS:-}" ]; then
    SETTINGS_TEST_BUS=1 NO_AT_BRIDGE=1 exec dbus-run-session -- "$0" "$@"
fi
ldd "$WM" 2>/dev/null | grep -q wlroots || { echo "skipped: $WM has no Wayland backend"; exit 0; }
WORK=$(mktemp -d) || exit 1
trap 'kill $(jobs -p) 2>/dev/null; wait 2>/dev/null; rm -rf "$WORK"' EXIT
mkdir -m700 "$WORK/run"
export HOME=$WORK/home PATH=$WORK/bin:$PREFIX/bin:$PATH CALLS=$WORK/calls XDG_RUNTIME_DIR=$WORK/run
export XDG_CONFIG_HOME=$HOME/.config XDG_DATA_HOME=$HOME/.local/share XDG_STATE_HOME=$HOME/.local/state \
       XDG_CACHE_HOME=$HOME/.cache
export LC_ALL=C.UTF-8 LANGUAGE=es LUMEN_BACKEND=wayland XDG_SESSION_TYPE=wayland
unset DISPLAY WAYLAND_DISPLAY
mkdir -p "$WORK/bin" "$XDG_CONFIG_HOME/lumen" "$XDG_CONFIG_HOME/nitrogen" "$XDG_DATA_HOME/lumen-wm/wallpapers" \
         "$XDG_DATA_HOME/lumen-wm/span" "$XDG_STATE_HOME"
sed 's|<name>Clearlooks</name>|<name>Lumen-Mocha</name>|' "${RCDIR:-$PREFIX/etc/xdg/openbox}/rc.xml" \
    >"$XDG_CONFIG_HOME/lumen/rc.xml"

# none of these is for a Wayland session
for tool in xrandr nitrogen xprop wmctrl xdotool xinput setxkbmap xset xdpyinfo; do
    printf '#!/bin/sh\necho "%s $*" >>"$CALLS"\n' $tool >"$WORK/bin/$tool"
done
printf '#!/bin/sh\nexit 0\n' | tee "$WORK/bin/lumen-notify" "$WORK/bin/notify-send" "$WORK/bin/systemctl" \
    "$WORK/bin/work" "$WORK/bin/wpctl" "$WORK/bin/bluetoothctl" >"$WORK/bin/kitty"
chmod +x "$WORK"/bin/*
for c in red:uno blue:dos; do
    convert -size 320x180 "xc:${c%:*}" "$XDG_DATA_HOME/lumen-wm/wallpapers/${c#*:}.png"
done
# the X11 session's
convert -size 90x160 xc:green "$XDG_DATA_HOME/lumen-wm/span/DP-0-aa.png"
echo "$XDG_DATA_HOME/lumen-wm/wallpapers/uno.png" >"$XDG_DATA_HOME/lumen-wm/span/source"
printf '[xin_0]\nfile=%s\nmode=5\n' "$XDG_DATA_HOME/lumen-wm/span/DP-0-aa.png" >"$XDG_CONFIG_HOME/nitrogen/bg-saved.cfg"
echo 'xrandr --output DP-0 --auto' >"$XDG_CONFIG_HOME/lumen/monitors.sh"
echo 'nitrogen --restore &' >"$XDG_CONFIG_HOME/lumen/autostart"
mkdir -p "$XDG_CONFIG_HOME/picom"
cp "$PREFIX/share/lumen-wm/setup/picom.conf" "$XDG_CONFIG_HOME/picom/"

env WLR_BACKENDS=headless WLR_RENDERER="${WLR_RENDERER:-pixman}" WLR_HEADLESS_OUTPUTS=2 \
    ${LUMEN_WM_LIBS:+LD_LIBRARY_PATH=$LUMEN_WM_LIBS} "$WM" --sm-disable >"$WORK/wm.log" 2>&1 &
for i in $(seq 100); do
    [ -S "$WORK/run/wayland-0" ] && [ -n "$(sed -n 's/.*DISPLAY=:/&/p' "$WORK/wm.log")" ] && break; read -rt 0.1 <> <(:)
done
[ -S "$WORK/run/wayland-0" ] || { echo "Bail out! lumen-wm did not start on Wayland"; cat "$WORK/wm.log"; exit 1; }
export WAYLAND_DISPLAY=wayland-0
DISPLAY=$(sed -n 's/.*DISPLAY=\(:[0-9]*\)$/\1/p' "$WORK/wm.log" | head -1); export DISPLAY
fail=0
for backend in ${BACKENDS:-wayland x11}; do
    echo "== GDK_BACKEND=$backend"
    GDK_BACKEND=$backend timeout 90 /usr/bin/python3 -B -W ignore::ResourceWarning "$HERE/wayland_test.py" "$PREFIX" ${CASES:-} || fail=1
done
exit $fail
