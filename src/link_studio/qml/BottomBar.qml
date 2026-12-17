import QtQuick
import QtQuick.Controls.Basic

Item {
    id: bar
    implicitHeight: 84

    // modes go icon-only when the window is too narrow for them with captions
    readonly property bool compact: width - leftRow.width - rightRow.width - 24 < 4 * 88 + 18

    // ---------------- left: microphone and camera format
    Row {
        id: leftRow
        anchors.left: parent.left
        anchors.verticalCenter: parent.verticalCenter
        spacing: 10

        // microphone pill
        Rectangle {
            id: micPill
            height: 36; width: micRow.width + 4; radius: 8
            color: Theme.surface
            Row {
                id: micRow
                anchors.verticalCenter: parent.verticalCenter
                x: 2
                IconButton {
                    size: 32
                    glyph: studio.micOn ? Theme.iMic : Theme.iMicOff
                    iconColor: studio.micOn ? Theme.text : Theme.danger
                    tip: studio.micOn ? Tr.s.micOn : Tr.s.micOff
                    onClicked: studio.toggleMic()
                    // live level under the icon
                    Rectangle {
                        anchors.bottom: parent.bottom; anchors.bottomMargin: 4
                        anchors.horizontalCenter: parent.horizontalCenter
                        height: 2; radius: 1
                        width: 16 * Math.min(1, studio.audioLevel * 2.5)
                        color: Theme.accent
                        visible: studio.micOn && studio.streamState === "live"
                        Behavior on width { NumberAnimation { duration: 80 } }
                    }
                }
                IconButton {
                    size: 26; iconSize: 10; glyph: Theme.iUp; iconColor: Theme.textDim
                    checked: micPopup.opened
                    onClicked: { studio.refreshAudioDevices(); micPopup.opened ? micPopup.close() : micPopup.open() }
                }
            }
            Popup {
                id: micPopup
                y: -height - 8
                padding: 6
                width: 280
                background: Rectangle { color: Theme.popup; radius: 10; border.color: Theme.divider }
                contentItem: Column {
                    spacing: 2
                    Label2 { text: Tr.s.micDevice; color: Theme.textDim; font.pixelSize: Theme.fsSmall; leftPadding: 8; height: 26 }
                    Repeater {
                        model: studio.audioDevices.concat(["-"])
                        delegate: ItemDelegate {
                            id: md
                            required property string modelData
                            width: 268; height: 32
                            readonly property bool current: modelData === "-" ? studio.audioDevice === "" : studio.audioDevice === modelData
                            enabled: !studio.recording
                            contentItem: Row {
                                spacing: 8
                                Icon { glyph: Theme.iCheck; font.pixelSize: 12; color: Theme.accent; opacity: md.current ? 1 : 0; anchors.verticalCenter: parent.verticalCenter }
                                Label2 { text: md.modelData === "-" ? Tr.s.micNone : md.modelData; width: 220; color: md.current ? Theme.accent : Theme.text }
                            }
                            background: Rectangle { radius: 6; color: md.hovered ? Theme.surfaceHover : "transparent" }
                            onClicked: { studio.setAudioDevice(md.modelData); micPopup.close() }
                        }
                    }
                }
            }
        }

        // camera pill: preview on/off + format
        Rectangle {
            height: 36; width: camRow.width + 4; radius: 8
            color: Theme.surface
            Row {
                id: camRow
                anchors.verticalCenter: parent.verticalCenter
                x: 2
                IconButton {
                    size: 32
                    glyph: Theme.iVideo
                    iconColor: studio.previewOn ? Theme.text : Theme.danger
                    tip: studio.previewOn ? Tr.s.preview : Tr.s.openPreview
                    onClicked: studio.togglePreview()
                    Rectangle {   // slash when the preview is closed
                        visible: !studio.previewOn
                        anchors.centerIn: parent
                        width: 20; height: 2; radius: 1; rotation: -40
                        color: Theme.danger
                    }
                }
                AbstractButton {
                    id: fmtBtn
                    height: 32; width: fmtText.implicitWidth + 34
                    hoverEnabled: true
                    focusPolicy: Qt.NoFocus
                    enabled: !studio.recording && studio.formats.length > 0
                    onClicked: fmtPopup.opened ? fmtPopup.close() : fmtPopup.open()
                    background: Rectangle { radius: 6; color: fmtBtn.hovered || fmtPopup.opened ? Theme.surfaceHover : "transparent" }
                    contentItem: Row {
                        spacing: 6
                        leftPadding: 6
                        Label2 {
                            id: fmtText
                            anchors.verticalCenter: parent.verticalCenter
                            text: studio.format.res + (studio.format.res === "4K" ? " " : "") + studio.format.fps
                                  + (studio.format.ratio !== "16:9" ? "  " + studio.format.ratio : "")
                            color: fmtBtn.enabled ? Theme.text : Theme.textDim
                            font.pixelSize: Theme.fsSmall
                        }
                        Icon { glyph: Theme.iUp; font.pixelSize: 10; color: Theme.textDim; anchors.verticalCenter: parent.verticalCenter }
                    }
                }
            }
            FormatPopup { id: fmtPopup; y: -height - 8 }
        }
    }

    // ---------------- centre: camera modes (centred, but never over the side groups)
    Row {
        id: modes
        anchors.verticalCenter: parent.verticalCenter
        x: Math.max(leftRow.width + 12, Math.min((bar.width - width) / 2, bar.width - rightRow.width - 12 - width))
        spacing: 6
        Repeater {
            model: [
                { m: "tracking", g: Theme.iPerson, t: Tr.s.tracking }, { m: "whiteboard", g: Theme.iBoard, t: Tr.s.whiteboard },
                { m: "overhead", g: Theme.iOverhead, t: Tr.s.overhead }, { m: "deskview", g: Theme.iDesk, t: Tr.s.deskview }
            ]
            delegate: ModeButton {
                required property var modelData
                glyph: modelData.g; caption: modelData.t
                compact: bar.compact
                soon: studio.connected && studio.info.xu === false
                enabled: studio.connected
                checked: studio.cam.mode === modelData.m
                onClicked: studio.setMode(modelData.m)
            }
        }
    }

    // ---------------- right: screenshot and record
    Row {
        id: rightRow
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        spacing: 8
        IconButton {
            visible: studio.recording
            size: 36; glyph: studio.recordPaused ? Theme.iPlay : Theme.iPause; bgColor: Theme.surface
            iconColor: studio.recordPaused ? Theme.danger : Theme.text
            tip: studio.recordPaused ? Tr.s.resumeRecord : Tr.s.pauseRecord
            onClicked: studio.togglePause()
        }
        IconButton {
            size: 36; glyph: Theme.iCamera; bgColor: Theme.surface; tip: Tr.s.screenshot
            enabled: studio.streamState === "live"
            onClicked: studio.screenshot()
        }
        AbstractButton {
            id: recBtn
            height: 36
            width: studio.recording ? recLabel.implicitWidth + 50 : 36
            hoverEnabled: true
            focusPolicy: Qt.NoFocus
            enabled: studio.connected
            opacity: enabled ? 1 : 0.4
            Behavior on width { NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }
            onClicked: studio.toggleRecording()
            background: Rectangle {
                radius: 8
                color: studio.recording ? (recBtn.hovered ? "#d63c3c" : Theme.danger)
                                        : recBtn.hovered ? Theme.surfaceHover : Theme.surface
                Behavior on color { ColorAnimation { duration: Theme.anim } }
            }
            contentItem: Item {
                Row {
                    anchors.centerIn: parent
                    spacing: 8
                    Icon {
                        anchors.verticalCenter: parent.verticalCenter
                        glyph: studio.recording ? Theme.iStop : Theme.iRecord
                        color: studio.recording ? "#ffffff" : Theme.danger
                        font.pixelSize: studio.recording ? 12 : 17
                    }
                    Label2 {
                        id: recLabel
                        visible: studio.recording
                        anchors.verticalCenter: parent.verticalCenter
                        color: "#ffffff"
                        font.features: { "tnum": 1 }
                        // paused: the time blinks
                        SequentialAnimation on opacity {
                            running: studio.recordPaused; loops: Animation.Infinite
                            onRunningChanged: if (!running) recLabel.opacity = 1
                            NumberAnimation { to: 0.25; duration: 500 }
                            NumberAnimation { to: 1; duration: 500 }
                        }
                        text: {
                            const s = Math.floor(studio.recordSeconds)
                            return String(Math.floor(s / 60)).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0")
                        }
                    }
                }
            }
            Tip { visible: recBtn.hovered; text: studio.recording ? Tr.s.stopRecord : Tr.s.record }
        }
    }
}
