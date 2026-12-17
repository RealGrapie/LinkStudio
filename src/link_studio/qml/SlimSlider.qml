import QtQuick
import QtQuick.Controls.Basic

Slider {
    id: sl
    padding: 0
    focusPolicy: Qt.NoFocus
    implicitHeight: 20
    // in the user's hands: while dragged and a moment after, until the camera has answered with the new value
    readonly property bool held: pressed || settle.running
    onMoved: settle.restart()
    onPressedChanged: if (!pressed) settle.restart()
    Timer { id: settle; interval: 700 }
    background: Rectangle {
        x: sl.leftPadding
        y: sl.topPadding + sl.availableHeight / 2 - height / 2
        width: sl.availableWidth
        height: 4
        radius: 2
        color: Theme.track
        opacity: sl.enabled ? 1 : 0.4
        Rectangle {
            width: sl.visualPosition * parent.width
            height: parent.height
            radius: 2
            color: sl.enabled ? Theme.accent : Theme.textFaint
        }
    }
    handle: Rectangle {
        x: sl.leftPadding + sl.visualPosition * (sl.availableWidth - width)
        y: sl.topPadding + sl.availableHeight / 2 - height / 2
        width: 14; height: 14; radius: 7
        color: sl.enabled ? "#ffffff" : Theme.textFaint
        border.color: Theme.dark ? "transparent" : "#c9ced4"
        scale: sl.pressed ? 1.15 : 1
        Behavior on scale { NumberAnimation { duration: Theme.anim } }
    }
}
