# lumen-settings

Lumen Settings: one window for the look, screens, shortcuts, devices and startup.

Part of [Lumen](https://github.com/lumen-session/lumen-session). Split out of `madkoding/lumen-wm`, with its history.

## Build

```sh
meson setup build --prefix=$PREFIX && meson install -C build
```

## Test

At run time and in its tests it uses: [lumen-common](https://github.com/lumen-session/lumen-common), [lumen-wm](https://github.com/lumen-session/lumen-wm), [lumen-themes](https://github.com/lumen-session/lumen-themes), [lumen-notify](https://github.com/lumen-session/lumen-notify), [lumen-setup](https://github.com/lumen-session/lumen-setup). From a checkout of
[lumen-session](https://github.com/lumen-session/lumen-session), with this repository in `components/lumen-settings`:

```sh
./fetch.sh && ./build.sh $PREFIX lumen-settings && ./test.sh $PREFIX lumen-settings
```
