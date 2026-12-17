# Third-party components

The Link Studio exe is built with Nuitka and contains the components below. Their source code is available from the
links given. Link Studio itself is licensed under the [GPL-3.0](LICENSE).

| Component | Version | License | Source |
|---|---|---|---|
| Python | 3.13 | PSF License 2.0 | https://www.python.org/downloads/source/ |
| Qt 6 | 6.12.1 | LGPL-3.0 | https://download.qt.io/official_releases/qt/ |
| PySide6, Shiboken6 | 6.12.1 | LGPL-3.0 | https://code.qt.io/cgit/pyside/pyside-setup.git/ |
| PyAV | 19.0.2 | BSD-3-Clause | https://github.com/PyAV-Org/PyAV |
| FFmpeg (libavcodec, libavformat, libavdevice, libavfilter, libavutil, libswresample, libswscale; bundled with PyAV) | as in PyAV 19.0.2 | LGPL-3.0-or-later | https://ffmpeg.org/download.html |
| x264 (bundled with PyAV) | 165 | GPL-2.0-or-later | https://code.videolan.org/videolan/x264 |
| x265 (bundled with PyAV) | as in PyAV 19.0.2 | GPL-2.0-or-later | https://bitbucket.org/multicoreware/x265_git |
| Opus, libvpx, dav1d, SVT-AV1, libwebp, libvmaf, libvpl, zlib, libiconv (bundled with PyAV) | as in PyAV 19.0.2 | BSD, MIT, zlib, LGPL-2.1 | see https://github.com/PyAV-Org/pyav-ffmpeg |
| MinGW-w64 runtime (libgcc, libstdc++, winpthreads; bundled with PyAV) | | GPL-3.0 with GCC Runtime Library Exception, MIT/BSD | https://www.mingw-w64.org/ |
| comtypes | 1.5.0 | MIT | https://github.com/enthought/comtypes |
| segno | 1.6.6 | BSD-3-Clause | https://github.com/heuer/segno |
| Nuitka (onefile loader) | 4.4 | Apache-2.0 | https://github.com/Nuitka/Nuitka |

Qt and FFmpeg are used as separate DLLs. They are unpacked next to the program on the first start and can be
replaced there.

Insta360 and Insta360 Link are trademarks of Arashi Vision Inc. This project is not affiliated with Insta360.
