import QtQuick

Item {
    id: row
    property string label
    property bool checked: false
    property bool soon: false
    property string hint
    signal toggled(bool on)
    implicitHeight: 40
    width: parent ? parent.width : 200
    opacity: enabled ? 1 : 0.45

    Row {
        x: 20; anchors.verticalCenter: parent.verticalCenter
        spacing: 6
        Label2 { id: lab; anchors.verticalCenter: parent.verticalCenter; text: row.label; width: Math.min(implicitWidth, row.width - 130) }
        // "?" with the hint on hover
        Icon {
            visible: row.hint !== ""
            anchors.verticalCenter: parent.verticalCenter
            glyph: ""; font.pixelSize: 13; color: Theme.textDim
            HoverHandler { id: hintHover }
            Tip { visible: hintHover.hovered; text: row.hint }
        }
    }
    Label2 {
        visible: row.soon
        anchors.right: tg.left; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter
        text: Tr.s.soon; color: Theme.textFaint; font.pixelSize: Theme.fsSmall
    }
    Toggle {
        id: tg
        anchors.right: parent.right; anchors.rightMargin: 20; anchors.verticalCenter: parent.verticalCenter
        Binding on checked { value: row.checked }
        enabled: !row.soon
        onToggled: row.toggled(checked)
    }
}
