"""Link Studio: a lightweight controller for the Insta360 Link webcam."""
from __future__ import annotations

import json
import os
import sys


def _resource_dir() -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), 'qml')


def app_icon(badge: str = ''):
    """The app icon; badge = a colour ('#e5484d') puts a dot in the corner (tray while recording)."""
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QBrush, QColor, QIcon, QLinearGradient, QPainter, QPen, QPixmap

    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        s = size / 64.0
        g = QLinearGradient(0, 0, 0, size)
        g.setColorAt(0, QColor('#2f3136'))
        g.setColorAt(1, QColor('#17181b'))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(g))
        p.drawRoundedRect(QRectF(2 * s, 2 * s, 60 * s, 60 * s), 14 * s, 14 * s)
        p.setBrush(QColor('#0b0c0e'))
        p.drawEllipse(QPointF(32 * s, 32 * s), 19 * s, 19 * s)
        pen = QPen(QColor('#1ed49a'), max(1.5, 4.5 * s))
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(32 * s, 32 * s), 16 * s, 16 * s)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor('#3b4048'))
        p.drawEllipse(QPointF(32 * s, 32 * s), 8 * s, 8 * s)
        p.setBrush(QColor('#9aa4b2'))
        p.drawEllipse(QPointF(29 * s, 29 * s), 2.5 * s, 2.5 * s)
        if badge:
            p.setPen(QPen(QColor('#17181b'), max(1.0, 3 * s)))
            p.setBrush(QColor(badge))
            p.drawEllipse(QPointF(48 * s, 48 * s), 14 * s, 14 * s)
        p.end()
        icon.addPixmap(pm)
    return icon


class _WindowPlace:
    """Remembers the main window's normal size and place and whether it was maximized (QSettings "window")."""

    def __init__(self, win, settings):
        self.win, self.settings = win, settings
        self.maximized = False
        self.rect = None                # last normal (not maximized) geometry
        try:
            d = json.loads(settings.value('window') or '{}')
        except (TypeError, ValueError):
            d = {}
        r = d.get('rect')
        if isinstance(r, list) and len(r) == 4 and self._on_screen(r):
            self.rect = r
            win.setGeometry(*r)
        self.maximized = bool(d.get('maximized'))
        # Windows resizes a window before it reports it as maximized, so look a moment later
        from PySide6.QtCore import QTimer
        self._timer = QTimer(win, singleShot=True, interval=300)
        self._timer.timeout.connect(self._track)
        for sig in (win.visibilityChanged, win.xChanged, win.yChanged, win.widthChanged, win.heightChanged):
            sig.connect(self._timer.start)

    @staticmethod
    def _on_screen(r):
        from PySide6.QtCore import QRect
        from PySide6.QtGui import QGuiApplication
        want = QRect(*r)
        # at least a good part of the title bar must be on some monitor (one may have been unplugged)
        return any(s.availableGeometry().intersected(want).width() >= 200 and
                   s.availableGeometry().contains(want.x() + want.width() // 2, want.y() + 10)
                   for s in QGuiApplication.screens())

    def _track(self):
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QWindow
        v = self.win.visibility()
        states = self.win.windowStates()
        if v == QWindow.Visibility.Maximized or states & Qt.WindowState.WindowMaximized:
            self.maximized = True
        elif v == QWindow.Visibility.Windowed and not states & (Qt.WindowState.WindowMinimized
                                                                 | Qt.WindowState.WindowFullScreen):
            self.maximized = False
            g = self.win.geometry()
            self.rect = [g.x(), g.y(), g.width(), g.height()]

    def show(self):
        if self.maximized:
            self.win.showMaximized()
        else:
            self.win.showNormal()

    def save(self):
        if self._timer.isActive():
            self._timer.stop()
            self._track()
        self.settings.setValue('window', json.dumps({'rect': self.rect, 'maximized': self.maximized}))
        self.settings.sync()


def main(hook=None):
    os.environ.setdefault('QT_MEDIA_BACKEND', 'windows')
    os.environ.setdefault('QT_QUICK_CONTROLS_STYLE', 'Basic')
    from PySide6.QtCore import QUrl, Qt
    from PySide6.QtGui import QAction
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

    from .hotkeys import Hotkeys
    from .studio import Studio

    app = QApplication(sys.argv)
    app.setApplicationName('Link Studio')
    app.setOrganizationName('Grapie')
    app.setQuitOnLastWindowClosed(False)

    # one copy at a time: a second start just shows the first window
    updated = next((a.split('=', 1)[1] for a in sys.argv if a.startswith('--updated=')), None)
    sock = QLocalSocket()
    sock.connectToServer('LinkStudio-single')
    if updated is not None:            # started by the previous version, which is still closing: wait for it
        import time
        for _ in range(100):
            if not sock.waitForConnected(300):
                break
            sock.abort()
            time.sleep(0.2)
            sock.connectToServer('LinkStudio-single')
    elif sock.waitForConnected(300):
        sock.write(b'show')
        sock.flush()
        sock.waitForBytesWritten(300)
        return 0
    server = QLocalServer()
    QLocalServer.removeServer('LinkStudio-single')
    server.listen('LinkStudio-single')

    icon = app_icon()
    app.setWindowIcon(icon)
    hotkeys = Hotkeys(app)
    studio = Studio(app, hotkeys)

    from PySide6.QtQuick import QQuickImageProvider

    class IconProvider(QQuickImageProvider):
        def __init__(self):
            super().__init__(QQuickImageProvider.ImageType.Pixmap)

        def requestPixmap(self, id_, size, requested):
            n = int(id_) if id_.isdigit() else 64
            return icon.pixmap(n, n)

    engine = QQmlApplicationEngine()
    engine.addImageProvider('appicon', IconProvider())
    engine.rootContext().setContextProperty('studio', studio)
    engine.addImportPath(_resource_dir())
    engine.load(QUrl.fromLocalFile(os.path.join(_resource_dir(), 'Main.qml')))
    if not engine.rootObjects():
        return 1
    root = engine.rootObjects()[0]
    geom = _WindowPlace(root, studio.settings)

    def show_main():
        from PySide6.QtGui import QWindow
        if root.visibility() in (QWindow.Visibility.Hidden, QWindow.Visibility.Minimized):   # back as it was
            geom.show()             # (show() on a visible window would drop the maximized state)
        root.raise_()
        root.requestActivate()

    def on_conn():
        c = server.nextPendingConnection()
        if c:
            c.readyRead.connect(show_main)
            show_main()
    server.newConnection.connect(on_conn)
    studio.showWindowRequested.connect(show_main)

    tray = QSystemTrayIcon(icon)
    tray.setToolTip('Link Studio')
    menu = QMenu()
    texts = {'ru': ('Открыть', 'Запись', 'Пауза', 'Выход', 'идёт запись', 'запись на паузе'),
             'en': ('Open', 'Record', 'Pause', 'Quit', 'recording', 'recording paused')}
    a_show, a_rec, a_pause, a_quit = QAction(menu), QAction(menu), QAction(menu), QAction(menu)
    rec_icons = {'': icon, 'rec': app_icon('#e5484d'), 'paused': app_icon('#f5a623')}

    def retranslate():
        t = texts.get(studio.prefs.get('lang'), texts['en'])
        a_show.setText(t[0])
        a_rec.setText(t[1])
        a_pause.setText(t[2])
        a_quit.setText(t[3])
        on_recording()

    def on_recording():
        # red dot while recording, amber while paused; the tooltip says so too
        t = texts.get(studio.prefs.get('lang'), texts['en'])
        state = ('paused' if studio.recordPaused else 'rec') if studio.recording else ''
        tray.setIcon(rec_icons[state])
        tray.setToolTip('Link Studio' + (' — ' + (t[5] if state == 'paused' else t[4]) if state else ''))
        a_rec.setChecked(studio.recording)
        a_pause.setVisible(studio.recording)
        a_pause.setChecked(studio.recordPaused)
    a_rec.setCheckable(True)
    a_pause.setCheckable(True)
    retranslate()
    studio.prefsChanged.connect(retranslate)
    studio.recordingChanged.connect(on_recording)
    a_show.triggered.connect(show_main)
    a_rec.triggered.connect(studio.toggleRecording)
    a_pause.triggered.connect(studio.togglePause)
    a_quit.triggered.connect(app.quit)
    for a in (a_show, a_rec, a_pause):
        menu.addAction(a)
    menu.addSeparator()
    menu.addAction(a_quit)
    tray.setContextMenu(menu)
    tray.activated.connect(lambda reason: show_main() if reason in (
        QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick) else None)
    tray.show()

    app.aboutToQuit.connect(geom.save)
    app.aboutToQuit.connect(studio.shutdown)

    if '--tray' in sys.argv:          # started with Windows: stay in the tray until opened
        studio.setWindowVisible(False)
    else:
        geom.show()

    if updated is not None:
        from PySide6.QtCore import QTimer
        from . import updater
        QTimer.singleShot(1500, lambda: studio.toast.emit('updateInstalled', 'info', ''))
        tries = [0]

        def clean():                    # the old process (or the setup) may still hold its files for a moment
            tries[0] += 1
            if not updater.clean_after_update() and tries[0] < 20:
                QTimer.singleShot(3000, clean)
        QTimer.singleShot(3000, clean)

    if hook:
        hook(app, studio, root)

    shot = os.environ.get('LINKSTUDIO_SHOT')   # debug: save a picture of the window and quit
    if shot:
        from PySide6.QtCore import QTimer
        delay = int(os.environ.get('LINKSTUDIO_SHOT_DELAY', '6000'))

        def grab():
            root.grabWindow().save(shot)
            app.quit()
        QTimer.singleShot(delay, grab)
    code = app.exec()
    tray.hide()
    del engine
    return code
