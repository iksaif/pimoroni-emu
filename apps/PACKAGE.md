# pimoroni-emulator-apps

Demo apps for [pimoroni-emulator](https://pypi.org/project/pimoroni-emulator/),
a desktop emulator for Pimoroni devices. Unofficial community project, not
affiliated with Pimoroni.

```bash
pip install pimoroni-emulator-apps    # also installs pimoroni-emulator
pimoroni-emulator --list-apps
pimoroni-emulator --device tufty tufty/hello_badge
pimoroni-emulator --device presto presto/touch_demo
```

Pimoroni's own firmware apps, and badgeware apps that use the ROM fonts or
`/system/assets`, are not included: run those from a clone of
<https://github.com/iksaif/pimoroni-emu> with its submodules.
