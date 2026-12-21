# Link Studio: developer notes

Windows app for the Insta360 Link webcam: Python 3.13, PySide6/QML, PyAV, comtypes. Managed with uv.

## Commands
- Run from source: `uv run python -m link_studio` (`--tray` starts hidden in the tray).
- Build: `uv run python tools/build.py` → `build/Link Studio/` (Nuitka standalone, zig compiler from the dev
  dependencies, no Visual Studio needed), packed as `LinkStudio-<version>-portable-x64.zip` and, with Inno Setup
  installed, `LinkStudio-<version>-setup-x64.exe` (`tools/installer.iss`). `VERSION` lives in `studio.py`.
- Unused Qt modules and DLLs are excluded in `build.py` (`QML_UNUSED`, `DLL_UNUSED`). A new QML import may need its
  module taken off those lists.
- GitHub Actions: `.github/workflows/build.yml` (manual run) builds the exe on a clean runner.
- Settings: `%APPDATA%\Grapie\Link Studio.ini`, portable: `Link Studio.ini` next to the exe (JSON `prefs` and
  `presets`; only changed hotkeys are stored). The app counts as installed when an `unins*.exe` sits next to it.

## Layout (`src/link_studio/`)
- `uvc.py`: DirectShow device list and `IKsControl` (camera control, video proc amp, extension units).
- `control.py`: `ControlWorker` on its own QThread (MTA COM): polling, hot-plug, pan/tilt/zoom, camera features.
- `ffcapture.py`: FFmpeg's dshow demuxer through ctypes, using PyAV's own DLLs.
- `capture.py`: capture thread: decoding (d3d11va first), preview frames, recorder, phone video feed.
- `recorder.py`: MKV/MP4/AVI writer (video copied, audio encoded) and `repair()` for interrupted files.
- `remote.py`, `remote_page.py`: phone remote (HTTP server on the LAN and its single page).
- `updater.py`: update check at start (GitHub latest release, sha256 from the API). Installed: runs the new setup
  with `/VERYSILENT /relaunch=...`. Portable: unpacks the zip to `_update`, moves the app's own files (listed in
  `files.txt`, written by `build.py`) to `_old` (running files can be renamed, not overwritten), moves the new ones in,
  rolls back on any error; other files in the folder stay. HTTPS needs `libssl`/`libcrypto` in the build. The new process gets
  `--updated=<old version>`, waits for the old one to quit and removes `_old`.
- `hotkeys.py`: global hotkeys (`RegisterHotKey` and a native event filter).
- `studio.py`: `Studio`, the object QML sees as `studio`. `qml/`: the interface (`Theme`, `Tr` singletons).

## Camera protocol (Insta360 Link, USB VID 2e1a, firmware 1.4.x)
Standard UVC controls: pan ±145, tilt −90..100, roll ±100 (horizontal fine-tuning), zoom 100..400,
focus 0..100 + auto, white balance 2000..10000 + auto, power line 0..3 (3 = auto).
Vendor extension unit `faf1672d-b71b-4793-8c91-7b1c9b7f95f8` (KS node 1, flags | TOPOLOGY). Selectors used:

| Sel | Meaning |
|---|---|
| 2 | Mode, 52 bytes `[mode, flag, 0…]`: normal `00 00`, tracking `01 00`, whiteboard `04 01`, overhead `05 03`, DeskView `06 10`. Reads `ff` while switching. Whiteboard: `04 02` = board found (corners as 8 float32 from byte 2), drops to `00 03` when no board is found |
| 5 | Gestures, bit mask: bit 1 tracking, bit 2 zoom, bit 3 whiteboard |
| 9 | Exposure compensation, int16, 256 per EV (auto exposure) |
| 14 | Gimbal reset (write 1) |
| 16 | Tone curve (manual exposure): 3 chunks of 255 bytes, 256 uint16 outputs 0..1023 |
| 18 | Tracking speed: 0 fast, 1 normal, 2 slow |
| 19 | Shot: 1 head, 2 half body, 3 full body |
| 22 | Speed move `[pan dir, pan speed, tilt dir, tilt speed]`, dir 1 / 0xff / 0, speed 1..30 (about 2.5°/s each) |
| 25, 29, 30 | ISO (uint16), shutter (uint16, 1/N s), exposure mode (2 auto, 1 manual) |
| 26 | Position: int32 tilt, int32 pan in arc-seconds, both axes in one write |
| 27 | Feature mask, uint16, change one bit at a time: 0 smart composition, 2 HDR, 3 mirror, 5 portrait resolutions and 60 fps (the camera restarts), 7 touch-key tracking, 8 auto tracking when facing the camera, 9 smart adjustment, 10 lock vertical shot |

Do not write selectors 3, 4, 8, 10, 12, 13, 15, 17, 23: identity, bulk transfer, firmware and USB mode.
`tools/ks_spy.py` logs the KS property calls of the official app (Frida) to map more of them.
Full selector map and firmware notes: [schlarpc/insta360-link-firmware-re](https://github.com/schlarpc/insta360-link-firmware-re);
selector names as in [creatorsgarten/insta360-link-controller](https://github.com/creatorsgarten/insta360-link-controller).

## Things to know
- KS property set GUIDs: camera control `{C6E13370-30AC-11d0-A18C-00A0C9118956}`, proc amp
  `{C6E13360-30AC-11d0-A18C-00A0C9118956}`. `KSPROPERTY_CAMERACONTROL_S` is 8-byte aligned (40 bytes).
- dshow ignores `vcodec`: `ffcapture` sets `AVFormatContext.video_codec_id` by offset (found at runtime). dshow does
  not mark keyframes: H.264 NAL type 5 is detected by hand; SPS/PPS go into the container's extradata.
- Decoding stops while nobody sees the picture. When it resumes, the decoder is flushed and fed from the last
  keyframe (the camera sends one every 15 frames), otherwise the picture is broken until the next one.
- Slider writes are coalesced (only the latest value is sent), and a released slider waits for the camera's answer.
- MKV and fragmented MP4 are flushed about once a second; an interrupted file is re-muxed on the next start.
- Mirror flips the picture but not the pan direction: dragging and aiming swap left and right.
- The tone curve follows the official editor (centripetal Catmull-Rom with two fixed hidden end points,
  `control.curve_values`). The camera keeps the last curve written by any app, so it is re-sent after connecting.
- Reading selector 20 (tracked people) outside the start of tracking makes the camera stop answering for seconds.
- Pass muxer options as `container_options=`; plain `options=` also reaches the codecs.
- Testing without a camera: replace `capture.DshowCapture` with a fake, set `uvc.find_link` to return None and point
  `QSettings.setPath` to a temporary folder. `link_studio.main(hook)` calls `hook(app, studio, root)`.
