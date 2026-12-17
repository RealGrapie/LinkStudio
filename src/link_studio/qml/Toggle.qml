import QtQuick
import QtQuick.Controls.Basic

Switch {
    id: sw
    padding: 0
    focusPolicy: Qt.NoFocus
    implicitWidth: 38
    implicitHeight: 22
    indicator: Rectangle {
        implicitWidth: 38
        implicitHeight: 22
        radius: 11
        opacity: sw.enabled ? 1 : 0.4
        color: sw.checked ? Theme.accent : Theme.track
        Behavior on color { ColorAnimation { duration: Theme.anim } }
        Rectangle {
            width: 16; height: 16; radius: 8
            y: 3
            x: sw.checked ? parent.width - width - 3 : 3
            color: "#ffffff"
            Behavior on x { NumberAnimation { duration: Theme.anim; easing.type: Easing.OutCubic } }
        }
    }
    contentItem: Item {}
}
