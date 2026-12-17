import QtQuick

// "Version X is available" over the preview; the button opens Settings → About, the cross hides it for this run
Rectangle {
    id: card
    signal openAbout()
    property bool closed: false
    width: row.width + 24
    height: 44
    radius: 22
    color: Theme.popup
    border.color: Theme.divider
    opacity: studio.updateVersion !== "" && !closed && studio.updateState !== "installing" ? 1 : 0
    visible: opacity > 0
    Behavior on opacity { NumberAnimation { duration: 200 } }

    Row {
        id: row
        x: 16
        anchors.verticalCenter: parent.verticalCenter
        spacing: 12
        Icon {
            anchors.verticalCenter: parent.verticalCenter
            glyph: Theme.iDownload
            color: Theme.accent
            font.pixelSize: 15
        }
        Label2 {
            anchors.verticalCenter: parent.verticalCenter
            text: Tr.s.updateAvailable.arg(studio.updateVersion)
        }
        PillButton {
            anchors.verticalCenter: parent.verticalCenter
            implicitHeight: 30
            primary: true
            text: Tr.s.update
            onClicked: card.openAbout()
        }
        IconButton {
            anchors.verticalCenter: parent.verticalCenter
            size: 28; iconSize: 12; round: true
            glyph: Theme.iClose
            onClicked: card.closed = true
        }
    }
}
