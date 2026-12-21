"""Builds Link Studio into build/Link Studio/ and packs it twice:
build/LinkStudio-<version>-portable-x64.zip and, when Inno Setup is installed, build/LinkStudio-<version>-setup-x64.exe.

Run:  .venv/Scripts/python.exe tools/build.py
"""
import glob
import os
import shutil
import subprocess
import sys
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))
sys.path.insert(0, os.path.join(ROOT, 'src'))
from link_studio.studio import VERSION  # noqa: E402

# The pyside6 plugin's "qml" family takes every QML module of the wheel and, through their DLLs, WebEngine,
# Quick3D, Charts and so on (~500 MB unpacked). We only use QtQuick (+ Controls.Basic, Dialogs, Layouts),
# QtMultimedia (QVideoSink) and QtQml, so the rest goes.
QML_UNUSED = [
    'Qt3D', 'Qt5Compat', 'QtCharts', 'QtDataVisualization', 'QtGraphs', 'QtGraphs2D', 'QtLocation', 'QtNetwork',
    'QtPositioning', 'QtQuick3D', 'QtRemoteObjects', 'QtScxml', 'QtSensors', 'QtTest', 'QtTextToSpeech',
    'QtWebChannel', 'QtWebEngine', 'QtWebSockets', 'QtWebView',
    'QtQuick/LocalStorage', 'QtQuick/NativeStyle', 'QtQuick/Particles', 'QtQuick/Pdf', 'QtQuick/Scene2D',
    'QtQuick/Scene3D', 'QtQuick/Timeline', 'QtQuick/VectorImage', 'QtQuick/VirtualKeyboard', 'QtQuick/tooling',
    'Qt/labs/StyleKit', 'Qt/labs/animation', 'Qt/labs/assetdownloader', 'Qt/labs/sharedimage',
    'Qt/labs/synchronizer', 'Qt/labs/wavefrontmesh',
] + [f'QtQuick/Controls/{s}' for s in ('FluentWinUI3', 'Fusion', 'Imagine', 'Material', 'Native', 'Universal',
                                         'Windows', 'designer')]
# their libraries next to the exe
DLL_UNUSED = [
    'qt63d*', 'qt6charts*', 'qt6datavisualization*', 'qt6graphs*', 'qt6location*', 'qt6positioning*', 'qt6pdf*',
    'qt6quick3d*', 'qt6spatialaudio*', 'qt6shadertools*', 'qt6webengine*', 'qt6webchannel*', 'qt6websockets*',
    'qt6webview*', 'qt6remoteobjects*', 'qt6scxml*', 'qt6statemachine*', 'qt6sensors*', 'qt6texttospeech*',
    'qt6virtualkeyboard*', 'qt6quicktest*', 'qt6test*', 'qt6quicktimeline*', 'qt6quickvectorimage*',
    'qt6quickparticles*', 'qt6quickshapesdesignhelpers*', 'qt6qmldesignsupport*', 'qt6qmllocalstorage*',
    'qt6qmlxmllistmodel*', 'qt6qmlnetwork*', 'qt6sql*', 'qt6labsanimation*', 'qt6labssharedimage*',
    'qt6labsstylekit*', 'qt6labssynchronizer*', 'qt6labswavefrontmesh*', 'qt6quicknativestyle*',
    'qt6quickcontrols2native*', 'qt6quickcontrols2fluentwinui3*', 'qt6quickcontrols2fusion*',
    'qt6quickcontrols2imagine*', 'qt6quickcontrols2material*', 'qt6quickcontrols2universal*',
    'qt6quickcontrols2windows*',
    'opengl32sw.dll',                     # software OpenGL fallback; Qt Quick draws with Direct3D 11
    # Qt Multimedia's own FFmpeg backend: we only push frames into a QVideoSink, and PyAV brings its own FFmpeg
    # (two FFmpeg copies in one process also confused ffcapture's lookup of the loaded avformat)
    'PySide6/qt-plugins/multimedia/ffmpegmediaplugin.dll',
    'avcodec-*.dll', 'avformat-*.dll', 'avutil-*.dll', 'swresample-*.dll', 'swscale-*.dll',
    'PySide6/qt-plugins/imageformats/qpdf.dll', 'PySide6/qt-plugins/imageformats/qtiff.dll',
]

# Nuitka decides what is the standard library by comparing paths. When the venv's base Python sits behind a link
# that resolves somewhere else (here: the Claude app keeps its own copy of %APPDATA%\uv\python, while PowerShell
# sees the real folder), Nuitka sees no stdlib at all: C errors in importlib.* and an exe without `encodings`.
# So run Nuitka on the resolved base interpreter, with the venv's packages on the path.
python = sys.executable
# a folder may resolve only half-way (the link), a file inside the resolved folder resolves fully
base = os.path.realpath(os.path.join(os.path.realpath(sys.base_prefix), 'Lib', 'os.py'))
base = os.path.dirname(os.path.dirname(base.removeprefix('\\\\?\\')))
env = dict(os.environ)
if os.path.normcase(base) != os.path.normcase(sys.base_prefix):
    import site
    python = os.path.join(base, 'python.exe')
    env['PYTHONPATH'] = os.pathsep.join(site.getsitepackages() + [os.path.join(ROOT, 'src')])
    print('Base Python resolves elsewhere, building with', python)

args = [
    python, '-m', 'nuitka',
    '--mode=standalone',
    '--zig',
    '--assume-yes-for-downloads',
    '--enable-plugin=pyside6',
    '--include-qt-plugins=qml,multimedia',
    '--noinclude-qt-plugins=tls',
    *[f'--noinclude-dlls=PySide6/qml/{d}/*' for d in QML_UNUSED],
    *[f'--noinclude-data-files=PySide6/qml/{d}/*' for d in QML_UNUSED],
    *[f'--noinclude-dlls={p}' for p in DLL_UNUSED],
    '--include-package=link_studio',
    '--include-package=comtypes',
    '--include-package=av',
    '--include-package=segno',
    f'--include-data-dir={ROOT}/src/link_studio/qml=link_studio/qml',
    '--windows-console-mode=disable',
    f'--windows-icon-from-ico={ROOT}/assets/link_studio.ico',
    '--company-name=Grapie',
    '--product-name=Link Studio',
    '--file-description=Link Studio',
    f'--product-version={VERSION}',
    f'--file-version={VERSION}',
    '--output-filename=Link Studio.exe',
    f'--output-dir={ROOT}/build',
    '--remove-output',
    f'{ROOT}/tools/entry.py',
]
BUILD = os.path.join(ROOT, 'build')
APP = os.path.join(BUILD, 'Link Studio')
os.makedirs(BUILD, exist_ok=True)
for old in (APP, os.path.join(BUILD, 'entry.dist')):
    shutil.rmtree(old, ignore_errors=True)
code = subprocess.call(args, cwd=ROOT, env=env)
if code:
    sys.exit(code)
os.replace(os.path.join(BUILD, 'entry.dist'), APP)
for f in ('LICENSE', 'THIRD_PARTY_NOTICES.md'):
    shutil.copy(os.path.join(ROOT, f), APP)
for f in ('libssl-3*.dll', 'libcrypto-3*.dll'):        # without them the update check can't use HTTPS
    if not glob.glob(os.path.join(APP, f)):
        sys.exit(f'{f} is missing in the build')
# the app's own files: a portable update replaces these and leaves everything else in the folder alone
own = [os.path.relpath(os.path.join(d, f), APP) for d, _, files in os.walk(APP) for f in files]
with open(os.path.join(APP, 'files.txt'), 'w', encoding='utf-8') as out:
    out.write('\n'.join(sorted(own + ['files.txt'])) + '\n')

# portable: the folder in a zip (settings are kept next to the exe when there is no uninstaller)
portable = os.path.join(BUILD, f'LinkStudio-{VERSION}-portable-x64.zip')
with zipfile.ZipFile(portable, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for path in sorted(glob.glob(os.path.join(APP, '**', '*'), recursive=True)):
        if os.path.isfile(path):
            z.write(path, os.path.join('Link Studio', os.path.relpath(path, APP)))
print('portable:', portable, os.path.getsize(portable) // 2**20, 'MB')

# installer
iscc = os.environ.get('ISCC') or shutil.which('ISCC') or next(
    (p for p in glob.glob(r'C:\Program Files*\Inno Setup *\ISCC.exe')), None)
if not iscc:
    print('Inno Setup not found: no installer built')
    sys.exit(0)
code = subprocess.call([iscc, '/Q', f'/DVersion={VERSION}', f'/DSource={APP}', f'/DRoot={ROOT}', f'/O{BUILD}',
                        os.path.join(ROOT, 'tools', 'installer.iss')])
if code:
    sys.exit(code)
setup = os.path.join(BUILD, f'LinkStudio-{VERSION}-setup-x64.exe')
print('installer:', setup, os.path.getsize(setup) // 2**20, 'MB')
