import QtQuick

Rectangle {
    id: toast
    property string path
    property string kind: "info"
    width: row.width + 28
    height: 40
    radius: 20
    color: Theme.popup
    border.color: kind === "error" ? Theme.danger : Theme.divider
    opacity: 0
    visible: opacity > 0
    scale: 0.96 + 0.04 * opacity

    function show(key, k, p) {
        msg.text = Tr.s[key] || key
        kind = k
        path = p
        anim.stop()
        opacity = 1
        hide.restart()
    }

    Row {
        id: row
        anchors.centerIn: parent
        spacing: 12
        Icon {
            anchors.verticalCenter: parent.verticalCenter
            glyph: toast.kind === "error" ? Theme.iWarn : Theme.iCheck
            color: toast.kind === "error" ? Theme.danger : Theme.accent
            font.pixelSize: 14
        }
        Label2 { id: msg; anchors.verticalCenter: parent.verticalCenter }
        Label2 {
            visible: toast.path !== ""
            anchors.verticalCenter: parent.verticalCenter
            text: Tr.s.showInFolder
            color: Theme.accent
            font.underline: linkMa.containsMouse
            MouseArea {
                id: linkMa
                anchors.fill: parent; anchors.margins: -6
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: studio.reveal(toast.path)
            }
        }
    }
    HoverHandler { id: hov; onHoveredChanged: if (!hovered) hide.restart() }
    Timer { id: hide; interval: 4500; onTriggered: if (!hov.hovered) anim.start() }
    NumberAnimation { id: anim; target: toast; property: "opacity"; to: 0; duration: 300 }
    Behavior on opacity { enabled: !anim.running; NumberAnimation { duration: 160 } }
}
