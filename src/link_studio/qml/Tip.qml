import QtQuick
import QtQuick.Controls.Basic

ToolTip {
    id: tip
    delay: 450
    timeout: 6000
    padding: 0
    contentItem: Text {
        text: tip.text
        color: Theme.text
        font.family: Theme.font
        font.pixelSize: Theme.fsSmall
        leftPadding: 9; rightPadding: 9; topPadding: 5; bottomPadding: 5
    }
    background: Rectangle {
        color: Theme.popup
        radius: 6
        border.color: Theme.divider
    }
}
