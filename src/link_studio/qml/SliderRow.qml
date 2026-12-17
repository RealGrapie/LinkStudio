import QtQuick
import QtQuick.Controls.Basic

// Label + value on top, slider below. Follows the camera unless the user is dragging.
Item {
    id: row
    property string label
    property real value: 0
    property real from: 0
    property real to: 100
    property real stepSize: 1
    property string valueText: Math.round(value) + ""
    property bool soon: false
    signal moved(real v)
    implicitHeight: 50
    width: parent ? parent.width : 200
    opacity: enabled ? 1 : 0.45

    Label2 { id: lab; text: row.label; x: 20; y: 6; color: Theme.text; width: parent.width - 120 }
    Label2 {
        anchors.right: parent.right; anchors.rightMargin: 20; y: 6
        text: row.soon ? Tr.s.soon : row.valueText
        color: Theme.textDim; font.pixelSize: Theme.fsSmall
    }
    SlimSlider {
        id: sl
        x: 20; width: parent.width - 40; y: 26
        from: row.from; to: row.to; stepSize: row.stepSize
        onMoved: row.moved(value)
        Binding on value { value: row.value; when: !sl.held; restoreMode: Binding.RestoreNone }
    }
}
