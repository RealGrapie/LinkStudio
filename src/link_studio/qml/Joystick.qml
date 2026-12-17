import QtQuick

// Round pad: hold an arrow to turn, or drag the centre knob (speed follows the distance).
Item {
    id: js
    property int diameter: 128
    property bool compact: false
    width: diameter; height: diameter
    opacity: enabled ? 1 : 0.4

    Rectangle {
        anchors.fill: parent
        radius: width / 2
        color: Theme.surface
    }
    Repeater {
        model: [
            { g: Theme.iUp, x: 0, y: -1 }, { g: Theme.iDown, x: 0, y: 1 },
            { g: Theme.iLeft, x: -1, y: 0 }, { g: Theme.iRight, x: 1, y: 0 }
        ]
        delegate: Item {
            required property var modelData
            width: js.diameter * 0.26; height: width
            x: js.width / 2 - width / 2 + modelData.x * js.diameter * 0.34
            y: js.height / 2 - height / 2 + modelData.y * js.diameter * 0.34
            Rectangle {
                anchors.fill: parent; radius: width / 2
                color: ma.pressed ? Theme.surfacePressed : ma.containsMouse ? Theme.surfaceHover : "transparent"
            }
            Icon { anchors.centerIn: parent; glyph: modelData.g; font.pixelSize: js.compact ? 9 : 12; color: Theme.textDim }
            MouseArea {
                id: ma
                anchors.fill: parent
                hoverEnabled: true
                preventStealing: true
                onPressed: studio.jog(modelData.x * 0.5, modelData.y * 0.5)
                onReleased: studio.stopJog()
                onCanceled: studio.stopJog()
            }
        }
    }
    Rectangle {
        id: knob
        property real cx: js.width / 2
        property real cy: js.height / 2
        width: js.diameter * 0.34; height: width; radius: width / 2
        x: cx - width / 2; y: cy - height / 2
        color: km.pressed ? Theme.surfacePressed : km.containsMouse ? Theme.surfaceHover : Theme.dark ? "#3a3c41" : "#d9dde2"
        Behavior on x { enabled: !km.pressed; NumberAnimation { duration: 160; easing.type: Easing.OutBack } }
        Behavior on y { enabled: !km.pressed; NumberAnimation { duration: 160; easing.type: Easing.OutBack } }
        Grid {
            anchors.centerIn: parent
            columns: 3; spacing: js.compact ? 2 : 3
            Repeater {
                model: 9
                Rectangle { width: js.compact ? 2 : 3; height: width; radius: width / 2; color: Theme.textDim }
            }
        }
        MouseArea {
            id: km
            anchors.fill: parent
            anchors.margins: -4
            hoverEnabled: true
            preventStealing: true
            cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
            property point start
            onPressed: (m) => start = mapToItem(js, m.x, m.y)
            onPositionChanged: (m) => {
                if (!pressed) return
                const p = mapToItem(js, m.x, m.y)
                const r = js.diameter * 0.34
                let dx = p.x - start.x, dy = p.y - start.y
                const len = Math.sqrt(dx * dx + dy * dy)
                if (len > r) { dx *= r / len; dy *= r / len }
                knob.cx = js.width / 2 + dx; knob.cy = js.height / 2 + dy
                const fx = dx / r, fy = dy / r
                studio.jog(Math.sign(fx) * fx * fx, Math.sign(fy) * fy * fy)
            }
            onReleased: { knob.cx = js.width / 2; knob.cy = js.height / 2; studio.stopJog() }
            onCanceled: { knob.cx = js.width / 2; knob.cy = js.height / 2; studio.stopJog() }
            onDoubleClicked: studio.resetView()
        }
    }
}
