<p align="center">
  <img src="assets/logo.png" width="112" alt="">
</p>

<h1 align="center">Link Studio</h1>

<p align="center">A Windows app for the Insta360 Link webcam. A free alternative to Insta360 Link Controller.</p>

<p align="center"><a href="README.ru.md">Русский</a></p>

<p align="center">
  <img src="assets/screenshot.png" width="860" alt="Link Studio window">
</p>

## Features

- **Preview** of the camera. Drag the picture to turn the camera, use the wheel to zoom, double-click to centre a point.
- **Modes:** AI tracking, whiteboard, overhead, DeskView.
- **Picture:** auto or manual exposure (ISO, shutter), exposure compensation, tone curve editor compatible with the
  official one, white balance, focus, brightness, contrast, saturation, sharpness, anti-flicker, HDR, mirror,
  horizontal fine-tuning. Picture settings can be applied on every start.
- **Tracking and framing:** tracking speed, shot size, smart composition, smart adjustment, gesture control.
- **Scenes:** saved camera position, zoom, mode and picture settings, applied with one click or a hotkey.
- **Recording** with sound to MKV, MP4 or AVI (AAC, Opus, FLAC or PCM audio), with pause, splitting into parts and a
  stop timer. A recording interrupted by a crash or power loss is restored on the next start.
- **Screenshots** to PNG.
- **Hotkeys** with the same defaults as the official app; each can be made to work in any app.
- **Phone remote:** open a page by scanning a QR code (same Wi-Fi network). Modes, joystick, zoom, scenes,
  recording and a live preview.
- **Updates:** at start the app asks GitHub for a newer release; one click downloads it, checks its checksum,
  installs it and restarts. Can be turned off in Settings → About.
- Mini panel, picture in picture, tray icon, start with Windows.
- Dark and light theme, English and Russian.

## Requirements

- Windows 11, 64-bit. Windows 10 should work if the Segoe Fluent Icons font is installed (not tested).
- Insta360 Link. Other Insta360 webcams are not supported.

## Download

From [Releases](../../releases):

- `LinkStudio-<version>-setup-x64.exe`: installer. Installs for the current user, no administrator rights needed;
  adds a Start menu shortcut and an entry in Settings → Apps for removal.
- `LinkStudio-<version>-portable-x64.zip`: portable. Unpack anywhere you can write to and run `Link Studio.exe`;
  settings are kept in `Link Studio.ini` next to it.

While the preview is open, other apps cannot use the camera. Close the preview to free it; turning the camera and
settings keep working.

## Phone remote

The remote is a page served by Link Studio on port 8360 of your computer. The page is plain HTTP and works only in the
local network. Access needs the secret key contained in the QR code. Windows may ask to allow Link Studio in the
firewall the first time.

## Building from source

Needs [uv](https://docs.astral.sh/uv/).

```powershell
uv sync
uv run python -m link_studio
```

Building the exe (Nuitka; the zig compiler comes with the dev dependencies, Visual Studio is not needed):

```powershell
uv run python tools/build.py
```

The result is the folder `build/Link Studio`, the portable zip and, if
[Inno Setup](https://jrsoftware.org/isinfo.php) is installed, the installer (`tools/installer.iss`). The exe can also be built on GitHub: Actions → Build → Run workflow.
Notes on the code and the camera protocol: [CLAUDE.md](CLAUDE.md).

## Settings

`%APPDATA%\Grapie\Link Studio.ini` (installed or run from source), `Link Studio.ini` next to the exe (portable).

## Acknowledgements

- [schlarpc/insta360-link-firmware-re](https://github.com/schlarpc/insta360-link-firmware-re): reverse engineering of
  the Insta360 Link firmware and its UVC extension-unit protocol.
- [creatorsgarten/insta360-link-controller](https://github.com/creatorsgarten/insta360-link-controller): the control
  selector names of the official app.

## License

[GPL-3.0](LICENSE). The exe contains third-party components under their own licenses, see
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

Insta360 and Insta360 Link are trademarks of Arashi Vision Inc. This project is not affiliated with or endorsed by
Insta360.
