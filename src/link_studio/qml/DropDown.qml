import QtQuick
import QtQuick.Controls.Basic

// Compact combo box. model: [{text, value}]
ComboBox {
    id: cb
    property var current
    signal picked(var value)
    textRole: "text"
    valueRole: "value"
    focusPolicy: Qt.NoFocus
    implicitHeight: 30
    implicitWidth: 120
    hoverEnabled: true
    currentIndex: {
        for (let i = 0; i < model.length; i++) if (model[i].value === current) return i
        return -1
    }
    onActivated: (i) => picked(model[i].value)
    font.family: Theme.font
    font.pixelSize: Theme.fs
    background: Rectangle {
        radius: 6
        color: cb.pressed ? Theme.surfacePressed : cb.hovered ? Theme.surfaceHover : Theme.surface
    }
    contentItem: Label2 {
        leftPadding: 10; rightPadding: 26
        text: cb.displayText
    }
    indicator: Icon {
        x: cb.width - width - 8; anchors.verticalCenter: parent.verticalCenter
        glyph: Theme.iDown; font.pixelSize: 10; color: Theme.textDim
    }
    delegate: ItemDelegate {
        id: d
        required property var modelData
        required property int index
        width: ListView.view ? ListView.view.width : cb.width
        height: 30
        highlighted: cb.highlightedIndex === index
        contentItem: Label2 {
            text: d.modelData.text
            color: cb.currentIndex === d.index ? Theme.accent : Theme.text
            leftPadding: 4
        }
        background: Rectangle { radius: 5; color: d.highlighted ? Theme.surfaceHover : "transparent" }
    }
    popup: Popup {
        y: cb.height + 4
        width: Math.max(cb.width, 140)
        padding: 4
        implicitHeight: contentItem.implicitHeight + 8
        contentItem: ListView {
            clip: true
            implicitHeight: contentHeight
            model: cb.popup.visible ? cb.delegateModel : null
            currentIndex: cb.highlightedIndex
        }
        background: Rectangle { color: Theme.popup; radius: 8; border.color: Theme.divider }
        enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 120 } }
    }
}
