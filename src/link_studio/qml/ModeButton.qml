import QtQuick
import QtQuick.Controls.Basic

// Big round mode switch with a caption (AI Tracking, Whiteboard, ...)
AbstractButton {
    id: b
    property string glyph
    property string caption
    property bool soon: false
    property bool compact: false     // no caption (it shows as a tooltip)
    checkable: false
    hoverEnabled: true
    focusPolicy: Qt.NoFocus
    implicitWidth: compact ? 54 : 88
    implicitHeight: 74

    contentItem: Item {
        Rectangle {
            id: circle
            width: 46; height: 46; radius: 23
            anchors.horizontalCenter: parent.horizontalCenter
            y: 2
            color: b.checked ? Theme.accentSoft : b.pressed ? Theme.surfacePressed : b.hovered ? Theme.surfaceHover : Theme.surface
            border.color: b.checked ? Theme.accent : "transparent"
            Behavior on color { ColorAnimation { duration: Theme.anim } }
            Icon {
                anchors.centerIn: parent
                glyph: b.glyph; font.pixelSize: 18
                color: b.checked ? Theme.accent : Theme.text
                opacity: b.soon ? 0.4 : 1
            }
        }
        Label2 {
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.top: circle.bottom; anchors.topMargin: 6
            text: b.caption
            visible: !b.compact
            font.pixelSize: Theme.fsSmall
            color: b.checked ? Theme.accent : Theme.textDim
            opacity: b.soon ? 0.55 : 1
        }
    }
    background: Item {}
    Tip { visible: (b.soon || b.compact) && b.hovered; text: b.soon ? Tr.s.soon : b.caption }
}
