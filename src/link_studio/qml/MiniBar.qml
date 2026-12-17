import QtQuick
import QtQuick.Window

// Small always-on-top control strip; the main window hides while it is shown.
Window {
    id: mini
    signal backToMain()
    flags: Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
    color: "transparent"
    width: bar.width
    height: bar.height
    title: "Link Studio"

    Rectangle {
        id: bar
        width: row.width + 16
        height: 62
        radius: 12
        color: Theme.panel
        border.color: Theme.divider

        DragHandler {
            target: null
            onActiveChanged: if (active) mini.startSystemMove()
        }

        Row {
            id: row
            anchors.verticalCenter: parent.verticalCenter
            x: 8
            spacing: 8

            Column {
                anchors.verticalCenter: parent.verticalCenter
                IconButton { glyph: Theme.iClose; size: 24; iconSize: 10; iconColor: Theme.textDim; tip: Tr.s.back; onClicked: mini.backToMain() }
                IconButton { glyph: Theme.iBack; size: 24; iconSize: 11; iconColor: Theme.textDim; tip: Tr.s.back; onClicked: mini.backToMain() }
            }
            Joystick { diameter: 50; compact: true; anchors.verticalCenter: parent.verticalCenter; enabled: studio.connected }
            ZoomBar { horizontal: true; anchors.verticalCenter: parent.verticalCenter; enabled: studio.connected }
            IconButton {
                anchors.verticalCenter: parent.verticalCenter
                glyph: Theme.iReset; tip: Tr.s.reset; enabled: studio.connected
                onClicked: studio.resetView()
            }
            Rectangle { width: 1; height: 30; color: Theme.divider; anchors.verticalCenter: parent.verticalCenter }
            Repeater {
                model: studio.presets.slice(0, 6)
                delegate: IconButton {
                    required property var modelData
                    required property int index
                    anchors.verticalCenter: parent.verticalCenter
                    size: 30
                    tip: modelData.name
                    onClicked: studio.applyPreset(index)
                    contentItem: Label2 { text: index + 1; horizontalAlignment: Text.AlignHCenter; color: Theme.textDim }
                }
            }
            Rectangle { visible: studio.presets.length > 0; width: 1; height: 30; color: Theme.divider; anchors.verticalCenter: parent.verticalCenter }
            IconButton {
                anchors.verticalCenter: parent.verticalCenter
                glyph: studio.micOn ? Theme.iMic : Theme.iMicOff
                iconColor: studio.micOn ? Theme.text : Theme.danger
                tip: studio.micOn ? Tr.s.micOn : Tr.s.micOff
                onClicked: studio.toggleMic()
            }
            IconButton {
                anchors.verticalCenter: parent.verticalCenter
                glyph: Theme.iCamera; tip: Tr.s.screenshot
                enabled: studio.streamState === "live"
                onClicked: studio.screenshot()
            }
            IconButton {
                anchors.verticalCenter: parent.verticalCenter
                glyph: studio.recording ? Theme.iStop : Theme.iRecord
                iconColor: studio.recording ? "#ffffff" : Theme.danger
                bgColor: studio.recording ? Theme.danger : "transparent"
                hoverColor: studio.recording ? "#d63c3c" : Theme.surfaceHover
                tip: studio.recording ? Tr.s.stopRecord : Tr.s.record
                enabled: studio.connected
                onClicked: studio.toggleRecording()
            }
            Label2 {
                visible: studio.recording
                anchors.verticalCenter: parent.verticalCenter
                font.features: { "tnum": 1 }
                color: Theme.danger
                text: {
                    const s = Math.floor(studio.recordSeconds)
                    return String(Math.floor(s / 60)).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0")
                }
            }
        }
    }
}
