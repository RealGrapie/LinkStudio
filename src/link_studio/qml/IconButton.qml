import QtQuick
import QtQuick.Controls.Basic

AbstractButton {
    id: b
    property string glyph
    property int size: 32
    property int iconSize: 16
    property color iconColor: Theme.text
    property color bgColor: "transparent"
    property color hoverColor: Theme.surfaceHover
    property string tip
    property bool round: false
    implicitWidth: size
    implicitHeight: size
    hoverEnabled: true
    focusPolicy: Qt.NoFocus
    background: Rectangle {
        radius: b.round ? width / 2 : Theme.radius
        color: !b.enabled ? b.bgColor : b.pressed ? Theme.surfacePressed : (b.hovered || b.checked) ? b.hoverColor : b.bgColor
        Behavior on color { ColorAnimation { duration: Theme.anim } }
    }
    contentItem: Icon {
        glyph: b.glyph
        font.pixelSize: b.iconSize
        color: b.iconColor
        opacity: b.enabled ? 1 : 0.35
    }
    Tip { visible: b.tip !== "" && b.hovered; text: b.tip }
}
