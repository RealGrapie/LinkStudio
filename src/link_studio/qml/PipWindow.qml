import QtQuick
import QtQuick.Window
import QtMultimedia

// Picture in picture: a small borderless video window, optionally kept above all other windows.
// The picture works like the main preview (drag to turn, wheel to zoom, double-click to aim);
// drag the top strip to move the window, drag a corner to resize.
Window {
    id: pip
    signal backToMain()
    readonly property bool pinned: studio.prefs.pipPinned !== false
    readonly property bool live: studio.streamState === "live" && studio.previewOn

    flags: Qt.Window | Qt.FramelessWindowHint | (pinned ? Qt.WindowStaysOnTopHint : 0)
    color: "#000000"
    width: 480; height: 270
    minimumWidth: 200; minimumHeight: 112
    title: "Link Studio"

    // saved place if it is still on a screen, else the bottom-right corner of the given screen
    function place(scr) {
        const g = studio.prefs.pipGeometry
        if (g && g.w) {
            for (const sc of Qt.application.screens) {
                if (g.x + 40 >= sc.virtualX && g.x + 40 < sc.virtualX + sc.width
                        && g.y + 20 >= sc.virtualY && g.y + 20 < sc.virtualY + sc.height) {
                    pip.width = g.w; pip.height = g.h; pip.x = g.x; pip.y = g.y
                    return
                }
            }
        }
        pip.width = 480; pip.height = 270
        pip.x = scr.virtualX + scr.width - pip.width - 32
        pip.y = scr.virtualY + scr.height - pip.height - 80
    }
    function remember() {
        studio.setPref("pipGeometry", { x: pip.x, y: pip.y, w: pip.width, h: pip.height })
    }

    onVisibleChanged: {
        if (visible) studio.addVideoSink(video.videoSink)
        else { studio.removeVideoSink(video.videoSink); remember() }
    }

    VideoOutput {
        id: video
        anchors.fill: parent
        fillMode: VideoOutput.PreserveAspectFit
        visible: pip.live
    }

    Text {
        anchors.fill: parent
        anchors.margins: 16
        visible: !pip.live
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        wrapMode: Text.WordWrap
        color: "#99ffffff"
        font.family: Theme.font; font.pixelSize: Theme.fs
        text: !studio.connected ? Tr.s.noCamera : !studio.previewOn ? Tr.s.previewClosed : Tr.s.opening
    }

    HoverHandler { id: hover }

    // picture: drag to turn the camera, wheel to zoom, double-click to aim (same as the main window)
    MouseArea {
        id: drag
        x: video.contentRect.x; y: video.contentRect.y
        width: video.contentRect.width; height: video.contentRect.height
        enabled: pip.live && studio.connected
        acceptedButtons: Qt.LeftButton
        preventStealing: true
        cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
        property point start
        property bool aimed: false      // double-clicked: a shake before the release must not cut the turn short
        onPressed: (m) => { aimed = false; start = Qt.point(m.x, m.y); studio.dragBegin() }
        onPositionChanged: (m) => {
            if (pressed && !aimed) studio.dragTo((m.x - start.x) / width, (m.y - start.y) / height)
        }
        onReleased: studio.dragEnd()
        onCanceled: studio.dragEnd()
        onDoubleClicked: (m) => { aimed = true; studio.aimAt(m.x / width - 0.5, m.y / height - 0.5) }
        onWheel: (w) => { if (w.angleDelta.y) studio.zoomBy(w.angleDelta.y > 0 ? 1 : -1) }
    }

    // invisible title bar: drag here to move the window
    Item {
        id: header
        width: parent.width; height: 34
        Rectangle {
            anchors.fill: parent
            opacity: hover.hovered ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: 150 } }
            gradient: Gradient {
                GradientStop { position: 0; color: "#99000000" }
                GradientStop { position: 1; color: "#00000000" }
            }
        }
        DragHandler {
            target: null
            onActiveChanged: if (active) pip.startSystemMove()
        }
        HoverHandler { cursorShape: Qt.SizeAllCursor }
    }

    // corner grips for resizing
    Repeater {
        model: [
            { e: Qt.TopEdge | Qt.LeftEdge, ax: 0, ay: 0, c: Qt.SizeFDiagCursor },
            { e: Qt.TopEdge | Qt.RightEdge, ax: 1, ay: 0, c: Qt.SizeBDiagCursor },
            { e: Qt.BottomEdge | Qt.LeftEdge, ax: 0, ay: 1, c: Qt.SizeBDiagCursor },
            { e: Qt.BottomEdge | Qt.RightEdge, ax: 1, ay: 1, c: Qt.SizeFDiagCursor }
        ]
        delegate: MouseArea {
            required property var modelData
            width: 14; height: 14
            x: modelData.ax ? pip.width - width : 0
            y: modelData.ay ? pip.height - height : 0
            cursorShape: modelData.c
            preventStealing: true
            onPressed: pip.startSystemResize(modelData.e)
        }
    }

    // buttons appear while the mouse is over the window
    Row {
        anchors.top: parent.top; anchors.right: parent.right; anchors.topMargin: 2; anchors.rightMargin: 4
        spacing: 2
        opacity: hover.hovered ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 150 } }
        IconButton {
            size: 30; iconSize: 13
            bgColor: "transparent"
            glyph: pip.pinned ? Theme.iPinned : Theme.iPin
            iconColor: pip.pinned ? Theme.accent : "#ffffff"
            hoverColor: "#33ffffff"
            tip: pip.pinned ? Tr.s.unpin : Tr.s.pinOnTop
            onClicked: studio.setPref("pipPinned", !pip.pinned)
        }
        IconButton {
            size: 30; iconSize: 12
            glyph: Theme.iClose; iconColor: "#ffffff"
            hoverColor: "#33ffffff"
            tip: Tr.s.openApp
            onClicked: pip.backToMain()
        }
    }

    // recording dot
    Rectangle {
        visible: studio.recording
        x: 10; y: 10; width: 10; height: 10; radius: 5
        color: Theme.danger
        SequentialAnimation on opacity {
            running: studio.recording; loops: Animation.Infinite
            NumberAnimation { to: 0.25; duration: 700 }
            NumberAnimation { to: 1; duration: 700 }
        }
    }
}
