import QtQuick

// Collapsible block of the side panel.
Column {
    id: sec
    property string title
    property bool open: true
    property bool showReset: false
    property string extraGlyph
    property string extraTip
    signal resetClicked()
    signal extraClicked()
    signal toggled(bool open)
    default property alias content: body.data
    width: parent ? parent.width : 280

    Item {
        width: parent.width
        height: 52
        MouseArea {
            anchors.fill: parent
            cursorShape: Qt.PointingHandCursor
            onClicked: { sec.open = !sec.open; sec.toggled(sec.open) }
        }
        Label2 { x: 20; anchors.verticalCenter: parent.verticalCenter; text: sec.title; font.pixelSize: 14 }
        Row {
            anchors.right: parent.right; anchors.rightMargin: 12
            anchors.verticalCenter: parent.verticalCenter
            spacing: 2
            IconButton {
                visible: sec.extraGlyph !== ""
                glyph: sec.extraGlyph; tip: sec.extraTip; size: 28; iconSize: 14
                iconColor: Theme.textDim
                onClicked: sec.extraClicked()
            }
            IconButton {
                visible: sec.showReset && sec.open
                glyph: Theme.iReset; tip: Tr.s.reset; size: 28; iconSize: 14
                iconColor: Theme.textDim
                onClicked: sec.resetClicked()
            }
            Rectangle {
                visible: sec.showReset && sec.open
                width: 1; height: 14; color: Theme.divider; anchors.verticalCenter: parent.verticalCenter
            }
            IconButton {
                glyph: sec.open ? Theme.iUp : Theme.iDown; size: 28; iconSize: 12
                iconColor: Theme.textDim
                onClicked: { sec.open = !sec.open; sec.toggled(sec.open) }
            }
        }
    }
    Item {
        width: parent.width
        height: sec.open ? body.implicitHeight : 0
        clip: true
        Behavior on height { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
        Column {
            id: body
            width: parent.width
            opacity: sec.open ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: 180 } }
        }
    }
    Rectangle { width: parent.width - 40; x: 20; height: 1; color: Theme.divider }
}
