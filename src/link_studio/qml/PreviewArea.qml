import QtQuick
import QtQuick.Controls.Basic
import QtMultimedia

Rectangle {
    id: area
    // while the picture shows, the bars around it take the window colour
    color: live ? Theme.bg : Theme.stage
    radius: 10
    clip: true

    readonly property bool live: studio.streamState === "live" && studio.previewOn

    VideoOutput {
        id: video
        anchors.fill: parent
        fillMode: VideoOutput.PreserveAspectFit
        visible: area.live
        Component.onCompleted: studio.addVideoSink(video.videoSink)
    }

    // drag to turn, wheel to zoom, double-click to aim
    MouseArea {
        id: drag
        x: video.contentRect.x; y: video.contentRect.y
        width: video.contentRect.width; height: video.contentRect.height
        enabled: area.live && studio.connected
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton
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

    // whiteboard search hint, top centre (shown even with the preview closed, like the official app)
    // once the board is found the same card says so for a moment, then hides by itself
    property bool wbJustFound: false
    readonly property bool wbFound: studio.cam.wbFound === true
    onWbFoundChanged: { wbJustFound = wbFound; if (wbFound) wbFoundTimer.restart() }
    Timer { id: wbFoundTimer; interval: 2500; onTriggered: area.wbJustFound = false }
    Rectangle {
        visible: studio.cam.wbSearching === true || area.wbJustFound
        anchors.horizontalCenter: parent.horizontalCenter
        y: 16
        z: 5
        height: 32; radius: 6
        width: wbRow.implicitWidth + 24
        color: "#ffffff"
        Row {
            id: wbRow
            anchors.centerIn: parent
            spacing: 8
            Icon {
                glyph: area.wbJustFound ? Theme.iCheck : Theme.iWarn
                color: area.wbJustFound ? "#10a877" : "#f5a623"
                font.pixelSize: 14; anchors.verticalCenter: parent.verticalCenter
            }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: area.wbJustFound ? Tr.s.wbFound : Tr.s.wbSearching; color: "#1b1c1f"
                font.family: Theme.font; font.pixelSize: Theme.fsSmall
            }
        }
    }

    // HDR badge, top-left like the official app (next to the recording badge while recording);
    // crossed out when the current format can't use HDR (4K, 50/60 fps)
    Rectangle {
        id: hdrBadge
        readonly property bool blocked: (studio.format.w || 0) >= 3840 || (studio.format.fps || 0) >= 50
        visible: area.live && studio.cam.hdr === true
        x: recBadge.visible ? recBadge.x + recBadge.width + 8 : 14
        y: 14 + (28 - height) / 2
        width: hdrText.implicitWidth + 10; height: 20; radius: 4
        color: "#66000000"
        border.color: "#ffffff"; border.width: 1.5
        Text {
            id: hdrText
            anchors.centerIn: parent
            text: "HDR"
            color: "#ffffff"
            font.family: Theme.font; font.pixelSize: 11; font.weight: Font.Bold; font.letterSpacing: 0.5
        }
        Rectangle {
            visible: hdrBadge.blocked
            anchors.centerIn: parent
            width: Math.hypot(parent.width, parent.height) - 2; height: 1.5
            rotation: -Math.atan2(parent.height, parent.width) * 180 / Math.PI
            color: "#ffffff"
            antialiasing: true
        }
    }

    // recording badge
    Rectangle {
        id: recBadge
        visible: studio.recording
        x: 14; y: 14
        height: 28; width: recRow.width + 20; radius: 14
        color: "#cc000000"
        Row {
            id: recRow
            anchors.centerIn: parent
            spacing: 8
            Rectangle {
                width: 9; height: 9; radius: 5; color: Theme.danger
                anchors.verticalCenter: parent.verticalCenter
                SequentialAnimation on opacity {
                    running: studio.recording; loops: Animation.Infinite
                    NumberAnimation { to: 0.25; duration: 700 }
                    NumberAnimation { to: 1; duration: 700 }
                }
            }
            Text {
                color: "#ffffff"; font.family: Theme.font; font.pixelSize: Theme.fs
                font.features: { "tnum": 1 }
                text: {
                    const s = Math.floor(studio.recordSeconds)
                    const hh = Math.floor(s / 3600), mm = Math.floor(s / 60) % 60, ss = s % 60
                    const t = (hh ? hh + ":" : "") + String(mm).padStart(2, "0") + ":" + String(ss).padStart(2, "0")
                    return t + "  ·  " + studio.recordMegabytes.toFixed(0) + " " + Tr.s.mbytes
                }
            }
        }
    }

    // zoom factor flashes when it changes
    Rectangle {
        id: zoomFlash
        anchors.horizontalCenter: parent.horizontalCenter
        y: 16
        height: 30; width: zt.implicitWidth + 24; radius: 15
        color: "#aa000000"
        opacity: 0
        Text {
            id: zt; anchors.centerIn: parent; color: "#ffffff"
            font.family: Theme.font; font.pixelSize: 14
            text: ((studio.cam.zoom || 100) / 100).toFixed(1) + "x"
        }
        Connections {
            target: studio
            function onCamChanged() {
                if (zoomFlash.last !== studio.cam.zoom && zoomFlash.last !== undefined && area.live) zoomAnim.restart()
                zoomFlash.last = studio.cam.zoom
            }
        }
        property var last
        SequentialAnimation {
            id: zoomAnim
            NumberAnimation { target: zoomFlash; property: "opacity"; to: 1; duration: 100 }
            PauseAnimation { duration: 700 }
            NumberAnimation { target: zoomFlash; property: "opacity"; to: 0; duration: 400 }
        }
    }

    // placeholder states
    Column {
        anchors.centerIn: parent
        spacing: 10
        visible: !area.live
        width: Math.min(parent.width - 60, 460)

        BusyIndicator {
            anchors.horizontalCenter: parent.horizontalCenter
            visible: studio.connected && studio.previewOn && studio.streamState !== "error"
            running: visible
            implicitWidth: 36; implicitHeight: 36
        }
        Icon {
            anchors.horizontalCenter: parent.horizontalCenter
            visible: !studio.connected || !studio.previewOn || studio.streamState === "error"
            glyph: !studio.connected ? Theme.iPlug : studio.streamState === "error" ? Theme.iWarn : Theme.iVideo
            font.pixelSize: 34
            color: Theme.textFaint
        }
        Label2 {
            width: parent.width; horizontalAlignment: Text.AlignHCenter
            font.pixelSize: 15
            text: !studio.connected ? Tr.s.noCamera
                : !studio.previewOn ? Tr.s.previewClosed
                : studio.streamState === "error" ? (studio.streamError === "busy" ? Tr.s.busy : Tr.s.streamError)
                : Tr.s.opening
        }
        Label2 {
            width: parent.width; horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap; elide: Text.ElideNone
            color: Theme.textDim; font.pixelSize: Theme.fsSmall
            visible: text !== ""
            text: !studio.connected ? Tr.s.noCameraSub
                : !studio.previewOn ? Tr.s.previewClosedSub
                : studio.streamState === "error" ? (studio.streamError === "busy" ? Tr.s.busySub : studio.streamError)
                : ""
        }
        PillButton {
            anchors.horizontalCenter: parent.horizontalCenter
            visible: studio.connected && (!studio.previewOn || studio.streamState === "error")
            text: !studio.previewOn ? Tr.s.openPreview : Tr.s.retry
            onClicked: studio.previewOn ? studio.retry() : studio.setPreview(true)
        }
    }
}
