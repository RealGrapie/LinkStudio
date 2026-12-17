import QtQuick
import QtQuick.Controls.Basic

// Phone remote: QR code with the address, and the switch. Opening it turns the remote on.
Popup {
    id: pop
    padding: 16
    width: 280
    background: Rectangle { color: Theme.popup; radius: 10; border.color: Theme.divider }
    onAboutToShow: studio.remoteOn ? studio.refreshRemote() : studio.setRemote(true)

    Column {
        width: parent.width
        spacing: 12
        Item {
            width: parent.width; height: 24
            Label2 { anchors.verticalCenter: parent.verticalCenter; text: Tr.s.remote; font.pixelSize: 14 }
            Toggle {
                anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                Binding on checked { value: studio.remoteOn }
                onToggled: studio.setRemote(checked)
            }
        }
        // the QR code, drawn from the module matrix (white quiet zone so phones read it at once)
        Rectangle {
            width: parent.width; height: width
            radius: 8
            color: "#ffffff"
            opacity: studio.remoteOn ? 1 : 0.25
            Canvas {
                id: qr
                anchors.fill: parent
                anchors.margins: 12
                property var rows: studio.remoteQr
                onRowsChanged: requestPaint()
                onPaint: {
                    const ctx = getContext("2d")
                    ctx.reset()
                    const n = rows.length
                    if (!n) return
                    const cell = Math.floor(width / n)
                    const off = Math.floor((width - cell * n) / 2)
                    ctx.fillStyle = "#000000"
                    for (let y = 0; y < n; y++)
                        for (let x = 0; x < n; x++)
                            if (rows[y][x] === "1") ctx.fillRect(off + x * cell, off + y * cell, cell, cell)
                }
            }
        }
        Label2 {
            width: parent.width
            wrapMode: Text.Wrap
            color: Theme.textDim; font.pixelSize: Theme.fsSmall
            text: studio.remoteOn ? Tr.s.remoteHint : Tr.s.remoteOffHint
        }
        Label2 {
            visible: studio.remoteOn
            width: parent.width
            elide: Text.ElideMiddle
            color: Theme.textFaint; font.pixelSize: 11
            text: studio.remoteUrl.replace(/\?t=.*/, "")
        }
    }
}
