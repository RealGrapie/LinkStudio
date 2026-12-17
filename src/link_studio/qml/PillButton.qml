import QtQuick
import QtQuick.Controls.Basic

AbstractButton {
    id: b
    property bool primary: false
    property bool danger: false
    hoverEnabled: true
    focusPolicy: Qt.NoFocus
    implicitHeight: 32
    implicitWidth: Math.max(80, lab.implicitWidth + 28)
    opacity: enabled ? 1 : 0.4
    background: Rectangle {
        radius: 8
        color: b.danger ? (b.hovered ? "#d63c3c" : Theme.danger)
             : b.primary ? (b.pressed ? Qt.darker(Theme.accent, 1.15) : b.hovered ? Qt.lighter(Theme.accent, 1.08) : Theme.accent)
             : (b.pressed ? Theme.surfacePressed : b.hovered ? Theme.surfaceHover : Theme.surface)
        Behavior on color { ColorAnimation { duration: Theme.anim } }
    }
    contentItem: Label2 {
        id: lab
        text: b.text
        horizontalAlignment: Text.AlignHCenter
        color: b.primary || b.danger ? "#ffffff" : Theme.text
    }
}
